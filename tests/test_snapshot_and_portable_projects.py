from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path
import tempfile
from typing import get_args, get_type_hints
import unittest

from nora.assessment_service import assess_project, project_snapshot
from nora.assurance_demo import build_demo_project
from nora.projects import ProjectBundle, ProjectStore, load_project_json, project_json_bytes


class SnapshotAndPortableProjectTests(unittest.TestCase):
    def test_equivalent_float_form_values_preserve_snapshot_and_expert_review(self):
        project = build_demo_project()
        before = project_snapshot(project)
        for name, annotation in get_type_hints(type(project.assessment_input.ai_model)).items():
            value = getattr(project.assessment_input.ai_model, name)
            if (annotation is float or float in get_args(annotation)) and type(value) is int:
                setattr(project.assessment_input.ai_model, name, float(value))
        self.assertEqual(project_snapshot(project), before)
        result = assess_project(project)
        self.assertTrue(result.audit["expert_review_valid"])
        self.assertEqual(result.evidence_role, 4)

    def test_real_numeric_edit_invalidates_review(self):
        project = build_demo_project()
        before = project_snapshot(project)
        project.assessment_input.ai_model.sensitivity_percent -= 1
        self.assertNotEqual(project_snapshot(project), before)
        result = assess_project(project)
        self.assertFalse(result.audit["expert_review_valid"])
        self.assertLessEqual(result.evidence_role, 3)

    def test_zero_float_representations_are_equivalent(self):
        project = build_demo_project()
        project.assessment_input.ai_model.calibration_intercept = -0.0
        before = project_snapshot(project)
        project.assessment_input.ai_model.calibration_intercept = 0
        self.assertEqual(project_snapshot(project), before)

    def test_snapshot_does_not_merge_different_large_integer_values(self):
        project = build_demo_project()
        project.assessment_input.ai_model.calibration_intercept = 9007199254740992
        before = project_snapshot(project)
        project.assessment_input.ai_model.calibration_intercept = 9007199254740993
        self.assertNotEqual(project_snapshot(project), before)

    def test_nonfinite_save_and_export_cannot_hide_or_overwrite_saved_review(self):
        project = build_demo_project()
        with tempfile.TemporaryDirectory() as directory:
            store = ProjectStore(Path(directory) / "projects.db")
            store.save(project)
            saved = deepcopy(store.load(project.project_id).to_dict())
            project.assertions[0].confidence = float("nan")
            timestamp = project.updated_at_utc
            with self.assertRaises(ValueError):
                store.save(project)
            self.assertEqual(project.updated_at_utc, timestamp)
            with self.assertRaises(ValueError):
                project_json_bytes(project)
            self.assertEqual(store.load(project.project_id).to_dict(), saved)
            self.assertEqual(len(store.list_compound_projects()), 1)

    def test_import_rejects_nonfinite_numbers_even_after_field_conversion(self):
        for value in (float("nan"), float("inf"), "NaN", "Infinity"):
            with self.subTest(value=value):
                payload = build_demo_project().to_dict()
                payload["assertions"][0]["confidence"] = value
                with self.assertRaises(ValueError):
                    load_project_json(json.dumps(payload).encode())

    def test_import_rejects_nonfinite_cached_results(self):
        payload = build_demo_project().to_dict()
        payload["last_result"] = {"evidence_role": 4, "score": float("nan")}
        with self.assertRaises(ValueError):
            ProjectBundle.from_dict(payload)

    def test_malformed_project_shapes_return_value_errors(self):
        for payload in (None, [], {"documents": None}, {"assertions": [None]},
                        {"assessment_history": ["bad result"]}, {"last_result": []},
                        {"assessment_input": {"ai_model": {"unknown_field": 1}}}):
            with self.subTest(payload=payload):
                with self.assertRaises(ValueError):
                    load_project_json(json.dumps(payload).encode())


if __name__ == "__main__":
    unittest.main()
