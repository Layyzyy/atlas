"""Validated boundaries shared by the agents."""

from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class State(StrEnum):
    START = "START"
    UNDERSTAND = "UNDERSTAND"
    INVESTIGATE = "INVESTIGATE"
    VERIFY = "VERIFY"
    DECIDE = "DECIDE"
    REPORT = "REPORT"
    FIX = "FIX"
    DONE = "DONE"
    FAILED = "FAILED"
    ABORTED = "ABORTED"


class Status(StrEnum):
    VERIFIED = "VERIFIED"
    UNVERIFIED = "UNVERIFIED"
    REJECTED = "REJECTED"


class RiskItem(Model):
    path: str
    line: int = Field(default=1, ge=1)
    symbol: str = "<module>"
    score: int = Field(default=1, ge=0, le=10)
    callers: list[str] = Field(default_factory=list)
    tests: list[str] = Field(default_factory=list)
    reason: str = "Changed source code"
    language: str = "python"


class PullRequestContext(Model):
    repository: str
    base_sha: str
    head_sha: str
    diff: str
    title: str = ""
    body: str = ""
    linked_issue: str = ""
    number: int | None = None
    risks: list[RiskItem] = Field(default_factory=list)
    sources: dict[str, str] = Field(default_factory=dict)
    truncated: bool = False
    changed_lines: dict[str, list[int]] = Field(default_factory=dict)
    languages: dict[str, int] = Field(default_factory=dict)
    skipped_files: dict[str, str] = Field(default_factory=dict)
    file_diffs: dict[str, str] = Field(default_factory=dict)
    coverage_warnings: list[str] = Field(default_factory=list)


class ToolResult(Model):
    tool: str
    command: list[str]
    exit_code: int
    stdout: str = ""
    stderr: str = ""
    duration: float = 0
    timed_out: bool = False
    revision: str = ""
    diagnostics: list[dict[str, Any]] = Field(default_factory=list)


class Hypothesis(Model):
    id: str = Field(min_length=1, max_length=100)
    path: str
    line: int = Field(ge=1)
    title: str = Field(min_length=1, max_length=200)
    explanation: str = Field(min_length=1, max_length=4000)
    category: Literal["bug", "security", "breaking-api", "missing-tests"] = "bug"
    severity: Literal["low", "medium", "high", "critical"] = "medium"


class Hypotheses(Model):
    items: list[Hypothesis] = Field(default_factory=list, max_length=30)


class InvestigationPlan(Model):
    tools: list[Literal["ruff", "mypy", "bandit", "pytest", "source-audit", "syntax"]] = Field(
        max_length=4
    )
    reason: str = Field(max_length=1000)


class Reproduction(Model):
    test_code: str = Field(min_length=1, max_length=16000)
    rationale: str = Field(max_length=2000)


class VerificationResult(Model):
    hypothesis_id: str
    status: Status
    evidence: str
    command: list[str] = Field(default_factory=list)
    stdout: str = ""
    stderr: str = ""
    exit_code: int | None = None
    duration: float = 0
    test_code: str = ""
    attempts: int = 0
    executions: list[ToolResult] = Field(default_factory=list)


class Finding(Model):
    hypothesis: Hypothesis
    verification: VerificationResult


class RunTrace(Model):
    run_id: str
    state: State
    event: str
    timestamp: str
    data: dict[str, Any] = Field(default_factory=dict)


class RunReport(Model):
    run_id: str
    state: State
    context: PullRequestContext | None = None
    findings: list[Finding] = Field(default_factory=list)
    error: str = ""
    tokens: int = 0
    tool_calls: int = 0
    duration: float = 0
    provider: str = ""


class PatchProposal(Model):
    path: str
    replacement: str = Field(max_length=200000)
    explanation: str = Field(max_length=2000)
