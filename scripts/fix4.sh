#!/bin/bash
# fix4.sh — copy the teacher's test file into every student's W04 project.
# Some weeks ship a teacher test file (from assignment-templates/) that must overlay each student's
# repo so they're all graded against the same tests. fix4/fix10/fix14/fixfinal do this per week.
# INPUT: $1 = the grading folder, e.g. grading/s26-prove-04-kay_roster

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

# Copy the teacher test file into ONE student's W04 test project, then return to the repo root.
function runProgram {
  trap "exit" INT TERM ERR
  trap "kill 0" EXIT
  dir=$1
  cd ${dir}/test-prove-04
  cp ../../../../assignment-templates/04/CommonPriorityTests.cs ./   # overlay the teacher's tests
  cd ../../..
}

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
