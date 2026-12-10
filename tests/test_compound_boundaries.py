from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import tempfile
import unittest

from nora.assertions import apply_reviewed_assertions
from nora.assessment_service import assess_project, project_snapshot
from nora.assurance_demo import build_demo_project, SYNTHETIC_REVIEW_TIME
from nora.compound_review import compound_identity_issue, create_compound_project, start_compound_review
from nora.endpoint_workspace import endpoint_result_states, remember_endpoint_result, switch_endpoint
from nora.evidence import DocumentRecord, EvidenceAssertion, SourceSegment
from nora.projects import ProjectBundle, ProjectStore


OTHER_COMPOUND = "가상 다른 유효성분 B"


def _named_review():
    project = build_demo_project()
    project.compound_name = project.assessment_input.product.active_substance
    result = assess_project(project)
    if result.evidence_role != 4:
        raise AssertionError("The source-linked baseline must remain R4.")
    remember_endpoint_result(project, result)
    return project


def _other_compound_assertion():
    text = "가상 검증용 유효성분: " + OTHER_COMPOUND
    data = text.encode("utf-8")
    document = DocumentRecord(
        document_id="DOC-SYNTHETIC-OTHER-COMPOUND", name="가상 다른 물질.txt",
        media_type="text/plain", extension=".txt", sha256=sha256(data).hexdigest(),
        byte_size=len(data), extracted_text=text,
        segments=[SourceSegment("SEG-OTHER-COMPOUND", "가상 항목 1", text)],
        uploaded_at_utc=SYNTHETIC_REVIEW_TIME, source_kind="customer_evidence",
    )
    claim = EvidenceAssertion(
        assertion_id="AST-SYNTHETIC-OTHER-COMPOUND", category="가상 성분명",
        field_path="product.active_substance", label_ko="가상 유효성분", proposed_value=OTHER_COMPOUND,
        value_type="str", source_document_id=document.document_id, source_document_name=document.name,
        source_location="가상 항목 1", source_excerpt=text, confidence=1.0, review_status="승인",
        reviewed_by="가상 성분 검토자", reviewed_at_utc=SYNTHETIC_REVIEW_TIME,
    )
    return document, claim


class CompoundBoundaryTests(unittest.TestCase):
    def assert_identity_is_blocked(self, project):
        self.assertTrue(compound_identity_issue(project))
        assessed = assess_project(project)
        self.assertEqual(assessed.evidence_role, 0)
        self.assertFalse(assessed.audit["provenance_verified"])
        self.assertTrue(assessed.audit["compound_identity_issue"])
        identity_gate = next(item for item in assessed.rule_trace if item["gate"] == "compound_identity")
        self.assertEqual(identity_gate["status"], "FAIL")
        self.assertEqual(identity_gate["maximum_role"], 0)
        self.assertIn("CMP-G001", {item.code for item in assessed.data_gaps})
        for state in endpoint_result_states(project).values():
            self.assertIsNone(state["role"])
        before = deepcopy(project.to_dict())
        with self.assertRaises(ValueError):
            switch_endpoint(project, "kidney")
        self.assertEqual(project.to_dict(), before)

    def test_name_only_review_keeps_a_new_domain_unmeasured_and_nam_disabled(self):
        project = create_compound_project("가상 성분 A")
        switch_endpoint(project, "kidney")
        nam = project.assessment_input.nam_assay
        self.assertEqual(project.assessment_input.product.active_substance, "가상 성분 A")
        self.assertFalse(project.assessment_input.ai_model.use_ai)
        self.assertFalse(nam.use_nam)
        self.assertEqual(nam.result, "미측정")
        self.assertEqual(nam.cell_types, [])
        self.assertEqual(nam.endpoints, [])
        for value in (nam.system_origin, nam.metabolic_competence, nam.immune_competence,
                      nam.reproducibility, nam.exposure_design, nam.measured_exposure):
            self.assertEqual(value, "불명확")
        self.assertEqual(assess_project(project).evidence_role, 0)

    def test_source_application_cannot_change_the_bound_compound(self):
        project = _named_review()
        document, claim = _other_compound_assertion()
        project.documents.append(document)
        for old in project.assertions:
            if old.field_path == "product.active_substance":
                old.review_status = "거절"
        project.assertions.append(claim)
        project.assessment_input = apply_reviewed_assertions(
            project.assessment_input, project.assertions, documents=project.documents,
        )
        self.assertEqual(project.assessment_input.product.active_substance, OTHER_COMPOUND)
        self.assert_identity_is_blocked(project)

    def test_imported_container_name_cannot_reuse_another_compounds_evidence(self):
        original = _named_review()
        payload = original.to_dict()
        payload["compound_name"] = OTHER_COMPOUND
        imported = ProjectBundle.from_dict(payload)
        self.assert_identity_is_blocked(imported)
        self.assertTrue(endpoint_result_states(imported)["liver"]["stale"])

    def test_inactive_workspace_mismatch_blocks_otherwise_valid_current_result(self):
        project = _named_review()
        switch_endpoint(project, "kidney")
        remember_endpoint_result(project, assess_project(project))
        switch_endpoint(project, "liver")
        self.assertEqual(assess_project(project).evidence_role, 4)
        self.assertEqual(endpoint_result_states(project)["liver"]["role"], 4)
        project.endpoint_workspaces["kidney"]["assessment_input"]["product"]["active_substance"] = OTHER_COMPOUND
        self.assert_identity_is_blocked(project)
        states = endpoint_result_states(project)
        self.assertTrue(states["liver"]["stale"])
        self.assertTrue(states["kidney"]["stale"])

    def test_form_input_cannot_bypass_identity_on_domain_switch(self):
        project = _named_review()
        updated = deepcopy(project.assessment_input)
        updated.context_of_use.target_endpoint = "신독성"
        updated.nam_assay.assessed_endpoint = "신독성"
        updated.product.active_substance = OTHER_COMPOUND
        before = deepcopy(project.to_dict())
        with self.assertRaises(ValueError):
            switch_endpoint(project, "kidney", updated_input=updated)
        self.assertEqual(project.to_dict(), before)

    def test_starting_another_compound_does_not_reuse_sources_results_or_review(self):
        previous = _named_review()
        with tempfile.TemporaryDirectory() as directory:
            store = ProjectStore(Path(directory) / "compounds.db")
            current = start_compound_review(previous, OTHER_COMPOUND, store)
            self.assertNotEqual(current.project_id, previous.project_id)
            self.assertEqual(current.compound_name, OTHER_COMPOUND)
            self.assertEqual(current.documents, [])
            self.assertEqual(current.assertions, [])
            self.assertEqual(current.endpoint_workspaces, {})
            self.assertEqual(current.assessment_history, [])
            self.assertIsNone(current.last_result)
            self.assertFalse(current.assessment_input.supporting_evidence.expert_reviewed)
            self.assertFalse(current.assessment_input.review_metadata.expert_review_snapshot)
            self.assertEqual(assess_project(current).evidence_role, 0)
            self.assertTrue(all(item["role"] is None for item in endpoint_result_states(current).values()))
            recovered = store.load(previous.project_id)
        self.assertEqual(recovered.documents, previous.documents)
        self.assertEqual(recovered.last_result["evidence_role"], 4)
        self.assertEqual(assess_project(recovered).evidence_role, 4)

    def test_binding_the_same_legacy_ingredient_preserves_sources_and_snapshot(self):
        legacy = _named_review()
        legacy.compound_name = ""
        snapshot = project_snapshot(legacy)
        sources = deepcopy([item.to_dict() for item in legacy.documents])
        claims = deepcopy([item.to_dict() for item in legacy.assertions])
        review = legacy.assessment_input.review_metadata.expert_review_snapshot
        with tempfile.TemporaryDirectory() as directory:
            store = ProjectStore(Path(directory) / "compounds.db")
            bound = start_compound_review(legacy, legacy.assessment_input.product.active_substance, store)
        self.assertIs(bound, legacy)
        self.assertEqual(project_snapshot(bound), snapshot)
        self.assertEqual(bound.assessment_input.review_metadata.expert_review_snapshot, review)
        self.assertEqual([item.to_dict() for item in bound.documents], sources)
        self.assertEqual([item.to_dict() for item in bound.assertions], claims)
        self.assertEqual(assess_project(bound).evidence_role, 4)
        self.assertEqual(endpoint_result_states(bound)["liver"]["role"], 4)


if __name__ == "__main__":
    unittest.main()
