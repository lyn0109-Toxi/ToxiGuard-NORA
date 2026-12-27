import csv
import json
import unittest
from io import BytesIO, StringIO

from PIL import Image
from nora import renal_analogues as a, analogue_visuals as v
from nora.compound_review import create_compound_project
from nora.structure_prediction_service import save_structure_prediction


class AnalogueTests(unittest.TestCase):
    def test_no_family_or_scaffold_leakage(self):
        for mode in a.renal.MODES:
            for r in a.cases(mode):
                refs, _, groups = a.library(r["fold"])
                identity = a.nam.external.identity(r["smiles"])
                self.assertTrue(all(key not in pool for key, pool in zip(identity, groups)))
                by_id = {t["source_ids"]: t for t in refs}
                hits = [by_id[n["source_ids"]] for n in r["neighbors"]]
                self.assertEqual(len({t["scaffold"] for t in hits}), 3)
                self.assertTrue(all(a.nam.training(t, r["fold"]) for t in hits))
                sim = [n["similarity"] for n in r["neighbors"]]
                self.assertEqual(sim, sorted(sim, reverse=True))
                self.assertEqual(r["supported"], min(sim) >= .25)
                self.assertEqual(r["votes"], sum(t["reference"] for t in hits) if r["supported"] else None)
                self.assertGreaterEqual(r["combined"], r["baseline"])
                self.assertEqual(r["additional"], bool(not r["baseline"] and r["supported"]
                                 and r["votes"] >= 2 and r["graph_score"] >= .5))
        with self.assertRaises(ValueError):
            a.compare(a.library("frozen")[0][0]["smiles"], "frozen")

    def test_public_exports_and_counts(self):
        for mode, n, supported, outside, fp, fn in (
                ("oof", 301, 42, 8, 70, 49), ("frozen", 59, 12, 3, 13, 11), ("external", 31, 4, 2, 13, 0)):
            report = a.report(mode)
            m, c = report["metrics"], report["counts"]
            self.assertEqual((m["n"], c["supported"], c["outside_supported"]), (n, supported, outside))
            self.assertEqual((m["combined"]["fp"], m["combined"]["fn"]), (fp, fn))
            self.assertNotIn("auroc", m["combined"])
            self.assertFalse(report["policy"]["automatic_decision"])
            for scope in a.SCOPES:
                rows = a.cases(mode, scope)
                table = list(csv.DictReader(StringIO(a.export(rows).decode("utf-8-sig"))))
                self.assertEqual(len(table), a.report(mode, scope)["metrics"]["n"])
                for row, csv_row in zip(rows, table, strict=True):
                    self.assertEqual(row["neighbors"][2]["source_ids"], csv_row["analogue_3_source_ids"])
            for lang in ("ko", "en"):
                with Image.open(BytesIO(v.chart(mode, "all", lang))) as image:
                    self.assertEqual(json.loads(image.info["ntr_evaluation"]), report)
                    image.verify()
            self.assertNotEqual(v.chart(mode, "all", "ko"), v.chart(mode, "all", "en"))
        self.assertRaises(ValueError, a.cases, "bad")
        self.assertRaises(ValueError, a.cases, "oof", "unknown")

    def test_candidate_read_only_and_holds(self):
        engine = a.nam.engine
        for name, reason in (("Acetylsalicylic acid", "research"), ("Tacrolimus", "outside")):
            row = next(r for r in a.cases() if r["name"] == name)
            p = create_compound_project("Private project")
            parsed = engine.parse_structure(smiles=row["smiles"])
            run = save_structure_prediction(p, parsed, engine.predict_structure(parsed), candidate_label="private-label")
            before = json.dumps(p.to_dict())
            data = a.screen(run)
            self.assertEqual(json.dumps(p.to_dict()), before)
            self.assertTrue(data["held"])
            self.assertEqual((data["fold"], data["reason"]), (row["fold"], reason))
            self.assertEqual(data["neighbors"], row["neighbors"])
            self.assertEqual(data.get("graph_score"), row["graph_score"] if reason == "research" else None)
            for lang in ("ko", "en"):
                with Image.open(BytesIO(v.card(data, lang))) as image:
                    self.assertEqual(json.loads(image.info["ntr_evaluation"]), data)
                    image.verify()
            self.assertNotIn(row["smiles"], json.dumps(data))
            self.assertNotIn("private-label", json.dumps(data))
            run["structure_sha256"] = "0"*64
            self.assertRaises(ValueError, a.screen, run)
