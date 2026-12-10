from __future__ import annotations

import os
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class CompoundLookupUIRegressionTests(unittest.TestCase):
    def test_public_lookup_editing_and_manual_fallback(self):
        completed = subprocess.run(
            [sys.executable, "-B", str(ROOT / "scripts" / "verify_compound_lookup_ui.py")],
            cwd=ROOT,
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
            capture_output=True,
            text=True,
            timeout=180,
        )
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)


if __name__ == "__main__":
    unittest.main()
