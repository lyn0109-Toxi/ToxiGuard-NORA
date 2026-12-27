"""Candidate meeting sheet, locally generated with embedded fonts."""
from io import BytesIO
from reportlab.pdfgen import canvas
from reportlab.lib.colors import HexColor
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics

from . import __version__
from .customer_case_reports import _font_runs,_text_width,_clean
from .margin_visuals import candidate_png, num, TASKS, NAMES, HOLDS, INK, MUTED, TEAL, RED

W,H = 760,1000


def text(c,x,y,value,size=13,color=INK,bold=False,width=682):
    value = _clean(value)
    if _text_width(value,size,bold)>width:
        raise ValueError("Text exceeds the available report width")
    c.setFillColor(HexColor(color))
    for font,segment in _font_runs(value,bold):
        c.setFont(font,size)
        c.drawString(x,H-y,segment)
        x += pdfmetrics.stringWidth(segment,font,size)


def box(c,x,y,w,h,fill="#edf4f7"):
    c.setFillColor(HexColor(fill))
    c.roundRect(x,H-y-h,w,h,9,stroke=0,fill=1)


def figure(c,data,x,y,w,h):
    c.drawImage(ImageReader(BytesIO(data)),x,H-y-h,w,h,preserveAspectRatio=True,mask="auto")


def header(c,title,subtitle,section):
    text(c,40,43,"NTR    /    "+section,13,TEAL,True,540)
    text(c,647,43,"v"+__version__,12,MUTED,True,78)
    text(c,40,93,title,25,INK,True)
    text(c,40,125,subtitle,13,MUTED)


def _optional(value):
    name = _clean(value,100)
    try:
        return name if len(value)<=100 and _text_width(name,25,True)<440 else ""
    except ValueError:
        return ""


def candidate_page(c,result,language="ko",label=""):
    t = lambda ko,en: en if language=="en" else ko
    tag = result["structure_sha256"][:12]
    name = _optional(label) or tag
    header(c,name+"   /   "+t("독성 근거 검토","Evidence review"),
           t("구조별 자료 검토용입니다. 표시 순서는 임상 위험 순위와 구분하세요.",
             "Evidence review only. The display order does not rank clinical risk."),
           t("후보물질 미팅 자료","CANDIDATE BRIEF"))
    figure(c,candidate_png(result,language),40,149,680,392)
    text(c,40,575,t("검토할 시험과 자료","Follow-up questions"),17,INK,True)
    for i,r in enumerate(result["results"]):
        x,y = 40,593+i*54
        if i%2==0:
            box(c,x,y,680,51)
        text(c,x+12,y+21,t(*NAMES[r["organ"]]),13,TEAL,True)
        tasks = "  ·  ".join(t(*TASKS[a]) for a in r["actions"])
        text(c,x+107,y+20,tasks,12,INK,True,555)
        a=r["analysis"]
        if a["hold"]:
            line = t("비교 보류  /  ","Held  /  ")+"  ·  ".join(t(*HOLDS[h]) for h in a["reasons"].split("|"))
        else:
            line = t("연구 점수 / 경계값","Study score / cutoff")+f"   {a['score']:.3f} / {a['cut']:.3f}"
        text(c,x+107,y+41,line,11.5,MUTED,False,555)
    if result["study"]:
        ref = result["study"]
        text(c,40,788,t("별도 간 연구","Liver study")+f"   /   Proctor  S2 · S3   /   CID {ref['cid']}   /   "+t("행 ","row ")+str(ref["row"]),13,TEAL,True)
        pair = [num(ref[a]["ic50"],ref[a]["q"]) for a in ("phh","tissue")]
        text(c,40,814,t("일차 간세포 48 h  /  간 미세조직 14 d","Hepatocytes 48 h  /  Liver microtissues 14 d")+
             f"     IC50   {pair[0]} / {pair[1]} µM",13)
    elif result["source"]:
        text(c,40,788,t("사용자 입력 · 출처 원문은 근거 JSON에 포함","Submitted record · see evidence JSON for full provenance"),13,TEAL,True)
        text(c,40,814,t("선택한 장기에서 공개 모델 입력값을 교체했습니다.","For the chosen organ, submitted values replace public inputs."),12)
    elif (ratio:=next(r["measurement"] for r in result["results"] if r["organ"]=="cardiac").get("reported_ratio")):
        text(c,40,788,t("문헌 대조   /   hERG 결합 IC50 ÷ 유리 Cmax","Published hERG binding IC50 / free Cmax")+
             "    "+num(ratio)+"x",13,TEAL,True)
        text(c,40,814,t("SPD의 결합 시험 배수입니다. 이온 전류 억제와 임상 위험은 별도 검토가 필요합니다.",
                         "SPD binding ratio. Ion current inhibition and clinical risk require separate review."),12)
    else:
        text(c,40,788,t("추가 확인","Before interpretation"),13,TEAL,True)
        text(c,40,814,t("시험계, 노출 시간, 사람 유리농도와 대사체 자료를 확인하세요.",
                         "Check assay system, duration, human free concentration and metabolites."),13)
    box(c,40,840,680,64,INK)
    text(c,55,865,t("모델 점수는 발생 확률로 해석할 수 없습니다. 음성 신호만으로 안전성을 확정하지 않습니다.",
                     "Model scores are not event probabilities. A negative screen cannot establish safety."),12,"#ffffff",True,648)
    text(c,55,888,t("NOAEL·권장 용량·시험 면제를 판단하지 않습니다. 기존 경보와 R0–R5를 유지합니다.",
                     "No NOAEL, dose or waiver decision. Existing alerts and R0–R5 remain unchanged."),12,"#ffffff",False,648)
    for x,key in zip((40,185,335,430,558),("HepG2 24h","HEK293 24h","SPD","DILImap","Proctor")):
        text(c,x,935,key,11,TEAL,True)
        c.linkURL(result["sources"][key],(x,H-940,x+85,H-920),relative=0,thickness=0)
    text(c,40,969,"NTR   /   "+tag+"    ·    "+result["version"][:12]+
         t("    /    상세 시험 번호는 근거 JSON에서 확인하세요.","    /    See evidence JSON for assay IDs."),10,MUTED)
    c.showPage()


def candidate_pdf(result,language="ko",label=""):
    buf = BytesIO()
    c = canvas.Canvas(buf,pagesize=(W,H),pageCompression=1,invariant=1)
    c.setTitle("NTR | Candidate evidence review")
    c.setAuthor("ToxiGuard NTR")
    candidate_page(c,result,language,label)
    c.save()
    return buf.getvalue()
