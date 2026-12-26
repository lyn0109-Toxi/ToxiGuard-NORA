"""Local structure screening; never creates measured evidence or reference labels."""
from __future__ import annotations

from hashlib import sha256
import json
import sqlite3

import streamlit as st

from .structure_prediction_service import (
    matching_structure_runs, save_structure_prediction,
    structure_prediction_csv, structure_prediction_json,
)
from .structure_prediction_visuals import (
    applicability_text, endpoint_label, reference_text,
    render_structure_endpoint_png, render_structure_prediction_png, score_text, unassessed_reason,
)
from .model_diagnostics import (
    build_model_diagnostics, diagnostic_table, model_diagnostics_csv,
    model_diagnostics_json, render_model_diagnostics_png,
)


MAX_INPUT_BYTES = 1_000_000
EXAMPLES = {
    "known": {"smiles": "CC(=O)NC1=CC=C(O)C=C1", "label": "Acetaminophen · known structure example"},
    "design": {"smiles": "CCOc1ccc(C(=O)NCCN2CCOCC2)cc1", "label": "Design input example · activity and novelty unverified"},
}
NOTICES = {
    "unsupported_elements_no_model_inference": ("지원하지 않는 원소가 있어 모델 추론을 하지 않았습니다.", "Unsupported elements: no model inference."),
    "radical_structure_no_model_inference": ("라디칼 구조는 지원하지 않아 모델 추론을 하지 않았습니다.", "Radical structures are unsupported: no model inference."),
    "multiple_fragments_parent_only_not_salt_or_mixture_prediction": ("정규화한 모구조만 예측합니다. 입력한 염·혼합물·제형의 결과가 아닙니다.", "Only the standardized parent is screened, not the original salt, mixture or formulation."),
    "standardization_changed_structure": ("정규화로 입력 구조가 바뀌었습니다. 원래 구조와 처리 기록을 확인하십시오.", "Standardization changed the input structure; review the original form and processing record."),
    "explicit_sdf_record_selected": ("사용자가 선택한 SDF 레코드 하나만 분석했습니다.", "Only the explicitly selected SDF record was analyzed."),
    "unassigned_stereochemistry": ("입체화학이 완전히 지정되지 않았습니다.", "Stereochemistry is not fully assigned."),
    "no_packaged_model_for_endpoint": ("이 항목에 지원되는 로컬 모델이 없습니다.", "No local model supports this endpoint."),
    "unsupported_chemistry_no_model_inference": ("지원되지 않는 구조 범위여서 이 모델은 미평가입니다.", "Unsupported chemistry: this model did not assess the structure."),
    "packaged_model_failed_integrity_or_version_checks": ("모델 파일의 무결성·버전을 확인하지 못해 예측하지 않았습니다.", "The model failed integrity or version checks; no prediction was made."),
    "model_data_unavailable_for_supported_endpoint": ("이 항목의 모델 자료를 사용할 수 없어 미평가입니다.", "Model data are unavailable for this endpoint; it is not assessed."),
    "outside_similarity_or_descriptor_reference_domain": ("학습자료의 유사도 또는 설명자 범위를 벗어나 해석이 제한됩니다.", "Outside training similarity or descriptor ranges; interpretation is limited."),
    "known_benchmark_structure_not_a_novel_validation_case": ("기존 벤치마크 수록구조입니다. 새로운 독립 검증 사례가 아닙니다.", "A known benchmark structure, not a new independent validation case."),
    "outside_small_molecule_model_scope": ("이 구조는 소분자 모델의 크기 범위를 벗어나 미평가입니다.", "This structure is outside the model's small-molecule size scope; not assessed."),
    "heldout_discrimination_not_demonstrated": ("독립 시험집합의 AUC 신뢰구간으로 판별력을 입증하지 못했습니다.", "Held-out AUC confidence limits do not demonstrate discrimination."),
    "limited_screening_discrimination": ("독립 시험집합의 민감도·특이도 또는 균형정확도에 제한이 있습니다.", "Held-out sensitivity, specificity or balanced accuracy is limited."),
    "heldout_point_estimate_not_above_prevalence_baseline": ("시험집합 AP 점추정치가 학습자료 양성비율 기준모델을 넘지 못했습니다.", "Held-out AP does not exceed the training-positive-rate baseline point estimate."),
    "heldout_brier_not_better_than_prevalence_baseline": ("시험집합 Brier 점수가 학습자료 양성비율 기준모델보다 개선되지 않았습니다.", "Held-out Brier score is not better than the training-positive-rate baseline."),
    "small_heldout_class_support": ("독립 시험집합의 클래스별 표본수가 적습니다.", "Held-out class support is small."),
    "calibration_reverses_score_order": ("보정 과정에서 점수 순서가 반전되어 해석에 주의가 필요합니다.", "Calibration reverses score ordering; interpret cautiously."),
    "high_heldout_false_positive_rate_at_prespecified_threshold": ("기본 임계값에서 시험집합 음성의 오탐률이 높아 screening 근거가 제한적입니다.", "The default threshold produces high false-positive rates in held-out negatives; screening evidence is limited."),
}


def _l(ko, en, language):
    return en if language == "en" else ko


def _scope(project):
    compound = getattr(project, "compound_name", "") or project.assessment_input.product.active_substance
    return "structure_" + project.project_id + "_" + sha256(compound.encode()).hexdigest()[:12]


def _load_example(scope, kind):
    st.session_state[scope + "_method"] = "smiles"
    st.session_state[scope + "_smiles"] = EXAMPLES[kind]["smiles"]
    st.session_state[scope + "_label"] = EXAMPLES[kind]["label"]
    st.session_state[scope + "_example_kind"] = kind


def _input_signature(method, data, record_index, candidate_label):
    return sha256(json.dumps({"method": method, "input_sha256": sha256(data).hexdigest(),
                              "record_index": record_index, "candidate_label": candidate_label},
                             ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def _short_reason(value):
    return str(value).replace("\x00", " ")[:1500]


def _notice(value, language):
    if isinstance(value, str) and value.endswith("_model_unavailable"):
        return _l("해당 장기의 모델을 불러오지 못해 미평가입니다.", "An organ model could not be loaded; that endpoint is not assessed.", language)
    return _l(*NOTICES[value], language) if isinstance(value, str) and value in NOTICES else _short_reason(value)


def _model_result_rows(rows, language):
    """Text alternative to the organ cards, using the saved model outputs."""
    labels = {
        "positive_model_class": _l("양성 모델 분류", "Positive model class", language),
        "negative_model_class": _l("음성 모델 분류", "Negative model class", language),
    }
    unknown = _l("미확인", "Not reported", language)
    return [{
        _l("영역", "Endpoint", language): endpoint_label(row, language),
        _l("모델 점수 (0–1)", "Model score (0–1)", language): score_text(row),
        _l("모델 분류", "Model class", language): labels.get(row.get("classification"), unknown),
        _l("분류 임계값", "Classification threshold", language): str(row["threshold"]) if row.get("threshold") is not None else "—",
        _l("학습구조 유사범위", "Training-similarity range", language): applicability_text(row, language),
    } for row in rows if row.get("status") == "predicted"]


def _render_model_details(report, language):
    rows = report.get("endpoints", [])
    supported = [row for row in rows if row.get("status") == "predicted"]
    for row in supported:
        with st.expander(endpoint_label(row, language) + " · " + _l("모델·출처·적용 범위", "Model, provenance and scope", language)):
            st.caption(row.get("endpoint_label", ""))
            st.caption(" · ".join(str(row.get(key, "")) for key in ("model_id", "model_version", "score_type")))
            st.caption(_l("모델 학습 출처의 concern 분류이며 장기 전체 기능이나 용량별 위험을 뜻하지 않습니다.",
                          "The source benchmark's concern class, not total organ function or dose-specific risk.", language))
            st.info(reference_text(row, language))
            reference = row.get("reference_match") or {}
            if reference.get("matched"):
                st.write({
                    _l("수록 물질", "Reference compounds", language): reference.get("compound_names", []),
                    _l("출처의 참조 라벨", "Source reference labels", language): reference.get("reference_labels", []),
                    _l("분할", "Partition", language): reference.get("partition"),
                })
                st.caption(_l("수록 라벨은 기존 참조자료 조회 결과입니다. 모델 점수는 별도 계산이며 새 시험결과가 아닙니다.",
                              "Matched labels are retrieved reference records. The model score is a separate calculation, not a new experiment.", language))
                if reference.get("scope") == "standardized_parent_structure":
                    st.caption(_l("정규화 모구조의 참조 라벨입니다. 입력한 염·제형의 동일성이나 안전성을 입증하지 않습니다.",
                                  "Labels match the standardized parent; they do not establish the identity or safety of an input salt or formulation.", language))
                if reference.get("input_form_exact_match") is False:
                    st.warning(_l("원래 입력 형태는 수록된 참조 형태와 정확히 일치하지 않습니다.",
                                  "The original input form is not an exact match to the reference form.", language))
            st.warning(applicability_text(row, language))
            application = row.get("applicability") or {}
            nearest = application.get("nearest", [])
            if nearest:
                st.dataframe(nearest, hide_index=True, width="stretch")
            st.caption(_l("구조 유사도는 모델의 화학적·생물학적 적용성을 보장하지 않습니다. 개별 구조의 신뢰도 구간은 산출하지 않습니다.",
                          "Similarity does not establish chemical or biological applicability. Individual confidence intervals are not estimated.", language))
            metrics = row.get("holdout_metrics") or {}
            if metrics:
                st.markdown("**" + _l("모델의 내부 holdout 진단 · 외부검증 아님", "Internal holdout diagnostics · not external validation", language) + "**")
                if row.get("model_validation_status") == "limited_internal_benchmark":
                    st.warning(_l("내부 벤치마크의 검증 근거가 제한적입니다. 판별력·기준모델 대비 결과와 아래 한계를 확인하세요.",
                                  "Internal benchmark evidence is limited. Review discrimination, baseline comparisons and limitations below.", language))
                st.json({"model": metrics, "training_positive_rate_baseline": row.get("baseline_holdout_metrics", {}),
                         "uncalibrated_model": row.get("raw_holdout_metrics", {})}, expanded=False)
                st.caption(_l("이 지표는 해당 모델의 시험집합 성능이며 입력 후보의 발생확률·신뢰도가 아닙니다.",
                              "These metrics describe the model test set, not the candidate's event probability or confidence.", language))
                st.caption(_l("기준모델은 학습자료 양성비율을 일정한 점수로 출력합니다. 실제 질환 유병률이 아니며 점추정치 비교는 통계적 우월성 검정이 아닙니다.",
                              "The baseline outputs the training-data positive fraction, not clinical prevalence. Point comparisons do not establish statistical superiority.", language))
            source = row.get("source") or {}
            st.json(source, expanded=False)
            for limitation in row.get("limitations", []):
                st.caption(_notice(limitation, language))


def render_model_diagnostics_workbench(report, language="ko", *, key="model_diagnostics"):
    """Render a single saved-data projection; never writes project state."""
    data = build_model_diagnostics(report)
    png = render_model_diagnostics_png(data, language)
    st.image(png, caption=_l("모델의 내부 시험집합 오차와 후보물질의 분류는 구분합니다.",
                            "Model test-set errors and the candidate classification are distinct.", language), width="stretch")
    with st.expander(_l("12개 영역 진단표·진단 파일", "12-domain diagnostics and files", language)):
        st.dataframe(diagnostic_table(data, language), hide_index=True, width="stretch")
        if st.checkbox(_l("진단 PNG·JSON·CSV 받기", "Get diagnostic PNG, JSON and CSV", language), key=key+"_files"):
            stem = "ntr_model_diagnostics_" + data["diagnostics_sha256"][:12]
            for suffix, payload, mime in (("png", png, "image/png"), ("json", model_diagnostics_json(data), "application/json"),
                                          ("csv", model_diagnostics_csv(data, language), "text/csv")):
                st.download_button("Model diagnostics " + suffix.upper(), payload, file_name=stem+"."+suffix,
                                   mime=mime, key=key+"_"+suffix)
    return data


def render_model_validation_preparation(language="ko", *, key="external_model_validation"):
    """Preparation only: real independent data and source review remain needed."""
    from .model_diagnostics_external import protocol_spec_template
    with st.expander(_l("독립 외부검증 준비", "Prepare independent external evaluation", language)):
        st.info(_l("현재 외부검증은 미확립입니다. 독립 원자료·정답 정의·검토자가 필요하며, 준비파일은 검증 완료가 아닙니다.",
                   "External validation is not established. Independent data, reference definitions and a reviewer are required; preparation is not completion.", language))
        st.caption(_l("① 라벨을 보지 않고 목적·정답·모델·임계값 0.5 고정 ② 전체 benchmark/parent-family 중복 감사 ③ 기존 통계엔진으로 지표·CI·calibration·baseline 산출 ④ 전문가의 원자료·독립성 검토",
                      "1. Freeze purpose, labels, model and threshold 0.5 before viewing labels. 2. Audit all benchmark/parent-family overlap. 3. Reuse metrics, CI, calibration and baseline analysis. 4. Review sources and independence.", language))
        if st.checkbox(_l("검증 준비파일·실행 방법 보기", "Show preparation files and commands", language), key=key+"_open"):
            endpoint = st.selectbox(_l("검증할 모델", "Model to evaluate", language), ("liver", "cardiac", "kidney"), key=key+"_endpoint")
            st.download_button(_l("검증 계획 JSON 양식", "Evaluation protocol JSON template", language),
                               json.dumps(protocol_spec_template(endpoint), ensure_ascii=False, indent=2).encode(),
                               file_name="external_protocol_spec.json", mime="application/json", key=key+"_spec")
            st.download_button(_l("독립 자료 CSV 헤더", "Independent-data CSV header", language),
                               b"sample_id,group_id,smiles,y_true,source_id\n", file_name="external_reference_data.csv",
                               mime="text/csv", key=key+"_csv")
            st.code("python scripts/model_external_validation.py freeze --spec external_protocol_spec.json --output frozen_protocol.json\n"
                    "python scripts/model_external_validation.py evaluate --protocol frozen_protocol.json --csv external_reference_data.csv --output-dir external_review", language="bash")
            st.caption(_l("로컬 CLI 경로입니다. 실제 독립자료는 아직 제공되지 않았습니다. 기존 holdout으로 임계값을 다시 고르거나 모델을 재학습하지 않습니다.",
                          "Offline CLI workflow. Real independent data have not been supplied. No threshold tuning on existing holdout or model retraining.", language))


def _render_run(run, language, key):
    label = run.get("candidate_label") or run.get("compound_name") or run["run_id"]
    st.markdown("**" + _l("구조 후보", "Structure candidate", language) + "**")
    st.write(label)
    st.caption(run["run_id"] + " · " + run.get("created_at_utc", ""))
    st.warning(_l("로컬 모델의 분류 점수입니다. 환자 발생률·실측 독성값·허가 적격성을 뜻하지 않으며 R0–R5에 자동 반영하지 않습니다.",
                  "Local model classification scores are not patient incidence, measured toxicity or regulatory qualification. No automatic R0–R5 adoption.", language))
    report = run.get("report", {})
    if any(r.get("key")=="liver" and r.get("status")=="predicted" for r in report.get("endpoints",[])):
        st.caption(_l("LiverTox 외부 비교에서 간 모델은 음성 30개 중 28개를 양성으로 분류했습니다. 범위 밖의 양성 점수는 판단을 보류하세요.",
                      "In a LiverTox comparison, 28 of 30 negatives were classified positive. Defer interpretation outside the liver model domain.",language))
    from .linked_workbench import render_linked_run
    from .nam_workbench import render_screen
    from .organ_workbench import render_screen as render_organ_screen
    render_organ_screen(run,language,key+"_organ_panel_"+run["run_id"])
    from .exposure_validation_workbench import render_screen as render_exposure_screen
    render_exposure_screen(run,language,key+"_human_exposure_"+run["run_id"])
    render_screen(run,language,key+"_nam_"+run["run_id"])
    render_linked_run(run, language, key+"_linked")
    if report.get("nme_comparison"):
        from .nme_workbench import render_companion
        render_companion(report, language, key)
    render_model_diagnostics_workbench(report, language, key=key+"_diagnostics")
    structure = run.get("structure", {})
    try:
        from .structure_prediction import draw_structure_png
        st.image(draw_structure_png(structure), caption=_l("정규화 입력 구조 · 2D", "Normalized input structure · 2D", language), width=640)
    except (ImportError, ValueError, TypeError, KeyError) as exc:
        st.caption(_l("2D 구조를 표시하지 못했습니다: ", "2D structure unavailable: ", language) + _short_reason(exc))
    st.code(structure.get("canonical_smiles", ""), language=None)
    rows = report.get("endpoints", [])
    modeled = [row for row in rows if row.get("status") == "predicted"]
    if modeled:
        columns = st.columns(min(len(modeled), 3))
        for index, row in enumerate(modeled):
            with columns[index % len(columns)]:
                st.image(render_structure_endpoint_png(row, language), width="stretch")
        st.caption(_l("아래는 카드의 텍스트 대안입니다. 점수는 소수 셋째 자리로 표시하며 환자 발생확률이 아닙니다. 음성 분류나 낮은 점수는 안전성을 입증하지 않습니다.",
                      "The table is a text alternative to the cards. Scores are shown to three decimals and are not patient event probabilities. A negative class or low score does not establish safety.", language))
        st.dataframe(_model_result_rows(modeled, language), hide_index=True, width="stretch")
    unsupported = [row for row in rows if row.get("status") != "predicted"]
    if unsupported:
        st.caption(_l("미평가 항목 · 사유 확인 (독성 0을 뜻하지 않음)", "Not assessed · review the reason (does not mean zero toxicity)", language))
        st.dataframe([{_l("항목", "Endpoint", language): endpoint_label(row, language),
                       _l("상태", "Status", language): _l("미평가", "Not assessed", language),
                       _l("사유", "Reason", language): unassessed_reason(row, language)} for row in unsupported],
                     hide_index=True, width="stretch")
    warnings = [*structure.get("warnings", []), *report.get("warnings", [])]
    if warnings:
        with st.expander(_l("구조 처리·모델 경고", "Structure processing and model warnings", language)):
            for warning in warnings:
                st.write(_notice(warning, language))
    _render_model_details(report, language)
    with st.expander(_l("예측 결과 내보내기·재현 정보", "Prediction exports and reproducibility", language)):
        png = render_structure_prediction_png(run, language)
        st.download_button(_l("구조·장기별 결과 PNG", "Structure and organ results PNG", language), png,
                           file_name=f"{run['run_id']}_{language}.png", mime="image/png", key=key + "_png")
        st.download_button(_l("구조 예측 JSON", "Structure prediction JSON", language), structure_prediction_json(run),
                           file_name=f"{run['run_id']}.json", mime="application/json", key=key + "_json")
        st.download_button(_l("장기별 예측 CSV", "Organ prediction CSV", language), structure_prediction_csv(run),
                           file_name=f"{run['run_id']}.csv", mime="text/csv", key=key + "_csv")
        st.caption("Structure SHA256 " + str(run.get("structure_sha256", "")))
        st.caption("Report SHA256 " + str(run.get("report_sha256", "")))
        st.json({"parser": structure.get("parser", {}), "properties": structure.get("properties", {}),
                 "engine_version": report.get("engine_version"), "software_versions": report.get("software_versions", {}),
                 "analysis_code_sha256": report.get("analysis_code_sha256", "")}, expanded=False)
    render_model_validation_preparation(language, key=key+"_external")


def _render_saved(project, language, page):
    previous = matching_structure_runs(project)
    if not previous:
        return
    scope = _scope(project)
    options = [run["run_id"] for run in reversed(previous)]
    by_id = {run["run_id"]: run for run in previous}
    chosen = st.selectbox(_l("저장된 구조 예측", "Saved structure prediction", language), options,
                          format_func=lambda value: (by_id[value].get("candidate_label") or value) + " · " + by_id[value].get("structure", {}).get("structure_id", ""),
                          key=scope + "_saved_" + page)
    run = by_id[chosen]
    signature = st.session_state.get(scope + "_draft_signature")
    saved_signature = st.session_state.get(scope + "_signature_" + chosen)
    if page == "input" and signature and saved_signature and signature != saved_signature:
        st.warning(_l("구조 입력·선택·후보 표기가 바뀌었습니다. 아래 저장 결과는 이전 입력이며 다시 실행해야 합니다.",
                      "Structure input, selection or candidate label changed. The saved result below belongs to previous inputs; rerun.", language))
    _render_run(run, language, scope + "_" + page + "_" + chosen)


def render_saved_structure_predictions(project, language="ko"):
    if matching_structure_runs(project):
        with st.expander(_l("저장된 구조 기반 독성 예측", "Saved structure-based toxicity screening", language), expanded=False):
            _render_saved(project, language, "results")


def render_structure_prediction_workbench(project, language="ko", *, on_saved=None):
    scope = _scope(project)
    with st.expander(_l("구조 기반 독성 예측", "Structure-based toxicity screening", language),
                     expanded=bool(st.session_state.get("structure_prediction_open", False))):
        st.caption(_l("앱 서버에서 계산하며 외부 예측 API로 전송하지 않습니다. 공개 데모에 비공개 구조를 입력하지 마세요. 비공개 로그인은 별도 배포 설정이 필요합니다. 실측 근거·정답 CSV 분석과 별도입니다.",
                      "Computed on the app server, without external prediction APIs. Do not enter confidential structures in the public demo. Private sign-in requires separate deployment configuration. Separate from measured evidence and labeled-CSV validation.", language))
        method = st.radio(_l("구조 입력 방식", "Structure input method", language), ["smiles", "sdf_paste", "sdf_upload"],
                          format_func=lambda value: {"smiles": "SMILES", "sdf_paste": _l("SDF 텍스트", "SDF text", language),
                                                     "sdf_upload": _l("SDF 파일", "SDF file", language)}[value],
                          key=scope + "_method", horizontal=True)
        examples = st.columns(2)
        with examples[0]:
            st.button(_l("알려진 구조 예제", "Load known structure example", language), key=scope + "_known",
                      on_click=_load_example, args=(scope, "known"))
        with examples[1]:
            st.button(_l("설계 입력 예제", "Load design input example", language), key=scope + "_design",
                      on_click=_load_example, args=(scope, "design"))
        if st.session_state.get(scope + "_example_kind"):
            st.info(_l("예제 기반 입력입니다. 설계 예제의 실제 활성·신규성은 확인하지 않았습니다. 편집해도 실측 자료가 되지 않습니다.",
                       "Example-based input. Actual activity and novelty of the design example are unverified. Editing does not create measured evidence.", language))
        candidate_label = st.text_input(_l("구조 후보명(프로젝트 성분명과 별도)", "Structure candidate label (separate from project ingredient)", language),
                                        key=scope + "_label", max_chars=200)
        st.caption(_l("동일한 성분명 아래 다른 구조를 입력해도 같은 물질로 자동 연결하지 않습니다. 후보명과 구조 지문으로 구분합니다.",
                      "Different structures under one ingredient name are not automatically treated as the same substance. Candidate labels and structure hashes distinguish them.", language))
        record_index, input_error = None, ""
        if method == "smiles":
            smiles = st.text_area("SMILES", key=scope + "_smiles", height=100, max_chars=10_000)
            data = smiles.encode("utf-8")
        else:
            smiles = None
            if method == "sdf_paste":
                data = st.text_area(_l("SDF 원문", "SDF text", language), key=scope + "_sdf_text", height=180,
                                    max_chars=MAX_INPUT_BYTES).encode("utf-8")
            else:
                upload = st.file_uploader(_l("구조 SDF 파일", "Structure SDF file", language), type=["sdf"], key=scope + "_sdf_upload")
                if upload and getattr(upload, "size", 0) > MAX_INPUT_BYTES:
                    data = b""
                    input_error = _l("SDF 파일은 1 MB 이하여야 합니다.", "The SDF file must be at most 1 MB.", language)
                else:
                    data = upload.getvalue() if upload else b""
            if data and len(data) <= MAX_INPUT_BYTES:
                try:
                    from .structure_prediction import inspect_sdf_records
                    records = inspect_sdf_records(data)
                    if len(records) > 1:
                        options = [None, *[record["index"] for record in records]]
                        names = {record["index"]: record.get("name", "") for record in records}
                        record_index = st.selectbox(_l("분석할 SDF 레코드 선택(필수)", "Select SDF record to analyze (required)", language), options,
                                                    format_func=lambda index: _l("레코드를 선택하세요", "Select a record", language) if index is None else f"{index+1} · {names[index]}",
                                                    key=scope + "_record_" + sha256(data).hexdigest()[:12])
                        st.caption(_l("복수 구조는 하나를 명시적으로 선택해야 합니다. 나머지 구조는 이번 실행에 포함하지 않습니다.",
                                      "Explicitly select one structure. Other records are not included in this run.", language))
                        if record_index is None:
                            input_error = _l("분석할 SDF 레코드를 선택하십시오.", "Select the SDF record to analyze.", language)
                    elif records:
                        record_index = records[0]["index"]
                except (ValueError, TypeError, ImportError) as exc:
                    input_error = _short_reason(exc)
        if len(data) > MAX_INPUT_BYTES:
            input_error = _l("구조 입력은 1 MB 이하여야 합니다.", "Structure input must be at most 1 MB.", language)
        if input_error:
            st.warning(input_error)
        signature = _input_signature(method, data, record_index, candidate_label)
        st.session_state[scope + "_draft_signature"] = signature
        if st.button(_l("구조 기반 예측 실행", "Run local structure prediction", language), key=scope + "_run", type="primary",
                     disabled=not data.strip() or bool(input_error)):
            try:
                from .structure_prediction import parse_structure, predict_structure
                structure = parse_structure(smiles=smiles) if method == "smiles" else parse_structure(sdf_bytes=data, record_index=record_index)
                report = predict_structure(structure)
                try:
                    from .nme_validation import DIGEST, companion
                    report["nme_comparison"] = {"digest": DIGEST, "rows": companion(report)}
                except (ImportError, KeyError, OSError, TypeError, ValueError, RuntimeError):
                    st.caption(_l("보조 모델 비교를 사용할 수 없어 기존 예측만 표시합니다.",
                                  "Secondary comparison unavailable. Showing baseline only.", language))
                run = save_structure_prediction(project, structure, report, candidate_label=candidate_label.strip())
            except (ValueError, TypeError, KeyError, ImportError) as exc:
                st.error(_l("예측을 저장하지 않았습니다: ", "Prediction was not saved: ", language) + _short_reason(exc))
            else:
                st.session_state[scope + "_saved_input"] = run["run_id"]
                st.session_state[scope + "_signature_" + run["run_id"]] = signature
                persisted = True
                if on_saved is not None:
                    try:
                        on_saved(project)
                    except (OSError, sqlite3.DatabaseError):
                        persisted = False
                        st.error(_l("예측 결과는 현재 세션에 보존했지만 프로젝트 저장에 실패했습니다. 아래 구조 예측 JSON을 내려받아 보관하세요.",
                                    "The prediction remains in this session, but project storage failed. Download the structure prediction JSON below to retain it.", language))
                if persisted:
                    if on_saved is None:
                        st.success(_l("구조 예측을 현재 세션에 보관했습니다. 프로젝트 JSON·결과 PNG를 내려받아 보관하세요. 실측 근거·평가 입력·R0–R5는 변경하지 않았습니다.",
                                      "Structure prediction retained in this session. Export project JSON and result PNG to keep it. Measured evidence, assessment inputs and R0–R5 are unchanged.", language))
                    else:
                        st.success(_l("구조 예측을 앱 서버의 프로젝트 저장소에 저장했습니다. 실측 근거·평가 입력·R0–R5는 변경하지 않았습니다.",
                                      "Structure prediction saved to the app-server project store. Measured evidence, assessment inputs and R0–R5 are unchanged.", language))
        _render_saved(project, language, "input")

