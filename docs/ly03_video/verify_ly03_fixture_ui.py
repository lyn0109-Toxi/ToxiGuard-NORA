"""Rehearse the fictional project against the actual Streamlit entry point.

Local AppTest only. No production edits, external searches, login or approvals.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
HERE = Path(__file__).resolve().parent
from nora.projects import load_project_json
from streamlit.testing.v1 import AppTest


def clean(app):
    assert not app.exception, [item.message for item in app.exception]


def main():
    fixture = HERE / "fixture" / "LY03_VIDEO_FICTIONAL.nora.json"
    with tempfile.TemporaryDirectory(prefix="ly03-video-rehearsal-") as store:
        os.environ["NORA_DATA_DIR"] = store
        os.environ["NTR_ACCESS_MODE"] = "public_demo"
        app = AppTest.from_file(str(ROOT / "streamlit_app.py"), default_timeout=120)
        app.session_state["nora_project"] = load_project_json(fixture.read_bytes())
        app.session_state["nora_language"] = "한국어"
        app.run(); clean(app)
        project = app.session_state["nora_project"]
        assert project.compound_name == "LY-03 · 가상 시연"
        assert len(project.documents) == 7 and not project.assertions
        prefix = f"overview_customer_case_{project.project_id}"
        pages = []
        for page in ("organs", "summary", "plan", "review"):
            app.radio(key=prefix + "_page").set_value(page).run(); clean(app)
            pages.append(page)
        assert any(x.label == "프로젝트 문서" and x.value == "7" for x in app.metric)
        assert any(x.label == "식별된 연구 ID" and x.value == "0" for x in app.metric)
        assert any(x.label == "구조화 참고출처" and x.value == "1" for x in app.metric)
        app.button(key=prefix + "_prepare").click().run(); clean(app)
        assert any(x.label == "고객용 4쪽 PDF" for x in app.get("download_button"))
        for label in ("현재 화면 PNG", "공통 사례 JSON", "관찰·수치 CSV"):
            assert any(x.label == label for x in app.get("download_button")), label
        assert any(x.label == "핵심 설명 재생" for x in app.checkbox)
        # Actual assessment page has the source-linked concentration tool;
        # leaving human exposure empty does not manufacture a ratio.
        app.radio(key="nav_page").set_value("assessment").run(); clean(app)
        assert any(x.label == "시험 반응 농도와 사람 유리 노출 비교" for x in app.expander)
        assert any(x.label.startswith("평가 준비상태") for x in app.expander)
        assert any(x.label == "확인된 사람 유리 Cmax값" and x.value == "" for x in app.text_input)
        assert not any(x.label == "조건부 농도비" for x in app.metric)
        after = app.session_state["nora_project"]
        assert not after.assertions and not after.structure_runs and not after.validation_runs
        assert after.last_result is None
        result = {
            "status": "PASS", "method": "Streamlit AppTest against streamlit_app.py",
            "scope": "Fictional-video fixture UI compatibility, not experimental or browser recording validation",
            "pages": pages, "native_customer_pdf_preparation": True,
            "native_png_json_csv_controls": True, "native_explanatory_animation_control": True,
            "assessment_readiness_and_exposure_tool": True,
            "human_cmax_empty_no_ratio": True, "no_predictions_or_approvals": True,
            "registry_search_executed": False, "production_changed": False,
        }
        (HERE / "fixture" / "ui_rehearsal.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
