import tempfile
import unittest
from pathlib import Path
from agents.self_improver import assess_repository


class SelfImproverTests(unittest.TestCase):
    def test_flags_missing_docs_and_tests(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "run_pipeline.py").write_text("print('safe')", encoding="utf-8")
            proposals = assess_repository(root, {"max_proposals_per_run": 5,
                "signals": {"readme_min_chars": 300, "require_tests": True}})
            ids = {item["id"] for item in proposals}
            self.assertIn("DOC-001", ids)
            self.assertIn("QA-001", ids)

    def test_proposals_are_bounded(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            proposals = assess_repository(root, {"max_proposals_per_run": 1,
                "signals": {"readme_min_chars": 300, "require_tests": True}})
            self.assertLessEqual(len(proposals), 1)


if __name__ == "__main__":
    unittest.main()
