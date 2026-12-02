"""Propose one-file repairs on disposable copies. No push/merge capability exists."""

import difflib
import shutil
import tempfile
from pathlib import Path

from atlas.agents.context import safe_path
from atlas.llm import StructuredLLM
from atlas.models import PatchProposal, RunReport, State, Status
from atlas.sandbox import Executor
from atlas.tools import ToolRunner
from atlas.tools.runner import REPRO_COMMAND
from atlas.trace import TraceWriter


class Fixer:
    def __init__(self, llm: StructuredLLM, executor: Executor, trace: TraceWriter) -> None:
        self.llm, self.executor, self.trace = llm, executor, trace

    def propose(self, report: RunReport, head: Path) -> None:
        verified = [
            finding for finding in report.findings if finding.verification.status == Status.VERIFIED
        ]
        if not verified:
            self.trace.emit(State.FIX, "fix_skipped", reason="No verified findings")
            return
        finding = verified[0]
        source_path = head / finding.hypothesis.path
        proposal = self.llm.ask(
            "fix",
            {"finding": finding.model_dump(), "source": source_path.read_text()[:30000]},
            PatchProposal,
        )
        path = safe_path(proposal.path)
        if proposal.path != finding.hypothesis.path or path.suffix != ".py":
            self.trace.emit(
                State.FIX, "fix_rejected", reason="Patch must modify the verified Python file only"
            )
            return
        original = source_path.read_text()
        diff = "".join(
            difflib.unified_diff(
                original.splitlines(keepends=True),
                proposal.replacement.splitlines(keepends=True),
                fromfile="a/" + proposal.path,
                tofile="b/" + proposal.path,
            )
        )
        with tempfile.TemporaryDirectory(prefix="atlas-fix-") as directory:
            copy = Path(directory) / "fix"
            shutil.copytree(head, copy)
            target = copy.joinpath(*path.parts)
            if not target.is_file() or target.is_symlink():
                raise ValueError("Patch target is not a regular reviewed file")
            target.write_text(proposal.replacement)
            suite = ToolRunner(self.executor).run("pytest", copy)
            results = [suite]
            for item in verified:
                result = self.executor.execute(
                    copy, list(REPRO_COMMAND), test_code=item.verification.test_code
                )
                results.append(result)
            passed = all(result.exit_code == 0 and not result.timed_out for result in results)
            artifact = "fix.patch" if passed else "fix-rejected.patch"
            self.trace.save(artifact, diff)
            self.trace.emit(
                State.FIX,
                "fix_validated" if passed else "fix_rejected",
                artifact=artifact,
                executions=[result.model_dump() for result in results],
                explanation=proposal.explanation,
                approval="Artifact only; no remote mutation or working-tree application",
            )
