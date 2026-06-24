#!/bin/bash
# fetchAll.sh — run `git pull --all` in every student folder of a section.
# A blunt, older refresh helper (syncAll.sh / pullAll.sh are the ones the app uses).
# INPUT: $1 = the grading folder, e.g. grading/s26-prove-06-kay_roster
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

