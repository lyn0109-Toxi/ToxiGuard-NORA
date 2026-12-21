"""Build an explicitly fictional, unapproved LY-03 video rehearsal project.

This is a documentation/production asset builder, not an app feature or study.
Every original document retains SYNTHETIC DATA markers. The existing toxicity
numeric parser must reject those documents; do not remove the marker to obtain
source-reported NOAEL or IC50 cards. No network calls are made.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from nora.case_evidence_service import apply_case_evidence
from nora.case_summary import build_case_summary
from nora.compound_review import create_compound_project
from nora.evidence import extract_document
from nora.projects import AuditEvent, load_project_json, project_json_bytes
from nora.toxicology_review import build_toxicology_review

NAME = "LY-03 · 가상 시연"
STAMP = "2026-12-16T00:00:00+00:00"
MARKER = "[영상용 가상자료]"
HEADER = "SYNTHETIC DATA — FICTIONAL VIDEO SCENARIO. NOT EXPERIMENTAL EVIDENCE."

# Numbers are one coherent storytelling scenario. They do not describe an
# existing compound, experiment, clinical trial, or model prediction.
DOCUMENTS = {
    "SIM-LY03-PHARM-01": (
        "가상 표적 약리",
        ["가상 표적 LY-K1의 약리 IC50는 12 nM로 설정한다. 독성 역치가 아니다.",
         "Fictional LY-K1 target inhibition IC50 = 12 nM; target pharmacology, not toxicity."],
    ),
    "SIM-LY03-LIVER-01": (
        "가상 간 NAM 관찰",
        ["간독성 검토에서 albumin -25%, ATP -18%가 관찰되었다.",
         "Fictional liver donor albumin values: 72%, 75%, 78% of vehicle; measured unbound exposure 3.0 uM for 14 days.",
         "Cell viability / ATP relative values were 80%, 82%, and 84% of vehicle in the same fictional 14-day liver scenario.",
         "가상 독립 donor는 3명이며 donor당 기술반복 3 wells다. 9 wells를 독립 n=9로 세지 않는다.",
         "가상 평균 albumin은 75% (대조 대비 -25%), ATP는 82% (대조 대비 -18%)다.",
         "이 조건에서 후속 간 기능·회복성·대사체 관련 질문을 검토하는 서사이며 확정 간독성 판정이 아니다."],
    ),
    "SIM-LY03-CARD-01": (
        "가상 심장 이온채널 관찰",
        ["hERG 억제는 명목농도 10 uM에서 50% 미만으로 관찰되었다.",
         "Fictional hERG test duration: 10 minutes; maximum tested nominal concentration: 10 uM.",
         "hERG IC50 was not reached within the tested concentration range. Do not substitute 10 uM as an exact IC50.",
         "Measured unbound assay concentration was not provided; nominal 10 uM is not measured unbound 10 uM.",
         "가상 시험 범위의 제한적 관찰이며 심장 안전 확인 또는 전체 심장독성 음성을 뜻하지 않는다."],
    ),
    "SIM-LY03-KID-01": (
        "가상 신장 NAM 관찰",
        ["신독성 검토에서 상대 기능 100%, KIM-1 1.0배가 관찰되었다.",
         "Fictional proximal-tubule renal function donor values: 98%, 100%, 102% of vehicle; measured unbound exposure 3.0 uM for 7 days.",
         "Fictional KIM-1 relative values were 0.95-fold, 1.00-fold, and 1.05-fold; the donor mean was 1.00-fold.",
         "가상 독립 donor 3명, donor당 기술반복 3 wells다. 관찰 기간은 7일이며 간 14일 시험과 동일한 기간·민감도라고 가정하지 않는다.",
         "이 가상 조건에서 뚜렷한 기능 변화가 설정되지 않았다는 뜻이며, 신독성 0% 또는 장기 안전성을 뜻하지 않는다."],
    ),
    "SIM-LY03-RAT28-01": (
        "가상 기존 반복투여 보고서",
        ["Fictional rat oral gavage, 28 days: NOAEL = 10 mg/kg/day.",
         "Fictional rat oral gavage, 28 days: LOAEL = 30 mg/kg/day.",
         "위 값은 새 동물시험 제안이 아니라 고객이 이미 보유했다는 영상용 가상 기존 보고서 설정이다.",
         "NOAEL은 이 종·경로·기간·평가항목의 가상 해석값이며 사람 안전용량으로 변환하지 않는다."],
    ),
    "SIM-LY03-PROTO-01": (
        "가상 임상 계획과 선정 조건 · 미등록",
        ["Planned protocol: 48 healthy adult participants; the fictional trial is UNREGISTERED and has not begun.",
         "Eligibility criterion: ALT <= 1.5 times ULN is a fictional inclusion threshold, not an observed liver injury result.",
         "Eligibility criterion: eGFR >= 90 mL/min/1.73m2 is a fictional inclusion threshold, not an observed kidney toxicity result.",
         "등록번호 없음. 실제 임상등록 0건, 투여 0건, 결과 0건이다. 계획 48명을 이상사례 분석 분모로 쓰지 않는다.",
         "본 문서는 가상 계획서이며 ClinicalTrials.gov 조회 결과·등록 완료 화면으로 제시하지 않는다."],
    ),
    "SIM-LY03-PKGAP-01": (
        "가상 노출·동일성 공백",
        ["Human unbound Cmax is not available; no human dosing has taken place in this fictional preclinical project.",
         "가상 후보의 검증된 SMILES, SDF, CID는 제공하지 않았다. 구조 예측은 실행하지 않는다.",
         "기존 TK, 단백결합, 실제 유리농도, 대사체와 향후 projected human exposure를 요청하는 검토는 계속 가능하다.",
         "현재 앱의 사람 실측 유리 Cmax 비교 작업대에서는 계산을 보류한다. 전임상 판단 전체가 불가능하다는 뜻이 아니다."],
    ),
}


def source_text(title, lines):
    return "\n".join([HEADER, f"{MARKER} {NAME} / {title}", *(f"{MARKER} {line}" for line in lines)]) + "\n"


def build_project():
    project = create_compound_project(NAME, owner="영상 제작용 가상 계정")
    project.project_id = "PRJ-SIM-LY03-VIDEO-V1"
    project.project_name = "LY-03 · 영상용 가상 프로젝트"
    project.description = HEADER + " 모든 업체·물질·수치·문서·계획은 창작한 시연 자료다. 실제 실험·임상·승인 근거가 아니다."
    inp = project.assessment_input
    inp.product.modality = "저분자"
    inp.product.route = "경구"
    inp.product.target_organs = "가상 간·심장·신장 검토"
    inp.product.treatment_duration = "가상 개발 계획 28일"
    inp.product.frequency = "가상 개발 계획 1일 1회"
    inp.product.exposure_pattern = "가상 반복투여 개발 계획"
    inp.product.human_cmax = ""
    inp.product.human_auc = ""
    inp.context_of_use.development_stage = "전임상 단계 · 가상 시연"
    inp.context_of_use.question_of_interest = "[가상 시연] 기존 자료에서 간 기능 신호와 노출 공백을 구분하고, 추가 NAM 질문의 우선순위를 정할 수 있는가?"

    for identifier, (title, lines) in DOCUMENTS.items():
        text = source_text(title, lines)
        record = extract_document(text.encode(), f"영상용가상자료_{identifier}.txt", "text/plain")
        assert record.segments and all("SYNTHETIC DATA" in segment.text for segment in record.segments), "Each ingested segment must retain its own explicit fiction marker."
        record.document_id = "DOC-" + identifier
        record.uploaded_at_utc = STAMP
        # This category exercises the source-review route in an explicitly
        # fictional rehearsal. It does not certify the document as experimental.
        record.source_kind = "customer_evidence"
        record.warnings.append("SYNTHETIC DATA: fictional video material, not experimental evidence.")
        for index, segment in enumerate(record.segments, 1):
            segment.segment_id = f"SEG-{identifier}-{index}"
        project.documents.append(record)

    pharma_source = {
        "source_id": "SIM-LY03-PHARM-01", "title": "[영상용 가상자료] 가상 표적 LY-K1 약리 설정",
        "url": "", "source_type": "manual_reference", "location": "가상 약리 설정 1절 / SIM-LY03-PHARM-01",
        "accessed_at": "2026-12-16", "study_id": "",
    }
    evidence = {
        "schema_version": "ntr-case-evidence-1", "compound_name": NAME, "aliases": ["LY-03"],
        "sources": [pharma_source],
        "observations": [{
            "observation_id": "SIM-LY03-PHARM-OBS-01", "source_id": pharma_source["source_id"],
            "kind": "pharmacology", "endpoint_keys": [],
            "statement_ko": "[영상용 가상자료] 가상 표적 LY-K1 약리 IC50 12 nM. 실제 측정값·독성 역치가 아니다.",
            "statement_en": "[FICTIONAL VIDEO DATA] LY-K1 target inhibition IC50 12 nM; fictional pharmacology, not a toxicity threshold.",
            "numeric_value": 12, "unit": "nM", "qualifier": "fictional_point_for_story",
            "method": "가상 표적 LY-K1 IC50", "species": "가상 생화학 시험계", "duration": "가상 설정",
            "location": "가상 약리 설정 1절",
            "limitations": ["모든 수치와 자료는 영상 제작용 창작이다.", "실험·모델 검증·전문가 승인·규제 수용 근거가 아니다."],
        }],
        "limitations": ["SYNTHETIC DATA / 영상용 가상 시연.", "실제 임상등록·투여·결과 없음.", "확인된 구조·사람 유리 Cmax 없음.", "raw 문서와 구조화 참고는 동일 가상 약리 설정을 표현하므로 독립 연구로 합산하지 않는다."],
        "curation_version": "LY03-FICTIONAL-VIDEO-1.0-20261216",
    }
    apply_case_evidence(project, evidence)
    project.audit_events = [AuditEvent("AUD-SIM-LY03-CREATE", STAMP, "영상용 가상 프로젝트 생성", "가상 제작 계정", HEADER)]
    project.created_at_utc = project.updated_at_utc = STAMP
    return project


def write_fixture(out: Path):
    out.mkdir(parents=True, exist_ok=True)
    raw = out / "sources"; raw.mkdir(exist_ok=True)
    project = build_project()
    for identifier, (title, lines) in DOCUMENTS.items():
        (raw / f"{identifier}.txt").write_text(source_text(title, lines), encoding="utf-8")
    payload = project_json_bytes(project)
    (out / "LY03_VIDEO_FICTIONAL.nora.json").write_bytes(payload)
    loaded = load_project_json(payload)
    assert loaded.to_dict() == project.to_dict()
    before = deepcopy(loaded.to_dict())
    summary = build_case_summary(loaded)
    review = build_toxicology_review(loaded)
    assert loaded.to_dict() == before
    assert summary["counts"]["toxicity_value_count"] == 0, "Fiction must not become reported numeric toxicity."
    assert [x["value"] for x in summary["pharmacology_values"]] == [12]
    assert summary["counts"]["identified_study_count"] == 0
    assert summary["counts"]["independent_study_count"] is None
    assert not summary["registration_facts"]
    assert summary["excluded_context_counts"].get("eligibility_criteria", 0) >= 2
    assert summary["excluded_context_counts"].get("protocol", 0) >= 1
    assert not loaded.assertions and not loaded.structure_runs and not loaded.validation_runs
    assert loaded.last_result is None and not loaded.assessment_input.ai_model.use_ai and not loaded.assessment_input.nam_assay.use_nam
    assert all(not s.get("url") and not s.get("study_ids") for s in summary["sources"])
    (out / "LY03_CASE_REFERENCE_FICTIONAL.json").write_text(json.dumps(project.case_evidence, ensure_ascii=False, indent=2), encoding="utf-8")
    (out / "LY03_CASE_SUMMARY_FICTIONAL.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    proof = {
        "scope": "Fictional video rehearsal; software compatibility only, no experimental validation.",
        "project_sha256": sha256(payload).hexdigest(), "schema_version": loaded.to_dict()["schema_version"],
        "compound": summary["compound"], "counts": summary["counts"],
        "excluded_context_counts": summary["excluded_context_counts"],
        "document_count": len(project.documents), "source_files": list(DOCUMENTS),
        "fiction_guard_retained": True, "raw_fictional_toxicity_numeric_count": len(review["measurements"]),
        "every_ingested_segment_retains_synthetic_data_marker": True,
        "pharmacology_values": [x["value"] for x in summary["pharmacology_values"]],
        "project_roundtrip_identical": True, "no_assertions_or_approvals_or_prediction_runs": True,
        "external_ids_or_urls": False, "human_cmax": "missing; do not calculate current human-unbound ratio",
        "native_numeric_simulation_gap": "Toy NOAEL/hERG values are retained in labelled documents, not accepted as reported toxicity metrics. Numeric simulation graphics require an explicit separate simulation display or labelled video overlay.",
    }
    (out / "fixture_smoke.json").write_text(json.dumps(proof, ensure_ascii=False, indent=2), encoding="utf-8")
    return proof


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path(__file__).resolve().parent / "fixture")
    args = parser.parse_args()
    print(json.dumps(write_fixture(args.out), ensure_ascii=False, indent=2))
