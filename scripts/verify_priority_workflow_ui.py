"""Production-entrypoint acceptance using only public and synthetic fixtures.

AppTest verifies application state, not actual browser layout or biological truth.
Only explicitly generated synthetic/public visual artifacts are written to CI.
"""
from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from streamlit.testing.v1 import AppTest


def clean(app):
    assert not app.exception, [item.message for item in app.exception]


def run():
    previous = {name: os.environ.get(name) for name in ("NORA_DATA_DIR", "NTR_ACCESS_MODE")}
    try:
        with tempfile.TemporaryDirectory(prefix="ntr-priority-workflow-") as directory:
            os.environ.update(NORA_DATA_DIR=directory, NTR_ACCESS_MODE="public_demo")
            app = AppTest.from_file(str(ROOT / "streamlit_app.py"), default_timeout=120)
            app.session_state["nora_language"] = "English"
            app.run(); clean(app)
            app.button(key="open_ckd508_public_case").click().run(); clean(app)
            from nora.projects import load_project_json
            project = app.session_state["nora_project"]
            before = deepcopy(project.to_dict())
            workspace = app.session_state["_ntr_workspace_db"]

            app.button(key="open_ly03_simulation").click().run(); clean(app)
            assert app.session_state["ntr_workspace_view"] == "simulation"
            assert app.session_state["nora_project"].to_dict() == before
            assert app.selectbox(key="ly03_simulation_scene").value == "liver"
            for scene in ("cardiac", "protocol", "exposure", "liver"):
                app.selectbox(key="ly03_simulation_scene").set_value(scene).run(); clean(app)
            app.checkbox(key="ly03_simulation_reduced").check().run(); clean(app)
            assert app.get("image"), "Reduced-motion view must expose a static image."
            app.button(key="ly03_simulation_prepare_pdf").click().run(); clean(app)
            assert any(item.label == "Fictional seven-page PDF" for item in app.get("download_button"))
            from nora.simulation import load_simulation_snapshot, build_simulation_json
            from nora.simulation_visuals import build_simulation_png, build_simulation_pdf
            snapshot = load_simulation_snapshot()
            try:
                load_project_json(build_simulation_json(snapshot))
            except ValueError:
                pass
            else:
                raise AssertionError("A simulation export must not import as a project.")
            app.button(key="close_auxiliary_view").click().run(); clean(app)
            assert app.session_state["nora_project"].to_dict() == before
            assert app.session_state["_ntr_workspace_db"] == workspace
            assert app.session_state["ntr_workspace_view"] == "project"
            assert all("ly03_simulation_" + suffix not in app.session_state for suffix in ("scene", "view", "reduced", "pdf_ready"))

            app.button(key="open_semantic_evaluation").click().run(); clean(app)
            app.button(key="semantic_eval_run").click().run(); clean(app)
            semantic = app.session_state["semantic_eval_report"]
            assert semantic["execution_status"] == "completed"
            assert semantic["evaluation_status"] == "draft_reference_match"
            assert semantic["expert_validation_complete"] is False
            assert semantic["metrics"]["kind_agreement"] == 1
            assert semantic["checks"]["forbidden_promotion_count"] == 0
            assert any(item.label == "Kind agreement" and item.value == "100.0%" for item in app.metric)
            app.radio(key="nora_language").set_value("한국어").run(); clean(app)
            assert any(item.label == "종류 일치" and item.value == "100.0%" for item in app.metric)
            assert app.session_state["nora_project"].to_dict() == before
            app.button(key="close_auxiliary_view").click().run(); clean(app)
            assert app.session_state["nora_project"].to_dict() == before
            assert all("semantic_eval_" + suffix not in app.session_state for suffix in ("source", "partition", "fingerprint", "report"))

            from nora.structure_prediction import parse_structure, predict_structure
            from nora.model_diagnostics import build_model_diagnostics, render_model_diagnostics_png
            # Public known benchmark structure: renderer/inference compatibility,
            # never counted as a new independent external validation material.
            report = predict_structure(parse_structure(smiles="CC(=O)NC1=CC=C(O)C=C1"))
            diagnostics = build_model_diagnostics(report)
            assert diagnostics["predicted_domain_count"] == 3
            assert len(diagnostics["rows"]) == 12
            assert diagnostics["external_validation_status"] == "not_established"
            assert all(row["individual_confidence"] == "not_quantified" for row in diagnostics["rows"])
            output = ROOT / "validation_reports" / "ci"
            output.mkdir(parents=True, exist_ok=True)
            artifacts = {
                "ly03_liver.png": build_simulation_png(snapshot, scene="liver", language="ko"),
                "ly03_simulation.pdf": build_simulation_pdf(snapshot, language="ko"),
                "model_diagnostics.png": render_model_diagnostics_png(diagnostics, "ko"),
            }
            for name, content in artifacts.items():
                (output / name).write_bytes(content)
            receipt = {"schema_version": "ntr-priority-workflow-1", "status": "PASS",
                       "scope": "software_ui_and_artifacts_only", "actual_browser_verified": False,
                       "biological_validation_established": False, "expert_validation_established": False,
                       "steps": ["public_case", "isolated_simulation", "scene_switch", "reduced_motion_static",
                                 "simulation_pdf", "reject_non_project_schema", "return_preserves_project",
                                 "semantic_reference_evaluation", "english_korean", "draft_not_expert",
                                 "known_structure_model_diagnostics", "12_domain_scope"],
                       "simulation_snapshot_sha256": snapshot["snapshot_sha256"],
                       "semantic_report_sha256": semantic["report_sha256"],
                       "model_diagnostics_sha256": diagnostics["diagnostics_sha256"],
                       "artifact_sha256": {name: sha256(content).hexdigest() for name, content in artifacts.items()}}
            (output / "priority_workflow.json").write_text(json.dumps(receipt, ensure_ascii=False, indent=2), encoding="utf-8")
            print("Priority workflow PASS: simulation, reference evaluation, project isolation, schema separation, KO/EN, model diagnostics and public-fixture exports")
    finally:
        for name, value in previous.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value


if __name__ == "__main__":
    run()
