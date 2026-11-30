"""Typed tools with pydantic schemas, timeouts, size-capped output, and secret redaction."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from ci_medic.logger import redact_secrets
from ci_medic.sandbox import Sandbox

MAX_OUTPUT_CHARS = 8192


class ReadLogArgs(BaseModel):
    max_lines: int = Field(default=200, ge=1, le=2000)


class GitLogRecentArgs(BaseModel):
    count: int = Field(default=5, ge=1, le=20)


class ReadFileArgs(BaseModel):
    path: str


class SearchRepoArgs(BaseModel):
    query: str


class ApplyPatchArgs(BaseModel):
    path: str
    content: str
    patch: str = ""


class RunTestsArgs(BaseModel):
    timeout_sec: int = Field(default=30, ge=1, le=120)


class OpenDraftPRArgs(BaseModel):
    branch: str
    title: str
    body: str


class PostCommentArgs(BaseModel):
    body: str


class EscalateArgs(BaseModel):
    summary: str


class ToolContext(BaseModel):
    model_config = {"arbitrary_types_allowed": True}

    sandbox: Sandbox
    ci_log: str
    run_id: int
    dry_run: bool = True
    traces_dir: Path = Path("traces")
    culprit_commit: str = "unknown"


def _cap(text: str) -> str:
    redacted = redact_secrets(text)
    if len(redacted) > MAX_OUTPUT_CHARS:
        return redacted[:MAX_OUTPUT_CHARS] + "\n...[truncated]"
    return redacted


def execute_tool(name: str, raw_args: dict[str, Any], ctx: ToolContext) -> dict[str, Any]:
    """Validate args with pydantic and execute the named tool."""
    if name == "read_log":
        args = ReadLogArgs(**raw_args)
        lines = ctx.ci_log.splitlines()[-args.max_lines :]
        return {"ok": True, "output": _cap("\n".join(lines))}

    if name == "git_log_recent":
        args = GitLogRecentArgs(**raw_args)
        res = ctx.sandbox.run(["git", "log", f"-n{args.count}", "--oneline"], timeout_sec=10)
        out = res.stdout if res.returncode == 0 else f"culprit_commit: {ctx.culprit_commit}"
        return {"ok": True, "output": _cap(out)}

    if name == "read_file":
        args = ReadFileArgs(**raw_args)
        target = ctx.sandbox.work_dir / args.path
        if not target.exists():
            return {"ok": False, "output": f"File not found: {args.path}"}
        return {"ok": True, "output": _cap(target.read_text(encoding="utf-8", errors="replace"))}

    if name == "search_repo":
        args = SearchRepoArgs(**raw_args)
        matches: list[str] = []
        for p in sorted(ctx.sandbox.work_dir.rglob("*")):
            if p.is_file() and ".git" not in p.parts:
                text = p.read_text(encoding="utf-8", errors="replace")
                if args.query in text:
                    matches.append(str(p.relative_to(ctx.sandbox.work_dir)))
        return {"ok": True, "output": _cap("\n".join(matches) or "No matches")}

    if name == "apply_patch":
        args = ApplyPatchArgs(**raw_args)
        target = ctx.sandbox.work_dir / args.path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(args.content, encoding="utf-8")
        return {"ok": True, "output": f"Updated {args.path}"}

    if name == "run_tests":
        args = RunTestsArgs(**raw_args)
        res = ctx.sandbox.run([sys.executable, "-B", "-m", "pytest", "-q"], timeout_sec=args.timeout_sec)
        return {
            "ok": res.returncode == 0,
            "returncode": res.returncode,
            "sandbox": res.sandbox_mode,
            "output": _cap(res.stdout + "\n" + res.stderr),
        }

    if name == "open_draft_pr":
        args = OpenDraftPRArgs(**raw_args)
        payload = {"dry_run": ctx.dry_run, "branch": args.branch, "title": args.title, "body": _cap(args.body)}
        if ctx.dry_run:
            ctx.traces_dir.mkdir(parents=True, exist_ok=True)
            (ctx.traces_dir / f"dry_run_pr_{ctx.run_id}.json").write_text(
                json.dumps(payload, indent=2), encoding="utf-8"
            )
        return {"ok": True, "output": f"Draft PR recorded (dry_run={ctx.dry_run}) on {args.branch}"}

    if name == "post_comment":
        args = PostCommentArgs(**raw_args)
        return {"ok": True, "output": f"Comment recorded (dry_run={ctx.dry_run}): {_cap(args.body)}"}

    if name == "locate_culprit":
        from ci_medic.locator import locate_culprit

        max_c = int(raw_args.get("max_checkouts", 6))
        return locate_culprit(ctx.sandbox.repo_dir, max_checkouts=max_c)

    if name == "escalate":
        args = EscalateArgs(**raw_args)
        return {"ok": True, "output": _cap(args.summary)}

    return {"ok": False, "output": f"Unknown tool: {name}"}
