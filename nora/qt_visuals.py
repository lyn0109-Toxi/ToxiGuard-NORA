"""Visual model comparisons with explicit denominators and decision boundaries."""
from functools import lru_cache

from . import qt_exposure as qt
from .linked_visuals import _frame,_png,_text
from .nam_visuals import icon
from .nme_visuals import INK,MUTED,TEAL,BLUE,RED,pct

LABELS = {"baseline":("기존 구조","Prior structure"),"structure":("구조 재학습","Refitted structure"),
          "assay":("구조 + 결합시험","Structure + binding"),
          "combined":("구조 + 결합시험 + 노출","Structure + binding + PK")}
COLORS = (BLUE,MUTED,TEAL,"#895096")


def bar(d,x,y,value,width,color):
    d.rounded_rectangle((x,y,x+width,y+17),7,fill="#e6edf1")
    if value:
        d.rounded_rectangle((x,y,x+max(4,width*value),y+17),7,fill=color)


@lru_cache(maxsize=4)
def validation_png(mode,language="ko"):
    t = lambda ko,en:en if language=="en" else ko
    report = qt.receipt(mode)
    s = report["metrics"]
    scope = t("결합 활성 구분","Binding category") if mode=="category" else t("IC50 점추정치","IC50 points")
    im,d = _frame(776,t("QT 연장 우려 분류","QT label concern")+"   /   "+scope+f'   ·   n = {s["n"]}',
                  "EXTERNAL TEST    /    DIQTA    /    "+t("연구용 비교","Research only"))
    icon(im,"cardiac",1252,17,105)
    d.rounded_rectangle((35,162,1365,555),20,fill="white")
    for x,label in [(63,t("입력 자료","Inputs")),(437,t("균형정확도","Balanced accuracy")),
                    (905,t("오탐","FP")),(1075,t("미탐","FN")),(1232,"AUROC")]:
        _text(d,(x,182),label,23,MUTED,True)
    for j,k in enumerate(qt.ARMS):
        y = 248+76*j
        m = s[k]
        _text(d,(64,y),t(*LABELS[k]),24,INK,True,362)
        bar(d,439,y+9,m["balanced_accuracy"],284,COLORS[j])
        _text(d,(743,y),pct(m["balanced_accuracy"]),25,COLORS[j],True)
        _text(d,(906,y),f'{m["fp"]} / {s["n"]-s["positive"]}',24,INK,True)
        _text(d,(1076,y),f'{m["fn"]} / {s["positive"]}',24,INK,True)
        _text(d,(1233,y),f'{m["auroc"]:.3f}',24,INK,True)
    change = report["transitions"]
    for j,(k,tag) in enumerate([("fp",t("오탐","False positives")),("fn",t("미탐","Misses"))]):
        x = 35+674*j
        d.rounded_rectangle((x,576,x+656,678),16,fill="white")
        _text(d,(x+25,591),t("기존 구조 대비 세 입력 결합","All inputs vs prior structure")+"   /   "+tag,21,MUTED,True)
        _text(d,(x+25,628),t("해소 ","Resolved ")+str(change["resolved_"+k]),25,TEAL,True)
        _text(d,(x+320,628),t("새로 발생 ","New ")+str(change["added_"+k]),25,RED,True)
    _text(d,(40,706),t("QT 연장 우려와 실제 부정맥은 다릅니다.  ·  기존 경보와 R0-R5 유지",
          "QT label concern differs from clinical arrhythmia. Existing alerts and R0-R5 remain unchanged."),23,INK,True,1320)
    return _png(im,report)


def scores_png(scores,name,language="ko"):
    t = lambda ko,en:en if language=="en" else ko
    im,d = _frame(575,name,"RESEARCH ONLY   /   "+t("연구 점수  ·  임상 확률 아님","Model score  ·  not clinical probability"))
    d.rounded_rectangle((35,157,1365,478),18,fill="white")
    for j,k in enumerate(qt.ARMS):
        y = 200+66*j
        _text(d,(68,y),t(*LABELS[k]),24,INK,True,381)
        if k+"_score" not in scores:
            _text(d,(832,y),t("Cmax 미입력 · 보류","No Cmax · withheld"),23,MUTED,True)
            continue
        bar(d,460,y+9,scores[k+"_score"],660,COLORS[j])
        _text(d,(1180,y-2),f'{scores[k+"_score"]:.3f}',27,COLORS[j],True)
    d.line((790,199,790,438),fill=INK,width=2)
    _text(d,(767,166),"0.50",20,INK,True)
    _text(d,(40,510),t("유리 Cmax 추가 시 외부 비교 성능 하락  ·  기존 경보와 등급 유지",
          "Adding free Cmax reduced agreement vs binding alone. Alerts and grades are unchanged."),23,RED,True,1310)
    return _png(im,dict(scores=scores,model_sha256=qt.release()["model_sha256"],research_only=True))
