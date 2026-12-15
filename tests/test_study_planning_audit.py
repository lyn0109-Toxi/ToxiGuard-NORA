import unittest

from nora.compound_review import create_compound_project
from nora.study_planning import build_existing_study_audit, build_study_plan


def finding(text, kind="reported_safety_observation", **extra):
    return {"finding_id": "AHA-1", "document_id": "AHA-public-abstract", "source_url": "https://example.test/abstract",
            "endpoint_keys": ["cardiac"], "passage_kind": kind,
            "observation_units": [{"text": text, "kind": kind}], **extra}


class ExistingStudyPlanningTests(unittest.TestCase):
    def test_reported_tests_prioritize_full_reports_not_automatic_repeats(self):
        rows = [finding("Safety assessments showed no significant hERG inhibition, no blood pressure effects and no notable telemetry findings.")]
        audit = build_existing_study_audit(rows)
        self.assertEqual({x["test_key"] for x in audit}, {"herg", "blood_pressure", "telemetry"})
        self.assertTrue(all(x["evidence_sufficient"] is None and x["new_test_required"] is None for x in audit))
        p = create_compound_project("Candidate")
        plan = {x["endpoint_key"]: x for x in build_study_plan(p.assessment_input, rows)}
        cardiac = plan["cardiac"]
        self.assertEqual(cardiac["status"], "context_needed")
        self.assertEqual(cardiac["next_action_type"], "audit_existing_studies")
        self.assertEqual(len(cardiac["existing_evidence_audit"]), 3)
        self.assertIn("기존", cardiac["next_action_ko"])

    def test_eligibility_protocol_and_missing_terms_do_not_create_prior_tests(self):
        text = "Exclude elevated blood pressure. Planned hERG and telemetry data not available."
        for kind in ["eligibility_criteria", "protocol", "missing_information", "pharmacology", "unclassified"]:
            with self.subTest(kind=kind):
                self.assertEqual(build_existing_study_audit([finding(text, kind)]), [])
        self.assertEqual(build_existing_study_audit([{"endpoint_keys": ["cardiac"], "text": text}]), [])

    def test_repeated_units_in_one_document_do_not_multiply_same_prior_test(self):
        first = finding("No significant hERG current inhibition was reported.")
        second = finding("hERG current findings need the full report.", finding_id="AHA-2", source_location="Results")
        audit = build_existing_study_audit([first, second])
        self.assertEqual(len(audit), 1)
        self.assertEqual(audit[0]["finding_ids"], ["AHA-1", "AHA-2"])

    def test_english_method_names_with_korean_particles_remain_prior_test_hints(self):
        a = build_existing_study_audit([finding("hERG에서 유의한 억제가 없었고 원숭이 telemetry에서 소견이 없었다고 보고한다.")])
        self.assertEqual({x["test_key"] for x in a}, {"herg", "telemetry"})

    def test_all_conditional_plans_have_controls_exposure_decision_and_no_fake_numbers(self):
        p = create_compound_project("Candidate")
        plan = build_study_plan(p.assessment_input)
        self.assertEqual(len(plan), 12)
        for item in plan:
            self.assertFalse(item["new_experiments_performed"])
            self.assertTrue(item["controls_ko"] and item["readouts_ko"])
            self.assertTrue(item["exposure_condition_ko"] and item["decision_criteria_ko"])
            self.assertNotIn("30", item["exposure_condition_en"])
            self.assertNotIn("100", item["exposure_condition_en"])
            self.assertNotIn("NOAEL", item)


if __name__ == "__main__":
    unittest.main()
