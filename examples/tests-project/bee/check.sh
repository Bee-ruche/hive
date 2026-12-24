#!/bin/sh
# The project's check, run by a bee in its sandbox from the root of the clone. A quick look, not the judge: it does not
# measure coverage or mutants. It builds in a folder of its own and writes nothing in the tree but what "case" names.
#
#   sh bee/check.sh                     every case of cases/ is answered as it says, and the sanitizers are silent
#   sh bee/check.sh try INPUT           the answer and status of the library on INPUT, plain and sanitized
#   sh bee/check.sh case INPUT NAME     writes cases/NAME.case: INPUT and the library's answer to it
#
# INPUT is a file holding the input's bytes and nothing else.
# ARCHITECT: keep the next lines as bee/tests/project.json has them; the rest serves any library. For a manifest
# that names bugs, add their build and their files (docs/tests-judge.md, "A task that asks for a bug").
LIBRARY="lib/calc.c"
DRIVER="bee/tests/driver.c"
INCLUDE="-Ilib"
CASES=cases
STD=c99
CASE_BYTES=8192
ANSWER_BYTES=1024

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

run() { # run BUILD INPUT: sets status; the answer in $build/out
  timeout 10 "$build/$1" < "$2" > "$build/out" 2> "$build/errors"
  status=$?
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
      first=$(head -n 1 "$file")
      count=${first#input }
      case $count in ''|*[!0-9]*) echo "FAIL $file: not a case file"; failed=1; continue ;; esac
      tail -c +$((${#first} + 2)) "$file" | head -c "$count" > "$build/in"
      run plain "$build/in"
      frame "$build/in" > "$build/again"
      if ! cmp -s "$file" "$build/again"; then echo "FAIL $file: the library answers otherwise (status $status)"; failed=1; continue; fi
      run sanitized "$build/in"
      if [ "$status" = 86 ]; then echo "FAIL $file: the sanitizers report on it"; failed=1; else echo "ok   $file"; fi
    done
    exit $failed
    ;;
  try)
    [ -f "${2:-}" ] || { echo "usage: sh bee/check.sh try INPUT" >&2; exit 2; }
    run plain "$2"
    echo "plain build: status $status, $(size "$build/out") bytes of answer:"
    head -c "$ANSWER_BYTES" "$build/out"
    run sanitized "$2"
    echo "sanitized build: status $status"
    cat "$build/errors"
    ;;
  case)
    [ $# -eq 3 ] && [ -f "$2" ] || { echo "usage: sh bee/check.sh case INPUT NAME" >&2; exit 2; }
    case $3 in ''|*[!a-z0-9_-]*) echo "a name is of lower-case letters, digits, - and _" >&2; exit 2 ;; esac
    run plain "$2"
    [ "$status" -le 63 ] || { echo "the run ended with status $status: no answer a case may expect" >&2; exit 1; }
    [ "$(size "$build/out")" -le "$ANSWER_BYTES" ] || { echo "the answer is over $ANSWER_BYTES bytes" >&2; exit 1; }
    frame "$2" > "$build/new"
    [ "$(size "$build/new")" -le "$CASE_BYTES" ] || { echo "the case file is over $CASE_BYTES bytes" >&2; exit 1; }
    mkdir -p "$CASES" && cp "$build/new" "$CASES/$3.case" && echo "written: $CASES/$3.case (status $status)"
    ;;
  *)
    echo "usage: sh bee/check.sh [try INPUT | case INPUT NAME]" >&2
    exit 2
    ;;
esac
