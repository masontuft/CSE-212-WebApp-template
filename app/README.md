# app/ — the grading dashboard (Flask)

This folder is the whole web app: the Flask server (`app.py`), the background job runner
(`jobs.py`), the page templates/static assets, and the two settings files (`config.json`,
`rubrics.json`).

**Setup and how to run live in the repo-root [README.md](../README.md)** (one `pip install`, one
`python app/app.py`). They're not repeated here so they can't drift.

## What's in here
- `app.py` — routes + the status scanner + grade/cross-check logic.
- `jobs.py` — runs the bash scripts in the background and streams their output to the UI.
- `config.json` — semester, rosters, weeks, `dataRoot`, bash/git paths. See [../docs/CONFIG.md](../docs/CONFIG.md).
- `rubrics.json` — per-week verification style + scoring criteria (self-documenting `_schema` block).
- `templates/`, `static/` — server-rendered pages + JS/CSS.

## Docs
- **[USAGE.md](USAGE.md)** — full user guide: every page, button, and on-screen value explained.
- **[PLAN.md](PLAN.md)** — design and feature roadmap.
- **[../README.md](../README.md)** — setup + the whole project at a glance.
- **[../NAMING.md](../NAMING.md)** — naming conventions the dashboard reads and validates.
- **[../docs/ARCHITECTURE.md](../docs/ARCHITECTURE.md)** & **[../docs/GLOSSARY.md](../docs/GLOSSARY.md)** — big picture + terms.
