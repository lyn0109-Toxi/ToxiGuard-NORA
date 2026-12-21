"""Reports and simulations cannot silently become an apparently empty project."""
import json
import unittest

from nora.projects import ProjectBundle, load_project_json, project_json_bytes


class ProjectSchemaBoundaryTests(unittest.TestCase):
    def test_supported_legacy_and_current_projects_still_round_trip(self):
        project = ProjectBundle.new("Existing customer case")
        original = project.to_dict()
        for schema in (None, "nora-project-1", "nora-project-1.0", "nora-project-1.1", "nora-project-1.2", "nora-project-1.3"):
            with self.subTest(schema=schema):
                payload = dict(original)
                if schema is None:
                    payload.pop("schema_version")
                else:
                    payload["schema_version"] = schema
                loaded = load_project_json(json.dumps(payload).encode())
                self.assertEqual(loaded.to_dict(), original)
        self.assertEqual(load_project_json(project_json_bytes(project)).to_dict(), original)

    def test_other_declared_formats_are_rejected_before_defaults_are_created(self):
        for schema in ("ntr-simulation-1", "ntr-case-summary-1", "ntr-case-evidence-1", "ntr-software-verification-1", "nora-project-99", None, 13, {}):
            with self.subTest(schema=schema):
                with self.assertRaisesRegex(ValueError, "Unsupported project schema"):
                    load_project_json(json.dumps({"schema_version": schema, "project_name": "Misleading imported title"}).encode())


if __name__ == "__main__":
    unittest.main()
