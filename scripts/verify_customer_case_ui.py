"""Isolated actual component regression; no network or customer data."""
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from streamlit.testing.v1 import AppTest

SOURCE='''
import streamlit as st
from nora.public_case_library import create_public_case
from nora.case_summary import build_case_summary
from nora.customer_case_workbench import render_customer_case_workbench
if "fixture_project" not in st.session_state:
    st.session_state.fixture_project=create_public_case("ckd508")
language=st.selectbox("Software fixture language",("ko","en"))
override=st.checkbox("Synthetic value update - software test only")
unsupported=st.checkbox("Unsupported glyph - software test only")
project=st.session_state.fixture_project
summary=build_case_summary(project)
if override:
    summary["compound"]["name"]="Independent synthetic display fixture"
    summary["pharmacology_values"][0].update(value=1.234,value_text="1.234",text_ko="합성 표시 검사 1.234 nM",text_en="Synthetic display test 1.234 nM")
    summary["unresolved_values"]=[{"measurement_id":"SYNTHETIC_UNRESOLVED","metric":"IC50","value":8.765,"value_text":"8.765","unit":"nM","numeric_role":"unresolved","source_ids":["S16"]}]
if unsupported:
    summary["compound"]["name"]="Unsupported glyph fixture \\U0001F9EC"
render_customer_case_workbench(project,language=language,case_summary=summary)
'''


def run():
    app=AppTest.from_string(SOURCE,default_timeout=60).run()
    assert not app.exception,[x.message for x in app.exception]
    assert [(x.label,x.value) for x in app.metric]==[("구조화 참고출처","7"),("프로젝트 문서","0"),("원문 구간","0"),("식별된 연구 ID","3")]
    assert any(x.label=="공통 사례 JSON" for x in app.get("download_button"))
    button=lambda label:next(x for x in app.button if x.label==label)
    button("고객용 4쪽 PDF 준비").click().run()
    assert not app.exception,[x.message for x in app.exception]
    assert any(x.label=="고객용 4쪽 PDF" for x in app.get("download_button"))
    # A changed fact invalidates prepared downloads rather than exporting an
    # old report under newly visible values.
    next(x for x in app.checkbox if x.label.startswith("Synthetic value")).check().run()
    assert not app.exception,[x.message for x in app.exception]
    assert not any(x.label=="고객용 4쪽 PDF" for x in app.get("download_button"))
    assert any(x.label=="의미·시험 맥락이 미확정인 수치" for x in app.expander)
    app.selectbox[0].select("en").run()
    assert not app.exception,[x.message for x in app.exception]
    assert any(x.label=="Structured references" and x.value=="7" for x in app.metric)
    button("Prepare four-page customer PDF").click().run()
    assert any(x.label=="Four-page customer PDF" for x in app.get("download_button"))
    next(x for x in app.checkbox if x.label.startswith("Unsupported glyph")).check().run()
    assert not app.exception,[x.message for x in app.exception]
    assert any("U+1F9EC" in x.value for x in app.error)
    assert any(x.label=="Shared case JSON" for x in app.get("download_button"))
    assert any(x.label=="Observations and values CSV" for x in app.get("download_button"))
    assert not any(x.label=="Four-page customer PDF" for x in app.get("download_button"))
    project=app.session_state.fixture_project
    assert not project.assertions and not project.structure_runs
    assert not project.assessment_input.nam_assay.use_nam
    print("Customer case UI: counts,4page export,source update invalidation,KO/EN,unsupported glyph safe JSON fallback,no assertion or role mutation PASS")

if __name__=="__main__":run()
