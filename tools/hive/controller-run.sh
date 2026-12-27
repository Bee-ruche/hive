#!/usr/bin/env bash
# The one command a schedule entry runs in the os-scheduler mode (docs/controller.md, "The schedule"):
#
#   controller-run.sh <owner/name> --digest <digest> [--ai <command>] [--path <folder>]...
#
# It runs the tick beside it (controller-tick.sh, same project and digest) and, only when the tick ends with 10, wakes
# the session: the headless AI (the config's ai; else --ai, or `claude`; it is called as `<command> -p <prompt>`) with the prompt
# of docs/controller.md ("The session"), read from this very clone of the hive at the commit the tick took, the project
# and the digest put in its place-holders, its step 0 (the ai-scheduler mode's) put as "the tick has run". No prompt is ever written into a schedule entry or into a file of the
# person's: the entry carries the project, the digest and, where the scheduler's PATH lacks them, the folders of docker
# and of the AI (--path, put first on PATH), and nothing that a shell would read twice.
#
# Where the machine's config says session=code, the session is no AI: tools/hive/controller-step.sh, beside this one, run in
# its place and in the same bounds, takes the same table step by step, and its reply is read here just as an AI's
# (docs/controller.md, "The session in plain code"); only the roles it runs call a headless AI, by role.sh.
#
# One session at a time: while one is at work (its run alive, or what its session started), a run ticks but wakes no other. The session's reply
# (what it tells the person) is kept at ~/.hive/controller/<owner>__<name>.replies, the last 400 lines, which
# controller.sh show prints. It ends with the tick's code, or with the AI's when it woke one, or with 2 when the session
# said it had no shell (its reply's last line CANNOT shell) or that its AI was not signed in, or gave no reply at all, or
# with 11 when it woke none: a session still at work, the last sessions, woken for the same items, ended with no JOURNAL
# line (docs/controller.md, "Told keys, and trying again"), or the AI failed the last time (not signed in, ended in error),
# less than its wait ago (docs/controller.md, "The AI signed in, for the scheduler"). Under session=code a role's AI that
# failed holds back the roles alone: the session is run, and the code is 11 where it found nothing else to do.
#
# bash reads a script as it runs it, and the tick checks out the hive's advised commit, which rewrites this very file:
# all of it is in main, read whole before it runs. tools/hive/test_hive.py (TestTheControllerRun) runs it.
{ builtin set +x +v +a; } 2>/dev/null
builtin unset BASH_ENV ENV CDPATH
for imported in $(builtin compgen -A function); do builtin unset -f "$imported"; done

SESSION_SECONDS=2700  # the most one session may take (stopped past it, with what it started in its process group)
SIGNEDOUT_FIRST=1800  # after a session whose AI failed (not signed in, or ended in error), the wait before the next (doubled at each, up to:)
SIGNEDOUT_MOST=14400
PROBE_MOST=180  # the most role.sh's probe of a role's AI may take, its own two minutes with what it makes ready
JOURNAL_ITEMS=20  # the items of a JOURNAL line held, the first ones: those after wake the next session again (not held)
JOURNAL_CHARS=2400  # the JOURNAL line read, up to its last ";" within them

# The session's lock (main, "One session at a time"): its file pid holds the process id of the run that holds it, then
# this machine's name and the bash that ran it (as the tick's busy mark: an id of another machine's or another bash's
# processes says nothing here), and, once the session has ended with something of its process group still alive, that
# group. lock_held LOCK: status 0 while the lock may be held: its run lives (this machine says so, or cannot tell), or the
# group it kept does; a lock with no owner written yet, a minute; none longer than a run lasts (SESSION_SECONDS, a
# quarter of an hour more), whatever it holds, so that a process id taken again after a reboot holds nothing for good.
lock_held() {
  local owner where group most=$(( SESSION_SECONDS / 60 + 15 ))
  if [ ! -f "$1/pid" ] || [ -L "$1/pid" ]; then [ -z "$(find "$1" -maxdepth 0 -mmin +1 2>/dev/null)" ]; return; fi
  [ -z "$(find "$1/pid" -maxdepth 0 -mmin +"$most" 2>/dev/null)" ] || return 1
  owner="$(head -n 1 "$1/pid" 2>/dev/null | head -c 20 | tr -cd '0-9')"
  where="$(sed -n 2p "$1/pid" 2>/dev/null)" group="$(sed -n 3p "$1/pid" 2>/dev/null | tr -cd '0-9' | head -c 20)"
  [ -n "$owner" ] && [ "$where" = "where=$(uname -n 2>/dev/null) $BASH" ] || return 0
  [[ "$(LC_ALL=C kill -0 "$owner" 2>&1)" == *"No such process"* ]] || return 0
  [ -z "$group" ] || group_gone "$group" || return 0
  return 1
}
group_gone() {  # group_gone PGID: no process of that group lives (where /proc says each one's state and group, as on Linux, a
  # zombie, ended and not reaped yet by a parent that never waits, lives no more)
  local stat_ line_ state_
  [[ "$(LC_ALL=C kill -0 -- "-$1" 2>&1)" != *"No such process"* ]] || return 0
  [ -r /proc/self/stat ] || return 1
  for stat_ in /proc/[0-9]*/stat; do
    IFS= read -r line_ < "$stat_" 2> /dev/null || continue
    line_="${line_##*) }"  # (« <state> <parent> <group> … » after the program's name, which may hold anything)
    state_="${line_%% *}" line_="${line_#* }"
    line_="${line_#* }"
    [ "${line_%% *}" != "$1" ] || [ "$state_" = Z ] || return 1
  done
  return 0
}
let_go() {  # (the trap's) the lock let go, unless something its session started still lives (RUN_KEEP): the next run waits for it
  [ "$RUN_KEEP" = 1 ] || [ -z "$RUN_LOCK" ] || [ "$(head -n 1 "$RUN_LOCK/pid" 2>/dev/null)" != "$$" ] || rm -rf "$RUN_LOCK"
}
RUN_LOCK="" RUN_KEEP=0
# (a role's mark, role.sh's: the item its role works on. The acceptances are one item: due names the newest alone, whose range
# holds the others' diffs, so that a count for each would start again at each acceptance and never reach the third)
MARKS='(accept|pin|cutter:(backlog|[a-z0-9][a-z0-9-]{0,40}-[0-9]{4,6}))'
key_mark() {  # key_mark KEY: MARK, the mark of the role that works on the item of that key (empty: no role's)
  case "$1" in
    accept:*) MARK=accept ;;
    pin:retire:*) MARK="" ;;  # (a judge version to retire: told, no pin reader run)
    pin:*) MARK=pin ;;
    backlog:*) MARK=cutter:backlog ;;
    stuck:*|released:*) MARK="cutter:${1#*:}" ;;
    *) MARK="" ;;
  esac
}
role_counts() {  # role_counts FILE DIGEST: the lines of .role-failures that read, of this digest (read as untrusted)
  [ -f "$1" ] && [ ! -L "$1" ] || return 0
  head -c 8000 "$1" | grep -a -E "^[1-9] $MARKS $2\$" | tail -n 32
}

role_shown() {  # role_shown CONF MARK < role.sh's lines: each failure that nothing shows a working AI for (no role of the same model, the
  # config's for each, answered after it, and MARK's, whose probe answered, is of another) written « ? <mark> », a third strike too
  local reader cutter
  reader="$(grep -a -m 1 '^model_reviewer=' "$1" 2> /dev/null | cut -d= -f2- | tr -cd 'A-Za-z0-9._:-')"
  cutter="$(grep -a -m 1 '^model_cutter=' "$1" 2> /dev/null | cut -d= -f2- | tr -cd 'A-Za-z0-9._:-')"
  awk -v answered="$2" -v reader="$reader" -v cutter="$cutter" '
    function model(mark) { return mark ~ /^cutter:/ ? cutter : reader }
    BEGIN { if (answered != "") shown[model(answered)] = 1 }
    NF { said[++n] = $0; mark[n] = $NF }
    END {
      for (i = n; i >= 1; i--) if (said[i] ~ /^ok /) shown[model(mark[i])] = 1; else if (!(model(mark[i]) in shown)) said[i] = "? " mark[i]
      for (i = 1; i <= n; i++) print said[i]
    }'
}

released_since() {  # released_since BASE TIME: the person released a commit at TIME or later (controller.sh release writes its time, in
  # seconds, in .released/<commit>; a time ahead of this machine's clock says nothing)
  local file at
  [ -d "$1.released" ] && [ ! -L "$1.released" ] || return 1
  for file in "$1.released"/*; do
    [ -f "$file" ] && [ ! -L "$file" ] || continue
    at=""; IFS= read -r at < "$file"
    [[ "$at" =~ ^[1-9][0-9]{8,10}$ ]] && [ "$at" -ge "$2" ] && [ "$at" -le "$(date +%s)" ] && return 0
  done
  return 1
}

main() {
  set -u
  export LC_ALL=C
  umask 077  # (the session's reply, its errors and what the tick writes are the person's alone)
  local project digest="" ai=claude ai_given=0 said_ai rule here tick guide lower dir base pid prompt code reply settings model conf started group lock gitbash noshell last conf_gh conf_dir gh_folder profile home_said journal queued items part parts hive_at due_keys due_sum miss_count miss_at miss_sum waits n key word kept dropped item journal_ok later taken whole timed_out signedout out_count out_at out_digest out_wait out_kind out_old=0 ai_failed role_failed role_marks tell tell_role ended stuck spent role_said counts why_ MARK now_ gone told_roles by_code=0 step_failed=0 roles_held=0 unread=0 idle=0 asked as role_raw next_="the next session is woken" mute="" waited_for began again
  stop() { echo "controller-run.sh: $1" >&2; exit 2; }
  [ $# -ge 1 ] || stop "controller-run.sh <owner/name> --digest <digest> [--ai <command>] [--path <folder>]..."
  project="$1"; shift
  [[ "$project" =~ ^[A-Za-z0-9]([A-Za-z0-9-]{0,37}[A-Za-z0-9])?/[A-Za-z0-9._-]{1,100}$ && ! "$project" =~ \.[Gg][Ii][Tt]$ && ! "$project" =~ /\.+$ ]] \
    || stop "the project as owner/name"
  while [ $# -gt 0 ]; do
    case "$1" in
      --digest) [ $# -ge 2 ] || stop "--digest takes the digest"; digest="$2"; shift 2 ;;
      --ai) [ $# -ge 2 ] && [ -n "$2" ] && [[ ! "$2" =~ [[:cntrl:]] ]] || stop "--ai takes the AI's command, a name or a whole path"; ai="$2" ai_given=1; shift 2 ;;
      --path) [ $# -ge 2 ] && [ -d "$2" ] && [[ ! "$2" =~ [[:cntrl:]:] ]] || stop "--path takes a folder of this machine, as its shell writes it (/c/... in Git Bash), no colon"
              PATH="$2:$PATH"; shift 2 ;;
      *) stop "$1: an argument controller-run.sh does not take" ;;
    esac
  done
  [[ "$digest" =~ ^[0-9a-f]+$ && ${#digest} -eq 64 ]] || stop "--digest takes the digest controller.sh digest prints (64 hexadecimal digits)"
  # (on Windows, one home: Claude Code reads the ~ of the session's rules as the Windows profile, and the Task Scheduler's
  # entry starts there; the tick, the scripts and the files go by bash's HOME. A HOME the person set elsewhere splits them:
  # the rules would name files the tick never wrote. Refused, never guessed. The case of the letters aside, as Windows reads)
  case "${OSTYPE:-}" in
    msys*|cygwin*)
      if [ -n "${USERPROFILE:-}" ]; then
        # (both as Windows writes them whole, a short name (ROMEO~1) made long: cygpath -m -l, its letters as the system
        # writes them (under LC_ALL=C, an é comes out twice encoded); then the case aside, an É as an é: bash's own lower
        # case, in a UTF-8 locale)
        profile="$(LC_ALL= cygpath -m -l "$USERPROFILE" 2>/dev/null)" home_said="$(LC_ALL= cygpath -m -l "$HOME" 2>/dev/null)"
        lower_case() {  # (bash 4 and later, as Git Bash's, MSYS2's and Cygwin's: an É as an é; an older bash, ASCII alone)
          if [ "${BASH_VERSINFO[0]}" -ge 4 ]; then local LC_ALL=C.UTF-8; eval 'printf "%s" "${1,,}"'; else printf '%s' "$1" | tr '[:upper:]' '[:lower:]'; fi
        }
        [ -n "$profile" ] && [ -n "$home_said" ] && [ "$(lower_case "${profile%/}")" = "$(lower_case "${home_said%/}")" ] \
          || stop "CANNOT home: HOME ($HOME) is not the Windows profile ($USERPROFILE), which Claude Code reads as the ~ of the session's rules: take out the HOME you set, or set it to the profile, and run Git Bash, not Cygwin, whose HOME is /home (docs/controller.md, \"One home, on Windows\")"
      fi ;;
  esac
  export PATH
  here="$(cd "$(dirname "${BASH_SOURCE[0]}")" 2>/dev/null && pwd -P)" || stop "the folder of this script cannot be found"
  tick="$here/controller-tick.sh" guide="$here/../../docs/controller.md"
  [ -f "$tick" ] || stop "no controller-tick.sh beside this script"
  # The bound on the session: tools/hive/bounded.sh, beside this script, read before the tick checks out another commit (its
  # process group, and on Windows the tree Windows knows, killed past the bound)
  . "$here/bounded.sh" 2> /dev/null && declare -F bounded_group > /dev/null && declare -F kill_group > /dev/null && declare -F scrub > /dev/null \
    || stop "no tools/hive/bounded.sh beside this script"
  [ -n "${HOME:-}" ] && [ -d "$HOME/.hive/controller" ] || stop "no ~/.hive/controller: the bootstrap makes it"
  lower="$(printf '%s' "$project" | tr '[:upper:]' '[:lower:]')"
  dir="$HOME/.hive/controller" base="$HOME/.hive/controller/${lower/\//__}"

  began="$(date +%s)"  # (before the tick: what the session reads is the tick's)
  bash "$tick" "$project" --digest "$digest" < /dev/null > /dev/null 2>&1
  code=$?
  [ "$code" -eq 10 ] || return "$code"

  # (the config as this very tick read it and held it to the digest, its copy .seen/conf: never the file itself, which a
  # set may have changed since)
  conf="$base.seen/conf"
  [ -f "$conf" ] && [ ! -L "$conf" ] && [ ! -L "$base.seen" ] || stop "no copy of the config the tick read ($conf)"
  [ "$(grep -a -m 1 '^session=' "$conf" 2>/dev/null | tr -d '\r' | cut -d= -f2-)" != code ] || { by_code=1; next_="the roles are run again"; }

  # (a session whose AI is not signed in where the scheduler runs it, or ends in error (quota out, service down, a crash),
  # or a role's AI that does (role.sh), fails at once, and would fail again at every tick: after one, the next session is
  # woken half an hour later at the earliest, then an hour, two, four at most, each wait from the last one's end; the tick
  # runs all the same, and a run held back writes one line in the journal, never in .replies. The first session whose AI
  # does not fail forgets them, and so do another digest, the person's removing .signedout and their controller.sh retry:
  # the next tick wakes it; a session stopped past its time or with no shell neither adds nor forgets. .signedout: their
  # count, the last one's time, the digest, and where the last one was not an AI not signed in, « error » (the session's
  # AI) or « role » (a role's alone)). Under the session in plain code (session=code), which calls no AI, such a wait holds the
  # roles alone: the session is run, role.sh is not, and what needs no role (a merge, a revert, the alarm, the day's report)
  # never waits for an AI
  out_count=0 out_at=0 out_digest="" out_kind=""
  [ -L "$base.signedout" ] || [ ! -f "$base.signedout" ] || read -r out_count out_at out_digest out_kind < "$base.signedout"
  if [[ "$out_count" =~ ^[0-9]{1,4}$ && "$out_at" =~ ^[0-9]{1,11}$ && "$out_kind" =~ ^(error|role)?$ ]] && [ "$out_digest" = "$digest" ]; then
    out_count=$((10#$out_count)) out_at=$((10#$out_at))
  else
    out_count=0 out_at=0 out_kind=""
  fi
  if [ "$out_count" -ge 1 ]; then
    out_wait=$SIGNEDOUT_FIRST
    for ((n = 1; n < out_count && out_wait < SIGNEDOUT_MOST; n++)); do out_wait=$((out_wait * 2)); done
    [ "$out_wait" -le "$SIGNEDOUT_MOST" ] || out_wait=$SIGNEDOUT_MOST
    now_="$(date +%s)"
    # (a last time ahead of this machine's clock holds nothing back: a clock set back never stops the controller)
    if [ "$now_" -ge "$out_at" ] && [ $((now_ - out_at)) -lt "$out_wait" ]; then
      if [ "$by_code" = 1 ] && [ "$out_kind" = role ]; then
        roles_held=1
      elif [ -n "$out_kind" ]; then
        why_="its AI"
        [ "$out_kind" != role ] || why_="a role's AI"
        [ -L "$base.journal" ] || printf '%s run (not woken: %s ended in error, the last %s sessions; it waits %s seconds from the last, then wakes it by itself)\n' \
          "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$why_" "$out_count" "$out_wait" >> "$base.journal"
        echo "controller-run.sh: $why_ ended in error at the last $out_count sessions: this run woke none (it waits $out_wait seconds from the last; to try at the next tick, remove $base.signedout)" >&2
        return 11
      else
        [ -L "$base.journal" ] || printf '%s run (not woken: its AI was not signed in where the scheduler runs it, the last %s sessions; it waits %s seconds from the last; once it is signed in, remove %s to wake it at the next tick: docs/controller.md, "The AI signed in, for the scheduler")\n' \
          "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$out_count" "$out_wait" "$base.signedout" >> "$base.journal"
        echo "controller-run.sh: the session's AI was not signed in at the last $out_count sessions: this run woke none (it waits $out_wait seconds from the last; once it is signed in, remove $base.signedout to wake it at the next tick)" >&2
        return 11
      fi
    fi
    # (a role's spell whose last failure is a day old or more, kept since by sessions in plain code that ran no role: its next
    # failure is another spell's, told and counted afresh)
    [ "$by_code" = 0 ] || [ "$out_kind" != role ] || [ "$now_" -lt "$out_at" ] || [ $((now_ - out_at)) -lt 86400 ] || out_old=1
  fi

  # What this run is woken for, read now, before the session (a tick that runs meanwhile rewrites them): the keys of the DUE
  # lines of the tick's .out, the only keys the session's JOURNAL line may tell; and the hive's commit the tick ran at, the
  # heartbeat's, which a failed key is kept with (tried again once the hive's commit is another).
  due_keys="$(grep -a -E '^DUE [a-z-]+ key=' "$base.out" 2> /dev/null | head -n 500 | sed -E 's/^DUE [a-z-]+ key=([^ ]*).*$/\1/')"
  hive_at="$(grep -a -o -E ' hive=[0-9a-f]{40}$' "$base.heartbeat" 2> /dev/null | head -n 1 | cut -d= -f2)"
  # (a tick that could not read everything: what its lines do not name may still be there)
  ! grep -a -q '^CANNOT ' "$base.out" 2> /dev/null || unread=1
  # (a session that queued no key, told or failed (no JOURNAL line, JOURNAL none, keys of no DUE line, words that did not
  # move its items), wakes again at every tick for the same items: after two such sessions in a row, woken for the same
  # items, the next waits an hour, then two, four, a day at most. Other items, another hive commit or another digest (the
  # config changed) wake it at once, and so does the person's controller.sh retry or release, which forgets them (an item a session
  # moved is gone from the next tick's lines). A session stopped past its time is counted (each costs the whole bound); one
  # with no shell, a HOME refused, or whose AI failed, or a role's, is not: the first two once the person mends them, the
  # next tick wakes it; an AI that failed, after its own wait, above; nor one in plain code whose roles were held by that
  # wait, which would push their next try back. .unjournaled: their count, the last one's time, the hive's commit, the digest,
  # the items' sum)
  due_sum="${hive_at:--} $digest $(printf '%s\n' "$due_keys" | sort | cksum | tr -d ' ')"
  miss_count=0 miss_at=0 miss_sum=""
  [ -L "$base.unjournaled" ] || [ ! -f "$base.unjournaled" ] || read -r miss_count miss_at miss_sum < "$base.unjournaled"
  [[ "$miss_count" =~ ^[0-9]{1,4}$ && "$miss_at" =~ ^[0-9]{1,11}$ ]] || { miss_count=0 miss_at=0; }
  if [ "$miss_count" -ge 2 ] && [ "$miss_sum" = "$due_sum" ]; then
    waits=3600
    for ((n = 2; n < miss_count && waits < 86400; n++)); do waits=$((waits * 2)); done
    [ "$waits" -le 86400 ] || waits=86400
    if [ $(($(date +%s) - miss_at)) -lt "$waits" ]; then
      [ -L "$base.journal" ] || printf '%s run (not woken: the last %s sessions, woken for these items, queued no key; it waits %s seconds from the last)\n' \
        "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$miss_count" "$waits" >> "$base.journal"
      echo "controller-run.sh: the last $miss_count sessions, woken for these items, queued no key: this run woke none (it waits $waits seconds from the last)" >&2
      return 11
    fi
  fi

  # One session at a time: a folder made by one mkdir, holding the process id of the run that woke it (lock_held, above).
  # A lock no longer held is taken over under a lock of its own (.session.taking, a mkdir), so that of two runs that saw it
  # free one alone takes it; one left by a run killed half-way (a take-over takes milliseconds), two minutes old, is moved aside.
  lock="$base.session"
  if ! mkdir "$lock" 2> /dev/null; then
    [ -d "$lock" ] && [ ! -L "$lock" ] && [ ! -L "$lock.taking" ] || stop "$lock is not a folder of the controller's"
    pid="$(head -n 1 "$lock/pid" 2> /dev/null | head -c 20 | tr -cd '0-9')"
    if lock_held "$lock"; then
      echo "controller-run.sh: a session is still at work (process ${pid:-not written yet}, or what it started): this run woke no other" >&2
      return 11
    fi
    if ! mkdir "$lock.taking" 2> /dev/null; then
      # (moved aside, then the age of what was moved read again, as cutter.sh does: of two runs that both saw it stale, the
      # slower one may move the faster one's fresh .taking. A fresh one is put back (a rename onto a folder that stands there
      # again moves into it: what landed inside is moved back out), and this run wakes none)
      gone="$lock.taking.gone.$$"
      if [ -n "$(find "$lock.taking" -maxdepth 0 -mmin +2 2> /dev/null)" ] && mv "$lock.taking" "$gone" 2> /dev/null; then
        if [ -n "$(find "$gone" -maxdepth 0 -mmin +2 2> /dev/null)" ]; then
          rm -rf "$gone"
        else
          if [ ! -e "$lock.taking" ] && mv "$gone" "$lock.taking" 2> /dev/null && [ -e "$lock.taking/${gone##*/}" ]; then
            mv "$lock.taking/${gone##*/}" "$gone" 2> /dev/null
          fi
          [ ! -d "$gone" ] || rmdir "$gone" 2> /dev/null
          echo "controller-run.sh: a session is still at work (another run takes its lock over now): this run woke no other" >&2
          return 11
        fi
      fi
      mkdir "$lock.taking" 2> /dev/null \
        || { echo "controller-run.sh: a session is still at work (another run takes its lock over now): this run woke no other" >&2; return 11; }
    fi
    if lock_held "$lock" || ! { rm -rf "$lock" && mkdir "$lock"; }; then
      rmdir "$lock.taking" 2> /dev/null
      echo "controller-run.sh: a session is still at work: this run woke no other" >&2
      return 11
    fi
    rmdir "$lock.taking" 2> /dev/null
  fi
  RUN_LOCK="$lock"   # (global: the trap runs after main has returned)
  trap let_go EXIT
  printf '%s\nwhere=%s %s\n' "$$" "$(uname -n 2> /dev/null)" "$BASH" > "$lock/pid" || stop "the session's lock cannot be written"

  [ "$by_code" = 0 ] || [ -f "$here/controller-step.sh" ] || stop "no controller-step.sh beside this script (the config's session=code)"

  # The prompt: the one text block of the guide's section "The session", as the tick's checkout left it, its step 0 (the
  # ai-scheduler mode's: run the tick) put as one line: here the tick has run, and a session told to run it again would.
  # (none for the session in plain code, which reads no guide)
  if [ "$by_code" = 0 ]; then
  [ -f "$guide" ] || stop "no docs/controller.md in the hive's clone"
  prompt="$(awk '/^## /{inside = ($0 == "## The session")} inside && /^```text$/ {taking = 1; next} taking && /^```$/ {exit}
    taking && /^0\. / {print "0. The tick has run, before you were woken, and ended with 10: its .out is this tick'"'"'s. Run no tick."; skip = 1; next}
    taking && skip && /^   / {next} taking {skip = 0; print}' "$guide")"
  [[ "$prompt" == *"0. The tick has run"* && "$prompt" != *"controller-tick.sh"* ]] || stop "docs/controller.md holds no session prompt this script can read"
  [ -n "$prompt" ] && [ "${#prompt}" -le 20000 ] || stop "docs/controller.md holds no session prompt this script can read"
  prompt="${prompt//<owner\/name>/$project}"
  prompt="${prompt//<owner>__<name>/${lower/\//__}}"
  prompt="${prompt//<digest>/$digest}"
  [[ "$prompt" != *"<owner"* && "$prompt" != *"<digest>"* ]] || stop "the session prompt holds a place-holder this script does not fill"
  fi

  # (the config's ai, which the digest covers, when it names one: an entry's --ai may only repeat it)
  said_ai="$(grep -a -m 1 '^ai=' "$conf" 2>/dev/null | tr -d '\r' | cut -d= -f2-)"
  if [ -n "$said_ai" ]; then
    [ "$ai_given" = 0 ] || [ "$ai" = "$said_ai" ] || stop "--ai $ai: the config names another AI ($said_ai): the config's alone runs"
    ai="$said_ai"
  fi
  # (with session=code this run calls no AI: role.sh, which does, says so itself where the machine has none)
  [ "$by_code" = 1 ] || command -v "$ai" > /dev/null 2>&1 || stop "$ai is not on this PATH: give its folder with --path, or its whole path with --ai"
  # The config's account for the session and every script it runs (publish.sh, cutter.sh, revert.sh, role.sh): the gh the
  # config names, its folder first on PATH, and gh's config folder, gh_config_dir, both of which the tick held to the
  # config's account this very hour, the digest the person's entry's; none of the caller's tokens or hosts. (Real run 4: the
  # session's gh answered as the machine's other account, which could not push, and the publication was refused.)
  conf_gh="$(grep -a -m 1 '^gh=' "$conf" 2>/dev/null | tr -d '\r' | cut -d= -f2-)"
  conf_dir="$(grep -a -m 1 '^gh_config_dir=' "$conf" 2>/dev/null | tr -d '\r' | cut -d= -f2-)"
  # (the very list the tick unsets, controller-tick.sh's, the tests holding the two to each other: no variable of the caller's
  # that would send gh, git or Docker elsewhere, trace them, or keep their traffic's keys; a proxy the machine names is kept)
  for rule in $(builtin compgen -e); do case "$rule" in GIT_*) builtin unset "$rule" ;; esac; done
  builtin unset GH_HOST GH_REPO GH_TOKEN GITHUB_TOKEN GH_ENTERPRISE_TOKEN GITHUB_ENTERPRISE_TOKEN GH_DEBUG DEBUG GH_FORCE_TTY GH_PAGER PAGER \
    CLICOLOR_FORCE GH_CONFIG_DIR DOCKER_CONFIG SSL_CERT_FILE SSL_CERT_DIR SSLKEYLOGFILE OPENSSL_CONF CURL_CA_BUNDLE REQUESTS_CA_BUNDLE
  export GIT_TERMINAL_PROMPT=0 GCM_INTERACTIVE=never  # (as the tick: no git of the session's asks anyone for anything)
  if [ -n "$conf_dir" ]; then
    [[ "$conf_dir" == /* || "$conf_dir" =~ ^[A-Za-z]:/ ]] && [ -d "$conf_dir" ] && [ ! -L "$conf_dir" ] \
      || stop "the config's gh_config_dir is not a folder of this machine, by its whole path"
    export GH_CONFIG_DIR="$conf_dir"
  fi
  if [ -n "$conf_gh" ]; then
    [ -f "$conf_gh" ] && [ -x "$conf_gh" ] || stop "the config's gh is not a program of this machine"
    gh_folder="$(dirname "$conf_gh")"
    case "$gh_folder" in [A-Za-z]:*) gh_folder="$(cygpath -u "$gh_folder" 2>/dev/null)" || stop "the config's gh: its folder cannot be put on PATH" ;; esac
    [[ "$gh_folder" == /* && "$gh_folder" != *:* ]] || stop "the config's gh: its folder cannot be put on PATH"
    PATH="$gh_folder:$PATH"
    export PATH
  fi
  # (on Windows, the session's shell: Claude Code runs its Bash tool with Git for Windows' bash, which it does not find by
  # itself where Git is installed for one person, in %LOCALAPPDATA%\Programs\Git: without it the session has no shell and
  # runs none of the hive's scripts. Where the person has named none, the bash that runs this very script, as Windows
  # writes it, once it is a file; Git Bash and Cygwin known by bash's own OSTYPE, no command needed)
  case "${OSTYPE:-}" in
    msys*|cygwin*)
      if [ -z "${CLAUDE_CODE_GIT_BASH_PATH:-}" ] && command -v cygpath > /dev/null 2>&1; then
        gitbash="$(cygpath -w "$BASH" 2> /dev/null)"
        [ -z "$gitbash" ] || [ ! -f "$gitbash" ] || export CLAUDE_CODE_GIT_BASH_PATH="$gitbash"
      fi ;;
  esac
  # Its rights: the hive's settings for this session alone (tools/hive/controller-settings.json, given with --settings), in a
  # folder of its own that holds no project, so that no project's settings, and nothing of the person's other sessions,
  # are this session's; and none of these rules is the person's user-level settings'. Its model: the config's model_routine.
  settings="$here/controller-settings.json"
  [ -f "$settings" ] || stop "no tools/hive/controller-settings.json in the hive's clone"
  model="$(grep -a -m 1 '^model_routine=' "$conf" 2>/dev/null | tr -d '\r' | cut -d= -f2-)"
  [ -z "$model" ] || [[ "$model" =~ ^[A-Za-z0-9][A-Za-z0-9._:-]{0,63}$ ]] || stop "the config's model_routine is not a model's name"
  mkdir -p "$base.session-work" && [ ! -L "$base.session-work" ] || stop "$base.session-work is not a folder of the controller's"
  # (its settings alone: --setting-sources local in a folder that holds none, so neither the person's user-level settings nor
  # a project's reach it, only an organisation's managed ones, which no flag removes; every call outside its rules refused,
  # never asked (dontAsk); its built-in tools named; no MCP server. The rules: the settings file's own allow list.)
  # (the lines of its "allow" list, one rule a line, up to the line that closes it; read line by line: bash 3.2 has no mapfile)
  rules=()
  while IFS= read -r rule; do [ -z "$rule" ] || rules+=("$rule"); done <<< "$(awk '/"allow": *\[/ { on = 1; next } on && /^[[:space:]]*\],?[[:space:]]*$/ { exit } on' "$settings" \
    | grep -o '"[A-Z][A-Za-z]*([^"]*)"' | tr -d '"')"
  [ "${#rules[@]}" -gt 0 ] || stop "tools/hive/controller-settings.json allows nothing this script reads"
  # (the project, for every script the session runs: publish.sh, cutter.sh, revert.sh and role.sh take this project alone,
  # and none of the words that would change what they ask or bound (docs/controller.md, "The session's rights"). Its
  # rules let the session neither set nor change it: a « VAR= » before a command, or any command but those scripts, is refused)
  export HIVE_CONTROLLER_PROJECT="$project"
  # (the items whose role failed in two sessions whose own AI did not: role.sh answers CANNOT for them, as for any other
  # failure, and the item is failed: what fails every time holds the others back no more)
  builtin unset HIVE_CONTROLLER_STUCK
  stuck="$(role_counts "$base.role-failures" "$digest" | sed -n -E 's/^[2-9] ([^ ]*) .*$/\1/p' | tr '\n' ' ')"
  [ -z "$stuck" ] || export HIVE_CONTROLLER_STUCK="$stuck"
  # (the roles held by the wait of their AI's last failure, above: controller-step.sh runs none, and leaves their items)
  builtin unset HIVE_CONTROLLER_ROLES_HELD
  [ "$roles_held" = 0 ] || export HIVE_CONTROLLER_ROLES_HELD=1
  # (a spell of failures already told: role.sh adds nothing more of its AI's error for the person)
  builtin unset HIVE_CONTROLLER_AI_SPELL
  [ "$out_count" = 0 ] || [ "$out_old" = 1 ] || export HIVE_CONTROLLER_AI_SPELL=1
  # (.role-ai-failed: what role.sh leaves when its AI failed in this session, read below)
  rm -f "$base.role-ai-failed"
  rm -f "$base.reply" "$base.reply-err"  # (made anew under this run's umask: a link planted there replaced, never followed)
  run_session() { [ "$by_code" = 0 ] || { cd "$base.session-work" && exec bash "$here/controller-step.sh" "$project" --digest "$digest"; exit 2; }
    cd "$base.session-work" && exec "$ai" -p "$prompt" --settings "$settings" --setting-sources local --permission-mode dontAsk \
      --strict-mcp-config --tools "Read,Bash" --allowedTools "${rules[@]}" ${model:+--model "$model"}; }
  # (bounded as what it runs: its process group, and on Windows the tree of Windows processes it started, killed past
  # SESSION_SECONDS; then what its group still holds, a session that ended leaving a child of its own, is killed too, and
  # if something of it outlives that, the lock is kept for it (lock_held), its age bound the last word)
  timed_out=0 started="$(date +%s)"
  bounded_group "$SESSION_SECONDS" run_session < /dev/null > "$base.reply" 2> "$base.reply-err"; code=$?
  group=$!
  if [ "$code" = 124 ] && [ $(( $(date +%s) - started )) -ge "$SESSION_SECONDS" ]; then
    timed_out=1
    echo "(the session ran out of its $SESSION_SECONDS seconds and was stopped)" >> "$base.reply-err"
  fi
  if [[ "$group" =~ ^[1-9][0-9]{0,19}$ ]] && ! group_gone "$group"; then
    kill_group "$group" > /dev/null 2>&1
    if ! group_gone "$group"; then
      printf '%s\n' "$group" >> "$lock/pid" && RUN_KEEP=1
      echo "(something the session started outlived it, in its process group $group: the session's lock is kept until it ends)" >> "$base.reply-err"
    fi
  fi
  # (a session with no tool to run a command says so by the prompt's one line, CANNOT shell, its reply's last: a failed
  # run, never a quiet one, whatever its exit code; its reply kept all the same. The last line alone, so that a line of
  # someone else's text the session tells the person of cannot fail a run that did its work)
  noshell=0
  # (its end alone, a line cut at the front left out: a reply longer than that is read from a whole line)
  last="$( { if [ "$(wc -c < "$base.reply")" -le 4096 ]; then cat "$base.reply"; else tail -c 4096 "$base.reply" | sed 1d; fi; } \
    | tr -d '\r' | grep -v '^[[:space:]]*$' | tail -n 1)"
  if [[ "$last" =~ ^[[:space:]]*CANNOT\ shell[[:space:].]*$ ]]; then
    noshell=1
  fi
  # (a headless AI not signed in where the scheduler runs it, its sign-in only a variable of the person's terminal, which a
  # scheduler does not give, ends in error at once and says so: a failed run, said in fixed words, never a quiet one. A
  # simulated trial of 17 December 2026: the first cron tick's session said « Not logged in ». Its last line or its errors
  # alone: a told line of a session that did its work names no sign-in of its own)
  signedout=0
  if [ "$code" != 0 ] && [ "$timed_out" = 0 ] && [ "$noshell" = 0 ] \
    && { printf '%s\n' "$last"; head -c 4096 "$base.reply-err"; } 2> /dev/null | grep -a -q -i -E 'not logged in|please run /login|invalid api key|not signed in|(oauth (access |refresh )?(session|token)|your session) (has |is |was |has been )?expired|(token|session|access|key|sign-in) (has |is |was |has been )?revoked'; then
    signedout=1
  fi
  # (the AI itself failed: not signed in, or an end in error, or no reply at all; never a session stopped past its time or
  # with no shell. Nothing such a session says is acted on. By its exit code and its reply alone: no vendor's words)
  ai_failed=0
  if [ "$signedout" = 1 ] || { [ "$noshell" = 0 ] && [ "$timed_out" = 0 ] && { [ "$code" != 0 ] || ! grep -a -q '[^[:space:]]' "$base.reply"; }; }; then
    ai_failed=1
  fi
  # (the session in plain code called no AI: what failed is the step script itself, on this machine. Nothing it said is
  # acted on either, but it is no AI's spell: no wait of an AI's, no sign-in to mend; it is counted with the sessions that
  # queued no key, below, two in a row and the next waits an hour)
  if [ "$by_code" = 1 ] && [ "$ai_failed" = 1 ]; then
    step_failed=1 ai_failed=0 signedout=0
  fi
  # (a role's AI that failed (role.sh's mark, a line each: accept, pin or cutter:<backlog or task>): the
  # session counts as a failure of the AI's, and no key of that item is held, whatever the session says of it)
  role_failed=0 role_marks="" role_said=""
  if [ -f "$base.role-ai-failed" ] && [ ! -L "$base.role-ai-failed" ]; then
    role_said="$(head -c 4000 "$base.role-ai-failed" | grep -a -E "^((ok|stuck) )?$MARKS\$")"
    # (the AI's own session shows, by ending well, that the AI works, so that a role that fails is its item's doing. The
    # session in plain code calls no AI, and an outage (no quota, not signed in, no such program) looks like an item that breaks
    # its role. What shows it there: a role of the same model that answered after the failure, in this very session; else one
    # question, a session at most, asked of that role's AI (role.sh probe), for the last failure nothing shows. Where nothing
    # does, no strike is counted and none is the last (« ? » before the mark), so that nothing accepted stays failed once the
    # AI is back; an item that breaks its role alone, its AI answering, is failed at the third as any other)
    if [ "$by_code" = 1 ]; then
      role_raw="$role_said"
      role_said="$(role_shown "$conf" "" <<< "$role_raw")"
      asked="$(printf '%s\n' "$role_said" | sed -n 's/^? //p' | tail -n 1)"
      if [ -n "$asked" ] && [ "$timed_out" = 0 ] && [ "$step_failed" = 0 ]; then
        case "$asked" in accept) as=reviewer ;; pin) as=pin-reader ;; *) as=cutter ;; esac
        if bounded_group "$PROBE_MOST" bash "$here/role.sh" probe --project "$project" --as "$as" < /dev/null > /dev/null 2>&1; then
          role_said="$(role_shown "$conf" "$asked" <<< "$role_raw")"
        else
          mute="; the $as's AI answered no question either: no strike"
        fi
      fi
    fi
    role_marks="$(printf '%s\n' "$role_said" | sed 's/^? //' | grep -a -E "^$MARKS\$")"
    [ -z "$role_marks" ] || role_failed=1
    role_said="$(printf '%s\n' "$role_said" | grep -a -v '^? ')"
  fi
  # (told to the person once a spell, and once more if it turns from errors into an AI not signed in, which only they can
  # mend, or from that into errors)
  tell=0 tell_role=0
  if [ "$role_failed" = 1 ] && [ "$out_old" = 1 ]; then out_count=0 out_kind=""; fi
  if [ "$out_count" = 0 ] || { [ "$signedout" = 1 ] && [ -n "$out_kind" ]; } \
    || { [ "$ai_failed" = 1 ] && [ "$signedout" = 0 ] && [ -z "$out_kind" ]; }; then tell=1; fi
  [ "$role_failed" = 0 ] || [ "$ai_failed" = 1 ] || [ "$timed_out" = 1 ] || [ "$noshell" = 1 ] || [ -n "$out_kind" ] || tell_role=1
  # (the count of each item's role failures, in sessions whose own AI did not fail, or, under the session in plain code, whose
  # role's AI is shown to work: one more for a mark that failed here, none left for one that answered and did not fail; a
  # session whose AI failed neither adds nor forgets. .role-failures: a line <count> <mark> <digest>, the newest 32; another
  # digest's lines forgotten)
  spent=""  # (the marks of this session's third strikes, role.sh's « stuck » lines: their counts forgotten)
  if [ "$ai_failed" = 0 ] && [ "$timed_out" = 0 ] && [ "$noshell" = 0 ]; then
    spent="$(printf '%s\n' "$role_said" | sed -n 's/^stuck //p' | sort -u | head -n 5)"
    if [ -n "$role_said" ]; then
      counts="$(role_counts "$base.role-failures" "$digest")"
      for item in $(printf '%s\n' "$role_said" | sed -E 's/^(ok|stuck) //' | sort -u); do
        n="$(printf '%s\n' "$counts" | awk -v mark="$item" '$2 == mark { n = $1 } END { print n + 0 }')"
        counts="$(printf '%s\n' "$counts" | awk -v mark="$item" 'NF && $2 != mark')"
        [[ $'\n'"$role_said"$'\n' != *$'\n'"$item"$'\n'* ]] || counts="$counts${counts:+$'\n'}$((n < 9 ? n + 1 : 9)) $item $digest"
      done
      rm -f "$base.role-failures.new"
      printf '%s\n' "$counts" | grep . | tail -n 32 > "$base.role-failures.new"
      if [ -s "$base.role-failures.new" ]; then mv -f "$base.role-failures.new" "$base.role-failures"; else rm -f "$base.role-failures.new" "$base.role-failures"; fi
    fi
  fi
  # The session's journal and the keys it told, from its last line (JOURNAL <key> <word>; ..., or JOURNAL none), held to its
  # shape item by item: the journal's line written here, with the time, from the items as read (never the line's own
  # bytes), and each key it gives the word told or failed queued in .told-new, which the tick, under its own mark, adds to
  # due's arguments (a failed one forgotten once the hive's commit changes: one more try with each new hive). A key that
  # was in no DUE line of this run is never queued: a session steered by a project's text holds nothing this run was not
  # woken for. The session writes no file. (Real run 5: told to write its journal line, which its rules refused, it wrote
  # it by its edit tool with a time it made up.)
  journal="" queued="" kept="" dropped="" journal_ok=0 later=0
  # (a line past JOURNAL_CHARS is read up to its last ";" within them, and its first JOURNAL_ITEMS items alone: those after
  # are held by nothing, said in the journal as not held, and wake the next session again; never a reason to void the rest;
  # said so only when what is left out holds more than spaces and « ; »)
  if [[ "$last" =~ ^[[:space:]]*JOURNAL\  ]] && [ "${#last}" -gt "$JOURNAL_CHARS" ]; then
    whole="$last" last="${last:0:$JOURNAL_CHARS}"
    case "$last" in *';'*)
      last="${last%;*}"
      case "${whole:${#last}}" in *[!\;[:space:]]*) later=1 ;; esac ;;
    esac
  fi
  # (a session stopped past its time tells nothing: its last line, if a JOURNAL one, may not be its end)
  if [ "$noshell" = 0 ] && [ "$ai_failed" = 0 ] && [ "$step_failed" = 0 ] && [ "$timed_out" = 0 ] && [[ "$last" =~ ^[[:space:]]*JOURNAL\ (.+)$ ]] && [ "${#last}" -le "$JOURNAL_CHARS" ]; then
    items="${BASH_REMATCH[1]}"
    items="${items%"${items##*[![:space:]]}"}"
    if [ "$items" = none ]; then
      journal_ok=1
    else
      IFS=';' read -r -a parts <<< "$items"
      journal_ok=1 taken=0
      for part in "${parts[@]}"; do
        [ "$journal_ok" = 1 ] || break
        part="${part#"${part%%[![:space:]]*}"}"
        part="${part%"${part##*[![:space:]]}"}"
        [ -n "$part" ] || continue  # (an empty part, ";;" or a ";" at the end, tells nothing and voids nothing)
        taken=$((taken + 1))
        if [ "$taken" -gt "$JOURNAL_ITEMS" ]; then later=1; continue; fi
        if [[ "$part" =~ ^([a-z][a-z-]{0,15}:[A-Za-z0-9._:+-]{1,80})\ (published|merged|opened|cut|closed|reverted|told|failed|none)$ ]]; then
          key="${BASH_REMATCH[1]}" word="${BASH_REMATCH[2]}"
          case $'\n'"$due_keys"$'\n' in
            *$'\n'"$key"$'\n'*) ;;
            *) dropped="${dropped:+$dropped; }$key $word (in no DUE line of this run)"; continue ;;
          esac
          if [ "$word" = told ] || [ "$word" = failed ]; then
            key_mark "$key"
            if [ -n "$MARK" ] && [[ $'\n'"$role_marks"$'\n' == *$'\n'"$MARK"$'\n'* ]]; then
              dropped="${dropped:+$dropped; }$key $word (its role's AI failed: it is taken up again)"
              continue
            fi
          fi
          case "$word" in
            told) queued="${queued}told $key"$'\n' ;;
            failed)
              if [ -z "$hive_at" ]; then dropped="${dropped:+$dropped; }$key failed (no hive commit read: not kept as failed)"; continue; fi
              queued="${queued}failed $hive_at $key"$'\n' ;;
          esac
          kept="${kept:+$kept; }$key $word"
        else
          journal_ok=0
        fi
      done
    fi
  fi
  if [ "$journal_ok" = 1 ]; then
    [ "$later" = 0 ] || dropped="${dropped:+$dropped; }the items past the first $JOURNAL_ITEMS or past $JOURNAL_CHARS characters (they wake the next session again)"
    journal="${kept:-none}${dropped:+ [not held: $dropped]}"
  else
    queued="" dropped=""
  fi
  # (whether an item of this run waits for a role, or may, its tick having failed or not read everything)
  waited_for="$unread"
  while IFS= read -r key; do
    key_mark "$key"
    [ -z "$MARK" ] && [[ "$key" != tick:* ]] || waited_for=1
  done <<< "$due_keys"
  # (a session whose roles were held, that found nothing else to do and nothing to say: a line of the journal, as for a run that
  # woke none, and nothing in .replies, which one such session a tick would soon fill)
  idle=0
  if [ "$roles_held$waited_for" = 11 ] && [ "$code" = 0 ] && [ "$timed_out" = 0 ] && [ "$journal_ok" = 1 ] && [ -z "$queued$dropped" ] && [ ! -s "$base.reply-err" ] \
    && [ ! -s "$base.role-errors" ] && [ "$(wc -l < "$base.reply" | tr -d ' ')" -le 1 ] && [[ ! "$kept; " =~ \ (published|merged|opened|cut|closed|reverted|failed)\; ]]; then
    idle=1
  fi
  # (what role.sh kept for the person while the session ran, moved aside before it is read: a role that adds to it meanwhile
  # starts a new one; left in place by a run that tells the person nothing, below. role.sh's own lines in it, a role that gave
  # no answer (CANNOT) or answered cannot (FAILED), in its fixed words, are journaled before the session's line; the whole
  # of it goes first in .replies)
  told_roles=""
  if { [ "$ai_failed" = 0 ] || [ "$tell" = 1 ]; } && [ -f "$base.role-errors" ] && [ ! -L "$base.role-errors" ] \
     && mv -f "$base.role-errors" "$base.role-errors.told" 2> /dev/null; then
    told_roles="$base.role-errors.told"
    [ -L "$base.journal" ] || grep -a -E '^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z role (reviewer|pin-reader|cutter) (CANNOT|FAILED): ' "$told_roles" \
      | head -n 10 | cut -c1-400 | tr -c '\n\40-\176' '?' >> "$base.journal"
  fi
  if [ ! -L "$base.journal" ]; then
    if [ "$signedout" = 1 ]; then
      printf '%s session (its AI is not signed in where the scheduler runs it: nothing it said is acted on; sign it in once, in a terminal of yours: docs/controller.md, "The schedule")\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" >> "$base.journal"
    elif [ "$ai_failed" = 1 ]; then
      printf '%s session (its AI ended in error, exit %s: nothing it said is acted on; it is woken again by itself, after a wait)\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$code" >> "$base.journal"
    elif [ "$step_failed" = 1 ]; then
      printf '%s session (controller-step.sh ended in error, exit %s: nothing it said is acted on)\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$code" >> "$base.journal"
    elif [ "$idle" = 1 ]; then
      printf '%s run (its roles not woken: a role'"'"'s AI ended in error, the last %s sessions; they wait %s seconds from the last, then are run by themselves; nothing else to do)\n' \
        "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$out_count" "$out_wait" >> "$base.journal"
    elif [ "$journal_ok" = 1 ]; then
      printf '%s session %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$journal" >> "$base.journal"
    else
      printf '%s session (its last line is no JOURNAL line of its shape: nothing told)\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" >> "$base.journal"
    fi
  fi
  [ -z "$queued" ] || [ -L "$base.told-new" ] || printf '%s' "$queued" >> "$base.told-new"
  # (a commit the person released since this run began: the acceptances and the publications the session told, from lines
  # written before it, would be held after what the release asked. They are asked for again, last: looked for once the keys
  # are queued, as the release writes its commit before it asks, so that whichever comes second, a retry is the last word)
  if [ -n "$queued" ] && released_since "$base" "$began"; then
    again="$(printf '%s' "$queued" | sed -n -E 's/^.* ((accept|publish):[0-9a-f]{12}|publish:[0-9]{1,10}:ready)$/retry \1/p')"
    [ -z "$again" ] || [ -L "$base.told-new" ] || printf '%s\n' "$again" >> "$base.told-new"
  fi
  # (.unjournaled: a session that ran and queued no key counted, one that queued one forgets them; a count the person's
  # controller.sh retry forgot while the session worked stays forgotten; one stopped past its time counts here whatever its
  # roles did, as it counts in no spell below)
  if [ -n "$queued" ]; then
    rm -f "$base.unjournaled"
  elif [ "$miss_count" -ge 1 ] && [ ! -e "$base.unjournaled" ]; then
    :
  elif [ "$noshell" = 0 ] && [ "$ai_failed" = 0 ] && { [ "$timed_out" = 1 ] || [ "$step_failed" = 1 ] || { [ "$role_failed$roles_held" = 00 ] && [ "$code" = 0 ]; }; } && [ ! -L "$base.unjournaled" ]; then
    [ "$miss_sum" = "$due_sum" ] || miss_count=0
    printf '%s %s %s\n' "$((miss_count + 1))" "$(date +%s)" "$due_sum" > "$base.unjournaled"
  fi
  # (.signedout, above: a session whose AI failed, or a role's, counted, any other forgets them; one stopped past its time
  # or with no shell neither; a count the person forgot while the session worked starts again from one, and they are told
  # again. A third strike forgets them too: a spell of a role's failures alone then says nothing of an AI that runs again)
  ended=0
  if [ "$timed_out" = 1 ] || [ "$noshell" = 1 ]; then
    :
  elif [ "$ai_failed" = 1 ] || [ "$role_failed" = 1 ]; then
    if [ "$out_count" != 0 ] && [ ! -e "$base.signedout" ]; then
      out_count=0 tell=1
      [ "$ai_failed" = 1 ] || tell_role=1
    fi
    [ "$out_count" -lt 9999 ] || out_count=9998
    out_kind=" role"
    [ "$ai_failed" = 0 ] || out_kind=" error"
    [ "$signedout" = 0 ] || out_kind=""
    [ -L "$base.signedout" ] || printf '%s %s %s%s\n' "$((out_count + 1))" "$(date +%s)" "$digest" "$out_kind" > "$base.signedout"
    [ "$role_failed" = 0 ] || [ -L "$base.journal" ] \
      || printf '%s run (a role'"'"'s AI failed: its item is held by nothing; %s after a wait%s)\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$next_" "$mute" >> "$base.journal"
  elif [ -n "$spent" ] && [ "$out_kind" = role ]; then
    rm -f "$base.signedout"
  elif [ "$by_code" = 1 ] && [[ $'\n'"$role_said" != *$'\n'"ok "* ]]; then
    # (the session in plain code ran no role that answered: nothing says that their AI runs again. The spell stands while an
    # item of this run waits for a role, or may; with none, it holds nothing back any more, and is forgotten without a word)
    [ "$waited_for" = 1 ] || rm -f "$base.signedout"
  else
    rm -f "$base.signedout"
    ended="$out_count"
    [ "$ended" = 0 ] || [ -L "$base.journal" ] \
      || printf '%s run (its AI runs again, after %s sessions in a row where it failed)\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$ended" >> "$base.journal"
  fi
  [ -z "$spent" ] || [ -L "$base.journal" ] \
    || printf '%s run (a role'"'"'s AI failed three times in a row for an item: no more wait for it)\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" >> "$base.journal"
  reply="$(head -c 200000 "$base.reply")"
  # (the person is told once that the AI failed: a session that fails again, after its wait, adds only its line to the
  # journal)
  if [ "$idle" = 0 ] && { [ "$ai_failed" = 0 ] || [ "$tell" = 1 ]; }; then
  {
    printf '== %s session (exit %s)\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$code"
    [ "$ended" = 0 ] || echo "(its AI RUNS AGAIN, after $ended sessions in a row where it failed)"
    for item in $spent; do  # (its keys, as this run's DUE lines give them, that the session held as failed: what retry takes)
      why_=""
      while IFS= read -r key; do
        key_mark "$key"
        [ "$MARK" = "$item" ] && [[ $'\n'"$queued" == *$'\n'"failed $hive_at $key"$'\n'* ]] || continue
        why_=1
        echo "(the item $key is FAILED: its role's AI failed three times in a row; to take it up again: bash ~/.hive/controller/hive/tools/hive/controller.sh retry $project '$key')"
      done <<< "$due_keys"
      [ -n "$why_" ] || echo "(a role's AI FAILED three times in a row for one item, $item, which the session did not hold as failed: it is taken up again at the next tick)"
    done
    if [ "$tell_role" = 1 ]; then
      echo "(a role's AI FAILED: its item is taken up again by itself; $next_ half an hour later at the earliest, then an hour, two, four at most while the AI fails, and told here again when it runs; to try at the next tick, remove $base.signedout)"
    fi
    if [ "$ai_failed" = 1 ] && [ "$signedout" = 0 ]; then
      echo "(its AI ENDED IN ERROR: nothing it said is acted on. It is woken again by itself, half an hour later at the earliest, then an hour, two, four at most while it fails, and told here again when it runs; to try at the next tick, remove $base.signedout)"
    fi
    # (what role.sh kept for the person, first: a role that failed, the calls its rules refused, what its AI said when it
    # ended in error; controller.sh show prints the first lines; the person reads it here, the session never)
    if [ -n "$told_roles" ]; then head -n 60 "$told_roles"; rm -f "$told_roles"; fi
    # (a session not signed in: none of its words kept or acted on, an error that may print a key left out. Its reply and
    # its errors scrubbed as role.sh scrubs a role's (bounded.sh's scrub): anything like a key cut short; in the reply, the
    # commits and digests it names kept whole)
    [ "$signedout" = 1 ] || printf '%s\n' "$reply" | head -n 200 | scrub hex | cut -c1-500
    # (what the session wrote on its errors, apart: never its reply's last line)
    [ "$signedout" = 1 ] || [ ! -s "$base.reply-err" ] || { echo "(on its errors:)"; printf '%s\n' "$(head -c 20000 "$base.reply-err" | head -n 20 | scrub | cut -c1-500)"; }
    [ "$noshell" = 0 ] || echo "(the session had no shell and ran none of the hive's scripts: docs/controller.md, \"The session's shell\")"
    [ "$signedout" = 0 ] || echo "(its AI is NOT SIGNED IN where the scheduler runs it: sign it in once, in a bash terminal of yours (Git Bash or WSL on Windows, never PowerShell), as the account the scheduler runs as (for Claude: claude auth login), so that the AI keeps its sign-in itself; never a token in an environment variable, the entry or a file: docs/controller.md, \"The schedule\". Nothing the session said is acted on; if its sign-in ran out on the way, it may already have done some of its work: look at the project on GitHub. Until a session finds it signed in, the next is woken half an hour later at the earliest, then an hour, two, four at most, and told here no more; once it is signed in, remove $base.signedout to wake it at the next tick)"
    [ "$step_failed" = 0 ] || echo "(controller-step.sh ENDED IN ERROR (exit $code): nothing it said is acted on, though it may already have done some of its work: look at the project on GitHub)"
    [ "$noshell" = 1 ] || [ "$ai_failed" = 1 ] || [ "$step_failed" = 1 ] || [ "$journal_ok" = 1 ] || echo "(its last line was no JOURNAL line of its shape: no item was told, and each wakes the session again; after two sessions in a row that queued no key, the next waits an hour, then longer)"
    [ -z "$dropped" ] || echo "(not held: $dropped)"
    [ ! -f "$base.replies" ] || [ -L "$base.replies" ] || cat "$base.replies"
  } | head -n 400 > "$base.replies.new" && mv -f "$base.replies.new" "$base.replies"
  fi
  if [ "$signedout" = 1 ]; then
    echo "controller-run.sh: the session's AI is not signed in where the scheduler runs it: nothing it said is acted on (docs/controller.md, \"The schedule\")" >&2
    return 2
  fi
  if [ "$noshell" = 1 ]; then
    echo "controller-run.sh: the session had no shell (CANNOT shell): nothing it was woken for was done" >&2
    return 2
  fi
  if [ "$idle" = 1 ]; then
    echo "controller-run.sh: a role's AI ended in error at the last $out_count sessions: this run woke no role, and found nothing else to do (they wait $out_wait seconds from the last; to try at the next tick, remove $base.signedout)" >&2
    return 11
  fi
  [ "$ai_failed$step_failed" = 00 ] || [ "$code" != 0 ] || code=2  # (no reply at all: a failed run, never a quiet one)
  return "$code"
}

main "$@"; exit
