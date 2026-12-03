"""Create a free Render web service using a temporary runtime secret file."""

import argparse
import hashlib
import json
import os
import re
import secrets
import subprocess
import tempfile
from pathlib import Path

from atlas.config import Settings

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository", default="Layyzyy/atlas")
    parser.add_argument("--name", default="atlas")
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", args.repository) or not re.fullmatch(
        r"[a-z][a-z0-9-]{1,40}", args.name
    ):
        raise SystemExit("Invalid repository/service name")
    metadata_path = ROOT / "output" / "deployment.json"
    if metadata_path.exists():
        existing = json.loads(metadata_path.read_text())
        if existing.get("repository") == args.repository and re.fullmatch(
            r"srv-[a-z0-9]+", existing.get("service_id", "")
        ):
            print("Reusing existing Render service:", existing["service_id"])
            print("URL:", existing.get("url", ""))
            print(
                "No duplicate service created. Use render deploys create SERVICE_ID for a new rollout."
            )
            return
    config = Settings()
    token = config.cloud_control_token.get_secret_value()
    if not token or not config.allowed_repos:
        raise SystemExit("Actions controller token and target allowlist must be configured first")
    credentials = ROOT / ".env.deployment"
    if credentials.exists():
        values = dict(
            line.split("=", 1) for line in credentials.read_text().splitlines() if "=" in line
        )
        password = values.get("ATLAS_WEB_LOGIN_PASSWORD", "")
        if len(password) < 24:
            raise SystemExit(
                "Existing deployment password is missing/too short; inspect .env.deployment"
            )
    else:
        password = secrets.token_urlsafe(24)
        descriptor = os.open(credentials, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, "w") as stream:
            stream.write("ATLAS_WEB_LOGIN_PASSWORD=" + password + "\n")
    credentials.chmod(0o600)
    secret_config = (
        "\n".join(
            [
                "ATLAS_CLOUD_ENABLED=true",
                "ATLAS_CLOUD_REPOSITORY=" + args.repository,
                "ATLAS_CLOUD_CONTROL_TOKEN=" + token,
                "ATLAS_CLOUD_PASSWORD_HASH=" + hashlib.sha256(password.encode()).hexdigest(),
                "ATLAS_ALLOWED_REPOS=" + json.dumps(config.allowed_repos),
                "ATLAS_RUNS_DIR=/tmp/atlas-runs",
            ]
        )
        + "\n"
    )
    with tempfile.TemporaryDirectory(prefix="atlas-render-secret-") as directory:
        path = Path(directory) / "atlas.env"
        path.write_text(secret_config)
        path.chmod(0o600)
        command = [
            "render",
            "services",
            "create",
            "--name",
            args.name,
            "--type",
            "web_service",
            "--repo",
            "https://github.com/" + args.repository,
            "--branch",
            "main",
            "--runtime",
            "docker",
            "--plan",
            "free",
            "--region",
            "singapore",
            "--health-check-path",
            "/_stcore/health",
            "--auto-deploy=false",
            "--secret-file",
            "atlas.env:" + str(path),
            "--env-var",
            "ATLAS_CONFIG_FILE=/etc/secrets/atlas.env",
            "--env-var",
            "PORT=10000",
            "--output",
            "json",
            "--confirm",
        ]
        result = subprocess.run(command, capture_output=True, text=True, check=False, timeout=120)
        if result.returncode:
            # Never echo native raw output: it may contain secret-file values.
            text = (result.stdout + result.stderr).lower()
            if "repository" in text or "repo" in text:
                raise SystemExit(
                    "Render could not access the private repository. Grant its GitHub integration access to the ATLAS repo, then retry."
                )
            raise SystemExit(
                "Render service creation failed. Inspect the Render dashboard; credentials were not printed."
            )
        try:
            data = json.loads(result.stdout)
            service = data.get("service", data)
            identifier = service["id"]
            url = service.get("serviceDetails", {}).get("url", "")
        except (ValueError, KeyError, TypeError):
            raise SystemExit(
                "Render returned an unexpected response. Check its dashboard before retrying creation."
            ) from None
    # Save only nonsensitive deployment metadata to ignored local output.
    metadata = ROOT / "output" / "deployment.json"
    metadata.parent.mkdir(exist_ok=True)
    metadata.write_text(
        json.dumps(
            {
                "service_id": identifier,
                "url": url,
                "plan": "free",
                "repository": args.repository,
                "auto_deploy": False,
            },
            indent=2,
        )
        + "\n"
    )
    with credentials.open("a") as stream:
        if url:
            stream.write("ATLAS_WEB_URL=" + url + "\n")
    print("Created Render service:", identifier)
    print("URL:", url or "pending assignment")
    print("Access password is saved locally in .env.deployment (not printed or committed).")
    print("Free hosting may sleep on inactivity; no paid plan was started.")


if __name__ == "__main__":
    main()
