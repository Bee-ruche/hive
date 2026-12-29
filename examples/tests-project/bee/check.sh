#!/bin/sh
# The project's check, run by a bee in its sandbox from the root of the clone. A quick look, not the judge: it does not
# measure coverage or mutants, nor count "steps" (bee/tests/project.json): an input over it passes here and is refused by
# the judge. It builds in a folder of its own and writes nothing in the tree but what "case" names.
#
#   sh bee/check.sh                     every case of cases/ is answered as it says, and the sanitizers are silent
#   sh bee/check.sh try INPUT           the answer and status of the library on INPUT, plain and sanitized
#   sh bee/check.sh case INPUT NAME     writes cases/NAME.case: INPUT and the library's answer to it
#
# INPUT is a file holding the input's bytes and nothing else. The sandbox's /tmp is emptied after each command, so make it and
# use it in one: sh -c 'printf %s "1 + 2" > /tmp/in && sh bee/check.sh try /tmp/in'
# ARCHITECT: keep the next lines as bee/tests/project.json has them; the rest serves any library. For a manifest
# that names bugs, add their build and their files (docs/tests-judge.md, "A task that asks for a bug").
LIBRARY="lib/calc.c"
DRIVER="bee/tests/driver.c"
INCLUDE="-Ilib"
CASES=cases
STD=c99
CASE_BYTES=8192
ANSWER_BYTES=1024
RUN_SECONDS=10

set -u
export LC_ALL=C
[ -f bee/tests/project.json ] || { echo "run it from the root of the clone" >&2; exit 2; }
build=$(mktemp -d) || exit 2
trap 'rm -rf "$build"' EXIT
# $LIBRARY, $DRIVER and $INCLUDE are lists of words: left unquoted on purpose.
gcc -std=$STD -O0 $INCLUDE $LIBRARY $DRIVER -o "$build/plain" || exit 2
gcc -std=$STD -O0 -g -fsanitize=address,undefined -fno-sanitize-recover=all $INCLUDE $LIBRARY $DRIVER \
  -o "$build/sanitized" || exit 2
export ASAN_OPTIONS=detect_leaks=0:allocator_may_return_null=1:exitcode=86 UBSAN_OPTIONS=halt_on_error=1:exitcode=86:print_stacktrace=1

size() { wc -c < "$1" | tr -d ' '; }

run() { # run BUILD INPUT: sets status; the answer in $build/out. Bounded in time and in what it writes.
  ( ulimit -c 0; ulimit -f 4096 2> /dev/null; exec timeout -k 2 $RUN_SECONDS "$build/$1" < "$2" > "$build/out" 2> "$build/errors" )
  status=$?
}

how() { # how: says how a run that gave no answer ended
  case $status in
    124|137) echo "stopped after $RUN_SECONDS s, or killed" ;;
    153) echo "stopped: it wrote too much" ;;
    *) echo "status $status" ;;
  esac
}

both() { # both INPUT: leaves an answer a case may expect in $build/out and status; else says why not and returns 1
  run plain "$1"
  [ "$status" -le 63 ] || { why="no answer a case may expect ($(how))"; return 1; }
  [ "$(size "$build/out")" -le "$ANSWER_BYTES" ] || { why="the answer is over $ANSWER_BYTES bytes"; return 1; }
  cp "$build/out" "$build/answer"
  plain=$status
  run sanitized "$1"
  [ "$status" != 86 ] || { why="the sanitizers report on it"; return 1; }
  [ "$status" = "$plain" ] && cmp -s "$build/out" "$build/answer" || { why="the sanitized build answers otherwise ($(how))"; return 1; }
}

frame() { # frame INPUT: the case file of INPUT, $build/out and status
  printf 'input %s\n' "$(size "$1")"
  cat "$1"
  printf '\nanswer %s %s\n' "$status" "$(size "$build/out")"
  cat "$build/out"
  printf '\n'
}

case ${1:-all} in
  all)
    failed=0
    for file in "$CASES"/*.case; do
      [ -f "$file" ] || continue
      [ "$(size "$file")" -le "$CASE_BYTES" ] || { echo "FAIL $file: over $CASE_BYTES bytes"; failed=1; continue; }
      first=$(head -n 1 "$file")
      count=${first#input }
      case $count in ''|*[!0-9]*) echo "FAIL $file: not a case file"; failed=1; continue ;; esac
      tail -c +$((${#first} + 2)) "$file" | head -c "$count" > "$build/in"
      both "$build/in" || { echo "FAIL $file: $why"; failed=1; continue; }
      frame "$build/in" > "$build/again"
      if cmp -s "$file" "$build/again"; then echo "ok   $file"; else echo "FAIL $file: the library answers otherwise (status $status)"; failed=1; fi
    done
    exit $failed
    ;;
  try)
    [ -f "${2:-}" ] || { echo "usage: sh bee/check.sh try INPUT" >&2; exit 2; }
    for kind in plain sanitized; do
      run $kind "$2"
      echo "$kind build: $(how), $(size "$build/out") bytes of answer:"
      head -c "$ANSWER_BYTES" "$build/out"
      echo
    done
    head -c 4096 "$build/errors"
    ;;
  case)
    [ $# -eq 3 ] && [ -f "$2" ] || { echo "usage: sh bee/check.sh case INPUT NAME" >&2; exit 2; }
    case $3 in ''|[!a-z0-9]*|*[!a-z0-9_-]*) set -- "$1" "$2" "" ;; esac
    [ -n "$3" ] && [ ${#3} -le 64 ] || { echo "a name is 1 to 64 of a-z, 0-9, - and _, a letter or a digit first" >&2; exit 2; }
    [ ! -e "$CASES/$3.case" ] || { echo "$CASES/$3.case exists already: keep the name your task gives; if this file is your own earlier try, remove it and run this again" >&2; exit 2; }
    both "$2" || { echo "no case written: $why" >&2; exit 1; }
    frame "$2" > "$build/new"
    [ "$(size "$build/new")" -le "$CASE_BYTES" ] || { echo "the case file is over $CASE_BYTES bytes" >&2; exit 1; }
    mkdir -p "$CASES" && cp "$build/new" "$CASES/$3.case" && echo "written: $CASES/$3.case (status $status)"
    ;;
  *)
    echo "usage: sh bee/check.sh [try INPUT | case INPUT NAME]" >&2
    exit 2
    ;;
esac
