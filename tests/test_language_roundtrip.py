import json
from pathlib import Path
import re
import subprocess
import sys
import unittest

from nora.i18n import VALUE_EN, VALUE_KO

ROOT = Path(__file__).resolve().parents[1]


class LanguageRoundTripTests(unittest.TestCase):
    def test_rules_and_values(self):
        for file in ("rule_catalog.json", "ai_credibility_rule_catalog.json"):
            for rule in json.loads((ROOT/"data"/file).read_text(encoding="utf-8")):
                for key in ("name_en", "condition_en", "conclusion_en"):
                    self.assertTrue(rule[key])
                    self.assertIsNone(re.search("[가-힣]", rule[key]))
        for term in ("미보고", "ADME / PK·TK 시험", "간 성상세포"):
            self.assertEqual(VALUE_KO[VALUE_EN[term]], term)

    def test_language_roundtrip(self):
        script = r"""
import os, tempfile, re
from copy import deepcopy
from streamlit.testing.v1 import AppTest
tmp = tempfile.TemporaryDirectory()
os.environ.update(NORA_DATA_DIR=tmp.name, NTR_ACCESS_MODE="public_demo")
app = AppTest.from_file("streamlit_app.py", default_timeout=120).run()
def check():
    assert not app.exception and not app.error, [str(e) for e in app.exception]
def lang(q):
    app.radio(key="nora_language").set_value(q).run()
    check()
def go(page):
    app.radio(key="nav_page").set_value(page).run()
    check()
def organs():
    return next(x for x in app.text_input if str(x.key).endswith("_product_organs"))

go("assessment")
assert organs().value == "간, 비장"
lang("English")
assert organs().value == "Liver, spleen", organs().value
assert not any(re.search("[가-힣]", label) for e in app.selectbox for label in e.options), [(e.label,e.options) for e in app.selectbox if any(re.search("[가-힣]",s) for s in e.options)]
lang("한국어")
assert organs().value == "간, 비장"
pid = app.session_state.nora_project.project_id
custom = "복합제 LY-03 · Kidney"
app.text_input(key="project_name_"+pid).set_value(custom)
app.button(key="meta_apply_"+pid).click().run()
lang("English")
assert app.text_input(key="project_name_"+pid).value == custom
go("rules")
app.text_input(key="rule_search").set_value("필수 맥락").run()
app.selectbox(key="rule_role").set_value("R0-R1").run()
for locale in ("한국어", "English"):
    lang(locale)
    assert app.text_input(key="rule_search").value == "필수 맥락"
    assert app.selectbox(key="rule_role").value == "R0-R1"
    table = app.dataframe[0].value
    assert list(table["Rule ID"]) == ["ET-R001"], table
    assert ("Name" in table) == (locale == "English")
go("consulting")
app.text_input(key="studio_search").set_value("tacrolimus").run()
case = app.selectbox(key="studio_case").value
lang("한국어")
assert app.text_input(key="studio_search").value == "tacrolimus"
assert app.selectbox(key="studio_case").value == case
app.text_input(key="studio_search").set_value("").run()
app.selectbox(key="studio_segment").select_index(1).run()
seg = app.selectbox(key="studio_segment").value
case = app.selectbox(key="studio_case").value
lang("English")
assert app.selectbox(key="studio_segment").value == seg
assert app.selectbox(key="studio_case").value == case
go("overview")
app.button(key="open_nme_validation").click().run()
app.radio(key="nme_section").set_value("analogues").run()
check()
app.selectbox(key="analog_mode").set_value("frozen").run()
app.selectbox(key="analog_scope").set_value("supported").run()
app.selectbox(key="analogue_drug_frozen_supported").select_index(2).run()
before = deepcopy(app.session_state.nora_project.to_dict())
for locale in ("한국어","English"):
    lang(locale)
    # AppTest values can be correct even if the browser still displays the
    # previous translation. Check the explicit update sent over the wire.
    for item in (app.radio(key="nme_section"), app.selectbox(key="analog_mode"),
                 app.selectbox(key="analog_scope"), app.selectbox(key="analogue_drug_frozen_supported")):
        assert item.proto.set_value, item.key
    assert app.selectbox(key="analog_mode").proto.raw_value == ("고정 시험군" if locale=="한국어" else "Fixed holdout")
    assert app.selectbox(key="analogue_drug_frozen_supported").value == 2
    expected = ("유사물질" if locale=="한국어" else "Analogues")+" PNG · 12"
    assert expected in [x.label for x in app.get("download_button")]
    assert app.session_state.nora_project.to_dict() == before
app.selectbox(key="analog_mode").set_value("external").run()
check()
assert any(x.label == "Analogues CSV · 4" for x in app.get("download_button"))
app.radio(key="nme_section").set_value("renal").run()
app.selectbox(key="renal_scope").set_value("linked").run()
app.selectbox(key="renal_mode").set_value("frozen").run()
lang("한국어")
assert app.selectbox(key="renal_mode").value == "frozen"
assert app.selectbox(key="renal_scope").value == "linked"
from nora.compound_review import create_compound_project
app.session_state.nora_project = create_compound_project("Tacrolimus")
lang("English")
go("assessment")
assert organs().value == "Unconfirmed"
assert app.session_state.nora_project.assessment_input.product.target_organs == "미확인"
assert any("Ingredient review · Tacrolimus" in item.value for item in app.markdown)
lang("한국어")
assert organs().value == "미확인"
assert app.session_state.nora_project.compound_name == "Tacrolimus"
from scripts.verify_structure_prediction_ui import _app, _button
app = _app()
_button(app, "Load known structure example").click().run()
_button(app, "Run local structure prediction").click().run()
before = deepcopy(app.session_state.qa_project.to_dict())
next(x for x in app.checkbox if "_analogues_" in str(x.key)).check().run()
check()
assert any(x.label == "Analogue card JSON" for x in app.get("download_button"))
assert before == app.session_state.qa_project.to_dict()
"""
        p = subprocess.run([sys.executable, "-c", script], cwd=ROOT, capture_output=True,
                           text=True, timeout=250)
        self.assertEqual(p.returncode, 0, p.stderr[-1900:])
