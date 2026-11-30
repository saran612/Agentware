"""Sandboxed repo execution: Docker (--network none) with timed subprocess fallback."""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from ci_medic.logger import redact_secrets


class SandboxResult(BaseModel):
    returncode: int
    stdout: str
    stderr: str
    sandbox_mode: Literal["docker", "subprocess"]
    timed_out: bool = False


class Sandbox:
    """Manages an isolated temporary copy of a repository."""

    def __init__(self, source_repo: Path) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="ci_medic_sb_")
        self.work_dir = Path(self._tmp.name) / "repo"
        shutil.copytree(source_repo, self.work_dir)
        self.mode: Literal["docker", "subprocess"] = (
            "docker" if shutil.which("docker") else "subprocess"
        )

    def run(self, cmd: list[str], timeout_sec: int = 30, max_output: int = 8192) -> SandboxResult:
        if self.mode == "docker":
            full_cmd = [
                "docker", "run", "--rm", "--network", "none",
                "-v", f"{self.work_dir}:/work:rw", "-w", "/work",
                "python:3.12-slim", *cmd,
            ]
        else:
            full_cmd = cmd
        try:
            proc = subprocess.run(
                full_cmd,
                cwd=self.work_dir,
                capture_output=True,
                text=True,
                timeout=timeout_sec,
            )
            return SandboxResult(
                returncode=proc.returncode,
                stdout=redact_secrets(proc.stdout[:max_output]),
                stderr=redact_secrets(proc.stderr[:max_output]),
                sandbox_mode=self.mode,
            )
        except subprocess.TimeoutExpired:
            return SandboxResult(
                returncode=124,
                stdout="",
                stderr=f"Command timed out after {timeout_sec}s",
                sandbox_mode=self.mode,
                timed_out=True,
            )

    def cleanup(self) -> None:
        self._tmp.cleanup()
