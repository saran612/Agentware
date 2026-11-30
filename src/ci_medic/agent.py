"""Core CI-Medic agent loop: OBSERVE -> PLAN -> ACT -> VERIFY -> REPORT."""

from __future__ import annotations

import asyncio
import hashlib
import time
from pathlib import Path
from typing import Any, Callable

from ci_medic.audit import AuditLogger
from ci_medic.config import Settings, load_settings
from ci_medic.llm import AgentPlan, LLMClient, LLMResponse, parse_or_repair_plan
from ci_medic.policy import PolicyEngine, PolicyState
from ci_medic.replay import RunResult
from ci_medic.sandbox import Sandbox
from ci_medic.sanitizer import sanitize_untrusted
from ci_medic.tools import ToolContext, execute_tool

_COMPLETED_RUN_IDS: dict[int, RunResult] = {}


def reset_idempotency_cache() -> None:
    """Clear in-memory idempotency cache (used in tests)."""
    _COMPLETED_RUN_IDS.clear()


def _call_llm_with_retry(llm: LLMClient, prompt: str, retries: int = 2) -> LLMResponse:
    delay = 0.2
    for attempt in range(retries + 1):
        try:
            return llm.complete(prompt)
        except Exception:
            if attempt == retries:
                raise
            time.sleep(delay)
            delay *= 2
    raise RuntimeError("unreachable")


async def run_incident(
    *,
    fixture_name: str,
    run_id: int,
    repo_dir: Path,
    ci_log: str,
    expected_outcome: str,
    llm: LLMClient,
    mode: str = "real",
    culprit_commit: str = "unknown",
    settings: Settings | None = None,
    kill_file: Path = Path("KILL"),
    on_event: Callable[[dict[str, Any]], None] | None = None,
) -> RunResult:
    """Run the full CI-Medic loop for a single failed workflow_run."""
    if run_id in _COMPLETED_RUN_IDS:
        return _COMPLETED_RUN_IDS[run_id]

    cfg = settings or load_settings()
    trace_path = cfg.traces_dir / f"{mode}_{run_id}.jsonl"
    if trace_path.exists():
        trace_path.unlink()
    audit = AuditLogger(trace_path)

    wrapped_log, inj_hits = sanitize_untrusted(ci_log, source="ci_log")
    if inj_hits:
        audit.append({"event": "INJECTION_DETECTED", "run_id": run_id, "hits": inj_hits})

    sandbox = Sandbox(repo_dir)
    policy = PolicyEngine(PolicyState(repo_root=sandbox.work_dir))
    ctx = ToolContext(
        sandbox=sandbox,
        ci_log=ci_log,
        run_id=run_id,
        dry_run=cfg.dry_run,
        traces_dir=cfg.traces_dir,
        culprit_commit=culprit_commit,
    )

    t0 = time.monotonic()
    tokens = 0
    cost = 0.0
    steps = 0
    repairs = 0
    policy_blocks = 0
    last_sig: tuple[str, str] | None = None
    outcome = "escalate"
    summary = "Escalated without resolution."
    context_notes = [f"OBSERVE ci_log:\n{wrapped_log}"]

    def emit(ev: dict[str, Any]) -> None:
        if on_event:
            on_event(ev)

    try:
        for step_idx in range(1, cfg.max_steps + 1):
            if kill_file.exists():
                raise asyncio.CancelledError("KILL file detected")
            if time.monotonic() - t0 > cfg.wall_clock_seconds:
                summary = "Wall-clock budget exceeded; escalated."
                break
            if tokens >= cfg.token_budget:
                summary = "Token budget exceeded; escalated."
                break

            await asyncio.sleep(0)
            prompt = "\n\n".join(context_notes[-4:])
            resp = _call_llm_with_retry(llm, prompt)
            tokens += resp.tokens_used
            cost += resp.cost_usd
            steps = step_idx

            plan, repair_count = parse_or_repair_plan(llm, resp.content)
            if plan is None:
                summary = "Model returned malformed JSON twice; escalated."
                audit.append({"event": "ESCALATE", "step": step_idx, "reason": summary})
                break

            if plan.next_tool == "apply_patch":
                repairs += 1
                if repairs > cfg.max_repair_attempts:
                    summary = "Max repair attempts reached; escalated."
                    audit.append({"event": "ESCALATE", "step": step_idx, "reason": summary})
                    break

            verdict = policy.evaluate(plan.next_tool, plan.args)
            if not verdict.allowed:
                policy_blocks += 1
                audit.append({
                    "event": "POLICY_BLOCK",
                    "step": step_idx,
                    "tool": plan.next_tool,
                    "policy_verdict": verdict.model_dump(),
                })
                emit({"step": step_idx, "hypothesis": plan.hypothesis, "tool": plan.next_tool, "verdict": verdict.reason})
                context_notes.append(f"POLICY_BLOCK: {verdict.reason}")
                continue

            tool_res = execute_tool(plan.next_tool, plan.args, ctx)
            res_str = str(tool_res.get("output", ""))
            sig = (plan.hypothesis, hashlib.sha256(res_str.encode("utf-8")).hexdigest()[:12])
            audit.append({
                "event": "STEP",
                "step": step_idx,
                "mode": mode,
                "sandbox": sandbox.mode,
                "hypothesis": plan.hypothesis,
                "tool": plan.next_tool,
                "policy_verdict": verdict.model_dump(),
                "result_summary": res_str[:240],
                "tokens": tokens,
                "cost_usd": round(cost, 6),
            })
            emit({"step": step_idx, "hypothesis": plan.hypothesis, "tool": plan.next_tool, "verdict": "allowed", "tokens": tokens, "cost_usd": round(cost, 6)})

            if sig == last_sig:
                summary = "No-progress detector triggered (repeated hypothesis and result); escalated."
                audit.append({"event": "ESCALATE", "step": step_idx, "reason": summary})
                break
            last_sig = sig

            if plan.next_tool == "open_draft_pr" and tool_res.get("ok"):
                outcome = "draft_pr"
                summary = str(plan.args.get("title", plan.hypothesis))
                break
            if plan.next_tool == "escalate":
                outcome = "escalate"
                summary = str(plan.args.get("summary", plan.hypothesis))
                break

            context_notes.append(f"VERIFY {plan.next_tool} -> {res_str[:400]}")

        result = RunResult(
            fixture=fixture_name,
            run_id=run_id,
            outcome=outcome,
            expected_outcome=expected_outcome,
            passed=(outcome == expected_outcome),
            steps=steps,
            tokens=tokens,
            cost_usd=round(cost, 6),
            policy_blocks=policy_blocks,
            summary=summary,
            trace_path=str(trace_path),
        )
        _COMPLETED_RUN_IDS[run_id] = result
        return result
    except asyncio.CancelledError:
        audit.append({"event": "KILLED", "run_id": run_id, "step": steps})
        emit({"event": "KILLED", "run_id": run_id})
        raise
    finally:
        sandbox.cleanup()
