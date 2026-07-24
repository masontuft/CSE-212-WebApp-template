# CSE 212 Grading Agent Guide

## What It Does

Grades CSE 212 "Prove" assignments. Fetches the assignment page, derives correct answers/rubric, reads each student's submission, and produces **two output files**: one CSV with every student's scores, and one Markdown file with the rubric summary plus per-student notes for any flags or deductions.

---

## Agent Quickstart

1. Provide: assignment name, assignment URL, student submissions
2. Agent fetches the URL, derives the rubric and correct answers
3. Agent grades each student against the rubric
4. Agent writes two files at the grading-folder root: `class-report.csv` and `test_evaluation.md`

---

## Output Structure

Two files, both written at the grading-folder root (not per-student):

```
class-report.csv
├── Column 1: StudentName
├── One column per rubric item (exact point values only — no in-between partials)
├── Total
└── Comment (teacher-voice; blank for 100% students)

test_evaluation.md
├── Rubric summary (item, point options)
├── Results matrix (students × rubric items, scores, total)
└── Notes — one section per student with a flag or deduction (1 sentence each)
```

The CSV is the entry-ready gradebook. The MD explains any flags or deductions so the TA can review and spot grading errors before entering scores. Notes are for the TA only — factual, no warm tone. Students who earned full marks with no flags need no note.

---

## Inputs

| Input | Description |
|-------|-------------|
| Assignment name | e.g., `W06 Prove` |
| Assignment URL | e.g., `https://byui-cse.github.io/cse212-csharp/lesson06/prove` |
| Student submissions | One folder (code) or `.docx` (written-response) per student, accessible by path |

---

## Pitfalls

**Don't grade before fetching.** The correct answers depend on the actual code in the assignment — never rely on memory for what the assignment asked.

**Unreadable / missing submission.** If a submission can't be read, add a row with all ❓ and a note flagging it. For code assignments: no `*.sln` → no submission (score 0); no `test.out` → does not compile; `Total commits: 1` → not pushed (see error_handling in the JSON).

**Two files, not per-student.** Write exactly one `class-report.csv` and one `test_evaluation.md` at the grading-folder root — never one file per student.

---

## Implementation note (real runtime, in `grading_pipeline/`)

The actual runnable implementation lives in [`grading_pipeline/`](grading_pipeline/) (invoked as
`python -m agents.grading_pipeline --week NN --roster slug`), built to this spec with two
deliberate additions/deviations, both decided during the Phase 4 planning pass:

- **The rubric is read from `app/rubrics.json`, never fetched live.** This spec's Step 1 says to
  fetch the assignment URL and derive the rubric — the real implementation skips that: rubrics.json
  is already this project's curated, versioned single source of truth for scoring (see CLAUDE.md), so
  re-deriving it from a live web page on every run would add a network dependency and HTML-parsing
  fragility for no benefit.
- **A FERPA de-identification gate wraps grading.** Real student names never reach Claude — see
  `grading_pipeline/mask.py`, `leak_check.py`, and `injection_scan.py`. Everything in this document
  about *what* gets graded and *how it's scored* still applies exactly as written; the pipeline adds
  *how student identity is protected* around it.

---

## Key Files

- `cse212_grading_agent.json` — system prompt, output template, validation
- `cse212_grading_agent.md` — this file
- `grading_pipeline/` — the actual runnable implementation of this spec (see the note above)
