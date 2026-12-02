# Decisions

- The existing workspace is the repository root (no extra nested `atlas/` directory).
- Python 3.11 is the development interpreter; supported versions are 3.11–3.13.
- Local repositories require an explicit root allowlist; its default is the current directory.
- GitHub repositories have an empty allowlist by default and must be configured.
- Dry-run is the default; fixes produce a disposable artifact and never push or merge.
- The `demo` provider will be an explicitly labelled deterministic demonstration, allowing
  offline setup without pretending a real model was evaluated.
- Reviewed code, including tools which might load plugins, executes only in Docker.
- Offline tests mock the sandbox; live Docker tests are separately opt-in and run in CI.
