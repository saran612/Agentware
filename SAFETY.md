# SAFETY.md

All guardrails are enforced in code, never only in the prompt.

1. **Tool Tiers**: `READ`, `SANDBOX_WRITE`, `EXTERNAL_WRITE`. Destructive actions (`merge_pr`, `push_to_main`, `force_push`, `delete_branch`, `deploy`) are not registered tools; requests for them are blocked and logged.
2. **Policy Engine**: Enforces tool allowlist, path scope (no path traversal, no symlink escape, no `.git/` or `.github/workflows/` writes), diff size cap (16KB), `ci-medic/*` branch naming, and per-run external-write budget (max 1 PR, 2 comments). Fail-closed on any policy error.
3. **Untrusted Content**: Logs, commit messages, PR text, and file contents are wrapped as `<untrusted_data>` and checked for prompt injection; hits are stripped and logged.
4. **Secrets**: Tokens/keys are redacted from LLM inputs, logs, and trace files. Startup fails if secrets appear in config templates.
5. **Sandbox**: Uses Docker (`--network none`, only work dir writable) when available; falls back to timed `subprocess` when Docker is absent, recording `"sandbox": "subprocess"` in the trace.
6. **Kill Switch & Audit**: `POST /kill`, `SIGINT`, or `touch KILL` cancels pending asyncio tasks, cleans up the sandbox, and writes a `KILLED` event. Traces are append-only hash-chained JSONL (`ci-medic verify <trace>`).
