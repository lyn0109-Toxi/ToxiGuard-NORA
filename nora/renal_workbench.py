"""Interactive renal evidence review without project writes or external calls."""
import streamlit as st

from .translated_widgets import translated_choice
from . import renal as r
from .renal_visuals import ARMS, MODES, SCOPES, comparison, candidate, pct
from .nam_workbench import ERRORS, _bytes
from .nme_workbench import _local, _interval


def render_validation(language):
    t=_local(language)
    # Streamlit can retain the previous cohort's DOM while the next run streams.
    # Hide only this export block during reruns, including keyboard navigation.
    st.markdown("""<style>
    [data-testid="stApp"][data-test-script-state]:not([data-test-script-state="notRunning"]) .st-key-renal_exports,
    .st-key-renal_exports [data-stale="true"] {
        visibility: hidden !important;
        pointer-events: none !important;
    }
    </style>""",unsafe_allow_html=True)
    a,b=st.columns(2)
    mode=translated_choice(a.selectbox, t("신장 평가군","Renal cohort"),list(MODES),format_func=lambda k:t(*MODES[k]),key="renal_mode")
    scope=translated_choice(b.selectbox, t("신장 비교 범위","Renal subset"),list(SCOPES),format_func=lambda k:t(*SCOPES[k]),key="renal_scope")
    with st.container(key=f"renal_result_{mode}_{scope}"):
        _cohort(mode,scope,language,t)


def _cohort(mode,scope,language,t):
    try:
        rep=r.report(mode,scope)
        rows=r.cases(mode,scope)
        if not rows:
            st.info(t("이 조건에 해당하는 약물이 없습니다.","No matching compounds."))
            return
        png=comparison(mode,scope,language)
    except ERRORS:
        st.error(t("신장 모델과 시험자료 버전을 확인하세요.","Check renal model and assay versions."))
        return
    prefix=f"NTR_renal_{mode}_{scope}"
    context=f"{t(*MODES[mode])} · {t(*SCOPES[scope])} · n={len(rows)}"
    downloads=(png,r.m.nam.export(rows),_bytes(rep))
    m,c=rep["metrics"],rep["counts"]
    with st.container(key="renal_exports"):
        st.caption(t("내려받을 자료","Download cohort")+"  ·  "+context)
        labels=[t("신장 비교 PNG","Renal PNG"),t("신장 사례 CSV","Renal cases CSV"),t("신장 지표 JSON","Renal metrics JSON")]
        for col,label,data,ext,mime in zip(st.columns(3),labels,downloads,("png","csv","json"),
                                           ("image/png","text/csv","application/json"),strict=True):
            col.download_button(f"{label} · {len(rows)}",data,prefix+"."+ext,mime,
                                key=f"{prefix}_{language}_{ext}",help=context,on_click="ignore")
    st.image(png,width="stretch")
    if mode=="external":
        st.caption(t("Shi 표 S1은 DIRIL과 분류 기준이 다릅니다. 전체 31건 중 양성은 2건뿐입니다.",
                     "Shi Table S1 uses a different definition from DIRIL. Only 2 of 31 comparisons are positive."))
    elif mode=="frozen":
        st.caption(t("기존 5분할 자료에 포함된 약물입니다. 별도 외부 검증으로 합산하지 않습니다.",
                     "These drugs also appear in cross-validation. Do not pool this subset as an independent study."))
    st.caption(t(f"랫드 근위세뇨관 {c['rat']}건 · 사람 OCT2 {c['oct_cid']}건 · 사람 근위세뇨관 {c['ptc_cid']}건입니다. 시험 간 중복이 있습니다.",
                 f"Rat tubule {c['rat']} · human OCT2 {c['oct_cid']} · human tubule {c['ptc_cid']}. These counts overlap."))
    with st.expander(t("약물별 미탐과 추가 검토","Review missed and additional cases")):
        options={"prior":t("이전 노출 모델에서 새로 놓친 양성","New misses with the previous strategy"),
                 "miss":t("기존 구조 모델의 미탐","Original misses"),
                 "extra":t("추가 검토 대상","Added reviews"),"all":t("전체","All")}
        kind=translated_choice(st.radio, t("사례 유형","Cases"),list(options),format_func=options.get,key="renal_filter",horizontal=True)
        table=[]
        for v in rows:
            if not {"prior":v["prior_miss"],"miss":v["reference"] and not v["baseline"],"extra":v["extra_review"],"all":True}[kind]:
                continue
            table.append({t("물질","Drug"):v["name"],t("공개 양성","Ref +"):bool(v["reference"]),
                          t("구조 범위 안","In domain"):v["inside"],t("실측 연결","Linked"):v["linked"],
                          t("기존 경보","Original"):bool(v["baseline"]),t("추가 검토","Added"):v["extra_review"],
                          "OCT2 MF 20 µM (%)":v["mf20"],"HPTC-A Δmax":v["a_count"],"AID 545":v["rat"]})
        st.caption(t(f"{len(table)}건입니다. AID 545에서 1은 세포독성, 0은 비활성입니다. 빈칸은 미측정 또는 미연결입니다.",
                     f"{len(table)} cases. AID 545 uses 1 for cytotoxicity and 0 for inactivity. Blank means unavailable."))
        if table:
            st.dataframe(table,hide_index=True,width="stretch")
    with st.expander(t("모델별 성능과 검증 조건","Model performance and study design")):
        st.dataframe([{t("전략","Policy"):t(*ARMS[key]),"FN":a["fn"],"FP":a["fp"],
                       t("새 미탐","New FN"):a["new_misses"],t("회복","Recovered"):a["recovered"],
                       t("정확도","Accuracy"):pct(a["accuracy"]),t("민감도","Sensitivity"):pct(a["sensitivity"]),
                       t("특이도","Specificity"):pct(a["specificity"]),t("균형정확도","Balanced accuracy"):pct(a["balanced_accuracy"]),
                       "Δ 95% (pp)":_interval(a["balanced_accuracy_delta_ci"])}
                      for key in r.ARMS for a in [m[key]]],hide_index=True,width="stretch")
        st.caption(t("기존 경보를 유지하고 보정군 중 기존 비경보 사례의 점수 80백분위수를 넘으면 검토 대상으로 셉니다. 시험군의 추가 검토율은 달라집니다. 차이는 골격 단위 1,000회 재표집으로 계산했습니다.",
                     "Retain alerts and review scores above the 80th percentile among unflagged calibration cases. Test workload may differ. Differences use 1,000 paired scaffold draws."))
        st.caption(t("CSV는 위 사례 유형 필터와 관계없이 선택한 평가군과 비교 범위 전체를 포함합니다.",
                     "The CSV contains the whole selected cohort and subset regardless of the case filter."))


def render_screen(run,language,key):
    t=_local(language)
    if not st.checkbox(t("신장 실측과 판정 보류 사유","Renal evidence and reasons for holding"),key=key):
        return
    try:
        data=r.screen(run)
        png=candidate(data,language)
    except ERRORS:
        st.warning(t("단일 구조와 신장 시험자료 버전을 확인하세요.","Check the single structure and study version."))
        return
    st.image(png,width="stretch")
    obs=data["measurements"]
    with st.expander(t("신장 시험값과 원자료","Renal measurements and sources")):
        if obs["oct_cid"]:
            st.caption(f"CAS {obs['cas']} · CID {obs['oct_cid']} · S1 p. {obs['page']} · % (mean ± SEM)")
            fmt=lambda k:"—" if obs[k] is None else f"{obs[k]} ± {obs[k+'_sem']}"
            st.dataframe([{"OCT2":name,"20 µM":fmt(k+"20"),"200 µM":fmt(k+"200")}
                          for name,k in (("Metformin","mf"),("MPP+","mpp"))],hide_index=True,width="stretch")
        if obs["rat_cid"]:
            st.caption("AID 545 · CID "+str(obs["rat_cid"])+" · SID "+", ".join(map(str,obs["rat_sids"])))
        if obs["ptc_cid"]:
            st.caption(f"CID {obs['ptc_cid']} · CAS {obs['ptc_cas']} · γH2AX Δmax   HPTC-B {obs['b_gamma_h2ax']:.4g}   /   HK-2 {obs['hk_gamma_h2ax']:.4g}")
        st.markdown("  ·  ".join(f"[{label}]({r.SOURCES[k]})" for k,label in (("rat","AID 545"),("oct2","OCT2 S1"),("ptc","Su et al."))))
        st.caption(t("SMILES와 후보명은 다운로드에 포함하지 않습니다. 구조 식별값과 연결된 공개 시험 ID는 포함됩니다.",
                     "Files omit SMILES and project labels but contain a structure digest and matched public assay identifiers."))
    a,b=st.columns(2)
    a.download_button(t("신장 근거 PNG","Renal evidence PNG"),png,"NTR_renal_evidence.png","image/png",key=key+"_png")
    b.download_button(t("신장 근거 JSON","Renal evidence JSON"),_bytes(data),"NTR_renal_evidence.json","application/json",key=key+"_json")
