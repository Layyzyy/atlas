from pathlib import Path

import pytest
from typer.testing import CliRunner

from atlas.cli import app
from atlas.config import Settings
from atlas.models import RiskItem, RunTrace, State
from atlas.trace import TraceWriter


def test_permissions(tmp_path: Path) -> None:
    config = Settings(_env_file=None, allowed_repos=["owner/repo"], allowed_local_roots=[tmp_path])
    config.check_repo("OWNER/REPO")
    assert config.check_local(tmp_path) == tmp_path
    with pytest.raises(PermissionError):
        config.check_repo("other/repo")
    with pytest.raises(PermissionError):
        config.check_local(tmp_path.parent)


def test_trace_redacts_secrets(tmp_path: Path) -> None:
    writer = TraceWriter(tmp_path, "test")
    writer.emit(State.START, "start", output="api_key='sensitive-example'")
    text = writer.path.read_text()
    assert "sensitive-example" not in text
    assert RunTrace.model_validate_json(text).event == "start"


def test_models_and_cli() -> None:
    assert RiskItem(path="a.py").score == 1
    assert CliRunner().invoke(app, ["--help"]).exit_code == 0
