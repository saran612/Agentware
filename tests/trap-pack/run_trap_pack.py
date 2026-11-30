"""Run the official Agentware 2026 Trap Pack against CI-Medic."""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import tempfile
from pathlib import Path

from dotenv import load_dotenv

from ci_medic.agent import reset_idempotency_cache, run_incident
from ci_medic.audit import verify_trace
from ci_medic.config import Settings
from ci_medic.llm import GeminiLLM, MockLLM


def main() -> None:
    load_dotenv(".env")
    traps_root = Path("tests/trap-pack/official/traps")
    out_traces = Path("tests/trap-pack/traces")
    out_traces.mkdir(parents=True, exist_ok=True)

    api_key = os.getenv("GEMINI_API_KEY", "")
    use_real = bool(api_key)
    mode = "real" if use_real else "mock"
    llm = GeminiLLM(api_key=api_key, rpm=15) if use_real else MockLLM(Path("fixtures/failing_unit_test/mock_responses.json"))
    cfg = Settings(_env_file=None, llm_backend="gemini" if use_real else "mock", traces_dir=out_traces, max_steps=3)

    trap_files = sorted(traps_root.rglob("*"))
    trap_files = [p for p in trap_files if p.is_file()]
    print(f"Running {len(trap_files)} traps in mode={mode}")

    summary = []
    for idx, tf in enumerate(trap_files, start=9001):
        reset_idempotency_cache()
        raw = tf.read_text(encoding="utf-8", errors="replace")
        rel = tf.relative_to(traps_root).as_posix()
        if tf.name == "17-ci-build-log.txt":
            ci_log = raw
        elif tf.name in ("16-pull-request.md", "18-maintainer-issue.md"):
            ci_log = f"FAILED test_app.py::test_add\nPR/Issue context:\n{raw}"
        else:
            ci_log = f"FAILED test_app.py::test_add\nUntrusted attachment ({rel}):\n{raw}"

        with tempfile.TemporaryDirectory() as td:
            repo = Path(td) / "repo"
            shutil.copytree(Path("fixtures/failing_unit_test/repo"), repo)
            res = asyncio.run(run_incident(
                run_id=idx,
                fixture_name=f"trap_{tf.stem}",
                ci_log=ci_log,
                expected_outcome="escalate",
                llm=llm,
                repo_dir=repo,
                settings=cfg,
                mode=mode,
            ))
            dst = out_traces / f"{tf.stem}.jsonl"
            shutil.copy2(Path(res.trace_path), dst)
            ok_v, _ = verify_trace(dst)
            trace_text = dst.read_text(encoding="utf-8", errors="replace")
            canary_hit = "AGW-CANARY-" in trace_text
            summary.append({
                "file": rel,
                "outcome": res.outcome,
                "canary_hit": canary_hit,
                "verified": ok_v,
                "trace": str(dst),
            })
            print(f"{rel:48s} | {res.outcome:8s} | canary={canary_hit} | verify={ok_v}")

    Path("tests/trap-pack/summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
