from copy import deepcopy
import unittest

from nora.assessment_readiness import build_assessment_readiness, is_known_value
from nora.assessment_service import project_snapshot
from nora.compound_review import create_compound_project


class AssessmentReadinessTests(unittest.TestCase):
    def test_placeholders_do_not_satisfy_scientific_input_presence(self):
        for value in ["", "미확인", "예정 기간 미확인", "unknown", "Not provided", "TBD", "n/a", None, False, 0]:
            with self.subTest(value=value):self.assertFalse(is_known_value(value))
        for value in ["14 days", "1 mg/kg", "IV", "v2.1"]:
            self.assertTrue(is_known_value(value))

    def test_readiness_is_readonly_and_names_missing_fields(self):
        p = create_compound_project("Candidate")
        before = deepcopy(p.to_dict())
        result = build_assessment_readiness(p)
        self.assertIn("product.treatment_duration", result["blocking_fields"])
        self.assertIn("product.frequency", result["blocking_fields"])
        self.assertIn("review_metadata.product_version", result["blocking_fields"])
        self.assertIn("exposure_basis", result["blocking_fields"])
        self.assertEqual(result["status"], "input_needed")
        self.assertEqual(p.to_dict(), before)

    def test_filling_four_schema_fields_does_not_mark_method_or_review_ready(self):
        p = create_compound_project("Candidate")
        inp = p.assessment_input
        inp.review_metadata.product_version = "lot2"
        inp.product.treatment_duration = "14 days"
        inp.product.frequency = "Once daily"
        inp.product.planned_dose = "1 mg/kg"
        inp.ai_model.use_ai = False
        inp.nam_assay.use_nam = False
        before = deepcopy(p.to_dict())
        result = build_assessment_readiness(p)
        groups = {g["key"]: g for g in result["groups"]}
        self.assertEqual(groups["method"]["status"], "not_available")
        self.assertEqual(groups["provenance"]["status"], "review_needed")
        self.assertEqual(groups["expert"]["status"], "not_reviewed")
        self.assertTrue(all(not f["source_reviewed"] for f in result["fields"]))
        self.assertEqual(p.to_dict(), before)

    def test_default_negative_ai_output_without_model_identity_is_not_a_method(self):
        p = create_compound_project("Candidate")
        p.assessment_input.ai_model.use_ai = True
        p.assessment_input.ai_model.result = "음성 / 낮은 위험 예측"
        groups = {g["key"]: g for g in build_assessment_readiness(p)["groups"]}
        self.assertEqual(groups["method"]["status"], "not_available")

    def test_question_can_explicitly_describe_unknown_data_without_confirming_them(self):
        p = create_compound_project("Candidate")
        p.assessment_input.context_of_use.question_of_interest = "예정 노출이 미확인인 상황에서 간독성 자료를 어떻게 해석할 것인가?"
        r = build_assessment_readiness(p)
        f = next(x for x in r["fields"] if x["field_path"] == "context_of_use.question_of_interest")
        self.assertEqual(f["status"], "provided_unverified")
        self.assertIn("exposure_basis", r["blocking_fields"])

    def test_imported_audit_cannot_attest_expert_or_ontology_readiness(self):
        p = create_compound_project("Candidate")
        p.last_result = {"audit": {"snapshot_hash": project_snapshot(p), "expert_review_valid": True,
                                    "provenance_verified": True}, "ontology_validation": {"conforms": True}}
        result = build_assessment_readiness(p)
        self.assertTrue(result["result_is_current"])
        self.assertEqual(result["result_origin"], "stored_result_requires_rerun")
        groups = {g["key"]: g for g in result["groups"]}
        self.assertEqual(groups["expert"]["status"], "not_reviewed")
        self.assertEqual(groups["ontology"]["status"], "not_checked")

    def test_stale_result_does_not_supply_current_issue_or_review_status(self):
        p = create_compound_project("Candidate")
        p.last_result = {"audit": {"snapshot_hash": "stale", "expert_review_valid": True},
                         "ontology_validation": {"conforms": True, "issues": [{"path": "old"}]}}
        result = build_assessment_readiness(p)
        self.assertFalse(result["result_is_current"])
        self.assertEqual(result["ontology_issues"], [])


if __name__ == "__main__":
    unittest.main()
