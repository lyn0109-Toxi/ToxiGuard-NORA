from __future__ import annotations

from dataclasses import asdict, dataclass, field
import types
from typing import Any, Union, get_args, get_origin, get_type_hints


@dataclass
class ContextOfUse:
    objective: str = "동물시험 범위 축소 가능성 평가"
    question_of_interest: str = ""
    development_stage: str = "후보물질 선정"
    target_endpoint: str = "초기 간독성"
    intended_evidence_role: str = "R4 · 동물시험 축소 지원"
    jurisdiction: str = "연구용 / 내부 의사결정"
    model_influence: int = 3
    decision_consequence: int = 3
    decision_owner: str = ""


@dataclass
class ProductContext:
    product_name: str = ""
    modality: str = "siRNA + 나노의약품"
    indication: str = ""
    active_substance: str = ""
    target_mechanism: str = ""
    carrier_formulation: str = ""
    route: str = "정맥투여"
    planned_dose: str = ""
    exposure_pattern: str = "반복 노출"
    frequency: str = ""
    treatment_duration: str = ""
    target_organs: str = "간, 비장"
    human_cmax: str = ""
    human_auc: str = ""
    distribution_status: str = "정성적 자료"
    test_article_representativeness: str = "불명확"


@dataclass
class AIModelCard:
    """Structured model card for prediction-level toxicity assurance.

    The legacy fields remain intact for project-file compatibility. The v0.8
    fields separate data credibility, ground truth, model-level performance,
    individual-prediction reliability, and lifecycle governance.
    """

    use_ai: bool = True
    model_name: str = ""
    model_version: str = ""
    model_type: str = "Machine learning classifier"
    endpoint: str = "초기 간독성"
    result: str = "음성 / 낮은 위험 예측"
    probability_percent: float | None = None
    probability_type: str = "불명확"

    # Endpoint and ground truth
    endpoint_definition: str = ""
    reference_standard: str = "불명확"
    label_quality: str = "불명확"
    missing_label_policy: str = "불명확"
    time_window_defined: bool = False
    severity_threshold_defined: bool = False

    # Dataset credibility and leakage controls
    dataset_source: str = ""
    dataset_version: str = ""
    training_sample_size: int | None = None
    positive_class_percent: float | None = None
    split_strategy: str = "불명확"
    test_set_independence: str = "불명확"
    leakage_assessment: str = "미평가"
    duplicate_assessment: str = "미평가"

    # Model-level performance
    external_validation: str = "부분적으로 확인"
    external_validation_representativeness: str = "불명확"
    sensitivity_percent: float | None = None
    specificity_percent: float | None = None
    false_negative_rate_percent: float | None = None
    false_positive_rate_percent: float | None = None
    ppv_percent: float | None = None
    npv_percent: float | None = None
    balanced_accuracy_percent: float | None = None
    auroc: float | None = None
    auprc: float | None = None
    performance_confidence_intervals: str = "불명확"
    decision_threshold: float | None = None

    # Calibration
    calibration_status: str = "불명확"
    brier_score: float | None = None
    calibration_slope: float | None = None
    calibration_intercept: float | None = None

    # Applicability and individual-prediction uncertainty
    domain_modalities: list[str] = field(default_factory=lambda: ["저분자"])
    domain_status: str = "자동 평가"
    nearest_neighbor_similarity_percent: float | None = None
    ood_detection: str = "불명확"
    prediction_interval: str = ""
    prediction_uncertainty: str = "불명확"
    input_quality_verified: bool = False

    # Scientific interpretability
    explainability_status: str = "불명확"
    biological_plausibility: str = "불명확"

    # Reproducibility and lifecycle
    source: str = ""
    known_limitations: str = ""
    code_commit: str = ""
    software_environment: str = ""
    training_data_hash: str = ""
    last_validation_date: str = ""
    drift_monitoring: str = "없음"
    change_control: str = "불명확"
    lifecycle_plan: str = "없음"


@dataclass
class NAMAssayCard:
    use_nam: bool = True
    assessed_endpoint: str = "초기 간독성"
    nam_type: str = "2D 세포시험"
    system_origin: str = "사람 유래"
    result: str = "음성"
    cell_types: list[str] = field(default_factory=lambda: ["간세포(Hepatocyte)"])
    metabolic_competence: str = "부분 확인"
    immune_competence: str = "미포함 / 불명확"
    exposure_design: str = "단회/급성 노출"
    positive_control: str = "유효"
    negative_control: str = "유효"
    carrier_only_control: str = "미포함"
    active_only_control: str = "미포함"
    protocol_completeness: str = "부분적"
    nominal_exposure: str = ""
    measured_exposure: str = "측정 안 됨"
    qivive_pbpk: str = "없음"
    reproducibility: str = "일부 확인"
    endpoints: list[str] = field(default_factory=lambda: ["Cell viability / ATP"])


@dataclass
class SupportingEvidence:
    mechanistic_evidence: bool = False
    class_or_clinical_evidence: bool = False
    quantitative_biodistribution: bool = False
    pk_tk_evidence: bool = False
    existing_in_vivo_evidence: bool = False
    human_evidence: bool = False
    evidence_traceable: bool = True
    assertions_reviewed: bool = False
    expert_reviewed: bool = False
    version_locked: bool = True
    expert_review_note: str = ""
    supporting_note: str = ""


@dataclass
class ReviewMetadata:
    """Identity, independence and scoped expert review for the strict pipeline."""

    sponsor_name: str = ""
    product_version: str = ""
    test_article_batch: str = ""
    population: str = ""
    nam_method_id: str = ""
    nam_method_version: str = ""
    nam_protocol_id: str = ""
    nam_protocol_version: str = ""
    nam_exposure_duration: str = ""
    nam_exposure_schedule: str = ""
    nam_exposure_route: str = ""
    nam_external_validation: bool = False
    nam_false_negative_characterized: bool = False
    narrow_cou: bool = False
    replacement_target: str = ""
    endpoint_criteria: list[str] = field(default_factory=list)
    independence_groups: dict[str, str] = field(default_factory=dict)
    expert_reviewer: str = ""
    expert_reviewed_at: str = ""
    expert_review_scope: str = ""
    expert_review_snapshot: str = ""


@dataclass
class AssessmentInput:
    context_of_use: ContextOfUse = field(default_factory=ContextOfUse)
    product: ProductContext = field(default_factory=ProductContext)
    ai_model: AIModelCard = field(default_factory=AIModelCard)
    nam_assay: NAMAssayCard = field(default_factory=NAMAssayCard)
    supporting_evidence: SupportingEvidence = field(default_factory=SupportingEvidence)
    review_metadata: ReviewMetadata = field(default_factory=ReviewMetadata)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "AssessmentInput":
        if not isinstance(payload, dict):
            raise ValueError("assessment_input must be an object.")
        for section in ("context_of_use", "product", "ai_model", "nam_assay", "supporting_evidence", "review_metadata"):
            if section in payload and not isinstance(payload[section], dict):
                raise ValueError(f"{section} must be an object.")
        instance = cls(
            context_of_use=ContextOfUse(**payload.get("context_of_use", {})),
            product=ProductContext(**payload.get("product", {})),
            ai_model=AIModelCard(**payload.get("ai_model", {})),
            nam_assay=NAMAssayCard(**payload.get("nam_assay", {})),
            supporting_evidence=SupportingEvidence(**payload.get("supporting_evidence", {})),
            review_metadata=ReviewMetadata(**payload.get("review_metadata", {})),
        )
        issues = input_type_issues(instance)
        if issues:
            raise ValueError("Invalid assessment field types: " + ", ".join(issues))
        return instance


def input_type_issues(inp: AssessmentInput) -> list[str]:
    """Reject JSON nulls, boolean strings and malformed collection values."""
    def matches(value: Any, expected: Any) -> bool:
        origin, arguments = get_origin(expected), get_args(expected)
        if origin in (Union, types.UnionType):
            return any(matches(value, option) for option in arguments)
        if origin is list:
            return isinstance(value, list) and all(matches(item, arguments[0]) for item in value)
        if origin is dict:
            return isinstance(value, dict) and all(matches(key, arguments[0]) and matches(item, arguments[1]) for key, item in value.items())
        if expected is float:
            return type(value) in {int, float}
        if expected in (str, int, bool, type(None)):
            return type(value) is expected
        return isinstance(value, expected)

    # A hot reload can replace sys.modules['nora.models'] while an in-flight
    # function and its instances still belong to this module generation.
    # Resolve forward annotations against the function's defining globals;
    # otherwise typing may silently substitute the new generation's classes.
    section_types = get_type_hints(AssessmentInput, globalns=globals())
    issues = []
    for section in ("context_of_use", "product", "ai_model", "nam_assay", "supporting_evidence", "review_metadata"):
        value = getattr(inp, section)
        if not isinstance(value, section_types[section]):
            issues.append(section)
            continue
        for name, annotation in get_type_hints(type(value), globalns=globals()).items():
            if not matches(getattr(value, name), annotation):
                issues.append(f"{section}.{name}")
    return issues


@dataclass(frozen=True)
class DataGap:
    code: str
    title: str
    description: str
    criticality: str
    rule_id: str
    effect: str
    recommendation: str

    def to_dict(self) -> dict[str, str]:
        return asdict(self)


@dataclass(frozen=True)
class GateResult:
    gate: str
    status: str
    rationale: str
    effect: str

    def to_dict(self) -> dict[str, str]:
        return asdict(self)


@dataclass
class AssessmentResult:
    evidence_role: int
    evidence_role_code: str
    evidence_role_name: str
    evidence_role_description: str
    animal_use_status: str
    animal_use_description: str
    model_risk: str
    residual_uncertainty: str
    evidence_stream_count: int
    evidence_confidence: str
    toxicity_direction: str
    prediction_reliability: str
    development_concern: str
    ai_credibility_profile: dict[str, float | str]
    scores: dict[str, float | str]
    gates: list[GateResult]
    data_gaps: list[DataGap]
    observations: list[str]
    interpretations: list[str]
    development_relevance: list[str]
    recommendations: list[str]
    audit: dict[str, Any]
    candidate_role: int = 0
    conclusion_state: str = ""
    rule_trace: list[dict[str, Any]] = field(default_factory=list)
    ontology_validation: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "evidence_role": self.evidence_role,
            "evidence_role_code": self.evidence_role_code,
            "evidence_role_name": self.evidence_role_name,
            "evidence_role_description": self.evidence_role_description,
            "animal_use_status": self.animal_use_status,
            "animal_use_description": self.animal_use_description,
            "model_risk": self.model_risk,
            "residual_uncertainty": self.residual_uncertainty,
            "evidence_stream_count": self.evidence_stream_count,
            "evidence_confidence": self.evidence_confidence,
            "toxicity_direction": self.toxicity_direction,
            "prediction_reliability": self.prediction_reliability,
            "development_concern": self.development_concern,
            "ai_credibility_profile": self.ai_credibility_profile,
            "scores": self.scores,
            "gates": [g.to_dict() for g in self.gates],
            "data_gaps": [g.to_dict() for g in self.data_gaps],
            "observations": self.observations,
            "interpretations": self.interpretations,
            "development_relevance": self.development_relevance,
            "recommendations": self.recommendations,
            "audit": self.audit,
            "candidate_role": self.candidate_role,
            "conclusion_state": self.conclusion_state,
            "rule_trace": self.rule_trace,
            "ontology_validation": self.ontology_validation,
        }
