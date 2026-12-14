"""Source-table diagnostics for binary toxicity predictions, never a role decision.

Labels mean the supplied reference outcome (1 = toxic/positive). Group identifiers
are supplied by the analyst; this module does not infer chemical scaffolds.
"""
from __future__ import annotations

import csv
import hashlib
import io
import math
from importlib.metadata import version
from pathlib import Path
import platform
from typing import Any

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, precision_recall_curve, roc_auc_score, roc_curve

MAX_ROWS = 2000
MAX_FEATURES = 64
ANALYSIS_VERSION = "nora-binary-validation-1.0"
METRIC_NAMES = ("sensitivity", "specificity", "fnr", "fpr", "ppv", "npv", "accuracy", "balanced_accuracy", "f1", "mcc", "roc_auc", "average_precision", "brier_score", "log_loss", "ece")
RATE_DENOMINATORS = {"sensitivity": "positive", "fnr": "positive", "specificity": "negative", "fpr": "negative", "ppv": "predicted_positive", "npv": "predicted_negative", "accuracy": "total"}


def analysis_code_sha256() -> str:
    digest = hashlib.sha256()
    for path in (Path(__file__), Path(__file__).with_name("ml_benchmark.py")):
        digest.update(path.name.encode("utf-8") + b"\0" + path.read_bytes() + b"\0")
    return digest.hexdigest()


def _settings(threshold: float, bootstrap_resamples: int, seed: int) -> None:
    if isinstance(threshold, bool) or not isinstance(threshold, (float, int)) or not math.isfinite(threshold) or not 0 <= threshold <= 1:
        raise ValueError("Threshold must be finite and between 0 and 1.")
    if isinstance(bootstrap_resamples, bool) or not isinstance(bootstrap_resamples, int) or not 100 <= bootstrap_resamples <= 1000:
        raise ValueError("Bootstrap resamples must be an integer between 100 and 1000.")
    if isinstance(seed, bool) or not isinstance(seed, int) or not 0 <= seed < 2**32:
        raise ValueError("Seed must be an integer between 0 and 4294967295.")


def _base_frame(frame: pd.DataFrame) -> pd.DataFrame:
    if not isinstance(frame, pd.DataFrame) or frame.empty or len(frame) > MAX_ROWS:
        raise ValueError(f"Provide 1–{MAX_ROWS} rows.")
    if not frame.columns.is_unique or not all(isinstance(c, str) and c and len(c) <= 80 for c in frame.columns):
        raise ValueError("Column names must be unique nonempty strings of at most 80 characters.")
    required = {"sample_id", "group_id", "y_true"}
    if required - set(frame.columns):
        raise ValueError("Required columns: sample_id, group_id, y_true.")
    result = frame.copy(deep=True)
    for name in ("sample_id", "group_id"):
        if result[name].isna().any():
            raise ValueError(f"{name} cannot be missing.")
        result[name] = result[name].astype(str).str.strip()
        if result[name].eq("").any():
            raise ValueError(f"{name} cannot be blank.")
    if result.sample_id.duplicated().any():
        raise ValueError("sample_id must be unique; aggregate or identify repeated measurements explicitly.")
    labels = pd.to_numeric(result.y_true, errors="coerce")
    if labels.isna().any() or not labels.isin([0, 1]).all():
        raise ValueError("y_true must contain only explicit reference labels 0 and 1 (1 = toxic/positive).")
    result["y_true"] = labels.astype(int)
    return result


def validate_prediction_frame(frame: pd.DataFrame) -> pd.DataFrame:
    result = _base_frame(frame)
    if "probability" not in result:
        raise ValueError("Prediction validation requires probability in [0, 1]. Raw margins must not be labelled probabilities.")
    values = pd.to_numeric(result.probability, errors="coerce")
    if values.isna().any() or not np.isfinite(values.to_numpy(dtype=float)).all() or not values.between(0, 1).all():
        raise ValueError("probability must be finite and between 0 and 1.")
    result["probability"] = values.astype(float)
    return result


def validate_training_frame(frame: pd.DataFrame) -> pd.DataFrame:
    result = _base_frame(frame)
    if "partition" not in result:
        raise ValueError("Training requires a predeclared partition column: train or test.")
    result["partition"] = result.partition.astype(str).str.strip().str.lower()
    if set(result.partition) != {"train", "test"}:
        raise ValueError("partition must contain both train and test, with no other values.")
    features = [c for c in result.columns if c.startswith("x_")]
    if not 1 <= len(features) <= MAX_FEATURES:
        raise ValueError(f"Provide 1–{MAX_FEATURES} numeric descriptor columns named x_*.")
    for name in features:
        raw = result[name]
        missing = raw.isna() | raw.astype(str).str.strip().str.lower().isin(["", "na", "nan", "null", "none"])
        values = pd.to_numeric(raw.where(~missing), errors="coerce")
        if (values.isna() & ~missing).any() or np.isinf(values.to_numpy(dtype=float)).any():
            raise ValueError(f"{name} contains a nonnumeric or infinite descriptor.")
        result[name] = values.astype(float)
        if result.loc[result.partition == "train", name].isna().all():
            raise ValueError(f"{name} is entirely missing in training data.")
    train = result[result.partition == "train"]
    test = result[result.partition == "test"]
    if set(train.group_id) & set(test.group_id):
        raise ValueError("Data leakage: group_id overlaps between train and test.")
    if set(train.y_true) != {0, 1}:
        raise ValueError("Training data must contain both reference classes.")
    return result


def parse_binary_csv(data: bytes | str, mode: str = "predictions") -> pd.DataFrame:
    if mode not in {"predictions", "training"}:
        raise ValueError("Unknown analysis mode.")
    if isinstance(data, bytes):
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise ValueError("Upload a UTF-8 CSV file.") from exc
    elif isinstance(data, str):
        text = data.lstrip("\ufeff")
    else:
        raise ValueError("CSV input must be text or bytes.")
    if len(text.encode("utf-8")) > 2_000_000:
        raise ValueError("CSV input exceeds the 2 MB analysis limit.")
    try:
        rows = list(csv.reader(io.StringIO(text), strict=True))
        if len(rows) < 2:
            raise ValueError("CSV needs a header and data rows.")
        header = [c.strip() for c in rows[0]]
        if len(header) != len(set(header)) or not all(header):
            raise ValueError("CSV headers must be unique and nonempty.")
        body = [row for row in rows[1:] if row and any(c.strip() for c in row)]
        if any(len(row) != len(header) for row in body):
            raise ValueError("Every CSV row must have the same number of columns as the header.")
        frame = pd.DataFrame(body, columns=header)
    except csv.Error as exc:
        raise ValueError("Malformed CSV input.") from exc
    return validate_prediction_frame(frame) if mode == "predictions" else validate_training_frame(frame)


def dataset_sha256(frame: pd.DataFrame) -> str:
    return hashlib.sha256(frame.to_csv(index=False, lineterminator="\n").encode("utf-8")).hexdigest()


def _ratio(numerator: float, denominator: float) -> float | None:
    return float(numerator / denominator) if denominator else None


def _points(y: np.ndarray, p: np.ndarray, threshold: float) -> tuple[dict, dict, dict]:
    predicted = p >= threshold
    tp = int(np.sum((y == 1) & predicted))
    fn = int(np.sum((y == 1) & ~predicted))
    tn = int(np.sum((y == 0) & ~predicted))
    fp = int(np.sum((y == 0) & predicted))
    denominators = {"positive": tp + fn, "negative": tn + fp, "predicted_positive": tp + fp, "predicted_negative": tn + fn, "total": len(y)}
    both = denominators["positive"] > 0 and denominators["negative"] > 0
    sensitivity, specificity = _ratio(tp, tp + fn), _ratio(tn, tn + fp)
    mcc_den = math.sqrt((tp + fp) * (tp + fn) * (tn + fp) * (tn + fn))
    eps = np.finfo(float).eps
    bounded = np.clip(p, eps, 1 - eps)
    # Fixed, equally spaced bins. This diagnostic is not proof of calibration.
    indices = np.minimum((p * 10).astype(int), 9)
    ece = sum(float(np.sum(indices == i)) / len(y) * abs(float(p[indices == i].mean()) - float(y[indices == i].mean())) for i in range(10) if np.any(indices == i))
    values = {
        "sensitivity": sensitivity, "specificity": specificity,
        "fnr": _ratio(fn, tp + fn), "fpr": _ratio(fp, tn + fp),
        "ppv": _ratio(tp, tp + fp), "npv": _ratio(tn, tn + fn),
        "accuracy": _ratio(tp + tn, len(y)),
        "balanced_accuracy": (sensitivity + specificity) / 2 if both else None,
        "f1": _ratio(2 * tp, 2 * tp + fp + fn),
        "mcc": _ratio(tp * tn - fp * fn, mcc_den),
        "roc_auc": float(roc_auc_score(y, p)) if both else None,
        "average_precision": float(average_precision_score(y, p)) if both else None,
        "brier_score": float(np.mean((p - y) ** 2)),
        "log_loss": float(-np.mean(y * np.log(bounded) + (1 - y) * np.log(1 - bounded))),
        "ece": float(ece),
    }
    return values, {"tn": tn, "fp": fp, "fn": fn, "tp": tp}, denominators


def _wilson(value: float, n: int) -> tuple[float, float]:
    z = 1.959963984540054
    center = (value + z*z / (2*n)) / (1 + z*z/n)
    radius = z * math.sqrt(value*(1-value)/n + z*z/(4*n*n)) / (1 + z*z/n)
    return max(0., center - radius), min(1., center + radius)


def evaluate_binary_predictions(y_true, probability, group_ids, *, threshold: float = .5,
                                bootstrap_resamples: int = 200, seed: int = 42) -> dict[str, Any]:
    _settings(threshold, bootstrap_resamples, seed)
    y_raw, p_raw, group_raw = list(y_true), list(probability), list(group_ids)
    if len(y_raw) != len(p_raw) or len(y_raw) != len(group_raw):
        raise ValueError("Labels, probabilities and group identifiers must have equal lengths.")
    frame = validate_prediction_frame(pd.DataFrame({"sample_id": [f"row-{i}" for i in range(len(y_raw))], "group_id": group_raw, "y_true": y_raw, "probability": p_raw}))
    y = frame.y_true.to_numpy(dtype=int)
    p = frame.probability.to_numpy(dtype=float)
    groups = frame.group_id.to_numpy()
    unique_groups = np.unique(groups)
    independent_rows = len(unique_groups) == len(y)
    values, counts, denominators = _points(y, p, threshold)
    warnings = ["reference_labels_and_group_independence_require_review", "probability_calibration_not_established_by_this_analysis"]
    if len(unique_groups) < 10:
        warnings.append("few_independent_groups")
    if min(denominators["positive"], denominators["negative"]) < 5:
        warnings.append("sparse_reference_class_support")
    if not denominators["positive"] or not denominators["negative"]:
        warnings.append("single_reference_class_discrimination_not_estimable")
    if not independent_rows:
        warnings.append("repeated_rows_cluster_bootstrap_used")
    boot = {name: [] for name in METRIC_NAMES}
    if len(unique_groups) >= 2:
        row_groups = [np.flatnonzero(groups == group) for group in unique_groups]
        rng = np.random.default_rng(seed)
        for _ in range(bootstrap_resamples):
            selected = rng.integers(0, len(row_groups), size=len(row_groups))
            rows = np.concatenate([row_groups[index] for index in selected])
            estimates, _, _ = _points(y[rows], p[rows], threshold)
            for name, value in estimates.items():
                if value is not None and math.isfinite(value):
                    boot[name].append(value)
    metrics = {}
    for name, value in values.items():
        denominator = denominators[RATE_DENOMINATORS[name]] if name in RATE_DENOMINATORS else len(y)
        entry = {"value": value, "ci_low": None, "ci_high": None, "ci_method": None,
                 "confidence_level": .95, "denominator": denominator,
                 "valid_resamples": len(boot[name]), "reason": None}
        if value is None:
            entry["reason"] = "zero_denominator_or_single_reference_class"
        elif independent_rows and name in RATE_DENOMINATORS:
            entry["ci_low"], entry["ci_high"] = _wilson(value, denominator)
            entry["ci_method"] = "wilson_binomial_independent_rows"
        elif len(boot[name]) < max(20, math.ceil(bootstrap_resamples * .8)):
            entry["reason"] = "insufficient_valid_group_bootstrap_resamples"
        else:
            low, high = (float(v) for v in np.quantile(boot[name], [.025, .975]))
            entry["ci_method"] = "group_cluster_percentile_bootstrap"
            if math.isclose(low, high, abs_tol=1e-12):
                entry["reason"] = "degenerate_bootstrap_interval_not_reported"
            else:
                entry["ci_low"], entry["ci_high"] = low, high
        metrics[name] = entry
    curves = {"roc": [], "pr": [], "calibration": []}
    if set(y) == {0, 1}:
        fpr, tpr, _ = roc_curve(y, p)
        precision, recall, _ = precision_recall_curve(y, p)
        curves["roc"] = [{"fpr": float(x), "tpr": float(v)} for x, v in zip(fpr, tpr)]
        curves["pr"] = [{"recall": float(x), "precision": float(v)} for x, v in zip(recall, precision)]
    bins = np.minimum((p * 10).astype(int), 9)
    for i in range(10):
        mask = bins == i
        if np.any(mask):
            curves["calibration"].append({"mean_probability": float(p[mask].mean()), "observed_fraction": float(y[mask].mean()), "n": int(mask.sum())})
    from . import __version__
    return {"kind": "predictions", "n": len(y), "group_count": len(unique_groups),
            "analysis_engine_version": ANALYSIS_VERSION, "analysis_code_sha256": analysis_code_sha256(),
            "software_versions": {"python": platform.python_version(), "toxiguard-nora": __version__,
                                  **{name: version(name) for name in ("numpy", "pandas", "scipy", "scikit-learn")}},
            "positive_count": denominators["positive"], "negative_count": denominators["negative"],
            "positive_group_count": len(set(groups[y == 1])), "negative_group_count": len(set(groups[y == 0])),
            "threshold": float(threshold), "confusion": counts, "metrics": metrics, "curves": curves,
            "warnings": warnings, "config": {"seed": seed, "bootstrap_resamples": bootstrap_resamples, "bootstrap_unit": "whole_group", "calibration_bins": 10},
            "notes": ["1 = supplied toxic/positive reference label", "Average precision is not trapezoidal PR-AUC", "Intervals are diagnostic 95% estimates, not acceptance criteria", "No current-compound prediction, regulatory qualification or evidence-role promotion is produced."]}


def demo_binary_csv(mode: str = "predictions") -> str:
    if mode not in {"predictions", "training"}:
        raise ValueError("Unknown demo mode.")
    rng = np.random.default_rng(20261214)
    rows = []
    for group in range(60):
        label = group % 2
        center = np.array([label * 1.3 - .65, label * .7 - .35, 0.]) + rng.normal(0, .8, 3)
        for replicate in range(2):
            x = center + rng.normal(0, .15, 3)
            row = {"sample_id": f"SYNTHETIC-{group:02d}-{replicate}", "group_id": f"SYNTHETIC-G{group:02d}", "y_true": label}
            if mode == "training":
                row.update(partition="train" if group < 40 else "test", x_descriptor1=round(float(x[0]), 6), x_descriptor2=round(float(x[1]), 6), x_descriptor3=round(float(x[2]), 6))
            else:
                row["probability"] = round(float(1 / (1 + math.exp(-float(x[0] + x[1])))), 6)
            rows.append(row)
    return pd.DataFrame(rows).to_csv(index=False, lineterminator="\n")
