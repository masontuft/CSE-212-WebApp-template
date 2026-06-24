1. Lets say a student either drops or joins the class halfway into the semester we need a way to insert them into the csv and be able to scaffold them into the system.

2. I should have done something about this sooner.
  But the way that this folder is set up is that I am just a TA for the class, and so I don't really necessarily have permissions to do too much.
  I am just creating this and potentially replacing the current structure of how assignments are graded. 
  Debating on keeping the CSE 212 web app folder, not continuing as the parent folder as it is right now, as a child to prove solutions, which is the original GitHub repo in which I have been working in. 
  However, I am tempted to move folders like grading and all the templates and assignments into the CSE 212 web app parent and make that the parent folder. 
  That would make things a lot simpler in terms of folder structure. We would have to change some pathing with scripts and stuff and how things are run and where, so we might have to do that as the next step. 
  Another thing to note is that another student who also TA's for this class has created an AI agent skill that is compatible with these schools AI policy on student information. I need to incorporate that for the potential step number three, but I'm going to collaborate with him on how to possibly incorporate that. That's why we haven't done phase three for this project yet. 
  We may just need to re-scaffold and think about how this whole project is organized in terms of folder structure and getting all of that situated and settled before really moving on to trying to make any more changes and fixes. 

3. Grade-rendering source-of-truth hierarchy (DECIDED — implement once the AI grading agent exists).
  The matrix/drawer should render grades from the most trustworthy source available, in this order:
    1) AI-graded results — the MAIN source of truth when the AI agent has been run for this week,
       because it actually reviews the student's code AND the tests (not just the recorded number).
       Cross-check against loaded_report() / class-report.csv to surface disagreements.
    2) loaded_report() (parsed class-report.csv) — used when no AI-graded results exist.
    3) The raw CSV file, if one exists — last-resort fallback.
  Goal: render the actual results of the reports rather than possible errors in the CSV (see the
  prove-06 comeau case where the CSV showed full marks despite failing tests / commits=1).
  HALTED for now: the AI grading agent isn't implemented yet (depends on the other TA's agent skill,
  see item 2 above). Do NOT wire priority (1) until that agent exists; today only (2)/(3) are real.

  UPDATE (2026-06-22) — contract decided + the cross-check is now BUILT:
    - The agent (agents/cse212_grading_agent) OVERWRITES class-report.csv + test_evaluation.md, so
      priority (1) "AI-graded" and (2) "loaded_report()" are the SAME artifact — there is no separate
      AI source to thread through the code. The per-student `## Name` block in test_evaluation.md is
      already the agent's report and already renders in the detail drawer (extract_eval_section).
    - What the hierarchy was really protecting — catching a CSV grade that disagrees with the
      evidence — is now implemented as a grade-vs-evidence cross-check (criterion_flag /
      student_review_flags in app.py): full marks on failing/not-pushed/non-compiling work, or 0
      where every mapped test passes, surface a ⚠ in the matrix, drawer, and student row. This runs
      today on the recorded CSV and will automatically validate the AGENT's grades once it writes them.
    - Staged display (empty -> built/tested -> graded) is already derivable from existing signals
      (no .sln / evidence-but-no-report / class-report.csv present); no new file format needed.
    - If a DISTINCT AI artifact is ever wanted (provenance, AI-vs-recorded diff), add it behind a
      single grade-source seam in app.py rather than reintroducing a second source path.