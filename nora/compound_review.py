"""Start independent compound reviews without carrying over scientific claims.

Names are user-entered labels. Whitespace/width normalization is not a chemical
identity resolver: synonyms, salts, formulations and letter case are not merged.
"""
from __future__ import annotations

from .endpoint_profiles import PROFILE_BY_KEY
from .models import AssessmentInput
from .projects import ProjectBundle, ProjectStore, _normalized_compound_text


def normalize_compound_name(name: str) -> str:
    if not isinstance(name, str):
        raise ValueError("화합물·성분명은 문자열로 입력하십시오.")
    normalized = _normalized_compound_text(name)
    if not normalized or "\x00" in normalized:
        raise ValueError("화합물·성분명을 입력하십시오.")
    return normalized


def _same_name(value: object, expected: str) -> bool:
    return isinstance(value, str) and _normalized_compound_text(value) == expected


def _workspace_identity_issue(project: ProjectBundle, expected: str) -> str:
    if not isinstance(project.endpoint_workspaces, dict):
        return "작업공간의 성분 정보를 확인할 수 없습니다."
    for key, entry in project.endpoint_workspaces.items():
        if key not in PROFILE_BY_KEY:
            continue
        if not isinstance(entry, dict):
            return f"{key} 작업공간의 성분 정보를 확인할 수 없습니다."
        saved_input = entry.get("assessment_input")
        product = saved_input.get("product") if isinstance(saved_input, dict) else None
        active_substance = product.get("active_substance") if isinstance(product, dict) else None
        if not _same_name(active_substance, expected):
            return f"{key} 작업공간의 유효성분이 현재 성분 검토와 일치하지 않습니다."
    return ""


def compound_identity_issue(project: ProjectBundle) -> str:
    """Report a bound identity conflict; unnamed legacy projects remain readable."""
    declared = getattr(project, "compound_name", "")
    if not isinstance(declared, str):
        return "프로젝트 성분명의 값 형식이 올바르지 않습니다."
    expected = _normalized_compound_text(declared)
    if not expected:
        return ""
    if not _same_name(project.assessment_input.product.active_substance, expected):
        return "프로젝트 성분명과 현재 평가 입력의 유효성분이 일치하지 않습니다."
    return _workspace_identity_issue(project, expected)


def create_compound_project(name: str, owner: str = "") -> ProjectBundle:
    """Create an unassessed project using only the declared ingredient label."""
    normalized = normalize_compound_name(name)
    project = ProjectBundle.new(name=f"성분 검토 · {normalized}", owner=owner)
    project.compound_name = normalized
    inp = project.assessment_input
    inp.context_of_use.question_of_interest = ""
    inp.context_of_use.development_stage = "미확인"
    inp.product.active_substance = normalized
    inp.product.product_name = normalized
    inp.product.modality = "미확인"
    inp.product.route = "미확인"
    inp.product.exposure_pattern = "미확인"
    inp.product.target_organs = "미확인"
    inp.product.distribution_status = "불명확"
    inp.ai_model.use_ai = False
    inp.ai_model.result = "미평가"
    inp.ai_model.model_type = ""
    inp.ai_model.domain_modalities = []
    inp.nam_assay.use_nam = False
    inp.nam_assay.nam_type = ""
    inp.nam_assay.system_origin = "불명확"
    inp.nam_assay.result = "미측정"
    inp.nam_assay.cell_types = []
    inp.nam_assay.endpoints = []
    inp.nam_assay.metabolic_competence = "불명확"
    inp.nam_assay.exposure_design = "불명확"
    inp.nam_assay.positive_control = "불명확"
    inp.nam_assay.negative_control = "불명확"
    inp.nam_assay.carrier_only_control = "불명확"
    inp.nam_assay.active_only_control = "불명확"
    inp.nam_assay.protocol_completeness = "불명확"
    inp.nam_assay.reproducibility = "미확인"
    inp.supporting_evidence.evidence_traceable = False
    inp.supporting_evidence.version_locked = False
    project.add_event("성분별 전임상 검토 시작", normalized)
    return project


def _has_meaningful_data(project: ProjectBundle) -> bool:
    return bool(
        getattr(project, "compound_name", "") or project.description or project.documents or project.assertions
        or getattr(project, "validation_runs", []) or getattr(project, "structure_runs", [])
        or project.last_result is not None or project.assessment_history or project.endpoint_workspaces
        or project.assessment_input.to_dict() != AssessmentInput().to_dict()
        or project.project_name not in {"새 NTR 프로젝트", "NTR 프로젝트", "New NTR project", "New NTR Project", "NTR Project"}
    )


def save_review_if_meaningful(project: ProjectBundle, store: ProjectStore) -> bool:
    """Preserve entered legacy or bound review data before leaving a project."""
    if not _has_meaningful_data(project):
        return False
    store.save(project)
    return True


def start_compound_review(
    current: ProjectBundle | None,
    name: str,
    store: ProjectStore,
) -> ProjectBundle:
    """Bind a consistent existing ingredient, otherwise create a fresh review.

    Validate before saving anything. Other records with the same name are left
    for explicit user selection; starting a new review never silently loads one.
    """
    normalized = normalize_compound_name(name)
    if current is not None:
        declared = getattr(current, "compound_name", "")
        can_bind = (
            isinstance(declared, str)
            and (not _normalized_compound_text(declared) or _same_name(declared, normalized))
            and _same_name(current.assessment_input.product.active_substance, normalized)
            and not _workspace_identity_issue(current, normalized)
        )
        if can_bind:
            if declared != normalized:
                current.compound_name = normalized
                current.add_event("기존 성분 검토 연결", normalized)
            store.save(current)
            return current
        save_review_if_meaningful(current, store)
    project = create_compound_project(normalized, owner=current.owner if current is not None else "")
    store.save(project)
    return project
