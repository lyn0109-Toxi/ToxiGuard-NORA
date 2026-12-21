"""Language routing keeps study plans and reported null findings in scope."""
import unittest

from nora.evidence_semantics import classify_passage


class SemanticsLanguageRegressionTests(unittest.TestCase):
    def test_explicit_korean_future_assessment_is_a_plan(self):
        for text in ("향후 간독성을 평가한다.", "추후 신독성을 측정할 예정이다."):
            with self.subTest(text=text):
                result = classify_passage(text)
                self.assertEqual(result["kind"], "protocol")
                self.assertFalse(result["is_observation"])
        past = classify_passage("간독성을 평가했다. ALT 증가가 관찰되었다.")
        self.assertEqual(past["kind"], "reported_safety_observation")

    def test_no_observed_toxicity_is_an_author_report_without_safety_certification(self):
        result = classify_passage("No toxicity was observed in this liver assay.")
        self.assertEqual(result["interpretation"], "author_reported_no_effect")
        self.assertIn("no finding is a product safety confirmation", result["source_context_warning"])
        missing = classify_passage("Toxicity results were not reported in the liver assay.")
        self.assertEqual(missing["kind"], "missing_information")
        self.assertIsNone(missing["interpretation"])


if __name__ == "__main__":
    unittest.main()
