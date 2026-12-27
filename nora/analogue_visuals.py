"""Paired performance chart and three public structures. No candidate depiction in exports."""
from functools import lru_cache
from io import BytesIO

from PIL import Image
from . import renal_analogues as a
from .nam_visuals import _frame, _png, _text, icon, pct, TEAL, RED, INK, MUTED, BLUE
from .renal_visuals import MODES, REASONS
from .structure_prediction import draw_structure_png, parse_structure

SCOPES = {"all": ("전체", "All"), "inside": ("기존 범위 안", "Inside domain"),
          "outside": ("기존 범위 밖", "Outside domain"), "supported": ("유사도 기준 충족", "Similarity threshold met")}
ARMS = {"baseline": ("기존 구조 모델", "Structural baseline"), "graph": ("그래프 모델 단독", "Graph only"),
        "review": ("기존 경보 + 신장 패널 검토", "Baseline + renal panel review"),
        "combined": ("기존 경보 + 유사물질 검토", "Baseline + analogue review")}
NOTES = {**REASONS, "weak": ("유사도 기준 미달", "Below similarity threshold"),
         "research": ("연구용 비교", "Research comparison")}


@lru_cache(maxsize=24)
def chart(mode, scope, language):
    t = lambda ko, en: en if language == "en" else ko
    report = a.report(mode, scope)
    m, c = report["metrics"], report["counts"]
    sub = f"{t(*MODES[mode])}   /   {t(*SCOPES[scope])}   ·   n = {m['n']}"
    img, d = _frame(815, t("신장독성 예측에서 놓친 양성과 오탐", "Kidney screening • missed positives and false alarms"), sub)
    d.rounded_rectangle((32, 156, 1368, 284), 18, fill="white")
    icon(img, "kidney", 57, 168, 103)
    for i, (label, value) in enumerate((
            (t("공개 양성", "Reference positives"), m["positive"]),
            (t("유사도 기준 충족", "Similarity threshold met"), c["supported"]),
            (t("그중 기존 범위 밖", "Of these, outside domain"), c["outside_supported"]),
            (t("추가 검토 건수", "Additional reviews"), c["additional"]))):
        x = 196 + 295*i
        _text(d, (x, 174), label, 20, MUTED, True, 282)
        _text(d, (x, 211), str(value), 37, (INK, TEAL, BLUE, INK)[i], True)
    d.rounded_rectangle((32, 304, 1368, 660), 18, fill="white")
    for x, text in zip((58, 433, 716, 1001, 1170), t(
            ("모델과 검토 방식", "미탐", "오탐", "정확도", "균형정확도"),
            ("Comparison", "False negatives", "False positives", "Accuracy", "Balanced acc.")), strict=True):
        _text(d, (x, 325), text, 21, MUTED, True)
    scale = max(1, *(m[k][q] for k in ARMS for q in ("fn", "fp")))
    for i, (k, label) in enumerate(ARMS.items()):
        y = 390 + i*66
        _text(d, (58, y), t(*label), 22, INK, True, 364)
        for x, field, color in ((433, "fn", RED), (716, "fp", BLUE)):
            value = m[k][field]
            _text(d, (x, y), str(value), 23, color, True)
            d.rounded_rectangle((x+52, y+12, x+232, y+23), 5, fill="#eef3f6")
            if value:
                d.rounded_rectangle((x+52, y+12, x+52+round(180*value/scale), y+23), 5, fill=color)
        _text(d, (1001, y), pct(m[k]["accuracy"]), 23, INK, True)
        _text(d, (1170, y), pct(m[k]["balanced_accuracy"]), 23, INK, True)
    info = t("유사물질 비교로 추가한 검토 대상은 놓쳤던 양성 {recovered}건과 공개 분류상 음성 {added_fp}건입니다.",
             "Analogue review added {recovered} previously missed positives and {added_fp} reference negatives.")
    _text(d, (45, 688), info.format(**m["combined"]), 25, INK, True)
    note = {"external": t("Shi 문헌은 DIRIL과 분류 기준이 다릅니다. 양성이 적어 성능을 확정할 수 없습니다.",
                           "Shi uses different labels. Few positives limit interpretation."),
            "frozen": t("고정 시험군은 교차검증에 포함된 약물입니다. 두 결과를 합산하지 않습니다.",
                        "Fixed holdout drugs also appear in cross-validation. Do not pool the results."),
            "oof": t("구조 유사도만으로 독성이나 안전성을 판단할 수 없습니다. 기존 경보와 R0–R5는 유지합니다.",
                     "Structural similarity alone cannot establish toxicity or safety. Alerts and R0–R5 remain unchanged.")}
    _text(d, (45, 745), note[mode], 22, MUTED)
    return _png(img, report)


def card(data, language):
    t = lambda ko, en: en if language == "en" else ko
    subtitle = data.get("name") or data["structure_sha256"][:12]
    img, d = _frame(780, t("신장독성 검토용 유사 약물", "Drug analogues for renal review"), subtitle)
    reason = data.get("reason", "research" if data["supported"] else "weak")
    _text(d, (45, 162), t(*NOTES[reason]), 26, INK, True)
    if data.get("votes") is not None:
        _text(d, (665, 162), t("유사 약물 중 DIRIL 양성", "DIRIL positives")+f"   {data['votes']} / 3", 23, MUTED, True)
    if data.get("graph_score") is not None:
        _text(d, (1083, 162), t("그래프 점수", "Graph score")+f"  {data['graph_score']:.3f}", 22, INK, True)
    for i, ref in enumerate(data["neighbors"]):
        x = 32 + i*451
        d.rounded_rectangle((x, 225, x+434, 626), 18, fill="white")
        _text(d, (x+21, 244), ref["name"], 25, INK, True, 398)
        with Image.open(BytesIO(draw_structure_png(parse_structure(smiles=ref["smiles"])))) as pic:
            pic.thumbnail((391, 200))
            img.paste(pic, (x+217-pic.width//2, 291+(200-pic.height)//2))
        score = ref["similarity"]
        color = BLUE if score >= a.THRESHOLD else MUTED
        _text(d, (x+21, 500), f"Tanimoto   {score:.3f}", 21, color, True)
        d.rounded_rectangle((x+21, 538, x+410, 549), 5, fill="#eef3f6")
        d.rounded_rectangle((x+21, 538, x+21+round(389*score), 549), 5, fill=color)
        marker = x+21+round(389*a.THRESHOLD)
        d.line((marker, 532, marker, 555), fill=INK, width=2)
        label = t("양성", "Positive") if ref["reference"] else t("음성", "Negative")
        _text(d, (x+21, 573), ref["source_ids"]+"   ·   "+label, 22, RED if ref["reference"] else INK, True, 395)
    _text(d, (43, 655), t("비교 기준은 서로 다른 골격 3개에서 각각 유사도 0.25 이상입니다.",
                          "Comparison requires three different scaffolds with Tanimoto similarity of at least 0.25 each."), 23, INK, True)
    _text(d, (43, 708), t("양성·음성은 각 참조 약물의 공개 분류입니다. 점수는 신장 손상 발생 확률이 아닙니다.",
                          "Labels describe the reference drugs. Scores do not estimate the probability of kidney injury."), 21, MUTED)
    return _png(img, data)
