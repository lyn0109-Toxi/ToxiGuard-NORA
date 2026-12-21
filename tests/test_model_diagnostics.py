"""Read-only benchmark projection, visible diagnostic content and export parity."""
from copy import deepcopy
import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from PIL import Image

from nora import model_diagnostics as diagnostics

ROOT = Path(__file__).resolve().parents[1]


def fixture_report():
    """Software display fixture; candidate scores are deliberately synthetic."""
    rows = []
    for key in diagnostics.PROFILE_BY_KEY:
        row = {"key": key, "status": "not_assessed", "score": None, "limitations": ["no_packaged_model_for_endpoint"]}
        if key in diagnostics.MODEL_ENDPOINTS:
            model = json.loads((ROOT / "assets/structure_models" / (key + ".json")).read_text())
            row.update(status="predicted", model_id=model["model_id"], model_version=model["model_version"],
                       score=.75, classification="positive_model_class", threshold=.5,
                       model_validation_status=model["model_validation_status"], holdout_metrics=model["holdout_metrics"],
                       model_artifact_sha256="a"*64, limitations=model["limitations"],
                       applicability={"status": "outside", "nearest_similarity": .1})
        rows.append(row)
    return {"endpoints": rows, "software_fixture": "Candidate scores are synthetic; retained benchmark diagnostics are unmodified."}


class ModelDiagnosticsTests(unittest.TestCase):
    def test_retained_model_card_metrics_and_unsupported_domains_are_not_reinterpreted(self):
        report = fixture_report(); before = deepcopy(report)
        data = diagnostics.build_model_diagnostics(report)
        self.assertEqual((data["total_domains"], data["packaged_model_count"], data["predicted_domain_count"]), (12, 3, 3))
        expected = {"liver": (137, .9361702127659575, .011111111111111112),
                    "cardiac": (156, .9534883720930233, .008849557522123894),
                    "kidney": (59, .42857142857142855, .3870967741935484)}
        for row in data["rows"]:
            self.assertEqual(row["external_validation_status"], "not_established")
            self.assertEqual(row["individual_confidence"], "not_quantified")
            self.assertIsNone(row["probability_interval"])
            if row["key"] in expected:
                n, fpr, fnr = expected[row["key"]]
                self.assertEqual(row["test_n"], n)
                self.assertAlmostEqual(row["metrics"]["fpr"]["value"], fpr)
                self.assertAlmostEqual(row["metrics"]["fnr"]["value"], fnr)
            else:
                self.assertEqual(row["status"], "not_assessed")
                self.assertIsNone(row["score"])
                self.assertEqual(row["metrics"], {})
        self.assertEqual(report, before)

    def test_visible_png_and_table_keep_FPR_FNR_n_scope_and_confidence_without_opening_JSON(self):
        data = diagnostics.build_model_diagnostics(fixture_report())
        for language in ("ko", "en"):
            with patch.object(diagnostics, "_text", wraps=diagnostics._text) as painter:
                png = diagnostics.render_model_diagnostics_png(data, language)
            text = [str(call.args[2]) for call in painter.call_args_list]
            for required in ("FPR 93.6%", "FPR 95.3%", "FNR 38.7%", "test n=137"):
                self.assertTrue(any(required in line for line in text), required)
            self.assertTrue(any(("외부검증 미확립" if language == "ko" else "External validation not established") in line for line in text))
            self.assertTrue(any(("신뢰도 미산출" if language == "ko" else "No individual confidence") in line for line in text))
            table = diagnostics.diagnostic_table(data, language)
            self.assertEqual(len(table), 12)
            self.assertEqual(table[0]["FPR"], "93.6%")
            with Image.open(io.BytesIO(png)) as image:
                self.assertEqual(image.size, (1320, 810))
                self.assertEqual(json.loads(image.info["ntr_model_diagnostics"]), data)
            self.assertEqual(json.loads(diagnostics.model_diagnostics_json(data)), data)
            self.assertIn("93.6%", diagnostics.model_diagnostics_csv(data, language).decode("utf-8-sig"))

    def test_source_update_changes_projection_and_no_invented_confidence_or_model(self):
        report = fixture_report()
        first = diagnostics.build_model_diagnostics(report)
        report["endpoints"][0]["holdout_metrics"]["metrics"]["fpr"]["value"] = .1
        second = diagnostics.build_model_diagnostics(report)
        self.assertNotEqual(first["diagnostics_sha256"], second["diagnostics_sha256"])
        missing = diagnostics.build_model_diagnostics({"endpoints": []})
        self.assertEqual(missing["predicted_domain_count"], 0)
        self.assertTrue(all(r["score"] is None for r in missing["rows"]))
        report["endpoints"].append(deepcopy(report["endpoints"][0]))
        with self.assertRaises(ValueError): diagnostics.build_model_diagnostics(report)


if __name__ == "__main__": unittest.main()
