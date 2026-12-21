"""One source-backed case projection for screen, figures and customer reports.

This projection is read-only. It never approves an assertion, fabricates a
missing concentration/NOAEL, calculates an adverse event rate from enrollment,
or changes R0--R5. Observations remain reported claims, not verified experiments.
"""
from __future__ import annotations

from collections import Counter
from copy import deepcopy
from hashlib import sha256
import json
import re
from typing import Any

from .endpoint_profiles import PROFILE_BY_KEY
from .evidence_semantics import OBSERVATION_KINDS, NON_RESULT_KINDS, semantic_units
from .toxicology_review import build_toxicology_review, review_availability

SCHEMA_VERSION = "ntr-case-summary-1"


def _digest(value: Any) -> str:
    return sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False).encode()).hexdigest()


def _structured(project: Any, name: str) -> dict:
    data = getattr(project, "case_evidence", {})
    if not isinstance(data, dict) or not data:
        return {}
    # Imported cases are validated by the project service. Retain a second
    # identity boundary here for in-memory callers which bypass serialization.
    normalize = lambda s: " ".join(str(s).split()).casefold()
    names = [data.get("compound_name", ""), *data.get("aliases", [])]
    if normalize(name) not in {normalize(x) for x in names if x}:
        raise ValueError("Case evidence belongs to a different compound.")
    # The shared importer owns all size/type/finite-number/source-link checks.
    from .case_evidence_service import validate_case_evidence
    validate_case_evidence(data, compound_name=name)
    return deepcopy(data)


def _source(finding: dict) -> dict:
    provenance = finding.get("provenance", {})
    return {"source_id": "RAW-" + finding.get("finding_id", ""), "document_id": finding.get("document_id", ""),
            "title": finding.get("source_name") or finding.get("heading", ""),
            "url": finding.get("source_url", ""), "urls": finding.get("source_urls", []),
            "location": finding.get("source_location", ""), "sha256": finding.get("source_sha256", ""),
            "study_ids": provenance.get("study_ids", []),
            "study_identity_status": provenance.get("study_identity_status", "unresolved"),
            "independent_study_status": "not_established", "passage_kind": finding.get("passage_kind", "unclassified")}


def _value(row: dict) -> dict:
    value = deepcopy(row)
    value["source_ids"] = ["RAW-"+s for s in value.get("source_finding_ids", [])]
    value["kind"] = "source_numeric_observation"
    return value


def build_case_summary(project: Any) -> dict:
    review = build_toxicology_review(project)
    name = review["compound_name"]
    case = _structured(project, name)
    findings = review["findings"]
    sources = [_source(f) for f in findings]
    observations = []
    excluded = Counter()
    for f in findings:
        for i,u in enumerate(f.get("semantic_units", [])):
            if u["kind"] not in OBSERVATION_KINDS:
                excluded[u["kind"]] += 1
                continue
            local = f if f.get("library_reference") else {}
            observations.append({"observation_id": f"OBS-{_digest([f.get('finding_id'), i, u['text']])[:20]}",
                                 "text": u["text"], "text_ko": local.get("display_text_ko") or u["text"],
                                 "text_en": local.get("display_text_en") or u["text"],
                                 "reference_type": local.get("evidence_type", ""),
                                 "kind": u["kind"], "interpretation": u["interpretation"],
                                 "endpoint_keys": u["endpoint_keys"], "source_ids": ["RAW-"+f["finding_id"]],
                                 "finding_id": f["finding_id"], "scope_warning": u["source_context_warning"],
                                 "review_status": "unreviewed_source_observation"})
    toxicity = [_value(x) for x in review["measurements"]]
    pharmacology = [_value(x) for x in review.get("pharmacology_values", [])]
    unresolved = [_value(x) for x in review.get("unresolved_values", [])]
    for source in case.get("sources", []):
        study_id = source.get("study_id", "")
        sources.append({"source_id": source["source_id"], "document_id": "", "title": source["title"],
                        "url": source["url"], "urls": [source["url"]] if source["url"] else [],
                        "location": source["location"], "sha256": "", "source_type": source["source_type"],
                        "study_ids": [study_id] if study_id else [],
                        "study_identity_status": "declared_identifier_requires_review" if study_id else "unresolved",
                        "independent_study_status": "not_established", "passage_kind": "curated_reference"})
    for obs in case.get("observations", []):
        if obs["kind"] in {"study_registration", "missing_data"}:
            excluded[obs["kind"]] += 1
            continue
        text_ko, text_en = obs["statement_ko"], obs["statement_en"]
        inferred = {u["kind"] for u in semantic_units(text_en or text_ko)}
        if inferred and inferred <= NON_RESULT_KINDS:
            excluded["declared_observation_contains_only_non_result_context"] += 1
            continue
        effective_kind = "pharmacology" if inferred == {"pharmacology"} else obs["kind"]
        if effective_kind == "pharmacology":
            if obs["numeric_value"] is not None:
                pharmacology.append({"measurement_id": obs["observation_id"], "metric": obs["method"],
                                     "value": obs["numeric_value"], "value_text": str(obs["numeric_value"]),
                                     "unit": obs["unit"], "qualifier": obs["qualifier"], "comparator": obs["qualifier"],
                                     "numeric_role": "pharmacology", "source_ids": [obs["source_id"]],
                                     "source_excerpt": text_ko, "text_ko": text_ko, "text_en": text_en,
                                     "species": obs["species"], "duration": obs["duration"],
                                     "endpoint_keys": obs["endpoint_keys"], "warnings": list(obs["limitations"]),
                                     "kind": "reference_pharmacology_value"})
            continue
        # A clinical/nonclinical source observation is not automatically an
        # endpoint-specific metric; numeric values retain method and qualifiers.
        interpretation = "author_reported_no_effect" if re.search(r"없(?:음|었|다)|\bno\s+(?:notable|significant|meaningful|serious)", text_ko+" "+text_en, re.I) else "source_observation"
        observations.append({"observation_id": obs["observation_id"], "text": text_ko,
                             "text_ko": text_ko, "text_en": text_en, "kind": obs["kind"],
                             "interpretation": interpretation, "endpoint_keys": obs["endpoint_keys"],
                             "source_ids": [obs["source_id"]], "finding_id": "",
                             "scope_warning": " / ".join(obs["limitations"]),
                             "review_status": "curated_reference_not_expert_approved",
                             "method": obs["method"], "species": obs["species"], "duration": obs["duration"]})
        if obs["numeric_value"] is not None:
            # Unlabelled clinical scores, exposure or percentages are not a
            # measured toxicity threshold merely because they are numerical.
            unresolved.append({"measurement_id": obs["observation_id"], "metric": obs["method"],
                               "value": obs["numeric_value"], "value_text": str(obs["numeric_value"]),
                               "unit": obs["unit"], "qualifier": obs["qualifier"], "comparator": obs["qualifier"],
                               "numeric_role": "unresolved", "source_ids": [obs["source_id"]],
                               "source_excerpt": text_ko, "text_ko": text_ko, "text_en": text_en,
                               "endpoint_keys": obs["endpoint_keys"], "warnings": list(obs["limitations"])})
    from .study_planning import build_study_plan
    curated_plan_sources = [{"finding_id": x["observation_id"], "endpoint_keys": x["endpoint_keys"],
                             "text": x.get("text_en") or x["text"],
                             "observation_units": [{"text": x.get("text_en") or x["text"],
                                                    "kind": "reported_safety_observation"}],
                             "source_url": next((s["url"] for s in sources if s["source_id"] in x["source_ids"]), "")}
                            for x in observations if x["kind"] in {"clinical_observation", "nonclinical_observation"}]
    plan = build_study_plan(project.assessment_input, [*findings, *curated_plan_sources])
    endpoints=[]
    for key,profile in PROFILE_BY_KEY.items():
        obs=[x for x in observations if key in x["endpoint_keys"]]
        values=[x for x in toxicity if key in x.get("endpoint_keys", [])]
        referenced=any(key in f.get("discovery_endpoint_keys", f.get("endpoint_keys", [])) for f in findings)
        item=next((x for x in plan if x["endpoint_key"]==key), {})
        pairs=[]
        if not obs and not values:pairs.append(("장기별 해석 가능한 관찰·정량 원자료 미확보", "Interpretable organ observations or quantitative data not acquired"))
        if obs:pairs.append(("저자 보고의 시험 조건·원자료·노출·불확실성 검토 필요", "Review source conditions, raw data, exposure and uncertainty"))
        if any(not x.get("context_complete",False) for x in values):pairs.append(("수치의 종·경로·기간 등 시험 맥락 확인 필요", "Incomplete measurement context"))
        actions_ko=[item.get("next_action_ko") or item.get("reason_ko") or "기존 원자료를 확인한 뒤 남은 질문에만 시험을 선정"]
        actions_en=[item.get("next_action_en") or item.get("reason_en") or "Audit existing data before selecting additional tests"]
        endpoints.append({"key":key,"label_ko":profile.ko,"label_en":profile.en,
                          "status":"numeric_observations" if values else "reported_observations" if obs else "unreviewed_sources" if referenced else "not_assessed",
                          "observations":obs,"numeric_values":values,"gaps":[f"{ko} / {en}" for ko,en in pairs],
                          "gaps_ko":[ko for ko,en in pairs],"gaps_en":[en for ko,en in pairs],
                          "next_actions":actions_ko,"next_actions_ko":actions_ko,"next_actions_en":actions_en,
                          "source_ids":list(dict.fromkeys(s for x in [*obs,*values] for s in x.get("source_ids", [])))})
    available=review_availability(review)
    counts={key:available[key] for key in ("document_count","segment_count","identified_study_count","unresolved_study_source_count")}
    # A provider/source-URL grouping is not a count of actual project files.
    counts["retained_source_document_count"] = counts["document_count"]
    counts["document_count"] = len(project.documents)
    # Structured public sources may overlap uploaded documents; give their own
    # count instead of adding them as if they were independent studies.
    counts.update(structured_source_count=len(case.get("sources", [])), observation_count=len(observations),
                  toxicity_value_count=len(toxicity),pharmacology_value_count=len(pharmacology),unresolved_value_count=len(unresolved),
                  proposed_assertion_count=sum(a.review_status == "제안됨" for a in project.assertions),
                  accepted_assertion_count=sum(a.review_status in {"승인","수정"} for a in project.assertions),
                  rejected_assertion_count=sum(a.review_status == "거절" for a in project.assertions),
                  independent_study_count=None)
    counts["identified_study_count"]=len({study for source in sources for study in source.get("study_ids",[]) if study})
    try:
        from .assessment_readiness import build_assessment_readiness
        readiness=build_assessment_readiness(project)
    except ImportError:
        readiness={"status":"review_required","items":[]}
    summary={"schema_version":SCHEMA_VERSION,"project_id":project.project_id,
             "compound":{"name":name,"identity_status":"public_identifier" if review["identity"].get("cid") else "name_only_structure_not_verified",
                         "structure_inference_status":"separate_saved_runs" if getattr(project,"structure_runs",[]) else "not_run"},
             "counts":counts,"endpoints":endpoints,"sources":sources,"pharmacology_values":pharmacology,
             "unresolved_values":unresolved,"excluded_context_counts":dict(sorted(excluded.items())),"study_plan":plan,
             "registration_facts":[deepcopy(x) for x in case.get("observations",[]) if x["kind"]=="study_registration"],
             "missing_data_facts":[deepcopy(x) for x in case.get("observations",[]) if x["kind"]=="missing_data"],
             "source_snapshot_sha256":_digest({"findings":findings,"structured_references":case}),
             "limitations":list(dict.fromkeys([*case.get("limitations", []),
                 "원문 관찰은 인과관계나 제품 안전성의 확인이 아닙니다. / Source observations do not establish causality or product safety.",
                 "R0-R5는 근거 사용범위이며 독성·안전 등급이 아닙니다. / R0-R5 are evidence-use roles, not toxicity or safety grades.",
                 "등록 인원은 독성 발생률의 분석 분모가 아닙니다. / Registry enrollment is not an adverse-event analysis denominator.",
                 "문서·구간·주장·식별 연구 수를 독립 실험 수로 합산하지 않습니다. / Counts do not establish independent experiments."])),
             "readiness":readiness,"scientific_review_status":"not_approved_by_this_projection"}
    summary["summary_sha256"]=_digest(summary)
    return summary
