"""Read-only research dashboard. Manual observations are scoped to a single saved run."""
from hashlib import sha256

import streamlit as st

from .translated_widgets import translated_choice
from . import organ_calibration as oc
from .calibration_visuals import ARMS, MODES, NAMES, SCOPES, pct, scores_png, validation_png
from .nam_workbench import _bytes, ERRORS
from .nme_workbench import _local


def _sources(t):
    st.caption(t("HEK293은 일반 세포 생존율을 측정합니다. 신장 근위세뇨관 손상 시험은 ‘심장·신장 실측’에서 별도로 확인하세요.",
                 "HEK293 measures general viability. See Heart and kidney assays for proximal tubule injury data."))
    st.markdown(" · ".join(f"[{k}]({v})" for k,v in oc.LINKS.items())+
                " · [LiverTox]("+oc.nam.external.BOOK+") · [DILImap](https://dilimap.org/datasets.html)"+
                " · [Tox21]("+oc.nam.TOX_URL+")")


def _metrics(report,t):
    table = []
    for k,m in report["metrics"].items():
        if not m["n"]:
            continue
        for arm in oc.ARMS:
            a = m[arm]
            ci = a["brier_delta_ci"]
            table.append({t("장기","Organ"):t(*NAMES[k]),t("모델","Model"):t(*ARMS[arm]),
                          t("정확도","Accuracy"):pct(a["accuracy"]),t("균형정확도","Bal. accuracy"):pct(a["balanced_accuracy"]),
                          t("오탐","FP"):a["fp"],t("미탐","FN"):a["fn"],t("민감도","Sensitivity"):pct(a["sensitivity"]),
                          t("특이도","Specificity"):pct(a["specificity"]),"AUROC":a["auroc"],
                          "Brier":round(a["brier"],4),"ECE":round(a["ece"],4),
                          "Δ Brier 95% CI":f"{ci[0]:+.4f} / {ci[1]:+.4f}" if ci and arm!="baseline" else "—"})
    st.dataframe(table,hide_index=True,width="stretch")
    st.caption(t("¹ 기존 결합에 필요한 실측이 없으면 구조 점수를 사용합니다. ² 사람 유리 Cmax가 없으면 새 실측 결합 점수를 유지합니다.",
                 "¹ Prior fusion falls back to structure when unavailable. ² Missing free Cmax leaves the new assay score unchanged."))
    st.caption(t("Brier는 평균제곱오차, ECE는 5개 점수 구간의 가중 평균 절대 보정 오차입니다. 구조 대비 차이는 골격별 1,000회 복원추출로 계산합니다.",
                 "Brier is mean squared error. ECE weights absolute gaps in five bins. Differences vs structure use 1,000 paired scaffold resamples."))


def render_validation(language):
    t = _local(language)
    a,b = st.columns([4,3])
    mode = translated_choice(a.radio, t("검증 자료","Validation data"),list(MODES),format_func=lambda k:t(*MODES[k]),
                   horizontal=True,key="cal_mode")
    scope = translated_choice(b.selectbox, t("비교 범위","Population"),list(SCOPES),format_func=lambda k:t(*SCOPES[k]),key="cal_scope")
    try:
        report = oc.report(mode,scope)
        selected = oc.selected(mode,scope)
        image = validation_png(mode,scope,language)
    except ERRORS:
        st.error(t("모델과 시험 자료 버전을 확인하세요.","Check model and assay versions."))
        return
    st.image(image,width="stretch")
    st.caption(t("보정 전후의 기준은 0.50입니다. 고정 시험군 전체에서 두 장기 모두 정확도가 낮아져 기존 경보와 R0–R5를 유지합니다.",
                 "Cutoff 0.50. Both organs lost accuracy in the full matched holdout. Original alerts and R0–R5 remain active."))
    if mode=="external":
        st.warning(t("별도 LiverTox 자료 43건 중 실측 연결 14건입니다. 간에만 해당하며 신장은 외부 검증 자료가 없습니다.",
                     "Only 14 of 43 LiverTox cases have assays. No external renal validation."))
    if selected:
        options = {"miss":("새 미탐","New misses"),"fp":("새 오탐","New false positives"),
                   "resolved":("오류 해소","Corrected errors"),"all":("전체","All")}
        choice = translated_choice(st.radio, t("구조 대비 판정 변화","Changes vs structure"),list(options),
                          format_func=lambda k:t(*options[k]),horizontal=True,key="cal_error")
        changed = [r for r in selected if choice=="all" or (r["baseline"]!=r["calibrated"] and
                   (r["reference"]==r["calibrated"] if choice=="resolved" else
                    r["reference"]==r["baseline"]==int(choice=="miss")))]
        with st.expander(t(f"약물별 결과 {len(changed)}건",f"Drug results · {len(changed)}"),expanded=bool(changed)):
            if changed:
                st.dataframe([{t("약물","Drug"):r["name"],t("장기","Organ"):t(*NAMES[r["organ"]]),
                              t("참조 양성","Ref. positive"):r["reference"],**{t(*ARMS[k]):round(r[v],4)
                              for k,v in oc.ARMS.items()},"Free Cmax µM":r["free"],
                              "BSEP IC50 µM":str(r["qualifier"])+str(r["bsep"]) if r.get("bsep") else None,
                              "HepG2":r.get("hepg2"),"HEK293":r.get("hek293"),"SMILES":r["smiles"]}
                              for r in changed],hide_index=True,height=min(280,72+35*len(changed)),width="stretch")
                st.caption(t("HepG2·HEK293  1 세포독성 / 0 비활성 / 빈칸 미확인",
                             "HepG2 and HEK293  1 cytotoxic / 0 inactive / blank unresolved"))
        with st.expander(t("모델 5종과 오차 구간","Five models and uncertainty")):
            _metrics(report,t)
    _sources(t)
    prefix = f"NTR_calibration_{mode}_{scope}"
    a,b,c = st.columns(3)
    a.download_button(t("보정 그래프 PNG","Calibration PNG"),image,prefix+".png","image/png",key="cal_png")
    b.download_button(t("비교 전체 CSV","Paired cases CSV"),oc.nam.export(selected),prefix+".csv","text/csv",
                      disabled=not selected,key="cal_csv")
    c.download_button(t("검증 지표 JSON","Calibration JSON"),_bytes(report),prefix+".json","application/json",key="cal_json")


def _manual(run,key,t):
    st.caption(t("공개 데모에는 공개 자료만 입력하세요. 이 입력은 공개 실측 전체를 대체하며 프로젝트에 저장하지 않습니다.",
                 "Use only public data in the demo. Inputs replace all public assay values for this view only."))
    a,b = st.columns(2)
    labels = [t("미측정","Unknown"),t("비활성","Inactive"),t("세포독성","Cytotoxic")]
    def call(col,name):
        return translated_choice(col.selectbox, name+" · 40 h",[None,0,1],format_func=lambda x:labels[0 if x is None else x+1],
                             key=key+name)
    hep,hek = call(a,"HepG2"),call(b,"HEK293")
    a,b,c = st.columns([1,2,2])
    q = a.selectbox(t("한정 기호","Qualifier"),["=",">"],key=key+"_qual")
    v = b.number_input("BSEP IC50 (µM)",value=None,format="%.6f",key=key+"_bsep")
    free = c.number_input(t("사람 유리 Cmax (µM)","Human free Cmax (µM)"),value=None,format="%.8f",key=key+"_free")
    src = st.text_input(t("시험 출처와 위치","Assay source"),max_chars=300,key=key+"_source")
    ex = st.text_input(t("노출 출처와 위치","Exposure source"),max_chars=300,key=key+"_exposure") if free is not None else ""
    if (not src.strip() or (hep is None and hek is None and v is None) or (free is not None and not ex.strip())):
        st.caption(t("실측값과 해당 출처를 입력하세요. 노출 자료는 선택 사항입니다.","Enter assays and sources. Exposure is optional."))
        return
    record = dict(structure_sha256=run["structure_sha256"],hepg2=hep,hek293=hek,bsep=v,qualifier=q,free=free,
                  exposure="human_free_cmax",source=src,exposure_source=ex,unit="uM",protocol="AID1224870/1224874-SPD31149")
    if st.checkbox(t("동일 물질과 시험법(AID 1224870·1224874, SPD 31149), 단위와 출처를 확인했습니다.",
                     "I verified analyte, assay methods (AID 1224870/1224874, SPD 31149), units and sources."),
                   key=key+"_confirm_"+sha256(_bytes(record)).hexdigest()):
        return dict(record,confirmed=True)


def render_screen(run,language,key):
    t = _local(language)
    if not st.checkbox(t("간·신장 점수 변화 보기","Compare liver and kidney scores"),key=key+"_enable"):
        return
    with st.container(border=True):
        _sources(t)
        manual = None
        if st.checkbox(t("실측값 직접 입력","Enter measured assays"),key=key+"_manual"):
            manual = _manual(run,key,t)
            if not manual:
                return
        try:
            from . import organ_review
            result = organ_review.screen(run,manual)
        except ERRORS:
            st.warning(t("단일 구조, 모델 버전, 양수 농도와 단위를 확인하세요. BSEP 하한은 100 µM 이상만 허용합니다.",
                         "Check single structure, model release and positive concentrations. BSEP lower bounds must be ≥100 µM."))
            return
        from .review_workbench import render_case
        if result["results"]:
            chart = scores_png(result,language)
            st.image(chart,width="stretch")
            render_case(result,run,language)
            st.caption(t("기존 약물은 해당 골격을 뺀 교차검증 점수입니다. 연구용으로만 비교하며 기존 경보는 유지합니다.",
                         "Known drugs use scaffold-excluded scores. Research comparison only. Alerts stay active."))
            if any(r["free_extrapolation"] for r in result["results"]):
                st.warning(t("공개 유리 Cmax가 학습 범위 밖입니다.","Public free Cmax is outside the training range."))
            if any(r["bsep_extrapolation"] for r in result["results"]):
                st.warning(t("공개 BSEP 값이 학습 범위 밖입니다.","Public BSEP is outside the training range."))
            with st.expander(t("연결 실측값과 원자료 행","Linked values and source rows")):
                st.json(dict(**result["assays"],**result["panel"]))
            a,b = st.columns(2)
            a.download_button(t("점수 그래프 PNG","Score PNG"),chart,"NTR_scores.png","image/png",key=key+"_png")
            b.download_button(t("간·신장 연구 점수 JSON","Liver and kidney scores JSON"),_bytes(result),
                              "NTR_scores.json","application/json",key=key+"_json")
        elif result["public"] and organ_review.for_structure(run["structure"]["canonical_smiles"]):
            render_case(result,run,language)
        if manual is not None and result["results"]:
            from .ensemble_workbench import render_screen as manual_ensemble
            manual_ensemble(run,language,key+"_manual_ensemble",manual=manual)
        reasons = {"unavailable":("기존 모델 미평가","Model unavailable"),
                   "insufficient":("연결 실측 부족","Insufficient measurements"),
                   "related_or_outside":("유사 참조 구조 또는 적용 범위 밖","Related reference or outside domain"),
                   "bsep_outside_training":("입력 BSEP가 학습 범위 밖","BSEP outside training range"),
                   "exposure_outside_training":("입력 노출이 학습 범위 밖","Exposure outside training range")}
        for k,reason in result["held"].items():
            st.caption(t(*NAMES[k])+"   ·   "+t(*reasons[reason]))
