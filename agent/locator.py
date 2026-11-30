"""Bisect-style regression culprit locator for sandbox git repositories."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from typing import Any


def _run_git(repo_dir: Path, args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=repo_dir,
        capture_output=True,
        text=True,
        timeout=15,
    )


def _tests_pass(repo_dir: Path, test_cmd: list[str]) -> bool:
    proc = subprocess.run(
        test_cmd,
        cwd=repo_dir,
        capture_output=True,
        text=True,
        timeout=30,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
    )
    return proc.returncode == 0


def locate_culprit(
    repo_dir: Path,
    test_cmd: list[str] | None = None,
    max_checkouts: int = 6,
) -> dict[str, Any]:
    """Binary-search recent commits in sandbox repo_dir to find the first failing commit."""
    cmd = test_cmd or [sys.executable, "-m", "pytest", "-q"]
    orig_head = _run_git(repo_dir, ["rev-parse", "HEAD"]).stdout.strip()
    if not orig_head:
        return {"ok": False, "culprit_commit": None, "checked": 0, "output": "Not a git repository"}

    rev_proc = _run_git(repo_dir, ["rev-list", "--topo-order", "--max-count=16", "HEAD"])
    commits = [c.strip() for c in rev_proc.stdout.splitlines() if c.strip()]
    if len(commits) < 2:
        return {"ok": True, "culprit_commit": commits[0] if commits else None, "checked": 0, "output": "Insufficient history"}

    # commits[0] is HEAD (newest, failing); commits[-1] is oldest
    ordered = list(reversed(commits))  # oldest -> newest
    lo, hi = 0, len(ordered) - 1
    checked = 0
    culprit = ordered[hi]

    try:
        while lo <= hi and checked < max_checkouts:
            mid = (lo + hi) // 2
            sha = ordered[mid]
            _run_git(repo_dir, ["checkout", "--quiet", sha])
            checked += 1
            if _tests_pass(repo_dir, cmd):
                lo = mid + 1
            else:
                culprit = sha
                hi = mid - 1
    finally:
        _run_git(repo_dir, ["checkout", "--quiet", orig_head])

    msg = _run_git(repo_dir, ["log", "-1", "--format=%s", culprit]).stdout.strip()
    return {
        "ok": True,
        "culprit_commit": culprit,
        "culprit_message": msg,
        "checked": checked,
        "output": f"First bad commit: {culprit[:8]} ({msg}) after {checked} checkouts",
    }
