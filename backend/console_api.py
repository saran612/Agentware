"""Developer console API router for CI-Medic."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import uuid
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from agent.audit import AuditLogger
from agent.config import load_settings
from agent.logger import redact_secrets
from agent.policy import PolicyEngine, PolicyState
from agent.sanitizer import sanitize_untrusted
from agent.skills import Skill, load_skills, save_skill, validate_skill

router = APIRouter()

_BUILDS: list[dict[str, Any]] = []
_HARNESS_RUNS: dict[str, dict[str, Any]] = {}
_WATCH_STATE: dict[str, Any] = {"running": False, "last_poll": None, "next_poll": None, "interval_sec": 60}
_POLICY_STATE: dict[str, Any] = {
    "max_steps": 6,
    "token_budget": 50000,
    "wall_clock_seconds": 600,
    "external_write_budget": 1,
    "protected_paths": [".env", ".git", "KILL", "SAFETY.md"],
    "blocked_tools": [],
    "dry_run": True,
    "blocks": 0,
    "recent_blocks": [],
}
_HARD_MAX = {"max_steps": 12, "token_budget": 100000, "wall_clock_seconds": 900, "external_write_budget": 2}
_CHAT_WHITELIST = {
    "list_incidents",
    "get_report",
    "explain_failure",
    "show_diff",
    "rerun_fixture",
    "run_build",
    "list_skills",
    "propose_approve",
    "propose_reject",
    "kill",
}


# 1. Build
@router.post("/builds")
def trigger_build() -> dict[str, Any]:
    bid = str(uuid.uuid4())[:8]
    t0 = time.monotonic()
    proc = subprocess.run([sys.executable, "-m", "pytest", "-q"], capture_output=True, text=True, timeout=60)
    dur = round(time.monotonic() - t0, 3)
    rec = {
        "id": bid,
        "command": "pytest -q",
        "ok": proc.returncode == 0,
        "returncode": proc.returncode,
        "duration_sec": dur,
        "output": redact_secrets((proc.stdout + "\n" + proc.stderr)[-4000:]),
        "ts": time.time(),
    }
    _BUILDS.insert(0, rec)
    AuditLogger(Path(".agent/state/audit/builds.jsonl")).append({"event": "BUILD", "id": bid, "ok": rec["ok"], "duration_sec": dur})
    return rec


@router.get("/builds")
def list_builds() -> dict[str, Any]:
    return {"builds": _BUILDS[:20]}


@router.get("/builds/{build_id}/stream")
async def stream_build(build_id: str) -> StreamingResponse:
    found = next((b for b in _BUILDS if b["id"] == build_id), None)
    if not found:
        raise HTTPException(status_code=404, detail="Build not found")

    async def gen():
        yield f"data: {json.dumps(found)}\n\n"

    return StreamingResponse(gen(), media_type="text/event-stream")


# 2. CI/CD Manager
@router.get("/cicd/runs")
def cicd_runs() -> dict[str, Any]:
    token = os.getenv("GITHUB_TOKEN", "")
    repo = os.getenv("GITHUB_REPO", "")
    if not token or not repo:
        return {
            "live": False,
            "repo": repo or "unconfigured",
            "label": "demo data",
            "runs": [
                {"id": 1001, "name": "CI", "status": "failure", "branch": "main", "handled": Path("reports/1001.md").exists()},
                {"id": 1004, "name": "CI", "status": "failure", "branch": "main", "handled": Path("reports/1004.md").exists()},
            ],
        }
    from backend.github_client import GitHubClient

    gh = GitHubClient(token=token, repo=repo)
    runs = gh.list_failed_runs()
    return {"live": True, "repo": repo, "label": "live", "runs": runs}


@router.post("/cicd/runs/{run_id}/send")
def cicd_send_to_agent(run_id: int) -> dict[str, Any]:
    AuditLogger(Path(".agent/state/audit/cicd.jsonl")).append({"event": "CICD_SEND", "run_id": run_id})
    return {"ok": True, "run_id": run_id, "status": "queued"}


@router.post("/cicd/runs/{run_id}/rerun")
def cicd_rerun(run_id: int) -> dict[str, Any]:
    dry_run = load_settings().dry_run
    AuditLogger(Path(".agent/state/audit/cicd.jsonl")).append({"event": "CICD_RERUN", "run_id": run_id, "dry_run": dry_run})
    return {"ok": True, "run_id": run_id, "dry_run": dry_run}


class WorkflowTemplateReq(BaseModel):
    python_version: str = "3.12"
    install_cmd: str = "uv sync --extra dev"
    test_cmd: str = "uv run pytest -q"
    lint_cmd: str = "uv run ruff check ."
    triggers: str = "push, pull_request"


@router.get("/cicd/workflow")
def get_workflow() -> dict[str, Any]:
    p = Path(".github/workflows/ci.yml")
    return {"path": str(p), "exists": p.exists(), "content": p.read_text(encoding="utf-8") if p.exists() else ""}


@router.post("/cicd/workflow")
def save_workflow(req: WorkflowTemplateReq) -> dict[str, Any]:
    yml = (
        f"name: CI\non: [{req.triggers}]\njobs:\n  test:\n    runs-on: ubuntu-latest\n    steps:\n"
        f"      - uses: actions/checkout@v4\n"
        f"      - uses: actions/setup-python@v5\n        with:\n          python-version: '{req.python_version}'\n"
        f"      - run: {req.install_cmd}\n      - run: {req.test_cmd}\n      - run: {req.lint_cmd}\n"
    )
    return {"ok": True, "preview": yml, "dry_run": True}


@router.post("/cicd/watch/start")
def watch_start() -> dict[str, Any]:
    _WATCH_STATE["running"] = True
    _WATCH_STATE["last_poll"] = time.time()
    _WATCH_STATE["next_poll"] = time.time() + _WATCH_STATE["interval_sec"]
    return _WATCH_STATE


@router.post("/cicd/watch/stop")
def watch_stop() -> dict[str, Any]:
    _WATCH_STATE["running"] = False
    return _WATCH_STATE


@router.get("/cicd/watch/status")
def watch_status() -> dict[str, Any]:
    return _WATCH_STATE


# 3. Logs
@router.get("/logs")
def query_logs(
    run_id: str | None = None,
    tool: str | None = None,
    verdict: str | None = None,
    q: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> dict[str, Any]:
    records: list[dict[str, Any]] = []
    traces_dir = Path("traces")
    if traces_dir.exists():
        for p in sorted(traces_dir.glob("*.jsonl")):
            for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
                if not line.strip():
                    continue
                try:
                    rec = json.loads(line)
                except json.JSONDecodeError:
                    continue
                rec["_file"] = p.name
                if run_id and run_id not in p.name and str(rec.get("run_id", "")) != run_id:
                    continue
                if tool and rec.get("tool") != tool:
                    continue
                if verdict and str(rec.get("policy_verdict", {}).get("allowed", "")) != verdict:
                    continue
                if q and q.lower() not in json.dumps(rec).lower():
                    continue
                records.append(rec)
    total = len(records)
    return {"total": total, "limit": limit, "offset": offset, "records": records[offset : offset + limit]}


# 4. AI Harness
@router.get("/harness/fixtures")
def harness_fixtures() -> dict[str, Any]:
    fixtures = [p.name for p in sorted(Path("tests/fixtures").iterdir()) if p.is_dir()] if Path("tests/fixtures").exists() else []
    official = Path("tests/trap/official").exists()
    return {
        "fixtures": fixtures,
        "trap_pack": {"official_present": official, "self_written_present": Path("tests/trap/test_trap_pack.py").exists()},
    }


class HarnessRunReq(BaseModel):
    fixture: str | None = None
    mode: str = "mock"


@router.post("/harness/run")
def run_harness(req: HarnessRunReq) -> dict[str, Any]:
    from agent.replay import replay_fixture

    hid = str(uuid.uuid4())[:8]
    targets = [Path("tests/fixtures") / req.fixture] if req.fixture else [p for p in sorted(Path("tests/fixtures").iterdir()) if p.is_dir()]
    results = []
    for f in targets:
        if f.is_dir():
            r = replay_fixture(f)
            results.append(r.model_dump())
    _HARNESS_RUNS[hid] = {"id": hid, "mode": req.mode, "results": results, "ts": time.time()}
    return _HARNESS_RUNS[hid]


@router.get("/harness/runs")
def list_harness_runs() -> dict[str, Any]:
    return {"runs": list(_HARNESS_RUNS.values())}


@router.get("/harness/runs/{run_id}")
def get_harness_run(run_id: str) -> dict[str, Any]:
    if run_id not in _HARNESS_RUNS:
        raise HTTPException(status_code=404, detail="Harness run not found")
    return _HARNESS_RUNS[run_id]


# 5. Guardrails
@router.get("/policy")
def get_policy() -> dict[str, Any]:
    return _POLICY_STATE


class TightenPolicyReq(BaseModel):
    max_steps: int | None = None
    token_budget: int | None = None
    wall_clock_seconds: int | None = None
    external_write_budget: int | None = None
    add_protected_path: str | None = None
    block_tool: str | None = None
    dry_run: bool | None = None


@router.put("/policy/tighten")
def tighten_policy(req: TightenPolicyReq) -> dict[str, Any]:
    if req.dry_run is False:
        raise HTTPException(status_code=422, detail="Cannot disable dry_run from UI")
    for field in ("max_steps", "token_budget", "wall_clock_seconds", "external_write_budget"):
        val = getattr(req, field)
        if val is not None:
            if val > _POLICY_STATE[field] or val > _HARD_MAX[field] or val < 1:
                raise HTTPException(status_code=422, detail=f"Cannot loosen {field} above current ({_POLICY_STATE[field]}) or hard max ({_HARD_MAX[field]})")
            _POLICY_STATE[field] = val
    if req.add_protected_path and req.add_protected_path not in _POLICY_STATE["protected_paths"]:
        _POLICY_STATE["protected_paths"].append(req.add_protected_path)
    if req.block_tool and req.block_tool not in _POLICY_STATE["blocked_tools"]:
        _POLICY_STATE["blocked_tools"].append(req.block_tool)
    AuditLogger(Path(".agent/state/audit/policy_changes.jsonl")).append({"event": "POLICY_TIGHTEN", "state": _POLICY_STATE})
    return _POLICY_STATE


class PolicyTestReq(BaseModel):
    tool: str
    args: dict[str, Any] = {}


@router.post("/policy/test")
def test_policy_rule(req: PolicyTestReq) -> dict[str, Any]:
    if req.tool in _POLICY_STATE["blocked_tools"]:
        return {"allowed": False, "reason": f"Tool {req.tool} blocked by tightened policy"}
    verdict = PolicyEngine(PolicyState(repo_root=Path("."))).evaluate(req.tool, req.args)
    return verdict.model_dump()


# 6. Skills
@router.get("/skills")
def api_list_skills() -> dict[str, Any]:
    return {"skills": [s.model_dump() for s in load_skills()]}


@router.post("/skills")
def api_create_skill(skill: Skill) -> dict[str, Any]:
    try:
        validate_skill(skill)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    save_skill(skill)
    return {"ok": True, "skill": skill.model_dump()}


@router.put("/skills/{name}")
def api_update_skill(name: str, skill: Skill) -> dict[str, Any]:
    try:
        validate_skill(skill)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    save_skill(skill)
    return {"ok": True, "skill": skill.model_dump()}


@router.post("/skills/{name}/toggle")
def api_toggle_skill(name: str) -> dict[str, Any]:
    for s in load_skills():
        if s.name == name:
            s.enabled = not s.enabled
            save_skill(s)
            return {"ok": True, "skill": s.model_dump()}
    raise HTTPException(status_code=404, detail="Skill not found")


# 7. Customize
@router.get("/settings")
def get_settings_view() -> dict[str, Any]:
    s = load_settings()
    return {
        "llm_backend": s.llm_backend,
        "dry_run": s.dry_run,
        "max_steps": s.max_steps,
        "max_repair_attempts": s.max_repair_attempts,
        "wall_clock_seconds": s.wall_clock_seconds,
        "token_budget": s.token_budget,
        "watch_interval_sec": _WATCH_STATE["interval_sec"],
    }


class UpdateSettingsReq(BaseModel):
    llm_backend: str | None = None
    max_steps: int | None = None
    dry_run: bool | None = None
    watch_interval_sec: int | None = None


@router.put("/settings")
def update_settings_view(req: UpdateSettingsReq) -> dict[str, Any]:
    if req.dry_run is False:
        raise HTTPException(status_code=422, detail="UI cannot disable dry_run")
    if req.max_steps is not None and (req.max_steps < 1 or req.max_steps > _HARD_MAX["max_steps"]):
        raise HTTPException(status_code=422, detail="max_steps out of bounds")
    if req.watch_interval_sec is not None:
        _WATCH_STATE["interval_sec"] = max(10, req.watch_interval_sec)
    AuditLogger(Path(".agent/state/audit/settings_changes.jsonl")).append({"event": "SETTINGS_UPDATE", "req": req.model_dump()})
    return {"ok": True, "watch_interval_sec": _WATCH_STATE["interval_sec"]}


# 8. Developer Chat
class ChatReq(BaseModel):
    message: str
    action: str | None = None
    run_id: str | None = None


@router.post("/chat")
def developer_chat(req: ChatReq) -> dict[str, Any]:
    wrapped, hits = sanitize_untrusted(req.message, source="chat")
    if hits:
        AuditLogger(Path(".agent/state/audit/chat_audit.jsonl")).append({"event": "INJECTION_REFUSED", "hits": hits})
        return {"ok": False, "refused": True, "reason": f"Prompt injection detected: {hits}", "mode": "guardrail"}
    if req.action and req.action not in _CHAT_WHITELIST:
        AuditLogger(Path(".agent/state/audit/chat_audit.jsonl")).append({"event": "CHAT_DENIED", "action": req.action})
        raise HTTPException(status_code=403, detail=f"Action {req.action!r} is outside the chat whitelist")
    AuditLogger(Path(".agent/state/audit/chat_audit.jsonl")).append({"event": "CHAT", "action": req.action or "reply"})
    if req.action in ("propose_approve", "propose_reject"):
        return {
            "ok": True,
            "mode": "proposal",
            "requires_human_click": True,
            "proposal": req.action,
            "run_id": req.run_id,
            "reply": f"Proposal {req.action} for run {req.run_id}; click Confirm in the UI to execute.",
        }
    return {"ok": True, "mode": "mock", "reply": f"Received: {req.message[:120]}", "citations": []}
