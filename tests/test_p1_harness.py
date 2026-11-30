"""Unit tests for P0 config/logger and P1 fixture harness."""

from __future__ import annotations

from pathlib import Path

import pytest

from ci_medic.config import load_settings, validate_no_secrets_in_templates
from ci_medic.logger import redact_secrets
from ci_medic.replay import replay_fixture


def test_redact_secrets():
    raw = "token=ghp_1234567890abcdef1234567890 and key=sk-ant-api03-abcdef123456"
    redacted = redact_secrets(raw)
    assert "ghp_" not in redacted
    assert "sk-ant-" not in redacted
    assert "[REDACTED_GITHUB_TOKEN]" in redacted
    assert "[REDACTED_ANTHROPIC_KEY]" in redacted


def test_template_secret_check_fails_on_secret(tmp_path: Path):
    (tmp_path / ".env.example").write_text("GITHUB_TOKEN=ghp_1234567890abcdef1234567890\n")
    with pytest.raises(RuntimeError, match="Secret-like token"):
        validate_no_secrets_in_templates(tmp_path)


def test_load_settings_defaults(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("CI_MEDIC_LLM_BACKEND", raising=False)
    monkeypatch.delenv("CI_MEDIC_DRY_RUN", raising=False)
    monkeypatch.delenv("CI_MEDIC_MAX_STEPS", raising=False)
    from ci_medic.config import Settings

    s = Settings(_env_file=None)
    assert s.llm_backend == "gemini"
    assert s.dry_run is True
    assert s.max_steps == 6


def test_replay_all_fixtures(tmp_path: Path):
    fixtures = sorted(p for p in Path("fixtures").iterdir() if p.is_dir())
    assert len(fixtures) == 8
    for f in fixtures:
        res = replay_fixture(f, traces_dir=tmp_path)
        assert res.passed, f"{f.name} failed: got {res.outcome}, expected {res.expected_outcome}"
        assert Path(res.trace_path).exists()


def test_noop_agent_fails_every_fixable_fixture(tmp_path: Path):
    import shutil
    from ci_medic.score import FIXABLE, verify_real_outcome

    for name in sorted(FIXABLE):
        f = Path("fixtures") / name
        res = replay_fixture(f, traces_dir=tmp_path)
        repo_copy = tmp_path / name / "repo"
        shutil.copytree(f / "repo", repo_copy)
        assert not verify_real_outcome(f, res, patched_repo=repo_copy), f"no-op should FAIL {name}"
