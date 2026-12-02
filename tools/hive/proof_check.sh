#!/bin/sh
# The worker's check of one proof file, for a project whose judge is of the proof kind (docs/proof-judge.md), run INSIDE
# THE SANDBOX ONLY: the local bee's launcher (local.sh sandbox) runs it in the hive's proof checker, an image built from
# the proof judge's own files (tools/judge/proof: its Dockerfile, its two programs, its list of kinds) at the commit of
# the hive the project's run uses, and shows this file there, read-only, at /hive/proof-check.sh, taken from that same
# commit: the check and the programs it runs are always of one commit.
#
#   sh /hive/proof-check.sh <statement>        (at the root of the clone: the CHECK line hive start gives says so)
#
# It runs the judge's three steps on Proofs/<statement>.lean, as tools/judge/proof/run.py runs them, with the same
# programs and the same arguments: the project's statements compiled (bee/proof/Statements.lean); the first step
# (bee_compile), which compiles the file command by command against the judge's list of allowed syntax; the second
# (bee_verify), which checks it again with Lean's kernel, compares its theorem's type with the statement's and audits its
# axioms; the third, a second kernel (Lean's exporter, then nanoda). What the judge does that this does not: the
# comparison of the candidate's tree with the tip's (only the task's file may differ); the bound on the file's size (1
# MiB, run.py SOURCE_MAX); each step in a container of its own, with its memory bound and its kill a few seconds past its
# time (run.py GRACE), where this has the sandbox's memory and timeout's; the check that the first step left its one
# compiled module and nothing else, of bounded size. A file this accepts can still be refused for those; a file this refuses (exit code
# 1, a step's REFUSED), the judge refuses. tools/hive/test_hive.py holds its words to run.py's (TestTheProofCheck).
#
# Exit code: 0 passes the three steps as run here; 1 refused (the reason above it); 2 a wrong use; 3 not the hive's proof
# checker; 4 the project's statements do not compile (not the file's fault); 5 the second kernel failed, or a step ended
# otherwise (the judge would fail to judge the file, not refuse it); 6 a step stopped at a bound (a limit: the judge refuses the file for it).
set -eu
name="${1:-}"
case "$name" in
  [a-z]*) case "$name" in *[!a-z0-9_]*) name="" ;; esac ;;
  *) name="" ;;
esac
[ -n "$name" ] && [ ${#name} -le 64 ] || { echo "proof-check: usage: sh /hive/proof-check.sh <statement> (lower-case letters, digits and _, a letter first)" >&2; exit 2; }
for program in /opt/bee/bin/bee_compile /opt/bee/bin/bee_verify /opt/bee/allowed-kinds.txt; do
  [ -f "$program" ] || { echo "proof-check: $program is missing: this is not the hive's proof checker (local.sh sandbox builds it for a proof project)" >&2; exit 3; }
done
command -v leanexport > /dev/null && command -v nanoda_bin > /dev/null && command -v lean > /dev/null \
  || { echo "proof-check: lean, leanexport or nanoda_bin is missing: this is not the hive's proof checker" >&2; exit 3; }
[ -f bee/proof/project.json ] && [ -f bee/proof/Statements.lean ] \
  || { echo "proof-check: no bee/proof/project.json or bee/proof/Statements.lean here: run it at the root of the clone of a proof project" >&2; exit 2; }
grep -q "\"$name\"" bee/proof/project.json || { echo "proof-check: bee/proof/project.json lists no statement $name" >&2; exit 2; }
[ -f "Proofs/$name.lean" ] && [ ! -L "Proofs/$name.lean" ] || { echo "proof-check: Proofs/$name.lean is not a plain file" >&2; exit 2; }
# Each step's time bound, the manifest's (as the judge gives each step), 600 s where it cannot be read.
seconds=$(sed -n 's/.*"seconds" *: *\([0-9][0-9]*\).*/\1/p' bee/proof/project.json | head -n 1)
case "$seconds" in ""|*[!0-9]*) seconds=600 ;; esac

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir "$work/lib" "$work/source" "$work/crossed"
cp bee/proof/Statements.lean "$work/lib/Statements.lean"
cp "Proofs/$name.lean" "$work/source/Candidate.lean"
(cd "$work/lib" && timeout "$seconds" lean -o Statements.olean Statements.lean > "$work/statements.log" 2>&1) \
  || { tail -n 20 "$work/statements.log" >&2; echo "proof-check: the project's statements do not compile (not your file's fault)" >&2; exit 4; }

# How a step ended, as run.py reads it: refused on its exit code 1 with a last line « REFUSED … » of its standard
# output (its error output is shown, never read); stopped at a bound (timeout's 124, or a kill: 137, the sandbox's
# memory) is no refusal, the judge's own failure to judge (section 4); any other ending, the judge's failure too.
last() { grep -v '^[[:space:]]*$' "$1.out" | tail -n 1; }  # (the last line of a step's standard output)
ended() {  # <which step> <its log> <its exit status>: back where it ended well; else what it means, and the exit
  [ "$3" -eq 0 ] && return 0
  tail -n 20 "$2.out"; tail -n 20 "$2.err" >&2
  case "$3" in
    124|137) echo "proof-check: the judge's $1 step stopped at a bound (its time, $seconds s, or the sandbox's memory): the judge refuses a file for that: its proof exceeds the judge's bounds (a limit)"; exit 6 ;;
  esac
  if [ "$3" -eq 1 ] && last "$2" | grep -q '^REFUSED '; then echo "proof-check: REFUSED by the judge's $1 step (the reason above)"; exit 1; fi
  echo "proof-check: the judge's $1 step ended otherwise (exit $3): the judge would fail to judge this file, not refuse it (tell the project)"
  exit 5
}
# The first step (run.py: bee_compile <list> <source> Candidate <compiled module> <modules…>).
status=0
LEAN_PATH="$work/lib" timeout "$seconds" /opt/bee/bin/bee_compile /opt/bee/allowed-kinds.txt "$work/source/Candidate.lean" Candidate \
    "$work/crossed/Candidate.olean" Statements > "$work/compile.out" 2> "$work/compile.err" || status=$?
ended first "$work/compile" "$status"
# The second step (run.py: bee_verify <compiled module> <statement> <modules…>), which gives the verdict: accepted only
# on its exit code 0 with a last line « ACCEPTED … ».
LEAN_PATH="$work/lib" timeout "$seconds" /opt/bee/bin/bee_verify "$work/crossed/Candidate.olean" "Statements.$name" Statements \
    > "$work/verify.out" 2> "$work/verify.err" || status=$?
ended second "$work/verify" "$status"
last "$work/verify" | grep -q '^ACCEPTED ' || ended second "$work/verify" 2
last "$work/verify"
# The third step, the second kernel (run.py: KERNEL and NANODA): the solution and all it rests on exported by Lean's
# exporter, which must leave no error and end with the solution (a theorem, the last dumped, whose name's last part is
# « solution »: the exporter ends well even where it finds no such constant), then checked again by nanoda with the
# three axioms.
printf '%s\n' '{"use_stdin": true, "permitted_axioms": ["propext", "Classical.choice", "Quot.sound"], "unpermitted_axiom_hard_error": false, "nat_extension": true, "string_extension": true, "print_success_message": true}' \
  > "$work/nanoda.json"
exported() {  # the export as run.py's KERNEL takes it
  [ ! -s "$work/export.err" ] || return 1
  tail -n 1 "$work/export.ndjson" | grep -q '^{"thm":' || return 1
  n=$(tail -n 1 "$work/export.ndjson" | sed -n 's/.*"name":\([0-9][0-9]*\).*/\1/p')
  [ -n "$n" ] && grep -q "^{\"in\":$n,\"str\":{\"pre\":[0-9][0-9]*,\"str\":\"solution\"}}$" "$work/export.ndjson"
}
if ! LEAN_PATH="$work/lib:$work/crossed" timeout "$seconds" leanexport Candidate -- "Statements.$name.solution" > "$work/export.ndjson" 2> "$work/export.err" \
    || ! exported; then
  head -c 400 "$work/export.err"
  echo "proof-check: the second kernel's export failed: the judge would fail to judge this file (tell the project)"
  exit 5
fi
if ! timeout "$seconds" nanoda_bin "$work/nanoda.json" < "$work/export.ndjson" > "$work/kernel.log" 2>&1 \
    || ! grep -q '^Checked [0-9]* declarations with no typechecker errors' "$work/kernel.log"; then
  tail -n 5 "$work/kernel.log"
  echo "proof-check: the second kernel does not agree: the judge would fail to judge this file (tell the project)"
  exit 5
fi
echo "proof-check: Proofs/$name.lean passes the judge's three steps as run here (not its memory bounds, its bound on the file's size, nor the comparison of trees)"
