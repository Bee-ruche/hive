#!/usr/bin/env bash
# One tick of the architect's routine (docs/architect.md, "Working alone"): the hive taken afresh into ~/.hive/architect,
# hive.py due run in the hive's tool image on fresh clones of the hive and the project, its NEXT line kept as the
# routine's notes, and due's exit code given back.
#
#   bash ~/.hive/architect/tools/hive/due-tick.sh <owner/name> [--cpus <n>] [--memory <size>]
#
# Once, before the first tick: git clone https://github.com/Bee-ruche/hive ~/.hive/architect (each tick then brings it to
# the hive's main). --cpus and --memory bound the container (2 and 2g unless given, 1500m of memory at least, as its
# /tmp in memory may take 1g; HIVE_TICK_CPUS and HIVE_TICK_MEMORY give them too): the owner's machine is theirs to share out.
#
# Files, in ~/.hive/due/: <owner>__<name>.args (the one line of due's arguments: --since, and the --told keys the routine
# adds), <owner>__<name>.out (due's lines), <owner>__<name>.err (what else the container said: not due's, never read by the
# routine), <owner>__<name>.build (the image's build, when it is built).
# Exit code: due's (0 nothing, 10 something to do, 11 only to wait, 2 not read); 3 a clone failed; any other failure (bad
# arguments, Docker down, a crash, a container killed) is 2.
#
# Needs bash (Git Bash on Windows, Terminal on macOS, Linux), git and Docker. The container has the network (it clones,
# and asks GitHub's public API two to six questions with no account) and holds no credential; it runs the hive's own
# tool, never the project's code, read-only but for a /tmp in memory.
#
# Every line runs from inside main, which bash reads whole before it runs it: the fetch below rewrites this very file, and
# what runs is the tick that began. tools/hive/test_hive.py (TestTheTick) runs it with stand-ins for docker.

main() {
  # No variable of git's (as tools/hive/local.sh), and only this machine's own Docker daemon.
  local variable project="" cpus="${HIVE_TICK_CPUS:-2}" memory="${HIVE_TICK_MEMORY:-2g}" megabytes notes args code next hive commit image lock waited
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
      -*) echo "$1: not an option of the tick (--cpus, --memory): stop" >&2; return 2 ;;
      *) [ -z "$project" ] || { echo "one project a tick: stop" >&2; return 2; }; project="$1"; shift ;;
    esac
  done
  [[ "$project" =~ ^[A-Za-z0-9._-]+/[A-Za-z0-9._-]+$ ]] || { echo "give the project as owner/name: stop" >&2; return 2; }
  [[ "$cpus" =~ ^[0-9]{1,3}(\.[0-9]{1,2})?$ ]] || { echo "--cpus: a number of CPUs, such as 2 or 1.5: stop" >&2; return 2; }
  [[ "$memory" =~ ^[0-9]{1,6}[kmg]$ ]] || { echo "--memory: a size, such as 2g or 1500m: stop" >&2; return 2; }
  case "$memory" in *k) megabytes=$(( 10#${memory%k} / 1024 )) ;; *m) megabytes=$(( 10#${memory%m} )) ;; *g) megabytes=$(( 10#${memory%g} * 1024 )) ;; esac
  [ "$megabytes" -ge 1500 ] || { echo "--memory: 1500m at least (the container's /tmp in memory, which holds both clones, may take 1g): stop" >&2; return 2; }
  notes="$HOME/.hive/due/${project/\//__}"  # (owner__name: no owner holds « _ », so no two projects share a name)
  hive="$HOME/.hive/architect"
  mkdir -p "$HOME/.hive/due" || return 2
  args="$(head -n 1 "$notes.args" 2>/dev/null)"
  args="${args%$'\r'}"  # (a line written on Windows)
  [[ -z "$args" || "$args" =~ ^(--since\ [0-9]{1,9}(\ --told\ [a-z][a-z-]{0,15}:[A-Za-z0-9._:+-]{1,80})*|--told\ [a-z][a-z-]{0,15}:[A-Za-z0-9._:+-]{1,80}(\ --told\ [a-z][a-z-]{0,15}:[A-Za-z0-9._:+-]{1,80})*)$ ]] \
    || { echo "$notes.args holds no arguments of due: stop" >&2; return 2; }
  # One tick at a time takes the hive and builds its image (ticks of several projects may fire in the same minute): a
  # lock left by a tick killed ten minutes ago or more is taken over.
  lock="$HOME/.hive/architect.lock" waited=0
  until mkdir "$lock" 2>/dev/null; do
    if [ -n "$(find "$lock" -maxdepth 0 -mmin +10 2>/dev/null)" ]; then rmdir "$lock" 2>/dev/null; continue; fi
    waited=$((waited + 1))
    [ "$waited" -le 150 ] || { echo "another tick holds $lock for five minutes: stop" >&2; return 2; }
    sleep 2
  done
  trap 'rmdir "$HOME/.hive/architect.lock" 2>/dev/null' EXIT
  if [ -d "$hive/.git" ]; then
    git -C "$hive" fetch --quiet origin main && git -C "$hive" reset --quiet --hard FETCH_HEAD && git -C "$hive" clean -ffdx --quiet
  else
    git clone --quiet https://github.com/Bee-ruche/hive "$hive"
  fi || { echo "the hive could not be taken: stop" >&2; return 2; }
  commit="$(git -C "$hive" rev-parse HEAD)" && image="hive-tool:$(git -C "$hive" rev-parse HEAD:tools/hive/Dockerfile)" \
    || { echo "the hive's clone does not read: stop" >&2; return 2; }
  docker image inspect "$image" > /dev/null 2>&1 \
    || git -C "$hive" show HEAD:tools/hive/Dockerfile | docker build --tag "$image" - > "$notes.build" 2>&1 \
    || { echo "the image could not be built (its output: $notes.build): stop" >&2; return 2; }
  rmdir "$lock" 2>/dev/null; trap - EXIT  # (the container clones from GitHub: the clone here is no longer read)
  MSYS_NO_PATHCONV=1 docker run --pull=never --rm -i --init --read-only --tmpfs /tmp:rw,exec,size=1g --pids-limit 4096 \
    --cpus "$cpus" --memory "$memory" --cap-drop ALL --security-opt no-new-privileges -e HOME=/tmp -e PROJECT="$project" \
    -e HIVE_COMMIT="$commit" -e ARGS="$args" -w /tmp "$image" sh -s > "$notes.out" 2> "$notes.err" <<'EOF'
git clone --quiet https://github.com/Bee-ruche/hive /tmp/hive && git -C /tmp/hive checkout --quiet --detach "$HIVE_COMMIT" || exit 3
git clone --quiet "https://github.com/$PROJECT" /tmp/repo || exit 3
python3 -I /tmp/hive/tools/hive/hive.py due --project "$PROJECT" --repo /tmp/repo --registry /tmp/hive $ARGS
EOF
  code=$?
  case "$code" in 0|2|3|10|11) ;; *) code=2 ;; esac  # (Docker down, a crash, a container killed: a failed tick, as 2)
  next="$(grep -a '^NEXT' "$notes.out" | tail -n 1)"
  next="${next#NEXT}"
  [ -z "$next" ] || printf '%s\n' "${next# }" > "$notes.args"
  if [ "$code" = 3 ]; then echo "a clone failed: what the container said is in $notes.err"; else echo "due ended with $code: its lines are in $notes.out"; fi
  return "$code"
}
main "$@"; exit $?
