import ast
from copy import deepcopy
import json
from pathlib import Path
import unittest

from nora.exposure_comparison import CALCULATION_POLICY, compare_exposure_concentrations
from test_exposure_comparison import example
from test_calculation_policy import RecordingSt


def linked_show(st, counter):
    path = Path(__file__).parents[1] / "nora/linked_workbench.py"
    tree = ast.parse(path.read_text())
    nodes = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name in {"_lang", "_show_review"}]
    def chart(data, language):
        counter.append(data)
        return b"png"
    scope = {"st": st, "CALCULATION_POLICY": CALCULATION_POLICY, "review_png": chart,
             "encode": lambda data: json.dumps(data).encode(), "NAMES":{}}
    exec(compile(ast.Module(body=nodes, type_ignores=[]), "<linked UI>", "exec"), scope)
    return scope["_show_review"]


class LinkedPolicyTests(unittest.TestCase):
    def test_legacy_or_unknown_policy_withholds_graph_and_ratio(self):
        for language in ("en", "ko"):
            for policy in (None, "unknown-future"):
                report = compare_exposure_concentrations(example())
                if policy is None:
                    report.pop("calculation_policy_version")
                else:
                    report["calculation_policy_version"] = policy
                data = {"comparison":report}
                original = deepcopy(data)
                st = RecordingSt()
                charts = []
                linked_show(st, charts)(data, language, "fixture")
                self.assertTrue(st.warnings)
                self.assertFalse(st.metrics)
                self.assertFalse(charts)
                self.assertFalse(st.json_values)
                self.assertTrue(any("원본 JSON에는 이전 정책의 비율" in text if language == "ko" else
                                    "original JSON may contain a ratio" in text for text in st.captions))
                self.assertEqual(json.loads(st.downloads[0][1]), original)
                self.assertEqual(data, original)

    def test_current_policy_is_displayed(self):
        data = {"comparison": compare_exposure_concentrations(example()), "review_flags":[]}
        st = RecordingSt()
        charts = []
        linked_show(st, charts)(data, "en", "fixture")
        self.assertEqual(len(charts), 1)
        self.assertEqual(st.metrics[0][1], "100")

    def test_public_example_without_comparison_is_not_held(self):
        data = {"comparison":None, "review_flags":[]}
        st = RecordingSt()
        charts = []
        linked_show(st, charts)(data, "en", "fixture")
        self.assertEqual(len(charts), 1)
        self.assertFalse(st.warnings)


if __name__ == "__main__":
    unittest.main()
