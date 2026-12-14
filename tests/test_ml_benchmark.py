"""Fictional descriptor fixtures verify workflow integrity, not NAM validity."""
from __future__ import annotations

import json
import unittest

import numpy as np
import pandas as pd

from nora.ml_benchmark import train_compare_classifiers


def training_fixture():
    rows = []
    for partition, count in (("train", 12), ("test", 4)):
        for group in range(count):
            for label in (0, 1):
                rows.append({"sample_id": f"{partition}-{group}-{label}", "group_id": f"{partition}-group-{group}",
                             "y_true": label, "partition": partition,
                             "x_signal": float(label * 4 + group / 100), "x_context": float(group % 3)})
    return pd.DataFrame(rows)


class MLBenchmarkTests(unittest.TestCase):
    def test_all_candidates_use_group_cv_and_fixed_holdout_with_portable_output(self):
        frame = training_fixture()
        original = frame.copy(deep=True)
        report = train_compare_classifiers(frame, bootstrap_resamples=100)
        pd.testing.assert_frame_equal(frame, original)
        self.assertEqual(report["kind"], "benchmark")
        self.assertEqual({item["model_id"] for item in report["models"]}, {"dummy", "logistic", "random_forest", "gradient_boosting"})
        self.assertEqual(report["selection_basis"], "development_group_cv_average_precision")
        self.assertEqual(report["selected_model"], report["models"][0]["model_id"])
        self.assertEqual([item["cv_rank"] for item in report["models"]], [1, 2, 3, 4])
        self.assertEqual(report["split"]["group_overlap"], 0)
        self.assertEqual((report["split"]["train_samples"], report["split"]["test_samples"]), (24, 8))
        for fold in report["split"]["folds"]:
            self.assertFalse(set(fold["train_groups"]) & set(fold["test_groups"]))
            self.assertTrue(all(group.startswith("train-") for group in fold["train_groups"] + fold["test_groups"]))
        for item in report["models"]:
            self.assertEqual(len(item["predictions"]), 8)
            self.assertTrue(all(0 <= row["probability"] <= 1 for row in item["predictions"]))
            self.assertIn("metrics", item["validation"])
            self.assertIn("curves", item["validation"])
            self.assertIn("random_state", item["parameters"])
        baseline = next(item for item in report["models"] if item["model_id"] == "dummy")
        self.assertEqual([row["probability"] for row in baseline["predictions"]], [0.5] * 8)
        self.assertEqual([row["predicted_label"] for row in baseline["predictions"]], [1] * 8)
        json.dumps(report, allow_nan=False)

    def test_holdout_changes_do_not_change_selection_or_training_preprocessing(self):
        frame = training_fixture()
        frame.loc[0, "x_context"] = np.nan
        first = train_compare_classifiers(frame, models=("logistic",), bootstrap_resamples=100)
        changed = frame.copy(deep=True)
        test = changed["partition"] == "test"
        changed.loc[test, "y_true"] = 1 - changed.loc[test, "y_true"]
        changed.loc[test, "x_signal"] += 1000
        changed.loc[test, "x_context"] = np.nan
        second = train_compare_classifiers(changed, models=("logistic",), bootstrap_resamples=100)
        self.assertEqual(first["selected_model"], second["selected_model"])
        self.assertEqual(first["training_feature_ranges"], second["training_feature_ranges"])
        for before, after in zip(first["models"], second["models"]):
            for key in ("model_id", "cv_rank", "cv_mean_ap", "cv_std_ap", "parameters", "preprocessing"):
                self.assertEqual(before[key], after[key], key)
        self.assertEqual(second["ood_diagnostics"]["flagged_samples"], 8)
        self.assertTrue(all(row["ood_range_flag"] for row in second["models"][0]["predictions"]))

    def test_seed_reproduces_selection_predictions_and_intervals(self):
        first = train_compare_classifiers(training_fixture(), models=("logistic",), seed=17, bootstrap_resamples=100)
        second = train_compare_classifiers(training_fixture(), models=("logistic",), seed=17, bootstrap_resamples=100)
        self.assertEqual(first, second)

    def test_group_overlap_and_duplicate_sample_ids_are_rejected(self):
        frame = training_fixture()
        frame.loc[frame["partition"] == "test", "group_id"] = "train-group-0"
        with self.assertRaises(ValueError):
            train_compare_classifiers(frame, models=(), bootstrap_resamples=100)
        frame = training_fixture()
        frame.loc[len(frame) - 1, "sample_id"] = frame.loc[0, "sample_id"]
        with self.assertRaises(ValueError):
            train_compare_classifiers(frame, models=(), bootstrap_resamples=100)

    def test_insufficient_class_group_support_is_rejected(self):
        frame = training_fixture()
        train = frame["partition"] == "train"
        frame.loc[train, "group_id"] = ["only-positive" if value else f"negative-{index}" for index, value in enumerate(frame.loc[train, "y_true"])]
        with self.assertRaises(ValueError):
            train_compare_classifiers(frame, models=(), bootstrap_resamples=100)

    def test_descriptor_collisions_warn_without_claiming_duplicate_molecules(self):
        frame = training_fixture()
        test = frame.index[frame["partition"] == "test"][0]
        frame.loc[test, ["x_signal", "x_context"]] = frame.loc[0, ["x_signal", "x_context"]].to_numpy()
        report = train_compare_classifiers(frame, models=(), bootstrap_resamples=100)
        self.assertIn("descriptor_duplicate_across_partitions", report["warnings"])
        self.assertGreaterEqual(report["split"]["descriptor_duplicate_test_samples"], 1)
        self.assertIn("independence_not_verified", report["warnings"])

    def test_public_api_settings_and_nonfinite_features_fail_closed(self):
        frame = training_fixture()
        for settings in ({"threshold": float("nan")}, {"threshold": True}, {"threshold": 1.1},
                         {"seed": True}, {"seed": -1}, {"seed": 0.5},
                         {"bootstrap_resamples": 99}, {"bootstrap_resamples": 1001},
                         {"models": ("unknown",)}, {"models": ("logistic", "logistic")}):
            with self.subTest(settings=settings), self.assertRaises(ValueError):
                train_compare_classifiers(frame, **settings)
        for value in (float("inf"), -float("inf"), "not-numeric"):
            invalid = frame.copy(deep=True).astype({"x_signal": object})
            invalid.loc[0, "x_signal"] = value
            with self.subTest(value=value), self.assertRaises(ValueError):
                train_compare_classifiers(invalid, models=(), bootstrap_resamples=100)


if __name__ == "__main__":
    unittest.main()
