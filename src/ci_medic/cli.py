"""CLI entry point for CI-Medic."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from ci_medic.audit import replay_trace, verify_trace
from ci_medic.replay import replay_fixture


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ci-medic", description="CI-Medic CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    replay_p = sub.add_parser("replay", help="Replay a fixture dir or a .jsonl trace")
    replay_p.add_argument("target", type=Path, help="Path to fixture directory or .jsonl trace")

    verify_p = sub.add_parser("verify", help="Verify hash-chained JSONL trace integrity")
    verify_p.add_argument("trace", type=Path, help="Path to .jsonl trace file")

    args = parser.parse_args(argv)
    if args.command == "replay":
        if args.target.is_file() and args.target.suffix == ".jsonl":
            records = replay_trace(args.target)
            for rec in records:
                print(f"step={rec.get('step', '-')} event={rec.get('event', 'MOCK')} tool={rec.get('tool', '-')}")
            return 0
        result = replay_fixture(args.target)
        status = "PASS" if result.passed else "FAIL"
        print(
            f"[{status}] {result.fixture} -> {result.outcome} "
            f"(steps={result.steps}, cost=${result.cost_usd:.6f}, trace={result.trace_path})"
        )
        return 0 if result.passed else 1

    if args.command == "verify":
        ok, msg = verify_trace(args.trace)
        print(f"[{'PASS' if ok else 'FAIL'}] {msg}")
        return 0 if ok else 1

    return 1


if __name__ == "__main__":
    sys.exit(main())
