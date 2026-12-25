from copy import deepcopy
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import subprocess
import sys
import unittest

from PIL import Image

from nora import livertox_challenge as lv
from nora.compound_review import create_compound_project
from nora.linked_evidence import CASES, public_review, saved_review
from nora.linked_visuals import challenge_png, review_png
from nora.structure_prediction import parse_structure, predict_structure
from nora.structure_prediction_service import save_structure_prediction
from nora.workspace_transitions import activate_project


class ExternalLiverTests(unittest.TestCase):
    def test_protocol_coverage_and_cross_organ_disjointness(self):
        meta, rows = lv.release()
        expected = Path(__file__).resolve().parents[1]/"docs/LIVERTOX_PROTOCOL_KR.md"
        self.assertEqual(sha256(expected.read_bytes()).hexdigest(),meta["protocol"])
        self.assertFalse(meta["external_validation_complete"])
        self.assertEqual(sum(meta["excluded"].values())+len(rows),1644)
        self.assertEqual(len({r["family"] for r in rows}),43)
        self.assertEqual(len({r["scaffold"] for r in rows}),42)
        for r in rows:
            self.assertFalse(lv.overlap(lv.identity(r["smiles"])))
        known=lv.records()["oof"][0]
        self.assertRaises(ValueError,lv.screen,known["smiles"])
        self.assertEqual(lv.overlap(("unseen","unseen",known["scaffold"])),"known_scaffold")
        for ref in ("X","E*","D","",None):
            self.assertRaises(ValueError,lv.label,ref)

    def test_recalculate_every_external_smiles_and_labeled_count(self):
        for row in lv.release()[1]:
            rerun=lv.screen(row["smiles"])
            for k in ("baseline_score","stack_score","nearest_similarity"):
                self.assertAlmostEqual(rerun[k],row[k],places=10)
            self.assertEqual(rerun["inside"], row["inside"])
            self.assertEqual(row["baseline"],row["stack"])
            self.assertEqual(row["baseline"],int(rerun["baseline_score"]>=.5))
            if not row["inside"]:
                self.assertTrue(row["baseline"])
        m = lv.performance()
        self.assertEqual([m["baseline"][k] for k in ("tp","tn","fp","fn")],[13,2,28,0])
        self.assertAlmostEqual(m["stack"]["balanced_accuracy"],(1+2/30)/2)
        self.assertEqual(lv.performance("inside")["n"],6)
        self.assertIsNone(lv.performance("recent")["stack"]["auroc"])
        self.assertIsNone(lv.performance("recent")["baseline"]["balanced_accuracy"])

    def test_png_metadata_for_all_scopes(self):
        for scope in ("all","inside","recent"):
            for language in ("ko","en"):
                img = Image.open(BytesIO(challenge_png(scope,language)))
                self.assertEqual(json.loads(img.info["ntr_evaluation"])["metrics"],lv.performance(scope))


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.p = create_compound_project("Anonymous")
        parsed = parse_structure(smiles="CCO")
        self.run_data = save_structure_prediction(self.p, parsed, predict_structure(parsed),candidate_label="QA")
        self.met={"name":"M1","source":"Synthetic example","smiles":"CC=O"}

    def test_examples_use_separate_structures_and_never_compute_from_total_cmax(self):
        for name in CASES:
            report=public_review(name)
            obs=report["public_observations"]
            self.assertIsNone(obs["ratio"])
            self.assertIsNone(obs["metabolite_exposure"])
            self.assertEqual(obs["exposure"]["basis"],"total")
            self.assertFalse(obs["assay"]["unbound_confirmed"])
            self.assertEqual(report["structures"]["metabolite"]["inchikey"],CASES[name]["inchikey"])
            self.assertEqual(report["pharmacology"]["role"],"pharmacology_only")
            self.assertIsNone(report["noael"])
            self.assertTrue(any(r["method"].startswith("OOF") for r in report["structures"]["parent"]["predictions"]))
            self.assertEqual(Image.open(BytesIO(review_png(report,"ko"))).size,(1400,885))

    def test_mismatches_are_rejected(self):
        def assess(**kw):
            return saved_review(self.run_data,endpoint="cardiac",**kw)
        for value in ("OCC","CCO.Cl","CC=O.C","invalid"):
            with self.assertRaises(ValueError):
                assess(metabolite=dict(self.met,smiles=value))
        with self.assertRaises(ValueError):
            assess(target={"target":"XYZ","analyte":"parent","source":""})
        with self.assertRaises(ValueError):
            assess(metabolite=self.met,concentrations={"endpoint_key":"cardiac","human":{"analyte":"parent"},
                                                       "assay":{"analyte":"metabolite"}})
        with self.assertRaises(ValueError):
            assess(concentrations={"endpoint_key":"kidney"})
        altered=deepcopy(self.run_data)
        altered["structure"]["input_canonical_smiles"]="CCCC"
        self.assertRaises(ValueError,saved_review,altered,endpoint="cardiac")

    def test_bound_ratio_is_separate_and_no_change_to_assessment(self):
        from test_exposure_comparison import example
        before=deepcopy(self.p.to_dict())
        data=example()
        for key in ("human","assay"):
            data[key]["analyte"]="metabolite"
        def run():
            return saved_review(self.run_data,endpoint="cardiac",metabolite=self.met,concentrations=data)
        result=run()
        c=result["comparison"]
        self.assertEqual(c["ratio"],100.)
        self.assertEqual(c["input_context"]["structure_sha256"],result["structures"]["metabolite"]["structure_sha256"])
        self.assertIsNone(result["safety_decision"])
        data["human"]["concentration_basis"]="total"
        self.assertIsNone(run()["comparison"]["ratio"])
        data["human"]["concentration_basis"]="unbound_reported"
        data["assay"]["numeric_role"]="target_potency"
        self.assertIsNone(run()["comparison"]["ratio"])
        self.assertEqual(before,self.p.to_dict())
        token=self.p.project_id+"_linked_x"
        state={"nora_project":self.p,token:result}
        activate_project(state,create_compound_project("Another"))
        self.assertNotIn(token,state)

    def test_live_entrypoint_and_linked_review_isolation(self):
        code=r'''
import tempfile,os
from copy import deepcopy
from streamlit.testing.v1 import AppTest
from scripts.verify_structure_prediction_ui import _app,_button
with tempfile.TemporaryDirectory() as tmp:
    os.environ.update(NORA_DATA_DIR=tmp,NTR_ACCESS_MODE="public_demo")
    app=AppTest.from_file("streamlit_app.py",default_timeout=120)
    app.session_state["nora_language"]="한국어"
    app.run()
    before=deepcopy(app.session_state["nora_project"].to_dict())
    app.button(key="open_nme_validation").click().run()
    app.radio(key="nme_section").set_value("livertox").run()
    assert not app.exception,[e.message for e in app.exception]
    assert any("37건" in e.value for e in app.warning)
    app.radio(key="nme_external_scope").set_value("recent").run()
    assert any("AUROC" in e.value for e in app.info)
    app.radio(key="nora_language").set_value("English").run()
    assert app.radio(key="nme_external_scope").value=="recent"
    app.radio(key="nme_section").set_value("sources").run()
    app.radio(key="nme_evidence_case").set_value("Celecoxib").run()
    assert not app.exception,[e.message for e in app.exception]
    assert any("312.24" in x.value for x in app.caption)
    app.button(key="close_auxiliary_view").click().run()
    assert app.session_state["nora_project"].to_dict()==before
    app=_app()
    _button(app,"Load known structure example").click().run()
    _button(app,"Run local structure prediction").click().run()
    before=deepcopy(app.session_state.qa_project.to_dict())
    def select(items,suffix):
        return next(x for x in items if x.key and x.key.endswith(suffix))
    assert not any("Metabolites, targets" in panel.label for panel in app.expander)
    select(app.checkbox,"_linked_enable").check().run()
    assert select(app.checkbox,"_liver_met").label=="Screen a metabolite SMILES"
    select(app.checkbox,"_liver_met").check().run()
    for field,v in [("name","Test M"),("source","Test source"),("smiles","CC=O")]:
        select(app.text_input,"_10_"+field).input(v)
    _button(app,"Build evidence review").click().run()
    assert not app.exception,[e.message for e in app.exception]
    assert any(x.label=="Review JSON" for x in app.get("download_button"))
    select(app.text_input,"_10_smiles").input("invalid")
    _button(app,"Build evidence review").click().run()
    assert app.error and not any(x.label=="Review JSON" for x in app.get("download_button"))
    assert app.session_state.qa_project.to_dict()==before
'''
        result=subprocess.run([sys.executable,"-c",code],cwd=Path(__file__).resolve().parents[1],
                              timeout=240,capture_output=True,text=True)
        self.assertEqual(result.returncode,0,(result.stdout+result.stderr)[-1800:])
