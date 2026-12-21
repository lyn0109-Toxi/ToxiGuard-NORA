"""Real Streamlit checks run in fresh processes, separate from smoke stubs."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


def _run_scenario(scenario):
    # Import AppTest only inside the child. Other repository tests deliberately
    # replace sys.modules['streamlit']; this module must not repair that state.
    sys.path.insert(0, str(ROOT))
    from streamlit.testing.v1 import AppTest
    from nora.semantic_evaluation import load_default_semantic_corpus

    class ScenarioChecks(unittest.TestCase):
        def _app(self, directory, language="ko"):
            path = Path(directory) / "semantic_workbench.py"
            path.write_text("from nora.semantic_evaluation_workbench import render_semantic_evaluation_workbench\n"
                            f"render_semantic_evaluation_workbench(language={language!r}, key='semantic_eval')\n")
            return AppTest.from_file(str(path), default_timeout=30).run()

        def test_draft(self):
            for language in ("ko", "en"):
                with self.subTest(language=language), tempfile.TemporaryDirectory() as directory:
                    app = self._app(directory, language)
                    self.assertFalse(app.exception, app.exception)
                    self.assertNotIn("semantic_eval_report", app.session_state)
                    app.button(key="semantic_eval_run").click().run()
                    self.assertFalse(app.exception, app.exception)
                    report = app.session_state["semantic_eval_report"]
                    self.assertEqual(report["n"], 23)
                    self.assertFalse(report["expert_validation_complete"])
                    self.assertEqual(report["execution_status"], "completed")
                    self.assertEqual(len(app.metric), 4)
                    self.assertGreaterEqual(len(app.dataframe), 2)
                    self.assertGreaterEqual(len(app.warning), 1)
                    self.assertEqual(len(app.get("download_button")), 4)
                    self.assertNotIn("nora_project", app.session_state)

        def test_paste(self):
            with tempfile.TemporaryDirectory() as directory:
                app = self._app(directory)
                app.radio(key="semantic_eval_source").set_value("paste").run()
                corpus = load_default_semantic_corpus()
                corpus["cases"] = [corpus["cases"][0]]
                app.text_area(key="semantic_eval_paste").set_value(json.dumps(corpus)).run()
                app.button(key="semantic_eval_run").click().run()
                self.assertFalse(app.exception, app.exception)
                self.assertEqual(app.session_state["semantic_eval_report"]["n"], 1)
                app.text_area(key="semantic_eval_paste").set_value('{"schema_version":"wrong"}').run()
                self.assertFalse(app.exception, app.exception)
                self.assertNotIn("semantic_eval_report", app.session_state)
                self.assertEqual(len(app.error), 1)
                self.assertEqual(len(app.metric), 0)

        def test_upload(self):
            with tempfile.TemporaryDirectory() as directory:
                app = self._app(directory)
                app.button(key="semantic_eval_run").click().run()
                app.radio(key="semantic_eval_source").set_value("upload").run()
                self.assertFalse(app.exception, app.exception)
                self.assertNotIn("semantic_eval_report", app.session_state)
                self.assertEqual(len(app.get("file_uploader")), 1)
                self.assertEqual(len(app.metric), 0)

        def test_dynamic_language(self):
            # Use the real entrypoint and its language radio in the same
            # session. Backend values alone do not prove frontend label sync:
            # Streamlit sends formatted option strings on the wire.
            with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {
                    "NORA_DATA_DIR": directory, "NTR_ACCESS_MODE": "public_demo"}):
                app = AppTest.from_file(str(ROOT / "streamlit_app.py"), default_timeout=120)
                app.session_state["nora_language"] = "한국어"
                app.run()
                self.assertFalse(app.exception, app.exception)
                before = app.session_state["nora_project"].to_dict()
                app.button(key="open_semantic_evaluation").click().run()
                app.button(key="semantic_eval_run").click().run()
                self.assertFalse(app.exception, app.exception)
                report_hash = app.session_state["semantic_eval_report"]["report_sha256"]

                app.radio(key="nora_language").set_value("English").run()
                self.assertFalse(app.exception, app.exception)
                source = app.radio(key="semantic_eval_source")
                partition = app.selectbox(key="semantic_eval_partition")
                self.assertEqual((source.value, source.index), ("draft", 0))
                self.assertEqual(source.options, ["Draft example", "Upload JSON", "Paste JSON"])
                self.assertTrue(source.proto.set_value, "The browser must adopt the translated selected label.")
                self.assertEqual(source.proto.raw_value, "Draft example")
                self.assertEqual((partition.value, partition.index), ("development", 0))
                self.assertEqual(partition.options, ["Development/regression"])
                self.assertTrue(partition.proto.set_value)
                self.assertEqual(partition.proto.raw_value, "Development/regression")
                self.assertEqual(app.session_state["semantic_eval_report"]["report_sha256"], report_hash)

                app.radio(key="semantic_eval_source").set_value("paste").run()
                corpus = load_default_semantic_corpus()
                corpus["cases"] = corpus["cases"][:2]
                corpus["cases"][1].update(partition="evaluation", development_exposed=False)
                corpus["split_policy"].update(evaluation_exposure="declared_unused",
                                               evaluation_frozen_at="2000-01-01T00:00:00Z",
                                               router_version_at_freeze="synthetic-test-only")
                raw = json.dumps(corpus)
                app.text_area(key="semantic_eval_paste").set_value(raw).run()
                app.selectbox(key="semantic_eval_partition").set_value("evaluation").run()
                app.button(key="semantic_eval_run").click().run()
                self.assertFalse(app.exception, app.exception)
                report_hash = app.session_state["semantic_eval_report"]["report_sha256"]
                app.radio(key="nora_language").set_value("한국어").run()
                self.assertFalse(app.exception, app.exception)
                source = app.radio(key="semantic_eval_source")
                partition = app.selectbox(key="semantic_eval_partition")
                self.assertEqual((source.value, source.index), ("paste", 2))
                self.assertTrue(source.proto.set_value)
                self.assertEqual(source.proto.raw_value, "JSON 붙여넣기")
                self.assertEqual((partition.value, partition.index), ("evaluation", 1))
                self.assertTrue(partition.proto.set_value)
                self.assertEqual(partition.proto.raw_value, "미사용 평가집 선언")
                self.assertEqual(app.text_area(key="semantic_eval_paste").value, raw)
                self.assertEqual(app.session_state["semantic_eval_report"]["report_sha256"], report_hash)

                # A new corpus without the old partition must not retain a
                # stale selected value or the previous evaluation report.
                corpus["cases"] = corpus["cases"][:1]
                app.text_area(key="semantic_eval_paste").set_value(json.dumps(corpus)).run()
                self.assertFalse(app.exception, app.exception)
                self.assertEqual(app.selectbox(key="semantic_eval_partition").value, "development")
                self.assertNotIn("semantic_eval_report", app.session_state)
                self.assertEqual(app.session_state["nora_project"].to_dict(), before)

    if scenario not in {"draft", "paste", "upload", "dynamic_language"}:
        raise ValueError("Unknown semantic UI scenario.")
    suite = unittest.TestSuite([ScenarioChecks("test_" + scenario)])
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful():
        return 1
    print("Semantic UI scenario PASS: " + scenario)
    return 0


class SemanticWorkbenchTests(unittest.TestCase):
    def _isolated(self, scenario):
        done = subprocess.run(
            [sys.executable, "-B", str(Path(__file__).resolve()), "--isolated-scenario", scenario],
            cwd=ROOT, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
            capture_output=True, text=True, timeout=120,
        )
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("Semantic UI scenario PASS: " + scenario, done.stdout)

    def test_draft_runs_in_korean_and_english_and_exposes_metrics_mismatches_exports(self):
        self._isolated("draft")

    def test_paste_valid_corpus_then_invalid_input_clears_old_result(self):
        self._isolated("paste")

    def test_upload_mode_does_not_reuse_the_draft_report(self):
        self._isolated("upload")

    def test_entrypoint_language_toggle_preserves_choices_and_resyncs_selected_labels(self):
        self._isolated("dynamic_language")


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--isolated-scenario":
        raise SystemExit(_run_scenario(sys.argv[2]))
    unittest.main()
