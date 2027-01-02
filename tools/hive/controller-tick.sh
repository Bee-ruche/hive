#!/usr/bin/env bash
# One tick of a project's controller, tier 1 (docs/controller.md): no model, no token in any container. Run by the person's
# schedule entry, which carries the digest of the machine's config and of the private check:
#
#   bash ~/.hive/controller/hive/tools/hive/controller-tick.sh <owner/name> --digest <sha256>
#   bash ~/.hive/controller/hive/tools/hive/controller-tick.sh <owner/name> --print-digest    (the digest the files have now)
#
# Each tick:
#   1. reads ~/.hive/controller/<owner>__<name>.conf (the machine's facts, the bootstrap's: key=value lines, each held to
#      its own pattern) and the private check the config names, once each, and the digest of those very bytes must be
#      the one the schedule entry carries (a change is the person's: tools/hive/controller.sh set, then the new entry);
#      copies of what it read go to <owner>__<name>.seen/, which the controller's session reads, never the files;
#   2. holds this machine to the config: gh (the config's path, its config folder) answers as the config's account,
#      Docker answers within 30 seconds and runs fewer containers than the config allows (else WAIT, nothing done);
#   3. takes the hive into its own clone (~/.hive/controller/hive, which the session's rules name) at the
#      commit hive/pins.json advises on the hive's main (`advised`: hexadecimal, a commit of main, one that holds this
#      script), never at a moving main; one tick at a time takes it (a lock), and builds its tool image there;
#   4. runs hive.py due in that image, GitHub asked with this machine's gh (--answers, as tools/hive/due-tick.sh --gh),
#      given the account gh answers as, the config's, as GitHub spells it (--account: its runs are its publications' checks),
#      with --daily once a day at the config's daily_hour (local time) or later: the doctor's MISSING and WRONG, the
#      day's report, a new measure;
#   5. writes the heartbeat (<owner>__<name>.heartbeat: one line, the tick's time, its code, the digest, the machine's id,
#      the hive's commit) and one line to the journal (<owner>__<name>.journal, kept under a megabyte, the one before as
#      .journal.1).
# Its notes: <owner>__<name>.args (due's NEXT: --since and the --told keys the session adds), .out (due's lines), .err.
# Exit code: due's (0 nothing, 10 something to do: wake the session, 11 only to wait); 2 not read or refused (a config,
# an account, an advised commit, a digest that does not hold, Docker down: the .out holds one CANNOT line saying which);
# 3 a clone failed; 4 out of its time (tick_timeout), its container killed.
#
# Needs bash (Git Bash on Windows, Terminal on macOS, Linux), git, Docker and gh. Every line runs from inside main, which
# bash reads whole before it runs it: the checkout below rewrites this very file. tools/hive/test_hive.py
# (TestTheControllerTick) runs it with stand-ins for docker and gh.
{ builtin set +x +v +a +e +u +o pipefail; builtin unset BASH_ENV ENV CDPATH; } 2>/dev/null  # (not BASH_XTRACEFD: unsetting it closes the descriptor it names, stdout itself if 1)  # (SHELLOPTS and
# BASHOPTS are read-only: the options a caller's would bring are the ones turned off here)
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

take_lock() {  # take_lock LOCK TOKEN MOST: 0 once LOCK is ours (its owner file says TOKEN); 1 after MOST seconds of waiting
  local lock="$1" token="$2" most="$3" waited=0 aside seen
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
    [ "$waited" -le "$most" ] || return 1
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

ASK_ROUNDS=6        # --gh: the most calls of due in one tick (each asks what the answers before it let it see)
ASK_MOST=120        # --gh: the most questions one tick asks GitHub
ANSWER_BYTES=8388608  # --gh: the most one answer may weigh (due's own bound, DUE_ANSWER_BYTES)

askable() {  # askable PROJECT PATH: status 0 when PATH is a question due asks of PROJECT (hive.py due_askable: the same pattern)
  local name="${1//./\\.}" value='[A-Za-z0-9._/%-]+'  # (no count above 255: Git Bash's regular expressions take none)
  [ "${#2}" -le 2000 ] || return 1
  # (gh fills :owner, :repo and :branch, ended by a character that is not a word's, from the folder it runs in: never in a question)
  [[ ! "$2" =~ :(owner|repo|branch)($|[^A-Za-z0-9_]) ]] || return 1
  [[ "$2" =~ ^repos/$name/(actions/runs/[0-9]{1,20}/jobs\?per_page=100|pulls/[0-9]{1,10}|actions/runs\?head_sha=[0-9a-f]{40}\&event=pull_request\&branch=$value\&actor=[A-Za-z0-9-]{1,39}\&per_page=100\&page=[0-9]{1,2}|actions/workflows/[A-Za-z0-9._-]{1,100}(/runs\?branch=$value\&event=(schedule|workflow_dispatch|push)\&per_page=[0-9]{1,3})?|pulls\?state=open(\&base=$value)?\&head=[A-Za-z0-9._/%:-]+\&per_page=100|activity\?(activity_type=force_push(\&ref=$value)?|actor=github-actions%5Bbot%5D(\&activity_type=branch_creation|\&ref=$value)?)\&time_period=week\&per_page=100)$ ]]
}

sha256_of() {  # sha256_of TEXT: its SHA-256 (sha256sum, or shasum on macOS)
  local said
  if command -v sha256sum > /dev/null 2>&1; then said="$(printf '%s' "$1" | sha256sum)"; else said="$(printf '%s' "$1" | shasum -a 256)"; fi
  printf '%s' "${said%% *}"
}

ask_github() {  # ask_github GH PATH FILE DEADLINE: one GET by this machine's gh, written as due reads an answer (DueAnswers):
  # how, then the body; gh killed past DEADLINE (seconds since the epoch: status 4, nothing written)
  local body="$3.body" said how pid ended rounds=0 q_
  set -m  # (its own process group: gh and what it starts are killed together past the deadline)
  ( cd "${3%/*}" && "$1" api --method GET "$2" 2> "$3.said" < /dev/null | head -c $((ANSWER_BYTES + 1)) > "$body"; exit "${PIPESTATUS[0]}" ) &
  pid=$!
  set +m
  while kill -0 "$pid" 2>/dev/null && [ "$(date +%s)" -lt "$4" ]; do  # (the first second in nine looks, the soonest first: an answer that comes at once waits no whole second)
    if [ "$rounds" = 0 ]; then for q_ in 0.02 0.03 0.05 0.1 0.1 0.15 0.15 0.2 0.2; do kill -0 "$pid" 2>/dev/null || break; sleep "$q_"; done; else sleep 1; fi
    rounds=$((rounds + 1))
  done
  if kill -0 "$pid" 2>/dev/null; then kill_group "$pid"; rm -f "$body" "$3.said"; return 4; fi
  wait "$pid"; ended=$?
  if [ "$ended" = 0 ] && [ "$(wc -c < "$body" | tr -d ' ')" -le "$ANSWER_BYTES" ]; then how=ok
  else
    said="$(head -c 4096 "$3.said" | tr '[:upper:]' '[:lower:]')"
    case "$said" in *"rate limit"*) how=bound ;; *"http 404"*) how=absent ;; *) how=error ;; esac
    : > "$body"
  fi
  { printf '%s\n' "$how"; cat "$body"; } > "$3" && rm -f "$body" "$3.said"
}

exec_bounded() {  # exec_bounded DEADLINE NAME OUT ERR IN ARG…: docker exec, killed with its container past DEADLINE (seconds
  # since the epoch); IN its standard input (/dev/null for none); sets code (4 past the deadline)
  local deadline="$1" name="$2" out="$3" err="$4" in="$5" pid rounds=0 q_
  shift 5
  MSYS_NO_PATHCONV=1 docker exec -i "$@" < "$in" > "$out" 2>> "$err" &
  pid=$!
  while kill -0 "$pid" 2>/dev/null && [ "$(date +%s)" -lt "$deadline" ]; do  # (the first second in nine looks, the soonest first, as in ask_github)
    if [ "$rounds" = 0 ]; then for q_ in 0.02 0.03 0.05 0.1 0.1 0.15 0.15 0.2 0.2; do kill -0 "$pid" 2>/dev/null || break; sleep "$q_"; done; else sleep 1; fi
    rounds=$((rounds + 1))
  done
  if kill -0 "$pid" 2>/dev/null; then
    docker kill "$name" > /dev/null 2>&1
    docker rm -f "$name" > /dev/null 2>&1
    kill "$pid" 2>/dev/null
    wait "$pid" 2>/dev/null
    code=4
    return
  fi
  wait "$pid"; code=$?
}

# The private check's words (docs/controller.md, "The private check, run by the tick"): a reason off these lists is no word.
CHECK_PASSES="ok"
CHECK_FAILS="unit-differs"
CHECK_CANNOTS="arguments|not-filled|same-paths|bounds|no-docker-or-git|docker-context|docker-host|docker-unsteady|no-controller-folder|no-log|no-work-folder|clone|commit-not-fetched|no-common-history|diff|empty-range|unmapped-path|unit-name|no-unit|same-path-absent|sandbox-changed|held-out-missing|held-out-changed|archive|no-sandbox|sandbox-build|unit-unchecked|nothing-run|out-of-time"
CUT_WAKE_SECONDS=3600  # an open cut's pull request wakes the session once an hour at most
CONF_BYTES=8192      # the config: the most it may weigh
CODEX_OFFERED=no     # ai_kind=codex (docs/controller.md, "The roles under Codex"): refused until the hive's owner opens it, by this word alone
CHECK_BYTES=1048576  # the private check
CHECK_FAIL_MINUTES=360  # a FAIL of the private check is run again past six hours (revert.sh takes none older)
JOURNAL_BYTES=1048576
OUT_BYTES=4194304    # due's lines, as the tick keeps them
DAILY_RETRY=3600     # a day's items that could not be read are tried again an hour later, not at every tick
DAILY_SPAN=21600     # and over six hours from the day's first try at most: then the day is closed, what it could not read said

# What the traps clean, whatever stops the tick (globals: a trap runs after main has returned).
TICK_WORK="" TICK_LOCK="" TICK_TOKEN="" TICK_BUSY="" TICK_TOUCHER="" TICK_CONTAINER="" QUIET=0 TICK_START="" TICK_DEADLINE=""
BUSY_MINUTES=150  # above the longest tick (twice tick_timeout, two hours at most): a busy mark older is a dead tick's
BUSY_STILL_MINUTES=5  # a tick touches its busy mark each minute: one untouched this long, its owner gone, is a dead tick's
WAKE=0 TOLD_LINE="" RETRIED=""  # (three failed ticks in a row wake the session once: beat; RETRIED: the keys a retry took out at this tick's fold)
PAUSED=no PUBLISH=yes ORDERS_REFUSED="" CHECKED="" UNTOLD=""  # (the orders as the container read them; the private check's word)
FAILS_TO_WAKE=3 FAILS_WAKE_SECONDS=1800  # (and half an hour at least since the first: at a pace of 5 minutes, three are ten minutes of a busy Docker)

cleanup() {
  [ -z "$TICK_CONTAINER" ] || { docker kill "$TICK_CONTAINER" > /dev/null 2>&1; docker rm -f "$TICK_CONTAINER" > /dev/null 2>&1; }
  [ -z "$TICK_TOKEN" ] || give_lock "$TICK_LOCK" "$TICK_TOKEN"
  [ -z "$TICK_WORK" ] || rm -rf "$TICK_WORK"
  # (asked again until it is gone, a second at most: a stop that reaches it, or the pause it starts, before either has its
  # own way with signals is lost, and the wait would last a whole round)
  if [ -n "$TICK_TOUCHER" ]; then
    for touch_try in 1 2 3 4 5 6 7 8 9 10; do kill "$TICK_TOUCHER" 2>/dev/null || break; sleep 0.1; done
    wait "$TICK_TOUCHER" 2>/dev/null
  fi
  [ -z "$TICK_BUSY" ] || [ "$(head -n 1 "$TICK_BUSY/owner" 2>/dev/null)" != "$$" ] || rm -rf "$TICK_BUSY"
  TICK_CONTAINER="" TICK_TOKEN="" TICK_WORK="" TICK_BUSY="" TICK_TOUCHER=""
}

put() {  # put FILE: the standard input written to FILE by a rename, never through a name planted there (a link: replaced, not followed)
  local temporary="$1.new.$$"
  rm -f "$temporary" && cat > "$temporary" && mv -f "$temporary" "$1"
}

run_due() {  # run_due DAILY (main's variables): due in one container kept for the tick, round after round with --answers, GitHub
  # asked here by gh (as tools/hive/due-tick.sh --gh); sets code; due's last lines in $TICK_WORK/out
  local deadline answers round asked path file code_due extra="" said="" out="$TICK_WORK/out" err="$TICK_WORK/err"
  [ "$1" = 1 ] && extra="--daily"
  : > "$out"; : > "$err"
  answers="$TICK_WORK/answers"
  mkdir "$answers" || { code=2; return; }
  deadline=$(( $(date +%s) + $(upto "$seconds") ))
  TICK_CONTAINER="$name"
  MSYS_NO_PATHCONV=1 docker run --pull=never --rm -d --init --name "$name" --read-only --tmpfs /tmp:rw,exec,size=1g --pids-limit 4096 \
    --cpus "$cpus" --memory "$memory" --memory-swap "$memory" --user 65534:65534 --cap-drop ALL --security-opt no-new-privileges \
    -e HOME=/tmp -e PROJECT="$project" -e HIVE_REPOSITORY="$hive_repository" -e HIVE_COMMIT="$commit" -e LIMIT="$seconds" -w /tmp "$image" sleep "$seconds" \
    > /dev/null 2>> "$err" || { code=2; return; }
  exec_bounded "$deadline" "$name" "$out" "$err" /dev/null "$name" sh -c '
bounded() { timeout -k 10 "$LIMIT" "$@"; code=$?; [ "$code" != 124 ] && [ "$code" != 137 ] || exit 14; return "$code"; }
bounded git clone --quiet "https://github.com/$HIVE_REPOSITORY" /tmp/hive && git -C /tmp/hive checkout --quiet --detach "$HIVE_COMMIT" || exit 13
bounded git clone --quiet "https://github.com/$PROJECT" /tmp/repo || exit 13
mkdir /tmp/answers'
  if [ "$code" != 0 ]; then  # (the clones failed, or ran out of time: a failed tick, never a quiet one)
    tidy
    case "$code" in 4|124|137|14) code=4 ;; 13) code=3 ;; *) code=2 ;; esac
    return
  fi
  # The standing orders, as hive/controller.json says them on the published branch (hive.py orders): every order, its
  # default where the file does not name it; a file the controller does not take, or none, and nothing is done.
  exec_bounded "$deadline" "$name" "$TICK_WORK/orders.said" "$err" /dev/null "$name" sh -c \
    'timeout -k 10 "$LIMIT" python3 -I /tmp/hive/tools/hive/hive.py orders --project "$PROJECT" --repo /tmp/repo > /tmp/orders.txt; ended=$?; head -c 8192 /tmp/orders.txt; exit "$ended"'
  # (fixed words only: what hive.py orders says of the file names keys and values someone wrote; the doctor's line says the rest)
  [ "$code" = 0 ] || { tidy; grep -a -q -E '^CANNOT orders: ' "$TICK_WORK/orders.said" \
    && ORDERS_REFUSED="CANNOT orders: hive/controller.json on the published branch does not read as the controller's orders (the doctor's line controller says why)"; code=2; return; }
  orders_read || { tidy; code=2; return; }
  orders_untell
  if [ "$PAUSED" = yes ]; then tidy; code=0; return; fi
  # (what waits goes in parts where one check did not do so many: due names one that brings half as many at most. A check
  # out of its time says nothing of any part, and a tick would try the whole again for ever)
  [ "$PUBLISH" != yes ] || said="$(too_many)"
  [ -z "$said" ] || extra="$extra --too-many $said"
  asked=0 round=0 code_due=2
  while [ "$code" = 0 ]; do
    round=$((round + 1))
    rm -f "$answers.tar"
    tar -c -f "$answers.tar" -C "$answers" . 2>> "$err" || { code=2; break; }
    exec_bounded "$deadline" "$name" /dev/null "$err" "$answers.tar" "$name" sh -c 'rm -rf /tmp/answers && mkdir /tmp/answers && tar -x -f - -C /tmp/answers'
    [ "$code" = 0 ] || break
    exec_bounded "$deadline" "$name" "$out" "$err" /dev/null -e ARGS="$args $extra --account $login" -e MOST="$OUT_BYTES" "$name" sh -c \
      'timeout -k 10 "$LIMIT" python3 -I /tmp/hive/tools/hive/hive.py due --project "$PROJECT" --repo /tmp/repo --registry /tmp/hive --answers /tmp/answers $ARGS > /tmp/due.txt; ended=$?; head -c "$MOST" /tmp/due.txt; exit "$ended"'
    code_due="$code"
    case "$code_due" in 0|2|10|11) code=0 ;; *) break ;; esac
    [ "$round" -lt "$ASK_ROUNDS" ] || break
    grep -a -q '^ASK ' "$out" || break
    while read -r _ path; do
      path="${path%$'\r'}"
      askable "$project" "$path" || { echo "an ASK line names a question due does not ask: not asked" >> "$err"; continue; }
      [ "$asked" -lt "$ASK_MOST" ] || break
      file="$answers/$(sha256_of "$path")"
      [ -e "$file" ] && continue
      ask_github "$gh" "$path" "$file" "$deadline" || { code=4; break; }
      asked=$((asked + 1))
    done <<LIST
$(grep -a '^ASK ' "$out" | head -n 40)
LIST
  done
  tidy
  case "$code" in
    0) code="$code_due" ;;
    4|124|137|14) code=4 ;;
    13) code=3 ;;
    *) code=2 ;;
  esac
}

tidy() { docker rm -f "$name" > /dev/null 2>&1; TICK_CONTAINER=""; }

orders_read() {  # the orders the container printed, held to their shape (one line ORDERS, then ORDER key=value lines, each key
  # once and of the values hive.py takes), written for the session as .seen/orders; sets PAUSED and PUBLISH
  local said line key value keys=" "
  said="$TICK_WORK/orders.said"
  [[ "$(head -n 1 "$said")" =~ ^ORDERS\ published=[0-9a-f]{40}\ file=(yes|none)$ ]] || { ORDERS_REFUSED="CANNOT orders: the orders could not be read"; return 1; }
  [ "${BASH_REMATCH[1]}" = yes ] || { ORDERS_REFUSED="CANNOT orders: the project holds no hive/controller.json on its published branch (the bootstrap writes it, by a pull request the person merges)"; return 1; }
  while IFS= read -r line; do
    [[ "$line" =~ ^ORDER\ ([a-z_]{1,32})=([a-z0-9]{1,8})$ ]] || { ORDERS_REFUSED="CANNOT orders: the orders could not be read"; return 1; }
    key="${BASH_REMATCH[1]}" value="${BASH_REMATCH[2]}"
    case "$keys" in *" $key "*) ORDERS_REFUSED="CANNOT orders: the orders could not be read"; return 1 ;; esac
    keys="$keys$key "
    case "$key:$value" in  # (hive.py's own values, held here again: a value it never prints is no order)
      publish:yes|publish:no|revert:yes|revert:no|cut:yes|cut:no|records_cross:yes|records_cross:no|regressions:yes|regressions:no) ;;
      recut_released:ask|recut_released:yes|pin:ask|pin:yes|measure:ask|measure:no|report:daily|report:off|paused:no|paused:yes) ;;
      alarm_hours:*) [[ "$value" =~ ^[1-9][0-9]{0,2}$ ]] && [ "$value" -le 168 ] || { ORDERS_REFUSED="CANNOT orders: the orders could not be read"; return 1; } ;;
      *) ORDERS_REFUSED="CANNOT orders: the orders could not be read"; return 1 ;;
    esac
    case "$key" in paused) PAUSED="$value" ;; publish) PUBLISH="$value" ;; esac
  done <<LINES
$(tail -n +2 "$said")
LINES
  [ "$keys" = " publish revert cut recut_released records_cross regressions pin measure report paused alarm_hours " ] \
    || { ORDERS_REFUSED="CANNOT orders: the orders could not be read (not every order, in hive.py's order)"; return 1; }
  tail -n +2 "$said" | sed 's/^ORDER //' | put "$base.seen/orders"
}

# The items each order governs, as docs/controller.md's table reads them (TestTheControllerTick holds the two to each
# other): a key told under one value of the order is the person's to hear again under another.
ORDER_ITEMS="publish:accept,publish,sync revert:accept cut:cut,backlog,stuck recut_released:released records_cross:backlog,stuck,released regressions:backlog,stuck,released pin:pin measure:measure report:report"

orders_untell() {  # the orders read now (.seen/orders) against those the last tick read (.orders-last, the tick's own record):
  # for each order that changed, the told keys of the items it governs (ORDER_ITEMS) are taken out of due's arguments,
  # written at once to .args, so that this very due names them DUE again (an acceptance told under publish no wakes the
  # session, and the tick checks it, once publish is yes: no controller.sh retry needed). The record is written first: one
  # that cannot be written takes nothing out, and the journal says so, so that a fault never wakes the same items at every
  # tick (the #181 read). No record yet (the first tick at a hive that holds this): nothing taken out.
  local line key value pair items="" changed="" word pending=0 kept="" untold="" was=""
  [ ! -L "$notes.orders-last" ] || rm -f "$notes.orders-last"
  if [ -f "$notes.orders-last" ]; then
    while IFS= read -r line || [ -n "$line" ]; do
      [[ "$line" =~ ^([a-z_]{1,32})=([a-z0-9]{1,8})$ ]] || continue
      key="${BASH_REMATCH[1]}" value="${BASH_REMATCH[2]}"
      ! grep -q -x -F "$key=$value" "$base.seen/orders" || continue
      changed="$changed${changed:+,}$key"
      for pair in $ORDER_ITEMS; do
        [ "${pair%%:*}" != "$key" ] || items="$items ${pair#*:}"
      done
    done < <(head -n 32 "$notes.orders-last")
  fi
  items=" ${items//,/ } "
  if ! put "$notes.orders-last" < "$base.seen/orders"; then
    # (said once while it lasts, for the same change: .orders-unwritten keeps which change was said)
    [ ! -L "$notes.orders-unwritten" ] || rm -f "$notes.orders-unwritten"
    was=""; [ ! -f "$notes.orders-unwritten" ] || IFS= read -r was < "$notes.orders-unwritten"  # (a plain file alone: a pipe planted there blocks nothing)
    if [ -n "$changed" ] && [ "$was" != "$changed" ]; then
      [ -L "$notes.journal" ] || printf '%s tick orders changed (%s) but %s could not be written: nothing taken out (controller.sh retry wakes an item)\n' \
        "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$changed" "$notes.orders-last" >> "$notes.journal"
      printf '%s\n' "$changed" | put "$notes.orders-unwritten"
    fi
    return 0
  fi
  rm -f "$notes.orders-unwritten"
  if [ "$items" != "  " ]; then
    for word in $args; do  # (words of the shape .args was held to: no character a shell would expand)
      if [ "$word" = --told ]; then pending=1; continue; fi
      if [ "$pending" = 1 ]; then
        pending=0
        case "$items" in *" ${word%%:*} "*) untold="$untold${untold:+ }$word"; continue ;; esac
        kept="$kept${kept:+ }--told $word"; continue
      fi
      kept="$kept${kept:+ }$word"
    done
    if [ -n "$untold" ]; then
      args="$kept" TOLD_LINE="$kept"
      line="orders changed ($changed): told again to the session: $untold"
      # (due's NEXT writes them again after it, from these very arguments; a write that failed is said, and the keys still
      # go out of this very due's arguments)
      printf '%s\n' "$args" | put "$notes.args" || line="$line ($notes.args could not be written: due's NEXT writes it)"
      [ -L "$notes.journal" ] || printf '%s tick %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$line" >> "$notes.journal"
    fi
  fi
}

private_check() {  # private_check COMMIT PUBLISHED [KEY]: the private check (the very bytes the digest holds, $TICK_WORK/check) run
  # on COMMIT by this tick, its word read here, never by a session: « pass|fail|cannot <code> », kept in .checked/ by the
  # commit and the published tip it was held against (a cannot an hour alone), all of it forgotten when the digest
  # changes (another check, another config); sets CHECKED, and adds KEY (an acceptance's by default), and the commit's
  # acceptance and publication keys, which share the word, to UNTOLD when a word kept as cannot is no longer one
  local sha="$1" kept="$base.checked/$1-${2:0:12}" key="${3:-accept:${1:0:12}}" first ended said was="" listed run first_word=""
  CHECKED=""
  [ -d "$base.checked" ] && [ ! -L "$base.checked" ] && [ "$(head -n 1 "$base.checked/digest" 2>/dev/null)" = "$digest" ] \
    || { rm -rf "$base.checked" && mkdir "$base.checked" && printf '%s\n' "$digest" > "$base.checked/digest"; } || return 0
  # (a check its self-test has not proven, for these very bytes, says nothing: publish yes is the orders' default, so the
  # proof the person saw hold is the gate before any publication alone. Read before any word kept, so that no pass kept
  # from before stands for a check not proven now. The record is private-check.sh --self-test's own, .check-proven,
  # written by controller.sh install; a check changed since, or never proven, is « cannot not-proven », kept so that the
  # item is told once, and read again at every try (held_cannot), so that a self-test run meanwhile counts at the next
  # tick. A guard against error, as the record is a file of this machine.)
  local proven_ bytes_
  if command -v sha256sum > /dev/null 2>&1; then bytes_="$(sha256sum < "$TICK_WORK/check")"; else bytes_="$(shasum -a 256 < "$TICK_WORK/check")"; fi
  bytes_="${bytes_%% *}"
  proven_="$( { [ -f "$base.check-proven" ] && [ ! -L "$base.check-proven" ] && head -c 400 "$base.check-proven"; } 2>/dev/null | head -n 1)"
  if ! [[ "$bytes_" =~ ^[0-9a-f]{64}$ && "$proven_" =~ ^proven\ at=[0-9TZ:-]{20}\ check=$bytes_\ commit=[0-9a-f]{40}\ published=[0-9a-f]{40}\ wrong=[0-9a-f]{40}$ ]]; then
    CHECKED="cannot not-proven"
    printf '%s\n' "$CHECKED" | put "$kept"
    return 0
  fi
  if [ -f "$kept" ] && [ ! -L "$kept" ]; then
    said="$(head -n 1 "$kept")"
    # (a pass kept; a fail kept CHECK_FAIL_MINUTES, then run again, so that no revert rests on an old word; a cannot an
    # hour, but not-proven, which the check now proven runs past)
    if [[ "$said" =~ ^pass\ [a-z0-9-]{1,40}$ ]] \
       || { [[ "$said" =~ ^fail\ [a-z0-9-]{1,40}$ ]] && [ -z "$(find "$kept" -maxdepth 0 -mmin +"$CHECK_FAIL_MINUTES" 2>/dev/null)" ]; } \
       || { [[ "$said" =~ ^cannot\ [a-z0-9-]{1,40}$ ]] && [ "$said" != "cannot not-proven" ] && [ -z "$(find "$kept" -maxdepth 0 -mmin +60 2>/dev/null)" ]; }; then
      CHECKED="$said"; return 0
    fi
    was="$said"
  fi
  chmod u+x "$TICK_WORK/check" 2>/dev/null
  # (no credential of the controller's reaches it: it runs strangers' code through the person's own command)
  # (its word to a file the tick names, its third argument; what it prints goes nowhere: a child it leaves behind holds no
  # pipe the tick would wait on, and no project's text reaches the word; read bounded after)
  # (a FAIL is checked once more at once: a revert follows a fail, never a hiccup of Docker's; two FAILs in a row are one,
  # a FAIL then anything else is cannot docker-unsteady)
  for run in 1 2; do
    CHECKED=""
    rm -f "$TICK_WORK/check.word"
    (cd "$TICK_WORK" && bounded_run "$seconds" env -u GH_CONFIG_DIR -u GH_TOKEN -u GITHUB_TOKEN -u GH_ENTERPRISE_TOKEN -u GITHUB_ENTERPRISE_TOKEN \
       "$TICK_WORK/check" "$sha" "$2" "$TICK_WORK/check.word" < /dev/null > /dev/null 2>&1)
    ended=$?
    if [ "$ended" = 124 ]; then  # (past its time: its labelled containers go with it, whatever it left)
      listed="$(bounded_run 30 docker ps -a -q --filter "label=hive-check-of=${lower/\//__}" < /dev/null 2>/dev/null)"
      # shellcheck disable=SC2086
      [ -z "$listed" ] || bounded_run 60 docker rm -f $listed < /dev/null > /dev/null 2>&1
      # (and its labelled volumes, a unit's /out in memory, once no container holds them)
      listed="$(bounded_run 30 docker volume ls -q --filter "label=hive-check-of=${lower/\//__}" < /dev/null 2>/dev/null)"
      # shellcheck disable=SC2086
      [ -z "$listed" ] || bounded_run 60 docker volume rm -f $listed < /dev/null > /dev/null 2>&1
    fi
    first="$( { [ -f "$TICK_WORK/check.word" ] && [ ! -L "$TICK_WORK/check.word" ] && head -c 200 "$TICK_WORK/check.word"; } | head -n 1 | tr -d '\r')"
    case "$ended:$first" in
      0:PASS\ *) [[ "$first" =~ ^PASS\ ($CHECK_PASSES)$ ]] && CHECKED="pass ${BASH_REMATCH[1]}" ;;
      1:FAIL\ *) [[ "$first" =~ ^FAIL\ ($CHECK_FAILS)$ ]] && CHECKED="fail ${BASH_REMATCH[1]}" ;;
      2:CANNOT\ *) [[ "$first" =~ ^CANNOT\ ($CHECK_CANNOTS)$ ]] && CHECKED="cannot ${BASH_REMATCH[1]}" ;;
      124:*) CHECKED="cannot out-of-time" ;;
    esac
    [ -n "$CHECKED" ] || CHECKED="cannot unreadable"  # (an exit code and a word that do not agree, a reason off the list: never a pass)
    if [ "$run" = 1 ] && [[ "$CHECKED" =~ ^fail\  ]]; then first_word="$CHECKED"; continue; fi
    break
  done
  [ -z "$first_word" ] || [ "$CHECKED" = "$first_word" ] || CHECKED="cannot docker-unsteady"
  printf '%s\n' "$CHECKED" | put "$kept"
  # A word that was cannot, and is now pass or fail: the items the session told the person of wake it again, both the
  # commit's acceptance and its publication, which share this word: neither stays told on a word no longer cannot.
  # (the keys are taken out of the arguments the tick writes from due's NEXT line, below)
  if [[ "$was" =~ ^cannot\  && ! "$CHECKED" =~ ^cannot\  ]]; then
    for key in "$key" "accept:${sha:0:12}" "publish:${sha:0:12}"; do
      case " $UNTOLD " in *" $key "*) ;; *) UNTOLD="$UNTOLD${UNTOLD:+ }$key" ;; esac
    done
  fi
}

held_cannot() {  # held_cannot COMMIT PUBLISHED: 0 when the newest word kept for COMMIT (under this digest) is a cannot due for
  # another try: held against another published tip, or an hour old, or « not-proven » (a told item whose check could not
  # run is run again, though due names it HELD)
  local newest
  [ -d "$base.checked" ] && [ ! -L "$base.checked" ] && [ "$(head -n 1 "$base.checked/digest" 2>/dev/null)" = "$digest" ] || return 1
  # shellcheck disable=SC2012
  newest="$(ls -t "$base.checked/$1-"* 2>/dev/null | head -n 1)"
  [ -n "$newest" ] && [ -f "$newest" ] && [ ! -L "$newest" ] || return 1
  [[ "$(head -n 1 "$newest")" =~ ^cannot\ [a-z0-9-]{1,40}$ ]] || return 1
  [ "$(head -n 1 "$newest")" != "cannot not-proven" ] || return 0  # (read again at every tick: the gate alone, no run, until a self-test proves it)
  [ "$newest" != "$base.checked/$1-${2:0:12}" ] || [ -n "$(find "$newest" -maxdepth 0 -mmin +60 2>/dev/null)" ]
}

no_word() {  # no_word COMMIT: 0 where no word of the private check on COMMIT is kept under this digest, against any tip
  [ "$(head -n 1 "$base.checked/digest" 2>/dev/null)" = "$digest" ] || return 0
  ! ls "$base.checked/$1-"* > /dev/null 2>&1
}

slow_untold() {  # slow_untold COMMIT KEY: 0 where the newest word kept for COMMIT (under this digest) is « out-of-time » and the person was
  # told nothing of it for KEY: told of once by another word, the item is HELD, and would be tried each hour in silence
  local newest
  [ -d "$base.checked" ] && [ ! -L "$base.checked" ] && [ "$(head -n 1 "$base.checked/digest" 2>/dev/null)" = "$digest" ] || return 1
  # shellcheck disable=SC2012
  newest="$(ls -t "$base.checked/$1-"* 2>/dev/null | head -n 1)"
  [ -n "$newest" ] && [ -f "$newest" ] && [ ! -L "$newest" ] && [ "$(head -n 1 "$newest")" = "cannot out-of-time" ] || return 1
  [ ! -e "$base.checked/slow-${2//:/-}" ] && [ ! -L "$base.checked/slow-${2//:/-}" ]
}

too_many() {  # too_many: how many acceptances one private check did not do in this tick's time, the least seen in a week under this
  # digest (a longer time is another one), or nothing: a number, not a commit, so that the published tip may move
  local kept="$base.checked/too-many" many
  [ -d "$base.checked" ] && [ ! -L "$base.checked" ] && [ "$(head -n 1 "$base.checked/digest" 2>/dev/null)" = "$digest" ] || return 0
  [ -f "$kept" ] && [ ! -L "$kept" ] && [ -z "$(find "$kept" -maxdepth 0 -mmin +10080 2>/dev/null)" ] || return 0
  many="$(head -n 1 "$kept")"
  ! [[ "$many" =~ ^[1-9][0-9]{0,5}$ ]] || [ "$many" -lt 2 ] || printf '%s' "$many"
}

more_than_fits() {  # more_than_fits LINE: 0, and the number kept, where the check of the several acceptances LINE names did not end in its
  # time, and no more were known to be too many already (due could then name no smaller part: the person is told)
  local many
  [ "$CHECKED" = "cannot out-of-time" ] && [[ "$1" =~ ^[A-Z]+\ accept\  ]] || return 1
  # (brings= where it is not pending=: an open publication's are in the commit too, and the check took them)
  [[ "$1" =~ \ brings=([1-9][0-9]{0,5})(:|\ ) ]] || [[ "$1" =~ \ pending=([1-9][0-9]{0,5})(:|\ ) ]] || return 1
  PENDING="${BASH_REMATCH[1]}"
  many="$(too_many)"
  [ "$PENDING" -gt 1 ] && [ "$PENDING" -lt "${many:-1000000}" ] || return 1
  printf '%s\n' "$PENDING" | put "$base.checked/too-many"
}

is_released() {  # is_released COMMIT: the person read it and released it (controller.sh release: a plain file of its name, no link)
  [ -d "$base.released" ] && [ ! -L "$base.released" ] && [ -f "$base.released/$1" ] && [ ! -L "$base.released/$1" ]
}

check_item() {  # check_item LINE PUBLISHED: the private check of the commit of one line of due's, an acceptance (accept) or a
  # publication whose branch has no pull request (publish state=no-pr), its key the commit's own, or whose pull request is
  # ready (the published tip may have moved since its pass, and publish.sh merges on a pass against the tip alone); a DUE
  # line is checked (a pass kept is not run again), a HELD one only when held_cannot says so, where the digest changed and
  # forgot every word of it (a longer time, say), or a ready one with no word against this tip, and named DUE again, in .out,
  # when its word is no longer cannot, or is the first « out-of-time » the person is told of it (the session woken: code 10). Its NOTE check line, for a DUE line or one named DUE again. A commit the
  # person released has no check run, nor needs one in the config: its DUE line has a NOTE check line that says released.
  local line="$1" level key short sha said ready=0
  if [[ "$line" =~ ^(DUE|HELD)\ accept\ key=(accept:([0-9a-f]{12}))\ task=[^\ ]+\ commit=([0-9a-f]{40})\  ]] \
     || [[ "$line" =~ ^(DUE|HELD)\ publish\ key=(publish:([0-9a-f]{12}))\ commit=([0-9a-f]{40})\ state=no-pr(:|$) ]]; then
    level="${BASH_REMATCH[1]}" key="${BASH_REMATCH[2]}" short="${BASH_REMATCH[3]}" sha="${BASH_REMATCH[4]}"
  elif [[ "$line" =~ ^(DUE|HELD)\ publish\ key=(publish:[1-9][0-9]{0,9}:ready)\ pr=[0-9]+\ commit=([0-9a-f]{40})\ state=ready(:|$) ]]; then
    level="${BASH_REMATCH[1]}" key="${BASH_REMATCH[2]}" sha="${BASH_REMATCH[3]}" short="${BASH_REMATCH[3]:0:12}" ready=1
  else
    return 0
  fi
  [ "${sha:0:12}" = "$short" ] || return 0
  if is_released "$sha"; then
    [ "$level" = HELD ] || printf 'NOTE check commit=%s result=released reason=person: %s\n' "$sha" \
      "the person read that commit and released it (controller.sh release): publish.sh --sha takes it with no check and no reviewer" >> "$TICK_WORK/out"
    return 0
  fi
  [ -f "$TICK_WORK/check" ] || return 0
  if [ "$level" = HELD ]; then
    { [ "$ready" = 1 ] && [ ! -e "$base.checked/$sha-${2:0:12}" ]; } || no_word "$sha" || held_cannot "$sha" "$2" || slow_untold "$sha" "$key" || return 0
    private_check "$sha" "$2" "$key"
    ! more_than_fits "$line" || return 0  # (the next tick's due names another, which nobody was told of)
    case "$CHECKED" in
      "") return 0 ;;
      # (out of its time, which nobody was told of: once, and not at all where that cannot be kept, or each tick would)
      "cannot out-of-time") slow_untold "$sha" "$key" && printf 'told\n' | put "$base.checked/slow-${key//:/-}" || return 0 ;;
      cannot\ *) return 0 ;;
    esac
    case " $UNTOLD " in *" $key "*) ;; *) UNTOLD="$UNTOLD${UNTOLD:+ }$key" ;; esac
    while IFS= read -r said || [ -n "$said" ]; do
      if [ "$said" = "$line" ]; then printf 'DUE%s\n' "${said#HELD}"; line=""; else printf '%s\n' "$said"; fi
    done < "$TICK_WORK/out" > "$TICK_WORK/out.woken" && mv -f "$TICK_WORK/out.woken" "$TICK_WORK/out"
    code=10
  else
    private_check "$sha" "$2" "$key"
  fi
  # (a fail outlives the digest, whose change forgets the words in .checked: kept by its commit in .check-failed until a pass
  # of that very commit takes it out. publish.sh reads it where a release, and no pass, stands for the commits it brings)
  if [ ! -L "$base.check-failed" ]; then
    case "$CHECKED" in
      fail\ *) mkdir -p "$base.check-failed" && printf '%s\n' "$CHECKED" | put "$base.check-failed/$sha" ;;
      pass\ *) rm -f "$base.check-failed/$sha" ;;
    esac
  fi
  # (several acceptances at once, more than the check could do in its time: nobody has anything to do, the next tick takes
  # the older half of them; the session is woken for what else is due alone. Not where as many were known to be too
  # many already: due could name no smaller part, and the person is told)
  if [ "$level" = DUE ] && more_than_fits "$line"; then
    while IFS= read -r said || [ -n "$said" ]; do
      if [ "$said" = "$line" ]; then
        printf 'WAIT accept commit=%s pending=%s reason=out-of-time: %s\n' "$sha" "$PENDING" \
          "the private check of these together did not end in $seconds seconds (tick_timeout): the next tick takes the older half of them, then the others"
        line=""
      else printf '%s\n' "$said"; fi
    done < "$TICK_WORK/out" > "$TICK_WORK/out.parted" && mv -f "$TICK_WORK/out.parted" "$TICK_WORK/out"
    # (due's own codes for what is left: an item, a thing it could not read, or a wait)
    if grep -a -q '^DUE ' "$TICK_WORK/out"; then code=10
    elif grep -a -q '^CANNOT ' "$TICK_WORK/out"; then code=2
    else code=11; fi
    return 0
  fi
  # (the self-test: on the oldest that waits where others do, one acceptance against the published tip, minutes and not hours)
  local proof="$sha"
  [[ ! "$line" =~ \ oldest=([0-9a-f]{40})(:|\ ) ]] || proof="${BASH_REMATCH[1]}"
  # (not proven: the check was not run, and what the person types to prove it, written whole, for the session to give them
  # as it is: install's own self-test, or a check copied from a skeleton older than the self-test copied again first)
  local hint="the private check of that commit, run by the tick"
  [ "$CHECKED" != "cannot not-proven" ] || hint="the private check was not run: its self-test has not proven these very bytes on this machine (a controller installed before the proof, or a check changed since). Nothing is published alone until the person runs, in their own terminal: bash ~/.hive/controller/hive/tools/hive/controller.sh install $project --self-test $proof $2 (a commit the check passes; its self-test writes the proof). A check that has no --self-test, copied from an older skeleton, is first copied again from tools/hive/private-check.sh and filled in"
  # (that older check: the command above ends in an error on it, and was told again each hour for two days, 31 December 2026)
  [ "$CHECKED" != "cannot not-proven" ] || grep -a -q -e '--self-test' "$TICK_WORK/check" 2>/dev/null \
    || hint="the private check was not run, and nothing can prove it: it does not name --self-test (older than the hive's skeleton, or written by hand). Nothing is published alone until it has one, as tools/hive/private-check.sh has, in another file (an AI assistant can write it, docs/controller.md, \"The private check, run by the tick\"), and the person gives and proves that file, in their own terminal: bash ~/.hive/controller/hive/tools/hive/controller.sh install $project --private-check <the new file> --self-test $proof $2"
  [ "$CHECKED" != "cannot out-of-time" ] || hint="the private check did not end in this tick's $seconds seconds (tick_timeout) and was killed; it takes the units these acceptances change one after another, so a next tick would most likely end the same. The person, in their own terminal, gives it longer: bash ~/.hive/controller/hive/tools/hive/controller.sh install $project tick_timeout=<seconds, 3600 at most>, which puts its new digest in cron's entry or in Git Bash's scheduled task too (another schedule, the AI's own, launchd, a Windows task that wakes WSL: set in place of install, and the digest it prints put there); where that is not enough, a check_unit of fewer container calls (docs/controller.md, \"The private check, run by the tick\")"
  [ "$CHECKED" != "cannot out-of-time" ] || printf 'told\n' | put "$base.checked/slow-${key//:/-}"
  [ -z "$CHECKED" ] || printf 'NOTE check commit=%s result=%s reason=%s: %s\n' "$sha" "${CHECKED%% *}" "${CHECKED#* }" "$hint" >> "$TICK_WORK/out"
}

digest_of() {  # digest_of FOLDER: the SHA-256 of the config and the check as FOLDER holds their copies, each framed by its name
  # and its length (or « absent »): no two sets of files give the same framing
  local part file
  {
    printf 'hive-controller-digest 2\n'
    for part in conf check; do
      file="$1/$part"
      if [ -f "$file" ]; then printf '%s %s\n' "$part" "$(wc -c < "$file" | tr -d ' ')"; cat "$file"; printf '\n'
      else printf '%s absent\n' "$part"; fi
    done
  } > "$1/framed"
  if command -v sha256sum > /dev/null 2>&1; then sha256sum < "$1/framed"; else shasum -a 256 < "$1/framed"; fi | cut -c1-64
}

take_copy() {  # take_copy FILE COPY MOST: a plain file (no link), MOST bytes at most, copied once: all that is read of it from then on
  [ -e "$1" ] || [ -L "$1" ] || return 0
  [ -f "$1" ] && [ ! -L "$1" ] || return 1
  bounded_run 30 sh -c 'head -c "$1" < "$2" > "$3"' take_copy $(($3 + 1)) "$1" "$2" < /dev/null || return 1  # (a pipe planted there blocks nothing)
  [ "$(wc -c < "$2" | tr -d ' ')" -le "$3" ]
}

# A busy mark (main, "One tick of this project at a time") holds its tick's process id, its owner, on its first line, and
# on its second where that id means something: this machine's name (uname -n) and the bash that ran the tick (an id of
# another machine's, or of another bash's processes, says nothing here). Its tick touches it each minute while it runs.
# take_busy MARK PAUSE: a mark of this tick's machine and bash, untouched for BUSY_STILL_MINUTES, whose process this
# machine says is gone ("No such process": a tick killed with its console, its trap never run), is taken over (0). Two
# signs, since a process of another Windows session or an elevated one may not be seen at all; and both read again
# after PAUSE seconds (a round and a half of the toucher's), since on a machine that wakes from sleep every mark looks
# untouched until its toucher's next round. The take-over is made under a lock named for that owner (MARK-taking-<id>, a
# mkdir), so that of two ticks that saw the same dead owner one alone takes it, and one that comes later reads the new
# owner under the lock and leaves the mark. A lock older than two minutes is a take-over killed half-way (one takes
# milliseconds): moved aside, which one tick alone can do, then the take-over goes on, its own lock made after PAUSE.
# A link is never followed: a mark, an owner file or a lock that is one is not taken. Any other mark is not taken (1).
take_busy() {
  local mark="$1" pause="$2" owner lock
  [ -d "$mark" ] && [ ! -L "$mark" ] && [ -f "$mark/owner" ] && [ ! -L "$mark/owner" ] || return 1
  owner="$(head -n 1 "$mark/owner" 2>/dev/null | head -c 20 | tr -cd '0-9')"
  [ -n "$owner" ] && [ "$(sed -n 2p "$mark/owner" 2>/dev/null)" = "where=$(uname -n 2>/dev/null) $BASH" ] || return 1
  [ -n "$(find "$mark" -maxdepth 0 -mmin +"$BUSY_STILL_MINUTES" 2>/dev/null)" ] || return 1
  [[ "$(LC_ALL=C kill -0 "$owner" 2>&1)" == *"No such process"* ]] || return 1
  lock="$mark-taking-$owner"
  if [ -e "$lock" ] || [ -L "$lock" ]; then
    [ -d "$lock" ] && [ ! -L "$lock" ] && [ -n "$(find "$lock" -maxdepth 0 -mmin +2 2>/dev/null)" ] || return 1
    mv "$lock" "$lock.gone.$$" 2>/dev/null || return 1
    rm -rf "$lock.gone.$$"
  fi
  sleep "$pause"
  [ -n "$(find "$mark" -maxdepth 0 -mmin +"$BUSY_STILL_MINUTES" 2>/dev/null)" ] || return 1
  [[ "$(LC_ALL=C kill -0 "$owner" 2>&1)" == *"No such process"* ]] || return 1
  mkdir "$lock" 2>/dev/null || return 1
  if [ ! -L "$mark" ] && [ ! -L "$mark/owner" ] && [ "$(head -n 1 "$mark/owner" 2>/dev/null | head -c 20 | tr -cd '0-9')" = "$owner" ] \
      && rm -rf "$mark" && mkdir "$mark" 2>/dev/null; then
    rmdir "$lock" 2>/dev/null
    return 0
  fi
  rmdir "$lock" 2>/dev/null
  return 1
}

main() {
  local variable project="" given="" print=0 dir lower base conf_file digest key value line seen_keys code every word was failed_list kept_failed
  local account gh gh_config_dir="" git_home="" cpus memory max_containers pace mode session=ai ai_kind=claude seconds private_check=""
  local machine_id daily_hour=6 login hive commit image name args notes advised pins main_tip daily=0 today stamp tried
  local next megabytes count listed published held cut_pull level cut_pr cut_sha cut_state endpoint self_blob tool_blob have record origin dockerfile first first_day confirmed tests_hive
  local hive_repository
  TICK_START="$(date +%s)"
  umask 077  # (what the tick writes, the copies of the config and the check among them, is the person's alone)
  while [ $# -gt 0 ]; do
    case "$1" in
      --digest) [ $# -ge 2 ] || { echo "--digest needs the digest the schedule entry carries: stop" >&2; return 2; }; given="$2"; shift 2 ;;
      --print-digest) print=1 QUIET=1; shift ;;
      -*) echo "an option the controller's tick does not read (--digest, --print-digest): stop" >&2; return 2 ;;
      *) [ -z "$project" ] || { echo "one project a tick: stop" >&2; return 2; }; project="$1"; shift ;;
    esac
  done
  [[ "$project" =~ ^[A-Za-z0-9]([A-Za-z0-9-]{0,37}[A-Za-z0-9])?/[A-Za-z0-9._-]{1,100}$ && ! "$project" =~ \.[Gg][Ii][Tt]$ && ! "$project" =~ /\.+$ ]] \
    || { echo "give the project as owner/name: stop" >&2; return 2; }
  [ "$print" = 1 ] || [[ "$given" =~ ^[0-9a-f]{64}$ ]] || { echo "--digest: the 64 hexadecimal digits the schedule entry carries: stop" >&2; return 2; }
  lower="$(printf '%s' "$project" | tr '[:upper:]' '[:lower:]')"
  [ -n "${HOME:-}" ] && [ -d "$HOME" ] || { echo "HOME is not a folder: stop" >&2; return 2; }
  dir="$HOME/.hive/controller"
  for variable in "$HOME/.hive" "$dir"; do
    [ ! -L "$variable" ] || { echo "$variable is a link: the controller's files are in folders of this machine's own: stop" >&2; return 2; }
  done
  [ -d "$dir" ] || { echo "no $dir: the bootstrap writes the controller's files there (docs/controller.md): stop" >&2; return 2; }
  base="$dir/${lower/\//__}" notes="$dir/${lower/\//__}"
  conf_file="$base.conf"
  # (the hive's tests' alone, never a schedule entry's: HIVE_CONTROLLER_ORIGIN, the hive fetched from a repository that is a
  # folder of this machine, by its whole path, and with it HIVE_TICK_TOUCH_SECONDS. An address, or anything else, is never
  # taken: the hive is fetched from GitHub)
  tests_hive=""
  if [[ "${HIVE_CONTROLLER_ORIGIN:-}" == /* ]] && [ -d "$HIVE_CONTROLLER_ORIGIN" ] && [ ! -L "$HIVE_CONTROLLER_ORIGIN" ]; then
    tests_hive="$HIVE_CONTROLLER_ORIGIN"
  fi
  # The hive this tick takes: the one its own clone names, beside this script (tools/hive/address), fetched from its
  # address alone; the advised commit names the same, or nothing is done (below).
  hive_repository="$(hive_address "$(case "${BASH_SOURCE[0]}" in (*/*) printf '%s' "${BASH_SOURCE[0]%/*}" ;; (*) printf . ;; esac)/address")" \
    || { refuse "hive" "no address of the hive beside this script (tools/hive/address, one line owner/name): remove the clone, take the hive again"; return 2; }
  trap cleanup EXIT
  trap 'cleanup; exit 4' TERM INT
  # The names the tick reads are its own: a link planted at one is removed, and read as nothing (never followed).
  for variable in "$notes.args" "$notes.daily" "$notes.daily-tried" "$notes.daily-first" "$notes.fails" "$notes.told-new" "$notes.failed"; do [ ! -L "$variable" ] || rm -f "$variable"; done
  TOLD_LINE="$(head -n 1 "$notes.args" 2>/dev/null)"
  # One tick of this project at a time (a tick longer than the pace, a scheduler that starts another): a later one waits.
  # (a mark of this machine and bash whose owner is gone, untouched for BUSY_STILL_MINUTES, a tick killed with its console,
  # is taken over: take_busy. Any other waits: a tick touches its mark each minute and lasts two hours at most, and a mark
  # older than BUSY_MINUTES is a tick that died holding it, not taken, which the person removes once they see no tick runs)
  if [ "$print" = 0 ]; then
    # (the toucher's round: a minute; HIVE_TICK_TOUCH_SECONDS is the hive's tests' alone, taken only with their hive: origin)
    every=60
    [ -z "$tests_hive" ] || ! [[ "${HIVE_TICK_TOUCH_SECONDS:-}" =~ ^[1-9][0-9]?$ ]] || [ "$HIVE_TICK_TOUCH_SECONDS" -gt 60 ] || every="$HIVE_TICK_TOUCH_SECONDS"
    for variable in "$base.busy-taking" "$base".busy-taking-[0-9]*; do  # (take-overs stopped by a kill, a day old)
      [ -d "$variable" ] && [ ! -L "$variable" ] && [ -n "$(find "$variable" -maxdepth 0 -mmin +1440 2>/dev/null)" ] && rm -rf "$variable"
    done
    if ! mkdir "$base.busy" 2>/dev/null && ! take_busy "$base.busy" "$(( every * 3 / 2 ))"; then
      # (its age from its owner file, written once when its tick began, which no touch moves: a tick held past its time,
      # its mark touched, still comes to CANNOT busy)
      variable="$base.busy"
      [ ! -f "$base.busy/owner" ] || [ -L "$base.busy/owner" ] || variable="$base.busy/owner"
      if [ -n "$(find "$variable" -maxdepth 0 -mmin +"$BUSY_MINUTES" 2>/dev/null)" ]; then
        refuse "busy" "$base.busy is older than a tick lasts ($BUSY_MINUTES minutes): a tick died holding it; once no tick of this project runs, remove it"
        return 2
      fi
      echo "WAIT busy: another tick of this project goes ($base.busy)"
      beat 11 busy
      return 11
    fi
    printf '%s\nwhere=%s %s\n' "$$" "$(uname -n 2>/dev/null)" "$BASH" > "$base.busy/owner"; TICK_BUSY="$base.busy"
    # (its mark touched each minute while this tick lives and owns it, BUSY_MINUTES at most: a second sign of life, read
    # by take_busy. touch -c: never a file made where the mark was just removed. Its pause a child it waits for, so that
    # stopped, it leaves none behind: killed, then waited for, or it outlives the tick by a moment; known by $!, which bash
    # sets as it starts one: a variable set on the next command misses a stop that comes between the two)
    ( before="$!" rounds=0
      trap '[ "$!" = "$before" ] || { kill "$!"; wait "$!"; } 2> /dev/null; exit 0' TERM
      exec < /dev/null > /dev/null 2>&1
      while [ "$rounds" -lt "$((BUSY_MINUTES * 60 / every))" ] && kill -0 "$$" 2> /dev/null && [ ! -L "$base.busy" ] && [ ! -L "$base.busy/owner" ] \
          && [ "$(head -n 1 "$base.busy/owner" 2> /dev/null)" = "$$" ]; do
        touch -c "$base.busy"; rounds=$((rounds + 1))
        sleep "$every" &
        wait "$!"
      done ) &
    TICK_TOUCHER=$!
    for variable in "$dir"/.tick.*; do  # (folders of ticks stopped by a kill a trap could not see, a day old)
      [ -d "$variable" ] && [ -n "$(find "$variable" -maxdepth 0 -mmin +1440 2>/dev/null)" ] && rm -rf "$variable"
    done
  fi
  TICK_WORK="$(mktemp -d "$dir/.tick.XXXXXX")" || { TICK_WORK=""; refuse "conf" "no room in $dir"; return 2; }
  mkdir "$TICK_WORK/no-hooks" && : > "$TICK_WORK/no-config" || { refuse "conf" "no room in $dir"; return 2; }
  # The very bytes bash read of this script, as git names them: held below to the advised commit's own.
  self_blob="$(GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL="$TICK_WORK/no-config" git hash-object --no-filters -- "${BASH_SOURCE[0]}" 2>/dev/null)"
  # 1. The two files, each read once: the digest is of these copies, and the copies alone are read from now on.
  take_copy "$conf_file" "$TICK_WORK/conf" "$CONF_BYTES" && [ -f "$TICK_WORK/conf" ] || { refuse "conf" "the config $conf_file is missing, not a plain file, or too long"; return 2; }
  private_check="$(grep -a -m 1 '^private_check=' "$TICK_WORK/conf" | cut -d= -f2-)"; private_check="${private_check%$'\r'}"
  if [ -n "$private_check" ]; then
    case "$private_check" in /*|[A-Za-z]:/*) ;; *) refuse "conf" "private_check: a whole path"; return 2 ;; esac
    take_copy "$private_check" "$TICK_WORK/check" "$CHECK_BYTES" && [ -f "$TICK_WORK/check" ] || { refuse "check" "the private check the config names is missing, not a plain file, or too long"; return 2; }
    # (the bytes the person read and said yes to, when controller.sh set named it: never other bytes)
    # (the bytes the person read and said yes to, kept by controller.sh set: none kept, or other bytes, is no check run.
    # A guard against error and changes made unseen, not against a program that writes both the check and its record)
    [ -f "$base.check-confirmed" ] && [ ! -L "$base.check-confirmed" ] \
      || { refuse "check" "no record of the person's yes to this private check: controller.sh set private_check=$private_check shows it, for their yes"; return 2; }
    confirmed=""; IFS= read -r confirmed < "$base.check-confirmed"
    if [ "$( { if command -v sha256sum > /dev/null 2>&1; then sha256sum; else shasum -a 256; fi; } < "$TICK_WORK/check" | cut -c1-64)" != "$confirmed" ]; then
      refuse "check" "the private check changed since the person read it and said yes (controller.sh set private_check=… shows it again)"; return 2
    fi
  fi
  digest="$(digest_of "$TICK_WORK")"
  [[ "$digest" =~ ^[0-9a-f]{64}$ ]] || { refuse "conf" "the digest could not be made"; return 2; }
  [ "$print" = 1 ] || [ "$digest" = "$given" ] || { refuse "conf" "the config or the private check are not those the schedule entry names (their digest changed): the person changes them with tools/hive/controller.sh set, then installs the new entry"; return 2; }
  # (the private check's words kept under another digest, another config or another check, are no words of this one: they
  # are forgotten here, before a session this tick wakes runs publish.sh, which reads them; private_check keeps them anew)
  if [ "$print" = 0 ] && { [ -e "$base.checked" ] || [ -L "$base.checked" ]; } && [ "$(head -n 1 "$base.checked/digest" 2>/dev/null)" != "$digest" ]; then
    rm -rf "$base.checked"
  fi
  # No variable of the caller's that would send gh or Docker elsewhere or trace them (gh's config folder: the config's alone).
  # (gh's tokens too: the account gh answers as is the one its config folder holds, the config's gh_config_dir, never a
  # token of the caller's environment; Docker's settings are this person's own, ~/.docker, its context checked below)
  for variable in $(builtin compgen -e); do case "$variable" in GIT_*) builtin unset "$variable" ;; esac; done
  builtin unset GH_HOST GH_REPO GH_TOKEN GITHUB_TOKEN GH_ENTERPRISE_TOKEN GITHUB_ENTERPRISE_TOKEN GH_DEBUG DEBUG GH_FORCE_TTY GH_PAGER PAGER \
    CLICOLOR_FORCE GH_CONFIG_DIR DOCKER_CONFIG SSL_CERT_FILE SSL_CERT_DIR SSLKEYLOGFILE OPENSSL_CONF CURL_CA_BUNDLE REQUESTS_CA_BUNDLE
  export LC_ALL=C GIT_TERMINAL_PROMPT=0 GCM_INTERACTIVE=never
  # (Git Bash: the docker Docker Desktop puts on PATH is a script that starts five programs more before the docker.exe beside it)
  case "${OSTYPE:-}" in msys* | cygwin*) ! builtin hash docker docker.exe 2> /dev/null || [ "${BASH_CMDS[docker]}.exe" != "${BASH_CMDS[docker.exe]}" ] || builtin hash -p "${BASH_CMDS[docker.exe]}" docker ;; esac
  # The config: key=value lines, each key once and of its own pattern; unknown keys refused.
  seen_keys=" "
  while IFS= read -r line || [ -n "$line" ]; do
    line="${line%$'\r'}"
    case "$line" in ""|"#"*) continue ;; esac
    [[ "$line" =~ ^([a-z_]{1,32})=(.*)$ ]] || { refuse "conf" "a line of the config is not key=value"; return 2; }
    key="${BASH_REMATCH[1]}" value="${BASH_REMATCH[2]}"
    case "$seen_keys" in *" $key "*) refuse "conf" "the config says $key twice"; return 2 ;; esac
    seen_keys="$seen_keys$key "
    case "$key" in
      project) [ "$(printf '%s' "$value" | tr '[:upper:]' '[:lower:]')" = "$lower" ] || { refuse "conf" "project: not the project this tick is for"; return 2; } ;;
      account) [[ "$value" =~ ^[A-Za-z0-9]([A-Za-z0-9-]{0,37}[A-Za-z0-9])?$ ]] || { refuse "conf" "account: a GitHub login"; return 2; }; account="$value" ;;
      gh) [[ "$value" =~ ^(/|[A-Za-z]:/)[^\"\'\`\$\;\&\|\<\>]+$ ]] && [ "${#value}" -le 400 ] && [ -f "$value" ] && [ -x "$value" ] || { refuse "conf" "gh: the whole path of gh on this machine"; return 2; }; gh="$value" ;;
      gh_config_dir) [[ "$value" =~ ^(/|[A-Za-z]:/)[^\"\'\`\$\;\&\|\<\>]+$ ]] && [ "${#value}" -le 400 ] && [ -d "$value" ] && [ ! -L "$value" ] || { refuse "conf" "gh_config_dir: a folder of this machine, by its whole path"; return 2; }; gh_config_dir="$value" ;;
      git_home) [[ "$value" =~ ^(/|[A-Za-z]:/)[^\"\'\`\$\;\&\|\<\>]+$ ]] && [ "${#value}" -le 400 ] && [ -d "$value" ] && [ ! -L "$value" ] || { refuse "conf" "git_home: a folder of this machine, by its whole path"; return 2; }; git_home="$value" ;;
      docker_cpus) [[ "$value" =~ ^[0-9]{1,3}(\.[0-9]{1,2})?$ && ! "$value" =~ ^0*(\.0*)?$ ]] || { refuse "conf" "docker_cpus: a number of CPUs above 0"; return 2; }; cpus="$value" ;;
      docker_memory) [[ "$value" =~ ^[0-9]{1,6}[kmg]$ ]] || { refuse "conf" "docker_memory: a size, such as 2g"; return 2; }; memory="$value" ;;
      docker_max_containers) [[ "$value" =~ ^[1-9][0-9]{0,2}$ ]] || { refuse "conf" "docker_max_containers: a whole number above 0"; return 2; }; max_containers="$value" ;;
      pace_minutes) [[ "$value" =~ ^[0-9]{1,4}$ ]] && [ "$value" -ge 5 ] && [ "$value" -le 1440 ] || { refuse "conf" "pace_minutes: 5 to 1440"; return 2; }; pace="$value" ;;
      mode) case "$value" in os-scheduler|ai-scheduler) mode="$value" ;; *) refuse "conf" "mode: os-scheduler or ai-scheduler"; return 2 ;; esac ;;
      session) case "$value" in ai|code) session="$value" ;; *) refuse "conf" "session: ai or code"; return 2 ;; esac ;;  # (controller-run.sh reads it)
      ai_kind)
        case "$value" in claude|codex) ai_kind="$value" ;; *) refuse "conf" "ai_kind: claude or codex"; return 2 ;; esac
        [ "$ai_kind" != codex ] || [ "$CODEX_OFFERED" = yes ] || { refuse "conf" "ai_kind: codex is not offered yet (docs/controller.md, \"The roles under Codex\")"; return 2; } ;;
      model_routine|model_cutter|model_reviewer) [[ "$value" =~ ^[A-Za-z0-9][A-Za-z0-9._:-]{0,63}$ ]] || { refuse "conf" "$key: a model's name"; return 2; } ;;
      ai) [[ "$value" =~ ^((/|[A-Za-z]:/)[^\"\'\`\$;\&\|\<\>]+|[A-Za-z0-9._-]{1,64})$ ]] && [ "${#value}" -le 400 ] || { refuse "conf" "ai: the headless AI's command, a name on the PATH or a whole path"; return 2; } ;;
      hive_clone) refuse "conf" "hive_clone: no longer read: the hive's clone is ~/.hive/controller/hive, the one the session's rules and prompt name (take the line out of the config, then controller.sh digest)"; return 2 ;;
      tick_timeout) [[ "$value" =~ ^[1-9][0-9]{1,3}$ ]] && [ "$value" -le 3600 ] || { refuse "conf" "tick_timeout: a whole number of seconds, 10 to 3600"; return 2; }; seconds="$value" ;;
      private_check) ;;  # (read above, its file in the digest)
      machine_id) [[ "$value" =~ ^[0-9a-f]{32}$ ]] || { refuse "conf" "machine_id: 32 hexadecimal digits, drawn once"; return 2; }; machine_id="$value" ;;
      daily_hour) [[ "$value" =~ ^([01]?[0-9]|2[0-3])$ ]] || { refuse "conf" "daily_hour: an hour, 0 to 23"; return 2; }; daily_hour="$((10#$value))" ;;
      *) refuse "conf" "the config holds a key the tick does not read ($key)"; return 2 ;;
    esac
  done < "$TICK_WORK/conf"
  for key in project account gh docker_cpus docker_memory docker_max_containers pace_minutes mode tick_timeout machine_id; do
    case "$seen_keys" in *" $key "*) ;; *) refuse "conf" "the config lacks $key"; return 2 ;; esac
  done
  [ "$ai_kind:$session" != codex:ai ] || { refuse "conf" "ai_kind: codex runs the roles alone, never the session: it needs session=code"; return 2; }
  case "$ai_kind:$seen_keys" in codex:*" ai "*|claude:*) ;; *) refuse "conf" "ai_kind: codex needs ai, Codex's command (unless given, the ai is claude)"; return 2 ;; esac
  [ "$mode:$session" != ai-scheduler:code ] || { refuse "conf" "session: code needs mode=os-scheduler (under ai-scheduler the AI's own scheduler starts the session)"; return 2; }
  case "$memory" in *k) megabytes=$(( 10#${memory%k} / 1024 )) ;; *m) megabytes=$(( 10#${memory%m} )) ;; *g) megabytes=$(( 10#${memory%g} * 1024 )) ;; esac
  [ "$megabytes" -ge 1500 ] || { refuse "conf" "docker_memory: 1500m at least"; return 2; }
  if [ "$print" = 1 ]; then  # (printed for a config that holds, alone, and to a person at a terminal: controller.sh asks their yes)
    { : < /dev/tty; } 2>/dev/null || { echo "CANNOT tty: the digest is printed at the person's own terminal alone (controller.sh digest)"; return 2; }
    printf 'digest %s\n' "$digest"; return 0
  fi
  TICK_DEADLINE=$(( TICK_START + 2 * seconds ))  # (the whole tick's: the image's build and due's run, each bounded by tick_timeout)
  [ -z "${DOCKER_CONTEXT:-}" ] || { refuse "docker" "DOCKER_CONTEXT is set: the controller talks to this machine's own Docker"; return 2; }
  case "${DOCKER_HOST:-}" in ""|unix://*|npipe://*) ;; *) refuse "docker" "DOCKER_HOST names a daemon that is not this machine's own"; return 2 ;; esac
  hive="$dir/hive"  # (the one the session's rules, its prompt, role.sh and controller.sh name: no other)
  # What the controller's session reads: the copies the digest holds, never the files themselves, each put by a rename. The
  # orders the last tick read stay there until this one reads them (orders_read): a tick that fails before leaves
  # controller.sh show their lines.
  { { [ -d "$base.seen" ] && [ ! -L "$base.seen" ]; } || { rm -rf "$base.seen" && mkdir "$base.seen"; }; } \
    && put "$base.seen/conf" < "$TICK_WORK/conf" \
    && if [ -f "$TICK_WORK/check" ]; then put "$base.seen/check" < "$TICK_WORK/check"; else rm -f "$base.seen/check"; fi \
    || { refuse "conf" "$base.seen could not be written"; return 2; }

  # 2. This machine: gh answers as the account, Docker answers and has room.
  [ -z "$gh_config_dir" ] || export GH_CONFIG_DIR="$gh_config_dir"
  login="$(bounded_run 60 "$gh" api --method GET user --jq .login < /dev/null 2>/dev/null)"
  [ "$(printf '%s' "$login" | tr '[:upper:]' '[:lower:]')" = "$(printf '%s' "$account" | tr '[:upper:]' '[:lower:]')" ] \
    || { refuse "account" "gh does not answer as the config's account (gh auth status; the config's gh_config_dir)"; return 2; }
  command -v docker > /dev/null 2>&1 || { refuse "docker" "docker is not on this PATH"; return 2; }
  endpoint="$(bounded_run 30 docker context inspect --format '{{.Endpoints.docker.Host}}' < /dev/null 2>/dev/null)"
  case "$endpoint" in unix://*|npipe://*) ;; *) refuse "docker" "Docker's current context names no daemon of this machine's own (docker context use default)"; return 2 ;; esac
  bounded_run 30 docker version --format '{{.Server.Version}}' < /dev/null > /dev/null 2>&1 || { refuse "docker" "Docker does not answer (the person starts it)"; return 2; }
  listed="$(bounded_run 30 docker ps -q < /dev/null 2>/dev/null)" || { refuse "docker" "Docker does not list its containers"; return 2; }
  count="$(printf '%s\n' "$listed" | grep -c . || true)"
  if [ "$count" -ge "$max_containers" ]; then
    printf 'WAIT docker running=%s most=%s: the machine runs as many containers as the config allows: the next tick goes on\n' "$count" "$max_containers" | put "$notes.out"
    beat 11 docker; return 11
  fi
  # 3. The hive at the commit it advises, in the controller's own clone (one it made: never a clone of someone's work), one
  # tick at a time, taken from the hive's own address whatever the clone's settings say.
  [ ! -L "$hive" ] || { refuse "hive" "the hive's clone is a link"; return 2; }
  TICK_LOCK="$dir/hive.lock" TICK_TOKEN="$$-$RANDOM$RANDOM-$(date +%s)"
  take_lock "$TICK_LOCK" "$TICK_TOKEN" "$(upto $(( (STALE_MINUTES + 1) * 60 )))" || { TICK_TOKEN=""; refuse "lock" "another tick held $TICK_LOCK too long"; return 2; }
  # (the hive's own address; the hive's tests' own repository alone stands for it: tests_hive, above)
  origin="${tests_hive:-https://github.com/$hive_repository}"
  if [ ! -d "$hive/.git" ]; then
    [ ! -e "$hive" ] || { refuse "hive" "$hive is there and is no clone of the controller's: move it aside"; return 2; }
    bounded_run "$seconds" env GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL="$TICK_WORK/no-config" git -c core.hooksPath="$TICK_WORK/no-hooks" \
      clone --quiet --no-checkout "$origin" "$hive" < /dev/null > /dev/null 2>&1 \
      && : > "$hive/.git/hive-controller-clone" || { refuse "hive" "the hive could not be cloned"; return 2; }
  fi
  [ -f "$hive/.git/hive-controller-clone" ] || { refuse "hive" "$hive is not a clone the controller made (its work would be reset): move it aside"; return 2; }
  clone_config_holds || { refuse "hive" "$hive's own git settings hold more than a clone writes (a hook path, an fsmonitor, an include, alternates, a shallow history, replace refs): the tick takes none; remove the clone, the next tick makes it again"; return 2; }
  bounded_run "$seconds" hgit fetch --quiet "$origin" main < /dev/null > /dev/null 2>&1 || { refuse "hive" "the hive could not be fetched"; return 2; }
  main_tip="$(hgit rev-parse --verify --quiet 'FETCH_HEAD^{commit}')" || { refuse "hive" "the hive's main does not read"; return 2; }
  # (read as JSON at its top level; a commit that holds this very script: the one bash is running, its bytes held below)
  advised="$(hgit show "$main_tip:hive/pins.json" 2>/dev/null | head -c 65536 | pins_advised)"
  [[ "$advised" =~ ^[0-9a-f]{40}$ ]] || { refuse "advised" "hive/pins.json on the hive's main names no one advised commit"; return 2; }
  hgit merge-base --is-ancestor "$advised" "$main_tip" 2>/dev/null || { refuse "advised" "the advised commit is not one of the hive's main"; return 2; }
  tool_blob="$(hgit rev-parse --verify --quiet "$advised:tools/hive/controller-tick.sh" 2>/dev/null)" \
    || { refuse "advised" "the hive advises a commit older than its controller: the controller waits until the hive advises one that holds it"; return 2; }
  # (the advised commit names the hive this tick took, as its clone does, before anything of it is checked out: never
  # another hive's code under this one's name; a commit older than the address names none, and waits as an older one does)
  hgit show "$advised:tools/hive/address" > "$TICK_WORK/address" 2> /dev/null && [ "$(hive_address "$TICK_WORK/address")" = "$hive_repository" ] \
    || { refuse "advised" "the advised commit names another hive than $hive_repository in its tools/hive/address, or none: the controller waits until the hive advises one that names it"; return 2; }
  hgit checkout --quiet --force --detach "$advised" && hgit clean -ffdx --quiet || { refuse "hive" "the advised commit could not be checked out"; return 2; }
  if [ "$self_blob" != "$tool_blob" ]; then  # (this tick is not the advised one: the clone held another, now reset; nothing acted on)
    printf 'WAIT tick hive=%s: this tick ran another script than the advised commit'"'"'s (the clone is now at it): the next tick runs the advised one\n' "$advised" | put "$notes.out"
    commit="$advised"; beat 11 tick; return 11  # (counted with the failures: three in a row wake the person)
  fi
  refresh_lock "$TICK_LOCK"
  commit="$advised" dockerfile="$(hgit rev-parse --verify --quiet "$advised:tools/hive/Dockerfile" 2>/dev/null)"
  [[ "$dockerfile" =~ ^[0-9a-f]{40}$ ]] || { refuse "hive" "the advised commit holds no tool image"; return 2; }
  # The tool image: built here with its Dockerfile's id as a label, its own id kept; one of that name the tick did not build
  # (another label, another id) is built again, never used.
  image="hive-tool:$dockerfile" record="$dir/hive-tool.$dockerfile.id"
  [ ! -L "$record" ] || rm -f "$record"
  have="$(bounded_run 30 docker image inspect --format '{{.Id}} {{index .Config.Labels "org.bee-ruche.hive-tool"}}' "$image" < /dev/null 2>/dev/null)"
  if [ -z "$have" ] || [ "$have" != "$(head -n 1 "$record" 2>/dev/null) $dockerfile" ]; then
    hgit show "$advised:tools/hive/Dockerfile" > "$TICK_WORK/Dockerfile" \
      && bounded_run "$seconds" docker build --label "org.bee-ruche.hive-tool=$dockerfile" --tag "$image" - < "$TICK_WORK/Dockerfile" > "$TICK_WORK/build" 2>&1
    variable=$?
    put "$notes.build" < "$TICK_WORK/build"
    [ "$variable" = 0 ] || { refuse "docker" "the tool image could not be built (its output: $notes.build)"; return 2; }
    have="$(bounded_run 30 docker image inspect --format '{{.Id}} {{index .Config.Labels "org.bee-ruche.hive-tool"}}' "$image" < /dev/null 2>/dev/null)"
    [[ "$have" =~ ^sha256:[0-9a-f]{64}\ $dockerfile$ ]] || { refuse "docker" "the tool image built does not read back with its label"; return 2; }
    printf '%s\n' "${have%% *}" | put "$record"
  fi
  give_lock "$TICK_LOCK" "$TICK_TOKEN"; TICK_TOKEN=""
  # 4. due, with the day's items once a day (tried again an hour later when they could not be read).
  args="$(head -n 1 "$notes.args" 2>/dev/null)"; args="${args%$'\r'}"
  [[ -z "$args" || "$args" =~ ^(--since\ [0-9]{1,9}(\ --told\ [a-z][a-z-]{0,15}:[A-Za-z0-9._:+-]{1,80})*|--told\ [a-z][a-z-]{0,15}:[A-Za-z0-9._:+-]{1,80}(\ --told\ [a-z][a-z-]{0,15}:[A-Za-z0-9._:+-]{1,80})*)$ ]] \
    || { refuse "args" "$notes.args holds no arguments of due (the session wrote it otherwise: empty it)"; return 2; }
  # The keys told since the last tick (.told-new: the session's last line, by controller-run.sh, told <key> or failed
  # <key>; the person's controller.sh retry and release, retry <key>), moved aside before they are read, folded into due's
  # arguments here, under this tick's mark, the one writer of .args. A failed key is kept in .failed with the hive's commit it failed
  # at, and taken out of the arguments once the hive's commit is another: one more try with each new hive. A told key (an
  # item that waits on the person) stays told while due names it. A retry takes a key out, failed or told.
  failed_list=""
  while IFS= read -r line || [ -n "$line" ]; do
    [[ "$line" =~ ^[0-9a-f]{40}\ [a-z][a-z-]{0,15}:[A-Za-z0-9._:+-]{1,80}$ ]] && failed_list="$failed_list$line"$'\n'
  done < <([ -f "$notes.failed" ] && [ ! -L "$notes.failed" ] && head -n 200 "$notes.failed")
  # (a .told-new.reading a killed tick left is read first, never overwritten: what it held is added to, from .told-new moved
  # aside first by a rename (.told-new.more), so that a line added to .told-new meanwhile goes to a new one, never lost)
  [ ! -L "$notes.told-new.reading" ] || rm -f "$notes.told-new.reading"
  [ ! -L "$notes.told-new.more" ] || rm -f "$notes.told-new.more"
  if [ -f "$notes.told-new" ] && [ ! -L "$notes.told-new" ]; then
    if [ -f "$notes.told-new.reading" ] || [ -f "$notes.told-new.more" ]; then
      [ -f "$notes.told-new.more" ] || mv -f "$notes.told-new" "$notes.told-new.more" 2>/dev/null
    else
      mv -f "$notes.told-new" "$notes.told-new.reading" 2>/dev/null
    fi
  fi
  if [ -f "$notes.told-new.more" ]; then
    cat "$notes.told-new.more" >> "$notes.told-new.reading" && rm -f "$notes.told-new.more"
  fi
  if [ -f "$notes.told-new.reading" ]; then
    while IFS= read -r line || [ -n "$line" ]; do
      # (failed <the hive's commit the session ran at> <key>, told <key>, retry <key>)
      [[ "$line" =~ ^(told|failed\ [0-9a-f]{40}|retry)\ ([a-z][a-z-]{0,15}:[A-Za-z0-9._:+-]{1,80})$ ]] || continue
      word="${BASH_REMATCH[1]}" key="${BASH_REMATCH[2]}" was="${word#failed }" word="${word%% *}"
      args=" $args "; args="${args// --told $key / }"; args="${args# }"; args="${args% }"
      failed_list="$(printf '%s' "$failed_list" | awk -v key="$key" '$2 != key')"  # (the key's own entry, whatever its commit, taken out)
      [ -z "$failed_list" ] || failed_list="$failed_list"$'\n'
      case "$word" in
        told|failed)
          if [ "$(printf ' %s' "$args" | grep -o ' --told ' | wc -l | tr -d ' ')" -lt 64 ]; then
            args="${args:+$args }--told $key"
            [ "$word" != failed ] || failed_list="$failed_list$was $key"$'\n'
          else  # (64 keys told already: this one is not, nor kept as failed, and the journal says so; it wakes the session again)
            [ -L "$notes.journal" ] || printf '%s tick %s %s not held: 64 keys told already\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$key" "$word" >> "$notes.journal"
          fi ;;
        retry) RETRIED="$RETRIED $key" ;;  # (a failed tick's key among them: beat then forgets that it was told)
      esac
    done < "$notes.told-new.reading"
  fi
  kept_failed=""
  while IFS= read -r line; do
    [ -n "$line" ] || continue
    was="${line%% *}" key="${line#* }"
    if [ "$was" = "$commit" ]; then
      kept_failed="$kept_failed$line"$'\n'
    else
      args=" $args "; args="${args// --told $key / }"; args="${args# }"; args="${args% }"
    fi
  done <<< "$failed_list"
  printf '%s' "$kept_failed" | put "$notes.failed"
  # (due's arguments written at once, the queue let go only then: a due that ends with no NEXT line loses no key told)
  printf '%s\n' "$args" | put "$notes.args" && rm -f "$notes.told-new.reading"
  TOLD_LINE="$args"  # (what is told now: a cut's or a tick's key just told holds from this tick on)
  today="$(date +%Y-%m-%d)" stamp="$(head -n 1 "$notes.daily" 2>/dev/null)" tried="$(head -n 1 "$notes.daily-tried" 2>/dev/null)"
  [[ "$tried" =~ ^[0-9]{1,11}$ ]] || tried=0
  [ "$stamp" != "$today" ] && [ "$((10#$(date +%H)))" -ge "$daily_hour" ] && [ $(( $(date +%s) - tried )) -ge "$DAILY_RETRY" ] && daily=1
  name="hive-controller-${TICK_TOKEN:-$$}-$RANDOM"
  name="${name//[^A-Za-z0-9-]/-}"
  code=0
  PAUSED=no PUBLISH=yes ORDERS_REFUSED=""
  run_due "$daily"
  put "$notes.err" < "$TICK_WORK/err"
  if [ -n "$ORDERS_REFUSED" ]; then
    printf '%s\n' "$ORDERS_REFUSED" | put "$notes.out"; beat 2; echo "$ORDERS_REFUSED"; return 2
  fi
  if [ "$PAUSED" = yes ]; then  # (the person's pause, in the project's own orders: nothing more is read, no one is woken)
    printf 'NOTE paused: the orders say paused yes: nothing is read or done until the person changes them\n' | put "$notes.out"
    beat 0; echo "paused"; return 0
  fi
  # A cut's pull request the cutter opened and nobody merged yet: an item of the tick's own (DUE cut), so that the session
  # steps it even when due has nothing else to say.
  cut_pull="$HOME/.hive/cutter/${lower/\//__}/pull"
  if [ "$code" = 0 ] || [ "$code" = 11 ] || [ "$code" = 10 ]; then
    if [ -f "$cut_pull" ] && [ ! -L "$cut_pull" ] && [[ "$(head -c 100 "$cut_pull")" =~ ^([1-9][0-9]{0,9}|pending)\ ([0-9a-f]{40}) ]]; then
      cut_pr="${BASH_REMATCH[1]}" cut_sha="${BASH_REMATCH[2]}" cut_state=pending
      # Its state on GitHub, in the key: a pull request a person merged or closed after the session told it wakes it again,
      # so that cutter.sh merge says so and frees the next cut.
      if [ "$cut_pr" != pending ]; then
        cut_state="$(bounded_run 60 "$gh" api --method GET "repos/$project/pulls/$cut_pr" --jq 'if .merged then "merged" else .state end' < /dev/null 2>/dev/null)"
        case "$cut_state" in open|closed|merged) ;; *) cut_state=unread ;; esac
      fi
      level=DUE
      case " $TOLD_LINE " in *" --told cut:$cut_pr:$cut_state "*) level=HELD ;; esac
      # (an open cut whose checks run would wake the session at every tick: it is stepped once an hour while it stays open)
      if [ "$level" = DUE ] && [ "$cut_state" = open ] && [ ! -L "$notes.cut-woke" ] \
        && [[ "$(head -n 1 "$notes.cut-woke" 2>/dev/null)" =~ ^cut:$cut_pr:open\ ([0-9]{9,11})$ ]] \
        && [ $(( $(date +%s) - BASH_REMATCH[1] )) -lt "$CUT_WAKE_SECONDS" ]; then
        level=WAIT
      fi
      if [ "$level" = DUE ]; then code=10; printf 'cut:%s:%s %s\n' "$cut_pr" "$cut_state" "$(date +%s)" | put "$notes.cut-woke"; fi
      printf '%s cut key=cut:%s:%s pr=%s commit=%s state=%s: a cut'"'"'s pull request: cutter.sh merge steps it\n' "$level" "$cut_pr" "$cut_state" \
        "$cut_pr" "$cut_sha" "$cut_state" >> "$TICK_WORK/out"
    fi
  fi
  # The private check of the newest acceptance due, of the first publication due whose branch has no pull request (its
  # commit's word, which publish.sh --sha needs to open it), and of the first whose pull request is ready (publish.sh --merge
  # needs it against the tip as it is), run here (never by a session, which reads only its word in the
  # .out); and of the first such item told (HELD) whose word was cannot, once its hour is over (check_item). Only the tick's
  # own NOTE check lines count: any other is taken out first.
  # (in every spacing and case, and no carriage return left in any line: what the session reads as the check's word is the tick's alone)
  tr -d '\r' < "$TICK_WORK/out" | grep -a -v -i -E '^[[:space:]]*NOTE[[:space:]]+check' > "$TICK_WORK/out.clean"; mv -f "$TICK_WORK/out.clean" "$TICK_WORK/out"
  if [[ "$code" =~ ^(0|10|11)$ ]] && [ "$PUBLISH" = yes ]; then
    published="$(head -n 1 "$TICK_WORK/orders.said" | grep -o -E 'published=[0-9a-f]{40}' | cut -d= -f2)"
    check_item "$(grep -a -m 1 -E '^DUE accept key=' "$TICK_WORK/out")" "$published"
    check_item "$(grep -a -m 1 -E '^DUE publish key=publish:[0-9a-f]{12} commit=[0-9a-f]{40} state=no-pr(:|$)' "$TICK_WORK/out")" "$published"
    check_item "$(grep -a -m 1 -E '^DUE publish key=publish:[1-9][0-9]{0,9}:ready pr=' "$TICK_WORK/out")" "$published"
    held="$(grep -a -E '^HELD (accept key=accept:|publish key=publish:[0-9a-f]{12} commit=[0-9a-f]{40} state=no-pr(:|$)|publish key=publish:[1-9][0-9]{0,9}:ready pr=)' "$TICK_WORK/out" | head -n 8)"
    while IFS= read -r line; do
      CHECKED=""
      check_item "$line" "$published"
      [ -z "$CHECKED" ] || break  # (one told item run again in a tick at most: the others at the next)
    done <<< "$held"
  fi
  case "$code" in
    0|10|11) put "$notes.out" < "$TICK_WORK/out" ;;
    *)
      # (the tick's own CANNOT line first, then what due said, if anything: a failed tick never reads as nothing due)
      { printf 'CANNOT due code=%s: the tick ended with %s (%s): its .err says more\n' "$code" "$code" \
          "$(case "$code" in 3) echo "a clone failed" ;; 4) echo "out of its time" ;; *) echo "due or the container failed" ;; esac)"
        grep -a -E '^(DUE|HELD|WAIT|NOTE|CANNOT|NEXT)' "$TICK_WORK/out"; } | put "$notes.out" ;;
  esac
  next="$(grep -a '^NEXT' "$notes.out" | tail -n 1)"; next="${next#NEXT}"
  next="${next# }"
  for key in $UNTOLD; do next=" $next "; next="${next// --told $key / }"; next="${next# }"; next="${next% }"; done
  [ -z "$next" ] || printf '%s\n' "$next" | put "$notes.args"
  if [ "$daily" = 1 ]; then
    # (a day's items due could not read (the doctor's checks it could not see, mostly GitHub's answers; the count of
    # acceptances): never read for it, tried again every hour over DAILY_SPAN from the day's first try (.daily-first,
    # kept across ticks); past that span, the day is closed with them said as NOTE lines: not seen today, never fine.
    # A due that ran (its NEXT line) with only CANNOT lines ends with 2: it is read the same way. A tick that failed
    # otherwise is tried again an hour later.)
    if [[ "$code" =~ ^(0|2|10|11)$ ]] && grep -a -q '^NEXT' "$TICK_WORK/out"; then
      first=""; [ ! -f "$notes.daily-first" ] || IFS=' ' read -r first_day first < "$notes.daily-first"
      [ "${first_day:-}" = "$today" ] && [[ "$first" =~ ^[0-9]{1,11}$ ]] || first=""
      if grep -a -q -E '^CANNOT (doctor|measure) ' "$notes.out"; then
        [ -n "$first" ] || { first="$(date +%s)"; printf '%s %s\n' "$today" "$first" | put "$notes.daily-first"; }
        if [ $(( $(date +%s) - first )) -lt "$DAILY_SPAN" ]; then date +%s | put "$notes.daily-tried"
        else
          sed -E 's/^CANNOT (doctor|measure) (.*)$/NOTE \1 \2 (not read all day: tried every hour since the first try)/' "$notes.out" | put "$notes.out"
          printf '%s\n' "$today" | put "$notes.daily"; rm -f "$notes.daily-first"
        fi
      else
        printf '%s\n' "$today" | put "$notes.daily"; rm -f "$notes.daily-first"
      fi
    else date +%s | put "$notes.daily-tried"; fi
  fi
  beat "$code"
  if [ "$code" = 4 ]; then echo "the tick ran out of its $seconds seconds and its container was killed (what it said: $notes.err)"
  else echo "due ended with $code: its lines are in $notes.out"; fi
  return "$code"
}

refuse() {  # refuse WHAT HINT: the tick's own CANNOT line, in the .out the session reads, its heartbeat and its journal (with
  # --print-digest, on the standard output alone)
  echo "CANNOT $1: $2"
  [ "$QUIET" = 0 ] && [ -n "${notes:-}" ] || return 0
  printf 'CANNOT %s: %s\n' "$1" "$2" | put "$notes.out"
  beat 2
}

beat() {  # beat CODE [KIND]: the heartbeat (one line, replaced) and the journal (one line added; a megabyte, then the one before kept as .1);
  # and the failed ticks counted: the third in a row, or the first past half an hour of them (FAILS_WAKE_SECONDS), puts DUE tick first in the .out and wakes the session (WAKE), once, until
  # the session tells its key (--told tick:<the first failure's time> in .args, or its line still in the queue, .told-new)
  # or a tick ends well
  local at due_lines cannot_lines count=0 first told="" queue
  at="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
  case "$1:${2:-}" in
    11:busy) ;;  # (another tick goes: its own heartbeat follows, the count is its)
    0:*|10:*|11:) rm -f "$notes.fails" ;;
    *)
      [ ! -f "$notes.fails" ] || read -r count first told < "$notes.fails"
      [[ "${count:-}" =~ ^[0-9]{1,6}$ && "${first:-}" =~ ^[0-9]{9,11}$ ]] || { count=0 first="$(date +%s)" told=""; }
      count=$((count + 1))
      case " $RETRIED " in *" tick:$first "*) told="" ;; esac  # (the person's retry, folded by this very tick: told no longer)
      case " $TOLD_LINE " in *" --told tick:$first "*) told=told ;; esac
      # (a tick that ends before step 4, Docker down or GitHub out of reach, folds no queue into .args: the key is read in
      # the queue itself, as the fold would read it: what a killed tick left of it, then .told-new, the key's last line the
      # one that holds: told or failed tells it, the person's retry un-tells it, whatever a tick before read. Plain files
      # alone, their newest 64 KiB)
      for queue in "$notes.told-new.reading" "$notes.told-new.more" "$notes.told-new"; do
        [ -f "$queue" ] && [ ! -L "$queue" ] || continue
        case "$(tail -c 65536 "$queue" | grep -a -x -E "(told|failed [0-9a-f]{40}|retry) tick:$first" | tail -n 1)" in
          told*|failed*) told=told ;;
          retry*) told="" ;;
        esac
      done
      printf '%s %s %s\n' "$count" "$first" "$told" | put "$notes.fails"
      if [ "$count" -ge "$FAILS_TO_WAKE" ] && [ $(($(date +%s) - first)) -ge "$FAILS_WAKE_SECONDS" ] && [ "$told" != told ]; then
        { printf 'DUE tick key=tick:%s failed=%s: the last %s ticks failed or waited on Docker (the CANNOT and WAIT lines say why): tell the person\n' "$first" "$count" "$count"
          cat "$notes.out" 2>/dev/null; } > "$notes.out.wake" && put "$notes.out" < "$notes.out.wake"; rm -f "$notes.out.wake"
        WAKE=1
      fi ;;
  esac
  local was_digest="none" was_hive="none" was_machine="none" was
  if [ -z "${digest:-}" ] && was="$(head -n 1 "$notes.heartbeat" 2>/dev/null)"; then  # (a tick that read nothing: the last tick's facts kept)
    [[ "$was" =~ \ digest=([0-9a-f]{64})\  ]] && was_digest="${BASH_REMATCH[1]}"
    [[ "$was" =~ \ machine=([0-9a-f]{32})\  ]] && was_machine="${BASH_REMATCH[1]}"
    [[ "$was" =~ \ hive=([0-9a-f]{40})$ ]] && was_hive="${BASH_REMATCH[1]}"
  fi
  printf 'at=%s code=%s digest=%s machine=%s hive=%s\n' "$at" "$1" "${digest:-$was_digest}" "${machine_id:-$was_machine}" "${commit:-$was_hive}" | put "$notes.heartbeat"
  [ ! -L "$notes.journal" ] || rm -f "$notes.journal"
  if [ -f "$notes.journal" ] && [ "$(wc -c < "$notes.journal" | tr -d ' ')" -ge "$JOURNAL_BYTES" ]; then mv -f "$notes.journal" "$notes.journal.1"; fi
  due_lines="$(grep -a -c '^DUE ' "$notes.out" 2>/dev/null)"; cannot_lines="$(grep -a -c '^CANNOT ' "$notes.out" 2>/dev/null)"
  printf '%s code=%s due=%s cannot=%s daily=%s\n' "$at" "$1" "${due_lines:-0}" "${cannot_lines:-0}" "${daily:-0}" >> "$notes.journal"
}

bounded_run() {  # bounded_run SECONDS COMMAND…: bounded_group (below), never past the tick's own deadline
  local seconds_="$1"
  shift
  bounded_group "$(upto "$seconds_")" "$@"
}

# (tools/hive/bounded.sh's text, which role.sh and revert.sh source: the tick sources nothing, run whole from a clone it
# resets; TestTheBound holds the two equal)
# BEGIN bounded
bounded_group() {  # bounded_group SECONDS COMMAND…: the command (its input and output as the caller gives them), killed past
  # SECONDS (124) with what it started: its own process group (job control), TERM then KILL, and on Windows (Git Bash,
  # MSYS2, Cygwin) the tree Windows knows (taskkill): a native program it started (git-remote-https, gh, docker) is in no
  # group of bash's. No git asks anyone for anything: a prompt on the terminal would stop the group until the bound
  local seconds_="$1" pid_ waited_=0 q_
  shift
  set -m
  GIT_TERMINAL_PROMPT=0 GCM_INTERACTIVE=never "$@" &
  pid_=$!
  set +m
  # (each round a second, the first in nine looks, the soonest first: a command that ends at once costs next to nothing, and the bound is as many rounds)
  while kill -0 "$pid_" 2>/dev/null && [ "$waited_" -lt "$seconds_" ]; do
    if [ "$waited_" = 0 ]; then for q_ in 0.02 0.03 0.05 0.1 0.1 0.15 0.15 0.2 0.2; do kill -0 "$pid_" 2>/dev/null || break; sleep "$q_"; done; else sleep 1; fi
    waited_=$((waited_ + 1))
  done
  if kill -0 "$pid_" 2>/dev/null; then kill_group "$pid_"; return 124; fi
  wait "$pid_"
}

kill_group() {  # kill_group PID: the process group PID leads, TERM then KILL (the process alone where groups are not had);
  # first, where Windows runs it, the tree of the Windows process behind PID (taskkill /T), while that process still is
  local winpid_=""
  [ ! -r "/proc/$1/winpid" ] || winpid_="$(head -c 20 "/proc/$1/winpid" 2>/dev/null)"
  if [[ "$winpid_" =~ ^[1-9][0-9]{0,9}$ ]] && command -v taskkill > /dev/null 2>&1; then
    MSYS_NO_PATHCONV=1 MSYS2_ARG_CONV_EXCL='*' taskkill /F /T /PID "$winpid_" > /dev/null 2>&1
  fi
  kill -TERM -- "-$1" 2>/dev/null || kill -TERM "$1" 2>/dev/null
  sleep 1
  kill -KILL -- "-$1" 2>/dev/null || kill -KILL "$1" 2>/dev/null
  wait "$1" 2>/dev/null
}
# END bounded

upto() {  # upto SECONDS: SECONDS, or what is left of the tick's own time if that is less (1 at least)
  local left_
  [ -n "${TICK_DEADLINE:-}" ] || { printf '%s' "$1"; return 0; }
  left_=$(( TICK_DEADLINE - $(date +%s) ))
  [ "$left_" -ge 1 ] || left_=1
  if [ "$left_" -lt "$1" ]; then printf '%s' "$left_"; else printf '%s' "$1"; fi
}

hgit() {  # hgit ARG…: git in the hive's clone with no configuration but the clone's own (held to its keys: clone_config_holds),
  # no hook, no fsmonitor: a file written there or in the person's git settings neither runs nor redirects anything
  GIT_NO_REPLACE_OBJECTS=1 GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL="$TICK_WORK/no-config" git -c core.hooksPath="$TICK_WORK/no-hooks" \
    -c core.fsmonitor=false -c core.untrackedCache=false -C "$hive" "$@"
}

clone_config_holds() {  # clone_config_holds: status 0 when the hive's clone's own git settings hold only what git's clone writes
  # (core's plain keys, the origin, the branch it checked out), no alternates, no shallow history, no grafts, no replace refs: what else a file there could set (a hook path, an fsmonitor,
  # an include, a filter, objects borrowed from elsewhere) is never taken
  local keys replaced
  [ ! -e "$hive/.git/objects/info/alternates" ] && [ ! -e "$hive/.git/shallow" ] && [ ! -e "$hive/.git/info/grafts" ] \
    && [ ! -L "$hive/.git/config" ] || return 1
  # (no replace refs: an object standing in for another; none read, and none may be there; a git that cannot list them refuses)
  replaced="$(GIT_NO_REPLACE_OBJECTS=1 GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL="$TICK_WORK/no-config" git -C "$hive" for-each-ref --count=1 refs/replace 2>/dev/null)" \
    && [ -z "$replaced" ] && ! grep -q -s ' refs/replace/' "$hive/.git/packed-refs" || return 1
  keys="$(GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL="$TICK_WORK/no-config" git config --file "$hive/.git/config" --list 2>/dev/null)" || return 1
  ! printf '%s\n' "$keys" | grep . | cut -d= -f1 | grep -q -v -x -E \
    'core\.(repositoryformatversion|filemode|bare|logallrefupdates|ignorecase|precomposeunicode|symlinks)|remote\.origin\.(url|fetch)|branch\.[A-Za-z0-9._/-]+\.(remote|merge)|extensions\.objectformat'
}

pins_advised() {  # pins_advised: the value of the key « advised » of the JSON object on the standard input, read at its top
  # level alone (a key of that name inside another object or a list is not it), printed if the object names it once
  LC_ALL=C awk '{ text = text $0 "\n" }
  END {
    n = length(text); depth = 0; i = 1; count = 0; value = ""; wantkey = 0; key = ""; afterkey = 0; forvalue = 0
    while (i <= n) {
      c = substr(text, i, 1)
      if (c == "\"") {
        j = i + 1; s = ""
        while (j <= n) { d = substr(text, j, 1); if (d == "\\") { s = s substr(text, j, 2); j += 2; continue }; if (d == "\"") break; s = s d; j++ }
        if (j > n) { print ""; exit }
        if (depth >= 1 && kind[depth] == "o" && wantkey) { key = s; wantkey = 0; afterkey = (depth == 1) }
        else { if (forvalue && key == "advised") { count++; value = s }; forvalue = 0 }
        i = j + 1; continue
      }
      if (c == ":") { if (afterkey) { forvalue = 1; afterkey = 0 }; i++; continue }
      if (c == "{" || c == "[") {
        if (forvalue && key == "advised") { count++; value = "" }
        forvalue = 0; depth++; kind[depth] = (c == "{") ? "o" : "a"; wantkey = (c == "{"); i++; continue
      }
      if (c == "}" || c == "]") { depth--; wantkey = 0; forvalue = 0; i++; continue }
      if (c == ",") { wantkey = (depth >= 1 && kind[depth] == "o"); forvalue = 0; i++; continue }
      if (forvalue && c !~ /[ \t\r\n]/) { if (key == "advised") { count++; value = "" }; forvalue = 0 }
      i++
    }
    if (count == 1 && depth == 0) print value; else print ""
  }'
}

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

for imported in $(builtin compgen -A function); do  # (no function of the caller's environment stands in for a program here)
  case " move put_back remove refresh_lock take_lock give_lock askable sha256_of ask_github exec_bounded cleanup put run_due digest_of take_copy take_busy main entry refuse beat bounded_run bounded_group bounded tidy orders_read orders_untell private_check held_cannot no_word slow_untold too_many more_than_fits is_released check_item kill_group upto hgit clone_config_holds pins_advised hive_address " in
    *" $imported "*) ;;
    *) builtin unset -f "$imported" ;;
  esac
done
entry() {  # (all of the script's own work in functions, its last line one call: bash has read it whole before the checkout
  # rewrites the file, and reads nothing of it after)
  local code
  main "$@"; code=$?
  [ "$WAKE" = 0 ] || code=10
  exit "$code"
}
entry "$@"
