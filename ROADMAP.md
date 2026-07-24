# CSE 212 Grading App — Roadmap & Status

The single tracker for this project. Consolidates the seven docs that used to hold this (`BUGS.md`,
`FIX_PLAN.md`, `NEW_BUGS.md`, `app/TODO.md`–`TODO_4.md`); their originals are in
[`docs/archive/`](docs/archive/) for provenance. The app's full design narrative stays in
[`app/PLAN.md`](app/PLAN.md); the button-by-button user guide in [`app/USAGE.md`](app/USAGE.md).

**What this is:** a local Flask dashboard that wraps John Milius's CSE 212 TA grading workflow —
clone/pull/build/test whole sections, see who submitted / compiled / pushed / passed / is graded,
and review recorded grades against the test evidence. **MVP1 goal:** ship a clean, self-contained
repo a partner can run and extend with an AI grading agent.

---

## Status: where the app is

**Done and verified** (see [`app/PLAN.md`](app/PLAN.md) for the per-phase detail):

- **Phase 0–2.6 — read-only dashboard + UX.** Config + status engine, rubric-driven per-criterion
  columns, per-student drawer, report viewers, light/dark theme, side drawer.
- **Phase 3 — action buttons (mostly).** Class-level Refresh/Build + per-student Sync / Hard reset /
  Build, streamed via a background job runner. *Remaining:* a full-class heavy-build acceptance run
  from the live app.
- **Phase 6a–6d — admin & semester setup.** Roster viewer/validator, roster & config editing
  (with `.bak` backups), semester scaffold, storage cleanup.
- **Reference docs** — `NAMING.md` conventions + validator spec.
- **Grade-vs-evidence cross-check** — flags full marks on failing/not-pushed/non-compiling work (and
  0 where every mapped test passes) in the matrix, drawer, and student row.
- **Phase 4 — AI grading agent button.** "✨ Run grading" runs the agent for the selected
  week+section as a background job (streamed to the console panel), writes staged `.proposed`
  reports, and opens a review panel to Approve (overwrite the real files) or Discard. Built with a
  FERPA de-identification pipeline and a minor build-error auto-fix step — see the new section below.

**Bug backlog: cleared.** All 17 findings from the old `BUGS.md` and both `NEW_BUGS.md` items are
fixed in the current code (re-validated 2026-06-24). Summary below; details archived.

| Was | Now |
|---|---|
| B1 CSV grades joined by position | Fixed — label-aware `_grade_for`/`_norm_label` ([app/app.py](app/app.py)) |
| S1/S2 script timeouts (false "no compile" / hang) | Fixed — `timeout "${TIMEOUT:-360}"` in `runAll.sh`/`testAll.sh` |
| A1 read endpoints unguarded | Fixed — `valid_selection` on status/student/report |
| D1 Stop left child processes | Fixed — process-group kill / `taskkill /T` ([app/jobs.py](app/jobs.py)) |
| C1 prefix test-match collisions | Fixed — longest-prefix assignment |
| S3 triple build per student | Fixed — single build+test, tightened line filter |
| E1/F1/H1/I1/J1/K1/M1/N1/P1 (low) | All fixed |
| NEW_BUGS: per-student build/reset; full-marks-on-fail | Fixed — `runOne/testOne/syncOne.sh` + cross-check |

---

## Open work (the MVP1 cutline and beyond)

**Required for MVP1 (ship to partner):** *nothing code-blocking remains* — the app runs, the bug
backlog is clear, this repo is self-contained, and the Phase 4 AI grading agent (the partner's
integration) is now built and verified against the fixture. The remaining items are enhancements.

- [x] **Phase 4 — AI grading agent button.** ~~Run a grading agent and show its output for review
      before saving.~~ **Done** — see [the Phase 4 section below](#phase-4--ai-grading-agent-details)
      for the architecture, the deliberate deviations from the original agent spec, and what's
      verified vs. still untested.
- [ ] **Instructions viewer.** View a week's Prove instructions in-app (each week has a `lessonUrl`);
      fetch + cache locally, add a "View instructions" button.
- [ ] **Phase 5 — cross-week overview + Canvas hand-off.** Whole-semester grid; export aligned with
      the Bookmarklets/Canvas step.
- [ ] **Phase 3 tail.** Full-class heavy-build acceptance run from the live app.

---

## Phase 4 — AI grading agent (details)

*Landed on branch `feature/ai-grading-agent-masking` (2026-07-01).* Implements HANDOFF.md §4. The
runnable agent lives in [`agents/grading_pipeline/`](agents/grading_pipeline/); the original
[`cse212_grading_agent.{md,json}`](agents/cse212_grading_agent.md) stay as the spec it's built to.

**How it runs.** "✨ Run grading" (dashboard toolbar) POSTs to `POST /api/agent/grade`, which starts
`python -m agents.grading_pipeline --week NN --roster slug` as a background job via the existing
`JobRunner` — so its progress streams into the same console panel as Build/Sync, no new streaming
code. On success the review panel auto-opens (`GET /api/agent/review`); the TA then Approves
(`POST /api/agent/approve` renames the `.proposed` files over the real ones) or Discards
(`POST /api/agent/discard`).

**Pipeline order** (each stage is its own module under `agents/grading_pipeline/`):
`roster` → `autofix` → `mask` → `leak_check` → `injection_scan` → `deterministic_score` →
`claude_grader` → `assemble`.

**Key design decisions (all deliberate — see [Decisions](#decisions)):**
- **FERPA de-identification gate.** Real names are masked to `student-NNN` pseudonyms before any
  content reaches Claude; a hard leak-check stops the run if a real name/email slips through; grading
  is done by pseudonym; names are re-attached only at the very end, locally. `.docx` response docs
  are converted to plain text during masking (never copied as binary — avoids leaking embedded author
  metadata past the leak check).
- **Hybrid scoring.** Python scores `"test"`-type criteria deterministically from `test.out` (reusing
  the *same* `app/grading_core.py` the dashboard's own cross-check uses, so AI grades can never
  disagree with the evidence check); Claude is called only for `"quality"/"written"/"manual"`
  criteria, with forced structured output and every score validated against that criterion's allowed
  point values (retry once, then flag a 0 for manual review).
- **Rubric from `app/rubrics.json` only** — the agent does *not* fetch the live lesson page, unlike
  the original spec's Step 1.
- **Minor build-error auto-fix** (`autofix.py`). A student whose code fails to compile gets one shot
  at an AI-repaired build (syntax/signature/type fixes, no logic changes) in a scratch copy — the
  real submission is never modified — re-tested via the existing `testOne.sh`. Always disclosed in
  the notes, graded off the fixed code with **no automatic penalty**.
- **Review-before-save.** The agent writes `.proposed` files; the real report files are untouched
  until a TA clicks Approve.

**New/changed files.** New: `app/grading_core.py` (pure scoring logic extracted from `app.py`),
`agents/grading_pipeline/` (10 modules), `.claude/launch.json`. Changed: `app/app.py` (4 endpoints +
`PORT` env override), `app/jobs.py` (optional `env=` on `start_command`, backward-compatible),
`app/static/{app.js,style.css}`, `app/templates/index.html`, `app/requirements.txt` (`anthropic`,
`python-docx`), `app/config.json` (`agentModel`), `.gitignore` (`.agent-work/`), `docs/GLOSSARY.md`.

**Verified:** the `grading_core.py` extraction is behavior-identical (dashboard renders the same);
full CLI pipeline dry-runs against the synthetic fixture (masking, leak-check pass, LeeAlex
short-circuits to "No submission found." with no Claude call, cleanup); unit tests for the leak-check
hard gate (passes clean text, stops on an injected name/email), injection scan, `claude_grader`
score-validation retry/fallback, and `autofix` skip conditions; the browser Run → Review → Approve /
Discard flow, with **zero** false positives from the grade-vs-evidence cross-check on the AI output;
`docs/check_docs.py` clean; `git ls-files grading/` still only the synthetic fixture.

**⚠ Not yet verified:** a real end-to-end run against the live Anthropic API — all testing used a
mocked Claude client (no `ANTHROPIC_API_KEY` in the dev environment). A first real run should confirm
the `claude_grader` tool-schema round-trip and the `autofix` model behavior against actual responses.

---

## Decisions

- **App lives in its own repo** (this one), split out of the school `prove-solutions` repo so the
  partner has a clean, runnable boundary and no real student data ships. *(Decided 2026-06-24.)*
- **`dataRoot` config seam added.** `config.json.dataRoot` (absolute) points the app at a separate
  data checkout (e.g. a `prove-solutions` clone) without moving the app; unset = self-contained.
  This is also how John runs it against his real `grading/` folders. See [`HANDOFF.md`](HANDOFF.md).
- **Folder restructure deferred** (was: make the app the parent, move `grading/`+templates under it).
  Revisit after MVP1; `dataRoot` already decouples the app from where its data lives.
- **Grade-source hierarchy resolved.** The agent overwrites `class-report.csv` + `test_evaluation.md`,
  so "AI-graded" and "recorded" are the same artifact; the cross-check validates whichever wrote it.
  No second source path needed. *(From the old `TODO_4.md` #3.)*
- **Phase 4 grades via cloud Claude behind a FERPA masking gate, not a local model.** A local model
  capable of the partial-credit judgment calls needs ~20–45 GB VRAM (beyond typical TA hardware), and
  "self-training" is a mismatched solution to what is fixed-rubric application. Instead: cloud Claude
  with de-identification (mask → leak-check → grade-by-pseudonym → unmask locally), so real names
  never leave the machine. Grades are staged as `.proposed` for TA review before they overwrite the
  real files. *(Decided 2026-07-01; details in the Phase 4 section above.)*
- **docx → md** (next-semester upstream change): Prove response docs become `.md`. Tracked
  separately; affects only early weeks' response-doc handling.

---

## Relationship to `prove-solutions`

`prove-solutions` (the school repo) keeps the **reference solutions** and John's **real** grading
data + rosters. This repo carries the operational subset needed to run the app (`app/`, `scripts/`,
`assignment-templates/`, the grading agent, a sample roster, a synthetic fixture). The two share
`scripts/` + `rosters/` shapes today; unifying them is the deferred restructure above.
