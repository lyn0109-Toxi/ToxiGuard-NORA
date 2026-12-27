"""Four assay readouts, with a separate view for the drug classification replay."""
from functools import lru_cache

from . import graph_nams as g
from .nam_visuals import icon, _frame, _png, _text, pct, INK, TEAL, BLUE, MUTED, RED
from .review_visuals import _bar

MODES = {
    "alternate":("별도 시험법","Alternate assays"),
    "unseen":("별도 시험법 · FDA 골격 제외","Alternate · excluding FDA scaffolds"),
    "primary":("같은 시험법 · 미학습 골격","Same assays · held-out scaffolds"),
    "fda":("FDA 분류 · 전체","FDA classifications · all"),
    "matched":("FDA 분류 · 실측 연결군","FDA classifications · matched"),
}
NAMES = {"liver":("간","Liver"),"kidney":("신장","Kidney"),"cardiac":("심장","Cardiac"),"neural":("신경계","Neural")}
READOUTS = {
    "liver":(("HepG2 세포막 손상","HepG2 membrane damage"),("HepG2 ATP 감소","HepG2 ATP loss")),
    "kidney":(("HEK293 세포막 손상","HEK293 membrane damage"),("HEK293 ATP 감소","HEK293 ATP loss")),
    "cardiac":(("hERG 억제","hERG inhibition"),("hERG 차단","hERG blockade")),
    "neural":(("AChE 억제 · 형광법","AChE inhibition · fluorescence"),("AChE 억제 · 비색법","AChE inhibition · colorimetric")),
}
ARMS = {"baseline":("구조","Structure"),"graph":("그래프","GNN"),"fused":("그래프 + 실측","GNN + assay"),"ensemble":("앙상블","Ensemble")}
DRUGS = {"liver":"DILIrank 2.0","kidney":"DIRIL","cardiac":"DICTrank"}


def _panel(image,d,k,i,title,subtitle):
    x,y = 32+(i%2)*679,160+(i//2)*321
    d.rounded_rectangle((x,y,x+656,y+303),20,fill="white")
    icon(image,k,x+20,y+15,83)
    _text(d,(x+119,y+18),title,26,INK,True,517)
    _text(d,(x+119,y+59),subtitle,19,MUTED,False,512)
    d.line((x+21,y+107,x+635,y+107),fill="#dce8ed",width=2)
    return x,y


@lru_cache(maxsize=30)
def comparison_png(mode="alternate",arm="ensemble",language="ko"):
    t = lambda k,e:e if language=="en" else k
    clinical = g.is_fda(mode)
    if arm not in (("ensemble","graph","fused") if clinical else ("ensemble","graph")):
        raise ValueError("Invalid comparator")
    rep = g.report(mode)
    title = t("의약품 우려 분류와 대조","Drug concern classifications") if clinical else t(
        "구조로 예측한 시험 신호와 실측 비교","Predicted and measured assay responses")
    im,d = _frame(857,title,t(*MODES[mode])+f"    /    {rep['structures']:,} "+t("구조","structures")+f"    ·    n = {rep['n']:,}")
    for i,(k,m) in enumerate(rep["metrics"].items()):
        readout = DRUGS[k] if clinical else t(*READOUTS[k][int(mode!="primary")])
        sub = t(f"양성 {m['positive']:,} / 전체 {m['n']:,}   ·   골격 {m['n_scaffolds']:,}개",
                f"Positive {m['positive']:,} / {m['n']:,}   ·   {m['n_scaffolds']:,} scaffolds")
        x,y = _panel(im,d,k,i,t(*NAMES[k])+"    /    "+readout,sub)
        for dx,label in zip((25,218,451,559),(t("모델","Model"),t("균형정확도","Balanced accuracy"),t("미탐","FN"),t("오탐","FP"))):
            _text(d,(x+dx,y+122),label,18,MUTED,True)
        for j,a in enumerate(("baseline",arm)):
            py = y+171+j*64
            color = TEAL if j else BLUE
            label = t(*ARMS[a]) if j or clinical else t("지문","Fingerprint")
            _text(d,(x+25,py),label,21,INK,True,182)
            _bar(d,x+219,py+9,m[a]["balanced_accuracy"],1,color,113)
            _text(d,(x+342,py),pct(m[a]["balanced_accuracy"]),21,color,True)
            for dx,f in ((452,"fn"),(560,"fp")):
                val,base = m[a][f],m["baseline"][f]
                _text(d,(x+dx,py),str(val),24,TEAL if val<base else RED if val>base else INK,True)
    if clinical:
        x,y = 711,481
        d.rounded_rectangle((x,y,x+656,y+303),20,fill="#deeeed")
        _text(d,(x+30,y+26),t("세 장기의 오류 변화","Changes across three organs"),25,INK,True)
        for j,(f,label) in enumerate((("fn",t("미탐","Misses")),("fp",t("오탐","False alerts")))):
            a,b = [sum(m[key][f] for m in rep["metrics"].values()) for key in ("baseline",arm)]
            px=x+34+298*j
            _text(d,(px,y+89),label,20,MUTED,True)
            _text(d,(px,y+130),f"{a} → {b}",34,RED if b>a else TEAL if b<a else INK,True)
        _text(d,(x+33,y+218),t("같은 약물도 장기별로 따로 셉니다.","Each drug and organ pair counts once."),20,INK,True)
        _text(d,(x+33,y+253),t("신경계는 시험 신호만 제공합니다.","Only assay signals are available for neural effects."),19,MUTED)
    note = t("다섯 골격 집단을 나눠 비교한 결과입니다. 임상 발생률과 개별 약물의 안전성을 뜻하지 않습니다.",
             "Five-fold scaffold validation. Results do not estimate clinical incidence or individual drug safety.") if clinical else t(
             "각 패널은 서로 다른 시험의 반응입니다. 세포·채널·효소 신호만으로 사람의 장기 독성을 판정할 수 없습니다.",
             "These cell, channel and enzyme responses cannot establish human organ toxicity.")
    _text(d,(42,810),note,21,INK,True,1315)
    return _png(im,dict(arm=arm,report=rep))


def candidate_png(result,language="ko"):
    t = lambda k,e:e if language=="en" else k
    im,d = _frame(888,t("구조 예측과 공개 시험 결과","Structure scores and public assay calls"),
                  t("분자 그래프 + 지문   /   장기별 관련 시험 4종","Molecular graph + fingerprint   /   Four assay endpoints"))
    for i,row in enumerate(result["results"]):
        k = row["organ"]
        known = result["training_scaffold"]
        score = row["scores"].get("ensemble")
        label = t("학습 골격 · 점수 비공개","Training scaffold · score withheld") if known else t(
            f"앙상블 {score:.3f}   ·   가장 가까운 구조 유사도 {row['nearest']:.2f}",
            f"Ensemble {score:.3f}   ·   Nearest similarity {row['nearest']:.2f}")
        x,y = _panel(im,d,k,i,t(*NAMES[k])+"   /   "+t(*READOUTS[k][0]),label)
        for j,f in enumerate(("primary","alternate")):
            ref = row[f]
            py = y+130+j*51
            _text(d,(x+26,py),t(*READOUTS[k][j]),19,INK,True,300)
            _text(d,(x+338,py),"AID "+ref["aid"],18,MUTED,True)
            txt,color = {None:(t("미연결","No match"),MUTED),1:(t("양성","Positive"),RED),0:(t("음성","Negative"),BLUE)}[ref["call"]]
            _text(d,(x+520,py),txt,20,color,True)
        reason = []
        if known:
            reason.append(t("학습 골격","Training scaffold"))
        elif row["nearest"]<result["similarity_floor"]:
            reason.append(t("낮은 유사도","Low similarity"))
        if row["discordant"]:
            reason.append(t("측정법 불일치","Assays differ"))
        if row["prediction_conflict"]:
            reason.append(t("예측·실측 불일치","Model mismatch"))
        msg = t("해석 보류","Deferred")+"   ·   "+" / ".join(reason) if reason else t("연구용 비교","Research use")
        d.rounded_rectangle((x+22,y+235,x+634,y+283),10,fill="#fdf0e9" if reason else "#e4f4f1")
        _text(d,(x+37,y+245),msg,16 if len(reason)>2 else 19,RED if reason else TEAL,True,576)
    _text(d,(42,811),t("양성·음성은 해당 시험의 실측 분류입니다. 미연결은 음성이 아닙니다. 점수는 임상 발생 확률이 아닙니다.",
                       "Positive and negative refer to the assay only. Missing is unknown. Scores are not clinical probabilities."),21,INK,True,1314)
    _text(d,(42,848),"NTR   /   "+result["structure_sha256"][:14]+"     ·     "+t("기존 경보와 R0–R5 유지","Existing alerts and R0–R5 preserved"),17,MUTED,True)
    return _png(im,result)
