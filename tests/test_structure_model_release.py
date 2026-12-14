"""Replay real packaged holdouts independently from synthetic engine fixtures."""
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]


class PackagedStructureModelReleaseTests(unittest.TestCase):
    def test_all_frozen_holdouts_replay_without_identity_leakage(self):
        result = subprocess.run([sys.executable, "-B", str(ROOT / "scripts/verify_structure_model_release.py")],
                                cwd=ROOT, capture_output=True, text=True, timeout=240)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("STRUCTURE MODEL RELEASE: 3/3 PASS", result.stdout)


if __name__ == "__main__":
    unittest.main()
