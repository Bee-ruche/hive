#!/usr/bin/env bash
# The merges with no stake, made by the architect's AI with no typed yes (the founder's decision of 20 December 2026:
# the AI or the controller merges them; the person keeps three acts, publishing alone, opening, and moving the pin;
# docs/architect.md, "Merging what your AI prepares"; .claude/skills/bee-architect/SKILL.md, "The merges your AI makes"):
#
#   routine-merge.sh <owner/name> sync    <pull request> <head>   the published branch brought into the hive's, from hive-pr/sync
#   routine-merge.sh <owner/name> backlog <pull request> <head>   the backlog's next lines, from hive-pr/backlog, hive/backlog.jsonl alone
#   routine-merge.sh <owner/name> repair  <pull request> <head>   a launch's mend, while the project is still paused
#   each with [--wait <minutes>] after them: run again every 45 seconds while the answer is WAIT, that many minutes at most
#   (1 to 120), everything below read afresh each time; only the last line is printed, with its exit code
#
# <head> is the pull request's head as the AI read it and showed it to the person, forty hexadecimal digits. Each kind
# merges only what it says it is, read on GitHub, and stops (REFUSED, nothing merged) on anything else, saying that the
# person merges it then, with merge.sh:
#   - every kind: a pull request open, no draft, of the project's own repository, from a branch hive-pr/<one word> (never
#     hive-pr/unpause, launch.sh's own), opened by the account gh answers as, its head the very commit given, mergeable as
#     GitHub computes it with the rules of its base (clean: its required checks passed);
#   - sync: from hive-pr/sync into the hive's branch (hive/project.json's "branch" on the published branch), its head a
#     commit the published branch holds (GitHub's compare): it brings nothing the published branch lacks, whatever paths;
#   - backlog: from hive-pr/backlog into the published branch, its one file hive/backlog.jsonl (no other, no rename, a
#     plain file), each commit authored and committed by that account (as GitHub links them), none a merge; each of its
#     lines a task with an id of its own, and none it adds under an id a published task holds already (a cut took it since);
#   - repair: from hive-pr/<word> into the published branch while hive/project.json there says "paused": true and the
#     launch is not over (no pull request into the published branch from launch.sh's hive-pr/unpause or from a publication
#     ever merged: a pause the person sets later on a running project is theirs); no change, its case aside, of the judge
#     (bee/), of hive/ (the settings, the orders), of a CODEOWNERS, nor anywhere in a path of a name that begins with a
#     dot (.github/, what runs, when, with which rights, the pin included; an agent's settings, .claude/, .cursor*…) or of
#     a file an agent reads as its instructions (CLAUDE.md, AGENTS.md, a SKILL.md…, whatever its extension: guarded,
#     below), nor of a path hive/project.json's "protected" there names (covered, below): the person's; no submodule and no link among what it changes (GitHub's tree at that head); each commit authored and
#     committed by that account, none a merge; 100 files at most.
#   - backlog and repair: what they bring is read at the head given (GitHub's compare of the base branch with it), and, as
#     GitHub links a commit to an account by its address alone, each commit is signed and verified for that account, or
#     no other account (collaborator, organization owner, team) and no deploy key may push to the repository, read live.
# Then it reads the pull request again (its mergeability and, for a mend, the pause, too), merges it plainly (a merge
# commit, its title and message this script's own; never --admin, never --auto) with gh pr merge --match-head-commit
# <head>, so that GitHub itself refuses a head that moved, reads it back merged, and deletes its branch hive-pr/... .
# Never run by the controller's session (its rights do not name it, and it refuses where HIVE_CONTROLLER_PROJECT is set):
# the controller merges by publish.sh and cutter.sh alone. A guard against error and against text that steers an AI, as
# the account is the person's own: what that account may merge, GitHub decides.
#
# One line on its standard output, « <WORD> <kind> name=value…: what next », and its exit code:
#   0 MERGED (or DONE: merged already; « MERGED … read=failed » where gh merged it and reading it back failed); 2 REFUSED (the person merges it, with merge.sh) or CANNOT (gh, GitHub);
#   11 WAIT (GitHub has not computed its mergeability yet, a check runs, or, for a sync or the backlog, a run of the hive plans,
#   records, judges or writes, whose answers a merge would throw away: run it again in a few minutes, or with --wait).
# tools/hive/test_hive.py (TestTheRoutineMerge) runs it with a stand-in for gh.
{ builtin set +x +v +a +e +u +o pipefail; builtin unset BASH_ENV ENV CDPATH; } 2>/dev/null
builtin unset GH_HOST GH_REPO GH_ENTERPRISE_TOKEN GITHUB_ENTERPRISE_TOKEN GH_DEBUG DEBUG GH_PAGER GH_PATH GH_FORCE_TTY PAGER GIT_PAGER
for imported in $(builtin compgen -A function); do builtin unset -f "$imported"; done
set -u
export LC_ALL=C GH_PROMPT_DISABLED=1 GH_NO_UPDATE_NOTIFIER=1

kind="${2:-}"
line() { printf '%s %s%s: %s\n' "$1" "${kind:-merge}" "${2:+ $2}" "$3"; exit "$4"; }
refused() { line REFUSED "$1" "$2: not a merge with no stake; the person merges it, in their own terminal (bash ~/.hive/architect/tools/hive/merge.sh $project ${number:-<n>})" 2; }
shown() { printf '%s' "$1" | LC_ALL=C tr -c ' -~' '?' | head -c 200; }
bounded() { if command -v timeout > /dev/null 2>&1; then timeout "$@"; else shift; "$@"; fi; }  # (macOS has no timeout)
branchy() { [[ "$1" =~ ^[A-Za-z0-9][A-Za-z0-9._/+-]{0,254}$ && ! "$1" =~ \.\. ]]; }

[ $# -eq 4 ] || { [ $# -eq 6 ] && [ "$5" = --wait ]; } \
  || { kind=""; line REFUSED "" "routine-merge.sh <owner/name> sync|backlog|repair <pull request> <head> [--wait <minutes>]" 2; }
project="$1" number="$3" head="$4" wait_=""
[[ "$project" =~ ^[A-Za-z0-9]([A-Za-z0-9-]{0,37}[A-Za-z0-9])?/[A-Za-z0-9._-]{1,100}$ && ! "$project" =~ \.[Gg][Ii][Tt]$ && ! "$project" =~ /\.+$ ]] \
  || { kind=""; line REFUSED "" "the project as owner/name" 2; }
case "$kind" in sync|backlog|repair) ;; *) kind=""; line REFUSED "" "a kind of merge with no stake: sync, backlog or repair" 2 ;; esac
[[ "$number" =~ ^[1-9][0-9]{0,8}$ ]] || line REFUSED "" "a pull request is named by its number alone" 2
[[ "$head" =~ ^[0-9a-f]{40}$ ]] || line REFUSED "pr=$number" "its head as you read it: forty lower-case hexadecimal digits" 2
[ -z "${HIVE_CONTROLLER_PROJECT:-}" ] || line REFUSED "pr=$number" "the controller's session merges by publish.sh and cutter.sh alone" 2
if [ $# -eq 6 ]; then
  wait_="$6"
  [[ "$wait_" =~ ^[1-9][0-9]{0,2}$ ]] && [ "$wait_" -le 120 ] || line REFUSED "pr=$number" "--wait: a number of minutes, 1 to 120" 2
  # (each call is this script run again without --wait, as publish.sh's and cutter.sh's: one line and one exit code each, the
  # last one said; HIVE_WAITING, this one's process and its shell's, tells it that it is waited for: waited_for)
  slept=0 SECONDS=0
  while :; do
    said="$(HIVE_WAITING="$$ $PPID" "$BASH" "${BASH_SOURCE[0]}" "$project" "$kind" "$number" "$head")"; code=$?
    # (5, waited_for's alone: this one goes on, and the shell it was started from has ended, as one that detached it by nohup or « & »)
    again_="run it again"
    [ "$code" != 5 ] || again_="the shell it was started from has ended: run it again from one that stays open until it ends (an AI session: a background task of its own, no nohup)"
    [ -n "$said" ] || line CANNOT "pr=$number commit=$head" "a call ended with no word (exit code $code): $again_" 2
    [ "$code" = 11 ] && [ "$SECONDS" -lt $((wait_ * 60)) ] && [ "$slept" -lt $((wait_ * 60)) ] || break
    sleep 45; slept=$((slept + 45))
    [ "$SECONDS" -lt $((wait_ * 60 + 120)) ] || break  # (this machine slept meanwhile: no call made hours late)
  done
  printf '%s\n' "$said"
  exit "$code"
fi
waited_for() {  # ends this call (5) where a waiting one started it, and that one, or the shell it was started from, is gone, stopped:
  # nothing more is asked nor merged (as publish.sh's github, which says why that shell too). Never in a $(…)
  local waits_
  for waits_ in ${HIVE_WAITING:-}; do
    [ "$waits_" -le 1 ] || kill -0 "$waits_" 2> /dev/null || case "$(LC_ALL=C; kill -0 "$waits_" 2>&1)" in *"not permitted"*) ;; *) exit 5 ;; esac
  done
}
lower="$(printf '%s' "$project" | tr '[:upper:]' '[:lower:]')"

gh="$(command -v gh 2>/dev/null)" || gh=""
case "$gh" in /*|[A-Za-z]:*) ;; *) line CANNOT "pr=$number" "no gh on this machine's PATH" 2 ;; esac
scratch="$(mktemp -d)" || line CANNOT "pr=$number" "no scratch folder" 2
trap 'rm -rf "$scratch"' EXIT
cd "$scratch" || line CANNOT "pr=$number" "no scratch folder"  2  # (gh pr merge touches no clone of the person's from here)
said_gh() { shown "$(head -c 600 "$scratch/said" 2>/dev/null | tr '\n' ' ')"; }
api() { bounded 120 "$gh" api --hostname github.com "$@" 2> "$scratch/said"; }
# unread WORD FIELDS TEXT CODE: the line of a question GitHub did not answer as read; once gh has said it merged
# (merged_said), the merge is made and only its reading back failed: said so, never a CANNOT or a WAIT that would have it
# tried again
unread() {
  [ -z "${merged_said:-}" ] \
    || line MERGED "pr=$number commit=$head read=failed" "merged (gh said so; or put in a merge queue), but reading it back failed ($3): its branch $merged_ref is left; see it with gh pr view $number --repo $project" 0
  line "$@"
}
asked() {  # asked VAR WHAT PATH JQ: GitHub's answer in VAR, or the line (never in a $(…), where its exit would end that alone):
  # GitHub refused (CANNOT) or did not answer (WAIT)
  local got__
  [ -n "${merged_said:-}" ] || waited_for  # (once merged, what is left is to read it back and to delete its branch)
  if got__="$(api "$3" --jq "$4")"; then printf -v "$1" '%s' "$got__"; return 0; fi
  case "$(cat "$scratch/said" 2>/dev/null)" in
    *"rate limit"*|*"HTTP 429"*) unread WAIT "pr=$number asked=$2" "GitHub answers this account no more for now (its rate limit): run it again later" 11 ;;
    *"HTTP 4"[0-9][0-9]*) unread CANNOT "pr=$number asked=$2" "GitHub refused the question: $(said_gh)" 2 ;;
    *) unread WAIT "pr=$number asked=$2" "GitHub did not answer now: run it again in a few minutes" 11 ;;
  esac
}

asked login user user .login
[[ "$login" =~ ^[A-Za-z0-9]([A-Za-z0-9-]{0,37}[A-Za-z0-9])?$ ]] || line CANNOT "pr=$number" "gh answers as no account here (gh auth status)" 2
me="$(printf '%s' "$login" | tr '[:upper:]' '[:lower:]')"
asked published repository "repos/$project" .default_branch
branchy "$published" || line CANNOT "pr=$number" "the published branch's name is of a shape this script does not read" 2
# (the settings on the published branch, as GitHub holds them now, read as JSON as launch.sh reads them: the hive's
# branch (main where none is named, as hive.py), and whether the project is paused (true alone))
SETTINGS_JQ='.content | gsub("\n"; "") | @base64d | fromjson | [(.branch // "main"), (.paused == true | tostring)] | join(" ")'
asked settings settings "repos/$project/contents/hive/project.json?ref=$published" "$SETTINGS_JQ"
read -r hive paused <<<"$settings"
branchy "${hive:-}" && [ "$hive" != "$published" ] && [[ "${paused:-}" =~ ^(true|false)$ ]] \
  || line CANNOT "pr=$number" "hive/project.json on $published names no hive's branch of a shape this script reads" 2

now="$(date -u +%s)"
[[ "$now" =~ ^[0-9]{9,11}$ ]] || line CANNOT "pr=$number" "the date of this machine does not give the time" 2
# The pull request, as GitHub holds it now: its fields, each without a space (the last: « young », changed less than ten
# minutes ago, a push of its head included: its checks may not be on GitHub yet).
PULL_JQ='[.state, (.draft | tostring), (.merged | tostring), ((.head.repo.full_name // "-") | ascii_downcase), .head.sha, .head.ref, .base.ref,
  ((.user.login // "-") | ascii_downcase), (.commits | tostring), (.changed_files | tostring), (.mergeable | tostring), (.mergeable_state // "unknown"),
  (if .updated_at != null and (('"$now"' - (.updated_at | fromdateiso8601)) > 600) then "old" else "young" end)]
  | map(tostring) | join(" ")'
pull() {
  local said_
  asked said_ pull "repos/$project/pulls/$number" "$PULL_JQ"
  read -r p_state p_draft p_merged p_from p_head p_ref p_base p_by p_commits p_files p_mergeable p_merge p_age <<<"$said_"
  [[ "${p_state:-}" =~ ^(open|closed)$ && "${p_draft:-}" =~ ^(true|false)$ && "${p_merged:-}" =~ ^(true|false)$ && "${p_head:-}" =~ ^[0-9a-f]{40}$
     && "${p_commits:-}" =~ ^[0-9]{1,6}$ && "${p_files:-}" =~ ^[0-9]{1,6}$ && "${p_mergeable:-}" =~ ^(true|false|null)$ && "${p_merge:-}" =~ ^[a-z_]{1,20}$ && "${p_age:-}" =~ ^(old|young)$ ]] \
    && branchy "${p_ref:-}" && branchy "${p_base:-}" || unread CANNOT "pr=$number" "GitHub's answer on the pull request is of a shape this script does not read" 2
}
pull
[ "$p_from" = "$lower" ] || refused "pr=$number" "its head is a branch of another repository ($(shown "$p_from"))"
[ "$p_by" = "$me" ] || refused "pr=$number" "another account opened it ($(shown "$p_by")), not $login, as which gh answers here"
if [ "$p_merged" = true ]; then
  [ "$p_head" = "$head" ] || refused "pr=$number" "it was merged at another head (${p_head:0:12}) than the one given"
  line DONE "pr=$number commit=$head" "merged already, from $p_ref into $p_base: nothing merged now" 0
fi
[ "$p_state" = open ] || refused "pr=$number" "it is closed"
[ "$p_draft" = false ] || refused "pr=$number" "it is a draft"
[ "$p_head" = "$head" ] || refused "pr=$number commit=$p_head" "its head moved since it was read (${head:0:12} given): read its diff again, and show it to the person"
[[ "$p_ref" =~ ^hive-pr/[a-z0-9][a-z0-9-]{0,39}$ ]] && [ "$p_ref" != hive-pr/unpause ] \
  || refused "pr=$number" "its branch is $(shown "$p_ref"), not one of the guide's hive-pr/<one word>"

# range_read: what the merge of the given head brings, read once at that very head (GitHub's compare of the base branch
# with it, never the pull request's head of the moment): its files, one a line « <status>\t<name>\t<previous name or -> »
# in $scratch/files (a name of anything but printable ASCII, a tab or a line's end included, or the name « - », is « odd »), and its commits,
# one a line « <sha> <author> <committer> <parents> <verified> » in $scratch/commits; 100 of each at most, each list
# read whole or refused
range_read() {
  local range_ total_ count_
  [ "$p_files" -ge 1 ] && [ "$p_files" -le 100 ] || refused "pr=$number" "$p_files files: one to a hundred"
  [ "$p_commits" -ge 1 ] && [ "$p_commits" -le 100 ] || refused "pr=$number" "$p_commits commits: one to a hundred"
  asked range_ compare "repos/$project/compare/$p_base...$head?per_page=100" \
    '"total \(.total_commits) \(.files | length)",
     (.files[] | if ((.filename | test("\\A[ -~]{1,400}\\z")) and ((.previous_filename // "-") | test("\\A[ -~]{1,400}\\z"))
                     and .filename != "-" and .previous_filename != "-")
                 then "file \(.status)\t\(.filename)\t\(.previous_filename // "-")" else "file odd\todd\todd" end),
     (.commits[] | "commit \(.sha) \((.author.login // "-") | ascii_downcase) \((.committer.login // "-") | ascii_downcase) \(.parents | length) \(.commit.verification.verified == true)")'
  read -r _ total_ count_ <<<"$(printf '%s\n' "$range_" | grep -m 1 '^total ')"
  [[ "${total_:-}" =~ ^[0-9]{1,6}$ && "${count_:-}" =~ ^[0-9]{1,6}$ ]] || line CANNOT "pr=$number" "GitHub's comparison is of a shape this script does not read" 2
  printf '%s\n' "$range_" | sed -n 's/^file //p' > "$scratch/files"
  printf '%s\n' "$range_" | sed -n 's/^commit //p' > "$scratch/commits"
  [ "$count_" = "$p_files" ] && [ "$(grep -c . "$scratch/files" || true)" = "$count_" ] \
    || refused "pr=$number" "its files at that head could not all be listed ($count_ read, $p_files said)"
  [ "$total_" = "$p_commits" ] && [ "$(grep -c . "$scratch/commits" || true)" = "$total_" ] \
    || refused "pr=$number" "its commits at that head could not all be read ($total_ read, $p_commits said)"
  ! grep -q '^odd' "$scratch/files" || refused "pr=$number" "a file's name holds a character this script does not read (not printable ASCII, or the name « - »)"
}

# sole_pusher: 0 when no account but the one gh answers as may push to the repository, read live (its collaborators with
# push, maintain or admin, an organization's owners and teams included, as GitHub lists them; no deploy key that writes);
# otherwise the refusal, saying which. (Apps installed with write access, and the repository's own workflows, are the
# person's settings: not read here.)
sole_pusher() {
  local pushers_ keys_ count_ unread_ writing_ other_=""
  asked pushers_ collaborators "repos/$project/collaborators?affiliation=all&per_page=100" \
    '"\(length) \([.[] | select(.permissions == null)] | length) " + ([.[] | select(.permissions.push == true or .permissions.maintain == true or .permissions.admin == true) | .login | ascii_downcase] | join(" "))'
  read -r count_ unread_ pushers_ <<<"$pushers_"
  [[ "${count_:-}" =~ ^[0-9]{1,3}$ && "${unread_:-}" =~ ^[0-9]{1,3}$ ]] || line CANNOT "pr=$number" "GitHub's list of collaborators is of a shape this script does not read" 2
  [ "$count_" -lt 100 ] || refused "pr=$number" "a hundred collaborators or more: who else may push could not be read whole"
  [ "$unread_" = 0 ] || refused "pr=$number" "GitHub gave no rights for $unread_ collaborator(s): who else may push could not be read whole"
  for word_ in ${pushers_:-}; do [ "$word_" = "$me" ] || other_="$other_${other_:+ }$(shown "$word_")"; done
  [ -z "$other_" ] || refused "pr=$number" "its commits are not signed (GitHub's verified) by $login, and other accounts may push to $project ($other_): GitHub links a commit to an account by its address alone"
  asked keys_ keys "repos/$project/keys?per_page=100" '"\(length) \([.[] | select(.read_only != true)] | length)"'
  read -r count_ writing_ <<<"$keys_"
  [[ "${count_:-}" =~ ^[0-9]{1,3}$ && "${writing_:-}" =~ ^[0-9]{1,3}$ ]] || line CANNOT "pr=$number" "GitHub's list of deploy keys is of a shape this script does not read" 2
  [ "$count_" -lt 100 ] && [ "$writing_" = 0 ] \
    || refused "pr=$number" "its commits are not signed (GitHub's verified) by $login, and a deploy key may push to $project: GitHub links a commit to an account by its address alone"
}

# commits_mine: each commit of the range authored and committed by the account gh answers as, as GitHub links them, none
# a merge; and, as GitHub links a commit to an account by its address alone, each signed and verified for that account
# (GitHub's verification), or no other account able to push to the repository (sole_pusher)
commits_mine() {
  local unsigned_=""
  while read -r sha_ author_ committer_ parents_ verified_; do
    [[ "$sha_" =~ ^[0-9a-f]{40}$ && "${verified_:-}" =~ ^(true|false)$ ]] || line CANNOT "pr=$number" "GitHub's list of commits is of a shape this script does not read" 2
    [ "$author_" = "$me" ] && [ "$committer_" = "$me" ] \
      || refused "pr=$number" "its commit ${sha_:0:12} is not authored and committed by $login as GitHub links it (author $(shown "$author_"), committer $(shown "$committer_")): a commit made with another address than the account's, or on GitHub's site"
    [ "$parents_" = 1 ] || refused "pr=$number" "its commit ${sha_:0:12} is a merge"
    [ "$verified_" = true ] || unsigned_=1
  done < "$scratch/commits"
  [ -z "$unsigned_" ] || sole_pusher
}

# guarded: 0 when a path, its case aside, is the person's to change: the judge (bee/), the settings and the orders (hive/),
# who must review what (a CODEOWNERS), and, anywhere in the path, any name that begins with a dot (.github/, what runs and
# with which rights; an agent's settings and instructions, .claude/, .cursor*, .junie/, .mcp.json, .augment-guidelines…;
# .gitattributes, .gitmodules, the hooks of .husky/…) or of the families of the files an agent reads as its instructions,
# whatever their extension or none (CLAUDE.md, CLAUDE.txt, AGENTS.md, AGENTS.override.md, AGENTS.markdown, agent.md,
# GEMINI.md, replit.md, a SKILL.md…, opencode.json): a superset of hive.py's PROTECTED_NAMES and PROTECTED_DIRS, which
# tools/hive/test_hive.py holds it to. Each part is read as a Windows checkout writes it, its trailing dots and spaces
# dropped; a backslash, a colon or a tilde is no name of a mend's.
GUARDED_STEMS="claude agent agents gemini qwen crush warp junie replit opencode codex airules conventions copilot-instructions skill codeowners"
guarded() {
  local lower_ rest_ part_ stem_ norm_=""
  lower_="$(printf '%s' "$1" | tr '[:upper:]' '[:lower:]')"
  case "$lower_" in *\\*|*:*|*~*) return 0 ;; esac
  rest_="$lower_"
  while :; do
    part_="${rest_%%/*}"
    case "$part_" in .*|" "*) return 0 ;; esac
    while [[ "$part_" == *[.\ ] ]]; do part_="${part_%?}"; done  # (as a Windows checkout writes it)
    norm_="$norm_${norm_:+/}$part_"
    case "$part_" in .*) return 0 ;; esac
    for stem_ in $GUARDED_STEMS; do
      case "$part_" in "$stem_"|"$stem_".*|"$stem_"*.md) return 0 ;; esac
    done
    [ "$rest_" != "${rest_#*/}" ] || break
    rest_="${rest_#*/}"
  done
  case "$norm_" in bee|bee/*|hive|hive/*) return 0 ;; esac
  return 1
}

# covered: 0 when one of the project's own protected patterns (hive/project.json's "protected" on the published branch, in
# $scratch/protected, lower-cased: its tests, its judge, a script its CI runs) covers a path, as hive.py's matches() reads
# them (an exact path, « dir/** » for everything below, or a pattern of * and ? on the whole path), its case aside, as it
# is and as a Windows checkout writes it
covered() {
  local low_ form_ p_
  low_="$(printf '%s' "$1" | tr '[:upper:]' '[:lower:]')"
  while IFS= read -r p_; do
    [ -n "$p_" ] || continue
    for form_ in "$low_" "$(printf '%s' "$low_" | sed -E 's/[. ]+(\/|$)/\1/g')"; do
      if [[ "$p_" == */\*\* ]]; then
        [[ "$form_" == "${p_%/\*\*}" || "$form_" == "${p_%\*\*}"* ]] && return 0
      else
        [[ "$form_" == $p_ ]] && return 0
      fi
    done
  done < "$scratch/protected"
  return 1
}
# (the patterns as JSON, as launch.sh reads the settings: each a line « pattern <it> », or « odd » for one this script does
# not read alike, none in a shape hive.py does not take (a list of strings, where it is said at all) or with a bracket, a backslash, a parenthesis or a bar, which a
# pattern of bash reads otherwise than one of Python's fnmatch)
PROTECTED_JQ='.content | gsub("\n"; "") | @base64d | fromjson | (if has("protected") then .protected else [] end)
  | if type == "array" then (.[] | if type == "string" and test("\\A[ -~]{1,200}\\z") and (test("[\\[\\\\()|]") | not) then "pattern \(.)" else "odd" end)
    else "odd" end'

# launch_not_over: "paused": true is also the person's own pause of a project that runs; a launch's mend is merged only
# while the launch has not lifted the pause yet, nor anything been published: no pull request into the published branch,
# among its last hundred closed ones, from launch.sh's hive-pr/unpause or from a publication's publish/<sha> that was
# merged (a hundred closed already: no launch's any more)
launch_not_over() {
  local closed_ count_ done_
  asked closed_ closed "repos/$project/pulls?state=closed&base=$published&per_page=100" \
    '"\(length) \([.[] | select(.merged_at != null and ((.head.ref // "") as $r | $r == "hive-pr/unpause" or ($r | startswith("publish/"))))] | length)"'
  read -r count_ done_ <<<"$closed_"
  [[ "${count_:-}" =~ ^[0-9]{1,3}$ && "${done_:-}" =~ ^[0-9]{1,3}$ ]] || line CANNOT "pr=$number" "GitHub's list of closed pull requests is of a shape this script does not read" 2
  [ "$count_" -lt 100 ] || refused "pr=$number" "a hundred pull requests into $published are closed already: no launch's mend any more"
  [ "$done_" = 0 ] || refused "pr=$number" "the pause was lifted once by the launch, or a publication merged: this project's pause is the person's, and so is a mend of $published"
}

# ids_at VAR REF NAME: the ids of the tasks hive/NAME lists at REF, one a line (« ? » for a line that is none; empty for no such
# file). Read as a blob: GitHub's contents give no text past a megabyte
# (split and join, for gsub takes half a minute there)
IDS_JQ='.content | split("\n") | join("") | @base64d | split("\n")[] | select(test("[^ \t\r]")) | (fromjson? // {})
  | if type == "object" and (.id | type) == "string" and (.id | length <= 80 and test("^[a-z0-9]+(-[a-z0-9]+)*-[0-9]{4}$")) then .id else "?" end'
ids_at() {
  local blob_
  asked blob_ contents "repos/$project/contents/hive?ref=$2" "[.[] | select(.name == \"$3\") | .sha] | first // \"none\""
  printf -v "$1" '%s' ""
  [ "$blob_" != none ] || return 0
  [[ "$blob_" =~ ^[0-9a-f]{40}$ ]] || line CANNOT "pr=$number asked=contents" "an answer of a shape this script does not read" 2
  asked "$1" blob "repos/$project/git/blobs/$blob_" "$IDS_JQ"
}

case "$kind" in
  sync)
    [ "$p_ref" = hive-pr/sync ] || refused "pr=$number" "a sync comes from hive-pr/sync, not $(shown "$p_ref")"
    [ "$p_base" = "$hive" ] || refused "pr=$number" "a sync goes into the hive's branch, $hive, not $(shown "$p_base")"
    # (the published branch holds its head: the commit, and every commit under it, is the published branch's already)
    asked held compare "repos/$project/compare/$head...$published?per_page=1" .status
    case "$held" in identical|ahead) ;; *) refused "pr=$number" "the published branch does not hold its head ($held): it would bring what $published lacks" ;; esac
    asked held compare "repos/$project/compare/$head...$hive?per_page=1" .status
    case "$held" in identical|ahead) line DONE "pr=$number commit=$head" "the hive's branch holds its head already: nothing to merge (close it)" 0 ;; esac ;;
  backlog)
    [ "$p_ref" = hive-pr/backlog ] || refused "pr=$number" "the backlog comes from hive-pr/backlog, not $(shown "$p_ref")"
    [ "$p_base" = "$published" ] || refused "pr=$number" "the backlog goes into the published branch, $published, not $(shown "$p_base")"
    range_read
    [ "$(cat "$scratch/files")" = "$(printf 'modified\thive/backlog.jsonl\t-')" ] || [ "$(cat "$scratch/files")" = "$(printf 'added\thive/backlog.jsonl\t-')" ] \
      || refused "pr=$number" "it changes more than hive/backlog.jsonl, or renames it"
    # (a plain file at that head, no link: GitHub's contents say « file »)
    asked type_ type "repos/$project/contents/hive/backlog.jsonl?ref=$head" .type
    [ "$type_" = file ] || refused "pr=$number" "hive/backlog.jsonl at that head is not a plain file ($(shown "$type_"))"
    # (a plan written before a cut took its ids: the hive would read each such line as published, and never publish it)
    ids_at plan_ids "$head" backlog.jsonl; ids_at plan_was "$published" backlog.jsonl; ids_at task_ids "$published" tasks.jsonl
    # (said without refused's ending: merge.sh looks at no id, and the person is not sent there; and before commits_mine, whose
    # refusal the card lets an assistant answer by a merge of its own)
    again="nobody merges it. Close it (gh pr close $number --repo $project --delete-branch), and write its new lines again on a new reading (cutter.sh read, then write; they are in hive/backlog.jsonl at $head): drafts with no id, or with a word, the same in the needs and parent that name them"
    ! printf '%s\n' "$plan_ids" | grep -q -x '?' || line REFUSED "pr=$number" "a line of hive/backlog.jsonl at that head is no task with an id, which the hive would then not read: $again" 2
    printf '%s\n' "$plan_was" > "$scratch/was"; printf '%s\n' "$task_ids" > "$scratch/tasks"; printf '%s\n' "$plan_ids" > "$scratch/plan"
    named='NR <= 20 { printf "%s%s", (NR > 1 ? " " : ""), $0 } END { if (NR > 20) printf " and %d more", NR - 20 }'
    twice_="$(grep . "$scratch/plan" | sort | uniq -d | awk "$named")"
    [ -z "$twice_" ] || line REFUSED "pr=$number" "$twice_: an id listed twice in hive/backlog.jsonl at that head, which the hive would then not read: $again" 2
    taken_="$(awk 'FILENAME == ARGV[1] { was[$0]; next } FILENAME == ARGV[2] { task[$0]; next } $0 != "" && ($0 in task) && !($0 in was)' \
      "$scratch/was" "$scratch/tasks" "$scratch/plan" | awk "$named")"
    [ -z "$taken_" ] || line REFUSED "pr=$number" "$taken_: an id a published task has taken since the plan was written, so that the hive would never publish that line: $again" 2
    commits_mine ;;
  repair)
    [ "$p_ref" != hive-pr/sync ] && [ "$p_ref" != hive-pr/backlog ] || refused "pr=$number" "$(shown "$p_ref") is the way of another kind"
    [ "$p_base" = "$published" ] || refused "pr=$number" "a launch's mend goes into the published branch, $published, not $(shown "$p_base")"
    [ "$paused" = true ] \
      || refused "pr=$number" "hive/project.json on $published does not say \"paused\": true: the launch is over, and a mend of the published branch is the person's"
    launch_not_over
    asked patterns_ protected "repos/$project/contents/hive/project.json?ref=$published" "$PROTECTED_JQ"
    ! printf '%s\n' "$patterns_" | grep -q -x odd \
      || refused "pr=$number" "hive/project.json on $published protects paths with a pattern this script does not read alike"
    printf '%s\n' "$patterns_" | sed -n 's/^pattern //p' | tr '[:upper:]' '[:lower:]' > "$scratch/protected"
    range_read
    # (none of the person's files, by name or by former name: the judge, what runs and with which rights, the settings and
    # the orders, the reviews, an agent's instructions; such a mend goes by their merge.sh)
    while IFS=$'\t' read -r status_ name_ before_; do
      for path_ in "$name_" "$before_"; do
        [ "$path_" != - ] || continue
        ! guarded "$path_" || refused "pr=$number" "it changes $(shown "$path_"): the judge (bee/), .github/, hive/, a CODEOWNERS or an agent's instructions are the person's to merge"
        ! covered "$path_" || refused "pr=$number" "it changes $(shown "$path_"), which hive/project.json's \"protected\" names (the project's tests, its judge, what its CI runs): the person's to merge"
      done
    done < "$scratch/files"
    # (plain files alone: no submodule, whose commit brings code no one read here, and no link, among the names it
    # changes, as GitHub's tree at that very head holds them, read whole)
    asked tree_ tree "repos/$project/git/trees/$head?recursive=1" \
      '"\(.truncated)", (.tree[] | select(.mode == "160000" or .mode == "120000") | "\(.mode)\t\(.path)")'
    [ "$(printf '%s\n' "$tree_" | head -n 1)" = false ] \
      || refused "pr=$number" "GitHub's tree at that head is too large to read whole: whether it brings a submodule or a link cannot be read"
    cut -f2 "$scratch/files" > "$scratch/names"
    while IFS=$'\t' read -r mode_ path_; do
      [ -n "$path_" ] || continue
      ! grep -F -x -q -- "$path_" "$scratch/names" \
        || refused "pr=$number" "it brings $(if [ "$mode_" = 160000 ]; then echo a submodule; else echo a link; fi) ($(shown "$path_")): the person's to merge"
    done <<<"$(printf '%s\n' "$tree_" | tail -n +2)"
    commits_mine ;;
esac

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

# A commit's checks, and its statuses, where GitHub says « blocked », in one reading each: how many go (since less than six
# hours, or not begun), how many failed (the last of each name: one that failed or was cancelled, then ran again, is the new
# one's word), and how many passed less than ten minutes ago.
BLOCKED_JQ="def ok: .conclusion as \$end | [\"success\", \"neutral\", \"skipped\"] | index(\$end) != null;
  [.check_runs | ([.[] | select(.status != \"completed\") | select(.started_at == null or ($now - (.started_at | fromdateiso8601)) < 21600)] | length),
   ([group_by(.name)[] | max_by(.completed_at // \"\") | select(.status == \"completed\" and (ok | not))] | length),
   ([.[] | select(.status == \"completed\" and .completed_at != null and ok) | select(($now - (.completed_at | fromdateiso8601)) < 600)] | length)] | map(tostring) | join(\" \")"
STATUS_BLOCKED_JQ="[.statuses | ([.[] | select(.state == \"pending\" and .created_at != null) | select(($now - (.created_at | fromdateiso8601)) < 21600)] | length),
   ([.[] | select(.state == \"failure\" or .state == \"error\")] | length),
   ([.[] | select(.state == \"success\" and .updated_at != null) | select(($now - (.updated_at | fromdateiso8601)) < 600)] | length)] | map(tostring) | join(\" \")"

# window: goes on when no run of the hive's (hive.yml on the published branch) plans, records, judges or writes, read as
# tools/hive/publish.sh reads it (a run not over after sixteen hours is a ghost; one waiting for its turn has read nothing;
# one whose job apply is over writes nothing more); otherwise the line WAIT. A project with no such workflow yet (GitHub's 404,
# a launch not over) has no run.
window() {
  local event_ part_ runs_="" id_ status_ jobs_
  for event_ in schedule workflow_dispatch push; do
    if ! part_="$(api "repos/$project/actions/workflows/hive.yml/runs?branch=$published&event=$event_&per_page=20" --jq \
      ".workflow_runs[] | select(((.head_repository.full_name // \"\") | ascii_downcase) == ((.repository.full_name // \"$lower\") | ascii_downcase)) | select(.status != \"completed\") | select(($now - ([.created_at, .run_started_at] | map(select(. != null) | fromdateiso8601) | max // 0)) <= 57600) | \"\(.id) \(.status)\"")"; then
      case "$(cat "$scratch/said" 2>/dev/null)" in
        *"HTTP 404"*) return 0 ;;
        *"rate limit"*|*"HTTP 429"*) line WAIT "pr=$number asked=runs" "GitHub answers this account no more for now (its rate limit): run it again later" 11 ;;
        *"HTTP 4"[0-9][0-9]*) line CANNOT "pr=$number asked=runs" "GitHub refused the question: $(said_gh)" 2 ;;
        *) line WAIT "pr=$number asked=runs" "GitHub did not answer now: run it again in a few minutes" 11 ;;
      esac
    fi
    runs_+="$part_"$'\n'
  done
  while read -r id_ status_; do
    [ -n "${id_:-}" ] || continue
    case "$status_" in queued|waiting|requested|pending) continue ;; esac
    jobs_=""
    if [[ "$id_" =~ ^[1-9][0-9]{0,19}$ ]] && [ "$status_" = in_progress ]; then
      asked jobs_ jobs "repos/$project/actions/runs/$id_/jobs?per_page=100" \
        '[.jobs[] | select(.name == "apply" or (.name | endswith(" / apply"))) | .status] | first // "none"'
    fi
    [ "$jobs_" = completed ] \
      || line WAIT "pr=$number commit=$head state=window" "a run of the hive goes, and a merge now would throw its answers away: run it again in a few minutes" 11
  done <<<"$runs_"
}

# mergeable: GitHub's word on it, with the rules of its base (clean: the checks it requires passed); read at each reading
mergeable() {
  case "$p_mergeable:$p_merge" in
    true:clean|true:has_hooks) ;;
    null:*|*:unknown) line WAIT "pr=$number commit=$head state=mergeable" "GitHub has not computed whether it merges: run it again in a few minutes" 11 ;;
    *:dirty) refused "pr=$number" "it is in conflict with $p_base" ;;
    *:blocked)  # (a check it requires has not passed yet, failed, or never will, or another rule holds it: read, so that what no wait
      # mends is said at once. Nothing below merges. What runs is waited for first, a check that failed or was cancelled may run
      # again beside it; a sync's head holds the hive's own runs too, whose failure says nothing of it)
      asked ran_ checks "repos/$project/commits/$head/check-runs?per_page=100" "$BLOCKED_JQ"
      asked told_ checks "repos/$project/commits/$head/status?per_page=100" "$STATUS_BLOCKED_JQ"
      [[ "$ran_ $told_" =~ ^[0-9]{1,3}(\ [0-9]{1,3}){5}$ ]] || line CANNOT "pr=$number asked=checks" "an answer of a shape this script does not read" 2
      read -r goes_ red_ passed_ pends_ dark_ lit_ <<<"$ran_ $told_"
      # (a sync's commit holds the hive's own runs, one every few minutes: where a rule holds it, these waits would never say so)
      or_a_rule=""
      [ "$kind" != sync ] || or_a_rule=" (or a rule of $p_base holds it: its page says)"
      [ "$goes_ $pends_" = "0 0" ] || line WAIT "pr=$number commit=$head state=checks" "a check runs: run it again in a few minutes$or_a_rule" 11
      [ "$kind" = sync ] || [ "$red_ $dark_" = "0 0" ] || refused "pr=$number" "a check failed (gh pr checks $number --repo $project says which), and a rule of $p_base holds it"
      [ "$passed_ $lit_" = "0 0" ] \
        || line WAIT "pr=$number commit=$head state=mergeable" "a check passed a moment ago, and GitHub's word may be the one from before: run it again in a few minutes$or_a_rule" 11
      [ "$p_age" = old ] || line WAIT "pr=$number commit=$head state=blocked" "its checks have not begun, or GitHub has not counted them yet: run it again in a few minutes" 11
      refused "pr=$number" "none of its latest hundred checks runs, yet a rule of $p_base holds it (a check it requires that failed or never ran, a review): its page says which" ;;
    *:unstable)  # (GitHub's word where a check it does not require failed, and as much while one runs: read as tools/hive/publish.sh does)
      asked red checks "repos/$project/commits/$head/check-runs?status=completed&per_page=100" "$RED_JQ"
      asked waits checks "repos/$project/commits/$head/check-runs?status=queued&per_page=100" "$GOES_JQ"
      asked runs checks "repos/$project/commits/$head/check-runs?status=in_progress&per_page=100" "$GOES_JQ"
      # (and the commit's statuses, counted with them: a failed one as a check that failed, a pending one as one that runs)
      asked dark checks "repos/$project/commits/$head/status?per_page=100" "$STATUS_RED_JQ"
      asked pends checks "repos/$project/commits/$head/status?per_page=100" "$STATUS_GOES_JQ"
      [[ "$red $waits $runs $dark $pends" =~ ^[0-9]{1,3}(\ [0-9]{1,3}){4}$ ]] || line CANNOT "pr=$number asked=checks" "an answer of a shape this script does not read" 2
      if [ "$red $dark" = "0 0" ]; then
        [ "$waits $runs $pends" = "0 0 0" ] || line WAIT "pr=$number commit=$head state=checks" "a check runs: run it again in a few minutes" 11
        asked ended checks "repos/$project/commits/$head/check-runs?status=completed&per_page=100" "$ENDED_JQ"  # (asked last, after the lists)
        asked closed checks "repos/$project/commits/$head/status?per_page=100" "$STATUS_ENDED_JQ"
        [[ "$ended $closed" =~ ^[0-9]{1,3}(\ [0-9]{1,3}){3}$ ]] || line CANNOT "pr=$number asked=checks" "an answer of a shape this script does not read" 2
        ! [[ "$ended $closed" =~ ^0\ [0-9]+\ 0\ [0-9]+$ ]] || [ "$ended $closed" = "0 0 0 0" ] \
          || line WAIT "pr=$number commit=$head state=mergeable" "a check ended a moment ago, and GitHub's word may be the one from before: run it again in a few minutes" 11
      fi
      refused "pr=$number" "GitHub says it is $p_merge: not clean" ;;
    *) refused "pr=$number" "GitHub says it is $p_merge: not clean" ;;
  esac
}
mergeable
[ "$kind" = repair ] || window

# Read again just before the merge: the same head, base, branch and account; then GitHub's own check of the head.
was="$p_head $p_base $p_ref $p_from $p_by" was_base="$p_base"
pull
[ "$p_state" = open ] && [ "$p_merged" = false ] && [ "$p_head $p_base $p_ref $p_from $p_by" = "$was" ] \
  || refused "pr=$number" "it changed while it was read: read it again"
mergeable  # (GitHub's word again, on this reading: a pull request blocked since is not merged)
if [ "$kind" = repair ]; then  # (the launch still not over, read once more: launch.sh lifts the pause by a merge of its own)
  asked settings settings "repos/$project/contents/hive/project.json?ref=$published" "$SETTINGS_JQ"
  read -r _ paused <<<"$settings"
  [ "${paused:-}" = true ] || refused "pr=$number" "hive/project.json on $published no longer says \"paused\": true: the launch is over"
else
  window  # (and read again last: a run may have begun since)
fi
waited_for
# (plainly, a merge commit, its title and message this script's own, of values it checked: no pull request's text reaches
# history; never --admin, never --auto)
bounded 180 "$gh" pr merge "$number" --repo "github.com/$project" --merge --match-head-commit "$head" \
  --subject "Merge pull request #$number: $kind, from $p_ref" \
  --body "A merge with no stake ($kind), made by tools/hive/routine-merge.sh at $head." > "$scratch/merged" 2> "$scratch/said"
code=$?
merged_ref="$p_ref"
[ "$code" != 0 ] || merged_said=1
tries=0
while :; do  # (a merge gh says it made is read back; GitHub may show it a moment later)
  pull
  [ "$p_merged" != true ] && [ "$code" = 0 ] && [ "$tries" -lt 3 ] || break
  tries=$((tries + 1))
  sleep "${HIVE_MERGE_PAUSE:-3}"
done
[ "$p_merged" = true ] && [ "$p_head" = "$head" ] \
  || line CANNOT "pr=$number commit=$head" "GitHub did not merge it (gh ended with $code: $(said_gh)): the person looks at it" 2
[ "$p_base" = "$was_base" ] \
  || line CANNOT "pr=$number commit=$head" "it was merged into $(shown "$p_base"), not as it was read: the person looks at it" 2
api --method DELETE "repos/$project/git/refs/heads/$p_ref" --jq . > /dev/null 2>&1 || true
line MERGED "pr=$number commit=$head" "merged plainly into $p_base at that very head; its branch $p_ref deleted" 0
