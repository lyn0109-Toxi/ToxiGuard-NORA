"""Structure/parser and portable-inference checks; fixtures are not experiments."""
from __future__ import annotations

import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image
from rdkit import Chem, DataStructs, rdBase

from nora.structure_prediction import ENGINE_VERSION, FINGERPRINT_SPEC, GROUPING_VERSION, MODEL_SCHEMA, STANDARDIZATION_VERSION, _similarities, draw_structure_png, fingerprint_bits, fingerprint_hex, grouping_identity, inspect_sdf_records, parse_structure, predict_structure


def synthetic_model(directory: Path, smiles="CCO"):
    """Only an ephemeral software fixture, never a bundled scientific model."""
    structure = parse_structure(smiles=smiles)
    canonical = structure["canonical_smiles"]
    model = {"schema_version": MODEL_SCHEMA, "endpoint": "liver", "model_id": "SYNTHETIC-SOFTWARE-FIXTURE",
             "model_version": "qa-only", "endpoint_label": "SYNTHETIC QA ONLY", "rdkit_version": rdBase.rdkitVersion,
             "standardization_version": STANDARDIZATION_VERSION, "grouping_version": GROUPING_VERSION, "fingerprint_spec": FINGERPRINT_SPEC,
             "weights": {"coefficients": [0.] * 2048, "intercept": 0., "calibrator": None},
             "training_references": [{"name": "Synthetic fixture", "label": 1, "fingerprint_hex": fingerprint_hex(fingerprint_bits(canonical))}],
             "reference_identities": [{"name": "Synthetic fixture", "label": 1, "canonical_smiles": canonical,
                                       "input_canonical_smiles": [canonical], "partition": "train"}],
             "applicability": {"similarity_threshold": .4, "descriptor_ranges": {}},
             "holdout_metrics": {}, "source": {"dataset": "SYNTHETIC SOFTWARE FIXTURE"},
             "limitations": ["synthetic_fixture_not_scientific_validation"]}
    write_model(directory, model)
    return model


def write_model(directory, model):
    data = json.dumps(model, allow_nan=False).encode()
    (directory / "liver.json").write_bytes(data)
    (directory / "manifest.json").write_text(json.dumps({"schema_version": "nora-structure-model-manifest-1", "engine_version": ENGINE_VERSION,
                                                        "models": {"liver": {"file": "liver.json", "sha256": hashlib.sha256(data).hexdigest()}}}))


class StructureParserTests(unittest.TestCase):
    def test_canonical_structure_hash_stereochemistry_and_raw_provenance(self):
        first = parse_structure(smiles="CCO")
        equivalent = parse_structure(smiles="OCC")
        self.assertEqual(first["canonical_smiles"], equivalent["canonical_smiles"])
        self.assertEqual(first["structure_sha256"], hashlib.sha256(b"CCO").hexdigest())
        self.assertNotEqual(first["input_sha256"], equivalent["input_sha256"])
        left, right = (parse_structure(smiles=value) for value in ("C[C@H](O)C(=O)O", "C[C@@H](O)C(=O)O"))
        self.assertNotEqual(left["structure_sha256"], right["structure_sha256"])
        self.assertNotEqual(left["inchikey"], right["inchikey"])
        self.assertEqual(first["properties"]["formula"], "C2H6O")
        json.dumps(first, allow_nan=False)

    def test_inorganic_salts_trace_parent_and_organic_mixtures_fail_closed(self):
        sodium = parse_structure(smiles="[Na+].CC(=O)[O-]")
        self.assertEqual(sodium["canonical_smiles"], "CC(=O)[O-]")
        self.assertIn("standardization_changed_structure", sodium["warnings"])
        self.assertNotEqual(sodium["input_canonical_smiles"], sodium["canonical_smiles"])
        for value in ("CCO.c1ccccc1", "CCN.CC(=O)O", "CCO.[Pt]", "[Na+].[Cl-]"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                parse_structure(smiles=value)

    def test_invalid_query_oversized_and_named_smiles_are_rejected(self):
        for value in ("", "not SMILES", "C1CC", "C(C)(C)(C)(C)C", "*CC", "CCO ethanol", "CCO |name:bad|", "C" * 513, "CC\x00O"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                parse_structure(smiles=value)
        with self.assertRaises(ValueError):
            parse_structure(smiles="CCO", sdf_bytes=b"bad")

    def test_blank_title_sdf_v2000_v3000_crlf_and_explicit_multiple_selection(self):
        first = Chem.MolFromSmiles("CCO")
        second = Chem.MolFromSmiles("CCN")
        for force_v3000 in (False, True):
            for newline in ("\n", "\r\n"):
                first_block = Chem.MolToMolBlock(first, forceV3000=force_v3000)
                second.SetProp("_Name", "Second record")
                second_block = Chem.MolToMolBlock(second, forceV3000=force_v3000)
                single = (first_block + "$$$$\n").replace("\n", newline).encode()
                multiple = (first_block + "$$$$\n" + second_block + "$$$$\n").replace("\n", newline).encode()
                with self.subTest(v3000=force_v3000, newline=newline):
                    self.assertEqual(parse_structure(sdf_bytes=single)["canonical_smiles"], "CCO")
                    self.assertEqual(inspect_sdf_records(multiple), [{"index": 0, "name": "Record 1"}, {"index": 1, "name": "Second record"}])
                    with self.assertRaises(ValueError):
                        parse_structure(sdf_bytes=multiple)
                    parsed = parse_structure(sdf_bytes=multiple, record_index=1)
                    self.assertEqual(parsed["canonical_smiles"], "CCN")
                    self.assertEqual((parsed["record_count"], parsed["record_index"]), (2, 1))
                    self.assertEqual(parsed["input_sha256"], hashlib.sha256(multiple).hexdigest())
        with self.assertRaises(ValueError):
            inspect_sdf_records((Chem.MolToMolBlock(first) + "$$$$\n").encode() * 21)
        with self.assertRaises(ValueError):
            parse_structure(sdf_bytes=b"x" * 1_000_001)
        with self.assertRaises(ValueError):
            parse_structure(sdf_bytes=b"not a mol block")

    def test_fingerprint_similarity_matches_rdkit_and_png_has_safe_json_metadata(self):
        a, b = fingerprint_bits("CCO"), fingerprint_bits("CCCO")
        refs = [{"fingerprint_hex": fingerprint_hex(b)}]
        expected = DataStructs.TanimotoSimilarity(DataStructs.CreateFromBitString("".join(str(v) for v in a)), DataStructs.CreateFromBitString("".join(str(v) for v in b)))
        self.assertAlmostEqual(float(_similarities(a, refs)[0]), expected)
        self.assertEqual(a.shape, (2048,))
        structure = parse_structure(smiles="CCO")
        with Image.open(io.BytesIO(draw_structure_png(structure))) as image:
            self.assertEqual(image.size, (720, 440))
            metadata = json.loads(image.info["nora_structure"])
            self.assertEqual(metadata["structure_sha256"], structure["structure_sha256"])
            self.assertFalse(any("pkl" in key.lower() for key in image.info))

    def test_grouping_only_merges_charge_tautomer_forms_without_changing_features(self):
        pyridine = parse_structure(smiles="n1ccccc1")
        pyridinium = parse_structure(smiles="[nH+]1ccccc1")
        self.assertNotEqual(pyridine["canonical_smiles"], pyridinium["canonical_smiles"])
        self.assertEqual(grouping_identity(pyridine["canonical_smiles"])["family_sha256"], grouping_identity(pyridinium["canonical_smiles"])["family_sha256"])
        self.assertEqual(grouping_identity(parse_structure(smiles="O=c1cccc[nH]1")["canonical_smiles"])["family_sha256"], grouping_identity(parse_structure(smiles="Oc1ccccn1")["canonical_smiles"])["family_sha256"])
        permanent = grouping_identity(parse_structure(smiles="C[n+]1ccccc1")["canonical_smiles"])
        self.assertGreater(permanent["remaining_charged_atoms"], 0)


class PortableStructureInferenceTests(unittest.TestCase):
    # AppTests may refresh nora modules after test collection. Patch the globals
    # of the collected inference function, not a newer sys.modules entry.
    def test_portable_forest_replays_leaf_probabilities_and_rejects_cycles(self):
        with tempfile.TemporaryDirectory() as path, patch.dict(predict_structure.__globals__, {"MODEL_DIR": Path(path)}):
            directory = Path(path)
            model = synthetic_model(directory)
            feature = int(np.flatnonzero(fingerprint_bits("CCO"))[0])
            model["weights"] = {"kind": "random_forest", "calibrator": None,
                                "trees": [{"left": [1, -1, -1], "right": [2, -1, -1], "feature": [feature, -2, -2],
                                           "threshold": [.5, -2., -2.], "positive_probability": [.5, .1, .9]}]}
            write_model(directory, model)
            result = predict_structure(parse_structure(smiles="CCO"))["endpoints"][0]
            self.assertEqual(result["score"], .9)
            self.assertEqual(result["model_type"], "random_forest")
            model["weights"]["trees"][0]["left"][0] = 0
            write_model(directory, model)
            rejected = predict_structure(parse_structure(smiles="CCO"))["endpoints"][0]
            self.assertEqual(rejected["status"], "not_assessed")
            self.assertIsNone(rejected["score"])

    def test_builder_excludes_conflicting_charge_tautomer_family_labels(self):
        import pandas as pd
        from scripts.build_structure_models import prepare_rows
        rows = []
        for index, (smiles, label) in enumerate((("n1ccccc1", 0), ("[nH+]1ccccc1", 1), ("C1CCCCC1", 0))):
            rows.append({"endpoint": "liver", "compound_name": f"Synthetic fixture {index}", "raw_record_id": str(index),
                         "canonical_smiles": smiles, "label": label, "source_label": str(label),
                         "source_id": "SOFTWARE-QA-NOT-EXPERIMENTAL", "source_url": "https://example.invalid/software-fixture"})
        retained, excluded = prepare_rows(pd.DataFrame(rows), "liver")
        self.assertEqual(len(retained), 1)
        self.assertEqual(retained[0]["canonical_smiles"], "C1CCCCC1")
        self.assertEqual(len(excluded), 2)
        self.assertTrue(all(item["reason"] == "conflicting_labels_in_charge_tautomer_parent_family" for item in excluded))

    def test_known_reference_and_model_score_are_separate_and_unsupported_grey(self):
        with tempfile.TemporaryDirectory() as path, patch.dict(predict_structure.__globals__, {"MODEL_DIR": Path(path)}), patch("urllib.request.urlopen", side_effect=AssertionError("No network inference")):
            synthetic_model(Path(path))
            report = predict_structure(parse_structure(smiles="CCO"))
            rows = {row["key"]: row for row in report["endpoints"]}
            self.assertEqual(len(rows), 12)
            self.assertEqual(rows["liver"]["status"], "predicted")
            self.assertEqual(rows["liver"]["score"], .5)
            self.assertEqual(rows["liver"]["reference_match"]["reference_labels"], [1])
            self.assertEqual(rows["liver"]["reference_match"]["partition"], "train")
            self.assertEqual(rows["liver"]["applicability"]["nearest_similarity"], 1.)
            self.assertTrue(rows["liver"]["applicability"]["exact_training_match"])
            self.assertFalse(rows["liver"]["applicability"]["novel_to_training"])
            self.assertEqual(rows["liver"]["uncertainty"]["individual_confidence"], "not_quantified")
            self.assertIsNone(rows["neural"]["score"])
            self.assertEqual(rows["neural"]["status"], "not_assessed")
            self.assertIn("model_data_unavailable_for_supported_endpoint", rows["kidney"]["limitations"])
            self.assertIn("analysis_code_sha256", report)
            json.dumps(report, allow_nan=False)

    def test_new_structure_and_unsupported_chemistry_do_not_borrow_reference_labels(self):
        with tempfile.TemporaryDirectory() as path, patch.dict(predict_structure.__globals__, {"MODEL_DIR": Path(path)}):
            synthetic_model(Path(path))
            row = predict_structure(parse_structure(smiles="c1ccccc1"))["endpoints"][0]
            self.assertFalse(row["reference_match"]["matched"])
            self.assertEqual(row["reference_match"]["reference_labels"], [])
            self.assertTrue(row["applicability"]["novel_to_training"])
            for value in ("[Pt]", "[CH3]"):
                self.assertTrue(all(endpoint["status"] == "not_assessed" and endpoint["score"] is None for endpoint in predict_structure(parse_structure(smiles=value))["endpoints"]))
            oversized = parse_structure(smiles="C" * 151)
            rows = predict_structure(oversized)["endpoints"]
            self.assertTrue(all(row["status"] == "not_assessed" and row["score"] is None for row in rows))
            self.assertIn("outside_small_molecule_model_scope", rows[0]["limitations"])

    def test_corrupt_or_incompatible_artifact_fails_without_a_score(self):
        with tempfile.TemporaryDirectory() as path, patch.dict(predict_structure.__globals__, {"MODEL_DIR": Path(path)}):
            directory = Path(path)
            model = synthetic_model(directory)
            (directory / "liver.json").write_text("{}")
            row = predict_structure(parse_structure(smiles="CCO"))["endpoints"][0]
            self.assertEqual(row["status"], "not_assessed")
            self.assertIsNone(row["score"])
            model["rdkit_version"] = "wrong-version"
            write_model(directory, model)
            self.assertEqual(predict_structure(parse_structure(smiles="CCO"))["endpoints"][0]["status"], "not_assessed")
            model["rdkit_version"] = rdBase.rdkitVersion
            del model["applicability"]
            write_model(directory, model)
            self.assertEqual(predict_structure(parse_structure(smiles="CCO"))["endpoints"][0]["status"], "not_assessed")
            malformed = parse_structure(smiles="CCO")
            malformed["canonical_smiles"] = "CCN"
            with self.assertRaises(ValueError):
                predict_structure(malformed)


if __name__ == "__main__":
    unittest.main()
