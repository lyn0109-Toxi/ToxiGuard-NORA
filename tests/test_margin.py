from copy import deepcopy
from io import BytesIO
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image
from pypdf import PdfReader

from nora import margin as m
from nora.compound_review import create_compound_project
from nora.margin_pdf import candidate_pdf
from nora.margin_visuals import candidate_png, comparison_png
from nora.structure_prediction_service import save_structure_prediction
from scripts.build_margin import select, development, split, FOLDS


def saved(name, s=None):
    eng = m.nam.engine
    if not s:
        s = next(r["smiles"] for r in m.nam.replay.records()["oof"] if r["name"].lower()==name.lower())
    p = eng.parse_structure(smiles=s)
    return save_structure_prediction(create_compound_project("private-project"),p,eng.predict_structure(p),
                                     candidate_label="private-label")


class MarginTests(unittest.TestCase):
    def test_source_and_censoring(self):
        study = m.panels()["study"]
        self.assertEqual(len(study),110)
        self.assertEqual(sum(r["reference"] for r in study),69)
        self.assertEqual(sum(r["phh"]["q"]==">" for r in study),70)
        dig = next(r for r in study if r["name"]=="Digoxin")
        self.assertEqual(dig["phh"]["q"],"<")
        self.assertIsNone(m.interval_call(dig["phh"],10))
        self.assertEqual(m.interval_call(dig["phh"],50),1)
        conflict = next(r for r in study if r["name"]=="Fluoxetine")["tissue"]
        self.assertFalse(conflict["consistent"])
        self.assertIsNone(m.interval_call(conflict,50))
        self.assertIsNone(m.interval_call(dict(conflict,q="~",consistent=True),50))
        bound = dict(conflict,q=">",published=10,consistent=True)
        self.assertEqual(m.interval_call(bound,10),0)
        self.assertIsNone(m.interval_call(bound,25))
        for cut,n in zip(m.CUTS,(67,57,57,51)):
            q = m.study(cut)
            self.assertEqual(q["paired"],n)
            self.assertEqual(q["tissue"]["disagreement"],7)
            for key in ("phh","tissue"):
                self.assertEqual(q[key]["tp"]+q[key]["fn"]+q["held_positives"],69)

    def test_threshold_and_training(self):
        self.assertRaises(ValueError,select,[1,0],[.1,.4],[.1,float("nan")])
        self.assertTrue(select([1,0],[.6,.4],[.4,.5])["keep"])
        self.assertFalse(select([1,0],[.6,.7],[.7,.2])["keep"])
        for k in m.nam.ORGANS:
            model,rows,bits,y = development(k)
            x = np.stack([np.r_[*m.inputs(m.measurements(r["smiles"],k),k)] for r in rows])
            for fold in FOLDS:
                tr,ca,te = split(rows,fold,model["reference_identities"])
                for arm,params in m.release()[k][str(fold)].items():
                    c = params["selection"]
                    self.assertEqual(len(ca),c["n"])
                    self.assertEqual(sum(y[ca]),c["positive"])
                    self.assertLessEqual(c["fn"],c["old_fn"])
                    self.assertEqual(c["keep"],c["fp"]>=c["old_fp"])
                    if arm=="exposure":
                        self.assertEqual(params["weights"]["counts"][20:],np.isfinite(x[tr]).sum(axis=0).tolist())

    def test_coverage_and_transitions(self):
        self.assertEqual(m.panels()["audit"]["structures"],6200)
        self.assertEqual(m.report("oof","paired")["total"],819)
        self.assertEqual(m.report()["sources"]["DICTrank"],m.nam.replay.SOURCES["cardiac"][1])
        self.assertEqual(m.report("frozen")["total"],352)
        expected = {"liver":(174,45),"kidney":(62,60),"cardiac":(191,20)}
        for k,r in m.report()["metrics"].items():
            a,b = r["baseline"],r["exposure"]
            self.assertEqual((b["fp"],b["fn"]),expected[k])
            self.assertEqual(a["fp"]-b["spared"]+b["added_fp"],b["fp"])
            self.assertEqual(a["fn"]-b["recovered"]+b["new_misses"],b["fn"])
            self.assertFalse(b["passes"])
        for row in m.assessed():
            if row["exposure_fallback"]:
                self.assertEqual(row["baseline"],row["exposure"])
            if not row["inside"] or not row["paired"] or row["baseline"]!=row["exposure"]:
                self.assertTrue(row["hold"])
        ext = m.report("livertox")["metrics"]["liver"]
        self.assertEqual((ext["n"],ext["paired"],ext["exposure"]["fp"],ext["exposure"]["fn"]),(43,6,26,0))
        self.assertFalse(ext["exposure"]["passes"])
        self.assertRaises(ValueError,m.report,"livertox","paired")
        self.assertFalse(m.nam.external.known()[2].intersection(r["scaffold"] for r in m.assessed("livertox")))

    def test_submitted_record_is_bound_and_replaces(self):
        run = saved("Fluoxetine")
        old = deepcopy(run)
        data = dict(structure_sha256=run["structure_sha256"],source="QA-7",organ="cardiac",exposure="free",
                    unit="uM",qualifier=">",method="3081",value=5,free_cmax=.3,confirmed=True)
        for k,v in (("free_cmax",0),("value",-1),("value",True),("value",np.nan),("value",np.inf),
                    ("source"," "),("method","other"),("confirmed",False),("unit","nM"),
                    ("structure_sha256","stale"),("exposure","total")):
            self.assertRaises(ValueError,m.manual_record,{**data,k:v},run["structure_sha256"])
        with patch("requests.sessions.Session.request",side_effect=AssertionError("Network access")):
            new = m.screen(run,data)
        self.assertEqual(run,old)
        r = new["results"][0]
        self.assertEqual(r["organ"],"cardiac")
        self.assertIsNone(r["measurement"]["reported_ratio"])
        self.assertIsNone(r["measurement"]["nav"])
        self.assertTrue(np.isnan(m.inputs(r["measurement"],"cardiac")[0]).all())
        self.assertEqual(r["measurement"]["herg_q"],">")
        self.assertTrue(r["analysis"]["hold"])
        self.assertNotIn("score",r["analysis"])
        self.assertIsNone(m.screen(run)["source"])
        run["report_sha256"]="0"*64
        self.assertRaises(ValueError,m.screen,run)
        self.assertRaises(ValueError,m.screen,saved("salt","CC(=O)[O-].[Na+]"))

    def test_live_figures_and_pdf(self):
        result = m.screen(saved("Digoxin"))
        self.assertFalse(result["automatic_decision"])
        self.assertEqual(result["study"]["phh"]["q"],"<")
        self.assertNotIn("private-",json.dumps(result))
        self.assertNotIn("reference",json.dumps(result))
        for lang in ("ko","en"):
            for png,report in ((candidate_png(result,lang),result),(comparison_png("tissue","all",lang),m.study())):
                with Image.open(BytesIO(png)) as pic:
                    self.assertEqual(json.loads(pic.info["ntr_evaluation"]),report)
            pdf = PdfReader(BytesIO(candidate_pdf(result,lang,"Digoxin")))
            self.assertEqual(len(pdf.pages),1)
            text = pdf.pages[0].extract_text()
            self.assertIn("Digoxin",text)
            self.assertIn("<0.15",text)
            self.assertNotIn("\x00",text)
        data = m.screen(saved("Clozapine"))
        liver = next(r for r in data["results"] if r["organ"]=="liver")["analysis"]
        self.assertIsInstance(liver["fold"],int)
        self.assertFalse(liver["hold"])
        self.assertIn("score",liver)

    def test_public_demo(self):
        code = r"""
import os,tempfile
from copy import deepcopy
from streamlit.testing.v1 import AppTest
from scripts.verify_structure_prediction_ui import _app,_button
with tempfile.TemporaryDirectory() as tmp:
    os.environ.update(NORA_DATA_DIR=tmp,NTR_ACCESS_MODE="public_demo")
    app=AppTest.from_file("streamlit_app.py",default_timeout=120)
    app.session_state["nora_language"]="한국어"
    app.run()
    app.button(key="open_nme_validation").click().run()
    app.radio(key="nme_section").set_value("margin").run()
    def check():
        assert not app.error and not app.exception,[e.message for e in app.exception]
    check()
    app.selectbox(key="mr_scope").set_value("paired").run()
    for mode in ("frozen","livertox","tissue"):
        app.selectbox(key="mr_mode").set_value(mode).run()
        check()
    app.radio(key="mr_cut").set_value(50).run()
    app.radio(key="nora_language").set_value("English").run()
    check()
    assert any(e.label=="Study rows CSV" for e in app.get("download_button"))
    app=_app()
    _button(app,"Load known structure example").click().run()
    _button(app,"Run local structure prediction").click().run()
    before=deepcopy(app.session_state.qa_project.to_dict())
    def find(items,part):
        return next(e for e in items if "_margin_" in str(e.key) and part in str(e.key))
    def pdf():
        check()
        return any(e.label=="Meeting brief PDF" for e in app.get("download_button"))
    find(app.checkbox,"_open").check().run()
    assert pdf()
    find(app.checkbox,"_own").check().run()
    assert not pdf()
    find(app.number_input,"_liver_v").set_value(3.0)
    find(app.number_input,"_liver_c").set_value(.04)
    find(app.text_input,"_liver_s").input("QA panel").run()
    find(app.checkbox,"_confirmed_").check().run()
    assert pdf()
    find(app.number_input,"_liver_c").set_value(.05).run()
    assert not pdf()
    assert before==app.session_state.qa_project.to_dict()
"""
        r = subprocess.run([sys.executable,"-c",code],cwd=Path(__file__).resolve().parents[1],
                           capture_output=True,text=True,timeout=260)
        self.assertEqual(r.returncode,0,(r.stdout+r.stderr)[-1700:])
