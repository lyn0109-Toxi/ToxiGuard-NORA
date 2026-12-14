import io
import json
import math
import unittest

import pandas as pd
from PIL import Image

from nora.classification_validation import demo_binary_csv, evaluate_binary_predictions, parse_binary_csv, validate_training_frame
from nora.validation_visuals import render_validation_png


class ClassificationValidationTests(unittest.TestCase):
    def test_manual_confusion_auc_ap_and_brier(self):
        # Positive ranks 1,4,5,8: AP = (1 + 2/4 + 3/5 + 4/8)/4.
        report = evaluate_binary_predictions([1]*4+[0]*4, [.9,.6,.4,.1,.8,.7,.3,.2], list("abcdefgh"), bootstrap_resamples=100)
        self.assertEqual(report["confusion"], {"tn":2,"fp":2,"fn":2,"tp":2})
        for name in ("sensitivity", "specificity", "fnr", "ppv", "npv", "balanced_accuracy"):
            self.assertEqual(report["metrics"][name]["value"], .5)
        self.assertAlmostEqual(report["metrics"]["roc_auc"]["value"], .5)
        self.assertAlmostEqual(report["metrics"]["average_precision"]["value"], .65)
        self.assertAlmostEqual(report["metrics"]["brier_score"]["value"], .325)
        self.assertAlmostEqual(report["metrics"]["accuracy"]["ci_low"], .215216062, places=7)
        self.assertEqual(report["metrics"]["sensitivity"]["denominator"], 4)
        json.dumps(report, allow_nan=False)

    def test_threshold_equality_and_single_class_are_explicit(self):
        report = evaluate_binary_predictions([0,0], [.5,.2], ["a","b"], threshold=.5, bootstrap_resamples=100)
        self.assertEqual(report["confusion"], {"tn":1,"fp":1,"fn":0,"tp":0})
        for key in ("sensitivity", "fnr", "roc_auc", "average_precision", "balanced_accuracy"):
            self.assertIsNone(report["metrics"][key]["value"])
            self.assertIsNotNone(report["metrics"][key]["reason"])
        self.assertEqual(report["curves"]["roc"], [])

    def test_zero_false_negatives_do_not_produce_false_certainty(self):
        report = evaluate_binary_predictions([1,1,0,0], [.9,.8,.2,.1], list("abcd"), bootstrap_resamples=100)
        self.assertEqual(report["metrics"]["fnr"]["value"], 0)
        self.assertGreater(report["metrics"]["fnr"]["ci_high"], 0)
        self.assertIsNone(report["metrics"]["roc_auc"]["ci_low"])
        self.assertEqual(report["metrics"]["roc_auc"]["reason"], "degenerate_bootstrap_interval_not_reported")

    def test_repeated_rows_use_whole_groups_and_degenerate_ci_is_omitted(self):
        report = evaluate_binary_predictions([1,1,0,0], [.9,.9,.1,.1], ["a","a","b","b"], bootstrap_resamples=100)
        self.assertEqual(report["group_count"], 2)
        self.assertEqual(report["config"]["bootstrap_unit"], "whole_group")
        self.assertIsNone(report["metrics"]["sensitivity"]["ci_low"])
        self.assertNotEqual(report["metrics"]["sensitivity"]["ci_method"], "wilson_binomial_independent_rows")
        self.assertIn("repeated_rows_cluster_bootstrap_used", report["warnings"])

    def test_seed_reproduces_intervals_and_calibration_bin_counts(self):
        frame = parse_binary_csv(demo_binary_csv())
        args = (frame.y_true, frame.probability, frame.group_id)
        a = evaluate_binary_predictions(*args, bootstrap_resamples=100, seed=11)
        b = evaluate_binary_predictions(*args, bootstrap_resamples=100, seed=11)
        self.assertEqual(a, b)
        self.assertEqual(sum(row["n"] for row in a["curves"]["calibration"]), len(frame))

    def test_bad_values_and_settings_are_rejected(self):
        for value in (math.nan, math.inf, -0.1, 1.1, "not a probability"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                evaluate_binary_predictions([0,1], [value,.8], ["a","b"], bootstrap_resamples=100)
        for labels, groups in (([0,2],["a","b"]),([0,1],["a",None]),([0,1],["a",""])):
            with self.assertRaises(ValueError):
                evaluate_binary_predictions(labels, [.2,.8], groups, bootstrap_resamples=100)
        for settings in ({"threshold":math.nan},{"threshold":True},{"bootstrap_resamples":99},{"bootstrap_resamples":100.0},{"seed":True}):
            with self.assertRaises(ValueError):
                evaluate_binary_predictions([0,1], [.2,.8], ["a","b"], **settings)

    def test_csv_headers_duplicate_ids_and_malformed_rows(self):
        for data in (
            "sample_id,group_id,y_true,probability,probability\na,a,1,.8,.9",
            "sample_id,group_id,y_true,probability\na,a,1,.8\na,b,0,.1",
            "sample_id,group_id,y_true,probability\na,a,1",
            "sample_id,group_id,y_true,probability\na,a,1,NaN",
            "sample_id,group_id,y_true,probability\na,a,R4,.8",
        ):
            with self.subTest(data=data), self.assertRaises(ValueError):
                parse_binary_csv(data)

    def test_train_split_and_missing_features(self):
        frame = parse_binary_csv(demo_binary_csv("training"), "training")
        self.assertFalse(set(frame[frame.partition == "train"].group_id) & set(frame[frame.partition == "test"].group_id))
        frame.loc[0, "x_descriptor1"] = float("nan")
        self.assertTrue(pd.isna(validate_training_frame(frame).loc[0,"x_descriptor1"]))
        overlap = frame.copy()
        overlap.loc[overlap.partition == "test", "group_id"] = frame.group_id.iloc[0]
        with self.assertRaisesRegex(ValueError, "leakage"):
            validate_training_frame(overlap)
        frame.loc[frame.partition == "train", "x_descriptor1"] = float("nan")
        with self.assertRaisesRegex(ValueError, "entirely missing"):
            validate_training_frame(frame)

    def test_png_retains_source_diagnostics_and_synthetic_identity(self):
        frame = parse_binary_csv(demo_binary_csv())
        report = evaluate_binary_predictions(frame.y_true, frame.probability, frame.group_id, bootstrap_resamples=100)
        report.update(source="synthetic_demo", dataset_sha256="fixture-only")
        for language in ("ko", "en"):
            with Image.open(io.BytesIO(render_validation_png(report, language))) as im:
                self.assertEqual(im.size, (1400,1390))
                self.assertEqual(json.loads(im.info["nora_validation"]), report)


if __name__ == "__main__":
    unittest.main()
