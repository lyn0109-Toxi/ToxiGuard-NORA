"""Synthetic UI cases for input integrity and review preservation."""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from streamlit.testing.v1 import AppTest

from nora.assessment_service import assess_project, project_snapshot
from nora.assurance_demo import build_demo_project
from nora.compound_review import create_compound_project
from nora.i18n import text
from nora.projects import ProjectStore


def start(project, language="English", *, demo_session_id=None):
    app = AppTest.from_file(str(ROOT / "streamlit_app.py"), default_timeout=60)
    app.session_state["nora_project"] = project
    app.session_state["nora_language"] = language
    app.session_state["nav_page"] = "assessment"
    if demo_session_id is not None:
        # This is an AppTest fixture, not an application bypass. Seed exactly
        # the anonymous session whose isolated store the test populated.
        app.session_state["_ntr_demo_session_id"] = demo_session_id
    app.run()
    assert not app.exception, [item.message for item in app.exception]
    return app


def save_inputs(app, language="en"):
    next(button for button in app.button if button.label == text("save_assessment_input", language)).click().run()
    assert not app.exception, [item.message for item in app.exception]


def verify_numeric_inputs(language):
    project = create_compound_project(f"Synthetic numeric validation {language}")
    app = start(project, language)
    locale = "en" if language == "English" else "ko"
    prefix = f"{project.project_id}_liver"
    original = project.assessment_input.to_dict()
    cases = [
        ("ai_training_n", "inf", "Training Sample Size" if locale == "en" else "학습표본 수"),
        ("ai_training_n", "3.7", "Training Sample Size" if locale == "en" else "학습표본 수"),
        ("ai_sensitivity", "150", "Sensitivity (%)"),
        ("ai_sensitivity", "-1", "Sensitivity (%)"),
        ("ai_sensitivity", "NaN", "Sensitivity (%)"),
        ("ai_sensitivity", "not a measurement", "Sensitivity (%)"),
        ("ai_auroc", "1.2", "AUROC (0–1)"),
    ]
    previous_key = None
    for suffix, invalid, label in cases:
        key = f"{prefix}_{suffix}"
        if previous_key and previous_key != key:
            app.text_input(key=previous_key).input("")
        app.text_input(key=key).input(invalid)
        save_inputs(app, locale)
        assert any(label in item.value for item in app.error), [item.value for item in app.error]
        assert app.session_state["nora_project"].assessment_input.to_dict() == original
        assert app.text_input(key=key).value == invalid
        previous_key = key
    app.text_input(key=f"{prefix}_ai_auroc").input("")
    app.text_input(key=f"{prefix}_ai_training_n").input("9007199254740993")
    app.text_input(key=f"{prefix}_ai_sensitivity").input("99.5%")
    save_inputs(app, locale)
    assert not app.error, [item.value for item in app.error]
    saved = app.session_state["nora_project"].assessment_input.ai_model
    assert saved.training_sample_size == 9007199254740993
    assert saved.sensitivity_percent == 99.5
    print(f"PASS: {language}: seven invalid numeric inputs preserve original values and remain editable; valid decimal percentages and exact integer counts save without clipping or rounding")


def verify_imported_modality():
    project = create_compound_project("Synthetic imported modality")
    project.assessment_input.ai_model.domain_modalities = ["Peptide"]
    app = start(project)
    widget = app.multiselect(key=f"{project.project_id}_liver_ai_domain_modalities")
    assert widget.value == ["Peptide"]
    save_inputs(app)
    assert app.session_state["nora_project"].assessment_input.ai_model.domain_modalities == ["Peptide"]
    print("PASS: an imported custom AI modality remains visible and intact when the form opens and saves")


def verify_noop_demo_save():
    project = build_demo_project()
    original_snapshot = project_snapshot(project)
    before = assess_project(project)
    app = start(project)
    save_inputs(app)
    current = app.session_state["nora_project"]
    after = assess_project(current)
    assert project_snapshot(current) == original_snapshot
    assert before.evidence_role == after.evidence_role == 4
    assert before.audit["expert_review_valid"] and after.audit["expert_review_valid"]
    print("PASS: saving unchanged source-linked inputs preserves the expert snapshot and R4 role")


def verify_sidebar_transitions():
    session_id = "a" * 32
    store = ProjectStore(Path(os.environ["NORA_DATA_DIR"]) / "demo_sessions" / session_id / "projects.db")
    project_a = create_compound_project("Synthetic sidebar A")
    project_b = create_compound_project("Synthetic sidebar B")
    project_a.project_name = project_b.project_name = "Identical review name"
    store.save(project_a)
    store.save(project_b)
    app = start(project_a, demo_session_id=session_id)
    selector = app.selectbox(key="saved_project_selector")
    assert any(project_a.project_id[-6:] in option for option in selector.options)
    assert any(project_b.project_id[-6:] in option for option in selector.options)
    question_key = f"{project_a.project_id}_liver_cou_question"
    app.text_area(key=question_key).input("A question saved before loading another project")
    save_inputs(app)
    app.selectbox(key="saved_project_selector").set_value(project_b.project_id).run()
    for locale in ("한국어", "English"):
        app.radio(key="nora_language").set_value(locale).run()
        assert app.selectbox(key="saved_project_selector").value == project_b.project_id
    app.button(key=f"load_saved_{project_a.project_id}").click().run()
    assert not app.exception, [item.message for item in app.exception]
    assert app.session_state["nora_project"].project_id == project_b.project_id
    app.selectbox(key="saved_project_selector").set_value(project_a.project_id).run()
    app.button(key=f"load_saved_{project_b.project_id}").click().run()
    assert app.session_state["nora_project"].assessment_input.context_of_use.question_of_interest == "A question saved before loading another project"
    app.radio(key="nav_page").set_value("assessment").run()
    app.text_area(key=question_key).input("A question saved before starting a new project")
    save_inputs(app)
    app.button(key=f"new_project_{project_a.project_id}").click().run()
    assert not app.exception, [item.message for item in app.exception]
    picker = next(widget for widget in app.selectbox if widget.key and widget.key.startswith("compound_saved_"))
    picker.set_value(project_a.project_id).run()
    restored = app.session_state["nora_project"]
    expected = "A question saved before starting a new project"
    assert restored.project_id == project_a.project_id
    assert restored.assessment_input.context_of_use.question_of_interest == expected
    # Loading the same project remains an explicit restore of its saved state.
    restored.assessment_input.context_of_use.question_of_interest = "Unsaved session-only edit"
    app.run()
    app.selectbox(key="saved_project_selector").set_value(project_a.project_id).run()
    app.button(key=f"load_saved_{project_a.project_id}").click().run()
    assert not app.exception, [item.message for item in app.exception]
    assert app.session_state["nora_project"].assessment_input.context_of_use.question_of_interest == expected
    print("PASS: same-name saved projects remain individually selectable; New and other-project Load preserve edits while same-project Load restores its saved state")


def verify_replacements_and_deletion():
    session_id = "b" * 32
    store = ProjectStore(Path(os.environ["NORA_DATA_DIR"]) / "demo_sessions" / session_id / "projects.db")
    project = create_compound_project("Synthetic replacement preservation")
    store.save(project)
    app = start(project, demo_session_id=session_id)
    question_key = f"{project.project_id}_liver_cou_question"
    for button_prefix, expected in (
        ("load_case", "Edited question before launching a Golden Case"),
        ("strict_demo", "Edited question before launching a source-linked demo"),
    ):
        if app.session_state["nav_page"] != "assessment":
            app.radio(key="nav_page").set_value("assessment").run()
        app.text_area(key=question_key).input(expected)
        save_inputs(app)
        app.button(key=f"{button_prefix}_{project.project_id}").click().run()
        assert not app.exception, [item.message for item in app.exception]
        assert app.session_state["nora_project"].project_id != project.project_id
        assert store.load(project.project_id).assessment_input.context_of_use.question_of_interest == expected
        app.radio(key="nav_page").set_value("overview").run()
        picker = next(widget for widget in app.selectbox if widget.key and widget.key.startswith("compound_saved_"))
        picker.set_value(project.project_id).run()
        assert app.session_state["nora_project"].project_id == project.project_id
        assert app.session_state["nora_project"].assessment_input.context_of_use.question_of_interest == expected
    # Deleting another record leaves the active review in place.
    other = create_compound_project("Synthetic deleted other review")
    store.save(other)
    app.run()
    app.selectbox(key="saved_project_selector").set_value(other.project_id).run()
    app.button(key=f"delete_saved_{project.project_id}").click().run()
    assert not app.exception, [item.message for item in app.exception]
    assert app.session_state["nora_project"].project_id == project.project_id
    assert store.load(other.project_id) is None
    # Deleting the active record clears its editor. Later autosave transitions
    # must not recreate the explicitly deleted record from an old live object.
    app.selectbox(key="saved_project_selector").set_value(project.project_id).run()
    app.button(key=f"delete_saved_{project.project_id}").click().run()
    assert not app.exception, [item.message for item in app.exception]
    blank = app.session_state["nora_project"]
    assert blank.project_id != project.project_id and not blank.compound_name
    assert store.load(project.project_id) is None
    app.button(key=f"new_project_{blank.project_id}").click().run()
    assert not app.exception, [item.message for item in app.exception]
    assert store.load(project.project_id) is None
    print("PASS: Golden Case and source-linked demo launches preserve prior edits; deleting another review keeps the active editor, and deleting the active review cannot be undone by a later New/autosave transition")


def main():
    global assess_project, project_snapshot, build_demo_project
    global create_compound_project, text, ProjectStore
    with tempfile.TemporaryDirectory(prefix="ntr-input-safety-ui-") as data_dir:
        os.environ["NORA_DATA_DIR"] = data_dir
        os.environ["NTR_ACCESS_MODE"] = "public_demo"
        # A hot reload can replace old imported fixture classes. Warm the app
        # first, then use the same source generation for all test fixtures.
        probe = AppTest.from_file(str(ROOT / "streamlit_app.py"), default_timeout=60).run()
        assert not probe.exception, [item.message for item in probe.exception]
        from nora.assessment_service import assess_project, project_snapshot
        from nora.assurance_demo import build_demo_project
        from nora.compound_review import create_compound_project
        from nora.i18n import text
        from nora.projects import ProjectStore

        for language in ("한국어", "English"):
            verify_numeric_inputs(language)
        verify_imported_modality()
        verify_noop_demo_save()
        verify_sidebar_transitions()
        verify_replacements_and_deletion()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
