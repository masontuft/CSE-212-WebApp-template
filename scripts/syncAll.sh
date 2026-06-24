#!/bin/bash
# ===================================================================================================
# syncAll.sh — clone-or-update EVERY student's repo for one section/week.
#
# For each student in the roster: if we don't have their folder yet, clone it; if we already have it,
# gently update it to their latest push (keeping local files). The first sync of an assignment is the
# initial download; later syncs pick up resubmissions. A repo that can't fast-forward (the local copy
# has diverged) fails loudly — use the per-student "Hard reset" (delete + re-clone) for those.
#
# WHEN IT RUNS: the dashboard's "Sync" (Refresh) button.
#
# INPUTS:
#   $1 = the grading folder (relative to repo root), e.g. grading/s26-prove-06-kay_roster
#   $2 = the roster CSV (relative to repo root),       e.g. rosters/kay_roster.csv
#   $3 = the GitHub org,                                e.g. byui-cse-212
#   $4 = the repo "base" name,                          e.g. s26-prove-06   (a student's repo is
#        <base>-<theirGithubUsername>, e.g. s26-prove-06-kboam)
# ===================================================================================================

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
# Read the roster one line at a time. `tr -d '\r'` strips Windows carriage returns so the names are
# clean. Each line is "LastNameFirstName,githubusername".
while read line; do
  IFS=',' read -ra split <<< "$line"   # split the line on the comma into the array `split`
  student=${split[0]}                  # column 1: the folder name
  github=$(echo "${split[1]}")         # column 2: their GitHub username
  [ -z "$student" ] && continue        # skip blank lines
  target="$gradingFolder/$student"     # where this student's folder goes
  url="git@github.com:$org/$repoBase-$github.git"   # the repo to clone
  # Do up to 3 students at a time (in the background with `&`), then wait. This is just a speed-up.
  let counter=(counter+1)%3
  (
    if [ -d "$target/.git" ]; then
      # We already have it — fetch the latest and fast-forward (a safe update that keeps local files).
      echo "SYNCING: $target"
      ( cd "$target" && git fetch origin && git pull --ff-only )
    else
      # We don't have it — clone it. If the clone fails (e.g. repo doesn't exist), leave an empty
      # folder so the dashboard shows "no submission" instead of nothing.
      echo "CLONING: $target"
      if ! git clone "$url" "$target"; then
        echo "Clone failed for $student - creating empty directory"
        mkdir -p "$target"
      fi
    fi
  ) &
  ((counter)) || wait   # every 3rd student, wait for the batch to finish before starting more
done < <(tr -d '\r' < "$roster")

wait                    # wait for the last batch to finish
echo "Job's finished"
