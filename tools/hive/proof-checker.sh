#!/usr/bin/env bash
# The check of one proof file, for a session that runs the hive's tool itself (docs/cloud.md, section 6), where the local
# bee's launcher is not: the hive's own check (tools/hive/proof_check.sh) with the proof judge's own programs, in a
# container with no network, without building the judge's image.
#
#   bash ~/.hive/protocol/tools/hive/proof-checker.sh prepare <owner/project> [--start-docker]
#   bash ~/.hive/protocol/tools/hive/proof-checker.sh check <owner/project> <statement>     (at the root of the clone)
#
# prepare takes the judge's files (tools/judge/proof) and the check at the commit of the hive the project's run uses,
# which must be one of the hive's main (GitHub serves by its id a commit of any fork, whose checker could say « passes »
# of anything); from that Dockerfile, its base, Lean's archive, held to the SHA-256 it names before anything of it is
# unpacked, and the one step that builds the judge's two programs, run with no network. Lean is shown to each container
# as a folder: an image of its own took a cloud session about three minutes, most of it Docker writing Lean's folder out
# and in again (three sessions, 1 January 2027). Kept under ~/.hive/proof-checker/<commit>, whole or not at all.
# --start-docker: where no Docker answers and this is root, dockerd is started (a cloud session's own machine alone).
#
# prepare ends with « proof-checker: ready: … » and 0, or « proof-checker: CANNOT: … » and 2, and then nothing is ready for
# that project any more. check names the commit it goes by, says what the hive's check says and ends with its code (its
# head lists them: 0 passes, 1 refused), or CANNOT and 2: no Docker answers, or the project's run uses another commit
# since (where GitHub cannot be asked that, what was prepared is used).
#
# Needs Linux, bash 4, git, curl, tar, sha256sum, zstd (or a node that unpacks it) and Docker.
{ builtin set +x +v +a; } 2>/dev/null
unset BASH_ENV ENV CDPATH
set -u -o pipefail
export LC_ALL=C GIT_TERMINAL_PROMPT=0
umask 022

MADE="" KEPT="$HOME/.hive/proof-checker"
cannot() { printf 'proof-checker: CANNOT: %s\n' "$1"; exit 2; }
# (What is shown of a log is another program's text: its last lines, printable, each marked.)
shown() { tail -n 8 "$1" 2>/dev/null | tr -cd '\n -~' | cut -c1-300 | sed 's/^/| /'; }
# (hive.py's hive_address, in bash: every script that names the hive reads tools/hive/address beside it with these lines;
# tools/hive/test_hive.py, TestACopyOfTheHive, holds each copy to the others and to hive.py's)
# BEGIN address
hive_address() {  # hive_address FILE: the hive's own repository, owner/name, read from FILE (tools/hive/address): one
  # line, its end (LF, or CR LF) taken off; nothing printed and status 1 for anything else (bash alone: no program run)
  local LC_ALL=C text_=""
  [ -f "$1" ] && [ -r "$1" ] || return 1
  # (read whole, to its end: a read that stops before it, on a NUL or past 256 bytes, is a file of another shape)
  ! IFS= read -r -d '' -n 257 text_ < "$1" || return 1
  text_="${text_%$'\n'}" && text_="${text_%$'\r'}"
  [ "${#text_}" -le 256 ] && [[ $text_ =~ ^[A-Za-z0-9]([A-Za-z0-9-]{0,37}[A-Za-z0-9])?/[A-Za-z0-9._-]{1,100}$ ]] && ! [[ ${text_#*/} =~ ^\.+$ ]] \
    || return 1
  printf '%s\n' "$text_"
}
# END address

one() {  # <pattern, with one group>: the group's text, where one line of the judge's Dockerfile, and no other, holds it
  local line found=()
  while IFS= read -r line; do [[ $line =~ $1 ]] && found+=("${BASH_REMATCH[1]}"); done < "$MADE/tools/judge/proof/Dockerfile"
  [ "${#found[@]}" -eq 1 ] && printf '%s' "${found[0]}"
}
building() {  # the step of the judge's Dockerfile that builds its two programs, as one line, its RUN taken off
  local line text="" going=""
  while IFS= read -r line; do
    if [ -z "$going" ]; then
      case "$line" in "RUN cd /opt/bee/checker "*) going=1 line="${line#RUN }" ;; *) continue ;; esac
    fi
    case "$line" in *\\) text="$text${line%\\}" ;; *) printf '%s' "$text$line"; return 0 ;; esac
  done < "$MADE/tools/judge/proof/Dockerfile"
  return 1
}
shape() {  # the instructions of the judge's Dockerfile, in their order, each by its first word
  local line going="" words=()
  while IFS= read -r line; do
    [ -n "$going" ] || [[ ! $line =~ ^[[:space:]]*([A-Za-z]+) ]] || words+=("${BASH_REMATCH[1]}")
    case "$line" in "" | \#*) ;; *\\) going=1 ;; *) going="" ;; esac
  done < "$MADE/tools/judge/proof/Dockerfile"
  printf '%s' "${words[*]}"
}
# (What an image of these holds and the mounts below do not: curl, zstd and a link, which the check uses none of. One
# instruction more, and an image would hold something this does not know of.)
SHAPE="FROM RUN RUN ENV COPY COPY RUN RUN USER WORKDIR"
twice() { "$@" || { sleep 5; "$@"; }; }  # (a mirror or GitHub that fails for a moment)
unpacks() { node -e 'process.exit(typeof require("zlib").createZstdDecompress === "function" ? 0 : 1)' > /dev/null 2>&1; }
unpacked() {  # <archive>: what zstd packed, on the standard output
  if command -v zstd > /dev/null; then zstd -dcq "$1"
  else node -e 'const z = require("zlib"), f = require("fs"); require("stream").pipeline(f.createReadStream(process.argv[1]), z.createZstdDecompress(), process.stdout, (e) => { if (e) process.exit(1) })' "$1"; fi
}
docker_up() {  # <yes, where this may start it>
  docker info > /dev/null 2>&1 && return 0
  [ "$1" = yes ] || cannot "no Docker answers (a cloud session's own is started by --start-docker; on a person's machine it is theirs to start)"
  [ "$(id -u)" = 0 ] && command -v dockerd > /dev/null || cannot "no Docker answers, and this account cannot start it"
  setsid dockerd > "$KEPT/dockerd.log" 2>&1 < /dev/null &
  local try
  for try in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20 21 22 23 24 25 26 27 28 29 30; do
    sleep 1
    docker info > /dev/null 2>&1 && return 0
  done
  shown "$KEPT/dockerd.log"
  cannot "Docker was started and does not answer after $try seconds"
}
# (What was being made, when a prepare stops: this script's own folder alone, by its whole name.)
unmade() { case "$MADE" in "$KEPT"/.made.??????) rm -rf -- "$MADE" ;; esac; }

pinned() {  # <owner/project>: PIN, the commit of the hive its run uses, as its workflow on GitHub names it: one, and the
  # hive's own; else 1, or 2 where GitHub could not be asked, and WHY. HIVE_REPOSITORY is the hive's name.
  local caller named pin pins=""
  PIN="" WHY="the project's .github/workflows/hive.yml could not be read from GitHub"
  caller="$(curl -fsS --proto '=https' --retry 2 --max-time 20 "https://raw.githubusercontent.com/$1/HEAD/.github/workflows/hive.yml" 2> /dev/null | head -c 65536 | tr -d '\r')" || return 2
  while read -r named pin; do
    [ "${named,,}" != "${HIVE_REPOSITORY,,}" ] || [[ " $pins " == *" $pin "* ]] || pins="$pins${pins:+ }$pin"
  done < <(printf '%s\n' "$caller" \
    | sed -n -E "s|^[[:space:]]*uses:[[:space:]]*[\"']?([A-Za-z0-9-]+/[A-Za-z0-9._-]+)/\.github/workflows/run\.yml@([0-9a-f]{40})[\"']?[[:space:]]*(#.*)?\$|\1 \2|p")
  WHY="the project's workflow names no one commit of $HIVE_REPOSITORY (uses: $HIVE_REPOSITORY/.github/workflows/run.yml@<commit>)"
  [[ $pins =~ ^[0-9a-f]{40}$ ]] && PIN="$pins"
}

prepare() {  # <owner/project> <yes, where Docker may be started>
  local program pin base address digest steps pull
  for program in git curl tar sha256sum docker; do command -v "$program" > /dev/null || cannot "$program is not on this machine"; done
  command -v zstd > /dev/null || unpacks || cannot "neither zstd nor a node that unpacks its archives is on this machine"
  # (What an earlier prepare made ready is ready no more until this one ends well: a check never goes by a commit left.)
  mkdir -p "$KEPT" && rm -f -- "$KEPT/${1/\//__}.pin" || cannot "no room under $KEPT"
  pinned "$1" || cannot "$WHY"
  pin="$PIN"
  docker_up "$2"
  # (What a prepare killed outright left half made, an hour ago at least: none takes so long.)
  find "$KEPT" -maxdepth 1 -type d -name '.made.??????' -mmin +60 -exec rm -rf -- {} + 2> /dev/null
  if [ -f "$KEPT/$pin/base" ]; then
    docker image inspect "$(< "$KEPT/$pin/base")" > /dev/null 2>&1 || twice docker pull --quiet "$(< "$KEPT/$pin/base")" > /dev/null 2>&1 \
      || cannot "the judge's base image could not be fetched"
  else
    MADE="$(mktemp -d "$KEPT/.made.XXXXXX")" || cannot "no room under $KEPT"
    trap unmade EXIT
    trap 'exit 130' INT TERM HUP
    twice git clone --quiet --bare --single-branch --branch main "https://github.com/$HIVE_REPOSITORY" "$MADE/hive" > "$MADE/log" 2>&1 \
      || { shown "$MADE/log"; cannot "the hive could not be fetched"; }
    git -C "$MADE/hive" merge-base --is-ancestor "$pin" refs/heads/main 2> /dev/null \
      || cannot "the commit this project's run uses ($pin) is not one of the hive's main: nothing of it is used"
    git -C "$MADE/hive" -c core.autocrlf=false archive "$pin" tools/judge/proof tools/hive/proof_check.sh 2> /dev/null | tar -x -C "$MADE" 2> /dev/null \
      || cannot "the hive at $pin holds no proof judge, or no check of a proof file"
    base="$(one '^FROM ([a-z0-9][a-z0-9./:_-]*@sha256:[0-9a-f]{64})$')" \
      && address="$(one '(https://github\.com/leanprover/lean4/releases/download/[A-Za-z0-9._/-]+\.tar\.zst)')" \
      && digest="$(one 'echo "([0-9a-f]{64})  /tmp/lean\.tar\.zst" \| sha256sum -c -')" && steps="$(building)" && [ "$(shape)" = "$SHAPE" ] \
      || cannot "the judge's Dockerfile at $pin is not of the shape this script reads: take the hive afresh, or use the way through Docker (docs/local.md)"
    twice docker pull --quiet "$base" > "$MADE/pull.log" 2>&1 &
    pull=$!
    # (A slow line has its time, half an hour; one gone quiet for a minute is asked again, in the first ten minutes.)
    curl -fsSL --proto '=https' --retry 3 --retry-max-time 600 --speed-limit 50000 --speed-time 60 --max-time 1800 -o "$MADE/lean.tar.zst" "$address" 2> "$MADE/log" \
      || { shown "$MADE/log"; cannot "Lean's archive could not be fetched ($address)"; }
    [ "$(sha256sum < "$MADE/lean.tar.zst")" = "$digest  -" ] || cannot "Lean's archive has another digest than the one the judge names: nothing of it was unpacked"
    mkdir -p "$MADE/lean" "$MADE/bee" && unpacked "$MADE/lean.tar.zst" | tar -x --no-same-owner -C "$MADE/lean" --strip-components=1 2> /dev/null \
      || cannot "Lean's archive could not be unpacked"
    cp -R "$MADE/tools/judge/proof/checker" "$MADE/tools/judge/proof/allowed-kinds.txt" "$MADE/bee/" \
      && cp "$MADE/tools/hive/proof_check.sh" "$MADE/proof-check.sh" && chmod -R a+rX "$MADE" || cannot "no room under $KEPT"
    wait "$pull" || { shown "$MADE/pull.log"; cannot "the judge's base image could not be fetched"; }
    docker run --pull=never --rm --network none --cap-drop ALL --security-opt no-new-privileges --user "$(id -u):$(id -g)" \
      --tmpfs /tmp:rw,exec,size=1g -e HOME=/tmp -v "$MADE/lean:/opt/lean:ro" -v "$MADE/bee:/opt/bee" "$base" \
      sh -c 'PATH=/opt/lean/bin:$PATH && export PATH && '"$steps" > "$MADE/log" 2>&1 \
      && [ -f "$MADE/bee/bin/bee_compile" ] && [ -f "$MADE/bee/bin/bee_verify" ] \
      || { shown "$MADE/log"; cannot "the judge's two programs could not be built"; }
    printf '%s\n' "$base" > "$MADE/base"
    rm -rf -- "${MADE:?}/hive" "${MADE:?}/tools" "${MADE:?}/lean.tar.zst"
    chmod -R a+rX "$MADE"
    # (Whole or not at all; another prepare that ended first made the same thing.)
    mv -T "$MADE" "$KEPT/$pin" 2> /dev/null || [ -f "$KEPT/$pin/base" ] || cannot "no room under $KEPT"
  fi
  printf '%s\n' "$pin" > "$KEPT/${1/\//__}.pin" || cannot "no room under $KEPT"
  printf 'proof-checker: ready: Lean and the judge'"'"'s programs of the hive at %s (%s seconds)\n' "$pin" "$SECONDS"
}

check() {  # <owner/project> <statement>
  local pin="" held memory seconds code
  [[ $2 =~ ^[a-z][a-z0-9_]{0,63}$ ]] || cannot "a statement's name is its file's, without .lean: small letters, digits and _, a letter first"
  [ -f bee/proof/project.json ] && [ -f "Proofs/$2.lean" ] || cannot "no bee/proof/project.json or no Proofs/$2.lean here: run it at the root of the clone"
  { read -r pin < "$KEPT/${1/\//__}.pin"; } 2> /dev/null
  held="$KEPT/$pin"
  [[ $pin =~ ^[0-9a-f]{40}$ ]] && [ -f "$held/base" ] || cannot "nothing is prepared for $1 on this machine: prepare it first (proof-checker.sh prepare $1; with --start-docker in a cloud session)"
  pinned "$1" || [ "$?" = 2 ] || cannot "$WHY"
  [ -z "$PIN" ] || [ "$PIN" = "$pin" ] \
    || cannot "the project's run uses the hive at $PIN now, and this machine is prepared for $pin: prepare it again (proof-checker.sh prepare $1; with --start-docker in a cloud session), then check"
  # (Docker's client ends with 1 where no Docker answers, as the check where it refuses.)
  docker info > /dev/null 2>&1 || cannot "no Docker answers any more: prepare it again (proof-checker.sh prepare $1; with --start-docker in a cloud session), then check"
  printf 'proof-checker: the check and the programs of the hive at %s\n' "$pin"
  # (The judge's bound of a step, 8 GiB at most and 4 where the project says none, and one more for what the check writes in its memory.)
  memory="$(sed -n 's/.*"memory_mb" *: *\([0-9]\{1,5\}\).*/\1/p' bee/proof/project.json | head -n 1)"
  memory=$((10#${memory:-4096}))
  [ "$memory" -le 8192 ] || memory=8192
  # (Each of its five programs has the judge's time for a step: past them all nothing of it runs on, and timeout, the
  # container's first process, takes the stop a client that is stopped sends, which a shell there would not.)
  seconds="$(sed -n 's/.*"seconds" *: *\([0-9]\{1,3\}\).*/\1/p' bee/proof/project.json | head -n 1)"
  seconds=$((10#${seconds:-600} * 5 + 60))
  docker run --pull=never --rm --network none --read-only --cap-drop ALL --security-opt no-new-privileges --user 65534:65534 \
    --memory "$((memory + 1024))m" --tmpfs /tmp:rw,exec,size=1g -e HOME=/tmp \
    -v "$held/lean:/opt/lean:ro" -v "$held/bee:/opt/bee:ro" -v "$held/proof-check.sh:/hive/proof-check.sh:ro" -v "$PWD:/work:ro" -w /work \
    "$(< "$held/base")" sh -c 'PATH=/opt/lean/bin:$PATH && export PATH && exec timeout -k 10 "$2" sh /hive/proof-check.sh "$1"' proof-check "$2" "$seconds" 2>&1 \
    | tail -c 16000
  code="${PIPESTATUS[0]}"
  [ "$code" -lt 124 ] || cannot "the check did not run to its end (Docker's code $code): that says nothing of the proof"
  return "$code"
}

# (A project's name as GitHub writes one; « . » and « .. » would be folders.)
[[ "${2:-}" =~ ^[A-Za-z0-9]([A-Za-z0-9-]{0,37}[A-Za-z0-9])?/[A-Za-z0-9._-]{1,100}$ ]] && ! [[ "${2#*/}" =~ ^\.+$ ]] || set -- usage
[ "$(uname -s)" = Linux ] || cannot "this is for a session on Linux: elsewhere the launcher (docs/local.md) holds the proof checker"
HIVE_REPOSITORY="$(hive_address "$(dirname "${BASH_SOURCE[0]}")/address")" || cannot "the hive's address (tools/hive/address) could not be read"
case "$1 $#" in
  "prepare 2") prepare "$2" no ;;
  "prepare 3") [ "$3" = --start-docker ] || cannot "prepare takes the project, then --start-docker or nothing"; prepare "$2" yes ;;
  "check 3") check "$2" "$3" ;;
  *) cannot "usage: proof-checker.sh prepare <owner/project> [--start-docker], or: proof-checker.sh check <owner/project> <statement>" ;;
esac
