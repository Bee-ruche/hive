#!/usr/bin/env bash
# The cutter's commands on any machine with Docker (docs/cutter.md, "Where the cutter runs"): the hive's tool runs in its
# tool image, as the tick runs it (tools/hive/due-tick.sh), and this machine's own git and gh do what needs the architect's
# account (a commit, a push, a pull request), never in a container and never with a token shown to one.
#
#   cutter.sh read    --project <owner/name>
#   cutter.sh write   --project <owner/name> [--tasks <draft>] [--plan <draft> [--apart]] [--close <id>]… [--failing <id>]…
#   cutter.sh check   --project <owner/name> --proposal <file> [--backlog <file>] [--failing <id>]…
#   cutter.sh publish --project <owner/name> [--proposal <file> [--backlog <file>]] [--failing <id>]… --message <file>
#   cutter.sh merge   --project <owner/name> [--merge [--wait <minutes>]] [--workflow <file>]
#   (each also takes --cpus <n> --memory <size> --timeout <seconds>, the container's bounds: 2, 2g and 900 unless given)
#
# read:    the tally, the outline, the deterministic cut (its proposal and its report) and the doctor, written to
#          ~/.hive/cutter/<owner>__<name>/read/ (tally.json, measured.txt: the tally's tasks that were dealt, a line each,
#          outline.jsonl, proposal.jsonl, cut.json, doctor.txt, and codes.txt: each command's exit code). What the guide's run
#          gives on Linux, the same commands. With them, the published branch's hive/charter.md, hive/backlog.jsonl and hive/project.json, each where it holds one (absent
#          there, absent here), and probes.txt: yes when the one commit of the hive its workflows' « uses: » lines name
#          holds probes (descends from 776c20b8e1fb5f3765cfea74a0350d93680d299b), no otherwise (none, several, or not known).
# write:   the cut's two files, written from what the last read brought and the architect's drafts: new tasks (--tasks) and new
#          lines of the plan (--plan), JSON objects one after another in any layout, an id or none (the next one is given), and
#          the tasks to close (hive.py cut-write, in the tool image: this machine needs no Python and no jq). They go to
#          ~/.hive/cutter/<owner>__<name>/written/ (proposal.jsonl, and backlog.jsonl with --plan), one NEW line said for each,
#          and then through the gate, as check does. With no draft, the deterministic cut as it is. --apart: the plan goes by a
#          pull request of its own (more lines than one cut takes, or no cut due): written beside the tasks, its ids after theirs,
#          held by the gate but for how many they are, and not taken by publish. Both drafts in one call: each call numbers from the last read, and
#          takes away what the one before wrote, whatever becomes of it, as read and a publication do.
# check:   the cutter's gate (hive.py cut-check) on the proposed tasks file (and backlog), its lines printed as it prints them.
#          --failing <id>, once for each: the architect's own word that a new task « correct » fails at the project's tip
#          (cut-check's --failing: a run of the judge the architect made by hand), the one way to publish such a task on a
#          project whose judge cannot answer (the common kind). Never run as the controller's session or its role: the
#          word is the architect's alone. publish carries it into the pull request's body, and merge holds the cut to the
#          gate with the same word (~/.hive/cutter/<owner>__<name>/failing, beside the pull request's file).
# publish: (with no --proposal, the files write left) the gate, then one commit on the published commit the gate checked, of the two files' very bytes and nothing
#          else, made here with git's plumbing in a bare clone of this tool's own (~/.hive/cutter/<owner>__<name>/project.git:
#          nothing of the project is checked out on this machine); the gate again, on the state taken again, which must
#          say the same CHECKED line; then the branch cutter/<commit> pushed with this machine's git, and its pull request to
#          the published branch opened with gh. One cut's pull request at a time (~/.hive/cutter/<owner>__<name>/pull).
# merge:   one step of that pull request (none open: DONE). Its checks green, mergeable, and no run of the caller's workflow
#          plans, records, judges or writes: READY, and with --merge the gate held once more, in the tool image, to the
#          pull request's own commit, which must rest on the published branch's tip alone and change the two files alone;
#          then the plain merge at that commit (never --admin, never a bypass; its title and message this script's own),
#          and its branch deleted. A cut whose published commit is no longer the tip, or that the gate now refuses, is
#          closed (cut again). The cut's pull request is the one the account gh answers as opened (another account's from
#          its branch: PERSON state=foreign), and its checks the runs that account started.
#          --wait, with --merge: called again every 45 seconds while the answer is WAIT, that many minutes at most (1 to
#          120), the last answer its own; once it, or the shell it was started from, is gone, the call it made asks nothing more
#          of GitHub, and merges nothing (so it is never started with « & » from a shell that ends).
#          Never under the controller's session or its role: its ticks are what comes again.
#
# One line on the standard output (but write's NEW lines, check's and a gate's REFUSED lines, printed before it), and the exit code:
#   0  READ, PASSED, OPENED, MERGED, DONE;
#   1  REFUSED by the gate (mend the lines it names, at most twice, as the cutter's guide says);
#   10 READY (call again with --merge), CLOSED (the cut is to be made again), PERSON (a person decides: why in state=);
#   11 WAIT (checks running, the window closed, the published branch moved, GitHub not answering: the next call goes on);
#   2  REFUSED (a command line it does not read, a file it does not take) or CANNOT (Docker, gh, git, GitHub's refusal);
#   3  a clone in the container failed; 4 the container ran out of its time and was killed, or this call was stopped (no line).
#
# Needs bash (3.2 or later: Git Bash on Windows, not WSL's unless HIVE_IN_WSL=yes, never Cygwin's; Terminal on macOS; Linux),
# git, Docker, and, for publish and merge, gh signed in as the architect's account: git pushes with gh's own credential
# helper (gh auth git-credential), so the account that pushes is the one that opens and merges (this script reads no
# token and passes none to anything). It runs from a clone of the hive (~/.hive/protocol, as the cutter's guide takes it), whose
# commit is the one the container runs: a commit of the hive on GitHub. The container has the network (it clones from
# GitHub with no account), holds no credential, runs the hive's tool as no one in particular (65534), never the project's
# code, read-only but for a /tmp in memory. Every value put in a question, a ref or printed is checked first.
# tools/hive/test_hive.py (TestTheCutterSteps) runs it with stand-ins for docker and gh.
{ builtin set +x +v +a; } 2>/dev/null
builtin unset BASH_ENV ENV CDPATH
builtin unset GH_HOST GH_REPO GH_ENTERPRISE_TOKEN GITHUB_ENTERPRISE_TOKEN
# gh and git keep the system's own trust: a push carries the account. (A proxy the machine names is kept: its traffic is
# TLS from end to end with that trust, and an architect behind one needs it.)
builtin unset SSL_CERT_FILE SSL_CERT_DIR CURL_CA_BUNDLE REQUESTS_CA_BUNDLE
for imported in $(builtin compgen -A function); do builtin unset -f "$imported"; done
for variable in $(builtin compgen -e); do case "$variable" in GIT_*) builtin unset "$variable" ;; esac; done
set -u
export LC_ALL=C GIT_TERMINAL_PROMPT=0 GCM_INTERACTIVE=never  # (no prompt, in a terminal or a window: a routine has no one to answer)
# (Git Bash: the docker Docker Desktop puts on PATH is a script that starts five programs more before the docker.exe beside it)
case "${OSTYPE:-}" in msys* | cygwin*) ! builtin hash docker docker.exe 2> /dev/null || [ "${BASH_CMDS[docker]}.exe" != "${BASH_CMDS[docker.exe]}" ] || builtin hash -p "${BASH_CMDS[docker.exe]}" docker ;; esac

# On Windows, Git Bash alone: WSL's bash (which PowerShell's « bash » may start) has another HOME, git and gh, and Cygwin
# another Docker client; neither is the architect's machine as the cutter's guide sets it up.
case "$(uname -o 2>/dev/null)" in Cygwin) echo "REFUSED cut: this is Cygwin's bash: run cutter.sh in Git Bash (Git for Windows)"; exit 2 ;; esac
# (WSL's own marks, not its kernel's name: a Linux container on Docker Desktop runs on that kernel too)
# An architect who works inside WSL on purpose (WSL's own HOME, gh, git, and Docker Desktop's WSL integration) says so:
# HIVE_IN_WSL=yes.
if { [ -n "${WSL_DISTRO_NAME:-}${WSL_INTEROP:-}" ] || [ -e /proc/sys/fs/binfmt_misc/WSLInterop ]; } && [ "${HIVE_IN_WSL:-}" != yes ]; then
  echo "REFUSED cut: this is WSL's bash (PowerShell's « bash » may start it): run cutter.sh in Git Bash (Git for Windows); or, if you work inside WSL on purpose, with its own gh signed in, git and Docker, run it with HIVE_IN_WSL=yes"; exit 2
fi

STREAM_BYTES=67108864  # the most the container's answer may weigh (read: its files as one tar)
FILE_BYTES=16777216    # a proposed file, as hive.py reads one at most (SETTINGS_BYTES)
MESSAGE_BYTES=8192     # the commit's message

line() {  # line WORD "name=value…" "hint" CODE: the one line, then the exit code
  printf '%s cut%s: %s\n' "$1" "${2:+ $2}" "$3"
  exit "$4"
}
refused() { line REFUSED "" "$1" 2; }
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
# (the hive the container takes, and whose calls the pins are read on: the one this clone names, beside this script)
HIVE_REPOSITORY="$(hive_address "$(case "${BASH_SOURCE[0]}" in (*/*) printf '%s' "${BASH_SOURCE[0]%/*}" ;; (*) printf . ;; esac)/address")" || line CANNOT "" "the hive's clone holds no tools/hive/address beside cutter.sh (one line owner/name): take the hive again" 2

[ $# -ge 1 ] || refused "say what to do: cutter.sh read|write|check|publish|merge --project <owner/name> …"
COMMAND="$1"; shift
case "$COMMAND" in read|write|check|publish|merge) ;; *) refused "not a command of cutter.sh (read, write, check, publish, merge)" ;; esac
project="" proposal="" backlog="" message="" tasks="" plan="" closing="" apart="" merge=0 workflow="hive.yml" failing="" wait_=""
cpus="2" memory="2g" seconds="900"
while [ $# -gt 0 ]; do
  case "$1" in
    --project|--proposal|--backlog|--message|--tasks|--plan|--close|--workflow|--cpus|--memory|--timeout|--failing|--wait)
      [ $# -ge 2 ] || refused "an option given no value"
      case "$1" in
        --project) project="$2" ;; --proposal) proposal="$2" ;; --backlog) backlog="$2" ;; --message) message="$2" ;;
        --tasks) tasks="$2" ;; --plan) plan="$2" ;;
        --workflow) workflow="$2" ;; --wait) wait_="${2:-none}" ;; --cpus) cpus="$2" ;; --memory) memory="$2" ;; --timeout) seconds="$2" ;;
        --failing|--close)  # (a task's id, of the hive's shape, 64 characters at most: it reaches a question and a pull request's body)
          [[ "$2" =~ ^[a-z0-9]+(-[a-z0-9]+)*-[0-9]{4}$ && ${#2} -le 64 ]] || refused "$1: a task's id, such as toy-0012"
          if [ "$1" = --close ]; then closing="$closing${closing:+ }$2"
          else case " $failing " in *" $2 "*) ;; *) failing="$failing${failing:+ }$2" ;; esac; fi ;;
      esac
      shift 2 ;;
    --merge) merge=1; shift ;;
    --apart) apart=yes; shift ;;
    *) refused "a word cutter.sh $COMMAND does not read (cutter.sh read|write|check|publish|merge --project <owner/name> …)" ;;
  esac
done
[[ "$project" =~ ^[A-Za-z0-9]([A-Za-z0-9-]{0,37}[A-Za-z0-9])?/[A-Za-z0-9._-]{1,100}$ && ! "$project" =~ \.[Gg][Ii][Tt]$ && ! "$project" =~ /\.+$ ]] \
  || refused "--project: the project's repository on GitHub, owner/name"
[[ "$cpus" =~ ^[0-9]{1,3}(\.[0-9]{1,2})?$ && ! "$cpus" =~ ^0*(\.0*)?$ ]] || refused "--cpus: a number of CPUs above 0, such as 2 or 1.5"
[[ "$memory" =~ ^[0-9]{1,6}[kmg]$ ]] || refused "--memory: a size, such as 2g or 1500m"
case "$memory" in *k) megabytes=$(( 10#${memory%k} / 1024 )) ;; *m) megabytes=$(( 10#${memory%m} )) ;; *g) megabytes=$(( 10#${memory%g} * 1024 )) ;; esac
[ "$megabytes" -ge 1500 ] || refused "--memory: 1500m at least (the container's /tmp in memory holds the clones)"
[[ "$seconds" =~ ^[1-9][0-9]{0,4}$ ]] || refused "--timeout: a whole number of seconds, 1 to 99999"
[[ "$workflow" =~ ^[A-Za-z0-9._-]{1,100}\.ya?ml$ ]] || refused "--workflow: the caller's file name, as hive.yml"
case "$COMMAND" in
  read|write|merge) [ -z "$proposal$backlog$message" ] || refused "cutter.sh $COMMAND takes no --proposal, --backlog or --message" ;;
  check) [ -n "$proposal" ] && [ -z "$message" ] || refused "cutter.sh check takes --proposal (and --backlog), no --message" ;;
  publish)
    [ -n "$message" ] || refused "cutter.sh publish takes --message (and --proposal, with or without --backlog, or the files write left)"
    [ -n "$proposal" ] || [ -z "$backlog" ] || refused "cutter.sh publish takes --backlog with --proposal alone" ;;
esac
[ "$COMMAND" = write ] || [ -z "$tasks$plan$closing$apart" ] || refused "--tasks, --plan, --apart and --close are write's alone"
[ -z "$apart" ] || [ -n "$plan" ] || refused "--apart says where --plan's lines go: give it with --plan"
# (the architect's own drafts, and the files write left of them: no controller's session, nor its cutter, writes or publishes them)
if [ -n "${HIVE_CONTROLLER_PROJECT:-}${HIVE_ROLE_PROJECT:-}" ]; then
  [ "$COMMAND" != write ] || refused "run by the controller's session or its cutter, cutter.sh takes no write: it is the architect's own"
  [ "$COMMAND" != publish ] || [ -n "$proposal" ] || refused "run by the controller's session or its cutter, cutter.sh publish names its files (--proposal)"
fi
[ "$merge" = 0 ] || [ "$COMMAND" = merge ] || refused "--merge is merge's alone"
case "$COMMAND" in write|check|publish) ;; *) [ -z "$failing" ] || refused "--failing is write's, check's and publish's alone" ;; esac
if [ -n "$wait_" ]; then
  [ "$merge" = 1 ] || refused "--wait goes with merge --merge"
  [ -z "${HIVE_CONTROLLER_PROJECT:-}${HIVE_ROLE_PROJECT:-}" ] || refused "--wait is the architect's: the controller's session never waits, its next tick goes on"
  [[ "$wait_" =~ ^[1-9][0-9]{0,2}$ ]] && [ "$wait_" -le 120 ] || refused "--wait: a number of minutes, 1 to 120"
  # (each call is this script run again without --wait, with its own lock: one line and one exit code each, the last one said;
  # HIVE_WAITING, this one's process and its shell's, tells it that it is waited for: github)
  slept=0 SECONDS=0
  while :; do
    said="$(HIVE_WAITING="$$ $PPID" "$BASH" "${BASH_SOURCE[0]}" merge --project "$project" --merge --workflow "$workflow" --cpus "$cpus" --memory "$memory" --timeout "$seconds")"; code=$?
    # (5, github's alone: this one goes on, and the shell it was started from has ended, as one that detached it by nohup or « & »)
    again_="run it again"
    [ "$code" != 5 ] || again_="the shell it was started from has ended: run it again from one that stays open until it ends (an AI session: a background task of its own, no nohup)"
    [ -n "$said" ] || line CANNOT "" "a call ended with no word (exit code $code): $again_" 2
    [ "$code" = 11 ] && [ "$SECONDS" -lt $((wait_ * 60)) ] && [ "$slept" -lt $((wait_ * 60)) ] || break
    sleep 45; slept=$((slept + 45))
    [ "$SECONDS" -lt $((wait_ * 60 + 120)) ] || break  # (this machine slept meanwhile: no call made hours late)
  done
  printf '%s\n' "$said"
  exit "$code"
fi
# The architect's word is the architect's: never the controller's session's, nor its role's, whatever they were told.
[ -z "$failing" ] || [ -z "${HIVE_CONTROLLER_PROJECT:-}${HIVE_ROLE_PROJECT:-}" ] \
  || refused "--failing is the architect's own word: run by the controller's session or its role, cutter.sh takes none"
# Run by the controller's session, or a role it runs (controller-run.sh exports HIVE_CONTROLLER_PROJECT, which their rules
# let them neither set nor change): its project alone, whatever it was told, and the container's bounds and the caller's
# workflow their defaults.
if [ -n "${HIVE_CONTROLLER_PROJECT:-}" ]; then
  [ "$(printf '%s' "$project" | tr 'A-Z' 'a-z')" = "$(printf '%s' "$HIVE_CONTROLLER_PROJECT" | tr 'A-Z' 'a-z')" ] \
    || refused "run by the controller's session, cutter.sh takes the session's own project alone"
  [ "$cpus$memory$seconds" = "22g900" ] && [ "$workflow" = hive.yml ] \
    || refused "run by the controller's session, cutter.sh takes no --workflow, --cpus, --memory or --timeout: its defaults bound it"
fi
# Run by role.sh for the controller's cutter (role.sh sets these on its own calls, check and publish; its AI has no shell and
# calls nothing): its project alone, and its files in the folder role.sh made for them alone; the container's bounds its
# defaults. While the role runs (its mark, role.sh's process alive), a call that carries no such words is refused: no
# other call reads or publishes a cut in the middle of the role's.
# (A mark whose process this machine says is gone, or one older than a role lasts, is a role stopped before it took its
# mark away (WSL shut down, the machine restarted, a KILL before its trap): taken away here, and the call goes on. role.sh
# writes it once its read is done, and its session lasts ROLE_SECONDS (30 minutes) at most: ROLE_MARK_MINUTES is that and
# a margin, past which a process id taken again after a restart holds nothing.)
ROLE_MARK_MINUTES=45
if [ -z "${HIVE_ROLE_PROJECT:-}" ]; then
  [ -n "${HOME:-}" ] && [ -d "$HOME" ] || refused "HOME is not a folder: cutter.sh cannot tell whether the controller's cutter role runs"
  mark="$HOME/.hive/cutter/$(printf '%s' "$project" | tr 'A-Z' 'a-z' | sed 's#/#__#')/role-running"
  if [ -e "$mark" ] || [ -L "$mark" ]; then
    running="" where=""
    [ -f "$mark" ] && [ ! -L "$mark" ] && { IFS= read -r running; IFS= read -r where; } < "$mark"
    # (its process gone said by this machine alone, of a mark of this machine's and this bash's: elsewhere its age alone)
    if [ -f "$mark" ] && [ ! -L "$mark" ] && { [ -n "$(find "$mark" -maxdepth 0 -mmin +"$ROLE_MARK_MINUTES" 2> /dev/null)" ] \
         || { [[ "$running" =~ ^[0-9]{1,10}$ ]] && [ "$where" = "where=$(uname -n 2> /dev/null) $BASH" ] \
              && [[ "$(LC_ALL=C kill -0 "$running" 2>&1)" == *"No such process"* ]]; }; }; then
      rm -f "$mark"
    else
      [[ "$running" =~ ^[0-9]{1,10}$ ]] || refused "the controller's cutter role's mark ($mark) does not read: remove it once no role runs, then run this again"
      refused "the controller's cutter role runs now for this project (process $running): a call of cutter.sh then carries the role's words; run it again once the role has ended"
    fi
  fi
fi
if [ -n "${HIVE_ROLE_PROJECT:-}" ]; then
  [ "$cpus$memory$seconds" = "22g900" ] || refused "run as the controller's cutter, cutter.sh takes no --cpus, --memory or --timeout: its defaults bound it"
  [ "$(printf '%s' "$project" | tr 'A-Z' 'a-z')" = "$(printf '%s' "$HIVE_ROLE_PROJECT" | tr 'A-Z' 'a-z')" ] \
    || refused "run as the controller's cutter, cutter.sh takes its project alone"
  case "$COMMAND" in read|merge) refused "run as the controller's cutter, cutter.sh $COMMAND is not the session's (role.sh reads; the session merges)" ;; esac
  for given in "$proposal" "$backlog" "$message"; do
    [ -n "$given" ] || continue
    [ -n "${HIVE_ROLE_WORK:-}" ] && [ -f "$given" ] && [ ! -L "$given" ] || refused "run as the controller's cutter, its files are plain files of its work folder"
    where="$(cd "$(dirname "$given")" 2>/dev/null && pwd -P)" && [ "$where" = "$(cd "$HIVE_ROLE_WORK" 2>/dev/null && pwd -P)" ] \
      || refused "run as the controller's cutter, its files are in its work folder alone"
  done
fi
[ -z "${DOCKER_CONTEXT:-}" ] || refused "DOCKER_CONTEXT is set: the cutter talks to this machine's own Docker; unset it"
case "${DOCKER_HOST:-}" in ""|unix://*|npipe://*) ;; *) refused "DOCKER_HOST names a daemon that is not this machine's own" ;; esac
owner="${project%%/*}"
lower="$(printf '%s' "$project" | tr '[:upper:]' '[:lower:]')"

# The bound on Docker's client and on gh: tools/hive/bounded.sh, beside this script (the program and what it started, such as
# docker build's own plug-in, sent TERM, then KILL); read before the lock is taken, as what this call does once stopped is run by it
case "${BASH_SOURCE[0]}" in */*) beside="${BASH_SOURCE[0]%/*}" ;; *) beside=. ;; esac
. "$beside/bounded.sh" 2> /dev/null && declare -F bounded_group > /dev/null || line CANNOT "" "the hive's clone holds no tools/hive/bounded.sh beside cutter.sh" 2
DOCKER_SECONDS=60 BUILD_SECONDS=900  # (a question to Docker, and the image's build: a Docker that hangs holds no call past them)

# This machine's folders: ~/.hive/cutter/<owner>__<name>, made here, never through a link.
[ -n "${HOME:-}" ] && [ -d "$HOME" ] || refused "HOME is not a folder"
notes="$HOME/.hive/cutter/${lower/\//__}"  # (by the name in lower case: GitHub's names are one in any case)
for folder in "$HOME/.hive" "$HOME/.hive/cutter" "$notes"; do
  [ ! -L "$folder" ] || refused "a folder of ~/.hive/cutter is a link: the cutter's files go in folders of this machine's own"
  [ -d "$folder" ] || mkdir "$folder" 2>/dev/null || line CANNOT "" "$folder could not be made" 2
done
# One call at a time for a project (two publications at once would open two cuts): a folder made at once, its owner file
# naming this call, or a wait. A call makes the folder's time now while it waits on a container or a fetch (every ten
# seconds), so a folder untouched for LOCK_MINUTES is a call that died, whatever its --timeout. Taken over by one rename,
# then what was moved checked: still the owner seen, still untouched, it is removed; otherwise put back (another waiter
# took it over first, and a fresh lock stood there by the time of the rename), unless a lock stands there again.
LOCK_MINUTES=120
lock="$notes/lock" token="$$.$RANDOM$RANDOM"
if ! mkdir "$lock" 2>/dev/null; then
  if [ -n "$(find "$lock" -maxdepth 0 -mmin +"$LOCK_MINUTES" 2>/dev/null)" ]; then
    seen="$(head -n 1 "$lock/owner" 2>/dev/null)" aside="$lock.stale.$token"
    if mv "$lock" "$aside" 2>/dev/null; then
      if [ "$(head -n 1 "$aside/owner" 2>/dev/null)" = "$seen" ] && [ -n "$(find "$aside" -maxdepth 0 -mmin +"$LOCK_MINUTES" 2>/dev/null)" ]; then
        rm -rf "$aside"
      elif [ ! -e "$lock" ] && mv "$aside" "$lock" 2>/dev/null && [ -e "$lock/${aside##*/}" ]; then
        mv "$lock/${aside##*/}" "$aside" 2>/dev/null  # (a rename onto a folder moves into it: what landed inside, moved back out)
      fi
    fi
  fi
  mkdir "$lock" 2>/dev/null || line WAIT "state=busy" "another call of cutter.sh for this project goes ($lock): call again later" 11
fi
give_back() { [ "$(head -n 1 "$lock/owner" 2>/dev/null)" = "$token" ] && rm -rf "$lock"; }  # (this call's lock alone)
# A call suspended past LOCK_MINUTES (a machine asleep) may find its lock taken over meanwhile: right before each step that
# cannot be taken back (the push, the pull request opened, the merge), the lock is read again, and a call whose lock is no
# longer its own does nothing more.
still_ours() {
  [ ! -L "$lock" ] && [ "$(head -n 1 "$lock/owner" 2>/dev/null)" = "$token" ] \
    || line WAIT "state=lock" "this call's lock ($lock) was taken over while it was stopped (a machine asleep past $LOCK_MINUTES minutes): it does nothing more; call again" 11
}
printf '%s\n' "$token" > "$lock/owner" || { rm -rf "$lock"; line CANNOT "" "$lock could not be written" 2; }
work="$(mktemp -d "$notes/.work.XXXXXX")" || { give_back; line CANNOT "" "no room for this call's files in $notes" 2; }
trap 'rm -rf "$work"; give_back 2>/dev/null' EXIT
stop_it() { bounded_group "$DOCKER_SECONDS" "$docker" kill "$1"; bounded_group "$DOCKER_SECONDS" "$docker" rm -f "$1"; }  # stop_it NAME
all_away() { [ -z "$1" ] || stop_it "$1"; rm -rf "$work"; give_back; }  # all_away NAME
stopped() {  # stopped NAME: this call sent TERM, INT or HUP, its container NAME running (or none: ""). The container
  # stopped, a Docker that hangs no longer than its bound, then the call's files and its lock taken away, in a process group
  # of its own, so that it is done even if this call is killed meanwhile: a session's KILL comes a second after its TERM,
  # and a slow machine takes longer than that to start docker twice
  trap '' TERM INT HUP
  own_group all_away "$1"
  exit 4
}
trap 'stopped ""' TERM INT HUP
# (what an earlier write left goes before anything of this one may fail: publish then finds no file, never the drafts of before)
[ "$COMMAND" != write ] || rm -rf "$notes/written" || line CANNOT "" "$notes/written could not be taken away" 2

digest() {  # digest FILE: its SHA-256, 64 lower-case hexadecimal digits (sha256sum, or shasum on macOS)
  local said
  if command -v sha256sum > /dev/null 2>&1; then said="$(sha256sum < "$1")"; else said="$(shasum -a 256 < "$1")"; fi || return 1
  said="${said%% *}"
  [[ "$said" =~ ^[0-9a-f]{64}$ ]] || return 1
  printf '%s' "$said"
}

copy_in() {  # copy_in FILE NAME: a plain file of this machine, at most FILE_BYTES, copied once into the input folder; its
  # copy is all that is read from then on (checked, sent and committed: the same bytes)
  [ -f "$1" ] && [ ! -L "$1" ] || refused "a file given is not a plain file (a link, a folder or nothing)"
  head -c $((FILE_BYTES + 1)) < "$1" > "$work/in/$2" || line CANNOT "" "a file given could not be read" 2
  [ "$(wc -c < "$work/in/$2" | tr -d ' ')" -le "$FILE_BYTES" ] || refused "a file given is larger than the hive reads ($FILE_BYTES bytes)"
}

# The hive: the clone this script runs from, at its commit, which the container takes from GitHub; its image built here.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." 2>/dev/null && pwd -P)" || line CANNOT "" "the hive's clone this script runs from cannot be found" 2
hive_commit="$(git -C "$here" rev-parse --verify --quiet 'HEAD^{commit}')" && [[ "$hive_commit" =~ ^[0-9a-f]{40}$ ]] \
  || line CANNOT "" "the hive's clone this script runs from does not read (run it from a clone of the hive)" 2
docker="$(command -v docker)" || line CANNOT "" "docker is not on this PATH" 2
case "$docker" in /*|[A-Za-z]:*) ;; *) line CANNOT "" "docker is not found at a whole path on this PATH" 2 ;; esac
# Docker's own context (~/.docker/config.json may name one): this machine's daemon alone.
bounded_group "$DOCKER_SECONDS" "$docker" context inspect --format '{{.Endpoints.docker.Host}}' < /dev/null > "$work/context" 2>/dev/null
[ $? != 124 ] || line CANNOT "" "Docker did not answer within $DOCKER_SECONDS seconds: start it again, then call again" 2
endpoint="$(head -n 1 "$work/context")"
case "$endpoint" in ""|unix://*|npipe://*) ;; *) refused "Docker's current context names a daemon that is not this machine's own" ;; esac
image="hive-tool:$(git -C "$here" rev-parse HEAD:tools/hive/Dockerfile 2>/dev/null)"
[[ "$image" =~ ^hive-tool:[0-9a-f]{40}$ ]] || line CANNOT "" "the hive's clone holds no tools/hive/Dockerfile" 2

tool() {  # tool SCRIPT OUT ERR [NAME=VALUE…]: the script and $work/in's files, as one tar on the container's standard input,
  # run in the tool image; its standard output to OUT, the rest to ERR; sets code (13 → 3, 14 → 4, out of its time → 4)
  local script="$1" out="$2" err="$3" name pid elapsed q_ ended
  shift 3
  printf '%s\n' "$script" > "$work/in/run.sh"
  tar -c -f "$work/in.tar" -C "$work/in" . 2>/dev/null || line CANNOT "" "the container's input could not be put together" 2
  bounded_group "$DOCKER_SECONDS" "$docker" image inspect "$image" < /dev/null > /dev/null 2>&1; ended=$?
  [ "$ended" != 124 ] || line CANNOT "" "Docker did not answer within $DOCKER_SECONDS seconds: start it again, then call again" 2
  if [ "$ended" != 0 ]; then
    git -C "$here" show HEAD:tools/hive/Dockerfile > "$work/Dockerfile" 2>/dev/null || line CANNOT "" "the hive's clone holds no tools/hive/Dockerfile" 2
    touch -c "$lock" 2>/dev/null  # (this call lives: the build's bound is far below LOCK_MINUTES)
    bounded_group "$BUILD_SECONDS" "$docker" build --tag "$image" - < "$work/Dockerfile" > "$notes/build.txt" 2>&1; ended=$?
    [ "$ended" != 124 ] || line CANNOT "" "the hive's tool image was not built within $BUILD_SECONDS seconds, and its build was stopped (all it said: $notes/build.txt): call again, once Docker and the network answer" 2
    [ "$ended" = 0 ] || line CANNOT "" "the hive's tool image could not be built: $(tail -n 3 "$notes/build.txt" 2>/dev/null | tr -c ' -~' ' ' | cut -c1-300) (all of it: $notes/build.txt)" 2
  fi
  local environment=()
  while [ $# -gt 0 ]; do environment+=(-e "$1"); shift; done
  name="hive-cutter-$$-$RANDOM$RANDOM"
  trap 'stopped '"$name" TERM INT HUP
  MSYS_NO_PATHCONV=1 "$docker" run --pull=never --rm -i --init --name "$name" --read-only --tmpfs /tmp:rw,exec,size=1g \
    --pids-limit 4096 --cpus "$cpus" --memory "$memory" --memory-swap "$memory" --user 65534:65534 --cap-drop ALL \
    --security-opt no-new-privileges -e HOME=/tmp -e PROJECT="$project" -e HIVE_REPOSITORY="$HIVE_REPOSITORY" -e HIVE_COMMIT="$hive_commit" -e LIMIT="$seconds" \
    ${environment[@]+"${environment[@]}"} -w /tmp "$image" \
    sh -c 'mkdir /tmp/in && head -c 50331648 | tar -x -f - -C /tmp/in && exec sh /tmp/in/run.sh' \
    < "$work/in.tar" > "$out" 2> "$err" &
  pid=$! elapsed=0
  while kill -0 "$pid" 2>/dev/null && [ "$elapsed" -lt "$seconds" ]; do
    [ $((elapsed % 10)) != 0 ] || touch -c "$lock" 2>/dev/null  # (this call lives: its lock's time made now)
    if [ "$elapsed" = 0 ]; then for q_ in 0.02 0.03 0.05 0.1 0.1 0.15 0.15 0.2 0.2; do kill -0 "$pid" 2>/dev/null || break; sleep "$q_"; done; else sleep 1; fi  # (the first second in nine looks, the soonest first)
    elapsed=$((elapsed + 1))
  done
  if kill -0 "$pid" 2>/dev/null; then
    stop_it "$name" < /dev/null > /dev/null 2>&1
    kill "$pid" 2>/dev/null
    wait "$pid" 2>/dev/null
    line CANNOT "" "the container ran out of its $seconds seconds and was killed" 4
  fi
  wait "$pid"; code=$?
  trap 'stopped ""' TERM INT HUP
  case "$code" in
    13) line CANNOT "" "a clone in the container failed (what it said: $err)" 3 ;;
    14) line CANNOT "" "a step in the container ran out of its time" 4 ;;
  esac
}

# The container's common start: the hive at the commit, the project, and its state, each taken afresh from GitHub.
START='set -u
bounded() { timeout -k 10 "$LIMIT" "$@"; code=$?; [ "$code" != 124 ] && [ "$code" != 137 ] || exit 14; return "$code"; }
hive() { bounded python3 -I /tmp/hive/tools/hive/hive.py "$@"; }
bounded git clone --quiet "https://github.com/$HIVE_REPOSITORY" /tmp/hive && git -C /tmp/hive checkout --quiet --detach "$HIVE_COMMIT" || exit 13
bounded git clone --quiet "https://github.com/$PROJECT" /tmp/repo || exit 13
bounded git clone --quiet --depth 1 --branch hive-state "https://github.com/$PROJECT" /tmp/state || exit 13
cd /tmp/repo'

# check's and publish's gate: the proposal (and backlog) in /tmp/in, cut-check's lines, then « == <its exit code> »; between
# the two, « == PUBLISHED » where cut-check ended on a task's own fault and ends on the same line given the published tasks (and
# backlog, when one is proposed) in place of the proposal's: the fault is then in a published line.
CHECK="$START"'
set -- --project "$PROJECT" --repo . --state /tmp/state --proposal /tmp/in/proposal.jsonl
[ ! -f /tmp/in/backlog.jsonl ] || set -- "$@" --backlog /tmp/in/backlog.jsonl
for id in ${FAILING:-}; do set -- "$@" --failing "$id"; done
hive cut-check "$@" > /tmp/gate.txt 2>&1; ended=$?
head -c 4194304 /tmp/gate.txt; echo
if [ "$ended" != 0 ] && grep -q "^hive: task " /tmp/gate.txt; then
  git cat-file blob HEAD:hive/tasks.jsonl > /tmp/published.jsonl
  set -- --project "$PROJECT" --repo . --state /tmp/state --proposal /tmp/published.jsonl
  if [ -f /tmp/in/backlog.jsonl ] && git cat-file blob HEAD:hive/backlog.jsonl > /tmp/planned.jsonl 2> /dev/null; then
    set -- "$@" --backlog /tmp/planned.jsonl
  fi
  hive cut-check "$@" > /tmp/published.txt 2>&1
  ! grep -q -x -F -e "$(grep "^hive: task " /tmp/gate.txt)" /tmp/published.txt || echo "== PUBLISHED"
fi
echo "== $ended"'

gate() {  # gate OUT: cut-check run on $work/in (with the architect's --failing); sets checked (its CHECKED line), passed_new,
  # passed_closed and passed_planned (its PASSED line's counts), or ends: REFUSED lines printed, exit 1
  local out="$1" said ending got told
  tool "$CHECK" "$out" "$notes/gate.err" "FAILING=$failing"
  [ "$code" = 0 ] || line CANNOT "" "the container ended with $code (what it said: $notes/gate.err)" 2
  # (a plan written apart, gate_spared: how many lines it adds is no matter, and all else is; what is spared is not said either)
  said="$(grep -a -E '^(PASSED|CHECKED|REFUSED) ' "$out" | grep -a -v -E "${gate_spared:-^\$}" | head -n 200)"
  ending="$(grep -a -E '^== [0-9]{1,3}$' "$out" | tail -n 1)"
  [ -n "$ending" ] || line CANNOT "" "the gate did not end (what the container said: $notes/gate.err)" 2
  # (the tool's own error line, « hive: <its sentence> », printable and bounded by it: a proposal that does not read is the
  # cutter's to mend, as a refusal is, and so are a proposed backlog that does not and a proposed task whose goal or links
  # are none the hive takes; any other is not. cut-check says the same words of a published line, which every
  # proposal carries: « == PUBLISHED » (CHECK) then says so, and no mend of the proposal changes it)
  # (the length in bash, not in the pattern: macOS's grep takes no repetition above 255)
  # (each of its refusals spared: no fault, and its last words, « hive: the proposal is refused », are none either)
  if [ -n "${gate_spared:-}" ] && grep -q -a '^REFUSED ' "$out" && ! printf '%s\n' "$said" | grep -q '^REFUSED '; then return 0; fi
  told="$(grep -a -E '^hive: [ -~]+$' "$out" | awk 'length($0) <= 426' | tail -n 1)"
  if [ "$ending" != "== 0" ] && ! printf '%s\n' "$said" | grep -q '^REFUSED ' && [ -n "$told" ]; then
    printf '%s\n' "$told"
    case "$told" in
      "hive: the proposal"*) line REFUSED "" "the gate cannot read the proposal: mend it${gate_hint:-}" 1 ;;  # (its lines, as tasks_of reads them)
      "hive: the backlog"*) line REFUSED "" "the gate cannot read the proposed backlog: mend it${gate_hint:-}" 1 ;;
      "hive: task "*)
        grep -a -q -x '== PUBLISHED' "$out" \
          || line REFUSED "" "a proposed task's goal or links are none the hive takes: mend the task the line above names" 1
        line CANNOT "" "the gate could not be run: a published line of the tasks or the backlog is at fault (hive.py's line above says how), and the architect mends it" 2 ;;
      *) line CANNOT "" "the gate could not be run: its line above says why" 2 ;;
    esac
  fi
  if printf '%s\n' "$said" | grep -q '^REFUSED '; then
    printf '%s\n' "$said" | grep '^REFUSED ' | tr -c '\n -~' '?'
    line REFUSED "" "the gate refuses the proposal: mend the lines it names${gate_hint:-}" 1
  fi
  got="$(printf '%s\n' "$said" | grep -c -E '^CHECKED ' || true)"
  [ "$ending" = "== 0" ] && [ "$got" = 1 ] && printf '%s\n' "$said" | grep -q '^PASSED ' \
    || line CANNOT "" "the gate neither passed nor refused the proposal (what the container said: $notes/gate.err)" 2
  checked="$(printf '%s\n' "$said" | grep -E '^CHECKED ')"
  local shape='^CHECKED [0-9a-f]{64} against [0-9a-f]{40}(; backlog [0-9a-f]{64})?(; shown to fail at the tip[^;]+){0,3}$'  # (no count above 255: Git Bash takes none)
  [ "${#checked}" -le 4400 ] && [[ "$checked" =~ $shape ]] || line CANNOT "" "the gate's CHECKED line is not of the shape cut-check prints" 2
  passed="$(printf '%s\n' "$said" | grep -E '^PASSED ')"
  shape='^PASSED ([0-9]{1,6}) new, ([0-9]{1,6}) closed; [ -~]+$'
  [ "${#passed}" -le 400 ] && [[ "$passed" =~ $shape ]] \
    || line CANNOT "" "the gate's PASSED line is not of the shape cut-check prints" 2
  passed_new="${BASH_REMATCH[1]}" passed_closed="${BASH_REMATCH[2]}" passed_planned=0
  # (the lines the backlog adds, which the gate counts and bounds, said when a backlog was given)
  if [[ "$passed" =~ \;\ backlog:\ ([0-9]{1,6})\ planned, ]]; then passed_planned="${BASH_REMATCH[1]}"; fi
}

held_to() {  # held_to CHECKED: the line names the very bytes of $work/in (the proposal's SHA-256, and the backlog's, or none)
  local tasks backlog_sum
  tasks="$(digest "$work/in/proposal.jsonl")" || line CANNOT "" "the proposal's SHA-256 could not be made" 2
  [ "${1:8:64}" = "$tasks" ] || line CANNOT "" "the gate checked other bytes than the proposal's" 2
  if [ -f "$work/in/backlog.jsonl" ]; then
    backlog_sum="$(digest "$work/in/backlog.jsonl")" || line CANNOT "" "the backlog's SHA-256 could not be made" 2
    # (« CHECKED <64> against <40> » is 121 characters; the backlog's part, when there is one, comes next, whole)
    [ "${1:121:10}" = "; backlog " ] && [ "${1:131:64}" = "$backlog_sum" ] \
      || line CANNOT "" "the gate checked other bytes than the backlog's" 2
  else
    [ "${1:121:10}" != "; backlog " ] || line CANNOT "" "the gate names a backlog that was not given" 2
  fi
}

mkdir "$work/in" || line CANNOT "" "no room for the container's input" 2

if [ "$COMMAND" = read ]; then
  READ="$START"'
mkdir /tmp/out
hive tally --project "$PROJECT" --repo . --state /tmp/state --measured /tmp/out/measured.txt > /tmp/out/tally.json 2> /dev/null; echo "tally $?" >> /tmp/out/codes.txt
hive outline --project "$PROJECT" --repo . > /tmp/out/outline.jsonl 2> /dev/null; echo "outline $?" >> /tmp/out/codes.txt
hive cut --project "$PROJECT" --repo . --state /tmp/state --out /tmp/out/proposal.jsonl > /tmp/out/cut.json 2> /dev/null; echo "cut $?" >> /tmp/out/codes.txt
for file in proposal.jsonl measured.txt; do [ -f "/tmp/out/$file" ] || : > "/tmp/out/$file"; done
hive doctor --project "$PROJECT" --repo . > /tmp/out/doctor.txt 2> /dev/null; echo "doctor $?" >> /tmp/out/codes.txt
for file in charter.md backlog.jsonl project.json; do
  git cat-file -e "HEAD:hive/$file" 2> /dev/null || continue
  git cat-file blob "HEAD:hive/$file" > "/tmp/out/$file" 2> /dev/null || rm -f "/tmp/out/$file"
done
named="$(printf "%s" "$HIVE_REPOSITORY" | sed "s/[.]/[.]/g")"  # (the hive this container took, a dot of its name a dot alone)
pins="$(git grep -h -o -i -E "(^|[^A-Za-z0-9_.-])$named/\.github/workflows/[A-Za-z0-9._-]+@[0-9a-f]{40}" HEAD -- .github/workflows 2> /dev/null | sed "s/.*@//" | sort -u)"
probes=no
case "$pins" in ""|*[!0-9a-f]*) ;; *) git -C /tmp/hive merge-base --is-ancestor 776c20b8e1fb5f3765cfea74a0350d93680d299b "$pins" 2> /dev/null && probes=yes ;; esac
echo "$probes" > /tmp/out/probes.txt
set --
for file in charter.md backlog.jsonl project.json; do [ ! -f "/tmp/out/$file" ] || set -- "$@" "$file"; done
tar -c -f - -C /tmp/out "$@" tally.json measured.txt outline.jsonl cut.json proposal.jsonl doctor.txt codes.txt probes.txt | head -c '"$STREAM_BYTES"
  tool "$READ" "$work/read.tar" "$notes/read.err"
  [ "$code" = 0 ] || line CANNOT "" "the container ended with $code" 2
  [ "$(wc -c < "$work/read.tar" | tr -d ' ')" -lt "$STREAM_BYTES" ] || line CANNOT "" "the container's answer is larger than the cutter reads" 2
  rm -rf "$notes/read" "$notes/written" && mkdir "$work/read" || line CANNOT "" "$notes/read could not be made again" 2
  listed="$(tar -t -f "$work/read.tar" 2>/dev/null)" || line CANNOT "" "the container's answer does not read as a tar" 2
  for file in charter.md backlog.jsonl project.json tally.json measured.txt outline.jsonl cut.json proposal.jsonl doctor.txt codes.txt probes.txt; do
    # (the published branch's charter, backlog and project file, each where it holds one: absent here, absent there)
    case "$file" in charter.md|backlog.jsonl|project.json) printf '%s\n' "$listed" | grep -q -x -F "$file" || continue ;; esac
    # Each file by its name alone, its bytes to a file this script names (tar -O): nothing the answer holds makes a link,
    # a folder or a name on this machine.
    tar -x -O -f "$work/read.tar" "$file" > "$work/read/$file" 2>/dev/null || line CANNOT "" "the container's answer lacks $file" 2
  done
  grep -q -x -E 'yes|no' "$work/read/probes.txt" && [ "$(wc -l < "$work/read/probes.txt" | tr -d ' ')" = 1 ] \
    || line CANNOT "" "the container's answer is not of the shape it writes" 2
  grep -q -x -E '(tally|outline|cut|doctor) [0-9]{1,3}' "$work/read/codes.txt" && [ "$(grep -c . "$work/read/codes.txt")" = 4 ] \
    && ! grep -q -v -x -E '(tally|outline|cut|doctor) [0-9]{1,3}' "$work/read/codes.txt" \
    || line CANNOT "" "the container's answer is not of the shape it writes" 2
  mv "$work/read" "$notes/read" || line CANNOT "" "$notes/read could not be written" 2
  fields=""
  while read -r step ended; do fields="$fields${fields:+ }$step=$ended"; done < "$notes/read/codes.txt"
  line READ "$fields" "written to $notes/read/ (each command's exit code before it; the doctor's 1: a MISSING or WRONG line of doctor.txt, the architect's to mend, MISSING tasks by this cut)" 0
fi

if [ "$COMMAND" = write ]; then
  gate_hint=" in your drafts (the files written: $notes/written/); where it names a published line you did not touch, the last read is old: cutter.sh read, then this again"
  # (the files are this machine's own, those the last read left: no clone, no state; the hive's tool at this clone's commit, sent with them)
  [ -f "$notes/read/proposal.jsonl" ] && [ ! -L "$notes/read" ] || line CANNOT "" "no $notes/read/proposal.jsonl: cutter.sh read first" 2
  grep -q -x 'cut 0' "$notes/read/codes.txt" 2> /dev/null \
    || line CANNOT "" "the last read's deterministic cut did not end well ($notes/read/codes.txt): there is no tasks file to write on" 2
  copy_in "$notes/read/proposal.jsonl" listed.jsonl
  [ ! -f "$notes/read/backlog.jsonl" ] || copy_in "$notes/read/backlog.jsonl" planned.jsonl
  [ -z "$tasks" ] || copy_in "$tasks" tasks.json
  [ -z "$plan" ] || copy_in "$plan" lines.json
  for file in hive.py address; do  # (the tool reads the hive's address beside it)
    git -C "$here" show "$hive_commit:tools/hive/$file" > "$work/in/$file" 2>/dev/null || line CANNOT "" "the hive's clone holds no tools/hive/$file" 2
  done
  WRITE='set -u
mkdir /tmp/out
set -- --proposal /tmp/in/listed.jsonl --out /tmp/out
[ ! -f /tmp/in/planned.jsonl ] || set -- "$@" --backlog /tmp/in/planned.jsonl
[ ! -f /tmp/in/tasks.json ] || set -- "$@" --tasks /tmp/in/tasks.json
[ ! -f /tmp/in/lines.json ] || set -- "$@" --lines /tmp/in/lines.json
for id in ${CLOSING:-}; do set -- "$@" --close "$id"; done
timeout -k 10 "$LIMIT" python3 -I /tmp/in/hive.py cut-write "$@" > /tmp/out/said.txt 2>&1; echo "$?" > /tmp/out/code.txt
tar -c -f - -C /tmp/out . | head -c '"$STREAM_BYTES"
  tool "$WRITE" "$work/written.tar" "$notes/write.err" "CLOSING=$closing"
  [ "$code" = 0 ] || line CANNOT "" "the container ended with $code (what it said: $notes/write.err)" 2
  [ "$(wc -c < "$work/written.tar" | tr -d ' ')" -lt "$STREAM_BYTES" ] || line CANNOT "" "the container's answer is larger than the cutter reads" 2
  rm -rf "$work/in" && mkdir "$work/in" "$work/written" || line CANNOT "" "no room for the container's input" 2
  for file in code.txt said.txt; do
    tar -x -O -f "$work/written.tar" "./$file" > "$work/$file" 2>/dev/null || line CANNOT "" "the container's answer lacks $file" 2
  done
  if [ "$(head -c 10 "$work/code.txt")" != 0 ]; then
    told="$(grep -a -E '^hive: ' "$work/said.txt" | tail -n 1 | tr -c '\n -~' '?' | cut -c1-400)"
    [ -n "$told" ] || line CANNOT "" "hive.py cut-write ended with no word: $(tail -n 1 "$work/said.txt" | tr -c ' -~' ' ' | cut -c1-200)" 2
    printf '%s\n' "$told"
    line REFUSED "" "nothing is written: mend what the line above names" 1
  fi
  for file in proposal.jsonl ${plan:+backlog.jsonl}; do
    tar -x -O -f "$work/written.tar" "./$file" > "$work/written/$file" 2>/dev/null || line CANNOT "" "the container's answer lacks $file" 2
    cp "$work/written/$file" "$work/in/$file" || line CANNOT "" "no room for the gate's input" 2
  done
  [ -z "$apart" ] || : > "$work/written/apart" || line CANNOT "" "no room for what is written" 2
  # (left there whatever the gate says: publish asks it again)
  mv "$work/written" "$notes/written" || line CANNOT "" "$notes/written could not be written" 2
  tr -c '\n -~' '?' < "$work/said.txt"
  if [ -n "$apart" ]; then  # (the plan's lines held once, beside the tasks they may name; then the tasks alone, as they will be published)
    gate_spared='^REFUSED ([0-9]+ lines are added to the backlog: |[a-z0-9-]+: a new id is at most [0-9]+ above the highest )'  # (how many, and the ids so many lines take)
    gate "$work/plan.out"
    gate_spared=""
    rm -f "$work/in/backlog.jsonl"
  fi
  gate "$work/check.out"
  held_to "$checked"
  printf '%s\n%s\n' "$passed" "$checked" | tr -c '\n -~' '?'
  [ -z "$apart" ] || [ "$passed_new$passed_closed" != 00 ] \
    || line PASSED "" "no task is new or closed: publish no cut; the plan the gate passes, $notes/written/backlog.jsonl, goes by a pull request of its own, before the next cut" 0
  [ -z "$apart" ] || line PASSED "" "the gate passes the tasks written in $notes/written/: cutter.sh publish with --message alone publishes them; the plan, backlog.jsonl there, goes by a pull request of its own, before the next cut" 0
  line PASSED "" "the gate passes what is written in $notes/written/: cutter.sh publish with --message alone publishes it" 0
fi

if [ "$COMMAND" = check ]; then
  copy_in "$proposal" proposal.jsonl
  [ -z "$backlog" ] || copy_in "$backlog" backlog.jsonl
  gate "$work/check.out"
  held_to "$checked"
  printf '%s\n%s\n' "$passed" "$checked" | tr -c '\n -~' '?'
  line PASSED "" "the gate passes the proposal: cutter.sh publish with the same files publishes it" 0
fi

# publish and merge: gh, signed in as the architect's account, and the project's two branches.
gh="$(command -v gh)" || line CANNOT "" "gh is not on this PATH: install GitHub's gh and sign it in as the architect's account" 2
case "$gh" in /*|[A-Za-z]:*) ;; *) line CANNOT "" "gh is not found at a whole path on this PATH" 2 ;; esac
case "$gh" in *[\"\\\$\`]*) line CANNOT "" "gh's path holds a quote, a backslash, a dollar or a backquote: git could not call it as its credential helper" 2 ;; esac
now="$(date -u +%s)"
[[ "$now" =~ ^[0-9]{9,11}$ ]] || line CANNOT "" "this machine's date does not give the time" 2
# The bound on each question to GitHub: bounded_group, as for Docker's (gh, and what it started, killed past GH_SECONDS: a
# question that hangs blocks no tick)
GH_SECONDS=120
github() {  # github VAR ARG…: gh api ARG…, bounded (GH_SECONDS); its answer in VAR, what gh said on its error stream apart in
  # GITHUB_SAID (each line marked, then gh's own exit code: a notice of gh's never reads as the answer), and gh's exit code
  # (124 past its time). As tools/hive/publish.sh's.
  # (a waiting call of this script, --wait, started this one, and it or the shell it was started from is gone, stopped: nothing more
  # is asked nor done. That shell too: on Windows, an assistant's tool that stops its background task ends the shell it began, and
  # leaves the scripts that shell runs going. Started by no shell of Git Bash's, it has 1 for one, which says nothing.)
  local both_ one_ out_="" err_="" code_="" waits_
  # (another account's, as root's under sudo, is not permitted to this one: it lives. 5: this end's alone)
  for waits_ in ${HIVE_WAITING:-}; do
    [ "$waits_" -le 1 ] || kill -0 "$waits_" 2> /dev/null || case "$(LC_ALL=C; kill -0 "$waits_" 2>&1)" in *"not permitted"*) ;; *) exit 5 ;; esac
  done
  both_="$( { bounded_group "$GH_SECONDS" "$gh" api "${@:2}" < /dev/null 2>&3 3>&- | awk '{ print "O" $0 }'; echo "S${PIPESTATUS[0]}"; } \
             3> >(awk '{ print "E" $0 }') )"
  while IFS= read -r one_; do
    case "$one_" in O*) out_="$out_${out_:+$'\n'}${one_#O}" ;; E*) err_="$err_ ${one_#E}" ;; S*) code_="${one_#S}" ;; esac
  done <<< "$both_"
  while [[ "$out_" == *$'\n' ]]; do out_="${out_%$'\n'}"; done  # (as $(…) gives an answer: no newline at its end)
  printf -v "$1" '%s' "$out_"
  GITHUB_SAID="$err_"
  return "${code_:-1}"
}
unanswered() {  # unanswered FIELDS HINT: a question GitHub did not answer (github's last): CANNOT (2) when GitHub refused it
  # plainly (HTTP 4xx, but a rate limit, 408 or 429), else WAIT (11), nothing done: its time ran out, GitHub or the network
  # failed, and the next call asks again (never a failure told for good)
  case "$GITHUB_SAID" in
    *[Rr]"ate limit"*|*"HTTP 408"*|*"HTTP 429"*) ;;
    *"HTTP 4"[0-9][0-9]*) line CANNOT "$1" "$2" 2 ;;
  esac
  case " $1" in *" state="*) ;; *) set -- "$1${1:+ }state=unanswered" "$2" ;; esac
  line WAIT "$1" "GitHub did not answer now: nothing done; call again at the next tick" 11
}
ask() {  # ask VAR WHAT PATH [JQ]: one question to GitHub's API by gh (GET); its answer in VAR, or the line CANNOT or WAIT
  if [ $# -ge 4 ]; then github "$1" --method GET "$3" --jq "$4"; else github "$1" --method GET "$3"; fi \
    || unanswered "asked=$2" "GitHub's API refused the question (is gh signed in? gh auth status)"
}
branch_name() {
  [[ "$1" =~ ^[A-Za-z0-9._][A-Za-z0-9._/-]{0,199}$ && "$1" != *..* && "$1" != */ && "$1" != *//* ]]
}
ask published repository "repos/$project" '"\(.default_branch) \(.permissions.push)"'
can_push="${published#* }" published="${published%% *}"
# The account gh answers as: the cut's pull request is the one it opened, and its checks the runs it started. It may push to
# the project: a session that took the machine's other account, its gh config not passed on, wrote nothing as the architect
# (GitHub says so of the account asking, in the repository's answer).
said_user=""
github login --method GET user --jq .login || { login="" said_user="${GITHUB_SAID:- }"; }
[[ "$login" =~ ^[A-Za-z0-9]([A-Za-z0-9-]{0,37}[A-Za-z0-9])?$ ]] || login=""
if [ "$can_push" != true ]; then
  shown="${login:-an account GitHub did not name}"
  line CANNOT "account=$shown" "gh answers as $shown, which cannot push to $project: every write here would be refused, or made as the wrong account (the config's gh_config_dir; gh auth status)" 2
fi
if [ -z "$login" ]; then
  [ -z "$said_user" ] || { GITHUB_SAID="$said_user"; unanswered "asked=user" "gh does not say which account it is signed in as"; }
  line CANNOT "asked=user" "gh's login is not of GitHub's shape" 2
fi
me="$(printf '%s' "$login" | tr '[:upper:]' '[:lower:]')"  # (as GitHub's answers name it, in any case of its letters)
# (the routine's own pull request: opened by that account; as jq reads a pull request of GitHub's answers)
MINE_JQ="((.user.login // \"\") | ascii_downcase) == \"$me\""
branch_name "$published" || line CANNOT "asked=repository" "the published branch's name is not of a shape this script reads" 2
ask published_tip branch "repos/$project/branches/$published" .commit.sha
[[ "$published_tip" =~ ^[0-9a-f]{40}$ ]] || line CANNOT "asked=branch" "a branch's commit of a shape this script does not read" 2

# « <number> <commit> »: the cut's pull request this script opened, while it is open; « pending <commit> » from the push of
# its branch until GitHub names its pull request (a call stopped between the two: merge finds it by its branch).
pull_file="$notes/pull"
failing_file="$notes/failing"  # « <commit> <id> <id>… »: the architect's --failing given to publish for that cut's commit
read_pull() {  # sets pull and head from the file, or leaves them empty
  pull="" head=""
  [ -e "$pull_file" ] || return 0
  [ -f "$pull_file" ] && [ ! -L "$pull_file" ] || line CANNOT "" "$pull_file is not a plain file" 2
  local said
  said="$(head -c 100 "$pull_file")"
  [[ "$said" =~ ^([1-9][0-9]{0,9}|pending)\ ([0-9a-f]{40})$ ]] || line CANNOT "" "$pull_file is not of the shape this script writes" 2
  pull="${BASH_REMATCH[1]}" head="${BASH_REMATCH[2]}"
}
bounded() {  # bounded SECONDS COMMAND…: the command, killed past SECONDS (a fetch or a push that hangs blocks no later call)
  local seconds_="$1" pid_ waited_=0 q_
  shift
  "$@" < /dev/null &
  pid_=$!
  while kill -0 "$pid_" 2>/dev/null && [ "$waited_" -lt "$seconds_" ]; do
    [ $((waited_ % 10)) != 0 ] || touch -c "$lock" 2>/dev/null  # (this call lives: its lock's time made now)
    if [ "$waited_" = 0 ]; then for q_ in 0.02 0.03 0.05 0.1 0.1 0.15 0.15 0.2 0.2; do kill -0 "$pid_" 2>/dev/null || break; sleep "$q_"; done; else sleep 1; fi  # (the first second in nine looks, the soonest first)
    waited_=$((waited_ + 1))
  done
  if kill -0 "$pid_" 2>/dev/null; then kill "$pid_" 2>/dev/null; wait "$pid_" 2>/dev/null; return 124; fi
  wait "$pid_"
}
read_pull

if [ "$COMMAND" = publish ]; then
  [ -z "$pull" ] || line WAIT "pr=$pull commit=$head state=open" "a cut's pull request is open: cutter.sh merge steps it first (one cut at a time)" 11
  if [ -z "$proposal" ]; then
    [ -f "$notes/written/proposal.jsonl" ] && [ ! -L "$notes/written" ] || refused "no --proposal, and no files of cutter.sh write's in $notes/written"
    proposal="$notes/written/proposal.jsonl"
    [ ! -f "$notes/written/backlog.jsonl" ] || [ -e "$notes/written/apart" ] || backlog="$notes/written/backlog.jsonl"
  fi
  copy_in "$proposal" proposal.jsonl
  [ -z "$backlog" ] || copy_in "$backlog" backlog.jsonl
  # The message: the cutter's own words, plain ASCII, its title « Tasks: … », and no line of the hive's markers.
  [ -f "$message" ] && [ ! -L "$message" ] || refused "--message: not a plain file"
  head -c $((MESSAGE_BYTES + 1)) < "$message" > "$work/message.txt" || line CANNOT "" "the message could not be read" 2
  [ "$(wc -c < "$work/message.txt" | tr -d ' ')" -le "$MESSAGE_BYTES" ] || refused "--message: longer than $MESSAGE_BYTES bytes"
  # (counted by tr, not grep: Git Bash's grep does not see a CR, as its first run on Windows showed)
  [ "$(tr -cd '\r' < "$work/message.txt" | wc -c | tr -d ' ')" = 0 ] || refused "--message: its lines end with CR LF (as Windows writes them): save it with LF alone"
  [ "$(tr -d ' -~\n' < "$work/message.txt" | wc -c | tr -d ' ')" = 0 ] || refused "--message: a byte that is not printable ASCII (or a line's end)"
  title="$(head -n 1 "$work/message.txt")"
  [[ "$title" =~ ^Tasks:\ [0-9]{1,4}\ new,\ [0-9]{1,4}\ closed(\;\ backlog:\ [0-9]{1,4}\ planned)?$ ]] \
    || refused "--message: its first line is « Tasks: <n> new, <m> closed » (then « ; backlog: <k> planned »), as the cutter's guide says"
  [ "$(sed -n 2p "$work/message.txt")" = "" ] || refused "--message: its second line is empty (the title is one line)"
  ! grep -q -i -E '^[[:space:]]*hive-' "$work/message.txt" || refused "--message: a line beginning with « Hive- » is the hive's own marker"
  ! grep -q -E '@|#[0-9]' "$work/message.txt" || refused "--message: no « @ » and no « #<number> » (GitHub would notify an account or link an issue)"
  # (GitHub starts no check on a commit that says so in its message, and the pull request would wait for them for ever)
  ! grep -q -i -E '\[(skip ci|ci skip|no ci|skip actions|actions skip)\]|^[[:space:]]*skip-checks:' "$work/message.txt" \
    || refused "--message: no « [skip ci] » nor another of its words (GitHub would run no check on the cut)"
  gate "$work/check.out"
  held_to "$checked"
  expected="Tasks: $passed_new new, $passed_closed closed"
  [ "$passed_planned" = 0 ] || expected="$expected; backlog: $passed_planned planned"
  [ "$title" = "$expected" ] \
    || refused "--message: its title says other counts than the gate's (« $expected »: PASSED $passed_new new, $passed_closed closed, $passed_planned planned in the backlog)"
  commit="${checked#* against }"; commit="${commit:0:40}"
  [ "$commit" = "$published_tip" ] || line WAIT "commit=$commit published=$published_tip state=moved" "the published branch moved since the gate read it: run the cutter again" 11
  # The commit, made here with git's plumbing in a bare clone of this script's own: the published commit alone fetched (its
  # tree), the two files' copies written as blobs (no filter: their very bytes), one commit whose one parent is that commit.
  bare="$notes/project.git"
  [ ! -L "$bare" ] || refused "$bare is a link"
  [ -d "$bare" ] || git init --quiet --bare "$bare" || line CANNOT "" "$bare could not be made" 2
  in_bare() { git --git-dir="$bare" "$@"; }
  bounded 600 git --git-dir="$bare" fetch --quiet --no-tags --depth 1 "https://github.com/$project" "+refs/heads/$published:refs/hive/published" \
    || line CANNOT "" "git could not fetch the published branch (in ten minutes)" 2
  [ "$(in_bare rev-parse --verify --quiet 'refs/hive/published^{commit}')" = "$commit" ] \
    || line WAIT "commit=$commit state=moved" "the published branch moved since the gate read it: run the cutter again" 11
  index="$work/index"
  GIT_INDEX_FILE="$index" in_bare read-tree "$commit" || line CANNOT "" "git could not read the published commit's tree" 2
  for pair in "proposal.jsonl:hive/tasks.jsonl" "backlog.jsonl:hive/backlog.jsonl"; do
    [ -f "$work/in/${pair%%:*}" ] || continue
    blob="$(in_bare hash-object -w --no-filters "$work/in/${pair%%:*}")" && [[ "$blob" =~ ^[0-9a-f]{40}$ ]] \
      && GIT_INDEX_FILE="$index" in_bare update-index --add --cacheinfo "100644,$blob,${pair#*:}" \
      || line CANNOT "" "git could not write ${pair#*:}" 2
  done
  tree="$(GIT_INDEX_FILE="$index" in_bare write-tree)" && [[ "$tree" =~ ^[0-9a-f]{40}$ ]] || line CANNOT "" "git could not write the tree" 2
  [ "$tree" != "$(in_bare rev-parse "$commit^{tree}")" ] || line DONE "commit=$commit" "the proposal changes nothing that is published: nothing to publish" 0
  cut="$(in_bare -c "user.name=$login" -c "user.email=$login@users.noreply.github.com" commit-tree "$tree" -p "$commit" -F "$work/message.txt")" \
    && [[ "$cut" =~ ^[0-9a-f]{40}$ ]] || line CANNOT "" "git could not make the commit" 2
  # Held to what was checked: one parent, the published commit; the two files alone changed; their bytes the gate's.
  [ "$(in_bare rev-list --parents --max-count=1 "$cut")" = "$cut $commit" ] || line CANNOT "" "the commit does not rest on the published commit alone" 2
  in_bare diff-tree --no-renames --name-only -r "$commit" "$cut" > "$work/changed" || line CANNOT "" "git could not list the commit's files" 2
  ! grep -q -v -x -E 'hive/(tasks|backlog)\.jsonl' "$work/changed" || line CANNOT "" "the commit changes a file beyond the two" 2
  in_bare cat-file blob "$cut:hive/tasks.jsonl" > "$work/committed" && [ "$(digest "$work/committed")" = "${checked:8:64}" ] \
    || line CANNOT "" "the commit's tasks file is not the bytes the gate checked" 2
  if [ -f "$work/in/backlog.jsonl" ]; then
    in_bare cat-file blob "$cut:hive/backlog.jsonl" > "$work/committed" && [ "$(digest "$work/committed")" = "${checked:131:64}" ] \
      || line CANNOT "" "the commit's backlog is not the bytes the gate checked" 2
  fi
  # The gate again, on the state taken again (a deal made since): the same CHECKED line, or nothing is pushed.
  first="$checked"
  gate "$work/again.out"
  [ "$checked" = "$first" ] || line WAIT "commit=$commit state=again" "the gate's second reading differs from the first (the published branch or the state moved): run the cutter again" 11
  still_ours
  # The architect's word, for merge to hold the cut to the gate with it once more: « <the cut's commit> <ids> », or none.
  rm -f "$failing_file"
  [ -z "$failing" ] || printf '%s %s\n' "$cut" "$failing" > "$failing_file" || line CANNOT "commit=$cut" "$failing_file could not be written" 2
  printf 'pending %s\n' "$cut" > "$pull_file" || line CANNOT "commit=$cut" "$pull_file could not be written" 2
  # (git pushes with gh's own account, the one that opens and merges the pull request: never another credential of the machine)
  if ! bounded 600 git --git-dir="$bare" -c credential.helper= -c "credential.helper=!\"$gh\" auth git-credential" \
      push --quiet "https://github.com/$project" "$cut:refs/heads/cutter/$cut"; then
    # Did it land? Only GitHub knows (a push past its time may have): pending is kept unless GitHub says there is no branch.
    github landed --method GET "repos/$project/branches/cutter/$cut" --jq .commit.sha || landed="$GITHUB_SAID"
    case "$landed" in
      "$cut") line CANNOT "commit=$cut state=pending" "git's push ended in error but the branch cutter/$cut is on GitHub: cutter.sh merge finds its pull request, or says what to do" 2 ;;
      *"Branch not found"*|*"HTTP 404"*) rm -f "$pull_file"
        line CANNOT "commit=$cut" "git could not push the branch cutter/$cut (gh's account must be able to push to the project; a ruleset may restrict the branch's creation: docs/architect.md, \"Who pushes and merges\")" 2 ;;
      *) line CANNOT "commit=$cut state=pending" "git's push ended in error and GitHub could not say whether the branch landed: cutter.sh merge asks again" 2 ;;
    esac
  fi
  word=""
  [ -z "$failing" ] || word="

The architect's own word (--failing), which the gate prints and cannot check, that these new tasks « correct » fail at the project's tip: $failing."
  body="$(tail -n +2 "$work/message.txt")

Opened by tools/hive/cutter.sh: the cutter's gate (hive.py cut-check) passed these two files twice, the second time on the state taken again, against $commit ($passed). cutter.sh merge holds them to the gate once more and merges this pull request plainly at its commit, once its checks are green and no run of the hive goes.$word"
  still_ours
  github number --method POST "repos/$project/pulls" -f "title=$title" -f "head=cutter/$cut" -f "base=$published" -f "body=$body" --jq .number \
    || line CANNOT "commit=$cut" "GitHub did not open the pull request: cutter.sh merge looks for it, or says what to do" 2
  [[ "$number" =~ ^[1-9][0-9]{0,9}$ ]] || line CANNOT "commit=$cut" "GitHub's answer named no pull request" 2
  printf '%s %s\n' "$number" "$cut" > "$pull_file" || line CANNOT "pr=$number commit=$cut" "$pull_file could not be written" 2
  # (the tasks write left are published, or older than what is: taken away, without which publish takes nothing of that folder; a plan
  # written apart stays there for its own pull request)
  [ ! -d "$notes/written" ] || [ -L "$notes/written" ] || rm -f "$notes/written/proposal.jsonl"
  line OPENED "pr=$number commit=$cut" "cutter.sh merge merges it once its checks are green and no run goes" 0
fi

# merge: one step of the cut's own pull request.
[ -n "$pull" ] || line DONE "" "no cut's pull request open (cutter.sh publish opens one)" 0
forget() { rm -f "$pull_file" "$failing_file"; }
# The architect's word publish was given for this very cut (its commit first on the line), the ids of the hive's shape:
# the gate holds the cut with it once more, as it did twice before the push. Any other line is no word.
if [ -e "$failing_file" ] || [ -L "$failing_file" ]; then
  [ -f "$failing_file" ] && [ ! -L "$failing_file" ] || line CANNOT "" "$failing_file is not a plain file" 2
  said_failing="$(head -c 4096 "$failing_file")"
  [[ "$said_failing" =~ ^([0-9a-f]{40})((\ [a-z0-9]+(-[a-z0-9]+)*-[0-9]{4})+)$ ]] || line CANNOT "" "$failing_file is not of the shape this script writes" 2
  [ "${BASH_REMATCH[1]}" != "$head" ] || failing="${BASH_REMATCH[2]# }"
fi
gone() {  # gone: the cut's branch deleted, or a word that it could not be (a person deletes it)
  github deleted --method DELETE "repos/$project/git/refs/heads/cutter/$head" \
    || printf -v kept ' (its branch cutter/%s could not be deleted: a person deletes it)' "$head"
}
kept=""
if [ "$pull" = pending ]; then  # (a call stopped between the push and GitHub's answer: its pull request found by its branch)
  # (the cut's own: opened by the account gh answers as; another account's open one is a person's to look at, named by its
  # number alone, and the cut stays pending meanwhile; another account's closed one says nothing)
  ask found pulls "repos/$project/pulls?state=all&base=$published&head=$owner:cutter/$head&per_page=100" \
    ".[] | select(((.head.repo.full_name // \"\") | ascii_downcase) == \"$lower\" and .head.ref == \"cutter/$head\" and .head.sha == \"$head\") | \"\(.number) \(if $MINE_JQ then \"own\" else \"other\" end) \(.state)\""
  own_found="" other_found=""
  while read -r number whose state_; do
    [ -n "${number:-}" ] || continue
    [[ "$number" =~ ^[1-9][0-9]{0,9}$ ]] || line CANNOT "asked=pulls" "an answer of a shape this script does not read" 2
    if [ "$whose" = own ]; then [ -n "$own_found" ] || own_found="$number"
    elif [ "$state_" = open ]; then [ -n "$other_found" ] || other_found="$number"; fi
  done <<EOF
$found
EOF
  if [ -z "$own_found" ]; then
    [ -z "$other_found" ] || line PERSON "pr=$other_found commit=$head state=foreign" "a pull request from cutter/$head that another account opened is open: a person looks at it, and closes it for the cut to go on" 10
    # (publish wrote « pending » before its push: only GitHub says whether the branch landed. No answer keeps the cut pending)
    if ! github landed --method GET "repos/$project/branches/cutter/$head" --jq .commit.sha; then
      case "$GITHUB_SAID" in
        *"Branch not found"*|*"HTTP 404"*) forget
          line CLOSED "commit=$head state=no-branch" "GitHub holds no branch cutter/$head and no pull request of the cut's: its push did not land, or its branch was deleted; cut again" 10 ;;
      esac
      unanswered "asked=branch commit=$head" "GitHub's API refused the question (is gh signed in? gh auth status)"
    fi
    forget
    line PERSON "commit=$head state=pending" "its branch cutter/$head is on GitHub and no pull request opened: delete the branch, or open its pull request" 10
  fi
  pull="$own_found"
  printf '%s %s\n' "$pull" "$head" > "$pull_file" || line CANNOT "pr=$pull commit=$head" "$pull_file could not be written" 2
fi

window() {  # status 0 when no run of the caller's workflow plans, records, judges or writes (as tools/hive/publish.sh reads it)
  local runs="" part event id status jobs
  for event in schedule workflow_dispatch push; do  # (the project's own runs alone, as publish.sh asks them)
    ask part runs "repos/$project/actions/workflows/$workflow/runs?branch=$published&event=$event&per_page=20" \
      ".workflow_runs[] | select(((.head_repository.full_name // \"\") | ascii_downcase) == ((.repository.full_name // \"$lower\") | ascii_downcase)) | select(.status != \"completed\") | select(($now - ([.created_at, .run_started_at] | map(select(. != null) | fromdateiso8601) | max // 0)) <= 57600) | \"\(.id) \(.status)\""
    runs+="$part"$'\n'
  done
  while read -r id status; do
    [ -n "${id:-}" ] || continue
    [[ "$id" =~ ^[1-9][0-9]{0,19}$ ]] || return 1
    case "$status" in
      queued|waiting|requested|pending) continue ;;
      in_progress) ;;
      *) return 1 ;;
    esac
    ask jobs jobs "repos/$project/actions/runs/$id/jobs?per_page=100" \
      '[.jobs[] | select(.name == "apply" or (.name | endswith(" / apply"))) | .status] | first // "none"'
    [ "$jobs" = completed ] || return 1
  done <<EOF
$runs
EOF
  return 0
}

ask detail pull "repos/$project/pulls/$pull" \
  "[.state, (.merged | tostring), (.draft | tostring), (.mergeable | tostring), (.mergeable_state // \"unknown\"), .head.sha, .head.ref, ((.head.repo.full_name // \"\") | ascii_downcase), .base.ref, (.changed_files | tostring), (if (($now - (.created_at | fromdateiso8601)) > 3600) then \"old\" else \"young\" end), (if $MINE_JQ then \"own\" else \"other\" end)] | @tsv"
IFS=$'\t' read -r open merged draft mergeable merge_state at ref repo base changed old whose <<EOF
$detail
EOF
if [ "${open:-}" != open ]; then  # (closed or merged, whatever a person did to it: the next cut is made afresh)
  forget
  [ "${merged:-}" = true ] && line DONE "pr=$pull commit=$head" "the cut's pull request is merged" 0
  line PERSON "pr=$pull commit=$head state=closed" "a person closed the cut's pull request: the next cut is made afresh" 10
fi
[ "${at:-}" = "$head" ] && [ "${ref:-}" = "cutter/$head" ] && [ "${repo:-}" = "$lower" ] && [ "${base:-}" = "$published" ] \
  || line PERSON "pr=$pull commit=$head state=moved" "the cut's pull request is no longer the one this script opened: a person merges or closes it" 10
[ "${whose:-}" = own ] \
  || line PERSON "pr=$pull commit=$head state=foreign" "the cut's pull request was opened by another account than the one gh answers as: a person looks at it" 10
[ "$draft" != true ] || line PERSON "pr=$pull commit=$head state=draft" "a person made it a draft" 10
ask files files "repos/$project/pulls/$pull/files?per_page=100" '.[] | "\(.filename)\t\(.previous_filename // "")"'
count="$(printf '%s\n' "$files" | grep -c . || true)"
[[ "$changed" =~ ^[0-9]{1,6}$ ]] && [ "$count" = "$changed" ] && ! printf '%s\n' "$files" | grep -q -v -x -E 'hive/(tasks|backlog)\.jsonl'$'\t' \
  || line PERSON "pr=$pull commit=$head state=person" "it changes a file beyond the tasks and the backlog: a person looks" 10

close_it() {  # close_it STATE HINT: the cut's own pull request closed and its branch deleted (it is made again afresh)
  github closed --method PATCH "repos/$project/pulls/$pull" -f state=closed \
    || unanswered "pr=$pull commit=$head" "GitHub did not close the pull request"
  gone
  forget
  line CLOSED "pr=$pull commit=$head state=$1" "$2$kept" 10
}

# Its checks: the workflow runs this pull request started on its head (from the project's own repository, its branch
# cutter/<commit>, naming this pull request, started by the account gh answers as, whose pull request it is), the latest of
# each workflow, as tools/hive/publish.sh reads them: asked by that account, whose runs alone GitHub then lists.
mine="" full=1
for page in 1 2 3 4 5; do
  ask got checks "repos/$project/actions/runs?head_sha=$head&event=pull_request&branch=cutter/$head&actor=$login&per_page=100&page=$page" \
    "(.workflow_runs | length | tostring), (.workflow_runs[] | select(((.head_repository.full_name // \"\") | ascii_downcase) == \"$lower\" and .head_branch == \"cutter/$head\" and ((.actor.login // \"\") | ascii_downcase) == \"$me\" and any(.pull_requests[]?; .number == $pull)) | \"\(.workflow_id) \(.run_number) \(.status) \(.conclusion // \"none\")\")"
  listed="${got%%$'\n'*}"
  [[ "$listed" =~ ^[0-9]{1,3}$ ]] || line CANNOT "asked=checks pr=$pull" "an answer of a shape this script does not read" 2
  if [ "$got" != "$listed" ]; then mine="$mine${got#*$'\n'}"$'\n'; fi
  if [ "$listed" -lt 100 ]; then full=0; break; fi
done
latest=0 going=0 failed=0 succeeded=0
while read -r wf_id run_no run_status run_end; do
  [ -n "${wf_id:-}" ] || continue
  [[ "$wf_id $run_no $run_status $run_end" =~ ^[0-9]+\ [0-9]+\ [a-z_]+\ [a-z_]+$ ]] || line CANNOT "asked=checks pr=$pull" "an answer of a shape this script does not read" 2
  latest=$((latest + 1))
  if [ "$run_status" != completed ]; then going=$((going + 1))
  else case "$run_end" in success) succeeded=$((succeeded + 1)) ;; neutral|skipped) ;; *) failed=$((failed + 1)) ;; esac; fi
done <<LIST
$(printf '%s' "$mine" | grep . | sort -k1,1n -k2,2nr | awk '!seen[$1]++')
LIST
[ "$full" = 0 ] || line PERSON "pr=$pull commit=$head state=checks-many" "more runs at its commit than this script reads: a person looks" 10
if [ "$latest" = 0 ]; then
  [ "$old" = old ] && line PERSON "pr=$pull commit=$head state=no-check" "no check ran on it in an hour: a person looks" 10
  line WAIT "pr=$pull commit=$head state=checks" "its checks have not begun: call again at the next tick" 11
fi
[ "$going" = 0 ] || line WAIT "pr=$pull commit=$head state=checks" "its checks run: call again at the next tick" 11
[ "$failed" = 0 ] || line PERSON "pr=$pull commit=$head state=check-failed" "a check failed: a person reads its log" 10
[ "$succeeded" -gt 0 ] || line PERSON "pr=$pull commit=$head state=no-success" "no check succeeded (each was skipped or neutral): a person looks" 10
# The checks and statuses of the commit, read as tools/hive/publish.sh reads them: how many go since less than six hours; how many failed,
# and how many ended less than ten minutes ago (where none failed and one ended a moment ago, GitHub's word on the whole may still be the
# one from before).
GOES_JQ="[.check_runs[] | select(.started_at != null) | select(($now - (.started_at | fromdateiso8601)) < 21600)] | length | tostring"
STATUS_GOES_JQ="[.statuses[] | select(.state == \"pending\" and .created_at != null) | select(($now - (.created_at | fromdateiso8601)) < 21600)] | length | tostring"
ENDED_JQ="[([.check_runs[] | select(.conclusion as \$end | [\"success\", \"neutral\", \"skipped\"] | index(\$end) | not)] | length), ([.check_runs[] | select(.completed_at != null) | select(($now - (.completed_at | fromdateiso8601)) < 600)] | length)] | map(tostring) | join(\" \")"
STATUS_ENDED_JQ="[([.statuses[] | select(.state == \"failure\" or .state == \"error\")] | length), ([.statuses[] | select(.state == \"success\" and .updated_at != null) | select(($now - (.updated_at | fromdateiso8601)) < 600)] | length)] | map(tostring) | join(\" \")"
case "$mergeable:$merge_state" in
  *:unstable|*:blocked)
    ask waits checks "repos/$project/commits/$head/check-runs?status=queued&per_page=100" "$GOES_JQ"
    ask runs checks "repos/$project/commits/$head/check-runs?status=in_progress&per_page=100" "$GOES_JQ"
    ask pends checks "repos/$project/commits/$head/status?per_page=100" "$STATUS_GOES_JQ"
    ask ended checks "repos/$project/commits/$head/check-runs?status=completed&per_page=100" "$ENDED_JQ"
    ask closed checks "repos/$project/commits/$head/status?per_page=100" "$STATUS_ENDED_JQ"
    [[ "$waits $runs $pends $ended $closed" =~ ^[0-9]{1,3}(\ [0-9]{1,3}){6}$ ]] || line CANNOT "asked=checks pr=$pull" "an answer of a shape this script does not read" 2
    if [[ "$ended $closed" =~ ^0\ [0-9]+\ 0\ [0-9]+$ ]]; then  # (none failed)
      [ "$waits $runs $pends" = "0 0 0" ] || line WAIT "pr=$pull commit=$head state=checks" "its checks run: call again at the next tick" 11
      [ "$ended $closed" = "0 0 0 0" ] \
        || line WAIT "pr=$pull commit=$head state=mergeable" "a check ended a moment ago, and GitHub's word may be the one from before: call again at the next tick" 11
    fi ;;
esac
case "$mergeable:$merge_state" in
  true:clean|true:has_hooks) ;;
  null:*|*:unknown) line WAIT "pr=$pull commit=$head state=mergeable" "GitHub has not computed whether it merges: call again at the next tick" 11 ;;
  *:behind|*:dirty) ;;  # (the published branch moved: told below, where the cut is made again)
  *) line PERSON "pr=$pull commit=$head state=blocked" "GitHub says it cannot be merged as it stands: a person looks" 10 ;;
esac
# The cut rests on the published commit it was checked against: if the published branch moved, it is made again afresh.
ask parents commit "repos/$project/commits/$head" '[.parents[].sha] | join(" ")'
[[ "$parents" =~ ^[0-9a-f]{40}$ ]] || line PERSON "pr=$pull commit=$head state=parents" "its commit does not rest on one commit: a person looks" 10
[ "$parents" = "$published_tip" ] || close_it stale "the published branch moved since the cut was checked: closed; cut again"
window || line WAIT "pr=$pull commit=$head state=window" "a run of the hive goes: call again at the next tick" 11
[ "$merge" = 1 ] || line READY "pr=$pull commit=$head" "green, mergeable, the window open: call again with --merge to merge it" 10

# The gate once more, on the pull request's own commit, in the container: it must rest on the published tip alone, change
# the two files alone (plain files), and pass the gate against that tip.
AGAIN="$START"'
git cat-file -e "$HEAD_SHA^{commit}" 2>/dev/null || { echo "== ABSENT"; exit 0; }
parent=$(git rev-list --parents --max-count=1 "$HEAD_SHA" | cut -d" " -f2-) || { echo "== BEYOND"; exit 0; }
echo "== PARENT $parent"
changed=$(git diff-tree --no-renames --name-only -r "$parent" "$HEAD_SHA") || { echo "== BEYOND"; exit 0; }
printf "%s\n" "$changed" | grep -q -v -x -E "(hive/(tasks|backlog)\.jsonl)?" && { echo "== BEYOND"; exit 0; }
for name in tasks backlog; do
  mode=$(git ls-tree "$HEAD_SHA" -- "hive/$name.jsonl" | cut -c1-11)
  case "$name:$mode" in tasks:"100644 blob"|backlog:"100644 blob"|backlog:) ;; *) echo "== BEYOND"; exit 0 ;; esac
done
git cat-file blob "$HEAD_SHA:hive/tasks.jsonl" > /tmp/in/proposal.jsonl || { echo "== BEYOND"; exit 0; }
if ! git diff --quiet "$parent" "$HEAD_SHA" -- hive/backlog.jsonl; then
  git cat-file blob "$HEAD_SHA:hive/backlog.jsonl" > /tmp/in/backlog.jsonl || { echo "== BEYOND"; exit 0; }
fi
set -- --project "$PROJECT" --repo . --state /tmp/state --proposal /tmp/in/proposal.jsonl
[ ! -f /tmp/in/backlog.jsonl ] || set -- "$@" --backlog /tmp/in/backlog.jsonl
for id in ${FAILING:-}; do set -- "$@" --failing "$id"; done
hive cut-check "$@" > /tmp/gate.txt 2>&1; ended=$?
head -c 4194304 /tmp/gate.txt; echo; echo "== $ended"'
tool "$AGAIN" "$work/again.out" "$notes/merge.err" "HEAD_SHA=$head" "FAILING=$failing"
[ "$code" = 0 ] || line CANNOT "pr=$pull commit=$head" "the container ended with $code" 2
# (its first line is the script's own word, before any line of the gate's)
first="$(head -n 1 "$work/again.out")"
[ "$first" != "== ABSENT" ] || line WAIT "pr=$pull commit=$head state=fetch" "the container's clone does not hold the cut's commit yet: call again at the next tick" 11
[ "$first" != "== BEYOND" ] && [ "$(sed -n 2p "$work/again.out")" != "== BEYOND" ] \
  || line PERSON "pr=$pull commit=$head state=person" "its commit changes more than the two plain files: a person looks" 10
[ "$first" = "== PARENT $published_tip" ] || close_it stale "the published branch moved since the cut was checked: closed; cut again"
if grep -a -q '^REFUSED ' "$work/again.out"; then
  grep -a '^REFUSED ' "$work/again.out" | head -n 200 | tr -c '\n -~' '?'
  close_it refused "the gate refuses the cut now (a deal made since, or the published tasks moved): closed; cut again"
fi
again="$(grep -a -E '^CHECKED ' "$work/again.out")"
[ "$(grep -a -c -E '^CHECKED ' "$work/again.out")" = 1 ] && [ "$(grep -a -E '^== [0-9]{1,3}$' "$work/again.out" | tail -n 1)" = "== 0" ] \
  && [[ "$again" =~ ^CHECKED\ [0-9a-f]{64}\ against\ $published_tip(\;.*)?$ ]] \
  || line CANNOT "pr=$pull commit=$head" "the gate neither passed nor refused the cut once more" 2
window || line WAIT "pr=$pull commit=$head state=window" "a run of the hive began: call again at the next tick" 11  # (read again right before the merge)
# The published branch read again right before the merge (GitHub's merge pins the pull request's head, not its base): still
# the commit the cut rests on, or the cut is made again.
ask still branch "repos/$project/branches/$published" .commit.sha
[ "$still" = "$published_tip" ] || close_it stale "the published branch moved since the cut was checked: closed; cut again"
# (GitHub's plain refusal (it moved, a rule refused) is CANNOT; no answer is a WAIT: the next call reads the pull request again
# and finds it merged if it was, then DONE without reading back what GitHub made)
still_ours
# (the merge commit's title and message are the script's own, of values it checked: no pull request's text reaches history)
github merged --method PUT "repos/$project/pulls/$pull/merge" -f merge_method=merge -f "sha=$head" \
    -f "commit_title=Merge pull request #$pull: the cut of the tasks at ${head:0:12}" \
    -f "commit_message=The cutter's tasks (hive/tasks.jsonl, hive/backlog.jsonl) at $head, held to the gate once more against $published_tip; merged by tools/hive/cutter.sh." \
    --jq '"\(.merged) \(.sha)"' \
  || unanswered "pr=$pull commit=$head" "GitHub did not merge it (it moved, or a rule refused): call again at the next tick"
[[ "$merged" =~ ^true\ ([0-9a-f]{40})$ ]] || line CANNOT "pr=$pull commit=$head" "GitHub did not merge it (it moved, or a rule refused): call again at the next tick" 2
made="${BASH_REMATCH[1]}"
forget
# What GitHub made: a merge commit whose first parent is the tip the gate held it to and whose files are the cut's own. A
# commit that landed in between, merged in with it, is told to the person at once.
github shape --method GET "repos/$project/git/commits/$made" --jq '"\(.tree.sha) \([.parents[].sha] | join(","))"' || shape=""
github cut_tree --method GET "repos/$project/git/commits/$head" --jq .tree.sha || cut_tree=""
if ! [[ "$shape" =~ ^[0-9a-f]{40}\ [0-9a-f,]+$ && "$cut_tree" =~ ^[0-9a-f]{40}$ ]]; then
  gone
  line PERSON "pr=$pull commit=$head state=shape-unread" "merged as $made, but what GitHub made could not be read back: a person reads the published tasks there$kept" 10
fi
[ "$shape" = "$cut_tree $published_tip,$head" ] \
  || line PERSON "pr=$pull commit=$head state=merged-moved" "merged, but the published branch had moved between the last reading and the merge: a person reads the published tasks at $made" 10
gone
line MERGED "pr=$pull commit=$head" "the cut is published$kept" 0
