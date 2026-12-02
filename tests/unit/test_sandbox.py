from pathlib import Path
from unittest.mock import patch

import pytest

from atlas.sandbox import DockerSandbox, SandboxError


def test_limits_and_readonly_mount(tmp_path: Path) -> None:
    cmd = DockerSandbox().command(tmp_path, "test-name")
    for value in [
        "none",
        "--read-only",
        "ALL",
        "no-new-privileges",
        "10001:10001",
        "512m",
        "--pids-limit",
        "--cpus",
    ]:
        assert value in cmd
    assert any("target=/repo,readonly" in arg for arg in cmd)
    assert any(arg.startswith("/work:rw,exec,") for arg in cmd)
    assert any(arg.startswith("/tmp:") and "noexec" in arg for arg in cmd)
    assert not any("docker.sock" in arg for arg in cmd)


def test_fail_closed_and_disallow_shell(tmp_path: Path) -> None:
    with patch("atlas.sandbox.runner.shutil.which", return_value=None):
        with pytest.raises(SandboxError, match="refusing host"):
            DockerSandbox().preflight()
    with pytest.raises(SandboxError, match="allowlist"):
        DockerSandbox().execute(tmp_path, ["sh", "-c", "echo unsafe"])


def test_symlink_rejected(tmp_path: Path) -> None:
    (tmp_path / "leak").symlink_to("/etc/passwd")
    with pytest.raises(SandboxError, match="Symlink"):
        DockerSandbox().execute(tmp_path, ["python", "-V"])
