#!/bin/bash
# ===================================================================================================
# runAll.sh — build and RUN every student's program in a section (the "console" weeks).
#
# Same work as runOne.sh, but it loops over every student folder. A student who already has a run.out
# is skipped, unless you pass "force".
#
# WHEN IT RUNS: the dashboard's section-wide "Build & run" button.
#
# INPUTS:
#   $1 = the grading folder (relative to repo root), e.g. grading/s26-prove-08-kay_roster
#   $2 = the word "force" to delete every run.out and rebuild from scratch (optional).
#
# OUTPUT: a run.out in each student's folder, containing their program's printout (a TA compares it).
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

# Build + run ONE folder. (Same function as runOne.sh.)
function runProgram {
  trap "exit" INT TERM ERR
  trap "kill 0" EXIT
  dir=$1
  cd ${dir}

  if [ "$2" == "force" ]; then
    rm -f run.out
  fi

  if test -f "run.out"; then
    echo Skipping already run code: ${dir}      # already run — skip
  else
    echo Starting code: ${dir}...
    rm -rf .idea bin obj .DS_Store >/dev/null 2>&1
    # Build, and only if that succeeds (&&), run the program; its printout goes to run.out.
    dotnet build >build.out 2> build.err && dotnet run >run.out 2> run.err
    if [ "$?" -eq "0" ]; then    # $? = exit code of the last command; 0 means success
      rm -f build.*
      rm -f run.err
    fi
    echo Completed ${dir}
  fi
  cd ../..        # back to the repo root for the next loop turn
}

counter=0
export -f runProgram
# Loop over each student folder.
for D in `find ${dir} -maxdepth 1 -mindepth 1 -type d`
do
  # Run up to 3 at a time (background `&`) under a timeout that kills a program that never ends.
  let counter=(counter+1)%3
  if [[ "${machine}" =~ ^Mac ]]; then
    gtimeout "${TIMEOUT:-360}" bash -c "runProgram ${D} ${force}" &
  else
    timeout "${TIMEOUT:-360}" bash -c "runProgram ${D} ${force}" &
  fi
  # printf "counter=%d\n" $counter
  ((counter)) || wait
done
wait
echo "Job's finished"
