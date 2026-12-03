"""Small Actions client: fixed control repository, allowlisted targets, bounded artifacts."""

import io
import re
import tempfile
import threading
import time
import uuid
import zipfile
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import httpx

from atlas.config import Settings
from atlas.models import RunReport

_LOCK = threading.Lock()
_LAST_SUBMIT = 0.0
MAX_ARTIFACT = 25 * 1024 * 1024


class CloudError(RuntimeError):
    pass


def validate_target(config: Settings, repository: str, number: int) -> None:
    config.check_repo(repository)
    if (
        not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository)
        or not 1 <= number <= 10000000
    ):
        raise ValueError("Use owner/repository and a positive pull-request number")


class CloudClient:
    def __init__(self, config: Settings, client: httpx.Client | None = None) -> None:
        self.config = config
        if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", config.cloud_repository):
            raise CloudError("ATLAS_CLOUD_REPOSITORY must identify the trusted ATLAS repository")
        if not config.cloud_control_token.get_secret_value():
            raise CloudError("Cloud Actions token is not configured")
        self.client = client or httpx.Client(timeout=20, follow_redirects=False)
        self.prefix = f"/repos/{config.cloud_repository}"

    def request(self, method: str, path: str, body: dict[str, Any] | None = None) -> httpx.Response:
        try:
            response = self.client.request(
                method,
                "https://api.github.com" + self.prefix + path,
                headers={
                    "Authorization": "Bearer " + self.config.cloud_control_token.get_secret_value(),
                    "Accept": "application/vnd.github+json",
                    "X-GitHub-Api-Version": "2022-11-28",
                },
                json=body,
            )
        except httpx.HTTPError as exc:
            raise CloudError(
                f"GitHub connection failed ({type(exc).__name__}); refresh status later"
            ) from None
        if response.status_code >= 400:
            hints = {
                401: "Actions token is invalid",
                403: "Actions permission/quota is unavailable",
                404: "Private ATLAS repository/workflow is unavailable to the Actions token",
                422: "Workflow inputs were rejected",
                429: "GitHub rate limit; refresh later",
            }
            raise CloudError(
                f"GitHub HTTP {response.status_code}: "
                + hints.get(response.status_code, "request failed; retry later")
            )
        return response

    def runs(self) -> list[dict[str, Any]]:
        data = self.request(
            "GET", "/actions/workflows/cloud-review.yml/runs?event=workflow_dispatch&per_page=30"
        ).json()
        return [
            row
            for row in data.get("workflow_runs", [])
            if str(row.get("display_title", "")).startswith("ATLAS review ")
        ]

    def submit(self, repository: str, number: int, max_hypotheses: int = 6) -> str:
        global _LAST_SUBMIT
        validate_target(self.config, repository, number)
        if not 1 <= max_hypotheses <= 10:
            raise ValueError("Browser reviews allow 1-10 risk items per job")
        with _LOCK:
            # One deployed web instance; avoid repeated submits before Actions indexing catches up.
            if _LAST_SUBMIT > 0 and time.monotonic() - _LAST_SUBMIT < 60:
                raise CloudError(
                    "A request was just submitted. Refresh its status before starting another."
                )
            active = [row for row in self.runs() if row.get("status") != "completed"]
            if active:
                raise CloudError(
                    "A review is already queued/running. Wait for completion before starting another."
                )
            request_id = uuid.uuid4().hex
            _LAST_SUBMIT = time.monotonic()
            self.request(
                "POST",
                "/actions/workflows/cloud-review.yml/dispatches",
                {
                    "ref": "main",
                    "inputs": {
                        "request_id": request_id,
                        "repository": repository,
                        "pr_number": str(number),
                        "max_hypotheses": str(max_hypotheses),
                    },
                },
            )
            _LAST_SUBMIT = time.monotonic()
            return request_id

    def artifact(self, run_id: int) -> tuple[RunReport, dict[str, bytes]]:
        if run_id < 1:
            raise ValueError("Invalid workflow run ID")
        artifacts = (
            self.request("GET", f"/actions/runs/{run_id}/artifacts").json().get("artifacts", [])
        )
        matches = [
            row
            for row in artifacts
            if row.get("name", "").startswith("atlas-review-") and not row.get("expired")
        ]
        if len(matches) != 1:
            raise CloudError("Results are not ready or have expired. Check the job status/logs.")
        response = self.request("GET", f"/actions/artifacts/{int(matches[0]['id'])}/zip")
        data = response.content
        if response.status_code in {301, 302, 307}:
            location = response.headers.get("location", "")
            host = urlparse(location).hostname or ""
            if urlparse(location).scheme != "https" or not (
                host.endswith(".blob.core.windows.net")
                or host.endswith(".actions.githubusercontent.com")
                or host.endswith(".githubusercontent.com")
            ):
                raise CloudError("Refusing unexpected artifact download host")
            try:
                # Signed download URL, without forwarding the control credential.
                with self.client.stream("GET", location, timeout=30) as download:
                    download.raise_for_status()
                    chunks = bytearray()
                    for chunk in download.iter_bytes():
                        chunks.extend(chunk)
                        if len(chunks) > MAX_ARTIFACT:
                            raise CloudError("Artifact exceeds size limit")
                    data = bytes(chunks)
            except httpx.HTTPError:
                raise CloudError("Artifact download failed; refresh and retry") from None
        return unpack_artifact(data)


def unpack_artifact(data: bytes) -> tuple[RunReport, dict[str, bytes]]:
    if len(data) > MAX_ARTIFACT:
        raise CloudError("Artifact exceeds size limit")
    files: dict[str, bytes] = {}
    allowed = {"report.json", "report.md", "trace.jsonl", "request.json"}
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            if (
                len(archive.infolist()) > 10
                or sum(x.file_size for x in archive.infolist()) > MAX_ARTIFACT
            ):
                raise CloudError("Expanded artifact exceeds size/count limit")
            for entry in archive.infolist():
                if entry.is_dir():
                    continue
                if entry.filename not in allowed or entry.filename in files:
                    raise CloudError("Unexpected artifact filename; extraction refused")
                contents = archive.read(entry)
                contents.decode("utf-8")
                files[entry.filename] = contents
        if "report.json" not in files:
            raise CloudError("Job did not produce a review report; inspect workflow logs")
        report = RunReport.model_validate_json(files["report.json"])
        if not re.fullmatch(r"[a-f0-9]{12}", report.run_id):
            raise CloudError("Invalid report identifier")
        return report, files
    except (ValueError, zipfile.BadZipFile, RuntimeError) as exc:
        if isinstance(exc, CloudError):
            raise
        raise CloudError("Invalid review artifact") from None


def save_artifact(root: Path, report: RunReport, files: dict[str, bytes]) -> Path:
    if not re.fullmatch(r"[a-f0-9]{12}", report.run_id):
        raise CloudError("Invalid report identifier")
    directory = root / report.run_id
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    for name, data in files.items():
        if name not in {"report.json", "report.md", "trace.jsonl", "request.json"}:
            raise CloudError("Unexpected result file")
        target = directory / name
        if target.is_symlink():
            raise CloudError("Unsafe result path")
        with tempfile.NamedTemporaryFile(dir=directory, prefix="." + name, delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(data)
        try:
            temporary.replace(target)
        finally:
            temporary.unlink(missing_ok=True)
    return directory
