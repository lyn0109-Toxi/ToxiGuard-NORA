from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
from hashlib import sha256
from typing import Iterable

from . import __ontology_version__, __rule_set_version__
from .ai_credibility import assess_ai_credibility
from .endpoint_profiles import DOMAIN_POLICY_VERSION, profile_for_endpoint
from .models import AssessmentInput, AssessmentResult, DataGap, GateResult
from .role_policy import POLICY_VERSION, apply_role_policy, endpoints_match, nam_run_is_valid, numeric_input_issues, uses_assay_specific_exposure


ROLE_DEFINITIONS = {
    0: ("R0", "평가 불가", "필수 정보 또는 유효한 근거가 부족하여 현재 사용 가능한 근거 역할을 정할 수 없습니다."),
    1: ("R1", "가설 생성", "잠재 독성위험 또는 기전을 제안하는 수준입니다. 안전성 결론이나 동물시험 축소 근거로 사용할 수 없습니다."),
    2: ("R2", "초기 선별", "후보 우선순위와 추가시험 선택에는 사용할 수 있으나, 동물시험 축소·대체를 지지하지 않습니다."),
    3: ("R3", "보조 근거", "다른 신뢰 가능한 근거와 함께 초기 독성판단을 보조할 수 있습니다."),
    4: ("R4", "동물시험 축소 지원", "정의된 조건 아래 특정 동물 수·용량군·endpoint 범위 축소를 지원할 수 있습니다."),
    5: ("R5", "특정 시험 대체 후보", "좁게 정의된 사용 맥락에서 특정 endpoint 대체를 전문가·규제기관과 논의할 후보입니다."),
}


def _add_gap(
    gaps: list[DataGap],
    code: str,
    title: str,
    description: str,
    criticality: str,
    rule_id: str,
    effect: str,
    recommendation: str,
) -> None:
    if any(g.code == code for g in gaps):
        return
    gaps.append(
        DataGap(
            code=code,
            title=title,
            description=description,
            criticality=criticality,
            rule_id=rule_id,
            effect=effect,
            recommendation=recommendation,
        )
    )


def _bounded(value: float, low: float = 0.0, high: float = 4.0) -> float:
    return round(max(low, min(high, value)), 1)


def _average(values: Iterable[float]) -> float:
    data = list(values)
    return sum(data) / len(data) if data else 0.0


def _endpoint_audit(inp: AssessmentInput) -> dict[str, str | None]:
    profile = profile_for_endpoint(inp.context_of_use.target_endpoint)
    return {
        "endpoint_profile": profile.key if profile else None,
        "target_endpoint": profile.endpoint if profile else inp.context_of_use.target_endpoint,
        "endpoint_policy_version": DOMAIN_POLICY_VERSION,
    }


def _modality_covered(inp: AssessmentInput) -> bool:
    modality = inp.product.modality
    domain = set(inp.ai_model.domain_modalities)
    if modality == "저분자 NME":
        return "저분자" in domain
    if modality in {"올리고뉴클레오타이드", "siRNA 치료제"}:
        return "올리고뉴클레오타이드" in domain
    if modality == "나노의약품":
        return "나노의약품" in domain
    if modality == "siRNA + 나노의약품":
        return {"올리고뉴클레오타이드", "나노의약품"}.issubset(domain)
    if modality == "바이오의약품":
        return "바이오의약품" in domain
    return False


def _domain_status(inp: AssessmentInput) -> str:
    if not inp.ai_model.use_ai:
        return "해당 없음"
    if inp.ai_model.domain_status != "자동 평가":
        return inp.ai_model.domain_status
    return "In-domain" if _modality_covered(inp) else "Out-of-domain"


def _model_risk(inp: AssessmentInput) -> str:
    score = inp.context_of_use.model_influence * inp.context_of_use.decision_consequence
    if score >= 20:
        return "매우 높음"
    if score >= 12:
        return "높음"
    if score >= 6:
        return "중간"
    return "낮음"


def _method_credibility(inp: AssessmentInput, gaps: list[DataGap]) -> float:
    scores: list[float] = []
    ai = inp.ai_model
    nam = inp.nam_assay

    if ai.use_ai:
        score = 0.0
        if ai.model_name and ai.model_version:
            score += 0.8
        else:
            _add_gap(
                gaps,
                "ET-G002",
                "AI 모델 식별정보 부족",
                "모델명과 정확한 버전이 모두 필요합니다.",
                "결정 제한",
                "ET-R001",
                "AI 결과의 재현성과 변경이력을 확인할 수 없음",
                "모델명, 버전, 개발자 및 모델카드를 확보하십시오.",
            )
        if ai.endpoint:
            score += 0.35
        if ai.external_validation == "확인됨":
            score += 0.85
        elif ai.external_validation == "부분적으로 확인":
            score += 0.45
        elif ai.external_validation in {"없음", "불명확"}:
            _add_gap(
                gaps,
                "ET-G004",
                "AI 외부검증 부족",
                "독립적인 외부검증 자료 또는 검증집단의 대표성이 충분히 확인되지 않았습니다.",
                "주요 보완",
                "ET-R004",
                "방법 신뢰성 제한",
                "독립 외부검증 자료, 검증집단 특성 및 confidence interval을 확인하십시오.",
            )
        if ai.sensitivity_percent is not None:
            score += 0.45
        if ai.specificity_percent is not None:
            score += 0.4
        if ai.false_negative_rate_percent is not None:
            score += 0.65
        elif ai.result == "음성 / 낮은 위험 예측":
            _add_gap(
                gaps,
                "ET-G005",
                "False-negative 성능 미상",
                "음성예측을 고영향 의사결정에 사용하려면 false-negative 특성이 필요합니다.",
                "결정 제한",
                "ET-R005",
                "음성예측의 근거 역할을 R2 이하로 제한할 수 있음",
                "현재 endpoint와 threshold에서 sensitivity, false-negative rate 및 신뢰구간을 확보하십시오.",
            )
        if ai.calibration_status == "검증됨":
            score += 0.5
        elif ai.calibration_status == "부분 검증":
            score += 0.25
        if ai.source:
            score += 0.35
        scores.append(_bounded(score))

    if nam.use_nam:
        score = 0.0
        if nam.nam_type:
            score += 0.35
        if nam.protocol_completeness == "완결":
            score += 0.85
        elif nam.protocol_completeness == "부분적":
            score += 0.4
        else:
            _add_gap(
                gaps,
                "ET-G010",
                "NAM 프로토콜 불충분",
                "시험법, acceptance criteria 및 실행조건이 충분히 기술되지 않았습니다.",
                "결정 제한",
                "ET-R006",
                "이번 NAM 실행의 유효성 제한",
                "시험 프로토콜, acceptance criteria, 통계 판정법 및 deviation 기록을 완결하십시오.",
            )
        if nam.positive_control == "유효":
            score += 0.7
        else:
            _add_gap(
                gaps,
                "ET-G011",
                "양성대조군 유효성 부족",
                "양성대조군 실패 또는 누락 시 이번 NAM 실행을 유효하다고 볼 수 없습니다.",
                "결정 제한",
                "ET-R006",
                "NAM 결과를 Uninterpretable로 분류",
                "유효한 양성대조군으로 시험 성능을 다시 확인하십시오.",
            )
        if nam.negative_control == "유효":
            score += 0.55
        else:
            _add_gap(
                gaps,
                "ET-G012",
                "음성대조군 유효성 부족",
                "음성대조군 실패 또는 누락으로 배경 반응을 해석하기 어렵습니다.",
                "결정 제한",
                "ET-R006",
                "NAM 결과를 Uninterpretable로 분류",
                "음성대조군과 배경반응 기준을 보완하십시오.",
            )
        if nam.reproducibility == "Donor/lot/반복 재현성 확인":
            score += 0.95
        elif nam.reproducibility == "일부 확인":
            score += 0.45
        else:
            _add_gap(
                gaps,
                "ET-G013",
                "NAM 재현성 자료 부족",
                "Donor, lot 또는 반복실험 간 재현성이 확인되지 않았습니다.",
                "주요 보완",
                "ET-R006",
                "방법 신뢰성 제한",
                "Donor, lot, 실험일 및 가능하면 외부 실험실 간 재현성을 평가하십시오.",
            )
        if nam.endpoints:
            score += min(0.55, len(nam.endpoints) * 0.12)
        if nam.result == "시험 무효":
            score = 0.0
        scores.append(_bounded(score))

    return _bounded(_average(scores))


def _candidate_applicability(inp: AssessmentInput, gaps: list[DataGap]) -> float:
    scores: list[float] = []
    if inp.ai_model.use_ai:
        status = _domain_status(inp)
        score = {
            "In-domain": 4.0,
            "Borderline": 2.4,
            "Out-of-domain": 0.5,
            "Unknown": 1.0,
            "해당 없음": 0.0,
        }.get(status, 1.0)
        if not endpoints_match(inp.ai_model.endpoint, inp.context_of_use.target_endpoint):
            score = 0.0
            _add_gap(
                gaps,
                "ET-G003",
                "AI Endpoint 불일치",
                "AI가 예측한 endpoint와 현재 독성질문이 일치하지 않습니다.",
                "결정 제한",
                "ET-R002",
                "Fit-for-purpose 부적절; Evidence Role R0",
                "현재 독성질문과 동일한 endpoint를 검증한 방법으로 재평가하십시오.",
            )
        if status == "Out-of-domain":
            _add_gap(
                gaps,
                "ET-G006",
                "AI 적용범위 밖",
                "현재 후보의 modality 또는 특성이 모델 학습·검증범위에 포함되지 않습니다.",
                "결정 제한",
                "ET-R003",
                "음성예측을 Reliable Negative로 인정하지 않으며 최대 R1",
                "현재 modality를 포함하는 모델 또는 독립적인 orthogonal NAM을 사용하십시오.",
            )
        elif status in {"Unknown", "Borderline"}:
            _add_gap(
                gaps,
                "ET-G007",
                "AI 적용범위 불명확",
                "후보가 모델 applicability domain 안에 있는지 충분히 판단할 수 없습니다.",
                "주요 보완",
                "ET-R003",
                "AI 결과 사용범위 제한",
                "구조적 유사성, modality coverage, exposure range 및 nearest-neighbor 근거를 확보하십시오.",
            )
        scores.append(score)

    if inp.nam_assay.use_nam:
        score = 2.5
        if not endpoints_match(getattr(inp.nam_assay, "assessed_endpoint", "초기 간독성"), inp.context_of_use.target_endpoint):
            score = 0.0
        if inp.nam_assay.system_origin == "사람 유래":
            score += 0.5
        if inp.product.test_article_representativeness == "임상제품 대표성 확인":
            score += 0.5
        if "나노의약품" in inp.product.modality and inp.nam_assay.measured_exposure == "측정 안 됨":
            score -= 0.7
        scores.append(_bounded(score))

    return _bounded(_average(scores))


def _human_relevance(inp: AssessmentInput, gaps: list[DataGap]) -> float:
    nam = inp.nam_assay
    supporting = inp.supporting_evidence
    profile = profile_for_endpoint(inp.context_of_use.target_endpoint)
    if profile is None:
        return 0.0
    if profile and profile.key != "liver":
        if not nam.use_nam:
            score = (1.2 if supporting.human_evidence else 0.0) + (0.6 if supporting.mechanistic_evidence else 0.0)
            _add_gap(gaps, "EP-G-HUMAN", "선택 endpoint의 사람 관련 시험근거 부족",
                     f"{profile.ko}의 모델과 관찰값을 확인할 수 있는 사람 관련 근거가 필요합니다.",
                     "주요 보완", "ET-R010", "사람 관련성 및 근거 역할 제한",
                     "현재 endpoint에 적합한 시험계와 사람·기전 근거를 확보하십시오.")
            return _bounded(score)
        model_matches = bool(set(nam.cell_types).intersection(profile.cells))
        readout_matches = bool(set(nam.endpoints).intersection(profile.readouts))
        score = {"사람 유래": 1.0, "사람·동물 혼합": 0.5}.get(nam.system_origin, 0.0)
        score += 1.0 if model_matches else 0.0
        score += 1.0 if readout_matches else 0.0
        score += 0.5 if supporting.human_evidence else 0.0
        score += 0.5 if supporting.mechanistic_evidence else 0.0
        if not model_matches:
            _add_gap(gaps, "EP-G-MODEL", "선택 endpoint의 모델 구성 미확인",
                     f"{profile.ko}에 대응하는 세포·모델이 선택되지 않았습니다. 간세포를 다른 장기의 근거로 자동 전용하지 않습니다.",
                     "결정 제한", "ET-R002", "현재 endpoint의 Evidence Role 최대 R1",
                     "현재 endpoint의 모델 구성·기능을 보고서에서 확인하십시오.")
        if not readout_matches:
            _add_gap(gaps, "EP-G-READOUT", "선택 endpoint의 측정값 미확인",
                     f"입력된 측정 항목이 {profile.ko}의 등록된 readout과 일치하지 않습니다.",
                     "결정 제한", "ET-R002", "현재 endpoint의 Evidence Role 최대 R1",
                     "현재 독성질문에 대응하는 측정 항목과 해석 범위를 명시하십시오.")
        if profile.needs_metabolism and nam.metabolic_competence != "충분히 확인":
            score = min(score, 2.4)
            _add_gap(gaps, "EP-G-METABOLISM", "endpoint별 대사·활성화 조건 미확인",
                     "이 시험계에 적절한 대사능 또는 대사활성화 조건이 충분히 확인되지 않았습니다.",
                     "주요 보완", "ET-R010", "현재 endpoint의 Evidence Role 최대 R2",
                     "선택 endpoint와 물질에 필요한 대사·활성화 조건을 확인하십시오.")
        if profile.needs_immune and nam.immune_competence != "충분":
            score = min(score, 2.4)
            _add_gap(gaps, "EP-G-IMMUNE", "endpoint별 면역 기능 미확인",
                     "면역세포의 기능과 적절한 반응 조건이 확인되지 않았습니다.",
                     "주요 보완", "ET-R010", "현재 endpoint의 Evidence Role 최대 R2",
                     "면역세포 구성·기능·반응성을 원자료와 함께 확인하십시오.")
        return _bounded(score)
    if not nam.use_nam:
        score = 0.0
        if supporting.human_evidence:
            score += 1.2
        if supporting.mechanistic_evidence:
            score += 0.6
        if score < 2.0:
            _add_gap(
                gaps,
                "ET-G014",
                "사람 관련 NAM 근거 부족",
                "AI 예측만으로 사람 생물학적 관련성을 충분히 확립할 수 없습니다.",
                "주요 보완",
                "ET-R010",
                "사람 관련성 및 Evidence Role 제한",
                "현재 endpoint의 사람 관련 모델, 임상 class 또는 사람 조직 기반 기전근거를 추가하십시오.",
            )
        return _bounded(score)

    score = 0.0
    if nam.system_origin == "사람 유래":
        score += 1.0
    elif nam.system_origin == "사람·동물 혼합":
        score += 0.5

    if "간세포(Hepatocyte)" in nam.cell_types:
        score += 0.8
    else:
        _add_gap(
            gaps,
            "ET-G015",
            "간세포 구성 누락",
            "간독성 Context of Use에서 관련 hepatocyte 기능이 필요합니다.",
            "결정 제한",
            "ET-R010",
            "사람 관련성 낮음",
            "기능이 확인된 사람 간세포를 포함하십시오.",
        )

    if "Kupffer cell" in nam.cell_types or nam.immune_competence == "충분":
        score += 0.7
    elif inp.product.modality in {"나노의약품", "siRNA + 나노의약품", "siRNA 치료제", "올리고뉴클레오타이드"}:
        _add_gap(
            gaps,
            "ET-G016",
            "면역·Kupffer cell 반응 미평가",
            "나노입자 또는 올리고뉴클레오타이드에서는 간 면역반응의 불확실성이 큽니다.",
            "주요 보완",
            "ET-R010",
            "사람 관련성 및 면역기전 해석 제한",
            "Kupffer cell 공배양, cytokine 또는 보완적인 면역 적격 간 모델을 추가하십시오.",
        )

    if any(cell in nam.cell_types for cell in {"Stellate cell", "간 내피세포", "담관세포"}):
        score += 0.4

    if nam.metabolic_competence == "충분히 확인":
        score += 0.8
    elif nam.metabolic_competence == "부분 확인":
        score += 0.4
    else:
        _add_gap(
            gaps,
            "ET-G017",
            "대사능 미확인",
            "CYP 및 간 대사기능이 확인되지 않아 사람 간독성 번역성이 제한됩니다.",
            "주요 보완",
            "ET-R010",
            "대사체 매개 독성 평가 제한",
            "CYP와 핵심 간기능이 확인된 시험계로 대사 관련성을 보강하십시오.",
        )

    if supporting.human_evidence:
        score += 0.4
    if supporting.mechanistic_evidence:
        score += 0.3
    return _bounded(score)


def _exposure_relevance(inp: AssessmentInput, gaps: list[DataGap]) -> float:
    product = inp.product
    nam = inp.nam_assay
    if uses_assay_specific_exposure(inp):
        profile = profile_for_endpoint(inp.context_of_use.target_endpoint)
        metadata = inp.review_metadata
        if not nam.use_nam:
            _add_gap(gaps, "EP-G-ASSAY-EXPOSURE", "assay별 노출 조건 미확인",
                     "특수독성 시험의 농도·관찰창·기간·접촉 조건을 현재 NAM 자료에서 확인할 수 없습니다.",
                     "주요 보완", "ET-R007", "노출 맥락 및 근거 역할 제한",
                     "현재 endpoint에 맞는 시험 노출 조건과 임상 맥락의 연결을 확보하십시오.")
            return 0.0
        concentration_defined = bool(nam.nominal_exposure.strip())
        condition_values = (metadata.nam_exposure_duration, metadata.nam_exposure_schedule, metadata.nam_exposure_route)
        condition_count = sum(bool(value.strip()) for value in condition_values)
        clinical_context_count = sum(bool(value.strip()) for value in (product.route, product.treatment_duration))
        criterion = next((item.key for item in profile.criteria if item.required_role == 4), "")
        coverage_claimed = criterion in metadata.endpoint_criteria
        # These diagnostic contributions summarize declared scope, not measured
        # predictive validity. The strict policy separately requires accepted
        # source assertions, assay criteria and snapshot-bound expert review.
        score = (1.0 if concentration_defined else 0.0) + 0.4 * condition_count
        score += 0.4 * clinical_context_count + (1.0 if coverage_claimed else 0.0)
        if not concentration_defined or condition_count != 3 or clinical_context_count != 2:
            _add_gap(gaps, "EP-G-ASSAY-EXPOSURE", "assay별 노출 맥락 불완전",
                     "시험농도, 실제 실험 기간·일정·경로와 임상 경로·기간 맥락을 모두 명시해야 합니다.",
                     "주요 보완", "ET-R007", "현재 assay의 고영향 근거 역할 제한",
                     "유전독성 시험의 실험조건, 생식·발생 관찰창, 발암성 WoE 또는 국소 접촉 조건에 맞는 노출 맥락을 보완하십시오.")
        if not coverage_claimed:
            _add_gap(gaps, "EP-G-ASSAY-TRANSLATION", "assay별 R4 범위 확인 필요",
                     f"{profile.ko}의 assay별 노출·관찰창·범위 기준이 확인되지 않았습니다.",
                     "주요 보완", "ET-R007", "현재 endpoint의 Evidence Role 최대 R3",
                     "해당 항목의 R4 기준을 실제 보고서와 검토기록에서 확인하십시오.")
        return _bounded(score)
    score = 0.0

    if product.human_cmax or product.human_auc:
        score += 1.0
    else:
        _add_gap(
            gaps,
            "ET-G018",
            "사람 예상노출 정보 부족",
            "Cmax 또는 AUC가 없어 시험노출과 사람노출을 직접 비교할 수 없습니다.",
            "주요 보완",
            "ET-R007",
            "노출 관련성 제한",
            "예상 사람 Cmax/AUC 또는 초기 PK 가정을 정의하십시오.",
        )

    if nam.use_nam:
        if nam.measured_exposure == "측정됨":
            score += 1.2
        elif nam.measured_exposure == "부분 측정":
            score += 0.55
        else:
            _add_gap(
                gaps,
                "ET-G019",
                "실제 Free/세포내 노출 미측정",
                "명목 농도만으로는 세포 또는 표적조직의 실제 노출을 확인할 수 없습니다.",
                "결정 제한",
                "ET-R008",
                "음성 NAM 결과를 Reliable Negative로 인정하지 않음",
                "명목 농도와 별도로 free 또는 세포내 실제 노출을 측정하십시오.",
            )

        if nam.qivive_pbpk == "수행됨":
            score += 1.0
        elif nam.qivive_pbpk == "초기 연결":
            score += 0.4
        else:
            _add_gap(
                gaps,
                "ET-G020",
                "QIVIVE/PBPK 연결 없음",
                "NAM 결과가 계획된 사람노출로 정량 번역되지 않았습니다.",
                "주요 보완",
                "ET-R007",
                "사람노출 번역 제한",
                "QIVIVE 또는 PBPK를 이용하여 NAM 농도를 사람노출로 연결하십시오.",
            )

        repeat_plan = product.exposure_pattern in {"반복 노출", "지속 노출"}
        repeat_nam = nam.exposure_design in {"반복노출", "지속노출"}
        if (repeat_plan and repeat_nam) or (not repeat_plan and nam.exposure_design == "단회/급성 노출"):
            score += 0.8
        else:
            _add_gap(
                gaps,
                "ET-G021",
                "단회·반복노출 불일치",
                "계획된 반복 또는 지속 노출을 급성 단회시험만으로 지원하고 있습니다.",
                "결정 제한",
                "ET-R009",
                "노출 관련성 및 Evidence Role을 R2 이하로 제한할 수 있음",
                "반복노출 NAM 또는 과학적으로 타당한 acute-to-repeat bridge를 확보하십시오.",
            )

    if product.distribution_status == "정량적 자료":
        score += 0.7
    elif product.distribution_status == "정성적 자료":
        score += 0.25
    else:
        _add_gap(
            gaps,
            "ET-G022",
            "조직분포 자료 부족",
            "표적장기 노출 및 축적 가능성을 확인할 수 없습니다.",
            "주요 보완",
            "ET-R007",
            "조직 노출 번역 제한",
            "현재 endpoint와 관련된 조직의 정량 분포와 시간경과별 잔류를 확보하십시오.",
        )

    return _bounded(score)


def _evidence_concordance(inp: AssessmentInput, gaps: list[DataGap]) -> tuple[float, int, bool]:
    streams = 0
    score = 0.0
    conflict = False
    ai_result = inp.ai_model.result if inp.ai_model.use_ai else None
    nam_result = inp.nam_assay.result if inp.nam_assay.use_nam and inp.nam_assay.result != "시험 무효" else None

    if inp.ai_model.use_ai:
        streams += 1
    if nam_result:
        streams += 1

    support = inp.supporting_evidence
    for enabled in (
        support.mechanistic_evidence,
        support.class_or_clinical_evidence,
        support.quantitative_biodistribution,
        support.pk_tk_evidence,
        support.existing_in_vivo_evidence,
        support.human_evidence,
    ):
        if enabled:
            streams += 1
            score += 0.35

    profile = profile_for_endpoint(inp.context_of_use.target_endpoint)
    if profile and profile.is_exposure_only:
        # ADME/PK/TK values are not positive or negative toxicity observations.
        # Cross-source quantitative validation is a separate source-backed
        # endpoint criterion; a pair of negative labels grants no agreement.
        score += 1.7 if streams >= 2 else 1.2 if streams == 1 else 0.0
        if streams < 2:
            _add_gap(gaps, "ET-G024", "독립적 노출 근거 흐름 부족",
                     "단일 노출 자료만으로 정량 번역의 일치성을 확인할 수 없습니다.",
                     "주요 보완", "ET-R012", "R4/R5 판정 불가",
                     "현재 노출 범위의 독립적인 정량 검증 근거를 추가하십시오.")
        return _bounded(score), streams, False

    if ai_result and nam_result:
        ai_direction = "negative" if ai_result.startswith("음성") else "positive" if ai_result.startswith("양성") else "equivocal"
        nam_direction = "negative" if nam_result == "음성" else "positive" if nam_result == "양성" else "equivocal"
        if ai_direction == nam_direction and ai_direction in {"negative", "positive"}:
            score += 2.0
        elif "equivocal" in {ai_direction, nam_direction}:
            score += 0.8
        else:
            conflict = True
            score += 0.2
            _add_gap(
                gaps,
                "ET-G023",
                "근거 간 상충",
                "AI와 사람 관련 NAM 결과가 반대 방향을 나타냅니다. 원인 규명 전 동물시험 축소를 지지할 수 없습니다.",
                "결정 제한",
                "ET-R011",
                "Evidence Role 최대 R2 및 전문가 검토 필요",
                "상충 원인을 확인할 orthogonal assay와 독립적 전문가 검토를 수행하십시오.",
            )
    elif streams == 1:
        score += 1.2
    elif streams >= 2:
        score += 1.7

    if streams < 2:
        _add_gap(
            gaps,
            "ET-G024",
            "독립적 근거 흐름 부족",
            "하나의 결과만으로 Weight of Evidence를 구성할 수 없습니다.",
            "주요 보완",
            "ET-R012",
            "R4/R5 판정 불가",
            "서로 독립적인 두 번째 근거 흐름을 추가하십시오.",
        )

    return _bounded(score), streams, conflict


def _toxicity_direction(inp: AssessmentInput, conflict: bool) -> str:
    profile = profile_for_endpoint(inp.context_of_use.target_endpoint)
    if profile and profile.is_exposure_only:
        return "노출 근거 — 독성 방향 미판정"
    if conflict:
        return "상충"
    directions: list[str] = []
    if inp.ai_model.use_ai:
        if inp.ai_model.result == "양성 / 위험 신호":
            directions.append("positive")
        elif inp.ai_model.result == "음성 / 낮은 위험 예측":
            directions.append("negative")
        else:
            directions.append("uncertain")
    if inp.nam_assay.use_nam and inp.nam_assay.result != "시험 무효":
        if inp.nam_assay.result == "양성":
            directions.append("positive")
        elif inp.nam_assay.result == "음성":
            directions.append("negative")
        else:
            directions.append("uncertain")
    if not directions:
        return "평가 불가"
    if all(item == "positive" for item in directions):
        return "일관된 양성 신호" if len(directions) > 1 else "양성 신호"
    if all(item == "negative" for item in directions):
        return "일관된 음성 신호" if len(directions) > 1 else "음성 신호"
    if "positive" in directions and "negative" not in directions:
        return "양성 신호"
    if "negative" in directions and "positive" not in directions:
        return "음성 신호"
    return "불확실"


def _evidence_confidence(
    inp: AssessmentInput,
    method: float,
    applicability: float,
    human: float,
    exposure: float,
    concordance: float,
    ai_profile: dict[str, float | str],
    critical_gap_count: int,
) -> str:
    numeric = [method, applicability, human, exposure, concordance]
    numeric.extend(float(value) for value in ai_profile.values() if isinstance(value, (int, float)))
    score = _average(numeric)
    support = inp.supporting_evidence
    if not support.evidence_traceable:
        score = min(score, 1.5)
    if not support.assertions_reviewed:
        score = min(score, 2.2)
    if critical_gap_count:
        score = min(score, 2.4 if critical_gap_count == 1 else 1.8)
    if score >= 3.1:
        return "높음"
    if score >= 2.1:
        return "중간"
    if score >= 1.0:
        return "낮음"
    return "평가 불가"


def _development_concern(
    direction: str,
    prediction_reliability: str,
    evidence_confidence: str,
    human: float,
    exposure: float,
    uncertainty: str,
) -> str:
    if direction == "노출 근거 — 독성 방향 미판정":
        return "독성 우려 미판정 — 노출 근거만 평가"
    if direction in {"일관된 양성 신호", "양성 신호"}:
        if evidence_confidence in {"높음", "중간"} or human >= 2.5 or exposure >= 2.5:
            return "높음 — 신뢰 가능한 독성신호의 확인·기전규명 우선"
        return "중간–높음 — 양성신호 확인 필요"
    if direction == "상충":
        return "중간–높음 — 상충 근거 해소 전 낮게 분류 불가"
    if direction == "불확실":
        return "미정 — 경계 또는 불확실한 결과"
    if direction in {"일관된 음성 신호", "음성 신호"}:
        if (
            prediction_reliability == "높음"
            and evidence_confidence == "높음"
            and human >= 3.0
            and exposure >= 3.0
            and uncertainty == "낮음"
        ):
            return "낮음 — 정의된 Context of Use 내"
        if prediction_reliability in {"높음", "중간"} and human >= 2.0 and exposure >= 2.0:
            return "낮음–중간 — 추가 확인과 사용범위 제한 필요"
        return "미정 — 음성결과만으로 낮게 분류할 수 없음"
    return "평가 불가"


def _animal_use_text(role: int, direction: str, concern: str) -> tuple[str, str]:
    if direction == "노출 근거 — 독성 방향 미판정":
        return {
            0: ("노출 근거 평가 불가", "현재 노출 자료를 평가할 필수정보 또는 유효한 실행이 부족합니다."),
            1: ("노출 가설 생성", "노출 기전 또는 모델 가정을 제안할 수 있으나 시험 축소를 지지하지 않습니다."),
            2: ("노출 선별 근거", "노출 조건과 후속 측정의 선별에만 사용합니다. 독성 안전성을 판단하지 않습니다."),
            3: ("노출 번역 보조", "정의된 PK/TK·분포 범위에서 다른 근거의 해석을 보조합니다."),
            4: ("특정 노출시험 축소 지원", "검토된 특정 PK/TK·분포 시험의 sampling 또는 중복 측정 축소 논의에 한정됩니다. 독성시험 축소를 포괄하지 않습니다."),
            5: ("특정 노출시험 대체 후보", "검증된 좁은 COU의 특정 PK/TK·분포 시험 대체 후보입니다. 독성 endpoint 또는 전체 독성패키지 대체를 뜻하지 않습니다."),
        }[role]
    if direction in {"일관된 양성 신호", "양성 신호"} or concern.startswith("높음") or concern.startswith("중간–높음"):
        return (
            "축소보다 독성신호 확인 우선",
            "현재 근거는 독성신호의 확인, 기전규명, 노출-반응 및 표적화된 후속시험을 우선하도록 지지합니다. 단순 동물시험 축소로 해석해서는 안 됩니다.",
        )
    if direction == "상충":
        return ("동물시험 축소 미지원", "상충 원인을 독립적으로 확인하기 전에는 동물시험 축소 또는 대체를 지지하지 않습니다.")
    if concern.startswith("미정") and role >= 4:
        return ("축소 판단 보류", "Evidence Role이 높더라도 Development Concern이 미정이면 동물시험 축소 결론을 보류합니다.")
    return {
        0: ("평가 불가", "필수정보 또는 유효한 실행이 부족합니다."),
        1: ("축소·대체 근거 불충분", "추가 근거 확보 전 기존 독성평가를 축소해서는 안 됩니다."),
        2: ("선별 용도로만 사용", "후보 우선순위와 추가시험 선택에는 사용할 수 있으나 동물시험 축소는 지지하지 않습니다."),
        3: ("보조·정교화 가능", "동물시험 설계 정교화에는 활용할 수 있으나 축소에는 추가 검증이 필요합니다."),
        4: ("제한적 축소 지원", "명시된 조건과 endpoint에서 동물 수·용량군·중복시험 축소를 검토할 수 있습니다."),
        5: ("특정 시험 대체 후보", "좁게 정의된 Context of Use에서 전문가 및 규제기관 논의를 위한 대체 후보입니다."),
    }[role]


def evaluate(inp: AssessmentInput, *, assurance: dict | None = None) -> AssessmentResult:
    if assurance is not None:
        issues = numeric_input_issues(inp, assurance)
        if issues:
            reason = "유한값·허용 범위·정수 형식 검증 실패: " + ", ".join(issues)
            trace = [{"rule_id": "ET-R005", "gate": "numeric_input_integrity", "status": "FAIL", "maximum_role": 0, "reason": reason}]
            gap = DataGap("POL-NUMERIC_INPUT_INTEGRITY", "숫자 입력 형식 오류", reason, "결정 제한", "ET-R005", "Evidence Role R0", "원문과 단위·수치 유형을 확인하고 올바른 유한값으로 수정하십시오.")
            return AssessmentResult(
                evidence_role=0, evidence_role_code="R0", evidence_role_name=ROLE_DEFINITIONS[0][1],
                evidence_role_description=ROLE_DEFINITIONS[0][2], animal_use_status="평가 불가",
                animal_use_description="숫자 입력을 수정하기 전에는 평가를 실행할 수 없습니다.",
                model_risk="평가 불가", residual_uncertainty="매우 높음", evidence_stream_count=0,
                evidence_confidence="평가 불가", toxicity_direction="평가 불가", prediction_reliability="평가 불가",
                development_concern="평가 불가", ai_credibility_profile={}, scores={},
                gates=[GateResult("numeric_input_integrity", "FAIL", reason, "R0")], data_gaps=[gap],
                observations=[], interpretations=[reason], development_relevance=["잘못된 숫자 입력으로 역할 계산을 중단했습니다."],
                recommendations=[gap.recommendation],
                audit={"assessment_id": f"NORA-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}",
                       "assessment_timestamp_utc": datetime.now(timezone.utc).isoformat(),
                       "ontology_version": __ontology_version__, "rule_set_version": __rule_set_version__,
                       "input_hash": sha256(repr(inp.to_dict()).encode("utf-8")).hexdigest()[:16],
                       "role_policy_version": POLICY_VERSION, "legacy_attestation_mode": False,
                       "invalid_numeric_fields": issues, "evidence_snapshot_hash": assurance.get("snapshot_hash", ""),
                       **_endpoint_audit(inp)},
                candidate_role=0, conclusion_state="NotReviewed", rule_trace=trace,
                ontology_validation={"mode": "strict", "schema_conforms": assurance.get("schema_conforms"),
                                     "schema_issues": assurance.get("schema_issues", []), "numeric_issues": issues},
            )
    gaps: list[DataGap] = []
    gates: list[GateResult] = []
    cou = inp.context_of_use
    product = inp.product
    ai = inp.ai_model
    nam = inp.nam_assay
    support = inp.supporting_evidence
    profile = profile_for_endpoint(cou.target_endpoint)

    if not cou.question_of_interest.strip():
        _add_gap(
            gaps, "ET-G001", "독성 질문 미정의", "Question of Interest가 명확히 정의되지 않았습니다.",
            "결정 제한", "ET-R001", "Evidence Role R0", "독성질문과 Context of Use를 한 문장으로 명확히 정의하십시오.",
        )
    if not product.product_name.strip():
        _add_gap(
            gaps, "ET-G001B", "후보물질 미정의", "평가 대상 후보물질을 확인할 수 없습니다.",
            "결정 제한", "ET-R001", "Evidence Role R0", "후보물질명과 modality를 정의하십시오.",
        )
    if profile is None:
        _add_gap(
            gaps, "ET-G000", "등록되지 않은 endpoint", "현재 선택값에 해당하는 endpoint 정책이 등록되지 않았습니다.",
            "결정 제한", "ET-R001", "Evidence Role R0", "등록된 검토 항목을 선택하고 해당 항목의 근거와 사용범위를 정의하십시오.",
        )
    if nam.use_nam and not endpoints_match(getattr(nam, "assessed_endpoint", "초기 간독성"), cou.target_endpoint):
        _add_gap(gaps, "EP-G-ENDPOINT", "NAM 평가 endpoint 불일치",
                 "NAM이 실제로 평가한 endpoint와 현재 COU가 다릅니다. 다른 장기의 결과를 이전하지 않습니다.",
                 "결정 제한", "ET-R002", "Evidence Role R0",
                 "현재 endpoint의 시험자료를 연결하고 실제 평가한 endpoint를 명시하십시오.")
    if profile and profile.is_exposure_only and ai.use_ai:
        _add_gap(gaps, "EP-G-QUANTITATIVE-AI", "정량 노출 AI 검증 스키마 없음",
                 "현재 AI 카드의 분류 성능은 PK/TK 정량 예측오차의 검증을 대신하지 않습니다.",
                 "결정 제한", "ET-R005", "노출 AI 근거 역할 최대 R2",
                 "정량 AI 오차 검증 모듈이 준비되기 전에는 ADME/NAM과 독립 정량 근거를 이용하여 높은 역할을 검토하십시오.")
    if not ai.use_ai and not nam.use_nam:
        _add_gap(
            gaps, "ET-G000B", "평가방법 없음", "AI 또는 NAM 근거 중 하나 이상을 입력해야 합니다.",
            "결정 제한", "ET-R001", "Evidence Role R0", "적어도 하나의 AI 또는 NAM 결과를 입력하십시오.",
        )
    if product.modality in {"나노의약품", "siRNA + 나노의약품"} and nam.use_nam and nam.carrier_only_control == "미포함":
        _add_gap(
            gaps, "ET-G025", "Carrier-only 대조군 누락", "전달체 자체의 독성기여를 분리할 수 없습니다.",
            "결정 제한", "ET-R010", "제형 기여도 판단 불가", "Carrier-only와 active-only 대조군으로 독성기여를 분리하십시오.",
        )
    if not support.evidence_traceable:
        _add_gap(
            gaps, "ET-G026", "근거 추적성 부족", "결론을 문서·페이지·표·원자료로 추적할 수 없습니다.",
            "결정 제한", "ET-R014", "Evidence Role 최대 R2", "모든 assertion을 문서·페이지·표·원자료와 연결하십시오.",
        )
    if not support.assertions_reviewed:
        _add_gap(
            gaps, "ET-G028", "구조화 근거 미검토", "AI가 추출한 Evidence Assertion을 전문가가 아직 승인하지 않았습니다.",
            "주요 보완", "ET-R014", "고영향 결론 보류", "AI 추출 assertion을 독성전문가가 승인·수정·거절하도록 하십시오.",
        )
    if not support.version_locked:
        _add_gap(
            gaps, "ET-G027", "버전 기록 부족", "모델·시험법·규칙 버전이 고정되지 않았습니다.",
            "주요 보완", "ET-R015", "재현성과 재평가 범위 불명", "모델, NAM, ontology 및 rule set 버전을 기록하십시오.",
        )

    method = _method_credibility(inp, gaps)
    applicability = _candidate_applicability(inp, gaps)
    human = _human_relevance(inp, gaps)
    exposure = _exposure_relevance(inp, gaps)
    # Retain the entered run's gaps, but never average an invalid NAM into the
    # usable AI package or count it as a confirming/contradicting evidence stream.
    effective_input = inp
    if nam.use_nam and not nam_run_is_valid(inp):
        effective_input = deepcopy(inp)
        effective_input.nam_assay.use_nam = False
        method = _method_credibility(effective_input, [])
        applicability = _candidate_applicability(effective_input, [])
        human = _human_relevance(effective_input, [])
        exposure = _exposure_relevance(effective_input, [])
    concordance, streams, conflict = _evidence_concordance(effective_input, gaps)
    ai_assessment = assess_ai_credibility(effective_input, applicability)
    for item in ai_assessment.gaps:
        if not any(existing.code == item.code for existing in gaps):
            gaps.append(item)
    gates.extend(ai_assessment.gates)

    critical = [g for g in gaps if g.criticality == "결정 제한"]
    domain = _domain_status(inp)
    toxicity_direction = _toxicity_direction(effective_input, conflict)
    decision = apply_role_policy(
        inp,
        diagnostics={"method": method, "applicability": applicability, "human": human,
                     "exposure": exposure, "concordance": concordance},
        domain_status=domain,
        conflict=conflict,
        stream_count=streams,
        critical_gap_count=len(critical),
        ai_profile=ai_assessment.profile(),
        toxicity_direction=toxicity_direction,
        assurance=assurance,
    )
    role = decision.assigned_role
    for row in decision.trace:
        if row["status"] not in {"FAIL", "UNKNOWN"}:
            continue
        _add_gap(
            gaps, "POL-" + row["gate"].upper(), row["gate"], row["reason"],
            "결정 제한" if row["maximum_role"] <= 2 else "주요 보완",
            row["rule_id"], f"현재 정책의 역할 상한 R{row['maximum_role']}",
            "해당 조건의 원문·검토기록과 적용범위를 보완한 뒤 새 snapshot으로 재평가하십시오.",
        )
    # Legacy diagnostics remain stable for existing manually attested examples;
    # strict policy gaps are included in the application path's uncertainty.
    if assurance is not None:
        critical = [g for g in gaps if g.criticality == "결정 제한"]
    uncertainty = "낮음"
    diagnostic_gap_count = len(gaps) if assurance is not None else len([g for g in gaps if not g.code.startswith("POL-")])
    if len(critical) >= 3:
        uncertainty = "매우 높음"
    elif critical or diagnostic_gap_count >= 5:
        uncertainty = "높음"
    elif diagnostic_gap_count >= 2:
        uncertainty = "중간"

    evidence_confidence = _evidence_confidence(
        inp,
        method,
        applicability,
        human,
        exposure,
        concordance,
        ai_assessment.profile(),
        len(critical),
    )
    development_concern = _development_concern(
        toxicity_direction,
        ai_assessment.prediction_reliability_label,
        evidence_confidence,
        human,
        exposure,
        uncertainty,
    )

    if assurance is None:
        gates.extend(
            [
                GateResult("독성 질문·COU", "통과" if cou.question_of_interest and product.product_name else "미통과", "질문과 제품이 정의되어야 합니다.", "미통과 시 R0"),
                GateResult("방법 식별·버전", "통과" if (not ai.use_ai or (ai.model_name and ai.model_version)) else "미통과", "정확한 모델/시험법 버전이 필요합니다.", "미통과 시 R0 또는 R1"),
                GateResult("Endpoint 일치", "통과" if profile and (not ai.use_ai or endpoints_match(ai.endpoint, cou.target_endpoint)) and (not nam.use_nam or endpoints_match(getattr(nam, "assessed_endpoint", "초기 간독성"), cou.target_endpoint)) else "미통과", "방법 endpoint와 현재 검토 질문이 일치해야 합니다.", "미통과 시 R0"),
                GateResult("후보 적용범위", "통과" if not ai.use_ai or domain in {"In-domain", "Borderline"} else "미통과", f"AI domain status: {domain}", "Out-of-domain 음성은 최대 R1"),
                GateResult("NAM 실행 유효성", "통과" if not nam.use_nam or nam_run_is_valid(inp) else "미통과", "대조군·프로토콜과 실행상태가 유효해야 합니다.", "무효 실행은 근거 제외"),
                GateResult("사람 관련성", "통과" if human >= 2.5 else "조건부", "관련 세포·대사·면역기능을 확인합니다.", "낮으면 R3 이상 제한"),
                GateResult("노출 번역", "통과" if exposure >= 2.5 else "조건부", "실제 노출 및 사람노출 연결이 필요합니다.", "낮으면 R3 이상 제한"),
                GateResult("독립 근거", "통과" if streams >= 2 else "미통과", f"독립 근거 흐름 {streams}개", "R4/R5에 최소 2개 필요"),
                GateResult("근거 추적성", "통과" if support.evidence_traceable else "미통과", "문서·페이지·표·원자료로 추적되어야 합니다.", "미통과 시 최대 R2"),
                GateResult("전문가 검토", "통과" if support.expert_reviewed else "미통과", "R4/R5에는 독성전문가 승인이 필수입니다.", "미검토 시 최대 R3"),
            ]
        )
    gates.extend(
        GateResult(row["gate"], row["status"], row["reason"], f"현재 정책의 역할 상한 R{row['maximum_role']}")
        for row in decision.trace
    )

    displayed_stream_count = streams
    if assurance is not None:
        verified_count = assurance.get("independent_group_count")
        declared_groups = getattr(getattr(inp, "review_metadata", None), "independence_groups", {})
        declared_count = len({value.strip() for value in declared_groups.values() if isinstance(value, str) and value.strip()}) if isinstance(declared_groups, dict) else 0
        displayed_stream_count = min(verified_count, declared_count) if type(verified_count) is int and verified_count >= 0 else 0
    role_code, role_name, role_desc = ROLE_DEFINITIONS[role]
    animal_status, animal_desc = _animal_use_text(role, toxicity_direction, development_concern)
    if profile and profile.is_exposure_only:
        role_name = ("평가 불가", "노출 가설 생성", "노출 선별", "노출 번역 보조", "특정 노출시험 축소 지원", "특정 노출시험 대체 후보")[role]
        role_desc = animal_desc

    observations: list[str] = [
        f"평가 대상은 {product.product_name or '미정 후보물질'}이며 제품 modality는 {product.modality}, 투여경로는 {product.route}입니다.",
    ]
    if ai.use_ai:
        observations.append(f"AI 모델 {ai.model_name or '(모델명 미상)'} {ai.model_version or '(버전 미상)'}은 {ai.result} 결과를 제시했습니다.")
        observations.append(
            f"개별 AI 예측 신뢰성은 {ai_assessment.prediction_reliability_label}이며, 데이터·ground truth·성능·calibration·lifecycle을 분리해 평가했습니다."
        )
    if nam.use_nam:
        observations.append(f"{nam.nam_type} NAM에서 {nam.result} 결과가 입력되었고 노출설계는 {nam.exposure_design}입니다.")

    interpretations: list[str] = []
    if profile and profile.is_exposure_only:
        interpretations.append("PK/TK·분포 자료의 R0–R5는 정의된 노출 연구에서의 근거 사용범위입니다. 정량 노출값 또는 모델의 음성·양성 라벨로 독성 방향이나 안전성을 판정하지 않습니다.")
    if ai.use_ai and domain == "Out-of-domain":
        interpretations.append("AI 모델의 일반적 성능과 별개로 현재 후보는 적용범위 밖이므로 음성예측을 낮은 독성우려로 해석할 수 없습니다.")
    if ai.use_ai and ai.probability_percent is not None and ai.probability_type != "보정된 확률":
        interpretations.append("표시된 퍼센트는 calibrated probability로 확인되지 않았으므로 실제 독성 발생확률로 표현할 수 없습니다.")
    if ai.use_ai and ai.probability_percent is not None:
        interpretations.append("모델 출력과 calibration은 해당 모델·검증집단의 속성입니다. 이 퍼센트를 개별 환자의 실제 독성 발생확률 또는 FDA 수용 확률로 해석하지 않습니다.")
    if nam.use_nam and not nam_run_is_valid(inp):
        interpretations.append("이번 NAM 실행은 대조군·프로토콜·결과 해석 요건을 충족하지 못하여 점수, 근거 일치성 및 독성 방향 집계에서 제외했습니다. 입력된 한계는 데이터 갭에 보존했습니다.")
    if ai.use_ai and ai.leakage_assessment in {"누수 확인", "누수 가능성"}:
        interpretations.append("Data leakage 가능성 때문에 보고된 검증성능이 과대평가됐을 수 있습니다.")
    if nam.use_nam and nam.result == "음성" and nam.measured_exposure == "측정 안 됨" and not (profile and profile.is_exposure_only) and not uses_assay_specific_exposure(inp):
        interpretations.append("실제 free 또는 세포내 노출이 입증되지 않아 NAM 음성결과는 Reliable Negative가 아닙니다.")
    if nam.use_nam and product.exposure_pattern in {"반복 노출", "지속 노출"} and nam.exposure_design == "단회/급성 노출" and not uses_assay_specific_exposure(inp):
        interpretations.append("반복 또는 지속 투여계획을 급성 단회 NAM으로만 평가하여 누적·적응·지연독성의 불확실성이 남습니다.")
    if conflict:
        interpretations.append("AI와 NAM 근거가 상충하므로 어느 결과도 우선하지 않고 원인 규명과 독립적 확인이 필요합니다.")
    if toxicity_direction in {"일관된 양성 신호", "양성 신호"}:
        interpretations.append("근거 신뢰성이 높다는 것은 안전하다는 뜻이 아니라, 확인해야 할 독성신호가 더 신뢰할 수 있다는 의미입니다.")
    if not interpretations:
        interpretations.append("현재 방법의 신뢰성·적용성·사람 관련성·노출 관련성을 종합하면 다른 독립적 근거와 함께 제한된 범위에서 활용할 수 있습니다.")

    development_relevance = [
        f"현재 패키지의 Evidence Role은 {role_code} — {role_name}입니다.",
        f"Evidence Confidence는 {evidence_confidence}, Toxicity Direction은 {toxicity_direction}, Development Concern은 {development_concern}입니다.",
        animal_desc,
        f"잔여 불확실성은 {uncertainty}이며, 모델 위험은 {_model_risk(inp)}입니다.",
    ]
    recommendations = list(dict.fromkeys(g.recommendation for g in gaps))
    if toxicity_direction in {"일관된 양성 신호", "양성 신호"}:
        recommendations.insert(0, "양성 독성신호의 용량·시간·기전·노출-반응을 독립적 방법으로 확인하고, 필요 시 표적화된 in vivo 평가와 임상 위험완화 초안을 마련하십시오.")
    if not recommendations:
        recommendations.append("현재 근거 역할의 사용조건을 명확히 문서화하고, 실제 동물시험 변경 전 전문가 및 필요 시 규제기관과 검토하십시오.")

    input_payload = inp.to_dict()
    input_hash = sha256(repr(input_payload).encode("utf-8")).hexdigest()[:16]
    audit = {
        "assessment_id": f"NORA-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}",
        "assessment_timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "ontology_version": __ontology_version__,
        "rule_set_version": __rule_set_version__,
        "input_hash": input_hash,
        "ai_domain_status": domain,
        "ai_prediction_reliability": ai_assessment.prediction_reliability_label,
        "evidence_confidence": evidence_confidence,
        "toxicity_direction": toxicity_direction,
        "development_concern": development_concern,
        "assertions_reviewed": support.assertions_reviewed,
        "expert_reviewed": support.expert_reviewed,
        "evidence_traceable": support.evidence_traceable,
        "version_locked": support.version_locked,
        "expert_review_note": support.expert_review_note,
        "prototype_boundary": f"{profile.endpoint if profile else cou.target_endpoint}의 정의된 COU; 연구 및 의사결정 지원용",
        **_endpoint_audit(inp),
        "role_policy_version": POLICY_VERSION,
        "legacy_attestation_mode": assurance is None,
        "candidate_role": decision.candidate_role,
        "diagnostic_stream_count": streams,
        "verified_independent_group_count": displayed_stream_count if assurance is not None else None,
        "assigned_role": role,
        "evidence_snapshot_hash": (assurance or {}).get("snapshot_hash", ""),
    }

    scores: dict[str, float | str] = {
        "방법 신뢰성": method,
        "데이터 신뢰성": ai_assessment.data_credibility if ai.use_ai else "해당 없음",
        "Endpoint·Ground Truth 적절성": ai_assessment.ground_truth_adequacy if ai.use_ai else "해당 없음",
        "예측성능 적절성": ai_assessment.performance_adequacy if ai.use_ai else "해당 없음",
        "Calibration 적절성": ai_assessment.calibration_adequacy if ai.use_ai else "해당 없음",
        "후보 적용성": applicability,
        "개별 예측 신뢰성": ai_assessment.prediction_reliability_score if ai.use_ai else "해당 없음",
        "사람 생물학적 관련성": human,
        "노출 관련성": exposure,
        "근거 일치성": concordance,
        "Lifecycle·Governance": ai_assessment.lifecycle_governance if ai.use_ai else "해당 없음",
        "잔여 불확실성": uncertainty,
    }

    return AssessmentResult(
        evidence_role=role,
        evidence_role_code=role_code,
        evidence_role_name=role_name,
        evidence_role_description=role_desc,
        animal_use_status=animal_status,
        animal_use_description=animal_desc,
        model_risk=_model_risk(inp),
        residual_uncertainty=uncertainty,
        evidence_stream_count=displayed_stream_count,
        evidence_confidence=evidence_confidence,
        toxicity_direction=toxicity_direction,
        prediction_reliability=ai_assessment.prediction_reliability_label,
        development_concern=development_concern,
        ai_credibility_profile=ai_assessment.profile(),
        scores=scores,
        gates=gates,
        data_gaps=gaps,
        observations=observations,
        interpretations=interpretations,
        development_relevance=development_relevance,
        recommendations=recommendations,
        audit=audit,
        candidate_role=decision.candidate_role,
        conclusion_state=decision.conclusion_state,
        rule_trace=decision.trace,
        ontology_validation={
            "mode": "strict" if assurance is not None else "legacy_attestation",
            "schema_conforms": (assurance or {}).get("schema_conforms"),
            "schema_issues": (assurance or {}).get("schema_issues", []),
            "provenance_verified": (assurance or {}).get("provenance_verified"),
            "snapshot_hash": (assurance or {}).get("snapshot_hash", ""),
        },
    )
