"""Compact Streamlit views for source-linked toxicology figures."""
from __future__ import annotations

import base64
import csv
from functools import lru_cache
from html import escape
import io
import json

import streamlit as st

from .translated_widgets import translated_choice
from .endpoint_profiles import PROFILE_BY_KEY
from .existing_substances import BY_CID, LIBRARY
from .toxicology_data import measurement_display_value
from .toxicology_review import preferred_review_domain, review_availability
from .toxicology_visuals import (
    build_visual_bundle, render_endpoint_apng, render_endpoint_png,
    render_toxicity_overview_png, display_source_findings,
)


def _l(ko, en, language):
    return en if language == "en" else ko


def _payload(review: dict, endpoint_key: str | None = None) -> str:
    selected = {"compound_name": review["compound_name"], "cid": review["identity"].get("cid"),
                "findings": review["findings"], "measurements": review["measurements"],
                "study_plan": review["study_plan"]}
    if endpoint_key:
        for name in ("findings", "measurements"):
            selected[name] = [f for f in selected[name] if endpoint_key in f.get("endpoint_keys", [])]
        selected["study_plan"] = [p for p in selected["study_plan"] if p["endpoint_key"] == endpoint_key]
    return json.dumps(selected, sort_keys=True, ensure_ascii=False, allow_nan=False)


@lru_cache(maxsize=48)
def _figure(payload: str, endpoint_key: str, language: str, animated: bool = False) -> bytes:
    data = json.loads(payload)
    name, cid = data.pop("compound_name"), data.pop("cid")
    if endpoint_key == "all":
        data.pop("study_plan")
        return render_toxicity_overview_png(name, **data, cid=cid, language=language)
    renderer = render_endpoint_apng if animated else render_endpoint_png
    return renderer(name, endpoint_key, **data, cid=cid, language=language)


def endpoint_figure(review: dict, endpoint_key: str, language: str = "ko") -> bytes:
    return _figure(_payload(review, endpoint_key), endpoint_key, language)


@lru_cache(maxsize=3)
def _bundle(payload: str, language: str) -> bytes:
    data = json.loads(payload)
    name, cid = data.pop("compound_name"), data.pop("cid")
    return build_visual_bundle(name, **data, cid=cid, language=language)


def _csv_bytes(rows: list[dict]) -> bytes:
    output = io.StringIO(newline="")
    fields = ["measurement_id", "metric", "metric_label", "value_text", "unit", "comparator", "species", "route", "duration", "test_substance", "substance_scope", "evidence_type", "source_finding_ids",
              "evidence_kind", "context_complete", "source_name", "source_url", "pubchem_url", "source_excerpt", "source_context"]
    writer = csv.DictWriter(output, fieldnames=fields, extrasaction="ignore")
    writer.writeheader()
    for row in rows:
        # Spreadsheet exports must not execute source text as formulae.
        writer.writerow({key: ("'" + str(row.get(key, "")) if str(row.get(key, "")).lstrip(" \t\r\n\ufeff").startswith(("=", "+", "-", "@"))
                               else row.get(key, "")) for key in fields})
    return output.getvalue().encode("utf-8-sig")


def _select_visual_domain(key: str, endpoint_key: str) -> None:
    st.session_state[f"tox_focus_{key}"] = endpoint_key


def _identity_and_references(review: dict, language: str) -> None:
    """Show what was identified and distinguish selected records from live retrieval."""
    identity = review["identity"]
    cid = identity.get("cid")
    substance = BY_CID.get(cid)
    parts = [review["compound_name"]]
    if substance:
        parts.extend([substance.ko if language == "ko" else "", substance.name, f"CAS {substance.cas}"])
    else:
        parts.extend([identity.get("title"), identity.get("molecular_formula")])
    if cid:
        parts.append(f"CID {cid}")
    distinct = {}
    for part in parts:
        if part:
            distinct.setdefault(str(part).casefold(), str(part))
    st.caption(" · ".join(distinct.values()))
    rows = [item for item in review["findings"] if item.get("library_reference")]
    if cid and review.get("provider") != LIBRARY:
        status = _l("일부 자료만 조회", "Partial retrieval", language) if review.get("status") == "partial" else ""
        st.caption(f"[PubChem CID {cid}](https://pubchem.ncbi.nlm.nih.gov/compound/{cid})"
                   + (" · " + status if status else ""))
    if not rows:
        return
    mode = (_l("내장 공개자료", "Selected library references", language) if review.get("provider") == LIBRARY
            else _l("PubChem 및 내장 공개자료", "PubChem and library references", language))
    links = dict.fromkeys((item["source_name"].split(" · ")[0], item["source_url"]) for item in rows)
    links_text = " · ".join(f"[{title}]({url})" for title, url in links)
    st.caption(f"{mode} · {links_text}")
    for row in rows:
        if row.get("evidence_type") == "official_nonclinical_table":
            continue
        labels = [getattr(PROFILE_BY_KEY[k], language) for k in row["endpoint_keys"]]
        st.markdown(f"**{' · '.join(labels)}**　{row['display_text_' + language]}")


def render_review_summary(review: dict, language: str = "ko", *, key: str = "overview", on_assess=None) -> None:
    """One selected evidence story; full maps, text and exports are optional."""
    available = review_availability(review)
    st.markdown("### " + _l("독성 핵심 보기", "Toxicology at a glance", language))
    _identity_and_references(review, language)
    if available["has_sources"]:
        st.info(_l(f"원문 구간 {available.get('segment_count', available['source_count'])}개 · 문서 {available.get('document_count', 0)}개 · 독성 수치 {available['value_count']}개",
                   f"{available.get('segment_count', available['source_count'])} source passages · {available.get('document_count', 0)} documents · {available['value_count']} toxicity values", language))
        if available["retrieval_failed"]:
            st.caption(_l("저장된 자료 표시 중 · 최근 검색은 완료되지 않았습니다.", "Showing saved references · the latest search did not complete.", language))
    else:
        messages = {
            "unavailable": ("검색 연결 실패 · 독성 자료 유무를 판단할 수 없습니다.", "Search unavailable · evidence availability is unknown."),
            "not_found": ("PubChem CID로 물질을 식별하지 못했습니다. 검색어를 확인하거나 문서 근거에서 자료를 추가하세요.", "The PubChem CID lookup could not resolve this substance. Check the query or add documents under Document Evidence."),
            "ambiguous": ("검색 물질을 선택해 주세요.", "Select the matched compound."),
        }
        message = messages.get(review.get("status"), ("이 조회에서 원문을 가져오지 못했습니다.", "No source passages were retrieved in this search."))
        st.info(_l(*message, language))
    metrics = [(metric, [row for row in review["measurements"] if row["metric"] == metric]) for metric in ("NOAEL", "LOAEL", "LD50")]
    present = [(metric, rows) for metric, rows in metrics if rows]
    if present:
        singles = [(metric, rows) for metric, rows in present if len(rows) == 1]
        if singles:
            for column, (metric, rows) in zip(st.columns(len(singles)), singles):
                row = rows[0]
                column.metric(metric, measurement_display_value(row))
                kind = _l("예측·추정", "Predicted / estimated", language) if row["evidence_kind"] == "predicted" else _l("원문 보고", "Source-reported", language)
                context = " / ".join(str(row[k]) for k in ("species", "route", "duration"))
                if row.get("evidence_type") == "official_nonclinical_table":
                    context = next((r[f"display_text_{language}"] for r in review["findings"]
                                    if r.get("library_reference") and r["finding_id"] in row["source_finding_ids"]), context)
                column.caption(kind + " · " + context)
        multiple = [f"{metric} {len(rows)}" for metric, rows in present if len(rows) > 1]
        if multiple:
            st.caption(_l("원문 수치 · 보고·예측/추정 구분은 상세 확인 · ", "Source values · inspect reported vs predicted/estimated status · ", language) + " / ".join(multiple))
        if any(row.get("substance_scope") == "source_form" for row in review["measurements"]):
            st.caption(_l("별도 형태·용량기준 확인이 필요한 수치가 포함됩니다.", "Includes source values requiring form/dose-basis review.", language))
    if available["has_sources"] and not any(
            m["metric"] == "NOAEL" and m["evidence_kind"] == "reported" for m in review["measurements"]):
        st.caption(_l("조회 자료에서 보고된 NOAEL 미확인 · 시험 원문과 투여 조건을 확인하세요.",
                      "No reported NOAEL identified in these records. Check the original studies and dosing conditions.", language))
    st.caption(_l("영역별 숫자는 자료 건수입니다. 자료가 없다고 안전한 것은 아니며, 시험별 수치를 인체 안전 용량으로 해석할 수 없습니다.",
                  "Domain counts refer to passages. Missing evidence does not establish safety. Study values do not define a safe human dose.", language))

    keys = list(PROFILE_BY_KEY)
    preferred = preferred_review_domain(review)
    numeric = sorted(review["measurements"], key=lambda row: row.get("evidence_type") != "official_nonclinical_table")
    if numeric:
        numeric_domain = next((row["endpoint_keys"][0] for row in numeric if row.get("endpoint_keys")), None)
        if numeric_domain:
            st.button(_l("독성 수치 보기", "View toxicity values", language), key=f"tox_numeric_{key}",
                      on_click=_select_visual_domain, args=(key, numeric_domain),
                      disabled=st.session_state.get(f"tox_focus_{key}", preferred) == numeric_domain)
    labels = {name: (PROFILE_BY_KEY[name].en if language == "en" else PROFILE_BY_KEY[name].ko)
              + f" · {sum(name in item.get('endpoint_keys', []) for item in review['findings'])}" for name in keys}
    selected = translated_choice(st.radio, _l("자료를 보는 영역", "Source preview domain", language), keys, index=keys.index(preferred),
                        format_func=lambda name, labels=labels: labels[name], horizontal=True, key=f"tox_focus_{key}")
    render_endpoint_data(review, selected, language, f"overview_{key}", animate_default=available["has_sources"])
    st.caption(_l("이 선택은 원문 미리보기입니다. 실제 평가 영역은 아래 R0-R5 검토 버튼으로 전환합니다.",
                  "This selection previews source passages. Use the R0-R5 review button below to change the active assessment domain.", language))
    if on_assess is not None:
        st.button(_l("이 영역 R0–R5 검토", "Review this domain's R0–R5", language), key=f"tox_assess_{key}_{selected}",
                  on_click=on_assess, args=(selected,))

    with st.expander(_l("독성 수치·원문 출처", "Toxicity values and original sources", language), expanded=False):
        if review["measurements"]:
            labels = {i: f"{row.get('metric_label') or row['metric']} {measurement_display_value(row)} · {row['species']} / {row['duration']}" for i, row in enumerate(review["measurements"])}
            choice = translated_choice(st.selectbox, _l("확인할 수치", "Value to inspect", language), list(labels),
                                  format_func=lambda i, labels=labels: labels[i], key=f"tox_study_{key}")
            row = review["measurements"][choice]
            kind = _l("예측·추정", "Predicted / estimated", language) if row["evidence_kind"] == "predicted" else _l("원문 보고", "Source-reported", language)
            st.caption(" · ".join([*(str(row[k]) for k in ("species", "route", "duration")), kind]))
            if row.get("substance_scope") == "source_form":
                st.warning(_l("형태·용량기준 확인: ", "Review form/dose basis: ", language) + row.get("test_substance", ""))
            st.text(row["source_excerpt"])
            if row.get("source_context") and row["source_context"] != row["source_excerpt"]:
                with st.expander(_l("출처의 조건", "Source context", language)):
                    st.text(row["source_context"])
            st.caption(row.get("source_name", ""))
            url = row.get("source_url") or row.get("pubchem_url")
            if url:
                st.link_button(_l("원문", "Source", language), url, key=f"tox_value_source_{key}_{choice}")
        else:
            st.info(_l("명시 수치 미확인 · 원문 보고서를 추가해 검토할 수 있습니다.", "Explicit values unidentified · add an original study report for review.", language))
        st.download_button(_l("독성 수치 CSV", "Toxicology values CSV", language), _csv_bytes(review["measurements"]),
                           file_name="toxicology_study_values.csv", mime="text/csv", key="tox_values_csv")
        st.download_button(_l("전체 데이터·출처 JSON", "Data and provenance JSON", language),
                           json.dumps(review, ensure_ascii=False, indent=2, allow_nan=False).encode(),
                           file_name="toxicology_review.json", mime="application/json", key="tox_data_json")
    with st.expander(_l("전체 지도·시험 계획·다운로드", "Full map, study plan and downloads", language), expanded=False):
        png = _figure(_payload(review), "all", language)
        if st.checkbox(_l("전체 지도 펼치기", "Show the full map", language), key=f"tox_full_map_{key}"):
            st.image(png, use_container_width=True)
        st.caption(_l("제품·경로·단계·기간에 따른 검토 초안입니다. 필수시험 확정이나 시험 면제를 뜻하지 않습니다.",
                      "A context-dependent review draft; not a mandatory battery or study waiver.", language))
        st.dataframe([{_l("영역", "Domain", language): (PROFILE_BY_KEY[item["endpoint_key"]].en if language == "en" else PROFILE_BY_KEY[item["endpoint_key"]].ko),
                       _l("시험 검토", "Study review", language): item[f"title_{language}"],
                       _l("조건", "Context", language): item[f"reason_{language}"]} for item in review["study_plan"]],
                     hide_index=True, use_container_width=True)
        st.download_button(_l("데이터 지도 PNG", "Data map PNG", language), png,
                           file_name="toxicology_overview.png", mime="image/png", key="tox_overview_png")
        if st.button(_l("12개 항목의 데이터 PNG 세트 준비", "Prepare all 12 data PNGs", language), key="tox_prepare_bundle"):
            st.session_state["tox_bundle_payload"] = _payload(review)
        if st.session_state.get("tox_bundle_payload") == _payload(review):
            st.download_button(_l("데이터 PNG·원자료 ZIP 받기", "Download data PNGs and sources ZIP", language),
                               _bundle(_payload(review), language), file_name="toxicology_visual_data.zip",
                               mime="application/zip", key="tox_bundle_download")


def render_endpoint_data(review: dict, endpoint_key: str, language: str, widget_key: str, *, animate_default: bool = False) -> None:
    payload = _payload(review, endpoint_key)
    png = _figure(payload, endpoint_key, language)
    play = st.checkbox(_l("핵심 설명 재생", "Play the key points", language), value=animate_default,
                       key=f"tox_animate_{widget_key}_{endpoint_key}")
    animation = None
    if play:
        animation = _figure(payload, endpoint_key, language, True)
        static_url = "data:image/png;base64," + base64.b64encode(png).decode()
        animation_url = "data:image/png;base64," + base64.b64encode(animation).decode()
        alt = escape(_l("원문 → 독성 수치 → 평가 계획 → 출처 확인", "Sources → toxicity values → study plan → provenance", language))
        st.markdown(f'<picture><source media="(prefers-reduced-motion: reduce)" srcset="{static_url}">'
                    f'<img src="{animation_url}" alt="{alt}" style="width:100%;height:auto;border-radius:18px"></picture>',
                    unsafe_allow_html=True)
    else:
        st.image(png, use_container_width=True)
    sources = [item for item in review["findings"] if endpoint_key in item.get("endpoint_keys", [])]
    unique = display_source_findings(sources)
    with st.expander(_l("원문·PNG 내보내기", "Sources and PNG exports", language), expanded=False):
        st.download_button(_l("이 성분·항목의 데이터 PNG", "This compound/domain data PNG", language), png,
                           file_name=f"{endpoint_key}_toxicology.png", mime="image/png", key=f"tox_png_{widget_key}_{endpoint_key}")
        if animation is not None:
            st.download_button(_l("설명 애니메이션 PNG", "Explanatory animated PNG", language), animation,
                               file_name=f"{endpoint_key}_explanation.apng", mime="image/apng", key=f"tox_apng_{widget_key}_{endpoint_key}")
        st.caption(_l(f"원문 구간 {len(sources)}개 · 중복 표시 정리 후 {len(unique)}개 · 독립 연구 수 아님", f"{len(sources)} source passages · {len(unique)} distinct displays · not independent studies", language))
        if unique:
            labels = {i: (item.get('source_name', '') + ' · ' + (item.get('source_location') or item.get('heading', '').rsplit('>', 1)[-1])) for i, item in enumerate(unique)}
            index = translated_choice(st.selectbox, _l("확인할 발췌", "Excerpt to inspect", language), list(labels),
                                 format_func=lambda i, labels=labels: labels[i], key=f"tox_source_choice_{widget_key}_{endpoint_key}")
            source = unique[index]
            st.caption(source.get("source_name", ""))
            st.text(source["text"])
            if source.get("study_context") and source["study_context"] != source["text"]:
                with st.expander(_l("출처 조건·메타데이터", "Source context and metadata", language)):
                    st.text(source["study_context"])
            url = source.get("source_url") or source.get("pubchem_url")
            if url:
                st.link_button(_l("자료 출처", "Reference source", language), url,
                               key=f"tox_source_{widget_key}_{endpoint_key}_{index}")
