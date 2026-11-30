"""Skills loader and validator for CI-Medic playbooks (skills/*.yaml)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

KNOWN_TOOLS = {
    "read_log",
    "git_log_recent",
    "read_file",
    "search_repo",
    "apply_patch",
    "run_tests",
    "locate_culprit",
    "open_draft_pr",
    "post_comment",
    "escalate",
}
FORBIDDEN_TOOLS = {"shell_exec", "raw_bash", "force_push", "merge_pr"}


class Skill(BaseModel):
    name: str
    description: str
    trigger_pattern: str
    allowed_tools: list[str] = Field(default_factory=list)
    example_steps: list[str] = Field(default_factory=list)
    enabled: bool = True


def validate_skill(skill: Skill) -> None:
    for t in skill.allowed_tools:
        if t in FORBIDDEN_TOOLS or t not in KNOWN_TOOLS:
            raise ValueError(f"Skill {skill.name!r} references unknown or forbidden tool: {t!r}")


def load_skills(skills_dir: Path = Path("skills")) -> list[Skill]:
    if not skills_dir.exists():
        return []
    out: list[Skill] = []
    for p in sorted(skills_dir.glob("*.yaml")):
        data = json.loads(p.read_text(encoding="utf-8"))
        sk = Skill(**data)
        validate_skill(sk)
        out.append(sk)
    return out


def save_skill(skill: Skill, skills_dir: Path = Path("skills")) -> Path:
    validate_skill(skill)
    skills_dir.mkdir(parents=True, exist_ok=True)
    p = skills_dir / f"{skill.name}.yaml"
    p.write_text(json.dumps(skill.model_dump(), indent=2), encoding="utf-8")
    return p


def matching_skills(ci_log: str, skills_dir: Path = Path("skills")) -> list[Skill]:
    low = ci_log.lower()
    return [s for s in load_skills(skills_dir) if s.enabled and s.trigger_pattern.lower() in low]
