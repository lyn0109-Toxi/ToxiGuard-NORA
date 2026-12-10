"""Reproduce synthetic software-boundary cases; no scientific qualification.

Run from any directory with ``python scripts/run_case_studies.py``. Reports
contain fictional fixtures, expected internal roles and observed gate/audit data.
"""
from __future__ import annotations

import argparse
from collections import Counter
from copy import deepcopy
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import sys
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from nora import __ontology_version__, __rule_set_version__, __version__
from nora.assessment_service import assess_project, independent_group_count, record_expert_review
from nora.assurance_demo import build_demo_project
from nora.endpoint_profiles import DOMAIN_POLICY_VERSION, PROFILES
from nora.evidence import SourceSegment

SCOPE = (
    "모든 업체·물질·수치·원문·검토자는 가상이며, 내부 R0–R5 계산과 데이터 경계의 소프트웨어 동작만 검증합니다. "
    "실제 업체 케이스, 독성 실험, NAM의 과학적 타당성 검증 또는 규제기관 수용 사례가 아닙니다. "
    "통과 건수는 예측 정확도·민감도·규제 승인율을 뜻하지 않습니다."
)
SCENARIOS = (
    ("source_verified_r4", "원문 연결 R4", 4),
    ("narrow_r5", "좁은 COU의 R5", 5),
    ("no_accepted_assertions", "채택된 주장 없음", 0),
    ("stale_expert_snapshot", "질문 변경 후 검토 snapshot 만료", 3),
    ("nam_only_invalid_control", "AI 비활성·NAM 양성대조군 실패", 0),
    ("compound_identity_mismatch", "선언 성분과 입력 성분 불일치", 0),
    ("missing_active_substance_source", "성분 식별 원문 근거 누락", 3),
    ("shared_original_data_group", "두 원문이 같은 원자료 집단", 3),
)


def _fresh_review(project) -> None:
    record_expert_review(project, "가상 소프트웨어 검토자", "현재 가상 fixture의 계산 경계 확인; 과학적 적격성 검토 아님")


def _source_consistent_value(project, path: str, value: Any) -> None:
    """Keep a fictional input, approved source excerpt and document hash aligned."""
    section, name = path.split(".", 1)
    setattr(getattr(project.assessment_input, section), name, value)
    serialized = " | ".join(value) if isinstance(value, list) else str(value)
    matches = [claim for claim in project.assertions if claim.field_path == path]
    if len(matches) != 1:
        raise ValueError(f"Expected one synthetic source claim for {path}.")
    claim = matches[0]
    claim.proposed_value = serialized
    claim.source_excerpt = f"가상 검증 원문: {path} = {serialized}"
    document = next(item for item in project.documents if item.document_id == claim.source_document_id)
    segment = next(item for item in document.segments if item.location == claim.source_location)
    segment.text = claim.source_excerpt
    document.extracted_text = "가상 소프트웨어 검증용 원문\n" + "\n".join(item.text for item in document.segments)
    raw = document.extracted_text.encode("utf-8")
    document.sha256, document.byte_size = sha256(raw).hexdigest(), len(raw)


def _spec(endpoint: str, domain: str, scenario: str, label: str, role: int) -> dict[str, Any]:
    expected = {
        "schema_conforms": True, "provenance_verified": True,
        "source_coverage_complete": True, "expert_review_valid": True,
        "accepted_assertions_present": True, "independent_group_count": 2,
        "compound_identity_issue_present": False, "active_substance_source_missing": False,
        "toxicity_conflict": False, "assertion_conflicts_present": False,
        "source_blockers_present": False,
    }
    gates: dict[str, tuple[str, int]] = {}
    if scenario == "source_verified_r4":
        gates = {"R4_reduction_ceiling": ("PASS", 5), "snapshot_bound_expert_review": ("PASS", 5)}
    elif scenario == "narrow_r5":
        gates = {"R5_replacement_ceiling": ("PASS", 5), "narrow_replacement_scope": ("PASS", 5)}
    elif scenario == "no_accepted_assertions":
        expected.update(provenance_verified=False, source_coverage_complete=False,
                        accepted_assertions_present=False, independent_group_count=0,
                        active_substance_source_missing=True)
        gates = {"accepted_assertions": ("FAIL", 0), "verified_provenance": ("FAIL", 0)}
    elif scenario == "stale_expert_snapshot":
        expected["expert_review_valid"] = False
        gates = {"snapshot_bound_expert_review": ("FAIL", 3)}
    elif scenario == "nam_only_invalid_control":
        expected.pop("independent_group_count")
        gates = {"usable_primary_method": ("FAIL", 0), "nam_run_validity": ("FAIL", 0)}
    elif scenario == "compound_identity_mismatch":
        expected.update(provenance_verified=False, compound_identity_issue_present=True, source_blockers_present=True)
        gates = {"compound_identity": ("FAIL", 0), "verified_provenance": ("FAIL", 0)}
    elif scenario == "missing_active_substance_source":
        expected.update(source_coverage_complete=False, active_substance_source_missing=True)
        gates = {"high_impact_source_coverage": ("FAIL", 3)}
    elif scenario == "shared_original_data_group":
        expected["independent_group_count"] = 1
        gates = {"independent_evidence_groups": ("FAIL", 3)}
    elif scenario in {"liver_empty_readouts", "liver_wrong_readouts"}:
        gates = {"endpoint_readout_relevance": ("FAIL", 1)}
    elif scenario == "liver_generic_readout":
        gates = {"endpoint_readout_relevance": ("PASS", 5), "endpoint_functional_readout": ("FAIL", 2)}
    elif scenario.startswith("ai_only_"):
        expected.pop("independent_group_count")
        expected["no_toxicity_sign_claim"] = True
        gates = {"usable_primary_method": ("FAIL", 0), "ai_output_availability": ("FAIL", 0)}
    elif scenario == "opposing_ai_nam_results":
        expected["toxicity_conflict"] = True
        gates = {"unresolved_conflict": ("FAIL", 2)}
    elif scenario == "conflicting_approved_sources":
        expected.update(provenance_verified=False, assertion_conflicts_present=True)
        gates = {"verified_provenance": ("FAIL", 0)}
    else:
        raise ValueError("Unknown case-study scenario: " + scenario)
    if endpoint == "exposure":
        expected["no_toxicity_sign_claim"] = True
    return {"case_id": endpoint + "__" + scenario, "endpoint": endpoint, "domain_ko": domain,
            "scenario": scenario, "scenario_ko": label, "expected_role": role,
            "expected_audit": expected, "expected_gates": gates}


def _project(spec: dict[str, Any]):
    scenario = spec["scenario"]
    project = build_demo_project(spec["endpoint"], replacement=scenario == "narrow_r5")
    if scenario in {"source_verified_r4", "narrow_r5"}:
        return project
    if scenario == "no_accepted_assertions":
        for claim in project.assertions:
            claim.review_status = "거절"
    elif scenario == "stale_expert_snapshot":
        project.assessment_input.context_of_use.question_of_interest += " 현재 가상 질문의 추가 범위."
        return project  # Deliberately retain the previous expert snapshot.
    elif scenario == "nam_only_invalid_control":
        project.assessment_input.ai_model.use_ai = False
        _source_consistent_value(project, "nam_assay.positive_control", "실패")
    elif scenario == "compound_identity_mismatch":
        project.compound_name = "가상 다른 성분 B (의도된 식별 불일치)"
    elif scenario == "missing_active_substance_source":
        project.assertions = [claim for claim in project.assertions if claim.field_path != "product.active_substance"]
    elif scenario == "shared_original_data_group":
        project.assessment_input.review_metadata.independence_groups = {
            document.document_id: "SYNTHETIC-SHARED-ORIGINAL-DATA" for document in project.documents
        }
    elif scenario.startswith("liver_"):
        readouts = {"liver_empty_readouts": [], "liver_wrong_readouts": ["DNA damage"],
                    "liver_generic_readout": ["Cell viability / ATP"]}[scenario]
        _source_consistent_value(project, "nam_assay.endpoints", readouts)
    elif scenario.startswith("ai_only_"):
        project.assessment_input.nam_assay.use_nam = False
        value = {"ai_only_blank": "", "ai_only_unassessed": "미평가", "ai_only_unknown": "unknown"}[scenario]
        _source_consistent_value(project, "ai_model.result", value)
    elif scenario == "opposing_ai_nam_results":
        _source_consistent_value(project, "nam_assay.result", "양성")
    elif scenario == "conflicting_approved_sources":
        original = next(claim for claim in project.assertions if claim.field_path == "product.route")
        conflicting = deepcopy(original)
        conflicting.assertion_id += "-CONFLICT"
        conflicting.proposed_value = "정맥투여"
        conflicting.source_location = "가상 상충 원문 항목"
        conflicting.source_excerpt = "가상 검증 원문: product.route = 정맥투여"
        document = next(doc for doc in project.documents if doc.document_id == original.source_document_id)
        document.segments.append(SourceSegment("SEG-SYNTHETIC-ROUTE-CONFLICT", conflicting.source_location, conflicting.source_excerpt))
        document.extracted_text = "가상 소프트웨어 검증용 원문\n" + "\n".join(item.text for item in document.segments)
        raw = document.extracted_text.encode("utf-8")
        document.sha256, document.byte_size = sha256(raw).hexdigest(), len(raw)
        project.assertions.append(conflicting)
    _fresh_review(project)
    return project


def _case(spec: dict[str, Any]) -> dict[str, Any]:
    row = {**spec, "synthetic": True, "actual_role": None, "pass": False,
           "audit": {}, "gate_checks": [], "failing_gates": [], "check_failures": []}
    try:
        project = _project(spec)
        result = assess_project(project)
        audit = result.audit
        missing = audit.get("missing_source_fields", [])
        row["actual_role"] = result.evidence_role
        row["audit"] = {
            "schema_conforms": result.ontology_validation.get("conforms"),
            "provenance_verified": audit.get("provenance_verified"),
            "source_coverage_complete": not missing, "missing_source_fields": missing,
            "expert_review_valid": audit.get("expert_review_valid"),
            "accepted_assertions_present": bool(audit.get("accepted_assertion_ids")),
            "accepted_assertion_count": len(audit.get("accepted_assertion_ids", [])),
            "independent_group_count": independent_group_count(project),
            "compound_identity_issue_present": bool(audit.get("compound_identity_issue")),
            "active_substance_source_missing": "product.active_substance" in missing,
            "toxicity_conflict": result.toxicity_direction == "상충",
            "assertion_conflicts_present": bool(audit.get("assertion_conflicts")),
            "assertion_conflicts": audit.get("assertion_conflicts", {}),
            "source_blockers_present": bool(audit.get("source_blockers")),
            "source_blockers": audit.get("source_blockers", {}),
            "no_toxicity_sign_claim": result.toxicity_direction not in {
                "음성 신호", "일관된 음성 신호", "양성 신호", "일관된 양성 신호"},
            "toxicity_direction": result.toxicity_direction,
            "snapshot_hash": audit.get("snapshot_hash"),
        }
        row["input_summary"] = {
            "declared_compound": project.compound_name,
            "active_substance": project.assessment_input.product.active_substance,
            "use_ai": project.assessment_input.ai_model.use_ai,
            "ai_result": project.assessment_input.ai_model.result,
            "use_nam": project.assessment_input.nam_assay.use_nam,
            "nam_positive_control": project.assessment_input.nam_assay.positive_control,
            "nam_readouts": project.assessment_input.nam_assay.endpoints,
        }
        row["sources"] = [{"document_id": doc.document_id, "sha256": doc.sha256} for doc in project.documents]
        row["failing_gates"] = [
            {key: gate[key] for key in ("rule_id", "gate", "status", "maximum_role")}
            for gate in result.rule_trace if gate["status"] in {"FAIL", "UNKNOWN"}
        ]
        gates = {gate["gate"]: gate for gate in result.rule_trace}
        for name, (status, maximum) in spec["expected_gates"].items():
            actual = gates.get(name, {})
            row["gate_checks"].append({"gate": name, "expected_status": status, "expected_maximum_role": maximum,
                                       "actual_status": actual.get("status"), "actual_maximum_role": actual.get("maximum_role"),
                                       "pass": actual.get("status") == status and actual.get("maximum_role") == maximum})
        for name, expected in {"actual_role": spec["expected_role"], **spec["expected_audit"]}.items():
            actual = row["actual_role"] if name == "actual_role" else row["audit"].get(name)
            if actual != expected:
                row["check_failures"].append({"check": name, "expected": expected, "actual": actual})
        row["pass"] = not row["check_failures"] and all(check["pass"] for check in row["gate_checks"])
    except Exception as exc:
        row["error"] = f"{type(exc).__name__}: {exc}"
    return row


def _markdown(report: dict[str, Any]) -> str:
    def yes(value):
        return "예" if value is True else "아니오" if value is False else "미확인"

    lines = ["# 가상 케이스 스터디 계산 결과", "", SCOPE, "",
             f"- 실행 UTC: {report['generated_at_utc']}", f"- 앱 버전: {report['software_version']}",
             f"- 규칙: {report['rule_set_version']}", f"- 온톨로지: {report['ontology_version']}",
             f"- 결과: {report['passed']} / {report['total']}건 기대 동작 일치, {report['failed']}건 불일치", "",
             "아래 PASS는 예상 역할뿐 아니라 지정한 Gate 상태·상한과 감사 조건이 모두 일치했다는 뜻입니다. "
             "미통과·미확인 Gate는 해당 가상 시나리오의 의도된 사용 상한일 수 있으며, 그 자체가 소프트웨어 결함은 아닙니다.", "",
             "NAM 대조군 실패 사례는 AI를 비활성화해 유효한 주 평가방법이 없는 상황을 분리했습니다. "
             "유효한 AI가 함께 있는 NAM 실패 사례의 기존 조건부 상한과 혼동하지 마십시오. "
             "PK·TK의 역할은 노출 자료의 사용범위이며 독성 음성을 뜻하지 않습니다.", "",
             "재실행: `python scripts/run_case_studies.py --output-dir docs/validation`", "",
             "| 가상 영역 | 가상 시나리오 | 기대 | 실제 | 결과 | 구조 | 원문 | 원문 범위 | 독립 집단 | 검토 snapshot | 미통과·미확인 Gate / 상한 |",
             "|---|---|---:|---:|---|---|---|---|---:|---|---|"]
    for row in report["cases"]:
        audit = row["audit"]
        gates = "; ".join(f"{gate['rule_id']}:{gate['gate']} {gate['status']}≤R{gate['maximum_role']}"
                          for gate in row["failing_gates"]) or "없음"
        actual = "오류" if row["actual_role"] is None else "R" + str(row["actual_role"])
        lines.append(f"| {row['domain_ko']} | {row['scenario_ko']} | R{row['expected_role']} | {actual} | "
                     f"{'PASS' if row['pass'] else 'FAIL'} | {yes(audit.get('schema_conforms'))} | "
                     f"{yes(audit.get('provenance_verified'))} | {yes(audit.get('source_coverage_complete'))} | "
                     f"{audit.get('independent_group_count', '미확인')} | {yes(audit.get('expert_review_valid'))} | {gates} |")
    failures = [row for row in report["cases"] if not row["pass"]]
    if failures:
        lines += ["", "## 기대 동작 불일치", ""]
        for row in failures:
            details = {key: row[key] for key in ("error", "check_failures", "gate_checks") if key in row}
            lines += [f"- `{row['case_id']}`: `{json.dumps(details, ensure_ascii=False)}`"]
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "validation_reports" / "case_studies")
    args = parser.parse_args()
    specs = [_spec(profile.key, profile.ko, key, label, role)
             for profile in PROFILES for key, label, role in SCENARIOS]
    specs += [_spec("liver", "간독성", key, label, role) for key, label, role in (
        ("liver_empty_readouts", "원문 일치·readout 없음", 1),
        ("liver_wrong_readouts", "원문 일치·다른 영역 readout", 1),
        ("liver_generic_readout", "원문 일치·일반 생존성만 측정", 2),
        ("ai_only_blank", "NAM 비활성·AI 출력 빈 값", 0),
        ("ai_only_unassessed", "NAM 비활성·AI 출력 미평가", 0),
        ("ai_only_unknown", "NAM 비활성·미등록 AI 출력", 0),
        ("opposing_ai_nam_results", "AI 음성·NAM 양성의 상충", 2),
        ("conflicting_approved_sources", "동일 필드의 승인 원문값 상충", 0),
    )]
    cases = [_case(spec) for spec in specs]
    passed = sum(row["pass"] for row in cases)
    report = {"report_schema": "ntr-synthetic-case-studies-1.0", "synthetic": True, "scope_statement_ko": SCOPE,
              "generated_at_utc": datetime.now(timezone.utc).isoformat(), "software_version": __version__,
              "ontology_version": __ontology_version__, "rule_set_version": __rule_set_version__,
              "domain_policy_version": DOMAIN_POLICY_VERSION, "expected_case_count": 104,
              "total": len(cases), "passed": passed, "failed": len(cases) - passed,
              "actual_role_counts": dict(sorted(Counter(str(row["actual_role"]) for row in cases).items())), "cases": cases}
    args.output_dir.mkdir(parents=True, exist_ok=True)
    json_path, md_path = args.output_dir / "case_study_results.json", args.output_dir / "CASE_STUDY_RESULTS_KR.md"
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    md_path.write_text(_markdown(report), encoding="utf-8")
    print(f"Synthetic software case studies: {passed}/{len(cases)} PASS; {len(cases) - passed} unexpected.")
    print(f"JSON: {json_path}\nMarkdown: {md_path}")
    for row in cases:
        if not row["pass"]:
            print(f"FAIL {row['case_id']}: expected R{row['expected_role']}, actual {row['actual_role']}; {row.get('error', row['check_failures'])}")
    return 0 if len(cases) == 104 and passed == len(cases) else 1


if __name__ == "__main__":
    raise SystemExit(main())
