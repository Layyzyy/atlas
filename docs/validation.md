# Local validation

The implementation was checked locally on Python 3.11.14 with a running Docker Engine.
The following are observed outcomes, not planned checks:

| Check | Result |
|---|---|
| `ruff check .` | Passed |
| `ruff format --check .` | Passed |
| `mypy` (strict, all package source) | Passed |
| `pytest` without live Docker opt-in | 55 passed, 3 live tests skipped |
| `ATLAS_TEST_DOCKER=1 pytest` | 58 passed, including network/user/mount isolation, timeout cleanup and differential end-to-end review |
| Workflow YAML parsing / required job structure | Passed locally; GitHub CI has not been dispatched |
| `atlas benchmark --baseline` | Both pipelines completed all 20 cases; measured outputs are in evaluation.md/CSV |
| Fixture `review-local --fix` | VERIFIED finding, validated patch artifact, original working tree unchanged |
| Streamlit AppTest | No exceptions; measured sample displays 1 verified finding and its executions |
| Live dashboard HTTP health | HTTP 200 on local port 8502 (8501 was already occupied) |
| Local Markdown links | Checked |

## Fresh-source setup

The committed source was exported to a new temporary directory (without adding any Git
remote). Using only the README's setup sequence, validation ran:

1. `uv sync --frozen --extra dev --python 3.11`
2. Copy `.env.example` to `.env`.
3. `docker build -f Dockerfile.sandbox -t atlas-sandbox:0.1 .`
4. `python benchmark/prepare_sample.py`
5. `atlas review-local runs/sample-repo --base atlas-base --head HEAD`
6. `pytest -q`

The review finished DONE with a VERIFIED inclusive-range regression, seven sandbox
executions, and the expected base/head differential evidence. The fresh environment's
offline suite reported 55 passed and three opt-in Docker tests skipped. The temporary
directory was removed after validation. An initial three-minute dependency-install
validation window expired during downloads; the subsequent run with a longer window
completed successfully. No implementation failure was observed in that setup check.

## Publishing state

The repository remains on `main`. No remote was added and no push or merge was performed.
The [secret scan](security_scan.md) covers tracked/pending files and historical blobs;
gitleaks was unavailable on this machine. A read-only final scan can be repeated with:

```bash
python scripts/secret_scan.py --check
```

No real-model request or live GitHub write was performed. The committed benchmark uses
the explicitly labelled deterministic fixture provider. See [evaluation.md](evaluation.md)
for measured results and interpretation limits.
