"""Run with `atlas dashboard`. This application never executes reviewed code."""

from pathlib import Path

import streamlit as st

from atlas.config import Settings
from atlas.dashboard.data import load_reports, load_trace
from atlas.models import Status


def main() -> None:
    st.set_page_config(page_title="ATLAS · Evidence before opinion", page_icon="◈", layout="wide")
    st.markdown(
        """<style>
    .stApp {background:#0c111b;color:#e7edf7}
    [data-testid="stSidebar"] {background:#111a29}
    h1,h2,h3 {letter-spacing:-.035em}
    [data-testid="stMetric"] {background:#142137;border:1px solid #263955;
      border-radius:12px;padding:18px}
    </style>""",
        unsafe_allow_html=True,
    )
    st.caption("◈  ATLAS / REVIEW INTELLIGENCE")
    st.title("Evidence before opinion.")
    st.write(
        "Inspect verified regressions, replay the agent's decisions, and measure what it found."
    )
    project = Path(__file__).resolve().parents[3]
    config = Settings()
    if config.cloud_enabled:
        from atlas.cloud.ui import render_cloud, require_login

        require_login(config)
        render_cloud(config)
    runs = load_reports([config.runs_dir, project / "examples"])
    st.sidebar.title("ATLAS")
    st.sidebar.caption("Verification-first multi-language code review")
    if not runs:
        st.info("No runs yet. Run atlas review-local on the sample repository to record evidence.")
        return
    labels = [f"{report.run_id} · {report.state} · {report.provider}" for _, report in runs]
    desired = st.session_state.get("atlas_selected_run_id")
    default_index = next(
        (i for i, (_, report) in enumerate(runs) if report.run_id == desired),
        next((i for i, (path, _) in enumerate(runs) if path.name == "sample-run"), 0),
    )
    index = st.sidebar.selectbox(
        "Review run", range(len(runs)), index=default_index, format_func=lambda i: labels[i]
    )
    directory, report = runs[index]
    st.sidebar.code(report.run_id)
    st.sidebar.write(f"State: {report.state}")
    st.sidebar.caption(
        "Private cloud evidence; reviews execute in isolated runners. No comments are posted."
        if config.cloud_enabled
        else "Local artifacts only. The dashboard does not post reviews or execute code."
    )
    st.subheader(f"Review result: {report.state}")
    if report.context:
        st.caption("Languages: " + ", ".join(sorted(report.context.languages)))
        for warning in report.context.coverage_warnings:
            st.warning(warning)
        if report.context.skipped_files:
            with st.expander("Skipped files and coverage limits"):
                st.json(report.context.skipped_files)
        if report.context.truncated:
            st.warning("Context was truncated. Coverage is incomplete.")
    if report.error:
        st.error(report.error)
    verified = sum(item.verification.status == Status.VERIFIED for item in report.findings)
    columns = st.columns(4)
    for col, name, value in zip(
        columns,
        ["Verified findings", "Tool executions", "Tokens", "Elapsed"],
        [str(verified), str(report.tool_calls), f"{report.tokens:,}", f"{report.duration:.2f}s"],
        strict=True,
    ):
        col.metric(name, value)
    evidence, timeline, context_tab, benchmark = st.tabs(
        ["Findings & evidence", "Agent timeline", "Context map", "Benchmark"]
    )
    with evidence:
        if not report.findings:
            if report.state in {"FAILED", "ABORTED"}:
                st.warning(
                    "Review did not complete. No conclusion about code correctness is available."
                )
            else:
                st.info(
                    "No verified findings were established within this review. Check coverage and limits before drawing conclusions."
                )
        for item in report.findings:
            hyp, result = item.hypothesis, item.verification
            with st.expander(
                f"{result.status} · {hyp.title} · {hyp.path}:{hyp.line}",
                expanded=result.status == Status.VERIFIED,
            ):
                st.write(hyp.explanation)
                st.write(result.evidence)
                st.code(" ".join(result.command), language="bash")
                st.code(result.test_code, language="python")
                for observation in result.executions:
                    st.caption(
                        f"{observation.revision or 'execution'} · exit {observation.exit_code} · {observation.duration:.3f}s"
                    )
                    st.code(observation.stdout + observation.stderr, language="text")
    with timeline:
        events = load_trace(directory)
        st.caption(
            f"{len(events)} recorded state transitions, model decisions and tool observations"
        )
        for event in events:
            with st.expander(f"{event.timestamp[11:19]} · {event.state} / {event.event}"):
                st.json(event.data)
    with context_tab:
        if report.context:
            st.dataframe([risk.model_dump() for risk in report.context.risks], width="stretch")
            st.code(report.context.diff, language="diff")
    with benchmark:
        evaluation = project / "docs" / "evaluation.md"
        if evaluation.is_file():
            st.markdown(evaluation.read_text())
        else:
            st.info("Run atlas benchmark to generate measured results.")
    st.download_button(
        "Download run JSON",
        report.model_dump_json(indent=2),
        file_name=f"atlas-{report.run_id}.json",
        mime="application/json",
    )


if __name__ == "__main__":
    main()
