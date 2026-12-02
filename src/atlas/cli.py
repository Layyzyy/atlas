"""Command-line entry point."""

from pathlib import Path

import typer
from rich.console import Console

app = typer.Typer(no_args_is_help=True, help="ATLAS — verification-first Python review")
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
    max_hypotheses: int | None = None,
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
