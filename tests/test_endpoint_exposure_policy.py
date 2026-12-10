from __future__ import annotations

from hashlib import sha256
import unittest

from nora.assessment_service import assess_project, record_expert_review
from nora.assurance_demo import build_demo_project
from nora.i18n import localize_result


def _acute_source_linked_project(endpoint: str):
    """Fictional assay exposure, not a proposed real-world study design."""
    project = build_demo_project(endpoint)
    inp = project.assessment_input
    inp.product.human_cmax = ""
    inp.product.human_auc = ""
    inp.product.distribution_status = "없음"
    inp.nam_assay.exposure_design = "단회/급성 노출"
    inp.nam_assay.qivive_pbpk = "없음"
    inp.nam_assay.measured_exposure = "측정 안 됨"
    inp.nam_assay.nominal_exposure = "가상 assay 농도 범위: 0.1–10 µM"
    inp.review_metadata.nam_exposure_duration = "가상 assay의 24시간 관찰창"
    inp.review_metadata.nam_exposure_schedule = "가상 assay의 단회 첨가"
    inp.review_metadata.nam_exposure_route = "가상 시험계의 정의된 직접 접촉"
    _reissue_source_statements(project)
    record_expert_review(project, "가상 assay 검토자", f"가상 {endpoint} assay의 명시된 조건과 사용범위")
    return project


def _reissue_source_statements(project):
    inp = project.assessment_input

    # Reissue the explicitly fictional source statements for this scenario,
    # rather than certifying changed inputs with the original demo snapshot.
    for assertion in project.assertions:
        section, attribute = assertion.field_path.split(".", 1)
        value = getattr(getattr(inp, section), attribute)
        if isinstance(value, bool):
            text = "true" if value else "false"
        elif isinstance(value, list):
            text = " | ".join(value)
        else:
            text = str(value)
        assertion.proposed_value = text
        assertion.source_excerpt = f"가상 assay 시나리오: {assertion.field_path} = {text}"
        document = next(item for item in project.documents if item.document_id == assertion.source_document_id)
        segment = next(item for item in document.segments if item.location == assertion.source_location)
        segment.text = assertion.source_excerpt
    for document in project.documents:
        document.extracted_text = "가상 소프트웨어 검증용 자료.\n" + "\n".join(item.text for item in document.segments)
        content = document.extracted_text.encode("utf-8")
        document.sha256 = sha256(content).hexdigest()
        document.byte_size = len(content)


class EndpointExposurePolicyTests(unittest.TestCase):
    def test_specialty_assay_source_can_support_r4_without_systemic_pbpk(self):
        for endpoint in ("genetic", "reproductive", "carcinogenic", "local_tolerance"):
            with self.subTest(endpoint=endpoint):
                project = _acute_source_linked_project(endpoint)
                result = assess_project(project)
                self.assertTrue(result.ontology_validation["conforms"])
                self.assertTrue(result.audit["provenance_verified"])
                self.assertEqual(result.evidence_role, 4)
                english = " ".join(localize_result(result, project.assessment_input, "en")["interpretations"])
                self.assertNotIn("not a Reliable Negative", english)
                self.assertNotIn("acute single-exposure NAM", english)
                gates = {item["gate"]: item for item in result.rule_trace}
                self.assertEqual(gates["assay_exposure_context"]["status"], "PASS")
                for name in ("negative_actual_exposure", "repeat_exposure_alignment", "quantitative_exposure_translation"):
                    self.assertEqual(gates[name]["status"], "NOT_APPLICABLE")

    def test_liver_still_requires_systemic_repeat_exposure_translation(self):
        project = _acute_source_linked_project("liver")
        result = assess_project(project)
        self.assertTrue(result.ontology_validation["conforms"])
        self.assertTrue(result.audit["provenance_verified"])
        self.assertLessEqual(result.evidence_role, 2)
        english = " ".join(localize_result(result, project.assessment_input, "en")["interpretations"])
        self.assertIn("not a Reliable Negative", english)
        self.assertIn("acute single-exposure NAM", english)
        gates = {item["gate"]: item for item in result.rule_trace}
        for name in ("negative_actual_exposure", "repeat_exposure_alignment", "quantitative_exposure_translation"):
            self.assertEqual(gates[name]["status"], "FAIL")

    def test_generic_viability_cannot_substitute_for_renal_function(self):
        project = build_demo_project("kidney")
        project.assessment_input.nam_assay.endpoints = ["Cell viability / ATP"]
        _reissue_source_statements(project)
        record_expert_review(project, "가상 신독성 검토자", "신장 assay의 명시된 검토 범위")
        result = assess_project(project)
        self.assertTrue(result.ontology_validation["conforms"])
        self.assertTrue(result.audit["provenance_verified"])
        self.assertEqual(result.evidence_role, 2)
        gates = {item["gate"]: item for item in result.rule_trace}
        self.assertEqual(gates["endpoint_readout_relevance"]["status"], "PASS")
        self.assertEqual(gates["endpoint_functional_readout"]["status"], "FAIL")
        self.assertEqual(gates["quantitative_exposure_translation"]["status"], "PASS")


if __name__ == "__main__":
    unittest.main()
