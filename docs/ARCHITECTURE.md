# How the app fits together

Read this once and you'll know where everything lives and how a click turns into a result. For word
definitions, see [GLOSSARY.md](GLOSSARY.md). For how we write the docs, see [DOCS_STYLE.md](DOCS_STYLE.md).

## The one big idea

The dashboard **reads files; it does not invent grades.** The bash scripts clone and build student
work and leave behind evidence files (`test.out` / `run.out`) and report files
(`class-report.csv` / `test_evaluation.md`). The Python app's whole job is to *read those files* and
show them nicely, plus offer buttons that *run the scripts for you*.

So there are only two kinds of thing the app does:
1. **Show status** (read-only) — scan the grading folders and send the browser a tidy summary.
2. **Run an action** (read-write) — start a script/`git` in the background and stream its output.

## Flow 1 — showing the dashboard (read-only)

```
You pick a week + section in the browser
        │
        ▼
app/static/app.js  ──fetch──▶  GET /api/status?week=01&roster=sample_roster
        │                                   │
        │                          app/app.py: api_status()
        │                                   │  reads the grading folder for that week+section
        │                                   │  scan_student() builds each student's status from
        │                                   │  their test.out / .sln / class-report.csv
        │                                   ▼
        │                          returns JSON: { summary, students[], rubric }
        ▼
app.js draws the table, the per-criterion columns, and the summary cards
```

The same pattern powers the other read endpoints: `/api/config` (dropdown choices),
`/api/rubric` (a week's scoring guide), `/api/student` (one student's detail drawer),
`/api/report` (the CSV / markdown viewers), and the `/api/admin*` endpoints behind the Admin page.

## Flow 2 — running an action (read-write)

```
You click "Build & test" (or Refresh, Sync, Hard reset, Scaffold)
        │
        ▼
app.js  ──POST──▶  /api/run  (or /api/student/action)
        │                       │
        │              app/app.py picks the right bash script and calls
        │              RUNNER.start(...) in app/jobs.py
        │                       │
        │              jobs.py runs the script in a background THREAD as a SUBPROCESS,
        │              capturing its output line by line  (one job at a time)
        │                       ▼
        │              returns a job id
        ▼
app.js POLLS  GET /api/job/<id>?since=N  every fraction of a second,
appending new output to the live console panel until the job finishes,
then refreshes the table.
```

Why a background thread + polling? A real build of a whole section takes a while. Running it in the
background keeps the page responsive, and polling lets the console update live. All of that
machinery lives in **`app/jobs.py`** — the most advanced file; it's documented carefully because it
should rarely change.

## Where the data lives (the "data root")

The app reads `grading/`, `scripts/`, and `rosters/` from a **data root**. By default that's this
repo (so a fresh clone just works with the bundled sample). Set `dataRoot` in
[`app/config.json`](../app/config.json) to point at a different checkout that holds the real student
folders. The one function that decides this is `_resolve_repo_root()` at the top of `app/app.py`;
everything else (`grading_dir()`, `scripts_dir()`, `rosters_dir()`) follows from it.

## File map

```
app/
  app.py        The web server + the "read the folders" brain + every /api/ endpoint.
  jobs.py       Runs scripts/git in the background and streams their output. (Advanced — read with care.)
  config.json   Settings: org, semester, sections, weeks, dataRoot.  (Reference: docs/CONFIG.md)
  rubrics.json  Per-week scoring guide (drives the columns + auto-scoring). Has a _schema block on top.
  templates/    The HTML pages (base = shared shell, index = dashboard, admin = admin page).
  static/       Browser code: common.js (shared helpers), app.js (dashboard), admin.js (admin), style.css.
scripts/        The bash automation the buttons run (clone/pull/build/test/scaffold).
assignment-templates/  Teacher test files some weeks overlay into student repos (course material, not app logic).
rosters/        Section roster CSVs (sample only in this repo).
grading/        Student clones + generated reports (gitignored; a synthetic demo fixture is committed).
agents/         The AI grading-agent spec + the slot for the partner's agent files.
docs/           These guides.
```

## <a name="how-to-verify"></a>How to verify (run after any change)

1. **It still compiles:**
   ```bash
   python -m py_compile app/app.py app/jobs.py
   ```
2. **It still behaves the same** (no server needed):
   ```bash
   python - <<'PY'
   import sys; sys.path.insert(0, "app"); import app as A
   c = A.app.test_client()
   for u in ("/", "/api/config", "/api/status?week=01&roster=sample_roster",
             "/api/report?week=01&roster=sample_roster&kind=csv"):
       print(c.get(u).status_code, u)
   import json
   s = json.loads(c.get("/api/status?week=01&roster=sample_roster").data)
   print([(x["name"], x["state"], x["total"]) for x in s["students"]])  # DoeJane pass 40, SmithJohn failing 25
   print("guard:", c.get("/api/student?week=01&roster=sample_roster&name=../../x").status_code)  # 400
   PY
   ```
3. **Click through it:** `python app/app.py`, open http://localhost:5000, pick *Sample Section* /
   *W01 Prove*, open a student, open the Admin page. Nothing should look or act different than before.
