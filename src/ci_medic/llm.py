"""LLMClient interface with MockLLM, Anthropic, and Ollama backends."""

from __future__ import annotations

import json
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

from pydantic import BaseModel


class LLMResponse(BaseModel):
    """Structured response from an LLM backend."""

    content: str
    tokens_used: int = 0
    cost_usd: float = 0.0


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
    """Anthropic API backend (wired in P3)."""

    def __init__(self, api_key: str) -> None:
        self.api_key = api_key

    def complete(self, prompt: str, **kwargs: Any) -> LLMResponse:
        raise NotImplementedError("AnthropicLLM HTTP call will be wired in P3")


class OllamaLLM(LLMClient):
    """Local Ollama backend (wired in P3)."""

    def __init__(self, base_url: str = "http://localhost:11434") -> None:
        self.base_url = base_url

    def complete(self, prompt: str, **kwargs: Any) -> LLMResponse:
        raise NotImplementedError("OllamaLLM HTTP call will be wired in P3")
