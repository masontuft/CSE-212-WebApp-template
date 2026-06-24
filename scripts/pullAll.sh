#!/bin/bash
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
force="$2"

# on mac, check for gtimeout and install if not there
# TODO ^^^
function runProgram {
  trap "exit" INT TERM ERR
  trap "kill 0" EXIT
  dir=$1
  cd ${dir}
  echo "PULLING: ${dir}"
  git pull
  cd ../..
}

counter=0
export -f runProgram
for D in `find ${dir} -maxdepth 1 -mindepth 1 -type d`
do
  let counter=(counter+1)%3
  if [[ "${machine}" =~ ^Mac ]]; then
    gtimeout 30 bash -c "runProgram ${D} ${force}" &
  else
    timeout 30 bash -c "runProgram ${D} ${force}" &
  fi
  # printf "counter=%d\n" $counter
  ((counter)) || wait
done
wait
echo "Job's finished"
