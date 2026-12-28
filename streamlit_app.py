from __future__ import annotations

import html
import importlib
import json
import os
import sys
import threading
import uuid
from dataclasses import fields, replace
from hashlib import sha256
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import pandas as pd
import streamlit as st


def _refresh_nora_runtime() -> str:
    """Load one consistent source generation after a Streamlit hot reload.

    Streamlit reruns this entry point while imported modules can remain cached.
    A package version alone cannot identify edits to a same-version module.
    """
    root = Path(__file__).resolve().parent
    digest = sha256()
    for path in [root / "VERSION", *sorted((root / "nora").rglob("*.py"))]:
        digest.update(str(path.relative_to(root)).encode("utf-8"))
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    fingerprint = digest.hexdigest()
    loaded = sys.modules.get("nora")
    previous = getattr(loaded, "__nora_source_fingerprint__", None)
    cached = [name for name in tuple(sys.modules) if name == "nora" or name.startswith("nora.")]
    if cached and previous != fingerprint:
        clear_resources = getattr(st.cache_resource, "clear", None)
        if callable(clear_resources):
            clear_resources()
        for name in cached:
            sys.modules.pop(name, None)
        importlib.invalidate_caches()
    package = importlib.import_module("nora")
    package.__nora_source_fingerprint__ = fingerprint
    return fingerprint


# Keep the lock outside nora so replacing stale modules cannot replace it.
# Hold it through the imports below to prevent concurrent entry-point reruns
# from observing a partially refreshed package.
_nora_import_lock = vars(st).setdefault("_nora_runtime_import_lock", threading.RLock())

with _nora_import_lock:
    _NORA_SOURCE_GENERATION = _refresh_nora_runtime()
    from nora import __ontology_version__, __rule_set_version__, __version__
    from nora.translated_widgets import begin_language_render, translated_choice
    from nora.branding import __app_full_name__, __app_name__
    from nora.brand_header import render_brand_header
    from nora.sidebar_icons import sidebar_navigation_css
    from nora.evidence_review import SOURCE_KINDS, application_blockers, evidence_gap_rows
    from nora.public_literature_workbench import render_public_literature
    from nora.assertions import (
        REVIEW_STATUS_OPTIONS,
        apply_reviewed_assertions,
        assertion_table_rows,
        assertions_from_table_rows,
        coerce_numeric_value,
        extract_assertions_from_documents,
        reviewed_assertion_conflicts,
    )
    from nora.cases import CASE_BUILDERS, load_case
    from nora.consulting_cases import CONSULTING_CASES, load_consulting_assessment
    from nora.assessment_service import assess_project, project_snapshot, record_expert_review
    from nora.assurance_demo import build_demo_project
    from nora.preclinical_visuals import render_current_domain, render_preclinical_explorer, render_visual_result
    from nora.toxicology_review import build_toxicology_review
    from nora.toxicology_dashboard import render_review_summary, render_endpoint_data
    from nora.validation_workbench import render_validation_workbench, render_saved_validation
    from nora.structure_prediction_workbench import render_structure_prediction_workbench, render_saved_structure_predictions
    from nora.customer_case_workbench import render_customer_case_workbench
    from nora.simulation_workbench import render_simulation_workbench
    from nora.semantic_evaluation_workbench import render_semantic_evaluation_workbench
    from nora.public_evidence_workbench import render_public_evidence_workbench
    from nora.public_case_library import public_case_for_name, public_case_evidence, create_public_case
    from nora.case_evidence_service import apply_case_evidence
    from nora.assessment_readiness import build_assessment_readiness
    from nora.exposure_workbench import render_exposure_comparison_workbench
    from nora.access_workbench import enforce_workspace_access, render_access_status
    from nora.endpoint_profiles import ENDPOINT_OPTIONS, PROFILE_BY_KEY, profile_for_endpoint
    from nora.endpoint_workspace import switch_endpoint, remember_endpoint_result, endpoint_result_states
    from nora.workspace_transitions import (
        activate_project, clear_assessment_widgets, close_auxiliary_view,
        invalidate_project_outputs, select_endpoint,
    )
    from nora.compound_review import create_compound_project, start_compound_review, compound_identity_issue, save_review_if_meaningful
    from nora.compound_lookup import lookup_compound
    from nora.existing_substances import LIBRARY, SUBSTANCES, library_result, search_existing
    from nora.compound_lookup_service import (
        apply_lookup_result,
        endpoint_lookup_findings,
        endpoint_lookup_summary,
        lookup_state,
        save_lookup_summary,
        supplement_saved_lookup,
    )
    from nora.guideline_references import (
        load_guideline_references,
        references_for_context,
        search_guideline_references,
    )
    from nora.i18n import (
        ASSERTION_COLUMNS,
        PAGE_IDS,
        assertion_field_label,
        audit_action_label,
        audit_detail_label,
        case_label,
        category_label,
        internalize_assertion_row,
        localize_assertion_row,
        localize_document_row,
        localize_result,
        page_label,
        review_status_label,
        role_definition,
        text as i18n_text,
        value_label,
    )
    from nora.evidence import (
        DocumentRecord,
        EvidenceAssertion,
        document_inventory_row,
        extract_document,
    )
    from nora.models import (
        AIModelCard,
        AssessmentInput,
        ContextOfUse,
        NAMAssayCard,
        ProductContext,
        SupportingEvidence,
    )
    from nora.ontology import build_jsonld, build_turtle
    from nora.projects import ProjectBundle, ProjectStore, load_project_json, project_json_bytes
    from nora.reports import build_gap_csv, build_markdown_report, build_pdf_report
    from nora.ui import (
        inject_design_system,
        render_advisory_card,
        render_consulting_case_card,
        render_footer_notice,
        render_next_action,
        render_page_header,
        render_pipeline,
        render_role_ladder,
        render_section_band,
        render_status_strip as render_kpi_strip,
        role_tone,
        safe as safe_html,
    )


APP_ROOT = Path(__file__).resolve().parent
RULE_CATALOG_PATH = APP_ROOT / "data" / "rule_catalog.json"
AI_RULE_CATALOG_PATH = APP_ROOT / "data" / "ai_credibility_rule_catalog.json"
FLAGSHIP_REFERENCE_PATH = APP_ROOT / "data" / "flagship_reference_registry.json"
ONTOLOGY_CORE_PATH = APP_ROOT / "ontology" / "tg_pto_et_core.ttl"
ONTOLOGY_SHAPES_PATH = APP_ROOT / "ontology" / "tg_pto_et_shapes.ttl"
NTR_ONTOLOGY_PATH = APP_ROOT / "ontology" / "ntr"

st.set_page_config(
    page_title=__app_name__,
    page_icon="N",
    layout="wide",
    initial_sidebar_state="expanded",
)

inject_design_system()


NAV_PAGES = PAGE_IDS
NAV_PAGE_KEY = "nav_page"
PENDING_NAV_PAGE_KEY = "pending_nav_page"
LEGACY_NAV_PAGES = {
    "프로젝트 개요": "overview",
    "문서 근거": "documents",
    "근거 검토": "assertions",
    "평가 입력": "assessment",
    "결과·보고서": "results",
    "규칙·온톨로지": "rules",
}


def normalize_nav_page(page: object) -> str:
    page_id = LEGACY_NAV_PAGES.get(str(page), page)
    return str(page_id) if page_id in NAV_PAGES else "overview"


def queue_navigation(page: str) -> None:
    st.session_state[PENDING_NAV_PAGE_KEY] = normalize_nav_page(page)


def apply_pending_navigation() -> None:
    requested_page = st.session_state.pop(
        PENDING_NAV_PAGE_KEY,
        st.session_state.get(NAV_PAGE_KEY, "overview"),
    )
    st.session_state[NAV_PAGE_KEY] = normalize_nav_page(requested_page)


def language() -> str:
    selected = st.session_state.get("nora_language", "한국어")
    return "en" if selected == "English" else "ko"


def L(ko: str, en: str) -> str:
    return en if language() == "en" else ko


def T(key: str, **kwargs: Any) -> str:
    return i18n_text(key, language(), **kwargs)


def fmt(value: Any) -> str:
    return value_label(value, language())


def _page(page_id: str) -> str:
    return page_label(page_id, language())


@st.cache_data
def consulting_reference_registry() -> dict[str, dict[str, Any]]:
    if not FLAGSHIP_REFERENCE_PATH.exists():
        return {}
    try:
        return json.loads(FLAGSHIP_REFERENCE_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def render_guideline_references(
    references: list[dict[str, Any]], title: str | None = None
) -> None:
    if not references:
        return
    st.caption(title or L("독성 레퍼런스 · 번호를 클릭하세요", "Toxicity references · click a number"))
    for start in range(0, len(references), 8):
        columns = st.columns(8)
        for column, ref in zip(columns, references[start:start + 8]):
            with column:
                with st.popover(
                    f"[{ref['number']}]",
                    use_container_width=True,
                ):
                    st.markdown(f"**[{ref['number']}] {ref['short_label']}**")
                    st.caption(ref["title"])
                    st.markdown(ref["summary"][language()])
                    st.caption(L("검토 주제: ", "Review topic: ") + ref["relevance"][language()])
                    st.caption(ref["status_note"][language()])
                    if ref.get("verification_details"):
                        st.markdown(
                            f"<details><summary>{safe_html(L('문서 상태 확인 기록', 'Document status details'))}</summary>"
                            f"<p>{safe_html(ref['verification_details'][language()])}</p></details>",
                            unsafe_allow_html=True,
                        )
                    pdf_url = ref.get("provenance", {}).get("pdf_url")
                    source_columns = st.columns(2) if pdf_url else [st]
                    source_columns[0].link_button(
                        L("공식 출처에서 확인", "Open official source"),
                        ref.get("provenance", {}).get("landing_page_url", ref["url"]),
                        use_container_width=True,
                    )
                    if pdf_url:
                        source_columns[1].link_button(
                            L("PDF 원문", "Read source PDF"), pdf_url,
                            use_container_width=True,
                        )


def render_context_references() -> None:
    inp = project().assessment_input
    references = references_for_context(
        load_guideline_references(),
        modality=inp.product.modality,
        endpoint=inp.context_of_use.target_endpoint,
    )
    render_guideline_references(
        references,
        L(
            "독성 레퍼런스 · 저장된 입력 기준 · 번호를 클릭하세요",
            "Toxicity references · saved input · click a number",
        ),
    )


def render_guideline_library() -> None:
    references = load_guideline_references()
    with st.expander(
        L("독성 가이드라인 레퍼런스", "Toxicity guideline references") + f" · {len(references)}",
        expanded=False,
    ):
        query = st.text_input(
            L("레퍼런스 검색", "Search references"),
            placeholder=L("번호, 지침명 또는 독성 주제", "Number, guideline or toxicity topic"),
            key="toxicity_reference_search",
        )
        filtered = search_guideline_references(references, query)
        if filtered:
            render_guideline_references(filtered)
        else:
            st.caption(L("검색 결과가 없습니다.", "No matching references."))


@st.cache_resource
def _get_store_for_generation(source_generation: str, store_schema: str, workspace_db_path: str) -> ProjectStore:
    """Keep old in-flight factories out of the current source generation."""
    path = Path(workspace_db_path)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    store = ProjectStore(path)
    if path.exists():
        path.chmod(0o600)
    return store


def get_store(
    store_schema: str = "compound-reviews-v2-portable-json", *,
    _source_generation: str = _NORA_SOURCE_GENERATION,
    _factory: Any = _get_store_for_generation,
) -> ProjectStore:
    # Bind both at function creation. An old caller must never read the new
    # package marker and cache an old class under the new generation's key.
    workspace = st.session_state.get("_ntr_workspace_db")
    if not isinstance(workspace, str) or not workspace:
        raise PermissionError("Workspace access must be checked before selecting storage.")
    return _factory(_source_generation, store_schema, workspace)


def _generated_title(p: ProjectBundle) -> str | None:
    """Translate app templates only, leaving source data and names intact."""
    if not p.audit_events or any(e.action == "프로젝트 메타데이터 수정" for e in p.audit_events):
        return None
    if p.compound_name and any(e.action == "성분별 전임상 검토 시작" for e in p.audit_events):
        if p.project_name == f"성분 검토 · {p.compound_name}":
            return L("성분 검토", "Ingredient review") + " · " + p.compound_name
        if p.case_evidence and p.project_name == f"{p.compound_name} · 공개 근거 검토":
            return p.compound_name + " · " + L("공개 근거 검토", "Public evidence review")
    if (p.audit_events[0].action == "프로젝트 생성" and p.audit_events[0].detail == p.project_name
            and p.project_name in {"새 NTR 프로젝트", "New NTR Project"}):
        return L("새 NTR 프로젝트", "New NTR Project")
    return None


def _display_title(p: ProjectBundle) -> str:
    return _generated_title(p) or p.project_name


def project() -> ProjectBundle:
    if "nora_project" not in st.session_state:
        st.session_state.nora_project = ProjectBundle.new(name=L("새 NTR 프로젝트", "New NTR Project"))
    current = st.session_state.nora_project
    assay = getattr(getattr(current, "assessment_input", None), "nam_assay", None)
    metadata = getattr(getattr(current, "assessment_input", None), "review_metadata", None)
    if (not isinstance(current, ProjectBundle) or not hasattr(current, "endpoint_workspaces") or not hasattr(current, "compound_name")
            or not hasattr(current, "compound_lookup") or not hasattr(current, "structure_runs") or not hasattr(current, "case_evidence")
            or not hasattr(assay, "assessed_endpoint") or not hasattr(metadata, "endpoint_criteria")):
        # Streamlit preserves live session objects when modules are reloaded.
        # Rehydrate through the project serializer to add new defaults while
        # retaining the original evidence, results and assessment history.
        current = ProjectBundle.from_dict(current.to_dict())
        st.session_state.nora_project = current
        st.session_state.assessment_result = None
        _clear_assessment_widgets(current.project_id)
        st.session_state.endpoint_navigation_revision = st.session_state.get("endpoint_navigation_revision", 0) + 1
    if supplement_saved_lookup(current):
        st.session_state.assessment_result = None
        get_store().save(current)
    return current


def set_project(value: ProjectBundle, page: str = "overview", *, preserve_current: bool = True) -> None:
    current = st.session_state.get("nora_project")
    if preserve_current and current is not None and getattr(current, "project_id", None) != value.project_id:
        save_review_if_meaningful(project(), get_store())
    activate_project(st.session_state, value, page=normalize_nav_page(page))


def result():
    current = st.session_state.get("assessment_result")
    if current and current.audit.get("snapshot_hash"):
        try:
            if current.audit["snapshot_hash"] != project_snapshot(project()):
                return None
        except (ValueError, TypeError):
            return None
    return current


def invalidate_result() -> None:
    invalidate_project_outputs(st.session_state, project())


def _clear_assessment_widgets(project_id: str, key: str = "") -> None:
    clear_assessment_widgets(st.session_state, project_id, key)


def _apply_approved_evidence() -> None:
    current = project()
    if not any(item.review_status in {"승인", "수정"} for item in current.assertions):
        return
    if reviewed_assertion_conflicts(current.assertions) or application_blockers(current.assertions, current.documents):
        return
    current.assessment_input = apply_reviewed_assertions(current.assessment_input, current.assertions, documents=current.documents)
    _clear_assessment_widgets(current.project_id)
    add_event("승인 Assertion 적용", f"승인·수정 {sum(1 for item in current.assertions if item.review_status in {'승인','수정'})}개")
    invalidate_result()
    queue_navigation("assessment")


def _open_endpoint_assessment(key: str) -> None:
    current = project()
    if not current.compound_name.strip():
        active = current.assessment_input.product.active_substance.strip()
        if not active:
            st.session_state.compound_name_required = True
            queue_navigation("overview")
            return
        try:
            current = start_compound_review(current, active, get_store())
            set_project(current, "overview")
        except ValueError as exc:
            st.session_state.compound_name_error = str(exc)
            queue_navigation("overview")
            return
    try:
        select_endpoint(st.session_state, current, key)
    except ValueError as exc:
        st.session_state.compound_name_error = str(exc)
        queue_navigation("overview")
        return


def _perform_compound_lookup(p: ProjectBundle, query: str, selected_cid: int | None = None) -> None:
    """Search only on an explicit action; ordinary reruns use the saved result."""
    st.session_state.pop("compound_lookup_ui_error", None)
    try:
        if not p.compound_name:
            bound = start_compound_review(p, query, get_store())
            if bound is not p:
                set_project(bound, st.session_state.get(NAV_PAGE_KEY, "overview"))
            p = bound
        known_case = public_case_for_name(query) if selected_cid is None else None
        if known_case:
            apply_case_evidence(p, public_case_evidence(known_case))
            st.session_state.assessment_result = None
            get_store().save(p)
            return
        with st.spinner(L("공개 독성 자료를 찾는 중입니다…", "Finding public toxicity references…")):
            found, failed = search_existing(
                query, fetch=lookup_compound, selected_cid=selected_cid,
                has_saved=bool((lookup_state(p).get("result") or {}).get("identity")),
            )
    except (OSError, ValueError, TimeoutError):
        st.session_state.compound_lookup_ui_error = L(
            "검색을 완료하지 못했습니다. 다시 검색하거나 아래 평가 입력을 직접 수정할 수 있습니다.",
            "The search could not be completed. Retry, or edit the assessment inputs manually.",
        )
        return
    payload = found.to_dict()
    previous_identity = (lookup_state(p).get("result", {}).get("identity") or {})
    next_identity = payload.get("identity") or {}
    if (payload.get("status") in {"ok", "partial"} and previous_identity.get("cid")
            and next_identity.get("cid") and previous_identity["cid"] != next_identity["cid"]):
        separate = create_compound_project(p.compound_name, owner=p.owner)
        set_project(separate, "overview")
        p = separate
    before = project_snapshot(p)
    apply_lookup_result(p, found)
    if failed is not None:
        apply_lookup_result(p, failed)
    if project_snapshot(p) != before:
        st.session_state.assessment_result = None
    get_store().save(p)


def _lookup_source_link(label: str, url: object) -> None:
    value = str(url or "")
    parsed = urlsplit(value)
    if parsed.scheme not in {"https", "http"} or not parsed.netloc:
        return
    st.markdown(
        f'<a href="{html.escape(value, quote=True)}" target="_blank" rel="noopener noreferrer">'
        f'{safe_html(label)}</a>', unsafe_allow_html=True,
    )


def _render_compound_lookup(endpoint_key: str | None = None) -> None:
    p = project()
    state = lookup_state(p)
    saved = state.get("result") or {}
    attempt = state.get("last_attempt") or saved
    status = attempt.get("status", "")
    st.markdown(f"### {safe_html(L('찾은 독성 자료 · 검토 및 수정', 'Public toxicity references · review and edit'))}")
    if st.session_state.get("compound_lookup_ui_error"):
        st.warning(st.session_state.compound_lookup_ui_error)
    messages = {
        "not_found": L("PubChem CID 식별 미완료입니다. 일부 바이오의약품은 조회 범위 밖일 수 있으며, 자료 부재를 뜻하지 않습니다. 영문명·CAS를 확인하거나 ‘문서 근거’에 자료를 추가하세요.", "PubChem CID identification is unresolved. Some biologics may be outside this lookup's coverage; this does not mean evidence is absent. Check the English name or CAS, or add documents under Document Evidence."),
        "unavailable": L("공개 자료 서비스에 연결하지 못했습니다. 저장된 자료는 유지되며, 재검색하거나 직접 수정할 수 있습니다.", "The public data service is unavailable. Saved references are retained; retry or edit your review manually."),
        "partial": L("일부 공개 자료만 가져왔습니다. 누락 항목은 원문과 추가 자료로 확인하세요.", "Only part of the public data was retrieved. Check the sources and additional evidence for missing domains."),
        "ambiguous": L("여러 물질이 검색되었습니다. 이름·분자식·InChIKey를 비교하고 검토할 물질을 선택하세요.", "Multiple compounds matched. Compare the names, formulas and InChIKeys, then select the compound to review."),
    }
    if saved.get("provider") == LIBRARY and status == "partial":
        st.caption(L("내장 공개자료 일부를 표시합니다. 추가 원문은 공개 자료 다시 검색으로 확인하세요.",
                     "Selected library sources. Search public references again for additional records."))
    elif status in messages:
        st.warning(messages[status])
    elif not saved:
        st.info(L("물질명을 검색하면 공개 자료와 항목별 초안이 표시됩니다. 직접 검토 내용을 입력할 수도 있습니다.", "Search a compound name to load public references and domain review drafts. You can also enter your review manually."))
    if status == "ambiguous":
        candidates = [item for item in attempt.get("candidates", []) if isinstance(item, dict) and isinstance(item.get("cid"), int)]
        options = {item["cid"]: item for item in candidates}
        if options:
            st.caption(L("다른 CID를 선택하면 이전 시험 입력과 구분해 별도 성분 검토로 보관합니다.", "Choosing a different CID creates a separate compound review and preserves the previous study inputs."))
            chosen = st.selectbox(
                L("검토할 검색 물질", "Matched compound to review"), list(options),
                format_func=lambda cid: f"{options[cid].get('title', '')} · CID {cid} · {options[cid].get('molecular_formula', '')} · {options[cid].get('inchikey', '')}",
                key=f"{p.project_id}_lookup_candidate",
            )
            if st.button(L("선택한 물질의 자료 가져오기", "Load references for this compound"), key=f"{p.project_id}_lookup_select"):
                _perform_compound_lookup(p, str(attempt.get("query") or p.compound_name), chosen)
                st.rerun()
    identity = saved.get("identity") or {}
    if identity:
        st.markdown(f"**{safe_html(str(identity.get('title') or p.compound_name))} · PubChem CID {safe_html(str(identity.get('cid', '')))}**")
        identity_parts = [str(identity.get(key) or "") for key in ("molecular_formula", "inchikey")]
        st.caption(" · ".join(value for value in identity_parts if value))
        st.caption(L(
            f"검색어: {saved.get('query', p.compound_name)} · 조회: {saved.get('retrieved_at_utc', '')} · 입력한 성분명은 유지됩니다.",
            f"Query: {saved.get('query', p.compound_name)} · Retrieved: {saved.get('retrieved_at_utc', '')} · Your entered compound name is retained.",
        ))
        _lookup_source_link(L("PubChem 물질 원문", "PubChem compound record"), f"https://pubchem.ncbi.nlm.nih.gov/compound/{identity.get('cid', '')}")
    if saved and attempt is not saved and status in {"not_found", "unavailable", "ambiguous"} and saved.get("identity"):
        st.caption(L("아래에는 마지막으로 저장한 검색 자료가 표시됩니다.", "The last saved search references are shown below."))
    warnings = attempt.get("warnings") or []
    if warnings:
        with st.expander(L("검색 범위·주의사항", "Search coverage and notices"), expanded=status in {"partial", "unavailable"}):
            for warning in warnings:
                st.text(str(warning))
    query = p.compound_name or p.assessment_input.product.active_substance
    actions = st.columns(2) if endpoint_key is None else [st.container()]
    if actions[0].button(L("공개 자료 다시 검색", "Search public references again"), key=f"{p.project_id}_lookup_retry"):
        selected = identity.get("cid") if isinstance(identity.get("cid"), int) else None
        _perform_compound_lookup(p, query, selected)
        st.rerun()
    if endpoint_key is None:
        actions[1].button(L("시험·제품 입력 직접 수정", "Edit study and product inputs"), key=f"{p.project_id}_lookup_manual",
                          on_click=queue_navigation, args=("assessment",))
    st.caption(L(
        "검색 내용은 공개 문헌·독성 참고자료입니다. 자료가 없는 항목은 안전 판정이 아니며, R0–R5는 실제 시험자료와 출처 검토로 계산합니다.",
        "These are public literature and toxicity references. Missing findings do not establish safety; R0–R5 uses reviewed study evidence and provenance.",
    ))
    if endpoint_key is None:
        keys = list(PROFILE_BY_KEY)
        counts = {key: len(endpoint_lookup_findings(p, key)) for key in keys}
        labels = {
            key: f"{PROFILE_BY_KEY[key].en if language() == 'en' else PROFILE_BY_KEY[key].ko} · "
            + (f"{counts[key]} {L('건', 'finding(s)')}" if identity else L("미조회", "not retrieved"))
            for key in keys
        }
        endpoint_key = translated_choice(st.selectbox,
            L("공개 자료를 검토할 항목", "Domain references to review"), keys,
            format_func=lambda key, labels=labels: labels[key],
            key=f"{p.project_id}_lookup_domain",
        )
    findings = endpoint_lookup_findings(p, endpoint_key)
    edit_tab, source_tab = st.tabs([
        L("검토 내용 수정", "Edit review"),
        L(f"원문 발췌 {len(findings)}건", f"Source excerpts ({len(findings)})"),
    ])
    with edit_tab:
        summary = endpoint_lookup_summary(p, endpoint_key)
        generated = (state.get("generated_summaries") or {}).get(endpoint_key, "")
        if endpoint_key in (state.get("notes") or {}):
            st.caption(L("직접 수정한 검토 내용 · 원문은 아래에서 비교할 수 있습니다.", "Manually edited review · the original draft is available below."))
        with st.form(f"lookup_summary_{p.project_id}_{endpoint_key}"):
            summary_revision = sha256(summary.encode("utf-8")).hexdigest()[:12]
            edited = st.text_area(
                L("항목별 검토 내용 · 직접 수정 가능", "Domain review · editable"), value=summary, height=170,
                key=f"{p.project_id}_lookup_summary_{endpoint_key}_{summary_revision}",
            )
            if st.form_submit_button(L("검토 수정사항 저장", "Save review edits")):
                before = project_snapshot(p)
                save_lookup_summary(p, endpoint_key, edited)
                if project_snapshot(p) != before:
                    st.session_state.assessment_result = None
                get_store().save(p)
                st.success(L("검토 수정사항을 저장했습니다.", "Review edits saved."))
        if generated and generated != summary:
            with st.expander(L("수정 전 자동 초안 보기", "View the original generated draft")):
                st.text(generated)
    with source_tab:
        if not findings:
            if status == "unavailable" and not identity:
                st.info(L("검색이 완료되지 않아 항목 자료를 표시할 수 없습니다. 다시 검색하거나 검토 내용을 직접 작성하세요.", "The incomplete search cannot provide domain references. Retry or write your review manually."))
            else:
                st.info(L("검색 범위 내 이 항목의 독성 자료가 확인되지 않았습니다. 필요한 자료를 추가하거나 검토 내용을 직접 작성하세요.", "No references for this domain were identified within this search. Add evidence or write your review below."))
        else:
            st.caption(L(f"원문 발췌 {len(findings)}건 · 자동 항목 분류는 확인이 필요합니다.", f"{len(findings)} source excerpt(s) · verify the automatic domain tags."))
            for index, item in enumerate(findings):
                with st.expander(f"{index + 1}. {item.get('heading') or item.get('source_name') or L('공개 자료', 'Public reference')}", expanded=False):
                    st.text(str(item.get("text") or ""))
                    _lookup_source_link(str(item.get("source_name") or L("원문 출처", "Original source")), item.get("source_url"))
                    if item.get("pubchem_url") != item.get("source_url"):
                        _lookup_source_link(L("PubChem 출처·원문 위치", "PubChem source location"), item.get("pubchem_url"))
        other_findings = [item for item in saved.get("findings", []) if not item.get("endpoint_keys") or ("general_toxicity" in item.get("endpoint_keys", []) and endpoint_key != "general_toxicity")]
        if other_findings:
            with st.expander(L(f"일반 독성·미분류 원문 {len(other_findings)}건", f"General toxicity and unclassified sources: {len(other_findings)}")):
                st.caption(L("장기별로 분류되지 않은 원문도 검토하세요. 항목 분류는 독성 판정이 아닙니다.", "Review excerpts without an organ-specific tag as well. Domain tagging is not a toxicity assessment."))
                for item in other_findings:
                    st.text(str(item.get("heading") or ""))
                    st.text(str(item.get("text") or ""))
                    _lookup_source_link(str(item.get("source_name") or L("원문 출처", "Original source")), item.get("source_url") or item.get("pubchem_url"))


def _compound_entry() -> bool:
    current = project()
    if current.compound_name:
        with st.expander(L("성분 검색·저장 검토", "Search and saved compound reviews"),
                         key=f"compound_entry_{current.project_id}",
                         expanded=bool(st.session_state.get("compound_name_error"))):
            return _compound_entry_form()
    return _compound_entry_form()


def _compound_entry_form() -> bool:
    p = project()
    name = p.compound_name or p.assessment_input.product.active_substance
    st.markdown("### " + L("기존 물질 독성 검토", "Existing substance review"))
    with st.form(f"compound_start_{p.project_id}"):
        left, right = st.columns([3, 1.4], vertical_alignment="bottom")
        entered = left.text_input(
            L("화합물·성분명 / CAS / PubChem CID", "Compound name / CAS / PubChem CID"), value=name,
            placeholder=L("아스피린, acetaminophen, 50-78-2, CID:2244", "Aspirin, paracetamol, 50-78-2, CID:2244"),
            key=f"{p.project_id}_compound_name",
        )
        submitted = right.form_submit_button(L("독성 자료 찾기", "Find toxicity references"), type="primary", use_container_width=True)
    if submitted:
        try:
            value = start_compound_review(p, entered, get_store())
            set_project(value, "overview")
            _perform_compound_lookup(value, value.compound_name)
            st.rerun()
        except ValueError as exc:
            st.session_state.compound_name_error = str(exc)
    if st.session_state.get("compound_name_required") and not name.strip():
        st.error(L("먼저 화합물·성분명을 입력해 검토를 시작하세요.", "Enter a compound or substance name to start the review first."))
    if st.session_state.get("compound_name_error"):
        st.error(st.session_state.compound_name_error)
    st.caption(L("PubChem 공개 검색에는 영문명·동의어 또는 식별번호를 사용하세요. 아래 5종은 한글명도 지원합니다. 비공개 코드는 입력하지 마세요.",
                 "Search PubChem by name, synonym or identifier. Korean names are supported for the five examples. Keep confidential codes out of public searches."))
    st.markdown("**" + L("공개 근거 바로 보기", "Open selected public references") + "** · " +
                L("외부 검색 없이 새 검토 시작", "Start a separate review without a live search"))
    for column, item in zip(st.columns(len(SUBSTANCES)), SUBSTANCES):
        if column.button(L(item.ko, item.name), key=f"existing_{item.cid}", use_container_width=True):
            # Never overwrite an open case or a live result with a sample.
            new = create_compound_project(item.name, owner=p.owner)
            apply_lookup_result(new, library_result(new.compound_name))
            set_project(new, "overview")
            get_store().save(new)
            st.rerun()
    saved = get_store().list_compound_projects()
    if saved:
        labels = {row["project_id"]: row["compound_name"] for row in saved}
        repeated = {label for label in labels.values() if list(labels.values()).count(label) > 1}
        labels = {identifier: label + (f" · {identifier[-6:]}" if label in repeated else "") for identifier, label in labels.items()}
        placeholder = L("저장된 성분 검토 선택", "Choose a saved compound review")
        selected = translated_choice(st.selectbox,
            L("저장된 성분 검토", "Saved compound reviews"), ["__choose__", *labels],
            format_func=lambda value, labels=labels, placeholder=placeholder: labels.get(value, placeholder),
            key=f"compound_saved_{p.project_id}_{st.session_state.get('endpoint_navigation_revision', 0)}",
        )
        if selected != "__choose__" and selected != p.project_id:
            try:
                restored = get_store().load(selected)
                if restored is None:
                    st.error(L("선택한 검토를 찾을 수 없습니다.", "The selected review could not be found."))
                else:
                    set_project(restored, "overview")
                    st.rerun()
            except ValueError as exc:
                st.error(str(exc))
    return bool(name.strip())


def add_event(action: str, detail: str) -> None:
    project().add_event(action, detail, project().owner or "현재 사용자")


def _optional_number(
    value: object,
    low: float | None = None,
    high: float | None = None,
) -> float | None:
    text = str(value if value is not None else "").strip()
    if not text:
        return None
    if text.endswith("%"):
        raise ValueError(L("백분율 기호 없이 숫자를 입력하십시오.", "Enter a number without a percent sign."))
    number = coerce_numeric_value(text, "float")
    if number is None:
        raise ValueError(L("유한한 숫자를 입력하십시오.", "Enter a finite number."))
    if low is not None and number < low:
        raise ValueError(L(f"{low:g} 이상의 값을 입력하십시오.", f"Enter a value of at least {low:g}."))
    if high is not None and number > high:
        raise ValueError(L(f"{high:g} 이하의 값을 입력하십시오.", f"Enter a value no greater than {high:g}."))
    return number


def _optional_float(value: object) -> float | None:
    """Parse a percentage without silently changing out-of-range evidence."""
    text = str(value if value is not None else "").strip()
    return _optional_number(text.removesuffix("%").strip(), 0.0, 100.0)


def _optional_int(value: object) -> int | None:
    text = str(value if value is not None else "").strip()
    if not text:
        return None
    number = coerce_numeric_value(text, "int")
    if number is None or number < 0:
        raise ValueError(L("0 이상의 정수를 입력하십시오.", "Enter a nonnegative integer."))
    return number


def _status_counts() -> dict[str, int]:
    counts = {status: 0 for status in REVIEW_STATUS_OPTIONS}
    for assertion in project().assertions:
        counts[assertion.review_status] = counts.get(assertion.review_status, 0) + 1
    return counts


def header() -> None:
    auxiliary = (st.session_state.get("ntr_workspace_view") in {"simulation", "semantic_evaluation", "nme_validation"}
                 and st.session_state.get(NAV_PAGE_KEY, "overview") == "overview")
    left, right = st.columns([7, 3], gap="medium")
    with left:
        if auxiliary:
            st.markdown(f"**{safe_html(__app_name__)}** · v{safe_html(__version__)}")
        else:
            render_brand_header(
            subtitle=L("전임상 근거 검토", "Nonclinical evidence review"),
            version=__version__,
            ontology_version=__ontology_version__,
            rule_version=__rule_set_version__,
            eyebrow=__app_full_name__,
            project_name=_display_title(project()),
            compact=True,
            )
    with right:
        st.markdown(
            f'<div class="nora-language-anchor"><span>{safe_html(T("language"))}</span></div>',
            unsafe_allow_html=True,
        )
        st.radio(
            T("language"),
            ["한국어", "English"],
            index=0 if language() == "ko" else 1,
            horizontal=True,
            key="nora_language",
            label_visibility="collapsed",
        )
    if auxiliary:
        return
    p = project()
    name = p.compound_name or p.assessment_input.product.active_substance
    st.markdown(
        f'<div class="nora-trust-line" style="font-size:1rem"><span>{safe_html(L("현재 검토 성분", "Current compound"))}</span>'
        f'<strong>{safe_html(name or L("성분 미입력", "Compound not entered"))}</strong></div>',
        unsafe_allow_html=True,
    )
    identity_error = compound_identity_issue(p)
    if identity_error:
        st.error(identity_error)
    if st.session_state.get(NAV_PAGE_KEY) != "overview" or not p.compound_name:
        st.markdown(
            f'<div class="nora-trust-line"><strong>{safe_html(T("tagline"))}</strong></div>',
            unsafe_allow_html=True,
        )


def status_strip() -> None:
    p = project()
    counts = _status_counts()
    assessed = result()
    approved_count = counts.get("승인", 0) + counts.get("수정", 0)
    role_label = assessed.evidence_role_code if assessed else T("not_assessed")
    role_value = assessed.evidence_role if assessed else None
    render_kpi_strip(
        [
            {
                "label": T("documents"),
                "value": T("items_count", count=len(p.documents)),
                "sub": L("추적 가능한 근거 파일", "Traceable evidence files"),
                "accent": "accent-blue",
            },
            {
                "label": T("assertions"),
                "value": T("items_count", count=len(p.assertions)),
                "sub": L("구조화된 근거 주장", "Structured evidence claims"),
                "accent": "accent-blue",
            },
            {
                "label": T("approved_corrected"),
                "value": T("items_count", count=approved_count),
                "sub": L("판정에 사용 가능한 검토 근거", "Reviewed evidence eligible for assessment"),
                "accent": "accent-amber",
            },
            {
                "label": T("current_role"),
                "value": role_label,
                "sub": L("현재 근거 사용범위", "Current evidence-use boundary"),
                "role": "true",
            },
        ],
        role=role_value,
    )

def pipeline(page: str) -> None:
    if page == "consulting":
        render_pipeline(
            [
                (L("고객", "Client"), L("조직·개발단계", "Segment & stage")),
                (L("목적", "Objective"), L("결정해야 할 질문", "Decision question")),
                (L("근거", "Evidence"), L("보유자료·불확실성", "Evidence & uncertainty")),
                (L("자문", "Advisory"), L("산출물·다음 단계", "Deliverables & next step")),
            ],
            1,
        )
        return
    core_pages = ["overview", "documents", "assertions", "assessment", "results", "rules"]
    steps = [
        (L("프로젝트", "Project"), L("질문·맥락 정의", "Question & context")),
        (L("문서", "Documents"), L("AI/NAM/PK 근거", "AI/NAM/PK evidence")),
        (L("검토", "Review"), L("승인·수정·거절", "Approve · correct · reject")),
        (L("평가", "Assessment"), L("Gate·Data Gap", "Gates · Data Gaps")),
        (L("결과", "Results"), "Evidence Role R0–R5"),
        (L("논리", "Logic"), L("규칙·온톨로지", "Rules · ontology")),
    ]
    active_index = core_pages.index(page) if page in core_pages else 0
    render_pipeline(steps, active_index)

def sidebar() -> str:
    p = project()
    with st.sidebar:
        render_access_status(_NTR_ACCESS, language=language())
        st.markdown(
            f"""
<div class="nora-side-brand">
  <div class="nora-side-brand-top">
    <div class="nora-side-mark">N</div>
    <div><strong>{safe_html(__app_name__)}</strong><span>v{safe_html(__version__)} · {safe_html(__ontology_version__)}</span></div>
  </div>
  <div class="nora-side-project"><span>{safe_html(T('project'))}</span><strong>{safe_html(_display_title(p))}</strong></div>
</div>
<div class="nora-side-section">{safe_html(T('workspace'))}</div>
""",
            unsafe_allow_html=True,
        )

        apply_pending_navigation()
        st.markdown(sidebar_navigation_css(NAV_PAGES), unsafe_allow_html=True)
        with st.container(key="nora_workspace_navigation"):
            page = st.radio(
                T("workspace"),
                NAV_PAGES,
                format_func=lambda page_id, lang=language(): page_label(page_id, lang),
                key=NAV_PAGE_KEY,
                label_visibility="collapsed",
            )

        st.markdown(f'<div class="nora-side-section">{safe_html(T("project_management"))}</div>', unsafe_allow_html=True)
        with st.expander(T("project_management"), expanded=False):
            name = st.text_input(T("project_name"), value="" if _generated_title(p) else p.project_name,
                                 placeholder=_display_title(p), key=f"project_name_{p.project_id}")
            owner = st.text_input(T("project_owner"), value=p.owner, key=f"project_owner_{p.project_id}")
            description = st.text_area(T("project_description"), value=p.description, height=75, key=f"project_desc_{p.project_id}")
            if st.button(T("apply_metadata"), use_container_width=True, key=f"meta_apply_{p.project_id}"):
                p.project_name, p.owner, p.description = name.strip() or p.project_name, owner.strip(), description.strip()
                p.touch()
                add_event("프로젝트 메타데이터 수정", p.project_name)
                st.success(T("metadata_applied"))

            c1, c2 = st.columns(2)
            if c1.button(T("new_project"), use_container_width=True, key=f"new_project_{p.project_id}"):
                set_project(ProjectBundle.new(name=L("새 NTR 프로젝트", "New NTR Project")), "overview")
                st.rerun()
            if c2.button(T("local_save"), use_container_width=True, key=f"local_save_{p.project_id}"):
                try:
                    add_event("로컬 프로젝트 저장", str(get_store().path))
                    get_store().save(p)
                    st.success(T("saved_local"))
                except Exception as exc:
                    st.error(T("save_failed", error=exc))

            saved = get_store().list_projects()
            saved_map = {item["project_id"]: f"{item['project_name']} · {item['updated_at_utc'][:16]} · {item['project_id'][-6:]}" for item in saved}
            none_option = "__none__"
            selected_saved = translated_choice(st.selectbox,
                T("saved_projects"),
                [none_option] + list(saved_map),
                format_func=lambda value, lang=language(): i18n_text("none_selected", lang) if value == none_option else saved_map[value],
                key="saved_project_selector",
            )
            c3, c4 = st.columns(2)
            if c3.button(T("load"), use_container_width=True, disabled=selected_saved == none_option, key=f"load_saved_{p.project_id}"):
                loaded = get_store().load(selected_saved)
                if loaded:
                    loaded.add_event("로컬 프로젝트 불러오기", loaded.project_name)
                    set_project(loaded)
                    st.rerun()
            if c4.button(T("delete"), use_container_width=True, disabled=selected_saved == none_option, key=f"delete_saved_{p.project_id}"):
                get_store().delete(selected_saved)
                if selected_saved == p.project_id:
                    set_project(ProjectBundle.new(name=L("새 NTR 프로젝트", "New NTR Project")), "overview", preserve_current=False)
                st.success(T("deleted_local"))
                st.rerun()

            project_upload = st.file_uploader(T("project_json_upload"), type=["json"], key=f"project_json_{p.project_id}")
            if project_upload and st.button(T("apply_json"), use_container_width=True, key=f"project_json_apply_{p.project_id}"):
                try:
                    loaded = load_project_json(project_upload.getvalue())
                    loaded.add_event("JSON 프로젝트 불러오기", project_upload.name)
                    set_project(loaded)
                    st.rerun()
                except Exception as exc:
                    st.error(T("project_json_error", error=exc))

            st.download_button(
                T("download_project_json"),
                project_json_bytes(p),
                file_name=f"{p.project_name.replace(' ','_')}.nora.json",
                mime="application/json",
                use_container_width=True,
                key=f"download_project_{p.project_id}",
            )

        st.markdown(
            f'<div class="nora-compact-note"><strong>{safe_html(_page("consulting"))}</strong><br>'
            f'{safe_html(L("고객 유형과 의사결정 목적별 사례는 전용 작업공간에서 비교할 수 있습니다.", "Compare client- and objective-specific cases in the dedicated advisory workspace."))}</div>',
            unsafe_allow_html=True,
        )

        with st.expander(T("golden_case"), expanded=False):
            assurance_demo_endpoint = translated_choice(st.selectbox,
                L("온톨로지 연동 사례 영역", "Source-linked example domain"), list(PROFILE_BY_KEY),
                format_func=lambda key, lang=language(): PROFILE_BY_KEY[key].en if lang == "en" else PROFILE_BY_KEY[key].ko,
                key="assurance_demo_endpoint",
            )
            if st.button(L("온톨로지 연동 가상 R4 사례", "Synthetic source-linked R4 example"), key=f"strict_demo_{p.project_id}", use_container_width=True):
                set_project(build_demo_project(assurance_demo_endpoint), "results")
                st.rerun()
            st.caption(L("모든 자료와 검토자가 가상인 소프트웨어 검증 사례입니다.", "Software validation example with entirely fictional evidence and reviewers."))
            demo = translated_choice(st.selectbox,
                T("synthetic_case"),
                list(CASE_BUILDERS),
                format_func=lambda value, lang=language(): case_label(value, lang),
                key="demo_selector",
            )
            if st.button(T("load_case"), use_container_width=True, key=f"load_case_{p.project_id}"):
                demo_project = ProjectBundle.new(name=case_label(demo, language()))
                demo_project.assessment_input = load_case(demo, language())
                demo_project.add_event("Golden Case 불러오기", demo)
                set_project(demo_project, "assessment")
                st.rerun()

        st.markdown(
            f'<div class="nora-side-note">{safe_html(T("prototype_note"))}</div>',
            unsafe_allow_html=True,
        )
    return page



def _next_action_state() -> tuple[str, str, str]:
    p = project()
    counts = _status_counts()
    cou = p.assessment_input.context_of_use
    if not cou.question_of_interest.strip():
        return (
            L("개발 질문을 먼저 정의하십시오", "Define the development question first"),
            L("Question of Interest와 Context of Use를 정하면 이후 문서와 모델 결과를 같은 결정 맥락에서 검토할 수 있습니다.", "Defining the Question of Interest and Context of Use keeps all subsequent evidence tied to the same decision."),
            "assessment",
        )
    if not p.documents and not p.assertions:
        return (
            L("추적 가능한 근거를 추가하십시오", "Add traceable evidence"),
            L("AI 모델 카드, NAM 보고서, PK/TK 또는 biodistribution 자료를 업로드하거나 수동 근거를 입력하십시오.", "Upload an AI model card, NAM report, PK/TK, or biodistribution evidence, or enter evidence manually."),
            "documents",
        )
    if counts.get("제안됨", 0) > 0:
        return (
            L("자동 추출 Assertion을 검토하십시오", "Review proposed Evidence Assertions"),
            L("제안된 값은 아직 판정에 사용되지 않습니다. 출처와 부정문·누락 표현을 확인한 뒤 승인·수정·거절하십시오.", "Proposed values do not affect the assessment until a human verifies the source, negation, and missing-data context."),
            "assertions",
        )
    if result() is None:
        return (
            L("구조화 평가를 저장하고 실행하십시오", "Complete and run the structured assessment"),
            L("제품·노출, AI Model Card, NAM Assay Card와 보조근거를 확인한 뒤 평가를 실행하십시오.", "Confirm the product/exposure context, AI Model Card, NAM Assay Card, and supporting evidence before running the assessment."),
            "assessment",
        )
    return (
        L("결과와 Data Gap을 검토하십시오", "Review the result and Data Gaps"),
        L("Evidence Role만 보지 말고 Hard Gate, 잔여 불확실성, 근거 추적성과 다음 확보자료를 함께 검토하십시오.", "Review the Hard Gates, residual uncertainty, evidence traceability, and next evidence—not only the Evidence Role."),
        "results",
    )


def page_consulting_studio() -> None:
    lang = language()
    render_page_header(
        L("ADVISORY STUDIO", "ADVISORY STUDIO"),
        T("consulting_studio_title"),
        T("consulting_studio_caption"),
    )
    render_section_band(
        L("고객은 서로 다른 결정을 위해 NTR을 사용합니다", "Clients use NTR for different decisions"),
        L(
            "후보선정, CRO 프로토콜 검토, 동물시험 축소, License-in 실사, Pre-IND 준비 등 목적에 따라 필요한 질문과 산출물이 달라집니다.",
            "Candidate selection, CRO protocol review, animal-study reduction, license-in diligence, and pre-IND preparation require different questions and deliverables.",
        ),
        L(f"{len(CONSULTING_CASES)}개 검증 사례", f"{len(CONSULTING_CASES)} validated cases"),
    )

    search_term = st.text_input(
        L("사례·물질·질문 검색", "Search cases, assets, or decision questions"),
        placeholder=L("예: Tacrolimus, Tirzepatide, Survivin, License-in", "e.g., Tacrolimus, Tirzepatide, survivin, license-in"),
        key="studio_search",
    ).strip().lower()

    f1, f2, f3, f4 = st.columns(4)
    # Keep stable internal values and option order across both locales.
    def case_filter(column, label, all_label, field, key):
        labels = {"__all__": all_label}
        for item in CONSULTING_CASES.values():
            get_value = getattr(item, field)
            if get_value("ko"):
                labels[get_value("ko")] = get_value(lang)
        return translated_choice(column.selectbox, label, list(labels), format_func=labels.__getitem__, key=key)

    selected_segment = case_filter(f1, L("고객 유형", "Customer Segment"), L("전체 고객", "All Clients"),
                                   "customer_segment", "studio_segment")
    selected_objective = case_filter(f2, L("고객 목적", "Client Objective"), L("전체 목적", "All Objectives"),
                                     "primary_objective", "studio_objective")
    selected_asset = case_filter(f3, L("대표 물질·자산", "Flagship Asset"), L("전체 물질", "All Assets"),
                                 "asset", "studio_asset")
    scopes = {"__all__": L("전체", "All"), "engine": L("현재 엔진 지원", "Engine-supported"),
              "expert": L("전문가 주도", "Expert-led")}
    selected_scope = translated_choice(f4.selectbox, L("자문 범위", "Advisory Scope"), list(scopes),
                                  format_func=scopes.__getitem__, key="studio_scope")

    filtered_cases = []
    for case in CONSULTING_CASES.values():
        searchable = " ".join(
            text for locale in ("ko", "en") for text in (
                case.case_id, case.title(locale), case.customer_segment(locale), case.primary_objective(locale),
                case.decision_question(locale), case.asset(locale), case.trigger(locale), case.case_basis(locale),
            )
        ).lower()
        if selected_segment != "__all__" and case.customer_segment("ko") != selected_segment:
            continue
        if selected_objective != "__all__" and case.primary_objective("ko") != selected_objective:
            continue
        if selected_asset != "__all__" and case.asset("ko") != selected_asset:
            continue
        if selected_scope == "engine" and not case.is_engine_supported:
            continue
        if selected_scope == "expert" and case.is_engine_supported:
            continue
        if search_term and search_term not in searchable:
            continue
        filtered_cases.append(case)
    if not filtered_cases:
        st.info(L("현재 필터에 해당하는 사례가 없습니다.", "No cases match the current filters."))
        return

    case_id = translated_choice(st.selectbox,
        L("사례 선택", "Select Case"),
        [case.case_id for case in filtered_cases],
        format_func=lambda value: f"{value} · {CONSULTING_CASES[value].title(lang)}",
        key="studio_case",
    )
    case = CONSULTING_CASES[case_id]
    render_consulting_case_card(
        case_id=case.case_id,
        title=case.title(lang),
        segment=case.customer_segment(lang),
        objective=case.primary_objective(lang),
        engagement=case.engagement_type(lang),
        decision_question=case.decision_question(lang),
        automation_scope=case.automation_scope(lang),
    )

    m1, m2, m3, m4, m5 = st.columns(5)
    m1.metric(L("대표 물질", "Asset"), case.asset(lang) or L("일반 사례", "General"))
    m2.metric(L("서비스 단계", "Service Tier"), case.service_tier(lang))
    m3.metric(L("자동화", "Automation"), L("엔진 지원", "Engine-supported") if case.is_engine_supported else L("전문가 주도", "Expert-led"))
    m4.metric(L("관련 근거", "Source Anchors"), len(case.regulatory_anchors))
    role_text = (
        f"R{case.expected_role_min}–R{case.expected_role_max}"
        if case.expected_role_min is not None and case.expected_role_max is not None
        else L("전문가 판단", "Expert judgment")
    )
    m5.metric(L("예상 근거 역할", "Expected Evidence Role"), role_text)

    cards = [
        render_advisory_card(
            T("case_deliverables"),
            case.engagement_type(lang),
            case.commercial_model(lang),
            case.deliverables(lang),
        ),
        render_advisory_card(
            T("case_actions"),
            L("다음 의사결정 단계", "Next Decision Step"),
            case.development_concern(lang),
            case.recommended_actions(lang),
        ),
    ]
    st.markdown(f'<div class="nora-advisory-grid">{"".join(cards)}</div>', unsafe_allow_html=True)

    if case.public_evidence(lang) or case.synthetic_assumptions(lang) or case.advisory_inferences(lang):
        render_section_band(
            L("근거·가정·Advisor 추론 분리", "Separate evidence, assumptions, and advisor inference"),
            case.case_basis(lang) or L("공개자료와 합성 고객상황을 구분합니다.", "Public evidence is separated from the synthetic client context."),
            case.asset(lang) or case.case_id,
        )
        evidence_cards = [
            render_advisory_card(
                L("공개자료에서 확인된 사실", "Public-source evidence"),
                case.asset(lang) or case.case_id,
                L("출처가 확인된 사실만 포함", "Only source-supported facts"),
                case.public_evidence(lang) or (L("등록된 자산별 공개근거 없음", "No asset-specific public evidence registered"),),
            ),
            render_advisory_card(
                L("가상 고객 가정", "Synthetic client assumptions"),
                L("Case-study context", "Case-study context"),
                L("실제 고객자료로 오해하지 않음", "Not presented as actual client data"),
                case.synthetic_assumptions(lang) or (L("컨설팅 방법 검증용 합성 상황", "Synthetic context for consulting-method validation"),),
            ),
            render_advisory_card(
                L("NTR의 해석·추론", "NTR advisory inferences"),
                L("의사결정 해석", "Decision interpretation"),
                L("근거와 가정에서 도출된 자문", "Advisory derived from evidence and assumptions"),
                case.advisory_inferences(lang) or (L("사례별 Advisor 추론 미등록", "No case-specific inference registered"),),
            ),
        ]
        st.markdown(f'<div class="nora-advisory-grid nora-advisory-grid-three">{"".join(evidence_cards)}</div>', unsafe_allow_html=True)

    if case.regulatory_anchors:
        registry = consulting_reference_registry()
        with st.expander(L("규제·과학 근거", "Regulatory & Scientific Anchors"), expanded=False):
            for anchor in case.regulatory_anchors:
                ref = registry.get(anchor, {})
                title = ref.get("title", anchor)
                status = ref.get("status", "")
                source_type = ref.get("source_type", "")
                url = ref.get("url", "")
                limitations = ref.get("limitations", "")
                if url:
                    st.markdown(f"- **{anchor}** — [{title}]({url})")
                else:
                    st.markdown(f"- **{anchor}** — {title}")
                detail = " · ".join(item for item in [source_type, status] if item)
                if detail:
                    st.caption(detail)
                if limitations:
                    st.caption(L("사용 한계: ", "Limitation: ") + limitations)

    if case.is_engine_supported:
        if st.button(L("이 사례로 프로젝트 시작", "Start a Project from This Case"), type="primary", use_container_width=True, key=f"studio_load_{case.case_id}"):
            demo_project = ProjectBundle.new(name=f"{case.case_id} · {case.title(lang)}")
            demo_project.description = f"{case.customer_segment(lang)} | {case.primary_objective(lang)} | {case.engagement_type(lang)}"
            demo_project.assessment_input = load_consulting_assessment(case.case_id)
            demo_project.add_event("컨설팅 사례 불러오기", case.case_id)
            set_project(demo_project, "assessment")
            st.rerun()
    else:
        st.warning(L(
            "이 사례는 현재 NTR 자동화 범위를 넘어섭니다. NTR은 근거구조와 질문을 정리하지만 최종 자문은 전문가 주도로 수행해야 합니다.",
            "This case extends beyond the current NTR automation scope. NTR can structure the evidence and questions, but the final advisory must remain expert-led.",
        ))

    with st.expander(T("case_library_table"), expanded=False):
        rows = [
            {
                "Case ID": item.case_id,
                L("대표 물질", "Asset"): item.asset(lang) or L("일반", "General"),
                L("고객 유형", "Client Segment"): item.customer_segment(lang),
                L("고객 목적", "Client Objective"): item.primary_objective(lang),
                L("사례", "Case"): item.title(lang),
                L("사례 성격", "Case Basis"): item.case_basis(lang),
                L("자문 범위", "Advisory Scope"): item.automation_scope(lang),
            }
            for item in filtered_cases
        ]
        st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)

def page_project_overview() -> None:
    p = project()

    view = st.session_state.get("ntr_workspace_view", "project")
    if view in {"simulation", "semantic_evaluation", "nme_validation"}:
        if st.button(L("실제 프로젝트로 돌아가기", "Return to project"), key="close_auxiliary_view"):
            close_auxiliary_view(st.session_state)
            st.rerun()
        if view == "nme_validation":
            from nora.nme_workbench import render_nme_validation
            render_nme_validation(language())
        elif view == "simulation":
            render_simulation_workbench(language=language(), key="ly03_simulation")
        else:
            render_semantic_evaluation_workbench(language=language(), key="semantic_eval")
        return

    compound_ready = _compound_entry()
    if st.session_state.get("compound_name_error") or (st.session_state.get("compound_name_required") and not compound_ready):
        return
    structure_column, nme_column, case_column, demo_column, evaluation_column = st.columns(5)
    if nme_column.button(L("기존 약물로 예측 검증", "Validate on known drugs"),key="open_nme_validation",width="stretch"):
        close_auxiliary_view(st.session_state)
        st.session_state["ntr_workspace_view"] = "nme_validation"
        st.rerun()
    if structure_column.button(L("SMILES·SDF로 신약 예측", "Screen a new SMILES / SDF structure"), key="open_structure_prediction", use_container_width=True):
        st.session_state["structure_prediction_open"] = True
        queue_navigation("assessment")
        st.rerun()
    if case_column.button(L("CKD-508 공개 근거 사례", "CKD-508 public evidence case"), key="open_ckd508_public_case", use_container_width=True):
        set_project(create_public_case(), "overview")
        get_store().save(project())
        st.rerun()
    if demo_column.button(L("LY-03 가상 미팅", "LY-03 simulation meeting"), key="open_ly03_simulation", use_container_width=True):
        close_auxiliary_view(st.session_state)
        st.session_state["ntr_workspace_view"] = "simulation"
        st.rerun()
    if evaluation_column.button(L("근거 의미 검증", "Evidence meaning evaluation"), key="open_semantic_evaluation", use_container_width=True):
        close_auxiliary_view(st.session_state)
        st.session_state["ntr_workspace_view"] = "semantic_evaluation"
        st.rerun()

    current = result()
    review = build_toxicology_review(p) if compound_ready else None
    if review is not None:
        existing = bool(lookup_state(p) or st.session_state.get("compound_lookup_ui_error")) and not p.case_evidence
        needs_choice = review["status"] == "ambiguous" or bool(st.session_state.get("compound_lookup_ui_error"))
        if existing:
            if needs_choice or not review["findings"]:
                _render_compound_lookup()
            if review["findings"]:
                render_review_summary(review, language(), key=p.project_id, on_assess=_open_endpoint_assessment)
                if not needs_choice:
                    with st.expander(L("검색 원문·수정", "Search sources and edits"), expanded=False):
                        _render_compound_lookup()
            with st.expander(L("장기별 근거·추가 시험계획·고객 보고서", "Organ evidence, study plan and customer report")):
                render_customer_case_workbench(p, language=language(), key="overview_customer_case")
        else:
            render_customer_case_workbench(p, language=language(), key="overview_customer_case")
        render_public_evidence_workbench(p, language=language(), on_open_case=lambda value: set_project(value,"overview"),
                                         on_saved=lambda value: get_store().save(value), key="overview_public_evidence")
        if not existing:
            with st.expander(L("원문 구간·기존 수치 보기", "Source passages and legacy value view"), expanded=False):
                render_review_summary(review, language(), key=p.project_id, on_assess=_open_endpoint_assessment)
            with st.expander(L("검색 원문·수정", "Search sources and edits"), expanded=False):
                _render_compound_lookup()
        with st.expander(L("영역별 R0–R5·전체 일러스트", "Domain R0–R5 and all illustrations"), expanded=False):
            render_preclinical_explorer(p.assessment_input, current, language(), states=endpoint_result_states(p),
                                       on_assess=_open_endpoint_assessment, review=review, show_detail=False)
    else:
        render_preclinical_explorer(p.assessment_input, current, language(), states=endpoint_result_states(p),
                                   on_assess=_open_endpoint_assessment)
    if not compound_ready:
        render_public_evidence_workbench(p, language=language(), on_open_case=lambda value: set_project(value,"overview"),
                                         on_saved=lambda value: get_store().save(value), key="overview_public_evidence_empty")
        return
    with st.expander(L("프로젝트 도구·가이드라인", "Project tools and guidance"), expanded=False):
        _render_overview_workspace_options(p, current)


def _render_overview_workspace_options(p: ProjectBundle, current) -> None:
    cou = p.assessment_input.context_of_use
    product = p.assessment_input.product
    render_guideline_library()
    next_title, next_description, next_page = _next_action_state()
    render_next_action(next_title, next_description, T("next_best_action"))
    if st.button(L("권장 작업으로 이동", "Go to Recommended Workspace"), type="primary", key=f"next_action_{p.project_id}"):
        queue_navigation(next_page)
        st.rerun()

    with st.expander(L("개발 질문·제품·역할 상세", "Question, product and role details"), expanded=False):
        left, right = st.columns([1.18, 0.82], gap="large")
        with left:
            qoi = cou.question_of_interest or T("qoi_missing")
            st.markdown(
                f"""
    <div class="nora-decision-card">
      <div class="nora-card-label">{safe_html(T('current_question'))}</div>
      <h3>{safe_html(qoi)}</h3>
      <div class="nora-tag-row">
        <span class="nora-tag">{safe_html(T('assessment_objective'))} · {safe_html(fmt(cou.objective))}</span>
        <span class="nora-tag">{safe_html(T('development_stage'))} · {safe_html(fmt(cou.development_stage))}</span>
        <span class="nora-tag">Endpoint · {safe_html(fmt(cou.target_endpoint))}</span>
        <span class="nora-tag">{safe_html(T('intended_role'))} · {safe_html(fmt(cou.intended_evidence_role))}</span>
      </div>
    </div>
    <div class="nora-context-grid">
      <div class="nora-context-card"><span>{safe_html(T('candidate'))}</span><strong>{safe_html(product.product_name or T('not_entered'))}</strong><small>{safe_html(fmt(product.modality))}</small></div>
      <div class="nora-context-card"><span>{safe_html(T('target_mechanism'))}</span><strong>{safe_html(product.target_mechanism or T('not_entered'))}</strong><small>{safe_html(fmt(cou.target_endpoint))}</small></div>
      <div class="nora-context-card"><span>{safe_html(T('carrier_formulation'))}</span><strong>{safe_html(product.carrier_formulation or T('not_entered'))}</strong><small>{safe_html(fmt(product.route))}</small></div>
      <div class="nora-context-card"><span>{safe_html(T('route_exposure'))}</span><strong>{safe_html(fmt(product.route))}</strong><small>{safe_html(fmt(product.exposure_pattern))}</small></div>
    </div>
    """,
                unsafe_allow_html=True,
            )

        with right:
            role_rows = [role_definition(role, language()) for role in range(6)]
            render_role_ladder(
                role_rows,
                current_role=current.evidence_role if current else None,
                heading=T("judgments_made"),
            )

    render_section_band(
        T("quick_start"),
        L("현재 목적에 맞는 작업공간으로 바로 이동할 수 있습니다.", "Move directly to the workspace that matches the current decision need."),
        L("4개 시작점", "4 entry points"),
    )
    st.markdown(
        f"""
<div class="nora-task-grid">
  <div class="nora-task-card"><div class="nora-task-index">01 · EVIDENCE</div><strong>{safe_html(T('start_upload'))}</strong><span>{safe_html(L('AI 모델 카드, NAM 보고서, PK/TK 자료를 출처 위치와 함께 구조화합니다.', 'Structure AI model cards, NAM reports, and PK/TK evidence with source locations.'))}</span></div>
  <div class="nora-task-card"><div class="nora-task-index">02 · ASSESSMENT</div><strong>{safe_html(T('start_manual'))}</strong><span>{safe_html(L('Context of Use와 제품·노출 맥락을 직접 정의해 평가를 시작합니다.', 'Define the Context of Use and product/exposure context to start an assessment.'))}</span></div>
  <div class="nora-task-card"><div class="nora-task-index">03 · ADVISORY</div><strong>{safe_html(_page('consulting'))}</strong><span>{safe_html(L('고객 유형과 개발목적에 맞는 사례, 산출물, 자동화 범위를 비교합니다.', 'Compare client-specific cases, deliverables, and automation boundaries.'))}</span></div>
  <div class="nora-task-card"><div class="nora-task-index">04 · DEMO</div><strong>{safe_html(T('gplct_case'))}</strong><span>{safe_html(L('적용범위 밖 음성예측과 데이터 갭이 어떻게 제한되는지 확인합니다.', 'See how out-of-domain negative predictions and data gaps limit evidence use.'))}</span></div>
</div>
""",
        unsafe_allow_html=True,
    )
    q1, q2, q3, q4 = st.columns(4)
    if q1.button(T("start_upload"), use_container_width=True, key=f"quick_upload_{p.project_id}"):
        queue_navigation("documents")
        st.rerun()
    if q2.button(T("start_manual"), use_container_width=True, key=f"quick_manual_{p.project_id}"):
        queue_navigation("assessment")
        st.rerun()
    if q3.button(_page("consulting"), use_container_width=True, key=f"quick_consulting_{p.project_id}"):
        queue_navigation("consulting")
        st.rerun()
    if q4.button(T("gplct_case"), use_container_width=True, key=f"quick_gplct_{p.project_id}"):
        demo_project = ProjectBundle.new(name="GP-L-CT NTR")
        demo_project.assessment_input = load_case("GP-L-CT — 적용범위 밖 음성예측", language())
        set_project(demo_project, "assessment")
        st.rerun()

    st.markdown(
        f'<div class="nora-compact-note"><strong>{safe_html(T("judgments_not_made"))}</strong><br>{safe_html(T("not_decide_text"))}</div>',
        unsafe_allow_html=True,
    )

def _process_files(uploaded_files: list[Any]) -> tuple[int, int]:
    p = project()
    existing_hashes = {item.sha256 for item in p.documents}
    added_documents: list[DocumentRecord] = []
    skipped = 0
    for uploaded in uploaded_files:
        data = uploaded.getvalue()
        record = extract_document(data, uploaded.name, uploaded.type)
        if record.sha256 in existing_hashes:
            skipped += 1
            continue
        p.documents.append(record)
        added_documents.append(record)
        existing_hashes.add(record.sha256)
    if added_documents:
        new_assertions = extract_assertions_from_documents(added_documents)
        p.assertions.extend(new_assertions)
        add_event("문서 및 Assertion 추가", f"문서 {len(added_documents)}개, Assertion {len(new_assertions)}개")
        invalidate_result()
    return len(added_documents), skipped


def page_documents() -> None:
    p = project()
    render_page_header(
        L("02 · 문서 근거", "02 · Document evidence"),
        T("document_workspace"),
        T("document_workspace_caption"),
    )
    render_guideline_references([
        ref for ref in load_guideline_references() if "reporting" in ref["tags"]
    ])
    render_section_band(
        L("문서가 곧 결론은 아닙니다", "A document is not yet a conclusion"),
        L(
            "NTR은 문서에서 출처가 연결된 Assertion 후보를 만들고, 사람이 검토한 값만 평가 입력에 반영합니다.",
            "NTR creates source-linked candidate Assertions from documents and uses only human-reviewed values in the assessment.",
        ),
        "PDF · DOCX · XLSX · CSV · TXT · JSON",
    )

    upload_col, paste_col = st.columns([1.1, .9], gap="large")
    with upload_col:
        st.markdown(f"#### {L('파일 업로드', 'Upload Files')}")
        upload = st.file_uploader(
            T("document_uploader"),
            type=["pdf", "docx", "txt", "md", "csv", "xlsx", "xlsm", "json"],
            accept_multiple_files=True,
            key=f"doc_upload_{p.project_id}",
        )
        st.caption(L(
            "검색 가능한 PDF를 사용하십시오. 스캔 PDF는 현재 OCR하지 않으며, 원문 페이지·문단·시트 위치를 보존합니다.",
            "Use searchable PDFs. Scanned PDFs are not OCR-processed in this version; source page, paragraph, and sheet locations are preserved.",
        ))
        process_upload = st.button(
            T("process_documents"),
            type="primary",
            use_container_width=True,
            disabled=not bool(upload),
            key=f"process_docs_{p.project_id}",
        )
    with paste_col:
        st.markdown(f"#### {L('텍스트 직접 입력', 'Paste Evidence Text')}")
        manual = st.text_area(
            T("manual_evidence"),
            height=170,
            key=f"manual_evidence_{p.project_id}",
            placeholder=T("manual_evidence_placeholder"),
            label_visibility="collapsed",
        )
        st.caption(L(
            "짧은 모델 검증요약이나 회의 메모에 사용하십시오. 고영향 결론에는 원본 문서와 출처 위치가 필요합니다.",
            "Use this for short model summaries or meeting notes. High-impact conclusions still require original, source-located evidence.",
        ))
        process_manual = st.button(
            T("add_pasted_text"),
            use_container_width=True,
            disabled=not manual.strip(),
            key=f"add_manual_{p.project_id}",
        )

    if process_upload:
        with st.spinner(T("processing_documents")):
            added, skipped = _process_files(upload or [])
        st.success(T("documents_added", added=added, skipped=skipped))
        st.rerun()
    if process_manual:
        class ManualFile:
            name = "Manual_Evidence.txt"
            type = "text/plain"
            def getvalue(self_inner):
                return manual.encode("utf-8")
        added, _skipped = _process_files([ManualFile()])
        st.success(T("manual_added", added=added))
        st.rerun()

    if not p.documents:
        st.info(T("no_documents"))
        return

    render_section_band(
        T("document_inventory"),
        L("문서 처리상태와 Assertion 수를 확인한 뒤, 원문 구간을 검토하십시오.", "Review processing status and Assertion counts, then inspect the original evidence segment."),
        T("items_count", count=len(p.documents)),
    )
    inventory_rows = [localize_document_row(document_inventory_row(item), language()) for item in p.documents]
    st.dataframe(pd.DataFrame(inventory_rows), hide_index=True, use_container_width=True, height=min(420, 90 + 36 * len(inventory_rows)))

    selected_id = st.selectbox(T("review_document"), [item.document_id for item in p.documents],
        format_func=lambda value: next(f"{item.name} · {item.document_id}" for item in p.documents if item.document_id == value),
        key=f"selected_doc_id_{p.project_id}")
    selected = next(item for item in p.documents if item.document_id == selected_id)
    source_labels = {
        "unclassified": L("미분류 · 검토 필요", "Unclassified · review required"),
        "customer_evidence": L("고객 프로젝트 근거", "Customer project evidence"),
        "external_reference": L("외부 참고자료", "External reference"),
    }
    public_lookup_source = selected.document_id.startswith("LOOKUP-")
    source_kind = translated_choice(st.selectbox, L("자료 구분", "Source category"), ["external_reference"] if public_lookup_source else SOURCE_KINDS,
        index=0 if public_lookup_source else (SOURCE_KINDS.index(selected.source_kind) if selected.source_kind in SOURCE_KINDS else 0),
        format_func=lambda value: source_labels[value], key=f"source_kind_{selected.document_id}", disabled=public_lookup_source)
    if public_lookup_source:
        st.caption(L("물질명 검색으로 가져온 공개 자료는 외부 참고자료로 보관됩니다.", "Public name-search results are retained as external references."))
    st.caption(L("고객 프로젝트에 직접 적용되는 자료인지 확인하십시오. 외부 참고자료는 고객 시험 결과를 대신하지 않습니다. 저장 시 검토·추적성 확인을 해제합니다. 이전에 적용된 입력값은 남으므로 다시 검토하십시오.",
        "Confirm that the source directly applies to this customer project. External references do not substitute for customer study results. Saving clears review/traceability attestations; previously applied input values remain and must be reviewed."))
    if st.button(L("자료 구분 저장", "Save source category"), key=f"save_source_kind_{selected.document_id}", disabled=public_lookup_source):
        selected.source_kind = source_kind
        # Source reclassification invalidates earlier provenance attestation, not
        # manually entered assessment values. Those must be reviewed explicitly.
        p.assessment_input.supporting_evidence.evidence_traceable = False
        p.assessment_input.supporting_evidence.assertions_reviewed = False
        add_event("자료 구분 저장", f"{selected.document_id}: {source_kind}")
        invalidate_result()
        st.rerun()
    m1, m2, m3, m4 = st.columns(4)
    m1.metric(T("evidence_segments"), len(selected.segments))
    m2.metric(T("characters_extracted"), f"{len(selected.extracted_text):,}")
    m3.metric(T("auto_assertions"), sum(1 for item in p.assertions if item.source_document_id == selected.document_id))
    m4.metric(T("warnings"), len(selected.warnings))

    if selected.warnings:
        with st.expander(T("document_warnings"), expanded=True):
            for warning in selected.warnings:
                st.warning(warning)

    if selected.segments:
        location = st.selectbox(T("source_location"), [segment.location for segment in selected.segments], key=f"segment_{selected.document_id}")
        segment = next(item for item in selected.segments if item.location == location)
        st.text_area(T("extracted_text"), segment.text, height=360, disabled=True, key=f"segment_text_{selected.document_id}_{location}")

    d1, d2 = st.columns([1, 3])
    if d1.button(T("delete_document"), use_container_width=True, key=f"delete_doc_{selected.document_id}"):
        p.documents = [item for item in p.documents if item.document_id != selected.document_id]
        p.assertions = [item for item in p.assertions if item.source_document_id != selected.document_id]
        add_event("문서 삭제", selected.name)
        invalidate_result()
        st.rerun()
    d2.caption(T("delete_doc_note"))

def page_assertion_review() -> None:
    p = project()
    lang = language()
    render_page_header(
        L("03 · 사람 검토", "03 · Human evidence review"),
        T("assertion_review"),
        T("assertion_review_caption"),
    )
    render_guideline_references([
        ref for ref in load_guideline_references() if "reporting" in ref["tags"]
    ])

    render_public_literature(lang, p.project_id)
    source_blockers = application_blockers(p.assertions, p.documents)
    with st.expander(L("근거 연결 및 검토 갭", "Source linkage and review gaps"), expanded=True):
        st.caption(L(
            "미추출은 근거 없음이나 음성을 뜻하지 않습니다. 기본 입력 점검이며 완전한 규제 체크리스트가 아닙니다. 출처 연결도 과학적 타당성 검증을 의미하지 않습니다.",
            "Not extracted does not mean absent or negative evidence. This is an intake check, not a complete regulatory checklist. Source linkage is not scientific validation."))
        states = {
            "all_candidates_rejected": L("후보 모두 거절 · 추가 검토 필요", "All candidates rejected · further review required"),
            "not_extracted": L("미추출 · 원문/추가자료 확인", "Not extracted · inspect source/request evidence"),
            "conflicting_reviewed_values": L("승인값 충돌 · 해결 필요", "Conflicting reviewed values · resolve"),
            "source_review_required": L("자료 구분/출처·값 검토 필요", "Source category/linkage or value review required"),
            "reviewed_source_linked": L("검토 및 출처 연결됨 · 전문가 판단 필요", "Reviewed and source-linked · expert judgment required"),
            "human_review_pending": L("사람 검토 대기", "Human review pending"),
        }
        gap_rows = evidence_gap_rows(p.assertions, p.documents)
        st.dataframe(pd.DataFrame([{
            L("평가 필드", "Assessment field"): row["field_path"],
            L("검토 상태", "Review state"): states[row["review_state"]],
            "Assertion IDs": row["assertion_ids"],
            L("원문 위치", "Source locations"): row["source_locations"],
        } for row in gap_rows]), hide_index=True, use_container_width=True)
        if source_blockers:
            st.warning(L("승인된 근거의 자료 구분·원문 연결 또는 값 형식을 확인해야 하므로 적용을 보류합니다. 원문과 검토값을 확인하십시오.",
                "Application is blocked because reviewed claims need source classification/linkage or value-format review. Inspect the source and reviewed value."))
            st.json(source_blockers)

    _manual_assertion_form(p)
    if not p.assertions:
        st.info(T("no_assertions"))
        return

    counts = _status_counts()
    accepted_count = counts.get("승인", 0) + counts.get("수정", 0)
    reviewed_count = counts.get("승인", 0) + counts.get("수정", 0) + counts.get("거절", 0)
    review_percent = int(round(reviewed_count / max(1, len(p.assertions)) * 100))
    render_section_band(
        L("검토 진행상태", "Review Progress"),
        L(
            "자동 추출값은 모두 후보입니다. 특히 ‘없음’, ‘미포함’, ‘측정하지 않음’과 같은 부정문은 원문 범위를 직접 확인하십시오.",
            "All extracted values are candidates. Verify the source scope directly, especially for negations such as not available, not included, or not measured.",
        ),
        f"{review_percent}%",
    )
    st.progress(review_percent / 100)

    c1, c2, c3, c4 = st.columns(4)
    c1.metric(T("total"), len(p.assertions))
    c2.metric(T("proposed"), counts.get("제안됨", 0))
    c3.metric(T("approved_corrected"), counts.get("승인", 0) + counts.get("수정", 0))
    c4.metric(T("rejected"), counts.get("거절", 0))

    reviewed_conflicts = reviewed_assertion_conflicts(p.assertions)
    if reviewed_conflicts:
        conflict_lines = "; ".join(f"{field}: {', '.join(values)}" for field, values in reviewed_conflicts.items())
        st.error(L(
            f"상충하는 승인·수정 값이 있습니다. 자동 적용이 차단됩니다: {conflict_lines}",
            f"Conflicting approved/corrected values were found. Automatic application is blocked: {conflict_lines}",
        ))

    all_value = "__all__"
    with st.expander(L("검토 필터와 검색", "Review Filters & Search"), expanded=True):
        f1, f2, f3 = st.columns(3)
        categories = sorted({item.category for item in p.assertions})
        documents = sorted({item.source_document_name for item in p.assertions})
        selected_category = translated_choice(f1.selectbox,
            T("category"),
            [all_value] + categories,
            format_func=lambda value: i18n_text("total", lang) if value == all_value else category_label(value, lang),
            key=f"assert_cat_{p.project_id}",
        )
        selected_status = translated_choice(f2.selectbox,
            T("review_status"),
            [all_value] + REVIEW_STATUS_OPTIONS,
            format_func=lambda value: i18n_text("total", lang) if value == all_value else review_status_label(value, lang),
            key=f"assert_status_{p.project_id}",
        )
        selected_document = translated_choice(f3.selectbox,
            T("source_document"),
            [all_value] + documents,
            format_func=lambda value: i18n_text("total", lang) if value == all_value else value,
            key=f"assert_doc_{p.project_id}",
        )
        search = st.text_input(T("search"), key=f"assert_search_{p.project_id}", placeholder=T("search_placeholder"))

    filtered: list[EvidenceAssertion] = []
    for item in p.assertions:
        if selected_category != all_value and item.category != selected_category:
            continue
        if selected_status != all_value and item.review_status != selected_status:
            continue
        if selected_document != all_value and item.source_document_name != selected_document:
            continue
        haystack = f"{item.label_ko} {assertion_field_label(item, 'en')} {item.proposed_value} {fmt(item.proposed_value)} {item.source_excerpt}".lower()
        if search and search.lower() not in haystack:
            continue
        filtered.append(item)

    raw_rows = assertion_table_rows(filtered)
    rows = [localize_assertion_row(row, item, lang) for row, item in zip(raw_rows, filtered)]
    if not rows:
        st.warning(T("no_filtered_assertions"))
        return

    st.caption(L(
        f"현재 필터 결과 {len(rows)}개. 값, 출처 위치, 원문 발췌를 함께 읽고 상태를 지정하십시오.",
        f"{len(rows)} Assertion(s) match the current filters. Review the value, source location, and source excerpt together before assigning a status.",
    ))
    frame = pd.DataFrame(rows)
    cols = ASSERTION_COLUMNS[lang]
    status_column = cols["검토 상태"]
    confidence_column = cols["추출 신뢰도"]
    excerpt_column = cols["근거 발췌"]
    value_column = cols["제안/수정 값"]
    note_column = cols["검토 메모"]
    disabled = [
        cols["Assertion ID"], cols["분류"], cols["평가 필드"], cols["Field Path"], cols["형식"],
        cols["출처 문서"], cols["출처 위치"], cols["근거 발췌"], cols["추출 신뢰도"],
    ]
    review_options = [review_status_label(status, lang) for status in REVIEW_STATUS_OPTIONS]
    edited = st.data_editor(
        frame,
        hide_index=True,
        use_container_width=True,
        height=540,
        num_rows="fixed",
        key=f"assertion_editor_{p.project_id}_{selected_category}_{selected_status}_{selected_document}_{lang}",
        disabled=disabled,
        column_config={
            status_column: st.column_config.SelectboxColumn(status_column, options=review_options, required=True, width="medium"),
            confidence_column: st.column_config.NumberColumn(confidence_column, min_value=0.0, max_value=1.0, format="%.2f", width="small"),
            excerpt_column: st.column_config.TextColumn(excerpt_column, width="large"),
            value_column: st.column_config.TextColumn(value_column, width="medium"),
            note_column: st.column_config.TextColumn(note_column, width="medium"),
        },
    )

    assertion_reviewer = st.text_input(
        L("주장 검토자 이름", "Assertion reviewer name"), value=p.owner,
        key=f"assertion_reviewer_{p.project_id}",
    )
    b1, b2 = st.columns([1, 1])
    if b1.button(T("save_edits"), type="primary", use_container_width=True, key=f"save_assert_{p.project_id}_{lang}"):
        internal_rows = [internalize_assertion_row(row, lang) for row in edited.to_dict("records")]
        if any(row.get("검토 상태") in {"승인", "수정"} for row in internal_rows) and not assertion_reviewer.strip():
            st.error(L("승인·수정 근거에는 검토자 이름이 필요합니다.", "A reviewer name is required for approved/corrected claims."))
            return
        updated_subset = assertions_from_table_rows(internal_rows, p.assertions, reviewer=assertion_reviewer)
        updated_by_id = {item.assertion_id: item for item in updated_subset}
        p.assertions = [updated_by_id.get(item.assertion_id, item) for item in p.assertions]
        add_event("Assertion 검토 저장", f"필터 결과 {len(updated_subset)}개")
        invalidate_result()
        st.success(T("review_saved"))
        st.rerun()
    b2.button(
        T("apply_approved"),
        use_container_width=True,
        key=f"apply_assert_{p.project_id}_{lang}",
        disabled=not accepted_count or bool(reviewed_conflicts or source_blockers),
        help=(L("승인 또는 수정한 근거를 ‘편집 내용 저장’으로 먼저 저장하세요.", "Approve or correct a claim and save the edits first.")
              if not accepted_count else L("상충하는 reviewed value를 먼저 하나로 해결하십시오.", "Resolve conflicting reviewed values before applying them.") if reviewed_conflicts else None),
        on_click=_apply_approved_evidence,
    )

    st.info(L(
        "안전설계: 필터 결과 일괄 승인은 제공하지 않습니다. 동일 필드의 상충값과 부정문을 개별 검토한 뒤 승인 또는 수정하십시오.",
        "Safety-by-design: bulk approval is disabled. Review conflicting values and negation scope individually before approval or correction.",
    ))
    with st.expander(T("evidence_principles")):
        if lang == "ko":
            st.markdown(
                """
- `제안됨`: AI 또는 규칙기반 추출 후보이며 평가에 사용하지 않음
- `승인`: 출처와 값이 맞다고 사람이 확인
- `수정`: 사람이 값을 수정한 후 평가에 사용
- `거절`: 잘못된 추출이므로 사용하지 않음
- R4/R5에는 단순 문서 존재가 아니라 **출처 위치가 연결된 승인 Assertion과 전문가 검토**가 필요
"""
            )
        else:
            st.markdown(
                """
- `Proposed`: an AI- or rule-extracted candidate; not used in the assessment
- `Approved`: a human confirmed the source and value
- `Corrected`: a human corrected the value before use
- `Rejected`: an incorrect extraction that is excluded
- R4/R5 require **reviewed, source-linked Assertions and toxicology-expert review**, not merely the presence of a document
"""
            )

def _assessment_form() -> AssessmentInput | None:
    p = project()
    current = p.assessment_input
    profile = profile_for_endpoint(current.context_of_use.target_endpoint)
    prefix = f"{p.project_id}_{profile.key if profile else 'unknown'}"

    def idx(options: list[Any], current_value: Any) -> int:
        return options.index(current_value) if current_value in options else 0

    def sb(target: Any, label_ko: str, label_en: str, options: list[Any], current_value: Any, key: str) -> Any:
        # Imported or unmeasured values remain visible; never replace them with
        # the first, potentially affirmative, choice merely by opening a form.
        if current_value not in options:
            options = [current_value, *options]
        return translated_choice(target.selectbox,
            L(label_ko, label_en),
            options,
            index=idx(options, current_value),
            format_func=lambda value, lang=language(): value_label(value, lang),
            key=f"{prefix}_{key}",
        )

    st.caption(L("언어를 바꾸기 전에 작성 중인 평가 입력을 저장하세요.",
                 "Save assessment edits before switching languages."))
    with st.form(f"assessment_form_{prefix}"):
        tabs = st.tabs(
            [
                L("사용 맥락", "Context of Use"),
                L("제품·노출", "Product & Exposure"),
                L("AI 모델 정보", "AI Model Card"),
                L("NAM 시험 정보", "NAM Assay Card"),
                L("보조근거·Governance", "Supporting Evidence & Governance"),
            ]
        )

        endpoint_options = list(ENDPOINT_OPTIONS)
        with tabs[0]:
            render_section_band(
                L("결정 맥락", "Decision Context"),
                L("무엇을 결정하려는지, 잘못된 판단의 영향이 얼마나 큰지 먼저 정의합니다.", "Define the decision, the intended evidence role, and the consequence of an incorrect conclusion before reviewing model outputs."),
                "Context of Use",
            )
            c1, c2, c3 = st.columns(3)
            objective_options = ["AI 독성예측 결과 검증", "NAM 결과의 사람 관련성 평가", "AI·NAM·기존 근거 통합", "동물시험 범위 축소 가능성 평가", "특정 독성시험 대체 후보 평가"]
            if profile and profile.is_exposure_only:
                objective_options = ["PK/TK 노출 근거 검토", "노출 번역 보조근거 평가", "특정 노출시험 축소 가능성 평가", "특정 노출시험 대체 후보 평가"]
            objective = sb(c1, "평가 목적", "Assessment Objective", objective_options, current.context_of_use.objective, "cou_objective")
            stage_options = ["탐색 연구", "후보물질 선정", "초기 비임상 개발", "IND/CTA 준비"]
            development_stage = sb(c2, "개발 단계", "Development Stage", stage_options, current.context_of_use.development_stage, "cou_stage")
            target_endpoint = current.context_of_use.target_endpoint
            c3.text_input(L("대상 Endpoint", "Target Endpoint"), value=value_label(target_endpoint, language()),
                          disabled=True, key=f"{prefix}_cou_endpoint")
            question = st.text_area(
                "Question of Interest",
                value=current.context_of_use.question_of_interest,
                height=110,
                key=f"{prefix}_cou_question",
                placeholder=L(
                    f"예: 현재 근거가 후보물질의 {profile.ko if profile else '선택한 영역'}를 검토하고 정의된 후속 시험 범위를 줄이는 데 충분한가?",
                    f"Example: Does the evidence support the defined {profile.en if profile else 'selected domain'} question and reduction of a specified follow-up study?",
                ),
            )
            r1, r2, r3 = st.columns(3)
            role_options = ["R1 · 가설 생성", "R2 · 초기 선별", "R3 · 보조 근거", "R4 · 동물시험 축소 지원", "R5 · 특정 시험 대체 후보"]
            intended_role = sb(r1, "의도한 Evidence Role", "Intended Evidence Role", role_options, current.context_of_use.intended_evidence_role, "cou_role")
            jurisdiction_options = ["연구용 / 내부 의사결정", "미국 FDA 사전미팅 준비", "유럽 EMA Scientific Advice 준비", "CTA/IND 근거 패키지 준비"]
            jurisdiction = sb(r2, "관할·규제 맥락", "Jurisdiction / Regulatory Context", jurisdiction_options, current.context_of_use.jurisdiction, "cou_jurisdiction")
            decision_owner = r3.text_input(L("의사결정 책임자", "Decision Owner"), value=current.context_of_use.decision_owner, key=f"{prefix}_cou_owner")
            risk1, risk2 = st.columns(2)
            model_influence = risk1.slider(
                L("AI/NAM 결과의 의사결정 영향", "Influence of AI/NAM on the Decision"),
                1,
                5,
                int(current.context_of_use.model_influence),
                key=f"{prefix}_cou_influence",
                help=L("1은 참고자료, 5는 사실상 단독 결정입니다.", "1 means reference-only; 5 means the output is effectively the sole determinant."),
            )
            decision_consequence = risk2.slider(
                L("오판 시 결과의 심각성", "Consequence of an Incorrect Decision"),
                1,
                5,
                int(current.context_of_use.decision_consequence),
                key=f"{prefix}_cou_consequence",
            )

        with tabs[1]:
            render_section_band(
                L("제품과 예정 노출", "Product & Intended Exposure"),
                L("제품 modality, 전달체, 경로, 반복기간과 사람노출을 함께 입력해야 AI/NAM 결과의 적용성을 판단할 수 있습니다.", "Product modality, carrier, route, duration, and human exposure must be considered together when judging AI/NAM applicability."),
                L("필수 맥락", "Required context"),
            )
            p1, p2, p3 = st.columns(3)
            product_name = p1.text_input(L("후보·제품명", "Candidate / Product Name"), value=current.product.product_name, key=f"{prefix}_product_name")
            modality_options = ["저분자 NME", "올리고뉴클레오타이드", "siRNA 치료제", "나노의약품", "siRNA + 나노의약품", "바이오의약품", "유전자치료제"]
            modality = sb(p2, "제품 Modality", "Product Modality", modality_options, current.product.modality, "product_modality")
            indication = p3.text_input(L("적응증", "Indication"), value=current.product.indication, key=f"{prefix}_product_indication")
            p4, p5, p6 = st.columns(3)
            active_substance = p4.text_input(L("유효성분·서열", "Active Substance / Sequence"), value=current.product.active_substance,
                                             disabled=bool(p.compound_name), key=f"{prefix}_product_active")
            target_mechanism = p5.text_input(L("표적·작용기전", "Target / Mechanism of Action"), value=current.product.target_mechanism, key=f"{prefix}_product_target")
            carrier_formulation = p6.text_input(L("전달체·제형", "Carrier / Formulation"), value=current.product.carrier_formulation, key=f"{prefix}_product_carrier")
            p7, p8, p9 = st.columns(3)
            route_options = ["경구", "정맥투여", "근육주사", "피하주사", "흡입", "국소"]
            route = sb(p7, "투여경로", "Route of Administration", route_options, current.product.route, "product_route")
            exposure_options = ["단회 노출", "반복 노출", "지속 노출"]
            exposure_pattern = sb(p8, "노출 형태", "Exposure Pattern", exposure_options, current.product.exposure_pattern, "product_exposure")
            planned_dose = p9.text_input(L("계획 용량", "Planned Dose"), value=current.product.planned_dose, key=f"{prefix}_product_dose")
            p10, p11, p12 = st.columns(3)
            frequency = p10.text_input(L("투여빈도", "Dosing Frequency"), value=current.product.frequency, key=f"{prefix}_product_frequency")
            treatment_duration = p11.text_input(L("투여기간", "Treatment Duration"), value=current.product.treatment_duration, key=f"{prefix}_product_duration")
            organs_key = f"{prefix}_product_organs"
            organs = current.product.target_organs
            # Translate the initial preset only, retaining the stored evidence verbatim.
            presets = {"미확인": value_label("미확인", "en"), "간, 비장": "Liver, spleen"}
            displayed = presets.get(organs, organs) if language() == "en" else organs
            previous = st.session_state.get("_organs_preset")
            if (organs in presets and previous and previous[:2] == (organs_key, organs)
                    and previous[2] != displayed and st.session_state.get(organs_key) == previous[2]):
                st.session_state[organs_key] = displayed
            st.session_state["_organs_preset"] = (organs_key, organs, displayed)
            entry = p12.text_input(L("예상 표적장기", "Expected Target Organs"), value=displayed, key=organs_key)
            target_organs = organs if entry == displayed else entry
            p13, p14 = st.columns(2)
            human_cmax = p13.text_input(L("예상 Cmax", "Expected Cmax"), value=current.product.human_cmax, key=f"{prefix}_product_cmax")
            human_auc = p14.text_input(L("예상 AUC", "Expected AUC"), value=current.product.human_auc, key=f"{prefix}_product_auc")
            p15, p16 = st.columns(2)
            distribution_options = ["없음", "정성적 자료", "정량적 자료"]
            distribution_status = sb(p15, "Biodistribution", "Biodistribution", distribution_options, current.product.distribution_status, "product_distribution")
            rep_options = ["불명확", "부분적으로 확인", "임상제품 대표성 확인"]
            representativeness = sb(p16, "시험물질 대표성", "Test-Article Representativeness", rep_options, current.product.test_article_representativeness, "product_representative")

        with tabs[2]:
            render_section_band(
                L("AI 노출 예측의 신뢰성", "AI Exposure Prediction Credibility") if profile and profile.is_exposure_only else L("AI 독성 예측의 신뢰성", "AI Toxicity Prediction Credibility"),
                L(
                    "평균 정확도나 p-value만으로 판단하지 않습니다. 데이터 출처, ground truth, leakage, calibration, applicability domain, 개별 예측 불확실성과 lifecycle을 분리해 검토합니다.",
                    "Do not rely on average accuracy or p-values alone. Review data provenance, ground truth, leakage, calibration, applicability domain, prediction-level uncertainty, and lifecycle governance separately.",
                ),
                L("AI 신뢰성 프로파일", "AI credibility profile"),
            )
            use_ai = st.checkbox(
                L("AI/in silico 근거 사용", "Use AI / In Silico Evidence"),
                value=current.ai_model.use_ai,
                key=f"{prefix}_ai_use",
            )
            if profile and profile.is_exposure_only:
                st.caption(L("현재 정량 노출예측 전용 검증은 지원하지 않아 AI를 사용하는 PK/TK 역할은 R2까지입니다.",
                             "Dedicated quantitative exposure-prediction validation is not yet supported; PK/TK assessments using AI are limited to R2."))
            st.caption(
                L(
                    "모델 출력확률은 NTR의 Evidence Confidence와 동일하지 않습니다. 필수정보가 없으면 비워두고, 근거가 있는 값만 입력하십시오.",
                    "A model output probability is not the same as NTR Evidence Confidence. Leave fields blank when evidence is unavailable and enter only source-supported values.",
                )
            )

            with st.expander(L("1 · 모델 식별과 예측 결과", "1 · Model Identity & Prediction"), expanded=True):
                a1, a2, a3 = st.columns(3)
                model_name = a1.text_input(L("모델명", "Model Name"), value=current.ai_model.model_name, key=f"{prefix}_ai_name")
                model_version = a2.text_input(L("모델 버전", "Model Version"), value=current.ai_model.model_version, key=f"{prefix}_ai_version")
                model_type_options = ["Rule-based QSAR", "Statistical QSAR", "Machine learning classifier", "Deep learning / GNN", "Transcriptomic signature model"]
                model_type = sb(a3, "모델 유형", "Model Type", model_type_options, current.ai_model.model_type, "ai_type")
                a4, a5, a6 = st.columns(3)
                ai_endpoint = sb(a4, "예측 Endpoint", "Predicted Endpoint", endpoint_options, current.ai_model.endpoint, "ai_endpoint")
                result_options = ["정량 노출예측", "경계 / 불확실"] if profile and profile.is_exposure_only else ["음성 / 낮은 위험 예측", "양성 / 위험 신호", "경계 / 불확실"]
                ai_result = sb(a5, "AI 예측 결과", "AI Prediction Result", result_options, current.ai_model.result, "ai_result")
                ai_probability = a6.text_input(
                    L("모델 출력값(%)", "Model Output (%)"),
                    value="" if current.ai_model.probability_percent is None else str(current.ai_model.probability_percent),
                    key=f"{prefix}_ai_probability",
                    help=L("확률, 원시 score 또는 ensemble agreement 중 무엇인지 다음 항목에서 정의합니다.", "Define below whether this is a probability, raw score, or ensemble agreement."),
                )
                a7, a8 = st.columns(2)
                probability_type_options = ["보정된 확률", "원시 모델점수", "Ensemble agreement", "불명확"]
                probability_type = sb(a7, "출력값의 의미", "Output Semantics", probability_type_options, current.ai_model.probability_type, "ai_probability_type")
                ai_source = a8.text_input(L("모델·검증자료 출처", "Model / Validation Source"), value=current.ai_model.source, key=f"{prefix}_ai_source")

            with st.expander(L("2 · Endpoint와 Ground Truth", "2 · Endpoint & Ground Truth"), expanded=False):
                endpoint_definition = st.text_area(
                    L("Endpoint 정의", "Endpoint Definition"),
                    value=current.ai_model.endpoint_definition,
                    height=85,
                    key=f"{prefix}_ai_endpoint_definition",
                    help=L("양성·음성 기준, 관찰기간, 중증도 및 adverse threshold를 구체적으로 기록합니다.", "Specify positive/negative criteria, observation window, severity, and adversity threshold."),
                )
                g1, g2 = st.columns(2)
                reference_options = ["전문가 adjudication / 임상 기준", "검증된 in vivo / 병리 기준", "검증된 NAM 기준", "문헌 / 라벨 기반", "불명확"]
                reference_standard = sb(g1, "Reference standard", "Reference Standard", reference_options, current.ai_model.reference_standard, "ai_reference_standard")
                label_quality_options = ["전문가 검토·합의", "독립적 검토", "단일 출처 / 자동 라벨", "불명확"]
                label_quality = sb(g2, "Label 품질", "Label Quality", label_quality_options, current.ai_model.label_quality, "ai_label_quality")
                g3, g4 = st.columns(2)
                missing_policy_options = ["미평가와 음성을 명확히 구분", "일부 구분", "미평가를 음성으로 처리", "불명확"]
                missing_label_policy = sb(g3, "Missing-label 정책", "Missing-Label Policy", missing_policy_options, current.ai_model.missing_label_policy, "ai_missing_policy")
                g4.markdown("<div style='height:.1rem'></div>", unsafe_allow_html=True)
                time_window_defined = g4.checkbox(L("독성 관찰기간이 정의됨", "Toxicity Time Window Defined"), value=current.ai_model.time_window_defined, key=f"{prefix}_ai_time_window")
                severity_threshold_defined = g4.checkbox(L("중증도·Adversity 기준이 정의됨", "Severity / Adversity Threshold Defined"), value=current.ai_model.severity_threshold_defined, key=f"{prefix}_ai_severity_threshold")

            with st.expander(L("3 · 학습데이터, 분할과 Leakage", "3 · Dataset, Splitting & Leakage"), expanded=False):
                d1, d2 = st.columns(2)
                dataset_source = d1.text_input(L("데이터 출처", "Dataset Source"), value=current.ai_model.dataset_source, key=f"{prefix}_ai_dataset_source")
                dataset_version = d2.text_input(L("데이터셋 버전·식별자", "Dataset Version / Identifier"), value=current.ai_model.dataset_version, key=f"{prefix}_ai_dataset_version")
                d3, d4 = st.columns(2)
                training_sample_size = d3.text_input(L("학습표본 수", "Training Sample Size"), value="" if current.ai_model.training_sample_size is None else str(current.ai_model.training_sample_size), key=f"{prefix}_ai_training_n")
                positive_class_percent = d4.text_input(L("독성 양성 비율(%)", "Positive Toxicity Class (%)"), value="" if current.ai_model.positive_class_percent is None else str(current.ai_model.positive_class_percent), key=f"{prefix}_ai_positive_class")
                d5, d6 = st.columns(2)
                split_options = ["외부 독립검증", "시간 분할", "Scaffold 분할", "무작위 분할", "불명확"]
                split_strategy = sb(d5, "분할전략", "Split Strategy", split_options, current.ai_model.split_strategy, "ai_split_strategy")
                independence_options = ["독립 확인", "부분 확인", "비독립 / 중복 확인", "불명확"]
                test_set_independence = sb(d6, "시험세트 독립성", "Test-Set Independence", independence_options, current.ai_model.test_set_independence, "ai_test_independence")
                d7, d8 = st.columns(2)
                leakage_options = ["평가 완료 — 문제 없음", "일부 확인", "누수 가능성", "누수 확인", "미평가"]
                leakage_assessment = sb(d7, "Data leakage 평가", "Data Leakage Assessment", leakage_options, current.ai_model.leakage_assessment, "ai_leakage")
                duplicate_options = ["평가 완료 — 문제 없음", "중복 제거 / 관리", "일부 확인", "중복 확인", "미평가"]
                duplicate_assessment = sb(d8, "중복·Scaffold overlap", "Duplicate / Scaffold Overlap", duplicate_options, current.ai_model.duplicate_assessment, "ai_duplicates")
                domain_values = list(dict.fromkeys(["저분자", "올리고뉴클레오타이드", "나노의약품", "바이오의약품", *current.ai_model.domain_modalities]))
                domain_modalities = translated_choice(st.multiselect,
                    L("학습·검증자료 Modality", "Modalities in Training / Validation Data"),
                    domain_values,
                    default=current.ai_model.domain_modalities,
                    format_func=lambda value, lang=language(): value_label(value, lang),
                    key=f"{prefix}_ai_domain_modalities",
                )

            with st.expander(L("4 · 성능, Threshold와 Calibration", "4 · Performance, Threshold & Calibration"), expanded=False):
                p1, p2 = st.columns(2)
                ext_options = ["확인됨", "부분적으로 확인", "없음", "불명확"]
                external_validation = sb(p1, "외부 독립검증", "Independent External Validation", ext_options, current.ai_model.external_validation, "ai_external")
                represent_options = ["현재 COU에 적절", "부분적으로 적절", "부적절", "불명확"]
                external_validation_representativeness = sb(p2, "외부검증 대표성", "External-Validation Representativeness", represent_options, current.ai_model.external_validation_representativeness, "ai_external_rep")
                p3, p4, p5 = st.columns(3)
                sensitivity = p3.text_input("Sensitivity (%)", value="" if current.ai_model.sensitivity_percent is None else str(current.ai_model.sensitivity_percent), key=f"{prefix}_ai_sensitivity")
                specificity = p4.text_input("Specificity (%)", value="" if current.ai_model.specificity_percent is None else str(current.ai_model.specificity_percent), key=f"{prefix}_ai_specificity")
                fnr = p5.text_input("False-negative rate (%)", value="" if current.ai_model.false_negative_rate_percent is None else str(current.ai_model.false_negative_rate_percent), key=f"{prefix}_ai_fnr")
                p6, p7, p8 = st.columns(3)
                fpr = p6.text_input("False-positive rate (%)", value="" if current.ai_model.false_positive_rate_percent is None else str(current.ai_model.false_positive_rate_percent), key=f"{prefix}_ai_fpr")
                ppv = p7.text_input("PPV (%)", value="" if current.ai_model.ppv_percent is None else str(current.ai_model.ppv_percent), key=f"{prefix}_ai_ppv")
                npv = p8.text_input("NPV (%)", value="" if current.ai_model.npv_percent is None else str(current.ai_model.npv_percent), key=f"{prefix}_ai_npv")
                p9, p10, p11 = st.columns(3)
                balanced_accuracy = p9.text_input("Balanced accuracy (%)", value="" if current.ai_model.balanced_accuracy_percent is None else str(current.ai_model.balanced_accuracy_percent), key=f"{prefix}_ai_balanced_accuracy")
                auroc = p10.text_input("AUROC (0–1)", value="" if current.ai_model.auroc is None else str(current.ai_model.auroc), key=f"{prefix}_ai_auroc")
                auprc = p11.text_input("AUPRC (0–1)", value="" if current.ai_model.auprc is None else str(current.ai_model.auprc), key=f"{prefix}_ai_auprc")
                p12, p13 = st.columns(2)
                ci_options = ["보고됨", "부분 보고", "미보고", "불명확"]
                performance_confidence_intervals = sb(p12, "성능 신뢰구간", "Performance Confidence Intervals", ci_options, current.ai_model.performance_confidence_intervals, "ai_ci")
                decision_threshold = p13.text_input(L("Decision threshold", "Decision Threshold"), value="" if current.ai_model.decision_threshold is None else str(current.ai_model.decision_threshold), key=f"{prefix}_ai_threshold")
                p14, p15, p16, p17 = st.columns(4)
                cal_options = ["검증됨", "부분 검증", "미검증", "불명확"]
                calibration = sb(p14, "확률 Calibration", "Probability Calibration", cal_options, current.ai_model.calibration_status, "ai_calibration")
                brier_score = p15.text_input("Brier score", value="" if current.ai_model.brier_score is None else str(current.ai_model.brier_score), key=f"{prefix}_ai_brier")
                calibration_slope = p16.text_input("Calibration slope", value="" if current.ai_model.calibration_slope is None else str(current.ai_model.calibration_slope), key=f"{prefix}_ai_cal_slope")
                calibration_intercept = p17.text_input("Calibration intercept", value="" if current.ai_model.calibration_intercept is None else str(current.ai_model.calibration_intercept), key=f"{prefix}_ai_cal_intercept")
                st.caption(L("p-value는 모델 차이 검정에 참고할 수 있지만, 독성모델의 유용성은 sensitivity/FNR, predictive values, calibration, confidence intervals와 applicability를 함께 봐야 합니다.", "P-values may support model-comparison tests, but toxicity-model utility requires sensitivity/FNR, predictive values, calibration, confidence intervals, and applicability together."))

            with st.expander(L("5 · 후보 적용성과 개별 예측 불확실성", "5 · Candidate Applicability & Prediction Uncertainty"), expanded=False):
                q1, q2 = st.columns(2)
                domain_options = ["자동 평가", "In-domain", "Borderline", "Out-of-domain", "Unknown"]
                domain_status = sb(q1, "후보 Applicability Domain", "Candidate Applicability Domain", domain_options, current.ai_model.domain_status, "ai_domain_status")
                ood_options = ["정량 평가 — In-domain", "정량 평가 — Borderline", "정량 평가 — Out-of-domain", "없음", "불명확"]
                ood_detection = sb(q2, "OOD 탐지", "Out-of-Distribution Detection", ood_options, current.ai_model.ood_detection, "ai_ood")
                q3, q4 = st.columns(2)
                nearest_neighbor_similarity = q3.text_input(L("가장 가까운 유사체 유사도(%)", "Nearest-Neighbor Similarity (%)"), value="" if current.ai_model.nearest_neighbor_similarity_percent is None else str(current.ai_model.nearest_neighbor_similarity_percent), key=f"{prefix}_ai_nn_similarity")
                prediction_interval = q4.text_input(L("Prediction interval / 범위", "Prediction Interval / Range"), value=current.ai_model.prediction_interval, key=f"{prefix}_ai_prediction_interval")
                q5, q6 = st.columns(2)
                uncertainty_options = ["낮음", "중간", "높음", "불명확"]
                prediction_uncertainty = sb(q5, "개별 예측 불확실성", "Prediction-Level Uncertainty", uncertainty_options, current.ai_model.prediction_uncertainty, "ai_pred_uncertainty")
                q6.markdown("<div style='height:.1rem'></div>", unsafe_allow_html=True)
                input_quality_verified = q6.checkbox(L("입력 구조·서열·제형 품질 검증 완료", "Input Structure / Sequence / Formulation Verified"), value=current.ai_model.input_quality_verified, key=f"{prefix}_ai_input_quality")
                q7, q8 = st.columns(2)
                explainability_options = ["기전과 연결됨", "부분 연결", "없음", "불명확"]
                explainability_status = sb(q7, "예측 설명가능성", "Prediction Explainability", explainability_options, current.ai_model.explainability_status, "ai_explainability")
                plausibility_options = ["높음", "중간", "낮음", "불명확"]
                biological_plausibility = sb(q8, "생물학적 타당성", "Biological Plausibility", plausibility_options, current.ai_model.biological_plausibility, "ai_plausibility")

            with st.expander(L("6 · 재현성, 변경관리와 Lifecycle", "6 · Reproducibility, Change Control & Lifecycle"), expanded=False):
                l1, l2 = st.columns(2)
                code_commit = l1.text_input(L("Code commit / model artifact ID", "Code Commit / Model Artifact ID"), value=current.ai_model.code_commit, key=f"{prefix}_ai_code_commit")
                software_environment = l2.text_input(L("Software environment / lock", "Software Environment / Lock"), value=current.ai_model.software_environment, key=f"{prefix}_ai_environment")
                l3, l4 = st.columns(2)
                training_data_hash = l3.text_input(L("학습데이터 Hash", "Training-Data Hash"), value=current.ai_model.training_data_hash, key=f"{prefix}_ai_data_hash")
                last_validation_date = l4.text_input(L("최근 검증일", "Last Validation Date"), value=current.ai_model.last_validation_date, placeholder="YYYY-MM-DD", key=f"{prefix}_ai_validation_date")
                l5, l6, l7 = st.columns(3)
                drift_options = ["운영 중", "계획 있음", "없음"]
                drift_monitoring = sb(l5, "Drift monitoring", "Drift Monitoring", drift_options, current.ai_model.drift_monitoring, "ai_drift")
                change_options = ["정의됨", "부분 정의", "불명확"]
                change_control = sb(l6, "Change control", "Change Control", change_options, current.ai_model.change_control, "ai_change_control")
                lifecycle_options = ["정의됨", "부분 정의", "없음"]
                lifecycle_plan = sb(l7, "Lifecycle plan", "Lifecycle Plan", lifecycle_options, current.ai_model.lifecycle_plan, "ai_lifecycle")
                known_limitations = st.text_area(L("알려진 한계", "Known Limitations"), value=current.ai_model.known_limitations, height=90, key=f"{prefix}_ai_limitations")

        with tabs[3]:
            render_section_band(
                L("NAM 시험계와 실행 유효성", "NAM Test System & Execution Validity"),
                L("사람 유래 여부만으로 충분하지 않습니다. 관련 세포, 대사·면역기능, 대조군, 반복노출과 실제 세포노출을 함께 확인합니다.", "Human origin alone is insufficient. Review relevant cells, metabolic and immune competence, controls, repeat exposure, and measured cellular exposure together."),
                "Assay Card",
            )
            use_nam = st.checkbox(L("사람 관련 NAM 근거 사용", "Use Human-Relevant NAM Evidence"), value=current.nam_assay.use_nam, key=f"{prefix}_nam_use")
            n1, n2, n3 = st.columns(3)
            nam_types = list(dict.fromkeys([current.nam_assay.nam_type, "2D 세포시험", "공배양(Coculture)", "3D Spheroid", "Organoid", "Organ-on-chip / MPS", "Omics 기반 시험", "ADME / PK·TK 시험", "3D 간 Spheroid", "간 Organoid", "Liver-on-chip / MPS"]))
            nam_type = sb(n1, "NAM 유형", "NAM Type", nam_types, current.nam_assay.nam_type, "nam_type")
            origin_options = ["사람 유래", "사람·동물 혼합", "동물 유래", "불명확"]
            system_origin = sb(n2, "시험계 기원", "Test-System Origin", origin_options, current.nam_assay.system_origin, "nam_origin")
            nam_result_options = ["정량 노출자료", "경계", "시험 무효"] if profile and profile.is_exposure_only else ["음성", "양성", "경계", "시험 무효"]
            nam_result = sb(n3, "NAM 결과", "NAM Result", nam_result_options, current.nam_assay.result, "nam_result")
            nam_assessed_endpoint = sb(st, "NAM이 실제 평가한 Endpoint", "Endpoint actually assessed by the NAM", endpoint_options,
                                       current.nam_assay.assessed_endpoint, "nam_assessed_endpoint")
            cell_values = list(dict.fromkeys([*(profile.cells if profile else ()), *current.nam_assay.cell_types]))
            cell_types = translated_choice(st.multiselect, L("포함 세포", "Included Cell Types"), cell_values, default=current.nam_assay.cell_types, format_func=lambda value, lang=language(): value_label(value, lang), key=f"{prefix}_nam_cells")
            n4, n5, n6 = st.columns(3)
            metabolic_options = ["충분히 확인", "부분 확인", "확인되지 않음"]
            metabolic = sb(n4, "대사능", "Metabolic Competence", metabolic_options, current.nam_assay.metabolic_competence, "nam_metabolic")
            immune_options = ["충분", "부분적", "미포함 / 불명확"]
            immune = sb(n5, "면역반응 재현성", "Immune Competence", immune_options, current.nam_assay.immune_competence, "nam_immune")
            nam_exposure_options = ["단회/급성 노출", "반복노출", "지속노출"]
            nam_exposure = sb(n6, "NAM 노출설계", "NAM Exposure Design", nam_exposure_options, current.nam_assay.exposure_design, "nam_exposure")
            n7, n8 = st.columns(2)
            control_options = ["유효", "실패", "없음 / 불명확"]
            positive_control = sb(n7, "양성대조군", "Positive Control", control_options, current.nam_assay.positive_control, "nam_positive")
            negative_control = sb(n8, "음성대조군", "Negative Control", control_options, current.nam_assay.negative_control, "nam_negative")
            n9, n10 = st.columns(2)
            carrier_options = ["포함", "미포함", "해당 없음"]
            carrier_control = sb(n9, "Carrier-only", "Carrier-Only Control", carrier_options, current.nam_assay.carrier_only_control, "nam_carrier_control")
            active_control = sb(n10, "Active-only", "Active-Only Control", carrier_options, current.nam_assay.active_only_control, "nam_active_control")
            n11, n12 = st.columns(2)
            protocol_options = ["완결", "부분적", "불충분"]
            protocol = sb(n11, "프로토콜 완결성", "Protocol Completeness", protocol_options, current.nam_assay.protocol_completeness, "nam_protocol")
            measured_options = ["측정됨", "부분 측정", "측정 안 됨"]
            measured = sb(n12, "Free/세포내 노출", "Free / Intracellular Exposure", measured_options, current.nam_assay.measured_exposure, "nam_measured")
            n13, n14 = st.columns(2)
            qivive_options = ["수행됨", "초기 연결", "없음"]
            qivive = sb(n13, "QIVIVE/PBPK", "QIVIVE / PBPK", qivive_options, current.nam_assay.qivive_pbpk, "nam_qivive")
            repro_options = ["Donor/lot/반복 재현성 확인", "일부 확인", "확인되지 않음"]
            reproducibility = sb(n14, "재현성", "Reproducibility", repro_options, current.nam_assay.reproducibility, "nam_repro")
            nominal_exposure = st.text_input(L("명목 농도", "Nominal Concentration"), value=current.nam_assay.nominal_exposure, key=f"{prefix}_nam_nominal")
            endpoint_values = list(dict.fromkeys([*(profile.readouts if profile else ()), *current.nam_assay.endpoints]))
            nam_endpoints = translated_choice(st.multiselect, "NAM Endpoint", endpoint_values, default=current.nam_assay.endpoints, format_func=lambda value, lang=language(): value_label(value, lang), key=f"{prefix}_nam_endpoints")

        with tabs[4]:
            render_section_band(
                L("독립 근거와 거버넌스", "Independent Evidence & Governance"),
                L("R4/R5와 같은 고영향 역할에는 독립 근거 흐름, 출처 추적성, Assertion 검토와 독성전문가 승인이 필요합니다.", "High-impact roles such as R4/R5 require independent evidence streams, source traceability, reviewed Assertions, and toxicology-expert approval."),
                "Human-in-the-loop",
            )
            e1, e2, e3 = st.columns(3)
            mechanistic = e1.checkbox(L("기전 기반 근거", "Mechanistic Evidence"), value=current.supporting_evidence.mechanistic_evidence, key=f"{prefix}_ev_mechanistic")
            class_evidence = e2.checkbox(L("동일계열·임상 Class 근거", "Class / Clinical Evidence"), value=current.supporting_evidence.class_or_clinical_evidence, key=f"{prefix}_ev_class")
            quantitative_bio = e3.checkbox(L("정량적 Biodistribution", "Quantitative Biodistribution"), value=current.supporting_evidence.quantitative_biodistribution, key=f"{prefix}_ev_bio")
            e4, e5, e6 = st.columns(3)
            pk_tk = e4.checkbox(L("PK/TK 및 노출-반응", "PK/TK and Exposure-Response"), value=current.supporting_evidence.pk_tk_evidence, key=f"{prefix}_ev_pktk")
            invivo = e5.checkbox(L("기존 in vivo 독성자료", "Existing In Vivo Toxicity Evidence"), value=current.supporting_evidence.existing_in_vivo_evidence, key=f"{prefix}_ev_invivo")
            human_evidence = e6.checkbox(L("사람·임상·사람 조직 근거", "Human / Clinical / Human-Tissue Evidence"), value=current.supporting_evidence.human_evidence, key=f"{prefix}_ev_human")
            g1, g2 = st.columns(2)
            traceable = g1.checkbox(L("근거 추적 가능", "Evidence Traceable"), value=current.supporting_evidence.evidence_traceable, key=f"{prefix}_gov_trace")
            assertions_reviewed = g2.checkbox(L("Assertion 검토 완료", "Assertions Reviewed"), value=current.supporting_evidence.assertions_reviewed, key=f"{prefix}_gov_assert")
            g3, g4 = st.columns(2)
            expert_reviewed = g3.checkbox(L("독성전문가 검토 완료", "Toxicology Expert Review Completed"), value=current.supporting_evidence.expert_reviewed, key=f"{prefix}_gov_expert")
            version_locked = g4.checkbox(L("버전 기록 완료", "Versions Recorded"), value=current.supporting_evidence.version_locked, key=f"{prefix}_gov_version")
            expert_note = st.text_area(L("전문가 검토 메모", "Expert Review Note"), value=current.supporting_evidence.expert_review_note, height=85, key=f"{prefix}_gov_expert_note")
            support_note = st.text_area(L("보조 근거 설명", "Supporting Evidence Note"), value=current.supporting_evidence.supporting_note, height=100, key=f"{prefix}_gov_support_note")

        submitted = st.form_submit_button(T("save_assessment_input"), type="primary", use_container_width=True)

    if not submitted:
        return None

    numeric_specs = [
        ("probability_percent", L("모델 출력값(%)", "Model Output (%)"), ai_probability, _optional_float),
        ("training_sample_size", L("학습표본 수", "Training Sample Size"), training_sample_size, _optional_int),
        ("positive_class_percent", L("독성 양성 비율(%)", "Positive Toxicity Class (%)"), positive_class_percent, _optional_float),
        ("sensitivity_percent", "Sensitivity (%)", sensitivity, _optional_float),
        ("specificity_percent", "Specificity (%)", specificity, _optional_float),
        ("false_negative_rate_percent", "False-negative rate (%)", fnr, _optional_float),
        ("false_positive_rate_percent", "False-positive rate (%)", fpr, _optional_float),
        ("ppv_percent", "PPV (%)", ppv, _optional_float),
        ("npv_percent", "NPV (%)", npv, _optional_float),
        ("balanced_accuracy_percent", "Balanced accuracy (%)", balanced_accuracy, _optional_float),
        ("auroc", "AUROC (0–1)", auroc, lambda value: _optional_number(value, 0.0, 1.0)),
        ("auprc", "AUPRC (0–1)", auprc, lambda value: _optional_number(value, 0.0, 1.0)),
        ("decision_threshold", L("Decision threshold", "Decision Threshold"), decision_threshold, _optional_number),
        ("brier_score", "Brier score", brier_score, lambda value: _optional_number(value, 0.0, 1.0)),
        ("calibration_slope", "Calibration slope", calibration_slope, _optional_number),
        ("calibration_intercept", "Calibration intercept", calibration_intercept, _optional_number),
        ("nearest_neighbor_similarity_percent", L("가장 가까운 유사체 유사도(%)", "Nearest-Neighbor Similarity (%)"), nearest_neighbor_similarity, _optional_float),
    ]
    numeric_values = {}
    numeric_errors = []
    for name, label, value, parser in numeric_specs:
        try:
            numeric_values[name] = parser(value)
        except ValueError as exc:
            numeric_errors.append(f"{label}: {exc}")
    if numeric_errors:
        st.error(L("입력값을 저장하지 않았습니다. 다음 항목을 확인하십시오.", "Inputs were not saved. Correct the following fields."))
        for error in numeric_errors:
            st.error(error)
        return None

    return AssessmentInput(
        context_of_use=ContextOfUse(
            objective=objective,
            question_of_interest=question,
            development_stage=development_stage,
            target_endpoint=target_endpoint,
            intended_evidence_role=intended_role,
            jurisdiction=jurisdiction,
            model_influence=model_influence,
            decision_consequence=decision_consequence,
            decision_owner=decision_owner,
        ),
        product=ProductContext(
            product_name=product_name,
            modality=modality,
            indication=indication,
            active_substance=active_substance,
            target_mechanism=target_mechanism,
            carrier_formulation=carrier_formulation,
            route=route,
            planned_dose=planned_dose,
            exposure_pattern=exposure_pattern,
            frequency=frequency,
            treatment_duration=treatment_duration,
            target_organs=target_organs,
            human_cmax=human_cmax,
            human_auc=human_auc,
            distribution_status=distribution_status,
            test_article_representativeness=representativeness,
        ),
        ai_model=AIModelCard(
            use_ai=use_ai,
            model_name=model_name,
            model_version=model_version,
            model_type=model_type,
            endpoint=ai_endpoint,
            result=ai_result,
            probability_type=probability_type,
            endpoint_definition=endpoint_definition,
            reference_standard=reference_standard,
            label_quality=label_quality,
            missing_label_policy=missing_label_policy,
            time_window_defined=time_window_defined,
            severity_threshold_defined=severity_threshold_defined,
            dataset_source=dataset_source,
            dataset_version=dataset_version,
            split_strategy=split_strategy,
            test_set_independence=test_set_independence,
            leakage_assessment=leakage_assessment,
            duplicate_assessment=duplicate_assessment,
            external_validation=external_validation,
            external_validation_representativeness=external_validation_representativeness,
            performance_confidence_intervals=performance_confidence_intervals,
            calibration_status=calibration,
            domain_modalities=domain_modalities,
            domain_status=domain_status,
            ood_detection=ood_detection,
            prediction_interval=prediction_interval,
            prediction_uncertainty=prediction_uncertainty,
            input_quality_verified=input_quality_verified,
            explainability_status=explainability_status,
            biological_plausibility=biological_plausibility,
            source=ai_source,
            known_limitations=known_limitations,
            code_commit=code_commit,
            software_environment=software_environment,
            training_data_hash=training_data_hash,
            last_validation_date=last_validation_date,
            drift_monitoring=drift_monitoring,
            change_control=change_control,
            lifecycle_plan=lifecycle_plan,
            **numeric_values,
        ),
        nam_assay=NAMAssayCard(
            use_nam=use_nam,
            assessed_endpoint=nam_assessed_endpoint,
            nam_type=nam_type,
            system_origin=system_origin,
            result=nam_result,
            cell_types=cell_types,
            metabolic_competence=metabolic,
            immune_competence=immune,
            exposure_design=nam_exposure,
            positive_control=positive_control,
            negative_control=negative_control,
            carrier_only_control=carrier_control,
            active_only_control=active_control,
            protocol_completeness=protocol,
            nominal_exposure=nominal_exposure,
            measured_exposure=measured,
            qivive_pbpk=qivive,
            reproducibility=reproducibility,
            endpoints=nam_endpoints,
        ),
        supporting_evidence=SupportingEvidence(
            mechanistic_evidence=mechanistic,
            class_or_clinical_evidence=class_evidence,
            quantitative_biodistribution=quantitative_bio,
            pk_tk_evidence=pk_tk,
            existing_in_vivo_evidence=invivo,
            human_evidence=human_evidence,
            evidence_traceable=traceable,
            assertions_reviewed=assertions_reviewed,
            expert_reviewed=expert_reviewed,
            version_locked=version_locked,
            expert_review_note=expert_note,
            supporting_note=support_note,
        ),
    )


def _render_assessment_readiness(p: ProjectBundle, current=None) -> None:
    readiness = build_assessment_readiness(p, current)
    missing = len(readiness["blocking_fields"])
    with st.expander(L(f"평가 준비상태 · 미확인 개발조건 {missing}개", f"Assessment preparation · {missing} missing development inputs"), expanded=False):
        st.caption(L("입력 준비상태, 원문 검토, 온톨로지 요건과 독성학적 판단은 서로 다릅니다. 빈칸을 채우는 것만으로 R등급이 올라가지 않습니다.",
                     "Input preparation, source review, ontology requirements and toxicological judgment are distinct. Filling fields does not raise an R role."))
        state_labels = {"missing_or_unknown": L("미확인·자료 요청", "Unknown; request records"),
                        "provided_unverified": L("입력됨·출처 검토 필요", "Provided; source review needed"),
                        "source_reviewed": L("현재 원문 검토에 연결됨", "Linked to current source review")}
        rows = [{L("항목", "Field"):f["label_en"] if language()=="en" else f["label_ko"],
                 L("상태", "State"):state_labels.get(f["status"],f["status"]),
                 L("필요 자료", "Required evidence"):f["required_evidence_en"] if language()=="en" else f["required_evidence_ko"],
                 L("입력 위치", "Input location"):f["input_location_en"] if language()=="en" else f["input_location_ko"]}
                for f in readiness["fields"]]
        st.dataframe(rows, hide_index=True, width="stretch")
        for group in readiness["groups"]:
            label = group["label_en"] if language()=="en" else group["label_ko"]
            detail = group["detail_en"] if language()=="en" else group["detail_ko"]
            group_labels = {"incomplete":"미충족", "provided_unverified":"입력됨·검토 필요", "available_for_review":"방법 확인·적합성 검토 필요",
                            "not_available":"방법 미확인", "reviewed":"검토 연결 확인", "review_needed":"검토 필요", "conforms":"형식 요건 충족",
                            "not_checked":"미검사", "not_reviewed":"전문가 미검토", "stored_result_requires_rerun":"재평가 필요"}
            state = group["status"] if language()=="en" else group_labels.get(group["status"],"확인 필요")
            st.caption(f"{label}: {state} · {detail}")
        if st.session_state.get(NAV_PAGE_KEY) != "assessment" and st.button(L("보완할 평가 입력 열기", "Open assessment inputs to complete"),key=f"readiness_open_{p.project_id}"):
            queue_navigation("assessment")
            st.rerun()


def page_assessment_input() -> None:
    render_page_header(
        L("04 · 구조화 평가", "04 · Structured assessment"),
        T("structured_input"),
        T("structured_input_caption"),
    )
    active = profile_for_endpoint(project().assessment_input.context_of_use.target_endpoint)
    domain_keys = list(PROFILE_BY_KEY)
    active_key = active.key if active else domain_keys[0]
    selected_key = translated_choice(st.selectbox,
        L("평가할 전임상 영역", "Nonclinical domain to assess"), domain_keys, index=domain_keys.index(active_key),
        format_func=lambda key, lang=language(): PROFILE_BY_KEY[key].en if lang == "en" else PROFILE_BY_KEY[key].ko,
        key=f"assessment_domain_{project().project_id}_{active_key}_{st.session_state.get('endpoint_navigation_revision', 0)}",
    )
    st.caption(L("영역별 입력·근거·결과를 따로 보관합니다. 변경한 입력을 저장한 뒤 영역을 전환하세요.",
                 "Inputs, evidence and results are kept separately for each domain. Save edited inputs before switching domains."))
    if selected_key != active_key:
        _open_endpoint_assessment(selected_key)
        st.rerun()
    render_current_domain(project().assessment_input, language())
    _render_assessment_readiness(project(), result())
    with st.expander(L("시험 반응 농도와 사람 유리 노출 비교", "Compare assay response concentration with unbound human exposure"), expanded=False):
        render_exposure_comparison_workbench(project(), language=language(), key="assessment_exposure_comparison")
    if project().compound_name:
        render_endpoint_data(build_toxicology_review(project()), active_key, language(), "assessment")
    render_context_references()
    if project().compound_name or lookup_state(project()):
        if st.checkbox(L("이 영역의 검색 자료·검토 수정 보기", "Show public references and review edits for this domain"), key=f"{project().project_id}_{active_key}_show_lookup"):
            _render_compound_lookup(active_key)
    render_structure_prediction_workbench(
        project(), language(),
        on_saved=(lambda saved: get_store().save(saved)) if os.environ.get("NORA_STRUCTURE_AUTOSAVE") == "1" else None,
    )
    render_validation_workbench(project(), active_key, language())
    updated = _assessment_form()
    if updated:
        updated.review_metadata = project().assessment_input.review_metadata
        project().assessment_input = updated
        project().touch()
        add_event("구조화 평가 입력 저장", updated.product.product_name or "후보 미입력")
        invalidate_result()
        st.success(T("assessment_saved"))
        st.rerun()
    _review_metadata_form(project())


def _score_card(label: str, value: Any) -> None:
    if isinstance(value, (float, int)):
        numeric = max(0.0, min(4.0, float(value)))
        percent = numeric / 4.0 * 100.0
        value_text = f"{numeric:.1f} / 4"
    else:
        percent = 50.0
        value_text = str(value)
    st.markdown(
        f'<div class="nora-score-card"><span>{safe_html(label)}</span><strong>{safe_html(value_text)}</strong>'
        f'<div class="nora-score-track"><i style="width:{percent:.1f}%"></i></div></div>',
        unsafe_allow_html=True,
    )


def _run_assessment() -> None:
    p = project()
    assessed = assess_project(p)
    st.session_state.assessment_result = assessed
    p.archive_last_result()
    p.last_result = assessed.to_dict()
    remember_endpoint_result(p, assessed)
    add_event("NTR 평가 실행", f"{assessed.evidence_role_code} - {assessed.evidence_role_name}")


def page_results() -> None:
    p = project()
    lang = language()
    render_page_header(
        L("05 · 자문 결과", "05 · Advisory assessment"),
        T("results_title"),
        T("results_caption"),
    )
    render_context_references()
    if p.compound_name or p.assessment_input.product.active_substance:
        with st.expander(L("고객 미팅용 비주얼·보고서", "Customer meeting visuals and report"), expanded=False):
            render_customer_case_workbench(p, language=lang, key="results_customer_case")
    _render_assessment_readiness(p, result())

    render_saved_structure_predictions(p, lang)
    validation_domain = profile_for_endpoint(p.assessment_input.context_of_use.target_endpoint)
    if validation_domain:
        render_saved_validation(p, validation_domain.key, lang)

    with st.expander(L("현재 근거와 사용범위의 전문가 검토", "Expert review of current evidence and scope"), expanded=False):
        st.caption(L("현재 제품·질문·근거에 대한 검토를 기록합니다. 자료가 바뀌면 다시 검토해야 합니다.",
                     "Record review of the current product, question and evidence. Changes require a new review."))
        with st.form(f"expert_review_{p.project_id}"):
            reviewer = st.text_input(L("전문가 검토자", "Expert reviewer"), value=p.assessment_input.review_metadata.expert_reviewer)
            scope = st.text_area(L("검토한 endpoint와 사용범위", "Reviewed endpoint and scope"), value=p.assessment_input.review_metadata.expert_review_scope)
            if st.form_submit_button(L("현재 자료에 대한 검토 기록", "Record review of current evidence")):
                try:
                    record_expert_review(p, reviewer, scope)
                except ValueError as exc:
                    st.error(str(exc))
                else:
                    invalidate_result()
                    st.success(L("검토기록을 저장했습니다. 평가를 실행하면 반영됩니다.", "Review recorded. Run the assessment to apply it."))

    if st.button(T("run_assessment"), type="primary", use_container_width=True, key=f"run_assessment_{p.project_id}"):
        _run_assessment()
        st.rerun()

    assessed = result()
    if not assessed:
        st.info(T("assessment_placeholder"))
        return

    localized = localize_result(assessed, p.assessment_input, lang)
    tone = role_tone(assessed.evidence_role)
    render_visual_result(p.assessment_input, assessed, lang)

    with st.expander(L("상세 수치·과학적 해석·권고", "Detailed metrics, interpretation and recommendations"), expanded=False):
        left, right = st.columns([1.18, 0.82], gap="large")
        with left:
            st.markdown(
                f"""
    <div class="nora-result-card {tone['class']}">
      <div class="nora-result-label">{safe_html(T('current_role'))}</div>
      <div class="nora-result-code">{safe_html(localized['evidence_role_code'])}</div>
      <div class="nora-result-name">{safe_html(localized['evidence_role_name'])}</div>
      <div class="nora-result-desc">{safe_html(localized['evidence_role_description'])}</div>
    </div>
    """,
                unsafe_allow_html=True,
            )
        with right:
            status_class = "low" if assessed.evidence_role <= 2 else "mid" if assessed.evidence_role == 3 else "high"
            st.markdown(
                f"""
    <div class="nora-recommendation-card">
      <h3>{safe_html(T('animal_recommendation'))}</h3>
      <div class="nora-advisory-status {status_class}">{safe_html(localized['animal_use_status'])}</div>
      <p>{safe_html(localized['animal_use_description'])}</p>
      <div class="nora-mini-metrics">
        <div class="nora-mini-metric"><span>{safe_html(T('model_risk'))}</span><strong>{safe_html(localized['model_risk'])}</strong></div>
        <div class="nora-mini-metric"><span>{safe_html(T('residual_uncertainty'))}</span><strong>{safe_html(localized['residual_uncertainty'])}</strong></div>
        <div class="nora-mini-metric"><span>{safe_html(T('independent_streams'))}</span><strong>{safe_html(localized['evidence_stream_count'])}</strong></div>
      </div>
    </div>
    """,
                unsafe_allow_html=True,
            )

        st.markdown(
            f'<div class="nora-compact-note"><strong>{safe_html(L("해석 원칙", "Interpretation principle"))}</strong><br>'
            f'{safe_html(L("Evidence Role은 근거의 사용 가능 범위이며 제품 안전성 등급이 아닙니다. 양성 독성신호가 신뢰할 수 있을수록 Evidence Role이 높을 수도 있습니다.", "Evidence Role describes the usable scope of evidence, not product safety. A credible positive toxicity signal may still have a high Evidence Role."))}</div>',
            unsafe_allow_html=True,
        )

        render_kpi_strip(
            [
                {
                    "label": L("근거 신뢰도", "Evidence Confidence"),
                    "value": localized["evidence_confidence"],
                    "sub": L("근거 전체의 품질·적용성", "Overall evidence quality and applicability"),
                    "accent": "accent-teal",
                },
                {
                    "label": L("개별 AI 예측 신뢰성", "Prediction Reliability"),
                    "value": localized["prediction_reliability"],
                    "sub": L("현재 후보에 대한 예측 수준", "Reliability for this candidate"),
                    "accent": "accent-blue",
                },
                {
                    "label": L("독성 신호 방향", "Toxicity Direction"),
                    "value": localized["toxicity_direction"],
                    "sub": L("음성·양성·상충·미정", "Negative, positive, conflicting, or unknown"),
                    "accent": "accent-amber" if assessed.toxicity_direction in {"일관된 양성 신호", "양성 신호", "상충 신호"} else "accent-blue",
                },
                {
                    "label": L("개발 우려", "Development Concern"),
                    "value": localized["development_concern"],
                    "sub": L("근거가 보여주는 개발위험", "Development risk indicated by the evidence"),
                    "accent": "accent-amber",
                },
            ],
            role=assessed.evidence_role,
        )

        if p.assessment_input.ai_model.use_ai:
            render_section_band(
                L("AI 독성 신뢰성 프로파일", "AI Toxicity Credibility Profile"),
                L(
                    "평균 성능과 개별 후보 예측을 분리합니다. 낮은 p-value나 높은 accuracy만으로는 높은 신뢰성을 부여하지 않습니다.",
                    "Separate model-level performance from candidate-level prediction reliability. A low p-value or high accuracy alone does not establish high credibility.",
                ),
                L("6개 AI 전용 축", "6 AI-specific dimensions"),
            )
            ai_columns = st.columns(3)
            for index, (label, value) in enumerate(localized["ai_credibility_profile"].items()):
                with ai_columns[index % 3]:
                    _score_card(label, value)
            st.markdown(
                f'<div class="nora-compact-note"><strong>{safe_html(L("AI 검증 경계", "AI assurance boundary"))}</strong><br>'
                f'{safe_html(L("Data leakage, 부적절한 ground truth, out-of-domain, 미보정 확률 또는 높은 prediction uncertainty는 다른 평균점수로 상쇄되지 않습니다.", "Data leakage, inadequate ground truth, out-of-domain use, uncalibrated probabilities, or high prediction uncertainty cannot be offset by other average scores."))}</div>',
                unsafe_allow_html=True,
            )

        render_section_band(
            T("assessment_dimensions"),
            L("각 축을 따로 읽고, 평균점수보다 Hard Gate와 잔여 불확실성을 우선 확인하십시오.", "Read each dimension separately; Hard Gates and residual uncertainty take priority over averages."),
            "0–4",
        )
        ai_profile_labels = set(localized["ai_credibility_profile"].keys())
        score_items = [(label, value) for label, value in localized["scores"].items() if label not in ai_profile_labels]
        columns = st.columns(3)
        for index, (label, value) in enumerate(score_items):
            with columns[index % 3]:
                _score_card(label, value)

        render_section_band(
            T("explainable_advisory"),
            L("자동점수를 문장으로 다시 확인하여 무엇이 관찰됐고 왜 중요한지 구분합니다.", "Translate the rule output back into evidence statements so the observed facts and their implications remain distinct."),
            L("4단 자문", "4-part advisory"),
        )
        advisory_cards = [
            render_advisory_card(T("observation"), T("observation"), L("입력자료에서 직접 확인된 내용", "Directly supported by the entered evidence"), localized["observations"]),
            render_advisory_card(T("interpretation"), T("interpretation"), L("근거가 의미하는 범위와 한계", "What the evidence supports—and what it does not"), localized["interpretations"]),
            render_advisory_card(T("development_relevance"), T("development_relevance"), L("현재 개발결정에 미치는 영향", "Impact on the current development decision"), localized["development_relevance"]),
            render_advisory_card(T("recommendations"), T("recommendations"), L("가장 방어 가능한 다음 단계", "Most defensible next steps"), localized["recommendations"]),
        ]
        st.markdown(f'<div class="nora-advisory-grid">{"".join(advisory_cards)}</div>', unsafe_allow_html=True)

    with st.expander(L("온톨로지 검증과 역할 판정 근거", "Ontology validation and role decision trace"), expanded=assessed.evidence_role == 0):
        validation = assessed.ontology_validation
        if validation.get("conforms"):
            st.success(L("근거 연결과 검토 구조 검증 통과", "Evidence linkage and review structure checks passed"))
        else:
            st.warning(L("필수 연결·검토 정보가 부족합니다. 아래 항목을 보완하십시오.", "Complete the required links and review metadata listed below."))
        st.caption(L(f"자료상한 R{assessed.candidate_role} · 최종 {assessed.evidence_role_code} · {assessed.conclusion_state}",
                     f"Evidence ceiling R{assessed.candidate_role} · Assigned {assessed.evidence_role_code} · {assessed.conclusion_state}"))
        if validation.get("issues"):
            st.dataframe(pd.DataFrame(validation["issues"]), hide_index=True, use_container_width=True)
        if assessed.rule_trace:
            st.dataframe(pd.DataFrame(assessed.rule_trace), hide_index=True, use_container_width=True)
        missing = assessed.audit.get("missing_source_fields", [])
        if missing:
            st.caption(L("R4/R5 판단에 원문 연결이 필요한 입력", "Inputs requiring source support for R4/R5"))
            st.write(", ".join(missing))

    tabs = st.tabs(["Hard Gates", T("data_gap"), T("evidence_ledger"), T("audit_trail")])
    with tabs[0]:
        for gate in localized["gates"]:
            css = "gate-pass" if gate["status"] in {"통과", "Pass"} else "gate-cond" if gate["status"] in {"조건부", "Conditional"} else "gate-fail"
            with st.container(border=True):
                st.markdown(
                    f"<div class='{css}' style='padding:.25rem .25rem .25rem .85rem'><strong>{gate['gate']} · {gate['status']}</strong><br>{gate['rationale']}<br><span class='small-muted'>{T('impact')}: {gate['effect']}</span></div>",
                    unsafe_allow_html=True,
                )
    with tabs[1]:
        if localized["data_gaps"]:
            top_gaps = localized["data_gaps"][:4]
            gap_cards = [
                render_advisory_card(
                    f"{item['code']} · {item['criticality']}",
                    item["title"],
                    item["description"],
                    [f"{T('impact')}: {item['effect']}", item["recommendation"]],
                )
                for item in top_gaps
            ]
            st.markdown(f'<div class="nora-advisory-grid">{"".join(gap_cards)}</div>', unsafe_allow_html=True)
            if lang == "ko":
                columns_map = {"code": "Gap Code", "title": "제목", "description": "설명", "criticality": "중요도", "rule_id": "Rule ID", "effect": "판정 영향", "recommendation": "권고"}
            else:
                columns_map = {"code": "Gap Code", "title": "Title", "description": "Description", "criticality": "Criticality", "rule_id": "Rule ID", "effect": "Decision Impact", "recommendation": "Recommendation"}
            gap_frame = pd.DataFrame(localized["data_gaps"]).rename(columns=columns_map)
            with st.expander(L("전체 Data Gap 표", "Full Data Gap Table"), expanded=len(localized["data_gaps"]) <= 4):
                st.dataframe(gap_frame, hide_index=True, use_container_width=True, height=min(520, 95 + 38 * len(gap_frame)))
        else:
            st.success(T("no_major_gaps"))
    with tabs[2]:
        accepted = [item for item in p.assertions if item.review_status in {"승인", "수정"}]
        if accepted:
            raw_rows = assertion_table_rows(accepted)
            ledger_rows = [localize_assertion_row(row, assertion, lang) for row, assertion in zip(raw_rows, accepted)]
            st.dataframe(pd.DataFrame(ledger_rows), hide_index=True, use_container_width=True, height=min(560, 95 + 38 * len(ledger_rows)))
        else:
            st.info(T("no_accepted_assertions"))
    with tabs[3]:
        audit_rows = [event.to_dict() for event in reversed(p.audit_events)]
        if lang == "en":
            for row in audit_rows:
                row["action"] = audit_action_label(row.get("action", ""), lang)
                row["detail"] = audit_detail_label(row.get("detail", ""), lang)
                row["actor"] = audit_detail_label(row.get("actor", ""), lang)
        audit_frame = pd.DataFrame(audit_rows)
        if lang == "en" and not audit_frame.empty:
            audit_frame = audit_frame.rename(columns={"timestamp_utc": "Timestamp (UTC)", "action": "Action", "detail": "Detail", "actor": "Actor"})
        st.dataframe(audit_frame, hide_index=True, use_container_width=True, height=min(420, 95 + 38 * len(audit_frame)))
        with st.expander(L("기계 판독형 Audit JSON", "Machine-Readable Audit JSON"), expanded=False):
            st.json(localized["audit"])

    accepted = [item for item in p.assertions if item.review_status in {"승인", "수정"}]
    markdown = build_markdown_report(p.assessment_input, assessed, accepted, p.documents, _display_title(p), language=lang)
    jsonld = build_jsonld(p.assessment_input, assessed, p.assertions, p.documents, p.project_id, p.project_name)
    turtle = build_turtle(p.assessment_input, assessed, p.assertions, p.documents, p.project_id, p.project_name)
    try:
        pdf = build_pdf_report(p.assessment_input, assessed, accepted, p.documents, _display_title(p), language=lang)
        pdf_error = None
    except Exception as exc:
        pdf = b""
        pdf_error = str(exc)

    language_suffix = "EN" if lang == "en" else "KO"
    with st.expander(T("downloads"), expanded=False):
        st.caption(L("고객·전문가 공유용 보고서와 온톨로지 교환파일을 내려받습니다.", "Download reviewer-facing reports and ontology exchange files."))
        d1, d2, d3 = st.columns(3)
        d1.download_button(T("advisory_md"), markdown.encode("utf-8"), file_name=f"{_display_title(p)}_NTR_Report_{language_suffix}.md", mime="text/markdown", use_container_width=True)
        d2.download_button("Ontology JSON-LD", json.dumps(jsonld, ensure_ascii=False, indent=2).encode("utf-8"), file_name=f"{p.project_name}_NTR.jsonld", mime="application/ld+json", use_container_width=True)
        d3.download_button("Ontology Turtle", turtle.encode("utf-8"), file_name=f"{p.project_name}_NTR.ttl", mime="text/turtle", use_container_width=True)
        st.download_button("SHACL Validation JSON", json.dumps(assessed.ontology_validation, ensure_ascii=False, indent=2).encode("utf-8"),
                           file_name=f"{p.project_name}_SHACL.json", mime="application/json", use_container_width=True)
        d4, d5, d6 = st.columns(3)
        d4.download_button(T("gap_csv"), build_gap_csv(assessed, p.assessment_input, language=lang), file_name=f"{_display_title(p)}_Data_Gaps_{language_suffix}.csv", mime="text/csv", use_container_width=True)
        d5.download_button(T("project_json"), project_json_bytes(p), file_name=f"{p.project_name}.nora.json", mime="application/json", use_container_width=True)
        d6.download_button(T("advisory_pdf"), pdf, file_name=f"{_display_title(p)}_NTR_Report_{language_suffix}.pdf", mime="application/pdf", use_container_width=True, disabled=not bool(pdf))
        if pdf_error:
            st.warning(T("pdf_disabled", error=pdf_error))

def page_rules() -> None:
    lang = language()
    render_page_header(
        L("06 · 의사결정 논리", "06 · Decision logic"),
        T("rules_title"),
        T("rules_caption"),
    )
    render_guideline_library()
    render_section_band(
        L("온톨로지와 규칙의 역할을 분리합니다", "Separate ontology, validation, and decision roles"),
        L(
            "OWL/RDF는 의미관계를 표현하고, SHACL은 필요한 구조와 추적성을 확인하며, Rule Engine은 Data Gap과 Evidence Role을 계산합니다.",
            "OWL/RDF represents semantic relationships, SHACL checks required structure and traceability, and the Rule Engine calculates Data Gaps and Evidence Roles.",
        ),
        "TG-PTO-ET",
    )
    logic_tags = [
        "Product & Exposure", "Toxicity Question", "Context of Use", "Credibility", "Applicability",
        "Human Relevance", "Exposure Translation", "Concordance", "Uncertainty", "Evidence Role", "3Rs Recommendation",
    ]
    tag_html = "".join(f'<span class="nora-tag">{safe_html(item)}</span>' for item in logic_tags)
    st.markdown(f'<div class="nora-tag-row" style="margin:.2rem 0 1rem">{tag_html}</div>', unsafe_allow_html=True)

    with RULE_CATALOG_PATH.open("r", encoding="utf-8") as stream:
        rules = json.load(stream)
    if AI_RULE_CATALOG_PATH.exists():
        with AI_RULE_CATALOG_PATH.open("r", encoding="utf-8") as stream:
            rules.extend(json.load(stream))
    render_section_band(
        T("rule_catalog"),
        L("Rule ID, 발동조건, 결론과 최대 Evidence Role을 검색·필터링할 수 있습니다.", "Search and filter Rule IDs, conditions, conclusions, and maximum Evidence Roles."),
        T("items_count", count=len(rules)),
    )
    f1, f2 = st.columns([2, 1])
    search = f1.text_input(L("규칙 검색", "Search Rules"), placeholder=L("Rule ID, 이름, 조건, 결론", "Rule ID, name, condition, or conclusion"), key="rule_search")
    role_options = ["__all__"] + sorted({item.get("maximum_role", "") for item in rules if item.get("maximum_role")})
    selected_role = translated_choice(f2.selectbox,
        L("최대 Evidence Role", "Maximum Evidence Role"),
        role_options,
        format_func=lambda value, all_label=L("전체", "All"): all_label if value == "__all__" else value,
        key="rule_role",
    )
    filtered_rules = []
    for item in rules:
        if selected_role != "__all__" and item.get("maximum_role") != selected_role:
            continue
        if search:
            haystack = " ".join(str(item.get(key, "")) for key in ["rule_id", "name_ko", "name_en", "condition", "condition_en", "conclusion", "conclusion_en"]).lower()
            if search.lower() not in haystack:
                continue
        filtered_rules.append(item)

    if lang == "en":
        display_rules = [
            {
                "Rule ID": item.get("rule_id"),
                "Name": item.get("name_en", item.get("name_ko")),
                "Condition": item.get("condition_en", item.get("condition")),
                "Conclusion": item.get("conclusion_en", item.get("conclusion")),
                "Maximum Role": item.get("maximum_role"),
            }
            for item in filtered_rules
        ]
    else:
        display_rules = [
            {
                "Rule ID": item.get("rule_id"),
                "이름": item.get("name_ko"),
                "조건": item.get("condition"),
                "결론": item.get("conclusion"),
                "최대 Role": item.get("maximum_role"),
            }
            for item in filtered_rules
        ]
    st.dataframe(pd.DataFrame(display_rules), hide_index=True, use_container_width=True, height=min(560, 95 + 42 * len(display_rules)))

    core_text = ONTOLOGY_CORE_PATH.read_text(encoding="utf-8")
    shape_text = ONTOLOGY_SHAPES_PATH.read_text(encoding="utf-8")
    with st.expander(L("OWL/RDF Core 보기", "View OWL/RDF Core"), expanded=False):
        st.code(core_text, language="turtle", line_numbers=True)
        st.download_button("TG-PTO-ET Core TTL", core_text.encode("utf-8"), file_name="tg_pto_et_core.ttl", mime="text/turtle")
    with st.expander(L("SHACL Shapes 보기", "View SHACL Shapes"), expanded=False):
        st.code(shape_text, language="turtle", line_numbers=True)
        st.download_button("TG-PTO-ET SHACL TTL", shape_text.encode("utf-8"), file_name="tg_pto_et_shapes.ttl", mime="text/turtle")
    for filename, label in [("tg_ntr_extension.ttl", "NTR OWL/RDF"), ("vocab.ttl", "NTR SKOS"), ("shapes.ttl", "NTR SHACL")]:
        path = NTR_ONTOLOGY_PATH / filename
        if path.exists():
            with st.expander(label, expanded=False):
                content = path.read_text(encoding="utf-8")
                st.code(content, language="turtle")
                st.download_button(label + " TTL", content, file_name=filename, mime="text/turtle")

    constraints = (
        [
            ("Model Accuracy", "높은 모델 정확도 ≠ 현재 후보에 대한 높은 적용성"),
            ("Negative AI", "음성 AI 예측 ≠ 독성 부재"),
            ("Negative NAM", "음성 NAM 결과 ≠ Reliable Negative"),
            ("Applicability", "Out-of-domain 예측 ≠ 신뢰 가능한 근거"),
            ("Exposure", "명목농도 ≠ 표적부위 노출"),
            ("Weight of Evidence", "하나의 근거 흐름 ≠ Weight of Evidence"),
            ("Replacement", "특정 endpoint 대체 ≠ 전체 독성패키지 대체"),
            ("Missing Evidence", "자료 없음 ≠ 음성 근거"),
        ]
        if lang == "ko"
        else [
            ("Model Accuracy", "High model accuracy ≠ high applicability to the current candidate"),
            ("Negative AI", "Negative AI prediction ≠ absence of toxicity"),
            ("Negative NAM", "Negative NAM result ≠ Reliable Negative"),
            ("Applicability", "Out-of-domain prediction ≠ reliable evidence"),
            ("Exposure", "Nominal concentration ≠ target-site exposure"),
            ("Weight of Evidence", "One evidence stream ≠ weight of evidence"),
            ("Replacement", "Replacement of one endpoint ≠ replacement of the entire toxicology package"),
            ("Missing Evidence", "Missing evidence ≠ negative evidence"),
        ]
    )
    render_section_band(T("top_constraints"), L("모든 평가와 자문에 우선 적용되는 논리제약입니다.", "These constraints take priority across all assessments and advisory outputs."), "8")
    cards = [render_advisory_card(code, title, "") for code, title in constraints]
    st.markdown(f'<div class="nora-advisory-grid">{"".join(cards)}</div>', unsafe_allow_html=True)



def _manual_assertion_form(p: ProjectBundle) -> None:
    if not p.documents:
        return
    with st.expander(L("원문에서 근거 직접 추가", "Add a claim from its source"), expanded=False):
        profile = profile_for_endpoint(p.assessment_input.context_of_use.target_endpoint)
        prefix = f"{p.project_id}_{profile.key if profile else 'unknown'}"
        documents = {d.document_id: d for d in p.documents if d.segments}
        if not documents:
            return
        document_id = st.selectbox(L("근거 문서", "Evidence document"), list(documents),
                                   format_func=lambda key: documents[key].name, key=f"manual_doc_{prefix}")
        document = documents[document_id]
        segment_index = st.selectbox(L("원문 위치", "Source location"), list(range(len(document.segments))),
                                    format_func=lambda i: document.segments[i].location, key=f"manual_seg_{prefix}_{document_id}")
        segment = document.segments[segment_index]
        st.text(segment.text[:4000])
        field_paths = []
        for section in ("context_of_use", "product", "ai_model", "nam_assay", "supporting_evidence", "review_metadata"):
            for item in fields(getattr(p.assessment_input, section)):
                if item.name.startswith("expert_") or item.name == "independence_groups":
                    continue
                field_paths.append(f"{section}.{item.name}")
        path = translated_choice(st.selectbox, L("적용할 평가 항목", "Assessment field"), field_paths,
                            format_func=lambda value, lang=language(): ("Required conditions for this domain" if lang == "en" else "이 영역의 필수 조건") if value == "review_metadata.endpoint_criteria" else value,
                            key=f"manual_path_{prefix}_{document_id}_{segment_index}")
        with st.form(f"manual_claim_{prefix}_{document_id}_{segment_index}_{path}"):
            if path == "review_metadata.endpoint_criteria":
                criteria = {item.key: item for item in profile.criteria} if profile else {}
                confirmed = translated_choice(st.multiselect, L("원문이 뒷받침하는 조건", "Conditions supported by this source"), list(criteria),
                                           key=f"manual_criteria_{prefix}_{document_id}_{segment_index}",
                                           format_func=lambda key, lang=language(): (criteria[key].label_en if lang == "en" else criteria[key].label_ko))
                value = " | ".join(confirmed)
                value_type = "list"
            else:
                value = st.text_input(L("원문에서 확인한 값", "Value supported by the source"))
                value_type = st.selectbox(L("값 형식", "Value type"), ["str", "list", "bool", "float", "int"])
            excerpt = st.text_area(L("정확한 원문 발췌", "Exact source excerpt"))
            if st.form_submit_button(L("검토할 주장 추가", "Add claim for review")):
                normalized = lambda text: " ".join(text.split())
                if not value.strip() or not excerpt.strip() or normalized(excerpt) not in normalized(segment.text):
                    st.error(L("값과 원문에 실제로 존재하는 발췌를 입력하십시오.", "Enter a value and an excerpt present in the selected source."))
                elif value_type == "bool" and value.strip().lower() not in {"true", "false"}:
                    st.error(L("bool 값은 true 또는 false로 입력하십시오.", "Use true or false for a bool value."))
                else:
                    p.assertions.append(EvidenceAssertion(
                        assertion_id=f"AST-{uuid.uuid4().hex[:12]}", category="직접 입력", field_path=path,
                        label_ko=path, proposed_value=value.strip(), value_type=value_type,
                        source_document_id=document_id, source_document_name=document.name,
                        source_location=segment.location, source_excerpt=excerpt.strip(), confidence=1.0,
                    ))
                    add_event("원문 주장 직접 추가", path)
                    invalidate_result()
                    st.rerun()


def _review_metadata_form(p: ProjectBundle) -> None:
    metadata = p.assessment_input.review_metadata
    profile = profile_for_endpoint(p.assessment_input.context_of_use.target_endpoint)
    prefix = f"{p.project_id}_{profile.key if profile else 'unknown'}"
    with st.expander(L("영역 필수조건·시험 식별·근거 독립성", "Domain conditions, study identity and evidence independence"), expanded=False):
        st.caption(L("같은 원자료를 사용한 문서는 같은 집단 ID를 지정하십시오. 문서 수를 독립 근거 수로 계산하지 않습니다.",
                     "Assign the same group ID to documents using the same original data. Document counts do not establish independence."))
        with st.form(f"review_metadata_{prefix}"):
            values = {}
            text_fields = [
                ("sponsor_name", "업체·의뢰기관", "Sponsor"),
                ("product_version", "제품·제형 버전", "Product/formulation version"),
                ("test_article_batch", "시험물질 배치", "Test article batch"),
                ("population", "대상 집단", "Target population"),
                ("nam_method_id", "NAM 시험법 식별자", "NAM method identifier"),
                ("nam_method_version", "NAM 시험법 버전", "NAM method version"),
                ("nam_protocol_id", "시험계획서 식별자", "Protocol identifier"),
                ("nam_protocol_version", "시험계획서 버전", "Protocol version"),
                ("nam_exposure_duration", "NAM 실제 노출 기간", "Actual NAM exposure duration"),
                ("nam_exposure_schedule", "NAM 실제 노출 일정", "Actual NAM exposure schedule"),
                ("nam_exposure_route", "NAM 노출 방식", "NAM exposure route"),
                ("replacement_target", "대체를 검토할 특정 시험·endpoint", "Specific study/endpoint proposed for replacement"),
            ]
            cols = st.columns(2)
            for index, (field, ko, en) in enumerate(text_fields):
                values[field] = cols[index % 2].text_input(L(ko, en), value=getattr(metadata, field))
            values["narrow_cou"] = st.checkbox(L("대체 범위와 COU가 좁게 정의됨", "Replacement scope and COU are narrowly defined"), value=metadata.narrow_cou)
            values["nam_external_validation"] = st.checkbox(L("NAM 외부검증 근거 확인", "NAM external-validation evidence reviewed"), value=metadata.nam_external_validation)
            if profile and profile.is_exposure_only:
                st.caption(L("PK/TK는 정량 노출 검증 조건을 사용하며 독성 위음성 특성 조건은 적용하지 않습니다.",
                             "PK/TK uses quantitative exposure-validation conditions; toxicity false-negative criteria do not apply."))
            else:
                values["nam_false_negative_characterized"] = st.checkbox(L("해당 COU의 NAM 위음성 특성 확인", "NAM false-negative characteristics reviewed for this COU"), value=metadata.nam_false_negative_characterized)
            criteria = {item.key: item for item in profile.criteria} if profile else {}
            if criteria:
                st.caption(L("이 영역의 필수 조건은 원문으로 확인한 항목만 선택하십시오. 선택 후에도 근거 검토에서 출처 연결과 승인 기록이 필요합니다.",
                             "Select only domain conditions verified in the source. Source links and approval records in Evidence review are still required."))
                values["endpoint_criteria"] = translated_choice(st.multiselect,
                    L("원문 검토로 확인한 필수 조건", "Required conditions verified from source review"), list(criteria),
                    default=[key for key in metadata.endpoint_criteria if key in criteria],
                    format_func=lambda key, lang=language(): f"R{criteria[key].required_role} · " + (criteria[key].label_en if lang == "en" else criteria[key].label_ko),
                    key=f"endpoint_criteria_{prefix}_{'|'.join(sorted(metadata.endpoint_criteria))}",
                )
            groups = {}
            for document in p.documents:
                groups[document.document_id] = st.text_input(
                    L("원자료 집단", "Original-data group") + f" · {document.name}",
                    value=metadata.independence_groups.get(document.document_id, ""),
                    key=f"group_{prefix}_{document.document_id}",
                )
            if st.form_submit_button(L("식별·범위 정보 저장", "Save identity and scope")):
                values["independence_groups"] = {key: value.strip() for key, value in groups.items() if value.strip()}
                p.assessment_input.review_metadata = replace(metadata, **values)
                p.touch()
                add_event("제품·시험 식별과 독립성 저장", metadata.product_version)
                invalidate_result()
                st.success(L("정보를 저장했습니다.", "Information saved."))
                st.rerun()


_NTR_ACCESS = enforce_workspace_access(Path(os.environ.get("NORA_DATA_DIR", APP_ROOT / ".nora_data")), language=language())
begin_language_render(language())
header()
page = sidebar()
if page != "overview" and st.session_state.get("ntr_workspace_view", "project") != "project":
    close_auxiliary_view(st.session_state)
if page != "overview":
    status_strip()
    pipeline(page)

if page == "overview":
    page_project_overview()
elif page == "consulting":
    page_consulting_studio()
elif page == "documents":
    page_documents()
elif page == "assertions":
    page_assertion_review()
elif page == "assessment":
    page_assessment_input()
elif page == "results":
    page_results()
elif page == "rules":
    page_rules()


# --- Regulatory-status notice ---
try:
    _nora_lang = language()
    if _nora_lang == "en":
        _notice = (
            "Regulatory-status notice: R0–R5 Evidence Roles and ET-R001–ET-R015 role caps "
            "are NTR's conservative internal decision-support policies. They are not regulatory "
            "classifications, agency approvals, animal-test waivers, or guarantees of regulatory acceptance. "
            "Check each reference for its document status, scope and source-review level."
        )
    else:
        _notice = (
            "규제 상태 고지: R0–R5 Evidence Role과 ET-R001–ET-R015 역할 상한은 NTR의 보수적 내부 "
            "의사결정 지원 정책입니다. 규제기관이 정한 법적 분류, 승인, 동물시험 면제 또는 규제 수용 "
            "보장이 아닙니다. 문서 상태·적용 범위·원문 확인 수준은 각 레퍼런스에서 확인하십시오."
        )
    render_footer_notice(_notice)
except Exception:
    pass
