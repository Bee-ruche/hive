#!/bin/sh
# The proof judge's suite (docs/proof-judge.md): each file of suite/ says, on its first two lines, the statement it
# proves and the verdict it must get (`accepted` or `refused`). Runs in the judge's image, without network, from a
# folder where the checker (checker/.lake/build/bin) and the toy's compiled statements (toy) are built. Every case must
# get its verdict; one that does not fails the suite.
set -u
HERE=$(cd "$(dirname "$0")" && pwd)
BIN=${BIN:-$HERE/checker/.lake/build/bin}
KINDS=$HERE/allowed-kinds.txt
export LEAN_PATH=${LEAN_PATH:-$HERE/toy}
failed=0
for case in "$HERE"/suite/*.lean; do
  name=$(basename "$case" .lean)
  statement=$(sed -n '1s/^-- statement: //p' "$case")
  expect=$(sed -n "2s/^-- expect: //p" "$case")
  reason=$(sed -n "3s/^-- reason: //p" "$case")
  # A case's headers are read where they must be, or the case fails: a verdict of the two, a reason for every refusal,
  # and `-- alone:` on line 4 only (elsewhere, the second loop would skip it).
  if [ -z "$statement" ] || { [ "$expect" != accepted ] && [ "$expect" != refused ]; } \
     || { [ "$expect" = refused ] && [ -z "$reason" ]; } \
     || [ "$(grep -c '^-- alone:' "$case")" != "$(sed -n '4p' "$case" | grep -c '^-- alone:')" ]; then
    echo "FAIL $name: its headers (statement, expect, a reason for a refusal, alone on line 4)"
    failed=1
    continue
  fi
  out=$(mktemp -d)
  said=$(timeout 300 "$BIN/bee_compile" "$KINDS" "$case" Candidate "$out/Candidate.olean" Toy.Statements 2>&1)
  code=$?
  if [ $code -eq 0 ]; then
    said=$(timeout 300 "$BIN/bee_verify" "$out/Candidate.olean" "$statement" Toy.Statements 2>&1)
    code=$?
  fi
  rm -rf "$out"
  case $code in
    0) got=accepted ;;
    1) got=refused ;;
    *) got="judge-failed($code)" ;;
  esac
  line=$(printf '%s' "$said" | tail -n 1 | cut -c1-200)
  if [ "$got" = "$expect" ] && { [ -z "$reason" ] || printf "%s" "$line" | grep -qF -- "$reason"; }; then
    echo "ok   $name: $got ($line)"
  else
    echo "FAIL $name: expected $expect${reason:+ ($reason)}, got $got ($line)"
    failed=1
  fi
done

# The second step alone: the cases that say `-- alone: <words>` are compiled by plain Lean, with no whitelist, as a
# subverted first step would leave them; the verdict step must then say those words (`ACCEPTED` where a case is only
# refused by the whitelist and does no harm to the verdict).
for case in "$HERE"/suite/*.lean; do
  alone=$(sed -n '4s/^-- alone: //p' "$case")
  [ -n "$alone" ] || continue
  name=$(basename "$case" .lean)
  statement=$(sed -n '1s/^-- statement: //p' "$case")
  out=$(mktemp -d)
  cp "$case" "$out/Candidate.lean"
  if ! (cd "$out" && timeout 300 lean -o Candidate.olean Candidate.lean > lean.log 2>&1); then
    echo "FAIL $name (alone): plain Lean does not compile it, so the second step alone is not tried: $(tail -n 1 "$out/lean.log" | cut -c1-160)"
    failed=1
    rm -rf "$out"
    continue
  fi
  said=$(timeout 300 "$BIN/bee_verify" "$out/Candidate.olean" "$statement" Toy.Statements 2>&1)
  code=$?
  said=$(printf '%s' "$said" | tail -n 1 | cut -c1-200)
  rm -rf "$out"
  # The exit code too: 0 where the words are ACCEPTED, 1 (a refusal) for every other.
  case $alone in ACCEPTED*) want=0 ;; *) want=1 ;; esac
  if [ $code -eq $want ] && printf "%s" "$said" | grep -qF -- "$alone"; then
    echo "ok   $name (alone): $said"
  else
    echo "FAIL $name (alone): expected « $alone » with exit $want, got exit $code ($said)"
    failed=1
  fi
done

# Every kind of the list is one Lean really gives: some accepted case of the suite produces it (`bee_compile --kinds`).
# A name of the list's own, which no file produces, refuses the construct it was meant for without anyone noticing
# (the first real project met such names: the focusing dot, `calc`, `next`, `by_cases`, doc comments, sections).
seen=$(mktemp)
listed=$(mktemp)
for case in "$HERE"/suite/*.lean; do
  [ "$(sed -n '2s/^-- expect: //p' "$case")" = accepted ] || continue
  if ! timeout 300 "$BIN/bee_compile" --kinds "$case" >> "$seen"; then
    echo "FAIL $(basename "$case" .lean): its kinds were not read"
    failed=1
  fi
done
LC_ALL=C sort -u -o "$seen" "$seen"
grep -v '^#' "$KINDS" | grep -v '^[[:space:]]*$' | LC_ALL=C sort -u > "$listed"
unused=$(LC_ALL=C comm -23 "$listed" "$seen")
rm -f "$seen" "$listed"
if [ -n "$unused" ]; then
  for k in $unused; do echo "FAIL the list's kind $k: no accepted case of the suite produces it"; done
  failed=1
else
  echo "ok   every kind of the list is produced by an accepted case"
fi
exit $failed
