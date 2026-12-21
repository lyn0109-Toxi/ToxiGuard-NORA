"""Existing-substance search and a small, dated, offline reference library.

The user's project label is preserved. Only exact aliases can open a packaged
record without a network lookup. No fuzzy, salt, formulation or mixture match.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime, timezone
from functools import lru_cache
import re
from typing import Callable

from .compound_lookup import CompoundCandidate, LookupResult, ToxicityFinding
from .compound_review import normalize_compound_name
from .curated_toxicology import ICH_SHA256, ICH_URL, TACROLIMUS_CID, curated_toxicity_findings

VERSION = "existing-substances-2026-12-21.v1"
LIBRARY = "NTR public reference library"


@dataclass(frozen=True)
class Substance:
    cid: int
    name: str
    ko: str
    cas: str
    aliases: tuple[str, ...] = ()

    @property
    def url(self) -> str:
        return f"https://pubchem.ncbi.nlm.nih.gov/compound/{self.cid}"


SUBSTANCES = (
    Substance(1983, "Acetaminophen", "아세트아미노펜", "103-90-2", ("paracetamol", "파라세타몰")),
    Substance(2244, "Aspirin", "아스피린", "50-78-2", ("acetylsalicylic acid", "아세틸살리실산")),
    Substance(3672, "Ibuprofen", "이부프로펜", "15687-27-1"),
    Substance(TACROLIMUS_CID, "Tacrolimus", "타크로리무스", "104987-11-3", ("FK506", "FK-506")),
    Substance(5943, "Carbon tetrachloride", "사염화탄소", "56-23-5", ("tetrachloromethane", "테트라클로로메탄")),
)
BY_CID = {item.cid: item for item in SUBSTANCES}
_ALIASES = {name.casefold(): item for item in SUBSTANCES
            for name in (item.name, item.ko, item.cas, f"CID:{item.cid}", *item.aliases)}


def search_term(query: str) -> str:
    """Accept explicit CAS/CID labels without guessing what bare digits mean."""
    value = normalize_compound_name(query)
    match = re.fullmatch(r"(?:PubChem )?CID(?: *: *| +)([1-9][0-9]*)", value, re.I)
    if match:
        return "CID:" + match[1]
    match = re.fullmatch(r"CAS(?: RN)?(?: *: *| +)([0-9]{2,7}-[0-9]{2}-[0-9])", value, re.I)
    return match[1] if match else value


def identify(query: str) -> Substance | None:
    return _ALIASES.get(search_term(query).casefold())


def _warning(cid: int, domains: tuple[str, ...], section: str, form: str,
             url: str, ko: str, en: str, *, environmental: bool = False) -> ToxicityFinding:
    item = BY_CID[cid]
    source = "ATSDR · ToxFAQs" if environmental else "DailyMed"
    return ToxicityFinding(
        finding_id=f"REF-{VERSION}-{cid}-{domains[0]}", endpoint_keys=domains,
        heading=f"{source} > {section}", text=en, source_name=f"{source} · {form}",
        source_url=url, pubchem_url=item.url, source_location=section, source_form=form,
        evidence_type="public_hazard_summary" if environmental else "clinical_label",
        identity_scope="parent_reference" if environmental else "clinical_active_moiety_warning",
        study_context="Public hazard summary" if environmental else "Clinical label warning",
        curation_version=VERSION, display_text_ko=ko, display_text_en=en,
    )


def _aspirin_dose(metric: str, dose: int, window: str, author: str) -> ToxicityFinding:
    # Separate source studies and gestational windows. The table uses mg/kg.
    item = BY_CID[2244]
    value = f"{metric} {dose} mg/kg"
    return ToxicityFinding(
        finding_id=f"REF-{VERSION}-2244-{metric}", endpoint_keys=("reproductive",),
        heading="ICH S5(R3) > Aspirin > Rat " + metric, value_name=metric,
        text=f"Rat embryo-fetal development: {metric} = {dose} mg/kg.",
        study_context=f"Species: rat; route: oral; gestational window: {window}; study: {author}.",
        source_name="ICH S5(R3) · Annex 2 · Acetylsalicylic acid (Aspirin)",
        source_url=ICH_URL.split("#")[0] + "#page=48", source_sha256=ICH_SHA256,
        pubchem_url=item.url, source_location=f"PDF p. 48 · Rat {metric} · {author} · {window}",
        source_form="Acetylsalicylic acid, CAS 50-78-2", identity_scope="parent_reference",
        evidence_type="official_nonclinical_table", curation_version=VERSION,
        display_text_ko=f"발생독성 · 랫드 경구 {window} · {value} ({author})",
        display_text_en=f"Developmental toxicity · rat, oral {window} · {value} ({author})",
    )


_LABEL = "https://dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?setid="
_IBU = _LABEL + "b1e75287-b78b-48ec-bae2-92190a47ce13"


@lru_cache(maxsize=len(SUBSTANCES))
def reference_rows(cid: int) -> tuple[ToxicityFinding, ...]:
    if cid == TACROLIMUS_CID:
        return tuple(curated_toxicity_findings(cid))
    if cid == 1983:
        return (_warning(cid, ("liver",), "Warnings · Liver warning", "Acetaminophen tablet",
                         _LABEL + "05618d62-ebec-4d30-989d-999891977e0e",
                         "제품 라벨은 과량 복용이나 동일 성분 중복 복용 시 중증 간손상을 경고합니다.",
                         "Clinical labeling warns of severe liver injury with excessive intake or use of overlapping acetaminophen products."),)
    if cid == 2244:
        return (
            _warning(cid, ("general_toxicity",), "Warnings · Stomach bleeding", "Aspirin 325 delayed-release tablet",
                     _LABEL + "f7a5d612-443c-4701-ad3b-8eb53c87bece",
                     "아스피린 장용정 라벨에 중증 위출혈 위험 경고가 있습니다.",
                     "Clinical labeling for delayed-release aspirin warns of serious stomach bleeding."),
            _aspirin_dose("NOAEL", 125, "GD6-17", "Gupta"),
            _aspirin_dose("LOAEL", 200, "GD7-17", "Nakatsuka"),
        )
    if cid == 3672:
        return (
            _warning(cid, ("kidney",), "Warnings · Renal effects", "Ibuprofen film-coated tablet", _IBU,
                     "이부프로펜 라벨은 비스테로이드성 소염제 장기 사용에 따른 신손상을 경고합니다.",
                     "Ibuprofen labeling warns of renal injury with prolonged NSAID use."),
            _warning(cid, ("cardiac",), "Warnings · Cardiovascular thrombotic events", "Ibuprofen film-coated tablet", _IBU,
                     "이부프로펜 라벨은 비스테로이드성 소염제의 중대한 심혈관 혈전 위험을 경고합니다.",
                     "Ibuprofen labeling warns of serious cardiovascular thrombotic events with NSAID use."),
        )
    if cid == 5943:
        return (_warning(cid, ("liver", "kidney", "neural"), "ToxFAQs p. 1 · Health effects",
                         "Carbon tetrachloride", "https://www.atsdr.cdc.gov/toxfaqs/tfacts30.pdf#page=1",
                         "ATSDR은 사염화탄소에 높은 수준으로 노출되면 간·신장·중추신경계가 손상될 수 있다고 설명합니다.",
                         "ATSDR reported that high exposure to carbon tetrachloride can damage the liver, kidneys and central nervous system.",
                         environmental=True),)
    return ()


def library_result(query: str) -> LookupResult:
    item = identify(query)
    if item is None:
        raise ValueError("No exact public reference identity.")
    return LookupResult(query=query, status="partial", identity=CompoundCandidate(item.cid, item.name),
                        provider=LIBRARY, findings=list(reference_rows(item.cid)), query_url=item.url,
                        retrieved_at_utc=datetime.now(timezone.utc).isoformat(timespec="seconds"))


def search_existing(query: str, *, fetch: Callable, selected_cid: int | None = None,
                    has_saved: bool = False) -> tuple[LookupResult, LookupResult | None]:
    """Return the active result plus any failed live attempt to record separately."""
    item = identify(query)
    term = search_term(query)
    if item and not term.isascii():
        term = f"CID:{item.cid}"
    try:
        result = fetch(term, selected_cid=selected_cid)
    except (OSError, TimeoutError):
        result = LookupResult(query=term, status="unavailable")
    if isinstance(result, dict):
        result = LookupResult.from_dict(result)
    if result.query != term:
        raise ValueError("The provider returned a different query.")
    result = replace(result, query=query)
    if result.status in {"not_found", "unavailable"}:
        # Never replace a saved result, infer identity from failed matches, or
        # override an explicit selection with an offline alias.
        if (item and not has_saved and selected_cid is None
                and (not result.identity or result.identity.cid == item.cid)
                and all(c.cid == item.cid for c in result.candidates)):
            return library_result(query), result
        return result, None
    if result.status not in {"ok", "partial"} or not result.identity:
        return result, None
    cid = result.identity.cid
    if selected_cid is not None and cid != selected_cid:
        raise ValueError("The returned CID does not match the selection.")
    if item and cid != item.cid and selected_cid is None:
        # Don't offer an unresolvable candidate or attribute conflicting data.
        raise ValueError("The resolved CID conflicts with an exact library identifier.")
    ids = {row.finding_id for row in result.findings}
    additions = [row for row in reference_rows(cid) if row.finding_id not in ids]
    if additions:
        result = replace(result, findings=[*result.findings, *additions], provider=f"{result.provider} + {LIBRARY}")
    return result, None
