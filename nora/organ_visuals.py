"""Compact, labelled assay comparisons. Input scores are never clinical probabilities."""
from functools import lru_cache

from . import organ_nams as org
from .linked_visuals import _frame, _png, _text
from .nam_visuals import icon
from .nme_visuals import INK,MUTED,TEAL,BLUE,RED,pct

NAMES={"cardiac":("부정맥 위험군","TdP risk group"),"kidney":("근위세뇨관 손상","Tubular injury"),
       "herg":("심장 전체 분류","Cardiac concern")}
PANELS={"cardiac":"CiPA  /  hiPSC-CM","kidney":"Su et al.  /  HPTC-A","herg":"DICTrank  /  hERG"}


def _card(image,d,x,y,key,t,h):
    d.rounded_rectangle((x,y,x+433,y+h),19,fill="white",outline="#d5e4ea",width=2)
    icon(image,"kidney" if key=="kidney" else "cardiac",x+18,y+13,88)
    _text(d,(x+123,y+23),t(*NAMES[key]),26,INK,True,296)
    _text(d,(x+123,y+65),PANELS[key],19,MUTED,False,290)


def _bar(d,x,y,width,value,color):
    d.rounded_rectangle((x,y,x+width,y+9),4,fill="#e6eef4")
    if value is not None and value>0:
        d.rounded_rectangle((x,y,x+max(2,round(width*value)),y+9),4,fill=color)


@lru_cache(maxsize=4)
def validation_png(holdout=False,language="ko"):
    t=lambda k,e:e if language=="en" else k
    report=org.receipt(holdout)
    heading=t("기존 자료에 없던 골격과 hERG 고정 시험군","Unseen scaffolds and fixed hERG holdout") if holdout else t(
        "심근세포·근위세뇨관 실측값을 더한 결과","Adding cardiac and renal cell measurements")
    image,d=_frame(842,heading,"NTR 0.25    /    "+t("골격 분리 보조 분석","Secondary analysis") if holdout else
                   "NTR 0.25    /    "+t("골격 분리 교차검증","Scaffold cross-validation"))
    for i,(k,s) in enumerate(report["metrics"].items()):
        x=31+452*i
        _card(image,d,x,158,k,t,557)
        a,b=s["baseline"],s["combined"]
        n=s["n"]
        _text(d,(x+24,275),f"n = {n}     "+t(f"양성 {s['positive']}  ·  음성 {n-s['positive']}",
                                                   f"Positive {s['positive']}  ·  Negative {n-s['positive']}"),21,MUTED,True)
        d.line((x+23,318,x+409,318),fill="#d5e4ea",width=2)
        for j,(field,label) in enumerate([("accuracy",t("정확도","Accuracy")),
                                          ("sensitivity",t("민감도","Sensitivity")),
                                          ("specificity",t("특이도","Specificity"))]):
            y=336+78*j
            _text(d,(x+23,y),label,21,INK,True)
            _text(d,(x+184,y),pct(a[field])+" → "+pct(b[field]),23,INK,True,228)
            _bar(d,x+23,y+34,386,a[field],BLUE)
            _bar(d,x+23,y+48,386,b[field],TEAL)
        for j,(field,label) in enumerate([("fp",t("오탐","False positives")),("fn",t("미탐","False negatives"))]):
            left=x+22+200*j
            color=TEAL if b[field]<a[field] else RED if b[field]>a[field] else INK
            d.rounded_rectangle((left,578,left+187,657),12,fill="#eef5f8")
            _text(d,(left+13,584),label,18,MUTED)
            _text(d,(left+13,610),f"{a[field]} → {b[field]}",27,color,True)
        comp=t("기준  /  구조 물성 4개","Base  /  4 descriptors") if k!="herg" else t("기준  /  v0.24 (없으면 구조만)","Base  /  v0.24 with fallback")
        _text(d,(x+22,671),comp,18,BLUE,True)
    _text(d,(38,740),t("파랑은 기준 모델, 초록은 실측 결합입니다. 각 열은 서로 다른 질문을 평가합니다.",
                        "Blue shows baseline, teal includes assays. Each column addresses a distinct endpoint."),22,INK,True)
    warning=t("심장 신규 골격 5건은 모두 양성입니다. 이 표본으로 특이도를 추정할 수 없습니다.",
              "All five new cardiac scaffolds have positive labels. Specificity cannot be estimated.") if holdout else t(
              "세 비교 모두 정확도 차이의 95% 구간에 0이 포함됩니다. 기존 경보를 유지합니다.",
              "All accuracy difference intervals include zero. Existing alerts are preserved.")
    _text(d,(38,787),warning,21,RED,True)
    return _png(image,report)


def assay_label(k,values,t):
    if k=="cardiac":
        return t(f"사건 관측 {round(values[0]*15)} / 15",f"Events in {round(values[0]*15)} / 15 datasets")
    if k=="herg":
        return t("억제 활성","Inhibitor") if values[0] else t("비활성","Inactive")
    return "Δmax   "+"   ·   ".join(f"{v:.2f}" for v in values)


def screen_png(result,language="ko"):
    t=lambda k,e:e if language=="en" else k
    heading=t("구조별 장기 시험과 연구용 점수","Assay observations and research scores")
    image,d=_frame(663,heading,t("입력 실측값","Manual measurements") if result["manual"] else t("공개 실측값","Public measurements"))
    for i,k in enumerate(NAMES):
        x=31+452*i
        _card(image,d,x,158,k,t,382)
        if k not in result["results"]:
            _text(d,(x+26,307),t("평가 보류","Withheld"),25,MUTED,True)
            continue
        row=result["results"][k]
        _text(d,(x+24,273),assay_label(k,row["assay"],t),22,INK,True,390)
        for j,(field,label,color) in enumerate([
            ("previous_score" if k=="herg" else "structure_score","v0.24" if k=="herg" else "SMILES",BLUE),
            ("combined_score","+ NAM",TEAL)]):
            y=326+j*70
            _text(d,(x+23,y),label,22,color,True)
            _text(d,(x+314,y),f"{row[field]:.4f}",22,INK,True)
            _bar(d,x+24,y+34,383,row[field],color)
            d.line((x+216,y+28,x+216,y+50),fill=INK,width=3)
        note=t("범위 내 · 연구용","In range · research") if row["inside"] else t("범위 밖 · 해석 보류","Out of range · defer")
        _text(d,(x+23,475),note,22,MUTED if row["inside"] else RED,True)
    _text(d,(40,566),t("세로선은 0.5 기준입니다. 점수는 환자의 발생률을 뜻하지 않습니다.",
                        "The vertical mark is 0.5. Scores do not represent patient incidence."),22,INK,True)
    _text(d,(40,609),t("신장 Δmax 순서  /  세포 면적 · 핵 면적 · 세포 수    |    hERG는 이온 흐름 선별시험입니다.",
                        "Renal Δmax order  /  cell area, nuclear area, cell count    |    hERG is a flux screen."),20,MUTED)
    return _png(image,{"model":org.SHA,"purpose":"research_only"})
