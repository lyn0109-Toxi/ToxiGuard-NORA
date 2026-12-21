"""Create/finalize a CI receipt from fixed public/software fixture artifacts."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from nora.verification_evidence import environment_receipt, validate_ci_artifacts


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("stage", choices=["start", "finish"])
    args = parser.parse_args()
    directory = ROOT / "validation_reports" / "ci"
    directory.mkdir(parents=True, exist_ok=True)
    receipt = environment_receipt(ROOT)
    receipt["stage"] = args.stage
    receipt["step_outcomes"] = {name: os.environ.get("NTR_STEP_" + name.upper(), "not_reported") for name in
                                ("install", "validation", "evidence_ui", "sidebar_ui", "cases", "visual_cases", "priority_ui", "semantics")}
    if args.stage == "finish":
        outcomes = receipt["step_outcomes"].values()
        receipt["status"] = "PASS" if all(value == "success" for value in outcomes) else "BLOCKED"
        bundle = validate_ci_artifacts(directory)
        receipt.update(artifacts=bundle["artifacts"], artifact_checks=bundle["checks"],
                       missing_required_artifacts=bundle["missing_or_empty"])
        if not bundle["passed"]:
            receipt["status"] = "BLOCKED"
    else:
        receipt["status"] = "IN_PROGRESS"
    (directory / "run.json").write_text(json.dumps(receipt, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"status": receipt["status"], "stage": args.stage,
                      "app_version": receipt["app_version"], "evidence_scope": receipt["evidence_scope"]}))
    return 0 if receipt["status"] in {"IN_PROGRESS", "PASS"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
