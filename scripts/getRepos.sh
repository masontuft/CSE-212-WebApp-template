#!/bin/bash
dir=$1
roster=$2
# basename so a path like rosters/kay_roster.csv yields the folder stem "kay_roster"
rosterName=$(basename "$roster")
output_dir="$1-${rosterName%%.*}"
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
while read line; do
  #echo "$line"
  #IFS=', ' read -r -a split <<< "$line"
  IFS=',' read -ra split <<< "$line"
  #echo Student, github
  student=${split[0]}
  github=$(echo "${split[1]}")
  #echo "student--->|$student|<---"
  #echo "git--->|$github|<---"
  target_dir="grading/$output_dir/$student"
  (
    if ! git clone git@github.com:byui-cse-212/$dir-$github.git $target_dir; then
      echo "Clone failed for $student - creating empty directory"
      mkdir -p $target_dir
    fi
  ) &
  #git clone git@github.com:byui-cse-212/fa24-prove-01-elenal63.git grading/fa24-prove-01/leonelena &
done < <(tr -d '\r' < $roster)

wait
echo "Job's finished"
