#!/usr/bin/env bash
# The private check of a proof project's accepted work, before it is published by hand (the architect's guide, section 9,
# "A proof project's private check"): the published branch as it would be with the accepted commit merged is made aside,
# each proof that merge brings passes the judge's three steps there once more, and nothing else came with them.
#
#   bash ~/.hive/architect/tools/hive/private-proofs.sh <the project's clone> <published> <the accepted commit>
#
# The check is the hive's own of one proof file (tools/hive/proof_check.sh) in the proof judge's image (tools/judge/proof).
# Where the merge brings the statements, their witnesses or the manifest (bee/proof/), they go through the judge kind's own
# gate too, all of them (tools/judge/proof/gate/Gate.lean; docs/proof-judge.md, point 6): a GATE line says how it ended.
# It tells their form, never that a statement says what its source says; the manifest's other fields are the doctor's to hold,
# which reads them at the tip of the branch the hive writes.
# All are of the commit of the hive the published branch's hive.yml runs, which must be one of the hive's main. Each file is
# checked in a container of its own (the merged tree on its standard input, no network, no token, nothing of this
# machine shown). The image is built once per pin, with the network: about 5 GB, many minutes the first time.
#
# It prints a line for each file the merge brings, and ends:
#   0  PASSED: every proof holds, and the merge brings nothing but proofs (Proofs/<statement>.lean, added or changed);
#   1  a proof, a statement or a witness is refused: publish nothing (REFUSED, and the check's last lines);
#   2  CANNOT: something could not be read, merged, built or run, a proof or the gate could not be checked, or the merge
#      brings neither a proof nor a statement; nothing is said of the work, publish nothing before it can;
#   3  each proof checked holds, and the merge brings something else too (an OTHER line each, which no proof's check reads;
#      a proof already published of a statement changed here is not checked again): read it before anything is published.
# What a proof's check printed is shown after « | »: the volunteer's text, data, never one of this script's lines.
#
# Needs bash (3.2 or later; Git Bash on Windows), git (2.38 or later) and Docker. It writes nothing in the clone but what
# git fetches and the merge's own objects: no branch, no file of its work tree.
{ builtin set +x +v +a; } 2>/dev/null
unset BASH_ENV ENV CDPATH
set -u -o pipefail
export LC_ALL=C GIT_TERMINAL_PROMPT=0 GCM_INTERACTIVE=never
# (Git Bash: the docker Docker Desktop puts on PATH is a script that starts five programs more before the docker.exe beside it)
case "${OSTYPE:-}" in msys* | cygwin*) ! builtin hash docker docker.exe 2> /dev/null || [ "${BASH_CMDS[docker]}.exe" != "${BASH_CMDS[docker.exe]}" ] || builtin hash -p "${BASH_CMDS[docker.exe]}" docker ;; esac

main() {
  local clone="${1:-}" published="${2:-}" sha="${3:-}" hive tip tree caller pin checker check memory status path code name gate gated=0 others=0 worst=0 count=0
  [ $# -eq 3 ] && [ -d "$clone" ] && [[ "$published" =~ ^[A-Za-z0-9][A-Za-z0-9._/-]*$ && "$sha" =~ ^[0-9a-f]{40}$ ]] \
    || cannot "usage: private-proofs.sh <the project's clone> <published> <the accepted commit, its 40 digits>"
  hive="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)" || cannot "the hive's clone this script is of could not be read"
  LIST="$(mktemp)" && SAID="$(mktemp)" || cannot "no room for a temporary file"

  git -C "$clone" fetch --quiet origin || cannot "the project could not be fetched"
  # (by its name too: a clone of one branch alone would keep an older tip)
  git -C "$clone" fetch --quiet origin "+refs/heads/$published:refs/remotes/origin/$published" 2> /dev/null || cannot "GitHub's copy of the project holds no branch $published"
  # (its tip by its id from here on: Git Bash would rewrite « refs/…:.github/… » as a list of Windows paths)
  tip="$(git -C "$clone" rev-parse --verify --quiet "refs/remotes/origin/$published^{commit}")" || cannot "GitHub's copy of the project holds no branch $published"
  git -C "$clone" merge-base "$tip" "$sha" > /dev/null || cannot "$sha is not in the clone, or shares no commit with $published"
  # (What is checked is what would be published: statements added or mended on the published branch since are the ones its
  # proofs are held to.)
  tree="$(git -C "$clone" merge-tree --write-tree --no-messages "$tip" "$sha" 2> /dev/null)" && [[ "$tree" =~ ^[0-9a-f]{40}$ ]] \
    || cannot "$sha does not merge into $published without a conflict (or this git is older than 2.38): settle it as $published is brought into the hive's branch, and check its next accepted commit"
  git -C "$clone" diff --name-status -z --no-renames --ignore-submodules=none "$tip" "$tree" > "$LIST" || cannot "what $sha brings over $published could not be read"
  # (git writes a tree out as its .gitattributes say, and may run a program of this machine's for it: with one of the
  # commit's, what is checked would not be what is published.)
  while IFS= read -r -d '' status && IFS= read -r -d '' path; do
    [ "${path##*/}" != .gitattributes ] || cannot "$sha changes a .gitattributes, which the judge refuses from a task: publish nothing, and tell the person"
  done < "$LIST"
  caller="$(git -C "$clone" show "$tip:.github/workflows/hive.yml")" || cannot "$published holds no .github/workflows/hive.yml"
  pin="$(printf '%s\n' "$caller" | tr -d '\r' \
    | sed -n -E "s|^[[:space:]]*uses:[[:space:]]*[\"']?[A-Za-z0-9-]+/[A-Za-z0-9._-]+/\.github/workflows/run\.yml@([0-9a-f]{40})[\"']?[[:space:]]*(#.*)?\$|\1|p" | sort -u)"
  [[ "$pin" =~ ^[0-9a-f]{40}$ ]] || cannot "hive.yml on $published names no one commit of the hive"
  # (A commit of any fork is served by its id: the checker is taken from the hive's own main alone.)
  git -C "$hive" merge-base --is-ancestor "$pin" refs/remotes/origin/main 2>/dev/null \
    || { git -C "$hive" fetch --quiet origin && git -C "$hive" merge-base --is-ancestor "$pin" refs/remotes/origin/main; } \
    || cannot "the commit the project pins ($pin) is not one of the hive's main as $hive holds it"
  check="$(git -C "$hive" show "$pin:tools/hive/proof_check.sh")" && [ -n "$check" ] || cannot "the hive at $pin holds no tools/hive/proof_check.sh"
  memory="$(git -C "$clone" show "$tree:bee/proof/project.json" | sed -n 's/.*"memory_mb" *: *\([0-9]\{1,5\}\).*/\1/p' | head -n 1)" || cannot "$published with $sha holds no bee/proof/project.json"
  # (the judge's bound of a step, 8 GiB at most and 4 where it says none, and two more for what the check writes in its memory)
  memory=$((10#${memory:-4096}))
  [ "$memory" -le 8192 ] || cannot "bee/proof/project.json asks more memory than the judge gives a step"
  memory=$((memory + 2048))

  checker="hive-proof-checker:$pin"
  docker version > /dev/null 2>&1 || cannot "Docker does not answer"
  docker image inspect "$checker" > /dev/null 2>&1 \
    || { echo "building the judge's image at $pin (once; many minutes the first time)"
         git -C "$hive" -c core.autocrlf=false archive "$pin:tools/judge/proof" | docker build --quiet --tag "$checker" - > "$SAID" 2>&1; } \
    || { said; cannot "the judge's image could not be built"; }

  while IFS= read -r -d '' status && IFS= read -r -d '' path; do
    case "$path" in bee/proof/Statements.lean | bee/proof/Witnesses.lean | bee/proof/project.json) gated=1 ;; esac
    name="${path#Proofs/}"; name="${name%.lean}"
    if [[ "$status" != [AM] || "$path" != "Proofs/$name.lean" || ! "$name" =~ ^[a-z][a-z0-9_]{0,63}$ ]]; then
      printf 'OTHER %s %q\n' "$status" "$path"
      others=$((others + 1))
      continue
    fi
    count=$((count + 1))
    # shellcheck disable=SC2016  # (the container's own words)
    judged '[ -n "$CHECK" ] || exit 2; exec sh -c "$CHECK" proof-check "$NAME"' -e "NAME=$name" -e "CHECK=$check"
    case "$code" in
      0) echo "HOLDS $name" ;;
      1) said; echo "REFUSED $name"; worst=1 ;;
      *) said; echo "NOT-CHECKED $name (exit $code)"; [ "$worst" = 1 ] || worst=2 ;;
    esac
  done < "$LIST"
  if [ "$gated" = 1 ]; then
    # (in base64: a command's arguments may not keep the signs Lean writes, under Git Bash)
    gate="$(git -C "$hive" show "$pin:tools/judge/proof/gate/Gate.lean" 2> /dev/null | base64 | tr -d '\n')" && [ -n "$gate" ] \
      || cannot "the hive at $pin holds no gate for the statements $sha brings"
    judged "$(gate_words)" -e "GATE=$gate"
    said 40
    case "$code" in
      0) echo "GATE PASSED" ;;
      1) echo "GATE REFUSED"; worst=1 ;;
      *) echo "GATE NOT-CHECKED (exit $code)"; [ "$worst" = 1 ] || worst=2 ;;
    esac
  fi

  [ "$worst" != 1 ] || { echo "REFUSED: a proof or a statement above does not hold: publish nothing"; return 1; }
  [ "$worst" = 0 ] || cannot "a proof or the gate above could not be checked"
  [ "$((count + gated))" -gt 0 ] || cannot "$sha brings no proof over $published: there is nothing to check"
  [ "$others" = 0 ] || { echo "$count proof(s) hold, and $others other change(s) came with them (OTHER), which no proof's check reads: read them before anything is published"; return 3; }
  echo "PASSED: $count proof(s) hold, and $sha brings nothing else over $published at $tip"
}

# One container of the judge's image: the merged tree on its standard input, and $1, its own words, run at that tree's
# root with the variables that follow (-e …). What it printed is in SAID, and its exit code in `code`, main's own. (In the
# background and waited for: bash runs a trap only between two commands, and a stop must take the container now.)
judged() {
  local words="$1"
  shift
  ran=$((ran + 1))
  CONTAINER="hive-private-proof-$$-$ran"
  # shellcheck disable=SC2016,SC2154  # (the container's own words; clone, tree, memory and checker are main's)
  git -C "$clone" -c core.autocrlf=false -c core.eol=lf archive "$tree" < /dev/null | MSYS_NO_PATHCONV=1 docker run --pull=never --rm -i --init --name "$CONTAINER" \
    --label hive.role=private-proof --network none --read-only --tmpfs /tmp:rw,exec,size=2g --cap-drop ALL --security-opt no-new-privileges \
    --user 65534:65534 --pids-limit 512 --cpus 2 --memory "${memory}m" --memory-swap "${memory}m" -e HOME=/tmp "$@" \
    -w /tmp "$checker" sh -c 'tree=$(mktemp -d) && cd "$tree" && tar -x || exit 2; [ -n "$1" ] || exit 2; exec sh -c "$1"' sh "$words" \
    > "$SAID" 2>&1 &
  CLIENT=$!
  wait "$CLIENT"
  code=$?
  CONTAINER="" CLIENT=""
}
# The gate's words in its container, as tools/judge/proof.py asks it (gate, gate_program): the statements compiled, then the
# witnesses where there are any, then the gate's program with a line for each statement of the manifest. 0: none is WRONG;
# 1: one is, or something does not compile; 2: the gate did not say one line for each.
gate_words() {
  cat <<'SH'
manifest=bee/proof/project.json work=$(mktemp -d) || exit 2
names=$(tr -d '\n\r\t ' < "$manifest" | grep -Eo '"statements":\["[a-z][a-z0-9_]{0,63}"(,"[a-z][a-z0-9_]{0,63}")*\]' | cut -d: -f2 | tr -d '[]"' | tr ',' ' ')
[ -n "$names" ] && [ -f bee/proof/Statements.lean ] || { echo "no list of statements in $manifest that the judge would read, or no bee/proof/Statements.lean"; exit 1; }
count=$(echo "$names" | wc -w)
[ "$count" -le 256 ] && [ -z "$(echo "$names" | tr ' ' '\n' | sort | uniq -d)" ] || { echo "$manifest lists a statement twice, or more than 256: the judge refuses it"; exit 1; }
seconds=$(sed -n 's/.*"seconds" *: *\([0-9]\{1,4\}\).*/\1/p' "$manifest" | head -n 1)
cp bee/proof/Statements.lean "$work" || exit 2
[ ! -f bee/proof/Witnesses.lean ] || cp bee/proof/Witnesses.lean "$work" || exit 2
cd "$work" && printf 'import Lean\n' > Gate.lean || exit 2
export LEAN_PATH="$work"
for module in Statements Witnesses; do
  [ -f "$module.lean" ] || continue
  timeout "${seconds:-600}" lean -o "$module.olean" "$module.lean" > log 2>&1
  ended=$?
  [ "$ended" = 0 ] || { tail -n 7 log; echo "bee/proof/$module.lean does not compile (exit $ended)"; [ "$ended" -lt 124 ] || exit 2; exit 1; }
  echo "import $module" >> Gate.lean
done
printf %s "$GATE" | base64 -d >> Gate.lean || exit 2
echo >> Gate.lean
for name in $names; do
  printf '#eval beeGate "%s" `Statements.\302\253%s\302\273 `Witnesses.\302\253%s\302\273\n' "$name" "$name" "$name" >> Gate.lean
done
timeout "${seconds:-600}" lean Gate.lean > said 2> log || { tail -n 7 log; echo "the gate's program failed"; exit 2; }
for name in $names; do
  grep -Eq "^BEE-GATE $name (OK|NOTE|WRONG) " said || { echo "the gate said nothing of $name"; exit 2; }
done
grep '^BEE-GATE [a-z0-9_]* NOTE ' said
grep '^BEE-GATE [a-z0-9_]* WRONG ' said
ended=$?
echo "$count statement(s): $(grep -c '^BEE-GATE [a-z0-9_]* OK ' said) OK, $(grep -c '^BEE-GATE [a-z0-9_]* NOTE ' said) NOTE, $(grep -c '^BEE-GATE [a-z0-9_]* WRONG ' said) WRONG"
[ "$ended" = 1 ] || exit 1
SH
}
cannot() { printf 'CANNOT: %s\n' "$1"; exit 2; }
said() { tail -n "${1:-8}" "$SAID" | tr -d '\000-\010\013-\037\177' | cut -c1-400 | sed 's/^/  | /'; }
clean() {
  # (its client first: one stopped as it asked for the container could still make it once it was looked for)
  [ -z "$CLIENT" ] || { kill "$CLIENT"; wait "$CLIENT"; } 2> /dev/null
  [ -z "$CONTAINER" ] || docker rm -f "$CONTAINER" > /dev/null 2>&1
  rm -f "$LIST" "$SAID"
}
CONTAINER="" CLIENT="" LIST="" SAID="" ran=0
trap clean EXIT
trap 'exit 2' HUP INT TERM
main "$@"
exit $?
