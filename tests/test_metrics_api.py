"""Tests for /metrics/* endpoints including empty-data cases."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from backend.server import app

client = TestClient(app)


def test_metrics_endpoints_with_data():
    for ep in [
        "/metrics/summary",
        "/metrics/timeseries",
        "/metrics/runs",
        "/metrics/llm",
        "/metrics/policy",
        "/metrics/harness",
        "/metrics/skills",
    ]:
        r = client.get(ep)
        assert r.status_code == 200, f"{ep} failed: {r.status_code}"


def test_metrics_empty_data(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    r = client.get("/metrics/summary")
    assert r.status_code == 200
    assert r.json()["total_runs"] == 0
    assert client.get("/metrics/runs").json()["runs"] == []
