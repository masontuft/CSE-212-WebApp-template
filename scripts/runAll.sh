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

  if [ "$2" == "force" ]; then
    rm -f run.out
  fi

  if test -f "run.out"; then
    echo Skipping already run code: ${dir}
  else
    echo Starting code: ${dir}...
    rm -rf .idea bin obj .DS_Store >/dev/null 2>&1
    dotnet build >build.out 2> build.err && dotnet run >run.out 2> run.err
    if [ "$?" -eq "0" ]; then
      rm -f build.*
      rm -f run.err
    fi
    echo Completed ${dir}
  fi
  cd ../..
}

counter=0
export -f runProgram
for D in `find ${dir} -maxdepth 1 -mindepth 1 -type d`
do
  let counter=(counter+1)%3
  if [[ "${machine}" =~ ^Mac ]]; then
    gtimeout "${TIMEOUT:-360}" bash -c "runProgram ${D} ${force}" &
  else
    timeout "${TIMEOUT:-360}" bash -c "runProgram ${D} ${force}" &
  fi
  # printf "counter=%d\n" $counter
  ((counter)) || wait
done
wait
echo "Job's finished"
