"""Actual Streamlit components with synthetic candidate display data, no model inference."""
import json
import unittest

from streamlit.testing.v1 import AppTest

from test_model_diagnostics import fixture_report


class ModelDiagnosticsUITests(unittest.TestCase):
    def test_first_view_displays_diagnostics_and_external_preparation_without_project_mutation(self):
        source = '''
import streamlit as st
import json
from nora.structure_prediction_workbench import render_model_diagnostics_workbench, render_model_validation_preparation
if "sentinel" not in st.session_state:
    st.session_state.sentinel={"evidence_role":0,"assertions":[],"reviewed":False}
language=st.selectbox("Software fixture language",("ko","en"))
report=json.loads(REPORT_JSON)
render_model_diagnostics_workbench(report,language,key="software_diag")
render_model_validation_preparation(language,key="software_external")
'''.replace("REPORT_JSON", repr(json.dumps(fixture_report())))
        app = AppTest.from_string(source, default_timeout=90).run()
        self.assertFalse(app.exception, [x.message for x in app.exception])
        self.assertEqual(len(app.dataframe[0].value), 12)
        self.assertEqual(app.dataframe[0].value.iloc[0]["FPR"], "93.6%")
        self.assertTrue(any("미확립" in x.value for x in app.info))
        next(c for c in app.checkbox if c.label == "진단 PNG·JSON·CSV 받기").check().run()
        self.assertEqual(len(app.get("download_button")), 3)
        next(c for c in app.checkbox if c.label == "검증 준비파일·실행 방법 보기").check().run()
        self.assertEqual(len(app.get("download_button")), 5)
        self.assertTrue(any("model_external_validation.py freeze" in x.value for x in app.code))
        app.selectbox[0].select("en").run()
        self.assertFalse(app.exception, [x.message for x in app.exception])
        self.assertTrue(any("not established" in x.value for x in app.info))
        self.assertEqual(app.session_state.sentinel, {"evidence_role":0,"assertions":[],"reviewed":False})


if __name__ == "__main__": unittest.main()
