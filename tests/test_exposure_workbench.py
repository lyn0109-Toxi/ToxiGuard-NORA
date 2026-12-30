"""Real AppTest coverage in a subprocess independent of Streamlit reloads."""
from pathlib import Path
import os
import subprocess
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
CHILD=r'''
from copy import deepcopy
import unittest
from streamlit.testing.v1 import AppTest

SCRIPT="""
import streamlit as st
from nora.compound_review import create_compound_project
from nora.endpoint_profiles import PROFILE_BY_KEY
from nora.exposure_workbench import render_exposure_comparison_workbench
if 'project' not in st.session_state:
    p=create_compound_project('Synthetic exposure candidate')
    p.assessment_input.context_of_use.target_endpoint=PROFILE_BY_KEY['cardiac'].endpoint
    st.session_state['project']=p
render_exposure_comparison_workbench(st.session_state['project'],language='en',key='test')
"""

def scope(app):
    from nora.exposure_workbench import _scope
    p=app.session_state['project']
    from nora.endpoint_profiles import profile_for_endpoint
    return _scope(p,profile_for_endpoint(p.assessment_input.context_of_use.target_endpoint).key,'test')

def complete(app):
    s=scope(app)
    text={'assay_analyte':'Synthetic candidate','human_analyte':'Synthetic candidate',
          'assay_value':'10','readout':'hERG current','system':'Recombinant human hERG cell system',
          'duration':'Acute equilibrium','assay_basis_ref':'Measured free concentration in medium',
          'assay_source':'Synthetic assay fixture','assay_location':'Table2','human_value':'100',
          'population':'Healthy adults','regimen':'Steady state, studied regimen',
          'human_basis_ref':'Reported free plasma concentration','human_source':'Synthetic PK fixture','human_location':'Table3'}
    for suffix,value in text.items():app.text_input(key=s+'_'+suffix).input(value)
    for suffix,value in {'assay_unit':'uM','human_unit':'nM','assay_metric':'IC50',
                         'readout_id':'cardiac_ion_current','assay_basis':'unbound_measured','human_basis':'unbound_reported'}.items():
        app.selectbox(key=s+'_'+suffix).set_value(value)
    app.text_area(key=s+'_assay_excerpt').input('Unbound hERG IC50 was 10 uM.')
    app.text_area(key=s+'_human_excerpt').input('Human unbound Cmax was 100 nM.')
    return s

def submit(app):
    next(b for b in app.button if b.label=='Calculate conditional concentration ratio').click().run()
    assert not app.exception,[x.message for x in app.exception]

class UiTests(unittest.TestCase):
    def start(self):
        app=AppTest.from_string(SCRIPT,default_timeout=30).run()
        self.assertFalse(app.exception,[x.message for x in app.exception])
        return app

    def test_empty_form_has_no_fake_measurements_and_blocks_without_project_mutation(self):
        app=self.start();before=deepcopy(app.session_state['project'].to_dict())
        self.assertTrue(all(w.value=='' for w in [*app.text_input,*app.text_area]))
        self.assertTrue(all(w.value is None for w in app.selectbox))
        submit(app)
        self.assertTrue(app.warning)
        self.assertFalse(app.metric)
        self.assertEqual(app.session_state['project'].to_dict(),before)

    def test_real_form_calculates_and_replaces_session_result_with_full_context(self):
        app=self.start();before=deepcopy(app.session_state['project'].to_dict());s=complete(app);submit(app)
        self.assertEqual(app.metric[0].value,'100')
        r=app.session_state[s+'_report']
        self.assertEqual(r['input_context']['assay']['source_location'],'Table2')
        self.assertEqual(r['input_context']['human']['value'],'100')
        self.assertTrue(app.get('download_button'))
        self.assertEqual(app.session_state['project'].to_dict(),before)
        app.text_input(key=s+'_human_value').input('200')
        app.text_area(key=s+'_human_excerpt').input('Human unbound Cmax was 200 nM.')
        submit(app)
        self.assertEqual(app.metric[0].value,'50')
        self.assertEqual(app.session_state[s+'_report']['input_context']['human']['value'],'200')

    def test_bad_source_after_valid_run_removes_numeric_result(self):
        app=self.start();s=complete(app);submit(app)
        self.assertTrue(app.metric)
        app.text_input(key=s+'_assay_location').input('')
        submit(app)
        self.assertFalse(app.metric)
        self.assertIsNone(app.session_state[s+'_report']['ratio'])
        self.assertTrue(app.warning)

    def test_missing_analyte_after_valid_run_withholds_ratio(self):
        app=self.start();s=complete(app);submit(app)
        self.assertTrue(app.metric)
        app.text_input(key=s+'_human_analyte').input('')
        submit(app)
        self.assertFalse(app.metric)
        self.assertIsNone(app.session_state[s+'_report']['ratio'])
        self.assertIn('analyte_mismatch',[item['code'] for item in app.session_state[s+'_report']['issues']])

    def test_project_compound_and_endpoint_switch_do_not_show_another_ratio(self):
        from nora.compound_review import create_compound_project
        from nora.endpoint_profiles import PROFILE_BY_KEY
        app=self.start();complete(app);submit(app)
        old=scope(app)
        new=create_compound_project('Another synthetic candidate')
        new.assessment_input.context_of_use.target_endpoint=PROFILE_BY_KEY['cardiac'].endpoint
        app.session_state['project']=new;app.run()
        self.assertNotEqual(scope(app),old)
        self.assertFalse(app.metric)
        self.assertTrue(all(w.value=='' for w in [*app.text_input,*app.text_area]))
        new.assessment_input.context_of_use.target_endpoint=PROFILE_BY_KEY['exposure'].endpoint
        app.run()
        self.assertFalse(app.metric)
        self.assertFalse(app.text_input)
        self.assertTrue(app.info)

unittest.main()
'''


class ExposureWorkbenchUiTests(unittest.TestCase):
    def test_four_isolated_real_form_cases(self):
        r=subprocess.run([sys.executable,'-B','-c',CHILD],cwd=ROOT,
                         env={**os.environ,'PYTHONDONTWRITEBYTECODE':'1'},capture_output=True,text=True,timeout=120)
        self.assertEqual(r.returncode,0,r.stdout+r.stderr)
        self.assertIn('Ran 5 tests',r.stderr)


if __name__=='__main__':unittest.main()


