from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path
import unittest

from nora.cases import concordant_case, gp_l_ct_case
from nora.engine import evaluate
from nora.models import ReviewMetadata
from nora.role_policy import TRACE_STATUSES


def assured_case():
    case = concordant_case()
    case.review_metadata = ReviewMetadata(
        sponsor_name="Synthetic sponsor", product_version="formulation-v1", test_article_batch="batch-001",
        population="Adults in the planned study", nam_method_id="liver-spheroid", nam_method_version="1.0",
        nam_protocol_id="protocol-001", nam_protocol_version="1.0", nam_exposure_duration="28 days",
        nam_exposure_schedule="Daily", nam_exposure_route="Culture-medium dosing",
        nam_external_validation=True, nam_false_negative_characterized=True,
        expert_reviewer="Synthetic reviewer", expert_reviewed_at="2026-12-09T14:00:00Z",
        expert_review_scope="Defined early hepatotoxicity question", expert_review_snapshot="snapshot-v1",
        independence_groups={"document-ai": "dataset-A", "document-nam": "experiment-B"},
    )
    return case


def assurance():
    return {
        "schema_conforms": True, "schema_issues": [], "provenance_verified": True,
        "accepted_assertion_count": 2, "independent_group_count": 2,
        "snapshot_hash": "snapshot-v1", "expert_review_valid": True,
        "high_impact_coverage_complete": True, "missing_source_fields": [],
    }


class StrictRolePolicyTests(unittest.TestCase):
    def test_all_six_role_boundaries(self):
        case = assured_case()
        bad_schema = assurance() | {"schema_conforms": False}
        self.assertEqual(evaluate(case, assurance=bad_schema).evidence_role, 0)
        hypothesis = gp_l_ct_case()
        hypothesis.review_metadata = deepcopy(case.review_metadata)
        self.assertEqual(evaluate(hypothesis, assurance=assurance()).evidence_role, 1)
        screening = deepcopy(case)
        screening.nam_assay.measured_exposure = "측정 안 됨"
        self.assertEqual(evaluate(screening, assurance=assurance()).evidence_role, 2)
        supporting = evaluate(case, assurance=assurance() | {"expert_review_valid": False})
        self.assertEqual(supporting.candidate_role, 4)
        self.assertEqual(supporting.evidence_role, 3)
        self.assertEqual(evaluate(case, assurance=assurance()).evidence_role, 4)
        case.context_of_use.objective = "특정 독성시험 대체 후보 평가"
        case.review_metadata.narrow_cou = True
        case.review_metadata.replacement_target = "Specific repeated-exposure hepatocyte-injury endpoint"
        self.assertEqual(evaluate(case, assurance=assurance()).evidence_role, 5)

    def test_nam_only_replacement_does_not_require_unused_ai(self):
        case = assured_case()
        case.ai_model.use_ai = False
        case.ai_model.external_validation = "없음"
        case.ai_model.false_negative_rate_percent = None
        case.context_of_use.objective = "특정 독성시험 대체 후보 평가"
        case.review_metadata.narrow_cou = True
        case.review_metadata.replacement_target = "Named narrow endpoint"
        case.review_metadata.independence_groups = {"nam-report": "experiment-B", "human-report": "human-C"}
        result = evaluate(case, assurance=assurance())
        self.assertEqual(result.evidence_role, 5)
        self.assertEqual(result.candidate_role, 5)

    def test_invalid_nam_cannot_confirm_or_conflict_with_ai(self):
        case = assured_case()
        case.nam_assay.positive_control = "실패"
        case.nam_assay.result = "양성"
        invalid = evaluate(case, assurance=assurance())
        case.nam_assay.use_nam = False
        excluded = evaluate(case, assurance=assurance())
        self.assertEqual(invalid.scores["방법 신뢰성"], excluded.scores["방법 신뢰성"])
        self.assertEqual(invalid.scores["근거 일치성"], excluded.scores["근거 일치성"])
        self.assertEqual(invalid.evidence_stream_count, excluded.evidence_stream_count)
        self.assertEqual(invalid.toxicity_direction, excluded.toxicity_direction)
        self.assertNotEqual(invalid.toxicity_direction, "상충")
        self.assertLessEqual(invalid.evidence_role, 3)
        self.assertIn("ET-G011", {gap.code for gap in invalid.data_gaps})

    def test_invalid_nam_without_ai_is_not_usable_evidence(self):
        case = assured_case()
        case.ai_model.use_ai = False
        case.nam_assay.protocol_completeness = "부분적"
        self.assertEqual(evaluate(case, assurance=assurance()).evidence_role, 0)

    def test_duplicate_groups_cannot_count_as_independent(self):
        case = assured_case()
        case.review_metadata.independence_groups = {"report-1": "same-source", "report-2": "same-source"}
        result = evaluate(case, assurance=assurance())
        self.assertEqual(result.evidence_role, 3)
        self.assertEqual(result.candidate_role, 3)
        self.assertIn("POL-INDEPENDENT_EVIDENCE_GROUPS", {gap.code for gap in result.data_gaps})

    def test_service_canonical_count_caps_renamed_groups(self):
        result = evaluate(assured_case(), assurance=assurance() | {"independent_group_count": 1})
        self.assertEqual(result.evidence_role, 3)

    def test_stale_expert_snapshot_cannot_raise_technical_ceiling(self):
        case = assured_case()
        case.review_metadata.expert_review_snapshot = "older-snapshot"
        result = evaluate(case, assurance=assurance())
        self.assertEqual(result.candidate_role, 4)
        self.assertEqual(result.evidence_role, 3)

    def test_unknown_or_unreviewed_evidence_is_r0(self):
        for change in ({}, {"provenance_verified": False}, {"accepted_assertion_count": 0}, {"provenance_verified": "true"}):
            with self.subTest(change=change):
                attestation = change if not change else assurance() | change
                self.assertEqual(evaluate(assured_case(), assurance=attestation).evidence_role, 0)

    def test_missing_source_coverage_blocks_raw_checkbox_promotion(self):
        result = evaluate(assured_case(), assurance=assurance() | {
            "high_impact_coverage_complete": False, "missing_source_fields": ["nam_assay.qivive_pbpk"],
        })
        self.assertEqual(result.candidate_role, 3)
        row = next(row for row in result.rule_trace if row["gate"] == "high_impact_source_coverage")
        self.assertIn("nam_assay.qivive_pbpk", row["reason"])

    def test_identity_unknown_cannot_reach_high_impact_roles(self):
        for name in ("product_version", "test_article_batch", "nam_method_version", "nam_protocol_id", "nam_exposure_duration"):
            with self.subTest(name=name):
                case = assured_case()
                setattr(case.review_metadata, name, "")
                self.assertLessEqual(evaluate(case, assurance=assurance()).evidence_role, 3)

    def test_replacement_requires_narrow_scope_and_nam_validation(self):
        for name, value in (("narrow_cou", False), ("replacement_target", ""), ("nam_external_validation", False), ("nam_false_negative_characterized", False)):
            with self.subTest(name=name):
                case = assured_case()
                case.context_of_use.objective = "특정 독성시험 대체 후보 평가"
                case.review_metadata.narrow_cou = True
                case.review_metadata.replacement_target = "Named narrow endpoint"
                setattr(case.review_metadata, name, value)
                self.assertEqual(evaluate(case, assurance=assurance()).evidence_role, 4)

    def test_nan_infinity_types_and_ranges_fail_before_diagnostics(self):
        for name, value in (("sensitivity_percent", float("nan")), ("specificity_percent", float("inf")),
                            ("false_negative_rate_percent", -1), ("sensitivity_percent", 101),
                            ("auroc", 1.2), ("brier_score", -0.1), ("training_sample_size", 1.5),
                            ("probability_percent", True), ("decision_threshold", "0.5"),
                            ("sensitivity_percent", 10 ** 400)):
            with self.subTest(name=name, value=value):
                case = assured_case()
                setattr(case.ai_model, name, value)
                result = evaluate(case, assurance=assurance())
                self.assertEqual(result.evidence_role, 0)
                self.assertEqual(result.rule_trace[0]["gate"], "numeric_input_integrity")
        for count in (-1, True, "2", 2.1):
            self.assertEqual(evaluate(assured_case(), assurance=assurance() | {"independent_group_count": count}).evidence_role, 0)

    def test_repeat_gap_and_positive_signals_cannot_reach_reduction(self):
        case = assured_case()
        case.nam_assay.exposure_design = "단회/급성 노출"
        self.assertLessEqual(evaluate(case, assurance=assurance()).evidence_role, 2)
        case = assured_case()
        case.ai_model.result = "양성 / 위험 신호"
        case.nam_assay.result = "양성"
        self.assertLessEqual(evaluate(case, assurance=assurance()).evidence_role, 3)

    def test_nam_only_indeterminate_result_does_not_promote(self):
        case = assured_case()
        case.ai_model.use_ai = False
        case.nam_assay.result = "경계 / 불확실"
        result = evaluate(case, assurance=assurance())
        self.assertLessEqual(result.evidence_role, 3)
        row = next(row for row in result.rule_trace if row["gate"] == "determinate_result")
        self.assertEqual(row["status"], "UNKNOWN")

    def test_trace_is_catalogued_structured_and_deterministic(self):
        case = assured_case()
        result = evaluate(case, assurance=assurance())
        ids = {row["rule_id"] for row in json.loads((Path(__file__).resolve().parents[1] / "data/rule_catalog.json").read_text())}
        for row in result.rule_trace:
            self.assertEqual(set(row), {"rule_id", "gate", "status", "maximum_role", "reason"})
            self.assertIn(row["rule_id"], ids)
            self.assertIn(row["status"], TRACE_STATUSES)
            self.assertIn(row["maximum_role"], range(6))
        self.assertEqual(result.rule_trace, evaluate(case, assurance=assurance()).rule_trace)
        self.assertFalse(result.audit["legacy_attestation_mode"])
        self.assertTrue(evaluate(case).audit["legacy_attestation_mode"])
        self.assertEqual(result.to_dict()["candidate_role"], result.candidate_role)


if __name__ == "__main__":
    unittest.main()
