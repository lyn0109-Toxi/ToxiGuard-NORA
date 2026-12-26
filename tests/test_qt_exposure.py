import csv
from copy import deepcopy
from io import BytesIO,StringIO
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

from PIL import Image
from nora import qt_exposure as q
from nora.qt_visuals import validation_png,scores_png
from nora.compound_review import create_compound_project
from nora.structure_prediction_service import save_structure_prediction


def run_for(s):
    p = q.nam.engine.parse_structure(smiles=s)
    return save_structure_prediction(create_compound_project("QA"),p,q.nam.engine.predict_structure(p),candidate_label="QA")


def case(name):
    return next(r for r in q.eligible("category") if r["name"]==name)


def manual(run):
    return dict(confirmed=True,assay="SPD_3081",unit="uM",ic50_uM=1,qualifier="=",exposure="human_free_cmax",
                free_cmax_uM=.02,structure_sha256=run["structure_sha256"],assay_source="QA A",exposure_source="QA B")


class QTExposureTests(unittest.TestCase):
    def test_separation_and_replay(self):
        for mode,n,training in (("category",70,59),("point",29,35)):
            fitted = q.training(mode)
            self.assertEqual(len(fitted),training)
            self.assertEqual(q.digest(fitted),q.release()["models"][mode]["train_sha256"])
            self.assertEqual(len(set(r["assay_row"] for r in fitted)),len(fitted))
            rows = q.eligible(mode)
            self.assertEqual(len(rows),n)
            self.assertEqual(len({r["family"] for r in rows}),n)
            self.assertEqual(len({r["source_row"] for r in q.audit(mode)}),255)
            self.assertEqual(len(list(csv.DictReader(StringIO(q.export(mode).decode("utf-8-sig"))))),255)
            for r in rows:
                self.assertFalse(q.overlap(q.nam.external.identity(r["smiles"])))
                self.assertNotIn(r["scaffold"],q.development_groups()[2])
                self.assertNotIn(r["assay_row"],{x["assay_row"] for x in fitted})
                if mode=="point":
                    self.assertEqual(r["qualifier"],"=")
        with patch.object(q.ev,"SHA","0"*64):
            self.assertRaises(ValueError,q.release.__wrapped__)

    def test_matched_results(self):
        for mode,pairs,strict in (("category",[(6,18),(6,16),(5,12),(6,15)],7),
                                  ("point",[(4,8),(3,11),(2,10),(5,13)],3)):
            r = q.receipt(mode)
            self.assertFalse(r["automatic_decision"])
            self.assertFalse(r["improvement_both"])
            self.assertEqual(r["other_panel_disjoint"]["n"],strict)
            self.assertEqual(sum(r["excluded"].values())+r["metrics"]["n"],255)
            for k,pair in zip(q.ARMS,pairs):
                m = r["metrics"][k]
                self.assertEqual((m["fp"],m["fn"]),pair)
            for lang in ("en","ko"):
                with Image.open(BytesIO(validation_png(mode,lang))) as pic:
                    self.assertEqual(json.loads(pic.info["ntr_evaluation"]),r)
        a = q.receipt("category")
        self.assertEqual(a["lower_bounds"],41)
        self.assertEqual(a["transitions"]["added_fn"],3)
        self.assertEqual(a["transitions"]["resolved_fn"],6)
        self.assertAlmostEqual(a["transitions"]["mcnemar_p"],.548828125)

    def test_censoring_and_invalid_records(self):
        m = dict(qualifier=">",ic50_uM=30,free_cmax_uM=.1)
        self.assertEqual(q.binding(m,"category"),[0.,-1.])
        self.assertRaises(ValueError,q.binding,m,"point")
        self.assertEqual(q.binding(dict(m,ic50_uM=10),"category")[0],0)
        self.assertEqual(q.binding(dict(m,qualifier="=",ic50_uM=9),"category")[0],1)
        for change in (dict(ic50_uM=5),dict(qualifier="<"),dict(ic50_uM=True),dict(free_cmax_uM=None),
                       dict(free_cmax_uM=0),dict(free_cmax_uM=float("nan")),dict(ic50_uM=float("inf"))):
            self.assertRaises(ValueError,q.binding,dict(m,**change),"category")

    def test_candidate_and_partial_inputs(self):
        row = case("ivabradine")
        run = run_for(row["smiles"])
        before = deepcopy(run)
        result = q.screen(run)
        self.assertNotIn("reference",result)
        self.assertEqual(result["scores"]["combined_score"],row["combined_score"])
        m = manual(run)
        full = q.screen(run,m)
        self.assertNotIn("assay_row",full["measurements"])
        absent = dict(m,exposure="unavailable",exposure_source="",free_cmax_uM=None)
        partial = q.screen(run,absent)
        self.assertNotIn("combined_score",partial["scores"])
        self.assertFalse(partial["exposure_used"])
        self.assertAlmostEqual(partial["scores"]["assay_score"],full["scores"]["assay_score"])
        self.assertNotIn(b"QA A",scores_png(partial["scores"],"QA"))
        for key,value in (("structure_sha256","other"),("unit","nM"),("confirmed",False),("assay","flux"),
                          ("exposure","total"),("exposure","unavailable"),("assay_source",""),("exposure_source",None)):
            self.assertRaises(ValueError,q.screen,run,dict(m,**{key:value}))
        self.assertEqual(q.screen(run,dict(m,free_cmax_uM=1e8))["held"],"range")
        self.assertEqual(run,before)
        run["report_sha256"]="0"*64
        self.assertRaises(ValueError,q.screen,run)

    def test_training_and_ranges_held(self):
        for s,why in ((q.training("category")[0]["smiles"],"development"),
                      (case("salmeterol")["smiles"],"range")):
            result = q.screen(run_for(s))
            self.assertEqual(result["held"],why)
            self.assertNotIn("scores",result)
        self.assertRaises(ValueError,q.screen,run_for("CCO.[Na+]"))

    def test_live_workbench(self):
        code = r"""
import os,tempfile
from copy import deepcopy
from streamlit.testing.v1 import AppTest
from scripts.verify_structure_prediction_ui import _app,_button
from nora import qt_exposure as q
with tempfile.TemporaryDirectory() as tmp:
    os.environ.update(NORA_DATA_DIR=tmp,NTR_ACCESS_MODE="public_demo")
    app=AppTest.from_file("streamlit_app.py",default_timeout=120)
    app.session_state["nora_language"]="한국어"
    app.run()
    app.button(key="open_nme_validation").click().run()
    app.radio(key="nme_section").set_value("exposure").run()
    app.radio(key="exposure_view").set_value("ml").run()
    assert not app.exception and not app.error,[e.message for e in app.exception]
    assert any("70/255" in e.value for e in app.caption)
    app.selectbox(key="qt_filter_category").set_value("fp").run()
    app.radio(key="qt_analysis").set_value("point").run()
    assert any("29/255" in e.value for e in app.caption)
    app.radio(key="nora_language").set_value("English").run()
    assert any(e.label=="255-row audit CSV" for e in app.get("download_button"))
    assert not app.error and not app.exception
    app=_app()
    _button(app,"Load known structure example").click().run()
    s=next(r["smiles"] for r in q.eligible("category") if r["name"]=="ivabradine")
    next(e for e in app.text_area if e.label=="SMILES").input(s).run()
    _button(app,"Run local structure prediction").click().run()
    before=deepcopy(app.session_state.qa_project.to_dict())
    def control(kind,end):
        return next(e for e in kind if e.key and "_human_exposure_" in e.key and e.key.endswith(end))
    def visible():
        assert not app.exception,[e.message for e in app.exception]
        return any(e.label=="QT research scores JSON" for e in app.get("download_button"))
    control(app.checkbox,"_enable").check().run()
    control(app.checkbox,"_qt_enabled").check().run()
    assert visible()
    control(app.checkbox,"_qt_manual").check().run()
    assert not visible()
    control(app.number_input,"_qt_ic").set_value(1.0)
    control(app.text_input,"_qt_source").input("QA assay").run()
    next(e for e in app.checkbox if "_qt_confirm_" in str(e.key)).check().run()
    assert visible() and any("No exposure used" in e.value for e in app.caption)
    control(app.checkbox,"_has_pk").check().run()
    assert not visible()
    control(app.number_input,"_qt_pk").set_value(.02)
    control(app.text_input,"_qt_exposure").input("QA free").run()
    next(e for e in app.checkbox if "_qt_confirm_" in str(e.key)).check().run()
    assert visible()
    control(app.number_input,"_qt_pk").set_value(.05).run()
    assert not visible()
    assert app.session_state.qa_project.to_dict()==before
"""
        result = subprocess.run([sys.executable,"-c",code],cwd=Path(__file__).resolve().parents[1],
                                capture_output=True,text=True,timeout=240)
        self.assertEqual(result.returncode,0,(result.stdout+result.stderr)[-1900:])
