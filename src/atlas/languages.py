"""Language detection is extensible; unknown UTF-8 text is still reviewable."""

from pathlib import PurePosixPath

EXTENSIONS = {
    ".py": "python",
    ".pyi": "python",
    ".js": "javascript",
    ".mjs": "javascript",
    ".cjs": "javascript",
    ".jsx": "jsx",
    ".ts": "typescript",
    ".mts": "typescript",
    ".cts": "typescript",
    ".tsx": "tsx",
    ".go": "go",
    ".rs": "rust",
    ".java": "java",
    ".c": "c",
    ".h": "c",
    ".cc": "cpp",
    ".cpp": "cpp",
    ".cxx": "cpp",
    ".hpp": "cpp",
    ".rb": "ruby",
    ".php": "php",
    ".sh": "shell",
    ".bash": "shell",
    ".sql": "sql",
    ".prisma": "prisma",
    ".json": "json",
    ".toml": "toml",
    ".yaml": "yaml",
    ".yml": "yaml",
    ".html": "html",
    ".css": "css",
    ".scss": "scss",
    ".vue": "vue",
    ".svelte": "svelte",
    ".cs": "csharp",
    ".fs": "fsharp",
    ".swift": "swift",
    ".kt": "kotlin",
    ".kts": "kotlin",
    ".scala": "scala",
    ".r": "r",
    ".R": "r",
    ".ex": "elixir",
    ".exs": "elixir",
    ".erl": "erlang",
    ".hs": "haskell",
    ".lua": "lua",
    ".pl": "perl",
    ".pm": "perl",
    ".dart": "dart",
    ".zig": "zig",
    ".jl": "julia",
    ".clj": "clojure",
    ".cljs": "clojure",
    ".md": "markdown",
    ".txt": "text",
    ".xml": "xml",
    ".graphql": "graphql",
    ".gql": "graphql",
    ".tf": "terraform",
    ".proto": "protobuf",
    ".sol": "solidity",
    ".v": "verilog",
    ".vhd": "vhdl",
    ".m": "objective-c",
    ".mm": "objective-cpp",
    ".ipynb": "json",
}
RUNTIMES = {
    "python": "python",
    "javascript": "node",
    "typescript": "node",
    "jsx": "node + TypeScript transpiler",
    "tsx": "node + TypeScript transpiler",
    "go": "go",
    "rust": "rustc",
    "java": "java / javac",
    "c": "gcc",
    "cpp": "g++",
    "ruby": "ruby",
    "php": "php",
    "shell": "bash",
    "sql": "sqlite3 (SQLite dialect)",
    "lua": "lua",
    "perl": "perl",
}
SYNTAX_LANGUAGES = {
    "python",
    "javascript",
    "jsx",
    "typescript",
    "tsx",
    "go",
    "rust",
    "java",
    "c",
    "cpp",
    "ruby",
    "php",
    "shell",
    "json",
    "toml",
    "yaml",
    "lua",
    "perl",
    "xml",
}
IGNORED_PARTS = {
    ".git",
    "node_modules",
    "vendor",
    ".venv",
    "venv",
    "__pycache__",
    "dist",
    "build",
    ".next",
    ".nuxt",
    "coverage",
    ".mypy_cache",
    ".pytest_cache",
}
LOCKFILES = {
    "package-lock.json",
    "yarn.lock",
    "pnpm-lock.yaml",
    "uv.lock",
    "Cargo.lock",
    "poetry.lock",
    "composer.lock",
    "Gemfile.lock",
    "go.sum",
}


def language_for(path: str) -> str:
    file = PurePosixPath(path)
    if file.name in {"Dockerfile", "Containerfile"} or file.name.startswith("Dockerfile."):
        return "dockerfile"
    if file.name in {"Makefile", "GNUmakefile"}:
        return "makefile"
    return EXTENSIONS.get(file.suffix, "text")


def excluded_reason(path: str) -> str:
    file = PurePosixPath(path)
    if any(part in IGNORED_PARTS for part in file.parts) or file.name == ".DS_Store":
        return "Generated, vendor or cache file"
    if file.name in LOCKFILES or file.name.endswith(".min.js") or file.suffix == ".map":
        return "Generated lockfile or bundled output; dependency manifest is reviewed instead"
    if (file.name.startswith(".env") and file.name != ".env.example") or file.suffix in {
        ".pem",
        ".key",
    }:
        return "Credential file excluded"
    return ""


def allowed_tools(language: str) -> list[str]:
    if language == "python":
        return ["ruff", "mypy", "bandit", "pytest"]
    return ["source-audit", "syntax"] if language in SYNTAX_LANGUAGES else ["source-audit"]
