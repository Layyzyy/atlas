"""Tool-guided investigation; model decisions are limited to an enum of capabilities."""

from pathlib import Path

from atlas.languages import RUNTIMES, allowed_tools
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
            permitted = allowed_tools(risk.language)
            focused_diff = context.file_diffs.get(risk.path, context.diff)
            plan = self.llm.ask(
                "plan",
                {
                    "risk": risk.model_dump(),
                    "diff": focused_diff[:4000],
                    "allowed_tools": permitted,
                    "runtime": RUNTIMES.get(risk.language, "generic text only"),
                },
                InvestigationPlan,
            )
            selected = [tool for tool in plan.tools if tool in permitted] or permitted
            for tool in dict.fromkeys(selected):
                key = f"{tool}:{risk.path}" if tool == "syntax" else tool
                if key not in self.results:
                    self.results[key] = self.tools.run(tool, head, path=risk.path)
            related = {
                name: source[:8000]
                for name, source in context.sources.items()
                if name == risk.path or name in {test.rsplit(":", 1)[0] for test in risk.tests}
            }
            data = {
                "risk": risk.model_dump(),
                "available_runtime": RUNTIMES.get(
                    risk.language, "No bundled native runtime; generic text checks only"
                ),
                "diff": focused_diff[:6000],
                "sources": related,
                "title": context.title[:1000],
                "body": context.body[:2000],
                "linked_issue": context.linked_issue[:2000],
                "tools": [
                    {
                        "tool": result.tool,
                        "exit_code": result.exit_code,
                        "timed_out": result.timed_out,
                        "stdout": result.stdout[:2000],
                        "stderr": result.stderr[:1000],
                    }
                    for key, result in self.results.items()
                    if key in permitted or key == f"syntax:{risk.path}"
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
