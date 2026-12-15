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

_PRIOR_TESTS = {
    "herg": (r"(?<![a-z0-9])herg(?![a-z0-9])|kv11\.1", "hERG 전기생리", "hERG electrophysiology",
             "cardiac", "농도별 전류·실제 농도·대조군·반복수·분석 불확실성과 사람 노출을 확인",
             "Review concentration-current data, measured concentration, controls, replicates, uncertainty and human exposure"),
    "blood_pressure": (r"blood[- ]?pressure|혈압", "혈압 관련 평가", "Blood-pressure assessment",
             "cardiac", "실제 혈압값·시험종·용량·기간·대조군·동시 PK와 임상 적용범위를 확인",
             "Review measured blood pressure, species, doses, duration, controls, concurrent PK and clinical relevance"),
    "telemetry": (r"(?<![a-z0-9])telemetry(?![a-z0-9])|원격측정", "심혈관 원격측정", "Cardiovascular telemetry",
             "cardiac", "ECG/QTc·혈압·심박·시험종·N·용량·기간·동시 노출·분석계획의 원자료를 확인",
             "Review ECG/QTc, blood pressure, heart rate, species, N, doses, duration, concurrent exposure and analysis plan"),
}

_DESIGNS = {
    "liver": ("반복노출과 관련 인체 대사체가 간 기능·손상에 미치는 잔여 질문은 무엇인가?", "What liver-function or injury questions remain for repeated exposure and relevant human metabolites?",
              ["대사능 있는 사람 간 모델의 기능·손상 readout", "관련 노출의 농도반응·반복노출·회복"],
              ["Function and injury readouts in metabolically competent human liver models", "Concentration response, repeat exposure and recovery at relevant exposures"]),
    "kidney": ("신장 배설·축적·수송체 또는 관찰 신호가 추가 신장 평가를 정당화하는가?", "Do renal elimination, accumulation, transporters or observed signals justify additional renal evaluation?",
               ["필요시 세뇨관·사구체 기능과 실제 세포 노출", "손상·수송·회복의 관련 readout"],
               ["Tubular/glomerular function and measured cellular exposure when indicated", "Relevant injury, transport and recovery readouts"]),
    "cardiac": ("기존 전기생리·혈압·심혈관 자료가 예정 사람 노출의 잔여 위험을 충분히 설명하는가?", "Do existing electrophysiology, blood-pressure and cardiovascular data address residual risk at planned human exposures?",
                ["기존 hERG·ECG/QTc·혈압·원격측정의 품질과 노출 범위", "미해결 질문이 있을 때 적격한 사람 심근세포·기능 평가"],
                ["Quality and exposure coverage of existing hERG, ECG/QTc, blood-pressure and telemetry data", "Qualified human cardiomyocyte or functional evaluations only for unresolved questions"]),
    "exposure": ("총·유리 노출과 대사체·기존 DDI 자료가 현재 투여조건을 어디까지 설명하는가?", "How well do total/unbound exposure, metabolites and existing DDI data cover the current dosing context?",
                 ["단백결합·안정성·흡착과 실제 농도 확인", "필요시 잔여 CYP·수송체·대사체 질문"],
                 ["Protein binding, stability, adsorption and measured concentrations", "Residual CYP, transporter or metabolite questions when indicated"]),
    "genetic": ("기존 유전독성 패키지와 양성·불확실 결과의 후속 해석이 갖춰져 있는가?", "Are the existing genotoxicity package and follow-up interpretations of positive/uncertain findings adequate?",
                ["기존 유전자변이·염색체 손상 자료의 유효성과 대사 활성", "미해결 질문에 맞는 후속 평가; QSAR만으로 NME 음성 확정 금지"],
                ["Validity and metabolic activation of existing mutation/chromosomal-damage data", "Question-specific follow-up; QSAR alone does not establish a negative NME result"]),
}


def build_existing_study_audit(findings: list[dict] = ()) -> list[dict]:
    """Find reported prior tests, not mere method names in a protocol.

    Units are annotated by the source semantics layer. Keywords only identify
    which full report to request; they never certify validity, negativity or
    sufficient exposure. One source's repeated passages are grouped per test.
    """
    audits = {}
    for finding in findings:
        if not isinstance(finding, dict):
            continue
        units = finding.get("observation_units", [])
        if not units and finding.get("passage_kind") in {"reported_toxicology", "reported_safety_observation"}:
            units = [{"text": finding.get("text", ""), "kind": finding["passage_kind"]}]
        if not isinstance(units, list):
            continue
        for unit in units:
            if not isinstance(unit, dict) or unit.get("kind") not in {"reported_toxicology", "reported_safety_observation"}:
                continue
            text = str(unit.get("text", ""))[:20000]
            for test, (pattern, ko, en, endpoint, request_ko, request_en) in _PRIOR_TESTS.items():
                if not re.search(pattern, text, re.I):
                    continue
                source = str(finding.get("document_id") or finding.get("source_url") or finding.get("finding_id") or "unlinked")
                marker = (test, source)
                entry = audits.setdefault(marker, {"test_key": test, "endpoint_key": endpoint,
                    "title_ko": ko, "title_en": en, "status": "reported_details_needed",
                    "finding_ids": [], "source_url": finding.get("source_url", ""),
                    "source_name": finding.get("source_name", ""), "source_locations": [],
                    "request_ko": request_ko, "request_en": request_en,
                    "next_action_ko": "기존 전체 보고서·노출 범위를 먼저 감사하고, 남은 질문에만 추가 시험 검토",
                    "next_action_en": "Audit the existing full report and exposure coverage first; consider new tests only for residual questions",
                    "evidence_sufficient": None, "new_test_required": None})
                for key, value in [("finding_ids", finding.get("finding_id", "")),
                                   ("source_locations", finding.get("source_location", ""))]:
                    if value and value not in entry[key]:
                        entry[key].append(value)
    return list(audits.values())


def study_context(inp: Any) -> dict[str, str]:
    return {"modality": inp.product.modality, "route": inp.product.route,
            "stage": inp.context_of_use.development_stage,
            "duration": inp.product.treatment_duration}


def missing_study_context(inp: Any) -> list[str]:
    from .assessment_readiness import is_known_value
    return [key for key, value in study_context(inp).items() if not is_known_value(value)]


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
    existing = build_existing_study_audit(findings)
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
            ko += f" · 근거 문장 {mentions}건 연결(독립 연구 수 아님)"
            en += f" · {mentions} linked evidence statement(s), not independent studies"
        prior = [entry for entry in existing if entry["endpoint_key"] == key]
        if prior:
            ko += " · 기존 시험 전체 보고서·노출 확인 우선"
            en += " · audit existing full reports and exposure coverage first"
        title_ko, title_en = _OPTIONS[key]
        design = _DESIGNS.get(key, (
            "현재 개발단계·투여기간·대상집단의 미해결 독성질문은 무엇인가?",
            "What toxicological questions remain for the development stage, duration and target population?",
            [title_ko + "의 기존 자료·관련 기능·손상 결과"],
            ["Existing data and relevant function/injury results for " + title_en]))
        items.append({"endpoint_key": key, "title_ko": title_ko, "title_en": title_en,
                      "status": status, "reason_ko": ko, "reason_en": en,
                      "reference_urls": [M3, NAMS], "draft": True,
                      "missing_context": list(missing), "question_ko": design[0], "question_en": design[1],
                      "existing_evidence_audit": prior,
                      "next_action_type": "audit_existing_studies" if prior else "define_context" if missing else "conditional_gap_review",
                      "next_action_ko": "기존 보고서·노출 범위를 확인한 뒤 잔여 질문만 보완" if prior else "먼저 투여조건·기존 근거를 확인하고 필요한 시험만 선정",
                      "next_action_en": "Audit existing reports and exposure coverage before filling residual gaps" if prior else "Confirm dosing context and existing evidence, then select only necessary tests",
                      "readouts_ko": design[2], "readouts_en": design[3],
                      "controls_ko": ["시험계에 적합한 양성·음성·vehicle 대조와 품질 기준", "독립 실험·donor·배치를 구분한 반복과 분석계획"],
                      "controls_en": ["Assay-appropriate positive, negative and vehicle controls and quality criteria", "Independent experiments, donors/batches and a prespecified analysis plan"],
                      "exposure_condition_ko": "확인된 사람 노출·시험계의 실제 유리농도·기간·관련 대사체에 맞춰 설계. 미확인 시 농도·안전배수 산출 보류.",
                      "exposure_condition_en": "Design against verified human exposure, measured unbound assay concentrations, duration and relevant metabolites. Defer concentrations/margins if unknown.",
                      "decision_criteria_ko": "QC 실패는 시험 무효. 재현 신호 또는 노출·방법 공백은 추가 확인. 유효한 음성도 시험한 조건의 한정 근거이며 전체 시험 면제를 뜻하지 않음.",
                      "decision_criteria_en": "QC failure invalidates the run. Reproducible signals or method/exposure gaps require follow-up. A valid negative remains limited to tested conditions, not a whole-program waiver.",
                      "new_experiments_performed": False})
    return items
