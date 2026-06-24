#!/bin/bash
# Like syncAll.sh, but clones-or-updates a SINGLE student solution.
# Clones the repo if the folder is missing, otherwise fetches + fast-forwards to the
# latest push (a gentle update — local files are kept). When a pull can't fast-forward
# (dirty/diverged tree), it fails loudly; use Hard reset to remove + re-clone instead.
# $1 = path to the one student directory (relative to repo root), e.g.
#      grading/s26-prove-06-kay_roster/Nicholas_Elliott
# $2 = clone URL, e.g. git@github.com:byui-cse-212/s26-prove-06-elliottn.git
dir=$1
url=$2
unameOut="$(uname -s)"
case "${unameOut}" in
    Linux*)     machine=Linux;;
    Darwin*)    machine=Mac;;
    CYGWIN*)    machine=Windows;;
    MINGW*)     machine=Windows;;
    *)          machine="UNKNOWN:${unameOut}"
esac
echo ${machine}

function syncProgram {
  trap "exit" INT TERM
  trap "kill 0" EXIT
  dir=$1
  url=$2
  if [ -d "$dir/.git" ]; then
    echo "SYNCING: $dir"
    ( cd "$dir" && git fetch origin && git pull --ff-only )
  else
    echo "CLONING: $dir"
    if ! git clone "$url" "$dir"; then
      echo "Clone failed for $dir - creating empty directory"
      mkdir -p "$dir"
    fi
  fi
}

export -f syncProgram
if [[ "${machine}" =~ ^Mac ]]; then
  gtimeout "${TIMEOUT:-360}" bash -c "syncProgram \"${dir}\" \"${url}\""
else
  timeout "${TIMEOUT:-360}" bash -c "syncProgram \"${dir}\" \"${url}\""
fi
echo "Job's finished"
