#!/usr/bin/env bash
# The project's watchdog (docs/hosting.md, "The watchdog: one issue, kept by the hour"): one issue of the project's own
# repository, « Hive: action due », kept each hour by a workflow of the project's own (examples/project/.github/workflows/
# watchdog.yml), on its own schedule and apart from the run, so that it goes on when the runs fail or stop and when the
# architect's controller is dead (the machine off, Docker down, no tokens left). GitHub itself notifies whoever watches
# the repository when the issue is opened, reopened or commented on, and that happens here only when an item has been
# due longer than alarm_hours (hive/controller.json on the published branch, 6 when it says nothing), or when no run
# wrote the feed for that long: an item the controller handles within the bound never notifies anyone.
#
#   watchdog.sh read <the project's clone> <a new file>      the orders' alarm_hours, the feed's time, and whether the
#                                                            project's workflows still call the signal, written to the file
#   watchdog.sh write <due's output, a file> <due's exit code> <that file>     the issue opened, kept, commented on or closed
#
# « read » takes no token and asks GitHub nothing: it reads the clone with git alone. « write » is run in a step of its
# own, handed the token of the issues: it reads GitHub's activity of the repository (a push by the account the run pushes
# as to another branch than the hive's and hive-state, a force-push to the published branch, the hive's or hive-state:
# each said at once, its branch by its role alone), and due's lines alone, each in due's own shape (a level, an item, name=value
# fields of the hive's own characters, then a hint in printable ASCII with no backquote, « @ » or « # »), and the file
# « read » wrote, each line in its own fixed shape; no word a member, a candidate or a pull request wrote reaches the
# issue, and nothing in it mentions an account or links an issue. What it keeps from one hour to the next is in the
# issue's own text, on one line it writes and reads back: each key listed, the instant it was first seen due, and
# whether the issue said it already. A reading that failed (a CANNOT line of due's, due ending otherwise than it ends, a
# line of another shape, the feed unreadable) is itself an item, due from the hour it was first seen, and it forgets no
# key's instant: a failure never reads as « nothing due ». What it cannot do (GitHub does not answer, the project's
# workflows still call the signal, which writes the same issue) fails its job, which GitHub shows on the workflow's page
# and may e-mail to the account its schedule is attributed to.
# tools/hive/test_hive.py (TestTheWatchdog) runs it with a stand-in for gh and for date.
# Bash 4.4 or later (GitHub's runners, Git Bash): empty arrays under set -u, and printf's own clock format.
{ builtin set +x +v +a; } 2>/dev/null
builtin unset BASH_ENV ENV CDPATH BASH_XTRACEFD
builtin unset GH_HOST GH_REPO GH_ENTERPRISE_TOKEN GITHUB_ENTERPRISE_TOKEN  # (gh asks github.com, of this repository alone)
builtin unset GH_DEBUG GH_CONFIG_DIR GH_PAGER GH_PATH  # (no trace of gh's questions, no configuration of another account)
builtin unset HTTPS_PROXY https_proxy HTTP_PROXY http_proxy ALL_PROXY all_proxy SSL_CERT_FILE SSL_CERT_DIR CURL_CA_BUNDLE  # (the token goes to GitHub alone, checked by the system's own certificates)
for imported in $(builtin compgen -A function); do builtin unset -f "$imported"; done
for inherited in $(builtin compgen -e); do case "$inherited" in GIT_*) builtin unset "$inherited" ;; esac; done
set -u
export LC_ALL=C TZ=UTC0
export GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null GIT_NO_REPLACE_OBJECTS=1 GIT_NO_LAZY_FETCH=1 GIT_TERMINAL_PROMPT=0
TITLE="Hive: action due"
HOURS=6 HOURS_MOST=168  # alarm_hours when the orders say nothing, and the most they may say (a week)
KEYS_MOST=150           # the most keys the issue keeps (due prints far fewer): more fails the job, never drops a key's instant
PUSHES_MOST=20          # the most pushes outside the hive's branches the issue lists one by one (then one key for the rest)
ACTIVITY_PAGE=100       # the entries of one page of GitHub's activity asked (its most)
ACTIVITY_MOST=5000      # more entries for one question is CANNOT (a week of the run's pushes is some hundreds)
ACTIVITY_SECONDS=300     # the time one question's pages may take
PAGES_MOST=30           # the pages of 100 issues and pull requests read to find the issue, when GitHub's filter by its maker finds none
ORDERS_BYTES=65536 WORKFLOW_BYTES=$((1 << 20)) FEED_BYTES=$((64 << 20))
# (No bash pattern here repeats more than 255 times: Git Bash's engine refuses such a count; lengths are bounded apart.)
KEY='[a-z][a-z-]{0,15}:[A-Za-z0-9._:+-]{1,80}'
fail() { echo "::error::watchdog: $*"; exit 1; }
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
# (the hive this watchdog is, and whose signal a workflow of the project may still call: the one its tree names, beside it)
HIVE_REPOSITORY="$(hive_address "$(case "${BASH_SOURCE[0]}" in (*/*) printf '%s' "${BASH_SOURCE[0]%/*}" ;; (*) printf . ;; esac)/address")" || fail "the hive's code holds no tools/hive/address beside watchdog.sh (one line owner/name): the issue is left as it is"
name_ok() { [[ "$1" =~ ^[A-Za-z0-9][A-Za-z0-9._/-]{0,99}$ && ! "$1" =~ \.\. ]]; }  # (a branch's name of the shape the hive takes)

iso() {  # iso VAR <seconds since 1970>: the instant as the ledger writes it, in UTC (bash's own clock format)
  printf -v "$1" '%(%Y-%m-%dT%H:%M:%SZ)T' "$2"
}

# ---- read: the clone alone, no token, no question to GitHub ----------------------------------------------------------
read_clone() {
  local clone="$1" facts="$2" scratch published paused from feed signal entry mode type id size path got
  [ -d "$clone" ] && [ ! -L "$clone" ] || clone=""
  [ ! -e "$facts" ] && [ ! -L "$facts" ] || fail "the file for what was read exists already: $facts"
  scratch="$(mktemp -d)" || fail "no scratch folder"
  trap 'rm -rf "$scratch"' EXIT
  # blob REF PATH MOST: the plain file's bytes into $scratch/blob; 0, 1 when the tree has no such path, 2 otherwise
  blob() {
    timeout 60 git -C "$clone" ls-tree -z "$1" -- "$2" > "$scratch/entry" 2>/dev/null || return 2
    [ -s "$scratch/entry" ] || return 1
    IFS= read -r -d '' entry < "$scratch/entry"  # (« <mode> <type> <object>\t<path> », the path as git holds it: -z quotes nothing)
    path="${entry#*$'\t'}"
    read -r mode type id <<<"${entry%%$'\t'*}"
    # (a plain file, executable or not, as hive.py and the page read one: never a link, whose mode is another)
    { [ "$mode" = 100644 ] || [ "$mode" = 100755 ]; } && [ "$type" = blob ] && [ "$path" = "$2" ] && [[ "$id" =~ ^[0-9a-f]{40}([0-9a-f]{24})?$ ]] || return 2
    size="$(timeout 60 git -C "$clone" cat-file -s "$id" 2>/dev/null)" || return 2
    [[ "$size" =~ ^[0-9]{1,12}$ ]] && [ "$size" -le "$3" ] || return 2
    timeout 60 git -C "$clone" cat-file blob "$id" > "$scratch/blob" 2>/dev/null || return 2
  }
  published="" from=unreadable feed=unreadable signal=unread names=unreadable  # (unread: no clone to read; unreadable: a file not read)
  if [ -n "$clone" ]; then
    published="$(timeout 60 git -C "$clone" rev-parse --verify --quiet 'refs/remotes/origin/HEAD^{commit}' 2>/dev/null)" || published=""
  fi
  if [[ "$published" =~ ^[0-9a-f]{40}([0-9a-f]{24})?$ ]]; then
    # The orders: alarm_hours, a whole number of hours from 1 to HOURS_MOST; none, the default; anything else, the default
    # and a notice (the file is the person's, merged by them: its text is never printed).
    blob "$published" hive/controller.json "$ORDERS_BYTES"
    case $? in
      1) from=default ;;
      0) got="$(timeout 60 python3 -I -c '
import json, sys
try:
    with open(sys.argv[1], encoding="utf-8") as f:
        orders = json.load(f)
except (ValueError, RecursionError, OSError):
    orders = None
hours = orders.get("alarm_hours") if isinstance(orders, dict) else None
if isinstance(orders, dict) and "alarm_hours" not in orders:
    print("default")
elif type(hours) is int and 1 <= hours <= int(sys.argv[2]):
    print(hours)
else:
    print("unreadable")' "$scratch/blob" "$HOURS_MOST" 2>/dev/null)" || got=unreadable
         if [[ "$got" =~ ^[1-9][0-9]{0,2}$ ]]; then HOURS="$got" from=orders; elif [ "$got" = default ]; then from=default; fi ;;
    esac
    # The project's own workflows on the published branch: does one still call the signal (a second writer of the issue)?
    # Each file under .github/workflows/ named *.yml or *.yaml is read (-z: a name git would quote is read as it is); one
    # that cannot be read (a link, a folder, too large) makes the answer unreadable, which write refuses: a second writer
    # unseen would wipe the instants after every run, and nothing would ever be said. A uses: line split over two lines,
    # or a copy of the signal under another name, is not seen (docs/hosting.md says so).
    if timeout 60 git -C "$clone" ls-tree -z --name-only "$published" -- .github/workflows/ > "$scratch/listed" 2>/dev/null; then
      signal=no
      while IFS= read -r -d '' path; do
        case "$path" in *.[yY][mM][lL]|*.[yY][aA][mM][lL]) ;; *) continue ;; esac
        if blob "$published" "$path" "$WORKFLOW_BYTES"; then
          if grep -qiE "^([^#]*[^#A-Za-z0-9_.-])?${HIVE_REPOSITORY//./\\.}/\.github/workflows/signal\.ya?ml@" "$scratch/blob"; then signal=yes; fi
        else
          [ "$signal" = yes ] || signal=unreadable
        fi
      done < "$scratch/listed"
    fi
  fi
  # The branches' names, for write's reading of GitHub's activity: the published one (the clone's origin/HEAD) and the
  # hive's (« branch » in hive/project.json there, main when it says none), each of the shape the hive takes, or unreadable;
  # and whether that file pauses the project (« paused »: true).
  paused=no
  if [[ "$published" =~ ^[0-9a-f]{40}([0-9a-f]{24})?$ ]]; then
    head="$(timeout 60 git -C "$clone" symbolic-ref --quiet refs/remotes/origin/HEAD 2>/dev/null)" || head=""
    head="${head#refs/remotes/origin/}"
    if blob "$published" hive/project.json "$ORDERS_BYTES"; then
      got="$(timeout 120 python3 -I -c '
import json, sys
try:
    with open(sys.argv[1], encoding="utf-8") as f:
        settings = json.load(f)
except (ValueError, RecursionError, OSError):
    settings = None
branch = settings.get("branch", "main") if isinstance(settings, dict) else None
print("yes" if isinstance(settings, dict) and settings.get("paused") is True else "no")
print(branch if isinstance(branch, str) else "unreadable")' "$scratch/blob" 2>/dev/null)" || got=$'no\nunreadable'
      paused="${got%%$'\n'*}" got="${got#*$'\n'}"
      if name_ok "$head" && name_ok "$got" && [ "$head" != "$got" ]; then names="$head $got"; fi
    fi
  fi
  # The feed's time, on the state's branch: none before a first run; a time unread, or more than an hour ahead, is unreadable.
  if [ -n "$clone" ]; then
    if ! timeout 60 git -C "$clone" rev-parse --verify --quiet 'refs/remotes/origin/hive-state^{commit}' > /dev/null 2>&1; then
      timeout 60 git -C "$clone" rev-parse --git-dir > /dev/null 2>&1 && feed=none
    else
      blob refs/remotes/origin/hive-state feed.json "$FEED_BYTES"
      case $? in
        1) feed=none ;;  # (a state with no feed yet, as due reads it: before a first run's feed)
        2) ;;
        0)
      got="$(timeout 120 python3 -I -c '
import datetime as dt, json, re, sys
try:
    with open(sys.argv[1], encoding="utf-8") as f:
        made = json.load(f)
except (ValueError, RecursionError, OSError):
    made = None
made = made.get("generated_at") if isinstance(made, dict) else None
try:
    at = dt.datetime.strptime(made, "%Y-%m-%dT%H:%M:%SZ") if isinstance(made, str) and re.fullmatch("[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", made) else None
except ValueError:
    at = None
print(int(at.replace(tzinfo=dt.timezone.utc).timestamp()) if at is not None and 2000 <= at.year <= 2999 else "unreadable")' "$scratch/blob" 2>/dev/null)" || got=unreadable
        [[ "$got" =~ ^[1-9][0-9]{8,10}$ ]] && feed="$got" ;;
      esac
    fi
  fi
  # (a paused project's runs write no feed: the time of its last one says nothing; a feed that does not read is said still)
  if [ "$paused" = yes ] && [[ "$feed" =~ ^[0-9]+$ ]]; then feed=paused; fi
  printf 'hours=%s from=%s\nfeed=%s\nsignal=%s\nnames=%s\n' "$HOURS" "$from" "$feed" "$signal" "$names" > "$facts" || fail "the file could not be written: $facts"
  echo "watchdog: alarm_hours $HOURS ($from); the feed's time: $feed; a workflow that calls the signal: $signal"
  exit 0
}

case "${1:-}" in
  read) [ $# -eq 3 ] || fail "read takes the project's clone and a new file"; read_clone "$2" "$3" ;;
  write) [ $# -eq 4 ] || fail "write takes due's output, due's exit code and the file read wrote" ;;
  *) fail "it takes read <the project's clone> <a new file>, or write <due's output> <due's exit code> <that file>" ;;
esac
out="$2" code="$3" facts="$4"

# ---- write: what was read, then the issue --------------------------------------------------------------------------
[[ "${REPOSITORY:-}" =~ ^[A-Za-z0-9]([A-Za-z0-9-]{0,37}[A-Za-z0-9])?/[A-Za-z0-9._-]{1,100}$ ]] || fail "REPOSITORY is not owner/name"
gh="$(command -v gh)" || fail "gh is not on this PATH"
now="$(date -u +%s)" && [[ "$now" =~ ^[0-9]{9,11}$ ]] || fail "the clock does not answer in seconds"
scratch_err="$(mktemp)" || fail "no scratch file for gh's own words"
trap 'rm -f "$scratch_err"' EXIT

keys=()
lines=()
declare -A line_of=() since_of=() said_of=() before_since=() before_said=() at_once=() counted=()
add() {  # add KEY LINE: an item due now, in the order read (a key seen twice keeps its first line)
  [ -n "${line_of[$1]+x}" ] && return 0
  keys+=("$1")
  line_of[$1]="$2"
}
notes=""
partial=""

# What read wrote: three lines of fixed shapes; anything else is a failed reading, an item of its own.
feed="" signal="" names=unreadable
got_facts=0
if [ -f "$facts" ] && [ ! -L "$facts" ]; then
  while IFS= read -r said || [ -n "$said" ]; do
    if [[ "$said" =~ ^hours=([1-9][0-9]{0,2})\ from=(orders|default|unreadable)$ ]] && [ "${BASH_REMATCH[1]}" -le "$HOURS_MOST" ]; then
      HOURS="${BASH_REMATCH[1]}"
      [ "${BASH_REMATCH[2]}" != unreadable ] || notes="${notes}NOTE orders hours=$HOURS: hive/controller.json on the published branch holds no alarm_hours this watchdog reads (a whole number of hours, 1 to $HOURS_MOST): it waits $HOURS"$'\n'
      got_facts=$((got_facts + 1))
    elif [[ "$said" =~ ^feed=([1-9][0-9]{8,10}|none|paused|unreadable)$ ]]; then
      feed="${BASH_REMATCH[1]}"; got_facts=$((got_facts + 1))
    elif [[ "$said" =~ ^signal=(yes|no|unreadable|unread)$ ]]; then
      signal="${BASH_REMATCH[1]}"; got_facts=$((got_facts + 1))
    elif [[ "$said" =~ ^names=(unreadable|[A-Za-z0-9][A-Za-z0-9._/-]{0,99}\ [A-Za-z0-9][A-Za-z0-9._/-]{0,99})$ ]]; then
      names="${BASH_REMATCH[1]}"; got_facts=$((got_facts + 1))
    else
      got_facts=-9
    fi
  done < "$facts"
fi
# Two writers of one issue: the signal's job brings the issue's text back to its own after each run, which wipes the
# instants this watchdog keeps; nothing would ever alarm. Say it loudly, and write nothing.
[ "$signal" != yes ] || fail "a workflow of the project still calls $HIVE_REPOSITORY's signal.yml, which writes the same issue after each run: take that job out of the caller (docs/hosting.md, \"The watchdog: one issue, kept by the hour\"); the issue is left as it is"
[ "$signal" != unreadable ] || fail "a file of the project's .github/workflows/ on the published branch could not be read (a link, a folder, more than a MiB), so whether it still calls $HIVE_REPOSITORY's signal.yml, a second writer of the same issue, is not known: the issue is left as it is"
if [ "$got_facts" != 4 ]; then
  add "cannot:facts" "CANNOT facts: the watchdog's own reading of the clone (alarm_hours, the feed's time) is missing or of another shape: the job's log says why"
  feed=""
fi

# due's lines: due's own shape, or not taken.
odd=0 read_ok="" dues=0 cannots=0
if [ -f "$out" ] && [ ! -L "$out" ]; then
  while IFS= read -r said || [ -n "$said" ]; do
    if [ "${#said}" -gt 1200 ] || ! [[ "$said" =~ ^(DUE|HELD|WAIT|NOTE|CANNOT)\ [a-z][a-z-]{0,23}(\ [a-z_]{1,24}=[A-Za-z0-9._:+-]+){0,8}(:\ [^\`@#]*)?$ ]] \
        || ! [[ "$said" =~ ^[\ -~]*$ ]]; then
      case "$said" in ""|NEXT|"NEXT "*) ;; *) odd=$((odd + 1)) ;; esac  # (any other line counts: a level misspelt is never dropped unseen)
      continue
    fi
    case "$said" in
      "NOTE read "*) read_ok=1 ;;
      "DUE "*)
        key=" ${said%%: *} "
        key="${key#* key=}"
        key="${key%% *}"
        if ! [[ "$key" =~ ^$KEY$ ]]; then odd=$((odd + 1)); continue; fi
        dues=$((dues + 1))
        add "$key" "$said" ;;
      "CANNOT "*)
        item="${said#CANNOT }"
        item="${item%%[ :]*}"
        cannots=$((cannots + 1))
        add "cannot:$item" "$said" ;;
      "WAIT "*) lines+=("$said") ;;
    esac
  done < "$out"
fi
[ "$odd" = 0 ] || add "cannot:shape" "CANNOT shape count=$odd: line(s) of due's output of a shape this watchdog does not read: the job's log holds them"
case "$code" in
  0|11) [ -n "$read_ok" ] && [ "$dues" = 0 ] ;;
  10) [ -n "$read_ok" ] && [ "$dues" -gt 0 ] ;;
  2) [ "$cannots" -gt 0 ] ;;
  *) false ;;
esac || add "cannot:due" "CANNOT due code=$([[ "$code" =~ ^[0-9]{1,3}$ ]] && echo "$code" || echo none): hive.py due did not end as it ends after a reading: the job's log holds its output"

# The feed: no run wrote it for longer than alarm_hours (failing runs, a schedule GitHub disabled, a broken chain of runs).
# A project its architect paused has no run that writes it: said as a note, whose words never change, and alarms nobody.
case "$feed" in
  paused) notes="${notes}NOTE paused: hive/project.json on the published branch pauses the project: its runs write no feed while it does, and the age of the last is not looked at"$'\n' ;;
  unreadable) add "cannot:feed" "CANNOT feed: the feed on the branch hive-state holds no time this watchdog reads, or one more than an hour ahead" ;;
  [0-9]*)
    if [ "$feed" -gt $((now + 3600)) ]; then
      add "cannot:feed" "CANNOT feed: the feed on the branch hive-state holds no time this watchdog reads, or one more than an hour ahead"
    elif [ $((now - feed)) -ge $((HOURS * 3600)) ]; then
      iso made "$feed"
      add "stale:$feed" "DUE stale key=stale:$feed generated_at=$made hours=$(((now - feed) / 3600)): no run wrote the feed for longer than alarm_hours: the run's workflow page says why (a disabled workflow is enabled there; a broken chain of runs is started by hand)"
      since_of[stale:$feed]="$feed"
    fi ;;
esac
# GitHub's activity of the repository, the last seven days: what the account the hive's run pushes as
# (github-actions[bot]) does that the run never does (by the branch's role: on another branch or the published one, a
# push, a force-push, a branch made, a merge or a deletion; a deletion of the hive's branch or hive-state; a merge into
# the hive's or hive-state), and a force-push to the published branch, the hive's or hive-state (hive.py
# due_pushes asks the same, but the force-pushes one guarded branch at a time, ACTIVITY_BOT). Each is said at once, its key the activity's id; a branch is
# said by its role alone, never by the name GitHub gives; the force-pushes first, then the newest, PUSHES_MOST keys,
# then one for the rest, their count in its key. Every page of each question is read (gh --paginate: the whole week,
# under the issues' token); more than ACTIVITY_MOST entries for one question, or an entry of another shape, is CANNOT.
if [ "$names" = unreadable ]; then
  add "cannot:names" "CANNOT names: the published branch or the hive's branch could not be read from the clone: GitHub's activity is not read this hour"
else
  read -r pub hivebranch <<<"$names"
  bot="github-actions%5Bbot%5D" window="time_period=week&per_page=$ACTIVITY_PAGE" pushes_seen=()
  unread="CANNOT activity: GitHub's activity of the repository could not be read whole: pushes outside the hive's branches are not all looked for this hour"
  for question in "activity_type=force_push&$window" "actor=$bot&$window" "actor=$bot&activity_type=branch_creation&$window" "actor=$bot&ref=$pub&$window"; do
    # (bounded in time, and in lines: gh stops paging once the reading past ACTIVITY_MOST is closed, and that is CANNOT)
    if ! got="$(set -o pipefail; timeout "$ACTIVITY_SECONDS" "$gh" api --paginate --method GET "repos/$REPOSITORY/activity?$question" --jq 'def word: if type == "string" and test("^\\S+$") then . else "-" end; if type != "array" then error("not a list") else .[] | if type == "object" and (.id | type) == "number" and .id == (.id | floor) and (.activity_type | type) == "string" and (.activity_type | test("^[a-z_]{1,40}$")) and (.ref | type) == "string" and .ref != "" then "\(.id) \(.activity_type) \(.timestamp | word) \(.actor | if type == "object" then .login else null end | word) \(.ref)" else "-" end end' 2>"$scratch_err" | head -n "$((ACTIVITY_MOST + 1))")"; then
      add "cannot:activity" "$unread"
      continue
    fi
    entries=0 bad=0
    while read -r id type at actor ref; do
      [ -n "$id" ] || continue
      entries=$((entries + 1))
      [[ "$id" =~ ^[1-9][0-9]{0,19}$ && "$type" =~ ^[a-z_]{1,40}$ ]] || { bad=$((bad + 1)); continue; }
      [[ "$at" =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$ ]] || at=unknown
      case "$ref" in
        "refs/heads/$pub") role=published ;;
        "refs/heads/$hivebranch") role=hive-branch ;;
        refs/heads/hive-state) role=hive-state ;;
        *) role=other ;;
      esac
      for item in bot-push force-push; do
        case "$item" in
          bot-push) [ "$actor" = "github-actions[bot]" ] || continue
                    case "$role:$type" in
                      other:push|other:force_push|other:branch_creation|other:pr_merge|other:merge_queue_merge|other:branch_deletion) ;;
                      published:push|published:force_push|published:branch_creation|published:pr_merge|published:merge_queue_merge|published:branch_deletion) ;;
                      hive-branch:pr_merge|hive-branch:merge_queue_merge|hive-branch:branch_deletion) ;;
                      hive-state:pr_merge|hive-state:merge_queue_merge|hive-state:branch_deletion) ;;
                      *) continue ;;
                    esac ;;
          force-push) [ "$type" = force_push ] && [ "$role" != other ] || continue ;;
        esac
        [ -z "${counted[$item:$id]+x}" ] || continue
        counted[$item:$id]=1
        padded="00000000000000000000$id"
        rank=0; [ "$item" != force-push ] || rank=1  # (a force-push to the hive's or the published branch listed first)
        pushes_seen+=("$rank${padded: -20} $item $id $role $at")
      done
    done <<<"$got"
    if [ "$bad" -gt 0 ] || [ "$entries" -gt "$ACTIVITY_MOST" ]; then
      add "cannot:activity" "$unread"
    fi
  done
  pushes=0 ranked=""
  if [ "${#pushes_seen[@]}" -gt 0 ]; then
    ranked="$(printf '%s\n' "${pushes_seen[@]}" | LC_ALL=C sort -r)" || { ranked=""; add "cannot:activity" "$unread"; }
  fi
  while read -r _ item id role at; do  # (force-pushes first, then newest first: the ids GitHub gives grow with time)
    [ -n "$item" ] || continue
    pushes=$((pushes + 1))
    [ "$pushes" -le "$PUSHES_MOST" ] || continue
    case "$item" in
      bot-push) hint="GitHub's activity shows a push, a merge or a deletion by github-actions[bot], the account the hive's run pushes as, that the run never makes: read it on the repository's activity page" ;;
      *) hint="GitHub's activity shows a force-push to the published branch, the hive's branch or hive-state: read it on the repository's activity page" ;;
    esac
    add "$item:$id" "DUE $item key=$item:$id id=$id branch=$role at=$at: $hint"
    at_once[$item:$id]=1
  done <<<"$ranked"
  if [ "$pushes" -gt "$PUSHES_MOST" ]; then
    more=$((pushes - PUSHES_MOST))
    add "pushes:more:$more" "DUE pushes key=pushes:more:$more count=$more: more such pushes in GitHub's activity than this issue lists (the newest are listed): the repository's activity page shows them all"
    at_once[pushes:more:$more]=1
  fi
fi
for key in "${keys[@]}"; do
  case "$key" in cannot:*) partial=1 ;; esac
done

# ---- the issue: the first the run's own token opened under that title (no pull request), its number, state and text --
api() {  # api VAR ARGS…: one question to GitHub's API by gh, its answer in VAR, or the job fails (never in a $(…))
  local into="$1" got_
  shift
  local err_="$scratch_err"
  got_="$("$gh" api "$@" 2>"$err_")" || {
    said_="$(head -c 300 "$err_" 2>/dev/null | tr -c ' -~' ' ')"  # (gh's own words, printable and short: never the token, which gh does not print)
    fail "GitHub's API did not answer ($2 $3: ${said_:-no word}): the issue is left as it is"
  }
  printf -v "$into" '%s' "$got_"
}
ours="[.[] | select(.title == \"$TITLE\" and (.pull_request | not) and .user.login == \"github-actions[bot]\") | \"\(.number) \(.state)\"]"
api found --method GET "repos/$REPOSITORY/issues?state=all&creator=github-actions%5Bbot%5D&sort=created&direction=asc&per_page=100" \
  --jq "$ours | first // \"\""
if [ -z "$found" ]; then
  # Asked again, every issue and pull request, whoever made them, oldest first, a page at a time: never a second issue
  # made because a filter missed the first. Pages to the last one (fewer than 100), or the job fails and writes nothing.
  page=1
  while :; do
    api got --method GET "repos/$REPOSITORY/issues?state=all&sort=created&direction=asc&per_page=100&page=$page" --jq "\"\\(length) \" + ($ours | first // \"\")"
    count="${got%% *}" found="${got#* }"
    [[ "$count" =~ ^[0-9]{1,3}$ ]] && [ "$count" -le 100 ] && [[ "$got" == *" "* ]] || fail "GitHub's answer about the issues is of a shape this script does not read"
    [ -z "$found" ] || break
    [ "$count" = 100 ] || break  # (the last page: no issue of its own yet)
    [ "$page" -lt "$PAGES_MOST" ] || fail "more than $((PAGES_MOST * 100)) issues and pull requests, and none read as its own: the issue is left as it is, and none is made"
    page=$((page + 1))
  done
fi
number="${found%% *}" state="${found#* }"
[ -z "$found" ] || [[ "$number" =~ ^[1-9][0-9]{0,9}$ && "$state" =~ ^(open|closed)$ ]] || fail "GitHub's answer about the issue is of a shape this script does not read"
body=""
if [ -n "$found" ]; then
  api body --method GET "repos/$REPOSITORY/issues/$number" --jq '.body // ""'
fi
# The line kept: « <!-- hive-due since keys=<key>/<seconds>[/said] … --> ». A line of another shape (the signal's, a hand's)
# is not read: every item is then first seen now.
marker="" taken=0
while IFS= read -r said; do
  said="${said%$'\r'}"
  case "$said" in "<!-- hive-due since keys="*" -->") marker="$said"; break ;; esac
done <<<"$body"
if [ "${#marker}" -gt 24000 ]; then
  echo "::warning::watchdog: the issue's line of instants is longer than this script reads: each item is first seen now"
fi
if [ -n "$marker" ] && [ "${#marker}" -le 24000 ]; then
  listed="${marker#<!-- hive-due since keys=}"
  listed="${listed% -->}"
  read -r -a tokens <<<"$listed"  # (split on blanks alone: no pattern is expanded)
  for token in "${tokens[@]}"; do
    if [[ "$token" =~ ^($KEY)/([1-9][0-9]{8,10})(/said)?$ ]] && [ "$taken" -lt "$KEYS_MOST" ]; then
      key="${BASH_REMATCH[1]}" at="${BASH_REMATCH[2]}"
      [ "$at" -le "$now" ] || at="$now"  # (an instant ahead of the clock is now: never older than seen)
      before_since[$key]="$at"
      [ -z "${BASH_REMATCH[3]}" ] || before_said[$key]=1
      taken=$((taken + 1))
    else
      taken=-1; break
    fi
  done
  if [ "$taken" = -1 ]; then
    echo "::warning::watchdog: the issue's line of instants is of a shape this script does not read: each item is first seen now"
    before_since=() before_said=()
  fi
fi

# Each key: first seen when the issue says, else now (a stale feed: the feed's own time). A reading that failed keeps
# every key the issue listed, with its instant: it was not read, it was not handled.
if [ -n "$partial" ]; then
  for key in "${!before_since[@]}"; do
    [ -n "${line_of[$key]+x}" ] || add "$key" "KEPT $key: not read this hour (a reading failed): still due, as far as this issue knows"
  done
fi
[ "${#keys[@]}" -le "$KEYS_MOST" ] || fail "${#keys[@]} keys, more than the $KEYS_MOST the issue keeps: the issue is left as it is"
overdue=() fresh=() kept=()
for key in "${keys[@]}"; do
  at="${before_since[$key]:-${since_of[$key]:-$now}}"
  since_of[$key]="$at"
  if [ $((now - at)) -ge $((HOURS * 3600)) ] || [ -n "${at_once[$key]:-}" ]; then  # (a push the run never makes: said at once)
    overdue+=("$key")
    [ -n "${before_said[$key]:-}" ] || fresh+=("$key")
    said_of[$key]=1
  else
    [ -z "${before_said[$key]:-}" ] || said_of[$key]=1  # (said once, it stays said while the key is due)
  fi
  kept+=("$key/$at${said_of[$key]:+/said}")
done

iso when "$now"
block="" sinces=""
for key in "${keys[@]}"; do
  block="$block${line_of[$key]}"$'\n'
  iso at "${since_of[$key]}"
  sinces="$sinces$key since $at${said_of[$key]:+, said here}"$'\n'
done
for said in "${lines[@]}"; do block="$block$said"$'\n'; done
block="$block$notes"
mark="<!-- hive-due since keys=${kept[*]} -->"
[ "${#mark}" -le 24000 ] || fail "the line of instants would be too long for the issue: the issue is left as it is"
intro="What is due on this project, as the hive's watchdog reads it, once an hour at most, from the project's clone (hive.py due, offline) and from GitHub's activity of the repository (docs/hosting.md in $HIVE_REPOSITORY, \"The watchdog: one issue, kept by the hour\"). This issue is opened, reopened or commented on only when an item has been due longer than $HOURS hours (alarm_hours, in hive/controller.json), when no run wrote the feed for that long, or at once when the activity shows a push the hive's run never makes; it is closed when nothing has. Its text changes when what is due changes, which notifies nobody."
if [ "${#keys[@]}" = 0 ] && [ -z "$block" ]; then
  text="$intro"$'\n\n'"Nothing is due."$'\n\n'"$mark"
else
  text="$intro"$'\n\n```\n'"$block"$'```\n\n'"Due since (UTC):"$'\n\n```\n'"$sinces"$'```\n\n'"$mark"
  if [ "${#text}" -gt 60000 ]; then
    text="$intro"$'\n\n'"Due's lines are too long for this issue: the watchdog's log holds them."$'\n\n'"Due since (UTC):"$'\n\n```\n'"$sinces"$'```\n\n'"$mark"
  fi
fi

if [ -z "$found" ]; then
  # The first hour: the issue is made, which GitHub notifies once (the watchdog is in place), and closed at once
  # unless something has already been due that long.
  api made --method POST "repos/$REPOSITORY/issues" -f "title=$TITLE" -f "body=$text" --jq .number
  [[ "$made" =~ ^[1-9][0-9]{0,9}$ ]] || fail "GitHub's answer about the issue made is of a shape this script does not read"
  if [ "${#overdue[@]}" = 0 ]; then
    api done_ --method PATCH "repos/$REPOSITORY/issues/$made" -f state=closed
    echo "watchdog: issue $made made and closed: nothing due longer than $HOURS hours"
  else
    echo "watchdog: issue $made opened: due longer than $HOURS hours: ${overdue[*]}"
  fi
  exit 0
fi
if [ "${#fresh[@]}" -gt 0 ]; then
  news=""
  for key in "${fresh[@]}"; do
    iso at "${since_of[$key]}"
    news="$news${line_of[$key]}"$'\n'"  (due since $at)"$'\n'
  done
  if [ "${#news}" -gt 50000 ]; then  # (a comment holds 65536 characters at most: the keys alone, their lines are in the text)
    news="$(printf '%s\n' "${fresh[@]}")"$'\n'
  fi
  # The comment first, then the text that marks its keys said: a comment that failed leaves them unsaid in the issue's
  # line, and it is posted again the next hour.
  if [ "$state" = closed ]; then
    api done_ --method PATCH "repos/$REPOSITORY/issues/$number" -f state=open
  fi
  api done_ --method POST "repos/$REPOSITORY/issues/$number/comments" -f "body=Due longer than $HOURS hours, as of $when:"$'\n\n```\n'"$news"$'```'
  api done_ --method PATCH "repos/$REPOSITORY/issues/$number" -f "body=$text"
  echo "watchdog: issue $number $( [ "$state" = closed ] && echo "reopened and " )commented on: due longer than $HOURS hours: ${fresh[*]}"
  exit 0
fi
if [ "${#overdue[@]}" = 0 ] && [ "$state" = open ]; then
  api done_ --method PATCH "repos/$REPOSITORY/issues/$number" -f "body=$text" -f state=closed
  echo "watchdog: issue $number closed: nothing due longer than $HOURS hours"
  exit 0
fi
plain="${body//$'\r'/}"
plain="${plain%"${plain##*[![:space:]]}"}"  # (as GitHub may give it back: no CR, no blank at its end)
if [ "$plain" != "$text" ]; then  # (its state left as it is: a person who closed it while the same items are due is not overruled)
  api done_ --method PATCH "repos/$REPOSITORY/issues/$number" -f "body=$text"
  echo "watchdog: issue $number brought up to date, nothing newly due longer than $HOURS hours: nobody notified"
  exit 0
fi
echo "watchdog: issue $number as it was: nothing changed"
