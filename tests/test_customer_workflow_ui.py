from pathlib import Path
import subprocess
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]


class IntegratedCustomerWorkflowTests(unittest.TestCase):
    def test_customer_workflow_uses_real_entrypoint_and_isolated_storage(self):
        done=subprocess.run([sys.executable,str(ROOT/"scripts/verify_customer_workflow_ui.py")],cwd=ROOT,
                            capture_output=True,text=True,timeout=240)
        self.assertEqual(done.returncode,0,done.stdout+done.stderr)
        self.assertIn("Integrated customer workflow PASS",done.stdout)


if __name__=="__main__":unittest.main()
