"""Offline figures and exports from the isolated canonical LY-03 snapshot."""
from __future__ import annotations

import base64
from functools import lru_cache
from hashlib import sha256
from html import escape
import io
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, PngImagePlugin
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas
from pypdf import PdfReader, PdfWriter

from .simulation import (CASE_PATH, FICTION_LABEL, SCENE_IDS, build_simulation_json,
                         validate_simulation_snapshot)

W, H = 1280, 820
NAVY, MUTED, TEAL, AMBER = "#14394B", "#546D7B", "#087F8C", "#A9630D"
BG, LINE = "#F2F6FA", "#D8E3EC"
FONT_ROOT = Path(__file__).resolve().parents[1] / "assets/fonts/nanumgothic"
FONT_HASHES = {False: ("NanumGothic-Regular.ttf", "76f45ef4a6bcff344c837c95a7dcc26e017e38b5846d5ae0cdcb5b86be2e2d31"),
               True: ("NanumGothic-Bold.ttf", "f96298f9fb18e364d2370f4c3ce948ac67a2b61af992d7234bc15c42b033c674")}


def scene_title(scene: str, language: str = "ko") -> str:
    titles = {"liver": ("간 · 반복노출 NAM", "Liver · repeat-exposure NAM"),
              "cardiac": ("심장 · hERG 시험 범위", "Cardiac · hERG test range"),
              "kidney": ("신장 · 선택 readout", "Kidney · selected readouts"),
              "pharmacology": ("표적 약리 · 독성과 구분", "Target pharmacology · separate from toxicity"),
              "rat": ("기존 rat 보고서 · 조건별 용량", "Existing rat report · study-specific doses"),
              "protocol": ("선정 조건 · 관찰 결과와 구분", "Eligibility · separate from observed results"),
              "exposure": ("노출 공백 · 다음 확인", "Exposure gaps · next evidence")}
    if scene not in SCENE_IDS:
        raise ValueError("Unknown simulation scene")
    return titles[scene][language == "en"]


@lru_cache(maxsize=32)
def _font(size: int, bold: bool = False):
    name, expected = FONT_HASHES[bold]
    path = FONT_ROOT / name
    if sha256(path.read_bytes()).hexdigest() != expected:
        raise ValueError("Packaged simulation font integrity check failed")
    return ImageFont.truetype(str(path), size=size)


def _text(draw, xy, text, size=24, color=NAVY, bold=False):
    draw.text(xy, str(text), fill=color, font=_font(size, bold))


def _wrap(draw, text, x, y, width, size=23, color=NAVY, bold=False):
    line, lines = "", []
    for char in str(text):
        if char == "\n" or draw.textlength(line + char, font=_font(size, bold)) > width:
            lines.append(line); line = "" if char == "\n" else char
        else:
            line += char
    lines.append(line)
    for offset, part in enumerate(lines):
        _text(draw, (x, y + offset * (size + 9)), part, size, color, bold)
    return y + len(lines) * (size + 9)


def _box(draw, xy, fill="white", outline=LINE, radius=20):
    draw.rounded_rectangle(xy, radius=radius, fill=fill, outline=outline, width=2)


def _metric(draw, x, y, width, label, value, detail="", color=TEAL):
    _box(draw, (x, y, x + width, y + 170))
    _text(draw, (x + 25, y + 22), label, 23, MUTED)
    _text(draw, (x + 25, y + 63), value, 40, color, True)
    if detail:
        _wrap(draw, detail, x + 25, y + 120, width - 50, 19, MUTED)


def _donor_chart(draw, bounds, title, values, mean, reference, unit, language):
    x, y, width, height = bounds
    _box(draw, (x, y, x + width, y + height))
    _text(draw, (x + 24, y + 18), title, 25, NAVY, True)
    _text(draw, (x + 24, y + 58), f"mean {mean:g} {unit}", 30, TEAL, True)
    left, right, top, bottom = x + 80, x + width - 40, y + 122, y + height - 45
    maxval = reference * 1.22
    refy = bottom - (bottom - top) * reference / maxval
    draw.line((left - 20, bottom, right, bottom), fill=LINE, width=2)
    draw.line((left - 20, refy, right, refy), fill="#9CADB6", width=2)
    _text(draw, (x + 15, refy - 18), f"{reference:g}", 16, MUTED)
    _text(draw, (x + 20, bottom - 15), "0", 16, MUTED)
    for i, value in enumerate(values):
        cx = left + (right - left) * (i + .5) / len(values)
        bar_y = bottom - (bottom - top) * value / maxval
        draw.rounded_rectangle((cx - 28, bar_y, cx + 28, bottom), radius=8, fill="#C3E5EA")
        draw.ellipse((cx - 7, bar_y - 7, cx + 7, bar_y + 7), fill=TEAL)
        label = f"{value:g}"
        _text(draw, (cx - draw.textlength(label, font=_font(21, True)) / 2, bar_y - 34), label, 21, NAVY, True)
        _text(draw, (cx - 14, bottom + 10), f"D{i + 1}", 18, MUTED)
    _text(draw, (right - 95, refy - 24), "vehicle", 16, MUTED)


def _scene(draw, scene, case, language):
    en = language == "en"
    l = lambda ko, eng: eng if en else ko
    if scene in {"liver", "kidney"}:
        row = case["liver_NAM" if scene == "liver" else "kidney_NAM"]
        exp, rep = row["exposure"], row["replication"]
        condition = l(f"{row['duration_days']}일 · 실측 유리 시험농도 {exp['value']:g} uM",
                      f"{row['duration_days']} days · measured unbound assay exposure {exp['value']:g} uM")
        detail = l(f"독립 donor {rep['biological_donors']}명 · 각 {rep['technical_wells_per_donor']} wells · 총 {rep['total_technical_wells_per_condition']} technical wells (독립 n={rep['independent_n_for_summary']})",
                   f"{rep['biological_donors']} independent donors · {rep['technical_wells_per_donor']} wells each · {rep['total_technical_wells_per_condition']} technical wells (independent n={rep['independent_n_for_summary']})")
        _text(draw, (60, 153), condition, 29, NAVY, True)
        _text(draw, (60, 197), detail, 21, MUTED)
        names = ("albumin", "ATP") if scene == "liver" else ("albumin_uptake", "KIM1")
        for index, name in enumerate(names):
            item = row[name]
            unit = "fold" if name == "KIM1" else "% vehicle"
            label = {"albumin": "Albumin retention", "ATP": "ATP retention", "albumin_uptake": "Albumin uptake", "KIM1": "KIM-1"}[name]
            _donor_chart(draw, (40 + index * 610, 246, 590, 338), label, item["donor_means"], item["mean"],
                         1 if name == "KIM1" else 100, unit, language)
        if scene == "liver":
            note = l("이 조건의 변화 관찰\nBMC·IC50·DILI 확률 아님", "Changes at this exposure\nNot a BMC, IC50 or DILI probability")
            action = l("원자료·donor QC·실측노출 확인\n기존 병리·TK 검토 후 후속시험", "Audit raw data, donor QC and exposure\nReview existing pathology and TK first")
        else:
            note = l("선택 readout에서 평균 변화 없음\n전 신장 안전·동등성 결론 아님", "No mean change in selected readouts\nNot whole-kidney safety or equivalence")
            action = l("원자료·노출·신장 ADME 확인\n남은 질문에만 범위 확장", "Audit raw data, exposure and renal ADME\nExtend only for remaining questions")
        sources = [row["source_id"]]
    elif scene == "cardiac":
        row = case["cardiac_hERG"]
        value = row["highest_tested_concentration"]["value"]
        _text(draw, (60, 153), l("hERG patch-clamp · 명목농도 범위", "hERG patch-clamp · nominal concentration range"), 29, NAVY, True)
        _text(draw, (60, 197), l("농도-반응 곡선·억제율 수치는 제공되지 않음", "No response curve or inhibition percentage supplied"), 21, MUTED)
        _metric(draw, 40, 258, 385, l("시험 명목 상한", "Highest nominal test"), f"{value:g} uM", l("시험 범위의 상한", "A range ceiling"))
        _metric(draw, 447, 258, 385, "IC50", l("미도달", "Not reached"), l("정확한 IC50 값 없음", "No exact IC50 value"), AMBER)
        _metric(draw, 854, 258, 385, l("실측 유리농도", "Measured unbound"), l("미확보", "Unknown"), l("명목농도로 대체하지 않음", "Not replaced by nominal"), MUTED)
        _box(draw, (40, 450, 1238, 583), "#EAF1F6")
        _wrap(draw, l("10 uM = 시험 상한      /      정확한 유리 IC50 아님", "10 uM = test ceiling      /      not an exact unbound IC50"), 70, 486, 1130, 30, NAVY, True)
        note = l("전체 심혈관 안전성 결론 아님\n안전배수 미산출", "Not complete cardiovascular safety\nNo numerical safety margin")
        action = l("전류 trace·대조군·실제노출 확인\n노출 커버리지의 남은 질문 검토", "Audit current traces, controls and exposure\nReview remaining exposure-coverage gaps")
        sources = [row["source_id"]]
    elif scene == "pharmacology":
        row = case["pharmacology"]
        _text(draw, (60, 153), l("가상 표적 LY-K1 · 효소 억제 시험", "Fictitious LY-K1 target · enzyme inhibition assay"), 29, NAVY, True)
        _text(draw, (60, 197), l("효능·약리 값의 의미를 먼저 구분", "First distinguish target activity from toxicity"), 21, MUTED)
        _metric(draw, 40, 275, 590, "Target IC50", f"{row['value']:g} {row['unit']}", l("표적 억제 활성", "Target inhibitory activity"))
        _metric(draw, 650, 275, 590, l("장기 독성 역치", "Organ toxicity threshold"), l("이 값 아님", "Not this value"), "hERG / NOAEL / human safe level", AMBER)
        _text(draw, (72, 494), l("표적 활성      ->      개발 가설", "Target activity      ->      development hypothesis"), 30, TEAL, True)
        note = l("12 nM를 장기 독성값으로 쓰지 않음\n효능과 안전성은 다른 질문", "Do not reuse 12 nM as organ toxicity\nEfficacy and safety are distinct questions")
        action = l("약리·off-target 맥락 확인\n장기별 근거를 별도로 검토", "Review target and off-target context\nReview organ evidence separately")
        sources = [row["source_id"]]
    elif scene == "rat":
        row = case["existing_rat_report"]
        _text(draw, (60, 153), l(f"가상 기존 보고서 · rat 경구 {row['duration_days']}일", f"Fictional existing report · rat oral {row['duration_days']} days"), 29, NAVY, True)
        _text(draw, (60, 197), l("시험 조건에 한정된 보고서 결론 · 병리/TK 원자료 미확인", "Study-specific reported conclusion · full pathology/TK not supplied"), 21, MUTED)
        for i, value in enumerate(row["dose_levels"]):
            _metric(draw, 40 + i * 305, 275, 285, l("투여군", "Dose group"), f"{value:g}", row["dose_unit"], AMBER if i == 3 else TEAL)
        conclusions = row["report_conclusion"]
        _text(draw, (65, 488), f"NOAEL {conclusions['NOAEL']['value']:g}     /     LOAEL {conclusions['LOAEL']['value']:g} mg/kg/day", 34, NAVY, True)
        _text(draw, (65, 544), l("최고용량에서 가상 간 유해 소견 보고", "Fictional adverse liver findings reported at the highest dose"), 23, MUTED)
        note = l("실제 NOAEL 채택·사람 안전용량 아님\n다른 종·기간·장기까지 일반화 불가", "Not real adopted NOAEL or a human safe dose\nDo not generalize across species or duration")
        action = l("기존 병리·회복·TK 원자료 검토\n추가시험은 남는 질문에 한정", "Audit existing pathology, recovery and TK\nAdd studies only for remaining questions")
        sources = [row["source_id"]]
    elif scene == "protocol":
        row = case["clinical_protocol"]
        _text(draw, (60, 153), l("미등록 가상 프로토콜 · 관찰된 이상반응 없음이라는 뜻 아님", "Unregistered fictional protocol · not a claim of zero adverse events"), 27, NAVY, True)
        _text(draw, (60, 197), l(f"계획 {row['planned_enrollment']}명 / 실제 등록·투여·AE 분석 분모 미확보", f"Planned {row['planned_enrollment']} / actual enrollment, dosing and AE denominator unknown"), 21, MUTED)
        labels = ((l("ALT 또는 AST", "ALT or AST"), "x ULN"), ("eGFR", "mL/min/1.73m2"), ("QTcF", "ms"))
        for i, (criteria, (label, unit)) in enumerate(zip(row["fictional_exclusion_criteria"], labels)):
            _metric(draw, 40 + i * 407, 275, 385, label, f"{criteria['operator']} {criteria['value']:g}", unit, AMBER)
        _wrap(draw, l("제외 조건 예시      /      독성 발생 수치가 아님", "Example exclusion criteria      /      not toxicity outcome values"), 70, 491, 1130, 31, NAVY, True)
        note = l("등록 사실·선정 조건·관찰은 별개\n실제 임상 설계 권고 아님", "Registration, eligibility and results differ\nNot clinical-design recommendations")
        action = l("조건의 근거·모니터링 검토\n등록과 결과 자료는 별도 확인", "Review rationale and monitoring\nVerify registration and results separately")
        sources = [row["source_id"]]
    else:
        row = case["exposure_gap"]
        _text(draw, (60, 153), l("현재 계산기의 필수 전제 미충족", "Required inputs for the current calculator are missing"), 29, NAVY, True)
        _text(draw, (60, 197), l("간 3 uM = 관찰 농도 / hERG 10 uM = 명목 시험 상한", "Liver 3 uM = observation exposure / hERG 10 uM = nominal test ceiling"), 21, MUTED)
        _metric(draw, 40, 275, 385, l("사람 유리 Cmax", "Human unbound Cmax"), l("미확보", "Unknown"), l("0을 대입하지 않음", "Not replaced by zero"), MUTED)
        _metric(draw, 447, 275, 385, l("적격 정량 반응 지표", "Qualifying response metric"), l("미확정", "Unavailable"), l("관찰 농도와 구분", "Separate from test exposure"), MUTED)
        _metric(draw, 854, 275, 385, l("농도비·안전배수", "Ratio / safety margin"), l("미산출", "Not calculated"), l("임의 값·안전용량 없음", "No invented value or safe dose"), AMBER)
        _text(draw, (70, 505), l("계산 보류      ->      원자료·노출 계획 검토는 계속", "Ratio withheld      ->      preclinical evidence review continues"), 29, TEAL, True)
        note = l("사람 Cmax만 채워도 충분하지 않음\n전임상·IND 준비 전체 중단 아님", "Human Cmax alone would not suffice\nNot a block on all preclinical / IND planning")
        action = l("기존 TK·유리분율·실측농도 확인\n목적에 맞는 예상 사람노출 검토", "Review TK, free fraction and measured exposure\nAssess fit-for-purpose projected human exposure")
        sources = [row["source_id"], case["liver_NAM"]["source_id"], case["cardiac_hERG"]["source_id"]]
    for x, heading, content, color in ((40, l("해석 범위", "Interpretation scope"), note, AMBER),
                                        (650, l("다음 확인", "Next evidence"), action, TEAL)):
        _box(draw, (x, 608, x + 590, 734), "#FFFFFF")
        _text(draw, (x + 24, 622), heading, 18, color, True)
        _wrap(draw, content, x + 24, 653, 545, 20, NAVY)
    return sources


def build_simulation_png(snapshot: dict | None = None, *, scene: str = "liver", language: str = "ko") -> bytes:
    data = validate_simulation_snapshot(snapshot)
    title = scene_title(scene, language)
    image = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, W, 43), fill="#FFF0D8")
    _text(draw, (40, 9), "SIMULATION · " + FICTION_LABEL, 22, AMBER, True)
    _text(draw, (40, 68), "LY-03  |  " + title, 35, NAVY, True)
    _box(draw, (40, 134, 1240, 232), "#E8F2F5")
    sources = _scene(draw, scene, data["case"], language)
    _text(draw, (40, 746), " / ".join(sources), 15, MUTED)
    _text(draw, (40, 769), f"{data['scenario_id']} | {data['scenario_version']}", 14, MUTED)
    _text(draw, (40, 792), "snapshot SHA256 " + data["snapshot_sha256"], 14, MUTED)
    info = PngImagePlugin.PngInfo()
    info.add_text("ntr_simulation_snapshot", build_simulation_json(data).decode())
    info.add_text("fiction_label", FICTION_LABEL)
    info.add_text("snapshot_sha256", data["snapshot_sha256"])
    info.add_text("scene", scene)
    output = io.BytesIO(); image.save(output, "PNG", pnginfo=info)
    return output.getvalue()


def build_simulation_pdf(snapshot: dict | None = None, *, language: str = "ko") -> bytes:
    data = validate_simulation_snapshot(snapshot)
    output = io.BytesIO()
    pdf = canvas.Canvas(output, pagesize=(W, H), invariant=1)
    pdf.setTitle(FICTION_LABEL + " | LY-03")
    pdf.setSubject(data["scenario_version"] + " | SHA256 " + data["snapshot_sha256"])
    pdf.setAuthor("NTR isolated fictional simulation")
    for scene in SCENE_IDS:
        png = build_simulation_png(data, scene=scene, language=language)
        pdf.drawImage(ImageReader(io.BytesIO(png)), 0, 0, W, H)
        pdf.showPage()
    pdf.save()
    # Retain exact canonical data inside the document, beyond its visible label.
    reader = PdfReader(io.BytesIO(output.getvalue()))
    writer = PdfWriter(); writer.append_pages_from_reader(reader)
    writer.add_metadata({"/Title": FICTION_LABEL + " | LY-03", "/Subject": data["scenario_version"],
                         "/NTRSimulationSHA256": data["snapshot_sha256"], "/NTRFictionLabel": FICTION_LABEL,
                         "/NTRScenarioSource": CASE_PATH})
    writer.add_attachment("LY03_SYNTHETIC_DATA_snapshot.json", build_simulation_json(data))
    final = io.BytesIO(); writer.write(final)
    return final.getvalue()


def build_simulation_animation_html(snapshot: dict | None = None, *, scene: str = "liver", language: str = "ko",
                                    reduced_motion: bool = False, show_view_controls: bool = True) -> str:
    """Attention animation only: constant numbers, offline PNG, no user HTML."""
    data = validate_simulation_snapshot(snapshot)
    title = scene_title(scene, language)
    png = base64.b64encode(build_simulation_png(data, scene=scene, language=language)).decode()
    en = language == "en"
    phases = ["Conditions", "Readouts", "Scope", "Next evidence"] if en else ["시험 조건", "관찰 수치", "해석 범위", "다음 확인"]
    controls = ["Previous", "Play", "Pause", "Next", "Reduce motion", "Static view"] if en else ["이전", "재생", "일시정지", "다음", "동작 줄이기", "정적 보기"]
    # JSON constants are generated here; uploaded files and project fields are
    # never interpolated. Escaping '<' also closes the script-tag injection path.
    constants = json.dumps({"phases": phases, "forcedReduced": bool(reduced_motion),
                            "label": FICTION_LABEL, "digest": data["snapshot_sha256"]}, ensure_ascii=False).replace("<", "\\u003c")
    view_controls_css = "" if show_view_controls else ".bar label{display:none}"
    return f'''<!doctype html><html lang="{'en' if en else 'ko'}"><head><meta charset="utf-8">
<style>{view_controls_css}</style>
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{escape(FICTION_LABEL)} | {escape(title)}</title>
<style>body{{margin:0;background:#f2f6fa;color:#14394b;font:15px system-ui,sans-serif}}button,label{{font:inherit}}button{{border:1px solid #ccdce5;background:white;color:#14394b;border-radius:9px;padding:8px 13px;cursor:pointer}}button:focus-visible{{outline:3px solid #087f8c}}button:disabled{{opacity:.45;cursor:default}}.bar{{display:flex;gap:8px;align-items:center;flex-wrap:wrap;padding:8px 2px}}.stage{{margin-left:auto;font-weight:700;color:#087f8c}}.canvas{{position:relative;width:100%;max-width:1280px}}img{{display:block;width:100%;height:auto}}.focus{{position:absolute;box-sizing:border-box;border:4px solid #d58b27;border-radius:14px;pointer-events:none;transition:top .3s,left .3s,width .3s,height .3s}}.static .focus{{display:none}}@media(prefers-reduced-motion:reduce){{.focus{{transition:none}}}}.provenance{{font-size:11px;overflow-wrap:anywhere;color:#546d7b}}</style></head><body>
<div class="bar"><button id="prev" aria-label="{controls[0]}">{controls[0]}</button><button id="play">{controls[1]}</button><button id="pause" disabled>{controls[2]}</button><button id="next">{controls[3]}</button><label><input id="reduce" type="checkbox">{controls[4]}</label><label><input id="static" type="checkbox">{controls[5]}</label><span class="stage" id="phase" aria-live="polite"></span></div>
<div id="canvas" class="canvas"><img src="data:image/png;base64,{png}" alt="{escape(FICTION_LABEL + ' | ' + title)}"><div class="focus" id="focus" aria-hidden="true"></div></div>
<div class="provenance">{escape(FICTION_LABEL)} | {escape(data['scenario_version'])} | SHA256 {data['snapshot_sha256']}</div>
<script>"use strict";const C={constants};const boxes=[[3.1,16.3,93.8,12],[3.1,29.8,93.8,41.8],[3.1,74.1,46.1,15.4],[50.8,74.1,46.1,15.4]];let index=0,timer=null;const $=id=>document.getElementById(id);const media=window.matchMedia('(prefers-reduced-motion: reduce)');$('reduce').checked=C.forcedReduced||media.matches;
function stop(){{if(timer!==null)clearInterval(timer);timer=null;$('pause').disabled=true;}}function render(){{const b=boxes[index],f=$('focus');f.style.left=b[0]+'%';f.style.top=b[1]+'%';f.style.width=b[2]+'%';f.style.height=b[3]+'%';$('phase').textContent=(index+1)+' / 4 · '+C.phases[index];const still=$('reduce').checked||$('static').checked;$('canvas').classList.toggle('static',still);$('play').disabled=still||timer!==null;}}function step(delta){{index=(index+delta+4)%4;render();}}
$('prev').onclick=()=>{{stop();step(-1);}};$('next').onclick=()=>{{stop();step(1);}};$('play').onclick=()=>{{if($('reduce').checked||$('static').checked)return;stop();if(index===3)index=0;timer=setInterval(()=>{{if(index===3){{stop();render();}}else step(1);}},1800);$('pause').disabled=false;render();}};$('pause').onclick=()=>{{stop();render();}};for(const id of ['reduce','static'])$(id).onchange=()=>{{stop();render();}};media.addEventListener('change',e=>{{if(e.matches){{$('reduce').checked=true;stop();render();}}}});window.addEventListener('pagehide',stop);render();</script></body></html>'''
