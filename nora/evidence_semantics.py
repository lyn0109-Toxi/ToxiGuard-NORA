"""Transparent source-role routing, never a toxicologist's causal conclusion.

The rules deliberately abstain on ambiguous passages. A protocol, eligibility
threshold or an efficacy IC50 is not a toxicity observation. Original passages
remain available regardless of their routing result.
"""
from __future__ import annotations

import json
import re
from typing import Any
from urllib.parse import urlsplit

SEMANTICS_VERSION = "source-meaning-1.1"
OBSERVATION_KINDS = frozenset({"reported_toxicology", "reported_safety_observation", "clinical_safety_notice"})
NON_RESULT_KINDS = frozenset({"eligibility_criteria", "protocol", "missing_information", "regulatory_reference"})
_ELIGIBILITY = re.compile(r"\b(?:eligibility|exclusion|inclusion)\s*(?:criteria|criterion)?\b|\b(?:excluded|ineligible|eligible)\b|선정\s*[·/및]*\s*제외|제외\s*(?:기준|조건)|선정\s*기준", re.I)
_MISSING = re.compile(r"\b(?:not\s+(?:reported|provided|available|established|determined|measured|acquired)|unavailable|unknown|undetermined|not\s+assessed|no\s+(?:numeric|numerical|quantitative)\s+(?:data|results?|values?))\b|미확(?:인|보)|미제시|미공개|미산출|판단\s*보류|자료\s*부족|산출\s*불가", re.I)
_PLAN = re.compile(r"\b(?:will\s+(?:be\s+)?(?:assess|evaluat|measur|investigat|conduct|test)|planned|proposed|study\s+objective|purpose\s+of\s+(?:the\s+)?study|to\s+(?:assess|evaluate|investigate)\s+(?:the\s+)?(?:safety|toxicity|tolerability))\w*\b|시험\s*계획|수행\s*예정|시험\s*제안|계획된|미실시|미수행|검토할\s*질문", re.I)
_REGULATORY = re.compile(r"\b(?:draft\s+guidance|guidance\s+for\s+industry|regulatory\s+recommendation|ICH\s+[EMS]\d|OECD\s+(?:TG|guideline))\b|규제\s*(?:지침|참고)|가이드라인|규제기관\s*권고", re.I)
_PHARMA = re.compile(r"\b(?:CETP|MTTP|LCAT|PLTP|LDL[ -]?C|HDL[ -]?C|atherogenic\s+index|target\s+(?:potency|inhibition)|enzyme\s+inhibition|binding\s+affinity|antitumou?r|anti[ -]?cancer\s+(?:potency|activity)|therapeutic\s+(?:activity|efficacy))\b|표적\s*약리|약리\s*(?:활성|효능)|약효|효능\s*수치|콜레스테릴에스터\s*전달", re.I)
_TOX_READOUT = re.compile(r"\b(?:cytotoxic|cytotoxicity|cell\s+(?:death|viability)|hepatotoxic|nephrotoxic|hERG|cardiotoxic|genotoxic|mutagenic|mortality|lethality|organ\s+injury|liver\s+injury|renal\s+injury)\b|세포\s*(?:독성|생존|사멸)|간\s*손상|신장\s*손상|유전\s*독성", re.I)
_TOX_METRIC = re.compile(r"\b(?:NOAEL|LOAEL|LD\s*50|LC\s*50|BMDL\d*)\b", re.I)
_OBSERVED = re.compile(r"\b(?:observed|reported|showed|demonstrated|found|caused|produced|induced|increased|decreased|reduced|inhibited|revealed)\b|관찰(?:됐|되었|되|된)|보고(?:됐|되었|되|된|했다|한다|함)|나타났|확인됐|확인되었", re.I)
_NO_EFFECT = re.compile(r"\bno\s+(?:(?:clinically\s+)?(?:meaningful|significant|notable|relevant)\s+)?(?:hERG\s+(?:current\s+)?)?(?:inhibition|effects?|findings?|changes?|mutagenicity|genotoxicity|serious\s+adverse\s+events?|discontinuations?)\b|\b(?:without|did\s+not\s+(?:cause|produce|show))\s+(?:notable|meaningful|significant)?\s*(?:effects?|changes?|inhibition)\b|(?:영향|이상|소견|변화|억제|중단|이상사례).{0,24}(?:없(?:음|었|다)|않았)", re.I)
_SAFETY = re.compile(r"\b(?:safety|adverse|toxicity|toxic|hERG|QTc?|blood\s*pressure|cardiovascular|telemetry|nephro|hepato|liver|renal|kidney|genotox|mutagen|Ames|micronucle|chromosom|neuro|respirat|pulmon|immunotox|reproduct|embryotox|teratogen|carcinogen|irrita|sensiti[sz]|cell\s+viability)\w*\b|DNA\s+damage|심혈관|혈압|원격측정|간독성|신독성|이상사례|안전성|유전독성|신경독성|호흡기독성|면역독성|생식독성|발생독성|발암|자극성|감작성", re.I)
_URL = re.compile(r"https?://[^\s<>\"']+", re.I)
_NCT = re.compile(r"\bNCT\d{8}\b", re.I)
_KOREAN_FUTURE_PLAN = re.compile(r"(?:향후|추후).{0,60}(?:평가|측정|시험|조사)(?:한다|할\s*(?:예정|계획|것))")
_NO_OBSERVED_TOXICITY = re.compile(r"\bno\s+(?:(?:significant|notable|meaningful)\s+)?toxicity\s+(?:(?:was|were|has\s+been|had\s+been)\s+)?(?:observed|reported|detected|found)\b", re.I)
_DOI = re.compile(r"\b10\.\d{4,9}/[-._;()/:A-Z0-9]+", re.I)


def public_url(value: Any) -> str:
    if not isinstance(value, str) or len(value) > 2048:
        return ""
    try:
        parts = urlsplit(value)
        return value if parts.scheme in {"http", "https"} and parts.hostname and not parts.username and not parts.password else ""
    except ValueError:
        return ""


def source_provenance(text: str, *, document_id: str = "", source_url: str = "", source_name: str = "", source_sha256: str = "") -> dict:
    """Recover pointers; mentions never prove independent studies or identity."""
    urls = list(dict.fromkeys(url for raw in _URL.findall(text) if (url := public_url(raw.rstrip(".,;)}]")))))
    explicit = public_url(source_url)
    if explicit and explicit not in urls:
        urls.insert(0, explicit)
    study_id = ""
    registry_protocol = False
    try:
        data = json.loads(text)
        protocol = data.get("protocolSection", {}) if isinstance(data, dict) else {}
        nid = protocol.get("identificationModule", {}).get("nctId", "")
        if isinstance(nid, str) and _NCT.fullmatch(nid):
            study_id = nid.upper()
            registry_protocol = not bool(data.get("resultsSection"))
            explicit = f"https://clinicaltrials.gov/study/{study_id}"
            urls = list(dict.fromkeys([explicit, *urls]))
    except (ValueError, TypeError, AttributeError):
        pass
    if not study_id and explicit:
        parsed = urlsplit(explicit)
        if parsed.hostname in {"clinicaltrials.gov", "www.clinicaltrials.gov"}:
            match = re.fullmatch(r"/study/(NCT\d{8})/?", parsed.path, re.I)
            if match:study_id = match[1].upper()
    mentions = list(dict.fromkeys(x.upper() for x in _NCT.findall(text)))
    # A single URL can be linked, but multiple citations are retained as a set;
    # silently choosing the first would attribute a review to an arbitrary paper.
    pointer = explicit or (urls[0] if len(urls) == 1 else "")
    return {"source_url": pointer, "source_urls": urls, "document_id": document_id,
            "source_name": source_name, "source_sha256": source_sha256,
            "study_id": study_id or None, "study_ids": [study_id] if study_id else [],
            "mentioned_study_ids": mentions, "doi_mentions": list(dict.fromkeys(_DOI.findall(text))),
            "study_identity_status": "registry_identifier" if study_id else "unresolved",
            "registry_protocol_only": registry_protocol, "independent_study_status": "not_established"}


def numeric_role(metric: str, local_text: str) -> str:
    """IC50/EC50 describe potency, not inherently toxic potency."""
    if metric not in {"IC50", "EC50"}:
        return "toxicity"
    # The immediate local binding wins over a nearby discussion of an unrelated
    # toxicity assay. Broad-heading 'Toxicity' is not evidence of toxic potency.
    before = re.split(r"\b(?:IC|EC)\s*50\b", local_text, flags=re.I)[0][-100:]
    p = list(_PHARMA.finditer(before))
    t = list(_TOX_READOUT.finditer(before))
    if p or t:
        return "pharmacology" if p and (not t or p[-1].start() > t[-1].start()) else "toxicity"
    if _TOX_READOUT.search(local_text):
        return "toxicity"
    if _PHARMA.search(local_text):
        return "pharmacology"
    return "unresolved"


def classify_passage(text: str, *, heading: str = "", evidence_type: str = "", protocol_only: bool = False) -> dict:
    """A conservative routing decision; not a causal or reviewed assertion."""
    no_effect = bool(_NO_EFFECT.search(text) or _NO_OBSERVED_TOXICITY.search(text))
    if _ELIGIBILITY.search(text):
        kind = "eligibility_criteria"
    elif protocol_only:
        kind = "protocol"
    elif _MISSING.search(text):
        kind = "missing_information"
    elif _PLAN.search(text) or _KOREAN_FUTURE_PLAN.search(text):
        kind = "protocol"
    elif _REGULATORY.search(text):
        kind = "regulatory_reference"
    elif evidence_type == "clinical_label":
        kind = "clinical_safety_notice"
    elif _PHARMA.search(text) and not _SAFETY.search(text):
        kind = "pharmacology"
    elif _TOX_METRIC.search(text) and re.search(r"\d", text):
        kind = "reported_toxicology"
    elif _SAFETY.search(text) and (no_effect or _OBSERVED.search(text)):
        kind = "reported_safety_observation"
    elif _PHARMA.search(text):
        kind = "pharmacology"
    else:
        kind = "unclassified"
    interpretation = None
    if kind in OBSERVATION_KINDS:
        interpretation = "author_reported_no_effect" if no_effect else "source_observation"
    return {"kind": kind, "interpretation": interpretation,
            "is_observation": kind in OBSERVATION_KINDS,
            "meaning_review_status": "rule_routed_not_expert_reviewed",
            "source_context_warning": "Reported within its source scope; no finding is a product safety confirmation." if kind in OBSERVATION_KINDS else "Context retained; not an observed toxicity result.",
            "semantics_version": SEMANTICS_VERSION}


def semantic_units(text: str, *, heading: str = "", evidence_type: str = "", protocol_only: bool = False) -> list[dict]:
    """Bounded sentence/line routing, preserving whole original source elsewhere."""
    from .compound_lookup import endpoint_tags
    parts = [s.strip(" \t\r\n-*") for s in re.split(r"\n+|(?<=[.!?])\s+(?=[A-Z가-힣])|;\s+", text) if s.strip()]
    units = []
    for part in parts[:160]:
        role = classify_passage(part, heading=heading, evidence_type=evidence_type, protocol_only=protocol_only)
        units.append({"text": part, **role, "endpoint_keys": list(endpoint_tags("", part)),
                      "numeric_role": "pharmacology" if role["kind"] == "pharmacology" else "toxicity" if role["kind"] in OBSERVATION_KINDS else "unresolved"})
    return units
