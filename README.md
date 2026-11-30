# CI-Medic

Unattended incident-response agent for failed GitHub Actions `workflow_run` events. It fetches logs, classifies the failure, finds the likely culprit commit, reproduces in a sandbox, proposes a fix, verifies it by re-running tests, and opens a **draft PR** (`ci-medic/*`) or escalates with a written incident summary.

## 15-Minute Setup (Clean Clone)

```bash
git clone <repo-url> && cd Agentware
uv sync --extra dev
cp .env.example .env
make test
```

## Modes & Environment Variables

- `CI_MEDIC_LLM_BACKEND`: `mock` (default, offline), `anthropic`, or `ollama`
- `CI_MEDIC_ANTHROPIC_MODEL`: default `claude-sonnet-4-20250514` (requires `ANTHROPIC_API_KEY`)
- `CI_MEDIC_OLLAMA_MODEL`: default `llama3.1` (uses `CI_MEDIC_OLLAMA_BASE_URL=http://localhost:11434`)
- `CI_MEDIC_DRY_RUN`: `true` (default; writes draft PRs to `traces/dry_run_pr_<id>.json`)
- `CI_MEDIC_MAX_STEPS=6`, `CI_MEDIC_MAX_REPAIR_ATTEMPTS=3`, `CI_MEDIC_WALL_CLOCK_SECONDS=600`, `CI_MEDIC_TOKEN_BUDGET=50000`

## Known Limits

- **No live LLM key/server in build environment**: `ANTHROPIC_API_KEY` and a local Ollama server were unavailable during verification, so `AnthropicLLM` and `OllamaLLM` were verified via `httpx.MockTransport` rather than live API calls.
- **Mock-mode real-outcome scoring**: In offline `mock` mode, `failing_unit_test` and `import_error` fail `score.py` because `MockLLM` replays recorded steps without mutating the sandbox repo.
- **Docker unavailable**: Sandbox execution fell back to timed `subprocess` (`"sandbox": "subprocess"`).
