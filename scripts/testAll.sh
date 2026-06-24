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
function testProgram {
  trap "exit" INT TERM
  trap "kill 0" EXIT
  dir=$1
  cd ${dir}

  if [ "$2" == "force" ]; then
    rm -f test.out
  fi

  if test -f "test.out"; then
    echo Skipping already run code: ${dir}
  else
    echo Starting code: ${dir}...
    rm -rf .idea bin obj .DS_Store >/dev/null 2>&1
    dotnet build >build.out 2> build.err && dotnet test -v=d 2>/dev/null | grep -E "^[[:space:]]*(Passed|Failed) .+\[.+\]$" | awk '{ if ($1 == "Passed") { printf "✅%s\n", $0; } else { printf "❌%s\n", $0; } }' >test.out 2>test.err
    if test -f "test.out"; then
      echo "Total commits: $(git rev-list --count HEAD)" >>test.out

      rm -f build.* test.err
    fi
    echo Completed ${dir}
  fi
  cd ../../..
}

counter=0
export -f testProgram
for D in `find ${dir} -maxdepth 1 -mindepth 1 -type d`
do
  let counter=(counter+1)%2
  if [[ "${machine}" =~ ^Mac ]]; then
    gtimeout "${TIMEOUT:-360}" bash -c "testProgram ${D} ${force}" &
  else
    timeout "${TIMEOUT:-360}" bash -c "testProgram ${D} ${force}" &
  fi
  #printf "counter=%d\n" $counter
  ((counter)) || wait
  #wait
done
wait
echo "Job's finished"
