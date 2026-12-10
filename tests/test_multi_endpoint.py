from __future__ import annotations

from copy import deepcopy
import tempfile
import unittest

from nora.assessment_service import assess_project, missing_source_fields, record_expert_review
from nora.assurance_demo import build_demo_project
from nora.endpoint_profiles import ENDPOINT_OPTIONS, PROFILES, profile_for_endpoint
from nora.endpoint_workspace import endpoint_result_states, remember_endpoint_result, switch_endpoint
from nora.projects import ProjectStore, load_project_json, project_json_bytes
from nora.role_policy import apply_role_policy


def _paired_workspaces():
    """Two genuinely separate fictional source sets under one project identity."""
    project = build_demo_project("liver")
    kidney = build_demo_project("kidney")
    project.documents.extend(deepcopy(kidney.documents))
    record_expert_review(project, "가상 간독성 검토자", "공유 문서 집합에서의 간독성 COU")
    remember_endpoint_result(project, assess_project(project))
    switch_endpoint(project, "kidney", updated_input=kidney.assessment_input)
    project.assertions = deepcopy(kidney.assertions)
    record_expert_review(project, "가상 신독성 검토자", "같은 프로젝트의 별도 신독성 COU")
    remember_endpoint_result(project, assess_project(project))
    return project


class MultiEndpointTests(unittest.TestCase):
    def test_each_domain_condition_independently_limits_its_required_role(self):
        for profile in PROFILES:
            project = build_demo_project(profile.key, replacement=True)
            inp = project.assessment_input
            for missing in profile.criteria:
                with self.subTest(endpoint=profile.key, missing=missing.key):
                    decision = apply_role_policy(
                        inp, diagnostics={name: 4.0 for name in ("method", "applicability", "human", "exposure", "concordance")},
                        domain_status="In-domain", conflict=False, stream_count=2, critical_gap_count=0,
                        ai_profile={name: 4.0 for name in ("개별 예측 신뢰성", "Lifecycle·Governance", "Endpoint·Ground Truth 적절성", "예측성능 적절성", "Calibration 적절성", "데이터 신뢰성")},
                        toxicity_direction="일관된 음성 신호",
                        assurance={"schema_conforms": True, "provenance_verified": True,
                                   "accepted_assertion_count": 10, "independent_group_count": 2,
                                   "snapshot_hash": inp.review_metadata.expert_review_snapshot,
                                   "expert_review_valid": True, "high_impact_coverage_complete": True,
                                   "missing_source_fields": [],
                                   "verified_endpoint_criteria": [c.key for c in profile.criteria if c.key != missing.key]},
                    )
                    self.assertEqual(decision.assigned_role, missing.required_role - 1)

    def test_registered_profiles_resolve_explicit_labels_and_block_unknowns(self):
        self.assertEqual(len(PROFILES), 12)
        self.assertEqual(len(set(ENDPOINT_OPTIONS)), 12)
        keys = [criterion.key for profile in PROFILES for criterion in profile.criteria]
        self.assertEqual(len(keys), len(set(keys)))
        for profile in PROFILES:
            with self.subTest(endpoint=profile.key):
                for value in (profile.key, profile.endpoint, profile.ko, profile.en):
                    self.assertIs(profile_for_endpoint(value), profile)
        self.assertIsNone(profile_for_endpoint("미등록 독성 endpoint"))
        with self.assertRaises(ValueError):
            build_demo_project("미등록 독성 endpoint")

    def test_all_twelve_domains_reach_source_verified_r4_and_narrow_r5(self):
        project_ids = set()
        for profile in PROFILES:
            for replacement in (False, True):
                with self.subTest(endpoint=profile.key, replacement=replacement):
                    project = build_demo_project(profile.key, replacement=replacement)
                    self.assertNotIn(project.project_id, project_ids)
                    project_ids.add(project.project_id)
                    result = assess_project(project)
                    self.assertEqual(missing_source_fields(project), [])
                    self.assertTrue(result.ontology_validation["conforms"], result.ontology_validation["issues"])
                    self.assertTrue(result.audit["expert_review_valid"])
                    self.assertEqual(result.evidence_stream_count, 2)
                    self.assertEqual(result.evidence_role, 5 if replacement else 4, result.rule_trace)
                    self.assertEqual(result.audit["verified_endpoint_criteria"], sorted(c.key for c in profile.criteria))

    def test_manual_domain_criteria_without_approved_source_are_at_most_r2(self):
        for profile in PROFILES:
            if not profile.criteria:
                continue
            with self.subTest(endpoint=profile.key):
                project = build_demo_project(profile.key)
                project.assertions = [a for a in project.assertions if a.field_path != "review_metadata.endpoint_criteria"]
                record_expert_review(project, "가상 검토자", "원문 조건이 빠진 현재 COU 검토")
                result = assess_project(project)
                self.assertEqual(result.audit["verified_endpoint_criteria"], [])
                self.assertEqual(result.evidence_role, 2, result.rule_trace)
                domain_rows = [row for row in result.rule_trace if row["gate"].startswith("endpoint_criterion_")]
                self.assertTrue(domain_rows)
                self.assertTrue(all(row["status"] == "UNKNOWN" for row in domain_rows))

    def test_other_domains_do_not_inherit_liver_model_and_readouts(self):
        liver = build_demo_project().assessment_input.nam_assay
        for profile in PROFILES:
            if profile.key == "liver":
                continue
            with self.subTest(endpoint=profile.key):
                project = build_demo_project(profile.key)
                project.assessment_input.nam_assay.cell_types = list(liver.cell_types)
                project.assessment_input.nam_assay.endpoints = list(liver.endpoints)
                record_expert_review(project, "가상 검토자", "잘못된 간독성 모델 전용 검토")
                result = assess_project(project)
                self.assertLessEqual(result.evidence_role, 1)
                gates = {row["gate"]: row for row in result.rule_trace}
                self.assertTrue(any(gates[name]["status"] == "FAIL" for name in (
                    "endpoint_model_relevance", "endpoint_readout_relevance")))

    def test_unknown_or_mismatched_method_endpoint_is_r0(self):
        for mismatch in ("nam", "ai", "unknown"):
            with self.subTest(mismatch=mismatch):
                project = build_demo_project("kidney")
                if mismatch == "nam":
                    project.assessment_input.nam_assay.assessed_endpoint = "초기 간독성"
                elif mismatch == "ai":
                    project.assessment_input.ai_model.endpoint = "초기 간독성"
                else:
                    project.assessment_input.context_of_use.target_endpoint = "미등록 독성 endpoint"
                record_expert_review(project, "가상 검토자", "endpoint 불일치 상태 검토")
                result = assess_project(project)
                self.assertEqual(result.evidence_role, 0)
                if mismatch == "unknown":
                    remember_endpoint_result(project, result)
                    self.assertEqual(project.last_result["evidence_role"], 0)
                    self.assertNotIn("미등록 독성 endpoint", project.endpoint_workspaces)

    def test_expert_review_from_another_domain_cannot_authorize_r4(self):
        original = build_demo_project("liver").assessment_input.review_metadata
        for key in ("kidney", "exposure"):
            with self.subTest(endpoint=key):
                project = build_demo_project(key)
                for field in ("expert_reviewer", "expert_reviewed_at", "expert_review_scope", "expert_review_snapshot"):
                    setattr(project.assessment_input.review_metadata, field, getattr(original, field))
                result = assess_project(project)
                self.assertFalse(result.audit["expert_review_valid"])
                self.assertEqual(result.evidence_role, 3)

    def test_exposure_role_never_means_negative_toxicity_and_quantitative_ai_is_capped(self):
        project = build_demo_project("exposure", replacement=True)
        self.assertFalse(project.assessment_input.ai_model.use_ai)
        result = assess_project(project)
        self.assertEqual(result.evidence_role, 5)
        self.assertNotIn(result.toxicity_direction, {"음성 신호", "일관된 음성 신호", "일관된 양성 신호", "양성 신호"})
        project.assessment_input.ai_model.use_ai = True
        record_expert_review(project, "가상 검토자", "정량 노출예측의 검증 한계 검토")
        quantitative_ai = assess_project(project)
        self.assertLessEqual(quantitative_ai.evidence_role, 2)
        self.assertNotIn(quantitative_ai.toxicity_direction, {"음성 신호", "일관된 음성 신호"})

    def test_exposure_without_valid_primary_run_remains_r0(self):
        project = build_demo_project("exposure")
        project.assessment_input.nam_assay.positive_control = "실패"
        record_expert_review(project, "가상 검토자", "무효 실행은 독립 자료로 보완되지 않는지 검토")
        self.assertEqual(assess_project(project).evidence_role, 0)

    def test_new_workspace_starts_unassessed_and_restores_original_only_on_return(self):
        project = build_demo_project()
        remember_endpoint_result(project, assess_project(project))
        switch_endpoint(project, "kidney")
        self.assertEqual(project.assessment_input.context_of_use.target_endpoint, "신독성")
        self.assertEqual(project.assessment_input.nam_assay.assessed_endpoint, "신독성")
        self.assertEqual(project.assessment_input.nam_assay.cell_types, [])
        self.assertEqual(project.assessment_input.nam_assay.endpoints, [])
        self.assertEqual(project.assessment_input.review_metadata.endpoint_criteria, [])
        self.assertFalse(project.assessment_input.supporting_evidence.expert_reviewed)
        self.assertIsNone(project.last_result)
        self.assertEqual(assess_project(project).evidence_role, 0)
        states = endpoint_result_states(project)
        self.assertEqual(states["liver"]["role"], 4)
        self.assertIsNone(states["kidney"]["role"])
        switch_endpoint(project, "liver")
        self.assertEqual(assess_project(project).evidence_role, 4)

    def test_independent_workspaces_survive_json_and_sqlite_persistence(self):
        project = _paired_workspaces()
        expected = {"liver": 4, "kidney": 4}
        with tempfile.TemporaryDirectory(prefix="ntr-domains-") as directory:
            store = ProjectStore(f"{directory}/projects.db")
            store.save(project)
            restored = [load_project_json(project_json_bytes(project)), store.load(project.project_id)]
            for loaded in restored:
                states = endpoint_result_states(loaded)
                self.assertEqual({key: states[key]["role"] for key in expected}, expected)
                self.assertEqual(loaded.assessment_input.context_of_use.target_endpoint, "신독성")
                switch_endpoint(loaded, "liver")
                self.assertEqual(assess_project(loaded).evidence_role, 4)
                self.assertTrue(all(a.source_document_id in {d.document_id for d in loaded.documents} for a in loaded.assertions))

    def test_shared_document_change_invalidates_every_cached_endpoint_snapshot(self):
        project = _paired_workspaces()
        project.documents[0].extracted_text += "\n변경된 공유 문서 집합"
        states = endpoint_result_states(project)
        for key in ("liver", "kidney"):
            self.assertTrue(states[key]["stale"])
            self.assertIsNone(states[key]["role"])
        result = assess_project(project)
        self.assertFalse(result.audit["expert_review_valid"])
        self.assertLessEqual(result.evidence_role, 3)

    def test_input_change_stales_active_workspace_without_changing_other_inputs(self):
        project = _paired_workspaces()
        liver_input = deepcopy(project.endpoint_workspaces["liver"]["assessment_input"])
        project.assessment_input.product.frequency += " / 변경"
        states = endpoint_result_states(project)
        self.assertTrue(states["kidney"]["stale"])
        self.assertIsNone(states["kidney"]["role"])
        self.assertEqual(states["liver"]["role"], 4)
        self.assertEqual(project.endpoint_workspaces["liver"]["assessment_input"], liver_input)

    def test_imported_or_cross_domain_cached_role_cannot_fabricate_promotion(self):
        project = build_demo_project()
        remember_endpoint_result(project, assess_project(project))
        project.last_result["evidence_role"] = 5
        self.assertEqual(endpoint_result_states(project)["liver"]["role"], 4)
        project.endpoint_workspaces["kidney"] = deepcopy(project.endpoint_workspaces["liver"])
        state = endpoint_result_states(project)["kidney"]
        self.assertTrue(state["stale"])
        self.assertIsNone(state["role"])


if __name__ == "__main__":
    unittest.main()
