from pathlib import Path

import pytest
from rich.console import Console

from atlas.agents.context import ContextAgent
from atlas.agents.investigator import InvestigatorAgent
from atlas.config import Settings
from atlas.languages import allowed_tools, language_for
from atlas.llm import FakeLLM, StructuredLLM
from atlas.models import Hypotheses, Hypothesis, InvestigationPlan, RunReport, State, ToolResult
from atlas.reporting import markdown_report, print_report
from atlas.tools import ToolRunner


@pytest.mark.parametrize(
    "path,language",
    [
        ("src/a.ts", "typescript"),
        ("ui/a.tsx", "tsx"),
        ("x.cpp", "cpp"),
        ("x.swift", "swift"),
        ("schema.prisma", "prisma"),
        ("x.unknown", "text"),
        ("Dockerfile", "dockerfile"),
        ("x.sql", "sql"),
        ("x.cs", "csharp"),
        ("x.go", "go"),
        ("x.rs", "rust"),
    ],
)
def test_language_detection(path: str, language: str) -> None:
    assert language_for(path) == language


def diff(path: str, old: str = "old", new: str = "new") -> str:
    return (
        f"diff --git a/{path} b/{path}\n--- a/{path}\n+++ b/{path}\n@@ -1 +1 @@\n-{old}\n+{new}\n"
    )


def test_all_changed_paths_survive_diff_truncation(tmp_path: Path) -> None:
    (tmp_path / "README.md").write_text("documentation")
    (tmp_path / "auth.ts").write_text("export const allowed = true;")
    (tmp_path / "schema.prisma").write_text("model User { id Int @id }")
    (tmp_path / "module.strange").write_text("some language")
    full_diff = (
        diff("README.md", new="x" * 1000)
        + diff("auth.ts")
        + diff("schema.prisma")
        + diff("module.strange")
    )
    c = ContextAgent(Settings(_env_file=None, max_diff_chars=100)).build(
        "local", "a", "b", full_diff, tmp_path, tmp_path
    )
    assert c.truncated
    assert {"auth.ts", "schema.prisma", "module.strange"} <= {r.path for r in c.risks}
    assert c.file_diffs["auth.ts"].startswith("diff --git")
    assert c.languages["typescript"] == 1 and c.languages["prisma"] == 1


def test_binary_and_credential_changes_are_explicitly_skipped(tmp_path: Path) -> None:
    (tmp_path / "image.dat").write_bytes(b"\x00\xff")
    (tmp_path / ".env.local").write_text("PRIVATE_VALUE=do-not-read")
    c = ContextAgent(Settings(_env_file=None)).build(
        "local", "a", "b", diff("image.dat") + diff(".env.local"), tmp_path, tmp_path
    )
    assert not c.risks and c.coverage_warnings
    assert set(c.skipped_files) == {"image.dat", ".env.local"}
    assert not c.sources


class Recorder:
    def __init__(self) -> None:
        self.commands: list[list[str]] = []

    def execute(
        self, repo: Path, command: list[str], *, test_code: str | None = None, timeout: float = 25
    ) -> ToolResult:
        self.commands.append(command)
        return ToolResult(
            tool="python",
            command=command,
            exit_code=0,
            stdout='{"results":[],"runtimes":{"node":true}}',
        )


def test_wrong_language_tool_choices_cannot_run(tmp_path: Path) -> None:
    (tmp_path / "calc.ts").write_text("export const result: number = 1;")
    context = ContextAgent(Settings(_env_file=None)).build(
        "local", "a", "b", diff("calc.ts"), tmp_path, tmp_path
    )
    hyp = Hypothesis(
        id="x", path="calc.ts", line=1, title="Suspicion", explanation="Observe runtime behavior"
    )
    llm = StructuredLLM(
        FakeLLM(
            [
                InvestigationPlan(tools=["pytest"], reason="incorrect choice"),
                Hypotheses(items=[hyp]),
            ]
        )
    )
    recorder = Recorder()
    found = InvestigatorAgent(llm, ToolRunner(recorder)).investigate(context, tmp_path)
    assert found == [hyp]
    assert len(recorder.commands) == 2
    assert recorder.commands[-1][-1] == "./calc.ts"
    assert all("pytest" not in command for command in recorder.commands)
    assert allowed_tools("prisma") == ["source-audit"]


def test_noop_report_does_not_look_like_a_clean_review(tmp_path: Path) -> None:
    context = ContextAgent(Settings(_env_file=None)).build(
        "local", "a", "b", "", tmp_path, tmp_path
    )
    report = RunReport(run_id="x", state=State.DONE, context=context)
    assert "No reviewable text changes" in markdown_report(report)
    console = Console(record=True)
    print_report(report, console)
    assert "no tools or model review" in console.export_text()


def test_syntax_target_cannot_escape(tmp_path: Path) -> None:
    recorder = Recorder()
    with pytest.raises(ValueError):
        ToolRunner(recorder).run("syntax", tmp_path, path="../escape.ts")
    assert not recorder.commands
