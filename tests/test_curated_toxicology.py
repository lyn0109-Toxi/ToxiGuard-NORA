from __future__ import annotations

from copy import deepcopy
import json
import unittest

from nora.compound_lookup import LookupRequestError, LookupResult, lookup_compound
from nora.compound_lookup_service import apply_lookup_result
from nora.compound_review import create_compound_project
from nora.curated_toxicology import (
    CURATION_VERSION, HC_SHA256, ICH_SHA256, MAX_CURATED_FINDINGS,
    curated_toxicity_findings,
)
from nora.toxicology_data import extract_toxicity_measurements
from tests.test_compound_lookup import FixtureFetch, record


def tacrolimus_fetch():
    payload = record(445643)
    payload["Record"]["RecordTitle"] = "Tacrolimus"
    return FixtureFetch(cids=[445643], toxicity=payload)


class CuratedToxicologyTests(unittest.TestCase):
    def test_registry_requires_exact_integer_cid_and_is_bounded(self):
        for cid in (1983, 445644, "445643", True, None, -1):
            self.assertEqual(curated_toxicity_findings(cid), [])
        rows = curated_toxicity_findings(445643)
        self.assertEqual(len(rows), 9)
        self.assertLessEqual(len(rows), MAX_CURATED_FINDINGS)
        self.assertEqual(len({row.finding_id for row in rows}), len(rows))
        self.assertTrue(all(row.curation_version == CURATION_VERSION for row in rows))
        self.assertEqual(rows, curated_toxicity_findings(445643))
        self.assertIsNot(rows, curated_toxicity_findings(445643))

    def test_official_table_doses_keep_individual_species_route_and_units(self):
        rows = [row for row in curated_toxicity_findings(445643) if row.evidence_type == "official_nonclinical_table"]
        self.assertEqual(len(rows), 6)
        values = extract_toxicity_measurements(rows)
        self.assertEqual(len(values), 6)
        actual = {(row.metric, row.value, row.unit, row.species, row.route, row.duration) for row in values}
        self.assertEqual(actual, {
            ("NOAEL", 0.15, "mg/kg/day", "rat", "oral (gavage)", "52 weeks"),
            ("NOAEL", 1, "mg/kg/day", "rat", "oral (gavage)", "13 weeks"),
            ("NOAEL", 1.0, "mg/kg", "rat", "oral", "GD7-17"),
            ("LOAEL", 3.2, "mg/kg", "rat", "oral", "GD7-17"),
            ("NOAEL", 0.32, "mg/kg", "rabbit", "oral", "GD6-18"),
            ("LOAEL", 1.0, "mg/kg", "rabbit", "oral", "GD6-18"),
        })
        self.assertTrue(all(row.evidence_kind == "reported" for row in values))
        self.assertTrue(all(row.context_complete for row in values))
        self.assertTrue(all(row.text.startswith("Structured transcription") for row in rows))
        self.assertEqual(sum(row.metric == "NOAEL" for row in values), 4)

    def test_table_provenance_and_form_uncertainty_remain_explicit(self):
        rows = curated_toxicity_findings(445643)
        ich = [row for row in rows if row.source_sha256 == ICH_SHA256]
        hc = [row for row in rows if row.source_sha256 == HC_SHA256]
        self.assertEqual((len(ich), len(hc)), (4, 2))
        self.assertTrue(all(row.source_url.endswith("#page=100") and "Printed page 100" in row.source_location for row in ich))
        self.assertTrue(all(row.endpoint_keys == ("reproductive",) and row.identity_scope == "parent_reference" for row in ich))
        self.assertTrue(all("104987-11-3" in row.source_form for row in ich))
        self.assertTrue(all(row.source_url.endswith("#page=64") and "Table 28" in row.source_location for row in hc))
        self.assertTrue(all(row.endpoint_keys == ("general_toxicity",) for row in hc))
        self.assertTrue(all(row.identity_scope == "active_moiety_reference_form_unspecified" for row in hc))
        self.assertTrue(all("monohydrate" in row.source_form and "not separately stated" in row.source_form for row in hc))
        # Chemical-form uncertainty is an audit/display field, not a false
        # statement that the cited source failed to establish its study NOAEL.
        self.assertTrue(all("not separately stated" not in row.study_context for row in hc))

    def test_clinical_warnings_do_not_create_nonclinical_measurements(self):
        rows = [row for row in curated_toxicity_findings(445643) if row.evidence_type == "clinical_label"]
        self.assertEqual(len(rows), 3)
        self.assertEqual({row.endpoint_keys for row in rows}, {("kidney",), ("neural",), ("immune",)})
        self.assertTrue(all(row.text.startswith("Curated paraphrase of clinical labeling:") for row in rows))
        self.assertTrue(all("2026-06-04" in row.source_location for row in rows))
        self.assertTrue(all(row.identity_scope == "clinical_active_moiety_warning" for row in rows))
        self.assertTrue(all(row.display_text_ko and row.display_text_en for row in rows))
        self.assertEqual(extract_toxicity_measurements(rows), [])

    def test_successful_lookup_appends_sources_without_replacing_pubchem(self):
        fetch = tacrolimus_fetch()
        result = lookup_compound("tacrolimus", fetch_json=fetch)
        self.assertEqual(len(fetch.urls), 3)
        self.assertEqual(result.provider, "PubChem + official reference registry")
        self.assertTrue(result.identity and result.identity.cid == 445643)
        self.assertEqual(sum(row.finding_id.startswith("CURATED-") for row in result.findings), 9)
        self.assertTrue(any(row.text == "Liver injury and renal insufficiency were reported." for row in result.findings))
        restored = LookupResult.from_dict(json.loads(json.dumps(result.to_dict(), allow_nan=False)))
        self.assertEqual(restored.to_dict(), result.to_dict())

    def test_ambiguous_wrong_or_failed_identity_never_gets_curated_sources(self):
        ambiguous = lookup_compound("ambiguous", fetch_json=FixtureFetch(cids=[445643, 1983]))
        self.assertEqual(ambiguous.status, "ambiguous")
        self.assertEqual(ambiguous.findings, [])
        wrong = lookup_compound("tacrolimus-like name", fetch_json=FixtureFetch())
        self.assertTrue(all(not row.finding_id.startswith("CURATED-") for row in wrong.findings))
        unavailable = lookup_compound("tacrolimus", fetch_json=FixtureFetch(cids=[445643], toxicity=LookupRequestError("503", 503)))
        self.assertEqual(unavailable.status, "unavailable")
        self.assertEqual(unavailable.findings, [])

    def test_registry_never_creates_or_approves_assay_inputs(self):
        project = create_compound_project("tacrolimus")
        original = deepcopy(project.assessment_input.to_dict())
        result = lookup_compound("tacrolimus", fetch_json=tacrolimus_fetch())
        apply_lookup_result(project, result)
        self.assertEqual(project.assessment_input.to_dict(), original)
        self.assertFalse(project.assertions)
        self.assertFalse(project.assessment_input.nam_assay.use_nam)
        self.assertEqual(project.documents[0].source_kind, "external_reference")


if __name__ == "__main__":
    unittest.main()
