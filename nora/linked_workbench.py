"""Read-only external comparison and session-bound structure review."""
from hashlib import sha256
import streamlit as st

from .translated_widgets import translated_choice
from . import livertox_challenge as lv
from .linked_evidence import CASES, encode, public_review, saved_review
from .linked_visuals import challenge_png, review_png
from .nme_visuals import NAMES, pct
from .nme_validation import export_cases
from .exposure_workbench import concentration_fields
from .exposure_comparison import CALCULATION_POLICY


def _lang(language):
    return lambda ko,en: en if language=="en" else ko


def render_external(language):
    t=_lang(language)
    try:
        meta,rows=lv.release()
    except (OSError,KeyError,ValueError,RuntimeError):
        st.error(t("자료 또는 배포 모델의 버전을 확인하세요.","Check benchmark and model versions."))
        return
    choices={"all":t("전체","All"),"inside":t("적용 범위 안","In domain"),"recent":t("2022년 이후 승인","Approved since 2022")}
    scope=translated_choice(st.radio, t("LiverTox 간독성 비교","LiverTox liver comparison"),list(choices),
                   format_func=choices.get,horizontal=True,key="nme_external_scope")
    s=lv.performance(scope)
    selected=lv.subset(rows,scope)
    if not selected:
        st.info(t("해당 표본이 없습니다.","No cases in this subset."))
        return
    fig=challenge_png(scope,language)
    st.image(fig,width="stretch")
    st.warning(t("전체 43건 중 적용 범위 밖 37건은 모두 양성으로 예측했습니다. 이 표본에서 양성 점수만으로 간독성을 확인할 수 없습니다.",
                 "All 37 out-of-domain cases in the full cohort were predicted positive. This result cannot confirm liver injury."))
    if s["positive"] in (0,s["n"]):
        st.info(t("한쪽 분류만 있어 균형정확도와 AUROC를 산출하지 않았습니다.",
                  "One reference class only. Balanced accuracy and AUROC are unavailable."))
    def detail(key, name):
        r=s[key]
        return {t("모델","Model"):name, t("민감도","Sensitivity"):pct(r["sensitivity"]),
                t("특이도","Specificity"):pct(r["specificity"]), "AUROC":r["auroc"], "Brier":round(r["brier"],4),
                t("균형정확도 95% 구간","Balanced accuracy 95% CI"):
                " – ".join(pct(x) for x in r["balanced_accuracy_ci"]) if r["balanced_accuracy_ci"] else "—"}
    st.dataframe([detail("baseline",t("기존","Baseline")),detail("stack",t("결합","Stack"))],
                 hide_index=True,width="stretch")
    st.caption(t("기준 0.5에서 두 모델의 판정은 모두 같습니다. 95% 구간은 같은 골격을 묶어 1,000회 재표집한 결과입니다.",
                 "Both models give identical calls at 0.5. Intervals use 1,000 paired scaffold resamples."))
    st.dataframe([{t("성분","Drug"):r["name"], "LiverTox":r["grade"],t("기존","Base"):round(r["baseline_score"],3),
                   t("결합","Stack"):round(r["stack_score"],3),t("대조","Result"):r["baseline_outcome"],
                   t("범위","Domain"):t("안","In") if r["inside"] else t("밖","Out"), "PubChem CID":r["cid"],
                   t("원문 행","Source row"):r["row"]} for r in selected],hide_index=True,width="stretch")
    st.caption(t("TP·TN은 양성·음성 일치, FP는 오탐, FN은 미탐입니다. 승인 연도는 원본을 따릅니다.",
                 "TP and TN are correct calls. FP means false positive, FN means missed positive. Years are as reported."))
    with st.expander(t("자료 출처와 제외 기준","Provenance and exclusions")):
        st.markdown(f"[NIH LiverTox]({lv.BOOK})  ·  [DILImap CSV]({lv.MIRROR})")
        st.write(t("1,644행에서 단일 의약품과 명확한 등급을 선별하고 FDA DILIrank 이름 중복을 제외했습니다. PubChem에서 구조를 확인한 뒤 간·심장·신장의 학습·보정·평가 자료와 구조, 계열, 골격이 겹치면 제외했습니다.",
                   "From 1,644 rows we selected single drugs with explicit grades, removed DILIrank name matches and checked PubChem identities. We excluded structures, families or scaffolds in any training, calibration or test partition across all three organs."))
        st.write(t("LiverTox와 FDA 분류의 근거 및 정의가 다릅니다. 문헌 중복 가능성이 남아 있으며 독립 외부 검증과 전문가 승인은 확정되지 않았습니다.",
                   "Reference definitions differ and literature may overlap. Independence and expert qualification are unconfirmed."))
        st.json({"excluded":meta["excluded"],"source_sha256":meta["sources"],"protocol":meta["protocol"]})
    a,b,c=st.columns(3)
    a.download_button(t("외부 비교 PNG","External PNG"),fig,f"livertox_{scope}.png","image/png",key="nme_lv_png")
    b.download_button(t("외부 사례 CSV","External CSV"),export_cases(selected),f"livertox_{scope}.csv","text/csv",key="nme_lv_csv")
    report={k:v for k,v in meta.items() if k!="cases"}
    report.update(scope=scope, metrics=s, sha256=lv.SHA, source=lv.MIRROR)
    c.download_button(t("외부 지표 JSON","External JSON"),encode(report),f"livertox_{scope}.json",
                      "application/json",key="nme_lv_json")


def _show_review(data, language, key):
    t=_lang(language)
    comparison=data.get("comparison")
    if comparison and comparison.get("calculation_policy_version") != CALCULATION_POLICY:
        st.warning(t("이전 통합 결과의 농도 비교 정책이 미확인 또는 현재와 다릅니다. 이전 결과 그림과 비율을 표시하지 않습니다. 입력과 출처를 확인하고 다시 실행하세요.",
                     "The previous linked comparison has an unknown or different calculation policy. The old chart and ratio are withheld. Verify inputs and sources and rerun."))
        st.caption(t("원본 JSON에는 이전 정책의 비율이 들어 있을 수 있습니다. 현재 정책으로 검증된 결과가 아닙니다.",
                     "The original JSON may contain a ratio from a previous policy. It is not validated under the current policy."))
        st.download_button(t("이전 통합 결과 원본 JSON","Original previous linked-result JSON"),encode(data),
                           "previous_linked_review.json","application/json",key=key+"_previous_json")
        return
    chart=review_png(data,language)
    st.image(chart,width="stretch")
    observations=data.get("public_observations")
    if observations:
        pk,nam=observations["exposure"],observations["assay"]
        st.caption(t(f"사람 간세포 생존율 IC20은 {nam['IC20']} µM입니다. 총 Cmax와 시험 농도를 유리농도로 간주하지 않아 비율을 보류했습니다.",
                     f"Primary human hepatocyte viability IC20 was {nam['IC20']} µM. The two values are not a matched unbound pair."))
        compound=data["structures"]["metabolite"]
        st.markdown(f"[DailyMed · PK]({compound['source']})  ·  [DailyMed · PD]({data['pharmacology']['source']})  ·  "
                    f"[PubChem]({compound['pubchem']})  ·  [DILImap]({observations['study']})  ·  "
                    f"[Cmax #{pk['row']}]({pk['source']})  ·  [IC10 #{nam['row']}]({nam['source']})")
    comparison=data.get("comparison")
    if data["review_flags"]:
        messages={"domain":t("구조 점수 해석 보류","Defer structure interpretation"),
                  "reference_conflict":t("공개 분류와 불일치","Check conflicting label"),
                  "no_unbound_pair":t("대응 유리농도 자료 필요","Paired unbound data needed")}
        organ=t(*NAMES[data["endpoint_key"]])
        for k,v in data["structures"].items():
            reasons=[messages[flag["reason"]] for flag in data["review_flags"] if flag["analyte"]==k]
            if reasons:
                st.text(" · ".join([organ,v["name"][:80],*reasons]))
    if comparison:
        if comparison["status"]=="calculated_conditional":
            st.metric(t("조건부 농도비","Conditional concentration ratio"),f'{comparison["ratio"]:.6g}')
        else:
            st.warning(t("조건부 농도비를 보류했습니다. 입력값은 미검증 상태입니다.",
                         "Ratio withheld. Submitted observations are unverified."))
            with st.expander(t("보류 사유","Reasons for deferral")):
                for issue in comparison["issues"]:
                    st.write(issue[t("message_ko","message_en")])
        st.caption(comparison[t("caveats_ko","caveats_en")][0])
    with st.expander(t("구조별 점수와 출처","Scores and provenance")):
        st.caption(t("판정 점수는 환자 발생률이 아닙니다. 출처와 대사체 관계는 전문가 확인이 필요합니다.",
                     "Scores do not estimate patient incidence. Verify sources and metabolite assignments."))
        st.json(data,expanded=False)
    a,b=st.columns(2)
    a.download_button(t("통합 검토 PNG","Review PNG"),chart,"linked_review.png","image/png",key=key+"_png")
    b.download_button(t("통합 근거 JSON","Review JSON"),encode(data),"linked_review.json","application/json",key=key+"_json")


def render_examples(language):
    t=_lang(language)
    name=st.radio(t("공개 약물 사례","Public example"),list(CASES),horizontal=True,key="nme_evidence_case")
    st.caption(t("표적·대사체 정보와 시험값은 구조 예측을 해석하는 보조 자료입니다. 외부 비교 43건과 분리했습니다.",
                 "Pharmacology, metabolites and measurements provide context only. These examples are separate from the 43 external cases."))
    _show_review(public_review(name),language,"nme_example")


def render_linked_run(run, language, key):
    t=_lang(language)
    # An expander inside the prediction expander loses its open state when
    # the transient save confirmation above it disappears on the first rerun.
    with st.container(border=True):
        st.markdown("**"+t("대사체·표적·노출·NAMs 통합 검토","Metabolites, targets, exposure and NAMs")+"**")
        st.caption(t("현재 저장한 구조에 연결합니다. 원자료는 이 세션과 다운로드에만 보관됩니다. 공개 데모에는 공개 자료만 사용하세요.",
                     "Linked to this saved structure. Session and download only. Use only public data in the demo."))
        if not st.checkbox(t("추가 근거 입력","Enter supporting evidence"),key=key+"_enable"):
            return
        if run["structure"].get("input_properties",{}).get("fragment_count")!=1:
            st.warning(t("여러 조각을 포함한 구조입니다. 단일 분석물 구조를 확인하세요.",
                         "Multiple fragments. Confirm a single analyte structure."))
            return
        endpoint=translated_choice(st.radio, t("시험 대상 장기","Assay organ"),list(NAMES),format_func=lambda k:t(*NAMES[k]),
                          key=key+"_organ",horizontal=True)
        base=key+"_"+endpoint
        use_met=st.checkbox(t("대사체 SMILES 함께 평가","Screen a metabolite SMILES"),key=base+"_met")
        use_pk=st.checkbox(t("NAM 시험값과 사람 노출량 연결","Link NAM response and human exposure"),key=base+"_pk")
        scope=base+f"_{int(use_met)}{int(use_pk)}"
        analytes={"parent":t("모물질","Parent")}
        if use_met:
            analytes["metabolite"]=t("대사체","Metabolite")
        with st.form(scope+"_form"):
            met=None
            if use_met:
                met={"name":st.text_input(t("대사체명","Metabolite name"),key=scope+"_name"),
                     "smiles":st.text_input(t("대사체 SMILES","Metabolite SMILES"),key=scope+"_smiles"),
                     "source":st.text_input(t("대사체 확인 근거와 위치","Metabolite source and location"),key=scope+"_source")}
            target=st.text_input(t("약리 표적 또는 작용 기전 (선택)","Pharmacological target or mechanism (optional)"),key=scope+"_target")
            owner=translated_choice(st.selectbox, t("표적에 작용하는 물질","Target-active analyte"),list(analytes),format_func=analytes.get,key=scope+"_owner")
            origin=st.text_input(t("표적 근거와 위치","Target source and location"),key=scope+"_origin")
            if use_pk:
                st.caption(t("양쪽에 같은 분석물을 지정하세요. 유리농도와 출처가 확인된 경우만 비율을 계산합니다.",
                             "Select the same analyte for both measurements. A source-supported unbound pair is required."))
            values=concentration_fields(scope,endpoint,language,analytes=analytes) if use_pk else None
            submit=st.form_submit_button(t("통합 검토 실행","Build evidence review"))
        token=run["project_id"]+"_linked_"+sha256((scope+run["report_sha256"]).encode()).hexdigest()
        if submit:
            st.session_state.pop(token,None)
            try:
                pharm={"target":target,"analyte":owner,"source":origin} if target.strip() or origin.strip() else None
                if not (pharm or values or met):
                    raise ValueError("No supporting data")
                st.session_state[token]=saved_review(run,endpoint=endpoint,metabolite=met,target=pharm,concentrations=values)
            except (ValueError,KeyError,TypeError,RuntimeError,OSError):
                st.error(t("구조와 출처를 확인하세요. 대사체는 모물질과 다른 단일 구조여야 하며 두 농도는 같은 분석물이어야 합니다.",
                           "Check inputs and sources. The metabolite must be distinct. Both concentrations require the same analyte."))
        data=st.session_state.get(token)
        if data:
            st.caption(t("마지막으로 제출한 값입니다. 편집한 후 다시 실행하세요.",
                         "Showing the last submission. Re-run after edits."))
            _show_review(data,language,scope)

