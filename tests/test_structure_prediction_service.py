from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import tempfile
import unittest

from nora.assessment_service import assess_project, project_snapshot
from nora.projects import ProjectBundle, ProjectStore
from nora.structure_prediction_service import (
    matching_structure_runs, save_structure_prediction, structure_json_hash,
    structure_prediction_csv, structure_prediction_json, validate_structure_runs,
)


def example():
    """Envelope fixture only; scores are not a scientific validation case."""
    smiles = "CCO"
    digest = sha256(smiles.encode()).hexdigest()
    structure = {"canonical_smiles": smiles, "input_format": "smiles", "input_sha256": digest,
                 "structure_sha256": digest, "parser": {"name": "test envelope fixture"}}
    report = {"kind": "structure_prediction", "engine_version": "test-envelope-only",
              "structure_sha256": digest, "endpoints": [
                  {"key": "liver", "status": "predicted", "score": 0.6, "threshold": 0.5,
                   "classification": "positive_model_class", "applicability": {"status": "outside", "nearest_similarity": 0.2},
                   "uncertainty": {"individual_confidence": "not_quantified"}},
                  {"key": "neural", "status": "not_assessed", "score": None},
              ]}
    return structure, report


class StructurePredictionPersistenceTests(unittest.TestCase):
    def test_roundtrip_sqlite_json_preserves_prediction_without_evidence_promotion(self):
        project = ProjectBundle.new("Structure envelope QA")
        before_input = deepcopy(project.assessment_input.to_dict())
        before_snapshot = project_snapshot(project)
        before_role = assess_project(project).evidence_role
        run = save_structure_prediction(project, *example(), "SYNTHETIC-ENVELOPE")
        self.assertEqual(project.assessment_input.to_dict(), before_input)
        self.assertEqual(project_snapshot(project), before_snapshot)
        self.assertEqual(assess_project(project).evidence_role, before_role)
        self.assertEqual(project.documents, [])
        self.assertEqual(project.assertions, [])
        self.assertEqual(ProjectBundle.from_dict(project.to_dict()).structure_runs, [run])
        with tempfile.TemporaryDirectory() as tmp:
            store = ProjectStore(Path(tmp) / "projects.db")
            store.save(project)
            self.assertEqual(store.load(project.project_id).structure_runs, [run])

    def test_old_projects_and_old_live_objects_keep_working(self):
        project = ProjectBundle.new()
        legacy = project.to_dict()
        legacy.pop("structure_runs")
        self.assertEqual(ProjectBundle.from_dict(legacy).structure_runs, [])
        del project.structure_runs
        self.assertEqual(project.to_dict()["structure_runs"], [])
        save_structure_prediction(project, *example(), "QA")
        self.assertEqual(len(project.structure_runs), 1)

    def test_compound_switch_filters_history_without_deleting_it(self):
        project = ProjectBundle.new()
        project.compound_name = "Candidate A"
        save_structure_prediction(project, *example(), "A-001")
        self.assertEqual(len(matching_structure_runs(project)), 1)
        project.compound_name = "Candidate B"
        self.assertEqual(matching_structure_runs(project), [])
        self.assertEqual(len(ProjectBundle.from_dict(project.to_dict()).structure_runs), 1)

    def test_hash_tampering_cross_project_and_duplicate_ids_are_rejected(self):
        project = ProjectBundle.new()
        run = save_structure_prediction(project, *example(), "QA")
        for path, value in [(('report', 'engine_version'), 'tampered'),
                            (('structure', 'canonical_smiles'), 'CCCC'),
                            (('project_id',), 'PRJ-OTHER'), (('input_sha256',), 'x'*64)]:
            bad = deepcopy(run)
            if len(path) == 2:
                bad[path[0]][path[1]] = value
            else:
                bad[path[0]] = value
            with self.subTest(path=path), self.assertRaises(ValueError):
                validate_structure_runs([bad], project.project_id)
        with self.assertRaises(ValueError):
            validate_structure_runs([run, run], project.project_id)

    def test_invalid_scores_unknown_duplicate_endpoints_and_nonfinite_values_rejected(self):
        project = ProjectBundle.new()
        for value in (float('nan'), float('inf'), -0.1, 1.1, True):
            s, r = example()
            r['endpoints'][0]['score'] = value
            with self.subTest(score=value), self.assertRaises(ValueError):
                save_structure_prediction(project, s, r, "QA")
        for modify in ('unknown', 'duplicate', 'not_assessed_score'):
            s, r = example()
            if modify == 'unknown':
                r['endpoints'][0]['key'] = 'unknown'
            elif modify == 'duplicate':
                r['endpoints'].append(deepcopy(r['endpoints'][0]))
            else:
                r['endpoints'][1]['score'] = 0
            with self.subTest(case=modify), self.assertRaises(ValueError):
                save_structure_prediction(project, s, r, "QA")
        self.assertEqual(project.structure_runs, [])

    def test_import_details_must_be_safe_for_rendering(self):
        project = ProjectBundle.new()
        for key, value in (("reference_match", []), ("applicability", None), ("uncertainty", "invalid"),
                           ("limitations", "invalid"), ("source", [])):
            s, r = example()
            r['endpoints'][0][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                save_structure_prediction(project, s, r, "QA")
        s, r = example()
        r['warnings'] = None
        with self.assertRaises(ValueError):
            save_structure_prediction(project, s, r, "QA")

    def test_record_limit_rejects_twenty_first_without_dropping_existing_runs(self):
        project = ProjectBundle.new()
        for i in range(20):
            save_structure_prediction(project, *example(), f"QA-{i}")
        existing = deepcopy(project.structure_runs)
        with self.assertRaises(ValueError):
            save_structure_prediction(project, *example(), "QA-21")
        self.assertEqual(project.structure_runs, existing)

    def test_exports_identify_structure_and_escape_spreadsheet_formulas(self):
        project = ProjectBundle.new()
        run = save_structure_prediction(project, *example(), '=HYPERLINK("example")')
        exported = json.loads(structure_prediction_json(run))
        self.assertEqual(exported, run)
        text = structure_prediction_csv(run).decode('utf-8-sig')
        self.assertIn("model_score", text)
        self.assertIn("not_quantified", text)
        self.assertIn("'=HYPERLINK", text)
        self.assertIn(run['structure_sha256'], text)
        self.assertEqual(run['report_sha256'], structure_json_hash(run['report']))


if __name__ == "__main__":
    unittest.main()
