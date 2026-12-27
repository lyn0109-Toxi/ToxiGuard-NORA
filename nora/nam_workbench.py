"""Read-only paired validation and optional per-structure NAM screen."""
import json

import streamlit as st

from .translated_widgets import translated_choice
from . import nam_fusion as nam
from .nam_visuals import ARMS, MODES, SCOPES, NAMES, candidate_png, comparison_png, pct
from .nme_workbench import _interval, _local

ERRORS = (ValueError, OSError, RuntimeError, TypeError, KeyError, StopIteration)


def _bytes(payload):
    return json.dumps(payload,allow_nan=False,ensure_ascii=False,indent=2).encode()


def _summary(stats,t):
    for k,m in stats.items():
        if m["n"] == 0:
            continue
        st.markdown("**"+t(*NAMES[k])+"**    ·    "+t("골격","Scaffolds")+f" {m['n_scaffolds']}    ·    "+
                    t("공개 양성","Reference positives")+f" {m['positive']}/{m['n']}")
        table=[]
        for arm in nam.ARMS:
            row=m[arm]
            table.append({t("비교군","Arm"):t(*ARMS[arm]), t("정확도","Acc."):pct(row["accuracy"]),
                          t("균형정확도","Bal. acc."):pct(row["balanced_accuracy"]),
                          t("오탐","FP"):row["fp"],t("미탐","FN"):row["fn"],
                          "AUROC": round(row["auroc"],3) if row["auroc"] is not None else None,
                          t("정확도 차이 95% 구간 (%p)","Δ accuracy 95% CI (pp)"):
                          _interval(row["accuracy_delta_ci"]) if arm!="baseline" else "—"})
        st.dataframe(table,hide_index=True,width="stretch")
    st.caption(t("같은 골격 단위로 1,000회 복원추출했습니다. 두 분류가 모두 있는 반복이 900회 미만이면 구간을 생략합니다.",
                 "1,000 paired scaffold resamples. Intervals require at least 900 draws with both classes."))


def render_validation(language):
    t=_local(language)
    a,b=st.columns(2)
    mode=translated_choice(a.radio, t("검증 자료","Validation set"),list(MODES),format_func=lambda x:t(*MODES[x]),
                 horizontal=True,key="nme_nam_mode")
    scope=translated_choice(b.radio, t("비교 범위","Population"),list(SCOPES),format_func=lambda x:t(*SCOPES[x]),
                  horizontal=True,key="nme_nam_scope")
    arm=translated_choice(st.radio, t("기존 0.5와 비교","Compare with baseline 0.5"),list(ARMS)[:-1],
                 format_func=lambda x:t(*ARMS[x]),horizontal=True,key="nme_nam_arm")
    try:
        rows=nam.cases(mode)
        report=nam.report(mode,scope)
        selected=nam.selected(rows,scope)
        chart=comparison_png(mode,scope,arm,language)
    except ERRORS:
        st.error(t("모델과 실측 자료의 버전을 확인하세요.","Check the model and assay release."))
        return
    matched=nam.selected(rows,"matched")
    inside=sum(r["inside"] for r in rows)
    extra=sum(r["expanded"] for r in rows)
    st.image(chart,width="stretch")
    st.caption(t(f"장기별 총 {len(rows):,}건 중 실측 연결 {len(matched):,}건 · 기존 범위 {inside}건 · 별도 추가 검토 {extra}건",
                 f"{len(matched):,} of {len(rows):,} compound–organ pairs matched · {inside} inside baseline domain · {extra} additional reviews"))
    if mode=="external":
        st.warning(t("간 외부 점검은 실측값이 연결된 소수 사례에 한정됩니다. 심장과 신장은 외부 검증 자료가 없습니다.",
                     "Only a small measured liver subset is available. No independent heart or kidney assessment."))
    elif scope=="expanded":
        inactive=sum("1" not in r["panel"] for r in selected)
        st.warning(t(f"기존 범위 밖 {extra}건 중 {inactive}건에서 측정된 시험이 모두 비활성입니다. 비활성끼리의 일치가 많아 적용 범위 확정을 보류합니다.",
                     f"Outside the original domain, {inactive} of {extra} additional cases have only inactive calls. Inactive matches need further verification."))
    else:
        st.caption(t("고정 시험군에서 0.5 기준 미탐이 8건에서 11건으로 늘었습니다. 기존 경보는 그대로 유지합니다.",
                     "At 0.5, misses rose from 8 to 11 in the matched fixed holdout. Original alerts remain in place."))
    if selected:
        fp,fn=[sum(r[arm]!=v and r["reference"]==v for r in selected) for v in (0,1)]
        diff=[r for r in selected if r["baseline"]!=r[arm]]
        st.markdown(t(f"**{len(diff)}건 불일치**　비교 모델 오탐 {fp}건 · 미탐 {fn}건",
                      f"**{len(diff)} disagreements**　Candidate FP {fp} · FN {fn}"))
        with st.expander(t("약물별 점수와 실측값","Drug scores and measurements")):
            options=[t("판정 불일치","Disagreement"),t("오탐","False positive"),t("미탐","False negative"),t("전체","All")]
            choice=translated_choice(st.radio, t("사례","Cases"),[0,1,2,3],format_func=options.__getitem__,horizontal=True,
                            key="nme_nam_review")
            shown=[diff,[r for r in selected if r[arm] and not r["reference"]],
                   [r for r in selected if not r[arm] and r["reference"]],selected][choice]
            if shown:
                st.dataframe([{t("약물","Drug"):r["name"],t("장기","Organ"):t(*NAMES[r["organ"]]),
                               t("공개 분류","Reference"):r["reference"],"SMILES ML":round(r["baseline_score"],4),
                               t("결합","Fusion"):round(r["fusion_score"],4),
                               t("비교 기준","Cut"):round(r.get({"control":"control_cut","fusion":"fusion_cut"}.get(arm,""),.5),4),
                               "Tox21":r["panel"],"IC10 µM":r["ic10"] if r["organ"]=="liver" else None,
                               "SMILES":r["smiles"]} for r in shown],
                             hide_index=True,width="stretch")
            else:
                st.caption(t("해당 사례 없음","No cases"))
        with st.expander(t("네 가지 판정 방식과 95% 구간","Four arms and 95% intervals")):
            _summary(report["metrics"],t)
    with st.expander(t("자료 출처와 검토 기준","Sources and interpretation")):
        st.markdown(t("Tox21은 세포 활성 12종 중 8종 이상, 간은 사람 간세포 IC10 단독도 허용합니다. 심장·신장에서는 공통 세포 반응을 사용합니다. 장기 특이 실험값은 없습니다.",
                      "At least 8 Tox21 calls, or human hepatocyte IC10 for liver. Heart and kidney use shared cellular responses without organ-specific assays."))
        st.caption(" · ".join(nam.ASSAYS)+"　"+t("1 활성 · 0 비활성 · ? 누락 또는 상충","1 active · 0 inactive · ? missing or conflicting"))
        st.caption(t("골격 분리 후 보정군에서 민감도 하락을 5%p 이내로 제한해 특이도를 최대화했습니다. 주 비교는 결합 + 기준 조정입니다. 추가 검토는 시험 10종 이상, 물성 범위와 세 골격의 구조·시험 유사성을 요구합니다.",
                     "Primary arm uses cuts maximizing calibration specificity with ≤5 pp sensitivity loss. Additional review needs ≥10 calls, property limits and similar panels on ≥3 training scaffolds."))
        st.markdown("[NIH Tox21](https://tripod.nih.gov/tox21/challenge/data.jsp) · [MoleculeNet]("+nam.TOX_URL+
                    ") · [DILImap](https://dilimap.org/datasets.html) · "+
                    " · ".join("["+name+"]("+url+")" for name,url in nam.replay.SOURCES.values()))
    prefix="NTR_NAM_"+mode+"_"+scope
    c1,c2,c3=st.columns(3)
    c1.download_button(t("그림 PNG","Chart PNG"),chart,prefix+"_"+arm+".png","image/png",key="nme_nam_png")
    c2.download_button(t("비교 CSV","Cases CSV"),nam.export(selected),prefix+".csv","text/csv",
                       disabled=not selected,key="nme_nam_csv")
    c3.download_button(t("검증 JSON","Metrics JSON"),_bytes(report),prefix+".json","application/json",key="nme_nam_json")


def render_screen(run,language,key):
    t=_local(language)
    if not st.checkbox(t("SMILES와 NAMs 실측값으로 비교","Compare SMILES with measured NAMs"),key=key+"_enable"):
        return
    with st.container(border=True):
        st.caption(t("공개 자료와 구조를 로컬에서 대조합니다. 추가 입력은 세션 내에서만 사용합니다. 공개 데모에는 공개 자료만 입력하세요.",
                     "Local structure match. Entries are session-only. Use public data in the public demo."))
        try:
            result=nam.screen(run)
        except ERRORS:
            st.warning(t("단일 물질 구조와 모델 버전을 확인하고 다시 예측하세요.","Check a single analyte and rerun with the current model."))
            return
        m=result["measurement"]
        if m["measured"] or m["ic10"] is not None:
            st.caption(f'Tox21 {m["measured"]}/12　{m["panel"]}　{m["tox21_ids"]}　'+
                       (f'PHH IC10 {m["ic10"]} µM · DILImap #{m["ic10_rows"]}' if m["ic10"] else ""))
        else:
            st.info(t("일치하는 공개 실측값이 없습니다.","No public measurements matched."))
        if st.checkbox(t("직접 입력한 실측값만 사용","Use only manually entered measurements"),key=key+"_manual"):
            st.caption(" · ".join(nam.ASSAYS))
            panel=st.text_input(t("시험 12종 순서대로 입력 · 1 활성, 0 비활성, ? 미측정","12 calls in order · 1 active, 0 inactive, ? missing"),
                                value=nam.EMPTY,max_chars=12,key=key+"_panel")
            ic=st.number_input(t("사람 간세포 생존율 IC10 (µM, 선택)","Human hepatocyte viability IC10 (µM, optional)"),
                               value=None,format="%.6g",key=key+"_ic")
            source=st.text_input(t("시험 출처와 위치","Assay source and location"),max_chars=300,key=key+"_source")
            confirm=st.checkbox(t("같은 물질과 시험법의 실측값임을 확인했습니다.","I verified the analyte and assay methods."),key=key+"_confirm")
            if not confirm:
                return
            try:
                result=nam.screen(run,manual=dict(panel=panel,ic10=ic,source=source,confirmed=confirm))
            except ERRORS:
                st.warning(t("12자리 실측 코드, IC10 양수 여부와 출처를 확인하세요.","Check the 12 calls, positive IC10 and source."))
                return
        if result["results"]:
            pic=candidate_png(result,language)
            st.image(pic,width="stretch")
            st.caption(t("OOF는 해당 골격을 제외한 예측입니다. 간만 IC10을 사용합니다. 심장·신장은 공통 세포 반응을 사용합니다.",
                         "OOF excludes this scaffold. Only liver uses IC10. Heart and kidney use shared cellular assays."))
            a,b=st.columns(2)
            a.download_button(t("결합 결과 PNG","Fusion PNG"),pic,"NTR_NAM_screen.png","image/png",key=key+"_png")
            b.download_button(t("결합 결과 JSON","Fusion JSON"),_bytes(result),"NTR_NAM_screen.json","application/json",key=key+"_json")
        if result["held"]:
            names=", ".join(t(*NAMES[k]) for k in result["held"])
            st.caption(names+"　"+t("평가 보류 · 시험 8종 이상 또는 간 IC10, 모델 지원 여부와 유사 계열 중복을 확인하세요.",
                                  "Withheld · check ≥8 calls or liver IC10, model support and family overlap."))
