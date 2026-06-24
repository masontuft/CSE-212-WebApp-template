#!/bin/bash
# ===================================================================================================
# testOne.sh — build and run the unit tests for ONE student's submission, and save the result.
#
# WHEN IT RUNS: the dashboard's per-student "Build & test" button (for "nunit" weeks) runs this.
#               testAll.sh is the same idea for a whole section.
#
# INPUTS:
#   $1 = path to the one student's folder (relative to the repo root), e.g.
#        grading/s26-prove-06-kay_roster/Nicholas_Elliott
#   $2 = the word "force" to delete any existing test.out and rebuild from scratch (optional).
#
# OUTPUT: writes test.out inside the student's folder, holding one "✅/❌ Passed/Failed <Test>" line
#         per test plus a final "Total commits: N" line. The dashboard reads exactly that format, so
#         do NOT change how those lines look (see the ⚠ note on the pipeline below).
#
# NOTE ON BASH: ${machine} is just "which operating system are we on", worked out from `uname`. We
#               only need it to pick `timeout` (Linux/Windows) vs `gtimeout` (Mac).
# ===================================================================================================

dir=$1
unameOut="$(uname -s)"
# Figure out the operating system from `uname` so we can pick the right timeout command below.
case "${unameOut}" in
    Linux*)     machine=Linux;;
    Darwin*)    machine=Mac;;
    CYGWIN*)    machine=Windows;;
    MINGW*)     machine=Windows;;
    *)          machine="UNKNOWN:${unameOut}"
esac
echo ${machine}
force="$2"

# testProgram does the actual work for one folder. It's defined as a function so we can run it under
# a timeout (a few lines down) — if a student's tests hang forever, the timeout kills them.
function testProgram {
  trap "exit" INT TERM      # if interrupted, exit cleanly
  trap "kill 0" EXIT        # on exit, also stop any child programs we started
  dir=$1
  cd ${dir}

  # "force" means redo it from scratch: delete the old result so the build below runs again.
  if [ "$2" == "force" ]; then
    rm -f test.out
  fi

  # If test.out already exists, this student was already tested — skip to save time.
  if test -f "test.out"; then
    echo Skipping already run code: ${dir}
  else
    echo Starting code: ${dir}...
    rm -rf .idea bin obj .DS_Store >/dev/null 2>&1   # clear old build leftovers (quietly)

    # ⚠ FORMAT-SENSITIVE PIPELINE — read carefully before changing. The dashboard parser depends on
    # the exact shape of the lines this writes to test.out. It runs in stages, left to right:
    #   1. dotnet build ...        compile the project (its output goes to build.out / build.err).
    #   2. && dotnet test -v=d      ONLY if the build succeeded, run the tests with detailed output.
    #                               (If the build fails, nothing after && runs, so no test.out is
    #                                written — and "no test.out" is how the dashboard knows it didn't
    #                                compile. That behavior is intentional; keep the &&.)
    #   3. | grep -E "...Passed|Failed...[..]$"   keep ONLY real per-test result lines (they end in a
    #                               "[123 ms]" timing). This throws away build chatter and log noise.
    #   4. | awk '{...}'            put a ✅ in front of "Passed" lines and a ❌ in front of "Failed"
    #                               lines, so the dashboard can color them.
    #   5. >test.out               save all that into test.out.
    dotnet build >build.out 2> build.err && dotnet test -v=d 2>/dev/null | grep -E "^[[:space:]]*(Passed|Failed) .+\[.+\]$" | awk '{ if ($1 == "Passed") { printf "✅%s\n", $0; } else { printf "❌%s\n", $0; } }' >test.out 2>test.err

    # If tests ran (test.out exists), append how many git commits the student made. "Total commits: 1"
    # means they never pushed their real work (only the starter commit) — the dashboard flags that.
    if test -f "test.out"; then
      echo "Total commits: $(git rev-list --count HEAD)" >>test.out

      rm -f build.* test.err     # tidy up the temporary build files
    fi
    echo Completed ${dir}
  fi
}

export -f testProgram   # make the function available to the `bash -c` calls below
# Run testProgram under a timeout so a hanging test can't block forever. Mac's timeout is `gtimeout`.
if [[ "${machine}" =~ ^Mac ]]; then
  gtimeout "${TIMEOUT:-360}" bash -c "testProgram ${dir} ${force}"
else
  timeout "${TIMEOUT:-360}" bash -c "testProgram ${dir} ${force}"
fi
echo "Job's finished"
