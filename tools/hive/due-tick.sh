#!/usr/bin/env bash
# One tick of the architect's routine (docs/architect.md, "Working alone"): the hive taken afresh into ~/.hive/architect,
# hive.py due run in the hive's tool image on fresh clones of the hive and the project, its NEXT line kept as the
# routine's notes, and due's exit code given back.
#
#   bash ~/.hive/architect/tools/hive/due-tick.sh <owner/name> [--cpus <n>] [--memory <size>] [--timeout <seconds>]
#
# Once, before the first tick: git clone https://github.com/Bee-ruche/hive ~/.hive/architect (each tick then brings it to
# the hive's main). --cpus and --memory bound the container (2 and 2g unless given, more than 0 CPUs, 1500m of memory at
# least as its /tmp in memory may take 1g, no swap beyond it), --timeout its time (900 seconds unless given, then it is
# killed); HIVE_TICK_CPUS, HIVE_TICK_MEMORY and HIVE_TICK_TIMEOUT give them too: the owner's machine is theirs to share out.
#
# Files, in ~/.hive/due/: <owner>__<name>.args (the one line of due's arguments: --since, and the --told keys the routine
# adds), <owner>__<name>.out (due's lines), <owner>__<name>.err (what else the container said: not due's, never read by the
# routine), <owner>__<name>.build (the image's build, when it is built).
# Exit code: due's (0 nothing, 10 something to do, 11 only to wait, 2 not read); 3 a clone failed; 4 the container ran out
# of its time and was killed; any other failure (bad arguments, Docker down, a crash, a container killed) is 2.
#
# Needs bash (Git Bash on Windows, Terminal on macOS, Linux), git and Docker. The container has the network (it clones,
# and asks GitHub's public API with no account) and holds no credential; it runs the hive's own tool as no one in
# particular (65534), never the project's code, read-only but for a /tmp in memory.
#
# Every line runs from inside main, which bash reads whole before it runs it: the fetch below rewrites this very file, and
# what runs is the tick that began. tools/hive/test_hive.py (TestTheTick) runs it with stand-ins for docker.

STALE_MINUTES=20  # a lock older than this is a tick that died holding it: taken over (a tick holds it seconds, a first build minutes)

move() {  # move FROM TO: a rename, tried five times a second apart (on Windows a folder another process reads in cannot be
  # renamed for that moment: a waiter reading the owner file)
  local tries=0
  until mv "$1" "$2" 2>/dev/null; do
    tries=$((tries + 1))
    [ "$tries" -lt 5 ] || return 1
    sleep 1
  done
}

put_back() {  # put_back FROM TO: FROM renamed back to TO, unless TO stands there (or came to stand there in that instant:
  # a rename onto a folder moves into it, so what landed inside is moved back out, and FROM is left aside)
  [ -e "$2" ] && return 1
  move "$1" "$2" || return 1
  if [ -e "$2/${1##*/}" ]; then mv "$2/${1##*/}" "$1" 2>/dev/null; return 1; fi
  return 0
}

remove() {  # remove FOLDER: rm -rf, tried five times a second apart (on Windows a file another process reads cannot go at once)
  local tries=0
  while [ -e "$1" ]; do
    rm -rf "$1" 2>/dev/null
    tries=$((tries + 1))
    [ -e "$1" ] && [ "$tries" -lt 5 ] && sleep 1
    [ "$tries" -lt 5 ] || break
  done
  return 0
}

refresh_lock() {  # refresh_lock LOCK: the lock's time made now, if it is still there (never a file made in its place)
  [ -d "$1" ] && touch -c "$1" 2>/dev/null
  return 0
}

take_lock() {  # take_lock LOCK TOKEN: 0 once LOCK is ours (its owner file says TOKEN); 1 after STALE_MINUTES + 1 of waiting
  local lock="$1" token="$2" waited=0 aside seen
  for aside in "$lock".stale.* "$lock".give.*; do  # (folders an earlier tick set aside and could not remove, a day old: removed)
    [ -d "$aside" ] && [ -n "$(find "$aside" -maxdepth 0 -mmin +1440 2>/dev/null)" ] && remove "$aside"
  done
  while :; do
    if mkdir "$lock" 2>/dev/null; then
      printf '%s\n' "$token" > "$lock/owner" && return 0
      rm -rf "$lock" 2>/dev/null
    elif [ -n "$(find "$lock" -maxdepth 0 -mmin +"$STALE_MINUTES" 2>/dev/null)" ]; then
      # Taken over by one rename, then what was moved checked: the lock seen stale (its owner, still stale), or put back
      # (another waiter took it over first and a fresh lock stood there by the time of the rename).
      seen="$(head -n 1 "$lock/owner" 2>/dev/null)" aside="$lock.stale.$token"
      if move "$lock" "$aside"; then
        if [ "$(head -n 1 "$aside/owner" 2>/dev/null)" = "$seen" ] && [ -n "$(find "$aside" -maxdepth 0 -mmin +"$STALE_MINUTES" 2>/dev/null)" ]; then
          remove "$aside"
          continue
        fi
        put_back "$aside" "$lock"
      fi
    fi
    waited=$((waited + 2))
    [ "$waited" -le $(( (STALE_MINUTES + 1) * 60 )) ] || return 1
    sleep 2
  done
}

give_lock() {  # give_lock LOCK TOKEN: LOCK removed only if, renamed aside first, its owner file says TOKEN; put back otherwise
  local gone="$1.give.$2"
  if ! move "$1" "$gone"; then  # (it would not move: removed in place, if its owner file says TOKEN; never left to jam the ticks)
    [ "$(head -n 1 "$1/owner" 2>/dev/null)" = "$2" ] && remove "$1"
    return 0
  fi
  if [ "$(head -n 1 "$gone/owner" 2>/dev/null)" = "$2" ]; then remove "$gone"
  else put_back "$gone" "$1"; fi
  return 0
}

main() {
  # No variable of git's (as tools/hive/local.sh), and only this machine's own Docker daemon.
  local variable project="" cpus="${HIVE_TICK_CPUS:-2}" memory="${HIVE_TICK_MEMORY:-2g}" seconds="${HIVE_TICK_TIMEOUT:-900}"
  local megabytes notes args code next hive commit image lock token name pid elapsed
  for variable in $(compgen -e); do case "$variable" in GIT_*) unset "$variable" ;; esac; done
  [ -z "${DOCKER_CONTEXT:-}" ] || { echo "DOCKER_CONTEXT is set: the tick talks to this machine's own Docker; unset it: stop" >&2; return 2; }
  case "${DOCKER_HOST:-}" in
    ""|unix://*|npipe://*) ;;
    *) echo "DOCKER_HOST names a daemon that is not this machine's own (unix:// and npipe:// alone): stop" >&2; return 2 ;;
  esac
  while [ $# -gt 0 ]; do
    case "$1" in
      --cpus) [ $# -ge 2 ] || { echo "--cpus needs a number: stop" >&2; return 2; }; cpus="$2"; shift 2 ;;
      --memory) [ $# -ge 2 ] || { echo "--memory needs a size: stop" >&2; return 2; }; memory="$2"; shift 2 ;;
      --timeout) [ $# -ge 2 ] || { echo "--timeout needs a number of seconds: stop" >&2; return 2; }; seconds="$2"; shift 2 ;;
      -*) echo "$1: not an option of the tick (--cpus, --memory, --timeout): stop" >&2; return 2 ;;
      *) [ -z "$project" ] || { echo "one project a tick: stop" >&2; return 2; }; project="$1"; shift ;;
    esac
  done
  [[ "$project" =~ ^[A-Za-z0-9._-]+/[A-Za-z0-9._-]+$ ]] || { echo "give the project as owner/name: stop" >&2; return 2; }
  [[ "$cpus" =~ ^[0-9]{1,3}(\.[0-9]{1,2})?$ && ! "$cpus" =~ ^0*(\.0*)?$ ]] \
    || { echo "--cpus: a number of CPUs above 0, such as 2 or 1.5 (0 would be no bound at all): stop" >&2; return 2; }
  [[ "$memory" =~ ^[0-9]{1,6}[kmg]$ ]] || { echo "--memory: a size, such as 2g or 1500m: stop" >&2; return 2; }
  case "$memory" in *k) megabytes=$(( 10#${memory%k} / 1024 )) ;; *m) megabytes=$(( 10#${memory%m} )) ;; *g) megabytes=$(( 10#${memory%g} * 1024 )) ;; esac
  [ "$megabytes" -ge 1500 ] || { echo "--memory: 1500m at least (the container's /tmp in memory, which holds both clones, may take 1g): stop" >&2; return 2; }
  [[ "$seconds" =~ ^[1-9][0-9]{0,4}$ ]] || { echo "--timeout: a whole number of seconds, 1 to 99999: stop" >&2; return 2; }
  notes="$HOME/.hive/due/${project/\//__}"  # (owner__name: no owner holds « _ », so no two projects share a name)
  hive="$HOME/.hive/architect"
  mkdir -p "$HOME/.hive/due" || return 2
  args="$(head -n 1 "$notes.args" 2>/dev/null)"
  args="${args%$'\r'}"  # (a line written on Windows)
  [[ -z "$args" || "$args" =~ ^(--since\ [0-9]{1,9}(\ --told\ [a-z][a-z-]{0,15}:[A-Za-z0-9._:+-]{1,80})*|--told\ [a-z][a-z-]{0,15}:[A-Za-z0-9._:+-]{1,80}(\ --told\ [a-z][a-z-]{0,15}:[A-Za-z0-9._:+-]{1,80})*)$ ]] \
    || { echo "$notes.args holds no arguments of due: stop" >&2; return 2; }
  # One tick at a time takes the hive and builds its image (ticks of several projects may fire in the same minute). The
  # lock is ours by its owner file (this tick's token), given back only while it says so.
  lock="$HOME/.hive/architect.lock" token="$$-$RANDOM$RANDOM-$(date +%s)"
  take_lock "$lock" "$token" || { echo "another tick held $lock for $((STALE_MINUTES + 1)) minutes: stop" >&2; return 2; }
  trap 'give_lock "$HOME/.hive/architect.lock" "'"$token"'"' EXIT
  if [ -d "$hive/.git" ]; then
    git -C "$hive" fetch --quiet origin main && git -C "$hive" reset --quiet --hard FETCH_HEAD && git -C "$hive" clean -ffdx --quiet
  else
    git clone --quiet https://github.com/Bee-ruche/hive "$hive"
  fi || { echo "the hive could not be taken: stop" >&2; return 2; }
  refresh_lock "$lock"  # (fresh again before a build, which may take minutes the first time; the lock is given back before the run)
  commit="$(git -C "$hive" rev-parse HEAD)" && image="hive-tool:$(git -C "$hive" rev-parse HEAD:tools/hive/Dockerfile)" \
    || { echo "the hive's clone does not read: stop" >&2; return 2; }
  docker image inspect "$image" > /dev/null 2>&1 \
    || git -C "$hive" show HEAD:tools/hive/Dockerfile | docker build --tag "$image" - > "$notes.build" 2>&1 \
    || { echo "the image could not be built (its output: $notes.build): stop" >&2; return 2; }
  give_lock "$lock" "$token"; trap - EXIT  # (the container clones from GitHub: the clone here is no longer read)
  # The container, named so that it can be killed: past --timeout the client is stopped and the container killed by its
  # name (on Windows the client may end while its container goes on).
  name="hive-tick-${token//[^A-Za-z0-9-]/-}"
  # A tick stopped (TERM, INT) takes its container with it; the container's own steps are bounded too (timeout, inside it),
  # should it come to exist after the kill below missed it.
  trap 'docker kill '"$name"' > /dev/null 2>&1; docker rm -f '"$name"' > /dev/null 2>&1; exit 4' TERM INT
  MSYS_NO_PATHCONV=1 docker run --pull=never --rm -i --init --name "$name" --read-only --tmpfs /tmp:rw,exec,size=1g --pids-limit 4096 \
    --cpus "$cpus" --memory "$memory" --memory-swap "$memory" --user 65534:65534 --cap-drop ALL --security-opt no-new-privileges \
    -e HOME=/tmp -e PROJECT="$project" -e HIVE_COMMIT="$commit" -e ARGS="$args" -e LIMIT="$seconds" -w /tmp "$image" sh -s \
    > "$notes.out" 2> "$notes.err" <<'EOF' &
bounded() { timeout -k 10 "$LIMIT" "$@"; code=$?; [ "$code" != 124 ] && [ "$code" != 137 ] || exit 14; return "$code"; }
bounded git clone --quiet https://github.com/Bee-ruche/hive /tmp/hive && git -C /tmp/hive checkout --quiet --detach "$HIVE_COMMIT" || exit 13
bounded git clone --quiet "https://github.com/$PROJECT" /tmp/repo || exit 13
bounded python3 -I /tmp/hive/tools/hive/hive.py due --project "$PROJECT" --repo /tmp/repo --registry /tmp/hive $ARGS
EOF
  pid=$! elapsed=0
  trap 'docker kill '"$name"' > /dev/null 2>&1; docker rm -f '"$name"' > /dev/null 2>&1; kill '"$pid"' 2> /dev/null; exit 4' TERM INT
  while kill -0 "$pid" 2>/dev/null && [ "$elapsed" -lt "$seconds" ]; do sleep 1; elapsed=$((elapsed + 1)); done
  if kill -0 "$pid" 2>/dev/null; then
    docker kill "$name" > /dev/null 2>&1
    docker rm -f "$name" > /dev/null 2>&1  # (and if it came to exist a moment after the kill, its own timeout bounds it)
    kill "$pid" 2>/dev/null
    wait "$pid" 2>/dev/null
    echo "the container ran out of its $seconds seconds and was killed (what it said: $notes.err)"
    return 4
  fi
  wait "$pid"; code=$?
  trap - TERM INT
  case "$code" in
    0|2|10|11) ;;
    13) code=3 ;;  # (the container's own word for a clone that failed: due itself never ends with 13)
    14) code=4 ;;  # (a step inside it ran out of its time)
    *) code=2 ;;   # (Docker down, a crash, a container killed, due's other codes: a failed tick, as 2)
  esac
  next="$(grep -a '^NEXT' "$notes.out" | tail -n 1)"
  next="${next#NEXT}"
  [ -z "$next" ] || printf '%s\n' "${next# }" > "$notes.args"
  if [ "$code" = 3 ]; then echo "a clone failed: what the container said is in $notes.err"; else echo "due ended with $code: its lines are in $notes.out"; fi
  return "$code"
}
main "$@"; exit $?
