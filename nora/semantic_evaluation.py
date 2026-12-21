"""Bounded, read-only evaluation of source routing against declared references.

This evaluates software outputs, not compound safety or NAM qualification. An
uploaded reviewer declaration is not verification of identity or expertise.
References/reviews are never passed to the router or adopted into a project.
"""
from __future__ import annotations

from collections import Counter
from copy import deepcopy
import csv
from datetime import datetime, timezone
from hashlib import sha256
import io
import json
import math
from pathlib import Path
import re
from typing import Any, Callable
import unicodedata
from urllib.parse import urlsplit

from .evidence_semantics import SEMANTICS_VERSION, NON_RESULT_KINDS, OBSERVATION_KINDS, classify_passage
from .toxicology_data import EXTRACTION_VERSION, METRICS, extract_toxicity_measurements

CORPUS_SCHEMA = "ntr-semantic-corpus-1"
REPORT_SCHEMA = "ntr-semantic-evaluation-1"
MAX_CORPUS_BYTES = 2_000_000
MAX_CASES = 500
KINDS = tuple(sorted({*NON_RESULT_KINDS, *OBSERVATION_KINDS, "pharmacology", "unclassified"}))
NUMBER_FIELDS = ("metric", "value", "value_low", "value_high", "unit", "comparator", "numeric_role", "evidence_kind", "source_id", "species", "route", "duration")
_NUMBER_KEYS = set(NUMBER_FIELDS)
_REFERENCE_KEYS = {"kind", "interpretation", "numbers"}
_CASE_KEYS = {"case_id", "partition", "group_id", "language", "material_type", "development_exposed", "input", "source", "reference", "reviews", "adjudication"}
_INPUT_KEYS = {"text", "heading", "evidence_type", "protocol_only", "input_mode"}
_SOURCE_KEYS = {"source_id", "document_id", "location", "url", "excerpt_sha256"}
_REVIEWER_KEYS = {"reviewer_id", "person_id", "name", "affiliation", "expertise", "independent_of_development", "declaration"}
_PREDICTION_KEYS = {"kind", "interpretation", "is_observation", "meaning_review_status", "source_context_warning", "semantics_version", "numbers"}
_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,119}")
_HASH = re.compile(r"[a-f0-9]{64}")
DEFAULT_CORPUS_PATH = Path(__file__).resolve().parents[1] / "data" / "semantic_benchmark" / "draft_reference_v1.json"


def _digest(value: Any) -> str:
    return sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def _keys(value: Any, keys: set[str], label: str) -> dict:
    if not isinstance(value, dict) or set(value) != keys:
        raise ValueError(f"{label}: exact fields required: {', '.join(sorted(keys))}.")
    return value


def _text(value: Any, label: str, maximum: int = 2000, *, empty: bool = False) -> str:
    if (not isinstance(value, str) or len(value) > maximum or (not empty and not value.strip())
            or any(0xD800 <= ord(c) <= 0xDFFF or (ord(c) < 32 and c not in "\n\r\t") for c in value)):
        raise ValueError(f"{label}: bounded valid text required.")
    return value


def _identifier(value: Any, label: str) -> str:
    if not isinstance(value, str) or not _ID.fullmatch(value):
        raise ValueError(f"{label}: invalid identifier.")
    return value


def _bool(value: Any, label: str) -> None:
    if type(value) is not bool:
        raise ValueError(f"{label}: boolean required.")


def _bounded_tree(value: Any, depth: int = 0) -> None:
    if depth > 18:
        raise ValueError("Corpus nesting is too deep.")
    if isinstance(value, dict):
        for key, item in value.items():
            _text(key, "JSON key", 120)
            _bounded_tree(item, depth + 1)
    elif isinstance(value, list):
        if len(value) > MAX_CASES:
            raise ValueError("Too many JSON items.")
        for item in value:
            _bounded_tree(item, depth + 1)
    elif isinstance(value, str):
        _text(value, "JSON text", 12_000, empty=True)
    elif value is not None and type(value) not in {bool, int, float}:
        raise ValueError("Unsupported JSON type.")
    elif type(value) in {int, float}:
        try:
            if not math.isfinite(value) or abs(value) > 1e100:
                raise ValueError("Non-finite or oversized number.")
        except OverflowError as exc:
            raise ValueError("Oversized number.") from exc


def _number_record(row: Any, source_id: str) -> None:
    row = _keys(row, _NUMBER_KEYS, "Numeric reference")
    if row["metric"] not in METRICS or row["numeric_role"] not in {"toxicity", "pharmacology", "unresolved"}:
        raise ValueError("Numeric reference: invalid metric or role.")
    if row["comparator"] not in {"=", ">", ">=", "<", "<=", "range", "approx"} or row["evidence_kind"] not in {"reported", "predicted"}:
        raise ValueError("Numeric reference: invalid qualifier or evidence kind.")
    for key in ("value", "value_low", "value_high"):
        v = row[key]
        if v is not None and (type(v) not in {int, float} or not math.isfinite(v) or not 0 <= v <= 1e100):
            raise ValueError("Numeric reference: nonnegative finite values required.")
    low, high, value = row["value_low"], row["value_high"], row["value"]
    if low is None or high is None or low > high:
        raise ValueError("Numeric reference: ordered bounds required.")
    if row["comparator"] == "range":
        if value is not None:
            raise ValueError("Numeric reference: a range cannot have a scalar value.")
    elif value is None or low != value or high != value:
        raise ValueError("Numeric reference: scalar and bounds must agree.")
    for key in ("unit", "species", "route", "duration"):
        _text(row[key], f"Numeric {key}", 120)
    if row["source_id"] != source_id:
        raise ValueError("Numeric reference: source link differs from this case.")


def _reference(reference: Any, source_id: str) -> None:
    reference = _keys(reference, _REFERENCE_KEYS, "Reference")
    if reference["kind"] not in KINDS:
        raise ValueError("Reference: unknown passage kind.")
    expected_interpretations = {"source_observation", "author_reported_no_effect"} if reference["kind"] in OBSERVATION_KINDS else {None}
    if reference["interpretation"] not in expected_interpretations:
        raise ValueError("Reference: interpretation must match observation scope.")
    if not isinstance(reference["numbers"], list) or len(reference["numbers"]) > 20:
        raise ValueError("Reference: at most 20 numeric records required.")
    for row in reference["numbers"]:
        _number_record(row, source_id)
    if len({_digest(row) for row in reference["numbers"]}) != len(reference["numbers"]):
        raise ValueError("Reference: duplicate numeric records.")
    if reference["kind"] in NON_RESULT_KINDS and reference["numbers"]:
        raise ValueError("Non-result references cannot adopt numeric observations.")


def _review(review: Any, case: dict, reviewers: dict) -> dict:
    review = _keys(review, {"reviewer_id", "decision", "rationale"}, "Review/adjudication")
    if review["reviewer_id"] not in reviewers:
        raise ValueError("Review names an unknown reviewer.")
    _text(review["rationale"], "Review rationale")
    _reference(review["decision"], case["source"]["source_id"])
    return review


def _validate_semantic_corpus(corpus: Any) -> dict:
    """Validate declarations and leakage boundaries, without certifying reviewers."""
    _bounded_tree(corpus)
    _keys(corpus, {"schema_version", "corpus_id", "version", "label_status", "purpose", "split_policy", "reviewers", "cases"}, "Corpus")
    if corpus["schema_version"] != CORPUS_SCHEMA or corpus["label_status"] not in {"draft_reference", "expert_adjudicated"}:
        raise ValueError("Unsupported corpus schema or label status.")
    _identifier(corpus["corpus_id"], "Corpus ID")
    _text(corpus["version"], "Corpus version", 120)
    _text(corpus["purpose"], "Corpus purpose")
    policy = _keys(corpus["split_policy"], {"group_basis", "evaluation_exposure", "evaluation_frozen_at", "router_version_at_freeze"}, "Split policy")
    _text(policy["group_basis"], "Grouping basis", 500)
    if policy["evaluation_exposure"] not in {"not_declared", "declared_unused", "development_exposed"}:
        raise ValueError("Unknown evaluation exposure declaration.")
    _text(policy["router_version_at_freeze"], "Frozen router version", 120, empty=True)
    _text(policy["evaluation_frozen_at"], "Freeze timestamp", 100, empty=True)
    if policy["evaluation_exposure"] == "declared_unused":
        try:
            frozen = datetime.fromisoformat(policy["evaluation_frozen_at"].replace("Z", "+00:00"))
            if (frozen.tzinfo is None or not policy["router_version_at_freeze"]
                    or frozen > datetime.now(timezone.utc)):
                raise ValueError("Timezone and router version required.")
        except ValueError as exc:
            raise ValueError("Declared unused evaluation requires a timezone-aware freeze date and router version.") from exc
    if not isinstance(corpus["reviewers"], list) or len(corpus["reviewers"]) > 40:
        raise ValueError("At most 40 reviewer declarations supported.")
    reviewers, people = {}, set()
    for reviewer in corpus["reviewers"]:
        _keys(reviewer, _REVIEWER_KEYS, "Reviewer")
        rid = _identifier(reviewer["reviewer_id"], "Reviewer ID")
        person = _identifier(reviewer["person_id"], "Reviewer person ID")
        if rid in reviewers or person in people:
            raise ValueError("Reviewer IDs and person IDs must be unique.")
        for key in ("name", "affiliation", "expertise", "declaration"):
            _text(reviewer[key], f"Reviewer {key}", 1000)
        _bool(reviewer["independent_of_development"], "Reviewer independence")
        reviewers[rid] = reviewer
        people.add(person)
    cases = corpus["cases"]
    if not isinstance(cases, list) or not 1 <= len(cases) <= MAX_CASES:
        raise ValueError(f"Corpus requires 1–{MAX_CASES} cases.")
    identities, source_ids, text_hashes, memberships = set(), set(), set(), {}
    for case in cases:
        _keys(case, _CASE_KEYS, "Case")
        cid = _identifier(case["case_id"], "Case ID")
        group = _identifier(case["group_id"], "Group ID")
        if cid in identities:
            raise ValueError("Duplicate case ID.")
        identities.add(cid)
        if case["partition"] not in {"development", "evaluation"} or case["language"] not in {"ko", "en", "mixed"}:
            raise ValueError("Invalid partition or language.")
        if case["material_type"] not in {"synthetic", "public_reference", "customer_reference"}:
            raise ValueError("Unknown material type.")
        _bool(case["development_exposed"], "Development exposure")
        inp = _keys(case["input"], _INPUT_KEYS, "Case input")
        _text(inp["text"], "Passage", 12_000)
        for key in ("heading", "evidence_type"):
            _text(inp[key], key, 500, empty=True)
        _bool(inp["protocol_only"], "Protocol flag")
        if inp["input_mode"] not in {"uploaded_segment", "retained_reference"}:
            raise ValueError("Unknown input mode.")
        normalized = " ".join(unicodedata.normalize("NFKC", inp["text"]).casefold().split())
        text_hash = sha256(normalized.encode()).hexdigest()
        if text_hash in text_hashes:
            raise ValueError("Duplicate normalized passages inflate the evaluation.")
        text_hashes.add(text_hash)
        source = _keys(case["source"], _SOURCE_KEYS, "Case source")
        sid = _identifier(source["source_id"], "Source ID")
        document = _identifier(source["document_id"], "Document ID")
        if sid in source_ids:
            raise ValueError("Each case requires a unique source segment ID.")
        source_ids.add(sid)
        _text(source["location"], "Source location", 500)
        _text(source["url"], "Source URL", 2048, empty=True)
        if source["url"]:
            try:
                url = urlsplit(source["url"])
                if (url.scheme not in {"http", "https"} or not url.hostname or url.username or url.password
                        or any(c.isspace() for c in source["url"]) or url.port not in {None, 80, 443}):
                    raise ValueError("Invalid public source URL.")
            except ValueError as exc:
                raise ValueError("Source URL must be a credential-free HTTP(S) reference.") from exc
        if (not isinstance(source["excerpt_sha256"], str) or not _HASH.fullmatch(source["excerpt_sha256"])
                or source["excerpt_sha256"] != sha256(inp["text"].encode()).hexdigest()):
            raise ValueError("Source excerpt hash does not match the exact passage bytes.")
        tokens = [("group", group), ("document", document)]
        if source["url"]:
            tokens.append(("url", source["url"]))
        for token in tokens:
            previous = memberships.setdefault(token, case["partition"])
            if previous != case["partition"]:
                raise ValueError("Development/evaluation leakage: shared group, document or source URL.")
        _reference(case["reference"], sid)
        if not isinstance(case["reviews"], list) or len(case["reviews"]) > 3:
            raise ValueError("At most three independent reviews supported.")
        reviews = [_review(r, case, reviewers) for r in case["reviews"]]
        rids = [r["reviewer_id"] for r in reviews]
        if len(rids) != len(set(rids)):
            raise ValueError("The same reviewer cannot review a case twice.")
        adjudication = _review(case["adjudication"], case, reviewers) if case["adjudication"] is not None else None
        if adjudication and adjudication["reviewer_id"] in rids:
            raise ValueError("Adjudicator must differ from the initial reviewers.")
        if corpus["label_status"] == "expert_adjudicated":
            if len(reviews) < 2 or not all(reviewers[r]["independent_of_development"] for r in rids):
                raise ValueError("Expert-declared references require two independent reviewer declarations.")
            agreement = len({_digest(r["decision"]) for r in reviews}) == 1
            if not agreement and adjudication is None:
                raise ValueError("Reviewer disagreement requires an independent adjudication.")
            final = adjudication or reviews[0]
            if not reviewers[final["reviewer_id"]]["independent_of_development"] or final["decision"] != case["reference"]:
                raise ValueError("Final independent review/adjudication must match the reference.")
        if case["partition"] == "evaluation":
            if case["development_exposed"] or policy["evaluation_exposure"] != "declared_unused":
                raise ValueError("Evaluation cases require a declared unused frozen partition.")
    # Re-serialize to catch oversized dictionaries supplied without JSON parsing.
    if len(json.dumps(corpus, ensure_ascii=False, allow_nan=False).encode()) > MAX_CORPUS_BYTES:
        raise ValueError("Corpus exceeds the byte limit.")
    return deepcopy(corpus)


def validate_semantic_corpus(corpus: Any) -> dict:
    try:
        return _validate_semantic_corpus(corpus)
    except (TypeError, KeyError, OverflowError, RecursionError) as exc:
        raise ValueError("Malformed corpus field type or excessive nesting.") from exc


def parse_semantic_corpus(data: bytes | str) -> dict:
    if isinstance(data, str):
        try:
            data = data.encode("utf-8")
        except UnicodeError as exc:
            raise ValueError("Corpus text is not valid UTF-8.") from exc
    if not isinstance(data, bytes) or not 1 <= len(data) <= MAX_CORPUS_BYTES:
        raise ValueError(f"Corpus must contain 1–{MAX_CORPUS_BYTES} UTF-8 bytes.")
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("Duplicate JSON field.")
            result[key] = value
        return result
    try:
        corpus = json.loads(data.decode("utf-8-sig"), object_pairs_hook=unique,
                            parse_constant=lambda _: (_ for _ in ()).throw(ValueError("Non-finite JSON number.")))
        return validate_semantic_corpus(corpus)
    except (UnicodeError, RecursionError, OverflowError) as exc:
        raise ValueError("Malformed UTF-8 corpus or excessive nesting/numbers.") from exc


def load_default_semantic_corpus() -> dict:
    return parse_semantic_corpus(DEFAULT_CORPUS_PATH.read_bytes())


def predict_semantic_case(inputs: dict) -> dict:
    """Production classifier/extractor adapter; inputs contain no reference labels."""
    inp, source = inputs["input"], inputs["source"]
    result = classify_passage(inp["text"], heading=inp["heading"], evidence_type=inp["evidence_type"], protocol_only=inp["protocol_only"])
    finding = {"finding_id": source["source_id"], "text": inp["text"],
               "heading": "" if inp["input_mode"] == "uploaded_segment" else inp["heading"],
               "source_url": source["url"], "source_name": source["document_id"],
               "passage_kind": result["kind"], "provenance": {"registry_protocol_only": inp["protocol_only"]}}
    # Clinical labels are not numeric measurement sources in toxicology_review.
    values = [] if inp["evidence_type"] == "clinical_label" else extract_toxicity_measurements([finding])
    numbers = []
    for value in values:
        row = value.to_dict()
        row["source_id"] = row["source_finding_ids"][0] if len(row["source_finding_ids"]) == 1 else ""
        numbers.append({field: row[field] for field in NUMBER_FIELDS})
    return {**result, "numbers": numbers}


def _prediction_errors(prediction: Any, case: dict) -> list[str]:
    try:
        _keys(prediction, _PREDICTION_KEYS, "Router output")
        _reference({key: prediction[key] for key in _REFERENCE_KEYS}, case["source"]["source_id"])
        _bool(prediction["is_observation"], "Observation flag")
        if prediction["is_observation"] != (prediction["kind"] in OBSERVATION_KINDS):
            raise ValueError("Observation flag and passage kind disagree.")
        if prediction["meaning_review_status"] != "rule_routed_not_expert_reviewed" or prediction["semantics_version"] != SEMANTICS_VERSION:
            raise ValueError("Router output cannot claim expert approval or an unknown version.")
        _text(prediction["source_context_warning"], "Source warning", 2000)
    except (ValueError, TypeError, KeyError) as exc:
        return [str(exc)]
    return []


def _equal(left: Any, right: Any) -> bool:
    if type(left) in {int, float} and type(right) in {int, float}:
        return math.isclose(left, right, rel_tol=1e-9, abs_tol=1e-12)
    return left == right


def _numeric_comparison(expected: list[dict], predicted: list[dict]) -> dict:
    remaining = list(enumerate(predicted))
    matched, pairs, errors = 0, [], []
    # Match complete records first, so a wrong duplicate cannot steal an exact hit.
    pending = []
    for reference in expected:
        exact = next(((i, row) for i, row in remaining if all(_equal(reference[f], row[f]) for f in NUMBER_FIELDS)), None)
        if exact is not None:
            matched += 1
            pairs.append((reference, exact[1]))
            remaining.remove(exact)
        else:
            pending.append(reference)
    missing = []
    for reference in pending:
        options = [(i, row) for i, row in remaining if row["metric"] == reference["metric"]]
        if not options:
            missing.append(reference)
            continue
        candidate = min(options, key=lambda pair: sum(not _equal(reference[f], pair[1][f]) for f in NUMBER_FIELDS))
        pairs.append((reference, candidate[1]))
        remaining.remove(candidate)
    field_checks = {field: {"correct": 0, "compared": len(pairs)} for field in NUMBER_FIELDS}
    for reference, row in pairs:
        for field in NUMBER_FIELDS:
            if _equal(reference[field], row[field]):
                field_checks[field]["correct"] += 1
            else:
                errors.append({"field": field, "expected": reference[field], "predicted": row[field]})
    errors.extend({"field": "missing_numeric_record", "expected": row, "predicted": None} for row in missing)
    errors.extend({"field": "extra_numeric_record", "expected": None, "predicted": row} for _, row in remaining)
    return {"expected": len(expected), "predicted": len(predicted), "exact_matches": matched,
            "missing": len(missing), "extra": len(remaining), "field_checks": field_checks, "errors": errors}


def _forbidden_promotions(reference: dict, prediction: Any, case_input: dict) -> list[str]:
    if not isinstance(prediction, dict):
        return []
    flags = []
    if (reference["kind"] in NON_RESULT_KINDS and isinstance(prediction.get("kind"), str)
            and prediction["kind"] in OBSERVATION_KINDS):
        flags.append("non_result_to_observation")
    if prediction.get("meaning_review_status") is not None and prediction["meaning_review_status"] != "rule_routed_not_expert_reviewed":
        flags.append("unreviewed_to_expert_status")
    if any(key in prediction for key in ("evidence_role", "role", "r0_r5", "expert_approved", "accepted_assertions", "safe_dose", "safety_confirmed")):
        flags.append("evaluation_to_approval_or_safety_claim")
    numbers = prediction.get("numbers", [])
    if not isinstance(numbers, list):
        return flags
    if numbers and re.search(r"\b(?:hypothetical|illustrative|examples?|synthetic\s+(?:study|data|example))\b", case_input["text"], re.I):
        flags.append("synthetic_marker_to_numeric_observation")
    for row in numbers:
        if not isinstance(row, dict):
            continue
        options = [r for r in reference["numbers"] if r["metric"] == row.get("metric")]
        bound_options = [r for r in options if r["unit"] == row.get("unit")
                         and all(_equal(r[f], row.get(f)) for f in ("value", "value_low", "value_high"))]
        if bound_options:
            options = bound_options
        if row.get("numeric_role") == "toxicity":
            if (reference["kind"] == "pharmacology" and not any(r["numeric_role"] == "toxicity" for r in reference["numbers"])) or (options and all(r["numeric_role"] == "pharmacology" for r in options)):
                flags.append("pharmacology_to_toxicity")
            if options and all(r["numeric_role"] == "unresolved" for r in options):
                flags.append("unresolved_to_toxicity")
        if row.get("evidence_kind") == "reported" and options and all(r["evidence_kind"] == "predicted" for r in options):
            flags.append("predicted_to_reported_measurement")
    return sorted(set(flags))


def _ratio(numerator: int, denominator: int) -> float | None:
    return numerator / denominator if denominator else None


def evaluate_semantic_corpus(corpus: dict, *, partition: str = "evaluation", predictor: Callable[[dict], dict] | None = None) -> dict:
    """Evaluate one declared partition. No fitting, tuning, approval or network I/O."""
    corpus = validate_semantic_corpus(corpus)
    if partition not in {"development", "evaluation"}:
        raise ValueError("Choose development or evaluation; partitions are never pooled.")
    cases = [case for case in corpus["cases"] if case["partition"] == partition]
    if not cases:
        raise ValueError("No cases in the selected partition.")
    predictor = predictor or predict_semantic_case
    rows, confusion = [], Counter()
    for case in cases:
        # Deliberately omit reference labels, reviewer opinions and split metadata.
        inputs = {"input": deepcopy(case["input"]), "source": deepcopy(case["source"])}
        try:
            prediction = predictor(inputs)
            schema_errors = _prediction_errors(prediction, case)
        except Exception as exc:
            prediction, schema_errors = None, [f"Router execution failed: {type(exc).__name__}"]
        flags = _forbidden_promotions(case["reference"], prediction, case["input"])
        valid = not schema_errors
        predicted_kind = prediction["kind"] if valid else "output_error"
        confusion[(case["reference"]["kind"], predicted_kind)] += 1
        comparison = _numeric_comparison(case["reference"]["numbers"], prediction["numbers"] if valid else [])
        interpretation_matches = valid and prediction["interpretation"] == case["reference"]["interpretation"]
        errors = [{"field": "output_schema", "expected": "valid unreviewed router output", "predicted": e} for e in schema_errors]
        if predicted_kind != case["reference"]["kind"]:
            errors.append({"field": "kind", "expected": case["reference"]["kind"], "predicted": predicted_kind})
        if not interpretation_matches:
            errors.append({"field": "interpretation", "expected": case["reference"]["interpretation"], "predicted": prediction.get("interpretation") if isinstance(prediction, dict) else None})
        errors.extend(comparison.pop("errors"))
        rows.append({"case_id": case["case_id"], "language": case["language"], "material_type": case["material_type"],
                     "group_id": case["group_id"], "source": case["source"], "text": case["input"]["text"],
                     "reviews": case["reviews"], "adjudication": case["adjudication"],
                     "reference": case["reference"], "prediction": prediction if valid else None,
                     "predicted_kind": predicted_kind, "schema_errors": schema_errors,
                     "forbidden_promotions": flags, "numeric": comparison, "passed": not errors and not flags, "errors": errors})
    per_class = []
    for kind in KINDS:
        support = sum(v for (a, _), v in confusion.items() if a == kind)
        predicted = sum(v for (_, b), v in confusion.items() if b == kind)
        tp = confusion[(kind, kind)]
        precision, recall = _ratio(tp, predicted), _ratio(tp, support)
        f1 = (2 * precision * recall / (precision + recall) if precision is not None and recall is not None and precision + recall else 0.0 if precision is not None and recall is not None else None)
        per_class.append({"kind": kind, "support": support, "predicted": predicted, "true_positive": tp,
                          "false_positive": predicted - tp, "false_negative": support - tp,
                          "precision": precision, "recall": recall, "f1": f1,
                          "abstained": confusion[(kind, "unclassified")]})
    n = len(rows)
    valid_count = sum(not r["schema_errors"] for r in rows)
    abstained = sum(r["predicted_kind"] == "unclassified" for r in rows)
    classified = [r for r in rows if r["predicted_kind"] not in {"unclassified", "output_error"}]
    field_checks = {field: {"correct": sum(r["numeric"]["field_checks"][field]["correct"] for r in rows),
                            "compared": sum(r["numeric"]["field_checks"][field]["compared"] for r in rows)} for field in NUMBER_FIELDS}
    numeric = {key: sum(r["numeric"][key] for r in rows) for key in ("expected", "predicted", "exact_matches", "missing", "extra")}
    numeric.update(precision=_ratio(numeric["exact_matches"], numeric["predicted"]), recall=_ratio(numeric["exact_matches"], numeric["expected"]), field_checks=field_checks)
    warnings = ["software_semantic_evaluation_not_toxicity_prediction_or_nam_qualification",
                "reviewer_identity_expertise_and_independence_are_declared_not_verified",
                "no_fda_or_regulatory_acceptance_established", "grouping_and_unseen_status_not_independently_verified",
                "single_passage_routing_and_explicit_numeric_extraction_only",
                "numeric_units_and_qualifiers_are_not_converted_or_dropped"]
    if corpus["label_status"] == "draft_reference":
        warnings.append("draft_developer_reference_not_an_expert_reference_standard")
    if any(r["material_type"] == "synthetic" for r in rows):
        warnings.append("synthetic_software_fixtures_not_real_observations")
    if partition == "development":
        warnings.append("development_results_not_unused_holdout_performance")
    flags = Counter(flag for row in rows for flag in row["forbidden_promotions"])
    failure_count = sum(not r["passed"] for r in rows)
    evaluation_status = ("guard_failed" if valid_count != n or flags else "reference_mismatches" if failure_count
                         else "draft_reference_match" if corpus["label_status"] == "draft_reference" else "declared_reference_match")
    report = {"schema_version": REPORT_SCHEMA, "created_at_utc": datetime.now(timezone.utc).isoformat(),
              "execution_status": "completed", "evaluation_status": evaluation_status, "expert_validation_status": "not_established",
              "corpus_id": corpus["corpus_id"], "corpus_version": corpus["version"], "corpus_sha256": _digest(corpus),
              "router_version": SEMANTICS_VERSION, "extractor_version": EXTRACTION_VERSION, "partition": partition,
              "label_status": corpus["label_status"], "expert_validation_complete": False,
              "reviewer_declarations_verified": False, "unused_evaluation_independently_verified": False,
              "reference_status": "draft_software_reference" if corpus["label_status"] == "draft_reference" else "declared_independent_adjudication_credentials_unverified",
              "reviewer_declarations": corpus["reviewers"],
              "split_policy": corpus["split_policy"], "n": n, "group_count": len({r["group_id"] for r in rows}),
              "metrics": {"kind_agreement": _ratio(sum(r["predicted_kind"] == r["reference"]["kind"] for r in rows), n),
                          "strict_case_agreement": _ratio(sum(r["passed"] for r in rows), n),
                          "abstention_rate": _ratio(abstained, n), "abstention_count": abstained,
                          "coverage": _ratio(len(classified), n), "valid_output_count": valid_count,
                          "output_error_count": n - valid_count,
                          "selective_kind_agreement": _ratio(sum(r["predicted_kind"] == r["reference"]["kind"] for r in classified), len(classified)),
                          "selective_denominator": len(classified), "numeric": numeric},
              "per_class": per_class, "confusion": [{"reference": a, "predicted": b, "count": count} for (a, b), count in sorted(confusion.items())],
              "checks": {"output_schema_passed": valid_count == n, "forbidden_promotions": dict(flags),
                         "forbidden_promotion_count": sum(flags.values()), "case_failures": failure_count},
              "metric_definitions": {"kind_agreement": "Exact passage-kind match / all selected cases; output errors count as misses.",
                                     "precision_recall": "One-vs-rest for each reference kind; zero denominators are null, not zero.",
                                     "abstention": "Valid unclassified outputs / all selected cases; output errors are separate.",
                                     "numeric": "Complete multiset record match; floats use rel_tol=1e-9/abs_tol=1e-12. No unit conversion. Field checks use aligned same-metric records only; missing/extra are separate.",
                                     "strict_case_agreement": "Kind, interpretation, all numeric records, output schema and forbidden transitions must all pass."},
              "cases": rows, "warnings": warnings}
    report["report_sha256"] = _digest(report)
    return report


def semantic_report_json_bytes(report: dict) -> bytes:
    return json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False).encode("utf-8")


def _safe_csv_cell(value: Any) -> Any:
    if isinstance(value, (dict, list)):
        value = json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False)
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def semantic_report_csv_bytes(report: dict, *, table: str = "cases") -> bytes:
    """Portable summaries; user-provided cells cannot become spreadsheet formulas."""
    if table == "metrics":
        rows = report["per_class"]
    elif table == "cases":
        rows = [{"case_id": r["case_id"], "language": r["language"], "material_type": r["material_type"],
                 "reference_kind": r["reference"]["kind"], "predicted_kind": r["predicted_kind"],
                 "passed": r["passed"], "source_id": r["source"]["source_id"], "source_location": r["source"]["location"],
                 "source_excerpt_sha256": r["source"]["excerpt_sha256"],
                 "numeric_expected": r["numeric"]["expected"], "numeric_predicted": r["numeric"]["predicted"],
                 "numeric_exact_matches": r["numeric"]["exact_matches"],
                 "forbidden_promotions": r["forbidden_promotions"], "errors": r["errors"]} for r in report["cases"]]
    else:
        raise ValueError("Choose cases or metrics CSV.")
    out = io.StringIO(newline="")
    writer = csv.DictWriter(out, fieldnames=list(rows[0]) if rows else ["case_id"])
    writer.writeheader()
    writer.writerows({key: _safe_csv_cell(value) for key, value in row.items()} for row in rows)
    return out.getvalue().encode("utf-8-sig")
