from __future__ import annotations

from copy import deepcopy
import io
import json
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError

from nora.compound_lookup import (
    LookupRequestError, LookupResult, MAX_RESPONSE_BYTES,
    _request_json, endpoint_tags, lookup_compound,
)


def record(cid=1983):
    return {"Record": {
        "RecordType": "CID", "RecordNumber": cid, "RecordTitle": "Acetaminophen",
        "Reference": [{"ReferenceNumber": 1, "SourceName": "LiverTox", "URL": "https://www.ncbi.nlm.nih.gov/books/NBK548162/"}],
        "Section": [{"TOCHeading": "Toxicity", "Section": [
            {"TOCHeading": "Hepatotoxicity", "Information": [{"ReferenceNumber": 1,
                "Value": {"StringWithMarkup": [{"String": "Liver injury and renal insufficiency were reported."}]}}]},
            {"TOCHeading": "Genotoxicity", "Information": [{"ReferenceNumber": 1,
                "Value": {"StringWithMarkup": [{"String": "No mutagenicity was found in this assay."}]}}]},
            {"TOCHeading": "Notes", "Information": [{"ReferenceNumber": 1,
                "Name": "Study identifier", "Value": {"StringWithMarkup": [{"String": "Study ABC-123"}]}}]},
        ]}],
    }}


class FixtureFetch:
    def __init__(self, cids=None, toxicity=None, property_error=None):
        self.cids = [1983] if cids is None else cids
        self.toxicity = record() if toxicity is None else toxicity
        self.property_error = property_error
        self.urls = []

    def __call__(self, url):
        self.urls.append(url)
        if "/name/" in url:
            return {"IdentifierList": {"CID": self.cids}}
        if "/property/" in url:
            if self.property_error:
                raise self.property_error
            return {"PropertyTable": {"Properties": [
                {"CID": cid, "Title": f"Compound {cid}", "MolecularFormula": "C8H9NO2",
                 "InChIKey": f"KEY-{cid}", "IUPACName": "N-(4-hydroxyphenyl)acetamide"}
                for cid in self.cids
            ]}}
        if isinstance(self.toxicity, Exception):
            raise self.toxicity
        return deepcopy(self.toxicity)


class CompoundLookupTests(unittest.TestCase):
    def test_tacrolimus_source_data_remains_available_with_hydrate_qualified_values(self):
        # Exact short HSDB passages from PubChem CID 445643, checked 2026-12-13.
        # A missing NOAEL is not an absence of toxicity references. Chemical
        # form qualifiers must remain verbatim for the review/display layer.
        oral = "LD50 Rat oral 134 mg/kg /Tacrolimus hydrate/"
        intravenous = "LD50 Rat iv 23,600 ug/kg /Tacrolimus hydrate/"
        payload = {"Record": {
            "RecordType": "CID", "RecordNumber": 445643, "RecordTitle": "Tacrolimus",
            "Reference": [{"ReferenceNumber": 49, "SourceName": "Hazardous Substances Data Bank (HSDB)",
                           "URL": "https://pubchem.ncbi.nlm.nih.gov/source/hsdb/8195"}],
            "Section": [{"TOCHeading": "Toxicity", "Section": [
                {"TOCHeading": "Non-Human Toxicity Values", "Information": [{
                    "ReferenceNumber": 49, "Description": "PEER REVIEWED",
                    "Value": {"StringWithMarkup": [{"String": intravenous}, {"String": oral}]},
                }]},
                {"TOCHeading": "Hepatotoxicity", "Information": [{
                    "ReferenceNumber": 49,
                    "Value": {"StringWithMarkup": [{"String": "Clinically apparent liver injury is rare."}]},
                }]},
                {"TOCHeading": "Effect Level", "Information": [{
                    "ReferenceNumber": 49, "Value": {"ExternalTableName": "collection=toxvaldb&kind=^EL$"},
                }]},
            ]}],
        }}
        result = lookup_compound("tacrolimus", fetch_json=FixtureFetch(cids=[445643], toxicity=payload))
        self.assertEqual(result.identity.cid, 445643)
        self.assertEqual(result.status, "partial")
        by_text = {finding.text: finding for finding in result.findings}
        for passage in (oral, intravenous):
            self.assertIn(passage, by_text)
            self.assertEqual(by_text[passage].endpoint_keys, ("general_toxicity",))
            self.assertEqual(by_text[passage].study_context, "PEER REVIEWED")
            self.assertEqual(by_text[passage].source_url, "https://pubchem.ncbi.nlm.nih.gov/source/hsdb/8195")
        self.assertTrue(any("liver" in finding.endpoint_keys for finding in result.findings))
        self.assertTrue(any("NOAEL/LOAEL may be" in warning for warning in result.warnings))

    def test_unique_identity_provenance_negation_and_json_roundtrip(self):
        fetch = FixtureFetch()
        result = lookup_compound("  acetaminophen  ", fetch_json=fetch)
        self.assertEqual(result.status, "ok")
        self.assertEqual(result.query, "acetaminophen")
        self.assertEqual(result.identity.cid, 1983)
        self.assertEqual(result.identity.inchikey, "KEY-1983")
        self.assertEqual(len(fetch.urls), 3)
        liver, genetic, notes = result.findings
        self.assertEqual(liver.endpoint_keys, ("liver", "kidney"))
        self.assertEqual(liver.text, "Liver injury and renal insufficiency were reported.")
        self.assertEqual(liver.source_name, "LiverTox")
        self.assertEqual(liver.source_url, "https://www.ncbi.nlm.nih.gov/books/NBK548162/")
        self.assertIn("/compound/1983#section=Hepatotoxicity", liver.pubchem_url)
        self.assertEqual(genetic.endpoint_keys, ("genetic",))
        self.assertEqual(genetic.text, "No mutagenicity was found in this assay.")
        self.assertEqual(notes.endpoint_keys, ())
        self.assertTrue(notes.heading.endswith(" > Study identifier"))
        restored = LookupResult.from_dict(json.loads(json.dumps(result.to_dict(), allow_nan=False)))
        self.assertEqual(restored.to_dict(), result.to_dict())
        self.assertNotIn("confidence", liver.to_dict())
        self.assertNotIn("toxic", liver.to_dict())

    def test_ambiguous_identity_never_requests_or_attributes_toxicity(self):
        fetch = FixtureFetch(cids=[1983, 2244])
        result = lookup_compound("ambiguous name", fetch_json=fetch)
        self.assertEqual(result.status, "ambiguous")
        self.assertIsNone(result.identity)
        self.assertEqual(result.findings, [])
        self.assertEqual([c.cid for c in result.candidates], [1983, 2244])
        self.assertEqual(len(fetch.urls), 2)
        self.assertFalse(any("pug_view" in url for url in fetch.urls))

    def test_selected_candidate_and_explicit_cid_are_checked(self):
        fetch = FixtureFetch(cids=[1983, 2244], toxicity=record(2244))
        result = lookup_compound("ambiguous name", selected_cid=2244, fetch_json=fetch)
        self.assertEqual(result.identity.cid, 2244)
        self.assertIn("/2244/", fetch.urls[-1])
        with self.assertRaises(ValueError):
            lookup_compound("ambiguous name", selected_cid=100, fetch_json=fetch)
        explicit = FixtureFetch()
        result = lookup_compound("CID:1983", fetch_json=explicit)
        self.assertEqual(result.identity.cid, 1983)
        self.assertEqual(len(explicit.urls), 2)
        self.assertFalse(any("/name/" in url for url in explicit.urls))

    def test_not_found_is_distinct_from_provider_failure(self):
        def not_found(_url):
            raise LookupRequestError("HTTP 404", 404)
        def unavailable(_url):
            raise LookupRequestError("HTTP 503", 503)
        self.assertEqual(lookup_compound("unknown", fetch_json=not_found).status, "not_found")
        failed = lookup_compound("known", fetch_json=unavailable)
        self.assertEqual(failed.status, "unavailable")
        self.assertIsNone(failed.identity)
        self.assertTrue(failed.warnings)
        self.assertEqual(lookup_compound("unknown", fetch_json=FixtureFetch(cids=[])).status, "not_found")

    def test_partial_identity_and_missing_toxicity_preserve_resolved_cid(self):
        fetch = FixtureFetch(property_error=LookupRequestError("HTTP 503", 503))
        partial = lookup_compound("acetaminophen", fetch_json=fetch)
        self.assertEqual(partial.status, "partial")
        self.assertEqual(partial.identity.cid, 1983)
        self.assertEqual(len(partial.findings), 3)
        missing = lookup_compound("acetaminophen", fetch_json=FixtureFetch(toxicity=LookupRequestError("HTTP 404", 404)))
        self.assertEqual(missing.status, "partial")
        self.assertEqual(missing.identity.cid, 1983)
        self.assertEqual(missing.findings, [])
        self.assertIn("does not mean", " ".join(missing.warnings))
        wrong = lookup_compound("acetaminophen", fetch_json=FixtureFetch(toxicity=record(2244)))
        self.assertEqual(wrong.status, "unavailable")
        self.assertEqual(wrong.findings, [])
        for error in (LookupRequestError("HTTP 503", 503), LookupRequestError("timed out")):
            failed_refresh = lookup_compound("acetaminophen", fetch_json=FixtureFetch(toxicity=error))
            self.assertEqual(failed_refresh.status, "unavailable")
            self.assertEqual(failed_refresh.identity.cid, 1983)
            self.assertEqual(failed_refresh.findings, [])

    def test_invalid_names_ids_and_malformed_provider_responses(self):
        for name in ("", " \t ", None, 42, "x" * 201, "bad\0name"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                lookup_compound(name, fetch_json=FixtureFetch())
        for cid in (True, 0, -1, "1983"):
            with self.subTest(cid=cid), self.assertRaises(ValueError):
                lookup_compound("name", selected_cid=cid, fetch_json=FixtureFetch())
        for payload in (None, [], {}, {"IdentifierList": []}, {"IdentifierList": {"CID": [True]}}):
            result = lookup_compound("name", fetch_json=lambda _url: payload)
            self.assertEqual(result.status, "unavailable")
            self.assertIsNone(result.identity)

    def test_unicode_name_is_url_encoded_without_translation_or_injection(self):
        fetch = FixtureFetch()
        result = lookup_compound(" Ａ / 한글? # ", fetch_json=fetch)
        self.assertEqual(result.query, "A / 한글? #")
        self.assertIn("/name/A%20%2F%20%ED%95%9C%EA%B8%80%3F%20%23/cids/JSON", fetch.urls[0])
        self.assertTrue(all(url.startswith("https://pubchem.ncbi.nlm.nih.gov/rest/") for url in fetch.urls))

    def test_ecology_treatment_and_external_table_do_not_become_organ_evidence(self):
        payload = record()
        payload["Record"]["Section"][0]["Section"].extend([
            {"TOCHeading": "Ecological Information", "Section": [{"TOCHeading": "Fish", "Information": [{"Value": {"StringWithMarkup": [{"String": "Liver toxicity in fish."}]}}]}]},
            {"TOCHeading": "Antidote and Emergency Treatment", "Information": [{"Value": {"StringWithMarkup": [{"String": "Clinical treatment instructions."}]}}]},
            {"TOCHeading": "EFSA Genotoxicity", "Information": [{"Value": {"ExternalTableName": "internal table query"}}]},
        ])
        result = lookup_compound("acetaminophen", fetch_json=FixtureFetch(toxicity=payload))
        self.assertEqual(result.status, "partial")
        self.assertEqual(len(result.findings), 3)
        self.assertTrue(any("external tables" in warning for warning in result.warnings))

    def test_limits_are_visible_and_later_organ_sections_are_retained(self):
        payload = record()
        sections = payload["Record"]["Section"][0]["Section"]
        sections.insert(0, {"TOCHeading": "Large Summary", "Information": [{"ReferenceNumber": 1, "Value": {"StringWithMarkup": [{"String": f"Paragraph {i}: " + "x" * 12010} for i in range(100)]}}]})
        result = lookup_compound("acetaminophen", fetch_json=FixtureFetch(toxicity=payload))
        self.assertEqual(result.status, "partial")
        self.assertEqual(len(result.findings), 80)
        self.assertTrue(any("Hepatotoxicity" in finding.heading for finding in result.findings))
        self.assertTrue(any("Genotoxicity" in finding.heading for finding in result.findings))
        self.assertTrue(all(len(finding.text) <= 12000 for finding in result.findings))
        self.assertIn("additional annotations", " ".join(result.warnings))
        self.assertIn("complete text", " ".join(result.warnings))

    def test_all_registered_endpoint_tags_are_discovery_only(self):
        text = ("Liver, renal, cardiac, brain, respiratory, immune, genotoxicity, "
                "reproductive, carcinogenic, skin, chronic and pharmacokinetics findings.")
        self.assertEqual(len(endpoint_tags("Toxicity", text)), 12)
        self.assertEqual(endpoint_tags("Notes", "Unclassified observation."), ())

    def test_numeric_source_value_label_and_same_annotation_context_survive(self):
        payload = record()
        payload["Record"]["Section"][0]["Section"].append({
            "TOCHeading": "Effect Level", "Information": [
                {"ReferenceNumber": 1, "Name": "Synthetic study A", "Description": "Rat; oral; 28 days.",
                 "Value": {"Name": "NOAEL", "Number": [100], "Unit": "mg/kg/day",
                           "StringWithMarkup": [{"String": "Synthetic study identifier A-100."}]}},
                {"ReferenceNumber": 1, "Name": "Synthetic unrelated study B",
                 "Value": {"StringWithMarkup": [{"String": "Mouse; dermal; 90 days."}]}},
                {"ReferenceNumber": 1, "Name": "Synthetic range",
                 "Value": {"Name": "LOAEL", "Number": [200, 400], "Unit": "mg/kg/day"}},
            ],
        })
        fetch = FixtureFetch(toxicity=payload)
        result = lookup_compound("synthetic compound", fetch_json=fetch)
        numeric = next(f for f in result.findings if f.text == "100 mg/kg/day")
        self.assertEqual(numeric.value_name, "NOAEL")
        self.assertEqual(numeric.endpoint_keys, ("general_toxicity",))
        self.assertIn("Rat; oral; 28 days.", numeric.study_context)
        self.assertNotIn("Synthetic study identifier A-100.", numeric.study_context)
        self.assertTrue(any(f.text == "Synthetic study identifier A-100." for f in result.findings))
        self.assertIn('"Number": [100]', numeric.study_context)
        self.assertNotIn("Mouse", numeric.study_context)
        self.assertNotIn("90 days", numeric.study_context)
        self.assertEqual(numeric.source_name, "LiverTox")
        self.assertEqual(numeric.reference_number, 1)
        self.assertIn("Effect%20Level", numeric.pubchem_url)
        array = next(f for f in result.findings if f.value_name == "LOAEL")
        self.assertEqual(array.text, "[200, 400] mg/kg/day")
        restored = LookupResult.from_dict(json.loads(json.dumps(result.to_dict(), allow_nan=False)))
        self.assertEqual(restored.to_dict(), result.to_dict())
        self.assertEqual(len(fetch.urls), 3)

    def test_sibling_passages_do_not_share_prediction_or_study_conditions(self):
        from nora.toxicology_data import extract_toxicity_measurements

        payload = record()
        reported = "LD50 500 mg/kg in rat, oral, single dose."
        predicted = "QSAR-predicted LD50 100 mg/kg in mouse, dermal, 28 days."
        payload["Record"]["Section"][0]["Section"].append({
            "TOCHeading": "Non-Human Toxicity Values", "Information": [{
                "ReferenceNumber": 1, "Value": {"StringWithMarkup": [
                    {"String": reported}, {"String": predicted},
                ]},
            }],
        })
        result = lookup_compound("synthetic compound", fetch_json=FixtureFetch(toxicity=payload))
        siblings = [f for f in result.findings if f.text in {reported, predicted}]
        self.assertEqual(len(siblings), 2)
        self.assertTrue(all(f.study_context == "" for f in siblings))
        measurements = extract_toxicity_measurements(siblings)
        self.assertEqual(len(measurements), 2)
        by_value = {m.value: m for m in measurements}
        self.assertEqual((by_value[500].evidence_kind, by_value[500].species, by_value[500].route, by_value[500].duration),
                         ("reported", "rat", "oral", "single dose"))
        self.assertEqual((by_value[100].evidence_kind, by_value[100].species, by_value[100].route, by_value[100].duration),
                         ("predicted", "mouse", "dermal", "28 days"))

    def test_invalid_numeric_values_and_external_tables_are_never_measurements(self):
        payload = record()
        payload["Record"]["Section"][0]["Section"].extend([
            {"TOCHeading": "Effect Level", "Information": [
                {"ReferenceNumber": 1, "Value": {"Name": "NOAEL", "Number": [True], "Unit": "mg/kg/day"}},
                {"ReferenceNumber": 1, "Value": {"Name": "NOAEL", "Number": [float("nan")], "Unit": "mg/kg/day"}},
                {"ReferenceNumber": 1, "Value": {"Name": "NOAEL", "Number": [float("inf")], "Unit": "mg/kg/day"}},
                {"ReferenceNumber": 1, "Value": {"ExternalTableName": "collection=toxvaldb&kind=^EL$"}},
            ]},
            {"TOCHeading": "DILI Score", "Information": [
                {"ReferenceNumber": 1, "Value": {"Name": "DILI rank", "Number": [2]}}
            ]},
        ])
        result = lookup_compound("synthetic compound", fetch_json=FixtureFetch(toxicity=payload))
        self.assertEqual(result.status, "partial")
        self.assertEqual(len(result.findings), 4)
        score = next(f for f in result.findings if f.value_name == "DILI rank")
        self.assertEqual(score.text, "2")
        self.assertNotIn("NOAEL", score.text)
        self.assertNotIn("general_toxicity", score.endpoint_keys)
        self.assertTrue(any("numeric annotations were invalid" in warning for warning in result.warnings))
        table_warning = next(w for w in result.warnings if "NOAEL/LOAEL may be" in w)
        self.assertIn("were not retrieved", table_warning)
        self.assertIn("/compound/1983#section=Effect%20Level", table_warning)
        json.dumps(result.to_dict(), allow_nan=False)

    def test_labeled_metrics_are_prioritized_without_losing_nonquantitative_sections(self):
        payload = record()
        payload["Record"]["Section"][0]["Section"].insert(0, {
            "TOCHeading": "Effect Level", "Information": [
                {"ReferenceNumber": 1, "Value": {"StringWithMarkup": [
                    {"String": f"Synthetic study {index}: NOAEL {index + 1} mg/kg/day."}
                    for index in range(120)
                ]}}
            ],
        })
        result = lookup_compound("synthetic compound", fetch_json=FixtureFetch(toxicity=payload))
        self.assertEqual(len(result.findings), 80)
        self.assertGreater(sum("NOAEL" in f.text for f in result.findings), 60)
        self.assertTrue(any("Hepatotoxicity" in f.heading for f in result.findings))
        self.assertTrue(any("Genotoxicity" in f.heading for f in result.findings))
        self.assertTrue(any(f.text == "Study ABC-123" for f in result.findings))
        for metric in ("NOAEL", "LOAEL", "NOEL", "LOEL", "BMD", "BMDL"):
            self.assertEqual(endpoint_tags("Effect Level", f"{metric} 10 mg/kg/day"), ("general_toxicity",))

    def test_response_qualified_bmdl_routes_to_general_toxicity_and_survives_cap(self):
        for label in ("BMDL10", "BMDL5", "BMDL10.5"):
            self.assertEqual(endpoint_tags("Effect Level", f"{label} = 2 mg/kg/day in rats,oral28days"), ("general_toxicity",))
        self.assertEqual(endpoint_tags("Notes", "BMDLetter is an unrelated identifier."), ())
        payload = record()
        texts = [{"String": f"Unclassified source paragraph {index}."} for index in range(100)]
        texts.extend({"String": f"{label} = 2 mg/kg/day in rats,oral28days"} for label in ("BMDL10", "BMDL5", "BMDL10.5"))
        payload["Record"]["Section"][0]["Section"].insert(0, {
            "TOCHeading": "Effect Level", "Information": [{"ReferenceNumber": 1, "Value": {"StringWithMarkup": texts}}],
        })
        result = lookup_compound("synthetic compound", fetch_json=FixtureFetch(toxicity=payload))
        retained = [finding for finding in result.findings if finding.text.startswith("BMDL")]
        self.assertEqual(len(retained), 3)
        self.assertTrue(all(finding.endpoint_keys == ("general_toxicity",) for finding in retained))

    def test_transport_is_bounded_and_classifies_http_and_json_errors(self):
        class Response(io.BytesIO):
            def geturl(self):
                return "https://pubchem.ncbi.nlm.nih.gov/rest/test"
        url = "https://pubchem.ncbi.nlm.nih.gov/rest/test"
        with patch("nora.compound_lookup.urlopen", return_value=Response(b'{"ok": true}')) as opener:
            self.assertEqual(_request_json(url), {"ok": True})
            self.assertEqual(opener.call_args.kwargs["timeout"], 8)
        for data in (b"<html>503 maintenance</html>", b"[]", b"x" * (MAX_RESPONSE_BYTES + 1)):
            with patch("nora.compound_lookup.urlopen", return_value=Response(data)), self.assertRaises(LookupRequestError):
                _request_json(url)
        for error in (HTTPError(url, 503, "unavailable", None, None), URLError("offline"), TimeoutError()):
            with patch("nora.compound_lookup.urlopen", side_effect=error), self.assertRaises(LookupRequestError):
                _request_json(url)
        with self.assertRaises(LookupRequestError):
            _request_json("http://localhost/private")


if __name__ == "__main__":
    unittest.main()
