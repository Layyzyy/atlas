# Full browser deployment

## Architecture

The production web app is an authenticated Streamlit service. Starting a review dispatches
`.github/workflows/cloud-review.yml` in the private ATLAS repository. A GitHub-hosted Linux
runner builds/loads the trusted sandbox image and runs the existing orchestrator. Every
PR test/compiler/interpreter still executes only through the restricted Docker sandbox.
No Docker socket is exposed to the web service and no PR code is run on its host.

```mermaid
flowchart LR
  A[Authenticated browser] --> B[Render Streamlit web service]
  B -->|allowlisted target, bounded inputs| C[Private GitHub Actions job]
  C --> D[Docker sandbox: no network, non-root, limits]
  D --> C
  C --> E[Private evidence artifacts: 14 days]
  B -->|poll status and fetch validated artifact| E
  B --> A
```

The Groq/model key and PR-read token are Actions secrets, not web-service environment
variables. The web service holds only an Actions-scoped controller token for ATLAS and
an access-password hash. Use a fine-grained token limited to the ATLAS control repository:
Actions read/write, Contents read-only. Never put this token in frontend JavaScript,
source control, a Docker build argument or a shared screenshot.

## Reliability and limits

- Review execution/job status persists outside the web process. Browser disconnects,
  container restarts and free-host idling do not terminate an already dispatched job.
- Job status refreshes every 15 seconds while open; the last 30 jobs are listed. GitHub
  artifacts retain evidence for 14 days. The web cache is disposable and can be restored
  by loading evidence again. Keep longer-term backups from GitHub if required.
- One active review is accepted at a time, with a 60-second duplicate-submit window.
  The workflow also serializes cloud jobs. Administrators should not bypass the UI to
  flood manual dispatches; GitHub concurrency supports only a limited pending queue.
- Worker jobs have a 25-minute infrastructure timeout. Reviews have a 900-second budget,
  120,000 aggregate tokens and the existing sandbox/time/retry controls. Browser risk
  selection is limited to 1-10; these are bounded reviews, not full-repository guarantees.
- Groq/GitHub errors remain visible with bounded retries; authentication, provider quota,
  infrastructure failure and partial review are distinct. No empty result is labelled
  proof of clean code. Runner success means an artifact was created; inspect review state.
- The web container runs non-root with a health check at `/_stcore/health`. Render uses
  that endpoint for rollout/restart decisions. Local Compose/Docker health status alone
  is not a guarantee of an automatic restart for every application hang.
- Free Render services can sleep after inactivity and take time to start. GitHub Actions
  minutes/storage and model-provider quotas apply. Free hosting cannot provide a zero-
  downtime promise. An always-on paid web instance reduces cold starts but does not
  eliminate outages; do not upgrade/create paid resources without the owner's agreement.

## Configuration

Local CLI use is unchanged (`ATLAS_CLOUD_ENABLED=false`). Production configuration is a
Render secret file `/etc/secrets/atlas.env`, selected by `ATLAS_CONFIG_FILE`. It includes:

```dotenv
ATLAS_CLOUD_ENABLED=true
ATLAS_CLOUD_REPOSITORY=YOUR_OWNER/atlas
ATLAS_CLOUD_CONTROL_TOKEN=YOUR_ACTIONS_SCOPED_TOKEN
ATLAS_CLOUD_PASSWORD_HASH=SHA256_OF_A_GENERATED_HIGH_ENTROPY_PASSWORD
ATLAS_ALLOWED_REPOS=["YOUR_OWNER/YOUR_TARGET"]
ATLAS_RUNS_DIR=/tmp/atlas-runs
```

Generate a strong random access password; the deployed service stores only its SHA-256
hash. Do not use a short human password with a fast hash. Login attempts are limited.
Share the password only with authorized team/university reviewers because artifacts can
contain repository source. Logout and connection loss require sign-in again.

Worker credentials/configuration can be set without exposing values in shell arguments:

```bash
python scripts/configure_cloud_worker.py --repository YOUR_OWNER/atlas
```

This reads the local review configuration and sends secrets to GitHub over stdin through
`gh`; it does not print values. It sets ATLAS_LLM_API_KEY, ATLAS_REVIEW_GITHUB_TOKEN and
ATLAS_ALLOWED_REPOS as secrets, and provider/base-URL/model as repository variables.
The workflow dispatch target is always trusted `main`; request strings are passed as
environment variables to validated Python, not interpolated into shell source.

## Container and deployment

`Dockerfile` is the lightweight web image. `Dockerfile.sandbox` remains the multi-language
execution image. `Dockerfile.dockerignore` permits only required trusted source/example
assets into the web build; `.env`, runs, student submission data and credentials stay out.
The web image uses frozen `uv.lock` dependencies and does not need access to a Docker daemon.
`render.yaml` is a validated free-plan blueprint with the health check and CI-gated deploys.
The secret file must be configured separately before enabling the cloud UI.

## Recovery

Check the UI's job table and GitHub workflow logs for an interrupted review. If the web
service restarts, sign in and reload the job's artifact. A failed/cancelled job may not
have an artifact; inspect its logs and rerun explicitly. POST dispatches are never
blindly retried after a connection error; refresh status first to avoid duplicate spend.
If evidence expires, re-run the review against the intended PR revision. A PR can change
between separate runs; the report records the actual immutable base/head SHAs.

CI checks Python 3.11-3.13, with mypy targeting the installed interpreter's dependency
stubs. Readable staging copies preserve non-root Docker access on Linux even when source
directories have mode 0700; original host permissions are not modified.
