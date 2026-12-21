import csv
from copy import deepcopy
from io import BytesIO, StringIO
import json
from pathlib import Path
import subprocess
import sys
import unittest

from PIL import Image
from sklearn.metrics import balanced_accuracy_score, confusion_matrix

from nora import structure_prediction as engine
from nora.compound_review import create_compound_project
from nora.nme_screen import ORGANS, comparison_score, descriptors
from nora.nme_validation import DIGEST, bundle, companion, export_cases, records, summary, summarize
from nora.nme_visuals import graphic
from nora.structure_prediction_service import save_structure_prediction, structure_prediction_csv, _validate_comparison
from scripts.build_nme_replay import assign_folds, audit_split


class NMEReplayTests(unittest.TestCase):
    def test_every_structure_once_per_endpoint_with_shared_fold_and_no_label_in_split(self):
        rows = records()["oof"]
        self.assertEqual(len(rows), 1774)
        self.assertEqual(len({r["smiles"] for r in rows}), 1044)
        self.assertEqual(len({(r["smiles"],r["organ"]) for r in rows}), len(rows))
        bare = [{"canonical_smiles":r["smiles"], "family_sha256":r["family"], "scaffold":r["scaffold"]} for r in rows]
        allocation = assign_folds(bare)
        self.assertEqual(allocation,assign_folds(list(reversed(bare))))
        self.assertEqual(set(allocation.values()),set(range(5)))
        for r in rows:
            self.assertTrue(r["source_ids"] and r["url"].startswith("https://www.fda.gov/"))
        for fold in range(5):
            # Ties between equally sized groups can be ordered differently by NumPy builds.
            for ids in ([r["fold"]-1 for r in rows],[allocation[r["smiles"]] for r in rows]):
                idx = [[i for i,v in enumerate(ids) if (v-fold)%5 in part]
                       for part in ((2,3,4),(1,),(0,))]
                audit_split(bare,*idx)
        with self.assertRaises(ValueError):
            audit_split([bare[0],bare[0],bare[1]],[0],[1],[2])

    def test_predictions_match_paired_counts_and_have_no_unlabeled_negatives(self):
        for mode in ("oof","frozen"):
            for organ in ORGANS:
                selected = [r for r in records()[mode] if r["organ"]==organ]
                stats = summary(mode)[organ]
                for arm in ("baseline","stack","balanced"):
                    y = [r["reference"] for r in selected]
                    p = [r[arm] for r in selected]
                    self.assertEqual(confusion_matrix(y,p).ravel().tolist(),
                                     [stats[arm][k] for k in ("tn","fp","fn","tp")])
                    self.assertAlmostEqual(stats[arm]["balanced_accuracy"],balanced_accuracy_score(y,p))
                    self.assertGreaterEqual(stats["valid_resamples"],900)
                self.assertEqual(summary(mode,True)[organ]["n"],stats["inside"])
        rows=records()["oof"]
        aspirin=[r for r in rows if r["smiles"]=="CC(=O)Oc1ccccc1C(=O)O"]
        self.assertEqual({r["organ"] for r in aspirin},set(ORGANS))
        self.assertEqual(next(r["name"] for r in aspirin if r["organ"]=="kidney"), "Acetylsalicylic acid")
        other=next(r["smiles"] for r in rows if r["name"]=="Danazol")
        self.assertFalse(any(r["smiles"]==other and r["organ"]=="kidney" for r in rows))
        self.assertEqual(summarize([]),{"n":0})
        self.assertIsNone(summarize(aspirin[:1])["stack"]["balanced_accuracy"])

    def test_frozen_scores_replay_from_smiles_without_names_or_labels(self):
        for organ in ORGANS:
            data = bundle()[0]["organs"][organ]
            model, _ = engine._load_model(organ)
            frozen = [r for r in records()["frozen"] if r["organ"]==organ]
            self.assertEqual(len(frozen),model["training_summary"]["partition_counts"]["test"]["n"])
            for r in frozen:
                self.assertEqual(r["original_partition"], "test")
                raw=engine.raw_model_probability(engine.fingerprint_bits(r["smiles"]),model["weights"])
                calibrated=model["weights"]["calibrator"]
                self.assertAlmostEqual(engine._sigmoid(calibrated["coefficient"]*engine.calibration_logit(raw)
                                                       +calibrated["intercept"]),r["baseline_score"],places=10)
                self.assertAlmostEqual(comparison_score(raw,descriptors(r["smiles"]),data["comparison_parameters"]),
                                       r["stack_score"],places=10)
            for fold, meta in enumerate(data["splits"][:5]):
                cal=[r for r in records()["oof"] if r["organ"]==organ and r["fold"]-1==(fold+1)%5]
                self.assertEqual(meta["n_cal"],len(cal))
                self.assertEqual(meta["threshold"],sum(r["reference"] for r in cal)/len(cal))

    def test_known_match_uses_only_excluded_fold_in_companion_and_no_role_change(self):
        rows = [r for r in records()["oof"] if r["name"].lower().startswith("tacrolimus")]
        parsed = engine.parse_structure(smiles=rows[0]["smiles"])
        report = engine.predict_structure(parsed)
        other = companion(report)
        self.assertEqual(len(other),3)
        for row in other:
            held=next(r for r in rows if r["organ"]==row["organ"])
            self.assertEqual(row["stack_score"],held["stack_score"])
            self.assertEqual(row["baseline_score"],held["baseline_score"])
            self.assertEqual(row["fold"],held["fold"])
        report["nme_comparison"] = {"digest":DIGEST,"rows":other}
        altered = deepcopy(report)
        altered["nme_comparison"]["rows"][0]["reference"] = None
        self.assertRaises(ValueError,_validate_comparison,altered)
        p=create_compound_project("Anonymous")
        before=p.assessment_input.to_dict()
        run=save_structure_prediction(p,parsed,report,candidate_label="Blinded")
        self.assertEqual(p.assessment_input.to_dict(),before)
        self.assertFalse(p.assertions or p.last_result)
        self.assertIn("OOF-",structure_prediction_csv(run).decode("utf-8-sig"))

    def test_outside_and_family_matches_cannot_use_novel_path(self):
        r=engine.predict_structure(engine.parse_structure(smiles="CCO"))
        for entry in r["endpoints"]:
            entry["applicability"]["status"]="outside"
            entry["reference_match"]={"matched":False,"family_matched":False}
        self.assertEqual(companion(r),[])
        for entry in r["endpoints"]:
            entry["applicability"]["status"]="inside"
            entry["reference_match"]["family_matched"]=True
        self.assertEqual(companion(r),[])
        for entry in r["endpoints"]:
            entry["reference_match"]["family_matched"]=False
        results=companion(r)
        self.assertEqual(len(results),3)
        self.assertTrue(all(x["fold"] is None and x["reference"] is None for x in results))

    def test_exports_keep_labels_scope_and_graphic_metadata(self):
        rows=list(csv.DictReader(StringIO(export_cases(records()["oof"]).decode("utf-8-sig"))))
        self.assertEqual(len(rows),1774)
        for lang in ("ko","en"):
            image=Image.open(BytesIO(graphic("oof","balanced",lang)))
            receipt=json.loads(image.info["ntr_replay"])
            self.assertEqual(receipt["sha256"],DIGEST)
            self.assertEqual(receipt["metrics"],summary())

    def test_entrypoint_and_case_isolation(self):
        code = r'''
import os,tempfile
from streamlit.testing.v1 import AppTest
with tempfile.TemporaryDirectory() as d:
    os.environ.update(NORA_DATA_DIR=d,NTR_ACCESS_MODE="public_demo")
    app=AppTest.from_file("streamlit_app.py",default_timeout=110)
    app.session_state["nora_language"]="한국어"
    app.run()
    before=app.session_state["nora_project"].to_dict()
    app.button(key="open_nme_validation").click().run()
    assert not app.exception,[e.message for e in app.exception]
    assert any("1,044" in c.value and "1,774" in c.value for c in app.caption)
    assert any("Tacrolimus" in s for s in app.selectbox(key="nme_drug").options)
    assert any("88건" in c.value and "233건" in c.value for c in app.caption)
    app.radio(key="nme_error_kind").set_value("diff").run()
    assert any("110건" in x.label for x in app.get("download_button"))
    from nora.nme_validation import records
    aspirin = next(r["smiles"] for r in records()["oof"] if r["name"]=="Aspirin")
    app.selectbox(key="nme_drug").select(aspirin).run()
    assert not app.exception,[e.message for e in app.exception]
    assert any("Acetylsalicylic acid" in c.value for c in app.caption)
    danazol = next(r["smiles"] for r in records()["oof"] if r["name"]=="Danazol")
    app.selectbox(key="nme_drug").select(danazol).run()
    assert any("자료 없음" in frame.value.to_string() for frame in app.dataframe)
    app.radio(key="nme_policy").set_value("balanced").run()
    app.radio(key="nme_mode").set_value("frozen").run()
    app.checkbox(key="nme_inside").check().run()
    assert not app.exception,[e.message for e in app.exception]
    assert any("111/352" in c.value for c in app.caption)
    app.radio(key="nora_language").set_value("English").run()
    assert not app.exception,[e.message for e in app.exception]
    assert app.radio(key="nme_policy").value=="balanced"
    assert any("Predictions CSV" in x.label for x in app.get("download_button"))
    app.button(key="close_auxiliary_view").click().run()
    assert app.session_state["nora_project"].to_dict()==before
    assert not app.exception
'''
        proc=subprocess.run([sys.executable,"-c",code],cwd=Path(__file__).resolve().parents[1],
                            capture_output=True,text=True,timeout=220)
        self.assertEqual(proc.returncode,0,(proc.stdout+proc.stderr)[-1500:])
