"""One-call, diff-only baseline; outputs schema-valid comments without verification."""

import argparse
import json
from pathlib import Path

from atlas.config import Settings
from atlas.evaluation import baseline_single_call
from atlas.llm import create_llm
from atlas.trace import redact

__all__ = ["baseline_single_call"]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("diff", type=Path)
    args = parser.parse_args()
    config = Settings()
    llm = create_llm(config)
    comments, tokens, measured = baseline_single_call(llm.provider, args.diff.read_text())
    print(
        redact(
            json.dumps(
                {
                    "comments": comments.model_dump(),
                    "tokens": tokens,
                    "tokens_measured": measured,
                    "provider": config.llm_provider,
                },
                indent=2,
            ),
            (config.llm_api_key.get_secret_value(),),
        )
    )


if __name__ == "__main__":
    main()
