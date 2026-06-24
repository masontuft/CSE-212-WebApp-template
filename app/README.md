# CSE 212 Grading Dashboard

A small **local** web dashboard for the CSE 212 TA grading workflow. It shows, per week and
section, who submitted, whose code compiles, whose tests pass, and what's been graded — and it can
run the grading scripts (clone / pull / build / test) for you behind buttons.

It is **additive and read-mostly**: it reads the `grading/` folders at the repo root and only
changes things by running the existing scripts or editing rosters (each with a `.bak` backup and a
confirmation). It never edits the reference solutions or student code.

## Run it

From the **repo root**:

```bash
python -m venv .venv
# Windows (PowerShell):  .\.venv\Scripts\Activate.ps1
# macOS/Linux:           source .venv/bin/activate
pip install -r app/requirements.txt
python app/app.py
```

Then open <http://localhost:5000>. (Only **Flask** is required; see `requirements.txt`.)

## Docs

- **[USAGE.md](USAGE.md)** — full user guide: every page, button, and on-screen value explained.
- **[PLAN.md](PLAN.md)** — design and feature roadmap.
- **[../README.md](../README.md)** — the whole project and the end-to-end grading workflow.
- **[../NAMING.md](../NAMING.md)** — naming conventions the dashboard reads and validates.

## Configuration

Edit [`config.json`](config.json) to set the semester, rosters, and weeks. Paths are resolved
relative to the repo root via these keys: `gradingDir` (`grading`), `scriptsDir` (`scripts`),
`rostersDir` (`rosters`). The grading folder for a selection is
`grading/<semesterPrefix>-prove-<week>-<rosterSlug>/`. The **Admin** page edits most of this for you.
