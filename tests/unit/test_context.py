import io
import tarfile
from pathlib import Path

import pytest

from atlas.agents.context import ContextAgent, changed_lines, extract_archive
from atlas.config import Settings


def test_local_ast_context(sample_git: Path, tmp_path: Path) -> None:
    context = ContextAgent(Settings(_env_file=None, allowed_local_roots=[tmp_path])).local(
        sample_git, "base", "HEAD", tmp_path / "snapshots"
    )
    assert context.risks[0].symbol == "add"
    assert context.risks[0].tests == ["test_calc.py:3"]
    assert "return a - b" in context.sources["calc.py"]
    assert context.head_sha != context.base_sha


def test_edges_and_truncation(tmp_path: Path) -> None:
    agent = ContextAgent(Settings(_env_file=None, max_diff_chars=100))
    assert not agent.build("local", "a", "b", "", tmp_path, tmp_path).risks
    binary = "diff --git a/x.bin b/x.bin\nBinary files a/x.bin and b/x.bin differ"
    assert not agent.build("local", "a", "b", binary, tmp_path, tmp_path).risks
    assert agent.build("local", "a", "b", "x" * 1000, tmp_path, tmp_path).truncated
    diff = "--- a/a.txt\n+++ b/a.txt\n@@ -1 +1 @@\n-old\n+new"
    assert not agent.build("local", "a", "b", diff, tmp_path, tmp_path).risks
    assert changed_lines(diff) == {"a.txt": [1]}


@pytest.mark.parametrize(
    "name,kind",
    [("../escape", tarfile.REGTYPE), ("/absolute", tarfile.REGTYPE), ("link", tarfile.SYMTYPE)],
)
def test_archive_rejects_unsafe_entries(name: str, kind: bytes, tmp_path: Path) -> None:
    data = io.BytesIO()
    with tarfile.open(fileobj=data, mode="w") as archive:
        entry = tarfile.TarInfo(name)
        entry.type = kind
        entry.linkname = "/etc/passwd"
        archive.addfile(entry)
    with pytest.raises(ValueError):
        extract_archive(data.getvalue(), tmp_path)
