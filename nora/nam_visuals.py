"""Figures are rendered directly from paired predictions, including small cohorts."""
from functools import lru_cache
from PIL import Image

from . import nam_fusion as nam
from .linked_visuals import _frame, _png, ASSET_ROOT, _text
from .nme_visuals import INK, MUTED, TEAL, BLUE, RED, NAMES, pct

MODES = {"oof":("골격 교차검증","Scaffold CV"),"frozen":("고정 시험군","Fixed holdout"),
         "external":("간 외부 점검","External liver check")}
SCOPES = {"matched":("실측 연결 전체","All matched"),"inside":("기존 범위 내","Inside baseline domain"),
          "expanded":("추가 검토군","Additional review")}
ARMS = {"fusion_half":("NAMs 결합 0.5","NAM fusion 0.5"), "fusion":("결합 + 기준 조정","Fusion + adjusted cut"),
        "control":("기존 + 기준 조정","Adjusted baseline"), "baseline":("기존 0.5","Baseline 0.5")}


def icon(image, key, x, y, size):
    with Image.open(ASSET_ROOT/(key+".png")) as im:
        pic=im.convert("RGBA")
        pic.thumbnail((size,size),Image.Resampling.LANCZOS)
        image.paste(pic,(x+(size-pic.width)//2,y+(size-pic.height)//2),pic)


@lru_cache(maxsize=32)
def comparison_png(mode="oof",scope="matched",arm="fusion_half",language="ko"):
    t=lambda k,e:e if language=="en" else k
    report=nam.report(mode,scope)
    stats=report["metrics"]
    title=t(*MODES[mode])+"   /   "+t(*SCOPES[scope])+"    ·    n = "+str(sum(s["n"] for s in stats.values()))
    image,d=_frame(890,title,"SMILES    +    NAMs     /     "+t(*ARMS["baseline"])+"    →    "+t(*ARMS[arm]))
    for i,(k,s) in enumerate(stats.items()):
        x=30+452*i
        d.rounded_rectangle((x,160,x+435,761),21,fill="white",outline="#dae5ec",width=2)
        icon(image,k,x+19,177,98)
        _text(d,(x+138,184),t(*NAMES[k])+f"     n = {s['n']}",30,INK,True)
        _text(d,(x+138,230),("LiverTox" if mode=="external" else nam.replay.SOURCES[k][0]),21,MUTED)
        d.line((x+23,285,x+412,285),fill="#d3e3ec",width=2)
        if not s["n"]:
            _text(d,(x+23,323),t("해당 표본 없음","No eligible cases"),24,MUTED)
            continue
        old,new=s["baseline"],s[arm]
        for j,(field,label) in enumerate([("accuracy",t("정확도","Accuracy")),
                                          ("balanced_accuracy",t("균형정확도","Balanced acc.")),
                                          ("sensitivity",t("민감도","Sensitivity")),
                                          ("specificity",t("특이도","Specificity"))]):
            y=306+79*j
            _text(d,(x+23,y),label,21,INK,True)
            _text(d,(x+197,y),pct(old[field])+" → "+pct(new[field]),22,INK,True,220)
            for q,(a,color) in enumerate(((old,BLUE),(new,TEAL))):
                v=a[field]
                top=y+35+q*13
                d.rounded_rectangle((x+23,top,x+410,top+7),3,fill="#edf2f5")
                if v:
                    d.rounded_rectangle((x+23,top,x+23+int(387*v),top+7),3,fill=color)
        for col,(field,label) in enumerate([("fp",t("오탐","False positives")),("fn",t("미탐","False negatives"))]):
            left=x+20+col*204
            color=TEAL if new[field]<old[field] else RED if new[field]>old[field] else INK
            d.rounded_rectangle((left,634,left+189,741),14,fill="#f1f6f9")
            _text(d,(left+14,643),label,19,MUTED,False,165)
            _text(d,(left+14,676),f"{old[field]} → {new[field]}",31,color,True)
    if mode=="external":
        _text(d,(525,226),t("별도 골격 43개 물질 중 실측 연결 건만 비교","Measured subset of 43 external compounds"),29,INK,True)
        _text(d,(525,305),t("소수 표본으로 외부 성능을 확정할 수 없습니다.","Too few cases to establish external performance."),24,MUTED)
        _text(d,(525,360),t("학습이나 판정 기준 선택에는 사용하지 않았습니다.","Excluded from fitting and threshold selection."),24,MUTED)
    for x,color,txt in [(42,BLUE,t(*ARMS["baseline"])),(320,TEAL,t(*ARMS[arm])),(800,RED,t("오류 증가","More errors"))]:
        d.rounded_rectangle((x,805,x+26,815),4,fill=color)
        _text(d,(x+40,793),txt,21,INK,True)
    note=t("구조와 장기별 공개 분류를 대조한 연구용 비교입니다. 개별 환자의 독성 발생률을 뜻하지 않습니다.",
           "Research comparison with public organ labels. Scores do not estimate individual injury risk.")
    if scope=="expanded":
        note=t("기존 적용 범위 밖에서 구조와 실측값이 유사한 경우입니다. 성능 검증이 더 필요합니다.",
               "Additional cases outside the baseline domain need independent verification.")
    _text(d,(42,841),note,21,MUTED)
    return _png(image,dict(report,arm=arm))


def candidate_png(result,language):
    t=lambda k,e:e if language=="en" else k
    m=result["measurement"]
    image,d=_frame(663,t("구조 점수와 실측 결합 점수","Structure and measurement scores"),
                   "SMILES   /   Tox21     "+str(m["measured"])+" / 12    ·    "+
                   ("PHH IC10   "+str(m["ic10"])+" µM" if m["ic10"] else "PHH IC10   —"))
    preds={r["organ"]:r for r in result["results"]}
    for i,k in enumerate(nam.ORGANS):
        x=30+452*i
        d.rounded_rectangle((x,159,x+435,543),21,fill="white")
        icon(image,k,x+15,172,90)
        _text(d,(x+121,192),t(*NAMES[k]),30,INK,True)
        if k not in preds:
            _text(d,(x+25,308),t("평가 보류","Withheld"),24,MUTED)
            continue
        r=preds[k]
        for j,(field,label,color) in enumerate([("baseline_score","SMILES",BLUE),("fusion_score","+ NAMs",TEAL)]):
            y=273+76*j
            _text(d,(x+24,y),label,22,color,True)
            _text(d,(x+323,y),f"{r[field]:.3f}",23,INK,True)
            d.rounded_rectangle((x+25,y+40,x+409,y+52),5,fill="#edf2f5")
            d.rounded_rectangle((x+25,y+40,x+25+384*r[field],y+52),5,fill=color)
            d.line((x+217,y+33,x+217,y+60),fill=INK,width=3)
        domain=t("기존 범위 내","In domain") if r["inside"] else (
            t("추가 검토군","Additional review") if r["expanded"] else t("범위 밖 · 보류","Outside · defer"))
        method="OOF "+str(r["fold"]) if r["fold"]!="frozen" else t("고정 모델","Frozen")
        _text(d,(x+25,436),domain+"   /   "+method,21,INK,True)
        flag=(t("불일치 · 검토 필요","Disagreement · review") if r["baseline"]!=r["fusion_half"] else
              t("두 점수 모두 0.5 이상","Both ≥ 0.5") if r["baseline"] else t("두 점수 모두 0.5 미만","Both < 0.5"))
        _text(d,(x+25,483),flag,21,RED if r["baseline"]!=r["fusion_half"] else MUTED)
    _text(d,(40,566),t("세로선은 판정 기준 0.5입니다. 기존 경보는 유지됩니다.","Vertical tick at 0.5. Existing alerts are preserved."),23,INK,True)
    _text(d,(40,611),t("연구용 분류 점수입니다. 범위 밖은 해석을 보류하세요.","Research scores only. Defer interpretation outside the model domain."),21,MUTED)
    return _png(image,{"model_sha256":nam.SHA,"purpose":result["purpose"]})
