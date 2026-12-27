from copy import deepcopy
import csv
from io import BytesIO,StringIO
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image

from nora import graph_nams as g, graph_network as net
from nora.compound_review import create_compound_project
from nora.graph_visuals import candidate_png, comparison_png
from nora.structure_prediction_service import save_structure_prediction
from scripts.build_graph_nams import init, objective
from scripts.prepare_graph_nams import call


def saved(name):
    eng = g.nam.engine
    s = next(r["smiles"] for r in g.nam.replay.records()["oof"] if r["name"].lower()==name.lower())
    p = eng.parse_structure(smiles=s)
    return save_structure_prediction(create_compound_project("QA"),p,eng.predict_structure(p),candidate_label="QA")


class GraphTests(unittest.TestCase):
    def test_readout_rules(self):
        def data(out,**fields):
            return dict(PUBCHEM_ACTIVITY_OUTCOME=out,**fields)
        self.assertEqual(call(376,data("Active",**{"Hit/Miss":"hit","Opener/Closer":"closer"})),1)
        self.assertIsNone(call(376,data("Active",**{"Hit/Miss":"hit","Opener/Closer":"opener"})))
        self.assertIsNone(call(433,data("Inactive",**{"Activity Direction":"decreasing"})))
        self.assertEqual(call(1224879,data("Active",Phenotype="Activator")),1)
        self.assertIsNone(call(1347398,data("Active",Phenotype="Activator")))
        self.assertIsNone(call(1347398,data("Inconclusive",Phenotype="Inhibitor")))
        self.assertIsNone(call(1224871,data("Active",Phenotype1="Activator",Phenotype2="Inactive")))
        self.assertIsNone(g.source({},"liver")["call"])

    def test_gradient_and_batch_isolation(self):
        batch = net.graphs(["CCO","C1CC1","C"])
        params = init(batch,2)
        obs = np.array([[.2,-.8],[0.,.2],[.1,.9]])
        y = np.array([[1.,0.],[0.,1.],[1.,1.]])
        w = np.array([[1.,1.],[1.,0.],[1.,1.]])/5
        loss,grad = objective(batch,params,y,w,obs)
        altered = y.copy()
        altered[1,1] = 0
        self.assertEqual(loss,objective(batch,params,altered,w,obs)[0])
        for i,x in enumerate(params):
            idx = np.unravel_index(np.abs(grad[i]).argmax(),x.shape)
            old = x[idx]
            x[idx] = old+1e-6
            plus = objective(batch,params,y,w,obs)[0]
            x[idx] = old-1e-6
            minus = objective(batch,params,y,w,obs)[0]
            x[idx] = old
            self.assertAlmostEqual(grad[i][idx],(plus-minus)/2e-6,places=6)
        np.testing.assert_allclose(net.predict(batch,params)[0],net.predict(net.graphs(["OCC"]),params)[0],atol=1e-12)
        self.assertRaises(ValueError,net.graphs,["CC.O"])
        self.assertRaises(ValueError,net.predict,batch,params,np.ones((3,1)))

    def test_release_and_scaffolds(self):
        _,meta,profiles = g.release()
        self.assertEqual(len(profiles),8561)
        self.assertEqual(sum(r["input"] for r in meta["audit"].values()),48825)
        self.assertEqual(sum(bool(r[a]) for a in g.URLS for r in profiles.values()),29382)
        train,other = set(),set()
        for r in profiles.values():
            if r["split"]=="train":
                self.assertFalse(any(r[a] for a in ("433","427","376")))
                train.add(r["scaffold"])
            else:
                other.add(r["scaffold"])
        self.assertFalse(train & other)
        with patch.object(g,"SHA","0"*64):
            self.assertRaises(ValueError,g.release.__wrapped__)
        self.assertRaises(ValueError,g.assessed,"wrong")

    def test_assay_metrics(self):
        for mode,n,unique in (("alternate",8467,6266),("unseen",2318,1936),("primary",15667,5338)):
            rep = g.report(mode)
            self.assertFalse(rep["clinical_validation"])
            self.assertFalse(rep["automatic_decision"])
            self.assertEqual((rep["n"],rep["structures"]),(n,unique))
            self.assertEqual(rep["nam_training_structures"],1581)
            rows = g.assessed(mode)
            self.assertEqual(len({(r["smiles"],r["organ"]) for r in rows}),n)
            for r in rows:
                self.assertNotEqual(r["split"],"train")
                self.assertEqual(r["ensemble_score"],(r["baseline_score"]+r["graph_score"])/2)
                if mode=="unseen":
                    self.assertFalse(r["fda_scaffold"])
            for k,m in rep["metrics"].items():
                sel = [r for r in rows if r["organ"]==k]
                self.assertEqual(m["ensemble"]["fn"],sum(r["reference"] and not r["ensemble"] for r in sel))
                self.assertEqual(m["ensemble"]["fp"],sum(not r["reference"] and r["ensemble"] for r in sel))
        alt = g.report()["metrics"]
        for k,expected in zip(g.TASKS,[(1166,27,23,87),(1131,49,41,115),(1661,160,87,220),(4509,137,88,82)]):
            m=alt[k]
            self.assertEqual((m["n"],m["positive"],m["ensemble"]["fn"],m["ensemble"]["fp"]),expected)

    def test_human_labels_separate(self):
        rows = g.assessed("fda")
        self.assertEqual(len(rows),1774)
        self.assertEqual(len(g.assessed("matched")),719)
        self.assertEqual(set(r["organ"] for r in rows),set(g.TASKS[:3]))
        self.assertTrue(all(r["nam_call"] is not None for r in g.assessed("matched")))
        for k,m in g.report("fda")["metrics"].items():
            self.assertLess(m["ensemble"]["fp"],m["baseline"]["fp"])
            self.assertGreater(m["ensemble"]["fn"],m["baseline"]["fn"])
            self.assertFalse(m["ensemble"]["improved"])
        self.assertEqual(len(list(csv.DictReader(StringIO(g.nam.export(rows).decode("utf-8-sig"))))),1774)

    def test_maps_and_provenance(self):
        for language in ("ko","en"):
            with Image.open(BytesIO(comparison_png("alternate","graph",language))) as pic:
                self.assertEqual(json.loads(pic.info["ntr_evaluation"])["report"],g.report())
        self.assertRaises(ValueError,comparison_png,"primary","fused")
        run = saved("Fluoxetine")
        old = deepcopy(run)
        result = g.screen(run)
        s = run["structure"]["canonical_smiles"]
        self.assertFalse(result["training_scaffold"])
        for r in result["results"]:
            self.assertNotIn("reference",r)
            j=g.TASKS.index(r["organ"])
            np.testing.assert_allclose(list(r["scores"].values()),g._holdout()[s][j],atol=1e-12)
        kid = result["results"][1]
        self.assertTrue(kid["prediction_conflict"] and kid["deferred"])
        self.assertEqual(kid["primary"]["call"],1)
        self.assertIsNone(kid["alternate"]["call"])
        with Image.open(BytesIO(candidate_png(result))) as pic:
            self.assertEqual(json.loads(pic.info["ntr_evaluation"]),result)
        self.assertEqual(run,old)
        run["report_sha256"]="0"*64
        self.assertRaises(ValueError,g.screen,run)
        r = g.screen(saved("Tacrolimus"))
        self.assertTrue(r["training_scaffold"])
        self.assertTrue(all(not x["scores"] and x["deferred"] for x in r["results"]))
        self.assertEqual(r["results"][2]["primary"]["call"],0)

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
    app.radio(key="nme_section").set_value("graph").run()
    def check():
        assert not app.error and not app.exception,[e.message for e in app.exception]
    check()
    app.selectbox(key="gn_area").set_value("neural").run()
    app.selectbox(key="gn_filter").set_value("discordant").run()
    assert any("선택한 사례 25건" in e.value for e in app.caption)
    app.selectbox(key="gn_mode").set_value("fda").run()
    check()
    app.radio(key="gn_arm").set_value("fused").run()
    app.selectbox(key="gn_mode").set_value("primary").run()
    check()
    app.selectbox(key="gn_mode").set_value("unseen").run()
    app.radio(key="nora_language").set_value("English").run()
    check()
    assert any(e.label=="Study metrics JSON" for e in app.get("download_button"))
    app=_app()
    _button(app,"Load known structure example").click().run()
    next(e for e in app.text_area if e.label=="SMILES").input("CC(=O)Nc1ccc(O)cc1").run()
    _button(app,"Run local structure prediction").click().run()
    before=deepcopy(app.session_state.qa_project.to_dict())
    next(e for e in app.checkbox if e.label=="Graph model and eight public assays").check().run()
    check()
    assert any(e.label=="Assay panel PNG" for e in app.get("download_button"))
    assert app.session_state.qa_project.to_dict()==before
"""
        result = subprocess.run([sys.executable,"-c",code],cwd=Path(__file__).resolve().parents[1],
                                capture_output=True,text=True,timeout=240)
        self.assertEqual(result.returncode,0,(result.stdout+result.stderr)[-1900:])
