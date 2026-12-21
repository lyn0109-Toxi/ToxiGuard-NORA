"""Explicit, bounded ClinicalTrials.gov discovery; registrations are not results.

Only compound names or NCT identifiers are sent on a deliberate UI action.
No structures, uploaded documents or project data enter the request.
"""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
import json
import re
from typing import Callable
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen

from .public_https import public_ssl_context

from .case_evidence_service import SCHEMA, validate_case_evidence

MAX_RESPONSE_BYTES = 2 * 1024 * 1024
BASE = "https://clinicaltrials.gov/api/v2/studies"
_NCT = re.compile(r"NCT\d{8}", re.I)
_MAX_ENROLLMENT = 2**53 - 1  # Portable exact JSON integer, not a safety threshold.


def _registry_url(url: str) -> bool:
    try:
        p = urlsplit(url)
        return (p.scheme == "https" and p.hostname == "clinicaltrials.gov" and p.port in {None,443}
                and not p.username and not p.password and p.path.startswith("/api/v2/studies"))
    except (TypeError, ValueError):
        return False


def _text(value, label: str, maximum: int, *, required: bool = False) -> str:
    if not isinstance(value,str) or len(value)>maximum or any(ord(c)<32 for c in value) or (required and not value.strip()):
        raise ValueError(f"Malformed clinical registry {label}.")
    return value


def _mapping(value, label: str) -> dict:
    if not isinstance(value,dict):
        raise ValueError(f"Malformed clinical registry {label}.")
    return value


def _normalized_record(record: dict) -> dict:
    record=_mapping(record,"selected record")
    keys={"nct_id","title","status","enrollment","enrollment_type","has_results","url","last_update"}
    if set(record)!=keys:
        raise ValueError("Malformed clinical registry record fields.")
    nct=_text(record['nct_id'],'identifier',11,required=True)
    if not _NCT.fullmatch(nct):raise ValueError("Malformed clinical registry identifier.")
    nct=nct.upper()
    title=_text(record['title'],'title',1000,required=True)
    status=_text(record['status'],'status',100)
    typ=_text(record['enrollment_type'],'enrollment type',100)
    date=_text(record['last_update'],'update date',100)
    count=record['enrollment']
    if count is not None and (type(count) is not int or not 0<=count<=_MAX_ENROLLMENT):
        raise ValueError("Malformed clinical registry enrollment.")
    if type(record['has_results']) is not bool or record['url']!=f'https://clinicaltrials.gov/study/{nct}':
        raise ValueError("Malformed clinical registry result flag or source URL.")
    return {"nct_id":nct,"title":title,"status":status,"enrollment":count,"enrollment_type":typ,
            "has_results":record['has_results'],"url":record['url'],"last_update":date}


def _get_json(url: str) -> dict:
    if not _registry_url(url):
        raise ValueError("Unsupported clinical registry request destination.")
    req = Request(url, headers={"User-Agent": "ToxiGuard-NTR/0.19 public-evidence-review", "Accept": "application/json"})
    with urlopen(req, timeout=10, context=public_ssl_context()) as response:
        if not _registry_url(response.geturl()):
            raise ValueError("Unexpected clinical registry response destination.")
        raw = response.read(MAX_RESPONSE_BYTES + 1)
    if len(raw) > MAX_RESPONSE_BYTES:
        raise ValueError("Clinical registry response is too large.")
    try:
        result = json.loads(raw,parse_constant=lambda _:(_ for _ in ()).throw(ValueError("Non-finite registry JSON.")))
    except (ValueError,RecursionError,UnicodeError) as exc:
        raise ValueError("Malformed clinical registry JSON.") from exc
    if not isinstance(result, dict):
        raise ValueError("Unexpected clinical registry response.")
    return result


def discover_clinical_trials(query: str, *, transport: Callable[[str], dict] | None = None) -> dict:
    if not isinstance(query, str) or not query.strip() or len(query) > 200 or any(ord(c) < 32 for c in query):
        raise ValueError("Enter a compound name or an NCT identifier, at most 200 characters.")
    query = query.strip()
    direct = bool(_NCT.fullmatch(query))
    url = f"{BASE}/{query.upper()}" if direct else f"{BASE}?{urlencode({'query.intr':query,'pageSize':5,'format':'json'})}"
    raw = (transport or _get_json)(url)
    if not isinstance(raw, dict):
        raise ValueError("Unexpected clinical registry response.")
    studies = [raw] if direct else raw.get("studies", [])
    if not isinstance(studies, list) or len(studies) > 5:
        raise ValueError("Unexpected clinical registry search results.")
    records = []
    for study in studies:
        study=_mapping(study,"study")
        protocol = _mapping(study.get("protocolSection", {}),"protocol")
        identity = _mapping(protocol.get("identificationModule", {}),"identification")
        nct = identity.get("nctId", "")
        if not isinstance(nct, str) or not _NCT.fullmatch(nct):
            raise ValueError("Malformed clinical registry identifier.")
        nct=nct.upper()
        if direct and nct!=query.upper():raise ValueError("Returned registry identifier does not match the requested NCT.")
        title = _text(identity.get("briefTitle", ""),"title",1000,required=True)
        status = _mapping(protocol.get("statusModule", {}),"status")
        design=_mapping(protocol.get("designModule", {}),"design")
        enrollment = _mapping(design.get("enrollmentInfo", {}),"enrollment")
        count = enrollment.get("count")
        if type(count) is not int or not 0<=count<=_MAX_ENROLLMENT:
            count = None
        flag=study.get('hasResults',False)
        if type(flag) is not bool:raise ValueError("Malformed clinical registry results flag.")
        results=study.get('resultsSection')
        if results is not None and not isinstance(results,dict):raise ValueError("Malformed clinical registry results section.")
        update=_mapping(status.get('lastUpdatePostDateStruct',{}),'update date')
        record={"nct_id": nct, "title": title,
                        "status": _text(status.get("overallStatus", ""),'status',100),
                        "enrollment": count, "enrollment_type": _text(enrollment.get("type", ""),'enrollment type',100),
                        "has_results": flag or bool(results),
                        "url": f"https://clinicaltrials.gov/study/{nct}",
                        "last_update": _text(update.get('date',''),'update date',100)}
        if any(r['nct_id']==nct for r in records):raise ValueError('Duplicate registry identifiers require source review.')
        records.append(record)
    return {"query": query, "provider": "ClinicalTrials.gov", "query_url": url,
            "retrieved_at": datetime.now(timezone.utc).isoformat(), "records": records,
            "status": "ok" if records else "not_found",
            "warnings": ["Search relevance is not verified compound identity.",
                         "Registrations and enrollment counts are not observed toxicity or adverse-event denominators.",
                         "A results-posted flag does not mean result tables were reviewed."]}


def registration_evidence(discovery: dict, selected_nct_ids: list[str], *, compound_name: str) -> dict:
    if (not isinstance(compound_name,str) or not compound_name.strip() or not isinstance(selected_nct_ids,list)
            or not 1<=len(selected_nct_ids)<=5 or any(not isinstance(s,str) or not _NCT.fullmatch(s) for s in selected_nct_ids)):
        raise ValueError("Select a named compound review and at least one registry record.")
    selected = {s.upper() for s in selected_nct_ids}
    if len(selected)!=len(selected_nct_ids):raise ValueError('Select each registry record only once.')
    discovery=_mapping(discovery,'discovery')
    if discovery.get('provider')!='ClinicalTrials.gov' or not _registry_url(discovery.get('query_url','')):
        raise ValueError('Unsupported registry discovery provenance.')
    accessed=_text(discovery.get('retrieved_at',''),'retrieval timestamp',100,required=True)
    raw=discovery.get('records',[])
    if not isinstance(raw,list) or len(raw)>5:raise ValueError('Malformed registry selections.')
    records=[_normalized_record(r) for r in raw]
    if len({r['nct_id'] for r in records})!=len(records):raise ValueError('Duplicate registry selections.')
    if not selected.issubset({r["nct_id"] for r in records}):
        raise ValueError("Selected registry identifiers must belong to these search results.")
    sources, observations = [], []
    for record in records:
        nct = record["nct_id"]
        if nct not in selected:
            continue
        sid = f"CTG-{nct}"
        sources.append({"source_id": sid, "title": record["title"], "url": record["url"],
                        "source_type": "clinical_registry", "location": "protocolSection / enrollmentInfo",
                        "accessed_at": accessed, "study_id": nct})
        enrolled = record["enrollment"]
        text = f"{nct}: registered enrollment {enrolled if enrolled is not None else 'not reported'} ({record['enrollment_type']}); results-posted={record['has_results']}."
        observations.append({"observation_id": f"{sid}-REG", "source_id": sid, "kind": "study_registration",
                             "endpoint_keys": [], "statement_ko": f"{nct} 임상 등록. 등록 인원 {enrolled if enrolled is not None else '미확인'}명 ({record['enrollment_type']}). 결과 게시 여부: {'있음' if record['has_results'] else '없음'}.",
                             "statement_en": text, "numeric_value": enrolled, "unit": "participants" if enrolled is not None else "",
                             "qualifier": "registered_enrollment_not_safety_denominator", "method": "clinical registry metadata",
                             "species": "", "duration": "", "location": "protocolSection / enrollmentInfo",
                             "limitations": ["Search relevance and test-article identity require review.",
                                             "Enrollment is not an AE analysis denominator; never pool unlinked studies.",
                                             "No results table or individual safety data was imported."]})
    payload = {"schema_version": SCHEMA, "compound_name": compound_name, "aliases": [], "sources": sources,
               "observations": observations, "limitations": ["Registry metadata only; no expert approval or R0-R5 promotion."],
               "curation_version": "clinical-registry-import-1"}
    validate_case_evidence(payload, compound_name=compound_name)
    return payload


def merge_reference_evidence(existing: dict, incoming: dict, *, compound_name: str) -> dict:
    validate_case_evidence(existing, compound_name=compound_name)
    validate_case_evidence(incoming, compound_name=compound_name)
    if not existing:
        return deepcopy(incoming)
    merged = deepcopy(existing)
    mapping = {}
    for source in incoming["sources"]:
        match = next((s for s in merged["sources"] if (source['source_type']==s['source_type']=='clinical_registry' and source["study_id"] and source["study_id"] == s["study_id"])
                      or (source["url"] and source["url"] == s["url"])), None)
        if match is not None:
            mapping[source["source_id"]] = match["source_id"]
            # Keep the canonical identifier while refreshing explicit registry metadata.
            match.update({**source, "source_id": match["source_id"]})
        else:
            if any(s["source_id"] == source["source_id"] for s in merged["sources"]):
                raise ValueError("Source identifier conflict; review the imported source.")
            mapping[source["source_id"]] = source["source_id"]
            merged["sources"].append(deepcopy(source))
    for observation in incoming["observations"]:
        value = {**deepcopy(observation), "source_id": mapping[observation["source_id"]]}
        # A registry refresh replaces that registry's enrollment fact, not a new independent study.
        if value["kind"] == "study_registration":
            merged["observations"] = [o for o in merged["observations"] if not (o["source_id"] == value["source_id"] and o["kind"] == "study_registration"
                                      and (o.get('unit')=='participants' or 'enrollment' in o.get('qualifier','') or o['observation_id']==value['observation_id']))]
        same = next((i for i,o in enumerate(merged["observations"]) if o["observation_id"] == value["observation_id"]), None)
        if same is None:
            merged["observations"].append(value)
        else:
            if merged["observations"][same]["source_id"] != value["source_id"]:
                raise ValueError("Observation identifier conflict; review the imported observation.")
            merged["observations"][same] = value
    merged["limitations"] = list(dict.fromkeys([*merged["limitations"], *incoming["limitations"]]))
    merged['aliases']=list(dict.fromkeys([*merged['aliases'],*incoming['aliases']]))
    merged["curation_version"] = "case-reference-merge-1"
    validate_case_evidence(merged, compound_name=compound_name)
    return merged
