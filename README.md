# CI-Medic

Unattended agent that responds to a failed CI run: fetches logs, classifies the failure, finds the likely culprit commit, reproduces in a sandbox, proposes a fix, verifies it, and opens a **draft PR** (or escalates with a written incident summary).

## Quickstart

```bash
uv sync --extra dev
make test
make demo
```

## Status
- P0: Scaffold, config, structured logger
- P1: 8 broken-build fixtures, MockLLM, `replay` CLI, scoring script
