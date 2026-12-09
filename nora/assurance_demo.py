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


def build_demo_project() -> ProjectBundle:
    """Build a fictional R4 example with two explicitly distinct source groups."""
    project = ProjectBundle.new(name="가상 사례 · 온톨로지 연동 R4", owner="가상 검토자")
    project.project_id = "PRJ-SYNTHETIC-ASSURANCE-DEMO"
    project.description = (
        "모든 업체·물질·수치·문서·검토자는 가상이다. 서로 독립인 가상 AI 원자료와 "
        "가상 NAM 원자료라는 시나리오로 연결과 계산을 검증한다. 실제 과학적 검증이나 규제 수용 사례가 아니다."
    )
    inp = concordant_case()
    inp.product.product_name = "SYNTHETIC-SM-NME-01"
    inp.product.active_substance = "가상 저분자 유효성분"
    inp.context_of_use.question_of_interest = (
        "가상 저분자 후보의 정의된 4주 반복투여 간독성 endpoint에서 "
        "용량군·중복 sampling 범위 축소 논의를 지원할 수 있는가?"
    )
    inp.review_metadata = ReviewMetadata(
        sponsor_name="가상 NAM 개발사 Synthetic Sponsor",
        product_version="synthetic-formulation-1.0",
        test_article_batch="SYNTHETIC-BATCH-001",
        population="가상 성인 임상시험 대상 집단",
        nam_method_id="SYNTHETIC-LIVER-SPHEROID",
        nam_method_version="1.0",
        nam_protocol_id="SYNTHETIC-PROTOCOL-001",
        nam_protocol_version="1.0",
        nam_exposure_duration="4주",
        nam_exposure_schedule="1일 1회 반복노출",
        nam_exposure_route="가상 배양 시스템에 반복 첨가",
        nam_external_validation=True,
        nam_false_negative_characterized=True,
        independence_groups={
            "DOC-SYNTHETIC-AI": "SYNTHETIC-ORIGINAL-DATA-AI",
            "DOC-SYNTHETIC-NAM": "SYNTHETIC-ORIGINAL-DATA-NAM",
        },
    )
    project.assessment_input = inp
    paths_by_document = {
        "DOC-SYNTHETIC-AI": [],
        "DOC-SYNTHETIC-NAM": [],
    }
    for path in critical_source_fields(inp):
        document_id = "DOC-SYNTHETIC-AI" if path.startswith("ai_model.") else "DOC-SYNTHETIC-NAM"
        paths_by_document[document_id].append(path)

    for document_id, paths in paths_by_document.items():
        name = "가상 AI 원자료 보고서.txt" if document_id.endswith("AI") else "가상 NAM·제품 원자료 보고서.txt"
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
        "가상 제품 버전 1.0의 4주 반복노출 간독성 endpoint와 용량군·중복 sampling 축소 논의 범위",
    )
    return project
