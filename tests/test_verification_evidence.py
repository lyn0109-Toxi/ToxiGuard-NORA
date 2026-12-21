"""Verification artifacts must not turn failures/no-tests into release evidence."""
import io
import json
from hashlib import sha256
from pathlib import Path
import tempfile
import unittest
from xml.etree import ElementTree as ET

from nora.verification_evidence import ReceiptTestResult, validate_ci_artifacts, write_test_receipts


class VerificationEvidenceTests(unittest.TestCase):
    def _artifact_fixture(self, root):
        binaries = {"ly03_liver.png": b"\x89PNG\r\n\x1a\nsynthetic header fixture",
                    "model_diagnostics.png": b"\x89PNG\r\n\x1a\nsynthetic header fixture",
                    "ly03_simulation.pdf": b"%PDF-1.4\nsynthetic header fixture"}
        for name, data in binaries.items():
            (root / name).write_bytes(data)
        records = {"validation.json": {"status": "PASS", "tests": {"passed": 1}},
                   "priority_workflow.json": {"status": "PASS", "artifact_sha256": {name: sha256(data).hexdigest() for name, data in binaries.items()}},
                   "semantic_evaluation.json": {"execution_status": "completed", "n": 1, "checks": {"output_schema_passed": True, "forbidden_promotion_count": 0, "case_failures": 0}}}
        for name, data in records.items():
            (root / name).write_text(json.dumps(data))
        (root / "junit.xml").write_text('<testsuite tests="1" failures="0" errors="0" skipped="0"><testcase name="public_fixture"/></testsuite>')

    def test_ci_bundle_requires_nonempty_junit_visuals_and_matching_export_hashes(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            self._artifact_fixture(root)
            self.assertTrue(validate_ci_artifacts(root)["passed"])
            (root / "junit.xml").write_bytes(b"")
            self.assertFalse(validate_ci_artifacts(root)["passed"])
            self._artifact_fixture(root)
            (root / "ly03_liver.png").unlink()
            self.assertFalse(validate_ci_artifacts(root)["passed"])
            self._artifact_fixture(root)
            (root / "ly03_simulation.pdf").write_bytes(b"%PDF-1.4\nchanged software fixture")
            result = validate_ci_artifacts(root)
            self.assertFalse(result["passed"])
            self.assertFalse(result["checks"]["ly03_simulation.pdf"])

    def test_nonobject_receipts_and_failed_junit_are_recorded_as_blocked(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for invalid in ([], {"status": "PASS", "tests": []}):
                self._artifact_fixture(root)
                (root / "validation.json").write_text(json.dumps(invalid))
                self.assertFalse(validate_ci_artifacts(root)["passed"])
            self._artifact_fixture(root)
            (root / "junit.xml").write_text('<testsuite tests="1" failures="1"><testcase name="failed"><failure/></testcase></testsuite>')
            self.assertFalse(validate_ci_artifacts(root)["passed"])

    def test_failure_and_subtests_block_receipt_without_copying_assertion_data(self):
        class Probe(unittest.TestCase):
            def test_pass(self):
                self.assertTrue(True)

            def test_failure(self):
                self.fail("PRIVATE_FIXTURE_PAYLOAD_SHOULD_NOT_BE_EXPORTED")

            def test_subtests(self):
                for value in (1, 2):
                    with self.subTest("PRIVATE_SUBTEST_MESSAGE_" + str(value), value=value):
                        self.assertEqual(value, 0)

            @unittest.skip("PRIVATE_SKIP_REASON")
            def test_skip(self):
                pass

        result = unittest.TextTestRunner(stream=io.StringIO(), resultclass=ReceiptTestResult).run(
            unittest.defaultTestLoader.loadTestsFromTestCase(Probe))
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "VERSION").write_text("test-version")
            (root / "customer_upload.txt").write_text("PRIVATE_CUSTOMER_DOCUMENT")
            receipt = write_test_receipts(root / "out", result, {"checks": True}, root=root)
            self.assertEqual(receipt["status"], "BLOCKED")
            self.assertEqual(receipt["tests"]["executed"], 4)
            self.assertEqual(receipt["tests"]["passed"], 1)
            self.assertEqual(receipt["tests"]["skipped"], 1)
            self.assertEqual(receipt["tests"]["failure_events"], 3)
            junit = ET.parse(root / "out" / "junit.xml").getroot()
            self.assertEqual(junit.attrib["tests"], "4")
            self.assertEqual(junit.attrib["failures"], "2")
            self.assertEqual(junit.attrib["skipped"], "1")
            exported = (root / "out" / "validation.json").read_text() + (root / "out" / "junit.xml").read_text()
            self.assertNotIn("PRIVATE_", exported)
            self.assertNotIn("customer_upload", exported)
            self.assertFalse(receipt["biological_validation_established"])

    def test_zero_tests_or_failed_check_cannot_pass(self):
        result = unittest.TextTestRunner(stream=io.StringIO(), resultclass=ReceiptTestResult).run(unittest.TestSuite())
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "VERSION").write_text("test-version")
            receipt = write_test_receipts(root / "out", result, {"checks": True}, root=root)
            self.assertEqual(receipt["status"], "BLOCKED")
            self.assertEqual(receipt["tests"]["executed"], 0)
            self.assertEqual(json.loads((root / "out" / "validation.json").read_text())["status"], "BLOCKED")

    def test_all_skipped_tests_are_not_a_passing_regression_gate(self):
        class SkippedProbe(unittest.TestCase):
            @unittest.skip("not executed")
            def test_unexecuted(self):
                pass
        result = unittest.TextTestRunner(stream=io.StringIO(), resultclass=ReceiptTestResult).run(
            unittest.defaultTestLoader.loadTestsFromTestCase(SkippedProbe))
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "VERSION").write_text("test-version")
            receipt = write_test_receipts(root / "out", result, {"checks": True}, root=root)
            self.assertEqual(receipt["tests"]["passed"], 0)
            self.assertEqual(receipt["status"], "BLOCKED")


if __name__ == "__main__":
    unittest.main()
