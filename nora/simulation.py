"""Canonical, read-only LY-03 fiction. Never an assessment or project importer.

Only the repository's two scenario specifications are read. No user payload,
network client, ProjectBundle, assertion or role engine is accepted here.
"""
from __future__ import annotations

from copy import deepcopy
import csv
from hashlib import sha256
import io
import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
CASE_PATH = "data/simulations/LY03_SCIENTIFIC_PRODUCTION_CASE.json"
VISUAL_PATH = "data/simulations/LY03_VISUAL_DATA.json"
SCHEMA = "ntr-simulation-1"
RENDERER_VERSION = "ly03-simulation-1"
FICTION_LABEL = "가상 시연 / SYNTHETIC DATA"
SCENE_IDS = ("liver", "cardiac", "kidney", "pharmacology", "rat", "protocol", "exposure")
SOURCE_HASHES = {
    CASE_PATH: "760e566d842f4b6d70a903f098d41d9f108c124cc8b42c5318a820fcc661643d",
    VISUAL_PATH: "4afcae7553054db9e832a5a320e8531d0a98b84c6b96b766377f51b24842d63f",
}


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(",", ":"))


def _read(relative: str) -> tuple[dict, str]:
    raw = (ROOT / relative).read_bytes()
    if len(raw) > 128_000:
        raise ValueError("Packaged simulation scenario exceeds its size limit")
    digest = sha256(raw).hexdigest()
    if digest != SOURCE_HASHES[relative]:
        raise ValueError("Packaged simulation scenario integrity check failed")
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError("Duplicate simulation scenario field")
            result[key] = value
        return result
    data = json.loads(raw, object_pairs_hook=pairs,
                      parse_constant=lambda _: (_ for _ in ()).throw(ValueError("Non-finite simulation value")))
    if not isinstance(data, dict) or data.get("fictional") is not True:
        raise ValueError("Only the packaged fictional LY-03 scenario is supported")
    return data, digest


def load_simulation_snapshot() -> dict:
    """Return a fresh canonical snapshot, isolated from all real review state."""
    case, case_hash = _read(CASE_PATH)
    visual, visual_hash = _read(VISUAL_PATH)
    if case.get("schema_version") != "ly03-fictional-production-case-1" or visual.get("schema_version") != "ly03-film-fiction-1":
        raise ValueError("Unsupported packaged LY-03 scenario version")
    project = case["project"]
    if (project["real_compound"] is not False or any(project[key] is not None for key in
            ("smiles", "sdf", "pubchem_cid", "real_registry_id"))
            or any(s["is_real_source"] is not False or s["url"] is not None for s in case["sources"])):
        raise ValueError("A simulation must not acquire a real chemical or study identity")
    # The production specification is authoritative; the visual specification
    # independently catches accidental drift in the quantities shown on screen.
    checks = (
        (case["liver_NAM"]["albumin"]["donor_means"], visual["liver"]["albumin_percent_vehicle"]),
        (case["liver_NAM"]["ATP"]["donor_means"], visual["liver"]["atp_percent_vehicle"]),
        (case["kidney_NAM"]["albumin_uptake"]["donor_means"], visual["kidney"]["albumin_uptake_percent_vehicle"]),
        (case["kidney_NAM"]["KIM1"]["donor_means"], visual["kidney"]["kim1_relative_vehicle"]),
        (case["cardiac_hERG"]["highest_tested_concentration"]["value"], visual["cardiac"]["highest_tested_nominal_concentration_uM"]),
        (case["cardiac_hERG"]["IC50"]["exact_value"], visual["cardiac"]["ic50_numeric_value"]),
        (case["existing_rat_report"]["report_conclusion"]["NOAEL"]["value"], visual["animal"]["noael_mg_kg_day"]),
        (case["existing_rat_report"]["report_conclusion"]["LOAEL"]["value"], visual["animal"]["loael_mg_kg_day"]),
        (case["pharmacology"]["value"], visual["pharmacology"]["value"]),
        (case["clinical_protocol"]["planned_enrollment"], visual["clinical"]["protocol_target_participants"]),
        (case["exposure_gap"]["measured_human_unbound_Cmax"], visual["clinical"]["observed_human_cmax_unbound"]),
    )
    if any(left != right for left, right in checks):
        raise ValueError("LY-03 scientific and visual scenario values disagree")
    if (case["cardiac_hERG"]["IC50"]["exact_value"] is not None
            or case["cardiac_hERG"]["unbound_concentration"] is not None
            or case["exposure_gap"]["measured_human_unbound_Cmax"] is not None
            or case["exposure_gap"]["current_app_concentration_ratio"]["ratio"] is not None
            or case["clinical_protocol"]["registered"] is not False):
        raise ValueError("LY-03 missing inputs must stay unknown; no ratio or registry may be invented")
    scientific_fields = ("project", "sources", "pharmacology", "liver_NAM", "cardiac_hERG", "kidney_NAM",
                         "existing_rat_report", "clinical_protocol", "exposure_gap", "nam_followup_priorities")
    result = {
        "schema_version": SCHEMA, "mode": "simulation", "fictional": True,
        "persistent_label": FICTION_LABEL, "renderer_version": RENDERER_VERSION,
        "scenario_id": "LY-03", "scenario_version": case["curation_version"],
        "provenance": [
            {"path": CASE_PATH, "source_specification": "docs/ly03_video/LY03_SCIENTIFIC_PRODUCTION_CASE.json",
             "schema_version": case["schema_version"], "sha256": case_hash},
            {"path": VISUAL_PATH, "source_specification": "docs/ly03_video/LY03_VISUAL_DATA.json",
             "schema_version": visual["schema_version"], "sha256": visual_hash},
        ],
        "case": {key: deepcopy(case[key]) for key in scientific_fields},
        "scene_ids": list(SCENE_IDS),
        "invariants": {"real_evidence_adoption": False, "assertion_approval": False,
                       "r_role_promotion": False, "human_safe_dose": None,
                       "concentration_ratio": None, "independent_study_count": None},
    }
    result["snapshot_sha256"] = sha256(_json(result).encode()).hexdigest()
    return result


def validate_simulation_snapshot(snapshot: dict | None = None) -> dict:
    """Only this packaged canonical scenario may enter the visual renderer."""
    expected = load_simulation_snapshot()
    if snapshot is not None:
        try:
            matches = _json(snapshot) == _json(expected)
        except (ValueError, TypeError, OverflowError) as exc:
            raise ValueError("Invalid simulation snapshot") from exc
        if not matches:
            raise ValueError("Only the unmodified canonical LY-03 simulation snapshot is supported")
    return expected


def build_simulation_json(snapshot: dict | None = None) -> bytes:
    return (json.dumps(validate_simulation_snapshot(snapshot), ensure_ascii=False, sort_keys=True,
                       allow_nan=False, indent=2) + "\n").encode("utf-8")


def build_simulation_csv(snapshot: dict | None = None) -> bytes:
    """Lossless leaf values, including explicit nulls; provenance on every row."""
    data = validate_simulation_snapshot(snapshot)
    stream = io.StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow(["path", "value_json", "fiction_label", "scenario_id", "scenario_version",
                     "snapshot_sha256", "source_scenario", "source_scenario_sha256"])
    def walk(value, path):
        if isinstance(value, dict) and value:
            for key, item in value.items():
                yield from walk(item, path + "/" + key.replace("~", "~0").replace("/", "~1"))
        elif isinstance(value, list) and value:
            for index, item in enumerate(value):
                yield from walk(item, path + "/" + str(index))
        else:
            yield path, _json(value)
    for path, value in walk(data, ""):
        writer.writerow([path, value, FICTION_LABEL, data["scenario_id"], data["scenario_version"],
                         data["snapshot_sha256"], CASE_PATH, data["provenance"][0]["sha256"]])
    return ("\ufeff" + stream.getvalue()).encode("utf-8")
