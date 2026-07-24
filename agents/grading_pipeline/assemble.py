"""Unmasks pseudonym-keyed scores and writes the two .proposed report files.

WHAT THIS FILE IS
The very last stage, and the ONLY place a pseudonym and a real student name ever meet again after
mask.py replaced one with the other. Everything upstream of `unmask_scores()` only ever handled
"student-NNN" — this joins those scores back to real folder names using the private map, then builds
`class-report.csv.proposed` and `test_evaluation.md.proposed` in the exact format the dashboard's
`load_report()`/`extract_eval_section()` (app/app.py) already parse.

MAIN PIECES
  unmask_scores()          join pseudonym scores back to real names via the private map.
  build_class_report_csv() the CSV text.
  build_evaluation_md()    the Markdown text.
  write_proposed_files()   write both as `.proposed` (never the real filenames directly).
"""

import csv
import io


def unmask_scores(mapping, scores_by_pseudonym):
    """Join pseudonym-keyed scores back to real student folder names.

    mapping              {pseudonym: {"folder": str, "github": str}} from mask.assign_pseudonyms.
    scores_by_pseudonym  {pseudonym: {criterion_id: {"score", "note"}}}.
    Returns: {real folder name: {criterion_id: {"score", "note"}}}.
    """
    return {
        mapping[pseudonym]["folder"]: scores
        for pseudonym, scores in scores_by_pseudonym.items()
        if pseudonym in mapping
    }


def _row_values(crits, row_scores):
    """Pull out this student's score for every criterion, in rubric order. 0 for anything missing."""
    return [row_scores.get(c["id"], {}).get("score") or 0 for c in crits]


def build_class_report_csv(rubric, scores_by_name, extra_comment_by_name):
    """Build class-report.csv's text: StudentName, one column per criterion id, Total, Comment.

    Column headers are the criterion `id`s exactly (not labels) — that's the join key the dashboard's
    load_report() expects, per HANDOFF.md's documented contract.

    rubric                 the week's rubric dict.
    scores_by_name         {student folder name: {criterion_id: {"score", "note"}}}.
    extra_comment_by_name  {student folder name: a hard-rule/auto-fix disclosure sentence, or None} —
                           always shown first in the Comment, ahead of any per-criterion note.
    Returns: the CSV text (a string), ready to write to class-report.csv.proposed.
    """
    crits = (rubric or {}).get("criteria", [])
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["StudentName", *(c["id"] for c in crits), "Total", "Comment"])
    for name in sorted(scores_by_name):
        row_scores = scores_by_name[name]
        values = _row_values(crits, row_scores)
        total = sum(values)
        notes = [row_scores.get(c["id"], {}).get("note") for c in crits]
        comment_parts = [n for n in notes if n]
        extra = extra_comment_by_name.get(name)
        if extra:
            comment_parts.insert(0, extra)
        writer.writerow([name, *values, total, " ".join(comment_parts)])
    return out.getvalue()


def build_evaluation_md(rubric_title, rubric, scores_by_name, extra_comment_by_name):
    """Build test_evaluation.md's text: rubric summary + results matrix + per-student notes.

    Only students with a deduction, hard rule, or auto-fix disclosure get a "## Name" block — a
    student with a perfect, clean score gets no block at all. That matches the existing contract:
    app.py's extract_eval_section() already treats a missing heading as "no evaluation" (rendered as
    "no evaluation" in the UI), not an error.

    rubric_title           e.g. "W01 Prove: Individual Assignment".
    rubric                 the week's rubric dict.
    scores_by_name         {student folder name: {criterion_id: {"score", "note"}}}.
    extra_comment_by_name  {student folder name: a hard-rule/auto-fix disclosure sentence, or None}.
    Returns: the Markdown text (a string), ready to write to test_evaluation.md.proposed.
    """
    crits = (rubric or {}).get("criteria", [])
    lines = [
        f"# {rubric_title} — Evaluation", "",
        "## Rubric Summary", "| Rubric Item | Point Options |", "|-------------|---------------|",
    ]
    for c in crits:
        lines.append(f"| {c['label']} | {' / '.join(str(p) for p in c.get('points') or [])} |")
    total_points = sum(max(c.get("points") or [0]) for c in crits)
    lines.append(f"| **Total** | **/{total_points}** |")

    lines.append("")
    lines.append("## Results")
    header = ["Student", *(c["id"] for c in crits), "Total"]
    lines.append("| " + " | ".join(header) + " |")
    lines.append("|" + "---|" * len(header))
    for name in sorted(scores_by_name):
        values = _row_values(crits, scores_by_name[name])
        total = sum(values)
        lines.append("| " + name + " | " + " | ".join(str(v) for v in values) + f" | {total}/{total_points} |")

    lines.append("")
    lines.append("## Notes")
    for name in sorted(scores_by_name):
        row_scores = scores_by_name[name]
        notes = [(c["label"], row_scores.get(c["id"], {}).get("note")) for c in crits]
        notes = [(label, note) for label, note in notes if note]
        extra = extra_comment_by_name.get(name)
        if not notes and not extra:
            continue                                    # clean, full-marks student — no block needed
        lines.append(f"### {name}")
        if extra:
            lines.append(f"- {extra}")
        for label, note in notes:
            lines.append(f"- **{label}**: {note}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def write_proposed_files(section_folder, csv_text, md_text):
    """Write class-report.csv.proposed + test_evaluation.md.proposed at the section folder root.

    section_folder  the real section folder (grading/<prefix>-prove-<NN>-<slug>/).
    csv_text        from build_class_report_csv().
    md_text         from build_evaluation_md().
    Returns: (csv_path, md_path) — the two files just written.
    """
    csv_path = section_folder / "class-report.csv.proposed"
    md_path = section_folder / "test_evaluation.md.proposed"
    csv_path.write_text(csv_text, encoding="utf-8", newline="")
    md_path.write_text(md_text, encoding="utf-8")
    return csv_path, md_path
