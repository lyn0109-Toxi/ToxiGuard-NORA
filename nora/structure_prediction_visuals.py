"""Portable figures for structure screening, separate from measured evidence."""
from __future__ import annotations

import io
import json
import math
from pathlib import Path

from PIL import Image, ImageDraw, PngImagePlugin

from .endpoint_profiles import PROFILE_BY_KEY
from .toxicology_visuals import _font


BG, INK, MUTED, LINE = "#f3f7fb", "#18384b", "#60788b", "#d9e4ed"
TEAL, BLUE, AMBER, GREY = "#087f80", "#3871c1", "#9d650e", "#77828c"
ASSET_ROOT = Path(__file__).resolve().parents[1] / "assets" / "preclinical"
VISUAL_VERSION = "nora-structure-visual-1"


def _l(ko, en, language):
    return en if language == "en" else ko


def _text(draw, xy, value, size=20, fill=INK, bold=False, width=None):
    value = " ".join(str(value or "").replace("\x00", " ").split())
    font = _font(size, bold)
    if width:
        while value and draw.textlength(value, font=font) > width:
            value = value[:-2] + "…" if len(value) > 2 else ""
    draw.text(xy, value, font=font, fill=fill)


def endpoint_label(row, language="ko"):
    profile = PROFILE_BY_KEY.get(row.get("key"))
    return (profile.en if language == "en" else profile.ko) if profile else str(row.get("endpoint_label", row.get("key", "")))


def score_text(row):
    score = row.get("score")
    return f"{score:.3f}" if type(score) in (int, float) and math.isfinite(score) else "—"


def reference_text(row, language="ko"):
    reference = row.get("reference_match") or {}
    if not reference.get("matched"):
        return _l("수록 참조구조 일치 없음", "No exact reference structure match", language)
    partition = {"train": _l("학습", "training", language), "calibration": _l("보정", "calibration", language),
                 "test": _l("시험", "test", language)}.get(reference.get("partition"), str(reference.get("partition") or ""))
    return _l("정규화 모구조 참조일치", "Standardized-parent reference match", language) + (" · " + partition if partition else "")


def applicability_text(row, language="ko"):
    application = row.get("applicability") or {}
    if application.get("exact_training_match"):
        return _l("학습구조와 일치 · 독립 시험 아님", "Training structure match · not independent testing", language)
    return {
        "inside": _l("학습구조 유사범위 안", "Within the training-similarity range", language),
        "outside": _l("학습구조 유사범위 밖", "Outside the training-similarity range", language),
    }.get(application.get("status"), _l("구조 유사범위 미확인", "Training-similarity range unavailable", language))


def unassessed_reason(row, language="ko"):
    reason = next(iter(row.get("limitations") or []), "")
    return {
        "no_packaged_model_for_endpoint": _l("지원 모델 없음", "No supported model", language),
        "unsupported_chemistry_no_model_inference": _l("구조 범위 미지원", "Unsupported chemistry", language),
        "model_data_unavailable_for_supported_endpoint": _l("모델 자료 미사용", "Model data unavailable", language),
        "packaged_model_failed_integrity_or_version_checks": _l("모델 검증 실패", "Model integrity/version failed", language),
        "outside_small_molecule_model_scope": _l("소분자 모델 범위 밖", "Outside small-molecule scope", language),
    }.get(reason, _l("미평가 사유 확인", "Review assessment limitation", language))


def _metric(metrics, key):
    value = metrics.get(key)
    if isinstance(value, dict):
        value = value.get("value")
    return f"{value:.3f}" if type(value) in (int, float) and math.isfinite(value) else "—"


def _percent(metrics, key):
    value = metrics.get(key)
    if isinstance(value, dict):
        value = value.get("value")
    return f"{100*value:.1f}%" if type(value) in (int, float) and math.isfinite(value) else "—"


def render_structure_endpoint_png(row, language="ko"):
    """A score card never represents patient incidence or confidence percent."""
    canvas = Image.new("RGB", (660, 660), "white")
    draw = ImageDraw.Draw(canvas)
    assessed = row.get("status") == "predicted"
    color = AMBER if row.get("classification") == "positive_model_class" else BLUE
    if not assessed:
        color = GREY
    draw.rounded_rectangle((1, 1, 658, 658), radius=24, outline=LINE, width=2)
    draw.rounded_rectangle((22, 22, 638, 91), radius=15, fill=INK if assessed else "#e9edf0")
    _text(draw, (40, 40), endpoint_label(row, language), 30, "white" if assessed else MUTED, True, 570)
    asset = ASSET_ROOT / (str(row.get("key")) + ".png") if row.get("key") in PROFILE_BY_KEY else None
    if asset is not None and asset.is_file():
        with Image.open(asset) as icon:
            icon = icon.convert("RGBA")
            icon.thumbnail((170, 170))
            canvas.paste(icon, (453, 110), icon)
    _text(draw, (34, 114), _l("모델 점수 (0–1)", "Model score (0–1)", language), 23, MUTED)
    _text(draw, (34, 149), score_text(row) if assessed else _l("미평가", "Not assessed", language), 59 if assessed else 40, color, True, 405)
    if not assessed:
        _text(draw, (34, 300), unassessed_reason(row, language), 25, GREY, True, 590)
        _text(draw, (34, 350), _l("독성 0 또는 안전 판정이 아닙니다.", "This does not mean zero toxicity or safety.", language), 21, MUTED, width=590)
    else:
        classification = _l("양성 모델 분류", "Positive model class", language) if row.get("classification") == "positive_model_class" else _l("음성 모델 분류", "Negative model class", language)
        _text(draw, (34, 226), classification + f" · threshold {row.get('threshold', '—')}", 22, color, True, 590)
        _text(draw, (34, 274), row.get("endpoint_label", ""), 20, MUTED, width=590)
        _text(draw, (34, 316), reference_text(row, language), 20, TEAL, True, 590)
        reference = row.get("reference_match") or {}
        labels = reference.get("reference_labels") or []
        _text(draw, (34, 350), (_l("참조 라벨: ", "Reference label: ", language) + ", ".join(map(str, labels))) if labels else _l("참조 라벨은 모델 점수와 별도입니다.", "Reference labels are separate from model scores.", language), 19, MUTED, width=590)
        _text(draw, (34, 391), applicability_text(row, language), 21, AMBER, True, 590)
        similarity = (row.get("applicability") or {}).get("nearest_similarity")
        similarity = f"{similarity:.3f}" if type(similarity) in (int, float) and math.isfinite(similarity) else "—"
        _text(draw, (34, 428), _l("가장 가까운 학습구조 유사도: ", "Nearest training similarity: ", language) + similarity, 19, MUTED, width=590)
        metrics = row.get("holdout_metrics") or {}
        _text(draw, (34, 469), _l("독립 시험집합 지표", "Held-out test-set metrics", language), 19, MUTED, True, 590)
        point_metrics = metrics.get("metrics", metrics)
        _text(draw, (34, 500), _l("민감도 ", "Sensitivity ", language) + _percent(point_metrics, "sensitivity") + " · " + _l("특이도 ", "Specificity ", language) + _percent(point_metrics, "specificity"), 21, INK, True, 590)
        _text(draw, (34, 535), _l("오탐률(FPR) ", "False positives (FPR) ", language) + _percent(point_metrics, "fpr") + " · AP " + _metric(point_metrics, "average_precision"), 20, AMBER, width=590)
        limited = row.get("model_validation_status") == "limited_internal_benchmark"
        high_false_positives = "high_heldout_false_positive_rate_at_prespecified_threshold" in (row.get("limitations") or [])
        badge = _l("높은 오탐 · screening 근거 제한", "High false positives · limited screening evidence", language) if high_false_positives else _l("검증 근거 제한 · 내부 벤치마크", "Limited validation · internal benchmark", language) if limited else _l("내부 벤치마크 · 외부 검증 필요", "Internal benchmark · external validation needed", language)
        _text(draw, (34, 572), badge, 20, AMBER, True, 590)
    draw.line((34, 610, 626, 610), fill=LINE, width=2)
    _text(draw, (34, 631), _l("개별 구조의 신뢰도 수치: 미산출", "Individual confidence: not quantified", language), 19, MUTED, width=590)
    output = io.BytesIO()
    canvas.save(output, format="PNG")
    return output.getvalue()


def render_structure_prediction_png(run, language="ko"):
    """Retain exact score/provenance metadata with a human-readable summary."""
    canvas = Image.new("RGB", (1500, 1700), BG)
    draw = ImageDraw.Draw(canvas)
    draw.rectangle((0, 0, 1500, 139), fill=INK)
    _text(draw, (34, 23), "TOXIGUARD / LOCAL STRUCTURE SCREENING", 22, "#9ce0da")
    _text(draw, (34, 65), _l("구조 기반 독성 예측", "Structure-based toxicity screening", language), 39, "white", True)
    _text(draw, (34, 155), _l("모델 분류 점수 · 환자 발생률·실측 독성값 아님", "Model classification scores · not patient incidence or measured toxicity", language), 25, AMBER, True, 1430)
    _text(draw, (34, 196), run.get("candidate_label") or run.get("compound_name") or run.get("run_id", ""), 25, INK, True, 1430)
    draw.rounded_rectangle((34, 245, 1466, 528), radius=22, fill="white", outline=LINE)
    try:
        from .structure_prediction import draw_structure_png
        image_bytes = draw_structure_png(run["structure"])
        with Image.open(io.BytesIO(image_bytes)) as molecule:
            molecule = molecule.convert("RGB")
            molecule.thumbnail((620, 250))
            canvas.paste(molecule, (52 + (620-molecule.width)//2, 260 + (250-molecule.height)//2))
    except (ImportError, ValueError, TypeError, KeyError):
        _text(draw, (70, 345), _l("2D 구조 미표시", "2D structure unavailable", language), 27, MUTED)
    structure = run.get("structure", {})
    _text(draw, (720, 275), _l("정규화 구조", "Normalized structure", language), 24, INK, True, 710)
    canonical = structure.get("canonical_smiles", "")
    for index in range(3):
        _text(draw, (720, 319 + 31*index), canonical[index*53:(index+1)*53], 20, MUTED, width=710)
    _text(draw, (720, 437), _l("식별자: ", "Structure ID: ", language) + str(structure.get("structure_id", "")), 18, MUTED, width=710)
    _text(draw, (720, 474), _l("이름은 사용자 표기이며 구조 동일성 보장이 아닙니다.", "A name is a user label, not proof of structural identity.", language), 17, MUTED, width=710)
    rows = run.get("report", {}).get("endpoints", [])
    modeled = [row for row in rows if row.get("status") == "predicted"]
    for index, row in enumerate(modeled[:3]):
        card = Image.open(io.BytesIO(render_structure_endpoint_png(row, language))).convert("RGB")
        card = card.resize((466, 466), Image.Resampling.LANCZOS)
        canvas.paste(card, (34 + 483*index, 552))
    _text(draw, (34, 1026), _l("미평가 항목", "Unassessed endpoints", language), 27, MUTED, True)
    unsupported = [row for row in rows if row.get("status") != "predicted"]
    for index, row in enumerate(unsupported):
        x, y = 34 + (index % 3)*483, 1081 + (index//3)*65
        draw.rounded_rectangle((x, y, x+466, y+51), radius=11, fill="#e7ecef")
        _text(draw, (x+15, y+13), endpoint_label(row, language) + " · " + unassessed_reason(row, language), 18, GREY, width=435)
    for index, text in enumerate([
        _l("음성 분류·낮은 점수·미평가는 안전성을 입증하지 않습니다.", "Negative classes, low scores and unassessed endpoints do not establish safety.", language),
        _l("신뢰도는 개별 발생확률로 정량화되지 않았습니다. 유사도는 적용성 보장의 대체값이 아닙니다.", "Individual confidence is not quantified. Structural similarity does not establish applicability.", language),
        _l("기존 참조 라벨과 신규 모델 추론을 구분합니다. 실측 NAM·R0–R5 승인에 자동 반영되지 않습니다.", "Reference labels and model inference are distinct. No automatic measured-NAM or R0–R5 adoption.", language),
    ]):
        _text(draw, (34, 1365 + 42*index), text, 21, MUTED, width=1430)
    _text(draw, (34, 1516), "Structure SHA256 " + str(run.get("structure_sha256", structure.get("structure_sha256", ""))), 17, MUTED, width=1430)
    _text(draw, (34, 1554), "Report SHA256 " + str(run.get("report_sha256", "")), 17, MUTED, width=1430)
    _text(draw, (34, 1592), str(run.get("run_id", "")) + " · " + str(run.get("created_at_utc", "")) + " · " + VISUAL_VERSION, 17, MUTED, width=1430)
    metadata = PngImagePlugin.PngInfo()
    metadata.add_text("nora_structure_prediction", json.dumps(run, ensure_ascii=False, sort_keys=True, allow_nan=False))
    metadata.add_text("visual_version", VISUAL_VERSION)
    output = io.BytesIO()
    canvas.save(output, format="PNG", pnginfo=metadata)
    return output.getvalue()
