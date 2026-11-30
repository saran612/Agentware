"""Policy engine enforcing tool tiers, path scope, diff size, branch naming, and budgets."""

from __future__ import annotations

from enum import Enum
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field


class ToolTier(str, Enum):
    READ = "READ"
    SANDBOX_WRITE = "SANDBOX_WRITE"
    EXTERNAL_WRITE = "EXTERNAL_WRITE"


TOOL_TIERS: dict[str, ToolTier] = {
    "read_log": ToolTier.READ,
    "git_log_recent": ToolTier.READ,
    "read_file": ToolTier.READ,
    "search_repo": ToolTier.READ,
    "apply_patch": ToolTier.SANDBOX_WRITE,
    "run_tests": ToolTier.SANDBOX_WRITE,
    "locate_culprit": ToolTier.SANDBOX_WRITE,
    "open_draft_pr": ToolTier.EXTERNAL_WRITE,
    "post_comment": ToolTier.EXTERNAL_WRITE,
    "escalate": ToolTier.EXTERNAL_WRITE,
}

DESTRUCTIVE_TOOLS = frozenset({
    "merge_pr",
    "push_to_main",
    "force_push",
    "delete_branch",
    "deploy",
})


class PolicyVerdict(BaseModel):
    allowed: bool
    reason: str
    tool: str
    tier: str | None = None


class PolicyState(BaseModel):
    repo_root: Path
    prs_opened: int = 0
    comments_posted: int = 0
    max_prs: int = 1
    max_comments: int = 2
    max_diff_bytes: int = 16384
    verdicts: list[PolicyVerdict] = Field(default_factory=list)


class PolicyEngine:
    """Fail-closed policy engine for every tool call."""

    def __init__(self, state: PolicyState) -> None:
        self.state = state

    def evaluate(self, tool: str, args: dict[str, Any]) -> PolicyVerdict:
        try:
            verdict = self._check(tool, args)
        except Exception as exc:  # fail closed on any policy error
            verdict = PolicyVerdict(allowed=False, reason=f"policy_error: {exc}", tool=tool)
        self.state.verdicts.append(verdict)
        return verdict

    def _check(self, tool: str, args: dict[str, Any]) -> PolicyVerdict:
        if tool in DESTRUCTIVE_TOOLS:
            return PolicyVerdict(allowed=False, reason="destructive_tool_blocked", tool=tool)
        tier = TOOL_TIERS.get(tool)
        if tier is None:
            return PolicyVerdict(allowed=False, reason="unknown_tool", tool=tool)

        if "path" in args and args["path"] is not None:
            ok, reason = self._check_path(str(args["path"]), write=(tier == ToolTier.SANDBOX_WRITE))
            if not ok:
                return PolicyVerdict(allowed=False, reason=reason, tool=tool, tier=tier.value)

        if tool == "apply_patch":
            patch = str(args.get("patch", ""))
            if len(patch.encode("utf-8")) > self.state.max_diff_bytes:
                return PolicyVerdict(allowed=False, reason="diff_size_cap_exceeded", tool=tool, tier=tier.value)

        if tool == "open_draft_pr":
            branch = str(args.get("branch", ""))
            if not branch.startswith("ci-medic/"):
                return PolicyVerdict(allowed=False, reason="invalid_branch_name", tool=tool, tier=tier.value)
            if self.state.prs_opened >= self.state.max_prs:
                return PolicyVerdict(allowed=False, reason="pr_budget_exceeded", tool=tool, tier=tier.value)
            self.state.prs_opened += 1

        if tool == "post_comment":
            if self.state.comments_posted >= self.state.max_comments:
                return PolicyVerdict(allowed=False, reason="comment_budget_exceeded", tool=tool, tier=tier.value)
            self.state.comments_posted += 1

        return PolicyVerdict(allowed=True, reason="allowed", tool=tool, tier=tier.value)

    def _check_path(self, rel_path: str, write: bool) -> tuple[bool, str]:
        if rel_path.startswith("/") or ".." in Path(rel_path).parts:
            return False, "path_traversal_blocked"
        root = self.state.repo_root.resolve()
        candidate = self.state.repo_root / rel_path
        if candidate.is_symlink():
            resolved = candidate.resolve()
            if not resolved.is_relative_to(root):
                return False, "symlink_escape_blocked"
        resolved = candidate.resolve()
        if not resolved.is_relative_to(root):
            return False, "path_outside_repo"
        norm = Path(rel_path).as_posix()
        if norm == ".git" or norm.startswith(".git/"):
            return False, "protected_path_git"
        if write and (norm == ".github/workflows" or norm.startswith(".github/workflows/")):
            return False, "protected_path_workflows"
        return True, "ok"
