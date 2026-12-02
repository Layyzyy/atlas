from pathlib import Path

from atlas.dashboard.data import load_reports, load_trace
from atlas.models import RunReport, State


def test_corrupt_runs_and_trace_are_tolerated(tmp_path: Path) -> None:
    bad = tmp_path / "bad"
    bad.mkdir()
    (bad / "report.json").write_text("not-json")
    good = tmp_path / "good"
    good.mkdir()
    (good / "report.json").write_text(RunReport(run_id="good", state=State.DONE).model_dump_json())
    (good / "trace.jsonl").write_text(
        "bad row\n"
        + '{"run_id":"good","state":"DONE","event":"finished","timestamp":"now","data":{}}\n'
    )
    assert len(load_reports([tmp_path])) == 1
    assert len(load_trace(good)) == 1
