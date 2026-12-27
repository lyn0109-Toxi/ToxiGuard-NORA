"""Read-only public lookup and external checks. All candidate processing stays local."""
import json
from collections import Counter
import streamlit as st

from .translated_widgets import translated_choice
from . import exposure_validation as ev
from .exposure_visuals import comparison_png,case_png,title
from .nme_workbench import _local


def encoded(report):
    return json.dumps(report,ensure_ascii=False,allow_nan=False,indent=2).encode()


def _case(report,language,key):
    t = _local(language)
    items = report["measurements"]
    if not items:
        st.info(t("동일 구조의 공개 노출 자료가 없습니다. 근거 부족은 안전을 뜻하지 않습니다.",
                  "No exact public exposure match. Missing evidence does not establish safety."))
        return
    png = case_png(report,language)
    st.image(png,width="stretch")
    citations = []
    for organ,r in items.items():
        source = "SPD" if organ=="cardiac" else "DILImap"
        a = str(r.get("assay_row") or "—")
        citations.append(f'[{source}]({ev.SOURCES[organ]})  ·  '+t("시험 행 ","Assay row ")+a+
                         t(" / 노출 행 "," / exposure row ")+str(r["exposure_row"]))
    st.caption("　 · 　".join(citations))
    left,right = st.columns(2)
    left.download_button(t("노출 비교 PNG","Exposure PNG"),png,"NTR_exposure.png","image/png",key=key+"_png")
    right.download_button(t("농도·출처 JSON","Exposure evidence JSON"),encoded(report),
                          "NTR_exposure.json","application/json",key=key+"_json")


def render_screen(run,language,key):
    t = _local(language)
    if not st.checkbox(t("사람 Cmax와 실측농도 비교","Compare human Cmax with measurements"),key=key+"_enable"):
        return
    try:
        report = ev.screen(run)
    except (ValueError,RuntimeError,KeyError,TypeError,OSError):
        st.warning(t("단일 구조와 모델 버전을 확인한 후 다시 예측해 주세요.",
                     "Review the single structure and model version, then run prediction again."))
        return
    _case(report,language,key)
    from .qt_workbench import render_candidate
    render_candidate(run,language,key+"_qt")


def choices():
    items = {s:title(record) for s,record in ev.profiles().items()}
    counts = Counter(items.values())
    for s,name in items.items():
        if counts[name]>1:
            entry = ev.profiles()[s]
            tag = ("SPD "+str(entry["cardiac"]["drugcentral"]) if "cardiac" in entry
                   else "DILImap "+str(entry["liver"]["identity_row"]))
            items[s] = name+" · "+tag
    return items


def render_validation(language):
    t = _local(language)
    section = translated_choice(st.radio, t("노출 분석","Exposure analysis"),["lookup","ml"],horizontal=True,
                       format_func=lambda x:t("실측 조회","Measurements") if x=="lookup" else
                       t("QT 결합 ML","QT fusion ML"),key="exposure_view")
    if section=="ml":
        from .qt_workbench import render_validation as render_qt
        render_qt(language)
        return
    items = {name:s for s,name in choices().items()}
    names = sorted(items,key=lambda n:(n!="Amiodarone",n.casefold()))
    st.caption(t("심장 결합시험 718건 중 문헌 배수 219건 검산  ·  간세포 IC10과 총 Cmax 142쌍",
                 "219 published ratios checked across 718 binding records  ·  142 hepatocyte IC10 and total Cmax pairs"))
    selected = st.selectbox(t("공개 약물 검색","Find a public drug"),names,key="exposure_example")
    s = items[selected]
    _case(ev.evidence(s),language,"external_case")
    with st.expander(t("구조와 시험 기준","Identity and assay definitions")):
        st.code(s,language=None)
        st.write(t("SPD 3081은 hERG 결합 억제 시험입니다. 이온 전류나 임상 부정맥을 직접 측정하지 않습니다. "
                   "DILImap은 간세포 생존율과 사람 총 노출의 출처입니다. 연구별 용량과 대상군이 다를 수 있습니다.",
                   "SPD 3081 measures hERG binding inhibition. Ion current and clinical events require separate evidence. "
                   "DILImap provides hepatocyte viability and total exposure. Dosing and populations may differ."))
    st.divider()
    strict = translated_choice(st.radio, t("중복 골격 제외 범위","Scaffold exclusions"),[False,True],
                      format_func=lambda x:t("기존 검증 전체","Prior validation panels") if x else
                      t("심장 모델 학습군","Cardiac training set"),horizontal=True,key="exposure_strict")
    report = ev.receipt(strict)
    png = comparison_png(strict,language)
    st.image(png,width="stretch")
    st.warning(t("소표본 탐색 결과입니다. 구조 모델과 문헌 배수를 같은 약물에서 비교했습니다. 결합 모델은 재학습하지 않았습니다.",
                 "Exploratory small samples. Structure and publication ratios use matched drugs. The combined model remains unchanged."))
    with st.expander(t("검증 기준과 결과 해석","Methods and interpretation")):
        st.markdown(t("**구조 모델**은 CiPA 28개 약물에서 고정했습니다. 위험 확인군과 신고 신호군을 각각 양성 기준으로 사용했습니다. "
                      "TP·FN은 해당 군을 탐지·누락한 수, FP·TN은 비교군을 양성·음성으로 분류한 수입니다.",
                      "**Structure** uses 28 CiPA drugs. TP and FN count detections and misses of known risk or reporting signals. "
                      "FP and TN count positive and negative calls in the comparator."))
        st.markdown(t("**AUROC**는 두 군을 구별하는 순위 지표입니다. 구조 점수가 높거나 결합 IC50 또는 문헌 배수가 작을수록 위험군 쪽에 배치합니다. "
                      "세로선은 0.5이며 구간은 골격 단위 1,000회 재표집 결과입니다.",
                      "**AUROC** ranks higher structure scores or lower binding IC50 and publication ratios toward the positive group. "
                      "The vertical line marks 0.5. Intervals use 1,000 scaffold resamples."))
        for k,m in report["metrics"].items():
            p = m["paired"]
            label = t("위험 분류","Risk groups") if k=="tdp" else t("신고 신호","Reporting signal")
            ci = p["ci95"].get("ratio_minus_structure")
            st.markdown(f'[{label}]({ev.SOURCES[k]}) · '+t("특성 범위 안 ","In range ")+f'{m["inside"]}/{m["n"]} · '+
                        t("배수와 구조의 AUROC 차이 95% 구간 ","Ratio minus structure AUROC 95% CI ")+
                        (f'{ci[0]:+.3f} – {ci[1]:+.3f}' if ci else "—"))
        c = report["davies_check"]
        st.caption(t(f'Davies 연구 별도 대조  ·  {c["sources"]}건 중 최고 시험농도 {c["max_tested"]}건, 미확인 {c["unverified"]}건 제외. '
                     f'문헌 배수 검산 {c["verified"]}건. 자발 신고는 발생률이나 인과관계를 확정하지 않습니다.',
                     f'Davies cross-check  ·  {c["verified"]}/{c["sources"]} verified. {c["max_tested"]} maximum tested and '
                     f'{c["unverified"]} unverified excluded. Reports do not establish incidence or causality.'))
    x,y,z = st.columns(3)
    rows = [r for k in ev.ARMS for r in ev.audited(k,strict)]
    x.download_button(t("검증 그림 PNG","Comparison PNG"),png,"NTR_external.png","image/png",key="ext26_png")
    y.download_button(t("제외 사유 포함 CSV","Case audit CSV"),ev.nam.export(rows),"NTR_external.csv","text/csv",key="ext26_csv")
    z.download_button(t("검증 결과 JSON","Validation JSON"),encoded(report),"NTR_external.json","application/json",key="ext26_json")
