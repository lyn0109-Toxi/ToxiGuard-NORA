from copy import deepcopy
import csv
import io
import json
from pathlib import Path
import re
import unittest

from PIL import Image
from pypdf import PdfReader

from nora.simulation import (FICTION_LABEL, SCENE_IDS, build_simulation_csv,
                             build_simulation_json, load_simulation_snapshot,
                             validate_simulation_snapshot)
from nora.simulation_visuals import (build_simulation_animation_html,
                                     build_simulation_pdf, build_simulation_png)


class SimulationContractTests(unittest.TestCase):
    def test_known_scientific_values_and_missing_inputs_survive_snapshot(self):
        data = load_simulation_snapshot()
        case = data["case"]
        self.assertEqual(case["liver_NAM"]["albumin"]["donor_means"], [72, 75, 78])
        self.assertEqual(case["liver_NAM"]["albumin"]["mean"], 75)
        self.assertEqual(case["liver_NAM"]["ATP"]["mean"], 82)
        self.assertEqual(case["liver_NAM"]["replication"]["independent_n_for_summary"], 3)
        self.assertEqual(case["liver_NAM"]["replication"]["total_technical_wells_per_condition"], 9)
        self.assertEqual(case["cardiac_hERG"]["highest_tested_concentration"], {"value": 10, "unit": "uM", "basis": "nominal"})
        self.assertIsNone(case["cardiac_hERG"]["IC50"]["exact_value"])
        self.assertIsNone(case["cardiac_hERG"]["unbound_concentration"])
        self.assertIsNone(case["exposure_gap"]["measured_human_unbound_Cmax"])
        self.assertIsNone(case["exposure_gap"]["current_app_concentration_ratio"]["ratio"])
        self.assertTrue(case["exposure_gap"]["preclinical_evidence_review_can_continue"])
        self.assertEqual(case["pharmacology"]["value"], 12)
        self.assertFalse(case["pharmacology"]["is_toxicity_metric"])
        self.assertFalse(case["clinical_protocol"]["registered"])
        self.assertEqual(case["clinical_protocol"]["planned_enrollment"], 48)
        self.assertIsNone(case["clinical_protocol"]["actual_dosed_n"])
        self.assertEqual(case["existing_rat_report"]["report_conclusion"]["NOAEL"]["value"], 10)
        self.assertFalse(data["invariants"]["real_evidence_adoption"])
        self.assertFalse(data["invariants"]["r_role_promotion"])

    def test_runtime_scenarios_match_reviewed_hashes_without_docs_dependency(self):
        root = Path(__file__).resolve().parents[1]
        expected = ["760e566d842f4b6d70a903f098d41d9f108c124cc8b42c5318a820fcc661643d",
                    "4afcae7553054db9e832a5a320e8531d0a98b84c6b96b766377f51b24842d63f"]
        for source, digest in zip(load_simulation_snapshot()["provenance"], expected):
            self.assertTrue(source["path"].startswith("data/simulations/"))
            self.assertTrue((root / source["path"]).is_file())
            self.assertEqual(source["sha256"], digest)

    def test_callers_cannot_change_canonical_values_or_inject_content(self):
        canonical = load_simulation_snapshot()
        altered = deepcopy(canonical)
        altered["case"]["liver_NAM"]["albumin"]["mean"] = 100
        with self.assertRaises(ValueError):
            build_simulation_png(altered)
        altered = deepcopy(canonical)
        altered["persistent_label"] = "</script><script>alert(1)</script>"
        with self.assertRaises(ValueError):
            build_simulation_animation_html(altered)
        canonical["case"]["project"]["display_name"] = "changed locally"
        self.assertEqual(load_simulation_snapshot()["case"]["project"]["display_name"], "LY-03 · 가상 시연")

    def test_every_png_and_json_share_full_snapshot_and_fiction_label(self):
        data = load_simulation_snapshot()
        parsed = json.loads(build_simulation_json(data))
        self.assertEqual(parsed, validate_simulation_snapshot(data))
        for scene in SCENE_IDS:
            with self.subTest(scene=scene):
                image = Image.open(io.BytesIO(build_simulation_png(data, scene=scene)))
                self.assertEqual(image.size, (1280, 820))
                self.assertEqual(image.info["fiction_label"], FICTION_LABEL)
                self.assertEqual(image.info["snapshot_sha256"], parsed["snapshot_sha256"])
                self.assertEqual(json.loads(image.info["ntr_simulation_snapshot"]), parsed)
        with self.assertRaises(ValueError):
            build_simulation_png(data, scene="invented_organ")

    def test_csv_preserves_nulls_context_and_provenance_on_every_row(self):
        data = load_simulation_snapshot()
        rows = list(csv.DictReader(io.StringIO(build_simulation_csv(data).decode("utf-8-sig"))))
        values = {row["path"]: json.loads(row["value_json"]) for row in rows}
        self.assertEqual(values["/case/liver_NAM/albumin/mean"], 75)
        self.assertEqual(values["/case/liver_NAM/replication/independent_n_for_summary"], 3)
        self.assertIsNone(values["/case/cardiac_hERG/IC50/exact_value"])
        self.assertIsNone(values["/case/exposure_gap/measured_human_unbound_Cmax"])
        self.assertIsNone(values["/invariants/concentration_ratio"])
        self.assertTrue(all(row["fiction_label"] == FICTION_LABEL and row["snapshot_sha256"] == data["snapshot_sha256"]
                            and row["source_scenario_sha256"] == data["provenance"][0]["sha256"] for row in rows))

    def test_pdf_preserves_all_scenes_and_attaches_exact_canonical_json(self):
        data = load_simulation_snapshot()
        pdf = PdfReader(io.BytesIO(build_simulation_pdf(data)))
        self.assertEqual(len(pdf.pages), 7)
        self.assertEqual(pdf.metadata["/NTRFictionLabel"], FICTION_LABEL)
        self.assertEqual(pdf.metadata["/NTRSimulationSHA256"], data["snapshot_sha256"])
        self.assertEqual(json.loads(pdf.attachments["LY03_SYNTHETIC_DATA_snapshot.json"][0]), data)

    def test_animation_is_offline_attention_only_with_motion_controls(self):
        data = load_simulation_snapshot()
        html = build_simulation_animation_html(data, reduced_motion=True)
        self.assertIn("data:image/png;base64,", html)
        self.assertNotRegex(html, r'(?:src|href)=["\']https?://')
        self.assertNotIn("fetch(", html)
        self.assertIn(FICTION_LABEL, html)
        self.assertIn(data["snapshot_sha256"], html)
        self.assertIn('"forcedReduced": true', html)
        self.assertIn("prefers-reduced-motion: reduce", html)
        for control in ("prev", "play", "pause", "next", "reduce", "static"):
            self.assertIn(f'id="{control}"', html)
        self.assertEqual(len(re.findall(r"<img ", html)), 1)


if __name__ == "__main__":
    unittest.main()
