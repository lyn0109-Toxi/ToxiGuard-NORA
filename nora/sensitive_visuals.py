"""Read-only, bilingual error comparisons and review order."""
from functools import lru_cache

from . import sensitive as sc
from .graph_visuals import NAMES, DRUGS
from .nam_visuals import icon, _frame, _png, _text, pct, INK, MUTED, TEAL, BLUE, RED

MODES = {"oof":("의약품 · 골격 5분할","Drugs · five scaffold folds"),
         "frozen":("의약품 · 고정 시험군","Drugs · fixed holdout"),
         "patch":("hERG · 별도 패치클램프","hERG · external patch clamp"),
         "bounded":("hERG · 억제율 0~100%만","hERG · 0–100% subset")}
ARMS = {"baseline":("기존 구조","Baseline"),"equal":("동등 가중","Equal weights"),
        "weighted":("양성 5배","5x positive"),"candidate":("민감도 우선","Sensitivity"),
        "restricted":("특이도 우선 · 탐색","Specificity · exploratory"),"retained":("기존 또는 추가","Union of alerts"),
        "graph":("그래프","GNN"),"ensemble":("지문 + 그래프","Mean of both")}
REASONS = {"discordant":("두 시험 불일치","Assays disagree"),"active":("실측 활성","Activity observed"),
           "conflict":("예측과 실측 불일치","Prediction conflict"),"signal":("기존 모델 경보","Baseline alert"),
           "gap":("시험 자료 부족","Evidence gap"),"limited":("해석 보류","Interpretation held"),
           "review":("조건 검토","Check conditions")}
ACTIONS = {
    "PHH":("사람 간세포 생존율","Human hepatocyte viability"),
    "BSEP":("BSEP 억제","BSEP inhibition"),
    "mitochondria":("미토콘드리아 기능","Mitochondrial function"),
    "liver_review":("간 시험 조건 검토","Check liver assay conditions"),
    "HPTC":("근위세뇨관 세포 손상","Proximal tubule injury"),
    "tubule_review":("세뇨관 실측값 검토","Review tubule measurements"),
    "HO-1":("HO-1 반응 검토","Review HO-1 response"),
    "patch_review":("hERG 실측 조건과 패치클램프 자료 검토","Review hERG conditions and patch-clamp evidence"),
    "patch":("hERG 패치클램프 자료 확보","Obtain hERG patch-clamp data"),
    "ache_review":("AChE 시험 간섭 검토","Review AChE assay interference"),
    "ache":("AChE 억제 자료 검토","Review AChE inhibition data"),
}


def _bar(d, x, y, value, width, color):
    d.rounded_rectangle((x,y,x+width,y+12),6,fill="#e5edf2")
    if value:
        end = max(2,round(width*value))
        d.rounded_rectangle((x,y,x+end,y+12),min(6,end//2),fill=color)


def _patch(rep,t):
    m = rep["metrics"]["herg"]
    title = t("hERG 차단 신호를 얼마나 구분했나","How well did models distinguish hERG blockade?")
    image,d = _frame(895,title,t(*MODES[rep["mode"]])+f"    /    n = {m['n']:,}")
    icon(image,"cardiac",43,151,94)
    _text(d,(159,165),t("10 µM 억제율 50% 초과","Over 50% inhibition at 10 µM")+
          t(f"   ·   양성 {m['positive']}건",f"   ·   {m['positive']} positives"),29,INK,True)
    _text(d,(160,211),t("기존 시험표와 FDA 참조군의 골격을 제외한 전기생리 시험",
                        "Electrophysiology after excluding prior assay and FDA reference scaffolds"),21,MUTED)
    for x,h in zip((67,408,548,700,957,1215),[t("모델","Model"),t("미탐","FN"),t("오탐","FP"),
                                               t("민감도","Sensitivity"),t("특이도","Specificity"),t("정밀도","PPV")]):
        _text(d,(x,264),h,21,MUTED,True)
    for i,arm in enumerate(("baseline","graph","ensemble","equal","weighted","candidate","restricted")):
        a = m[arm]
        y = 309+69*i
        d.rounded_rectangle((34,y-6,1364,y+53),12,fill="#d7ede9" if arm=="candidate" else "white")
        label = t("지문","Fingerprint") if arm=="baseline" else t(*ARMS[arm])
        if arm=="candidate":
            label += f"   {rep['target']}%"
        _text(d,(67,y+5),label,23,INK,True,328)
        for x,key in ((408,"fn"),(548,"fp"),(1215,"precision")):
            _text(d,(x,y+5),pct(a[key]) if key=="precision" else f"{a[key]:,}",24,INK,True)
        for x,key,color in ((700,"sensitivity",TEAL),(957,"specificity",BLUE)):
            _text(d,(x,y+5),pct(a[key]),22,color,True)
            _bar(d,x+95,y+16,a[key],109,color)
    _text(d,(43,826),t("채널 억제 비교용입니다. 임상 심장독성 판정에 적용하지 않습니다.",
                        "Channel blockade only. Clinical cardiotoxicity is a separate endpoint."),24,INK,True)
    return _png(image,rep)


@lru_cache(maxsize=24)
def comparison_png(mode="oof",target=95,language="ko"):
    t = lambda ko,en: en if language=="en" else ko
    rep = sc.report(mode,target)
    if "herg" in rep["metrics"]:
        return _patch(rep,t)
    title = t("미탐을 줄이면 오탐은 얼마나 늘어날까?","How many more false alarms accompany fewer misses?")
    image,d = _frame(884,title,t(*MODES[mode])+f"    /    n = {rep['n']:,}")
    for i,(k,m) in enumerate(rep["metrics"].items()):
        x=29+i*451
        d.rounded_rectangle((x,163,x+437,749),20,fill="white")
        icon(image,k,x+21,181,91)
        _text(d,(x+128,185),t(*NAMES[k])+f"    n = {m['n']}",28,INK,True)
        _text(d,(x+129,233),DRUGS[k]+f"    /    + {m['positive']}",20,MUTED)
        for j,(key,ko,en) in enumerate((("fn","미탐","Misses"),("fp","오탐","False alarms"))):
            y = 301+127*j
            a,b = m["baseline"][key],m["candidate"][key]
            _text(d,(x+26,y+10),t(ko,en),23,MUTED,True)
            _text(d,(x+189,y),f"{a} → {b}",35,TEAL if b<a else RED if b>a else INK,True)
            denom = m["positive"] if key=="fn" else m["n"]-m["positive"]
            _bar(d,x+25,y+64,a/denom,385,BLUE)
            _bar(d,x+25,y+86,b/denom,385,TEAL if b<a else RED if b>a else INK)
        d.line((x+25,564,x+408,564),fill="#dce8ed",width=2)
        for j,(key,ko,en) in enumerate((("sensitivity","민감도","Sensitivity"),("specificity","특이도","Specificity"),
                                        ("accuracy","정확도","Accuracy"))):
            y=586+j*48
            _text(d,(x+25,y),t(ko,en),20,MUTED,True)
            _text(d,(x+166,y),pct(m["baseline"][key])+"  →  "+pct(m["candidate"][key]),23,INK,True)
    _text(d,(39,773),t(f"기존 구조 모델 → 보정군 민감도 목표 {target}%   ·   미탐 비용을 오탐의 5배로 가정",
                        f"Baseline → {target}% calibration sensitivity target   ·   assumed 5:1 cost of missed positives"),24,INK,True)
    _text(d,(39,821),t("위 막대는 기존 모델, 아래는 비교 모델입니다. 막대 길이는 양성 또는 음성 중 오류 비율입니다.",
                        "Top bar = baseline. Lower bar = candidate. Length shows errors within positives or negatives."),20,MUTED)
    return _png(image,rep)


def clinical_label(r,t):
    if r is None:
        return t("시험만 평가","Assay only")
    if r["reasons"] == "outside":
        return t("범위 밖 · 보류","Outside · held")
    if r["deferred"]:
        return t("해석 보류","Held")
    return t("검토 신호","Review signal") if r["retained"] else t("추가 신호 없음","No added signal")


def candidate_png(result,language="ko"):
    t = lambda ko,en: en if language=="en" else ko
    image,d = _frame(890,t("어떤 시험 자료를 먼저 확인할까요?","Which assay data should be checked first?"),
                     t("후보물질 검토 순서","Candidate review order")+"    /    "+result["structure_sha256"][:12])
    for i,r in enumerate(result["plan"]):
        k,y = r["organ"],160+150*i
        d.rounded_rectangle((32,y,1364,y+134),20,fill="white")
        _text(d,(57,y+42),f"{i+1:02d}",31,BLUE,True)
        icon(image,k,121,y+21,91)
        _text(d,(235,y+21),t(*NAMES[k]),27,INK,True)
        _text(d,(235,y+72),clinical_label(r["clinical"],t),19,MUTED,False,206)
        color = RED if r["reason"] in sc.PRIORITY[:3] else TEAL
        _text(d,(467,y+25),t(*REASONS[r["reason"]]),24,color,True,334)
        calls = [t("미측정","Missing") if a["call"] is None else
                 t("활성","Active") if a["call"] else t("비활성","Inactive") for a in r["assays"]]
        _text(d,(468,y+74),"   /   ".join(calls),19,MUTED)
        d.line((797,y+23,797,y+110),fill="#dce8ed",width=2)
        tasks = [t(*ACTIONS[a]) for a in r["actions"]]
        _text(d,(827,y+27),tasks[0],22,INK,True,517)
        _text(d,(827,y+74),"  ·  ".join(tasks[1:]) or t("시험법과 원자료 확인","Check method and source data"),19,MUTED,False,513)
    _text(d,(43,778),t("두 실측값은 서로 다른 공개 시험의 판정입니다. 미측정은 해당 자료에 판정이 없다는 뜻입니다.",
                        "Calls are from two public assays. Missing means no usable call in the linked sources."),21,INK,True)
    _text(d,(43,823),t("자료 검토 순서입니다. 장기별 위험 순위와 필수 시험은 전문가가 별도로 판단합니다.",
                        "Evidence review order only. Organ risk and study requirements need expert assessment."),20,MUTED)
    return _png(image,result)
