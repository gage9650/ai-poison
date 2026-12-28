import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from agents.harvester import run_harvester


class FakeStore:
    def __init__(self):
        self.logs = []

    def append_log(self, role, message):
        self.logs.append((role, message))


class FakeClient:
    matrix = None

    def __init__(self, api_key, quota_manager, cache_dir):
        self.args = (api_key, quota_manager, cache_dir)

    def get_json(self, route, *, params):
        self.route = route
        self.params = params
        return self.matrix


class HarvesterTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        (self.root / "data/raw").mkdir(parents=True)
        (self.root / "schemas").mkdir()
        (self.root / "shared_state").mkdir()
        self.seed = {
            "week_key": "2026-W52-KR",
            "region": "KR",
            "category": "선크림",
            "question": "민감성 피부용 선크림 추천",
            "ai_rankings": [],
            "sources": [{"id": "src1", "type": "뉴스", "base_trust": 0.8}],
        }
        (self.root / "data/raw/mock_kr_sunscreen.json").write_text(
            json.dumps(self.seed, ensure_ascii=False), encoding="utf-8"
        )
        schema = {
            "type": "object",
            "required": ["week_key", "region", "category", "question", "ai_rankings", "sources"],
        }
        (self.root / "schemas/snapshot.schema.json").write_text(
            json.dumps(schema), encoding="utf-8"
        )
        self.state = {"week_key": "2026-W52-KR"}
        self.store = FakeStore()

    def tearDown(self):
        self.temp.cleanup()

    def test_uses_mock_when_credentials_are_missing(self):
        with patch.dict(os.environ, {}, clear=True):
            result = run_harvester(self.root, self.state, self.store)
        self.assertEqual(result["question"], self.seed["question"])
        self.assertTrue((self.root / "data/raw/snapshot_2026-W52-KR.json").exists())
        self.assertEqual(self.state["status"], "HARVESTED")

    def test_live_matrix_is_converted_and_saved(self):
        FakeClient.matrix = {
            "meta": {"methodology_version": "7.2", "generated_at": "2026-12-20T00:00:00Z"},
            "category": {"key": "sunscreen", "name_ko": "선크림"},
            "window": {"from_week": "2026-11-29", "to_week": "2026-12-20"},
            "surfaces": [{"model_id": "chatgpt", "name": "ChatGPT", "role": "scored", "weight": 1}],
            "rows": [{
                "id": "brand-1",
                "name": "테스트 브랜드",
                "cells": [{"model_id": "chatgpt", "trials": 10, "mentions": 7}],
            }],
        }
        with patch.dict(os.environ, {
            "GENRANK_API_KEY": "test-key",
            "GENRANK_CATEGORY_KEY": "sunscreen",
        }, clear=True), patch("agents.harvester.GenRankClient", FakeClient):
            result = run_harvester(self.root, self.state, self.store)
        self.assertEqual(result["ai_rankings"][0]["brand"], "테스트 브랜드")
        self.assertEqual(result["genrank"]["source"], "GenRank.com")
        self.assertTrue((self.root / "data/raw/snapshot_2026-W52-KR.json").exists())

    def test_live_failure_falls_back_without_logging_credentials(self):
        class BrokenClient:
            def __init__(self, *args):
                pass

            def get_json(self, *args, **kwargs):
                raise RuntimeError("transport unavailable")

        with patch.dict(os.environ, {
            "GENRANK_API_KEY": "secret-not-for-logs",
            "GENRANK_CATEGORY_KEY": "sunscreen",
        }, clear=True), patch("agents.harvester.GenRankClient", BrokenClient):
            result = run_harvester(self.root, self.state, self.store)
        self.assertEqual(result["question"], self.seed["question"])
        self.assertNotIn(
            "secret-not-for-logs",
            " ".join(message for _, message in self.store.logs),
        )


if __name__ == "__main__":
    unittest.main()
