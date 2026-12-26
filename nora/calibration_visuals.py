"""Paired errors, calibration-in-the-large by bin, and score components."""
from functools import lru_cache

from . import organ_calibration as oc
from .linked_visuals import _frame, _png, _text
from .nam_visuals import icon, MODES, INK, MUTED, TEAL, BLUE, RED, NAMES, pct

SCOPES = {"matched":("실측 연결 전체","All matched"),"common":("기존 결합과 공통","Prior overlap"),
          "exposure":("유리 Cmax 확인","Free Cmax known"),"inside":("기존 범위 내","Inside domain")}
ARMS = {"baseline":("구조","Structure"),"previous":("기존 결합¹","Prior fusion¹"),
        "assay":("새 실측 결합","Assay fusion"),"raw":("노출 반영²","With exposure²"),
        "calibrated":("보정 후","Calibrated")}


def _legend(d,x,y,txt,color):
    d.rounded_rectangle((x,y+5,x+20,y+22),4,fill=color)
    _text(d,(x+29,y),txt,19,INK,True)


@lru_cache(maxsize=24)
def validation_png(mode="oof",scope="matched",language="ko"):
    t = lambda k,e:e if language=="en" else k
    report = oc.report(mode,scope)
    image,d = _frame(888,t("간·신장   /   구조 모델과 보정 모델","Liver & kidney   /   Structure vs calibrated"),
                     t(*MODES[mode])+"    ·    "+t(*SCOPES[scope])+"    /    0.50")
    for index,k in enumerate(oc.ORGANS):
        x = 32+678*index
        d.rounded_rectangle((x,162,x+656,809),24,fill="white")
        icon(image,k,x+20,180,92)
        m = report["metrics"].get(k,{})
        _text(d,(x+128,184),t(*NAMES[k])+"     "+("LiverTox" if mode=="external" and k=="liver"
              else oc.nam.replay.SOURCES[k][0]),29,INK,True)
        if not m.get("n"):
            _text(d,(x+128,233),t("비교 자료 없음","No paired data"),21,MUTED)
            continue
        old,new = m["baseline"],m["calibrated"]
        _text(d,(x+128,232),t(f"비교 {m['n']}건   /   전체 {m['total']}건     ·     양성 {m['positive']}건",
                             f"n = {m['n']} / {m['total']}     ·     {m['positive']} positives"),21,MUTED)
        for j,(field,label) in enumerate((("accuracy",t("정확도","Accuracy")),("fp",t("오탐","False +")),
                                           ("fn",t("미탐","False −")))):
            a = x+[26,292,475][j]
            _text(d,(a,296),label,21,MUTED,True)
            fmt = pct if not j else str
            worse = (new[field]-old[field])*(1 if j else -1)>0
            _text(d,(a,334),fmt(old[field])+" → "+fmt(new[field]),28,RED if worse else TEAL,True)
        d.rounded_rectangle((x+23,397,x+633,458),14,fill="#eef4f8")
        for j,(field,label) in enumerate((("brier","Brier"),("ece","ECE"))):
            _text(d,(x+41+j*302,413),f"{label}   {old[field]:.3f} → {new[field]:.3f}",21,INK,True)
        _legend(d,x+28,489,t("보정 점수 평균","Mean score"),BLUE)
        _legend(d,x+231,489,t("실제 양성 비율","Observed rate"),TEAL)
        _text(d,(x+482,489),t("구간별 표본","Bin count"),19,MUTED)
        for y,label in ((545,"1.0"),(620,"0.5"),(695,"0")):
            _text(d,(x+13,y-10),label,15,MUTED)
            d.line((x+42,y,x+624,y),fill="#d6e3ea",width=2)
        for i,b in enumerate(new["bins"]):
            a = x+88+i*120
            if b["n"]:
                for shift,key,color in ((-31,"predicted",BLUE),(3,"observed",TEAL)):
                    h = round(150*b[key])
                    if h:
                        d.rectangle((a+shift,695-h,a+shift+28,695),fill=color)
            _text(d,(a-33,710),f"{b['low']:.1f}–{b['high']:.1f}",17,INK,True)
            _text(d,(a-29,744),f"n={b['n']}",19,MUTED if b["n"]>=10 else RED)
    _text(d,(44,834),t("Brier·ECE는 낮을수록 좋습니다. 10건 미만 구간은 해석에 주의하세요. 기존 경보는 유지합니다.",
                       "Lower Brier and ECE are better. Interpret bins with n < 10 cautiously. Existing alerts stay active."),22,INK,True,1315)
    return _png(image,report)


def scores_png(result,language="ko"):
    t = lambda k,e:e if language=="en" else k
    rows = result["results"]
    image,d = _frame(235+204*len(rows),t("실측과 노출에 따른 점수 변화","Score changes with assays and exposure"),
                     t("연구용 비교","Research comparison")+"   /   "+t("공개 자료","Public") if result["public"]
                     else t("연구용 비교   /   직접 입력","Research comparison   /   Manual"))
    for i,r in enumerate(rows):
        y = 158+i*204
        d.rounded_rectangle((32,y,1368,y+184),21,fill="white")
        icon(image,r["organ"],50,y+28,96)
        _text(d,(165,y+28),t(*NAMES[r["organ"]]),31,INK,True)
        label = t("고정 시험","Holdout") if result.get("holdout") else (
            "Fold "+str(r["fold"]) if r["fold"]!="frozen" else t("새 구조","New structure"))
        _text(d,(165,y+82),label,21,MUTED)
        _text(d,(60,y+140),t("기존 범위 내","Inside domain") if r["inside"] else
              t("기존 범위 밖","Outside domain"),19,TEAL if r["inside"] else RED,True)
        for j,arm in enumerate(("baseline","assay","raw","calibrated")):
            x = 340+j*255
            label = t(*ARMS[arm]).replace("²","")
            if arm=="raw" and not r["exposure"]:
                label = t("노출값 없음","No exposure")
            score = r[oc.ARMS[arm]]
            color = BLUE if j<3 else TEAL
            _text(d,(x,y+24),label,21,MUTED,True)
            _text(d,(x,y+64),f"{score:.3f}",37,color,True)
            d.rounded_rectangle((x,y+132,x+200,y+145),6,fill="#d9e7ed")
            d.rounded_rectangle((x,y+132,x+round(200*score),y+145),6,fill=color)
            d.line((x+100,y+126,x+100,y+151),fill=INK,width=3)
    _text(d,(43,image.height-58),t("기준선 0.50   ·   개인의 독성 발생 확률이 아닙니다. HEK293은 일반 세포 생존율 시험입니다.",
                                    "Marker at 0.50   ·   Scores do not estimate individual risk. HEK293 measures general viability."),22,INK,True)
    return _png(image,dict(model_sha256=oc.SHA,public=result["public"],results=rows,automatic_decision=False))
