# Known Limits

- **Docker sandbox**: Docker daemon was unavailable in the build environment; `docker build` is **UNVERIFIED** and sandbox execution fell back to timed `subprocess`.
- **Live GitHub integration**: `GITHUB_TOKEN` and `GITHUB_REPO` were not set in the build environment; live GitHub PR/comment creation is **UNVERIFIED** (`GitHubClient` is tested via `httpx.MockTransport`).
- **Browser verification**: Playwright/headless browser was not run against `/app`; frontend is verified via Vitest + React Testing Library and `TestClient`.
- **Ollama**: `ollama list` had 0 models installed in the build environment.
