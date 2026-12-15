from __future__ import annotations

import copy
import csv
import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from PIL import Image
from pypdf import PdfReader

from nora.case_summary import build_case_summary
from nora.customer_case_reports import (
    PAGES, build_customer_case_csv, build_customer_case_json,
    build_customer_case_pdf, build_customer_case_png, customer_case_digest,
    numeric_value_text, validate_customer_case_summary,
)
from nora.public_case_library import create_public_case
from nora import customer_case_reports as report_fonts


class CustomerCaseReportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.project=create_public_case("ckd508")
        cls.summary=build_case_summary(cls.project)

    def test_same_snapshot_in_json_and_all_pngs(self):
        exported=json.loads(build_customer_case_json(self.summary))
        self.assertEqual(exported,self.summary)
        for page in PAGES:
            png=build_customer_case_png(self.summary,page=page)
            with Image.open(io.BytesIO(png)) as image:
                self.assertEqual(image.size,(1800,1272))
                self.assertEqual(json.loads(image.info["ntr_case_summary"]),exported)
                self.assertEqual(image.info["case_sha256"],customer_case_digest(exported))
                self.assertEqual(image.info["page"],page)

    def test_four_page_pdf_preserves_qualifiers_and_unknowns(self):
        payload=build_customer_case_pdf(self.summary)
        reader=PdfReader(io.BytesIO(payload))
        self.assertEqual(len(reader.pages),4)
        text="\n".join(page.extract_text() for page in reader.pages)
        self.assertIn("0.21 nM",text)
        self.assertIn("최대 약 70 %",text)
        self.assertIn("약리·효능",text)
        self.assertIn("안전용량",text)
        self.assertNotIn("[R5]",text)
        self.assertNotIn("reported_target_potency",text)
        self.assertLess(len(payload),2_000_000)
        # Deterministic IDs and case-scoped cache, no time-dependent PDF text.
        self.assertEqual(payload,build_customer_case_pdf(self.summary))

    def test_reference_change_updates_every_export_without_hardcoded_drug_values(self):
        changed=copy.deepcopy(self.summary)
        changed["compound"]["name"]="Independent fictional display fixture"
        fact=changed["pharmacology_values"][0]
        fact.update(value=1.234,value_text="1.234",unit="nM")
        fact["text_ko"]="별도 가상 자료의 약리활성 1.234 nM"
        fact["text_en"]="Separate fictional pharmacology fixture 1.234 nM"
        a=customer_case_digest(changed)
        self.assertNotEqual(a,customer_case_digest(self.summary))
        data=json.loads(build_customer_case_json(changed))
        self.assertEqual(data["pharmacology_values"][0]["value"],1.234)
        pdf=PdfReader(io.BytesIO(build_customer_case_pdf(changed)))
        text="\n".join(x.extract_text() for x in pdf.pages)
        self.assertIn("1.234 nM",text)
        self.assertNotIn("0.21 nM",text)
        png=build_customer_case_png(changed)
        with Image.open(io.BytesIO(png)) as im:self.assertEqual(im.info["case_sha256"],a)

    def test_csv_does_not_move_pharmacology_into_toxicity_and_escapes_formulae(self):
        summary=copy.deepcopy(self.summary)
        summary["pharmacology_values"][0]["metric"]="=HYPERLINK(\"https://invalid.test\")"
        rows=list(csv.DictReader(io.StringIO(build_customer_case_csv(summary).decode("utf-8-sig"))))
        pharm=[row for row in rows if row["kind"]=="pharmacology"]
        self.assertEqual(len(pharm),3)
        self.assertTrue(all(row["domain"]=="pharmacology" for row in pharm))
        self.assertTrue(pharm[0]["metric"].startswith("'="))
        self.assertFalse(any(row["kind"]=="toxicity" for row in rows))
        self.assertTrue(all(row["case_sha256"]==customer_case_digest(summary) for row in rows))

    def test_source_less_general_case_does_not_inherit_ckd_values(self):
        summary=copy.deepcopy(self.summary)
        summary.update(sources=[],pharmacology_values=[],study_plan=[])
        summary["compound"]["name"]="A different compound with no acquired source"
        for endpoint in summary["endpoints"]:
            endpoint.update(observations=[],numeric_values=[],status="not_assessed")
        payload=build_customer_case_pdf(summary,language="en")
        text="\n".join(x.extract_text() for x in PdfReader(io.BytesIO(payload)).pages)
        self.assertNotIn("0.21",text)
        self.assertIn("No confirmed quantitative toxicity value",text)
        self.assertNotIn("Safe",text)

    def test_nonfinite_duplicate_domain_or_oversized_snapshot_rejected(self):
        bad=copy.deepcopy(self.summary);bad["pharmacology_values"][0]["value"]=float("nan")
        with self.assertRaises(ValueError):validate_customer_case_summary(bad)
        bad=copy.deepcopy(self.summary);bad["endpoints"][1]["key"]=bad["endpoints"][0]["key"]
        with self.assertRaises(ValueError):build_customer_case_png(bad)
        bad=copy.deepcopy(self.summary);bad["extra"]="x"*2_000_001
        with self.assertRaises(ValueError):build_customer_case_json(bad)
        bad=copy.deepcopy(self.summary);bad["sources"][1]["source_id"]=bad["sources"][0]["source_id"]
        with self.assertRaises(ValueError):build_customer_case_pdf(bad)
        bad=copy.deepcopy(self.summary);bad["counts"]["document_count"]=-1
        with self.assertRaises(ValueError):build_customer_case_json(bad)

    def test_qualifiers_and_unknown_numeric_value_remain_distinct(self):
        self.assertEqual(numeric_value_text({"value":None,"unit":"nM"}),"—")
        self.assertEqual(numeric_value_text({"value":0,"unit":"mg/kg"}),"0 mg/kg")
        self.assertEqual(numeric_value_text({"value":70,"unit":"%","qualifier":"up_to_approximately"}),"최대 약 70 %")
        self.assertEqual(numeric_value_text({"value":.21,"unit":"nM","qualifier":"reported_target_potency"}),"0.21 nM")

    def test_unresolved_numbers_are_exported_without_toxicity_adoption(self):
        summary=copy.deepcopy(self.summary)
        summary["unresolved_values"]=[{"measurement_id":"UNRESOLVED","metric":"IC50","value":8.765,"value_text":"8.765","unit":"nM","numeric_role":"unresolved","source_ids":["S16"]}]
        rows=list(csv.DictReader(io.StringIO(build_customer_case_csv(summary).decode("utf-8-sig"))))
        row=next(r for r in rows if r["metric"]=="IC50")
        self.assertEqual(row["domain"],"unresolved_context")
        self.assertEqual(row["kind"],"unresolved")
        text="\n".join(x.extract_text() for x in PdfReader(io.BytesIO(build_customer_case_pdf(summary))).pages)
        self.assertNotIn("8.765",text)

    def test_numeric_only_domain_displays_its_source_value(self):
        summary=copy.deepcopy(self.summary)
        row=next(x for x in summary["endpoints"] if x["key"]=="kidney")
        row.update(status="numeric_observations",observations=[],numeric_values=[{"metric":"NOAEL","value":25,"unit":"mg/kg/day","numeric_role":"toxicity","species":"rat","route":"oral","duration":"90 days","source_ids":["S16"]}])
        report=PdfReader(io.BytesIO(build_customer_case_pdf(summary,language="en")))
        self.assertIn("NOAEL 25 mg/kg/day",report.pages[0].extract_text())
        self.assertIn("Organs: observation",report.pages[0].extract_text())

    def test_bundled_fonts_cover_hangul_and_scientific_symbols(self):
        records=report_fonts._font_records()
        for _,path,coverage in records[:2]:
            self.assertTrue(Path(path).is_relative_to(report_fonts.FONT_ROOT))
            self.assertTrue(all(cp in coverage for cp in range(0xAC00,0xD7A4)))
        coverage=set().union(*(record[2] for record in records))
        self.assertTrue(all(ord(c) in coverage for c in "µμ≥≤±≈αβΔ∞한글최대약"))
        self.assertTrue((report_fonts.FONT_ROOT/"OFL.txt").is_file())
        self.assertTrue((report_fonts.FONT_ROOT/"OFL-NotoSans.txt").is_file())

    def test_pdf_and_png_preserve_unicode_without_system_fonts(self):
        summary=copy.deepcopy(self.summary)
        summary["compound"]["name"]="한글 글꼴 µ μ ≥ ≤ ± α β Δ"
        report_fonts._raster_font.cache_clear()
        report_fonts._cached_pdf.cache_clear()
        report_fonts._cached_png.cache_clear()
        original=report_fonts.ImageFont.truetype
        loaded=[]
        def packaged_only(path,*args,**kwargs):
            # Simulate a Linux environment with no usable OS Korean font.
            self.assertTrue(Path(path).is_relative_to(report_fonts.FONT_ROOT))
            loaded.append(Path(path).name)
            return original(path,*args,**kwargs)
        with patch.object(report_fonts.ImageFont,"truetype",side_effect=packaged_only):
            pdf=build_customer_case_pdf(summary)
            png=build_customer_case_png(summary)
        text="\n".join(pg.extract_text() for pg in PdfReader(io.BytesIO(pdf)).pages)
        self.assertNotIn("\x00",text)
        for char in "한글µμ≥≤±αβΔ":self.assertIn(char,text)
        self.assertIn("최대 약 70 %",text)
        self.assertIn("NotoSans-Regular.ttf",loaded)
        with Image.open(io.BytesIO(png)) as image:
            self.assertEqual(json.loads(image.info["ntr_case_summary"]),summary)
        summary["compound"]["name"]="Unsupported display fixture \U0001F9EC"
        with self.assertRaisesRegex(ValueError,"U\\+1F9EC"):
            build_customer_case_png(summary)


if __name__=="__main__":unittest.main()
