import tempfile
import unittest
from pathlib import Path

from agents.coder import CoderError, apply_changes, prepare_changes, validate_task_path
from agents.model_client import ModelClient


class CoderTests(unittest.TestCase):
    def setUp(self):
        self.policy = {
            "protected_paths": [".github/**", "config/**", "schemas/**", "agents/coder.py"],
            "max_files_per_task": 10,
            "max_file_bytes": 100000,
        }

    def test_doc_recipe_updates_only_readme(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "README.md").write_text("# Old\n", encoding="utf-8")
            task = {"task_id": "DOC-001", "files": ["README.md"]}
            changes, deletions, ids = prepare_changes([task], root, self.policy, ModelClient({"provider": "mock"}))
            changed = apply_changes(root, changes, deletions, self.policy)
            self.assertEqual(changed, ["README.md"])
            self.assertIn("AI POISON", (root / "README.md").read_text(encoding="utf-8"))
            self.assertEqual(ids, ["DOC-001"])

    def test_cleanup_deletes_only_allowlisted_bytecode(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cache = root / "agents" / "__pycache__"
            cache.mkdir(parents=True)
            bytecode = cache / "example.cpython-311.pyc"
            bytecode.write_bytes(b"pyc")
            task = {"task_id": "CLEAN-001", "files": [".gitignore", "agents/__pycache__/example.cpython-311.pyc"]}
            changes, deletions, _ = prepare_changes([task], root, self.policy, ModelClient({"provider": "mock"}))
            changed = apply_changes(root, changes, deletions, self.policy)
            self.assertFalse(bytecode.exists())
            self.assertIn("__pycache__/", (root / ".gitignore").read_text(encoding="utf-8"))
            self.assertEqual(set(changed), {".gitignore", "agents/__pycache__/example.cpython-311.pyc"})

    def test_rejects_path_traversal(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(CoderError):
                validate_task_path("../outside.txt", Path(tmp), self.policy)

    def test_rejects_protected_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(CoderError):
                validate_task_path("config/limits.json", Path(tmp), self.policy)


if __name__ == "__main__":
    unittest.main()
