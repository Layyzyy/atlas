"""Static context discovery. Git is used only for object reads, never checkout/hooks."""

import ast
import io
import os
import re
import subprocess
import tarfile
from pathlib import Path, PurePosixPath

from atlas.config import Settings
from atlas.models import PullRequestContext, RiskItem

MAX_ARCHIVE = 32 * 1024 * 1024


def git(repo: Path, *args: str) -> bytes:
    env = {
        **os.environ,
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_TERMINAL_PROMPT": "0",
    }
    try:
        result = subprocess.run(
            [
                "git",
                "--no-optional-locks",
                "-c",
                "core.hooksPath=/dev/null",
                "-c",
                "core.fsmonitor=false",
                *args,
            ],
            cwd=repo,
            env=env,
            capture_output=True,
            timeout=20,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ValueError("Unable to read Git repository") from exc
    if result.returncode:
        raise ValueError("Git read failed: check repository and base/head commit references")
    if len(result.stdout) > MAX_ARCHIVE:
        raise ValueError("Repository data exceeds the 32 MiB snapshot limit")
    return result.stdout


def safe_path(name: str) -> PurePosixPath:
    path = PurePosixPath(name)
    if path.is_absolute() or ".." in path.parts or ".git" in path.parts or "\\" in name:
        raise ValueError(f"Unsafe repository path: {name!r}")
    return path


def extract_archive(data: bytes, destination: Path, *, strip_root: bool = False) -> None:
    if len(data) > MAX_ARCHIVE:
        raise ValueError("Archive exceeds size limit")
    total = 0
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:*") as archive:
        members = archive.getmembers()
        if len(members) > 3000:
            raise ValueError("Archive exceeds 3000 entries")
        for member in members:
            path = safe_path(member.name)
            if strip_root:
                path = PurePosixPath(*path.parts[1:])
            if not path.parts:
                continue
            if member.issym() or member.islnk() or not (member.isfile() or member.isdir()):
                raise ValueError("Symlinks, hardlinks and special files are not supported")
            # Do not expose checked-in credential files to tools or providers.
            if path.name == ".env" or path.suffix in {".pem", ".key"}:
                continue
            total += member.size
            if total > MAX_ARCHIVE or member.size > 2 * 1024 * 1024:
                raise ValueError("Expanded repository exceeds file/total size limits")
            target = destination.joinpath(*path.parts)
            if member.isdir():
                target.mkdir(parents=True, exist_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                stream = archive.extractfile(member)
                if stream is None:
                    raise ValueError("Archive entry is unreadable")
                target.write_bytes(stream.read())


def materialize(repo: Path, ref: str, destination: Path) -> str:
    sha = (
        git(repo, "rev-parse", "--verify", "--end-of-options", f"{ref}^{{commit}}").decode().strip()
    )
    destination.mkdir(parents=True, exist_ok=True)
    extract_archive(git(repo, "archive", "--format=tar", sha), destination)
    return sha


def changed_lines(diff: str) -> dict[str, list[int]]:
    result: dict[str, list[int]] = {}
    path = ""
    line = 0
    for row in diff.splitlines():
        if row.startswith("+++ b/"):
            path = row[6:]
            result.setdefault(path, [])
        elif row.startswith("--- a/"):
            path = row[6:]
            result.setdefault(path, [])
        elif match := re.match(r"@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@", row):
            line = max(1, int(match.group(1)))
        elif row.startswith("+") and not row.startswith("+++"):
            result.setdefault(path, []).append(line)
            line += 1
        elif row.startswith("-") and not row.startswith("---"):
            result.setdefault(path, []).append(max(1, line))
        elif row.startswith(" "):
            line += 1
    return {key: sorted(set(value)) for key, value in result.items() if key}


class ContextAgent:
    def __init__(self, config: Settings) -> None:
        self.config = config

    def local(self, repo: Path, base: str, head: str, workspace: Path) -> PullRequestContext:
        repo = self.config.check_local(repo)
        base_sha = materialize(repo, base, workspace / "base")
        head_sha = materialize(repo, head, workspace / "head")
        diff = git(
            repo, "diff", "--no-ext-diff", "--no-textconv", "--no-renames", base_sha, head_sha, "--"
        ).decode(errors="replace")
        return self.build(
            str(repo), base_sha, head_sha, diff, workspace / "head", workspace / "base"
        )

    def build(
        self,
        repository: str,
        base_sha: str,
        head_sha: str,
        diff: str,
        head: Path,
        base: Path,
        *,
        title: str = "",
        body: str = "",
        linked_issue: str = "",
        number: int | None = None,
    ) -> PullRequestContext:
        truncated = len(diff) > self.config.max_diff_chars
        diff = diff[: self.config.max_diff_chars]
        lines = changed_lines(diff)
        sources: dict[str, str] = {}
        trees: dict[str, ast.Module] = {}
        for file in sorted(head.rglob("*.py"))[:200]:
            if file.stat().st_size > self.config.max_file_bytes:
                truncated = True
                continue
            path = file.relative_to(head).as_posix()
            source = file.read_text(errors="replace")
            if len("".join(sources.values())) + len(source) > 200000:
                truncated = True
                break
            sources[path] = source
            try:
                trees[path] = ast.parse(source)
            except (SyntaxError, ValueError, RecursionError):
                continue
        risks: list[RiskItem] = []
        for path, numbers in lines.items():
            if not path.endswith(".py"):
                continue
            tree = trees.get(path)
            nodes = (
                [
                    node
                    for node in ast.walk(tree)
                    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                ]
                if tree
                else []
            )
            changed = [
                node
                for node in nodes
                if any(node.lineno <= n <= (node.end_lineno or node.lineno) for n in numbers)
            ]
            symbols = [(node.name, node.lineno) for node in changed] or [
                ("<module>", min(numbers or [1]))
            ]
            for symbol, line in symbols:
                callers: list[str] = []
                tests: list[str] = []
                for candidate, candidate_tree in trees.items():
                    for call in ast.walk(candidate_tree):
                        if not isinstance(call, ast.Call):
                            continue
                        name = (
                            call.func.id
                            if isinstance(call.func, ast.Name)
                            else call.func.attr
                            if isinstance(call.func, ast.Attribute)
                            else ""
                        )
                        if name == symbol:
                            location = f"{candidate}:{call.lineno}"
                            (tests if "test" in Path(candidate).name else callers).append(location)
                source = sources.get(path, "")
                score = min(
                    10,
                    3
                    + bool(callers)
                    + 2 * (not tests)
                    + 3
                    * any(
                        word in source.lower()
                        for word in ["execute(", "subprocess", "password", "token"]
                    ),
                )
                risks.append(
                    RiskItem(
                        path=path,
                        line=max(1, line),
                        symbol=symbol,
                        callers=callers[:20],
                        tests=tests[:20],
                        score=score,
                        reason="Changed function or deleted/module-level Python code",
                    )
                )
        return PullRequestContext(
            repository=repository,
            base_sha=base_sha,
            head_sha=head_sha,
            diff=diff,
            risks=sorted(risks, key=lambda r: -r.score)[:50],
            sources=sources,
            truncated=truncated,
            changed_lines=lines,
            title=title,
            body=body,
            linked_issue=linked_issue,
            number=number,
        )
