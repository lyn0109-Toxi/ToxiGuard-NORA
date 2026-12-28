"""NME replay is a separate read-only analysis; candidate projects never receive labels."""
from __future__ import annotations

import json
import streamlit as st

from .translated_widgets import translated_choice
from .nme_validation import DIGEST, ORGANS, SOURCES, records, summary, export_cases
from .nme_visuals import NAMES, graphic, pct
from .structure_prediction import draw_structure_png, parse_structure


def _local(language):
    return lambda ko,en: en if language == "en" else ko


def _cl(value, t):
    return "—" if value is None else t("양성","Positive") if value else t("음성","Negative")


def _interval(values):
    return "—" if not values else " / ".join(f"{100*v:+.1f}" for v in values)


def render_companion(report, language, key):
    """Only show results from the persisted run. Do not re-score imported runs."""
    analysis = report.get("nme_comparison")
    if not analysis or analysis.get("digest") != DIGEST:
        return
    t = _local(language)
    with st.expander(t("가상 신약 검증 · 보조 모델과 비교", "Simulated NME · secondary model comparison"),
                     expanded=bool(analysis["rows"])):
        st.caption(t("기존 약물은 해당 골격을 뺀 모델로 다시 계산한 값입니다. 새 구조는 기존 모델의 적용 범위 안에서만 비교합니다.",
                     "Known drugs use scaffold-excluded predictions. New structures are compared only inside the baseline domain."))
        table = []
        for r in analysis["rows"]:
            a,b = r["baseline_score"],r["stack_score"]
            table.append({t("장기","Organ"): t(*NAMES[r["organ"]]),
                          t("비교 방식","Source"): f"Fold {r['fold']}" if r["fold"] else t("새 구조", "New structure"),
                          t("기존","Baseline"): f"{_cl(a>=.5,t)}  {a:.3f}",
                          t("결합 모델","Stack"): f"{_cl(b>=.5,t)}  {b:.3f}",
                          t("공개 분류","FDA label"): _cl(r["reference"],t),
                          t("검토","Review"): t("범위 밖","Outside") if not r["inside"] else
                              t("불일치","Discordant") if (a>=.5)!=(b>=.5) else t("일치","Concordant")})
        if table:
            st.dataframe(table, hide_index=True, width="stretch")
        divergent = [t(*NAMES[r["organ"]]) for r in analysis["rows"]
                     if (r["baseline_score"] >= .5) != (r["stack_score"] >= .5)]
        if divergent:
            st.warning(", ".join(divergent) + t(" · 두 모델의 판정이 다릅니다. 음성 결론을 보류하고 원자료를 확인하세요.",
                                                  " · Discordant predictions. Review source evidence before drawing a negative conclusion."))
        st.caption(t("두 모델 모두 기준은 0.5입니다. 일치 여부는 두 모델 사이의 비교입니다. 공개 분류가 없거나 적용 범위를 벗어나면 안전성을 판단할 수 없습니다.",
                     "Both use 0.5. Agreement compares the two models. Missing labels or out-of-domain scores do not establish safety."))
        if len(table) < 3:
            st.caption(t("미표시 장기는 미지원 구조·동일 계열 중복 또는 적용 범위 제한으로 보조 비교를 보류했습니다.",
                         "Unlisted comparisons are withheld for unsupported chemistry, family overlap or domain restrictions."))


def _case_view(rows, policy, language):
    t = _local(language)
    grouped = {}
    for r in rows:
        grouped.setdefault(r["smiles"], {})[r["organ"]] = r
    labels = {}
    for i,(smiles,items) in enumerate(grouped.items()):
        name = next(iter(items.values()))["name"]
        alias = {"tacrolimus":"타크로리무스","acetaminophen":"아세트아미노펜","aspirin":"아스피린",
                 "ibuprofen":"이부프로펜","caffeine":"카페인"}.get(name.lower(),"") if language == "ko" else ""
        names = {r["name"].casefold():r["name"] for r in items.values()}
        additional = [v for k,v in names.items() if k != name.casefold()]
        title = " / ".join([f"{name} {alias}".strip(), *additional])
        labels[smiles] = f"{title}  ·  {len(items)}/3  ·  #{i+1}"
    ordered = sorted(grouped, key=lambda s: (not labels[s].lower().startswith("tacrolimus"),
                                             -len(grouped[s]),labels[s].lower()))
    selected = translated_choice(st.selectbox, t("약물명으로 사례 선택", "Choose a drug by name"), ordered,
                            format_func=labels.get, key="nme_drug")
    if not selected:
        return
    left,right = st.columns([1,2])
    by_organ = grouped[selected]
    with left:
        st.image(draw_structure_png(parse_structure(smiles=selected)),width="stretch")
        st.code(selected,language=None)
    with right:
        results = []
        for organ in ORGANS:
            r = by_organ.get(organ)
            if r:
                expected = r["reference"]
                verdict = t("일치","Match") if expected==r[policy] else t("미탐","Miss") if expected else t("오탐","False positive")
                compare = _cl(r[policy],t) + f" {r['stack_score']:.3f}"
                if policy == "balanced":
                    compare += f" / {r['balanced_cut']:.3f}"
            results.append({t("장기","Organ"): t(*NAMES[organ]), t("기존","Base"): _cl(r["baseline"],t) if r else "—",
                         t("후보 점수 / 기준","Score / cut") if policy=="balanced" else t("결합 모델","Stack"): compare if r else "—",
                         t("공개 분류","Reference"): _cl(expected,t) if r else "—",
                         t("대조","Result"): verdict if r else t("자료 없음","Unavailable"),
                         t("범위","Domain"): (t("안","In") if r["inside"] else t("밖","Out")) if r else "—"})
        st.dataframe(results,hide_index=True,width="stretch")
        for k,r in by_organ.items():
            st.caption(f"[{r['source']}]({SOURCES[k][1]}) · {r['name']} · {r['category']} · {r['source_ids']} · Fold {r['fold']}")
        st.caption(t("공개 분류가 없는 장기는 채점하지 않습니다. 범위 밖 예측은 오류 분석용입니다.",
                     "No label means no evaluation. Out-of-domain estimates are for error analysis."))


def render_nme_validation(language="ko"):
    t = _local(language)
    st.markdown("### "+t("기존 약물을 신약처럼 검증", "Held-out drug validation"))
    modes={"cv":t("내부 교차검증","Internal validation"),
           "aki":t("신장 외부 검증","Renal external checks"),
           "analogues":t("신장 유사물질 비교","Renal analogues"),
           "renal":t("신장 미탐 분석","Renal misses"),
           "margin":t("노출·오탐 검증","Exposure and false alarms"),
           "sensitive":t("민감도·오탐 비교","Sensitivity and false alarms"),
           "graph":t("그래프·시험 대조","Graph and assay evaluation"),
           "ensemble":t("앙상블·불확실성","Ensemble and uncertainty"),
           "review":t("미탐·보류 검토","Misses and deferrals"),
           "fusion":t("NAMs 결합 ML","NAM fusion ML"),
           "calibration":t("간·신장 점수 보정","Liver & kidney calibration"),
           "organs":t("심장·신장 실측","Heart and kidney assays"),
           "exposure":t("노출·외부 비교","Exposure and external data"),
           "livertox":t("간독성 외부 비교","External liver comparison"),
           "sources":t("대사체·NAMs 사례","Metabolite and NAM cases")}
    page=translated_choice(st.radio, t("검토 자료","Review data"),list(modes),format_func=modes.get,
                  horizontal=True,key="nme_section")
    if page=="aki":
        from .aki_workbench import render_validation
        render_validation(language)
        return
    if page=="analogues":
        from .analogue_workbench import render_validation
        render_validation(language)
        return
    if page=="renal":
        from .renal_workbench import render_validation
        render_validation(language)
        return
    if page=="margin":
        from .margin_workbench import render_validation
        render_validation(language)
        return
    if page=="sensitive":
        from .sensitive_workbench import render_validation
        render_validation(language)
        return
    if page=="graph":
        from .graph_workbench import render_validation
        render_validation(language)
        return
    if page=="ensemble":
        from .ensemble_workbench import render_validation
        render_validation(language)
        return
    if page=="review":
        from .review_workbench import render_validation
        render_validation(language)
        return
    if page=="calibration":
        from .calibration_workbench import render_validation
        render_validation(language)
        return
    if page=="exposure":
        from .exposure_validation_workbench import render_validation
        render_validation(language)
        return
    if page=="organs":
        from .organ_workbench import render_validation
        render_validation(language)
        return
    if page=="fusion":
        from .nam_workbench import render_validation
        render_validation(language)
        return
    if page!="cv":
        from .linked_workbench import render_examples, render_external
        if page=="livertox":
            render_external(language)
        else:
            render_examples(language)
        return
    st.caption(t("이름과 공개 분류를 입력에서 제외하고 SMILES로 예측했습니다. 한 구조가 장기별로 여러 번 집계될 수 있습니다.",
                 "Only structure features were used. One structure can contribute to several organs."))
    try:
        data = records()
    except (ImportError, ValueError, OSError, KeyError, TypeError):
        st.error(t("검증 파일과 모델 버전이 일치하는지 확인하세요.", "Check the replay data and model version."))
        return
    a,b = st.columns(2)
    mode = translated_choice(a.radio, t("평가 집합","Evaluation"), ["oof","frozen"], horizontal=True, key="nme_mode",
                   format_func=lambda v: t("골격 교차검증","Scaffold CV") if v=="oof" else t("기존 고정 평가","Original holdout"))
    policy = translated_choice(b.radio, t("기존 0.5와 비교","Compare with baseline 0.5"), ["stack","balanced"], horizontal=True,
                     key="nme_policy",format_func=lambda v: t("결합 모델 0.5","Stack 0.5") if v=="stack" else t("균형 기준","Balanced cut"))
    inside = st.checkbox(t("기존 모델 적용 범위 안에서만 집계", "Summarize inside the baseline domain only"),key="nme_inside")
    rows = [r for r in data[mode] if not inside or r["inside"]]
    stats = summary(mode, inside)
    chart = graphic(mode,policy,language,inside)
    st.image(chart,width="stretch")
    unique = len({r["smiles"] for r in rows})
    st.caption(t(f"서로 다른 구조 {unique:,}개 · {len(rows):,}/{len(data[mode]):,}건 표시 · 12개 중 모델이 있는 3개 영역만 평가",
                 f"{unique:,} distinct structures · {len(rows):,}/{len(data[mode]):,} comparisons · 3 of 12 domains modeled"))
    n_inside = sum(r["inside"] for r in data[mode])
    st.caption(t(f"기존 적용 범위 안은 {n_inside:,}건입니다. 음성은 해당 자료에서 우려가 낮은 분류이며 안전을 보장하지 않습니다.",
                 f"{n_inside:,} cases inside the baseline domain. A negative reference label cannot establish safety."))
    discordant = [r for r in rows if r["baseline"] != r[policy]]
    double_neg = [r for r in rows if not r["baseline"] and not r[policy]]
    missed = sum(r["reference"] for r in double_neg)
    st.caption(t(f"모델 간 불일치 {len(discordant):,}건 · 두 모델이 모두 음성인 {len(double_neg):,}건 중 공개 분류 양성 {missed:,}건",
                 f"{len(discordant):,} disagreements · {missed:,} public positives among {len(double_neg):,} dual negatives"))
    if any((ci := v[policy]["balanced_accuracy_delta_ci"]) and ci[0] <= 0 <= ci[1] for v in stats.values()):
        st.info(t("균형정확도 차이의 95% 구간에 0이 포함된 장기가 있어, 일관된 성능 향상은 확인되지 않았습니다.",
                  "At least one 95% interval for the balanced accuracy change includes zero. Consistent improvement is unconfirmed."))
    if policy=="balanced":
        st.warning(t("보정 집합의 양성 비율을 기준으로 사용합니다. 오탐이 줄어도 미탐이 늘 수 있어 기본 판정에는 사용하지 않습니다.",
                     "The cut is the calibration positive rate. Fewer false alarms can mean more misses. This is not the default."))
    if mode=="frozen":
        st.info(t("기존 배포 모델의 고정 평가 약물만 재현합니다. 교차검증과 자료가 겹치므로 건수를 합산하지 않습니다.",
                  "Replays the original test split. This overlaps with cross-validation. Do not pool counts."))
    else:
        st.caption(t("5회에 걸쳐 같은 골격을 통째로 제외했습니다. 원래 학습 약물도 해당 회차의 학습과 보정에는 쓰이지 않습니다.",
                     "Each fold excludes entire scaffolds from both fitting and calibration, including original training drugs."))
    with st.expander(t("정확도 차이와 95% 구간 · 상세 지표", "Paired differences, 95% intervals and metrics")):
        details = []
        for k,item in stats.items():
            old, new = item["baseline"], item[policy]
            for label,m in [(t("정확도","Accuracy"),"accuracy"),(t("균형정확도","Balanced accuracy"),"balanced_accuracy")]:
                details.append({t("장기","Organ"): t(*NAMES[k]), t("항목","Measure"):label, t("기존","Base"):pct(old[m]),
                                t("후보","Candidate"):pct(new[m]), "Δ %p":f"{100*(new[m]-old[m]):+.1f}",
                                "Δ 95% (%p)":_interval(new[m+"_delta_ci"]),t("다수 분류 정확도","Majority accuracy"):pct(item["majority_accuracy"])})
        st.dataframe(details,hide_index=True,width="stretch")
        st.caption(t("균형정확도는 민감도와 특이도의 평균입니다. 동일 골격을 묶어 1,000회 재표집했습니다. 구간이 0을 포함하면 개선 방향은 불확실합니다.",
                     "Balanced accuracy averages sensitivity and specificity. Paired bootstrap over scaffolds, 1,000 draws. Intervals crossing zero are inconclusive."))
        st.dataframe([{"Organ":t(*NAMES[k]),"Model":name,**{col:round(v[name][col],4) for col in ("tp","fp","fn","tn","auroc","average_precision","brier")}}
                      for k,v in stats.items() for name in ("baseline",policy)],hide_index=True,width="stretch")
    st.markdown("#### "+t("약물별 예측과 공개자료", "Predictions and public references"))
    st.caption(t("아래 사례는 전체 골격 교차검증 자료에서 확인합니다. 위 집계 필터는 적용되지 않습니다.",
                 "Case explorer always uses the full scaffold cross-validation set, independent of the summary filters."))
    _case_view(data["oof"],policy,language)
    with st.expander(t("오탐·미탐과 모델 불일치", "Errors and model disagreements")):
        options = {"miss": t("두 모델 모두 미탐","Missed by both"), "diff": t("모델 불일치","Disagreements"),
                   "candidate": t("후보 오류","Candidate errors"), "base": t("기존 오류","Baseline errors")}
        kind = translated_choice(st.radio, t("검토할 사례","Cases to review"), list(options), format_func=options.get,
                        horizontal=True, key="nme_error_kind")
        errors = {"miss":[r for r in double_neg if r["reference"]], "diff":discordant,
                  "candidate":[r for r in rows if r[policy]!=r["reference"]],
                  "base":[r for r in rows if r["baseline"]!=r["reference"]]}[kind]
        st.dataframe([{t("약물","Drug"):r["name"], t("장기","Organ"):t(*NAMES[r["organ"]]),
                       t("기존","Base"):_cl(r["baseline"],t), t("후보","Candidate"):_cl(r[policy],t),
                       t("공개 분류","Reference"):_cl(r["reference"],t),
                       t("범위","Domain"):t("안","In") if r["inside"] else t("밖","Out"),
                       t("출처","Source"):r["source_ids"]} for r in errors],
                     hide_index=True,width="stretch")
        if errors:
            st.download_button(t(f"검토 대상 {len(errors)}건 CSV", f"Review cases CSV ({len(errors)})"),
                               export_cases(errors), f"ntr_{mode}_{policy}_{kind}.csv", "text/csv",key="nme_review_csv")
        st.caption(t("간과 심장의 Most·Less를 양성, No를 음성으로 묶었습니다. 신장은 DIRIL 최종 신독성 분류를 사용했습니다. 모호한 분류는 제외했습니다.",
                     "Most and Less concern were positive, No concern negative. Kidney uses the final DIRIL classification. Ambiguous labels were excluded."))
        st.caption(t("모든 자료는 동일한 공개 자료원에서 나온 후향적 내부 평가입니다. 독립 외부 검증, 안전성 확정, NOAEL 산출이나 R0–R5 변경에 사용하지 않습니다.",
                     "Retrospective internal analysis only. No external qualification, safety clearance, NOAEL estimation or R0–R5 changes."))
    buttons=st.columns(3)
    buttons[0].download_button(t("성능 그래픽 PNG","Performance PNG"),chart,f"ntr_{mode}_{policy}.png","image/png",key="nme_png")
    buttons[1].download_button(t("약물별 예측 CSV","Predictions CSV"),export_cases(rows),f"ntr_{mode}.csv","text/csv",key="nme_csv")
    buttons[2].download_button(t("검증 지표 JSON","Metrics JSON"),json.dumps({"mode":mode,"policy":policy,"inside_only":inside,"metrics":stats,"sha256":DIGEST},allow_nan=False),
                               f"ntr_{mode}.json","application/json",key="nme_json")
