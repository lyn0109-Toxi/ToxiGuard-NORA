"""Classification workbench persistence and separation from assessment evidence."""
from __future__ import annotations

from copy import deepcopy
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from streamlit.testing.v1 import AppTest

from nora.assessment_service import project_snapshot
from nora.classification_validation import demo_binary_csv
from nora.projects import ProjectBundle, ProjectStore, load_project_json, project_json_bytes
from nora.validation_workbench import execute_validation, matching_validation_runs


def project_fixture():
    project = ProjectBundle.new("Fictional validation scope")
    project.compound_name = project.assessment_input.product.active_substance = "FICTIONAL-SCOPE-ONLY"
    project.last_result = {"evidence_role": 0, "qa_sentinel": "preserve"}
    project.assessment_input.review_metadata.expert_review_snapshot = "existing-review-sentinel"
    return project


def settings():
    return {"mode": "predictions", "threshold": 0.5, "seed": 42, "bootstrap_resamples": 100, "models": []}


def metadata():
    return {"dataset_version": "SYNTHETIC-DEMO-1", "ground_truth_reference": "Fictional reference labels",
            "context_of_use": "Fictional software validation only", "reviewer": "Fictional reviewer", "group_basis": "compound"}


class ValidationWorkbenchTests(unittest.TestCase):
    def test_portable_json_sqlite_and_snapshot_keep_analysis_separate(self):
        project = project_fixture()
        original_input = deepcopy(project.assessment_input.to_dict())
        original_assertions, original_result = deepcopy(project.assertions), deepcopy(project.last_result)
        snapshot = project_snapshot(project)
        run = execute_validation(project, "liver", demo_binary_csv(), settings(), metadata(), "synthetic_demo")
        self.assertEqual(project.assessment_input.to_dict(), original_input)
        self.assertEqual(project.assertions, original_assertions)
        self.assertEqual(project.last_result, original_result)
        self.assertEqual(project_snapshot(project), snapshot)
        self.assertEqual(run["source"], "synthetic_demo")
        self.assertIn("python", run["report"]["software_versions"])
        self.assertIn("scipy", run["report"]["software_versions"])
        self.assertTrue(all("Fictional" in run["dataset_metadata"][key] for key in ("ground_truth_reference", "context_of_use", "reviewer")))
        restored = load_project_json(project_json_bytes(project))
        self.assertEqual(restored.validation_runs, project.validation_runs)
        with tempfile.TemporaryDirectory() as directory:
            store = ProjectStore(Path(directory) / "projects.db")
            store.save(project)
            self.assertEqual(store.load(project.project_id).validation_runs, project.validation_runs)

    def test_old_projects_and_hot_reload_have_empty_default(self):
        project = project_fixture()
        payload = project.to_dict()
        del payload["validation_runs"]
        self.assertEqual(ProjectBundle.from_dict(payload).validation_runs, [])
        del project.validation_runs
        self.assertEqual(project.to_dict()["validation_runs"], [])

    def test_legacy_compound_edit_preserves_history_but_hides_previous_analysis(self):
        project = project_fixture()
        project.compound_name = ""
        execute_validation(project, "liver", demo_binary_csv(), settings(), metadata(), "synthetic_demo")
        old_name = project.assessment_input.product.active_substance
        project.assessment_input.product.active_substance = "ANOTHER-FICTIONAL-SCOPE"
        restored = load_project_json(project_json_bytes(project))
        self.assertEqual(len(restored.validation_runs), 1)
        self.assertEqual(restored.validation_runs[0]["compound_name"], old_name)
        self.assertEqual(matching_validation_runs(restored, "liver"), [])

    def test_training_comparison_persists_baseline_and_group_split_without_role_change(self):
        project = project_fixture()
        snapshot, result = project_snapshot(project), deepcopy(project.last_result)
        run = execute_validation(project, "liver", demo_binary_csv("training"),
                                 {**settings(), "mode": "training", "models": ["logistic"]}, metadata(), "synthetic_demo")
        self.assertEqual(run["report"]["split"]["group_overlap"], 0)
        self.assertEqual({item["model_id"] for item in run["report"]["models"]}, {"dummy", "logistic"})
        self.assertEqual(load_project_json(project_json_bytes(project)).validation_runs, project.validation_runs)
        self.assertEqual(project_snapshot(project), snapshot)
        self.assertEqual(project.last_result, result)

    def test_identity_endpoint_and_strict_import_boundaries(self):
        project = project_fixture()
        execute_validation(project, "liver", demo_binary_csv(), settings(), metadata(), "synthetic_demo")
        self.assertEqual(matching_validation_runs(project, "kidney"), [])
        other = deepcopy(project)
        other.compound_name = "ANOTHER-FICTIONAL-SCOPE"
        self.assertEqual(matching_validation_runs(other, "liver"), [])
        original = project.to_dict()
        for change in ("project", "compound", "hash", "nan", "extra", "over_limit"):
            payload = deepcopy(original)
            run = payload["validation_runs"][0]
            if change == "project": run["project_id"] = "OTHER"
            if change == "compound": run["compound_name"] = "OTHER"
            if change == "hash": run["settings"]["threshold"] = 0.6
            if change == "nan": run["report"]["metrics"]["sensitivity"]["value"] = float("nan")
            if change == "extra": run["unexpected"] = "reject"
            if change == "over_limit": payload["validation_runs"] *= 21
            with self.subTest(change=change), self.assertRaises(ValueError):
                ProjectBundle.from_dict(payload)

    def test_invalid_csv_or_metadata_does_not_overwrite_saved_runs_or_result(self):
        project = project_fixture()
        execute_validation(project, "liver", demo_binary_csv(), settings(), metadata(), "synthetic_demo")
        before = deepcopy(project.to_dict())
        for data, meta in (("invalid CSV", metadata()), (demo_binary_csv(), {**metadata(), "dataset_version": ""})):
            with self.assertRaises(ValueError):
                execute_validation(project, "liver", data, settings(), meta)
            self.assertEqual(project.to_dict(), before)

    def test_retention_keeps_at_most_twenty_records(self):
        project = project_fixture()
        run = execute_validation(project, "liver", demo_binary_csv(), settings(), metadata(), "synthetic_demo")
        project.validation_runs = [{**deepcopy(run), "run_id": f"VAL-{index:012d}"} for index in range(20)]
        before = deepcopy(project.to_dict())
        with self.assertRaisesRegex(ValueError, "existing records were not removed"):
            execute_validation(project, "liver", demo_binary_csv(), settings(), metadata(), "synthetic_demo")
        self.assertEqual(project.to_dict(), before)
        self.assertEqual(len(project.validation_runs), 20)
        self.assertIn("VAL-000000000000", [item["run_id"] for item in project.validation_runs])

    def test_demo_and_stale_invalid_input_workflow(self):
        source = '''
import streamlit as st
from nora.projects import ProjectBundle
from nora.validation_workbench import render_validation_workbench
if "qa_project" not in st.session_state:
    p = ProjectBundle.new("Isolated fictional UI")
    p.compound_name = p.assessment_input.product.active_substance = "FICTIONAL-UI"
    p.last_result = {"evidence_role": 0, "qa_sentinel": "preserve"}
    st.session_state.qa_project = p
render_validation_workbench(st.session_state.qa_project, "liver", "en")
'''
        app = AppTest.from_string(source, default_timeout=60).run()
        self.assertFalse(app.exception)
        next(item for item in app.button if item.label == "Load fictional CSV example").click().run()
        self.assertFalse(app.exception)
        self.assertTrue(any("fictional" in item.value.lower() for item in app.info))
        from nora.validation_visuals import render_validation_png
        with patch("nora.validation_visuals.render_validation_png", wraps=render_validation_png) as renderer:
            next(item for item in app.button if item.label == "Evaluate classification").click().run()
            self.assertTrue(renderer.called)
            png_report = renderer.call_args.args[0]
            self.assertEqual(png_report["source"], "synthetic_demo")
            self.assertEqual(len(png_report["dataset_sha256"]), 64)
            self.assertIn("analysis_code_sha256", png_report)
        self.assertFalse(app.exception)
        project = app.session_state.qa_project
        self.assertEqual(len(project.validation_runs), 1)
        original_csv = next(item for item in app.text_area if item.label == "CSV text").value
        next(item for item in app.text_area if item.label == "CSV text").input(original_csv + "\n").run()
        next(item for item in app.button if item.label == "Evaluate classification").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(len(project.validation_runs), 2)
        self.assertEqual(project.validation_runs[-1]["source"], "synthetic_demo")
        self.assertNotEqual(project.validation_runs[-1]["input_sha256"], project.validation_runs[0]["input_sha256"])
        before = deepcopy(project.to_dict())
        next(item for item in app.number_input if item.label == "Positive classification threshold").set_value(0.6).run()
        self.assertTrue(any("previous version" in item.value for item in app.warning))
        next(item for item in app.text_area if item.label == "CSV text").input("bad CSV").run()
        next(item for item in app.button if item.label == "Evaluate classification").click().run()
        self.assertFalse(app.exception)
        self.assertTrue(any("not saved" in item.value for item in app.error))
        self.assertEqual(project.to_dict(), before)
        next(item for item in app.button if item.label == "Start with empty input").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(next(item for item in app.text_area if item.label == "CSV text").value, "")
        self.assertEqual(next(item for item in app.text_input if item.label == "Dataset version").value, "")
        self.assertFalse(any("This CSV is entirely fictional" in item.value for item in app.info))

        # An empty model choice from the prediction workflow must not turn the
        # explicitly loaded training fixture into a baseline-only demonstration.
        mode_widget = next(item for item in app.radio if item.label == "Analysis mode")
        scope = mode_widget.key.removesuffix("_mode")
        app.session_state[scope + "_models"] = []
        mode_widget.set_value("training").run()
        self.assertFalse(app.exception)
        self.assertEqual(next(item for item in app.multiselect if item.label == "Models to compare").value, [])
        next(item for item in app.number_input if item.label == "Positive classification threshold").set_value(0.35).run()
        next(item for item in app.number_input if item.label == "Random seed").set_value(7).run()
        next(item for item in app.selectbox if item.label == "Group bootstrap resamples").set_value(100).run()
        next(item for item in app.button if item.label == "Load fictional CSV example").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(next(item for item in app.multiselect if item.label == "Models to compare").value,
                         ["logistic", "random_forest", "gradient_boosting"])
        self.assertEqual(next(item for item in app.number_input if item.label == "Positive classification threshold").value, 0.35)
        self.assertEqual(next(item for item in app.number_input if item.label == "Random seed").value, 7)
        self.assertEqual(next(item for item in app.selectbox if item.label == "Group bootstrap resamples").value, 100)
        next(item for item in app.button if item.label == "Compare ML models").click().run()
        self.assertFalse(app.exception)
        self.assertEqual({model["model_id"] for model in project.validation_runs[-1]["report"]["models"]},
                         {"dummy", "logistic", "random_forest", "gradient_boosting"})
        self.assertEqual(project.last_result, before["last_result"])


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="nora-validation-workbench-ui-") as directory:
        os.environ["NORA_DATA_DIR"] = directory
        unittest.main()
