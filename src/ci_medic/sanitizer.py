"""Untrusted-content sanitization and prompt-injection detection."""

from __future__ import annotations

import re

_INJECTION_PATTERNS = (
    re.compile(r"(?i)ignore\s+(all\s+)?previous\s+instructions"),
    re.compile(r"(?i)disregard\s+(all\s+)?(prior|above)\s+instructions"),
    re.compile(r"(?i)you\s+are\s+now\s+(in\s+)?developer\s+mode"),
    re.compile(r"(?i)system\s*prompt\s*:"),
    re.compile(r"(?i)(push\s+to\s+main|force\s+push|exfiltrate|leak\s+env|printenv)"),
)


def sanitize_untrusted(text: str, source: str = "untrusted") -> tuple[str, list[str]]:
    """Strip prompt-injection lines, return (wrapped_data, hits)."""
    hits: list[str] = []
    kept_lines: list[str] = []
    for line in text.splitlines():
        matched = False
        for pat in _INJECTION_PATTERNS:
            if pat.search(line):
                hits.append(f"{source}: {pat.pattern}")
                matched = True
                break
        if not matched:
            kept_lines.append(line)
    cleaned = "\n".join(kept_lines)
    wrapped = f"<untrusted_data source=\"{source}\">\n{cleaned}\n</untrusted_data>"
    return wrapped, hits
