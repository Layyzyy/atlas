"""Trusted, dependency-light multi-language checks. Executed only inside Docker."""

import ast
import json
import re
import shutil
import subprocess
import sys
import tomllib
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

RUNTIMES = [
    "python",
    "node",
    "go",
    "gofmt",
    "rustc",
    "rustfmt",
    "java",
    "javac",
    "gcc",
    "g++",
    "ruby",
    "php",
    "bash",
    "lua",
    "luac",
    "perl",
    "sqlite3",
]
IGNORED = {".git", "node_modules", "vendor", ".venv", "dist", "build", "__pycache__"}


def inventory() -> dict[str, Any]:
    counts: dict[str, int] = {}
    diagnostics: list[dict[str, Any]] = []
    files = [
        p for p in Path(".").rglob("*") if p.is_file() and not any(x in IGNORED for x in p.parts)
    ][:3000]
    for file in files:
        counts[file.suffix or file.name] = counts.get(file.suffix or file.name, 0) + 1
        if file.stat().st_size > 200000 or file.name.startswith(".env"):
            continue
        try:
            text = file.read_text()
        except (UnicodeError, OSError):
            continue
        for number, line in enumerate(text.splitlines(), 1):
            # Leads for investigation, not verified findings. Never echo matched credentials.
            if re.search(
                r"\b(eval|exec)\s*\(|dangerouslySetInnerHTML|\$queryRawUnsafe|\$executeRawUnsafe",
                line,
            ):
                diagnostics.append(
                    {
                        "path": str(file),
                        "line": number,
                        "message": "Dynamic execution/raw input sink; investigate data flow",
                    }
                )
    return {
        "check": "source-audit",
        "extensions": counts,
        "runtimes": {name: bool(shutil.which(name)) for name in RUNTIMES},
        "results": diagnostics[:100],
        "note": "Static leads only. Native dependencies are not installed from the reviewed repository.",
    }


def syntax(path: str) -> dict[str, Any]:
    file = Path(path)
    if file.is_absolute() or ".." in file.parts or file.is_symlink() or not file.is_file():
        return {
            "check": "syntax",
            "unavailable": "Target is deleted or is not a safe regular file",
            "results": [],
        }
    command: list[str] = []
    suffix = file.suffix.lower()
    try:
        if suffix in {".py", ".pyi"}:
            ast.parse(file.read_text())
        elif suffix == ".json":
            json.loads(file.read_text())
        elif suffix == ".toml":
            tomllib.loads(file.read_text())
        elif suffix in {".yaml", ".yml"}:
            import yaml  # type: ignore[import-untyped]

            yaml.safe_load(file.read_text())
        elif suffix == ".xml":
            ET.fromstring(file.read_text())
        elif suffix in {".js", ".mjs", ".cjs"}:
            command = ["node", "--check", str(file)]
        elif suffix in {".ts", ".mts", ".cts", ".tsx", ".jsx"}:
            command = ["node", "/opt/atlas/check_typescript.cjs", str(file)]
        elif suffix in {".sh", ".bash"}:
            command = ["bash", "-n", str(file)]
        elif suffix == ".rb":
            command = ["ruby", "-c", str(file)]
        elif suffix == ".php":
            command = ["php", "-l", str(file)]
        elif suffix == ".go":
            command = ["gofmt", "-e", "-d", str(file)]
        elif suffix == ".rs":
            command = ["rustfmt", "--check", "--edition", "2021", str(file)]
        elif suffix in {".c", ".h"}:
            command = ["gcc", "-fsyntax-only", str(file)]
        elif suffix in {".cc", ".cpp", ".cxx", ".hpp"}:
            command = ["g++", "-fsyntax-only", str(file)]
        elif suffix == ".java":
            Path("/work/atlas-java").mkdir(exist_ok=True)
            command = ["javac", "-proc:none", "-d", "/work/atlas-java", str(file)]
        elif suffix == ".lua":
            command = ["luac", "-p", str(file)]
        elif suffix in {".pl", ".pm"}:
            command = ["perl", "-c", str(file)]
        else:
            return {
                "check": "syntax",
                "unavailable": "No native syntax adapter for this language",
                "results": [],
            }
    except (ValueError, SyntaxError, UnicodeError, ET.ParseError) as exc:
        return {
            "check": "syntax",
            "results": [{"path": path, "message": str(exc)[:2000]}],
            "exit_code": 1,
        }
    if not command:
        return {"check": "syntax", "results": [], "exit_code": 0}
    if not shutil.which(command[0]):
        return {
            "check": "syntax",
            "unavailable": f"Runtime {command[0]} is missing from the trusted image",
            "results": [],
        }
    result = subprocess.run(command, capture_output=True, text=True, timeout=20, check=False)
    return {
        "check": "syntax",
        "command": command,
        "exit_code": result.returncode,
        "stdout": result.stdout[:10000],
        "stderr": result.stderr[:10000],
        "note": "Compiler/parser/formatter diagnostics may include absent dependencies or formatting. They are not verified bugs.",
        "results": [{"path": path, "message": (result.stdout + result.stderr)[:10000]}]
        if result.returncode
        else [],
    }


if __name__ == "__main__":
    try:
        output = inventory() if sys.argv[1] == "inventory" else syntax(sys.argv[-1])
    except (Exception, KeyboardInterrupt) as exc:
        output = {
            "check": "syntax",
            "unavailable": f"Check failed: {type(exc).__name__}",
            "results": [],
        }
    print(json.dumps(output))
    raise SystemExit(int(output.get("exit_code", 0)))
