"""Real Streamlit checks run in fresh processes, separate from smoke stubs."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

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

    if scenario not in {"draft", "paste", "upload"}:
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


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--isolated-scenario":
        raise SystemExit(_run_scenario(sys.argv[2]))
    unittest.main()
