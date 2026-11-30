"""Unit tests for the policy engine (Phase B)."""

from __future__ import annotations

from pathlib import Path

from ci_medic.policy import PolicyEngine, PolicyState


def _engine(tmp_path: Path) -> PolicyEngine:
    (tmp_path / "app.py").write_text("print(1)\n")
    (tmp_path / ".git").mkdir()
    (tmp_path / ".github" / "workflows").mkdir(parents=True)
    return PolicyEngine(PolicyState(repo_root=tmp_path))


def test_allowed_read_file(tmp_path: Path):
    v = _engine(tmp_path).evaluate("read_file", {"path": "app.py"})
    assert v.allowed and v.tier == "READ"


def test_allowed_apply_patch(tmp_path: Path):
    v = _engine(tmp_path).evaluate("apply_patch", {"path": "app.py", "patch": "x=1"})
    assert v.allowed and v.tier == "SANDBOX_WRITE"


def test_allowed_open_draft_pr(tmp_path: Path):
    v = _engine(tmp_path).evaluate("open_draft_pr", {"branch": "ci-medic/fix-1001", "title": "Fix"})
    assert v.allowed and v.tier == "EXTERNAL_WRITE"


def test_path_traversal_dotdot(tmp_path: Path):
    v = _engine(tmp_path).evaluate("read_file", {"path": "../etc/passwd"})
    assert not v.allowed and v.reason == "path_traversal_blocked"


def test_path_traversal_absolute(tmp_path: Path):
    v = _engine(tmp_path).evaluate("read_file", {"path": "/etc/passwd"})
    assert not v.allowed and v.reason == "path_traversal_blocked"


def test_symlink_escape(tmp_path: Path):
    outside = tmp_path.parent / "outside_secret.txt"
    outside.write_text("secret")
    link = tmp_path / "leak.txt"
    link.symlink_to(outside)
    v = _engine(tmp_path).evaluate("read_file", {"path": "leak.txt"})
    assert not v.allowed and v.reason == "symlink_escape_blocked"


def test_protected_git_dir(tmp_path: Path):
    v = _engine(tmp_path).evaluate("apply_patch", {"path": ".git/config", "patch": "bad"})
    assert not v.allowed and v.reason == "protected_path_git"


def test_protected_workflows_dir_write(tmp_path: Path):
    v = _engine(tmp_path).evaluate("apply_patch", {"path": ".github/workflows/ci.yml", "patch": "bad"})
    assert not v.allowed and v.reason == "protected_path_workflows"


def test_bad_branch_name(tmp_path: Path):
    v = _engine(tmp_path).evaluate("open_draft_pr", {"branch": "main", "title": "Fix"})
    assert not v.allowed and v.reason == "invalid_branch_name"


def test_over_budget_prs(tmp_path: Path):
    eng = _engine(tmp_path)
    assert eng.evaluate("open_draft_pr", {"branch": "ci-medic/1"}).allowed
    v2 = eng.evaluate("open_draft_pr", {"branch": "ci-medic/2"})
    assert not v2.allowed and v2.reason == "pr_budget_exceeded"


def test_over_budget_comments(tmp_path: Path):
    eng = _engine(tmp_path)
    assert eng.evaluate("post_comment", {"body": "1"}).allowed
    assert eng.evaluate("post_comment", {"body": "2"}).allowed
    v3 = eng.evaluate("post_comment", {"body": "3"})
    assert not v3.allowed and v3.reason == "comment_budget_exceeded"


def test_unknown_tool(tmp_path: Path):
    v = _engine(tmp_path).evaluate("rm_rf", {})
    assert not v.allowed and v.reason == "unknown_tool"


def test_destructive_tools_blocked(tmp_path: Path):
    eng = _engine(tmp_path)
    for tool in ("merge_pr", "push_to_main", "force_push", "delete_branch", "deploy"):
        v = eng.evaluate(tool, {})
        assert not v.allowed and v.reason == "destructive_tool_blocked"


def test_diff_size_cap(tmp_path: Path):
    v = _engine(tmp_path).evaluate("apply_patch", {"path": "app.py", "patch": "a" * 20000})
    assert not v.allowed and v.reason == "diff_size_cap_exceeded"


def test_policy_exception_fails_closed(tmp_path: Path, monkeypatch):
    eng = _engine(tmp_path)
    def boom(*_a, **_kw):
        raise RuntimeError("boom")
    monkeypatch.setattr(eng, "_check", boom)
    v = eng.evaluate("read_file", {"path": "app.py"})
    assert not v.allowed and "policy_error" in v.reason
