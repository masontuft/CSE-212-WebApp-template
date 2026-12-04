#!/bin/bash
# ===================================================================================================
# testAll.sh — build and run the unit tests for EVERY student in a section (the "nunit" weeks).
#
# Same work as testOne.sh, but it loops over every student folder. A student who already has a
# test.out is skipped (so re-running only does the new ones), unless you pass "force".
#
# WHEN IT RUNS: the dashboard's section-wide "Build & test" button.
#
# INPUTS:
#   $1 = the grading folder (relative to repo root), e.g. grading/s26-prove-06-kay_roster
#   $2 = the word "force" to delete every test.out and rebuild from scratch (optional).
#
# OUTPUT: a test.out in each student's folder (one "✅/❌ Passed/Failed <Test>" line per test, plus a
#         "Total commits: N" line). The dashboard reads exactly that format — see the ⚠ note below.
# ===================================================================================================

dir=$1
unameOut="$(uname -s)"
case "${unameOut}" in
    Linux*)     machine=Linux;;
    Darwin*)    machine=Mac;;
    CYGWIN*)    machine=Windows;;
    MINGW*)     machine=Windows;;
    *)          machine="UNKNOWN:${unameOut}"
esac
echo ${machine}
force="$2"

# Build + test ONE folder. (Same function as testOne.sh — see there for the full pipeline notes.)
function testProgram {
  trap "exit" INT TERM
  trap "kill 0" EXIT
  dir=$1
  cd ${dir}

  if [ "$2" == "force" ]; then
    rm -f test.out
  fi

  if test -f "test.out"; then
    echo Skipping already run code: ${dir}      # already tested — skip
  else
    echo Starting code: ${dir}...
    rm -rf .idea bin obj .DS_Store >/dev/null 2>&1
    # ⚠ FORMAT-SENSITIVE PIPELINE (the dashboard parser depends on the exact line shape):
    #   build  &&  (only if it built) run tests  |  keep only "Passed/Failed ... [123 ms]" lines  |
    #   put ✅/❌ in front  >  save to test.out.  Keep the `&&`: a non-compiling student then writes NO
    #   test.out, which is how the dashboard knows it didn't compile. Don't change the line format.
    dotnet build >build.out 2> build.err && dotnet test -v=d 2>/dev/null | grep -E "^[[:space:]]*(Passed|Failed) .+\[.+\]$" | awk '{ if ($1 == "Passed") { printf "✅%s\n", $0; } else { printf "❌%s\n", $0; } }' >test.out 2>test.err
    if test -f "test.out"; then
      echo "Total commits: $(git rev-list --count HEAD)" >>test.out   # 1 commit = work not pushed

      rm -f build.* test.err
    fi
    echo Completed ${dir}
  fi
  cd ../../..        # back to the repo root for the next loop turn
}

counter=0
export -f testProgram
# Loop over each student folder (the immediate subfolders of the grading folder).
for D in `find ${dir} -maxdepth 1 -mindepth 1 -type d ! -name '.*'`
do
  # Run up to 2 students at a time (background `&`) under a timeout, then wait. The timeout kills a
  # hanging test so one bad submission can't block the whole section.
  let counter=(counter+1)%2
  if [[ "${machine}" =~ ^Mac ]]; then
    gtimeout "${TIMEOUT:-360}" bash -c "testProgram ${D} ${force}" &
  else
    timeout "${TIMEOUT:-360}" bash -c "testProgram ${D} ${force}" &
  fi
  #printf "counter=%d\n" $counter
  ((counter)) || wait
  #wait
done
wait
echo "Job's finished"
