# Bug & Cleanup Findings — CSE 212 Grading Workspace

A code-review pass over the grading dashboard (`app/`), its job runner, the frontend JS, and the
bash scripts the app shells out to. **This is a findings list for a planning agent**, not a set of
applied fixes. Each item has a location, what's wrong, the impact, and a suggested direction — but
severities are my assessment and should be re-validated before scheduling work.

**Reviewed:** `app/app.py`, `app/jobs.py`, `app/static/{app,admin,common}.js`,
`scripts/{pullAll,testAll,runAll,getRepos,scaffold,fix4,fix10,fix14,fixfinal}.sh`, `app/rubrics.json`.
Date: 2026-06-18 (immediately after the folder reorg).

## Severity legend

- **HIGH** — produces wrong grades, or can wedge/hang the tool.
- **MEDIUM** — wrong behavior in plausible cases, security inconsistency, or resource issue.
- **LOW** — edge case, fragility, cosmetic, or performance.

## Summary

| ID | Sev | Area | One-liner |
|----|-----|------|-----------|
| B1 | HIGH | backend | CSV grades joined to rubric criteria **by column position** — silent misalignment |
| S1 | HIGH | scripts | `runAll.sh` 30s timeout too short for a cold `dotnet build` → false "No compile" |
| S2 | HIGH | scripts | `testAll.sh` has **no timeout** on Windows/Linux → a hanging test blocks the whole job forever |
| A1 | MED | backend | Read endpoints skip the `valid_selection`/name guards → path traversal + inconsistency |
| D1 | MED | jobs | **Stop** doesn't kill child processes (dotnet/git keep running) |
| C1 | MED | backend | Test matching uses `startswith` — collision-prone prefix grouping |
| S3 | MED | scripts | `testAll.sh` builds/tests each student ~3× — very slow on big sections |
| E1 | LOW | jobs | Finished jobs never evicted (unbounded memory) |
| F1 | LOW | frontend | Client polls forever if the job disappears (e.g. after a server restart) |
| I1 | LOW | backend | `extract_eval_section` needs an exact-name heading; annotated headings show no notes |
| J1 | LOW | backend | Total/Comment columns detected by `startswith` — can mis-claim a rubric column |
| K1 | LOW | backend | Scaffold runs outside the single-job lock — can overlap a running build |
| M1 | LOW | scripts | `rm` without `-f` in `testAll.sh` → spurious errors when files are absent |
| P1 | LOW | backend | `resolve_bash` silently falls back to WSL bash → CRLF/`dotnet` breakage |
| H1 | LOW | backend | `parse_evidence` may double-count decorative ✅/❌ summary lines |
| N1 | LOW | scripts | Leftover `pwd` debug line in `testAll.sh` |

---

## HIGH

### B1 — CSV grades are joined to rubric criteria by column position
**Where:** `app/app.py` — `load_report()` (lines ~165–202) and `build_criteria()` (lines ~270–289).
**What:** `load_report` treats every CSV column except name/Total/Comment as a rubric item *in file
order*; `build_criteria` then maps `report_items[idx]` to `rubric.criteria[idx]` positionally. There
is no matching by name/id between the CSV header and the rubric.
**Impact:** If a week's hand-authored `class-report.csv` lists its columns in a different order than
`rubrics.json` (or omits/adds a column), the dashboard attaches each recorded grade to the **wrong
criterion** — and shifts everything after a missing column — with no warning. Wrong per-criterion
scores in the matrix and the student drawer.
**Direction:** Match CSV item columns to rubric criteria by a stable key (criterion `label`/`id` vs.
CSV header), falling back to positional only when headers are unrecognized; warn on count mismatch.

### S1 — `runAll.sh` 30-second timeout is too short for a cold build
**Where:** `scripts/runAll.sh` line ~49 (`timeout 30 bash -c "runProgram ..."`); same 30s in the Mac
branch line ~47.
**What:** Console weeks (W01–W09) do `dotnet build && dotnet run` under a 30s cap. A first/cold
build of a .NET project routinely exceeds 30s, so the student is killed before `run.out` is written.
**Impact:** Students who actually compile show up as **"No compile"** — false negatives that look
like the student failed to submit working code. Intermittent and machine-speed-dependent, so it's
easy to miss.
**Direction:** Raise the console timeout (match `testAll.sh`'s 360s, or make it configurable), and/or
build once before timing the run.

### S2 — `testAll.sh` has no timeout on Windows/Linux
**Where:** `scripts/testAll.sh` lines ~47–52. Only the **Mac** branch wraps the run in `gtimeout 360`;
the non-Mac branch calls `testProgram ... ` directly (no `timeout`, not backgrounded).
**What:** A student submission with an infinite loop or a hanging test will never be killed on
Windows/Linux.
**Impact:** One bad submission **hangs the entire job**; because the runner streams that process, the
dashboard job stays "running" forever and the single-job lock blocks all other actions until the
server is restarted.
**Direction:** Wrap the non-Mac branch in `timeout` too (Git Bash ships `timeout`), mirroring the Mac
path; surface a per-student timeout line in the output.

---

## MEDIUM

### A1 — Read endpoints don't validate week/roster/name (traversal + inconsistency)
**Where:** `app/app.py` — `api_status` (~395), `api_student` (~447), `api_report` (~488) build paths
from raw query params (`week_folder(cfg, week, slug)`, `folder / name`). Compare `api_run` (~957
`valid_selection`) and `api_student_action` (~1024) which **do** sanitize.
**What:** `slug`/`week`/`name` flow into filesystem paths with no allow-list check and no
`/`,`\`,`..` rejection. e.g. `name=../../something` makes `stu_dir` escape the grading folder; the
endpoint then reads `stu_dir/test.out` etc.
**Impact:** Read-only file disclosure outside `grading/`, and inconsistent trust rules across
endpoints. Low real-world risk (the server binds `127.0.0.1`), but it's a latent vuln and a clear
inconsistency.
**Direction:** Run `valid_selection(cfg, week, slug)` on the read endpoints too, and apply the same
`name` guard used in `api_student_action`.

### D1 — "Stop" doesn't terminate child processes
**Where:** `app/jobs.py` `JobRunner.stop()` lines ~137–150 (`proc.terminate()`).
**What:** Jobs launch `bash`, which spawns `dotnet`/`git` children. `terminate()` signals only the
bash wrapper; on Windows there's no process-group/`taskkill /T`, so the grandchildren keep running.
**Impact:** Pressing **Stop** marks the job stopped in the UI while builds/pulls continue in the
background (CPU, file locks, possibly writing `test.out` after "stop").
**Direction:** Launch with a new process group (`start_new_session=True` / `CREATE_NEW_PROCESS_GROUP`)
and kill the group, or `taskkill /T /F` the PID tree on Windows.

### C1 — Test-name matching via `startswith` is collision-prone
**Where:** `app/app.py` `criterion_auto()` line ~231: `matched = [n for n in results if any(n.startswith(p) for p in tests)]`.
**What:** Prefix matching is intentional (e.g. `["TestPriority"]` is meant to gather
`TestPriority1..N`), but it has no guard against one criterion's prefix being a prefix of another, or
single-digit numbering once a suite reaches ≥10 tests (`TestX1` also matches `TestX10..19`).
**Impact:** Not firing in the current `rubrics.json` (per-week prefixes are distinct and counts are
small), but a future rubric/test-rename can silently double-count tests into the wrong criterion.
**Direction:** Match on exact names or a documented delimiter (e.g. `TestPriority` + boundary), or
list explicit test names per criterion. At minimum, document the prefix contract.

### S3 — `testAll.sh` builds/tests each student ~3 times
**Where:** `scripts/testAll.sh` line ~31: `dotnet build ... && dotnet test -t | ... | grep -f - <(dotnet test -v=d ...)`.
**What:** Per student it runs `dotnet build`, then `dotnet test -t` (list), then `dotnet test -v=d`
(run) — roughly triple the necessary work.
**Impact:** Large sections take far longer than needed; combined with S2 (no timeout) this stretches
the wedge window.
**Direction:** Run tests once with a structured output (e.g. `dotnet test --logger trx` or `-v=q`
parsed once) instead of the list + detailed double-run.

---

## LOW

### E1 — Finished jobs are never evicted
**Where:** `app/jobs.py` `JobRunner._jobs` (dict grows in `_launch`, never trimmed).
**Impact:** Unbounded memory over a long-lived server; negligible per job but never reclaimed.
**Direction:** Cap retained jobs (e.g. keep last N) or drop on completion after the client reads.

### F1 — Client polls forever when a job vanishes
**Where:** `app/static/app.js` `pollJob()` (~570–586): on `{exists:false}` it `return`s without
clearing the interval.
**Impact:** If the server restarts mid-job, `/api/job/<id>` 404s and the browser keeps polling every
700ms indefinitely.
**Direction:** On `!job.exists`, clear the timer and reset the console to an "interrupted" state.

### I1 — `extract_eval_section` requires an exact-name heading
**Where:** `app/app.py` line ~212: `^#{2,3}\s+<name>\s*$`.
**Impact:** If `test_evaluation.md` annotates headings (e.g. `## BoamKaden — 92/100`), the student
drawer shows no evaluation notes even though they exist.
**Direction:** Match a heading that *starts with* the name (allow trailing annotation), still bounded
by the next heading.

### J1 — Total/Comment column detection via `startswith`
**Where:** `app/app.py` `load_report()` lines ~185–186 (`h == "total" or h.startswith("total")`,
same for comment).
**Impact:** A rubric item column whose header starts with "total"/"comment" would be misclassified as
the Total/Comment column (and dropped from the rubric items).
**Direction:** Prefer exact match; only fall back to prefix if no exact column exists; ignore once one
is found.

### K1 — Scaffold bypasses the single-job lock
**Where:** `app/app.py` `api_admin_scaffold` (~825) calls `run_script_blocking` directly rather than
through `RUNNER`.
**Impact:** A scaffold can run concurrently with a streaming build job (no `is_busy()` guard). Low —
scaffold only makes directories and is fast.
**Direction:** Either route it through the runner or check `RUNNER.is_busy()` first.

### M1 — `rm` without `-f` in `testAll.sh`
**Where:** `scripts/testAll.sh` line ~23 (`rm test.out` on force) and ~35 (`rm build.* test.err`).
**Impact:** When the target files don't exist (e.g. force re-run with no prior output, or a build that
produced no `test.err`), `rm` prints errors to stderr — noise that can surface in the console panel.
**Direction:** Use `rm -f` for the idempotent cleanups.

### P1 — `resolve_bash` silently falls back to WSL/`PATH` bash
**Where:** `app/app.py` `resolve_bash()` lines ~44–51 (`shutil.which("bash")` fallback).
**Impact:** If Git-for-Windows bash isn't at the probed paths, it falls back to whatever `bash` is on
PATH — often WSL bash, which lacks `dotnet` on PATH and chokes on CRLF — with no runtime warning.
**Direction:** If only a non-Git bash is found, surface a clear error/warning in the UI rather than
running and failing opaquely.

### H1 — `parse_evidence` may double-count decorative pass/fail lines
**Where:** `app/app.py` `parse_evidence()` lines ~147–158.
**Impact:** Lines that aren't `Passed <name>` / `Failed <name>` but still start with ✅/❌ (e.g. a
summary banner) increment pass/fail counts via the `elif startswith` branch.
**Direction:** Only count lines that match `TEST_RE`; drop the bare-glyph `elif`, or make it stricter.

### N1 — Leftover debug `pwd` in `testAll.sh`
**Where:** `scripts/testAll.sh` line ~51 (`pwd` after the non-Mac `testProgram` call).
**Impact:** Cosmetic — prints the working directory into the job output.
**Direction:** Remove.

---

## Notes for the planning agent

- **Quick wins** (low risk, high clarity): M1, N1, F1, I1, J1, H1.
- **Most impactful** (grade correctness / tool stability): **B1, S1, S2**, then A1 and D1.
- The scripts are intentionally kept close to their original form (see the project's
  "keep close to original scripts" principle) — prefer minimal, surgical script edits over rewrites.
- `app/` is currently **untracked in git**; none of these files are committed yet. Decide tracking
  before/with any fix PR.
