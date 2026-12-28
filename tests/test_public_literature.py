"""Synthetic public-document regressions. No patient input, network or persistent projects."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from nora.public_literature import (
    MAX_BYTES, RULE_VERSION, SourceError, classify, export_json, review_json, review_source,
)

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "data" / "public_literature_example.json"


def passage(key, text):
    return dict(evidence_id=key, text=text, metadata=None)


class LiteratureTests(unittest.TestCase):
    def test_contract_and_read_only(self):
        source = json.loads(SAMPLE.read_bytes())
        initial = deepcopy(source)
        result = review_source(source)
        self.assertEqual(source, initial)
        self.assertEqual(result, {"schema": "tg.ntr.v1", "records": [{
            "evidence_id": "SYN-A.001", "text": initial["records"][0]["text"],
            "rule_version": RULE_VERSION, "process": [],
            "mentions": [dict(state="reported", grade=3, prior_wording=False)]}]})
        self.assertEqual(review_json(SAMPLE.read_bytes()), result)
        self.assertEqual(json.loads(export_json(result)), result)

    def test_full_names_aliases_and_grades(self):
        term = "immune effector cell-associated neurotoxicity syndrome"
        for alias in (term, term+" (ICANS)", "ICANS ("+term+")", term+", or ICANS",
                      "immune effector cell–associated neurotoxicity syndrome", "ICANS"):
            with self.subTest(alias=alias):
                self.assertEqual(classify("One patient experienced Grade-three "+alias+".")["mentions"],
                                 [dict(state="reported", grade=3, prior_wording=False)])
        for grade, word in enumerate(("one", "two", "three", "four", "five"), 1):
            for value in (word, str(grade)):
                for text in (f"Grade {value} ICANS occurred.", f"One patient developed ICANS (grade {value}).",
                             f"An ICANS event was observed (grade {value}, previously reported)."):
                    with self.subTest(text=text):
                        self.assertEqual(classify(text)["mentions"],
                                         [dict(state="reported", grade=grade, prior_wording="previously" in text)])
        self.assertEqual(classify("３등급 면역 효과 세포 관련 신경독성 증후군(ICANS)이 발생했다.")["mentions"],
                         [dict(state="reported", grade=3, prior_wording=False)])
        self.assertFalse(classify("AMERICANS, preICANS, ICANS_2. Grade 3 CRS occurred.")["mentions"])

    def test_crs_grades_never_borrowed(self):
        for text, grade in [
            ("A participant developed grade 4 CRS and grade 1 ICANS.", 1),
            ("A participant experienced grade four CRS and ICANS.", None),
            ("A participant experienced ICANS and grade five CRS.", None),
            ("A patient had ICANS grade 2 and grade four CRS.", 2),
            ("ICANS (grade two) and CRS (grade four) were observed.", 2),
            ("One person developed grade 2 CRS and one ICANS event was observed (grade 3, previously reported).", 3),
            ("A patient experienced grade 1 cytokine release syndrome (CRS) and grade three ICANS.", 3),
            ("1등급 CRS와 3등급 ICANS가 보고됐다.", 3),
            ("Grade 4 CRS was reported. ICANS occurred.", None),
        ]:
            with self.subTest(text=text):
                self.assertEqual([(m["state"], m["grade"]) for m in classify(text)["mentions"]],
                                 [("reported", grade)])

    def test_distinct_wording(self):
        groups = {
            "absence": ["No ICANS was observed.", "No CRS or ICANS was reported.", "ICANS was not observed.",
                        "Participants experienced grade 4 CRS and no ICANS.", "ICANS는 관찰되지 않았다."],
            "limited_absence": ["No grade three or higher ICANS was reported.", "No high-grade ICANS was recorded.",
                                "No grade 4 ICANS was observed.", "No new ICANS occurred since June.",
                                "No ICANS grade ≥3 was seen.", "3등급 이상 ICANS는 발생하지 않았다.",
                                "ICANS (grade 3 or above) was not seen.", "ICANS grade three or higher was not observed.",
                                "No patients had grade three ICANS.", "No patients had grade 3 or higher ICANS."],
            "not_reported": ["ICANS data were not reported.", "ICANS was not reported.", "No reports of ICANS.",
                             "No ICANS data were reported.", "No ICANS results were provided.", "ICANS data are missing.",
                             "ICANS 자료가 없다.", "ICANS 데이터가 없다.", "ICANS 미보고."],
            "unclear": ["Grade 3 ICANS may occur.", "Grade 3 ICANS", "A case of grade 3 ICANS was suspected.",
                        "Grade 3 ICANS (grade 4) was observed.", "ICANS was observed (grade unknown).",
                        "4등급 ICANS 발생 가능성을 평가할 예정이다.", "A history of grade 3 ICANS was noted."],
            "aggregate": ["90% experienced no ICANS.", "ICANS: 0%.", "ICANS 발생률 10%."],
            "follow_up": ["The ICANS resolved.", "ICANS has improved.", "ICANS는 회복되었다."],
        }
        for state, texts in groups.items():
            for text in texts:
                with self.subTest(text=text):
                    self.assertEqual([m["state"] for m in classify(text)["mentions"]], [state])

    def test_process_separate_from_events_and_completion(self):
        for text, process in [
            ("The medical monitor was not notified.", ["process_review"]),
            ("모니터에게 통보되지 않았다.", ["process_review"]),
            ("A protocol deviation occurred.", ["process_review"]),
            ("시험 계획서 일탈 및 통보 누락을 확인했다.", ["process_review"]),
            ("No protocol deviation was recorded.", []),
            ("계획서 위반은 없었다.", []),
            ("Investigators should confirm in writing the absence of fever.", ["follow_up_proposal"]),
            ("The board endorsed a proposal to require written confirmation.", ["follow_up_proposal"]),
            ("발열 여부의 서면 확인을 제안했다.", ["follow_up_proposal"]),
            ("Investigators confirmed in writing. Written confirmation was obtained.", []),
            ("서면 확인을 받았다.", []),
            ("Written confirmation was not proposed.", []),
        ]:
            with self.subTest(text=text):
                self.assertEqual(classify(text)["process"], process)
        both = classify("Grade 4 ICANS was reported. A protocol deviation occurred. Written confirmation was proposed.")
        self.assertEqual(set(both["process"]), {"process_review", "follow_up_proposal"})
        self.assertEqual(both["mentions"][0]["grade"], 4)
        self.assertEqual(both["sentence_spans"][1]["process"], ["process_review"])

    def test_track_sentences_and_preserve_repeats(self):
        text = "  Previously reported grade four ICANS occurred.\r\nICANS resolved. No additional ICANS was observed.  "
        source = {"schema": "tg.source.v1", "records": [passage("A.1", text), passage("B.9", text), passage("C", "CRS.")]}
        rows = review_source(source)["records"]
        self.assertEqual([r["evidence_id"] for r in rows], ["A.1", "B.9", "C"])
        self.assertEqual([r["text"] for r in rows], [text, text, "CRS."])
        self.assertEqual(rows[2]["mentions"], [])
        self.assertEqual([m["prior_wording"] for m in rows[0]["mentions"]], [True, False, False])
        self.assertEqual([m["state"] for m in rows[0]["mentions"]], ["reported", "follow_up", "limited_absence"])
        spans = rows[0]["sentence_spans"]
        self.assertEqual([s["mention_indices"] for s in spans], [[0], [1], [2]])
        self.assertEqual(text[spans[1]["start"]:spans[1]["end"]], "ICANS resolved.")

    def test_invalid_batches_have_no_partial_result(self):
        valid = passage("a", "ICANS occurred.")
        for invalid in (passage("a", "Other."), passage("", "text"), passage(" b ", "text"), passage("b", " "),
                        passage("b", 7), passage("b", "a"*20001), {"evidence_id": "b", "text": "abc"}, None):
            with self.assertRaises(SourceError):
                review_source({"schema": "tg.source.v1", "records": [valid, invalid]})
        for data in (b'{"schema":"tg.cti.v1","records":[]}', b'{"schema":"tg.source.v1","records":{}}',
                     b'{"schema":"tg.source.v1","records":[],"records":[]}', b'[]', b'\xff', b' '*(MAX_BYTES+1)):
            with self.assertRaises(SourceError):
                review_json(data)

    def test_cli_offline_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"ntr.json"
            cmd = [sys.executable, "-B", "-m", "nora.public_literature", str(SAMPLE), str(path)]
            subprocess.run(cmd, cwd=ROOT, check=True, capture_output=True)
            self.assertEqual(path.read_bytes(), export_json(review_json(SAMPLE.read_bytes())))
            path.write_bytes(b"keep")
            self.assertNotEqual(subprocess.run(cmd, cwd=ROOT, capture_output=True).returncode, 0)
            self.assertEqual(path.read_bytes(), b"keep")

    def test_read_only_app_and_invalid_upload(self):
        code = r'''
import os, tempfile, json
from copy import deepcopy
from streamlit.testing.v1 import AppTest
from pathlib import Path
with tempfile.TemporaryDirectory() as tmp:
    os.environ.update(NORA_DATA_DIR=tmp,NTR_ACCESS_MODE="public_demo")
    app=AppTest.from_file("streamlit_app.py", default_timeout=90)
    app.session_state["nav_page"]="assertions"
    app.session_state["nora_language"]="한국어"
    app.run()
    assert not app.exception
    p=app.session_state["nora_project"]
    before=deepcopy(p.to_dict())
    prefix="public_lit_"+p.project_id
    def control(kind, suffix):
        return next(w for w in app.get(kind) if w.key and w.key.startswith(prefix) and w.key.endswith(suffix))
    def downloads():
        return [w.label for w in app.get("download_button") if "검토 JSON" in w.label or "review JSON" in w.label]
    assert any("공개문헌" in x.label and not x.proto.expanded for x in app.expander)
    assert not downloads()
    app.checkbox(key=prefix+"_demo").check().run()
    assert not app.exception and downloads()==["전체 검토 JSON · 1"]
    app.checkbox(key=prefix+"_demo").uncheck().run()
    source=json.loads(Path("data/public_literature_example.json").read_bytes())
    source["records"].append(dict(evidence_id="SYN-B",text="ICANS resolved. Protocol deviation occurred.",metadata=None))
    def upload():
        app.file_uploader(key=prefix+"_source").set_value(("input.json",json.dumps(source).encode(),"application/json")).run()
        assert not app.exception,app.exception
    upload()
    assert downloads()==["전체 검토 JSON · 2"]
    control("radio","_group").set_value("process").run()
    assert control("selectbox","_pick").value=="SYN-B"
    app.radio(key="nora_language").set_value("English").run()
    assert not app.exception and downloads()==["Full review JSON · 2"]
    assert control("radio","_group").value=="process"
    assert control("selectbox","_pick").value=="SYN-B"
    source["records"][-1]["evidence_id"]="SYN-A.001"
    upload()
    assert any("Duplicate evidence ID" in x.value for x in app.error) and not downloads()
    app.file_uploader(key=prefix+"_source").clear().run()
    assert not app.error and not downloads()
    assert before==app.session_state["nora_project"].to_dict()
'''
        result = subprocess.run([sys.executable, "-B", "-c", code], cwd=ROOT, capture_output=True, text=True, timeout=180)
        self.assertEqual(result.returncode, 0, (result.stdout+result.stderr)[-1400:])
