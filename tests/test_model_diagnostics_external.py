"""External-path software boundaries; all evaluation labels/scores are synthetic."""
from copy import deepcopy
import csv
from hashlib import sha256
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from nora import model_diagnostics_external as external
from nora.structure_prediction import grouping_identity, parse_structure


def family(smiles):
    return grouping_identity(parse_structure(smiles=smiles)["canonical_smiles"])["family_sha256"]


def model_fixture():
    return {"model_id": "SYNTHETIC-MODEL", "model_version": "software-test-only", "holdout_metrics": {"threshold": .5},
            "standardization_version": "software-fixture", "grouping_version": "software-fixture",
            "reference_identities": [{"canonical_smiles": "CCO", "family_sha256": family("CCO"), "partition": "train"},
                                     {"canonical_smiles": "CCN", "family_sha256": family("CCN"), "partition": "test"},
                                     {"canonical_smiles": "CO", "family_sha256": family("CO"), "partition": "calibration"}],
            "training_summary": {"partition_counts": {"train":{"n":1}, "calibration":{"n":1}, "test":{"n":1}}},
            "training_references": [{"label": 0}, {"label": 1}, {"label": 1}]}


def spec():
    result = external.protocol_spec_template()
    for key in ("context_of_use", "source_dataset", "reference_standard", "positive_label_definition",
                "negative_label_definition", "independence_basis", "reviewer"):
        result[key] = "Synthetic software boundary test: " + key
    result.update(data_kind="synthetic_software_fixture", labels_blinded_at_freeze=True,
                  threshold_not_selected_using_evaluation_labels=True)
    return result


def csv_input(smiles=("CCC", "CCCC", "CCCl", "CCBr")):
    out = io.StringIO(); writer = csv.writer(out)
    writer.writerow(external.CSV_COLUMNS)
    for i, value in enumerate(smiles): writer.writerow(["SYNTHETIC-"+str(i), "SYNTHETIC-G"+str(i), value, i%2, "SYNTHETIC-SOURCE"])
    return out.getvalue().encode()


def predictions(structure):
    score = .8 if "Br" in structure["canonical_smiles"] or structure["canonical_smiles"] == "CCCC" else .2
    return {"endpoints": [{"key": "liver", "status": "predicted", "score": score,
                            "model_artifact_sha256": "b"*64, "applicability": {"status": "outside"}}]}


class ExternalModelEvaluationTests(unittest.TestCase):
    def setUp(self):
        self.model = model_fixture()
        self.loader = patch.object(external, "_packaged_model", return_value=(self.model, "b"*64))
        self.loader.start(); self.addCleanup(self.loader.stop)

    def test_protocol_needs_concrete_labels_blinding_and_current_model_without_tuning(self):
        with self.assertRaises(ValueError): external.freeze_external_protocol(external.protocol_spec_template())
        missing = spec(); missing["threshold_not_selected_using_evaluation_labels"] = False
        with self.assertRaises(ValueError): external.freeze_external_protocol(missing)
        protocol = external.freeze_external_protocol(spec())
        self.assertEqual(protocol["threshold"], .5)
        self.assertFalse(protocol["independence_verified"])
        self.assertEqual(protocol["status"], "prepared_not_validated")
        modified = deepcopy(protocol); modified["threshold"] = .7
        with self.assertRaisesRegex(ValueError, "hash changed"): external.validate_external_protocol(modified)
        self.model["model_version"] = "changed"
        with self.assertRaisesRegex(ValueError, "current model"): external.validate_external_protocol(protocol)

    def test_strict_CSV_rejects_unknown_labels_duplicates_missing_ids_extra_columns_and_single_class(self):
        valid = csv_input(); frame = external.parse_external_csv(valid)
        self.assertEqual(list(frame.y_true), [0, 1, 0, 1])
        bad = [valid.replace(b"y_true", b"probability"), valid.replace(b",1,SYNTHETIC-SOURCE", b",unknown,SYNTHETIC-SOURCE"),
               valid.replace(b"SYNTHETIC-1", b"SYNTHETIC-0"), valid.replace(b"SYNTHETIC-G0", b""),
               valid.replace(b",1,SYNTHETIC-SOURCE", b",0,SYNTHETIC-SOURCE"), valid.replace(b"source_id", b"source_id,extra")]
        for data in bad:
            with self.subTest(data=data):
                with self.assertRaises(ValueError): external.parse_external_csv(data)
        with self.assertRaises(ValueError): external.strict_json(b'{"x":1,"x":2}')

    def test_all_benchmark_partitions_and_parent_families_block_metrics_before_prediction(self):
        protocol = external.freeze_external_protocol(spec())
        # Protonated ethylamine overlaps the held-out benchmark parent family.
        with patch("nora.structure_prediction.predict_structure", side_effect=AssertionError("no inference on overlapping cases")):
            for molecules in (("CCO", "CCCC"), ("CC[NH3+]", "CCCC"), ("CCC", "CCC")):
                report = external.evaluate_external_csv(csv_input(molecules), protocol)
                self.assertEqual(report["status"], "blocked_overlap")
                self.assertFalse(report["external_validation_complete"])
                self.assertIsNone(report["analysis"])
                self.assertEqual(report["audit"]["reference_partitions_checked"], ["train", "calibration", "test"])

    def test_reuses_statistics_with_fixed_threshold_calibration_baseline_and_never_calls_fixtures_validated(self):
        protocol = external.freeze_external_protocol(spec())
        with patch("nora.structure_prediction.predict_structure", side_effect=predictions):
            report = external.evaluate_external_csv(csv_input(), protocol)
        self.assertEqual(report["status"], "synthetic_software_check_only")
        self.assertFalse(report["external_validation_complete"])
        self.assertEqual(report["analysis"]["threshold"], .5)
        self.assertEqual(report["analysis"]["confusion"], {"tp":2, "tn":2, "fp":0, "fn":0})
        self.assertEqual(report["training_prior_baseline"]["score"], 2/3)
        self.assertIn("ci_low", report["analysis"]["metrics"]["roc_auc"])
        self.assertTrue(report["analysis"]["curves"]["calibration"])
        self.assertIn("ece", report["analysis"]["metrics"])
        self.assertEqual(report["audit"]["outside_applicability_rows"], 4)
        self.assertIn("External validation complete: **false**", external.external_report_markdown(report))
        self.assertEqual(report["input_csv_sha256"], sha256(csv_input()).hexdigest())
        declared_real = spec(); declared_real["data_kind"] = "real_external"
        with patch("nora.structure_prediction.predict_structure", side_effect=predictions):
            review = external.evaluate_external_csv(csv_input(), external.freeze_external_protocol(declared_real))
        self.assertEqual(review["status"], "candidate_external_evaluation_requires_review")
        self.assertFalse(review["external_validation_complete"])

    def test_unassessed_rows_are_not_silently_dropped(self):
        protocol = external.freeze_external_protocol(spec())
        with patch("nora.structure_prediction.predict_structure", return_value={"endpoints":[{"key":"liver","status":"not_assessed","score":None}]}):
            report = external.evaluate_external_csv(csv_input(), protocol)
        self.assertEqual(report["status"], "blocked_unassessed_rows")
        self.assertEqual(report["audit"]["unassessed_rows"], 4)
        self.assertIsNone(report["analysis"])

    def test_offline_CLI_writes_auditable_files_and_refuses_overwriting_frozen_protocol(self):
        from scripts.model_external_validation import main
        with tempfile.TemporaryDirectory(prefix="ntr-external-software-test-") as directory:
            root = Path(directory); source = root/"spec.json"; frozen = root/"frozen.json"
            source.write_text(json.dumps(spec()))
            self.assertEqual(main(["freeze","--spec",str(source),"--output",str(frozen)]),0)
            with self.assertRaises(SystemExit): main(["freeze","--spec",str(source),"--output",str(frozen)])
            data = root/"synthetic.csv"; data.write_bytes(csv_input())
            with patch("nora.structure_prediction.predict_structure", side_effect=predictions):
                self.assertEqual(main(["evaluate","--protocol",str(frozen),"--csv",str(data),"--output-dir",str(root/"review")]),0)
            self.assertFalse(json.loads((root/"review/report.json").read_text())["external_validation_complete"])
            self.assertTrue((root/"review/identity_audit.csv").is_file())
            self.assertTrue((root/"review/review.md").is_file())


class PackagedExternalBoundaryTests(unittest.TestCase):
    def test_actual_packaged_model_blocks_known_benchmark_without_claiming_external_validation(self):
        protocol = external.freeze_external_protocol(spec())
        data = csv_input(("CC(=O)NC1=CC=C(O)C=C1", "CCOc1ccc(C(=O)NCCN2CCOCC2)cc1"))
        with patch("nora.structure_prediction.predict_structure", side_effect=AssertionError("Do not score overlapping external cases")):
            report = external.evaluate_external_csv(data, protocol)
        self.assertEqual(report["status"], "blocked_overlap")
        self.assertTrue(report["audit"]["rows"][0]["benchmark_exact_overlap"])
        self.assertFalse(report["external_validation_complete"])
        self.assertIsNone(report["analysis"])


if __name__ == "__main__": unittest.main()
