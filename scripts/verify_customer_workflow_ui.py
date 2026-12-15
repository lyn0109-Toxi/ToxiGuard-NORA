"""Integrated production entry-point regression with isolated public fixtures."""
from pathlib import Path
import json
import os
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from streamlit.testing.v1 import AppTest


def clean(app):
    assert not app.exception,[e.message for e in app.exception]


def run():
    with tempfile.TemporaryDirectory(prefix="ntr-customer-workflow-") as directory:
        os.environ["NORA_DATA_DIR"]=directory
        os.environ["NTR_ACCESS_MODE"]="public_demo"
        app=AppTest.from_file(str(ROOT/"streamlit_app.py"),default_timeout=120)
        app.session_state["nora_language"]="English"
        app.run();clean(app)
        app.button(key="open_ckd508_public_case").click().run();clean(app)
        p=app.session_state["nora_project"]
        assert p.compound_name=="CKD-508" and len(p.case_evidence["observations"])==14
        assert not p.documents and not p.assertions and not p.structure_runs
        assert not p.assessment_input.ai_model.use_ai and not p.assessment_input.nam_assay.use_nam
        assert any(m.label=="Structured references" and m.value=="7" for m in app.metric)
        assert any(m.label=="Identified study IDs" and m.value=="3" for m in app.metric)
        from nora.case_summary import build_case_summary
        summary=build_case_summary(p)
        assert len(summary["pharmacology_values"])==3 and summary["counts"]["toxicity_value_count"]==0
        assert len(summary["registration_facts"])==3
        old_db=app.session_state["_ntr_workspace_db"]
        assert Path(old_db).exists() and "/demo_sessions/" in old_db
        prefix=f"overview_customer_case_{p.project_id}"
        app.button(key=prefix+"_prepare").click().run();clean(app)
        assert any(d.label=="Four-page customer PDF" for d in app.get("download_button"))
        # Explicitly labelled software-only source update: report regeneration
        # follows the changed reference snapshot, with no assessment approval.
        data=json.loads(json.dumps(p.case_evidence))
        fact=next(x for x in data["observations"] if x["observation_id"]=="AHA-P1")
        fact["numeric_value"]=1.234
        fact["statement_en"]="Synthetic software regression only: target potency 1.234 nM, not toxicity."
        fact["statement_ko"]="소프트웨어 회귀용 합성 변경: 표적 약리 1.234 nM, 독성값 아님."
        editor=next(x for x in app.text_area if x.label=="Edit reference JSON")
        editor.input(json.dumps(data,ensure_ascii=False))
        next(x for x in app.button if x.label=="Apply reference changes").click().run();clean(app)
        updated=app.session_state["nora_project"]
        assert any(v["value"]==1.234 for v in build_case_summary(updated)["pharmacology_values"])
        assert not any(d.label=="Four-page customer PDF" for d in app.get("download_button"))
        assert not updated.assertions and updated.last_result is None
        assert app.session_state["_ntr_workspace_db"]==old_db
        # A second anonymous session cannot enumerate or load the first store.
        other=AppTest.from_file(str(ROOT/"streamlit_app.py"),default_timeout=120).run();clean(other)
        assert other.session_state["_ntr_workspace_db"]!=old_db
        assert other.session_state["nora_project"].project_id!=p.project_id
        assert not any(x.key and x.key.startswith("compound_saved_") for x in other.selectbox)
        app.radio(key="nora_language").set_value("한국어").run();clean(app)
        assert any(m.label=="구조화 참고출처" and m.value=="7" for m in app.metric)
        app.radio(key="nav_page").set_value("results").run();clean(app)
        assert any(e.label.startswith("평가 준비상태") for e in app.expander)
        assert any(e.label=="고객 미팅용 비주얼·보고서" for e in app.expander)
        assert not app.session_state["nora_project"].assertions
        print("Integrated customer workflow PASS: CKD public case,14reference facts,typed pharmacology/registry,4page export,edited snapshot invalidation,two-session isolation,KO/EN,readiness,no approval mutation")


if __name__=="__main__":run()
