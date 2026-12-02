# Multi-language review

ATLAS now investigates changed UTF-8 source and configuration files regardless of extension.
The model receives language-labelled source, a focused per-file diff, and real tool output.
Unknown extensions use generic text investigation, rather than being silently ignored.
This broadens investigation coverage; it does not claim to bundle every compiler or dependency.

## Coverage levels

| Source | Bundled checks and execution |
|---|---|
| Python | Existing AST graph, Ruff, mypy, Bandit, pytest |
| JavaScript | Node 22 syntax check and native Node execution |
| TypeScript, TSX, JSX | TypeScript 5.9.3 syntax transpilation; Node execution, with transpilation when needed |
| C, C++ | GCC / G++ compiler checks and native binaries |
| Go | gofmt parsing and Go compiler/runtime; dependency downloads disabled |
| Rust | rustfmt parser/format diagnostics and rustc |
| Java | javac with annotation processing disabled for syntax/compile investigation, Java runtime |
| Ruby, PHP, Bash, Lua, Perl | Native syntax checks and runtimes |
| JSON, TOML, YAML, XML | Safe format parsing |
| SQL | Source investigation; SQLite execution for SQLite dialect, not PostgreSQL/MySQL |
| Prisma, C#, Swift, Kotlin, Dart, Scala and other text languages | Generic source investigation; native application execution requires a trusted custom image with the appropriate runtime/dependencies |

`atlas languages` prints the bundled runtime coverage. The sandbox's `source-audit` tool
reports the actual installed executables; model choices cannot add new host commands.
A generic text finding still needs a meaningful base-passing, head-failing reproducer to
become VERIFIED. Unsupported execution and missing dependencies do not become findings.

## Upgrade and use

The new Dockerfile adds runtimes. Rebuild once (initial downloads can take several minutes
and the expanded image needs several GB of disk space):

```bash
cd /Users/layyzy/ATLAS_MAIN
source .venv/bin/activate
docker build -f Dockerfile.sandbox -t atlas-sandbox:0.1 .
atlas languages
atlas review iDarkster/TradeWise 2
```

Keep the Groq settings in `.env`. The `openai` adapter still means compatible HTTP format,
with requests sent to the configured Groq base URL. A non-Python review refuses an old
sandbox image without the multi-language capability label and explains how to rebuild.
No changes to API keys, repository permissions or remote configuration are necessary.

The default investigation budget remains six ranked risks. Increase it explicitly when
needed, along with the token/time budget. CLI, Markdown and dashboard show detected
languages, skipped-file reasons, truncation and risk-budget warnings. A no-op review says
that no reviewable text changes were found; a DONE state is not evidence of a clean PR.
The complete changed-file map is parsed before truncating the displayed diff. Changed
code is prioritized over documentation in the bounded source context; long non-Python
sources get labelled excerpts around changed lines. Context is still bounded and may miss
changes. Generated lockfiles, vendor/cache output, binary/non-UTF-8 and credential files
are explicitly excluded where they appear in textual hunks.

## Reproduction protocol

The structured `test_code` remains a Python pytest **driver**, even for other languages.
It calls the native program with `subprocess`, or checks a documented text/format contract.
The generated driver and every compiler/interpreter execute inside the same Docker
boundary, with no network, no credentials, a read-only snapshot and disposable tmpfs.
The driver must pass on base, fail on head, and produce the same head failure signature
again in a fresh container. Python is the orchestration/test-driver language, not a filter
on what source can be reviewed. Missing imports, runtimes and infrastructure are not
proof of a defect; failing on both revisions stays UNVERIFIED.

The container still has one CPU, 512 MiB memory, non-root UID, dropped capabilities,
no-new-privileges, PID/output/time limits and read-only root. `/work` is capped at 128 MiB
and `/tmp` at 256 MiB; both consume the same 512 MiB memory allowance when used. Go
compilation is serial with bounded heap and module/toolchain downloads disabled. Java
heap/class/code-cache defaults are bounded for the container. Runtime and OS packages
are trusted build-time dependencies; no PR package scripts or dependency installation
run on the host or receive network access.

## Boundaries

- Full Node package trees, React, Express, Prisma engines, Maven artifacts, Go modules,
  Cargo crates, databases and external services are not automatically installed. Prebuild
  an approved image with those dependencies when a reproducer needs them. No `npm install`,
  network-enabled test run or host fallback is introduced.
- TypeScript transpilation checks syntax, not full project types. Node's built-in type
  stripping handles erasable TypeScript syntax, not all TS features or JSX. A generated
  driver can invoke the trusted TypeScript API at `/opt/typescript` for transpilation.
- SQL dialects differ. PostgreSQL migrations and Prisma schemas receive investigation but
  cannot be validated against a database that is not present in the sandbox.
- The AST caller/test graph is still Python-specific. Other languages currently use file
  context and model investigation rather than a complete semantic dependency graph.
- Native compiler/formatter output is a lead, never an automatically VERIFIED bug.
- Fix proposals may target the verified source file in any language. Python retains its
  existing-suite check. Other languages check applicable syntax/inventory and replay all
  verified reproducers; they do not imply that a dependency-heavy project's entire test
  suite passed. Patches remain manual artifacts and are never applied, pushed or merged.
- The existing 20-case evaluation is a Python fixture benchmark. It must not be presented
  as measured multi-language model accuracy. New tests cover language detection, coverage
  reporting, native runtime smoke execution and JavaScript/TypeScript differential bugs.

## Validation of this extension

- Ruff, formatting and strict mypy passed. The full suite completed with 79 passing tests
  including live Docker. Offline tests cover detection/guard/report paths without a model
  key; Docker integration tests exercise native execution. The dashboard rendered without
  exceptions, and a read-only credential-pattern/history scan found no matches (gitleaks
  was not installed).
- Seeded JavaScript and TypeScript changes completed the full orchestrator with FakeLLM
  and real Docker tools, passing on base and failing twice on head (VERIFIED).
- A real Groq dry-run on `iDarkster/TradeWise` PR #2 completed as run `c52e6ad4e715`: two
  sandbox calls, 5,259 provider-reported tokens, 7.61 seconds, with no established finding.
  That check intentionally investigated only one of 60 risk items. It detected 49
  TypeScript and four TSX files, plus SQL, Prisma, JSON and CSS. This is a bounded smoke
  review, not a claim that the entire PR was checked or is correct. Nothing was posted.
- Runtime smoke tests compile and execute C, C++, Rust, Java and Go, and execute Ruby,
  PHP, Bash, Lua, Perl and SQLite inside the resource-limited sandbox. The `/work` tmpfs
  explicitly permits execution for compiled binaries; `/tmp` remains noexec, and compiler
  temporary files use `/work/tmp`. Network isolation and read-only mounts are unchanged.
