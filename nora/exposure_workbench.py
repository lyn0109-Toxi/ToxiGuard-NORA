"""Session-only conditional concentration comparison; never adopted as evidence."""
from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
import json
import streamlit as st

from .translated_widgets import translated_choice
from .endpoint_profiles import profile_for_endpoint
from .exposure_comparison import (CALCULATION_POLICY, READOUTS, READOUT_LABELS, METRICS, UNITS,
    compare_exposure_concentrations, exposure_comparison_json)


def _scope(project, endpoint, key):
    compound=getattr(project,"compound_name","") or project.assessment_input.product.active_substance
    identity=sha256(json.dumps([project.project_id,compound,endpoint,key],ensure_ascii=False).encode()).hexdigest()[:24]
    return "exposure_comparison_"+identity


def render_exposure_comparison_workbench(project, language="ko", *, key="exposure_comparison"):
    """Root places this inside an expander. Empty inputs never imply data."""
    def l(ko,en):return en if language=="en" else ko
    profile=profile_for_endpoint(project.assessment_input.context_of_use.target_endpoint)
    if not profile or profile.key not in READOUTS:
        st.info(l("먼저 독성 검토 영역을 선택하세요. PK/TK 영역 자체는 독성 반응 readout이 아닙니다.",
                  "Select a toxicity endpoint first. PK/TK itself is not a toxicity-response readout."))
        return None
    endpoint=profile.key;scope=_scope(project,endpoint,key)
    st.caption(l("조건부 농도비입니다. 안전역·안전용량·환자 독성확률이 아니며 R0-R5를 변경하지 않습니다. 입력은 세션과 다운로드에만 보관합니다.",
                 "Conditional concentration ratio, not a safety margin, safe dose or patient toxicity probability. No R0-R5 changes; session and download only."))
    st.caption(l("두 출처의 분석 대상과 물질 형태를 각각 확인하고 같은 대상을 입력하세요. 입력 문구 일치만으로 동일성이 검증되지는 않습니다.",
                 "Check the analyte and chemical form in each source and enter the same analyte. Matching text alone does not verify identity."))
    with st.form(scope+"_form"):
        st.write(l("현재 영역: ","Active endpoint: ")+(profile.en if language=="en" else profile.ko))
        payload=concentration_fields(scope, endpoint, language)
        submitted=st.form_submit_button(l("조건부 농도비 계산","Calculate conditional concentration ratio"))
    if submitted:
        payload.update(project_id=project.project_id,
                       compound_name=getattr(project,"compound_name","") or project.assessment_input.product.active_substance)
        report=compare_exposure_concentrations(payload)
        report['created_at_utc']=datetime.now(timezone.utc).isoformat()
        st.session_state[scope+"_report"]=report
    report=st.session_state.get(scope+"_report")
    if isinstance(report,dict):
        context=report.get('input_context',{})
        if context.get('project_id')!=project.project_id or context.get('endpoint_key')!=endpoint:
            return None
        if report.get("calculation_policy_version") != CALCULATION_POLICY:
            st.warning(l("이전 결과의 계산 정책이 확인되지 않거나 현재 정책과 다릅니다. 이전 비율은 표시하지 않습니다. 두 출처를 확인하고 다시 제출하세요.",
                         "The previous result has an unknown or different calculation policy. Its ratio is withheld; verify both sources and resubmit."))
            with st.expander(l("이전 제출 입력 확인", "Review previous submitted input")):
                st.json(context)
            try:
                original_json = exposure_comparison_json(report)
            except (ValueError, TypeError, OverflowError):
                st.caption(l("이전 기록을 JSON으로 내보낼 수 없습니다.", "The previous record could not be exported as JSON."))
            else:
                st.caption(l("원본 JSON에는 이전 정책의 비율이 들어 있을 수 있습니다. 현재 정책으로 검증된 결과가 아닙니다.",
                             "The original JSON may contain a ratio from a previous policy. It is not validated under the current policy."))
                st.download_button(l("이전 결과 원본 JSON", "Original previous-result JSON"), original_json,
                                   file_name=f"previous_concentration_comparison_{endpoint}.json",
                                   mime="application/json", key=scope+"_previous_download")
            return None
        st.caption(l("계산 정책: ", "Calculation policy: ") + CALCULATION_POLICY)
        st.caption(l("아래는 최근 제출한 입력의 결과입니다. 폼을 바꿨다면 다시 계산하세요.",
                     "Below is the last submitted input result. Recalculate after changing the form."))
        if report.get('status')=='calculated_conditional':
            st.metric(l("조건부 농도비","Conditional concentration ratio"),format(report['ratio'],'.6g'))
        else:
            st.warning(l("조건이 충족되지 않아 농도비를 계산하지 않았습니다.","Requirements unmet; no concentration ratio was calculated."))
            for issue in report.get('issues',[]):st.write(issue['message_en' if language=='en' else 'message_ko'])
        for caveat in report.get('caveats_en' if language=='en' else 'caveats_ko',[]):st.caption(caveat)
        with st.expander(l("제출 입력·출처·정규화 값","Submitted context, sources and normalized values")):
            st.json({'input':context,'normalized':report.get('normalized',{}),'source_verification':report.get('source_verification')})
        st.download_button(l("농도 비교 JSON","Concentration comparison JSON"),exposure_comparison_json(report),
                           file_name=f"concentration_comparison_{endpoint}.json",mime="application/json",key=scope+"_download")
    return report


def concentration_fields(scope, endpoint, language, *, analytes=()):
    """Collect sources without performing any comparison or mutating project state."""
    def l(ko,en):return en if language=="en" else ko
    def t(ko,en,suffix,*,area=False):
        fn=st.text_area if area else st.text_input
        return fn(l(ko,en),value="",key=scope+"_"+suffix)
    def choice(ko,en,options,suffix):
        return translated_choice(st.selectbox, l(ko,en),[None,*options],index=0,format_func=lambda x:l("선택 필요","Select") if x is None else x,key=scope+"_"+suffix)
    basis_options={"unbound_measured":l("유리농도 실측","Measured unbound"),"unbound_reported":l("원문에 유리농도로 보고","Reported as unbound")}
    names = {"parent":l("모물질","Parent"),"metabolite":l("대사체","Metabolite")}
    def choose_analyte(label, suffix):
        return translated_choice(st.selectbox, label,[None,*analytes],index=0,key=scope+"_"+suffix,
                            format_func=lambda x:names.get(x,l("선택 필요","Select")))
    left,right=st.columns(2)
    if analytes:
        basis_options.update({"total":l("총농도","Total"),"nominal":l("명목농도","Nominal")})
    with left:
        st.markdown(l("**시험 반응 농도**","**Assay response concentration**"))
        if analytes:
            assay_id=choose_analyte(l("시험 분석물","Assay analyte"),"assay_analyte")
        else:
            assay_id=t("시험 원문의 분석 대상 명칭","Assay source analyte name","assay_analyte")
        av=t("확인된 반응 농도값","Reported response concentration","assay_value")
        au=choice("시험 농도 단위","Assay concentration unit",list(UNITS),"assay_unit")
        am=choice("원문의 반응 지표","Source response metric",list(METRICS),"assay_metric")
        rid=translated_choice(st.selectbox, l("장기 관련 readout","Endpoint-related readout"),[None,*READOUTS[endpoint]],index=0,
            format_func=lambda x:l("선택 필요","Select") if x is None else READOUT_LABELS[x][1 if language=="en" else 0],key=scope+"_readout_id")
        ar=t("원문 readout·표적 설명","Source readout / target description","readout")
        system=t("시험계·세포·종","Assay system / cells / species","system")
        duration=t("시험 노출기간","Assay exposure duration","duration")
        ab=translated_choice(st.selectbox, l("시험 농도 기준","Assay concentration basis"),[None,*basis_options],index=0,
            format_func=lambda x:l("선택 필요","Select") if x is None else basis_options[x],key=scope+"_assay_basis")
        abref=t("시험 유리농도 기준의 근거","Basis for assay unbound concentration","assay_basis_ref")
        asrc=t("시험 원문·보고서 식별자/URL","Assay source reference / URL","assay_source")
        aloc=t("시험 원문 위치","Assay source location","assay_location")
        aexcerpt=t("원문 발췌: 지표·유리 기준·값·단위","Excerpt: metric, unbound basis, value and unit","assay_excerpt",area=True)
    with right:
        st.markdown(l("**사람 유리 Cmax**","**Human unbound Cmax**"))
        if analytes:
            human_id=choose_analyte(l("사람 노출 분석물","Human PK analyte"),"human_analyte")
        else:
            human_id=t("사람 노출 원문의 분석 대상 명칭","Human exposure source analyte name","human_analyte")
        hv=t("확인된 사람 유리 Cmax값","Reported human unbound Cmax","human_value")
        hu=choice("사람 농도 단위","Human concentration unit",list(UNITS),"human_unit")
        population=t("대상집단·노출 시나리오","Population / exposure scenario","population")
        regimen=t("투여조건·정상상태/단회 등","Dosing context / steady state or single dose","regimen")
        hb=translated_choice(st.selectbox, l("사람 Cmax 기준","Human Cmax basis"),[None,*basis_options],index=0,
            format_func=lambda x:l("선택 필요","Select") if x is None else basis_options[x],key=scope+"_human_basis")
        hbref=t("사람 유리 Cmax 근거","Basis for human unbound Cmax","human_basis_ref")
        hsrc=t("노출 원문·보고서 식별자/URL","Exposure source reference / URL","human_source")
        hloc=t("노출 원문 위치","Exposure source location","human_location")
        hexcerpt=t("원문 발췌: 유리 Cmax·값·단위","Excerpt: unbound Cmax, value and unit","human_excerpt",area=True)
        st.caption(l("출처의 점 추정치만 입력합니다. 총·명목 농도, 부등호·범위·근사값, AUC·NOAEL·약효값은 대입하지 않습니다.",
                     "Enter source point estimates only. Do not substitute total/nominal values, bounds/ranges/approximations, AUC, NOAEL or target potency."))
    payload={"endpoint_key":endpoint,
             "assay":{"value":av,"unit":au,"metric":am,"qualifier":"exact_point","numeric_role":"toxicity_response",
                      "endpoint_key":endpoint,"readout_id":rid,"readout":ar,"system":system,"duration":duration,
                      "concentration_basis":ab,"unbound_basis_reference":abref,"source_reference":asrc,"source_location":aloc,"source_excerpt":aexcerpt},
             "human":{"value":hv,"unit":hu,"metric":"Cmax","species":"human","qualifier":"exact_point",
                      "population":population,"regimen":regimen,"concentration_basis":hb,"unbound_basis_reference":hbref,
                      "source_reference":hsrc,"source_location":hloc,"source_excerpt":hexcerpt}}
    payload["assay"]["analyte"]=assay_id
    payload["human"]["analyte"]=human_id
    return payload

