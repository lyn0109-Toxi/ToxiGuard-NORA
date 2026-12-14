"""Portable PNG summaries of source-table classification diagnostics."""
from __future__ import annotations

import io
import json
import math

from PIL import Image, ImageDraw, PngImagePlugin

from .toxicology_visuals import _font

BG, INK, MUTED, LINE = "#f3f7fb", "#18384b", "#60788b", "#d9e4ed"
TEAL, BLUE, AMBER = "#087f80", "#3871c1", "#a55e06"


def _l(ko, en, language):
    return en if language == "en" else ko


def _text(draw, xy, value, size=20, fill=INK, bold=False, width=None):
    value = str(value).replace("\n", " ")
    font = _font(size, bold)
    if width:
        while len(value) > 1 and draw.textlength(value, font=font) > width:
            value = value[:-2] + "…"
    draw.text(xy, value, font=font, fill=fill)


def _panel(draw, box, title):
    draw.rounded_rectangle(box, radius=20, fill="white", outline=LINE)
    _text(draw, (box[0] + 20, box[1] + 15), title, 23, bold=True)


def _chart(draw, box, title, points, x_key, y_key, *, color=BLUE, diagonal=False, xlabel="", ylabel=""):
    _panel(draw, box, title)
    x0, y0, x1, y1 = box[0]+70, box[1]+62, box[2]-30, box[3]-53
    for v in (0., .25, .5, .75, 1.):
        x, y = x0 + v*(x1-x0), y1-v*(y1-y0)
        draw.line((x, y0, x, y1), fill=LINE)
        draw.line((x0, y, x1, y), fill=LINE)
        _text(draw, (x-10, y1+8), f"{v:g}", 14, MUTED)
        _text(draw, (x0-37, y-8), f"{v:g}", 14, MUTED)
    if diagonal:
        draw.line((x0, y1, x1, y0), fill="#b9c7d5", width=2)
    plotted = []
    for point in points:
        a, b = point.get(x_key), point.get(y_key)
        if isinstance(a, (int, float)) and isinstance(b, (int, float)) and math.isfinite(a) and math.isfinite(b):
            plotted.append((x0 + max(0., min(1., a))*(x1-x0), y1-max(0., min(1., b))*(y1-y0)))
    if len(plotted) > 1:
        draw.line(plotted, fill=color, width=4)
    for x, y in plotted:
        draw.ellipse((x-4, y-4, x+4, y+4), fill=color)
    if not plotted:
        _text(draw, (x0+20, (y0+y1)/2), "Not estimable", 22, MUTED)
    _text(draw, ((x0+x1)/2-60, y1+30), xlabel, 15, MUTED)
    _text(draw, (x0-50, y0-25), ylabel, 15, MUTED)


def render_validation_png(report: dict, language: str = "ko") -> bytes:
    original = report
    if report.get("kind") == "benchmark":
        selected = next((m for m in report.get("models", []) if m.get("model_id") == report.get("selected_model")), None)
        if not selected:
            raise ValueError("A benchmark needs its development-selected model report.")
        report = {**selected["validation"], "model_name": selected.get("model_name", selected["model_id"]),
                  "source": original.get("source", ""), "dataset_sha256": original.get("dataset_sha256", "")}
    if not isinstance(report.get("metrics"), dict) or not isinstance(report.get("confusion"), dict):
        raise ValueError("A binary validation report is required.")
    canvas = Image.new("RGB", (1400, 1390), BG)
    draw = ImageDraw.Draw(canvas)
    draw.rectangle((0, 0, 1400, 133), fill=INK)
    _text(draw, (34, 20), "TOXIGUARD / CLASSIFICATION VALIDATION", 20, "#9ce0da")
    _text(draw, (34, 59), _l("독성 분류 · 통계 검증", "Toxicity classification · statistical review", language), 36, "white", True)
    synthetic = report.get("source") == "synthetic_demo" or original.get("source") == "synthetic_demo"
    badge = _l("가상 예제 · 실제 시험자료 아님", "SYNTHETIC EXAMPLE · no experimental data", language) if synthetic else _l("제공된 정답·예측값 분석 · 원출처 검토 필요", "Supplied labels and predictions · source review required", language)
    _text(draw, (34, 148), badge, 22, AMBER if synthetic else TEAL, True)
    _text(draw, (34, 181), f"n={report.get('n', '—')}   groups={report.get('group_count', '—')}   positive={report.get('positive_count', '—')}   threshold={report.get('threshold', '—')}", 19, MUTED)
    if report.get("model_name"):
        _text(draw, (780, 181), report["model_name"], 19, TEAL, width=580)
    cards = [("fnr", "FNR · 위음성률", "FNR · false negatives", AMBER),
             ("sensitivity", "민감도", "Sensitivity", TEAL),
             ("specificity", "특이도", "Specificity", BLUE),
             ("average_precision", "Average precision (AP)", "Average precision (AP)", BLUE)]
    for i, (key, ko, en, color) in enumerate(cards):
        x, y = 34+i*341, 226
        draw.rounded_rectangle((x, y, x+318, y+158), radius=18, fill="white", outline=LINE)
        _text(draw, (x+18, y+13), _l(ko, en, language), 20, color, True, width=285)
        metric = report["metrics"].get(key, {})
        value = metric.get("value")
        display = "—" if value is None else f"{value:.3f}" if key == "average_precision" else f"{100*value:.1f}%"
        _text(draw, (x+18, y+42), display, 40, INK, True)
        low, high = metric.get("ci_low"), metric.get("ci_high")
        ci = _l("95% 구간 미산출", "95% interval unavailable", language)
        if low is not None and high is not None:
            ci = f"95% CI {low:.3f}–{high:.3f}" if key == "average_precision" else f"95% CI {100*low:.1f}–{100*high:.1f}%"
        _text(draw, (x+18, y+104), ci, 17, MUTED, width=285)
        _text(draw, (x+18, y+130), f"denominator={metric.get('denominator', '—')}", 15, MUTED)
    box = (34, 408, 680, 785)
    _panel(draw, box, _l("혼동행렬 · 제공된 기준값 대비", "Confusion matrix · supplied reference", language))
    _text(draw, (175, 454), "Predicted 0", 20, MUTED)
    _text(draw, (410, 454), "Predicted 1", 20, MUTED)
    for row, col, key in ((0, 0, "tn"), (0, 1, "fp"), (1, 0, "fn"), (1, 1, "tp")):
        x, y = 167+col*237, 492+row*116
        draw.rounded_rectangle((x, y, x+215, y+99), radius=12, fill="#fff2d9" if key == "fn" else "#edf5fa")
        _text(draw, (x+15, y+8), key.upper(), 20, AMBER if key == "fn" else MUTED, True)
        _text(draw, (x+83, y+31), report["confusion"].get(key, "—"), 37, INK, True)
    _text(draw, (54, 527), "Ref 0", 21, MUTED)
    _text(draw, (54, 643), "Ref 1", 21, MUTED)
    curves = report.get("curves", {})
    auc = report["metrics"].get("roc_auc", {}).get("value")
    _chart(draw, (702, 408, 1366, 785), "ROC · AUROC " + (f"{auc:.3f}" if auc is not None else "—"), curves.get("roc", []), "fpr", "tpr", diagonal=True, xlabel="False positive rate", ylabel="Sensitivity")
    _chart(draw, (34, 807, 680, 1196), "Precision–recall · AP", curves.get("pr", []), "recall", "precision", color=TEAL, xlabel="Recall / sensitivity", ylabel="Precision")
    _chart(draw, (702, 807, 1366, 1196), _l("Calibration · 구간별 관측비율", "Calibration · binned observed rate", language), curves.get("calibration", []), "mean_probability", "observed_fraction", diagonal=True, xlabel="Mean prediction", ylabel="Observed positive")
    brier = report["metrics"].get("brier_score", {}).get("value")
    _text(draw, (34, 1221), "Brier score " + (f"{brier:.4f}" if brier is not None else "—") + "  ·  AP ≠ trapezoidal PR-AUC", 22, TEAL, True)
    _text(draw, (34, 1262), _l("구간은 독립 행 Wilson 또는 그룹 bootstrap입니다. 표본 부족·퇴화 구간은 미산출됩니다.", "Intervals: independent-row Wilson or whole-group bootstrap; insufficient/degenerate intervals are omitted.", language), 18, MUTED, width=1328)
    _text(draw, (34, 1298), _l("보정 완료·개별 물질 안전성·FDA 적격성·R0–R5 승격을 뜻하지 않습니다.", "Does not establish calibration, compound safety, FDA qualification or R0–R5 promotion.", language), 19, MUTED, width=1328)
    _text(draw, (34, 1340), "Dataset SHA256 " + str(original.get("dataset_sha256", report.get("dataset_sha256", "not supplied"))), 16, MUTED, width=1328)
    metadata = PngImagePlugin.PngInfo()
    metadata.add_text("Software", "ToxiGuard classification diagnostics 1.0")
    metadata.add_text("nora_validation", json.dumps(original, ensure_ascii=False, allow_nan=False, separators=(",", ":")))
    out = io.BytesIO()
    canvas.save(out, format="PNG", pnginfo=metadata)
    return out.getvalue()
