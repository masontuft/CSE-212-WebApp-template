# Handoff — CSE 212 Grading App (AI integration)

You are picking up a working local grading dashboard for a college Data Structures course (CSE 212,
BYU-Idaho). It already clones, builds, tests, and displays student submissions, and renders recorded
grades against test evidence. **Your mission: integrate an AI grading agent** — the "Phase 4" button
that grades a section and produces the two report files the dashboard already reads.

This document is self-contained. Read it top to bottom before changing code.

---

## 1. Run it (5 minutes)

**Prereqs:** Python 3.10+, .NET 10 SDK (`dotnet` on PATH — only needed for real build/test, not the
demo; student projects target `net10.0`), Git. On Windows the bash scripts require **Git Bash** (`C:\Program Files\Git\bin\bash.exe`),
not WSL.

```bash
cd cse212-grading-app
python -m venv .venv
# Windows: .\.venv\Scripts\Activate.ps1   |   macOS/Linux: source .venv/bin/activate
pip install -r app/requirements.txt
python app/app.py
# open http://localhost:5000  → pick week "W01 Prove", section "Sample Section"
```

The repo ships a **synthetic demo fixture** (`grading/s26-prove-01-sample_roster/`, two fake
students) so the dashboard shows real structure with zero setup and **no real student data**. One
student is full-marks/all-pass, the other has a failing test + partial score.

**Running against real data:** the app reads its data (`grading/`, `scripts/`, `rosters/`) from a
**data root**. By default that's this repo. Set `dataRoot` (absolute path) in
[`app/config.json`](app/config.json) to point it at a separate checkout that holds the real student
folders — this is how the course TA runs the same code against live sections. Read once at startup
(restart to change). See `_resolve_repo_root()` in [`app/app.py`](app/app.py).

---

## 2. Repo map

```
app/                  Flask app — the whole dashboard
  app.py              routes + status scanner + grade logic + action endpoints
  jobs.py             background job runner (streams script/git output to the UI)
  config.json         org, semester prefix, rosters, weeks, dataRoot, bashPath
  rubrics.json        per-week verification style (nunit/console/written) + scoring criteria
  templates/  static/ server-rendered pages + JS/CSS
  PLAN.md  USAGE.md   design narrative + button-by-button user guide
scripts/              the bash automation the app shells out to (clone/pull/build/test/scaffold)
assignment-templates/ teacher test files some weeks overlay into student repos
agents/               cse212_grading_agent.{md,json} (the grading-agent spec) + YOUR agent files
rosters/              roster CSVs (LastNameFirstName,githubusername) — sample only in this repo
grading/              student clones + generated reports (gitignored; synthetic fixture committed)
ROADMAP.md            status + decisions + open work
docs/archive/         superseded planning docs (history)
```

## 3. The data contract (what your agent must produce)

The dashboard derives everything from an on-disk layout. Per section/week, under the data root:

```
grading/<prefix>-prove-<NN>-<rosterSlug>/   e.g. grading/s26-prove-01-sample_roster/
  <StudentFolder>/                          one per roster row (column 1, e.g. DoeJane)
    *.sln           present  => submitted   (absent => no submission, score 0)
    test.out        present  => compiled    (absent => "does not compile")
                    contains "Total commits: N"  (N==1 => "changes not pushed")
                    lines "✅  Passed <Test> [..]" / "❌  Failed <Test> [..]" => per-test pass/fail
  class-report.csv  <- ONE per section: StudentName, <one col per rubric item (header = criterion id)>, Total, Comment
  test_evaluation.md<- ONE per section: rubric summary + a "## <StudentFolder>" notes block each
```

**Your agent writes exactly those two files** (`class-report.csv` + `test_evaluation.md`) at the
section-folder root — never per student. The dashboard already parses them: `load_report()` joins
CSV columns to rubric criteria, and `extract_eval_section()` shows each student's `## Name` block in
the detail drawer. The rubric for each week (criteria, point options, which test names back which
criterion) is in [`app/rubrics.json`](app/rubrics.json) — your single source of truth for scoring.

**Special cases (must honor):** no `.sln` → 0; no `test.out` → "Your code does not compile.";
`Total commits: 1` → "It looks like your changes aren't pushed… push and resubmit."

## 4. Where the AI plugs in

The grading-agent **spec already exists**: [`agents/cse212_grading_agent.md`](agents/cse212_grading_agent.md)
+ `.json` (system prompt, output template). It fetches the assignment URL, derives the rubric, reads
each submission, applies the special cases, and writes the two files above. Today it is hand-invoked.

The integration is a **"Run grading" button** (Phase 4 in [`app/PLAN.md`](app/PLAN.md)) that runs the
agent for the selected week+section and shows its output for review before it's saved. Two clean
properties make this low-risk:

1. **Same artifact, no new code path.** The agent *overwrites* `class-report.csv` +
   `test_evaluation.md` — exactly what the dashboard already renders. There is no separate "AI grade"
   store to thread through the UI. Produce the two files and the whole dashboard lights up.
2. **Self-validating.** The existing grade-vs-evidence cross-check (`criterion_flag` /
   `student_review_flags` in [`app/app.py`](app/app.py)) compares the recorded grade to the test
   evidence and flags contradictions (e.g. full marks on a failing test). It will automatically vet
   the agent's output the moment it's written — a built-in safety net for AI grades.

**Suggested integration path:**
- Add a `POST /api/agent/grade {week, roster}` endpoint that runs your agent via the background
  runner (`RUNNER` in [`app/jobs.py`](app/jobs.py)) so output streams to the existing console panel.
- Drop the agent's two output files into the section folder (or a `*.proposed` staging copy for a
  review-then-commit step).
- Add the button + a review modal in `app/static/app.js` / `app/templates/index.html`, mirroring the
  existing Build/Refresh action wiring.
- The Anthropic SDK is the assumed runtime (the app is Python and the SDK is already used elsewhere
  in the TA's environment); your school-AI-policy-compliant agent skill drops in here. **Put your
  agent files in [`agents/`](agents/)** — that folder is the designated home for them.

## 5. Constraints & open decisions

- **Student-data policy.** Real student work is FERPA-protected and subject to the school's AI policy.
  This repo deliberately ships only synthetic data. Keep real `grading/` data out of git and out of
  any external service that isn't policy-approved.
- **Keep scripts close to original.** The bash scripts are intentionally minimal and battle-tested;
  prefer the app shelling out to them over reimplementing their logic.
- **Folder restructure is deferred** (making the app the parent and moving data under it). Don't
  assume it; `dataRoot` already decouples the app from data location.
- **docx → md** migration for response docs is a separate upstream change.

## 6. Verify your changes

1. App boots: `python -m py_compile app/app.py app/jobs.py`, then `python app/app.py` and load the
   dashboard on the Sample Section / W01 — confirm the matrix, drawer, and report viewer render.
2. After wiring the agent: run it on the sample fixture, confirm it (re)writes
   `grading/s26-prove-01-sample_roster/class-report.csv` + `test_evaluation.md` in the documented
   format, and that the dashboard reflects the new grades and raises no false cross-check flags.
3. Never commit real student data: `git ls-files grading/` should list only the synthetic fixture.
4. Keep new code documented to [`docs/DOCS_STYLE.md`](docs/DOCS_STYLE.md) (junior-dev plain language,
   header + docstrings). Run `python docs/check_docs.py`; for a warn-only reminder at commit time,
   activate the hook once: `git config core.hooksPath hooks`.
