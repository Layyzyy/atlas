"""Command-line entry point."""

from pathlib import Path

import typer
from rich.console import Console

app = typer.Typer(no_args_is_help=True, help="ATLAS — verification-first multi-language review")
console = Console()


@app.command()
def version() -> None:
    """Print the installed version."""
    from atlas import __version__

    console.print(f"ATLAS {__version__}")


@app.command("review-local")
def review_local(
    path: Path,
    base: str = typer.Option(...),
    head: str = typer.Option(...),
    fix: bool = False,
    max_hypotheses: int | None = typer.Option(None, min=1, max=30),
    model: str | None = None,
) -> None:
    """Review Git commits without GitHub; reviewed code executes only in Docker."""
    from atlas.config import Settings
    from atlas.models import State
    from atlas.orchestrator import Orchestrator
    from atlas.reporting import print_report

    config = Settings()
    updates = {
        key: value
        for key, value in {"max_hypotheses": max_hypotheses, "model": model}.items()
        if value is not None
    }
    config = Settings.model_validate(config.model_dump() | updates)
    report = Orchestrator(config).run_local(path, base, head, fix=fix)
    print_report(report, console)
    console.print(f"Evidence: {config.runs_dir / report.run_id / 'report.md'}", markup=False)
    if fix:
        _show_fix(config.runs_dir / report.run_id)
    if report.state != State.DONE:
        raise typer.Exit(1)


@app.command()
def trace(run_id: str) -> None:
    """Print a recorded JSONL agent timeline."""
    import re

    from atlas.config import Settings

    if not re.fullmatch(r"[a-f0-9]{12}", run_id):
        raise typer.BadParameter("Run ID must contain 12 hexadecimal characters")
    path = Settings().runs_dir / run_id / "trace.jsonl"
    if not path.is_file():
        console.print("Run trace was not found", style="red")
        raise typer.Exit(1)
    console.print(path.read_text(), markup=False, highlight=False)


@app.command()
def review(
    repository: str,
    pr_number: int,
    dry_run: bool = typer.Option(True, "--dry-run/--post"),
    fix: bool = False,
    max_hypotheses: int | None = typer.Option(None, min=1, max=30),
    model: str | None = None,
) -> None:
    """Review an allowlisted multi-language GitHub PR. Posting requires --post."""
    from atlas.config import Settings
    from atlas.github import GitHubClient, GitHubError
    from atlas.models import State
    from atlas.orchestrator import Orchestrator
    from atlas.reporting import print_report
    from atlas.trace import redact

    config = Settings()
    config = Settings.model_validate(
        config.model_dump()
        | {
            key: value
            for key, value in {"model": model, "max_hypotheses": max_hypotheses}.items()
            if value is not None
        }
    )
    engine = Orchestrator(config)
    client = GitHubClient(config, deadline=engine.started + config.max_seconds, trace=engine.trace)
    report = engine.run(lambda workspace: client.fetch(repository, pr_number, workspace), fix=fix)
    print_report(report, console)
    if fix:
        _show_fix(config.runs_dir / report.run_id)
    if report.state != State.DONE:
        raise typer.Exit(1)
    try:
        payload = client.post(report, dry_run=dry_run)
    except (GitHubError, ValueError, PermissionError) as exc:
        engine.trace.emit(State.DONE, "post_error", error=redact(str(exc)))
        console.print(redact(str(exc)), markup=False)
        raise typer.Exit(1) from None
    engine.trace.save("github-review.json", __import__("json").dumps(payload, indent=2))
    engine.trace.emit(
        State.DONE, "report_delivery", dry_run=dry_run, comments=len(payload["comments"])
    )
    console.print("Dry-run review saved." if dry_run else "GitHub review posted.")


def _show_fix(directory: Path) -> None:
    from rich.syntax import Syntax

    for name in ["fix.patch", "fix-rejected.patch"]:
        path = directory / name
        if path.is_file():
            console.print(f"Patch artifact: {path}", markup=False)
            console.print(Syntax(path.read_text(), "diff"))


@app.command()
def dashboard(port: int = typer.Option(8501, min=1024, max=65535)) -> None:
    """Launch the local Streamlit run and benchmark browser."""
    import subprocess
    import sys

    script = Path(__file__).parent / "dashboard" / "app.py"
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "streamlit",
            "run",
            str(script),
            "--server.address=127.0.0.1",
            f"--server.port={port}",
            "--browser.gatherUsageStats=false",
            "--server.headless=true",
        ],
        check=False,
    )
    raise typer.Exit(result.returncode)


@app.command()
def benchmark(
    baseline: bool = False, limit: int | None = typer.Option(None, min=1, max=20)
) -> None:
    """Measure the seeded corpus in Docker; --baseline includes the one-call comparator."""
    from atlas.config import Settings
    from atlas.evaluation import run_benchmark

    try:
        rows = run_benchmark(Settings(), include_baseline=baseline, limit=limit)
    except (ValueError, RuntimeError) as exc:
        console.print(str(exc), markup=False)
        raise typer.Exit(1) from None
    console.print("Measured results written to docs/evaluation.md and docs/evaluation.csv")
    if any(row["state"] != "DONE" for row in rows):
        raise typer.Exit(1)


@app.command()
def languages() -> None:
    """Show bundled runtime coverage; all UTF-8 source languages get text investigation."""
    from rich.table import Table

    from atlas.languages import RUNTIMES

    table = Table(title="ATLAS language execution coverage")
    table.add_column("Language")
    table.add_column("Bundled runtime")
    for language, runtime in sorted(RUNTIMES.items()):
        table.add_row(language, runtime)
    console.print(table)
    console.print(
        "Other UTF-8 source/config languages: generic text/format investigation. Native execution needs a trusted custom image. All reproducers use a pytest driver inside Docker.",
        markup=False,
    )
