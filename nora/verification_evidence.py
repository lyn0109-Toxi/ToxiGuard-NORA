"""Portable software-check receipts containing no uploaded case content."""
from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
from importlib import metadata
import json
import os
from pathlib import Path
import platform
import re
import unittest
from xml.etree import ElementTree as ET


DEPENDENCIES = ("streamlit", "Pillow", "pandas", "numpy", "scipy", "scikit-learn", "rdkit",
                "pypdf", "python-docx", "openpyxl", "reportlab", "rdflib", "pyshacl", "Authlib")


def _test_identity(test):
    # unittest subtests include arbitrary message/parameter reprs in id(). Use
    # their actual parent test, retaining neither message nor input payload.
    parent = getattr(test, "test_case", test)
    return re.sub(r"[^A-Za-z0-9_.-]", "_", parent.id())[:500]


class ReceiptTestResult(unittest.TextTestResult):
    """Keep test identities/outcomes, without copying assertion data to artifacts."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.records = []

    def _record(self, test, outcome):
        # Subtest parameter reprs can contain input text; retain the base ID only.
        identity = _test_identity(test)
        self.records.append({"test_id": identity, "outcome": outcome})

    def addSuccess(self, test):
        super().addSuccess(test)
        self._record(test, "passed")

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self._record(test, "failed")

    def addError(self, test, err):
        super().addError(test, err)
        self._record(test, "error")

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        self._record(test, "skipped")

    def addExpectedFailure(self, test, err):
        super().addExpectedFailure(test, err)
        self._record(test, "expected_failure")

    def addUnexpectedSuccess(self, test):
        super().addUnexpectedSuccess(test)
        self._record(test, "unexpected_success")

    def addSubTest(self, test, subtest, err):
        super().addSubTest(test, subtest, err)
        if err is not None:
            self._record(test, "failed" if issubclass(err[0], test.failureException) else "error")


def environment_receipt(root: Path) -> dict:
    versions = {}
    for name in DEPENDENCIES:
        try:
            versions[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            versions[name] = None
    # An explicit repository allowlist prevents inclusion of workspace databases,
    # customer structures, source excerpts, tokens or arbitrary environment vars.
    paths = [root / "VERSION", root / "requirements.txt", root / "pyproject.toml",
             root / "streamlit_app.py", root / ".github" / "workflows" / "ci.yml",
             *sorted((root / "nora").glob("*.py")),
             *sorted((root / "scripts").glob("*.py")),
             *sorted((root / "data").glob("*.json")),
             *sorted((root / "data" / "semantic_benchmark").glob("*.json")),
             *sorted((root / "data" / "simulations").glob("*.json")),
             *sorted((root / "assets" / "structure_models").glob("*.json")),
             *sorted((root / "ontology").rglob("*.ttl"))]
    inputs = {str(p.relative_to(root)): sha256(p.read_bytes()).hexdigest() for p in paths if p.is_file()}
    fingerprint = sha256(json.dumps(inputs, sort_keys=True).encode()).hexdigest()
    return {"schema_version": "ntr-software-verification-1", "app_version": (root / "VERSION").read_text().strip(),
            "timestamp_utc": datetime.now(timezone.utc).isoformat(), "python": platform.python_version(),
            "platform": platform.system(), "dependencies": versions, "repository_input_sha256": fingerprint,
            "input_hashes": inputs,
            "ci": {key: os.environ.get(key) for key in ("GITHUB_SHA", "GITHUB_RUN_ID", "GITHUB_RUN_ATTEMPT")},
            "evidence_scope": "software_behavior_only", "biological_validation_established": False,
            "customer_content_included": False}


def write_test_receipts(directory: Path, result: ReceiptTestResult, checks: dict[str, bool], *, root: Path) -> dict:
    directory.mkdir(parents=True, exist_ok=True)
    summary = environment_receipt(root)
    unsuccessful = {_test_identity(test) for test, _ in [*result.failures, *result.errors]}
    unsuccessful.update(_test_identity(test) for test in result.unexpectedSuccesses)
    skipped = {_test_identity(test) for test, _ in result.skipped}
    expected = {_test_identity(test) for test, _ in result.expectedFailures}
    # testsRun is the number of test methods, while subtest failures can exceed it.
    summary["tests"] = {"executed": result.testsRun, "passed": result.testsRun - len(unsuccessful | skipped | expected),
                        "failure_events": len(result.failures), "error_events": len(result.errors),
                        "skipped": len(result.skipped), "expected_failures": len(result.expectedFailures),
                        "unexpected_successes": len(result.unexpectedSuccesses), "records": result.records}
    summary["checks"] = checks
    summary["status"] = "PASS" if checks and all(checks.values()) and result.wasSuccessful() and summary["tests"]["passed"] > 0 else "BLOCKED"
    (directory / "validation.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    # JUnit uses one record per test method, combining any failing subtests.
    records = {}
    order = {"passed": 0, "skipped": 1, "expected_failure": 1, "unexpected_success": 2, "failed": 3, "error": 4}
    for record in result.records:
        old = records.get(record["test_id"])
        if old is None or order[record["outcome"]] > order[old]:
            records[record["test_id"]] = record["outcome"]
    suite = ET.Element("testsuite", name="NTR software regression", tests=str(len(records)),
                       failures=str(sum(v in {"failed", "unexpected_success"} for v in records.values())),
                       errors=str(sum(v == "error" for v in records.values())),
                       skipped=str(sum(v in {"skipped", "expected_failure"} for v in records.values())))
    for identity, outcome in records.items():
        cls, _, name = identity.rpartition(".")
        case = ET.SubElement(suite, "testcase", classname=cls, name=name)
        if outcome in {"failed", "unexpected_success", "error"}:
            ET.SubElement(case, "error" if outcome == "error" else "failure",
                          message="See controlled CI logs; assertion content is omitted from this receipt.")
        elif outcome in {"skipped", "expected_failure"}:
            ET.SubElement(case, "skipped", message=outcome)
    ET.ElementTree(suite).write(directory / "junit.xml", encoding="utf-8", xml_declaration=True)
    return summary


def validate_ci_artifacts(directory: Path) -> dict:
    """Verify the fixed public-fixture bundle, including binary/export hashes."""
    required = ("validation.json", "junit.xml", "priority_workflow.json", "semantic_evaluation.json",
                "ly03_liver.png", "ly03_simulation.pdf", "model_diagnostics.png")
    contents = {}
    for name in required:
        path = directory / name
        if path.is_file() and 0 < path.stat().st_size <= 32_000_000:
            contents[name] = path.read_bytes()
    checks = {"required_nonempty_files": len(contents) == len(required)}
    parsed = {}
    for name in ("validation.json", "priority_workflow.json", "semantic_evaluation.json"):
        try:
            data = json.loads(contents.get(name, b""))
            if not isinstance(data, dict):
                raise ValueError("A receipt must be an object.")
            parsed[name] = data
            if name == "semantic_evaluation.json":
                guards = data.get("checks")
                passed = (isinstance(guards, dict) and data.get("execution_status") == "completed"
                          and type(data.get("n")) is int and data["n"] > 0
                          and guards.get("output_schema_passed") is True
                          and guards.get("forbidden_promotion_count") == 0 and guards.get("case_failures") == 0)
            elif name == "validation.json":
                tests = data.get("tests")
                passed = (data.get("status") == "PASS" and isinstance(tests, dict)
                          and type(tests.get("passed")) is int and tests["passed"] > 0)
            else:
                passed = data.get("status") == "PASS"
        except (ValueError, TypeError):
            passed = False
        checks[name] = bool(passed)
    try:
        junit = ET.fromstring(contents.get("junit.xml", b""))
        count = int(junit.attrib["tests"])
        skips = int(junit.attrib.get("skipped", 0))
        checks["junit.xml"] = (junit.tag == "testsuite" and count > skips >= 0
                               and count == len(junit.findall("testcase"))
                               and int(junit.attrib.get("failures", 0)) == 0
                               and int(junit.attrib.get("errors", 0)) == 0
                               and not junit.findall(".//failure") and not junit.findall(".//error"))
    except (ValueError, TypeError, KeyError, ET.ParseError):
        checks["junit.xml"] = False
    hashes = parsed.get("priority_workflow.json", {}).get("artifact_sha256")
    checks["visual_artifact_hashes"] = isinstance(hashes, dict)
    for name, signature in (("ly03_liver.png", b"\x89PNG\r\n\x1a\n"),
                            ("ly03_simulation.pdf", b"%PDF-"), ("model_diagnostics.png", b"\x89PNG\r\n\x1a\n")):
        content = contents.get(name, b"")
        checks[name] = (content.startswith(signature) and isinstance(hashes, dict)
                        and hashes.get(name) == sha256(content).hexdigest())
    return {"passed": all(checks.values()), "checks": checks,
            "missing_or_empty": sorted(set(required) - contents.keys()),
            "artifacts": {name: {"sha256": sha256(content).hexdigest(), "bytes": len(content)}
                          for name, content in contents.items()}}
