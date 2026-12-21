"""Provider-neutral, bounded LLM client for AI POISON.

The default backend is deterministic mock mode. The OpenAI-compatible backend
uses only the Python standard library and reads credentials from environment
variables; secrets are never written to repository files or logs.
"""
from __future__ import annotations

import json
import os
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


class ModelClientError(RuntimeError):
    pass


class ModelClient:
    def __init__(self, config: dict[str, Any] | None = None):
        self.config = config or {}
        self.provider = os.getenv("AI_POISON_MODEL_PROVIDER", self.config.get("provider", "mock")).lower()
        self.model = os.getenv("AI_POISON_MODEL", self.config.get("model", "mock-planner"))
        self.base_url = os.getenv("AI_POISON_API_BASE", self.config.get("api_base", "")).rstrip("/")
        self.api_key = os.getenv("AI_POISON_API_KEY", "")
        self.timeout = min(max(int(self.config.get("timeout_seconds", 30)), 3), 90)
        self.max_output_tokens = min(max(int(self.config.get("max_output_tokens", 900)), 100), 2000)

    def generate(self, system_prompt: str, user_prompt: str) -> str:
        if self.provider == "mock":
            return self._mock_response(user_prompt)
        if self.provider not in ("openai_compatible", "openai"):
            raise ModelClientError(f"Unsupported model provider: {self.provider}")
        if not self.api_key:
            raise ModelClientError("AI_POISON_API_KEY is required for the selected provider.")
        if not self.base_url:
            raise ModelClientError("AI_POISON_API_BASE is required for the selected provider.")

        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": 0.1,
            "max_tokens": self.max_output_tokens,
            "response_format": {"type": "json_object"},
        }
        request = Request(
            self.base_url + "/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": "Bearer " + self.api_key,
            },
            method="POST",
        )
        try:
            with urlopen(request, timeout=self.timeout) as response:
                raw = response.read(256_001)
        except HTTPError as exc:
            raise ModelClientError(f"Model API returned HTTP {exc.code}.") from exc
        except (URLError, TimeoutError) as exc:
            raise ModelClientError(f"Model API request failed: {type(exc).__name__}.") from exc
        if len(raw) > 256_000:
            raise ModelClientError("Model API response exceeded the 256 KB limit.")
        try:
            envelope = json.loads(raw.decode("utf-8"))
            content = envelope["choices"][0]["message"]["content"]
        except (UnicodeDecodeError, json.JSONDecodeError, KeyError, IndexError, TypeError) as exc:
            raise ModelClientError("Model API returned an unexpected response shape.") from exc
        if not isinstance(content, str) or not content.strip():
            raise ModelClientError("Model API returned empty content.")
        return content

    @staticmethod
    def _mock_response(user_prompt: str) -> str:
        try:
            payload = json.loads(user_prompt)
            proposal = payload["proposal"]
        except (json.JSONDecodeError, KeyError, TypeError) as exc:
            raise ModelClientError("Mock planner received an invalid task payload.") from exc
        files = proposal.get("suggested_files", [])
        result = {
            "task_id": proposal["id"],
            "objective": proposal["title"],
            "rationale": proposal["reason"],
            "files": files,
            "acceptance_criteria": [
                "The proposed change is limited to the listed files.",
                "Relevant automated tests pass.",
                "No secrets or unrelated files are introduced."
            ],
            "risk": "low" if proposal.get("priority") == "LOW" else "medium",
            "status": "READY_FOR_CODER",
        }
        return json.dumps(result, ensure_ascii=False)
