import ast
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
import unittest

from nora.exposure_comparison import CALCULATION_POLICY, SCHEMA, compare_exposure_concentrations, exposure_comparison_json, READOUTS, READOUT_LABELS, METRICS, UNITS
from test_exposure_comparison import example


def functions(names, scope):
    source = Path(__file__).parents[1].joinpath("nora/exposure_workbench.py").read_text()
    tree = ast.parse(source)
    nodes = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]
    exec(compile(ast.Module(body=nodes, type_ignores=[]), "<ui>", "exec"), scope)


class FakeSt:
    def __init__(self, entries=None):
        self.entries = entries or {}
        self.session_state = {}
        self.metrics, self.warnings, self.captions = [], [], []
    def __enter__(self): return self
    def __exit__(self, *args): return False
    def columns(self, n): return [self] * n
    def form(self, *a, **k): return self
    def expander(self, *a, **k): return self
    def text_input(self, label, value="", key=None, **k): return self.entries.get(key, value)
    def text_area(self, label, value="", key=None, **k): return self.entries.get(key, value)
    def selectbox(self, label, options, **k): return options[1] if len(options)>1 else options[0]
    def form_submit_button(self, *a, **k): return False
    def metric(self, *args, **kwargs): self.metrics.append(args)
    def warning(self, value): self.warnings.append(value)
    def caption(self, value): self.captions.append(value)
    def __getattr__(self, name): return lambda *a, **k: None


class AnalyteHold(unittest.TestCase):
    def test_omitted_empty_placeholder_and_mismatched_never_divide(self):
        for left, right in ((None, None), ("", ""), ("parent", None), (None, "parent"),
                            (" ", " "), ("unknown", "unknown"), ("parent", "metabolite")):
            with self.subTest(left=left, right=right):
                payload = example()
                for key, value in (("assay", left), ("human", right)):
                    if value is None:
                        payload[key].pop("analyte")
                    else:
                        payload[key]["analyte"] = value
                original = deepcopy(payload)
                report = compare_exposure_concentrations(payload)
                self.assertEqual(report["status"], "blocked")
                self.assertIsNone(report["ratio"])
                self.assertEqual(report["normalized"], {})
                self.assertIn("analyte_mismatch", [item["code"] for item in report["issues"]])
                self.assertEqual(payload, original)

    def test_matching_explicit_entries_are_conditional_only(self):
        payload = example()
        payload["assay"]["analyte"] = payload["human"]["analyte"] = "Synthetic candidate"
        report = compare_exposure_concentrations(payload)
        self.assertEqual(report["ratio"], 100)
        self.assertEqual(report["status"], "calculated_conditional")
        self.assertIsNone(report["safety_decision"])
        self.assertTrue(any("do not independently establish chemical identity" in text for text in report["caveats_en"]))
        self.assertFalse(report["evidence_role_changed"])

    def test_ui_captures_both_analytes_in_both_modes(self):
        for language in ("ko", "en"):
            for choices in ((), ("parent", "metabolite")):
                st = FakeSt({"scope_assay_analyte":"candidate A", "scope_human_analyte":"candidate B"})
                scope = {"st": st, "READOUTS": READOUTS, "READOUT_LABELS": READOUT_LABELS,
                         "METRICS": METRICS, "UNITS": UNITS,
                         "translated_choice": lambda widget, label, options, **kw: widget(label, options, **kw)}
                functions({"concentration_fields"}, scope)
                result = scope["concentration_fields"]("scope", "cardiac", language, analytes=choices)
                if choices:
                    self.assertEqual((result["assay"]["analyte"], result["human"]["analyte"]), ("parent", "parent"))
                else:
                    self.assertEqual((result["assay"]["analyte"], result["human"]["analyte"]), ("candidate A", "candidate B"))

    def test_legacy_ratio_is_withheld_instead_of_redisplayed(self):
        for language in ("ko", "en"):
            payload = example()
            payload["assay"].pop("analyte")
            payload["human"].pop("analyte")
            st = FakeSt()
            st.session_state["scope_report"] = {"schema_version":SCHEMA, "status":"calculated_conditional", "ratio":100,
                                               "input_context":payload, "created_at_utc":"prior"}
            original_report = deepcopy(st.session_state["scope_report"])
            scope = {"st": st, "_scope": lambda *a: "scope",
                     "profile_for_endpoint": lambda x: SimpleNamespace(key="cardiac", en="Cardiac", ko="심장"),
                     "READOUTS": READOUTS, "CALCULATION_POLICY":CALCULATION_POLICY, "compare_exposure_concentrations": compare_exposure_concentrations,
                     "concentration_fields": lambda *a: {}, "exposure_comparison_json": exposure_comparison_json}
            functions({"render_exposure_comparison_workbench"}, scope)
            project = SimpleNamespace(project_id=payload["project_id"],
                                      assessment_input=SimpleNamespace(context_of_use=SimpleNamespace(target_endpoint="cardiac")))
            result = scope["render_exposure_comparison_workbench"](project, language)
            self.assertIsNone(result)
            self.assertEqual(st.session_state["scope_report"], original_report)
            self.assertFalse(st.metrics)
            self.assertTrue(any("previous result" in x if language == "en" else "이전 결과" in x for x in st.warnings))


if __name__ == "__main__":
    unittest.main()

