#!/bin/bash
# mvAssignmentFromGithubToCanvas.sh — an OLD one-off helper from an earlier workflow that read saved
# Canvas "links/*.html" pages, pulled each student's GitHub username out of them, renamed folders,
# and re-cloned by student name. It is NOT used by the current dashboard workflow and most of it is
# commented out — kept only for reference. Don't rely on it; prefer syncAll.sh / getRepos.sh.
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

for D in `find links/*.html`
do
  # echo $D
  # if [[ "$D" =~ ^\./d.*$1.* ]]; then
  student=$(echo ${D} | sed 's#.*/\([^_]*\)_.*html#\1#')
  github=$(cat ${D} | sed -e '1,13d' | sed -e '2,4d' | sed 's#.*prove-01-\([^"\.]*\)\(.git\)\?.*$#\1#')
  echo $1${github} $1${student}
  mv $1$github $1$student
  git clone git@github.com...prove-01-$student.git $student

  # cp $1${github}/run.out results/${student}.out
  

  # cd ${D}
  # # filename=`echo "${D}.zip" | sed s#^\./##`
  # if test -f "run.out"; then
  #   echo Skipping already run code: ${D}
  # else
  #   echo -n Running code: ${D}...
  #   rm -rf .idea bin obj .DS_Store >/dev/null 2>&1
  #   dotnet build >build.out 2> build.err && dotnet run >run.out 2> run.err
  #   echo done
  # fi
  # pwd
  # if [[ "${machine}" =~ ^Windows ]]; then
  #   powershell "Compress-Archive .\\\* ..\\${filename}"
  # elif [[ "${machine}" =~ ^Mac ]]; then
  #   echo "Edit the script and add lines to make zip work for Mac"
  #   exit 1
  # fi
  # cd ../..
  # fi
done

