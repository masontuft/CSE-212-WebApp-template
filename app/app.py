"""CSE 212 grading dashboard — local, read-only Flask app.

Additive and non-destructive: this only READS the existing `grading/` folders one level up
from this file. It never modifies any existing script, submission, or report.

Phase 2.5 adds rubric-driven status: `rubrics.json` defines, per week, the verification
style (nunit / console / written) and the scoring criteria. The scanner branches on the
verification style, auto-scores test-backed criteria from the evidence file, and joins any
existing `class-report.csv` grades to the criteria positionally (CSV headers are not
standardized across weeks). See PLAN.md for the full plan and on-disk layout.
"""

import csv
import json
import os
import re
import shutil
import stat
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
    """rmtree onexc handler: clear the read-only bit (Windows `.git/objects/**`) and retry."""
    os.chmod(path, stat.S_IWRITE)
    func(path)


def force_rmtree(path):
    """shutil.rmtree that survives Windows read-only files (git pack/object files)."""
    shutil.rmtree(path, onexc=_rm_onexc)

# The scripts call `dotnet`, which is only on PATH under Git-for-Windows bash here —
# NOT WSL's bash.exe (the first `bash` on PATH). Pin to a dotnet-capable bash; a
# `bashPath` in config.json overrides the probe.
GIT_BASH_CANDIDATES = (
    r"C:\Program Files\Git\bin\bash.exe",
    r"C:\Program Files\Git\usr\bin\bash.exe",
)


def resolve_bash(cfg):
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
    override = cfg.get("gitPath")
    if override and Path(override).exists():
        return override
    for cand in GIT_CANDIDATES:
        if Path(cand).exists():
            return cand
    return shutil.which("git") or "git"


def load_roster_github(cfg, slug):
    """Map student folder name -> GitHub username from the roster CSV (`Folder,github`)."""
    roster = next((r for r in cfg.get("rosters", []) if r["slug"] == slug), None)
    if not roster:
        return {}
    out = {}
    try:
        with open(rosters_dir(cfg) / roster["csv"], encoding="utf-8-sig", newline="") as fh:
            for row in csv.reader(fh):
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
    with open(CONFIG_PATH, encoding="utf-8") as fh:
        return json.load(fh)


def load_rubrics():
    try:
        with open(RUBRICS_PATH, encoding="utf-8") as fh:
            return json.load(fh)
    except OSError:
        return {"weeks": {}}


def week_rubric(week):
    return load_rubrics().get("weeks", {}).get(week)


def grading_dir(cfg):
    return REPO_ROOT / cfg.get("gradingDir", "grading")


def scripts_dir(cfg):
    return REPO_ROOT / cfg.get("scriptsDir", "scripts")


def rosters_dir(cfg):
    return REPO_ROOT / cfg.get("rostersDir", "rosters")


def week_folder(cfg, week, slug):
    return grading_dir(cfg) / f"{cfg['semesterPrefix']}-prove-{week}-{slug}"


def evidence_path(stu_dir, verification):
    """The file the verification style produces: run.out for console weeks, else test.out."""
    return stu_dir / ("run.out" if verification == "console" else "test.out")


def parse_evidence(path):
    """Parse an evidence file into pass/fail counts, commit count, and per-test results.

    Works for nunit `test.out` (✅/❌ result lines). For console `run.out` there are no
    per-test lines, so results stays empty — that's expected and handled downstream.
    """
    passed = failed = 0
    commits = None
    results = {}  # test name -> bool (passed)
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return {"passed": 0, "failed": 0, "commits": None, "results": {}}
    for line in text.splitlines():
        stripped = line.lstrip()
        match = TEST_RE.match(stripped)
        if match:
            ok = match.group(1) == PASS_MARK
            results[match.group(2)] = ok
            passed += int(ok)
            failed += int(not ok)
        commit_match = COMMIT_RE.search(line)
        if commit_match:
            commits = int(commit_match.group(1))
    return {"passed": passed, "failed": failed, "commits": commits, "results": results}


def load_report(folder):
    """Parse class-report.csv into {student: {total, comment, items: [{label, value}]}}.

    Headers are NOT standardized across weeks (e.g. W04 uses `Total (40)` / `Student`,
    W05 uses `Total` / `StudentName`), so the Total and Comment columns are matched by
    prefix and the remaining columns are treated as the rubric items, in order.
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
    lower = [h.strip().lower() for h in header]
    def _col(key):
        exact = next((i for i, h in enumerate(lower) if h == key), None)
        return exact if exact is not None else next((i for i, h in enumerate(lower) if h.startswith(key)), None)
    total_i = _col("total")
    comment_i = _col("comment")
    # Rubric-item columns are everything except the name (col 0), Total and Comment.
    item_idxs = [i for i in range(1, len(header)) if i not in (total_i, comment_i)]

    def cell(row, i):
        return row[i].strip() if i is not None and i < len(row) else ""

    for row in rows[1:]:
        if not row or not row[0].strip():
            continue
        name = row[0].strip()
        result[name] = {
            "total": cell(row, total_i),
            "comment": cell(row, comment_i),
            "items": [{"label": header[i].strip(), "value": cell(row, i)} for i in item_idxs],
        }
    return result


def extract_eval_section(folder, name):
    """Return the markdown block for one student from test_evaluation.md (## or ### Name)."""
    path = folder / "test_evaluation.md"
    if not path.exists():
        return None
    text = path.read_text(encoding="utf-8", errors="replace")
    lines = text.splitlines()
    heading_re = re.compile(r"^#{2,3}\s+" + re.escape(name) + r"(?:\s.*)?$")
    start = next((i for i, ln in enumerate(lines) if heading_re.match(ln.strip())), None)
    if start is None:
        return None
    out = [lines[start]]
    for ln in lines[start + 1:]:
        if re.match(r"^#{1,3}\s+", ln):
            break
        out.append(ln)
    return "\n".join(out).strip()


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
    return {
        "tested": True,
        "passed": npass,
        "total": total,
        "allPass": npass == total,
        "nonePass": npass == 0,
    }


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
    """Normalize a column/criterion label for matching: lowercase, drop a trailing ' - …' or ' (…' qualifier."""
    s = (s or "").strip().lower()
    for sep in (" - ", " ("):
        if sep in s:
            s = s.split(sep, 1)[0].strip()
    return s


def _grade_for(crit, report_items, idx):
    """Recorded grade for a criterion: by `id` first (the documented join key), then by label,
    else positional (legacy fallback). CSV headers like `Q1 (/5)` normalize to the criterion id,
    so the join follows the column's *meaning* rather than its position whenever the header names it."""
    if not report_items:
        return None
    for key in (crit.get("id"), crit.get("label")):  # id is the intended join key; label is a fallback
        want = _norm_label(key)
        if want:
            for it in report_items:
                if _norm_label(it.get("label")) == want:
                    return it.get("value")
    return report_items[idx]["value"] if idx < len(report_items) else None


def _as_number(value):
    """Parse a recorded grade/total cell to a float, or None if it isn't numeric (blank, '—', '❓')."""
    try:
        return float(str(value).strip())
    except (TypeError, ValueError):
        return None


def criterion_flag(crit, auto, grade):
    """Flag a recorded grade that contradicts the test evidence (None when consistent / not checkable).

    Fires only for test-backed criteria that have a numeric grade and real test evidence. Type-aware:
    a `quality` criterion legitimately scores below max when its tests pass (the efficiency tier is
    human/agent judgment), so that is never flagged — only strong contradictions are.
    """
    if not auto or not auto.get("tested"):
        return None
    gn = _as_number(grade)
    if gn is None:
        return None
    points = crit.get("points") or []
    mx = max(points) if points else None
    passed, total = auto.get("passed", 0), auto.get("total", 0)
    if mx is not None and gn >= mx and not auto.get("allPass"):
        return {"kind": "full-marks-failing", "message": f"Full marks but only {passed}/{total} mapped tests pass"}
    if crit.get("type") == "test" and gn <= 0 and auto.get("allPass"):
        return {"kind": "zero-all-pass", "message": f"0 recorded but all {total} mapped tests pass"}
    if crit.get("type") != "test" and gn > 0 and auto.get("nonePass"):
        return {"kind": "credit-none-pass", "message": f"Credit recorded but 0/{total} mapped tests pass"}
    return None


# Grade source-of-truth hierarchy (see app/TODO_4.md #3).
#   The AI grading agent (agents/cse212_grading_agent) OVERWRITES class-report.csv + test_evaluation.md,
#   so "AI-graded results" and the parsed CSV are the SAME artifact — there is no separate AI code path
#   to wire. What survives from the hierarchy is the cross-check the agent was meant to enable: compare
#   the recorded grade against the test evidence and flag contradictions (criterion_flag above +
#   student_review_flags below). loaded_report() (parsed class-report.csv) is the recorded grade; the
#   raw CSV is the last-resort fallback. If a DISTINCT AI artifact is ever wanted (provenance, or an
#   AI-vs-recorded diff), add it behind a single grade-source seam here rather than threading a second
#   source through build_criteria.
def build_criteria(rubric, results, has_evidence, report_items):
    """One status record per rubric criterion, joining auto-status and CSV grade (by label, else positional)."""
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
    """The slice of a week's rubric the UI needs to draw columns + tooltips."""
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
    verification = (rubric or {}).get("verification", "nunit")
    has_sln = any(stu_dir.glob("*.sln"))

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
            "state": "submitted" if has_sln else "no-submission",
        }

    evidence = evidence_path(stu_dir, verification)
    has_ev = evidence.exists()
    info = parse_evidence(evidence) if has_ev else {"passed": 0, "failed": 0, "commits": None, "results": {}}

    if not has_sln:
        state = "no-submission"
    elif not has_ev:
        state = "no-compile"
    elif info["commits"] == 1:
        state = "not-pushed"
    elif verification == "console":
        # Console output isn't self-grading (no per-test pass/fail) — built, needs review.
        state = "built"
    elif info["failed"] > 0:
        state = "failing"
    elif info["passed"] > 0:
        state = "pass"
    else:
        state = "tested"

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
    """Top-level 'review this grade' reasons: a graded-but-not-really-submitted state plus every
    per-criterion contradiction (criterion_flag). Empty list when the grade matches the evidence."""
    flags = []
    total_num = _as_number(total)
    if graded and total_num and total_num > 0 and state in STATE_REVIEW_PHRASE:
        flags.append(f"Scored {total} but {STATE_REVIEW_PHRASE[state]}")
    for c in criteria or []:
        if c.get("flag"):
            flags.append(f"{c['label']}: {c['flag']['message']}")
    return flags


@app.route("/")
def index():
    return render_template("index.html", active_page="dashboard")


@app.route("/admin")
def admin():
    return render_template("admin.html", active_page="admin")


@app.route("/api/config")
def api_config():
    return jsonify(load_config())


@app.route("/api/rubric")
def api_rubric():
    week = request.args.get("week")
    if not week:
        abort(400, "week is required")
    rubric = week_rubric(week)
    if not rubric:
        return jsonify({"exists": False, "week": week})
    return jsonify({"exists": True, "week": week, "rubric": rubric})


@app.route("/api/status")
def api_status():
    cfg = load_config()
    week = request.args.get("week")
    slug = request.args.get("roster")
    if not week or not slug:
        abort(400, "week and roster are required")
    if not valid_selection(cfg, week, slug):
        abort(400, "Unknown week or roster.")

    rubric = week_rubric(week)
    meta = rubric_meta(rubric)
    folder = week_folder(cfg, week, slug)
    if not folder.exists():
        return jsonify(
            {"exists": False, "folder": folder.name, "students": [], "summary": {}, "rubric": meta}
        )

    report = load_report(folder)
    students = []
    for entry in sorted(folder.iterdir(), key=lambda p: p.name.lower()):
        if not entry.is_dir():
            continue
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
    cfg = load_config()
    week = request.args.get("week")
    slug = request.args.get("roster")
    name = request.args.get("name")
    if not week or not slug or not name:
        abort(400, "week, roster and name are required")
    if not valid_selection(cfg, week, slug):
        abort(400, "Unknown week or roster.")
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
    cfg = load_config()
    week = request.args.get("week")
    slug = request.args.get("roster")
    kind = request.args.get("kind", "csv")
    if not week or not slug:
        abort(400, "week and roster are required")
    if not valid_selection(cfg, week, slug):
        abort(400, "Unknown week or roster.")
    folder = week_folder(cfg, week, slug)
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
    """Core validator over raw CSV lines (no file I/O), so it can check both saved files and
    unsaved editor text. Returns {rows, summary, dominantShape, dominantLabel}."""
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

    # Pass 2 — score folder style against the file's own convention, then finalize each row.
    for r in pending:
        if r["folder"]:
            if r["shape"] == "other":
                r["warnings"].append("Folder name has an unexpected shape (not PascalCase or underscore-separated).")
            elif dominant and r["shape"] != dominant:
                r["warnings"].append(f"Folder style differs from the rest of this roster (mostly {SHAPE_LABEL[dominant]}).")
        del r["shape"]
        r["level"] = "error" if r["errors"] else ("warning" if r["warnings"] else "ok")
        out["rows"].append(r)
        out["summary"]["total"] += 1
        out["summary"][{"error": "errors", "warning": "warnings", "ok": "ok"}[r["level"]]] += 1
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
    backup_then_write(CONFIG_PATH, json.dumps(cfg, indent=2, ensure_ascii=False) + "\n")


@app.route("/api/admin")
def api_admin():
    return jsonify(admin_snapshot(load_config()))


@app.route("/api/admin/semester", methods=["POST"])
def api_admin_semester():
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
    created = [ln[len("created "):] for ln in lines if ln.startswith("created ")]
    existing = [ln[len("exists "):] for ln in lines if ln.startswith("exists ")]
    if created:
        invalidate_grading_inventory()  # new folders should appear in the next scan immediately
    return jsonify({
        "scaffolded": True, "prefix": check["value"], "roster": roster["slug"],
        "created": created, "existing": existing,
    })


# --- Phase 6d: storage cleanup — inventory grading/ and delete old semesters / stray folders.
# Destructive, so deletion is done here in Python with strict path guards (no rm -rf script):
# only direct children of grading/, and never the active semester. ---

def dir_size(path):
    """Total bytes of all files under path (recursive), via os.scandir so each entry is stat'd
    once during iteration — noticeably faster than os.walk + getsize over many tiny git objects."""
    total = 0
    try:
        with os.scandir(path) as it:
            for entry in it:
                try:
                    if entry.is_dir(follow_symlinks=False):
                        total += dir_size(entry.path)
                    else:
                        total += entry.stat(follow_symlinks=False).st_size
                except OSError:
                    pass
    except OSError:
        pass
    return total


# The grading/ size walk is O(all files) (~seconds over a semester of git clones), so cache it
# briefly: a disk-usage estimate doesn't need to be live, and repeat "Scan storage" clicks become
# instant. Any code path that adds/removes grading/ folders calls invalidate_grading_inventory().
_GRADING_INV_CACHE = {"key": None, "ts": 0.0, "data": None}
_GRADING_INV_TTL = 30  # seconds


def invalidate_grading_inventory():
    _GRADING_INV_CACHE.update(key=None, ts=0.0, data=None)


def grading_inventory(cfg, max_age=_GRADING_INV_TTL):
    """List grading/ subfolders grouped by semester prefix, with sizes; flag the active semester.
    Cached for `max_age` seconds (pass 0 to force a fresh walk)."""
    gdir = grading_dir(cfg)
    active = cfg.get("semesterPrefix")
    key = (str(gdir), active)
    now = time.time()
    if (
        max_age
        and _GRADING_INV_CACHE["data"] is not None
        and _GRADING_INV_CACHE["key"] == key
        and now - _GRADING_INV_CACHE["ts"] < max_age
    ):
        return _GRADING_INV_CACHE["data"]
    groups = {}
    total = 0
    if gdir.exists():
        for p in sorted(gdir.iterdir(), key=lambda x: x.name.lower()):
            if not p.is_dir():
                continue
            m = SEMESTER_FROM_FOLDER_RE.match(p.name)
            prefix = m.group(1) if m else "(unrecognized)"
            size = dir_size(p)
            total += size
            try:
                items = sum(1 for _ in p.iterdir())
            except OSError:
                items = 0
            g = groups.setdefault(
                prefix, {"prefix": prefix, "active": prefix == active, "totalBytes": 0, "folders": []}
            )
            g["folders"].append({"name": p.name, "sizeBytes": size, "itemCount": items})
            g["totalBytes"] += size

    def sort_key(g):
        if g["active"]:
            return (0, g["prefix"])
        if g["prefix"] == "(unrecognized)":
            return (2, g["prefix"])
        return (1, g["prefix"])

    result = {"activePrefix": active, "totalBytes": total, "groups": sorted(groups.values(), key=sort_key)}
    _GRADING_INV_CACHE.update(key=key, ts=now, data=result)
    return result


def folder_prefix(name):
    m = SEMESTER_FROM_FOLDER_RE.match(name)
    return m.group(1) if m else "(unrecognized)"


@app.route("/api/admin/grading")
def api_admin_grading():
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
    if deleted:
        invalidate_grading_inventory()  # deleted folders must vanish from the next scan immediately
    return jsonify({"deleted": deleted, "blocked": blocked, "errors": errors, "totalFreed": total_freed})


@app.route("/api/admin/roster-remove", methods=["POST"])
def api_admin_roster_remove():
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
    snap = job.snapshot(since)
    snap["busy"] = RUNNER.is_busy()
    return snap


def err(message, code):
    return jsonify({"error": message}), code


@app.route("/api/run", methods=["POST"])
def api_run():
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
    job = RUNNER.get(job_id)
    if job is None:
        return jsonify({"exists": False, "id": job_id}), 404
    since = request.args.get("since", default=0, type=int)
    payload = job_payload(job, since)
    payload["exists"] = True
    return jsonify(payload)


@app.route("/api/run/current")
def api_run_current():
    job = RUNNER.current
    if job is None:
        return jsonify({"exists": False})
    payload = job_payload(job)
    payload["exists"] = True
    return jsonify(payload)


@app.route("/api/run/stop", methods=["POST"])
def api_run_stop():
    data = request.get_json(silent=True) or {}
    job_id = data.get("jobId")
    ok = RUNNER.stop(job_id) if job_id else False
    return jsonify({"stopped": ok})


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True, threaded=True)
