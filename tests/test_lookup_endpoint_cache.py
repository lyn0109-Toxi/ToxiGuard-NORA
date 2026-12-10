from __future__ import annotations

import unittest

from nora.assessment_service import assess_project, project_snapshot, record_expert_review
from nora.assurance_demo import build_demo_project
from nora.compound_lookup_service import apply_lookup_result, save_lookup_summary
from nora.endpoint_workspace import endpoint_result_states, remember_endpoint_result, switch_endpoint
from nora.projects import load_project_json, project_json_bytes


def synthetic_lookup(name: str) -> dict:
    """Public-reference-shaped software fixture; no external request is made."""
    return {
        "query": name, "status": "ok", "provider": "PubChem",
        "query_url": "https://pubchem.ncbi.nlm.nih.gov/compound/1983",
        "retrieved_at_utc": "2026-12-10T12:00:00+00:00",
        "identity": {"cid": 1983, "title": "Synthetic lookup fixture", "molecular_formula": "", "inchikey": "", "iupac_name": ""},
        "candidates": [], "warnings": [],
        "findings": [{
            "finding_id": "synthetic-public-liver", "endpoint_keys": ["liver"],
            "heading": "Toxicity > Hepatotoxicity", "text": "Synthetic source passage for cache validation.",
            "source_name": "Software fixture", "source_url": "https://example.org/synthetic-toxicity",
            "pubchem_url": "https://pubchem.ncbi.nlm.nih.gov/compound/1983#section=Toxicity", "reference_number": 1,
        }],
    }


class LookupEndpointCacheTests(unittest.TestCase):
    def reviewed_lookup_project(self):
        project = build_demo_project()
        self.assertEqual(assess_project(project).evidence_role, 4)
        apply_lookup_result(project, synthetic_lookup(project.compound_name))
        record_expert_review(project, "Synthetic software reviewer", "Review current lookup and synthetic evidence")
        result = assess_project(project)
        self.assertEqual(result.evidence_role, 4)
        remember_endpoint_result(project, result)
        return project

    def test_fresh_reviewed_lookup_retains_r4_in_revalidated_endpoint_cache(self):
        project = self.reviewed_lookup_project()
        self.assertEqual(endpoint_result_states(project)["liver"], {"role": 4, "stale": False})
        restored = load_project_json(project_json_bytes(project))
        self.assertEqual(project_snapshot(restored), project_snapshot(project))
        self.assertEqual(endpoint_result_states(restored)["liver"], {"role": 4, "stale": False})
        # Repeated reads use the same complete scientific content in the cache.
        self.assertEqual(endpoint_result_states(restored)["liver"], {"role": 4, "stale": False})

    def test_edited_lookup_invalidates_saved_endpoint_and_new_review_restores_r4(self):
        project = self.reviewed_lookup_project()
        switch_endpoint(project, "kidney")
        self.assertEqual(endpoint_result_states(project)["liver"], {"role": 4, "stale": False})
        old_snapshot = project_snapshot(project)
        save_lookup_summary(project, "liver", "Amended synthetic interpretation requiring renewed review.")
        self.assertNotEqual(project_snapshot(project), old_snapshot)
        self.assertEqual(endpoint_result_states(project)["liver"], {"role": None, "stale": True})
        switch_endpoint(project, "liver")
        self.assertEqual(assess_project(project).evidence_role, 3)
        record_expert_review(project, "Synthetic software reviewer", "Review amended interpretation and synthetic evidence")
        result = assess_project(project)
        self.assertEqual(result.evidence_role, 4)
        remember_endpoint_result(project, result)
        self.assertEqual(endpoint_result_states(project)["liver"], {"role": 4, "stale": False})


if __name__ == "__main__":
    unittest.main()
