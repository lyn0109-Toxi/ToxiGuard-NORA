"""Run Streamlit workbench checks in a fresh interpreter, isolated from stubs."""
from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys
import unittest


ROOT = Path(__file__).resolve().parents[1]


class ValidationWorkbenchUIRegressionTests(unittest.TestCase):
    def test_classification_workbench_isolated_ui_and_persistence(self):
        completed = subprocess.run(
            [sys.executable, "-B", str(ROOT / "scripts" / "verify_validation_workbench_ui.py")],
            cwd=ROOT,
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
            capture_output=True,
            text=True,
            timeout=180,
        )
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        self.assertIn("Ran 8 tests", completed.stderr)


if __name__ == "__main__":
    unittest.main()
