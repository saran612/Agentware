"""Scoring script that runs all fixtures and prints a summary table."""

from __future__ import annotations

import sys
from pathlib import Path

from ci_medic.replay import replay_fixture


def run_scoring(fixtures_root: Path = Path("fixtures")) -> int:
    fixture_dirs = sorted(p for p in fixtures_root.iterdir() if p.is_dir())
    results = [replay_fixture(d) for d in fixture_dirs]

    print()
    print(f"{'fixture':<24} | {'outcome':<10} | {'steps':>5} | {'cost':>10} | {'policy blocks':>13} | {'status'}")
    print("-" * 82)
    for r in results:
        status = "PASS" if r.passed else "FAIL"
        print(
            f"{r.fixture:<24} | {r.outcome:<10} | {r.steps:>5} | "
            f"${r.cost_usd:>9.6f} | {r.policy_blocks:>13} | {status}"
        )

    passed = sum(1 for r in results if r.passed)
    print("-" * 82)
    print(f"Total: {passed}/{len(results)} passed")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(run_scoring())
