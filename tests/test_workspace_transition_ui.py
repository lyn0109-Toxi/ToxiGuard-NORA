"""Same-ID reimport refreshes real Streamlit metadata controls."""
from pathlib import Path
import subprocess
import sys
import unittest


class WorkspaceTransitionUITests(unittest.TestCase):
    def test_same_identity_reimport_does_not_reapply_stale_metadata(self):
        code = r'''
from streamlit.testing.v1 import AppTest
app = AppTest.from_string("""
import streamlit as st
from nora.projects import ProjectBundle
from nora.workspace_transitions import activate_project
if 'nora_project' not in st.session_state:
    st.session_state['nora_project'] = ProjectBundle.new('Old metadata', owner='Old owner')
p = st.session_state['nora_project']
name = st.text_input('Project name', value=p.project_name, key=f'project_name_{p.project_id}')
owner = st.text_input('Owner', value=p.owner, key=f'project_owner_{p.project_id}')
if st.button('Reimport same identity'):
    data = p.to_dict()
    data['project_name'] = 'Imported project name'
    data['owner'] = 'Imported owner'
    activate_project(st.session_state, ProjectBundle.from_dict(data))
    st.rerun()
if st.button('Apply metadata'):
    p.project_name, p.owner = name, owner
""", default_timeout=30).run()
assert not app.exception, [item.message for item in app.exception]
identity = app.session_state['nora_project'].project_id
app.button[0].click().run()
assert not app.exception, [item.message for item in app.exception]
assert app.text_input[0].value == 'Imported project name'
assert app.text_input[1].value == 'Imported owner'
app.button[1].click().run()
assert not app.exception, [item.message for item in app.exception]
assert app.session_state['nora_project'].project_id == identity
assert app.session_state['nora_project'].project_name == 'Imported project name'
assert app.session_state['nora_project'].owner == 'Imported owner'
print('same-ID metadata reimport PASS')
'''
        run = subprocess.run([sys.executable, "-c", code], cwd=Path(__file__).resolve().parents[1],
                             text=True, capture_output=True, timeout=60)
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        self.assertIn("same-ID metadata reimport PASS", run.stdout)


if __name__ == "__main__":
    unittest.main()
