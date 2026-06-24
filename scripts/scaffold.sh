#!/bin/bash
# Scaffold empty grading destination folders for a semester WITHOUT cloning. getRepos.sh clones
# student repos into these folders later; this just creates the per-week, per-section folders up
# front so the structure exists even before students have created their repos. Additive + idempotent
# (re-running never deletes or overwrites anything).
#
# Mirrors getRepos.sh's naming: grading/{prefix}-prove-{week}-{rosterNameWithoutExt}.
# Usage: scaffold.sh <prefix> <roster.csv> [week ...]   (weeks default to 01..10)
#   e.g. bash scaffold.sh s26 kay_roster.csv

prefix=$1
roster=$2
shift 2
weeks="$*"

if [ -z "$prefix" ] || [ -z "$roster" ]; then
  echo "Usage: scaffold.sh <prefix> <roster.csv> [week ...]" >&2
  exit 1
fi
if [ -z "$weeks" ]; then
  weeks="01 02 03 04 05 06 07 08 09 10"
fi

rosterName=$(basename "$roster")
rosterName="${rosterName%%.*}"
for week in $weeks; do
  dir="grading/${prefix}-prove-${week}-${rosterName}"
  if [ -d "$dir" ]; then
    echo "exists $dir"
  else
    mkdir -p "$dir" && echo "created $dir"
  fi
done
echo "Scaffold complete: ${prefix} / ${rosterName}"
