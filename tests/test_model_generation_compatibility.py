"""Strict model validation retains its defining namespace across hot reloads."""
from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
RELOAD = """
for module_name in tuple(sys.modules):
    if module_name == 'nora' or module_name.startswith('nora.'):
        sys.modules.pop(module_name, None)
fresh_models = importlib.import_module('nora.models')
assert fresh_models is not old_models
"""


class ModelGenerationCompatibilityTests(unittest.TestCase):
    def run_isolated(self, script: str) -> None:
        with tempfile.TemporaryDirectory(prefix="ntr-model-generation-") as data_dir:
            result = subprocess.run(
                [sys.executable, "-B", "-c", script], cwd=ROOT,
                env={**os.environ, "NORA_DATA_DIR": data_dir, "PYTHONDONTWRITEBYTECODE": "1"},
                capture_output=True, text=True, timeout=60,
            )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_old_validator_keeps_its_strict_defining_generation(self):
        self.run_isolated("""
import importlib, sys
old_models = importlib.import_module('nora.models')
old_input = old_models.AssessmentInput()
old_validator = old_models.input_type_issues
assert old_validator(old_input) == []
""" + RELOAD + """
assert old_validator(old_input) == []
assert old_models.AssessmentInput.from_dict(old_input.to_dict()).to_dict() == old_input.to_dict()
fresh_input = fresh_models.AssessmentInput()
assert fresh_models.input_type_issues(fresh_input) == []
# Do not weaken validation to duck typing: mismatched generations must migrate.
sections = ['context_of_use', 'product', 'ai_model', 'nam_assay', 'supporting_evidence', 'review_metadata']
assert old_validator(fresh_input) == sections
assert fresh_models.input_type_issues(old_input) == sections
""")

    def test_old_json_store_and_assessment_remain_usable_after_package_reload(self):
        self.run_isolated("""
import importlib, os, sys
from pathlib import Path
old_models = importlib.import_module('nora.models')
old_projects = importlib.import_module('nora.projects')
old_service = importlib.import_module('nora.assessment_service')
from nora.assurance_demo import build_demo_project
project = build_demo_project()
payload = old_projects.project_json_bytes(project)
store_path = Path(os.environ['NORA_DATA_DIR']) / 'generation.sqlite'
old_store = old_projects.ProjectStore(store_path)
old_store.save(project)
""" + RELOAD + """
old_restored = [old_projects.load_project_json(payload), old_store.load(project.project_id)]
for restored in old_restored:
    assert type(restored.assessment_input) is old_models.AssessmentInput
    assert old_models.input_type_issues(restored.assessment_input) == []
    result = old_service.assess_project(restored)
    assert result.evidence_role == 4, result.rule_trace
    assert result.audit['expert_review_valid'] is True
fresh_projects = importlib.import_module('nora.projects')
fresh_service = importlib.import_module('nora.assessment_service')
fresh_store = fresh_projects.ProjectStore(store_path)
for restored in (fresh_projects.load_project_json(payload), fresh_store.load(project.project_id)):
    assert type(restored.assessment_input) is fresh_models.AssessmentInput
    result = fresh_service.assess_project(restored)
    assert result.evidence_role == 4, result.rule_trace
    assert result.audit['expert_review_valid'] is True
""")

    def test_real_invalid_types_still_fail_import_and_strict_assessment(self):
        self.run_isolated("""
from copy import deepcopy
import importlib, json, sys
old_models = importlib.import_module('nora.models')
old_projects = importlib.import_module('nora.projects')
old_service = importlib.import_module('nora.assessment_service')
from nora.assurance_demo import build_demo_project
baseline = build_demo_project()
""" + RELOAD + """
for section, field, invalid in (
    ('product', 'product_name', None),
    ('ai_model', 'use_ai', 'false'),
    ('nam_assay', 'endpoints', None),
    ('review_metadata', 'independence_groups', None),
    ('context_of_use', 'model_influence', True),
    ('ai_model', 'training_sample_size', 3.9),
):
    project = deepcopy(baseline)
    setattr(getattr(project.assessment_input, section), field, invalid)
    path = section + '.' + field
    assert old_models.input_type_issues(project.assessment_input) == [path]
    result = old_service.assess_project(project)
    assert result.evidence_role == 0
    assert result.audit['input_type_errors'] == [path]
    payload = json.dumps(project.to_dict(), ensure_ascii=False).encode('utf-8')
    for loader in (old_projects.load_project_json, importlib.import_module('nora.projects').load_project_json):
        try:
            loader(payload)
        except ValueError as exc:
            assert path in str(exc), str(exc)
        else:
            raise AssertionError('Invalid field was accepted: ' + path)
""")


if __name__ == "__main__":
    unittest.main()
