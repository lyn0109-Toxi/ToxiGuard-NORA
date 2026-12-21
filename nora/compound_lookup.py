"""Public compound identity and toxicity annotation discovery.

PubChem is an aggregator. Findings retain the supplying source and original
text; endpoint keywords are navigation aids, never a toxicity prediction or a
qualified NAM result. No assessment fields or evidence-use gates are changed.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
import hashlib
import json
import math
import re
import threading
import time
from typing import Any, Callable
import unicodedata
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import Request, urlopen

from .public_https import public_ssl_context


PUBCHEM_BASE = "https://pubchem.ncbi.nlm.nih.gov"
MAX_RESPONSE_BYTES = 5 * 1024 * 1024
MAX_CANDIDATES = 10
MAX_FINDINGS = 80
MAX_EXCERPT_CHARS = 12000
REQUEST_TIMEOUT_SECONDS = 8
_REQUEST_LOCK = threading.Lock()
_LAST_REQUEST = 0.0


class LookupRequestError(Exception):
    """A bounded public-data request failed; status is available for 404 handling."""

    def __init__(self, reason: str, status: int | None = None):
        super().__init__(reason)
        self.status = status


@dataclass(frozen=True)
class CompoundCandidate:
    cid: int
    title: str
    molecular_formula: str = ""
    inchikey: str = ""
    iupac_name: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ToxicityFinding:
    finding_id: str
    endpoint_keys: tuple[str, ...]
    heading: str
    text: str
    source_name: str
    source_url: str
    pubchem_url: str
    reference_number: int | None = None
    # Exact value labels, Information.Description and numeric provenance only.
    # Sibling strings may describe independent studies and stay separate.
    value_name: str = ""
    study_context: str = ""
    evidence_type: str = ""
    curation_version: str = ""
    source_location: str = ""
    source_form: str = ""
    identity_scope: str = ""
    display_text_ko: str = ""
    display_text_en: str = ""
    source_sha256: str = ""

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["endpoint_keys"] = list(self.endpoint_keys)
        return payload


@dataclass(frozen=True)
class LookupResult:
    query: str
    status: str
    candidates: list[CompoundCandidate] = field(default_factory=list)
    identity: CompoundCandidate | None = None
    findings: list[ToxicityFinding] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    retrieved_at_utc: str = ""
    provider: str = "PubChem"
    query_url: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "query": self.query, "status": self.status,
            "candidates": [value.to_dict() for value in self.candidates],
            "identity": self.identity.to_dict() if self.identity else None,
            "findings": [value.to_dict() for value in self.findings],
            "warnings": list(self.warnings), "retrieved_at_utc": self.retrieved_at_utc,
            "provider": self.provider, "query_url": self.query_url,
        }

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "LookupResult":
        """Restore this module's portable representation, including keyword tuples."""
        candidates = [CompoundCandidate(**value) for value in payload.get("candidates", [])]
        identity = payload.get("identity")
        findings = [ToxicityFinding(**{**value, "endpoint_keys": tuple(value.get("endpoint_keys", []))})
                    for value in payload.get("findings", [])]
        return cls(
            query=payload["query"], status=payload["status"], candidates=candidates,
            identity=CompoundCandidate(**identity) if identity else None,
            findings=findings, warnings=list(payload.get("warnings", [])),
            retrieved_at_utc=payload.get("retrieved_at_utc", ""),
            provider=payload.get("provider", "PubChem"), query_url=payload.get("query_url", ""),
        )


# These terms only route retrieved passages. A negative passage is deliberately
# tagged too: "not genotoxic" must never become an inferred positive or negative.
_ENDPOINT_PATTERNS = {
    "liver": r"\b(?:hepat\w*|liver|biliary|cholesta\w*|DILI\w*)\b",
    "kidney": r"\b(?:nephro\w*|renal|kidneys?|glomerul\w*|tubul\w*)\b",
    "cardiac": r"\b(?:cardio\w*|cardiac|heart|hERG|QT|arrhythmi\w*|vascular)\b",
    "neural": r"\b(?:neuro\w*|neuronal|nervous|brain|CNS|nerves?)\b",
    "respiratory": r"\b(?:respirat\w*|pulmon\w*|lungs?|airway\w*|alveol\w*)\b",
    "immune": r"\b(?:immun\w*|lympho\w*|thymus|cytokine\w*)\b",
    "genetic": r"\b(?:genotox\w*|mutagen\w*|DNA|chromosom\w*|micronucle\w*|comet|Ames)\b",
    "reproductive": r"\b(?:reprod\w*|fertil\w*|embryo\w*|fet[au]l|foetal|terato\w*|testi\w*|ovari\w*|uterus|pregnan\w*|lactation)\b",
    "carcinogenic": r"\b(?:carcinog\w*|tumou?rs?|neoplasm\w*|oncogen\w*)\b",
    "local_tolerance": r"\b(?:skin|dermal|ocular|eyes?|cornea\w*|irrita\w*|sensiti[sz]\w*|mucosa\w*)\b",
    "general_toxicity": r"\b(?:acute|chronic|repeat(?:ed)?[ -](?:dose|exposure)|NOAEL|LOAEL|NOEL|LOEL|BMD(?:L(?:\d+(?:\.\d+)?)?)?|LD\s?50|LC\s?50|lethal|mortality|deaths?)\b",
    "exposure": r"\b(?:pharmacokinet\w*|toxicokinet\w*|ADME|PBPK|QIVIVE|metaboli\w*|bioavail\w*|clearance|Cmax|AUC|absorp\w*|excreti\w*|distribut\w*|half[ -]life|protein[ -]binding)\b",
}
_ENDPOINT_REGEX = {key: re.compile(value, re.IGNORECASE) for key, value in _ENDPOINT_PATTERNS.items()}
_ENDPOINT_KO = {
    "liver": r"간독성|간\s*손상|간세포|담즙|담관",
    "kidney": r"신독성|신장|세뇨관|사구체",
    "cardiac": r"심장|심혈관|혈압|심전도|부정맥|원격측정|\bblood[ -]pressure\b|\btelemetry\b",
    "neural": r"신경독성|신경세포|신경계|뇌\s*(?:손상|기능)",
    "respiratory": r"호흡기|호흡\s*기능|기도|폐포|폐\s*손상",
    "immune": r"면역|사이토카인|림프",
    "genetic": r"유전독성|유전자\s*변이|염색체|소핵",
    "reproductive": r"생식|배아|태아|발생독성|임신|수유",
    "carcinogenic": r"발암|종양|신생물",
    "local_tolerance": r"국소\s*내|피부|점막|각막|안구|자극성|감작성",
    "general_toxicity": r"반복\s*(?:투여|노출)|급성\s*독성|만성\s*독성|사망|치사",
    "exposure": r"약동학|독성동태|대사체|단백\s*결합|유리\s*노출|실제\s*노출|흡수|분포|배설",
}
_ENDPOINT_REGEX = {key: re.compile(f"(?:{pattern.pattern})|(?:{_ENDPOINT_KO[key]})", re.I)
                   for key, pattern in _ENDPOINT_REGEX.items()}
_QUANTITATIVE_LABEL = re.compile(
    r"\b(?:NOAEL|LOAEL|NOEL|LOEL|BMD(?:L(?:\d+(?:\.\d+)?)?)?|LD\s*50|LC\s*50|EC\s*50|IC\s*50)\b"
    r"|\b(?:no[ -]observed[ -](?:adverse[ -])?effect|lowest[ -]observed[ -](?:adverse[ -])?effect|lethal[ -](?:dose|concentration))\b",
    re.IGNORECASE,
)


def endpoint_tags(heading: str, text: str) -> tuple[str, ...]:
    """Return discovery tags, without interpreting direction or evidence quality."""
    value = f"{heading}\n{text}"
    return tuple(key for key, pattern in _ENDPOINT_REGEX.items() if pattern.search(value))


def _public_url(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    try:
        parts = urlsplit(value)
        if parts.scheme in {"http", "https"} and parts.hostname and not parts.username and not parts.password:
            return value
    except ValueError:
        pass
    return ""


def _request_json(url: str) -> dict[str, Any]:
    """Fetch only the fixed PubChem service, at fewer than five requests/second."""
    global _LAST_REQUEST
    if urlsplit(url).hostname != "pubchem.ncbi.nlm.nih.gov" or urlsplit(url).scheme != "https":
        raise LookupRequestError("Unsupported public-data host.")
    with _REQUEST_LOCK:
        pause = 0.26 - (time.monotonic() - _LAST_REQUEST)
        if pause > 0:
            time.sleep(pause)
        _LAST_REQUEST = time.monotonic()
    request = Request(url, headers={"Accept": "application/json", "User-Agent": "ToxiGuard-NORA/compound-lookup"})
    try:
        with urlopen(request, timeout=REQUEST_TIMEOUT_SECONDS, context=public_ssl_context()) as response:
            if urlsplit(response.geturl()).hostname != "pubchem.ncbi.nlm.nih.gov":
                raise LookupRequestError("Unexpected public-data redirect.")
            data = response.read(MAX_RESPONSE_BYTES + 1)
        if len(data) > MAX_RESPONSE_BYTES:
            raise LookupRequestError("PubChem response exceeded the supported size.")
        payload = json.loads(data.decode("utf-8"))
    except HTTPError as error:
        raise LookupRequestError(f"PubChem returned HTTP {error.code}.", error.code) from error
    except (URLError, TimeoutError, OSError) as error:
        raise LookupRequestError("PubChem could not be reached; please retry.") from error
    except (UnicodeError, json.JSONDecodeError, RecursionError) as error:
        raise LookupRequestError("PubChem returned an unreadable response; please retry.") from error
    if not isinstance(payload, dict):
        raise LookupRequestError("PubChem returned an unexpected response.")
    return payload


def _positive_int(value: Any) -> bool:
    return type(value) is int and 0 < value < 2 ** 63


def _fetch(fetch: Callable[[str], dict[str, Any]], url: str) -> dict[str, Any]:
    payload = fetch(url)
    if not isinstance(payload, dict):
        raise LookupRequestError("PubChem returned an unexpected response.")
    return payload


def _findings(record: dict[str, Any], cid: int) -> tuple[list[ToxicityFinding], list[str]]:
    warnings: list[str] = []
    raw_references = record.get("Reference", [])
    raw_references = raw_references if isinstance(raw_references, list) else []
    references = {value.get("ReferenceNumber"): value for value in raw_references
                  if isinstance(value, dict) and _positive_int(value.get("ReferenceNumber"))}
    found: list[ToxicityFinding] = []
    seen: set[str] = set()
    # These sections describe environmental fate or clinical treatment rather
    # than preclinical hazard findings. Never confuse ecotoxicity with organ data.
    excluded = {"Ecological Information", "Treatment", "Antidote and Emergency Treatment"}

    def bounded_context(parts: list[str]) -> str:
        # Avoid combining large source arrays into an unbounded temporary string.
        context = ""
        for part in parts:
            separator = "\n" if context else ""
            remaining = MAX_EXCERPT_CHARS - len(context) - len(separator)
            if remaining <= 0:
                warnings.append("Some study context is an excerpt; open the source for the complete text.")
                break
            context += separator + part[:remaining]
            if len(part) > remaining:
                warnings.append("Some study context is an excerpt; open the source for the complete text.")
                break
        return context

    def walk(sections: Any, path: tuple[str, ...] = (), depth: int = 0) -> None:
        if not isinstance(sections, list) or depth > 20:
            return
        for section in sections:
            if not isinstance(section, dict):
                continue
            label = section.get("TOCHeading", "")
            label = label if isinstance(label, str) else ""
            if label in excluded:
                continue
            current_path = (*path, label) if label else path
            information = section.get("Information", [])
            for item in information if isinstance(information, list) else []:
                if not isinstance(item, dict) or not isinstance(item.get("Value"), dict):
                    continue
                value = item["Value"]
                strings = value.get("StringWithMarkup", [])
                strings = strings if isinstance(strings, list) else []
                item_label = item.get("Name", "")
                heading = " > ".join((*current_path, item_label) if isinstance(item_label, str) and item_label else current_path)
                value_name = value.get("Name", "")
                value_name = value_name if isinstance(value_name, str) else ""
                number = item.get("ReferenceNumber")
                number = number if _positive_int(number) else None
                reference = references.get(number, {})
                source_name = reference.get("SourceName")
                source_name = source_name if isinstance(source_name, str) and source_name else "PubChem annotation (source not supplied)"
                pubchem_url = f"{PUBCHEM_BASE}/compound/{cid}#section={quote(label or 'Toxicity', safe='')}"
                source_url = _public_url(item.get("URL")) or _public_url(reference.get("URL")) or pubchem_url
                if "ExternalTableName" in value:
                    warnings.append("Some PubChem annotations link to external tables; their rows were not retrieved.")
                    table = value["ExternalTableName"]
                    if isinstance(table, str) and "collection=toxvaldb" in table and label == "Effect Level":
                        warnings.append(
                            "NOAEL/LOAEL may be in the linked ToxValDB Effect Level table; its rows and study conditions "
                            f"were not retrieved. Review the source: {pubchem_url}"
                        )
                passages = [string["String"] for string in strings
                            if isinstance(string, dict) and isinstance(string.get("String"), str)
                            and string["String"].strip()]
                # PUG View can also supply real numbers and a unit instead of a
                # StringWithMarkup. Preserve their source representation; a
                # score or an unlabeled number must not become a NOAEL claim.
                numeric_context = ""
                raw_numbers = value.get("Number")
                if isinstance(raw_numbers, list) and raw_numbers:
                    if all(type(entry) is int or (type(entry) is float and math.isfinite(entry)) for entry in raw_numbers):
                        numeric_json = json.dumps(raw_numbers[0] if len(raw_numbers) == 1 else raw_numbers, allow_nan=False)
                        unit = value.get("Unit", "")
                        unit = unit if isinstance(unit, str) else ""
                        passages.append(f"{numeric_json} {unit}" if unit else numeric_json)
                        native_value = {"Number": raw_numbers}
                        if isinstance(value.get("Unit"), str):
                            native_value["Unit"] = value["Unit"]
                        numeric_context = "PubChem numeric source (JSON): " + json.dumps(native_value, ensure_ascii=False, allow_nan=False)
                    else:
                        warnings.append("Some PubChem numeric annotations were invalid and were not retrieved as measurements.")
                description = item.get("Description", "")
                description = description if isinstance(description, str) else ""
                for original in passages:
                    context_parts = ([description] if description.strip() else [])
                    if numeric_context:
                        context_parts.append(numeric_context)
                    study_context = bounded_context(context_parts)
                    digest_input = f"{cid}\0{heading}\0{number}\0{original}"
                    if value_name or study_context:
                        digest_input += f"\0{value_name}\0{study_context}"
                    digest = hashlib.sha256(digest_input.encode("utf-8")).hexdigest()[:24]
                    if digest in seen:
                        continue
                    seen.add(digest)
                    text = original[:MAX_EXCERPT_CHARS]
                    if len(original) > MAX_EXCERPT_CHARS:
                        warnings.append("Some long source passages are excerpts; open the source for the complete text.")
                    found.append(ToxicityFinding(
                        finding_id=digest, endpoint_keys=endpoint_tags(f"{heading}\n{value_name}", text),
                        heading=heading, text=text, source_name=source_name,
                        source_url=source_url, pubchem_url=pubchem_url, reference_number=number,
                        value_name=value_name, study_context=study_context,
                    ))
            walk(section.get("Section", []), current_path, depth + 1)

    walk(record.get("Section", []))
    if len(found) > MAX_FINDINGS:
        # Prioritize explicitly labeled toxicity values, while reserving a
        # quarter of the bounded result for other source passages. Round-robin
        # each heading in both groups so large summaries cannot hide organs.
        quantified: list[ToxicityFinding] = []
        other: list[ToxicityFinding] = []
        for finding in found:
            target = quantified if _QUANTITATIVE_LABEL.search(f"{finding.heading}\n{finding.value_name}\n{finding.text}") else other
            target.append(finding)

        def groups_for(findings: list[ToxicityFinding]) -> list[list[ToxicityFinding]]:
            groups: dict[str, list[ToxicityFinding]] = {}
            for finding in findings:
                groups.setdefault(finding.heading, []).append(finding)
            return list(groups.values())

        selected: list[ToxicityFinding] = []
        quantitative_groups = groups_for(quantified)
        other_groups = groups_for(other)

        def take(groups: list[list[ToxicityFinding]], count: int) -> None:
            end = min(MAX_FINDINGS, len(selected) + count)
            while len(selected) < end and any(groups):
                for group in groups:
                    if group and len(selected) < end:
                        selected.append(group.pop(0))

        take(quantitative_groups, MAX_FINDINGS * 3 // 4)
        take(other_groups, MAX_FINDINGS // 4)
        take(quantitative_groups + other_groups, MAX_FINDINGS - len(selected))
        found = selected
        warnings.append(f"Showing {MAX_FINDINGS} PubChem source passages; additional annotations remain on PubChem.")
    return found, list(dict.fromkeys(warnings))


def lookup_compound(
    name: str, *, selected_cid: int | None = None,
    fetch_json: Callable[[str], dict[str, Any]] | None = None,
) -> LookupResult:
    """Resolve a name, then retrieve source-linked toxicity annotations.

    A unique CID is resolved automatically. Multiple CIDs require explicit
    selection; no toxicity data are attributed before that choice. A missing
    passage means no data were retrieved, never an absence of toxicity.
    ``fetch_json`` makes transport failures and provider fixtures testable.
    """
    if not isinstance(name, str):
        raise ValueError("Enter a compound name, CAS number or PubChem CID.")
    query = " ".join(unicodedata.normalize("NFKC", name).split())
    if not query or len(query) > 200 or any(unicodedata.category(char) == "Cc" for char in query):
        raise ValueError("Enter a compound name of 1–200 characters without control characters.")
    if selected_cid is not None and not _positive_int(selected_cid):
        raise ValueError("Select a valid PubChem CID.")
    fetch = fetch_json or _request_json
    retrieved = datetime.now(timezone.utc).isoformat(timespec="seconds")
    query_url = f"{PUBCHEM_BASE}/#query={quote(query, safe='')}"
    warnings: list[str] = []

    def result(status: str, candidates: list[CompoundCandidate] | None = None,
               identity: CompoundCandidate | None = None,
               findings: list[ToxicityFinding] | None = None) -> LookupResult:
        sources = list(findings or [])
        provider = "PubChem"
        # The registry contains dated, individually attributed transcriptions,
        # not an HTTP fallback or inferred measurements. Bind only a resolved
        # CID and a successful/partial lookup; never supplement an ambiguous
        # or failed search, or replace the original PubChem passages.
        if status in {"ok", "partial"} and identity is not None:
            from .curated_toxicology import curated_toxicity_findings
            curated = curated_toxicity_findings(identity.cid)
            if curated:
                sources.extend(curated)
                provider = "PubChem + official reference registry"
        return LookupResult(query=query, status=status, candidates=candidates or [], identity=identity,
                            findings=sources, warnings=list(dict.fromkeys(warnings)),
                            retrieved_at_utc=retrieved, provider=provider, query_url=query_url)

    explicit = re.fullmatch(r"CID\s*:\s*([1-9][0-9]*)", query, re.IGNORECASE)
    if explicit:
        cid = int(explicit.group(1))
        if not _positive_int(cid):
            raise ValueError("Enter a valid PubChem CID.")
        cids = [cid]
    else:
        url = f"{PUBCHEM_BASE}/rest/pug/compound/name/{quote(query, safe='')}/cids/JSON"
        try:
            payload = _fetch(fetch, url)
            identifier_list = payload.get("IdentifierList")
            if not isinstance(identifier_list, dict) or "CID" not in identifier_list:
                raise LookupRequestError("PubChem returned an invalid compound search response.")
            identifiers = identifier_list["CID"]
            if not isinstance(identifiers, list) or any(not _positive_int(cid) for cid in identifiers):
                raise LookupRequestError("PubChem returned invalid compound identifiers.")
            cids = list(dict.fromkeys(identifiers))
        except LookupRequestError as error:
            if error.status == 404:
                return result("not_found")
            warnings.append(str(error))
            return result("unavailable")
    if not cids:
        return result("not_found")
    if len(cids) > MAX_CANDIDATES:
        warnings.append(f"More than {MAX_CANDIDATES} matches were returned. Refine the name or use a specific CID.")
    cids = cids[:MAX_CANDIDATES]
    if selected_cid is not None and selected_cid not in cids:
        raise ValueError("The selected CID is not among the retrieved compound matches.")
    candidates = [CompoundCandidate(cid, f"PubChem CID {cid}") for cid in cids]
    properties_url = f"{PUBCHEM_BASE}/rest/pug/compound/cid/{','.join(map(str, cids))}/property/Title,MolecularFormula,InChIKey,IUPACName/JSON"
    try:
        payload = _fetch(fetch, properties_url)
        table = payload.get("PropertyTable")
        if not isinstance(table, dict) or "Properties" not in table:
            raise LookupRequestError("PubChem returned invalid identity properties.")
        properties = table["Properties"]
        if not isinstance(properties, list):
            raise LookupRequestError("PubChem returned invalid identity properties.")
        by_cid = {value["CID"]: value for value in properties
                  if isinstance(value, dict) and _positive_int(value.get("CID"))}
        candidates = [CompoundCandidate(
            cid, str(by_cid.get(cid, {}).get("Title") or f"PubChem CID {cid}"),
            str(by_cid.get(cid, {}).get("MolecularFormula") or ""),
            str(by_cid.get(cid, {}).get("InChIKey") or ""),
            str(by_cid.get(cid, {}).get("IUPACName") or ""),
        ) for cid in cids]
        if any(cid not in by_cid for cid in cids):
            warnings.append("Some identity properties were not returned; verify the CID on PubChem.")
    except LookupRequestError as error:
        if explicit and error.status == 404:
            return result("not_found")
        warnings.append(f"Identity details could not be fully retrieved: {error}")
    if len(candidates) > 1 and selected_cid is None:
        return result("ambiguous", candidates)
    identity = next(candidate for candidate in candidates if candidate.cid == (selected_cid or cids[0]))
    toxicity_url = f"{PUBCHEM_BASE}/rest/pug_view/data/compound/{identity.cid}/JSON?{urlencode({'heading': 'Toxicity'})}"
    try:
        payload = _fetch(fetch, toxicity_url)
        record = payload.get("Record")
        if (not isinstance(record, dict) or not _positive_int(record.get("RecordNumber"))
                or record["RecordNumber"] != identity.cid
                or record.get("RecordType", "CID") != "CID"):
            raise LookupRequestError("PubChem returned a different or invalid compound record.")
        if not isinstance(record.get("Section"), list):
            raise LookupRequestError("PubChem returned invalid toxicity sections.")
        findings, extraction_warnings = _findings(record, identity.cid)
        warnings.extend(extraction_warnings)
        if not findings:
            warnings.append("No readable toxicity passages were retrieved for this CID. This does not mean the compound is nontoxic.")
        return result("partial" if warnings else "ok", candidates, identity, findings)
    except LookupRequestError as error:
        if error.status == 404:
            warnings.append("No PubChem Toxicity section was found for this CID. This does not mean the compound is nontoxic.")
            return result("partial", candidates, identity)
        else:
            warnings.append(f"Toxicity annotations could not be retrieved: {error}")
        # A provider failure is not a successful empty refresh. The service can
        # retain previously retrieved passages while displaying this attempt.
        return result("unavailable", candidates, identity)
