#!/bin/sh
# The runner's workspace for the toy (run.py), built inside the judge's image without network: the two programs, the
# list of kinds and the toy's compiled statements. Reads <source> (tools/judge/proof), writes <workspace>.
set -eu
SRC=$1
OUT=$2
mkdir -p /tmp/w
cp -r "$SRC/checker" "$SRC/toy" /tmp/w/
cd /tmp/w/checker
HOME=/tmp lake build
mkdir -p "$OUT/bin" "$OUT/lib/Toy"
cp .lake/build/bin/bee_compile .lake/build/bin/bee_verify "$OUT/bin/"
cp "$SRC/allowed-kinds.txt" "$OUT/"
cd /tmp/w/toy
lean -o "$OUT/lib/Toy/Statements.olean" Toy/Statements.lean
