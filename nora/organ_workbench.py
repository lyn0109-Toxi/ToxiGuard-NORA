"""Streamlit views for organ-specific, session-only research screens."""
import streamlit as st

from .translated_widgets import translated_choice
from . import organ_nams as org
from .nme_workbench import _local, _interval
from .nam_workbench import ERRORS, _bytes
from .organ_visuals import NAMES, validation_png, screen_png, assay_label, pct


def _sources(t):
    st.markdown("[Blinova et al. · Fig. 5A]("+org.SOURCES["cardiac"]+")　·　[Su et al. · HPTC-A]("+
                org.SOURCES["kidney"]+")　·　[PubChem AID 588834]("+org.SOURCES["herg"]+")")
    st.caption(t("심장은 CiPA의 Torsade de Pointes(TdP) 중간·높은 위험군과 낮은 위험군, 신장은 근위세뇨관 손상 여부를 구분합니다. hERG 이온 흐름 시험은 DICTrank 보조 분석에만 사용합니다.",
                 "The cardiac model separates intermediate/high and low CiPA TdP risk. The kidney model addresses proximal tubule injury. hERG flux is evaluated separately against DICTrank."))


def _compare(t,report):
    rows=[]
    for k,s in report["metrics"].items():
        for a in (("structure","baseline","combined") if k=="herg" else ("baseline","combined")):
            arm=s[a]
            title=t("실측 결합","Combined") if a=="combined" else (
                "v0.24" if k=="herg" and a=="baseline" else t("구조","Structure"))
            rows.append({t("대상","Endpoint"):t(*NAMES[k]),t("모델","Arm"):title,
                         t("정확도","Accuracy"):pct(arm["accuracy"]),t("균형정확도","Bal. acc."):pct(arm["balanced_accuracy"]),
                         "AUROC":round(arm["auroc"],3) if arm["auroc"] is not None else None,
                         t("오탐","FP"):arm["fp"],t("미탐","FN"):arm["fn"],
                         t("정확도 차이 95% 구간 (%p)","Δ accuracy 95% CI (pp)"):_interval(arm["accuracy_delta_ci"]) if a=="combined" else "—"})
    st.dataframe(rows,hide_index=True,width="stretch")
    st.caption(t("같은 골격끼리 묶어 1,000회 복원추출했습니다. 유효 반복이 900회 미만이면 구간을 생략합니다. hERG의 비교 기준은 v0.24이며 Tox21이 부족한 경우 기존 구조 점수를 사용합니다.",
                 "1,000 paired scaffold resamples. Intervals require ≥900 draws with both classes. The hERG baseline uses v0.24 with a structure fallback for incomplete panels."))


def _cases(t,hold):
    k=translated_choice(st.radio, t("시험별 자료","Study"),list(NAMES),format_func=lambda key:t(*NAMES[key]),
               key="nme_organ_study",horizontal=True)
    rows=org.channel(hold) if k=="herg" else org.specific(k,hold)
    arm="previous" if k=="herg" else "structure"
    show=st.checkbox(t("두 모델의 판정이 다른 경우만","Disagreements only"),key="nme_organ_diff")
    view=[r for r in rows if not show or r[arm]!=r["combined"]]
    if view:
        st.dataframe([{t("약물","Drug"):r["name"],t("실측 요약","Measured response"):assay_label(k,[r["herg"]] if k=="herg" else r["assay"],t),
                       t("공개 분류","Reference"):r["reference"],t("기준 점수","Base"):round(r[arm+"_score"],4),
                       t("결합 점수","Combined"):round(r["combined_score"],4),
                       t("결과","Outcome"):("T" if r["reference"]==r["combined"] else "F")+("P" if r["combined"] else "N"),
                       t("출처","Source"):("SID "+r["sids"] if k=="herg" else "CID "+str(r["cid"]))} for r in view],
                     hide_index=True,width="stretch")
    else:
        st.caption(t("불일치 없음","No disagreement"))
    if k=="kidney":
        st.caption(t("HPTC-A Δmax는 세포 면적, 핵 면적, 세포 수 순서입니다. 원자료 44개 중 구조 확인과 처리 조건을 충족한 26개를 비교했습니다.",
                     "HPTC-A Δmax order is cell area, nuclear area, cell count. 26 of 44 compounds met structural criteria."))
    if k=="cardiac":
        st.caption(t("분모 15는 시험기관과 세포주 조합입니다. 부정맥 유사 사건이 관측된 조합 수를 셉니다.",
                     "The numerator counts site and cell line combinations with arrhythmia-like events among 15 datasets."))
    a,b=st.columns(2)
    suffix="subset" if hold else "cv"
    a.download_button(t("선택 시험 전체 CSV","Full study CSV"),org.export(k,hold),f"NTR_{k}_{suffix}.csv","text/csv",
                      key="nme_organ_csv")
    if k=="kidney":
        b.download_button(t("제외 사유 포함 44건 CSV","All 44 with exclusions"),org.export(k,False,True),
                          "NTR_HPTC_all.csv","text/csv",key="nme_organ_exclusions")


def render_validation(language):
    t=_local(language)
    hold=translated_choice(st.radio, t("심장·신장 평가 집합","Cardiac and renal evaluation"),[False,True],horizontal=True,key="nme_organ_hold",
                  format_func=lambda b:t("신규 골격·고정 시험","Unseen scaffolds and holdout") if b else t("골격별 교차검증","By-scaffold validation"))
    try:
        report=org.receipt(hold)
        pic=validation_png(hold,language)
        st.image(pic,width="stretch")
        if hold:
            st.warning(t("기존 장기 자료에 없던 골격만 확인했습니다. 심장 5건은 전부 양성, 신장 12건은 정확도 33.3%로 동일합니다. hERG는 기존 고정 시험 82건입니다. 독립 외부 검증은 남아 있습니다.",
                         "Five new cardiac scaffolds are all positive. Renal accuracy stayed at 33.3% on 12 cases. hERG uses 82 fixed test cases. Independent validation is pending."))
        else:
            st.caption(t("심장·신장은 같은 물성 4개에서 출발한 소규모 별도 모델입니다. hERG는 기존 Tox21 자료가 부족한 81건에도 실측값을 연결했습니다.",
                         "The first two models use four descriptors on small separate panels. hERG adds measured evidence for 81 cases lacking sufficient Tox21 calls."))
        with st.expander(t("지표와 정확도 차이","Metrics and accuracy differences")):
            _compare(t,report)
        with st.expander(t("물질별 실측값과 불일치","Measurements and disagreements")):
            _cases(t,hold)
        _sources(t)
        a,b=st.columns(2)
        suffix="subset" if hold else "cv"
        a.download_button(t("장기별 비교 PNG","Organ chart PNG"),pic,f"NTR_organs_{suffix}.png","image/png",key="nme_organ_chart")
        b.download_button(t("장기별 지표 JSON","Organ metrics JSON"),_bytes(report),f"NTR_organs_{suffix}.json",
                          "application/json",key="nme_organ_metrics")
    except ERRORS:
        st.error(t("실측자료와 모델 버전의 일치 여부를 확인하세요.","Check the assay and model versions."))


def _input(key,t):
    k=translated_choice(st.radio, t("직접 입력 시험","Manual panel"),list(NAMES),horizontal=True,key=key+"_study",
               format_func=lambda i:t(*NAMES[i]))
    scope=key+"_"+k
    if k=="cardiac":
        values=[st.number_input(t("hiPSC-CM 사건 관측 조합 수 (전체 15)","hiPSC-CM datasets with events (out of 15)"),
                                0,15,value=None,step=1,key=scope+"_events")]
    elif k=="kidney":
        st.caption(t("HPTC-A Δmax만 입력하세요. 생존율이나 농도를 그대로 입력할 수 없습니다.",
                     "Only HPTC-A Δmax is supported. Do not enter viability percentages or concentrations."))
        values=[c.number_input(t(*label)+" Δmax",value=None,format="%.6f",key=scope+str(i))
                for i,(c,label) in enumerate(zip(st.columns(3),[("세포 면적","Cell area"),("핵 면적","Nuclear area"),("세포 수","Cell count")]))]
    else:
        values=[translated_choice(st.selectbox, t("AID 588834와 같은 시험 결과","Matched AID 588834 flux result"),[1,0],index=None,
                             format_func=lambda x:t("억제 활성","Inhibitor") if x else t("비활성","Inactive"),key=scope+"_call")]
    source=st.text_input(t("실측 출처와 기록 위치","Assay source and location"),key=scope+"_origin",max_chars=300)
    confirmed=st.checkbox(t("분석물, 시험법, 단위가 일치함을 확인했습니다.","I verified the analyte, method and units."),key=scope+"_verified")
    if confirmed:
        return dict(key=k,values=values,source=source,confirmed=True)


def render_screen(run,language,key):
    t=_local(language)
    if not st.checkbox(t("심근세포·세뇨관·hERG 실측 비교","Cardiomyocyte, tubule and hERG measurements"),key=key+"_enable"):
        return
    with st.container(border=True):
        st.caption(t("공개 데모에는 공개 자료만 입력하세요. 실측값 직접 입력은 이 화면에만 적용됩니다.",
                     "Use public data in the demo. Manual entries apply to this screen only."))
        manual=None
        if st.checkbox(t("직접 입력 시험만 비교","Use a manual panel only"),key=key+"_edit"):
            manual=_input(key,t)
            if manual is None:
                return
        try:
            result=org.screen(run,manual)
        except ERRORS:
            st.warning(t("단일 모체 구조, 실측값, 출처와 모델 버전을 확인하세요.","Check the single structure, measurement, source and model version."))
            return
        if not result["results"]:
            if result.get("assay_out_of_range"):
                st.warning(t("학습군 실측 범위를 벗어나 점수를 보류했습니다.","Assay outside the training range. Score withheld."))
            elif result.get("channel_withheld"):
                st.warning(t("기존 구조 계열 중복 또는 모델 지원 제한으로 보류합니다.","Withheld for family overlap or unsupported structure."))
            else:
                st.info(t("이 구조에 연결된 사용 가능한 공개 시험이 없습니다.","No eligible public assay matched this structure."))
            return
        image=screen_png(result,language)
        st.image(image,width="stretch")
        for k,row in result["results"].items():
            if k=="herg":
                msg=f'{row["comparator"]} · {row["fold"]}'+(" · SID "+row["sids"] if row["sids"] else "")
            else:
                msg=t("같은 골격 제외","Scaffold excluded") if row["held_scaffold"] else t("전체 연구군 학습","Full study fit")
                msg+=f' · n={row["train_n"]}'
            st.caption(t(*NAMES[k])+"　"+msg)
        st.caption(t("범위 표시는 학습군의 물성·시험값 최솟값과 최댓값 기준입니다. hERG에는 기존 구조 모델 범위를 사용합니다. 기존 판정과 R0–R5는 유지됩니다.",
                     "Range uses training feature bounds. hERG retains baseline domain checks. Original decisions and R0–R5 are unchanged."))
        _sources(t)
        a,b=st.columns(2)
        a.download_button(t("실측 비교 PNG","Assay scores PNG"),image,"NTR_cell_screen.png","image/png",key=key+"_pic")
        b.download_button(t("실측 비교 JSON","Assay scores JSON"),_bytes(result),"NTR_cell_screen.json","application/json",key=key+"_out")
