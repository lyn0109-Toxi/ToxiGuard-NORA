from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]


class SimulationWorkbenchUITests(unittest.TestCase):
    def test_entrypoint_language_switch_resends_current_choices_to_browser(self):
        script = r'''
from copy import deepcopy
import os
from pathlib import Path
import tempfile
from streamlit.testing.v1 import AppTest

with tempfile.TemporaryDirectory(prefix='ntr-simulation-language-') as folder:
    os.environ.update(NORA_DATA_DIR=folder, NTR_ACCESS_MODE='public_demo')
    app = AppTest.from_file(str(Path('streamlit_app.py').resolve()), default_timeout=120)
    app.session_state['nora_language'] = '한국어'
    app.run()
    assert not app.exception, [x.message for x in app.exception]
    app.button(key='open_ly03_simulation').click().run()
    app.selectbox(key='ly03_simulation_scene').set_value('cardiac').run()
    app.radio(key='ly03_simulation_view').set_value('static').run()
    app.checkbox(key='ly03_simulation_reduced').check().run()
    before = deepcopy(app.session_state['nora_project'].to_dict())
    ids = (app.selectbox(key='ly03_simulation_scene').proto.id,
           app.radio(key='ly03_simulation_view').proto.id,
           app.checkbox(key='ly03_simulation_reduced').proto.id)
    for language, scene_label, view_label in (
        ('English', 'Cardiac · hERG test range', 'Static view'),
        ('한국어', '심장 · hERG 시험 범위', '정적 보기'),
    ):
        app.radio(key='nora_language').set_value(language).run()
        assert not app.exception, [x.message for x in app.exception]
        scene = app.selectbox(key='ly03_simulation_scene')
        view = app.radio(key='ly03_simulation_view')
        reduced = app.checkbox(key='ly03_simulation_reduced')
        assert (scene.value, view.value, reduced.value) == ('cardiac', 'static', True)
        assert (scene.proto.id, view.proto.id, reduced.proto.id) == ids
        # The real frontend stores formatted strings. Backend values alone can
        # pass while the browser retains the old language's string selection.
        assert scene.proto.set_value and scene.proto.raw_value == scene_label
        assert view.proto.set_value and view.proto.raw_value == view_label
        assert reduced.proto.set_value and reduced.proto.value is True
        assert app.session_state['nora_project'].to_dict() == before
    # Same-language changes still belong to the user, without repeated resends.
    app.selectbox(key='ly03_simulation_scene').set_value('kidney').run()
    app.radio(key='ly03_simulation_view').set_value('animation').run()
    app.checkbox(key='ly03_simulation_reduced').uncheck().run()
    app.radio(key='nora_language').set_value('English').run()
    assert not app.exception, [x.message for x in app.exception]
    assert app.selectbox(key='ly03_simulation_scene').value == 'kidney'
    assert app.selectbox(key='ly03_simulation_scene').proto.raw_value == 'Kidney · selected readouts'
    assert app.radio(key='ly03_simulation_view').value == 'animation'
    assert app.radio(key='ly03_simulation_view').proto.raw_value == 'Animated explanation'
    assert app.checkbox(key='ly03_simulation_reduced').value is False
    assert app.checkbox(key='ly03_simulation_reduced').proto.set_value
    assert app.checkbox(key='ly03_simulation_reduced').proto.value is False
    assert app.session_state['nora_project'].to_dict() == before
    # Deploy/hot reload can introduce the language marker into an already-open
    # widget session. That first render must also send the current presentation.
    del app.session_state['ly03_simulation_widget_language']
    app.run()
    assert not app.exception, [x.message for x in app.exception]
    assert app.selectbox(key='ly03_simulation_scene').proto.set_value
    assert app.selectbox(key='ly03_simulation_scene').proto.raw_value == 'Kidney · selected readouts'
    assert app.radio(key='ly03_simulation_view').proto.set_value
    assert app.radio(key='ly03_simulation_view').proto.raw_value == 'Animated explanation'
    assert app.checkbox(key='ly03_simulation_reduced').proto.set_value
    assert app.checkbox(key='ly03_simulation_reduced').value is False
    assert app.session_state['nora_project'].to_dict() == before
print('actual-entrypoint KO/EN frontend selection synchronization and project isolation PASS')
'''
        run = subprocess.run([sys.executable, "-c", script], cwd=ROOT, capture_output=True, text=True, timeout=240)
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        self.assertIn("frontend selection synchronization and project isolation PASS", run.stdout)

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
