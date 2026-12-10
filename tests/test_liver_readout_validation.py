"""Synthetic application-boundary regressions, not scientific qualification."""
from __future__ import annotations

from hashlib import sha256
import unittest

from nora.assessment_service import assess_project, missing_source_fields, record_expert_review
from nora.assurance_demo import build_demo_project


def source_backed_liver_readouts(readouts: list[str], *, replacement: bool = False):
    """Change the fictional source, accepted assertion and input together.

    A lower role must follow from endpoint suitability, rather than from a
    stale expert snapshot or a mismatch between a source claim and its input.
    """
    project = build_demo_project("liver", replacement=replacement)
    project.assessment_input.nam_assay.endpoints = list(readouts)
    for assertion in project.assertions:
        if assertion.field_path != "nam_assay.endpoints":
            continue
        assertion.proposed_value = " | ".join(readouts)
        assertion.source_excerpt = f"가상 검증 원문: nam_assay.endpoints = {assertion.proposed_value}"
        document = next(item for item in project.documents if item.document_id == assertion.source_document_id)
        segment = next(item for item in document.segments if item.location == assertion.source_location)
        segment.text = assertion.source_excerpt
        document.extracted_text = "가상 소프트웨어 검증용 원문\n" + "\n".join(item.text for item in document.segments)
        encoded = document.extracted_text.encode("utf-8")
        document.sha256 = sha256(encoded).hexdigest()
        document.byte_size = len(encoded)
    record_expert_review(project, "가상 검토자", "현재 가상 간독성 readout의 적합성 경계 검사")
    return project


class LiverReadoutValidationTests(unittest.TestCase):
    def test_source_verified_liver_baselines_keep_r4_and_narrow_r5(self):
        for replacement, expected in ((False, 4), (True, 5)):
            with self.subTest(replacement=replacement):
                result = assess_project(build_demo_project("liver", replacement=replacement))
                self.assertEqual(result.evidence_role, expected, result.rule_trace)
                gates = {row["gate"]: row for row in result.rule_trace}
                self.assertEqual(gates["endpoint_readout_relevance"]["status"], "PASS")
                self.assertEqual(gates["endpoint_functional_readout"]["status"], "PASS")

    def test_source_verified_empty_or_wrong_liver_readouts_cannot_reach_r4(self):
        for readouts in ([], ["DNA damage"]):
            for replacement in (False, True):
                with self.subTest(readouts=readouts, replacement=replacement):
                    project = source_backed_liver_readouts(readouts, replacement=replacement)
                    self.assertEqual(missing_source_fields(project), [])
                    result = assess_project(project)
                    self.assertTrue(result.ontology_validation["conforms"], result.ontology_validation["issues"])
                    self.assertTrue(result.audit["provenance_verified"])
                    self.assertTrue(result.audit["expert_review_valid"])
                    self.assertEqual(result.evidence_role, 1, result.rule_trace)
                    gate = next(row for row in result.rule_trace if row["gate"] == "endpoint_readout_relevance")
                    self.assertEqual((gate["rule_id"], gate["status"], gate["maximum_role"]), ("ET-R002", "FAIL", 1))

    def test_generic_viability_without_liver_function_is_at_most_r2(self):
        project = source_backed_liver_readouts(["Cell viability / ATP"])
        result = assess_project(project)
        self.assertTrue(result.audit["provenance_verified"])
        self.assertTrue(result.audit["expert_review_valid"])
        self.assertEqual(result.evidence_role, 2, result.rule_trace)
        gates = {row["gate"]: row for row in result.rule_trace}
        self.assertEqual(gates["endpoint_readout_relevance"]["status"], "PASS")
        self.assertEqual(gates["endpoint_functional_readout"]["status"], "FAIL")

    def test_clearing_readouts_cannot_reuse_prior_source_claims_for_r4(self):
        project = build_demo_project("liver")
        project.assessment_input.nam_assay.endpoints = []
        record_expert_review(project, "가상 검토자", "입력에서 readout을 제거한 현재 snapshot 검사")
        result = assess_project(project)
        self.assertTrue(result.audit["provenance_verified"])
        self.assertTrue(result.audit["expert_review_valid"])
        self.assertEqual(result.evidence_role, 1, result.rule_trace)


if __name__ == "__main__":
    unittest.main()
