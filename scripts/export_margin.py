"""Recreate paired comparisons and meeting briefs using public fixtures only."""
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import sys
from zipfile import ZipFile, ZIP_DEFLATED

from PIL import Image
from pypdf import PdfReader
from reportlab.pdfgen import canvas

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from nora import margin as m
from nora.compound_review import create_compound_project
from nora.margin_pdf import candidate_pdf,candidate_page,W,H,text,box,figure,header,INK,MUTED,TEAL,RED
from nora.margin_visuals import candidate_png,comparison_png,ARMS,pct
from nora.structure_prediction_service import save_structure_prediction

NAMES = ("Fluoxetine","Digoxin","Clozapine","Tacrolimus","Ibuprofen","Acetaminophen")


def example(name):
    choices = {r["smiles"] for r in m.nam.replay.records()["oof"] if r["name"].lower()==name.lower()}
    if len(choices)!=1:
        raise ValueError("Ambiguous structure")
    p = m.nam.engine.parse_structure(smiles=next(iter(choices)))
    run = save_structure_prediction(create_compound_project(name),p,m.nam.engine.predict_structure(p),candidate_label=name)
    return m.screen(run)


def encode(obj):
    return json.dumps(obj,ensure_ascii=False,allow_nan=False,indent=2).encode()


def table(c,y,headers,rows,widths):
    box(c,40,y,680,34,INK)
    for j,row in enumerate([headers]+rows):
        if j%2==1:
            box(c,40,y+34*j,680,34)
        x=51
        for cell,width in zip(row,widths,strict=True):
            text(c,x,y+22+34*j,str(cell),12,"#ffffff" if j==0 else INK,not j or x==51,width-6)
            x+=width


def footer(c,page,links):
    for x,(label,key) in enumerate(links):
        left = 40+x*165
        text(c,left,914,label,11.5,TEAL,True,155)
        c.linkURL(m.SOURCES[key],(left,H-919,left+104,H-899),relative=0,thickness=0)
    text(c,40,961,"NTR     /     연구용 비교     ·     임상 독성 확정, 안전 용량 또는 전임상 시험 면제의 근거로 사용할 수 없습니다.",11,MUTED)
    text(c,677,961,f"0{page} / 04",11,TEAL,True,54)
    c.showPage()


def brief(digoxin):
    out = BytesIO()
    c = canvas.Canvas(out,pagesize=(W,H),pageCompression=1,invariant=1)
    c.setTitle("NTR | 노출과 오탐 검증")
    c.setAuthor("ToxiGuard NTR")
    rep = m.report()["metrics"]
    def total(arm,k):
        return sum(v[arm][k] for v in rep.values())
    b,e = "baseline","exposure"
    fp,fn = total(b,"fp")-total(e,"fp"),total(e,"fn")-total(b,"fn")
    header(c,f"오탐은 {fp}건 줄고 미탐은 {fn}건 늘었습니다",
           "공개 의약품 1,044종에서 장기별 분류 1,774건을 검증했습니다. 같은 골격의 약물은 같은 그룹에 배정했습니다.",
           "검증 브리핑     /     01    의약품 비교")
    for i,(key,title,color) in enumerate((("fp","오탐    /    음성을 양성으로 분류",TEAL),("fn","미탐    /    양성을 음성으로 분류",RED))):
        x = 40+346*i
        box(c,x,154,334,89)
        text(c,x+16,181,title,13,MUTED,True)
        text(c,x+16,222,f"{total(b,key)}건   →   {total(e,key)}건",23,color,True)
    figure(c,comparison_png(),40,263,680,445)
    box(c,40,735,680,129,INK)
    text(c,58,770,"판정 기준은 유지하고, 실측값과 불일치 사유를 보여줍니다.",17,"#94e4d6",True)
    text(c,58,805,"신장에서 기존 미탐 14건을 회복했지만 새로 25건을 놓쳤습니다. 세 장기 모두 개선 기준을 충족하지 못했습니다.",12,"#ffffff")
    text(c,58,835,"실측과 사람 노출이 함께 있는 819건에서도 오탐은 149건에서 145건으로, 미탐은 55건에서 61건으로 바뀌었습니다.",12,"#ffffff")
    footer(c,1,[(k,k) for k in ("DILIrank 2.0","DICTrank","DIRIL","SPD")])
    header(c,"어느 단계에서 판정이 바뀌었나",
           "기존 구조 점수와 같은 약물을 비교했습니다. 5분할에서 학습 3개, 보정 1개, 평가 1개 그룹을 사용했습니다.",
           "검증 브리핑     /     02    모델과 검증 자료")
    data = []
    for arm,label in ARMS.items():
        data.append([label[0],total(arm,"fp"),total(arm,"fn"),total(arm,"new_misses"),total(arm,"recovered"),
                     pct(1-total(arm,"fn")/1178),pct(1-total(arm,"fp")/596)])
    table(c,160,["전략","오탐","미탐","새 미탐","회복","민감도","특이도"],data,[197,63,64,80,70,99,98])
    text(c,40,435,"보정군에서 미탐이 늘지 않고 오탐이 줄어든 경우에만 비교 기준을 바꿨습니다. 마지막 행은 0.50 고정입니다.",12,MUTED)
    text(c,40,462,"구조 기술자와 분자 지문에 시험값을 더한 뒤 사람 Cmax를 추가했습니다. 미측정은 음성으로 대치하지 않았습니다.",12,MUTED)
    text(c,40,519,"균형정확도 변화의 불확실성",18,INK,True)
    data = []
    for label,r in zip(("간","심장","신장"),rep.values()):
        ci = r[e]["balanced_accuracy_delta_ci"]
        data.append([label,r["paired"],pct(r[b]["balanced_accuracy"]),pct(r[e]["balanced_accuracy"]),
                     f"{ci[0]*100:.2f} ~ {ci[1]*100:+.2f}"])
    table(c,540,["장기","실측·노출 연결","기존","결합 전략","차이의 95% 구간 (%p)"],data,[85,145,108,130,200])
    text(c,40,708,"골격 단위로 1,000번 짝지어 복원추출한 결과입니다. 세 구간 모두 0을 포함합니다.",13,MUTED)
    text(c,40,750,"추가 비교    /    LiverTox 43종",16,TEAL,True)
    text(c,40,784,"기존 모델과 골격이 겹치지 않는 약물에서 오탐이 28건에서 26건으로 줄고 미탐은 두 전략 모두 0건이었습니다.",12)
    text(c,40,813,"실측과 노출을 함께 연결한 약물은 6종입니다. 이 결과만으로 노출 자료가 성능을 높였다고 결론 내릴 수 없습니다.",12)
    footer(c,2,[(k,k) for k in ("HepG2 24h","HEK293 24h","DILImap","SPD")])
    header(c,"간 시험 두 종류를 비교할 수 있었던 약물은 67종입니다",
           "Proctor 등의 약물 110종에서 연구 내 DILI 분류와 두 시험의 결과를 대조했습니다. 모델 학습에는 쓰지 않았습니다.",
           "검증 브리핑     /     03    별도 간 연구")
    figure(c,comparison_png("tissue"),40,151,680,324)
    text(c,40,518,"연구 내 비교 기준에 따른 차이",17,INK,True)
    data = []
    for cut in m.CUTS:
        r = m.study(cut)
        pair = lambda key:f"{r['phh'][key]} → {r['tissue'][key]}"
        data.append([f"< {cut}",r["paired"],110-r["paired"],r["held_positives"],pair("fp"),pair("fn")])
    table(c,545,["IC50 / 총 Cmax","비교 가능","보류","보류 중 양성","오탐","미탐"],data,[158,110,84,122,96,94])
    text(c,40,746,"첫 행이 주 분석입니다. 비교 기준에 따라 분모가 달라지므로 행 간 오류 건수만으로 성능을 비교할 수 없습니다.",12,MUTED)
    text(c,40,790,"왜 43종을 보류했나",16,RED,True)
    text(c,40,822,"원본 셀의 부등호와 근사 표시를 복원했습니다. 배수가 기준을 가로지르거나 원값이 맞지 않으면 판정을 보류했습니다.",12)
    text(c,40,851,"미세조직 표에서 수치나 부등호가 맞지 않은 7종도 포함합니다. 다음 장은 디곡신의 실제 앱 보고서입니다.",12)
    footer(c,3,[("Proctor et al. 2017","Proctor")])
    candidate_page(c,digoxin,label="Digoxin")
    c.save()
    return out.getvalue()


def export(out):
    files = {f:(ROOT/"docs"/f).read_bytes() for f in ("MARGIN_KR.md","NME_REPLAY_KR.md","LIVERTOX_PROTOCOL_KR.md")}
    files.update({f:(ROOT/"data"/f).read_bytes() for f in ("margin.json","margin_assays.json")})
    for mode in ("oof","frozen","livertox","tissue"):
        for key in (m.CUTS if mode=="tissue" else ("all",) if mode=="livertox" else m.SCOPES):
            prefix = f"NTR_margin_{mode}_{key}"
            if mode=="tissue":
                report,rows = m.study(key),m.study_rows(key)
                args = dict(cut=key)
            else:
                report,rows = m.report(mode,key),m.assessed(mode,key)
                args = dict(scope=key)
            files[prefix+".json"] = encode(report)
            files[prefix+".csv"] = m.nam.export(rows)
            for lang in ("ko","en"):
                files[f"{prefix}_{lang}.png"] = comparison_png(mode,language=lang,**args)
    files["changed_calls.csv"] = m.nam.export([r for r in m.assessed() if r["baseline"]!=r["exposure"]])
    for name in NAMES:
        data = example(name)
        files[name+".json"] = encode(data)
        for lang in ("ko","en"):
            files[f"{name}_{lang}.png"] = candidate_png(data,lang)
            files[f"{name}_{lang}.pdf"] = candidate_pdf(data,lang,name)
    pdf = brief(json.loads(files["Digoxin.json"]))
    for k,v in files.items():
        if k.endswith(".png"):
            with Image.open(BytesIO(v)) as pic:
                if json.loads(pic.info["ntr_evaluation"])!=json.loads(files[k[:-7]+".json"]):
                    raise ValueError(k)
                pic.verify()
        if k.endswith(".pdf"):
            pages=PdfReader(BytesIO(v)).pages
            if len(pages)!=1 or "\x00" in pages[0].extract_text():
                raise ValueError(k)
    files["SHA256SUMS.txt"] = "".join(f"{sha256(v).hexdigest()}  {k}\n" for k,v in files.items()).encode()
    out.mkdir(parents=True,exist_ok=True)
    target = out/"NTR_exposure_v0.33.0.zip"
    with ZipFile(target,"w",compression=ZIP_DEFLATED) as archive:
        for k,v in files.items():
            (out/k).write_bytes(v)
            archive.writestr(k,v)
    with ZipFile(target) as archive:
        if archive.testzip() or any(archive.read(k)!=v for k,v in files.items()):
            raise ValueError("Archive verification failed")
    brief_path = (out.parents[1]/"output"/"pdf" if out.parent.name=="validation_reports" else out)/"NTR_exposure_v0.33.0.pdf"
    brief_path.parent.mkdir(exist_ok=True,parents=True)
    brief_path.write_bytes(pdf)
    print(target,len(files),"verified",brief_path)


if __name__=="__main__":
    export(Path(sys.argv[1]))
