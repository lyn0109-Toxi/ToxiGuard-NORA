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


def run_mixed_values_copy_flow():
    no_exceptions(AppTest.from_file(str(ROOT / "streamlit_app.py"), default_timeout=60).run())
    from nora.toxicology_review import build_toxicology_review
    calls = []

    def search(query, **kwargs):
        calls.append(query)
        data = fixture(query)
        excerpts = ["Estimated LD50 = 150–200 mg/kg."] + [f"Rat oral LD50 = {1000 + i} mg/kg." for i in range(5)]
        data["findings"] = [{**data["findings"][0], "finding_id": f"copy-fixture-{i}",
                             "endpoint_keys": ["general_toxicity"], "heading": "Toxicity values",
                             "text": excerpt, "source_name": "Isolated mixed-value copy fixture"}
                            for i, excerpt in enumerate(excerpts)]
        return data

    with patch("nora.compound_lookup.lookup_compound", side_effect=search):
        app = AppTest.from_file(str(ROOT / "streamlit_app.py"), default_timeout=90)
        app.session_state["nora_language"] = "English"
        app.session_state["nav_page"] = "overview"
        app.run()
        initial = app.session_state["nora_project"]
        app.text_input(key=f"{initial.project_id}_compound_name").input("isolated-copy-fixture")
        button(app, "Find toxicity references").click().run()
        no_exceptions(app)
        project = app.session_state["nora_project"]
        original = build_toxicology_review(project)["measurements"]
        assert len(original) == 6 and sum(row["evidence_kind"] == "predicted" for row in original) == 1, original
        estimate = next(row for row in original if row["evidence_kind"] == "predicted")
        assert estimate["value"] is None and (estimate["value_low"], estimate["value_high"]) == (150, 200)
        for language, label, copy in (("한국어", "독성 수치 보기", "보고·예측/추정"),
                                       ("English", "View toxicity values", "reported vs predicted/estimated")):
            app.session_state["nora_language"] = language
            app.run()
            no_exceptions(app)
            assert any(item.label == label for item in app.button)
            assert any(copy in item.value for item in app.caption)
            assert not any(item.label in {"비임상 수치 보기", "View nonclinical values"} for item in app.button)
            assert build_toxicology_review(project)["measurements"] == original
        assert calls == ["isolated-copy-fixture"]
        print("Mixed-value copy: reported/estimated distinction, neutral numeric navigation, bilingual labels and unchanged values/provenance PASS")


def run_tacrolimus_flow():
    no_exceptions(AppTest.from_file(str(ROOT / "streamlit_app.py"), default_timeout=60).run())
    from nora.compound_lookup import CompoundCandidate, LookupResult, ToxicityFinding
    from nora.curated_toxicology import curated_toxicity_findings
    from nora.toxicology_review import build_toxicology_review
    from nora.compound_lookup_service import apply_lookup_result, save_lookup_summary
    from nora.compound_review import create_compound_project

    original = [
        ToxicityFinding("TAC-renal", ("kidney",), "Toxicity > Renal findings", "A renal reference for source review.", "Public reference", "https://pubchem.ncbi.nlm.nih.gov/compound/445643", "https://pubchem.ncbi.nlm.nih.gov/compound/445643"),
        ToxicityFinding("TAC-iv", ("general_toxicity",), "Non-Human Toxicity Values", "LD50 Rat iv 23,600 ug/kg /Tacrolimus hydrate/", "HSDB", "https://pubchem.ncbi.nlm.nih.gov/compound/445643", "https://pubchem.ncbi.nlm.nih.gov/compound/445643"),
        ToxicityFinding("TAC-oral", ("general_toxicity",), "Non-Human Toxicity Values", "LD50 Rat oral 134 mg/kg /Tacrolimus hydrate/", "HSDB", "https://pubchem.ncbi.nlm.nih.gov/compound/445643", "https://pubchem.ncbi.nlm.nih.gov/compound/445643"),
    ]
    calls = []
    def search(query, **kwargs):
        calls.append(query)
        return LookupResult(query=query, status="partial", identity=CompoundCandidate(445643, "Tacrolimus"),
                            findings=original + curated_toxicity_findings(445643),
                            retrieved_at_utc="2026-12-13T12:00:00+00:00")
    with patch("nora.compound_lookup.lookup_compound", side_effect=search):
        app = AppTest.from_file(str(ROOT / "streamlit_app.py"), default_timeout=90)
        app.session_state["nora_language"] = "한국어"
        app.session_state["nav_page"] = "overview"
        app.run()
        initial = app.session_state["nora_project"]
        app.text_input(key=f"{initial.project_id}_compound_name").input("tacrolimus")
        button(app, "독성 자료 찾기").click().run()
        no_exceptions(app)
        project = app.session_state["nora_project"]
        review = build_toxicology_review(project)
        assert len(review["measurements"]) == 8
        assert sum(row["metric"] == "NOAEL" for row in review["measurements"]) == 4
        assert sum(row["substance_scope"] == "source_form" for row in review["measurements"]) == 4
        assert app.radio(key=f"tox_focus_{project.project_id}").value == "kidney"
        assert any("원문 구간 12개" in item.value for item in app.info)
        assert not any("참고자료 12건" in item.value for item in app.success)
        assert sum("<picture>" in item.value for item in app.markdown) == 1
        assert any(e.label == "영역별 R0–R5·전체 일러스트" and not e.proto.expanded for e in app.expander)
        assert any(e.label == "프로젝트 도구·가이드라인" and not e.proto.expanded for e in app.expander)
        before_input = project.assessment_input.to_dict()
        app.radio(key=f"tox_focus_{project.project_id}").set_value("general_toxicity").run()
        no_exceptions(app)
        assert project.assessment_input.to_dict() == before_input
        app.checkbox(key=f"tox_animate_overview_{project.project_id}_general_toxicity").uncheck().run()
        no_exceptions(app)
        assert not any("<picture>" in item.value for item in app.markdown)
        app.run()
        assert calls == ["tacrolimus"]

        # A pre-update saved reference set is supplemented locally even after
        # a provider outage; no request is made and notes stay intact.
        saved = create_compound_project("tacrolimus")
        previous = LookupResult(query="tacrolimus", status="partial", identity=CompoundCandidate(445643, "Tacrolimus"), findings=original)
        apply_lookup_result(saved, previous)
        save_lookup_summary(saved, "kidney", "Saved renal review")
        apply_lookup_result(saved, LookupResult(query="tacrolimus", status="unavailable", warnings=["Provider unavailable"]))
        legacy = AppTest.from_file(str(ROOT / "streamlit_app.py"), default_timeout=90)
        legacy.session_state["nora_project"] = saved
        legacy.session_state["nora_language"] = "English"
        legacy.session_state["nav_page"] = "overview"
        legacy.run()
        no_exceptions(legacy)
        assert calls == ["tacrolimus"]
        assert saved.compound_lookup["last_attempt"]["status"] == "unavailable"
        assert saved.compound_lookup["notes"]["kidney"] == "Saved renal review"
        assert len(saved.compound_lookup["result"]["findings"]) == 12
        assert any("Showing saved references" in item.value for item in legacy.caption)
        print("Tacrolimus: source/value availability, official references, form scope, concise animation, stop and saved enrichment PASS")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="nora-tox-dashboard-ui-") as directory:
        os.environ["NORA_DATA_DIR"] = directory
        run_flow()
        run_mixed_values_copy_flow()
        run_tacrolimus_flow()
