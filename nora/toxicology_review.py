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
from .evidence_semantics import NON_RESULT_KINDS, OBSERVATION_KINDS, source_provenance, semantic_units
from .existing_substances import reference_rows


def review_findings(project: Any) -> list[dict]:
    issue = compound_identity_issue(project)
    if issue:
        raise ValueError(issue)
    displayed_name = project.compound_name or project.assessment_input.product.active_substance
    validate_lookup_state(lookup_state(project), compound_name=displayed_name)
    saved = lookup_state(project).get("result", {})
    findings = deepcopy(saved.get("findings", []))
    library = {row.finding_id: row.to_dict() for row in reference_rows((saved.get("identity") or {}).get("cid"))}
    for finding in findings:
        # Imported data must match the complete dated row, not just its ID.
        finding["library_reference"] = finding == library.get(finding.get("finding_id"))
        finding["source_kind"] = "public_reference"
    for document in project.documents:
        # Generated public documents duplicate the retained lookup findings.
        # Illustrative/scenario documents must not look like observed studies.
        if document.document_id.startswith("LOOKUP-") or document.source_kind not in {
            "customer_evidence", "external_reference"
        }:
            continue
        provenance = source_provenance(document.extracted_text, document_id=document.document_id,
                                       source_name=document.name, source_sha256=document.sha256)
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
                             "source_name": document.name, "source_url": provenance["source_url"], "pubchem_url": "",
                             "source_kind": document.source_kind, "document_id": document.document_id,
                             "source_location": location, "source_segment_id": segment_id,
                             "study_context": "", "value_name": "", "provenance": provenance})
    # The graphic shows exact source excerpts. Discovery tags do not establish
    # positive/negative toxicity, causality or scientific validity.
    for finding in findings:
        provenance = finding.get("provenance") or source_provenance(
            finding.get("text", ""), document_id=finding.get("document_id", ""),
            source_url=finding.get("source_url", ""), source_name=finding.get("source_name", ""),
            source_sha256=finding.get("source_sha256", ""))
        finding["provenance"] = provenance
        finding["source_url"] = provenance["source_url"]
        finding["source_urls"] = provenance["source_urls"]
        finding["source_sha256"] = provenance["source_sha256"]
        finding["semantic_units"] = semantic_units(finding.get("text", ""), heading=finding.get("heading", ""),
                                                    evidence_type=finding.get("evidence_type", ""),
                                                    protocol_only=provenance["registry_protocol_only"])
        if finding.get("library_reference"):
            # Use the table cell's domain, not the generic NOAEL keyword.
            for unit in finding["semantic_units"]:
                if unit["kind"] in OBSERVATION_KINDS:
                    unit["endpoint_keys"] = list(finding["endpoint_keys"])
        kinds = {u["kind"] for u in finding["semantic_units"]}
        finding["passage_kind"] = next(iter(kinds)) if len(kinds) == 1 else "mixed" if kinds else "unclassified"
        finding["observation_units"] = [u for u in finding["semantic_units"] if u["kind"] in OBSERVATION_KINDS]
        finding["discovery_endpoint_keys"] = list(finding.get("endpoint_keys", []))
        if kinds and kinds <= NON_RESULT_KINDS:
            finding["endpoint_keys"] = []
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
    extracted = [item.to_dict() for item in extract_toxicity_measurements(numeric_sources)]
    measurements = [item for item in extracted if item.get("numeric_role") == "toxicity"]
    pharmacology_values = [item for item in extracted if item.get("numeric_role") == "pharmacology"]
    unresolved_values = [item for item in extracted if item.get("numeric_role") == "unresolved"]
    by_id = {item.get("finding_id"): item for item in findings}
    for measurement in [*measurements, *pharmacology_values, *unresolved_values]:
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
            "identity": deepcopy(result.get("identity") or {}), "provider": result.get("provider", ""),
            "findings": findings, "measurements": measurements,
            "pharmacology_values": pharmacology_values, "unresolved_values": unresolved_values,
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
    document_keys = {item.get("document_id") or (item.get("source_name", ""), item.get("source_url", "")) for item in sources}
    studies = {item.get("provenance", {}).get("study_id") for item in sources} - {None, ""}
    unresolved_docs = {item.get("document_id") or (item.get("source_name", ""), item.get("source_url", ""))
                       for item in sources if not item.get("provenance", {}).get("study_id")}
    observations = sum(len(item.get("observation_units", [])) for item in sources)
    return {"source_count": len(sources), "segment_count": len(sources), "source_count_unit": "source_passages_not_studies",
            "document_count": len(document_keys), "identified_study_count": len(studies),
            "unresolved_study_source_count": len(unresolved_docs), "independent_study_count": None,
            "observation_count": observations, "value_count": len(values),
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
