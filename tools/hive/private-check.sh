#!/usr/bin/env bash
# A project's private check (docs/controller.md, "The private check, run by the tick"), as one self-contained file:
#
#   <this file> <commit> <published>
#
# The controller's tick runs it on the newest accepted commit of the project's hive branch, the published branch's tip
# beside it, and reads its first line and its exit code alone: PASS <code> and 0, FAIL <code> and 1, CANNOT <code> and 2
# (<code>: lower-case letters, digits and -, 40 at most). It checks the work the range brings (published...commit) with
# cases or data the bees never saw, in the project's own sandbox: a container with no network, no token, no capability,
# an unprivileged user, the commit's tree mounted read-only.
#
# The bootstrap copies this skeleton (tools/hive/private-check.sh of the hive's advised commit) to
# ~/.hive/controller/<owner>__<name>.check, fills the part between the two FILLED lines for the project's kind of judge
# (docs/controller.md gives the recipe of each kind), names it in the config (private_check), and runs it with the
# architect on a commit known good and, where one exists, on a commit known wrong. The digest covers the file: a change
# is the person's (controller.sh digest, then the schedule's entry). The part below the second FILLED line is the
# hive's, the same for every project; the bootstrap does not change it.
#
# What it does, in order: the two commits held to forty hexadecimal digits; its own clone of the project
# (~/.hive/controller/<owner>__<name>.check-clone, fetched from GitHub, nothing of it run on this machine); the range
# not empty; the sandbox's files and the other paths the project protects the same at the commit as on the published
# branch (else CANNOT: a commit that changes them is the person's to read); the held-out data, if any, of the digest
# written below; the sandbox's image built from the published branch's files alone, once per version of them (the one
# step with network: the architect's own Dockerfile, never a volunteer's); each unit the range changes checked by
# check_unit; every container named, started with --init and a bound on its processes, and killed on TERM; the
# project's output kept in a log beside the clone, never on this command's output.
{ builtin set +x +v +a; } 2>/dev/null
builtin unset BASH_ENV ENV CDPATH
for imported in $(builtin compgen -A function); do builtin unset -f "$imported"; done

# ---------------------------------------------------------------- FILLED by the bootstrap (the project's own part)
PROJECT=""                 # owner/name, as GitHub writes it
SANDBOX_DIR=""             # the folder of the sandbox's Dockerfile, in the project (bee/sandbox)
SAME_PATHS=""              # the paths that must be the same at the commit as on the published branch: the sandbox, the
                           # reference, the judge's files, every path hive/project.json protects that the check reads
HELD_OUT=""                # optional: the whole path of the held-out data on this machine (a file), never in the project
HELD_OUT_SHA256=""         # its SHA-256, written when the bootstrap made it: the check refuses other bytes
MEMORY="2g" CPUS="2" PIDS="512"   # each container's bounds
units_of() {               # the units the range changes, one a line, from the changed paths given on standard input
  echo "-not-filled-"      # (not filled: CANNOT not-filled)
}
check_unit() {             # check_unit UNIT: 0 when the unit holds, 1 when it does not, 2 when it could not be checked; runs
  return 2                 # the project's code only through « sandbox » (below), draws its seeds with « seed »
}
# ---------------------------------------------------------------- FILLED (end); the hive's part below

say() { printf '%s %s\n' "$1" "$2"; }

main() {
  set -u
  export LC_ALL=C
  umask 077
  local commit="${1:-}" published="${2:-}" lower base clone tree image code unit units failed=""
  [ $# -eq 2 ] && [[ "$commit" =~ ^[0-9a-f]{40}$ && "$published" =~ ^[0-9a-f]{40}$ ]] || { say CANNOT arguments; return 2; }
  [[ "$PROJECT" =~ ^[A-Za-z0-9]([A-Za-z0-9-]{0,37}[A-Za-z0-9])?/[A-Za-z0-9._-]{1,100}$ ]] && [ -n "$SANDBOX_DIR" ] \
    || { say CANNOT not-filled; return 2; }
  command -v docker > /dev/null 2>&1 && command -v git > /dev/null 2>&1 || { say CANNOT no-docker-or-git; return 2; }
  [ -n "${HOME:-}" ] && [ -d "$HOME/.hive/controller" ] || { say CANNOT no-controller-folder; return 2; }
  lower="$(printf '%s' "$PROJECT" | tr '[:upper:]' '[:lower:]')"
  base="$HOME/.hive/controller/${lower/\//__}"
  clone="$base.check-clone" LOG="$base.check-log" RUN_ID="hive-check-$$-$(date +%s)"
  : > "$LOG" || { say CANNOT no-log; return 2; }
  WORK="$(mktemp -d "$base.check-work.XXXXXX")" || { say CANNOT no-work-folder; return 2; }
  trap 'stop_all; exit 2' TERM INT HUP
  trap 'stop_all' EXIT
  cd "$WORK" || { say CANNOT no-work-folder; return 2; }   # (never the tick's folder)

  # Its own clone, fetched from GitHub alone; no checkout, no hook: trees are taken out by git archive.
  [ ! -L "$clone" ] || { say CANNOT clone; return 2; }
  if [ ! -d "$clone" ]; then
    git init --quiet --bare "$clone" >> "$LOG" 2>&1 || { say CANNOT clone; return 2; }
  fi
  git -C "$clone" fetch --quiet --no-tags "https://github.com/$PROJECT" "$commit" "$published" >> "$LOG" 2>&1 \
    || git -C "$clone" fetch --quiet --no-tags "https://github.com/$PROJECT" "+refs/heads/*:refs/heads/*" >> "$LOG" 2>&1
  git -C "$clone" cat-file -e "$commit^{commit}" 2>/dev/null && git -C "$clone" cat-file -e "$published^{commit}" 2>/dev/null \
    || { say CANNOT commit-not-fetched; return 2; }
  git -C "$clone" merge-base "$published" "$commit" > /dev/null 2>&1 || { say CANNOT no-common-history; return 2; }
  [ -n "$(git -C "$clone" diff --name-only "$published...$commit" 2>/dev/null | head -n 1)" ] || { say CANNOT empty-range; return 2; }
  # shellcheck disable=SC2086
  git -C "$clone" diff --quiet "$published" "$commit" -- $SANDBOX_DIR $SAME_PATHS 2>/dev/null || { say CANNOT sandbox-changed; return 2; }

  if [ -n "$HELD_OUT" ]; then
    [ -f "$HELD_OUT" ] && [ ! -L "$HELD_OUT" ] || { say CANNOT held-out-missing; return 2; }
    [ "$(sha256_of < "$HELD_OUT")" = "$HELD_OUT_SHA256" ] || { say CANNOT held-out-changed; return 2; }
  fi

  # The trees, taken out (no checkout): the commit's for the units, the published branch's for the sandbox's image.
  TREE="$WORK/tree" PUBLISHED_TREE="$WORK/published"
  mkdir "$TREE" "$PUBLISHED_TREE" && chmod 755 "$WORK" "$TREE" "$PUBLISHED_TREE" || { say CANNOT no-work-folder; return 2; }
  git -C "$clone" archive "$commit" | tar -x -C "$TREE" 2>> "$LOG" || { say CANNOT archive; return 2; }
  git -C "$clone" archive "$published" -- "$SANDBOX_DIR" | tar -x -C "$PUBLISHED_TREE" 2>> "$LOG" || { say CANNOT archive; return 2; }
  chmod -R a+rX "$TREE" 2>/dev/null

  image="hive-check-${lower//[^a-z0-9]/-}:$(git -C "$clone" rev-parse "$published:$SANDBOX_DIR" 2>/dev/null | cut -c1-16)"
  [[ "$image" =~ :[0-9a-f]{16}$ ]] || { say CANNOT no-sandbox; return 2; }
  if ! docker image inspect "$image" > /dev/null 2>&1; then
    aside docker build --quiet --tag "$image" "$(host_path "$PUBLISHED_TREE/$SANDBOX_DIR")" || { say CANNOT sandbox-build; return 2; }
  fi
  IMAGE="$image"

  units="$(git -C "$clone" diff --name-only "$published...$commit" | units_of)"
  [ "$units" != "-not-filled-" ] || { say CANNOT not-filled; return 2; }
  [ -n "$units" ] || { say CANNOT no-unit; return 2; }
  for unit in $units; do
    [[ "$unit" =~ ^[A-Za-z0-9_.-]{1,100}$ ]] || { say CANNOT unit-name; return 2; }
    printf '== %s %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$unit" >> "$LOG"
    check_unit "$unit" >> "$LOG" 2>&1
    code=$?
    case "$code" in
      0) ;;
      1) failed="$unit"; break ;;
      *) say CANNOT unit-unchecked; return 2 ;;
    esac
  done
  if [ -n "$failed" ]; then say FAIL unit-differs; return 1; fi
  say PASS ok
  return 0
}

sandbox() {  # sandbox COMMAND…: the command in the sandbox's image, as the project's own sandbox runs it (no network, no
  # capability, user 65534, read-only, the commit's tree at /work read-only, the held-out data at /held-out read-only),
  # named, with --init and a bound on its processes; its output to the log. 125 to 127: Docker could not run it (CANNOT).
  local name="$RUN_ID-$((SANDBOX_COUNT += 1))" held=()
  [ -z "$HELD_OUT" ] || held=(--mount "type=bind,source=$(host_path "$HELD_OUT"),target=/held-out,readonly")
  NAMES+=("$name")
  aside docker run --rm --name "$name" --init --pids-limit "$PIDS" --memory "$MEMORY" --cpus "$CPUS" \
    --network none --cap-drop ALL --security-opt no-new-privileges --user 65534:65534 --read-only \
    --tmpfs /tmp:rw,exec,size=1g -e HOME=/tmp ${held[@]+"${held[@]}"} \
    --mount "type=bind,source=$(host_path "$TREE"),target=/work,readonly" -w /work "$IMAGE" "$@"
}

aside() {  # aside COMMAND…: the command in the background, its output to the log, waited for: a TERM sent to this check is
  # handled at once (bash runs a trap only between commands, and a wait is one), never once a container has ended
  MSYS_NO_PATHCONV=1 "$@" < /dev/null >> "$LOG" 2>&1 &
  wait "$!"
}

host_path() {  # a path as docker takes it: C:/... in Git Bash (docker.exe reads no /c/...), the path itself elsewhere
  if command -v cygpath > /dev/null 2>&1; then cygpath -m "$1"; else printf '%s' "$1"; fi
}

seed() {  # a seed of 64 hexadecimal digits, drawn now on this machine: the bees never see it
  od -An -N32 -tx1 /dev/urandom | tr -d ' \n'
}

sha256_of() {
  if command -v sha256sum > /dev/null 2>&1; then sha256sum; else shasum -a 256; fi | cut -c1-64
}

stop_all() {  # every container this check started, killed and removed; its work folder removed
  local name
  for name in ${NAMES[@]+"${NAMES[@]}"}; do docker kill "$name" > /dev/null 2>&1; docker rm -f "$name" > /dev/null 2>&1; done
  NAMES=()
  [ -z "${WORK:-}" ] || { cd / 2>/dev/null; chmod -R u+w "$WORK" 2>/dev/null; rm -rf "$WORK"; WORK=""; }
}

NAMES=() SANDBOX_COUNT=0 WORK="" TREE="" IMAGE="" LOG="" RUN_ID=""
main "$@"; exit
