import csv
import json
import subprocess
import sys
import unittest
from copy import deepcopy
from io import BytesIO, StringIO
from pathlib import Path
from unittest.mock import patch

from PIL import Image
from rdkit import Chem
from nora import organ_ensemble as ens
from nora.compound_review import create_compound_project
from nora.ensemble_visuals import candidate_png, validation_png
from nora.structure_prediction_service import save_structure_prediction


def saved(s="CC(=O)Nc1ccc(O)cc1"):
    engine = ens.nam.engine
    p = engine.parse_structure(smiles=s)
    return save_structure_prediction(create_compound_project("QA"),p,engine.predict_structure(p),candidate_label="QA")


class OrganEnsemble(unittest.TestCase):
    def test_sets(self):
        self.assertEqual(ens.calibrate([(0,"s",.2),(0,"s",.7),(1,"s",.25),(1,"t",.5)]),[[.7],[.5,.75]])
        self.assertEqual(ens.quantile([.5]*8,90),1.)
        self.assertEqual(ens.quantile([.5]*9,90),.5)
        self.assertEqual(ens.quantile([],95),1.)
        for p,a,b,expected in ((.5,.5,.5,"both"),(.5,.25,.25,"empty"),(.25,.25,.25,"negative"),(.75,.25,.25,"positive")):
            r=ens.decision(p,[[a]*20,[b]*20],90,True,False)
            self.assertEqual(r["labels"],expected)
            self.assertEqual(r["deferred"],expected in ("both","empty"))
            self.assertEqual(r["review"],expected!="negative")
        self.assertTrue(ens.decision(.1,[[.25]*20]*2,90,False,False)["review"])
        self.assertEqual(ens.decision(.4,[[],[]],95,True,False)["unrestricted"],[0,1])
        self.assertRaises(ValueError,ens.calibrate,[(2,"s",.2)])
        self.assertRaises(ValueError,ens.prediction_set,float("nan"),[[],[]],90)
        self.assertRaises(ValueError,ens.quantile,[],99)

    def test_split_integrity(self):
        models=ens.release()["models"]
        with patch.object(ens.rev,"SHA","0"*64):
            self.assertRaises(ValueError,ens.release.__wrapped__)
        for k,folds in models.items():
            rows=[r for r in ens.nam.replay.records()["oof"] if r["organ"]==k]
            self.assertEqual(len(folds),6)
            for key,p in folds.items():
                f=key if key=="frozen" else int(key)
                train=[r for r in rows if ens.nam.training(r,f)]
                test=[r for r in rows if (r["original_partition"]=="test" if f=="frozen" else r["fold"]==f)]
                cal=[r for r in rows if r not in train and r not in test]
                self.assertEqual([len(train),len(cal),len(test)],[p["train_n"],p["cal_n"],p["test_n"]])
                for part,other in ((train,cal),(cal,test),(train,test)):
                    self.assertFalse({r["scaffold"] for r in part}&{r["scaffold"] for r in other})
                self.assertEqual(p["cal"]["structure_n"],len(cal))
                self.assertEqual(len(set(p["bits"])),64)

    def test_validation(self):
        for mode,pairs in (("oof",[(495,31,97,466,13),(220,6,88,215,0)]),
                           ("frozen",[(95,7,15,91,2),(44,0,22,44,0)]),
                           ("external",[(14,0,5,14,0),(20,0,16,19,0)])):
            rep=ens.report(mode)
            self.assertFalse(rep["automatic_decision"])
            for k,expected in zip(("liver","kidney"),pairs):
                m=rep["metrics"][k]
                self.assertEqual((m["n"],m["alert"]["fn"],m["alert"]["fp"],m["review"],m["miss_no_review"]),expected)
                self.assertEqual(m["paired"]["n"],m["n"])
                self.assertEqual(sum(m["sets"].values()),m["n"])
                self.assertFalse(m["improved"])
            for lang in ("ko","en"):
                with Image.open(BytesIO(validation_png(mode,language=lang))) as pic:
                    self.assertEqual(json.loads(pic.info["ntr_evaluation"]),json.loads(json.dumps(rep)))
        blind={(r["smiles"],r["organ"]):r for r in ens.assessed(method="structure")}
        self.assertEqual(len(blind),991)
        for r in ens.assessed():
            self.assertEqual(blind[r["smiles"],r["organ"]]["ensemble_score"],r["masked_score"])
        for a,b in zip((80,90),(90,95)):
            for x,y in zip(ens.assessed(level=a),ens.assessed(level=b)):
                self.assertFalse(x["covered"] and not y["covered"])

    def test_grouped(self):
        cases=ens.assessed()
        rows=ens.review_queue(cases)
        by_s={r["smiles"]:r for r in rows}
        self.assertEqual(len(by_s),555)
        self.assertEqual(sum(len(r["organs"].split("|")) for r in rows),687)
        for r in cases:
            if r["prior_review"]:
                q=by_s[r["smiles"]]
                self.assertTrue(q["tests"])
                for f in ("prior","prior_hold","prior_reasons"):
                    self.assertEqual(q[r["organ"]+"_"+f],r[f])
        data=list(csv.DictReader(StringIO(ens.export(rows).decode("utf-8-sig"))))
        self.assertEqual(len(data),555)
        self.assertNotIn("reference",data[0])
        self.assertRaises(ValueError,ens.review_queue,cases+cases)

    def test_individual(self):
        run=saved()
        before=deepcopy(run)
        s=run["structure"]["canonical_smiles"]
        for blind in (False,True):
            result=ens.screen(run,blind=blind)
            self.assertEqual(len(result["results"]),2)
            for r in result["results"]:
                self.assertEqual(r["method"],"structure" if blind else "measured")
                ref=next(x for x in ens.assessed(method=r["method"]) if x["smiles"]==s and x["organ"]==r["organ"])
                self.assertEqual(r["fold"],ref["fold"])
                for k,v in r["scores"].items():
                    self.assertEqual(v,ref[k+"_score"])
                self.assertNotIn("reference",r)
                self.assertEqual(len(r["effects"]),Chem.MolFromSmiles(s).GetNumAtoms())
                self.assertTrue(any(r["effects"]))
            for lang in ("ko","en"):
                with Image.open(BytesIO(candidate_png(s,result,lang))) as pic:
                    self.assertEqual(json.loads(pic.info["ntr_evaluation"])["results"],result["results"])
        self.assertEqual(before,run)
        run["report_sha256"]="0"*64
        self.assertRaises(ValueError,ens.screen,run)
        tac=next(r for r in ens.rev.tubule() if r["name"]=="Tacrolimus")
        t=ens.screen(saved(tac["smiles"]))
        self.assertIn("tubule_review",next(r["tests"] for r in t["results"] if r["organ"]=="kidney"))

    def test_manual(self):
        run=saved()
        rec=dict(unit="uM",protocol="AID1224870/1224874-SPD31149",confirmed=True,source="Private QA",
                 hepg2=0,structure_sha256=run["structure_sha256"])
        r=ens.screen(run,manual=rec)
        self.assertEqual({x["organ"]:x["method"] for x in r["results"]},{"liver":"measured","kidney":"structure"})
        self.assertNotIn(b"Private QA",candidate_png(run["structure"]["canonical_smiles"],r))
        self.assertRaises(ValueError,ens.screen,run,manual=rec,blind=True)
        self.assertRaises(ValueError,ens.screen,run,manual=dict(rec,confirmed=False))
        self.assertEqual(ens.screen(run,manual=dict(rec,bsep=1e-9,qualifier="="))["held"]["liver"],"bsep_outside_training")

    def test_public_app(self):
        code=r"""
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
    app.radio(key="nme_section").set_value("ensemble").run()
    assert not app.exception and not app.error,[e.message for e in app.exception]
    assert any("687건" in e.label and "555개" in e.label for e in app.expander)
    app.radio(key="ens_filter").set_value("all").run()
    assert any("선택 715건" in e.value for e in app.caption)
    app.radio(key="ens_level").set_value(95).run()
    app.selectbox(key="ens_mode").set_value("frozen").run()
    app.selectbox(key="ens_method").set_value("structure").run()
    assert any("선택 196건" in e.value for e in app.caption)
    app.selectbox(key="ens_mode").set_value("external").run()
    app.radio(key="nora_language").set_value("English").run()
    assert any(e.label=="Ensemble metrics JSON" for e in app.get("download_button"))
    app=_app()
    _button(app,"Load known structure example").click().run()
    next(e for e in app.text_area if e.label=="SMILES").input("CC(=O)Nc1ccc(O)cc1").run()
    _button(app,"Run local structure prediction").click().run()
    before=deepcopy(app.session_state.qa_project.to_dict())
    next(e for e in app.checkbox if e.label=="Ensemble, fragments and assay suggestions").check().run()
    assert not app.exception,[e.message for e in app.exception]
    assert any(e.label=="Fragment map PNG" for e in app.get("download_button"))
    next(e for e in app.checkbox if e.label=="Hide assays and use structure only").check().run()
    assert not app.exception and not app.error
    assert app.session_state.qa_project.to_dict()==before
"""
        result=subprocess.run([sys.executable,"-c",code],cwd=Path(__file__).resolve().parents[1],
                              capture_output=True,text=True,timeout=240)
        self.assertEqual(result.returncode,0,(result.stdout+result.stderr)[-1900:])
