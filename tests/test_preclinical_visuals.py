from __future__ import annotations

import io
import os
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from nora.assessment_service import assess_project
from nora.assurance_demo import build_demo_project
from nora.i18n import localize_result
from scripts.smoke_streamlit_stub import STUB

# Discovery must not load the real Streamlit runtime into the process used by
# the existing stub-based navigation tests. Only data functions run here.
# The actual AppTest flow runs in its own interpreter below.
with patch.dict(sys.modules, {"streamlit": STUB}):
    from nora.preclinical_visuals import DOMAINS, DOMAIN_BY_KEY, domain_state, evidence_steps, png_archive


ROOT = Path(__file__).resolve().parents[1]


class PreclinicalVisualTests(unittest.TestCase):
    def test_production_assets_have_actual_transparency_and_no_missing_prompts(self):
        self.assertEqual(len(DOMAINS), 12)
        for domain in DOMAINS:
            with self.subTest(domain=domain.key), Image.open(domain.image) as image:
                self.assertEqual(image.format, "PNG")
                self.assertGreaterEqual(min(image.size), 1024)
                self.assertEqual(image.mode, "RGBA")
                self.assertEqual(image.getextrema()[-1], (0, 255))
                self.assertTrue(domain.image.with_suffix(".prompt.txt").read_text().strip())

    def test_r4_does_not_spread_to_other_domain_cards(self):
        project = build_demo_project()
        result = assess_project(project)
        self.assertEqual(result.evidence_role, 4)
        self.assertIn("R4", domain_state(DOMAIN_BY_KEY["liver"], project.assessment_input, result)["ko"])
        for domain in DOMAINS:
            if domain.key != "liver":
                state = domain_state(domain, project.assessment_input, result)
                self.assertNotIn("R4", state["ko"])
                self.assertEqual(state["tone"], "unknown")
                self.assertTrue(domain.automated)

    def test_saved_roles_remain_scoped_and_stale_roles_request_recalculation(self):
        project = build_demo_project()
        result = assess_project(project)
        states = {"kidney": {"role": 2, "stale": False}, "cardiac": {"role": 4, "stale": True}}
        kidney = domain_state(DOMAIN_BY_KEY["kidney"], project.assessment_input, result, states)
        cardiac = domain_state(DOMAIN_BY_KEY["cardiac"], project.assessment_input, result, states)
        self.assertIn("R2", kidney["ko"])
        self.assertEqual(cardiac["tone"], "stale")
        self.assertIn("재계산", cardiac["ko"])
        project.assessment_input.context_of_use.target_endpoint = "신독성"
        self.assertNotIn("R4", domain_state(DOMAIN_BY_KEY["kidney"], project.assessment_input, result)["ko"])

    def test_missing_review_cannot_appear_as_pass(self):
        self.assertTrue(all(step["value"] == "—" for step in evidence_steps(None)))
        project = build_demo_project()
        project.assessment_input.product.planned_dose = "changed dose"
        result = assess_project(project)
        self.assertFalse(result.audit["expert_review_valid"])
        self.assertEqual(evidence_steps(result)[-1]["value"], "GAP")

    def test_english_exposure_role_preserves_the_specific_study_boundary(self):
        project = build_demo_project("exposure", replacement=True)
        result = assess_project(project)
        localized = localize_result(result, project.assessment_input, "en")
        self.assertEqual(result.evidence_role, 5)
        self.assertIn("exposure-study", localized["evidence_role_name"])
        self.assertIn("does not replace a toxicity endpoint", localized["evidence_role_description"])
        self.assertIn("toxicity direction not assessed", localized["toxicity_direction"])

    def test_archive_contains_original_pngs_and_prompts(self):
        with zipfile.ZipFile(io.BytesIO(png_archive())) as archive:
            for domain in DOMAINS:
                self.assertEqual(archive.read(f"preclinical/{domain.key}.png"), domain.image.read_bytes())
                self.assertIn(f"preclinical/prompts/{domain.key}.prompt.txt", archive.namelist())

    def test_visual_navigation_is_independent_of_assessment_and_expert_review(self):
        with tempfile.TemporaryDirectory(prefix="ntr-visual-ui-test-") as data_dir:
            completed = subprocess.run(
                [sys.executable, "-B", str(ROOT / "scripts" / "verify_preclinical_visual_ui.py")],
                cwd=ROOT,
                env={**os.environ, "NORA_DATA_DIR": data_dir, "PYTHONDONTWRITEBYTECODE": "1"},
                capture_output=True,
                text=True,
                timeout=180,
            )
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)


if __name__ == "__main__":
    unittest.main()
