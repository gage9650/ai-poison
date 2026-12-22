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
        self.manager = GenRankQuotaManager(Path(self.temp.name) / "usage.json")

    def tearDown(self):
        self.temp.cleanup()

    def test_batch_counts_each_question(self):
        result = self.manager.reserve(4, datetime(2026, 12, 22, 20, 0, tzinfo=SEOUL))
        self.assertEqual(result["day_used"], 4)
        with self.assertRaises(QuotaExceeded):
            self.manager.reserve(7, datetime(2026, 12, 22, 20, 0, 30, tzinfo=SEOUL))

    def test_daily_reset_uses_seoul_midnight(self):
        self.manager.reserve(100, datetime(2026, 12, 22, 23, 59, tzinfo=SEOUL))
        result = self.manager.reserve(1, datetime(2026, 12, 23, 0, 0, tzinfo=SEOUL))
        self.assertEqual(result["day_used"], 1)

    def test_monthly_reset_uses_first_day(self):
        self.manager.reserve(100, datetime(2026, 12, 31, 23, 59, tzinfo=SEOUL))
        result = self.manager.reserve(1, datetime(2027, 1, 1, 0, 0, tzinfo=SEOUL))
        self.assertEqual(result["month_used"], 1)

    def test_persisted_minute_limit(self):
        now = datetime(2026, 12, 22, 20, 0, tzinfo=SEOUL)
        self.manager.reserve(10, now)
        with self.assertRaises(QuotaExceeded):
            self.manager.reserve(1, now)

    def test_invalid_count(self):
        with self.assertRaises(ValueError):
            self.manager.reserve(0, datetime(2026, 12, 22, 20, 0, tzinfo=SEOUL))


if __name__ == "__main__":
    unittest.main()
