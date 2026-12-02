from pathlib import Path

import pytest

from atlas.agents.verifier import VerifierAgent, validate_test
from atlas.llm import FakeLLM, StructuredLLM
from atlas.models import Hypothesis, PullRequestContext, Reproduction, Status, ToolResult

TEST = "def test_regression():\n    assert 1 == 2\n"
FAIL = "FAILED ../test_atlas_repro.py::test_regression - AssertionError\n1 failed in 0.1s"


class SequenceExecutor:
    def __init__(self, results: list[tuple[int, str]]) -> None:
        self.results = list(results)
        self.paths: list[Path] = []

    def execute(
        self, repo: Path, command: list[str], *, test_code: str | None = None, timeout: float = 25
    ) -> ToolResult:
        self.paths.append(repo)
        code, output = self.results.pop(0)
        return ToolResult(tool="pytest", command=command, exit_code=code, stdout=output)


def verify(results: list[tuple[int, str]], codes: list[str] | None = None):
    provider = FakeLLM(
        [
            Reproduction(test_code=code, rationale="Expected behavior")
            for code in (codes or [TEST, TEST])
        ]
    )
    agent = VerifierAgent(StructuredLLM(provider), SequenceExecutor(results))
    context = PullRequestContext(repository="local", base_sha="a", head_sha="b", diff="")
    hyp = Hypothesis(id="h", path="a.py", line=1, title="suspected", explanation="check")
    return agent.verify(hyp, context, Path("base"), Path("head")), provider


def test_differential_verified() -> None:
    result, _ = verify([(1, FAIL), (0, "1 passed"), (1, FAIL)])
    assert result.status == Status.VERIFIED and len(result.executions) == 3


@pytest.mark.parametrize(
    "results,status",
    [
        ([(0, "1 passed")], Status.REJECTED),
        ([(2, "ERROR collecting: ImportError")] * 2, Status.UNVERIFIED),
        ([(1, FAIL), (1, FAIL)] * 2, Status.UNVERIFIED),
        ([(1, FAIL), (0, "1 passed"), (0, "1 passed")] * 2, Status.UNVERIFIED),
        ([(124, "timeout")] * 2, Status.UNVERIFIED),
    ],
)
def test_failures_never_become_verified(results, status) -> None:
    result, provider = verify(results)
    assert result.status == status
    if status == Status.UNVERIFIED:
        assert provider.requests[1]["payload"]["untrusted_data"]["previous_execution_error"]


def test_syntax_repair_is_bounded() -> None:
    result, _ = verify([], ["def broken(", "def broken("])
    assert result.status == Status.UNVERIFIED and result.attempts == 2


def test_no_assert_and_skips_are_not_proof() -> None:
    assert validate_test("def test_x():\n    pass")
    assert validate_test("import pytest\ndef test_x():\n    pytest.skip()\n    assert True")
