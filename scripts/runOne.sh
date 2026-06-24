#!/bin/bash
# ===================================================================================================
# runOne.sh — build and RUN ONE student's program, and save its printed output.
#
# This is the "console week" cousin of testOne.sh. Console weeks (W08, W09) don't have unit tests;
# instead the program prints output that a TA compares by eye. So here we just run the program and
# capture whatever it prints.
#
# WHEN IT RUNS: the dashboard's per-student "Build & run" button (for "console" weeks). runAll.sh is
#               the whole-section version.
#
# INPUTS:
#   $1 = path to the one student's folder (relative to the repo root), e.g.
#        grading/s26-prove-08-kay_roster/BoamKaden
#   $2 = the word "force" to delete any existing run.out and rebuild from scratch (optional).
#
# OUTPUT: writes run.out inside the student's folder, containing the program's printout.
# ===================================================================================================

dir=$1
unameOut="$(uname -s)"
# Work out the operating system (only used to pick `timeout` vs Mac's `gtimeout`).
case "${unameOut}" in
    Linux*)     machine=Linux;;
    Darwin*)    machine=Mac;;
    CYGWIN*)    machine=Windows;;
    MINGW*)     machine=Windows;;
    *)          machine="UNKNOWN:${unameOut}"
esac
echo ${machine}
force="$2"

# Defined as a function so it can run under a timeout (a program with an infinite loop gets killed).
function runProgram {
  trap "exit" INT TERM ERR    # exit on interrupt or any error
  trap "kill 0" EXIT          # on exit, also stop any child programs
  dir=$1
  cd ${dir}

  # "force" means redo from scratch: delete the old output so it runs again.
  if [ "$2" == "force" ]; then
    rm -f run.out
  fi

  # If run.out already exists, this student was already run — skip to save time.
  if test -f "run.out"; then
    echo Skipping already run code: ${dir}
  else
    echo Starting code: ${dir}...
    rm -rf .idea bin obj .DS_Store >/dev/null 2>&1            # clear old build leftovers
    # Build, and ONLY if that succeeds (&&), run the program. Its printout goes to run.out.
    dotnet build >build.out 2> build.err && dotnet run >run.out 2> run.err
    if [ "$?" -eq "0" ]; then    # $? is the exit code of the last command; 0 means success
      rm -f build.*
      rm -f run.err
    fi
    echo Completed ${dir}
  fi
}

export -f runProgram   # make the function available to the `bash -c` calls below
# Run under a timeout so a program that never ends can't block forever.
if [[ "${machine}" =~ ^Mac ]]; then
  gtimeout "${TIMEOUT:-360}" bash -c "runProgram ${dir} ${force}"
else
  timeout "${TIMEOUT:-360}" bash -c "runProgram ${dir} ${force}"
fi
echo "Job's finished"
