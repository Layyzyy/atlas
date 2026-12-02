"""Command-line entry point."""

import typer
from rich.console import Console

app = typer.Typer(no_args_is_help=True, help="ATLAS — verification-first Python review")
console = Console()


@app.command()
def version() -> None:
    """Print the installed version."""
    from atlas import __version__

    console.print(f"ATLAS {__version__}")
