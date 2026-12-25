from copy import deepcopy
import csv
from io import BytesIO, StringIO
import json
from pathlib import Path
import subprocess
import sys
import unittest

import numpy as np
from PIL import Image

from nora import nam_fusion as f
from nora.nam_visuals import comparison_png, candidate_png
from nora.compound_review import create_compound_project
from nora.structure_prediction_service import save_structure_prediction
from scripts.build_nam_fusion import collapse, cutoff, fit


def run_for(smiles):
    p=create_compound_project("QA")
    a=f.engine.parse_structure(smiles=smiles)
    return save_structure_prediction(p,a,f.engine.predict_structure(a),candidate_label="QA")


class FusionTests(unittest.TestCase):
    def test_measurement_safety_and_training_only_means(self):
        self.assertEqual(collapse(["01??????????","00?????????0"]),("0??????????0",1))
        for x in ("","0"*11,"x"*12,"0"*13):
            self.assertRaises(ValueError,f.measurement,x)
        for x in (float("inf"),float("nan"),-1,0,True):
            self.assertRaises(ValueError,f.measurement,ic10=x)
        m=f.measurement(ic10=100.)
        self.assertEqual(f.values(m,"liver")[-1],-2.)
        self.assertTrue(np.isnan(f.values(m,"cardiac")).all())
        self.assertIsNone(f.score(.6,m,"kidney",{}))
        self.assertFalse(f.eligible(f.measurement("0000000?????"),"liver"))
        a=np.array([[1.,np.nan],[np.nan,np.nan],[0.,np.nan],[0.,np.nan]])
        params=fit(np.ones((4,4)),a,np.array([0,0,1,1]))
        self.assertEqual(params["mean"],[1/3,0])
        self.assertEqual(params["beta"][1],0.)
        self.assertEqual(f.centered(a,params["mean"])[1].tolist(),[0.,0.])
        y=np.array([0,1,0,1])
        old=np.array([.61,.75,.7,.81])
        self.assertEqual(cutoff(y,old,old),.75)
        self.assertEqual(cutoff(y[:1],old[:1],old[:1]),.5)

    def test_release_and_split_boundaries(self):
        meta,profiles=f.release()
        self.assertEqual(len(profiles),7554)
        self.assertEqual(meta["audit"]["conflict_cells"],6)
        self.assertEqual(meta["audit"]["ic10_linked"],142)
        for k in f.ORGANS:
            rows=[r for r in f.replay.records()["oof"] if r["organ"]==k]
            for fold in (1,2,3,4,5,"frozen"):
                params=meta["models"][k][str(fold)]
                train=[r for r in rows if f.training(r,fold)]
                other=[r for r in rows if not f.training(r,fold)]
                for field in ("smiles","scaffold","family"):
                    self.assertFalse({r[field] for r in train}&{r[field] for r in other})
                obs=[profiles[r["smiles"]] for r in train if f.eligible(profiles.get(r["smiles"],f.measurement()),k)]
                a=np.stack([f.values(m,k) for m in obs])
                self.assertEqual(params["train_n"],len(a))
                self.assertEqual(params["observed"],np.isfinite(a).sum(0).tolist())
                self.assertTrue(np.allclose(np.nanmean(a,axis=0),params["mean"]))
                self.assertTrue(0<=params["cut"]<=1)
        self.assertFalse({r["scaffold"] for r in f.cases()}&{r["scaffold"] for r in f.cases("external")})

    def test_paired_counts_controls_and_chart(self):
        rows=f.cases()
        self.assertEqual(len(rows),1774)
        self.assertEqual(len({r["smiles"] for r in rows if r["matched"]}),562)
        self.assertEqual(len(f.selected(rows,"expanded")),182)
        for r in f.selected(rows,"expanded"):
            self.assertFalse(r["inside"])
            self.assertGreaterEqual(r["neighbors"],3)
            self.assertGreaterEqual(r["measured"],10)
        for mode,n,errors in (("oof",987,[(199,67),(184,89),(195,69),(190,79)]),
                              ("frozen",205,[(50,8),(43,20),(50,11),(47,23)]),
                              ("external",11,[(5,0)]*4)):
            stats=f.metrics(mode)
            self.assertEqual(sum(x["n"] for x in stats.values()),n)
            self.assertEqual([tuple(sum(x[a][field] for x in stats.values()) for field in ("fp","fn"))
                              for a in f.ARMS],errors)
            for s in stats.values():
                self.assertEqual(s["baseline"]["auroc"],s["control"]["auroc"])
                self.assertEqual(s["fusion_half"]["auroc"],s["fusion"]["auroc"])
            with Image.open(BytesIO(comparison_png(mode))) as pic:
                self.assertEqual(json.loads(pic.info["ntr_evaluation"])["metrics"],stats)
        for r in rows:
            if not r["matched"]:
                self.assertNotIn("fusion",r)
        csv_rows=list(csv.DictReader(StringIO(f.export(rows).decode("utf-8-sig"))))
        self.assertEqual(len(csv_rows),1774)
        self.assertEqual(sum(bool(r["fusion_score"]) for r in csv_rows),987)

    def test_held_scores_and_input_isolation(self):
        r=next(r for r in f.cases() if r["ic10"] and r["measured"]>=8)
        run=run_for(r["smiles"])
        before=deepcopy(run)
        data=f.screen(run)
        paired=next(p for p in data["results"] if p["organ"]==r["organ"])
        self.assertEqual(paired["fold"],r["fold"])
        self.assertEqual(paired["fusion_score"],r["fusion_score"])
        manual=dict(panel=f.EMPTY,source="Private QA",ic10=12.,confirmed=True)
        result=f.screen(run,manual=manual)
        self.assertEqual([x["organ"] for x in result["results"]],["liver"])
        self.assertNotIn(b"Private QA",candidate_png(result,"en"))
        for wrong in (dict(source=" "),dict(confirmed=False),dict(ic10=float("nan"))):
            self.assertRaises(ValueError,f.screen,run,manual=dict(manual,**wrong))
        self.assertEqual(run,before)
        run["report"]["models_manifest_sha256"]="0"*64
        self.assertRaises(ValueError,f.screen,run)
        self.assertRaises(ValueError,f.screen,run_for("CCO.[Na+]"))

    def test_live_views(self):
        code=r'''
from copy import deepcopy
import tempfile, os
from streamlit.testing.v1 import AppTest
from scripts.verify_structure_prediction_ui import _app,_button
with tempfile.TemporaryDirectory() as tmp:
    os.environ.update(NORA_DATA_DIR=tmp,NTR_ACCESS_MODE="public_demo")
    app=AppTest.from_file("streamlit_app.py",default_timeout=120)
    app.session_state["nora_language"]="한국어"
    app.run()
    app.button(key="open_nme_validation").click().run()
    app.radio(key="nme_section").set_value("fusion").run()
    assert not app.exception,[e.message for e in app.exception]
    assert any("987" in x.value for x in app.caption)
    app.radio(key="nme_nam_arm").set_value("fusion").run()
    app.radio(key="nme_nam_scope").set_value("expanded").run()
    app.radio(key="nme_nam_mode").set_value("external").run()
    app.radio(key="nme_nam_mode").set_value("frozen").run()
    app.radio(key="nora_language").set_value("English").run()
    assert not app.exception and not app.error
    assert any(x.label=="Metrics JSON" for x in app.get("download_button"))
    app=_app()
    _button(app,"Load known structure example").click().run()
    _button(app,"Run local structure prediction").click().run()
    before=deepcopy(app.session_state.qa_project.to_dict())
    def field(items,suffix):
        return next(x for x in items if x.key and "_nam_" in x.key and x.key.endswith(suffix))
    field(app.checkbox,"_enable").check().run()
    field(app.checkbox,"_manual").check().run()
    assert not app.exception,[e.message for e in app.exception]
    field(app.text_input,"_panel").input("00010000????")
    field(app.text_input,"_source").input("Software QA only")
    field(app.checkbox,"_confirm").check().run()
    assert any(x.label=="Fusion JSON" for x in app.get("download_button"))
    field(app.text_input,"_panel").input("????????????").run()
    assert not any(x.label=="Fusion JSON" for x in app.get("download_button"))
    assert not app.exception and not app.error
    assert app.session_state.qa_project.to_dict()==before
'''
        res=subprocess.run([sys.executable,"-c",code],cwd=Path(__file__).resolve().parents[1],
                           capture_output=True,text=True,timeout=240)
        self.assertEqual(res.returncode,0,(res.stdout+res.stderr)[-2000:])
