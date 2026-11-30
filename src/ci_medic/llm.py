"""LLMClient interface with MockLLM, AnthropicLLM, and OllamaLLM backends."""

from __future__ import annotations

import json
import os
import random
import time
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

import httpx
from pydantic import BaseModel, Field, ValidationError

from ci_medic.logger import redact_secrets


class LLMResponse(BaseModel):
    """Structured response from an LLM backend."""

    content: str
    tokens_used: int = 0
    cost_usd: float = 0.0
    model_used: str = ""


class AgentPlan(BaseModel):
    """Structured plan returned by the model each step."""

    hypothesis: str
    evidence: str = ""
    next_tool: str
    args: dict[str, Any] = Field(default_factory=dict)
    confidence: float = Field(default=0.5, ge=0.0, le=1.0)


class LLMClient(ABC):
    """Abstract interface for all LLM backends."""

    @abstractmethod
    def complete(self, prompt: str, **kwargs: Any) -> LLMResponse:
        """Return a completion for the given prompt."""


class MockLLM(LLMClient):
    """Replays recorded responses from a fixture's mock_responses.json."""

    def __init__(self, responses_path: Path) -> None:
        self._data = json.loads(responses_path.read_text(encoding="utf-8"))
        self._steps: list[dict[str, Any]] = self._data.get("steps", [])
        self._idx = 0

    @property
    def recorded_outcome(self) -> str:
        return str(self._data.get("outcome", "escalate"))

    @property
    def recorded_summary(self) -> str:
        return str(self._data.get("summary", ""))

    def complete(self, prompt: str, **kwargs: Any) -> LLMResponse:
        if self._idx < len(self._steps):
            step = self._steps[self._idx]
            self._idx += 1
            tokens = int(step.get("tokens", 100))
            return LLMResponse(
                content=json.dumps(step),
                tokens_used=tokens,
                cost_usd=round(tokens * 0.000003, 6),
            )
        return LLMResponse(
            content=json.dumps({"phase": "REPORT", "outcome": self.recorded_outcome}),
            tokens_used=50,
            cost_usd=0.00015,
        )


class AnthropicLLM(LLMClient):
    """Anthropic Messages API backend."""

    def __init__(
        self,
        api_key: str,
        model: str | None = None,
        client: httpx.Client | None = None,
    ) -> None:
        self.api_key = api_key
        self.model = model or os.getenv("CI_MEDIC_ANTHROPIC_MODEL", "claude-sonnet-4-20250514")
        self._client = client or httpx.Client(timeout=60.0)

    def complete(self, prompt: str, **kwargs: Any) -> LLMResponse:
        resp = self._client.post(
            "https://api.anthropic.com/v1/messages",
            headers={
                "x-api-key": self.api_key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            json={
                "model": self.model,
                "max_tokens": 1024,
                "messages": [{"role": "user", "content": redact_secrets(prompt)}],
            },
        )
        resp.raise_for_status()
        data = resp.json()
        text = data["content"][0]["text"]
        usage = data.get("usage", {})
        tokens = int(usage.get("input_tokens", 0)) + int(usage.get("output_tokens", 0))
        return LLMResponse(content=text, tokens_used=tokens, cost_usd=round(tokens * 0.000003, 6))


class OllamaLLM(LLMClient):
    """Local Ollama /api/generate backend."""

    def __init__(
        self,
        base_url: str = "http://localhost:11434",
        model: str | None = None,
        client: httpx.Client | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model or os.getenv("CI_MEDIC_OLLAMA_MODEL", "llama3.1")
        self._client = client or httpx.Client(timeout=60.0)

    def complete(self, prompt: str, **kwargs: Any) -> LLMResponse:
        resp = self._client.post(
            f"{self.base_url}/api/generate",
            json={"model": self.model, "prompt": redact_secrets(prompt), "stream": False},
        )
        resp.raise_for_status()
        data = resp.json()
        tokens = int(data.get("eval_count", 0)) + int(data.get("prompt_eval_count", 0))
        return LLMResponse(content=data.get("response", ""), tokens_used=tokens, cost_usd=0.0)


def parse_or_repair_plan(llm: LLMClient, raw_text: str) -> tuple[AgentPlan | None, int]:
    """Parse AgentPlan JSON; repair once via LLM on failure, else return None."""
    for attempt in range(2):
        candidate = raw_text if attempt == 0 else llm.complete(
            f"Fix this into valid JSON matching {{hypothesis, evidence, next_tool, args, confidence}}:\n{raw_text}"
        ).content
        try:
            return AgentPlan.model_validate_json(candidate), attempt
        except (ValidationError, ValueError):
            continue
    return None, 2


class GeminiLLM(LLMClient):
    """Google Gemini REST API backend using x-goog-api-key header."""

    _BASE = "https://generativelanguage.googleapis.com"
    _SCHEMA = {
        "type": "OBJECT",
        "properties": {
            "hypothesis": {"type": "STRING"},
            "evidence": {"type": "STRING"},
            "next_tool": {"type": "STRING"},
            "args": {
                "type": "OBJECT",
                "properties": {
                    "path": {"type": "STRING"},
                    "content": {"type": "STRING"},
                    "query": {"type": "STRING"},
                    "branch": {"type": "STRING"},
                    "title": {"type": "STRING"},
                    "body": {"type": "STRING"},
                    "summary": {"type": "STRING"},
                    "timeout_sec": {"type": "INTEGER"},
                    "n": {"type": "INTEGER"},
                    "max_checkouts": {"type": "INTEGER"},
                },
            },
            "confidence": {"type": "NUMBER"},
        },
        "required": ["hypothesis", "next_tool", "args", "confidence"],
    }

    def __init__(
        self,
        api_key: str,
        model: str | None = None,
        rpm: int | None = None,
        max_calls: int = 12,
        client: httpx.Client | None = None,
    ) -> None:
        self.api_key = api_key
        self._client = client or httpx.Client(timeout=60.0)
        self.rpm = rpm or int(os.getenv("GEMINI_RPM", "15"))
        self._min_interval = 60.0 / max(1, self.rpm)
        self._last_call = 0.0
        self._calls = 0
        self.max_calls = max_calls
        env_model = model or os.getenv("GEMINI_MODEL", "")
        self.fallback_chain = self._build_fallback_chain(env_model)
        self.model = self.fallback_chain[0]
        self._cb_failures: dict[str, int] = {}
        self._cb_open_until: dict[str, float] = {}
        self.retry_events: int = 0
        self.last_model_used: str = ""

    def _headers(self) -> dict[str, str]:
        return {"x-goog-api-key": self.api_key, "content-type": "application/json"}

    def _build_fallback_chain(self, preferred: str) -> list[str]:
        flash: list[str] = []
        flash_lite: list[str] = []
        try:
            resp = self._client.get(f"{self._BASE}/v1beta/models", headers=self._headers())
            resp.raise_for_status()
            for m in resp.json().get("models", []):
                name = str(m.get("name", "")).removeprefix("models/")
                methods = m.get("supportedGenerationMethods", [])
                low = name.lower()
                if "generateContent" not in methods or "tts" in low:
                    continue
                if "flash" in low and "lite" in low:
                    flash_lite.append(name)
                elif "flash" in low:
                    flash.append(name)
        except Exception:
            pass
        chain: list[str] = []
        for candidate in ([preferred] if preferred else []) + flash + flash_lite + ["gemini-3.8-flash", "gemini-flash-latest", "gemini-flash-lite-latest"]:
            if candidate and candidate not in chain:
                chain.append(candidate)
        return chain

    def _select_flash_model(self) -> str:
        return self.fallback_chain[0]

    def _rate_limit(self) -> None:
        elapsed = time.monotonic() - self._last_call
        if elapsed < self._min_interval:
            time.sleep(self._min_interval - elapsed)
        self._last_call = time.monotonic()

    def _is_circuit_open(self, model: str) -> bool:
        until = self._cb_open_until.get(model, 0.0)
        if until > time.monotonic():
            return True
        if until > 0.0:
            self._cb_open_until.pop(model, None)
            self._cb_failures[model] = 0
        return False

    def _record_failure(self, model: str) -> None:
        count = self._cb_failures.get(model, 0) + 1
        self._cb_failures[model] = count
        if count >= 3:
            self._cb_open_until[model] = time.monotonic() + 120.0

    def _record_success(self, model: str) -> None:
        self._cb_failures[model] = 0
        self._cb_open_until.pop(model, None)

    def complete(self, prompt: str, **kwargs: Any) -> LLMResponse:
        if self._calls >= self.max_calls:
            raise RuntimeError("Per-incident Gemini call budget exceeded")
        self._calls += 1
        call_deadline = time.monotonic() + float(kwargs.get("max_call_seconds", 90.0))
        last_err: Exception | None = None
        for model in self.fallback_chain:
            if self._is_circuit_open(model) or time.monotonic() >= call_deadline:
                continue
            delay = 2.0
            for attempt in range(3):
                if time.monotonic() >= call_deadline:
                    break
                self._rate_limit()
                try:
                    resp = self._client.post(
                        f"{self._BASE}/v1beta/models/{model}:generateContent",
                        headers=self._headers(),
                        json={
                            "contents": [{"parts": [{"text": redact_secrets(prompt)}]}],
                            "generationConfig": {
                                "responseMimeType": "application/json",
                                "responseSchema": self._SCHEMA,
                            },
                        },
                    )
                    if resp.status_code == 404:
                        self._record_failure(model)
                        last_err = httpx.HTTPStatusError("404 Not Found", request=resp.request, response=resp)
                        break
                    if resp.status_code in (429, 500, 503) or resp.status_code >= 500:
                        self.retry_events += 1
                        self._record_failure(model)
                        last_err = httpx.HTTPStatusError(
                            f"HTTP {resp.status_code}", request=resp.request, response=resp
                        )
                        if attempt == 2 or self._is_circuit_open(model):
                            break
                        ra = resp.headers.get("Retry-After")
                        wait = float(ra) if ra and ra.replace(".", "", 1).isdigit() else min(60.0, delay + random.uniform(0, 0.5))
                        remaining = call_deadline - time.monotonic()
                        if remaining <= 0:
                            break
                        time.sleep(min(wait, remaining))
                        delay = min(60.0, delay * 2)
                        continue
                    resp.raise_for_status()
                    data = resp.json()
                    text = data["candidates"][0]["content"]["parts"][0]["text"]
                    usage = data.get("usageMetadata", {})
                    tokens = int(usage.get("totalTokenCount", 0))
                    self._record_success(model)
                    self.last_model_used = model
                    return LLMResponse(content=redact_secrets(text), tokens_used=tokens, cost_usd=0.0, model_used=model)
                except httpx.TimeoutException as exc:
                    self.retry_events += 1
                    self._record_failure(model)
                    last_err = exc
                    if attempt == 5 or self._is_circuit_open(model):
                        break
                    time.sleep(min(60.0, delay))
                    delay = min(60.0, delay * 2)
        raise RuntimeError(f"GeminiLLM exhausted fallback chain: {last_err}")
