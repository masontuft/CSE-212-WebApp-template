# CLAUDE.md

Guidance for the Claude Code CLI agent working in this repo. This file is read automatically at the
start of every session — treat it as your orientation.

## On first interaction: orient the developer

The person opening this repo is here to **build the AI grading portion** of an existing grading
dashboard. Before doing anything else, read the canonical onboarding docs, then give the developer a
short rundown (what this repo is, where things live, and where to start). Do this proactively on the
first message even if they only say "hi".

**Read these, in order, then summarize for the developer:**
1. [`HANDOFF.md`](HANDOFF.md) — **the primary brief.** Mission, 5-minute run, repo map, the data
   contract, exactly where the AI plugs in, constraints, and how to verify. This is self-contained;
   most answers are here.
2. [`ROADMAP.md`](ROADMAP.md) — current status, decisions made, and open work.
3. [`app/rubrics.json`](app/rubrics.json) — per-week verification style + scoring criteria; the
   single source of truth for grading.
4. [`agents/cse212_grading_agent.md`](agents/cse212_grading_agent.md) + `.json` — the grading-agent
   spec that already exists (system prompt, output template). The developer extends/wires this.
5. [`app/PLAN.md`](app/PLAN.md) and [`app/USAGE.md`](app/USAGE.md) — design narrative + button guide
   (skim as needed).

Your rundown to the developer should answer: *what is this, what's my mission, how do I run it, what
must my agent produce, and where do I write my first line of code?* Point them at HANDOFF.md §4
("Where the AI plugs in") as the starting task.

## What this repo is (one paragraph)

A local Flask dashboard for TA grading of weekly **Prove** assignments in CSE 212 (Data Structures,
BYU-Idaho). It clones, builds, and tests whole sections of student submissions, and renders recorded
grades against test evidence. It is the **standalone split** of the course `prove-solutions` working
repo. The remaining work — the developer's job — is integrating an **AI grading agent** ("Phase 4"):
a button that grades a section and writes the two report files the dashboard already reads.

## The integration contract (must-knows — details in HANDOFF.md §3–4)

- **The agent's output destination is two files**, written at the section-folder root
  (`grading/<prefix>-prove-<NN>-<rosterSlug>/`), overwriting — never per student:
  - `class-report.csv` — `StudentName, <one column per rubric criterion id>, Total, Comment`.
    Column headers **must equal the criterion `id`** in `rubrics.json` (the join key).
  - `test_evaluation.md` — one file; a `## <StudentFolder>` notes block per student.
- **Same artifact, no new render path.** The dashboard already parses both files (`load_report`,
  `extract_eval_section` in `app/app.py`). Produce them correctly and the UI lights up. The
  grade-vs-evidence cross-check (`criterion_flag` / `student_review_flags`) auto-vets AI output.
- **Special cases:** no `*.sln` → score 0 (`No submission found.`); no `test.out` → `Your code does
  not compile.`; `test.out` contains `Total commits: 1` → not-pushed comment.

## Guardrails (do not violate)

- **FERPA / student-data policy.** Real student work is protected and subject to the school's AI
  policy. This repo ships only a synthetic fixture (`grading/s26-prove-01-sample_roster/`). Never
  commit real `grading/` data and never send it to a non-approved external service. Verify with
  `git ls-files grading/` (should list only the synthetic fixture).
- **Keep the bash scripts close to original.** They're battle-tested; prefer the app shelling out to
  them over reimplementing their logic.
- **Data location is decoupled.** The app reads data from a `dataRoot` (see `_resolve_repo_root()` in
  `app/app.py`); don't hardcode paths or assume the data lives in this repo.
- **Put new agent files in [`agents/`](agents/)** — the designated home.

## Coding & documentation standard (applies to everything you write)

This project is documented for newcomers. **All new or changed code must follow
[`docs/DOCS_STYLE.md`](docs/DOCS_STYLE.md)**: a plain-language file header, a docstring on every
function/class, a short `#` comment above any dense line, jargon glossed (or linked to
[`docs/GLOSSARY.md`](docs/GLOSSARY.md)), and simple-over-clever code. Write as if the next reader is a
junior developer who has never seen this codebase and doesn't know the course it grades.

Before you finish any task that touched Python, **run the coverage checker and fix every gap it
reports:**

```
python docs/check_docs.py
```

It auto-discovers every Python file, so files you add are checked automatically — there's no list to
update. A warn-only git pre-commit hook runs the same check at commit time (see HANDOFF.md §6).

## Run / verify

```
python -m venv .venv && pip install -r app/requirements.txt
python app/app.py            # http://localhost:5000 → week "W01 Prove", section "Sample Section"
python -m py_compile app/app.py app/jobs.py   # quick sanity after edits
```

After wiring the agent: run it on the sample fixture, confirm it rewrites the two report files in the
documented format, and that the dashboard reflects the grades with no false cross-check flags.
