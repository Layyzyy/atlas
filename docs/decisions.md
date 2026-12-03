# Decisions

- The existing workspace is the repository root (no extra nested `atlas/` directory).
- Python 3.11 is the development interpreter; supported versions are 3.11–3.13.
- Local repositories require an explicit root allowlist; its default is the current directory.
- GitHub repositories have an empty allowlist by default and must be configured.
- Dry-run is the default; fixes produce a disposable artifact and never push or merge.
- The `fixture` provider will be an explicitly labelled deterministic walkthrough, allowing
  offline setup without pretending a real model was evaluated.
- Reviewed code, including tools which might load plugins, executes only in Docker.
- Offline tests mock the sandbox; live Docker tests are separately opt-in and run in CI.

## Implementation defaults and tradeoffs

- Verification is differential: head failure, base success, then stable head failure in a
  fresh container. At most two generated reproducer attempts are permitted. Invalid model
  JSON has two retries (three calls). Passing-head hypotheses are rejected; unstable,
  import/collection/syntax and base-failing tests remain unverified.
- The fixture provider is an explicitly authored sample-only oracle. Its signatures and test
  recipes are public in `src/atlas/llm/contracts.py`. It is not evidence of genuine model
  reasoning. Real provider adapters enable the multi-step agent loop with tool feedback;
  real-model evaluation was not run because no model key was configured.
- The complete corpus has 20 cases: 16 seeded issues and four clean controls. Baseline
  requests are exactly one call, without retries or verification. Expected labels are used
  only by the evaluator; the fixture's authored recipes intentionally overlap the corpus and
  are disclosed as circular smoke testing. Removed-function scoring accepts the immediately
  preceding unified-diff deletion boundary as a location, since no head function exists.
- Default budgets are six hypotheses, 60 sandbox executions, 60,000 aggregate tokens and
  300 seconds. Provider usage is measured when available; otherwise UTF-8 bytes / 3 is
  an estimate. A 4,096-token completion allowance is reserved before each request. GitHub
  metadata/archive requests and static Git reads are separately time/size bounded rather
  than counted as sandbox executions. Cleanup may outlast the review deadline briefly.
- Docker snapshots are copied from read-only mounts into tmpfs. No target dependencies
  are installed during review. The image includes the four tools, pytest and the standard
  library; dependency-heavy projects need a separately prebuilt trusted image.
- Snapshot limits: 32 MiB total, 3,000 entries, 2 MiB per file; static AST context: 200
  Python files / 200,000 characters, with 200,000 bytes per file. Diff cap: 60,000
  characters. Output cap: 100,000 bytes per stream. Truncation is surfaced.
- Symlink/hardlink/special-file archives are rejected. Checked-in `.env`, `.pem` and `.key`
  files are omitted. Working-tree modifications are not reviewed; explicit Git commits are.
- Tool commands are fixed and accept no model-supplied shell arguments. Ruff/mypy ignore
  project configuration; pytest disables automatic third-party plugin discovery. Explicit
  project pytest configuration and conftest remain untrusted and run only in Docker. The
  generated test is placed outside the repository with trusted pytest arguments.
- Name-based AST callers/tests are an approximation. Binary/non-Python changes and exotic
  quoted Git filenames are not semantically reviewed. Larger contexts may be incomplete.
- GitHub uses REST via HTTPX, immutable commit archives and a current-head check before
  a single COMMENT review. A linked same-repo issue is read from recognized closing text.
  Rate limits return reset hints instead of sleeping indefinitely. Writes are not retried.
- Only VERIFIED findings become inline comments. All statuses remain in the local report;
  UNVERIFIED investigations appear separately in the GitHub summary. Posting an incomplete
  run is refused. Summary size is capped at GitHub-compatible text lengths.
- Fixing supports one replacement Python file for the highest-ranked verified finding.
  Existing tests and all verified reproducers must pass. Patches are reviewable artifacts,
  never applied to the reviewed tree. No remote, push or merge operation exists. Therefore
  an interactive approval cannot accidentally authorize publishing through the tool; the
  human must perform any such action separately.
- The dashboard is a local, read-only Streamlit application. A committed sample is copied
  from actual Docker observations with the temporary repository path sanitized; durations,
  exit codes and outputs remain measured. It does not include credentials/private code.
- `uv.lock` pins development/runtime resolution. Direct sandbox tool versions and its
  Python base version are pinned. Container OS/transitive packages can vary on rebuild;
  record/image-pin a trusted deployment if exact binary reproducibility is required.
- Structured traces log results and concise decisions, not private model chain-of-thought.
  Configured credentials are redacted by exact value; common secret patterns are redacted
  before JSON encoding so source-string quotes cannot corrupt logs. Unknown secrets can
  still require manual removal. Run directories are private to the current OS user.
- The package distribution is `atlas-review`, import name `atlas`, command `atlas`. Corpus
  entry points expect an editable install from a clone; a wheel alone does not bundle the
  top-level benchmark/docs. CI and README use the source repository.

## Multi-language extension

- All changed UTF-8 source/configuration paths can enter investigation, including unknown
  extensions; native execution depends on the trusted image's runtime and dependencies.
- Per-language guards restrict tool choices to Python tools or source-audit / syntax.
  Generic checks are trusted image scripts. Model output never supplies a host command.
- Reproducers remain Python pytest drivers which invoke native code inside Docker. The
  three-execution differential protocol and VERIFIED-only posting policy are unchanged.
- Full diff paths are parsed before truncation. Bounded per-file hunks and source excerpts
  reduce loss of later files. Reports explicitly state skipped paths and partial coverage.
- The expanded image includes Node 22 and TypeScript 5.9.3 plus Debian compilers/runtimes.
  Existing configured image tag is retained and rebuilt locally. No .env credentials or
  allowlists are modified, and no remote writes or PR comments are performed by the upgrade.
- Existing evaluation/sample-run files modified before this task are preserved and not
  included in the extension commit. Multi-language integration tests are separate from
  the existing Python-only fixture benchmark. See multi_language.md for precise limitations.

## Provider rate-limit recovery

- HTTP failures retain a sanitized status, provider code and message. Configured keys and
  common credential patterns are redacted; raw response bodies and failed generations
  are not logged. This makes Groq 429 quota failures distinguishable from authentication,
  invalid-model and JSON-generation errors.
- Each structured request has at most three attempts total, shared by JSON repair and
  rate-limit recovery. HTTP 429 respects numeric Retry-After (or a seconds hint in the
  provider message), adds a small delay margin, and refuses waits above 60 seconds or
  past the remaining review deadline. Daily/oversized quota failures therefore remain
  explicit instead of retrying indefinitely. Other HTTP errors are not retried blindly.
- A rejected 429 request does not add an estimated prompt to the successful token count.
  Provider-side JSON-generation rejection can consume tokens, so it is conservatively
  estimated and marks usage as estimated.
- Investigation prompts use bounded per-file source/diff snippets and compact tool output,
  avoiding duplicate parsed diagnostics. This helps fit low input-token-per-minute limits;
  it does not bypass the provider's quota or imply full PR coverage.
