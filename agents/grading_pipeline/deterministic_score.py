"""Scores "test"-type rubric criteria straight from test.out, and applies the three hard rules.

WHAT THIS FILE IS
Python, not Claude, scores every rubric criterion whose type is "test" — the pass/fail evidence
already fully determines the score, so there's no judgment call to make. This reuses
app/grading_core.py's parsing (the exact same code the dashboard's own cross-check uses), so an
AI-graded "test" score can never quietly disagree with what the dashboard re-derives later. This file
also applies the three special-case "hard rules" (no submission / doesn't compile / not pushed)
BEFORE any of that — a student who trips one of those never needs a Claude call at all.

WHY THIS RUNS BEFORE CLAUDE IS EVEN ASKED ANYTHING
It's cheaper and more reliable: no API call, no chance of a judgment mistake, for the exact criteria
where the answer is already fully determined by test.out.
"""

import grading_core

HARD_RULE_NO_SUBMISSION = "No submission found."
HARD_RULE_NO_COMPILE = "Your code does not compile."
HARD_RULE_NOT_PUSHED = (
    "It looks like your changes aren't pushed to the repository. Please push your changes and then resubmit."
)


def hard_rule_for(student_dir, evidence_path):
    """Check the three special cases that override every other grading rule.

    student_dir     the student's real folder (used only to check for a `.sln` file).
    evidence_path    where test.out/run.out is for this student (may be a fixed, auto-fixed copy).
    Returns: the hard-rule comment string, or None if none apply (meaning: proceed to normal scoring).
    """
    has_sln = any(student_dir.glob("*.sln"))
    if not has_sln:
        return HARD_RULE_NO_SUBMISSION
    if not evidence_path.exists():
        return HARD_RULE_NO_COMPILE
    info = grading_core.parse_evidence(evidence_path)
    if info["commits"] == 1:
        return HARD_RULE_NOT_PUSHED
    return None


def score_test_criteria(rubric, evidence_path):
    """Score every "test"-type criterion in the rubric from one student's evidence file.

    Only "test"-type criteria are scored here — "quality"/"written"/"manual" criteria need Claude's
    judgment and are left out of the returned dict for claude_grader.py to fill in later.

    A partial-credit tier is picked when some (not all, not none) mapped tests pass. rubrics.json
    documents each criterion's discrete point tiers but not a formula mapping "3 of 5 tests passed"
    to a specific tier, so this takes the middle documented tier as a reasonable default. (In this
    rubric, "test"-type criteria only ever have two or three tiers, so "the middle one" is the
    single partial-credit option when there is one.)

    rubric         the week's rubric dict.
    evidence_path  the student's test.out/run.out file.
    Returns: ({criterion_id: score or None}, raw_evidence_info) — raw_evidence_info is
             {"passed", "failed", "commits", "results"} from grading_core.parse_evidence, so later
             stages can reuse it without re-reading the file.
    """
    crits = (rubric or {}).get("criteria", [])
    has_evidence = evidence_path.exists()
    info = grading_core.parse_evidence(evidence_path) if has_evidence else {
        "passed": 0, "failed": 0, "commits": None, "results": {},
    }
    assigned = grading_core.assign_tests_to_criteria(crits, info["results"])

    scores = {}
    for idx, crit in enumerate(crits):
        if crit.get("type") != "test":
            continue                                      # Claude scores these, not us
        points = crit.get("points") or []
        if not points:
            continue
        auto = grading_core.criterion_auto(crit, assigned[idx], info["results"], has_evidence)
        if not auto or not auto.get("tested"):
            scores[crit["id"]] = None                      # no evidence to score from yet
        elif auto["allPass"]:
            scores[crit["id"]] = points[0]                  # points is highest-first: full marks
        elif auto["nonePass"]:
            scores[crit["id"]] = points[-1]                 # lowest tier (usually 0)
        else:
            # Partial credit — see the docstring above for why "the middle tier" is the tie-break.
            scores[crit["id"]] = points[len(points) // 2]
    return scores, info
