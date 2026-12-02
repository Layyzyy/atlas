"""Allowlisted GitHub REST reads and explicit, atomic COMMENT reviews."""

import re
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import httpx

from atlas.agents.context import MAX_ARCHIVE, ContextAgent, extract_archive
from atlas.config import Settings
from atlas.models import PullRequestContext, RunReport, State, Status
from atlas.reporting.reporter import finding_body, markdown_report
from atlas.trace import TraceWriter


class GitHubError(RuntimeError):
    pass


def comment_lines(diff: str) -> dict[str, set[int]]:
    paths: dict[str, set[int]] = {}
    path, line, in_hunk = "", 0, False
    for row in diff.splitlines():
        if row.startswith("diff --git"):
            in_hunk = False
        elif row.startswith("+++ b/"):
            path = row[6:]
            paths.setdefault(path, set())
        elif match := re.match(r"@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@", row):
            line, in_hunk = int(match.group(1)), True
        elif in_hunk and (row.startswith(" ") or row.startswith("+")):
            if line > 0:
                paths[path].add(line)
            line += 1
    return paths


class GitHubClient:
    def __init__(
        self,
        config: Settings,
        client: httpx.Client | None = None,
        deadline: float | None = None,
        trace: TraceWriter | None = None,
    ) -> None:
        self.config = config
        self.client = client or httpx.Client(timeout=20, follow_redirects=False)
        self.deadline = deadline
        self.trace = trace

    def request(
        self,
        method: str,
        path: str,
        *,
        accept: str = "application/vnd.github+json",
        body: dict[str, Any] | None = None,
    ) -> httpx.Response:
        remaining = self.deadline - time.monotonic() if self.deadline else 20
        if remaining <= 0:
            raise GitHubError("GitHub wall-clock budget exhausted")
        if self.trace:
            self.trace.emit(
                State.UNDERSTAND if method == "GET" else State.REPORT,
                "github_call",
                method=method,
                path=path,
            )
        headers = {"Accept": accept, "X-GitHub-Api-Version": "2022-11-28"}
        token = self.config.github_token.get_secret_value()
        if token:
            headers["Authorization"] = f"Bearer {token}"
        try:
            with self.client.stream(
                method,
                "https://api.github.com" + path,
                headers=headers,
                json=body,
                timeout=min(20, remaining),
            ) as response:
                self.check_status(response)
                data = bytearray()
                for chunk in response.iter_bytes():
                    data.extend(chunk)
                    if len(data) > MAX_ARCHIVE:
                        raise GitHubError("GitHub response exceeded 32 MiB")
                return httpx.Response(
                    response.status_code,
                    headers=response.headers,
                    content=bytes(data),
                    request=response.request,
                )
        except httpx.HTTPError as exc:
            raise GitHubError(f"GitHub request failed ({type(exc).__name__})") from None

    @staticmethod
    def check_status(response: httpx.Response) -> None:
        if response.status_code == 401:
            raise GitHubError("GitHub 401: authentication failed; check ATLAS_GITHUB_TOKEN")
        if response.status_code == 429 or (
            response.status_code == 403
            and (
                response.headers.get("x-ratelimit-remaining") == "0"
                or "retry-after" in response.headers
            )
        ):
            reset = response.headers.get(
                "retry-after", response.headers.get("x-ratelimit-reset", "unknown")
            )
            raise GitHubError(f"GitHub rate limit reached; retry/reset hint: {reset}")
        if response.status_code >= 400:
            raise GitHubError(
                f"GitHub returned HTTP {response.status_code}; request was not retried"
            )

    def guard(self, repo: str, number: int) -> None:
        self.config.check_repo(repo)
        if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo) or number < 1:
            raise ValueError("Expected owner/repo and a positive PR number")

    def archive(self, repo: str, sha: str, destination: Path) -> None:
        if not re.fullmatch(r"[a-fA-F0-9]{40}", sha):
            raise GitHubError("GitHub returned an invalid commit SHA")
        response = self.request("GET", f"/repos/{repo}/tarball/{sha}")
        if response.status_code in {301, 302, 307}:
            location = response.headers.get("location", "")
            parsed = urlparse(location)
            if parsed.scheme != "https" or parsed.hostname != "codeload.github.com":
                raise GitHubError("Refusing unexpected GitHub archive redirect")
            try:
                # No credential headers are sent to the archive host.
                with self.client.stream("GET", location, timeout=20) as download:
                    self.check_status(download)
                    data = bytearray()
                    for chunk in download.iter_bytes():
                        data.extend(chunk)
                        if len(data) > MAX_ARCHIVE:
                            raise GitHubError("Archive download exceeded 32 MiB")
            except httpx.HTTPError as exc:
                raise GitHubError(f"Archive download failed ({type(exc).__name__})") from None
            archive_data = bytes(data)
        else:
            archive_data = response.content
        destination.mkdir(parents=True, exist_ok=True)
        extract_archive(archive_data, destination, strip_root=True)

    def fetch(self, repo: str, number: int, workspace: Path) -> PullRequestContext:
        self.guard(repo, number)
        path = f"/repos/{repo}/pulls/{number}"
        metadata = self.request("GET", path).json()
        diff = self.request("GET", path, accept="application/vnd.github.diff").text
        base, head = metadata["base"]["sha"], metadata["head"]["sha"]
        self.archive(repo, base, workspace / "base")
        self.archive(repo, head, workspace / "head")
        linked_issue = ""
        body = metadata.get("body") or ""
        if match := re.search(r"(?i)(?:fix(?:es)?|close[sd]?|resolve[sd]?)\s+#(\d+)", body):
            issue = self.request("GET", f"/repos/{repo}/issues/{int(match.group(1))}").json()
            linked_issue = str(issue.get("title", "")) + "\n" + str(issue.get("body") or "")[:6000]
        return ContextAgent(self.config).build(
            repo,
            base,
            head,
            diff,
            workspace / "head",
            workspace / "base",
            title=metadata.get("title", ""),
            body=body[:10000],
            linked_issue=linked_issue,
            number=number,
        )

    def post(self, report: RunReport, *, dry_run: bool = True) -> dict[str, Any]:
        context = report.context
        if context is None or context.number is None:
            raise ValueError("A GitHub PR context is required")
        self.guard(context.repository, context.number)
        if report.state != State.DONE:
            raise ValueError("Incomplete reviews cannot be posted")
        lines = comment_lines(context.diff)
        comments = []
        for finding in report.findings:
            if finding.verification.status != Status.VERIFIED:
                continue
            path = finding.hypothesis.path
            valid = lines.get(path, set())
            if not valid:
                continue  # Full evidence remains in the review summary.
            line = min(valid, key=lambda value: abs(value - finding.hypothesis.line))
            comments.append(
                {"path": path, "line": line, "side": "RIGHT", "body": finding_body(finding)}
            )
        payload: dict[str, Any] = {
            "commit_id": context.head_sha,
            "event": "COMMENT",
            "body": markdown_report(report)[:60000],
            "comments": comments,
        }
        if dry_run:
            return payload
        # Refuse stale PR heads so proof cannot be attached to a different revision.
        current = self.request("GET", f"/repos/{context.repository}/pulls/{context.number}").json()
        if current["head"]["sha"] != context.head_sha:
            raise GitHubError("PR head changed during review; rerun before posting")
        self.request(
            "POST", f"/repos/{context.repository}/pulls/{context.number}/reviews", body=payload
        )
        return payload
