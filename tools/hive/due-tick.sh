#!/usr/bin/env bash
# One tick of the architect's routine (docs/architect.md, "Working alone"): the hive taken afresh into ~/.hive/architect,
# hive.py due run in the hive's tool image on fresh clones of the hive and the project, its NEXT line kept as the
# routine's notes, and due's exit code given back.
#
#   bash ~/.hive/architect/tools/hive/due-tick.sh <owner/name> [--cpus <n>] [--memory <size>]
#
# Once, before the first tick: git clone https://github.com/Bee-ruche/hive ~/.hive/architect (each tick then brings it to
# the hive's main). --cpus and --memory bound the container (2 and 2g unless given; HIVE_TICK_CPUS and HIVE_TICK_MEMORY
# give them too): the owner's machine is theirs to share out.
#
# Files, in ~/.hive/due/: <owner>-<name>.args (the one line of due's arguments: --since, and the --told keys the routine
# adds), <owner>-<name>.out (due's lines), <owner>-<name>.err (what else the container said: not due's, never read by the
# routine), <owner>-<name>.build (the image's build, when it is built).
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
  unset GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE GIT_CONFIG_COUNT GIT_CONFIG_PARAMETERS
  local project="" cpus="${HIVE_TICK_CPUS:-2}" memory="${HIVE_TICK_MEMORY:-2g}" notes args code next hive commit image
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
  notes="$HOME/.hive/due/${project/\//-}"
  hive="$HOME/.hive/architect"
  mkdir -p "$HOME/.hive/due" || return 2
  args="$(head -n 1 "$notes.args" 2>/dev/null)"
  [[ -z "$args" || "$args" =~ ^(--since\ [0-9]{1,9})?(\ ?--told\ [a-z][a-z-]{0,15}:[A-Za-z0-9._:+-]{1,80})*$ ]] \
    || { echo "$notes.args holds no arguments of due: stop" >&2; return 2; }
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
  echo "due ended with $code: its lines are in $notes.out"
  return "$code"
}
main "$@"; exit $?
