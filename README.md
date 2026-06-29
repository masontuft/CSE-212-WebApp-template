# CSE 212 Grading App

A local web dashboard for TA grading of the weekly **Prove** assignments in CSE 212 (Data
Structures) at BYU-Idaho. Clone, build, and test whole sections of student work; see at a glance who
submitted / compiled / pushed / passed / is graded; and review recorded grades against the test
evidence — all from one screen.

This is the **standalone app repo**, split out of the course `prove-solutions` working repo so it's
self-contained and runnable on its own.

## Quick start

```bash
python -m venv .venv
# Windows: .\.venv\Scripts\Activate.ps1   |   macOS/Linux: source .venv/bin/activate
pip install -r app/requirements.txt
python app/app.py
# open http://localhost:5000  → week "W01 Prove", section "Sample Section"
```

It ships a small **synthetic demo fixture** (two fake students, no real data) so the dashboard works
immediately.

## Running against real student data

The app reads `grading/`, `scripts/`, and `rosters/` from a **data root** that defaults to this repo.
Set `dataRoot` (absolute path) in [`app/config.json`](app/config.json) to point it at a separate
checkout holding the real student folders — no need to move the app. See `_resolve_repo_root()` in
[`app/app.py`](app/app.py).

> **If your data root is its own git repo:** it does *not* inherit this repo's `.gitignore`. Copy
> [`data-root.gitignore.example`](data-root.gitignore.example) into that folder, rename it to
> `.gitignore`, and do so **before** adding any real student data so it can't be committed by accident.

## Docs

- **[CLAUDE.md](CLAUDE.md)** — auto-read by the Claude Code CLI; orients the AI agent and tells it to brief the developer on first open.
- **[ROADMAP.md](ROADMAP.md)** — status, decisions, and what's left.
- **[HANDOFF.md](HANDOFF.md)** — integration guide (start here to add the AI grading agent).
- **[app/PLAN.md](app/PLAN.md)** — full design narrative.
- **[app/USAGE.md](app/USAGE.md)** — button-by-button user guide.

> **Prereqs for real use:** Python 3.10+, .NET 10 SDK (`dotnet` on PATH; student projects target `net10.0`), Git. On Windows the
> automation scripts require **Git Bash**, not WSL. Never commit real student data — `grading/` is
> gitignored.
