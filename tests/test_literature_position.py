import ast
from copy import deepcopy
from pathlib import Path
import unittest
from streamlit.testing.v1 import AppTest


def extract(path, names, scope, constants=()):
    tree = ast.parse(Path(__file__).resolve().parents[1].joinpath(path).read_text())
    nodes = [n for n in tree.body if isinstance(n, ast.Assign) and
             any(isinstance(t, ast.Name) and t.id in constants for t in n.targets)]
    nodes += [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]
    exec(compile(ast.Module(body=nodes, type_ignores=[]), path, "exec"), scope)


from nora.public_literature import classify


class FakeSt:
    def __init__(self): self.captions, self.tables, self.texts = [], [], []
    def caption(self, text): self.captions.append(text)
    def dataframe(self, rows, **kwargs): self.tables.append(rows)
    def text(self, text): self.texts.append(text)


def show(row, language, st):
    scope = {"st":st}
    extract("nora/public_literature_workbench.py", {"_details"}, scope, constants=("_LABELS",))
    scope["_details"](row, lambda ko,en:en if language=="en" else ko)


class PositionTests(unittest.TestCase):
    def test_sentence_numbers_are_labeled_local_and_raw_text_retained(self):
        raw = '  Previously reported grade four ICANS occurred.\r\nICANS resolved. No additional ICANS was observed. <img src=x onerror="alert(1)">'
        row = dict(evidence_id="synthetic", text=raw, **classify(raw))
        before = deepcopy(row)
        for language in ("ko","en"):
            with self.subTest(language=language):
                st = FakeSt()
                show(row, language, st)
                key = "제공 대목 내 문장 번호" if language=="ko" else "Sentence number within supplied passage"
                self.assertEqual([line[key] for line in st.tables[0]], [1,2,3])
                self.assertIn("자동 분류" if language=="ko" else "Rule-based classification", st.tables[0][0])
                self.assertEqual(st.texts, [raw])
                self.assertTrue(any(("원본 문서의 위치와 일치는 이 화면에서 확인되지 않습니다" if language=="ko" else
                                     "position in the original document is not verified" ) in c for c in st.captions))
        self.assertEqual(row,before)

    def test_no_mention_and_missing_offsets_no_invented_location(self):
        raw="Context with no matching condition."
        row=dict(text=raw, **classify(raw))
        for language in ("ko","en"):
            st=FakeSt();show(row,language,st)
            self.assertEqual(st.texts,[raw])
            self.assertFalse(st.tables)
            self.assertTrue(any(("위치 미확인" if language=="ko" else "location unverified") in c for c in st.captions))

    def test_real_streamlit_component_shows_untouched_text(self):
        raw="Grade three ICANS was reported. No new ICANS was observed."
        row=dict(text=raw, **classify(raw))
        app=AppTest.from_string("""
import streamlit as st
from test_literature_position import show
show(st.session_state['row'], 'en', st)
""",default_timeout=30)
        app.session_state["row"]=row
        app.run()
        self.assertFalse(app.exception,[x.message for x in app.exception])
        self.assertEqual(app.text[0].value,raw)
        self.assertIn("Sentence number within supplied passage",app.dataframe[0].value.columns)


if __name__ == "__main__":
    unittest.main()
