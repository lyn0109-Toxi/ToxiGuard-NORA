"""Read-only visual review assembled from retained source passages.

Editable summaries and R0-R5 outputs are deliberately not measurement sources.
"""
from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
from typing import Any

from .compound_lookup import endpoint_tags
from .compound_lookup_service import lookup_state, validate_lookup_state
from .compound_review import compound_identity_issue
from .study_planning import build_study_plan, study_context
from .toxicology_data import extract_toxicity_measurements


def review_findings(project: Any) -> list[dict]:
    issue = compound_identity_issue(project)
    if issue:
        raise ValueError(issue)
    displayed_name = project.compound_name or project.assessment_input.product.active_substance
    validate_lookup_state(lookup_state(project), compound_name=displayed_name)
    findings = deepcopy(lookup_state(project).get("result", {}).get("findings", []))
    for finding in findings:
        finding["source_kind"] = "public_reference"
    for document in project.documents:
        # Generated public documents duplicate the retained lookup findings.
        # Illustrative/scenario documents must not look like observed studies.
        if document.document_id.startswith("LOOKUP-") or document.source_kind not in {
            "customer_evidence", "external_reference"
        }:
            continue
        segments = [(s.segment_id, s.location, s.text) for s in document.segments]
        if not segments:
            segments = [("whole", "document", document.extracted_text)]
        for segment_id, location, text in segments:
            if not text.strip():
                continue
            identifier = sha256(f"{document.document_id}:{segment_id}:{text}".encode()).hexdigest()[:20]
            findings.append({"finding_id": f"DOC-{identifier}",
                             "endpoint_keys": list(endpoint_tags(location, text)),
                             "heading": f"{document.name} · {location}", "text": text,
                             "source_name": document.name, "source_url": "", "pubchem_url": "",
                             "source_kind": document.source_kind, "document_id": document.document_id,
                             "source_location": location, "source_segment_id": segment_id,
                             "study_context": "", "value_name": ""})
    # The graphic shows exact source excerpts. Discovery tags do not establish
    # positive/negative toxicity, causality or scientific validity.
    for finding in findings:
        finding["direction"] = "uncertain"
        finding["label_ko"] = "원문 확인 필요"
        finding["label_en"] = "Source review required"
    return findings


def build_toxicology_review(project: Any) -> dict:
    state = lookup_state(project)
    result = state.get("result", {})
    findings = review_findings(project)
    # Uploaded segment headings contain filenames/page locations, not trusted
    # endpoint labels. Only an explicit label in their original text can bind
    # a measurement; a file named 'NOAEL study.pdf' cannot turn a dose into one.
    numeric_sources = [
        {**item, "heading": "", "value_name": ""} if item.get("document_id") else item
        for item in findings if item.get("evidence_type") != "clinical_label"
    ]
    measurements = [item.to_dict() for item in extract_toxicity_measurements(numeric_sources)]
    by_id = {item.get("finding_id"): item for item in findings}
    for measurement in measurements:
        measurement["source_records"] = [
            {key: by_id[identifier].get(key, "") for key in
             ("finding_id", "source_kind", "document_id", "source_segment_id", "source_location", "heading", "source_name", "source_url", "pubchem_url", "evidence_type", "identity_scope", "source_form", "curation_version", "source_sha256")}
            for identifier in measurement["source_finding_ids"] if identifier in by_id
        ]
        originals = [by_id[identifier] for identifier in measurement["source_finding_ids"] if identifier in by_id]
        kinds = {item.get("evidence_type", "") for item in originals}
        measurement["evidence_type"] = next(iter(kinds)) if len(kinds) == 1 else ""
        if any(item.get("identity_scope") == "active_moiety_reference_form_unspecified" for item in originals):
            measurement["substance_scope"] = "source_form"
            measurement["test_substance"] = next((item.get("source_form", "") for item in originals if item.get("source_form")), "source form unspecified")
            measurement["warnings"] = list(dict.fromkeys([*measurement["warnings"], "source_substance_form_requires_review"]))
    return {"compound_name": project.compound_name or project.assessment_input.product.active_substance,
            "identity": deepcopy(result.get("identity") or {}),
            "findings": findings, "measurements": measurements,
            "study_plan": build_study_plan(project.assessment_input, findings),
            "context": study_context(project.assessment_input),
            "retrieved_at_utc": result.get("retrieved_at_utc", ""),
            "status": (state.get("last_attempt") or result).get("status", "not_searched"),
            "warnings": list((state.get("last_attempt") or result).get("warnings", []))}


def review_availability(review: dict) -> dict:
    """Evidence availability and metric availability are different states."""
    sources = review.get("findings", [])
    values = review.get("measurements", [])
    status = review.get("status", "not_searched")
    return {"source_count": len(sources), "value_count": len(values),
            "has_sources": bool(sources), "has_values": bool(values),
            "curated_count": sum(bool(item.get("curation_version")) for item in sources),
            "retrieval_failed": status in {"unavailable", "not_found", "ambiguous"},
            "state": "sources_and_values" if sources and values else "sources_without_values" if sources else status}


def preferred_review_domain(review: dict) -> str:
    # A curated clinical warning can provide a useful first view, explicitly
    # labelled as clinical evidence. This is navigation, not a hazard ranking.
    for source in review.get("findings", []):
        if source.get("evidence_type") == "clinical_label" and source.get("endpoint_keys"):
            return source["endpoint_keys"][0]
    from .endpoint_profiles import PROFILE_BY_KEY
    for item in review.get("measurements", []):
        keys = item.get("endpoint_keys", [])
        if keys:
            return keys[0]
    return max(PROFILE_BY_KEY, key=lambda key: sum(key in source.get("endpoint_keys", []) for source in review.get("findings", [])))
