"""Tests for Phase E safety bonus: kill switch, SSE monitor, and hash-chained audit verification."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from agent.agent import reset_idempotency_cache, run_incident
from agent.audit import AuditLogger, verify_trace
from agent.config import Settings
from agent.llm import LLMClient, LLMResponse
from backend.server import app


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


def test_dashboard_incidents_approve_reject_kill(tmp_path: Path, monkeypatch):
    from fastapi.testclient import TestClient
    from backend.server import app

    monkeypatch.chdir(tmp_path)
    (tmp_path / "traces/reports").mkdir(parents=True)
    (tmp_path / "traces/reports" / "101.md").write_text("# Report 101\n", encoding="utf-8")

    client = TestClient(app)
    assert client.get("/monitor").status_code == 200
    assert "KILL" in client.get("/monitor").text
    assert client.get("/incidents").json()["incidents"][0]["run_id"] == "101"
    assert "Report 101" in client.get("/reports/101").json()["content"]
    assert client.post("/incidents/101/approve").json()["status"] == "approved"
    assert client.post("/incidents/101/reject").json()["status"] == "rejected"
    assert client.post("/kill").status_code == 200
    (tmp_path / "KILL").unlink(missing_ok=True)


def test_spa_serving_and_audit_verify_endpoints():
    from fastapi.testclient import TestClient
    from backend.server import app

    client = TestClient(app)
    assert client.get("/status").status_code == 200
    assert client.get("/app").status_code == 200
    assert "CI-Medic Dashboard" in client.get("/app").text
    assert client.get("/app/some/spa/route").status_code == 200
    assert client.get("/incidents/1004/verify").status_code == 200
    assert client.get("/incidents/1004/audit").status_code == 200


def test_audit_logger_resume_and_concurrent_appends(tmp_path: Path):
    import concurrent.futures
    from agent.audit import AuditLogger, verify_trace

    p = tmp_path / "chain.jsonl"
    a1 = AuditLogger(p)
    a1.append({"event": "STEP", "step": 1})
    a2 = AuditLogger(p)
    a2.append({"event": "STEP", "step": 2})
    ok, msg = verify_trace(p)
    assert ok, msg

    def worker(i: int) -> None:
        AuditLogger(p).append({"event": "CONC", "step": i})

    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
        list(ex.map(worker, range(3, 11)))
    ok2, msg2 = verify_trace(p)
    assert ok2, msg2


def test_audit_imports_without_fcntl(monkeypatch):
    import importlib
    import sys
    import agent.audit as audit_mod

    monkeypatch.setitem(sys.modules, "fcntl", None)
    reloaded = importlib.reload(audit_mod)
    assert hasattr(reloaded, "AuditLogger")


def test_app_and_all_dist_assets_return_200():
    import re
    from pathlib import Path
    from fastapi.testclient import TestClient
    from backend.server import app

    client = TestClient(app)
    r = client.get("/app")
    assert r.status_code == 200
    assert client.get("/app/").status_code == 200
    html = Path("frontend/dist/index.html").read_text(encoding="utf-8")
    assets = re.findall(r'(?:src|href)="([^"]+)"', html)
    assert len(assets) >= 1
    for url in assets:
        ar = client.get(url)
        assert ar.status_code == 200, f"{url} returned {ar.status_code}"
