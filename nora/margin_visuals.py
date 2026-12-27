"""Render directly from validated measures. No caching of candidate material."""
from functools import lru_cache

from . import margin as m
from .graph_visuals import NAMES
from .nam_visuals import icon, _frame, _png, _text, pct, INK, MUTED, TEAL, BLUE, RED
from .sensitive_visuals import ACTIONS, _bar

MODES = {"oof":("골격 5분할","Scaffold CV"),"frozen":("고정 시험군","Fixed holdout"),
         "livertox":("간 · LiverTox","Liver · LiverTox"),"tissue":("간세포와 간 미세조직","PHH and microtissues")}
SCOPES = {"all":("전체","All"),"paired":("실측·노출 연결","Assay and exposure"),"inside":("구조 적용 범위 안","In domain")}
ARMS = {"baseline":("기존 구조","Baseline"),"adjusted":("기존 기준 조정","Adjusted baseline"),
        "structure":("새 구조 모델","New structure model"),"assay":("구조 + 실측","Structure + assays"),
        "exposure":("구조 + 실측 + 노출","Structure + assays + exposure"),"fixed":("결합 점수 0.50","Combined at 0.50")}
HOLDS = {"missing":("실측·노출 부족","Missing inputs"),"outside":("구조 범위 밖","Outside domain"),
         "related":("근연 구조","Related chemistry"),"unchanged":("기존 기준 유지","Baseline retained"),
         "unavailable":("모델 사용 불가","Unavailable model"),"border":("경계값 인접","Near cutoff"),
         "discordant":("모델 불일치","Models disagree"),"extrapolation":("입력 범위 확인","Check input range")}
TASKS = dict(ACTIONS,source_review=("고객 자료와 시험 조건 확인","Verify assay conditions and source"),
             patch_review=("hERG 실측 조건과 패치클램프 자료 검토","Review hERG and patch-clamp data"))
ASSAYS = {"liver":"HepG2","kidney":"HEK293","cardiac":"hERG"}


def num(v,q=None):
    return "—" if v is None else (q if q in (">","<","~") else "")+f"{v:.4g}"


def status(r,t):
    a = r["analysis"]
    if a["hold"]:
        return t(*HOLDS[a["reasons"].split("|")[0]])
    return t("검토 신호","Review signal") if a["flag"] else t("경보 없음","No alert")


def observed(r,t):
    v,k = r["measurement"],r["organ"]
    if k=="cardiac":
        return t("hERG 결합 IC50","hERG binding IC50"),num(v["herg"],v["herg_q"])
    val = num(v["ac50"])
    if v["ac50"] is None and v["call24"] is not None:
        val = t("활성","Active") if v["call24"] else t("비활성","Inactive")
    return ASSAYS[k]+" 24 h AC50",val


def candidate_png(result,language="ko"):
    t = lambda ko,en: en if language=="en" else ko
    image,d = _frame(806,t("후보물질의 실측 농도와 사람 노출","Measured concentrations and human exposure"),
                     result["structure_sha256"][:12]+"    /    µM")
    for i,r in enumerate(result["results"]):
        y = 161+i*170
        d.rounded_rectangle((32,y,1368,y+149),20,fill="white")
        icon(image,r["organ"],54,y+23,99)
        _text(d,(175,y+27),t(*NAMES[r["organ"]]),30,INK,True)
        _text(d,(175,y+84),t("직접 입력","Submitted") if r["manual"] else t("공개 자료","Public data"),20,BLUE,True)
        label,val = observed(r,t)
        for x,head,body in ((362,label,val),(647,t("유리 Cmax","Free Cmax"),num(r["measurement"]["free_cmax"]))):
            _text(d,(x,y+24),head,21,MUTED,True)
            _text(d,(x,y+66),body,31,INK,True)
        d.line((857,y+23,857,y+126),fill="#d8e5ee",width=2)
        _text(d,(888,y+26),status(r,t),25,RED if r["analysis"]["hold"] else TEAL,True,459)
        _text(d,(888,y+80),t(*TASKS[r["actions"][0]]),20,INK,True,454)
    _text(d,(42,698),t("—  연결된 수치 없음      >  시험값의 하한      비활성  해당 조건에서 비활성으로 기록",
                        "—  No linked value      >  Lower bound      Inactive  Reported under assay conditions"),21,INK,True)
    _text(d,(42,746),t("유리 Cmax와 시험 농도는 별도 수치입니다. 범위 밖 또는 불확실한 경우 비교 점수를 보류합니다.",
                        "Free Cmax and assay concentrations are distinct. Uncertain or out-of-domain scores are withheld."),20,MUTED)
    return _png(image,result)


def _paired_card(d,x,y,width,title,n,old,new,label,t):
    d.rounded_rectangle((x,y,x+width,y+160),18,fill="white")
    _text(d,(x+25,y+16),title+"   /   "+str(n),22,MUTED,True)
    _text(d,(x+25,y+66),f"{old} → {new}",32,TEAL if new<old else RED if new>old else INK,True)
    _text(d,(x+26,y+119),label,18,MUTED)
    _bar(d,x+220,y+65,old/n if n else 0,width-253,BLUE)
    _bar(d,x+220,y+97,new/n if n else 0,width-253,TEAL if new<=old else RED)


@lru_cache(maxsize=16)
def comparison_png(mode="oof",scope="all",language="ko",cut=10):
    t = lambda ko,en: en if language=="en" else ko
    if mode=="tissue":
        report = m.study(cut)
        n = report["paired"]
        a,b = report["phh"],report["tissue"]
        image,d = _frame(663,t("일차 간세포 48시간 → 간 미세조직 14일","Primary hepatocytes 48 h → microtissues 14 d"),
                         f"Proctor et al.    /    IC50 ÷ "+t("총 Cmax","total Cmax")+f" < {cut}")
        for i,(label,v) in enumerate(((t("연구 약물","Study drugs"),110),(t("비교 가능","Paired"),n),
                                       (t("판정 보류","Unresolved"),110-n),(t("보류 중 양성","Positive among held"),report["held_positives"]))):
            x = 38+i*339
            _text(d,(x,176),label,23,MUTED,True)
            _text(d,(x,224),str(v),42,TEAL if i==1 else INK,True)
        for j,(key,label,den,metric) in enumerate((("fp",t("오탐","False alarms"),a["tn"]+a["fp"],"specificity"),
                                                  ("fn",t("미탐","Misses"),a["tp"]+a["fn"],"sensitivity"))):
            _paired_card(d,32+j*675,313,660,label,den,a[key],b[key],
                         t("특이도","Specificity")*(j==0)+t("민감도","Sensitivity")*(j==1)+
                         "   "+pct(a[metric])+" → "+pct(b[metric]),t)
        _text(d,(40,515),t("위 막대는 일차 간세포, 아래는 미세조직입니다. 두 시험 모두 판정할 수 있는 약물만 비교했습니다.",
                            "Top bars show primary hepatocytes, lower bars show microtissues. Only resolved pairs are compared."),22,INK,True)
        _text(d,(40,571),t("연구 내 DILI 분류와 대조했습니다. 근삿값과 불확실한 부등호, 배수 불일치는 보류했습니다.",
                            "Study DILI labels. Approximate, ambiguous or inconsistent ratios are held."),21,MUTED)
        return _png(image,report)
    report = m.report(mode,scope)
    groups = report["metrics"]
    title = t("기존 구조 모델 → 실측·노출 결합 전략","Baseline → assay and exposure strategy")
    height = 369+len(groups)*182
    image,d = _frame(height,title,t(*MODES[mode])+"    /    "+t(*SCOPES[scope])+f"    /    n = {report['total']:,}")
    for x,ko,en in ((49,"장기","Organ"),(345,"오탐 / 음성","False alarms / negatives"),
                    (702,"미탐 / 양성","Misses / positives"),(1044,"균형정확도","Balanced accuracy")):
        _text(d,(x,164),t(ko,en),22,MUTED,True)
    for i,(k,r) in enumerate(groups.items()):
        y=213+i*182
        a,b = r["baseline"],r["exposure"]
        d.rounded_rectangle((33,y,1365,y+158),18,fill="white")
        icon(image,k,55,y+26,104)
        _text(d,(179,y+30),t(*NAMES[k]),29,INK,True)
        _text(d,(180,y+86),f"n = {r['n']}",21,MUTED)
        for x,field,n in ((345,"fp",r["n"]-r["positive"]),(702,"fn",r["positive"])):
            old,new = a[field],b[field]
            c = TEAL if new<old else RED if new>old else INK
            _text(d,(x,y+22),f"{old} → {new}",31,c,True)
            _text(d,(x+205,y+33),f"/ {n}",20,MUTED)
            _bar(d,x,y+86,old/n,271,BLUE)
            _bar(d,x,y+115,new/n,271,c)
        _text(d,(1044,y+26),pct(a["balanced_accuracy"])+" → "+pct(b["balanced_accuracy"]),24,INK,True)
        _text(d,(1044,y+85),t(f"새 미탐 {b['new_misses']}  ·  회복 {b['recovered']}",
                             f"New misses {b['new_misses']}  ·  Recovered {b['recovered']}"),19,MUTED)
    _text(d,(40,height-114),t("위 막대는 기존 모델, 아래는 결합 전략입니다. 보정군에서 오탐 감소 조건을 충족하지 못하면 기존 기준을 씁니다.",
                              "Top bars show baseline. Lower bars retain baseline when calibration fails to reduce false alarms."),20,INK,True)
    _text(d,(40,height-64),t("불확실한 사례도 분모에 포함했습니다. 자동 경보와 R0–R5는 유지합니다.",
                             "Held cases remain in the denominator. Current alerts and R0–R5 are unchanged."),20,MUTED)
    return _png(image,report)
