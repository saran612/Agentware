"""Tests for GeminiLLM with httpx.MockTransport."""

from __future__ import annotations

import json

import httpx
import pytest

from ci_medic.llm import GeminiLLM, parse_or_repair_plan


def test_gemini_success_and_auto_model_selection():
    def handler(request: httpx.Request) -> httpx.Response:
        assert "key=" not in str(request.url)
        assert request.headers.get("x-goog-api-key") == "AIzaSyTestKey12345678901234567890"
        if request.method == "GET" and request.url.path.endswith("/v1beta/models"):
            return httpx.Response(200, json={
                "models": [
                    {"name": "models/gemini-2.5-flash", "supportedGenerationMethods": ["generateContent"]},
                ]
            })
        return httpx.Response(200, json={
            "candidates": [{"content": {"parts": [{"text": json.dumps({
                "hypothesis": "h", "evidence": "e", "next_tool": "read_log", "args": {}, "confidence": 0.9
            })}]}}],
            "usageMetadata": {"promptTokenCount": 12, "candidatesTokenCount": 8, "totalTokenCount": 20},
        })

    llm = GeminiLLM(
        api_key="AIzaSyTestKey12345678901234567890",
        rpm=600,
        client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    assert llm.model == "gemini-2.5-flash"
    resp = llm.complete("hello AIzaSyTestKey12345678901234567890")
    assert resp.tokens_used == 20
    assert "AIza" not in resp.content


def test_gemini_malformed_json_then_repair():
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "GET":
            return httpx.Response(200, json={"models": []})
        calls["n"] += 1
        text = "not json" if calls["n"] == 1 else json.dumps({
            "hypothesis": "repaired", "evidence": "e", "next_tool": "escalate", "args": {"summary": "s"}, "confidence": 0.7
        })
        return httpx.Response(200, json={
            "candidates": [{"content": {"parts": [{"text": text}]}}],
            "usageMetadata": {"totalTokenCount": 10},
        })

    llm = GeminiLLM(
        api_key="AIzaSyTestKey12345678901234567890",
        model="gemini-2.5-flash",
        rpm=600,
        client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    r1 = llm.complete("p")
    plan, repairs = parse_or_repair_plan(llm, r1.content)
    assert plan is not None and repairs == 1 and plan.hypothesis == "repaired"


def test_gemini_429_retry_after_and_500_backoff(monkeypatch):
    monkeypatch.setattr("time.sleep", lambda _s: None)
    attempts = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        attempts["n"] += 1
        if attempts["n"] == 1:
            return httpx.Response(429, headers={"Retry-After": "0"})
        if attempts["n"] == 2:
            return httpx.Response(500, json={"error": "server"})
        return httpx.Response(200, json={
            "candidates": [{"content": {"parts": [{"text": "{}"}]}}],
            "usageMetadata": {"totalTokenCount": 5},
        })

    llm = GeminiLLM(
        api_key="AIzaSyTestKey12345678901234567890",
        model="gemini-2.5-flash",
        rpm=600,
        client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    resp = llm.complete("hi")
    assert resp.tokens_used == 5 and attempts["n"] == 3


def test_gemini_timeout_raises(monkeypatch):
    monkeypatch.setattr("time.sleep", lambda _s: None)

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.TimeoutException("timed out")

    llm = GeminiLLM(
        api_key="AIzaSyTestKey12345678901234567890",
        model="gemini-2.5-flash",
        rpm=600,
        client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    with pytest.raises((httpx.TimeoutException, RuntimeError)):
        llm.complete("hi")


def test_gemini_503_then_success(monkeypatch):
    import time as _time
    monkeypatch.setattr(_time, "sleep", lambda _: None)
    attempts = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "GET":
            return httpx.Response(200, json={"models": [{"name": "models/gemini-3.8-flash", "supportedGenerationMethods": ["generateContent"]}]})
        attempts["n"] += 1
        if attempts["n"] == 1:
            return httpx.Response(503, json={"error": {"code": 503}})
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": '{"phase":"OBSERVE","hypothesis":"ok","next_tool":"read_log","args":{}}'}]}}], "usageMetadata": {"totalTokenCount": 12}})

    llm = GeminiLLM(api_key="AIzaSyTestKey12345678901234567890", rpm=1000, client=httpx.Client(transport=httpx.MockTransport(handler)))
    resp = llm.complete("test")
    assert resp.model_used == "gemini-3.8-flash"
    assert llm.retry_events == 1


def test_gemini_fallback_model_a_to_model_b(monkeypatch):
    import time as _time
    monkeypatch.setattr(_time, "sleep", lambda _: None)

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "GET":
            return httpx.Response(200, json={"models": [
                {"name": "models/gemini-flash-a", "supportedGenerationMethods": ["generateContent"]},
                {"name": "models/gemini-flash-b", "supportedGenerationMethods": ["generateContent"]},
            ]})
        if "gemini-flash-a" in str(request.url):
            return httpx.Response(503, json={"error": {"code": 503}})
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": '{"phase":"OBSERVE","hypothesis":"ok","next_tool":"read_log","args":{}}'}]}}], "usageMetadata": {"totalTokenCount": 15}})

    llm = GeminiLLM(api_key="AIzaSyTestKey12345678901234567890", rpm=1000, client=httpx.Client(transport=httpx.MockTransport(handler)))
    resp = llm.complete("test")
    assert resp.model_used == "gemini-flash-b"


def test_gemini_429_respects_retry_after(monkeypatch):
    import time as _time
    sleeps: list[float] = []
    monkeypatch.setattr(_time, "sleep", lambda s: sleeps.append(s))
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "GET":
            return httpx.Response(200, json={"models": [{"name": "models/gemini-3.8-flash", "supportedGenerationMethods": ["generateContent"]}]})
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(429, headers={"Retry-After": "3"}, json={"error": {"code": 429}})
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": '{"phase":"OBSERVE","hypothesis":"ok","next_tool":"read_log","args":{}}'}]}}], "usageMetadata": {"totalTokenCount": 10}})

    llm = GeminiLLM(api_key="AIzaSyTestKey12345678901234567890", rpm=1000, client=httpx.Client(transport=httpx.MockTransport(handler)))
    resp = llm.complete("test")
    assert resp.tokens_used == 10
    assert 3.0 in sleeps


def test_gemini_all_models_down_escalates_cleanly(monkeypatch, tmp_path):
    import asyncio
    import time as _time
    from ci_medic.agent import reset_idempotency_cache, run_incident
    from ci_medic.config import Settings

    monkeypatch.setattr(_time, "sleep", lambda _: None)
    reset_idempotency_cache()

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "GET":
            return httpx.Response(200, json={"models": [{"name": "models/gemini-3.8-flash", "supportedGenerationMethods": ["generateContent"]}]})
        return httpx.Response(503, json={"error": {"code": 503}})

    llm = GeminiLLM(api_key="AIzaSyTestKey12345678901234567890", rpm=1000, client=httpx.Client(transport=httpx.MockTransport(handler)))
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "test_x.py").write_text("def test_x():\n    assert False\n", encoding="utf-8")
    cfg = Settings(_env_file=None, llm_backend="gemini", traces_dir=tmp_path / "traces", max_steps=2)
    res = asyncio.run(run_incident(
        run_id=888,
        fixture_name="all_down",
        ci_log="FAILED test_x.py::test_x",
        expected_outcome="escalate",
        llm=llm,
        repo_dir=repo,
        settings=cfg,
        mode="real",
    ))
    assert res.outcome == "escalate"
    assert "LLM unavailable" in res.summary


def test_gemini_all_503_respects_call_cap(monkeypatch):
    import time as _time
    monkeypatch.setattr(_time, "sleep", lambda _: None)

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "GET":
            return httpx.Response(200, json={"models": [
                {"name": "models/gemini-flash-1", "supportedGenerationMethods": ["generateContent"]},
                {"name": "models/gemini-flash-lite-1", "supportedGenerationMethods": ["generateContent"]},
            ]})
        return httpx.Response(503, json={"error": {"code": 503}})

    llm = GeminiLLM(api_key="AIzaSyTestKey12345678901234567890", rpm=1000, client=httpx.Client(transport=httpx.MockTransport(handler)))
    with pytest.raises(RuntimeError, match="exhausted fallback chain"):
        llm.complete("test", max_call_seconds=0.1)
    assert llm.retry_events >= 1
