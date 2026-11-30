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

- `CI_MEDIC_LLM_BACKEND`: `gemini` (default), `mock` (offline, no key), `anthropic` (unverified), `ollama` (unverified)
- `GEMINI_API_KEY`: Google Gemini API key (sent in `x-goog-api-key` header, never in URL)
- `GEMINI_MODEL`: optional; auto-selects a Flash-class model via `GET /v1beta/models` (e.g. `gemini-2.5-flash`)
- `GEMINI_RPM`: client-side rate limit (default `15` RPM; free tier, ~3–6 calls per fixture, \$0.00)
- `CI_MEDIC_DRY_RUN`: `true` (default; writes draft PRs to `traces/dry_run_pr_<id>.json`)

## Known Limits

- **No live `GITHUB_TOKEN` / `GITHUB_REPO` in build environment**: `GitHubClient` (`src/ci_medic/github_client.py`) is verified via `httpx.MockTransport` (`tests/test_github_client.py`); live GitHub PR/comment creation is **UNVERIFIED**.
- **Gemini 503s & fallback**: `GeminiLLM` builds a fallback chain from `GET /v1beta/models` with exponential backoff + jitter (2s–60s), `Retry-After` support, and a 2-minute circuit breaker.
- **Mock-mode real-outcome scoring**: In offline `mock` mode, all 4 fixable fixtures (`failing_unit_test`, `import_error`, `lint_failure`, `dependency_pin_break`) fail `score.py` because `MockLLM` does not mutate the sandbox repo.
- **Docker unavailable**: Sandbox execution fell back to timed `subprocess` (`"sandbox": "subprocess"`).
