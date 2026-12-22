"""GenRank API adapter with live -> cache -> mock fallback chain.

Unconfirmed GenRank API paths and response keys are isolated in environment
variables and the mapping layer below so they can be updated without touching
pipeline agents or game logic.
"""

from __future__ import annotations

import json
import os
import re
import socket
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Callable, Optional


DEFAULT_GENRANK_SITE_URL = "https://genrank.com"
DEFAULT_API_TIMEOUT_SEC = 10.0


def extract_measured_week(week_key: str) -> str:
    """Extract YYYY-Www from week_key such as '2026-W52-KR'."""
    match = re.match(r"^(\d{4}-W\d{2})", week_key or "")
    return match.group(1) if match else "2026-W52"


def build_source_url(category: str, week_key: str, region: str = "KR") -> str:
    """Build a canonical GenRank category/week reference URL (no API key)."""
    site = os.getenv("GENRANK_SITE_BASE_URL", DEFAULT_GENRANK_SITE_URL).rstrip("/")
    measured_week = extract_measured_week(week_key)
    cat_slug = urllib.parse.quote(category or "all", safe="")
    return f"{site}/rankings/{region.lower()}/{cat_slug}?week={measured_week}"


def apply_provenance(
    snapshot: dict,
    data_mode: str,
    week_key: Optional[str] = None,
    source_url: Optional[str] = None,
) -> dict:
    """Ensure top-level and item-level provenance fields are always present."""
    wk = week_key or snapshot.get("week_key", "2026-W52-KR")
    measured_week = snapshot.get("measured_week") or extract_measured_week(wk)
    cat = snapshot.get("category", "선크림")
    region = snapshot.get("region", "KR")
    url = source_url or snapshot.get("source_url") or build_source_url(cat, wk, region)

    normalized = dict(snapshot)
    normalized["measured_week"] = measured_week
    normalized["source_url"] = url
    normalized["data_mode"] = data_mode

    ai_rankings = []
    for item in snapshot.get("ai_rankings", []):
        entry = dict(item)
        entry["measured_week"] = entry.get("measured_week") or measured_week
        entry["source_url"] = entry.get("source_url") or url
        entry["data_mode"] = data_mode
        ai_rankings.append(entry)
    normalized["ai_rankings"] = ai_rankings

    sources = []
    for src in snapshot.get("sources", []):
        entry = dict(src)
        entry["measured_week"] = entry.get("measured_week") or measured_week
        entry["source_url"] = entry.get("source_url") or url
        entry["data_mode"] = data_mode
        sources.append(entry)
    normalized["sources"] = sources

    return normalized


def map_genrank_payload(
    payload: dict,
    week_key: str,
    category: str,
    region: str = "KR",
) -> dict:
    """Map an external GenRank API JSON response to the internal snapshot schema.

    Field mapping layer: update keys here once official GenRank API response
    field names are finalized in production.
    """
    if not isinstance(payload, dict):
        raise ValueError("empty_or_invalid_payload: root is not a JSON object")

    raw_rankings = payload.get("ai_rankings") or payload.get("rankings") or []
    raw_sources = payload.get("sources") or payload.get("citation_sources") or []
    if not raw_rankings and not raw_sources:
        raise ValueError("empty_result: payload contains no rankings or sources")

    measured_week = payload.get("measured_week") or extract_measured_week(week_key)
    source_url = payload.get("source_url") or build_source_url(category, week_key, region)

    mapped_rankings = []
    for row in raw_rankings:
        mapped_rankings.append({
            "ai_service": str(row.get("ai_service") or row.get("engine") or "unknown"),
            "brand": str(row.get("brand") or row.get("brand_name") or "unknown"),
            "rank": int(row.get("rank", 1)),
            "score": float(row.get("score", 0.0)),
            "measured_week": str(row.get("measured_week") or measured_week),
            "source_url": str(row.get("source_url") or source_url),
            "data_mode": "live",
        })

    allowed_types = {"뉴스", "커뮤니티", "리뷰", "블로그"}
    mapped_sources = []
    for idx, src in enumerate(raw_sources):
        stype = str(src.get("type") or src.get("channel") or "블로그")
        if stype not in allowed_types:
            stype = "블로그"
        trust = float(src.get("base_trust") if src.get("base_trust") is not None else src.get("trust", 0.5))
        trust = max(0.0, min(1.0, trust))
        mapped_sources.append({
            "id": str(src.get("id") or f"src_live_{idx + 1:02d}"),
            "type": stype,
            "base_trust": trust,
            "measured_week": str(src.get("measured_week") or measured_week),
            "source_url": str(src.get("source_url") or source_url),
            "data_mode": "live",
        })

    return {
        "week_key": str(payload.get("week_key") or week_key),
        "region": str(payload.get("region") or region),
        "category": str(payload.get("category") or category),
        "question": str(payload.get("question") or f"{region} {category} 추천 질문"),
        "measured_week": measured_week,
        "source_url": source_url,
        "data_mode": "live",
        "ai_rankings": mapped_rankings,
        "sources": mapped_sources,
    }


def _default_urlopen(request: urllib.request.Request, timeout: float):
    return urllib.request.urlopen(request, timeout=timeout)


def fetch_remote_snapshot(
    week_key: str,
    category: str,
    region: str = "KR",
    timeout_sec: float = DEFAULT_API_TIMEOUT_SEC,
    opener: Callable = _default_urlopen,
) -> tuple[Optional[dict], Optional[str]]:
    """Attempt to fetch a snapshot from the configured GenRank API endpoint.

    Returns (snapshot_or_none, error_reason_or_none).
    Never logs or embeds GENRANK_API_KEY in returned errors.
    """
    base_url = os.getenv("GENRANK_API_BASE_URL", "").strip()
    api_key = os.getenv("GENRANK_API_KEY", "").strip()
    api_path = os.getenv("GENRANK_API_PATH", "/v1/snapshots").strip()

    if not base_url or not api_key:
        return None, "missing_env: GENRANK_API_BASE_URL or GENRANK_API_KEY not set"

    query = urllib.parse.urlencode({
        "week": extract_measured_week(week_key),
        "region": region,
        "category": category,
    })
    url = f"{base_url.rstrip('/')}/{api_path.lstrip('/')}?{query}"
    req = urllib.request.Request(
        url,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Accept": "application/json",
            "User-Agent": "ai-poison-pipeline/1.0",
        },
        method="GET",
    )

    try:
        with opener(req, timeout=timeout_sec) as resp:
            raw_body = resp.read().decode("utf-8")
            if not raw_body.strip():
                return None, "empty_response: API returned empty body"
            payload = json.loads(raw_body)
            mapped = map_genrank_payload(payload, week_key=week_key, category=category, region=region)
            return mapped, None
    except urllib.error.HTTPError as exc:
        if exc.code == 429:
            return None, "http_429: rate limit exceeded"
        if 500 <= exc.code < 600:
            return None, f"http_{exc.code}: upstream server error"
        return None, f"http_{exc.code}: unexpected API status"
    except (TimeoutError, socket.timeout):
        return None, f"timeout: exceeded {timeout_sec}s"
    except urllib.error.URLError as exc:
        if isinstance(exc.reason, (TimeoutError, socket.timeout)):
            return None, f"timeout: exceeded {timeout_sec}s"
        return None, f"network_error: {type(exc.reason).__name__}"
    except json.JSONDecodeError:
        return None, "invalid_json: failed to parse API response"
    except ValueError as exc:
        return None, str(exc)


def load_snapshot_with_fallback(
    root: Path,
    week_key: str,
    category: str,
    state: dict,
    store,
    allow_mock_fallback: bool = True,
    region: str = "KR",
    timeout_sec: float = DEFAULT_API_TIMEOUT_SEC,
    opener: Callable = _default_urlopen,
) -> tuple[dict, Path]:
    """Fetch snapshot with strict priority: live API -> cache snapshot -> mock fallback."""
    raw_dir = root / "data/raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    snap_path = raw_dir / f"snapshot_{week_key}.json"
    mock_path = raw_dir / "mock_kr_sunscreen.json"

    # 1. Try remote GenRank API
    live_snap, live_err = fetch_remote_snapshot(
        week_key=week_key,
        category=category,
        region=region,
        timeout_sec=timeout_sec,
        opener=opener,
    )
    if live_snap is not None:
        snap_path.write_text(json.dumps(live_snap, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        state["data_mode"] = "live"
        state["fallback_reason"] = None
        state["api_status"] = "ok"
        store.append_log("GenRankAdapter", f"Live snapshot fetched -> {snap_path.name}")
        return live_snap, snap_path

    store.append_log("GenRankAdapter", f"Live API unavailable ({live_err})")

    # 2. Try cached snapshot
    if snap_path.exists():
        try:
            cached = json.loads(snap_path.read_text(encoding="utf-8"))
            if cached.get("ai_rankings") or cached.get("sources"):
                cached = apply_provenance(cached, data_mode="cache", week_key=week_key)
                snap_path.write_text(json.dumps(cached, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
                state["data_mode"] = "cache"
                state["fallback_reason"] = f"cache_fallback: {live_err}"
                state["api_status"] = live_err
                store.append_log("GenRankAdapter", f"Cache fallback used -> {snap_path.name} ({live_err})")
                return cached, snap_path
            store.append_log("GenRankAdapter", f"Cache snapshot empty -> {snap_path.name}")
        except (json.JSONDecodeError, OSError) as exc:
            store.append_log("GenRankAdapter", f"Cache read failed ({type(exc).__name__})")

    # 3. Try mock fallback
    if allow_mock_fallback and mock_path.exists():
        mock_data = json.loads(mock_path.read_text(encoding="utf-8"))
        mock_data["week_key"] = week_key
        mock_data["category"] = category or mock_data.get("category", "선크림")
        mock_data = apply_provenance(mock_data, data_mode="mock", week_key=week_key)
        snap_path.write_text(json.dumps(mock_data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        state["data_mode"] = "mock"
        state["fallback_reason"] = f"mock_fallback: {live_err}"
        state["api_status"] = live_err
        store.append_log("GenRankAdapter", f"Mock fallback used -> {snap_path.name} ({live_err})")
        return mock_data, snap_path

    state["data_mode"] = "error"
    state["fallback_reason"] = f"all_sources_failed: {live_err}"
    state["api_status"] = live_err
    raise RuntimeError(f"Unable to load GenRank snapshot ({live_err})")
