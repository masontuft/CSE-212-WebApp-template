"""CLI entrypoint for the AI grading agent: `python -m agents.grading_pipeline --week NN --roster slug`.

WHAT THIS FILE IS
Runs the whole pipeline for one week+section, in order, printing progress to stdout as it goes (see
run() below for the exact order). This is meant to be started as a background job by the Flask
app (app/app.py's POST /api/agent/grade, via jobs.py's RUNNER.start_command), so every print()
streams live into the dashboard's console panel exactly like the existing Build/Sync buttons — but
it also runs fine directly from a terminal for testing.

EXIT CODE: 0 on success, 1 on any failure (bad selection, missing rubric, or the leak check finding
something) — jobs.py's existing "done" vs "error" status logic reads this without any changes.
"""

import argparse
import shutil
import sys
from pathlib import Path

_APP_DIR = Path(__file__).resolve().parents[2] / "app"
if str(_APP_DIR) not in sys.path:
    sys.path.insert(0, str(_APP_DIR))

import app as dashboard  # noqa: E402 — the Flask app module, used only for its config/path helpers

from . import assemble, autofix, claude_grader, deterministic_score, injection_scan, leak_check, mask, roster  # noqa: E402


def parse_args(argv=None):
    """Parse --week/--roster from the command line. Returns an argparse.Namespace."""
    parser = argparse.ArgumentParser(description="Run the AI grading agent for one week+section.")
    parser.add_argument("--week", required=True, help='the week code, e.g. "01"')
    parser.add_argument("--roster", required=True, help='the roster slug, e.g. "sample_roster"')
    return parser.parse_args(argv)


def _run_autofix_stage(students, section_folder, verification, cfg):
    """Try an auto-fix for every student whose build failed. See autofix.py for the full rules.

    students       the ordered roster list.
    section_folder  the real section folder.
    verification    the week's verification style ("nunit"/"console"/"written").
    cfg             the loaded config.json.
    Returns: (overrides, notes) — overrides is {real folder name: Path to a fixed evidence file},
             notes is {real folder name: the disclosure sentence}. Both empty for written weeks
             (nothing to build) or when nothing needed fixing.
    """
    overrides, notes = {}, {}
    if verification == "written":
        return overrides, notes

    bash_exe = dashboard.resolve_bash(cfg)
    script_name = "runOne.sh" if verification == "console" else "testOne.sh"
    test_one_script = dashboard.scripts_dir(cfg) / script_name
    work_root = dashboard.REPO_ROOT / ".agent-work" / f"{section_folder.name}-w{week}" / "autofix"

    for student in students:
        stu_dir = section_folder / student["folder"]
        if not stu_dir.is_dir():
            continue
        attempt_dir = work_root / student["folder"]
        result = autofix.try_autofix(stu_dir, attempt_dir, test_one_script, bash_exe)
        if result["fixed"]:
            print(f"  auto-fixed: {student['folder']}", flush=True)
            overrides[student["folder"]] = result["test_out"]
            notes[student["folder"]] = result["description"]
    return overrides, notes


def run(week, slug):
    """Run the whole grading pipeline for one week+section. Returns 0 on success, 1 on failure.

    Order: auto-fix any failed builds -> mask everyone who submitted -> HARD-STOP if the leak check
    finds anything -> soft-flag any injection attempts -> score "test"-type criteria deterministically
    and apply the three hard rules -> have Claude score the rest -> unmask and write the two
    .proposed files. Every stage prints progress, unbuffered, so it streams live into the dashboard's
    console panel via the existing job runner.
    """
    print(f"Loading config for week {week}, roster {slug}...", flush=True)
    cfg = dashboard.load_config()
    if not dashboard.valid_selection(cfg, week, slug):
        print(f"ERROR: unknown week {week} or roster {slug}.", flush=True)
        return 1

    rubric = dashboard.week_rubric(week)
    if not rubric:
        print(f"ERROR: no rubric found for week {week} in app/rubrics.json.", flush=True)
        return 1

    section_folder = dashboard.week_folder(cfg, week, slug)
    if not section_folder.exists():
        print(f"ERROR: section folder not found: {section_folder}", flush=True)
        return 1

    roster_entry = next((r for r in cfg.get("rosters", []) if r["slug"] == slug), None)
    if not roster_entry:
        print(f"ERROR: unknown roster slug: {slug}", flush=True)
        return 1
    students = roster.read_roster(dashboard.rosters_dir(cfg) / roster_entry["csv"])
    print(f"Roster loaded: {len(students)} students.", flush=True)

    verification = rubric.get("verification", "nunit")
    evidence_name = "run.out" if verification == "console" else "test.out"

    work_root = dashboard.REPO_ROOT / ".agent-work" / f"{section_folder.name}-w{week}"
    shutil.rmtree(work_root, ignore_errors=True)
    work_root.mkdir(parents=True, exist_ok=True)

    print("Checking for minor build errors to auto-fix...", flush=True)
    autofix_overrides, autofix_notes = _run_autofix_stage(students, section_folder, verification, cfg)

    print("Masking student submissions...", flush=True)
    mapping = mask.assign_pseudonyms(students)
    masked_root = mask.mask_section(section_folder, mapping, rubric, work_root, evidence_name, autofix_overrides)

    print("Running the leak check...", flush=True)
    findings = leak_check.scan_masked_dir(masked_root, students)
    if findings:
        print("LEAK CHECK FAILED — stopping before any Claude call:", flush=True)
        for f in findings:
            print(f"  {f['file']}: {f['matches']}", flush=True)
        shutil.rmtree(work_root, ignore_errors=True)
        return 1
    print("Leak check passed — no identifying information found.", flush=True)

    injection_flags_by_pseudonym = {}
    for pseudonym in mapping:
        flags = []
        for text in mask.read_masked_files(masked_root / pseudonym).values():
            flags.extend(injection_scan.scan_for_injection(text))
        if flags:
            print(f"  injection scan flagged {pseudonym}: {flags}", flush=True)
        injection_flags_by_pseudonym[pseudonym] = flags

    print("Scoring test-backed criteria and applying hard rules...", flush=True)
    extra_comment_by_name = {}
    det_scores_by_pseudonym = {}
    hard_ruled_pseudonyms = set()
    for pseudonym, student in mapping.items():
        real_dir = section_folder / student["folder"]
        evidence_path = autofix_overrides.get(student["folder"]) or (real_dir / evidence_name)
        rule = deterministic_score.hard_rule_for(real_dir, evidence_path)
        note = autofix_notes.get(student["folder"])
        extra_comment_by_name[student["folder"]] = " ".join(p for p in (rule, note) if p) or None
        if rule:
            hard_ruled_pseudonyms.add(pseudonym)
            det_scores_by_pseudonym[pseudonym] = {}
        else:
            scores, _info = deterministic_score.score_test_criteria(rubric, evidence_path)
            det_scores_by_pseudonym[pseudonym] = {
                cid: {"score": val, "note": ""} for cid, val in scores.items() if val is not None
            }

    print("Scoring judgment-needed criteria with Claude...", flush=True)
    judgment_criteria = [c for c in rubric.get("criteria", []) if c.get("type") in ("quality", "written", "manual")]
    if rubric.get("feedbackProfile"):
        instructions_path = Path(__file__).with_name("final-project-feedback.md")
        instructions = instructions_path.read_text(encoding="utf-8")
        # Attach trusted pipeline guidance separately from student evidence.
        judgment_criteria = [dict(c, feedbackInstructions=instructions) for c in judgment_criteria]
    model = cfg.get("agentModel", "claude-sonnet-4-6")
    all_scores_by_pseudonym = {}
    for pseudonym in mapping:
        base = dict(det_scores_by_pseudonym.get(pseudonym, {}))
        if pseudonym in hard_ruled_pseudonyms:
            # A hard-ruled student gets 0 on everything — no Claude call needed.
            for c in rubric.get("criteria", []):
                base.setdefault(c["id"], {"score": 0, "note": ""})
            all_scores_by_pseudonym[pseudonym] = base
            continue
        evidence_by_file = mask.read_masked_files(masked_root / pseudonym)
        judged = claude_grader.grade_student(
            pseudonym, judgment_criteria, evidence_by_file,
            injection_flags_by_pseudonym.get(pseudonym, []), model=model,
        )
        base.update(judged)
        all_scores_by_pseudonym[pseudonym] = base
        print(f"  graded {pseudonym}", flush=True)

    print("Unmasking and writing proposed report files...", flush=True)
    scores_by_name = assemble.unmask_scores(mapping, all_scores_by_pseudonym)
    csv_text = assemble.build_class_report_csv(rubric, scores_by_name, extra_comment_by_name)
    md_text = assemble.build_evaluation_md(
        rubric.get("title") or rubric.get("label", ""), rubric, scores_by_name, extra_comment_by_name,
    )
    reports = dashboard.report_folder(cfg, week, slug)
    reports.mkdir(parents=True, exist_ok=True)
    csv_path, md_path = assemble.write_proposed_files(reports, csv_text, md_text)
    print(f"Wrote {csv_path.name} and {md_path.name}.", flush=True)

    shutil.rmtree(work_root, ignore_errors=True)
    print("Done.", flush=True)
    return 0


def main(argv=None):
    """Entry point for `python -m agents.grading_pipeline`. Returns the process exit code."""
    args = parse_args(argv)
    return run(args.week, args.roster)


if __name__ == "__main__":
    sys.exit(main())
