#!/bin/bash
# fixfinal.sh — prepare the final-project submissions for grading. Two steps:
#   1. add time limits + shrink big loops in every *Tests.cs (like limitTests.sh), so slow tests
#      can't hang the run, and
#   2. copy the teacher's final test file into each student's PlaylistTests project (like fix14.sh).
# INPUT: $1 = the grading folder, e.g. grading/s26-prove-14-kay_roster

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

function runProgram {
  trap "exit" INT TERM ERR
  trap "kill 0" EXIT
  dir=$1
  cd ${dir}/PlaylistTests
  pwd
  cp -r ../../../../assignment-templates/final/TeacherFunctionalTests.cs ./
  cd ../../..
}


echo "✅ Update solutions complete. Backups saved as *.bak"

# Find and modify only .cs files under the given directory
find "$dir" -type f -name "*Tests.cs" | while read -r file; do
    echo "Updating $file"
    # Only change lines where [Test] is the entire attribute on that line
    sed -i.bak 's/\[Test\]/[Test, Timeout(15000)]/g' "$file"
    sed -i.bak -E 's/100_000|100000/10000/g' "$file"
done

echo "✅ Test updates complete. Backup files (*.bak) were created in each folder."

counter=0
export -f runProgram
for D in `find ${dir} -maxdepth 1 -mindepth 1 -type d`
do
  let counter=(counter+1)%3
  timeout 30 bash -c "runProgram ${D}" &
  # printf "counter=%d\n" $counter
  ((counter)) || wait
done
wait
echo "Job's finished"
