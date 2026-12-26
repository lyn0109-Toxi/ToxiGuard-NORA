import ast
import copy
import math
from pathlib import Path
from types import SimpleNamespace
import unittest


def extract(filename, names, scope):
    tree = ast.parse((Path(__file__).resolve().parents[1] / "nora" / filename).read_text())
    nodes = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name in names]
    exec(compile(ast.Module(body=nodes, type_ignores=[]), filename, "exec"), scope)


def helpers():
    profile = SimpleNamespace(ko="간", en="Liver")
    scope = {"math": math, "PROFILE_BY_KEY": {"liver": profile}}
    extract("structure_prediction_workbench.py", {"_l"}, scope)
    extract("structure_prediction_visuals.py", {"score_text", "endpoint_label", "applicability_text"}, scope)
    extract("structure_prediction_workbench.py", {"_model_result_rows"}, scope)
    return scope["_model_result_rows"]


class TestModelResultAccess(unittest.TestCase):
    def test_bilingual_cards_and_missing(self):
        rows = [
            {"key": "liver", "status": "predicted", "score": .25312,
             "classification": "positive_model_class", "threshold": .5,
             "applicability": {"status": "outside"}},
            {"key": "kidney <x>", "status": "predicted", "score": 0.0,
             "classification": "negative_model_class", "threshold": 0.0,
             "applicability": {}},
            {"key": "cardiac", "status": "predicted", "score": None, "classification": None},
            {"key": "other", "status": "unassessed", "score": None},
        ]
        original = copy.deepcopy(rows)
        for language in ("ko", "en"):
            with self.subTest(language=language):
                results = helpers()(rows, language)
                self.assertEqual(len(results), 3)
                endpoint = "영역" if language == "ko" else "Endpoint"
                score = "모델 점수 (0–1)" if language == "ko" else "Model score (0–1)"
                classification = "모델 분류" if language == "ko" else "Model class"
                threshold = "분류 임계값" if language == "ko" else "Classification threshold"
                self.assertEqual(results[0][endpoint], "간" if language == "ko" else "Liver")
                self.assertEqual(results[0][score], "0.253")
                self.assertEqual(results[0][classification], "양성 모델 분류" if language == "ko" else "Positive model class")
                self.assertEqual(results[1][score], "0.000")
                self.assertEqual(results[1][threshold], "0.0")
                self.assertEqual(results[2][classification], "미확인" if language == "ko" else "Not reported")
                self.assertEqual(results[2][score], "—")
                self.assertEqual(results[2][threshold], "—")
                self.assertEqual(results[1][endpoint], "kidney <x>")
        self.assertEqual(rows, original)



if __name__ == "__main__":
    unittest.main()
