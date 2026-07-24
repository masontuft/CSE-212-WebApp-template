# CSE 212 Grading Web App — Plan

A local, friendly UI for John Milius's CSE 212 TA grading workflow (BYU-Idaho, Spring 2026).
This document is the reference for what we are building and why.

## Guiding constraints

- **Non-destructive.** Everything that already exists in the repo (the `*.sh` scripts,
  `prove-NN/`, `grading/`, `agents/`, rosters, `word-converter/`, etc.) stays exactly
  as-is and keeps working. This app is **purely additive** and lives entirely inside
  `app/`. It only ever **reads** the existing `grading/` folders.
- **Local only.** Runs on `localhost`, launched with one command. No deployment, no cloud.
- **Thin over data.** The UI renders structured status derived from the existing folder layout.
  It does not re-implement grading logic.

## Why a local web app

A dashboard removes the need to remember which of ~14 scattered bash scripts to run, in what
order, for which week — and gives an at-a-glance view of class state (who submitted / compiled /
pushed / is graded) that today requires running `showTests.sh` and eyeballing the output.

**Stack: Python + Flask (single local app).** Chosen because the `anthropic`, `python-docx`,
and `pypdf` packages are already installed and permissioned (`.claude/settings.local.json`), so
the same app can later (a) shell out to the existing fetch/build/test scripts and (b) run the
grading agent directly via the Anthropic SDK — no copy-paste.

## Current workflow (what we're wrapping)

| Stage | Existing tool(s) | Produces |
|---|---|---|
| 0. Semester setup | `inviteToOrg.sh`, `invite_members.sh` | students in GitHub org |
| 1. Clone submissions | `getRepos.sh <assignment> <roster>` | `grading/<assignment>-<roster>/<Student>/` |
| 2. Refresh | `fetchAll.sh`, `pullAll.sh` | updated clones |
| 3. Patch (some weeks) | `fix4/fix10/fix14/fixfinal.sh`, `limitTests.sh` | teacher tests overlaid, timeouts capped |
| 4. Build + verify | `runAll.sh` (`run.out`), `testAll.sh` (`test.out` + `Total commits: N`) | evidence files |
| 5. Inspect | `showTests.sh` | console dump per student |
| 6. Grade | Claude + `wN-instructions.md` rubric / `cse212_grading_agent` | `test_evaluation.md` + `class-report.csv` |
| 7. Enter into Canvas | `Bookmarklets.js`, `mvAssignmentFromGithubToCanvas.sh` | grades in LMS |

### On-disk layout the app reads

```
grading/<semesterPrefix>-prove-<NN>-<rosterSlug>/
  <StudentName>/
    *.sln                 -> submitted (absent => no submission, score 0)
    test.out             -> compiled  (absent => does not compile)
                            contains "Total commits: N" (N==1 => not pushed)
                            lines prefixed ✅ / ❌ => per-test pass/fail
  class-report.csv       -> per-student scores + teacher comment (after grading)
  test_evaluation.md     -> rubric summary + per-student notes (after grading)
```

Roster slug = the roster CSV filename without `.csv` (e.g. `kay_roster.csv` -> `kay_roster`,
`comeau-roaster.csv` -> `comeau-roaster`). This matches `getRepos.sh`'s `"$1-${2%%.*}"`.

## The grading agent (already in the repo)

`agents/cse212_grading_agent.json` (+ `.md`) is a complete LLM agent spec: it fetches the
assignment URL to derive the rubric, reads `test.out` / response docs / code, applies the special
cases (no `.sln` -> 0, no `test.out` -> "does not compile", `Total commits: 1` -> "not pushed"),
and writes `class-report.csv` + `test_evaluation.md`. Today it is hand-invoked and aimed at
`.docx`. The web app will eventually wire it as the "Run grading" button (via the Anthropic SDK
or a Claude Code skill), pointed at `.md`.

## docx -> md migration (separate, small)

Next semester all Prove written-response docs should be `.md`, not `.docx`. Only the early weeks
still use docx (W01, plus Canvas-downloaded W02/W03); W05+ already use committed
`NN-prove-response.md`. Migrating retires `word-converter/` and the separate Canvas-download path.
This is partly an upstream change (student-facing assignment instructions) and is tracked
independently from this app.

## Status snapshot (last updated 2026-06-16)

**Done:** Phases 0–2.5 **and the first slice of Phase 3 (action buttons)**. The dashboard runs
locally (`python app.py` → http://127.0.0.1:5000), scans the existing `grading/` folders, and
renders **rubric-driven** status: dynamic per-criterion columns, auto-status for test-backed
criteria, verification-style branching (nunit / console / written), positional CSV-to-criteria
join, per-student drill-down, and the class-report / evaluation viewers. Verified against real
W01/W02/W04/W05/W07 data.

Phase 3 now wires two **class-level** buttons — **Refresh clones** (`pullAll.sh`) and **Build &
test / Build & run** (`testAll.sh` / `runAll.sh`, picked by verification; disabled on written
weeks) plus a **force** toggle — to a background job runner (`jobs.py`) that streams combined
stdout to a live console panel (poll `/api/job/<id>?since=N`) and auto-refreshes the table on
completion. One job at a time; a confirm dialog gates builds; Stop is best-effort. Verified
end-to-end on W01 (all `test.out` present → `testAll.sh` skip-all, no rebuilds, rc 0) over HTTP
and through the UI.

**Per-student actions** live inside the student detail panel (hidden until a row is opened, so no
row clutter): **↻ Re-pull**, **⤓ Clone**, and **▶ Build & test / Build & run**, all confirm-gated.
Re-pull/Clone use `git` *directly* (no bash) via `jobs.py`'s `start_command` — Re-pull = `git pull`
in the student dir; Clone derives the repo from config + roster CSV
(`git@github.com:{org}/{prefix}-prove-{week}-{github}.git`) and clones into the (empty) folder.
**Build** rebuilds *only* that student by deleting their `run.out`/`test.out` then running the
normal folder script (`testAll.sh`/`runAll.sh`) — which skips everyone who still has evidence, so
exactly one student rebuilds with the canonical evidence format (no pipeline duplication).
Inapplicable buttons are disabled (Clone off when a `.sln` exists; Re-pull/Build off when nothing
is cloned; Build hidden on written weeks). On finish the table refreshes and the detail re-opens
with fresh status. Verified end-to-end: a real single-student rebuild of W01 BoamKaden rebuilt
**only** him (29 skipped, rc 0) and regenerated an **identical** `test.out` (8/8, idempotent);
plus endpoint guards and button states on W01 (nunit) / W02 (written) / W03 (empty). The real
networked `git pull`/`clone` is still the user's to run (SSH-dependent).

**Phase 3 environment facts (Windows, non-obvious — keep):**
- The repo `*.sh` scripts have **CRLF** line endings; cygwin/WSL/Git bash all error on the `\r`
  in `case`. The runner executes a **CR-stripped copy** in `app/.runtmp/` (originals
  untouched), run by a repo-relative path with `cwd=REPO_ROOT` so the scripts' `find`/`cd` behave
  identically. (`SHELLOPTS=igncr` via env does **not** work from a non-bash parent — don't retry it.)
- The first `bash` on PATH is **WSL** (`C:\Windows\System32\bash.exe`), which has `git` but **no
  `dotnet`** → real builds would fail under it. The runner pins to a **dotnet-capable Git bash**
  (`C:\Program Files\Git\bin\bash.exe`); override via `"bashPath"` in `config.json`. Git bash
  `uname` → `Windows` (MINGW), paths `/c/...`.

**Next step (sequenced from TODO.md):**
1. ~~Quick wins: confirm on *Refresh clones* (#6) + persistent selected-row highlight (#1).~~ **Done.**
2. ~~Phase 2.6 — UX & theming polish: side drawer (#1.1) + light/dark toggle + theme fix (#2).~~ **Done.**
3. ~~`todo_2.md` follow-up: drawer rework (no cram / don't cover the matrix) + click-outside-to-close.~~ **Done.**
4. ~~`NAMING.md` reference doc (#4, #3).~~ **Done** — written at the **repo root** (`../NAMING.md`),
   code-grounded, with a `Validator rules` section that specs the Phase 6 roster check.
5. ~~Phase 6a — Roster viewer + validator (read-only, #3).~~ **Done** — `/api/roster` + a
   *Check roster* panel that flags structural errors and style warnings per `NAMING.md`. Folder
   style uses **per-file consistency** (infers each roster's dominant shape; kay=PascalCase,
   comeau=underscore) so neither section is spam-flagged. Verified on both real rosters (31/30 ok).
6. ~~Phase 6b — Roster & config editing (read-write, #5 + todo_3 #1).~~ **Done** — Admin panel:
   semester-prefix rotation + roster edit/add/remove, validated, `.bak` before every write,
   org-vs-script drift flagged. Real config verified byte-identical after testing.
7. ~~Phase 6c — Semester scaffold (#5.1).~~ **Done** — per-roster **Scaffold** button + `scaffold.sh`
   create the empty `grading/{prefix}-prove-{week}-{slug}` folders without cloning.
8. ~~Phase 6d — folder cleanup (todo_3 #2).~~ **Done** — Storage cleanup card: inventory `grading/`
   by semester + delete old semesters / stray folders (active semester protected, strict path guards).
9. **Instructions viewer** (todo_3 #3) ← next.
10. Still outstanding from Phase 3: a full-class heavy-build acceptance run from the live app.

### Bug / polish backlog
- [x] **Confirm on every script action (TODO #6).** *Refresh clones* now confirms too
      (`runAction` in `app.js`), so every bash-script action is accident-guarded.
- [x] **Rubric theme inconsistency (frontend)** — *done in Phase 2.6 (#2).* The legend swatches
      now have backgrounds (the main offender) and `--accent-bg` was added so the needs-judgment
      swatch is tinted; light/dark both read correctly via the new toggle. If any pill/chip still
      looks off in a specific case, re-open with the exact element.
- [x] **First-load week defaulted to the last week (W10).** Now defaults to the first week (W01) in
      `static/app.js` (`init()` → `weekSel.value = CONFIG.weeks[0].week`).

## Roadmap (consolidated phases)

- [x] **Phase 0 — Scaffold.** `app/` + this plan + read-only Flask dashboard.
- [x] **Phase 1 — Config + status engine.** `config.json` (org, semester prefix, rosters, week
      registry) and a scanner that derives per-student state from the folder layout above.
- [x] **Phase 2 — Report viewing + drill-down.** `class-report.csv` renders as a table and
      `test_evaluation.md` renders as markdown in-app; clicking a student row opens a detail view
      with their per-rubric score chips, teacher comment, extracted evaluation notes, and raw
      `test.out` (`/api/student`).
- [x] **Phase 2.5 — Rubric-driven status.** `rubrics.json` (v2 — W01–W10, enriched from the live
      lesson pages + real `test.out` names) now drives dynamic per-criterion columns and richer
      status (auto-scored / needs-judgment / needs-grading per `type`). Implemented:
      - **New `/api/rubric?week=` endpoint** and a `rubric` block on `/api/status` + `/api/student`
        (criteria, points, ratings, verification) so the UI draws columns + tooltips from the rubric.
      - **Per-criterion auto-status** (`criterion_auto` / `criterion_status` in `app.py`): `test`
        criteria auto-score from the evidence file (`auto-pass` / `auto-partial` / `auto-fail`);
        `quality` criteria whose tests pass become `needs-judgment` (human picks the efficiency
        tier); `written`/`manual` become `needs-grading`; missing evidence → `no-evidence`. Verified
        on ungraded W01/W07 — e.g. W01 MultiplesOf→`auto-pass`, RotateRight→`needs-judgment`,
        Q1 plan→`needs-grading`.
      - **Verification-style branching** (`scan_student` takes the rubric): `nunit` reads `test.out`,
        `console` reads `run.out` (state `built — review`, no auto pass/fail), `written` has no
        compile/test state (state `submitted`, grade from the response doc). Verified W02 → all
        `needs-grading`, state `submitted`.
      - **Positional CSV join + header fix**: rubric-item columns join to criteria by position;
        Total/Comment are matched by **prefix** so W04's `Total (40)` / `Student` parse correctly
        (previously the exact-`total` match dropped W04 grades). `tests` mappings re-validated.
      - **Dashboard**: dynamic per-criterion column table (`renderHead`/`critCell`), a status
        legend, a verification pill, and a full per-criterion breakdown in the student detail panel
        (auto note + rating text + graded score). Legacy 5-column layout kept as the no-rubric
        fallback (e.g. W11–W14).
      - *Future agent output should emit each rubric `id` as the CSV header* so the join can become
        id-keyed instead of positional.
- [x] **Phase 2.6 — UX & theming polish** (from TODO.md #1, #1.1, #2). Done:
      - [x] **Persistent selected-row highlight** (#1): the clicked student row stays shaded (left
        accent bar via `tr.selected`) so you can tell who the open detail refers to after scrolling.
      - [x] **Side detail panel** (#1.1): the student detail is now a fixed right-side drawer
        (`#detail`, slides in via `drawerIn`), so it opens beside the table — no scrolling. Esc or
        Close dismisses it.
      - [x] **Manual light/dark toggle + theme-consistency fix** (#2 + the backlog item): a
        persisted toggle (`#theme-toggle` → `data-theme` on `<html>`, `localStorage cse212-theme`,
        default = OS via an inline no-flash `<head>` script). Theme fix: added `--accent-bg` and
        gave the legend swatches real backgrounds so they read like the graded swatch in both modes.
      - [x] **Drawer rework + click-outside-to-close (`todo_2.md` #1, #2).** The detail rubric rows
        were cramming/overlapping (label + long rating text fought on one line). Rebuilt each
        `.rubric-row` as a 2-col grid (label | score on top, notes wrap full-width below — `.rr-notes`
        in `critRow`), so text no longer overlaps at the 440px drawer width. To stop the drawer
        *covering* the matrix, wide screens (`min-width:1180px`) now reserve a gutter via
        `body.drawer-open { padding-right: calc(var(--drawer-w)+16px) }`; below that it overlays as
        before. Added a document `click` handler: clicking outside the drawer closes it, but row
        clicks (switch student) and in-drawer clicks are ignored. Verified by DOM measurement —
        table ends at x≈945, drawer starts at x≈985 (not covered); outside-click closes, row-click
        switches, inside-click + Esc behave; narrow fallback overlays; zero console errors.
- [~] **Phase 3 — Action buttons (shell-out).** Buttons that run the existing scripts
      (fetch/pull, build/test) for the selected week+roster and stream output. **Done:** class-level
      Refresh/Build/force + **per-student Re-pull/Clone/Build** (detail panel), streamed via
      `jobs.py` + polling; single-student rebuild verified on real W01 data. Remaining: full-class
      heavy-build acceptance run; surface stray build artifacts; Phases 4–5.
- [x] **Phase 4 — Grading agent button.** ~~Run `cse212_grading_agent` via the Anthropic SDK and
      show generated outputs for review before they're saved.~~ **Done** — "✨ Run grading" runs
      [`agents/grading_pipeline/`](../agents/grading_pipeline/) as a background job and stages
      `.proposed` reports for Approve/Discard review. Built with a FERPA de-identification gate
      (mask → leak-check → grade-by-pseudonym → unmask) and a minor build-error auto-fix step. Full
      write-up + what's verified vs. still untested: [`../ROADMAP.md`](../ROADMAP.md) Phase 4 section.
- [ ] **Phase 5 — Cross-week overview + Canvas hand-off.** Whole-semester grid; export aligned
      with the Bookmarklets/Canvas step.
- [x] **Reference — `NAMING.md`** (TODO.md #4, #3). Written at the **repo root** (`../NAMING.md`).
      One stable doc of the conventions: GitHub repo `{prefix}-prove-{week}-{github}`, grading folder
      `{prefix}-prove-{week}-{slug}`, per-student subfolder `{LastNameFirstName}`, roster CSV
      `LastNameFirstName,github`, evidence/output files, week ids — all derived from `config.json`.
      Ends with a `Validator rules` section that is the exact spec the Phase 6 roster validator enforces.
- [ ] **Phase 6 — Admin & semester setup** (TODO.md #5, #5.1, #3). The one part of the original
      workflow table the app doesn't wrap yet (Stage 0 setup). Sequenced so the safe read-only slice
      ships first:
      - [x] **6a — Roster viewer + validator** (#3, read-only): `GET /api/roster?roster=` +
        `validate_roster()` in `app.py`, surfaced by a *Check roster* button/panel (`showRosterCheck`
        in `app.js`). Structural problems are **errors** (≠2 columns, empty/duplicate folder or
        github, invalid GitHub username via `GITHUB_RE`); style problems are **warnings**. Folder
        style is checked by **per-file consistency**: it tallies each roster's folder shapes
        (`pascal` `BoamKaden` vs `underscore` `Hunter_Anderson`), picks the dominant, and warns only
        on the odd-one-out or an unrecognized shape — so kay (PascalCase) and comeau (underscore)
        both read clean. Verified: rule engine unit-tested (15 crafted rows, all levels as expected;
        odd-one-out + 'other' warn), live endpoint kay=31 ok / comeau=30 ok, unknown slug → error,
        UI panel renders with summary pills + inferred convention, zero console errors.
      - [x] **6b — Roster & config editing** (#5 + todo_3 #1, read-write): an **Admin** panel
        (`/api/admin*` + `showAdmin`/`renderAdmin` in `app.js`). Edits the **active semester prefix**
        (the rotation lever — todo_3 #1; live + server `validate_prefix`: error only on what breaks
        the scripts, warn on non-canonical, ok on `^[wsf]\d{2}$`), and **edit / add / remove**
        rosters (content editor reuses the 6a `validate_roster_lines`, blocks save on structural
        errors). Non-destructive: `backup_then_write` makes a timestamped `.bak` before overwriting;
        roster *remove* only de-registers from config (CSV stays). Script-faithful: shows
        **detected semesters** from `grading/` folder names (`s26-prove-…` → `s26`), and **flags**
        (never overrides) drift between `config.json` `org` and the org hardcoded in `getRepos.sh`
        (`script_org()`). Verified end-to-end: add/edit(+block on errors)/save(+`.bak`)/semester
        save(ok/warn/reject)/remove, real `config.json` restored byte-identical, UI renders + live
        pill, zero console errors. `.bak` files gitignored.
      - [x] **6c — Semester scaffold** (#5.1): a per-roster **Scaffold** button (admin page) creates
        the empty grading destination folders for the active semester **without cloning** — most
        student repos don't exist yet at setup time. New `scaffold.sh` (repo root) mirrors
        `getRepos.sh`'s naming (`grading/{prefix}-prove-{week}-{rosterNoExt}`), pure `mkdir -p`
        (additive + idempotent), runnable standalone (`bash scaffold.sh s26 kay_roster.csv`). The app
        runs it synchronously via `run_script_blocking` (jobs.py — same CR-strip + Git-bash trick as
        the streaming runner) behind `POST /api/admin/scaffold`, and shows created-vs-existing folders.
        Verified: endpoint created weeks 08–10 / reported 01–07 existing for kay; UI panel renders;
        idempotent re-run = 0 created; test folders cleaned up; zero console errors.
        (Cloning stays a separate, later step — `getRepos.sh` drops repos into these folders.)
      - [x] **6d — Folder cleanup** (todo_3 #2): a **Storage cleanup** card on the admin page.
        `GET /api/admin/grading` inventories `grading/` (grouped by semester prefix, with sizes via
        `dir_size`/`grading_inventory`); `POST /api/admin/cleanup {folders}` deletes them. Deletion is
        **Python with strict guards** (not a `rm -rf` script): only direct children of `grading/`
        (resolved-path parent check; names with separators/`..` rejected), and the **active semester
        is refused** server-side. UI groups by prefix — active shown "protected" (deletes disabled),
        non-active semesters get a *Delete semester*, strays a per-folder *Delete*; every delete is
        `confirm()`-gated. Verified: active-semester delete blocked, traversal/bad-names rejected,
        throwaway folder deleted (real 19 folders untouched), UI flow works, zero console errors.
- [ ] **Instructions viewer** (todo_3 #3): view a week's Prove instructions in-app instead of
      opening a browser. Each week already carries a `lessonUrl` in `config.json`; fetch + cache a
      local copy and add a "View instructions" button. (Separate from admin; slot near Phase 2/5.)

> Note: Proves W11–W14 are all the **final project**; rubric/handling is TBD and tracked
> separately. `rubrics.json` currently covers W01–W10.

The ordering principle: status data first, UI on top, then actions, then the agent. Building
action buttons before the config/status layer would bake in today's positional-arg fragility.

## File layout (this folder)

```
app/
  PLAN.md            <- this file
  README.md          <- how to run
  requirements.txt   <- Flask (anthropic etc. already installed)
  config.json        <- org, semester prefix, rosters, week registry, optional bashPath
  app.py             <- Flask app + status scanner + JSON API + action endpoints
  jobs.py            <- Phase 3 background job runner (CR-strip copy + stream)
  rubrics.json       <- per-week verification style + scoring criteria (W01–W10)
  .runtmp/           <- transient CR-stripped script copies (gitignored, auto-cleaned)
  templates/
    base.html        <- shared shell: <head> + no-flash theme + topbar nav (Dashboard | Admin)
    index.html       <- dashboard page (extends base) — route "/"
    admin.html       <- admin page (extends base) — route "/admin"
  static/
    style.css
    common.js        <- shared: $, getJSON/postJSON, escapeHtml/Attr, theme toggle (both pages)
    app.js           <- dashboard: cards + roster table + detail drawer + report viewer + jobs
    admin.js         <- admin page: semester rotation + roster edit/add/remove + per-roster Details
  .gitignore
```

**Two pages (multi-page, server-rendered).** `app.py` serves `/` (dashboard, `active_page=
"dashboard"`) and `/admin` (`active_page="admin"`); both extend `base.html`, which carries the
shared topbar nav. JS is split so each page loads only its logic plus `common.js`. The admin page
is fully **decoupled** from the dashboard DOM — `saveSemester`/roster writes just re-fetch
`/api/admin` (`refreshAdmin`); the dashboard reflects config changes on its next load since
`/api/status` reads config server-side per request. The old dashboard **Check roster** moved to the
admin page as a per-roster **Details** view (`showRosterDetails` → `/api/roster`).

## API contract (read-only, skeleton)

- `GET /api/config` -> the `config.json` (rosters + weeks for the dropdowns).
- `GET /api/status?week=05&roster=kay_roster` -> `{ exists, folder, summary, students[], hasReport }`
  where each student is `{ name, hasSln, hasTestOut, commits, passed, failed, state, graded,
  total, comment }` and `state ∈ {no-submission, no-compile, not-pushed, failing, pass, tested}`.
- `GET /api/report?week=05&roster=kay_roster&kind=csv|md` -> `{ exists, name, content }`.
- `GET /api/roster?roster=kay_roster` -> `{ slug, label, csv, exists, dominantShape, dominantLabel,
  rows[{ line, folder, github, level, errors[], warnings[] }], summary{ total, errors, warnings, ok } }`
  (Phase 6a roster validator; read-only — never writes the CSV).

### Action API (Phase 3, read-write)

- `POST /api/run` `{ action: "fetch"|"build", week, roster, force? }` -> a job snapshot
  `{ id, action, label, status, lines, nextSince, ... }`. 400 on invalid selection / written-week
  build; 409 if a job is already running.
- `GET /api/job/<id>?since=N` -> the snapshot with only `lines[N:]` (+ `nextSince`, `status`,
  `returncode`). `status ∈ {running, done, error, stopped}`.
- `GET /api/run/current` -> the most recent job (for reattaching after a page reload).
- `POST /api/run/stop` `{ jobId }` -> `{ stopped }` (best-effort terminate).
- `POST /api/student/action` `{ action: "pull"|"clone"|"build", week, roster, name }` -> a job
  snapshot. Re-pull needs an existing clone; Clone needs no `.sln` and the student in the roster
  CSV; Build needs a `.sln` on a non-written week (clears their evidence, runs the folder script).

### Admin API (Phase 6b, read-write)

Every write copies the prior file to a timestamped `.bak` first (gitignored); structural roster
errors block a save; the semester prefix only blocks on values that would break the scripts.

- `GET /api/admin` -> `{ org, scriptOrg, orgMatchesScript, prefix{value,level,issues},
  detectedSemesters[], rosters[{id,label,slug,csv,exists,summary}] }`.
- `POST /api/admin/semester` `{ value }` -> validates + writes `config.json`; 400 on an unsafe prefix.
- `GET /api/admin/roster-content?roster=` -> `{ slug, label, csv, exists, content }` (raw CSV text).
- `POST /api/admin/roster-content` `{ roster, content }` -> validates; 400 if any structural error,
  else writes the CSV (`.bak` first) and returns `{ saved, backup, validation }`.
- `POST /api/admin/roster-add` `{ label, slug, csv?, content? }` -> creates the CSV + registers it
  in `config.json`. `POST /api/admin/roster-remove` `{ roster }` -> de-registers it (CSV file stays).
- `POST /api/admin/scaffold` `{ roster }` -> runs `scaffold.sh` (synchronously, via
  `run_script_blocking`) to `mkdir` the active semester's `grading/{prefix}-prove-{week}-{slug}`
  folders for every configured week. Returns `{ scaffolded, prefix, roster, created[], existing[] }`.
  Additive/idempotent (no cloning, never deletes).
- `GET /api/admin/grading` -> `grading/` inventory: `{ activePrefix, totalBytes, groups[{ prefix,
  active, totalBytes, folders[{ name, sizeBytes, itemCount }] }] }` (groups sorted active → others →
  unrecognized). The recursive size walk runs here, so the UI loads it on demand.
- `POST /api/admin/cleanup` `{ folders: [name…] }` -> deletes those `grading/` subfolders.
  Guards: bare name only (no `/` `\` `..`), must be a direct child of `grading/`, and **never** the
  active semester. Returns `{ deleted: [{name, freedBytes}], blocked[], errors[], totalFreed }`.

## How to run

```powershell
cd app
python -m venv .venv ; .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python app.py
# open http://localhost:5000
```

## Decision log

- **Web app, Python/Flask, local only** — friendlier than the CLI; Python because the AI SDK is
  already available so the same process can later run the grading agent.
- **Additive & non-destructive** — keep all existing scripts/files usable as-is.
- **Status data before UI before actions** — the dashboard renders a derived status model; action
  buttons and the agent come after the read-only layer is solid.
- **docx -> md** tracked separately as a next-semester upstream change.
