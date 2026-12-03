"""Build a credential-free university archive; missing video/attestation stays explicit."""

import argparse
import csv
import hashlib
import importlib.metadata
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PDF_PYTHON = Path(
    "/Users/layyzy/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3"
)
KEY_PATTERN = re.compile(
    rb"(?:sk-ant-|sk-|gsk_|gh[pousr]_|github_pat_)[A-Za-z0-9_\-]{20,}|AKIA[A-Z0-9]{16}|-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"
)
SOURCE_ROOTS = {"src", "tests", "benchmark", "docs", "examples", ".github", "scripts", "submission"}
ROOT_FILES = {
    "README.md",
    "LICENSE",
    "pyproject.toml",
    "uv.lock",
    ".env.example",
    ".gitignore",
    ".dockerignore",
    "Dockerfile.sandbox",
    "Dockerfile",
    "Dockerfile.dockerignore",
    "render.yaml",
}


def git(*args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout


def build(args: argparse.Namespace) -> Path:
    from atlas.evaluation import summarize
    from atlas.languages import EXTENSIONS, RUNTIMES
    from atlas.models import RunReport
    from atlas.orchestrator import TRANSITIONS
    from atlas.tools.runner import COMMANDS

    team = json.loads(args.team.read_text())
    name = team.get("team_name", "TeamName")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}", name):
        raise ValueError(
            "Team name must be a safe filename: letters, numbers, underscores or hyphens"
        )
    members = team.get("members", [])
    missing = []
    if (
        name == "TeamName"
        or not members
        or any(not all(m.get(k) for k in ["name", "student_id", "contributions"]) for m in members)
    ):
        missing.append("Actual team name/member IDs/contributions")
    if not team.get("contributions_confirmed", False):
        missing.append("Team confirmation that proposed contributions match actual work")
    video = args.video.resolve(strict=True) if args.video else None
    if video is None:
        missing.append("Actual end-to-end walkthrough video")
    elif not video.is_file() or video.suffix.lower() not in {".mp4", ".mov", ".mkv", ".webm"}:
        raise ValueError("Video must be an existing MP4, MOV, MKV or WebM file")
    if args.require_complete and missing:
        raise ValueError("Submission incomplete: " + "; ".join(missing))
    output = ROOT / "output"
    output.mkdir(exist_ok=True)
    metrics = json.loads((ROOT / "docs/evaluation-summary.json").read_text())
    with (ROOT / "docs/evaluation.csv").open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    if len(rows) != 40:
        raise ValueError("Expected the full paired 20-case benchmark (40 CSV rows)")
    for row in rows:
        row["seeded"] = row["seeded"] == "True"
        for field in ["tp", "fp", "fn", "comments", "verified", "hypotheses", "tokens"]:
            row[field] = int(row[field])
        row["seconds"] = float(row["seconds"])
    derived = summarize(rows)
    for pipeline, values in metrics.items():
        for metric, expected in values.items():
            actual = derived[pipeline][metric]
            if expected is None:
                assert actual is None
            elif actual is None or not math.isclose(float(actual), float(expected), rel_tol=1e-8):
                raise ValueError(f"Benchmark CSV/summary mismatch: {pipeline}/{metric}")
    validation = json.loads((ROOT / "submission/validation.json").read_text())
    live_path = ROOT / "runs/1360e1c37226/report.json"
    live = json.loads(live_path.read_text()) if live_path.exists() else None
    report_data = {
        "team": team,
        "metrics": metrics,
        "tests_passed": validation["tests_passed"],
        "live": {k: live[k] for k in ["run_id", "tool_calls", "tokens", "duration"]}
        if live
        else None,
    }
    data_path = output / "submission/report_data.json"
    data_path.parent.mkdir(exist_ok=True)
    data_path.write_text(json.dumps(report_data, indent=2) + "\n")
    pdf = output / "pdf/ATLAS_Project_Report.pdf"
    pdf_python = args.pdf_python or (
        DEFAULT_PDF_PYTHON if DEFAULT_PDF_PYTHON.exists() else Path(sys.executable)
    )
    subprocess.run(
        [str(pdf_python), str(ROOT / "submission/generate_report.py"), str(data_path), str(pdf)],
        check=True,
    )
    subprocess.run(
        [
            str(pdf_python),
            "-c",
            "from pypdf import PdfReader; import sys; p=PdfReader(sys.argv[1]); assert len(p.pages)==3, f'Expected 3 pages, got {len(p.pages)}'; print('Report: 3 pages')",
            str(pdf),
        ],
        check=True,
    )
    with tempfile.TemporaryDirectory(prefix="atlas-submission-") as directory:
        stage = Path(directory) / name
        source = stage / "source"
        source.mkdir(parents=True)
        paths = set(git("ls-files", "--cached", "--others", "--exclude-standard", "-z").split("\0"))
        copied = []
        for relative in sorted(paths):
            if not relative:
                continue
            rel = Path(relative)
            if rel.parts[0] not in SOURCE_ROOTS and relative not in ROOT_FILES:
                continue
            if any(
                part
                in {".git", ".venv", "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache"}
                for part in rel.parts
            ):
                continue
            if (rel.name.startswith(".env") and rel.name != ".env.example") or rel.suffix in {
                ".pem",
                ".key",
                ".pyc",
            }:
                continue
            original = ROOT / rel
            if not original.is_file() or original.is_symlink():
                continue
            data = original.read_bytes()
            if KEY_PATTERN.search(data):
                raise ValueError(
                    f"Possible credential material in {relative}; packaging stopped (value withheld)"
                )
            target = source / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            copied.append(relative)
        # Personal run folders are excluded. Only the existing sanitized example is included.
        shutil.copyfile(pdf, stage / "Project_Report.pdf")
        shutil.copyfile(pdf.with_suffix(".md"), stage / "Project_Report_Editable.md")
        exports = stage / "workflow_exports"
        exports.mkdir()
        (exports / "atlas_state_machine.json").write_text(
            json.dumps(
                {
                    "format": "atlas-native-state-machine-v1",
                    "not_an_n8n_workflow": True,
                    "transitions": {
                        state.value: sorted(s.value for s in targets)
                        for state, targets in TRANSITIONS.items()
                    },
                    "terminal_states": ["DONE", "FAILED", "ABORTED"],
                    "global_failure_transitions": {
                        "from": "any nonterminal state",
                        "to": ["FAILED", "ABORTED"],
                    },
                    "guards": [
                        "repository allowlist",
                        "sandbox-only execution",
                        "bounded retries/budgets",
                        "head fails, base passes, head repeat fails",
                        "VERIFIED-only inline comments",
                        "explicit --post",
                    ],
                },
                indent=2,
            )
        )
        (exports / "tool_registry.json").write_text(
            json.dumps(
                {
                    "fixed_commands": COMMANDS,
                    "language_extensions": EXTENSIONS,
                    "bundled_runtimes": RUNTIMES,
                },
                indent=2,
            )
        )
        (exports / "run_report_schema.json").write_text(
            json.dumps(RunReport.model_json_schema(), indent=2)
        )
        inventory = []
        for distribution in importlib.metadata.distributions():
            inventory.append(
                {"name": distribution.metadata.get("Name"), "version": distribution.version}
            )
        (exports / "installed_python_tools.json").write_text(
            json.dumps(sorted(inventory, key=lambda d: str(d["name"]).lower()), indent=2)
        )
        (exports / "README.md").write_text(
            "Native ATLAS exports, not n8n. State transitions/tool registries/schema are exported from current source constants. No n8n workflow was used. Rebuild the trusted Docker image from source/Dockerfile.sandbox; dependencies are pinned by source/uv.lock and the Docker build definition.\n"
        )
        videos = stage / "walkthrough_video"
        videos.mkdir()
        shutil.copyfile(ROOT / "submission/VIDEO_WALKTHROUGH.md", videos / "RECORDING_STEPS.md")
        if video:
            shutil.copyfile(video, videos / ("Walkthrough_Video" + video.suffix.lower()))
        else:
            (videos / "VIDEO_NOT_ADDED.txt").write_text(
                "The actual end-to-end recording is required before submission. Follow RECORDING_STEPS.md and rebuild with --video /absolute/path/to/recording.mp4.\n"
            )
        (stage / "START_HERE.md").write_text(
            "# "
            + name
            + " - ATLAS submission\n\n"
            + ("READY FOR TEAM FINAL REVIEW\n" if not missing else "DRAFT - NOT READY TO SUBMIT\n")
            + "\nDeadline supplied: Thursday, December 3, 2026; submission time not specified.\n\n"
            + "Contents: Project_Report.pdf (3 pages), editable report text, source/ (code, configuration templates, CI, Dockerfile, tests, measured evaluation and documentation), workflow_exports/, walkthrough_video/.\n\n"
            + (
                "Missing items:\n" + "".join("- " + item + "\n" for item in missing)
                if missing
                else ""
            )
            + "\nNo credentials, .git history, virtual environment, caches, Docker image binary or private runs are included. Install from source/README.md; build Docker before running a review. The fixture benchmark is not a real-model quality evaluation.\n"
        )
        files = []
        for file in sorted(stage.rglob("*")):
            if file.is_file():
                files.append(
                    {
                        "path": file.relative_to(stage).as_posix(),
                        "bytes": file.stat().st_size,
                        "sha256": hashlib.sha256(file.read_bytes()).hexdigest(),
                    }
                )
        manifest = {
            "team_name": name,
            "ready_to_submit": not missing,
            "missing_requirements": missing,
            "created_at": datetime.now(UTC).isoformat(),
            "source_commit": git("rev-parse", "HEAD").strip(),
            "source_snapshot_includes_working_tree": True,
            "report_pages": 3,
            "source_files": len(copied),
            "files": files,
        }
        (stage / "submission_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
        target = output / "submission" / f"{name}.zip"
        with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for file in sorted(stage.rglob("*")):
                if file.is_file():
                    archive.write(file, file.relative_to(stage.parent))
        with zipfile.ZipFile(target) as archive:
            assert archive.testzip() is None
            assert not any(
                "/.env" in p and not p.endswith("/.env.example") for p in archive.namelist()
            )
            assert not any(
                "/.git/" in p or "/.venv/" in p or "/runs/" in p for p in archive.namelist()
            )
        print("Archive:", target)
        print("Ready to submit:", not missing)
        for item in missing:
            print("MISSING:", item)
        return target


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--team", type=Path, default=ROOT / "submission/team.json")
    parser.add_argument("--video", type=Path)
    parser.add_argument("--pdf-python", type=Path)
    parser.add_argument("--require-complete", action="store_true")
    try:
        build(parser.parse_args())
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        parser.exit(1, str(exc) + "\n")
