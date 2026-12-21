"""Public record routing and presentation regressions, not biological validation."""
from pathlib import Path
from io import BytesIO
import os
import ssl
import subprocess
import sys
import unittest
from unittest.mock import Mock, patch

from pypdf import PdfReader

from nora.case_summary import build_case_summary
from nora.compound_lookup import CompoundCandidate, LookupResult, ToxicityFinding
from nora.compound_lookup_service import apply_lookup_result, save_lookup_summary
from nora.compound_review import create_compound_project
from nora.customer_case_reports import build_customer_case_csv, build_customer_case_pdf
from nora.existing_substances import LIBRARY, SUBSTANCES, identify, library_result, search_existing, search_term
from nora.public_https import public_ssl_context
from nora.toxicology_review import build_toxicology_review


class ExistingSubstanceTests(unittest.TestCase):
    def test_empty_trust_store_uses_verified_roots_and_respects_custom_paths(self):
        paths = ssl.get_default_verify_paths()._replace(cafile=None, capath=None)
        def empty_store():
            return ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        with patch("ssl.get_default_verify_paths", return_value=paths), patch("ssl.create_default_context", empty_store):
            with patch.dict(os.environ, {}, clear=True):
                context = public_ssl_context()
                self.assertTrue(context.check_hostname)
                self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)
                self.assertGreater(context.cert_store_stats()["x509_ca"], 0)
            with patch.dict(os.environ, {paths.openssl_cafile_env: "/custom/certs.pem"}):
                self.assertEqual(public_ssl_context().cert_store_stats()["x509_ca"], 0)

    def test_exact_aliases_and_identifiers_only(self):
        for item in SUBSTANCES:
            for term in (item.ko, item.name.upper(), *item.aliases, item.cas, "CAS: " + item.cas,
                         f"CID {item.cid}", f"PubChem CID: {item.cid}"):
                with self.subTest(term=term):
                    self.assertEqual(identify(term), item)
                    self.assertEqual(library_result(term).query, term)
        for term in ("ibuprofen sodium", "tacrolimus hydrate", "아스피린 복합제", "2244", "CID:22440", "50-78-3"):
            self.assertIsNone(identify(term))
            self.assertRaises(ValueError, library_result, term)
        self.assertEqual(search_term("CAS RN 64-17-5"), "64-17-5")
        self.assertEqual(search_term("CID 702"), "CID:702")

    def test_five_records_route_to_report_without_approving_any_input(self):
        expected = {1983: {"liver"}, 2244: {"general_toxicity", "reproductive"},
                    3672: {"cardiac", "kidney"}, 445643: {"kidney", "neural", "immune", "general_toxicity", "reproductive"},
                    5943: {"liver", "kidney", "neural"}}
        for item in SUBSTANCES:
            with self.subTest(item=item.name):
                p = create_compound_project(item.ko)
                original = p.assessment_input.to_dict()
                apply_lookup_result(p, library_result(item.ko))
                case = build_case_summary(p)
                active = [e for e in case["endpoints"] if e["observations"] or e["numeric_values"]]
                self.assertEqual({e["key"] for e in active}, expected[item.cid])
                self.assertEqual(len(case["endpoints"]), 12)
                observations = [o for e in active for o in e["observations"]]
                self.assertTrue(observations)
                self.assertTrue(all(o["text_ko"] != o["text_en"] for o in observations))
                self.assertTrue(all(s["url"].startswith("https://") and s["location"] for s in case["sources"]))
                self.assertEqual(len(build_toxicology_review(p)["measurements"]), {2244: 2, 445643: 6}.get(item.cid, 0))
                self.assertEqual(p.assessment_input.to_dict(), original)
                self.assertFalse(p.assertions or p.last_result)
                self.assertEqual([doc.source_kind for doc in p.documents], ["external_reference"])

    def test_aspirin_retains_study_windows_and_dose_units(self):
        p = create_compound_project("50-78-2")
        apply_lookup_result(p, library_result(p.compound_name))
        review = build_toxicology_review(p)
        rows = review["measurements"]
        self.assertEqual([(m["metric"], m["value"], m["unit"], m["duration"]) for m in rows],
                         [("NOAEL", 125, "mg/kg", "GD6-17"), ("LOAEL", 200, "mg/kg", "GD7-17")])
        for row, author in zip(rows, ("Gupta", "Nakatsuka")):
            self.assertEqual((row["species"], row["route"], row["endpoint_keys"]), ("rat", "oral", ["reproductive"]))
            self.assertIn(author, row["source_records"][0]["source_location"])
        self.assertNotEqual(rows[0]["source_finding_ids"], rows[1]["source_finding_ids"])

    def test_report_leads_with_matching_evidence_and_preserves_source_numbers(self):
        project = create_compound_project("Aspirin")
        apply_lookup_result(project, library_result("Aspirin"))
        summary = build_case_summary(project)
        for language, warning in (("ko", "위출혈"), ("en", "stomach bleeding")):
            pdf = build_customer_case_pdf(summary, language=language)
            pages = [" ".join(page.extract_text().split()) for page in PdfReader(BytesIO(pdf)).pages]
            self.assertIn(warning, pages[0])
            self.assertIn("125 mg/kg", pages[0])
            self.assertIn(warning, pages[1])
            self.assertIn("200 mg/kg", pages[1])
            self.assertIn("DailyMed", pages[3])
            self.assertIn(warning, build_customer_case_csv(summary, language=language).decode("utf-8-sig"))

    def test_offline_fallback_is_separate_from_failed_attempt_and_previous_edits(self):
        fetch = Mock(return_value=LookupResult(query="CID:2244", status="unavailable"))
        p = create_compound_project("아스피린")
        saved, failed = search_existing(p.compound_name, fetch=fetch)
        fetch.assert_called_once_with("CID:2244", selected_cid=None)
        self.assertEqual(saved.provider, LIBRARY)
        apply_lookup_result(p, saved)
        apply_lookup_result(p, failed)
        save_lookup_summary(p, "reproductive", "Review pending")
        attempt, fallback = search_existing(p.compound_name, fetch=fetch, has_saved=True)
        self.assertIsNone(fallback)
        apply_lookup_result(p, attempt)
        self.assertEqual(p.compound_lookup["result"], saved.to_dict())
        self.assertEqual(p.compound_lookup["last_attempt"]["status"], "unavailable")
        self.assertEqual(p.compound_lookup["notes"]["reproductive"], "Review pending")
        self.assertEqual(len(p.documents), 1)

    def test_ambiguous_or_conflicting_matches_are_never_filled_by_alias(self):
        other = CompoundCandidate(1983, "Acetaminophen")
        for status in ("ambiguous", "unavailable", "not_found"):
            live = LookupResult(query="aspirin", status=status, candidates=[other])
            self.assertEqual(search_existing("aspirin", fetch=Mock(return_value=live)), (live, None))
        conflict = LookupResult(query="aspirin", status="ok", identity=other)
        with self.assertRaises(ValueError):
            search_existing("aspirin", fetch=Mock(return_value=conflict))
        with self.assertRaises(ValueError):
            search_existing("aspirin", fetch=Mock(return_value=conflict), selected_cid=2244)
        for term in ("tacrolimus hydrate", "private mixture"):
            missing, fallback = search_existing(term, fetch=Mock(side_effect=TimeoutError))
            self.assertEqual(missing.status, "unavailable")
            self.assertIsNone(fallback)
            self.assertFalse(missing.findings)

    def test_live_sources_keep_originals_and_avoid_duplicate_registry_entries(self):
        old = ToxicityFinding("raw", ("liver",), "Original", "Source excerpt", "PubChem", "", "")
        live = LookupResult(query="paracetamol", status="ok", identity=CompoundCandidate(1983, "Acetaminophen"),
                            findings=[old])
        enriched, _ = search_existing(live.query, fetch=Mock(return_value=live))
        self.assertEqual(enriched.findings, [old] + library_result(live.query).findings)
        self.assertEqual(live.findings, [old])
        enriched_again, _ = search_existing(live.query, fetch=Mock(return_value=enriched))
        self.assertEqual(enriched_again, enriched)
        generic = LookupResult(query="ethanol", status="ok", identity=CompoundCandidate(702, "Ethanol"), findings=[old])
        self.assertEqual(search_existing("ethanol", fetch=Mock(return_value=generic)), (generic, None))

    def test_edited_import_does_not_inherit_library_label(self):
        p = create_compound_project("이부프로펜")
        changed = library_result(p.compound_name).to_dict()
        changed["findings"][0]["text"] = "Altered renal text."
        apply_lookup_result(p, changed)
        rows = build_toxicology_review(p)["findings"]
        self.assertEqual([x["library_reference"] for x in rows], [False, True])
        kidney = next(e for e in build_case_summary(p)["endpoints"] if e["key"] == "kidney")
        self.assertEqual(kidney["observations"][0]["text_ko"], "Altered renal text.")

    def test_acute_lethality_is_not_assigned_to_organs_mentioned_elsewhere(self):
        p = create_compound_project("fixture")
        for text in ("Rat oral LD50 = 400 mg/kg.", "LC50 (rat) = 8,000 ppm/4 hr."):
            raw = ToxicityFinding("raw", ("cardiac", "liver", "general_toxicity"), "Toxicity", text,
                                  "Fixture", "https://example.org", "")
            apply_lookup_result(p, LookupResult("fixture", "ok", identity=CompoundCandidate(123, "fixture"),
                                               findings=[raw]))
            review = build_toxicology_review(p)
            self.assertIn("cardiac", review["findings"][0]["endpoint_keys"])
            value, = review["measurements"]
            self.assertEqual(value["endpoint_keys"], ["general_toxicity"])

    def test_streamlit_entrypoint_offline_choice_search_and_switch(self):
        script = r'''
import os
import tempfile
from unittest.mock import patch
from streamlit.testing.v1 import AppTest

with tempfile.TemporaryDirectory(prefix="ntr-existing-") as folder:
    os.environ.update(NORA_DATA_DIR=folder, NTR_ACCESS_MODE="public_demo")
    app = AppTest.from_file("streamlit_app.py", default_timeout=120)
    app.session_state["nora_language"] = "한국어"
    app.run()
    assert not app.exception, [e.message for e in app.exception]
    with patch("nora.compound_lookup.lookup_compound", side_effect=TimeoutError) as fetch:
        app.button(key="existing_2244").click().run()
        assert not app.exception, [e.message for e in app.exception]
        assert any(x.label=="NOAEL" and "125 mg/kg" in x.value for x in app.metric)
        assert any("Gupta" in x.value for x in app.caption)
        assert any("위출혈" in x.value for x in app.markdown)
        first = app.session_state["nora_project"]
        assert first.compound_name == "Aspirin"
        app.button(key="existing_5943").click().run()
        assert not app.exception, [e.message for e in app.exception]
        assert any("중추신경계" in x.value for x in app.markdown)
        assert not any(x.label=="NOAEL" for x in app.metric)
        fetch.assert_not_called()
        current = app.session_state["nora_project"]
        assert current.project_id != first.project_id
        app.text_input(key=current.project_id+"_compound_name").input("이부프로펜")
        next(x for x in app.button if x.label=="독성 자료 찾기").click().run()
        assert not app.exception, [e.message for e in app.exception]
        fetch.assert_called_once_with("CID:3672", selected_cid=None)
        project = app.session_state["nora_project"]
        assert project.compound_name == "이부프로펜"
        assert project.compound_lookup["last_attempt"]["status"] == "unavailable"
        assert any("저장된 자료 표시 중" in c.value for c in app.caption)
        assert app.radio(key="tox_focus_"+project.project_id).value == "kidney"
        app.radio(key="nora_language").set_value("English").run()
        assert not app.exception, [e.message for e in app.exception]
        assert any("serious cardiovascular" in x.value for x in app.markdown)
        assert fetch.call_count == 1
        assert not project.assertions and not project.last_result
'''
        run = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True,
                             timeout=240, cwd=Path(__file__).resolve().parents[1])
        self.assertEqual(run.returncode, 0, (run.stdout + run.stderr)[-2000:])
