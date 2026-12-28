import csv
from io import BytesIO, StringIO
import json
from pathlib import Path
import subprocess
import sys
import unittest

from PIL import Image
from nora import aki as k, aki_visuals as v
from nora.compound_review import create_compound_project
from nora.structure_prediction_service import save_structure_prediction


def candidate(smiles):
    p = create_compound_project("Private project")
    engine = k.nam.engine
    parsed = engine.parse_structure(smiles=smiles)
    run = save_structure_prediction(p, parsed, engine.predict_structure(parsed), candidate_label="Private name")
    return p, run


class AKITests(unittest.TestCase):
    def test_identifiers_and_exclusions(self):
        audit = k.audit()
        self.assertEqual(len({(r["source"], r["record"]) for r in audit}), 98)
        self.assertEqual(sum(r["source"] == "EU-ADR" for r in audit), 10)
        self.assertEqual(len(list(csv.DictReader(StringIO(k.nam.export(audit).decode("utf-8-sig"))))), 98)
        old = [r for r in k.nam.replay.records()["oof"] if r["organ"] == "kidney"] + k.a.renal.cases("external")
        prior = [set(g) for g in zip(*(k.nam.external.identity(r["smiles"]) for r in old))]
        fresh = k.cases()
        self.assertEqual(len({r["family"] for r in fresh}), 31)
        for row in fresh:
            self.assertEqual(row["source"], "OMOP")
            for key, group in zip(k.nam.external.identity(row["smiles"]), prior):
                self.assertNotIn(key, group)
        self.assertEqual(sum(bool(r["other_organ_overlap"]) for r in fresh), 25)
        self.assertEqual(k.report("strict")["metrics"]["positive"], 0)
        for r in k.cases("strict"):
            self.assertIsNone(k.nam.external.overlap(k.nam.external.identity(r["smiles"])))
        for key in k.ARMS:
            self.assertIsNone(k.report("strict")["metrics"][key]["sensitivity"])
            self.assertIsNone(k.report("strict")["metrics"][key]["balanced_accuracy"])

    def test_review_budget_is_label_free_and_equal(self):
        for mode in k.MODES:
            for budget in k.BUDGETS:
                rows = k.cases(mode, budget)
                for fold in {r["fold"] for r in rows}:
                    subset = [r for r in rows if r["fold"] == fold]
                    n = sum(not r["baseline"] for r in subset)*budget//100
                    for arm in k.RANK:
                        self.assertEqual(sum(r[arm]-r["baseline"] for r in subset), n)
                        self.assertTrue(all(r[arm] >= r["baseline"] for r in subset))
                report = k.report(mode, budget)
                self.assertFalse(report["automatic_decision"])
                for lang in ("ko", "en"):
                    with Image.open(BytesIO(v.comparison(mode, budget, lang))) as img:
                        self.assertEqual(json.loads(img.info["ntr_evaluation"]), report)
                        img.verify()
        rows = [(s, 1, .25, .35, .7) for s in "EDCBA"]
        self.assertEqual(k.rank_reviews(rows, 20), k.rank_reviews(rows[::-1], 20))
        self.assertEqual(k.rank_reviews(rows, 20)["blend"], {"A"})
        self.assertRaises(ValueError, k.rank_reviews, rows, 50)
        self.assertRaises(ValueError, k.rank_reviews, [("A", 1, .1, float("nan"), .5)], 20)
        self.assertRaises(ValueError, k.cases, "other")

    def test_real_outcomes_are_not_replaced_with_cell_calls(self):
        for mode, expected in (("renal", [(2,16),(1,17),(2,18),(2,18)]),
                               ("oof", [(49,69),(38,80),(35,77),(35,77)]),
                               ("frozen", [(12,12),(9,14),(10,15),(9,14)])):
            m = k.report(mode)["metrics"]
            self.assertEqual([(m[x]["fn"], m[x]["fp"]) for x in k.ARMS], expected)
            self.assertNotIn("auroc", m["blend"])
        self.assertEqual({r["name"] for r in k.cases() if r["reference"] and not r["baseline"]},
                         {"Acyclovir", "Allopurinol"})

    def test_assay_ceiling_and_graphics(self):
        rows = k.measurements()
        self.assertEqual(len(rows), 216)
        self.assertEqual(sum(r["comparison_cell"] for r in rows), 24)
        self.assertEqual(sum(r["estimate_uM"] is None for r in rows), 104)
        for r in rows:
            self.assertEqual(r["at_ceiling"], r["source_value_uM"] == 300)
            self.assertEqual(r["at_ceiling"], r["estimate_uM"] is None)
        self.assertEqual(len({r["cid"] for r in rows if r["cid"]}), 8)
        self.assertEqual(next(r["status"] for r in rows if r["name"] == "Streptomycin"), "identity_mismatch")
        self.assertEqual([r["estimate_uM"] for r in rows if r["name"] == "Adefovir" and r["endpoint"] == "EC50"],
                         [39.5]+[None]*8)
        for lang in ("ko", "en"):
            for end in ("ic10", "ec50"):
                with Image.open(BytesIO(v.heatmap(end, lang))) as img:
                    self.assertEqual(json.loads(img.info["ntr_evaluation"])["records"],
                                     [r for r in rows if r["endpoint"] == end.upper()])
                    img.verify()

    def test_exact_identity_only_read_only(self):
        for name in ("Acyclovir", "Allopurinol", "Tenofovir"):
            s = next(r["smiles"] for r in k.audit()+k.release()["measurements"] if r["name"] == name)
            p, run = candidate(s)
            before = json.dumps(p.to_dict())
            data = k.screen(run)
            self.assertEqual(json.dumps(p.to_dict()), before)
            self.assertNotIn("Private", json.dumps(data))
            self.assertNotIn(s, json.dumps(data))
            if name == "Tenofovir":
                self.assertTrue(data["matched"])
                self.assertEqual(data["public"]["cid"], 464205)
                self.assertIsNone(data["control"])
                with Image.open(BytesIO(v.detail(data, "ko"))) as img:
                    self.assertEqual(json.loads(img.info["ntr_evaluation"]), data)
            else:
                self.assertFalse(data["matched"])
                self.assertEqual((data["control"]["reference"], data["control"]["baseline"]), (1, 0))
            run["structure_sha256"] = "0"*64
            self.assertRaises(ValueError, k.screen, run)

    def test_dashboard_and_live_structure(self):
        script = r"""
import os, tempfile
from copy import deepcopy
from streamlit.testing.v1 import AppTest
from scripts.verify_structure_prediction_ui import _app, _button
with tempfile.TemporaryDirectory() as d:
    os.environ.update(NORA_DATA_DIR=d, NTR_ACCESS_MODE="public_demo")
    app = AppTest.from_file("streamlit_app.py", default_timeout=120).run()
    app.button(key="open_nme_validation").click().run()
    app.radio(key="nme_section").set_value("aki").run()
    def check(label):
        assert not app.exception and not app.error, [e.message for e in app.exception]
        assert any(b.label == label for b in app.get("download_button")), label
    check("약물 CSV · 31")
    app.radio(key="aki_budget").set_value(30).run()
    app.selectbox(key="aki_mode").set_value("strict").run()
    check("약물 CSV · 6")
    app.radio(key="nora_language").set_value("English").run()
    check("Drug CSV · 6")
    assert app.radio(key="aki_budget").value == 30
    assert app.selectbox(key="aki_mode").proto.set_value
    app.radio(key="aki_view").set_value("cells").run()
    check("IC10 CSV · 108")
    app.radio(key="aki_endpoint").set_value("ec50").run()
    check("EC50 PNG · 108")
    from nora import aki
    for name in ("Acyclovir", "Tenofovir"):
        app = _app()
        s = next(r["smiles"] for r in aki.audit()+aki.release()["measurements"] if r["name"] == name)
        next(x for x in app.text_area if x.label=="SMILES").input(s).run()
        _button(app,"Run local structure prediction").click().run()
        before = deepcopy(app.session_state.qa_project.to_dict())
        if name=="Acyclovir":
            assert any("OMOP" in x.value for x in app.warning)
        next(x for x in app.checkbox if "_aki_" in str(x.key)).check().run()
        check("Public renal record JSON")
        if name=="Tenofovir":
            check("Renal cell PNG")
        assert before==app.session_state.qa_project.to_dict()
"""
        p = subprocess.run([sys.executable, "-c", script], cwd=Path(__file__).resolve().parents[1],
                           capture_output=True, text=True, timeout=240)
        self.assertEqual(p.returncode, 0, p.stderr[-2000:])
