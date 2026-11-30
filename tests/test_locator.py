"""Unit tests for bisect-style locate_culprit over 4 multi-commit fixtures."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from ci_medic.locator import locate_culprit


def _git(repo: Path, *args: str) -> str:
    proc = subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, check=True)
    return proc.stdout.strip()


def _make_multi_commit_repo(tmp_path: Path, name: str, total_commits: int, bad_idx: int) -> tuple[Path, str]:
    repo = tmp_path / name
    repo.mkdir()
    _git(repo, "init")
    _git(repo, "config", "user.name", "Test")
    _git(repo, "config", "user.email", "test@example.com")
    (repo / "test_app.py").write_text("from app import fn\n\ndef test_fn():\n    assert fn(2) == 4\n", encoding="utf-8")

    culprit_sha = ""
    for i in range(total_commits):
        if i < bad_idx:
            (repo / "app.py").write_text(f"# commit {i}\ndef fn(x):\n    return x * 2\n", encoding="utf-8")
        else:
            (repo / "app.py").write_text(f"# commit {i}\ndef fn(x):\n    return x + 1\n", encoding="utf-8")
        _git(repo, "add", ".")
        _git(repo, "commit", "-m", f"commit {i}")
        if i == bad_idx:
            culprit_sha = _git(repo, "rev-parse", "HEAD")
    return repo, culprit_sha


@pytest.mark.parametrize(
    "name,total,bad_idx",
    [
        ("reg_early", 6, 1),
        ("reg_mid", 7, 3),
        ("reg_late", 8, 6),
        ("reg_last", 5, 4),
    ],
)
def test_locate_culprit_4_fixtures(tmp_path: Path, name: str, total: int, bad_idx: int):
    repo, expected_sha = _make_multi_commit_repo(tmp_path, name, total, bad_idx)
    res = locate_culprit(repo, max_checkouts=6)
    assert res["ok"] is True
    assert res["culprit_commit"] == expected_sha
