# agents/

Home for the grading agent(s) this app runs.

- **`cse212_grading_agent.md` / `.json`** — the existing spec for grading Prove assignments: it
  derives the rubric from the assignment page, reads each submission, applies the special cases
  (no `.sln` → 0, no `test.out` → does not compile, `Total commits: 1` → not pushed), and writes
  `class-report.csv` + `test_evaluation.md` at the section-folder root. `.md` = narrative/principles,
  `.json` = the structured system prompt + output template.

## Adding your agent (partner expansion slot)

Drop your agent files here. The app's "Run grading" button (Phase 4 — see
[`../HANDOFF.md`](../HANDOFF.md)) is wired to run an agent for the selected week+section and produce
the two report files the dashboard already reads. The data contract and integration steps are in
[`../HANDOFF.md`](../HANDOFF.md) §3–§4.

> Note: the unrelated generic "make-agents" template library that previously sat alongside these
> files is **not** part of this project and was intentionally left out.
