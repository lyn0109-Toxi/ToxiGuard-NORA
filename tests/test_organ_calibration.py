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

from nora import organ_calibration as oc
from nora.calibration_visuals import validation_png, scores_png
from nora.compound_review import create_compound_project
from nora.structure_prediction_service import save_structure_prediction
from scripts.build_organ_calibration import calibrate, viability, INPUTS


def saved(s="CC(=O)Nc1ccc(O)cc1"):
    p = oc.nam.engine.parse_structure(smiles=s)
    return save_structure_prediction(create_compound_project("QA"),p,oc.nam.engine.predict_structure(p),candidate_label="QA")


class OrganCalibrationTests(unittest.TestCase):
    def test_sources_and_handling(self):
        meta,profiles = oc.release()
        self.assertEqual(meta["inputs"],INPUTS)
        self.assertEqual(len(profiles),6662)
        for assay,n in (("hepg2",5957),("hek293",5505),("free",883),("bsep",431)):
            self.assertEqual(sum(assay in row for row in profiles.values()),n)
        with patch.object(oc.nam,"SHA","0"*64):
            self.assertRaises(ValueError,oc.release.__wrapped__)
        sample = dict(PUBCHEM_ACTIVITY_OUTCOME="Active",**{"Phenotype-Replicate_1":"Cytotoxic"})
        self.assertEqual(viability(sample),1)
        self.assertIsNone(viability(dict(sample,**{"Phenotype-Replicate_2":"Inactive"})))
        self.assertIsNone(viability(dict(sample,PUBCHEM_ACTIVITY_OUTCOME="Inconclusive")))
        blank = oc.nam.measurement()
        self.assertIsNone(oc.features("kidney",blank,dict(free=1,bsep=20,qualifier="=",hepg2=1)))
        self.assertIsNone(oc.features("liver",blank,dict(bsep=50,qualifier=">",hek293=1)))
        self.assertEqual(oc.features("liver",blank,dict(bsep=100,qualifier=">"))[-2],0)
        self.assertEqual(calibrate(np.arange(20),np.zeros(20)),(1.,0.))
        r = oc.reliability(np.array([0,1,1]),np.array([0.,.2,1.]))
        self.assertEqual([b["n"] for b in r["bins"]],[1,1,0,0,1])
        self.assertAlmostEqual(r["ece"],.8/3)

    def test_separation(self):
        for k in oc.ORGANS:
            rows = [r for r in oc.selected("oof","matched") if r["organ"]==k]
            self.assertEqual(len(rows),len({r["smiles"] for r in rows}))
            for key,p in oc.release()[0]["models"][k].items():
                freeze = key=="frozen"
                fold = key if freeze else int(key)
                src = [r for r in oc.nam.replay.records()["oof"] if r["organ"]==k and
                       r["smiles"] in {x["smiles"] for x in rows}]
                tr = [r for r in src if oc.nam.training(r,fold)]
                test = [r for r in src if (r["original_partition"]=="test" if freeze else r["fold"]==fold)]
                cal = [r for r in src if (r["original_partition"]=="calibration" if freeze else r["fold"]==fold%5+1)]
                for part,field in ((tr,"train_n"),(cal,"cal_n"),(test,"test_n")):
                    self.assertEqual(len(part),p[field])
                for attr in ("family","scaffold"):
                    sets = [{r[attr] for r in part} for part in (tr,cal,test)]
                    self.assertEqual(len(set.union(*sets)),sum(map(len,sets)))
                self.assertGreater(p["slope"],0)

    def test_comparisons(self):
        for mode,totals in (("oof",[(495,415,105,35,106,29),(220,195,50,36,39,46)]),
                            ("frozen",[(95,77,27,0,26,7),(44,40,9,8,12,6)]),
                            ("external",[(14,11,8,0,5,0)])):
            report = oc.report(mode)
            self.assertFalse(report["automatic_decision"])
            for m,expected in zip(report["metrics"].values(),totals):
                a,b = m["baseline"],m["calibrated"]
                self.assertEqual((m["n"],m["previous_n"],a["fp"],a["fn"],b["fp"],b["fn"]),expected)
                self.assertEqual(m["n"],sum(r["n"] for r in b["bins"]))
                self.assertTrue(m["calibration_brier_delta_ci"][0]<0<m["calibration_brier_delta_ci"][1])
            for scope in oc.SCOPES:
                for lang in ("ko","en"):
                    with Image.open(BytesIO(validation_png(mode,scope,lang))) as im:
                        self.assertEqual(json.loads(im.info["ntr_evaluation"]),oc.report(mode,scope))
            for row in oc.selected(mode,"matched"):
                if not row["exposure"]:
                    self.assertEqual(row["raw_score"],row["assay_score"])
                if not row["common"]:
                    self.assertEqual(row["previous_score"],row["baseline_score"])
        self.assertRaises(ValueError,oc.selected,"oof","other")

    def test_structure_replay_and_manual(self):
        run = saved()
        copy = deepcopy(run)
        result = oc.screen(run)
        self.assertEqual(len(result["results"]),2)
        for r in result["results"]:
            expected = next(x for x in oc.cases() if x["organ"]==r["organ"] and x["name"]=="Acetaminophen")
            self.assertEqual(r["fold"],expected["fold"])
            self.assertEqual(r["calibrated_score"],expected["calibrated_score"])
        rec = dict(unit="uM",protocol="AID1224870/1224874-SPD31149",confirmed=True,source="Private QA",
                   hepg2=0,structure_sha256=run["structure_sha256"])
        r = oc.screen(run,rec)
        self.assertEqual(r["held"]["kidney"],"insufficient")
        self.assertFalse(r["results"][0]["exposure"])
        self.assertNotIn(b"Private QA",scores_png(r))
        for bad in (dict(unit="nM"),dict(confirmed=False),dict(source=" "),dict(structure_sha256="x"),
                    dict(bsep=.2,qualifier=">"),dict(hepg2=True),dict(free=1),dict(free=float("nan"))):
            self.assertRaises(ValueError,oc.screen,run,dict(rec,**bad))
        self.assertEqual(oc.screen(run,dict(rec,free=1e9,exposure="human_free_cmax",exposure_source="QA"))
                         ["held"]["liver"],"exposure_outside_training")
        self.assertEqual(oc.screen(run,dict(rec,bsep=1e-9,qualifier="="))["held"]["liver"],"bsep_outside_training")
        self.assertEqual(run,copy)
        run["report_sha256"]="0"*64
        self.assertRaises(ValueError,oc.screen,run)
        self.assertRaises(ValueError,oc.screen,saved("CCO.[Na+]"))

    def test_workbench(self):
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
    app.radio(key="nme_section").set_value("calibration").run()
    assert not app.exception and not app.error,[e.message for e in app.exception]
    assert any("28건" in e.label for e in app.expander)
    app.radio(key="cal_mode").set_value("frozen").run()
    app.radio(key="cal_error").set_value("fp").run()
    app.selectbox(key="cal_scope").set_value("exposure").run()
    app.radio(key="cal_mode").set_value("external").run()
    app.radio(key="nora_language").set_value("English").run()
    assert not app.error and not app.exception
    assert any(e.label=="Calibration JSON" for e in app.get("download_button"))
    app=_app()
    _button(app,"Load known structure example").click().run()
    next(e for e in app.text_area if e.label=="SMILES").input("CC(=O)Nc1ccc(O)cc1").run()
    _button(app,"Run local structure prediction").click().run()
    before=deepcopy(app.session_state.qa_project.to_dict())
    def field(elements,end):
        return next(e for e in elements if "_calibration_" in str(e.key) and e.key.endswith(end))
    def visible():
        assert not app.exception,[e.message for e in app.exception]
        return any(e.label=="Liver and kidney scores JSON" for e in app.get("download_button"))
    field(app.checkbox,"_enable").check().run()
    assert visible()
    field(app.checkbox,"_manual").check().run()
    assert not visible()
    field(app.number_input,"_bsep").set_value(14.0)
    field(app.text_input,"_source").input("QA assay").run()
    next(e for e in app.checkbox if "_calibration_" in str(e.key) and "_confirm_" in str(e.key)).check().run()
    assert visible()
    field(app.number_input,"_bsep").set_value(18.0).run()
    assert not visible()
    assert app.session_state.qa_project.to_dict()==before
"""
        result = subprocess.run([sys.executable,"-c",code],cwd=Path(__file__).resolve().parents[1],
                                capture_output=True,text=True,timeout=240)
        self.assertEqual(result.returncode,0,(result.stdout+result.stderr)[-1900:])
