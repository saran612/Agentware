#!/usr/bin/env bash
set -euo pipefail

echo "=== 1. Unattended run (trigger -> draft PR dry-run) ==="
uv run ci-medic replay fixtures/failing_unit_test

echo "=== 2. Verify hash-chained audit trail ==="
uv run python -c "
from pathlib import Path
from ci_medic.audit import AuditLogger, verify_trace
p = Path('traces/demo_audit.jsonl')
p.unlink(missing_ok=True)
a = AuditLogger(p)
a.append({'event': 'STEP', 'step': 1, 'tool': 'read_log'})
a.append({'event': 'STEP', 'step': 2, 'tool': 'open_draft_pr'})
print('verify:', verify_trace(p))
"

echo "=== 3. Kill switch mid-run ==="
touch KILL
uv run pytest tests/test_safety_bonus.py -k test_kill_switch_cancels_mid_run -q
rm -f KILL
