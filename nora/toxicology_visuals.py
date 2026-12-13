"""Source-linked scientific PNG/APNG summaries of retrieved toxicology data.

These figures are a display layer. They neither infer a toxicity diagnosis nor
calculate a human dose, NOAEL, study requirement or R0--R5 evidence role. Values
are shown in separate study cards so unlike metrics, units and contexts cannot
be mistaken for points on a common toxicity scale.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from functools import lru_cache
from io import BytesIO
import json
import math
from pathlib import Path
from typing import Any
import zipfile

from PIL import Image, ImageDraw, ImageFont, PngImagePlugin

from .endpoint_profiles import PROFILE_BY_KEY


ROOT = Path(__file__).resolve().parents[1]
ASSET_ROOT = ROOT / "assets" / "preclinical"
VISUAL_VERSION = "nora-source-toxicology-visual-1"
WIDTH, HEIGHT = 1200, 1560
BG = "#f3f7fa"
SURFACE = "#ffffff"
INK = "#153247"
MUTED = "#5d7382"
LINE = "#d7e5e9"
TEAL = "#087f78"
SOFT_TEAL = "#e8f5f1"
AMBER = "#946014"
SOFT_AMBER = "#fff3dc"
BLUE = "#286886"
SOFT_BLUE = "#eaf3fa"
RED = "#984856"
SOFT_RED = "#faedef"

METRIC_LABELS = {
    "NOAEL": ("무유해영향용량", "No observed adverse effect level"),
    "LOAEL": ("최소유해영향용량", "Lowest observed adverse effect level"),
    "LD50": ("급성 치사량 50%", "Median lethal dose"),
    "LC50": ("급성 치사농도 50%", "Median lethal concentration"),
    "IC50": ("시험계 50% 억제농도", "Half-maximal inhibition concentration"),
    "EC50": ("시험계 50% 반응농도", "Half-maximal effect concentration"),
    "BMDL": ("벤치마크 용량 하한", "Benchmark dose lower bound"),
}
COMPARATORS = {"=": "", ">": "> ", ">=": "≥ ", "<": "< ", "<=": "≤ ", "range": "", "approx": "≈ "}


def _l(ko: str, en: str, language: str) -> str:
    return en if language == "en" else ko


def _text(value: Any, *, limit: int = 240) -> str:
    return " ".join(str(value or "").replace("\x00", " ").split())[:limit]


def _records(items: Iterable[Any] | None) -> list[dict[str, Any]]:
    result = []
    for item in items or ():
        if hasattr(item, "to_dict"):
            item = item.to_dict()
        if isinstance(item, Mapping):
            result.append(dict(item))
    return result


@lru_cache(maxsize=40)
def _font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    # Streamlit Cloud installs fonts-nanum through the repository's packages.txt.
    # macOS and common Linux fallbacks keep local previews Unicode-capable.
    paths = [
        "/usr/share/fonts/truetype/nanum/NanumBarunGothicBold.ttf" if bold else "/usr/share/fonts/truetype/nanum/NanumBarunGothic.ttf",
        "/usr/share/fonts/truetype/nanum/NanumGothicBold.ttf" if bold else "/usr/share/fonts/truetype/nanum/NanumGothic.ttf",
        "/Library/Fonts/NanumBarunGothicBold.ttf" if bold else "/Library/Fonts/NanumBarunGothic.ttf",
        "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
        "/Library/Fonts/Arial Unicode.ttf",
        "/System/Library/Fonts/Supplemental/AppleGothic.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    for path in paths:
        if Path(path).is_file():
            try:
                return ImageFont.truetype(path, size=size)
            except OSError:
                continue
    return ImageFont.load_default(size=size)


def _fit(draw: ImageDraw.ImageDraw, text: str, width: int, size: int, *, bold: bool = False, minimum: int = 16):
    while size > minimum and draw.textlength(text, font=_font(size, bold)) > width:
        size -= 1
    return _font(size, bold)


def _wrapped(draw: ImageDraw.ImageDraw, text: str, width: int, font, max_lines: int = 2) -> list[str]:
    """Wrap at word boundaries, with a character fallback for Korean/long IDs."""
    remaining, lines = _text(text, limit=1500), []
    while remaining and len(lines) < max_lines:
        if draw.textlength(remaining, font=font) <= width:
            lines.append(remaining)
            remaining = ""
            break
        cut = 1
        while cut < len(remaining) and draw.textlength(remaining[:cut + 1], font=font) <= width:
            cut += 1
        boundary = remaining.rfind(" ", 0, cut + 1)
        if boundary > 0:
            cut = boundary
        lines.append(remaining[:cut].rstrip())
        remaining = remaining[cut:].lstrip()
    if remaining and lines:
        last = lines[-1]
        while last and draw.textlength(last + "…", font=font) > width:
            last = last[:-1]
        lines[-1] = last + "…"
    return lines


def _paragraph(draw, xy, text, width, *, size=22, fill=INK, bold=False, max_lines=2, line_height=None) -> int:
    font = _font(size, bold)
    lines = _wrapped(draw, text, width, font, max_lines)
    line_height = line_height or round(size * 1.42)
    for i, line in enumerate(lines):
        draw.text((xy[0], xy[1] + i * line_height), line, font=font, fill=fill)
    return len(lines) * line_height


def _pill(draw, xy, text, *, fill=SOFT_TEAL, ink=TEAL, size=19, padding=12):
    font = _font(size, True)
    width = math.ceil(draw.textlength(text, font=font)) + padding * 2
    height = size + 18
    draw.rounded_rectangle((xy[0], xy[1], xy[0] + width, xy[1] + height), radius=height // 2, fill=fill)
    draw.text((xy[0] + padding, xy[1] + 6), text, font=font, fill=ink)
    return width


def _panel(draw, box, *, fill=SURFACE, outline=LINE, radius=24, width=1):
    draw.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)


def _organ(canvas: Image.Image, endpoint_key: str, box: tuple[int, int, int, int]) -> None:
    path = ASSET_ROOT / f"{endpoint_key}.png"
    if not path.is_file():
        return
    with Image.open(path) as original:
        organ = original.convert("RGBA")
        # This is a deterministic display thumbnail of the existing artwork,
        # without modifying the original project asset.
        organ.thumbnail((box[2] - box[0], box[3] - box[1]), Image.Resampling.LANCZOS)
        x = box[0] + (box[2] - box[0] - organ.width) // 2
        y = box[1] + (box[3] - box[1] - organ.height) // 2
        canvas.alpha_composite(organ, (x, y))


def _scope(items: list[dict], endpoint_key: str) -> list[dict]:
    return [item for item in items if endpoint_key in item.get("endpoint_keys", ())]


def _numeric_text(row: Mapping[str, Any], language: str) -> str:
    text = _text(row.get("value_text"), limit=85)
    if not text:
        value = row.get("value")
        if type(value) in {int, float} and math.isfinite(value):
            text = str(value)
        elif all(type(row.get(key)) in {int, float} and math.isfinite(row[key]) for key in ("value_low", "value_high")):
            text = f"{row['value_low']}–{row['value_high']}"
    if not text:
        return _l("미확인", "Not available", language)
    prefix = COMPARATORS.get(str(row.get("comparator", "=")), "")
    return text if text.startswith((">", "<", "≥", "≤", "≈")) else prefix + text


def _context(row: Mapping[str, Any], language: str) -> list[tuple[str, str]]:
    unknown = _l("미확인", "Unknown", language)
    labels = (("species", "종·시험계", "Species / system"), ("route", "경로", "Route"), ("duration", "기간", "Duration"))
    return [(label_en if language == "en" else label_ko,
             unknown if not row.get(key) or row.get(key) in {"미확인", "unknown", "not_reported"} else _text(row[key], limit=64))
            for key, label_ko, label_en in labels]


def _source_title(row: Mapping[str, Any]) -> str:
    return _text(row.get("source_name") or "PubChem", limit=70)


def _source_refs(findings: list[dict], measurements: list[dict]) -> list[dict]:
    refs, seen = [], set()
    for row in [*measurements, *findings]:
        url = _text(row.get("source_url") or row.get("pubchem_url"), limit=1500)
        key = (_source_title(row), url)
        if key in seen:
            continue
        seen.add(key)
        refs.append({"ref": f"S{len(refs) + 1}", "source_name": _source_title(row), "source_url": url})
    return refs


def _ref_for(row: Mapping[str, Any], refs: list[dict]) -> str:
    key = (_source_title(row), _text(row.get("source_url") or row.get("pubchem_url"), limit=1500))
    return next((ref["ref"] for ref in refs if (ref["source_name"], ref["source_url"]) == key), "S?")


def _provenance(compound_name, cid, endpoint_key, findings, measurements, study_plan, language):
    return {
        "visual_version": VISUAL_VERSION, "compound_name": compound_name, "cid": cid,
        "endpoint_key": endpoint_key, "language": language,
        "findings": findings, "measurements": measurements, "study_plan": study_plan,
        "note": "Source-linked display only. No pooled toxicity score or inferred NOAEL/human dose.",
    }


def _png_info(payload: dict) -> PngImagePlugin.PngInfo:
    info = PngImagePlugin.PngInfo()
    info.add_text("Software", VISUAL_VERSION)
    # Preserve exact study values, comparators and full URLs in downloadable
    # scientific figures, even when a short source label is used on the canvas.
    info.add_text("nora_provenance", json.dumps(payload, ensure_ascii=False, sort_keys=True, allow_nan=False))
    return info


def _header(canvas, compound_name, cid, title, language):
    draw = ImageDraw.Draw(canvas)
    draw.rectangle((0, 0, WIDTH, 114), fill=INK)
    draw.text((34, 20), "TOXIGUARD  /  SOURCE TOXICOLOGY", font=_font(18, True), fill="#97dfd3")
    name = _text(compound_name, limit=180) or _l("성분 미입력", "Compound not entered", language)
    name_font = _fit(draw, name, WIDTH - 310, 33, bold=True, minimum=20)
    displayed_name = _wrapped(draw, name, WIDTH - 310, name_font, max_lines=1)
    draw.text((34, 51), displayed_name[0], font=name_font, fill="white")
    if cid is not None:
        draw.text((WIDTH - 255, 24), f"PubChem CID {cid}", font=_fit(draw, f"PubChem CID {cid}", 220, 20, minimum=14), fill="#d7e9ee")
    draw.text((WIDTH - 255, 58), _l("문헌·조건별 정보", "Source & study context", language), font=_font(18), fill="#d7e9ee")
    draw.text((34, 130), title, font=_fit(draw, title, WIDTH - 68, 31, bold=True, minimum=22), fill=INK)


def _direction_summary(findings: list[dict], language: str, *, has_measurements: bool = False):
    directions = {item.get("direction") for item in findings}
    if "mixed" in directions or {"reported_effect", "no_effect"}.issubset(directions):
        return _l("상반된 문헌 보고", "Mixed source reports", language), SOFT_AMBER, AMBER
    if "reported_effect" in directions:
        return _l("독성 영향의 문헌 언급", "Effect mentioned in sources", language), SOFT_RED, RED
    if "no_effect" in directions:
        return _l("시험 조건 내 무영향 보고", "No effect in stated conditions", language), SOFT_BLUE, BLUE
    if not findings and has_measurements:
        return _l("수치 원문 검토 필요", "Review value sources", language), SOFT_AMBER, AMBER
    return (_l("원문 검토 필요", "Source review needed", language), SOFT_AMBER, AMBER) if findings else (_l("자료 미확인", "No data identified", language), "#eef2f5", MUTED)


def _metric_card(draw, box, row, refs, language):
    x, y, right, bottom = box
    _panel(draw, box)
    metric = _text(row.get("metric"), limit=16) or "—"
    # Keep benchmark-response labels (for example BMDL5 versus BMDL10) visible.
    # The canonical metric remains the key for its plain-language descriptor.
    display_metric = _text(row.get("metric_label"), limit=40) or metric
    metric_font = _fit(draw, display_metric, right - x - 190, 27, bold=True, minimum=18)
    draw.text((x + 22, y + 15), _wrapped(draw, display_metric, right - x - 190, metric_font, max_lines=1)[0], font=metric_font, fill=TEAL)
    predicted = row.get("evidence_kind") == "predicted"
    _pill(draw, (right - 147, y + 14), _l("예측값", "Predicted", language) if predicted else _l("문헌 보고", "Reported", language),
          fill=SOFT_AMBER if predicted else SOFT_BLUE, ink=AMBER if predicted else BLUE, size=16)
    metric_label = METRIC_LABELS.get(metric, ("조건별 보고 수치", "Study-specific value"))[language == "en"]
    draw.text((x + 22, y + 49), metric_label, font=_fit(draw, metric_label, right - x - 44, 16, minimum=14), fill=MUTED)
    value = _numeric_text(row, language)
    draw.text((x + 22, y + 76), value, font=_fit(draw, value, right - x - 44, 43, bold=True, minimum=21), fill=INK)
    unit = _text(row.get("unit") or row.get("unit_text"), limit=65) or _l("단위 미확인", "Unit unknown", language)
    unit_font = _fit(draw, unit, right - x - 44, 21, minimum=15)
    draw.text((x + 22, y + 127), _wrapped(draw, unit, right - x - 44, unit_font, max_lines=1)[0], font=unit_font, fill=BLUE)
    conditions = " · ".join(value for _, value in _context(row, language))
    _paragraph(draw, (x + 22, y + 160), conditions, right - x - 44, size=17, fill=MUTED, max_lines=1)
    if not row.get("context_complete"):
        _pill(draw, (right - 147, y + 117), _l("조건 미확인", "Context missing", language), fill=SOFT_AMBER, ink=AMBER, size=12, padding=7)
    source = f"{_ref_for(row, refs)}  {_source_title(row)}"
    _paragraph(draw, (x + 22, bottom - 31), source, right - x - 44, size=15, fill=MUTED, max_lines=1)


def _study_label(item: Any, language: str) -> str:
    if isinstance(item, Mapping):
        return _text(item.get("title_en" if language == "en" else "title_ko") or item.get("title"), limit=200)
    return _text(item, limit=200)


def _study_reason(item: Any, language: str) -> str:
    if not isinstance(item, Mapping):
        return ""
    reason = _text(item.get("reason_en" if language == "en" else "reason_ko"), limit=500)
    missing = item.get("missing_context") or ()
    if missing:
        labels = {"modality": ("제품 유형", "product type"), "route": ("투여 경로", "route"),
                  "stage": ("개발 단계", "stage"), "duration": ("투여 기간", "duration")}
        missing_label = ", ".join(_l(*labels.get(str(key), (str(key), str(key))), language) for key in missing)
        reason = _l("미입력: ", "Missing: ", language) + missing_label + (" · " + reason if reason else "")
    return reason


def _study_status(item: Any, language: str) -> tuple[str, bool]:
    status = item.get("status") if isinstance(item, Mapping) else "planned"
    labels = {"context_needed": ("조건 입력 필요", "Context needed"),
              "review_first": ("우선 설계 검토", "Priority design review"),
              "data_review": ("자료 검토 후 설계", "Design after data review"),
              "planned": ("검토 초안", "Review draft")}
    return _l(*labels.get(status, labels["planned"]), language), status == "context_needed"


def _plans_for_endpoint(study_plan: Iterable[Any], endpoint_key: str) -> list[Any]:
    return [dict(item) if isinstance(item, Mapping) else item for item in study_plan
            if not isinstance(item, Mapping) or item.get("endpoint_key") in {None, endpoint_key}]


def _source_excerpt_panel(draw, findings, refs, language, phase, *, has_measurements=False):
    """Show exact short excerpts, not a synthesized positive/negative verdict."""
    _panel(draw, (34, 414, 1166, 679), outline=TEAL if phase == 0 else LINE, width=3 if phase == 0 else 1)
    draw.text((56, 430), _l("원문이 말하는 독성 정보", "Toxicology in source excerpts", language), font=_font(23, True), fill=INK)
    draw.text((728, 434), _l("발췌문 · 전체 문맥 확인", "Excerpts · review full context", language), font=_font(16), fill=AMBER)
    if not findings:
        _paragraph(draw, (56, 495), _l("이 항목에 연결된 독성 원문을 찾지 못했습니다.", "No source excerpt was identified for this domain.", language), 1060, size=25, fill=MUTED, max_lines=2)
        next_step = _l("수치 카드의 출처에서 원문과 시험 조건을 확인하세요.", "Verify the original study and conditions at the value-card sources.", language) if has_measurements else _l("새 원자료를 추가하면 수치와 함께 검토할 수 있습니다.", "Add original study data to review findings alongside the values.", language)
        _paragraph(draw, (56, 590), next_step, 1060, size=20, fill=MUTED, max_lines=2)
        return
    for index, row in enumerate(findings[:2]):
        x = 56 + index * 560
        if index:
            draw.line((596, 474, 596, 655), fill=LINE, width=1)
        heading = _text(row.get("heading"), limit=180) or _l("독성 원문", "Source toxicology", language)
        _paragraph(draw, (x, 475), heading, 520, size=16, fill=TEAL, bold=True, max_lines=1)
        excerpt = _text(row.get("text") or row.get("source_excerpt"), limit=1800)
        _paragraph(draw, (x, 508), excerpt or _l("본문 미확인", "Excerpt unavailable", language), 520, size=20, fill=INK, max_lines=4, line_height=28)
        label = _text(row.get("label_en" if language == "en" else "label_ko"), limit=60) or _l("원문 확인 필요", "Source review required", language)
        _paragraph(draw, (x, 639), f"{_ref_for(row, refs)}  {_source_title(row)} · {label}", 520, size=14, fill=MUTED, max_lines=1)


def _endpoint_canvas(compound_name, endpoint_key, findings, measurements, study_plan, cid, language, phase: int | None = None):
    profile = PROFILE_BY_KEY.get(endpoint_key)
    if profile is None:
        raise ValueError(f"Unknown toxicology endpoint: {endpoint_key}")
    canvas = Image.new("RGBA", (WIDTH, HEIGHT), BG)
    draw = ImageDraw.Draw(canvas)
    title = profile.en if language == "en" else profile.ko
    _header(canvas, compound_name, cid, title, language)
    refs = _source_refs(findings, measurements)

    # An organ illustration identifies the domain, not toxicity severity.
    _panel(draw, (34, 181, 1166, 390), outline=TEAL if phase == 0 else LINE, width=3 if phase == 0 else 1)
    _organ(canvas, endpoint_key, (48, 189, 242, 374))
    draw = ImageDraw.Draw(canvas)
    draw.text((270, 204), _l("확인된 자료", "Retrieved evidence", language), font=_font(21, True), fill=INK)
    draw.text((270, 239), f"{len(findings)}", font=_font(45, True), fill=TEAL)
    draw.text((332, 258), _l("원문 발췌", "source excerpts", language), font=_font(19), fill=MUTED)
    draw.text((592, 239), f"{len(measurements)}", font=_font(45, True), fill=BLUE)
    draw.text((654, 258), _l("조건별 수치", "study values", language), font=_font(19), fill=MUTED)
    status, fill, ink = _direction_summary(findings, language, has_measurements=bool(measurements))
    _pill(draw, (270, 307), status, fill=fill, ink=ink, size=18)
    _paragraph(draw, (270, 354), _l("색상·발췌 수는 독성 강도나 안전 점수가 아닙니다.", "Color and excerpt counts are not a toxicity or safety score.", language), 860, size=16, fill=MUTED, max_lines=1)

    _source_excerpt_panel(draw, findings, refs, language, phase, has_measurements=bool(measurements))
    draw.text((34, 704), _l("독성 지표 · 시험별 보고값", "Toxicology metrics · separate study values", language), font=_font(26, True), fill=INK)
    shown = measurements[:4]
    boxes = [(34, 748, 590, 973), (610, 748, 1166, 973), (34, 991, 590, 1216), (610, 991, 1166, 1216)]
    if not shown:
        _panel(draw, (34, 748, 1166, 1216), fill="#f8fafb", outline=BLUE if phase == 1 else LINE, width=3 if phase == 1 else 1)
        draw.text((76, 797), "NOAEL  —", font=_font(44, True), fill=MUTED)
        _paragraph(draw, (76, 871), _l("이 검색 자료에서 확인된 NOAEL 수치가 없습니다.", "No NOAEL value was identified in these search references.", language), 1020, size=27, fill=INK, max_lines=2)
        _paragraph(draw, (76, 968), _l("LD50·IC50·자료 없음으로 NOAEL을 만들지 않습니다.", "NOAEL is not inferred from LD50, IC50 or missing data.", language), 1020, size=22, fill=MUTED, max_lines=2)
        _paragraph(draw, (76, 1070), _l("원자료를 추가하거나 시험 조건을 확인하세요.", "Add original study data or verify study conditions.", language), 1020, size=22, fill=AMBER, max_lines=2)
    else:
        for box, row in zip(boxes, shown):
            _metric_card(draw, box, row, refs, language)
        if phase == 1:
            draw.rounded_rectangle((34, 748, 1166, 1216), radius=24, outline=BLUE, width=3)
        if len(shown) < 4:
            for box in boxes[len(shown):]:
                _panel(draw, box, fill="#f8fafb")
                draw.text((box[0] + 24, box[1] + 48), "—", font=_font(43, True), fill="#9cafba")
                _paragraph(draw, (box[0] + 24, box[1] + 114), _l("추가 보고 수치 없음", "No additional study value", language), box[2] - box[0] - 48, size=21, fill=MUTED, max_lines=2)
    suffix = _l(f"{len(shown)} / {len(measurements)}건 표시 · 서로 다른 조건의 수치는 합산하지 않습니다.", f"Showing {len(shown)} / {len(measurements)} values · different study conditions are not pooled.", language) if measurements else _l("미확인은 무독성 판정이 아닙니다.", "Missing data does not establish absence of toxicity.", language)
    if measurements and not any(row.get("metric") == "NOAEL" and row.get("evidence_kind") == "reported" for row in measurements):
        suffix = _l("문헌 보고 NOAEL 미확인 · ", "No reported NOAEL identified · ", language) + suffix
    _paragraph(draw, (34, 1228), suffix, 1132, size=16, fill=MUTED, max_lines=1)

    plans = list(study_plan)[:3]
    if not plans:
        plans = [_l("개발 목적·경로·노출 조건 입력", "Specify intended use, route and exposure", language),
                 _l("관련 NAM 모델·측정항목 적합성 검토", "Review relevant NAM models and readouts", language),
                 _l("원자료·대조군·재현성 확인", "Check original data, controls and reproducibility", language)]
    needs_context = any(_study_status(item, language)[1] for item in plans)
    panel_ink = AMBER if needs_context else TEAL
    _panel(draw, (34, 1273, 1166, 1449), fill=SOFT_AMBER if needs_context else SOFT_TEAL,
           outline=panel_ink if phase == 2 else "#e5d5b8" if needs_context else "#cde3de", width=3 if phase == 2 else 1)
    plan_heading = _l("다음 평가 후보 · 조건 입력 후 설계 검토", "Evaluation candidates · design review after context input", language) if needs_context else _l("다음 평가 계획 · 검토 초안", "Next evaluation plan · review draft", language)
    draw.text((56, 1290), plan_heading, font=_font(23, True), fill=panel_ink)
    column_width = 1100 // len(plans)
    for index, item in enumerate(plans):
        label = _study_label(item, language)
        reason = _study_reason(item, language)
        status_label, item_needs_context = _study_status(item, language)
        x = 56 + index * column_width
        _pill(draw, (x, 1330), status_label, fill="#f5dfb8" if item_needs_context else "#d5eee7", ink=AMBER if item_needs_context else TEAL, size=14, padding=9)
        _paragraph(draw, (x, 1373), label or "—", column_width - 30, size=18 if reason else 20, fill=INK, max_lines=1 if reason else 2)
        if reason:
            _paragraph(draw, (x, 1403), reason, column_width - 30, size=15, fill=AMBER if item_needs_context else MUTED, max_lines=2, line_height=20)

    _paragraph(draw, (34, 1464), _l("문헌자료 · 비교조건 확인 / 사람 안전용량·허가 판정으로 사용하지 않습니다.", "Source references · verify context / not a human safe dose or authorization decision.", language), 1132, size=16, fill=MUTED, max_lines=1)
    refs_text = "  |  ".join(f"{ref['ref']} {ref['source_name']}" for ref in refs[:4])
    _paragraph(draw, (34, 1495), refs_text or _l("출처 미확인", "Source not identified", language), 1132, size=15, fill=MUTED, max_lines=1)
    _paragraph(draw, (34, 1527), _l("원문·전체 출처 URL과 조건은 함께 제공되는 자료표 및 PNG 메타데이터에 보존됩니다.", "Full source URLs and study context are retained in the data table and PNG metadata.", language), 1132, size=14, fill=MUTED, max_lines=1)

    if phase is not None:
        # All values remain visible in every frame. A non-APNG viewer therefore
        # still sees a complete scientific figure rather than a hidden-data step.
        labels = [_l("1  원문과 독성 항목", "1  Source & endpoint", language), _l("2  조건별 보고 수치", "2  Study-specific values", language),
                  _l("3  다음 평가 계획", "3  Next evaluation plan", language), _l("4  출처·불확실성 확인", "4  Sources & uncertainty", language)]
        _pill(draw, (WIDTH - 350, 132), labels[phase], fill=SOFT_BLUE, ink=BLUE, size=16, padding=10)
        if phase == 3:
            draw.rounded_rectangle((25, 1457, 1175, 1552), radius=12, outline=AMBER, width=3)
    return canvas


def render_endpoint_png(compound_name: str, endpoint_key: str, findings: Iterable[Any] = (), measurements: Iterable[Any] = (),
                        study_plan: Iterable[Any] = (), *, cid: int | None = None, language: str = "ko") -> bytes:
    """Export a static, contextualized endpoint review figure (1200 × 1560)."""
    findings, measurements = _records(findings), _records(measurements)
    # Callers may pass the full compound corpus; do not mix other endpoints.
    findings = _scope(findings, endpoint_key)
    measurements = _scope(measurements, endpoint_key)
    plans = _plans_for_endpoint(study_plan, endpoint_key)
    canvas = _endpoint_canvas(compound_name, endpoint_key, findings, measurements, plans, cid, language)
    output = BytesIO()
    canvas.save(output, format="PNG", optimize=True, pnginfo=_png_info(_provenance(compound_name, cid, endpoint_key, findings, measurements, plans, language)))
    return output.getvalue()


def render_endpoint_apng(compound_name: str, endpoint_key: str, findings: Iterable[Any] = (), measurements: Iterable[Any] = (),
                         study_plan: Iterable[Any] = (), *, cid: int | None = None, language: str = "ko") -> bytes:
    """Four finite explanatory frames; callers must offer static/reduced-motion UI."""
    findings, measurements = _scope(_records(findings), endpoint_key), _scope(_records(measurements), endpoint_key)
    plans = _plans_for_endpoint(study_plan, endpoint_key)
    frames = [_endpoint_canvas(compound_name, endpoint_key, findings, measurements, plans, cid, language, phase) for phase in range(4)]
    output = BytesIO()
    frames[0].save(output, format="PNG", save_all=True, append_images=frames[1:],
                   duration=[1400, 1700, 1700, 2200], loop=1, disposal=0, blend=0,
                   pnginfo=_png_info(_provenance(compound_name, cid, endpoint_key, findings, measurements, plans, language)))
    return output.getvalue()


def render_toxicity_overview_png(compound_name: str, findings: Iterable[Any] = (), measurements: Iterable[Any] = (), *,
                                 cid: int | None = None, language: str = "ko") -> bytes:
    """Twelve organ/domain tiles encode evidence availability, never severity."""
    findings, measurements = _records(findings), _records(measurements)
    canvas = Image.new("RGBA", (WIDTH, 1324), BG)
    draw = ImageDraw.Draw(canvas)
    _header(canvas, compound_name, cid, _l("그림으로 보는 전임상 독성 근거", "Visual preclinical toxicology evidence", language), language)
    _paragraph(draw, (34, 178), _l("항목별 자료 유무 → 시험별 수치 → 다음 평가 계획", "Domain evidence → study-specific values → next evaluation plan", language), 1132, size=21, fill=MUTED, max_lines=1)
    for index, (key, profile) in enumerate(PROFILE_BY_KEY.items()):
        x, y = 34 + (index % 4) * 288, 225 + (index // 4) * 332
        f, m = _scope(findings, key), _scope(measurements, key)
        _panel(draw, (x, y, x + 268, y + 312), outline="#bbdbd4" if f else LINE)
        _organ(canvas, key, (x + 42, y + 9, x + 226, y + 159))
        draw = ImageDraw.Draw(canvas)
        title = profile.en if language == "en" else profile.ko
        _paragraph(draw, (x + 16, y + 164), title, 236, size=23 if language != "en" else 20, fill=INK, bold=True, max_lines=2)
        draw.text((x + 16, y + 226), _l(f"원문 {len(f)}건", f"Sources  {len(f)}", language), font=_font(19, True), fill=TEAL if f else MUTED)
        draw.text((x + 146, y + 226), _l(f"수치 {len(m)}건", f"Values  {len(m)}", language), font=_font(19, True), fill=BLUE if m else MUTED)
        state, fill, ink = _direction_summary(f, language, has_measurements=bool(m))
        _pill(draw, (x + 13, y + 265), state, fill=fill, ink=ink, size=14, padding=8)
    _paragraph(draw, (34, 1235), _l("색상과 개수는 자료 상태입니다. 독성 강도·안전 점수·규제 승인 등급이 아닙니다.", "Colors and counts describe evidence status, not toxicity severity, safety scores or regulatory approval.", language), 1132, size=17, fill=MUTED, max_lines=2)
    output = BytesIO()
    canvas.save(output, format="PNG", optimize=True, pnginfo=_png_info(_provenance(compound_name, cid, "all", findings, measurements, [], language)))
    return output.getvalue()


def build_visual_bundle(compound_name: str, findings: Iterable[Any] = (), measurements: Iterable[Any] = (),
                        study_plan: Iterable[Any] = (), *, cid: int | None = None, language: str = "ko") -> bytes:
    """A portable PNG package with the exact full source/measurement metadata."""
    findings, measurements, plans = _records(findings), _records(measurements), list(study_plan)
    output = BytesIO()
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("review_overview.png", render_toxicity_overview_png(compound_name, findings, measurements, cid=cid, language=language))
        for key in PROFILE_BY_KEY:
            selected_plans = [p for p in plans if not isinstance(p, Mapping) or p.get("endpoint_key") == key]
            archive.writestr(f"domains/{key}.png", render_endpoint_png(compound_name, key, findings, measurements, selected_plans, cid=cid, language=language))
        archive.writestr("source_data.json", json.dumps(_provenance(compound_name, cid, "all", findings, measurements, plans, language), ensure_ascii=False, indent=2, allow_nan=False))
    return output.getvalue()
