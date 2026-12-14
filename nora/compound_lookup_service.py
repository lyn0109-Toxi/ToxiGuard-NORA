"""Keep public reference originals separate from editable compound review notes.

Lookup never changes measured NAM/AI inputs or approves evidence assertions.
The original source is retained as an external reference, including attribution.
"""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
from hashlib import sha256
import json
from typing import Any, TYPE_CHECKING
from urllib.parse import urlsplit

from .endpoint_profiles import PROFILE_BY_KEY
from .evidence import DocumentRecord, SourceSegment

if TYPE_CHECKING:
    from .projects import ProjectBundle

STATUSES = {"ok", "partial", "ambiguous", "not_found", "unavailable"}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _json(value: Any) -> str:
    try:
        return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("검색 자료에 저장할 수 없는 값이 있습니다.") from exc


def _url(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    try:
        parsed = urlsplit(value)
        return parsed.scheme in {"https", "http"} and bool(parsed.hostname) and not parsed.username
    except ValueError:
        return False


def _validate_result(result: dict[str, Any], compound_name: str = "") -> None:
    if not isinstance(result, dict) or result.get("status") not in STATUSES:
        raise ValueError("검색 결과의 상태 형식이 올바르지 않습니다.")
    query = result.get("query")
    if not isinstance(query, str) or not query.strip():
        raise ValueError("검색 물질명이 없습니다.")
    if compound_name:
        from .compound_review import normalize_compound_name
        if normalize_compound_name(query) != normalize_compound_name(compound_name):
            raise ValueError("검색 자료의 물질명과 현재 검토 물질명이 다릅니다.")
    identity = result.get("identity")
    if identity is not None and not isinstance(identity, dict):
        raise ValueError("검색 물질의 식별 정보 형식이 올바르지 않습니다.")
    if identity:
        cid = identity.get("cid")
        if type(cid) is not int or cid <= 0:
            raise ValueError("PubChem CID가 올바르지 않습니다.")
    findings = result.get("findings", [])
    if not isinstance(findings, list):
        raise ValueError("독성 자료는 목록이어야 합니다.")
    for item in findings:
        if not isinstance(item, dict) or not isinstance(item.get("text"), str):
            raise ValueError("독성 자료의 원문 형식이 올바르지 않습니다.")
        keys = item.get("endpoint_keys", [])
        if not isinstance(keys, list) or any(not isinstance(k, str) or k not in PROFILE_BY_KEY for k in keys):
            raise ValueError("독성 항목 분류가 올바르지 않습니다.")
        for key in ("source_url", "pubchem_url"):
            if item.get(key) and not _url(item[key]):
                raise ValueError("독성 자료의 출처 URL이 올바르지 않습니다.")
        for key in ("finding_id", "heading", "source_name", "study_context", "value_name", "evidence_type",
                    "curation_version", "source_location", "source_form", "identity_scope", "display_text_ko", "display_text_en", "source_sha256"):
            if not isinstance(item.get(key, ""), str):
                raise ValueError("독성 자료의 출처 형식이 올바르지 않습니다.")
    if result.get("query_url") and not _url(result["query_url"]):
        raise ValueError("검색 URL이 올바르지 않습니다.")
    for key in ("warnings", "candidates"):
        if not isinstance(result.get(key, []), list):
            raise ValueError(f"검색 {key} 형식이 올바르지 않습니다.")
    if any(not isinstance(w, str) for w in result.get("warnings", [])):
        raise ValueError("검색 안내 형식이 올바르지 않습니다.")
    for candidate in result.get("candidates", []):
        if not isinstance(candidate, dict) or type(candidate.get("cid")) is not int or candidate["cid"] <= 0:
            raise ValueError("검색 후보의 CID가 올바르지 않습니다.")
        if any(not isinstance(candidate.get(key, ""), str) for key in ("title", "molecular_formula", "inchikey", "iupac_name")):
            raise ValueError("검색 후보 식별 정보의 형식이 올바르지 않습니다.")
    _json(result)


def validate_lookup_state(state: Any, *, compound_name: str = "") -> None:
    """Validate portable imports; old projects with no lookup remain readable."""
    if not isinstance(state, dict):
        raise ValueError("compound_lookup must be an object.")
    for key in ("result", "last_attempt"):
        if key in state:
            if not isinstance(state[key], dict):
                raise ValueError("검색 결과는 객체여야 합니다.")
            if state[key]:
                _validate_result(state[key], compound_name)
    for key in ("notes", "generated_summaries"):
        values = state.get(key, {})
        if not isinstance(values, dict) or any(k not in PROFILE_BY_KEY or not isinstance(v, str) for k, v in values.items()):
            raise ValueError("독성 항목별 검토 내용의 형식이 올바르지 않습니다.")
    for key in ("search_history", "edit_history", "source_document_ids"):
        if key in state and not isinstance(state[key], list):
            raise ValueError("검색·수정 기록의 형식이 올바르지 않습니다.")
    _json(state)


def lookup_state(project: ProjectBundle) -> dict[str, Any]:
    return getattr(project, "compound_lookup", {}) or {}


def endpoint_lookup_findings(project: ProjectBundle, key: str) -> list[dict[str, Any]]:
    if key not in PROFILE_BY_KEY:
        raise ValueError("지원하지 않는 독성 항목입니다.")
    result = lookup_state(project).get("result", {})
    return deepcopy([item for item in result.get("findings", []) if key in item.get("endpoint_keys", [])])


def endpoint_lookup_summary(project: ProjectBundle, key: str) -> str:
    if key not in PROFILE_BY_KEY:
        raise ValueError("지원하지 않는 독성 항목입니다.")
    state = lookup_state(project)
    return state.get("notes", {}).get(key, state.get("generated_summaries", {}).get(key, ""))


def _reference_draft(findings: list[dict[str, Any]], key: str) -> str:
    # Keep labels and attribution beside numeric/classification values.
    return "\n\n".join(
        f"[{item.get('heading', '')}]\n{item['text']}\nSource: {item.get('source_name', '')}\n{item.get('source_url') or item.get('pubchem_url', '')}"
        for item in findings if key in item.get("endpoint_keys", [])
    )


def lookup_review_content(project: ProjectBundle) -> dict[str, Any]:
    """Scientific review content; omit transient failures and retrieval clocks."""
    state = lookup_state(project)
    result = state.get("result", {})
    if not result.get("identity"):
        return {"notes": state["notes"]} if state.get("notes") else {}
    return {
        "query": result.get("query"), "identity": result["identity"],
        "findings": result.get("findings", []),
        "generated_summaries": state.get("generated_summaries", {}),
        "notes": state.get("notes", {}),
    }


def _reference_document(result: dict[str, Any]) -> DocumentRecord | None:
    identity = result.get("identity") or {}
    findings = result.get("findings", [])
    if not identity or not findings:
        return None
    cid = identity["cid"]
    title = identity.get("title") or result["query"]
    header = f"Public reference bundle · PubChem CID {cid} · {title}\nQuery: {result['query']}\n"
    segments = []
    for index, finding in enumerate(findings, 1):
        text = "\n".join([
            finding.get("heading", ""), finding["text"],
            *([f"Value label: {finding['value_name']}"] if finding.get("value_name") else []),
            *([f"Same-information context: {finding['study_context']}"] if finding.get("study_context") else []),
            *([f"{key}: {finding[key]}" for key in ("evidence_type", "source_location", "source_form", "identity_scope", "curation_version", "source_sha256") if finding.get(key)]),
            f"Original source: {finding.get('source_name', '')}",
            f"Source URL: {finding.get('source_url', '')}",
            f"PubChem URL: {finding.get('pubchem_url', '')}",
        ])
        segments.append(SourceSegment(segment_id=f"LOOKUP-SEG-{index}", location=f"PubChem CID {cid} · item {index}", text=text))
    text = header + "\n\n".join(s.text for s in segments)
    raw = text.encode("utf-8")
    digest = sha256(raw).hexdigest()
    return DocumentRecord(
        document_id=f"LOOKUP-{digest[:20]}", name=f"CID {cid} · 공개 독성 자료 · {digest[:8]}.txt",
        media_type="text/plain", extension=".txt", sha256=digest, byte_size=len(raw),
        extracted_text=text, segments=segments,
        warnings=["공개 참고자료입니다. 현재 후보물질의 NAM 측정값이나 시험 적합성을 입증하지 않습니다."],
        uploaded_at_utc=result.get("retrieved_at_utc", ""), source_kind="external_reference",
    )


def apply_lookup_result(project: ProjectBundle, result: Any) -> None:
    """Apply one explicit search, preserving original data and manual changes."""
    payload = result.to_dict() if hasattr(result, "to_dict") else deepcopy(result)
    _validate_result(payload, getattr(project, "compound_name", ""))
    if not getattr(project, "compound_name", ""):
        raise ValueError("먼저 물질명을 입력해 검토를 시작하십시오.")
    before = _json(lookup_review_content(project))
    state = deepcopy(lookup_state(project))
    previous = state.get("result", {})
    previous_cid = (previous.get("identity") or {}).get("cid")
    new_cid = (payload.get("identity") or {}).get("cid")
    if payload["status"] in {"ok", "partial"} and previous_cid and new_cid and previous_cid != new_cid:
        raise ValueError("다른 PubChem CID는 별도의 성분 검토에서 시작하십시오. 기존 시험자료와 수정 내용은 보존됩니다.")
    state["last_attempt"] = deepcopy(payload)
    successful = payload["status"] in {"ok", "partial"} and bool(payload.get("identity"))
    if successful:
        if previous.get("identity"):
            state.setdefault("search_history", []).append({
                "result": deepcopy(previous), "notes": deepcopy(state.get("notes", {})),
                "generated_summaries": deepcopy(state.get("generated_summaries", {})),
            })
        state["result"] = deepcopy(payload)
        state["generated_summaries"] = {
            key: _reference_draft(payload.get("findings", []), key)
            for key in PROFILE_BY_KEY
        }
        document = _reference_document(payload)
        if document:
            existing = next((d for d in project.documents if d.document_id == document.document_id), None)
            if existing is None:
                project.documents.append(document)
            elif existing.sha256 != document.sha256 or existing.extracted_text != document.extracted_text:
                raise ValueError("공개 자료 원문 식별자가 충돌합니다.")
            state["source_document_ids"] = [document.document_id]
    elif not previous:
        state["result"] = deepcopy(payload)
    validate_lookup_state(state, compound_name=project.compound_name)
    project.compound_lookup = state
    if before != _json(lookup_review_content(project)):
        project.archive_last_result()
    project.add_event("물질명으로 공개 독성 자료 검색", f"{payload['query']} · {payload['status']} · CID {(payload.get('identity') or {}).get('cid', '—')} · {len(payload.get('findings', []))}개 자료")


def save_lookup_summary(project: ProjectBundle, key: str, text: str) -> None:
    if key not in PROFILE_BY_KEY or not isinstance(text, str):
        raise ValueError("독성 항목과 검토 내용을 확인하십시오.")
    previous = endpoint_lookup_summary(project, key)
    if previous == text:
        return
    state = deepcopy(lookup_state(project))
    state.setdefault("notes", {})[key] = text
    state.setdefault("edit_history", []).append({
        "timestamp_utc": _now(), "endpoint_key": key,
        "cid": (state.get("result", {}).get("identity") or {}).get("cid"),
        "before": previous, "after": text, "actor": project.owner or "현재 사용자",
    })
    project.compound_lookup = state
    project.archive_last_result()
    project.add_event("공개 독성 자료 검토 내용 수정", f"{key} · 원문 보존 · 수정 기록 {len(state['edit_history'])}")


def supplement_saved_lookup(project: ProjectBundle) -> bool:
    """Apply dated reference registry updates to an already verified saved CID.

    No network request or identity resolution occurs. The old provider attempt,
    retrieval time and manual notes are retained, and source changes use the
    normal document/history/snapshot path once per registry revision.
    """
    state = lookup_state(project)
    saved = state.get("result") or {}
    identity = saved.get("identity") or {}
    if not project.compound_name or saved.get("status") not in {"ok", "partial"}:
        return False
    from .curated_toxicology import curated_toxicity_findings
    additions = [item.to_dict() for item in curated_toxicity_findings(identity.get("cid"))]
    if not additions:
        return False
    validate_lookup_state(state, compound_name=project.compound_name)
    originals = [item for item in saved.get("findings", [])
                 if not (item.get("finding_id", "").startswith("CURATED-")
                         and item.get("curation_version", "").startswith("tacrolimus-primary-references-"))]
    expected = originals + additions
    if _json(expected) == _json(saved.get("findings", [])):
        return False
    payload = deepcopy(saved)
    payload["findings"] = expected
    payload["provider"] = "PubChem + official reference registry"
    attempt = deepcopy(state.get("last_attempt"))
    apply_lookup_result(project, payload)
    if attempt is not None:
        project.compound_lookup["last_attempt"] = attempt
    project.add_event("공식 참고자료 보완", f"CID {identity['cid']} · {len(additions)}개 출처별 기록 · 네트워크 조회 없음")
    return True
