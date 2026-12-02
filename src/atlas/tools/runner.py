"""Guarded tool selection and parsed diagnostics. All commands go through Executor."""

import json
from pathlib import Path
from typing import Any

from atlas.agents.context import safe_path
from atlas.models import ToolResult
from atlas.sandbox import Executor

COMMANDS: dict[str, list[str]] = {
    "source-audit": ["python", "-I", "/opt/atlas/checks.py", "inventory"],
    "syntax": ["python", "-I", "/opt/atlas/checks.py", "syntax"],
    "ruff": ["ruff", "check", "--isolated", "--output-format", "json", "."],
    "mypy": [
        "mypy",
        "--config-file=/dev/null",
        "--no-incremental",
        "--ignore-missing-imports",
        ".",
    ],
    "bandit": ["bandit", "-r", ".", "-f", "json", "--ignore-nosec"],
    "pytest": ["python", "-m", "pytest", "-q", "-o", "addopts=", "-p", "no:cacheprovider"],
}
REPRO_COMMAND = [
    "python",
    "-m",
    "pytest",
    "-q",
    "-c",
    "/dev/null",
    "--confcutdir=/work",
    "-p",
    "no:cacheprovider",
    "/work/test_atlas_repro.py",
]


class ToolRunner:
    def __init__(self, executor: Executor, timeout: float = 25) -> None:
        self.executor = executor
        self.timeout = timeout

    def run(self, tool: str, repo: Path, *, path: str | None = None) -> ToolResult:
        if tool not in COMMANDS:
            raise ValueError(f"Tool {tool!r} is not allowed")
        command = list(COMMANDS[tool])
        if tool == "syntax":
            if path is None:
                raise ValueError("A repository-relative syntax target is required")
            safe_path(path)
            command.extend(["--", "./" + path])
        result = self.executor.execute(repo, command, timeout=self.timeout)
        diagnostics: list[dict[str, Any]] = []
        if tool in {"ruff", "bandit", "source-audit", "syntax"} and not result.timed_out:
            try:
                parsed = json.loads(result.stdout)
                entries = parsed.get("results", []) if isinstance(parsed, dict) else parsed
                if isinstance(entries, list):
                    diagnostics = [item for item in entries if isinstance(item, dict)][:100]
            except (ValueError, TypeError):
                diagnostics = [{"parse_error": "Tool output was not valid JSON"}]
        elif tool == "mypy":
            diagnostics = [
                {"message": line} for line in result.stdout.splitlines()[:100] if ": error:" in line
            ]
        elif tool == "pytest":
            diagnostics = [
                {"message": line}
                for line in result.stdout.splitlines()[-20:]
                if any(term in line for term in ["FAILED", "ERROR", "passed", "no tests ran"])
            ]
        return result.model_copy(update={"tool": tool, "diagnostics": diagnostics})
