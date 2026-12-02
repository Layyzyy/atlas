"""Bounded state machine controlling all agents and capability use."""

import tempfile
import time
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

from atlas.agents.context import ContextAgent
from atlas.agents.investigator import InvestigatorAgent
from atlas.agents.verifier import VerifierAgent
from atlas.config import Settings
from atlas.github import GitHubError
from atlas.llm import LLMError, StructuredLLM, create_llm
from atlas.models import Finding, PullRequestContext, RunReport, State, ToolResult
from atlas.reporting import markdown_report
from atlas.sandbox import DockerSandbox, Executor, SandboxError
from atlas.tools import ToolRunner
from atlas.trace import TraceWriter

TRANSITIONS: dict[State, set[State]] = {
    State.START: {State.UNDERSTAND},
    State.UNDERSTAND: {State.INVESTIGATE},
    State.INVESTIGATE: {State.VERIFY},
    State.VERIFY: {State.DECIDE},
    State.DECIDE: {State.REPORT},
    State.REPORT: {State.FIX, State.DONE},
    State.FIX: {State.DONE},
    State.DONE: set(),
    State.FAILED: set(),
    State.ABORTED: set(),
}


class BudgetExceeded(RuntimeError):
    pass


class BudgetExecutor:
    def __init__(
        self,
        executor: Executor,
        config: Settings,
        trace: TraceWriter,
        state: Callable[[], State],
        started: float,
    ) -> None:
        self.executor, self.config, self.trace, self.state = executor, config, trace, state
        self.started = started
        self.calls = 0

    def check(self) -> float:
        remaining = self.config.max_seconds - (time.monotonic() - self.started)
        if remaining <= 0:
            raise BudgetExceeded("Wall-clock budget exhausted")
        return remaining

    def execute(
        self, repo: Path, command: list[str], *, test_code: str | None = None, timeout: float = 25
    ) -> ToolResult:
        remaining = self.check()
        if self.calls >= self.config.max_tool_calls:
            raise BudgetExceeded("Tool-call budget exhausted")
        self.calls += 1
        self.trace.emit(
            self.state(), "tool_call", command=command, revision=repo.name, input=test_code
        )
        try:
            result = self.executor.execute(
                repo, command, test_code=test_code, timeout=min(timeout, remaining)
            )
        except Exception as exc:
            self.trace.emit(self.state(), "tool_error", kind=type(exc).__name__)
            raise
        self.trace.emit(
            self.state(), "tool_result", **(result.model_dump() | {"revision": repo.name})
        )
        self.check()
        return result


class Orchestrator:
    def __init__(
        self, config: Settings, llm: StructuredLLM | None = None, sandbox: Executor | None = None
    ) -> None:
        self.config = config
        self.llm = llm
        self.sandbox = sandbox or DockerSandbox(config.sandbox_image)
        self.state = State.START
        self.run_id = uuid.uuid4().hex[:12]
        self.trace = TraceWriter(
            config.runs_dir / self.run_id,
            self.run_id,
            (config.llm_api_key.get_secret_value(), config.github_token.get_secret_value()),
        )
        self.report = RunReport(run_id=self.run_id, state=self.state, provider=config.llm_provider)
        self.started = time.monotonic()
        self.budget = BudgetExecutor(
            self.sandbox, config, self.trace, lambda: self.state, self.started
        )
        self.llm_cursor = 0

    def transition(self, state: State) -> None:
        if state not in {State.FAILED, State.ABORTED} and state not in TRANSITIONS[self.state]:
            raise RuntimeError(f"Invalid transition {self.state} -> {state}")
        if self.state in {State.DONE, State.ABORTED, State.FAILED}:
            raise RuntimeError("Terminal state cannot transition")
        self.state = state
        self.report.state = state
        self.trace.emit(state, "transition")

    def flush_llm(self) -> None:
        if self.llm:
            for event in self.llm.events[self.llm_cursor :]:
                self.trace.emit(self.state, "llm_call", **event)
            self.llm_cursor = len(self.llm.events)

    def record_llm(self, event: dict[str, Any]) -> None:
        self.trace.emit(self.state, "llm_call", **event)
        self.llm_cursor = len(self.llm.events) if self.llm else 0

    def run_local(self, repo: Path, base: str, head: str, *, fix: bool = False) -> RunReport:
        def prepare(workspace: Path) -> PullRequestContext:
            return ContextAgent(self.config).local(repo, base, head, workspace)

        return self.run(prepare, fix=fix)

    def run(self, prepare: Callable[[Path], PullRequestContext], *, fix: bool = False) -> RunReport:
        self.trace.emit(
            State.START,
            "start",
            provider=self.config.llm_provider,
            budgets={
                "hypotheses": self.config.max_hypotheses,
                "tools": self.config.max_tool_calls,
                "tokens": self.config.max_tokens,
                "seconds": self.config.max_seconds,
            },
        )
        try:
            self.transition(State.UNDERSTAND)
            with tempfile.TemporaryDirectory(prefix="atlas-") as directory:
                workspace = Path(directory)
                context = prepare(workspace)
                self.report.context = context
                self.trace.emit(
                    self.state,
                    "context",
                    risks=[risk.model_dump() for risk in context.risks],
                    truncated=context.truncated,
                    base=context.base_sha,
                    head=context.head_sha,
                )
                self.budget.check()
                if isinstance(self.sandbox, DockerSandbox):
                    self.sandbox.preflight(
                        require_multilang=any(risk.language != "python" for risk in context.risks)
                    )
                self.llm = self.llm or create_llm(self.config)
                self.llm.deadline = self.started + self.config.max_seconds
                self.llm.on_event = self.record_llm
                self.transition(State.INVESTIGATE)
                investigator = InvestigatorAgent(
                    self.llm,
                    ToolRunner(self.budget, self.config.tool_timeout),
                    self.config.max_hypotheses,
                )
                hypotheses = investigator.investigate(context, workspace / "head")
                self.flush_llm()
                self.transition(State.VERIFY)
                seen: set[tuple[str, int, str]] = set()
                verifier = VerifierAgent(self.llm, self.budget, self.config.tool_timeout)
                for hypothesis in hypotheses:
                    self.budget.check()
                    key = (hypothesis.path, hypothesis.line, hypothesis.category)
                    if key in seen:
                        self.trace.emit(self.state, "deduplicated", hypothesis=hypothesis.id)
                        continue
                    seen.add(key)
                    result = verifier.verify(
                        hypothesis, context, workspace / "base", workspace / "head"
                    )
                    self.report.findings.append(Finding(hypothesis=hypothesis, verification=result))
                    self.trace.emit(self.state, "verification", **result.model_dump())
                    self.flush_llm()
                self.transition(State.DECIDE)
                ranks = {"critical": 0, "high": 1, "medium": 2, "low": 3}
                self.report.findings.sort(key=lambda item: ranks[item.hypothesis.severity])
                self.budget.check()
                self.transition(State.REPORT)
                if fix:
                    self.transition(State.FIX)
                    from atlas.agents.fixer import Fixer

                    Fixer(self.llm, self.budget, self.trace).propose(
                        self.report, workspace / "head"
                    )
                self.budget.check()
                self.transition(State.DONE)
        except (PermissionError, SandboxError, BudgetExceeded) as exc:
            self.report.error = str(exc)
            self.transition(State.ABORTED)
        except (LLMError, GitHubError) as exc:
            self.report.error = str(exc)
            self.transition(State.ABORTED if "budget" in str(exc).lower() else State.FAILED)
        except (Exception, KeyboardInterrupt) as exc:
            self.report.error = (
                str(exc)
                if isinstance(exc, (ValueError, KeyboardInterrupt))
                else f"{type(exc).__name__}: review failed"
            )
            self.transition(State.ABORTED if isinstance(exc, KeyboardInterrupt) else State.FAILED)
        finally:
            self.flush_llm()
            self.report.tokens = self.llm.tokens if self.llm else 0
            self.report.tool_calls = self.budget.calls
            self.report.duration = time.monotonic() - self.started
            self.trace.save("report.json", self.report.model_dump_json(indent=2))
            self.trace.save("report.md", markdown_report(self.report))
            self.trace.emit(
                self.state,
                "finished",
                duration=self.report.duration,
                tool_calls=self.report.tool_calls,
                tokens=self.report.tokens,
                token_usage_measured=self.llm.measured if self.llm else False,
            )
        return self.report
