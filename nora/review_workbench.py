"""Matched comparisons, separate tubule study and single-structure review."""
import streamlit as st

from .translated_widgets import translated_choice
from . import organ_review as rev
from .review_visuals import ARMS, MODES, NAMES, PANELS, pct, review_png, tubule_png
from .nam_workbench import _bytes, ERRORS
from .nme_workbench import _local, _interval

REASONS = {"outside":("기존 범위 밖","Outside domain"),"border":("경계 점수","Near cutoff"),
           "disagree":("두 모델 불일치","Models disagree"),"extrapolation":("실측 또는 노출 범위 밖","Assay or exposure extrapolation"),
           "insufficient":("실측 부족","No measured comparison")}


def reasons(r,t):
    return " · ".join(t(*REASONS[x]) for x in r["reasons"].split("|") if x)


def render_case(result,run,language):
    t = _local(language)
    for r in result["results"]:
        state = t("해석 보류","Deferred") if r["hold"] else t("분류 일치","Concordant")
        flag = t("검토 경보","Review flag") if r["flag"] else t("경보 없음","No flag")
        text = "　·　".join(filter(None,(t(*NAMES[r["organ"]]),flag,state,reasons(r,t))))
        if r["hold"]:
            st.warning(text)
        else:
            st.info(text)
    st.caption(t("구조·보정 중 하나라도 0.50 이상이면 검토 경보를 남깁니다. 경보가 없어도 안전을 입증하지 않습니다.",
                 "Either score ≥0.50 retains a review flag. No flag does not establish safety."))
    if not result["public"]:
        return
    row = rev.for_structure(run["structure"]["canonical_smiles"])
    if row:
        with st.expander(t("이 물질의 근위세뇨관 실측 비교","Proximal tubule measurements for this compound")):
            st.caption(t("공개 구조 일치 · 별도 연구의 골격 제외 점수입니다. 전체 신장 판정에 합산하지 않습니다.",
                         "Public match · Scaffold-held-out research scores. Separate from overall kidney status."))
            st.dataframe([{t("누적 입력","Cumulative"):t(*PANELS[k]),t("점수","Score"):round(row[v],4)}
                          for k,v in rev.PANELS.items()],hide_index=True,width="stretch")
            st.dataframe(_readouts([row],t),hide_index=True,width="stretch")
            _source(t)


def _source(t):
    st.caption(t("Δmax는 원 논문 영상 지표의 최대 반응 요약값입니다. 수치는 농도나 안전역으로 해석할 수 없습니다.",
                 "Δmax summarizes the imaging response. It is not a concentration or safety margin."))
    st.markdown("[Su et al. · Supplementary Material 3]("+rev.SU+")")


def _readouts(rows,t):
    return [{t("물질","Substance"):r["name"],t("패널","Panel"):sheet,
             t("세포 수 Δmax","Cell count Δmax"):r[prefix+"_count"],
             "DNA CV Δmax":r[prefix+"_dna_cv"],"γH2AX Δmax":r[prefix+"_gamma_h2ax"],
             t("원본 열","Source column"):r["column_"+prefix]}
            for r in rows for prefix,sheet in zip(("b","hk"),rev.SHEETS)]


def _downloads(t,prefix,image,rows,report):
    a,b,c = st.columns(3)
    a.download_button(t("그래프 PNG","Chart PNG"),image,prefix+".png","image/png",key="review_png")
    b.download_button(t("전체 비교 CSV","Paired CSV"),rev.oc.nam.export(rows),prefix+".csv","text/csv",
                      key="review_csv",disabled=not rows)
    c.download_button(t("검토 지표 JSON","Review JSON"),_bytes(report),prefix+".json","application/json",key="review_json")


def _performance(m,t,labels):
    table = []
    for k,label in labels.items():
        a = m[k]
        table.append({t("비교","Arm"):t(*label),t("미탐","FN"):a["fn"],t("오탐","FP"):a["fp"],
                      t("민감도","Sensitivity"):pct(a["sensitivity"]),t("특이도","Specificity"):pct(a["specificity"]),
                      t("정확도","Accuracy"):pct(a["accuracy"]),t("균형정확도","Balanced accuracy"):pct(a["balanced_accuracy"]),
                      t("구조 대비 정확도 차이 95% 구간 (%p)","Accuracy difference 95% CI (pp)"):
                      _interval(a["accuracy_delta_ci"]) if k!="baseline" else "—"})
    st.dataframe(table,hide_index=True,width="stretch")


def _tubule(language,t):
    report,rows = rev.panel_report(),rev.tubule()
    image = tubule_png(language)
    st.image(image,width="stretch")
    st.caption(t("HPTC-B와 HK-2 각각 42개 물질 중 세 패널의 값과 구조가 모두 확인된 25개를 같은 조건에서 비교했습니다.",
                 "Of 42 substances per additional panel, 25 have all three panels and eligible structures."))
    with st.expander(t("모델별 검증 및 실측값","Performance and measurements")):
        _performance(report["metrics"],t,PANELS)
        st.dataframe(_readouts(rows,t),hide_index=True,width="stretch")
    _source(t)
    _downloads(t,"NTR_tubule",image,rows,report)


def _external(t,report):
    m = report["metrics"]["kidney"]
    a = m["structure_all"]["baseline"]
    st.warning(t(f"신장 문헌 565건 중 구조 검증 {m['total']}건, 실측 연결 {m['matched']}건입니다. 간과 신장의 참조 분류가 달라 합산하지 않습니다.",
                 f"Of 565 renal records, {m['total']} passed structure checks and {m['matched']} have assays. Liver and renal sources use different labels."))
    if m.get("positive"):
        lo,hi = m["flag"]["sensitivity_exact_ci"]
        st.caption(t(f"선택한 신장 양성 {m['positive']}건 · 경보 민감도 95% 구간 {pct(lo)}~{pct(hi)}. 표본이 적어 일반화할 수 없습니다.",
                     f"Renal positives in selection {m['positive']} · Exact 95% sensitivity CI {pct(lo)} to {pct(hi)}. Too few positives to generalize."))
    with st.expander(t("외부 자료 선별과 구조 모델 성능","External screening audit and structure performance")):
        st.caption(t(f"신장 구조 평가 전체 · 오탐 {a['fp']}건 · 미탐 {a['fn']}건 · 적용 범위 내 {m['structure_all']['inside']}건",
                     f"All eligible renal structures · FP {a['fp']} · FN {a['fn']} · inside {m['structure_all']['inside']}"))
        st.caption(t("기존 3개 장기의 구조·계열·골격을 제외하고 PubChem 구조와 대조했습니다. 부작용 자료 기반 문헌 분류로, 원 출처가 FDA 라벨과 겹칠 수 있습니다.",
                     "Excluded overlaps across three organs and checked PubChem identities. Literature adverse-event categories may share underlying labeling sources."))
        st.download_button(t("신장 565건 선별 CSV","Renal screening CSV (565)"),rev.renal_audit(),"NTR_renal_565.csv","text/csv",key="review_audit")
        st.markdown("[Shi et al. · Table S1]("+rev.SHI+") · [LiverTox]("+rev.oc.nam.external.BOOK+")")


def _main(language,t,mode):
    inside = st.checkbox(t("기존 적용 범위 안에서만 비교","Inside baseline domain only"),key="review_inside")
    report = rev.report(mode,inside)
    rows = rev.selected(mode,inside)
    image = review_png(mode,inside,language)
    st.image(image,width="stretch")
    st.caption(t("구조 또는 보정 ≥0.50이면 경보를 유지합니다. 불일치, 0.45~0.55 경계, 적용 범위 이탈 시 해석을 보류합니다. 기존 경보와 R0–R5는 그대로입니다.",
                 "Either score ≥0.50 flags review. Disagreement, a score of 0.45–0.55 or extrapolation defers interpretation. Original alerts and R0–R5 remain unchanged."))
    if mode=="external":
        _external(t,report)
    if rows:
        opts = {"kept":("보정에서 놓친 양성","Misses recovered vs calibrated"),
                "cost":("추가 오탐","Added FP vs calibrated"),"miss":("남은 미탐","Remaining misses"),
                "silent":("보류도 없는 미탐","Misses without deferral"),
                "hold":("해석 보류","Deferred"),"all":("전체","All")}
        choice = translated_choice(st.radio, t("사례 필터","Case filter"),list(opts),format_func=lambda k:t(*opts[k]),
                          horizontal=True,key="review_filter")
        shown = [r for r in rows if choice=="all" or (choice=="hold" and r["hold"]) or
                 (choice=="miss" and not r["flag"] and r["reference"]) or
                 (choice=="silent" and r["state"]=="negative" and r["reference"]) or
                 (choice in ("kept","cost") and r["flag"] and not r["calibrated"] and r["reference"]==int(choice=="kept"))]
        st.caption(t(f"선택한 사례 {len(shown)}건",f"Selected cases · {len(shown)}"))
        if shown:
            st.dataframe([{t("물질","Substance"):r["name"],t("장기","Organ"):t(*NAMES[r["organ"]]),
                           t("참조","Reference"):r["reference"],t("구조","Structure"):round(r["baseline_score"],3),
                           t("실측 결합","Assay"):round(r["assay_score"],3),t("노출","Exposure"):round(r["raw_score"],3),
                           t("보정","Calibrated"):round(r["calibrated_score"],3),t("검토 경보","Review flag"):r["flag"],
                           t("보류 이유","Why deferred"):reasons(r,t),"SMILES":r["smiles"]} for r in shown],
                         hide_index=True,width="stretch",height=min(310,70+35*len(shown)))
        with st.expander(t("장기별 민감도·특이도와 정확도","Sensitivity, specificity and accuracy")):
            for k,m in report["metrics"].items():
                if m["n"]:
                    st.markdown("**"+t(*NAMES[k])+f" · n={m['n']}**")
                    _performance(m,t,ARMS)
            st.caption(t("같은 골격끼리 1,000회 복원추출했습니다. 고정 시험군의 오류를 확인한 뒤 설계한 후향적 검토입니다.",
                         "1,000 paired scaffold resamples. Retrospective rule designed after examining holdout errors."))
    _downloads(t,"NTR_review_"+mode+("_inside" if inside else "_all"),image,rows,report)


def render_validation(language):
    t = _local(language)
    options = dict(MODES,tubule=("근위세뇨관 실측","Proximal tubule"))
    mode = translated_choice(st.radio, t("검토 자료 선택","Choose comparison"),list(options),
                    format_func=lambda k:t(*options[k]),horizontal=True,key="review_mode")
    try:
        if mode=="tubule":
            _tubule(language,t)
        else:
            _main(language,t,mode)
    except ERRORS:
        st.error(t("실측 자료와 모델 버전을 확인하세요.","Check the assay and model releases."))
