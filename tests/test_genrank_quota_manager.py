import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from tools.genrank_quota_manager import GenRankQuotaManager, QuotaExceeded

SEOUL = ZoneInfo("Asia/Seoul")


class GenRankQuotaTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "usage.json"
        self.manager = GenRankQuotaManager(self.path)

    def tearDown(self):
        self.temp.cleanup()

    def test_batch_counts_questions_for_day_and_month(self):
        result = self.manager.reserve(4, datetime(2026, 12, 22, 20, 0, tzinfo=SEOUL))
        self.assertEqual(result["day_used"], 4)
        self.assertEqual(result["minute_used"], 1)

    def test_minute_limit_counts_http_requests_not_batch_questions(self):
        now = datetime(2026, 12, 22, 20, 0, tzinfo=SEOUL)
        result = self.manager.reserve(50, now)
        self.assertEqual(result["minute_used"], 1)
        for _ in range(9):
            self.manager.reserve(1, now)
        with self.assertRaises(QuotaExceeded):
            self.manager.reserve(1, now)

    def test_daily_reset_uses_seoul_midnight(self):
        self.manager.reserve(100, datetime(2026, 12, 22, 23, 59, tzinfo=SEOUL))
        result = self.manager.reserve(1, datetime(2026, 12, 23, 0, 0, tzinfo=SEOUL))
        self.assertEqual(result["day_used"], 1)

    def test_monthly_reset_uses_first_day(self):
        self.manager.reserve(100, datetime(2026, 12, 31, 23, 59, tzinfo=SEOUL))
        result = self.manager.reserve(1, datetime(2027, 1, 1, 0, 0, tzinfo=SEOUL))
        self.assertEqual(result["month_used"], 1)

    def test_ledger_is_valid_json_and_persists_counts(self):
        self.manager.reserve(3, datetime(2026, 12, 22, 20, 0, tzinfo=SEOUL))
        saved = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(saved["events"][0]["requests"], 1)
        self.assertEqual(saved["events"][0]["questions"], 3)

    def test_invalid_counts(self):
        now = datetime(2026, 12, 22, 20, 0, tzinfo=SEOUL)
        with self.assertRaises(ValueError):
            self.manager.reserve(0, now)
        with self.assertRaises(ValueError):
            self.manager.reserve(1, now, request_count=0)


if __name__ == "__main__":
    unittest.main()
