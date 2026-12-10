"""Real Streamlit visual-navigation check, isolated from stub-based unit tests."""
from __future__ import annotations

import sys
import re
from copy import deepcopy
from html import escape
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from streamlit.testing.v1 import AppTest

from nora.assessment_service import project_snapshot
from nora.assurance_demo import build_demo_project
from nora.i18n import localize_result
from nora.endpoint_profiles import PROFILE_BY_KEY
from nora.endpoint_workspace import endpoint_result_states
from nora.projects import ProjectBundle


def verify_navigation(language: str) -> None:
    app = AppTest.from_file(str(ROOT / "streamlit_app.py"), default_timeout=30)
    project = build_demo_project()
    original = project.assessment_input.to_dict()
    snapshot = project_snapshot(project)
    app.session_state["nora_project"] = project
    app.session_state["nora_language"] = language
    app.session_state["nav_page"] = "overview"
    app.run()
    assert not app.exception, [item.message for item in app.exception]

    app.button(key="pc_domain_overview_kidney").click().run()
    assert app.session_state["preclinical_focus"] == "kidney"
    app.radio(key="pc_group_overview").set_value("special").run()
    assert app.session_state["preclinical_focus"] == "genetic"
    assert app.session_state["nora_project"].assessment_input.to_dict() == original
    assert project_snapshot(app.session_state["nora_project"]) == snapshot
    assert not app.exception, [item.message for item in app.exception]

    app.radio(key="nav_page").set_value("results").run()
    app.button(key=f"run_assessment_{project.project_id}").click().run()
    assert not app.exception, [item.message for item in app.exception]
    result = app.session_state["assessment_result"]
    assert result.evidence_role == 4
    assert result.ontology_validation["conforms"] is True
    html = [item.value for item in app.markdown]
    assert any(re.search(r'class="pc-role active">\s*<strong>R4</strong>', item) for item in html)
    signals = next(item for item in html if '<div class="pc-signals">' in item)
    locale = "en" if language == "English" else "ko"
    labels = ("Toxicity signal", "Development concern") if locale == "en" else ("독성 신호", "개발 우려")
    localized = localize_result(result, project.assessment_input, locale)
    assert all(label in signals for label in labels)
    assert escape(localized["toxicity_direction"]) in signals
    assert escape(localized["development_concern"]) in signals
    assert app.session_state["nora_project"].assessment_input.to_dict() == original
    assert project_snapshot(app.session_state["nora_project"]) == snapshot

    app.radio(key="nav_page").set_value("overview").run()
    app.radio(key="pc_group_overview").set_value("organ").run()
    app.button(key="pc_domain_overview_kidney").click().run()
    app.button(key="pc_assess_overview_kidney").click().run()
    assert not app.exception, [item.message for item in app.exception]
    assert app.session_state["nav_page"] == "assessment"
    kidney_input = app.session_state["nora_project"].assessment_input
    assert kidney_input.context_of_use.target_endpoint == "신독성"
    assert kidney_input.nam_assay.assessed_endpoint == "신독성"
    assert not kidney_input.nam_assay.cell_types
    assert not kidney_input.nam_assay.endpoints
    assert not kidney_input.review_metadata.endpoint_criteria
    assert not kidney_input.review_metadata.expert_review_snapshot
    assert app.session_state["assessment_result"] is None
    assert app.selectbox(key=f"{project.project_id}_kidney_nam_result").value == "미측정"
    def domain_selector(key: str):
        revision = app.session_state["endpoint_navigation_revision"]
        return app.selectbox(key=f"assessment_domain_{project.project_id}_{key}_{revision}")

    selector = domain_selector("kidney")
    assert len(selector.options) == len(PROFILE_BY_KEY) == 12
    states = endpoint_result_states(app.session_state["nora_project"])
    assert states["liver"]["role"] == 4 and not states["liver"]["stale"]
    app.radio(key="nav_page").set_value("results").run()
    app.button(key=f"run_assessment_{project.project_id}").click().run()
    assert not app.exception, [item.message for item in app.exception]
    assert app.session_state["assessment_result"].evidence_role == 0
    app.radio(key="nav_page").set_value("assessment").run()
    domain_selector("kidney").set_value("liver").run()
    assert not app.exception, [item.message for item in app.exception]
    assert app.session_state["nora_project"].assessment_input.to_dict() == original
    assert project_snapshot(app.session_state["nora_project"]) == snapshot
    # A selector used on a previous visit must not retain its old destination
    # and switch the workspace again while the restored page is rerunning.
    domain_selector("liver").set_value("kidney").run()
    assert app.session_state["nora_project"].assessment_input.context_of_use.target_endpoint == "신독성"
    domain_selector("kidney").set_value("liver").run()
    assert not app.exception, [item.message for item in app.exception]
    assert app.session_state["nora_project"].assessment_input.to_dict() == original
    assert project_snapshot(app.session_state["nora_project"]) == snapshot
    print(f"PASS: {language}: visual browsing preserves review; explicit kidney activation has isolated unmeasured inputs and R0; liver R4 workspace restores intact")


def verify_domain_demo(language: str = "English") -> None:
    app = AppTest.from_file(str(ROOT / "streamlit_app.py"), default_timeout=60)
    app.session_state["nora_language"] = language
    app.session_state["nav_page"] = "results"
    app.run()
    assert not app.exception, [item.message for item in app.exception]
    assert len(app.selectbox(key="assurance_demo_endpoint").options) == 12
    app.selectbox(key="assurance_demo_endpoint").set_value("kidney").run()
    previous_project = app.session_state["nora_project"]
    app.button(key=f"strict_demo_{previous_project.project_id}").click().run()
    project = app.session_state["nora_project"]
    assert project.assessment_input.context_of_use.target_endpoint == "신독성"
    assert project.assessment_input.nam_assay.assessed_endpoint == "신독성"
    disclaimer = "fictional" if language == "English" else "가상"
    assert any(disclaimer in item.value for item in app.caption)
    app.button(key=f"run_assessment_{project.project_id}").click().run()
    assert not app.exception, [item.message for item in app.exception]
    result = app.session_state["assessment_result"]
    assert result.evidence_role == 4
    assert result.audit["endpoint_profile"] == "kidney"
    assert result.ontology_validation["conforms"] is True
    print(f"PASS: {language}: the sidebar's kidney example produces source-linked kidney R4 with SHACL conformance")


def verify_legacy_session() -> None:
    legacy = build_demo_project().to_dict()
    legacy.pop("endpoint_workspaces")
    legacy["assessment_input"]["nam_assay"].pop("assessed_endpoint")
    legacy["assessment_input"]["review_metadata"].pop("endpoint_criteria")
    legacy["last_result"] = {"evidence_role": 4, "audit": {"snapshot_hash": "legacy-v010-snapshot"}}
    legacy["assessment_history"] = [{"evidence_role": 3, "audit": {"snapshot_hash": "older-snapshot"}}]
    old_instance = SimpleNamespace(to_dict=lambda: deepcopy(legacy))
    app = AppTest.from_file(str(ROOT / "streamlit_app.py"), default_timeout=60)
    app.session_state["nora_project"] = old_instance
    app.session_state["assessment_result"] = SimpleNamespace(audit={"snapshot_hash": "legacy-v010-snapshot"})
    app.session_state["endpoint_navigation_revision"] = 5
    app.session_state["nav_page"] = "results"
    app.run()
    assert not app.exception, [item.message for item in app.exception]
    project = app.session_state["nora_project"]
    assert isinstance(project, ProjectBundle)
    assert project.project_id == legacy["project_id"]
    assert [item.to_dict() for item in project.documents] == legacy["documents"]
    assert [item.to_dict() for item in project.assertions] == legacy["assertions"]
    assert project.assessment_input.product.product_name == legacy["assessment_input"]["product"]["product_name"]
    assert project.assessment_input.nam_assay.assessed_endpoint == "초기 간독성"
    assert project.assessment_input.review_metadata.endpoint_criteria == []
    assert project.endpoint_workspaces == {}
    assert project.last_result == legacy["last_result"]
    assert project.assessment_history == legacy["assessment_history"]
    assert app.session_state["assessment_result"] is None
    assert app.session_state["endpoint_navigation_revision"] == 6
    assert app.session_state["nav_page"] == "results"
    assert endpoint_result_states(project)["liver"]["stale"]
    print("PASS: legacy live session migrates without losing evidence or result history; the old role requires recalculation")


def verify_unsupported_endpoint() -> None:
    project = build_demo_project()
    project.assessment_input.context_of_use.target_endpoint = "미등록 독성 endpoint"
    app = AppTest.from_file(str(ROOT / "streamlit_app.py"), default_timeout=60)
    app.session_state["nora_project"] = project
    app.session_state["nav_page"] = "results"
    app.run()
    assert not app.exception, [item.message for item in app.exception]
    app.button(key=f"run_assessment_{project.project_id}").click().run()
    assert not app.exception, [item.message for item in app.exception]
    assert app.session_state["assessment_result"].evidence_role == 0
    assert project.last_result["evidence_role"] == 0
    assert project.endpoint_workspaces == {}
    print("PASS: imported unsupported endpoint displays its R0 assessment without a workspace-cache exception")


def main() -> int:
    for language in ("한국어", "English"):
        verify_navigation(language)
    verify_domain_demo()
    verify_legacy_session()
    verify_unsupported_endpoint()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
