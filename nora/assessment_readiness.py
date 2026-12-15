"""Explain assessment preparation separately from toxicological conclusions.

This read-only view neither fills unknown data nor changes evidence roles,
assertion approval, expert attestations or the strict assessment pipeline.
"""
from __future__ import annotations

import re
from typing import Any


_UNKNOWN = re.compile(
    r"미확인|미입력|미제공|불명확|미평가|확인\s*필요|자료\s*없음|"
    r"\b(?:unknown|unspecified|unavailable|tbd|null|none)\b|"
    r"not\s+(?:available|provided|assessed|known)|^n/?a$", re.I
)

_FIELDS = (
    ("product.active_substance", "물질명·성분", "Substance identity", "제품·노출", "Product and exposure", "시험물질 식별자료", "Test-article identity records"),
    ("review_metadata.product_version", "제품·시험물질 버전", "Product / test-article version", "제품·노출", "Product and exposure", "시험물질 사양·버전", "Test-article specification and version"),
    ("product.route", "예정 투여경로", "Planned route", "제품·노출", "Product and exposure", "고객 개발계획", "Sponsor development plan"),
    ("product.treatment_duration", "예정 투여기간", "Planned treatment duration", "제품·노출", "Product and exposure", "고객 투여기간·개발단계", "Planned treatment duration and development stage"),
    ("product.frequency", "예정 투여일정", "Planned dosing schedule", "제품·노출", "Product and exposure", "고객 투여주기·일정", "Sponsor dosing frequency and schedule"),
    ("exposure_basis", "예정 용량 또는 사람 노출 근거", "Planned dose or human exposure basis", "제품·노출", "Product and exposure", "예정 용량 또는 Cmax/AUC의 원자료·단위", "Planned dose or source-backed Cmax/AUC with units"),
    ("context_of_use.question_of_interest", "이번에 판단할 독성질문", "Toxicological question", "판단 목적", "Decision context", "대상 장기·질문·판단 목적", "Target endpoint, question and decision purpose"),
    ("context_of_use.development_stage", "개발단계", "Development stage", "판단 목적", "Decision context", "현재 개발단계", "Current development stage"),
    ("context_of_use.target_endpoint", "실제 평가 영역", "Active assessment endpoint", "판단 목적", "Decision context", "평가할 장기·기능", "Endpoint to assess"),
)


def is_known_value(value: Any) -> bool:
    """A placeholder is not confirmation merely because it is nonempty."""
    if value is None or isinstance(value, bool):
        return False
    if not isinstance(value, str):
        return False
    value = " ".join(value.split())
    return bool(value) and not _UNKNOWN.search(value)


def _field(inp: Any, path: str) -> str:
    section, name = path.split(".", 1)
    value = getattr(getattr(inp, section, None), name, "")
    return value if isinstance(value, str) else ""


def build_assessment_readiness(project: Any, result: Any = None) -> dict:
    """Return actionable field/group states without claiming safety readiness.

    ``provided_unverified`` means input is present, not that its scientific
    applicability or provenance has passed. Only a current strict result can
    supply a review/ontology status; the helper never manufactures one.
    """
    inp = project.assessment_input
    runtime_result = result is not None and not isinstance(result, dict) and hasattr(result, "to_dict")
    if result is None:
        result = getattr(project, "last_result", None)
    if hasattr(result, "to_dict"):
        result = result.to_dict()
    payload = result if isinstance(result, dict) else {}
    audit = payload.get("audit", {})
    audit = audit if isinstance(audit, dict) else {}
    ontology = payload.get("ontology_validation", {})
    ontology = ontology if isinstance(ontology, dict) else {}
    # A stale imported result must not attest to the current input.
    current_result = False
    if audit.get("snapshot_hash"):
        from .assessment_service import project_snapshot
        try:
            current_result = audit["snapshot_hash"] == project_snapshot(project)
        except (ValueError, TypeError, AttributeError):
            pass
    accepted = [a for a in getattr(project, "assertions", [])
                if getattr(a, "review_status", "") in {"승인", "수정"}]
    verified_paths: set[str] = set()
    assessed_now = current_result and runtime_result
    if assessed_now and audit.get("provenance_verified"):
        missing = set(audit.get("missing_source_fields", []))
        verified_paths = {a.field_path for a in accepted if a.field_path not in missing}
    fields = []
    exposure_paths = ("product.planned_dose", "product.human_cmax", "product.human_auc")
    for path, ko, en, group_ko, group_en, source_ko, source_en in _FIELDS:
        if path == "exposure_basis":
            known_paths = [p for p in exposure_paths if is_known_value(_field(inp, p))]
            value = " / ".join(_field(inp, p) for p in known_paths)
            known = bool(known_paths)
            reviewed = known and any(p in verified_paths for p in known_paths)
            paths = list(exposure_paths)
        else:
            value = _field(inp, path)
            # A question may legitimately discuss missing exposure data. Its
            # presence is not scientific confirmation of those data.
            known = (bool(value.strip()) and _UNKNOWN.fullmatch(value.strip()) is None
                     if path == "context_of_use.question_of_interest" else is_known_value(value))
            reviewed = known and path in verified_paths
            paths = [path]
        state = "source_reviewed" if reviewed else "provided_unverified" if known else "missing_or_unknown"
        location_ko, location_en = ("평가 입력 → Context of Use", "Assessment input → Context of Use") if path.startswith("context_of_use.") else (
            ("평가 입력 → 보조근거·Governance", "Assessment input → Supporting evidence / Governance") if path.startswith("review_metadata.") else
            ("평가 입력 → 제품·노출", "Assessment input → Product and exposure"))
        fields.append({"field_path": path, "input_paths": paths, "label_ko": ko, "label_en": en,
                       "group_ko": group_ko, "group_en": group_en, "value": value,
                       "status": state, "provided": known, "source_reviewed": bool(reviewed),
                       "required_evidence_ko": source_ko, "required_evidence_en": source_en,
                       "input_location_ko": location_ko,
                       "input_location_en": location_en,
                       "owner_ko": "고객 개발담당자·검토자", "owner_en": "Sponsor development owner and reviewer"})
    from .role_policy import ai_result_is_available, nam_run_is_valid
    method_available = bool((ai_result_is_available(inp)
        and is_known_value(inp.ai_model.model_name) and is_known_value(inp.ai_model.model_version)) or nam_run_is_valid(inp))
    gaps = [f for f in fields if not f["provided"]]
    groups = [
        {"key": "input", "label_ko": "개발조건 입력", "label_en": "Development inputs",
         "status": "incomplete" if gaps else "provided_unverified",
         "detail_ko": "미확인 항목은 자료를 요청하고, 형식 통과를 위해 임의 값을 넣지 않습니다.",
         "detail_en": "Request missing data; do not invent values to satisfy a schema."},
        {"key": "method", "label_ko": "현재 후보의 평가방법", "label_en": "Method for this candidate",
         "status": "available_for_review" if method_available else "not_available",
         "detail_ko": "해석 가능한 AI 출력 또는 유효한 NAM 실행이 있어야 합니다. 방법의 적합성은 별도 검토합니다.",
         "detail_en": "An interpretable AI output or valid NAM run is required; fitness remains a separate review."},
        {"key": "provenance", "label_ko": "근거 검토·원문 추적", "label_en": "Reviewed evidence and provenance",
         "status": "reviewed" if assessed_now and audit.get("provenance_verified") else "review_needed",
         "detail_ko": "입력값이나 공개 초록을 승인된 독성 근거로 자동 변환하지 않습니다.",
         "detail_en": "Inputs or public abstracts are not automatically approved toxicity evidence."},
        {"key": "ontology", "label_ko": "온톨로지 입력 요건", "label_en": "Ontology input requirements",
         "status": ("conforms" if ontology.get("conforms") else "incomplete") if assessed_now else "not_checked",
         "detail_ko": "구조 검증 통과와 생물학적 타당성·안전성은 다른 판단입니다.",
         "detail_en": "Schema conformance is separate from biological validity and safety."},
        {"key": "expert", "label_ko": "범위가 정해진 전문가 검토", "label_en": "Scoped expert review",
         "status": "reviewed" if assessed_now and audit.get("expert_review_valid") else "not_reviewed",
         "detail_ko": "실제 검토자·범위·시점·현재 snapshot 확인이 필요합니다. 검토는 자료 상한을 올리지 않습니다.",
         "detail_en": "A real reviewer, scope, timestamp and current snapshot are required; review does not raise the data ceiling."},
    ]
    return {"schema_version": "ntr-readiness-1", "status": "input_needed" if gaps else "scientific_review_needed",
            "fields": fields, "blocking_fields": [f["field_path"] for f in gaps], "groups": groups,
            "accepted_assertion_count": len(accepted), "result_is_current": current_result,
            "result_origin": "current_runtime_result" if assessed_now else "stored_result_requires_rerun" if payload else "not_assessed",
            "ontology_issues": ontology.get("issues", []) if current_result else [],
            "limitations_ko": ["준비상태는 독성·안전 등급 또는 R0-R5 승인이 아닙니다.",
                               "빈 네 항목을 채워도 방법·출처·검토 Gate가 남으면 R0가 유지될 수 있습니다."],
            "limitations_en": ["Preparation status is not a toxicity/safety grade or R0-R5 approval.",
                               "Filling missing inputs cannot overcome remaining method, source or review gates."]}
