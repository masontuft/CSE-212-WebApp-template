# CSE 212 Grading Dashboard — User Guide

A walkthrough of every page, button, and on-screen number in the local grading dashboard,
written for TAs who grade weekly and instructors who want to understand what it shows.

For installation and the broader grading pipeline (cloning repos, the scripts, rosters), see the
[project README](../README.md). This guide assumes the dashboard is already set up.

---

## Starting it

From the repo root:

```bash
python app/app.py
```

Open **<http://localhost:5000>**. The app is **read-mostly**: it *reads* the `grading/` folders to
show status, and the only changes it makes are by running the existing grading scripts for you
(clone, pull, build/test) or editing rosters — each behind a confirmation. It never edits your
reference solutions or rewrites student code.

There are two pages, switched from the top bar: the **Dashboard** (grading) and **Admin** (rosters,
semester, storage).

---

## The top bar (on every page)

| Element | What it does |
|---|---|
| **Dashboard / Admin** links | Switch pages. The current page is highlighted. |
| **Section** dropdown | Pick which roster/section you're grading (e.g. *Kay*, *Comeau*). |
| **Week** dropdown | Pick the Prove week (W01–W10). |
| **Refresh** | Re-scans the grading folder and redraws the table — use after files change on disk. |
| **🌙 / ☀️** | Toggle light/dark theme. Your choice is remembered between visits. |

> Section + Week together choose one grading folder: `grading/<semester>-prove-<week>-<section>/`.
> Everything below reacts to that selection.

---

## The Dashboard page

This is where you grade. Top to bottom:

### 1. Summary cards

Four counts for the selected week + section:

| Card | What it counts |
|---|---|
| **Students** | Folders in the roster for this section. |
| **Submitted** | Students who actually pushed a submission (a `.sln` is present). |
| **Compiled** | Submissions that built and produced results (`test.out` / `run.out`). |
| **Graded** | Students who already have a score recorded in `class-report.csv`. |

A dash (`—`) means there's no data yet. If no grading folder exists for the selection, a banner
appears telling you to clone submissions first.

### 2. The rubric tag

Next to the report buttons you'll see a small tag like **`nunit` · 4 criteria · 30 pts**. It tells
you how this week is verified and the rubric size:

- **`nunit`** — graded from NUnit test results (`test.out`).
- **`console`** — graded by comparing program output (`run.out`).
- **`written`** — a written-response week; nothing compiles, you grade the document.

### 3. The roster table (the grading matrix)

One row per student. When the week has a rubric, the columns are:

```
Student | <one column per rubric criterion> | Total | Status
```

Each **criterion cell** shows a glyph (or a number) summarizing that one rubric item. The
**Legend** above the table explains them; here they are in full:

| Cell | Meaning |
|---|---|
| **✓** | All mapped tests pass — automatic full marks for this item. |
| **◐** (or `3/5`) | Some mapped tests pass. A fraction shows how many. |
| **✗** | None of the mapped tests pass. |
| **●** | Tests pass, but you must **choose the efficiency tier** (a judgment call). |
| **✎** | Needs grading — a written/manual item the app can't score. |
| **·** | No evidence yet (not built, or nothing to read). |
| **12** (a number) | A **recorded grade** from `class-report.csv`, colored by tier (red = 0, green = full marks, neutral = partial). |

The **Total** column shows the recorded total `/ max` once graded, else `—`.

The **Status** column is a quick health badge for the whole submission:

| Badge | Meaning |
|---|---|
| **No submission** | No `.sln` — the student hasn't pushed work. |
| **No compile** | Submitted but didn't build (no `test.out`). |
| **Not pushed** | Built, but `test.out` shows `Total commits: 1` — work wasn't pushed. |
| **Tests failing** | Built and ran; some/all tests fail. |
| **Tests pass** | All tests pass. |
| **Built** / **Built — review** | Console weeks: it ran; output needs your eyes. |
| **Submitted** | A `.sln` exists but it hasn't been built yet. |

> Hover any criterion column header or cell for a tooltip with the full criterion label, type,
> max points, and which tests it maps to.

*(For weeks with no rubric defined, the table falls back to a simpler five-column view:
Student · Status · Tests · Commits · Score.)*

### 4. The student detail drawer

**Click any row** to open a drawer on the right with that student's full picture:

- **Header meta** — the status badge, tests passing (e.g. `8/10 passing`), and commit count.
- **Per-student action buttons** (see below).
- **Rubric breakdown** — each criterion with its status, any `passed/total` test note, and the
  rating text for the score it earned.
- **Comment** — the teacher comment from `class-report.csv` (or "Not graded yet").
- **Evaluation notes** — the relevant slice of `test_evaluation.md`, rendered.
- **Raw evidence** — an expandable block with the actual `test.out` / `run.out` contents.

Close the drawer with its **Close** button, the **Esc** key, or by clicking anywhere outside it.
Clicking a different row switches the drawer to that student.

### 5. Action buttons (these run the grading scripts)

On the right of the toolbar:

| Button | What it runs | Notes |
|---|---|---|
| **↻ Refresh clones** | `git pull` on every student repo for this week | Catches late pushes. |
| **Build & test** *(nunit)* / **Build & run** *(console)* | `testAll.sh` / `runAll.sh` over the section | Disabled for written weeks. |
| **force** (checkbox) | Makes Build **re-run from scratch** | Deletes existing `run.out` / `test.out` first, so everyone is rebuilt. Off by default (already-built students are skipped). |

Inside the **detail drawer**, the same actions exist for a single student:

| Button | When it's available | What it does |
|---|---|---|
| **↻ Re-pull** | The repo is already cloned | `git pull` just this student. |
| **⤓ Clone** | Nothing cloned yet | `git clone` this student's repo for the week. |
| **▶ Build & test / run** | A submission exists | Rebuilds **only** this student (clears their results first). |

**Every** script action asks for confirmation before running — there are no silent bulk operations.

### 6. The run console

When you trigger any action, a console panel appears and **streams the script's output live**:

- A **status pill**: `running` → `done` (success) / `failed` / `stopped`.
- **Elapsed time** and a line count.
- **Stop** — cancels a running job. **Close** — dismisses the panel (enabled once finished).

The console polls for new output a few times a second. If you **reload the page while a job is
running**, the dashboard reconnects to it automatically. When a job finishes, the table refreshes so
new results (or a freshly cloned repo) show up immediately.

### 7. Viewing the reports

Two buttons on the left of the toolbar (enabled only when the files exist):

- **View class report** — renders `class-report.csv` as a table.
- **View evaluation notes** — renders `test_evaluation.md` as formatted markdown.

Both open in an overlay with its own **Close** button.

---

## The Admin page

Three stacked cards: **Rosters & semester**, **Storage cleanup**, and (when opened) a details panel.

### Semester

- **Active prefix** — the semester code that leads every folder/repo name (e.g. `s26` = Spring
  2026; `w`/`s`/`f` + two-digit year). A live pill shows **ok / warning / error** as you type.
- **Save semester** — writes it to `config.json`. A non-canonical value warns but is allowed.
- **Detected on disk** — chips for semester prefixes already present in `grading/`; click one to
  fill the field.
- **Org line** — confirms the org in `config.json` matches the one hard-coded in `getRepos.sh`, and
  **warns loudly** if they differ (your clones would come from a different org).

### Rosters

A table of every configured section: **Label · File · Rows · Status**, where Status is a pill —
`ok`, `N warning(s)`, `N error(s)`, or `missing file`. Per-row buttons:

| Button | What it does |
|---|---|
| **Details** | Opens the roster validation report (see below). |
| **Scaffold** | Creates the empty `grading/<prefix>-prove-NN-<section>/` folders for every week of the active semester — no cloning, never deletes. Shows what was created vs. already existed. |
| **Edit** | Opens an inline editor of the CSV. **Save** validates first (errors block the save), writes a timestamped `.bak` backup, then saves. |
| **Remove** | De-registers the roster from `config.json` only — **the CSV file stays on disk**. |

**+ Add roster** reveals fields for a label, slug, and (optional) CSV filename to register a new
section.

### Roster check (the Details output)

A validation report for one roster:

- A summary line of pills: **errors / warnings / ok**, plus the student count, filename, and the
  detected naming convention.
- A per-row table: **line # · Folder · GitHub · Status · Issues**, listing exactly what's wrong on
  each line (duplicates, bad GitHub usernames, inconsistent name shapes, stray header rows, etc.).

See [`NAMING.md`](../NAMING.md) for the rules these checks enforce.

### Storage cleanup

Click **Scan storage** to inventory `grading/` disk usage, grouped by semester:

- Each group shows its folder count and total size. The **active semester is marked
  "protected"** and cannot be deleted. Stray folders that don't match the naming scheme are grouped
  under **Unrecognized**.
- **Delete folder** / **Delete semester** remove old clones to reclaim space. Deletion is
  **permanent and confirm-gated**, and the active semester is always blocked.

---

## What it changes on disk (safety summary)

| Action | Effect |
|---|---|
| Browsing, status, reports, roster checks | **Read-only.** |
| Refresh / Build / Clone / Re-pull | Runs the existing scripts (`pullAll.sh`, `testAll.sh`, `runAll.sh`, `getRepos.sh`, `scaffold.sh`) — writes only into `grading/`. |
| Save semester / Save roster / Add / Remove | Edits `config.json` or a roster CSV, always writing a `.bak` backup first. |
| Storage cleanup | Permanently deletes selected `grading/` folders (active semester protected). |

It never touches `solutions/`, `assignment-templates/`, or the scripts themselves.
