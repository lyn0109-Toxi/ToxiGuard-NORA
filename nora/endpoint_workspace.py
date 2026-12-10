"""Independent endpoint inputs, assertions and snapshot-bound result caches.

Documents belong to a project. Scientific assertions, method cards and expert
reviews belong to the endpoint workspace in which they were assessed.
"""
from __future__ import annotations

from copy import deepcopy
from functools import lru_cache
import json
from typing import Any

from .assessment_service import assess_project, project_snapshot
from .compound_review import compound_identity_issue
from .endpoint_profiles import PROFILES, profile_for_endpoint
from .evidence import EvidenceAssertion
from .models import AssessmentInput, AssessmentResult
from .projects import ProjectBundle


def _entry(project: ProjectBundle) -> dict[str, Any]:
    return deepcopy({
        "assessment_input": project.assessment_input.to_dict(),
        "assertions": [claim.to_dict() for claim in project.assertions],
        "last_result": project.last_result,
        "assessment_history": project.assessment_history,
    })


def remember_endpoint_result(project: ProjectBundle, result: AssessmentResult) -> None:
    profile = profile_for_endpoint(project.assessment_input.context_of_use.target_endpoint)
    if profile is None:
        if result.evidence_role != 0:
            raise ValueError("미등록 영역에는 R0 이외의 역할을 저장할 수 없습니다.")
        project.last_result = result.to_dict()
        return
    project.last_result = result.to_dict()
    project.endpoint_workspaces[profile.key] = _entry(project)


def switch_endpoint(project: ProjectBundle, key: str, *, updated_input: AssessmentInput | None = None) -> None:
    """Save the old workspace before switching; never transplant its NAM result."""
    identity_issue = compound_identity_issue(project)
    if identity_issue:
        raise ValueError(identity_issue)
    profile = profile_for_endpoint(key)
    if profile is None:
        raise ValueError("지원하지 않는 전임상 영역입니다: " + str(key))
    saved = project.endpoint_workspaces.get(profile.key)
    if saved:
        saved_input = AssessmentInput.from_dict(saved.get("assessment_input", {}))
        saved_profile = profile_for_endpoint(saved_input.context_of_use.target_endpoint)
        if saved_profile is None or saved_profile.key != profile.key:
            raise ValueError("저장한 작업공간과 평가 영역이 일치하지 않습니다.")
        saved_candidate = deepcopy(project)
        saved_candidate.assessment_input = saved_input
        saved_issue = compound_identity_issue(saved_candidate)
        if saved_issue:
            raise ValueError(saved_issue)
    old = profile_for_endpoint(project.assessment_input.context_of_use.target_endpoint)
    if old and old.key == profile.key and updated_input is None:
        return
    if updated_input is not None:
        target = profile_for_endpoint(updated_input.context_of_use.target_endpoint)
        if target is None or target.key != profile.key:
            raise ValueError("입력과 선택한 영역이 일치하지 않습니다.")
        updated_candidate = deepcopy(project)
        updated_candidate.assessment_input = updated_input
        updated_issue = compound_identity_issue(updated_candidate)
        if updated_issue:
            raise ValueError(updated_issue)
    previous_input = project.assessment_input
    previous_claims = project.assertions
    if old:
        project.endpoint_workspaces[old.key] = _entry(project)
    if saved:
        inp = AssessmentInput.from_dict(deepcopy(saved["assessment_input"]))
        claims = [EvidenceAssertion.from_dict(item) for item in deepcopy(saved.get("assertions", []))]
        last_result = deepcopy(saved.get("last_result"))
        history = deepcopy(saved.get("assessment_history", []))
    else:
        inp = AssessmentInput()
        inp.context_of_use.target_endpoint = profile.endpoint
        inp.context_of_use.question_of_interest = ""
        if profile.is_exposure_only:
            inp.context_of_use.objective = "특정 노출시험 축소 가능성 평가"
        inp.product = deepcopy(previous_input.product)
        inp.ai_model.use_ai = False
        inp.ai_model.endpoint = profile.endpoint
        inp.ai_model.result = "미평가"
        inp.nam_assay.use_nam = False
        inp.nam_assay.assessed_endpoint = profile.endpoint
        inp.nam_assay.nam_type = ""
        inp.nam_assay.system_origin = "불명확"
        inp.nam_assay.cell_types = []
        inp.nam_assay.endpoints = []
        inp.nam_assay.result = "미측정"
        inp.nam_assay.metabolic_competence = "불명확"
        inp.nam_assay.immune_competence = "불명확"
        inp.nam_assay.exposure_design = "불명확"
        inp.nam_assay.reproducibility = "불명확"
        inp.nam_assay.measured_exposure = "불명확"
        inp.nam_assay.qivive_pbpk = "불명확"
        inp.nam_assay.positive_control = "불명확"
        inp.nam_assay.negative_control = "불명확"
        inp.nam_assay.protocol_completeness = "불명확"
        inp.review_metadata.sponsor_name = previous_input.review_metadata.sponsor_name
        inp.review_metadata.product_version = previous_input.review_metadata.product_version
        inp.review_metadata.test_article_batch = previous_input.review_metadata.test_article_batch
        inp.review_metadata.population = previous_input.review_metadata.population
        inp.review_metadata.independence_groups = deepcopy(previous_input.review_metadata.independence_groups)
        claims = deepcopy([claim for claim in previous_claims if claim.field_path.startswith("product.")])
        last_result, history = None, []
    if updated_input is not None:
        if last_result is not None:
            history.append(last_result)
        inp, last_result = deepcopy(updated_input), None
    project.assessment_input = inp
    project.assertions = claims
    project.last_result = last_result
    project.assessment_history = history
    project.add_event("전임상 평가 영역 전환", profile.endpoint)
    project.endpoint_workspaces[profile.key] = _entry(project)


def endpoint_result_states(project: ProjectBundle) -> dict[str, dict[str, Any]]:
    """Display a cached role only while its exact source/input snapshot matches."""
    entries = dict(project.endpoint_workspaces)
    active = profile_for_endpoint(project.assessment_input.context_of_use.target_endpoint)
    if active:
        entries[active.key] = _entry(project)
    if compound_identity_issue(project):
        return {
            profile.key: {"role": None, "stale": isinstance(entries.get(profile.key), dict)
                          and isinstance(entries[profile.key].get("last_result"), dict)}
            for profile in PROFILES
        }
    states = {}
    for profile in PROFILES:
        saved = entries.get(profile.key, {})
        result = saved.get("last_result")
        state = {"role": None, "stale": False}
        if isinstance(result, dict):
            state["stale"] = True
            role = result.get("evidence_role")
            try:
                candidate = deepcopy(project)
                candidate.assessment_input = AssessmentInput.from_dict(saved["assessment_input"])
                candidate.assertions = [EvidenceAssertion.from_dict(item) for item in saved.get("assertions", [])]
                if compound_identity_issue(candidate):
                    states[profile.key] = state
                    continue
                same_endpoint = profile_for_endpoint(candidate.assessment_input.context_of_use.target_endpoint)
                snapshot = result.get("audit", {}).get("snapshot_hash")
                if (same_endpoint and same_endpoint.key == profile.key and type(role) is int
                        and 0 <= role <= 5 and snapshot and snapshot == project_snapshot(candidate)):
                    # Imported JSON can contain an edited result. Re-evaluate
                    # the source snapshot rather than trusting its saved role.
                    payload = {"project_id": candidate.project_id,
                               "compound_name": getattr(candidate, "compound_name", ""),
                               "compound_lookup": deepcopy(getattr(candidate, "compound_lookup", {})),
                               "assessment_input": candidate.assessment_input.to_dict(),
                               "documents": [item.to_dict() for item in candidate.documents],
                               "assertions": [item.to_dict() for item in candidate.assertions]}
                    confirmed = _validated_role(json.dumps(payload, ensure_ascii=False, sort_keys=True, allow_nan=False))
                    state = {"role": confirmed, "stale": False}
            except (KeyError, TypeError, ValueError, AttributeError):
                pass
        states[profile.key] = state
    return states


@lru_cache(maxsize=128)
def _validated_role(payload: str) -> int:
    return assess_project(ProjectBundle.from_dict(json.loads(payload))).evidence_role
