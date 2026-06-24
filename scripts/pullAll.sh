#!/bin/bash
# ===================================================================================================
# pullAll.sh — run `git pull` in EVERY student folder of a section (grab their latest pushes).
#
# A simpler, older way to refresh a whole section: it assumes every folder is already cloned and just
# pulls each one. (syncAll.sh is the newer version that also clones missing folders.)
#
# INPUT:
#   $1 = the grading folder (relative to repo root), e.g. grading/s26-prove-06-kay_roster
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

# Pull one student folder. Defined as a function so it can run under a timeout (a stuck network pull
# gets killed after 30 seconds instead of hanging the whole run).
function runProgram {
  trap "exit" INT TERM ERR
  trap "kill 0" EXIT
  dir=$1
  cd ${dir}
  echo "PULLING: ${dir}"
  git pull
  cd ../..
}

counter=0
export -f runProgram
# `find ... -maxdepth 1 -mindepth 1 -type d` lists the immediate subfolders (one per student).
for D in `find ${dir} -maxdepth 1 -mindepth 1 -type d`
do
  # Pull up to 3 students at a time (background `&`), then wait — just a speed-up.
  let counter=(counter+1)%3
  if [[ "${machine}" =~ ^Mac ]]; then
    gtimeout 30 bash -c "runProgram ${D} ${force}" &
  else
    timeout 30 bash -c "runProgram ${D} ${force}" &
  fi
  ((counter)) || wait
done
wait
echo "Job's finished"
