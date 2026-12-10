from __future__ import annotations

from copy import deepcopy
import unittest

from nora.assertions import apply_reviewed_assertions, reviewed_assertion_conflicts
from nora.assessment_service import assess_project, record_expert_review
from nora.assurance_demo import build_demo_project
from nora.evidence import EvidenceAssertion, extract_document
from nora.evidence_review import application_blockers, evidence_gap_rows
from nora.models import AssessmentInput
from nora.projects import ProjectBundle


def numeric_claim(value: str, value_type: str = "int", path: str = "ai_model.training_sample_size"):
    document = extract_document(("Synthetic numeric source: " + value).encode(), "numeric.txt", "text/plain")
    document.source_kind = "customer_evidence"
    segment = document.segments[0]
    claim = EvidenceAssertion(
        assertion_id="AST-NUMERIC", category="가상 수치", field_path=path,
        label_ko="가상 수치", proposed_value=value, value_type=value_type,
        source_document_id=document.document_id, source_document_name=document.name,
        source_location=segment.location, source_excerpt=segment.text,
        confidence=1.0, review_status="승인",
    )
    return document, claim


class AssertionNumericValueTests(unittest.TestCase):
    def test_integer_application_preserves_exact_counts_and_valid_notation(self):
        for value, expected in (("1000.0", 1000), ("1e3", 1000),
                                ("9007199254740993", 9007199254740993)):
            with self.subTest(value=value):
                document, claim = numeric_claim(value)
                original = AssessmentInput()
                before = original.to_dict()
                updated = apply_reviewed_assertions(original, [claim], documents=[document])
                self.assertEqual(updated.ai_model.training_sample_size, expected)
                self.assertIs(type(updated.ai_model.training_sample_size), int)
                self.assertEqual(original.to_dict(), before)
                self.assertEqual(claim.proposed_value, value)

    def test_invalid_numeric_values_are_visible_blockers_and_never_applied(self):
        cases = (("3.9", "int"), ("NaN", "int"), ("Infinity", "int"),
                 ("1e10000", "int"), ("NaN", "float"), ("Infinity", "float"),
                 ("1e309", "float"), ("1e-9999", "float"), ("9%5", "float"))
        for value, kind in cases:
            with self.subTest(value=value, kind=kind):
                path = "ai_model.training_sample_size" if kind == "int" else "ai_model.sensitivity_percent"
                document, claim = numeric_claim(value, kind, path)
                self.assertIn("assertion_numeric_value_invalid", application_blockers([claim], [document])[claim.assertion_id])
                rows = {row["field_path"]: row for row in evidence_gap_rows([claim], [document])}
                self.assertEqual(rows[path]["review_state"], "source_review_required")
                original = AssessmentInput()
                before = original.to_dict()
                for documents in (None, [document]):
                    with self.assertRaises(ValueError):
                        apply_reviewed_assertions(original, [claim], documents=documents)
                self.assertEqual(original.to_dict(), before)
                self.assertEqual(claim.proposed_value, value)

    def test_unreviewed_invalid_candidate_remains_available_for_correction(self):
        document, claim = numeric_claim("Infinity")
        claim.review_status = "제안됨"
        self.assertFalse(application_blockers([claim], [document]))
        original = AssessmentInput()
        updated = apply_reviewed_assertions(original, [claim], documents=[document])
        self.assertEqual(updated.ai_model.training_sample_size, original.ai_model.training_sample_size)
        self.assertEqual(claim.proposed_value, "Infinity")

    def test_equivalent_source_notation_is_not_a_conflict_but_distinct_values_are(self):
        for kind, left, right in (("int", "4850", "4850.0"),
                                  ("float", "95%", "95.0"),
                                  ("int", "1000", "1e3")):
            with self.subTest(kind=kind, left=left, right=right):
                document, claim = numeric_claim(left, kind)
                equivalent = deepcopy(claim)
                equivalent.assertion_id += "-EQUIVALENT"
                equivalent.proposed_value = right
                self.assertFalse(reviewed_assertion_conflicts([claim, equivalent]))
                row = next(row for row in evidence_gap_rows([claim, equivalent], [document])
                           if row["field_path"] == claim.field_path)
                self.assertEqual(row["review_state"], "reviewed_source_linked")
        _, claim = numeric_claim("9007199254740992")
        different = deepcopy(claim)
        different.assertion_id += "-DIFFERENT"
        different.proposed_value = "9007199254740993"
        self.assertEqual(reviewed_assertion_conflicts([claim, different])[claim.field_path],
                         ["9007199254740992", "9007199254740993"])

    def test_imported_invalid_reviewed_values_fail_closed_at_strict_assessment(self):
        for path, value in (("ai_model.training_sample_size", "3.9"),
                            ("ai_model.training_sample_size", "Infinity"),
                            ("ai_model.sensitivity_percent", "NaN"),
                            ("ai_model.sensitivity_percent", "1e309")):
            with self.subTest(path=path, value=value):
                project = build_demo_project()
                claim = next(item for item in project.assertions if item.field_path == path)
                claim.proposed_value = value
                if path == "ai_model.sensitivity_percent":
                    claim.value_type = "float"
                imported = ProjectBundle.from_dict(project.to_dict())
                record_expert_review(imported, "Synthetic reviewer", "Numeric input regression only")
                assessed = assess_project(imported)
                self.assertEqual(assessed.evidence_role, 0)
                self.assertFalse(assessed.audit["provenance_verified"])
                self.assertIn("assertion_numeric_value_invalid", assessed.audit["source_blockers"][claim.assertion_id])
                self.assertEqual(next(item.proposed_value for item in imported.assertions
                                      if item.assertion_id == claim.assertion_id), value)

    def test_integer_overflow_text_no_longer_crashes_or_satisfies_different_source_value(self):
        project = build_demo_project()
        path = "ai_model.training_sample_size"
        next(item for item in project.assertions if item.field_path == path).proposed_value = "1e309"
        assessed = assess_project(project)
        self.assertLessEqual(assessed.evidence_role, 3)
        self.assertIn(path, assessed.audit["missing_source_fields"])
        updated = apply_reviewed_assertions(project.assessment_input, project.assertions, documents=project.documents)
        self.assertEqual(updated.ai_model.training_sample_size, 10 ** 309)

    def test_equivalent_numeric_source_keeps_a_supported_r4_fixture_eligible(self):
        project = build_demo_project()
        claim = next(item for item in project.assertions if item.field_path == "ai_model.training_sample_size")
        equivalent = deepcopy(claim)
        equivalent.assertion_id += "-EQUIVALENT"
        equivalent.proposed_value += ".0"
        project.assertions.append(equivalent)
        record_expert_review(project, "Synthetic reviewer", "Equivalent source notation regression only")
        assessed = assess_project(project)
        self.assertEqual(assessed.evidence_role, 4)
        self.assertFalse(assessed.audit["assertion_conflicts"])
        self.assertEqual(claim.proposed_value, "4850")
        self.assertEqual(equivalent.proposed_value, "4850.0")


if __name__ == "__main__":
    unittest.main()
