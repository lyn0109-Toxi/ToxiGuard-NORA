"""Bounded, portable reference facts, separate from approved assessment evidence.

These records support source review and customer graphics. Importing a record
does not verify its source, create a reviewed assertion, or change an R role.
"""
from __future__ import annotations

from copy import deepcopy
import json
import math
import unicodedata
from typing import Any
from urllib.parse import urlsplit

from .endpoint_profiles import PROFILE_BY_KEY

SCHEMA = "ntr-case-evidence-1"
MAX_BYTES = 1024 * 1024
SOURCE_KEYS = {"source_id", "title", "url", "source_type", "location", "accessed_at", "study_id"}
OBSERVATION_KEYS = {"observation_id", "source_id", "kind", "endpoint_keys", "statement_ko", "statement_en",
                    "numeric_value", "unit", "qualifier", "method", "species", "duration", "location", "limitations"}
KINDS = {"pharmacology", "clinical_observation", "nonclinical_observation", "study_registration", "missing_data"}
SOURCE_TYPES = {"clinical_registry", "conference_abstract", "journal_article", "company_reference",
                "customer_report", "manual_reference", "regulatory_reference"}


def _name(value: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", value).split()).casefold()


def _text(value: Any, label: str, maximum: int = 4000, *, required: bool = False) -> str:
    if not isinstance(value, str) or len(value) > maximum or "\x00" in value or (required and not value.strip()):
        raise ValueError(f"Invalid case reference {label}.")
    return value


def _texts(value: Any, label: str, maximum: int = 20) -> list[str]:
    if not isinstance(value, list) or len(value) > maximum:
        raise ValueError(f"Invalid case reference {label}.")
    for item in value:
        _text(item, label)
    return value


def validate_case_evidence(payload: Any, *, compound_name: str = "") -> None:
    if payload == {}:
        return
    keys = {"schema_version", "compound_name", "aliases", "sources", "observations", "limitations", "curation_version"}
    if not isinstance(payload, dict) or set(payload) != keys or payload.get("schema_version") != SCHEMA:
        raise ValueError("Invalid structured case reference schema.")
    try:
        encoded = json.dumps(payload, ensure_ascii=False, allow_nan=False).encode("utf-8")
    except (TypeError, ValueError, OverflowError, RecursionError) as exc:
        raise ValueError("Case references must contain finite portable JSON values.") from exc
    if len(encoded) > MAX_BYTES:
        raise ValueError("Case references exceed the 1 MB limit.")
    label = _text(payload["compound_name"], "compound name", 200, required=True)
    aliases = _texts(payload["aliases"], "aliases")
    if any(not item.strip() or len(item) > 200 for item in aliases):
        raise ValueError("Invalid case aliases.")
    if compound_name and _name(compound_name) not in {_name(label), *(_name(item) for item in aliases)}:
        raise ValueError("Structured reference facts belong to a different compound name. Chemical identity is not inferred.")
    _text(payload["curation_version"], "curation version", 200, required=True)
    _texts(payload["limitations"], "limitations")
    sources = payload["sources"]
    observations = payload["observations"]
    if not isinstance(sources, list) or len(sources) > 32 or not isinstance(observations, list) or len(observations) > 128:
        raise ValueError("Case references support at most 32 sources and 128 observations.")
    identifiers: set[str] = set()
    for source in sources:
        if not isinstance(source, dict) or set(source) != SOURCE_KEYS:
            raise ValueError("Invalid case source schema.")
        for key in SOURCE_KEYS:
            _text(source[key], key, 2000, required=key in {"source_id", "title", "source_type", "location"})
        identifier = source["source_id"]
        if identifier in identifiers:
            raise ValueError("Case source identifiers must be unique.")
        identifiers.add(identifier)
        if source["source_type"] not in SOURCE_TYPES:
            raise ValueError("Invalid case source type.")
        if source["url"]:
            parsed = urlsplit(source["url"])
            if parsed.scheme != "https" or not parsed.netloc or parsed.username or parsed.password:
                raise ValueError("Source links must be credential-free HTTPS URLs.")
    observation_ids: set[str] = set()
    for observation in observations:
        if not isinstance(observation, dict) or set(observation) != OBSERVATION_KEYS:
            raise ValueError("Invalid case observation schema.")
        for key in OBSERVATION_KEYS - {"endpoint_keys", "numeric_value", "limitations"}:
            _text(observation[key], key, required=key in {"observation_id", "source_id", "kind", "location"})
        if not (observation["statement_ko"].strip() or observation["statement_en"].strip()):
            raise ValueError("A case observation needs a source statement.")
        if observation["observation_id"] in observation_ids or observation["source_id"] not in identifiers:
            raise ValueError("Case observations need unique IDs and an existing source.")
        observation_ids.add(observation["observation_id"])
        if observation["kind"] not in KINDS:
            raise ValueError("Invalid case observation kind.")
        endpoints = _texts(observation["endpoint_keys"], "endpoint keys", 12)
        if len(set(endpoints)) != len(endpoints) or any(key not in PROFILE_BY_KEY for key in endpoints):
            raise ValueError("Invalid case observation endpoints.")
        _texts(observation["limitations"], "observation limitations")
        value = observation["numeric_value"]
        if value is not None:
            try:
                valid_number = type(value) in {int, float} and math.isfinite(value)
            except (OverflowError, TypeError):
                valid_number = False
            if not valid_number:
                raise ValueError("Case numeric values must be finite numbers or null.")
        if value is not None and not observation["unit"].strip():
            raise ValueError("Case numeric values require a unit.")
        if observation["kind"] == "missing_data" and value is not None:
            raise ValueError("Missing data cannot be represented by a numeric value.")


def load_case_evidence_json(data: bytes | str, *, compound_name: str = "") -> dict:
    raw = data.encode("utf-8") if isinstance(data, str) else data
    if not isinstance(raw, bytes) or len(raw) > MAX_BYTES:
        raise ValueError("Case reference JSON exceeds the 1 MB limit.")
    try:
        def unique(pairs):
            result = {}
            for key, value in pairs:
                if key in result:
                    raise ValueError("Duplicate JSON key in case references.")
                result[key] = value
            return result
        payload = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique,
                             parse_constant=lambda _: (_ for _ in ()).throw(ValueError("Non-finite JSON number.")))
    except (UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise ValueError("Invalid UTF-8 case reference JSON.") from exc
    validate_case_evidence(payload, compound_name=compound_name)
    return payload


def apply_case_evidence(project: Any, payload: dict) -> None:
    name = project.compound_name or project.assessment_input.product.active_substance
    if not isinstance(name, str) or not name.strip():
        raise ValueError("Start a named compound review before adding reference facts.")
    validate_case_evidence(payload, compound_name=name)
    project.case_evidence = deepcopy(payload)
    project.add_event("구조화 참고근거 갱신", "Reference-only; no assertion approval or R0-R5 promotion.")
