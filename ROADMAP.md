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
backlog is clear, and this repo is self-contained. The remaining items are enhancements.

- [ ] **Phase 4 — AI grading agent button (the partner's integration).** Run a grading agent and show
      its output for review before saving. The seam, data contract, and where to plug in are spelled
      out in [`HANDOFF.md`](HANDOFF.md). The agent spec already exists in
      [`agents/cse212_grading_agent.md`](agents/cse212_grading_agent.md). **Owner: partner.**
- [ ] **Instructions viewer.** View a week's Prove instructions in-app (each week has a `lessonUrl`);
      fetch + cache locally, add a "View instructions" button.
- [ ] **Phase 5 — cross-week overview + Canvas hand-off.** Whole-semester grid; export aligned with
      the Bookmarklets/Canvas step.
- [ ] **Phase 3 tail.** Full-class heavy-build acceptance run from the live app.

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
- **docx → md** (next-semester upstream change): Prove response docs become `.md`. Tracked
  separately; affects only early weeks' response-doc handling.

---

## Relationship to `prove-solutions`

`prove-solutions` (the school repo) keeps the **reference solutions** and John's **real** grading
data + rosters. This repo carries the operational subset needed to run the app (`app/`, `scripts/`,
`assignment-templates/`, the grading agent, a sample roster, a synthetic fixture). The two share
`scripts/` + `rosters/` shapes today; unifying them is the deferred restructure above.
