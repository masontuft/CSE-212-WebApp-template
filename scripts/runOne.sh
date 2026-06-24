#!/bin/bash
# Like runAll.sh, but builds and runs a SINGLE student solution (console weeks).
# $1 = path to the one student directory (relative to repo root), e.g.
#      grading/s26-prove-02-comeau-roaster/Nicholas_Elliott
# $2 = "force" to delete any existing run.out and rebuild from scratch.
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

# on mac, check for gtimeout and install if not there
# TODO ^^^
function runProgram {
  trap "exit" INT TERM ERR
  trap "kill 0" EXIT
  dir=$1
  cd ${dir}

  if [ "$2" == "force" ]; then
    rm -f run.out
  fi

  if test -f "run.out"; then
    echo Skipping already run code: ${dir}
  else
    echo Starting code: ${dir}...
    rm -rf .idea bin obj .DS_Store >/dev/null 2>&1
    dotnet build >build.out 2> build.err && dotnet run >run.out 2> run.err
    if [ "$?" -eq "0" ]; then
      rm -f build.*
      rm -f run.err
    fi
    echo Completed ${dir}
  fi
}

export -f runProgram
if [[ "${machine}" =~ ^Mac ]]; then
  gtimeout "${TIMEOUT:-360}" bash -c "runProgram ${dir} ${force}"
else
  timeout "${TIMEOUT:-360}" bash -c "runProgram ${dir} ${force}"
fi
echo "Job's finished"
