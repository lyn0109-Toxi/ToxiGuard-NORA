from pathlib import Path
import subprocess
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]


class CustomerCaseWorkbenchUITests(unittest.TestCase):
    def test_isolated_component_exports_and_snapshot_invalidation(self):
        run=subprocess.run([sys.executable,str(ROOT/"scripts/verify_customer_case_ui.py")],cwd=ROOT,capture_output=True,text=True,timeout=180)
        self.assertEqual(run.returncode,0,run.stdout+run.stderr)
        self.assertIn("no assertion or role mutation PASS",run.stdout)
