"""Real Streamlit visual-navigation check, isolated from stub-based unit tests."""
from __future__ import annotations

import sys
import re
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from streamlit.testing.v1 import AppTest

from nora.assessment_service import project_snapshot
from nora.assurance_demo import build_demo_project
from nora.i18n import localize_result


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
    print(f"PASS: {language}: visual navigation preserves input and review; R4 hero exposes toxicity and development signals")


def main() -> int:
    for language in ("한국어", "English"):
        verify_navigation(language)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
