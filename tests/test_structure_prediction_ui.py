"""Keep real Streamlit checks separate from repository smoke-test stubs."""
from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys
import unittest


ROOT = Path(__file__).resolve().parents[1]


class StructurePredictionUIRegressionTests(unittest.TestCase):
    def test_structure_prediction_isolated_ui(self):
        completed = subprocess.run(
            [sys.executable, "-B", str(ROOT / "scripts" / "verify_structure_prediction_ui.py")],
            cwd=ROOT, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
            capture_output=True, text=True, timeout=240,
        )
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        self.assertIn("Ran 9 tests", completed.stderr)


if __name__ == "__main__":
    unittest.main()
