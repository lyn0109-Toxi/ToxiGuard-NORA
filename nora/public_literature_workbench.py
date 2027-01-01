"""An isolated viewer. It never receives a project, approval callback or store."""
from hashlib import sha256
from pathlib import Path

import streamlit as st

from .public_literature import RULE_VERSION, SourceError, export_json, review_json
from .translated_widgets import translated_choice

_EXAMPLE = Path(__file__).resolve().parents[1] / "data" / "public_literature_example.json"
_LABELS = {
    "reported": ("발생 보고", "Reported"),
    "absence": ("미발생 표현", "Absence"),
    "limited_absence": ("제한적 부재", "Limited absence"),
    "not_reported": ("미보고·자료 없음", "Not reported"),
    "unclear": ("문맥 확인", "Unclear"),
    "aggregate": ("집단 요약", "Aggregate"),
    "follow_up": ("추적 경과", "Follow-up"),
    "process_review": ("절차 점검", "Process review"),
    "follow_up_proposal": ("서면 확인 제안", "Written confirmation proposed"),
}


def _graded(row):
    return any(m["state"] == "reported" and (m["grade"] or 0) >= 3 for m in row["mentions"])


def _details(row, tr):
    lines = []
    spans = row.get("sentence_spans", [dict(mention_indices=range(len(row["mentions"])), process=row["process"])])
    for number, span in enumerate(spans, 1):
        for i in span["mention_indices"]:
            m = row["mentions"][i]
            lines.append([number, tr(*_LABELS[m["state"]]), str(m["grade"] or "—"),
                          tr("있음", "Yes") if m["prior_wording"] else "—"])
        for tag in span["process"]:
            lines.append([number, tr(*_LABELS[tag]), "—", "—"])
    if lines:
        st.caption(tr("문장 번호는 제공된 대목을 자동으로 나눈 순서입니다. 원본 문서의 위치와 일치는 이 화면에서 확인되지 않습니다. 아래 대목 전체와 주변 문맥을 대조하세요.",
                      "Sentence numbers are the automatic split order within the supplied passage. Their position in the original document is not verified here. Review the full passage and surrounding context."))
        headers = [tr("제공 대목 내 문장 번호", "Sentence number within supplied passage"), tr("자동 분류", "Rule-based classification"), tr("명시 등급", "Stated grade"),
                   tr("이전 보고 표현", "Prior wording")]
        st.dataframe([dict(zip(headers, line, strict=True)) for line in lines], hide_index=True, width="stretch")
    else:
        st.caption(tr("검토 표현을 찾지 못했습니다. 미발생으로 해석할 수 없습니다.",
                      "No matching wording. Absence cannot be inferred."))
    st.caption(tr("제공된 대목 전체 · 원본 문서 위치 미확인", "Full supplied passage · original document location unverified"))
    st.text(row["text"])


def render_public_literature(language, project_id):
    def tr(ko, en):
        return en if language == "en" else ko

    key = f"public_lit_{project_id}"
    with st.expander(tr("공개문헌 검토 · ICANS · 읽기 전용", "Public literature · ICANS · Read only"), expanded=False):
        st.caption(tr("공개 원문만 사용하세요. 이 검토는 프로젝트에 저장되지 않으며 독성 평가와 R0–R5, 승인에 영향을 주지 않습니다.",
                      "Public passages only. This review stays outside the project and has no effect on toxicity, R0–R5 or approvals."))
        sample = st.checkbox(tr("합성 예문 보기", "Show synthetic example"), key=key+"_demo")
        if sample:
            data = _EXAMPLE.read_bytes()
            st.caption(tr("합성 예문 · CRS 1등급과 ICANS 3등급", "Synthetic example · grade 1 CRS and grade 3 ICANS"))
        else:
            file = st.file_uploader(tr("공개 대목 JSON · tg.source.v1", "Public passages JSON · tg.source.v1"),
                                    type=["json"], key=key+"_source", max_upload_size=2)
            if not file:
                return
            data = file.getvalue()
        try:
            result = review_json(data)
        except SourceError as exc:
            if str(exc) == "duplicate":
                st.error(tr("근거 ID가 중복됩니다. 각 대목에 고유한 ID를 지정하세요.",
                            "Duplicate evidence ID. Assign a unique ID to every passage."))
            else:
                st.error(tr("tg.source.v1 UTF-8 JSON과 필수 항목을 확인하세요. 최대 2 MiB, 2,000개 대목, 대목당 20,000자입니다.",
                            "Check tg.source.v1 UTF-8 JSON and required fields. Limits are 2 MiB, 2,000 passages and 20,000 characters per passage."))
            return

        rows = result["records"]
        key += "_" + sha256(data).hexdigest()[:16]
        groups = {
            "grade": (tr("발생 보고 3등급 이상", "Reported grade ≥3"), [r for r in rows if _graded(r)]),
            "process": (tr("절차·제안", "Process or proposal"), [r for r in rows if r["process"]]),
            "any": (tr("ICANS 언급", "ICANS mentions"), [r for r in rows if r["mentions"]]),
            "all": (tr("전체", "All"), rows),
        }
        st.caption(tr("모든 수치는 대목 수입니다. 반복 공시와 중복 분류를 포함합니다. 제안의 시행 여부는 원문에서 확인하세요.",
                      "Counts refer to passages. Disclosures may repeat and groups overlap. Verify implementation of proposals separately."))
        if rows:
            group = translated_choice(st.radio, tr("검토 대목", "Passages"), [k for k, (_, items) in groups.items() if items],
                                      format_func=lambda k: f"{groups[k][0]} · {len(groups[k][1])}",
                                      horizontal=True, key=key+"_group")
            subset = {r["evidence_id"]: r for r in groups[group][1]}
            selected = st.selectbox(tr("근거 ID", "Evidence ID"), list(subset), key=key+"_"+group+"_pick")
            _details(subset[selected], tr)
        else:
            st.info(tr("입력 대목이 없습니다.", "No passages supplied."))
        st.caption(tr("사람이 원문을 검토해야 합니다. 개인 위험·인과·규제 판단에 사용할 수 없습니다.",
                      "Requires source review. Do not infer individual risk, causality or regulatory decisions.") + " · " + RULE_VERSION)
        st.download_button(tr("전체 검토 JSON", "Full review JSON") + f" · {len(rows)}",
                           export_json(result), "tg.ntr.v1.json", "application/json", on_click="ignore", key=key+"_export")

