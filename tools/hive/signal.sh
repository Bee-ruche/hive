#!/usr/bin/env bash
# The project's signal (docs/hosting.md, "The signal: one issue, kept by the run"): one issue of the project's own
# repository, « Hive: action due », kept in step with what hive.py due says after each run, read offline from the
# project's clone. GitHub itself notifies whoever watches the repository when the issue is opened, reopened or commented
# on, and that happens here only when an item is due that the issue did not list: a person, or a routine that reads the
# issue's state with one question, wakes only then.
#
#   signal.sh since <a file>                          the ledger's lines the issue last counted, written to the file
#   signal.sh write <due's output, a file> <due's exit code>   the issue opened, kept, commented on or closed
#
# Run by .github/workflows/signal.yml alone, in a job of its own whose token may write the repository's issues and
# nothing else: « since » before due runs (with no token, in a step of its own), « write » after. It reads due's lines
# alone: each must have due's own shape (a level, an item, name=value fields of the hive's own characters, then a hint
# in printable ASCII with no backquote, « @ » or « # »), and any other line is left out: no word a member or a
# candidate wrote reaches the issue, and nothing in it mentions an account or links an issue. The issue's text puts
# them in a block of code, shown as written. What it keeps from one run to the next is in the issue's own text, on one
# line it wrote and reads back: the ledger's lines already read (the next run's --since) and the keys of the items
# listed. It fails no run: every failure is said as a warning, and the issue stays as it was.
# tools/hive/test_hive.py (TestTheSignal) runs it with a stand-in for gh.
{ builtin set +x +v +a; } 2>/dev/null
builtin unset BASH_ENV ENV CDPATH
builtin unset GH_HOST GH_REPO GH_ENTERPRISE_TOKEN GITHUB_ENTERPRISE_TOKEN  # (gh asks github.com, of this repository alone)
for imported in $(builtin compgen -A function); do builtin unset -f "$imported"; done
set -u
export LC_ALL=C
TITLE="Hive: action due"
MARK='^<!-- hive-due lines=[0-9]{1,9} keys=[A-Za-z0-9._:+ -]* -->$'  # (its length held apart: grep takes minutes on a long line under a large count)
warn() { echo "::warning::signal: $*"; exit 0; }

[[ "${REPOSITORY:-}" =~ ^[A-Za-z0-9]([A-Za-z0-9-]{0,37}[A-Za-z0-9])?/[A-Za-z0-9._-]{1,100}$ ]] || warn "REPOSITORY is not owner/name: the issue is left as it is"
gh="$(command -v gh)" || warn "gh is not on this PATH: the issue is left as it is"

api() {  # api VAR ARGS…: one question to GitHub's API by gh, its answer in VAR, or the job warns and stops (never in a $(…))
  local into="$1" got_
  shift
  got_="$("$gh" api "$@" 2>/dev/null)" || warn "GitHub's API did not answer ($1 ${2:-}): the issue is left as it is"
  printf -v "$into" '%s' "$got_"
}

# The issue: the first the run's own token opened under that title (no pull request), its number and state.
ours="[.[] | select(.title == \"$TITLE\" and (.pull_request | not) and .user.login == \"github-actions[bot]\") | \"\(.number) \(.state)\"]"
api found --method GET "repos/$REPOSITORY/issues?state=all&creator=github-actions%5Bbot%5D&sort=created&direction=asc&per_page=100" \
  --jq "$ours | first // \"\""
if [ -z "$found" ]; then  # (asked again among the newest issues, whoever made them: never a second issue made because a filter missed the first)
  api found --method GET "repos/$REPOSITORY/issues?state=all&sort=created&direction=desc&per_page=30" --jq "$ours | last // \"\""
fi
number="${found%% *}" state="${found#* }"
[ -z "$found" ] || [[ "$number" =~ ^[1-9][0-9]{0,9}$ && "$state" =~ ^(open|closed)$ ]] || warn "GitHub's answer about the issue is of a shape this script does not read"
marker=""
if [ -n "$found" ]; then
  api body --method GET "repos/$REPOSITORY/issues/$number" --jq '.body // ""'
  marker="$(printf '%s\n' "$body" | grep -E "$MARK" | head -n 1 || true)"
  [ "${#marker}" -le 4100 ] || marker=""
fi

case "${1:-}" in
  since)
    [ $# -eq 2 ] || warn "since takes one file"
    counted="${marker#*lines=}"
    counted="${counted%% *}"
    if [[ "$counted" =~ ^[0-9]{1,9}$ ]]; then printf '%s\n' "$counted" > "$2" || warn "the file could not be written"; else : > "$2" || warn "the file could not be written"; fi
    exit 0 ;;
  write) [ $# -eq 3 ] || warn "write takes due's output and due's exit code" ;;
  *) warn "it takes since <file>, or write <due's output> <due's exit code>" ;;
esac
out="$2" code="$3"
case "$code" in 0|10|11) ;; *) warn "due ended with $code, not 0, 10 or 11: the issue is left as it is (its lines are in this job's log)" ;; esac
[ -f "$out" ] && [ ! -L "$out" ] || warn "due's output is not a plain file: the issue is left as it is"

lines="" keys="" lines_read="" odd=0
while IFS= read -r said || [ -n "$said" ]; do
  if ! [[ "$said" =~ ^(DUE|HELD|WAIT|NOTE|CANNOT)\ [a-z][a-z-]{0,23}(\ [a-z_]{1,24}=[A-Za-z0-9._:+-]{1,200}){0,8}(:\ [^\`@#]{0,600})?$ ]] \
      || ! [[ "$said" =~ ^[\ -~]*$ ]]; then
    case "$said" in "DUE "*|"CANNOT "*) odd=$((odd + 1)) ;; esac  # (a line that should have counted: the issue is then left as it is)
    continue
  fi
  case "$said" in
    "NOTE read "*)
      read_=" ${said%%: *} "
      read_="${read_#* lines=}"
      lines_read="${read_%% *}" ;;
    "DUE "*)
      key=" ${said%%: *} "
      key="${key#* key=}"
      key="${key%% *}"
      if ! [[ "$key" =~ ^[a-z][a-z-]{0,15}:[A-Za-z0-9._:+-]{1,80}$ ]]; then odd=$((odd + 1)); continue; fi
      keys="$keys $key"
      lines="$lines$said"$'\n' ;;
    "WAIT "*|"CANNOT "*)
      lines="$lines$said"$'\n' ;;
  esac
done < "$out"
[[ "$lines_read" =~ ^[0-9]{1,9}$ ]] || warn "due's output says no count of the ledger's lines: the issue is left as it is"
# Fails closed: a DUE or CANNOT line of another shape than due's, or due saying something is due with no key read, never
# closes the issue as « nothing due ».
[ "$odd" = 0 ] || warn "$odd line(s) of due's output are not of the shape this script reads: the issue is left as it is (its lines are in this job's log)"
[ "$code" != 10 ] || [ -n "$keys" ] || warn "due says something is due, and no key of its was read: the issue is left as it is"
# The keys kept in the issue: themselves, or, when they would not fit the marker's line, their digest (every key is then
# new when it changes).
kept="${keys# }"
if [ "${#kept}" -gt 3500 ]; then kept="digest:$(printf '%s' "$kept" | sha256sum | cut -c1-32)"; fi
before="${marker#*keys=}"
before=" ${before% -->} "
new=""
case "$kept" in
  digest:*) [ "$before" = " $kept " ] || new="$keys" ;;
  *) for key in $keys; do
       case "$before" in *" $key "*) ;; *) new="$new $key" ;; esac
     done ;;
esac

when="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
if [ -z "$keys" ]; then
  if [ -z "$found" ] || [ "$state" != open ]; then echo "signal: nothing due, no issue open: nothing to say"; exit 0; fi
  text="Nothing is due as of $when (hive.py due, offline, after the run)."$'\n\n'"<!-- hive-due lines=$lines_read keys= -->"
  api done_ --method PATCH "repos/$REPOSITORY/issues/$number" -f "body=$text" -f state=closed
  echo "signal: nothing due: issue $number closed"
  exit 0
fi
text="What is due on this project as of $when, as hive.py due says it offline after the run (docs/architect.md, \"Working alone\"). This issue is opened, reopened or commented on when an item is due that it did not list, and closed when nothing is due. The hive's run writes it from the ledger and the project's branches alone."$'\n\n```\n'"$lines"$'```\n\n'"<!-- hive-due lines=$lines_read keys=$kept -->"
if [ "${#text}" -gt 60000 ]; then  # (GitHub holds 65536 characters at most, and would refuse the text at every run, its comment posted each time)
  text="What is due on this project as of $when: due's lines are too long for this issue, and the log of the run's signal holds them."$'\n\n'"<!-- hive-due lines=$lines_read keys=$kept -->"
fi
if [ -z "$found" ]; then
  api made --method POST "repos/$REPOSITORY/issues" -f "title=$TITLE" -f "body=$text" --jq .number
  echo "signal: issue $made opened"
  exit 0
fi
if [ -z "$new" ]; then  # (its state left as it is: a person who closed it while the same items were due is not overruled)
  api done_ --method PATCH "repos/$REPOSITORY/issues/$number" -f "body=$text"
  echo "signal: issue $number brought up to date, nothing newly due: nobody notified"
  exit 0
fi
fresh=""
while IFS= read -r said; do
  case "$said" in "DUE "*" key="*) ;; *) continue ;; esac
  key=" ${said%%: *} "
  key="${key#* key=}"
  key="${key%% *}"
  case " $new " in *" $key "*) fresh="$fresh$said"$'\n' ;; esac
done <<EOF
$lines
EOF
[ "${#fresh}" -le 50000 ] || fresh="${new:0:50000}"$'\n'  # (the keys alone)
# The comment first, then the text that lists its keys: a comment that failed leaves them unlisted, and the next run posts it
# again (as tools/hive/watchdog.sh does; a closed issue is reopened before it, which notifies too).
if [ "$state" = closed ]; then
  api done_ --method PATCH "repos/$REPOSITORY/issues/$number" -f state=open
fi
api done_ --method POST "repos/$REPOSITORY/issues/$number/comments" -f "body=Newly due as of $when:"$'\n\n```\n'"$fresh"$'```'
api done_ --method PATCH "repos/$REPOSITORY/issues/$number" -f "body=$text"
echo "signal: issue $number $( [ "$state" = closed ] && echo "reopened and " )commented on: newly due$new"
