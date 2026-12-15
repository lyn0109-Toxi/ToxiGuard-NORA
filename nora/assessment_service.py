"""Project assessment boundary: source checks, snapshots, SHACL and role policy."""
from __future__ import annotations

import copy
import json
from datetime import datetime, timezone
from hashlib import sha256
from typing import Any, get_args, get_type_hints

from . import __ontology_version__, __rule_set_version__
from .assertions import _coerce, reviewed_assertion_conflicts
from .engine import evaluate
from .evidence_review import application_blockers
from .models import AssessmentInput, AssessmentResult, DataGap, GateResult, input_type_issues
from .role_policy import ai_result_is_available, nam_run_is_valid, uses_assay_specific_exposure
from .ntr_ontology import build_review_graph, validate_review_graph
from .projects import ProjectBundle
from .endpoint_profiles import profile_for_endpoint
from .compound_review import compound_identity_issue, normalize_compound_name

REVIEW_FIELDS = ("expert_reviewer", "expert_reviewed_at", "expert_review_scope", "expert_review_snapshot")


def _snapshot_input(inp: AssessmentInput) -> dict[str, Any]:
    """Canonicalize typed floats so an unchanged form save retains its review."""
    payload = inp.to_dict()
    for section_name, values in payload.items():
        section = getattr(inp, section_name)
        for name, annotation in get_type_hints(type(section)).items():
            value = values[name]
            if (annotation is float or float in get_args(annotation)) and type(value) in {int, float}:
                try:
                    number = float(value)
                except OverflowError as exc:
                    raise ValueError(f"Unrepresentable numeric input: {section_name}.{name}") from exc
                if type(value) is int and number != value:
                    continue  # Preserve exact integers that a float would round.
                values[name] = 0.0 if number == 0 else number
    return payload


def project_snapshot(project: ProjectBundle) -> str:
    """Content hash independent of row order, result timestamps and attestation."""
    inp = _snapshot_input(project.assessment_input)
    for field in REVIEW_FIELDS:
        inp["review_metadata"].pop(field, None)
    payload = {
        "project_id": project.project_id,
        "input": inp,
        "documents": sorted((d.to_dict() for d in project.documents), key=lambda d: (d["document_id"], d["sha256"])),
        "assertions": sorted((a.to_dict() for a in project.assertions), key=lambda a: (a["assertion_id"], a["field_path"], a["proposed_value"])),
        "ontology": __ontology_version__,
        "policy": __rule_set_version__,
    }
    # A matching declared name is already part of the hashed active substance.
    # Keep equivalent legacy bindings stable, while hashing conflicting labels.
    declared = getattr(project, "compound_name", "")
    if declared:
        actual = inp["product"]["active_substance"]
        actual_name = normalize_compound_name(actual) if actual else ""
        if normalize_compound_name(declared) != actual_name:
            payload["declared_compound_name"] = declared
    from .compound_lookup_service import lookup_review_content
    lookup_content = lookup_review_content(project)
    if lookup_content:
        payload["public_toxicity_review"] = lookup_content
    case = getattr(project, "case_evidence", {})
    if case:
        from .case_evidence_service import validate_case_evidence
        validate_case_evidence(case, compound_name=project.compound_name or project.assessment_input.product.active_substance)
        # Updating reference facts invalidates a previous review snapshot;
        # importing them never approves an assertion or raises an evidence role.
        payload["structured_reference_review"] = case
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return sha256(encoded.encode("utf-8")).hexdigest()


def _valid_timestamp(value: str) -> bool:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed.tzinfo is not None and parsed <= datetime.now(timezone.utc)
    except (TypeError, ValueError):
        return False


def record_expert_review(project: ProjectBundle, reviewer: str, scope: str) -> str:
    """Record an explicit review of this content; never raise its technical ceiling."""
    if not reviewer.strip() or not scope.strip():
        raise ValueError("검토자 이름과 검토 범위를 입력하십시오.")
    inp = project.assessment_input
    inp.supporting_evidence.expert_reviewed = True
    metadata = inp.review_metadata
    metadata.expert_reviewer = reviewer.strip()
    metadata.expert_review_scope = scope.strip()
    metadata.expert_reviewed_at = datetime.now(timezone.utc).isoformat()
    metadata.expert_review_snapshot = project_snapshot(project)
    project.archive_last_result()
    project.add_event("현재 근거·COU 전문가 검토 기록", scope.strip(), reviewer.strip())
    return metadata.expert_review_snapshot


def critical_source_fields(inp: AssessmentInput, *, require_compound_identity: bool = False) -> list[str]:
    """Facts that must be source-backed before high-impact use under this profile."""
    paths = [f"product.{field}" for field in (
        "product_name", "modality", "route", "exposure_pattern", "frequency", "treatment_duration",
        "test_article_representativeness", "distribution_status",
    )]
    profile = profile_for_endpoint(inp.context_of_use.target_endpoint)
    assay_exposure = uses_assay_specific_exposure(inp)
    if assay_exposure:
        paths.remove("product.distribution_status")
    paths += ["review_metadata.product_version", "review_metadata.test_article_batch"]
    if require_compound_identity:
        paths.append("product.active_substance")
    if inp.review_metadata.endpoint_criteria:
        paths.append("review_metadata.endpoint_criteria")
    if inp.ai_model.use_ai:
        paths += [f"ai_model.{field}" for field in inp.ai_model.__dataclass_fields__
                  if field not in {"use_ai", "known_limitations"}]
    if inp.nam_assay.use_nam:
        profile = profile_for_endpoint(inp.context_of_use.target_endpoint)
        omitted = {"use_nam"}
        if assay_exposure:
            omitted.add("qivive_pbpk")
        if profile and profile.key != "liver":
            if not profile.needs_metabolism:
                omitted.add("metabolic_competence")
            if not profile.needs_immune:
                omitted.add("immune_competence")
        paths += [f"nam_assay.{field}" for field in inp.nam_assay.__dataclass_fields__ if field not in omitted]
        paths += [f"review_metadata.{field}" for field in (
            "nam_method_id", "nam_method_version", "nam_protocol_id", "nam_protocol_version",
            "nam_exposure_duration", "nam_exposure_schedule", "nam_exposure_route",
        )]
        if inp.review_metadata.narrow_cou:
            paths += ["review_metadata.nam_external_validation"]
            if not profile or not profile.is_exposure_only:
                paths.append("review_metadata.nam_false_negative_characterized")
    paths += [f"supporting_evidence.{field}" for field in (
        "mechanistic_evidence", "class_or_clinical_evidence", "quantitative_biodistribution", "pk_tk_evidence",
        "existing_in_vivo_evidence", "human_evidence",
    ) if getattr(inp.supporting_evidence, field)]
    paths += [f"product.{field}" for field in ("human_cmax", "human_auc") if getattr(inp.product, field)]
    # Blank optional fields are not claims. Required completeness is checked by
    # SHACL and the policy; unknown values are never silently replaced.
    return [path for path in paths if _field_value(inp, path) not in (None, "", [])]


def _field_value(inp: AssessmentInput, path: str) -> Any:
    parent, field = path.split(".", 1)
    return getattr(getattr(inp, parent), field)


def missing_source_fields(project: ProjectBundle) -> list[str]:
    reviewed = [a for a in project.assertions if a.review_status in {"승인", "수정"}]
    missing = []
    for path in critical_source_fields(project.assessment_input, require_compound_identity=bool(getattr(project, "compound_name", ""))):
        actual = _field_value(project.assessment_input, path)
        candidates = [a for a in reviewed if a.field_path == path]
        if isinstance(actual, list):
            values = set()
            for assertion in candidates:
                converted = _coerce(assertion.proposed_value, assertion.value_type)
                if isinstance(converted, list):
                    values.update(converted)
            matches = set(actual) == values
        else:
            matches = any(_coerce(a.proposed_value, a.value_type) == actual for a in candidates)
        if not matches:
            missing.append(path)
    return sorted(set(missing))


def independent_group_count(project: ProjectBundle) -> int:
    """Merge explicitly shared original-data groups and duplicate document hashes."""
    inp = project.assessment_input
    scientific_fields = set()
    if ai_result_is_available(inp):
        scientific_fields.add("ai_model.result")
    if nam_run_is_valid(inp):
        scientific_fields.add("nam_assay.result")
    scientific_fields.update(f"supporting_evidence.{key}" for key in (
        "mechanistic_evidence", "class_or_clinical_evidence", "quantitative_biodistribution",
        "pk_tk_evidence", "existing_in_vivo_evidence", "human_evidence",
    ) if getattr(inp.supporting_evidence, key))
    selected_ids = {
        a.source_document_id for a in project.assertions
        if a.review_status in {"승인", "수정"} and a.field_path in scientific_fields
        and _coerce(a.proposed_value, a.value_type) == _field_value(inp, a.field_path)
    }
    labels = project.assessment_input.review_metadata.independence_groups
    docs = [d for d in project.documents if d.document_id in selected_ids and labels.get(d.document_id, "").strip()]
    parent = {d.document_id: d.document_id for d in docs}

    def find(key):
        while parent[key] != key:
            parent[key] = parent[parent[key]]
            key = parent[key]
        return key

    for index, left in enumerate(docs):
        for right in docs[index + 1:]:
            if left.sha256 == right.sha256 or labels[left.document_id].strip() == labels[right.document_id].strip():
                parent[find(left.document_id)] = find(right.document_id)
    return len({find(key) for key in parent})


def assess_project(project: ProjectBundle) -> AssessmentResult:
    """The UI must use this strict path, never the legacy attestation evaluator."""
    inp = copy.deepcopy(project.assessment_input)
    type_issues = input_type_issues(inp)
    if type_issues:
        issues = [{"focus_node": project.project_id, "path": path,
                   "message": "입력 필드의 값 형식이 맞지 않습니다.", "severity": "Violation"} for path in type_issues]
        rejected = evaluate(AssessmentInput(), assurance={"schema_conforms": False, "schema_issues": issues,
            "provenance_verified": False, "accepted_assertion_count": 0, "independent_group_count": 0,
            "snapshot_hash": "invalid-input-types", "expert_review_valid": False,
            "high_impact_coverage_complete": False, "missing_source_fields": type_issues})
        rejected.ontology_validation = {"conforms": False, "issues": issues, "report_turtle": "", "ontology_version": __ontology_version__}
        rejected.audit["input_type_errors"] = type_issues
        return rejected
    try:
        snapshot = project_snapshot(project)
    except (ValueError, TypeError):
        # Preserve invalid numeric input for the engine's rejection trace.
        snapshot = "invalid-noncanonical-input"
    selected = [a for a in project.assertions if a.review_status in {"승인", "수정"}]
    blockers = application_blockers(project.assertions, project.documents)
    identity_issue = compound_identity_issue(project)
    if identity_issue:
        blockers["compound_identity"] = [identity_issue]
    conflicts = reviewed_assertion_conflicts(project.assertions)
    review_missing = [a.assertion_id for a in selected
                      if not a.reviewed_by.strip() or not _valid_timestamp(a.reviewed_at_utc)]
    graph = build_review_graph(inp, assertions=project.assertions, documents=project.documents,
                               project_id=project.project_id, project_name=project.project_name)
    validation = validate_review_graph(graph)
    metadata = inp.review_metadata
    expert_valid = bool(
        snapshot != "invalid-noncanonical-input" and metadata.expert_review_snapshot == snapshot
        and metadata.expert_reviewer.strip() and metadata.expert_review_scope.strip()
        and _valid_timestamp(metadata.expert_reviewed_at) and inp.supporting_evidence.expert_reviewed
    )
    missing = missing_source_fields(project)
    assurance = {
        "schema_conforms": validation["conforms"], "schema_issues": validation["issues"],
        "provenance_verified": bool(selected) and not blockers and not review_missing and not conflicts,
        "accepted_assertion_count": len(selected), "independent_group_count": independent_group_count(project),
        "snapshot_hash": snapshot, "expert_review_valid": expert_valid,
        "high_impact_coverage_complete": not missing, "missing_source_fields": missing,
    }
    profile = profile_for_endpoint(inp.context_of_use.target_endpoint)
    allowed = {criterion.key for criterion in profile.criteria} if profile else set()
    verified = set()
    # Each confirmed domain condition must also occur in a selected, reviewed
    # source assertion. A checked form control alone cannot pass a domain gate.
    if assurance["provenance_verified"]:
        for assertion in selected:
            if assertion.field_path == "review_metadata.endpoint_criteria" and assertion.value_type == "list":
                verified.update(_coerce(assertion.proposed_value, "list"))
    assurance["verified_endpoint_criteria"] = sorted(verified & allowed & set(metadata.endpoint_criteria))
    # These facts come from the selected project evidence. Legacy checkboxes
    # cannot certify a source or an expert review in the application pipeline.
    inp.supporting_evidence.evidence_traceable = assurance["provenance_verified"]
    inp.supporting_evidence.assertions_reviewed = assurance["provenance_verified"]
    inp.supporting_evidence.expert_reviewed = expert_valid
    assessed = evaluate(inp, assurance=assurance)
    assessed.audit.update({
        "snapshot_hash": snapshot, "expert_review_valid": expert_valid,
        "source_blockers": blockers, "review_metadata_missing": review_missing,
        "assertion_conflicts": conflicts, "missing_source_fields": missing,
        "provenance_verified": assurance["provenance_verified"],
        "accepted_assertion_ids": sorted(a.assertion_id for a in selected),
        "verified_endpoint_criteria": assurance["verified_endpoint_criteria"],
        "compound_name": getattr(project, "compound_name", ""),
        "compound_identity_issue": identity_issue,
    })
    _attach_compound_issue(assessed, identity_issue)
    final_graph = build_review_graph(inp, result=assessed, assertions=project.assertions, documents=project.documents,
                                     project_id=project.project_id, project_name=project.project_name)
    assessed.ontology_validation = validate_review_graph(final_graph)
    if validation["conforms"] and not assessed.ontology_validation["conforms"]:
        assurance["schema_conforms"] = False
        assurance["schema_issues"] = assessed.ontology_validation["issues"]
        rejected = evaluate(inp, assurance=assurance)
        rejected.audit.update(assessed.audit)
        rejected.ontology_validation = assessed.ontology_validation
        _attach_compound_issue(rejected, identity_issue)
        return rejected
    return assessed


def _attach_compound_issue(result: AssessmentResult, issue: str) -> None:
    if not issue:
        return
    result.rule_trace.append({"rule_id": "ET-R014", "gate": "compound_identity", "status": "FAIL",
                              "maximum_role": 0, "reason": issue})
    result.gates.append(GateResult("성분 식별", "미통과", issue, "Evidence Role R0"))
    result.data_gaps.append(DataGap("CMP-G001", "검토 성분과 입력·근거의 식별 불일치", issue,
                                   "결정 제한", "ET-R014", "Evidence Role R0",
                                   "현재 성분과 원문의 성분을 확인하십시오. 다른 성분은 새 검토로 시작하십시오."))
