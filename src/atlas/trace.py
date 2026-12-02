"""Append-only structured events with redaction before JSON encoding."""

import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from atlas.models import RunTrace, State

_PATTERNS = [
    re.compile(r"(?:sk-ant-|sk-|gsk_|gh[pousr]_|github_pat_)[A-Za-z0-9_\-]{8,}"),
    re.compile(r"AKIA[A-Z0-9]{16}"),
    re.compile(r"(?i)(bearer\s+)[A-Za-z0-9._\-]{8,}"),
    re.compile(r"""(?i)((?:api[_-]?key|password|token|secret)["']?\s*[:=]\s*["'])[^"'\r\n]+"""),
    re.compile(r"(?i)((?:api[_-]?key|password|token|secret)\s*[:=]\s*)[^\s\"',}]+"),
    re.compile(
        r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----.*?-----END (?:RSA |EC |OPENSSH )?PRIVATE KEY-----",
        re.S,
    ),
]


def redact(text: str, secrets: tuple[str, ...] = ()) -> str:
    for secret in secrets:
        if secret:
            text = text.replace(secret, "[REDACTED]")
    for pattern in _PATTERNS:
        text = pattern.sub(lambda m: (m.group(1) if m.lastindex else "") + "[REDACTED]", text)
    return text


def scrub(value: Any, secrets: tuple[str, ...]) -> Any:
    if isinstance(value, str):
        return redact(value, secrets)
    if isinstance(value, dict):
        return {key: scrub(item, secrets) for key, item in value.items()}
    if isinstance(value, list):
        return [scrub(item, secrets) for item in value]
    return value


class TraceWriter:
    def __init__(self, directory: Path, run_id: str, secrets: tuple[str, ...] = ()) -> None:
        self.directory, self.run_id, self.secrets = directory, run_id, secrets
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
            stream.write(json.dumps(scrub(trace.model_dump(mode="json"), self.secrets)) + "\n")

    def save(self, name: str, content: str) -> None:
        if Path(name).name != name:
            raise ValueError("Artifact name must be a basename")
        if name.endswith(".json"):
            content = json.dumps(scrub(json.loads(content), self.secrets), indent=2)
        else:
            content = redact(content, self.secrets)
        (self.directory / name).write_text(content, encoding="utf-8")
