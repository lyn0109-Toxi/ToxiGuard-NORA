from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
import unittest

from nora.compound_lookup import CompoundCandidate, LookupResult, ToxicityFinding, endpoint_tags
from nora.compound_lookup_service import apply_lookup_result, save_lookup_summary
from nora.compound_review import create_compound_project
from nora.endpoint_profiles import PROFILE_BY_KEY
from nora.evidence import DocumentRecord, SourceSegment
from nora.study_planning import build_study_plan, missing_study_context
from nora.toxicology_review import build_toxicology_review, review_findings, review_availability, preferred_review_domain


class StudyPlanningContextRegressionTests(unittest.TestCase):
    def test_reference_availability_is_not_numeric_availability(self):
        p = create_compound_project("acetaminophen")
        apply_lookup_result(p, public_result())
        review = build_toxicology_review(p)
        review["measurements"] = []
        self.assertEqual(review_availability(review)["state"], "sources_without_values")
        self.assertTrue(review_availability(review)["has_sources"])
        self.assertFalse(review_availability(review)["has_values"])
        review["findings"] = []
        review["status"] = "unavailable"
        self.assertEqual(review_availability(review)["state"], "unavailable")

    def test_tacrolimus_registry_clinical_and_source_forms_stay_separate(self):
        from nora.curated_toxicology import curated_toxicity_findings
        p = create_compound_project("tacrolimus")
        result = public_result().to_dict()
        result.update(query="tacrolimus", identity={"cid": 445643, "title": "Tacrolimus"},
                      findings=[item.to_dict() for item in curated_toxicity_findings(445643)])
        result["findings"].append({"finding_id": "HSDB-hydrate", "endpoint_keys": ["general_toxicity"],
                                   "heading": "Non-Human Toxicity Values", "text": "LD50 Rat oral 134 mg/kg /Tacrolimus hydrate/", "source_name": "HSDB", "source_url": "https://pubchem.ncbi.nlm.nih.gov/compound/445643"})
        apply_lookup_result(p, result)
        review = build_toxicology_review(p)
        self.assertEqual(preferred_review_domain(review), "kidney")
        self.assertEqual(len(review["measurements"]), 7)
        self.assertEqual(sum(row["metric"] == "NOAEL" for row in review["measurements"]), 4)
        self.assertTrue(all(row.get("evidence_type") != "clinical_label" for row in review["measurements"]))
        hc = [row for row in review["measurements"] if "Health Canada" in row["source_name"]]
        self.assertEqual(len(hc), 2)
        self.assertTrue(all(row["substance_scope"] == "source_form" for row in hc))
        self.assertTrue(all("dose basis" in row["test_substance"] for row in hc))
        self.assertFalse(p.assertions)
        self.assertFalse(p.assessment_input.nam_assay.use_nam)

    def test_upload_filename_cannot_label_a_treatment_dose(self):
        project = create_compound_project("filename-test")
        for metric in ("NOAEL", "LOAEL", "LD50", "BMDL10"):
            project.documents = [document("DOC-dose", name=f"{metric} study.pdf",
                                          text="Rats received 10 mg/kg/day orally for 28 days.")]
            self.assertEqual(build_toxicology_review(project)["measurements"], [])
        project.documents = [document("DOC-labelled", name="NOAEL study.pdf",
                                      text="Rat oral 28 days NOAEL = 10 mg/kg/day.")]
        values = build_toxicology_review(project)["measurements"]
        self.assertEqual(len(values), 1)
        self.assertEqual(values[0]["value"], 10)
        self.assertIn("NOAEL study.pdf", values[0]["source_records"][0]["heading"])

    def test_preclinical_is_not_clinical_stage(self):
        project = create_compound_project("stage-test")
        inp = project.assessment_input
        inp.product.modality = "저분자 NME"
        inp.product.route = "경구"
        inp.product.treatment_duration = "14일"
        for stage in ("Preclinical discovery", "Non-clinical development", "비임상 개발"):
            inp.context_of_use.development_stage = stage
            priorities = {item["endpoint_key"] for item in build_study_plan(inp) if item["status"] == "review_first"}
            self.assertEqual(priorities, {"exposure", "general_toxicity"})
        inp.context_of_use.development_stage = "비임상 / IND 준비"
        priorities = {item["endpoint_key"] for item in build_study_plan(inp) if item["status"] == "review_first"}
        self.assertIn("cardiac", priorities)

    def test_legacy_display_name_cannot_mix_lookup_identity(self):
        project = create_compound_project("acetaminophen")
        apply_lookup_result(project, public_result())
        project.compound_name = ""
        project.assessment_input.product.active_substance = "different-compound"
        with self.assertRaises(ValueError):
            build_toxicology_review(project)


# Small, exact passages from live PubChem PUG View responses checked 2026-12-12.
# These deliberately retain their source-specific values, rather than creating
# a representative LD50 or treating acute lethality as a NOAEL.
PUBLIC_CASES = (
    ("acetaminophen", 1983, "LD50 Rat oral 2400 mg/kg", "Hazardous Substances Data Bank (HSDB)",
     "https://pubchem.ncbi.nlm.nih.gov/source/hsdb/3001", "LD50", 2400, "mg/kg"),
    ("aspirin", 2244, "LD50 RABBIT ORAL 1800 MG/KG", "Hazardous Substances Data Bank (HSDB)",
     "https://pubchem.ncbi.nlm.nih.gov/source/hsdb/652", "LD50", 1800, "MG/KG"),
    ("carbon tetrachloride", 5943, "LC50 (rat) =  8,000 ppm/4 hr",
     "Haz-Map, Information on Hazardous Chemicals and Occupational Diseases",
     "https://pubchem.ncbi.nlm.nih.gov/compound/5943#section=Toxicity%20Data", "LC50", 8000, "ppm"),
)


def public_result(case=PUBLIC_CASES[0]):
    name, cid, text, source, url, *_ = case
    leaf = "Toxicity Data" if cid == 5943 else "Non-Human Toxicity Values"
    return LookupResult(
        query=name, status="partial", identity=CompoundCandidate(cid, name),
        findings=[ToxicityFinding(
            finding_id=f"public-{cid}", endpoint_keys=endpoint_tags(leaf, text),
            heading=f"Toxicity > Toxicity Data and Values > {leaf}", text=text,
            source_name=source, source_url=url,
            pubchem_url=f"https://pubchem.ncbi.nlm.nih.gov/compound/{cid}#section=Toxicity",
        )],
        warnings=["ToxValDB Effect Level table rows were not retrieved."],
        retrieved_at_utc="2026-12-12T12:00:00+00:00",
    )


def document(identifier, name="Customer report.pdf", *, kind="customer_evidence", segments=(), text=""):
    content = text or "\n".join(segment.text for segment in segments)
    raw = content.encode()
    return DocumentRecord(
        document_id=identifier, name=name, media_type="application/pdf", extension=".pdf",
        sha256=sha256(raw).hexdigest(), byte_size=len(raw), extracted_text=content,
        segments=list(segments), source_kind=kind,
    )


def complete_context(project, modality="Small molecule", route="Oral", stage="First-in-human clinical trial"):
    inp = project.assessment_input
    inp.product.modality = modality
    inp.product.route = route
    inp.product.treatment_duration = "28 days"
    inp.context_of_use.development_stage = stage
    return inp


class ToxicologyReviewTests(unittest.TestCase):
    def test_live_source_cases_remain_study_specific_and_project_bound(self):
        projects = []
        for case in PUBLIC_CASES:
            with self.subTest(compound=case[0]):
                name, cid, text, source, url, metric, value, unit = case
                project = create_compound_project(name)
                apply_lookup_result(project, public_result(case))
                review = build_toxicology_review(project)
                self.assertEqual(review["compound_name"], name)
                self.assertEqual(review["identity"]["cid"], cid)
                self.assertEqual(len(review["findings"]), 1)  # Generated LOOKUP document is not counted twice.
                self.assertEqual(len(review["measurements"]), 1)
                measurement = review["measurements"][0]
                self.assertEqual((measurement["metric"], measurement["value"]), (metric, value))
                self.assertEqual(measurement["unit"].lower(), unit.lower())
                self.assertEqual(measurement["source_excerpt"], text)
                self.assertEqual(measurement["source_name"], source)
                self.assertEqual(measurement["source_url"], url)
                self.assertFalse(any(m["metric"] == "NOAEL" for m in review["measurements"]))
                self.assertEqual(review["findings"][0]["source_kind"], "public_reference")
                self.assertIn("not retrieved", " ".join(review["warnings"]))
                projects.append(project)
        for project, case in zip(projects, PUBLIC_CASES):
            self.assertEqual(build_toxicology_review(project)["identity"]["cid"], case[1])
        fresh = build_toxicology_review(create_compound_project("New compound"))
        self.assertEqual(fresh["identity"], {})
        self.assertEqual(fresh["measurements"], [])
        self.assertEqual(fresh["status"], "not_searched")

    def test_build_is_read_only_and_editable_notes_are_not_numeric_sources(self):
        project = create_compound_project("acetaminophen")
        apply_lookup_result(project, public_result())
        save_lookup_summary(project, "general_toxicity", "NOAEL 999 mg/kg/day in rat orally for 90 days.")
        project.last_result = {"evidence_role_code": "R0", "fixture": True}
        before = deepcopy(project.to_dict())
        review = build_toxicology_review(project)
        self.assertEqual(project.to_dict(), before)
        self.assertEqual([m["metric"] for m in review["measurements"]], ["LD50"])
        self.assertFalse(any("999" in f["text"] for f in review["findings"]))
        self.assertTrue(all(f["direction"] == "uncertain" for f in review["findings"]))
        review["findings"][0]["text"] = "Changed returned view"
        review["identity"]["cid"] = 999
        review["warnings"].append("Changed returned warning")
        self.assertEqual(project.to_dict(), before)

    def test_customer_segments_retain_provenance_and_are_not_duplicated_by_whole_text(self):
        project = create_compound_project("Unpublished candidate")
        # Synthetic values validate software behavior; they are not clinical or
        # regulatory evidence for an actual compound.
        noael = SourceSegment("SEG-NOAEL", "PDF page 12", "NOAEL 25 mg/kg/day in rat, oral, 28 days.")
        acute = SourceSegment("SEG-LD50", "PDF page 18", "LD50 >2000 mg/kg in rat, oral, single dose.")
        uploaded = document("DOC-CUSTOMER-1", segments=(noael, acute))
        project.documents.append(uploaded)
        review = build_toxicology_review(project)
        self.assertEqual(len(review["findings"]), 2)
        self.assertEqual(len(review["measurements"]), 2)
        measurement = next(m for m in review["measurements"] if m["metric"] == "NOAEL")
        self.assertEqual(measurement["value"], 25)
        self.assertEqual((measurement["species"], measurement["route"], measurement["duration"]), ("rat", "oral", "28 days"))
        self.assertTrue(measurement["context_complete"])
        self.assertEqual(measurement["source_excerpt"], noael.text)
        sources = {f["finding_id"]: f for f in review["findings"]}
        linked = sources[measurement["source_finding_ids"][0]]
        self.assertEqual(linked["document_id"], uploaded.document_id)
        self.assertEqual(linked["source_location"], noael.location)
        self.assertEqual(linked["source_name"], uploaded.name)
        self.assertEqual(linked["source_kind"], "customer_evidence")

    def test_public_context_metadata_survives_generated_original_and_review(self):
        project = create_compound_project("Unpublished candidate")
        result = public_result().to_dict()
        result["query"] = project.compound_name
        result["findings"][0].update({
            "text": "50 mg/kg/day", "value_name": "NOAEL", "heading": "Effect Level",
            "study_context": "Rat, oral, 28 days.", "source_name": "Source report for parser validation",
        })
        apply_lookup_result(project, result)
        self.assertIn("Value label: NOAEL", project.documents[0].extracted_text)
        self.assertIn("Same-information context: Rat, oral, 28 days.", project.documents[0].extracted_text)
        review = build_toxicology_review(project)
        self.assertEqual(len(review["measurements"]), 1)
        measurement = review["measurements"][0]
        self.assertEqual(measurement["metric"], "NOAEL")
        self.assertEqual(measurement["source_context"], "Rat, oral, 28 days.")
        self.assertEqual((measurement["species"], measurement["route"], measurement["duration"]), ("rat", "oral", "28 days"))
        self.assertEqual(measurement["source_finding_ids"], ["public-1983"])

    def test_scenario_unclassified_and_generated_documents_are_excluded(self):
        project = create_compound_project("Candidate")
        text = "NOAEL 75 mg/kg/day in rat, oral, 28 days."
        for identifier, kind in (
            ("DOC-SCENARIO", "scenario"), ("DOC-UNKNOWN", "unclassified"),
            ("LOOKUP-DUPLICATE", "external_reference"),
        ):
            project.documents.append(document(identifier, kind=kind, text=text))
        project.documents.append(document("DOC-REFERENCE", kind="external_reference", text="LD50 500 mg/kg in mouse, oral."))
        self.assertEqual(len(review_findings(project)), 1)
        review = build_toxicology_review(project)
        self.assertEqual([m["metric"] for m in review["measurements"]], ["LD50"])
        self.assertEqual(review["findings"][0]["document_id"], "DOC-REFERENCE")
        self.assertEqual(review["findings"][0]["source_location"], "document")

    def test_document_identity_keeps_distinct_upload_provenance(self):
        project = create_compound_project("Candidate")
        segment = SourceSegment("SEG-SAME", "PDF page 1", "NOAEL 15 mg/kg/day in rat, oral, 28 days.")
        project.documents = [document("DOC-A", segments=(segment,)), document("DOC-B", segments=(deepcopy(segment),))]
        findings = review_findings(project)
        self.assertEqual(len({f["finding_id"] for f in findings}), 2)
        self.assertEqual({f["document_id"] for f in findings}, {"DOC-A", "DOC-B"})
        review = build_toxicology_review(project)
        source_ids = {identifier for m in review["measurements"] for identifier in m["source_finding_ids"]}
        self.assertEqual(source_ids, {f["finding_id"] for f in findings})

    def test_failed_refresh_shows_retained_sources_and_latest_failure_warning(self):
        project = create_compound_project("acetaminophen")
        apply_lookup_result(project, public_result())
        failed = public_result().to_dict()
        failed.update(status="unavailable", identity=None, findings=[], warnings=["Source request timed out."])
        apply_lookup_result(project, failed)
        review = build_toxicology_review(project)
        self.assertEqual(review["identity"]["cid"], 1983)
        self.assertEqual([m["metric"] for m in review["measurements"]], ["LD50"])
        self.assertEqual(review["status"], "unavailable")
        self.assertEqual(review["warnings"], ["Source request timed out."])


class StudyPlanningTests(unittest.TestCase):
    def test_all_twelve_domains_wait_for_missing_development_context(self):
        project = create_compound_project("Candidate")
        before = deepcopy(project.assessment_input.to_dict())
        plan = build_study_plan(project.assessment_input, [{"endpoint_keys": ["liver"]}])
        self.assertEqual(len(plan), 12)
        self.assertEqual({item["endpoint_key"] for item in plan}, set(PROFILE_BY_KEY))
        self.assertTrue(all(item["status"] == "context_needed" for item in plan))
        self.assertTrue(all(set(item["missing_context"]) == {"modality", "route", "stage", "duration"} for item in plan))
        self.assertEqual(project.assessment_input.to_dict(), before)

    def test_small_molecule_and_antibody_plans_are_conditional_not_test_mandates(self):
        project = create_compound_project("Candidate")
        inp = complete_context(project)
        self.assertEqual(missing_study_context(inp), [])
        small = {item["endpoint_key"]: item for item in build_study_plan(inp)}
        for key in ("general_toxicity", "exposure", "cardiac", "neural", "respiratory", "genetic"):
            self.assertEqual(small[key]["status"], "review_first")
        inp.product.modality = "Monoclonal antibody (mAb)"
        antibody = {item["endpoint_key"]: item for item in build_study_plan(inp)}
        self.assertEqual(antibody["immune"]["status"], "review_first")
        self.assertEqual(antibody["genetic"]["status"], "data_review")
        self.assertEqual(antibody["cardiac"]["status"], "data_review")
        for item in [*small.values(), *antibody.values()]:
            self.assertTrue(item["draft"])
            self.assertIn(item["status"], {"review_first", "data_review"})
            self.assertTrue(all(url.startswith("https://www.fda.gov/") for url in item["reference_urls"]))
            self.assertNotIn("mandatory", item)
            self.assertNotIn("waiver", item)
        self.assertTrue(all("target and species relevance" in item["reason_en"] for item in antibody.values()))

    def test_route_and_missing_context_drive_proposals_without_hazard_inference(self):
        project = create_compound_project("Candidate")
        inp = complete_context(project, route="Topical dermal")
        plan = {item["endpoint_key"]: item for item in build_study_plan(inp, [{"endpoint_keys": ["liver"]}])}
        self.assertEqual(plan["local_tolerance"]["status"], "review_first")
        self.assertEqual(plan["liver"]["status"], "data_review")
        self.assertIn("1 linked evidence statement", plan["liver"]["reason_en"])
        inp.product.treatment_duration = "unknown"
        self.assertTrue(all(item["status"] == "context_needed" for item in build_study_plan(inp)))


if __name__ == "__main__":
    unittest.main()
