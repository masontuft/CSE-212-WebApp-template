#!/bin/bash
# Bulk clone-or-update for a whole roster, modeled on getRepos.sh but parametrized
# (no hardcoded org). For each roster line it clones the student's repo if it's
# missing, otherwise fetches + fast-forwards to the latest push (a gentle update that
# keeps local files). A first sync on a fresh assignment = the initial load; every later
# sync pulls in resubmissions. A repo that can't fast-forward fails loudly — use the
# per-student Hard reset (remove + re-clone) for those.
#
# $1 = grading folder (relative to repo root), e.g. grading/s26-prove-06-kay_roster
# $2 = roster CSV path (relative to repo root), e.g. rosters/kay_roster.csv
# $3 = GitHub org, e.g. byui-cse-212
# $4 = repo base, e.g. s26-prove-06  (repo = <repoBase>-<github>)
gradingFolder=$1
roster=$2
org=$3
repoBase=$4
unameOut="$(uname -s)"
case "${unameOut}" in
    Linux*)     machine=Linux;;
    Darwin*)    machine=Mac;;
    CYGWIN*)    machine=Windows;;
    MINGW*)     machine=Windows;;
    *)          machine="UNKNOWN:${unameOut}"
esac
echo ${machine}

mkdir -p "$gradingFolder"
counter=0
while read line; do
  IFS=',' read -ra split <<< "$line"
  student=${split[0]}
  github=$(echo "${split[1]}")
  [ -z "$student" ] && continue
  target="$gradingFolder/$student"
  url="git@github.com:$org/$repoBase-$github.git"
  let counter=(counter+1)%3
  (
    if [ -d "$target/.git" ]; then
      echo "SYNCING: $target"
      ( cd "$target" && git fetch origin && git pull --ff-only )
    else
      echo "CLONING: $target"
      if ! git clone "$url" "$target"; then
        echo "Clone failed for $student - creating empty directory"
        mkdir -p "$target"
      fi
    fi
  ) &
  ((counter)) || wait
done < <(tr -d '\r' < "$roster")

wait
echo "Job's finished"
