from copy import deepcopy
from io import BytesIO
import json
from pathlib import Path
import subprocess
import sys
import unittest

import numpy as np
from PIL import Image
from nora import renal as r, renal_visuals as v
from nora.compound_review import create_compound_project
from nora.structure_prediction_service import save_structure_prediction
from scripts.build_renal import cutoff,training_inputs
from scripts.build_margin import development,split,FOLDS


def make(name):
    eng=r.m.nam.engine
    s=next(row["smiles"] for row in r.cases() if row["name"]==name)
    p=eng.parse_structure(smiles=s)
    return save_structure_prediction(create_compound_project("private-project"),p,eng.predict_structure(p),
                                     candidate_label="private-label")


class RenalTests(unittest.TestCase):
    def test_measurements_and_missingness(self):
        data=r.assays()
        self.assertEqual(len(data["profiles"]),1237)
        self.assertEqual(sum(data["audit"]["rat"]["by_row"].values()),1408)
        self.assertEqual(len(data["audit"]["oct2"]["excluded"]),36)
        self.assertEqual(data["audit"]["oct2"]["structures"],90)
        for value in data["profiles"].values():
            if "oct2" in value:
                for k in r.OCT:
                    y=value["oct2"][k]
                    if y is None:
                        self.assertIn(k,("mf20","mf200"))
                        self.assertEqual(value["oct2"]["name"],"Metformin")
                    else:
                        self.assertGreaterEqual(y[1],0)
        a={x["name"]:x for x in r.cases()}
        self.assertIsNone(a["Metformin"]["mf20"])
        self.assertEqual(a["Metformin"]["mpp20"],-17.2)
        self.assertEqual(a["Carbamazepine"]["rat"],0)
        self.assertEqual(a["Carbamazepine"]["mf20"],.2)
        self.assertIsNone(a["Fluoxetine"]["oct_cid"])
        self.assertEqual(a["Tacrolimus"]["ptc_cid"],445643)
        self.assertFalse(r.evidence("CC")["linked"])

    def test_training_excludes_held_out_groups(self):
        model,rows,_,_=development("kidney")
        x=np.stack([r.features(a["smiles"],r.evidence(a["smiles"])) for a in rows])
        for f in FOLDS:
            train,cal,test=split(rows,f,model["reference_identities"])
            fit=r.release()[str(f)]["review"]
            data,ignored=training_inputs(x,train)
            self.assertEqual(ignored,fit["ignored"])
            self.assertEqual(np.isfinite(data[train]).sum(axis=0).tolist(),fit["weights"]["counts"])
            self.assertLessEqual(fit["calibration_additions"],fit["calibration_negatives"]*.2)
            self.assertFalse(set(train)&set(cal))
            self.assertFalse(set(cal)&set(test))
        self.assertEqual(cutoff([.8,.7,.6,.9],[.1]*4),1.)
        self.assertRaises(ValueError,cutoff,[.1,np.nan],[.2,.1])
        self.assertRaises(ValueError,r.decision,.2,-1,.9)
        self.assertEqual(r.decision(.5,.01,.9),1)
        self.assertEqual(r.decision(.2,.85,.85),0)

    def test_held_and_review_decisions(self):
        for mode,n in zip(r.MODES,(301,59,31)):
            rows=r.cases(mode)
            self.assertEqual(len(rows),n)
            for a in rows:
                self.assertGreaterEqual(a["guarded"],a["baseline"])
                self.assertLessEqual(a["guarded"],a["review"])
                if a["guarded"] and not a["baseline"]:
                    self.assertTrue(a["inside"] and a["linked"] and a["contributes"] and not a["beyond"])
                if not a["linked"]:
                    self.assertFalse(a["contributes"])
            for scope in v.SCOPES:
                sub=r.report(mode,scope)
                stats=sub["metrics"]
                self.assertEqual(stats["n"],len(r.cases(mode,scope)))
                self.assertEqual(stats["review"]["new_misses"],0)
                self.assertFalse(sub["automatic_decision"] or sub["clinical_validation"])
                self.assertNotIn("auroc",stats["review"])
        o=r.report()
        self.assertEqual((o["counts"]["prior_miss"],o["counts"]["prior_miss_linked"]),(25,11))
        self.assertEqual([(o["metrics"][k]["fn"],o["metrics"][k]["fp"]) for k in r.ARMS],
                         [(49,69),(60,62),(52,57),(38,78),(40,78),(49,72)])
        self.assertRaises(ValueError,r.report,"bad")
        self.assertRaises(ValueError,r.cases,"oof","bad")

    def test_candidate_is_read_only_and_does_not_disclose_labels(self):
        for name in ("Tacrolimus","Nifedipine","Metformin","Tolbutamide"):
            run=make(name)
            before=deepcopy(run)
            data=r.screen(run)
            self.assertEqual(before,run)
            self.assertTrue(data["held"])
            self.assertFalse(data["automatic_decision"])
            self.assertIsInstance(data["fold"],int)
            for term in ("private-","smiles","reference","baseline","score","prior_miss"):
                self.assertNotIn(term,json.dumps(data))
            for lang in ("en","ko"):
                with Image.open(BytesIO(v.candidate(data,lang))) as image:
                    self.assertEqual(json.loads(image.info["ntr_evaluation"]),data)
                    image.verify()
                with Image.open(BytesIO(v.comparison("oof","all",lang))) as image:
                    self.assertEqual(json.loads(image.info["ntr_evaluation"]),r.report())
                    image.verify()
            run["structure_sha256"]="b"*64
            self.assertRaises(ValueError,r.screen,run)

    def test_renal_ui(self):
        script=r"""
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
    app.radio(key="nme_section").set_value("renal").run()
    def check():
        assert not app.error and not app.exception,[e.message for e in app.exception]
    check()
    def exports(n):
        labels=[b.label for b in app.get("download_button") if b.label.startswith(("신장 ","Renal "))]
        assert len(labels)==3 and all(label.endswith(" · "+str(n)) for label in labels),labels
    exports(301)
    app.radio(key="renal_filter").set_value("extra").run()
    check()
    app.selectbox(key="renal_scope").set_value("linked").run()
    exports(70)
    for mode in ("frozen","external"):
        app.selectbox(key="renal_mode").set_value(mode).run()
        check()
        exports(14 if mode=="frozen" else 3)
    app.selectbox(key="renal_scope").set_value("all").run()
    exports(31)
    app.selectbox(key="renal_mode").set_value("oof").run()
    exports(301)
    app.radio(key="nora_language").set_value("English").run()
    check()
    assert any(b.label=="Renal metrics JSON · 301" for b in app.get("download_button"))
    app=_app()
    _button(app,"Load known structure example").click().run()
    _button(app,"Run local structure prediction").click().run()
    before=deepcopy(app.session_state.qa_project.to_dict())
    next(e for e in app.checkbox if "_renal_" in str(e.key)).check().run()
    check()
    assert any(b.label=="Renal evidence JSON" for b in app.get("download_button"))
    assert before==app.session_state.qa_project.to_dict()
"""
        p=subprocess.run([sys.executable,"-c",script],cwd=Path(__file__).resolve().parents[1],
                         capture_output=True,text=True,timeout=205)
        self.assertEqual(p.returncode,0,p.stderr[-2200:])
