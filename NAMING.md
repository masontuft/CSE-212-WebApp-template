# NAMING.md — CSE 212 grading conventions

The single reference for how everything in this grading workflow is named: roster CSVs,
GitHub submission repos, local grading folders, and the per-week output files. The
`app/` web app reads these names to find submissions, and the Phase 6 roster validator
enforces the rules in [Validator rules](#validator-rules).

**Source of truth for the variables below:** `app/config.json`
(`org`, `semesterPrefix`, `gradingDir`, `scriptsDir`, `rostersDir`, `rosters`, `weeks`).
Rolling to a new semester = bump `semesterPrefix` and swap the roster CSVs — every path
below is derived from those.

> **This shipped repo includes only the `sample_roster` section** (a synthetic demo, no real
> data). The `kay_roster` / `comeau-roaster` values used as examples below illustrate the TA's
> live workflow; they aren't present here.

| Variable | Meaning | Current value |
|---|---|---|
| `{org}` | GitHub org that owns the submission repos | `byui-cse-212` |
| `{prefix}` | `semesterPrefix` | `s26` |
| `{week}` | two-digit week id | `01`–`10` (`11`–`14` = final project, TBD) |
| `{slug}` | a roster's `slug` (folder-safe id) | `sample_roster` (live: `kay_roster`, `comeau-roaster`) |
| `{github}` | a student's GitHub username | per roster, column 2 |
| `{Folder}` | a student's submission folder name | per roster, column 1 |

---

## 1. Roster CSV

One file per section, in `rosters/` (the `rostersDir`), named from each roster's `csv` field in `config.json`.

- **Format:** `LastNameFirstName,github` — exactly **two columns, no header row**.
  - **Column 1 — `{Folder}`:** the student's folder name, reused verbatim as the per-student
    subfolder name. **Target convention:** last name immediately followed by first name in
    PascalCase, no separator (e.g. `BoamKaden`, `DeWittLuce`).
  - **Column 2 — `{github}`:** the student's GitHub username, used to build the clone URL.
- One row per student.

> **Two folder shapes exist in practice.** `kay_roster.csv` follows the target above
> (`BoamKaden`); `comeau-roaster.csv` uses **underscore-separated** first-to-last names
> (`Hunter_Anderson`, `Ryan_Lawrence_Bierman`). The validator can't see name *order* from the
> string, so it enforces **per-file consistency** — it infers each roster's dominant shape and
> only warns on a row that breaks its own file's pattern, not on the shape itself.

```
BoamKaden,kboam
DeWittLuce,ldewitt
```

> **Known wart:** the Comeau file is `comeau-roaster.csv` (slug `comeau-roaster`) — the
> "roaster" misspelling is intentional-by-now; renaming it would break existing paths and
> the `config.json` slug. Leave it.

## 2. GitHub submission repo

Each student's work for a week lives in its own repo under the org:

```
git@github.com:{org}/{prefix}-prove-{week}-{github}.git
```

Example: `git@github.com:byui-cse-212/s26-prove-05-ldewitt.git`

Cloned over **SSH**, so the TA's configured SSH keys/`known_hosts` are what authenticate
(this is what the web app's per-student **Clone** does, and what `getRepos.sh` does in bulk).

## 3. Local grading folder (gitignored)

Bulk clones land one level under the repo, in a per-week, per-section folder:

```
{gradingDir}/{prefix}-prove-{week}-{slug}/
```

Example: `grading/s26-prove-05-kay_roster/`

Inside it, **one subfolder per student, named exactly `{Folder}`** (roster column 1):

```
grading/s26-prove-05-kay_roster/
  BoamKaden/        <- a clone of s26-prove-05-kboam
  DeWittLuce/       <- a clone of s26-prove-05-ldewitt
  class-report.csv  <- written at the folder root (all students)
  test_evaluation.md
```

## 4. Evidence files (inside a student subfolder)

Produced by the build/run scripts; the dashboard reads them to derive status. Which file a
week uses is its `verification` style in `rubrics.json` — not encoded in the name:

| File | Weeks (verification) | Holds |
|---|---|---|
| `test.out` | `nunit` | per-test pass/fail lines + `Total commits: N` |
| `run.out` | `console` | program stdout to compare against expected output |
| *(none)* | `written` | no compile; grade comes from the response doc |

Absence of a `.sln` in the subfolder = "no submission". `Total commits: 1` in `test.out` =
changes weren't pushed.

## 5. Output files (written at the grading-folder root)

One set per week, covering every student in that section:

- **`class-report.csv`** — one row per student. Columns:
  `StudentName, <one column per rubric item, in rubric order>, Total, Comment`. Each rubric-item
  column header should match the criterion `id` in `rubrics.json` (the dashboard's join key).
- **`test_evaluation.md`** — per-student evaluation notes (markdown), one `## {Folder}` block each.

## 6. Week ids

Two-digit strings `01`–`10` everywhere (folder names, repo names, `config.json`, `rubrics.json`).
`11`–`14` are the **final project**; their rubric/handling is still TBD and tracked separately.

## 7. Semester prefix `{prefix}`

The rotation lever for the whole workflow — it leads every repo name and grading folder
(`{prefix}-prove-{week}-…`). **Canonical form: a season letter + 2-digit year** — `w` (Winter),
`s` (Spring), `f` (Fall) — e.g. `w26`, `s26`, `f26`. Regex: `^[wsf][0-9]{2}$`.

The scripts treat the prefix as an **opaque passthrough** (`dir=$1` in `getRepos.sh`, `pullAll.sh`,
`runAll.sh`, `testAll.sh`) — they neither parse nor enforce it, so the canonical form is a *human*
convention, not a script requirement. A stale `fa24-prove-01` example survives in a `getRepos.sh`
comment; that two-letter style is legacy. Rolling semesters = change `semesterPrefix` in
`config.json` (the Admin panel does this) and swap the roster CSVs.

---

## Validator rules

What the Phase 6 roster validator should check when a roster CSV is loaded/edited. **Errors**
block; **warnings** are advisory.

- **Error** — a non-empty, non-comment line that does not have exactly **2** comma-separated fields.
- **Error** — empty `{Folder}` or empty `{github}`.
- **Error** — duplicate `{Folder}` within the file (would collide on disk).
- **Error** — duplicate `{github}` within the file (two students mapped to one repo).
- **Error** — `{github}` not a valid GitHub username: `^(?=.{1,39}$)[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*$`
  (1–39 chars, alphanumeric or single hyphens, no leading/trailing hyphen, no doubled hyphens).
- **Warning** — `{Folder}` has an *unexpected shape* — neither PascalCase-concatenated
  (`BoamKaden`) nor underscore-separated capitalized tokens (`Hunter_Anderson`).
- **Warning** — `{Folder}`'s shape **differs from the rest of its own roster** (the odd-one-out;
  e.g. a lone `Boam_Kaden` in an otherwise-PascalCase file). Per-file consistency, not a single
  canonical order — see the note in §1.
- **Warning** — a trailing comma / 3rd column, or a stray header row (`Student`, `name`, …).

**Semester prefix** (checked when editing `config.json` in the Admin panel):

- **Error** — empty, or contains characters unsafe in a folder/repo name (anything outside
  `[A-Za-z0-9._-]`) — this would actually break the scripts' paths.
- **Warning** — non-empty and path-safe but not canonical `^[wsf][0-9]{2}$` (e.g. legacy `fa24`).
  The scripts accept it; it just breaks the convention.
