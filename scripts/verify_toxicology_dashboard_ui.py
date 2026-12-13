"""Exercise source -> value -> PNG/APNG using an explicitly isolated UI fixture."""
from __future__ import annotations

import os
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from streamlit.testing.v1 import AppTest
from scripts.verify_compound_lookup_ui import button, fixture, no_exceptions, summary_widget


def run_flow():
    # Freeze the imported NORA source generation before installing the mock.
    no_exceptions(AppTest.from_file(str(ROOT / "streamlit_app.py"), default_timeout=60).run())
    from nora.toxicology_review import build_toxicology_review
    calls = []

    def search(query, **kwargs):
        calls.append(query)
        data = fixture(query)
        data["findings"] = [{**data["findings"][0], "endpoint_keys": ["kidney", "general_toxicity"],
                             "heading": "Repeated-dose renal study", "text": "Rat oral 90 days NOAEL = 25 mg/kg/day.",
                             "source_name": "Isolated software test fixture"}]
        return data

    with patch("nora.compound_lookup.lookup_compound", side_effect=search):
        app = AppTest.from_file(str(ROOT / "streamlit_app.py"), default_timeout=90)
        app.session_state["nora_language"] = "English"
        app.session_state["nav_page"] = "overview"
        app.run()
        initial = app.session_state["nora_project"]
        app.text_input(key=f"{initial.project_id}_compound_name").input("ui-fixture-compound")
        button(app, "Find toxicity references").click().run()
        no_exceptions(app)
        project = app.session_state["nora_project"]
        review = build_toxicology_review(project)
        assert calls == ["ui-fixture-compound"]
        assert len(review["measurements"]) == 1, review
        row = review["measurements"][0]
        assert row["metric"] == "NOAEL" and row["value"] == 25
        assert row["species"] == "rat" and row["route"] == "oral"
        assert row["context_complete"]
        assert any(m.label == "NOAEL" and "25" in m.value for m in app.metric)
        assert any(e.label == "Search sources and edits" and not e.proto.expanded for e in app.expander)
        # Media-node exposure differs between AppTest platform builds. Verify
        # the figure export here; PNG pixels/provenance have dedicated tests
        # and the actual browser rendering is checked in release verification.
        assert any(x.label == "Data map PNG" for x in app.get("download_button"))
        assert not project.assertions and not project.assessment_input.nam_assay.use_nam
        button(app, "Prepare all 12 data PNGs").click().run()
        no_exceptions(app)
        assert any(x.label == "Download data PNGs and sources ZIP" for x in app.get("download_button"))
        app.button(key="pc_domain_overview_kidney").click().run()
        no_exceptions(app)
        assert app.session_state["nav_page"] == "assessment"
        app.checkbox(key="tox_animate_assessment_kidney").check().run()
        no_exceptions(app)
        assert any("prefers-reduced-motion: reduce" in m.value and "<picture>" in m.value for m in app.markdown)
        assert any(x.label == "Explanatory animated PNG" for x in app.get("download_button"))
        app.checkbox(key="tox_animate_assessment_kidney").uncheck().run()
        assert not any("<picture>" in m.value for m in app.markdown)
        app.checkbox(key=f"{project.project_id}_kidney_show_lookup").check().run()
        summary_widget(app, project.project_id, "kidney").input("NOAEL = 999 mg/kg/day; unverified reviewer note.")
        button(app, "Save review edits").click().run()
        no_exceptions(app)
        assert [m["value"] for m in build_toxicology_review(project)["measurements"]] == [25]
        assert calls == ["ui-fixture-compound"]
        print("Toxicology dashboard: search, study-specific values, 12 PNG ZIP, APNG, reduced motion, source/note separation PASS")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="nora-tox-dashboard-ui-") as directory:
        os.environ["NORA_DATA_DIR"] = directory
        run_flow()
