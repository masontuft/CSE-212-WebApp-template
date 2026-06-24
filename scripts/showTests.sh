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

priorDir=$(pwd)
cd $dir
pwd

for dir in */; do
  echo "=== $dir ==="
  cd $dir
  echo "Total commits: $(git rev-list --count HEAD)"
  git log --oneline
  if [ -f "test.out" ]; then
    cat "test.out"
    echo
  else
    echo "***** No TEST output *****"
    cat "build.out"
    echo
  fi

  if [ "$2" == "4" ]; then
    read -p "Press Enter to show code..."
    git --no-pager log -p --since="3 weeks ago" -- prove-04/
    git log --since="3 weeks ago" --stat -- test-prove-04/PriorityTests.cs
    read -p "Press Enter to continue..."
    echo
    echo
    echo
    echo
    echo
    echo
    echo
    echo
    echo
    echo
    echo
    echo
  fi
  if [ "$2" == "pause" ]; then
    sleep 1
    open prove-01/01-prove_response.docx
    read -p "Press Enter to continue..."
  fi
  cd ..
done
cd $priorDir
echo "Job's finished"
