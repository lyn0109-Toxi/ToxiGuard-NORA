from __future__ import annotations

import copy
import json
import unittest
from types import SimpleNamespace

from rdflib import Graph, Literal, RDF, XSD

from nora.models import AssessmentInput, AssessmentResult
from nora.ntr_ontology import AI, ASSESSMENT, EVIDENCE, NTR, build_review_graph, validate_review_graph


def complete_input() -> AssessmentInput:
    inp = AssessmentInput()
    inp.ai_model.use_ai = False
    inp.product.product_name = "Synthetic siRNA LNP"
    inp.product.planned_dose = "1 mg/kg (synthetic example)"
    inp.product.frequency = "Weekly (synthetic example)"
    inp.product.treatment_duration = "28 days (synthetic example)"
    inp.context_of_use.question_of_interest = "Can this scoped NAM evidence support an early liver toxicity decision?"
    inp.review_metadata.sponsor_name = "Synthetic sponsor"
    inp.review_metadata.product_version = "Formulation 1"
    inp.review_metadata.test_article_batch = "SYNTH-B001"
    inp.review_metadata.population = "Synthetic adult population"
    inp.review_metadata.nam_method_id = "SYNTH-METHOD"
    inp.review_metadata.nam_method_version = "1"
    inp.review_metadata.nam_protocol_id = "SYNTH-PROTOCOL"
    inp.review_metadata.nam_protocol_version = "1"
    inp.review_metadata.nam_exposure_route = "Direct culture-medium dosing (synthetic)"
    inp.review_metadata.nam_exposure_duration = "24 hours (synthetic)"
    inp.review_metadata.nam_exposure_schedule = "Single administration (synthetic)"
    inp.nam_assay.nominal_exposure = "100 ng/mL (synthetic example)"
    return inp


def document(**overrides):
    data = {"document_id": "DOC-1", "name": "synthetic-report.txt", "sha256": "a" * 64}
    data.update(overrides)
    return SimpleNamespace(**data)


def assertion(**overrides):
    data = {
        "assertion_id": "ASSERT-1", "field_path": "nam_assay.result", "proposed_value": "음성",
        "source_document_id": "DOC-1", "source_location": "p. 12 table 3", "source_excerpt": "Synthetic negative result",
        "review_status": "승인", "reviewed_by": "Synthetic reviewer", "reviewed_at_utc": "2026-12-09T14:00:00Z",
    }
    data.update(overrides)
    return SimpleNamespace(**data)


def result(role: int = 2, **audit_overrides) -> AssessmentResult:
    audit = {"snapshot_hash": "f" * 64, "rule_set_version": "synthetic-policy-1"}
    audit.update(audit_overrides)
    return AssessmentResult(
        evidence_role=role, evidence_role_code=f"R{role}", evidence_role_name="Synthetic role",
        evidence_role_description="Synthetic internal evidence-role decision", animal_use_status="No regulatory action",
        animal_use_description="Synthetic", model_risk="낮음", residual_uncertainty="높음", evidence_stream_count=1,
        evidence_confidence="낮음", toxicity_direction="불명확", prediction_reliability="불명확", development_concern="미확인",
        ai_credibility_profile={}, scores={"방법 신뢰성": 2.5, "후보 적용성": 2.0}, gates=[], data_gaps=[],
        observations=[], interpretations=[], development_relevance=[], recommendations=[], audit=audit,
        conclusion_state="insufficient_evidence",
    )


class NtrOntologyTests(unittest.TestCase):
    def test_complete_scoped_case_and_result_conform(self):
        graph = build_review_graph(complete_input(), result(), [assertion()], [document()], "P1", "Synthetic project")
        report = validate_review_graph(graph)
        self.assertTrue(report["conforms"], report["issues"])
        self.assertEqual(len(list(graph.subjects(RDF.type, NTR.DimensionAssessment))), 7)
        self.assertTrue(report["report_turtle"])
        json.dumps(report)

    def test_missing_metadata_is_reported_not_filled_with_placeholders(self):
        inp = complete_input()
        inp.review_metadata.nam_method_version = ""
        inp.review_metadata.nam_exposure_duration = ""
        graph = build_review_graph(inp, assertions=[assertion()], documents=[document()])
        report = validate_review_graph(graph)
        self.assertFalse(report["conforms"])
        self.assertIn(str(NTR.version), {issue["path"] for issue in report["issues"]})
        self.assertIn(str(NTR.duration), {issue["path"] for issue in report["issues"]})

    def test_manual_card_does_not_manufacture_source_or_review(self):
        graph = build_review_graph(complete_input())
        self.assertEqual(list(graph.subjects(RDF.type, EVIDENCE.EvidenceAssertion)), [])
        self.assertEqual(list(graph.subjects(RDF.type, NTR.AssertionReview)), [])
        self.assertEqual(list(graph.objects(None, NTR.hasEvidenceLink)), [])
        self.assertEqual(list(graph.subjects(RDF.type, NTR.Conclusion)), [])

    def test_metadata_claim_does_not_become_experimental_measurement(self):
        claim = assertion(field_path="ai_model.model_name", proposed_value="Example model")
        graph = build_review_graph(complete_input(), assertions=[claim], documents=[document()])
        self.assertEqual(list(graph.objects(None, NTR.derivedFromObservation)), [])
        self.assertEqual(list(graph.objects(None, NTR.numericValue)), [])

    def test_draft_and_rejected_claims_are_raw_and_unselected(self):
        draft = assertion(review_status="제안됨", reviewed_by="", reviewed_at_utc="", source_document_id="", source_location="")
        rejected = assertion(assertion_id="REJECTED", review_status="거절", reviewed_by="", reviewed_at_utc="", source_document_id="", source_location="")
        graph = build_review_graph(complete_input(), assertions=[draft, rejected])
        self.assertEqual(len(list(graph.subjects(RDF.type, EVIDENCE.EvidenceAssertion))), 2)
        self.assertEqual(list(graph.objects(None, NTR.hasEvidenceLink)), [])
        self.assertTrue(validate_review_graph(graph)["conforms"])

    def test_legacy_approved_claim_does_not_get_a_fabricated_reviewer(self):
        graph = build_review_graph(complete_input(), assertions=[assertion(reviewed_by="", reviewed_at_utc="")], documents=[document()])
        report = validate_review_graph(graph)
        self.assertFalse(report["conforms"])
        self.assertEqual(list(graph.objects(None, NTR.reviewedBy)), [])
        self.assertIn(str(NTR.reviewedBy), {issue["path"] for issue in report["issues"]})

    def test_missing_or_ambiguous_source_is_not_resolved_to_another_document(self):
        for documents in ([], [document(), document(sha256="b" * 64)]):
            with self.subTest(document_count=len(documents)):
                graph = build_review_graph(complete_input(), assertions=[assertion()], documents=documents)
                self.assertFalse(validate_review_graph(graph)["conforms"])

    def test_malformed_document_checksum_fails_validation(self):
        graph = build_review_graph(complete_input(), assertions=[assertion()], documents=[document(sha256="not-a-hash")])
        report = validate_review_graph(graph)
        self.assertFalse(report["conforms"])
        self.assertIn(str(NTR.checksum), {issue["path"] for issue in report["issues"]})

    def test_ai_output_is_not_a_physical_study_or_toxicity_quantity(self):
        inp = complete_input()
        inp.nam_assay.use_nam = False
        inp.ai_model.use_ai = True
        inp.ai_model.model_name, inp.ai_model.model_version = "Synthetic model", "1"
        inp.ai_model.probability_percent = 99.0
        inp.ai_model.result = "미확인 출력"
        graph = build_review_graph(inp)
        self.assertEqual(list(graph.subjects(RDF.type, NTR.StudyRun)), [])
        self.assertEqual(len(list(graph.subjects(RDF.type, AI.PredictionResult))), 1)
        self.assertEqual(list(graph.objects(None, NTR.numericValue)), [])
        self.assertEqual(list(graph.objects(None, NTR.observationState)), [NTR.Inconclusive])
        self.assertTrue(validate_review_graph(graph)["conforms"])

    def test_expert_review_is_mapped_only_for_matching_valid_snapshot(self):
        inp = complete_input()
        metadata = inp.review_metadata
        metadata.expert_reviewer = "Synthetic expert"
        metadata.expert_reviewed_at = "2026-12-09T14:00:00Z"
        metadata.expert_review_scope = "Synthetic scoped liver decision"
        metadata.expert_review_snapshot = "f" * 64
        valid_result = result(4, expert_review_valid=True)
        graph = build_review_graph(inp, valid_result, [assertion()], [document()])
        self.assertTrue(validate_review_graph(graph)["conforms"])
        conclusion = next(graph.subjects(RDF.type, NTR.Conclusion))
        self.assertEqual(str(graph.value(conclusion, NTR.reviewedBy)), "Synthetic expert")
        metadata.expert_review_snapshot = "stale"
        graph = build_review_graph(inp, valid_result, [assertion()], [document()])
        self.assertFalse(validate_review_graph(graph)["conforms"])
        conclusion = next(graph.subjects(RDF.type, NTR.Conclusion))
        self.assertIsNone(graph.value(conclusion, NTR.reviewedBy))

    def test_source_and_assertion_order_do_not_change_graph_identity(self):
        inp = complete_input()
        assertions = [assertion(), assertion(assertion_id="ASSERT-2", field_path="product.product_name", proposed_value=inp.product.product_name)]
        documents = [document(), document(document_id="DOC-2", sha256="b" * 64)]
        first = build_review_graph(inp, assertions=assertions, documents=documents)
        second = build_review_graph(inp, assertions=reversed(assertions), documents=reversed(documents))
        self.assertEqual(set(first), set(second))

    def test_failed_validation_still_returns_json_safe_issues(self):
        graph = Graph()
        graph.add((NTR.TestBrokenCase, RDF.type, NTR.ReviewCase))
        report = validate_review_graph(graph)
        self.assertFalse(report["conforms"])
        self.assertTrue(report["issues"])
        self.assertTrue(all(set(issue) == {"focus_node", "path", "message", "severity"} for issue in report["issues"]))
        json.dumps(report)


if __name__ == "__main__":
    unittest.main()
