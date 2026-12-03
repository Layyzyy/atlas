import hashlib
import io
import json
import zipfile
from pathlib import Path

import httpx
import pytest

from atlas.cloud.auth import LoginLimiter, verify_password
from atlas.cloud.client import CloudClient, CloudError, save_artifact, unpack_artifact
from atlas.config import Settings
from atlas.models import RunReport, State


def config() -> Settings:
    return Settings(
        _env_file=None,
        cloud_enabled=True,
        cloud_repository="owner/atlas",
        cloud_control_token="test-control-credential",
        allowed_repos=["target/project"],
    )


def test_login_is_fail_closed_and_rate_limited() -> None:
    expected = hashlib.sha256(b"correct password").hexdigest()
    assert verify_password("correct password", expected)
    assert not verify_password("incorrect", expected)
    assert not verify_password("anything", "")
    limiter = LoginLimiter()
    for _ in range(5):
        assert limiter.allowed("client")
        limiter.record_failure("client")
    assert not limiter.allowed("client")
    assert limiter.allowed("other-client")


def test_dispatch_is_allowlisted_fixed_and_bounded(monkeypatch) -> None:
    monkeypatch.setattr("atlas.cloud.client._LAST_SUBMIT", 0)
    # A newly booted worker must accept its first request before 60 seconds uptime.
    monkeypatch.setattr("atlas.cloud.client.time.monotonic", lambda: 10.0)
    requests = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.method == "GET":
            return httpx.Response(200, json={"workflow_runs": []})
        return httpx.Response(204)

    client = CloudClient(config(), httpx.Client(transport=httpx.MockTransport(handler)))
    with pytest.raises(PermissionError):
        client.submit("unapproved/repo", 1)
    assert not requests
    request_id = client.submit("target/project", 3, 2)
    payload = json.loads(requests[-1].content)
    assert payload["ref"] == "main"
    assert payload["inputs"]["request_id"] == request_id and len(request_id) == 32
    assert payload["inputs"]["repository"] == "target/project"
    assert (
        requests[-1].url.path == "/repos/owner/atlas/actions/workflows/cloud-review.yml/dispatches"
    )
    with pytest.raises(CloudError, match="just submitted"):
        client.submit("target/project", 3)
    assert len(requests) == 2


def test_busy_runner_is_not_dispatched_again(monkeypatch) -> None:
    monkeypatch.setattr("atlas.cloud.client._LAST_SUBMIT", 0)

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        return httpx.Response(
            200,
            json={"workflow_runs": [{"display_title": "ATLAS review x", "status": "in_progress"}]},
        )

    with pytest.raises(CloudError, match="already queued"):
        CloudClient(config(), httpx.Client(transport=httpx.MockTransport(handler))).submit(
            "target/project", 1
        )


def artifact(files: dict[str, bytes]) -> bytes:
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        for path, data in files.items():
            archive.writestr(path, data)
    return output.getvalue()


def test_artifact_validation_and_atomic_save(tmp_path: Path) -> None:
    report = RunReport(run_id="a" * 12, state=State.DONE)
    data = artifact(
        {
            "report.json": report.model_dump_json().encode(),
            "report.md": b"report",
            "trace.jsonl": b"",
        }
    )
    parsed, files = unpack_artifact(data)
    directory = save_artifact(tmp_path, parsed, files)
    assert json.loads((directory / "report.json").read_text())["run_id"] == "a" * 12
    assert not list(directory.glob("*.tmp"))
    with pytest.raises(CloudError, match="filename"):
        unpack_artifact(artifact({"../escape": b"bad"}))
    with pytest.raises(CloudError):
        unpack_artifact(b"invalid zip")
    with pytest.raises(CloudError):
        save_artifact(tmp_path, report, {"../../escape": b"bad"})


def test_provider_errors_do_not_echo_control_credentials() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(403, json={"message": "test-control-credential"})

    client = CloudClient(config(), httpx.Client(transport=httpx.MockTransport(handler)))
    with pytest.raises(CloudError) as caught:
        client.runs()
    assert "test-control-credential" not in str(caught.value)


def test_cloud_start_refuses_missing_auth(monkeypatch) -> None:
    from atlas.cloud.start import main

    monkeypatch.setenv("ATLAS_CLOUD_ENABLED", "true")
    monkeypatch.setenv("ATLAS_CLOUD_CONTROL_TOKEN", "")
    monkeypatch.setenv("ATLAS_CLOUD_PASSWORD_HASH", "")
    with pytest.raises(SystemExit, match="refusing to start"):
        main()


def test_signed_artifact_download_never_receives_control_token() -> None:
    report = RunReport(run_id="b" * 12, state=State.DONE)
    content = artifact({"report.json": report.model_dump_json().encode()})

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "api.github.com":
            if request.url.path.endswith("/artifacts"):
                return httpx.Response(
                    200,
                    json={"artifacts": [{"id": 1, "name": "atlas-review-test", "expired": False}]},
                )
            return httpx.Response(
                302,
                headers={
                    "location": "https://results.blob.core.windows.net/archive.zip?signature=test"
                },
            )
        assert "authorization" not in request.headers
        return httpx.Response(200, content=content)

    parsed, _ = CloudClient(
        config(), httpx.Client(transport=httpx.MockTransport(handler))
    ).artifact(1)
    assert parsed.run_id == "b" * 12


def test_unexpected_artifact_redirect_is_refused() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "api.github.com"
        if request.url.path.endswith("/artifacts"):
            return httpx.Response(200, json={"artifacts": [{"id": 1, "name": "atlas-review-test"}]})
        return httpx.Response(302, headers={"location": "https://untrusted.invalid/archive"})

    with pytest.raises(CloudError, match="unexpected artifact"):
        CloudClient(config(), httpx.Client(transport=httpx.MockTransport(handler))).artifact(1)


def test_failed_review_retains_artifact_but_marks_worker_failed(
    tmp_path: Path, monkeypatch
) -> None:
    from types import SimpleNamespace

    from atlas.cloud import worker

    report = RunReport(run_id="c" * 12, state=State.FAILED, error="Provider quota rejected request")
    evidence = tmp_path / "evidence"
    evidence.mkdir()
    for name, data in {
        "report.json": report.model_dump_json(),
        "report.md": "Failed review",
        "trace.jsonl": "",
    }.items():
        (evidence / name).write_text(data)

    class Engine:
        def __init__(self, settings):
            self.started = 0
            self.trace = SimpleNamespace(directory=evidence)

        def run(self, prepare):
            return report

    monkeypatch.setattr(worker, "Orchestrator", Engine)
    monkeypatch.setattr(
        worker,
        "Settings",
        lambda **kwargs: Settings(_env_file=None, allowed_repos=["target/project"]),
    )
    monkeypatch.setenv("ATLAS_REQUEST_ID", "d" * 32)
    monkeypatch.setenv("ATLAS_TARGET_REPOSITORY", "target/project")
    monkeypatch.setenv("ATLAS_TARGET_PR", "1")
    monkeypatch.setenv("ATLAS_REQUEST_HYPOTHESES", "1")
    monkeypatch.chdir(tmp_path)
    with pytest.raises(SystemExit) as caught:
        worker.main()
    assert caught.value.code == 1
    saved = json.loads((tmp_path / "cloud-results/report.json").read_text())
    assert saved["state"] == "FAILED"
    assert (tmp_path / "cloud-results/request.json").exists()
