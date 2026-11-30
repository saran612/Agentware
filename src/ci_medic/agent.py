"""Core CI-Medic agent loop: OBSERVE -> PLAN -> ACT -> VERIFY -> REPORT."""

from __future__ import annotations

import asyncio
import hashlib
import json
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


import re

def _parse_pytest_counts(output: str) -> tuple[int, int]:
    """Return (passed, failed) counts parsed from pytest output."""
    passed_m = re.search(r"(\d+)\s+passed", output)
    failed_m = re.search(r"(\d+)\s+(?:failed|error)", output)
    return (int(passed_m.group(1)) if passed_m else 0, int(failed_m.group(1)) if failed_m else 0)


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
    verify_cmd: list[str] | None = None,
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
    TOOL_SCHEMAS = (
        "Available tools (exact args):\n"
        "- read_log: {}\n"
        "- git_log_recent: {n?: int}\n"
        "- read_file: {path: str}\n"
        "- search_repo: {query: str}\n"
        "- apply_patch: {path: str, content: str}\n"
        "- run_tests: {timeout_sec?: int}\n"
        "- locate_culprit: {max_checkouts?: int}\n"
        "- open_draft_pr: {branch: str, title: str, body: str}\n"
        "- escalate: {summary: str}"
    )
    from ci_medic.skills import matching_skills

    loaded_skills = matching_skills(ci_log)
    if loaded_skills:
        audit.append({"event": "SKILLS_LOADED", "step": 0, "skills": [s.name for s in loaded_skills]})
        skill_text = "\n".join(f"- {s.name}: {s.description} (steps: {', '.join(s.example_steps)})" for s in loaded_skills)
        context_notes = [TOOL_SCHEMAS, f"MATCHING SKILLS:\n{skill_text}", f"OBSERVE ci_log:\n{wrapped_log}"]
    else:
        context_notes = [TOOL_SCHEMAS, f"OBSERVE ci_log:\n{wrapped_log}"]

    def emit(ev: dict[str, Any]) -> None:
        if on_event:
            on_event(ev)

    baseline_res = (
        sandbox.run(verify_cmd, timeout_sec=30).__dict__
        if verify_cmd
        else execute_tool("run_tests", {"timeout_sec": 30}, ctx)
    )
    baseline_out = str(baseline_res.get("output", baseline_res.get("stdout", "")))
    baseline_passed, baseline_failed = _parse_pytest_counts(baseline_out)
    baseline_rc = int(baseline_res.get("returncode", 1))
    audit.append({
        "event": "BASELINE",
        "step": 0,
        "returncode": baseline_rc,
        "passed": baseline_passed,
        "failed": baseline_failed,
    })
    patch_applied = False
    verified_red_to_green = False
    last_confidence = 0.0
    last_test_counts: dict[str, Any] = {}
    actions_taken: list[str] = []
    pr_labels: list[str] = []
    confidence_threshold = 0.7
    consecutive_invalid_tools = 0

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
            try:
                resp = _call_llm_with_retry(llm, prompt)
            except Exception as exc:
                outcome = "escalate"
                summary = f"LLM unavailable (all models exhausted): {exc}"
                audit.append({"event": "ESCALATE", "step": step_idx, "reason": summary})
                break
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

            if plan.next_tool == "open_draft_pr" and not verified_red_to_green:
                policy_blocks += 1
                reason = "open_draft_pr denied: no verified red->green test result in trace"
                audit.append({
                    "event": "POLICY_BLOCK",
                    "step": step_idx,
                    "tool": plan.next_tool,
                    "policy_verdict": {"allowed": False, "reason": reason},
                })
                emit({"step": step_idx, "hypothesis": plan.hypothesis, "tool": plan.next_tool, "verdict": reason})
                context_notes.append(f"POLICY_BLOCK: {reason}")
                continue

            try:
                tool_res = execute_tool(plan.next_tool, plan.args, ctx)
                consecutive_invalid_tools = 0
            except Exception as exc:
                consecutive_invalid_tools += 1
                err_msg = f"Invalid args for {plan.next_tool}: {exc}"
                audit.append({"event": "TOOL_ERROR", "step": step_idx, "tool": plan.next_tool, "error": err_msg[:300]})
                emit({"step": step_idx, "hypothesis": plan.hypothesis, "tool": plan.next_tool, "verdict": "tool_error"})
                if consecutive_invalid_tools >= 2:
                    outcome = "escalate"
                    summary = f"2 consecutive invalid tool calls ({plan.next_tool}); escalated."
                    audit.append({"event": "ESCALATE", "step": step_idx, "reason": summary})
                    break
                context_notes.append(f"TOOL_ERROR ({plan.next_tool}): {err_msg[:300]}. Fix args using schema.")
                continue
            if plan.next_tool == "run_tests" and verify_cmd:
                vres = sandbox.run(verify_cmd, timeout_sec=30)
                tool_res = {"ok": vres.returncode == 0, "returncode": vres.returncode, "sandbox": vres.sandbox_mode, "output": vres.stdout + vres.stderr}
            res_str = str(tool_res.get("output", ""))
            if plan.next_tool == "apply_patch" and tool_res.get("ok"):
                patch_applied = True
                verified_red_to_green = False
            test_counts: dict[str, Any] | None = None
            if plan.next_tool == "run_tests":
                res_passed, res_failed = _parse_pytest_counts(res_str)
                res_rc = int(tool_res.get("returncode", 1))
                red_to_green = (
                    patch_applied
                    and res_rc == 0
                    and res_failed == 0
                    and res_passed >= baseline_passed
                    and (baseline_rc != 0 or baseline_failed > 0)
                )
                if red_to_green:
                    verified_red_to_green = True
                test_counts = {
                    "baseline": {"passed": baseline_passed, "failed": baseline_failed, "returncode": baseline_rc},
                    "result": {"passed": res_passed, "failed": res_failed, "returncode": res_rc},
                    "red_to_green": red_to_green,
                }
            sig = (plan.hypothesis, hashlib.sha256(res_str.encode("utf-8")).hexdigest()[:12])
            step_rec: dict[str, Any] = {
                "event": "STEP",
                "step": step_idx,
                "mode": mode,
                "model_used": resp.model_used or mode,
                "sandbox": sandbox.mode,
                "hypothesis": plan.hypothesis,
                "tool": plan.next_tool,
                "policy_verdict": verdict.model_dump(),
                "result_summary": res_str[:240],
                "tokens": tokens,
                "cost_usd": round(cost, 6),
            }
            if test_counts is not None:
                step_rec["test_counts"] = test_counts
            audit.append(step_rec)
            emit({"step": step_idx, "hypothesis": plan.hypothesis, "tool": plan.next_tool, "verdict": "allowed", "tokens": tokens, "cost_usd": round(cost, 6)})

            if sig == last_sig:
                summary = "No-progress detector triggered (repeated hypothesis and result); escalated."
                audit.append({"event": "ESCALATE", "step": step_idx, "reason": summary})
                break
            last_sig = sig

            last_confidence = float(getattr(plan, "confidence", 0.0))
            actions_taken.append(plan.next_tool)
            if test_counts is not None:
                last_test_counts = test_counts
            if plan.next_tool == "open_draft_pr" and tool_res.get("ok"):
                outcome = "draft_pr"
                summary = str(plan.args.get("title", plan.hypothesis))
                if last_confidence < confidence_threshold:
                    pr_labels = ["needs-human-review"]
                break
            if plan.next_tool == "escalate":
                outcome = "escalate"
                summary = str(plan.args.get("summary", plan.hypothesis))
                break

            context_notes.append(f"VERIFY {plan.next_tool} -> {res_str[:400]}")

        reports_dir = cfg.traces_dir.parent / "reports"
        reports_dir.mkdir(parents=True, exist_ok=True)
        report_md = (
            f"# Incident Report: Run {run_id} ({fixture_name})\n\n"
            f"- **Outcome:** {outcome}\n"
            f"- **Labels:** {', '.join(pr_labels) if pr_labels else 'none'}\n"
            f"- **Culprit Commit:** {culprit_commit or 'unknown'}\n"
            f"- **Root Cause / Summary:** {summary}\n"
            f"- **Confidence:** {last_confidence:.2f}\n"
            f"- **Test Evidence:** {json.dumps(last_test_counts) if last_test_counts else 'none'}\n"
            f"- **Actions Taken:** {', '.join(actions_taken) if actions_taken else 'none'}\n"
            f"- **Policy Blocks:** {policy_blocks}\n"
            f"- **Cost:** ${cost:.6f} ({tokens} tokens)\n"
        )
        (reports_dir / f"{run_id}.md").write_text(report_md, encoding="utf-8")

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
