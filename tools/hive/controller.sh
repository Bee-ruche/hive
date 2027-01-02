#!/usr/bin/env bash
# The person's tool for the controller's config on this machine (docs/controller.md, "The machine's config"):
#
#   controller.sh install <owner/name> [--private-check <file>] [--self-test <accepted commit> <published tip>] [<key>=<value>]...
#                                                   the config recorded, the schedule entry written, the check proven: one yes
#   controller.sh digest <owner/name>               the digest of the config and the private check as they are now
#   controller.sh set <owner/name> <key>=<value>    one key of the config changed (an empty value takes an optional key out)
#   controller.sh show <owner/name>                 the config, the orders the last tick read, its last ticks, what is due
#   controller.sh release <owner/name> <commit>     a commit the check failed or the reviewer held, which the person read: published all the same
#   controller.sh retry <owner/name> <key>          an item told (a failure, or one waiting on the person) wakes the session again
#
# install shows, before anything is written, the config as it will be, the private check it names (the part written for
# the project), the cron entry it puts in place of the project's earlier one, and the self-test it runs; asks the person's
# one yes, typed at their terminal; writes the config (the tick's own rules reading it), then at once the entry with the
# digest of the files just written (never typed by anyone: the entry and the config cannot disagree), then runs the check's
# self-test (not again for bytes it already proved), and says in one summary what is done and what is not (status 1 then).
# It writes cron's entry (Linux, WSL, macOS, the os-scheduler mode); in Git Bash on Windows, where a config is there
# already, it puts the digest in the project's own scheduled task (windows_task, below); elsewhere it refuses before the
# yes and says what to do instead.
# set shows the change, asks the person's own yes, typed at their terminal (/dev/tty: an AI's shell, a schedule has none, and a
# yes an AI relays is not one), has the tick's own rules check the new config (controller-tick.sh --print-digest), and writes it
# only if they hold; it then prints the new digest and the schedule's command line that carries it, and under cron the whole entry
# for this machine with the one line that installs it (entry, below). The schedule entry the
# person installed carries the old one, so a scheduled tick refuses with CANNOT conf until the person installs the new
# entry (with the AI scheduler, a change of the scheduled task, which the app asks the person for): nothing repairs that
# by itself. The controller's session never runs set nor install: they are the person's, or their AI's at their word.
# set and install refuse an AI that does not run as the controller's session and roles call it, Claude Code's headless
# mode (claude -p): asked of its --help alone, no model called (ai_runs).
#
# Run it from the controller's clone of the hive (~/.hive/controller/hive): it calls controller-tick.sh beside it.
# tools/hive/test_hive.py (TestTheControllerTool) runs it.
{ builtin set +x +v +a +e +u +o pipefail; builtin unset BASH_ENV ENV CDPATH; } 2>/dev/null  # (not BASH_XTRACEFD: unsetting it closes the descriptor it names, stdout itself if 1)
for imported in $(builtin compgen -A function); do builtin unset -f "$imported"; done
set -u
export LC_ALL=C

stop() { echo "controller.sh: $1" >&2; exit 2; }
file_sha256() { if command -v sha256sum > /dev/null 2>&1; then sha256sum < "$1"; else shasum -a 256 < "$1"; fi | cut -c1-64; }
confirmed_sha() { local line=""; [ ! -f "$base.check-confirmed" ] || IFS= read -r line < "$base.check-confirmed"; printf '%s' "$line"; }

told_again() {  # told_again KEY...: each key taken out of what is told at the next tick (.told-new, which the tick alone folds into
  # due's arguments), and the sessions that queued no key forgotten, so that the next tick wakes the session at once
  [ ! -L "$base.told-new" ] && printf 'retry %s\n' "$@" >> "$base.told-new" || return 1
  rm -f "$base.unjournaled"
}

confirm() {  # confirm WHAT: the person's own yes, typed at their terminal; no terminal (an AI's shell, a schedule): refused
  local said=""
  { exec 3<> /dev/tty; } 2> /dev/null || stop "$1 asks the person's own yes, typed at their terminal, and there is none here: the person runs this command in their own terminal (a yes an AI relays is not one)"
  printf '%s\nType yes to go on: ' "$1" >&3
  IFS= read -r -t 600 said <&3 || said=""  # (ten minutes, then no yes: a prompt left alone blocks nothing)
  exec 3>&-
  [ "$said" = yes ] || stop "not confirmed: nothing changed"
}

[ $# -ge 2 ] || stop "controller.sh install|digest|set|show|release|retry <owner/name> [<key>=<value>|<commit>|<key>|--private-check <file> --self-test <commit> <published>]"
command="$1" project="$2"
shift 2
[[ "$project" =~ ^[A-Za-z0-9]([A-Za-z0-9-]{0,37}[A-Za-z0-9])?/[A-Za-z0-9._-]{1,100}$ && ! "$project" =~ \.[Gg][Ii][Tt]$ && ! "$project" =~ /\.+$ ]] \
  || stop "the project as owner/name"
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" 2>/dev/null && pwd -P)" || stop "the folder of this script cannot be found"
tick="$here/controller-tick.sh"
[ -f "$tick" ] || stop "no controller-tick.sh beside this script"
# (the hive's bound on a command, beside this script: its process group, and on Windows the tree Windows knows, killed past it)
. "$here/bounded.sh" 2> /dev/null && declare -F bounded_group > /dev/null || stop "no tools/hive/bounded.sh beside this script"
lower="$(printf '%s' "$project" | tr '[:upper:]' '[:lower:]')"
[ -n "${HOME:-}" ] && [ -d "$HOME" ] || stop "HOME is not a folder"
dir="$HOME/.hive/controller"
[ -d "$dir" ] && [ ! -L "$dir" ] && [ ! -L "$HOME/.hive" ] || stop "no $dir (a folder of this machine's own): the bootstrap makes it"
base="$dir/${lower/\//__}"
conf="$base.conf"

# ai_runs AI MODE: whether the headless AI a config names (AI, or claude where it names none) runs as the controller's
# session and its roles call it: Claude Code's print mode, « <ai> -p <prompt> » and its flags (docs/controller.md, "The
# schedule" and "The roles"). Asked of its --help alone, with no input and 20 seconds at most: no model is called, no
# sign-in needed; and only after the person's yes, which names it: set and install run no program before it. Only where
# one must run here: the os-scheduler mode, or an ai the config names. Status 0; else one plain sentence on standard
# output, and status 1. (A simulated trial of 18 December 2026: an architect who worked with another
# assistant had the controller's roles run by Claude Code, which no text said.)
# The flags its --help must name are every one the controller passes, role.sh and controller-run.sh alike, each needed:
# --print, the headless mode the prompt is given to; --settings and --setting-sources, its rights the hive's alone (no
# user's or project's settings); --permission-mode and its dontAsk, every call outside its rules refused, never asked;
# --strict-mcp-config, no MCP server; --tools, its built-in tools named; --allowedTools (or --allowed-tools), its rules;
# --output-format, a role's result as JSON (its text, its error, the calls refused); --model, the config's models. Claude
# Code's --help names all of them (2.1.346); its docs say --help may leave a flag out: a version whose help names one no
# more is refused, that flag named, rather than run with a flag it may refuse in the middle of a session.
AI_FLAGS="--print --settings --setting-sources --permission-mode dontAsk --strict-mcp-config --tools --allowedTools --output-format --model"
ai_runs() {
  local named="$1" mode="$2" found said code word missing="" helped="" needs
  [ -n "$named" ] || [ "$mode" = os-scheduler ] || return 0
  needs="the controller's session and its roles run Claude Code's headless mode (claude -p), whatever AI you work with: install Claude Code on this machine, sign it in once (claude auth login), and name it in the config (controller.sh set $project ai=claude)"
  found="${named:-claude}"
  case "$found" in
    /*|[A-Za-z]:/*) [ -f "$found" ] && [ -x "$found" ] || { echo "the AI the config names, $found, is no program of this machine: $needs"; return 1; } ;;
    *) found="$(command -v "$found" 2> /dev/null)" && [ -n "$found" ] \
         || { echo "the AI the config names, ${named:-claude (none named)}, is no command on this PATH: $needs"; return 1; } ;;
  esac
  said="$(mktemp "$base.ai-help.XXXXXX" 2> /dev/null)" || { echo "the AI's help could not be read (no room in $dir)"; return 1; }
  bounded_group 20 "$found" --help < /dev/null > "$said" 2>&1; code=$?
  for word in $AI_FLAGS; do
    case "$word" in
      --allowedTools) grep -a -q -F -e --allowedTools "$said" || grep -a -q -F -e --allowed-tools "$said" ;;
      *) grep -a -q -F -e "$word" "$said" ;;
    esac || missing="$missing${missing:+, }$word"
  done
  helped="$(head -c 4096 "$said" | head -n 1 | tr -d '\r\n' | tr -c '\40-\176' '?' | cut -c1-120)"
  rm -f "$said"
  [ "$code" != 124 ] || { echo "the AI the config names, $found, gave no answer to --help within 20 seconds: $needs"; return 1; }
  [ -z "$missing" ] && [ "$code" = 0 ] && return 0
  echo "the AI the config names, $found, does not run as the controller calls it: its --help (\"$helped\") names no ${missing:-option, and ended with $code}; $needs"
  return 1
}

# ai_probed AI MODE: the AI ai_runs asks after the yes (AI, or claude where it names none), said before the yes, which
# covers it; nothing where none is asked
ai_probed() {
  [ -n "$1" ] || [ "$2" = os-scheduler ] || return 0
  echo "after your yes, before anything is written: ${1:-claude (on this PATH)} --help is run, which must name every flag the controller gives Claude Code (no model is called); refused otherwise"
}

digest() {  # the tick's own reading: its digest line, or its CANNOT line and the status 2
  # (the digest is its last line, and it ends with 0: a word of bash's own before it, as macOS's « child setpgid:
  # Operation not permitted », is no refusal)
  local said ended=0
  said="$(bash "$tick" "$project" --print-digest 2>&1)" || ended=$?
  if [ "$ended" = 0 ] && [[ "${said##*$'\n'}" =~ ^digest\ ([0-9a-f]{64})$ ]]; then
    [[ "$said" != *$'\n'* ]] || printf '%s\n' "${said%$'\n'*}" | head -n 3 >&2
    printf '%s' "${said##*digest }"
    return 0
  fi
  printf '%s\n' "$said" | tail -n 3 >&2  # (its CANNOT line is the last)
  return 2
}

# run_minutes CONF: the minute of the hour, on this machine's clock (cron's), at which each of the project's latest runs of
# hive.yml began, one a line, as GitHub tells the gh of the config CONF (its gh_config_dir, never a token of this shell's): asked
# once, given 20 seconds; nothing where it cannot be read. (A run holds the window from its start until its writing is
# over, and asks for the next one next_minutes after its start: the starts are what is known of the run's schedule.)
run_minutes() {
  local gh folder said pid waited=0 at epoch minute q_
  gh="$(grep -a -m 1 '^gh=' "$1" 2>/dev/null | cut -d= -f2- | tr -d '\r')"
  folder="$(grep -a -m 1 '^gh_config_dir=' "$1" 2>/dev/null | cut -d= -f2- | tr -d '\r')"
  [[ "$gh" =~ ^/ ]] && [ -f "$gh" ] && [ -x "$gh" ] || return 0
  said="$(mktemp "$base.runs.XXXXXX" 2> /dev/null)" || return 0
  if [ -n "$folder" ]; then set -- GH_CONFIG_DIR="$folder"; else set -- -u GH_CONFIG_DIR; fi
  env -u GH_TOKEN -u GITHUB_TOKEN -u GH_ENTERPRISE_TOKEN -u GITHUB_ENTERPRISE_TOKEN -u GH_HOST -u GH_REPO "$@" GH_PROMPT_DISABLED=1 \
    "$gh" api --method GET "repos/$project/actions/workflows/hive.yml/runs?per_page=100" \
    --jq ".workflow_runs[] | select(((.head_repository.full_name // \"\") | ascii_downcase) == ((.repository.full_name // \"$(printf '%s' "$project" | tr '[:upper:]' '[:lower:]')\") | ascii_downcase) and (.event == \"schedule\" or .event == \"workflow_dispatch\" or .event == \"push\")) | .run_started_at" \
    > "$said" 2> /dev/null < /dev/null &
  pid=$!
  while kill -0 "$pid" 2> /dev/null && [ "$waited" -lt 20 ]; do  # (the first second in nine looks, the soonest first: an answer that comes at once waits no whole second)
    if [ "$waited" = 0 ]; then for q_ in 0.02 0.03 0.05 0.1 0.1 0.15 0.15 0.2 0.2; do kill -0 "$pid" 2>/dev/null || break; sleep "$q_"; done; else sleep 1; fi
    waited=$((waited + 1))
  done
  kill "$pid" 2> /dev/null
  wait "$pid" 2> /dev/null
  while IFS= read -r at; do
    [[ "$at" =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$ ]] || continue
    minute=""
    if date --version > /dev/null 2>&1; then minute="$(date -d "$at" +%M 2> /dev/null)"   # GNU date (Linux): the local minute
    else epoch="$(date -u -j -f '%Y-%m-%dT%H:%M:%SZ' "$at" +%s 2> /dev/null)" && minute="$(date -r "$epoch" +%M 2> /dev/null)"; fi  # BSD (macOS)
    [[ "$minute" =~ ^[0-5][0-9]$ ]] && echo "$minute"
  done < "$said"
  rm -f "$said"
  return 0
}

# quiet_minute PERIOD MINUTE…: the minute, 0 to PERIOD-1, half-way across the widest stretch between two of the minutes
# given (each taken modulo PERIOD), where that stretch is 6 minutes or more; nothing otherwise (runs that start all over)
quiet_minute() {
  local period="$1" minute at gap widest=0 best=""
  local -a taken
  shift
  for minute in "$@"; do taken[$((10#$minute % period))]=1; done
  for ((at = 0; at < period; at++)); do
    [ -n "${taken[$at]:-}" ] || continue
    for ((gap = 1; gap < period; gap++)); do [ -z "${taken[$(((at + gap) % period))]:-}" ] || break; done
    if [ "$gap" -gt "$widest" ]; then widest=$gap; best=$(((at + gap / 2) % period)); fi
  done
  [ "$widest" -lt 6 ] || echo "$best"
  return 0
}

# cron_entry CONF DIGEST: the schedule's cron entry for this machine (docs/controller.md, "The schedule"), made once for
# set, digest and install from the config CONF. In the os-scheduler mode, under cron (Linux, WSL, macOS): its time fields
# from the config's pace, its minutes half-way between the project's runs where their latest starts can be read
# (run_minutes: a tick while a run goes only waits for it, and a pace the project's runs keep too stays there), else from
# minute 0; --path for the folders of docker and of the AI that cron's short PATH lacks, HIVE_IN_WSL=yes in WSL (the
# cutter's script refuses WSL's bash otherwise). Sets CRON_LINE (none where CRON_NONE says why: mode, system or pace),
# CRON_ODD (the folders a cron line reads otherwise: the line then written by hand), CRON_MINUTES (its minutes said, where
# chosen), CRON_NOAI (the AI not found on this PATH), CRON_WSL and CRON_PACE. (DIGEST may be a place-holder: install shows
# the line before the digest of the files it writes is made; and with a third word, offline, before its yes, it asks
# GitHub nothing: its minutes from 0, chosen once the yes is given.)
cron_entry() {
  local mode pace fields hours run folder found folders="" paths="" odd="" wsl="" safe='^[A-Za-z0-9/_.+-]+$' plain='^(~/|/)[A-Za-z0-9/_.+-]+$'
  local period starts="" chosen="" minutes="" began m
  CRON_LINE="" CRON_NONE="" CRON_ODD="" CRON_MINUTES="" CRON_NOAI="" CRON_WSL="" CRON_PACE=""
  mode="$(grep -a -m 1 '^mode=' "$1" 2>/dev/null | cut -d= -f2 | tr -d '\r')"
  [ "$mode" = os-scheduler ] || { CRON_NONE=mode; return 0; }
  case "$(uname -s 2>/dev/null)" in Linux|Darwin) ;; *) CRON_NONE=system; return 0 ;; esac
  pace="$(grep -a -m 1 '^pace_minutes=' "$1" 2>/dev/null | cut -d= -f2 | tr -d '\r')"
  [[ "$pace" =~ ^[0-9]{1,4}$ ]] && pace=$((10#$pace)) || pace=0
  CRON_PACE="$pace"
  if [ "$pace" -ge 5 ] && [ "$pace" -lt 60 ] && [ $((60 % pace)) -eq 0 ]; then fields="*/$pace * * * *" period=$pace
  elif [ "$pace" -ge 60 ] && [ "$pace" -le 1440 ] && [ $((pace % 60)) -eq 0 ] && [ $((24 % (pace / 60))) -eq 0 ]; then  # (hours that divide a day: */5 would fire at 20 then at 0)
    hours=$((pace / 60)) period=60
    if [ "$hours" -eq 1 ]; then fields="0 * * * *"; elif [ "$hours" -eq 24 ]; then fields="0 0 * * *"; else fields="0 */$hours * * *"; fi
  else
    CRON_NONE=pace; return 0
  fi
  # (the minutes away from the project's runs: three starts read at least, else the fields above, from minute 0)
  [ "${3:-}" = offline ] || starts="$(run_minutes "$1")"
  if [ "$(printf '%s\n' $starts | grep -c .)" -ge 3 ]; then chosen="$(quiet_minute "$period" $starts)"; fi
  if [ -n "$chosen" ]; then
    for ((m = chosen; m < 60; m += period)); do minutes="${minutes:+$minutes,}$m"; done
    case "$fields" in "*/"*) fields="$minutes * * * *" ;; *) fields="$chosen ${fields#0 }" ;; esac
    began="$(printf '%s\n' $starts | sort -n -u | tr '\n' ',')"
    CRON_MINUTES="(its minutes, ${fields%% *}: half-way between the project's runs, whose latest starts on GitHub were at minutes ${began%,} of the hour, as a tick while a run goes only waits for it; runs come a little later each day: when controller.sh show often says WAIT window, controller.sh digest $project gives new minutes)"
  fi
  # (the script by the controller's clone's own path, ~ as cron's shell reads it, where this is that clone)
  run="$here/controller-run.sh"
  [ "$here" != "$(cd "$HOME/.hive/controller/hive/tools/hive" 2>/dev/null && pwd -P)" ] || run="~/.hive/controller/hive/tools/hive/controller-run.sh"
  # (the folders of docker and of the AI, as this terminal's PATH finds them, but those cron's own PATH holds)
  found="$(grep -a -m 1 '^ai=' "$1" 2>/dev/null | cut -d= -f2- | tr -d '\r')"
  [ -n "$found" ] || found=claude
  # (the config's ai by its name, as controller-run.sh runs it, found on this PATH; by its whole path, that path)
  case "$found" in /*) ;; *) found="$(command -v "$found" 2>/dev/null)" ;; esac
  case "$found" in /*) ;; *) found="" CRON_NOAI=1 ;; esac
  for folder in "$(dirname "$(command -v docker 2>/dev/null || echo .)")" "${found:+$(dirname "$found")}"; do
    case "$folder" in /*) ;; *) continue ;; esac
    case " $folders " in *" $folder "*) continue ;; esac
    folders="$folders $folder"
    case "$folder" in /usr/bin|/bin) continue ;; esac
    if [[ "$folder" =~ $safe && ! "$folder" =~ : ]]; then paths="$paths --path $folder"; else odd="$odd $folder"; fi
  done
  if { [ -n "${WSL_DISTRO_NAME:-}${WSL_INTEROP:-}" ] || [ -e /proc/sys/fs/binfmt_misc/WSLInterop ]; }; then wsl="HIVE_IN_WSL=yes "; fi
  [[ "$run" =~ $plain ]] || odd="$odd $run"
  CRON_LINE="$fields ${wsl}bash $run $project --digest $2$paths" CRON_ODD="$odd" CRON_WSL="$wsl"
  return 0
}

# cron_runs: on Linux, whether cron runs (pgrep), said in one line; elsewhere nothing (macOS's launchd starts it)
cron_runs() {
  [ "$(uname -s 2>/dev/null)" = Linux ] || return 0
  command -v crontab > /dev/null 2>&1 || { echo "no crontab command on this machine: install cron first (on Ubuntu and in WSL: sudo apt install cron)"; return 1; }
  if pgrep -x cron > /dev/null 2>&1 || pgrep -x crond > /dev/null 2>&1; then echo "cron runs on this machine."
  else echo "cron does not seem to run on this machine, and the entry ticks only where it does: start it (sudo service cron start; with systemd: sudo systemctl enable --now cron)."; return 1; fi
}

# entry DIGEST: the schedule's entry for this machine, whole, printed after the person's yes as the digest is (cron_entry),
# and the one line that installs it with no editor, in place of this project's earlier entry (each set changes the digest):
# it installs nothing, the person runs that line (install writes it, on its own yes). Elsewhere, where the doc gives it.
entry() {
  cron_entry "$conf" "$1"
  case "$CRON_NONE" in
    mode) return 0 ;;
    system) echo "the entry: a task of Windows' Task Scheduler that runs the os-scheduler command above (docs/controller.md, \"The schedule\")"; return 0 ;;
    pace) echo "cron: no even entry for a pace of $CRON_PACE minutes: a pace that divides 60, or a whole number of hours that divides 24 (controller.sh set $project pace_minutes=<it>), or the minutes listed by hand (docs/controller.md, \"The schedule\")"; return 0 ;;
  esac
  [ -z "$CRON_NOAI" ] || echo "(the AI: the config's ai, or claude where it names none, is not on this PATH: its folder is not in the entry; add --path <its folder> where cron's PATH lacks it)"
  echo "the entry for cron (os-scheduler), every $CRON_PACE minutes:"
  echo "  $CRON_LINE"
  [ -z "$CRON_MINUTES" ] || echo "$CRON_MINUTES"
  if [ -n "$CRON_ODD" ]; then
    echo "(a folder holds a space or a sign a cron line reads otherwise:$CRON_ODD): write the entry by hand (crontab -e), with that folder"
  else
    echo "to install it in place of this project's earlier entry, with no editor, in a terminal of yours on this machine:"
    echo "  (crontab -l 2>/dev/null | grep -v -i -F 'controller-run.sh $project '; echo '$CRON_LINE') | crontab -"
  fi
  cron_runs
  [ -z "$CRON_WSL" ] || echo "in WSL, cron ticks only while the distribution is awake (a terminal of it left open, or vmIdleTimeout=-1 in the Windows user's .wslconfig, read when WSL starts again); only for a person who also uses Windows' PowerShell, a Task Scheduler entry that wakes it at each tick, not tried for real yet (docs/controller.md, \"The schedule\")."
  return 0
}

# show_check COPY NAMED: the private check NAMED, as COPY holds the bytes read once (the bytes shown are the bytes kept),
# shown for the person's yes: it runs on this machine. The project's part alone where the rest is the hive's skeleton
# beside this script, byte for byte; else the whole of it.
NO_SELF_TEST="it does not name --self-test (older than the hive's skeleton, or written by hand): have it given one in another file, as tools/hive/private-check.sh has (docs/controller.md, \"The private check, run by the tick\")"
no_self_test() {  # no_self_test FILE: a file that does not name --self-test, which install could only run into an error
  [ -f "$1" ] && [ -r "$1" ] && ! grep -a -q -e '--self-test' "$1"
}

show_check() {
  local lines
  if grep -q -E '^# -+ FILLED by the bootstrap' "$1" && grep -q -E '^# -+ FILLED \(end\)' "$1" && [ -f "$here/private-check.sh" ] \
     && cmp -s <(sed '/^# -* FILLED by the bootstrap/,/^# -* FILLED (end)/d' "$1") \
               <(sed '/^# -* FILLED by the bootstrap/,/^# -* FILLED (end)/d' "$here/private-check.sh"); then
    echo "the part of $2 written for this project, which runs on this machine (the rest is the hive's skeleton):"
    sed -n '/^# -* FILLED by the bootstrap/,/^# -* FILLED (end)/p' "$1" | head -n 400 | tr -c '\n\t -~' '?'
    lines="$(sed -n '/^# -* FILLED by the bootstrap/,/^# -* FILLED (end)/p' "$1" | wc -l | tr -d ' ')"
    [ "${lines:-0}" -le 400 ] || echo "(and $((lines - 400)) more lines of it, not shown here: read them in $2 before your yes)"
  else
    echo "the whole of $2, which runs on this machine:"
    # (800 lines: the hive's skeleton itself is above 400, and a change of it is what the person must see whole)
    head -n 800 "$1" | tr -c '\n\t -~' '?'
    lines="$(wc -l < "$1" | tr -d ' ')"
    [ "${lines:-0}" -le 800 ] || echo "(and $((lines - 800)) more lines, not shown here: read them in $2 before your yes)"
  fi
}

# put_config NEW SHOWN: the config NEW (a file beside it) put in the config's place by a rename, the old one kept as
# .conf.previous; the private check's record made from SHOWN, the bytes the person read and said yes to (none given: the
# record as it is), put in place with the config and put back with it. The tick's own rules then read it (its digest): a
# config they refuse is put back, with its record, and nothing is changed. Sets FOUND, the digest. The caller holds the
# set lock and removes NEW, SHOWN and the record's spare copies when it ends.
put_config() {
  local had_record=0 had_conf=0 sum
  [ ! -f "$conf" ] || had_conf=1  # (install writes a first config where none is: then nothing to keep, and none to put back)
  [ ! -f "$base.check-confirmed" ] || { cp -p "$base.check-confirmed" "$base.check-confirmed.previous" && had_record=1; } \
    || stop "the private check's record could not be kept"
  if [ -n "$2" ]; then
    sum="$(file_sha256 "$2")"; [[ "$sum" =~ ^[0-9a-f]{64}$ ]] || stop "the private check's SHA-256 could not be made"
    printf '%s\n' "$sum" > "$base.check-confirmed.new" && mv -f "$base.check-confirmed.new" "$base.check-confirmed" \
      || stop "the private check's SHA-256 could not be kept"
  fi
  if ! { { [ "$had_conf" = 0 ] || cp -p "$conf" "$conf.previous"; } && mv -f "$1" "$conf"; }; then
    if [ "$had_record" = 1 ]; then mv -f "$base.check-confirmed.previous" "$base.check-confirmed"; else rm -f "$base.check-confirmed"; fi
    stop "the new config could not be put in place"
  fi
  if ! FOUND="$(digest)"; then
    if [ "$had_conf" = 1 ]; then mv -f "$conf.previous" "$conf"; else rm -f "$conf"; fi
    if [ "$had_record" = 1 ]; then mv -f "$base.check-confirmed.previous" "$base.check-confirmed"; else rm -f "$base.check-confirmed"; fi
    stop "the tick's rules refuse it (its line above): the config is as it was"
  fi
  rm -f "$base.check-confirmed.previous"
  # (the private check's words kept under another digest are no words of this config's: forgotten now, before publish.sh
  # reads them, as the next tick would)
  if { [ -e "$base.checked" ] || [ -L "$base.checked" ]; } && [ "$(head -n 1 "$base.checked/digest" 2>/dev/null)" != "$FOUND" ]; then
    rm -rf "$base.checked"
  fi
}

# first_config FILE: a first config, where install finds none, of the values the architect's guide advises (section 11,
# step 1): the project, gh by its whole path here, Docker's bounds 2, 2g and 3, a pace of 5 minutes, the
# os-scheduler mode, a tick's time of 900 seconds (the image's first build), and a machine id drawn now; the account that
# publishes is the person's to name (account=<login>, among install's changes: never guessed), and each change given
# after it replaces its value. What the tick's rules refuse, they say, after the yes, and nothing is kept.
first_config() {
  local change found_gh id named=""
  for change in ${changes[@]+"${changes[@]}"}; do [ "${change%%=*}" != account ] || named=1; done
  [ -n "$named" ] || stop "no config at $conf yet: install writes a first one, and the account that publishes is yours to name: account=<your GitHub login> in this same command"
  found_gh="$(command -v gh 2> /dev/null)"
  [[ "$found_gh" =~ ^(/|[A-Za-z]:/) ]] || stop "no gh on this PATH, by a whole path: install GitHub's gh, or name it (gh=<its whole path>)"
  id="$(od -An -N16 -tx1 /dev/urandom 2> /dev/null | tr -d ' \n')"
  [[ "$id" =~ ^[0-9a-f]{32}$ ]] || stop "a machine id could not be drawn (/dev/urandom)"
  printf '%s\n' "project=$project" "account=" "gh=$found_gh" "docker_cpus=2" "docker_memory=2g" "docker_max_containers=3" \
    "pace_minutes=5" "mode=os-scheduler" "tick_timeout=900" "machine_id=$id" > "$1" || stop "the new config could not be written"
}

# ai_signed_in LINE: whether the AI the config names (or claude) is signed in as cron runs the entry LINE: with cron's
# environment alone (HOME, the user's names, a short PATH with the entry's --path folders; no token variable, which cron
# does not give), asked « <ai> auth status » (Claude Code's: no model called), 20 seconds at most. Its answer holds the
# account's address: only whether it says "loggedIn": true is kept. Status 0 signed in; 1 not, or not known.
ai_signed_in() {
  local ai_ path_="/usr/bin:/bin" word code_ said_code next=""
  ai_="$(grep -a -m 1 '^ai=' "$conf" 2> /dev/null | cut -d= -f2- | tr -d '\r')"
  [ -n "$ai_" ] || ai_=claude
  for word in $1; do
    if [ -n "$next" ]; then path_="$word:$path_" next=""; elif [ "$word" = --path ]; then next=1; fi
  done
  # (its file in AUTH_SAID, which install's trap removes too: never left behind by a stop meanwhile)
  AUTH_SAID="$(mktemp "$base.auth.XXXXXX" 2> /dev/null)" || { AUTH_SAID=""; return 1; }
  bounded_group 20 env -i HOME="$HOME" USER="${USER:-}" LOGNAME="${LOGNAME:-}" SHELL=/bin/sh PATH="$path_" "$ai_" auth status \
    < /dev/null > "$AUTH_SAID" 2> /dev/null; code_=$?
  grep -a -q -E '"loggedIn"[[:space:]]*:[[:space:]]*true' "$AUTH_SAID"; said_code=$?
  rm -f "$AUTH_SAID"; AUTH_SAID=""
  [ "$code_" = 0 ] && [ "$said_code" = 0 ]
}

# crontab_read FILE: this account's crontab, as crontab -l prints it, into FILE: none at all (« no crontab for … ») is an
# empty one; any other failure is no reading, status 1 with what crontab said on standard output (never taken for empty: a
# crontab written from it would lose the person's own entries)
crontab_read() {
  local said
  if crontab -l > "$1" 2> "$1.err"; then rm -f "$1.err"; return 0; fi
  said="$(head -c 400 "$1.err" | head -n 1 | tr -d '\r\n' | tr -c '\40-\176' '?')"
  rm -f "$1.err"
  case "$said" in *"no crontab for"*) : > "$1"; return 0 ;; esac
  printf '%s\n' "${said:-crontab -l failed and said nothing}"
  return 1
}

# windows_task DO [DIGEST]: the task of Windows' Task Scheduler that runs this project's entry (Git Bash has no cron), found by
# its one action, which holds « controller-run.sh <project> --digest <64 hexadecimal digits> ». DO read: which it is; DO write:
# that digest replaced by DIGEST in the action, nothing else of the task changed (its program, its folder, its trigger, its
# pace), then read back. Ends with 0, TASK_NAME, TASK_DIGEST (the one it now holds), TASK_STATE and TASK_RUNS (its program and
# arguments, for the person to read) set; else with 1, TASK_WHY saying why: tasks=0 none, tasks=<n> several, tasks=odd its
# action not the guide's, tasks=wsl it runs a controller inside WSL (another home, another config), tasks=unread.
windows_task() {
  local said
  TASK_NAME="" TASK_DIGEST="" TASK_STATE="" TASK_RUNS="" TASK_WHY=""
  said="$(bounded_group 60 env HIVE_DO="$1" HIVE_PROJECT="$project" HIVE_DIGEST="${2:-}" powershell.exe -NoProfile -NonInteractive -Command '
    $ErrorActionPreference = "Stop"
    $re = "(?i)controller-run\.sh " + [regex]::Escape($env:HIVE_PROJECT) + " --digest [0-9a-f]{64}(?![0-9a-f])"
    $all = @(Get-ScheduledTask | Where-Object { @($_.Actions | Where-Object { $_.Arguments -match $re }).Count -gt 0 })
    if ($all.Count -ne 1) { "tasks=" + $all.Count; exit }
    $t = $all[0]; $a = $t.Actions[0]
    if (@($t.Actions).Count -ne 1 -or ([regex]::Matches($a.Arguments, "--digest ")).Count -ne 1) { "tasks=odd"; exit }
    if (($a.Execute + " " + $a.Arguments) -match "(?i)(^|[\s\\/\x22])wsl(\.exe)?(\s|\x22|$)|HIVE_IN_WSL=") { "tasks=wsl"; exit }
    if ($env:HIVE_DO -eq "write") {
      $new = [regex]::Replace($a.Arguments, "--digest [0-9a-f]{64}", "--digest " + $env:HIVE_DIGEST)
      $action = New-ScheduledTaskAction -Execute $a.Execute -Argument $new
      if ($a.WorkingDirectory) { $action.WorkingDirectory = $a.WorkingDirectory }
      Set-ScheduledTask -TaskPath $t.TaskPath -TaskName $t.TaskName -Action $action | Out-Null
      $t = Get-ScheduledTask -TaskPath $t.TaskPath -TaskName $t.TaskName; $a = $t.Actions[0]
    }
    $name = $t.TaskName -replace "[^\x20-\x7e]", "?"; $runs = ($a.Execute + " " + $a.Arguments) -replace "[^\x20-\x7e]", "?"
    "task=" + $name + " digest=" + [regex]::Match($a.Arguments, "--digest ([0-9a-f]{64})").Groups[1].Value + " state=" + $t.State + " runs=" + $runs.Substring(0, [Math]::Min(900, $runs.Length))' \
    < /dev/null 2> /dev/null | LC_ALL=C tr -d '\r' | LC_ALL=C tr -c '\n\40-\176' '?' | grep -a '^tasks\{0,1\}=' | tail -n 1)"
  if [[ "$said" =~ ^task=(.{1,200})\ digest=([0-9a-f]{64})\ state=([A-Za-z0-9]{1,20})\ runs=(.*)$ ]]; then
    TASK_NAME="${BASH_REMATCH[1]}" TASK_DIGEST="${BASH_REMATCH[2]}" TASK_STATE="${BASH_REMATCH[3]}" TASK_RUNS="${BASH_REMATCH[4]}"
    return 0
  fi
  if [[ "$said" =~ ^tasks=[0-9a-z]{1,6}$ ]]; then TASK_WHY="$said"; else TASK_WHY="tasks=unread"; fi
  return 1
}

case "$command" in
  digest)
    [ $# -eq 0 ] || stop "digest takes the project alone"
    check="$(grep -a -m 1 '^private_check=' "$conf" 2>/dev/null | cut -d= -f2- | tr -d '\r')"
    if [ -n "$check" ] && { [ ! -f "$base.check-confirmed" ] || [ "$(file_sha256 "$check" 2>/dev/null)" != "$(confirmed_sha)" ]; }; then
      stop "the private check changed since you read it, or no yes of yours to it is kept: controller.sh set $project private_check=$check shows it again, for your yes"
    fi
    found="$(digest)" || exit 2
    confirm "The digest of $conf and of the private check it names, for the schedule entry you install."
    printf 'digest %s\n' "$found"
    printf 'the schedule (os-scheduler): bash %s/controller-run.sh %s --digest %s\n' "$here" "$project" "$found"
    entry "$found"
    printf 'the tick alone (ai-scheduler, step 0 of the prompt): bash %s %s --digest %s\n' "$tick" "$project" "$found"
    # (the ai-scheduler task's rules: the session's own, tools/hive/controller-settings.json's allow list, and the one rule
    # that file leaves out, the tick's, its step 0: the session controller-run.sh wakes never runs the tick)
    rules="$(awk '/"allow": *\[/ { on = 1; next } on && /^[[:space:]]*\],?[[:space:]]*$/ { exit } on' "$here/controller-settings.json" 2>/dev/null \
      | grep -o '"[A-Z][A-Za-z]*([^"]*)"' | tr '\n' ' ')"
    [ -n "$rules" ] || stop "no tools/hive/controller-settings.json beside this script: the ai-scheduler task's rules cannot be named"
    printf 'the ai-scheduler task'"'"'s rules, and no other: %s"Bash(bash ~/.hive/controller/hive/tools/hive/controller-tick.sh:*)"\n' "$rules" ;;
  set)
    [ $# -eq 1 ] || stop "set takes one <key>=<value>"
    [ "${#1}" -le 440 ] && [[ "$1" =~ ^([a-z_]{1,32})=([^[:cntrl:]]*)$ ]] || stop "a change is <key>=<value>, on one line"
    key="${BASH_REMATCH[1]}" value="${BASH_REMATCH[2]}"
    [ "$key" != project ] && [ "$key" != machine_id ] || stop "$key is the bootstrap's, drawn once: it is not changed"
    # (the AI by its whole path, found here once, at the person's yes: never a name a scheduler's PATH would find again)
    if [ "$key" = ai ] && [ -n "$value" ] && [[ ! "$value" =~ ^(/|[A-Za-z]:/) ]]; then
      resolved="$(command -v "$value" 2> /dev/null)"
      [[ "$resolved" =~ ^(/|[A-Za-z]:/) ]] || stop "ai: $value is no command on this PATH: give its whole path"
      echo "ai: $value is $resolved here: the config keeps that whole path"
      value="$resolved"
    fi
    [ -f "$conf" ] && [ ! -L "$conf" ] || stop "no config at $conf (a plain file): the bootstrap writes it"
    before="$(grep -a -m 1 "^$key=" "$conf" | tr -d '\r')"
    after=""; [ -z "$value" ] || after="$key=$value"
    shown=""
    if [ "$key" = private_check ] && [ -n "$value" ]; then  # (the bytes shown are the bytes kept: a copy read once)
      [ -f "$value" ] && [ ! -L "$value" ] || stop "private_check: $value is not a plain file of this machine"
      shown="$(mktemp "$base.check-shown.XXXXXX")" && cp "$value" "$shown" || { rm -f "${shown:-}"; stop "private_check: $value could not be read"; }
      trap 'rm -f "$shown"' EXIT
      # (the same path, its bytes changed since the person's yes: read again, not "nothing changes")
      [ "$before" != "$after" ] || [ "$(file_sha256 "$shown")" != "$(confirmed_sha)" ] || { echo "$key: already $after, read as it is: nothing changes, and no digest is printed"; echo "(the digest of the config as it is, and the schedule's entry that carries it: controller.sh digest $project)"; exit 0; }
    else
      [ "$before" != "$after" ] || { echo "$key: already ${after:-absent}: nothing changes, and no digest is printed"; echo "(the digest of the config as it is, and the schedule's entry that carries it: controller.sh digest $project)"; exit 0; }
    fi
    # (the AI the config will name, as the session and the roles call it: asked after the yes, which names it, and before
    # anything is written; refused, the config as it was)
    after_ai="$(grep -a -m 1 '^ai=' "$conf" | cut -d= -f2- | tr -d '\r')" after_mode="$(grep -a -m 1 '^mode=' "$conf" | cut -d= -f2- | tr -d '\r')"
    [ "$key" != ai ] || after_ai="$value"
    [ "$key" != mode ] || after_mode="$value"
    echo "in $conf:"
    echo "  - ${before:-$key (absent)}"
    echo "  + ${after:-$key (absent)}"
    # (it runs on this machine: the person reads what they say yes to)
    [ "$key" != private_check ] || [ -z "$value" ] || show_check "$shown" "$value"
    ai_probed "$after_ai" "$after_mode"
    confirm "This changes the controller's config: the scheduled tick then refuses until you put the new digest in its entry."
    said="$(ai_runs "$after_ai" "$after_mode")" || stop "$said (nothing was written)"
    # One set at a time; the new config made beside the old one and put in its place by a rename; the old one kept to put back.
    mkdir "$base.set-lock" 2> /dev/null || stop "another set of this project goes ($base.set-lock: remove it if none does)"
    trap 'rm -f "${new:-}" "${shown:-}" "$base.check-confirmed.new" "$base.check-confirmed.previous"; rmdir "$base.set-lock" 2> /dev/null' EXIT
    new="$(mktemp "$conf.new.XXXXXX")" || stop "the new config could not be written"
    { grep -a -v "^$key=" "$conf" | tr -d '\r'; [ -z "$after" ] || printf '%s\n' "$after"; } > "$new" || stop "the new config could not be written"
    put_config "$new" "$shown"
    found="$FOUND"
    echo "changed in $conf."
    printf 'new digest %s\n' "$found"
    echo "the scheduled tick now refuses (CANNOT conf) until the person puts the new digest in its entry:"
    printf '  os-scheduler: bash %s/controller-run.sh %s --digest %s\n' "$here" "$project" "$found"
    printf '  ai-scheduler: step 0 of the task'"'"'s prompt: bash %s %s --digest %s\n' "$tick" "$project" "$found"
    entry "$found"
    echo "(to go back: mv $conf.previous $conf, and the old entry holds again; a private check changed: set it again, for your yes)" ;;
  install)
    # What the guide had the person paste in pieces (set, the self-test, the cron line with the digest set printed), one
    # command with one yes: everything shown first, nothing written before the yes; then the config, the entry with the
    # digest of the files just written (never typed: the entry and the config cannot disagree), the self-test, a summary.
    [ ! -L "$conf" ] && { [ -f "$conf" ] || [ ! -e "$conf" ]; } || stop "$conf is not a plain file of this machine"
    checkfile="" st_commit="" st_published="" changes=() on_windows="" task_name="" task_was="" task_paced=1 pace_new="" said="" line=""
    while [ $# -gt 0 ]; do
      case "$1" in
        --private-check) [ $# -ge 2 ] && [ -n "$2" ] || stop "--private-check takes the check's path"; checkfile="$2"; shift 2 ;;
        --self-test) [ $# -ge 3 ] && [[ "$2" =~ ^[0-9a-f]{40}$ && "$3" =~ ^[0-9a-f]{40}$ ]] \
                       || stop "--self-test takes the accepted commit and the published branch's tip, forty hexadecimal digits each"
                     st_commit="$2" st_published="$3"; shift 3 ;;
        *=*) [ "${#1}" -le 440 ] && [[ "$1" =~ ^([a-z_]{1,32})=([^[:cntrl:]]*)$ ]] || stop "a change is <key>=<value>, on one line"
             case "${BASH_REMATCH[1]}" in
               project|machine_id) stop "${BASH_REMATCH[1]} is the bootstrap's, drawn once: it is not changed" ;;
               private_check) stop "the private check is named with --private-check <its path>" ;;
             esac
             for change in ${changes[@]+"${changes[@]}"}; do [ "${change%%=*}" != "${BASH_REMATCH[1]}" ] || stop "${BASH_REMATCH[1]} is given twice"; done
             changes+=("$1"); shift ;;
        *) stop "$1: install takes --private-check <file>, --self-test <accepted commit> <published tip> and <key>=<value> changes" ;;
      esac
    done
    mkdir "$base.set-lock" 2> /dev/null || stop "another set or install of this project goes ($base.set-lock: remove it if none does)"
    new="" shown="" cron_now="" cron_new="" kept_=""
    trap 'rm -f "${new:-}" "${new:+$new.was}" "${new:+$new.x}" "${shown:-}" "${cron_now:-}" "${cron_new:-}" "${kept_:-}" "${AUTH_SAID:-}" "$base.check-confirmed.new" "$base.check-confirmed.previous"; rmdir "$base.set-lock" 2> /dev/null' EXIT
    # (the config as it will be: the file there, or, where none is yet, a first one of the values the hive advises, written
    # here rather than by hand (the founder's decision of 20 December 2026: one command); then the changes given, and the
    # check named by its whole path)
    new="$(mktemp "$conf.new.XXXXXX")" || stop "the new config could not be written"
    if [ -f "$conf" ]; then tr -d '\r' < "$conf" > "$new" || stop "the new config could not be written"
    else first_config "$new"; fi
    for change in ${changes[@]+"${changes[@]}"}; do
      key="${change%%=*}" value="${change#*=}"
      if [ "$key" = ai ] && [ -n "$value" ] && [[ ! "$value" =~ ^(/|[A-Za-z]:/) ]]; then  # (by its whole path, found here once)
        resolved="$(command -v "$value" 2> /dev/null)"
        [[ "$resolved" =~ ^(/|[A-Za-z]:/) ]] || stop "ai: $value is no command on this PATH: give its whole path"
        value="$resolved"
      fi
      { grep -a -v "^$key=" "$new"; [ -z "$value" ] || printf '%s=%s\n' "$key" "$value"; } > "$new.x" && mv -f "$new.x" "$new" || stop "the new config could not be written"
    done
    if [ -n "$checkfile" ]; then
      case "$checkfile" in /*|[A-Za-z]:/*) ;; *) checkfile="$(cd "$(dirname "$checkfile")" 2> /dev/null && pwd -P)/${checkfile##*/}" ;; esac
      [ -f "$checkfile" ] && [ ! -L "$checkfile" ] || stop "--private-check: $checkfile is not a plain file of this machine"
      { grep -a -v '^private_check=' "$new"; printf 'private_check=%s\n' "$checkfile"; } > "$new.x" && mv -f "$new.x" "$new" || stop "the new config could not be written"
    fi
    check="$(grep -a -m 1 '^private_check=' "$new" | cut -d= -f2-)"
    if [ -n "$check" ]; then  # (the bytes shown are the bytes kept: a copy read once)
      [ -f "$check" ] && [ ! -L "$check" ] || stop "private_check: $check is not a plain file of this machine (--private-check <file> names another)"
      shown="$(mktemp "$base.check-shown.XXXXXX")" && cp "$check" "$shown" || stop "private_check: $check could not be read"
    fi
    [ -z "$st_commit" ] || [ -n "$check" ] || stop "--self-test proves a private check, and the config names none: --private-check <file> names it"
    [ -z "$st_commit" ] || ! no_self_test "$shown" || stop "$check cannot be proven: $NO_SELF_TEST, and give that one: --private-check <the new file>"
    # (the AI the config will name, as the session and the roles call it: asked after the yes, below)
    new_ai="$(grep -a -m 1 '^ai=' "$new" | cut -d= -f2-)" new_mode="$(grep -a -m 1 '^mode=' "$new" | cut -d= -f2-)"
    # (the entry install writes: cron's, of the os-scheduler mode, on Linux, WSL or macOS; elsewhere, what to do instead.
    # Before the yes, GitHub is asked nothing: its minutes, half-way between the project's runs, are chosen after it, with
    # the gh of the config as it will be)
    cron_entry "$new" "<digest>" offline
    case "$CRON_NONE" in
      mode) stop "install writes the cron entry of the os-scheduler mode, and this config's mode is another: the AI's own scheduled task is made in its app, with the lines controller.sh digest $project prints (docs/controller.md, \"The schedule\")" ;;
      system)
        # (Git Bash on Windows: the schedule is a task of the Task Scheduler, made once by the person as the guide says; install
        # puts the new digest in it, and proves the check, as it does under cron. A first config is still written under cron alone)
        case "$(uname -s 2> /dev/null)" in MINGW*|MSYS*|CYGWIN*) if [ -f "$conf" ]; then on_windows=1; else said=", and no config is there yet"; fi ;; *) said="" ;; esac
        [ -n "$on_windows" ] || stop "install writes cron's entry (Linux, WSL, macOS), which this system ($(uname -s 2> /dev/null)) does not have$said: on Windows the schedule is a task of Windows' Task Scheduler that runs the command controller.sh set or digest prints (docs/controller.md, \"The schedule\")" ;;
      pace) stop "cron cannot keep a pace of $CRON_PACE minutes evenly: give a pace that divides 60, or a whole number of hours that divides 24, in this same command (pace_minutes=<it>)" ;;
    esac
    if [ -n "$on_windows" ]; then
      windows_task read || case "$TASK_WHY" in
        tasks=0) ;;  # (none: what to put in one is printed at the end)
        tasks=wsl) stop "the scheduled task of $project runs a controller inside WSL, whose config is there and not here: nothing was written; change it there (controller.sh set, in the distribution the task names)" ;;
        tasks=odd) stop "the scheduled task of $project is not as the guide makes it (several actions, or more than one digest): nothing was written; mend it in the Task Scheduler first (docs/controller.md, \"The schedule\")" ;;
        *) stop "the scheduled task of $project could not be told ($TASK_WHY: several of them, or PowerShell did not answer): nothing was written" ;;
      esac
      task_name="$TASK_NAME" task_was="$TASK_DIGEST" task_paced=1
      # (its pace is its trigger's, which stays the person's: said where the config's changes)
      pace_new="$(grep -a -m 1 '^pace_minutes=' "$new" | cut -d= -f2-)"
      [ -z "$task_name" ] || [ "$pace_new" = "$(grep -a -m 1 '^pace_minutes=' "$conf" | tr -d '\r' | cut -d= -f2-)" ] || task_paced=0
    else
    [ -z "$CRON_ODD" ] || stop "a folder holds a space or a sign a cron line reads otherwise ($CRON_ODD): install cannot write the entry; write it by hand (crontab -e), as controller.sh digest $project prints it"
    command -v crontab > /dev/null 2>&1 || stop "no crontab command on this machine: install cron first (on Ubuntu and in WSL: sudo apt install cron), then run this command again"
    cron_now="$(mktemp "$base.crontab.XXXXXX")" || stop "no room in $dir"
    said="$(crontab_read "$cron_now")" || stop "crontab -l did not read your crontab ($said): nothing was written"
    earlier="$(grep -a -i -F "controller-run.sh $project " "$cron_now")"
    fi
    # Everything it does, shown before the one yes.
    echo "controller.sh install $project does this, on your one yes:"
    echo "1. the config $conf, as it will be (a line changed marked - before, + after):"
    if [ -f "$conf" ]; then tr -d '\r' < "$conf" > "$new.was" || stop "the config could not be read"; else : > "$new.was"; echo "   (none yet: a first one, written whole)"; fi
    grep -a -v -x -F -f "$new" "$new.was" | sed 's/^/   - /' | tr -c '\n\40-\176' '?'
    while IFS= read -r line; do
      if grep -a -q -x -F -e "$line" "$new.was"; then printf '     %s\n' "$line"; else printf '   + %s\n' "$line"; fi
    done < "$new" | tr -c '\n\40-\176' '?'
    rm -f "$new.was"
    if [ -n "$check" ]; then echo "2. its private check:"; show_check "$shown" "$check"
    else echo "2. no private check is named: nothing is published alone (a kind of judge the skeleton does not serve)"; fi
    if [ -n "$on_windows" ]; then
      if [ -n "$task_name" ]; then
        echo "3. your scheduled task $task_name: the digest of the files above, made once they are written, in place of the one it holds; nothing else of the task is changed. It runs:"
        echo "     $TASK_RUNS"
        [ "$TASK_STATE" != Disabled ] || echo "   (the task is disabled now, and stays so: nothing ticks until you enable it)"
        [ "$task_paced" = 1 ] || echo "   (its pace is its own trigger's, which stays as it is: the summary says so again)"
      else echo "3. no scheduled task of $project was found, or none written the guide's way: none is made; the command to put in one is printed at the end"; fi
    else
    echo "3. your crontab: the entry of $project, every $CRON_PACE minutes, with the digest of the files above, made once they are written:"
    [ -z "$earlier" ] || printf '%s\n' "$earlier" | head -n 20 | sed 's/^/   - /' | tr -c '\n\40-\176' '?'
    echo "   + $CRON_LINE"
    [ -z "$CRON_NOAI" ] || echo "   (the AI: the config's ai, or claude where it names none, is not on this PATH: its folder is not in the entry)"
    echo "   (its minutes, after your yes: half-way between the project's latest runs, as GitHub tells the config's gh; from minute 0 where it tells nothing)"
    fi
    if [ -n "$st_commit" ]; then
      echo "4. then the check's self-test: on the accepted commit ${st_commit:0:12} (PASS ok expected), then on a copy one digit wrong (FAIL unit-differs expected); its first build takes minutes"
    elif [ -n "$check" ]; then
      echo "4. no self-test asked (--self-test <accepted commit> <published tip>): its record is read, and said below"
    fi
    [ -z "$st_commit" ] || echo "   (run in a folder of its own, emptied before and removed after: nothing of an earlier run in its way)"
    [ -n "$on_windows" ] || echo "5. and whether your AI is signed in as cron runs it: ${new_ai:-claude} auth status, with cron's environment alone (no model called; its answer, which holds your address, is not shown)"
    ai_probed "$new_ai" "$new_mode"
    confirm "This writes the controller's config, the record of the check as you read it, and $([ -n "$on_windows" ] && echo "the digest in the scheduled task" || echo "the cron entry") above, then runs what step 4 says."
    said="$(ai_runs "$new_ai" "$new_mode")" || stop "$said (nothing was written)"
    # The config (the tick's rules read it), its digest, the entry: back to back, so that no tick falls between.
    put_config "$new" "$shown"
    # (its minutes now, from the project's runs as the gh of the config just written reads them; the rest as shown)
    if [ -n "$on_windows" ]; then
      entry_done=0 cron_said="" cron_up=0 signed_in=1
      if [ -n "$task_name" ] && windows_task write "$FOUND" && [ "$TASK_DIGEST" = "$FOUND" ]; then entry_done=1; fi
      [ "$TASK_STATE" != Disabled ] && [ "$task_paced" = 1 ] || cron_up=1
    else
    cron_entry "$conf" "$FOUND"
    [ -n "$CRON_LINE" ] && [ -z "$CRON_NONE$CRON_ODD" ] || stop "the config is written (its digest $FOUND), but its cron entry could not be made again: the entry is not written"
    line="$CRON_LINE"
    said="$(crontab_read "$cron_now")" || stop "the config is written (its digest $FOUND), but crontab -l did not read your crontab ($said): the entry is not written"
    # (the crontab as it was before the first install, kept to go back to, never written over by a later one; kept, or no
    # entry written. Copied whole beside it first, then put in place by a rename: a copy cut short (a full disk) is taken
    # away, never left as the copy kept)
    if [ ! -e "$base.crontab.previous" ] && [ ! -L "$base.crontab.previous" ]; then
      kept_="$(mktemp "$base.crontab.XXXXXX" 2> /dev/null)" \
        && { cp "$cron_now" "$kept_" 2> /dev/null && mv -f "$kept_" "$base.crontab.previous" 2> /dev/null || rm -f "$kept_"; }
    fi
    [ -f "$base.crontab.previous" ] && [ ! -L "$base.crontab.previous" ] \
      || stop "the config is written (its digest $FOUND), but your crontab could not be kept aside ($base.crontab.previous): the entry is not written"
    cron_new="$(mktemp "$base.crontab.XXXXXX")" && { grep -a -v -i -F "controller-run.sh $project " "$cron_now"; printf '%s\n' "$line"; } > "$cron_new" \
      && crontab "$cron_new" || stop "the config is written (its digest $FOUND), but crontab did not take the entry: it is not written"
    written="$(crontab -l 2> /dev/null | grep -a -i -F "controller-run.sh $project ")"
    entry_done=1; [ "$written" = "$line" ] || entry_done=0
    cron_said="$(cron_runs)"; cron_up=$?
    # (the AI signed in as cron runs the entry: a session not signed in there fails at every tick, where it is never watched)
    signed_in=1; ai_signed_in "$line" || signed_in=0
    fi
    # The self-test, once the entry is in: it holds the tick's busy mark, so that a tick of the entry only waits meanwhile.
    proved="" proven_done=1
    if [ -n "$check" ]; then
      sum="$(file_sha256 "$shown")"  # (of the bytes shown, the copy read once: the file itself may have changed since)
      record="$( { [ ! -f "$base.check-proven" ] || [ -L "$base.check-proven" ] || head -c 400 "$base.check-proven"; } | head -n 1)"
      if [[ "$record" =~ ^proven\ at=([0-9TZ:-]{20})\ check=$sum\ commit=([0-9a-f]{40})\ published=([0-9a-f]{40})\ wrong=[0-9a-f]{40}$ ]] \
         && { [ -z "$st_commit" ] || [ "${BASH_REMATCH[2]}:${BASH_REMATCH[3]}" = "$st_commit:$st_published" ]; }; then
        proved="DONE: PROVEN for these very bytes at ${BASH_REMATCH[1]} (PASS on ${BASH_REMATCH[2]:0:12}), not run again"
      elif [ -n "$st_commit" ]; then
        echo
        echo "the self-test (it takes minutes the first time):"
        # (in a folder of its own, under the controller's: what an earlier self-test left there, a container's files
        # included, taken away first, as the check takes its own work folders; removed again after)
        for old_ in "$dir"/self-test.*; do [ ! -d "$old_" ] || [ -L "$old_" ] || { chmod -R u+rwX "$old_" 2> /dev/null; rm -rf "$old_" 2> /dev/null; }; done
        fresh_="$(mktemp -d "$dir/self-test.XXXXXX")" || stop "the config and the entry are written, but no folder for the self-test could be made in $dir"
        ( cd "$fresh_" && env -u GH_TOKEN -u GITHUB_TOKEN -u GH_ENTERPRISE_TOKEN -u GITHUB_ENTERPRISE_TOKEN -u GH_CONFIG_DIR bash "$shown" --self-test "$st_commit" "$st_published" < /dev/null )
        held_=$?
        chmod -R u+rwX "$fresh_" 2> /dev/null; rm -rf "$fresh_" 2> /dev/null
        record="$( { [ ! -f "$base.check-proven" ] || [ -L "$base.check-proven" ] || head -c 400 "$base.check-proven"; } | head -n 1)"
        if [ "$held_" = 0 ] && [[ ! "$record" =~ ^proven\ at=[0-9TZ:-]{20}\ check=$sum\ commit=[0-9a-f]{40}\ published=[0-9a-f]{40}\ wrong=[0-9a-f]{40}$ ]]; then
          # (the check writes its record itself; one written by hand may end well and write none: the tick would then still run none)
          proved="NOT DONE: it ended well, but left no record of these bytes in $base.check-proven: its --self-test writes that line itself, as proven() in tools/hive/private-check.sh does; have it do so, then run this command again" proven_done=0
        elif [ "$held_" = 0 ]; then proved="DONE: held, PASS ok on ${st_commit:0:12} and FAIL unit-differs on a copy one digit wrong"
        else proved="NOT DONE: it did not hold (its lines above): once the check is mended, run this command again" proven_done=0; fi
      else
        proved="NOT DONE: not proven for these bytes: run this command again with --self-test <the accepted commit> <the published tip>" proven_done=0
        ! no_self_test "$shown" || proved="NOT DONE: $NO_SELF_TEST, then run this command again with --private-check <the new file> --self-test <the accepted commit> <the published tip>"
      fi
    fi
    echo
    echo "== install $project: what is done"
    echo "the config:    DONE, $conf (the one before: $conf.previous)"
    if [ -n "$check" ]; then echo "the check:     DONE, $check, as you read it"; else echo "the check:     none named"; fi
    echo "the digest:    $FOUND"
    if [ -n "$on_windows" ]; then
      if [ "$entry_done" = 1 ]; then echo "the entry:     DONE, the digest in your scheduled task $task_name"
      else
        if [ -n "$task_name" ]; then said="your scheduled task $task_name (Windows did not take the change: ${TASK_WHY:-it still holds another digest})"; else said="a scheduled task of yours (none of $project was found)"; fi
        echo "the entry:     NOT DONE: the scheduled tick refuses (CANNOT conf) until $said holds this digest, in this command (docs/controller.md, \"The schedule\"):"
        echo "               bash $here/controller-run.sh $project --digest $FOUND"
      fi
      [ "$TASK_STATE" != Disabled ] || echo "the task:      NOT DONE: it is disabled, so nothing ticks: enable it in the Task Scheduler"
      [ "$task_paced" = 1 ] || echo "the pace:      NOT DONE: the config says $pace_new minutes; the task keeps its own trigger: change it in the Task Scheduler (its trigger, « repeat task every »)"
    elif [ "$entry_done" = 1 ]; then
      echo "the entry:     DONE, in your crontab, in place of $(printf '%s' "$earlier" | grep -c .) earlier line(s) of $project (your crontab before the first install: $base.crontab.previous):"
      echo "               $line"
      [ -z "$CRON_MINUTES" ] || echo "               $CRON_MINUTES"
    else
      echo "the entry:     NOT DONE: your crontab does not hold it as written (crontab -l): $base.crontab.previous holds it as it was"
    fi
    [ -z "$cron_said" ] || { if [ "$cron_up" = 0 ]; then echo "cron:          $cron_said"; else echo "cron:          NOT DONE: $cron_said"; fi; }
    if [ -n "$on_windows" ]; then echo "your AI:       not asked whether it is signed in: controller.sh show says when a tick found it was not"
    elif [ "$signed_in" = 1 ]; then echo "your AI:       DONE, signed in as cron runs it"
    else echo "your AI:       NOT DONE: not signed in as cron runs it (with cron's environment alone, no token variable): sign it in once, in a terminal of yours, as this account (for Claude: claude auth login), then run this command again"; fi
    [ -z "$CRON_WSL" ] || echo "WSL:           cron ticks only while the distribution is awake (a terminal of it left open, or vmIdleTimeout=-1 in the Windows user's .wslconfig, read when WSL starts again)"
    [ -z "$check" ] || echo "the self-test: $proved"
    if [ -n "$on_windows" ]; then echo "(to go back: mv $conf.previous $conf, then in your scheduled task the digest it held: ${task_was:-none was found})"
    else echo "(to go back: crontab $base.crontab.previous, then mv $conf.previous $conf)"; fi
    [ "$entry_done" = 1 ] && [ "$cron_up" = 0 ] && [ "$proven_done" = 1 ] && [ "$signed_in" = 1 ] || exit 1
    exit 0 ;;
  release)  # (a commit a check failed or the reviewer held, which the person read: publish.sh may publish past it again)
    [ $# -eq 1 ] && [[ "$1" =~ ^[0-9a-f]{40}$ ]] || stop "release takes the commit, forty hexadecimal digits"
    [ ! -L "$base.told-new" ] || stop "$base.told-new is a link: not a file of the controller's"
    [ ! -L "$base.released" ] && [ ! -L "$base.released/$1" ] && [ ! -d "$base.released/$1" ] || stop "$base.released/$1 is a link or a folder: not a file of the controller's"
    held="$(head -n 1 "$base.reviewed/$1" 2>/dev/null)"
    [ -n "$held" ] || held="$(cat "$base.checked/$1"-* 2>/dev/null | head -n 1)"
    if [ -z "$held" ] && [ -f "$base.check-failed/$1" ]; then held="$(head -n 1 "$base.check-failed/$1") (its check, before the config or the check changed)"; fi
    echo "the commit $1: ${held:-nothing held by this machine}"
    confirm "This releases the commit $1, as if its check and its reviewer had passed it. publish.sh then publishes it with every older commit not published yet, checked or not, or publishes a later one that holds it. An older commit this machine still holds (its check failed it, or its reviewer held it) stops it, until you release that one too."
    # (its time, in seconds: controller-run.sh reads there that it came while a session was at work)
    # (Written aside, then moved in its place: an empty file there would be a release, as publish.sh reads it, that wakes nothing)
    mkdir -p "$base.released" && rm -f "$base.released-new" && date +%s > "$base.released-new" && mv -f "$base.released-new" "$base.released/$1" \
      || { rm -f "$base.released-new"; stop "it could not be written: nothing is released"; }
    # (what the person was told of the acceptances and the publications wakes the session again: the commit's own keys, and
    # those told of a later acceptance or of an open publication, which this commit may be what held (publish.sh's held=). Read
    # where they wait for the tick, then where it keeps them, the way they go: one a tick moves meanwhile is seen at its next place)
    keys="accept:${1:0:12} publish:${1:0:12}"
    for file in "$base.told-new" "$base.told-new.more" "$base.told-new.reading" "$base.args"; do
      [ -f "$file" ] && [ ! -L "$file" ] || continue
      keys="$keys $(grep -a -o -E '(accept|publish):[0-9a-f]{12}|publish:[0-9]{1,10}:ready' "$file" | tr '\n' ' ')"
    done
    # shellcheck disable=SC2046,SC2086
    told_again $(printf '%s\n' $keys | sort -u) || stop "the release is written, but not what wakes the session for it: controller.sh retry $project accept:${1:0:12}"
    # (the acceptances' role failures, one item whatever commit each names, forgotten: a later one may try twice again)
    if [ -f "$base.role-failures" ] && [ ! -L "$base.role-failures" ]; then
      rm -f "$base.role-failures.new"
      (umask 077 && grep -a -v -E '^[1-9] accept ' "$base.role-failures" > "$base.role-failures.new")
      [ $? -le 1 ] && mv -f "$base.role-failures.new" "$base.role-failures" \
        || stop "the commit is released, and the next tick takes it up, but the role failures' count of the acceptances could not be forgotten ($base.role-failures)"
    fi
    echo "released: $1"
    echo "The next tick wakes the session for it, if due still names it and the orders say publish yes and paused no: publish.sh takes it, its own gates holding, with no check and no reviewer. A later acceptance that holds it has its own check and reviewer first. (A session that waits because its AI failed takes it up once that wait is over: controller.sh show.)" ;;
  retry)  # (an item told, its key in due's arguments: taken out at the next tick, which then wakes the session for it again;
    # no yes asked: it only lets the session try again what the orders already allow it to)
    [ $# -eq 1 ] && [[ "$1" =~ ^[a-z][a-z-]{0,15}:[A-Za-z0-9._:+-]{1,80}$ ]] || stop "retry takes the item's key, as its DUE line's key= field gives it"
    [ ! -L "$base.told-new" ] || stop "$base.told-new is a link: not a file of the controller's"
    told_again "$1" || stop "it could not be written"
    rm -f "$base.signedout"    # (and those whose AI failed: the person has mended it, or will be told again)
    rm -f "$base.role-failures"  # (and each item's role failures: its role may wait and try again twice more)
    echo "the next tick takes $1 out of what is told: the session is woken for it again, if due still names it" ;;
  show)
    [ $# -eq 0 ] || stop "show takes the project alone"
    # In plain words first: when it last ran and whether that is late, what it may do alone, what waits for the person.
    pace="$(grep -a -m 1 '^pace_minutes=' "$conf" 2>/dev/null | cut -d= -f2 | tr -d '\r')"
    [[ "$pace" =~ ^[0-9]{1,4}$ ]] && pace=$((10#$pace)) || pace=""   # 08 is eight minutes, not an octal error
    at="$(grep -a -o -E '^at=[0-9TZ:-]{20}' "$base.heartbeat" 2>/dev/null | cut -d= -f2)"
    code="$(grep -a -o -E ' code=[0-9]{1,3} ' "$base.heartbeat" 2>/dev/null | head -n 1 | tr -d ' ' | cut -d= -f2)"
    if [ -z "$at" ]; then echo "Your controller for $project has not ticked yet."
    else
      if date --version > /dev/null 2>&1; then then_="$(date -u -d "$at" +%s 2>/dev/null)"   # GNU date (Linux, Git Bash)
      else then_="$(date -u -j -f '%Y-%m-%dT%H:%M:%SZ' "$at" +%s 2>/dev/null)"; fi          # BSD date (macOS): -d is another flag there
      if [[ "$then_" =~ ^[0-9]+$ && "$pace" =~ ^[0-9]+$ ]]; then
        ago=$(( ($(date -u +%s) - then_) / 60 ))
        late="on time"; [ "$ago" -ge 0 ] || late="in the future: the heartbeat's time is not this machine's"
        [ "$ago" -le $((2 * pace + 10)) ] || late="LATE: more than twice the pace and ten minutes (is the machine on, Docker up, the schedule installed?)"
        echo "Your controller for $project last ticked $ago minutes ago (every $pace minutes): $late."
      else echo "Your controller for $project last ticked at $at."; fi
      case "$code" in
        0) echo "That tick found nothing for it to do." ;;
        11) echo "That tick only WAITED (the WAIT line below says on what): nothing was done. A wait on docker counts every container of the machine, not only the controller's." ;;
        10) echo "That tick found work, and woke the session." ;;
        *) echo "That tick failed (exit $code): the lines below say why." ;;
      esac
      # (controller-run.sh's own line, last in the journal, when the session's AI was not signed in where the scheduler runs
      # it; or its count of such sessions, .signedout, which holds the next back until its wait is past)
      # (its count holds only at the digest it names, as controller-run.sh reads it: the last tick's, the heartbeat's)
      signedout_="" outdigest_="" outkind_=""
      if [ -f "$base.signedout" ] && [ ! -L "$base.signedout" ] && read -r signedout_ _ outdigest_ outkind_ < "$base.signedout" && [[ "$signedout_" =~ ^[0-9]{1,4}$ ]] && [ "$signedout_" -ge 1 ] \
        && [[ "$outkind_" =~ ^(error|role)?$ && "$outdigest_" =~ ^[0-9a-f]{64}$ ]] && grep -a -q -E " digest=$outdigest_ " "$base.heartbeat" 2> /dev/null; then
        if [ "$outkind_" = role ] && [ "$(grep -a -m 1 '^session=' "$conf" 2> /dev/null | tr -d '\r' | cut -d= -f2-)" != code ]; then
          echo "But a role's AI ENDED IN ERROR at the last $((10#$signedout_)) sessions (the replies below say what it said first). Nothing to do: the session is woken again by itself, half an hour later at the earliest, then an hour, two, four at most; rm $base.signedout wakes it at the next tick."
        elif [ "$outkind_" = role ]; then
          echo "But a role's AI ENDED IN ERROR at the last $((10#$signedout_)) sessions (the replies below say what it said first). Nothing to do: it is run again by itself, half an hour later at the earliest, then an hour, two, four at most; rm $base.signedout has it run at the next tick."
        elif [ "$outkind_" = error ]; then
          echo "But the session's AI ENDED IN ERROR at the last $((10#$signedout_)) sessions (its quota, its service or a crash: the replies below say what it said first). Nothing to do: it is woken again by itself, half an hour later at the earliest, then an hour, two, four at most; rm $base.signedout wakes it at the next tick."
        else
        echo "But the session's AI was NOT SIGNED IN where the scheduler runs it at the last $((10#$signedout_)) sessions: sign it in once, in a bash terminal of yours (Git Bash or WSL on Windows, never PowerShell), as the account the scheduler runs as (for Claude: claude auth login), so that its sign-in is kept on disk; never a token in an environment variable, the entry or a file (docs/controller.md, \"The schedule\"). Nothing such a session said is acted on; if its sign-in ran out on the way, it may already have done some of its work: look at the project on GitHub. Until a session finds it signed in, the next is woken half an hour later at the earliest, then an hour, two, four at most; once it is signed in, rm $base.signedout wakes it at the next tick."
        fi
      elif [ "$code" = 10 ] && [ ! -L "$base.journal" ] && tail -n 1 "$base.journal" 2> /dev/null | grep -a -q 'session (its AI is not signed in where the scheduler runs it'; then
        echo "But the session's AI is NOT SIGNED IN where the scheduler runs it: sign it in once, in a bash terminal of yours (Git Bash or WSL on Windows, never PowerShell), as the account the scheduler runs as (for Claude: claude auth login), so that its sign-in is kept on disk; never a token in an environment variable, the entry or a file (docs/controller.md, \"The schedule\"). Nothing the session said is acted on; if its sign-in ran out on the way, it may already have done some of its work: look at the project on GitHub."
      fi
      # (the sessions that queued no key, counted by controller-run.sh: from two in a row, it wakes the session less often,
      # at the hive's commit and with the config the last tick ran with; another of either wakes it at once)
      if [ -f "$base.unjournaled" ] && [ ! -L "$base.unjournaled" ] && read -r misses_ _ hive_ digest_ _ < "$base.unjournaled" \
        && [[ "$misses_" =~ ^[0-9]{1,4}$ ]] && [ "$misses_" -ge 2 ] \
        && [[ "$digest_$hive_" =~ ^[0-9a-f]{104}$ ]] && grep -a -q -E " digest=$digest_ .* hive=$hive_\$" "$base.heartbeat" 2> /dev/null; then
        echo "The last $misses_ sessions, woken for the same items, told nothing: it is woken for them less often (an hour, then longer, a day at most) until they, the hive or the config change; controller.sh retry <owner/name> <key> wakes it at the next tick."
      fi
    fi
    # (a role that failed since the session was last woken: role.sh's own line, CANNOT (no answer read) or FAILED (it answered
    # cannot), in the journal after the tick that woke the session (controller-run.sh puts it there), or still waiting in
    # .role-errors (a role run by hand, or a session at work))
    woke_="$(grep -a -n ' code=10 ' "$base.journal" 2> /dev/null | tail -n 1 | cut -d: -f1)"
    failed_="$( { if [ -n "$woke_" ] && [ ! -L "$base.journal" ]; then tail -n "+$woke_" "$base.journal"; fi
                  if [ -f "$base.role-errors" ] && [ ! -L "$base.role-errors" ]; then cat "$base.role-errors"; fi; } 2> /dev/null \
      | grep -a -E '^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z role (reviewer|pin-reader|cutter) (CANNOT|FAILED): ' | tail -n 1 | cut -c1-400 | tr -c '\n\40-\176' '?')"
    [ -z "$failed_" ] || echo "A ROLE FAILED since the session was last woken: $failed_ (more in the session's last replies, below)."
    if [ -f "$base.seen/orders" ]; then
      alone="$(grep -E '^(publish|revert|cut|records_cross|regressions|recut_released|pin)=yes$' "$base.seen/orders" | cut -d= -f1 | tr '\n' ' ')"
      echo "Alone, it may: ${alone:-nothing }(the project's hive/controller.json, changed by a pull request you merge)."
      ! grep -q -x 'paused=yes' "$base.seen/orders" || echo "It is PAUSED by your orders."
    fi
    # The private check's self-test (private-check.sh --self-test, which the person runs once): its record, read against the
    # bytes of the check the config names now. A guard against redoing the proof, never a yes of the person's.
    check="$(grep -a -m 1 '^private_check=' "$conf" 2>/dev/null | cut -d= -f2- | tr -d '\r')"
    proven=""
    if [ -f "$base.check-proven" ] && [ ! -L "$base.check-proven" ]; then proven="$(head -c 400 "$base.check-proven" | head -n 1)"; fi
    if [ -z "$check" ]; then
      echo "No private check is named in the config: nothing is published alone."
    elif [ ! -f "$check" ] || [ ! -r "$check" ]; then
      echo "Your private check, $check, is not there or cannot be read: nothing is published alone. Put it back, or give another and prove it, in your own terminal: bash ~/.hive/controller/hive/tools/hive/controller.sh install $project --private-check <the file> --self-test <an accepted commit> <the published tip>."
    elif no_self_test "$check" && [[ ! "$proven" =~ \ check=$(file_sha256 "$check" 2>/dev/null)\  ]]; then
      echo "Your private check is NOT PROVEN on this machine, and cannot be: $NO_SELF_TEST. Then give that file and prove it, in your own terminal: bash ~/.hive/controller/hive/tools/hive/controller.sh install $project --private-check <the new file> --self-test <an accepted commit> <the published tip>. Until then nothing is published alone."
    elif [[ "$proven" =~ ^proven\ at=([0-9TZ:-]{20})\ check=([0-9a-f]{64})\ commit=([0-9a-f]{40})\ published=[0-9a-f]{40}\ wrong=[0-9a-f]{40}$ ]]; then
      if [ -f "$check" ] && [ "$(file_sha256 "$check" 2>/dev/null)" = "${BASH_REMATCH[2]}" ]; then
        echo "Your private check is PROVEN: its self-test gave PASS on ${BASH_REMATCH[3]:0:12} and FAIL on a copy one digit wrong, at ${BASH_REMATCH[1]}, for the check as it is now (no need to run it again)."
      else
        echo "Your private check's self-test record (${BASH_REMATCH[1]}) is of other bytes than the check the config names now: run its self-test again, in your own terminal (bash ~/.hive/controller/hive/tools/hive/controller.sh install $project --self-test <an accepted commit> <the published tip>, the line your AI gives you with both commits written in): until then nothing is published alone."
      fi
    else
      echo "Your private check is NOT PROVEN on this machine yet: run its self-test once, in your own terminal (bash ~/.hive/controller/hive/tools/hive/controller.sh install $project --self-test <an accepted commit> <the published tip>, the line your AI gives you with both commits written in): until then nothing is published alone."
    fi
    if [ -f "$base.seen/orders" ] && grep -q -x 'publish=no' "$base.seen/orders"; then
      echo "It publishes nothing alone (publish no), and its tick runs no private check. Once the check is proven, the way to publish is a pull request that sets \"publish\": \"yes\" in hive/controller.json, which you merge (the architect's guide, section 11, step 4); controller.sh release is only for a commit a check failed or the reviewer held, which you read."
    fi
    if [ -f "$base.out" ]; then
      echo "Waiting for you: $(grep -a -c '^HELD ' "$base.out") item(s) already told to you; $(grep -a -c '^DUE ' "$base.out") item(s) for the session at its next wake."
    fi
    echo
    echo "== the config ($conf)"
    if [ -f "$conf" ]; then tr -d '\r' < "$conf" | grep -a -v '^#'; else echo "none: the bootstrap writes it"; fi
    echo "== its digest now"
    # (no terminal here, an AI's shell: the tick prints a digest at the person's terminal alone, which says nothing of the config)
    if found="$(digest 2>&1)"; then echo "${found##*$'\n'}"
    elif [[ $'\n'"$found" == *$'\n'"CANNOT tty"* ]]; then echo "shown at your own terminal alone (controller.sh show there, or controller.sh digest)"
    else echo "$found"; echo "(the tick refuses this config)"; fi
    echo "== the orders, as the last tick read them on the published branch"
    if [ -f "$base.seen/orders" ]; then head -c 4096 "$base.seen/orders" | tr -c '\n\40-\176' '?'; else echo "none read yet"; fi
    echo "== the last tick (time, exit code, digest, machine, the hive's commit)"
    if [ -f "$base.heartbeat" ]; then head -c 4096 "$base.heartbeat" | tr -c '\n\40-\176' '?'; else echo "none yet"; fi
    echo "== the last ticks (time, code, items due, failures, the day's items read)"
    if [ -f "$base.journal" ]; then tail -n 10 "$base.journal" | cut -c1-300 | tr -c '\n\40-\176' '?'; else echo "none yet"; fi
    echo "== the session's last replies (newest first)"
    if [ -f "$base.replies" ] && [ ! -L "$base.replies" ]; then head -n 30 "$base.replies" | cut -c1-300 | tr -c '\n\40-\176' '?'; else echo "none yet"; fi
    echo "== what is due now (the session acts on it; what is the person's it tells them)"
    if [ -f "$base.out" ]; then
      found="$({ grep -a -E '^(WAIT|CANNOT) ' "$base.out"; grep -a -E '^(DUE|HELD) ' "$base.out"; } | head -n 40 | tr -c '\n\40-\176' '?' | cut -c1-200)"
      if [ -n "$found" ]; then echo "$found"; else echo "nothing"; fi
    else echo "no tick yet"; fi ;;
  *) stop "a command controller.sh does not have (install, digest, set, show, release, retry)" ;;
esac
