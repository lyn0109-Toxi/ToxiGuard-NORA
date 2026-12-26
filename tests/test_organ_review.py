import csv
from copy import deepcopy
from io import BytesIO, StringIO
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

from PIL import Image

from nora import organ_review as rev
from nora.review_visuals import review_png,tubule_png
from nora.compound_review import create_compound_project
from nora.structure_prediction_service import save_structure_prediction


class ReviewTests(unittest.TestCase):
    def test_rule_is_label_blind_and_preserves_alerts(self):
        stub = dict(inside=True,free_extrapolation=False,bsep_extrapolation=False)
        for a in (0.,.44,.45,.5,.55,.56,1.):
            for b in (0.,.44,.45,.5,.55,.56,1.):
                r = dict(stub,baseline_score=a,calibrated_score=b)
                expected = rev.policy(r)
                self.assertEqual(expected,rev.policy(dict(r,name="QA",reference=1)))
                self.assertEqual(expected["flag"],int(max(a,b)>=.5))
                self.assertEqual(expected["hold"],(a>=.5)!=(b>=.5) or .45<=a<=.55 or .45<=b<=.55)
                for update in (dict(inside=False),dict(free_extrapolation=True),dict(bsep_extrapolation=True)):
                    self.assertTrue(rev.policy(dict(r,**update))["hold"])
        for bad in (True,None,.0-1,1.01,float("nan"),float("inf")):
            self.assertRaises(ValueError,rev.policy,dict(stub,baseline_score=bad,calibrated_score=.2))

    def test_external_identity_and_exclusions(self):
        with patch.object(rev.oc,"SHA","0"*64):
            self.assertRaises(ValueError,rev.release.__wrapped__)
        self.assertEqual(len(rev.challenge()),31)
        self.assertEqual(len({r["cid"] for r in rev.challenge()}),31)
        audit = list(csv.DictReader(StringIO(rev.renal_audit().decode("utf-8-sig"))))
        self.assertEqual([int(r["row"]) for r in audit],list(range(2,567)))
        self.assertEqual(sum(r["status"]=="matched" for r in audit),20)
        self.assertEqual(sum(r["status"]=="identity_mismatch" for r in audit),23)
        self.assertEqual(audit[185-2]["status"],"identity_mismatch")
        for r in rev.challenge():
            self.assertFalse(rev.oc.nam.external.overlap(rev.oc.nam.external.identity(r["smiles"])))
            engine = rev.oc.nam.engine
            prediction = engine.predict_structure(engine.parse_structure(smiles=r["smiles"]))
            row = next(x for x in prediction["endpoints"] if x["key"]=="kidney")
            self.assertAlmostEqual(row["score"],r["baseline_score"],places=10)
        m = rev.report("external")["metrics"]["kidney"]
        self.assertEqual((m["n"],m["positive"],m["inside"]),(20,2,5))
        self.assertAlmostEqual(m["flag"]["sensitivity_exact_ci"][0],.15811,places=4)

    def test_matched_counts_and_graphics(self):
        tables = {"oof":[(495,29,106,17,119,348,485,3),(220,46,39,30,60,180,202,5)],
                  "frozen":[(95,7,26,0,27,73,94,0),(44,6,12,4,15,41,42,1)],
                  "external":[(14,0,5,0,8,12,14,0),(20,0,8,0,8,16,19,0)]}
        for mode,pairs in tables.items():
            for k,values in zip(rev.oc.ORGANS,pairs):
                m = rev.report(mode)["metrics"][k]
                a,b = m["calibrated"],m["flag"]
                self.assertEqual((m["n"],a["fn"],a["fp"],b["fn"],b["fp"],m["held"],
                                  m["workload"],m["unflagged_misses"]),values)
                self.assertEqual(m["held_misses"]+m["unflagged_misses"],b["fn"])
                self.assertEqual(sum(b[f] for f in ("fp","fn","tp","tn")),m["n"])
                self.assertNotIn("auroc",b)
            for scope in (True,False):
                report = rev.report(mode,scope)
                self.assertFalse(report["automatic_decision"])
                for lang in ("ko","en"):
                    with Image.open(BytesIO(review_png(mode,scope,lang))) as pic:
                        self.assertEqual(json.loads(pic.info["ntr_evaluation"]),report)
            for r in rev.cases(mode):
                if not r["matched"]:
                    self.assertIsNone(r["flag"])
                    self.assertEqual(r["state"],"unavailable")
                    continue
                self.assertGreaterEqual(r["flag"],r["baseline"])
                self.assertGreaterEqual(r["flag"],r["calibrated"])
        self.assertRaises(ValueError,rev.cases,"bad")

    def test_tubule_models_and_replay(self):
        report = rev.panel_report()
        self.assertEqual(report["assay_pairs"],42)
        self.assertEqual(report["metrics"]["n"],25)
        self.assertEqual(len(set(r["scaffold"] for r in rev.tubule())),21)
        self.assertFalse(report["independent_validation"])
        for k,pair in zip(rev.PANELS,[(4,8),(4,4),(5,3),(5,5)]):
            m = report["metrics"][k]
            self.assertEqual((m["fn"],m["fp"]),pair)
        for lang in ("ko","en"):
            with Image.open(BytesIO(tubule_png(lang))) as pic:
                self.assertEqual(json.loads(pic.info["ntr_evaluation"]),report)
        for r in rev.tubule():
            self.assertEqual(r["train_n"],sum(s["scaffold"]!=r["scaffold"] for s in rev.tubule()))
            self.assertEqual(rev.for_structure(r["smiles"])["cas"],r["cas"])
        self.assertTrue(any(r["name"]=="Tacrolimus" for r in rev.tubule()))

    def test_saved_structure_read_only(self):
        engine = rev.oc.nam.engine
        p = engine.parse_structure(smiles="CC(=O)Nc1ccc(O)cc1")
        run = save_structure_prediction(create_compound_project("QA"),p,engine.predict_structure(p),candidate_label="QA")
        before = deepcopy(run)
        result = rev.screen(run)
        self.assertEqual(len(result["results"]),2)
        for r in result["results"]:
            held = next(x for x in rev.selected("oof") if x["name"]=="Acetaminophen" and x["organ"]==r["organ"])
            self.assertEqual(r["flag"],held["flag"])
            self.assertEqual(r["hold"],held["hold"])
            self.assertNotIn("reference",r)
        self.assertEqual(before,run)
        run["report_sha256"] = "0"*64
        self.assertRaises(ValueError,rev.screen,run)

    def test_public_app(self):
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
    app.radio(key="nme_section").set_value("review").run()
    assert not app.exception and not app.error,[e.message for e in app.exception]
    assert any("선택한 사례 28건" in e.value for e in app.caption)
    app.radio(key="review_filter").set_value("silent").run()
    assert any("선택한 사례 8건" in e.value for e in app.caption)
    app.radio(key="review_mode").set_value("frozen").run()
    app.radio(key="review_filter").set_value("kept").run()
    assert any("선택한 사례 9건" in e.value for e in app.caption)
    app.checkbox(key="review_inside").check().run()
    app.radio(key="review_mode").set_value("external").run()
    assert any("신장 문헌 565건" in e.value for e in app.warning)
    assert any("선택한 신장 양성 1건" in e.value for e in app.caption)
    app.radio(key="nora_language").set_value("English").run()
    assert any(e.label=="Renal screening CSV (565)" for e in app.get("download_button"))
    app.radio(key="review_mode").set_value("tubule").run()
    assert not app.error and not app.exception
    assert any("Of 42 substances" in e.value for e in app.caption)
    app=_app()
    _button(app,"Load known structure example").click().run()
    next(e for e in app.text_area if e.label=="SMILES").input("CC(=O)Nc1ccc(O)cc1").run()
    _button(app,"Run local structure prediction").click().run()
    before=deepcopy(app.session_state.qa_project.to_dict())
    next(e for e in app.checkbox if e.label=="Compare liver and kidney scores").check().run()
    assert not app.exception,[e.message for e in app.exception]
    assert any("Proximal tubule measurements" in e.label for e in app.expander)
    assert any("Models disagree" in e.value for e in app.warning)
    assert app.session_state.qa_project.to_dict()==before
"""
        result = subprocess.run([sys.executable,"-c",code],cwd=Path(__file__).resolve().parents[1],
                                capture_output=True,text=True,timeout=240)
        self.assertEqual(result.returncode,0,(result.stdout+result.stderr)[-1900:])
