"""One read-only projection for model diagnostics, accessible tables and PNGs.

Benchmark error rates describe a model's retained test set. They are never a
candidate's injury probability, confidence, measured toxicity or evidence role.
"""
from __future__ import annotations

from copy import deepcopy
import csv
from hashlib import sha256
import io
import json
import math

from PIL import Image, ImageDraw, PngImagePlugin

from .endpoint_profiles import PROFILE_BY_KEY
from .structure_prediction_visuals import _text, applicability_text, endpoint_label, unassessed_reason

SCHEMA = "ntr-model-diagnostics-1"
MODEL_ENDPOINTS = ("liver", "cardiac", "kidney")
METRICS = ("roc_auc", "sensitivity", "specificity", "fpr", "fnr", "brier_score", "ece")


def _json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(",", ":"))


def _number(value):
    return value if type(value) in {int, float} and math.isfinite(value) else None


def build_model_diagnostics(report: dict) -> dict:
    """Project the saved run, not today's models; never mutate or promote it."""
    if not isinstance(report, dict) or not isinstance(report.get("endpoints"), list):
        raise ValueError("A structure report with endpoint rows is required.")
    by_key = {}
    for row in report["endpoints"]:
        if not isinstance(row, dict) or row.get("key") not in PROFILE_BY_KEY or row["key"] in by_key:
            raise ValueError("Model diagnostics require unique supported endpoint keys.")
        by_key[row["key"]] = row
    rows = []
    for key in PROFILE_BY_KEY:
        original = by_key.get(key, {"key": key})
        predicted = key in MODEL_ENDPOINTS and original.get("status") == "predicted" and _number(original.get("score")) is not None
        holdout = original.get("holdout_metrics") or {}
        metrics = holdout.get("metrics", {}) if isinstance(holdout, dict) else {}
        points = {}
        for metric in METRICS:
            item = metrics.get(metric) or {}
            item = item if isinstance(item, dict) else {"value": item}
            points[metric] = {name: _number(item.get(name)) for name in ("value", "ci_low", "ci_high")}
        rows.append({"key": key, "status": "predicted" if predicted else "not_assessed",
                     "model_available": key in MODEL_ENDPOINTS,
                     "model_id": original.get("model_id") if predicted else None,
                     "model_version": original.get("model_version") if predicted else None,
                     "model_artifact_sha256": original.get("model_artifact_sha256") if predicted else None,
                     "score": _number(original.get("score")) if predicted else None,
                     "classification": original.get("classification") if predicted else "not_assessed",
                     "threshold": _number(original.get("threshold")) if predicted else None,
                     "internal_validation_status": original.get("model_validation_status", "not_characterized") if predicted else "not_assessed",
                     "external_validation_status": "not_established",
                     "test_n": holdout.get("n") if predicted and type(holdout.get("n")) is int else None,
                     "test_group_count": holdout.get("group_count") if predicted and type(holdout.get("group_count")) is int else None,
                     "metrics": points if predicted else {},
                     "applicability": deepcopy(original.get("applicability") or {}) if predicted else {},
                     "limitations": deepcopy(original.get("limitations") or ["no_packaged_model_for_endpoint"]),
                     "individual_confidence": "not_quantified", "probability_interval": None})
    result = {"schema_version": SCHEMA, "total_domains": len(PROFILE_BY_KEY),
              "packaged_model_count": len(MODEL_ENDPOINTS), "predicted_domain_count": sum(r["status"] == "predicted" for r in rows),
              "external_validation_status": "not_established", "rows": rows,
              "report_sha256": sha256(_json(report).encode()).hexdigest(),
              "interpretation": "Internal benchmark diagnostics, not candidate safety probability or individual confidence. No measured evidence or R0-R5 changes."}
    result["diagnostics_sha256"] = sha256(_json(result).encode()).hexdigest()
    return result


def _l(ko, en, language):
    return en if language == "en" else ko


def metric_text(row, metric, *, percent=False):
    value = (row.get("metrics", {}).get(metric) or {}).get("value")
    return "—" if _number(value) is None else f"{100 * value:.1f}%" if percent else f"{value:.3f}"


def diagnostic_table(data, language="ko") -> list[dict]:
    """Table and PNG use the exact same frozen projection."""
    result = []
    for row in data["rows"]:
        assessed = row["status"] == "predicted"
        result.append({
            _l("영역", "Domain", language): endpoint_label(row, language),
            _l("모델 분류", "Model class", language): _l("양성", "Positive", language) if assessed and row["classification"] == "positive_model_class" else _l("음성", "Negative", language) if assessed else _l("미평가", "Not assessed", language),
            _l("모델 점수", "Model score", language): f"{row['score']:.3f}" if assessed else "—",
            _l("내부검증", "Internal validation", language): _l("제한된 내부 벤치마크", "Limited internal benchmark", language) if assessed else "—",
            _l("외부검증", "External validation", language): _l("미확립", "Not established", language),
            "test n": row["test_n"], "AUROC": metric_text(row, "roc_auc"),
            "FPR": metric_text(row, "fpr", percent=True), "FNR": metric_text(row, "fnr", percent=True),
            _l("적용범위 진단", "Scope diagnostic", language): applicability_text(row, language) if assessed else unassessed_reason(row, language),
            _l("개별 신뢰도", "Individual confidence", language): _l("미산출", "Not quantified", language)})
    return result


def model_diagnostics_json(data) -> bytes:
    return (_json(data) + "\n").encode()


def model_diagnostics_csv(data, language="ko") -> bytes:
    table = diagnostic_table(data, language)
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=list(table[0]))
    writer.writeheader(); writer.writerows(table)
    return output.getvalue().encode("utf-8-sig")


def render_model_diagnostics_png(data, language="ko") -> bytes:
    """Visible candidate classes + benchmark errors, with exact JSON metadata."""
    canvas = Image.new("RGB", (1320, 810), "#f3f7fb")
    draw = ImageDraw.Draw(canvas)
    _text(draw, (32, 24), _l("모델 분류와 검증 수준", "Model classes and validation level", language), 34, "#18384b", True, 1256)
    _text(draw, (32, 78), _l(f"12개 영역 중 모델 3개 · 이번 구조 {data['predicted_domain_count']}개 예측", f"3 models / 12 domains · {data['predicted_domain_count']} predicted for this structure", language), 24, "#18384b", width=1256)
    _text(draw, (32, 120), _l("점수 ≠ 안전확률 · 외부검증 미확립 · 개별 신뢰도 미산출", "Score is not safety probability · External validation not established · No individual confidence", language), 22, "#9d650e", True, 1256)
    for index, row in enumerate(r for r in data["rows"] if r["key"] in MODEL_ENDPOINTS):
        x = 32 + index * 428
        draw.rounded_rectangle((x, 174, x + 400, 642), radius=18, fill="white", outline="#d9e4ed", width=2)
        _text(draw, (x + 20, 194), endpoint_label(row, language), 29, "#18384b", True, 360)
        assessed = row["status"] == "predicted"
        label = _l("양성 모델 분류", "Positive model class", language) if row["classification"] == "positive_model_class" else _l("음성 모델 분류", "Negative model class", language)
        _text(draw, (x + 20, 247), label if assessed else _l("미평가", "Not assessed", language), 25, "#9d650e" if assessed else "#60788b", True, 360)
        if not assessed:
            _text(draw, (x + 20, 304), unassessed_reason(row, language), 20, "#60788b", width=360)
            _text(draw, (x + 20, 350), _l("독성 0을 뜻하지 않습니다.", "Does not mean zero toxicity.", language), 20, "#60788b", width=360)
            continue
        _text(draw, (x + 20, 292), _l("모델 점수 ", "Model score ", language) + f"{row['score']:.3f} · cut {row['threshold']}", 21, "#18384b", width=360)
        _text(draw, (x + 20, 337), _l("내부 벤치마크", "Internal benchmark", language) + f" · test n={row['test_n'] or '—'}", 20, "#60788b", width=360)
        _text(draw, (x + 20, 381), "FPR " + metric_text(row, "fpr", percent=True), 31, "#9d650e", True, 360)
        _text(draw, (x + 20, 430), "FNR " + metric_text(row, "fnr", percent=True), 27, "#18384b", True, 360)
        _text(draw, (x + 20, 477), "AUROC " + metric_text(row, "roc_auc"), 22, "#18384b", width=360)
        _text(draw, (x + 20, 523), applicability_text(row, language), 19, "#9d650e", width=360)
        _text(draw, (x + 20, 566), _l("외부검증 미확립", "External validation: not established", language), 18, "#60788b", width=360)
        _text(draw, (x + 20, 600), _l("개별 신뢰도 미산출", "Individual confidence: not quantified", language), 18, "#60788b", width=360)
    _text(draw, (32, 670), _l("FPR: 참조 음성 중 오탐 · FNR: 참조 양성 중 누락 (해당 내부 test 기준)", "FPR: false positives among reference negatives · FNR: missed reference positives (internal test)", language), 21, "#18384b", width=1256)
    _text(draw, (32, 710), _l("다른 9개 영역은 미평가입니다. 유사도·음성 분류는 안전성의 증거가 아닙니다.", "Other 9 domains are not assessed. Similarity and negative classes do not establish safety.", language), 21, "#60788b", width=1256)
    _text(draw, (32, 758), "SHA256 " + data["diagnostics_sha256"][:32] + " · " + SCHEMA, 17, "#60788b", width=1256)
    metadata = PngImagePlugin.PngInfo()
    metadata.add_text("ntr_model_diagnostics", _json(data))
    output = io.BytesIO(); canvas.save(output, format="PNG", pnginfo=metadata)
    return output.getvalue()
