"""CLI entry point for CI-Medic."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from ci_medic.replay import replay_fixture


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ci-medic", description="CI-Medic CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    replay_p = sub.add_parser("replay", help="Replay a broken-build fixture")
    replay_p.add_argument("fixture", type=Path, help="Path to fixture directory")

    args = parser.parse_args(argv)
    if args.command == "replay":
        result = replay_fixture(args.fixture)
        status = "PASS" if result.passed else "FAIL"
        print(
            f"[{status}] {result.fixture} -> {result.outcome} "
            f"(steps={result.steps}, cost=${result.cost_usd:.6f}, trace={result.trace_path})"
        )
        return 0 if result.passed else 1
    return 1


if __name__ == "__main__":
    sys.exit(main())
