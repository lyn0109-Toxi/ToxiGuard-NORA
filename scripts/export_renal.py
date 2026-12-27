"""Build a self-contained public validation archive and visual briefing."""
from pathlib import Path
from io import BytesIO
from hashlib import sha256
from zipfile import ZipFile,ZIP_DEFLATED
import sys
import json

from PIL import Image
from pypdf import PdfReader
from reportlab.pdfgen import canvas

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from nora import renal as r,renal_visuals as v
from nora.margin_pdf import W,H,text,box,figure,header,INK,TEAL,RED,MUTED
from nora.compound_review import create_compound_project
from nora.structure_prediction_service import save_structure_prediction
from scripts.export_margin import table,encode

EXAMPLES=("Tacrolimus","Nifedipine","Carbamazepine","Ibuprofen","Metformin","Fluoxetine")


def example(name):
    s,={q["smiles"] for q in r.cases() if q["name"]==name}
    eng=r.m.nam.engine
    p=eng.parse_structure(smiles=s)
    return r.screen(save_structure_prediction(create_compound_project("public"),p,eng.predict_structure(p),candidate_label=name))


def footer(c,n):
    for j,(k,label) in enumerate((("DIRIL","FDA DIRIL"),("rat","PubChem 545"),("oct2","Hacker et al."),("ptc","Su et al."),("Shi","Shi et al."))):
        x=40+j*138
        text(c,x,920,label,12,TEAL,True,124)
        c.linkURL(r.SOURCES[k],(x,H-925,x+103,H-905),relative=0,thickness=0)
    text(c,40,964,"공개 자료의 후향적 비교입니다. 임상 안전성, 안전 용량 또는 전임상 시험 면제를 판단하는 근거로 쓸 수 없습니다.",11,MUTED)
    text(c,673,964,f"{n} / 2",11,TEAL,True)
    c.showPage()


def brief(files):
    buf=BytesIO()
    c=canvas.Canvas(buf,pagesize=(W,H),invariant=1,pageCompression=1)
    c.setAuthor("ToxiGuard NTR")
    c.setTitle("신장 미탐 재검토 및 실측자료 검증")
    m=r.report()["metrics"]
    a=m["review"]
    header(c,f"추가 검토로 양성 {a['recovered']}건과 음성 {a['added_fp']}건을 더 확인했습니다",
           "공개 신장독성 분류가 있는 약물 301종을 골격별로 나눠 평가했습니다. 기존 자동 경보와 R0–R5는 유지합니다.",
           "신장 미탐 검증     /     01    모델 비교")
    figure(c,files["NTR_renal_oof_all_ko.png"],40,147,680,425)
    text(c,40,612,"신장 시험값을 더하면 판정이 개선되는가",17,INK,True)
    text(c,40,650,"신장 패널을 제외한 대조군도 놓친 양성 11건을 찾아냈습니다. 추가 오탐은 양쪽 모두 9건이었습니다.",13)
    text(c,40,682,"패널을 포함한 추가 검토의 균형정확도 차이는 -0.4%p이며 95% 구간은 -2.81에서 +2.01%p입니다.",13)
    box(c,40,720,680,151,INK)
    text(c,58,756,"후보물질 화면에는 실측값과 보류 사유를 표시합니다.",17,"#9ae5d9",True)
    text(c,58,793,"구조 범위와 학습 자료 조건을 충족한 추가 검토 3건은 모두 음성이었습니다.",13,"#ffffff")
    text(c,58,830,"별도 문헌 31건에서는 양성 2건 모두 두 방식으로 잡혔고 오탐은 12건에서 16건으로 늘었습니다.",12,"#ffffff")
    footer(c,1)
    header(c,"타크로리무스에서 확인할 수 있는 실측 근거",
           "측정값은 연결된 연구의 관찰값입니다. 신규 모델은 이 물질이 구조 적용 범위를 벗어나 판정을 보류했습니다.",
           "신장 미탐 검증     /     02    후보물질 예시")
    figure(c,files["Tacrolimus_ko.png"],40,145,680,369)
    text(c,40,555,"사람 근위세뇨관의 세포 수 변화는 대조군 대비 log2 변화에 기반합니다. 임상 독성 확률로 환산하지 않습니다.",12)
    text(c,40,608,"공개 약물 301종 중 70종에 시험을 연결했습니다",17,INK,True)
    table(c,633,["시험자료","연결 약물","측정 항목"],[
        ["랫드 근위세뇨관","30종","ATP 기반 세포 생존율 판정"],
        ["사람 OCT2","45종","메트포르민과 MPP+의 수송 억제율"],
        ["사람 근위세뇨관","8종","HPTC-A 세포 수 및 핵 γH2AX 강도 변화"]],
        [195,113,372])
    text(c,40,810,"시험 간 중복이 있습니다. 연결된 70종 중 50종은 기존 구조 적용 범위 밖입니다.",13)
    text(c,40,849,"이전 노출 전략에서 새로 놓친 25종 중 11종에 실측이 연결됐습니다. 나머지 14종은 자료 공백으로 남습니다.",12)
    footer(c,2)
    c.save()
    content=buf.getvalue()
    doc=PdfReader(BytesIO(content))
    if len(doc.pages)!=2 or any(len(page["/Annots"])!=5 for page in doc.pages):
        raise ValueError("Missing pages or citations")
    return content


def export(out):
    out.mkdir(parents=True,exist_ok=True)
    files={"RENAL_KR.md":(ROOT/"docs/RENAL_KR.md").read_bytes()}
    for mode in r.MODES:
        for scope in v.SCOPES:
            prefix=f"NTR_renal_{mode}_{scope}"
            data=r.report(mode,scope)
            files[prefix+".json"]=encode(data)
            files[prefix+".csv"]=r.m.nam.export(r.cases(mode,scope))
            for lang in ("ko","en"):
                files[prefix+"_"+lang+".png"]=v.comparison(mode,scope,lang)
    for name in EXAMPLES:
        data=example(name)
        files[name+".json"]=encode(data)
        for lang in ("ko","en"):
            files[name+"_"+lang+".png"]=v.candidate(data,lang)
    for k,flag in (("prior_misses","prior_miss"),("additional_review","extra_review")):
        files[k+".csv"]=r.m.nam.export([a for a in r.cases() if a[flag]])
    for key,value in files.items():
        if key.endswith(".png"):
            with Image.open(BytesIO(value)) as image:
                if json.loads(image.info["ntr_evaluation"])!=json.loads(files[key[:-7]+".json"]):
                    raise ValueError("Figure does not match source")
                image.verify()
    pdf=brief(files)
    filename="NTR_renal_v0.34.0"
    files[filename+".pdf"]=pdf
    files["SHA256SUMS.txt"]="".join(f"{sha256(value).hexdigest()}  {key}\n" for key,value in files.items()).encode()
    with ZipFile(out/(filename+".zip"),"w",ZIP_DEFLATED) as archive:
        for key,value in files.items():
            (out/key).write_bytes(value)
            archive.writestr(key,value)
    print(len(files),out)


if __name__=="__main__":
    export(Path(sys.argv[1]))
