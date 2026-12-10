from __future__ import annotations

import json
import os
import sqlite3
import unicodedata
import uuid
from copy import deepcopy
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import __project_schema_version__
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
        return {
            "schema_version": __project_schema_version__,
            "project_id": self.project_id,
            "project_name": self.project_name,
            "compound_name": compound_name,
            "compound_lookup": deepcopy(getattr(self, "compound_lookup", {})),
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
        )
        _portable_json(project.to_dict())
        return project


def _project_payload(project: ProjectBundle) -> dict[str, Any]:
    """Retain a new identity field even on a pre-update live Streamlit object."""
    payload = project.to_dict()
    compound_name = getattr(project, "compound_name", "")
    if not isinstance(compound_name, str):
        raise ValueError("compound_name must be a string.")
    payload["compound_name"] = compound_name
    payload["compound_lookup"] = deepcopy(getattr(project, "compound_lookup", {}))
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
