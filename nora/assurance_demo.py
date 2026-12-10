"""Entirely synthetic, source-linked example for the strict assessment pipeline.

The records below are a software demonstration. They are not experimental data,
independent validation, company evidence, or an FDA decision.
"""
from __future__ import annotations

from hashlib import sha256
from typing import Any

from .assessment_service import critical_source_fields, record_expert_review
from .cases import concordant_case
from .evidence import DocumentRecord, EvidenceAssertion, SourceSegment
from .endpoint_profiles import profile_for_endpoint
from .models import ReviewMetadata
from .projects import ProjectBundle

SYNTHETIC_REVIEW_TIME = "2026-12-09T00:00:00+00:00"


def _serialized_value(value: Any) -> tuple[str, str]:
    if isinstance(value, bool):
        return ("true" if value else "false"), "bool"
    if isinstance(value, int):
        return str(value), "int"
    if isinstance(value, float):
        return str(value), "float"
    if isinstance(value, list):
        return " | ".join(str(item) for item in value), "list"
    return str(value), "str"


def build_demo_project(endpoint: str = "liver", *, replacement: bool = False) -> ProjectBundle:
    """Build a source-linked software fixture, never a qualified scientific case.

    The no-argument liver R4 example is preserved. Each other endpoint has its
    own identity, method/readouts, approved coverage statements and source IDs.
    All values, source groups and reviewers remain explicitly fictional.
    """
    profile = profile_for_endpoint(endpoint)
    if profile is None:
        raise ValueError("지원하지 않는 가상 전임상 영역입니다: " + str(endpoint))
    role = 5 if replacement else 4
    name = "가상 사례 · 온톨로지 연동 R4" if profile.key == "liver" and not replacement else f"가상 사례 · {profile.ko} R{role}"
    project = ProjectBundle.new(name=name, owner="가상 검토자")
    project.project_id = ("PRJ-SYNTHETIC-ASSURANCE-DEMO" if profile.key == "liver" and not replacement
                          else f"PRJ-SYNTHETIC-ASSURANCE-DEMO-{profile.key.upper()}-R{role}")
    independent_source = "가상 ADME·노출 검증 원자료" if profile.is_exposure_only else "가상 AI 원자료"
    project.description = (
        f"모든 업체·물질·수치·문서·검토자는 가상이다. 서로 독립인 {independent_source}와 "
        "가상 NAM 원자료라는 시나리오로 연결과 계산을 검증한다. 실제 과학적 검증이나 규제 수용 사례가 아니다."
        " 4주·성인·모델 및 수치는 임의의 소프트웨어 fixture이며 해당 영역의 적정 시험설계를 제안하지 않는다."
    )
    inp = concordant_case()
    inp.product.product_name = "SYNTHETIC-SM-NME-01"
    inp.product.active_substance = "가상 저분자 유효성분"
    inp.context_of_use.question_of_interest = (
        "가상 저분자 후보의 정의된 4주 반복투여 간독성 endpoint에서 "
        "용량군·중복 sampling 범위 축소 논의를 지원할 수 있는가?"
    )
    inp.nam_assay.assessed_endpoint = profile.endpoint
    if profile.key != "liver":
        inp.context_of_use.target_endpoint = profile.endpoint
        inp.context_of_use.question_of_interest = (
            f"가상 후보의 명시된 {profile.endpoint} 조건과 측정 범위에서 특정 시험 요소 축소 논의를 지원할 수 있는가?"
        )
        inp.product.product_name = f"SYNTHETIC-{profile.key.upper()}-01"
        inp.product.target_organs = profile.ko
        inp.ai_model.model_name = f"Synthetic {profile.en} model"
        inp.ai_model.endpoint = profile.endpoint
        inp.ai_model.endpoint_definition = f"가상 COU에 한정한 {profile.endpoint} 측정·해석 endpoint"
        inp.ai_model.dataset_source = f"가상 {profile.endpoint} 독립 검증 자료"
        inp.ai_model.training_data_hash = f"sha256:synthetic-{profile.key}-dataset"
        inp.ai_model.known_limitations = "실제 모델이 아닌 소프트웨어 fixture이며 실제 예측 타당성을 입증하지 않음"
        inp.nam_assay.nam_type = "영역별 가상 NAM"
        inp.nam_assay.cell_types = list(profile.cells[:2])
        inp.nam_assay.endpoints = list(profile.readouts)
        inp.supporting_evidence.expert_review_note = f"가상 {profile.endpoint}의 명시된 시험 요소에 한정한 소프트웨어 검증"
    if profile.is_exposure_only:
        # Quantitative exposure is not a toxicity classifier. Independent ADME
        # support supplies the second source group instead of unused AI fields.
        inp.ai_model.use_ai = False
        inp.ai_model.result = "정량 노출예측"
        inp.ai_model.probability_percent = None
        inp.nam_assay.result = "정량 노출자료"
        inp.supporting_evidence.existing_in_vivo_evidence = True
    if replacement:
        inp.context_of_use.objective = "특정 독성시험 대체 후보 평가"
        inp.context_of_use.intended_evidence_role = "R5 · 특정 시험 대체 후보"
        inp.context_of_use.question_of_interest = (
            f"가상 {profile.endpoint}의 명시된 단일 측정 요소와 조건에 한정하여 특정 시험 대체 후보를 논의할 수 있는가?"
        )
    ai_doc_id = ("DOC-SYNTHETIC-AI" if profile.key == "liver"
                 else f"DOC-SYNTHETIC-{profile.key.upper()}-{'ADME' if profile.is_exposure_only else 'AI'}")
    nam_doc_id = "DOC-SYNTHETIC-NAM" if profile.key == "liver" else f"DOC-SYNTHETIC-{profile.key.upper()}-NAM"
    inp.review_metadata = ReviewMetadata(
        sponsor_name="가상 NAM 개발사 Synthetic Sponsor",
        product_version="synthetic-formulation-1.0",
        test_article_batch="SYNTHETIC-BATCH-001",
        population="가상 성인 임상시험 대상 집단",
        nam_method_id="SYNTHETIC-LIVER-SPHEROID" if profile.key == "liver" else f"SYNTHETIC-{profile.key.upper()}-METHOD",
        nam_method_version="1.0",
        nam_protocol_id="SYNTHETIC-PROTOCOL-001",
        nam_protocol_version="1.0",
        nam_exposure_duration="4주",
        nam_exposure_schedule="1일 1회 반복노출",
        nam_exposure_route="가상 배양 시스템에 반복 첨가",
        nam_external_validation=True,
        nam_false_negative_characterized=True,
        narrow_cou=replacement,
        replacement_target=f"가상 {profile.endpoint} 단일 측정 요소: {profile.readouts[0]}" if replacement else "",
        endpoint_criteria=[criterion.key for criterion in profile.criteria],
        independence_groups={
            ai_doc_id: f"SYNTHETIC-{profile.key.upper()}-ORIGINAL-DATA-{'ADME' if profile.is_exposure_only else 'AI'}",
            nam_doc_id: f"SYNTHETIC-{profile.key.upper()}-ORIGINAL-DATA-NAM",
        },
    )
    project.assessment_input = inp
    project.compound_name = inp.product.active_substance
    paths_by_document = {
        ai_doc_id: [],
        nam_doc_id: [],
    }
    for path in critical_source_fields(inp, require_compound_identity=True):
        adme_path = profile.is_exposure_only and path in {
            "supporting_evidence.pk_tk_evidence", "supporting_evidence.quantitative_biodistribution",
            "supporting_evidence.human_evidence", "supporting_evidence.existing_in_vivo_evidence",
        }
        document_id = ai_doc_id if path.startswith("ai_model.") or adme_path else nam_doc_id
        paths_by_document[document_id].append(path)

    for document_id, paths in paths_by_document.items():
        name = ("가상 ADME·노출 검증 원자료 보고서.txt" if profile.is_exposure_only else "가상 AI 원자료 보고서.txt") if document_id == ai_doc_id else "가상 NAM·제품 원자료 보고서.txt"
        segments = []
        assertions = []
        for index, path in enumerate(paths, 1):
            section, attribute = path.split(".", 1)
            value, value_type = _serialized_value(getattr(getattr(inp, section), attribute))
            statement = f"가상 시나리오 입력: {path} = {value}"
            location = f"가상 보고서 항목 {index}"
            segments.append(SourceSegment(f"SEG-{document_id}-{index:03d}", location, statement))
            assertions.append(EvidenceAssertion(
                assertion_id=f"AST-{document_id}-{index:03d}",
                category="가상 소프트웨어 검증 근거",
                field_path=path,
                label_ko=path,
                proposed_value=value,
                value_type=value_type,
                source_document_id=document_id,
                source_document_name=name,
                source_location=location,
                source_excerpt=statement,
                confidence=1.0,
                review_status="승인",
                reviewer_note="실제 연구 데이터가 아닌 가상 예시의 입력 일치만 확인함.",
                reviewed_by="가상 주장 검토자 Synthetic Reviewer",
                reviewed_at_utc=SYNTHETIC_REVIEW_TIME,
            ))
        text = "모든 내용은 가상 소프트웨어 검증용이다.\n" + "\n".join(segment.text for segment in segments)
        data = text.encode("utf-8")
        project.documents.append(DocumentRecord(
            document_id=document_id,
            name=name,
            media_type="text/plain",
            extension=".txt",
            sha256=sha256(data).hexdigest(),
            byte_size=len(data),
            extracted_text=text,
            segments=segments,
            warnings=["가상 예시이며 실제 독성·검증 데이터로 사용할 수 없음"],
            uploaded_at_utc=SYNTHETIC_REVIEW_TIME,
            source_kind="customer_evidence",
        ))
        project.assertions.extend(assertions)
    record_expert_review(
        project,
        "가상 독성전문가 Synthetic Expert",
        ("가상 제품 버전 1.0의 4주 반복노출 간독성 endpoint와 용량군·중복 sampling 축소 논의 범위"
         if profile.key == "liver" and not replacement
         else f"가상 제품 버전 1.0의 {profile.endpoint} COU와 특정 시험 요소 {'대체 후보' if replacement else '축소 지원'} 논의 범위"),
    )
    return project
