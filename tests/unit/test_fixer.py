from pathlib import Path

from atlas.agents.fixer import Fixer
from atlas.llm import FakeLLM, StructuredLLM
from atlas.models import (
    Finding,
    Hypothesis,
    PatchProposal,
    RunReport,
    State,
    Status,
    ToolResult,
    VerificationResult,
)
from atlas.trace import TraceWriter


class FixExecutor:
    def __init__(self, code: int) -> None:
        self.code = code
        self.copies: list[Path] = []

    def execute(
        self, repo: Path, command: list[str], *, test_code: str | None = None, timeout: float = 25
    ) -> ToolResult:
        self.copies.append(repo)
        assert "return 3" in (repo / "a.py").read_text()
        return ToolResult(tool="pytest", command=command, exit_code=self.code)


def test_fix_is_disposable_and_tested(tmp_path: Path) -> None:
    head = tmp_path / "head"
    head.mkdir()
    (head / "a.py").write_text("def f():\n    return 2\n")
    finding = Finding(
        hypothesis=Hypothesis(id="h", path="a.py", line=2, title="wrong", explanation="why"),
        verification=VerificationResult(
            hypothesis_id="h",
            status=Status.VERIFIED,
            evidence="observed",
            test_code="def test_f():\n    assert f() == 3",
        ),
    )
    report = RunReport(run_id="x", state=State.FIX, findings=[finding])
    for exit_code in [0, 1]:
        output = tmp_path / str(exit_code)
        llm = StructuredLLM(
            FakeLLM(
                [
                    PatchProposal(
                        path="a.py", replacement="def f():\n    return 3\n", explanation="repair"
                    )
                ]
            )
        )
        executor = FixExecutor(exit_code)
        Fixer(llm, executor, TraceWriter(output, "x")).propose(report, head)
        assert "return 2" in (head / "a.py").read_text()
        assert len(executor.copies) == 2 and not executor.copies[0].exists()
        assert (output / ("fix.patch" if exit_code == 0 else "fix-rejected.patch")).exists()
