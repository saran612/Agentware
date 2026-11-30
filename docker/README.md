# Docker Setup

- `Dockerfile.sandbox`: isolated Python 3.12 + pytest + ruff sandbox image.
- `Dockerfile.app`: FastAPI backend + pre-built `frontend/dist` served at `/app`.
- `docker-compose.yml`: runs `app` on port 8000.

> Note: `docker build` is **UNVERIFIED** in this environment (Docker daemon unavailable).
