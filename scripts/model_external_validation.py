"""Prepare and audit an offline candidate external evaluation, without fitting."""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from nora.model_diagnostics_external import (
    evaluate_external_csv, external_report_markdown, freeze_external_protocol,
    protocol_spec_template, strict_json,
)


def write_json(path, value):
    with Path(path).open("x", encoding="utf-8") as file:
        json.dump(value, file, ensure_ascii=False, indent=2, allow_nan=False)
        file.write("\n")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    template = commands.add_parser("template")
    template.add_argument("--endpoint", choices=("liver", "cardiac", "kidney"), required=True)
    template.add_argument("--output", type=Path, required=True)
    freeze = commands.add_parser("freeze")
    freeze.add_argument("--spec", type=Path, required=True)
    freeze.add_argument("--output", type=Path, required=True)
    evaluate = commands.add_parser("evaluate")
    evaluate.add_argument("--protocol", type=Path, required=True)
    evaluate.add_argument("--csv", type=Path, required=True)
    evaluate.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "template":
            write_json(args.output, protocol_spec_template(args.endpoint))
            print("Protocol template only; fill all required fields before freezing.")
            return 0
        if args.command == "freeze":
            protocol = freeze_external_protocol(strict_json(args.spec.read_bytes()))
            write_json(args.output, protocol)
            print("Prepared, not validated. Protocol SHA256 " + protocol["protocol_sha256"])
            return 0
        report = evaluate_external_csv(args.csv.read_bytes(), strict_json(args.protocol.read_bytes()))
        args.output_dir.mkdir(parents=True, exist_ok=False)
        write_json(args.output_dir / "report.json", report)
        (args.output_dir / "review.md").write_text(external_report_markdown(report), encoding="utf-8")
        rows = report["audit"]["rows"]
        with (args.output_dir / "identity_audit.csv").open("x", encoding="utf-8-sig", newline="") as file:
            writer = csv.DictWriter(file, fieldnames=list(dict.fromkeys(k for row in rows for k in row)))
            writer.writeheader()
            # Spreadsheet interpretation is never permitted for uploaded IDs.
            safe = lambda value: "'"+value if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")) else value
            writer.writerows({k: safe(v) for k, v in row.items()} for row in rows)
        print(report["status"] + "; external_validation_complete=false; report SHA256 " + report["report_sha256"])
        return 2 if report["status"].startswith("blocked_") else 0
    except (ValueError, KeyError, TypeError, OSError) as exc:
        parser.exit(2, "External evaluation blocked: " + str(exc) + "\n")


if __name__ == "__main__":
    raise SystemExit(main())
