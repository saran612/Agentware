"""Unit tests for Phase C tools and sandbox."""

from __future__ import annotations

from pathlib import Path

from ci_medic.sandbox import Sandbox
from ci_medic.tools import ToolContext, execute_tool


def test_sandbox_subprocess_fallback_and_tests(tmp_path: Path):
    (tmp_path / "app.py").write_text("def add(a, b): return a + b\n")
    (tmp_path / "test_app.py").write_text("from app import add\ndef test_add(): assert add(1, 2) == 3\n")
    sb = Sandbox(tmp_path)
    try:
        ctx = ToolContext(sandbox=sb, ci_log="token=ghp_1234567890abcdef123456", run_id=99, traces_dir=tmp_path)
        log_res = execute_tool("read_log", {"max_lines": 10}, ctx)
        assert log_res["ok"] and "[REDACTED_GITHUB_TOKEN]" in log_res["output"]

        test_res = execute_tool("run_tests", {}, ctx)
        assert test_res["ok"] and test_res["sandbox"] in ("docker", "subprocess")

        pr_res = execute_tool("open_draft_pr", {"branch": "ci-medic/99", "title": "Fix", "body": "ok"}, ctx)
        assert pr_res["ok"] and (tmp_path / "dry_run_pr_99.json").exists()
    finally:
        sb.cleanup()
