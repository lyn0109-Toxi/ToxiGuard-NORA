"""Customer graphics from one source-linked case snapshot.

This module renders evidence, not toxicity diagnoses. It never invents missing
concentrations, derives a safe dose, or promotes an evidence role. The PDF and
PNG use the same drawing scene; JSON retains the complete reviewed snapshot.
"""
from __future__ import annotations

from functools import lru_cache
from hashlib import sha256
from html import escape
import csv
import io
import json
import math
import re
from pathlib import Path
from urllib.parse import urlsplit

from PIL import Image, ImageDraw, ImageFont, PngImagePlugin
from reportlab.lib.colors import toColor as HexColor
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

from .endpoint_profiles import PROFILE_BY_KEY

SCHEMA = "ntr-case-summary-1"
REPORT_VERSION = "ntr-customer-case-1.1"
MAX_SUMMARY_BYTES = 2_000_000
W, H = 842, 595
INK, MUTED, BG, LINE = "#193c4c", "#637585", "#f1f5f8", "#dbe4eb"
BLUE, TEAL, AMBER = "#356ab2", "#087e83", "#a66a12"
ASSETS = Path(__file__).resolve().parents[1] / "assets" / "preclinical"
PAGES = ("organs", "summary", "plan", "review")
FONT_ROOT = Path(__file__).resolve().parents[1] / "assets" / "fonts" / "nanumgothic"
_FONT_ASSETS = (
    ("NTRCaseNanumRegular76f45e", "NanumGothic-Regular.ttf", "76f45ef4a6bcff344c837c95a7dcc26e017e38b5846d5ae0cdcb5b86be2e2d31"),
    ("NTRCaseNanumBoldf96298", "NanumGothic-Bold.ttf", "f96298f9fb18e364d2370f4c3ce948ac67a2b61af992d7234bc15c42b033c674"),
    ("NTRCaseNotoSansb85c38", "NotoSans-Regular.ttf", "b85c38ecea8a7cfb39c24e395a4007474fa5a4fc864f6ee33309eb4948d232d5"),
)


def _l(ko, en, language):
    return en if language == "en" else ko


def _clean(value, limit=8000):
    return " ".join(str(value if value is not None else "").replace("\x00", " ").split())[:limit]


def validate_customer_case_summary(summary: dict) -> dict:
    if not isinstance(summary, dict) or summary.get("schema_version") != SCHEMA:
        raise ValueError("Unsupported customer case summary schema")
    try:
        payload = json.dumps(summary, ensure_ascii=False, sort_keys=True, allow_nan=False).encode("utf-8")
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("Case summary must contain finite JSON values") from exc
    if len(payload) > MAX_SUMMARY_BYTES:
        raise ValueError("Customer case snapshot exceeds 2 MB; narrow the evidence selection")
    result = json.loads(payload)
    endpoints = result.get("endpoints")
    if not isinstance(endpoints, list) or len(endpoints) > 12:
        raise ValueError("Case endpoints must be a list of at most 12 domains")
    keys = [row.get("key") for row in endpoints if isinstance(row, dict)]
    if len(keys) != len(endpoints) or len(set(keys)) != len(keys) or any(key not in PROFILE_BY_KEY for key in keys):
        raise ValueError("Case endpoint identities are invalid or duplicated")
    sources = result.get("sources", [])
    if not isinstance(sources, list) or len(sources) > 1024 or any(not isinstance(x, dict) for x in sources):
        raise ValueError("Case sources must be a bounded list")
    source_ids=[x.get("source_id") for x in sources]
    if any(not isinstance(x,str) or not x for x in source_ids) or len(set(source_ids))!=len(source_ids):
        raise ValueError("Case source identities must be present and unique")
    for endpoint in endpoints:
        for field in ("observations", "numeric_values", "gaps", "next_actions"):
            rows = endpoint.get(field, [])
            if not isinstance(rows, list) or len(rows) > 512:
                raise ValueError("Case endpoint facts exceed the report limits")
            if field in {"observations", "numeric_values"} and any(not isinstance(x, dict) for x in rows):
                raise ValueError("Case facts must be objects")
            if field in {"gaps", "next_actions"} and any(not isinstance(x, str) for x in rows):
                raise ValueError("Case gaps and actions must be text")
    for field in ("study_plan", "pharmacology_values", "unresolved_values"):
        rows=result.get(field, [])
        if not isinstance(rows, list) or len(rows)>512 or any(not isinstance(x,dict) for x in rows):
            raise ValueError("Case plans and pharmacology facts must be bounded object lists")
    if not isinstance(result.get("counts", {}), dict) or not isinstance(result.get("compound", {}), dict):
        raise ValueError("Case identity and counts must be objects")
    if any(value is not None and (type(value) is not int or value<0) for value in result.get("counts",{}).values()):
        raise ValueError("Case counts must be nonnegative integers or unknown")
    return result


def _frozen(summary):
    return json.dumps(validate_customer_case_summary(summary), ensure_ascii=False, sort_keys=True, allow_nan=False)


def customer_case_digest(summary: dict) -> str:
    return sha256(_frozen(summary).encode()).hexdigest()


def _source_numbers(summary):
    return {str(item.get("source_id")): index + 1 for index, item in enumerate(summary.get("sources", []))}


def source_reference_text(fact, summary, language="ko"):
    numbers = _source_numbers(summary)
    ids = fact.get("source_ids") or fact.get("source_finding_ids") or []
    if isinstance(ids, str):
        ids = [ids]
    refs = list(dict.fromkeys(numbers[str(identifier)] for identifier in ids if str(identifier) in numbers))
    return (_l("출처 ", "Sources ", language) + ", ".join(map(str, refs))) if refs else _l("출처 연결 확인 필요", "Source link needs review", language)


def numeric_value_text(row: dict, language="ko") -> str:
    """Preserve source qualifiers; no rounding to an apparent safe threshold."""
    original = row.get("value_text")
    if original is not None and str(original).strip():
        value = _clean(original, 180)
    else:
        raw = row.get("value")
        if type(raw) not in (int, float) or isinstance(raw,float) and not math.isfinite(raw):
            return "—"
        value = str(raw) if isinstance(raw, int) else format(raw, ".12g")
    comparator = str(row.get("comparator") or "")
    prefix = {"approx": _l("약 ","≈ ",language), "<": "< ", "<=": "≤ ", ">": "> ", ">=": "≥ "}.get(comparator, "")
    qualifier = _clean(row.get("qualifier") or row.get("value_qualifier") or "", 120)
    if qualifier in {"up_to_approximately", "up to approximately"}:
        prefix = _l("최대 약 ", "up to ≈ ", language)
    elif qualifier in {"approximately", "approximate"}:
        prefix = _l("약 ","≈ ",language)
    elif qualifier in {"reported_target_potency", "reported", "source_reported", "exact"}:
        prefix = ""
    elif qualifier and qualifier not in value:
        prefix = qualifier + " "
    if prefix.strip() and value.startswith(prefix.strip()):
        prefix = ""
    unit = _clean(row.get("unit"), 80)
    return (prefix + value + (" " + unit if unit and unit not in value else "")).strip()


def _label(row, language):
    return _clean(row.get("label_en" if language == "en" else "label_ko") or
                  (PROFILE_BY_KEY[row["key"]].en if language == "en" else PROFILE_BY_KEY[row["key"]].ko), 90)


def _status(row, language):
    return {
        "reported_observations": _l("제한된 관찰 있음", "Limited source observations", language),
        "numeric_observations": _l("조건별 원문 수치 있음", "Study-specific source values", language),
        "unreviewed_sources": _l("원문 검토 필요", "Source review required", language),
        "not_assessed": _l("판단 보류", "Not assessed", language),
    }.get(row.get("status"), _l("판단 보류", "Not assessed", language))


def _facts(summary, field="observations"):
    result, seen = [], set()
    for endpoint in summary.get("endpoints", []):
        for fact in endpoint.get(field, []):
            identity = fact.get("observation_id") or fact.get("measurement_id") or json.dumps(fact, sort_keys=True, ensure_ascii=False)
            if identity not in seen:
                result.append((endpoint, fact)); seen.add(identity)
    return result


def _display_order(fact):
    """Prioritize source context for the short report, never score severity."""
    kind = fact.get("reference_type") or fact.get("evidence_type")
    if kind in {"clinical_label", "public_hazard_summary"}:
        return 0
    if kind == "official_nonclinical_table":
        return 1
    if fact.get("evidence_kind") == "predicted":
        return 3
    return 2


def _featured_domains(endpoints):
    """Use the same three domains and references on the graphic and PDF."""
    by_key = {row["key"]: row for row in endpoints}
    keys = list(dict.fromkeys(["cardiac", "liver", "kidney", *by_key]))
    cards = []
    for key in keys:
        row = by_key.get(key, {"key": key, "status": "not_assessed"})
        facts = [*row.get("observations", []), *row.get("numeric_values", [])]
        fact = min(facts, key=_display_order, default=None)
        cards.append((row, fact))
    return sorted(cards, key=lambda pair: _display_order(pair[1]) if pair[1] else 4)[:3]


@lru_cache(maxsize=1)
def _font_records():
    """Use licensed, pinned TrueType assets rather than OS font presence.

    DejaVu is present on many Linux runners but lacks Hangul. A readable font
    filename is therefore not a Unicode-coverage check. Both raster rendering
    and embedded PDF fonts use these same cmap-checked files. The unmodified
    Nanum fonts cover all modern Hangul; Noto supplies Greek scientific text.
    """
    records=[]
    for name,filename,digest in _FONT_ASSETS:
        path=FONT_ROOT/filename
        try:
            if sha256(path.read_bytes()).hexdigest()!=digest:
                raise ValueError("Customer-report font asset integrity check failed: "+filename)
            try:
                font=pdfmetrics.getFont(name)
            except KeyError:
                font=TTFont(name,str(path));pdfmetrics.registerFont(font)
        except (OSError,IOError) as exc:
            raise ValueError("Packaged customer-report font is unavailable: "+filename) from exc
        coverage=frozenset(cp for cp,glyph in font.face.charToGlyph.items() if glyph)
        records.append((name,str(path),coverage))
    if any(not all(cp in record[2] for cp in range(0xAC00,0xD7A4)) for record in records[:2]):
        raise ValueError("Packaged customer-report font lacks complete modern Hangul coverage")
    return tuple(records)


def _pdf_fonts():
    return tuple(record[0] for record in _font_records()[:2])


def _font_runs(value, bold=False):
    records=_font_records()
    primary=records[bool(bold)]
    fallback=records[2]
    runs=[]
    for character in value:
        codepoint=ord(character)
        selected=primary if codepoint in primary[2] else fallback if codepoint in fallback[2] else None
        if selected is None:
            raise ValueError(f"Customer-report font cannot display U+{codepoint:04X}; revise the display text or export the original case JSON.")
        name=selected[0]
        if runs and runs[-1][0]==name:
            runs[-1]=(name,runs[-1][1]+character)
        else:runs.append((name,character))
    return runs


def _text_width(value,size,bold=False):
    return sum(pdfmetrics.stringWidth(text,name,size) for name,text in _font_runs(value,bold))


@lru_cache(maxsize=64)
def _raster_font(name,size):
    path=next(record[1] for record in _font_records() if record[0]==name)
    return ImageFont.truetype(path,size=size)


def _wrap(value, size, width, bold=False):
    value = _clean(value)
    lines, line = [], ""
    # Keep a number and its unit together. Only split a word or identifier
    # character by character when it cannot fit on an otherwise empty line.
    tokens = re.findall(r"\S*\d (?:[munµμk]?g|[munµμ]?M|ppm|%|IU)\S*|\S+", value)
    for word in tokens:
        attempt = f"{line} {word}" if line else word
        if _text_width(attempt, size, bold) <= width:
            line = attempt
            continue
        if line:
            lines.append(line)
            line = ""
        if _text_width(word, size, bold) <= width:
            line = word
            continue
        for character in word:
            if line and _text_width(line + character, size, bold) > width:
                lines.append(line)
                line = ""
            line += character
    if line:
        lines.append(line)
    return lines or [""]


class _Scene:
    def __init__(self):
        self.ops = []; self.shortened = False

    def box(self, x, y, w, h, fill="white", stroke=LINE, radius=10):
        self.ops.append(("box", x, y, w, h, fill, stroke, radius))

    def line(self, x, y, x2, y2, color=LINE):
        self.ops.append(("line", x, y, x2, y2, color))

    def text(self, value, x, y, size=11, color=INK, width=760, max_lines=2, bold=False):
        lines = _wrap(value, size, width, bold)
        if len(lines) > max_lines:
            self.shortened = True
            lines = lines[:max_lines]
            last = lines[-1]
            while last and _text_width(last+"…",size,bold) > width:
                last = last[:-1]
            lines[-1] = last + "…"
        for index, text in enumerate(lines):
            self.ops.append(("text", text, x, y + index * size * 1.4, size, color, bold))
        return y + len(lines) * size * 1.4

    def icon(self, key, x, y, size=72):
        path = ASSETS / (key + ".png")
        if path.is_file():
            self.ops.append(("image", str(path), x, y, size, size))


def _base(summary, page, title, language):
    s = _Scene(); s.box(0, 0, W, H, BG, BG, 0); s.box(0, 0, W, 103, INK, INK, 0)
    s.text("TOXIGUARD NTR / CUSTOMER EVIDENCE REVIEW", 30, 16, 10, "#a6dad8", bold=True, max_lines=1)
    s.text(title, 30, 40, 23, "white", max_lines=1)
    s.text((summary.get("compound") or {}).get("name") or _l("물질 미입력", "Substance not specified", language), 30, 78, 11, "#d8e7ec", max_lines=1)
    s.line(30, 557, 812, 557)
    s.text(_l("본 출력: 근거 요약 · 신규 시험/전문가 승인/안전성 인증이 아님", "Evidence summary · no new experiment, expert approval or safety certification", language), 30, 568, 8.5, MUTED, width=645, max_lines=1)
    s.text(f"{page}/4  ·  {customer_case_digest(summary)[:12]}", 680, 568, 8.5, MUTED, width=132, max_lines=1)
    return s


def _localized(record, field, language):
    value = record.get(field + ("_en" if language == "en" else "_ko"), record.get(field, ""))
    if isinstance(value, list):
        value = "; ".join(map(str, value))
    return _clean(value)


@lru_cache(maxsize=16)
def _icon_bytes(path):
    # Do not embed multi-megapixel navigation art in every PDF.
    with Image.open(path) as icon:
        icon=icon.convert("RGBA");icon.thumbnail((320,320),Image.Resampling.LANCZOS)
        out=io.BytesIO();icon.save(out,format="PNG",optimize=True)
        return out.getvalue()


def _make_scenes(summary, language):
    scenes = []
    s = _base(summary, 2, _l("확인한 관찰과 수치", "Source observations and values", language), language)
    counts = summary.get("counts", {})
    columns = [("structured_source_count", "구조화 참고출처", "Structured references"), ("document_count", "프로젝트 문서", "Project documents"), ("identified_study_count", "식별된 연구 ID", "Identified study IDs")]
    if not counts.get("structured_source_count"):
        columns[0] = ("segment_count", "원문 구간", "Source passages")
    for index, (key, ko, en) in enumerate(columns):
        x = 30 + index * 264; s.box(x, 120, 254, 60)
        s.text(_l(ko, en, language), x + 14, 130, 11, MUTED, width=225, max_lines=1)
        s.text(str(counts.get(key, 0)), x + 14, 149, 20, BLUE, bold=True, width=225, max_lines=1)
    s.text(_l("건수는 독성 강도나 독립 원자료의 수를 입증하지 않습니다.", "Counts establish neither toxicity severity nor source independence.", language), 30, 190, 10, MUTED, max_lines=1)
    observations = sorted(_facts(summary), key=lambda pair: _display_order(pair[1]))
    s.box(30, 218, 383, 195); s.box(429, 218, 383, 195)
    s.text(_l("출처가 보고한 관찰", "Source-reported observations", language), 45, 232, 15, BLUE, width=350, max_lines=1)
    if not observations:
        s.text(_l("현재 자료에서 해석 가능한 관찰을 확인하지 못했습니다. 원문을 검토하세요.", "No interpretable source observation was identified. Review original reports.", language), 45, 270, 13, MUTED, width=350, max_lines=4)
    for index, (endpoint, fact) in enumerate(observations[:2]):
        yy = 264 + index * 71
        s.text(_label(endpoint, language) + " · " + source_reference_text(fact, summary, language), 45, yy, 10, BLUE, width=350, max_lines=1)
        s.text(_localized(fact,"text",language), 45, yy + 18, 11, width=350, max_lines=3)
    s.text(_l("정량 독성값 · 시험 조건별", "Quantitative toxicity · study-specific", language), 445, 232, 15, AMBER, width=350, max_lines=1)
    values = [(e, f) for e, f in _facts(summary, "numeric_values") if f.get("numeric_role") == "toxicity"]
    values.sort(key=lambda pair: _display_order(pair[1]))
    if not values:
        s.text(_l("확인된 정량 독성값 없음", "No confirmed quantitative toxicity value", language), 445, 269, 16, AMBER, width=350, max_lines=2)
        s.text(_l("NOAEL·안전용량·안전역을 임의로 만들지 않습니다.", "No imputed NOAEL, safe dose or exposure margin.", language), 445, 326, 12, MUTED, width=350, max_lines=3)
    for index, (endpoint, fact) in enumerate(values[:2]):
        yy = 268 + index * 70
        estimate = _l("예측·추정 ", "Estimated ", language) if fact.get("evidence_kind") == "predicted" else ""
        s.text(estimate + _clean(fact.get("metric")) + " " + numeric_value_text(fact,language), 445, yy, 16, AMBER, width=350, max_lines=2)
        s.text(source_reference_text(fact, summary, language) + " · " + " / ".join(_clean(fact.get(k)) for k in ("species", "route", "duration")), 445, yy + 43, 9, MUTED, width=350, max_lines=1)
    pharm = summary.get("pharmacology_values", [])
    s.box(30, 429, 782, 99, "#e5efee", "#e5efee")
    s.text(_l("약리·효능 수치 - 독성 역치가 아닙니다", "Pharmacology / efficacy - not toxicity thresholds", language), 45, 440, 13, TEAL, width=750, max_lines=1)
    if pharm:
        for i, fact in enumerate(pharm[:3]):
            x = 45 + 251 * i
            s.text(numeric_value_text(fact,language), x, 465, 20, TEAL, width=235, max_lines=1)
            label=_localized(fact,"text",language) or _clean(fact.get("metric") or fact.get("endpoint"))
            s.text(label + " · " + source_reference_text(fact, summary, language), x, 500, 9, MUTED, width=235, max_lines=2)
    else:
        s.text(_l("분류된 약리·효능 수치가 없습니다. 일반 IC50를 자동으로 독성값으로 취급하지 않습니다.", "No classified pharmacology value. An unspecified IC50 is not automatically a toxicity value.", language), 45, 474, 12, MUTED, width=750, max_lines=2)
    s.text(_l("요약에 표시되지 않은 관찰·조건·원문은 전체 JSON과 앱 상세에서 확인하세요.", "Inspect all observations, qualifiers and sources in JSON and app details.", language), 30, 539, 9, MUTED, max_lines=1)
    scenes.append(s)

    s = _base(summary, 1, _l("장기별: 관찰 · 공백 · 다음 행동", "Organs: observation · gap · next action", language), language)
    cards = _featured_domains(summary["endpoints"])
    for i, (row, fact) in enumerate(cards):
        key = row["key"]
        x = 30 + 264 * i; s.box(x, 121, 254, 306); s.icon(key, x + 80, 130, 94)
        s.text(_label(row, language), x + 15, 232, 20, width=224, max_lines=1)
        color = BLUE if row.get("observations") or row.get("numeric_values") else MUTED
        s.box(x + 15, 268, 224, 29, "#e7eef4", "#e7eef4", 7)
        s.text(_status(row, language), x + 24, 275, 11, color, width=206, max_lines=1)
        if fact is not None and fact in row.get("observations", []):
            message=_localized(fact,"text",language)
        elif fact is not None:
            estimate = _l("예측·추정 ", "Estimated ", language) if fact.get("evidence_kind") == "predicted" else ""
            message=estimate+_clean(fact.get("metric"))+" "+numeric_value_text(fact,language)+" · "+" / ".join(_clean(fact.get(k)) for k in ("species","route","duration"))
        else:
            message=_l("검토 가능한 관찰 원자료 미확보", "No reviewed source observation available", language)
        s.text(message, x + 15, 311, 10.5, width=224, max_lines=3)
        if fact:
            s.text(source_reference_text(fact, summary, language), x + 15, 357, 9, BLUE, width=224, max_lines=1)
        gaps = row.get("gaps_en" if language=="en" else "gaps_ko", row.get("gaps", []))
        s.text(_l("공백: ", "Gap: ", language) + (gaps[0] if gaps else _l("조건·노출·원자료 검토 필요", "Review conditions, exposure and original data", language)), x + 15, 375, 9.5, AMBER, width=224, max_lines=2)
        actions = row.get("next_actions_en" if language=="en" else "next_actions_ko", row.get("next_actions", []))
        s.text(_l("다음: ", "Next: ", language) + (actions[0] if actions else _l("기존 자료의 충분성 검토", "Audit existing evidence coverage", language)), x + 15, 405, 8.5, TEAL, width=224, max_lines=2)
    featured = {row["key"] for row, _ in cards}
    remaining = [row for row in summary["endpoints"] if row["key"] not in featured]
    for i, row in enumerate(remaining):
        x, y = 30 + (i % 3) * 264, 433 + (i // 3) * 35
        s.box(x, y, 254, 27, "#e7ecef", "#e7ecef", 7)
        s.text(_label(row, language) + " · " + _status(row, language), x + 9, y + 7, 8.6, MUTED, width=235, max_lines=1)
    scenes.append(s)

    s = _base(summary, 3, _l("기존 자료 검토 후, 남는 질문만 시험", "Audit existing data; test unresolved questions", language), language)
    s.box(30, 120, 782, 56, INK, INK)
    s.text(_l("기존 보고서 · 시험물질 · 실제 노출을 먼저 확인", "Start with original reports, test article and actual exposure", language), 45, 130, 16, "white", width=750, max_lines=1)
    s.text(_l("아래는 조건부 검토 계획입니다. 새 실험 수행 결과나 필수 시험 확정이 아닙니다.", "A conditional review plan, not completed assays or a mandatory test battery.", language), 45, 156, 10, "#cce2e8", width=750, max_lines=1)
    plans = summary.get("study_plan", [])
    if not isinstance(plans, list):
        plans = []
    # Report is an editorial view; all plans remain in the immutable JSON.
    for i, plan in enumerate(plans[:4]):
        y = 193 + i * 79
        s.box(30, y, 782, 70)
        title = _localized(plan, "title", language) or _clean(plan.get("endpoint_key"))
        s.text(f"{i+1:02d}  " + title, 44, y + 9, 13, TEAL, width=750, max_lines=1)
        audits=plan.get("existing_evidence_audit",[])
        audit="; ".join(_localized(item,"request",language) for item in audits[:2] if isinstance(item,dict)) if isinstance(audits,list) else ""
        audit = audit or _localized(plan, "reason", language)
        s.text(audit or _l("기존 시험의 품질·노출 범위와 미해결 질문을 검토합니다.", "Review existing study quality, exposure coverage and unresolved questions.", language), 44, y + 32, 10.5, width=750, max_lines=2)
    if not plans:
        s.text(_l("시험을 먼저 정하지 않습니다. 사용목적·원자료·사람 노출과 기존 시험을 확인해 계획을 작성하세요.", "Do not choose assays first. Establish the context, original data, human exposure and existing studies.", language), 45, 224, 16, MUTED, width=750, max_lines=4)
    s.text(_l(f"표시 {min(4,len(plans))}/{len(plans)}개 · 전체 계획과 대조군·노출·판정 기준은 앱 상세/JSON 확인", f"Showing {min(4,len(plans))}/{len(plans)} plans · full controls, exposure and decisions in app/JSON", language), 30, 533, 10, MUTED, max_lines=1)
    scenes.append(s)

    s = _base(summary, 4, _l("평가 준비상태와 출처", "Review readiness and provenance", language), language)
    readiness = summary.get("readiness", {})
    items = (readiness.get("groups") or readiness.get("items") or readiness.get("fields", [])) if isinstance(readiness, dict) else []
    if not isinstance(items, list):
        items = []
    for i, item in enumerate(items[:5]):
        y = 121 + i * 42; s.box(30, y, 782, 35)
        label = _localized(item, "label", language) or _clean(item.get("key"))
        detail = _localized(item, "detail", language) or _clean(item.get("status"))
        s.text(label, 44, y + 9, 11, TEAL, width=235, max_lines=1)
        s.text(detail, 286, y + 9, 10, width=510, max_lines=1)
    if not items:
        s.text(_l("원자료·사용목적·시험 조건·전문가 검토의 준비상태를 확인하세요.", "Review original data, intended use, study conditions and expert review readiness.", language), 30, 132, 14, AMBER, width=782, max_lines=3)
    s.text(_l("출처 번호는 R0-R5 근거 역할과 다릅니다.", "Source numbers are separate from R0-R5 evidence roles.", language), 30, 342, 11, BLUE, max_lines=1)
    sources = summary.get("sources", [])
    displayed_facts = [fact for _, fact in cards if fact]
    displayed_facts += [fact for _, fact in observations[:2] + values[:2]] + pharm[:3]
    used={identifier for fact in displayed_facts for identifier in fact.get("source_ids",[])}
    source_numbers=_source_numbers(summary)
    selected_sources=sorted(sources,key=lambda x: str(x.get("source_id")) not in used)[:7]
    for i, source in enumerate(selected_sources):
        y = 366 + i * 20
        title = _clean(source.get("title") or source.get("document_id") or source.get("source_id"), 160)
        location = _clean(source.get("location"), 80)
        number=source_numbers[str(source.get("source_id"))]
        s.text(f"{number}. {title}" + (" · " + location if location else ""), 30, y, 9.5, width=782, max_lines=1)
        url = _clean(source.get("url"), 2000)
        if urlsplit(url).scheme in {"http", "https"}:
            s.ops.append(("url", url, 30, y, 782, 18))
    s.text(_l(f"표시 {len(selected_sources)}/{len(sources)}개 · 출처 URL/위치/해시는 전체 JSON에서 확인", f"Showing {len(selected_sources)}/{len(sources)} sources · complete URLs, locations and hashes in JSON", language), 30, 518, 9.5, MUTED, max_lines=1)
    s.text(_l("형식 검증·입력 요건·과학적 타당성·전문가 승인은 별개입니다. 미확인 값은 채우지 않습니다.", "File validity, input completeness, scientific validity and expert approval are separate. Unknowns remain unknown.", language), 30, 535, 9.2, MUTED, max_lines=1)
    scenes.append(s)
    return [scenes[1], scenes[0], scenes[2], scenes[3]]


def _png_scene(scene, summary, page, language):
    scale = 1800 / W
    image = Image.new("RGB", (1800, round(H*scale)), BG)
    draw = ImageDraw.Draw(image)
    for op in scene.ops:
        if op[0] == "box":
            _, x, y, w, h, fill, stroke, radius = op
            draw.rounded_rectangle((round(x*scale), round(y*scale), round((x+w)*scale), round((y+h)*scale)), radius=round(radius*scale), fill=fill, outline=stroke, width=1)
        elif op[0] == "line":
            _, x, y, x2, y2, color = op; draw.line((x*scale,y*scale,x2*scale,y2*scale),fill=color,width=2)
        elif op[0] == "text":
            _, value, x, y, size, color, bold = op
            cursor=x*scale
            for name,run in _font_runs(value,bold):
                font=_raster_font(name,round(size*scale))
                draw.text((cursor,(y+size)*scale),run,font=font,fill=color,anchor="ls")
                cursor+=draw.textlength(run,font=font)
        elif op[0] == "image":
            _, path, x, y, w, h = op
            with Image.open(path) as icon:
                icon = icon.convert("RGBA"); icon.thumbnail((round(w*scale),round(h*scale)),Image.Resampling.LANCZOS)
                image.paste(icon,(round(x*scale),round(y*scale)),icon)
    metadata = PngImagePlugin.PngInfo()
    metadata.add_text("ntr_case_summary", _frozen(summary))
    metadata.add_text("case_sha256", customer_case_digest(summary))
    metadata.add_text("report_version", REPORT_VERSION)
    metadata.add_text("page", PAGES[page])
    metadata.add_text("language", language)
    out = io.BytesIO(); image.save(out,format="PNG",pnginfo=metadata)
    return out.getvalue()


@lru_cache(maxsize=16)
def _cached_png(payload, page, language):
    summary = json.loads(payload)
    return _png_scene(_make_scenes(summary, language)[page], summary, page, language)


def build_customer_case_png(summary: dict, *, language="ko", page="organs") -> bytes:
    if page not in PAGES:
        raise ValueError("Unknown customer report page")
    return _cached_png(_frozen(summary), PAGES.index(page), "en" if language == "en" else "ko")


@lru_cache(maxsize=8)
def _cached_pdf(payload, language):
    summary = json.loads(payload)
    out = io.BytesIO(); doc = canvas.Canvas(out,pagesize=(W,H),pageCompression=1,invariant=1)
    doc.setTitle("NTR customer evidence review")
    doc.setAuthor("ToxiGuard NTR")
    doc.setSubject(REPORT_VERSION + " / case SHA256 " + customer_case_digest(summary))
    for scene in _make_scenes(summary, language):
        for op in scene.ops:
            if op[0] == "box":
                _, x,y,w,h,fill,stroke,r = op
                doc.setFillColor(HexColor(fill)); doc.setStrokeColor(HexColor(stroke)); doc.setLineWidth(.7)
                doc.roundRect(x,H-y-h,w,h,r,stroke=1,fill=1)
            elif op[0] == "line":
                _,x,y,x2,y2,color=op;doc.setStrokeColor(HexColor(color));doc.line(x,H-y,x2,H-y2)
            elif op[0] == "text":
                _,value,x,y,size,color,bold=op
                cursor=x;doc.setFillColor(HexColor(color))
                for name,run in _font_runs(value,bold):
                    doc.setFont(name,size);doc.drawString(cursor,H-y-size,run)
                    cursor+=pdfmetrics.stringWidth(run,name,size)
            elif op[0] == "image":
                _,path,x,y,w,h=op;doc.drawImage(ImageReader(io.BytesIO(_icon_bytes(path))),x,H-y-h,w,h,mask="auto",preserveAspectRatio=True)
            elif op[0] == "url":
                _,url,x,y,w,h=op;doc.linkURL(url,(x,H-y-h,x+w,H-y),relative=0,thickness=0)
        doc.showPage()
    doc.save()
    return out.getvalue()


def build_customer_case_pdf(summary: dict, *, language="ko") -> bytes:
    return _cached_pdf(_frozen(summary), "en" if language == "en" else "ko")


def build_customer_case_json(summary: dict, *, language="ko") -> bytes:
    # The exact same source snapshot is also embedded in every PNG.
    return json.dumps(validate_customer_case_summary(summary),ensure_ascii=False,sort_keys=True,indent=2,allow_nan=False).encode()


def _spreadsheet(value):
    text = "" if value is None else str(value)
    return "'"+text if text.lstrip(" \t\r\n\ufeff").startswith(("=","+","-","@")) else text


def build_customer_case_csv(summary: dict, *, language="ko") -> bytes:
    summary = validate_customer_case_summary(summary)
    out = io.StringIO(newline=""); fields=["domain","kind","metric","value","value_text","unit","comparator","qualifier","text","source_ids","source_refs","case_sha256"]
    writer=csv.DictWriter(out,fieldnames=fields);writer.writeheader()
    digest=customer_case_digest(summary)
    for endpoint in summary["endpoints"]:
        for fact in endpoint.get("observations",[]):
            row={"domain":endpoint["key"],"kind":fact.get("kind","source_observation"),"text":_localized(fact,"text",language),"source_ids":";".join(fact.get("source_ids",[])),"source_refs":source_reference_text(fact,summary,language),"case_sha256":digest}
            writer.writerow({key:_spreadsheet(row.get(key)) for key in fields})
        for fact in endpoint.get("numeric_values",[]):
            row={**fact,"domain":endpoint["key"],"kind":fact.get("numeric_role","unresolved"),"source_ids":";".join(fact.get("source_ids",[])),"source_refs":source_reference_text(fact,summary,language),"case_sha256":digest}
            writer.writerow({key:_spreadsheet(row.get(key)) for key in fields})
    # Global pharmacology values may not belong to an organ; never relocate
    # them into a toxicity domain solely because a unit/IC50 token matches.
    for fact in summary.get("pharmacology_values",[]):
        row={**fact,"domain":"pharmacology","kind":"pharmacology","source_ids":";".join(fact.get("source_ids",[])),"source_refs":source_reference_text(fact,summary,language),"case_sha256":digest}
        writer.writerow({key:_spreadsheet(row.get(key)) for key in fields})
    for fact in summary.get("unresolved_values",[]):
        row={**fact,"domain":"unresolved_context","kind":"unresolved","source_ids":";".join(fact.get("source_ids",[])),"source_refs":source_reference_text(fact,summary,language),"case_sha256":digest}
        writer.writerow({key:_spreadsheet(row.get(key)) for key in fields})
    return out.getvalue().encode("utf-8-sig")
