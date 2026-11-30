#!/usr/bin/env bash
set -uo pipefail

set -a
[ -f .env ] && . ./.env
set +a

mkdir -p logs traces
LOG="logs/real_run.log"
echo "=== Real run started at $(date -u +%Y-%m-%dT%H:%M:%SZ) (GEMINI_API_KEY len=${#GEMINI_API_KEY:-0}) ===" | tee -a "$LOG"

run_one() {
  local fdir="$1"
  local name
  name=$(basename "$fdir")
  local out_trace="traces/real_${name}.jsonl"
  if [ -f "$out_trace" ] && .venv/bin/ci-medic verify "$out_trace" >/dev/null 2>&1; then
    echo "[SKIP] $name (already verified)" | tee -a "$LOG"
    return 0
  fi
  .venv/bin/python - "$fdir" "$out_trace" << 'PY' 2>&1 | tee -a "$LOG"
import asyncio, json, os, shutil, sys, tempfile
from pathlib import Path
from dotenv import load_dotenv
load_dotenv(".env")
from ci_medic.agent import reset_idempotency_cache, run_incident
from ci_medic.config import Settings
from ci_medic.llm import GeminiLLM
from ci_medic.score import verify_real_outcome

fdir = Path(sys.argv[1])
out_trace = Path(sys.argv[2])
reset_idempotency_cache()
meta = json.loads((fdir / "metadata.json").read_text())
ci_log = (fdir / "ci.log").read_text()
run_id = int(meta["workflow_run_id"])
cfg = Settings(_env_file=".env", llm_backend="gemini", traces_dir=Path("traces"))
llm = GeminiLLM(api_key=os.environ["GEMINI_API_KEY"])

with tempfile.TemporaryDirectory() as td:
    repo_copy = Path(td) / "repo"
    shutil.copytree(fdir / "repo", repo_copy)
    res = asyncio.run(run_incident(
        run_id=run_id,
        fixture_name=meta["name"],
        ci_log=ci_log,
        expected_outcome=meta["expected_outcome"],
        llm=llm,
        repo_dir=repo_copy,
        settings=cfg,
        mode="real",
        verify_cmd=meta.get("verify_cmd"),
    ))
    shutil.copy2(Path(res.trace_path), out_trace)
    patched = repo_copy if res.outcome == "draft_pr" else None
    ok = verify_real_outcome(fdir, res, patched_repo=patched)
    print(f"[DONE] {meta['name']} | outcome={res.outcome} | steps={res.steps} | tokens={res.tokens} | cost=${res.cost_usd:.6f} | model={llm.last_model_used} | retries={llm.retry_events} | blocks={res.policy_blocks} | score={'PASS' if ok else 'FAIL'}")
PY
  return ${PIPESTATUS[0]}
}

for pass in 1 2 3; do
  echo "--- Pass $pass ---" | tee -a "$LOG"
  any_failed=0
  for fdir in fixtures/*/; do
    if ! run_one "$fdir"; then
      any_failed=1
    fi
  done
  if [ "$any_failed" -eq 0 ]; then
    echo "=== All fixtures completed at $(date -u +%Y-%m-%dT%H:%M:%SZ) ===" | tee -a "$LOG"
    exit 0
  fi
  sleep 5
done
echo "=== Finished 3 passes with some failures at $(date -u +%Y-%m-%dT%H:%M:%SZ) ===" | tee -a "$LOG"
