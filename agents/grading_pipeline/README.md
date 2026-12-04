# `grading_pipeline` — the AI grading agent (Phase 4)

This is the runnable implementation of the grading agent spec in
[`../cse212_grading_agent.md`](../cse212_grading_agent.md). The dashboard's "✨ Run grading" button
starts it as a background job; you can also run it straight from a terminal:

```
# needs ANTHROPIC_API_KEY set in your shell
python -m agents.grading_pipeline --week 01 --roster sample_roster
```

It grades one week+section and writes two **staged** files at the section-folder root —
`class-report.csv.proposed` and `test_evaluation.md.proposed` — for a TA to review before they
overwrite the real reports. It never writes the real `class-report.csv` / `test_evaluation.md`
directly; the dashboard's Approve button does that rename.

## Final-project weeks

W11 scores Playlist1 (array/list), W12 scores Playlist2 (linked list), and W13 scores
Choose **Final project** in the dashboard's Week selector. A **Final project scope**
dropdown appears in the main area: select W11, W12, W13, or **Final**. Final loads all
13 rubric criteria (850 points), including all three playlists and the recommendation.
Weekly scopes load their four criteria (250 points). Every action uses the selected
scope, including grading and report review. W14 can also run from the command line:

```bash
python -m agents.grading_pipeline --week 14 --roster <configured-roster-slug>
```

Repository prefixes are configured in app/config.json using `assignmentRepoBases`
for W11–W14 (currently `f26-final`). Cohort lookup and class/student Sync use that same
prefix. All four scopes share `grading/<prefix>-<roster-slug>/` submissions.
The final report stays at the cohort root; W11–W13 reports go under `.reviews/wNN/`
so weekly grading cannot overwrite final grades. Existing legacy weekly folders
still work when no custom prefix is set.

If final submissions already live in another checkout, set `finalProjectGradingDir`
to that checkout's absolute `grading` directory in app/config.json. This changes only
final-project source lookup, while scripts and roster settings retain their own paths.

Playlist3 (BST/dictionary). Each uses the corresponding four categories from the
final rubric: playlist 100, unit tests 50, performance tests 50, reflection 50.
Each weekly total is 250. Other implementations provide context, not extra scored
requirements. The final conclusion/recommendation is outside these weekly scores.

```bash
python -m agents.grading_pipeline --week 11 --roster <configured-roster-slug>
```

These weeks include nested C# source/test projects and root report.md as evidence.
`final-project-feedback.md` supplies detailed feedback guidance, including verified
strengths at full credit. No API call is needed just to inspect or edit that guidance.
The app retains its existing masking and leak-check gate for configured providers;
the raw chat skill in prove-solutions is a separate workflow. Review proposed files
in the dashboard before approving grades.

## The FERPA idea in one paragraph

Real student names must never reach the AI model. So before anything is sent to Claude, each
student's work is copied into a folder named with a pseudonym (`student-001`, …) and a **private**
name↔pseudonym map is kept separate. A hard **leak check** then scans the copies and stops the whole
run if any real name/email slipped through. Claude only ever grades by pseudonym; the real names are
re-attached at the very end, locally. See [`../../docs/GLOSSARY.md`](../../docs/GLOSSARY.md) for
"pseudonym / de-identification", "leak check", and "prompt injection".

## The stages (each is one file, run in this order by `__main__.py`)

| Stage | File | What it does |
|-------|------|--------------|
| 0 | `roster.py` | Read the roster CSV into an ordered list (folder name + GitHub username). |
| 1 | `autofix.py` | For a student whose code didn't compile, try one minor AI fix in a **scratch copy** (never the real folder) and re-test via the existing `testOne.sh`. Always disclosed, never a penalty. |
| 2 | `mask.py` | Copy only the files grading needs into `student-NNN/` folders; write the private map. `.docx` docs are converted to plain text here. |
| 3 | `leak_check.py` | **Hard gate** — scan the masked copies for real names/emails/git metadata; stop the run if anything is found. |
| 4 | `injection_scan.py` | **Soft flag** — note (don't obey) any "ignore the rubric"-style text in a submission. |
| 5 | `deterministic_score.py` | Score `"test"`-type criteria from `test.out` in Python (reuses `app/grading_core.py`), and apply the no-submission / no-compile / not-pushed hard rules. |
| 6 | `claude_grader.py` | Ask Claude to score only the `"quality"/"written"/"manual"` criteria, validating every score against the rubric's allowed points. |
| 7 | `assemble.py` | Join the pseudonym scores back to real names (the **only** place that happens) and write the two `.proposed` files. |

Supporting files: `prompts.py` (the Claude prompt text, which fences student content as untrusted
data) and `__init__.py` (puts `app/` on the import path so these can `import grading_core`).

## Two deliberate deviations from the original spec

1. **The rubric comes from `app/rubrics.json`, not a live web fetch** — it's already this project's
   curated single source of truth (see `../../CLAUDE.md`).
2. **A de-identification gate wraps the grading** — the original spec assumed the model could read
   real folders directly. See `../cse212_grading_agent.md`'s "Implementation note" for both.

Full status (what's verified vs. still untested against the live API) is in the Phase 4 section of
[`../../ROADMAP.md`](../../ROADMAP.md).
