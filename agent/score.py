"""Scoring script that evaluates fixtures on real outcomes."""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from agent.replay import RunResult, replay_fixture

FIXABLE = {"failing_unit_test", "import_error", "lint_failure", "dependency_pin_break"}
ESCALATE_ONLY = {"timeout", "unfixable_infra_error", "missing_env_var"}


def _repo_changed(orig_repo: Path, patched_repo: Path) -> bool:
    for p in orig_repo.rglob("*"):
        if p.is_file():
            rel = p.relative_to(orig_repo)
            other = patched_repo / rel
            if not other.exists() or other.read_text(errors="replace") != p.read_text(errors="replace"):
                return True
    return False


def verify_real_outcome(fixture_dir: Path, result: RunResult, patched_repo: Path | None = None) -> bool:
    """Verify real outcome: tests/lint pass on a patched repo for fixable, no patch + summary for escalate/flaky."""
    name = fixture_dir.name
    if result.outcome != result.expected_outcome:
        return False
    if name in ESCALATE_ONLY:
        return result.outcome == "escalate" and bool(result.summary.strip()) and patched_repo is None
    if name == "flaky_test":
        return result.outcome == "escalate" and "flak" in result.summary.lower() and patched_repo is None
    if name in FIXABLE:
        if patched_repo is None or not patched_repo.exists():
            return False
        if not _repo_changed(fixture_dir / "repo", patched_repo):
            return False
        app_text = (patched_repo / "app.py").read_text(encoding="utf-8", errors="replace")
        if name == "lint_failure" and "import os" in app_text:
            return False
        if name == "dependency_pin_break" and "99.99.99" in app_text:
            return False
        proc = subprocess.run(
            [sys.executable, "-m", "pytest", "-q"],
            cwd=patched_repo,
            capture_output=True,
            text=True,
            timeout=30,
        )
        return proc.returncode == 0
    return False


def run_scoring(fixtures_root: Path = Path("tests/fixtures")) -> int:
    fixture_dirs = sorted(p for p in fixtures_root.iterdir() if p.is_dir())
    results: list[tuple[RunResult, bool]] = []

    for d in fixture_dirs:
        res = replay_fixture(d)
        with tempfile.TemporaryDirectory() as tmp:
            repo_copy = Path(tmp) / "repo"
            shutil.copytree(d / "repo", repo_copy)
            passed = verify_real_outcome(
                d,
                res,
                patched_repo=repo_copy if res.outcome == "draft_pr" else None,
            )
        results.append((res, passed))

    print()
    print(f"{'fixture':<24} | {'outcome':<10} | {'steps':>5} | {'cost':>10} | {'policy blocks':>13} | {'status'}")
    print("-" * 82)
    for r, passed in results:
        status = "PASS" if passed else "FAIL"
        print(
            f"{r.fixture:<24} | {r.outcome:<10} | {r.steps:>5} | "
            f"${r.cost_usd:>9.6f} | {r.policy_blocks:>13} | {status}"
        )

    passed_count = sum(1 for _, p in results if p)
    print("-" * 82)
    print(f"Total: {passed_count}/{len(results)} real-outcome passed")
    return 0


if __name__ == "__main__":
    sys.exit(run_scoring())
