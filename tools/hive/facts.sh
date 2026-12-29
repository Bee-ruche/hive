#!/usr/bin/env bash
# A project's figures on one page, as GitHub and the hive dated them, for the overseer's session (docs/roles/overseer.md):
#
#   facts.sh <owner/name> [--until <instant>]
#
# It reads and prints, and changes nothing. Run by the architect or by their AI, on their machine, with their own gh (some
# hundred questions, all of them reads; its account's limit is 5,000 an hour). --until 2026-12-28T20:30:00Z gives the figures
# as they stood then: before a change and after it.
#
# What it reads: the ledger (branch hive-state), the last RUNS runs of hive.yml and their jobs, the runs that wrote the last
# VERDICTS verdicts, the instants of the pushes to the members' forks (GitHub's activity: their asks and their hand-ins), and
# the times, not the words, of the last judging job's log.
# What it prints: numbers, instants, the project's own names (its tasks', its jobs' and steps') and the hive's (a verdict's
# result and reason). No word a member wrote: no note, no title, no line of a log. A question GitHub did not answer is named
# at the end, and what rests on it is then missing, never zero.
# Exit 0 when the page is printed, whole or not; 2 when it stopped before (arguments, no gh, no ledger or no run read).
# tools/hive/test_hive.py (TestTheFacts) runs it with a stand-in for gh. Bash 3.2 or later, awk, gh, no jq: gh's own --jq.
{ builtin set +x +v +a +e +u +o pipefail; builtin unset BASH_ENV ENV CDPATH; } 2>/dev/null
builtin unset GH_HOST GH_REPO GH_ENTERPRISE_TOKEN GITHUB_ENTERPRISE_TOKEN GH_DEBUG DEBUG GH_PAGER GH_PATH GH_FORCE_TTY  # (github.com alone, no trace)
for imported in $(builtin compgen -A function); do builtin unset -f "$imported"; done
set -u
export LC_ALL=C GH_PROMPT_DISABLED=1 GH_NO_UPDATE_NOTIFIER=1
RUNS=60 VERDICTS=10 FORKS=20 AT_ONCE=8  # (AT_ONCE questions side by side: one after the other, a hundred take a minute and a half)

stop() { echo "facts.sh: $1" >&2; exit 2; }
project="${1:-}"
[[ "$project" =~ ^[A-Za-z0-9]([A-Za-z0-9-]{0,37}[A-Za-z0-9])?/[A-Za-z0-9._-]{1,100}$ && ! "$project" =~ /\.+$ ]] || stop "facts.sh <owner/name> [--until <instant>]"
shift
until_="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
case "$#:${1:-}" in 0:) ;; 2:--until) until_="$2" ;; *) stop "facts.sh <owner/name> [--until <instant>]" ;; esac
[[ "$until_" =~ ^20[0-9][0-9]-[01][0-9]-[0-3][0-9]T[0-2][0-9]:[0-5][0-9]:[0-5][0-9]Z$ ]] || stop "--until: an instant in UTC, as 2026-12-28T20:30:00Z"
gh="$(command -v gh 2>/dev/null)" || gh=""
case "$gh" in /*|[A-Za-z]:*) ;; *) stop "no gh on this machine's PATH: install GitHub's gh, then gh auth login" ;; esac
scratch="$(mktemp -d)" || stop "no scratch folder"
trap 'rm -rf "$scratch"' EXIT
: > "$scratch/missed"

# ---- the questions: each answer a file of lines, one record each, its fields between tabs --------------------------------
ask() {  # ask FILE WHAT PATH JQ: the answer's records in FILE; a question GitHub did not answer, named in « missed »
  MSYS_NO_PATHCONV=1 MSYS2_ARG_CONV_EXCL='*' "$gh" api --method GET --paginate "$3" --jq "$JQ $4" > "$scratch/$1" 2>/dev/null < /dev/null \
    || { : > "$scratch/$1"; echo "$2" >> "$scratch/missed"; return 1; }
}
asked=0
beside() {  # beside FILE WHAT PATH JQ: ask, side by side with the others, AT_ONCE of them at the most
  ask "$@" &
  asked=$((asked + 1))
  [ $((asked % AT_ONCE)) != 0 ] || wait
}
# A word of a closed shape or « other »; a name on one line, of printable characters that break no table; an instant in seconds.
JQ='def at: if type == "string" then (try fromdateiso8601 catch "") else "" end;
def word: if type == "string" and test("^[a-z][a-z_]{0,39}$") then . elif . == null then "" else "other" end;
def name: (. // "" | tostring | gsub("[^ -~]"; "") | gsub("\\|"; "/") | gsub("`"; "\u0027"))[0:100];
def row: map(if . == null then "" else tostring end) | join("\t");
def pin: (([.referenced_workflows[]? | select(.path | test("/run\\.yml@"))][0] // {}).sha // "")[0:7];
def run(kind): [kind, .id, (.event | word), (.created_at | at), (.updated_at | at), pin, (if .status == "completed" then .conclusion else "" end), .repository.id] | row;
def own: select((.head_repository.full_name // "" | ascii_downcase) == (.repository.full_name // "" | ascii_downcase));'

ask tree "the branch hive-state" "repos/$project/git/trees/hive-state" '[("'"$until_"'" | at), ([.tree[] | select(.path == "ledger.jsonl") | .sha][0])] | row' || stop "the branch hive-state of $project could not be read (is gh signed in? gh auth status; has a run worked there?)"
IFS=$'\t' read -r now blob < "$scratch/tree"
[[ "$blob" =~ ^[0-9a-f]{40}$ ]] || stop "$project has no ledger on its branch hive-state: no run has worked there yet"
ask ledger "the ledger" "repos/$project/git/blobs/$blob" '.content | gsub("\n"; "") | @base64d | split("\n")[] | select(length > 0) | (try fromjson catch empty) | select(type == "object")
  | select((.at | at) != "" and .at <= "'"$until_"'") | ["L", (.type | word), .at, (.at | at), .repo_id, (.task | name),
    (if .type != "expired" then (.result | word) elif has("released") then "given_back" elif .fault == true then "ended_by_the_hive" else "run_out" end), (.reason | word), (.deal | at),
    (if .type == "verdict" then ((.at | at) - 21600 | todateiso8601) else "" end), (if .type == "verdict" and .ruling != null then " (by a ruling)" else "" end)] | row' || stop "the ledger of $project could not be read"
[ -s "$scratch/ledger" ] || stop "the ledger of $project holds no line before $until_"
# (one page of the runs, never more: --paginate would go through them all)
MSYS_NO_PATHCONV=1 MSYS2_ARG_CONV_EXCL='*' "$gh" api --method GET "repos/$project/actions/workflows/hive.yml/runs?per_page=$RUNS&created=%3C$until_" --jq "$JQ .workflow_runs[] | own | run(\"R\")" \
  > "$scratch/latest" 2>/dev/null < /dev/null || stop "the runs of $project's hive.yml could not be read"
[ -s "$scratch/latest" ] || stop "$project's hive.yml has no run before $until_"

JOBS='.jobs[] | (.run_id | tostring) as $run | (.name | name) as $job | (["J", $run, $job, .conclusion, (.created_at | at), (.started_at | at), (.completed_at | at), .id] | row),
  (.steps[]? | ["S", $run, $job, .conclusion, (.started_at | at), (.completed_at | at), (.name | name)] | row)'
# The runs that wrote the last verdicts: for each, the first one begun in the six hours before it that ended after it
# (a verdict is dated as its run writes it, after the whole judging; GitHub ends a job after six hours).
count=0
while IFS=$'\t' read -r from to seconds; do
  count=$((count + 1))
  beside "judged.$count" "the run that wrote the verdict of $to" "repos/$project/actions/workflows/hive.yml/runs?per_page=100&created=$from..$to" \
    '[.workflow_runs[] | own | select((.updated_at | at) as $end | $end != "" and $end >= '"$seconds"')] | sort_by(.created_at) | .[0:1][] | run("O")'
done < <(awk -F '\t' '$2 == "verdict" && !seen[$3]++ { print $10 "\t" $3 "\t" $4 }' "$scratch/ledger" | tail -n "$VERDICTS")
# (A member's fork; or the project's own repository, whose owner is its own bee on branches hive-own/hive/…: there, that account's
# pushes alone are asked for, never the thousands of the runs'.)
own_id="$(head -n 1 "$scratch/latest" | cut -f8)"
for fork in $(awk -F '\t' '$2 == "deal" && $5 ~ /^[0-9]+$/ { last[$5] = NR } END { for (one in last) print last[one], one }' "$scratch/ledger" | sort -rn | head -n "$FORKS" | cut -d' ' -f2); do
  if [ "$fork" = "$own_id" ]; then by="&actor=${project%%/*}"; else by=""; fi
  beside "pushes.$fork" "the pushes to a member's fork" "repositories/$fork/activity?per_page=100$by" \
    '.[] | select(.timestamp <= "'"$until_"'") | select(.activity_type != "branch_deletion") | select(.ref | test("^refs/heads/(hive-own/)?hive/(ready$|submit/)"))
    | ["P", '"$fork"', (.timestamp | at), (.ref | sub("^refs/heads/(hive-own/)?hive/"; "") | name)] | row'
done
wait
cat "$scratch"/judged.* 2>/dev/null | sort -u > "$scratch/older"
sort -t $'\t' -k 4,4n "$scratch/latest" > "$scratch/runs"
awk -F '\t' 'NR == FNR { held[$2] = 1; next } !held[$2]' "$scratch/runs" "$scratch/older" | sort -t $'\t' -k 4,4n > "$scratch/apart"
for run in $(cut -f2 "$scratch/runs" "$scratch/apart"); do
  [[ "$run" =~ ^[0-9]{1,20}$ ]] && beside "jobs.$run" "the jobs of a run" "repos/$project/actions/runs/$run/jobs?per_page=100" "$JOBS"
done
wait
# The last judging job's log: the instants of its lines alone, and between two of them the stretches of ten seconds or more.
last="$(sort -t $'\t' -k 4,4n "$scratch/older" | tail -n 1 | cut -f2)" job=""
[ -z "$last" ] || job="$(awk -F '\t' '$1 == "J" && $3 ~ /judge/ && $4 != "skipped" { id = $8 } END { print id }' "$scratch/jobs.$last" 2>/dev/null)"
: > "$scratch/silences"
if [[ "$job" =~ ^[0-9]{1,20}$ ]]; then
  log() { MSYS_NO_PATHCONV=1 "$gh" api "$@" "repos/$project/actions/jobs/$job/logs" 2>/dev/null < /dev/null; }
  { log --allow-escape-sequences || log; } > "$scratch/log" || echo "the last judging job's log (GitHub keeps one 90 days)" >> "$scratch/missed"  # (an older gh has no such option, and needs none)
  awk -v run="$last" '
    function days(y, m, d,   era, yoe, doy) { if (m <= 2) y--; era = int(y / 400); yoe = y - era * 400; doy = int((153 * (m + (m > 2 ? -3 : 9)) + 2) / 5) + d - 1
      return era * 146097 + yoe * 365 + int(yoe / 4) - int(yoe / 100) + doy - 719468 }
    /36;1m|##\[/ { next }  # (the text of the step itself, and its marks: printed at once, not by what runs)
    match($0, /[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]T[0-9][0-9]:[0-9][0-9]:[0-9][0-9]\.[0-9]+Z /) { s = substr($0, RSTART, 19)
      now = days(substr(s, 1, 4) + 0, substr(s, 6, 2) + 0, substr(s, 9, 2) + 0) * 86400 + substr(s, 12, 2) * 3600 + substr(s, 15, 2) * 60 + substr(s, 18, 2)
      if (before != "" && now - before >= 10) printf "G\t%s\t%d\t%d\n", run, before, now - before
      before = now }' "$scratch/log" > "$scratch/silences"
fi

# ---- the page ----------------------------------------------------------------------------------------------------------
cat "$scratch"/pushes.* 2>/dev/null | sort -t $'\t' -k 3,3n > "$scratch/pushes"
cat "$scratch"/jobs.* > "$scratch/jobs" 2>/dev/null
awk -F '\t' -v project="$project" -v until_="$until_" -v now="$now" -v verdicts_shown="$VERDICTS" '
function add(key, value) { value_of[key, many[key]++] = value }
function sorted(key,   n, gap, i, k, v) { n = many[key] + 0; if (done[key]) return n; done[key] = 1
  for (gap = int(n / 2); gap > 0; gap = int(gap / 2)) for (i = gap; i < n; i++) { v = value_of[key, i]
    for (k = i; k >= gap && value_of[key, k - gap] > v; k -= gap) value_of[key, k] = value_of[key, k - gap]
    value_of[key, k] = v }
  return n }
function part(p, key,   n) { n = sorted(key); return n ? value_of[key, int(p * n + 0.999999) - 1] : "" }  # (the least value that a share p of them do not pass)
function t(s) { return s == "" ? "-" : s < 120 ? sprintf("%d s", s) : s < 7200 ? sprintf("%.1f min", s / 60) : s < 172800 ? sprintf("%.1f h", s / 3600) : sprintf("%.0f days", s / 86400) }
function line(label, key) { printf "| %s | %d | %s | %s | %s |\n", label, many[key], t(part(.5, key)), t(part(.9, key)), t(part(1, key)) }
function header(first) { printf "| %s | Times seen | Median | Nine in ten under | Longest |\n| --- | --- | --- | --- | --- |\n", first }
function by_name(list, n,   i, k, v) { for (i = 1; i < n; i++) { v = list[i]; for (k = i; k > 0 && list[k - 1] > v; k--) list[k] = list[k - 1]; list[k] = v } }
function by_median(list, n, kind,   i, k, v) { by_name(list, n)
  for (i = 1; i < n; i++) { v = list[i]; for (k = i; k > 0 && part(.5, kind list[k - 1]) + 0 < part(.5, kind v) + 0; k--) list[k] = list[k - 1]; list[k] = v } }
function told(count_of,   one, n, i, list, said) { n = 0; for (one in count_of) list[n++] = one; by_name(list, n)
  for (i = 0; i < n; i++) said = said (i ? ", " : "") list[i] " " count_of[list[i]]; return n ? said : "none" }
function ended_as(task, how) { if (!((task, how) in ends)) hows[task] = hows[task] (hows[task] == "" ? "" : "|") how; ends[task, how]++ }
function dealt_often(   one, n, i, k, most, list, how, parts_, text, said) { n = 0; for (one in deals_of) if (deals_of[one] >= 3) list[n++] = one; by_name(list, n)
  for (k = 0; k < n && k < 10; k++) { most = -1; for (i = 0; i < n; i++) if (list[i] != "" && (most < 0 || deals_of[list[i]] > deals_of[list[most]])) most = i
    one = list[most]; list[most] = ""; text = ""; parts_ = split(hows[one], how, "|"); for (i = 1; i <= parts_; i++) text = text (i > 1 ? ", " : "") how[i] " " ends[one, how[i]]
    said = said (k ? "; " : "") one " " deals_of[one] (text == "" ? "" : ": " text) }
  return n ? said : "none" }

$1 == "P" && $4 == "ready" { ask_at[$2, asks[$2]++] = $3; next }
$1 == "P" { sub(/^submit\//, "", $4); hand_at[$2, $4, hands[$2, $4]++] = $3; next }

$1 == "L" { lines++; types[$2]++; if (lines == 1) first_line = $3; last_line = $3; last_line_at = $4; fork = $5 }
$1 == "L" && $2 == "deal" { deals_of[$6]++ }
$1 == "L" && $2 == "deal" && fork != "" { if (!(fork in dealt)) members++; dealt[fork] = 1; asked = ""
  for (i = 0; i < asks[fork]; i++) if (ask_at[fork, i] <= $4) asked = ask_at[fork, i]
  if (asked != "" && asked > last_deal[fork] + 0) add("asked", $4 - asked); last_deal[fork] = $4
  if (fork in fresh) { delete fresh[fork]; add("between", $4 - verdict_of[fork]); if (asked != "" && asked >= verdict_of[fork]) add("to ask", asked - verdict_of[fork]) }
  next }
$1 == "L" && $2 == "verdict" { verdict_at[verdicts++] = $4; results[$7 ($8 == "" ? "" : " (" $8 ")") $11]++; ended_as($6, $7 ($8 == "" ? "" : " (" $8 ")") $11); last_verdict_at = $4 }
# (the verdict of a ruling is a second one, on a hand-in that has its own: how long that one took is counted once, with the first)
$1 == "L" && $2 == "verdict" && $11 != "" { shown[rows++] = "| " $3 " | " $6 " | " $7 ($8 == "" ? "" : ": " $8) $11 " | - | - | - |"; next }
$1 == "L" && $2 == "verdict" && fork != "" && $9 != "" { handed = ""
  for (i = 0; i < hands[fork, $6]; i++) if (hand_at[fork, $6, i] >= $9 && hand_at[fork, $6, i] <= $4) handed = hand_at[fork, $6, i]
  add("whole", $4 - $9); if (handed != "") { add("work", handed - $9); add("wait", $4 - handed) }
  shown[rows++] = "| " $3 " | " $6 " | " $7 ($8 == "" ? "" : ": " $8) " | " t(fork in verdict_of ? $9 - verdict_of[fork] : "") " | " t(handed == "" ? "" : handed - $9) " | " t(handed == "" ? "" : $4 - handed) " |"
  verdict_of[fork] = $4; fresh[fork] = 1; next }  # (fresh: the next deal is the first since that verdict)
# (an « expired » line ends a deal in one of three ways: its time ran out, its member gave it back, or the hive ended it at no fault of the member)
$1 == "L" && $2 == "expired" && $9 != "" { add($7, $4 - $9); if ($7 == "run_out") ran_out[$6]++; if ($7 == "given_back") given_back[$6]++
  ended_as($6, $7 == "run_out" ? "run out" : $7 == "given_back" ? "given back" : "ended by the hive") }
$1 == "L" { next }

$1 == "R" || $1 == "O" { runs[many_runs++] = $2; created[$2] = $4; updated[$2] = $5; pin[$2] = $6 == "" ? "?" : $6; ended[$2] = $7; if ($1 == "R") { event[$2] = $3; used = pin[$2] } next }
# A verdict is written by the first run begun that spans it: the runs go one at a time, and a later one that spans it too was waiting.
function read_runs(   i, k, id) { runs_read = 1
  for (k = 0; k < verdicts; k++) for (i = 0; i < many_runs; i++) { id = runs[i]; if (verdict_at[k] >= created[id] - 5 && verdict_at[k] <= updated[id] + 5) { wrote[id] = 1; break } }
  for (i = 0; i < many_runs; i++) { id = runs[i]; judged = id in wrote; if (id in event) latest++; if (!judged && ended[id] == "cancelled") continue
    if (id in event && pin[id] == used) events[event[id]]++
    if (id in event) { if (before != "" && pin[id] == used) add("apart", created[id] - before); before = created[id] }
    if (ended[id] == "" || (!judged && pin[id] != used)) continue
    kind_of[id] = judged ? "judged" : "idle"; with[kind_of[id]]++; if (judged) pins["`" pin[id] "`"]++; if (judged && pin[id] != used) older = 1
    note(kind_of[id], "**the whole run**", updated[id] - created[id]) } }
function note(kind, name, value) { if (!((kind, name) in met)) { met[kind, name] = 1; part_of[kind, parts[kind]++] = name } add(kind name, value) }
$1 == "J" || $1 == "S" { if (!runs_read) read_runs(); if (!($2 in kind_of) || $4 == "skipped" || $5 == "" || $6 == "") next; sub(/^hive \/ /, "", $3) }
$1 == "J" { if ($7 == "") next; note(kind_of[$2], "**" $3 "**", $7 - $6); if ($6 >= $5) { if (!($3 in queued)) { queued[$3] = 1; queue[queues++] = $3 } add("queue" $3, $6 - $5) } next }
$1 == "S" { place = steps[$2]++ + 0; step_name[$2, place] = $3 ": " $7; step_from[$2, place] = $5; step_to[$2, place] = $6; note(kind_of[$2] " steps", "step " $3 ": " $7, $6 - $5); next }
$1 == "G" { in_step = "?"; most = -1  # (the step that held the most of that silence)
  for (i = 0; i < steps[$2]; i++) if (step_name[$2, i] ~ /judge/) { from = step_from[$2, i] > $3 ? step_from[$2, i] : $3; to = step_to[$2, i] < $3 + $4 ? step_to[$2, i] : $3 + $4
    if (to - from >= 0 && to - from > most) { most = to - from; in_step = step_name[$2, i] } }
  silence[silences++] = "| " t($4) " | " in_step " |"; next }
$1 == "M" { missed[$2]++; misses++; next }

function table(kind, title,   i, n, k, list) { if (!with[kind]) return
  printf "\n### %s: %d\n\n", title, with[kind]
  if (kind == "judged" && older) printf "They ran the hive at %s: another commit than its latest run (`%s`), so a step may have changed since.\n\n", told(pins), used
  header("Part"); n = 0; for (i = 0; i < parts[kind]; i++) list[n++] = part_of[kind, i]
  by_median(list, n, kind); for (i = 0; i < n; i++) line(list[i], kind list[i])
  kind = kind " steps"; n = 0; for (i = 0; i < parts[kind]; i++) if (part(.9, kind part_of[kind, i]) >= 5) list[n++] = part_of[kind, i]
  by_median(list, n, kind); for (i = 0; i < n && i < 9; i++) line(list[i], kind list[i]) }

END { if (!runs_read) read_runs()
  printf "# %s: the facts as of %s\n\n", project, until_
  printf "The last verdict is %s old, the last line of the ledger %s. The hive at the commit its latest run ran: `%s`.\n", (last_verdict_at == "" ? "(none yet)" : t(now - last_verdict_at)), t(now - last_line_at), used  # (in parentheses: macOS\047s awk takes no bare comparison in what printf is given)
  print "\n## 1. The path of a task, as the ledger and GitHub date it\n"; header("Stretch")
  line("a verdict to the same member\047s next ask (the member, or a wait for a task to be there: the hive\047s runs have no part in it)", "to ask")
  line("an ask\047s push to its deal (the wait for a run, then its plan; and a judging, where the ask was pushed with a hand-in)", "asked"); line("**a verdict to the same member\047s next deal, whole**", "between")
  line("a deal to its hand-in (the session\047s start, the work, the member\047s own check)", "work"); line("a hand-in to its verdict (the wait for a run, then plan, record, judge, apply)", "wait")
  line("**a deal to its verdict, whole**", "whole"); line("a deal left to run out, nothing handed in, whole", "run_out"); line("a deal its member gave back, whole", "given_back")
  print "\nThe last verdicts:\n\n| Verdict at | Task | Result | Before its deal, since the member\047s last verdict | Deal to hand-in | Hand-in to verdict |\n| --- | --- | --- | --- | --- | --- |"
  for (i = rows > verdicts_shown ? rows - verdicts_shown : 0; i < rows; i++) print shown[i]
  printf "\n## 2. Its runs\n\nAmong the last %d, those with the hive at `%s`: started by %s; from the start of one to the next, median %s, nine in ten under %s.\n", latest, used, told(events), t(part(.5, "apart")), t(part(.9, "apart"))
  print "A job « next » only waits, on purpose, until the next run is due (`next_minutes`): its time, and the whole run\047s with it, is no work."
  table("judged", "The last runs in which a verdict was written"); table("idle", "Runs without a verdict")
  print "\n### Waiting for a machine of GitHub\047s, by job\n"; header("Job"); by_name(queue, queues); for (i = 0; i < queues; i++) line(queue[i], "queue" queue[i])
  print "\n### Where the last judging job\047s log is silent for ten seconds or more\n\n| Silent for | The step it was in |\n| --- | --- |"
  for (i = 0; i < silences; i++) print silence[i]; if (!silences) print "| - | nowhere, or no log read |"
  printf "\n## 3. Its ledger: %d lines, %s to %s\n\n- Lines: %s. Members dealt a task: %d.\n- Verdicts: %s.\n- Tasks dealt three times or more, with what came of them (ten at most): %s.\n- Deals left to run out, by task: %s.\n- Deals given back, by task: %s.\n- Deals the hive ended itself (a task closed, a pause, a fork it could not read): %d.\n", lines, first_line, last_line, told(types), members, told(results), dealt_often(), told(ran_out), told(given_back), many["ended_by_the_hive"]
  print "\n## 4. What nothing here says\n\n- How a member\047s time goes between its deal and its hand-in: its work and its own check are not told apart. Time the check (the guide says how)."
  print "- What the judging does while its log is silent: `hive.py measure` times the phases it knows, and what they leave of the whole is worth finding."
  if (misses) { print "\n**Not read, GitHub having given no answer** (what rests on it above is missing, not zero):\n"; for (one in missed) printf "- %s%s\n", one, (missed[one] > 1 ? " (" missed[one] " times)" : "") } }
' "$scratch/pushes" "$scratch/ledger" "$scratch/apart" "$scratch/runs" "$scratch/jobs" "$scratch/silences" <(sed "s/^/M$(printf '\t')/" "$scratch/missed") 
