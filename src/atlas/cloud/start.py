"""Validate production settings and exec Streamlit with a managed-platform port."""

import os
import re
import sys
from pathlib import Path

from atlas.config import Settings


def main() -> None:
    config = Settings()
    if config.cloud_enabled:
        if not config.cloud_control_token.get_secret_value() or not re.fullmatch(
            r"[a-f0-9]{64}", config.cloud_password_hash.get_secret_value()
        ):
            raise SystemExit("Cloud authentication is not configured; refusing to start")
        if (
            not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", config.cloud_repository)
            or not config.allowed_repos
        ):
            raise SystemExit("Cloud control repository and target allowlist are required")
    port = int(os.environ.get("PORT", "8501"))
    if not 1024 <= port <= 65535:
        raise SystemExit("PORT must be 1024-65535")
    script = Path(__file__).resolve().parents[1] / "dashboard" / "app.py"
    os.execv(
        sys.executable,
        [
            sys.executable,
            "-m",
            "streamlit",
            "run",
            str(script),
            "--server.address=0.0.0.0",
            f"--server.port={port}",
            "--server.headless=true",
            "--browser.gatherUsageStats=false",
        ],
    )


if __name__ == "__main__":
    main()
