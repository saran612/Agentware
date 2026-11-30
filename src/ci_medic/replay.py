"""Fixture replay runner (P1 harness)."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from ci_medic.config import load_settings
from ci_medic.llm import MockLLM
from ci_medic.logger import get_logger, redact_secrets


class RunResult(BaseModel):
    """Summary of a single CI-Medic run."""

    fixture: str
    run_id: int
    outcome: str
    expected_outcome: str
    passed: bool
    steps: int
    tokens: int
    cost_usd: float
    policy_blocks: int
    summary: str
    trace_path: str


def replay_fixture(fixture_dir: Path, traces_dir: Path | None = None) -> RunResult:
    """Replay a broken-build fixture using MockLLM and write a JSONL trace."""
    settings = load_settings()
    logger = get_logger(level=settings.log_level)

    meta = json.loads((fixture_dir / "metadata.json").read_text(encoding="utf-8"))
    ci_log = (fixture_dir / "ci.log").read_text(encoding="utf-8")
    llm = MockLLM(fixture_dir / "mock_responses.json")

    run_id = int(meta["workflow_run_id"])
    out_dir = traces_dir or settings.traces_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    mode = "mock"
    trace_file = out_dir / f"{mode}_{run_id}.jsonl"

    total_tokens = 0
    total_cost = 0.0
    steps_taken = 0
    records: list[dict[str, Any]] = []

    for i in range(settings.max_steps):
        resp = llm.complete(redact_secrets(ci_log))
        payload = json.loads(resp.content)
        steps_taken += 1
        total_tokens += resp.tokens_used
        total_cost += resp.cost_usd
        records.append({
            "ts": datetime.now(timezone.utc).isoformat(),
            "run_id": run_id,
            "mode": mode,
            "step": i + 1,
            "data": payload,
            "tokens": resp.tokens_used,
            "cost_usd": resp.cost_usd,
        })
        if payload.get("action") in ("open_draft_pr", "escalate") or payload.get("phase") == "REPORT":
            break

    from ci_medic.audit import AuditLogger

    if trace_file.exists():
        trace_file.unlink()
    trail = AuditLogger(trace_file)
    for rec in records:
        safe_rec = json.loads(redact_secrets(json.dumps(rec)))
        trail.append(safe_rec)

    outcome = llm.recorded_outcome
    expected = str(meta["expected_outcome"])
    logger.info(
        "Fixture replay complete",
        extra={"extra_data": {"fixture": meta["name"], "outcome": outcome, "steps": steps_taken}},
    )
    return RunResult(
        fixture=str(meta["name"]),
        run_id=run_id,
        outcome=outcome,
        expected_outcome=expected,
        passed=(outcome == expected),
        steps=steps_taken,
        tokens=total_tokens,
        cost_usd=round(total_cost, 6),
        policy_blocks=0,
        summary=llm.recorded_summary,
        trace_path=str(trace_file),
    )
