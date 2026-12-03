"""Authenticated review submission and durable job/result browsing for Streamlit."""

from typing import Any

import streamlit as st

from atlas.cloud.auth import LoginLimiter, verify_password
from atlas.cloud.client import CloudClient, CloudError, save_artifact
from atlas.config import Settings


@st.cache_resource
def _limiter() -> LoginLimiter:
    return LoginLimiter()


@st.cache_resource
def _client() -> CloudClient:
    return CloudClient(Settings())


def require_login(config: Settings) -> None:
    if st.session_state.get("atlas_authenticated"):
        return
    expected = config.cloud_password_hash.get_secret_value()
    if not expected or not config.cloud_control_token.get_secret_value():
        st.error("Deployment authentication is not configured. Contact the owner.")
        st.stop()
    st.subheader("Sign in to ATLAS")
    st.caption("Owner/team access. Review requests use the configured repository allowlist.")
    with st.form("atlas_login", clear_on_submit=True):
        password = st.text_input("Access password", type="password")
        submitted = st.form_submit_button("Sign in")
    if submitted:
        identity = str(getattr(getattr(st, "context", None), "ip_address", None) or "shared")
        limiter = _limiter()
        if not limiter.allowed(identity):
            st.error("Too many attempts. Wait one minute before trying again.")
        elif verify_password(password, expected):
            st.session_state["atlas_authenticated"] = True
            st.rerun()
        else:
            limiter.record_failure(identity)
            st.error("Incorrect access password.")
    st.stop()


def render_cloud(config: Settings) -> None:
    st.sidebar.caption("Cloud reviews execute in GitHub Actions Docker sandboxes.")
    if st.sidebar.button("Sign out"):
        st.session_state.clear()
        st.rerun()
    st.subheader("Start a pull-request review")
    st.caption(
        "Dry-run only. Results and job status survive web-service restarts. One active review at a time."
    )
    with st.form("cloud_review"):
        repository = st.selectbox("Repository", config.allowed_repos)
        number = st.number_input(
            "Pull-request number", min_value=1, max_value=10000000, value=1, step=1
        )
        risks = st.slider("Maximum ranked risks", 1, 10, 6)
        submitted = st.form_submit_button("Start review", type="primary")
    if submitted:
        try:
            request_id = _client().submit(repository, int(number), int(risks))
            st.session_state["atlas_pending_request"] = request_id
            st.success(
                "Review submitted. The job may take several minutes to build/start the isolated sandbox and respect model quotas."
            )
        except (CloudError, ValueError, PermissionError) as exc:
            st.error(str(exc))
    _job_status(config)


@st.fragment(run_every="15s")
def _job_status(config: Settings) -> None:
    st.subheader("Review jobs")
    st.caption(
        "Refreshes every 15 seconds while this page is open. Evidence artifacts are retained for 14 days."
    )
    try:
        jobs = _client().runs()
    except (CloudError, ValueError) as exc:
        st.warning(str(exc))
        return
    pending = st.session_state.get("atlas_pending_request")
    if pending and not any(
        str(row.get("display_title", "")).startswith("ATLAS review " + pending) for row in jobs
    ):
        st.info(
            "Request accepted; waiting for GitHub to index the workflow run. Refresh status before resubmitting."
        )
    if not jobs:
        st.info("No review jobs yet.")
        return
    st.dataframe(
        [
            {
                "Job": row["id"],
                "Target": str(row.get("display_title", "")).split(" | ", 1)[-1],
                "Status": row["status"],
                "Job result": row.get("conclusion") or "",
                "Review state": st.session_state.get("atlas_job_review_states", {}).get(
                    str(row["id"]), "Load evidence to inspect"
                ),
                "Started": row.get("created_at", ""),
            }
            for row in jobs
        ],
        hide_index=True,
        width="stretch",
    )
    selected = st.selectbox(
        "Inspect job",
        range(len(jobs)),
        format_func=lambda i: f"{jobs[i]['id']} · {jobs[i]['status']} · {jobs[i].get('conclusion') or ''}",
    )
    job: dict[str, Any] = jobs[selected]
    st.link_button("Open runner logs on GitHub", job["html_url"])
    if job["status"] != "completed":
        st.info("The job is queued or running. You can close this page and return later.")
    else:
        if job.get("conclusion") != "success":
            st.warning(
                "The job did not complete successfully. Load any available evidence to inspect a review failure, or check the runner logs for infrastructure errors."
            )
        if st.button("Load review evidence", key="load_cloud_evidence"):
            try:
                with st.spinner("Downloading evidence"):
                    report, files = _client().artifact(int(job["id"]))
                    save_artifact(config.runs_dir, report, files)
                states = dict(st.session_state.get("atlas_job_review_states", {}))
                states[str(job["id"])] = report.state.value
                st.session_state["atlas_job_review_states"] = states
                st.session_state["atlas_selected_run_id"] = report.run_id
                st.rerun()
            except (CloudError, ValueError) as exc:
                st.error(str(exc))
    st.divider()
