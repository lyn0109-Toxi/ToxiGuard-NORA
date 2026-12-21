"""Accessible, bilingual static chart of paired errors from the same structures."""
from functools import lru_cache
from io import BytesIO
import json

from PIL import Image, ImageDraw, PngImagePlugin

from .nme_validation import DIGEST, ORGANS, SOURCES, summary
from .structure_prediction_visuals import ASSET_ROOT, _text

NAMES = {"liver": ("간", "Liver"), "cardiac": ("심장", "Heart"), "kidney": ("신장", "Kidney")}
INK, MUTED, TEAL, BLUE, RED = "#153146", "#51697b", "#00786f", "#416b9d", "#ae4529"


def pct(x):
    return f"{100*x:.1f}%" if x is not None else "—"


@lru_cache(maxsize=16)
def graphic(mode="oof", policy="stack", language="ko", inside_only=False):
    def t(ko, en):
        return en if language == "en" else ko
    metrics = summary(mode, inside_only)
    canvas = Image.new("RGB", (1440, 922), "#f2f6fa")
    draw = ImageDraw.Draw(canvas)
    draw.rectangle((0, 0, 1440, 158), fill=INK)
    _text(draw, (42, 23), "TOXIGUARD NTR    /    SMILES     •     FDA PUBLIC LABELS", 19, "#8fe2d6", True)
    heading = t("골격 분리 5회 교차검증", "Five-fold scaffold validation") if mode == "oof" else t("기존 고정 평가 집합", "Original fixed holdout")
    n = sum(s["n"] for s in metrics.values())
    _text(draw, (42, 57), heading + t(f"   ·   장기별 비교 {n:,}건", f"   ·   {n:,} organ comparisons"), 36, "white", True)
    arm = t("결합 모델 0.5", "Stack 0.5") if policy == "stack" else t("결합 모델 균형 기준", "Stack at balanced cut")
    scope = t("기존 적용 범위 내", "Inside baseline domain") if inside_only else t("범위 밖 포함", "Includes out-of-domain cases")
    _text(draw, (43, 115), t("기존 분류 0.5", "Baseline 0.5")+"   →   "+arm+"     /     "+scope, 21, "#c5dce6")
    for index, key in enumerate(ORGANS):
        x = 35 + 464*index
        item = metrics[key]
        draw.rounded_rectangle((x,180,x+442,804),22,fill="white",outline="#d9e5eb",width=2)
        with Image.open(ASSET_ROOT / (key+".png")) as img:
            icon = img.convert("RGBA")
            icon.thumbnail((112,112), Image.Resampling.LANCZOS)
            canvas.paste(icon, (x+18+(112-icon.width)//2,196+(112-icon.height)//2), icon)
        _text(draw, (x+145,205), t(*NAMES[key]) + f"   ·   n={item['n']}", 29, INK, True, 282)
        _text(draw, (x+145,253), SOURCES[key][0], 21, MUTED)
        if not item["n"]:
            continue
        old, new = item["baseline"], item[policy]
        _text(draw, (x+25,317), t("균형정확도", "Balanced accuracy"), 21, MUTED, True)
        _text(draw, (x+25,355), pct(old["balanced_accuracy"])+"  →  "+pct(new["balanced_accuracy"]), 37, TEAL, True)
        for i, (field, label) in enumerate([("accuracy", t("정확도", "Accuracy")),
                                            ("sensitivity", t("민감도", "Sensitivity")),
                                            ("specificity", t("특이도", "Specificity"))]):
            y = 428 + i*77
            _text(draw, (x+25,y), label, 21, INK, True)
            _text(draw, (x+210,y), pct(old[field])+" → "+pct(new[field]), 21, INK, False, 221)
            for j, (row, color) in enumerate(((old,BLUE),(new,TEAL))):
                top = y+34+12*j
                draw.rounded_rectangle((x+25,top,x+416,top+7),3,fill="#e6edf2")
                if row[field]:
                    draw.rounded_rectangle((x+25,top,x+25+max(1,int(391*row[field])),top+7),3,fill=color)
        draw.line((x+25,660,x+416,660),fill="#e3ebf0",width=2)
        for i,(field, label) in enumerate([("fp",t("오탐", "False positives")),("fn",t("미탐","False negatives"))]):
            y = 680 + 40*i
            _text(draw,(x+25,y),label,21,MUTED)
            _text(draw,(x+245,y),f"{old[field]} → {new[field]}",23,RED if new[field]>old[field] else INK,True)
        _text(draw,(x+25,767),f"AUROC    {old['auroc']:.3f}  →  {new['auroc']:.3f}",19,MUTED)
    _text(draw,(42,831),t("파랑은 기존 모델, 초록은 비교 후보입니다. 적갈색은 오류가 증가한 항목입니다.",
                           "Blue shows baseline, teal shows the candidate. Rust marks more errors."),22,INK,True)
    _text(draw,(42,872),t("FDA 공개 우려 분류와의 내부 비교입니다. 임상 손상 확률과 외부 검증은 확인되지 않았습니다.",
                           "Internal comparison against FDA concern labels. No independent validation or individual risk estimate."),21,MUTED)
    meta = PngImagePlugin.PngInfo()
    meta.add_text("ntr_replay", json.dumps({"sha256": DIGEST, "policy": policy, "mode": mode,
                                           "inside_only": inside_only, "metrics": metrics}, allow_nan=False))
    out = BytesIO()
    canvas.save(out, format="PNG", pnginfo=meta)
    return out.getvalue()
