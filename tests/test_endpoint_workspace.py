from __future__ import annotations

import copy
import tempfile
import unittest
from pathlib import Path

from rdflib import RDF, URIRef

from nora.assessment_service import assess_project, project_snapshot
from nora.assurance_demo import build_demo_project
from nora.endpoint_workspace import endpoint_result_states, remember_endpoint_result, switch_endpoint
from nora.ntr_ontology import NTR, SKOS, build_review_graph, validate_review_graph
from nora.projects import ProjectBundle, ProjectStore, load_project_json, project_json_bytes


class EndpointWorkspaceTests(unittest.TestCase):
    def test_switch_preserves_liver_but_creates_unmeasured_kidney(self):
        p = build_demo_project()
        before = project_snapshot(p)
        remember_endpoint_result(p, assess_project(p))
        switch_endpoint(p, "kidney")
        self.assertEqual(p.assessment_input.context_of_use.target_endpoint, "신독성")
        self.assertEqual(p.assessment_input.nam_assay.assessed_endpoint, "신독성")
        self.assertEqual(p.assessment_input.nam_assay.result, "미측정")
        self.assertEqual(p.assessment_input.nam_assay.cell_types, [])
        self.assertFalse(p.assessment_input.supporting_evidence.expert_reviewed)
        self.assertFalse(any(a.field_path.startswith(("ai_model.", "nam_assay.")) for a in p.assertions))
        self.assertIsNone(p.last_result)
        self.assertEqual(assess_project(p).evidence_role, 0)
        switch_endpoint(p, "liver")
        self.assertEqual(project_snapshot(p), before)
        states = endpoint_result_states(p)
        self.assertEqual(states["liver"]["role"], 4)
        self.assertIsNone(states["kidney"]["role"])

    def test_review_of_another_endpoint_does_not_authorize_high_impact_use(self):
        p = build_demo_project()
        old_review = p.assessment_input.review_metadata.expert_review_snapshot
        switch_endpoint(p, "cardiac")
        self.assertNotEqual(p.assessment_input.review_metadata.expert_review_snapshot, old_review)
        self.assertEqual(p.endpoint_workspaces["liver"]["assessment_input"]["review_metadata"]["expert_review_snapshot"], old_review)

    def test_endpoint_inputs_assertions_and_results_round_trip_json_and_sqlite(self):
        p = build_demo_project()
        remember_endpoint_result(p, assess_project(p))
        switch_endpoint(p, "neural")
        p.assessment_input.context_of_use.question_of_interest = "A distinct neural question"
        remember_endpoint_result(p, assess_project(p))
        reloaded = load_project_json(project_json_bytes(p))
        self.assertEqual(reloaded.endpoint_workspaces, p.endpoint_workspaces)
        with tempfile.TemporaryDirectory() as directory:
            store = ProjectStore(Path(directory) / "test.db")
            store.save(reloaded)
            recovered = store.load(reloaded.project_id)
        self.assertEqual(recovered.endpoint_workspaces, p.endpoint_workspaces)
        switch_endpoint(recovered, "liver")
        self.assertEqual(assess_project(recovered).evidence_role, 4)
        switch_endpoint(recovered, "neural")
        self.assertEqual(recovered.assessment_input.context_of_use.question_of_interest, "A distinct neural question")

    def test_source_change_invalidates_cached_roles_in_inactive_workspaces(self):
        p = build_demo_project()
        remember_endpoint_result(p, assess_project(p))
        switch_endpoint(p, "respiratory")
        p.documents[0].source_kind = "external_reference"
        states = endpoint_result_states(p)
        self.assertTrue(states["liver"]["stale"])
        self.assertIsNone(states["liver"]["role"])

    def test_imported_role_is_recalculated_instead_of_trusted(self):
        p = build_demo_project()
        remember_endpoint_result(p, assess_project(p))
        p.last_result["evidence_role"] = 5
        p.last_result["evidence_role_code"] = "R5"
        reloaded = ProjectBundle.from_dict(p.to_dict())
        self.assertEqual(endpoint_result_states(reloaded)["liver"]["role"], 4)

    def test_unknown_workspace_is_rejected_without_mutating_project(self):
        p = build_demo_project()
        before = copy.deepcopy(p.to_dict())
        with self.assertRaises(ValueError):
            switch_endpoint(p, "unvalidated mystery")
        self.assertEqual(p.to_dict(), before)

    def test_mislabelled_import_and_switch_are_rejected(self):
        p = build_demo_project()
        remember_endpoint_result(p, assess_project(p))
        p.endpoint_workspaces["kidney"] = copy.deepcopy(p.endpoint_workspaces["liver"])
        before = copy.deepcopy(p.to_dict())
        with self.assertRaises(ValueError):
            ProjectBundle.from_dict(p.to_dict())
        with self.assertRaises(ValueError):
            switch_endpoint(p, "kidney")
        self.assertEqual(p.to_dict(), before)

    def test_graph_preserves_actual_nam_endpoint_instead_of_relabelling(self):
        p = build_demo_project()
        p.assessment_input.context_of_use.target_endpoint = "신독성"
        graph = build_review_graph(p.assessment_input)
        observation = next(node for node in graph.subjects(RDF.type, NTR.Observation)
                           if "nam-overall-observation" in str(node))
        endpoint = graph.value(observation, NTR.endpoint)
        self.assertEqual(str(graph.value(endpoint, SKOS.prefLabel)), "초기 간독성")
        self.assertEqual(assess_project(p).evidence_role, 0)

    def test_shacl_rejects_profile_context_mismatch(self):
        p = build_demo_project()
        graph = build_review_graph(p.assessment_input, assertions=p.assertions, documents=p.documents)
        case = next(graph.subjects(RDF.type, NTR.ReviewCase))
        graph.set((case, NTR.endpointProfile, URIRef(str(NTR) + "endpoint/kidney")))
        self.assertFalse(validate_review_graph(graph)["conforms"])

    def test_quantitative_exposure_is_exported_without_negative_toxicity_or_values(self):
        p = build_demo_project("exposure")
        graph = build_review_graph(p.assessment_input, assertions=p.assertions, documents=p.documents)
        observation = next(node for node in graph.subjects(RDF.type, NTR.Observation)
                           if "nam-overall-observation" in str(node))
        self.assertEqual(graph.value(observation, NTR.observationState), NTR.QuantitativeExposureReported)
        self.assertIsNone(graph.value(observation, NTR.observationValue))
        self.assertTrue(validate_review_graph(graph)["conforms"])


if __name__ == "__main__":
    unittest.main()
