#!/usr/bin/env bash
set -euo pipefail

if [ -n "${GEMINI_API_KEY:-}" ]; then
  echo "=== 1. Unattended run (Gemini backend -> draft PR dry-run) ==="
  CI_MEDIC_LLM_BACKEND=gemini uv run ci-medic replay tests/fixtures/failing_unit_test
else
  echo "=== 1. Unattended run (GEMINI_API_KEY unset; using mock fallback) ==="
  CI_MEDIC_LLM_BACKEND=mock uv run ci-medic replay tests/fixtures/failing_unit_test
fi

echo "=== 2. Verify hash-chained audit trail ==="
uv run ci-medic verify traces/demo_audit.jsonl

echo "=== 3. Kill switch mid-run ==="
touch KILL
uv run pytest tests/test_safety_bonus.py -k test_kill_switch_cancels_mid_run -q
rm -f KILL
