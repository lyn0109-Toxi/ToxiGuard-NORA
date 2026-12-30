import unittest
from streamlit.testing.v1 import AppTest


SCRIPT = """
import streamlit as st
from types import SimpleNamespace
from nora.endpoint_profiles import PROFILE_BY_KEY
from nora.exposure_workbench import render_exposure_comparison_workbench
if 'project' not in st.session_state:
    st.session_state['project']=SimpleNamespace(
        project_id='SYNTHETIC-PROJECT', compound_name='Synthetic candidate',
        assessment_input=SimpleNamespace(
            context_of_use=SimpleNamespace(target_endpoint=PROFILE_BY_KEY['cardiac'].endpoint)))
render_exposure_comparison_workbench(st.session_state['project'], language='en', key='test')
"""


class TestLightApp(unittest.TestCase):
    def test_real_form_requires_both_analytes(self):
        from nora.exposure_workbench import _scope
        app = AppTest.from_string(SCRIPT, default_timeout=30).run()
        self.assertFalse(app.exception, [x.message for x in app.exception])
        project = app.session_state["project"]
        scope = _scope(project, "cardiac", "test")
        values = {
            "assay_analyte": "Synthetic candidate", "human_analyte": "Synthetic candidate",
            "assay_value": "10", "readout": "hERG current", "system": "human hERG cells",
            "duration": "acute", "assay_basis_ref": "measured free", "assay_source": "synthetic assay",
            "assay_location": "Table 2", "human_value": "100", "population": "healthy adults",
            "regimen": "steady state", "human_basis_ref": "reported free",
            "human_source": "synthetic PK", "human_location": "Table 3",
        }
        for key, value in values.items():
            app.text_input(key=scope+"_"+key).input(value)
        for key, value in {"assay_unit":"uM", "human_unit":"nM", "assay_metric":"IC50",
                           "readout_id":"cardiac_ion_current", "assay_basis":"unbound_measured",
                           "human_basis":"unbound_reported"}.items():
            app.selectbox(key=scope+"_"+key).set_value(value)
        app.text_area(key=scope+"_assay_excerpt").input("Unbound hERG IC50 was 10 uM.")
        app.text_area(key=scope+"_human_excerpt").input("Human unbound Cmax was 100 nM.")
        next(b for b in app.button if b.label=="Calculate conditional concentration ratio").click().run()
        self.assertFalse(app.exception, [x.message for x in app.exception])
        self.assertEqual(app.metric[0].value, "100")
        app.text_input(key=scope+"_human_analyte").input("")
        next(b for b in app.button if b.label=="Calculate conditional concentration ratio").click().run()
        self.assertFalse(app.exception, [x.message for x in app.exception])
        self.assertFalse(app.metric)
        self.assertIsNone(app.session_state[scope+"_report"]["ratio"])
        self.assertIn("analyte_mismatch", [i["code"] for i in app.session_state[scope+"_report"]["issues"]])


if __name__ == "__main__":
    unittest.main()

