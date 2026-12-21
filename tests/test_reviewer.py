import tempfile
import unittest
from pathlib import Path

from agents.reviewer import ReviewError, review_changes


class ReviewerTests(unittest.TestCase):
    def setUp(self):
        self.policy = {
            "protected_paths": [".github/**", "config/**", "schemas/**", "agents/coder.py"],
            "max_files_per_task": 10,
            "max_file_bytes": 100000,
            "max_changed_lines_per_run": 1000,
        }

    def test_rejects_duplicate_allowlist(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ReviewError):
                review_changes(Path(tmp), ["README.md", "README.md"], self.policy)

    def test_rejects_protected_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "config").mkdir()
            (root / "config" / "danger.json").write_text("{}", encoding="utf-8")
            with self.assertRaises(ReviewError):
                review_changes(root, ["config/danger.json"], self.policy)

    def test_rejects_path_escape(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ReviewError):
                review_changes(Path(tmp), ["../outside.txt"], self.policy)


if __name__ == "__main__":
    unittest.main()
