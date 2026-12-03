"""Generate the three-page university PDF from measured data and declared team details."""

import argparse
import json
from html import escape
from pathlib import Path

from reportlab.graphics.shapes import Drawing, Line, Polygon, Rect, String
from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

NAVY = colors.HexColor("#13283D")
TEAL = colors.HexColor("#087F8C")
PALE = colors.HexColor("#EEF4F7")
INK = colors.HexColor("#263849")


def architecture() -> Drawing:
    d = Drawing(505, 182)

    def box(x: float, y: float, title: str, subtitle: str, fill=PALE) -> None:
        d.add(Rect(x, y, 148, 39, rx=5, ry=5, fillColor=fill, strokeColor=TEAL, strokeWidth=0.7))
        d.add(String(x + 9, y + 24, title, fontName="Helvetica-Bold", fontSize=9, fillColor=NAVY))
        d.add(String(x + 9, y + 10, subtitle, fontName="Helvetica", fontSize=7.5, fillColor=INK))

    def arrow(x1: float, y1: float, x2: float, y2: float) -> None:
        d.add(Line(x1, y1, x2, y2, strokeColor=TEAL, strokeWidth=1.2))
        if x2 > x1:
            points = [x2, y2, x2 - 5, y2 + 3, x2 - 5, y2 - 3]
        else:
            points = [x2, y2, x2 - 3, y2 + 5, x2 + 3, y2 + 5]
        d.add(Polygon(points, fillColor=TEAL, strokeColor=TEAL))

    box(5, 137, "INPUT + CONTEXT", "Git/PR diff, metadata, risk map")
    box(178, 137, "INVESTIGATE", "Model selects guarded tools")
    box(351, 137, "VERIFY", "Model proposes pytest driver")
    arrow(153, 156, 178, 156)
    arrow(326, 156, 351, 156)
    d.add(
        Rect(
            345,
            51,
            160,
            74,
            rx=6,
            ry=6,
            fillColor=colors.white,
            strokeColor=TEAL,
            strokeDashArray=[3, 2],
        )
    )
    d.add(
        String(
            355, 111, "DOCKER TRUST BOUNDARY", fontName="Helvetica-Bold", fontSize=7, fillColor=TEAL
        )
    )
    box(351, 60, "EXECUTE + OBSERVE", "Head fails / base passes / repeat")
    arrow(492, 137, 492, 100)
    box(178, 60, "DECIDE + REPORT", "Verified / unverified / rejected")
    d.add(Line(351, 79, 326, 79, strokeColor=TEAL, strokeWidth=1.2))
    d.add(Polygon([326, 79, 331, 82, 331, 76], fillColor=TEAL, strokeColor=TEAL))
    box(5, 60, "OUTPUT + OPTIONAL FIX", "CLI, JSONL, dashboard, patch")
    d.add(Line(178, 79, 153, 79, strokeColor=TEAL, strokeWidth=1.2))
    d.add(Polygon([153, 79, 158, 82, 158, 76], fillColor=TEAL, strokeColor=TEAL))
    d.add(
        String(
            8,
            30,
            "Feedback: invalid JSON / wrong test failure -> bounded retry with observed error.",
            fontSize=8,
            fillColor=INK,
        )
    )
    d.add(
        String(
            8,
            13,
            "Orchestrator applies tool, token and time budgets; failure/abort saves a partial trace.",
            fontSize=8,
            fillColor=INK,
        )
    )
    return d


def generate(data: dict, output: Path) -> None:
    styles = getSampleStyleSheet()
    styles.add(
        ParagraphStyle(
            name="TitleA",
            fontName="Helvetica-Bold",
            fontSize=26,
            leading=30,
            textColor=NAVY,
            spaceAfter=5,
        )
    )
    styles.add(
        ParagraphStyle(
            name="SubA",
            fontName="Helvetica",
            fontSize=11,
            leading=15,
            textColor=TEAL,
            spaceAfter=10,
        )
    )
    styles.add(
        ParagraphStyle(
            name="HeadA",
            fontName="Helvetica-Bold",
            fontSize=12,
            leading=15,
            textColor=TEAL,
            spaceBefore=12,
            spaceAfter=6,
        )
    )
    styles.add(
        ParagraphStyle(
            name="BodyA",
            fontName="Helvetica",
            fontSize=9.2,
            leading=13,
            textColor=INK,
            spaceAfter=7,
        )
    )
    styles.add(ParagraphStyle(name="SmallA", parent=styles["BodyA"], fontSize=8, leading=11))
    styles.add(
        ParagraphStyle(name="CellA", parent=styles["BodyA"], fontSize=8.2, leading=11, spaceAfter=0)
    )
    team = data["team"]
    draft = not team.get("contributions_confirmed", False)
    story = []
    markdown = []

    def text(content: str, style: str = "BodyA") -> Paragraph:
        return Paragraph(escape(str(content)).replace("\n", "<br/>"), styles[style])

    def para(content: str, style: str = "BodyA") -> None:
        story.append(text(content, style))
        markdown.append(content + "\n")

    def head(content: str) -> None:
        para(content, "HeadA")

    def table(rows: list[list[str]], widths: list[float]) -> None:
        cells = [[text(c, "CellA") for c in row] for row in rows]
        t = Table(cells, colWidths=widths, hAlign="LEFT", repeatRows=1)
        t.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), PALE),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LINEBELOW", (0, 0), (-1, 0), 0.8, TEAL),
                    ("LINEBELOW", (0, 1), (-1, -1), 0.3, colors.HexColor("#D5E0E6")),
                    ("LEFTPADDING", (0, 0), (-1, -1), 5),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                    ("TOPPADDING", (0, 0), (-1, -1), 5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ]
            )
        )
        story.append(t)
        story.append(Spacer(1, 7))
        markdown.extend([" | ".join(row) + "\n" for row in rows])

    para("ATLAS", "TitleA")
    para("Verification-first agentic code review", "SubA")
    para(f"Team {team['team_name']} | Agentic AI course project | 3 December 2026", "SmallA")
    if draft:
        para(
            "DRAFT: proposed contribution allocation must be confirmed by the team before submission.",
            "SmallA",
        )
    head("1. Problem statement")
    para(
        "LLM code reviews can produce plausible but unsupported bug claims. Developers need review comments tied to observed behavior, with clear coverage and failure limits. ATLAS investigates changes and attempts to reproduce suspected regressions before reporting them as verified. It is a working prototype, not a guarantee of correct code."
    )
    head("2. Architecture and workflow")
    story.append(architecture())
    markdown.append(
        "Architecture: Git/PR -> Context -> Investigator + guarded tools -> Verifier -> Docker head/base/repeat -> Decision -> CLI/dashboard/report/optional patch. Invalid results feed bounded recovery.\n"
    )
    para(
        "The orchestrator follows START -> UNDERSTAND -> INVESTIGATE -> VERIFY -> DECIDE -> REPORT -> optional FIX -> DONE, with FAILED and ABORTED terminal states. The model chooses tools, proposes hypotheses and creates a Python pytest driver; native code is invoked inside Docker. Recorded results, never model text, assign verification status."
    )
    head("3. Implemented scope and agentic behavior")
    para(
        "Python 3.11+, Typer/Rich, Pydantic settings/models, HTTPX REST adapters, Streamlit and Docker. Models may use Groq through the OpenAI-compatible adapter, Anthropic, Ollama, or deterministic fixtures. Source-language detection is broad; bundled native runtimes cover Python, JS/TS, C/C++, Go, Rust, Java, Ruby, PHP, Bash, Lua, Perl and SQLite. Other languages have text investigation or require a trusted custom image."
    )
    para(
        "Agentic features: goal-directed risk ranking, tool selection, reasoning on real tool output, validated JSON with bounded repair, reproduction retries using observed errors, deduplication, resource budgets and persistent JSONL traces. Fixes are tested on disposable copies and saved as patches.",
        "SmallA",
    )
    story.append(PageBreak())
    para("Evaluation and test-set coverage", "SubA")
    head("4. Measured benchmark results")
    para(
        "The current saved benchmark comprises 20 independent two-commit Python cases per pipeline: 16 seeded defects and four clean controls. ATLAS and a diff-only, exactly-one-call baseline use the same deterministic fixture provider. Values below are read from docs/evaluation-summary.json and checked against the 40 per-case CSV rows."
    )
    scores = data["metrics"]
    rows = [["Metric", "ATLAS", "Single-call baseline"]]
    for label, key, percent in [
        ("Recall", "recall", True),
        ("Comment precision", "precision", True),
        ("Clean-PR false-positive rate", "clean_pr_fpr", True),
        ("Verification rate", "verification_rate", True),
        ("Estimated tokens / PR", "tokens_per_pr", False),
        ("Seconds / PR", "seconds_per_pr", False),
    ]:
        vals = []
        for name in ["ATLAS", "Baseline"]:
            v = scores[name][key]
            vals.append(f"{v * 100:.1f}%" if percent else f"{v:,.3f}")
        rows.append([label, *vals])
    rows.append(
        [
            "Completed cases",
            f"{scores['ATLAS']['completed']}/20",
            f"{scores['Baseline']['completed']}/20",
        ]
    )
    table(rows, [240, 130, 135])
    para(
        "Interpretation: the authored fixture recipes know the defect signatures and reproduction contracts. These results test pipeline execution and scoring, not real-model discovery quality. Equal precision/recall does not fixturenstrate superiority over the baseline. Baseline verification rate is zero because it runs no verification. Tokens here are length-based estimates, not billed usage.",
        "SmallA",
    )
    head("5. Evaluation metrics and protocol")
    para(
        "Recall = TP/(TP+FN); precision = TP/(TP+FP); clean-PR FPR = clean cases with any comment / clean cases; verification rate = VERIFIED / investigated hypotheses. A seeded file/function-location match is one TP; duplicates and unmatched comments are FP. Failed reviews count as misses. Location matching requires manual diagnosis adjudication for real-model claims. Timings include actual local processing and Docker startup for ATLAS."
    )
    head("6. Coverage and additional observations")
    para(
        "Seeded cases include endpoint/age/range boundaries, None and empty-input handling, SQL injection, a synthetic hardcoded credential, broken API signature, arithmetic errors, caller-data mutation, boolean parsing, ordering and a removed regression test. Four equivalent/documentation/test-only changes are negative controls."
    )
    live = data.get("live")
    if live:
        para(
            f"Real Groq integration smoke run {live['run_id']}: DONE, {live['tool_calls']} tool calls, {live['tokens']:,} returned tokens, {live['duration']:.2f}s, no established findings. Only six of 60 ranked risk items were investigated; this has no labelled ground truth and is not an accuracy benchmark.",
            "SmallA",
        )
    para(
        f"Engineering validation: {data['tests_passed']} tests passed with live Docker enabled; Ruff, formatting and strict mypy passed. Integration tests reproduce JS/TS bugs with the full pipeline and smoke-test native compilers/interpreters. This test count is software validation, distinct from the 20 benchmark PR cases.",
        "SmallA",
    )
    story.append(PageBreak())
    para("Guardrails, team and limitations", "SubA")
    head("7. Guardrails and failure evaluations")
    table(
        [
            ["Guardrail", "Implementation and evaluated behavior"],
            [
                "Execution isolation",
                "No network; read-only repo/root; non-root UID; dropped capabilities; CPU/RAM/PID/output limits; timeouts and named-container cleanup. Docker unavailable -> abort; no host fallback.",
            ],
            [
                "Permissions and untrusted input",
                "Repository allowlists, fixed tool names/arguments, per-language guards, safe archive/path checks. PR/model instructions cannot add tool permissions. Credential patterns and configured secrets are redacted.",
            ],
            [
                "Evidence and retries",
                "Base must pass, head fail behaviorally twice in fresh containers. Wrong/import/syntax/flaky failures remain unverified. JSON repair/rate-limit recovery share bounded attempts and obey the review deadline.",
            ],
            [
                "Publication and repair",
                "Dry-run default; VERIFIED-only inline comments; stale-head check before explicit --post. Disposable fix artifacts. No automatic patch application, push or merge.",
            ],
        ],
        [115, 390],
    )
    para(
        "Edge/failure coverage: empty/large/binary/non-Python changes, absent tests, malformed JSON, LLM timeout, unavailable tools/Docker, budget exhaustion, wrong or unstable generated tests, GitHub 401/rate limits, Groq retry timing, prompt injection and path traversal. Safety tests are deterministic; live Docker tests are separately opt-in.",
        "SmallA",
    )
    head("8. Team contributions and responsibilities")
    para(
        "Proposed responsibility allocation below. The team must verify or correct this mapping against actual work before final submission."
        if draft
        else "The team has confirmed the contribution allocation below.",
        "SmallA",
    )
    rows = [["Member / student ID", "Responsibility allocation"]]
    for member in team.get("members", []):
        rows.append([member["name"] + "\n" + member["student_id"], member["contributions"]])
    if len(rows) == 1:
        rows.append(
            [
                "Team details pending",
                "Enter actual members, IDs and contributions in submission/team.json.",
            ]
        )
    table(rows, [125, 380])
    head("9. Limitations and future work")
    para(
        "DONE means workflow completion, not complete code correctness. Current context/risk budgets can exclude files; cross-file analysis remains limited outside Python. Framework/database dependencies are not automatically installed, and syntax success is not application correctness. Docker is not formal isolation against every kernel escape; malicious code can attempt output tampering. Future work: batched full-PR coverage, dependency-aware context, prepared project test environments and blinded held-out real-model evaluation.",
        "SmallA",
    )
    para(
        "Evidence in source/: docs/architecture.md, docs/evaluation.md + CSV, tests/, Dockerfile.sandbox, examples/sample-run/, docs/multi_language.md. Tool/library attribution: docs/attribution.md. Native workflow/config/schema exports are included; n8n is not used.",
        "SmallA",
    )

    def page(canvas, doc) -> None:
        canvas.setStrokeColor(TEAL)
        canvas.setLineWidth(2)
        canvas.line(42, 805, 553, 805)
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(INK)
        canvas.drawString(
            42, 26, f"ATLAS | {team['team_name']}" + (" | CONTRIBUTIONS DRAFT" if draft else "")
        )
        canvas.drawRightString(553, 26, f"{doc.page} / 3")

    output.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(
        str(output),
        pagesize=(210 * mm, 297 * mm),
        rightMargin=42,
        leftMargin=42,
        topMargin=48,
        bottomMargin=42,
        title="ATLAS - Project Report",
        author=team["team_name"],
    )
    doc.build(story, onFirstPage=page, onLaterPages=page)
    output.with_suffix(".md").write_text("\n".join(markdown))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    generate(json.loads(args.data.read_text()), args.output)
