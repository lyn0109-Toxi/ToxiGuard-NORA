"""Read-only molecular graph validation and structure-specific assay views."""
import streamlit as st

from .translated_widgets import translated_choice
from . import graph_nams as g
from .graph_visuals import ARMS, MODES, NAMES, READOUTS, comparison_png, candidate_png, pct
from .nam_workbench import ERRORS, _bytes
from .nme_workbench import _cl, _interval, _local


def _sources(t):
    for k,(a,b) in g.AIDS.items():
        st.markdown("**"+t(*NAMES[k])+"**　"+"　/　".join(
            f"[{t(*READOUTS[k][i])} · {aid}]({g.URLS[aid]})" for i,aid in enumerate((a,b))))
    st.caption(t("HepG2와 HEK293에서 측정한 막 손상과 ATP 감소는 서로 다른 반응입니다. HEK293은 신장 근위세뇨관 모델과 다릅니다. hERG와 AChE는 각각 채널·효소 신호입니다.",
                 "Membrane damage and ATP loss are different readouts. HEK293 does not model proximal tubules. hERG and AChE report channel and enzyme activity."))


def _detail(t,rep,arm,rows):
    clinical = g.is_fda(rep["mode"])
    table = []
    for k,m in rep["metrics"].items():
        for name in ("baseline",arm):
            a=m[name]
            label = t("지문","Fingerprint") if name=="baseline" and not clinical else t(*ARMS[name])
            table.append({t("분야","Area"):t(*NAMES[k]),t("모델","Model"):label,
                          t("정확도","Accuracy"):pct(a["accuracy"]),t("균형정확도","Balanced accuracy"):pct(a["balanced_accuracy"]),
                          t("민감도","Sensitivity"):pct(a["sensitivity"]),t("특이도","Specificity"):pct(a["specificity"]),
                          "AUROC":round(a["auroc"],3),"AP":round(a["average_precision"],3),
                          t("균형정확도 차이 95% 구간 (%p)","Δ balanced accuracy 95% CI (pp)"):_interval(a["balanced_accuracy_delta_ci"]) if name==arm else "—"})
    st.dataframe(table,hide_index=True,width="stretch")
    st.caption(t("같은 골격을 단위로 1,000회 복원추출했습니다. 구간은 기준 모델과의 차이이며 개별 예측의 신뢰도가 아닙니다.",
                 "Intervals use 1,000 paired scaffold resamples. They describe model differences, not individual confidence."))
    if rep["mode"] in ("alternate","unseen"):
        st.markdown("**"+t("두 시험법의 실측값이 모두 있는 물질","Both assay calls available")+"**")
        st.dataframe([{t("분야","Area"):t(*NAMES[k]),t("두 결과 연결","Paired"):m["paired"],
                       t("판정 일치","Agree"):m["concordant"],t("판정 불일치","Disagree"):m["paired"]-m["concordant"],
                       t("FDA 분류군과 골격 중복","Shared FDA scaffolds (rows)"):m["overlap_fda"]}
                      for k,m in rep["metrics"].items()],hide_index=True,width="stretch")
        st.caption(t("실측끼리의 비교입니다. 두 방법이 모두 음성인 물질도 일치 건수에 포함됩니다.",
                     "Measured calls only. Agreement includes pairs of negatives."))
    if clinical:
        st.caption(t("실측 입력은 HepG2·HEK293의 세포막 손상과 hERG 억제입니다. 실측 연결군은 전체의 부분집합입니다.",
                     "Assay inputs are HepG2 and HEK293 membrane damage and hERG inhibition. Matched drugs are a subset of all drugs."))


def _cases(t,rep,arm,rows):
    mode = rep["mode"]
    clinical = g.is_fda(mode)
    a,b = st.columns(2)
    area = translated_choice(a.selectbox, t("검토 분야","Review area"),list(rep["metrics"]),
                       format_func=lambda k:t(*NAMES[k]),key="gn_area")
    filters = {"new":("새 미탐","New misses"),"fp":("오탐","False positives"),
               "fn":("미탐","Misses"),"recovered":("회복한 양성","Recovered positives"),"all":("전체","All")}
    if mode in ("alternate","unseen"):
        filters["discordant"] = ("시험법 간 불일치","Discordant assays")
    selected = translated_choice(b.selectbox, t("사례 유형","Case type"),list(filters),format_func=lambda k:t(*filters[k]),key="gn_filter")
    subset = []
    for r in rows:
        if r["organ"]!=area:
            continue
        y,p,old = r["reference"],r[arm],r["baseline"]
        if not {"all":True,"new":y and old and not p,"fn":y and not p,"fp":not y and p,
                "recovered":y and not old and p,"discordant":r.get("primary_call") is not None and r["primary_call"]!=y}[selected]:
            continue
        item = {t("참조 분류","Reference"):_cl(y,t),t("기준 점수","Baseline"):round(r["baseline_score"],3),
                t("후보 점수","Candidate"):round(r[arm+"_score"],3)}
        if clinical:
            item = {t("의약품","Drug"):r["name"],**item,t("실측","Assay"):_cl(r["nam_call"],t)}
        else:
            item = {"AID":r["aid"],"SID":r["sids"],**item}
            if mode!="primary":
                item[t("학습 시험 실측","Primary call")] = _cl(r["primary_call"],t)
        subset.append(dict(item,SMILES=r["smiles"]))
    st.caption(t(f"선택한 사례 {len(subset):,}건",f"Selected cases · {len(subset):,}"))
    if subset:
        st.dataframe(subset,hide_index=True,width="stretch")


def render_validation(language):
    t = _local(language)
    a,b = st.columns([3,2])
    mode = translated_choice(a.selectbox, t("평가 기준","Reference set"),list(MODES),format_func=lambda k:t(*MODES[k]),key="gn_mode")
    clinical = g.is_fda(mode)
    arms = ["ensemble","graph"]+(["fused"] if clinical else [])
    arm = translated_choice(b.radio, t("비교할 모델","Candidate model"),arms,format_func=lambda k:t(*ARMS[k]),horizontal=True,key="gn_arm")
    try:
        rep = g.report(mode)
        rows = g.assessed(mode)
        png = comparison_png(mode,arm,language)
    except ERRORS:
        st.error(t("시험표와 그래프 모델 버전을 확인하세요.","Check assay and graph model versions."))
        return
    st.image(png,width="stretch")
    if clinical:
        st.caption(t("기존 구조 점수와 그래프·실측 결합 점수를 평균하면 세 장기에서 오탐은 감소하지만 미탐이 증가합니다. 기존 경보와 R0–R5를 유지합니다.",
                     "Averaging existing structure and assay-augmented graph scores reduces false positives but adds misses in all three organs. Existing alerts and R0–R5 stay unchanged."))
    else:
        st.caption(t("구조만 입력한 지문 모델과 그래프 모델의 평균을 앙상블로 표시합니다. 낮은 양성 비율을 고려해 민감도와 특이도의 평균을 비교합니다.",
                     "The ensemble averages fingerprint and graph scores from structure alone. Balanced accuracy averages sensitivity and specificity."))
        if mode!="primary":
            st.caption(t("AChE는 같은 라이브러리에서 측정법만 다릅니다. 별도 시험법의 일치도는 임상 독성 검증과 구분하세요.",
                         "AChE uses different methods on the same library. Cross-assay comparisons cannot validate clinical toxicity."))
        if mode=="unseen":
            st.caption(t("기존 FDA 참조 약물의 골격을 추가로 제외한 부분집합입니다. 전체 결과에 합산하지 않습니다.",
                         "This subset also excludes scaffolds of existing FDA references. Do not add it to the full results."))
    with st.expander(t("정확도·민감도·95% 구간","Accuracy, sensitivity and 95% intervals")):
        _detail(t,rep,arm,rows)
    with st.expander(t("물질별 오류 검토","Compound error review")):
        _cases(t,rep,arm,rows)
    with st.expander(t("시험 원자료와 검증 방법","Sources and methods")):
        _sources(t)
        st.markdown(" · ".join(f"[{k}]({v})" for k,v in rep["organ_sources"].items()))
        st.caption(t("시험 예측은 1,581개 구조로 학습했습니다. 시험군과 골격을 공유하지 않습니다. FDA 분류는 별도 모델로 기존 5분할을 사용했습니다. 경계값은 0.50입니다.",
                     "Assay models use 1,581 training structures with no test scaffold overlap. Separate FDA models use the original five folds. Cutoff 0.50."))
    prefix = "NTR_graph_"+mode
    a,b,c = st.columns(3)
    a.download_button(t("비교 그림 PNG","Comparison PNG"),png,prefix+"_"+arm+".png","image/png",key="gn_png")
    b.download_button(t("전체 결과 CSV","All results CSV"),g.nam.export(rows),prefix+".csv","text/csv",key="gn_csv")
    c.download_button(t("검증 지표 JSON","Study metrics JSON"),_bytes(rep),prefix+".json","application/json",key="gn_json")


def render_screen(run,language,key):
    t = _local(language)
    if not st.checkbox(t("그래프 모델과 공개 시험 8종 보기","Graph model and eight public assays"),key=key+"_enable"):
        return
    try:
        result = g.screen(run)
        png = candidate_png(result,language)
    except ERRORS:
        st.warning(t("단일 성분 구조와 적용 범위, 저장된 모델 버전을 확인하세요.","Check single analyte, applicability and saved model version."))
        return
    with st.container(border=True):
        st.image(png,width="stretch")
        st.caption(t("점수는 첫 시험 신호에 대한 구조 모델의 평균입니다. 학습 골격이면 점수를 숨깁니다. 유사도 0.35 미만, 측정법 간 차이, 예측과 첫 시험의 불일치가 있으면 해석을 보류합니다.",
                     "Scores average two structure models for the first assay. Training scaffold scores are hidden. Low similarity (<0.35), discordant assays or disagreement with the first assay defer interpretation."))
        with st.expander(t("모델 점수와 출처 번호","Model scores and substance identifiers")):
            st.dataframe([{t("분야","Area"):t(*NAMES[r["organ"]]),
                           **{t(*ARMS[a]) if a!="baseline" else t("지문","Fingerprint"):round(r["scores"][a],4) if r["scores"] else None for a in g.ARMS},
                           "SID 1":r["primary"]["sids"],"SID 2":r["alternate"]["sids"]} for r in result["results"]],
                         hide_index=True,width="stretch")
            _sources(t)
        a,b=st.columns(2)
        a.download_button(t("시험 비교 PNG","Assay panel PNG"),png,"NTR_graph_panel.png","image/png",key=key+"_png")
        b.download_button(t("시험 비교 JSON","Assay panel JSON"),_bytes(result),"NTR_graph_panel.json","application/json",key=key+"_json")
