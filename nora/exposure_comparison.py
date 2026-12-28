"""Conditional concentration arithmetic, not a safety margin or dose decision.

Only explicit, source-excerpt-supported unbound concentration point estimates
are comparable. The service checks input consistency, not scientific validity
or the authenticity of a supplied source. It never changes an NTR assessment.
"""
from __future__ import annotations

from copy import deepcopy
from decimal import Decimal, InvalidOperation, localcontext
from hashlib import sha256
import json
import math
import re
from typing import Any

SCHEMA = "ntr-conditional-concentration-ratio-1"
CALCULATION_POLICY = "ntr-unbound-analyte-required-1"
METRICS = ("BMC", "BMC10", "BMC20", "BMC50", "IC10", "IC20", "IC50", "EC10", "EC20", "EC50", "LC10", "LC50", "TC50")
READOUTS = {
    "liver": ("hepatocyte_injury", "hepatocyte_function"),
    "kidney": ("renal_cell_injury", "renal_function"),
    "cardiac": ("cardiac_ion_current", "cardiomyocyte_function", "vascular_function"),
    "neural": ("neuronal_injury", "neuronal_function"),
    "respiratory": ("airway_injury", "airway_function"),
    "immune": ("immune_injury", "immune_function"),
    "genetic": ("mutation_or_chromosome_damage",),
    "reproductive": ("developmental_or_reproductive_effect",),
    "carcinogenic": ("carcinogenic_mechanistic_response",),
    "local_tolerance": ("local_tissue_injury",),
    "general_toxicity": ("cell_injury_response",),
}
READOUT_LABELS = {
    "hepatocyte_injury": ("간세포 손상", "Hepatocyte injury"),
    "hepatocyte_function": ("간세포 기능 변화", "Hepatocyte function"),
    "renal_cell_injury": ("신장세포 손상", "Renal-cell injury"),
    "renal_function": ("신장 기능 변화", "Renal function"),
    "cardiac_ion_current": ("심장 이온채널 전류", "Cardiac ion current"),
    "cardiomyocyte_function": ("심근세포 기능 변화", "Cardiomyocyte function"),
    "vascular_function": ("혈관 기능 변화", "Vascular function"),
    "neuronal_injury": ("신경세포 손상", "Neuronal injury"),
    "neuronal_function": ("신경 기능 변화", "Neuronal function"),
    "airway_injury": ("기도·폐 세포 손상", "Airway/lung cell injury"),
    "airway_function": ("기도·폐 기능 변화", "Airway/lung function"),
    "immune_injury": ("면역세포 손상", "Immune-cell injury"),
    "immune_function": ("면역 기능 변화", "Immune function"),
    "mutation_or_chromosome_damage": ("돌연변이·염색체 손상", "Mutation/chromosomal damage"),
    "developmental_or_reproductive_effect": ("발달·생식 관련 반응", "Developmental/reproductive effect"),
    "carcinogenic_mechanistic_response": ("발암 관련 기전 반응", "Carcinogenic mechanistic response"),
    "local_tissue_injury": ("국소 조직 손상", "Local-tissue injury"),
    "cell_injury_response": ("일반 세포 손상 반응", "Cell-injury response"),
}
UNITS = {"nM": ("molar", Decimal(1), "nM"), "uM": ("molar", Decimal(1000), "nM"),
         "mM": ("molar", Decimal(1000000), "nM"), "ng/mL": ("mass", Decimal(1), "ng/mL"),
         "ug/mL": ("mass", Decimal(1000), "ng/mL"), "mg/L": ("mass", Decimal(1000), "ng/mL")}
_NUMBER = r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?"
_SOURCE_VALUE = re.compile(rf"(?P<value>{_NUMBER})\s*(?P<unit>ng\s*/\s*m[Ll]|[uµμ]g\s*/\s*m[Ll]|mg\s*/\s*[Ll]|[nuµμm]M)(?![A-Za-z/])")
_PLACEHOLDER = re.compile(r"^(?:unknown|unspecified|n/?a|none|null|미확인|미입력|불명확|미제공)$", re.I)
_PHARMACOLOGY = re.compile(r"(?<![a-z0-9])CETP(?![a-z0-9])|콜레스테릴|cholesteryl|\b(?:LDL|HDL)(?:-C)?\b|표적\s*약리|target\s*(?:potency|pharmacology)|atherogenic\s*index", re.I)
_NON_RESULT = re.compile(r"eligibility|exclusion\s*criteria|선정\s*기준|제외\s*기준|예정\s*시험|planned\s+(?:assay|study)|미측정|not\s+(?:measured|reported|available)", re.I)
_FREE = re.compile(r"unbound|\bfree\b|유리\s*(?:농도|Cmax|최고|약물)|비결합", re.I)

CAVEATS_KO = [
    "조건부 농도비 = 입력한 시험 반응 유리농도 / 입력한 사람 유리 Cmax. 안전역·안전용량·독성 발생확률이 아닙니다.",
    "양쪽에 같은 분석 대상을 입력해도 물질 동일성이 독립 검증되는 것은 아닙니다. 각 출처에서 분석 대상과 형태를 확인하세요.",
    "출처 발췌와 숫자의 일관성만 확인합니다. 원자료의 진위, 시험 타당성, 보정·불확실성 및 전문가 승인을 독립 검증하지 않습니다.",
    "시험계·기간·대사체·조직 내 노출·집단 차이는 이 비율로 해결되지 않습니다. 분류·보편적 합격선·규제 수용을 제시하지 않습니다.",
    "R0-R5, 근거 승인과 프로젝트 입력값을 자동 변경하지 않습니다. NOAEL 및 용량 단위와 농도 단위를 서로 바꾸지 않습니다.",
]
CAVEATS_EN = [
    "Conditional concentration ratio = supplied unbound assay-response concentration / supplied human unbound Cmax. It is not a safety margin, safe dose or toxicity probability.",
    "Matching analyte entries do not independently establish chemical identity. Review the analyte and form in both sources.",
    "Only excerpt-number consistency is checked. Source authenticity, assay validity, calibration/uncertainty and expert approval are not independently verified.",
    "Differences in system, duration, metabolites, tissue exposure and population remain. No risk category, universal cutoff or regulatory acceptance is supplied.",
    "No automatic changes to R0-R5, evidence approval or project inputs. NOAEL/dose units are not converted into concentration units.",
]


def _unit(value: Any) -> str:
    value=re.sub(r"\s+", "", str(value)).replace("µ", "u").replace("μ", "u")
    return {"ng/ml":"ng/mL","ug/ml":"ug/mL","mg/l":"mg/L"}.get(value,value)


def _decimal(value: Any) -> Decimal | None:
    if isinstance(value, bool) or not isinstance(value, (str, int, float)):
        return None
    s = str(value).strip()
    if len(s) > 80 or re.fullmatch(_NUMBER, s) is None:
        return None
    try:
        d = Decimal(s)
        f = float(d)
        return d if d.is_finite() and d > 0 and math.isfinite(f) and f > 0 else None
    except (InvalidOperation, OverflowError, ValueError):
        return None


def _provided(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip()) and _PLACEHOLDER.fullmatch(value.strip()) is None


def _supported_excerpt(row: dict, value: Decimal, unit: str, *, assay: bool) -> bool:
    """Match an exact point concentration in the supplied original excerpt.

    This is not semantic/biological validation. Bounds and approximate figures
    need separate analyses and are rejected rather than coerced to point data.
    """
    excerpt = row["source_excerpt"]
    if _NON_RESULT.search(excerpt):
        return False
    if not _FREE.search(excerpt) or not isinstance(row.get("metric"),str):
        return False
    family, scale, _ = UNITS[unit]
    with localcontext() as ctx:
        ctx.prec = 36
        wanted = value * scale
        for match in _SOURCE_VALUE.finditer(excerpt):
            candidate = _decimal(match.group("value")); cu = _unit(match.group("unit"))
            if candidate is None or cu not in UNITS or UNITS[cu][0] != family or candidate*UNITS[cu][1] != wanted:
                continue
            prior = excerpt[max(0,match.start()-35):match.start()]
            if re.search(r"(?:[<>]=?|[≤≥~≈])\s*$|(?:about|approximately|up\s+to|at\s+(?:least|most)|less\s+than|greater\s+than|최대|약)\s*$", prior, re.I):
                continue
            if re.match(r"\s*(?:이상|이하|초과|미만)",excerpt[match.end():]):
                continue
            # Do not adopt a number from a different pharmacological target.
            # A metric or free-fraction word elsewhere in a paragraph cannot
            # authorize a control concentration or another endpoint's number.
            # Require the metric, unbound basis and point in one clause.
            boundaries=list(re.finditer(r"[;\n]|[.!?](?=\s)",excerpt))
            start=max([b.end() for b in boundaries if b.end()<=match.start()] or [0])
            end=min([b.start() for b in boundaries if b.start()>=match.end()] or [len(excerpt)])
            sentence = excerpt[start:end]
            points=set()
            for other in _SOURCE_VALUE.finditer(sentence):
                ov=_decimal(other.group('value'));ou=_unit(other.group('unit'))
                if ov is not None and ou in UNITS:
                    points.add((UNITS[ou][0],ov*UNITS[ou][1]))
            if len(points)!=1:
                # Several distinct concentrations in one clause need manual
                # binding. Do not guess which one belongs to the metric.
                continue
            if re.search(r"\b(?:total|nominal)\b|총\s*농도|명목\s*농도",sentence,re.I):
                continue
            if assay and _PHARMACOLOGY.search(sentence):
                continue
            metric = row.get("metric", "")
            if not _FREE.search(sentence) or not re.search(r"(?<![A-Za-z0-9])"+re.escape(metric)+r"(?![A-Za-z0-9])", sentence, re.I):
                continue
            return True
    return False


def compare_exposure_concentrations(payload: Any) -> dict:
    """Return a bounded JSON-safe report; invalid inputs never yield a ratio."""
    issues: list[dict] = []
    def issue(code, ko, en):issues.append({"code":code,"message_ko":ko,"message_en":en})
    # Limit both JSON depth/size and nonstandard numeric values before copying.
    try:
        if not isinstance(payload, dict):raise ValueError()
        encoded = json.dumps(payload, ensure_ascii=False, allow_nan=False, sort_keys=True)
        if len(encoded.encode("utf-8")) > 32000:raise ValueError()
        context = json.loads(encoded)
    except (ValueError, TypeError, OverflowError, RecursionError, UnicodeError):
        context = {}
        issue("invalid_payload", "입력 형식·크기 또는 숫자가 올바르지 않습니다.", "Invalid input format, size or numeric value.")
    endpoint = context.get("endpoint_key")
    if not isinstance(endpoint,str):endpoint=None
    if endpoint not in READOUTS:
        issue("toxicity_endpoint_required", "지원하는 독성 영역을 선택해야 합니다. 노출 영역 자체는 독성 readout이 아닙니다.", "A supported toxicity endpoint is required; exposure itself is not a toxicity readout.")
    assay, human = context.get("assay"), context.get("human")
    if not isinstance(assay, dict) or not isinstance(human, dict):
        issue("two_contexts_required", "시험 반응과 사람 노출의 두 입력·출처가 필요합니다.", "Assay response and human exposure inputs and sources are required.")
        assay, human = {}, {}
    if (not _provided(assay.get("analyte")) or not _provided(human.get("analyte"))
            or assay.get("analyte") != human.get("analyte")):
        issue("analyte_mismatch", "시험과 사람 노출의 분석 대상을 각각 입력하고 일치 여부를 확인해야 합니다.",
              "Enter matching analytes for the assay and human exposure and verify both sources.")
    for label, row in [("assay", assay),("human", human)]:
        required = ["source_reference","source_location","source_excerpt"] + (["readout","system","duration","unbound_basis_reference"] if label=="assay" else ["population","regimen","unbound_basis_reference"])
        for field in required:
            if not _provided(row.get(field)):
                issue(f"{label}_{field}_required", f"{label}: {field}의 확인 가능한 내용이 필요합니다.", f"{label}: {field} must be provided.")
        for field,value in row.items():
            if isinstance(value,str) and len(value)>4000:
                issue("field_too_long", "개별 입력은 4,000자 이하로 제한합니다.", "Individual fields are limited to 4,000 characters.")
    if assay.get("endpoint_key") != endpoint or assay.get("readout_id") not in READOUTS.get(endpoint, ()):
        issue("readout_endpoint_mismatch", "선택한 장기와 시험 readout이 일치해야 합니다.", "The assay readout must match the selected endpoint.")
    if assay.get("numeric_role") != "toxicity_response" or _PHARMACOLOGY.search(str(assay.get("readout", ""))):
        issue("pharmacology_not_toxicity", "표적 약리·효능 수치는 독성 관련 반응 농도로 사용할 수 없습니다.", "Target pharmacology or efficacy values cannot be used as toxicity-response concentrations.")
    if assay.get("metric") not in METRICS:
        issue("unsupported_assay_metric", "확인된 BMC·ICx 등 반응 농도가 필요합니다. NOAEL·용량은 이 계산에서 지원하지 않습니다.", "A supported response-concentration metric is required; NOAEL/dose values are not supported.")
    if human.get("metric") != "Cmax" or human.get("species") != "human":
        issue("human_cmax_required", "사람의 유리 Cmax가 필요합니다. AUC·동물 노출은 대입하지 않습니다.", "Human unbound Cmax is required; do not substitute AUC or animal exposure.")
    for label,row in [("assay",assay),("human",human)]:
        if row.get("concentration_basis") not in ("unbound_measured","unbound_reported"):
            issue(f"{label}_unbound_required", "총·명목 농도와 유리농도를 섞지 않습니다. 유리농도 기준이 필요합니다.", "Do not mix total/nominal and unbound concentrations; an unbound basis is required.")
        if row.get("qualifier") != "exact_point":
            issue(f"{label}_point_estimate_required", "이 계산은 출처에 명시된 점 추정치만 지원합니다. 부등호·범위·근사값은 별도 해석이 필요합니다.", "Only explicit point estimates are supported; bounds, ranges and approximations need separate interpretation.")
    values = {name:_decimal(row.get("value")) for name,row in [("assay",assay),("human",human)]}
    units = {name:_unit(row.get("unit","")) for name,row in [("assay",assay),("human",human)]}
    for name in values:
        if values[name] is None:issue(f"{name}_positive_finite_required", "두 농도는 0보다 큰 유한한 값이어야 합니다.", "Both concentrations must be positive, finite values.")
        if units[name] not in UNITS:issue(f"{name}_unsupported_unit", "지원하는 농도 단위만 사용합니다. mg/kg 등 용량 단위는 사용할 수 없습니다.", "Use supported concentration units; dose units such as mg/kg are not supported.")
    normalized={};ratio=None
    if all(values[n] is not None and units[n] in UNITS for n in values):
        if UNITS[units['assay']][0] != UNITS[units['human']][0]:
            issue("unit_family_mismatch", "질량농도와 몰농도는 변환하지 않습니다. 같은 단위 계열의 출처값이 필요합니다.", "Mass and molar concentrations are not interconverted; source values in the same family are required.")
        for name,row in [("assay",assay),("human",human)]:
            if all(_provided(row.get(f)) for f in ["source_excerpt","source_reference","source_location"]):
                if not _supported_excerpt(row, values[name], units[name], assay=name=='assay'):
                    issue(f"{name}_source_value_not_supported", "원문 발췌의 지표·유리 기준·값·단위를 확인하십시오. 약리·선정조건·미보고·부등호 값은 대입하지 않습니다.", "Check excerpt metric, unbound basis, value and unit. Pharmacology, eligibility, missing data and bounded values cannot be substituted.")
        if not issues:
            try:
                with localcontext() as ctx:
                    ctx.prec=36
                    norm={n:values[n]*UNITS[units[n]][1] for n in values}
                    r=norm['assay']/norm['human']
                    if not all(math.isfinite(float(v)) and float(v)>0 for v in [*norm.values(),r]):raise ValueError()
                    ratio=float(r)
                    normalized={n:{"value":str(norm[n]),"unit":UNITS[units[n]][2]} for n in norm}
            except (ArithmeticError, OverflowError, ValueError):
                issue("unrepresentable_ratio", "이 숫자 범위의 비율을 안전하게 표현할 수 없어 계산을 보류했습니다.", "The numeric range cannot be represented reliably; calculation deferred.")
    return {"schema_version":SCHEMA,"calculation_policy_version":CALCULATION_POLICY,
            "status":"blocked" if issues else "calculated_conditional",
            "ratio":ratio if not issues else None,"ratio_label_ko":"조건부 농도비","ratio_label_en":"Conditional concentration ratio",
            "normalized":normalized if not issues else {},"issues":issues,"input_context":deepcopy(context),
            "input_sha256":sha256(json.dumps(context,ensure_ascii=False,sort_keys=True,allow_nan=False).encode()).hexdigest(),
            "source_verification":"user_supplied_excerpt_checked_not_independently_verified",
            "caveats_ko":CAVEATS_KO[:],"caveats_en":CAVEATS_EN[:],"assessment_inputs_changed":False,
            "evidence_role_changed":False,"safety_decision":None}


def exposure_comparison_json(report: dict) -> bytes:
    if not isinstance(report,dict) or report.get("schema_version") != SCHEMA:
        raise ValueError("Invalid exposure comparison report.")
    return json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False).encode('utf-8')


