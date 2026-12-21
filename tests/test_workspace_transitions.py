"""User-visible state contracts across compound/endpoint/edit transitions."""
from copy import deepcopy
import unittest

from nora.compound_review import create_compound_project
from nora.workspace_transitions import (
    activate_project, close_auxiliary_view, invalidate_project_outputs, select_endpoint,
)


class WorkspaceTransitionsTests(unittest.TestCase):
    def test_opening_another_compound_preserves_cases_and_discards_previous_display_state(self):
        old = create_compound_project("Candidate A")
        new = create_compound_project("Candidate B")
        old.assessment_input.nam_assay.use_nam = True
        old.assessment_input.nam_assay.result = "독성 우려"
        before = deepcopy((old.to_dict(), new.to_dict()))
        state = {
            "nora_project": old, "assessment_result": object(),
            f"{old.project_id}_liver_assay": "old edited value",
            f"{new.project_id}_liver_assay": "obsolete widget",
            f"overview_customer_case_{old.project_id}_pdf_ready": ("old", "ko"),
            f"results_customer_case_{new.project_id}_pdf_ready": ("new", "ko"),
            "ntr_workspace_view": "simulation", "ly03_simulation_scene": "liver",
            "semantic_eval_report": {"draft": True}, "preclinical_focus": "liver",
            f"project_name_{new.project_id}": "Stale metadata widget",
            "structure_prediction_open": True, "compound_lookup_ui_error": "old failure",
            "nora_language": "English", "_ntr_workspace_db": "/isolated/projects.db",
        }
        activate_project(state, new, page="overview")
        self.assertIs(state["nora_project"], new)
        self.assertIsNone(state["assessment_result"])
        self.assertEqual(state["ntr_workspace_view"], "project")
        self.assertEqual(state["pending_nav_page"], "overview")
        self.assertEqual(state["nora_language"], "English")
        self.assertEqual(state["_ntr_workspace_db"], "/isolated/projects.db")
        self.assertFalse(any(k.endswith("_pdf_ready") or k.startswith(("ly03_simulation_", "semantic_eval_")) for k in state))
        self.assertNotIn("preclinical_focus", state)
        self.assertNotIn("compound_lookup_ui_error", state)
        self.assertNotIn(f"project_name_{new.project_id}", state)
        self.assertEqual((old.to_dict(), new.to_dict()), before)

    def test_rejected_domain_preserves_project_and_navigation(self):
        project = create_compound_project("Candidate A")
        state = {"nora_project": project, "preclinical_focus": "liver", "pending_nav_page": "overview"}
        before_project, before_state = deepcopy(project.to_dict()), dict(state)
        with self.assertRaises(ValueError):
            select_endpoint(state, project, "unsupported-organ")
        self.assertEqual(state, before_state)
        self.assertEqual(project.to_dict(), before_project)

    def test_domain_round_trip_retains_inputs_without_transplanting_a_nam_result(self):
        project = create_compound_project("Candidate A")
        select_endpoint({}, project, "liver")
        project.assessment_input.nam_assay.use_nam = True
        project.assessment_input.nam_assay.nam_type = "Liver-specific source assay"
        state = {"nora_project": project, "assessment_result": object(),
                 f"overview_customer_case_{project.project_id}_pdf_ready": ("before", "ko")}
        select_endpoint(state, project, "kidney")
        self.assertFalse(project.assessment_input.nam_assay.use_nam)
        self.assertEqual(project.assessment_input.nam_assay.nam_type, "")
        self.assertEqual(state["preclinical_focus"], "kidney")
        self.assertIsNone(state["assessment_result"])
        self.assertNotIn(f"overview_customer_case_{project.project_id}_pdf_ready", state)
        select_endpoint(state, project, "liver")
        self.assertTrue(project.assessment_input.nam_assay.use_nam)
        self.assertEqual(project.assessment_input.nam_assay.nam_type, "Liver-specific source assay")

    def test_edit_invalidates_assessment_and_prepared_download_without_erasing_evidence(self):
        project = create_compound_project("Candidate A")
        project.last_result = {"evidence_role": 2, "audit": {"snapshot_hash": "before-edit"}}
        evidence_before = deepcopy((project.assertions, project.case_evidence))
        state = {"nora_project": project, "assessment_result": object(),
                 f"overview_customer_case_{project.project_id}_pdf_ready": ("before", "ko"),
                 "overview_customer_case_another-project_pdf_ready": ("unrelated", "ko")}
        invalidate_project_outputs(state, project)
        self.assertIsNone(project.last_result)
        self.assertEqual(project.assessment_history[-1]["audit"]["snapshot_hash"], "before-edit")
        self.assertIsNone(state["assessment_result"])
        self.assertNotIn(f"overview_customer_case_{project.project_id}_pdf_ready", state)
        self.assertIn("overview_customer_case_another-project_pdf_ready", state)
        self.assertEqual((project.assertions, project.case_evidence), evidence_before)

    def test_closing_a_demo_changes_no_actual_project_or_access_context(self):
        project = create_compound_project("Actual candidate")
        before = deepcopy(project.to_dict())
        state = {"nora_project": project, "ntr_workspace_view": "simulation", "ly03_simulation_scene": "liver",
                 "semantic_eval_report": {}, "_ntr_access_namespace": "private:unchanged"}
        close_auxiliary_view(state)
        self.assertEqual(project.to_dict(), before)
        self.assertEqual(state["_ntr_access_namespace"], "private:unchanged")
        self.assertEqual(state["ntr_workspace_view"], "project")
        self.assertNotIn("ly03_simulation_scene", state)


if __name__ == "__main__":
    unittest.main()
