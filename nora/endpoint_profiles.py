"""Versioned domain coverage for the internal R0--R5 evidence-use policy.

The catalogue is a review aid, not a claim that a NAM is qualified or accepted.
The shared provenance, QC, exposure and expert-review gates still apply. A
criterion's ``required_role`` is an internal use ceiling: unresolved R3 coverage
caps use at R2, for example. It is not an ICH/FDA regulatory classification.
"""
from __future__ import annotations

from dataclasses import dataclass
import unicodedata


DOMAIN_POLICY_VERSION = "ntr-endpoints-1.0.0"


@dataclass(frozen=True)
class EndpointCriterion:
    key: str
    label_ko: str
    label_en: str
    required_role: int


@dataclass(frozen=True)
class EndpointProfile:
    key: str
    endpoint: str
    ko: str
    en: str
    cells: tuple[str, ...]
    readouts: tuple[str, ...]
    criteria: tuple[EndpointCriterion, ...]
    references: tuple[str, ...]
    needs_metabolism: bool = False
    needs_immune: bool = False
    is_exposure_only: bool = False


def _c(key: str, ko: str, en: str, role: int) -> EndpointCriterion:
    return EndpointCriterion(key, ko, en, role)


PROFILES = (
    EndpointProfile(
        "liver", "초기 간독성", "간독성", "Liver toxicity",
        ("간세포(Hepatocyte)", "Kupffer cell", "간 성상세포", "담관세포"),
        ("Cell viability / ATP", "미토콘드리아 기능", "산화스트레스", "ALT / AST / GLDH", "Cytokine", "담즙산 수송", "CYP 대사기능", "Omics signature"),
        (), ("ICH-M3-R2",), needs_metabolism=True,
    ),
    EndpointProfile(
        "kidney", "신독성", "신독성", "Kidney toxicity",
        ("신장 근위세뇨관세포", "족세포(Podocyte)", "사구체 내피세포", "Kidney organoid / MPS"),
        ("세뇨관 손상 / KIM-1", "사구체 장벽 기능", "신장 수송체 기능", "Cell viability / ATP", "미토콘드리아 기능"),
        (
            _c("kidney_function", "검토하는 신장 구획과 손상·기능 readout의 연결", "Renal compartment linked to injury and functional readouts", 3),
            _c("kidney_exposure", "신장 수송·축적과 해당 구획의 실제 노출", "Renal transport, accumulation and compartment exposure", 4),
            _c("kidney_replacement", "대체할 신장 시험 범위와 구획별 누락 위험 검증", "Defined renal replacement scope and compartment-specific coverage limits", 5),
        ), ("ICH-M3-R2", "ICH-S3A"),
    ),
    EndpointProfile(
        "cardiac", "심장독성", "심장·혈관", "Cardiovascular toxicity",
        ("심근세포(Cardiomyocyte)", "iPSC 유래 심근세포", "혈관 내피세포", "심장 섬유아세포"),
        ("hERG / 이온채널", "활동전위 / MEA", "심근 수축력", "혈관 기능", "Cell viability / ATP"),
        (
            _c("cardiac_function", "전기생리·수축·혈관 중 검토할 기능과 assay 범위", "Specified electrophysiology, contractility or vascular function and assay scope", 3),
            _c("cardiac_integration", "유리 약물노출과 전기생리·기능 결과의 통합 해석", "Free-drug exposure and integrated electrical/functional interpretation", 4),
            _c("cardiac_replacement", "정의된 심장 시험 대체에 필요한 검증과 잔여 위험", "Validation and residual risk for a defined cardiac study replacement", 5),
        ), ("ICH-S7A", "ICH-S7B"),
    ),
    EndpointProfile(
        "neural", "신경독성", "신경계", "Neurotoxicity",
        ("신경세포(Neuron)", "성상세포(Astrocyte)", "미세아교세포(Microglia)", "Neural organoid / MPS"),
        ("신경 네트워크 / MEA", "신경돌기 성장", "시냅스 기능", "신경교세포 반응", "Cell viability / ATP"),
        (
            _c("neural_function", "관련 신경·교세포와 네트워크·기능 readout", "Relevant neural/glial model and network or functional readout", 3),
            _c("neural_translation", "신경계 표적 노출·성숙도와 기능적 영향의 연결", "Neural target exposure, maturation and functional relevance", 4),
            _c("neural_replacement", "대체할 신경 기능·발달단계와 미측정 행동·전신 기능의 경계", "Defined neural function/developmental stage and unmeasured behavioral/systemic limits", 5),
        ), ("ICH-S7A",),
    ),
    EndpointProfile(
        "respiratory", "호흡기독성", "호흡기", "Respiratory toxicity",
        ("기도 상피세포", "폐포 상피세포", "폐포 대식세포", "Airway / lung MPS"),
        ("기도·폐포 장벽 기능", "섬모 기능", "폐 표면활성제", "호흡 기능", "Cell viability / ATP"),
        (
            _c("respiratory_function", "기도·폐포 모델과 호흡 질문에 적합한 기능 readout", "Airway/alveolar model and function relevant to the respiratory question", 3),
            _c("respiratory_delivery", "투여경로·침착 또는 전신노출과 모델 노출의 연결", "Route, deposition or systemic delivery linked to model exposure", 4),
            _c("respiratory_replacement", "대체 범위와 환기·산소화 등 미측정 통합 기능의 경계", "Replacement scope and unmeasured ventilation/oxygenation limits", 5),
        ), ("ICH-S7A", "ICH-M3-R2"),
    ),
    EndpointProfile(
        "immune", "면역독성", "면역독성", "Immunotoxicity",
        ("PBMC", "T 세포", "B 세포", "대식세포(Macrophage)", "수지상세포"),
        ("Cytokine", "면역세포 증식·활성", "항체 반응", "면역세포 살상 기능", "면역표현형"),
        (
            _c("immune_function", "면역억제·증강 질문과 관련 면역세포 기능의 연결", "Immunosuppression/enhancement question linked to immune-cell function", 3),
            _c("immune_population", "기증자 변이·농도·시간 및 표적 면역기전 검토", "Donor variability, concentration/time and relevant immune mechanism", 4),
            _c("immune_replacement", "정의된 면역 기능 시험 대체와 과민성·자가면역 범위의 구분", "Defined immune-function replacement, distinguished from hypersensitivity/autoimmunity", 5),
        ), ("ICH-S8",), needs_immune=True,
    ),
    EndpointProfile(
        "genetic", "유전독성", "유전독성", "Genotoxicity",
        ("세균 변이원성 시험계", "사람 림프구", "포유류 유전독성 시험세포", "간세포(Hepatocyte)"),
        ("유전자 변이", "Micronucleus / 소핵", "염색체 이상", "DNA damage / Comet", "세포독성·증식"),
        (
            _c("genetic_damage_scope", "유전자 변이·염색체 손상 유형과 시험 선택 근거", "Genetic damage type and rationale for mutation/chromosomal assay selection", 3),
            _c("genetic_activation", "대사활성 유무·세포독성·상보적 시험과 양성 결과 후속 해석", "Metabolic activation, cytotoxicity, complementary assays and positive-result follow-up", 4),
            _c("genetic_replacement", "특정 유전독성 시험 대체의 적용범위와 검출 한계 검증", "Applicability and detection limits for a specific genotoxicity study replacement", 5),
        ), ("ICH-S2-R1",), needs_metabolism=True,
    ),
    EndpointProfile(
        "reproductive", "생식·발생독성", "생식·발생", "Reproductive & developmental toxicity",
        ("생식세포·성선 모델", "배아줄기세포 / iPSC 분화계", "영양막세포(Trophoblast)", "발생 단계별 조직 모델"),
        ("생식세포 기능", "분화·형태형성", "배아·태아 발생", "태반 장벽·수송", "모체·배아 독성 구분"),
        (
            _c("reproductive_stage", "생식능·배아태아·출생후 중 검토 단계와 모델의 대응", "Model matched to fertility, embryo-fetal or postnatal stage under review", 3),
            _c("reproductive_exposure", "노출 시기·모체와 배아 노출 및 일반 독성의 구분", "Exposure window, maternal/embryonic exposure and general-toxicity distinction", 4),
            _c("reproductive_replacement", "검증된 대체 assay의 발생 단계·물질 범위·누락 위험", "Qualified alternative assay stage, substance domain and missed-effect limits", 5),
        ), ("ICH-S5-R3",),
    ),
    EndpointProfile(
        "carcinogenic", "발암성", "발암·장기위험", "Carcinogenicity",
        ("정상 표적조직 세포", "상피 조직 모델", "Cell transformation assay", "장기 표적조직 Organoid"),
        ("지속적 세포 증식", "세포 형질전환", "유전독성 기전", "수용체·호르몬 기전", "만성 조직 손상"),
        (
            _c("carcinogenic_mechanism", "표적 생물학·유전독성·비유전독성 기전의 WoE 범위", "Weight-of-evidence scope for target biology and genotoxic/non-genotoxic mechanisms", 3),
            _c("carcinogenic_chronic", "장기 노출·증식·만성 손상과 사람 관련성의 통합", "Integrated chronic exposure, proliferation/injury and human relevance", 4),
            _c("carcinogenic_replacement", "특정 발암성 시험의 추가 가치와 대체 전략의 불확실성", "Added value of a specified carcinogenicity study and uncertainty of the alternative strategy", 5),
        ), ("ICH-S1A", "ICH-S1B-R1", "ICH-S2-R1"),
    ),
    EndpointProfile(
        "local_tolerance", "국소내약성", "국소내약성", "Local tolerance",
        ("재구성 사람 표피", "피부·점막 상피세포", "각막 상피 모델", "투여부위 조직 모델"),
        ("국소 조직 손상", "장벽 기능 / TEER", "자극·염증", "조직 회복", "Cell viability / ATP"),
        (
            _c("local_tolerance_site", "실제 투여 부위·조직과 국소 손상 readout의 대응", "Intended administration site/tissue matched to local-injury readouts", 3),
            _c("local_tolerance_formulation", "임상 제형·접촉 농도·시간과 용매·기제 영향 검토", "Clinical formulation, contact concentration/time and vehicle effects", 4),
            _c("local_tolerance_replacement", "해당 부위·제형·접촉 조건에 한정한 시험 대체 검증", "Replacement validation limited to the site, formulation and contact conditions", 5),
        ), ("ICH-M3-R2", "FDA-REFORMULATION-ALTERNATE-ROUTE"),
    ),
    EndpointProfile(
        "general_toxicity", "일반·반복투여 독성", "일반·반복투여 독성", "General & repeat-dose toxicity",
        ("다장기 MPS", "간세포(Hepatocyte)", "신장 근위세뇨관세포", "심근세포(Cardiomyocyte)", "면역세포"),
        ("다장기 기능·손상", "용량·시간 반응", "반복 노출·축적", "회복성", "조직병리·임상병리 연계"),
        (
            _c("general_toxicity_coverage", "관련 장기 범위와 기능·손상 측정의 누락 검토", "Relevant organ coverage and gaps in functional/injury measurements", 3),
            _c("general_toxicity_duration", "반복 투여 일정·기간·축적·회복과 임상 계획의 연결", "Repeat-dose schedule, duration, accumulation/recovery and clinical plan", 4),
            _c("general_toxicity_replacement", "전체 독성패키지와 구분한 특정 시험·요소 대체 검증", "Validated replacement of a specific study/component, separate from the full toxicology package", 5),
        ), ("ICH-M3-R2", "ICH-S4", "ICH-S3A"),
    ),
    EndpointProfile(
        "exposure", "PK·TK / 노출 번역", "PK·TK / 노출 번역", "PK/TK & exposure translation",
        ("ADME / PBPK 시스템", "간세포(Hepatocyte)", "신장 근위세뇨관세포", "장 상피세포", "다장기 MPS"),
        ("농도–시간 / Cmax·AUC", "유리 농도·단백결합", "대사·청소율", "조직 분포", "PBPK / QIVIVE 검증"),
        (
            _c("exposure_quantification", "분석법·단위·채취 시점이 명확한 정량 노출 자료", "Quantitative exposure with analytical method, units and sampling times", 3),
            _c("exposure_translation", "투여량·경로·기간·대사물질과 사람 노출 번역 검증", "Dose, route, duration, metabolites and validated human-exposure translation", 4),
            _c("exposure_replacement", "특정 노출 연구·측정 요소의 대체 범위와 예측 오차 검증", "Replacement scope and predictive error for a specific exposure study/measurement component", 5),
        ), ("ICH-S3A", "ICH-S3B"), is_exposure_only=True,
    ),
)

PROFILE_BY_KEY = {profile.key: profile for profile in PROFILES}
ENDPOINT_OPTIONS = tuple(profile.endpoint for profile in PROFILES)


def _normalize(value: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


_ALIASES = {
    "liver": ("hepatotoxicity", "early hepatotoxicity", "liver"),
    "kidney": ("nephrotoxicity", "kidney", "renal toxicity"),
    "cardiac": ("심혈관독성", "cardiotoxicity", "cardiac", "cardiovascular"),
    "neural": ("neural", "nervous system"),
    "respiratory": ("respiratory",),
    "immune": ("immune",),
    "genetic": ("genetic",),
    "reproductive": ("reproductive", "reproduction & development"),
    "carcinogenic": ("carcinogenic",),
    "local_tolerance": ("local tolerance",),
    "general_toxicity": ("general toxicity", "repeat-dose toxicity"),
    "exposure": ("PK/TK", "PK/TK & exposure", "노출 번역"),
}
_PROFILE_BY_ALIAS = {
    _normalize(alias): profile
    for profile in PROFILES
    for alias in (profile.key, profile.endpoint, profile.ko, profile.en, *_ALIASES.get(profile.key, ()))
}


def profile_for_endpoint(endpoint: str) -> EndpointProfile | None:
    """Resolve explicit labels only; unknown endpoints never inherit liver rules."""
    if not isinstance(endpoint, str):
        return None
    return _PROFILE_BY_ALIAS.get(_normalize(endpoint))
