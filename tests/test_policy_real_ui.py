from copy import deepcopy
from types import SimpleNamespace
import unittest

from streamlit.testing.v1 import AppTest
from nora.exposure_comparison import compare_exposure_concentrations
from nora.exposure_workbench import _scope
from test_exposure_comparison import example


SCRIPT = """
import streamlit as st
from types import SimpleNamespace
from nora.endpoint_profiles import PROFILE_BY_KEY
from nora.exposure_workbench import render_exposure_comparison_workbench
if 'project' not in st.session_state:
    st.session_state.project = SimpleNamespace(
        project_id='SYNTHETIC-PROJECT', compound_name='Synthetic candidate',
        assessment_input=SimpleNamespace(
            context_of_use=SimpleNamespace(target_endpoint=PROFILE_BY_KEY['cardiac'].endpoint)))
render_exposure_comparison_workbench(st.session_state.project, language='en', key='test')
"""


class TestPolicyRealUi(unittest.TestCase):
    def test_legacy_and_unknown_result_are_not_displayed(self):
        for policy in (None, "future-policy"):
            with self.subTest(policy=policy):
                app = AppTest.from_string(SCRIPT, default_timeout=30).run()
                self.assertFalse(app.exception, [x.message for x in app.exception])
                key = _scope(app.session_state.project, "cardiac", "test") + "_report"
                legacy = compare_exposure_concentrations(example())
                if policy is None:
                    legacy.pop("calculation_policy_version")
                else:
                    legacy["calculation_policy_version"] = policy
                original = deepcopy(legacy)
                app.session_state[key] = legacy
                app.run()
                self.assertFalse(app.exception, [x.message for x in app.exception])
                self.assertFalse(app.metric)
                self.assertTrue(any("unknown or different" in item.value for item in app.warning))
                self.assertTrue(app.get("download_button"))
                self.assertEqual(app.session_state[key], original)


if __name__ == "__main__":
    unittest.main()
