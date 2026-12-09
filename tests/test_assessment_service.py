from __future__ import annotations

import copy
import json
import unittest
from hashlib import sha256

from rdflib import Graph

from nora.assessment_service import (
    assess_project,
    independent_group_count,
    missing_source_fields,
    project_snapshot,
    record_expert_review,
)
from nora.assurance_demo import build_demo_project
from nora.models import ReviewMetadata
from nora.ntr_ontology import NTR, validate_review_graph
from nora.ontology import build_jsonld, build_turtle
from nora.evidence import SourceSegment
from nora.projects import ProjectBundle


class AssessmentServiceTests(unittest.TestCase):
    def test_source_linked_synthetic_demo_conforms_and_assigns_r4(self):
        project = build_demo_project()
        self.assertIn("가상", project.project_name)
        self.assertTrue(all("가상" in document.name for document in project.documents))
        self.assertEqual(missing_source_fields(project), [])
        self.assertEqual(independent_group_count(project), 2)
        result = assess_project(project)
        self.assertTrue(result.ontology_validation["conforms"], result.ontology_validation["issues"])
        self.assertEqual(result.evidence_role, 4, result.rule_trace)
        self.assertTrue(result.audit["expert_review_valid"])

    def test_order_does_not_change_snapshot_or_role(self):
        project = build_demo_project()
        original = project_snapshot(project)
        project.assertions.reverse()
        project.documents.reverse()
        self.assertEqual(project_snapshot(project), original)
        self.assertEqual(assess_project(project).evidence_role, 4)

    def test_duplicate_document_hashes_do_not_create_independent_groups(self):
        project = build_demo_project()
        project.documents[1].sha256 = project.documents[0].sha256
        self.assertEqual(independent_group_count(project), 1)

    def test_shared_original_data_group_is_counted_once(self):
        project = build_demo_project()
        project.assessment_input.review_metadata.independence_groups = {
            document.document_id: "SAME-ORIGINAL-DATA" for document in project.documents
        }
        self.assertEqual(independent_group_count(project), 1)
        self.assertLessEqual(assess_project(project).evidence_role, 3)

    def test_identity_only_document_does_not_add_scientific_evidence_group(self):
        project = build_demo_project()
        scientific_document, identity_document = project.documents
        assigned = {scientific_document.document_id: [], identity_document.document_id: []}
        for assertion in project.assertions:
            document = identity_document if assertion.field_path == "product.product_name" else scientific_document
            index = len(assigned[document.document_id]) + 1
            assertion.source_document_id = document.document_id
            assertion.source_document_name = document.name
            assertion.source_location = f"재구성된 가상 원문 항목 {index}"
            assigned[document.document_id].append(SourceSegment(
                f"REBUILT-{document.document_id}-{index}",
                assertion.source_location,
                assertion.source_excerpt,
            ))
        for document in project.documents:
            document.segments = assigned[document.document_id]
            document.extracted_text = "가상 소프트웨어 테스트용 원문 재구성\n" + "\n".join(s.text for s in document.segments)
            data = document.extracted_text.encode("utf-8")
            document.sha256 = sha256(data).hexdigest()
            document.byte_size = len(data)
        record_expert_review(project, "가상 검토자", "한 원자료 집단에서 나온 과학 근거의 제한 검토")
        self.assertEqual(missing_source_fields(project), [])
        self.assertEqual(len(identity_document.segments), 1)
        self.assertEqual(independent_group_count(project), 1)
        result = assess_project(project)
        self.assertTrue(result.ontology_validation["conforms"], result.ontology_validation["issues"])
        self.assertLessEqual(result.evidence_role, 3)

    def test_input_cou_and_source_changes_invalidate_expert_snapshot(self):
        for mutation in ("input", "cou", "source"):
            with self.subTest(mutation=mutation):
                project = build_demo_project()
                original = project_snapshot(project)
                if mutation == "input":
                    project.assessment_input.product.frequency += " 수정"
                elif mutation == "cou":
                    project.assessment_input.context_of_use.question_of_interest += " 추가 조건"
                else:
                    project.documents[0].extracted_text += "\n추가 원문 내용"
                self.assertNotEqual(project_snapshot(project), original)
                result = assess_project(project)
                self.assertFalse(result.audit["expert_review_valid"])
                self.assertLessEqual(result.evidence_role, 3)

    def test_external_reference_cannot_be_used_as_customer_evidence(self):
        project = build_demo_project()
        project.documents[0].source_kind = "external_reference"
        result = assess_project(project)
        self.assertEqual(result.evidence_role, 0)
        self.assertTrue(result.audit["source_blockers"])

    def test_rejected_only_project_has_no_selected_evidence(self):
        project = build_demo_project()
        for assertion in project.assertions:
            assertion.review_status = "거절"
        result = assess_project(project)
        self.assertEqual(result.evidence_role, 0)
        self.assertEqual(result.audit["accepted_assertion_ids"], [])

    def test_proposed_only_project_has_no_selected_evidence(self):
        project = build_demo_project()
        for assertion in project.assertions:
            assertion.review_status = "제안됨"
            assertion.reviewed_by = ""
            assertion.reviewed_at_utc = ""
        self.assertEqual(assess_project(project).evidence_role, 0)

    def test_one_missing_source_field_blocks_high_impact_role(self):
        project = build_demo_project()
        path = "ai_model.false_negative_rate_percent"
        project.assertions = [a for a in project.assertions if a.field_path != path]
        record_expert_review(project, "가상 검토자", "현재 가상 COU 재검토")
        self.assertIn(path, missing_source_fields(project))
        result = assess_project(project)
        self.assertLessEqual(result.evidence_role, 3)
        self.assertIn(path, result.audit["missing_source_fields"])

    def test_existing_input_values_must_match_the_selected_claim(self):
        project = build_demo_project()
        project.assessment_input.ai_model.false_negative_rate_percent = 0.5
        self.assertIn("ai_model.false_negative_rate_percent", missing_source_fields(project))
        self.assertLessEqual(assess_project(project).evidence_role, 3)

    def test_project_roundtrip_preserves_source_and_review_metadata(self):
        project = build_demo_project()
        loaded = ProjectBundle.from_dict(project.to_dict())
        self.assertEqual(project_snapshot(project), project_snapshot(loaded))
        self.assertTrue(assess_project(loaded).audit["expert_review_valid"])

    def test_legacy_project_defaults_new_metadata_without_manufacturing_review(self):
        payload = copy.deepcopy(build_demo_project().to_dict())
        payload["assessment_input"].pop("review_metadata")
        for assertion in payload["assertions"]:
            assertion.pop("reviewed_by")
            assertion.pop("reviewed_at_utc")
        loaded = ProjectBundle.from_dict(payload)
        self.assertEqual(loaded.assessment_input.review_metadata, ReviewMetadata())
        self.assertTrue(all(not item.reviewed_by and not item.reviewed_at_utc for item in loaded.assertions))
        self.assertEqual(assess_project(loaded).evidence_role, 0)

    def test_import_rejects_nulls_and_string_boolean_in_structured_input(self):
        invalid_values = [
            ("product", "product_name", None),
            ("review_metadata", "sponsor_name", None),
            ("review_metadata", "independence_groups", None),
            ("nam_assay", "endpoints", None),
            ("ai_model", "use_ai", "false"),
            ("nam_assay", "use_nam", "false"),
            ("review_metadata", "narrow_cou", "false"),
        ]
        for section, field, value in invalid_values:
            with self.subTest(field=f"{section}.{field}"):
                payload = build_demo_project().to_dict()
                payload["assessment_input"][section][field] = value
                with self.assertRaises(ValueError):
                    ProjectBundle.from_dict(payload)

    def test_mutated_dataclass_input_returns_r0_with_structured_issue(self):
        invalid_values = [
            ("product", "product_name", None),
            ("review_metadata", "sponsor_name", None),
            ("review_metadata", "independence_groups", None),
            ("nam_assay", "endpoints", None),
            ("ai_model", "use_ai", "false"),
        ]
        for section, field, value in invalid_values:
            with self.subTest(field=f"{section}.{field}"):
                project = build_demo_project()
                setattr(getattr(project.assessment_input, section), field, value)
                result = assess_project(project)
                self.assertEqual(result.evidence_role, 0)
                self.assertFalse(result.ontology_validation["conforms"])
                self.assertTrue(result.ontology_validation["issues"])

    def test_strict_demo_exports_conform_and_preserve_supported_conclusion(self):
        project = build_demo_project()
        result = assess_project(project)
        self.assertEqual(result.conclusion_state, "Supported")
        payload = build_jsonld(project.assessment_input, result, project.assertions, project.documents,
                               project.project_id, project.project_name)
        turtle = build_turtle(project.assessment_input, result, project.assertions, project.documents,
                              project.project_id, project.project_name)
        for name, data, format_name in [
            ("jsonld", json.dumps(payload, ensure_ascii=False), "json-ld"),
            ("turtle", turtle, "turtle"),
        ]:
            with self.subTest(format=name):
                graph = Graph().parse(data=data, format=format_name)
                validation = validate_review_graph(graph)
                self.assertTrue(validation["conforms"], validation["issues"])
                self.assertEqual(set(graph.objects(None, NTR.conclusionState)), {NTR.Supported})

    def test_review_record_requires_name_and_scope(self):
        project = build_demo_project()
        with self.assertRaises(ValueError):
            record_expert_review(project, "", "범위")
        with self.assertRaises(ValueError):
            record_expert_review(project, "이름", "")


if __name__ == "__main__":
    unittest.main()
