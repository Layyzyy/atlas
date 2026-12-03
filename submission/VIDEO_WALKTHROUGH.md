# Walkthrough video: recording sequence

Record one end-to-end screen walkthrough and save the actual video as `Walkthrough_Video.mp4`.
The ZIP builder copies a supplied recording; it does not create or substitute a fake video.
Suggested duration: 10-12 minutes. Use the Terminal and dashboard; do not show `.env`, keys,
account tokens, private repository data or provider error messages containing account IDs.

## 1. Introduce the problem (30 seconds)

Say: "ATLAS is a verification-first code review prototype. It investigates changes,
uses guarded tools, and attempts to reproduce issues in isolated Docker containers."

```bash
cd /Users/layyzy/ATLAS_MAIN
source .venv/bin/activate
atlas --help
```

## 2. Build and explain our Docker sandbox (1-2 minutes)

Start Docker Desktop before recording. We built a sandbox using Docker; we did not build Docker itself.

```bash
cat Dockerfile.sandbox
docker build -f Dockerfile.sandbox -t atlas-sandbox:0.1 .
docker image ls atlas-sandbox
atlas languages
```

Show runtimes, tools and the non-root user. Open `src/atlas/sandbox/runner.py` and point
out network isolation, read-only mounts, CPU/RAM/PID/output/time limits and cleanup.
Cached build steps are normal. Speed up initial package downloads in the recording.

## 3. Create the input and inspect the bug (1 minute)

Choose a fresh output directory. The script refuses to overwrite an existing fixture.

```bash
python benchmark/prepare_sample.py --output runs/university-fixture
git -C runs/university-fixture log --oneline -2
git -C runs/university-fixture diff atlas-base HEAD -- ledger.py
```

Explain: changing `range(stop + 1)` to `range(stop)` breaks the inclusive endpoint contract.
For input zero, the expected list is `[0]`, but the changed code returns `[]`.

## 4. Reproducible end-to-end verification (1-2 minutes)

```bash
ATLAS_LLM_PROVIDER=fixture atlas review-local runs/university-fixture --base atlas-base --head HEAD
```

Explicitly label this as the deterministic, authored fixture provider, not a real-model
accuracy experiment. Copy the printed run ID and substitute it below:

```bash
cat runs/RUN_ID/report.md
atlas trace RUN_ID
```

Show the test, command, base success and two head failures. Explain that execution
results, not model text, assign VERIFIED. Show source/diff context and JSONL decisions.

## 5. Propose a fix (1 minute)

```bash
ATLAS_LLM_PROVIDER=fixture atlas review-local runs/university-fixture --base atlas-base --head HEAD --fix
git -C runs/university-fixture status --short
```

Show the tested patch and explain that the reviewed working tree is unchanged. No push,
merge or automatic patch application is performed.

## 6. Dashboard (1-2 minutes)

In a second terminal:

```bash
cd /Users/layyzy/ATLAS_MAIN
source .venv/bin/activate
atlas dashboard --port 8504
```

If the port is occupied, choose another. Open the printed URL and select the newly
recorded run. Show Findings & evidence, Agent timeline, Context map and Benchmark tabs.

## 7. Real Groq integration (1-3 minutes, depending on quota)

Keep credentials off screen. This uses the Groq settings already configured in `.env`:

```bash
atlas review-local runs/university-fixture --base atlas-base --head HEAD --max-hypotheses 1
```

Real-model findings are not guaranteed. Show the actual outcome, including UNVERIFIED or
no findings when applicable. Explain bounded retries and provider rate limits. Optionally
show a GitHub dry-run on an allowed PR; do not use `--post` for an unintended public comment.

## 8. Tests, evaluation and limitations (1 minute)

```bash
ruff check .
ruff format --check .
mypy
ATLAS_TEST_DOCKER=1 pytest -q
```

Show `docs/evaluation.md` and `docs/evaluation.csv`. State that the 20-case benchmark uses
16 seeded defects and four clean controls, and authored fixture recipes know the corpus.
These numbers measure the pipeline, not real-model quality or superiority to baseline.
Do not rerun the benchmark just for a screenshot: it overwrites existing result files.

End by acknowledging partial coverage, missing dependencies, approximate cross-file
analysis and future batched full-repository review. No perfect-correctness claim.

## 9. Show submission contents (30 seconds)

Show the three-page PDF, source/configuration/Dockerfile, workflow exports, test/evaluation
artifacts and your team's completed contribution section. Confirm the ZIP has the actual
video and no credentials. Name the final archive `YOUR_TEAM_NAME.zip`.
