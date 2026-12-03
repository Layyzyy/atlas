import os
from pathlib import Path

import pytest

from atlas.sandbox import DockerSandbox

pytestmark = [
    pytest.mark.docker,
    pytest.mark.skipif(os.getenv("ATLAS_TEST_DOCKER") != "1", reason="opt-in live Docker"),
]


def test_network_user_and_mount(tmp_path: Path) -> None:
    code = """import os, pathlib, socket
assert os.getuid() == 10001
try:
    pathlib.Path('/repo/forbidden').write_text('x')
except OSError:
    pass
else:
    raise AssertionError('writable repository')
s = socket.socket()
s.settimeout(0.3)
assert s.connect_ex(('1.1.1.1', 443)) != 0
print('isolation verified')
"""
    tmp_path.chmod(0o700)
    sandbox = DockerSandbox()
    sandbox.preflight()
    result = sandbox.execute(tmp_path, ["python", "-c", code])
    assert result.exit_code == 0, result.stderr
    assert "isolation verified" in result.stdout
    assert not (tmp_path / "forbidden").exists()
    assert tmp_path.stat().st_mode & 0o777 == 0o700


def test_timeout_kills_container(tmp_path: Path) -> None:
    result = DockerSandbox().execute(
        tmp_path, ["python", "-c", "import time; time.sleep(30)"], timeout=1
    )
    assert result.timed_out and result.exit_code == 124
    assert result.duration < 15
