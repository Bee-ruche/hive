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
# What it does, in order: the two commits held to forty hexadecimal digits; its own bare clone of the project
# (~/.hive/controller/<owner>__<name>.check-clone, fetched from GitHub, nothing of it run on this machine); the range
# not empty; every path the range changes either a unit's (unit_of) or one the check may leave (IGNORED), else CANNOT;
# the sandbox's files and the other paths the check reads the same at the commit as on the published branch (else
# CANNOT: a commit that changes them is the person's to read); the held-out file, if any, copied and held to the digest
# written below; the sandbox's image built from the published branch's files alone, once per version of them (the one
# step with network: the architect's own Dockerfile, never a volunteer's); each unit checked by check_unit; every
# container labelled and named, started with --init and bounds, killed on TERM and past UNIT_SECONDS; the project's
# output kept in a log beside the clone, never on this command's output.
{ builtin set +x +v +a; } 2>/dev/null
builtin unset BASH_ENV ENV CDPATH
for imported in $(builtin compgen -A function); do builtin unset -f "$imported"; done
for variable in $(builtin compgen -e); do case "$variable" in GIT_*) builtin unset "$variable" ;; esac; done

# ---------------------------------------------------------------- FILLED by the bootstrap (the project's own part)
PROJECT=""                 # owner/name, as GitHub writes it
SANDBOX_DIR=""             # the folder of the sandbox's Dockerfile, in the project (bee/sandbox)
SAME_PATHS=""              # the paths that must be the same at the commit as on the published branch, spaces between
                           # them (none holds one): the sandbox, the reference, the judge's files, what the check reads
IGNORED=""                 # glob patterns of changed paths no unit owns that the check may leave (hive/*), spaces between
HELD_OUT=""                # optional: the whole path of the held-out data on this machine (a file), never in the project
HELD_OUT_SHA256=""         # its SHA-256, written when the bootstrap made it: the check refuses other bytes
MEMORY="2g" CPUS="2" PIDS="512" UNIT_SECONDS="1200"   # each container's bounds, and the most one sandbox call may take
unit_of() {                # unit_of PATH: the unit a changed path belongs to, on one line, or nothing
  echo "-not-filled-"      # (not filled: CANNOT not-filled)
}
check_unit() {             # check_unit UNIT: 0 holds, 1 does not, 2 could not be checked. It runs the project's code only
  return 2                 # through « sandbox » (or « sandbox_held », which alone shows the held-out file), never in a
}                          # $(…) or a pipe; draws its seeds with « seed »; declares its own variables « local »
# ---------------------------------------------------------------- FILLED (end); the hive's part below

say() { printf '%s %s\n' "$1" "$2"; }

main() {
  set -u -o pipefail
  export LC_ALL=C
  umask 077
  local commit="${1:-}" published="${2:-}" lower base clone image code unit path owned pattern units="" failed="" same
  local -a ignored=() kept=()
  [ $# -eq 2 ] && [[ "$commit" =~ ^[0-9a-f]{40}$ && "$published" =~ ^[0-9a-f]{40}$ ]] || { say CANNOT arguments; return 2; }
  [[ "$PROJECT" =~ ^[A-Za-z0-9]([A-Za-z0-9-]{0,37}[A-Za-z0-9])?/[A-Za-z0-9._-]{1,100}$ ]] && [ -n "$SANDBOX_DIR" ] \
    || { say CANNOT not-filled; return 2; }
  [[ "$SANDBOX_DIR $SAME_PATHS" =~ ^[^[:space:]]+(\ [^[:space:]]+)*$ ]] || { say CANNOT same-paths; return 2; }
  [[ "$MEMORY" =~ ^[0-9]{1,6}[kmg]$ && "$CPUS" =~ ^[0-9]{1,3}(\.[0-9]{1,2})?$ && "$PIDS" =~ ^[0-9]{1,6}$ && "$UNIT_SECONDS" =~ ^[0-9]{1,5}$ ]] \
    || { say CANNOT bounds; return 2; }
  command -v docker > /dev/null 2>&1 && command -v git > /dev/null 2>&1 || { say CANNOT no-docker-or-git; return 2; }
  [ -z "${DOCKER_CONTEXT:-}" ] || { say CANNOT docker-context; return 2; }
  case "${DOCKER_HOST:-}" in ""|unix://*|npipe://*) ;; *) say CANNOT docker-host; return 2 ;; esac
  [ -n "${HOME:-}" ] && [ -d "$HOME/.hive/controller" ] || { say CANNOT no-controller-folder; return 2; }
  lower="$(printf '%s' "$PROJECT" | tr '[:upper:]' '[:lower:]')"
  base="$HOME/.hive/controller/${lower/\//__}"
  clone="$base.check-clone" LOG="$base.check-log" RUN_ID="hive-check-$$-$(date +%s)" LABEL="hive-check-of=${lower/\//__}"
  : > "$LOG" || { say CANNOT no-log; return 2; }
  trap 'stop_all; exit 2' TERM INT HUP
  trap 'stop_all' EXIT
  # What an earlier check, killed past the tick's time, may have left (the tick runs one check of a project at a time).
  stop_containers "label=$LABEL"
  for path in "$base".check-work.*; do [ ! -d "$path" ] || [ -L "$path" ] || { chmod -R u+w "$path" 2>/dev/null; rm -rf "$path"; }; done
  WORK="$(mktemp -d "$base.check-work.XXXXXX")" || { say CANNOT no-work-folder; return 2; }
  cd "$WORK" || { say CANNOT no-work-folder; return 2; }   # (never the tick's folder)

  # Its own bare clone, fetched from GitHub alone; no checkout, no hook: trees are taken out by git archive.
  [ ! -L "$clone" ] || { say CANNOT clone; return 2; }
  if [ ! -d "$clone" ] || [ -z "$(ls -A "$clone" 2>/dev/null)" ]; then
    git init --quiet --bare "$clone" >> "$LOG" 2>&1 || { say CANNOT clone; return 2; }
  fi
  [ "$(git --git-dir="$clone" rev-parse --is-bare-repository 2>/dev/null)" = true ] || { say CANNOT clone; return 2; }
  bare() { git --git-dir="$clone" "$@"; }
  bare fetch --quiet --no-tags "https://github.com/$PROJECT" "$commit" "$published" >> "$LOG" 2>&1 \
    || bare fetch --quiet --no-tags "https://github.com/$PROJECT" "+refs/heads/*:refs/heads/*" >> "$LOG" 2>&1
  bare cat-file -e "$commit^{commit}" 2>/dev/null && bare cat-file -e "$published^{commit}" 2>/dev/null \
    || { say CANNOT commit-not-fetched; return 2; }
  bare merge-base "$published" "$commit" > /dev/null 2>&1 || { say CANNOT no-common-history; return 2; }

  # The changed paths, as git stores their names (no quoting), each a unit's or one the check may leave.
  bare -c core.quotePath=false diff --no-renames --name-only -z "$published...$commit" > "$WORK/changed" || { say CANNOT diff; return 2; }
  [ -s "$WORK/changed" ] || { say CANNOT empty-range; return 2; }
  read -r -a ignored <<< "$IGNORED"; read -r -a kept <<< "$SANDBOX_DIR $SAME_PATHS"   # (words, never globbed here)
  for same in "${kept[@]}"; do
    bare cat-file -e "$published:$same" 2>/dev/null || { say CANNOT same-path-absent; return 2; }
  done
  bare diff --quiet "$published" "$commit" -- "${kept[@]}" 2>/dev/null || { say CANNOT sandbox-changed; return 2; }
  while IFS= read -r -d '' path; do
    owned="$(unit_of "$path")" || owned=""   # (a unit_of whose last command fails names no unit)
    [ "$owned" != "-not-filled-" ] || { say CANNOT not-filled; return 2; }
    if [ -z "$owned" ]; then
      for pattern in ${ignored[@]+"${ignored[@]}"}; do
        # shellcheck disable=SC2053
        [[ "$path" == $pattern ]] && { owned="-"; break; }
      done
      [ -n "$owned" ] || { say CANNOT unmapped-path; return 2; }
      continue
    fi
    [[ "$owned" =~ ^[A-Za-z0-9_][A-Za-z0-9_.-]{0,99}$ && "$owned" != *..* ]] || { say CANNOT unit-name; return 2; }
    [[ $'\n'"$units" == *$'\n'"$owned"$'\n'* ]] || units+="$owned"$'\n'
  done < "$WORK/changed"
  [ -n "$units" ] || { say CANNOT no-unit; return 2; }


  if [ -n "$HELD_OUT" ]; then  # (a copy of this check's, held to the digest: what is mounted is what was hashed)
    [ -f "$HELD_OUT" ] && [ ! -L "$HELD_OUT" ] && cp "$HELD_OUT" "$WORK/held-out" || { say CANNOT held-out-missing; return 2; }
    [ "$(sha256_of < "$WORK/held-out")" = "$HELD_OUT_SHA256" ] || { say CANNOT held-out-changed; return 2; }
    chmod 444 "$WORK/held-out"
  fi

  # The trees, taken out (no checkout): the commit's at /work, the published tip's at /base (both read-only).
  TREE="$WORK/tree" PUBLISHED_TREE="$WORK/published"
  mkdir "$TREE" "$PUBLISHED_TREE" && chmod 755 "$WORK" "$TREE" "$PUBLISHED_TREE" || { say CANNOT no-work-folder; return 2; }
  bare archive --format=tar "$commit" > "$WORK/commit.tar" && tar -x -f "$WORK/commit.tar" -C "$TREE" 2>> "$LOG" \
    && bare archive --format=tar "$published" > "$WORK/published.tar" && tar -x -f "$WORK/published.tar" -C "$PUBLISHED_TREE" 2>> "$LOG" \
    || { say CANNOT archive; return 2; }
  rm -f "$WORK/commit.tar" "$WORK/published.tar"
  chmod -R a+rX "$TREE" "$PUBLISHED_TREE" 2>/dev/null

  image="hive-check-${lower//[^a-z0-9]/-}:$(bare rev-parse "$published:$SANDBOX_DIR" 2>/dev/null | cut -c1-16)"
  [[ "$image" =~ :[0-9a-f]{16}$ ]] || { say CANNOT no-sandbox; return 2; }
  if ! docker image inspect "$image" > /dev/null 2>&1; then
    aside 0 docker build --quiet --tag "$image" "$(host_path "$PUBLISHED_TREE/$SANDBOX_DIR")" || { say CANNOT sandbox-build; return 2; }
  fi
  IMAGE="$image"

  while IFS= read -r unit; do
    [ -n "$unit" ] || continue
    printf '== %s %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$unit" >> "$LOG"
    check_unit "$unit" >> "$LOG" 2>&1
    code=$?
    case "$code" in
      0) ;;
      1) failed="$unit"; break ;;
      *) say CANNOT unit-unchecked; return 2 ;;
    esac
  done <<< "$units"
  if [ -n "$failed" ]; then say FAIL unit-differs; return 1; fi
  say PASS ok
  return 0
}

sandbox() {  # sandbox COMMAND…: the command in the sandbox's image, as the project's own sandbox runs it: no network, no
  # capability, user 65534, read-only, the commit's tree at /work and the published tip's at /base (both read-only),
  # labelled and named, --init, bounded; its output to the log. It returns 0, 1, or 2 for anything else (Docker that
  # could not run it, a container killed, out of memory or past UNIT_SECONDS): never a FAIL for what is not the unit's.
  run_sandbox no "$@"
}

sandbox_held() {  # sandbox_held COMMAND…: as sandbox, with the held-out file read-only at /held-out (only where the
  # recipe needs the unit's code to read it: what that code writes is then never taken as the unit's own work)
  run_sandbox yes "$@"
}

run_sandbox() {
  local held="$1" name="$RUN_ID-$((SANDBOX_COUNT += 1))" mounts=() code
  shift
  [ "$held" = no ] || [ -z "$HELD_OUT" ] || mounts=(--mount "type=bind,source=$(host_path "$WORK/held-out"),target=/held-out,readonly")
  aside "$UNIT_SECONDS" docker run --rm --name "$name" --label "$LABEL" --init --pids-limit "$PIDS" --memory "$MEMORY" \
    --memory-swap "$MEMORY" --cpus "$CPUS" --network none --cap-drop ALL --security-opt no-new-privileges --user 65534:65534 \
    --read-only --tmpfs /tmp:rw,exec,size=1g -e HOME=/tmp ${mounts[@]+"${mounts[@]}"} \
    --mount "type=bind,source=$(host_path "$TREE"),target=/work,readonly" \
    --mount "type=bind,source=$(host_path "$PUBLISHED_TREE"),target=/base,readonly" -w /work "$IMAGE" "$@"
  code=$?
  stop_containers "name=^$name\$"
  case "$code" in 0|1) return "$code" ;; *) return 2 ;; esac
}

aside() {  # aside SECONDS COMMAND…: the command in the background, its output to the log, waited for second by second
  # (a TERM sent to this check is handled at once: bash runs a trap only between commands), killed past SECONDS (0: no
  # bound of its own); 124 when it was
  local seconds="$1" pid waited=0
  shift
  MSYS_NO_PATHCONV=1 "$@" < /dev/null >> "$LOG" 2>&1 &
  pid=$! ASIDE_PID=$!
  while kill -0 "$pid" 2>/dev/null; do
    if [ "$seconds" -gt 0 ] && [ "$waited" -ge "$seconds" ]; then
      stop_containers "label=$LABEL"; kill "$pid" 2>/dev/null; wait "$pid" 2>/dev/null; return 124
    fi
    sleep 1 & wait $!
    waited=$((waited + 1))
  done
  wait "$pid"
}

stop_containers() {  # stop_containers FILTER: every container of this machine's Docker the filter names, removed at once
  local found
  found="$(docker ps -a -q --filter "$1" 2>/dev/null)" || return 0
  # shellcheck disable=SC2086
  [ -z "$found" ] || docker rm -f $found > /dev/null 2>&1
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

stop_all() {  # every container this check started, removed in one call; its work folder removed
  [ -z "${ASIDE_PID:-}" ] || kill "$ASIDE_PID" 2>/dev/null
  [ -z "${LABEL:-}" ] || stop_containers "label=$LABEL"
  [ -z "${WORK:-}" ] || { cd / 2>/dev/null; chmod -R u+w "$WORK" 2>/dev/null; rm -rf "$WORK"; WORK=""; }
}

SANDBOX_COUNT=0 ASIDE_PID="" WORK="" TREE="" PUBLISHED_TREE="" IMAGE="" LOG="" RUN_ID="" LABEL=""
main "$@"; exit
