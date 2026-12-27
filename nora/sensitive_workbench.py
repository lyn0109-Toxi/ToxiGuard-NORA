"""Streamlit views for benchmark comparisons and local assay review."""
import streamlit as st

from .translated_widgets import translated_choice
from . import sensitive as sc
from .graph_visuals import READOUTS
from .nam_workbench import ERRORS, _bytes
from .nme_workbench import _interval, _local
from .sensitive_visuals import (ARMS, MODES, NAMES, ACTIONS, REASONS, candidate_png,
                                clinical_label, comparison_png, pct)


def _details(report, rows, t):
    table, thresholds = [], []
    for k,m in report["metrics"].items():
        label = "hERG" if k == "herg" else t(*NAMES[k])
        for arm in ARMS:
            if arm not in m:
                continue
            a = m[arm]
            table.append({t("분야","Target"):label,t("비교","Arm"):t(*ARMS[arm]),
                          "FN":a["fn"],"FP":a["fp"],"5FN + FP":a["cost"],
                          t("민감도","Sensitivity"):pct(a["sensitivity"]),t("특이도","Specificity"):pct(a["specificity"]),
                          t("정밀도","PPV"):pct(a["precision"]),t("정확도","Accuracy"):pct(a["accuracy"]),
                          t("균형정확도","Balanced accuracy"):pct(a["balanced_accuracy"]),
                          "Δ 95% (pp)":_interval(a["balanced_accuracy_delta_ci"]),
                          "AUROC":a.get("auroc"),"AUPRC (AP)":a.get("average_precision")})
        for fold,v in report["calibration"][k].items():
            thresholds.append({t("분야","Target"):label,"Fold / AID":fold,t("학습","Train"):v["train"],
                               t("보정","Calibration"):v["n"],t("경계값","Cutoff"):round(v["cutoff"],5),
                               t("보정 민감도","Calibration sensitivity"):pct(v["sensitivity"]),
                               t("탐색 경계값","Exploratory cut"):round(v["specificity_exploratory"]["cutoff"],5)})
    st.dataframe(table,hide_index=True,width="stretch")
    st.caption(t("균형정확도 차이는 첫 모델 대비 %p입니다. 골격 단위로 짝지어 1,000회 복원추출했습니다. 특이도 우선은 주 분석 후 보정군 특이도 80%를 목표로 추가한 탐색 결과입니다.",
                 "Δ compares balanced accuracy with baseline across 1,000 paired scaffold resamples. The 80% calibration specificity floor is post hoc."))
    st.dataframe(thresholds,hide_index=True,width="stretch")
    options = [k for k in ARMS if k in next(iter(report["metrics"].values()))]
    arm = translated_choice(st.selectbox, t("오류 검토 모델","Inspect errors"),options, index=options.index("candidate"),
                       format_func=lambda a:t(*ARMS[a]),key="sc_arm_"+report["mode"])
    cases = [{t("분야","Target"):"hERG" if r["organ"]=="herg" else t(*NAMES[r["organ"]]),
              t("물질 또는 SID","Drug or SID"):r.get("name",r.get("sid")),
              t("오류","Error"):"FN" if r["reference"] else "FP","SMILES":r["smiles"]}
             for r in rows if r[arm]!=r["reference"]]
    st.caption(t(f"오류 {len(cases):,}건 · 처음 100건 표시",f"{len(cases):,} errors · showing first 100"))
    if cases:
        st.dataframe(cases[:100],hide_index=True,width="stretch")


def render_validation(language):
    t = _local(language)
    a,b = st.columns([3,2])
    mode = translated_choice(a.selectbox, t("검증 자료","Evaluation data"),list(MODES),format_func=lambda k:t(*MODES[k]),key="sc_mode")
    target = translated_choice(b.radio, t("보정군 민감도 목표","Calibration sensitivity target"),sc.TARGETS,index=1,
                     format_func=lambda v:f"{v}%",horizontal=True,key="sc_target")
    try:
        report = sc.report(mode,target)
        png = comparison_png(mode,target,language)
        rows = sc.assessed(mode,target)
    except ERRORS:
        st.error(t("비교 모델과 시험표 버전을 확인하세요.","Check model and assay releases."))
        return
    st.image(png,width="stretch")
    patch = "herg" in report["metrics"]
    if patch:
        st.caption(t("기존 hERG 시험에서 정한 기준을 별도 패치클램프에 적용했습니다. 첫 행은 지문 모델입니다. 0~100% 자료는 전체의 일부입니다.",
                     "Cutoffs from the original assay are applied to external patch-clamp measurements. The first row is the fingerprint baseline. The bounded sample is a subset."))
    else:
        st.caption(t("보정 목표는 평가 성능을 보장하지 않습니다. 오탐이 늘어 기존 경보와 R0–R5를 유지합니다. 고정 시험군과 5분할 자료는 중복됩니다.",
                     "Targets apply to calibration only. Extra false alarms preclude replacement of current alerts and R0–R5. The two drug cohorts overlap."))
        if mode=="oof":
            st.caption(t("5분할에서는 90%, 95%, 98% 모두 같은 경계값이 선택됩니다.",
                         "In five-fold validation all three targets select the same cutoffs."))
    with st.expander(t("모델별 오류·95% 구간·경계값","Errors, intervals and cutoffs")):
        _details(report,rows,t)
    with st.expander(t("자료 출처와 가정","Provenance and assumptions")):
        st.caption(t("미탐 비용 5배는 비교용 가정입니다. 90%와 98%는 탐색용입니다. 기존 모델과 동등 가중·양성 5배 모델의 기본 경계값은 0.50입니다.",
                     "A 5:1 miss cost is an assumption. The 90% and 98% targets are exploratory. Default cutoff is 0.50 for baseline, equal and 5x weights."))
        if patch:
            st.caption(t("공개 SID 4,000개 중 기존 골격 427개, 다성분 176개, 구조 계열 미확정 49개를 제외했습니다. S1 차단제 8,723건 모두 S2의 10 µM 원값이 -50 미만입니다. 억제율은 원값의 부호를 반전했습니다.",
                         "Of 4,000 SIDs, 427 shared scaffolds, 176 mixtures and 49 unresolved families were excluded. All 8,723 S1 blockers had S2 values below -50 at 10 µM. Inhibition reverses the raw sign."))
        st.markdown(" · ".join(f"[{k}]({v})" for k,v in report["sources"].items()))
    prefix = f"NTR_sensitive_{mode}_{target}"
    a,b,c = st.columns(3)
    a.download_button(t("비교 그림 PNG","Comparison PNG"),png,prefix+".png","image/png",key="sc_png")
    b.download_button(t("전체 사례 CSV","All cases CSV"),sc.nam.export(rows),prefix+".csv","text/csv",key="sc_csv")
    c.download_button(t("검증 지표 JSON","Study metrics JSON"),_bytes(report),prefix+".json","application/json",key="sc_json")


def render_screen(run,language,key):
    t = _local(language)
    if not st.checkbox(t("NAM 시험 검토 순서 보기","Prioritize NAM evidence"),key=key+"_enable"):
        return
    try:
        result = sc.screen(run)
        png = candidate_png(result,language)
    except ERRORS:
        st.warning(t("단일 구조와 저장된 모델 버전을 확인하세요.","Check single structure and model versions."))
        return
    st.image(png,width="stretch")
    st.caption(t("실측 불일치와 활성을 먼저 표시합니다. 동순위는 고정 순서입니다. 적용 범위 밖에서는 의약품 분류 점수를 숨깁니다.",
                 "Discordant assays and activity come first. Ties use fixed order. Drug classification scores are withheld outside the domain."))
    with st.expander(t("검토 사유와 실측 출처","Reasons and assay sources")):
        for r in result["plan"]:
            k = r["organ"]
            st.markdown("**"+t(*NAMES[k])+" · "+t(*REASONS[r["reason"]])+"**  —  "+
                        " · ".join(t(*ACTIONS[a]) for a in r["actions"]))
            st.markdown(" / ".join(f"[{t(*READOUTS[k][i])} · {a['aid']}]({a['url']})"
                                   for i,a in enumerate(r["assays"])))
            info = r["clinical"]
            status = clinical_label(info,t)
            if info and "weighted_score" in info:
                status += t(" · 연구 점수 / 경계값 "," · Research score / cutoff ")+f"{info['weighted_score']:.3f} / {info['cutoff']:.3f}"
                status += t(" · 골격 교차검증"," · Held-out fold") if info["fold"]!="frozen" else t(" · 고정 모델"," · Fixed model")
            st.caption(status)
        st.caption(t("모델 점수는 발생 확률과 구분하세요. 미탐 비용을 5배로 가정한 비교 점수만으로 시험 순서를 높이지 않습니다.",
                     "Scores are not event probabilities. The experimental 5x cost score alone cannot raise priority."))
    a,b = st.columns(2)
    a.download_button(t("검토 순서 PNG","Priority PNG"),png,"NTR_priority.png","image/png",key=key+"_png")
    b.download_button(t("검토 근거 JSON","Priority evidence JSON"),_bytes(result),"NTR_priority.json","application/json",key=key+"_json")
