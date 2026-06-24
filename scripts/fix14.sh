#!/bin/bash
# fix14.sh — copy the final project's teacher test file into every student's PlaylistTests project.
# Same idea as fix4.sh, for the final project (overlays assignment-templates/final/TeacherFunctionalTests.cs).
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
  cp ../../../../assignment-templates/final/TeacherFunctionalTests.cs ./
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
