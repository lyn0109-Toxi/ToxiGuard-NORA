"""A source-linked customer meeting view and portable four-page exports."""
from __future__ import annotations

import json
from urllib.parse import urlsplit

import streamlit as st

from .translated_widgets import translated_choice
from .case_summary import build_case_summary
from .customer_case_reports import (
    PAGES, build_customer_case_csv, build_customer_case_json,
    build_customer_case_pdf, build_customer_case_png, customer_case_digest,
    numeric_value_text, source_reference_text, validate_customer_case_summary,
)


def _l(ko,en,language):
    return en if language=="en" else ko


def _value(record,key,language):
    value=record.get(key+("_en" if language=="en" else "_ko"),record.get(key,""))
    return "; ".join(map(str,value)) if isinstance(value,list) else str(value or "")


def render_customer_case_workbench(project, *, language="ko", key="customer_case", case_summary=None):
    """Render without mutating assertions, expert review, inputs or role state.

    `case_summary` may be supplied by the host to share a previously built
    snapshot. Every download and visible panel uses that same validated data.
    """
    language="en" if language=="en" else "ko"
    try:
        summary=validate_customer_case_summary(case_summary if case_summary is not None else build_case_summary(project))
        digest=customer_case_digest(summary)
    except (ValueError,TypeError,KeyError) as exc:
        st.error(_l("고객용 근거 요약을 만들 수 없습니다. 자료 범위와 형식을 확인하세요: ","Cannot build this case summary. Review evidence selection and format: ",language)+str(exc))
        return
    prefix=f"{key}_{getattr(project,'project_id','case')}"
    st.markdown("### "+_l("고객 미팅용 근거 보기","Customer evidence review",language))
    st.caption(_l("관찰·공백·다음 행동을 같은 근거로 표시합니다.",
                  "Observations, gaps and next actions share the same evidence.",language))
    counts=summary.get("counts",{})
    labels={"organs":_l("장기별 결과","Organ evidence",language),"summary":_l("관찰과 수치","Observations and values",language),
            "plan":_l("추가 근거·시험계획","Evidence and study plan",language),"review":_l("준비상태·출처","Readiness and sources",language)}
    page=translated_choice(st.radio, _l("미팅 화면","Meeting view",language),["organs","summary","plan","review"],
                  format_func=lambda x:labels[x],horizontal=True,key=prefix+"_page")
    try:
        primary_png=build_customer_case_png(summary,language=language,page=page)
    except (ValueError,OSError) as exc:
        st.error(_l("보고서 글꼴 또는 표시 문자를 확인해 주세요. 원문 자료는 보존됩니다: ",
                    "Review report font assets or unsupported display characters. Original evidence is preserved: ",language)+str(exc))
        st.download_button(_l("공통 사례 JSON","Shared case JSON",language),build_customer_case_json(summary),
                           file_name=f"ntr_case_{digest[:12]}.json",mime="application/json",key=prefix+"_json_fallback")
        st.download_button(_l("관찰·수치 CSV","Observations and values CSV",language),build_customer_case_csv(summary,language=language),
                           file_name=f"ntr_case_{digest[:12]}_{language}.csv",mime="text/csv",key=prefix+"_csv_fallback")
        return
    st.image(primary_png,width="stretch")

    with st.expander(_l("자료 집계·독립성","Evidence counts and independence",language),expanded=False):
        columns=st.columns(4)
        for col,(field,ko,en) in zip(columns,[("structured_source_count","구조화 참고출처","Structured references"),("document_count","프로젝트 문서","Project documents"),("segment_count","원문 구간","Source passages"),("identified_study_count","식별된 연구 ID","Identified study IDs")]):
            col.metric(_l(ko,en,language),str(counts.get(field,0)))
        st.caption(_l("원문 구간·문서·연구 ID는 다른 집계입니다. 연구 ID 수만으로 독립된 원자료 수를 확정하지 않습니다.",
                      "Passages, documents and study IDs are different counts. Study IDs do not establish data independence.",language))

    with st.expander(_l("12개 영역의 관찰·공백·다음 행동","Observations, gaps and next actions across 12 domains",language),expanded=False):
        domains={row["key"]:row for row in summary["endpoints"]}
        if domains:
            name=lambda k: domains[k].get("label_en" if language=="en" else "label_ko",k)
            selected=translated_choice(st.selectbox, _l("확인할 영역","Domain to inspect",language),list(domains),format_func=name,key=prefix+"_domain")
            row=domains[selected]
            observations=row.get("observations",[])
            if not observations:
                st.info(_l("해석 가능한 관찰을 확인하지 못했습니다. 미평가를 독성 0이나 안전으로 읽지 마세요.",
                           "No interpretable source observation was identified. Not assessed means neither zero toxicity nor safety.",language))
            for fact in observations:
                st.text(_value(fact,"text",language))
                st.caption(source_reference_text(fact,summary,language))
                warning=_value(fact,"scope_warning",language)
                if warning:st.caption(warning)
            values=row.get("numeric_values",[])
            if values:
                st.dataframe([{
                    _l("종류","Type",language):fact.get("numeric_role","unresolved"),
                    _l("측정항목","Endpoint",language):fact.get("metric",""),
                    _l("원문 수치","Source value",language):numeric_value_text(fact,language),
                    _l("종·경로·기간","Species / route / duration",language):" / ".join(str(fact.get(x,"")) for x in ("species","route","duration")),
                    _l("출처","Source",language):source_reference_text(fact,summary,language),
                } for fact in values],hide_index=True,width="stretch")
            for heading,field in [(_l("미확인·공백","Gaps",language),"gaps"),(_l("다음 행동","Next actions",language),"next_actions")]:
                st.markdown("**"+heading+"**")
                for value in row.get(field+("_en" if language=="en" else "_ko"),row.get(field,[])):st.write("• "+value)

    with st.expander(_l("약리·효능 수치와 독성값 구분","Pharmacology / efficacy values are separate from toxicity",language),expanded=False):
        st.caption(_l("IC50라는 이름이나 농도 단위만으로 독성값을 결정하지 않습니다. 표적·시험계·읽어낸 결과를 확인하세요.",
                      "An IC50 label or concentration unit alone does not define toxicity. Inspect the target, system and readout.",language))
        pharm=summary.get("pharmacology_values",[])
        if pharm:
            st.dataframe([{_l("약리·효능 항목","Pharmacology endpoint",language):x.get("metric") or x.get("endpoint",""),
                           _l("원문 값","Source value",language):numeric_value_text(x,language),
                           _l("출처","Source",language):source_reference_text(x,summary,language)} for x in pharm],hide_index=True,width="stretch")
        else:st.info(_l("의미가 확인된 약리·효능 수치가 없습니다.","No meaningfully classified pharmacology values available.",language))

    if summary.get("unresolved_values"):
        with st.expander(_l("의미·시험 맥락이 미확정인 수치","Values with unresolved meaning or study context",language),expanded=False):
            st.warning(_l("이 값들을 독성 역치·안전용량으로 사용하지 않습니다. 표적·시험계·조건을 확인하세요.",
                          "Do not use these values as toxicity thresholds or safe doses. Review the target, system and conditions.",language))
            st.dataframe([{_l("항목","Metric",language):x.get("metric",""),
                           _l("원문 값","Source value",language):numeric_value_text(x,language),
                           _l("상태","Status",language):_l("의미·맥락 미확정","Unresolved meaning/context",language),
                           _l("출처","Source",language):source_reference_text(x,summary,language)} for x in summary["unresolved_values"]],hide_index=True,width="stretch")

    with st.expander(_l("기존 시험 검토와 조건부 NAM 계획","Existing evidence audit and conditional NAM plans",language),expanded=False):
        st.caption(_l("이미 충분한 시험을 중복하지 않습니다. 먼저 원자료와 실제 노출을 확인하고 남는 질문만 보완합니다.",
                      "Avoid duplicating adequate studies. Audit original data and actual exposure, then address unresolved questions.",language))
        for plan in summary.get("study_plan",[]):
            st.markdown("**"+_value(plan,"title",language)+"**")
            for field,ko,en in [("question","질문","Question"),("reason","선정 이유","Rationale"),("readouts","확인할 결과","Readouts"),
                                ("controls","대조군·품질","Controls and quality"),("exposure_condition","노출 조건","Exposure conditions"),
                                ("decision_criteria","판정·다음 결정","Decision criteria"),("next_action","다음 행동","Next action")]:
                content=_value(plan,field,language)
                if content:st.write(_l(ko,en,language)+": "+content)
            for audit in plan.get("existing_evidence_audit",[]):
                if isinstance(audit,dict):st.caption(_value(audit,"request",language))

    with st.expander(_l("출처·집계·재현 정보","Sources, counting and reproducibility",language),expanded=False):
        excluded=summary.get("excluded_context_counts",{})
        if excluded:st.caption(_l("관찰 결과와 분리한 문맥: ","Contexts separated from observed results: ",language)+json.dumps(excluded,ensure_ascii=False))
        for index,source in enumerate(summary.get("sources",[]),1):
            title=str(source.get("title") or source.get("document_id") or source.get("source_id") or "")
            st.write(f"{index}. {title}")
            if source.get("location"):st.caption(str(source["location"]))
            url=str(source.get("url") or "")
            if urlsplit(url).scheme in {"http","https"} and urlsplit(url).netloc:
                st.link_button(_l("원문 열기","Open source",language),url,key=f"{prefix}_source_{index}")
        st.code("SHA256 "+digest,language=None)

    with st.expander(_l("고객용 PNG·PDF·JSON·CSV 내보내기","Customer PNG, PDF, JSON and CSV exports",language),expanded=False):
        st.download_button(_l("현재 화면 PNG","Current view PNG",language),build_customer_case_png(summary,language=language,page=page),
                           file_name=f"ntr_case_{digest[:12]}_{page}_{language}.png",mime="image/png",key=prefix+"_png")
        st.download_button(_l("공통 사례 JSON","Shared case JSON",language),build_customer_case_json(summary),
                           file_name=f"ntr_case_{digest[:12]}.json",mime="application/json",key=prefix+"_json")
        st.download_button(_l("관찰·수치 CSV","Observations and values CSV",language),build_customer_case_csv(summary,language=language),
                           file_name=f"ntr_case_{digest[:12]}_{language}.csv",mime="text/csv",key=prefix+"_csv")
        if st.button(_l("고객용 4쪽 PDF 준비","Prepare four-page customer PDF",language),key=prefix+"_prepare"):
            st.session_state[prefix+"_pdf_ready"]=(digest,language)
        if st.session_state.get(prefix+"_pdf_ready")== (digest,language):
            try:
                pdf=build_customer_case_pdf(summary,language=language)
            except (ValueError,OSError) as exc:
                st.error(_l("PDF를 생성하지 못했습니다. 원문 JSON은 내보낼 수 있습니다: ",
                            "PDF generation failed; the original case JSON remains exportable: ",language)+str(exc))
            else:
                st.download_button(_l("고객용 4쪽 PDF","Four-page customer PDF",language),pdf,
                                   file_name=f"ntr_case_{digest[:12]}_{language}.pdf",mime="application/pdf",key=prefix+"_pdf")
        st.caption(_l("PNG에는 동일 사례 JSON이 메타데이터로 포함됩니다. 긴 원문은 요약되며, 전체 값·조건·출처는 JSON으로 보존합니다.",
                      "PNG metadata retains the same case JSON. Long passages are shortened visually; full values, conditions and sources remain in JSON.",language))
