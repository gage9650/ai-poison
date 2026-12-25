import unittest

from tools.genrank_adapter import matrix_to_snapshot


class MatrixMappingTests(unittest.TestCase):
    def setUp(self):
        self.matrix = {
            "meta": {"methodology_version": "7.2", "generated_at": "2026-12-20T00:00:00Z"},
            "category": {"key": "sunscreen", "name_ko": "선크림"},
            "window": {"from_week": "2026-11-29", "to_week": "2026-12-20"},
            "surfaces": [
                {"model_id": "openai/chatgpt", "name": "ChatGPT", "role": "scored", "weight": 0.3},
                {"model_id": "anthropic/claude", "name": "Claude", "role": "observed", "weight": 0.0},
            ],
            "rows": [
                {"id": "brand-a", "name": "브랜드 A", "cells": [
                    {"model_id": "openai/chatgpt", "trials": 10, "mentions": 8},
                    {"model_id": "anthropic/claude", "trials": 10, "mentions": 5},
                ]},
                {"id": "brand-b", "name": "브랜드 B", "cells": [
                    {"model_id": "openai/chatgpt", "trials": 10, "mentions": 8},
                    {"model_id": "anthropic/claude", "trials": 10, "mentions": 7},
                ]},
            ],
        }
        self.sources = [{"id": "src_comm_01", "type": "커뮤니티", "base_trust": 0.55}]

    def test_derives_per_surface_rank_without_using_aggregate_rank(self):
        result = matrix_to_snapshot(self.matrix, question="선크림 추천", source_catalog=self.sources)
        chatgpt = [row for row in result["ai_rankings"] if row["ai_service"] == "ChatGPT"]
        claude = [row for row in result["ai_rankings"] if row["ai_service"] == "Claude"]
        self.assertEqual([(x["brand"], x["rank"], x["score"]) for x in chatgpt],
                         [("브랜드 A", 1, 0.8), ("브랜드 B", 1, 0.8)])
        self.assertEqual([(x["brand"], x["rank"]) for x in claude],
                         [("브랜드 B", 1), ("브랜드 A", 2)])
        self.assertEqual(result["genrank"]["methodology_version"], "7.2")
        self.assertEqual(result["week_key"], "2026-W51-KR")

    def test_zero_trials_are_not_ranked(self):
        self.matrix["rows"][0]["cells"][0]["trials"] = 0
        self.matrix["rows"][0]["cells"][0]["mentions"] = 0
        result = matrix_to_snapshot(self.matrix, question="선크림 추천", source_catalog=self.sources)
        self.assertFalse(any(x["brand"] == "브랜드 A" and x["ai_service"] == "ChatGPT"
                             for x in result["ai_rankings"]))

    def test_rejects_mentions_above_trials(self):
        self.matrix["rows"][0]["cells"][0]["mentions"] = 11
        with self.assertRaises(ValueError):
            matrix_to_snapshot(self.matrix, question="선크림 추천", source_catalog=self.sources)

    def test_rejects_unknown_surface(self):
        self.matrix["rows"][0]["cells"][0]["model_id"] = "unknown/model"
        with self.assertRaises(ValueError):
            matrix_to_snapshot(self.matrix, question="선크림 추천", source_catalog=self.sources)

    def test_requires_explicit_question_and_source_catalog(self):
        with self.assertRaises(ValueError):
            matrix_to_snapshot(self.matrix, question="", source_catalog=self.sources)
        with self.assertRaises(ValueError):
            matrix_to_snapshot(self.matrix, question="선크림 추천", source_catalog=None)


if __name__ == "__main__":
    unittest.main()
