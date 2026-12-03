"""Trusted GitHub Actions worker. PR code still executes only through DockerSandbox."""

import json
import os
import re
import shutil
from pathlib import Path

from atlas.config import Settings
from atlas.github import GitHubClient
from atlas.orchestrator import Orchestrator


def main() -> None:
    request_id = os.environ.get("ATLAS_REQUEST_ID", "")
    repository = os.environ.get("ATLAS_TARGET_REPOSITORY", "")
    if not re.fullmatch(r"[a-f0-9]{32}", request_id):
        raise ValueError("Invalid request ID")
    number = int(os.environ.get("ATLAS_TARGET_PR", "0"))
    hypotheses = int(os.environ.get("ATLAS_REQUEST_HYPOTHESES", "6"))
    if not 1 <= hypotheses <= 10 or number < 1:
        raise ValueError("Invalid review bounds")
    config = Settings(max_hypotheses=hypotheses)
    config.check_repo(repository)
    engine = Orchestrator(config)
    client = GitHubClient(config, deadline=engine.started + config.max_seconds, trace=engine.trace)
    report = engine.run(lambda directory: client.fetch(repository, number, directory))
    output = Path("cloud-results")
    output.mkdir(exist_ok=True)
    for name in ["report.json", "report.md", "trace.jsonl"]:
        shutil.copyfile(engine.trace.directory / name, output / name)
    (output / "request.json").write_text(
        json.dumps(
            {
                "request_id": request_id,
                "repository": repository,
                "pr_number": number,
                "review_run_id": report.run_id,
            }
        )
    )
    print(f"Review {report.run_id}: {report.state}; evidence saved for artifact upload")
    if report.state != "DONE":
        # Artifact upload uses if: always(), so failed reviews retain their evidence.
        raise SystemExit(1)


if __name__ == "__main__":
    main()
