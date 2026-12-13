"""Compact Streamlit views for source-linked toxicology figures."""
from __future__ import annotations

import base64
import csv
from functools import lru_cache
from html import escape
import io
import json

import streamlit as st

from .endpoint_profiles import PROFILE_BY_KEY
from .toxicology_data import measurement_display_value
from .toxicology_visuals import (
    build_visual_bundle, render_endpoint_apng, render_endpoint_png,
    render_toxicity_overview_png,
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
    fields = ["metric", "metric_label", "value_text", "unit", "comparator", "species", "route", "duration",
              "evidence_kind", "context_complete", "source_name", "source_url", "pubchem_url", "source_excerpt", "source_context"]
    writer = csv.DictWriter(output, fieldnames=fields, extrasaction="ignore")
    writer.writeheader()
    for row in rows:
        # Spreadsheet exports must not execute source text as formulae.
        writer.writerow({key: ("'" + str(row.get(key, "")) if str(row.get(key, "")).lstrip(" \t\r\n\ufeff").startswith(("=", "+", "-", "@"))
                               else row.get(key, "")) for key in fields})
    return output.getvalue().encode("utf-8-sig")


def render_review_summary(review: dict, language: str = "ko") -> None:
    st.markdown("### " + _l("성분별 독성 데이터 지도", "Compound toxicology data map", language))
    identity = review["identity"]
    st.caption(" · ".join(str(x) for x in [review["compound_name"], f"CID {identity['cid']}" if identity.get("cid") else "",
                                          identity.get("molecular_formula", "")] if x))
    columns = st.columns(3)
    for column, metric in zip(columns, ("NOAEL", "LOAEL", "LD50")):
        values = [m for m in review["measurements"] if m["metric"] == metric]
        label = _l("미확인", "Not identified", language)
        if len(values) == 1:
            label = measurement_display_value(values[0])
        elif values:
            label = _l(f"{len(values)}건의 수치", f"{len(values)} separate values", language)
        column.metric(metric, label)
        if len(values) == 1:
            row = values[0]
            kind = _l("예측값 · 미측정", "Predicted · not measured", language) if row["evidence_kind"] == "predicted" else _l("원문 보고 · 검증 필요", "Source-reported · verify", language)
            column.caption(kind + " · " + " / ".join(str(row[k]) for k in ("species", "route", "duration")))
            if not row["context_complete"]:
                column.caption(_l("시험 조건 미확인", "Study context incomplete", language))
        elif values:
            count = sum(row["evidence_kind"] == "predicted" for row in values)
            column.caption(_l(f"예측 {count}건 포함 · 시험별 원문 확인", f"Includes {count} predicted · inspect each source", language))
    st.caption(_l("원문 보고값·예측값을 구분합니다. 시험별 조건이 다르며 사람 안전용량으로 환산하지 않습니다.",
                  "Source-reported and predicted values are distinguished, kept study-specific and not converted to a human safe dose.", language))
    # A single overview is readable at full width; detailed figures live in the
    # existing twelve-domain atlas directly below.
    png = _figure(_payload(review), "all", language)
    st.image(png, caption=_l("자료가 없는 영역도 표시됩니다. 개수와 색은 독성 강도를 뜻하지 않습니다.",
                            "Missing domains remain visible. Counts and colors do not represent toxicity severity.", language), use_container_width=True)
    with st.expander(_l("시험별 수치·원문 출처", "Study values and original sources", language), expanded=False):
        if not review["measurements"]:
            st.info(_l("확인된 수치가 없습니다. 원문 보고서를 업로드하면 명시된 NOAEL·LOAEL 등을 추가로 표시합니다.",
                       "No explicit values were identified. Upload an original report to display its labelled NOAEL, LOAEL and other values.", language))
        for index, row in enumerate(review["measurements"], 1):
            metric = row.get("metric_label") or row["metric"]
            st.markdown(f"**{index}. {escape(metric)} · {escape(measurement_display_value(row))}**")
            st.caption(" · ".join(str(row[k]) for k in ("species", "route", "duration", "evidence_kind")))
            st.text(row["source_excerpt"])
            if row.get("source_context") and row["source_context"] != row["source_excerpt"]:
                st.text(row["source_context"])
            st.caption(row.get("source_name", ""))
            url = row.get("source_url") or row.get("pubchem_url")
            if url:
                st.link_button(_l("원문", "Source", language), url, key=f"tox_value_source_{index}")
            for warning in row.get("warnings", []):
                st.caption(str(warning))
        st.download_button(_l("독성 수치 CSV", "Toxicology values CSV", language), _csv_bytes(review["measurements"]),
                           file_name="toxicology_study_values.csv", mime="text/csv", key="tox_values_csv")
        st.download_button(_l("전체 데이터·출처 JSON", "Data and provenance JSON", language),
                           json.dumps(review, ensure_ascii=False, indent=2, allow_nan=False).encode(),
                           file_name="toxicology_review.json", mime="application/json", key="tox_data_json")
    with st.expander(_l("어떤 시험을 검토할까요?", "Which studies should be reviewed?", language), expanded=False):
        st.caption(" · ".join(f"{key}: {value or '—'}" for key, value in review["context"].items()))
        st.caption(_l("개발 맥락에 따른 설계 초안입니다. 법정 필수시험 확정이나 시험 면제를 뜻하지 않습니다. NAM은 해당 사용 목적에 맞는 검증이 필요합니다.",
                      "A context-dependent design draft, not a mandatory battery or waiver. NAMs need validation for their intended use.", language))
        statuses = {"context_needed": _l("조건 입력 필요", "Context needed", language),
                    "review_first": _l("우선 설계 검토", "Prioritize design review", language),
                    "data_review": _l("자료·기전 검토", "Review evidence and mechanism", language)}
        for item in review["study_plan"]:
            profile = PROFILE_BY_KEY[item["endpoint_key"]]
            st.markdown(f"**{profile.en if language == 'en' else profile.ko} · {statuses[item['status']]}**")
            st.caption(item[f"title_{language}"] + " · " + item[f"reason_{language}"])
    st.download_button(_l("데이터 지도 PNG", "Data map PNG", language), png,
                       file_name="toxicology_overview.png", mime="image/png", key="tox_overview_png")
    if st.button(_l("12개 항목의 데이터 PNG 세트 준비", "Prepare all 12 data PNGs", language), key="tox_prepare_bundle"):
        st.session_state["tox_bundle_payload"] = _payload(review)
    if st.session_state.get("tox_bundle_payload") == _payload(review):
        st.download_button(_l("데이터 PNG·원자료 ZIP 받기", "Download data PNGs and sources ZIP", language),
                           _bundle(_payload(review), language), file_name="toxicology_visual_data.zip",
                           mime="application/zip", key="tox_bundle_download")


def render_endpoint_data(review: dict, endpoint_key: str, language: str, widget_key: str) -> None:
    payload = _payload(review, endpoint_key)
    png = _figure(payload, endpoint_key, language)
    play = st.checkbox(_l("그림으로 순서 설명 재생", "Play the visual explanation", language), value=False,
                       key=f"tox_animate_{widget_key}_{endpoint_key}")
    if play:
        animation = _figure(payload, endpoint_key, language, True)
        static_url = "data:image/png;base64," + base64.b64encode(png).decode()
        animation_url = "data:image/png;base64," + base64.b64encode(animation).decode()
        alt = escape(_l("원문 → 시험별 수치 → 평가 계획 → 출처 확인", "Sources → study values → study plan → provenance", language))
        st.markdown(f'<picture><source media="(prefers-reduced-motion: reduce)" srcset="{static_url}">'
                    f'<img src="{animation_url}" alt="{alt}" style="width:100%;height:auto;border-radius:18px"></picture>',
                    unsafe_allow_html=True)
        st.download_button(_l("설명 애니메이션 PNG", "Explanatory animated PNG", language), animation,
                           file_name=f"{endpoint_key}_explanation.apng", mime="image/apng", key=f"tox_apng_{widget_key}_{endpoint_key}")
    else:
        st.image(png, use_container_width=True)
    st.download_button(_l("이 성분·항목의 데이터 PNG", "This compound/domain data PNG", language), png,
                       file_name=f"{endpoint_key}_toxicology.png", mime="image/png", key=f"tox_png_{widget_key}_{endpoint_key}")
    sources = [f for f in review["findings"] if endpoint_key in f.get("endpoint_keys", [])]
    with st.expander(_l(f"원문 확인 · {len(sources)}건", f"Original excerpts · {len(sources)}", language), expanded=False):
        for index, source in enumerate(sources, 1):
            st.caption(f"{index}. {source.get('heading', '')} · {source.get('source_name', '')}")
            st.text(source["text"])
            if source.get("study_context") and source["study_context"] != source["text"]:
                st.text(source["study_context"])
            url = source.get("source_url") or source.get("pubchem_url")
            if url:
                st.link_button(_l("자료 출처", "Reference source", language), url,
                               key=f"tox_source_{widget_key}_{endpoint_key}_{index}")
