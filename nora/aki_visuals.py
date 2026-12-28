"""Exportable bilingual figures from pinned values and matching paired comparisons."""
from functools import lru_cache
from . import aki
from .nam_visuals import _frame, _png, _text, icon, pct, TEAL, RED, INK, MUTED, BLUE

MODES = {"renal": ("신장 자료와 분리한 OMOP", "OMOP • kidney references excluded"),
         "strict": ("세 장기 자료와 분리한 OMOP", "OMOP • all three organs excluded"),
         "oof": ("DIRIL 골격 5분할", "DIRIL scaffold CV"),
         "frozen": ("DIRIL 고정 시험군", "DIRIL fixed holdout")}
LABELS = {"baseline": ("기존 경보만", "Baseline only"), "border": ("+ 기준점에 가까운 순", "+ Closest to 0.50"),
          "panel": ("+ 신장 패널 점수순", "+ Renal panel rank"), "blend": ("+ 패널·그래프 평균순", "+ Panel + graph mean")}
CELL_LABELS = (("ciPTEC", "OAT1"), ("ciPTEC", ""), ("TERT1", "OAT1"), ("TERT1", ""),
               ("HEK293", "OAT1"), ("HEK293", ""), ("Lonza", "#340"), ("Lonza", "#405"), ("HepG2", ""))


@lru_cache(maxsize=24)
def comparison(mode, budget, language):
    t = lambda ko, en: en if language == "en" else ko
    report = aki.report(mode, budget)
    m = report["metrics"]
    img, d = _frame(870, t("기존 미탐을 줄이기 위한 추가 검토 방식 비교", "How many missed positives did review find?"),
                    t(*MODES[mode])+f"    /    n = {m['n']}    ·    {budget}%")
    d.rounded_rectangle((32, 158, 1368, 287), 17, fill="white")
    icon(img, "kidney", 58, 173, 98)
    for i, (title, value) in enumerate((
            (t("참조 양성", "Reference positives"), m["positive"]),
            (t("기존 경보 없음", "No baseline alert"), report["unflagged"]),
            (t("방식별 추가 검토", "Added per strategy"), report["additional_reviews"]),
            (t("구조 범위 밖", "Outside domain"), m["n"]-m["inside"]))):
        x = 203+289*i
        _text(d, (x, 176), title, 21, MUTED, True)
        _text(d, (x, 214), str(value), 37, [INK, INK, BLUE, RED][i], True)
    d.rounded_rectangle((32, 309, 1368, 649), 17, fill="white")
    for x, label in zip((58, 432, 601, 780, 960, 1162), t(
            ("추가 검토 순서", "미탐", "오탐", "민감도", "특이도", "균형정확도"),
            ("Review order", "Misses", "False alarms", "Sensitivity", "Specificity", "Balanced acc.")), strict=True):
        _text(d, (x, 326), label, 20, MUTED, True)
    for i, k in enumerate(aki.ARMS):
        row, y = m[k], 391+i*64
        _text(d, (58, y), t(*LABELS[k]), 23, INK, True)
        for x, key, denom in ((432, "fn", m["positive"]), (601, "fp", m["n"]-m["positive"])):
            text = str(row[key]) if denom else "—"
            _text(d, (x, y), text, 25, INK, True)
            if denom:
                d.rounded_rectangle((x+47, y+12, x+139, y+23), 5, fill="#e6eef3")
                if row[key]:
                    d.rounded_rectangle((x+47, y+12, x+47+max(2, round(92*row[key]/denom)), y+23),
                                        5, fill=RED if key == "fn" else BLUE)
        for x, key in ((780, "sensitivity"), (960, "specificity"), (1162, "balanced_accuracy")):
            _text(d, (x, y), pct(row[key]), 23, INK, True)
    if not m["positive"]:
        line = t("참조 양성이 없어 미탐과 민감도를 평가할 수 없습니다.",
                 "No positive controls. Missed positives and sensitivity cannot be evaluated.")
    else:
        line = t("패널·그래프 평균순으로 추가 검토한 약물 중 양성 {recovered}건, 음성 {added_fp}건입니다.",
                 "Panel + graph review added {recovered} positives and {added_fp} negatives.").format(**m["blend"])
    _text(d, (44, 678), line, 25, INK, True)
    note = {"renal": t("31건 중 25건은 간·심장 참조 자료와 겹칩니다. OMOP의 급성 신장손상 대조 분류를 사용했습니다.",
                       "25 of 31 overlap liver or cardiac references. OMOP uses acute renal failure controls."),
            "strict": t("31건 중 다른 장기 자료와 겹치지 않는 6건입니다. 기존 경보가 없는 2건에 비율을 적용하고 내림합니다.",
                        "Six of 31 have no other organ overlap. Rounding down leaves no additional reviews."),
            "oof": t("같은 골격을 제외한 5분할 결과입니다. 고정 시험군 59건도 포함합니다.",
                     "Five held-out scaffold folds. These include the 59 fixed holdout drugs."),
            "frozen": t("고정 시험군은 301건의 일부입니다. 별도 외부 자료로 합산하지 않습니다.",
                        "These 59 drugs are a subset of the 301. Do not pool these results.")}[mode]
    _text(d, (44, 737), note, 21, MUTED)
    _text(d, (44, 789), t("추가 검토를 경보로 간주한 모의 비교입니다. 실제 경보와 R0–R5는 유지됩니다.",
                           "Review counts as an alert for this simulation. Actual alerts and R0–R5 are unchanged."), 21, MUTED)
    return _png(img, report)


def _value(d, x, y, v):
    color = "#e9eef1" if v == 300 else "#07565a" if v < 10 else "#237d83" if v < 100 else "#cde9eb"
    d.rounded_rectangle((x, y, x+109, y+43), 7, fill=color)
    _text(d, (x+21, y+6), "300*" if v == 300 else f"{v:g}", 21, "white" if v < 100 else INK, True)


def _header(d, y, language):
    for i, (name, line) in enumerate(CELL_LABELS):
        x = 275+119*i
        _text(d, (x+10, y), name, 19, INK, True)
        if i == 8:
            line = "비교군" if language == "ko" else "Control"
        _text(d, (x+10, y+26), line, 16, MUTED, True)


def _legend(d, y, language):
    t = lambda ko, en: en if language == "en" else ko
    _text(d, (41, y), t("진할수록 낮은 농도입니다. 300*은 시험 상한값으로, 정확한 효과 농도는 확인할 수 없습니다.",
                        "Darker cells indicate lower concentrations. 300* marks the test ceiling. The exact effect level is uncertain."), 21, INK, True)
    _text(d, (41, y+40), t("세포 생존율 지표입니다. 사람의 안전 용량이나 NOAEL로 환산할 수 없습니다.",
                           "Cell viability endpoints do not define a safe dose or NOAEL in humans."), 21, MUTED)
    _text(d, (41, y+80), "Sakolish et al. (2025)   /   Table S1   /   doi:10.3390/biomedicines13030563   /   CC BY 4.0", 18, MUTED)


@lru_cache(maxsize=4)
def heatmap(endpoint, language):
    if endpoint not in ("ic10", "ec50"):
        raise ValueError("Unknown viability endpoint")
    rows = aki.release()["measurements"]
    title = "신장세포 생존율과 비교 세포주" if language == "ko" else "Renal cell viability and comparator"
    img, d = _frame(1042, title+"   ·   "+endpoint.upper()+"   (µM)", "72 h    /    12 × 9    /    S1")
    d.rounded_rectangle((31, 155, 1369, 885), 16, fill="white")
    _header(d, 171, language)
    for i, r in enumerate(rows):
        y = 232+i*53
        _text(d, (48, y+7), r["name"], 21, INK, True, 213)
        for j, value in enumerate(r[endpoint]):
            _value(d, 275+119*j, y, value)
    _legend(d, 904, language)
    return _png(img, dict(endpoint=endpoint, source=aki.SOURCES["Sakolish"], table="S1",
                          records=[r for r in aki.measurements() if r["endpoint"] == endpoint.upper()], version=aki.SHA))


def detail(data, language):
    if not data["matched"]:
        raise ValueError("No exact viability measurement")
    r = data["public"]
    img, d = _frame(540, r["name"]+"    /    72 h    ·    µM", "CID "+str(r["cid"])+"    /    S1")
    d.rounded_rectangle((31, 151, 1369, 383), 16, fill="white")
    _header(d, 170, language)
    for i, key in enumerate(("ic10", "ec50")):
        y = 235+i*62
        _text(d, (65, y+3), key.upper(), 25, INK, True)
        for j, value in enumerate(r[key]):
            _value(d, 275+119*j, y, value)
    _legend(d, 405, language)
    return _png(img, data)
