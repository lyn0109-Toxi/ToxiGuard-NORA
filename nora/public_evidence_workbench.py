"""Public-source acquisition and explicit editing of reference-only case facts."""
from __future__ import annotations

import hashlib
import json
import streamlit as st

from .case_evidence_service import apply_case_evidence, load_case_evidence_json
from .public_case_library import create_public_case
from .public_evidence_discovery import discover_clinical_trials, registration_evidence, merge_reference_evidence


def render_public_evidence_workbench(project, *, language="ko", on_open_case=None, on_saved=None, key="public_evidence"):
    def l(ko,en):return en if language=="en" else ko
    prefix=f"{key}_{project.project_id}"
    with st.expander(l("공개 근거 추가·참고자료 수정", "Add public evidence and edit reference facts"),expanded=False):
        st.caption(l("등록정보·초록·실측 원자료를 구분합니다. 여기서 추가한 참고자료는 승인 근거나 독성 판정으로 자동 반영되지 않습니다.",
                     "Registrations, abstracts and measured source data remain distinct. Reference imports do not approve evidence or change a toxicity assessment."))
        st.markdown("**"+l("검토한 공개 사례", "Versioned public example")+"**")
        st.caption(l("CKD-508 / ACL-508: 임상등록·JCL 초록·AHA 전임상 초록. 공개 구조는 미확인입니다.",
                     "CKD-508 / ACL-508: clinical registries, JCL abstracts and the AHA preclinical abstract. A verified public structure is unavailable."))
        if st.button(l("CKD-508 공개 사례를 새 프로젝트로 열기", "Open CKD-508 public case in a new project"),key=prefix+"_open_ckd"):
            if on_open_case:
                on_open_case(create_public_case())
                st.rerun()
            else:
                st.info(l("프로젝트 개요에서 사례를 열 수 있습니다.", "Open the case from the project overview."))
        st.markdown("**"+l("ClinicalTrials.gov 등록 검색", "ClinicalTrials.gov registry discovery")+"**")
        st.caption(l("검색 버튼을 누르면 아래 물질명 또는 NCT 번호만 ClinicalTrials.gov로 전송합니다. 비공개 개발코드·구조·고객 원자료를 검색어로 사용하지 마십시오.",
                     "The search button sends only the entered name or NCT ID to ClinicalTrials.gov. Do not enter confidential development codes, structures or customer records."))
        query=st.text_input(l("공개 물질명 또는 NCT 번호", "Public compound name or NCT ID"),value="",key=prefix+"_query")
        if st.button(l("ClinicalTrials.gov에서 검색", "Search ClinicalTrials.gov"),key=prefix+"_discover"):
            try:
                with st.spinner(l("등록정보 확인 중", "Checking registry metadata")):
                    discovery=discover_clinical_trials(query)
                st.session_state[prefix+"_discovery"]=discovery
            except (OSError,ValueError,TimeoutError):
                st.session_state.pop(prefix+"_discovery",None)
                st.error(l("등록 검색을 완료하지 못했습니다. NCT 번호나 연결 상태를 확인하십시오. 검색 실패는 자료나 독성이 없다는 뜻이 아닙니다.",
                           "Registry discovery failed. Check the NCT ID or connection. Failure is not evidence of absent data or toxicity."))
        discovery=st.session_state.get(prefix+"_discovery")
        if discovery:
            records=discovery["records"]
            if not records:
                st.info(l("일치하는 등록정보를 찾지 못했습니다. 다른 공개 근거나 고객 원자료를 확인하십시오.",
                          "No matching registry record was found. Check other public sources or sponsor records."))
            else:
                st.dataframe([{
                    "NCT":r["nct_id"],l("제목","Title"):r["title"],l("등록 규모","Registered enrollment"):r["enrollment"],
                    l("규모 종류","Enrollment type"):r["enrollment_type"],l("결과 게시","Results posted"):r["has_results"],
                } for r in records],hide_index=True,width="stretch")
                st.caption(l("등록 규모는 이상사례 분석 분모가 아닙니다. 검색된 연구와 현재 물질의 관계를 직접 확인한 후 선택하십시오. 결과 게시 여부만 확인하며 결과표는 가져오지 않습니다.",
                             "Enrollment is not an AE analysis denominator. Verify relevance to this compound before selecting. Only the results-posted flag is checked; result tables are not imported."))
                choices=[r["nct_id"] for r in records]
                selected=st.multiselect(l("관계를 확인한 등록 선택", "Select records whose relevance you reviewed"),choices,default=[],key=prefix+"_registries")
                if st.button(l("선택한 등록을 참고자료로 추가", "Add selected registrations as references"),disabled=not selected,key=prefix+"_import_registry"):
                    try:
                        name=project.compound_name or project.assessment_input.product.active_substance
                        incoming=registration_evidence(discovery,selected,compound_name=name)
                        merged=merge_reference_evidence(getattr(project,"case_evidence",{}),incoming,compound_name=name)
                        apply_case_evidence(project,merged)
                        if on_saved:on_saved(project)
                        st.success(l("등록 참고자료를 추가했습니다. 독성 결과·승인·R등급은 변경하지 않았습니다.", "Registry references added; toxicity results, approvals and R roles are unchanged."))
                        st.rerun()
                    except (OSError,ValueError) as exc:
                        st.error(l("참고자료를 추가하지 못했습니다: ", "Could not add references: ")+str(exc))
        current=getattr(project,"case_evidence",{})
        text=json.dumps(current,ensure_ascii=False,indent=2)
        revision=hashlib.sha256(text.encode()).hexdigest()[:12]
        with st.expander(l("구조화 참고자료 JSON 가져오기·수정", "Import or edit structured reference JSON"),expanded=False):
            st.caption(l("참고문장의 내용·출처·단위·한정어를 함께 검토하십시오. 수정은 감사기록에 남으며 독성전문가의 승인과 별개입니다. 최대 1 MB입니다.",
                         "Review each statement with its source, unit and qualifier. Edits are audited and are separate from toxicologist approval. Maximum1 MB."))
            upload=st.file_uploader(l("구조화 참고 JSON", "Structured reference JSON"),type=["json"],max_upload_size=1,key=prefix+"_upload")
            edited=st.text_area(l("참고 JSON 수정", "Edit reference JSON"),value=text,height=180,key=prefix+"_edit_"+revision)
            if st.button(l("참고자료 변경 적용", "Apply reference changes"),key=prefix+"_apply"):
                try:
                    raw=upload.getvalue() if upload else edited
                    name=project.compound_name or project.assessment_input.product.active_substance
                    payload=load_case_evidence_json(raw,compound_name=name)
                    apply_case_evidence(project,payload)
                    if on_saved:on_saved(project)
                    st.rerun()
                except (ValueError,OSError) as exc:
                    st.error(l("형식·성분명·출처·단위를 확인하십시오: ", "Check schema, compound identity, source and units: ")+str(exc))
            st.download_button(l("구조화 참고 JSON 내보내기", "Export structured reference JSON"),text.encode(),
                               file_name="case_reference_facts.json",mime="application/json",key=prefix+"_export")
