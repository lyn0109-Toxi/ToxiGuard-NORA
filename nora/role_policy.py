"""Versioned internal role policy; gates are not regulatory acceptance criteria.

Diagnostic scores provide a ceiling, never points that can offset a failed gate.
The strict application path additionally requires verified, snapshot-bound evidence.
Legacy calls retain manual attestations for compatibility and are labelled as such.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from typing import Any

from .models import AssessmentInput
from .endpoint_profiles import DOMAIN_POLICY_VERSION, profile_for_endpoint


POLICY_VERSION = "ntr-hard-gates-2.0.0"
TRACE_STATUSES = {"PASS", "FAIL", "UNKNOWN", "NOT_APPLICABLE"}
ASSAY_SPECIFIC_EXPOSURE_KEYS = frozenset({"genetic", "reproductive", "carcinogenic", "local_tolerance"})


@dataclass(frozen=True)
class RoleDecision:
    candidate_role: int
    assigned_role: int
    conclusion_state: str
    trace: list[dict[str, Any]]


def endpoints_match(left: str, right: str) -> bool:
    """Match registered endpoint identities, never an arbitrary display label."""
    left_profile, right_profile = profile_for_endpoint(left), profile_for_endpoint(right)
    return bool(left_profile and right_profile and left_profile.key == right_profile.key)


def uses_assay_specific_exposure(inp: AssessmentInput) -> bool:
    profile = profile_for_endpoint(inp.context_of_use.target_endpoint)
    return bool(profile and profile.key in ASSAY_SPECIFIC_EXPOSURE_KEYS)


def ai_result_is_available(inp: AssessmentInput) -> bool:
    """Recognize a provided output without certifying its predictive quality."""
    results = {"음성 / 낮은 위험 예측", "양성 / 위험 신호", "경계 / 불명확", "경계 / 불확실", "불확실", "경계"}
    profile = profile_for_endpoint(inp.context_of_use.target_endpoint)
    if profile and profile.is_exposure_only:
        results.add("정량 노출예측")
    return inp.ai_model.use_ai and inp.ai_model.result in results


def nam_run_is_valid(inp: AssessmentInput) -> bool:
    nam = inp.nam_assay
    profile = profile_for_endpoint(inp.context_of_use.target_endpoint)
    results = {"음성", "양성", "경계 / 불명확", "경계 / 불확실", "불확실", "경계"}
    if profile and profile.is_exposure_only:
        results.add("정량 노출자료")
    return (
        nam.use_nam
        and endpoints_match(getattr(nam, "assessed_endpoint", "초기 간독성"), inp.context_of_use.target_endpoint)
        and nam.positive_control == "유효"
        and nam.negative_control == "유효"
        and nam.protocol_completeness == "완결"
        and nam.result in results
    )


def numeric_input_issues(inp: AssessmentInput, assurance: dict[str, Any]) -> list[str]:
    """Check imported numeric types before diagnostic arithmetic can run."""
    issues = []
    if inp.ai_model.use_ai:
        for name, value in vars(inp.ai_model).items():
            if not (name.endswith("_percent") or name in {
                "auroc", "auprc", "brier_score", "calibration_slope",
                "calibration_intercept", "decision_threshold", "training_sample_size",
            }) or value is None:
                continue
            valid = type(value) in {int, float} and (type(value) is int or isfinite(value))
            if valid and name == "training_sample_size":
                valid = type(value) is int and value >= 0
            elif valid and name.endswith("_percent"):
                valid = 0 <= value <= 100
            elif valid and name in {"auroc", "auprc", "brier_score", "decision_threshold"}:
                valid = 0 <= value <= 1
            if not valid:
                issues.append("ai_model." + name)
    for name in ("model_influence", "decision_consequence"):
        value = getattr(inp.context_of_use, name)
        if type(value) is not int or not 1 <= value <= 5:
            issues.append("context_of_use." + name)
    for name in ("accepted_assertion_count", "independent_group_count"):
        if name in assurance and (type(assurance[name]) is not int or assurance[name] < 0):
            issues.append("assurance." + name)
    return issues


def _present(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def apply_role_policy(
    inp: AssessmentInput,
    *,
    diagnostics: dict[str, float],
    domain_status: str,
    conflict: bool,
    stream_count: int,
    critical_gap_count: int,
    ai_profile: dict[str, float | str],
    toxicity_direction: str,
    assurance: dict[str, Any] | None = None,
) -> RoleDecision:
    """Apply non-compensating gates and preserve an explanation for each cap.

    Missing strict assurance is UNKNOWN, not a positive attestation. Expert
    approval can lower the technical ceiling but cannot raise it. Agency records
    are intentionally absent from the decision inputs.
    """
    ai, nam, support, cou = inp.ai_model, inp.nam_assay, inp.supporting_evidence, inp.context_of_use
    metadata = getattr(inp, "review_metadata", None)
    strict = assurance is not None
    attestation = assurance if isinstance(assurance, dict) else {}
    trace: list[dict[str, Any]] = []
    candidate = 5

    def gate(rule_id: str, name: str, condition: bool | None, cap: int, reason: str, *, applicable: bool = True) -> None:
        nonlocal candidate
        status = "NOT_APPLICABLE" if not applicable else "UNKNOWN" if condition is None else "PASS" if condition else "FAIL"
        maximum = 5 if status in {"PASS", "NOT_APPLICABLE"} else cap
        candidate = min(candidate, maximum)
        trace.append({"rule_id": rule_id, "gate": name, "status": status, "maximum_role": maximum, "reason": reason})

    def meta(name: str, default: Any = "") -> Any:
        return getattr(metadata, name, default)

    valid_nam = nam_run_is_valid(inp)
    profile = profile_for_endpoint(cou.target_endpoint)
    enabled = ai.use_ai or nam.use_nam
    available_ai = ai_result_is_available(inp)
    usable = available_ai or valid_nam
    context_known = bool(cou.question_of_interest.strip() and inp.product.product_name.strip() and enabled)
    gate("ET-R001", "defined_context", context_known and profile is not None, 0,
         "제품·질문·등록된 endpoint와 평가방법이 필요합니다. 역할은 선택한 endpoint와 COU에 한정됩니다.")
    gate("ET-R006", "usable_primary_method", usable, 0,
         "현재 후보의 해석 가능한 AI 출력 또는 유효한 NAM 실행이 필요합니다. 모델 카드만 있고 출력이 없는 상태는 사용할 수 있는 주 평가방법이 아닙니다.")
    gate("ET-R006", "ai_output_availability", available_ai if ai.use_ai else True, 3 if valid_nam else 0,
         "빈 값·미평가·미등록 AI 출력은 현재 후보의 예측 근거가 아닙니다. 등록된 경계·불확실 출력은 음성으로 바꾸지 않고 기존 조건부 상한으로 평가합니다.", applicable=ai.use_ai)
    gate("ET-R006", "nam_run_validity", valid_nam if nam.use_nam else True, 3 if ai.use_ai else 0,
         "NAM은 완결된 프로토콜, 유효한 양성·음성 대조군과 해석 가능한 실행이 필요합니다.", applicable=nam.use_nam)
    gate("ET-R001", "ai_identity", bool(ai.model_name.strip() and ai.model_version.strip()), 1,
         "사용하는 AI 모델의 정확한 이름과 버전을 고정해야 합니다.", applicable=ai.use_ai)
    gate("ET-R002", "endpoint_match", endpoints_match(ai.endpoint, cou.target_endpoint), 0,
         "AI endpoint와 현재 독성질문이 일치해야 합니다.", applicable=ai.use_ai)
    gate("ET-R002", "nam_endpoint_match", endpoints_match(getattr(nam, "assessed_endpoint", "초기 간독성"), cou.target_endpoint), 0,
         "NAM이 실제로 평가한 endpoint와 현재 COU가 일치해야 합니다. 장기 이름을 바꾸어 다른 시험의 근거를 이전할 수 없습니다.", applicable=nam.use_nam)
    gate("ET-R005", "exposure_ai_quantitative_validation", None, 2,
         "현재 AI 카드는 독성 분류모델용이며 PK/TK 정량 예측오차 검증 스키마가 없습니다. 분류 정확도·FNR·calibration으로 정량 노출모델을 검증하지 않습니다. 고역할 노출 평가는 검증된 ADME/NAM과 독립 정량 근거 경로를 사용하십시오.",
         applicable=bool(profile and profile.is_exposure_only and ai.use_ai))
    if profile and profile.key != "liver":
        gate("ET-R002", "endpoint_model_relevance", bool(set(nam.cell_types).intersection(profile.cells)), 1,
             f"{profile.ko}의 모델·세포 구성을 현재 시험에서 확인해야 합니다.", applicable=nam.use_nam)
    if profile:
        gate("ET-R002", "endpoint_readout_relevance", bool(set(nam.endpoints).intersection(profile.readouts)), 1,
             f"{profile.ko}에 대응하는 측정 endpoint가 필요합니다. 다른 장기의 readout은 대신할 수 없습니다.", applicable=nam.use_nam)
        generic_readouts = {"Cell viability / ATP", "미토콘드리아 기능", "산화스트레스", "세포독성·증식"}
        functional_readouts = set(profile.readouts).difference(generic_readouts)
        gate("ET-R002", "endpoint_functional_readout", bool(set(nam.endpoints).intersection(functional_readouts)), 2,
             f"{profile.ko}의 R3 이상에는 해당 기능·손상에 특이적인 readout이 필요합니다. 생존율·일반 스트레스만으로 장기 기능 또는 유전손상 범위를 확인하지 않습니다.", applicable=nam.use_nam)
    if profile and profile.key != "liver":
        gate("ET-R010", "endpoint_metabolic_competence", nam.metabolic_competence == "충분히 확인", 2,
             "이 endpoint는 시험계의 적절한 대사·활성화 조건 확인이 필요합니다.", applicable=nam.use_nam and profile.needs_metabolism)
        gate("ET-R010", "endpoint_immune_competence", nam.immune_competence == "충분", 2,
             "이 endpoint는 적절한 면역세포 기능 및 반응 조건 확인이 필요합니다.", applicable=nam.use_nam and profile.needs_immune)
        claimed = meta("endpoint_criteria", [])
        claimed = claimed if isinstance(claimed, list) else []
        verified = attestation.get("verified_endpoint_criteria", []) if strict else claimed
        verified = verified if isinstance(verified, list) else []
        for criterion in profile.criteria:
            supported = criterion.key in claimed and criterion.key in verified
            gate("ET-R015", "endpoint_criterion_" + criterion.key, True if supported else None,
                 criterion.required_role - 1,
                 f"{profile.ko}: {criterion.label_ko}. R{criterion.required_role} 이상에는 현재 endpoint의 원문과 검토기록으로 확인해야 합니다. 정책 {DOMAIN_POLICY_VERSION}.")

    method, applicability, human, exposure, concordance = (diagnostics[k] for k in (
        "method", "applicability", "human", "exposure", "concordance"))
    gate("ET-R001", "R2_screening_ceiling", method >= 2.0 and applicability >= 2.0, 1,
         "R2는 방법 신뢰성과 후보 적용성이 각각 선별 프로파일 기준을 충족해야 합니다.")
    gate("ET-R010", "R3_supporting_ceiling", method >= 2.5 and applicability >= 2.5 and human >= 2.0 and exposure >= 2.0 and concordance >= 2.0, 2,
         "R3는 방법·적용성·사람 관련성·노출·일치성의 각 기준을 모두 충족해야 합니다.")
    ai_r4 = not ai.use_ai or (
        float(ai_profile["개별 예측 신뢰성"]) >= 3.0 and float(ai_profile["Lifecycle·Governance"]) >= 2.5)
    gate("ET-R015", "R4_reduction_ceiling", method >= 3.0 and applicability >= 3.0 and human >= 3.0 and exposure >= 3.0 and concordance >= 3.0 and critical_gap_count == 0 and ai_r4, 3,
         "R4는 모든 고영향 진단 기준과 유효 실행을 충족해야 하며 다른 높은 점수로 실패를 상쇄하지 않습니다.")
    ai_r5 = not ai.use_ai or (
        ai.external_validation == "확인됨" and ai.false_negative_rate_percent is not None
        and float(ai_profile["개별 예측 신뢰성"]) >= 3.5
        and float(ai_profile["Lifecycle·Governance"]) >= 3.0)
    replacement_objective = cou.objective == "특정 독성시험 대체 후보 평가" or bool(profile and profile.is_exposure_only and cou.objective == "특정 노출시험 대체 후보 평가")
    gate("ET-R015", "R5_replacement_ceiling", replacement_objective and method >= 3.5 and applicability >= 3.5 and human >= 3.5 and exposure >= 3.5 and concordance >= 3.5 and ai_r5, 4,
         "R5는 명시적인 대체 목적과 더 높은 각 진단 기준이 필요합니다. AI 검증은 AI를 사용할 때에만 적용합니다.")

    if ai.use_ai:
        negative = ai.result == "음성 / 낮은 위험 예측"
        gate("ET-R003", "ai_applicability", domain_status == "In-domain" if domain_status in {"In-domain", "Out-of-domain"} else None,
             1 if negative and domain_status == "Out-of-domain" else 2,
             "Out-of-domain 음성은 최대 R1이며 불명확·경계 적용범위는 통과로 취급하지 않습니다.")
        gate("ET-R005", "ai_negative_characterization", ai.false_negative_rate_percent is not None, 2,
             "고영향 음성예측에는 endpoint와 threshold에 맞는 false-negative 특성이 필요합니다.",
             applicable=negative and cou.decision_consequence >= 3)
        invalid_performance = any(
            value is not None and (type(value) not in {int, float} or (type(value) is float and not isfinite(value)) or not 0 <= value <= 100)
            for value in (ai.sensitivity_percent, ai.specificity_percent, ai.false_negative_rate_percent,
                          ai.false_positive_rate_percent, ai.ppv_percent, ai.npv_percent, ai.probability_percent)
        )
        gate("ET-R005", "ai_numeric_integrity", not invalid_performance, 0,
             "모델 퍼센트는 유한한 0–100 값이어야 하며 입력된 확률은 임상 독성 발생확률을 뜻하지 않습니다.")
        leakage = ai.test_set_independence == "비독립 / 중복 확인" or ai.leakage_assessment == "누수 확인"
        gate("ET-R003", "ai_no_confirmed_leakage", not leakage, 1,
             "학습·시험 비독립 또는 누수 확인 시 보고 성능에 의한 승격을 제한합니다.")
        gate("ET-R003", "ai_leakage_review", ai.leakage_assessment == "평가 완료 — 문제 없음" if ai.leakage_assessment in {"평가 완료 — 문제 없음", "누수 확인"} else None, 2,
             "영향이 큰 모델의 누수 미평가는 독립 검증을 대신하지 않습니다.", applicable=cou.model_influence >= 3)
        gate("ET-R005", "ai_ground_truth_performance", float(ai_profile["Endpoint·Ground Truth 적절성"]) >= 2.0 and float(ai_profile["예측성능 적절성"]) >= 2.0, 2,
             "모델 성능과 endpoint·ground-truth 적절성을 각각 확인해야 합니다.")
        reliability = float(ai_profile["개별 예측 신뢰성"])
        gate("ET-R003", "ai_individual_prediction", reliability >= 2.0, 1 if reliability < 1.0 else 2,
             "모델 평균 성능과 현재 개별 예측 신뢰성은 별개입니다.")
        calibration = ai_profile["Calibration 적절성"]
        gate("ET-R005", "ai_probability_interpretation", isinstance(calibration, (int, float)) and calibration >= 2.0, 3,
             "모델 점수·보정 확률은 FDA 수용 확률이나 개별 환자의 실제 독성 확률이 아닙니다.", applicable=ai.probability_percent is not None)
        gate("ET-R014", "ai_lifecycle", float(ai_profile["Lifecycle·Governance"]) >= 2.0, 3,
             "고영향 재사용에는 모델 버전·변경관리·운영 거버넌스가 필요합니다.")

    if valid_nam:
        assay_specific = uses_assay_specific_exposure(inp)
        gate("ET-R008", "negative_actual_exposure", nam.measured_exposure == "측정됨" if nam.measured_exposure in {"측정됨", "측정 안 됨", "부분 측정"} else None, 2,
             "전신 장기독성 NAM의 음성에는 free·세포내 실제 노출 확인이 필요합니다. 특수독성의 시험농도·관찰창·접촉 조건은 해당 assay 프로파일에서 확인합니다.", applicable=nam.result == "음성" and not assay_specific)
        repeated = inp.product.exposure_pattern in {"반복 노출", "지속 노출"}
        gate("ET-R009", "repeat_exposure_alignment", nam.exposure_design in {"반복노출", "지속노출"}, 2,
             "전신 장기독성의 반복·지속 개발노출에는 반복 노출의 확인이 필요합니다. 특수독성은 시험 목적·발생단계·장기위험·접촉 조건을 별도로 확인합니다.", applicable=repeated and not assay_specific)
        gate("ET-R007", "quantitative_exposure_translation", bool(inp.product.human_cmax or inp.product.human_auc) and nam.qivive_pbpk == "수행됨" and inp.product.distribution_status == "정량적 자료", 3,
             "전신 장기독성의 고영향 사용에는 사람노출 기준·QIVIVE/PBPK·정량 분포 연결이 필요합니다. 특수독성은 assay별 노출 맥락을 확인합니다.", applicable=not assay_specific)
        if assay_specific and profile:
            condition_identity = bool(nam.nominal_exposure.strip() and inp.product.route.strip()
                                      and inp.product.treatment_duration.strip()
                                      and all(_present(meta(key)) for key in ("nam_exposure_duration", "nam_exposure_schedule", "nam_exposure_route")))
            exposure_criterion = next((item.key for item in profile.criteria if item.required_role == 4), "")
            claimed = meta("endpoint_criteria", [])
            claimed = claimed if isinstance(claimed, list) else []
            verified = attestation.get("verified_endpoint_criteria", []) if strict else claimed
            verified = verified if isinstance(verified, list) else []
            condition_supported = exposure_criterion in claimed and exposure_criterion in verified
            gate("ET-R007", "assay_exposure_context", condition_identity and condition_supported, 3,
                 f"{profile.ko}는 명시된 시험농도·실험 기간·일정·경로, 임상 경로·기간 맥락과 원문에서 확인한 assay별 R4 기준이 필요합니다. PBPK 또는 반복 NAM을 모든 특수독성 시험에 일률적으로 강제하지 않습니다.")
        carrier = inp.product.modality in {"나노의약품", "siRNA + 나노의약품"}
        gate("ET-R010", "carrier_attribution", nam.carrier_only_control == "포함" and nam.active_only_control == "포함", 3,
             "전달체 제형은 carrier-only와 active-only 대조군으로 기여를 분리해야 합니다.", applicable=carrier)
    gate("ET-R011", "unresolved_conflict", not conflict, 2,
         "유효한 AI와 NAM이 상충하면 원인 규명 전 축소·대체를 지원하지 않습니다.")
    ai_results = {"음성 / 낮은 위험 예측", "양성 / 위험 신호"}
    nam_results = {"음성", "양성"}
    if profile and profile.is_exposure_only:
        ai_results.add("정량 노출예측")
        nam_results.add("정량 노출자료")
    determinate = (not ai.use_ai or ai.result in ai_results) and (not valid_nam or nam.result in nam_results)
    gate("ET-R011", "determinate_result", True if determinate else None, 3,
         "경계·불확실 결과는 음성 근거가 아니며 확정적인 축소·대체 근거로 승격하지 않습니다.")
    gate("ET-R010", "positive_signal_action", toxicity_direction not in {"일관된 양성 신호", "양성 신호"}, 3,
         "양성신호의 높은 신뢰성은 안전성 또는 시험 축소 근거가 아닙니다.")
    gate("ET-R014", "version_lock", support.version_locked, 3,
         "고영향 사용에는 방법·규칙 버전과 snapshot이 고정되어야 합니다.")

    if strict:
        gate("ET-R001", "ontology_schema", attestation.get("schema_conforms") if type(attestation.get("schema_conforms")) is bool else None, 0,
             "최종 평가 snapshot이 SHACL 구조 검증을 통과해야 합니다.")
        count = attestation.get("accepted_assertion_count")
        accepted = type(count) is int and count > 0
        gate("ET-R014", "accepted_assertions", accepted if type(count) is int else None, 0,
             "채택 가능한 승인·수정 후 승인 주장이 없으면 R0입니다. 수동 점수는 진단으로만 표시합니다.")
        gate("ET-R014", "verified_provenance", attestation.get("provenance_verified") if type(attestation.get("provenance_verified")) is bool else None, 0,
             "출처·문서 버전·선택한 검토기록이 실제 근거 snapshot에서 확인되어야 합니다.")
        gate("ET-R014", "snapshot_identity", _present(attestation.get("snapshot_hash")), 0,
             "판정 근거 snapshot의 식별 hash가 필요합니다.")
        gate("ET-R001", "product_test_article_identity", all(_present(meta(key)) for key in ("product_version", "test_article_batch", "population")), 3,
             "R4/R5에는 제품 버전·시험물질 배치·대상 집단이 명시되어야 합니다.")
        gate("ET-R001", "nam_method_protocol_identity", all(_present(meta(key)) for key in ("nam_method_id", "nam_method_version", "nam_protocol_id", "nam_protocol_version")), 3,
             "사용한 NAM 방법과 프로토콜의 식별자·버전이 필요합니다.", applicable=nam.use_nam)
        gate("ET-R009", "nam_exposure_design_identity", all(_present(meta(key)) for key in ("nam_exposure_duration", "nam_exposure_schedule", "nam_exposure_route")), 3,
             "단회·반복 분류 외에 실제 시험의 기간·투여 일정·노출 경로를 명시해야 합니다.", applicable=nam.use_nam)
        verified_groups = attestation.get("independent_group_count")
        groups = meta("independence_groups", {})
        groups = groups if isinstance(groups, dict) else {}
        named_groups = {value.strip() for value in groups.values() if _present(value)}
        group_count = min(verified_groups, len(named_groups)) if type(verified_groups) is int and verified_groups >= 0 else 0
        gate("ET-R012", "independent_evidence_groups", group_count >= 2 if type(verified_groups) is int else None, 3,
             f"검증된 독립 집단과 문서의 명시적 원자료집단 매핑 중 작은 값은 {group_count}개입니다. 문서·체크박스 수를 세지 않습니다.")
        missing_fields = attestation.get("missing_source_fields", [])
        missing_text = ", ".join(str(value) for value in missing_fields) if isinstance(missing_fields, list) else "확인되지 않음"
        gate("ET-R014", "high_impact_source_coverage", attestation.get("high_impact_coverage_complete") if type(attestation.get("high_impact_coverage_complete")) is bool else None, 3,
             "R4/R5 주요 조건은 실제 채택 원문으로 확인해야 합니다. 미확인 필드: " + (missing_text or "없음"))
        gate("ET-R010", "clinical_product_representativeness", inp.product.test_article_representativeness == "임상제품 대표성 확인", 3,
             "시험물질이 현재 제품 버전과 제형을 대표하는지 확인해야 합니다.")
        gate("ET-R015", "narrow_replacement_scope", meta("narrow_cou", False) is True and _present(meta("replacement_target")), 4,
             "R5에는 좁은 COU와 대체할 특정 시험·endpoint가 필요합니다.")
        gate("ET-R015", "nam_external_validation", meta("nam_external_validation", False) is True, 4,
             "NAM을 사용하는 R5에는 현재 방법·COU의 외부검증이 필요합니다.", applicable=nam.use_nam)
        gate("ET-R015", "nam_false_negative_characterization", meta("nam_false_negative_characterized", False) is True, 4,
             "독성 NAM 대체 후보는 해당 COU에서의 false-negative 특성을 확인해야 합니다. 노출 자료는 별도의 정량 오차·범위 검증 기준을 사용합니다.", applicable=nam.use_nam and not (profile and profile.is_exposure_only))
    else:
        gate("ET-R014", "legacy_attestation_mode", True, 5,
             "호환 경로: 수동 확인값만 사용하며 원문·승인·독립성을 검증한 실행이 아닙니다.")
        gate("ET-R014", "manual_provenance", support.evidence_traceable, 2,
             "호환 경로의 수동 추적성 확인이며 실제 원문 검증을 대체하지 않습니다.")
        gate("ET-R012", "manual_evidence_streams", stream_count >= 2, 3,
             "호환 경로의 흐름 수는 독립성을 입증한 집단 수가 아닙니다.")
        gate("ET-R014", "manual_assertion_review", support.assertions_reviewed, 3,
             "미검토 assertion은 고영향 역할에 사용할 수 없습니다.")

    technical = candidate
    if strict:
        snapshot = attestation.get("snapshot_hash")
        expert_valid = (
            attestation.get("expert_review_valid") is True
            and _present(snapshot)
            and meta("expert_review_snapshot") == snapshot
            and all(_present(meta(key)) for key in ("expert_reviewer", "expert_reviewed_at", "expert_review_scope"))
        )
        gate("ET-R014", "snapshot_bound_expert_review", expert_valid, 3,
             "R4/R5에는 동일 근거 snapshot과 COU 범위의 전문가·검토일시·범위 기록이 필요합니다. 승인은 자료 상한을 올리지 않습니다.")
    else:
        gate("ET-R014", "manual_expert_review", support.expert_reviewed, 3,
             "호환 경로의 수동 전문가 확인이며 검토 snapshot의 일치는 검증하지 않습니다.")

    if candidate == 0:
        conclusion = "NotReviewed"
    elif conflict:
        conclusion = "Conflicting"
    elif candidate < 3:
        conclusion = "InsufficientEvidence"
    elif candidate < 4:
        conclusion = "SupportedWithConditions"
    else:
        conclusion = "Supported"
    return RoleDecision(technical, candidate, conclusion, trace)
