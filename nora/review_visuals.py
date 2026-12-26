"""Bilingual error counts and review workload. No implied probability for a flag."""
from functools import lru_cache

from . import organ_review as rev
from .linked_visuals import _frame, _png, _text
from .nam_visuals import icon, INK, MUTED, BLUE, RED, TEAL, NAMES, pct

MODES = {"oof":("골격 교차검증","Scaffold CV"),"frozen":("고정 시험군","Fixed holdout"),
         "external":("외부 약물","External drugs")}
ARMS = {"baseline":("구조","Structure"),"calibrated":("보정","Calibrated"),"flag":("경보 유지","Either flagged")}
PANELS = {"baseline":("구조","Structure"),"a":("+ HPTC-A","+ HPTC-A"),"ab":("+ HPTC-B","+ HPTC-B"),
          "abh":("+ HK-2","+ HK-2")}


def _bar(d,x,y,v,total,color,width=176):
    d.rounded_rectangle((x,y,x+width,y+15),7,fill="#e1eaf0")
    length = round(width*v/max(1,total))
    if v:
        d.rounded_rectangle((x,y,x+max(3,length),y+15),min(6,length//2),fill=color)


@lru_cache(maxsize=12)
def review_png(mode="oof",inside_only=False,language="ko"):
    t = lambda k,e:e if language=="en" else k
    report = rev.report(mode,inside_only)
    scope = t("기존 범위 내","Inside domain") if inside_only else t("실측 연결 전체","All measured")
    image,d = _frame(820,t("두 모델의 경보를 모두 남기면?","What changes when either model can flag a case?"),
                     t(*MODES[mode])+"   /   "+scope)
    for i,k in enumerate(rev.oc.ORGANS):
        m = report["metrics"][k]
        x = 32+678*i
        d.rounded_rectangle((x,160,x+656,744),22,fill="white")
        icon(image,k,x+18,179,92)
        ref = ("LiverTox" if k=="liver" else "Shi et al.") if mode=="external" else rev.oc.nam.replay.SOURCES[k][0]
        _text(d,(x+128,187),t(*NAMES[k])+"   /   "+ref,28,INK,True)
        _text(d,(x+128,235),t(f"비교 {m['n']}건   ·   양성 {m.get('positive',0)}건   ·   구조 평가 {m['total']}건",
                              f"Paired {m['n']}   ·   Positive {m.get('positive',0)}   ·   Eligible {m['total']}"),20,MUTED)
        if not m["n"]:
            _text(d,(x+44,335),t("이 조건에 맞는 비교 자료 없음","No paired records in this subset"),24,INK,True)
            continue
        _text(d,(x+25,306),t("검토 기준","Rule"),20,MUTED,True)
        _text(d,(x+188,306),t("미탐","Misses"),21,RED,True)
        _text(d,(x+425,306),t("오탐","False positives"),21,BLUE,True)
        for j,key in enumerate(ARMS):
            y = 370+j*66
            if j==2:
                d.rounded_rectangle((x+12,y-14,x+642,y+47),10,fill="#e9f6f3")
            _text(d,(x+24,y),t(*ARMS[key]),20,TEAL if j==2 else INK,True,156)
            for offset,field,color in ((188,"fn",RED),(425,"fp",BLUE)):
                val = m[key][field]
                _text(d,(x+offset,y),str(val),25,color,True)
                _bar(d,x+offset+58,y+9,val,max(m[a][field] for a in ARMS),color,134)
        d.line((x+26,569,x+630,569),fill="#dbe5ea",width=2)
        for j,(txt,val) in enumerate(((t("민감도","Sensitivity"),pct(m["flag"]["sensitivity"])),
                                      (t("해석 보류","Deferred"),str(m["held"])),
                                      (t("검토 필요","Review needed"),f"{m['workload']} / {m['n']}"))):
            left = x+[28,237,425][j]
            _text(d,(left,600),txt,20,MUTED,True)
            _text(d,(left,641),val,30,INK,True)
        _text(d,(x+26,699),t(f"미탐 중 보류 {m['held_misses']}건   ·   경보와 보류가 모두 없었던 미탐 {m['unflagged_misses']}건",
                             f"Misses among deferred cases {m['held_misses']}   ·   Other misses {m['unflagged_misses']}"),17,MUTED,False,604)
    _text(d,(42,772),t("경보 또는 보류에 해당하면 검토합니다. 미탐·오탐은 보류까지 포함한 전체 건수입니다. 막대 길이는 각 열의 최댓값 기준입니다.",
                       "Review includes flagged or deferred cases. Errors include deferrals. Bars use each column’s maximum."),20,INK,True,1310)
    return _png(image,report)


@lru_cache(maxsize=2)
def tubule_png(language="ko"):
    t = lambda k,e:e if language=="en" else k
    report = rev.panel_report()
    m = report["metrics"]
    image,d = _frame(660,t("근위세뇨관 손상   /   실측 패널을 하나씩 추가","Proximal tubule injury   /   Adding measured panels"),
                     t("동일 연구 · 한 골격씩 제외","One study · leave one scaffold out"))
    d.rounded_rectangle((32,160,1368,566),22,fill="white")
    icon(image,"kidney",70,194,167)
    _text(d,(70,398),f"n = {m['n']}",36,INK,True)
    _text(d,(70,455),t(f"양성 {m['positive']}건",f"{m['positive']} positive"),21,MUTED,True)
    _text(d,(70,496),t(f"골격 {m['n_scaffolds']}개",f"{m['n_scaffolds']} scaffolds"),20,MUTED)
    for x,h in ((300,t("누적 입력","Cumulative")), (566,t("균형정확도","Balanced accuracy")),
                (956,t("미탐","Misses")), (1150,t("오탐","False positives"))):
        _text(d,(x,199),h,21,MUTED,True)
    for i,arm in enumerate(PANELS):
        a = m[arm]
        y = 275+71*i
        _text(d,(300,y),t(*PANELS[arm]),24,INK,True)
        _text(d,(566,y),pct(a["balanced_accuracy"]),24,TEAL,True)
        _bar(d,677,y+7,a["balanced_accuracy"],1,TEAL,195)
        _text(d,(956,y),str(a["fn"]),26,RED,True)
        _text(d,(1150,y),str(a["fp"]),26,BLUE,True)
    _text(d,(42,602),t("동일 물질로 비교한 세뇨관 손상 연구입니다. 전체 신장독성 분류 및 외부 검증과 분리합니다.",
                       "This study compares the same substances. Separate from overall renal injury and external testing."),21,INK,True,1310)
    return _png(image,report)
