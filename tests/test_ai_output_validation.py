"""Fictional output-presence cases; these do not validate an AI model."""
from __future__ import annotations

from hashlib import sha256
import unittest

from nora.assessment_service import assess_project, critical_source_fields, missing_source_fields, record_expert_review
from nora.assurance_demo import build_demo_project
from nora.evidence import EvidenceAssertion, SourceSegment
from nora.role_policy import ai_result_is_available


def source_backed_ai_output(value: str, *, use_nam: bool, endpoint: str = "liver"):
    """Keep the fictional inputs, accepted claims and source text consistent."""
    project = build_demo_project(endpoint)
    project.assessment_input.ai_model.use_ai = True
    project.assessment_input.ai_model.result = value
    project.assessment_input.nam_assay.use_nam = use_nam
    paths = {assertion.field_path for assertion in project.assertions}
    for index, path in enumerate(critical_source_fields(project.assessment_input, require_compound_identity=True)):
        if path in paths:
            continue
        document = project.documents[0]
        project.assertions.append(EvidenceAssertion(
            assertion_id=f"AST-SYNTHETIC-OUTPUT-{index}", category="가상 소프트웨어 검증", field_path=path,
            label_ko=path, proposed_value="", value_type="str", source_document_id=document.document_id,
            source_document_name=document.name, source_location=f"가상 출력 검증 항목 {index}",
            source_excerpt="", confidence=1.0, review_status="승인", reviewer_note="가상 fixture 값의 일치만 검사",
            reviewed_by="가상 검토자", reviewed_at_utc="2026-12-09T00:00:00+00:00",
        ))
    for assertion in project.assertions:
        section, field = assertion.field_path.split(".", 1)
        actual = getattr(getattr(project.assessment_input, section), field)
        if isinstance(actual, bool):
            assertion.proposed_value, assertion.value_type = ("true" if actual else "false"), "bool"
        elif isinstance(actual, int):
            assertion.proposed_value, assertion.value_type = str(actual), "int"
        elif isinstance(actual, float):
            assertion.proposed_value, assertion.value_type = str(actual), "float"
        elif isinstance(actual, list):
            assertion.proposed_value, assertion.value_type = " | ".join(actual), "list"
        else:
            assertion.proposed_value, assertion.value_type = str(actual), "str"
        assertion.source_excerpt = f"가상 출력 검증: {assertion.field_path} = {assertion.proposed_value}"
    for document in project.documents:
        document.segments = [SourceSegment(assertion.assertion_id, assertion.source_location, assertion.source_excerpt)
                             for assertion in project.assertions if assertion.source_document_id == document.document_id]
        document.extracted_text = "가상 소프트웨어 검증용 원문\n" + "\n".join(segment.text for segment in document.segments)
        data = document.extracted_text.encode("utf-8")
        document.sha256, document.byte_size = sha256(data).hexdigest(), len(data)
    record_expert_review(project, "가상 검토자", "현재 가상 AI 출력의 제공 여부 검사")
    return project


class AIOutputValidationTests(unittest.TestCase):
    def test_unavailable_ai_without_valid_nam_is_r0(self):
        for value in ("", "미평가", "UNRECOGNIZED"):
            with self.subTest(result=value):
                project = source_backed_ai_output(value, use_nam=False)
                self.assertEqual(missing_source_fields(project), [])
                result = assess_project(project)
                self.assertTrue(result.ontology_validation["conforms"], result.ontology_validation["issues"])
                self.assertTrue(result.audit["provenance_verified"])
                self.assertTrue(result.audit["expert_review_valid"])
                self.assertEqual(result.evidence_role, 0, result.rule_trace)
                gates = {row["gate"]: row for row in result.rule_trace}
                self.assertEqual(gates["usable_primary_method"]["status"], "FAIL")
                self.assertEqual(gates["ai_output_availability"]["maximum_role"], 0)

    def test_valid_nam_does_not_turn_missing_ai_output_into_high_impact_evidence(self):
        for value in ("", "미평가", "UNRECOGNIZED"):
            with self.subTest(result=value):
                result = assess_project(source_backed_ai_output(value, use_nam=True))
                self.assertTrue(result.audit["provenance_verified"])
                self.assertTrue(result.audit["expert_review_valid"])
                self.assertEqual(result.evidence_role, 3, result.rule_trace)
                gates = {row["gate"]: row for row in result.rule_trace}
                self.assertEqual(gates["usable_primary_method"]["status"], "PASS")
                self.assertEqual((gates["ai_output_availability"]["status"], gates["ai_output_availability"]["maximum_role"]), ("FAIL", 3))

    def test_recognized_boundary_outputs_keep_the_existing_conditional_ceiling(self):
        for value in ("경계 / 불확실", "경계 / 불명확", "불확실", "경계"):
            with self.subTest(result=value):
                project = source_backed_ai_output(value, use_nam=False)
                self.assertTrue(ai_result_is_available(project.assessment_input))
                result = assess_project(project)
                self.assertEqual(result.evidence_role, 2, result.rule_trace)
                gates = {row["gate"]: row for row in result.rule_trace}
                self.assertEqual(gates["ai_output_availability"]["status"], "PASS")
                self.assertEqual((gates["determinate_result"]["status"], gates["determinate_result"]["maximum_role"]), ("UNKNOWN", 3))
                self.assertEqual(result.toxicity_direction, "불확실")

    def test_quantitative_output_is_available_only_in_the_exposure_profile(self):
        for endpoint, expected in (("exposure", 2), ("liver", 0)):
            with self.subTest(endpoint=endpoint):
                project = source_backed_ai_output("정량 노출예측", use_nam=False, endpoint=endpoint)
                self.assertEqual(ai_result_is_available(project.assessment_input), endpoint == "exposure")
                self.assertEqual(missing_source_fields(project), [])
                result = assess_project(project)
                self.assertTrue(result.audit["provenance_verified"])
                self.assertEqual(result.evidence_role, expected, result.rule_trace)
                if endpoint == "exposure":
                    self.assertEqual(result.toxicity_direction, "노출 근거 — 독성 방향 미판정")


if __name__ == "__main__":
    unittest.main()
