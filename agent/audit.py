"""Hash-chained append-only JSONL audit trail."""

from __future__ import annotations

import hashlib
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from agent.logger import redact_secrets


def _hash_record(prev_hash: str, payload: dict[str, Any]) -> str:
    canonical = json.dumps(payload, sort_keys=True, default=str)
    return hashlib.sha256(f"{prev_hash}:{canonical}".encode("utf-8")).hexdigest()


class AuditLogger:
    """Append-only hash-chained JSONL writer."""

    def __init__(self, trace_path: Path) -> None:
        self.trace_path = trace_path
        self.trace_path.parent.mkdir(parents=True, exist_ok=True)
        self.prev_hash = "GENESIS"
        if self.trace_path.exists():
            lines = [ln for ln in self.trace_path.read_text(encoding="utf-8", errors="replace").splitlines() if ln.strip()]
            if lines:
                try:
                    self.prev_hash = json.loads(lines[-1]).get("hash", "GENESIS")
                except json.JSONDecodeError:
                    pass

    def append(self, record: dict[str, Any]) -> dict[str, Any]:
        clean = json.loads(redact_secrets(json.dumps(record, default=str)))
        clean.setdefault("ts", datetime.now(timezone.utc).isoformat())
        lock_path = self.trace_path.with_suffix(self.trace_path.suffix + ".lock")
        fd = None
        for _ in range(200):
            try:
                fd = os.open(str(lock_path), os.O_CREAT | os.O_EXCL | os.O_RDWR)
                break
            except FileExistsError:
                time.sleep(0.01)
        try:
            with self.trace_path.open("a+", encoding="utf-8") as fh:
                fh.seek(0)
                lines = [ln for ln in fh.read().splitlines() if ln.strip()]
                if lines:
                    try:
                        self.prev_hash = json.loads(lines[-1]).get("hash", self.prev_hash)
                    except json.JSONDecodeError:
                        pass
                clean["prev_hash"] = self.prev_hash
                rec_hash = _hash_record(self.prev_hash, clean)
                clean["hash"] = rec_hash
                fh.write(json.dumps(clean, default=str) + "\n")
                fh.flush()
                self.prev_hash = rec_hash
        finally:
            if fd is not None:
                os.close(fd)
                lock_path.unlink(missing_ok=True)
        return clean


def verify_trace(trace_path: Path) -> tuple[bool, str]:
    """Verify hash chain integrity of a JSONL trace."""
    prev = "GENESIS"
    lines = [ln for ln in trace_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    if not lines:
        return False, "empty_trace"
    for idx, line in enumerate(lines, start=1):
        rec = json.loads(line)
        rec_hash = rec.pop("hash", None)
        if rec.get("prev_hash") != prev:
            return False, f"prev_hash mismatch at line {idx}"
        expected = _hash_record(prev, rec)
        if rec_hash != expected:
            return False, f"hash mismatch at line {idx}"
        prev = rec_hash
    return True, f"verified {len(lines)} records"


def replay_trace(trace_path: Path) -> list[dict[str, Any]]:
    """Reconstruct a run from its JSONL trace."""
    return [
        json.loads(ln)
        for ln in trace_path.read_text(encoding="utf-8").splitlines()
        if ln.strip()
    ]
