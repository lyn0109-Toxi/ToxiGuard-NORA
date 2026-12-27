"""Portable figures with the same numeric inputs as the downloaded public records."""
from functools import lru_cache
from . import renal as r
from .nam_visuals import _frame,_png,_text,icon,pct,TEAL,RED,INK,MUTED,BLUE

MODES={"oof":("골격 5분할","Scaffold CV"),"frozen":("고정 시험군","Fixed holdout"),
       "external":("Shi 문헌 비교군","Shi comparison")}
SCOPES={"all":("전체","All"),"linked":("신장 실측 연결","Renal evidence"),
        "inside":("구조 범위 안","In domain"),"outside":("구조 범위 밖","Outside domain")}
ARMS={"baseline":("기존 구조","Baseline"),"exposure":("이전 노출 결합 전략","Previous exposure strategy"),
      "fixed":("새 모델 단독 0.50","New model at 0.50"),"control":("추가 검토 · 신장 패널 제외","Review without renal panel"),
      "review":("추가 검토 · 신장 패널 포함","Review with renal panel"),
      "guarded":("표시 조건까지 적용","With display restrictions")}
REASONS={"outside":("기존 구조 적용 범위 밖","Outside structural domain"),
         "related":("참조 약물과 유사한 구조","Related to a reference drug"),
         "support":("학습 관측 수 또는 입력 범위 확인 필요","Insufficient support or unusual input"),
         "no_data":("일치하는 신장 시험자료 없음","No matching renal measurements"),
         "unsupported":("모델 지원 범위 밖","Unsupported by the model"),
         "not_validated":("추가 검토의 효과가 확인되지 않음","Review benefit unconfirmed")}


@lru_cache(maxsize=24)
def comparison(mode="oof",scope="all",language="ko"):
    t=lambda ko,en:en if language=="en" else ko
    rep=r.report(mode,scope)
    m,c=rep["metrics"],rep["counts"]
    if not m["n"]:
        raise ValueError("Empty cohort")
    n=m["n"]
    sub=t(*MODES[mode])+"    /    "+t(*SCOPES[scope])+f"    ·    n = {n}"
    img,d=_frame(875,t("신장 미탐과 오탐 비교","Kidney alerts and additional review"),sub)
    d.rounded_rectangle((32,161,1368,303),18,fill="white")
    icon(img,"kidney",53,177,109)
    for i,(label,value) in enumerate(((t("신장 실측 연결","Linked renal data"),c["linked"]),
        (t("추가 검토","Additional reviews"),c["extra_review"]),(t("놓쳤던 양성","Positives captured"),m["review"]["recovered"]),
        (t("함께 검토할 음성","Negatives added"),m["review"]["added_fp"]))):
        x=193+i*303
        _text(d,(x,182),label,21,MUTED,True)
        _text(d,(x,222),str(value),40,[BLUE,INK,TEAL,RED][i],True)
    d.rounded_rectangle((32,324,1368,694),18,fill="white")
    for x,label in zip((60,491,696,916,1143),t(("같은 약물에서 비교","미탐","오탐","민감도","균형정확도"),
                                                ("Same cases","Misses","False alarms","Sensitivity","Balanced acc."))):
        _text(d,(x,344),label,21,MUTED,True)
    for i,arm in enumerate(("baseline","control","review","guarded")):
        y=407+i*68
        a=m[arm]
        if arm=="review":
            d.rounded_rectangle((47,y-10,1352,y+47),10,fill="#e1f6f4")
        _text(d,(60,y),t(*ARMS[arm]),23,TEAL if arm=="review" else INK,True)
        for x,key,den in ((491,"fn",m["positive"]),(696,"fp",n-m["positive"])):
            _text(d,(x,y),str(a[key]),25,INK,True)
            d.rounded_rectangle((x+57,y+14,x+168,y+24),4,fill="#e0eaf1")
            if a[key]:
                d.rounded_rectangle((x+57,y+14,x+57+round(111*a[key]/den),y+24),4,fill=BLUE if a[key]==m['baseline'][key] else TEAL if a[key]<m['baseline'][key] else RED)
        for x,key in ((916,"sensitivity"),(1143,"balanced_accuracy")):
            _text(d,(x,y),pct(a[key]),24,INK,True)
    pos=m["positive"]
    _text(d,(45,718),t(f"공개 양성 {pos}건 · 음성 {n-pos}건   /   검토 대상까지 양성으로 가정한 모의 비교입니다.",
                        f"{pos} reference positives and {n-pos} negatives. Additional reviews count as positives in this simulation."),22,INK,True)
    _text(d,(45,773),t("표시 조건은 구조 범위, 신장 실측 입력, 학습 분포입니다. 추가 검토를 실제 경보에 적용하지 않습니다.",
                       "Display checks include domain, renal inputs and training support. Automatic alerts are unchanged."),20,MUTED)
    _text(d,(45,818),t("실측이 없는 약물도 전체에 포함합니다. 같은 약물이 다른 비교군에 다시 등장할 수 있습니다.",
                       "The full cohort includes unmeasured cases. Study groups may overlap."),20,MUTED)
    return _png(img,rep)


def candidate(data,language="ko"):
    t=lambda ko,en:en if language=="en" else ko
    obs=data["measurements"]
    img,d=_frame(758,t("신장 시험에서 직접 관찰한 결과","Measured renal evidence"),data["structure_sha256"][:12])
    val=lambda v:"—" if v is None else f"{v:.4g}"
    rat={None:"—",0:t("비활성","Inactive"),1:t("세포독성 신호","Cytotoxicity signal")}[obs["rat"]]
    panels=[(t("랫드 근위세뇨관","Rat proximal tubule"),t("세포 생존율 · ATP","Cell viability · ATP"),rat,
             "PubChem AID 545"),
            (t("사람 OCT2","Human OCT2"),t("메트포르민 수송 억제율","Metformin uptake inhibition"),
             val(obs["mf20"])+(" %" if obs["mf20"] is not None else ""),t("시험물질 20 µM","Test compound at 20 µM")),
            (t("사람 근위세뇨관","Human proximal tubule"),"HPTC-A",val(obs["a_count"]),t("세포 수 · Δmax (log₂)","Cell count · Δmax (log₂)"))]
    for i,(label,measure,value,unit) in enumerate(panels):
        x=32+i*451
        d.rounded_rectangle((x,166,x+433,445),20,fill="white")
        _text(d,(x+24,190),label,25,INK,True,390)
        _text(d,(x+24,250),measure,20,MUTED,False,390)
        _text(d,(x+24,300),value,33,TEAL if value!="—" else MUTED,True,386)
        _text(d,(x+24,387),unit,20,INK,True,390)
    d.rounded_rectangle((32,467,1368,595),18,fill=INK)
    icon(img,"kidney",57,479,100)
    _text(d,(182,486),t("신규 모델 판정 보류","New model withheld"),26,"#98e7db",True)
    _text(d,(182,538),t(*REASONS[data["reason"]]),22,"white")
    _text(d,(42,626),t("—  연결된 수치 없음     /     비활성은 해당 시험 조건에서의 기록입니다.",
                       "—  No linked value. Inactivity applies only to the reported assay conditions."),21,INK,True)
    _text(d,(42,680),t("수송체 억제는 신장 손상과 구분합니다. 측정값으로 임상 안전성이나 투여량을 결정할 수 없습니다.",
                       "Transporter inhibition is distinct from injury. Measurements cannot establish clinical safety or dosage."),20,MUTED)
    return _png(img,data)
