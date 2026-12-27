"""Session-only semantic corpus workbench; never writes evidence or R0--R5."""
from __future__ import annotations

from hashlib import sha256
import json

import pandas as pd
import streamlit as st

from .translated_widgets import translated_choice
from .semantic_evaluation import (
    MAX_CORPUS_BYTES, DEFAULT_CORPUS_PATH, evaluate_semantic_corpus,
    parse_semantic_corpus, semantic_report_csv_bytes, semantic_report_json_bytes,
)

KIND_LABELS = {
    "eligibility_criteria": ("선정·제외 조건", "Eligibility"),
    "protocol": ("시험 계획", "Protocol"),
    "missing_information": ("자료 미확보", "Missing information"),
    "regulatory_reference": ("규제 참고", "Regulatory reference"),
    "pharmacology": ("표적 약리", "Pharmacology"),
    "reported_toxicology": ("보고된 독성 수치", "Reported toxicology"),
    "reported_safety_observation": ("보고된 안전성 관찰", "Reported safety observation"),
    "clinical_safety_notice": ("임상 안전성 안내", "Clinical safety notice"),
    "unclassified": ("판단 보류", "Abstained"),
}
STATUS_LABELS = {
    "guard_failed": ("보호조건 실패", "Guard failure"),
    "reference_mismatches": ("기준과 불일치", "Reference mismatches"),
    "draft_reference_match": ("초안 기준과 일치", "Matches draft references"),
    "declared_reference_match": ("업로드 판정 기준과 일치", "Matches declared references"),
}
SOURCE_LABELS = {
    "draft": ("초안 예제", "Draft example"),
    "upload": ("JSON 업로드", "Upload JSON"),
    "paste": ("JSON 붙여넣기", "Paste JSON"),
}
PARTITION_LABELS = {
    "development": ("개발·회귀", "Development/regression"),
    "evaluation": ("미사용 평가집 선언", "Declared unused evaluation"),
}


def _l(ko, en, language):
    return en if language == "en" else ko


def _percent(value):
    return "—" if value is None else f"{value:.1%}"


def _sync_localized_choice(widget_key, options, labels, *, language_changed):
    """Keep canonical IDs and explicitly update translated frontend strings."""
    if widget_key not in st.session_state:
        return
    value = st.session_state[widget_key]
    canonical = value if value in options else next(
        (option for option in options if value in labels[option]), options[0])
    # Streamlit transports formatted strings for radio/selectbox widgets. Their
    # ID and canonical value can stay unchanged across a language switch, so a
    # programmatic assignment tells the frontend to adopt the translated label.
    if language_changed or value != canonical:
        st.session_state[widget_key] = canonical


def render_semantic_evaluation_report(report: dict, *, language="ko", key_prefix="semantic_eval_report") -> None:
    """Render only an already calculated report; no project adoption control."""
    l = lambda ko, en: _l(ko, en, language)
    m, checks = report["metrics"], report["checks"]
    draft = report["label_status"] == "draft_reference"
    st.warning(l("초안 기준 라벨입니다. 독성학자 판정·과학적 검증은 미확립입니다.",
                 "Draft reference labels; toxicologist adjudication and scientific validation are not established.") if draft else
               l("전문가 판정은 업로드 파일의 선언입니다. 신원·전문성·독립성 또는 미사용 평가집을 실사한 결과가 아닙니다.",
                 "Expert adjudication is declared by the uploaded file. Reviewer credentials, independence and unused status are not independently verified."))
    st.caption(l(f"{report['n']}개 구간 · {report['group_count']}개 선언 그룹 · {report['partition']} · {report['router_version']}",
                 f"{report['n']} passages · {report['group_count']} declared groups · {report['partition']} · {report['router_version']}"))
    comparison_label = _l(*STATUS_LABELS[report["evaluation_status"]], language)
    st.caption(l(f"실행 완료 · {comparison_label} · 전문가 검증: 미확립",
                 f"Execution completed · {comparison_label} · expert validation: not established"))
    synthetic_count = sum(row["material_type"] == "synthetic" for row in report["cases"])
    if synthetic_count:
        st.caption(l(f"합성 소프트웨어 사례 {synthetic_count}개 포함 · 실제 시험 관찰이 아닙니다.",
                     f"Contains {synthetic_count} synthetic software cases; these are not real study observations."))
    cols = st.columns(4)
    for col, title, value in zip(cols,
            (l("종류 일치", "Kind agreement"), l("판단 보류", "Abstention"), l("정량 레코드 재현", "Numeric exact recall"), l("금지 전환", "Forbidden promotions")),
            (_percent(m["kind_agreement"]), _percent(m["abstention_rate"]), _percent(m["numeric"]["recall"]), str(checks["forbidden_promotion_count"]))):
        col.metric(title, value)
    if checks["output_schema_passed"] and not checks["forbidden_promotion_count"]:
        st.success(l("출력 형식·금지 승격 검사 통과", "Output schema and promotion guards passed"))
    else:
        st.error(l("출력 형식 또는 금지 승격 검사 실패", "Output schema or promotion guard failed"))
    st.caption(l(f"기준과 다른 사례 {checks['case_failures']}개 · 출력 오류 {m['output_error_count']}개 · 엄격한 전체 일치 {_percent(m['strict_case_agreement'])}",
                 f"Reference mismatches: {checks['case_failures']} · output errors: {m['output_error_count']} · strict case agreement {_percent(m['strict_case_agreement'])}"))
    supported = [row for row in report["per_class"] if row["support"] or row["predicted"]]
    display = [{"kind": _l(*KIND_LABELS[row["kind"]], language), **{k: row[k] for k in ("support", "predicted", "precision", "recall", "abstained")}} for row in supported]
    if display:
        st.dataframe(pd.DataFrame(display), hide_index=True, width="stretch")
        st.bar_chart(pd.DataFrame(display).set_index("kind")[["precision", "recall"]], height=230,
                     stack=False, y_label="Precision / recall (0–1)",
                     alt=l("문장 종류별 precision과 recall을 나란히 비교합니다.",
                           "Passage-kind precision and recall shown side by side."))
    st.caption(l("분모가 없는 지표는 —/빈칸입니다. precision·recall은 구간 종류의 소프트웨어 분류 성능이며 독성 예측 성능이 아닙니다.",
                 "Undefined denominators remain blank. Precision/recall measure software passage routing, not toxicity prediction."))
    with st.expander(l("정량값·단위·한정어·출처 확인", "Numbers, units, qualifiers and source alignment")):
        n = m["numeric"]
        st.caption(l(f"기준 {n['expected']} · 출력 {n['predicted']} · 완전 일치 {n['exact_matches']} · 미추출 {n['missing']} · 추가 {n['extra']}",
                     f"Reference {n['expected']} · output {n['predicted']} · exact {n['exact_matches']} · missing {n['missing']} · extra {n['extra']}"))
        st.dataframe(pd.DataFrame([{"field": field, **values} for field, values in n["field_checks"].items()]), hide_index=True, width="stretch")
        st.caption(l("같은 지표로 연결된 레코드의 필드 검사입니다. 미추출·추가 레코드는 별도 집계합니다. 단위 환산이나 부등호 제거는 하지 않습니다.",
                     "Fields are checked on aligned same-metric records; missing/extra records are separate. Units and bounds are retained without conversion."))
    failures = [row for row in report["cases"] if not row["passed"]]
    st.subheader(l("오류 확인", "Inspect mismatches"))
    if not failures:
        st.info(l("선택한 기준 사례와 모두 일치합니다. 과학적·외부 검증 완료를 뜻하지 않습니다.",
                  "All selected reference cases match. This does not establish scientific or external validation."))
    else:
        st.dataframe(pd.DataFrame([{"case_id": r["case_id"], "reference": r["reference"]["kind"], "predicted": r["predicted_kind"],
                                    "mismatch_fields": ", ".join(dict.fromkeys(e["field"] for e in r["errors"])),
                                    "forbidden": ", ".join(r["forbidden_promotions"])} for r in failures]), hide_index=True, width="stretch")
        selected = st.selectbox(l("확인할 사례", "Case to inspect"), [r["case_id"] for r in failures], key=key_prefix + "_case")
        row = next(r for r in failures if r["case_id"] == selected)
        st.code(row["text"], language=None)
        with st.expander(l("기준·출력·차이", "Reference, output and differences")):
            st.json({key: row[key] for key in ("source", "reference", "prediction", "errors", "forbidden_promotions")})
    with st.expander(l("내보내기·재현 정보", "Downloads and reproducibility")):
        st.download_button(l("평가 JSON", "Evaluation JSON"), semantic_report_json_bytes(report), file_name="semantic_evaluation.json", mime="application/json", key=key_prefix + "_json")
        st.download_button(l("종류별 지표 CSV", "Per-kind metrics CSV"), semantic_report_csv_bytes(report, table="metrics"), file_name="semantic_metrics.csv", mime="text/csv", key=key_prefix + "_metrics")
        st.download_button(l("사례·오류 CSV", "Cases and mismatches CSV"), semantic_report_csv_bytes(report), file_name="semantic_cases.csv", mime="text/csv", key=key_prefix + "_cases")
        st.json({key: report[key] for key in ("corpus_id", "corpus_version", "corpus_sha256", "report_sha256", "router_version", "extractor_version", "reference_status", "split_policy", "expert_validation_complete")})
    st.caption(l("평가는 현재 세션에만 보관됩니다. 프로젝트 근거·전문가 승인·R0–R5를 변경하지 않습니다.",
                 "Evaluation stays in this session; project evidence, expert approval and R0–R5 are unchanged."))


def render_semantic_evaluation_workbench(*, language="ko", key_prefix="semantic_evaluation", key=None) -> None:
    """Standalone root integration entry point; does not need a ProjectBundle."""
    if key is not None:
        key_prefix = key
    l = lambda ko, en: _l(ko, en, language)
    language_key = key_prefix + "_widget_language"
    language_changed = st.session_state.get(language_key) != language
    st.session_state[language_key] = language
    st.subheader(l("근거 의미 평가", "Evidence meaning evaluation"))
    st.caption(l("원문 구간 → 종류·정량 추출 → 기준과 비교. 초기 예제는 전문가 판정 전의 합성 회귀자료입니다.",
                 "Passage → routing/numeric extraction → reference comparison. The starter corpus is synthetic draft regression data."))
    options = list(SOURCE_LABELS)
    _sync_localized_choice(key_prefix + "_source", options, SOURCE_LABELS, language_changed=language_changed)
    source = translated_choice(st.radio, l("평가 자료", "Corpus input"), options, horizontal=True,
                      format_func=lambda x: _l(*SOURCE_LABELS[x], language), key=key_prefix + "_source")
    raw = None
    if source == "draft":
        raw = DEFAULT_CORPUS_PATH.read_bytes()
        st.download_button(l("입력 JSON 양식·초안 예제", "Corpus template and draft example"), raw,
                           file_name="draft_semantic_corpus.json", mime="application/json", key=key_prefix + "_template")
    elif source == "upload":
        uploaded = st.file_uploader(l("의미 평가 corpus JSON", "Semantic corpus JSON"), type=["json"], key=key_prefix + "_upload")
        if uploaded is not None:
            if uploaded.size > MAX_CORPUS_BYTES:
                st.error(l("최대 2 MB입니다.", "Maximum 2 MB."))
            else:
                raw = uploaded.getvalue()
    else:
        text = st.text_area(l("Corpus JSON", "Corpus JSON"), height=130, key=key_prefix + "_paste", max_chars=MAX_CORPUS_BYTES)
        raw = text.encode("utf-8") if text else None
    if not raw:
        st.session_state.pop(key_prefix + "_report", None)
        st.info(l("JSON을 입력하면 스키마와 검토·분할 선언을 확인합니다.", "Supply JSON to check the schema, reviews and split declarations."))
        return
    try:
        corpus = parse_semantic_corpus(raw)
    except ValueError as exc:
        st.session_state.pop(key_prefix + "_report", None)
        st.error(l("평가 자료를 읽을 수 없습니다: ", "Corpus rejected: ") + str(exc))
        return
    partitions = [p for p in ("development", "evaluation") if any(c["partition"] == p for c in corpus["cases"])]
    _sync_localized_choice(key_prefix + "_partition", partitions, PARTITION_LABELS, language_changed=language_changed)
    partition = translated_choice(st.selectbox, l("분리된 평가 집합", "Separate partition"), partitions,
                             format_func=lambda p: _l(*PARTITION_LABELS[p], language), key=key_prefix + "_partition")
    fingerprint = sha256(raw + partition.encode()).hexdigest()
    if st.session_state.get(key_prefix + "_fingerprint") != fingerprint:
        st.session_state.pop(key_prefix + "_report", None)
    st.session_state[key_prefix + "_fingerprint"] = fingerprint
    st.caption(l(f"{corpus['corpus_id']} · {corpus['version']} · {sum(c['partition'] == partition for c in corpus['cases'])}개 구간 · {corpus['label_status']}",
                 f"{corpus['corpus_id']} · {corpus['version']} · {sum(c['partition'] == partition for c in corpus['cases'])} passages · {corpus['label_status']}"))
    if st.button(l("의미 분류 평가 실행", "Evaluate source meaning"), key=key_prefix + "_run", type="primary"):
        try:
            st.session_state[key_prefix + "_report"] = evaluate_semantic_corpus(corpus, partition=partition)
        except ValueError as exc:
            st.session_state.pop(key_prefix + "_report", None)
            st.error(l("평가 실패: ", "Evaluation failed: ") + str(exc))
    report = st.session_state.get(key_prefix + "_report")
    if isinstance(report, dict):
        render_semantic_evaluation_report(report, language=language, key_prefix=key_prefix + "_result")
