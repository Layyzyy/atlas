from pathlib import Path

import pytest

from atlas.models import ToolResult
from atlas.tools import ToolRunner


class RecordingExecutor:
    def __init__(self, output: str = "[]", exit_code: int = 0) -> None:
        self.output = output
        self.exit_code = exit_code
        self.commands: list[list[str]] = []

    def execute(
        self, repo: Path, command: list[str], *, test_code: str | None = None, timeout: float = 25
    ) -> ToolResult:
        self.commands.append(command)
        return ToolResult(
            tool=command[0], command=command, exit_code=self.exit_code, stdout=self.output
        )


@pytest.mark.parametrize(
    "tool,output",
    [
        ("ruff", '[{"code":"F821"}]'),
        ("bandit", '{"results":[{"test_id":"B105"}]}'),
        ("mypy", "a.py:1: error: wrong type"),
        ("pytest", "FAILED test_a.py::test_x"),
    ],
)
def test_parsers(tool: str, output: str, tmp_path: Path) -> None:
    fake = RecordingExecutor(output, 1)
    result = ToolRunner(fake).run(tool, tmp_path)
    assert result.diagnostics and result.exit_code == 1
    assert len(fake.commands) == 1


def test_tool_permission_and_malformed_output(tmp_path: Path) -> None:
    runner = ToolRunner(RecordingExecutor("not-json"))
    with pytest.raises(ValueError, match="not allowed"):
        runner.run("curl; rm -rf /", tmp_path)
    assert runner.run("ruff", tmp_path).diagnostics[0]["parse_error"]


def test_no_tests_is_preserved(tmp_path: Path) -> None:
    result = ToolRunner(RecordingExecutor("no tests ran", 5)).run("pytest", tmp_path)
    assert result.exit_code == 5
