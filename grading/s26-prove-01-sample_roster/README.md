# Synthetic demo data — not real students

This folder is **fake data** that ships with the repo so the dashboard shows a working example on a
fresh clone. The two "students" (DoeJane, SmithJohn) are made up. It mirrors the real on-disk layout:

```
s26-prove-01-sample_roster/
  DoeJane/    prove-01.sln + test.out   (all tests pass → "Tests pass", scored 40/40)
  SmithJohn/  prove-01.sln + test.out   (one test fails → "Tests failing", scored 25/40)
  class-report.csv      the recorded grades
  test_evaluation.md    per-student notes
```

Everything else under `grading/` is gitignored — real student clones must **never** be committed
(FERPA). Only this synthetic fixture is tracked, on purpose. See ../../HANDOFF.md §3 for the format
the dashboard reads.
