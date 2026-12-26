"""Persistent GenRank quota accounting (API requests/minute, question units/day/month)."""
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
    """Reserve before sending an API call.

    GenRank counts HTTP requests against the minute limit, but question-result
    batches consume one daily/monthly quota unit per returned question.
    Serialize cross-process callers (e.g. with a GitHub Actions concurrency group).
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
            if not isinstance(event, dict) or not isinstance(event.get("at"), str):
                raise ValueError("Invalid event in GenRank quota ledger")
            stamp = datetime.fromisoformat(event["at"])
            if stamp.tzinfo is None:
                raise ValueError("Invalid event timestamp")
            requests = event.get("requests", event.get("units", 1))
            questions = event.get("questions", event.get("units", 1))
            if any(isinstance(v, bool) or not isinstance(v, int) or v < 1
                   for v in (requests, questions)):
                raise ValueError("Invalid event counts in GenRank quota ledger")
            events.append((stamp.astimezone(UTC), requests, questions))
        return events

    def _save(self, events):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"events": [
            {"at": at.isoformat(), "requests": requests, "questions": questions}
            for at, requests, questions in events
        ]}
        fd, temp_name = tempfile.mkstemp(prefix=self.path.name + ".", dir=str(self.path.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                json.dump(payload, stream, ensure_ascii=False, indent=2)
                stream.write("\n")
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temp_name, self.path)
        finally:
            if os.path.exists(temp_name):
                os.unlink(temp_name)

    def reserve(self, question_count=1, now=None, request_count=1):
        for name, value in (("question_count", question_count), ("request_count", request_count)):
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise ValueError(f"{name} must be a positive integer")
        current = self._parse_time(now or datetime.now(UTC))
        local = current.astimezone(SEOUL)
        minute_start = current - timedelta(seconds=60)
        day_start = local.replace(hour=0, minute=0, second=0, microsecond=0).astimezone(UTC)
        month_start = local.replace(day=1, hour=0, minute=0, second=0, microsecond=0).astimezone(UTC)

        with self._lock:
            events = [(at, req, q) for at, req, q in self._load() if at >= month_start]
            minute_used = sum(req for at, req, _ in events if at > minute_start)
            day_used = sum(q for at, _, q in events if at >= day_start)
            month_used = sum(q for _, _, q in events)
            for key, used, incoming in (
                ("per_minute", minute_used, request_count),
                ("per_day", day_used, question_count),
                ("per_month", month_used, question_count),
            ):
                if used + incoming > self.limits[key]:
                    raise QuotaExceeded(
                        f"GenRank {key} limit exceeded: {used}+{incoming}>{self.limits[key]}"
                    )
            events.append((current, request_count, question_count))
            self._save(events)
            return {
                "minute_used": minute_used + request_count,
                "day_used": day_used + question_count,
                "month_used": month_used + question_count,
            }
