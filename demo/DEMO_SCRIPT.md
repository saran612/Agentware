# 3-Minute Demo Script

1. **0:00–0:45 — Problem & Guardrails**: Show `SAFETY.md` and `tests/test_policy.py` (15+ policy checks).
2. **0:45–1:45 — Unattended Run**: Run `bash scripts/demo.sh` (uses `GeminiLLM` when `GEMINI_API_KEY` is set, or `MockLLM` fallback with no key).
3. **1:45–2:30 — Kill Switch Mid-Run**: `scripts/demo.sh` triggers `KILL` mid-run and verifies `KILLED` event in trace.
4. **2:30–3:00 — Audit Verification**: `ci-medic verify traces/demo_audit.jsonl` proves hash-chain tamper detection.
