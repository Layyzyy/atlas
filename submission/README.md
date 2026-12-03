# University submission checklist

Deadline supplied by the university: **Thursday, December 3, 2026** (Asia/Kolkata).
No submission time was specified. Follow the university's portal time if it provides one.

Required final filename: `TeamName.zip`, replacing TeamName with your actual team name.

- [ ] Actual end-to-end walkthrough video, including Docker build/sandbox, review, evidence, fix,
      dashboard, tests and honest evaluation. See VIDEO_WALKTHROUGH.md.
- [x] Source, tests, CLI/dashboard, configuration templates, Docker build, CI, lockfile,
      benchmark cases/results, attribution and setup documentation.
- [x] Native ATLAS state-machine/tool/schema exports. n8n is not used; no n8n export applies.
- [x] Three-page project-report draft: problem, architecture diagram, measured results,
      guardrails, metrics, test coverage and a team-contributions section.
- [ ] Actual team name, student IDs and factual member contributions in team.json.
- [ ] Regenerated report and ZIP after adding team details and the recorded video.
- [ ] No `.env`, live credentials, virtual environment, caches or private runs in the ZIP.

The initial package is a DRAFT until the missing items above are supplied. Do not submit
it as a complete final project while its manifest says `ready_to_submit: false`.

## Complete and rebuild

1. Edit `submission/team.json`:

```json
{
  "team_name": "YourActualTeamName",
  "members": [
    {"name": "Actual member name", "student_id": "Actual ID", "contributions": "Actual work and responsibilities"}
  ]
}
```

2. Record the video using VIDEO_WALKTHROUGH.md. Keep its path private if needed.
3. Rebuild with the project's virtual environment:

```bash
python submission/build_package.py --video /absolute/path/to/Walkthrough_Video.mp4
```

If the PDF generator cannot find the bundled libraries, pass `--pdf-python` pointing to
an interpreter with reportlab and pypdf installed. These are packaging dependencies, not
reviewer runtime dependencies. The report source and generator are included for edits.

Outputs: `output/pdf/ATLAS_Project_Report.pdf` and `output/submission/<team_name>.zip`.
The ZIP includes a readiness manifest. With `--require-complete`, missing team/video
items fail the build rather than producing a draft archive.

No publishing/upload is performed. The Docker image is reproducibly built from its
Dockerfile; the multi-GB image and virtual environment are not embedded in the archive.

## Current team and proposed allocation

- Lay Shah (2102508763): core agents, LLM integration, orchestration and verification.
- Prashant CG (2102508782): sandbox, runtimes/tools, GitHub integration and guardrails.
- Swayam Bangad (2102508726): CLI/dashboard, testing/evaluation, documentation and video/submission preparation.

These are proposed responsibilities, not independently established work history. Correct
any mismatch, then set `contributions_confirmed` to `true` in team.json only after team
verification. The report removes its contributions-draft label on the next build.

On another machine, install the PDF-builder dependencies if needed:

```bash
uv pip install -r submission/requirements.txt
python submission/build_package.py --pdf-python .venv/bin/python --video /absolute/path/to/Walkthrough_Video.mp4 --require-complete
```
