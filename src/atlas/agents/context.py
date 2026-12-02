"""Static context discovery. Git is used only for object reads, never checkout/hooks."""

import ast
import io
import os
import re
import subprocess
import tarfile
import threading
from pathlib import Path, PurePosixPath

from atlas.config import Settings
from atlas.languages import RUNTIMES, excluded_reason, language_for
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
        process = subprocess.Popen(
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
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        output, errors = bytearray(), bytearray()
        oversized = threading.Event()

        def drain(stream: object, buffer: bytearray, limit: int) -> None:
            from typing import BinaryIO, cast

            reader = cast(BinaryIO, stream)
            try:
                while block := reader.read(8192):
                    if len(buffer) + len(block) > limit:
                        oversized.set()
                        process.kill()
                        break
                    buffer.extend(block)
            finally:
                reader.close()

        readers = [
            threading.Thread(target=drain, args=(process.stdout, output, MAX_ARCHIVE)),
            threading.Thread(target=drain, args=(process.stderr, errors, 10000)),
        ]
        for reader in readers:
            reader.start()
        try:
            process.wait(timeout=20)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)
            raise
        finally:
            for reader in readers:
                reader.join(timeout=5)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ValueError("Unable to read Git repository") from exc
    if oversized.is_set():
        raise ValueError("Repository data exceeds the snapshot/output limit")
    if process.returncode:
        raise ValueError("Git read failed: check repository and base/head commit references")
    return bytes(output)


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
        for index, member in enumerate(archive):
            if index >= 3000:
                raise ValueError("Archive exceeds 3000 entries")
            path = safe_path(member.name)
            if strip_root:
                path = PurePosixPath(*path.parts[1:])
            if not path.parts:
                continue
            if member.issym() or member.islnk() or not (member.isfile() or member.isdir()):
                raise ValueError("Symlinks, hardlinks and special files are not supported")
            # Do not expose checked-in credential files to tools or providers.
            if (path.name.startswith(".env") and path.name != ".env.example") or path.suffix in {
                ".pem",
                ".key",
            }:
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
        full_diff = diff
        truncated = len(diff) > self.config.max_diff_chars
        lines = changed_lines(full_diff)
        diff = diff[: self.config.max_diff_chars]
        sources: dict[str, str] = {}
        trees: dict[str, ast.Module] = {}
        skipped: dict[str, str] = {}
        file_diffs: dict[str, str] = {}
        warnings: list[str] = []
        # Parse every hunk before truncating. Later files must never disappear from coverage.
        for block in re.split(r"(?=^diff --git )", full_diff, flags=re.M):
            paths = list(changed_lines(block))
            if paths:
                path = paths[-1]
                if sum(map(len, file_diffs.values())) + min(len(block), 12000) <= 200000:
                    file_diffs[path] = block[:12000]
                else:
                    truncated = True
        # Changed text first, then related Python files and manifests within a shared cap.
        related = [
            p.relative_to(head).as_posix()
            for p in sorted(head.rglob("*"))
            if p.is_file()
            and (
                p.suffix == ".py"
                or p.name
                in {
                    "package.json",
                    "tsconfig.json",
                    "go.mod",
                    "Cargo.toml",
                    "pom.xml",
                    "composer.json",
                }
            )
        ]
        candidates = list(dict.fromkeys([*lines, *related]))
        candidates.sort(
            key=lambda path: (
                path not in lines,
                language_for(path) in {"markdown", "text"},
                not any(word in path.lower() for word in ["auth", "security", "migration"]),
                path,
            )
        )
        total = 0
        for path in candidates:
            reason = excluded_reason(path)
            if reason:
                if path in lines:
                    skipped[path] = reason
                continue
            relative = safe_path(path)
            file = head.joinpath(*relative.parts)
            if not file.is_file():
                file = base.joinpath(*relative.parts)
            if not file.is_file():
                skipped[path] = "No regular text file in either revision"
                continue
            if file.stat().st_size > self.config.max_file_bytes:
                skipped[path] = "File exceeds static context byte limit"
                truncated = True
                continue
            data = file.read_bytes()
            try:
                if b"\x00" in data:
                    raise UnicodeError("binary")
                source = data.decode("utf-8")
            except UnicodeError:
                skipped[path] = "Binary or non-UTF-8 file"
                continue
            if language_for(path) != "python" and len(source) > 16000:
                rows = source.splitlines()
                selected = set(range(min(20, len(rows))))
                for number in lines.get(path, [])[:200]:
                    selected.update(range(max(0, number - 12), min(len(rows), number + 12)))
                parts: list[str] = []
                used = 0
                for index in sorted(selected):
                    row = f"{index + 1}: {rows[index]}"
                    if used + len(row) > 16000:
                        break
                    parts.append(row)
                    used += len(row) + 1
                source = "[Line-numbered excerpts; source is incomplete]\n" + "\n".join(parts)
                truncated = True
            if len(sources) >= 200 or total + len(source) > 200000:
                skipped[path] = "Shared context budget exhausted"
                truncated = True
                continue
            total += len(source)
            sources[path] = source
            if language_for(path) == "python":
                try:
                    trees[path] = ast.parse(source)
                except (SyntaxError, ValueError, RecursionError):
                    continue
        languages: dict[str, int] = {}
        risks: list[RiskItem] = []
        for path, numbers in lines.items():
            if path not in sources or path in skipped:
                continue
            language = language_for(path)
            languages[language] = languages.get(language, 0) + 1
            if language != "python":
                source = sources[path]
                score = 2 if language in {"markdown", "text"} else 6
                score += 3 * any(
                    word in (path + source).lower()
                    for word in ["auth", "password", "execute(", "token", "migration"]
                )
                risks.append(
                    RiskItem(
                        path=path,
                        line=min(numbers or [1]),
                        language=language,
                        score=min(score, 10),
                        reason=f"Changed {language} source; language-neutral investigation",
                    )
                )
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
        if truncated:
            warnings.append(
                "Context truncated: all changed paths were detected, but source/diff coverage is bounded."
            )
        generic = sorted(language for language in languages if language not in RUNTIMES)
        if generic:
            warnings.append(
                "Generic text investigation only (no bundled native runtime): " + ", ".join(generic)
            )
        if not risks:
            warnings.append(
                "No reviewable text changes found; no tools or model review were performed."
            )
        elif len(risks) > self.config.max_hypotheses:
            warnings.append(
                f"Risk budget: investigating at most {self.config.max_hypotheses} of {len(risks)} ranked risk items."
            )
        if len(risks) > 50:
            warnings.append("Risk map capped at 50 items; remaining risks omitted.")
        return PullRequestContext(
            repository=repository,
            base_sha=base_sha,
            head_sha=head_sha,
            diff=diff,
            risks=sorted(
                risks,
                key=lambda r: (-r.score, r.language not in RUNTIMES or r.language == "sql", r.path),
            )[:50],
            sources=sources,
            truncated=truncated,
            changed_lines=lines,
            languages=languages,
            skipped_files=skipped,
            file_diffs=file_diffs,
            coverage_warnings=warnings,
            title=title,
            body=body,
            linked_issue=linked_issue,
            number=number,
        )
