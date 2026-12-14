"""Isolated actual-engine UI checks; no external requests or production storage."""
from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PIL import Image
from streamlit.testing.v1 import AppTest

from nora.assessment_service import project_snapshot
from nora.projects import ProjectBundle, ProjectStore
from nora.structure_prediction import parse_structure, predict_structure
from nora.structure_prediction_service import save_structure_prediction, matching_structure_runs
from nora.structure_prediction_visuals import render_structure_prediction_png, render_structure_endpoint_png


SMILES = "CC(=O)NC1=CC=C(O)C=C1"


def _app(language="en", saved=False, fail_storage=False, persist_storage=False):
    source = '''
import streamlit as st
from nora.projects import ProjectBundle
from nora.structure_prediction_workbench import render_structure_prediction_workbench, render_saved_structure_predictions
if "qa_project" not in st.session_state:
    project = ProjectBundle.new("Isolated structure software validation")
    project.compound_name = project.assessment_input.product.active_substance = "SOFTWARE-QA-PROJECT-LABEL"
    project.last_result = {"evidence_role": 0, "qa_sentinel": "preserve"}
    st.session_state.qa_project = project
'''
    if fail_storage:
        source += 'def fail_storage(project):\n    raise OSError("Fictional storage failure")\n'
    if persist_storage:
        source += 'import os\nfrom pathlib import Path\nfrom nora.projects import ProjectStore\ndef save_storage(project):\n    ProjectStore(Path(os.environ["NORA_DATA_DIR"]) / "projects.db").save(project)\n'
    callback = ', on_saved=fail_storage' if fail_storage else ', on_saved=save_storage' if persist_storage else ''
    source += f'render_structure_prediction_workbench(st.session_state.qa_project, {language!r}{callback})\n'
    if saved:
        source += f'render_saved_structure_predictions(st.session_state.qa_project, {language!r})\n'
    return AppTest.from_string(source, default_timeout=90).run()


def _button(app, text):
    return next(item for item in app.button if item.label == text)


class StructurePredictionUITests(unittest.TestCase):
    def setUp(self):
        self.requests = patch("requests.sessions.Session.request", side_effect=AssertionError("No network during local prediction"))
        self.requests.start()
        self.addCleanup(self.requests.stop)

    def test_known_example_runs_actual_local_models_without_adopting_evidence(self):
        app = _app()
        self.assertFalse(app.exception)
        project = app.session_state.qa_project
        before = deepcopy((project.assessment_input.to_dict(), project.documents, project.assertions, project.last_result, project.validation_runs))
        snapshot = project_snapshot(project)
        _button(app, "Load known structure example").click().run()
        _button(app, "Run local structure prediction").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(len(project.structure_runs), 1)
        run = project.structure_runs[0]
        self.assertEqual(run["source"], "local_structure_model")
        modeled = [row for row in run["report"]["endpoints"] if row["status"] == "predicted"]
        self.assertEqual({row["key"] for row in modeled}, {"liver", "cardiac", "kidney"})
        self.assertTrue(any(row["reference_match"]["matched"] for row in modeled))
        self.assertTrue(all(row["uncertainty"]["individual_confidence"] == "not_quantified" for row in modeled))
        self.assertEqual((project.assessment_input.to_dict(), project.documents, project.assertions, project.last_result, project.validation_runs), before)
        self.assertEqual(project_snapshot(project), snapshot)
        self.assertTrue(any("not patient incidence" in item.value for item in app.warning))
        self.assertTrue(any("retained in this session" in item.value for item in app.success))
        self.assertEqual(len(app.get("download_button")), 3)

    def test_invalid_input_preserves_previous_prediction_and_marks_it_old(self):
        app = _app()
        _button(app, "Load known structure example").click().run()
        _button(app, "Run local structure prediction").click().run()
        project = app.session_state.qa_project
        before = deepcopy(project.to_dict())
        next(item for item in app.text_area if item.label == "SMILES").input("not-a-valid-smiles").run()
        self.assertTrue(any("previous inputs" in item.value for item in app.warning))
        _button(app, "Run local structure prediction").click().run()
        self.assertFalse(app.exception)
        self.assertTrue(any("not saved" in item.value for item in app.error))
        self.assertEqual(project.to_dict(), before)

    def test_multirecord_sdf_requires_explicit_selection_and_uses_that_record(self):
        from rdkit import Chem
        first, second = Chem.MolFromSmiles("CCO"), Chem.MolFromSmiles(SMILES)
        first.SetProp("_Name", "QA record one")
        second.SetProp("_Name", "QA record two")
        sdf = Chem.MolToMolBlock(first) + "\n$$$$\n" + Chem.MolToMolBlock(second) + "\n$$$$\n"
        app = _app()
        next(item for item in app.radio if item.label == "Structure input method").set_value("sdf_paste").run()
        next(item for item in app.text_area if item.label == "SDF text").input(sdf).run()
        self.assertFalse(app.exception)
        self.assertTrue(_button(app, "Run local structure prediction").disabled)
        self.assertEqual(len(app.session_state.qa_project.structure_runs), 0)
        next(item for item in app.selectbox if item.label == "Select SDF record to analyze (required)").set_value(1).run()
        self.assertFalse(_button(app, "Run local structure prediction").disabled)
        _button(app, "Run local structure prediction").click().run()
        self.assertFalse(app.exception)
        run = app.session_state.qa_project.structure_runs[0]
        self.assertEqual(run["structure"]["record_index"], 1)
        self.assertEqual(run["structure"]["record_count"], 2)
        self.assertEqual(run["structure"]["canonical_smiles"], parse_structure(smiles=SMILES)["canonical_smiles"])

    def test_korean_design_example_remains_explicitly_unverified_and_unsupported_is_null(self):
        app = _app("ko")
        _button(app, "설계 입력 예제").click().run()
        self.assertTrue(any("활성·신규성" in item.value for item in app.info))
        _button(app, "구조 기반 예측 실행").click().run()
        self.assertFalse(app.exception)
        run = app.session_state.qa_project.structure_runs[0]
        unsupported = [row for row in run["report"]["endpoints"] if row["status"] == "not_assessed"]
        self.assertEqual(len(unsupported), 9)
        self.assertTrue(all(row["score"] is None for row in unsupported))
        self.assertTrue(any("독성 0" in item.value for item in app.caption))
        self.assertEqual(app.session_state.qa_project.last_result["evidence_role"], 0)

    def test_saved_result_page_and_compound_switch_do_not_leak_other_candidate_history(self):
        app = _app(saved=True)
        _button(app, "Load known structure example").click().run()
        _button(app, "Run local structure prediction").click().run()
        self.assertFalse(app.exception)
        project = app.session_state.qa_project
        self.assertEqual(len([item for item in app.selectbox if item.label == "Saved structure prediction"]), 2)
        self.assertEqual(len(matching_structure_runs(project)), 1)
        project.compound_name = project.assessment_input.product.active_substance = "ANOTHER-SOFTWARE-PROJECT-LABEL"
        app.run()
        self.assertFalse(app.exception)
        self.assertEqual(matching_structure_runs(project), [])
        self.assertEqual(len(project.structure_runs), 1)
        self.assertFalse(any(item.label == "Saved structure prediction" for item in app.selectbox))

    def test_bilingual_png_retains_original_scores_identity_and_provenance(self):
        structure = parse_structure(smiles=SMILES)
        report = predict_structure(structure)
        project = ProjectBundle.new("PNG software validation only")
        run = save_structure_prediction(project, structure, report, "Known structure · software QA")
        before = deepcopy(run)
        for language in ("ko", "en"):
            with Image.open(io.BytesIO(render_structure_prediction_png(run, language))) as image:
                self.assertEqual(image.size, (1500, 1700))
                metadata = json.loads(image.info["nora_structure_prediction"])
                self.assertEqual(metadata, run)
                self.assertEqual(metadata["structure_sha256"], structure["structure_sha256"])
                self.assertEqual(metadata["report"]["endpoints"], report["endpoints"])
        # Real model metrics must reach the visible card text, rather than
        # appearing only in metadata while low specificity remains hidden.
        from nora import structure_prediction_visuals as visuals
        for row in report["endpoints"]:
            if row["status"] != "predicted":
                continue
            metrics = row["holdout_metrics"]["metrics"]
            specificity = f"{100*metrics['specificity']['value']:.1f}%"
            fpr = f"{100*metrics['fpr']['value']:.1f}%"
            with patch.object(visuals, "_text", wraps=visuals._text) as painter:
                render_structure_endpoint_png(row, "en")
                text = [str(call.args[2]) for call in painter.call_args_list]
            self.assertTrue(any("Sensitivity" in line and "Specificity" in line and specificity in line for line in text))
            self.assertTrue(any("False positives (FPR)" in line and fpr in line for line in text))
            if "high_heldout_false_positive_rate_at_prespecified_threshold" in row["limitations"]:
                self.assertTrue(any("High false positives" in line for line in text))
        self.assertEqual(run, before)

    def test_storage_failure_preserves_session_result_and_offers_json_without_false_success(self):
        app = _app(fail_storage=True)
        _button(app, "Load known structure example").click().run()
        _button(app, "Run local structure prediction").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(len(app.session_state.qa_project.structure_runs), 1)
        self.assertTrue(any("remains in this session" in item.value and "JSON" in item.value for item in app.error))
        self.assertEqual(len(app.get("download_button")), 3)
        self.assertFalse(any("recorded in the project" in item.value for item in app.success))
        self.assertEqual(app.session_state.qa_project.last_result["evidence_role"], 0)

    def test_successful_ui_callback_persists_current_candidate_to_isolated_sqlite(self):
        with tempfile.TemporaryDirectory(prefix="nora-structure-store-") as directory:
            with patch.dict(os.environ, {"NORA_DATA_DIR": directory}):
                app = _app(persist_storage=True)
                _button(app, "Load known structure example").click().run()
                _button(app, "Run local structure prediction").click().run()
                self.assertFalse(app.exception)
                project = app.session_state.qa_project
                restored = ProjectStore(Path(directory) / "projects.db").load(project.project_id)
                self.assertEqual(restored.structure_runs, project.structure_runs)
                self.assertEqual(restored.last_result, project.last_result)
                self.assertEqual(restored.documents, [])
                self.assertEqual(restored.assertions, [])

    def test_native_apptest_sdf_upload_bytes_selection_and_oversize_rejection(self):
        from rdkit import Chem
        molecules = [Chem.MolFromSmiles("CCO"), Chem.MolFromSmiles(SMILES)]
        sdf = "".join(Chem.MolToMolBlock(molecule) + "\n$$$$\n" for molecule in molecules).encode()
        app = _app()
        next(item for item in app.radio if item.label == "Structure input method").set_value("sdf_upload").run()
        app.file_uploader[0].set_value(("software_qa.sdf", sdf, "chemical/x-mdl-sdfile")).run()
        self.assertFalse(app.exception)
        self.assertTrue(_button(app, "Run local structure prediction").disabled)
        next(item for item in app.selectbox if item.label == "Select SDF record to analyze (required)").set_value(0).run()
        _button(app, "Run local structure prediction").click().run()
        self.assertFalse(app.exception)
        project = app.session_state.qa_project
        run = project.structure_runs[0]
        self.assertEqual(run["input_format"], "sdf")
        self.assertEqual(run["input_sha256"], sha256(sdf).hexdigest())
        self.assertEqual(run["structure"]["record_index"], 0)
        self.assertEqual(run["structure"]["canonical_smiles"], parse_structure(smiles="CCO")["canonical_smiles"])
        before = deepcopy(project.to_dict())
        app.file_uploader[0].set_value(("oversize_qa.sdf", b" " * 1_000_001, "chemical/x-mdl-sdfile")).run()
        self.assertFalse(app.exception)
        self.assertTrue(_button(app, "Run local structure prediction").disabled)
        self.assertTrue(any("at most 1 MB" in item.value for item in app.warning))
        self.assertEqual(project.to_dict(), before)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="nora-structure-ui-") as directory:
        os.environ["NORA_DATA_DIR"] = directory
        unittest.main()
