"""Generate the same bilingual figures for the dashboard and file exports."""
from functools import lru_cache
from io import BytesIO
import json

from PIL import Image, ImageDraw, PngImagePlugin

from . import livertox_challenge as lv
from .nme_visuals import NAMES, INK, MUTED, TEAL, RED, BLUE, pct
from .structure_prediction import draw_structure_png
from .structure_prediction_visuals import _text, ASSET_ROOT


def _frame(height, title, subtitle):
    image = Image.new("RGB",(1400,height),"#eff5f8")
    draw = ImageDraw.Draw(image)
    draw.rectangle((0,0,1400,136),fill=INK)
    _text(draw,(40,21),"NTR   /   EVIDENCE REVIEW   ·   "+subtitle,20,"#8be2d8",True,1310)
    _text(draw,(40,61),title,38,"white",True,1310)
    return image,draw


def _png(image,receipt):
    output=BytesIO()
    info=PngImagePlugin.PngInfo()
    info.add_text("ntr_evaluation",json.dumps(receipt,allow_nan=False))
    image.save(output,format="PNG",pnginfo=info)
    return output.getvalue()


@lru_cache(maxsize=6)
def challenge_png(scope, language):
    t=lambda k,e:e if language=="en" else k
    s=lv.performance(scope)
    if not s["n"]:
        raise ValueError("No eligible records")
    name={"all":t("전체","All"),"recent":t("2022년 이후 승인","Approved since 2022"),
          "inside":t("기존 적용 범위 안","In domain")}[scope]
    image,d=_frame(750,t("간독성   /   외부 자료 비교","Liver   /   External reference comparison")+
                   "     ·     "+name+f"    n={s['n']}", "NIH LiverTox     /     SMILES     /     0.50")
    m=s["baseline"]
    with Image.open(ASSET_ROOT/"liver.png") as icon:
        icon=icon.convert("RGBA")
        icon.thumbnail((100,100))
        image.paste(icon,(1257,18),icon)
    for i,(label,value,unit) in enumerate([
        (t("정확도","Accuracy"),pct(m["accuracy"]),t("공개 분류와 일치","Matches")),
        (t("균형정확도","Balanced accuracy"),pct(m["balanced_accuracy"]),t("민감도와 특이도의 평균","Mean of two rates")),
        (t("적용 범위 안","In domain"),f'{s["inside"]} / {s["n"]}',t("기존 모델 기준","Baseline limits")),
        (t("골격 그룹","Scaffolds"),str(s["n_scaffolds"]),t("기존 골격 중복 제외","Known scaffolds excluded"))]):
        x=36+335*i
        d.rounded_rectangle((x,163,x+316,336),18,fill="white")
        _text(d,(x+22,181),label,24,MUTED,True)
        _text(d,(x+22,222),value,40,INK,True)
        _text(d,(x+22,291),unit,18,MUTED)
    d.rounded_rectangle((36,360,1356,630),18,fill="white")
    _text(d,(63,377),t("기존 모델의 분류 결과","Baseline classifications"),24,INK,True)
    _text(d,(916,380),t("청록은 일치   /   적갈색은 오류","Teal = match    /    Rust = error"),20,MUTED,True)
    for i,(kind,correct,error,field,caption) in enumerate([
        (t("공개 양성","Positive label"),m["tp"],m["fn"],"sensitivity",t("미탐","Missed")),
        (t("공개 음성","Negative label"),m["tn"],m["fp"],"specificity",t("오탐","False positives"))]):
        y=443+i*88
        n=correct+error
        _text(d,(63,y),kind+f"   {n}",24,INK,True)
        x=322
        d.rectangle((x,y+4,x+570,y+32),fill="#dce6ea")
        if n:
            if error:d.rectangle((x,y+4,x+570,y+32),fill=RED)
            if correct:d.rectangle((x,y+4,x+round(570*correct/n),y+32),fill=TEAL)
        _text(d,(920,y),pct(m[field]),24,INK,True)
        _text(d,(1090,y),caption+f"   {error}",23,RED if error else INK,True)
        _text(d,(x,y+40),t(f"{correct}건 일치",f"{correct} matches") if n else t("분류 자료 없음","No records"),18,MUTED)
    _text(d,(40,653),t("A·B·C는 양성, E는 음성으로 비교했습니다. 표본에 한 분류만 있으면 균형정확도를 표시하지 않습니다.",
                       "Positive A/B/C, negative E. Balanced accuracy requires both classes."),22,INK,True,1320)
    _text(d,(40,697),t("공개 자료 기반 후향적 비교입니다. 실제 신약의 독성 확률이나 안전성을 확정할 수 없습니다.",
                       "Retrospective comparison only. Patient risk and safety remain undetermined."),21,MUTED)
    return _png(image,{"scope":scope,"sha256":lv.SHA,"metrics":s})


def review_png(review,language):
    t=lambda k,e:e if language=="en" else k
    public=review.get("public_observations")
    names=review["structures"]
    organ=t(*NAMES[review["endpoint_key"]])
    image,d=_frame(885,names["parent"]["name"][:80]+"    /    "+organ+t(" · 구조와 시험 근거"," · Structures and evidence"),
                   "PUBLIC CASE" if public else "SESSION REVIEW")
    for i,key in enumerate(("parent","metabolite")):
        x=36+i*672
        d.rounded_rectangle((x,160,x+650,592),20,fill="white")
        _text(d,(x+23,179),t("모물질","Parent") if not i else t("대사체","Metabolite"),21,TEAL,True)
        if key not in names:
            _text(d,(x+23,275),t("대사체 자료 미입력","No metabolite supplied"),26,MUTED)
            continue
        item=names[key]
        _text(d,(x+185,174),item["name"][:75],26,INK,True,440)
        with Image.open(BytesIO(draw_structure_png(dict(canonical_smiles=item["smiles"],
                                                       structure_sha256=item["structure_sha256"])))) as im:
            im.thumbnail((604,205),Image.Resampling.LANCZOS)
            image.paste(im,(x+(650-im.width)//2,221))
        for j,k in enumerate(NAMES):
            row=next(r for r in item["predictions"] if r["organ"]==k)
            xx=x+20+208*j
            d.rounded_rectangle((xx,437,xx+193,572),12,fill="#f1f6f9")
            _text(d,(xx+14,446),t(*NAMES[k]),21,MUTED,True)
            score=row["score"]
            _text(d,(xx+14,481),f"{score:.3f}" if score is not None else "—",29,INK,True)
            tag={True:t("범위 안","In"),False:t("범위 밖","Out"),None:t("미평가","Unscored")}[row["inside"]]
            _text(d,(xx+14,532),tag+(" · "+row["method"] if score is not None else ""),17,
                  BLUE if row["inside"] else RED,True,172)
    target=review["pharmacology"]
    context=review.get("comparison")
    lines=[(t("약리 표적","Target"),target["target"][:65] if target else "—",
            (t("모물질","Parent") if target["analyte"]=="parent" else t("대사체","Metabolite")) if target else "")]
    if public:
        lines.extend([(t("모물질 총 Cmax 중앙값","Median total Cmax"),f'{public["exposure"]["value"]:.5g} µM',"DILImap"),
                      (t("모물질 간세포 생존율","Parent cell viability"),f'IC10   {public["assay"]["IC10"]} µM',"DILImap"),
                      (t("조건부 농도비","Conditional ratio"),t("보류","Withheld"),t("유리농도 쌍 미확인","Unbound pair missing"))])
    else:
        c=(context or {}).get("input_context",{})
        for f in ("human","assay"):
            r=c.get(f,{})
            v=f'{str(r.get("value",""))[:24]} {r.get("unit") or ""}' if r.get("value") else "—"
            lines.append((("Cmax" if f=="human" else (r.get("metric") or "NAM")),v,r.get("analyte") or ""))
        lines.append((t("조건부 농도비","Conditional ratio"),f'{context["ratio"]:.4g}' if context and context["ratio"] is not None else "—",
                      t("사용자 입력 · 미검증","Unverified inputs")))
    for i,(title,v,caption) in enumerate(lines):
        x=36+335*i
        d.rounded_rectangle((x,611,x+316,767),16,fill="white")
        for y,text,size,color in [(627,title,20,MUTED),(665,v,27,INK),(717,caption,18,TEAL)]:
            _text(d,(x+16,y),text,size,color,True,285)
    _text(d,(40,790),t("OOF는 같은 골격을 제외한 결과, frozen은 배포 모델 결과입니다. 두 점수의 차이로 독성 증감을 판단하지 않습니다.",
                        "OOF excludes the scaffold. Frozen uses released weights. Score differences do not measure changes in toxicity."),20,INK,True,1320)
    _text(d,(40,831),t("분류 기준 0.5   ·   범위 밖은 해석 보류   ·   약리 표적은 독성 지표와 구분   ·   R0–R5 자동 변경 없음",
                       "Threshold 0.5   /   Defer outside domain   /   Target and toxicity endpoints are separate   /   R0–R5 unchanged"),20,MUTED,False,1320)
    return _png(image,{"public":bool(public),"endpoint":review["endpoint_key"]})
