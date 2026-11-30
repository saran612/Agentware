"""LLMClient interface with MockLLM, AnthropicLLM, and OllamaLLM backends."""

from __future__ import annotations

import json
import os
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
