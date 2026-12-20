import ast
import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from urllib.parse import urlsplit


class FakeStreamlit:
    def __init__(self):
        self.calls = []
        self.session_state = {}
    def __enter__(self): return self
    def __exit__(self, *args): return False
    def expander(self, label, **kwargs):
        self.calls.append(("expander", label))
        return self
    def columns(self, count): return [self] * count
    def radio(self, label, choices, **kwargs): return choices[0]
    def selectbox(self, label, choices, **kwargs): return choices[0]
    def button(self, *args, **kwargs): return False
    def __getattr__(self, name):
        def call(*args, **kwargs):
            self.calls.append((name, args[0] if args else None))
        return call


def render_with(png_builder, language):
    source = (Path(__file__).resolve().parents[1] / "nora" / "customer_case_workbench.py").read_text()
    tree = ast.parse(source)
    nodes = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in {"_l", "_value", "render_customer_case_workbench"}]
    st = FakeStreamlit()
    summary = {"counts": {}, "endpoints": [{"key": "liver", "observations": [{"text": "Observed finding"}]}],
               "study_plan": [], "sources": [{"title": "Source document", "url": "https://example.org"}]}
    scope = {
        "st": st, "json": json, "urlsplit": urlsplit,
        "validate_customer_case_summary": lambda value: value,
        "customer_case_digest": lambda value: "abc123",
        "build_customer_case_png": png_builder,
        "build_customer_case_json": lambda value: b"json",
        "build_customer_case_csv": lambda value, language: b"csv",
        "source_reference_text": lambda fact, summary, language: "Source reference",
    }
    exec(compile(ast.Module(body=nodes, type_ignores=[]), "<ui>", "exec"), scope)
    scope["render_customer_case_workbench"](SimpleNamespace(project_id="example"), language=language, case_summary=summary)
    return st.calls


class TestFallback(unittest.TestCase):
    def test_font_error_keeps_text_panels_and_downloads(self):
        def broken(*args, **kwargs):
            raise OSError("font")
        for language, text in (("ko", "12개 영역의 관찰·공백·다음 행동"), ("en", "Observations, gaps and next actions across 12 domains")):
            with self.subTest(language=language):
                calls = render_with(broken, language)
                self.assertIn(("expander", text), calls)
                self.assertIn(("text", "Observed finding"), calls)
                self.assertIn(("caption", "Source reference"), calls)
                self.assertTrue(any(name == "link_button" for name, _ in calls))
                self.assertTrue(any(name == "error" for name, _ in calls))
                self.assertFalse(any(name == "image" for name, _ in calls))
                self.assertEqual(sum(name == "download_button" for name, _ in calls), 4)
                self.assertTrue(any(name == "expander" and ("Sources" in label or "출처·집계" in label) for name, label in calls))

    def test_success_keeps_png_and_standard_controls(self):
        for language in ("ko", "en"):
            calls = render_with(lambda *a, **k: b"png", language)
            self.assertIn(("image", b"png"), calls)
            self.assertEqual(sum(name == "download_button" for name, _ in calls), 3)
            self.assertFalse(any(name == "error" for name, _ in calls))


if __name__ == "__main__":
    unittest.main()

