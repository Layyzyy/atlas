"""Differential execution decides status; model prose is never verification evidence."""

import ast
import re
from pathlib import Path

from atlas.languages import RUNTIMES, language_for
from atlas.llm import StructuredLLM
from atlas.models import (
    Hypothesis,
    PullRequestContext,
    Reproduction,
    Status,
    ToolResult,
    VerificationResult,
)
from atlas.sandbox import Executor
from atlas.tools.runner import REPRO_COMMAND


def validate_test(code: str) -> str:
    try:
        tree = ast.parse(code)
    except (SyntaxError, ValueError, RecursionError) as exc:
        return f"Invalid test syntax: {exc}"
    if not any(
        isinstance(node, ast.FunctionDef) and node.name.startswith("test_")
        for node in ast.walk(tree)
    ):
        return "A pytest test_ function is required"
    if not any(isinstance(node, ast.Assert) for node in ast.walk(tree)):
        return "A behavioral assert is required"
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            name = (
                node.func.attr
                if isinstance(node.func, ast.Attribute)
                else node.func.id
                if isinstance(node.func, ast.Name)
                else ""
            )
            if name in {"skip", "xfail", "raises", "exit", "_exit"}:
                return "Skip/xfail/raises/exit constructs cannot establish a regression"
        if (
            isinstance(node, ast.Assert)
            and isinstance(node.test, ast.Constant)
            and not node.test.value
        ):
            return "An unconditional failing assertion is not a reproducer"
    return ""


def failed_behaviorally(result: ToolResult) -> bool:
    text = result.stdout + result.stderr
    return (
        result.exit_code == 1
        and not result.timed_out
        and bool(re.search(r"\b[1-9]\d* failed\b", text))
        and "FAILED" in text
        and "test_atlas_repro.py" in text
        and not any(
            term in text
            for term in [
                "ERROR collecting",
                "SyntaxError",
                "ImportError",
                "ModuleNotFoundError",
                "INTERNALERROR",
            ]
        )
    )


def failure_signature(result: ToolResult) -> list[str]:
    return sorted(line.strip() for line in result.stdout.splitlines() if line.startswith("FAILED "))


class VerifierAgent:
    def __init__(self, llm: StructuredLLM, executor: Executor, timeout: float = 25) -> None:
        self.llm = llm
        self.executor = executor
        self.timeout = timeout

    def verify(
        self, hypothesis: Hypothesis, context: PullRequestContext, base: Path, head: Path
    ) -> VerificationResult:
        feedback = ""
        executions: list[ToolResult] = []
        code = ""
        for attempt in range(1, 3):
            reproduction = self.llm.ask(
                "reproduce",
                {
                    "hypothesis": hypothesis.model_dump(),
                    "source_language": language_for(hypothesis.path),
                    "runtime": RUNTIMES.get(
                        language_for(hypothesis.path),
                        "No bundled runtime; generic text contract only",
                    ),
                    "harness": "Python pytest driver; invoke native language code with subprocess inside Docker. Assert runtime availability separately and do not mistake missing dependencies for defects.",
                    "source": context.sources.get(hypothesis.path, "")[:20000],
                    "diff": context.file_diffs.get(hypothesis.path, context.diff)[:16000],
                    "previous_execution_error": feedback,
                    "instruction": "Assert correct behavior. The same test must pass on base and fail on head.",
                },
                Reproduction,
            )
            code = reproduction.test_code
            feedback = validate_test(code)
            if feedback:
                continue
            head_result = self.executor.execute(
                head, list(REPRO_COMMAND), test_code=code, timeout=self.timeout
            )
            head_result.revision = "head"
            executions.append(head_result)
            if head_result.exit_code == 0 and not head_result.timed_out:
                return self.result(
                    hypothesis,
                    Status.REJECTED,
                    "Reproducer passed on head; suspected issue was not observed",
                    code,
                    attempt,
                    executions,
                )
            if not failed_behaviorally(head_result):
                feedback = (
                    "Test failed for an invalid/infrastructure reason; repair it.\n"
                    + (head_result.stdout + head_result.stderr)[-6000:]
                )
                continue
            base_result = self.executor.execute(
                base, list(REPRO_COMMAND), test_code=code, timeout=self.timeout
            )
            base_result.revision = "base"
            executions.append(base_result)
            if base_result.exit_code != 0 or base_result.timed_out:
                feedback = (
                    "Test also fails on base; this does not establish a PR regression.\n"
                    + (base_result.stdout + base_result.stderr)[-6000:]
                )
                continue
            repeat = self.executor.execute(
                head, list(REPRO_COMMAND), test_code=code, timeout=self.timeout
            )
            repeat.revision = "head-repeat"
            executions.append(repeat)
            if failed_behaviorally(repeat) and failure_signature(repeat) == failure_signature(
                head_result
            ):
                return self.result(
                    hypothesis,
                    Status.VERIFIED,
                    "Identical test passed on base and failed behaviorally on head twice with the same failure signature, in fresh isolated containers",
                    code,
                    attempt,
                    executions,
                )
            feedback = (
                "Head failure was not stable across fresh containers; possible flaky test.\n"
                + (repeat.stdout + repeat.stderr)[-6000:]
            )
        return self.result(
            hypothesis,
            Status.UNVERIFIED,
            "Verification exhausted 2 attempts: " + feedback,
            code,
            2,
            executions,
        )

    @staticmethod
    def result(
        hypothesis: Hypothesis,
        status: Status,
        evidence: str,
        code: str,
        attempts: int,
        executions: list[ToolResult],
    ) -> VerificationResult:
        # The head execution is retained explicitly; executions contain all base/repeat observations.
        first = next((item for item in reversed(executions) if item.revision == "head"), None)
        return VerificationResult(
            hypothesis_id=hypothesis.id,
            status=status,
            evidence=evidence,
            command=first.command if first else [],
            stdout=first.stdout if first else "",
            stderr=first.stderr if first else "",
            exit_code=first.exit_code if first else None,
            duration=sum(item.duration for item in executions),
            test_code=code,
            attempts=attempts,
            executions=executions,
        )
