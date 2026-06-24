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

for D in `find ${dir} -maxdepth 1 -mindepth 1 -type d`
do
  cd ${D}
  git pull --all
  echo "Success ${D} - $?"
  cd ../../..
done

