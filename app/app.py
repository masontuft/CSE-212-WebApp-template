"""The grading dashboard's web server and its "read the folders" brain.

WHAT THIS FILE IS
This is the heart of the app. It does two jobs:
  1. Reads the grading/ folders and works out each student's status — did they submit? did it
     compile? did the tests pass? what score is recorded? — then sends that to the browser as JSON.
  2. Powers the action buttons (Refresh / Build / Sync …) by running the bash scripts in the
     background. (The actual background-running lives in jobs.py.)

IMPORTANT: this app only READS student work and reports — it never edits a student's code. It runs
the build scripts, which write the result files (test.out / run.out), and then reads those back.

HOW IT'S LAID OUT (top to bottom)
  - small helpers first (find bash/git, read config.json, build folder paths),
  - then the "scanner" functions that turn files into a status (parse_evidence, scan_student, …),
  - then the web addresses the browser calls, all named api_* (search for "@app.route").

New here? Read docs/ARCHITECTURE.md first for the big picture, and docs/GLOSSARY.md for any
unfamiliar word (rubric, criterion, verification, slug, evidence file, …).
"""

import csv
import json
import os
import re
import shutil
import stat
import sys
import time
from pathlib import Path

from flask import Flask, abort, jsonify, render_template, request

from jobs import JobRunner, run_script_blocking

APP_DIR = Path(__file__).resolve().parent


def _resolve_repo_root():
    """The data root that holds grading/, scripts/, rosters/ (and where the bash scripts run).

    Defaults to the app's parent directory, so a self-contained checkout "just works". Set an
    absolute `dataRoot` in config.json to point the app at a SEPARATE data checkout (e.g. a
    `prove-solutions` clone with the real student folders) without moving the app. Read once at
    startup — like `bashPath`, changing it requires a restart. Everything downstream
    (grading_dir/scripts_dir/rosters_dir and every script `cwd`) derives from this, so this is the
    only place that needs to know where the data lives.
    """
    try:
        cfg = json.loads((APP_DIR / "config.json").read_text(encoding="utf-8"))
        dr = cfg.get("dataRoot")
        if dr:
            p = Path(str(dr)).expanduser()
            if p.is_absolute() and p.exists():
                return p
    except Exception:  # noqa: BLE001 — fall back to the bundled layout on any parse/IO error
        pass
    return APP_DIR.parent


REPO_ROOT = _resolve_repo_root()
CONFIG_PATH = APP_DIR / "config.json"
RUBRICS_PATH = APP_DIR / "rubrics.json"

# Phase 3 actions: each maps to one of the existing repo bash scripts. `build` resolves
# to runAll.sh / testAll.sh by the week's verification style (see resolve_build).
RUNNER = JobRunner()
SYNC_SCRIPT = "syncAll.sh"  # bulk clone-or-update: clone if missing, else fetch+hard-reset+clean


def _rm_onexc(func, path, exc):
    """Helper for force_rmtree: when deleting a file fails, make it writable and try again.

    Git stores some files as read-only on Windows. Plain delete refuses those. This clears the
    read-only flag and retries the delete. (Python's rmtree calls this for us on each failure.)
    """
    os.chmod(path, stat.S_IWRITE)
    func(path)


def force_rmtree(path):
    """Delete a whole folder, even one with read-only git files inside (which Windows protects).

    A normal folder-delete chokes on git's read-only files. This uses _rm_onexc to clear the
    read-only flag and retry, so the delete actually finishes. Used when removing student clones.
    """
    # rmtree's retry-callback keyword was renamed: onexc (Python 3.12+) supersedes the older
    # onerror (3.10/3.11). _rm_onexc ignores its third argument, so it's valid for both signatures.
    kw = "onexc" if sys.version_info >= (3, 12) else "onerror"
    shutil.rmtree(path, **{kw: _rm_onexc})

# The scripts call `dotnet`, which is only on PATH under Git-for-Windows bash here —
# NOT WSL's bash.exe (the first `bash` on PATH). Pin to a dotnet-capable bash; a
# `bashPath` in config.json overrides the probe.
GIT_BASH_CANDIDATES = (
    r"C:\Program Files\Git\bin\bash.exe",
    r"C:\Program Files\Git\usr\bin\bash.exe",
)


def resolve_bash(cfg):
    """Find which bash program to use for running the scripts.

    Order: a `bashPath` set in config.json wins; otherwise try the known Git-for-Windows spots;
    otherwise fall back to whatever `bash` is on the system PATH.

    cfg  the loaded config.json.
    Returns: the path (a string) to a bash program.
    Why: on Windows the first `bash` on PATH is often WSL's, which can't see `dotnet`. We prefer
    Git Bash so the build scripts actually work. (bash_is_usable() double-checks the choice.)
    """
    override = cfg.get("bashPath")
    if override and Path(override).exists():
        return override
    for cand in GIT_BASH_CANDIDATES:
        if Path(cand).exists():
            return cand
    return shutil.which("bash") or "bash"


def bash_is_usable(path):
    """True unless this is a Windows System32/WindowsApps bash that lacks dotnet + chokes on CRLF."""
    if os.name != "nt":
        return True
    low = str(path).lower()
    return "system32" not in low and "windowsapps" not in low


# Per-student pull/clone use `git` directly (no bash). Prefer Git-for-Windows so the user's
# configured SSH keys/known_hosts are used, exactly like their manual getRepos workflow.
GIT_CANDIDATES = (
    r"C:\Program Files\Git\cmd\git.exe",
    r"C:\Program Files\Git\bin\git.exe",
)


def resolve_git(cfg):
    """Find which git program to use for per-student clone/pull.

    Same idea as resolve_bash: a `gitPath` in config.json wins, then the known Git-for-Windows
    spots, then whatever `git` is on PATH.

    cfg  the loaded config.json.
    Returns: the path (a string) to a git program.
    Why: we prefer Git-for-Windows so it uses the same SSH keys you use to clone by hand.
    """
    override = cfg.get("gitPath")
    if override and Path(override).exists():
        return override
    for cand in GIT_CANDIDATES:
        if Path(cand).exists():
            return cand
    return shutil.which("git") or "git"


def load_roster_github(cfg, slug):
    """Read a section's roster CSV into {student folder name: GitHub username}.

    The CSV has one student per line as `LastNameFirstName,githubusername`. We need the GitHub
    username to build the clone URL when syncing a single student.

    cfg   the loaded config.json.
    slug  which section (e.g. "kay_roster").
    Returns: a dict like {"BoamKaden": "kboam", ...}. Empty if the roster/file isn't found.
    """
    roster = next((r for r in cfg.get("rosters", []) if r["slug"] == slug), None)
    if not roster:
        return {}
    out = {}
    try:
        with open(rosters_dir(cfg) / roster["csv"], encoding="utf-8-sig", newline="") as fh:
            for row in csv.reader(fh):
                # Keep only well-formed lines: at least two columns and a non-blank folder name.
                if len(row) >= 2 and row[0].strip():
                    out[row[0].strip()] = row[1].strip()
    except OSError:
        pass
    return out

PASS_MARK = "✅"
FAIL_MARK = "❌"
COMMIT_RE = re.compile(r"Total commits:\s*(\d+)")
# A test.out result line, e.g. "✅  Passed TestFindPairs1 [136 ms]" / "❌  Failed TestX [..]".
TEST_RE = re.compile(r"^(" + PASS_MARK + "|" + FAIL_MARK + r")\s+(?:Passed|Failed)\s+(\S+)")

app = Flask(__name__)


def load_config():
    """Read config.json (settings: org, semester, sections, weeks). Returns it as a dict."""
    with open(CONFIG_PATH, encoding="utf-8") as fh:
        return json.load(fh)


def load_rubrics():
    """Read rubrics.json (the per-week scoring guide). Returns a dict; empty weeks if it's missing."""
    try:
        with open(RUBRICS_PATH, encoding="utf-8") as fh:
            return json.load(fh)
    except OSError:
        return {"weeks": {}}


def week_rubric(week):
    """Get the scoring guide for one week (e.g. "01"), or None if that week has none."""
    return load_rubrics().get("weeks", {}).get(week)


# The next three build the full paths to the data folders. They all start from REPO_ROOT (the data
# root chosen by _resolve_repo_root), so when dataRoot points elsewhere these follow automatically.
def grading_dir(cfg):
    """Path to the grading/ folder (where student clones + reports live)."""
    return REPO_ROOT / cfg.get("gradingDir", "grading")


def scripts_dir(cfg):
    """Path to the scripts/ folder (the bash automation the buttons run)."""
    return REPO_ROOT / cfg.get("scriptsDir", "scripts")


def rosters_dir(cfg):
    """Path to the rosters/ folder (the section CSV files)."""
    return REPO_ROOT / cfg.get("rostersDir", "rosters")


def week_folder(cfg, week, slug):
    """Path to one section's folder for one week, e.g. grading/s26-prove-01-kay_roster.

    The name is built from the semester prefix, the week, and the roster slug — see NAMING.md.
    """
    return grading_dir(cfg) / f"{cfg['semesterPrefix']}-prove-{week}-{slug}"


def evidence_path(stu_dir, verification):
    """Find the file that holds a student's results for this week.

    Weeks are checked in different ways ("verification"):
      - "console" weeks run the program and save its printout in  run.out
      - other weeks run unit tests and save pass/fail lines in     test.out

    stu_dir       the student's folder (a Path).
    verification  the week's checking style, from rubrics.json.
    Returns the path to the results file (it may not exist yet).
    """
    if verification == "console":
        return stu_dir / "run.out"
    return stu_dir / "test.out"


def parse_evidence(path):
    """Read a results file (test.out) and count the passes and fails.

    A test.out file has lines like "✅  Passed TestMultiplesOf1 [12 ms]" and one line
    "Total commits: 4". We read each line and tally it up.

    For console weeks (run.out) there are no pass/fail lines, so `results` comes back empty —
    that's fine and expected; the caller handles it.

    path  the results file to read.
    Returns: {"passed": int, "failed": int, "commits": int or None,
              "results": {test name: True if passed}}.
    """
    passed = failed = 0
    commits = None
    results = {}  # test name -> True if it passed, False if it failed
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        # File missing or unreadable — return empty counts instead of crashing.
        return {"passed": 0, "failed": 0, "commits": None, "results": {}}
    for line in text.splitlines():
        stripped = line.lstrip()
        # TEST_RE matches a "✅/❌ Passed/Failed <name>" line and pulls out the mark + the test name.
        match = TEST_RE.match(stripped)
        if match:
            ok = match.group(1) == PASS_MARK   # group 1 is the ✅ or ❌
            results[match.group(2)] = ok       # group 2 is the test's name
            passed += int(ok)                  # int(True) is 1, int(False) is 0
            failed += int(not ok)
        # COMMIT_RE finds the "Total commits: N" line and grabs N.
        commit_match = COMMIT_RE.search(line)
        if commit_match:
            commits = int(commit_match.group(1))
    return {"passed": passed, "failed": failed, "commits": commits, "results": results}


def load_report(folder):
    """Read class-report.csv (the recorded grades) into a dict keyed by student name.

    Each week's CSV looks like:  Student, <one column per rubric item>, Total, Comment.
    The trouble: different weeks name their Total/Comment columns slightly differently (W04 uses
    "Total (40)", W05 uses "Total"). So we find the Total and Comment columns by name, and treat
    every other column (besides the student name in column 0) as a rubric-item score, left to right.

    folder  the section folder that may contain class-report.csv.
    Returns: {student name: {"total": str, "comment": str, "items": [{"label", "value"}, ...]}}.
             Empty dict if there's no report yet.
    """
    path = folder / "class-report.csv"
    result = {}
    if not path.exists():
        return result
    try:
        with open(path, encoding="utf-8-sig", newline="") as fh:
            rows = list(csv.reader(fh))
    except OSError:
        return result
    if not rows:
        return result
    header = rows[0]
    lower = [h.strip().lower() for h in header]   # lower-cased headers, for easy matching

    def _col(key):
        """Find the column whose header is `key` (e.g. "total"). Prefer an exact match; if there
        isn't one, accept a header that just starts with `key` (so "total (40)" still counts)."""
        for i, h in enumerate(lower):
            if h == key:
                return i
        for i, h in enumerate(lower):
            if h.startswith(key):
                return i
        return None

    total_i = _col("total")
    comment_i = _col("comment")
    # The rubric-item columns are all the columns except the name (column 0), Total, and Comment.
    item_idxs = [i for i in range(1, len(header)) if i not in (total_i, comment_i)]

    def cell(row, i):
        """Safely read column `i` from a row (returns "" if that column is missing)."""
        return row[i].strip() if i is not None and i < len(row) else ""

    for row in rows[1:]:                           # skip the header row
        if not row or not row[0].strip():          # skip blank rows
            continue
        name = row[0].strip()
        result[name] = {
            "total": cell(row, total_i),
            "comment": cell(row, comment_i),
            "items": [{"label": header[i].strip(), "value": cell(row, i)} for i in item_idxs],
        }
    return result


def extract_eval_section(folder, name):
    """Pull one student's notes out of test_evaluation.md (shown in the detail drawer).

    test_evaluation.md has a heading per student, like "## DoeJane", followed by their notes. We
    find that student's heading and return everything up to the next heading.

    folder  the section folder that may contain test_evaluation.md.
    name    the student's folder name.
    Returns: the student's markdown block (a string), or None if the file/heading isn't there.
    """
    path = folder / "test_evaluation.md"
    if not path.exists():
        return None
    text = path.read_text(encoding="utf-8", errors="replace")
    lines = text.splitlines()
    # Match a "## Name" or "### Name" heading. The "(?:\\s.*)?" allows extra text after the name
    # (e.g. "## DoeJane — 40/40") but not a different name that merely starts the same.
    heading_re = re.compile(r"^#{2,3}\s+" + re.escape(name) + r"(?:\s.*)?$")
    # Find the line number where this student's heading is.
    start = next((i for i, ln in enumerate(lines) if heading_re.match(ln.strip())), None)
    if start is None:
        return None
    out = [lines[start]]
    # Collect the lines after the heading, stopping at the next heading (the next student/section).
    for ln in lines[start + 1:]:
        if re.match(r"^#{1,3}\s+", ln):
            break
        out.append(ln)
    return "\n".join(out).strip()


def criterion_auto(crit, matched, results, has_evidence):
    """Auto-score one rubric criterion from its test results (or None if it isn't test-backed).

    Some criteria are checked by tests (they list test-name prefixes); others are written/manual and
    can't be auto-scored. For a test-backed one, we count how many of its tests passed.

    crit          one rubric criterion.
    matched       the test names that belong to this criterion (from assign_tests_to_criteria).
    results       {test name: passed?} from the evidence file.
    has_evidence  whether a results file exists at all.
    Returns: None if not test-backed; otherwise a dict describing the result, e.g.
             {"tested": True, "passed": 2, "total": 2, "allPass": True, "nonePass": False}.
    """
    if not crit.get("tests"):
        return None                                       # not a test-backed criterion
    if not has_evidence:
        return {"tested": False, "noEvidence": True, "matched": 0}   # nothing ran yet
    if not matched:
        return {"tested": False, "matched": 0}            # no test names lined up with this criterion
    npass = sum(1 for n in matched if results[n])         # how many of its tests passed
    total = len(matched)
    return {
        "tested": True,
        "passed": npass,
        "total": total,
        "allPass": npass == total,
        "nonePass": npass == 0,
    }


# (criterion_status, below, turns the raw result above into a short status word the UI colors.)


def criterion_status(crit, auto, grade):
    """The per-criterion status the UI styles.

    graded         -> a score exists in class-report.csv
    auto-pass      -> test criterion, all mapped tests pass (full marks are automatic)
    auto-partial   -> test/quality criterion, some mapped tests pass
    auto-fail      -> test/quality criterion, no mapped tests pass (0 is automatic)
    needs-judgment -> quality criterion whose tests pass (human picks the efficiency tier)
    needs-grading  -> written/manual criterion (no automatic signal)
    no-evidence    -> test-backed criterion but no evidence file / no matching tests
    """
    if grade not in (None, ""):
        return "graded"
    ctype = crit.get("type")
    if ctype in ("written", "manual"):
        return "needs-grading"
    if not auto or not auto.get("tested"):
        return "no-evidence"
    if auto["allPass"]:
        return "auto-pass" if ctype == "test" else "needs-judgment"
    if auto["nonePass"]:
        return "auto-fail"
    return "auto-partial"


def _norm_label(s):
    """Tidy up a column/criterion name so two ways of writing it can be compared.

    Lower-cases it and drops anything after a " - " or " (" qualifier, so "Question 1 - Plan"
    and "question 1" both become "question 1".

    s  a label/header string (or None).
    Returns: the simplified string.
    """
    s = (s or "").strip().lower()
    for sep in (" - ", " ("):
        if sep in s:
            s = s.split(sep, 1)[0].strip()   # keep only the part before the qualifier
    return s


def _grade_for(crit, report_items, idx):
    """Find the recorded score for one rubric criterion, from the CSV's columns.

    We try three ways, best first:
      1. match the CSV column whose name equals the criterion's id (the intended way),
      2. else match the column whose name equals the criterion's label,
      3. else just use the column in the same position (a last-resort fallback).

    crit          one rubric criterion.
    report_items  the CSV's item columns for this student: [{"label", "value"}, ...].
    idx           this criterion's position in the rubric (used by fallback #3).
    Returns: the recorded value (a string), or None if there's nothing to match.
    """
    if not report_items:
        return None
    # Try the id first, then the label — whichever names a CSV column wins.
    for key in (crit.get("id"), crit.get("label")):
        want = _norm_label(key)
        if want:
            for it in report_items:
                if _norm_label(it.get("label")) == want:
                    return it.get("value")
    # Fallback: same position, if that column exists.
    return report_items[idx]["value"] if idx < len(report_items) else None


def _as_number(value):
    """Turn a grade cell into a number, or None if it isn't one.

    Recorded cells can be blank or symbols like "—" / "❓"; those return None instead of crashing.

    value  the cell text (any type).
    Returns: a float, or None if it can't be read as a number.
    """
    try:
        return float(str(value).strip())
    except (TypeError, ValueError):
        return None


def criterion_flag(crit, auto, grade):
    """Catch a recorded score that disagrees with what the tests show (a "double-check me" warning).

    This is a safety net: if a grade was entered that doesn't match the test results, we surface a ⚠
    so a human looks again. It only fires when we have something solid to compare against (a numeric
    grade AND real test evidence). It's deliberately gentle for "quality" criteria, because those can
    score below full marks for good reasons (a human judges efficiency), so we don't flag those.

    crit   one rubric criterion.
    auto   the test result from criterion_auto (or None).
    grade  the recorded score for this criterion.
    Returns: None if everything's consistent, else {"kind", "message"} describing the mismatch.
    """
    if not auto or not auto.get("tested"):
        return None                                   # no test evidence to compare against
    gn = _as_number(grade)
    if gn is None:
        return None                                   # no numeric grade to compare
    points = crit.get("points") or []
    mx = max(points) if points else None              # the full-marks value for this criterion
    passed, total = auto.get("passed", 0), auto.get("total", 0)
    # Full marks recorded, but not every test passed → suspicious.
    if mx is not None and gn >= mx and not auto.get("allPass"):
        return {"kind": "full-marks-failing", "message": f"Full marks but only {passed}/{total} mapped tests pass"}
    # A pure "test" criterion scored 0, but every test passed → suspicious.
    if crit.get("type") == "test" and gn <= 0 and auto.get("allPass"):
        return {"kind": "zero-all-pass", "message": f"0 recorded but all {total} mapped tests pass"}
    # Credit given on a non-"test" criterion, but none of its tests passed → suspicious.
    if crit.get("type") != "test" and gn > 0 and auto.get("nonePass"):
        return {"kind": "credit-none-pass", "message": f"Credit recorded but 0/{total} mapped tests pass"}
    return None


def assign_tests_to_criteria(crits, results):
    """Decide which test belongs to which rubric criterion.

    Some criteria list test-name prefixes — e.g. the "Rotate Right" criterion owns any test whose
    name starts with "TestRotateRight". A single test name could match more than one prefix, so we
    give it to the criterion with the LONGEST matching prefix (the most specific one). That way a
    test is never counted under two criteria.

    crits    the list of rubric criteria.
    results  {test name: passed?} from the evidence file.
    Returns: {criterion index: [test names that belong to it]}.
    """
    assigned = {i: [] for i in range(len(crits))}
    for name in results:
        best_index = None
        best_len = -1
        # Compare this test name to every prefix of every criterion, and keep the longest match.
        for i, crit in enumerate(crits):
            for prefix in (crit.get("tests") or []):
                if name.startswith(prefix) and len(prefix) > best_len:
                    best_len = len(prefix)
                    best_index = i
        if best_index is not None:
            assigned[best_index].append(name)
    return assigned


# Where grades come from: the AI grading agent OVERWRITES class-report.csv + test_evaluation.md, so
# "AI-graded" results and the parsed CSV are the SAME file — there's no separate AI source to read.
# What we keep from that idea is the cross-check it was meant to enable: compare each recorded grade
# against the test evidence and flag any contradiction (criterion_flag above + student_review_flags
# below). load_report() (the parsed CSV) is the recorded grade. If a distinct AI artifact is ever
# wanted, add it at one spot here rather than threading a second source through build_criteria.
def build_criteria(rubric, results, has_evidence, report_items):
    """Build one status record per rubric criterion (score + auto-status + any warning flag).

    This fills the per-criterion columns in the dashboard. For each criterion it gathers: the
    recorded grade (_grade_for), the auto test result (criterion_auto), a short status word
    (criterion_status), and a "double-check me" flag if the grade disagrees with the tests
    (criterion_flag).

    rubric        the week's rubric (or None).
    results       {test name: passed?} from the evidence file.
    has_evidence  whether a results file exists.
    report_items  the recorded CSV item columns for this student (or None).
    Returns: a list of dicts, one per criterion, ready to send to the browser.
    """
    crits = (rubric or {}).get("criteria", [])
    # Work out which tests belong to which criterion (see the helper above).
    assigned = assign_tests_to_criteria(crits, results)
    out = []
    for idx, crit in enumerate(crits):
        grade = _grade_for(crit, report_items, idx)
        auto = criterion_auto(crit, assigned[idx], results, has_evidence)
        points = crit.get("points") or []
        out.append(
            {
                "id": crit["id"],
                "label": crit["label"],
                "type": crit.get("type"),
                "max": max(points) if points else None,
                "auto": auto,
                "grade": grade,
                "status": criterion_status(crit, auto, grade),
                "flag": criterion_flag(crit, auto, grade),
            }
        )
    return out


def rubric_meta(rubric):
    """Trim a week's rubric down to just the parts the browser needs to draw columns and tooltips.

    The full rubric in rubrics.json has extra detail; the browser only needs labels, point values,
    rating descriptions, etc. This returns that smaller, display-ready version.

    rubric  the week's rubric (or None).
    Returns: a dict for the UI, or None if there's no rubric.
    """
    if not rubric:
        return None
    return {
        "label": rubric.get("label"),
        "title": rubric.get("title"),
        "total": rubric.get("total"),
        "verification": rubric.get("verification", "nunit"),
        "responseDoc": rubric.get("responseDoc"),
        "lessonUrl": rubric.get("lessonUrl"),
        "criteria": [
            {
                "id": c["id"],
                "label": c["label"],
                "type": c.get("type"),
                "points": c.get("points") or [],
                "max": max(c["points"]) if c.get("points") else None,
                "ratings": c.get("ratings") or {},
                "tests": c.get("tests"),
                "file": c.get("file"),
                "target": c.get("target"),
            }
            for c in rubric.get("criteria", [])
        ],
    }


def scan_student(stu_dir, rubric):
    """Look at one student's folder and work out their status for the week.

    This is the core "what happened with this student?" function. It checks whether they submitted
    (is there a .sln file?), whether it compiled (is there a results file?), and how the tests went,
    and boils all that down to a single `state` word the dashboard colors.

    The possible states:
      no-submission  no .sln file — they didn't submit.
      no-compile     submitted, but no results file — their code didn't build.
      not-pushed     only 1 commit — they never pushed their real work.
      built          console week that ran — needs a human to compare the printout.
      failing        some tests failed.
      pass           tests ran and at least one passed, none failed.
      tested         tests ran but there were no pass/fail lines to count.
      submitted      written week — there's nothing to run; graded from their document.

    stu_dir  the student's folder (a Path).
    rubric   the week's rubric (tells us the verification style).
    Returns: a dict of status fields (hasSln, hasEvidence, commits, passed, failed, results, state).
    """
    verification = (rubric or {}).get("verification", "nunit")
    has_sln = any(stu_dir.glob("*.sln"))   # a .sln file means "they submitted something"

    if verification == "written":
        # Pure written-response week: nothing compiles or runs; graded from the response doc.
        return {
            "hasSln": has_sln,
            "hasEvidence": False,
            "verification": verification,
            "commits": None,
            "passed": 0,
            "failed": 0,
            "results": {},
            # They "submitted" if there's a .sln, otherwise there's nothing here.
            "state": "submitted" if has_sln else "no-submission",
        }

    evidence = evidence_path(stu_dir, verification)
    has_ev = evidence.exists()
    # Read the results file if it exists; otherwise use empty counts.
    info = parse_evidence(evidence) if has_ev else {"passed": 0, "failed": 0, "commits": None, "results": {}}

    # Decide the single status word, checking the most important things first.
    if not has_sln:
        state = "no-submission"            # nothing submitted
    elif not has_ev:
        state = "no-compile"              # submitted but produced no results file
    elif info["commits"] == 1:
        state = "not-pushed"             # only the starter commit — real work wasn't pushed
    elif verification == "console":
        # Console output isn't self-grading (no per-test pass/fail) — built, needs review.
        state = "built"
    elif info["failed"] > 0:
        state = "failing"
    elif info["passed"] > 0:
        state = "pass"
    else:
        state = "tested"                 # ran, but nothing counted as pass or fail

    return {
        "hasSln": has_sln,
        "hasEvidence": has_ev,
        "verification": verification,
        "commits": info["commits"],
        "passed": info["passed"],
        "failed": info["failed"],
        "results": info["results"],
        "state": state,
    }


# A recorded grade on one of these states is unambiguous: the work was marked with credit while it
# wasn't actually pushed / doesn't compile / wasn't submitted. (A globally 'failing' state is left to
# the more precise per-criterion flags, so a student who fails only an unmapped teacher test isn't spammed.)
STATE_REVIEW_PHRASE = {
    "not-pushed": "changes aren't pushed (1 commit)",
    "no-compile": "code doesn't compile",
    "no-submission": "no submission found",
}


def student_review_flags(graded, total, state, criteria):
    """Collect all the "double-check this grade" reasons for one student.

    Two kinds of reason:
      1. A score was given even though the work wasn't really submitted/pushed/compiling
         (see STATE_REVIEW_PHRASE above).
      2. Any per-criterion mismatch found by criterion_flag.

    graded    whether this student has a recorded grade.
    total     their recorded total score.
    state     their status word from scan_student.
    criteria  their per-criterion records from build_criteria.
    Returns: a list of plain-English warning strings (empty when nothing looks wrong).
    """
    flags = []
    total_num = _as_number(total)
    # Reason 1: a real score on work that wasn't actually submitted/pushed/compiling.
    if graded and total_num and total_num > 0 and state in STATE_REVIEW_PHRASE:
        flags.append(f"Scored {total} but {STATE_REVIEW_PHRASE[state]}")
    # Reason 2: any criterion whose grade disagreed with its tests.
    for c in criteria or []:
        if c.get("flag"):
            flags.append(f"{c['label']}: {c['flag']['message']}")
    return flags


# =====================================================================================
# WEB ADDRESSES (routes). Each function below is reachable at the URL in its @app.route.
# The two plain pages serve HTML; everything under /api/ returns JSON for the browser's JS.
# =====================================================================================


@app.route("/")
def index():
    """Serve the main dashboard page (the HTML shell; its data is fetched later by app.js)."""
    return render_template("index.html", active_page="dashboard")


@app.route("/admin")
def admin():
    """Serve the admin page (semester/roster settings, scaffold, storage cleanup)."""
    return render_template("admin.html", active_page="admin")


@app.route("/api/config")
def api_config():
    """Send config.json to the browser (it fills the week and section dropdowns)."""
    return jsonify(load_config())


@app.route("/api/rubric")
def api_rubric():
    """Send one week's rubric to the browser. Needs ?week=NN. Returns {exists:False} if none."""
    week = request.args.get("week")
    if not week:
        abort(400, "week is required")
    rubric = week_rubric(week)
    if not rubric:
        return jsonify({"exists": False, "week": week})
    return jsonify({"exists": True, "week": week, "rubric": rubric})


@app.route("/api/status")
def api_status():
    """The main dashboard data: scan one section/week and return every student's status + a summary.

    Called when you pick a week and a section. Needs ?week=NN&roster=slug. For each student folder it
    runs scan_student, joins on any recorded grade, builds the per-criterion records, and adds the
    review flags. Returns one big JSON object the dashboard table is drawn from.
    """
    cfg = load_config()
    week = request.args.get("week")
    slug = request.args.get("roster")
    if not week or not slug:
        abort(400, "week and roster are required")
    # Only accept a week+section that actually exist in config (don't trust raw URL input).
    if not valid_selection(cfg, week, slug):
        abort(400, "Unknown week or roster.")

    rubric = week_rubric(week)
    meta = rubric_meta(rubric)
    folder = week_folder(cfg, week, slug)
    if not folder.exists():
        # The section hasn't been cloned/scaffolded yet — return an empty-but-valid answer.
        return jsonify(
            {"exists": False, "folder": folder.name, "students": [], "summary": {}, "rubric": meta}
        )

    report = load_report(folder)   # recorded grades (may be empty if not graded yet)
    students = []
    # Go through each student subfolder in alphabetical order.
    for entry in sorted(folder.iterdir(), key=lambda p: p.name.lower()):
        if not entry.is_dir():
            continue                # skip the report files sitting in the section folder
        record = scan_student(entry, rubric)
        rep = report.get(entry.name)
        record["name"] = entry.name
        record["graded"] = rep is not None
        record["total"] = rep["total"] if rep else None
        record["comment"] = rep["comment"] if rep else None
        record["criteria"] = build_criteria(
            rubric, record.pop("results"), record["hasEvidence"], rep["items"] if rep else None
        )
        record["reviewFlags"] = student_review_flags(
            record["graded"], record["total"], record["state"], record["criteria"]
        )
        students.append(record)

    summary = {
        "students": len(students),
        "submitted": sum(1 for s in students if s["hasSln"]),
        "compiled": sum(1 for s in students if s["hasEvidence"]),
        "graded": sum(1 for s in students if s["graded"]),
    }
    return jsonify(
        {
            "exists": True,
            "folder": folder.name,
            "verification": meta["verification"] if meta else "nunit",
            "rubric": meta,
            "summary": summary,
            "students": students,
            "hasReport": (folder / "class-report.csv").exists(),
            "hasEvaluation": (folder / "test_evaluation.md").exists(),
        }
    )


@app.route("/api/student")
def api_student():
    """All the detail for ONE student (shown in the slide-out drawer).

    Needs ?week=NN&roster=slug&name=Folder. Returns their scan status, per-criterion breakdown,
    recorded grade, review flags, their evaluation notes, and the raw text of their results file.
    """
    cfg = load_config()
    week = request.args.get("week")
    slug = request.args.get("roster")
    name = request.args.get("name")
    if not week or not slug or not name:
        abort(400, "week, roster and name are required")
    if not valid_selection(cfg, week, slug):
        abort(400, "Unknown week or roster.")
    # Safety: the name becomes part of a file path, so reject anything that could climb out of the
    # folder (slashes or "..") — otherwise a crafted name could read files elsewhere on disk.
    if "/" in name or "\\" in name or ".." in name:
        abort(400, "Invalid student name.")

    rubric = week_rubric(week)
    folder = week_folder(cfg, week, slug)
    stu_dir = folder / name
    if not stu_dir.is_dir():
        return jsonify({"exists": False, "name": name})

    scan = scan_student(stu_dir, rubric)
    scan["name"] = name
    report = load_report(folder).get(name)
    criteria = build_criteria(
        rubric, scan.pop("results"), scan["hasEvidence"], report["items"] if report else None
    )

    verification = (rubric or {}).get("verification", "nunit")
    evidence = evidence_path(stu_dir, verification)
    evidence_text = evidence.read_text(encoding="utf-8", errors="replace") if evidence.exists() else None

    return jsonify(
        {
            "exists": True,
            "name": name,
            "scan": scan,
            "rubric": rubric_meta(rubric),
            "criteria": criteria,
            "report": report,
            "reviewFlags": student_review_flags(
                report is not None, report["total"] if report else None, scan["state"], criteria
            ),
            "evaluation": extract_eval_section(folder, name),
            "evidence": evidence_text,
            "evidenceName": evidence.name,
        }
    )


@app.route("/api/report")
def api_report():
    """Send the raw text of a section's report file for the in-app viewers.

    Needs ?week=NN&roster=slug and optionally ?kind=csv (the gradebook) or ?kind=md (the notes).
    Returns {exists:False} if that file hasn't been written yet.
    """
    cfg = load_config()
    week = request.args.get("week")
    slug = request.args.get("roster")
    kind = request.args.get("kind", "csv")
    if not week or not slug:
        abort(400, "week and roster are required")
    if not valid_selection(cfg, week, slug):
        abort(400, "Unknown week or roster.")
    folder = week_folder(cfg, week, slug)
    # kind "csv" -> the gradebook; anything else -> the markdown notes.
    fname = "class-report.csv" if kind == "csv" else "test_evaluation.md"
    path = folder / fname
    if not path.exists():
        return jsonify({"exists": False, "name": fname})
    return jsonify(
        {"exists": True, "name": fname, "content": path.read_text(encoding="utf-8", errors="replace")}
    )


# --- Phase 6a: roster validation (read-only) --------------------------------------
# Conventions enforced here are documented in ../NAMING.md (the "Validator rules" section).
# Structural problems are errors; style problems are warnings; this never writes.

# A valid GitHub username — what builds the clone URL `{prefix}-prove-{week}-{github}.git`:
# 1–39 chars, alphanumeric or single hyphens, no leading/trailing hyphen, no doubled hyphens.
GITHUB_RE = re.compile(r"^(?=.{1,39}$)[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*$")
# Two accepted folder-name shapes. The validator infers each roster's *dominant* shape and only
# warns on rows that break their own file's convention (kay uses pascal; comeau uses underscore) —
# it can't see name order, so it checks shape-consistency, not LastFirst vs FirstLast.
FOLDER_PASCAL_RE = re.compile(r"^[A-Z][A-Za-z]*$")                          # BoamKaden
FOLDER_UNDERSCORE_RE = re.compile(r"^[A-Z][A-Za-z]*(?:_[A-Z][A-Za-z]*)+$")  # Hunter_Anderson
SHAPE_LABEL = {"pascal": "LastNameFirstName (PascalCase)", "underscore": "Underscore_Separated"}
HEADER_HINTS = {"student", "name", "lastnamefirstname", "folder", "lastname"}


def folder_shape(folder):
    """Classify a folder name into the recognized shapes, else 'other'."""
    if FOLDER_PASCAL_RE.match(folder):
        return "pascal"
    if FOLDER_UNDERSCORE_RE.match(folder):
        return "underscore"
    return "other"


def validate_roster_lines(lines):
    """Check a roster's lines for problems and report them, line by line.

    Works on plain text lines (not a file), so it can check both a saved CSV and what someone is
    typing in the admin editor. It runs in two passes:
      Pass 1: check each line on its own (right number of columns? duplicate? valid GitHub name?)
              and tally up the folder-name shapes seen.
      Pass 2: now that we know the file's usual shape, warn about any line that breaks the pattern,
              then label each line error / warning / ok.

    lines  the roster text split into a list of lines.
    Returns: {rows: [...per line...], summary: {total, errors, warnings, ok},
              dominantShape, dominantLabel}.
    """
    out = {"rows": [], "summary": {"total": 0, "errors": 0, "warnings": 0, "ok": 0}}
    seen_folder = {}  # lower-cased folder -> first line it appeared on
    seen_github = {}  # lower-cased github -> first line it appeared on
    pending = []      # rows collected in pass 1; folder-style scored once dominant shape is known
    shapes = {"pascal": 0, "underscore": 0}

    # Pass 1 — all structural checks (column count, dups, empties, GitHub validity).
    for i, line in enumerate(lines, 1):
        if line.strip() == "":
            continue  # blank lines are ignored, not reported
        fields = [f.strip() for f in next(csv.reader([line]))]
        folder = fields[0] if fields else ""
        github = fields[1] if len(fields) > 1 else ""
        errors, warnings = [], []

        # Column count (structural).
        if len(fields) < 2:
            errors.append("Only one column — expected `LastNameFirstName,github`.")
        elif len(fields) > 2:
            if sum(1 for f in fields if f) > 2:
                errors.append(f"{len(fields)} columns — expected exactly 2.")
            else:
                warnings.append("Trailing comma / empty extra column.")

        if i == 1 and folder.lower() in HEADER_HINTS:
            warnings.append("Looks like a header row — rosters have no header.")

        # Folder name: empty/duplicate are structural (style is scored in pass 2).
        shape = None
        if not folder:
            errors.append("Empty folder name (column 1).")
        else:
            key = folder.lower()
            if key in seen_folder:
                errors.append(f"Duplicate folder name — also on line {seen_folder[key]}.")
            else:
                seen_folder[key] = i
            shape = folder_shape(folder)
            if shape in shapes:
                shapes[shape] += 1

        # GitHub username: empty/duplicate are structural; an invalid one would 404 on clone.
        if not github:
            if len(fields) >= 2:
                errors.append("Empty GitHub username (column 2).")
        else:
            gkey = github.lower()
            if gkey in seen_github:
                errors.append(f"Duplicate GitHub username — also on line {seen_github[gkey]}.")
            else:
                seen_github[gkey] = i
            if not GITHUB_RE.match(github):
                errors.append("Not a valid GitHub username (alphanumeric + single hyphens, ≤39 chars, no leading/trailing hyphen).")

        pending.append({"line": i, "folder": folder, "github": github,
                        "errors": errors, "warnings": warnings, "shape": shape})

    # The roster's dominant folder convention = whichever recognized shape is more common.
    dominant = None
    if shapes["pascal"] != shapes["underscore"]:
        dominant = "pascal" if shapes["pascal"] > shapes["underscore"] else "underscore"
    out["dominantShape"] = dominant
    out["dominantLabel"] = SHAPE_LABEL.get(dominant)

    # Pass 2 — now that we know the file's dominant shape, score each row's folder style and finalize.
    for r in pending:
        if r["folder"]:
            if r["shape"] == "other":
                r["warnings"].append("Folder name has an unexpected shape (not PascalCase or underscore-separated).")
            elif dominant and r["shape"] != dominant:
                r["warnings"].append(f"Folder style differs from the rest of this roster (mostly {SHAPE_LABEL[dominant]}).")
        del r["shape"]   # an internal helper field — don't send it out

        # A row's level is the worst thing it has: error beats warning beats ok.
        if r["errors"]:
            r["level"] = "error"
        elif r["warnings"]:
            r["level"] = "warning"
        else:
            r["level"] = "ok"

        out["rows"].append(r)
        out["summary"]["total"] += 1
        # Add one to the matching running total.
        if r["level"] == "error":
            out["summary"]["errors"] += 1
        elif r["level"] == "warning":
            out["summary"]["warnings"] += 1
        else:
            out["summary"]["ok"] += 1
    return out


def validate_roster(cfg, slug):
    """Validate a roster CSV file by slug. Returns None for an unknown slug."""
    roster = next((r for r in cfg.get("rosters", []) if r["slug"] == slug), None)
    if not roster:
        return None
    path = rosters_dir(cfg) / roster["csv"]
    out = {
        "slug": slug, "label": roster.get("label", slug), "csv": roster["csv"],
        "exists": path.exists(), "rows": [],
        "summary": {"total": 0, "errors": 0, "warnings": 0, "ok": 0},
    }
    if not path.exists():
        return out
    out.update(validate_roster_lines(path.read_text(encoding="utf-8-sig", errors="replace").splitlines()))
    return out


@app.route("/api/roster")
def api_roster():
    """Validate one section's roster CSV and return the per-line results (the "Check roster" panel)."""
    cfg = load_config()
    slug = request.args.get("roster")
    if not slug:
        return err("roster is required", 400)
    result = validate_roster(cfg, slug)
    if result is None:
        return err("Unknown roster.", 400)
    return jsonify(result)


# --- Phase 6b: admin — roster & semester editing (read-write) ----------------------
# Non-destructive: every write timestamps a `.bak` of the prior file first. Values written
# stay in the exact form the scripts expect; we flag (never override) drift from the scripts.

SEMESTER_CANON_RE = re.compile(r"^[wsf]\d{2}$")          # canonical prefix: w26 / s26 / f26
PATH_SAFE_RE = re.compile(r"^[A-Za-z0-9._-]+$")          # safe as a folder / repo-name token
SLUG_RE = re.compile(r"^[A-Za-z0-9._-]+$")
# Prefix = the first hyphen-delimited segment, and it must be immediately followed by `-prove-N`.
# (Prefixes never contain a hyphen, so this ignores malformed folders like `kay_roster.csv-s26-…`.)
SEMESTER_FROM_FOLDER_RE = re.compile(r"^([^-]+)-prove-\d")  # s26-prove-01-kay_roster -> s26


def validate_prefix(value):
    """Grade a semester prefix: error only on what would break the scripts' folder/repo names;
    warn on non-canonical (the scripts accept any token, so this is guidance, not a hard rule)."""
    value = (value or "").strip()
    if not value:
        return {"value": value, "level": "error", "issues": ["Semester prefix is empty."]}
    if not PATH_SAFE_RE.match(value):
        return {"value": value, "level": "error",
                "issues": ["Prefix has characters that aren't safe in a folder/repo name (letters, digits, . _ - only)."]}
    if SEMESTER_CANON_RE.match(value):
        return {"value": value, "level": "ok", "issues": []}
    return {"value": value, "level": "warning",
            "issues": ["Non-canonical — convention is w/s/f + 2-digit year (e.g. s26). The scripts accept it, but it breaks the naming convention."]}


def script_org(cfg):
    """The org hardcoded in getRepos.sh, so the admin UI can flag config drift from the scripts."""
    try:
        txt = (scripts_dir(cfg) / "getRepos.sh").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    m = re.search(r"github\.com:([A-Za-z0-9._-]+)/", txt)
    return m.group(1) if m else None


def detected_semesters(cfg):
    """Distinct semester prefixes already present as grading/ folders (the rotation history)."""
    gdir = grading_dir(cfg)
    found = set()
    if gdir.exists():
        for p in gdir.iterdir():
            m = SEMESTER_FROM_FOLDER_RE.match(p.name) if p.is_dir() else None
            if m:
                found.add(m.group(1))
    return sorted(found)


def backup_then_write(path, content):
    """Write text to path, first copying any existing file to a timestamped `.bak`. Returns the
    backup filename (or None). Normalizes to LF — getRepos.sh strips CR anyway."""
    bak = None
    if path.exists():
        bak = path.with_name(f"{path.name}.{time.strftime('%Y%m%d-%H%M%S')}.bak")
        shutil.copy2(path, bak)
    normalized = content.replace("\r\n", "\n").replace("\r", "\n")
    path.write_text(normalized, encoding="utf-8", newline="")
    return bak.name if bak else None


def admin_snapshot(cfg):
    """Gather everything the Admin page shows in one dict.

    That's: the GitHub org (and whether it matches the org hardcoded in getRepos.sh), the semester
    prefix (graded), the semesters already on disk, and a summary of each section's roster.

    cfg  the loaded config.json.
    Returns: a dict the admin page renders from.
    """
    cfg_org = cfg.get("org")
    sorg = script_org(cfg)
    rosters = []
    for r in cfg.get("rosters", []):
        path = rosters_dir(cfg) / r["csv"]
        v = validate_roster(cfg, r["slug"]) or {}
        rosters.append({
            "id": r.get("id"), "label": r.get("label", r["slug"]), "slug": r["slug"],
            "csv": r["csv"], "exists": path.exists(),
            "summary": v.get("summary", {"total": 0, "errors": 0, "warnings": 0, "ok": 0}),
        })
    return {
        "org": cfg_org, "scriptOrg": sorg, "orgMatchesScript": (sorg is None or sorg == cfg_org),
        "prefix": validate_prefix(cfg.get("semesterPrefix", "")),
        "detectedSemesters": detected_semesters(cfg),
        "rosters": rosters,
    }


def write_config(cfg):
    """Save config.json back to disk (making a timestamped .bak of the old one first)."""
    backup_then_write(CONFIG_PATH, json.dumps(cfg, indent=2, ensure_ascii=False) + "\n")


@app.route("/api/admin")
def api_admin():
    """Send the Admin page everything it shows (see admin_snapshot)."""
    return jsonify(admin_snapshot(load_config()))


@app.route("/api/admin/semester", methods=["POST"])
def api_admin_semester():
    """Change the active semester prefix (e.g. s26 -> f26). Rejects values that would break paths."""
    data = request.get_json(silent=True) or {}
    check = validate_prefix(data.get("value"))
    if check["level"] == "error":
        return err(check["issues"][0], 400)
    cfg = load_config()
    cfg["semesterPrefix"] = check["value"]
    write_config(cfg)
    return jsonify({"saved": True, "prefix": check, "admin": admin_snapshot(cfg)})


@app.route("/api/admin/roster-content")
def api_admin_roster_content():
    """Send the raw text of one roster CSV so the admin editor can show it. Needs ?roster=slug."""
    cfg = load_config()
    slug = request.args.get("roster")
    roster = next((r for r in cfg.get("rosters", []) if r["slug"] == slug), None)
    if not roster:
        return err("Unknown roster.", 400)
    path = rosters_dir(cfg) / roster["csv"]
    return jsonify({
        "slug": slug, "label": roster.get("label", slug), "csv": roster["csv"],
        "exists": path.exists(),
        "content": path.read_text(encoding="utf-8-sig", errors="replace") if path.exists() else "",
    })


@app.route("/api/admin/roster-content", methods=["POST"])
def api_admin_save_roster():
    """Save edited roster text back to its CSV. Refuses to save if it has structural errors.

    Validates first (so a broken roster can't be saved), backs up the old file, then writes.
    """
    cfg = load_config()
    data = request.get_json(silent=True) or {}
    slug = data.get("roster")
    content = data.get("content")
    if content is None:
        return err("content is required.", 400)
    roster = next((r for r in cfg.get("rosters", []) if r["slug"] == slug), None)
    if not roster:
        return err("Unknown roster.", 400)
    result = validate_roster_lines(content.replace("\r\n", "\n").split("\n"))
    if result["summary"]["errors"] > 0:
        return err(f"Roster has {result['summary']['errors']} error(s) — fix them before saving.", 400)
    backup = backup_then_write(rosters_dir(cfg) / roster["csv"], content)
    return jsonify({"saved": True, "backup": backup, "validation": result})


@app.route("/api/admin/roster-add", methods=["POST"])
def api_admin_roster_add():
    """Add a brand-new section: create its CSV file and register it in config.json.

    Checks the slug/filename are safe and not already used, validates any starting content, writes
    the CSV (with backup), then adds the section to config so it appears in the dropdowns.
    """
    cfg = load_config()
    data = request.get_json(silent=True) or {}
    label = (data.get("label") or "").strip()
    slug = (data.get("slug") or "").strip()
    csv_name = (data.get("csv") or "").strip()
    content = data.get("content") or ""
    if not label or not slug:
        return err("label and slug are required.", 400)
    if not SLUG_RE.match(slug):
        return err("slug must be letters, digits, . _ - only.", 400)
    if not csv_name:
        csv_name = f"{slug}.csv"
    if not csv_name.lower().endswith(".csv") or not PATH_SAFE_RE.match(csv_name):
        return err("csv filename must be a safe name ending in .csv.", 400)
    if any(r["slug"] == slug for r in cfg.get("rosters", [])):
        return err(f"A roster with slug '{slug}' already exists.", 400)
    if content.strip():
        result = validate_roster_lines(content.replace("\r\n", "\n").split("\n"))
        if result["summary"]["errors"] > 0:
            return err(f"Roster content has {result['summary']['errors']} error(s) — fix them first.", 400)
    backup = backup_then_write(rosters_dir(cfg) / csv_name, content)
    cfg.setdefault("rosters", []).append(
        {"id": slug.split("_")[0], "label": label, "csv": csv_name, "slug": slug}
    )
    write_config(cfg)
    return jsonify({"saved": True, "backup": backup, "admin": admin_snapshot(cfg)})


@app.route("/api/admin/scaffold", methods=["POST"])
def api_admin_scaffold():
    """Phase 6c: create the empty grading destination folders for a roster, one per configured
    week, for the active semester prefix — via scaffold.sh (no cloning, additive, idempotent)."""
    cfg = load_config()
    data = request.get_json(silent=True) or {}
    roster = next((r for r in cfg.get("rosters", []) if r["slug"] == data.get("roster")), None)
    if not roster:
        return err("Unknown roster.", 400)
    check = validate_prefix(cfg.get("semesterPrefix", ""))
    if check["level"] == "error":
        return err(f"Can't scaffold — semester prefix is invalid: {check['issues'][0]}", 400)
    weeks = [w["week"] for w in cfg.get("weeks", [])]
    if not weeks:
        return err("No weeks configured.", 400)
    if RUNNER.is_busy():
        return err("A job is already running. Wait for it to finish or stop it.", 409)
    script = scripts_dir(cfg) / "scaffold.sh"
    if not script.exists():
        return err("scaffold.sh not found in the scripts/ folder.", 400)
    bash_exe = resolve_bash(cfg)
    if not bash_is_usable(bash_exe):
        return err("Git Bash not found — install Git for Windows or set bashPath in config.json.", 400)
    rc, lines = run_script_blocking(script, [check["value"], roster["csv"], *weeks], REPO_ROOT, bash_exe)
    if rc != 0:
        return err("Scaffold failed: " + (" · ".join(lines[-3:]) if lines else "see server logs"), 500)
    # The script prints "created <folder>" / "exists <folder>" lines; split them into two lists.
    created = [ln[len("created "):] for ln in lines if ln.startswith("created ")]
    existing = [ln[len("exists "):] for ln in lines if ln.startswith("exists ")]
    return jsonify({
        "scaffolded": True, "prefix": check["value"], "roster": roster["slug"],
        "created": created, "existing": existing,
    })


# --- Phase 6d: storage cleanup — inventory grading/ and delete old semesters / stray folders.
# Destructive, so deletion is done here in Python with strict path guards (no rm -rf script):
# only direct children of grading/, and never the active semester. ---

def dir_size(path):
    """Add up the size (in bytes) of every file inside a folder, including all subfolders.

    Used by the storage page to show how big each semester's clones are. We walk the whole tree and
    sum the file sizes; any file we can't read (locked/missing) is skipped instead of crashing.

    path  the folder to measure.
    Returns: total size in bytes.
    """
    total = 0
    # os.walk visits the folder and every subfolder, giving us the files in each.
    for root, _dirs, files in os.walk(path):
        for fname in files:
            try:
                total += os.path.getsize(os.path.join(root, fname))
            except OSError:
                pass   # skip a file we can't stat
    return total


def grading_inventory(cfg):
    """List the folders inside grading/, grouped by semester, with how big each one is.

    Powers the storage-cleanup page. For each folder like "s26-prove-01-kay_roster" we read its
    semester prefix ("s26"), measure its size, and group folders by semester. The active semester is
    marked so the UI can protect it from being deleted.

    (Note: this re-walks the folders every time it's called. That's a little slower than caching, but
    much simpler — and the storage page is opened rarely, so the cost doesn't matter.)

    cfg  the loaded config.json.
    Returns: {activePrefix, totalBytes, groups: [{prefix, active, totalBytes, folders: [...]}, ...]},
             with the active semester first, then the others, then anything unrecognized.
    """
    gdir = grading_dir(cfg)
    active = cfg.get("semesterPrefix")
    groups = {}
    total = 0
    if gdir.exists():
        for p in sorted(gdir.iterdir(), key=lambda x: x.name.lower()):
            if not p.is_dir():
                continue
            # The semester prefix is the start of the folder name ("s26-prove-01-..." -> "s26").
            m = SEMESTER_FROM_FOLDER_RE.match(p.name)
            prefix = m.group(1) if m else "(unrecognized)"
            size = dir_size(p)
            total += size
            try:
                items = sum(1 for _ in p.iterdir())   # how many things are directly inside
            except OSError:
                items = 0
            # Start this prefix's group the first time we see it, then add this folder to it.
            group = groups.setdefault(
                prefix, {"prefix": prefix, "active": prefix == active, "totalBytes": 0, "folders": []}
            )
            group["folders"].append({"name": p.name, "sizeBytes": size, "itemCount": items})
            group["totalBytes"] += size

    def sort_key(group):
        """Sort order: the active semester first (0), normal ones next (1), unrecognized last (2)."""
        if group["active"]:
            return (0, group["prefix"])
        if group["prefix"] == "(unrecognized)":
            return (2, group["prefix"])
        return (1, group["prefix"])

    return {"activePrefix": active, "totalBytes": total, "groups": sorted(groups.values(), key=sort_key)}


def folder_prefix(name):
    """Get the semester prefix from a grading folder name ("s26-prove-01-kay" -> "s26").

    Returns "(unrecognized)" if the name doesn't follow the expected shape.
    """
    m = SEMESTER_FROM_FOLDER_RE.match(name)
    return m.group(1) if m else "(unrecognized)"


@app.route("/api/admin/grading")
def api_admin_grading():
    """Send the storage-cleanup page its inventory of the grading/ folders (see grading_inventory)."""
    return jsonify(grading_inventory(load_config()))


@app.route("/api/admin/cleanup", methods=["POST"])
def api_admin_cleanup():
    """Delete the named grading/ subfolders. Guards: each name must be a bare folder name (no path
    separators / `..`), a direct child of grading/, and NOT part of the active semester."""
    cfg = load_config()
    data = request.get_json(silent=True) or {}
    names = data.get("folders")
    if not isinstance(names, list) or not names:
        return err("No folders specified.", 400)
    gdir = grading_dir(cfg).resolve()
    active = cfg.get("semesterPrefix")
    deleted, blocked, errors = [], [], []
    total_freed = 0
    for name in names:
        if not isinstance(name, str) or not name or "/" in name or "\\" in name or ".." in name or name == ".":
            errors.append(str(name))
            continue
        target = (gdir / name).resolve()
        if target.parent != gdir or not target.is_dir():
            errors.append(name)
            continue
        if active and folder_prefix(name) == active:
            blocked.append(name)  # active semester is protected
            continue
        size = dir_size(target)
        try:
            force_rmtree(target)
        except OSError:
            errors.append(name)
            continue
        deleted.append({"name": name, "freedBytes": size})
        total_freed += size
    return jsonify({"deleted": deleted, "blocked": blocked, "errors": errors, "totalFreed": total_freed})


@app.route("/api/admin/roster-remove", methods=["POST"])
def api_admin_roster_remove():
    """Remove a section from config.json. (The CSV file is left on disk on purpose, just in case.)"""
    cfg = load_config()
    data = request.get_json(silent=True) or {}
    slug = data.get("roster")
    before = len(cfg.get("rosters", []))
    cfg["rosters"] = [r for r in cfg.get("rosters", []) if r["slug"] != slug]
    if len(cfg["rosters"]) == before:
        return err("Unknown roster.", 400)
    write_config(cfg)
    # The CSV file is intentionally left on disk — removal only de-registers it from config.
    return jsonify({"saved": True, "admin": admin_snapshot(cfg)})


# --- Phase 3: action buttons (shell-out to the existing scripts) -------------------


def resolve_build(verification):
    """Pick the build script + button label for a week's verification style."""
    if verification == "console":
        return "runAll.sh", "Build & run"
    if verification == "nunit":
        return "testAll.sh", "Build & test"
    return None, None  # written weeks have nothing to compile


def resolve_build_one(verification):
    """Single-student counterpart of resolve_build — builds/tests just one solution."""
    if verification == "console":
        return "runOne.sh", "Build & run"
    if verification == "nunit":
        return "testOne.sh", "Build & test"
    return None, None  # written weeks have nothing to compile


def valid_selection(cfg, week, slug):
    """Guard: week and roster must come from config (never trust raw request input)."""
    weeks = {w["week"] for w in cfg.get("weeks", [])}
    slugs = {r["slug"] for r in cfg.get("rosters", [])}
    return week in weeks and slug in slugs


def job_payload(job, since=0):
    """Package a background job's current state for the browser, plus whether anything is running.

    job    the Job to report on.
    since  how many output lines the browser already has (only newer lines are sent).
    Returns: the job snapshot dict with an extra "busy" flag.
    """
    snap = job.snapshot(since)
    snap["busy"] = RUNNER.is_busy()
    return snap


def err(message, code):
    """Shortcut to return a JSON error with an HTTP status code, e.g. return err("Nope.", 400)."""
    return jsonify({"error": message}), code


@app.route("/api/run", methods=["POST"])
def api_run():
    """Start a whole-section action in the background: "sync" (clone/update) or "build" (build+test).

    The browser POSTs {action, week, roster, force?}. We pick the right bash script, check the
    selection is valid and Git Bash is usable, then hand it to the JobRunner. The response is a job
    snapshot the browser then polls for live output. Returns 409 if a job is already running.
    """
    cfg = load_config()
    data = request.get_json(silent=True) or {}
    action = data.get("action")
    week = data.get("week")
    slug = data.get("roster")
    force = bool(data.get("force"))

    if action not in ("sync", "build"):
        return err("Unknown action.", 400)
    if not valid_selection(cfg, week, slug):
        return err("Invalid week or roster.", 400)

    folder = week_folder(cfg, week, slug)
    # Sync must work even when the folder doesn't exist yet (the initial load creates it);
    # build needs the folder to already hold submissions.
    if action != "sync" and not folder.exists():
        return err(f"No grading folder for this selection ({folder.name}). Sync submissions first.", 400)

    # Scripts find/cd relative to the repo root; pass a forward-slash relative path.
    rel_folder = f"{cfg.get('gradingDir', 'grading')}/{folder.name}"

    if action == "sync":
        script, label = SYNC_SCRIPT, "Sync"
        roster = next((r for r in cfg.get("rosters", []) if r["slug"] == slug), None)
        if not roster:
            return err("Unknown roster.", 400)
        roster_csv_rel = f"{cfg.get('rostersDir', 'rosters')}/{roster['csv']}"
        repo_base = f"{cfg['semesterPrefix']}-prove-{week}"
        extra = [roster_csv_rel, cfg["org"], repo_base]
    else:
        verification = (week_rubric(week) or {}).get("verification", "nunit")
        script, label = resolve_build(verification)
        if script is None:
            return err("Nothing to build for a written-response week.", 400)
        extra = ["force"] if force else []

    script_path = scripts_dir(cfg) / script
    if not script_path.exists():
        return err(f"Script not found: {script}", 500)

    bash_exe = resolve_bash(cfg)
    if not bash_is_usable(bash_exe):
        return err("Git Bash not found — install Git for Windows or set bashPath in config.json.", 400)
    args = [rel_folder, *extra]
    job = RUNNER.start(
        action, f"{label} · {folder.name}", script_path, args, REPO_ROOT, bash_exe
    )
    if job is None:
        return err("A job is already running. Wait for it to finish or stop it.", 409)
    return jsonify(job_payload(job))


@app.route("/api/student/action", methods=["POST"])
def api_student_action():
    """Per-student op: sync (clone-or-update) a repo, hard-reset it, or rebuild this submission."""
    cfg = load_config()
    data = request.get_json(silent=True) or {}
    action = data.get("action")
    week = data.get("week")
    slug = data.get("roster")
    name = (data.get("name") or "").strip()
    force = bool(data.get("force"))

    if action not in ("sync", "reset", "build"):
        return err("Unknown action.", 400)
    if not valid_selection(cfg, week, slug):
        return err("Invalid week or roster.", 400)
    if not name or any(sep in name for sep in ("/", "\\")) or ".." in name:
        return err("Invalid student name.", 400)

    folder = week_folder(cfg, week, slug)
    stu_dir = folder / name
    git = resolve_git(cfg)

    if action == "sync":
        github = load_roster_github(cfg, slug).get(name)
        if not github:
            return err(f"{name} isn't in the roster CSV — can't derive their repo.", 400)
        url = f"git@github.com:{cfg['org']}/{cfg['semesterPrefix']}-prove-{week}-{github}.git"
        if not (scripts_dir(cfg) / "syncOne.sh").exists():
            return err("Script not found: syncOne.sh", 500)
        bash_exe = resolve_bash(cfg)
        if not bash_is_usable(bash_exe):
            return err("Git Bash not found — install Git for Windows or set bashPath in config.json.", 400)
        rel_stu = f"{cfg.get('gradingDir', 'grading')}/{folder.name}/{name}"
        job = RUNNER.start(
            "sync", f"Sync · {name}", scripts_dir(cfg) / "syncOne.sh", [rel_stu, url], REPO_ROOT, bash_exe
        )
    elif action == "reset":
        # DESTRUCTIVE: delete the student's folder and re-clone from scratch.
        github = load_roster_github(cfg, slug).get(name)
        if not github:
            return err(f"{name} isn't in the roster CSV — can't derive their repo.", 400)
        # Containment guard (mirror api_admin_cleanup): target must be a direct child of the folder.
        target = (folder / name).resolve()
        if target.parent != folder.resolve() or not target.is_dir():
            return err("Invalid student folder.", 400)
        if RUNNER.is_busy():
            return err("A job is already running. Wait for it to finish or stop it.", 409)
        url = f"git@github.com:{cfg['org']}/{cfg['semesterPrefix']}-prove-{week}-{github}.git"
        try:
            force_rmtree(target)
        except OSError as exc:
            return err(f"Could not delete {name}'s folder: {exc}", 500)
        argv = [git, "clone", url, str(target)]
        job = RUNNER.start_command("reset", f"Hard reset · {name}", argv, str(REPO_ROOT))
    else:  # build — build/test ONLY this student via the single-solution script
        verification = (week_rubric(week) or {}).get("verification", "nunit")
        script, label = resolve_build_one(verification)
        if script is None:
            return err("Nothing to build for a written-response week.", 400)
        if not any(stu_dir.glob("*.sln")):
            return err(f"No submission to build for {name}.", 400)
        if RUNNER.is_busy():
            return err("A job is already running. Wait for it to finish or stop it.", 409)
        if not (scripts_dir(cfg) / script).exists():
            return err(f"Script not found: {script}", 500)
        bash_exe = resolve_bash(cfg)
        if not bash_is_usable(bash_exe):
            return err("Git Bash not found — install Git for Windows or set bashPath in config.json.", 400)
        # The single-solution script takes the student dir directly; `force` deletes any existing
        # evidence and rebuilds, otherwise it skips a student that already has output.
        rel_stu = f"{cfg.get('gradingDir', 'grading')}/{folder.name}/{name}"
        args = [rel_stu, *(["force"] if force else [])]
        job = RUNNER.start(
            "build", f"Build · {name}", scripts_dir(cfg) / script, args, REPO_ROOT, bash_exe
        )

    if job is None:
        return err("A job is already running. Wait for it to finish or stop it.", 409)
    return jsonify(job_payload(job))


@app.route("/api/job/<job_id>")
def api_job(job_id):
    """The poll endpoint: return a job's latest state and any new output lines.

    The browser calls this repeatedly while a job runs, passing ?since=N so it only gets lines it
    hasn't seen yet. Returns 404 if the job id is unknown (e.g. the server restarted).
    """
    job = RUNNER.get(job_id)
    if job is None:
        return jsonify({"exists": False, "id": job_id}), 404
    since = request.args.get("since", default=0, type=int)
    payload = job_payload(job, since)
    payload["exists"] = True
    return jsonify(payload)


@app.route("/api/run/current")
def api_run_current():
    """Return the most recent job, so the console can re-attach after a page reload. None if there is none."""
    job = RUNNER.current
    if job is None:
        return jsonify({"exists": False})
    payload = job_payload(job)
    payload["exists"] = True
    return jsonify(payload)


@app.route("/api/run/stop", methods=["POST"])
def api_run_stop():
    """Stop the running job (the Stop button). POST {jobId}. Returns {stopped: True/False}."""
    data = request.get_json(silent=True) or {}
    job_id = data.get("jobId")
    ok = RUNNER.stop(job_id) if job_id else False
    return jsonify({"stopped": ok})


# Start the local web server when you run `python app/app.py`.
#   host 127.0.0.1 = your machine only (not shared on the network).
#   debug=True     = auto-reload on code changes and show errors in the browser. Safe to leave on
#                    because the server is bound to 127.0.0.1 above — the debugger isn't reachable
#                    off this machine. (A deliberate choice for a single-user local grading tool.)
#   threaded=True  = handle more than one request at a time (needed so polling works during a job).
if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True, threaded=True)
