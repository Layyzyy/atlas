from pathlib import Path
from unittest.mock import patch

import pytest

from atlas.config import Settings
from atlas.llm import FakeLLM, StructuredLLM
from atlas.models import InvestigationPlan, State
from atlas.orchestrator import Orchestrator
from atlas.sandbox import SandboxError


def settings(tmp_path: Path, **values) -> Settings:
    return Settings(
        _env_file=None, runs_dir=tmp_path / "runs", allowed_local_roots=[tmp_path], **values
    )


def test_sandbox_unavailable_never_falls_back(sample_git: Path, tmp_path: Path) -> None:
    with (
        patch(
            "atlas.sandbox.DockerSandbox.preflight", side_effect=SandboxError("sandbox unavailable")
        ),
        patch("atlas.sandbox.DockerSandbox.execute") as execute,
    ):
        report = Orchestrator(settings(tmp_path)).run_local(sample_git, "base", "HEAD")
    assert report.state == State.ABORTED
    execute.assert_not_called()


def test_missing_tool_aborts(sample_git: Path, tmp_path: Path) -> None:
    fake = FakeLLM([InvestigationPlan(tools=["ruff"], reason="scan")])
    with (
        patch("atlas.sandbox.DockerSandbox.preflight"),
        patch(
            "atlas.sandbox.DockerSandbox.execute", side_effect=SandboxError("sandbox tool missing")
        ),
    ):
        report = Orchestrator(settings(tmp_path), StructuredLLM(fake)).run_local(
            sample_git, "base", "HEAD"
        )
    assert report.state == State.ABORTED and "tool missing" in report.error


@pytest.mark.parametrize(
    "replies,error", [(["bad json"] * 3, "2 retries"), ([TimeoutError()], "timed out")]
)
def test_model_failures_are_recorded(sample_git: Path, tmp_path: Path, replies, error) -> None:
    with patch("atlas.sandbox.DockerSandbox.preflight"):
        engine = Orchestrator(settings(tmp_path), StructuredLLM(FakeLLM(replies)))
        report = engine.run_local(sample_git, "base", "HEAD")
    assert report.state == State.FAILED and error in report.error
    assert "llm_call" in engine.trace.path.read_text()


def test_wall_clock_exhaustion_stops_before_tools(sample_git: Path, tmp_path: Path) -> None:
    with patch("atlas.sandbox.DockerSandbox.execute") as execute:
        engine = Orchestrator(settings(tmp_path, max_seconds=0.00001))
        report = engine.run_local(sample_git, "base", "HEAD")
    assert report.state == State.ABORTED and "budget" in report.error
    execute.assert_not_called()
