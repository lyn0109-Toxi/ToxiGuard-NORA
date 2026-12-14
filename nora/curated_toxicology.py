"""Dated primary-reference transcriptions, separate from automated PubChem data.

The registry supplements only an exact, already-resolved chemical CID. Numeric
rows are individual table-cell transcriptions, not predicted values or a global
NOAEL. Clinical-label paraphrases are explicitly separate from animal studies.
No registry row approves NAM evidence or changes an assurance input.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from hashlib import sha256
import json
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .compound_lookup import ToxicityFinding

CURATION_VERSION = "tacrolimus-primary-references-2026-12-13.v1"
MAX_CURATED_FINDINGS = 12
TACROLIMUS_CID = 445643

ICH_URL = "https://database.ich.org/sites/default/files/S5-R3_Step4_Guideline_2020_0218.pdf#page=100"
HC_URL = "https://pdf.hres.ca/dpd_pm/00084007.PDF#page=64"
LABEL_URL = "https://dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?setid=875f4962-557e-4e12-ad7b-cb5fb6f2a65f"
ICH_SHA256 = "6ce8ae0c6b3dcee69b396409f15c82590488568f4ea59dd4e43041628feb43ed"
HC_SHA256 = "a1c14f03fbbe4978f012b0adcb4e16776fee03035ca74c55d2fa841b1786bf16"


@dataclass(frozen=True)
class _ReferenceRow:
    key: str
    endpoint_keys: tuple[str, ...]
    evidence_type: str
    text: str
    study_context: str
    source_name: str
    source_url: str
    source_location: str
    source_form: str
    identity_scope: str
    display_text_ko: str
    display_text_en: str
    source_sha256: str = ""
    value_name: str = ""


def _clinical(key: str, endpoint: str, section: str, ko: str, en: str) -> _ReferenceRow:
    return _ReferenceRow(
        key=key, endpoint_keys=(endpoint,), evidence_type="clinical_label",
        text="Curated paraphrase of clinical labeling: " + en,
        study_context="Clinical warning; not an animal study or measured NAM result.",
        source_name="DailyMed · TACROLIMUS capsule label (updated 2026-06-04, SPL version 4)",
        source_url=LABEL_URL, source_location=f"Clinical label, section {section}; updated 2026-06-04, SPL version 4",
        source_form="Oral capsules; monohydrate drug substance; strength expressed as anhydrous tacrolimus equivalents (section 11)",
        identity_scope="clinical_active_moiety_warning", display_text_ko=ko, display_text_en=en,
    )


def _ich(species: str, metric: str, value: str, gd: str) -> _ReferenceRow:
    species_ko = {"rat": "랫드", "rabbit": "토끼"}[species]
    return _ReferenceRow(
        key=f"ICH-TAC-{species}-{metric}", endpoint_keys=("reproductive",), evidence_type="official_nonclinical_table",
        text=f"Structured transcription of the cited table cell. {metric} = {value} mg/kg.",
        study_context=f"Species: {species}; route: oral; gestational window: {gd}; study domain: embryo-fetal development.",
        source_name="ICH S5(R3) · Annex 2 Tacrolimus reference-compound table (Step 4, 2020-02-18)",
        source_url=ICH_URL, source_location=f"Printed page 100 / PDF page 100; TACROLIMUS CAS 104987-11-3; {species} {metric} dose column",
        source_form="Tacrolimus, CAS 104987-11-3 as printed; hydration state not separately stated",
        identity_scope="parent_reference", display_text_ko=f"발생독성 표 · {species_ko} 경구 {gd} · {metric} {value} mg/kg",
        display_text_en=f"Developmental-toxicity table · {species}, oral, {gd} · {metric} {value} mg/kg",
        source_sha256=ICH_SHA256, value_name=metric,
    )


def _hc(weeks: int, value: str, group_size: str) -> _ReferenceRow:
    return _ReferenceRow(
        key=f"HC-TAC-rat-NOAEL-{weeks}wk", endpoint_keys=("general_toxicity",), evidence_type="official_nonclinical_table",
        text=f"Structured transcription of the cited table cell. NOAEL = {value} mg/kg/day.",
        study_context=f"Species: rat; strain: Crl:CD(SD)BR; route: oral gavage; duration: {weeks} weeks; group size: {group_size} per sex.",
        source_name="Health Canada-hosted Sandoz Tacrolimus XR Product Monograph (authorized 2026-03-24; control 305779)",
        source_url=HC_URL, source_location=f"Printed page 64 / PDF page 64; Table 28; rat Crl:CD(SD)BR, gavage, {weeks}-week row; NOAEL column",
        source_form="Tacrolimus in Table 28; monograph drug substance is monohydrate (page 48); study hydration and dose basis not separately stated",
        identity_scope="active_moiety_reference_form_unspecified",
        display_text_ko=f"반복투여 표 · 랫드 경구 {weeks}주 · NOAEL {value} mg/kg/day · 시험물질 형태 확인 필요",
        display_text_en=f"Repeat-dose table · rat, oral gavage, {weeks} weeks · NOAEL {value} mg/kg/day · verify study form",
        source_sha256=HC_SHA256, value_name="NOAEL",
    )


_TACROLIMUS_ROWS = (
    _clinical("LABEL-TAC-kidney", "kidney", "5.5",
              "임상 라벨에 급성·만성 신독성 경고가 있습니다.",
              "Clinical labeling warns of acute and chronic nephrotoxicity."),
    _clinical("LABEL-TAC-neural", "neural", "5.6",
              "임상 라벨에 신경독성 및 PRES 경고가 있습니다.",
              "Clinical labeling warns of neurotoxicity, including PRES."),
    _clinical("LABEL-TAC-immune", "immune", "5.1 / 5.2 and boxed warning",
              "면역억제와 관련된 중증 감염·악성종양 위험 증가가 경고됩니다.",
              "Clinical labeling warns of increased serious infection and malignancy risks with immunosuppression."),
    _hc(52, "0.15", "20"),
    _hc(13, "1", "12"),
    _ich("rat", "NOAEL", "1.0", "GD7-17"),
    _ich("rat", "LOAEL", "3.2", "GD7-17"),
    _ich("rabbit", "NOAEL", "0.32", "GD6-18"),
    _ich("rabbit", "LOAEL", "1.0", "GD6-18"),
)


def curated_toxicity_findings(cid: int) -> list[ToxicityFinding]:
    """Return bounded, attributed references for one exact verified CID only.

    Callers must first resolve the compound identity. Aliases, salt forms and
    neighboring CIDs are never matched or normalized by this registry.
    """
    if type(cid) is not int or cid != TACROLIMUS_CID:
        return []
    from .compound_lookup import ToxicityFinding

    findings = []
    for row in _TACROLIMUS_ROWS[:MAX_CURATED_FINDINGS]:
        encoded = json.dumps({"version": CURATION_VERSION, **asdict(row)}, sort_keys=True, ensure_ascii=False).encode()
        identifier = "CURATED-" + sha256(encoded).hexdigest()[:24]
        findings.append(ToxicityFinding(
            finding_id=identifier, endpoint_keys=row.endpoint_keys,
            heading="Official reference > " + row.source_location, text=row.text,
            source_name=row.source_name, source_url=row.source_url,
            pubchem_url=f"https://pubchem.ncbi.nlm.nih.gov/compound/{cid}",
            value_name=row.value_name, study_context=row.study_context,
            evidence_type=row.evidence_type, curation_version=CURATION_VERSION,
            source_location=row.source_location, source_form=row.source_form,
            identity_scope=row.identity_scope, display_text_ko=row.display_text_ko,
            display_text_en=row.display_text_en, source_sha256=row.source_sha256,
        ))
    return findings
