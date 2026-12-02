"""Offline demonstration provider, deliberately restricted to the shipped sample."""

import json
from typing import Any

from atlas.llm.client import LLMError, Reply


class DemoProvider:
    def complete(self, system: str, payload: str, schema: dict[str, Any]) -> Reply:
        request = json.loads(payload)
        task = request["task"]
        if task == "plan":
            return Reply(
                json.dumps(
                    {
                        "tools": ["ruff", "mypy", "bandit", "pytest"],
                        "reason": "Collect independent diagnostics before hypotheses",
                    }
                )
            )
        if task in {"hypotheses", "baseline"}:
            return Reply('{"items": []}')
        raise LLMError(
            "Demo provider supports only the shipped sample (recipes added with benchmark)"
        )
