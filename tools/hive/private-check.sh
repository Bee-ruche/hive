#!/usr/bin/env bash
# A project's private check (docs/controller.md, "The private check, run by the tick"), as one self-contained file:
#
#   <this file> <commit> <published> <word file>
#
# The controller's tick runs it on the newest accepted commit of the project's hive branch, the published branch's tip
# beside it, and reads its word file and its exit code alone: PASS ok and 0, FAIL unit-differs and 1, CANNOT <reason>
# and 2 (the reason one of the tick's closed list, CHECK_CANNOTS in controller-tick.sh). It checks the work the range
# brings (published...commit) with cases or data the bees never saw, in the project's own sandbox: the unit's code in a
# container with no network, no token, no capability, an unprivileged user, its tree read-only, and nowhere near the
# expected answers, the held-out data or the comparison, which a trusted container of the published tree holds.
#
# The bootstrap copies this skeleton (tools/hive/private-check.sh of the hive's advised commit) to
# ~/.hive/controller/<owner>__<name>.check and fills the part between the two FILLED lines for the project's kind of
# judge (docs/controller.md gives the recipe of each kind). That part runs on the person's machine: the person reads it
# whole and types their yes to it, at their terminal, when they name it in the config (controller.sh set … private_check=…,
# which shows it). The digest covers the file: a change is the person's (controller.sh set, then the schedule's entry).
# The part below the second FILLED line is the hive's, the same for every project; the bootstrap does not change it.
#
# Its self-test, which the person runs once by hand (docs/controller.md, "The private check, run by the tick"):
#   <this file> --self-test <an accepted commit> <published>
# runs the check on that commit (PASS ok expected), then on a copy one digit wrong of a unit's file it changes, made as a
# local commit of the check's own clone, never pushed and with no address rewritten (FAIL unit-differs expected).
#
# What it does, in order: the arguments held to their shapes, the paths to hold never hive/... or .github (./hive
# too), before any network; its own bare clone of the project
# (~/.hive/controller/<owner>__<name>.check-clone, fetched from GitHub, git given no settings but its own); the range
# not empty; the sandbox's files and the other paths the check reads the same at the commit as on the published branch
# (else CANNOT: a commit that changes them is the person's to read); every path the range changes either a unit's
# (unit_of) or one IGNORED names, else CANNOT; the held-out file, if any, copied and held to the digest written below;
# the sandbox's image built from the published branch's files alone, once per version of them (the one step with
# network: the architect's own Dockerfile, never a volunteer's); for each unit, Docker probed before and after, and
# check_unit run; every container labelled and named, started with --init and bounds, killed on TERM and past
# UNIT_SECONDS; the unit's /out a volume in Docker's memory, bounded where it writes, copied out once it has run; the project's output kept in a bounded log beside the clone, never on this command's output.
{ builtin set +x +v +a +e +u +o pipefail; builtin unset BASH_ENV ENV CDPATH; } 2>/dev/null
for imported in $(builtin compgen -A function); do builtin unset -f "$imported"; done
for variable in $(builtin compgen -e); do case "$variable" in GIT_*) builtin unset "$variable" ;; esac; done

# ---------------------------------------------------------------- FILLED by the bootstrap (the project's own part)
PROJECT=""                 # owner/name, as GitHub writes it
SANDBOX_DIR=""             # the folder of the sandbox's Dockerfile, in the project (bee/sandbox)
SAME_PATHS=""              # the paths that must be the same at the commit as on the published branch, spaces between
                           # them (none holds one): the files the check's containers run or read (the reference, the
                           # judge's files: bee/judge, bee/check.sh), never hive/... or .github (CANNOT same-paths)
IGNORED=""                 # the changed paths no unit owns that the check may leave, named one by one, spaces between
                           # (hive/tasks.jsonl hive/backlog.jsonl): never a pattern that would hide the person's files
HELD_OUT=""                # optional: the whole path of the held-out data on this machine (a file), never in the project
HELD_OUT_SHA256=""         # its SHA-256, written when the bootstrap made it: the check refuses other bytes
MEMORY="2g" CPUS="2" PIDS="512" UNIT_SECONDS="1200"   # each container's bounds, and the most one container call may take
unit_of() {                # unit_of PATH: the unit a changed path belongs to, on one line, or nothing
  echo "-not-filled-"      # (not filled: CANNOT not-filled)
}
check_unit() {             # check_unit UNIT: 0 holds, 1 does not, 2 could not be checked. The unit's code runs only in
  return 2                 # « sandbox »; the cases, the expected answers, the held-out file and the comparison only in
}                          # « sandbox_trusted », whose word « verdict » reads; « fresh » empties the exchange between
                           # builds; seeds from « seed »; never a sandbox call in a $(…) or a pipe; variables « local »
# ---------------------------------------------------------------- FILLED (end); the hive's part below

word() {  # word WORD REASON: the check's word, to its word file (the tick reads nothing else), and its exit code
  printf '%s %s\n' "$1" "$2" > "$WORD_FILE" 2>/dev/null
  case "$1" in PASS) return 0 ;; FAIL) return 1 ;; *) return 2 ;; esac
}

main() {
  set -u -o pipefail
  export LC_ALL=C
  # (Git Bash: the docker Docker Desktop puts on PATH is a script that starts five programs more before the docker.exe beside it)
  case "${OSTYPE:-}" in msys* | cygwin*) ! builtin hash docker docker.exe 2> /dev/null || [ "${BASH_CMDS[docker]}.exe" != "${BASH_CMDS[docker.exe]}" ] || builtin hash -p "${BASH_CMDS[docker.exe]}" docker ;; esac
  umask 077
  local commit="${1:-}" published="${2:-}" lower base clone image code unit path owned pattern units="" failed="" same before
  local -a ignored=() kept=()
  WORD_FILE="${3:-}"
  [ -n "$WORD_FILE" ] && [ ! -L "$WORD_FILE" ] || return 2
  [ $# -eq 3 ] && [[ "$commit" =~ ^[0-9a-f]{40}$ && "$published" =~ ^[0-9a-f]{40}$ ]] || { word CANNOT arguments; return; }
  [[ "$PROJECT" =~ ^[A-Za-z0-9]([A-Za-z0-9-]{0,37}[A-Za-z0-9])?/[A-Za-z0-9._-]{1,100}$ ]] && [ -n "$SANDBOX_DIR" ] \
    || { word CANNOT not-filled; return; }
  [[ "$SANDBOX_DIR${SAME_PATHS:+ $SAME_PATHS}" =~ ^[^[:space:]]+(\ [^[:space:]]+)*$ ]] || { word CANNOT same-paths; return; }   # (no other path to hold: the sandbox alone)
  read -r -a kept <<< "$SANDBOX_DIR $SAME_PATHS"   # (words, never globbed here)
  for same in "${kept[@]}"; do
    # (never the settings, the orders or the workflows: the person's own pull requests change them on the published branch,
    # and every commit accepted before such a merge would differ there for good; refused before any network, a ./ ahead
    # of the name read as git reads it)
    while [[ "$same" == ./* ]]; do same="${same#./}"; done
    case "$same" in hive|hive/*|.github|.github/*) word CANNOT same-paths; return ;; esac
  done
  [[ "$MEMORY" =~ ^[0-9]{1,6}[kmg]$ && "$CPUS" =~ ^[0-9]{1,3}(\.[0-9]{1,2})?$ && "$PIDS" =~ ^[0-9]{1,6}$ && "$UNIT_SECONDS" =~ ^[0-9]{1,5}$ ]] \
    || { word CANNOT bounds; return; }
  command -v docker > /dev/null 2>&1 && command -v git > /dev/null 2>&1 || { word CANNOT no-docker-or-git; return; }
  [ -z "${DOCKER_CONTEXT:-}" ] || { word CANNOT docker-context; return; }
  case "${DOCKER_HOST:-}" in ""|unix://*|npipe://*) ;; *) word CANNOT docker-host; return ;; esac
  [ -n "${HOME:-}" ] && [ -d "$HOME/.hive/controller" ] && [ ! -L "$HOME/.hive" ] && [ ! -L "$HOME/.hive/controller" ] \
    || { word CANNOT no-controller-folder; return; }
  lower="$(printf '%s' "$PROJECT" | tr '[:upper:]' '[:lower:]')"
  base="$HOME/.hive/controller/${lower/\//__}"
  clone="$base.check-clone" LOG="$base.check-log" RUN_ID="hive-check-$$-$(date +%s)" LABEL="hive-check-of=${lower/\//__}"
  [ ! -L "$LOG" ] || rm -f "$LOG"
  : > "$LOG" || { word CANNOT no-log; return; }
  trap 'stop_all quick; exit 2' TERM INT HUP
  trap 'stop_all' EXIT
  # What an earlier check, killed past the tick's time, may have left (the tick runs one check of a project at a time).
  stop_containers "label=$LABEL"
  stop_volumes "label=$LABEL"
  # (quietly: what its containers' user left there, this account may not remove; the image, once known, removes it below)
  for path in "$base".check-work.*; do [ ! -d "$path" ] || [ -L "$path" ] || { chmod -R u+rwX "$path" 2>/dev/null; rm -rf "$path" 2>/dev/null; }; done
  WORK="$(mktemp -d "$base.check-work.XXXXXX")" && chmod 700 "$WORK" || { word CANNOT no-work-folder; return; }
  cd "$WORK" || { word CANNOT no-work-folder; return; }   # (never the tick's folder)

  # Its own bare clone, fetched from GitHub alone: git given no system settings, no hook and no monitor of a work tree;
  # the person's own (global) settings are read as their git reads them (an address they rewrite, a proxy); no checkout.
  [ ! -L "$clone" ] || { word CANNOT clone; return; }
  if [ ! -d "$clone" ] || [ -z "$(ls -A "$clone" 2>/dev/null)" ]; then
    git init --quiet --bare "$clone" >> "$LOG" 2>&1 || { word CANNOT clone; return; }
  fi
  bare() { GIT_CONFIG_NOSYSTEM=1 git -c core.hooksPath=/dev/null -c core.fsmonitor=false --git-dir="$clone" "$@"; }
  [ "$(bare rev-parse --is-bare-repository 2>/dev/null)" = true ] || { word CANNOT clone; return; }
  bounded 600 bare fetch --quiet --no-tags "https://github.com/$PROJECT" "$commit" "$published" >> "$LOG" 2>&1 \
    || bounded 600 bare fetch --quiet --no-tags "https://github.com/$PROJECT" "+refs/heads/*:refs/heads/*" >> "$LOG" 2>&1
  bare cat-file -e "$commit^{commit}" 2>/dev/null && bare cat-file -e "$published^{commit}" 2>/dev/null \
    || { word CANNOT commit-not-fetched; return; }
  bare merge-base "$published" "$commit" > /dev/null 2>&1 || { word CANNOT no-common-history; return; }

  # The changed paths, as git stores their names (no quoting); the paths held first, then each path a unit's or ignored.
  bare -c core.quotePath=false diff --no-renames --name-only -z "$published...$commit" > "$WORK/changed" || { word CANNOT diff; return; }
  [ -s "$WORK/changed" ] || { word CANNOT empty-range; return; }
  read -r -a ignored <<< "$IGNORED"   # (words, never globbed here; the paths held, read above)
  for same in "${kept[@]}"; do
    bare cat-file -e "$published:$same" 2>/dev/null || { word CANNOT same-path-absent; return; }
  done
  bare diff --quiet "$published" "$commit" -- "${kept[@]}" 2>/dev/null || { word CANNOT sandbox-changed; return; }
  while IFS= read -r -d '' path; do
    owned="$(unit_of "$path" < /dev/null)" || owned=""   # (a unit_of whose last command fails names no unit; its input none, never the paths left to read)
    [ "$owned" != "-not-filled-" ] || { word CANNOT not-filled; return; }
    if [ -z "$owned" ]; then
      for pattern in ${ignored[@]+"${ignored[@]}"}; do [ "$path" = "$pattern" ] && { owned="-"; break; }; done
      [ -n "$owned" ] || { word CANNOT unmapped-path; return; }
      continue
    fi
    [[ "$owned" =~ ^[A-Za-z0-9_][A-Za-z0-9_.-]{0,99}$ && "$owned" != *..* ]] || { word CANNOT unit-name; return; }
    [[ $'\n'"$units" == *$'\n'"$owned"$'\n'* ]] || units+="$owned"$'\n'
  done < "$WORK/changed"
  [ -n "$units" ] || { word CANNOT no-unit; return; }

  if [ -n "$HELD_OUT" ]; then  # (a copy of this check's, held to the digest: what is mounted is what was hashed)
    [ -f "$HELD_OUT" ] && [ ! -L "$HELD_OUT" ] && cp "$HELD_OUT" "$WORK/held-out" || { word CANNOT held-out-missing; return; }
    [ "$(sha256_of < "$WORK/held-out")" = "$HELD_OUT_SHA256" ] || { word CANNOT held-out-changed; return; }
    chmod 444 "$WORK/held-out"
  fi

  # The trees, taken out (no checkout): the commit's for the unit's container, the published tip's for the trusted one.
  TREE="$WORK/tree" PUBLISHED_TREE="$WORK/published" EXCHANGE="$WORK/x"
  mkdir "$TREE" "$PUBLISHED_TREE" "$EXCHANGE" || { word CANNOT no-work-folder; return; }
  bounded 300 bare archive --format=tar "$commit" > "$WORK/commit.tar" && bounded 300 tar -x -f "$WORK/commit.tar" -C "$TREE" 2>> "$LOG" \
    && bounded 300 bare archive --format=tar "$published" > "$WORK/published.tar" && bounded 300 tar -x -f "$WORK/published.tar" -C "$PUBLISHED_TREE" 2>> "$LOG" \
    || { word CANNOT archive; return; }
  rm -f "$WORK/commit.tar" "$WORK/published.tar"
  chmod -R a+rX "$TREE" "$PUBLISHED_TREE" 2>/dev/null
  for path in "$TREE" "$PUBLISHED_TREE" "$EXCHANGE" "$WORK/held-out"; do mountable "$path" || { word CANNOT no-work-folder; return; }; done

  image="hive-check-${lower//[^a-z0-9]/-}:$(bare rev-parse "$published:$SANDBOX_DIR" 2>/dev/null | cut -c1-16)"
  [[ "$image" =~ :[0-9a-f]{16}$ ]] || { word CANNOT no-sandbox; return; }
  if ! docker image inspect "$image" > /dev/null 2>&1; then
    aside 0 docker build --quiet --tag "$image" "$(host_path "$PUBLISHED_TREE/$SANDBOX_DIR")" || { word CANNOT sandbox-build; return; }
  fi
  IMAGE="$image"
  # (an earlier check's work folder the sweep above could not remove: what its containers' user left in its exchange,
  # removed by that user, by the image now known)
  for path in "$base".check-work.*; do
    [ "$path" != "$WORK" ] && [ -d "$path" ] && [ ! -L "$path" ] || continue
    clear_exchange "$path/x"; chmod -R u+rwX "$path" 2>/dev/null; rm -rf "$path" 2>/dev/null
  done

  while IFS= read -r unit; do
    [ -n "$unit" ] || continue
    printf '== %s %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$unit" >> "$LOG"
    docker_steady || { word CANNOT docker-unsteady; return; }
    fresh || { word CANNOT unit-unchecked; return; }   # (an exchange that cannot be emptied: no unit run on what it held)
    before="$SANDBOX_COUNT" CALL_FAILED=0 TRUSTED_RUNS=0 VERDICT_SAME=0 OUT_UNREAD=0
    check_unit "$unit" < /dev/null >> "$LOG" 2>&1   # (its input none: never this loop's own, the units left to check)
    code=$?
    docker_steady || { word CANNOT docker-unsteady; return; }
    bound_log
    [ "$SANDBOX_COUNT" -gt "$before" ] || { word CANNOT nothing-run; return; }   # (no container ran: never a pass)
    case "$code" in
      0) [ "$CALL_FAILED" = 0 ] && [ "$TRUSTED_RUNS" -gt 0 ] && [ "$VERDICT_SAME" = 1 ] || { word CANNOT unit-unchecked; return; } ;;   # (a call failed, no comparison, no « same » read: no pass)
      1) [ "$OUT_UNREAD" = 0 ] || { word CANNOT unit-unchecked; return; }   # (a unit's output not read whole: never a FAIL)
         failed="$unit"; break ;;
      *) word CANNOT unit-unchecked; return ;;
    esac
  done <<< "$units"
  if [ -n "$failed" ]; then word FAIL unit-differs; return; fi
  word PASS ok
}

sandbox() {  # sandbox COMMAND…: the unit's code: the commit's tree at /work (read-only), the cases at /in (read-only), /out
  # to write its answers in, and nothing else (no expected answer, no held-out file, no comparison): no network, no
  # capability, user 65534, read-only, labelled and named, --init, bounded. 0, 1, or 2 for anything else.
  VERDICT_SAME=0   # (a « same » counts only when read after the unit's code last ran)
  run_container unit "$@"
}

sandbox_trusted() {  # sandbox_trusted COMMAND…: the published tip's tree at /base (read-only), /in and /keep to write in, the
  # unit's answers at /out (read-only), the held-out file at /held-out (read-only): the cases, the expected answers and the
  # comparison, never the unit's code. Its word goes to /keep/word (same or differs), which « verdict » reads.
  run_container trusted "$@"
}

verdict() {  # verdict: the trusted comparison's own word, /keep/word: same 0, differs 1, anything else (none, another) 2
  local said=""
  [ -f "$EXCHANGE/keep/word" ] && [ ! -L "$EXCHANGE/keep/word" ] && IFS= read -r said < "$EXCHANGE/keep/word"
  case "$said" in same) VERDICT_SAME=1; return 0 ;; differs) VERDICT_SAME=0; return 1 ;; *) VERDICT_SAME=0; return 2 ;; esac
}

safe_out() {  # safe_out: the unit's /out copied to out.safe: directories and plain files alone (no link, no device, no pipe),
  # OUT_FILES_MOST entries (files and folders) and OUT_BYTES_MOST bytes at most; status 1 for anything else
  # (the walk listed whole first: a walk that failed is a CANNOT, never a shorter copy the trusted side reads as differs)
  local entry rel count=0 size=0 one listing="$EXCHANGE/out.list"
  chmod -R u+rwX "$EXCHANGE/out.safe" 2>/dev/null; rm -rf "$EXCHANGE/out.safe" "$listing"; mkdir "$EXCHANGE/out.safe" || return 1
  [ "$OUT_UNREAD" = 0 ] || return 1   # (what the unit wrote, not copied out whole: no trusted call reads a part of it)
  find "$EXCHANGE/out" -mindepth 1 -print0 > "$listing" 2>/dev/null || { rm -f "$listing"; return 1; }
  while IFS= read -r -d '' entry; do
    rel="${entry#"$EXCHANGE/out/"}"
    if [ -L "$entry" ]; then rm -f "$listing"; return 1
    fi
    count=$((count + 1)); [ "$count" -le "$OUT_FILES_MOST" ] || { rm -f "$listing"; return 1; }   # (folders counted too)
    if [ -d "$entry" ]; then mkdir -p "$EXCHANGE/out.safe/$rel" || { rm -f "$listing"; return 1; }
    elif [ -f "$entry" ]; then
      one="$(wc -c < "$entry" | tr -d ' ')"; [[ "$one" =~ ^[0-9]+$ ]] || { rm -f "$listing"; return 1; }
      size=$((size + one)); [ "$size" -le "$OUT_BYTES_MOST" ] || { rm -f "$listing"; return 1; }
      cp "$entry" "$EXCHANGE/out.safe/$rel" || { rm -f "$listing"; return 1; }
    else rm -f "$listing"; return 1; fi
  done < "$listing"
  rm -f "$listing"
  chmod -R a+rX "$EXCHANGE/out.safe" 2>/dev/null
  return 0
}

clear_exchange() {  # clear_exchange FOLDER: an exchange (in, out, keep, out.safe) emptied out of FOLDER, quietly; status 1
  # when any of the three is left. What docker cp wrote there is this account's, made readable first (u+rwX: a folder the
  # unit left with no right to read it, docker cp keeps its mode, cannot be emptied otherwise). On Linux, what the
  # containers' user 65534 made in a folder of its own there (a trusted call's /in and /keep) is not this
  # account's to remove: that user removes it, in a container of its own (the sandbox's image, no network, no right),
  # run only where this account's own removal left something
  local part mounts=()
  chmod -R u+rwX "$1" 2>/dev/null; rm -rf "$1/in" "$1/out" "$1/keep" "$1/out.safe" 2>/dev/null
  [ -e "$1/in" ] || [ -e "$1/out" ] || [ -e "$1/keep" ] || return 0
  [ -n "$IMAGE" ] || return 1
  for part in in out keep; do
    [ ! -d "$1/$part" ] || [ -L "$1/$part" ] || ! mountable "$1/$part" \
      || mounts+=(--mount "type=bind,source=$(host_path "$1/$part"),target=/x/$part")
  done
  [ "${#mounts[@]}" -gt 0 ] || return 1
  bounded 120 docker run --rm --name "$RUN_ID-clear-$((SANDBOX_COUNT + 1))" --label "$LABEL" --log-driver none --network none --cap-drop ALL \
    --security-opt no-new-privileges --user 65534:65534 --read-only "${mounts[@]}" "$IMAGE" \
    sh -c 'chmod -R u+rwX /x 2>/dev/null; for d in /x/*; do rm -rf "$d"/* "$d"/.[!.]* "$d"/..?*; done' < /dev/null >> "$LOG" 2>&1
  chmod -R u+rwX "$1" 2>/dev/null; rm -rf "$1/in" "$1/out" "$1/keep" 2>/dev/null
  [ ! -e "$1/in" ] && [ ! -e "$1/out" ] && [ ! -e "$1/keep" ]
}

fresh() {  # fresh: the exchange emptied (/in, /out, /keep), for a unit or a build of its own; status 1 (and no pass for the
  # unit) when it cannot be
  clear_exchange "$EXCHANGE"
  mkdir "$EXCHANGE/in" "$EXCHANGE/out" "$EXCHANGE/keep" && chmod 777 "$EXCHANGE/in" "$EXCHANGE/out" "$EXCHANGE/keep" \
    || { CALL_FAILED=1; return 1; }
  # (777 for the containers' user 65534, inside a work folder of 700: no other account of the machine reaches them)
}

# The unit's /out: a volume in the daemon's memory, bounded where the unit writes it (OUT_BYTES_MOST and a margin for its
# pages, OUT_FILES_MOST and a margin of entries: a full one leaves more than safe_out takes, so that the unit is CANNOT),
# labelled; held by a container of the check's own, which runs nothing of the unit's, while the unit runs and until what
# it wrote is copied out (a volume in memory is emptied once no container holds it); copied by docker cp to $EXCHANGE/out,
# which safe_out then reads as before, once docker cp's own stream of it is measured and found within OUT_STREAM_MOST: the
# volume's size counts the pages a file fills, and a file with holes fills none of what it claims, which docker cp writes
# whole.
out_volume() {  # out_volume VOLUME HOLDER: the volume made and its holder running; status 1 otherwise
  bounded 60 docker volume create --driver local --opt type=tmpfs --opt device=tmpfs \
    --opt "o=size=$((OUT_BYTES_MOST + OUT_FILES_MOST * 16384 + 1048576)),nr_inodes=$((OUT_FILES_MOST + 16)),uid=65534,gid=65534,mode=0700" \
    --label "$LABEL" "$1" < /dev/null >> "$LOG" 2>&1 || return 1
  MSYS_NO_PATHCONV=1 bounded 60 docker run -d -i --name "$2" --label "$LABEL" --log-driver none --init --pids-limit 8 --memory 64m --cpus 0.1 --network none \
    --cap-drop ALL --security-opt no-new-privileges --user 65534:65534 --read-only --mount "type=volume,source=$1,target=/hold,readonly" \
    "$IMAGE" sh -c 'read -r held || :' < /dev/null >> "$LOG" 2>&1 || return 1
  held_running "$2"
}

held_running() {  # held_running HOLDER: status 0 while the holder runs (its volume held, what is in it kept)
  [ "$(bounded 30 docker inspect -f '{{.State.Running}}' "$1" < /dev/null 2>/dev/null)" = true ]
}

out_copied() {  # out_copied VOLUME HOLDER: what the unit left in its /out copied to $EXCHANGE/out while the holder still holds
  # it; then the holder and the volume removed. Status 1 when it was not read whole (the holder gone, the copy failed) or
  # claims more than the check takes. Its size first, as docker cp streams it, counted as it passes and kept nowhere, the
  # count cut one byte past OUT_STREAM_MOST: nothing of it is written here before that count holds (the holder holds the
  # volume read-only and runs nothing else, and the unit's container is gone: what is counted is what is copied)
  local ended=0 said="" streamed="" stream_ended=""
  if held_running "$2"; then
    # (the count, then how docker cp's stream ended, each on its own line: a stream that ended in error before the count's
    # cut is a count of part of it, never read as its size)
    said="$(MSYS_NO_PATHCONV=1 bounded 300 bash -c 'docker cp "$0" - 2> /dev/null | head -c "$1" | wc -c; ended_=("${PIPESTATUS[@]}"); echo "ended=${ended_[0]}"' \
      "$2:/hold/." "$((OUT_STREAM_MOST + 1))" < /dev/null 2>> "$LOG")"
    streamed="$(printf '%s\n' "$said" | sed -n 1p | tr -d ' \r')"
    stream_ended="$(printf '%s\n' "$said" | tr -d '\r' | sed -n 's/^ended=\([0-9]\{1,3\}\)$/\1/p' | head -n 1)"
    if [[ "$streamed" =~ ^[0-9]{1,15}$ ]] && [ "$streamed" -le "$OUT_STREAM_MOST" ] && [ "$stream_ended" = 0 ]; then
      MSYS_NO_PATHCONV=1 bounded 300 docker cp "$2:/hold/." "$(host_path "$EXCHANGE/out")" < /dev/null >> "$LOG" 2>&1 || ended=1
    elif [[ "$streamed" =~ ^[0-9]{1,15}$ ]] && [ "$streamed" -gt "$OUT_STREAM_MOST" ]; then
      echo "(the unit's /out, as docker cp streams it, holds more than the check takes (${streamed} bytes counted, $OUT_STREAM_MOST at most): nothing of it copied)" >> "$LOG"
      ended=1
    else
      echo "(the unit's /out could not be counted: docker cp's stream ended with ${stream_ended:-no word} after ${streamed:-no} bytes: nothing of it copied)" >> "$LOG"
      ended=1
    fi
  else
    ended=1
  fi
  stop_containers "name=^$2\$"
  docker volume rm -f "$1" < /dev/null > /dev/null 2>&1
  return "$ended"
}

run_container() {
  local kind="$1" name="$RUN_ID-$((SANDBOX_COUNT += 1))" mounts=() code volume=""
  shift
  if [ "$kind" = unit ]; then
    volume="$name-out"
    if ! out_volume "$volume" "$name-hold"; then
      echo "(the unit's /out could not be made, or its holder did not run: no unit run)" >> "$LOG"
      stop_containers "name=^$name-hold\$"; docker volume rm -f "$volume" < /dev/null > /dev/null 2>&1
      CALL_FAILED=1 OUT_UNREAD=1
      return 2
    fi
    mounts=(--mount "type=bind,source=$(host_path "$TREE"),target=/work,readonly"
            --mount "type=bind,source=$(host_path "$EXCHANGE/in"),target=/in,readonly"
            --mount "type=volume,source=$volume,target=/out" -w /work)
  else
    # (what the unit's code wrote, copied out here first: plain files alone, a link or any other kind of file refused,
    # bounded in count and size; the trusted side reads that copy, never what the unit left; its word made afresh)
    rm -f "$EXCHANGE/keep/word"
    VERDICT_SAME=0   # (a « same » counts only when read after the last trusted call: a later comparison voids an earlier one)
    safe_out || { CALL_FAILED=1; return 2; }
    TRUSTED_RUNS=$((TRUSTED_RUNS + 1))
    mounts=(--mount "type=bind,source=$(host_path "$PUBLISHED_TREE"),target=/base,readonly"
            --mount "type=bind,source=$(host_path "$EXCHANGE/in"),target=/in"
            --mount "type=bind,source=$(host_path "$EXCHANGE/keep"),target=/keep"
            --mount "type=bind,source=$(host_path "$EXCHANGE/out.safe"),target=/out,readonly" -w /base)
    [ -z "$HELD_OUT" ] || mounts+=(--mount "type=bind,source=$(host_path "$WORK/held-out"),target=/held-out,readonly")
  fi
  aside "$UNIT_SECONDS" docker run --rm --name "$name" --label "$LABEL" --log-driver none --init --pids-limit "$PIDS" --memory "$MEMORY" \
    --memory-swap "$MEMORY" --cpus "$CPUS" --network none --cap-drop ALL --security-opt no-new-privileges --user 65534:65534 \
    --read-only --tmpfs /tmp:rw,exec,size=1g -e HOME=/tmp "${mounts[@]}" "$IMAGE" "$@"
  code=$?
  bound_log   # (after each call: a unit run case by case adds no more than one call's output to the log at a time)
  stop_containers "name=^$name\$"
  # (what the unit wrote, read whole or not at all: unread, no trusted call takes it, and the unit is CANNOT)
  if [ -n "$volume" ] && ! out_copied "$volume" "$name-hold"; then
    echo "(the unit's /out could not be copied out whole: its holder gone, or docker cp failed)" >> "$LOG"
    OUT_UNREAD=1 code=2
  fi
  [ "$code" = 0 ] || CALL_FAILED=1
  case "$code" in 0|1) return "$code" ;; *) return 2 ;; esac
}

aside() {  # aside SECONDS COMMAND…: the command in the background, its output to the log, waited for second by second
  # (a TERM sent to this check is handled at once: bash runs a trap only between commands), killed past SECONDS (0: no
  # bound of its own); 124 when it was
  local seconds="$1" pid waited=0 q_
  shift
  # (of its output the log keeps the first LOG_MOST bytes, as they come; the rest is read and dropped, so that the command
  # neither waits on a full pipe nor ends on a closed one, and its exit code stays its own. The reader a program of its
  # own, sh, which nothing waits for and which holds none of this check's output)
  MSYS_NO_PATHCONV=1 "$@" < /dev/null > >(exec sh -c 'head -c "$1" >> "$2"; exec cat > /dev/null' kept "$LOG_MOST" "$LOG" > /dev/null 2>&1) 2>&1 &
  pid=$! ASIDE_PID=$!
  while kill -0 "$pid" 2>/dev/null; do
    if [ "$seconds" -gt 0 ] && [ "$waited" -ge "$seconds" ]; then
      stop_containers "label=$LABEL"; kill "$pid" 2>/dev/null; wait "$pid" 2>/dev/null; return 124
    fi
    if [ "$waited" = 0 ]; then for q_ in 0.02 0.03 0.05 0.1 0.1 0.15 0.15 0.2 0.2; do kill -0 "$pid" 2>/dev/null || break; sleep "$q_" & wait $!; done; else sleep 1 & wait $!; fi  # (the first second in nine looks, the soonest first)
    waited=$((waited + 1))
  done
  wait "$pid"
}

bounded() {  # bounded SECONDS COMMAND…: the command, its input and output the caller's, killed past SECONDS (124)
  # with what it started (its own process group)
  local seconds="$1" pid waited=0 q_
  shift
  set -m
  "$@" &
  pid=$! ASIDE_PID=$!
  set +m
  while kill -0 "$pid" 2>/dev/null; do
    [ "$waited" -lt "$seconds" ] || { kill -TERM -- "-$pid" 2>/dev/null || kill "$pid" 2>/dev/null; wait "$pid" 2>/dev/null; return 124; }
    if [ "$waited" = 0 ]; then for q_ in 0.02 0.03 0.05 0.1 0.1 0.15 0.15 0.2 0.2; do kill -0 "$pid" 2>/dev/null || break; sleep "$q_" & wait $!; done; else sleep 1 & wait $!; fi  # (the first second in nine looks, the soonest first)
    waited=$((waited + 1))
  done
  wait "$pid"
}

docker_steady() {  # docker_steady: status 0 when this machine's Docker answers within a minute
  bounded 60 docker info --format '{{.ServerVersion}}' < /dev/null > /dev/null 2>&1
}

bound_log() {  # bound_log: the log kept under LOG_MOST, its newest part kept
  local size
  size="$(wc -c < "$LOG" 2>/dev/null | tr -d ' ')"
  [ -n "$size" ] && [ "$size" -gt "$LOG_MOST" ] || return 0
  tail -c 1048576 "$LOG" > "$LOG.new" && { echo "(the log's older part cut)"; cat "$LOG.new"; } > "$LOG" && rm -f "$LOG.new"
}

stop_containers() {  # stop_containers FILTER: every container of this machine's Docker the filter names, removed at once
  local found
  found="$(docker ps -a -q --filter "$1" 2>/dev/null)" || return 0
  # shellcheck disable=SC2086
  [ -z "$found" ] || docker rm -f $found > /dev/null 2>&1
}

stop_volumes() {  # stop_volumes FILTER: every volume of this machine's Docker the filter names, removed at once (the containers that
  # hold one removed first: a volume in use is not removed)
  local found
  found="$(docker volume ls -q --filter "$1" 2>/dev/null)" || return 0
  # shellcheck disable=SC2086
  [ -z "$found" ] || docker volume rm -f $found > /dev/null 2>&1
}

host_path() {  # a path as docker takes it: C:/... in Git Bash (docker.exe reads no /c/...), the path itself elsewhere
  if command -v cygpath > /dev/null 2>&1; then cygpath -m "$1"; else printf '%s' "$1"; fi
}

mountable() {  # mountable PATH: status 0 when docker's --mount can take the path as it is (no comma, quote or control
  # character, which would end its field or add options of its own); an absent path is no fault
  [ -e "$1" ] || return 0
  [[ "$(host_path "$1")" != *[,\"[:cntrl:]]* ]]
}

seed() {  # a seed of 64 hexadecimal digits, drawn now on this machine: the bees never see it
  od -An -N32 -tx1 /dev/urandom | tr -d ' \n'
}

sha256_of() {
  if command -v sha256sum > /dev/null 2>&1; then sha256sum; else shasum -a 256; fi | cut -c1-64
}

self_test() {  # --self-test <accepted commit> <published>: the check on the accepted commit must say PASS ok; then on copies of
  # it one digit wrong, made here as local commits of the check's own clone (never pushed, no address rewritten), it must
  # say FAIL unit-differs. Up to three copies, each a different digit of a unit's file the range changes, from its end (a
  # digit in a comment changes nothing): the first FAIL unit-differs ends it. Prints what it did; 0 when both held.
  local commit="${1:-}" published="${2:-}" words code said lower clone path mode blob tries=0 offset digit wrong tree scratch record bytes aside every
  [ $# -eq 2 ] && [[ "$commit" =~ ^[0-9a-f]{40}$ && "$published" =~ ^[0-9a-f]{40}$ ]] \
    || { echo "self-test: --self-test <accepted commit> <published commit>, each forty hexadecimal digits"; return 2; }
  lower="$(printf '%s' "$PROJECT" | tr '[:upper:]' '[:lower:]')"
  # (The tick's own folder, clone and containers are the check's: never run beside a tick of this project. The self-test
  # holds the tick's busy mark while it runs, as a tick does (its process id, this machine's name and the bash that runs
  # it), so that a tick that begins meanwhile waits (WAIT busy); let go as it ends. The mark is made whole aside, its owner
  # file in it, and renamed into place: no interruption leaves a mark without its owner. A rename onto a folder that is
  # there moves into it instead: the mark is then another's, and what was moved into it is taken back out. And it is
  # touched each minute while the self-test runs, as a tick's is, so that no tick takes it over (take_busy) where this
  # process cannot be seen: another Windows session, an elevated terminal.)
  SELF_TEST_MARK="$HOME/.hive/controller/${lower/\//__}.busy"  # (global: the trap runs once self_test has returned)
  trap let_go_mark EXIT
  trap 'exit 2' INT TERM
  aside="$SELF_TEST_MARK.new.$$"
  rm -rf "$aside"
  [ ! -L "$SELF_TEST_MARK" ] && [ ! -e "$SELF_TEST_MARK" ] && mkdir "$aside" 2>/dev/null \
    && printf '%s\nwhere=%s %s\n' "$$" "$(uname -n 2>/dev/null)" "$BASH" > "$aside/owner" \
    && mv "$aside" "$SELF_TEST_MARK" 2>/dev/null && [ ! -e "$SELF_TEST_MARK/${aside##*/}" ] && [ ! -L "$SELF_TEST_MARK" ] \
    && [ "$(head -n 1 "$SELF_TEST_MARK/owner" 2>/dev/null)" = "$$" ] \
    || { rm -rf "$aside" "$SELF_TEST_MARK/${aside##*/}"
         echo "self-test: a tick of this project runs now (its busy mark): run the self-test again once it has ended, or with the schedule off"; return 2; }
  every=60  # (the toucher's round, a minute as a tick's; HIVE_TICK_TOUCH_SECONDS, a second to a minute, only makes it shorter)
  ! [[ "${HIVE_TICK_TOUCH_SECONDS:-}" =~ ^[1-9][0-9]?$ ]] || [ "$HIVE_TICK_TOUCH_SECONDS" -gt 60 ] || every="$HIVE_TICK_TOUCH_SECONDS"
  ( set +u; before="$!" rounds=0  # (its pause known by $!, unset before the first: killed, then waited for)
    trap '[ "$!" = "$before" ] || { kill "$!"; wait "$!"; } 2> /dev/null; exit 0' TERM
    exec < /dev/null > /dev/null 2>&1
    while [ "$rounds" -lt "$((SELF_TEST_TOUCH_MINUTES * 60 / every))" ] && kill -0 "$$" 2> /dev/null && [ ! -L "$SELF_TEST_MARK" ] \
        && [ ! -L "$SELF_TEST_MARK/owner" ] && [ "$(head -n 1 "$SELF_TEST_MARK/owner" 2> /dev/null)" = "$$" ]; do
      touch -c "$SELF_TEST_MARK"; rounds=$((rounds + 1))
      sleep "$every" &
      wait "$!"
    done ) &
  SELF_TEST_TOUCHER=$!
  # (its record, beside the config: the check proven, for these very bytes: read once, now, before anything runs)
  record="$HOME/.hive/controller/${lower/\//__}.check-proven"
  bytes="$(sha256_of < "${BASH_SOURCE[0]}")"
  [[ "$bytes" =~ ^[0-9a-f]{64}$ ]] || { echo "self-test: this check's own bytes could not be read"; return 2; }
  scratch="$(mktemp -d)" || { echo "self-test: no scratch folder"; return 2; }
  trap 'rm -rf "$scratch"; let_go_mark' EXIT
  words="$scratch/word"
  rm -f "$words"
  ( main "$commit" "$published" "$words" ) < /dev/null; code=$?
  said="$(head -n 1 "$words" 2>/dev/null)"
  echo "self-test: the accepted commit ${commit:0:12}: $said (code $code)"
  [ "$code" = 0 ] && [ "$said" = "PASS ok" ] || { echo "self-test: FAILED: the accepted commit must give PASS ok"; unproven "$record"; rm -rf "$scratch"; return 1; }
  clone="$HOME/.hive/controller/${lower/\//__}.check-clone"
  own() { GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null git -c core.hooksPath=/dev/null --git-dir="$clone" "$@"; }
  own -c core.quotePath=false diff --no-renames --name-only -z "$published...$commit" > "$scratch/changed" 2>/dev/null \
    || { echo "self-test: the range could not be read"; rm -rf "$scratch"; return 2; }
  while IFS= read -r -d '' path; do
    [ -n "$(unit_of "$path" < /dev/null)" ] || continue
    mode="$(own ls-tree "$commit" -- "$path" | cut -d' ' -f1)"
    [ "$mode" = 100644 ] || [ "$mode" = 100755 ] || continue
    own cat-file blob "$commit:$path" > "$scratch/file" 2>/dev/null || continue
    for offset in $(LC_ALL=C grep -abo '[0-9]' "$scratch/file" | cut -d: -f1 | tail -n 3 | sort -rn); do
      tries=$((tries + 1))
      own cat-file blob "$commit:$path" > "$scratch/file"
      digit="$(dd if="$scratch/file" bs=1 skip="$offset" count=1 2>/dev/null)"
      printf '%s' "$(( (digit + 1) % 10 ))" | dd of="$scratch/file" bs=1 seek="$offset" count=1 conv=notrunc 2>/dev/null
      blob="$(own hash-object -w --stdin < "$scratch/file")" || { echo "self-test: the wrong copy could not be made"; rm -rf "$scratch"; return 2; }
      rm -f "$scratch/index"
      GIT_INDEX_FILE="$scratch/index" own read-tree "$commit" && GIT_INDEX_FILE="$scratch/index" own update-index --cacheinfo "$mode,$blob,$path" \
        && tree="$(GIT_INDEX_FILE="$scratch/index" own write-tree)" \
        && wrong="$(GIT_AUTHOR_NAME="hive self-test" GIT_AUTHOR_EMAIL="self-test@invalid" GIT_COMMITTER_NAME="hive self-test" \
             GIT_COMMITTER_EMAIL="self-test@invalid" own commit-tree "$tree" -p "$commit" -m "self-test: one digit of $path changed")" \
        || { echo "self-test: the wrong copy could not be made"; rm -rf "$scratch"; return 2; }
      rm -f "$words"
      ( main "$wrong" "$published" "$words" ) < /dev/null; code=$?
      said="$(head -n 1 "$words" 2>/dev/null)"
      echo "self-test: a copy one digit wrong (byte $offset of $(printf '%s' "$path" | LC_ALL=C tr -c ' -~' '?' | head -c 200), local commit ${wrong:0:12}): $said (code $code)"
      if [ "$code" = 1 ] && [ "$said" = "FAIL unit-differs" ]; then
        echo "self-test: held: PASS ok on the accepted commit, FAIL unit-differs on a copy one digit wrong"
        proven "$record" "$bytes" "$commit" "$published" "$wrong"
        rm -rf "$scratch"; return 0
      fi
    done
    [ "$tries" -lt 3 ] || break
  done < "$scratch/changed"
  rm -rf "$scratch"
  [ "$tries" -gt 0 ] || { echo "self-test: no unit's file of the range holds a digit to change: the self-test cannot be made here"; return 2; }
  echo "self-test: FAILED: no copy one digit wrong gave FAIL unit-differs (the digits changed may change nothing the unit computes, a comment's or a data file's: if so, run it on an accepted commit whose unit holds a figure in its code)"
  unproven "$record"
  return 1
}

# The self-test's record (docs/controller.md, "The private check, run by the tick"), ~/.hive/controller/<owner>__<name>.check-proven:
# one line, « proven at=<time> check=<the SHA-256 of the check's bytes> commit=<the accepted commit> published=<its tip>
# wrong=<the local copy one digit wrong> », written by a rename (a link planted at its name is replaced, never followed),
# which controller.sh show reads against the check the config names now: the next session does not run the proof again.
# A self-test that fails takes it out. A guard against redoing work and against error, never a proof the person typed
# anything: the person's merge of the pull request that sets publish yes stays theirs.
proven() {  # proven RECORD CHECK COMMIT PUBLISHED WRONG
  rm -f "$1.new.$$" && printf 'proven at=%s check=%s commit=%s published=%s wrong=%s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$2" "$3" "$4" "$5" > "$1.new.$$" \
    && mv -f "$1.new.$$" "$1" && echo "self-test: recorded in $1 (controller.sh show reads it)" \
    || { rm -f "$1.new.$$"; echo "self-test: its record could not be written ($1)"; }
}

let_go_mark() {  # the busy mark the self-test holds, let go as it ends (only while it is still its own), its toucher first
  trap '' INT TERM  # (a second Ctrl-C while the toucher ends would leave the mark)
  if [ -n "$SELF_TEST_TOUCHER" ]; then  # (asked again until it is gone, a second at most: controller-tick.sh's cleanup says why)
    for touch_try in 1 2 3 4 5 6 7 8 9 10; do kill "$SELF_TEST_TOUCHER" 2>/dev/null || break; sleep 0.1; done
    wait "$SELF_TEST_TOUCHER" 2>/dev/null
  fi
  SELF_TEST_TOUCHER=""
  [ -z "$SELF_TEST_MARK" ] || rm -rf "$SELF_TEST_MARK.new.$$"  # (a mark made aside, not renamed yet)
  [ -z "$SELF_TEST_MARK" ] || [ "$(head -n 1 "$SELF_TEST_MARK/owner" 2>/dev/null)" != "$$" ] || rm -rf "$SELF_TEST_MARK"
}
SELF_TEST_MARK="" SELF_TEST_TOUCHER=""
SELF_TEST_TOUCH_MINUTES=150  # (as a tick's BUSY_MINUTES: a mark touched no longer than a tick's)

unproven() {  # unproven RECORD: a self-test that failed leaves no record of an earlier one standing
  [ ! -e "$1" ] && [ ! -L "$1" ] || { rm -f "$1" && echo "self-test: the record of an earlier self-test taken out ($1)"; }
}

stop_all() {  # stop_all [quick]: every container this check started, removed in one call; what it ran aside killed; its work
  # folder removed, quietly, what the containers' user left in its exchange removed by that user first (clear_exchange),
  # but on a TERM (quick: handled at once; what is left there, the next check's sweep removes)
  [ -z "${ASIDE_PID:-}" ] || kill "$ASIDE_PID" 2>/dev/null
  [ -z "${LABEL:-}" ] || { stop_containers "label=$LABEL"; stop_volumes "label=$LABEL"; }
  [ -z "${WORK:-}" ] || {
    cd / 2>/dev/null
    [ "${1:-}" = quick ] || [ -z "${EXCHANGE:-}" ] || clear_exchange "$EXCHANGE"
    chmod -R u+rwX "$WORK" 2>/dev/null; rm -rf "$WORK" 2>/dev/null; WORK=""
  }
}

SANDBOX_COUNT=0 CALL_FAILED=0 TRUSTED_RUNS=0 VERDICT_SAME=0 OUT_UNREAD=0 ASIDE_PID="" WORK="" TREE="" PUBLISHED_TREE="" EXCHANGE="" IMAGE="" LOG="" RUN_ID="" LABEL="" WORD_FILE=""
LOG_MOST=33554432  # the log's most, 32 MiB: past it, its newest mebibyte is kept; and the most it keeps of one call's output (aside)
OUT_FILES_MOST=10000 OUT_BYTES_MOST=1073741824  # what the unit may leave in /out for the trusted side: files, bytes
OUT_STREAM_MOST=$((OUT_BYTES_MOST + (OUT_FILES_MOST + 16) * 3072 + 1048576))  # the most of docker cp's stream of it: those bytes, and each entry's headers
if [ "${1:-}" = --self-test ]; then shift; self_test "$@"; exit; fi
main "$@"; exit
