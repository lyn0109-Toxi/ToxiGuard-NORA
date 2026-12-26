"""Review graphics, with local feature masking drawn on the actual RDKit structure."""
from functools import lru_cache
from io import BytesIO

from PIL import Image
from rdkit import Chem
from rdkit.Chem import rdDepictor
from rdkit.Chem.Draw import rdMolDraw2D

from . import organ_ensemble as model
from .linked_visuals import _frame,_png,_text
from .review_visuals import MODES,NAMES,icon,pct,INK,MUTED,RED,BLUE,TEAL,_bar

METHODS = {"measured":("실측 연결","Assay matched"),"structure":("구조만","Structure only")}
LABELS = {"positive":("양성만 포함","Positive only"),"negative":("음성만 포함","Negative only"),
          "both":("양성·음성 모두 포함","Both classes"),"empty":("두 분류 모두 제외","Neither class")}
ALGS = {"rf":"Random Forest","xgb":"XGBoost","mlp":"MLP","ensemble":"Ensemble"}
COVER = "#e7f4f1"


@lru_cache(maxsize=36)
def validation_png(mode="oof",method="measured",level=90,language="ko"):
    t = lambda k,e:e if language=="en" else k
    rep = model.report(mode,method,level)
    prior = "v0.29" if method=="measured" else t("기존 구조","Structure")
    im,d = _frame(860,t("예측 불확실성과 검토량","Uncertainty and review workload"),
                  t(*MODES[mode])+"   /   "+t(*METHODS[method])+"    ·    "+t("목표 포함률","Target coverage")+f" {level}%")
    for i,k in enumerate(model.oc.ORGANS):
        m = rep["metrics"][k]
        x = 32+678*i
        d.rounded_rectangle((x,162,x+656,785),22,fill="white")
        icon(im,k,x+24,182,90)
        _text(d,(x+130,189),t(*NAMES[k])+f"     n = {m['n']}",30,INK,True)
        _text(d,(x+130,236),t(f"참조 양성 {m['positive']}건   ·   골격 {m['n_scaffolds']}개",
                              f"{m['positive']} reference positives   ·   {m['n_scaffolds']} scaffolds"),20,MUTED)
        d.rounded_rectangle((x+22,295,x+634,422),14,fill=COVER)
        for j,(label,v) in enumerate([(t("관측 포함률","Coverage"),m["coverage"]["rate"]),
                                       (t("양성 포함률","Pos. coverage"),m["by_class"][1]["rate"]),
                                       (t("음성 포함률","Neg. coverage"),m["by_class"][0]["rate"])]):
            a = x+42+j*200
            _text(d,(a,317),label,19,INK,True)
            _text(d,(a,356),pct(v),30,TEAL,True)
        for j,txt in enumerate((t("검토 기준","Rule"),t("미탐","FN"),t("오탐","FP"),t("검토 필요","Review"))):
            _text(d,(x+[33,264,391,505][j],457),txt,21,MUTED,True)
        for j,arm in enumerate(("prior","alert")):
            y = 507+j*61
            _text(d,(x+34,y),prior if not j else t("컨포멀 후보","Conformal"),23,INK,True)
            for x0,field in ((264,"fn"),(391,"fp"),(505,"review")):
                old = m["prior_review"] if field=="review" else m["prior"][field]
                val = (m["review"] if j else old) if field=="review" else m[arm][field]
                color = TEAL if val<old else RED if val>old else INK
                _text(d,(x+x0,y),str(val),26,color,True)
        d.line((x+31,630,x+625,630),fill="#d8e5ea",width=2)
        _text(d,(x+34,657),t("예측 집합","Prediction sets"),19,INK,True)
        for j,key in enumerate(("positive","both","negative","empty")):
            a=x+33+153*j
            label = [t("양성만","Positive"),t("두 분류","Both"),t("음성만","Negative"),t("빈 집합","Neither")][j]
            _text(d,(a,701),label+"  "+str(m["sets"][key]),18,INK,True,143)
            _bar(d,a,740,m["sets"][key],m["n"],[BLUE,MUTED,TEAL,RED][j],124)
    _text(d,(41,811),t("포함률은 참조 분류가 예측 집합에 든 비율입니다. 검토 필요 건수에는 경보와 해석 보류를 중복 없이 포함합니다.",
                       "Coverage counts sets containing the reference class. Review counts the union of alerts and deferrals."),21,INK,True,1310)
    return _png(im,rep)


def _molecule(smiles,effects):
    mol = Chem.MolFromSmiles(smiles)
    if mol is None or len(effects)!=mol.GetNumAtoms():
        raise ValueError("Structure size mismatch")
    rdDepictor.Compute2DCoords(mol,canonOrient=True,clearConfs=True)
    drawer = rdMolDraw2D.MolDraw2DCairo(594,276)
    opts = drawer.drawOptions()
    opts.includeMetadata = False
    opts.useBWAtomPalette()
    opts.padding = .08
    opts.atomHighlightsAreCircles = True
    scale = max(.015,max(map(abs,effects)))
    colors = {}
    for i,v in enumerate(effects):
        if abs(v)<.0005:
            continue
        color = (.99,.44,.23) if v>0 else (.18,.61,.93)
        colors[i] = tuple(1-(1-channel)*(.22+.78*abs(v)/scale) for channel in color)
    rdMolDraw2D.PrepareAndDrawMolecule(drawer,mol,highlightAtoms=list(colors),highlightBonds=[],
                                     highlightAtomColors=colors,highlightAtomRadii={i:.38 for i in colors})
    drawer.FinishDrawing()
    with Image.open(BytesIO(drawer.GetDrawingText())) as pic:
        return pic.convert("RGB")


def candidate_png(smiles,result,language="ko"):
    t = lambda k,e:e if language=="en" else k
    im,d = _frame(931,t("분자 부분구조와 예측 점수","Molecular features and model scores"),
                  "RF   +   XGBOOST   +   MLP    /    "+t("목표 포함률","Target coverage")+f" {result['level']}%")
    for i,k in enumerate(model.oc.ORGANS):
        row = next((r for r in result["results"] if r["organ"]==k),None)
        x = 32+678*i
        d.rounded_rectangle((x,162,x+656,810),22,fill="white")
        icon(im,k,x+22,175,75)
        _text(d,(x+117,192),t(*NAMES[k]),27,INK,True)
        if not row:
            _text(d,(x+40,354),t("적용 조건 미충족 · 계산 보류","Not eligible for scoring"),25,MUTED,True)
            continue
        method = t(*METHODS[row["method"]])
        status = t("해석 보류","Deferred") if row["deferred"] else t("검토용","Research")
        _text(d,(x+255,198),method+"    /    "+status,21,RED if row["deferred"] else TEAL,True,373)
        im.paste(_molecule(smiles,row["effects"]),(x+31,253))
        d.rounded_rectangle((x+22,537,x+634,602),10,fill=COVER)
        _text(d,(x+41,553),t(*LABELS[row["labels"]]),22,TEAL,True)
        _text(d,(x+345,553),"Ensemble   "+f"{row['scores']['ensemble']:.3f}",23,INK,True)
        for j,key in enumerate(("rf","xgb","mlp")):
            y=631+j*54
            v=row["scores"][key]
            _text(d,(x+36,y),ALGS[key],20,INK,True)
            _bar(d,x+221,y+6,v,1,BLUE,273)
            _text(d,(x+531,y),f"{v:.3f}",22,INK,True)
    for x,color,txt in ((48,"#f48250",t("점수를 높인 특성","Raises score")),
                        (400,"#459fe3",t("점수를 낮춘 특성","Lowers score"))):
        d.ellipse((x,835,x+21,856),fill=color)
        _text(d,(x+32,830),txt,21,INK,True)
    _text(d,(740,830),t("색의 세기는 각 장기 안에서만 비교하세요.","Compare intensity within each organ only."),20,MUTED,True,609)
    _text(d,(44,879),t("각 원자에 걸친 구조 특성을 가려 점수 변화를 측정했습니다. 색은 독성 원인이나 실제 분자 변형 효과를 입증하지 않습니다.",
                       "Feature masking measures score changes. Colors do not establish a mechanism or the effect of editing the molecule."),20,INK,True,1312)
    return _png(im,dict(level=result["level"],version=model.SHA,explanation="local_feature_masking",
                        results=result["results"],automatic_decision=False))
