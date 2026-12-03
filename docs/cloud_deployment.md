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

## Current deployment and verified checks

The web service is https://atlas-njfk.onrender.com (free Render plan, Singapore).
It uses password authentication, not public access to repository evidence. The access
password is stored only in the owner's ignored `.env.deployment` file; it is never
printed or committed. The controller token is stored in the runtime secret file.
No LLM/provider key is stored on the web service.

The actual created service has automatic deployment disabled. This prevents an unchecked
commit from replacing a working deployment; use `render deploys create SERVICE_ID --commit
VERIFIED_SHA` after CI passes. `render.yaml` is an alternative blueprint that supports
CI-gated automatic deployments if applied later. The deploy helper reuses its saved
service ID to avoid duplicate resources. No paid plan was enabled.

Local web-image health and UI render checks passed. The deployed HTTPS health endpoint
returned 200. CI passed Python 3.11, 3.12 and 3.13, plus Linux live Docker integration
tests, on the cloud-feature commit. A real cloud review is validated separately before
the deployment handoff. The source snapshot keeps credentials and local run artifacts
out of Git and out of the web-image build context.

### End-to-end production validation

- Render deployment `dep-dc8b2vvb9u1s7385h6hg` reached `live` on cloud-feature commit
  `3f585da`; the sign-in page rendered in the hosted browser and HTTPS health returned 200.
- Controller-token workflow dispatch created GitHub Actions job/run `47000088724` for
  the currently allowlisted `Layyzyy/Retro` PR #2 (one ranked risk for this smoke check).
- The runner completed successfully, and the review report `a104b3922a91` finished DONE:
  two sandbox tool calls, 5,559 returned model tokens, 4.60 seconds of review processing.
  Runner provisioning/image build is additional time. No finding was established in this
  bounded check; this is a deployment/integration validation, not an accuracy benchmark.
- The private artifact downloaded through the scoped controller token, passed validation,
  and loaded into the authenticated UI. Its displayed metrics matched the actual report.
  Local Streamlit AppTest validated both the login gate and real result loading.
- The access password and URL are in the owner's local `.env.deployment` (mode 0600,
  Git-ignored). The public repository contains neither password nor API credentials.
  The hosted code repository itself remains private.

## Small output-token quotas

Per-response output caps are separate from the whole-review token budget. Groq compatible
requests now use `max_completion_tokens`, with a 256-token planning cap, 512-token hypothesis
cap and a default 768-token cap for reproduction/fix responses. The known Qwen 3.8 model uses
`reasoning_effort=none` for these compact structured calls. Other models do not receive an
unsupported reasoning parameter. Caps are configurable with ATLAS_LLM_MAX_OUTPUT_TOKENS and
ATLAS_GROQ_MAX_OUTPUT_TOKENS; the smaller applicable cap wins. Small caps can leave complex
cases unverified, rather than allowing responses to exceed account limits.

If Groq reports a request intrinsically too large for an output-per-minute quota, retries
reduce the response cap within the existing attempt budget instead of sleeping and sending
an identical impossible request. Ordinary per-minute rate exhaustion still uses bounded
Retry-After waits. No cap adjustment bypasses provider limits or guarantees unlimited usage.

The job table now labels GitHub's conclusion as "Job result", separately from the loaded
"Review state". New failed/aborted reviews exit the worker nonzero after saving artifacts;
GitHub still uploads them with `if: always()`. Older successful worker jobs may contain FAILED
review reports and remain historical records; start a new review to use the updated worker.
