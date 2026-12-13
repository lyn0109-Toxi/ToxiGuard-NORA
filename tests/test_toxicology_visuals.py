"""Scientific graphic contracts: exact values, provenance and finite motion."""
from __future__ import annotations

from io import BytesIO
import json
import unittest
from unittest.mock import patch
import zipfile

from PIL import Image, ImageChops, ImageDraw

from nora.endpoint_profiles import PROFILE_BY_KEY
from nora.toxicology_visuals import (
    HEIGHT, WIDTH, build_visual_bundle, render_endpoint_apng,
    render_endpoint_png, render_toxicity_overview_png,
)


def finding(endpoint="liver"):
    return {
        "finding_id": "fixture-only-f1", "endpoint_keys": [endpoint],
        "text": "A liver finding was reported under the stated experimental conditions.",
        "heading": "Fixture study > Liver findings", "source_name": "Fixture source",
        "source_url": "https://example.org/fixture-study", "pubchem_url": "",
        "direction": "uncertain", "label_ko": "원문 확인 필요",
        "label_en": "Source review required",
    }


def measurement(metric="NOAEL", endpoint="liver", **changes):
    item = {
        "measurement_id": f"fixture-only-{metric}", "metric": metric,
        "value": 50.0, "value_text": "50", "comparator": ">=",
        "value_low": None, "value_high": None, "unit": "mg/kg/day", "unit_text": "mg/kg/day",
        "species": "rat", "route": "oral", "duration": "28 days",
        "evidence_kind": "reported", "endpoint_keys": [endpoint],
        "source_finding_ids": ["fixture-only-f1"], "source_name": "Fixture source",
        "source_url": "https://example.org/fixture-study", "pubchem_url": "",
        "source_excerpt": "NOAEL >= 50 mg/kg/day in rat, oral, 28 days.",
        "heading": "Fixture study", "context_complete": True, "warnings": [],
    }
    item.update(changes)
    return item


def payload(data):
    with Image.open(BytesIO(data)) as image:
        return json.loads(image.info["nora_provenance"])


class ToxicologyVisualTests(unittest.TestCase):
    def test_endpoint_png_is_readable_size_and_preserves_separate_study_contexts(self):
        records = [measurement(), measurement("LD50", value=2000, value_text="2,000", unit="mg/kg", duration="미확인", context_complete=False),
                   measurement("NOAEL", endpoint="kidney", value=99, value_text="99")]
        plans = [{"endpoint_key": "liver", "title_ko": "간 시험 검토", "status": "data_review"},
                 {"endpoint_key": "kidney", "title_ko": "신장 시험 검토", "status": "data_review"}]
        data = render_endpoint_png("가상 물질 · 검증 전용", "liver", [finding()], records, plans, cid=123)
        with Image.open(BytesIO(data)) as image:
            self.assertEqual(image.size, (WIDTH, HEIGHT))
            self.assertEqual(image.mode, "RGBA")
            self.assertEqual(image.getextrema()[-1], (255, 255))
        provenance = payload(data)
        self.assertEqual([r["metric"] for r in provenance["measurements"]], ["NOAEL", "LD50"])
        self.assertEqual([r["value_text"] for r in provenance["measurements"]], ["50", "2,000"])
        self.assertEqual(provenance["measurements"][0]["comparator"], ">=")
        self.assertFalse(provenance["measurements"][1]["context_complete"])
        self.assertEqual(provenance["study_plan"], [plans[0]])
        self.assertEqual(provenance["findings"][0]["text"], finding()["text"])
        self.assertEqual(provenance["measurements"][0]["source_url"], records[0]["source_url"])
        self.assertNotIn("toxicity_score", provenance)

    def test_missing_values_remain_missing_and_prediction_range_is_not_averaged(self):
        data = render_endpoint_png("Fixture only", "liver", [finding()])
        self.assertEqual(payload(data)["measurements"], [])
        predicted_range = measurement("IC50", value=None, value_low=3.0, value_high=7.0,
                                      value_text="3–7", comparator="range", unit="µM", evidence_kind="predicted")
        data = render_endpoint_png("Fixture only", "liver", [finding()], [predicted_range], language="en")
        row = payload(data)["measurements"][0]
        self.assertIsNone(row["value"])
        self.assertEqual((row["value_low"], row["value_high"]), (3.0, 7.0))
        self.assertEqual(row["evidence_kind"], "predicted")
        self.assertEqual(row["value_text"], "3–7")

    def test_benchmark_response_and_context_conditions_are_visible(self):
        labels = []
        original_text = ImageDraw.ImageDraw.text
        def capture(draw, xy, text, *args, **kwargs):
            labels.append(text)
            return original_text(draw, xy, text, *args, **kwargs)
        records = [measurement("BMDL", metric_label="BMDL5"), measurement("BMDL", metric_label="BMDL10")]
        plans = [{"endpoint_key": "liver", "title_en": "Hepatocyte evaluation candidate",
                  "status": "context_needed", "reason_en": "Confirm route and duration first",
                  "missing_context": ["route", "duration"]}]
        with patch.object(ImageDraw.ImageDraw, "text", new=capture):
            data = render_endpoint_png("Fixture only", "liver", (), records, plans, cid=None, language="en")
        self.assertIn("BMDL5", labels)
        self.assertIn("BMDL10", labels)
        self.assertIn("Context needed", labels)
        self.assertTrue(any("Missing: route, duration" in label for label in labels))
        self.assertTrue(any("after context input" in label for label in labels))
        self.assertTrue(any("No source excerpt was identified" in label for label in labels))
        self.assertIsNone(payload(data)["cid"])

    def test_animation_plays_once_and_never_hides_numeric_study_values(self):
        data = render_endpoint_apng("Fixture only", "liver", [finding()], [measurement()])
        self.assertEqual(payload(data)["measurements"][0]["value_text"], "50")
        with Image.open(BytesIO(data)) as image:
            self.assertTrue(image.is_animated)
            self.assertEqual(image.n_frames, 4)
            self.assertEqual(image.info["loop"], 1)
            crops = []
            durations = []
            for frame in range(image.n_frames):
                image.seek(frame)
                crops.append(image.convert("RGB").crop((74, 778, 1120, 1185)))
                durations.append(image.info["duration"])
            self.assertEqual(durations, [1400, 1700, 1700, 2200])
            for crop in crops[1:]:
                self.assertIsNone(ImageChops.difference(crops[0], crop).getbbox())

    def test_overview_and_zip_have_fixed_safe_names_and_full_source_data(self):
        data = render_toxicity_overview_png("Fixture / ../ only", [finding()], [measurement()])
        with Image.open(BytesIO(data)) as image:
            self.assertEqual(image.size, (1200, 1324))
        bundle = build_visual_bundle("Fixture / ../ only", [finding()], [measurement()])
        with zipfile.ZipFile(BytesIO(bundle)) as archive:
            self.assertEqual(set(archive.namelist()), {"review_overview.png", "source_data.json", *[f"domains/{key}.png" for key in PROFILE_BY_KEY]})
            self.assertEqual(json.loads(archive.read("source_data.json"))["findings"][0]["text"], finding()["text"])
            for key in PROFILE_BY_KEY:
                provenance = payload(archive.read(f"domains/{key}.png"))
                self.assertEqual(provenance["endpoint_key"], key)
                self.assertEqual(len(provenance["measurements"]), 1 if key == "liver" else 0)

    def test_unknown_endpoint_is_rejected(self):
        with self.assertRaises(ValueError):
            render_endpoint_png("Fixture only", "unknown")


if __name__ == "__main__":
    unittest.main()
