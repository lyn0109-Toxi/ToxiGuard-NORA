import csv
from copy import deepcopy
from io import BytesIO,StringIO
import json
from pathlib import Path
import subprocess
import sys
import unittest

from PIL import Image
from nora import organ_nams as org
from nora.organ_visuals import validation_png,screen_png
from nora.compound_review import create_compound_project
from nora.structure_prediction_service import save_structure_prediction


def run_for(smiles):
    p=create_compound_project("QA")
    a=org.nam.engine.parse_structure(smiles=smiles)
    return save_structure_prediction(p,a,org.nam.engine.predict_structure(a),candidate_label="QA")


def manual(key,values):
    return dict(key=key,values=values,source="QA",confirmed=True)


class OrganStudyTests(unittest.TestCase):
    def test_identity_exclusion_and_scaffold_isolation(self):
        for k,total,scored,unseen in (("cardiac",28,28,5),("kidney",44,26,12)):
            data=org.study(k)
            rows=org.specific(k)
            self.assertEqual(len(rows),scored)
            self.assertEqual(len(data["rows"]),total)
            self.assertEqual(len({r["family"] for r in rows}),scored)
            self.assertEqual(len(org.specific(k,True)),unseen)
            self.assertEqual(len(list(csv.DictReader(StringIO(org.export(k,False,True).decode("utf-8-sig"))))),total)
            for r in rows:
                self.assertEqual(org.nam.external.identity(r["smiles"])[1:],(r["family"],r["scaffold"]))
                train=[s for s in rows if s["scaffold"]!=r["scaffold"]]
                self.assertNotIn(r["family"],{s["family"] for s in train})
                par=data["models"]["by_scaffold"][r["scaffold"]]
                self.assertEqual(par["n"],len(train))
                self.assertEqual(par["positive"],sum(s["reference"] for s in train))
                self.assertAlmostEqual(par["mean"][-1],sum(s["assay"][-1] for s in train)/len(train))
                if k=="cardiac":
                    self.assertEqual(r["event_a"]+r["event_other"]+r["event_none"],15)
                    self.assertEqual(r["assay"],[(15-r["event_none"])/15])
            novel=org.specific(k,True)
            self.assertFalse({r["scaffold"] for r in novel}&
                             {r["scaffold"] for r in org.nam.replay.records()["oof"] if r["organ"]==k})
            self.assertEqual(data["models"]["known_only"]["n"],scored-unseen)

    def test_paired_replay(self):
        for hold,records in [(False,[(28,7,8,2,5),(26,8,5,4,5),(373,77,10,76,10)]),
                             (True,[(5,0,0,0,1),(12,3,5,3,5),(82,21,0,20,0)])]:
            result=org.receipt(hold)
            for key,(n,fp,fn,newfp,newfn) in zip(("cardiac","kidney","herg"),records):
                m=result["metrics"][key]
                self.assertEqual((m["n"],m["baseline"]["fp"],m["baseline"]["fn"],
                                  m["combined"]["fp"],m["combined"]["fn"]),(n,fp,fn,newfp,newfn))
            for lang in ("ko","en"):
                chart=Image.open(BytesIO(validation_png(hold,lang)))
                self.assertEqual(json.loads(chart.info["ntr_evaluation"]),result)
        self.assertIsNone(org.statistics("cardiac",True)["combined"]["specificity"])
        self.assertIsNone(org.statistics("cardiac",True)["combined"]["auroc"])
        self.assertEqual(len(org.release()[1]),3818)
        self.assertEqual(org.statistics("herg")["assay_fills_gap"],81)
        self.assertEqual(org.release()[0]["audit"]["conflicts"],13)

    def test_per_structure_and_manual_replay(self):
        for k,name in (("cardiac","Dofetilide"),("kidney","Acetaminophen"),("kidney","Tacrolimus")):
            r=next(r for r in org.specific(k) if r["name"]==name)
            run=run_for(r["smiles"])
            before=deepcopy(run)
            result=org.screen(run)
            self.assertTrue(result["results"][k]["held_scaffold"])
            self.assertEqual(result["results"][k]["combined_score"],r["combined_score"])
            if name=="Acetaminophen":
                channel=next(row for row in org.channel() if row["smiles"]==r["smiles"])
                self.assertEqual(channel["combined_score"],result["results"]["herg"]["combined_score"])
                other=org.screen(run,manual("herg",[1]))
                self.assertEqual(list(other["results"]),["herg"])
                self.assertEqual(other["results"]["herg"]["sids"],"")
                self.assertFalse(org.screen(run,manual(k,[999.,0.,0.]))["results"])
                self.assertNotIn(b"measurement_source",screen_png(other))
            self.assertEqual(run,before)
        run["report_sha256"]="0"*64
        self.assertRaises(ValueError,org.screen,run)
        self.assertRaises(ValueError,org.screen,run_for("CCO.[Na+]"))

    def test_input_checks(self):
        for kind,values in [("cardiac",[16]),("cardiac",[False]),("kidney",[0.,1.]),("kidney",[0.,1.,float("nan")]),
                             ("herg",[None]),("herg",[2]),("herg",[.5]),("cardiac",[-1]),("missing",[1])]:
            self.assertRaises(ValueError,org.manual_observation,manual(kind,values))
        self.assertRaises(ValueError,org.manual_observation,dict(manual("herg",[1]),source=" "))
        self.assertRaises(ValueError,org.manual_observation,dict(manual("herg",[1]),confirmed=False))

    def test_streamlit(self):
        code=r'''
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
    app.radio(key="nme_section").set_value("organs").run()
    assert not app.exception and not app.error,[e.message for e in app.exception]
    assert any("81건" in x.value for x in app.caption)
    app.radio(key="nme_organ_study").set_value("kidney").run()
    assert any("44건" in x.label for x in app.get("download_button"))
    app.radio(key="nme_organ_hold").set_value(True).run()
    assert any("33.3%" in x.value for x in app.warning)
    app.radio(key="nora_language").set_value("English").run()
    assert app.radio(key="nme_organ_hold").value is True
    assert not app.exception and not app.error
    app=_app()
    _button(app,"Load known structure example").click().run()
    _button(app,"Run local structure prediction").click().run()
    before=deepcopy(app.session_state.qa_project.to_dict())
    def field(elements,end):
        return next(x for x in elements if x.key and "_organ_panel_" in x.key and x.key.endswith(end))
    def shows():
        assert not app.exception,[e.message for e in app.exception]
        return any(x.label=="Assay scores JSON" for x in app.get("download_button"))
    field(app.checkbox,"_enable").check().run()
    assert shows()
    field(app.checkbox,"_edit").check().run()
    assert not shows()
    field(app.number_input,"_events").set_value(6)
    field(app.text_input,"_origin").input("Test only")
    field(app.checkbox,"_verified").check().run()
    assert shows()
    field(app.radio,"_study").set_value("kidney").run()
    assert not shows()
    assert app.session_state.qa_project.to_dict()==before
'''
        result=subprocess.run([sys.executable,"-c",code],cwd=Path(__file__).resolve().parents[1],
                              capture_output=True,text=True,timeout=240)
        self.assertEqual(result.returncode,0,(result.stdout+result.stderr)[-1600:])
