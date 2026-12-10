from __future__ import annotations

from copy import deepcopy
import json
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from nora.assessment_service import assess_project, project_snapshot
from nora.assurance_demo import build_demo_project
from nora.compound_review import (
    compound_identity_issue,
    create_compound_project,
    normalize_compound_name,
    save_review_if_meaningful,
    start_compound_review,
)
from nora.endpoint_workspace import remember_endpoint_result, switch_endpoint
from nora.projects import ProjectBundle, ProjectStore, load_project_json, project_json_bytes


class CompoundReviewTests(unittest.TestCase):
    def test_normalizes_width_and_whitespace_without_chemical_alias_inference(self):
        self.assertEqual(normalize_compound_name("  Ａｓｐｉｒｉｎ\t API\n"), "Aspirin API")
        self.assertNotEqual(normalize_compound_name("Aspirin"), normalize_compound_name("aspirin"))
        self.assertNotEqual(normalize_compound_name("Aspirin"), normalize_compound_name("Acetylsalicylic acid"))

    def test_invalid_name_rejected_before_saving_or_changing_current_project(self):
        current = create_compound_project("Existing ingredient")
        original = deepcopy(current.to_dict())
        store = Mock(spec=ProjectStore)
        for invalid in ("", " \n\t\u3000", None, 42, [], "bad\x00name"):
            with self.subTest(name=invalid), self.assertRaises(ValueError):
                start_compound_review(current, invalid, store)
        store.save.assert_not_called()
        self.assertEqual(current.to_dict(), original)

    def test_new_compound_has_only_declared_identity_and_unmeasured_methods(self):
        project = create_compound_project("Compound A", owner="Reviewer")
        inp = project.assessment_input
        self.assertEqual(project.project_name, "성분 검토 · Compound A")
        self.assertEqual(project.compound_name, "Compound A")
        self.assertEqual(inp.product.active_substance, "Compound A")
        self.assertEqual(inp.product.product_name, "Compound A")
        self.assertEqual(project.owner, "Reviewer")
        for field in ("modality", "route", "exposure_pattern", "target_organs"):
            self.assertEqual(getattr(inp.product, field), "미확인")
        self.assertEqual(inp.context_of_use.question_of_interest, "")
        self.assertFalse(inp.ai_model.use_ai)
        self.assertEqual(inp.ai_model.result, "미평가")
        self.assertFalse(inp.nam_assay.use_nam)
        self.assertEqual(inp.nam_assay.result, "미측정")
        self.assertEqual(inp.nam_assay.cell_types, [])
        self.assertEqual(inp.nam_assay.endpoints, [])
        for field in ("positive_control", "negative_control", "protocol_completeness"):
            self.assertEqual(getattr(inp.nam_assay, field), "불명확")
        self.assertFalse(inp.supporting_evidence.expert_reviewed)
        self.assertEqual(inp.review_metadata.expert_review_snapshot, "")
        self.assertEqual(project.documents, [])
        self.assertEqual(project.assertions, [])
        self.assertEqual(project.endpoint_workspaces, {})
        self.assertIsNone(project.last_result)
        self.assertEqual(assess_project(project).evidence_role, 0)

    def test_same_legacy_ingredient_binding_preserves_scientific_state_and_snapshot(self):
        project = build_demo_project()
        # This is the old file form: the active ingredient is known, while the
        # top-level compound label has not yet been declared.
        project.compound_name = ""
        result = assess_project(project)
        remember_endpoint_result(project, result)
        scientific = deepcopy({
            "input": project.assessment_input.to_dict(),
            "documents": [d.to_dict() for d in project.documents],
            "assertions": [a.to_dict() for a in project.assertions],
            "workspaces": project.endpoint_workspaces,
            "result": project.last_result,
        })
        before_snapshot = project_snapshot(project)
        with tempfile.TemporaryDirectory(prefix="ntr-compound-bind-") as directory:
            store = ProjectStore(f"{directory}/projects.db")
            bound = start_compound_review(project, f"  {project.assessment_input.product.active_substance}  ", store)
            self.assertIs(bound, project)
            self.assertEqual(bound.compound_name, project.assessment_input.product.active_substance)
            self.assertEqual(project_snapshot(bound), before_snapshot)
            self.assertEqual({
                "input": bound.assessment_input.to_dict(),
                "documents": [d.to_dict() for d in bound.documents],
                "assertions": [a.to_dict() for a in bound.assertions],
                "workspaces": bound.endpoint_workspaces,
                "result": bound.last_result,
            }, scientific)
            self.assertEqual(store.load(bound.project_id).compound_name, bound.compound_name)

    def test_starting_another_ingredient_saves_old_review_and_copies_no_evidence(self):
        original = build_demo_project()
        original.compound_name = original.assessment_input.product.active_substance
        remember_endpoint_result(original, assess_project(original))
        original_input = deepcopy(original.assessment_input.to_dict())
        with tempfile.TemporaryDirectory(prefix="ntr-compound-isolation-") as directory:
            store = ProjectStore(f"{directory}/projects.db")
            other = start_compound_review(original, "Entirely different ingredient", store)
            self.assertNotEqual(other.project_id, original.project_id)
            self.assertEqual(original.assessment_input.to_dict(), original_input)
            self.assertEqual(other.documents, [])
            self.assertEqual(other.assertions, [])
            self.assertEqual(other.endpoint_workspaces, {})
            self.assertEqual(other.assessment_history, [])
            self.assertIsNone(other.last_result)
            self.assertEqual(other.assessment_input.review_metadata.expert_review_snapshot, "")
            restored = store.load(original.project_id)
            self.assertEqual(restored.assessment_input.to_dict(), original_input)
            self.assertEqual(restored.last_result, original.last_result)
            self.assertEqual(len(store.list_compound_projects()), 2)
            switch_endpoint(other, "kidney")
            self.assertEqual(other.assessment_input.product.active_substance, "Entirely different ingredient")
            self.assertEqual(other.assertions, [])
            self.assertEqual(compound_identity_issue(other), "")

    def test_existing_same_name_records_are_not_silently_reused_or_merged(self):
        with tempfile.TemporaryDirectory(prefix="ntr-compound-duplicates-") as directory:
            store = ProjectStore(f"{directory}/projects.db")
            first = start_compound_review(None, "Aspirin", store)
            first.assessment_input.product.carrier_formulation = "First formulation"
            store.save(first)
            second = start_compound_review(None, "Aspirin", store)
            self.assertNotEqual(first.project_id, second.project_id)
            self.assertEqual(second.assessment_input.product.carrier_formulation, "")
            rows = store.list_compound_projects()
            self.assertEqual({row["project_id"] for row in rows}, {first.project_id, second.project_id})
            self.assertTrue(all(row["compound_name"] == "Aspirin" for row in rows))
            self.assertEqual(store.load(first.project_id).assessment_input.product.carrier_formulation, "First formulation")

    def test_declared_compound_cannot_be_renamed_by_editing_active_substance(self):
        original = create_compound_project("Compound A")
        original.assessment_input.product.active_substance = "Compound B"
        self.assertTrue(compound_identity_issue(original))
        with tempfile.TemporaryDirectory(prefix="ntr-compound-conflict-") as directory:
            store = ProjectStore(f"{directory}/projects.db")
            fresh = start_compound_review(original, "Compound B", store)
            self.assertNotEqual(fresh.project_id, original.project_id)
            self.assertEqual(original.compound_name, "Compound A")
            self.assertEqual(fresh.compound_name, "Compound B")
            self.assertTrue(compound_identity_issue(store.load(original.project_id)))

    def test_identity_guard_checks_active_and_inactive_registered_workspaces(self):
        project = create_compound_project("Compound A")
        switch_endpoint(project, "kidney")
        self.assertEqual(compound_identity_issue(project), "")
        project.endpoint_workspaces["liver"]["assessment_input"]["product"]["active_substance"] = "Compound B"
        self.assertIn("liver", compound_identity_issue(project))
        project.endpoint_workspaces["liver"]["assessment_input"]["product"]["active_substance"] = "Compound A"
        project.assessment_input.product.active_substance = ""
        self.assertTrue(compound_identity_issue(project))

    def test_inconsistent_legacy_workspaces_do_not_bind_to_existing_evidence(self):
        legacy = create_compound_project("Compound A")
        legacy.compound_name = ""
        switch_endpoint(legacy, "kidney")
        legacy.endpoint_workspaces["liver"]["assessment_input"]["product"]["active_substance"] = "Compound B"
        self.assertEqual(compound_identity_issue(legacy), "")
        with tempfile.TemporaryDirectory(prefix="ntr-compound-legacy-mix-") as directory:
            store = ProjectStore(f"{directory}/projects.db")
            fresh = start_compound_review(legacy, "Compound A", store)
            self.assertNotEqual(fresh.project_id, legacy.project_id)
            self.assertEqual(fresh.endpoint_workspaces, {})
            self.assertEqual(store.load(legacy.project_id).endpoint_workspaces, legacy.endpoint_workspaces)

    def test_compound_identity_roundtrips_json_sqlite_and_legacy_files(self):
        project = create_compound_project("  Ｃｏｍｐｏｕｎｄ  A  ")
        switch_endpoint(project, "kidney")
        with tempfile.TemporaryDirectory(prefix="ntr-compound-roundtrip-") as directory:
            store = ProjectStore(f"{directory}/projects.db")
            store.save(project)
            for loaded in (load_project_json(project_json_bytes(project)), store.load(project.project_id)):
                self.assertEqual(loaded.compound_name, "Compound A")
                self.assertEqual(loaded.endpoint_workspaces, project.endpoint_workspaces)
                self.assertEqual(compound_identity_issue(loaded), "")
            old_payload = project.to_dict()
            old_payload.pop("compound_name")
            old = ProjectBundle.from_dict(old_payload)
            self.assertEqual(old.compound_name, "")
            self.assertEqual(old.assessment_input.product.active_substance, "Compound A")

    def test_project_import_rejects_non_string_compound_identity(self):
        for invalid in (None, False, 4, [], {}):
            with self.subTest(value=invalid):
                payload = ProjectBundle.new().to_dict()
                payload["compound_name"] = invalid
                with self.assertRaises(ValueError):
                    ProjectBundle.from_dict(payload)

    def test_compound_picker_reads_metadata_with_legacy_fallback_without_loading_workspaces(self):
        with tempfile.TemporaryDirectory(prefix="ntr-compound-metadata-") as directory:
            store = ProjectStore(f"{directory}/projects.db")
            named = create_compound_project("Named ingredient", owner="Reviewer")
            legacy = ProjectBundle.new("Old project")
            legacy.assessment_input.product.active_substance = "  Ｌｅｇａｃｙ  ingredient "
            unnamed = ProjectBundle.new()
            for project in (named, legacy, unnamed):
                store.save(project)
            # Simulate a pre-compound file; metadata must not instantiate its
            # endpoint inputs or perform assessments just to display a picker.
            old_payload = legacy.to_dict()
            old_payload.pop("compound_name")
            with store._connection() as connection:
                connection.execute("UPDATE projects SET payload_json = ? WHERE project_id = ?", (json.dumps(old_payload), legacy.project_id))
                connection.commit()
            with patch.object(ProjectBundle, "from_dict", side_effect=AssertionError("metadata must not load a project")):
                rows = store.list_compound_projects()
            self.assertEqual({row["compound_name"] for row in rows}, {"Named ingredient", "Legacy ingredient"})
            self.assertTrue(all(set(row) == {"project_id", "project_name", "compound_name", "owner", "created_at_utc", "updated_at_utc"} for row in rows))

    def test_pristine_placeholder_is_not_saved_but_edited_input_is_preserved(self):
        store = Mock(spec=ProjectStore)
        for name in ("새 NTR 프로젝트", "NTR 프로젝트", "New NTR project", "New NTR Project", "NTR Project"):
            with self.subTest(default_name=name):
                store.reset_mock()
                current = ProjectBundle.new(name)
                self.assertFalse(save_review_if_meaningful(current, store))
                store.save.assert_not_called()
                fresh = start_compound_review(current, "Compound A", store)
                self.assertEqual(store.save.call_count, 1)
                self.assertIs(store.save.call_args.args[0], fresh)
        store.reset_mock()
        edited = ProjectBundle.new()
        edited.assessment_input.ai_model.model_name = "An existing manually entered model"
        next_project = start_compound_review(edited, "Compound B", store)
        self.assertEqual([call.args[0] for call in store.save.call_args_list], [edited, next_project])
        store.reset_mock()
        legacy = ProjectBundle.new()
        legacy.assessment_input.product.active_substance = "Legacy ingredient"
        legacy.assessment_input.ai_model.model_name = "Unsaved legacy model edit"
        self.assertEqual(legacy.compound_name, "")
        self.assertTrue(save_review_if_meaningful(legacy, store))
        store.save.assert_called_once_with(legacy)
        self.assertEqual(legacy.assessment_input.ai_model.model_name, "Unsaved legacy model edit")

    def test_pre_update_live_object_can_bind_and_persist_new_identity(self):
        source = create_compound_project("Compound A")
        legacy = SimpleNamespace(**{key: value for key, value in source.__dict__.items() if key != "compound_name"})
        legacy.to_dict = lambda: {key: value for key, value in ProjectBundle.to_dict(legacy).items() if key != "compound_name"}
        legacy.touch = lambda: ProjectBundle.touch(legacy)
        legacy.add_event = lambda action, detail: ProjectBundle.add_event(legacy, action, detail)
        self.assertEqual(compound_identity_issue(legacy), "")
        with tempfile.TemporaryDirectory(prefix="ntr-compound-live-object-") as directory:
            store = ProjectStore(f"{directory}/projects.db")
            bound = start_compound_review(legacy, "Compound A", store)
            self.assertIs(bound, legacy)
            self.assertEqual(store.load(bound.project_id).compound_name, "Compound A")
            self.assertEqual(load_project_json(project_json_bytes(bound)).compound_name, "Compound A")


if __name__ == "__main__":
    unittest.main()
