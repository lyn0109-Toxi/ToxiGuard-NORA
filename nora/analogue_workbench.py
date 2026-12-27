"""Bilingual validation and evidence explorer for the kidney graph."""
import streamlit as st

from .translated_widgets import translated_choice
from . import renal_analogues as a
from .analogue_visuals import ARMS, MODES, SCOPES, NOTES, chart, card, pct
from .nam_workbench import ERRORS, _bytes
from .nme_workbench import _local, _interval


def render_validation(language):
    t = _local(language)
    left, right = st.columns(2)
    mode = translated_choice(left.selectbox, t("평가군", "Cohort"), list(MODES), format_func=lambda k: t(*MODES[k]), key="analog_mode")
    scope = translated_choice(right.selectbox, t("적용 범위", "Subset"), list(SCOPES), format_func=lambda k: t(*SCOPES[k]), key="analog_scope")
    st.markdown("""<style>
    [data-testid="stApp"][data-test-script-state]:not([data-test-script-state="notRunning"]) .st-key-analog_exports,
    .st-key-analog_exports [data-stale="true"] {visibility:hidden!important;pointer-events:none!important}
    </style>""", unsafe_allow_html=True)
    try:
        rows = a.cases(mode, scope)
        if not rows:
            st.info(t("일치하는 약물이 없습니다.", "No matching drugs."))
            return
        image = chart(mode, scope, language)
        report = a.report(mode, scope)
    except ERRORS:
        st.error(t("그래프 모델과 참조 자료 버전을 확인하세요.", "Check graph and reference versions."))
        return
    prefix = f"NTR_analogues_{mode}_{scope}_{language}"
    with st.container(key="analog_exports"):
        st.caption(t("선택한 평가군 전체", "Entire selected cohort")+" · "+t(*MODES[mode])+" · "+t(*SCOPES[scope]))
        for col, ext, data, mime in zip(st.columns(3), ("png", "csv", "json"),
                (image, a.export(rows), _bytes(report)), ("image/png", "text/csv", "application/json"), strict=True):
            label = t("유사물질", "Analogues")+f" {ext.upper()} · {len(rows)}"
            col.download_button(label, data, prefix+"."+ext, mime, key=prefix+ext, on_click="ignore")
    st.image(image, width="stretch")
    st.caption(t("연구용 비교입니다. 기존 경보를 유지하고, 유사도 기준을 충족한 약물 중 그래프 점수 0.50 이상이며 참조 약물 3개 중 2개 이상이 양성이면 검토 건수에 추가합니다.",
                 "Research only. Retain baseline alerts and count additional reviews when similarity qualifies, graph score ≥ 0.50 and at least two of three analogues are positive."))
    with st.expander(t("민감도·특이도와 불확실성", "Sensitivity, specificity and uncertainty")):
        metrics = report["metrics"]
        st.dataframe([{t("모델", "Model"): t(*ARMS[k]), t("민감도", "Sensitivity"): pct(m["sensitivity"]),
                       t("특이도", "Specificity"): pct(m["specificity"]),
                       t("균형정확도 차이 95% 구간 (%p)", "Δ balanced accuracy 95% CI (pp)"):
                       _interval(m["balanced_accuracy_delta_ci"]) if k != "baseline" else "—"}
                      for k in ARMS for m in [metrics[k]]], hide_index=True, width="stretch")
        st.caption(t("기존 구조 모델과 골격 단위로 1,000회 짝지어 재표집했습니다. 두 분류가 모두 있는 반복이 900회 미만이거나 골격이 하나뿐이면 구간을 생략합니다.",
                     "1,000 paired scaffold draws against baseline. Intervals require multiple scaffolds and 900 draws with both classes."))
    # Stable IDs survive language changes. Put new reviews first.
    items = sorted(rows, key=lambda x: (not x["additional"], not x["supported"], x["name"]))
    labels = [r["name"]+" · "+str(r["source_ids"])+("   + "+t("추가 검토", "Additional review") if r["additional"] else "")
              for r in items]
    pos = translated_choice(st.selectbox, t("약물별 구조와 공개 분류", "Structures and reference labels"), range(len(items)),
                       format_func=labels.__getitem__, key=f"analogue_drug_{mode}_{scope}")
    row = items[pos]
    st.image(card(row, language), width="stretch")
    st.caption(t("선택한 약물의 공개 분류", "Selected drug reference")+" · "+str(row["source"])+" · "+
               (t("양성", "Positive") if row["reference"] else t("음성", "Negative"))+"   /   "+
               t("기존 경보", "Baseline alert")+" · "+(t("있음", "Yes") if row["baseline"] else t("없음", "No")))
    st.markdown(f"[FDA DIRIL]({a.renal.SOURCES['DIRIL']}) · [Shi et al.]({a.renal.SOURCES['Shi']})")


def render_screen(run, language, key):
    t = _local(language)
    if not st.checkbox(t("신장 유사 약물 3개 비교", "Compare three renal analogues"), key=key):
        return
    try:
        data = a.screen(run)
        if not data["neighbors"]:
            st.info(t(*NOTES[data["reason"]]))
            return
        png = card(data, language)
    except ERRORS:
        st.warning(t("구조 또는 모델 버전을 확인하세요.", "Check the structure and model version."))
        return
    st.image(png, width="stretch")
    st.caption(t("해석 보류 · 구조 유사도만으로 독성을 판단할 수 없습니다. 파일에는 구조 해시와 공개 참조 약물이 포함됩니다.",
                 "Decision held. Similarity alone cannot establish toxicity. Files contain a structure digest and public references."))
    prefix = f"NTR_analogues_{data['structure_sha256'][:12]}_{language}"
    left, right = st.columns(2)
    left.download_button(t("유사 약물 PNG", "Analogue card PNG"), png, prefix+".png", "image/png", key=key+language+"png")
    right.download_button(t("유사 약물 JSON", "Analogue card JSON"), _bytes(data), prefix+".json", "application/json", key=key+language+"json")
