from copy import deepcopy
import json
from types import SimpleNamespace
import unittest

from nora.exposure_comparison import CALCULATION_POLICY, SCHEMA, READOUTS, compare_exposure_concentrations, exposure_comparison_json
from test_exposure_comparison import example
from test_analyte_hold import FakeSt, functions


class RecordingSt(FakeSt):
    def __init__(self):
        super().__init__()
        self.downloads = []
        self.json_values = []
    def download_button(self, label, data, *args, **kwargs):
        self.downloads.append((label, data))
    def json(self, value, **kwargs):
        self.json_values.append(value)


class CalculationPolicyTests(unittest.TestCase):
    def test_generated_results_and_exports_identify_policy(self):
        for missing in (False, True):
            payload = example()
            if missing:
                payload["assay"].pop("analyte")
            before = deepcopy(payload)
            report = compare_exposure_concentrations(payload)
            self.assertEqual(report["calculation_policy_version"], CALCULATION_POLICY)
            self.assertEqual(report["schema_version"], SCHEMA)
            self.assertEqual(json.loads(exposure_comparison_json(report)), report)
            self.assertEqual(report["status"], "blocked" if missing else "calculated_conditional")
            self.assertEqual(payload, before)

    def test_old_and_unknown_policy_exports_are_not_relabelled(self):
        report = compare_exposure_concentrations(example())
        for policy in (None, "future-unknown-policy"):
            old = deepcopy(report)
            if policy is None:
                old.pop("calculation_policy_version")
            else:
                old["calculation_policy_version"] = policy
            before = deepcopy(old)
            exported = json.loads(exposure_comparison_json(old))
            self.assertEqual(exported, before)
            self.assertEqual(old, before)
            if policy is None:
                self.assertNotIn("calculation_policy_version", exported)
            else:
                self.assertEqual(exported["calculation_policy_version"], policy)

    def test_old_and_unknown_policy_ui_withholds_without_mutation(self):
        for language in ("ko", "en"):
            for policy in (None, "future-unknown-policy"):
                report = compare_exposure_concentrations(example())
                if policy is None:
                    report.pop("calculation_policy_version")
                else:
                    report["calculation_policy_version"] = policy
                original = deepcopy(report)
                st = RecordingSt()
                st.session_state["scope_report"] = report
                scope = {"st": st, "_scope":lambda *a:"scope",
                         "profile_for_endpoint":lambda x:SimpleNamespace(key="cardiac", en="Cardiac", ko="심장"),
                         "READOUTS": READOUTS, "CALCULATION_POLICY":CALCULATION_POLICY,
                         "compare_exposure_concentrations":compare_exposure_concentrations,
                         "concentration_fields":lambda *a:{}, "exposure_comparison_json":exposure_comparison_json}
                functions({"render_exposure_comparison_workbench"}, scope)
                project = SimpleNamespace(project_id=report["input_context"]["project_id"],
                                          assessment_input=SimpleNamespace(context_of_use=SimpleNamespace(target_endpoint="cardiac")))
                result = scope["render_exposure_comparison_workbench"](project, language)
                self.assertIsNone(result)
                self.assertFalse(st.metrics)
                self.assertTrue(st.warnings)
                self.assertTrue(any("원본 JSON에는 이전 정책의 비율" in text if language == "ko" else
                                    "original JSON may contain a ratio" in text for text in st.captions))
                self.assertEqual(json.loads(st.downloads[0][1]), original)
                self.assertEqual(st.session_state["scope_report"], original)


if __name__ == "__main__":
    unittest.main()
