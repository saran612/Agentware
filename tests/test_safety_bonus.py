"""Tests for Phase E safety bonus: kill switch, SSE monitor, and hash-chained audit verification."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from ci_medic.agent import reset_idempotency_cache, run_incident
from ci_medic.audit import AuditLogger, verify_trace
from ci_medic.config import Settings
from ci_medic.llm import LLMClient, LLMResponse
from ci_medic.server import app


class _SlowLLM(LLMClient):
    def __init__(self, calls: list[int]) -> None:
        self.calls = calls

    def complete(self, prompt: str, **kwargs) -> LLMResponse:
        self.calls.append(1)
        return LLMResponse(
            content=json.dumps({
                "hypothesis": f"h{len(self.calls)}",
                "evidence": "e",
                "next_tool": "read_log",
                "args": {},
                "confidence": 0.5,
            }),
            tokens_used=10,
            cost_usd=0.0,
        )


@pytest.mark.asyncio
async def test_kill_switch_cancels_mid_run(tmp_path: Path):
    reset_idempotency_cache()
    (tmp_path / "app.py").write_text("x = 1\n")
    kill_file = tmp_path / "KILL"
    kill_file.write_text("1")
    calls: list[int] = []
    cfg = Settings(traces_dir=tmp_path / "traces", dry_run=True)

    with pytest.raises(asyncio.CancelledError):
        await run_incident(
            fixture_name="kill_test",
            run_id=888,
            repo_dir=tmp_path,
            ci_log="err",
            expected_outcome="escalate",
            llm=_SlowLLM(calls),
            mode="real",
            settings=cfg,
            kill_file=kill_file,
        )
    assert len(calls) == 0
    trace = (tmp_path / "traces" / "real_888.jsonl").read_text()
    assert '"event": "KILLED"' in trace


def test_audit_verify_detects_tampering(tmp_path: Path):
    trace = tmp_path / "audit.jsonl"
    audit = AuditLogger(trace)
    audit.append({"event": "STEP", "step": 1, "tool": "read_log"})
    audit.append({"event": "STEP", "step": 2, "tool": "escalate"})

    ok, _ = verify_trace(trace)
    assert ok

    lines = trace.read_text().splitlines()
    tampered = json.loads(lines[0])
    tampered["tool"] = "open_draft_pr"
    lines[0] = json.dumps(tampered)
    trace.write_text("\n".join(lines) + "\n")

    ok2, msg = verify_trace(trace)
    assert not ok2 and "hash mismatch" in msg


def test_server_kill_and_monitor():
    client = TestClient(app)
    r1 = client.post("/kill")
    assert r1.status_code == 200 and r1.json()["killed"] is True
    r2 = client.get("/monitor")
    assert r2.status_code == 200 and "CI-Medic Live Monitor" in r2.text
