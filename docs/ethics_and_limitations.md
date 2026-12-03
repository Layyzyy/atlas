# Ethics and limitations

## Meaning of verification

A passing base test and two stable failing head executions fixturenstrate an observed regression relative to a particular test and environment. They do not prove that the test expresses the intended requirement, that the diagnosis is correct, that a suggested patch is complete, or that unrelated behavior is safe. A model can invent an incorrect assertion. Users should inspect every reproducer and its expected behavior before acting.

Arbitrary malicious Python can also tamper with pytest, files and output inside its container. The current protocol validates execution results and uses fresh base/head containers, but it does not provide cryptographic attestation of pytest semantics or resist all output forgery. Never market it as sound formal verification. Docker reduces exposure; kernel/container escapes remain outside the course project's threat model. Do not expose the reviewer as an untrusted public multi-tenant service.

## Privacy and permissions

Allowlist repositories explicitly. The selected LLM provider receives bounded code, diff, PR metadata, linked issue and tool output. Respect repository ownership and organizational data rules before sending private code to a remote model. Local Ollama keeps model requests on the configured local endpoint. The sandbox receives no provider/GitHub credentials or host environment and cannot access the network.

Run artifacts can contain proprietary source, test input and execution output. Known credentials and common patterns are redacted, and runs are Git-ignored, but arbitrary secret detection cannot be guaranteed. Review artifacts before sharing; remove local runs when no longer needed. The hardcoded-credential benchmark case uses the synthetic string `fixture-only-not-a-secret`, never a live credential.

PR text and model responses are untrusted data. Prompt delimiters alone do not provide security: capability enums, fixed commands, path checks, allowlists, sandbox isolation and budgets enforce the execution boundary. Malicious instructions can still waste the bounded review budget or influence a model into poor hypotheses. Failure and truncation are surfaced rather than hidden.

## Coverage and fairness

The AST graph is name-based and incomplete for dynamic Python. Context caps, optional/missing dependencies, no-network execution and the fixed sandbox image can miss defects or make tests unverifiable. The project does not install arbitrary dependencies, resolve every build system, execute every Python version, or handle every Unicode/quoted Git filename. Binary changes are skipped. Text source languages receive investigation, but native execution depends on the bundled runtime/dependencies; see [multi-language coverage](multi_language.md). Existing flaky tests can affect investigation; repeated head testing only reduces, rather than eliminates, flakiness.

The corpus is a small synthetic collection. The default fixture provider is an authored oracle with direct knowledge of its cases. Its precision/recall are not an assessment of real AI quality. No real model was run for the committed evaluation. A credible quality claim needs a held-out corpus, multiple repetitions, blind human adjudication, cost/error analysis and disclosure of provider/model versions.

Comment volume affects maintainers. Only verified findings become inline comments; incomplete investigations are clearly separated. Posting requires `--post`; fixing creates a local artifact. Humans retain responsibility for correctness, authorization and release decisions. No auto-push or auto-merge capability exists.

## Licensing and attribution

ATLAS is MIT licensed. Its tools, libraries, container base and any reviewed repositories keep their own licenses. The benchmark source is original project fixture code, not copied production vulnerabilities. External dependencies are attributed in [attribution.md](attribution.md); locked metadata identifies transitive dependencies. No dependency endorsement or security certification is implied.
