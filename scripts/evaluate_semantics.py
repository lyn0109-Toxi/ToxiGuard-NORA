"""Evaluate declared passage references locally; never calls external services."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from nora.semantic_evaluation import (
    DEFAULT_CORPUS_PATH, parse_semantic_corpus, evaluate_semantic_corpus,
    semantic_report_json_bytes, semantic_report_csv_bytes,
)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus", type=Path, default=DEFAULT_CORPUS_PATH)
    parser.add_argument("--partition", choices=("development", "evaluation"), default="development")
    outputs = parser.add_mutually_exclusive_group()
    outputs.add_argument("--output", type=Path, help="JSON report path; matching metrics/cases CSV files are written beside it.")
    outputs.add_argument("--output-dir", type=Path, help="Compatibility shorthand for <directory>/semantic_evaluation.json.")
    parser.add_argument("--require-pass", action="store_true", help="Exit 1 for any reference mismatch; default records draft mismatches without claiming a pass.")
    args = parser.parse_args(argv)
    try:
        corpus = parse_semantic_corpus(args.corpus.read_bytes())
        report = evaluate_semantic_corpus(corpus, partition=args.partition)
        output = args.output or (args.output_dir or ROOT / "validation_reports" / "semantic_evaluation") / "semantic_evaluation.json"
        metrics_output = output.with_name(output.stem + ".metrics.csv")
        cases_output = output.with_name(output.stem + ".cases.csv")
        if args.corpus.resolve() in {p.resolve() for p in (output, metrics_output, cases_output)}:
            raise ValueError("Report output cannot overwrite its reference corpus.")
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(semantic_report_json_bytes(report))
        metrics_output.write_bytes(semantic_report_csv_bytes(report, table="metrics"))
        cases_output.write_bytes(semantic_report_csv_bytes(report))
    except (ValueError, OSError) as exc:
        print(f"Semantic evaluation could not run: {exc}", file=sys.stderr)
        return 2
    checks = report["checks"]
    print(json.dumps({"execution_status": report["execution_status"], "evaluation_status": report["evaluation_status"],
                      "expert_validation_status": report["expert_validation_status"], "corpus_id": report["corpus_id"], "label_status": report["label_status"],
                      "partition": report["partition"], "n": report["n"], "kind_agreement": report["metrics"]["kind_agreement"],
                      "reference_mismatches": checks["case_failures"], "output_schema_passed": checks["output_schema_passed"],
                      "forbidden_promotion_count": checks["forbidden_promotion_count"], "expert_validation_complete": False,
                      "output": str(output)}, ensure_ascii=False))
    guard_failed = not checks["output_schema_passed"] or checks["forbidden_promotion_count"]
    return 1 if guard_failed or (args.require_pass and checks["case_failures"]) else 0


if __name__ == "__main__":
    raise SystemExit(main())
