# External tools and libraries

ATLAS uses these projects; their licenses and notices continue to apply. The complete resolved Python dependency versions are in `uv.lock`; the sandbox's scanner/test versions are pinned in its build definition. Standard-library facilities (`ast`, `subprocess`, `tarfile`, `tempfile`, `json`, `csv`, `threading`, etc.) are part of Python and use its license.

| Project | Use | Upstream license/reference |
|---|---|---|
| [Python](https://www.python.org/) | Runtime, AST analysis, process management | PSF license |
| [Typer](https://typer.tiangolo.com/) | CLI | MIT |
| [Rich](https://rich.readthedocs.io/) | CLI tables and patch display | MIT |
| [Pydantic](https://docs.pydantic.dev/) | Validated data and schemas | MIT |
| [pydantic-settings](https://docs.pydantic.dev/latest/concepts/pydantic_settings/) | Environment and `.env` configuration | MIT |
| [HTTPX](https://www.python-httpx.org/) | Provider and GitHub REST clients | BSD-3-Clause |
| [Ruff](https://docs.astral.sh/ruff/) | Formatting, linting, sandbox diagnostics | MIT |
| [mypy](https://mypy.readthedocs.io/) | Host type checks and sandbox diagnostics | MIT |
| [Bandit](https://bandit.readthedocs.io/) | Python security scanning | Apache-2.0 |
| [pytest](https://docs.pytest.org/) | Unit/integration tests and sandbox reproducers | MIT |
| [pytest-timeout](https://github.com/pytest-dev/pytest-timeout) | Development test timeout plugin | MIT |
| [Streamlit](https://docs.streamlit.io/) | Local evidence dashboard | Apache-2.0 |
| [Git](https://git-scm.com/) | Revision objects, diffs and fixture commits | GPL-2.0 |
| [Docker](https://docs.docker.com/) | Container execution boundary | Engine components Apache-2.0; Docker Desktop has separate terms |
| [Official Python image](https://hub.docker.com/_/python) | Sandbox base | Python and bundled OS package licenses; see image notices |
| [uv](https://docs.astral.sh/uv/) | Lockfile and environment management | MIT or Apache-2.0 |
| [Hatchling](https://hatch.pypa.io/) | Python wheel build backend | MIT |
| [GitHub REST](https://docs.github.com/en/rest/pulls/reviews) | PR metadata, archives and COMMENT reviews | GitHub service terms |
| [GitHub Actions](https://docs.github.com/en/actions) | CI | Actions service terms; checkout/setup-python actions MIT |
| [OpenAI API](https://platform.openai.com/docs/) | Optional compatible provider | Provider service terms; no vendor SDK bundled |
| [Anthropic API](https://docs.anthropic.com/) | Optional provider | Provider service terms; no vendor SDK bundled |
| [Ollama](https://github.com/ollama/ollama) | Optional local model API | MIT; model weights have their own licenses |

## Locked Python dependency inventory

This inventory covers every external Python package in `uv.lock` (including direct dependencies). License identifiers come from installed distribution metadata, or the named upstream license for platform-only packages. Multiple versions are conditional lockfile resolutions. Binary distributions can include additional bundled notices, especially NumPy, PyArrow and Pillow; keep those distribution notices when redistributing.

| Distribution | Locked version(s) | License / metadata |
|---|---|---|
| [altair](https://pypi.org/project/altair/) | 6.3.0 | BSD-3-Clause |
| [annotated-doc](https://pypi.org/project/annotated-doc/) | 0.0.7 | MIT |
| [annotated-types](https://pypi.org/project/annotated-types/) | 0.8.0 | MIT |
| [anyio](https://pypi.org/project/anyio/) | 4.16.0 | MIT |
| [attrs](https://pypi.org/project/attrs/) | 26.1.0 | MIT |
| [bandit](https://pypi.org/project/bandit/) | 1.9.2 | See upstream distribution notices |
| [certifi](https://pypi.org/project/certifi/) | 2026.11.20 | Mozilla Public License 2.0 (MPL 2.0) |
| [charset-normalizer](https://pypi.org/project/charset-normalizer/) | 3.5.3 | See upstream distribution notices |
| [click](https://pypi.org/project/click/) | 8.5.1 | BSD-3-Clause |
| [colorama](https://pypi.org/project/colorama/) | 0.4.6 | BSD-3-Clause |
| [h11](https://pypi.org/project/h11/) | 0.16.0 | MIT License |
| [httpcore](https://pypi.org/project/httpcore/) | 1.0.9 | BSD-3-Clause |
| [httpx](https://pypi.org/project/httpx/) | 0.29.0 | BSD-3-Clause |
| [idna](https://pypi.org/project/idna/) | 3.20 | BSD-3-Clause |
| [iniconfig](https://pypi.org/project/iniconfig/) | 2.3.1 | MIT |
| [itsdangerous](https://pypi.org/project/itsdangerous/) | 2.2.0 | BSD-3-Clause |
| [jinja2](https://pypi.org/project/jinja2/) | 3.1.6 | BSD-3-Clause |
| [jsonschema](https://pypi.org/project/jsonschema/) | 4.26.0 | MIT |
| [jsonschema-specifications](https://pypi.org/project/jsonschema-specifications/) | 2025.9.1 | MIT |
| [librt](https://pypi.org/project/librt/) | 0.17.0 | MIT |
| [markdown-it-py](https://pypi.org/project/markdown-it-py/) | 4.3.0 | MIT |
| [markupsafe](https://pypi.org/project/markupsafe/) | 3.0.4 | BSD-3-Clause |
| [mdurl](https://pypi.org/project/mdurl/) | 0.1.2 | MIT |
| [mypy](https://pypi.org/project/mypy/) | 1.19.0 | MIT License |
| [mypy-extensions](https://pypi.org/project/mypy-extensions/) | 1.2.0 | MIT |
| [narwhals](https://pypi.org/project/narwhals/) | 2.30.0 | MIT |
| [numpy](https://pypi.org/project/numpy/) | 2.4.6, 2.5.5 | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 |
| [packaging](https://pypi.org/project/packaging/) | 26.4 | Apache-2.0 OR BSD-2-Clause |
| [pandas](https://pypi.org/project/pandas/) | 3.1.2 | BSD-3-Clause |
| [pathspec](https://pypi.org/project/pathspec/) | 1.1.1 | MPL-2.0 |
| [pillow](https://pypi.org/project/pillow/) | 13.0.0 | MIT-CMU |
| [pluggy](https://pypi.org/project/pluggy/) | 1.7.0 | MIT License |
| [protobuf](https://pypi.org/project/protobuf/) | 7.36.2 | BSD-3-Clause |
| [pyarrow](https://pypi.org/project/pyarrow/) | 26.0.1 | Apache-2.0 |
| [pydantic](https://pypi.org/project/pydantic/) | 2.14.4 | MIT |
| [pydantic-core](https://pypi.org/project/pydantic-core/) | 2.50.5 | MIT |
| [pydantic-settings](https://pypi.org/project/pydantic-settings/) | 2.16.3 | MIT |
| [pydeck](https://pypi.org/project/pydeck/) | 0.9.3 | Apache-2.0 |
| [pygments](https://pypi.org/project/pygments/) | 2.21.0 | BSD-2-Clause |
| [pytest](https://pypi.org/project/pytest/) | 9.0.1 | MIT |
| [pytest-timeout](https://pypi.org/project/pytest-timeout/) | 2.4.0 | DFSG approved / MIT License |
| [python-dateutil](https://pypi.org/project/python-dateutil/) | 4.0.0 | BSD-3-Clause |
| [python-dotenv](https://pypi.org/project/python-dotenv/) | 1.2.4 | See upstream distribution notices |
| [python-multipart](https://pypi.org/project/python-multipart/) | 0.0.34 | Apache-2.0 |
| [pyyaml](https://pypi.org/project/pyyaml/) | 6.0.4 | MIT License |
| [referencing](https://pypi.org/project/referencing/) | 0.37.0 | MIT |
| [requests](https://pypi.org/project/requests/) | 2.34.2 | Apache Software License |
| [rich](https://pypi.org/project/rich/) | 14.3.4 | MIT License |
| [rpds-py](https://pypi.org/project/rpds-py/) | 2026.9.1 | MIT |
| [ruff](https://pypi.org/project/ruff/) | 0.14.8 | MIT |
| [shellingham](https://pypi.org/project/shellingham/) | 1.5.4 | ISC |
| [starlette](https://pypi.org/project/starlette/) | 1.10.0 | BSD-3-Clause |
| [stevedore](https://pypi.org/project/stevedore/) | 5.10.0 | Apache-2.0 |
| [streamlit](https://pypi.org/project/streamlit/) | 1.68.0 | Apache-2.0 |
| [typer](https://pypi.org/project/typer/) | 0.29.3 | MIT |
| [typing-extensions](https://pypi.org/project/typing-extensions/) | 4.16.0 | PSF-2.0 |
| [typing-inspection](https://pypi.org/project/typing-inspection/) | 0.4.5 | MIT |
| [tzdata](https://pypi.org/project/tzdata/) | 2026.6 | See upstream distribution notices |
| [urllib3](https://pypi.org/project/urllib3/) | 2.8.0 | MIT |
| [uvicorn](https://pypi.org/project/uvicorn/) | 0.55.0 | BSD-3-Clause |
| [watchdog](https://pypi.org/project/watchdog/) | 7.1.1 | Apache-2.0 |
| [websockets](https://pypi.org/project/websockets/) | 17.4 | BSD-3-Clause |

ATLAS itself is MIT licensed. `uv.lock` records package hashes and download origins. Consult upstream notices before redistributing; this inventory is attribution and does not replace those notices.

## Additional sandbox runtimes

The multi-language image also uses [Node.js](https://nodejs.org/) (MIT plus bundled notices),
[TypeScript](https://github.com/microsoft/TypeScript) (Apache-2.0), [GCC](https://gcc.gnu.org/)
(GPL with applicable runtime exceptions), [Go](https://go.dev/) (BSD-3-Clause),
[Rust/rustfmt](https://www.rust-lang.org/) (MIT or Apache-2.0),
[OpenJDK](https://openjdk.org/) (GPL-2.0 with Classpath Exception),
[Ruby](https://www.ruby-lang.org/) (Ruby license or BSD-2-Clause),
[PHP](https://www.php.net/) (PHP License), [Bash](https://www.gnu.org/software/bash/) (GPL-3.0),
[Lua](https://www.lua.org/) (MIT), [Perl](https://www.perl.org/) (Artistic or GPL), and
[SQLite](https://sqlite.org/) (public domain). Debian packages and libraries retain their
notices under `/usr/share/doc` in the image. No vendored runtime source is committed.

## University artifact packaging

[ReportLab](https://www.reportlab.com/) (BSD license) generates the three-page PDF, and
[pypdf](https://pypdf.readthedocs.io/) (BSD-3-Clause) validates page count. These are
packaging-only dependencies, pinned separately in `submission/requirements.txt`; they
are not needed to execute ATLAS reviews. Python's standard-library zipfile/hashlib
create and verify the source archive and manifest.
