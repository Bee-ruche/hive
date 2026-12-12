#!/usr/bin/env bash
# One tick of a project's controller, tier 1 (docs/controller.md): no model, no token in any container. Run by the person's
# schedule entry, which carries the digest of the machine's config, the standing orders and the private check:
#
#   bash ~/.hive/controller/hive/tools/hive/controller-tick.sh <owner/name> --digest <sha256>
#   bash ~/.hive/controller/hive/tools/hive/controller-tick.sh <owner/name> --print-digest    (the digest the files have now)
#
# Each tick:
#   1. reads ~/.hive/controller/<owner>__<name>.conf (the machine's facts, the bootstrap's: key=value lines, each held to
#      its own pattern), the orders (<owner>__<name>.orders) and the private check the config names, once each, and the
#      digest of those very bytes must be the one the schedule entry carries (a change is the person's: they edit the
#      file, print the new digest and install the new entry); copies of what it read go to <owner>__<name>.seen/, which
#      the controller's session reads, never the files themselves;
#   2. holds this machine to the config: gh (the config's path, its config folder) answers as the config's account,
#      Docker answers within 30 seconds and runs fewer containers than the config allows (else WAIT, nothing done);
#   3. takes the hive into its own clone (hive_clone, ~/.hive/controller/hive unless the config says another) at the
#      commit hive/pins.json advises on the hive's main (`advised`: hexadecimal, a commit of main, one that holds this
#      script), never at a moving main; one tick at a time takes it (a lock), and builds its tool image there;
#   4. runs hive.py due in that image, GitHub asked with this machine's gh (--answers, as tools/hive/due-tick.sh --gh),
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
{ builtin set +x +v +a; } 2>/dev/null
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

take_lock() {  # take_lock LOCK TOKEN: 0 once LOCK is ours (its owner file says TOKEN); 1 after STALE_MINUTES + 1 of waiting
  local lock="$1" token="$2" waited=0 aside seen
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
    [ "$waited" -le $(( (STALE_MINUTES + 1) * 60 )) ] || return 1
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
  [[ "$2" =~ ^repos/$name/(actions/runs/[0-9]{1,20}/jobs\?per_page=100|pulls/[0-9]{1,10}|actions/runs\?head_sha=[0-9a-f]{40}\&event=pull_request\&branch=$value\&per_page=100\&page=[0-9]{1,2}|actions/workflows/[A-Za-z0-9._-]{1,100}(/runs\?branch=$value\&per_page=[0-9]{1,3})?|pulls\?state=open\&base=$value\&head=[A-Za-z0-9._/%:-]+\&per_page=100)$ ]]
}

sha256_of() {  # sha256_of TEXT: its SHA-256 (sha256sum, or shasum on macOS)
  local said
  if command -v sha256sum > /dev/null 2>&1; then said="$(printf '%s' "$1" | sha256sum)"; else said="$(printf '%s' "$1" | shasum -a 256)"; fi
  printf '%s' "${said%% *}"
}

ask_github() {  # ask_github GH PATH FILE DEADLINE: one GET by this machine's gh, written as due reads an answer (DueAnswers):
  # how, then the body; gh killed past DEADLINE (seconds since the epoch: status 4, nothing written)
  local body="$3.body" said how pid ended
  ( cd "${3%/*}" && "$1" api --method GET "$2" 2> "$3.said" < /dev/null | head -c $((ANSWER_BYTES + 1)) > "$body"; exit "${PIPESTATUS[0]}" ) &
  pid=$!
  while kill -0 "$pid" 2>/dev/null && [ "$(date +%s)" -lt "$4" ]; do sleep 1; done
  if kill -0 "$pid" 2>/dev/null; then kill "$pid" 2>/dev/null; wait "$pid" 2>/dev/null; rm -f "$body" "$3.said"; return 4; fi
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
  local deadline="$1" name="$2" out="$3" err="$4" in="$5" pid
  shift 5
  MSYS_NO_PATHCONV=1 docker exec -i "$@" < "$in" > "$out" 2>> "$err" &
  pid=$!
  while kill -0 "$pid" 2>/dev/null && [ "$(date +%s)" -lt "$deadline" ]; do sleep 1; done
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

CONF_BYTES=8192      # the config, the orders: the most either may weigh
CHECK_BYTES=1048576  # the private check
JOURNAL_BYTES=1048576

run_due() {  # run_due DAILY (main's variables): due in one container kept for the tick, round after round with --answers, GitHub
  # asked here by gh (as tools/hive/due-tick.sh --gh); sets code
  local deadline answers round asked path file code_due extra=""
  [ "$1" = 1 ] && extra="--daily"
  : > "$notes.out"; : > "$notes.err"  # (whatever stops this tick early: never the lines, nor the NEXT, of the tick before)
  answers="$notes.answers"
  rm -rf "$answers" && mkdir "$answers" || { code=2; return; }
  deadline=$(( $(date +%s) + seconds ))
  trap 'docker kill '"$name"' > /dev/null 2>&1; docker rm -f '"$name"' > /dev/null 2>&1; exit 4' TERM INT
  MSYS_NO_PATHCONV=1 docker run --pull=never --rm -d --init --name "$name" --read-only --tmpfs /tmp:rw,exec,size=1g --pids-limit 4096 \
    --cpus "$cpus" --memory "$memory" --memory-swap "$memory" --user 65534:65534 --cap-drop ALL --security-opt no-new-privileges \
    -e HOME=/tmp -e PROJECT="$project" -e HIVE_COMMIT="$commit" -e LIMIT="$seconds" -w /tmp "$image" sleep "$seconds" \
    > /dev/null 2>> "$notes.err" || { trap - TERM INT; code=2; return; }
  exec_bounded "$deadline" "$name" "$notes.out" "$notes.err" /dev/null "$name" sh -c '
bounded() { timeout -k 10 "$LIMIT" "$@"; code=$?; [ "$code" != 124 ] && [ "$code" != 137 ] || exit 14; return "$code"; }
bounded git clone --quiet https://github.com/Bee-ruche/hive /tmp/hive && git -C /tmp/hive checkout --quiet --detach "$HIVE_COMMIT" || exit 13
bounded git clone --quiet "https://github.com/$PROJECT" /tmp/repo || exit 13
mkdir /tmp/answers'
  asked=0 round=0 code_due=2
  while [ "$code" = 0 ]; do
    round=$((round + 1))
    rm -f "$answers.tar"
    tar -c -f "$answers.tar" -C "$answers" . 2>> "$notes.err" || { code=2; break; }
    exec_bounded "$deadline" "$name" /dev/null "$notes.err" "$answers.tar" "$name" sh -c 'rm -rf /tmp/answers && mkdir /tmp/answers && tar -x -f - -C /tmp/answers'
    [ "$code" = 0 ] || break
    exec_bounded "$deadline" "$name" "$notes.out" "$notes.err" /dev/null -e ARGS="$args $extra" "$name" sh -c \
      'timeout -k 10 "$LIMIT" python3 -I /tmp/hive/tools/hive/hive.py due --project "$PROJECT" --repo /tmp/repo --registry /tmp/hive --answers /tmp/answers $ARGS'
    code_due="$code"
    case "$code_due" in 0|2|10|11) code=0 ;; *) break ;; esac
    [ "$round" -lt "$ASK_ROUNDS" ] || break
    grep -a -q '^ASK ' "$notes.out" || break
    while read -r _ path; do
      path="${path%$'\r'}"
      askable "$project" "$path" || { echo "an ASK line names a question due does not ask: not asked" >> "$notes.err"; continue; }
      [ "$asked" -lt "$ASK_MOST" ] || break
      file="$answers/$(sha256_of "$path")"
      [ -e "$file" ] && continue
      ask_github "$gh" "$path" "$file" "$deadline" || { code=4; break; }
      asked=$((asked + 1))
    done <<LIST
$(grep -a '^ASK ' "$notes.out" | head -n 40)
LIST
  done
  docker rm -f "$name" > /dev/null 2>&1
  rm -f "$answers.tar"
  trap - TERM INT
  case "$code" in
    0) code="$code_due" ;;
    4) ;;
    124|137|14) code=4 ;;
    13) code=3 ;;
    *) code=2 ;;
  esac
}

digest_of() {  # digest_of FOLDER: the SHA-256 of the config, the orders and the check as FOLDER holds their copies, each framed by
  # its name and its length (or « absent »): no two sets of files give the same framing
  local part file
  {
    printf 'hive-controller-digest 1\n'
    for part in conf orders check; do
      file="$1/$part"
      if [ -f "$file" ]; then printf '%s %s\n' "$part" "$(wc -c < "$file" | tr -d ' ')"; cat "$file"; printf '\n'
      else printf '%s absent\n' "$part"; fi
    done
  } > "$1/framed"
  if command -v sha256sum > /dev/null 2>&1; then sha256sum < "$1/framed"; else shasum -a 256 < "$1/framed"; fi | cut -c1-64
}

take_copy() {  # take_copy FILE COPY MOST: a plain file (no link), MOST bytes at most, copied once: all that is read of it from then on
  [ -e "$1" ] || return 0
  [ -f "$1" ] && [ ! -L "$1" ] || return 1
  head -c $(($3 + 1)) < "$1" > "$2" || return 1
  [ "$(wc -c < "$2" | tr -d ' ')" -le "$3" ]
}

main() {
  local variable project="" given="" print=0 dir lower base conf_file orders_file work digest key value line seen_keys code
  local account gh gh_config_dir="" git_home="" cpus memory max_containers pace mode model hive_clone="" seconds private_check=""
  local machine_id daily_hour=6 login running hive commit image lock token name args notes advised pins main_tip daily=0 today stamp
  local now_iso next megabytes count
  for variable in $(compgen -e); do case "$variable" in GIT_*) unset "$variable" ;; esac; done
  # gh asks github.com with its own sign-in and the system's trust (as tools/hive/due-tick.sh --gh); a proxy the machine names
  # is kept (TLS from end to end). GH_CONFIG_DIR comes from the config alone.
  unset GH_HOST GH_REPO GH_ENTERPRISE_TOKEN GITHUB_ENTERPRISE_TOKEN GH_DEBUG DEBUG GH_FORCE_TTY GH_PAGER PAGER CLICOLOR_FORCE GH_CONFIG_DIR \
    SSL_CERT_FILE SSL_CERT_DIR SSLKEYLOGFILE OPENSSL_CONF CURL_CA_BUNDLE REQUESTS_CA_BUNDLE BASH_ENV ENV
  export LC_ALL=C GIT_TERMINAL_PROMPT=0 GCM_INTERACTIVE=never
  [ -z "${DOCKER_CONTEXT:-}" ] || { echo "DOCKER_CONTEXT is set: the controller talks to this machine's own Docker; unset it: stop" >&2; return 2; }
  case "${DOCKER_HOST:-}" in ""|unix://*|npipe://*) ;; *) echo "DOCKER_HOST names a daemon that is not this machine's own: stop" >&2; return 2 ;; esac
  while [ $# -gt 0 ]; do
    case "$1" in
      --digest) [ $# -ge 2 ] || { echo "--digest needs the digest the schedule entry carries: stop" >&2; return 2; }; given="$2"; shift 2 ;;
      --print-digest) print=1; shift ;;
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
  conf_file="$base.conf" orders_file="$base.orders"
  work="$(mktemp -d "$dir/.tick.XXXXXX")" || { echo "no room in $dir: stop" >&2; return 2; }
  trap 'rm -rf "$work"' EXIT
  # 1. The three files, each read once: the digest is of these copies, and the copies alone are read from now on.
  take_copy "$conf_file" "$work/conf" "$CONF_BYTES" && [ -f "$work/conf" ] || { refuse "conf" "the config $conf_file is missing, not a plain file, or too long"; return 2; }
  take_copy "$orders_file" "$work/orders" "$CONF_BYTES" || { refuse "orders" "the orders $orders_file are not a plain file, or too long"; return 2; }
  private_check="$(grep -a -m 1 '^private_check=' "$work/conf" | cut -d= -f2-)"
  if [ -n "$private_check" ]; then
    case "$private_check" in /*|[A-Za-z]:/*) ;; *) refuse "conf" "private_check: a whole path"; return 2 ;; esac
    take_copy "$private_check" "$work/check" "$CHECK_BYTES" && [ -f "$work/check" ] || { refuse "check" "the private check the config names is missing, not a plain file, or too long"; return 2; }
  fi
  digest="$(digest_of "$work")"
  [[ "$digest" =~ ^[0-9a-f]{64}$ ]] || { refuse "orders" "the digest could not be made"; return 2; }
  if [ "$print" = 1 ]; then printf 'digest %s\n' "$digest"; return 0; fi
  [ "$digest" = "$given" ] || { refuse "orders" "the config, the orders or the private check are not those the schedule entry names (their digest changed): the person prints the new digest and installs the new entry"; return 2; }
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
      model_routine|model_cutter|model_reviewer) [[ "$value" =~ ^[A-Za-z0-9][A-Za-z0-9._:-]{0,63}$ ]] || { refuse "conf" "$key: a model's name"; return 2; } ;;
      hive_clone) [[ "$value" =~ ^(/|[A-Za-z]:/)[^\"\'\`\$\;\&\|\<\>]+$ ]] && [ "${#value}" -le 400 ] || { refuse "conf" "hive_clone: a whole path"; return 2; }; hive_clone="$value" ;;
      tick_timeout) [[ "$value" =~ ^[1-9][0-9]{1,4}$ ]] || { refuse "conf" "tick_timeout: a whole number of seconds, 10 to 99999"; return 2; }; seconds="$value" ;;
      private_check) ;;  # (read above, its file in the digest)
      machine_id) [[ "$value" =~ ^[0-9a-f]{32}$ ]] || { refuse "conf" "machine_id: 32 hexadecimal digits, drawn once"; return 2; }; machine_id="$value" ;;
      daily_hour) [[ "$value" =~ ^([01]?[0-9]|2[0-3])$ ]] || { refuse "conf" "daily_hour: an hour, 0 to 23"; return 2; }; daily_hour="$((10#$value))" ;;
      *) refuse "conf" "the config holds a key the tick does not read ($key)"; return 2 ;;
    esac
  done < "$work/conf"
  for key in project account gh docker_cpus docker_memory docker_max_containers pace_minutes mode tick_timeout machine_id; do
    case "$seen_keys" in *" $key "*) ;; *) refuse "conf" "the config lacks $key"; return 2 ;; esac
  done
  case "$memory" in *k) megabytes=$(( 10#${memory%k} / 1024 )) ;; *m) megabytes=$(( 10#${memory%m} )) ;; *g) megabytes=$(( 10#${memory%g} * 1024 )) ;; esac
  [ "$megabytes" -ge 1500 ] || { refuse "conf" "docker_memory: 1500m at least"; return 2; }
  hive="${hive_clone:-$dir/hive}"
  # What the controller's session reads: the copies the digest holds, never the files themselves.
  rm -rf "$base.seen" && mkdir "$base.seen" && cp "$work/conf" "$base.seen/conf" && { [ ! -f "$work/orders" ] || cp "$work/orders" "$base.seen/orders"; } \
    || { refuse "conf" "$base.seen could not be written"; return 2; }
  # 2. This machine: gh answers as the account, Docker answers and has room.
  login="$( { [ -z "$gh_config_dir" ] || export GH_CONFIG_DIR="$gh_config_dir"; bounded_run 60 "$gh" api --method GET user --jq .login; } 2>/dev/null)"
  [ "$(printf '%s' "$login" | tr '[:upper:]' '[:lower:]')" = "$(printf '%s' "$account" | tr '[:upper:]' '[:lower:]')" ] \
    || { refuse "account" "gh does not answer as the config's account (gh auth status; the config's gh_config_dir)"; return 2; }
  [ -z "$gh_config_dir" ] || export GH_CONFIG_DIR="$gh_config_dir"
  command -v docker > /dev/null 2>&1 || { refuse "docker" "docker is not on this PATH"; return 2; }
  bounded_run 30 docker version --format '{{.Server.Version}}' > /dev/null 2>&1 || { refuse "docker" "Docker does not answer (the person starts it)"; return 2; }
  count="$(bounded_run 30 docker ps -q 2>/dev/null | grep -c . || true)"
  if [ "$count" -ge "$max_containers" ]; then
    printf 'WAIT docker running=%s most=%s: the machine runs as many containers as the config allows: the next tick goes on\n' "$count" "$max_containers" > "$notes.out"
    beat 11; return 11
  fi
  # 3. The hive at the commit it advises, in the controller's own clone, one tick at a time.
  [ ! -L "$hive" ] || { refuse "hive" "the hive's clone is a link"; return 2; }
  lock="$dir/hive.lock" token="$$-$RANDOM$RANDOM-$(date +%s)"
  take_lock "$lock" "$token" || { refuse "lock" "another tick held $lock too long"; return 2; }
  trap 'give_lock "'"$lock"'" "'"$token"'"; rm -rf "'"$work"'"' EXIT
  if [ -d "$hive/.git" ]; then git -C "$hive" fetch --quiet origin main
  else git clone --quiet --no-checkout https://github.com/Bee-ruche/hive "$hive" && git -C "$hive" fetch --quiet origin main; fi \
    || { refuse "hive" "the hive could not be fetched"; return 2; }
  main_tip="$(git -C "$hive" rev-parse --verify --quiet 'FETCH_HEAD^{commit}')" || { refuse "hive" "the hive's main does not read"; return 2; }
  pins="$(git -C "$hive" show "$main_tip:hive/pins.json" 2>/dev/null | head -c 65536)"
  advised="$(printf '%s' "$pins" | tr -d ' \r\n\t' | grep -o -E '"advised":"[0-9a-f]{40}"' | head -n 1 | cut -d'"' -f4)"
  [[ "$advised" =~ ^[0-9a-f]{40}$ ]] && [ "$(printf '%s' "$pins" | tr -d ' \r\n\t' | grep -o -E '"advised":' | wc -l | tr -d ' ')" = 1 ] \
    || { refuse "advised" "hive/pins.json on the hive's main names no one advised commit"; return 2; }
  git -C "$hive" merge-base --is-ancestor "$advised" "$main_tip" 2>/dev/null || { refuse "advised" "the advised commit is not one of the hive's main"; return 2; }
  git -C "$hive" cat-file -e "$advised:tools/hive/controller-tick.sh" 2>/dev/null \
    || { refuse "advised" "the hive advises a commit older than its controller: the controller waits until the hive advises one that holds it"; return 2; }
  git -C "$hive" checkout --quiet --force --detach "$advised" && git -C "$hive" clean -ffdx --quiet || { refuse "hive" "the advised commit could not be checked out"; return 2; }
  refresh_lock "$lock"
  commit="$advised" image="hive-tool:$(git -C "$hive" rev-parse "$advised:tools/hive/Dockerfile" 2>/dev/null)"
  [[ "$image" =~ ^hive-tool:[0-9a-f]{40}$ ]] || { refuse "hive" "the advised commit holds no tool image"; return 2; }
  docker image inspect "$image" > /dev/null 2>&1 \
    || git -C "$hive" show "$advised:tools/hive/Dockerfile" | docker build --tag "$image" - > "$notes.build" 2>&1 \
    || { refuse "docker" "the tool image could not be built (its output: $notes.build)"; return 2; }
  give_lock "$lock" "$token"; trap 'rm -rf "'"$work"'"' EXIT
  # 4. due, with the day's items once a day.
  args="$(head -n 1 "$notes.args" 2>/dev/null)"; args="${args%$'\r'}"
  [[ -z "$args" || "$args" =~ ^(--since\ [0-9]{1,9}(\ --told\ [a-z][a-z-]{0,15}:[A-Za-z0-9._:+-]{1,80})*|--told\ [a-z][a-z-]{0,15}:[A-Za-z0-9._:+-]{1,80}(\ --told\ [a-z][a-z-]{0,15}:[A-Za-z0-9._:+-]{1,80})*)$ ]] \
    || { refuse "args" "$notes.args holds no arguments of due"; return 2; }
  today="$(date +%Y-%m-%d)" stamp="$(head -n 1 "$notes.daily" 2>/dev/null)"
  [ "$stamp" != "$today" ] && [ "$((10#$(date +%H)))" -ge "$daily_hour" ] && daily=1
  name="hive-controller-${token//[^A-Za-z0-9-]/-}"
  code=0
  run_due "$daily"
  if [ "$code" = 4 ]; then echo "the container ran out of its $seconds seconds and was killed (what it said: $notes.err)"; beat 4; return 4; fi
  next="$(grep -a '^NEXT' "$notes.out" | tail -n 1)"; next="${next#NEXT}"
  [ -z "$next" ] || printf '%s\n' "${next# }" > "$notes.args"
  case "$code" in 0|10|11) [ "$daily" = 0 ] || printf '%s\n' "$today" > "$notes.daily" ;; esac
  beat "$code"
  echo "due ended with $code: its lines are in $notes.out"
  return "$code"
}

refuse() {  # refuse WHAT HINT: the tick's own CANNOT line, in the .out the session reads, its heartbeat and its journal
  [ -n "${notes:-}" ] && printf 'CANNOT %s: %s\n' "$1" "$2" > "$notes.out"
  echo "CANNOT $1: $2"
  [ -z "${notes:-}" ] || beat 2
}

beat() {  # beat CODE: the heartbeat (one line, replaced) and the journal (one line added; a megabyte, then the one before kept as .1)
  local at; at="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
  printf 'at=%s code=%s digest=%s machine=%s hive=%s\n' "$at" "$1" "${digest:-none}" "${machine_id:-none}" "${commit:-none}" > "$notes.heartbeat.new" \
    && mv -f "$notes.heartbeat.new" "$notes.heartbeat"
  if [ -f "$notes.journal" ] && [ "$(wc -c < "$notes.journal" | tr -d ' ')" -ge "$JOURNAL_BYTES" ]; then mv -f "$notes.journal" "$notes.journal.1"; fi
  local due_lines cannot_lines
  due_lines="$(grep -a -c '^DUE ' "$notes.out" 2>/dev/null)"; cannot_lines="$(grep -a -c '^CANNOT ' "$notes.out" 2>/dev/null)"
  printf '%s code=%s due=%s cannot=%s daily=%s\n' "$at" "$1" "${due_lines:-0}" "${cannot_lines:-0}" "${daily:-0}" >> "$notes.journal"
}

bounded_run() {  # bounded_run SECONDS COMMAND…: the command, its output as it gives it, killed past SECONDS (status 124)
  local seconds_="$1" pid_ waited_=0
  shift
  "$@" < /dev/null &
  pid_=$!
  while kill -0 "$pid_" 2>/dev/null && [ "$waited_" -lt "$seconds_" ]; do sleep 1; waited_=$((waited_ + 1)); done
  if kill -0 "$pid_" 2>/dev/null; then kill "$pid_" 2>/dev/null; wait "$pid_" 2>/dev/null; return 124; fi
  wait "$pid_"
}

main "$@"; exit $?
