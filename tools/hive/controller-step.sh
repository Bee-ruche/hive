#!/usr/bin/env bash
# The controller's session in plain code (docs/controller.md, "The session in plain code"): what the table of "What the
# session does for each item" asks, with no AI of its own. controller-run.sh runs it in the headless AI's place, once the
# tick ended with 10, when the machine's config says session=code:
#
#   controller-step.sh <owner/name> --digest <digest>
#
# It reads the tick's .out, .heartbeat and .seen/orders, whether the reviewer held a commit (.reviewed/) and whether the
# person released it (.released/), and, for each DUE line in the table's order, runs the one of the hive's scripts beside
# it that the row names (publish.sh, cutter.sh merge, revert.sh, role.sh), or tells the person. A role is still a headless
# AI, run by role.sh, whose one line of fixed fields is all that is read here.
# Everything it reads is data: a value goes into a command only once it has its own shape (a commit, a task's id, a
# word of a list), never a hint's text; a line that does not read is told, never guessed.
#
# Its standard output is a session's: one sentence for the person where the table keeps one, then the line JOURNAL
# <key> <word>; ... (or JOURNAL none), the last, which controller-run.sh holds to its shape and to the DUE lines as it does
# an AI's. It writes no file but its scripts' errors, in the session's own folder. Exit code 0; 2, with no JOURNAL line,
# when it could not read what it needs. tools/hive/test_hive.py (TestTheControllerStep) runs it on controller-fixtures/.
#
# bash reads a script as it runs it, and a tick may check another commit out over this file meanwhile: all of it is in
# functions, main's last, read whole before it runs.
{ builtin set +x +v +a; } 2>/dev/null
builtin unset BASH_ENV ENV CDPATH
for imported in $(builtin compgen -A function); do builtin unset -f "$imported"; done

WORDS_MOST=19      # past them nothing more is begun (the next tick goes on), but the day's report: controller-run.sh holds the
                   # first 20 items of a JOURNAL line, and the report is on a day's tick alone
ROLE_START=600     # no role is begun once the session has run so long, in seconds. A guard, no promise of its whole time:
                   # controller-run.sh stops the session at 2700, a role's AI may take 1800, and what role.sh makes ready
                   # before it (the clone, the notes, cutter.sh read) has bounds of its own; a role stopped so is begun again
# The table's items, in its order of precedence
KINDS="cut cut-pull tick accept publish sync backlog stuck released pin doctor measure plan-complete stale trouble run-failed lost bot-push force-push grace judge-behind"
SHA='^[0-9a-f]{40}$'
TASK='^[a-z0-9][a-z0-9-]{0,40}-[0-9]{4,6}$'  # (role.sh's own)

stop() { echo "controller-step.sh: $1" >&2; exit 2; }
tell() {  # tell SENTENCE: one line for the person, printable ASCII, 480 characters at most (controller-run.sh keeps 500);
  # its newline is given here: macOS's cut, unlike GNU's, adds none, and the JOURNAL line would go on the same one, unread
  printf '%s\n' "$(printf '%s' "$1" | tr -c '\40-\176' '?' | cut -c1-480)"
}
word() {  # word WORD: what was done of the item, for the JOURNAL line
  SAID="$SAID${SAID:+; }$KEY $1"
  COUNT=$((COUNT + 1))
}
field() {  # field NAME PATTERN: FIELD, that field of the DUE line where it has the pattern (status 1, and empty, where not)
  local wanted=" $1="
  FIELD=""
  case "$HEAD " in *"$wanted"*) FIELD="${HEAD#*"$wanted"}"; FIELD="${FIELD%% *}" ;; esac
  [[ "$FIELD" =~ $2 ]] || { FIELD=""; return 1; }
}
order() { printf '%s\n' "$ORDERS" | sed -n "s/^$1=//p" | head -n 1; }  # order NAME: its value, as the tick read it

# step SCRIPT ARGUMENT…: one of the hive's scripts, beside this one, alone and with no input; WORD, the first word of the
# line it answers, where its exit code is that word's own (docs/controller.md, "What the tools answer"), or FAILED for
# anything else; ANSWER, that line as the person is told of it: the script, its word, its state, pull request and held commit,
# and the hive's own hint.
step() {
  local script="$1" said code last state="" one shape
  shift
  said="$(bash "$HERE/$script" "$@" < /dev/null 2> "$ERRORS")"; code=$?
  last="$(printf '%s\n' "$said" | tr -d '\r' | grep -a -v '^[[:space:]]*$' | tail -n 1)"
  WORD="${last%% *}" ANSWER=""
  for shape in 'state=[a-z-]{1,40}' 'pr=[0-9]{1,10}' 'held=[0-9a-f]{40}'; do
    one=" ($shape)[ :]"
    [[ ! "${last%%: *}:" =~ $one ]] || state="$state ${BASH_REMATCH[1]}"
  done
  case "$WORD:$code" in
    OPENED:0|MERGED:0|DONE:0|READY:10|PERSON:10|CLOSED:10|WAIT:11) ANSWER="$script $WORD$state" ;;
    REFUSED:*|CANNOT:*) ANSWER="$script $WORD$state" WORD=FAILED ;;
    *) ANSWER="$script gave no answer that reads (exit code $code)" WORD=FAILED last="" ;;
  esac
  case "$last" in *": "*) ANSWER="$ANSWER (${last#*: })" ;; esac
  # (no line, or one that does not read: what it said on its errors is kept with the session's own, for the person)
  [ -n "$last" ] || head -c 2000 "$ERRORS" >&2
}

# role ROLE ARGUMENT…: that role by role.sh; ROLE, its line's fields after the role's name (status 0); CANNOT (its answer
# does not read, or it could not be made); WAIT: its AI failed, and controller-run.sh, which reads role.sh's own mark, waits
# and tells the person; or LATER, not begun, the item left with no word for a next session: too late in this one, or the
# roles wait since their AI last failed (HIVE_CONTROLLER_ROLES_HELD, controller-run.sh's word)
role() {
  local said code last
  ROLE=LATER
  [ -z "${HIVE_CONTROLLER_ROLES_HELD:-}" ] || return 1
  [ $(( $(date +%s) - BEGAN )) -lt "$ROLE_START" ] || return 1
  said="$(bash "$HERE/role.sh" "$@" < /dev/null 2> "$ERRORS")"; code=$?
  last="$(printf '%s\n' "$said" | tr -d '\r' | grep -a -v '^[[:space:]]*$' | tail -n 1)"
  case "$code:$last" in
    "0:ROLE $1 "*) ROLE="${last#ROLE "$1" }"; return 0 ;;
    "11:WAIT role $1:"*) ROLE=WAIT ;;
    "2:CANNOT role pin-reader: the project's pin has moved to --to or past it"*) ROLE=MOVED ;;  # (role.sh's own words, before any AI)
    *) ROLE=CANNOT ;;
  esac
  return 1
}

stepped() {  # stepped OPENED-WORD MERGED-WORD: what a step of publish.sh or cutter.sh merge makes of its item
  case "$WORD" in
    OPENED) word "$1" ;;
    MERGED) word "$2" ;;
    CLOSED) word closed ;;
    PERSON) tell "$WHAT waits for you: $ANSWER."; behind; word told ;;
    FAILED) tell "$WHAT could not go on: $ANSWER."; word failed ;;
    *) word none ;;  # (DONE, WAIT, and READY, which the next tick merges)
  esac
}
hint() { [ -z "$HINT" ] || printf ' The hive says: %s' "$HINT"; }
told() { tell "$1$(hint)"; word told; }  # told SENTENCE: an item that waits on the person, with the DUE line's own words
told_whole() {  # told_whole SENTENCE: the same, the hive's own words to their end, a line or more (tell cuts a line)
  local rest="$HINT" piece
  tell "$1 The hive says:"
  for _ in 1 2 3 4; do
    piece="${rest:0:480}"
    [ "${#rest}" -le 480 ] || piece="${piece% *}"
    [ -z "$piece" ] || tell "$piece"
    rest="${rest#"$piece"}" rest="${rest# }"
  done
  word told
}

checked() {  # checked COMMIT: CHECK, this tick's word of the private check on it (pass, fail, cannot, or none), and WHY, its NOTE line's reason and words
  local line
  CHECK=none WHY="the private check has no word on it (none in the machine's config?)"
  line="$(printf '%s\n' "$OUT" | grep -a -E "^NOTE check commit=$1 result=(pass|fail|cannot) reason=[a-z0-9-]{1,40}(:|\$)" | tail -n 1)"
  [[ "$line" =~ \ result=([a-z]+)\ reason=([a-z0-9-]+) ]] || return 0
  CHECK="${BASH_REMATCH[1]}" WHY="${BASH_REMATCH[2]}"
}

prove() {  # a check its self-test has not proven: the command the NOTE line gives, whole and alone on its line, for the person's own
  # terminal; and one that did not end in its time: what gives it longer
  if [ "$WHY" = out-of-time ]; then
    tell "It did not end in its time. To give it longer, in your own terminal: bash ~/.hive/controller/hive/tools/hive/controller.sh install $PROJECT tick_timeout=<seconds, 3600 at most>. Where that is not enough: docs/controller.md, \"The private check, run by the tick\""
    return 0
  fi
  [ "$WHY" = not-proven ] || return 0
  local command
  command="$(printf '%s\n' "$OUT" | grep -a '^NOTE check .* reason=not-proven: ' | grep -a -o -E 'bash ~/[.]hive/controller/hive/tools/hive/controller[.]sh install [A-Za-z0-9._/-]{1,140} (--private-check <the new file> )?--self-test [0-9a-f]{40} [0-9a-f]{40}' | tail -n 1)"
  [ -n "$command" ] || return 0
  case "$command" in
    *" --private-check "*)  # (a check that names no self-test: this line's command alone would end in an error on it)
      tell "The private check does not name --self-test (older than the hive's skeleton, or written by hand), so nothing can prove it: have your AI assistant give it one in another file, as tools/hive/private-check.sh has (docs/controller.md, \"The private check, run by the tick\"). Then, in your own terminal:"
      tell "$command" ;;
    *) tell "Its self-test must prove it first, in your own terminal: $command" ;;
  esac
}

released() {  # released COMMIT: the person read it and released it (controller.sh release: a plain file of its name, no link)
  [ -d "$BASE.released" ] && [ ! -L "$BASE.released" ] && [ -f "$BASE.released/$1" ] && [ ! -L "$BASE.released/$1" ]
}

behind() {  # those a part leaves behind it (waiting=, docs/controller.md, "More than one check can do"): none is published before it
  local all
  field waiting '^[1-9][0-9]{0,5}$' || return 0
  all="$FIELD"
  field pending '^[1-9][0-9]{0,5}$' && [ "$all" -gt "$FIELD" ] || return 0
  tell "$((all - FIELD)) newer acceptances wait behind that one: none is published before it."
}

held() {  # held COMMIT REASON: the reviewer said fail on it: the person reads it, and releases it or not
  tell "$WHAT is held: the reviewer said fail ($2) on commit $1. Read the commit, then release it, in your own terminal: bash ~/.hive/controller/hive/tools/hive/controller.sh release $PROJECT $1"; behind; word told
}

cut_item() {  # the cut's pull request
  local merge=""
  [ "$(order cut)" != yes ] || merge=--merge
  step cutter.sh merge --project "$PROJECT" $merge
  # (READY: with --merge, a merge it would not make; without, the orders' « cut » no: the person's either way. CLOSED under
  # « cut » no: no cutter cuts again, so the person is told)
  if [ "$WORD" = READY ]; then tell "$WHAT is ready to merge: $ANSWER."; word told; return; fi
  [ "$WORD" != CLOSED ] || [ -n "$merge" ] || tell "$WHAT is closed, and the orders say cut no: $ANSWER."
  stepped opened merged
}

cut_pull_item() {  # the cut's pull request as GitHub shows it
  local own=""
  ! field commit "$SHA" || own="$(printf '%s\n' "$OUT" | grep -a -E "^(DUE|HELD|WAIT) cut key=[^ ]+ pr=[^ ]+ commit=$FIELD( |$)" | head -n 1)"
  ! field state '^foreign$' || own=""
  # (the one this home opened is the tick's own item « cut »: due, it was stepped just now, and this one waits with no word.
  # Told of, or waited for, it is stepped again once it is ready, as a check run again makes it; in another state, its item said it)
  case "$own" in
    DUE\ *) ;;
    "") told "${HEAD#DUE } needs your look." ;;
    *) if field state '^ready$'; then cut_item; else word told; fi ;;
  esac
}

accept_item() {
  local commit pending reason
  field commit "$SHA" || { told "$WHAT: its line does not read."; return; }
  commit="$FIELD"
  if [ "$(order publish)" != yes ]; then told "$WHAT waits: the orders say publish no."; return; fi
  # (released by the person: their reading stands for the check's word and the reviewer's, as publish.sh takes it, whose
  # own gates all hold; asked again, the check's fail would call for a revert, and the reviewer's hold answers CANNOT)
  if released "$commit"; then step publish.sh --project "$PROJECT" --sha "$commit"; stepped opened published; return; fi
  [ "$SAME_DIGEST" = 1 ] || return 0  # (no word of the check's is this tick's: the next tick's session reads its own)
  checked "$commit"
  case "$CHECK" in
    pass)
      # (held at an earlier session, and asked for again since (controller.sh retry, or the release of another commit): held
      # still, and told so; role.sh, which reads no held commit twice, would answer CANNOT)
      reason=""; [ ! -f "$BASE.reviewed/$commit" ] || IFS= read -r reason < "$BASE.reviewed/$commit"
      if [[ "$reason" =~ ^fail\ ([a-z-]{1,40})$ ]]; then held "$commit" "${BASH_REMATCH[1]}"; return; fi
      if role reviewer --project "$PROJECT" --commit "$commit"; then
        if [[ ! "$ROLE" =~ ^commit=$commit\ verdict=(pass|fail|cannot)\ reason=([a-z-]{1,40})$ ]]; then ROLE=CANNOT
        else
          reason="${BASH_REMATCH[2]}"
          case "${BASH_REMATCH[1]}" in
            pass) step publish.sh --project "$PROJECT" --sha "$commit"; stepped opened published ;;
            fail) held "$commit" "$reason" ;;
            cannot) tell "$WHAT is not published: the reviewer could not judge commit $commit ($reason)."; behind; word failed ;;
          esac
          return
        fi
      fi
      [ "$ROLE" != CANNOT ] || { tell "$WHAT is not published: the reviewer's answer on commit $commit could not be read (role.sh CANNOT)."; word failed; } ;;
    fail)
      if [ "$(order revert)" = yes ] && field pending '^1$'; then
        step revert.sh --project "$PROJECT" --sha "$commit"
        case "$WORD" in
          WAIT) ;;  # (no word: the next tick's session runs it again)
          FAILED) tell "$WHAT FAILED the private check ($WHY), and its revert could not be made: $ANSWER."; word failed ;;
          *) tell "$WHAT FAILED the private check ($WHY) on commit $commit: $ANSWER. Merge the revert's pull request where it opened one, then cut the task again."; behind; word told ;;
        esac
      else
        tell "$WHAT FAILED the private check ($WHY) on commit $commit, and nothing is reverted (the orders say revert no, or older acceptances wait with it): read it, and revert what must be."; behind; word told
      fi ;;
    cannot) tell "$WHAT is not published: the private check could not judge commit $commit ($WHY)."; prove; behind; word told ;;
    *) tell "$WHAT is not published: $WHY."; word told ;;
  esac
}

publish_item() {
  local commit state
  if [ "$(order publish)" != yes ]; then told "$WHAT waits: the orders say publish no."; return; fi
  field state '^[a-z-]{1,40}$'; state="$FIELD"
  field commit "$SHA" || state=unread; commit="$FIELD"
  case "$state" in
    ready)
      # (the tick checks it again where the published tip moved since its pass: a fail or a cannot is the person's to know,
      # which publish.sh, holding no pass, would only call unchecked)
      if [ "$SAME_DIGEST" = 1 ] && ! released "$commit"; then
        checked "$commit"
        case "$CHECK" in
          fail|cannot) tell "$WHAT is not merged: the private check's word on commit $commit, against the published branch as it is now, is $CHECK ($WHY)."; prove
            # (not where the tick tries again by itself, a trouble of Docker's say, or where the self-test is what it waits for)
            [ "$CHECK" != fail ] && [ "$WHY" != out-of-time ] || tell "To have it merged as it is, read that commit, then release it, in your own terminal: bash ~/.hive/controller/hive/tools/hive/controller.sh release $PROJECT $commit"
            word told; return ;;
        esac
      fi
      step publish.sh --project "$PROJECT" --sha "$commit" --merge; stepped opened published ;;
    no-pr)
      if released "$commit"; then step publish.sh --project "$PROJECT" --sha "$commit"; stepped opened published; return; fi
      [ "$SAME_DIGEST" = 1 ] || return 0
      checked "$commit"
      if [ "$CHECK" = pass ]; then step publish.sh --project "$PROJECT" --sha "$commit"; stepped opened published
      else tell "$WHAT has no pull request, and none is opened: the private check's word on commit $commit is $CHECK ($WHY)."; prove; word told; fi ;;
    *) told "$WHAT waits for you." ;;
  esac
}

sync_item() {
  if [ "$(order publish)" != yes ]; then told "$WHAT waits: the orders say publish no."; return; fi
  if ! field state '^.'; then step publish.sh --project "$PROJECT"; stepped opened merged
  elif [ "$FIELD" = ready ]; then step publish.sh --project "$PROJECT" --merge; stepped opened merged
  else told "$WHAT waits for you."; fi
}

cutter_item() {  # backlog, stuck, released
  local item=backlog cross regressions
  case "$KIND" in
    released) [ "$(order recut_released)" = yes ] || { told "$WHAT was given back by its members: cut it again or close it, as you decide."; return; } ;;
    *) [ "$(order cut)" = yes ] || { told "$WHAT waits: the orders say cut no."; return; } ;;
  esac
  if [ "$KIND" != backlog ]; then
    field task "$TASK" || { told "$WHAT: its task's id does not read."; return; }
    item="$FIELD"
  fi
  # (no line the cutter may publish: the architect's word, or the plan's own lines to mend; no AI is woken for it)
  if [ "$KIND" = backlog ] && field cut '^0$'; then told_whole "${HEAD#DUE } needs your look."; return; fi
  # (one cut at a time: while a cut's pull request stands, or once this session opened one, the item waits, with no word)
  [ "$CUT_STANDS" = 0 ] || return 0
  cross="$(order records_cross)" regressions="$(order regressions)"
  if role cutter --project "$PROJECT" --item "$item" --records-cross "$cross" --regressions "$regressions" \
    && [[ "$ROLE" =~ ^outcome=(opened|nothing|refused|cannot)\ pr=([0-9]{1,10}|null)\ codes=([a-z,-]{1,200})$ ]]; then
    case "${BASH_REMATCH[1]}" in
      opened) CUT_STANDS=1; word cut ;;
      cannot) tell "$WHAT: the cutter could not cut (${BASH_REMATCH[3]})."; word failed ;;
      *) tell "$WHAT: the cutter opened no cut: ${BASH_REMATCH[1]} (${BASH_REMATCH[3]})."; word told ;;
    esac
  else
    case "$ROLE" in WAIT|LATER) ;; *) tell "$WHAT: the cutter's turn failed (role.sh CANNOT; controller.sh show says why). If it had begun to publish, look at the project's pull requests."; word failed ;; esac
  fi
}

pin_item() {
  local from to why pin
  pin="$(order pin)"
  field pin "$SHA"; from="$FIELD"
  field to "$SHA"; to="$FIELD"
  field why '^(advised|judge|old|hole|offmain)$'; why="$FIELD"
  # (no commit to read up to, a judge version of the project's to retire: its entry is in the hive's own words)
  if [ -z "$to" ] && field judge '^[0-9a-f]{12}$'; then told_whole "$WHAT needs your look, a judge version to retire."; return; fi
  if [ -z "$from" ] || [ -z "$to" ] || [ -z "$why" ]; then told "$WHAT needs your look: the pin reader was not run, its line naming no two commits to read."; return; fi
  if role pin-reader --project "$PROJECT" --from "$from" --to "$to" --why "$why" --pin "$pin" \
    && [[ "$ROLE" =~ ^from=$from\ to=$to\ verdict=(safe|concern)\ reasons=([a-z,-]{1,200})\ pr=null$ ]]; then
    tell "A newer commit of the hive for the project's pin ($why): the pin reader read $from to $to and says ${BASH_REMATCH[1]} (${BASH_REMATCH[2]})."
    [ "$pin:$why:${BASH_REMATCH[1]}" != yes:advised:safe ] \
      || tell "The pin is ready to take, by a pull request you open and merge: every 'uses:' line of .github/workflows/ that names the hive, the judge check's 'ref:', and the watchdog's 'COMMIT:' where there is one, moved together to $to."
    word told
  else
    case "$ROLE" in
      WAIT|LATER) ;;
      MOVED) tell "$WHAT: the project's pin was moved there meanwhile: nothing is left to do."; word told ;;
      *) tell "$WHAT: the pin reader's answer could not be read (role.sh CANNOT)."; word failed ;;
    esac
  fi
}

report_item() {  # the day's report: the journal since the last one, and what waits on the person
  local file held
  if [ "$(order report)" != daily ]; then word told; return; fi
  for file in "$BASE.journal.1" "$BASE.journal"; do [ ! -f "$file" ] || [ -L "$file" ] || cat "$file"; done \
    | awk -v project="$PROJECT" '
      function note(list, entry) { return list (list == "" ? "" : "; ") entry }
      $2 ~ /^code=[0-9]+$/ { ticks++; next }
      # (controller-run.sh writes it after that session\047s own line: that of the session that told the last report is said here)
      $2 == "run" && $3 == "(a" && $4 == "role\047s" && $5 == "AI" && $6 ~ /^failed:?$/ { roles++; next }
      $2 == "session" {
        sub(/ \[not held: .*/, "")
        # (the session that told the last report: what it did itself came after that report was made, and is said here)
        if ($0 ~ / report:[0-9A-Za-z:.-]+ told(;|$)/) { ticks = failed = more = roles = 0; woke = -1; did = ""; last = substr($1, 1, 10) }
        woke++
        sub(/^[^ ]+ session /, "")
        if (substr($0, 1, 1) == "(") { failed++; next }
        n = split($0, parts, /; */)
        for (i = 1; i <= n; i++) if (parts[i] ~ /^[a-z][a-z-]*:[A-Za-z0-9._:+-]+ (published|merged|opened|cut|closed|reverted|failed)$/) {
          if (length(did) < 300) did = note(did, parts[i]); else more++
        }
      }
      END {
        printf "%s on %s: %d ticks, %d of them woke the controller%s.\n", (last == "" ? "So far" : "Since the report of " last), project, ticks, woke,
          (failed ? ", " failed " of these sessions ended in error or told nothing that reads" : "")
        if (roles) printf "The AI of a role failed %d time%s: its item waits, and is tried again by itself, unless it is said failed below (controller.sh show).\n", roles, (roles > 1 ? "s" : "")
        printf "It did: %s%s.\n", (did == "" ? "nothing" : did), (more ? "; and " more " more (controller.sh show)" : "")
      }' | tr -c '\n\40-\176' '?' | cut -c1-480
  held="$(printf '%s\n' "$OUT" | grep -a -E '^HELD [a-z-]+ key=' | sed 's/: .*$//; s/^HELD /  /')"
  if [ -z "$held" ]; then echo "Waiting for you: nothing but what is said above, if anything."
  else
    echo "Waiting for you, told already:"
    printf '%s\n' "$held" | head -n 30 | tr -c '\n\40-\176' '?' | cut -c1-300
    [ "$(printf '%s\n' "$held" | wc -l)" -le 30 ] || echo "  and more (controller.sh show)"
  fi
  word told
}

item() {  # item LINE: one DUE line, KIND and KEY its own, taken through its row
  HEAD="${1%%: *}" HINT=""
  [ "$HEAD" = "$1" ] || HINT="${1#*: }"
  WHAT="The item $KEY"
  ! field task "$TASK" || WHAT="The item $KEY (task $FIELD)"
  case "$KIND" in
    cut) cut_item ;;
    tick) tell "The controller's last ticks failed: $(printf '%s\n' "$OUT" | grep -a -E '^(CANNOT|WAIT) ' | head -n 1)"; word told ;;
    accept) accept_item ;;
    publish) publish_item ;;
    sync) sync_item ;;
    backlog|stuck|released) cutter_item ;;
    pin) pin_item ;;
    measure) if [ "$(order measure)" = no ]; then word told
      else tell "The project's tip has moved far enough to measure it again: hive.py measure, on a Linux machine with Docker (${HEAD#DUE measure key=* })."; word told; fi ;;
    report) report_item ;;
    cut-pull) cut_pull_item ;;
    judge-behind) told_whole "${HEAD#DUE } needs your look." ;;  # (its words are what the person may do, in order: none cut)
    # (doctor, plan-complete, stale, trouble, run-failed, lost, bot-push, force-push, grace, and any item this version does not know)
    *) told "${HEAD#DUE } needs your look." ;;
  esac
}

main() {
  set -u
  export LC_ALL=C
  umask 077
  local digest="" kind line rest lower
  BEGAN="$(date +%s)" SAID="" COUNT=0 CUT_STANDS=0 SAME_DIGEST=0
  PROJECT="${1:-}"
  [[ "$PROJECT" =~ ^[A-Za-z0-9]([A-Za-z0-9-]{0,37}[A-Za-z0-9])?/[A-Za-z0-9._-]{1,100}$ && ! "$PROJECT" =~ /\.+$ ]] || stop "controller-step.sh <owner/name> --digest <digest>"
  [ $# -eq 3 ] && [ "$2" = --digest ] && digest="$3"
  [[ "$digest" =~ ^[0-9a-f]{64}$ ]] || stop "--digest takes the digest controller.sh digest prints (64 hexadecimal digits)"
  HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" 2>/dev/null && pwd -P)" || stop "the folder of this script cannot be found"
  lower="$(printf '%s' "$PROJECT" | tr '[:upper:]' '[:lower:]')"
  BASE="${HOME:-}/.hive/controller/${lower/\//__}"
  [ -d "$BASE.session-work" ] && [ ! -L "$BASE.session-work" ] || stop "no $BASE.session-work (controller-run.sh makes it)"
  ERRORS="$BASE.session-work/step-errors"
  rm -f "$ERRORS"
  # (each read once, now: a tick that runs meanwhile rewrites them by a rename)
  [ -f "$BASE.out" ] && [ ! -L "$BASE.out" ] || stop "no $BASE.out: the tick writes it"
  OUT="$(head -c 1048576 "$BASE.out" | tr -d '\r\000')"
  # (the orders: none are read at a tick that failed before it read any, and the item « tick » needs none: each then reads as
  # empty, which is no « yes » anywhere)
  ORDERS=""
  [ ! -f "$BASE.seen/orders" ] || [ -L "$BASE.seen/orders" ] || [ -L "$BASE.seen" ] \
    || ORDERS="$(head -c 4096 "$BASE.seen/orders" | grep -a -E '^[a-z_]{1,32}=[a-z0-9]{1,8}$')"
  # (paused: nothing but the item « tick »: a tick that fails reads no orders, and these may be an older tick's, lifted since)
  [ "$(order paused)" != yes ] || OUT="$(printf '%s\n' "$OUT" | grep -a -E '^(DUE tick|CANNOT|WAIT) ')"
  # (the private check's word is this tick's only where the last tick held the files to this very digest)
  [ -L "$BASE.heartbeat" ] || [[ " $(head -n 1 "$BASE.heartbeat" 2>/dev/null) " != *" digest=$digest "* ]] || SAME_DIGEST=1

  # (a cut's pull request that stands, this home's or another's, told or waited for or due: no other is asked of the cutter)
  ! printf '%s\n' "$OUT" | grep -a -q -E '^(DUE|HELD|WAIT) cut(-pull)? ' || CUT_STANDS=1
  for kind in $KINDS other report; do
    while IFS= read -r line; do
      [ "$COUNT" -lt "$WORDS_MOST" ] || [ "$kind" = report ] || break
      [[ "$line" =~ ^DUE\ ([a-z][a-z-]{0,31})\ key=([a-z][a-z-]{0,15}:[A-Za-z0-9._:+-]{1,80})(\ |$) ]] || continue
      KIND="${BASH_REMATCH[1]}" KEY="${BASH_REMATCH[2]}"
      KEY="${KEY%:}"  # (a line with no field after its key: its « : », which a key may hold, is the line's)
      if [ "$kind" = other ]; then
        case " $KINDS report " in *" $KIND "*) continue ;; esac
      elif [ "$KIND" != "$kind" ]; then
        continue
      fi
      item "$line" < /dev/null
    done <<< "$OUT"
  done
  # (what the tick could not read all day is said as not seen, never as fine; it has no key, and wakes no one by itself)
  while IFS= read -r line; do
    [ -z "$line" ] || tell "Not seen today: ${line#NOTE }"
  done <<< "$(printf '%s\n' "$OUT" | grep -a -E '^NOTE (doctor|measure) .*\(not read all day' | head -n 4)"
  rm -f "$ERRORS"
  printf 'JOURNAL %s\n' "${SAID:-none}"
}

main "$@"; exit
