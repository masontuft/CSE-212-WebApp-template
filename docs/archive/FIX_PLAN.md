# Fix Plan — CSE 212 Grading Workspace

Deployable remediation plans for the findings in [`BUGS.md`](BUGS.md). Each section is
**self-contained**: it names the file(s), gives the exact change (current → replacement), and how to
verify. A developer agent can apply them one at a time and in any order, except where "Depends on"
is noted. (If you prefer one file per bug, split each `##` section into its own `.md`.)

## How to apply

- All paths are relative to the repo root. The web app is `app/`, scripts are `scripts/`.
- Use exact-string replacement: the "Current" block matches the file today; replace it with "New".
- After each change, run the relevant **Verify** step. The end of this doc has a **global
  verification** routine that exercises everything at once.
- `app/` is **untracked in git** today — decide tracking before committing fixes.

## Suggested order

1. **Quick, low-risk:** N1, M1, F1, I1, J1, H1, K1, E1.
2. **High-impact correctness/stability:** B1, S1, S2, then A1, D1.
3. **Heavier / needs validation:** C1, S3, P1.

---

# HIGH

## B1 — Match CSV grades to rubric criteria by label, not position

**File:** `app/app.py` (`build_criteria`, ~line 270).
**Goal:** stop attaching recorded grades to the wrong criterion when a `class-report.csv`'s column
order differs from `rubrics.json`. Match by normalized label; fall back to positional (current
behavior) only when no label match exists, so this never regresses.

**Add** a helper just above `build_criteria`:

```python
def _norm_label(s):
    """Normalize a column/criterion label for matching: lowercase, drop a trailing ' - …' or ' (…' qualifier."""
    s = (s or "").strip().lower()
    for sep in (" - ", " ("):
        if sep in s:
            s = s.split(sep, 1)[0].strip()
    return s


def _grade_for(crit, report_items, idx):
    """Recorded grade for a criterion: by label when possible, else positional (legacy fallback)."""
    if not report_items:
        return None
    want = _norm_label(crit.get("label"))
    if want:
        for it in report_items:
            if _norm_label(it.get("label")) == want:
                return it.get("value")
    return report_items[idx]["value"] if idx < len(report_items) else None
```

**Change** inside `build_criteria`:

```python
# Current
        grade = report_items[idx]["value"] if report_items and idx < len(report_items) else None
```
```python
# New
        grade = _grade_for(crit, report_items, idx)
```

**Verify:** open a week where you know the scores, confirm the matrix cells still show the right
grades. Construct a CSV with item columns reordered vs. the rubric and confirm grades now follow the
labels (before this fix they'd shift).

---

## S1 — Raise `runAll.sh` per-student timeout (30s is too short for a cold build)

**File:** `scripts/runAll.sh` (~lines 46–50).

```bash
# Current
  if [[ "${machine}" =~ ^Mac ]]; then
    gtimeout 30 bash -c "runProgram ${D} ${force}" &
  else
    timeout 30 bash -c "runProgram ${D} ${force}" &
  fi
```
```bash
# New  (match testAll.sh's budget; override via TIMEOUT env if desired)
  if [[ "${machine}" =~ ^Mac ]]; then
    gtimeout "${TIMEOUT:-360}" bash -c "runProgram ${D} ${force}" &
  else
    timeout "${TIMEOUT:-360}" bash -c "runProgram ${D} ${force}" &
  fi
```

**Verify:** with a fresh clone (no `bin/obj`), run
`bash scripts/runAll.sh grading/<a console week folder>` and confirm `run.out` is produced for
students whose build previously timed out (they no longer land in "No compile").

---

## S2 — Add a timeout to `testAll.sh` on Windows/Linux (and drop the debug `pwd`)

**File:** `scripts/testAll.sh` (~lines 47–52). Fixes the wedge **and** N1 in one edit.

```bash
# Current
  if [[ "${machine}" =~ ^Mac ]]; then
    gtimeout 360 bash -c "testProgram ${D} ${force}" &
  else
  testProgram ${D} ${force}
    pwd
  fi
```
```bash
# New
  if [[ "${machine}" =~ ^Mac ]]; then
    gtimeout "${TIMEOUT:-360}" bash -c "testProgram ${D} ${force}" &
  else
    timeout "${TIMEOUT:-360}" bash -c "testProgram ${D} ${force}" &
  fi
```

Note: this also makes the non-Mac path a contained subshell (so `testProgram`'s `cd` no longer
mutates the loop's shell) and parallelizes it like the Mac path — the existing
`((counter)) || wait` already throttles to 2 concurrent.

**Verify:** drop a submission with an infinite loop into a test folder, run
`bash scripts/testAll.sh grading/<nunit week folder>`, and confirm that student is killed after the
timeout and the script finishes (job no longer hangs forever).

---

# MEDIUM

## A1 — Validate week/roster/name on the read endpoints

**File:** `app/app.py` (`api_status` ~395, `api_student` ~447, `api_report` ~488). `valid_selection`
already exists (~line 957) and is safe to call from these (resolved at request time).

**`api_status`** — after the required-params check:
```python
# Current
    if not week or not slug:
        abort(400, "week and roster are required")

    rubric = week_rubric(week)
```
```python
# New
    if not week or not slug:
        abort(400, "week and roster are required")
    if not valid_selection(cfg, week, slug):
        abort(400, "Unknown week or roster.")

    rubric = week_rubric(week)
```

**`api_report`** — same insertion after its `if not week or not slug: abort(...)` line:
```python
    if not valid_selection(cfg, week, slug):
        abort(400, "Unknown week or roster.")
```

**`api_student`** — add both the selection check and a name guard:
```python
# Current
    if not week or not slug or not name:
        abort(400, "week, roster and name are required")
```
```python
# New
    if not week or not slug or not name:
        abort(400, "week, roster and name are required")
    if not valid_selection(cfg, week, slug):
        abort(400, "Unknown week or roster.")
    if "/" in name or "\\" in name or ".." in name:
        abort(400, "Invalid student name.")
```

**Verify:** `GET /api/student?week=01&roster=kay_roster&name=../../etc` now returns 400; a normal
student still loads. Confirm the dashboard is unaffected for valid selections.

---

## D1 — Make "Stop" kill the whole process tree

**File:** `app/jobs.py`. The launched `bash` spawns `dotnet`/`git`; `terminate()` only signals bash.

**Add** `import signal` to the imports at the top:
```python
# Current
import os
import subprocess
```
```python
# New
import os
import signal
import subprocess
```

**Change** the `Popen` in `_run` (~line 165) to start a new process group:
```python
# Current
            proc = subprocess.Popen(
                argv,
                cwd=job.cwd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
                encoding="utf-8",
                errors="replace",
            )
```
```python
# New
            popen_kwargs = {}
            if os.name == "nt":
                popen_kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
            else:
                popen_kwargs["start_new_session"] = True
            proc = subprocess.Popen(
                argv,
                cwd=job.cwd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
                encoding="utf-8",
                errors="replace",
                **popen_kwargs,
            )
```

**Change** `stop()` (~line 146) to kill the tree:
```python
# Current
            try:
                proc.terminate()
            except OSError:
                pass
```
```python
# New
            try:
                if os.name == "nt":
                    subprocess.run(
                        ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    )
                else:
                    os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
            except (OSError, ProcessLookupError):
                pass
```

**Verify:** start a Build on a section, hit **Stop**, then check Task Manager / `ps` — no orphaned
`dotnet` processes remain, and no new `test.out`/`run.out` appears after stopping.

---

## C1 — Assign each test to its most-specific criterion (kill prefix collisions)

**File:** `app/app.py` (`criterion_auto` ~224 and `build_criteria` ~270). Keeps intentional prefix
grouping (`"TestPriority"` → `TestPriority1..N`) but makes overlapping prefixes deterministic
(longest prefix wins) so a test can't be counted under two criteria.

**Change** `criterion_auto` to take the already-matched names instead of re-matching:
```python
# Current
def criterion_auto(crit, results, has_evidence):
    """Auto-evaluate a criterion from test results, or None when it isn't test-backed."""
    tests = crit.get("tests")
    if not tests:
        return None
    if not has_evidence:
        return {"tested": False, "noEvidence": True, "matched": 0}
    matched = [n for n in results if any(n.startswith(p) for p in tests)]
    if not matched:
        return {"tested": False, "matched": 0}
    npass = sum(1 for n in matched if results[n])
    total = len(matched)
```
```python
# New
def criterion_auto(crit, matched, results, has_evidence):
    """Auto-evaluate a criterion from its assigned test results, or None when not test-backed."""
    if not crit.get("tests"):
        return None
    if not has_evidence:
        return {"tested": False, "noEvidence": True, "matched": 0}
    if not matched:
        return {"tested": False, "matched": 0}
    npass = sum(1 for n in matched if results[n])
    total = len(matched)
```

**Change** `build_criteria` to precompute the assignment and pass it in:
```python
# Current
    crits = (rubric or {}).get("criteria", [])
    out = []
    for idx, crit in enumerate(crits):
        grade = _grade_for(crit, report_items, idx)
        auto = criterion_auto(crit, results, has_evidence)
```
```python
# New
    crits = (rubric or {}).get("criteria", [])
    # Assign each result test to the criterion with the longest matching prefix (most specific),
    # so overlapping prefixes never double-count.
    prefixes = [(i, p) for i, c in enumerate(crits) for p in (c.get("tests") or [])]
    assigned = {i: [] for i in range(len(crits))}
    for name in results:
        best = None  # (prefix_len, idx)
        for i, p in prefixes:
            if name.startswith(p) and (best is None or len(p) > best[0]):
                best = (len(p), i)
        if best is not None:
            assigned[best[1]].append(name)
    out = []
    for idx, crit in enumerate(crits):
        grade = _grade_for(crit, report_items, idx)
        auto = criterion_auto(crit, assigned[idx], results, has_evidence)
```

(Note: this section assumes B1's `_grade_for` is in place; if applying C1 alone, keep the existing
`grade = ...` line unchanged.)

**Verify:** open a W10 section (Priority/PhoneSwitch) and confirm per-criterion pass counts match the
raw `test.out`. Add a temporary criterion with a prefix that is a substring of another and confirm
each test counts once, under the longer prefix.

---

## S3 — Stop `testAll.sh` from building/testing each student ~3×

**File:** `scripts/testAll.sh` (~line 31). Currently runs `dotnet build`, then `dotnet test -t`
(enumerate), then `dotnet test -v=d` (run) — triple work.

> **Caution:** the dashboard parser depends on the exact `test.out` line format
> (`<glyph>  Passed <TestName> …` / `… Failed …`, matched by `TEST_RE`). Any change here MUST keep
> that format byte-compatible. Validate against a known-good `test.out` before rolling out.

**Applied (validated against `solutions/prove-10`):** keep the `dotnet build &&` gate (so a
non-compiling student still produces no `test.out` → "No compile"), drop the redundant
`dotnet test -t` enumeration, and **tighten the line filter to require a trailing `[duration]`
bracket**. Validation found a loose `^\s*(Passed|Failed) ` also matched noise like
`Failed to load prune package data …` (11 matches vs. the correct 9) — which would have injected a
bogus failed test. Final line:
```bash
    dotnet build >build.out 2> build.err && dotnet test -v=d 2>/dev/null \
      | grep -E "^[[:space:]]*(Passed|Failed) .+\[.+\]$" \
      | awk '{ if ($1 == "Passed") { printf "✅%s\n", $0; } else { printf "❌%s\n", $0; } }' \
      >test.out 2>test.err
```
2 dotnet invocations (build + run) instead of 3, and byte-identical test lines to the original on
the reference solution. The `Total commits:` append and cleanup lines are unchanged.

**Verify:** diff the new `test.out` against the old one for several students — the set of
`Passed/Failed <name>` lines must be identical so the matrix and per-criterion counts don't move.
Time a full section before/after.

---

# LOW

## E1 — Cap retained jobs (stop unbounded growth)

**File:** `app/jobs.py` (`_launch`, ~line 128). `dict` keeps insertion order, so trim the oldest
finished entries.

```python
# Current
            self._jobs[job.id] = job
            self._current = job
```
```python
# New
            self._jobs[job.id] = job
            self._current = job
            if len(self._jobs) > 20:
                for k in list(self._jobs)[:-20]:
                    if self._jobs[k].status != "running":
                        del self._jobs[k]
```

**Verify:** run >20 actions; confirm the app stays responsive and old job IDs eventually 404 (the UI
handles that once F1 lands).

---

## F1 — Stop the client polling a vanished job

**File:** `app/static/app.js` (`pollJob`, ~line 578).

```javascript
// Current
  if (!job.exists) return;
```
```javascript
// New
  if (!job.exists) {
    clearInterval(JOB.timer);
    JOB.timer = null;
    setPill("error");
    appendConsole(["[job no longer available — the server may have restarted]"]);
    $("console-stop").disabled = true;
    $("console-close").disabled = false;
    return;
  }
```

**Verify:** start a job, restart the Flask server mid-run, watch the console stop polling and show the
"no longer available" line (instead of polling forever).

---

## I1 — Allow annotated headings in `test_evaluation.md`

**File:** `app/app.py` (`extract_eval_section`, ~line 212).

```python
# Current
    heading_re = re.compile(r"^#{2,3}\s+" + re.escape(name) + r"\s*$")
```
```python
# New  (matches "## Name" and "## Name — 92/100"; not "## NameSomethingElse")
    heading_re = re.compile(r"^#{2,3}\s+" + re.escape(name) + r"(?:\s.*)?$")
```

**Verify:** add a `## <Name> — 92/100` heading to a `test_evaluation.md` and confirm that student's
drawer shows the notes.

---

## J1 — Prefer exact Total/Comment columns over prefix

**File:** `app/app.py` (`load_report`, ~lines 185–186).

```python
# Current
    total_i = next((i for i, h in enumerate(lower) if h == "total" or h.startswith("total")), None)
    comment_i = next((i for i, h in enumerate(lower) if h == "comment" or h.startswith("comment")), None)
```
```python
# New
    def _col(key):
        exact = next((i for i, h in enumerate(lower) if h == key), None)
        return exact if exact is not None else next((i for i, h in enumerate(lower) if h.startswith(key)), None)
    total_i = _col("total")
    comment_i = _col("comment")
```

**Verify:** a CSV whose Total column is literally `Total` is still detected; a rubric item column
named e.g. `Total Points Possible` is no longer mistaken for it when an exact `Total` exists.

---

## K1 — Don't let Scaffold run during a job

**File:** `app/app.py` (`api_admin_scaffold`, ~line 822).

```python
# Current
    script = scripts_dir(cfg) / "scaffold.sh"
    if not script.exists():
        return err("scaffold.sh not found in the scripts/ folder.", 400)
```
```python
# New
    if RUNNER.is_busy():
        return err("A job is already running. Wait for it to finish or stop it.", 409)
    script = scripts_dir(cfg) / "scaffold.sh"
    if not script.exists():
        return err("scaffold.sh not found in the scripts/ folder.", 400)
```

**Verify:** start a long Build, then trigger Scaffold from Admin — it should return 409 instead of
running concurrently.

---

## M1 — `rm -f` for idempotent cleanups

**Files:** `scripts/testAll.sh` (~lines 23, 35) and `scripts/runAll.sh` (~lines 24, 33–34).

`testAll.sh`:
```bash
# Current → New
    rm test.out          →   rm -f test.out
      rm build.* test.err →     rm -f build.* test.err
```
`runAll.sh`:
```bash
# Current → New
    rm run.out           →   rm -f run.out
      rm build.*         →     rm -f build.*
      rm run.err         →     rm -f run.err
```

**Verify:** force-rebuild a student who has no prior `test.out`/`run.err`; the console no longer
shows `rm: cannot remove …` errors.

---

## P1 — Fail loudly when only a non–Git Bash is available

**File:** `app/app.py` (`resolve_bash` ~44, and the two run endpoints). On Windows, falling back to a
System32/WindowsApps (WSL/Store) `bash` causes opaque CRLF/`dotnet` failures.

**Add** a helper near `resolve_bash`:
```python
def bash_is_usable(path):
    """True unless this is a Windows System32/WindowsApps bash that lacks dotnet + chokes on CRLF."""
    if os.name != "nt":
        return True
    low = str(path).lower()
    return "system32" not in low and "windowsapps" not in low
```

**Guard** in `api_run` and `api_admin_scaffold` (and the per-student build branch of
`api_student/action`) right before launching:
```python
    bash_exe = resolve_bash(cfg)
    if not bash_is_usable(bash_exe):
        return err("Git Bash not found — install Git for Windows or set bashPath in config.json.", 400)
```
(Replace the inline `resolve_bash(cfg)` args with the pre-resolved `bash_exe`.)

**Verify:** temporarily point `bashPath` at a non-Git bash; confirm actions return a clear 400 rather
than spewing CRLF errors.

---

## H1 — Don't double-count decorative ✅/❌ lines

**File:** `app/app.py` (`parse_evidence`, ~lines 155–158). Count only lines that match `TEST_RE`.

```python
# Current
        if match:
            ok = match.group(1) == PASS_MARK
            results[match.group(2)] = ok
            passed += int(ok)
            failed += int(not ok)
        elif stripped.startswith(PASS_MARK):
            passed += 1
        elif stripped.startswith(FAIL_MARK):
            failed += 1
```
```python
# New
        if match:
            ok = match.group(1) == PASS_MARK
            results[match.group(2)] = ok
            passed += int(ok)
            failed += int(not ok)
```

**Verify:** parse a real `test.out` and confirm `passed`/`failed` totals are unchanged for normal
files (every real result line matches `TEST_RE`), and a banner line like `✅ All good` no longer
inflates the count.

---

## N1 — Remove the debug `pwd`

Folded into **S2** (the replacement block drops the stray `pwd`). If applying scripts changes
separately, just delete the `pwd` line in `scripts/testAll.sh` (~line 51).

---

# Global verification

After applying a batch, run these from the repo root:

1. **Backend compiles & boots:**
   ```bash
   python -m py_compile app/app.py app/jobs.py
   ```
2. **Smoke-test the routes (no server/port needed):**
   ```bash
   python - <<'PY'
   import sys; sys.path.insert(0, "app"); import app as A
   c = A.app.test_client()
   for url in ("/", "/api/roster?roster=kay_roster", "/api/admin",
               "/api/status?week=07&roster=kay_roster"):
       r = c.get(url); print(r.status_code, url)
   # A1 guard:
   print(c.get("/api/student?week=01&roster=kay_roster&name=../../x").status_code, "should be 400")
   PY
   ```
3. **Scripts (use a throwaway clone or a small section):** run `testAll.sh` / `runAll.sh` on one week
   folder and confirm `test.out` / `run.out` are produced and the **format is unchanged** (critical
   for B1/C1/H1/S3 to keep working).
4. **Live UI pass:** `python app/app.py`, pick a week/section, click a student, and Build → Stop to
   exercise D1/F1.

# Risk notes

- **Format-sensitive:** S3, H1, C1, B1 all depend on the exact `test.out`/CSV shape — validate
  against real graded data before trusting the matrix.
- **Behavior change:** S2 parallelizes the non-Mac test path (was sequential). Expected and matches
  the Mac path, but watch resource use on low-core machines (throttle stays at 2 via `counter`).
- **Keep scripts minimal:** per the project's "keep close to original scripts" principle, prefer the
  surgical edits above over rewrites.
- `app/` is untracked in git; commit decisions (and whether to start tracking `app/`) are out of
  scope for these fixes.
