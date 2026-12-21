"""The guard retains source coverage without descending into excluded stores."""
from pathlib import Path
import tempfile
import unittest

from scripts.repository_guard import iter_files


class RepositoryScanScopeTests(unittest.TestCase):
    def test_nested_source_is_scanned_and_excluded_trees_are_pruned(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            expected = {"source.py", "nested/config.json", "nested/deeper/evidence.md"}
            paths = expected | {".git/objects/fixture", ".nora_data/private.txt", ".venv-extra/lib/module.py",
                                "validation_reports/failure.txt", "nested/__pycache__/cache.pyc"}
            for name in paths:
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("synthetic scan fixture")
            self.assertEqual({str(path.relative_to(root)) for path in iter_files(root)}, expected)


if __name__ == "__main__":
    unittest.main()
