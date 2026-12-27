"""Streamlit UI for the external QT challenge. Read-only and session-scoped."""
import streamlit as st

from .translated_widgets import translated_choice
from . import qt_exposure as qt
from .nme_workbench import _local
from .nam_workbench import ERRORS,_bytes
from .qt_visuals import LABELS,scores_png,validation_png,pct


def _notice(t):
    st.warning(t("유리 Cmax를 추가하면 결합시험까지 사용한 모델보다 오탐과 미탐이 늘었습니다. 기존 경보와 R0-R5를 유지합니다.",
                 "Adding free Cmax increased false positives and misses vs binding alone. Original alerts and R0-R5 are unchanged."))


def _manual(t,run,key):
    st.caption(t("공개 데모에는 공개 자료만 입력하세요. 입력 자료는 프로젝트에 저장되지 않습니다.",
                 "Use public data in the demo. Inputs stay out of the project."))
    human = st.checkbox(t("사람 유리 Cmax 자료 있음","Human free Cmax available"),key=key+"_has_pk")
    a,b,c = st.columns([1,2,2])
    q = a.selectbox(t("한정 기호","Qualifier"),["=",">"],key=key+"_q")
    v = b.number_input(t("hERG 결합 IC50 (µM)","Binding IC50 (µM)"),value=None,format="%.8f",key=key+"_ic")
    free = c.number_input(t("사람 유리 Cmax (µM)","Human free Cmax (µM)"),value=None,format="%.8f",key=key+"_pk") if human else None
    a,b = st.columns(2)
    src = a.text_input(t("시험 출처와 위치","Assay source and location"),max_chars=300,key=key+"_source")
    pk = b.text_input(t("노출 출처와 위치","Exposure source and location"),max_chars=300,key=key+"_exposure") if human else ""
    if not src.strip() or not v or v<=0 or (human and (not pk.strip() or not free or free<=0)):
        st.caption(t("선택한 항목에 양수와 출처를 입력하세요.","Provide positive values and sources for selected inputs."))
        return None
    record = dict(structure_sha256=run["structure_sha256"],assay="SPD_3081",unit="uM",qualifier=q,
                  ic50_uM=v,free_cmax_uM=free,exposure="human_free_cmax" if human else "unavailable",
                  assay_source=src,exposure_source=pk)
    if st.checkbox(t("동일 물질, SPD 3081에 해당하는 결합시험과 단위를 확인했습니다. 노출은 사람 유리 Cmax만 사용했습니다.",
                     "I confirmed the analyte, SPD 3081 binding method and units. Any exposure is human free Cmax."),
                   key=key+"_confirm_"+qt.digest(record)):
        return dict(record,confirmed=True)
    return None


def render_candidate(run,language,key):
    t = _local(language)
    if not st.checkbox(t("QT 결합 ML 연구 점수 비교","Compare QT fusion research scores"),key=key+"_enabled"):
        return
    _notice(t)
    manual = None
    if st.checkbox(t("결합시험 직접 입력 · 노출 선택","Enter binding with optional exposure"),key=key+"_manual"):
        manual = _manual(t,run,key)
        if not manual:
            return
    try:
        info = qt.screen(run,manual)
    except ERRORS:
        st.warning(t("입력 자료와 출처를 확인하세요. 하한만 있을 때는 10 µM 미만 여부가 확정돼야 합니다.",
                     "Check sources and values. A lower bound must resolve the 10 µM category."))
        return
    if info["held"]:
        messages = {
            "development":t("학습 자료와 같은 구조군 또는 골격이어서 점수를 보류합니다.",
                            "A development family or scaffold overlaps. Scores withheld."),
            "measurement":t("공개 실측 자료가 부족합니다. 결합시험을 직접 입력할 수 있습니다.",
                            "Insufficient public data. A binding measurement may be entered manually."),
            "range":t("구조 특성 또는 사람 노출값이 학습 범위를 벗어나 점수를 보류합니다.",
                      "Structure or exposure falls outside training ranges. Scores withheld."),
            "unsupported":t("지원 범위 밖의 구조입니다.","Structure is unsupported.")}
        st.info(messages[info["held"]])
        return
    m = info["measurements"]
    name = t("직접 입력","Manual record") if manual else m["name"].capitalize()
    exposure = (t("유리 Cmax","Free Cmax")+f' {m["free_cmax_uM"]:.5g} µM' if info["exposure_used"]
                else t("노출 자료 미사용","No exposure used"))
    st.caption(f'{name}  ·  IC50 {m["qualifier"]} {m["ic50_uM"]:.5g} µM  ·  '+exposure)
    st.image(scores_png(info["scores"],name,language),width="stretch")
    st.caption(t("하한은 결합 활성 구분에만 사용합니다. 사용자가 확인한 자료의 진위는 별도 검토가 필요합니다.",
                 "Lower bounds inform categories only. User-confirmed sources require separate review."))
    st.download_button(t("QT 연구 점수 JSON","QT research scores JSON"),_bytes(info),"NTR_QT_screen.json",
                       "application/json",key=key+"_download")


def _case(t,rows,language,mode):
    groups = {"added":t("새 미탐","New misses"),"missed":t("모든 미탐","All misses"),
              "fp":t("오탐","False positives"),"all":t("전체","All")}
    a,b = st.columns(2)
    kind = translated_choice(a.selectbox, t("세 입력 결합 결과","All-input result"),list(groups),format_func=groups.get,
                       key="qt_filter_"+mode)
    subset = [r for r in rows if kind=="all" or (
              kind=="fp" and not r["reference"] and r["combined"]) or (
              kind in ("missed","added") and r["reference"] and not r["combined"] and
              (kind=="missed" or r["baseline"]))]
    if not subset:
        st.info(t("조건에 맞는 사례가 없습니다.","No matching cases."))
        return
    by_name = {r["name"].capitalize()+" · "+str(r["source_row"]):r for r in subset}
    selected = b.selectbox(t("약물과 DIQT 행","Drug and DIQT row"),sorted(by_name),key="qt_case_"+mode+kind)
    r = by_name[selected]
    st.image(scores_png(r,r["name"].capitalize(),language),width="stretch")
    label = t("QT 연장 우려군","QT concern") if r["reference"] else t("우려 없음 분류군","No-concern group")
    scope = t("학습 범위 안","Within training range") if r["inside"] else t("학습 범위 밖","Outside training range")
    st.caption(f'{label} · {scope} · IC50 {r["qualifier"]} {r["ic50_value_or_limit_uM"]:.5g} µM · '+
               t("유리 Cmax","Free Cmax")+f' {r["free_cmax_uM"]:.5g} µM · SPD {r["assay_row"]} / {r["exposure_row"]}')


def render_validation(language):
    t = _local(language)
    mode = translated_choice(st.radio, t("시험값 사용 기준","Assay interpretation"),qt.MODES,horizontal=True,
                    format_func=lambda x:t("결합 활성 구분","Binding category") if x=="category" else
                    t("IC50 점추정치만","IC50 points only"),key="qt_analysis")
    report = qt.receipt(mode)
    s = report["metrics"]
    n,h = s["n"],report["training"]["n"]
    st.caption(t(f"학습 {h}개 · 외부 평가 {n}/255개 · 학습 범위 안 {s['inside']}개 · 하한 자료 {report['lower_bounds']}개",
                 f"Training {h} · External {n}/255 · Within range {s['inside']} · Bounds {report['lower_bounds']}"))
    png = validation_png(mode,language)
    st.image(png,width="stretch")
    _notice(t)
    _case(t,qt.eligible(mode),language,mode)
    with st.expander(t("판정 기준과 불확실성","Definitions and uncertainty")):
        st.write(t("학습 기준은 두 공개 자료의 부정맥 위험 분류입니다. 학습과 이전 심장 비교 자료의 골격을 제외하고 "
                   "새 자료의 의약품 라벨상 QT 연장 우려와 대조했습니다. 임상 발생률을 검증한 결과가 아닙니다.",
                   "Training used two TdP references. We excluded prior cardiac scaffolds and compared against QT labeling concern. "
                   "The analysis does not measure clinical incidence."))
        st.caption(t("주 분석은 IC50 < 10 µM 여부만 사용합니다. 보조 분석은 IC50 점추정치를 사용하며 표본이 중복됩니다. "
                     "연구 점수 기준은 0.5입니다. 농도 기준은 임상 안전역이 아닙니다.",
                     "Primary analysis uses IC50 < 10 µM. Secondary analysis uses point values in a subset. "
                     "Score cutoff 0.5. Neither boundary defines safety."))
        rows = []
        for k in qt.ARMS:
            b = s[k]
            ci = b["balanced_accuracy_delta_ci"]
            rows.append({t("모델","Model"):t(*LABELS[k]),t("민감도","Sensitivity"):pct(b["sensitivity"]),
                         t("특이도","Specificity"):pct(b["specificity"]),t("정확도","Accuracy"):pct(b["accuracy"]),
                         t("기존 대비 균형정확도 차이 95% 구간","95% CI vs prior"):"—" if not ci or k=="baseline"
                         else f'{ci[0]*100:+.1f} ~ {ci[1]*100:+.1f} %p'})
        st.dataframe(rows,hide_index=True,width="stretch")
        other = report["other_panel_disjoint"]["n"]
        p = report["transitions"]["mcnemar_p"]
        st.caption(t(f"다른 장기 검증 자료의 골격까지 제외하면 {other}개입니다. 골격 단위 1,000회 재표집 · 기존 대비 세 입력 결합 McNemar p={p:.3f}",
                     f"{other} remain after excluding other validation panels. 1,000 scaffold resamples · McNemar vs prior p={p:.3f}"))
        st.markdown("　·　".join(f"[{k.upper()}]({url})" for k,url in qt.SOURCES.items()))
    a,b,c = st.columns(3)
    prefix = "NTR_QT_"+mode
    a.download_button(t("QT 비교 PNG","QT comparison PNG"),png,prefix+".png","image/png",key="qt_png")
    b.download_button(t("255건 검토 CSV","255-row audit CSV"),qt.export(mode),prefix+".csv","text/csv",key="qt_csv")
    c.download_button(t("QT 통계 JSON","QT metrics JSON"),_bytes(report),prefix+".json","application/json",key="qt_json")
