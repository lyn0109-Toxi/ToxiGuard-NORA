"""Read-only model evaluation and per-structure review. No project writes or network calls."""
import streamlit as st

from .translated_widgets import translated_choice
from . import organ_ensemble as ens
from .ensemble_visuals import ALGS,METHODS,MODES,LABELS,NAMES,pct,candidate_png,validation_png
from .nam_workbench import _bytes, ERRORS
from .nme_workbench import _local, _interval
from .review_workbench import reasons

TESTS = {
    "PHH":("사람 일차 간세포 3D 반복 노출 · 지연성 세포 손상","3D primary hepatocytes · delayed injury"),
    "BSEP":("BSEP 억제 · 담즙산 배출 영향","BSEP inhibition · bile acid transport"),
    "mitochondria":("간세포 미토콘드리아 기능 · 막전위 신호 확인","Hepatocyte mitochondrial function · confirm membrane potential"),
    "liver_review":("간세포·수송체 원자료와 노출 조건 재검토","Revisit hepatocyte and transporter data with exposure"),
    "HPTC":("사람 근위세뇨관 세포 영상 · 세포 및 핵 변화","Human proximal tubule imaging · cell and nuclear changes"),
    "tubule_review":("기존 근위세뇨관 영상과 공여자 간 차이 검토","Review available proximal tubule images and donor variability"),
    "HO-1":("근위세뇨관 HO-1 반응과 생존율 교차 확인","Compare proximal tubule HO-1 response with viability"),
}


def _level(t,key):
    return translated_choice(st.radio, t("목표 포함률","Target coverage"),ens.LEVELS,format_func=lambda v:f"{v}%",
                    horizontal=True,key=key+"_level")


def _intro(t):
    st.caption(t("양성·음성이 모두 포함되거나 모두 제외되면 해석을 보류합니다. 목표 포함률은 개별 약물의 신뢰도나 안전 확률을 뜻하지 않습니다.",
                 "Both or neither class defers interpretation. Target coverage is a group metric, not individual confidence or safety."))


def _links(t):
    st.markdown(" · ".join("["+k+"]("+v+")" for k,v in ens.LINKS.items()))
    st.caption(t("입력 자료에서 확인하지 못한 항목과 보완할 근거를 제안합니다. 실제 시험 이력, 적용 목적과 노출을 먼저 확인하세요.",
                 "Suggestions reflect available records. Check prior studies, intended use and exposure before planning."))


def _compare(report,t):
    for k,m in report["metrics"].items():
        st.markdown("**"+t(*NAMES[k])+f"   ·   n={m['n']}**")
        table = []
        for arm in ens.ARMS:
            a = m[arm]
            table.append({t("모델","Model"):ALGS.get(arm,t("기존 구조","Baseline")),
                          t("정확도","Accuracy"):pct(a["accuracy"]),t("균형정확도","Balanced accuracy"):pct(a["balanced_accuracy"]),
                          t("미탐","FN"):a["fn"],t("오탐","FP"):a["fp"],"AUROC":a["auroc"],
                          "Brier":round(a["brier"],4),t("균형정확도 차이 95% 구간 (%p)","Δ balanced accuracy 95% CI (pp)"):
                          _interval(a["balanced_accuracy_delta_ci"]) if arm!="baseline" else "—"})
        st.dataframe(table,hide_index=True,width="stretch")
        if "paired" in m:
            a,b = (m["paired"][key] for key in ("baseline","ensemble"))
            interval = _interval(b["balanced_accuracy_delta_ci"])
            st.caption(t(f"같은 약물의 앙상블 균형정확도 · 실측 가림 {pct(a['balanced_accuracy'])} → 실측 연결 {pct(b['balanced_accuracy'])} · 차이 95% 구간 {interval} %p",
                         f"Matched ensemble balanced accuracy · masked {pct(a['balanced_accuracy'])} → with assays {pct(b['balanced_accuracy'])} · 95% CI for difference {interval} pp"))
        st.caption(t(f"기준 0.50 · 컨포멀 후보의 새 미탐 {m['new_misses']}건, 회복 {m['recovered']}건 · 경보도 보류도 없는 미탐 {m['miss_no_review']}건",
                     f"Cut 0.50 · Conformal rule adds {m['new_misses']} misses and recovers {m['recovered']} · {m['miss_no_review']} misses outside review"))
    st.caption(t("컨포멀 검토 기준과 위 점수 기준은 다릅니다. 표의 구간은 기존 구조 모델 대비 골격 단위 복원추출 1,000회 결과입니다.",
                 "The table uses a fixed score cutoff, separately from conformal review. Intervals use 1,000 paired scaffold resamples vs baseline."))


def render_validation(language):
    t = _local(language)
    a,b,c = st.columns([4,3,3])
    mode = translated_choice(a.selectbox, t("평가 자료","Evaluation set"),list(MODES),format_func=lambda k:t(*MODES[k]),key="ens_mode")
    method = translated_choice(b.selectbox, t("모델 입력","Features"),list(METHODS),format_func=lambda k:t(*METHODS[k]),key="ens_method")
    with c:
        level = _level(t,"ens")
    try:
        rep = ens.report(mode,method,level)
        cases = ens.assessed(mode,method,level)
        queue = ens.review_queue(cases)
        png = validation_png(mode,method,level,language)
    except ERRORS:
        st.error(t("앙상블 모델과 자료 버전을 확인하세요.","Check the ensemble and data releases."))
        return
    st.image(png,width="stretch")
    _intro(t)
    if mode=="external":
        st.warning(t("간과 신장은 다른 문헌 분류입니다. 신장 실측 연결군 양성은 2건뿐입니다. 이전에 검토한 자료로 일반화 성능을 확정할 수 없습니다.",
                     "External sources differ. Only two measured renal positives. Previously reviewed samples cannot establish generalizability."))
    if method=="structure":
        st.caption(t("실측 입력을 모두 가린 동일 모델입니다. 비교 기준은 기존 구조 경보와 적용 범위 보류입니다.",
                     "All assay inputs withheld. The comparator uses original structure alerts and domain holds."))
    else:
        st.caption(t("주 분석은 실측 연결군 90%입니다. 간 미탐과 신장 오탐이 늘어 기존 경보와 R0–R5를 유지합니다.",
                     "Primary analysis uses matched cases at 90%. Increased liver misses and renal false alarms leave previous alerts and R0–R5 unchanged."))
    with st.expander(t("Random Forest · XGBoost · MLP · 앙상블 비교","Random Forest · XGBoost · MLP · Ensemble")):
        _compare(rep,t)
    with st.expander(t("경보 변화와 약물별 점수","Alert changes and drug scores")):
        options = {"new":("새 미탐","New misses"),"fn":("미탐 전체","All misses"),"fp":("추가 오탐","Added FP"),
                   "both":("두 분류 포함","Both classes"),"all":("전체","All")}
        choice = translated_choice(st.radio, t("사례 선택","Select cases"),list(options),format_func=lambda k:t(*options[k]),
                          horizontal=True,key="ens_filter")
        subset = [r for r in cases if choice=="all" or (choice=="both" and r["labels"]=="both")
                  or (choice in ("fn","new") and r["reference"] and not r["alert"] and (choice=="fn" or r["prior"]))
                  or (choice=="fp" and not r["reference"] and not r["prior"] and r["alert"])]
        st.caption(t(f"선택 {len(subset)}건",f"Selected · {len(subset)}"))
        if subset:
            st.dataframe([{t("약물","Drug"):r["name"],t("장기","Organ"):t(*NAMES[r["organ"]]),
                           t("참조","Reference"):r["reference"],t("예측 집합","Set"):t(*LABELS[r["labels"]]),
                           t("보류","Deferred"):r["deferred"],**{ALGS[k]:round(r[k+"_score"],3) for k in ALGS}}
                          for r in subset],hide_index=True,width="stretch")
    prefix = f"NTR_ensemble_{mode}_{method}_{level}"
    with st.expander(t(f"기존 검토 {rep['prior_reviews']}건 → 구조 {len(queue)}개로 묶기",
                       f"Group {rep['prior_reviews']} prior reviews by {len(queue)} structures")):
        st.caption(t("구조가 같은 약물은 한 줄로 묶고 장기별 경보와 보류 사유를 별도로 검토합니다. 새 후보의 점수로 기존 대상을 제외하지 않습니다.",
                     "One row per canonical structure, preserving each prior organ review regardless of new scores."))
        st.dataframe([{t("물질","Compound"):r["names"],t("장기","Organs"):" / ".join(t(*NAMES[k]) for k in r["organs"].split("|")),
                       t("기존 보류 사유","Prior deferrals"):" / ".join(t(*NAMES[k])+" · "+reasons({"reasons":r[k+"_prior_reasons"]},t)
                                                            for k in r["organs"].split("|") if r[k+"_prior_hold"]),
                       t("추가 검토 후보","Follow-up"):" · ".join(t(*TESTS[k]) for k in r["tests"].split("|")),
                       "SMILES":r["smiles"]} for r in queue],hide_index=True,width="stretch")
        _links(t)
        st.download_button(t("구조별 검토 CSV","Grouped reviews CSV"),ens.export(queue),prefix+"_queue.csv","text/csv",key="ens_queue")
    with st.expander(t("계산 방법과 한계","Method and limitations")):
        st.markdown(t("분자 물성 20개와 학습군에서 선별한 Morgan 특성 64개를 사용합니다. 실측 연결군에는 기존 시험 자료를 더합니다. 유리 Cmax는 제외합니다.",
                      "20 descriptors plus 64 Morgan features selected in training. Measured cases add assay terms. Free Cmax is excluded."))
        st.markdown(t("양성·음성별로 보정 골격 내 가장 큰 오차를 사용합니다. 양성을 포함하거나 빈 집합이면 검토 경보로 셉니다. 두 분류, 빈 집합, 범위 이탈은 보류합니다. 평가 분포가 달라지면 목표 포함률에 미달할 수 있습니다.",
                      "Uses worst calibration error per class and scaffold. Positive inclusion or an empty set flags review. Both, neither or domain violations defer interpretation. Distribution shifts may lower coverage."))
        st.markdown(" · ".join(f"[{k}]({url})" for k,url in rep["sources"].items()))
    a,b,c = st.columns(3)
    a.download_button(t("포함률 PNG","Coverage PNG"),png,prefix+".png","image/png",key="ens_png")
    b.download_button(t("약물별 전체 CSV","All predictions CSV"),ens.export(cases),prefix+".csv","text/csv",key="ens_csv")
    c.download_button(t("앙상블 지표 JSON","Ensemble metrics JSON"),_bytes(rep),prefix+".json","application/json",key="ens_json")


def render_screen(run,language,key,manual=None):
    t = _local(language)
    label = t("앙상블·부분구조·추천 시험 보기","Ensemble, fragments and assay suggestions") if manual is None else t(
        "직접 입력한 실측값으로 앙상블 보기","Ensemble with manual assays")
    if not st.checkbox(label,key=key+"_enable"):
        return
    with st.container(border=True):
        blind = manual is None and st.checkbox(t("실측을 가리고 구조만 사용","Hide assays and use structure only"),
                                               key=key+"_blind")
        level = _level(t,key)
        try:
            result = ens.screen(run,level,manual=manual,blind=blind)
            png = candidate_png(run["structure"]["canonical_smiles"],result,language) if result["results"] else None
        except ERRORS:
            st.warning(t("현재 모델로 단일 구조와 시험 출처를 다시 확인하세요.","Recheck the single analyte, assay provenance and model release."))
            return
        if png:
            st.image(png,width="stretch")
            _intro(t)
            st.caption(t("실측이 부족하면 구조만 사용합니다. 유리 Cmax를 반영하지 않습니다. 같은 참조 약물의 점수는 해당 골격을 제외해 계산합니다.",
                         "Missing assays use structure only. Free Cmax is excluded. Known references use scaffold-held-out estimates."))
            st.markdown("**"+t("추가 NAM 검토 후보","NAM follow-up options")+"**")
            for r in result["results"]:
                st.markdown("**"+t(*NAMES[r["organ"]])+"**　"+" / ".join(t(*TESTS[k]) for k in r["tests"]))
                notes = []
                if not r["inside"] or r["extrapolated"]:
                    notes.append(t("적용 범위 밖","Outside domain"))
                if r["unrestricted"]:
                    notes.append(t("보정 골격 부족으로 일부 분류를 항상 포함","Small calibration set forces class inclusion"))
                if not r["active_fragments"]:
                    notes.append(t("일치한 부분구조 특성 없음","No matching fragment features"))
                if notes:
                    st.caption(" · ".join(notes))
            _links(t)
            a,b = st.columns(2)
            a.download_button(t("구조 지도 PNG","Fragment map PNG"),png,"NTR_fragments.png","image/png",key=key+"_png")
            b.download_button(t("앙상블 결과 JSON","Ensemble result JSON"),_bytes(result),"NTR_ensemble.json","application/json",key=key+"_json")
        for k,reason in result["held"].items():
            notes = {"related_or_outside":("참조 물질과 유사하거나 적용 범위 밖","Related reference or outside domain"),
                     "unavailable":("구조 예측 불가","Structure prediction unavailable"),
                     "bsep_outside_training":("BSEP 입력 범위 밖","BSEP outside training range"),
                     "exposure_outside_training":("입력 노출 범위 재확인","Recheck exposure input range")}
            st.caption(t(*NAMES[k])+" · "+t("계산 보류","Not scored")+" · "+t(*notes.get(reason,(reason,reason))))
