#!/bin/bash
# fix10.sh — copy the teacher's W10 test file into every student's W10 test project.
# Same idea as fix4.sh, for week 10 (overlays assignment-templates/10/TeacherTests.cs).
# INPUT: $1 = the grading folder, e.g. grading/s26-prove-10-kay_roster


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
  cd ${dir}/test-prove-10
  cp ../../../../assignment-templates/10/TeacherTests.cs ./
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
