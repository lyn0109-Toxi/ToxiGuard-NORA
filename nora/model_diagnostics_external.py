"""Offline external-evaluation preparation; never declares validation complete.

A frozen, reviewer-declared protocol precedes CSV evaluation. This is a local
software workflow, not a preregistration service or proof that labels were
blinded. Independent data, reference labels and study provenance need review.
"""
from __future__ import annotations

import csv
from datetime import datetime, timezone
from hashlib import sha256
import io
import json
from pathlib import Path
import re

import pandas as pd

from .classification_validation import MAX_ROWS, evaluate_binary_predictions, parse_binary_csv
from .model_diagnostics import MODEL_ENDPOINTS

PROTOCOL_SCHEMA = "ntr-external-model-protocol-1"
REPORT_SCHEMA = "ntr-external-model-evaluation-1"
CSV_COLUMNS = ("sample_id", "group_id", "smiles", "y_true", "source_id")
SPEC_KEYS = {"endpoint", "context_of_use", "source_dataset", "reference_standard", "positive_label_definition",
             "negative_label_definition", "independence_basis", "reviewer", "data_kind",
             "labels_blinded_at_freeze", "threshold_not_selected_using_evaluation_labels"}
MAX_CSV_BYTES = 2_000_000


def _json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(",", ":"))


def _hash(value):
    return sha256(_json(value).encode()).hexdigest()


def strict_json(data: bytes) -> dict:
    if not isinstance(data, bytes) or len(data) > 100_000:
        raise ValueError("Protocol JSON must be at most 100 KB.")
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("Duplicate protocol JSON key.")
            result[key] = value
        return result
    try:
        result = json.loads(data.decode("utf-8-sig"), object_pairs_hook=unique,
                            parse_constant=lambda _: (_ for _ in ()).throw(ValueError("Non-finite protocol value.")))
    except (UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise ValueError("Invalid UTF-8 protocol JSON.") from exc
    if not isinstance(result, dict):
        raise ValueError("Protocol must be a JSON object.")
    return result


def protocol_spec_template(endpoint="liver") -> dict:
    if endpoint not in MODEL_ENDPOINTS:
        raise ValueError("Only liver, cardiac and kidney models are supported.")
    return {"endpoint": endpoint, "context_of_use": "REQUIRED: specific intended screening use and population/chemistry",
            "source_dataset": "REQUIRED: independently obtained source/version and acquisition provenance",
            "reference_standard": "REQUIRED: how independent reference labels were established",
            "positive_label_definition": "REQUIRED: explicit positive reference definition compatible with the model target",
            "negative_label_definition": "REQUIRED: explicit negative reference definition; absence of data is not negative",
            "independence_basis": "REQUIRED: independence from model development, benchmark sources and threshold selection",
            "reviewer": "REQUIRED: accountable reviewer", "data_kind": "real_external",
            "labels_blinded_at_freeze": False, "threshold_not_selected_using_evaluation_labels": False}


def _validate_spec(spec):
    if not isinstance(spec, dict) or set(spec) != SPEC_KEYS or spec.get("endpoint") not in MODEL_ENDPOINTS:
        raise ValueError("Protocol specification keys or endpoint are invalid.")
    for key in SPEC_KEYS - {"endpoint", "data_kind", "labels_blinded_at_freeze", "threshold_not_selected_using_evaluation_labels"}:
        value = spec[key]
        if not isinstance(value, str) or not value.strip() or len(value) > 4000 or value.lstrip().startswith("REQUIRED:") or any(ord(c) < 32 and c not in "\n\t" for c in value):
            raise ValueError(f"Provide a concrete protocol field: {key}.")
    if spec["data_kind"] not in {"real_external", "synthetic_software_fixture"}:
        raise ValueError("Declare real_external or synthetic_software_fixture data.")
    if spec["labels_blinded_at_freeze"] is not True or spec["threshold_not_selected_using_evaluation_labels"] is not True:
        raise ValueError("Reviewer must declare blinded labels at freeze and no threshold selection on evaluation labels.")


def _packaged_model(endpoint):
    # Reuse the engine's checksum, exact runtime and feature-policy boundary.
    from .structure_prediction import _load_model
    loaded = _load_model(endpoint)
    if loaded is None:
        raise ValueError("A verified packaged model is required.")
    return loaded


def freeze_external_protocol(spec: dict) -> dict:
    """No evaluation CSV is read here. The current packaged threshold is fixed."""
    _validate_spec(spec)
    model, digest = _packaged_model(spec["endpoint"])
    threshold = model["holdout_metrics"]["threshold"]
    if type(threshold) not in {float, int} or threshold != .5:
        raise ValueError("This protocol path supports only the prespecified packaged threshold 0.5.")
    protocol = {"schema_version": PROTOCOL_SCHEMA, "spec": dict(spec),
                "frozen_at_utc": datetime.now(timezone.utc).isoformat(), "threshold": threshold,
                "model_id": model["model_id"], "model_version": model["model_version"], "model_sha256": digest,
                "prediction_code_sha256": sha256(Path(__file__).with_name("structure_prediction.py").read_bytes()).hexdigest(),
                "standardization_version": model["standardization_version"], "grouping_version": model["grouping_version"],
                "bootstrap_resamples": 500, "seed": 20261214,
                "status": "prepared_not_validated",
                "preregistration_verified": False, "independence_verified": False}
    protocol["protocol_sha256"] = _hash(protocol)
    return protocol


def validate_external_protocol(protocol: dict) -> tuple[dict, str]:
    keys = {"schema_version", "spec", "frozen_at_utc", "threshold", "model_id", "model_version", "model_sha256",
            "prediction_code_sha256",
            "standardization_version", "grouping_version", "bootstrap_resamples", "seed", "status",
            "preregistration_verified", "independence_verified", "protocol_sha256"}
    if not isinstance(protocol, dict) or set(protocol) != keys or protocol.get("schema_version") != PROTOCOL_SCHEMA:
        raise ValueError("Invalid frozen protocol schema.")
    _validate_spec(protocol["spec"])
    if protocol["protocol_sha256"] != _hash({k: v for k, v in protocol.items() if k != "protocol_sha256"}):
        raise ValueError("Protocol hash changed; do not change the threshold after evaluation.")
    try:
        frozen = datetime.fromisoformat(protocol["frozen_at_utc"])
        if frozen.tzinfo is None or frozen > datetime.now(timezone.utc):
            raise ValueError("Invalid protocol freeze time.")
    except (TypeError, ValueError) as exc:
        raise ValueError("Protocol requires a valid past timezone-aware freeze time.") from exc
    if (protocol["threshold"] != .5 or type(protocol["threshold"]) not in {int, float}
            or type(protocol["bootstrap_resamples"]) is not int or protocol["bootstrap_resamples"] != 500
            or type(protocol["seed"]) is not int or protocol["seed"] != 20261214
            or protocol["status"] != "prepared_not_validated" or protocol["preregistration_verified"] is not False
            or protocol["independence_verified"] is not False):
        raise ValueError("Frozen protocol settings are not supported.")
    model, digest = _packaged_model(protocol["spec"]["endpoint"])
    if protocol["prediction_code_sha256"] != sha256(Path(__file__).with_name("structure_prediction.py").read_bytes()).hexdigest():
        raise ValueError("Frozen protocol does not match the current prediction code.")
    for key, actual in (("model_sha256", digest), ("model_id", model["model_id"]), ("model_version", model["model_version"]),
                        ("standardization_version", model["standardization_version"]), ("grouping_version", model["grouping_version"])):
        if protocol[key] != actual:
            raise ValueError("Frozen protocol does not match the current model artifact/policy.")
    return model, digest


def parse_external_csv(data: bytes) -> pd.DataFrame:
    if not isinstance(data, bytes) or not data or len(data) > MAX_CSV_BYTES:
        raise ValueError("External CSV must be nonempty and at most 2 MB.")
    try:
        rows = list(csv.reader(io.StringIO(data.decode("utf-8-sig")), strict=True))
    except (UnicodeError, csv.Error) as exc:
        raise ValueError("External CSV must be valid UTF-8 CSV.") from exc
    if not rows or tuple(rows[0]) != CSV_COLUMNS:
        raise ValueError("Exact CSV columns/order required: " + ",".join(CSV_COLUMNS))
    if not 1 <= len(rows) - 1 <= MAX_ROWS or any(len(row) != len(CSV_COLUMNS) for row in rows[1:]):
        raise ValueError(f"Provide 1–{MAX_ROWS} complete external CSV rows.")
    if any(not value.strip() or len(value) > (10000 if i == 2 else 500) or any(ord(c) < 32 for c in value)
           for row in rows[1:] for i, value in enumerate(row)):
        raise ValueError("External CSV cells must be nonblank bounded single-line values.")
    if any(row[3] not in {"0", "1"} for row in rows[1:]):
        raise ValueError("y_true must be literal 0 or 1; missing/unknown is not a negative label.")
    frame = pd.DataFrame(rows[1:], columns=CSV_COLUMNS)
    # Reuse the established ID, label, count and probability parser; the dummy
    # score is discarded and cannot be supplied by the evaluator.
    checked = parse_binary_csv(frame.assign(probability=0).to_csv(index=False))
    if set(checked.y_true) != {0, 1}:
        raise ValueError("External evaluation requires both reference classes.")
    return checked.drop(columns="probability")


def evaluate_external_csv(data: bytes, protocol: dict) -> dict:
    """Audit every row before metrics. No training, fitting or threshold search."""
    model, digest = validate_external_protocol(protocol)
    frame = parse_external_csv(data)
    from .structure_prediction import grouping_identity, parse_structure, predict_structure
    references = model["reference_identities"]
    partitions = {"train", "calibration", "test"}
    counts = model.get("training_summary", {}).get("partition_counts", {})
    if (not references or set(counts) != partitions
            or any(not isinstance(r.get("canonical_smiles"), str) or not re.fullmatch(r"[0-9a-f]{64}", r.get("family_sha256", ""))
                   or r.get("partition") not in partitions for r in references)
            or any(type(counts[p].get("n")) is not int or counts[p]["n"] <= 0
                   or sum(r["partition"] == p for r in references) != counts[p]["n"] for p in partitions)):
        raise ValueError("Complete model benchmark identity/family references for every partition are required.")
    reference_exact = {r["canonical_smiles"] for r in references}
    reference_families = {r["family_sha256"] for r in references if r.get("family_sha256")}
    if not references or len(reference_families) == 0:
        raise ValueError("Complete model benchmark identity/family references are required.")
    audits, structures, seen_exact, seen_family = [], [], set(), set()
    for item in frame.to_dict("records"):
        structure = parse_structure(smiles=item["smiles"])
        family = grouping_identity(structure["canonical_smiles"])["family_sha256"]
        canonical = structure["canonical_smiles"]
        audit = {"sample_id": item["sample_id"], "group_id": item["group_id"], "source_id": item["source_id"], "reference_label": item["y_true"],
                 "canonical_smiles": canonical, "structure_sha256": structure["structure_sha256"], "family_sha256": family,
                 "duplicate_structure": canonical in seen_exact, "duplicate_parent_family": family in seen_family,
                 "benchmark_exact_overlap": canonical in reference_exact, "benchmark_parent_family_overlap": family in reference_families}
        audits.append(audit); structures.append(structure)
        seen_exact.add(canonical); seen_family.add(family)
    overlaps = sum(any(a[k] for k in ("duplicate_structure", "duplicate_parent_family", "benchmark_exact_overlap", "benchmark_parent_family_overlap")) for a in audits)
    report = {"schema_version": REPORT_SCHEMA, "status": "blocked_overlap" if overlaps else "pending_predictions",
              "external_validation_complete": False, "scientific_review_status": "not_approved_by_this_tool",
              "protocol": protocol, "input_csv_sha256": sha256(data).hexdigest(), "model_sha256": digest,
              "source_code_sha256": sha256(Path(__file__).read_bytes()).hexdigest(),
              "audit": {"row_count": len(frame), "overlap_or_duplicate_rows": overlaps,
                        "reference_partitions_checked": ["train", "calibration", "test"],
                        "independence_verified": False, "rows": audits},
              "analysis": None, "training_prior_baseline": None,
              "limitations": ["Protocol timing, label blinding, reference validity and data independence are reviewer declarations, not verified facts.",
                              "Hashes detect changes; they are not signatures or independent preregistration.",
                              "Benchmark identity exclusion does not prove institutional, temporal or study independence.",
                              "No threshold selection, recalibration, training, NOAEL, human dose or R0-R5 promotion.",
                              "Test-set metrics and calibration diagnostics are not individual candidate confidence or regulatory qualification."]}
    if overlaps:
        report["report_sha256"] = _hash(report)
        return report
    scores = []
    endpoint = protocol["spec"]["endpoint"]
    for audit, structure in zip(audits, structures):
        prediction = predict_structure(structure)
        row = next(r for r in prediction["endpoints"] if r["key"] == endpoint)
        audit.update(model_status=row["status"], applicability=row.get("applicability", {}).get("status", "unavailable"),
                     model_artifact_sha256=row.get("model_artifact_sha256"), score=row.get("score"))
        if row["status"] == "predicted" and row.get("model_artifact_sha256") != digest:
            raise ValueError("Model artifact changed during evaluation.")
        scores.append(row.get("score") if row["status"] == "predicted" else None)
    if any(score is None for score in scores):
        report["status"] = "blocked_unassessed_rows"
    else:
        settings = {"threshold": protocol["threshold"], "bootstrap_resamples": protocol["bootstrap_resamples"], "seed": protocol["seed"]}
        report["analysis"] = evaluate_binary_predictions(frame.y_true, scores, frame.group_id, **settings)
        training_labels = [r["label"] for r in model["training_references"]]
        prior = sum(training_labels) / len(training_labels)
        report["training_prior_baseline"] = {"score": prior,
            "analysis": evaluate_binary_predictions(frame.y_true, [prior] * len(frame), frame.group_id, **settings),
            "interpretation": "Fixed training-positive fraction, not this cohort prevalence or a superiority test."}
        report["status"] = "synthetic_software_check_only" if protocol["spec"]["data_kind"] == "synthetic_software_fixture" else "candidate_external_evaluation_requires_review"
    report["audit"]["outside_applicability_rows"] = sum(a.get("applicability") == "outside" for a in audits)
    report["audit"]["unassessed_rows"] = sum(a.get("model_status") != "predicted" for a in audits)
    report["report_sha256"] = _hash(report)
    return report


def external_report_markdown(report: dict) -> str:
    """Compact human review alongside the full JSON and calibration curves."""
    spec = report["protocol"]["spec"]
    lines = ["# External model evaluation — review required", "", f"Status: `{report['status']}`",
             "External validation complete: **false**", f"Data kind: `{spec['data_kind']}`", f"Endpoint: `{spec['endpoint']}`",
             "", f"Rows: {report['audit']['row_count']}; overlap/duplicate rows: {report['audit']['overlap_or_duplicate_rows']}",
             "Protocol labels and independence declarations require source review.", ""]
    if report["analysis"]:
        lines += ["| Metric | Model (95% CI) | Training-prior baseline |", "|---|---:|---:|"]
        for key, value in report["analysis"]["metrics"].items():
            fmt = lambda v: "NA" if v is None else f"{v:.4f}"
            baseline = report["training_prior_baseline"]["analysis"]["metrics"][key]["value"]
            lines.append(f"| {key} | {fmt(value['value'])} ({fmt(value['ci_low'])}–{fmt(value['ci_high'])}) | {fmt(baseline)} |")
        lines += ["", "Confusion matrix: `" + _json(report["analysis"]["confusion"]) + "`",
                  "Calibration bins, Brier/ECE and CI methods are retained in report.json; they do not establish individual calibration."]
    lines += ["", *["- " + text for text in report["limitations"]], "", "Report SHA256: " + report["report_sha256"], ""]
    return "\n".join(lines)
