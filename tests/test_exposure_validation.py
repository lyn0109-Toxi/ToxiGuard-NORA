from copy import deepcopy
from io import BytesIO
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

from PIL import Image
from nora import exposure_validation as ev, organ_nams as org
from nora.compound_review import create_compound_project
from nora.exposure_validation_workbench import choices
from nora.exposure_visuals import comparison_png,case_png
from nora.structure_prediction_service import save_structure_prediction


def run_for(smiles):
    p = create_compound_project("QA")
    a = org.nam.engine.parse_structure(smiles=smiles)
    return save_structure_prediction(p,a,org.nam.engine.predict_structure(a),candidate_label="QA")


class ExposureBenchmarkTests(unittest.TestCase):
    def test_audit_and_holdouts(self):
        for strict,expected,shared in ((False,((48,8,21,9,10,18),(72,14,30,15,13,29)),34),
                                       (True,((8,2,2,2,2,3),(11,4,2,4,1,5)),5)):
            data = ev.receipt(strict)
            self.assertEqual(data["shared_families"],shared)
            for arm,target in zip(ev.ARMS,expected):
                m = data["metrics"][arm]
                b = m["baseline"]
                self.assertEqual((m["n"],b["tp"],b["tn"],b["fp"],b["fn"],m["paired"]["n"]),target)
                self.assertEqual(m["n"]+sum(m["exclusions"].values()),m["source_n"])
                rs = ev.eligible(arm,strict)
                self.assertEqual(len(set(r["family"] for r in rs)),len(rs))
                for r in rs:
                    for key,seen in zip(("smiles","family","scaffold"),ev.excluded_ids(strict)):
                        self.assertNotIn(r[key],seen)
                    if strict:
                        self.assertIsNone(org.nam.external.overlap(org.nam.external.identity(r["smiles"])))
                    if arm=="tdp":
                        self.assertIn(r["tdp_class"],[1,4])
                    p = org.study("cardiac")["models"]["all_data"]
                    self.assertAlmostEqual(org.predict(r["smiles"],[.8],p,"structure"),r["baseline_score"])
            self.assertEqual(data["metrics"]["signal"]["exclusions"]["missing_signal"],12)

    def test_paired_denominator_and_resampling(self):
        self.assertIsNone(ev.paired([])["auroc"]["published_ratio"])
        for arm,frac in zip(ev.ARMS,(74/77,171/208)):
            m = ev.receipt()["metrics"][arm]["paired"]
            self.assertAlmostEqual(m["auroc"]["published_ratio"],frac)
            self.assertLess(m["ci95"]["ratio"][0],frac)
            self.assertGreaterEqual(m["ci95"]["ratio"][1],frac)
            self.assertFalse(ev.receipt(True)["metrics"][arm]["paired"]["ci95"])
        self.assertEqual(ev.release()["check"],dict(sources=74,verified=54,max_tested=9,unverified=11,
                                                     below=22,other=32,below_signal=18,other_signal=14))

    def test_identity_and_units(self):
        names = choices()
        self.assertEqual(len(names),len(set(names.values())))
        a = ev.release()["assay_audit"]
        self.assertEqual(sum(v for k,v in a.items() if k!="assay_rows"),1822)
        ratios = bounds = pairs = conflicts = 0
        for s,items in ev.profiles().items():
            conflicts += ev.evidence(s)["free_above_other_source_total"]
            if "cardiac" in items:
                h = items["cardiac"]
                if h["status"]=="identity_hold":
                    self.assertNotIn("free_cmax_uM",h)
                    self.assertNotIn("ic50_uM",h)
                elif h["qualifier"]==">":
                    bounds += 1
                    self.assertIsNone(h["published_ratio"])
                else:
                    ratios += 1
                    self.assertAlmostEqual(h["ic50_uM"]/h["free_cmax_uM"]/h["published_ratio"],1,places=5)
            if "liver" in items:
                pairs += items["liver"]["ic10_uM"] is not None
                self.assertNotIn("published_ratio",items["liver"])
        self.assertEqual((ratios,bounds,pairs,conflicts),(219,499,142,35))

    def test_case_integrity_and_images(self):
        ids = {v:s for s,v in choices().items()}
        for name,status in (("Simvastatin","bound"),("Amiodarone","verified"),("Tacrolimus","identity_hold")):
            case = ev.evidence(ids[name])
            self.assertEqual(case["measurements"]["cardiac"]["status"],status)
            with Image.open(BytesIO(case_png(case))) as im:
                self.assertEqual(json.loads(im.info["ntr_evaluation"]),case)
        for strict in (True,False):
            with Image.open(BytesIO(comparison_png(strict,"en"))) as im:
                self.assertEqual(json.loads(im.info["ntr_evaluation"]),ev.receipt(strict))
        run = run_for(ids["Amiodarone"])
        saved = deepcopy(run)
        self.assertAlmostEqual(ev.screen(run)["measurements"]["cardiac"]["published_ratio"],32.54216867)
        self.assertEqual(run,saved)
        self.assertFalse(ev.evidence("CC")["measurements"])
        run["report_sha256"]="0"*64
        self.assertRaises(ValueError,ev.screen,run)
        self.assertRaises(ValueError,ev.screen,run_for("CCO.[Na+]"))
        with patch.object(org,"SHA","0"*64):
            self.assertRaises(ValueError,ev.release.__wrapped__)

    def test_workbench(self):
        code = r"""
from copy import deepcopy
import os,tempfile
from streamlit.testing.v1 import AppTest
from scripts.verify_structure_prediction_ui import _app,_button
with tempfile.TemporaryDirectory() as tmp:
    os.environ.update(NORA_DATA_DIR=tmp,NTR_ACCESS_MODE="public_demo")
    app=AppTest.from_file("streamlit_app.py",default_timeout=120)
    app.session_state["nora_language"]="한국어"
    app.run()
    app.button(key="open_nme_validation").click().run()
    app.radio(key="nme_section").set_value("exposure").run()
    assert not app.exception and not app.error,[e.message for e in app.exception]
    b=app.selectbox(key="exposure_example")
    assert b.options[0]=="Amiodarone"
    b.select_index(b.options.index("Tacrolimus")).run()
    assert any("SPD" in e.value for e in app.caption)
    app.radio(key="exposure_strict").set_value(True).run()
    app.radio(key="nora_language").set_value("English").run()
    assert app.radio(key="exposure_strict").value is True
    assert any(e.label=="Case audit CSV" for e in app.get("download_button"))
    assert not app.exception and not app.error
    app=_app()
    _button(app,"Load known structure example").click().run()
    _button(app,"Run local structure prediction").click().run()
    before=deepcopy(app.session_state.qa_project.to_dict())
    next(e for e in app.checkbox if e.key and "_human_exposure_" in e.key).check().run()
    assert not app.exception and not app.error,[e.message for e in app.exception]
    assert any(e.label=="Exposure evidence JSON" for e in app.get("download_button"))
    assert app.session_state.qa_project.to_dict()==before
"""
        result=subprocess.run([sys.executable,"-c",code],cwd=Path(__file__).resolve().parents[1],
                              capture_output=True,text=True,timeout=240)
        self.assertEqual(result.returncode,0,(result.stdout+result.stderr)[-1800:])
