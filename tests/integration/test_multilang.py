import json
import os
import shutil
from pathlib import Path

import pytest

from atlas.agents.context import ContextAgent
from atlas.config import Settings
from atlas.llm import FakeLLM, StructuredLLM
from atlas.models import Hypotheses, Hypothesis, InvestigationPlan, Reproduction, State, Status
from atlas.orchestrator import Orchestrator
from atlas.sandbox import DockerSandbox
from atlas.tools import ToolRunner

pytestmark = [
    pytest.mark.docker,
    pytest.mark.skipif(os.getenv("ATLAS_TEST_DOCKER") != "1", reason="opt-in live Docker"),
]


@pytest.mark.parametrize(
    "extension,good,bad,node_code",
    [
        (
            "cjs",
            "exports.add = (a, b) => a + b;",
            "exports.add = (a, b) => a - b;",
            "console.log(require('./calc.cjs').add(1,2))",
        ),
        (
            "ts",
            "export function add(a: number, b: number): number { return a + b; }",
            "export function add(a: number, b: number): number { return a - b; }",
            "import('./calc.ts').then(m => console.log(m.add(1,2)))",
        ),
    ],
)
def test_native_javascript_typescript_regression(
    tmp_path: Path, extension: str, good: str, bad: str, node_code: str
) -> None:
    base, head = tmp_path / "base", tmp_path / "head"
    base.mkdir()
    head.mkdir()
    path = f"calc.{extension}"
    (base / path).write_text(good)
    (head / path).write_text(bad)
    diff = (
        f"diff --git a/{path} b/{path}\n--- a/{path}\n+++ b/{path}\n@@ -1 +1 @@\n-{good}\n+{bad}\n"
    )
    context = ContextAgent(Settings(_env_file=None)).build(
        "local", "base", "head", diff, head, base
    )
    code = f"""import subprocess

def test_regression():
    result = subprocess.run(['node', '-e', {node_code!r}], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == '3'
"""
    hyp = Hypothesis(
        id="add",
        path=path,
        line=1,
        title="Addition subtracts",
        explanation="Native function returns -1 instead of 3",
    )
    llm = StructuredLLM(
        FakeLLM(
            [
                InvestigationPlan(tools=["source-audit", "syntax"], reason="Inspect native code"),
                Hypotheses(items=[hyp]),
                Reproduction(test_code=code, rationale="Arithmetic contract"),
            ]
        )
    )

    def prepare(workspace: Path):
        shutil.copytree(base, workspace / "base")
        shutil.copytree(head, workspace / "head")
        return context

    config = Settings(_env_file=None, runs_dir=tmp_path / "runs")
    report = Orchestrator(config, llm, DockerSandbox()).run(prepare)
    assert report.state == State.DONE, report.error
    result = report.findings[0].verification
    assert result.status == Status.VERIFIED, result.evidence
    assert [item.exit_code for item in result.executions] == [1, 0, 1]
    assert report.tool_calls == 5


def test_runtime_inventory_and_format_checks(tmp_path: Path) -> None:
    sandbox = DockerSandbox()
    sandbox.preflight(require_multilang=True)
    result = ToolRunner(sandbox).run("source-audit", tmp_path)
    inventory = json.loads(result.stdout)
    assert all(inventory["runtimes"].values()), inventory
    for name, content in [
        ("valid.ts", "export const x: number = 1;"),
        ("bad.ts", "export const x: = ;"),
        ("bad.json", "{broken"),
    ]:
        (tmp_path / name).write_text(content)
        checked = ToolRunner(sandbox).run("syntax", tmp_path, path=name)
        assert (checked.exit_code == 0) == name.startswith("valid"), checked.stdout + checked.stderr


def test_native_compilers_and_interpreters(tmp_path: Path) -> None:
    code = """import pathlib, subprocess

def test_native_runtimes():
    programs = [
        ('hello.c', '#include <stdio.h>\\nint main(){printf("3");}', ['gcc', '/work/hello.c', '-o', '/work/c-app'], ['/work/c-app']),
        ('hello.cpp', '#include <iostream>\\nint main(){std::cout << 3;}', ['g++', '/work/hello.cpp', '-o', '/work/cpp-app'], ['/work/cpp-app']),
        ('hello.rs', 'fn main(){print!("3");}', ['rustc', '/work/hello.rs', '-o', '/work/rust-app'], ['/work/rust-app']),
        ('Hello.java', 'class Hello { public static void main(String[] args){System.out.print(3);} }', ['javac', '-d', '/work', '/work/Hello.java'], ['java', '-cp', '/work', 'Hello']),
    ]
    for name, text, compile_cmd, run_cmd in programs:
        pathlib.Path('/work', name).write_text(text)
        built = subprocess.run(compile_cmd, capture_output=True, text=True)
        assert built.returncode == 0, built.stderr
        result = subprocess.run(run_cmd, capture_output=True, text=True)
        assert result.returncode == 0, result.stderr
        assert result.stdout.strip() == '3'
    for command in [['ruby', '-e', 'print 1+2'], ['php', '-r', 'echo 1+2;'],
                    ['bash', '-c', 'echo $((1+2))'], ['lua', '-e', 'print(1+2)'],
                    ['perl', '-e', 'print 1+2'], ['sqlite3', ':memory:', 'SELECT 1+2;']]:
        result = subprocess.run(command, capture_output=True, text=True)
        assert result.returncode == 0, result.stderr
        assert result.stdout.strip() == '3'
    pathlib.Path('/work/hello.go').write_text('package main\\nimport "fmt"\\nfunc main(){fmt.Print(3)}')
    result = subprocess.run(['go', 'run', '/work/hello.go'], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == '3'
"""
    from atlas.tools.runner import REPRO_COMMAND

    result = DockerSandbox().execute(tmp_path, REPRO_COMMAND, test_code=code, timeout=90)
    assert result.exit_code == 0, result.stdout + result.stderr
