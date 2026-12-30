import unittest
from streamlit.testing.v1 import AppTest


SCRIPT = """
import streamlit as st
from nora.translated_widgets import begin_language_render
from nora.exposure_workbench import concentration_fields
language=st.radio("Language", ["en","ko"], key="ui_language")
begin_language_render(language)
with st.form("form"):
    value=concentration_fields("field","cardiac",language,analytes=("parent","metabolite"))
    if st.form_submit_button("Save"):
        st.session_state["payload"] = value
"""


class TestLanguageTransition(unittest.TestCase):
    def test_translated_analyte_selection_preserves_canonical_value(self):
        app = AppTest.from_string(SCRIPT, default_timeout=30).run()
        self.assertFalse(app.exception, [x.message for x in app.exception])
        for side in ("assay", "human"):
            widget = app.selectbox(key="field_"+side+"_analyte")
            self.assertIn("Parent", widget.options)
            widget.set_value("parent")
        app.button[0].click().run()
        self.assertEqual(app.session_state["payload"]["assay"]["analyte"], "parent")
        app.radio(key="ui_language").set_value("ko").run()
        self.assertFalse(app.exception, [x.message for x in app.exception])
        for side in ("assay", "human"):
            widget = app.selectbox(key="field_"+side+"_analyte")
            self.assertIn("모물질", widget.options)
            self.assertEqual(widget.value, "parent")
        app.button[0].click().run()
        self.assertEqual(app.session_state["payload"]["human"]["analyte"], "parent")
        app.radio(key="ui_language").set_value("en").run()
        self.assertFalse(app.exception, [x.message for x in app.exception])
        self.assertEqual(app.selectbox(key="field_assay_analyte").value, "parent")
        self.assertIn("Parent", app.selectbox(key="field_assay_analyte").options)


if __name__ == "__main__":
    unittest.main()
