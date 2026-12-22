"""Phase 1 unit and integration tests for AI POISON pipeline."""

from __future__ import annotations

import io
import json
import os
import shutil
import socket
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

import sys

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from run_pipeline import run_pipeline
from tools.genrank_adapter import load_snapshot_with_fallback
from tools.state_store import StateStore
from tools.validator import validate_against_schema


class _FakeResponse:
    def __init__(self, body: str, status: int = 200):
        self._body = body.encode("utf-8")
        self.status = status

    def read(self) -> bytes:
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def _make_temp_repo() -> Path:
    tmp = Path(tempfile.mkdtemp(prefix="ai_poison_test_"))
    for rel in [
        "config",
        "schemas",
        "data/raw",
        "data/stages",
        "data/reports",
        "shared_state",
    ]:
        (tmp / rel).mkdir(parents=True, exist_ok=True)
    shutil.copyfile(ROOT / "config/limits.json", tmp / "config/limits.json")
    shutil.copyfile(ROOT / "schemas/snapshot.schema.json", tmp / "schemas/snapshot.schema.json")
    shutil.copyfile(ROOT / "schemas/stage.schema.json", tmp / "schemas/stage.schema.json")
    shutil.copyfile(ROOT / "data/raw/mock_kr_sunscreen.json", tmp / "data/raw/mock_kr_sunscreen.json")
    (tmp / "shared_state/state.json").write_text(
        json.dumps({
            "run_id": "test_run",
            "week_key": "2026-W52-KR",
            "category": "선크림",
            "status": "INIT",
            "revision_count": 0,
            "raw_snapshot_path": "",
            "stage_draft_path": "",
            "final_stage_path": "",
            "qa_report": {},
            "pd_decision": {},
        }, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    (tmp / "shared_state/knowledge_log.md").write_text("# Knowledge Log\n", encoding="utf-8")
    return tmp


class TestPhase1(unittest.TestCase):
    def setUp(self):
        self.tmp = _make_temp_repo()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_snapshot_schema_requires_provenance(self):
        data = json.loads((self.tmp / "data/raw/mock_kr_sunscreen.json").read_text(encoding="utf-8"))
        self.assertEqual(validate_against_schema(data, self.tmp / "schemas/snapshot.schema.json"), [])

        bad = dict(data)
        bad.pop("measured_week", None)
        bad.pop("source_url", None)
        bad.pop("data_mode", None)
        errs = validate_against_schema(bad, self.tmp / "schemas/snapshot.schema.json")
        self.assertTrue(any("measured_week" in e for e in errs))
        self.assertTrue(any("source_url" in e for e in errs))
        self.assertTrue(any("data_mode" in e for e in errs))

    def test_adapter_live_priority(self):
        store = StateStore(self.tmp)
        state = store.load()
        payload = {
            "week_key": "2026-W52-KR",
            "region": "KR",
            "category": "선크림",
            "question": "민감성 선크림 추천",
            "measured_week": "2026-W52",
            "source_url": "https://genrank.com/rankings/kr/sunscreen?week=2026-W52",
            "ai_rankings": [
                {"ai_service": "ChatGPT", "brand": "라운드랩", "rank": 1, "score": 0.93}
            ],
            "sources": [
                {"id": "src_live_01", "type": "뉴스", "base_trust": 0.88}
            ],
        }
        with mock.patch.dict(os.environ, {"GENRANK_API_BASE_URL": "https://api.example.invalid", "GENRANK_API_KEY": "dummy-test-value"}):
            snap, _ = load_snapshot_with_fallback(
                self.tmp, "2026-W52-KR", "선크림", state, store,
                opener=lambda req, timeout=10.0: _FakeResponse(json.dumps(payload)),
            )
        self.assertEqual(snap["data_mode"], "live")
        self.assertEqual(state["data_mode"], "live")
        self.assertIsNone(state["fallback_reason"])

    def test_adapter_error_classification_and_fallback(self):
        cases = [
            ("empty_response", lambda req, timeout=10.0: _FakeResponse("   ")),
            ("timeout", lambda req, timeout=10.0: (_ for _ in ()).throw(socket.timeout("timed out"))),
            ("http_429", lambda req, timeout=10.0: (_ for _ in ()).throw(urllib.error.HTTPError(req.full_url, 429, "Too Many Requests", {}, io.BytesIO()))),
            ("http_503", lambda req, timeout=10.0: (_ for _ in ()).throw(urllib.error.HTTPError(req.full_url, 503, "Service Unavailable", {}, io.BytesIO()))),
        ]
        for expected_tag, fake_opener in cases:
            with self.subTest(expected_tag=expected_tag):
                sub_tmp = _make_temp_repo()
                try:
                    store = StateStore(sub_tmp)
                    state = store.load()
                    with mock.patch.dict(os.environ, {"GENRANK_API_BASE_URL": "https://api.example.invalid", "GENRANK_API_KEY": "dummy-test-value"}):
                        snap, _ = load_snapshot_with_fallback(
                            sub_tmp, "2026-W52-KR", "선크림", state, store, opener=fake_opener
                        )
                    self.assertEqual(snap["data_mode"], "mock")
                    self.assertIn(expected_tag, state["fallback_reason"])
                    self.assertIn(expected_tag, (sub_tmp / "shared_state/knowledge_log.md").read_text(encoding="utf-8"))
                finally:
                    shutil.rmtree(sub_tmp, ignore_errors=True)

    def test_max_llm_calls_guardrail_escalates_and_notifies(self):
        state = run_pipeline(
            self.tmp,
            limits_override={
                "max_retries": 2,
                "max_llm_calls_per_run": 1,
                "target_win_rate_min": 0.15,
                "target_win_rate_max": 0.65,
                "allow_mock_fallback": True,
            },
        )
        self.assertEqual(state["status"], "NEEDS_HUMAN_REVIEW")
        self.assertEqual(state["llm_calls_used"], 1)
        alert_file = self.tmp / "data/reports/escalation_alerts.jsonl"
        self.assertTrue(alert_file.exists())
        alerts = [json.loads(line) for line in alert_file.read_text(encoding="utf-8").splitlines() if line.strip()]
        self.assertEqual(len(alerts), 1)
        self.assertIn("max_llm_calls_per_run", alerts[0]["reason"])

    def test_judge_reject_architect_retry_loop_terminates(self):
        # Force an impossible win-rate bound so Judge rejects, Architect retries, and PD escalates cleanly.
        state = run_pipeline(
            self.tmp,
            limits_override={
                "max_retries": 1,
                "max_llm_calls_per_run": 12,
                "target_win_rate_min": 0.99,
                "target_win_rate_max": 1.0,
                "allow_mock_fallback": True,
            },
        )
        self.assertEqual(state["revision_count"], 1)
        self.assertEqual(state["status"], "NEEDS_HUMAN_REVIEW")
        log_text = (self.tmp / "shared_state/knowledge_log.md").read_text(encoding="utf-8")
        self.assertIn("REJECTED (retry 1/1)", log_text)
        self.assertIn("draft_2026-W52-KR_rev1.json", log_text)


if __name__ == "__main__":
    unittest.main()
