#!/usr/bin/env bash
# The person's tool for the controller's config on this machine (docs/controller.md, "The machine's config"):
#
#   controller.sh digest <owner/name>               the digest of the config and the private check as they are now
#   controller.sh set <owner/name> <key>=<value>    one key of the config changed (an empty value takes an optional key out)
#   controller.sh show <owner/name>                 the config, the orders the last tick read, its last ticks, what is due
#   controller.sh retry <owner/name> <key>          an item told (a failure, or one waiting on the person) wakes the session again
#
# set shows the change, asks the person's own yes, typed at their terminal (/dev/tty: an AI's shell, a schedule has none, and a
# yes an AI relays is not one), has the tick's own rules check the new config (controller-tick.sh --print-digest), and writes it
# only if they hold; it then prints the new digest and the schedule's command line that carries it, and under cron the whole entry
# for this machine with the one line that installs it (entry, below). The schedule entry the
# person installed carries the old one, so a scheduled tick refuses with CANNOT conf until the person installs the new
# entry (with the AI scheduler, a change of the scheduled task, which the app asks the person for): nothing repairs that
# by itself. The controller's session never runs set: it is the person's, or their AI's at their word.
# set refuses an AI that does not run as the controller's session and roles call it, Claude Code's headless mode (claude
# -p): asked of its --help alone, no model called (ai_runs).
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

confirm() {  # confirm WHAT: the person's own yes, typed at their terminal; no terminal (an AI's shell, a schedule): refused
  local said=""
  { exec 3<> /dev/tty; } 2> /dev/null || stop "$1 asks the person's own yes, typed at their terminal, and there is none here: the person runs this command in their own terminal (a yes an AI relays is not one)"
  printf '%s\nType yes to go on: ' "$1" >&3
  IFS= read -r -t 600 said <&3 || said=""  # (ten minutes, then no yes: a prompt left alone blocks nothing)
  exec 3>&-
  [ "$said" = yes ] || stop "not confirmed: nothing changed"
}

[ $# -ge 2 ] || stop "controller.sh digest|set|show|release|retry <owner/name> [<key>=<value>|<commit>|<key>]"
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
# session and its roles call it: Claude Code's print mode, « <ai> -p <prompt> » with --permission-mode dontAsk and
# --allowedTools (docs/controller.md, "The schedule" and "The roles"). Asked of its --help alone, with no input and 20
# seconds at most: no model is called, no sign-in needed. Only where one must run here: the os-scheduler mode, or an ai the
# config names. Status 0; else one plain sentence on standard output, and status 1. (A simulated trial of 18 December
# 2026: an architect who worked with another assistant had the controller's roles run by Claude Code, which no text said.)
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
  for word in --print --permission-mode dontAsk; do grep -a -q -F -e "$word" "$said" || missing="$missing${missing:+, }$word"; done
  grep -a -q -F -e --allowedTools "$said" || grep -a -q -F -e --allowed-tools "$said" || missing="$missing${missing:+, }--allowedTools"
  helped="$(head -c 4096 "$said" | head -n 1 | tr -c '\40-\176' '?' | cut -c1-120)"
  rm -f "$said"
  [ "$code" != 124 ] || { echo "the AI the config names, $found, gave no answer to --help within 20 seconds: $needs"; return 1; }
  [ -z "$missing" ] && [ "$code" = 0 ] && return 0
  echo "the AI the config names, $found, does not run as the controller calls it: its --help (\"$helped\") names no ${missing:-option, and ended with $code}; $needs"
  return 1
}

digest() {  # the tick's own reading: its digest line, or its CANNOT line and the status 2
  local said
  said="$(bash "$tick" "$project" --print-digest 2>&1)"
  if [[ "$said" =~ ^digest\ ([0-9a-f]{64})$ ]]; then printf '%s' "${BASH_REMATCH[1]}"; return 0; fi
  printf '%s\n' "$said" | head -n 3 >&2
  return 2
}

# run_minutes: the minute of the hour, on this machine's clock (cron's), at which each of the project's latest runs of
# hive.yml began, one a line, as GitHub tells the config's gh (its gh_config_dir, never a token of this shell's): asked
# once, given 20 seconds; nothing where it cannot be read. (A run holds the window from its start until its writing is
# over, and asks for the next one next_minutes after its start: the starts are what is known of the run's schedule.)
run_minutes() {
  local gh folder said pid waited=0 at epoch minute q_
  gh="$(grep -a -m 1 '^gh=' "$conf" 2>/dev/null | cut -d= -f2- | tr -d '\r')"
  folder="$(grep -a -m 1 '^gh_config_dir=' "$conf" 2>/dev/null | cut -d= -f2- | tr -d '\r')"
  [[ "$gh" =~ ^/ ]] && [ -f "$gh" ] && [ -x "$gh" ] || return 0
  said="$(mktemp "$base.runs.XXXXXX" 2> /dev/null)" || return 0
  if [ -n "$folder" ]; then set -- GH_CONFIG_DIR="$folder"; else set -- -u GH_CONFIG_DIR; fi
  env -u GH_TOKEN -u GITHUB_TOKEN -u GH_ENTERPRISE_TOKEN -u GITHUB_ENTERPRISE_TOKEN -u GH_HOST -u GH_REPO "$@" GH_PROMPT_DISABLED=1 \
    "$gh" api --method GET "repos/$project/actions/workflows/hive.yml/runs?per_page=10" --jq '.workflow_runs[].run_started_at' \
    > "$said" 2> /dev/null < /dev/null &
  pid=$!
  while kill -0 "$pid" 2> /dev/null && [ "$waited" -lt 20 ]; do  # (the first second in tenths: an answer that comes at once waits no whole second)
    if [ "$waited" = 0 ]; then for q_ in 1 2 3 4 5 6 7 8 9 10; do kill -0 "$pid" 2>/dev/null || break; sleep 0.1; done; else sleep 1; fi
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

# entry DIGEST: the schedule's entry for this machine, whole (docs/controller.md, "The schedule"), printed after the person's
# yes as the digest is. In the os-scheduler mode, under cron (Linux, WSL, macOS): its time fields from the config's pace,
# its minutes half-way between the project's runs where their latest starts can be read (run_minutes: a tick while a run
# goes only waits for it, and a pace equal to next_minutes keeps it there), else from minute 0; --path for the folders of
# docker and of the AI that cron's short PATH lacks, HIVE_IN_WSL=yes in WSL (the cutter's script refuses WSL's bash
# otherwise), and the one line that installs it with no editor, in place of this project's earlier entry (each set changes
# the digest). It installs nothing: the person runs that line. Elsewhere, where the doc gives it.
entry() {
  local mode pace fields hours run folder found folders="" paths="" odd="" wsl="" line safe='^[A-Za-z0-9/_.+-]+$' plain='^(~/|/)[A-Za-z0-9/_.+-]+$'
  local period starts chosen="" minutes="" began m
  mode="$(grep -a -m 1 '^mode=' "$conf" 2>/dev/null | cut -d= -f2 | tr -d '\r')"
  [ "$mode" = os-scheduler ] || return 0
  case "$(uname -s 2>/dev/null)" in
    Linux|Darwin) ;;
    *) echo "the entry: a task of Windows' Task Scheduler that runs the os-scheduler command above (docs/controller.md, \"The schedule\")"; return 0 ;;
  esac
  pace="$(grep -a -m 1 '^pace_minutes=' "$conf" 2>/dev/null | cut -d= -f2 | tr -d '\r')"
  [[ "$pace" =~ ^[0-9]{1,4}$ ]] && pace=$((10#$pace)) || pace=0
  if [ "$pace" -ge 5 ] && [ "$pace" -lt 60 ] && [ $((60 % pace)) -eq 0 ]; then fields="*/$pace * * * *" period=$pace
  elif [ "$pace" -ge 60 ] && [ "$pace" -le 1440 ] && [ $((pace % 60)) -eq 0 ] && [ $((24 % (pace / 60))) -eq 0 ]; then  # (hours that divide a day: */5 would fire at 20 then at 0)
    hours=$((pace / 60)) period=60
    if [ "$hours" -eq 1 ]; then fields="0 * * * *"; elif [ "$hours" -eq 24 ]; then fields="0 0 * * *"; else fields="0 */$hours * * *"; fi
  else
    echo "cron: no even entry for a pace of $pace minutes: a pace that divides 60, or a whole number of hours that divides 24 (controller.sh set $project pace_minutes=<it>), or the minutes listed by hand (docs/controller.md, \"The schedule\")"
    return 0
  fi
  # (the minutes away from the project's runs: three starts read at least, else the fields above, from minute 0)
  starts="$(run_minutes)"
  if [ "$(printf '%s\n' $starts | grep -c .)" -ge 3 ]; then chosen="$(quiet_minute "$period" $starts)"; fi
  if [ -n "$chosen" ]; then
    for ((m = chosen; m < 60; m += period)); do minutes="${minutes:+$minutes,}$m"; done
    case "$fields" in "*/"*) fields="$minutes * * * *" ;; *) fields="$chosen ${fields#0 }" ;; esac
    began="$(printf '%s\n' $starts | sort -n -u | tr '\n' ',')"
  fi
  # (the script by the controller's clone's own path, ~ as cron's shell reads it, where this is that clone)
  run="$here/controller-run.sh"
  [ "$here" != "$(cd "$HOME/.hive/controller/hive/tools/hive" 2>/dev/null && pwd -P)" ] || run="~/.hive/controller/hive/tools/hive/controller-run.sh"
  # (the folders of docker and of the AI, as this terminal's PATH finds them, but those cron's own PATH holds)
  found="$(grep -a -m 1 '^ai=' "$conf" 2>/dev/null | cut -d= -f2- | tr -d '\r')"
  [ -n "$found" ] || found=claude
  # (the config's ai by its name, as controller-run.sh runs it, found on this PATH; by its whole path, that path)
  case "$found" in /*) ;; *) found="$(command -v "$found" 2>/dev/null)" ;; esac
  case "$found" in /*) ;; *) found=""; echo "(the AI: the config's ai, or claude where it names none, is not on this PATH: its folder is not in the entry; add --path <its folder> where cron's PATH lacks it)" ;; esac
  for folder in "$(dirname "$(command -v docker 2>/dev/null || echo .)")" "${found:+$(dirname "$found")}"; do
    case "$folder" in /*) ;; *) continue ;; esac
    case " $folders " in *" $folder "*) continue ;; esac
    folders="$folders $folder"
    case "$folder" in /usr/bin|/bin) continue ;; esac
    if [[ "$folder" =~ $safe && ! "$folder" =~ : ]]; then paths="$paths --path $folder"; else odd="$odd $folder"; fi
  done
  if { [ -n "${WSL_DISTRO_NAME:-}${WSL_INTEROP:-}" ] || [ -e /proc/sys/fs/binfmt_misc/WSLInterop ]; }; then wsl="HIVE_IN_WSL=yes "; fi
  line="$fields ${wsl}bash $run $project --digest $1$paths"
  echo "the entry for cron (os-scheduler), every $pace minutes:"
  echo "  $line"
  [ -z "$chosen" ] || echo "(its minutes, ${fields%% *}: half-way between the project's runs, whose latest starts on GitHub were at minutes ${began%,} of the hour, as a tick while a run goes only waits for it; runs come a little later each day: when controller.sh show often says WAIT window, controller.sh digest $project gives new minutes)"
  [[ "$run" =~ $plain ]] || odd="$odd $run"
  if [ -n "$odd" ]; then
    echo "(a folder holds a space or a sign a cron line reads otherwise:$odd): write the entry by hand (crontab -e), with that folder"
  else
    echo "to install it in place of this project's earlier entry, with no editor, in a terminal of yours on this machine:"
    echo "  (crontab -l 2>/dev/null | grep -v -i -F 'controller-run.sh $project '; echo '$line') | crontab -"
  fi
  if [ "$(uname -s 2>/dev/null)" = Linux ]; then
    command -v crontab > /dev/null 2>&1 || echo "no crontab command on this machine: install cron first (on Ubuntu and in WSL: sudo apt install cron)"
    if pgrep -x cron > /dev/null 2>&1 || pgrep -x crond > /dev/null 2>&1; then echo "cron runs on this machine."
    else echo "cron does not seem to run on this machine, and the entry ticks only where it does: start it (sudo service cron start; with systemd: sudo systemctl enable --now cron)."; fi
  fi
  [ -z "$wsl" ] || echo "in WSL, cron ticks only while the distribution is awake (a terminal of it left open, or vmIdleTimeout=-1 in the Windows user's .wslconfig, read when WSL starts again); only for a person who also uses Windows' PowerShell, a Task Scheduler entry that wakes it at each tick, not tried for real yet (docs/controller.md, \"The schedule\")."
  return 0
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
    # (the AI the config will name, as the session and the roles call it: refused before the yes, the config as it was)
    after_ai="$(grep -a -m 1 '^ai=' "$conf" | cut -d= -f2- | tr -d '\r')" after_mode="$(grep -a -m 1 '^mode=' "$conf" | cut -d= -f2- | tr -d '\r')"
    [ "$key" != ai ] || after_ai="$value"
    [ "$key" != mode ] || after_mode="$value"
    said="$(ai_runs "$after_ai" "$after_mode")" || stop "$said"
    echo "in $conf:"
    echo "  - ${before:-$key (absent)}"
    echo "  + ${after:-$key (absent)}"
    if [ "$key" = private_check ] && [ -n "$value" ]; then  # (it runs on this machine: the person reads what they say yes to)
      # (the project's part alone when the rest is the hive's skeleton beside this script, byte for byte; else the whole)
      if grep -q -E '^# -+ FILLED by the bootstrap' "$shown" && grep -q -E '^# -+ FILLED \(end\)' "$shown" && [ -f "$here/private-check.sh" ] \
         && cmp -s <(sed '/^# -* FILLED by the bootstrap/,/^# -* FILLED (end)/d' "$shown") \
                   <(sed '/^# -* FILLED by the bootstrap/,/^# -* FILLED (end)/d' "$here/private-check.sh"); then
        echo "the part of $value written for this project, which runs on this machine (the rest is the hive's skeleton):"
        sed -n '/^# -* FILLED by the bootstrap/,/^# -* FILLED (end)/p' "$shown" | head -n 400 | tr -c '\n\t -~' '?'
        lines="$(sed -n '/^# -* FILLED by the bootstrap/,/^# -* FILLED (end)/p' "$shown" | wc -l | tr -d ' ')"
        [ "${lines:-0}" -le 400 ] || echo "(and $((lines - 400)) more lines of it, not shown here: read them in $value before your yes)"
      else
        echo "the whole of $value, which runs on this machine:"
        # (800 lines: the hive's skeleton itself is above 400, and a change of it is what the person must see whole)
        head -n 800 "$shown" | tr -c '\n\t -~' '?'
        lines="$(wc -l < "$shown" | tr -d ' ')"
        [ "${lines:-0}" -le 800 ] || echo "(and $((lines - 800)) more lines, not shown here: read them in $value before your yes)"
      fi
    fi
    confirm "This changes the controller's config: the scheduled tick then refuses until you put the new digest in its entry."
    # One set at a time; the new config made beside the old one and put in its place by a rename; the old one kept to put back.
    mkdir "$base.set-lock" 2> /dev/null || stop "another set of this project goes ($base.set-lock: remove it if none does)"
    trap 'rm -f "${new:-}" "${shown:-}" "$base.check-confirmed.new" "$base.check-confirmed.previous"; rmdir "$base.set-lock" 2> /dev/null' EXIT
    new="$(mktemp "$conf.new.XXXXXX")" || stop "the new config could not be written"
    { grep -a -v "^$key=" "$conf" | tr -d '\r'; [ -z "$after" ] || printf '%s\n' "$after"; } > "$new" || stop "the new config could not be written"
    # (the private check the person read and said yes to: the SHA-256 of the bytes shown, which digest and the tick hold it
    # to; put in place with the config, and put back with it)
    had_record=0; [ ! -f "$base.check-confirmed" ] || { cp -p "$base.check-confirmed" "$base.check-confirmed.previous" && had_record=1; } \
      || stop "the private check's record could not be kept"
    if [ -n "$shown" ]; then
      sum="$(file_sha256 "$shown")"; [[ "$sum" =~ ^[0-9a-f]{64}$ ]] || stop "the private check's SHA-256 could not be made"
      printf '%s\n' "$sum" > "$base.check-confirmed.new" && mv -f "$base.check-confirmed.new" "$base.check-confirmed" \
        || stop "the private check's SHA-256 could not be kept"
    fi
    if ! { cp -p "$conf" "$conf.previous" && mv -f "$new" "$conf"; }; then
      if [ "$had_record" = 1 ]; then mv -f "$base.check-confirmed.previous" "$base.check-confirmed"; else rm -f "$base.check-confirmed"; fi
      stop "the new config could not be put in place"
    fi
    if ! found="$(digest)"; then
      mv -f "$conf.previous" "$conf"
      if [ "$had_record" = 1 ]; then mv -f "$base.check-confirmed.previous" "$base.check-confirmed"; else rm -f "$base.check-confirmed"; fi
      stop "the tick's rules refuse it (its line above): the config is as it was"
    fi
    rm -f "$base.check-confirmed.previous"
    echo "changed in $conf."
    printf 'new digest %s\n' "$found"
    echo "the scheduled tick now refuses (CANNOT conf) until the person puts the new digest in its entry:"
    printf '  os-scheduler: bash %s/controller-run.sh %s --digest %s\n' "$here" "$project" "$found"
    printf '  ai-scheduler: step 0 of the task'"'"'s prompt: bash %s %s --digest %s\n' "$tick" "$project" "$found"
    entry "$found"
    echo "(to go back: mv $conf.previous $conf, and the old entry holds again; a private check changed: set it again, for your yes)" ;;
  release)  # (a commit a check failed or the reviewer held, which the person read: publish.sh may publish past it again)
    [ $# -eq 1 ] && [[ "$1" =~ ^[0-9a-f]{40}$ ]] || stop "release takes the commit, forty hexadecimal digits"
    held="$(head -n 1 "$base.reviewed/$1" 2>/dev/null)"
    [ -n "$held" ] || held="$(cat "$base.checked/$1"-* 2>/dev/null | head -n 1)"
    echo "the commit $1: ${held:-nothing held by this machine}"
    confirm "This releases the commit $1: publish.sh then publishes it, or past it, as if its check and its reviewer had passed it."
    mkdir -p "$base.released" && [ ! -L "$base.released" ] && : > "$base.released/$1" || stop "it could not be written"
    echo "released: $1" ;;
  retry)  # (an item told, its key in due's arguments: taken out at the next tick, which then wakes the session for it again;
    # no yes asked: it only lets the session try again what the orders already allow it to)
    [ $# -eq 1 ] && [[ "$1" =~ ^[a-z][a-z-]{0,15}:[A-Za-z0-9._:+-]{1,80}$ ]] || stop "retry takes the item's key, as its DUE line's key= field gives it"
    [ ! -L "$base.told-new" ] || stop "$base.told-new is a link: not a file of the controller's"
    printf 'retry %s\n' "$1" >> "$base.told-new" || stop "it could not be written"
    rm -f "$base.unjournaled"  # (and the sessions that queued no key forgotten: the next tick wakes it at once)
    rm -f "$base.signedout"    # (and those whose AI was not signed in: the person has signed it in, or will be told again)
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
      signedout_="" outdigest_=""
      if [ -f "$base.signedout" ] && [ ! -L "$base.signedout" ] && read -r signedout_ _ outdigest_ _ < "$base.signedout" && [[ "$signedout_" =~ ^[0-9]{1,4}$ ]] && [ "$signedout_" -ge 1 ] \
        && [[ "$outdigest_" =~ ^[0-9a-f]{64}$ ]] && grep -a -q -E " digest=$outdigest_ " "$base.heartbeat" 2> /dev/null; then
        echo "But the session's AI was NOT SIGNED IN where the scheduler runs it at the last $((10#$signedout_)) sessions, which did nothing: sign it in once, in a bash terminal of yours (Git Bash or WSL on Windows, never PowerShell), as the account the scheduler runs as (for Claude: claude auth login), so that its sign-in is kept on disk; never a token in an environment variable, the entry or a file (docs/controller.md, \"The schedule\"). Until a session finds it signed in, the next is woken half an hour later at the earliest, then an hour, two, four at most; once it is signed in, rm $base.signedout wakes it at the next tick."
      elif [ "$code" = 10 ] && [ ! -L "$base.journal" ] && tail -n 1 "$base.journal" 2> /dev/null | grep -a -q 'session (its AI is not signed in where the scheduler runs it'; then
        echo "But the session's AI is NOT SIGNED IN where the scheduler runs it, and did nothing: sign it in once, in a bash terminal of yours (Git Bash or WSL on Windows, never PowerShell), as the account the scheduler runs as (for Claude: claude auth login), so that its sign-in is kept on disk; never a token in an environment variable, the entry or a file (docs/controller.md, \"The schedule\")."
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
    elif [[ "$proven" =~ ^proven\ at=([0-9TZ:-]{20})\ check=([0-9a-f]{64})\ commit=([0-9a-f]{40})\ published=[0-9a-f]{40}\ wrong=[0-9a-f]{40}$ ]]; then
      if [ -f "$check" ] && [ "$(file_sha256 "$check" 2>/dev/null)" = "${BASH_REMATCH[2]}" ]; then
        echo "Your private check is PROVEN: its self-test gave PASS on ${BASH_REMATCH[3]:0:12} and FAIL on a copy one digit wrong, at ${BASH_REMATCH[1]}, for the check as it is now (no need to run it again)."
      else
        echo "Your private check's self-test record (${BASH_REMATCH[1]}) is of other bytes than the check the config names now: run its self-test again (bash $check --self-test <an accepted commit> <the published tip>, the line your AI gives you with both commits written in)."
      fi
    else
      echo "Your private check is NOT PROVEN on this machine yet: run its self-test once, in your own terminal (bash $check --self-test <an accepted commit> <the published tip>, the line your AI gives you with both commits written in)."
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
    if found="$(digest 2>&1)"; then echo "$found"
    elif [[ "$found" == "CANNOT tty"* ]]; then echo "shown at your own terminal alone (controller.sh show there, or controller.sh digest)"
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
  *) stop "a command controller.sh does not have (digest, set, show, release, retry)" ;;
esac
