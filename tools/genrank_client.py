"""Bounded, cache-aware GenRank API v2 read client.

The client is deliberately opt-in: callers provide a key at runtime and an
explicit cache/ledger path. It never logs credentials or response bodies.
"""
import json
import os
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

BASE_URL = "https://www.genrank.com/api/v2"
DEFAULT_TIMEOUT = 10
MAX_RESPONSE_BYTES = 2 * 1024 * 1024
DEFAULT_MAX_RETRY_WAIT_SECONDS = 10


class GenRankAPIError(RuntimeError):
    def __init__(self, status, code, retry_after=None):
        self.status = status
        self.code = code
        self.retry_after = retry_after
        message = f"GenRank API request failed (HTTP {status}, {code})"
        if retry_after is not None:
            message += f"; retry after {retry_after} seconds"
        super().__init__(message)


class GenRankClient:
    def __init__(
        self,
        api_key,
        quota_manager,
        cache_dir,
        *,
        timeout=DEFAULT_TIMEOUT,
        max_response_bytes=MAX_RESPONSE_BYTES,
        max_retry_wait_seconds=DEFAULT_MAX_RETRY_WAIT_SECONDS,
        opener=urlopen,
        sleep=time.sleep,
    ):
        if not isinstance(api_key, str) or not api_key.strip():
            raise ValueError("api_key must be provided at runtime")
        if timeout <= 0 or max_response_bytes < 1 or max_retry_wait_seconds < 0:
            raise ValueError("timeout/response size must be positive and retry wait non-negative")
        self._api_key = api_key.strip()
        self.quota_manager = quota_manager
        self.cache_dir = Path(cache_dir)
        self.timeout = timeout
        self.max_response_bytes = max_response_bytes
        self.max_retry_wait_seconds = max_retry_wait_seconds
        self.opener = opener
        self.sleep = sleep

    def _cache_path(self, route, params):
        identity = json.dumps(
            {"route": route, "params": params}, sort_keys=True, ensure_ascii=False
        ).encode("utf-8")
        import hashlib
        return self.cache_dir / (hashlib.sha256(identity).hexdigest() + ".json")

    def get_json(self, route, *, params, now=None):
        if not isinstance(route, str) or not route.startswith("/") or ".." in route:
            raise ValueError("route must be a safe absolute API path")
        if not isinstance(params, dict) or params.get("language") not in {"ko", "en", "ja"}:
            raise ValueError("every GenRank request requires language=ko, en, or ja")
        cache_path = self._cache_path(route, params)
        cached = None
        if cache_path.exists():
            try:
                cached = json.loads(cache_path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                cached = None

        headers = {
            "Authorization": "Bearer " + self._api_key,
            "Accept": "application/json",
        }
        if cached and isinstance(cached.get("etag"), str):
            headers["If-None-Match"] = cached["etag"]

        url = BASE_URL + route + "?" + urlencode(params, doseq=True)
        # Retry only when the provider explicitly permits a short wait. Never
        # truncate Retry-After: doing so would create another refused request.
        for attempt in range(2):
            self.quota_manager.reserve(question_count=1, request_count=1, now=now)
            request = Request(url, headers=headers, method="GET")
            try:
                response = self.opener(request, timeout=self.timeout)
                status = getattr(response, "status", 200)
                response_headers = response.headers
                if status == 304:
                    if not cached or "body" not in cached:
                        raise GenRankAPIError(304, "NOT_MODIFIED_WITHOUT_CACHE")
                    return cached["body"]
                raw = response.read(self.max_response_bytes + 1)
                if len(raw) > self.max_response_bytes:
                    raise GenRankAPIError(status, "RESPONSE_TOO_LARGE")
                body = json.loads(raw.decode("utf-8"))
                if not isinstance(body, dict):
                    raise GenRankAPIError(status, "INVALID_JSON_OBJECT")
                payload = {
                    "etag": response_headers.get("ETag"),
                    "body": body,
                    "cached_at": int(time.time()),
                }
                self.cache_dir.mkdir(parents=True, exist_ok=True)
                temp_path = cache_path.with_suffix(".tmp")
                temp_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
                os.replace(temp_path, cache_path)
                return body
            except HTTPError as exc:
                if exc.code == 304:
                    if cached and "body" in cached:
                        return cached["body"]
                    raise GenRankAPIError(304, "NOT_MODIFIED_WITHOUT_CACHE") from None
                code = "HTTP_ERROR"
                try:
                    error_body = json.loads(exc.read(4096).decode("utf-8"))
                    code = str(error_body.get("code", code))[:80]
                except (ValueError, UnicodeDecodeError, AttributeError):
                    pass
                retry_after = exc.headers.get("Retry-After") if exc.headers else None
                if attempt == 0 and exc.code in (429, 503) and retry_after and code != "QUOTA_EXCEEDED":
                    try:
                        delay = float(retry_after)
                    except ValueError:
                        delay = None
                    if delay is not None and delay >= 0:
                        if delay > self.max_retry_wait_seconds:
                            raise GenRankAPIError(
                                exc.code, "RETRY_AFTER_TOO_LONG", retry_after=delay
                            ) from None
                        self.sleep(delay)
                        continue
                raise GenRankAPIError(exc.code, code, retry_after=retry_after) from None
            except (URLError, TimeoutError):
                raise GenRankAPIError(0, "NETWORK_ERROR") from None
            except (UnicodeDecodeError, json.JSONDecodeError):
                raise GenRankAPIError(200, "INVALID_JSON") from None
        raise GenRankAPIError(503, "RETRY_EXHAUSTED")
