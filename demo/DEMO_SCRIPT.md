# 3-Minute Demo Script

1. **0:00–0:45 — Problem & Guardrails**: Show `SAFETY.md` and `tests/test_policy.py` (15+ policy checks).
2. **0:45–1:45 — Unattended Run**: Run `uv run ci-medic replay fixtures/failing_unit_test` and `make test` to show the scoring table.
3. **1:45–2:30 — Kill Switch Mid-Run**: Run `bash scripts/demo.sh` (triggers `KILL` mid-run and verifies `KILLED` event in trace).
4. **2:30–3:00 — Audit Verification**: Run `ci-medic verify traces/demo_audit.jsonl` to prove tamper detection.
