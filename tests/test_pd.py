import json
import tempfile
import unittest
from pathlib import Path

from agents.pd import run_pd_review


class FakeStore:
    def __init__(self):
        self.logs = []

    def append_log(self, role, message):
        self.logs.append((role, message))


class PDManifestTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        (self.root / "data/stages").mkdir(parents=True)
        (self.root / "web").mkdir()
        self.stage = {
            "stage_id": "stage_2026-W52-KR_rev0",
            "target_brand": "테스트 브랜드",
            "max_turns": 5,
            "win_condition": {"required_ai_count": 2, "target_rank": 1},
            "nodes": [],
            "cards": [],
        }
        (self.root / "data/stages/draft_2026-W52-KR_rev0.json").write_text(
            json.dumps(self.stage, ensure_ascii=False), encoding="utf-8"
        )
        (self.root / "web/manifest.json").write_text(
            json.dumps({
                "latest_stage": "../data/stages/final_old.json",
                "stage_id": "stage_old",
                "week_key": "2026-W51-KR",
            }),
            encoding="utf-8",
        )
        self.state = {
            "week_key": "2026-W52-KR",
            "stage_draft_path": "data/stages/draft_2026-W52-KR_rev0.json",
            "revision_count": 0,
            "qa_report": {"passed": True, "issues": []},
        }
        self.limits = {"max_retries": 2}
        self.store = FakeStore()

    def tearDown(self):
        self.temp.cleanup()

    def test_approval_promotes_stage_and_updates_manifest(self):
        decision = run_pd_review(self.root, self.state, self.limits, self.store)

        self.assertEqual(decision["decision"], "APPROVED")
        final_path = self.root / "data/stages/final_2026-W52-KR.json"
        self.assertTrue(final_path.exists())
        self.assertEqual(json.loads(final_path.read_text(encoding="utf-8")), self.stage)

        manifest = json.loads(
            (self.root / "web/manifest.json").read_text(encoding="utf-8")
        )
        self.assertEqual(
            manifest["latest_stage"], "../data/stages/final_2026-W52-KR.json"
        )
        self.assertEqual(manifest["stage_id"], self.stage["stage_id"])
        self.assertEqual(manifest["week_key"], "2026-W52-KR")
        self.assertEqual(self.state["final_stage_path"], "data/stages/final_2026-W52-KR.json")

    def test_rejection_does_not_change_manifest(self):
        self.state["qa_report"] = {"passed": False, "issues": ["win rate too high"]}
        before = (self.root / "web/manifest.json").read_text(encoding="utf-8")

        decision = run_pd_review(self.root, self.state, self.limits, self.store)

        self.assertEqual(decision["decision"], "REJECTED")
        self.assertEqual(
            (self.root / "web/manifest.json").read_text(encoding="utf-8"), before
        )
        self.assertFalse((self.root / "data/stages/final_2026-W52-KR.json").exists())


if __name__ == "__main__":
    unittest.main()
