# ATLAS

**A reviewer that only comments on things it has proven — with bounded, recorded execution evidence.**

ATLAS investigates source changes across languages, selects tools, forms hypotheses, generates reproducing tests, and checks them in Docker. A finding becomes **VERIFIED** only when the same test passes on the base revision and fails on the head twice in fresh containers. Model text cannot assign that status.

This is an Agentic AI course project. Its state machine, tool decisions, observations, bounded repair attempts and evidence are inspectable. Experimental verification is narrower than a mathematical proof: an incorrect test can encode an incorrect requirement. See [limitations](docs/ethics_and_limitations.md).

## Prerequisites

- Python **3.11–3.13** (3.11 recommended), Git, and a running Docker Engine or Docker Desktop.
- [uv](https://docs.astral.sh/uv/getting-started/installation/) for the locked setup below. Alternatively, use `python -m venv .venv` and `python -m pip install -e '.[dev]'`; this alternative resolves current compatible dependencies instead of the lock.
- Internet access for dependency installation and the initial sandbox build. Offline tests and the fixture review need no model key. Reviewed code never receives network access.
- Several GB free space for the Python environment and multi-language sandbox image. Each container is limited to 1 CPU, 512 MiB RAM and 384 MiB combined tmpfs space (within the same RAM limit).

## Setup and first verified review

From the repository root, in a clean clone:

```bash
uv sync --frozen --extra dev --python 3.11
source .venv/bin/activate
cp .env.example .env
docker build -f Dockerfile.sandbox -t atlas-sandbox:0.1 .
python benchmark/prepare_sample.py
atlas review-local runs/sample-repo --base atlas-base --head HEAD
```

`prepare_sample.py` creates two commits in an ignored, disposable sample repository. It refuses to overwrite a non-empty directory. The default case removes the inclusive endpoint from `inclusive_range`. To repeat setup, choose a new output directory, for example `--output runs/sample-second`.

Sample output (run ID, timing and token estimates vary):

```text
ATLAS <run_id> — DONE
VERIFIED  ledger.py:7  Inclusive range drops its endpoint
FIXTURE provider: deterministic fixtures, no real model.
Evidence: runs/<run_id>/report.md
```

The recorded input is:

```python
import ledger

def test_atlas_contract():
    assert ledger.inclusive_range(0) == [0]
```

Head returns `[]`, yielding `AssertionError`; base returns `[0]`. The evidence includes all three executions, exit codes, output, command and generated input. A [measured sample report](examples/sample-run/report.md) and its [JSONL trace](examples/sample-run/trace.jsonl) are committed for the dashboard.

The default `fixture` provider is a **curated fixture oracle for this sample**, not an LLM or a general-purpose reviewer. It recognizes authored defect signatures and supplies authored tests. Select a real provider to review other repositories. Fixture benchmark scores are pipeline smoke measurements, never model-quality claims.

The published sample snapshot is [Layyzyy/atlas-sample](https://github.com/Layyzyy/atlas-sample), with initial commit `commit 1`. It contains the intentionally faulty endpoint implementation. To use `atlas review`, open a pull request with a meaningful change and include that repository in `ATLAS_ALLOWED_REPOS`; the initial commit alone is not a pull request.

## Language coverage

ATLAS investigates UTF-8 source/configuration files across languages. Native sandbox runtimes
include Python, JavaScript/TypeScript, C/C++, Go, Rust, Java, Ruby, PHP, Bash, Lua, Perl and
SQLite. Other languages use generic text investigation; native verification requires the
right runtime and dependencies in a trusted custom image. TypeScript checks include TSX/JSX
syntax transpilation. Prisma and non-SQLite SQL receive source investigation, not a claim
that their database/runtime was executed. Run `atlas languages` for the runtime table.

Rebuild `Dockerfile.sandbox` after upgrading from the Python-only image. See
[multi-language usage and limits](docs/multi_language.md). Reports now show language coverage,
skipped files and budget/truncation warnings. Empty coverage is explicitly reported.

## Commands

```bash
atlas review-local PATH --base BASE_REF --head HEAD_REF
atlas review owner/repo 123                      # dry-run; no GitHub writes
atlas review owner/repo 123 --post               # explicitly send a COMMENT review
atlas review-local PATH --base BASE --head HEAD --fix
atlas review owner/repo 123 --max-hypotheses 4 --model MODEL
atlas benchmark --baseline                      # all 20 cases, both pipelines
atlas trace RUN_ID
atlas dashboard                                 # http://127.0.0.1:8501
```

Review commands exit nonzero on aborted/failed runs. A completed review with findings exits zero; ATLAS is a reviewer rather than a CI quality gate. `--dry-run` is explicit but also the default. `--fix` proposes a repair to the highest-ranked verified source finding on a disposable copy, checks the existing pytest suite for Python (syntax/inventory for other languages) and all verified reproducers, and prints `fix.patch` or `fix-rejected.patch`. It never changes the reviewed working tree. No push or merge operation is implemented; applying or publishing a patch is a separate human action.

## Configuration

Copy `.env.example` to `.env`; never commit `.env`. Environment variables override it. Lists are JSON arrays.

| Variable | Default | Purpose |
|---|---|---|
| `ATLAS_LLM_PROVIDER` | `fixture` | `fixture`, `openai` (also compatible endpoints), `anthropic`, `ollama` |
| `ATLAS_MODEL` | `gpt-4o-mini` | Provider model name; choose an available model in your account |
| `ATLAS_LLM_API_KEY` | empty | Required for OpenAI/Anthropic; never sent into the container |
| `ATLAS_LLM_BASE_URL` | `https://api.openai.com/v1` | API root, excluding `/chat/completions` |
| `ATLAS_GITHUB_TOKEN` | empty | Required to post and to read private PRs |
| `ATLAS_ALLOWED_REPOS` | `[]` | Explicit GitHub repository allowlist, e.g. `["your-name/your-repo"]` |
| `ATLAS_ALLOWED_LOCAL_ROOTS` | current directory | Allowed local repository roots, e.g. `["/absolute/projects"]` |
| `ATLAS_SANDBOX_IMAGE` | `atlas-sandbox:0.1` | Prebuilt, trusted sandbox image |
| `ATLAS_RUNS_DIR` | `runs` | Local run artifacts; Git-ignored by default |
| `ATLAS_MAX_HYPOTHESES` | `6` | Maximum hypotheses, range 1–30 |
| `ATLAS_MAX_TOOL_CALLS` | `60` | Maximum sandbox executions, including verification and fixing |
| `ATLAS_MAX_TOKENS` | `60000` | Aggregate token budget; conservative estimates when usage is absent |
| `ATLAS_MAX_SECONDS` | `300` | Review wall-clock deadline; cleanup may add a few seconds |
| `ATLAS_TOOL_TIMEOUT` | `25` | Per-container timeout, at most 120 seconds |
| `ATLAS_LLM_TIMEOUT` | `45` | Per-request timeout, at most 120 seconds |
| `ATLAS_MAX_DIFF_CHARS` | `60000` | Diff truncation threshold; flagged in the report |
| `ATLAS_MAX_FILE_BYTES` | `200000` | Static per-file AST context cap |

Provider examples (set the key privately in `.env`):

```dotenv
# OpenAI-compatible
ATLAS_LLM_PROVIDER=openai
ATLAS_LLM_BASE_URL=https://api.openai.com/v1
ATLAS_MODEL=gpt-4o-mini

# Anthropic: use an available model name from your account
# ATLAS_LLM_PROVIDER=anthropic
# ATLAS_LLM_BASE_URL=https://api.anthropic.com/v1
# ATLAS_MODEL=YOUR_ANTHROPIC_MODEL

# Local Ollama: install/pull a model separately
# ATLAS_LLM_PROVIDER=ollama
# ATLAS_LLM_BASE_URL=http://localhost:11434
# ATLAS_MODEL=YOUR_LOCAL_MODEL
```

Every provider receives a JSON schema and returns JSON validated by Pydantic. Invalid structured output receives the validation error with at most two retries. Network/provider failures fail clearly instead of silently switching providers. Repo text and tool output stay in the untrusted data portion of the prompt. Deterministic guards enforce permissions regardless of the model's response.

For GitHub, configure an allowlisted repository and a fine-grained token with repository read access and pull-request write access if posting. ATLAS fetches metadata, the diff, both commit archives, and a same-repository issue referenced with `fixes #N`/`closes #N`/`resolves #N`. It posts only VERIFIED inline findings and puts incomplete investigations in the summary's low-confidence section. It checks the current head SHA immediately before posting, and never automatically retries a write. GitHub network operations require internet on the host; PR code remains offline in Docker.

## Verification, isolation and recovery

- State machine: `START → UNDERSTAND → INVESTIGATE → VERIFY → DECIDE → REPORT → [FIX] → DONE`, with `FAILED` and `ABORTED` terminal states.
- The investigator selects from `ruff`, `mypy`, `bandit`, and `pytest`; outputs from real execution inform subsequent hypotheses. Repeated tool selections are cached per run.
- The verifier permits at most two reproduction attempts. Syntax, collection/import, infrastructure and unstable failures cannot become VERIFIED. A passing head test rejects the hypothesis; a test failing on base cannot establish a new regression.
- Docker uses `--network none`, a read-only repository mount and root filesystem, tmpfs work space, non-root UID 10001, dropped capabilities, no-new-privileges, PID/CPU/RAM limits, capped output and timeouts. A unique container name enables cleanup even if the Docker CLI times out.
- All linters/scanners/compilers/interpreters/tests run inside Docker because even tools can load repository configuration or plugins. No reviewed code runs on the host. Git object reads and AST parsing are static host operations; hooks, external diffs, textconv and fsmonitor are disabled for reads.
- Docker unavailability aborts the run. There is no host execution fallback. The image is built explicitly before review; ATLAS does not install untrusted repository dependencies.
- Archives reject traversal, links and special files; snapshots are capped at 32 MiB, 3,000 entries and 2 MiB per file. `.env`, `.pem` and `.key` files are omitted. Static context is limited to 200 source files / 200,000 total characters; large/incomplete context is labelled.
- Run directories contain `trace.jsonl`, `report.json`, `report.md`, optional `github-review.json` and fix artifacts. JSON events record decisions and execution evidence, not private model chain-of-thought. Configured credentials and common secret patterns are redacted before JSON encoding. Arbitrary unknown secrets cannot be perfectly detected; inspect artifacts before sharing them.

## Tests and evaluation

```bash
ruff check .
ruff format --check .
mypy
pytest                                    # deterministic/offline; live Docker tests skip
ATLAS_TEST_DOCKER=1 pytest                 # includes real isolation, timeout and E2E execution
atlas benchmark --baseline
```

Offline tests cover agents, transition guards, deduplication, budgets, retry feedback, empty/large/non-Python/binary diffs, absent tests, invalid output, timeouts, missing tools, unavailable Docker, flaky/wrong failures, GitHub authentication/rate limits and injection attempts. CI checks Python 3.11, 3.12 and 3.13 and runs a separate live Docker job. It needs no model key.

The benchmark contains **16 independent seeded defects and four clean controls**. Each case has a mutation description, expected finding and actual diff. The driver creates separate repositories, runs both pipelines with the same provider/model, then writes [measured Markdown](docs/evaluation.md), [per-case CSV](docs/evaluation.csv) and [aggregate JSON](docs/evaluation-summary.json). It never posts to GitHub. Add `--limit N` for a labelled subset run; outputs are overwritten, so preserve previous CSVs if needed.

**No real model was evaluated in the committed Python fixture benchmark results.** The measured fixture oracle knows the corpus. Its numbers establish that the execution/scoring pipeline works, not that the agent generalizes or beats a baseline. Real-model evaluation remains an explicit next experiment requiring a configured provider. See the report for formulas, matching rules, token estimates and limitations.

## Project map

```text
src/atlas/       CLI, models, config, state machine and traces
  agents/        context, investigator, verifier, fixer
  llm/           provider adapters, FakeLLM and explicit fixture recipes
  github/        guarded REST reads and COMMENT reviews
  tools/         fixed commands and diagnostic parsers
  sandbox/       Docker execution boundary
  reporting/     Rich and Markdown evidence reports
  dashboard/     read-only Streamlit run browser
benchmark/       sample repository, 20 diff cases and entry scripts
tests/           unit, integration and failure suites
examples/        measured, sanitized sample run
docs/            architecture, decisions, evaluation and limitations
```

Read [architecture](docs/architecture.md), [decisions](docs/decisions.md), [ethics and limitations](docs/ethics_and_limitations.md), and [dependency attribution](docs/attribution.md).

## Troubleshooting

- **Sandbox unavailable:** start Docker and build the exact image name above. Docker Desktop must allow access to the workspace and OS temporary directory.
- **Repository denied:** configure the appropriate allowlist. Local checks resolve symlinks before checking roots. Defaults intentionally deny all GitHub repositories.
- **No fixture findings on a different repo:** select a real provider. The fixture only recognizes the shipped sample contracts.
- **Missing imports/tools:** the sandbox is fixed and offline. Prebuild a trusted custom image with the target's dependencies, then set `ATLAS_SANDBOX_IMAGE`. ATLAS never falls back to host tests or pip-installs a PR's package.
- **Token/time budget exhausted:** increase the relevant explicit limit or review a smaller diff. Truncation and budgets can cause missed findings.
- **GitHub 401/403/429:** check token access or wait for the displayed reset hint. No write retries occur automatically.

## Publishing

The repository is prepared on `main` with incremental commits. **No remote is created and nothing is pushed.** After reviewing the [secret scan](docs/security_scan.md), confirm publishing and then run:

```bash
gh repo create atlas --public --source=. --remote=origin --push
```

Or, after creating an empty GitHub repository yourself:

```bash
git remote add origin https://github.com/YOUR_USERNAME/atlas.git
git push -u origin main
```

MIT licensed. External libraries and tools retain their own licenses; see [attribution](docs/attribution.md).

### Groq rate limits

If Groq returns HTTP 429, ATLAS now shows the provider's quota reason and waits for a
short Retry-After hint, with at most two retries per structured request. Waits remain
bounded by the review deadline; long quota resets require retrying later. For low-quota
accounts, reduce the number of ranked risks, or allow more wall time without raising
provider limits:

```bash
atlas review owner/repo 123 --max-hypotheses 2
ATLAS_MAX_SECONDS=600 atlas review owner/repo 123
```

The first command reviews fewer risk items; the second permits longer bounded waits.
Neither guarantees complete coverage or increases your Groq quota. HTTP 401/403, invalid
models, quota exhaustion and malformed provider output now have distinct error details.

## Hosted browser reviews

The optional cloud mode adds authenticated review submission, durable job status and
result loading to the dashboard. Reviews execute on GitHub Actions runners with the same
Docker sandbox; the web service never runs PR code or mounts a Docker socket. Results are
private artifacts retained for 14 days and can be reloaded after web-service restarts.
See [deployment architecture, setup and recovery](docs/cloud_deployment.md).

`Dockerfile` builds the web app; `Dockerfile.sandbox` builds the isolated review runtime.
The validated `render.yaml` uses the free plan, which may sleep on inactivity. Always-on
hosting needs an approved paid plan; no deployment can honestly guarantee zero downtime.
