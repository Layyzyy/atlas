"""The only execution boundary for reviewed code. No host fallback exists."""

import json
import shutil
import subprocess
import tempfile
import threading
import time
import uuid
from pathlib import Path
from typing import Protocol

from atlas.models import ToolResult

BOOTSTRAP = """
import json, os, pathlib, shutil, subprocess, sys
data = json.load(sys.stdin)
shutil.copytree('/repo', '/work/repo', symlinks=False)
os.chdir('/work/repo')
pathlib.Path('/work/tmp').mkdir(exist_ok=True)
os.environ.update(HOME='/tmp', PYTHONPATH='/work/repo:/work/repo/src',
                  PYTEST_DISABLE_PLUGIN_AUTOLOAD='1', PYTHONDONTWRITEBYTECODE='1', TMPDIR='/work/tmp')
if data.get('test_code') is not None:
    pathlib.Path('/work/test_atlas_repro.py').write_text(data['test_code'])
result = subprocess.run(data['command'], check=False)
sys.exit(result.returncode)
"""
MAX_OUTPUT = 100000


class SandboxError(RuntimeError):
    pass


class Executor(Protocol):
    def execute(
        self, repo: Path, command: list[str], *, test_code: str | None = None, timeout: float = 25
    ) -> ToolResult: ...


def _drain(stream: object, target: bytearray) -> None:
    # A reader thread keeps draining after the cap, preventing pipe deadlocks and RAM exhaustion.
    from typing import BinaryIO, cast

    reader = cast(BinaryIO, stream)
    try:
        while block := reader.read(8192):
            remaining = MAX_OUTPUT - len(target)
            if remaining > 0:
                target.extend(block[:remaining])
    finally:
        reader.close()


class DockerSandbox:
    def __init__(self, image: str = "atlas-sandbox:0.1") -> None:
        self.image = image

    def preflight(self, *, require_multilang: bool = False) -> None:
        if not shutil.which("docker"):
            raise SandboxError("Docker is unavailable; refusing host execution")
        for command in (
            ["docker", "info", "--format", "{{.ServerVersion}}"],
            ["docker", "image", "inspect", self.image],
        ):
            try:
                result = subprocess.run(command, capture_output=True, timeout=10, check=False)
            except (OSError, subprocess.TimeoutExpired) as exc:
                raise SandboxError("Docker is unavailable; refusing host execution") from exc
            if result.returncode:
                raise SandboxError(
                    f"Docker daemon/image unavailable ({self.image}). "
                    "Build Dockerfile.sandbox; host execution is forbidden"
                )

        if require_multilang:
            result = subprocess.run(
                [
                    "docker",
                    "image",
                    "inspect",
                    "--format",
                    '{{ index .Config.Labels "atlas.multilang" }}',
                    self.image,
                ],
                capture_output=True,
                timeout=10,
                check=False,
            )
            if result.returncode or result.stdout.strip() != b"1":
                raise SandboxError(
                    "Multi-language sandbox image is outdated. Rebuild: docker build -f Dockerfile.sandbox -t "
                    + self.image
                    + " ."
                )

    def command(self, repo: Path, name: str) -> list[str]:
        path = repo.resolve(strict=True)
        if "," in str(path) or "\n" in str(path):
            raise SandboxError("Repository path contains unsupported mount characters")
        return [
            "docker",
            "run",
            "--rm",
            "-i",
            "--name",
            name,
            "--network",
            "none",
            "--read-only",
            "--cap-drop",
            "ALL",
            "--security-opt",
            "no-new-privileges",
            "--user",
            "10001:10001",
            "--cpus",
            "1",
            "--memory",
            "512m",
            "--memory-swap",
            "512m",
            "--pids-limit",
            "128",
            "--ulimit",
            "nofile=256:256",
            "--tmpfs",
            "/work:rw,exec,nosuid,nodev,size=128m,mode=1777",
            "--tmpfs",
            "/tmp:rw,nosuid,nodev,noexec,size=256m,mode=1777",
            "--mount",
            f"type=bind,source={path},target=/repo,readonly",
            "--workdir",
            "/work",
            "--env",
            "PYTEST_DISABLE_PLUGIN_AUTOLOAD=1",
            "--env",
            "PYTHONDONTWRITEBYTECODE=1",
            self.image,
            "python",
            "-I",
            "-c",
            BOOTSTRAP,
        ]

    def execute(
        self, repo: Path, command: list[str], *, test_code: str | None = None, timeout: float = 25
    ) -> ToolResult:
        if not command or command[0] not in {"python", "ruff", "mypy", "bandit"}:
            raise SandboxError("Command executable is outside the sandbox tool allowlist")
        if any(path.is_symlink() for path in repo.rglob("*")):
            raise SandboxError("Symlink repositories must first be materialized safely")
        # Linux bind mounts retain host UID/mode. Never chmod a caller's private directory.
        # A readable copy behind a private host parent preserves non-root container access.
        try:
            with tempfile.TemporaryDirectory(prefix="atlas-mount-") as directory:
                snapshot = Path(directory) / "repo"
                shutil.copytree(repo, snapshot)
                snapshot.chmod(0o755)
                for path in snapshot.rglob("*"):
                    if path.is_dir():
                        path.chmod(0o755)
                    else:
                        path.chmod(0o755 if path.stat().st_mode & 0o111 else 0o644)
                return self._execute(snapshot, command, test_code=test_code, timeout=timeout)
        except OSError as exc:
            raise SandboxError("Unable to stage a readable isolated snapshot") from exc

    def _execute(
        self, repo: Path, command: list[str], *, test_code: str | None = None, timeout: float = 25
    ) -> ToolResult:
        if not command or command[0] not in {"python", "ruff", "mypy", "bandit"}:
            raise SandboxError("Command executable is outside the sandbox tool allowlist")
        if any(path.is_symlink() for path in repo.rglob("*")):
            raise SandboxError("Symlink repositories must first be materialized safely")
        name = "atlas-" + uuid.uuid4().hex
        started = time.monotonic()
        out, err = bytearray(), bytearray()
        timed_out = False
        try:
            process = subprocess.Popen(
                self.command(repo, name),
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )
            assert process.stdin is not None
            readers = [
                threading.Thread(target=_drain, args=(process.stdout, out), daemon=True),
                threading.Thread(target=_drain, args=(process.stderr, err), daemon=True),
            ]
            for reader in readers:
                reader.start()
            try:
                process.stdin.write(
                    json.dumps({"command": command, "test_code": test_code}).encode()
                )
                process.stdin.close()
                process.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                timed_out = True
                process.kill()
                process.wait(timeout=5)
            except BrokenPipeError:
                process.wait(timeout=5)
            finally:
                # Killing the CLI alone does not kill a container. Always remove by unique name.
                subprocess.run(
                    ["docker", "rm", "-f", name], capture_output=True, timeout=10, check=False
                )
                for reader in readers:
                    reader.join(timeout=5)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise SandboxError("Sandbox execution failed; refusing host execution") from exc
        code = 124 if timed_out else process.returncode
        if code in {125, 126, 127}:
            raise SandboxError("Docker or sandbox tool could not start; no host fallback")
        return ToolResult(
            tool=command[0],
            command=command,
            exit_code=code,
            stdout=out.decode(errors="replace"),
            stderr=err.decode(errors="replace"),
            timed_out=timed_out,
            duration=time.monotonic() - started,
        )
