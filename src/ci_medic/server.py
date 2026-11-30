"""FastAPI webhook and monitoring server."""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI

app = FastAPI(title="CI-Medic", version="0.1.0")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/webhook/github")
def github_webhook(payload: dict[str, Any]) -> dict[str, Any]:
    action = payload.get("action")
    wf = payload.get("workflow_run", {})
    conclusion = wf.get("conclusion")
    run_id = wf.get("id")
    if action == "completed" and conclusion == "failure":
        return {"accepted": True, "workflow_run_id": run_id}
    return {"accepted": False, "reason": "not_a_failed_workflow_run"}
