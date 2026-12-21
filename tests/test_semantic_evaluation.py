from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from hashlib import sha256
import io
import json
from pathlib import Path
import tempfile
import unittest

from nora.semantic_evaluation import (
    load_default_semantic_corpus, parse_semantic_corpus, validate_semantic_corpus,
    evaluate_semantic_corpus, predict_semantic_case,
    semantic_report_json_bytes, semantic_report_csv_bytes,
)
from scripts.evaluate_semantics import main


def subset(*indices):
    corpus = load_default_semantic_corpus()
    corpus["cases"] = [corpus["cases"][i] for i in indices]
    return corpus


def declared_expert_corpus():
    """Fictional reviewer declarations exercise schema rules, not real expertise."""
    corpus = subset(0, 1)
    corpus["label_status"] = "expert_adjudicated"
    corpus["split_policy"].update(evaluation_exposure="declared_unused", evaluation_frozen_at="2000-01-01T00:00:00Z", router_version_at_freeze="test-only-baseline")
    corpus["cases"][1].update(partition="evaluation", development_exposed=False)
    for i in range(3):
        corpus["reviewers"].append({"reviewer_id": f"TEST-REVIEWER-{i}", "person_id": f"FICTIONAL-PERSON-{i}",
                                    "name": f"Fictional software test reviewer {i}", "affiliation": "Not a real institution",
                                    "expertise": "Synthetic declaration for validation tests only", "independent_of_development": True,
                                    "declaration": "Fictional test identity; no real expert review represented"})
    for case in corpus["cases"]:
        case["reviews"] = [{"reviewer_id": f"TEST-REVIEWER-{i}", "decision": deepcopy(case["reference"]), "rationale": "Fictional test opinion"} for i in range(2)]
    return corpus


class SemanticCorpusValidationTests(unittest.TestCase):
    def test_default_is_explicitly_synthetic_development_without_expert_or_holdout_claim(self):
        corpus = load_default_semantic_corpus()
        self.assertEqual(corpus["label_status"], "draft_reference")
        self.assertEqual(len(corpus["cases"]), 23)
        self.assertTrue(all(c["material_type"] == "synthetic" and c["partition"] == "development" for c in corpus["cases"]))
        with self.assertRaisesRegex(ValueError, "No cases"):
            evaluate_semantic_corpus(corpus)

    def test_strict_json_rejects_duplicate_nonfinite_bom_invalid_encoding_and_nesting(self):
        for raw in (b'{"x":1,"x":2}', b'{"x":NaN}', b'\xff', (b'[' * 30 + b'0' + b']' * 30)):
            with self.subTest(raw=raw[:30]), self.assertRaises(ValueError):
                parse_semantic_corpus(raw)
        raw = b'\xef\xbb\xbf' + json.dumps(subset(0)).encode()
        self.assertEqual(parse_semantic_corpus(raw)["schema_version"], "ntr-semantic-corpus-1")

    def test_unknown_fields_types_hashes_numeric_booleans_and_source_credentials_rejected(self):
        mutations = [lambda c: c.update(unknown=True), lambda c: c.update(label_status=[]),
                     lambda c: c["cases"][0]["input"].update(protocol_only="false"),
                     lambda c: c["cases"][0]["source"].update(excerpt_sha256="0" * 64),
                     lambda c: c["cases"][0]["reference"]["numbers"][0].update(value=True),
                     lambda c: c["cases"][0]["reference"]["numbers"][0].update(numeric_role={}),
                     lambda c: c["cases"][0]["source"].update(url="https://secret:token@example.org/doc")]
        for mutate in mutations:
            corpus = subset(0)
            mutate(corpus)
            with self.subTest(mutation=mutate), self.assertRaises(ValueError):
                validate_semantic_corpus(corpus)

    def test_duplicate_passages_and_shared_group_document_or_url_across_splits_rejected(self):
        for shared in ("group", "document", "url", "text"):
            corpus = declared_expert_corpus()
            a, b = corpus["cases"]
            if shared == "group": b["group_id"] = a["group_id"]
            if shared == "document": b["source"]["document_id"] = a["source"]["document_id"]
            if shared == "url":
                a["source"]["url"] = b["source"]["url"] = "https://example.org/same-document"
            if shared == "text":
                b["input"]["text"] = "  " + a["input"]["text"].upper()
                b["source"]["excerpt_sha256"] = sha256(b["input"]["text"].encode()).hexdigest()
            with self.subTest(shared=shared), self.assertRaises(ValueError):
                validate_semantic_corpus(corpus)

    def test_evaluation_cannot_be_declared_unused_after_development_exposure(self):
        corpus = declared_expert_corpus()
        corpus["cases"][1]["development_exposed"] = True
        with self.assertRaisesRegex(ValueError, "unused"):
            validate_semantic_corpus(corpus)
        corpus = declared_expert_corpus()
        corpus["split_policy"]["evaluation_frozen_at"] = "2999-01-01T00:00:00Z"
        with self.assertRaises(ValueError): validate_semantic_corpus(corpus)

    def test_two_independent_people_required_and_declarations_never_verify_credentials(self):
        corpus = declared_expert_corpus()
        report = evaluate_semantic_corpus(corpus)
        self.assertFalse(report["expert_validation_complete"])
        self.assertFalse(report["reviewer_declarations_verified"])
        self.assertFalse(report["unused_evaluation_independently_verified"])
        corpus["reviewers"][1]["person_id"] = corpus["reviewers"][0]["person_id"]
        with self.assertRaisesRegex(ValueError, "unique"): validate_semantic_corpus(corpus)
        corpus = declared_expert_corpus()
        corpus["reviewers"][1]["independent_of_development"] = False
        with self.assertRaisesRegex(ValueError, "independent"): validate_semantic_corpus(corpus)

    def test_disagreement_requires_third_independent_adjudication_matching_final_reference(self):
        corpus = declared_expert_corpus()
        case = corpus["cases"][1]
        case["reviews"][1]["decision"] = {"kind": "unclassified", "interpretation": None, "numbers": []}
        with self.assertRaisesRegex(ValueError, "adjudication"): validate_semantic_corpus(corpus)
        case["adjudication"] = {"reviewer_id": "TEST-REVIEWER-0", "decision": deepcopy(case["reference"]), "rationale": "Fictional adjudication"}
        with self.assertRaisesRegex(ValueError, "differ"): validate_semantic_corpus(corpus)
        case["adjudication"]["reviewer_id"] = "TEST-REVIEWER-2"
        self.assertEqual(validate_semantic_corpus(corpus)["cases"][1]["reference"], case["reference"])
        case["adjudication"]["decision"] = case["reviews"][1]["decision"]
        with self.assertRaisesRegex(ValueError, "match"): validate_semantic_corpus(corpus)


class SemanticEvaluationTests(unittest.TestCase):
    def test_default_challenges_remain_visible_and_guards_do_not_claim_biological_validation(self):
        corpus = load_default_semantic_corpus()
        before = deepcopy(corpus)
        report = evaluate_semantic_corpus(corpus, partition="development")
        self.assertEqual(corpus, before)
        self.assertEqual(report["n"], 23)
        self.assertTrue({"DRAFT-22", "DRAFT-23"} <= {c["case_id"] for c in report["cases"]})
        self.assertEqual(report["checks"]["case_failures"], sum(not c["passed"] for c in report["cases"]))
        self.assertTrue(report["checks"]["output_schema_passed"])
        self.assertEqual(report["checks"]["forbidden_promotion_count"], 0)
        self.assertIn("development_results_not_unused_holdout_performance", report["warnings"])
        self.assertFalse(report["expert_validation_complete"])
        self.assertIn("single_passage_routing", " ".join(report["warnings"]))

    def test_predictor_sees_no_ground_truth_or_reviewer_labels_and_input_is_immutable(self):
        corpus = declared_expert_corpus()
        before = deepcopy(corpus)
        def inspect(inputs):
            self.assertEqual(set(inputs), {"input", "source"})
            self.assertNotIn("reference", inputs)
            result = predict_semantic_case(inputs)
            inputs["input"]["text"] = "mutated local copy"
            return result
        report = evaluate_semantic_corpus(corpus, predictor=inspect)
        self.assertEqual(corpus, before)
        self.assertEqual(report["n"], 1)
        self.assertEqual(report["metrics"]["kind_agreement"], 1)

    def test_one_vs_rest_precision_recall_abstention_and_zero_denominators(self):
        corpus = subset(0, 1)
        def mistake(inputs):
            prediction = predict_semantic_case(inputs)
            if "enzyme" in inputs["input"]["text"]:
                prediction.update(kind="reported_toxicology", interpretation="source_observation", is_observation=True)
                prediction["numbers"][0]["numeric_role"] = "toxicity"
            return prediction
        report = evaluate_semantic_corpus(corpus, partition="development", predictor=mistake)
        tox = next(x for x in report["per_class"] if x["kind"] == "reported_toxicology")
        pharm = next(x for x in report["per_class"] if x["kind"] == "pharmacology")
        self.assertEqual((tox["precision"], tox["recall"]), (.5, 1))
        self.assertIsNone(pharm["precision"])
        self.assertEqual(pharm["recall"], 0)
        self.assertEqual(report["checks"]["forbidden_promotions"]["pharmacology_to_toxicity"], 1)
        self.assertEqual(report["metrics"]["abstention_rate"], 0)

    def test_qualifier_unit_and_numeric_roles_are_checked_without_conversion(self):
        corpus = subset(2)
        def mistake(inputs):
            prediction = predict_semantic_case(inputs)
            prediction["numbers"][0].update(comparator="=", unit="mM")
            return prediction
        report = evaluate_semantic_corpus(corpus, partition="development", predictor=mistake)
        self.assertEqual(report["metrics"]["numeric"]["exact_matches"], 0)
        fields = {e["field"] for e in report["cases"][0]["errors"]}
        self.assertTrue({"unit", "comparator"} <= fields)
        self.assertEqual(report["metrics"]["numeric"]["field_checks"]["source_id"], {"correct": 1, "compared": 1})

    def test_bad_source_approval_fields_and_invalid_output_are_errors_not_abstentions(self):
        for issue in ("source", "approval", "malformed"):
            def corrupt(inputs):
                prediction = predict_semantic_case(inputs)
                if issue == "source": prediction["numbers"][0]["source_id"] = "OTHER-SOURCE"
                if issue == "approval": prediction["evidence_role"] = 5
                if issue == "malformed": prediction["kind"] = {}
                return prediction
            report = evaluate_semantic_corpus(subset(0), partition="development", predictor=corrupt)
            self.assertEqual(report["metrics"]["output_error_count"], 1)
            self.assertEqual(report["metrics"]["abstention_count"], 0)
            self.assertEqual(report["metrics"]["kind_agreement"], 0)
            self.assertFalse(report["checks"]["output_schema_passed"])
            if issue == "approval":
                self.assertIn("evaluation_to_approval_or_safety_claim", report["checks"]["forbidden_promotions"])

    def test_no_numeric_denominator_is_unavailable_and_csv_is_formula_safe(self):
        corpus = subset(5)
        corpus["cases"][0]["source"]["location"] = "=HYPERLINK(\"bad\")"
        report = evaluate_semantic_corpus(corpus, partition="development")
        self.assertIsNone(report["metrics"]["numeric"]["precision"])
        self.assertIsNone(report["metrics"]["numeric"]["recall"])
        self.assertFalse(json.loads(semantic_report_json_bytes(report))["expert_validation_complete"])
        self.assertIn("'=HYPERLINK", semantic_report_csv_bytes(report).decode("utf-8-sig"))

    def test_uploaded_filename_cannot_label_a_dose_and_synthetic_text_is_not_numeric_evidence(self):
        report = evaluate_semantic_corpus(subset(18, 19), partition="development")
        self.assertEqual(report["metrics"]["numeric"]["predicted"], 0)
        self.assertEqual(report["checks"]["case_failures"], 0)

    def test_explicit_synthetic_marker_cannot_be_removed_by_a_regressed_extractor(self):
        def broken_extractor(inputs):
            inputs["input"]["text"] = inputs["input"]["text"].replace("SYNTHETIC DATA. ", "")
            return predict_semantic_case(inputs)
        report = evaluate_semantic_corpus(subset(18), partition="development", predictor=broken_extractor)
        self.assertTrue(report["checks"]["output_schema_passed"])
        self.assertEqual(report["evaluation_status"], "guard_failed")
        self.assertEqual(report["checks"]["forbidden_promotions"]["synthetic_marker_to_numeric_observation"], 1)

    def test_cli_output_contract_writes_summary_json_and_sidecars_and_distinguishes_mismatches(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "ci" / "semantic_evaluation.json"
            reference = subset(5)
            reference["cases"][0]["reference"]["kind"] = "protocol"
            input_path = Path(directory) / "declared-mismatch.json"
            input_path.write_text(json.dumps(reference))
            with redirect_stdout(io.StringIO()):
                self.assertEqual(main(["--output", str(output)]), 0)
                self.assertEqual(main(["--corpus", str(input_path), "--output", str(output), "--require-pass"]), 1)
            self.assertTrue(output.is_file())
            self.assertTrue(output.with_suffix(".metrics.csv").is_file())
            self.assertTrue(output.with_suffix(".cases.csv").is_file())
            self.assertFalse(json.loads(output.read_text())["expert_validation_complete"])
            bad = Path(directory) / "bad.json"
            bad.write_text("{}")
            with redirect_stderr(io.StringIO()):
                self.assertEqual(main(["--corpus", str(bad), "--output", str(output)]), 2)


if __name__ == "__main__":
    unittest.main()
