"""Project and endpoint transitions shared by the UI and behavioral tests.

This module owns ephemeral display invalidation, not scientific interpretation.
It accepts the real session mapping and project; no global store is selected here.
"""
from __future__ import annotations

from collections.abc import MutableMapping
from typing import Any

from .endpoint_workspace import switch_endpoint


def clear_assessment_widgets(state: MutableMapping[str, Any], project_id: str, endpoint_key: str = "") -> None:
    prefix = f"{project_id}_{endpoint_key}_" if endpoint_key else f"{project_id}_"
    for name in list(state):
        if isinstance(name, str) and name.startswith(prefix):
            del state[name]


def clear_prepared_reports(state: MutableMapping[str, Any], project_id: str) -> None:
    """Forget readiness tokens; existing immutable report bytes remain unchanged."""
    for name in list(state):
        if (isinstance(name, str) and name.endswith("_pdf_ready")
                and f"_{project_id}_" in name):
            del state[name]


def close_auxiliary_view(state: MutableMapping[str, Any]) -> None:
    """Discard only isolated demo/evaluation controls when returning to a case."""
    for name in list(state):
        if isinstance(name, str) and name.startswith(("ly03_simulation_", "semantic_eval_", "nme_")):
            del state[name]
    state["ntr_workspace_view"] = "project"


def activate_project(state: MutableMapping[str, Any], value: Any, *, page: str = "overview") -> None:
    """Open a project without carrying another compound's input/display state.

    Saving a previous project is a host decision and must finish before calling.
    The passed project is not edited, assessed, approved or persisted here.
    """
    previous = state.get("nora_project")
    identities = {getattr(previous, "project_id", ""), value.project_id} - {""}
    for project_id in identities:
        clear_assessment_widgets(state, project_id)
        clear_prepared_reports(state, project_id)
        for field in ("project_name", "project_owner", "project_desc"):
            state.pop(f"{field}_{project_id}", None)
    close_auxiliary_view(state)
    for name in ("compound_lookup_ui_error", "preclinical_focus", "structure_prediction_open"):
        state.pop(name, None)
    state.update({
        "nora_project": value,
        "assessment_result": None,
        "compound_name_required": False,
        "compound_name_error": "",
        "endpoint_navigation_revision": state.get("endpoint_navigation_revision", 0) + 1,
        "pending_nav_page": page,
    })


def invalidate_project_outputs(state: MutableMapping[str, Any], project: Any) -> None:
    """Archive the old assessment and invalidate prepared downloads after edits."""
    project.archive_last_result()
    state["assessment_result"] = None
    clear_prepared_reports(state, project.project_id)


def select_endpoint(state: MutableMapping[str, Any], project: Any, key: str) -> None:
    """Validate/switch first, then update the session as one successful action.

    A rejected endpoint leaves session state unchanged. The endpoint module owns
    scientific workspace preservation and validates the requested compound.
    """
    switch_endpoint(project, key)
    clear_assessment_widgets(state, project.project_id, key)
    clear_prepared_reports(state, project.project_id)
    state.update({
        "assessment_result": None,
        "compound_name_required": False,
        "compound_name_error": "",
        "preclinical_focus": key,
        "endpoint_navigation_revision": state.get("endpoint_navigation_revision", 0) + 1,
        "pending_nav_page": "assessment",
    })
