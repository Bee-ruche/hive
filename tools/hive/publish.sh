#!/usr/bin/env bash
# The architect's one step of a publication (docs/architect.md, "Working alone"): each call does the next step that is
# due, then ends, and the next call (the routine's next tick) does the one after. It never waits (but with --wait).
#
#   publish.sh --project <owner/name> --sha <commit> [--merge [--wait <minutes>]] [--own] [--workflow <file>]
#   publish.sh --project <owner/name> [--merge [--wait <minutes>]] [--workflow <file>]    (the published branch brought to the hive's alone)
#   publish.sh --project <owner/name> --look <n> --sha <its head> [--wait <minutes>] [--workflow <file>]    (reads alone)
#
# With --sha, the commit of the hive's branch the architect's private check passed (never one this script picks):
#   1. no pull request yet: it makes the branch publish/<sha> at that commit, and opens its pull request to the
#      published branch;
#   2. its pull request open: with --merge alone, it merges it plainly (a merge commit) at that very commit, once its
#      checks are green, it is mergeable, and no run of the caller's workflow plans, records, judges or writes (the
#      window, read again right before the merge), then deletes the branch; else it says what it waits for, or why a
#      person looks;
#   3. the commit published: the published branch brought into the hive's, by a pull request from the published branch
#      itself, opened, then merged as in 2 (with --merge; where the controller runs the project here, only while its
#      orders, read live right before the merge, say publish yes and paused no);
#   4. both done: DONE.
# --own: the publication's pull request says the architect is also the member whose work it publishes (the owner as its
# own bee).
# --look: another pull request of the project, one the architect or their session merges by a command of their own (the charter's, say):
# whether it can be merged now at that head, its checks green, mergeable, and no run writing. It reads and says READY, WAIT or
# PERSON: it opens, merges and deletes nothing, --merge refused with it. Never for the published branch brought
# to the hive's: its head is a commit the hive's own runs hold their jobs on, and its next step is this script's, without --sha.
# --wait, with --look or --merge: with it alone does this script wait: it is called again every 45 seconds while the answer
# is WAIT, that many minutes at most (1 to 120), and the last answer is its own. With --merge it goes on after OPENED too (its
# line printed first, the last answer's after it): one call then opens the pull request, waits for its checks and for the moment no run writes, and merges
# it; it ends there, or at DONE publish where that commit is published already (GitHub's answer lost, a person's merge), and the
# next step is another call: under --wait, a call with --sha never goes on to the published branch's own. It ends too where a person
# acts (state=person). Each call asks nothing more of GitHub once the one that waits, or the shell
# it was started from, is gone: stopped, it merges nothing later (so it is never started with « & » from a shell that ends).
# Never under the controller's session: its ticks are what comes again.
# A publication whose files include .github/, hive/project.json or hive/controller.json is never merged here: the person
# merges it. The published branch brought into the hive's is, whatever it carries: its head is the published branch itself, at
# the commit merged, so it brings nothing the published branch does not hold (the person's own changes there included).
# Nor is one a person closed: no other is opened for the same commit. Nor is anything while another pull request
# from publish/<sha> is open: a person looks at it (PERSON state=foreign, its number alone). Its checks are the runs the
# account gh answers as started for it. The routine's own pull requests are those that account opened: another account's
# from the published branch into the hive's, or from hive-pr/sync, is a person's too (PERSON sync state=foreign). A merge
# commit's title and message are this script's own.
#
# It needs bash (3.2 or later: Git Bash on Windows, macOS, Linux), and gh signed in as the architect's account (gh reads
# its own token: this script reads none, prints none, and passes none to anything). It asks GitHub's API alone: no
# clone, nothing checked out. Every value it puts in a question, or prints, is checked first (commit ids, numbers,
# branch names of a fixed shape); no pull request's title or text is read.
#
# One line on its standard output, « <WORD> <publish|sync|look> name=value…: what next », and its exit code:
#   0  OPENED, MERGED (a step done), DONE (nothing left);
#   10 READY (green, mergeable, the window open: call again with --merge; of --look: merge it now), PERSON (a person decides: why in state=);
#   11 WAIT (checks running, mergeability not computed, the window closed, GitHub not answering: call again at the next tick;
#      with --wait, its minutes ended, an OPENED line printed before it or not);
#   2  REFUSED (a --sha the hive's branch does not hold, a command line it does not read) or CANNOT (GitHub refused a question).
# tools/hive/test_hive.py (TestThePublishStep) runs it with a stand-in for gh.
# Nothing of the caller's shell traces, exports or stands in for a program here (as tools/hive/local.sh): no xtrace or
# verbose, no allexport, no function brought in from the environment under a program's name.
{ builtin set +x +v +a; } 2>/dev/null
builtin unset BASH_ENV ENV CDPATH  # (not BASH_XTRACEFD: unsetting it closes the descriptor it names, stdout itself if 1)
# gh asks github.com, of the project named here: no host, repository or other token taken from the caller's environment.
builtin unset GH_HOST GH_REPO GH_ENTERPRISE_TOKEN GITHUB_ENTERPRISE_TOKEN
for imported in $(builtin compgen -A function); do builtin unset -f "$imported"; done
set -u
export LC_ALL=C

line() {  # line WORD ITEM "name=value…" "hint" CODE: the one line, then the exit code
  printf '%s %s%s: %s\n' "$1" "$2" "${3:+ $3}" "$4"
  exit "$5"
}
refused() { line REFUSED publish "" "$1" 2; }
# The orders the gate reads, from hive/controller.json as GitHub gives it (base64): « <publish> <paused> », each its
# default where the file does not name it, only for a file hive.py orders takes whole (controller_orders: CONTROLLER_ORDERS'
# keys and values, alarm_hours a whole number within CONTROLLER_ALARM (no zero first), CONTROLLER_BYTES at most, the object
# first (no byte order mark), no key said twice: the
# keys GitHub's text names counted against the object's, as no value of a known order holds a quote or a colon);
# « invalid » for anything else. TestThePublishStep holds its lists to hive.py's.
ORDERS_JQ='try ((.content | gsub("\n"; "") | @base64d) as $t | ($t | fromjson) as $o | {"publish": ["yes", "no"], "revert": ["yes", "no"], "cut": ["yes", "no"], "recut_released": ["ask", "yes"], "records_cross": ["yes", "no"], "regressions": ["yes", "no"], "pin": ["ask", "yes"], "measure": ["ask", "no"], "report": ["daily", "off"], "paused": ["no", "yes"]} as $v | [1, 168, 65536] as $alarm
  | if ($t | utf8bytelength) > $alarm[2] or ($o | type) != "object" or ($t | test("^[ \\t\\r\\n]*\\{") | not) then "invalid"
    elif ([$t | scan("\"(?:[^\"\\\\]|\\\\.)*\"\\s*:")] | length) != ($o | keys | length) then "invalid"
    elif any($o | to_entries[]; .key != "alarm_hours" and (.value as $x | ($v[.key] // []) | any(. == $x) | not)) then "invalid"
    elif ($o | has("alarm_hours")) and (($o.alarm_hours | type) != "number" or $o.alarm_hours < $alarm[0] or $o.alarm_hours > $alarm[1]
         or ($t | test("\"alarm_hours\"\\s*:\\s*[1-9][0-9]*\\s*[,}]") | not)) then "invalid"
    else [(if ($o | has("publish")) then $o.publish else "yes" end), (if ($o | has("paused")) then $o.paused else "no" end)] | join(" ") end) catch "invalid"'

project="" sha="" merge=0 own=0 look="" wait_="" workflow="hive.yml"
while [ $# -gt 0 ]; do
  case "$1" in
    --project) [ $# -ge 2 ] || refused "--project needs owner/name"; project="$2"; shift 2 ;;
    --sha) [ -n "${2:-}" ] || refused "--sha needs the commit the private check passed"; sha="$2"; shift 2 ;;
    --merge) merge=1; shift ;;
    --own) own=1; shift ;;
    --look) [ -n "${2:-}" ] || refused "--look needs the pull request's number"; look="$2"; shift 2 ;;
    --wait) [ -n "${2:-}" ] || refused "--wait needs a number of minutes"; wait_="$2"; shift 2 ;;
    --workflow) [ $# -ge 2 ] || refused "--workflow needs the caller's file name"; workflow="$2"; shift 2 ;;
    *) refused "a word this script does not read (publish.sh --project <owner/name> [--sha <commit>] [--merge] [--own] [--look <n>] [--wait <minutes>] [--workflow <file>])" ;;
  esac
done
[[ "$project" =~ ^[A-Za-z0-9]([A-Za-z0-9-]{0,37}[A-Za-z0-9])?/[A-Za-z0-9._-]{1,100}$ && ! "$project" =~ \.git$ ]] \
  || refused "--project: the project's repository on GitHub, owner/name"
[ -z "$sha" ] || [[ "$sha" =~ ^[0-9a-f]{40}$ ]] || refused "--sha: a commit's full id, forty lower-case hexadecimal digits"
[[ "$workflow" =~ ^[A-Za-z0-9._-]{1,100}\.ya?ml$ ]] || refused "--workflow: the caller's file name, as hive.yml"
if [ -n "$look" ]; then
  [[ "$look" =~ ^[1-9][0-9]{0,8}$ ]] || refused "--look: a pull request is named by its number alone"
  [ -n "$sha" ] || refused "--look needs --sha, the pull request's head as you read it"
  [ "$merge" = 0 ] && [ "$own" = 0 ] || refused "--look reads alone: neither --merge nor --own goes with it"
  [ -z "${HIVE_CONTROLLER_PROJECT:-}" ] || refused "--look is the architect's: the controller's session merges by publish.sh --merge and cutter.sh alone"
fi
if [ -n "$wait_" ]; then
  [ -n "$look" ] || [ "$merge" = 1 ] || refused "--wait goes with --look or --merge"
  [ -z "${HIVE_CONTROLLER_PROJECT:-}${HIVE_ROLE_PROJECT:-}" ] || refused "--wait is the architect's: the controller's session never waits, its next tick goes on"
  [[ "$wait_" =~ ^[1-9][0-9]{0,2}$ ]] && [ "$wait_" -le 120 ] || refused "--wait: a number of minutes, 1 to 120"
  # (each call is this script run again without --wait: one line and one exit code each, the last one said; HIVE_WAITING,
  # this one's process and its shell's, tells it that it is waited for: github, and the end at the publication)
  again=(--project "$project" --workflow "$workflow")
  [ -z "$sha" ] || again+=(--sha "$sha")
  [ -z "$look" ] || again+=(--look "$look")
  [ "$merge" = 0 ] || again+=(--merge)
  [ "$own" = 0 ] || again+=(--own)
  slept=0 SECONDS=0 opened=""
  while :; do
    said="$(HIVE_WAITING="$$ $PPID" "$BASH" "${BASH_SOURCE[0]}" "${again[@]}")"; code=$?
    # (5, github's alone: this one goes on, and the shell it was started from has ended, as one that detached it by nohup or « & »)
    again_="run it again"
    [ "$code" != 5 ] || again_="the shell it was started from has ended: run it again from one that stays open until it ends (an AI session: a background task of its own, no nohup)"
    [ -n "$said" ] || line CANNOT "$([ -n "$look" ] && echo look || echo publish)" "${look:+pr=$look }${sha:+commit=$sha}" "a call ended with no word (exit code $code): $again_" 2
    case "$merge $said" in "1 OPENED "*) printf '%s\n' "$said"; opened="$said" code=11 ;; *" state=person: "*) break ;; esac
    [ "$code" = 11 ] && [ "$SECONDS" -lt $((wait_ * 60)) ] && [ "$slept" -lt $((wait_ * 60)) ] || break
    sleep 45; slept=$((slept + 45))
    [ "$SECONDS" -lt $((wait_ * 60 + 120)) ] || break  # (this machine slept meanwhile: no call made hours late)
  done
  [ "$said" = "$opened" ] || printf '%s\n' "$said"
  exit "$code"
fi
next_="call again at the next tick"  # (what an opened pull request asks of whoever called; under --wait, nothing: this call goes on)
[ -z "${HIVE_WAITING:-}" ] || next_="this call waits for it"
owner="${project%%/*}"
lower="$(printf '%s' "$project" | tr '[:upper:]' '[:lower:]')"
# Run by the controller's session (controller-run.sh exports HIVE_CONTROLLER_PROJECT, which the session's rules let it
# neither set nor change): its project alone, whatever the session was told, and neither --own nor another workflow.
if [ -n "${HIVE_CONTROLLER_PROJECT:-}" ]; then
  [ "$lower" = "$(printf '%s' "$HIVE_CONTROLLER_PROJECT" | tr '[:upper:]' '[:lower:]')" ] \
    || refused "run by the controller's session, publish.sh takes the session's own project alone"
  [ "$own" = 0 ] && [ "$workflow" = hive.yml ] || refused "run by the controller's session, publish.sh takes no --own and no --workflow"
fi
# The bound on each question to GitHub: tools/hive/bounded.sh, beside this script (gh, and what it started, killed past
# GH_SECONDS: a question that hangs blocks no tick)
case "${BASH_SOURCE[0]}" in */*) here="${BASH_SOURCE[0]%/*}" ;; *) here=. ;; esac
. "$here/bounded.sh" 2> /dev/null && declare -F bounded_group > /dev/null || line CANNOT publish "" "the hive's clone holds no tools/hive/bounded.sh beside publish.sh" 2
GH_SECONDS=120
gh="$(command -v gh)" || line CANNOT publish "" "gh is not on this PATH: install GitHub's gh and sign it in as the architect's account" 2
case "$gh" in /*|[A-Za-z]:*) ;; *) line CANNOT publish "" "gh is not found at a whole path on this PATH" 2 ;; esac
now="$(date -u +%s)"
[[ "$now" =~ ^[0-9]{9,11}$ ]] || line CANNOT publish "" "this machine's date does not give the time" 2

# Each helper below sets a variable (printf -v) rather than printing: a helper's line and exit then end the script itself,
# never a $(…) of it alone.
github() {  # github VAR ARG…: gh api ARG…, bounded (GH_SECONDS); its answer in VAR, what gh said on its error stream apart in
  # GITHUB_SAID (each line marked, then gh's own exit code: a notice of gh's never reads as the answer), and gh's exit code
  # (124 past its time)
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
unanswered() {  # unanswered ITEM FIELDS HINT: a question GitHub did not answer (github's last): CANNOT (2) when GitHub refused it
  # plainly (HTTP 4xx, but a rate limit, 408 or 429), else WAIT (11), nothing done: its time ran out, GitHub or the network
  # failed, and the next call asks again (never a failure told for good)
  case "$GITHUB_SAID" in
    *[Rr]"ate limit"*|*"HTTP 408"*|*"HTTP 429"*) ;;
    *"HTTP 4"[0-9][0-9]*) line CANNOT "$1" "$2" "$3" 2 ;;
  esac
  case " $2" in *" state="*) ;; *) set -- "$1" "$2${2:+ }state=unanswered" ;; esac
  line WAIT "$1" "$2" "GitHub did not answer now: nothing done; call again at the next tick" 11
}
ask() {  # ask VAR WHAT PATH [JQ]: one question to GitHub's API by gh (GET); its answer in VAR, or the line CANNOT or WAIT
  if [ $# -ge 4 ]; then github "$1" --method GET "$3" --jq "$4"; else github "$1" --method GET "$3"; fi \
    || unanswered github "asked=$2" "GitHub's API refused the question (is gh signed in? gh auth status)"
}
branch_name() {  # a branch's name of the shape the hive reads (no two dots, no space, no leading dash or slash)
  [[ "$1" =~ ^[A-Za-z0-9._][A-Za-z0-9._/-]{0,199}$ && "$1" != *..* && "$1" != */ && "$1" != *//* ]]
}
compare() {  # compare VAR BASE HEAD: identical, ahead (HEAD holds BASE), behind (BASE holds HEAD) or diverged
  ask "$1" compare "repos/$project/compare/$2...$3?per_page=100" .status
  case "${!1}" in identical|ahead|behind|diverged) ;; *) line CANNOT github "asked=compare" "an answer of a shape this script does not read" 2 ;; esac
}

ask published repository "repos/$project" '"\(.default_branch) \(.permissions.push)"'
can_push="${published#* }" published="${published%% *}"
# The account gh answers as: the routine's own pull requests' checks are the runs that account started. It may push to the
# project: a session that took the machine's other account, its gh config not passed on, wrote nothing as the architect
# (GitHub says so of the account asking, in the repository's answer).
said_user=""
github login --method GET user --jq .login || { login="" said_user="${GITHUB_SAID:- }"; }
[[ "$login" =~ ^[A-Za-z0-9]([A-Za-z0-9-]{0,37}[A-Za-z0-9])?$ ]] || login=""
[ "$can_push" = true ] \
  || line CANNOT account "" "gh answers as ${login:-an account GitHub did not name}, which cannot push to $project: every write here would be refused, or made as the wrong account (the config's gh_config_dir; gh auth status)" 2
if [ -z "$login" ]; then
  [ -z "$said_user" ] || { GITHUB_SAID="$said_user"; unanswered github "asked=user" "GitHub did not say which account gh answers as (is gh signed in? gh auth status)"; }
  line CANNOT account "" "GitHub named the account gh answers as in a shape this script does not read (gh auth status)" 2
fi
me="$(printf '%s' "$login" | tr '[:upper:]' '[:lower:]')"  # (as GitHub's answers name it, in any case of its letters)
branch_name "$published" || line CANNOT github "asked=repository" "the published branch's name is not of a shape this script reads" 2
# (the hive's branch, as the settings on the published branch name it: main where they name none, as hive.py reads them)
github hive --method GET -H "Accept: application/vnd.github.raw+json" "repos/$project/contents/hive/project.json?ref=$published" --jq '.branch // "main"' \
  || unanswered github "asked=settings" "hive/project.json on the published branch could not be read"
branch_name "$hive" || line CANNOT github "asked=settings" "the settings' branch is not of a shape this script reads" 2
[ "$hive" != "$published" ] || [ -n "$look" ] || line DONE sync "" "the project publishes the hive's own branch: there is nothing to publish" 0
if [ -z "$look" ]; then  # (a look reads neither)
  ask published_tip branch "repos/$project/branches/$published" .commit.sha
  ask hive_tip branch "repos/$project/branches/$hive" .commit.sha
  [[ "$published_tip" =~ ^[0-9a-f]{40}$ && "$hive_tip" =~ ^[0-9a-f]{40}$ ]] || line CANNOT github "asked=branch" "a branch's commit of a shape this script does not read" 2
fi

window() {  # status 0 when no run of the caller's workflow plans, records, judges or writes (a run not over after sixteen
  # hours is a ghost, as due counts it: hive.py's DUE_GHOST_HOURS, past its jobs' bounds and a wait behind the run before it;
  # sixteen hours on the second, it still counts, as for due; a run waiting for its turn has read nothing, a run whose job
  # apply is over writes nothing more)
  local runs="" part event id status jobs
  # The project's own runs alone, asked by the events its own runs have, and of its own repository, as the run itself names it (a repository asked
  # by a former name keeps its runs; a run with no head_repository, a deleted fork's, is not).
  for event in schedule workflow_dispatch push; do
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

# The checks of a commit, as a state « unstable » has them read: how many failed, and how many go since less than six hours.
RED_JQ='[.check_runs[] | select(.conclusion as $end | ["success", "neutral", "skipped"] | index($end) | not)] | length | tostring'
GOES_JQ="[.check_runs[] | select(.started_at != null) | select(($now - (.started_at | fromdateiso8601)) < 21600)] | length | tostring"
# The statuses of a commit, which GitHub counts in that word as its checks, read alike: how many failed (failure, error), and
# how many are pending since less than six hours.
STATUS_RED_JQ='[.statuses[] | select(.state == "failure" or .state == "error")] | length | tostring'
STATUS_GOES_JQ="[.statuses[] | select(.state == \"pending\" and .created_at != null) | select(($now - (.created_at | fromdateiso8601)) < 21600)] | length | tostring"
# How many of each failed, and how many ended less than ten minutes ago: where none failed and one ended a moment ago, GitHub's
# word on the whole may still be the one from before, and a check that ended while the lists above were asked for, one after the
# other, is in none of them (1 January 2027: a check that had just passed was said failed).
ENDED_JQ="[([.check_runs[] | select(.conclusion as \$end | [\"success\", \"neutral\", \"skipped\"] | index(\$end) | not)] | length), ([.check_runs[] | select(.completed_at != null) | select(($now - (.completed_at | fromdateiso8601)) < 600)] | length)] | map(tostring) | join(\" \")"
STATUS_ENDED_JQ="[([.statuses[] | select(.state == \"failure\" or .state == \"error\")] | length), ([.statuses[] | select(.state == \"success\" and .updated_at != null) | select(($now - (.updated_at | fromdateiso8601)) < 600)] | length)] | map(tostring) | join(\" \")"
just_ended() {  # just_ended PR HEAD: whether a check or a status of this commit ended a moment ago and none failed (asked last, after the lists)
  local ended closed
  ask ended checks "repos/$project/commits/$2/check-runs?status=completed&per_page=100" "$ENDED_JQ"
  ask closed checks "repos/$project/commits/$2/status?per_page=100" "$STATUS_ENDED_JQ"
  [[ "$ended $closed" =~ ^[0-9]{1,3}(\ [0-9]{1,3}){3}$ ]] || line CANNOT github "asked=checks pr=$1" "an answer of a shape this script does not read" 2
  [[ "$ended $closed" =~ ^0\ [0-9]+\ 0\ [0-9]+$ ]] && [ "$ended $closed" != "0 0 0 0" ]
}
state_of() {  # state_of PR HEAD CHECKED: sets state: ready, or what it waits for (checks, mergeable, window, moved), or why a person looks
  local pr="$1" head="$2" checked="$3" detail open draft mergeable merge at changed old base_ref files count protected got listed mine full page wf_id run_no run_status run_end latest going failed red waits runs dark pends
  ask detail pull "repos/$project/pulls/$pr" \
    "[.state, (.draft | tostring), (.mergeable | tostring), (.mergeable_state // \"unknown\"), .head.sha, (.changed_files | tostring), (if (($now - (.created_at | fromdateiso8601)) > 3600) then \"old\" else \"young\" end), .base.ref] | @tsv"
  IFS=$'\t' read -r open draft mergeable merge at changed old base_ref <<EOF
$detail
EOF
  if [ "${open:-}" != open ] || [ "${at:-}" != "$head" ]; then state=moved; return; fi
  # (the branch it goes into, read again: a publication into the published branch, the published branch brought into the
  # hive's; a base edited since it was found is moved, never merged)
  if [ "$checked" != 0 ] && [ "${base_ref:-}" != "$published" ]; then state=moved; return; fi
  if [ "$checked" = 0 ] && [ "${base_ref:-}" != "$hive" ]; then state=moved; return; fi
  if [ "$draft" = true ]; then state=draft; return; fi
  # A publication that changes .github/, hive/project.json or hive/controller.json is the person's. The published branch
  # brought into the hive's (CHECKED 0) is not: its head is the published branch itself, at the very commit merged
  # (sha=, below), so it carries nothing the published branch does not hold already, each commit of it there by the
  # person's own merge or by a publication; that the person's change also lands on the hive's branch is the very point of
  # it (the founder's decision of 20 December 2026: the controller merges the syncs, the person keeps three acts).
  if [ "$checked" != 0 ]; then
    if ! [[ "$changed" =~ ^[0-9]{1,6}$ ]]; then state=person; return; fi
    ask files files "repos/$project/pulls/$pr/files?per_page=100" '.[] | "\(.filename)\t\(.previous_filename // "")"'
    count="$(printf '%s\n' "$files" | grep -c . || true)"
    protected="$(printf '%s\n' "$files" | grep -c -E '(^|'$'\t'')(\.github/|hive/(project|controller)\.json('$'\t''|$))' || true)"  # (a file's name, or its name before a rename)
    if [ "$count" != "$changed" ] || [ "$protected" != 0 ]; then state=person; return; fi  # (a list cut short, or a person's files)
  fi
  # Its checks: the workflow runs this pull request started on its head commit (from the project's own repository and the
  # branch publish/<sha>, naming this pull request, started by the account gh answers as, whose pull request it is: its
  # own events'), the latest of each workflow: never the hive's own runs, which name the published tip too, nor a run
  # another account's pull request started at the same commit. The published branch brought to the hive's asks none
  # (CHECKED 0): its commits already passed the published branch's rules.
  # Asked by its branch and that account (GitHub lists that account's runs alone: no other account's run fills a page),
  # 100 a page, five pages at most: what else that account has at the same commit is paged past, never counted (only its
  # own runs decide), and the fifth page full is a person's (checks-many).
  mine="" full=1
  if [ "$checked" != 0 ]; then
    for page in 1 2 3 4 5; do
      ask got checks "repos/$project/actions/runs?head_sha=$head&event=pull_request&branch=publish/$head&actor=$login&per_page=100&page=$page" \
        "(.workflow_runs | length | tostring), (.workflow_runs[] | select(((.head_repository.full_name // \"\") | ascii_downcase) == \"$lower\" and .head_branch == \"publish/$head\" and ((.actor.login // \"\") | ascii_downcase) == \"$me\" and any(.pull_requests[]?; .number == $pr)) | \"\(.workflow_id) \(.run_number) \(.status) \(.conclusion // \"none\")\")"
      listed="${got%%$'\n'*}"
      [[ "$listed" =~ ^[0-9]{1,3}$ ]] || line CANNOT github "asked=checks pr=$pr" "an answer of a shape this script does not read" 2
      if [ "$got" != "$listed" ]; then mine="$mine${got#*$'\n'}"$'\n'; fi
      if [ "$listed" -lt 100 ]; then full=0; break; fi
    done
  fi
  latest=0 going=0 failed=0
  while read -r wf_id run_no run_status run_end; do  # (the latest run of each workflow: sorted by workflow, newest first)
    [ -n "${wf_id:-}" ] || continue
    [[ "$wf_id $run_no $run_status $run_end" =~ ^[0-9]+\ [0-9]+\ [a-z_]+\ [a-z_]+$ ]] || line CANNOT github "asked=checks pr=$pr" "an answer of a shape this script does not read" 2
    latest=$((latest + 1))
    if [ "$run_status" != completed ]; then going=$((going + 1))
    else case "$run_end" in success|neutral|skipped) ;; *) failed=$((failed + 1)) ;; esac; fi
  done <<LIST
$(printf '%s' "$mine" | grep . | sort -k1,1n -k2,2nr | awk '!seen[$1]++')
LIST
  if [ "$checked" != 0 ] && [ "$full" = 1 ]; then state=checks-many; return; fi  # (the fifth page full: its own runs may go on beyond it)
  if [ "$checked" != 0 ] && [ "$latest" = 0 ]; then
    if [ "$old" = old ]; then state=no-check; else state=checks; fi
    return
  fi
  if [ "$going" != 0 ]; then state=checks; return; fi
  if [ "$failed" != 0 ]; then state=check-failed; return; fi
  case "$mergeable:$merge" in
    true:clean|true:has_hooks) ;;
    null:*|*:unknown) state=mergeable; return ;;
    *:dirty) state=conflict; return ;;
    *:behind) state=behind; return ;;
    *:unstable|*:blocked)
      # (unstable: GitHub's word where a check it does not require failed, and as much while one runs: the commit's checks and statuses say which.
      # A failed one is said at once, whatever runs beside it; one that runs is waited for six hours, a job's own bound, no more.
      # blocked: a rule holds it, and for a publication that may be one that wants such a check: read alike. The published branch
      # brought to the hive's is said blocked at once: the hive's own runs are on its commit too, and one ends every few minutes)
      state=check-failed
      if [ "$merge" = blocked ]; then
        state=blocked
        if [ "$checked" = 0 ]; then return; fi
      fi
      ask red checks "repos/$project/commits/$head/check-runs?status=completed&per_page=100" "$RED_JQ"
      ask waits checks "repos/$project/commits/$head/check-runs?status=queued&per_page=100" "$GOES_JQ"
      ask runs checks "repos/$project/commits/$head/check-runs?status=in_progress&per_page=100" "$GOES_JQ"
      # (and the commit's statuses, counted with them: a failed one as a check that failed, a pending one as one that runs)
      ask dark checks "repos/$project/commits/$head/status?per_page=100" "$STATUS_RED_JQ"
      ask pends checks "repos/$project/commits/$head/status?per_page=100" "$STATUS_GOES_JQ"
      [[ "$red $waits $runs $dark $pends" =~ ^[0-9]{1,3}(\ [0-9]{1,3}){4}$ ]] || line CANNOT github "asked=checks pr=$pr" "an answer of a shape this script does not read" 2
      if [ "$red $dark" = "0 0" ]; then
        if [ "$waits $runs $pends" != "0 0 0" ]; then state=checks
        elif just_ended "$pr" "$head"; then state=mergeable; fi  # (nothing failed, nothing runs, one ended a moment ago: asked again)
      fi
      return ;;
    *) state=blocked; return ;;
  esac
  if window; then state=ready; else state=window; fi
}

look() {  # look PR HEAD: one line on a pull request the architect merges by a command of their own: whether now is the moment. It
  # reads alone. What the merge brings, and who may make it, is not read here: that is the guide's ("The person's merges")
  # (young: changed less than ten minutes ago, a push of its head included: its checks may not be on GitHub yet)
  local pr="$1" head="$2" detail open merged_ draft mergeable merge at old base_ref count red going fresh said dark pends
  ask detail pull "repos/$project/pulls/$pr" \
    "[.state, (.merged | tostring), (.draft | tostring), (.mergeable | tostring), (.mergeable_state // \"unknown\"), .head.sha, (if (($now - (.updated_at | fromdateiso8601)) > 600) then \"old\" else \"young\" end), .base.ref] | @tsv"
  IFS=$'\t' read -r open merged_ draft mergeable merge at old base_ref <<EOF
$detail
EOF
  [ "${at:-}" = "$head" ] || line PERSON look "pr=$pr commit=$head state=moved" "its head is no longer the one given: read its diff again, then look at its new head" 10
  [ "$merged_" != true ] || line DONE look "pr=$pr commit=$head" "it is merged already, at that head" 0
  [ "$open" = open ] || line PERSON look "pr=$pr commit=$head state=closed" "it is closed, not merged" 10
  [ "$draft" != true ] || line PERSON look "pr=$pr commit=$head state=draft" "it is a draft" 10
  [ "${base_ref:-}" = "$published" ] || [ "${base_ref:-}" = "$hive" ] \
    || line PERSON look "pr=$pr commit=$head state=base" "it goes into neither $published nor $hive" 10
  case "$mergeable:$merge" in
    null:*|*:unknown) line WAIT look "pr=$pr commit=$head state=mergeable" "GitHub has not computed yet whether it merges" 11 ;;
    *:dirty) line PERSON look "pr=$pr commit=$head state=conflict" "it is in conflict with $base_ref: bring that branch into it, and push" 10 ;;
    *:behind) line PERSON look "pr=$pr commit=$head state=behind" "the rule of $base_ref wants that branch in it first: bring it in, and push" 10 ;;
    true:clean|true:has_hooks|true:unstable|*:blocked) ;;
    *) line PERSON look "pr=$pr commit=$head state=blocked" "GitHub does not find it mergeable: its page says why" 10 ;;
  esac
  # (its checks and statuses, whatever GitHub's word: « clean » is said of a branch that requires none before the first of
  # them exists, 31 December 2026's reading. One that failed is said at once; one that runs is waited for six hours, a job's own bound)
  ask said checks "repos/$project/commits/$head/check-runs?per_page=100" \
    "[.total_count, ([.check_runs[] | select(.status == \"completed\") | select(.conclusion as \$end | [\"success\", \"neutral\", \"skipped\"] | index(\$end) | not)] | length), ([.check_runs[] | select(.status != \"completed\") | select(.started_at == null or ($now - (.started_at | fromdateiso8601)) < 21600)] | length), ([.check_runs[] | select(.completed_at != null and ($now - (.completed_at | fromdateiso8601)) < 600)] | length)] | map(tostring) | join(\" \")"
  read -r count red going fresh <<<"$said"
  [ "${fresh:-0}" = 0 ] || old=young  # (one ended less than ten minutes ago: GitHub's word on the whole may be the one before)
  ask said checks "repos/$project/commits/$head/status?per_page=100" '.statuses | length | tostring'
  [[ "$count $said" =~ ^[0-9]{1,6}\ [0-9]{1,3}$ ]] && count=$((count + said)) || count=""  # (a check may be a commit's status alone)
  ask dark checks "repos/$project/commits/$head/status?per_page=100" "$STATUS_RED_JQ"
  ask pends checks "repos/$project/commits/$head/status?per_page=100" "$STATUS_GOES_JQ"
  [[ "${count:-} ${red:-} ${going:-} $dark $pends" =~ ^[0-9]{1,6}(\ [0-9]{1,3}){4}$ ]] || line CANNOT github "asked=checks pr=$pr" "an answer of a shape this script does not read" 2
  [ "$red $dark" = "0 0" ] || line PERSON look "pr=$pr commit=$head state=check-failed" "a check failed: gh pr checks $pr --repo $project says which" 10
  [ "$count" -le 100 ] || line PERSON look "pr=$pr commit=$head state=checks-many" "$count checks: more than one reading of GitHub gives" 10
  [ "$going $pends" = "0 0" ] || line WAIT look "pr=$pr commit=$head state=checks" "a check runs" 11
  if [ "$merge" = blocked ] || [ "$merge" = unstable ] || [ "$count" = 0 ]; then
    [ "$old" != young ] || line WAIT look "pr=$pr commit=$head state=checks" "its checks have not begun, or GitHub has not counted them yet" 11
    [ "$merge" != blocked ] || line PERSON look "pr=$pr commit=$head state=blocked" "no check runs and none failed, yet a rule of $base_ref holds it: its page says which" 10
    # (« unstable » with nothing red nor going: one that never ended, begun more than six hours ago)
    [ "$merge" != unstable ] || line PERSON look "pr=$pr commit=$head state=check-stuck" "a check has not ended for six hours: gh pr checks $pr --repo $project says which" 10
    line PERSON look "pr=$pr commit=$head state=no-check" "no check ran on this head for ten minutes: none is green, so whether it may be merged is the guide's, or the person's, to say" 10
  fi
  window || line WAIT look "pr=$pr commit=$head state=window" "a run of the project judges or writes now: a merge would throw its answers away" 11
  line READY look "pr=$pr commit=$head base=$base_ref" "green, mergeable and no run writes: merge it now, at that very head (--match-head-commit)" 10
}

step() {  # step ITEM PR HEAD AFTER BRANCH: the next step on one of the routine's own pull requests (BRANCH: deleted once merged)
  local item="$1" pr="$2" head="$3" after="$4" gone="$5" merged title message
  # (the merge commit's title and message are the script's own, of values it checked: no pull request's text reaches history)
  if [ "$item" = publish ]; then
    title="Merge pull request #$pr: publish the hive's branch at ${head:0:12}"
    message="The hive's branch ($hive) at $head, published after the architect's private check of that commit; merged by tools/hive/publish.sh."
  else
    title="Merge pull request #$pr: bring $published into $hive"
    message="The published branch ($published) at $head, brought into the hive's branch ($hive); merged by tools/hive/publish.sh."
  fi
  state_of "$pr" "$head" "$( [ "$item" = sync ] && echo 0 || echo 1 )"
  case "$state" in
    ready)
      [ "$merge" = 1 ] || line READY "$item" "pr=$pr commit=$head" "green, mergeable, the window open: call again with --merge to merge it" 10
      # (the gate, run whole once more before the merge: the orders read live, and where they are there the
      # check's pass, its proof and the reviewer's; a merge of publish no a moment ago stops it, and orders merged since a
      # gate that found none (GitHub's 404) are read as the next call would read them, on a machine with the controller's
      # config or without. And, where the controller runs the project here, the orders are read for the published branch
      # brought to the hive's, which under publish no or paused yes the person merges)
      if [ "$item" = publish ]; then ORDERS_NONE=""; controller_gate "$head"
      elif [ -n "${HOME:-}" ] && [ -f "$CONTROLLER_BASE.conf" ]; then orders_live sync "$head"; fi
      window || line WAIT "$item" "pr=$pr commit=$head state=window" "a run began: call again at the next tick" 11  # (read again last: the gate takes its time)
      # (GitHub's plain refusal (it moved, a rule refused) is CANNOT; no answer is a WAIT: the next call reads the pull request
      # and the branches again, and finds it merged if it was)
      github merged --method PUT "repos/$project/pulls/$pr/merge" -f merge_method=merge -f "sha=$head" -f "commit_title=$title" -f "commit_message=$message" --jq .merged \
        || unanswered "$item" "pr=$pr commit=$head" "GitHub did not merge it (it moved, or a rule refused): call again at the next tick"
      [ "$merged" = true ] || line CANNOT "$item" "pr=$pr commit=$head" "GitHub did not merge it (it moved, or a rule refused): call again at the next tick" 2
      if [ -n "$gone" ]; then github said --method DELETE "repos/$project/git/refs/heads/$gone" || true; fi
      line MERGED "$item" "pr=$pr commit=$head" "$after" 0 ;;
    checks|mergeable|window|moved)
      line WAIT "$item" "pr=$pr commit=$head state=$state" "call again at the next tick" 11 ;;
    person)
      line PERSON "$item" "pr=$pr commit=$head state=person" "it changes .github/, hive/project.json or hive/controller.json (or its files could not all be listed): the person merges it" 10 ;;
    *)
      line PERSON "$item" "pr=$pr commit=$head state=$state" "a person looks: the pull request's page says why" 10 ;;
  esac
}

open_pull() {  # open_pull VAR ITEM HEAD_BRANCH BASE HEAD_SHA TITLE BODY: a pull request opened, its number in VAR
  local opened_
  # (no answer is a WAIT: the next call finds the pull request by its branch if GitHub opened it)
  github opened_ --method POST "repos/$project/pulls" -f "title=$6" -f "head=$3" -f "base=$4" -f "body=$7" --jq .number \
    || unanswered "$2" "commit=$5" "GitHub did not open the pull request: call again at the next tick"
  [[ "$opened_" =~ ^[1-9][0-9]{0,9}$ ]] || line CANNOT "$2" "commit=$5" "GitHub's answer named no pull request" 2
  printf -v "$1" '%s' "$opened_"
}

# The routine's own pull requests: of the project's own branch (no fork's, whose branch may bear any name), opened by the
# account gh answers as (its login, in any case of its letters).
MINE_JQ="((.user.login // \"\") | ascii_downcase) == \"$me\""

own_pulls() {  # own_pulls VAR STATE BASE HEAD_BRANCH [HEAD_SHA]: "<number> <merged_at>" of the routine's own pull requests of that head
  ask "$1" pulls "repos/$project/pulls?state=$2&base=$3&head=$owner:$4&per_page=100" \
    ".[] | select(((.head.repo.full_name // \"\") | ascii_downcase) == \"$lower\" and .head.ref == \"$4\"${5:+ and .head.sha == \"$5\"} and $MINE_JQ) | \"\(.number) \(.merged_at // \"\")\""
}

branch_pulls() {  # branch_pulls VAR HEAD_BRANCH ASKED_BASE BASE [HEAD_SHA]: the open pull requests of the project's own branch
  # HEAD_BRANCH (no fork's), asked into ASKED_BASE (into any branch where it is empty), one line each: "<number> own" for the
  # routine's own (into BASE, at HEAD_SHA where given, opened by the account gh answers as), "<number> other" for any other
  ask "$1" pulls "repos/$project/pulls?state=open${3:+&base=$3}&head=$owner:$2&per_page=100" \
    ".[] | select(((.head.repo.full_name // \"\") | ascii_downcase) == \"$lower\" and .head.ref == \"$2\") | \"\(.number) \(if .base.ref == \"$4\"${5:+ and .head.sha == \"$5\"} and $MINE_JQ then \"own\" else \"other\" end)\""
}

first_pulls() {  # first_pulls LISTED: of branch_pulls' lines, sets pull (the routine's own) and other (any other), each the first number or ""
  local number whose
  pull="" other=""
  while read -r number whose; do
    [ -n "${number:-}" ] || continue
    [[ "$number" =~ ^[1-9][0-9]{0,9}$ ]] || line CANNOT github "asked=pulls" "an answer of a shape this script does not read" 2
    if [ "$whose" = own ]; then [ -n "$pull" ] || pull="$number"; else [ -n "$other" ] || other="$number"; fi
  done <<EOF
$1
EOF
}

# The orders, read live on the published branch (hive/controller.json as the person's merges left it), by the gate before
# opening and before each merge, and again by step right before the merge itself: never the last tick's copy
# (.seen/orders), which a tick writes late. Under publish no, or paused yes, nothing is published here, whatever passes or
# releases are kept from before: the person's merge stops publications from the next call on. A file the controller does
# not take whole (ORDERS_JQ: what hive.py orders takes): nothing either. GitHub not answering: a wait, never a refusal.
# No such file (GitHub's 404 on its own error stream): no orders, so no tick acts and no session runs, and the call is
# the architect's own, unless this machine shows that a controller read orders here before (.orders-last, .seen/orders):
# then the orders went missing, and nothing is published. As good as the gh this script finds on its PATH.
# Where the controller runs the project here (its config, CONTROLLER_BASE.conf), the published branch brought into the
# hive's is merged under the same orders, read live by step right before its merge: under publish no, or paused yes, the
# person merges it (due says so of its sync item, DUE_SYNC_NO).
ORDERS_READ="" ORDERS_NONE="" CONTROLLER_BASE="${HOME:-}/.hive/controller/${lower/\//__}"
orders_live() {  # orders_live ITEM COMMIT: returns when the orders let the step go on (or there are none, as above); else ends
  local said_ base_="$CONTROLLER_BASE"
  # (its output and its error stream apart (github): a notice gh writes on its error stream never reads as the orders, and
  # a 404 is read on the error stream alone)
  if ! github said_ --method GET "repos/$project/contents/hive/controller.json?ref=$published" --jq "$ORDERS_JQ"; then
    case "$GITHUB_SAID" in
      *"HTTP 404"*)
        if [ -e "$base_.orders-last" ] || [ -L "$base_.orders-last" ] || [ -e "$base_.seen/orders" ] || [ -L "$base_.seen/orders" ]; then
          line REFUSED "$1" "commit=$2 state=orders-missing" "hive/controller.json is not on $published, though this machine's controller read orders before: nothing is published or merged until the person's orders are back" 2
        fi
        ORDERS_NONE=1; return 0 ;;
      *) line WAIT "$1" "commit=$2 state=orders-unread" "GitHub did not give the orders (hive/controller.json on $published) now: nothing published or merged; call again later" 11 ;;
    esac
  fi
  case "$said_" in  # (the whole output, exactly: one line of two words, or no orders)
    "yes no") ORDERS_READ=1 ;;
    "no no"|"no yes")
      [ "$1" != sync ] || line REFUSED sync "commit=$2 state=orders-no" "the orders say publish no: the controller brings nothing into the hive's branch alone, and the person merges this pull request (or sets publish yes: the architect's guide, section 11, step 4)" 2
      line REFUSED publish "commit=$2 state=orders-no" "Not controller.sh release, which is for a commit a check failed or the reviewer held, which the person read: the orders say publish no, so the controller checks and publishes nothing alone, whatever passed before. The way to publish: once the check's self-test held, a pull request that sets \"publish\": \"yes\" in hive/controller.json, which the person merges (the architect's guide, section 11, step 4)" 2 ;;
    "yes yes")
      line REFUSED "$1" "commit=$2 state=paused" "the orders say paused yes: nothing is published or merged until a merged change of hive/controller.json says no" 2 ;;
    *)
      line REFUSED "$1" "commit=$2 state=orders-invalid" "hive/controller.json on $published does not read as the controller's orders (its tick says CANNOT orders; hive.py doctor's line controller says why): nothing is published or merged" 2 ;;
  esac
}

# Where the project's controller runs on this machine (~/.hive/controller/<owner>__<name>.conf), a publication is the
# controller's: only a commit the tick's own private check passed against this published tip (.checked) and the reviewer
# passed (.reviewed, written by role.sh), and none whose range holds a commit a check failed or the reviewer held, until
# the person releases it (controller.sh release, with their yes at their terminal).
proven_check() {  # proven_check COMMIT: returns when the self-test's record names the bytes of the check the tick ran; else ends
  local bytes_="" record_="" why_="the self-test has not proven the private check the tick ran (its record, .check-proven, names other bytes, or none)"
  if [ -f "$base.seen/check" ] && [ ! -L "$base.seen/check" ]; then
    if command -v sha256sum > /dev/null 2>&1; then bytes_="$(sha256sum < "$base.seen/check")"
    elif command -v shasum > /dev/null 2>&1; then bytes_="$(shasum -a 256 < "$base.seen/check")"; fi
    bytes_="${bytes_%% *}"
  fi
  [ ! -f "$base.check-proven" ] || [ -L "$base.check-proven" ] || IFS= read -r record_ < "$base.check-proven"
  [[ "$bytes_" =~ ^[0-9a-f]{64}$ && "$record_" =~ ^proven\ at=[0-9TZ:-]{20}\ check=$bytes_\ commit=[0-9a-f]{40}\ published=[0-9a-f]{40}\ wrong=[0-9a-f]{40}$ ]] \
    || line REFUSED publish "commit=$1 state=not-proven" "$why_: nothing is published alone until the person proves it (controller.sh install <owner/name> --self-test <a commit the check passes> <the published tip>; controller.sh show says it whole)" 2
}

released() {  # released COMMIT: the person read it and released it (controller.sh release: a plain file of its name, no link, as the
  # tick and the session read it); base, controller_gate's
  [ -d "$base.released" ] && [ ! -L "$base.released" ] && [ -f "$base.released/$1" ] && [ ! -L "$base.released/$1" ]
}

controller_gate() {  # controller_gate COMMIT: returns where no controller runs here, or the publication may go on; else ends
  local base said commits c total by_release=0
  base="${HOME:-}/.hive/controller/${lower/\//__}"
  if [ -z "${HOME:-}" ] || [ ! -f "$base.conf" ]; then
    # (no controller here: the architect's own publication, unless the project has a controller, whose orders are on its
    # published branch: then a publication is that controller's, made on its machine. Only GitHub's 404 says there is
    # none: any other failure to ask is no answer, a WAIT, but GitHub's plain refusal)
    if github said --method GET "repos/$project/contents/hive/controller.json?ref=$published" --jq .type; then
      line CANNOT publish "commit=$1 state=no-controller-here" "the project has a controller (hive/controller.json): its publications are made where its config is, by its tick and its session" 2
    fi
    case "$GITHUB_SAID" in *"HTTP 404"*) return 0 ;; esac
    unanswered publish "commit=$1 state=controller-unread" "GitHub did not say whether the project has a controller (hive/controller.json): try again"
  fi
  orders_live publish "$1"  # (the orders first: read live, at this call)
  [ -z "$ORDERS_NONE" ] || return 0  # (no orders on the published branch, and none read here before: the architect's own call)
  said=""; [ ! -f "$base.checked/$1-${published_tip:0:12}" ] || IFS= read -r said < "$base.checked/$1-${published_tip:0:12}"
  # (released with no such pass: no check says anything then of the older commits it brings, and one the check failed under
  # an earlier config or an earlier check, .check-failed, whose word in .checked is forgotten since, still stops it below)
  ! released "$1" || [[ "$said" =~ ^pass\  ]] || by_release=1
  ! released "$1" || said="pass released"  # (the person read it and released it: as if both had passed it)
  [[ "$said" =~ ^pass\ [a-z0-9-]{1,40}$ ]] \
    || line REFUSED publish "commit=$1 state=unchecked" "the controller's tick holds no pass of the private check for this commit against the published tip: the next tick checks it" 2
  # (and the pass is of a proven check: the self-test's record, .check-proven, names the very bytes the tick ran, its copy
  # .seen/check; a pass kept from before the proof, or of a check changed since, stands for nothing. A released commit is
  # the person's own reading. A guard against error, as the tick's own gate: both are files of this machine)
  released "$1" || proven_check "$1"
  said=""; [ ! -f "$base.reviewed/$1" ] || IFS= read -r said < "$base.reviewed/$1"
  ! released "$1" || said="pass ok"
  [ "$said" = "pass ok" ] || line REFUSED publish "commit=$1 state=unreviewed" "the reviewer has not passed this commit (role.sh reviewer)" 2
  ask commits compare "repos/$project/compare/$published_tip...$1?per_page=100" '"\(.total_commits) " + ([.commits[].sha] | join(" "))'
  total="${commits%% *}" commits="${commits#* }"
  [[ "$total" =~ ^[0-9]{1,6}$ ]] || line CANNOT github "asked=compare" "an answer of a shape this script does not read" 2
  # (every commit of the range read, or none published: one page of GitHub's comparison, 100 commits at most)
  [ "$(printf '%s\n' $commits | grep -c .)" = "$total" ] \
    || line PERSON publish "commit=$1 state=too-many total=$total" "the range holds more commits than one reading of GitHub gives: a person publishes it" 10
  for c in $commits; do
    [[ "$c" =~ ^[0-9a-f]{40}$ ]] || line CANNOT github "asked=compare" "an answer of a shape this script does not read" 2
    ! released "$c" || continue
    if grep -q -s -E '^fail ' "$base.checked/$c"-*; then said=fail
    elif [ "$by_release" = 1 ] && [ -f "$base.check-failed/$c" ]; then said=fail
    elif [ -f "$base.reviewed/$c" ] && { IFS= read -r said < "$base.reviewed/$c"; [[ ! "$said" =~ ^(pass\ ok|cannot\ [a-z-]{1,40})$ ]]; }; then said=held  # (a « cannot » is no hold: the pass above is of a diff that holds this commit whole)
    else continue; fi
    line PERSON publish "commit=$1 state=$said held=$c" "a commit of this publication was held (its check failed, or the reviewer held it): the person reads it, then releases it by bash ~/.hive/controller/hive/tools/hive/controller.sh release $project $c in their own terminal" 10
  done
}

[ -z "$look" ] || look "$look" "$sha"
if [ -n "$sha" ]; then
  compare held "$sha" "$hive_tip"
  case "$held" in identical|ahead) ;; *) refused "--sha: the hive's branch ($hive) does not hold $sha: give the commit of that branch the private check passed" ;; esac
  compare done_ "$published_tip" "$sha"
  case "$done_" in
    identical|behind)  # (published already: the step after is to bring the published branch to the hive's)
      [ -z "${HIVE_WAITING:-}" ] || line DONE publish "commit=$sha" "it is published: a call without --sha brings the published branch to the hive's" 0 ;;
    *)
      controller_gate "$sha"  # (before opening, and before each merge: what a later check or the reviewer held stops it)
      # (its closed pull requests first: a person's close of the routine's own stands, whatever is open from that branch since;
      # another account's closed one says nothing)
      own_pulls listed closed "$published" "publish/$sha" "$sha"
      while read -r number merged; do
        [ -n "${number:-}" ] || continue
        [[ "$number" =~ ^[1-9][0-9]{0,9}$ ]] || line CANNOT github "asked=pulls" "an answer of a shape this script does not read" 2
        [ -n "${merged:-}" ] || line PERSON publish "pr=$number commit=$sha state=closed" "a person closed its pull request: no other is opened for this commit. To have it published, reopen it. To leave its work out, revert it on the branch of the hive, then delete its branch publish/<commit>: while that one stands, what waits behind it may wait" 10
      done <<EOF
$listed
EOF
      # (its open pull requests, asked into any branch: the routine's own goes into the published branch at that commit,
      # opened by the account gh answers as; any other of the branch publish/<sha> is a person's to look at, named by its
      # number alone)
      branch_pulls listed "publish/$sha" "" "$published" "$sha"
      first_pulls "$listed"
      [ -z "$other" ] || line PERSON publish "pr=$other commit=$sha state=foreign" "a pull request from publish/$sha other than the routine's own is open: a person looks at it, and closes it for the routine to go on" 10
      [ -z "$pull" ] || step publish "$pull" "$sha" "published: the next call brings the published branch to the hive's" "publish/$sha"
      # (no branch is GitHub's 404 alone; no answer is a WAIT)
      if ! github made --method GET "repos/$project/git/ref/heads/publish/$sha" --jq .object.sha; then
        case "$GITHUB_SAID" in *"HTTP 404"*) made="" ;; *) unanswered github "asked=branch" "GitHub's API refused the question (is gh signed in? gh auth status)" ;; esac
      fi
      if [ -z "$made" ]; then
        # (GitHub's own words kept, made plain and bounded: a ruleset's refusal says so, "Repository rule violations found";
        # no answer is a WAIT: the next call finds the branch if GitHub made it)
        if ! github said --method POST "repos/$project/git/refs" -f "ref=refs/heads/publish/$sha" -f "sha=$sha"; then
          said="$(printf '%s' "$GITHUB_SAID" | tr -c '[:print:]' ' ' | tr -s ' ')"; said="${said# }"; said="${said:0:300}"
          unanswered publish "commit=$sha" "GitHub did not make the branch publish/$sha (it said: ${said:-nothing}): a ruleset may restrict the creation of publish/*; leave refs/heads/publish/* out of it, or put this account in its bypass list (docs/architect.md, \"Who pushes and merges\"; hive.py doctor --network says which ruleset: rulesets-branches)"
        fi
      elif [ "$made" != "$sha" ]; then
        line PERSON publish "commit=$sha state=branch" "a branch publish/$sha is at another commit: a person looks" 10
      fi
      body="Publication of the hive's branch ($hive) at $sha, after the architect's private check of that commit (docs/architect.md, \"Working alone\"). Opened by tools/hive/publish.sh, which merges it plainly at that commit once its checks are green and no run of the hive goes; a change of .github/, hive/project.json or hive/controller.json is merged by a person."
      [ "$own" = 0 ] || body="$body The architect is also the member whose work this publishes (the owner as its own bee): the architect's own read and private check stood for a stranger's."
      open_pull number publish "publish/$sha" "$published" "$sha" "Publish the hive's branch at ${sha:0:12}" "$body"
      line OPENED publish "pr=$number commit=$sha" "$next_: it merges once the checks are green" 0 ;;
  esac
fi

# The published branch brought into the hive's branch, by a pull request from the published branch itself.
compare held "$published_tip" "$hive_tip"
case "$held" in identical|ahead) line DONE sync "commit=$published_tip" "the hive's branch holds the published one: nothing left to do" 0 ;; esac
# (the routine's own, opened by the account gh answers as; another account's from the published branch is a person's to look
# at, named by its number alone)
branch_pulls listed "$published" "$hive" "$hive"
first_pulls "$listed"
[ -z "$other" ] || line PERSON sync "pr=$other commit=$published_tip state=foreign" "a pull request from $published into $hive that another account opened is open: a person looks at it, and merges it plainly or closes it" 10
if [ -z "$pull" ]; then
  # (or the architect's guide brings it by a pull request of its own, from hive-pr/sync, a branch it pushed at the published
  # branch's tip: the architect merges it, or their AI, and none is opened beside it. As due reads it: the project's own branch of that
  # name, its head a commit the published branch holds and the hive's branch lacks, opened by the account gh answers as
  # (due then says WAIT sync state=person); another account's is a person's to look at, named by its number alone)
  ask guided pulls "repos/$project/pulls?state=open&base=$hive&head=$owner:hive-pr/sync&per_page=100" \
    ".[] | select(((.head.repo.full_name // \"\") | ascii_downcase) == \"$lower\" and .head.ref == \"hive-pr/sync\") | \"\(.number) \(.head.sha) \(if $MINE_JQ then \"own\" else \"other\" end)\""
  while read -r number at whose; do
    [ -n "${number:-}" ] || continue
    [[ "$number" =~ ^[1-9][0-9]{0,9}$ && "$at" =~ ^[0-9a-f]{40}$ ]] || line CANNOT github "asked=pulls" "an answer of a shape this script does not read" 2
    compare held "$at" "$published_tip"
    case "$held" in identical|ahead) ;; *) continue ;; esac  # (the published branch holds it)
    compare held "$at" "$hive_tip"
    case "$held" in identical|ahead) continue ;; esac  # (the hive's branch lacks it)
    [ "$whose" = own ] || line PERSON sync "pr=$number commit=$at state=foreign" "a pull request from hive-pr/sync that another account opened brings the published branch to the hive's: a person looks at it, and merges it plainly or closes it" 10
    line WAIT sync "pr=$number commit=$at state=person" "a pull request from hive-pr/sync, the architect's own, brings the published branch to the hive's: the architect merges it, or their AI by routine-merge.sh, and none is opened beside it" 11
  done <<EOF
$guided
EOF
  body="The published branch ($published) brought into the hive's branch ($hive), as every commit of it is (docs/architect.md, \"Working alone\"). Opened by tools/hive/publish.sh, which merges it plainly at the published branch's very commit once it is mergeable and no run of the hive goes: it carries nothing the published branch does not hold."
  open_pull number sync "$published" "$hive" "$published_tip" "Bring $published into $hive" "$body"
  line OPENED sync "pr=$number commit=$published_tip" "$next_: it merges once the checks are green" 0
fi
[[ "$pull" =~ ^[1-9][0-9]{0,9}$ ]] || line CANNOT github "asked=pulls" "an answer of a shape this script does not read" 2
ask head pull "repos/$project/pulls/$pull" .head.sha
[[ "$head" =~ ^[0-9a-f]{40}$ ]] || line CANNOT github "asked=pull" "an answer of a shape this script does not read" 2
step sync "$pull" "$head" "the hive's branch holds the published one: done" ""
