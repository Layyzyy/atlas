import json
from pathlib import Path

import pytest

from atlas.config import Settings
from atlas.llm import FakeLLM, StructuredLLM
from atlas.models import Hypotheses, Hypothesis, InvestigationPlan, Reproduction, State, ToolResult
from atlas.orchestrator import Orchestrator


class SuccessfulExecutor:
    def execute(
        self, repo: Path, command: list[str], *, test_code: str | None = None, timeout: float = 25
    ) -> ToolResult:
        if test_code and repo.name == "head":
            return ToolResult(
                tool="pytest",
                command=command,
                exit_code=1,
                stdout="FAILED ../test_atlas_repro.py::test_add - AssertionError\n1 failed",
            )
        return ToolResult(
            tool=command[0], command=command, exit_code=0, stdout="1 passed" if test_code else "[]"
        )


def make_run(sample_git: Path, tmp_path: Path, **overrides):
    h = Hypothesis(
        id="add",
        path="calc.py",
        line=2,
        title="Addition subtracts",
        explanation="add(1,2) must equal 3",
    )
    llm = StructuredLLM(
        FakeLLM(
            [
                InvestigationPlan(tools=["ruff"], reason="check"),
                Hypotheses(items=[h, h]),
                Reproduction(
                    test_code="from calc import add\ndef test_add():\n    assert add(1, 2) == 3",
                    rationale="contract",
                ),
            ]
        )
    )
    cfg = Settings(
        _env_file=None, runs_dir=tmp_path / "runs", allowed_local_roots=[tmp_path], **overrides
    )
    engine = Orchestrator(cfg, llm, SuccessfulExecutor())
    return engine.run_local(sample_git, "base", "HEAD"), engine


def test_state_machine_dedup_and_evidence(sample_git: Path, tmp_path: Path) -> None:
    report, engine = make_run(sample_git, tmp_path)
    assert report.state == State.DONE and len(report.findings) == 1
    assert report.findings[0].verification.status == "VERIFIED"
    events = [json.loads(row) for row in engine.trace.path.read_text().splitlines()]
    states = [row["state"] for row in events if row["event"] == "transition"]
    assert states == ["UNDERSTAND", "INVESTIGATE", "VERIFY", "DECIDE", "REPORT", "DONE"]
    assert report.tool_calls == 4
    assert any(row["event"] == "deduplicated" for row in events)
    with pytest.raises(RuntimeError):
        engine.transition(State.START)


def test_tool_budget_aborts(sample_git: Path, tmp_path: Path) -> None:
    report, _ = make_run(sample_git, tmp_path, max_tool_calls=1)
    assert report.state == State.ABORTED and "budget" in report.error


def test_allowlist_failure_is_saved(sample_git: Path, tmp_path: Path) -> None:
    config = Settings(_env_file=None, runs_dir=tmp_path / "runs", allowed_local_roots=[])
    report = Orchestrator(config, sandbox=SuccessfulExecutor()).run_local(
        sample_git, "base", "HEAD"
    )
    assert report.state == State.ABORTED
    assert (config.runs_dir / report.run_id / "report.json").is_file()
