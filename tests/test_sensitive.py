from copy import deepcopy
from hashlib import sha256
import csv
from io import BytesIO, StringIO
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image

from nora import sensitive as sc
from nora.compound_review import create_compound_project
from nora.sensitive_visuals import comparison_png, candidate_png
from nora.structure_prediction_service import save_structure_prediction
from scripts.build_sensitive import threshold, specificity_cut


def saved(name, s=None):
    eng = sc.nam.engine
    if not s:
        s = next(r["smiles"] for r in sc.nam.replay.records()["oof"] if r["name"].lower()==name.lower())
    p = eng.parse_structure(smiles=s)
    return save_structure_prediction(create_compound_project("private-project"),p,eng.predict_structure(p),
                                     candidate_label="private-candidate")


class SensitiveTests(unittest.TestCase):
    def test_selection(self):
        self.assertRaises(ValueError, threshold, [1], [.4], 95)
        self.assertRaises(ValueError, threshold, [0,1], [.3,np.nan], 95)
        self.assertRaises(ValueError, sc.assessed, "frozen", 94)
        m = threshold([1,1,0,0], [.2,.7,.25,.11], 95)
        self.assertEqual((m["cutoff"],m["cost"]),(.2,1))
        q = specificity_cut([0,0,0,0,0,1],[.8,.8,.6,.5,.4,.81])
        self.assertEqual(q["fp"],0)
        models = sc.release()[0]
        for group in models.values():
            for model in group.values():
                for t,c in model["calibration"].items():
                    self.assertGreaterEqual(c["sensitivity"],int(t)/100)
                    self.assertEqual(c["cost"],5*c["fn"]+c["fp"])
                self.assertLessEqual(5*model["specificity"]["fp"],model["specificity"]["negative"])

    def test_separation(self):
        for k in sc.nam.ORGANS:
            refs = [r for r in sc.nam.replay.records()["oof"] if r["organ"]==k]
            for fold in (1,2,3,4,5,"frozen"):
                train = [r for r in refs if sc.nam.training(r,fold)]
                test = [r for r in refs if (r["fold"]==fold if fold!="frozen" else r["original_partition"]=="test")]
                selectors = {r["smiles"] for r in train+test}
                cal = [r for r in refs if r["smiles"] not in selectors]
                model = sc.release()[0][k][str(fold)]
                self.assertEqual(len(train), model["train"])
                self.assertEqual(len(cal), model["calibration"]["95"]["n"])
                for key in ("family","scaffold","smiles"):
                    groups = [{r[key] for r in rows} for rows in (train,cal,test)]
                    self.assertEqual(sum(map(len,groups)),len(set.union(*groups)))
                x = np.stack([sc.features(r["smiles"],k) for r in train])
                np.testing.assert_allclose(model["mean"],np.nansum(x,axis=0)/np.maximum(np.isfinite(x).sum(axis=0),1))

    def test_patient_independent_errors(self):
        rep = sc.report()
        self.assertEqual((rep["n"],rep["structures"]),(1774,1044))
        for k,expected in zip(sc.nam.ORGANS,[(43,3,176,227),(22,1,185,218),(49,4,69,127)]):
            m = rep["metrics"][k]
            a,b = m["baseline"],m["candidate"]
            self.assertEqual((a["fn"],b["fn"],a["fp"],b["fp"]),expected)
            self.assertEqual(b["fn"],a["fn"]-b["recovered"]+b["new_misses"])
            self.assertFalse(b["improved"])
            self.assertEqual(m["retained"]["new_misses"],0)
            self.assertNotIn("auroc",m["retained"])
            self.assertGreater(m["deferred"],0)
        self.assertEqual(sc.report("frozen")["metrics"]["kidney"]["candidate"]["fn"],9)
        for r in sc.assessed():
            self.assertTrue(r["retained"] >= r["baseline"])
            if not r["inside"] or r["candidate"]!=r["baseline"]:
                self.assertTrue(r["deferred"])

    def test_patch_sample(self):
        _, selected, flow, _ = sc.release()
        self.assertEqual(flow,{"included":3348,"overlap":427,"multicomponent":176,"family_unresolved":49})
        self.assertEqual(len({r["smiles"] for r in selected}),3348)
        keys = [sha256(("NTR32:"+r["sid"]).encode()).digest() for r in selected]
        self.assertEqual(keys,sorted(keys))
        blocked = sc.nam.external.known()[2] | {r["scaffold"] for r in sc.g.release()[2].values()}
        self.assertFalse(blocked.intersection(r["scaffold"] for r in selected))
        rows = sc.assessed("patch")
        self.assertEqual(len(rows),3348)
        exported = csv.DictReader(StringIO(sc.nam.export(rows).decode("utf-8-sig")))
        for r in exported:
            self.assertEqual(-float(r["raw_10um"]),float(r["inhibition_10um"]))
            self.assertTrue(np.isfinite(float(r["raw_1um"])))
        for r in rows:
            self.assertEqual(r["reference"],int(float(r["raw_10um"]) < -50))
            self.assertNotIn("retained",r)
        self.assertEqual(sum(r["reference"] for r in rows),164)
        self.assertEqual(sc.report("patch")["metrics"]["herg"]["candidate"]["fp"],2933)
        self.assertEqual(len(sc.assessed("bounded")),1540)
        with Image.open(BytesIO(comparison_png("patch",90,"en"))) as pic:
            self.assertEqual(json.loads(pic.info["ntr_evaluation"]),sc.report("patch",90))

    def test_read_only(self):
        run = saved("Ibuprofen")
        before = deepcopy(run)
        with patch("requests.sessions.Session.request",side_effect=AssertionError("No network")):
            result = sc.screen(run)
        self.assertEqual(run,before)
        self.assertNotIn("private-",json.dumps(result))
        self.assertNotIn("smiles",json.dumps(result))
        self.assertFalse(result["automatic_decision"])
        self.assertEqual(len(result["plan"]),4)
        liver = next(r["clinical"] for r in result["plan"] if r["organ"]=="liver")
        replay = next(r for r in sc.assessed() if r["organ"]=="liver" and r["smiles"]==run["structure"]["canonical_smiles"])
        for field in ("fold","baseline_score","weighted_score","cutoff","deferred"):
            self.assertAlmostEqual(liver[field],replay[field])
        with Image.open(BytesIO(candidate_png(result))) as pic:
            self.assertEqual(json.loads(pic.info["ntr_evaluation"]),result)
        run["report_sha256"] = "0"*64
        self.assertRaises(ValueError,sc.screen,run)
        self.assertRaises(ValueError,sc.screen,saved("salt","CC(=O)[O-].[Na+]"))
        plan = sc.screen(saved("Digoxin"))["plan"]
        self.assertEqual(plan[0]["reason"],"discordant")
        self.assertNotIn("weighted_score",plan[0]["clinical"])
        self.assertIsNone(next(r for r in plan if r["organ"]=="neural")["clinical"])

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
    app.radio(key="nme_section").set_value("sensitive").run()
    def check():
        assert not app.error and not app.exception,[e.message for e in app.exception]
    check()
    app.radio(key="sc_target").set_value(98).run()
    for m in ("frozen","patch","bounded","oof"):
        app.selectbox(key="sc_mode").set_value(m).run()
        check()
    app.radio(key="nora_language").set_value("English").run()
    check()
    assert any(e.label=="Study metrics JSON" for e in app.get("download_button"))
    app=_app()
    _button(app,"Load known structure example").click().run()
    _button(app,"Run local structure prediction").click().run()
    before=deepcopy(app.session_state.qa_project.to_dict())
    next(e for e in app.checkbox if e.label=="Prioritize NAM evidence").check().run()
    check()
    assert any(e.label=="Priority PNG" for e in app.get("download_button"))
    assert app.session_state.qa_project.to_dict()==before
"""
        r = subprocess.run([sys.executable,"-c",code],cwd=Path(__file__).resolve().parents[1],
                           capture_output=True,text=True,timeout=260)
        self.assertEqual(r.returncode,0,(r.stdout+r.stderr)[-1700:])
