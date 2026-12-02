import os
from pathlib import Path

import pytest

from atlas.config import Settings
from atlas.llm import FakeLLM, StructuredLLM
from atlas.models import Hypotheses, Hypothesis, InvestigationPlan, Reproduction, State, Status
from atlas.orchestrator import Orchestrator


@pytest.mark.docker
@pytest.mark.skipif(os.getenv("ATLAS_TEST_DOCKER") != "1", reason="opt-in live Docker")
def test_real_differential_review(sample_git: Path, tmp_path: Path) -> None:
    hyp = Hypothesis(
        id="addition",
        path="calc.py",
        line=2,
        title="Addition became subtraction",
        explanation="add(1,2) must produce 3",
    )
    provider = FakeLLM(
        [
            InvestigationPlan(tools=["ruff"], reason="inspect"),
            Hypotheses(items=[hyp]),
            Reproduction(
                test_code="from calc import add\ndef test_add():\n    assert add(1, 2) == 3",
                rationale="Arithmetic contract",
            ),
        ]
    )
    config = Settings(_env_file=None, allowed_local_roots=[tmp_path], runs_dir=tmp_path / "runs")
    report = Orchestrator(config, StructuredLLM(provider)).run_local(sample_git, "base", "HEAD")
    assert report.state == State.DONE, report.error
    assert report.findings[0].verification.status == Status.VERIFIED
    assert [item.exit_code for item in report.findings[0].verification.executions] == [1, 0, 1]
