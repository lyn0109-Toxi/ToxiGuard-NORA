"""Read-only public study and optional run-bound assay inputs."""
from hashlib import sha256

import streamlit as st

from .translated_widgets import translated_choice
from . import margin as m
from .margin_pdf import candidate_pdf
from .margin_visuals import (ARMS, MODES, NAMES, SCOPES, HOLDS, TASKS, num, candidate_png, comparison_png, pct)
from .nam_workbench import ERRORS, _bytes
from .nme_workbench import _local, _interval


def _comparison(rep,rows,t):
    table = []
    for k,v in rep["metrics"].items():
        for arm in ARMS:
            a = v[arm]
            table.append({t("장기","Organ"):t(*NAMES[k]),t("모델","Policy"):t(*ARMS[arm]),
                          "FP":a["fp"],"FN":a["fn"],t("새 미탐","New misses"):a["new_misses"],
                          t("회복","Recovered"):a["recovered"],t("민감도","Sensitivity"):pct(a["sensitivity"]),
                          t("특이도","Specificity"):pct(a["specificity"]),t("정확도","Accuracy"):pct(a["accuracy"]),
                          t("균형정확도","Balanced accuracy"):pct(a["balanced_accuracy"]),
                          "Δ 95% (pp)":_interval(a["balanced_accuracy_delta_ci"]),"AUROC":a["auroc"]})
    with st.expander(t("같은 물질에서 모델별 성능 비교","Compare policies on the same cases")):
        st.dataframe(table,width="stretch",hide_index=True)
        st.caption(t("기존 0.50 및 결합 점수 0.50 이외의 전략은 보정군에서 미탐을 늘리지 않으면서 오탐을 줄일 때만 전환합니다. 95% 구간은 균형정확도 차이를 골격별로 1,000회 재표집한 결과입니다.",
                     "Other than the two fixed 0.50 policies, switches require fewer calibration false alarms without extra misses. Intervals compare balanced accuracy over 1,000 paired scaffold draws."))
    with st.expander(t("바뀐 판정 확인","Review changed calls")):
        cases = []
        for r in rows:
            if r["baseline"]==r["exposure"]:
                continue
            result = (t("새 미탐","New miss") if r["reference"] else t("오탐 해소","Corrected FP")) if r["baseline"] else (
                t("미탐 회복","Recovered FN") if r["reference"] else t("추가 오탐","New FP"))
            cases.append({t("물질","Compound"):r["name"],t("장기","Organ"):t(*NAMES[r["organ"]]),
                          t("결과","Change"):result,t("실측·노출","Paired"):r["paired"],"SMILES":r["smiles"]})
        st.caption(t(f"판정 변경 {len(cases)}건",f"{len(cases)} changed calls"))
        if cases:
            st.dataframe(cases,width="stretch",hide_index=True)


def render_validation(language):
    t = _local(language)
    a,b = st.columns([3,2])
    mode = translated_choice(a.selectbox, t("자료 선택","Study design"),list(MODES),format_func=lambda k:t(*MODES[k]),key="mr_mode")
    scope,cut = "all",10
    if mode=="tissue":
        cut = b.radio(t("IC50 / 총 Cmax 미만","IC50 / total Cmax below"),m.CUTS,horizontal=True,key="mr_cut")
    elif mode!="livertox":
        scope = translated_choice(b.selectbox, t("비교 범위","Cohort"),m.SCOPES,format_func=lambda k:t(*SCOPES[k]),key="mr_scope")
    try:
        png = comparison_png(mode,scope,language,cut)
        if mode=="tissue":
            rep,rows = m.study(cut),m.study_rows(cut)
        else:
            rep,rows = m.report(mode,scope),m.assessed(mode,scope)
    except ERRORS:
        st.error(t("원자료와 모델 버전을 확인하세요.","Check study files and model versions."))
        return
    st.image(png,width="stretch")
    if mode=="tissue":
        st.caption(t("별도 간 연구 110종입니다. 이 배수는 연구 내 비교용입니다. 간 미세조직 7건은 수치 또는 부등호가 맞지 않아 보류했습니다.",
                     "Separate 110-drug study. These cutoffs apply only to this comparison. Seven tissue records had inconsistent numbers or qualifiers."))
        with st.expander(t("약물별 시험값과 부등호","Compound values and qualifiers")):
            table = []
            for r in rows:
                item = {t("약물","Drug"):r["name"],"P/N":"P" if r["reference"] else "N"}
                for k in ("phh","tissue"):
                    item[k+" IC50 (µM)"] = num(r[k+"_ic50"],r[k+"_q"])
                    item[k+" Cmax (µM)"] = num(r[k+"_cmax"])
                    item[k+" IC50/Cmax"] = (num(r[k+"_published"],r[k+"_margin_q"]) if r[k+"_consistent"]
                                             else t("불일치","Mismatch"))
                item[t("판정","Pair")] = t("비교 가능","Included") if r["paired"] else t("보류","Held")
                table.append(item)
            st.dataframe(table,width="stretch",hide_index=True)
    else:
        if mode=="livertox":
            st.caption(t("기존 FDA 참조 골격과 겹치지 않는 43종입니다. 실측·노출이 함께 있는 약물은 6종입니다. 독립적인 임상 검증은 확립되지 않았습니다.",
                         "43 drugs with scaffolds absent from FDA references. Six have both inputs. Independent clinical validation is pending."))
        else:
            st.caption(t("실측·노출 연결은 해당 장기 시험과 사람 Cmax가 각각 하나 이상 있는 경우입니다. 경보를 자동으로 변경하지 않습니다.",
                         "Paired requires a usable organ assay and human Cmax. Alerts remain unchanged."))
        _comparison(rep,rows,t)
    with st.expander(t("시험 원자료와 해석","Study sources and interpretation")):
        links = {"Proctor":m.SOURCES["Proctor"]} if mode=="tissue" else rep["sources"]
        st.markdown(" · ".join(f"[{k}]({url})" for k,url in links.items()))
        st.caption(t("같은 라이브러리의 24시간과 40시간 결과는 연관 자료입니다. HEK293은 근위세뇨관을 대변하지 않습니다. hERG 결합과 전류 억제를 구분하세요.",
                     "24 h and 40 h results share a library. HEK293 does not represent proximal tubules. Binding and current blockade differ."))
    prefix = f"NTR_margin_{mode}_"+(str(cut) if mode=="tissue" else scope)
    a,b,c = st.columns(3)
    a.download_button(t("비교 그림 PNG","Comparison PNG"),png,prefix+".png","image/png",key="mr_png")
    b.download_button(t("평가 사례 CSV","Study rows CSV"),m.nam.export(rows),prefix+".csv","text/csv",key="mr_csv")
    c.download_button(t("평가 지표 JSON","Metrics JSON"),_bytes(rep),prefix+".json","application/json",key="mr_json")


def _manual(run,t,key):
    methods = {"liver":("1224867","HepG2 · 24 h AC50"),"kidney":("1224886","HEK293 · 24 h AC50"),
               "cardiac":("3081",t("hERG 결합 IC50","hERG binding IC50"))}
    k = translated_choice(st.selectbox, t("직접 입력할 시험","Submitted assay"),list(methods),format_func=lambda j:methods[j][1],key=key+"_k")
    method,label = methods[k]
    key += "_"+k
    qualifier = st.radio(t("시험값 표시","Qualifier"),["=",">"],horizontal=True,key=key+"_q") if k=="cardiac" else "="
    a,b = st.columns(2)
    v = a.number_input(label+" (µM)",value=None,format="%.8f",key=key+"_v")
    c = b.number_input(t("사람 유리 Cmax (µM)","Human free Cmax (µM)"),value=None,format="%.8f",key=key+"_c")
    source = st.text_input(t("자료 출처 또는 시험 ID","Assay source or ID"),max_chars=180,key=key+"_s")
    fields = dict(organ=k,method=method,unit="uM",exposure="free",source=source,value=v,free_cmax=c,
                  qualifier=qualifier,structure_sha256=run["structure_sha256"])
    digest = sha256(_bytes(fields)).hexdigest()
    confirmed = st.checkbox(t("동일 성분·시험법·단위와 출처를 확인했습니다","I checked compound, method, units and source"),
                            key=key+"_confirmed_"+digest)
    return dict(fields,confirmed=confirmed)


def render_screen(run,language,key):
    t = _local(language)
    if not st.checkbox(t("실측·노출 검토와 미팅 보고서","Exposure review and meeting brief"),key=key+"_open"):
        return
    manual = None
    if st.checkbox(t("한 장기의 시험값·유리 Cmax 직접 입력","Enter assay and free Cmax for one organ"),key=key+"_own"):
        st.caption(t("선택한 장기의 공개 입력을 대체합니다. 비공개 자료는 공개 데모에 입력하지 마세요. 출처는 JSON에 포함됩니다.",
                     "Replaces the organ's public inputs. Keep private data out of this demo. Source is included in JSON."))
        manual = _manual(run,t,key)
        if not manual["confirmed"]:
            st.info(t("값을 입력하고 새로 확인하면 보고서가 생성됩니다.","Enter and confirm values to create a new report."))
            return
    try:
        data = m.screen(run,manual)
        png = candidate_png(data,language)
        pdf = candidate_pdf(data,language,run["candidate_label"])
    except ERRORS:
        st.warning(t("단일 성분 구조, 양수 농도, 출처와 저장된 모델 버전을 확인하세요.",
                     "Check single structure, positive values, source and model versions."))
        return
    st.image(png,width="stretch")
    with st.expander(t("측정값·보류 사유·후속 검토","Measurements, holds and follow-up")):
        for r in data["results"]:
            k,v,a = r["organ"],r["measurement"],r["analysis"]
            st.markdown("**"+t(*NAMES[k])+"**   ·   "+" / ".join(t(*TASKS[x]) for x in r["actions"]))
            if a["hold"]:
                st.caption(t("비교 점수 보류","Withheld")+"   ·   "+" / ".join(t(*HOLDS[x]) for x in a["reasons"].split("|")))
            else:
                st.caption(t("연구 점수 / 경계값","Study score / cutoff")+f"   {a['score']:.3f} / {a['cut']:.3f}")
            if k=="cardiac":
                st.caption("NaV1.5 / CaV1.2  IC50 (µM)    "+num(v["nav"],v["nav_q"])+" / "+num(v["cav"],v["cav_q"]))
            if k=="liver":
                st.caption(t("간세포 IC10 / 총 Cmax (µM)","PHH IC10 / total Cmax (µM)")+"    "+num(v["ic10"])+" / "+num(v["total_cmax"]))
        if data["study"]:
            row=data["study"]
            st.caption(f"Proctor S2 · S3    /    CID {row['cid']}    /    IC50 (µM)   "+
                       " / ".join(num(row[h]["ic50"],row[h]["q"]) for h in ("phh","tissue")))
    st.caption(t("보고서에 후보명이 표시됩니다. 구조식과 프로젝트명은 자동으로 추가하지 않습니다.",
                 "The PDF uses the candidate label when supported. SMILES and project titles are omitted."))
    a,b,c = st.columns(3)
    a.download_button(t("미팅 보고서 PDF","Meeting brief PDF"),pdf,"NTR_meeting.pdf","application/pdf",key=key+"_pdf")
    b.download_button(t("노출 그림 PNG","Exposure PNG"),png,"NTR_exposure.png","image/png",key=key+"_png")
    c.download_button(t("노출 근거 JSON","Exposure details JSON"),_bytes(data),"NTR_exposure.json","application/json",key=key+"_json")
