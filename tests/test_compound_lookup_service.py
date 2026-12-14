from __future__ import annotations

from copy import deepcopy
from pathlib import Path
import tempfile
import unittest

from nora.assessment_service import assess_project, project_snapshot, record_expert_review
from nora.compound_lookup_service import (
    apply_lookup_result, endpoint_lookup_findings, endpoint_lookup_summary,
    lookup_state, save_lookup_summary,
    supplement_saved_lookup,
)
from nora.compound_review import create_compound_project
from nora.evidence import EvidenceAssertion
from nora.evidence_review import application_blockers
from nora.projects import ProjectBundle, ProjectStore, load_project_json, project_json_bytes


def lookup_fixture(name: str = "acetaminophen", cid: int = 1983) -> dict:
    return {
        "query": name, "status": "ok", "provider": "PubChem",
        "query_url": "https://pubchem.ncbi.nlm.nih.gov/compound/1983",
        "retrieved_at_utc": "2026-12-10T12:00:00+00:00",
        "identity": {"cid": cid, "title": "Acetaminophen", "molecular_formula": "C8H9NO2", "inchikey": "RZVAJINKPMORJF-UHFFFAOYSA-N", "iupac_name": "N-(4-hydroxyphenyl)acetamide"},
        "candidates": [], "warnings": [],
        "findings": [{
            "finding_id": "public-liver", "endpoint_keys": ["liver"],
            "heading": "Toxicity > Hepatotoxicity", "text": "Published overdose-associated liver injury; dose and context require review.",
            "source_name": "Example public reference", "source_url": "https://www.ncbi.nlm.nih.gov/books/",
            "pubchem_url": "https://pubchem.ncbi.nlm.nih.gov/compound/1983#section=Toxicity", "reference_number": 1,
        }],
    }


class CompoundLookupServiceTests(unittest.TestCase):
    def test_saved_tacrolimus_gets_official_sources_once_without_retrying_network(self):
        p = create_compound_project("tacrolimus")
        source = lookup_fixture("tacrolimus", 445643)
        apply_lookup_result(p, source)
        save_lookup_summary(p, "kidney", "My renal review note")
        failed = {**source, "status": "unavailable", "identity": None, "findings": [], "warnings": ["Provider unavailable"]}
        apply_lookup_result(p, failed)
        previous_input = p.assessment_input.to_dict()
        previous_snapshot = project_snapshot(p)
        self.assertTrue(supplement_saved_lookup(p))
        self.assertEqual(p.compound_lookup["last_attempt"], failed)
        self.assertEqual(p.compound_lookup["result"]["retrieved_at_utc"], source["retrieved_at_utc"])
        self.assertEqual(endpoint_lookup_summary(p, "kidney"), "My renal review note")
        self.assertEqual(len(p.compound_lookup["result"]["findings"]), 10)
        self.assertNotEqual(project_snapshot(p), previous_snapshot)
        events, documents = len(p.audit_events), len(p.documents)
        self.assertFalse(supplement_saved_lookup(p))
        self.assertEqual((len(p.audit_events), len(p.documents)), (events, documents))
        self.assertEqual(p.assessment_input.to_dict(), previous_input)
        self.assertFalse(p.assertions)

    def setUp(self) -> None:
        self.project = create_compound_project("acetaminophen")

    def test_lookup_adds_original_reference_without_assay_inference(self) -> None:
        original_input = self.project.assessment_input.to_dict()
        apply_lookup_result(self.project, lookup_fixture())
        self.assertEqual(self.project.assessment_input.to_dict(), original_input)
        self.assertFalse(self.project.assertions)
        self.assertEqual(self.project.documents[0].source_kind, "external_reference")
        self.assertIn("https://www.ncbi.nlm.nih.gov/books/", self.project.documents[0].extracted_text)
        summary = endpoint_lookup_summary(self.project, "liver")
        self.assertIn(lookup_fixture()["findings"][0]["text"], summary)
        self.assertIn("[Toxicity > Hepatotoxicity]", summary)
        self.assertIn("https://www.ncbi.nlm.nih.gov/books/", summary)
        self.assertEqual(endpoint_lookup_summary(self.project, "kidney"), "")
        self.assertEqual(len(endpoint_lookup_findings(self.project, "liver")), 1)
        self.assertEqual(assess_project(self.project).evidence_role_code, "R0")

    def test_manual_edits_preserve_original_and_refresh_does_not_overwrite(self) -> None:
        apply_lookup_result(self.project, lookup_fixture())
        save_lookup_summary(self.project, "liver", "Reviewed: requires exposure-specific interpretation.")
        changed = lookup_fixture()
        changed["findings"][0]["text"] = "Updated public source excerpt."
        apply_lookup_result(self.project, changed)
        state = lookup_state(self.project)
        self.assertEqual(endpoint_lookup_summary(self.project, "liver"), "Reviewed: requires exposure-specific interpretation.")
        self.assertIn("Updated public source excerpt.", state["generated_summaries"]["liver"])
        self.assertIn(lookup_fixture()["findings"][0]["text"], state["edit_history"][0]["before"])
        self.assertEqual(state["search_history"][0]["result"]["findings"][0]["text"], lookup_fixture()["findings"][0]["text"])

    def test_cleared_summary_stays_empty_after_refresh(self) -> None:
        apply_lookup_result(self.project, lookup_fixture())
        save_lookup_summary(self.project, "liver", "")
        apply_lookup_result(self.project, lookup_fixture())
        self.assertEqual(endpoint_lookup_summary(self.project, "liver"), "")

    def test_failed_refresh_preserves_results_edits_and_snapshot(self) -> None:
        apply_lookup_result(self.project, lookup_fixture())
        save_lookup_summary(self.project, "liver", "My review")
        before = project_snapshot(self.project)
        failure = {**lookup_fixture(), "status": "unavailable", "identity": None, "findings": [], "warnings": ["Timed out"]}
        apply_lookup_result(self.project, failure)
        self.assertEqual(lookup_state(self.project)["last_attempt"]["status"], "unavailable")
        self.assertEqual(lookup_state(self.project)["result"]["status"], "ok")
        self.assertEqual(endpoint_lookup_summary(self.project, "liver"), "My review")
        self.assertEqual(project_snapshot(self.project), before)

    def test_same_content_retry_reuses_document_and_keeps_review(self) -> None:
        apply_lookup_result(self.project, lookup_fixture())
        before = record_expert_review(self.project, "Software test reviewer", "Synthetic fixture review")
        retry = lookup_fixture()
        retry["retrieved_at_utc"] = "2026-12-10T14:00:00+00:00"
        apply_lookup_result(self.project, retry)
        self.assertEqual(len(self.project.documents), 1)
        self.assertEqual(project_snapshot(self.project), before)

    def test_failed_different_cid_attempt_preserves_current_identity(self) -> None:
        apply_lookup_result(self.project, lookup_fixture())
        before = project_snapshot(self.project)
        failure = {**lookup_fixture(cid=999), "status": "unavailable", "findings": [], "warnings": ["Toxicity fetch timed out"]}
        apply_lookup_result(self.project, failure)
        self.assertEqual(lookup_state(self.project)["result"]["identity"]["cid"], 1983)
        self.assertEqual(lookup_state(self.project)["last_attempt"]["identity"]["cid"], 999)
        self.assertEqual(project_snapshot(self.project), before)

    def test_edited_summary_invalidates_prior_review_and_archives_result(self) -> None:
        apply_lookup_result(self.project, lookup_fixture())
        before = record_expert_review(self.project, "Software test reviewer", "Synthetic fixture review")
        self.project.last_result = {"evidence_role_code": "R0"}
        save_lookup_summary(self.project, "liver", "Amended interpretation")
        self.assertNotEqual(project_snapshot(self.project), before)
        self.assertIsNone(self.project.last_result)
        self.assertEqual(len(self.project.assessment_history), 1)

    def test_changed_selected_identity_requires_separate_project(self) -> None:
        apply_lookup_result(self.project, lookup_fixture())
        save_lookup_summary(self.project, "liver", "Old identity interpretation")
        other = lookup_fixture(cid=999)
        before = self.project.to_dict()
        with self.assertRaises(ValueError):
            apply_lookup_result(self.project, other)
        self.assertEqual(self.project.to_dict(), before)
        fresh = create_compound_project(self.project.compound_name)
        apply_lookup_result(fresh, other)
        self.assertNotEqual(endpoint_lookup_summary(fresh, "liver"), "Old identity interpretation")
        self.assertEqual(lookup_state(fresh)["result"]["identity"]["cid"], 999)

    def test_query_mismatch_rejected_before_mutating(self) -> None:
        before = self.project.to_dict()
        with self.assertRaises(ValueError):
            apply_lookup_result(self.project, lookup_fixture(name="aspirin"))
        self.assertEqual(self.project.to_dict(), before)

    def test_json_sqlite_roundtrip_retains_original_and_manual_revision(self) -> None:
        apply_lookup_result(self.project, lookup_fixture())
        save_lookup_summary(self.project, "liver", "수정 검토")
        loaded = load_project_json(project_json_bytes(self.project))
        self.assertEqual(loaded.compound_lookup, self.project.compound_lookup)
        with tempfile.TemporaryDirectory() as directory:
            store = ProjectStore(Path(directory) / "lookup.db")
            store.save(loaded)
            self.assertEqual(store.load(loaded.project_id).compound_lookup, self.project.compound_lookup)

    def test_old_projects_receive_empty_lookup_default(self) -> None:
        payload = self.project.to_dict()
        del payload["compound_lookup"]
        self.assertEqual(ProjectBundle.from_dict(payload).compound_lookup, {})

    def test_import_rejects_bad_override_and_non_http_source(self) -> None:
        for state in ({"notes": {"liver": 3}}, {"result": {**lookup_fixture(), "query_url": "javascript:alert(1)"}}, {"result": None}, {"result": []}, {"last_attempt": False}):
            payload = self.project.to_dict()
            payload["compound_lookup"] = state
            with self.assertRaises(ValueError):
                ProjectBundle.from_dict(payload)

    def test_relabeling_public_original_cannot_authorize_evidence(self) -> None:
        apply_lookup_result(self.project, lookup_fixture())
        doc = self.project.documents[0]
        doc.source_kind = "customer_evidence"
        segment = doc.segments[0]
        assertion = EvidenceAssertion(
            assertion_id="test-public", category="NAM", field_path="nam_assay.result", label_ko="결과",
            proposed_value="양성", value_type="str", source_document_id=doc.document_id,
            source_document_name=doc.name, source_location=segment.location, source_excerpt=segment.text,
            confidence=1.0, review_status="승인", reviewed_by="Synthetic reviewer", reviewed_at_utc="2026-12-10T12:00:00+00:00",
        )
        self.assertIn("external_reference", application_blockers([assertion], [doc])[assertion.assertion_id])

    def test_manual_only_notes_work_without_network_and_remain_compound_scoped(self) -> None:
        save_lookup_summary(self.project, "kidney", "Local manual review")
        self.assertEqual(endpoint_lookup_summary(self.project, "kidney"), "Local manual review")
        other = create_compound_project("acetaminophen sodium")
        self.assertFalse(other.compound_lookup)
        self.assertEqual(other.assessment_input.product.active_substance, "acetaminophen sodium")


if __name__ == "__main__":
    unittest.main()
