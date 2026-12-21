"""Export clearly fictional film-planning boards; these are not app screenshots."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys

from PIL import Image, ImageDraw, PngImagePlugin

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from nora.customer_case_reports import _font_runs, _raster_font

OUT = Path(__file__).resolve().parent / "visuals"
W, H = 1920, 1080
INK, MUTED, BG = "#193c4c", "#526a78", "#f2f6f8"
TEAL, BLUE, AMBER, PURPLE = "#087e83", "#356ab2", "#a56a16", "#72539b"
DATA = {
    "schema_version": "ly03-film-fiction-1",
    "compound": "LY-03",
    "fictional": True,
    "purpose": "Film storyboard and explanatory overlay, not an experimental result or native app screen",
    "stage": "IND preparation; no actual human study or registration",
    "pharmacology": {"target": "LY-K1 (fictional)", "metric": "IC50", "value": 12, "unit": "nM"},
    "liver": {"model": "fictional human hepatocyte spheroids", "duration_days": 14,
              "measured_unbound_concentration_uM": 3, "independent_donors": 3,
              "albumin_percent_vehicle": [72, 75, 78], "atp_percent_vehicle": [80, 82, 84]},
    "cardiac": {"assay": "fictional hERG", "highest_tested_nominal_concentration_uM": 10,
                "measured_unbound_concentration_uM": None, "ic50_reached": False, "ic50_numeric_value": None},
    "kidney": {"duration_days": 7, "measured_unbound_concentration_uM": 3,
               "albumin_uptake_percent_vehicle": [98, 100, 102], "kim1_relative_vehicle": [0.95, 1, 1.05],
               "finding": "No notable change in selected readouts in the fictional report; not a whole-organ negative conclusion"},
    "animal": {"species": "rat", "route": "oral", "duration_days": 28,
               "dose_groups_mg_kg_day": [0, 3, 10, 30], "noael_mg_kg_day": 10,
               "loael_mg_kg_day": 30, "finding_at_loael": "fictional adverse liver findings"},
    "clinical": {"registered": False, "nct_id": None, "actual_enrolled": None,
                 "protocol_target_participants": 48, "observed_human_cmax_unbound": None},
    "eligibility_example": "Hypothetical protocol exclusion: ALT or AST >1.5 x ULN; not an adverse finding",
    "constraints": ["No structural identity or SMILES is invented", "No safety margin or human dose is inferred",
                    "A tested concentration is not a fitted BMC or IC50; the nominal hERG ceiling is not an exact unbound response concentration",
                    "Current app keeps fictional numeric data separate from source-reported measurements",
                    "All dose, concentration, donor and time values are invented for this film example"],
}


def measure(draw, value, size, bold=False):
    return sum(draw.textlength(run, font=_raster_font(name, size)) for name, run in _font_runs(value, bold))


def text(draw, value, xy, size=30, fill=INK, bold=False, width=None, line_height=1.36):
    x, y = xy
    lines = []
    for paragraph in str(value).splitlines() or [""]:
        line = ""
        for ch in paragraph:
            trial = line + ch
            if line and width and measure(draw, trial, size, bold) > width:
                lines.append(line.rstrip()); line = ch.lstrip()
            else:
                line = trial
        lines.append(line)
    for line in lines:
        cursor = x
        for name, run in _font_runs(line, bold):
            font = _raster_font(name, size)
            draw.text((cursor, y + size), run, font=font, fill=fill, anchor="ls")
            cursor += draw.textlength(run, font=font)
        y += size * line_height
    return y


def box(draw, rect, fill="#ffffff", radius=24):
    draw.rounded_rectangle(rect, radius=radius, fill=fill)


def base(title, subtitle, number):
    im = Image.new("RGB", (W, H), BG); d = ImageDraw.Draw(im)
    d.rectangle((0, 0, W, 228), fill=INK)
    text(d, "TOXIGUARD  /  LY-03 FILM STORYBOARD", (70, 30), 25, "#b7dade")
    text(d, title, (70, 86), 56, "#ffffff", True)
    text(d, subtitle, (73, 166), 27, "#d2e3e9")
    d.rectangle((0, 1006, W, H), fill="#e0e9ee")
    text(d, "영상용 가상자료 · 편집 그래픽 예시 · 실제 시험·임상 결과 및 앱 화면 캡처가 아님", (70, 1022), 25, INK)
    text(d, f"{number:02d} / 04", (1748, 1022), 24, MUTED)
    return im, d


def icon(im, key, xy, size=180):
    with Image.open(ROOT / "assets" / "preclinical" / f"{key}.png") as source:
        source = source.convert("RGBA"); source.thumbnail((size, size))
        im.paste(source, (int(xy[0] + (size-source.width)/2), int(xy[1] + (size-source.height)/2)), source)


def board_case():
    im, d = base("새 후보 LY-03, 다음 판단은?", "고객 미팅에서 시작하는 근거 검토 이야기", 1)
    box(d, (70, 280, 700, 945))
    text(d, "LY-03", (116, 330), 92, INK, True)
    text(d, "가상 경구 저분자 · IND 준비", (122, 454), 31, MUTED)
    for y, label, value in [(555, "물질 구조", "미지정"), (655, "사람 자료", "없음"), (755, "실제 임상등록", "없음")]:
        text(d, label, (126, y), 28, MUTED)
        text(d, value, (440, y-3), 34, INK, True)
    text(d, "임상 인원 48명은 가상 계획값", (126, 860), 28, AMBER)
    text(d, "효능이 좋다면, 안전할까?", (800, 334), 51, INK, True, width=1025)
    text(d, "물질명 입력", (830, 470), 32, TEAL, True)
    text(d, "근거의 종류 확인", (830, 570), 32, TEAL, True)
    text(d, "장기별 관찰과 공백", (830, 670), 32, TEAL, True)
    text(d, "필요한 다음 시험", (830, 770), 32, TEAL, True)
    for y in (488, 588, 688, 788):
        d.ellipse((779, y-8, 796, y+9), fill=TEAL)
    d.line((787, 497, 787, 779), fill="#b9d8da", width=5)
    text(d, "‘안전’ 도장을 찍기 전에, 확인할 질문을 정리합니다.", (800, 875), 28, MUTED, width=990)
    return im


def board_types():
    im, d = base("자료 네 종류, 의미도 네 가지", "같은 장기 이름이나 IC50가 나와도 서로 다른 근거입니다", 2)
    cards = [
        (70, 280, AMBER, "독성 관찰", "간세포 기능 변화", "알부민 분비 25% 감소", "3 µM · 14일 · 독립 donor 3명", "시험한 조건에서 관찰한 신호"),
        (990, 280, TEAL, "약리", "표적 LY-K1 억제", "IC50 12 nM", "가상 표적 약리 활성", "hERG IC50·독성 역치로 전용하지 않음"),
        (70, 635, BLUE, "임상등록", "실제 등록 없음", "NCT 없음 · 사람 자료 없음", "48명은 가상 프로토콜의 계획 인원", "등록·계획과 결과를 구분"),
        (990, 635, PURPLE, "선정조건", "가상 제외 기준", "ALT/AST >1.5 × ULN", "프로토콜 설명용 기준 예시", "약을 투여한 뒤 생긴 독성 결과가 아님"),
    ]
    for x, y, color, label, title, value, condition, meaning in cards:
        box(d, (x, y, x+860, y+315))
        d.rounded_rectangle((x, y, x+12, y+315), radius=6, fill=color)
        text(d, label, (x+38, y+20), 27, color, True)
        text(d, title, (x+38, y+67), 36, INK, True)
        text(d, value, (x+38, y+124), 34, color, True)
        text(d, condition, (x+38, y+185), 26, MUTED, width=785)
        text(d, meaning, (x+38, y+247), 25, INK, width=785)
    return im


def retention(d, x, y, title, vals, color):
    text(d, title, (x, y), 27, INK, True)
    y += 47
    d.rounded_rectangle((x, y, x+430, y+17), radius=8, fill="#e6edf1")
    mean = sum(vals)/len(vals)
    d.rounded_rectangle((x, y, x+4.3*mean, y+17), radius=8, fill=color)
    for v in vals:
        xx=x+4.3*v;d.ellipse((xx-6,y+29,xx+6,y+41),fill=color)
    text(d, f"{mean:.0f}% 유지  /  {100-mean:.0f}% 감소", (x, y+58), 29, color, True)
    text(d, "vehicle 대비 · 점 하나 = 독립 donor", (x, y+106), 22, MUTED)


def board_organs():
    im, d = base("장기별 관찰, 시험 범위, 남은 질문", "가상의 관찰을 안전성 확정이나 독성 확률로 바꾸지 않습니다", 3)
    for x, key, label in [(70, "liver", "간"), (690, "cardiac", "심장"), (1310, "kidney", "신장")]:
        box(d, (x, 275, x+540, 962));icon(im, key, (x+175, 296), 190)
        text(d, label, (x+36, 496), 43, INK, True)
    text(d, "기능 변화 관찰", (106, 567), 31, AMBER, True)
    text(d, "3 µM · 14일 · donor 3명", (106, 616), 25, MUTED)
    retention(d, 106, 681, "알부민 분비", [72,75,78], AMBER)
    text(d, "ATP: 평균 82% 유지 / 18% 감소", (106, 895), 24, MUTED)
    text(d, "측정 범위의 제한적 관찰", (726, 567), 31, BLUE, True, width=460)
    text(d, "hERG 명목 시험 상한 10 µM", (726, 637), 26, MUTED)
    text(d, "IC50 미도달", (726, 697), 40, BLUE, True)
    text(d, "실측 bath·유리농도 미확보", (726, 765), 25, MUTED, width=460)
    text(d, "정확한 IC50 수치 미추정", (726, 805), 24, MUTED, width=460)
    text(d, "다음: 원자료·품질·실측 농도 확인", (726, 864), 25, TEAL, width=460)
    text(d, "선택 지표에서 큰 변화 없음", (1346, 567), 30, BLUE, True, width=455)
    text(d, "3 µM · 7일", (1346, 647), 27, MUTED)
    text(d, "전체 신장 독성의 음성 확정 아님", (1346, 719), 28, INK, width=455)
    text(d, "다음: 노출·기간·다른 기능 검토", (1346, 864), 25, TEAL, width=460)
    return im


def board_decision():
    im, d = base("지금 확인할 것과 다음 시험", "가상 사례의 결론: 간 신호를 우선 확인하고, 노출과 기존 자료를 연결", 4)
    box(d, (70, 280, 820, 623))
    text(d, "가상 동물시험 원자료", (110, 312), 29, AMBER, True)
    text(d, "NOAEL 10 mg/kg/day", (110, 365), 45, INK, True)
    text(d, "랫드 · 경구 · 28일", (110, 435), 30, MUTED)
    text(d, "LOAEL 30 mg/kg/day · 간 소견", (110, 491), 30, MUTED)
    text(d, "사람 안전용량이나 세포 농도로 바꾸지 않음", (110, 562), 25, AMBER)
    box(d, (860, 280, 1850, 623))
    text(d, "현재 앱의 사람 유리 Cmax 비교", (900, 312), 29, BLUE, True)
    text(d, "노출·반응 지표 전제 미충족", (900, 372), 40, INK, True)
    text(d, "사람 유리 Cmax 미확보", (900, 442), 29, MUTED)
    text(d, "적격 반응농도 지표 미확정", (900, 487), 29, MUTED)
    text(d, "전임상 검토는 TK·실측 농도·개발 맥락으로 계속", (900, 548), 27, TEAL, width=885)
    tasks = [(70, "01", "간 신호 재현", "donor·반복수·대조군·간 기능 readout"),
             (680, "02", "노출 연결", "실측 유리농도·단백결합·TK·노출 예측"),
             (1290, "03", "기존 심장자료 검토", "hERG 원자료·품질·시험 범위")]
    for x, num, title, details in tasks:
        box(d, (x, 674, x+560, 934))
        text(d, num, (x+30, 697), 29, TEAL, True)
        text(d, title, (x+30, 747), 37, INK, True, width=500)
        text(d, details, (x+30, 826), 27, MUTED, width=500)
    return im


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    assert sum(DATA["liver"]["albumin_percent_vehicle"])/3 == 75
    assert sum(DATA["liver"]["atp_percent_vehicle"])/3 == 82
    records=[]
    for filename, factory in [("01_case.png",board_case),("02_evidence_types.png",board_types),
                              ("03_organ_observations.png",board_organs),("04_next_decision.png",board_decision)]:
        image=factory();metadata=PngImagePlugin.PngInfo()
        metadata.add_text("fictional", "true");metadata.add_text("purpose",DATA["purpose"])
        metadata.add_text("ly03_film_data",json.dumps(DATA,ensure_ascii=False,sort_keys=True))
        image.save(OUT/filename,pnginfo=metadata)
        records.append({"file":filename,"size":[W,H],"sha256":hashlib.sha256((OUT/filename).read_bytes()).hexdigest()})
    contact=Image.new("RGB",(1920,1080),BG)
    for index,record in enumerate(records):
        with Image.open(OUT/record["file"]) as source:
            source=source.resize((960,540),Image.Resampling.LANCZOS);contact.paste(source,((index%2)*960,(index//2)*540))
    contact.save(OUT/"storyboard_contact_sheet.png")
    (OUT.parent/"LY03_VISUAL_DATA.json").write_text(json.dumps(DATA,ensure_ascii=False,indent=2))
    (OUT/"manifest.json").write_text(json.dumps({"fictional":True,"screenshots":False,"boards":records},indent=2))
    print(json.dumps({"boards":records,"independent_donors":3,"actual_enrollment":None,"source":"fictional film planning only"}))


if __name__ == "__main__":
    main()
