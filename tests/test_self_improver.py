import tempfile
import unittest
from pathlib import Path

from agents.self_improver import _has_bounded_pipeline_retry, assess_repository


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

    def test_existing_pd_retry_guard_is_not_a_false_positive(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "config").mkdir()
            (root / "agents").mkdir()
            (root / "config/limits.json").write_text('{"max_retries": 2}', encoding="utf-8")
            (root / "agents/pd.py").write_text(
                'if rev < limits["max_retries"]:\\n'
                '    state["status"] = "RETRY_REQUESTED"\\n'
                'else:\\n'
                '    state["status"] = "NEEDS_HUMAN_REVIEW"\\n',
                encoding="utf-8",
            )
            source = (
                'decision = run_pd_review(...)\\n'
                'if decision["decision"] in ("APPROVED", "NEEDS_HUMAN_REVIEW"):\\n'
                '    break\\n'
            )
            self.assertTrue(_has_bounded_pipeline_retry(root, source))
