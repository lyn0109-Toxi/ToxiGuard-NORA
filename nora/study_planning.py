"""Context-dependent review proposals, never a mandatory test battery or waiver."""
from __future__ import annotations

from typing import Any
import re

from .endpoint_profiles import PROFILE_BY_KEY

M3 = "https://www.fda.gov/regulatory-information/search-fda-guidance-documents/m3r2-nonclinical-safety-studies-conduct-human-clinical-trials-and-marketing-authorization"
NAMS = "https://www.fda.gov/drugs/science-and-research-drugs/cder-streamlined-nonclinical-studies-and-acceptable-new-approach-methodologies-nams"
_OPTIONS = {
    "liver": ("간세포·담즙수송 / 반복노출", "Hepatocytes / bile transport / repeat exposure"),
    "kidney": ("세뇨관·사구체 기능 / 신장 노출", "Tubular / glomerular function and renal exposure"),
    "cardiac": ("hERG·심근 전기생리 / 심혈관 기능", "hERG / cardiomyocyte electrophysiology / cardiovascular function"),
    "neural": ("중추신경 기능 / 신경세포 네트워크", "CNS function / neuronal networks"),
    "respiratory": ("호흡 기능 / 기도·폐 장벽", "Respiratory function / airway and lung barrier"),
    "immune": ("면역기능·사이토카인 / 표적 관련성", "Immune function / cytokines / target relevance"),
    "genetic": ("유전자변이·염색체 손상 / 대사 활성", "Gene mutation / chromosomal damage / metabolic activation"),
    "reproductive": ("생식·배태자발달 / 노출 시기", "Fertility / embryo-fetal development / exposure window"),
    "carcinogenic": ("발암성 기전·만성노출 근거 통합", "Carcinogenic mechanism / chronic exposure weight of evidence"),
    "local_tolerance": ("투여부위·피부·안구 자극 / 제형", "Administration site / skin / eye irritation and formulation"),
    "general_toxicity": ("반복투여·회복 / 임상병리·조직병리", "Repeat-dose / recovery / clinical pathology / histopathology"),
    "exposure": ("ADME·PK/TK / 실제 노출량", "ADME / PK-TK / measured exposure"),
}
_UNKNOWN = {"", "미확인", "불명확", "미입력", "unknown", "unspecified"}


def study_context(inp: Any) -> dict[str, str]:
    return {"modality": inp.product.modality, "route": inp.product.route,
            "stage": inp.context_of_use.development_stage,
            "duration": inp.product.treatment_duration}


def missing_study_context(inp: Any) -> list[str]:
    return [key for key, value in study_context(inp).items()
            if str(value).strip().lower() in _UNKNOWN]


def build_study_plan(inp: Any, findings: list[dict] = ()) -> list[dict]:
    """Draft questions for all domains; discovery mentions never prove a hazard.

    NAM readouts are examples for fit-for-purpose review, not evidence that a
    standalone assay replaces an integrated regulatory study.
    """
    missing = missing_study_context(inp)
    context = study_context(inp)
    modality = context["modality"].lower()
    small = any(word in modality for word in ("저분자", "small molecule"))
    biologic = any(word in modality for word in ("항체", "바이오", "antibody", "mab", "biologic"))
    local = any(word in context["route"].lower() for word in ("피부", "점안", "국소", "dermal", "ocular", "topical", "흡입", "inhal"))
    stage = re.sub(r"(?:pre|non)[ -]?clinical|비임상", "", context["stage"].lower())
    clinical = bool(re.search(r"\b(?:clinical|ind|fih|human)\b|임상|사람", stage))
    core = {"general_toxicity", "exposure"}
    if small and clinical:
        core |= {"cardiac", "neural", "respiratory", "genetic"}
    if biologic:
        core |= {"immune"}
    if local:
        core |= {"local_tolerance"}
    items = []
    for key in PROFILE_BY_KEY:
        mentions = sum(key in f.get("endpoint_keys", []) for f in findings)
        if missing:
            status = "context_needed"
            ko, en = "제품·경로·단계·기간을 먼저 확인", "Confirm product, route, stage and duration first"
        elif key in core:
            status = "review_first"
            ko, en = "입력한 개발 맥락에 따라 우선 설계 검토", "Prioritize design review for the entered development context"
        else:
            status = "data_review"
            ko, en = "기전·투여기간·대상집단·기존 자료에 따라 검토", "Review against mechanism, duration, population and existing evidence"
        if biologic:
            ko += " · 표적·시험종 관련성 확인"
            en += " · confirm target and species relevance"
        if mentions:
            ko += f" · 원문 {mentions}건 연결"
            en += f" · {mentions} linked source passage(s)"
        title_ko, title_en = _OPTIONS[key]
        items.append({"endpoint_key": key, "title_ko": title_ko, "title_en": title_en,
                      "status": status, "reason_ko": ko, "reason_en": en,
                      "reference_urls": [M3, NAMS], "draft": True,
                      "missing_context": list(missing)})
    return items
