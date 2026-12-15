"""Versioned public-source examples, never an approved toxicology assessment."""
from __future__ import annotations

from copy import deepcopy
from pathlib import Path

from .case_evidence_service import apply_case_evidence, load_case_evidence_json
from .compound_review import create_compound_project

CATALOG = {"ckd508": {"name": "CKD-508 / ACL-508", "file": "ckd508_reference_facts.json"}}
DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "public_cases"


def public_case_evidence(case_id: str = "ckd508") -> dict:
    if case_id not in CATALOG:
        raise ValueError("Unknown public reference case.")
    return load_case_evidence_json((DATA_DIR / CATALOG[case_id]["file"]).read_bytes())


def public_case_for_name(name: str) -> str | None:
    if not isinstance(name, str):
        return None
    normalized = " ".join(name.split()).casefold()
    for case_id in CATALOG:
        data = public_case_evidence(case_id)
        if normalized in {data["compound_name"].casefold(), *(v.casefold() for v in data["aliases"])}:
            return case_id
    return None


def create_public_case(case_id: str = "ckd508"):
    data = public_case_evidence(case_id)
    project = create_compound_project(data["compound_name"])
    project.project_name = f"{data['compound_name']} · 공개 근거 검토"
    project.description = "Versioned public reference facts; source-checked curation, no customer study files or expert approval."
    apply_case_evidence(project, data)
    return project
