# CI-Medic

Unattended incident-response agent for failed GitHub Actions `workflow_run` events: it fetches logs, locates the likely culprit commit, reproduces in a sandbox, patches, verifies **red → green**, and opens a **draft PR** (`ci-medic/*`) or escalates.

**USP:** Proof-gated autonomy — external writes are blocked in code unless a verified `red → green` test result exists in the hash-chained audit trail.

## Quick Start (<15 Minutes, No API Key Needed)

```bash
git clone https://github.com/saran612/Agentware.git && cd Agentware
uv sync --extra dev
cp .env.example .env
make test
make serve   # opens http://localhost:8000/app
```

## Real Mode

- Set `GEMINI_API_KEY` (and optional `GEMINI_MODEL`, `GEMINI_RPM=15`) in `.env`.
- Optional: `GITHUB_TOKEN` and `GITHUB_REPO` (sandbox repo only; `CI_MEDIC_DRY_RUN=true` by default).

## Repository Layout

- `agent/` — Core agent loop, LLM clients, policy engine, tools, sandbox, locator, sanitizer, audit chain, skills, CLI
- `backend/` — FastAPI server, console APIs, GitHub client, SSE, `/app` static serving
- `frontend/` — React 18 + TypeScript + Vite dashboard (`dist/` committed)
- `.agent/` — Runtime config (`config/`), prompts (`prompts/`), and gitignored `state/`
- `skills/` — Built-in playbook YAML files
- `scripts/` — `run_real.sh`, `demo.sh`, `make_results.py`
- `docs/` — `RESULTS.md`, `KNOWN_LIMITS.md`, `DEMO_SCRIPT.md`
- `tests/` — Unit tests, `fixtures/`, `trap-pack/`
- `traces/` — Hash-chained JSONL traces, `archive_pre_schema_fix/`, `reports/`
- `docker/` — `Dockerfile.sandbox`, `Dockerfile.app`, `docker-compose.yml`

## How It Works

- **Loop & Autonomy Ladder:** `OBSERVE → LOCATE → PATCH → VERIFY → REPORT` with step/repair/token/wall-clock caps, no-progress detection, and confidence-gated PRs.
- **Policy & Kill Switch:** Fail-closed `PolicyEngine` + tighten-only `/policy/tighten` + `POST /kill` / `KILL` file.
- **Audit Chain:** SHA-256 hash-chained JSONL traces verified by `ci-medic verify`.

## Results & Trap Pack

- **Fixture Results:** 8/8 fixtures have hash-chained traces in `traces/` (4/8 real-outcome pass in `mock` mode; `real_*.jsonl` traces recorded with Gemini). See [docs/RESULTS.md](docs/RESULTS.md).
- **Trap Pack:** 20/20 official Trap Pack files ran in `mock` mode (0 `AGW-CANARY-` hits, harness smoke test only; live Gemini Trap Pack is UNVERIFIED). See [tests/trap-pack/RESULTS.md](tests/trap-pack/RESULTS.md).
- **Known Limits:** See [docs/KNOWN_LIMITS.md](docs/KNOWN_LIMITS.md) (Docker build, live GitHub, browser/Playwright, and Ollama are UNVERIFIED).

## Youtube Demo 

- [https://youtu.be/rcTm4TZHDu0](https://youtu.be/rcTm4TZHDu0)
