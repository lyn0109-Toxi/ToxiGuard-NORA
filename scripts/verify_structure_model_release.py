"""Verify frozen model integrity and replay every internal holdout prediction.

This is software/inference replay of the same internal benchmark, not a second
independent scientific validation and not an external test cohort.
"""
from __future__ import annotations

from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys
from unittest.mock import patch

import numpy as np
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from nora import structure_prediction as engine


def verify() -> dict:
    directory = engine.MODEL_DIR
    manifest = json.loads((directory / "manifest.json").read_text())
    if manifest.get("mapping_phase") != "complete":
        raise AssertionError("A release must use the completed identity-mapping audit.")
    loaded = {key: engine._load_model(key) for key in ("liver", "cardiac", "kidney")}
    if any(model is None for model in loaded.values()):
        raise AssertionError("All three organ models must be present and valid.")
    source_manifest_bytes = (directory / "source_data_manifest.json").read_bytes()
    if sha256(source_manifest_bytes).hexdigest() != manifest["source_data_manifest_sha256"]:
        raise AssertionError("Source-data manifest checksum mismatch.")
    audit_bytes = (directory / "data_processing_audit.json").read_bytes()
    if sha256(audit_bytes).hexdigest() != manifest["data_processing_audit_sha256"]:
        raise AssertionError("Processing-audit checksum mismatch.")
    per_model = {}
    candidates = set()
    for key, (model, _) in loaded.items():
        refs = model["reference_identities"]
        by_partition = {name: [row for row in refs if row["partition"] == name]
                        for name in ("train", "calibration", "test")}
        if any(set(row["label"] for row in rows) != {0, 1} for rows in by_partition.values()):
            raise AssertionError("Every frozen partition must contain both classes.")
        for field in ("canonical_smiles", "family_sha256", "scaffold"):
            if any(field not in row for row in refs):
                raise AssertionError("Frozen structure/group identifiers are required.")
            identities = {name: {row[field] for row in rows} for name, rows in by_partition.items()}
            if any(identities[a] & identities[b] for a, b in (("train", "calibration"), ("train", "test"), ("calibration", "test"))):
                raise AssertionError(f"{key}: {field} leakage between partitions.")
        if len({row["canonical_smiles"] for row in refs}) != len(refs):
            raise AssertionError("Duplicate canonical structures in a frozen model.")
        for name, rows in by_partition.items():
            expected = model["training_summary"]["partition_counts"][name]
            if len(rows) != expected["n"] or sum(row["label"] for row in rows) != expected["positive"]:
                raise AssertionError("Frozen partition counts mismatch.")
        prevalence = sum(row["label"] for row in by_partition["train"]) / len(by_partition["train"])
        if not np.isclose(model["baseline_probability"], prevalence, rtol=0, atol=1e-12):
            raise AssertionError("Baseline must use training labels only.")
        if model["source"]["curated_data_sha256"] != manifest["data_sha256"]:
            raise AssertionError("Model and manifest refer to different data.")
        per_model[key] = {"model": model, "test": by_partition["test"]}
        candidates.update(row["canonical_smiles"] for row in by_partition["test"])

    predictions = {}
    # Cache only already integrity-checked artifacts. Execute the unchanged
    # public candidate inference path; no labels are passed to prediction.
    with patch.object(engine, "_load_model", side_effect=lambda key: loaded.get(key)), \
            patch("urllib.request.urlopen", side_effect=AssertionError("No network during replay")):
        for canonical in sorted(candidates):
            result = engine.predict_structure(engine.parse_structure(smiles=canonical))
            predictions[canonical] = {row["key"]: row for row in result["endpoints"]}

    summary = []
    for key, case in per_model.items():
        model, rows = case["model"], case["test"]
        y, scores, confusion = [], [], Counter(tn=0, fp=0, fn=0, tp=0)
        for ref in rows:
            result = predictions[ref["canonical_smiles"]][key]
            if result["status"] != "predicted" or result["reference_match"]["partition"] != "test":
                raise AssertionError("A test replay must retain its held-out reference identity.")
            if result["applicability"]["exact_training_match"] or not result["applicability"]["novel_to_training"]:
                raise AssertionError("An internal test structure/family leaked into training.")
            score = result["score"]
            if not np.isfinite(score) or not 0 <= score <= 1:
                raise AssertionError("Invalid prediction score.")
            label, predicted = ref["label"], int(score >= result["threshold"])
            confusion[('t' if label == predicted else 'f') + ('p' if predicted else 'n')] += 1
            y.append(label)
            scores.append(score)
        expected = model["holdout_metrics"]
        if dict(confusion) != expected["confusion"]:
            raise AssertionError(f"{key}: portable inference confusion differs from frozen build.")
        points = {"roc_auc": roc_auc_score(y, scores), "average_precision": average_precision_score(y, scores),
                  "brier_score": brier_score_loss(y, scores)}
        for metric, value in points.items():
            if not np.isclose(value, expected["metrics"][metric]["value"], rtol=0, atol=1e-10):
                raise AssertionError(f"{key}: frozen {metric} mismatch.")
        baseline = [model["baseline_probability"]] * len(y)
        baseline_expected = model["baseline_holdout_metrics"]["metrics"]
        if not np.isclose(brier_score_loss(y, baseline), baseline_expected["brier_score"]["value"], rtol=0, atol=1e-10):
            raise AssertionError("Frozen baseline score mismatch.")
        summary.append({"endpoint": key, "heldout_rows": len(y), "confusion": dict(confusion),
                        "replayed_metrics": {name: float(value) for name, value in points.items()},
                        "model_validation_status": model["model_validation_status"]})
    return {"status": "PASS", "scope": "frozen internal benchmark software replay, not new external validation",
            "models_verified": len(summary), "unique_structures_replayed": len(candidates), "models": summary}


if __name__ == "__main__":
    result = verify()
    print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
    print("STRUCTURE MODEL RELEASE: 3/3 PASS")
