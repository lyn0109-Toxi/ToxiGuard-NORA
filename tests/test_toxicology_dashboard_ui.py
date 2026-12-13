from __future__ import annotations

from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]


class ToxicologyDashboardUITests(unittest.TestCase):
    def test_real_dashboard_source_values_and_motion(self):
        completed = subprocess.run([sys.executable, str(ROOT / "scripts/verify_toxicology_dashboard_ui.py")],
                                   cwd=ROOT, capture_output=True, text=True, timeout=240)
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
