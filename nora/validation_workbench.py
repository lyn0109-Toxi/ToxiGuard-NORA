"""Independent classification analyses; never adopted automatically as evidence."""
from __future__ import annotations

import csv
from copy import deepcopy
from datetime import datetime, timezone
from hashlib import sha256
import io
import json
import math
import uuid

import pandas as pd
import streamlit as st

from .translated_widgets import translated_choice
from .projects import (MAX_VALIDATION_RUNS, validation_input_fingerprint,
                       validation_json_hash, validate_validation_runs)


MODELS = {"logistic": "Logistic regression", "random_forest": "Random forest", "gradient_boosting": "Gradient boosting"}
MAX_CSV_BYTES = 2_000_000
WARNING_LABELS = {
    "reference_labels_and_group_independence_require_review": ("정답·그룹 독립성 확인 필요", "Review reference labels and group independence"),
    "probability_calibration_not_established_by_this_analysis": ("확률 보정 검증은 별도 필요", "Probability calibration requires separate validation"),
    "few_independent_groups": ("독립 그룹 수가 적음", "Few independent groups"),
    "sparse_reference_class_support": ("양성 또는 음성 표본이 적음", "Sparse positive or negative reference samples"),
    "single_reference_class_discrimination_not_estimable": ("한 클래스뿐이어서 판별력 계산 불가", "Discrimination unavailable with one reference class"),
    "repeated_rows_cluster_bootstrap_used": ("반복 행은 그룹 단위로 재표집", "Repeated rows resampled as whole groups"),
    "independence_not_verified": ("입력한 그룹의 독립성 확인 필요", "Supplied group independence requires review"),
    "model_probabilities_not_calibration_validated": ("모델 확률은 보정 검증 전 값", "Model probabilities have not been calibration-validated"),
    "range_flag_is_not_chemical_applicability_domain": ("범위 표시는 화학적 적용성 검증이 아님", "Range flags do not establish chemical applicability"),
    "cv_std_is_not_confidence_interval": ("교차검증 표준편차는 신뢰구간이 아님", "CV standard deviation is not a confidence interval"),
    "development_cv_is_selection_not_independent_validation": ("개발 교차검증은 모델 선택용이며 독립 검증이 아님", "Development CV selects models; it is not independent validation"),
    "holdout_comparisons_not_for_model_selection": ("시험 결과로 모델을 선택하지 않음", "Holdout results are not used for model selection"),
    "descriptor_duplicate_across_partitions": ("train/test 사이 descriptor 중복 확인", "Duplicate descriptors across train/test"),
    "model_convergence_warning": ("모델 수렴 확인 필요", "Review model convergence"),
}


def _l(ko, en, language):
    return en if language == "en" else ko


def _compound(project):
    return getattr(project, "compound_name", "") or project.assessment_input.product.active_substance


def _scope(project, endpoint_key):
    identity = sha256(_compound(project).encode()).hexdigest()[:12]
    return f"validation_{project.project_id}_{endpoint_key}_{identity}"


def matching_validation_runs(project, endpoint_key):
    """Do not show another endpoint's or compound's analysis as the current one."""
    return [run for run in getattr(project, "validation_runs", [])
            if run.get("project_id") == project.project_id and run.get("compound_name") == _compound(project)
            and run.get("endpoint_key") == endpoint_key]


def execute_validation(project, endpoint_key, data, settings, metadata, source="user_csv"):
    """Commit a run only after parsing, calculation and portable validation succeed."""
    from .classification_validation import parse_binary_csv, evaluate_binary_predictions
    if len(getattr(project, "validation_runs", [])) >= MAX_VALIDATION_RUNS:
        raise ValueError("20 analysis records are already retained. Export this project and start a new review to add analyses; existing records were not removed.")
    if isinstance(data, str):
        data = data.encode("utf-8")
    if not isinstance(data, bytes) or not data or len(data) > MAX_CSV_BYTES:
        raise ValueError("CSV must contain 1–2,000,000 bytes.")
    if not all(str(metadata.get(key, "")).strip() for key in ("dataset_version", "ground_truth_reference", "context_of_use")):
        raise ValueError("Dataset version, ground-truth reference and context of use are required.")
    frame = parse_binary_csv(data, mode=settings["mode"])
    if settings["mode"] == "training":
        from .ml_benchmark import train_compare_classifiers
        report = train_compare_classifiers(frame, models=tuple(settings["models"]), threshold=settings["threshold"],
                                           seed=settings["seed"], bootstrap_resamples=settings["bootstrap_resamples"])
    else:
        report = evaluate_binary_predictions(frame["y_true"], frame["probability"], frame["group_id"],
                                             threshold=settings["threshold"], seed=settings["seed"],
                                             bootstrap_resamples=settings["bootstrap_resamples"])
        report = deepcopy(report)
        report["predictions"] = [{"sample_id": str(row.sample_id), "group_id": str(row.group_id),
                                  "y_true": int(row.y_true), "probability": float(row.probability),
                                  "predicted_label": int(row.probability >= settings["threshold"])}
                                 for row in frame.itertuples()]
    input_hash = sha256(data).hexdigest()
    run = {"schema_version": "nora-validation-run-1", "run_id": "VAL-" + uuid.uuid4().hex[:12],
           "project_id": project.project_id, "compound_name": _compound(project), "endpoint_key": endpoint_key,
           "created_at_utc": datetime.now(timezone.utc).isoformat(), "source": source, "input_sha256": input_hash,
           "settings": deepcopy(settings), "dataset_metadata": deepcopy(metadata), "report": report,
           "settings_sha256": validation_json_hash(settings), "report_sha256": validation_json_hash(report),
           "input_fingerprint": validation_input_fingerprint(project.project_id, _compound(project), endpoint_key,
                                                              input_hash, settings, metadata, source)}
    runs = [*getattr(project, "validation_runs", []), run]
    validate_validation_runs(runs, project.project_id, _compound(project))
    project.validation_runs = runs
    project.add_event("분류 검증 분석 저장", f"{run['run_id']} · {endpoint_key} · {source}")
    return run


def _load_demo(scope, mode):
    from .classification_validation import demo_binary_csv
    text = demo_binary_csv(mode)
    st.session_state[scope + "_input_method"] = "paste"
    st.session_state[scope + "_csv"] = text
    st.session_state[scope + "_demo_origin"] = True
    if mode == "training":
        st.session_state[scope + "_models"] = list(MODELS)
    for field, value in {"dataset_version": "SYNTHETIC-DEMO-1", "ground_truth_reference": "Fictional labels for software demonstration only",
                         "context_of_use": "Fictional binary classification software example; no real compound prediction",
                         "reviewer": "Fictional demonstration user", "group_basis": "compound"}.items():
        st.session_state[scope + "_" + field] = value


def _clear_input(scope):
    st.session_state[scope + "_input_method"] = "paste"
    st.session_state[scope + "_csv"] = ""
    st.session_state[scope + "_demo_origin"] = False
    for field in ("dataset_version", "ground_truth_reference", "context_of_use", "reviewer"):
        st.session_state[scope + "_" + field] = ""
    st.session_state[scope + "_group_basis"] = "compound"


def _metric_rows(report):
    rows = []
    for name, item in report.get("metrics", {}).items():
        if isinstance(item, dict):
            rows.append({"metric": name, **{key: item.get(key) for key in ("value", "ci_low", "ci_high", "ci_method", "denominator", "reason")}})
    return rows


def _csv_bytes(rows):
    if not rows:
        return b""
    columns = list(dict.fromkeys(key for row in rows for key in row))
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=columns, extrasaction="ignore")
    writer.writeheader()
    writer.writerows(rows)
    return output.getvalue().encode("utf-8-sig")


def _selected_report(run, language, key):
    report = run["report"]
    if report.get("kind") != "benchmark":
        return report, "predictions", report.get("predictions", [])
    models = [item for item in report.get("models", []) if isinstance(item, dict)]
    models.sort(key=lambda item: item.get("cv_mean_ap") if isinstance(item.get("cv_mean_ap"), (int, float)) else -math.inf, reverse=True)
    st.caption(_l("모델 순서는 훈련자료의 교차검증 AP 기준입니다. AP는 PR 곡선의 사다리꼴 면적과 다릅니다.",
                  "Models are ordered by training CV AP. AP differs from trapezoidal PR area.", language))
    st.dataframe(pd.DataFrame([{name: item.get(name) for name in ("model_id", "model_name", "cv_mean_ap", "cv_std_ap")}
                               for item in models]), hide_index=True, use_container_width=True)
    if not models:
        st.info(_l("표시할 모델 결과가 없습니다.", "No model results to display.", language))
        return {}, "none", []
    choices = {item["model_id"]: item for item in models}
    selected = report.get("selected_model")
    options = list(choices)
    selected = translated_choice(st.selectbox, _l("확인할 모델·PNG", "Model and PNG to inspect", language), options,
                            index=options.index(selected) if selected in options else 0,
                            format_func=lambda value: choices[value].get("model_name", value), key=key + "_model")
    item = choices[selected]
    with st.expander(_l("분할·모델 설정", "Split and model configuration", language)):
        st.json({"split": report.get("split"), "features": report.get("features"), "parameters": item.get("parameters"),
                 "config": report.get("config"), "software_versions": report.get("software_versions")})
    return item.get("validation", {}), selected, item.get("predictions", [])


def _display_metric(item, percent=False):
    value = item.get("value") if isinstance(item, dict) else None
    return "—" if value is None else (f"{value:.1%}" if percent else f"{value:.3f}") if isinstance(value, (float, int)) else str(value)


def _render_analysis(run, language, key):
    report, model_id, predictions = _selected_report(run, language, key)
    metrics = report.get("metrics", {})
    st.caption(_l(f"표본 {report.get('n', '—')} · 그룹 {report.get('group_count', '—')} · 양성 {report.get('positive_count', '—')} · 음성 {report.get('negative_count', '—')}",
                  f"Samples {report.get('n', '—')} · groups {report.get('group_count', '—')} · positive {report.get('positive_count', '—')} · negative {report.get('negative_count', '—')}", language))
    columns = st.columns(2)
    for column, aliases, name in ((columns[0], ("sensitivity", "recall"), _l("민감도", "Sensitivity", language)),
                                   (columns[1], ("fnr", "false_negative_rate"), _l("위음성률(FNR)", "False-negative rate", language))):
        item = next((metrics[alias] for alias in aliases if alias in metrics), {})
        column.metric(name, _display_metric(item, True))
        if isinstance(item, dict):
            low, high = item.get("ci_low"), item.get("ci_high")
            column.caption(f"95% CI: {_display_metric({'value': low}, True)}–{_display_metric({'value': high}, True)} · "
                           + _l(f"양성 분모 {item.get('denominator', '—')}건", f"positive denominator {item.get('denominator', '—')}", language))
    confusion = report.get("confusion", {})
    if all(name in confusion for name in ("tn", "fp", "fn", "tp")):
        st.dataframe(pd.DataFrame([[confusion["tn"], confusion["fp"]], [confusion["fn"], confusion["tp"]]],
                                 index=["Actual 0", "Actual 1"], columns=["Predicted 0", "Predicted 1"]), use_container_width=True)
    curves = report.get("curves", {})
    for column, name, x, y, title in zip(st.columns(3), ("roc", "pr", "calibration"),
                                        ("fpr", "recall", "mean_probability"), ("tpr", "precision", "observed_fraction"),
                                        ("ROC", "Precision–recall", "Calibration")):
        with column:
            st.caption(title)
            points = curves.get(name, [])
            if points and all(isinstance(point, dict) and x in point and y in point for point in points):
                st.line_chart(pd.DataFrame(points), x=x, y=y, height=190)
    with st.expander(_l("전체 성능지표", "All performance metrics", language)):
        st.caption(_l("AP(Average precision)는 PR 곡선의 사다리꼴 면적과 다릅니다.", "AP (average precision) differs from trapezoidal PR area.", language))
        st.dataframe(pd.DataFrame(_metric_rows(report)), hide_index=True, use_container_width=True)
    warnings = list(dict.fromkeys([*run["report"].get("warnings", []), *report.get("warnings", [])]))
    if warnings:
        with st.expander(_l(f"분석 제한사항 {len(warnings)}건", f"Analysis limitations ({len(warnings)})", language)):
            for code in warnings:
                label = WARNING_LABELS.get(code, (str(code).replace("_", " "), str(code).replace("_", " ")))
                st.caption(_l(*label, language))
    st.caption(_l("데이터셋 검증 결과입니다. FDA 승인·NAM 적격성·현재 성분의 독성 예측이나 R0–R5 승격을 뜻하지 않습니다.",
                  "Dataset validation only; not FDA approval, NAM qualification, a prediction for the current compound, or an R0–R5 upgrade.", language))
    with st.expander(_l("분석 다운로드·출처", "Analysis downloads and provenance", language)):
        st.download_button(_l("분석 JSON", "Analysis JSON", language), json.dumps(run, ensure_ascii=False, indent=2, allow_nan=False).encode(),
                           file_name=f"validation_{run['run_id']}.json", mime="application/json", key=key + "_json")
        st.download_button(_l("성능지표 CSV", "Metrics CSV", language), _csv_bytes(_metric_rows(report)),
                           file_name=f"metrics_{run['run_id']}_{model_id}.csv", mime="text/csv", key=key + "_metrics")
        st.download_button(_l("샘플별 예측 CSV", "Per-sample predictions CSV", language), _csv_bytes(predictions),
                           file_name=f"predictions_{run['run_id']}_{model_id}.csv", mime="text/csv", key=key + "_predictions")
        try:
            from .validation_visuals import render_validation_png
            png_report = {**report, "source": run["source"], "dataset_sha256": run["input_sha256"],
                          "model_name": MODELS.get(model_id, "Prevalence baseline" if model_id == "dummy" else "Supplied predictions")}
            png = render_validation_png(png_report, language=language)
            st.image(png, use_container_width=True)
            st.download_button(_l("검증 PNG", "Validation PNG", language), png,
                               file_name=f"validation_{run['run_id']}_{model_id}.png", mime="image/png", key=key + "_png")
        except (ImportError, ValueError, KeyError, TypeError) as exc:
            st.info(_l("PNG를 표시하지 못했습니다: ", "PNG unavailable: ", language) + str(exc))
        st.json({name: run[name] for name in ("run_id", "project_id", "compound_name", "endpoint_key", "created_at_utc",
                                             "source", "input_sha256", "settings_sha256", "input_fingerprint", "report_sha256", "dataset_metadata")})


def _render_saved(project, endpoint_key, language, location):
    runs = matching_validation_runs(project, endpoint_key)
    if not runs:
        return
    scope = _scope(project, endpoint_key)
    key = scope + "_" + location
    choices = {run["run_id"]: run for run in reversed(runs)}
    chosen = translated_choice(st.selectbox, _l("저장된 분류 분석", "Saved classification analysis", language), list(choices),
                          format_func=lambda value: f"{value} · {choices[value]['dataset_metadata']['dataset_version']} · {choices[value]['created_at_utc'][:19]}", key=key + "_saved")
    run = choices[chosen]
    if run["source"] == "synthetic_demo":
        st.info(_l("가상 자료를 사용한 소프트웨어 예제입니다.", "Software example using fictional data.", language))
    current = st.session_state.get(scope + "_draft_fingerprint")
    if current and current != run["input_fingerprint"]:
        st.warning(_l("입력·설정이 바뀌었습니다. 저장 결과는 이전 버전이며 현재 입력으로 다시 실행해야 합니다.",
                      "Inputs or settings changed. This saved result is from a previous version; rerun for the current inputs.", language))
    _render_analysis(run, language, key + "_" + chosen)


def render_saved_validation(project, endpoint_key, language="ko"):
    if matching_validation_runs(project, endpoint_key):
        with st.expander(_l("저장된 통계·ML 검증", "Saved statistics and ML validation", language), expanded=False):
            _render_saved(project, endpoint_key, language, "results")


def render_validation_workbench(project, endpoint_key, language="ko"):
    scope = _scope(project, endpoint_key)
    previous = matching_validation_runs(project, endpoint_key)
    if previous:
        latest = previous[-1]
        st.session_state.setdefault(scope + "_demo_origin", latest["source"] == "synthetic_demo")
        for name, value in {**latest["dataset_metadata"], **latest["settings"]}.items():
            widget_name = "resamples" if name == "bootstrap_resamples" else name
            st.session_state.setdefault(scope + "_" + widget_name, value)
    with st.expander(_l("통계·ML 검증", "Statistics & ML validation", language), expanded=False):
        st.caption(_l("양성=1, 음성=0. 물질명에서 구조·descriptor를 자동 생성하지 않습니다. 분석은 평가 근거로 자동 반영되지 않습니다.",
                      "Positive=1, negative=0. Structures/descriptors are not generated from names. Analyses are not automatically adopted as assessment evidence.", language))
        mode = translated_choice(st.radio, _l("분석 방식", "Analysis mode", language), ["predictions", "training"],
                        format_func=lambda value: _l("확률 예측값 검증", "Validate probability predictions", language) if value == "predictions" else _l("ML 모델 비교", "ML model comparison", language), key=scope + "_mode")
        st.button(_l("가상 CSV 예제 불러오기", "Load fictional CSV example", language), key=scope + "_demo",
                  on_click=_load_demo, args=(scope, mode))
        st.button(_l("빈 입력으로 시작", "Start with empty input", language), key=scope + "_clear",
                  on_click=_clear_input, args=(scope,))
        method = translated_choice(st.radio, _l("CSV 입력", "CSV input", language), ["paste", "upload"], horizontal=True,
                          format_func=lambda value: _l("텍스트 붙여넣기", "Paste text", language) if value == "paste" else _l("파일 업로드", "Upload file", language), key=scope + "_input_method")
        st.caption("sample_id, group_id, y_true, probability" if mode == "predictions" else "sample_id, group_id, y_true, partition (train/test), x_*")
        if method == "paste":
            text = st.text_area(_l("CSV 텍스트", "CSV text", language), key=scope + "_csv", height=140)
            data = text.encode("utf-8")
        else:
            upload = st.file_uploader(_l("분류 데이터 CSV", "Classification data CSV", language), type=["csv"], key=scope + "_upload")
            data = upload.getvalue() if upload else b""
        labels = [("dataset_version", "데이터셋 버전", "Dataset version"),
                  ("ground_truth_reference", "정답 레이블·양성 정의의 출처", "Ground-truth and positive-label reference"),
                  ("context_of_use", "검증 목적·사용범위", "Validation purpose and context of use"),
                  ("reviewer", "자료 검토자(선택)", "Dataset reviewer (optional)")]
        metadata = {field: st.text_input(_l(ko, en, language), key=scope + "_" + field) for field, ko, en in labels}
        metadata["group_basis"] = st.selectbox(_l("그룹 기준(사용자 선언)", "Grouping basis (user-declared)", language),
                                                ["compound", "scaffold", "study", "donor"], key=scope + "_group_basis")
        st.caption(_l("scaffold 그룹도 입력한 ID를 사용합니다. SMILES나 구조로 자동 검증하지 않습니다.",
                      "Scaffold grouping also uses supplied IDs; no automatic SMILES or structural verification.", language))
        threshold = st.number_input(_l("양성 판정 threshold", "Positive classification threshold", language), min_value=0.0, max_value=1.0, value=0.5, step=0.05, key=scope + "_threshold")
        models = translated_choice(st.multiselect, _l("비교할 모델", "Models to compare", language), list(MODELS), default=list(MODELS),
                               format_func=lambda value: MODELS[value], key=scope + "_models") if mode == "training" else []
        if mode == "training":
            st.caption(_l("Dummy 기준모델을 항상 포함합니다. 모델 선택은 train 내부 그룹 교차검증 AP로만 수행합니다.",
                          "Always includes a Dummy baseline. Model selection uses only group CV AP within training data.", language))
        with st.expander(_l("재현 설정", "Reproducibility settings", language)):
            seed = st.number_input("Random seed", min_value=0, max_value=2**31 - 1, value=42, step=1, key=scope + "_seed")
            resamples = st.selectbox(_l("그룹 bootstrap 반복수", "Group bootstrap resamples", language), [100, 200, 500, 1000], index=1, key=scope + "_resamples")
        settings = {"mode": mode, "threshold": float(threshold), "seed": int(seed), "bootstrap_resamples": resamples, "models": models}
        input_hash = sha256(data).hexdigest()
        source = "synthetic_demo" if st.session_state.get(scope + "_demo_origin") and method == "paste" else "user_csv"
        if source == "synthetic_demo":
            st.info(_l("이 CSV는 전부 가상입니다. 실제 물질의 독성시험 결과가 아닙니다.", "This CSV is entirely fictional; it contains no real substance test results.", language))
        if data:
            st.session_state[scope + "_draft_active"] = True
        if not data and not st.session_state.get(scope + "_draft_active") and previous:
            input_hash, source = previous[-1]["input_sha256"], previous[-1]["source"]
        st.session_state[scope + "_draft_fingerprint"] = validation_input_fingerprint(project.project_id, _compound(project), endpoint_key,
                                                                                     input_hash, settings, metadata, source) if data or previous else None
        action = _l("분류 성능 계산", "Evaluate classification", language) if mode == "predictions" else _l("ML 모델 비교 실행", "Compare ML models", language)
        if st.button(action, key=scope + "_run", type="primary", disabled=not data):
            try:
                run = execute_validation(project, endpoint_key, data, settings, metadata, source)
            except (ValueError, TypeError, KeyError, ImportError) as exc:
                st.error(_l("분석을 저장하지 않았습니다: ", "Analysis was not saved: ", language) + str(exc))
            else:
                st.session_state[scope + "_workbench_saved"] = run["run_id"]
                st.session_state[scope + "_results_saved"] = run["run_id"]
                st.success(_l("분석을 저장했습니다. 평가 입력과 R0–R5는 바꾸지 않았습니다.", "Analysis saved. Assessment inputs and R0–R5 are unchanged.", language))
        _render_saved(project, endpoint_key, language, "workbench")
