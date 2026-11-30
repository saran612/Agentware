"""Metrics API computed from traces/*.jsonl, tests/trap-pack/traces, and .agent/state/audit."""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from fastapi import APIRouter

router = APIRouter(prefix="/metrics", tags=["metrics"])


def _read_traces(mode: str = "all") -> list[tuple[Path, list[dict[str, Any]]]]:
    out: list[tuple[Path, list[dict[str, Any]]]] = []
    for folder in (Path("traces"), Path("tests/trap-pack/traces")):
        if not folder.exists():
            continue
        for p in sorted(folder.glob("*.jsonl")):
            if mode == "real" and not p.name.startswith("real_"):
                continue
            if mode == "mock" and not p.name.startswith("mock_"):
                continue
            recs: list[dict[str, Any]] = []
            for ln in p.read_text(encoding="utf-8", errors="replace").splitlines():
                if ln.strip():
                    try:
                        recs.append(json.loads(ln))
                    except json.JSONDecodeError:
                        pass
            if recs:
                out.append((p, recs))
    return out


@router.get("/summary")
def metrics_summary(mode: str = "all", range: str = "all") -> dict[str, Any]:
    traces = _read_traces(mode)
    outcomes: Counter[str] = Counter()
    total_tokens = 0
    total_cost = 0.0
    policy_blocks = 0
    injection_hits = 0
    red_to_green = 0
    for p, recs in traces:
        out = "escalate"
        tok = 0
        cost = 0.0
        for r in recs:
            tok = max(tok, int(r.get("tokens", 0)))
            cost = max(cost, float(r.get("cost_usd", 0.0)))
            if r.get("event") == "POLICY_BLOCK":
                policy_blocks += 1
            if r.get("event") == "INJECTION_REFUSED":
                injection_hits += 1
            if r.get("test_counts", {}).get("red_to_green"):
                red_to_green += 1
            if r.get("tool") == "open_draft_pr":
                out = "draft_pr"
            elif r.get("event") == "KILLED":
                out = "killed"
        outcomes[out] += 1
        total_tokens += tok
        total_cost += cost
    return {
        "mode": mode,
        "range": range,
        "total_runs": len(traces),
        "outcomes": dict(outcomes),
        "proof_rate": round(red_to_green / max(1, len(traces)), 3),
        "total_tokens": total_tokens,
        "total_cost": round(total_cost, 6),
        "policy_blocks": policy_blocks,
        "injection_hits": injection_hits,
    }


@router.get("/timeseries")
def metrics_timeseries(mode: str = "all", range: str = "all", bucket: str = "day") -> dict[str, Any]:
    traces = _read_traces(mode)
    buckets: dict[str, dict[str, Any]] = defaultdict(lambda: {"bucket": "", "runs": 0, "tokens": 0, "cost": 0.0, "blocks": 0})
    for _, recs in traces:
        ts = str(recs[0].get("ts", ""))[:10] or "unknown"
        b = buckets[ts]
        b["bucket"] = ts
        b["runs"] += 1
        b["tokens"] += max((int(r.get("tokens", 0)) for r in recs), default=0)
        b["cost"] += max((float(r.get("cost_usd", 0.0)) for r in recs), default=0.0)
        b["blocks"] += sum(1 for r in recs if r.get("event") == "POLICY_BLOCK")
    return {"bucket": bucket, "series": sorted(buckets.values(), key=lambda x: x["bucket"])}


@router.get("/runs")
def metrics_runs(mode: str = "all", range: str = "all") -> dict[str, Any]:
    runs = []
    for p, recs in _read_traces(mode):
        steps = max((int(r.get("step", 0)) for r in recs), default=0)
        tokens = max((int(r.get("tokens", 0)) for r in recs), default=0)
        cost = max((float(r.get("cost_usd", 0.0)) for r in recs), default=0.0)
        model = next((r.get("model_used") for r in recs if r.get("model_used")), "-")
        outcome = "draft_pr" if any(r.get("tool") == "open_draft_pr" for r in recs) else "escalate"
        runs.append({
            "id": p.stem,
            "fixture": p.stem.removeprefix("real_").removeprefix("mock_"),
            "mode": "real" if p.name.startswith("real_") else "mock",
            "outcome": outcome,
            "steps": steps,
            "tokens": tokens,
            "cost": round(cost, 6),
            "model": model,
        })
    return {"runs": runs}


@router.get("/llm")
def metrics_llm(mode: str = "all", range: str = "all") -> dict[str, Any]:
    models: dict[str, dict[str, Any]] = defaultdict(lambda: {"model": "", "calls": 0, "success": 0, "errors": 0})
    for _, recs in _read_traces(mode):
        for r in recs:
            m = r.get("model_used")
            if m:
                models[m]["model"] = m
                models[m]["calls"] += 1
                models[m]["success"] += 1
    return {"models": list(models.values())}


@router.get("/policy")
def metrics_policy(mode: str = "all", range: str = "all") -> dict[str, Any]:
    blocked_tools: Counter[str] = Counter()
    verdicts: Counter[str] = Counter()
    for _, recs in _read_traces(mode):
        for r in recs:
            if r.get("event") == "POLICY_BLOCK":
                verdicts["blocked"] += 1
                blocked_tools[str(r.get("tool", "unknown"))] += 1
            elif r.get("event") == "STEP":
                verdicts["allowed"] += 1
    return {"verdicts": dict(verdicts), "blocked_tools": dict(blocked_tools)}


@router.get("/harness")
def metrics_harness(mode: str = "all", range: str = "all") -> dict[str, Any]:
    fixtures_dir = Path("tests/fixtures")
    matrix = []
    if fixtures_dir.exists():
        for fdir in sorted(fixtures_dir.iterdir()):
            if fdir.is_dir():
                matrix.append({
                    "fixture": fdir.name,
                    "real": (Path("traces") / f"real_{fdir.name}.jsonl").exists(),
                    "mock": True,
                })
    return {"matrix": matrix}


@router.get("/skills")
def metrics_skills(mode: str = "all", range: str = "all") -> dict[str, Any]:
    usage: Counter[str] = Counter()
    for _, recs in _read_traces(mode):
        for r in recs:
            if r.get("event") == "SKILLS_LOADED":
                for s in r.get("skills", []):
                    usage[s] += 1
    return {"skills": [{"name": k, "count": v} for k, v in usage.items()]}
