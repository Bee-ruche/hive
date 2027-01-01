#!/usr/bin/env bash
# The check a cloud session makes of a proof (tools/hive/proof-checker.sh: docs/cloud.md, section 6) against the real
# network, Docker and Lean, on the toy project of the proof judge (tools/judge/proof_toy): what its tests' stand-ins
# never run. Prepare fetches Lean (about a gigabyte) and builds the judge's two programs, both of this very commit, which
# stands in for the hive's main; then a right proof passes, and the toy's stub is refused by the judge's first step.
#
# - Run by the job « The proof judge's checker » (.github/workflows/tests.yml), on a machine thrown away after it.
# - Everything is written in a home of the smoke's own, a new folder it leaves there and names: nothing of ~/.hive is
#   read or written.
# - The toy is no repository of GitHub's: the one file asked of it there, its caller of the run, is given here by a
#   stand-in curl, which passes every other address on. And git is told that the hive's address is a copy of this
#   clone made here (commit first), so that a change of the judge or of the check is tried before it is merged, in a
#   copy of the hive under another name too (docs/fork.md).
#
# usage: bash tools/hive/smoke_proof_checker.sh
set -euo pipefail
here=$(cd "$(dirname "$0")/../.." && pwd -P)
home=$(mktemp -d "${RUNNER_TEMP:-${TMPDIR:-/tmp}}/hive-smoke-proof.XXXXXX")
echo "smoke: in $home"
address=$(tr -d '\r\n' < "$here/tools/hive/address")
pin=$(git -C "$here" rev-parse --verify 'HEAD^{commit}')
git clone --quiet --bare "file://$here" "$home/hive.git"
git -C "$home/hive.git" update-ref refs/heads/main "$pin"

cp -r "$here/tools/judge/proof_toy" "$home/toy"
python3 -B -c 'import sys; sys.path[:0] = [sys.argv[1] + "/tools/judge", sys.argv[1] + "/tools/hive"]; import test_proof
print(test_proof.ADD_COMM, end="")' "$here" > "$home/toy/Proofs/add_comm.lean"
echo "    uses: $address/.github/workflows/run.yml@$pin" > "$home/caller.yml"
mkdir "$home/bin"
curl=$(command -v curl)
cat > "$home/bin/curl" << END
#!/bin/bash
case "\${*: -1}" in */toy/toy/HEAD/*) exec cat '$home/caller.yml' ;; esac
exec '$curl' "\$@"
END
chmod +x "$home/bin/curl"

cd "$home/toy"
checker() {
  HOME="$home" PATH="$home/bin:$PATH" GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0="url.file://$home/hive.git.insteadOf" \
    GIT_CONFIG_VALUE_0="https://github.com/$address" bash "$here/tools/hive/proof-checker.sh" "$@"
}
checker prepare toy/toy
# said <code> <words> <statement>: the check of that statement ends with that code and says those words.
said() {
  local status=0
  checker check toy/toy "$3" > "$home/said" 2>&1 || status=$?
  cat "$home/said"
  [ "$status" = "$1" ] && grep -qF "$2" "$home/said" || { echo "smoke: FAILED: $3: code $status, where $1 and « $2 » were due"; exit 1; }
}
said 0 "passes the judge's three steps as run here" add_comm
said 1 "REFUSED by the judge's first step" double
echo "smoke: PASSED"
