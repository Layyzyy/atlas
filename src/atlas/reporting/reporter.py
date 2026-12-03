"""Reports separate proven regressions from incomplete investigations."""

import re
import shlex

from rich.console import Console
from rich.table import Table
from rich.text import Text

from atlas.models import Finding, RunReport, Status
from atlas.trace import redact


def safe_text(value: str) -> str:
    return re.sub(r"[\x00-\x08\x0b-\x1f]", "", redact(value)).replace("@", "＠").replace("`", "'")


def finding_body(finding: Finding) -> str:
    hyp, result = finding.hypothesis, finding.verification
    if result.status != Status.VERIFIED:
        raise ValueError("Only VERIFIED findings can become review comments")
    observations = "\n".join(
        f"{item.revision}: exit={item.exit_code}, timeout={item.timed_out}, {item.duration:.3f}s"
        for item in result.executions
    )
    return (
        f"**ATLAS VERIFIED · {safe_text(hyp.severity)} · {safe_text(hyp.title)}**\n\n"
        f"{safe_text(hyp.explanation)}\n\n{safe_text(result.evidence)}\n\n"
        f"Command (inside Docker): `{safe_text(shlex.join(result.command))}`\n\n"
        f"```text\n{observations}\n```\n\nReproducing input:\n```python\n{safe_text(result.test_code)}\n```\n\n"
        f"Observed head output:\n```text\n{safe_text(result.stdout[-5000:])}\n{safe_text(result.stderr[-1000:])}\n```\n\n"
        "This is bounded experimental evidence, not a proof of overall correctness."
    )


def markdown_report(report: RunReport) -> str:
    verified = [item for item in report.findings if item.verification.status == Status.VERIFIED]
    low = [item for item in report.findings if item.verification.status == Status.UNVERIFIED]
    rows = [
        f"# ATLAS run {report.run_id}",
        f"State: {report.state} · provider: {report.provider}",
        f"{len(verified)} VERIFIED · {len(low)} low-confidence · {report.tool_calls} tool calls · {report.tokens} tokens · {report.duration:.2f}s",
    ]
    if report.provider == "fixture":
        rows.append(
            "FIXTURE: deterministic fixture provider; no real model was used. Token counts are estimates."
        )
    if report.context:
        rows.append(
            "Detected languages: "
            + (
                ", ".join(
                    f"{language} ({count})"
                    for language, count in sorted(report.context.languages.items())
                )
                or "none"
            )
        )
        rows.extend(
            "Coverage: " + safe_text(warning) for warning in report.context.coverage_warnings
        )
        if report.context.skipped_files:
            rows.append(
                "Skipped files: "
                + "; ".join(
                    safe_text(path + ": " + reason)
                    for path, reason in report.context.skipped_files.items()
                )
            )
    if report.context and report.context.truncated:
        rows.append("Context was truncated; this review has incomplete coverage.")
    if report.error:
        rows.append("Error: " + safe_text(report.error))
    for finding in verified:
        rows.extend(
            [
                f"## {safe_text(finding.hypothesis.path)}:{finding.hypothesis.line}",
                finding_body(finding),
            ]
        )
    if low:
        rows.append("## Low confidence — not posted as findings")
        rows.extend(
            f"- {safe_text(item.hypothesis.title)}: {safe_text(item.verification.evidence[:1000])}"
            for item in low
        )
    return "\n\n".join(rows) + "\n"


def print_report(report: RunReport, console: Console) -> None:
    table = Table(title=f"ATLAS {report.run_id} — {report.state}")
    for name in ["Status", "Location", "Finding"]:
        table.add_column(name)
    for finding in report.findings:
        table.add_row(
            Text(finding.verification.status),
            Text(f"{finding.hypothesis.path}:{finding.hypothesis.line}"),
            Text(finding.hypothesis.title),
        )
    console.print(table)
    console.print(
        f"{report.tool_calls} tool calls; {report.tokens} tokens; {report.duration:.2f}s",
        markup=False,
    )
    if report.context:
        console.print(
            "Languages: " + (", ".join(sorted(report.context.languages)) or "none"), markup=False
        )
        for warning in report.context.coverage_warnings:
            console.print(Text(warning, style="yellow"))
        if report.context.skipped_files:
            console.print(
                f"{len(report.context.skipped_files)} files skipped; see report for reasons.",
                markup=False,
            )
        if not report.findings and report.context.risks:
            console.print(
                "No findings established within the reviewed context and budget; this is not a clean bill of health.",
                markup=False,
            )
    if report.provider == "fixture":
        console.print("FIXTURE provider: deterministic fixtures, no real model.", markup=False)
    if report.error:
        console.print(Text(redact(report.error), style="red"))
