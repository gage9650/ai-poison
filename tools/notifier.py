"""Escalation notifier for NEEDS_HUMAN_REVIEW guardrails.

Writes structured escalation records locally and optionally posts to a webhook
defined via the ALERT_WEBHOOK_URL environment variable (never hardcoded).
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional


def notify_escalation(
    root: Path,
    state: dict,
    reason: str,
    context: Optional[dict] = None,
) -> dict:
    """Record a human-review escalation alert and optionally send to webhook."""
    alerts_dir = root / "data/reports"
    alerts_dir.mkdir(parents=True, exist_ok=True)
    alert_file = alerts_dir / "escalation_alerts.jsonl"

    event = {
        "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "run_id": state.get("run_id", "unknown"),
        "week_key": state.get("week_key", "unknown"),
        "status": "NEEDS_HUMAN_REVIEW",
        "reason": reason,
        "llm_calls_used": state.get("llm_calls_used", 0),
        "context": context or {},
        "webhook_sent": False,
    }

    webhook_url = os.getenv("ALERT_WEBHOOK_URL", "").strip()
    if webhook_url:
        try:
            body = json.dumps(event, ensure_ascii=False).encode("utf-8")
            req = urllib.request.Request(
                webhook_url,
                data=body,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=5.0) as resp:
                event["webhook_sent"] = 200 <= resp.status < 300
        except (urllib.error.URLError, TimeoutError, OSError):
            event["webhook_sent"] = False

    with alert_file.open("a", encoding="utf-8") as f:
        f.write(json.dumps(event, ensure_ascii=False) + "\n")

    return event
