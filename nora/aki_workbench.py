"""External controls, fixed-budget ranking and original cell readouts."""
import streamlit as st
from . import aki, aki_visuals as v
from .translated_widgets import translated_choice
from .nam_workbench import ERRORS, _bytes
from .nme_workbench import _local, _interval


def _downloads(prefix, count, items):
    for col, (label, ext, data, mime) in zip(st.columns(len(items)), items, strict=True):
        col.download_button(f"{label} · {count}", data, prefix+"."+ext, mime,
                            key=prefix+"_"+ext, on_click="ignore")


def _comparison(language, t):
    left, right = st.columns([3, 2])
    mode = translated_choice(left.selectbox, t("신장 비교 자료", "Renal reference set"), list(aki.MODES),
                             format_func=lambda k: t(*v.MODES[k]), key="aki_mode")
    b = translated_choice(right.radio, t("추가 검토 비율", "Review budget"), aki.BUDGETS,
                          format_func=lambda k: str(k)+"%", horizontal=True, key="aki_budget")
    rows = aki.cases(mode, b)
    report = aki.report(mode, b)
    m = report["metrics"]
    png = v.comparison(mode, b, language)
    with st.container(key="aki_exports"):
        st.caption(f"{t(*v.MODES[mode])} · {b}% · n = {len(rows)}")
        _downloads(f"NTR_aki_{mode}_{b}_{language}", len(rows), [
            (t("비교 PNG", "Comparison PNG"), "png", png, "image/png"),
            (t("약물 CSV", "Drug CSV"), "csv", aki.nam.export(rows), "text/csv"),
            (t("지표 JSON", "Metrics JSON"), "json", _bytes(report), "application/json")])
    st.image(png, width="stretch")
    st.caption(t("경보가 없는 약물에 선택한 비율을 적용해 분할별로 소수점을 버립니다. 각 방식은 같은 수의 약물을 검토합니다.",
                 "Take the selected share of unflagged drugs, rounded down per fold. The three strategies have equal workloads."))
    if mode == "renal":
        st.caption(t("OMOP와 DIRIL은 분류 기준이 다릅니다. 기존 모델이 양성 7건 중 2건을 놓쳤습니다. 외부 성능 개선은 확인되지 않았습니다.",
                     "OMOP and DIRIL differ. Two of seven positive controls were missed at baseline. Improvement remains unconfirmed."))
    with st.expander(t("놓친 양성과 추가 검토 약물", "Missed positives and additional reviews"), expanded=True):
        options = {k: t(*v.LABELS[k]) for k in aki.RANK}
        arm = translated_choice(st.radio, t("검토 방식", "Review method"), list(options),
                                format_func=options.get, horizontal=True, key="aki_method")
        def status(r):
            if r["reference"]:
                return t("추가 검토로 발견", "Recovered") if r[arm] else t("미탐 유지", "Still missed")
            return t("음성 추가 검토", "Negative added")
        shown = [r for r in rows if not r["baseline"] and (r["reference"] or r[arm])]
        if shown:
            st.dataframe([{t("약물", "Drug"): r["name"], t("추가 검토 결과", "Review outcome"): status(r),
                           t("기존 점수", "Baseline score"): round(r["baseline_score"], 3),
                           t("범위", "Domain"): t("안", "Inside") if r["inside"] else t("밖", "Outside"),
                           t("출처 ID", "Source ID"): r["source_ids"]} for r in sorted(shown, key=lambda r: -r["reference"])],
                         hide_index=True, width="stretch")
        else:
            st.info(t("이 조건에서 표시할 사례가 없습니다.", "No cases for these settings."))
    with st.expander(t("검증 방법과 대조군 선별", "Methods and control selection")):
        st.dataframe([{t("방식", "Strategy"): t(*v.LABELS[k]), t("정확도", "Accuracy"): v.pct(m[k]["accuracy"]),
                       t("균형정확도 차이 95% 구간 (%p)", "Δ balanced accuracy 95% CI (pp)"):
                       _interval(m[k]["balanced_accuracy_delta_ci"]) if k != "baseline" else "—"}
                      for k in aki.ARMS], hide_index=True, width="stretch")
        st.caption(t("골격 단위 1,000회 짝지은 재표집입니다. 양성·음성이 모두 있는 반복이 900회 미만이면 구간을 생략합니다.",
                     "1,000 paired scaffold draws with fixed decisions. At least 900 two-class draws are required for intervals."))
        st.caption(t("OMOP 88건과 EU-ADR 10건에서 기존 신장 자료와 겹친 48건 및 식별·지원 조건 미충족 19건을 제외했습니다. 최종 31건은 모두 OMOP입니다.",
                     "88 OMOP and 10 EU-ADR pairs. Excluded 48 overlapping kidney records and 19 identity or support failures. All 31 retained pairs are OMOP."))
        st.markdown(" · ".join(f"[{key}]({aki.SOURCES[key]})" for key in ("OMOP", "EU-ADR", "DIRIL", "OHDSI")))
        st.download_button(t("전체 선별 기록 CSV · 98", "Screening audit CSV · 98"), aki.nam.export(aki.audit()),
                           "NTR_aki_audit_98.csv", "text/csv", key="aki_audit", on_click="ignore")


def _measurements(language, t):
    choice = translated_choice(st.radio, t("세포 생존율 지표", "Viability endpoint"), ["ic10", "ec50"],
                               format_func=str.upper, horizontal=True, key="aki_endpoint")
    png = v.heatmap(choice, language)
    data = [x for x in aki.measurements() if x["endpoint"] == choice.upper()]
    with st.container(key="aki_exports"):
        st.caption(t("12개 약물 · 8개 신장 유래 세포 조건과 HepG2 비교군", "12 drugs · 8 kidney-derived conditions and HepG2 comparator"))
        _downloads(f"NTR_viability_{choice}_{language}", len(data), [
            (choice.upper()+" PNG", "png", png, "image/png"),
            (choice.upper()+" CSV", "csv", aki.nam.export(data), "text/csv")])
    st.image(png, width="stretch")
    st.caption(t("IC10은 생존율 10% 감소 농도, EC50은 반최대 효과 농도입니다. 상한은 회색입니다. 이 값은 사람의 신장손상 분류나 모델 학습에 쓰지 않았습니다.",
                 "IC10 indicates 10% inhibition and EC50 a half-maximal effect. Grey cells mark the ceiling. These measurements were excluded from training and human injury labels."))
    st.caption(t("8종은 이름과 CAS로 조회한 구조가 일치합니다. 백금 화합물 2종, 겐타마이신, 스트렙토마이신은 표에서만 제공합니다.",
                 "Eight drugs matched by name and CAS. Two platinum compounds, gentamicin and streptomycin are table-only."))
    st.markdown(f"[Sakolish et al. (2025)]({aki.SOURCES['Sakolish']}) · [Table S1]({aki.SOURCES['S1']}) · CC BY 4.0")


def render_validation(language):
    t = _local(language)
    st.markdown("""<style>
    [data-testid="stApp"][data-test-script-state]:not([data-test-script-state="notRunning"]) .st-key-aki_exports,
    .st-key-aki_exports [data-stale="true"] {visibility:hidden!important;pointer-events:none!important}
    </style>""", unsafe_allow_html=True)
    views = {"controls": t("추가 검토와 미탐", "Review and missed positives"),
             "cells": t("신장세포 실측", "Renal cell measurements")}
    view = translated_choice(st.radio, t("자료 유형", "Evidence type"), list(views),
                             format_func=views.get, horizontal=True, key="aki_view")
    try:
        (_comparison if view == "controls" else _measurements)(language, t)
    except ERRORS:
        st.error(t("신장 원자료와 모델 버전을 확인하세요.", "Check the renal evidence and model release."))


def render_screen(run, language, key):
    t = _local(language)
    show = st.checkbox(t("공개 신장 대조 기록과 세포 실측", "Public renal controls and cell measurements"), key=key)
    try:
        # The cheap lookup only triggers verification. Never display an unverified hit.
        if not show and not any(r["status"] == "eligible" and r["reference"]
                                and r["smiles"] == run["structure"]["canonical_smiles"] for r in aki.audit()):
            return
        data = aki.screen(run)
        png = v.detail(data, language) if show and data["matched"] else None
    except ERRORS:
        st.warning(t("단일 구조와 모델 버전을 확인하세요.", "Check the single structure and model version."))
        return
    control = data["control"]
    if control and control["reference"] and not control["baseline"]:
        st.warning(t(f"{control['name']} · 기존 경보가 없지만 OMOP 급성 신장손상 양성 대조입니다. 원자료를 검토하세요.",
                     f"{control['name']} · No baseline alert. OMOP lists this drug as a positive control for acute renal failure. Review the source."))
    if not show:
        return
    if control:
        label = t("양성 대조", "Positive control") if control["reference"] else t("음성 대조", "Negative control")
        st.markdown(f"**{control['name']} · {label}** · [OMOP {control['source_ids']}]({control['url']})")
        st.caption(t("대조군 분류는 개별 환자의 위험도나 안전성 확정에 사용할 수 없습니다.",
                     "A control label cannot establish individual risk or safety."))
    if not png:
        st.info(t("구조가 일치하는 72시간 세포 실측 자료가 없습니다. 안전성을 판단할 수 없습니다.",
                  "No exact 72-hour assay match. Safety remains undetermined."))
        if not control:
            return
    else:
        st.image(png, width="stretch")
    prefix = f"NTR_kidney_{data['structure_sha256'][:12]}_{language}"
    st.caption(t("내보내기에는 구조 해시와 일치한 공개 약물명이 포함됩니다.",
                 "Exports include a structure digest and matched public drug names."))
    if png:
        st.download_button(t("신장세포 실측 PNG", "Renal cell PNG"), png, prefix+".png", "image/png", key=key+language+"_png")
    st.download_button(t("공개 신장 기록 JSON", "Public renal record JSON"), _bytes(data), prefix+".json",
                       "application/json", key=key+language+"_json")
