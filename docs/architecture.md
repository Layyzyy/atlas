# Architecture

ATLAS owns a review goal: find and report reproducible code regressions within a finite budget. Its agents share validated data rather than mutable instructions. A model chooses investigation tools and proposes hypotheses/tests; deterministic policy decides what may execute and whether evidence qualifies.

```mermaid
flowchart TD
    S[START: budgets and JSONL trace] --> C[UNDERSTAND: allowlist, Git objects, diff and AST risk map]
    C --> P{Docker preflight succeeds?}
    P -- no --> A[ABORTED: save partial report]
    P -- yes --> I[INVESTIGATE: model chooses enum tools]
    I --> T[Run ruff / mypy / bandit / pytest in Docker]
    T --> H[Model forms hypotheses from tool observations]
    H --> V[VERIFY: generate a minimal test]
    V --> G{Test syntax and guards pass?}
    G -- no --> R{Fewer than two attempts?}
    G -- yes --> X[Run head in fresh sandbox]
    X --> K{Head result}
    K -- passes --> J[REJECTED]
    K -- wrong failure --> R
    K -- behavioral failure --> B[Run identical test on base]
    B --> Q{Base passes?}
    Q -- no --> R
    Q -- yes --> W[Repeat head in fresh sandbox]
    W --> Z{Same behavioral failure signature?}
    Z -- no --> R
    Z -- yes --> Y[VERIFIED]
    R -- yes: feed error back --> V
    R -- no --> U[UNVERIFIED]
    Y --> D[DECIDE: deduplicate and rank]
    U --> D
    J --> D
    D --> E[REPORT: verified evidence and separate low-confidence summary]
    E --> F{Optional fix?}
    F -- yes --> M[FIX: disposable copy, full suite and reproducers]
    M --> N[Save tested patch artifact]
    N --> O[DONE]
    F -- no --> O
    I -. budget / interruption .-> A
    V -. budget / interruption .-> A
    H -. provider or validation failure .-> L[FAILED: save partial report]
```

## Boundaries and data flow

`PullRequestContext` carries immutable revision SHAs, bounded source/diff context, metadata, linked issue and ranked `RiskItem`s. `ContextAgent` uses static `ast` parsing to identify functions, name-based callers and related test calls. Dynamic imports, monkeypatches and runtime dispatch are not resolved. Symlinks and unsupported archives are rejected instead of followed.

`InvestigatorAgent` asks for an `InvestigationPlan` per risk. The output is validated against an explicit tool-name enum and a per-language allowlist; command arguments are built from trusted constants. Results are cached by tool. Real stdout/stderr and related source/tests become data for the next model call, yielding `Hypothesis` objects. Only hypotheses attached to the current changed source path survive the guard.

`VerifierAgent` requests a `Reproduction`, performs static guard checks and runs it through `Executor`. An execution failure must be a pytest test failure, not collection/import/syntax/infrastructure error. The base run must succeed and a second fresh head container must fail with the same test failure signature. All observations are stored in `VerificationResult`. Models never produce the status field. An assertion may still embody a wrong business requirement, and arbitrary malicious code can try to forge test output; VERIFIED describes this protocol, not a universal truth.

`Orchestrator` owns state transitions, hypothesis/tool/token/time limits, retries, deduplication and termination. Tool invocations are budgeted centrally. Model calls check the remaining token budget before a request and include a 4096-token response reserve; usage is actual when supplied by the provider and otherwise a conservative UTF-8-length estimate. HTTP and tool timeouts are capped by the remaining review deadline. Container cleanup and in-flight metadata reads can add a small amount of time past that deadline.

`Reporter` shows VERIFIED, UNVERIFIED and REJECTED statuses distinctly. The GitHub client requires a DONE report and attaches only VERIFIED comments to valid RIGHT-side diff lines. Unanchorable verified findings retain evidence in the summary. A current-head check precedes the single COMMENT review write; there is still a small unavoidable race between that check and GitHub accepting the request. Posting is opt-in. There is no approval, push or merge endpoint.

`Fixer` can replace one reviewed source file on a disposable copy. It re-runs the suite and verified tests before saving a patch; failed validation saves a rejected patch. It never applies changes to the original checkout. `Streamlit` reads local reports and traces; it has no review execution or posting controls.

## Trust model

The host runs trusted ATLAS, Git object reads, archive validation and AST parsing. Reviewed code and all scanner/test/plugin execution run only in a Docker container. The original snapshot is read-only; execution occurs on a copied tmpfs tree. The container has no network or host credentials, a non-root UID, dropped capabilities, no-new-privileges, read-only root and CPU/RAM/PID/time/output limits. Docker is an isolation mechanism, not a hardened multi-tenant hostile-code service or VM escape defense.

Provider API keys and GitHub tokens remain on the host, and credential values/common patterns are redacted from persisted artifacts before serialization. Model API requests necessarily disclose selected repository content to the chosen provider; use a local Ollama provider or an approved endpoint for private code.

## Trace and recovery

Every state transition, model attempt, sandbox call/result, verification decision, deduplication and fix validation is recorded in JSONL. This is a structured decision log, not hidden model reasoning. Invalid JSON receives its Pydantic error with two retries; invalid reproduction execution receives concrete output with one repair retry (two total attempts). Authentication/rate limits and missing infrastructure fail explicitly. Terminal reports persist partial progress for inspection. GitHub writes are not retried, avoiding accidental duplicate comments.

## Multi-language extension

Source detection now includes all changed UTF-8 text, with extension-labelled risks,
per-file diffs and coverage warnings. The AST caller map remains specific to Python.
Non-Python risks select guarded `source-audit` and applicable `syntax` tools in the
expanded trusted image. Reproduction remains a Python pytest driver which invokes native
compilers/interpreters inside Docker; base/head/repeat evidence decides status exactly as
before. See [multi_language.md](multi_language.md) for runtimes, adapters, dependencies,
format checks and verification limits. A no-op run now states that no review occurred.
