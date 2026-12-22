"""Persistent GenRank quota accounting (question units, Asia/Seoul calendar)."""
import json
import os
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from threading import RLock
from zoneinfo import ZoneInfo

SEOUL = ZoneInfo("Asia/Seoul")
UTC = timezone.utc
DEFAULT_LIMITS = {"per_minute": 10, "per_day": 100, "per_month": 1000}


class QuotaExceeded(RuntimeError):
    pass


class GenRankQuotaManager:
    """Reserve quota before sending a request; each question consumes one unit.

    The ledger is persisted atomically. Callers coordinating multiple runners must
    additionally serialize access (for example, GitHub Actions concurrency groups).
    """

    def __init__(self, ledger_path, limits=None):
        self.path = Path(ledger_path)
        self.limits = dict(DEFAULT_LIMITS if limits is None else limits)
        for key in DEFAULT_LIMITS:
            value = self.limits.get(key)
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise ValueError(f"{key} must be a positive integer")
        self._lock = RLock()

    @staticmethod
    def _parse_time(value):
        if value.tzinfo is None:
            raise ValueError("now must be timezone-aware")
        return value.astimezone(UTC)

    def _load(self):
        if not self.path.exists():
            return []
        data = json.loads(self.path.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or not isinstance(data.get("events"), list):
            raise ValueError("Invalid GenRank quota ledger")
        events = []
        for event in data["events"]:
            if not isinstance(event, dict) or not isinstance(event.get("at"), str) or not isinstance(event.get("units"), int):
                raise ValueError("Invalid event in GenRank quota ledger")
            stamp = datetime.fromisoformat(event["at"])
            if stamp.tzinfo is None or event["units"] < 1:
                raise ValueError("Invalid event timestamp or units")
            events.append((stamp.astimezone(UTC), event["units"]))
        return events

    def _save(self, events):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"events": [{"at": at.isoformat(), "units": units} for at, units in events]}
        fd, temp_name = tempfile.mkstemp(prefix=self.path.name + ".", dir=str(self.path.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                json.dump(payload, stream, ensure_ascii=False, indent=2)
                stream.write("\\n")
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temp_name, self.path)
        finally:
            if os.path.exists(temp_name):
                os.unlink(temp_name)

    def reserve(self, question_count=1, now=None):
        if isinstance(question_count, bool) or not isinstance(question_count, int) or question_count < 1:
            raise ValueError("question_count must be a positive integer")
        current = self._parse_time(now or datetime.now(UTC))
        local = current.astimezone(SEOUL)
        minute_start = current.replace(second=0, microsecond=0)
        day_start = local.replace(hour=0, minute=0, second=0, microsecond=0).astimezone(UTC)
        month_start = local.replace(day=1, hour=0, minute=0, second=0, microsecond=0).astimezone(UTC)

        with self._lock:
            events = [(at, units) for at, units in self._load() if at >= month_start]
            minute_used = sum(n for at, n in events if at >= minute_start)
            day_used = sum(n for at, n in events if at >= day_start)
            month_used = sum(n for _, n in events)
            checks = (
                ("per_minute", minute_used),
                ("per_day", day_used),
                ("per_month", month_used),
            )
            for key, used in checks:
                if used + question_count > self.limits[key]:
                    raise QuotaExceeded(f"GenRank {key} limit exceeded: {used}+{question_count}>{self.limits[key]}")
            events.append((current, question_count))
            self._save(events)
            return {"minute_used": minute_used + question_count,
                    "day_used": day_used + question_count,
                    "month_used": month_used + question_count}
