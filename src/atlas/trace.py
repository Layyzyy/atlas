"""Append-only, redacted agent events; no environment or credentials are logged."""

import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from atlas.models import RunTrace, State

_PATTERNS = [
    re.compile(r"(?:sk-|ghp_|github_pat_|sk-ant-)[A-Za-z0-9_\-]{8,}"),
    re.compile(r"(?i)(authorization\s*[:=]\s*)(?:bearer\s+)?[^\s\"']+"),
    re.compile(r"(?i)((?:api[_-]?key|password|token|secret)\s*[:=]\s*[\"']?)[^\s\"',}]+"),
]


def redact(text: str) -> str:
    for pattern in _PATTERNS:
        text = pattern.sub(lambda m: (m.group(1) if m.lastindex else "") + "[REDACTED]", text)
    return text


class TraceWriter:
    def __init__(self, directory: Path, run_id: str) -> None:
        self.directory = directory
        self.run_id = run_id
        directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.path = directory / "trace.jsonl"

    def emit(self, state: State, event: str, **data: Any) -> None:
        trace = RunTrace(
            run_id=self.run_id,
            state=state,
            event=event,
            timestamp=datetime.now(UTC).isoformat(),
            data=data,
        )
        with self.path.open("a", encoding="utf-8") as stream:
            stream.write(redact(trace.model_dump_json()) + "\n")

    def save(self, name: str, content: str) -> None:
        (self.directory / name).write_text(redact(content), encoding="utf-8")
