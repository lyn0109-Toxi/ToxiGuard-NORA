"""Bilingual figures with the same evidence as the downloadable JSON."""
from functools import lru_cache
from . import exposure_validation as ev
from .linked_visuals import _frame, _png, _text
from .nam_visuals import icon
from .nme_visuals import INK,MUTED,TEAL,BLUE,RED,pct


def title(measurements):
    return " / ".join(dict.fromkeys(x["name"][0].upper()+x["name"][1:] for x in measurements.values()))


def fmt(v):
    return f"{v:.4g}" if v is not None else "—"


def case_png(report,language="ko"):
    t = lambda k,e:e if language=="en" else k
    items = report["measurements"]
    if not items:
        raise ValueError("No public measurements")
    conflict = report["free_above_other_source_total"]
    height = 248+250*len(items)+int(conflict)*54
    im,d = _frame(height,title(items),"HUMAN EXPOSURE    /    "+t("공개 실측 자료","Public measurements"))
    for index,(organ,r) in enumerate(items.items()):
        y = 160+index*250
        d.rounded_rectangle((35,y,1365,y+226),20,fill="white")
        icon(im,organ,58,y+29,98)
        heart = organ=="cardiac"
        _text(d,(178,y+22),t("심장 · hERG 결합 억제","Heart · hERG binding") if heart else
              t("간 · 사람 간세포 생존율","Liver · Hepatocyte viability"),28,INK,True,450)
        status = r["status"]
        if status=="identity_hold":
            _text(d,(178,y+82),t("구조 일치 미확인","Identity unconfirmed"),34,RED,True)
            _text(d,(178,y+158),t("시험 물질 식별자 또는 대표 결과가 일치하지 않아 수치를 연결하지 않았습니다.",
                  "No exact, representative assay record for this exposure identity."),23,MUTED)
            continue
        if heart:
            values = [("IC50",("> " if r["qualifier"]==">" else "")+fmt(r["ic50_uM"])+" µM"),
                      (t("사람 유리 Cmax","Human free Cmax"),fmt(r["free_cmax_uM"])+" µM"),
                      (t("문헌 배수","Published ratio"),fmt(r["published_ratio"])+" ×" if r["published_ratio"] else t("보류","Held"))]
            note = t("IC50 / 유리 Cmax  ·  시험계 유리농도 미확인","IC50 / free Cmax  ·  assay free fraction unknown")
            if status=="bound":
                note = t("최고 시험농도를 넘는 하한값  ·  배수 계산 보류","Lower bound only  ·  ratio withheld")
        else:
            values = [("IC10",fmt(r["ic10_uM"])+" µM" if r["ic10_uM"] else t("자료 없음","Missing")),
                      (t("사람 총 Cmax 중앙값","Median total Cmax"),fmt(r["total_cmax_median_uM"])+" µM"),
                      (t("배수","Ratio"),t("보류","Held"))]
            note = t("총 노출과 시험농도는 유리농도 기준으로 비교할 수 없습니다.",
                     "Total exposure and assay levels cannot establish an unbound comparison.")
        for j,(label,value) in enumerate(values):
            x = 180+393*j
            _text(d,(x,y+73),label,21,MUTED,True,362)
            _text(d,(x,y+104),value,34,(INK,BLUE,TEAL if status=="verified" else RED)[j],True,365)
        _text(d,(178,y+176),note,21,MUTED,False,1154)
    if conflict:
        _text(d,(40,height-117),t("SPD 유리 Cmax가 DILImap 총 Cmax 중앙값보다 큽니다. 연구별 투여 조건을 확인하세요.",
              "SPD free Cmax exceeds the DILImap total median. Review the two dosing contexts."),22,RED,True,1320)
    _text(d,(40,height-66),t("연구용  ·  문헌 배수는 안전역이나 부정맥 확률을 뜻하지 않습니다.  R0–R5 유지",
          "Research only  ·  Published ratios do not establish safety or TdP probability. R0–R5 unchanged."),23,INK,True,1320)
    return _png(im,report)


@lru_cache(maxsize=4)
def comparison_png(strict=False,language="ko"):
    t = lambda k,e:e if language=="en" else k
    data = ev.receipt(strict)
    scope = t("기존 검증 전체 골격 제외","Exclude prior validation scaffolds") if strict else t(
              "심장 모델 학습 골격 제외","Exclude training scaffolds")
    im,d = _frame(830,t("부정맥 외부 자료 비교","External TdP comparisons")+"   /   "+scope,
                  "CiPA   ·   SMILES   /   0.50")
    for j,(arm,r) in enumerate(data["metrics"].items()):
        x = 36+674*j
        m,p = r["baseline"],r["paired"]
        d.rounded_rectangle((x,161,x+650,731),19,fill="white")
        label = t("위험 분류","Risk groups") if arm=="tdp" else t("신고 신호","Reporting signal")
        _text(d,(x+28,181),label+f'    {r["n"]} / {r["source_n"]}',31,INK,True)
        _text(d,(x+28,234),t("위험 확인군과 근거 부족군","Known risk vs lack of evidence") if arm=="tdp" else
              "FAERS   ·   TdP EB05 > 2  /  ≤ 2",22,MUTED,False)
        _text(d,(x+26,282),pct(m["balanced_accuracy"]),56,TEAL,True)
        _text(d,(x+275,293),t("구조 모델 균형정확도","Balanced accuracy"),24,INK,True)
        ci = m["balanced_accuracy_ci"]
        _text(d,(x+275,334),"95% CI   "+(" – ".join(map(pct,ci)) if ci else "—"),20,MUTED)
        _text(d,(x+29,390),f'TP  {m["tp"]}      FN  {m["fn"]}      FP  {m["fp"]}      TN  {m["tn"]}',23,INK,True)
        d.line((x+28,445,x+620,445),fill="#d9e5ec",width=2)
        _text(d,(x+28,467),t("동일 약물 AUROC","Paired AUROC")+f'    n = {p["n"]}',24,INK,True)
        if not p["ci95"]:
            _text(d,(x+28,548),t("표본 부족으로 순위 비교 해석 보류","Too few samples for interpretation"),24,RED,True)
            continue
        for k,(label,value) in enumerate(zip((t("구조","Structure"),"IC50",t("문헌 배수","Ratio")),p["auroc"].values())):
            y = 529+k*61
            _text(d,(x+29,y),label,23,MUTED,True)
            d.rounded_rectangle((x+172,y+5,x+509,y+26),8,fill="#e7edf2")
            if value:
                d.rounded_rectangle((x+172,y+5,x+172+337*value,y+26),8,fill=(BLUE,"#8399ac",TEAL)[k])
            d.line((x+341,y+2,x+341,y+29),fill=INK,width=2)
            _text(d,(x+535,y),f"{value:.3f}" if value is not None else "—",23,INK,True)
    shared = data["shared_families"]
    _text(d,(38,764),t(f"두 자료에 공통 구조군 {shared}개  ·  합산하지 않음  ·  근거 부족과 신고 무신호는 안전을 뜻하지 않습니다.",
          f"{shared} shared families  ·  Separate comparisons  ·  Neither comparator establishes safety."),23,INK,True,1320)
    return _png(im,data)
