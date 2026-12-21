from __future__ import annotations

import json
import os
import sqlite3
import unicodedata
import uuid
from hashlib import sha256
from copy import deepcopy
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import __project_schema_version__

SUPPORTED_PROJECT_SCHEMAS = frozenset({"nora-project-1", "nora-project-1.0", "nora-project-1.1", "nora-project-1.2", __project_schema_version__})
from .evidence import DocumentRecord, EvidenceAssertion
from .models import AssessmentInput
from .endpoint_profiles import PROFILE_BY_KEY, profile_for_endpoint


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _normalized_compound_text(value: str) -> str:
    """Normalize display whitespace and width, without chemical identity inference."""
    return " ".join(unicodedata.normalize("NFKC", value).split())


@dataclass
class AuditEvent:
    event_id: str
    timestamp_utc: str
    action: str
    actor: str
    detail: str

    def to_dict(self) -> dict[str, str]:
        return asdict(self)

    @classmethod
    def create(cls, action: str, detail: str, actor: str = "현재 사용자") -> "AuditEvent":
        return cls(
            event_id=f"AUD-{uuid.uuid4().hex[:12]}",
            timestamp_utc=utc_now(),
            action=action,
            actor=actor or "현재 사용자",
            detail=detail,
        )

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "AuditEvent":
        return cls(
            event_id=str(payload.get("event_id", "")),
            timestamp_utc=str(payload.get("timestamp_utc", "")),
            action=str(payload.get("action", "")),
            actor=str(payload.get("actor", "")),
            detail=str(payload.get("detail", "")),
        )


@dataclass
class ProjectBundle:
    project_id: str
    project_name: str
    created_at_utc: str
    updated_at_utc: str
    owner: str
    description: str
    assessment_input: AssessmentInput
    documents: list[DocumentRecord] = field(default_factory=list)
    assertions: list[EvidenceAssertion] = field(default_factory=list)
    audit_events: list[AuditEvent] = field(default_factory=list)
    last_result: dict[str, Any] | None = None
    assessment_history: list[dict[str, Any]] = field(default_factory=list)
    endpoint_workspaces: dict[str, dict[str, Any]] = field(default_factory=dict)
    compound_name: str = ""
    compound_lookup: dict[str, Any] = field(default_factory=dict)
    validation_runs: list[dict[str, Any]] = field(default_factory=list)
    structure_runs: list[dict[str, Any]] = field(default_factory=list)
    case_evidence: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def new(cls, name: str = "새 NTR 프로젝트", owner: str = "") -> "ProjectBundle":
        now = utc_now()
        return cls(
            project_id=f"PRJ-{uuid.uuid4().hex[:12]}",
            project_name=name,
            created_at_utc=now,
            updated_at_utc=now,
            owner=owner,
            description="",
            assessment_input=AssessmentInput(),
            audit_events=[AuditEvent.create("프로젝트 생성", name, owner or "현재 사용자")],
        )

    def touch(self) -> None:
        self.updated_at_utc = utc_now()

    def archive_last_result(self) -> None:
        if self.last_result is not None:
            self.assessment_history.append(self.last_result)
            self.last_result = None

    def add_event(self, action: str, detail: str, actor: str | None = None) -> None:
        self.audit_events.append(AuditEvent.create(action, detail, actor or self.owner or "현재 사용자"))
        self.touch()

    def to_dict(self) -> dict[str, Any]:
        compound_name = getattr(self, "compound_name", "")
        if not isinstance(compound_name, str):
            raise ValueError("compound_name must be a string.")
        from .compound_lookup_service import validate_lookup_state
        validate_lookup_state(getattr(self, "compound_lookup", {}), compound_name=compound_name)
        validation_runs = getattr(self, "validation_runs", [])
        validate_validation_runs(validation_runs, self.project_id, compound_name or self.assessment_input.product.active_substance)
        from .structure_prediction_service import validate_structure_runs
        structure_runs = getattr(self, "structure_runs", [])
        validate_structure_runs(structure_runs, self.project_id)
        from .case_evidence_service import validate_case_evidence
        validate_case_evidence(getattr(self, "case_evidence", {}), compound_name=compound_name or self.assessment_input.product.active_substance)
        return {
            "schema_version": __project_schema_version__,
            "project_id": self.project_id,
            "project_name": self.project_name,
            "compound_name": compound_name,
            "compound_lookup": deepcopy(getattr(self, "compound_lookup", {})),
            "validation_runs": deepcopy(validation_runs),
            "structure_runs": deepcopy(structure_runs),
            "case_evidence": deepcopy(getattr(self, "case_evidence", {})),
            "created_at_utc": self.created_at_utc,
            "updated_at_utc": self.updated_at_utc,
            "owner": self.owner,
            "description": self.description,
            "assessment_input": self.assessment_input.to_dict(),
            "documents": [item.to_dict() for item in self.documents],
            "assertions": [item.to_dict() for item in self.assertions],
            "audit_events": [item.to_dict() for item in self.audit_events],
            "last_result": self.last_result,
            "assessment_history": self.assessment_history,
            "endpoint_workspaces": self.endpoint_workspaces,
        }

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "ProjectBundle":
        if not isinstance(payload, dict):
            raise ValueError("Project data must be an object.")
        if "schema_version" in payload and (not isinstance(payload["schema_version"], str)
                                            or payload["schema_version"] not in SUPPORTED_PROJECT_SCHEMAS):
            raise ValueError("지원하지 않는 프로젝트 형식입니다. 시연·평가·보고서 JSON은 프로젝트가 아닙니다. / Unsupported project schema; simulation, evaluation and report JSON are separate formats.")
        for name in ("documents", "assertions", "audit_events", "assessment_history"):
            values = payload.get(name, [])
            if not isinstance(values, list) or not all(isinstance(item, dict) for item in values):
                raise ValueError(f"{name} must be a list of objects.")
        if payload.get("last_result") is not None and not isinstance(payload["last_result"], dict):
            raise ValueError("last_result must be an object or null.")
        compound_name = payload.get("compound_name", "")
        if not isinstance(compound_name, str):
            raise ValueError("compound_name must be a string.")
        lookup = payload.get("compound_lookup", {})
        if not isinstance(lookup, dict):
            raise ValueError("compound_lookup must be an object.")
        # Validate before persisting imported search results or manual overrides.
        from .compound_lookup_service import validate_lookup_state
        validate_lookup_state(lookup, compound_name=compound_name)
        workspaces = payload.get("endpoint_workspaces", {})
        if not isinstance(workspaces, dict):
            raise ValueError("endpoint_workspaces must be an object.")
        for key, entry in workspaces.items():
            if not isinstance(key, str) or not isinstance(entry, dict):
                raise ValueError("Each endpoint workspace must be an object with a string key.")
            saved_input = AssessmentInput.from_dict(entry.get("assessment_input", {}))
            profile = profile_for_endpoint(saved_input.context_of_use.target_endpoint)
            if key not in PROFILE_BY_KEY or profile is None or profile.key != key:
                raise ValueError("Workspace key and input endpoint must match.")
            if not isinstance(entry.get("assertions", []), list) or not all(isinstance(a, dict) for a in entry.get("assertions", [])):
                raise ValueError("Workspace assertions must be a list of objects.")
            if entry.get("last_result") is not None and not isinstance(entry["last_result"], dict):
                raise ValueError("Workspace last_result must be an object or null.")
            if not isinstance(entry.get("assessment_history", []), list):
                raise ValueError("Workspace assessment_history must be a list.")
        project = cls(
            project_id=str(payload.get("project_id") or f"PRJ-{uuid.uuid4().hex[:12]}"),
            project_name=str(payload.get("project_name", "NTR 프로젝트")),
            created_at_utc=str(payload.get("created_at_utc", utc_now())),
            updated_at_utc=str(payload.get("updated_at_utc", utc_now())),
            owner=str(payload.get("owner", "")),
            description=str(payload.get("description", "")),
            assessment_input=AssessmentInput.from_dict(payload.get("assessment_input", {})),
            documents=[DocumentRecord.from_dict(item) for item in payload.get("documents", [])],
            assertions=[EvidenceAssertion.from_dict(item) for item in payload.get("assertions", [])],
            audit_events=[AuditEvent.from_dict(item) for item in payload.get("audit_events", [])],
            last_result=payload.get("last_result"),
            assessment_history=list(payload.get("assessment_history", [])),
            endpoint_workspaces=deepcopy(workspaces),
            compound_name=compound_name,
            compound_lookup=deepcopy(lookup),
            validation_runs=deepcopy(payload.get("validation_runs", [])),
            structure_runs=deepcopy(payload.get("structure_runs", [])),
            case_evidence=deepcopy(payload.get("case_evidence", {})),
        )
        _portable_json(project.to_dict())
        return project


MAX_VALIDATION_RUNS = 20


def validation_json_hash(value: Any) -> str:
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return sha256(encoded.encode("utf-8")).hexdigest()


def validation_input_fingerprint(project_id: str, compound_name: str, endpoint_key: str, input_sha256: str,
                                 settings: dict, dataset_metadata: dict, source: str) -> str:
    return validation_json_hash({"project_id": project_id, "compound_name": compound_name,
                                "endpoint_key": endpoint_key, "input_sha256": input_sha256,
                                "settings": settings, "dataset_metadata": dataset_metadata, "source": source})


def validate_validation_runs(runs: Any, project_id: str, compound_name: str) -> None:
    """Keep portable analysis artifacts bounded and separate from assessment evidence."""
    if not isinstance(runs, list) or len(runs) > MAX_VALIDATION_RUNS:
        raise ValueError("validation_runs must be a list of at most 20 analysis records.")
    identifiers = set()
    required = {"schema_version", "run_id", "project_id", "compound_name", "endpoint_key", "created_at_utc",
                "source", "input_sha256", "settings_sha256", "input_fingerprint", "report_sha256",
                "settings", "dataset_metadata", "report"}
    for run in runs:
        if not isinstance(run, dict) or set(run) != required:
            raise ValueError("Invalid validation run schema.")
        if run["schema_version"] != "nora-validation-run-1" or run["project_id"] != project_id:
            raise ValueError("Validation run belongs to a different project.")
        if not isinstance(run["compound_name"], str) or len(run["compound_name"]) > 2000:
            raise ValueError("Invalid historical validation compound identity.")
        if run["endpoint_key"] not in PROFILE_BY_KEY or run["source"] not in {"synthetic_demo", "user_csv"}:
            raise ValueError("Invalid validation endpoint or source.")
        if not isinstance(run["run_id"], str) or not run["run_id"].startswith("VAL-") or run["run_id"] in identifiers:
            raise ValueError("Validation run IDs must be unique.")
        identifiers.add(run["run_id"])
        try:
            timestamp = datetime.fromisoformat(run["created_at_utc"].replace("Z", "+00:00"))
            if timestamp.tzinfo is None:
                raise ValueError("Timezone required.")
        except (AttributeError, TypeError, ValueError) as exc:
            raise ValueError("Invalid validation timestamp.") from exc
        for key in ("input_sha256", "settings_sha256", "input_fingerprint", "report_sha256"):
            value = run[key]
            if not isinstance(value, str) or len(value) != 64 or any(c not in "0123456789abcdef" for c in value):
                raise ValueError("Invalid validation content hash.")
        settings, metadata, report = run["settings"], run["dataset_metadata"], run["report"]
        if not isinstance(settings, dict) or set(settings) != {"mode", "threshold", "seed", "bootstrap_resamples", "models"}:
            raise ValueError("Invalid validation settings.")
        if settings["mode"] not in {"predictions", "training"}:
            raise ValueError("Invalid validation mode.")
        threshold = settings["threshold"]
        if type(threshold) not in {float, int} or not 0 <= threshold <= 1:
            raise ValueError("Invalid validation threshold.")
        if type(settings["seed"]) is not int or not 0 <= settings["seed"] < 2**32:
            raise ValueError("Invalid validation seed.")
        if type(settings["bootstrap_resamples"]) is not int or not 100 <= settings["bootstrap_resamples"] <= 1000:
            raise ValueError("Invalid bootstrap resample count.")
        if not isinstance(settings["models"], list) or len(settings["models"]) > 3 or any(model not in {"logistic", "random_forest", "gradient_boosting"} for model in settings["models"]) or len(set(settings["models"])) != len(settings["models"]):
            raise ValueError("Invalid validation model selection.")
        if not isinstance(metadata, dict) or set(metadata) != {"dataset_version", "ground_truth_reference", "context_of_use", "reviewer", "group_basis"} or not all(isinstance(v, str) and len(v) <= 2000 for v in metadata.values()):
            raise ValueError("Invalid validation dataset metadata.")
        if not all(metadata[key].strip() for key in ("dataset_version", "ground_truth_reference", "context_of_use")) or metadata["group_basis"] not in {"compound", "scaffold", "study", "donor"}:
            raise ValueError("Dataset version, reference, context and group basis are required.")
        expected_kind = "predictions" if settings["mode"] == "predictions" else "benchmark"
        if not isinstance(report, dict) or report.get("kind") != expected_kind:
            raise ValueError("Validation report and analysis mode must match.")
        _validation_json_types(run)
        if expected_kind == "predictions":
            _validation_prediction_report(report)
        else:
            models = report.get("models")
            if not isinstance(models, list) or not 1 <= len(models) <= 4:
                raise ValueError("Invalid benchmark model reports.")
            model_ids = [model.get("model_id") if isinstance(model, dict) else None for model in models]
            if any(not isinstance(name, str) for name in model_ids) or len(set(model_ids)) != len(model_ids) or report.get("selected_model") not in model_ids:
                raise ValueError("Invalid benchmark model identity.")
            for model in models:
                _validation_prediction_report(model.get("validation"))
                if not isinstance(model.get("predictions"), list) or len(model["predictions"]) != model["validation"]["n"]:
                    raise ValueError("Invalid benchmark prediction records.")
        try:
            encoded = json.dumps(run, ensure_ascii=False, sort_keys=True, allow_nan=False)
            if len(encoded.encode("utf-8")) > 5_000_000:
                raise ValueError("Validation report exceeds the portable size limit.")
            if run["settings_sha256"] != validation_json_hash(settings) or run["report_sha256"] != validation_json_hash(report):
                raise ValueError("Validation settings or report hash mismatch.")
            expected = validation_input_fingerprint(project_id, run["compound_name"], run["endpoint_key"], run["input_sha256"], settings, metadata, run["source"])
            if run["input_fingerprint"] != expected:
                raise ValueError("Validation input fingerprint mismatch.")
        except (TypeError, OverflowError) as exc:
            raise ValueError("Validation reports must contain portable finite JSON values.") from exc


def _validation_json_types(value: Any, depth: int = 0) -> None:
    if depth > 32:
        raise ValueError("Validation JSON is too deeply nested.")
    if value is None or type(value) in {str, bool, int}:
        return
    if type(value) is float:
        if value != value or abs(value) == float("inf"):
            raise ValueError("Validation JSON must contain finite numbers.")
        return
    if isinstance(value, list):
        for item in value:
            _validation_json_types(item, depth + 1)
        return
    if isinstance(value, dict) and all(isinstance(key, str) for key in value):
        for item in value.values():
            _validation_json_types(item, depth + 1)
        return
    raise ValueError("Validation JSON requires string object keys and portable values.")


def _validation_prediction_report(report: Any) -> None:
    if not isinstance(report, dict) or report.get("kind") != "predictions":
        raise ValueError("Invalid classification metric report.")
    if type(report.get("n")) is not int or not 1 <= report["n"] <= 2000 or type(report.get("group_count")) is not int or not 1 <= report["group_count"] <= report["n"]:
        raise ValueError("Invalid classification sample or group counts.")
    confusion = report.get("confusion")
    if not isinstance(confusion, dict) or set(confusion) != {"tn", "fp", "fn", "tp"} or any(type(v) is not int or v < 0 for v in confusion.values()) or sum(confusion.values()) != report["n"]:
        raise ValueError("Invalid classification confusion counts.")
    if not isinstance(report.get("metrics"), dict) or not report["metrics"] or not all(isinstance(item, dict) and "value" in item for item in report["metrics"].values()):
        raise ValueError("Invalid classification metrics.")
    if not isinstance(report.get("curves"), dict) or not all(isinstance(report["curves"].get(name), list) for name in ("roc", "pr", "calibration")):
        raise ValueError("Invalid classification curves.")


def _project_payload(project: ProjectBundle) -> dict[str, Any]:
    """Retain a new identity field even on a pre-update live Streamlit object."""
    payload = project.to_dict()
    compound_name = getattr(project, "compound_name", "")
    if not isinstance(compound_name, str):
        raise ValueError("compound_name must be a string.")
    payload["compound_name"] = compound_name
    payload["compound_lookup"] = deepcopy(getattr(project, "compound_lookup", {}))
    runs = getattr(project, "validation_runs", [])
    validate_validation_runs(runs, project.project_id, compound_name or project.assessment_input.product.active_substance)
    payload["validation_runs"] = deepcopy(runs)
    from .structure_prediction_service import validate_structure_runs
    structure_runs = getattr(project, "structure_runs", [])
    validate_structure_runs(structure_runs, project.project_id)
    payload["structure_runs"] = deepcopy(structure_runs)
    return payload


def _portable_json(payload: dict[str, Any], *, indent: int | None = None) -> str:
    """SQLite JSON functions and exported projects require finite JSON numbers."""
    try:
        return json.dumps(payload, ensure_ascii=False, allow_nan=False, indent=indent)
    except (ValueError, TypeError, OverflowError) as exc:
        raise ValueError("Project data contains a non-finite or non-JSON value; review the original input.") from exc


class ProjectStore:
    """Small local SQLite store for prototype project persistence.

    Streamlit Community Cloud filesystems may be ephemeral. The app therefore also
    supports explicit JSON export/import; SQLite is a convenience for local pilots.
    """

    def __init__(self, path: str | Path | None = None) -> None:
        default_dir = Path(os.environ.get("NORA_DATA_DIR", Path.cwd() / ".nora_data"))
        default_dir.mkdir(parents=True, exist_ok=True)
        self.path = Path(path) if path else default_dir / "projects.db"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path)
        connection.row_factory = sqlite3.Row
        return connection

    @contextmanager
    def _connection(self):
        connection = self._connect()
        try:
            yield connection
        finally:
            connection.close()

    def _initialize(self) -> None:
        with self._connection() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS projects (
                    project_id TEXT PRIMARY KEY,
                    project_name TEXT NOT NULL,
                    owner TEXT,
                    created_at_utc TEXT NOT NULL,
                    updated_at_utc TEXT NOT NULL,
                    payload_json TEXT NOT NULL
                )
                """
            )
            connection.commit()

    def save(self, project: ProjectBundle) -> None:
        updated_at = utc_now()
        data = _project_payload(project)
        data["updated_at_utc"] = updated_at
        payload = _portable_json(data)
        with self._connection() as connection:
            connection.execute(
                """
                INSERT INTO projects(project_id, project_name, owner, created_at_utc, updated_at_utc, payload_json)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(project_id) DO UPDATE SET
                    project_name=excluded.project_name,
                    owner=excluded.owner,
                    updated_at_utc=excluded.updated_at_utc,
                    payload_json=excluded.payload_json
                """,
                (
                    project.project_id,
                    project.project_name,
                    project.owner,
                    project.created_at_utc,
                    updated_at,
                    payload,
                ),
            )
            connection.commit()
        project.updated_at_utc = updated_at

    def load(self, project_id: str) -> ProjectBundle | None:
        with self._connection() as connection:
            row = connection.execute(
                "SELECT payload_json FROM projects WHERE project_id = ?", (project_id,)
            ).fetchone()
        if not row:
            return None
        return ProjectBundle.from_dict(json.loads(row["payload_json"]))

    def delete(self, project_id: str) -> None:
        with self._connection() as connection:
            connection.execute("DELETE FROM projects WHERE project_id = ?", (project_id,))
            connection.commit()

    def list_projects(self) -> list[dict[str, str]]:
        with self._connection() as connection:
            rows = connection.execute(
                """
                SELECT project_id, project_name, owner, created_at_utc, updated_at_utc
                FROM projects
                ORDER BY updated_at_utc DESC
                """
            ).fetchall()
        return [dict(row) for row in rows]

    def list_compound_projects(self) -> list[dict[str, str]]:
        """List ingredient metadata without constructing scientific workspaces.

        Legacy records use the explicitly entered active substance as their
        display name. A matching name never merges projects or selects one.
        """
        with self._connection() as connection:
            rows = connection.execute(
                """
                SELECT project_id, project_name, owner, created_at_utc, updated_at_utc,
                    CASE WHEN json_valid(payload_json)
                         THEN json_type(payload_json, '$.compound_name') ELSE 'invalid' END AS compound_type,
                    CASE WHEN json_valid(payload_json)
                         THEN json_extract(payload_json, '$.compound_name') END AS declared_name,
                    CASE WHEN json_valid(payload_json)
                         THEN json_extract(payload_json, '$.assessment_input.product.active_substance') END AS legacy_name
                FROM projects
                ORDER BY updated_at_utc DESC, project_id
                """
            ).fetchall()
        result = []
        for row in rows:
            item = dict(row)
            declared_type = item.pop("compound_type")
            declared_name = item.pop("declared_name")
            legacy_name = item.pop("legacy_name")
            # Explicit null/non-string identities are not valid project files.
            # Leave such rows to the existing full project import validation.
            if declared_type not in {None, "text"}:
                continue
            name = _normalized_compound_text(declared_name or "")
            if not name and isinstance(legacy_name, str):
                name = _normalized_compound_text(legacy_name)
            if name:
                item["compound_name"] = name
                result.append(item)
        return result


def project_json_bytes(project: ProjectBundle) -> bytes:
    return _portable_json(_project_payload(project), indent=2).encode("utf-8")


def load_project_json(data: bytes) -> ProjectBundle:
    try:
        payload = json.loads(data.decode("utf-8-sig"))
        return ProjectBundle.from_dict(payload)
    except (TypeError, AttributeError, KeyError, OverflowError) as exc:
        raise ValueError("Invalid project data; review its fields and value types.") from exc
