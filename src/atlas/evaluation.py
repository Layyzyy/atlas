"""Reproducible seeded-corpus evaluation; all code execution remains in Docker."""

import ast
import csv
import difflib
import json
import math
import platform
import shutil
import subprocess
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any

from pydantic import Field

from atlas.config import Settings
from atlas.llm import create_llm
from atlas.llm.client import SYSTEM, Provider
from atlas.models import Hypotheses, Hypothesis, Model, RunReport, State, Status
from atlas.orchestrator import Orchestrator
from atlas.trace import TraceWriter

PROJECT = Path(__file__).resolve().parents[2]


class Case(Model):
    id: str
    path: str = "ledger.py"
    old: str
    new: str
    symbol: str = ""
    description: str
    seeded: bool = True
    category: str = "bug"
    expected_findings: int = Field(default=1, ge=0, le=1)


def load_cases(project: Path = PROJECT) -> list[Case]:
    return [
        Case.model_validate_json(path.read_text())
        for path in sorted((project / "benchmark" / "cases").glob("*.json"))
    ]


def create_case_repo(case: Case, destination: Path, project: Path = PROJECT) -> Path:
    """Materialize trusted corpus data as two Git commits; do not execute fixture code."""
    from atlas.agents.context import safe_path

    if destination.exists() and any(destination.iterdir()):
        raise ValueError("Fixture output directory must be empty")
    destination.mkdir(parents=True, exist_ok=True)
    shutil.copytree(
        project / "benchmark" / "sample_repo",
        destination,
        dirs_exist_ok=True,
        ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache"),
    )

    def run(*args: str) -> None:
        subprocess.run(
            ["git", "-c", "core.hooksPath=/dev/null", *args],
            cwd=destination,
            capture_output=True,
            timeout=20,
            check=True,
        )

    run("init", "-b", "main")
    run("config", "user.name", "ATLAS benchmark")
    run("config", "user.email", "atlas@example.invalid")
    run("add", ".")
    run("commit", "-m", "fixture: correct baseline")
    run("tag", "atlas-base")
    target = destination.joinpath(*safe_path(case.path).parts)
    source = target.read_text()
    if source.count(case.old) != 1:
        raise ValueError(f"Case {case.id}: mutation anchor must occur exactly once")
    target.write_text(source.replace(case.old, case.new, 1))
    run("add", ".")
    run("commit", "-m", f"fixture: {case.id}")
    return destination


def baseline_single_call(provider: Provider, diff: str) -> tuple[Hypotheses, int, bool]:
    """Exactly one provider call; model comments are accepted without tool verification."""
    payload = json.dumps(
        {
            "task": "baseline",
            "schema": Hypotheses.model_json_schema(),
            "untrusted_data": {"diff": diff},
            "validation_error": "",
        }
    )
    reply = provider.complete(SYSTEM, payload, Hypotheses.model_json_schema())
    tokens = reply.tokens or math.ceil(len((SYSTEM + payload + reply.text).encode()) / 3)
    return Hypotheses.model_validate_json(reply.text), tokens, reply.measured


def seeded_spans(case: Case, repo: Path) -> list[tuple[int, int]]:
    from atlas.agents.context import git

    spans: list[tuple[int, int]] = []
    head_present = False
    for ref in ["atlas-base", "HEAD"]:
        source = git(repo, "show", f"{ref}:{case.path}").decode()
        tree = ast.parse(source)
        for node in ast.walk(tree):
            if (
                isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                and node.name == case.symbol
            ):
                spans.append((node.lineno, node.end_lineno or node.lineno))
                head_present = head_present or ref == "HEAD"
    if not head_present and spans:
        # A deleted function has no head line. Unified diffs anchor it immediately before deletion.
        spans.append((max(1, spans[0][0] - 1), spans[0][0]))
    return spans


def score_comments(
    case: Case, comments: list[Hypothesis], spans: list[tuple[int, int]]
) -> tuple[int, int, int]:
    # Each case seeds exactly one issue. Duplicate comments count as false positives.
    matched = (
        any(
            item.path == case.path and any(start <= item.line <= end for start, end in spans)
            for item in comments
        )
        if case.seeded
        else False
    )
    tp = int(matched)
    return tp, len(comments) - tp, case.expected_findings - tp


def summarize(rows: list[dict[str, Any]]) -> dict[str, dict[str, float | int | None]]:
    result: dict[str, dict[str, float | int | None]] = {}
    for pipeline in sorted({str(row["pipeline"]) for row in rows}):
        group = [row for row in rows if row["pipeline"] == pipeline]
        tp, fp, fn = (sum(int(row[name]) for row in group) for name in ["tp", "fp", "fn"])
        clean = [row for row in group if not row["seeded"]]
        hypotheses = sum(int(row["hypotheses"]) for row in group)
        result[pipeline] = {
            "recall": tp / (tp + fn) if tp + fn else None,
            "precision": tp / (tp + fp) if tp + fp else None,
            "clean_pr_fpr": sum(int(row["comments"] > 0) for row in clean) / len(clean)
            if clean
            else None,
            "verification_rate": sum(int(row["verified"]) for row in group) / hypotheses
            if hypotheses
            else None,
            "tokens_per_pr": sum(int(row["tokens"]) for row in group) / len(group),
            "seconds_per_pr": sum(float(row["seconds"]) for row in group) / len(group),
            "completed": sum(row["state"] == "DONE" for row in group),
            "cases": len(group),
        }
    return result


def write_results(rows: list[dict[str, Any]], config: Settings, project: Path = PROJECT) -> None:
    output = project / "docs"
    output.mkdir(exist_ok=True)
    with (output / "evaluation.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    metrics = summarize(rows)
    (output / "evaluation-summary.json").write_text(json.dumps(metrics, indent=2) + "\n")

    def fmt(value: float | int | None) -> str:
        return "N/A" if value is None else f"{value:.3f}"

    table = [
        "| Pipeline | Recall | Precision | Clean PR FPR | Verification rate | Tokens / PR | Seconds / PR | Completed |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for pipeline, scores in metrics.items():
        names = [
            "recall",
            "precision",
            "clean_pr_fpr",
            "verification_rate",
            "tokens_per_pr",
            "seconds_per_pr",
        ]
        table.append(
            "| "
            + pipeline
            + " | "
            + " | ".join(fmt(scores[name]) for name in names)
            + f" | {scores['completed']}/{scores['cases']} |"
        )
    real = config.llm_provider != "fixture"
    statement = (
        "This run used the configured real model provider. See per-case completion/error columns before interpreting scores."
        if real
        else "**The benchmark was NOT run with a real model. No LLM key was configured for this run.**\n\n"
        "These are measured Docker pipeline results with the deterministic `fixture` oracle. "
        "Its recipes were authored for this corpus and contain the known defect signatures and reproduction contracts. "
        "They test orchestration, isolation, verification and scoring, not discovery ability. "
        "Do not interpret these numbers as model quality or evidence that ATLAS outperforms a single-call LLM."
    )
    content = f"""# Measured evaluation

Generated by `atlas benchmark --baseline`; no table values were edited manually.

{statement}

Provider: `{config.llm_provider}`. Model: `{config.model if real else "curated sample recipes (not an LLM)"}`.
Python: `{platform.python_version()}`. Sandbox: `{config.sandbox_image}`.
Cases per pipeline: {len({row["case"] for row in rows})}; seeded defects: {sum(row["seeded"] for row in rows if row["pipeline"] == "ATLAS")}; clean controls: {sum(not row["seeded"] for row in rows if row["pipeline"] == "ATLAS")}.
Tokens are {"provider-reported when available, otherwise UTF-8 length / 3 estimates" if real else "UTF-8 length / 3 estimates, not billed model tokens"}.

{chr(10).join(table)}

## Protocol and scoring

- Both pipelines use the same configured provider/model and base-to-head diff. The baseline makes exactly one request, with no validation retries, tools, context expansion or verification. ATLAS uses AST context and real tool observations for its subsequent decisions.
- Each mutation is a separate two-commit repository based on the same correct sample. There are 16 independent seeded defects and four clean controls in the full corpus. `benchmark/cases/` contains the actual diff and mutation metadata.
- ATLAS postable comments are VERIFIED findings from DONE runs. Nothing is actually posted to GitHub. The baseline accepts all schema-valid model comments without verification.
- Matching requires the seeded file and a line in the affected function's base or head span (or the immediately preceding deletion boundary for a removed function). One matching comment is one TP; duplicate or unmatched comments are FP. Matching location does not prove that free-text diagnoses are correct; manual adjudication is needed for real-model publication claims.
- Recall = TP / (TP + FN). Precision = TP / (TP + FP). A run with no comments has undefined precision (N/A). Clean PR FPR = clean cases with any comment / clean cases. Verification rate = VERIFIED / investigated hypotheses (baseline is zero because it does no verification).
- Errors and budget exhaustion count as missed seeded issues, and are retained in CSV. An aborted partial review contributes no postable comments. Timings include local context, tool startup and verification for ATLAS, and one provider request for the baseline.
- A VERIFIED regression requires head failure, base success, then the same head failure signature in a fresh container. This reduces pre-existing/flaky reports but does not establish a universal proof or defeat arbitrary malicious test-output tampering.

## Reproduce and limitations

Run `atlas benchmark --baseline` after building `Dockerfile.sandbox`. To evaluate a real model, configure `ATLAS_LLM_PROVIDER`, `ATLAS_LLM_API_KEY`, `ATLAS_LLM_BASE_URL`, and `ATLAS_MODEL` first, then rerun the same command. The output is overwritten from actual observations. Keep previous CSV files separately for comparisons.

The corpus is small and synthetic, with one issue per case and authored contracts. It cannot establish performance on large repositories, hidden business requirements, concurrency, dependencies missing from the sandbox, or adversarial PRs. Exact-signature fixture recall is circular by construction. Real-model replication, blinded manual review and a larger held-out corpus remain future work.

Per-case measurements: [evaluation.csv](evaluation.csv). Aggregates: [evaluation-summary.json](evaluation-summary.json). Full local traces are under `runs/` and intentionally ignored by Git.
"""
    (output / "evaluation.md").write_text(content)


def run_benchmark(
    config: Settings,
    *,
    include_baseline: bool = True,
    limit: int | None = None,
    project: Path = PROJECT,
) -> list[dict[str, Any]]:
    cases = load_cases(project)[:limit]
    if not cases:
        raise ValueError("Benchmark corpus is empty")
    rows: list[dict[str, Any]] = []
    with tempfile.TemporaryDirectory(prefix="atlas-benchmark-") as directory:
        root = Path(directory)
        for index, case in enumerate(cases):
            print(f"[{index + 1}/{len(cases)}] {case.id}", flush=True)
            repo = create_case_repo(case, root / case.id, project)
            cfg = Settings.model_validate(config.model_dump() | {"allowed_local_roots": [root]})
            engine = Orchestrator(cfg)
            report = engine.run_local(repo, "atlas-base", "HEAD")
            comments = (
                [
                    finding.hypothesis
                    for finding in report.findings
                    if finding.verification.status == Status.VERIFIED
                ]
                if report.state == State.DONE
                else []
            )
            spans = seeded_spans(case, repo)
            tp, fp, fn = score_comments(case, comments, spans)
            rows.append(
                {
                    "pipeline": "ATLAS",
                    "case": case.id,
                    "seeded": case.seeded,
                    "comments": len(comments),
                    "tp": tp,
                    "fp": fp,
                    "fn": fn,
                    "verified": len(comments),
                    "hypotheses": len(report.findings),
                    "tokens": report.tokens,
                    "tokens_measured": bool(engine.llm and engine.llm.measured),
                    "seconds": report.duration,
                    "state": report.state.value,
                    "run_id": report.run_id,
                    "provider": cfg.llm_provider,
                    "error": report.error,
                }
            )
            if index == 0 and report.state == State.DONE and comments:
                save_sample(report, engine.trace, project)
            if include_baseline:
                llm = create_llm(cfg)
                started = time.monotonic()
                state, error, tokens, measured = "DONE", "", 0, False
                predictions: list[Hypothesis] = []
                try:
                    output, tokens, measured = baseline_single_call(
                        llm.provider, report.context.diff if report.context else ""
                    )
                    predictions = output.items
                except Exception as exc:
                    state, error = "FAILED", f"{type(exc).__name__}: baseline call failed"
                elapsed = time.monotonic() - started
                tp, fp, fn = score_comments(case, predictions, spans)
                run_id = uuid.uuid4().hex[:12]
                trace = TraceWriter(cfg.runs_dir / run_id, run_id)
                trace.emit(
                    State.DONE if state == "DONE" else State.FAILED,
                    "baseline_single_call",
                    predictions=[item.model_dump() for item in predictions],
                    error=error,
                    tokens=tokens,
                )
                rows.append(
                    {
                        "pipeline": "Baseline",
                        "case": case.id,
                        "seeded": case.seeded,
                        "comments": len(predictions),
                        "tp": tp,
                        "fp": fp,
                        "fn": fn,
                        "verified": 0,
                        "hypotheses": len(predictions),
                        "tokens": tokens,
                        "tokens_measured": measured,
                        "seconds": elapsed,
                        "state": state,
                        "run_id": run_id,
                        "provider": cfg.llm_provider,
                        "error": error,
                    }
                )
    write_results(rows, config, project)
    return rows


def save_sample(report: RunReport, trace: TraceWriter, project: Path = PROJECT) -> None:
    from atlas.reporting import markdown_report

    sample = report.model_copy(deep=True)
    if sample.context:
        sample.context.repository = "benchmark/sample_repo (measured fixture run)"
    destination = project / "examples" / "sample-run"
    destination.mkdir(parents=True, exist_ok=True)
    (destination / "report.json").write_text(sample.model_dump_json(indent=2))
    (destination / "report.md").write_text(markdown_report(sample))
    shutil.copyfile(trace.path, destination / "trace.jsonl")


def generate_cases(project: Path = PROJECT) -> None:
    from atlas.llm.contracts import RECIPES

    cases = [
        Case(
            id=recipe.id,
            path=recipe.path,
            old=recipe.good,
            new=recipe.bad,
            symbol="test_zero_total" if recipe.id == "16-removed-test" else recipe.symbol,
            description=recipe.title,
            category=recipe.category,
        )
        for recipe in RECIPES
    ]
    cases.extend(
        [
            Case(
                id="17-clean-docstring",
                old="Include both zero and stop.",
                new="Include zero and the endpoint.",
                description="Docstring-only clarification",
                seeded=False,
                expected_findings=0,
            ),
            Case(
                id="18-clean-refactor",
                old="return age >= 18",
                new="return 18 <= age",
                description="Equivalent comparison",
                seeded=False,
                expected_findings=0,
            ),
            Case(
                id="19-clean-comment",
                old="return values[0] if values else default",
                new="return values[0] if values else default  # Preserve caller default",
                description="Comment-only addition",
                seeded=False,
                expected_findings=0,
            ),
            Case(
                id="20-clean-test",
                path="tests/test_contracts.py",
                old="def test_arithmetic():",
                new="def test_arithmetic():\n    assert inclusive_range(0) == [0]",
                description="Adds a passing boundary assertion",
                seeded=False,
                expected_findings=0,
            ),
        ]
    )
    directory = project / "benchmark" / "cases"
    directory.mkdir(parents=True, exist_ok=True)
    for case in cases:
        source = (project / "benchmark" / "sample_repo" / case.path).read_text()
        if source.count(case.old) != 1:
            raise ValueError(f"Invalid mutation: {case.id}")
        (directory / f"{case.id}.json").write_text(case.model_dump_json(indent=2) + "\n")
        diff = "".join(
            difflib.unified_diff(
                source.splitlines(keepends=True),
                source.replace(case.old, case.new, 1).splitlines(keepends=True),
                fromfile="a/" + case.path,
                tofile="b/" + case.path,
            )
        )
        (directory / f"{case.id}.diff").write_text(diff)
