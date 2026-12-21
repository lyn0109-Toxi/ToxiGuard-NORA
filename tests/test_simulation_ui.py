from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]


class SimulationWorkbenchUITests(unittest.TestCase):
    def test_scenes_controls_exports_leave_real_project_untouched(self):
        script = r'''
from pathlib import Path
import tempfile
from streamlit.testing.v1 import AppTest
from nora.projects import project_json_bytes

code = """
from nora.projects import ProjectBundle
from nora.simulation_workbench import render_simulation_workbench
import streamlit as st
if 'nora_project' not in st.session_state:
    p = ProjectBundle.new('Real review sentinel')
    p.compound_name = 'Existing real review'
    st.session_state['nora_project'] = p
render_simulation_workbench(key='test_simulation')
"""
with tempfile.TemporaryDirectory(prefix='ntr-simulation-ui-') as folder:
    appfile = Path(folder) / 'app.py'
    appfile.write_text(code)
    app = AppTest.from_file(str(appfile), default_timeout=60).run()
    assert not app.exception, [x.message for x in app.exception]
    before = project_json_bytes(app.session_state['nora_project'])
    for scene in ('liver','cardiac','kidney','pharmacology','rat','protocol','exposure'):
        app.selectbox[0].set_value(scene).run()
        assert not app.exception, [x.message for x in app.exception]
        assert app.selectbox[0].value == scene
        assert project_json_bytes(app.session_state['nora_project']) == before
    app.radio[0].set_value('static').run()
    assert not app.exception, [x.message for x in app.exception]
    app.checkbox[0].check().run()
    assert not app.exception, [x.message for x in app.exception]
    downloads = app.get('download_button')
    labels = {x.proto.label for x in downloads}
    assert {'가상 시연 PNG','가상 시연 JSON','가상 시연 CSV'} <= labels, labels
    app.button[0].click().run()
    assert not app.exception, [x.message for x in app.exception]
    assert '가상 시연 7쪽 PDF' in {x.proto.label for x in app.get('download_button')}
    assert project_json_bytes(app.session_state['nora_project']) == before
    assert all(x.value.find('data/simulations/') >= 0 for x in app.caption if 'ly03-scientific-script' in x.value)
print('simulation scenes, motion controls, exports and real-project isolation PASS')
'''
        run = subprocess.run([sys.executable, "-c", script], cwd=ROOT, capture_output=True, text=True, timeout=180)
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        self.assertIn("real-project isolation PASS", run.stdout)


if __name__ == "__main__":
    unittest.main()
