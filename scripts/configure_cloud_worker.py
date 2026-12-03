"""Configure Actions worker secrets via stdin; never print or write their values."""

import argparse
import json
import re
import subprocess

from atlas.config import Settings


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository", default="Layyzyy/atlas")
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", args.repository):
        raise SystemExit("Invalid control repository")
    config = Settings()
    values = {
        "ATLAS_LLM_API_KEY": config.llm_api_key.get_secret_value(),
        "ATLAS_REVIEW_GITHUB_TOKEN": config.github_token.get_secret_value(),
        "ATLAS_ALLOWED_REPOS": json.dumps(config.allowed_repos),
    }
    if not all(values.values()) or not config.allowed_repos:
        raise SystemExit("Review keys and target allowlist must be configured locally first")
    variables = {
        "ATLAS_LLM_PROVIDER": config.llm_provider,
        "ATLAS_LLM_BASE_URL": config.llm_base_url,
        "ATLAS_MODEL": config.model,
        "ATLAS_LLM_MAX_OUTPUT_TOKENS": str(config.llm_max_output_tokens),
        "ATLAS_GROQ_MAX_OUTPUT_TOKENS": str(config.groq_max_output_tokens),
    }
    for kind, items in [("secret", values), ("variable", variables)]:
        for name, value in items.items():
            result = subprocess.run(
                ["gh", kind, "set", name, "--repo", args.repository],
                input=value,
                capture_output=True,
                text=True,
                check=False,
            )
            if result.returncode:
                raise SystemExit(f"Could not configure {kind} {name}; check GitHub CLI permissions")
            print(f"Configured {kind}: {name}")


if __name__ == "__main__":
    main()
