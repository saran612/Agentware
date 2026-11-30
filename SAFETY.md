# SAFETY.md

All guardrails are enforced in code, never only in the prompt.

1. **Tool Tiers**: READ, SANDBOX-WRITE, EXTERNAL-WRITE. Destructive actions (merge, push to main, delete branch, force push, deploy) are not registered tools.
2. **Policy Engine**: Enforces tool allowlist, path scope (no `.git` or `.github/workflows` edits), diff size cap, `ci-medic/*` branch naming, and per-run external-write budget (max 1 PR, 2 comments). Fail-closed.
3. **Untrusted Content**: Logs, commit messages, PR text, and file contents are wrapped as data and checked for prompt injection.
4. **Secrets**: Tokens/keys are redacted from LLM inputs and trace logs.
5. **Dry-Run Default**: External writes default to dry-run in `make demo` against fixtures.
6. **Kill Switch**: `POST /kill`, `SIGINT`, or `touch KILL` cancels pending tool calls, tears down the sandbox, and writes a `KILLED` event.
