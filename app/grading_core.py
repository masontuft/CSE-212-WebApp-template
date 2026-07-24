"""Turns a results file (test.out) plus a rubric into per-criterion scores and warnings.

WHAT THIS FILE IS
This is the pure "scoring math" the dashboard uses to auto-derive a status/score for each rubric
criterion from a student's test.out, and to flag a recorded grade that disagrees with the tests. It
has NO Flask code and no other web-app machinery in it — it only reads text and rubric dictionaries
and returns plain Python values. That makes it safe to import from anywhere, including a
non-web-server script like the AI grading agent (agents/grading_pipeline/), without dragging in the
whole Flask app.

WHY IT'S SEPARATE FROM app.py
Both the dashboard (app/app.py) and the AI grading agent need to turn a test.out file into the exact
same pass/fail counts and per-criterion scores. Keeping that logic in one place means the AI agent's
"test"-type scores can never quietly disagree with what the dashboard's own cross-check
(criterion_flag) re-derives later — they're the same code, not two copies that could drift apart.

MAIN PIECES
  parse_evidence()            read a test.out file, count pass/fail, find "Total commits: N".
  assign_tests_to_criteria()  work out which test names belong to which rubric criterion.
  criterion_auto()            auto-score one test-backed criterion from its test results.
  criterion_status()          turn a score + auto-result into a short status word for the UI.
  criterion_flag()            catch a recorded score that disagrees with the test evidence.
  build_criteria()            put all of the above together: one record per rubric criterion.

New here? See docs/GLOSSARY.md for "criterion", "rubric", "evidence file", and "regex".
"""

import re

PASS_MARK = "✅"
FAIL_MARK = "❌"
COMMIT_RE = re.compile(r"Total commits:\s*(\d+)")
# A test.out result line, e.g. "✅  Passed TestFindPairs1 [136 ms]" / "❌  Failed TestX [..]".
TEST_RE = re.compile(r"^(" + PASS_MARK + "|" + FAIL_MARK + r")\s+(?:Passed|Failed)\s+(\S+)")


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
# in app.py). load_report() (the parsed CSV, in app.py) is the recorded grade. If a distinct AI
# artifact is ever wanted, add it at one spot here rather than threading a second source through
# build_criteria.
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
