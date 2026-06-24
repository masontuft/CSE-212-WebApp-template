#!/bin/bash
# ===================================================================================================
# getRepos.sh — clone EVERY student's repo for one section/week (the original bulk-clone script).
#
# This is the older, simpler cousin of syncAll.sh. It only CLONES (it doesn't update existing
# folders), and the GitHub org is hardcoded below (byui-cse-212) rather than passed in. The app uses
# syncAll.sh for the Sync button; getRepos.sh is kept for command-line use and for reading the org
# from (the admin page checks that config's org matches the one hardcoded here).
#
# INPUTS:
#   $1 = the repo "base" name, e.g. s26-prove-06   (a student's repo is <base>-<theirGithubUsername>)
#   $2 = the roster CSV,       e.g. rosters/kay_roster.csv
#
# OUTPUT: clones each student into grading/<base>-<rosterName>/<StudentFolder>/
#   e.g.  bash scripts/getRepos.sh s26-prove-06 rosters/kay_roster.csv
# ===================================================================================================

dir=$1
roster=$2
# basename so a path like rosters/kay_roster.csv yields the folder stem "kay_roster"
rosterName=$(basename "$roster")
output_dir="$1-${rosterName%%.*}"      # e.g. "s26-prove-06-kay_roster"
unameOut="$(uname -s)"
case "${unameOut}" in
    Linux*)     machine=Linux;;
    Darwin*)    machine=Mac;;
    CYGWIN*)    machine=Windows;;
    MINGW*)     machine=Windows;;
    *)          machine="UNKNOWN:${unameOut}"
esac
echo ${machine}

mkdir grading/$output_dir
# Read the roster one line at a time. `tr -d '\r'` strips Windows carriage returns first.
while read line; do
  IFS=',' read -ra split <<< "$line"   # split the "folder,github" line on the comma
  student=${split[0]}                  # column 1: the folder name
  github=$(echo "${split[1]}")         # column 2: their GitHub username
  target_dir="grading/$output_dir/$student"
  (
    # Clone this student's repo. If the clone fails (e.g. the repo doesn't exist yet), leave an empty
    # folder so the dashboard shows "no submission" rather than skipping them silently.
    # NOTE: the org "byui-cse-212" is hardcoded here. To grade a different org, change it (and update
    # config.json's "org" to match — the admin page warns if they differ).
    if ! git clone git@github.com:byui-cse-212/$dir-$github.git $target_dir; then
      echo "Clone failed for $student - creating empty directory"
      mkdir -p $target_dir
    fi
  ) &                                  # the `&` clones students in parallel for speed
done < <(tr -d '\r' < $roster)

wait                                   # wait for all the background clones to finish
echo "Job's finished"
