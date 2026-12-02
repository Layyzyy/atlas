import json

import httpx
import pytest

from atlas.config import Settings
from atlas.github import GitHubClient, GitHubError
from atlas.models import (
    Finding,
    Hypothesis,
    PullRequestContext,
    RunReport,
    State,
    Status,
    VerificationResult,
)


@pytest.mark.parametrize(
    "status,headers,match",
    [
        (401, {}, "401"),
        (403, {"x-ratelimit-remaining": "0"}, "rate limit"),
        (429, {"retry-after": "60"}, "rate limit"),
    ],
)
def test_api_failures(status, headers, match) -> None:
    client = httpx.Client(
        transport=httpx.MockTransport(lambda r: httpx.Response(status, headers=headers))
    )
    with pytest.raises(GitHubError, match=match):
        GitHubClient(Settings(_env_file=None), client).request("GET", "/repos/o/r/pulls/1")


def report() -> RunReport:
    context = PullRequestContext(
        repository="o/r",
        number=1,
        base_sha="a" * 40,
        head_sha="b" * 40,
        diff="diff --git a/a.py b/a.py\n--- a/a.py\n+++ b/a.py\n@@ -1 +1 @@\n-old\n+new",
    )
    findings = [
        Finding(
            hypothesis=Hypothesis(id=status, path="a.py", line=1, title="Bug", explanation="why"),
            verification=VerificationResult(
                hypothesis_id=status, status=status, evidence="observed"
            ),
        )
        for status in Status
    ]
    return RunReport(run_id="abc", state=State.DONE, context=context, findings=findings)


def test_post_default_is_dry_and_only_verified() -> None:
    requests = []

    def handle(request):
        requests.append(request)
        return httpx.Response(200, json={"head": {"sha": "b" * 40}})

    client = GitHubClient(
        Settings(_env_file=None, allowed_repos=["o/r"]),
        httpx.Client(transport=httpx.MockTransport(handle)),
    )
    payload = client.post(report())
    assert not requests and len(payload["comments"]) == 1
    assert "Low confidence" in payload["body"]
    client.post(report(), dry_run=False)
    assert [request.method for request in requests] == ["GET", "POST"]
    assert len(json.loads(requests[-1].content)["comments"]) == 1


def test_allowlist_and_stale_head() -> None:
    client = GitHubClient(
        Settings(_env_file=None),
        httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200))),
    )
    with pytest.raises(PermissionError):
        client.post(report())
    client.config.allowed_repos = ["o/r"]
    client.client = httpx.Client(
        transport=httpx.MockTransport(
            lambda r: httpx.Response(200, json={"head": {"sha": "c" * 40}})
        )
    )
    with pytest.raises(GitHubError, match="head changed"):
        client.post(report(), dry_run=False)
