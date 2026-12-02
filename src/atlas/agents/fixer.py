"""Fix proposal implementation is added in build step 10."""

from pathlib import Path

from atlas.llm import StructuredLLM
from atlas.models import RunReport
from atlas.sandbox import Executor
from atlas.trace import TraceWriter


class Fixer:
    def __init__(self, llm: StructuredLLM, executor: Executor, trace: TraceWriter) -> None:
        self.trace = trace

    def propose(self, report: RunReport, head: Path) -> None:
        raise ValueError("Fix proposals are not yet implemented")
