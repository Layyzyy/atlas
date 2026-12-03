"""An explicit fixture oracle for the shipped sample. Never a real-model substitute."""

import json
from typing import Any

from atlas.llm.client import LLMError, Reply
from atlas.llm.contracts import RECIPES


class FixtureProvider:
    def complete(self, system: str, payload: str, schema: dict[str, Any]) -> Reply:
        request = json.loads(payload)
        task, data = request["task"], request["untrusted_data"]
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
            diff = data.get("diff", "")
            risk = data.get("risk")
            items = []
            for recipe in RECIPES:
                added = "\n".join(
                    row[1:]
                    for row in diff.splitlines()
                    if row.startswith("+") and not row.startswith("+++")
                )
                removed = "\n".join(
                    row[1:]
                    for row in diff.splitlines()
                    if row.startswith("-") and not row.startswith("---")
                )
                trigger = (
                    (recipe.bad in added) if recipe.bad else ("def test_zero_total():" in removed)
                )
                if not trigger or (
                    risk and (risk["path"] != recipe.path or risk["symbol"] != recipe.symbol)
                ):
                    continue
                # Baseline gets only a diff; resolve its line from the first matching added hunk.
                line = risk["line"] if risk else self.diff_line(diff, recipe.bad or "", recipe.path)
                items.append(
                    {
                        "id": recipe.id,
                        "path": recipe.path,
                        "line": max(1, line),
                        "title": recipe.title,
                        "explanation": "The documented sample contract changes in this diff: "
                        + recipe.title,
                        "category": recipe.category,
                        "severity": "high" if recipe.category == "security" else "medium",
                    }
                )
            return Reply(json.dumps({"items": items}))
        if task == "reproduce":
            selected = next((r for r in RECIPES if r.id == data["hypothesis"]["id"]), None)
            if selected:
                return Reply(
                    json.dumps(
                        {
                            "test_code": selected.test_code,
                            "rationale": "Curated sample contract; check actual differential execution",
                        }
                    )
                )
        if task == "fix":
            selected = next(
                (r for r in RECIPES if r.id == data["finding"]["hypothesis"]["id"]), None
            )
            if selected and selected.bad:
                return Reply(
                    json.dumps(
                        {
                            "path": selected.path,
                            "replacement": data["source"].replace(selected.bad, selected.good),
                            "explanation": "Restore the sample contract",
                        }
                    )
                )
        raise LLMError(
            "Fixture provider only supports authored contracts for benchmark/sample_repo"
        )

    @staticmethod
    def diff_line(diff: str, needle: str, path: str) -> int:
        import re

        line = 1
        active = False
        for row in diff.splitlines():
            if row.startswith("+++ b/"):
                active = row[6:] == path
            elif match := re.match(r"@@ -\d+(?:,\d+)? \+(\d+)", row):
                line = int(match.group(1))
            elif active and row.startswith("+") and not row.startswith("+++"):
                if needle.splitlines() and needle.splitlines()[0] in row:
                    return line
                line += 1
            elif row.startswith(" "):
                line += 1
        return max(1, line)
