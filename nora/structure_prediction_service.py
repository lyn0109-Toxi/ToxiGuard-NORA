"""Portable candidate predictions, isolated from experimental evidence and roles.

Imports contain JSON reports, never model executables. Content hashes detect
accidental changes; they are not signatures or proof of scientific validity.
"""
from __future__ import annotations

from copy import deepcopy
import csv
from datetime import datetime, timezone
from hashlib import sha256
import io
import json
import math
from typing import Any
import uuid

from .endpoint_profiles import PROFILE_BY_KEY

MAX_STRUCTURE_RUNS = 20
MAX_RUN_BYTES = 512_000
RUN_SCHEMA = "nora-structure-run-1"


def _json(value: Any) -> str:
    _json_types(value)
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _json_types(value: Any, depth: int = 0) -> None:
    if depth > 24:
        raise ValueError("Structure prediction JSON is too deeply nested.")
    if value is None or type(value) in {str, bool, int}:
        return
    if type(value) is float and math.isfinite(value):
        return
    if isinstance(value, list):
        for item in value:
            _json_types(item, depth + 1)
        return
    if isinstance(value, dict) and all(isinstance(key, str) for key in value):
        for item in value.values():
            _json_types(item, depth + 1)
        return
    raise ValueError("Structure predictions require portable finite JSON values.")


def structure_json_hash(value: Any) -> str:
    return sha256(_json(value).encode("utf-8")).hexdigest()


def _hash(value: Any) -> bool:
    return isinstance(value, str) and len(value) == 64 and all(c in "0123456789abcdef" for c in value)


def _active_compound(project: Any) -> str:
    return getattr(project, "compound_name", "") or project.assessment_input.product.active_substance


def _fingerprint(run: dict) -> str:
    return structure_json_hash({key: run[key] for key in (
        "project_id", "compound_name", "candidate_label", "input_format", "input_sha256",
        "structure_sha256", "report_sha256", "source",
    )})


def _validate_comparison(report):
    if "nme_comparison" not in report:
        return
    data = report["nme_comparison"]
    if (not isinstance(data, dict) or not _hash(data.get("digest"))
            or not isinstance(data.get("rows"), list) or len(data["rows"]) > 3):
        raise ValueError("Invalid comparison envelope.")
    allowed = {r["key"]:r for r in report["endpoints"] if r["status"] == "predicted"}
    seen = set()
    for row in data["rows"]:
        if not isinstance(row,dict) or row.get("organ") not in ("liver","cardiac","kidney"):
            raise ValueError("Invalid comparison domain.")
        k = row["organ"]
        if k not in allowed or k in seen or type(row.get("inside")) is not bool:
            raise ValueError("Duplicate or unassessed comparison.")
        seen.add(k)
        for field in ("baseline_score", "stack_score", "balanced_cut"):
            if type(row.get(field)) not in (int,float) or not 0 <= row[field] <= 1:
                raise ValueError("Invalid comparison score.")
        if not {"fold","reference"} <= row.keys():
            raise ValueError("Missing comparison scope.")
        source = allowed[k]
        match = source.get("reference_match", {})
        if row["fold"] is None:
            if (match.get("matched") or match.get("family_matched") or row["reference"] is not None or
                    not row["inside"] or source.get("applicability", {}).get("status") != "inside" or
                    row["baseline_score"] != source["score"]):
                raise ValueError("Invalid new-structure comparison.")
        elif (type(row["fold"]) is not int or not 1 <= row["fold"] <= 5 or not match.get("matched") or
              type(row["reference"]) is not int or row["reference"] not in (0,1) or
              row["reference"] not in match.get("reference_labels", [])):
            raise ValueError("Invalid out-of-fold comparison.")


def validate_structure_runs(runs: Any, project_id: str) -> None:
    """Validate saved/imported reports without parsing files or executing models."""
    if not isinstance(runs, list) or len(runs) > MAX_STRUCTURE_RUNS:
        raise ValueError("structure_runs must be a list of at most 20 records.")
    required = {"schema_version", "run_id", "project_id", "compound_name", "candidate_label",
                "created_at_utc", "input_format", "input_sha256", "structure", "report",
                "structure_sha256", "report_sha256", "input_fingerprint", "source"}
    seen = set()
    for run in runs:
        if not isinstance(run, dict) or set(run) != required:
            raise ValueError("Invalid structure prediction record schema.")
        encoded = _json(run).encode("utf-8")
        if len(encoded) > MAX_RUN_BYTES:
            raise ValueError("Structure prediction record exceeds the portable size limit.")
        if run["schema_version"] != RUN_SCHEMA or run["project_id"] != project_id:
            raise ValueError("Structure prediction belongs to a different project.")
        identifier = run["run_id"]
        if not isinstance(identifier, str) or not identifier.startswith("STR-") or len(identifier) > 80 or identifier in seen:
            raise ValueError("Structure prediction IDs must be unique.")
        seen.add(identifier)
        for key in ("compound_name", "candidate_label"):
            if not isinstance(run[key], str) or len(run[key]) > 2000:
                raise ValueError("Invalid candidate label.")
        if not run["candidate_label"].strip():
            raise ValueError("Candidate label is required.")
        if run["input_format"] not in {"smiles", "sdf"} or run["source"] != "local_structure_model":
            raise ValueError("Invalid structure prediction input or source.")
        try:
            timestamp = datetime.fromisoformat(run["created_at_utc"].replace("Z", "+00:00"))
            if timestamp.tzinfo is None:
                raise ValueError("Timezone required.")
        except (AttributeError, TypeError, ValueError) as exc:
            raise ValueError("Invalid structure prediction timestamp.") from exc
        if any(not _hash(run[key]) for key in ("input_sha256", "structure_sha256", "report_sha256", "input_fingerprint")):
            raise ValueError("Invalid structure prediction content hash.")
        structure, report = run["structure"], run["report"]
        if not isinstance(structure, dict) or not isinstance(report, dict):
            raise ValueError("Structure and prediction report must be objects.")
        for container in (structure, report):
            warnings = container.get("warnings", [])
            if not isinstance(warnings, list) or len(warnings) > 100 or any(not isinstance(value, str) or len(value) > 2000 for value in warnings):
                raise ValueError("Invalid structure prediction warnings.")
        for key in ("properties", "input_properties", "parser"):
            if key in structure and not isinstance(structure[key], dict):
                raise ValueError("Invalid structure parser or property metadata.")
        smiles = structure.get("canonical_smiles")
        if not isinstance(smiles, str) or not 1 <= len(smiles) <= 12000:
            raise ValueError("A canonical candidate structure is required.")
        if structure.get("input_format") != run["input_format"] or structure.get("input_sha256") != run["input_sha256"]:
            raise ValueError("Structure input metadata mismatch.")
        if structure.get("structure_sha256") != run["structure_sha256"]:
            raise ValueError("Candidate structure identity mismatch.")
        if sha256(smiles.encode("utf-8")).hexdigest() != run["structure_sha256"]:
            raise ValueError("Canonical structure hash mismatch.")
        if report.get("kind") != "structure_prediction" or report.get("structure_sha256") != run["structure_sha256"]:
            raise ValueError("Prediction report belongs to a different structure.")
        if not isinstance(report.get("engine_version"), str) or not report["engine_version"]:
            raise ValueError("Prediction engine version is required.")
        endpoints = report.get("endpoints")
        if not isinstance(endpoints, list) or not 1 <= len(endpoints) <= len(PROFILE_BY_KEY):
            raise ValueError("Invalid structure prediction endpoints.")
        keys = set()
        for item in endpoints:
            if not isinstance(item, dict) or item.get("key") not in PROFILE_BY_KEY or item["key"] in keys:
                raise ValueError("Structure prediction endpoints must be unique and supported.")
            keys.add(item["key"])
            status, score = item.get("status"), item.get("score")
            if status not in {"predicted", "not_assessed"}:
                raise ValueError("Invalid structure prediction status.")
            if status == "predicted":
                if type(score) not in {int, float} or not 0 <= score <= 1:
                    raise ValueError("Prediction score must be between zero and one.")
                threshold = item.get("threshold")
                if type(threshold) not in {int, float} or not 0 <= threshold <= 1:
                    raise ValueError("Prediction threshold must be between zero and one.")
                expected = "positive_model_class" if score >= threshold else "negative_model_class"
                if item.get("classification") != expected:
                    raise ValueError("Prediction class and score/threshold disagree.")
            elif score is not None:
                raise ValueError("Unassessed endpoints cannot have prediction scores.")
            for key in ("applicability", "uncertainty", "holdout_metrics", "source", "reference_match"):
                if key in item and not isinstance(item[key], dict):
                    raise ValueError("Invalid structure prediction details.")
            application = item.get("applicability", {})
            if application.get("status", "unavailable") not in {"inside", "outside", "unavailable"}:
                raise ValueError("Invalid structure prediction applicability status.")
            similarity = application.get("nearest_similarity")
            if similarity is not None and (type(similarity) not in {float, int} or not 0 <= similarity <= 1):
                raise ValueError("Invalid training structure similarity.")
            nearest = application.get("nearest", [])
            if not isinstance(nearest, list) or len(nearest) > 10 or any(not isinstance(value, dict) for value in nearest):
                raise ValueError("Invalid nearest structure references.")
            reference = item.get("reference_match", {})
            if "matched" in reference and type(reference["matched"]) is not bool:
                raise ValueError("Invalid reference match status.")
            if reference.get("partition") not in {None, "train", "calibration", "test"}:
                raise ValueError("Invalid reference partition.")
            names, labels = reference.get("compound_names", []), reference.get("reference_labels", [])
            if (not isinstance(names, list) or len(names) > 100 or any(not isinstance(name, str) or len(name) > 2000 for name in names)
                    or not isinstance(labels, list) or len(labels) > 2 or any(type(label) is not int or label not in {0, 1} for label in labels)):
                raise ValueError("Invalid matched reference identities or labels.")
            limitations = item.get("limitations", [])
            if not isinstance(limitations, list) or len(limitations) > 100 or any(not isinstance(value, str) or len(value) > 2000 for value in limitations):
                raise ValueError("Invalid structure prediction limitations.")
        _validate_comparison(report)
        if run["report_sha256"] != structure_json_hash(report):
            raise ValueError("Structure prediction report hash mismatch.")
        if run["input_fingerprint"] != _fingerprint(run):
            raise ValueError("Structure prediction input fingerprint mismatch.")


def save_structure_prediction(project: Any, structure: dict, report: dict, candidate_label: str = "") -> dict:
    """Save a report without mutating assessment inputs, evidence or R0--R5."""
    runs = getattr(project, "structure_runs", [])
    validate_structure_runs(runs, project.project_id)
    if len(runs) >= MAX_STRUCTURE_RUNS:
        raise ValueError("구조 예측 기록은 프로젝트당 20개까지 저장합니다. 별도 후보물질 프로젝트를 사용하세요.")
    if not isinstance(candidate_label, str) or len(candidate_label) > 2000:
        raise ValueError("후보물질 이름 또는 개발코드를 확인하세요.")
    if not isinstance(structure, dict) or not isinstance(report, dict):
        raise ValueError("구조와 예측 결과를 확인하세요.")
    compound = _active_compound(project)
    label = candidate_label.strip() or compound or f"Candidate {str(structure.get('structure_sha256', ''))[:8]}"
    run = {"schema_version": RUN_SCHEMA, "run_id": f"STR-{uuid.uuid4().hex[:12]}",
           "project_id": project.project_id, "compound_name": compound, "candidate_label": label,
           "created_at_utc": datetime.now(timezone.utc).isoformat(),
           "input_format": structure.get("input_format"), "input_sha256": structure.get("input_sha256"),
           "structure": deepcopy(structure), "report": deepcopy(report),
           "structure_sha256": structure.get("structure_sha256"),
           "report_sha256": structure_json_hash(report), "input_fingerprint": "",
           "source": "local_structure_model"}
    run["input_fingerprint"] = _fingerprint(run)
    validate_structure_runs([*runs, run], project.project_id)
    project.structure_runs = [*runs, run]
    project.add_event("구조 기반 독성 예측 저장", f"{label} · {run['structure_sha256'][:12]} · {run['run_id']}")
    return deepcopy(run)


def matching_structure_runs(project: Any) -> list[dict]:
    compound = _active_compound(project)
    return deepcopy([run for run in getattr(project, "structure_runs", [])
                     if run.get("project_id") == project.project_id and run.get("compound_name") == compound])


def structure_prediction_json(run: dict) -> bytes:
    validate_structure_runs([run], run.get("project_id", ""))
    return json.dumps(run, ensure_ascii=False, indent=2, allow_nan=False).encode("utf-8")


def _csv_text(value: Any) -> Any:
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def structure_prediction_csv(run: dict) -> bytes:
    validate_structure_runs([run], run.get("project_id", ""))
    stream = io.StringIO(newline="")
    writer = csv.writer(stream)
    comparisons = {r["organ"]:r for r in run["report"].get("nme_comparison",{}).get("rows",[])}
    writer.writerow(["candidate_label", "structure_sha256", "endpoint", "status", "model_score",
                     "threshold", "model_class", "applicability", "nearest_similarity",
                     "individual_confidence", "engine_version", "report_sha256", "comparison_mode",
                     "comparison_baseline", "comparison_stack", "comparison_cut", "reference", "comparison_inside"])
    for item in run["report"]["endpoints"]:
        domain, uncertainty = item.get("applicability") or {}, item.get("uncertainty") or {}
        row = [run["candidate_label"], run["structure_sha256"], item["key"], item["status"], item.get("score"),
               item.get("threshold"), item.get("classification"), domain.get("status"), domain.get("nearest_similarity"),
               uncertainty.get("individual_confidence"), run["report"]["engine_version"], run["report_sha256"]]
        other = comparisons.get(item["key"])
        if other:
            row.extend([f"OOF-{other['fold']}" if other["fold"] else "secondary_screen",
                        other["baseline_score"],other["stack_score"],.5,other["reference"],other["inside"]])
        else:
            row.extend([""]*6)
        writer.writerow([_csv_text(value) for value in row])
    return ("\ufeff" + stream.getvalue()).encode("utf-8")
