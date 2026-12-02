"""Tool-guided investigation; model decisions are limited to an enum of capabilities."""

from pathlib import Path

from atlas.llm import StructuredLLM
from atlas.models import Hypotheses, Hypothesis, InvestigationPlan, PullRequestContext, ToolResult
from atlas.tools import ToolRunner


class InvestigatorAgent:
    def __init__(self, llm: StructuredLLM, tools: ToolRunner, max_hypotheses: int = 6) -> None:
        self.llm = llm
        self.tools = tools
        self.max_hypotheses = max_hypotheses
        self.results: dict[str, ToolResult] = {}

    def investigate(self, context: PullRequestContext, head: Path) -> list[Hypothesis]:
        hypotheses: list[Hypothesis] = []
        for risk in context.risks[: self.max_hypotheses]:
            plan = self.llm.ask(
                "plan", {"risk": risk.model_dump(), "diff": context.diff[:12000]}, InvestigationPlan
            )
            for tool in dict.fromkeys(plan.tools or ["ruff"]):
                if tool not in self.results:
                    self.results[tool] = self.tools.run(tool, head)
            related = {
                name: source[:16000]
                for name, source in context.sources.items()
                if name == risk.path or name in {test.rsplit(":", 1)[0] for test in risk.tests}
            }
            data = {
                "risk": risk.model_dump(),
                "diff": context.diff[:16000],
                "sources": related,
                "title": context.title[:1000],
                "body": context.body[:2000],
                "linked_issue": context.linked_issue[:2000],
                "tools": [
                    result.model_dump()
                    | {"stdout": result.stdout[:5000], "stderr": result.stderr[:2000]}
                    for result in self.results.values()
                ],
            }
            proposed = self.llm.ask("hypotheses", data, Hypotheses)
            # Model-supplied paths never become file reads or executable commands.
            for item in proposed.items:
                if item.path != risk.path or item.path not in context.changed_lines:
                    continue
                hypotheses.append(item)
                if len(hypotheses) >= self.max_hypotheses:
                    return hypotheses
        return hypotheses
