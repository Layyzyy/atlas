import subprocess
from pathlib import Path

import pytest


@pytest.fixture
def sample_git(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()

    def run(*args: str) -> None:
        subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)

    run("init", "-b", "main")
    run("config", "user.name", "Test")
    run("config", "user.email", "test@example.invalid")
    (repo / "calc.py").write_text("def add(a: int, b: int) -> int:\n    return a + b\n")
    (repo / "test_calc.py").write_text(
        "from calc import add\ndef test_add():\n    assert add(1, 2) == 3\n"
    )
    run("add", ".")
    run("commit", "-m", "base")
    run("tag", "base")
    (repo / "calc.py").write_text("def add(a: int, b: int) -> int:\n    return a - b\n")
    run("add", ".")
    run("commit", "-m", "head")
    return repo
