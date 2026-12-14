"""Bounded, group-aware development benchmarks for provided descriptors.

This module does not generate chemical descriptors, establish a chemical
applicability domain, calibrate probabilities, or authorize an Evidence Role.
"""
from __future__ import annotations

from importlib.metadata import version
import math
from numbers import Integral, Real
import platform
import warnings

import numpy as np
import pandas as pd
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import GradientBoostingClassifier, RandomForestClassifier
from sklearn.exceptions import ConvergenceWarning
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GridSearchCV, StratifiedGroupKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from .classification_validation import ANALYSIS_VERSION, analysis_code_sha256, evaluate_binary_predictions, validate_training_frame


MODEL_NAMES = {
    "dummy": "Prevalence baseline",
    "logistic": "Logistic regression",
    "random_forest": "Random forest",
    "gradient_boosting": "Gradient boosting",
}
MAX_ROWS = 2000
MAX_FEATURES = 64
CV_FOLDS = 3


def _settings(models, threshold, seed, bootstrap_resamples):
    if isinstance(threshold, (bool, np.bool_)) or not isinstance(threshold, Real) or not math.isfinite(float(threshold)) or not 0 <= threshold <= 1:
        raise ValueError("threshold must be a finite number between 0 and 1.")
    if isinstance(seed, (bool, np.bool_)) or not isinstance(seed, Integral) or not 0 <= seed <= 2**32 - 1:
        raise ValueError("seed must be an integer between 0 and 2**32 - 1.")
    if isinstance(bootstrap_resamples, (bool, np.bool_)) or not isinstance(bootstrap_resamples, Integral) or not 100 <= bootstrap_resamples <= 1000:
        raise ValueError("bootstrap_resamples must be an integer between 100 and 1000.")
    if not isinstance(models, (tuple, list)) or any(not isinstance(item, str) or item not in MODEL_NAMES for item in models):
        raise ValueError("models must contain only supported model identifiers.")
    if len(set(models)) != len(models):
        raise ValueError("models must not contain duplicate identifiers.")
    # A deterministic tie favors the simpler baseline, then caller model order.
    return tuple(["dummy", *(item for item in models if item != "dummy")])


def _candidate(model_id: str, seed: int):
    steps = [("imputer", SimpleImputer(strategy="median", keep_empty_features=True))]
    if model_id == "logistic":
        steps.append(("scaler", StandardScaler()))
        estimator = LogisticRegression(max_iter=1000, solver="lbfgs", random_state=seed)
        grid = {"model__C": [0.1, 1.0, 10.0]}
    elif model_id == "random_forest":
        estimator = RandomForestClassifier(n_estimators=80, min_samples_leaf=2, n_jobs=1, random_state=seed)
        grid = {"model__max_depth": [6, 12]}
    elif model_id == "gradient_boosting":
        estimator = GradientBoostingClassifier(n_estimators=80, learning_rate=0.05, n_iter_no_change=None, random_state=seed)
        grid = {"model__max_depth": [2, 3]}
    else:
        estimator = DummyClassifier(strategy="prior", random_state=seed)
        grid = {}
    steps.append(("model", estimator))
    return Pipeline(steps), grid


def _group_folds(train: pd.DataFrame, features: list[str], seed: int):
    groups = train["group_id"].to_numpy()
    labels = train["y_true"].to_numpy(dtype=int)
    if len(set(groups)) < CV_FOLDS or any(len(set(groups[labels == label])) < CV_FOLDS for label in (0, 1)):
        raise ValueError("Three-fold group CV requires both classes across at least three development groups each.")
    splitter = StratifiedGroupKFold(n_splits=CV_FOLDS, shuffle=True, random_state=seed)
    folds = list(splitter.split(train[features], labels, groups))
    details = []
    for index, (fit_index, validation_index) in enumerate(folds):
        fit_groups = set(groups[fit_index])
        validation_groups = set(groups[validation_index])
        if fit_groups & validation_groups or set(labels[fit_index]) != {0, 1} or set(labels[validation_index]) != {0, 1}:
            raise ValueError("Every group-CV training and validation fold must contain both classes with disjoint groups.")
        details.append({"fold": index + 1, "train_groups": sorted(fit_groups), "test_groups": sorted(validation_groups),
                        "train_samples": int(len(fit_index)), "test_samples": int(len(validation_index))})
    return folds, details


def _training_ranges(train: pd.DataFrame, features: list[str]) -> dict:
    ranges = {}
    for name in features:
        observed = train[name].dropna()
        ranges[name] = {"min": float(observed.min()) if len(observed) else None,
                        "max": float(observed.max()) if len(observed) else None,
                        "observed": int(len(observed)), "missing": int(train[name].isna().sum())}
    return ranges


def _range_diagnostics(test: pd.DataFrame, features: list[str], ranges: dict):
    flagged = np.zeros(len(test), dtype=bool)
    feature_counts = {}
    for name in features:
        values = test[name].to_numpy(dtype=float)
        observed = ~np.isnan(values)
        limits = ranges[name]
        outside = observed if limits["min"] is None else observed & ((values < limits["min"]) | (values > limits["max"]))
        flagged |= outside
        feature_counts[name] = int(outside.sum())
    return flagged, {"method": "training_feature_min_max_only", "flagged_samples": int(flagged.sum()),
                     "feature_flag_counts": feature_counts,
                     "test_missing_feature_cells": int(test[features].isna().sum().sum()),
                     "training_all_missing_features": [name for name in features if ranges[name]["min"] is None]}


def _duplicate_feature_count(train: pd.DataFrame, test: pd.DataFrame, features: list[str]) -> int:
    def keys(frame):
        return [tuple(None if pd.isna(value) else float(value) for value in row)
                for row in frame[features].itertuples(index=False, name=None)]
    training = set(keys(train))
    return sum(row in training for row in keys(test))


def _preprocessing(pipeline: Pipeline, features: list[str], ranges: dict) -> dict:
    report = {"imputation_strategy": "training_median", "keep_empty_features": True,
              "imputer_statistics": {name: float(value) for name, value in zip(features, pipeline.named_steps["imputer"].statistics_)},
              "training_feature_ranges": ranges, "scaler": None}
    if "scaler" in pipeline.named_steps:
        scaler = pipeline.named_steps["scaler"]
        report["scaler"] = {"method": "training_standard_scaler",
                            "mean": {name: float(value) for name, value in zip(features, scaler.mean_)},
                            "scale": {name: float(value) for name, value in zip(features, scaler.scale_)}}
    return report


def train_compare_classifiers(
    frame: pd.DataFrame,
    *,
    models: tuple[str, ...] = ("logistic", "random_forest", "gradient_boosting"),
    threshold: float = 0.5,
    seed: int = 42,
    bootstrap_resamples: int = 200,
) -> dict:
    """Select by development group-CV AP, then describe fixed holdout results.

    The holdout must be declared before analysis. Its independence beyond the
    supplied identifiers cannot be verified here. Test metrics are diagnostic
    comparisons and are never used for ranking or choosing a model.
    """
    ordered_models = _settings(models, threshold, seed, bootstrap_resamples)
    if not isinstance(frame, pd.DataFrame) or len(frame) > MAX_ROWS:
        raise ValueError(f"A training DataFrame with at most {MAX_ROWS} rows is required.")
    normalized = validate_training_frame(frame).copy(deep=True).reset_index(drop=True)
    features = sorted(name for name in normalized.columns if name.startswith("x_"))
    if not 1 <= len(features) <= MAX_FEATURES:
        raise ValueError(f"Provide between 1 and {MAX_FEATURES} numeric x_ descriptor features.")
    train = normalized.loc[normalized["partition"] == "train"].reset_index(drop=True)
    test = normalized.loc[normalized["partition"] == "test"].reset_index(drop=True)
    # Enforce independence at this public API boundary as well as at CSV intake.
    if train.empty or test.empty or set(train["group_id"]) & set(test["group_id"]):
        raise ValueError("Nonempty train/test partitions with disjoint group IDs are required.")
    folds, fold_details = _group_folds(train, features, int(seed))
    ranges = _training_ranges(train, features)
    range_flags, range_diagnostics = _range_diagnostics(test, features, ranges)
    duplicate_count = _duplicate_feature_count(train, test, features)
    warning_codes = ["independence_not_verified", "model_probabilities_not_calibration_validated",
                     "range_flag_is_not_chemical_applicability_domain", "cv_std_is_not_confidence_interval",
                     "development_cv_is_selection_not_independent_validation",
                     "holdout_comparisons_not_for_model_selection"]
    if duplicate_count:
        warning_codes.append("descriptor_duplicate_across_partitions")
    if range_diagnostics["training_all_missing_features"]:
        warning_codes.append("all_missing_training_features_imputed_zero")

    fitted = []
    x_train, y_train = train[features], train["y_true"].to_numpy(dtype=int)
    # Complete development-only selection before obtaining any test predictions.
    for model_id in ordered_models:
        pipeline, grid = _candidate(model_id, int(seed))
        search = GridSearchCV(pipeline, grid, scoring="average_precision", cv=folds,
                              n_jobs=1, refit=True, error_score="raise", return_train_score=False)
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always", ConvergenceWarning)
            search.fit(x_train, y_train)
        score = float(search.cv_results_["mean_test_score"][search.best_index_])
        score_std = float(search.cv_results_["std_test_score"][search.best_index_])
        if not math.isfinite(score) or not math.isfinite(score_std):
            raise ValueError("Development CV did not produce finite average-precision scores.")
        fitted.append({"model_id": model_id, "estimator": search.best_estimator_, "cv_mean_ap": score,
                       "cv_std_ap": score_std, "parameters": {key.removeprefix("model__"): value for key, value in search.best_params_.items()},
                       "convergence_warning": any(issubclass(item.category, ConvergenceWarning) for item in caught)})
    ranked = sorted(enumerate(fitted), key=lambda pair: (-pair[1]["cv_mean_ap"], pair[0]))
    selected_model = ranked[0][1]["model_id"]
    reports = []
    for rank, (_, item) in enumerate(ranked, start=1):
        estimator = item["estimator"]
        classes = list(estimator.named_steps["model"].classes_)
        if classes != [0, 1]:
            raise ValueError("A fitted binary model must retain the declared 0/1 class orientation.")
        probabilities = estimator.predict_proba(test[features])[:, classes.index(1)]
        if not np.isfinite(probabilities).all() or ((probabilities < 0) | (probabilities > 1)).any():
            raise ValueError("A fitted model returned invalid positive-class probabilities.")
        validation = evaluate_binary_predictions(test["y_true"].tolist(), probabilities.tolist(), test["group_id"].tolist(),
                                                 threshold=float(threshold), bootstrap_resamples=int(bootstrap_resamples), seed=int(seed))
        predictions = [{"sample_id": str(row.sample_id), "group_id": str(row.group_id), "y_true": int(row.y_true),
                        "probability": float(probability), "predicted_label": int(probability >= threshold),
                        "ood_range_flag": bool(flag)}
                       for row, probability, flag in zip(test.itertuples(index=False), probabilities, range_flags)]
        reports.append({"model_id": item["model_id"], "model_name": MODEL_NAMES[item["model_id"]], "cv_rank": rank,
                        "cv_mean_ap": item["cv_mean_ap"], "cv_std_ap": item["cv_std_ap"],
                        "parameters": estimator.named_steps["model"].get_params(deep=False), "search_parameters": item["parameters"],
                        "preprocessing": _preprocessing(estimator, features, ranges), "validation": validation, "predictions": predictions,
                        "warnings": ["model_convergence_warning"] if item["convergence_warning"] else []})
    from . import __version__
    return {"kind": "benchmark", "selected_model": selected_model,
            "analysis_engine_version": ANALYSIS_VERSION, "analysis_code_sha256": analysis_code_sha256(),
            "selection_basis": "development_group_cv_average_precision", "models": reports,
            "split": {"train_samples": int(len(train)), "test_samples": int(len(test)),
                      "train_groups": int(train["group_id"].nunique()), "test_groups": int(test["group_id"].nunique()),
                      "group_overlap": 0, "descriptor_duplicate_test_samples": duplicate_count, "folds": fold_details},
            "features": features, "training_feature_ranges": ranges, "ood_diagnostics": range_diagnostics,
            "warnings": warning_codes,
            "config": {"threshold": float(threshold), "seed": int(seed), "bootstrap_resamples": int(bootstrap_resamples),
                       "cv_folds": CV_FOLDS, "models": list(ordered_models), "selection_metric": "average_precision",
                       "tie_break": "baseline_then_requested_model_order", "descriptor_source": "provided_numeric_features",
                       "probability_calibration": "not_performed", "max_rows": MAX_ROWS, "max_features": MAX_FEATURES},
            "software_versions": {"python": platform.python_version(), "toxiguard-nora": __version__, **{name: version(name) for name in ("numpy", "pandas", "scipy", "scikit-learn")}}}
