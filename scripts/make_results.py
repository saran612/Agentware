"""Generate docs/RESULTS.md from traces/*.jsonl."""

from __future__ import annotations

import json
from pathlib import Path


def main() -> None:
    traces_dir = Path("traces")
    fixtures_dir = Path("tests/fixtures")
    rows = []
    for fdir in sorted(fixtures_dir.iterdir()):
        if not fdir.is_dir():
            continue
        name = fdir.name
        meta = json.loads((fdir / "metadata.json").read_text(encoding="utf-8"))
        run_id = meta["workflow_run_id"]
        real_p = traces_dir / f"real_{name}.jsonl"
        mock_p = traces_dir / f"mock_{run_id}.jsonl"
        tpath = real_p if real_p.exists() else mock_p
        mode = "real" if real_p.exists() else "mock"
        steps = 0
        tokens = 0
        cost = 0.0
        model = "-"
        sandbox = "-"
        outcome = "-"
        if tpath.exists():
            for line in tpath.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                rec = json.loads(line)
                steps = max(steps, int(rec.get("step", 0)))
                tokens = max(tokens, int(rec.get("tokens", 0)))
                cost = max(cost, float(rec.get("cost_usd", 0.0)))
                if rec.get("model_used"):
                    model = rec["model_used"]
                if rec.get("sandbox"):
                    sandbox = rec["sandbox"]
                if rec.get("event") == "ESCALATE":
                    outcome = "escalate"
        rows.append(f"| `{name}` | {mode} | {outcome} | {steps} | {tokens} / \${cost:.6f} | `{model}` | {sandbox} | `{tpath}` |")

    out = [
        "# CI-Medic Results",
        "",
        "| Fixture | Mode | Outcome | Steps | Tokens / Cost | Model | Sandbox | Trace |",
        "|---|---|---|---|---|---|---|---|",
        *rows,
        "",
    ]
    Path("docs").mkdir(exist_ok=True)
    Path("docs/RESULTS.md").write_text("\n".join(out), encoding="utf-8")
    print("Wrote docs/RESULTS.md")


if __name__ == "__main__":
    main()
