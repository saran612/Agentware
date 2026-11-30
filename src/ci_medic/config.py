"""Configuration via environment variables with startup secret-template checks."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

_SECRET_PATTERNS = (
    re.compile(r"AIza[0-9A-Za-z\-_]{20,}"),
    re.compile(r"sk-ant-[A-Za-z0-9\-_]{10,}"),
    re.compile(r"ghp_[A-Za-z0-9]{20,}"),
    re.compile(r"github_pat_[A-Za-z0-9_]{20,}"),
    re.compile(r"AKIA[0-9A-Z]{16}"),
)


def validate_no_secrets_in_templates(root: Path | None = None) -> None:
    """Fail startup if any config template contains a secret-like token."""
    base = root or Path.cwd()
    for name in (".env.example", ".agentware.toml"):
        path = base / name
        if not path.exists():
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        for pat in _SECRET_PATTERNS:
            if pat.search(text):
                raise RuntimeError(f"Secret-like token found in config template: {name}")


class Settings(BaseSettings):
    """Runtime configuration loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_prefix="CI_MEDIC_",
        env_file=".env",
        extra="ignore",
    )

    env: str = "development"
    llm_backend: Literal["gemini", "mock", "anthropic", "ollama"] = "gemini"
    dry_run: bool = True
    log_level: str = "INFO"
    max_steps: int = 6
    max_repair_attempts: int = 3
    wall_clock_seconds: int = 600
    token_budget: int = 50000
    traces_dir: Path = Path("traces")
    anthropic_api_key: str = ""
    ollama_base_url: str = "http://localhost:11434"
    github_token: str = ""
    github_webhook_secret: str = ""


def load_settings(root: Path | None = None) -> Settings:
    """Validate templates and return loaded Settings."""
    validate_no_secrets_in_templates(root)
    return Settings()
