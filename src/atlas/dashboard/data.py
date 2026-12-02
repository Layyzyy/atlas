import json
from pathlib import Path

from pydantic import ValidationError

from atlas.models import RunReport, RunTrace


def load_reports(roots: list[Path]) -> list[tuple[Path, RunReport]]:
    reports: list[tuple[Path, RunReport]] = []
    for root in roots:
        if not root.is_dir():
            continue
        for file in root.glob("*/report.json"):
            if file.is_symlink() or file.stat().st_size > 5_000_000:
                continue
            try:
                reports.append((file.parent, RunReport.model_validate_json(file.read_text())))
            except (OSError, ValidationError):
                continue
    return sorted(reports, key=lambda row: row[0].stat().st_mtime, reverse=True)


def load_trace(directory: Path) -> list[RunTrace]:
    path = directory / "trace.jsonl"
    if not path.is_file() or path.is_symlink() or path.stat().st_size > 20_000_000:
        return []
    events: list[RunTrace] = []
    for row in path.read_text().splitlines():
        try:
            events.append(RunTrace.model_validate(json.loads(row)))
        except (ValueError, ValidationError):
            continue
    return events
