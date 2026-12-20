#!/usr/bin/env bash
# The merges with no stake, made by the architect's AI with no typed yes (the founder's decision of 20 December 2026:
# the AI or the controller merges them; the person keeps three acts, publishing alone, opening, and moving the pin;
# docs/architect.md, "Merging what your AI prepares"; .claude/skills/bee-architect/SKILL.md, "The merges your AI makes"):
#
#   routine-merge.sh <owner/name> sync    <pull request> <head>   the published branch brought into the hive's, from hive-pr/sync
#   routine-merge.sh <owner/name> backlog <pull request> <head>   the backlog's next lines, from hive-pr/backlog, hive/backlog.jsonl alone
#   routine-merge.sh <owner/name> repair  <pull request> <head>   a launch's mend, while the project is still paused
#
# <head> is the pull request's head as the AI read it and showed it to the person, forty hexadecimal digits. Each kind
# merges only what it says it is, read on GitHub, and stops (REFUSED, nothing merged) on anything else, saying that the
# person merges it then, with merge.sh:
#   - every kind: a pull request open, no draft, of the project's own repository, from a branch hive-pr/<one word> (never
#     hive-pr/unpause, launch.sh's own), opened by the account gh answers as, its head the very commit given, mergeable as
#     GitHub computes it with the rules of its base (clean: its required checks passed);
#   - sync: from hive-pr/sync into the hive's branch (hive/project.json's "branch" on the published branch), its head a
#     commit the published branch holds (GitHub's compare): it brings nothing the published branch lacks, whatever paths;
#   - backlog: from hive-pr/backlog into the published branch, its one file hive/backlog.jsonl (no other, no rename), each
#     commit authored and committed by that account (as GitHub links them), none a merge;
#   - repair: from hive-pr/<word> into the published branch while hive/project.json there says "paused": true and the
#     launch is not over (no pull request into the published branch from launch.sh's hive-pr/unpause or from a publication
#     ever merged: a pause the person sets later on a running project is theirs); no change of hive/project.json,
#     hive/controller.json, a CODEOWNERS, or any file of .github/ (the settings, the orders, the reviews, and what
#     runs, when, with which rights, the pin included: the person's); each commit authored and committed by that account,
#     none a merge; 100 files at most.
# Then it reads the pull request again (its mergeability and, for a mend, the pause, too), merges it plainly (a merge
# commit, its title and message this script's own; never --admin, never --auto) with gh pr merge --match-head-commit
# <head>, so that GitHub itself refuses a head that moved, reads it back merged, and deletes its branch hive-pr/... .
# Never run by the controller's session (its rights do not name it, and it refuses where HIVE_CONTROLLER_PROJECT is set):
# the controller merges by publish.sh and cutter.sh alone. A guard against error and against text that steers an AI, as
# the account is the person's own: what that account may merge, GitHub decides.
#
# One line on its standard output, « <WORD> <kind> name=value…: what next », and its exit code:
#   0 MERGED (or DONE: merged already); 2 REFUSED (the person merges it, with merge.sh) or CANNOT (gh, GitHub);
#   11 WAIT (GitHub has not computed its mergeability yet, or a check runs: run it again in a few minutes).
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

[ $# -eq 4 ] || { kind=""; line REFUSED "" "routine-merge.sh <owner/name> sync|backlog|repair <pull request> <head>" 2; }
project="$1" number="$3" head="$4"
[[ "$project" =~ ^[A-Za-z0-9]([A-Za-z0-9-]{0,37}[A-Za-z0-9])?/[A-Za-z0-9._-]{1,100}$ && ! "$project" =~ \.[Gg][Ii][Tt]$ && ! "$project" =~ /\.+$ ]] \
  || { kind=""; line REFUSED "" "the project as owner/name" 2; }
case "$kind" in sync|backlog|repair) ;; *) kind=""; line REFUSED "" "a kind of merge with no stake: sync, backlog or repair" 2 ;; esac
[[ "$number" =~ ^[1-9][0-9]{0,8}$ ]] || line REFUSED "" "a pull request is named by its number alone" 2
[[ "$head" =~ ^[0-9a-f]{40}$ ]] || line REFUSED "pr=$number" "its head as you read it: forty lower-case hexadecimal digits" 2
[ -z "${HIVE_CONTROLLER_PROJECT:-}" ] || line REFUSED "pr=$number" "the controller's session merges by publish.sh and cutter.sh alone" 2
lower="$(printf '%s' "$project" | tr '[:upper:]' '[:lower:]')"

gh="$(command -v gh 2>/dev/null)" || gh=""
case "$gh" in /*|[A-Za-z]:*) ;; *) line CANNOT "pr=$number" "no gh on this machine's PATH" 2 ;; esac
scratch="$(mktemp -d)" || line CANNOT "pr=$number" "no scratch folder" 2
trap 'rm -rf "$scratch"' EXIT
cd "$scratch" || line CANNOT "pr=$number" "no scratch folder"  2  # (gh pr merge touches no clone of the person's from here)
said_gh() { shown "$(head -c 600 "$scratch/said" 2>/dev/null | tr '\n' ' ')"; }
api() { bounded 120 "$gh" api --hostname github.com "$@" 2> "$scratch/said"; }
asked() {  # asked VAR WHAT PATH JQ: GitHub's answer in VAR, or the line (never in a $(…), where its exit would end that alone):
  # GitHub refused (CANNOT) or did not answer (WAIT)
  local got__
  if got__="$(api "$3" --jq "$4")"; then printf -v "$1" '%s' "$got__"; return 0; fi
  case "$(cat "$scratch/said" 2>/dev/null)" in
    *"HTTP 4"[0-9][0-9]*) line CANNOT "pr=$number asked=$2" "GitHub refused the question: $(said_gh)" 2 ;;
    *) line WAIT "pr=$number asked=$2" "GitHub did not answer now: run it again in a few minutes" 11 ;;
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

# The pull request, as GitHub holds it now: its fields, each without a space.
PULL_JQ='[.state, (.draft | tostring), (.merged | tostring), ((.head.repo.full_name // "-") | ascii_downcase), .head.sha, .head.ref, .base.ref,
  ((.user.login // "-") | ascii_downcase), (.commits | tostring), (.changed_files | tostring), (.mergeable | tostring), (.mergeable_state // "unknown")]
  | map(tostring) | join(" ")'
pull() {
  local said_
  asked said_ pull "repos/$project/pulls/$number" "$PULL_JQ"
  read -r p_state p_draft p_merged p_from p_head p_ref p_base p_by p_commits p_files p_mergeable p_merge <<<"$said_"
  [[ "${p_state:-}" =~ ^(open|closed)$ && "${p_draft:-}" =~ ^(true|false)$ && "${p_merged:-}" =~ ^(true|false)$ && "${p_head:-}" =~ ^[0-9a-f]{40}$
     && "${p_commits:-}" =~ ^[0-9]{1,6}$ && "${p_files:-}" =~ ^[0-9]{1,6}$ && "${p_mergeable:-}" =~ ^(true|false|null)$ && "${p_merge:-}" =~ ^[a-z_]{1,20}$ ]] \
    && branchy "${p_ref:-}" && branchy "${p_base:-}" || line CANNOT "pr=$number" "GitHub's answer on the pull request is of a shape this script does not read" 2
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

# commits_mine: each commit of the pull request authored and committed by the account gh answers as, as GitHub links them,
# none a merge; 100 at most (one page)
commits_mine() {
  local listed_ count_
  [ "$p_commits" -ge 1 ] && [ "$p_commits" -le 100 ] || refused "pr=$number" "$p_commits commits: one to a hundred"
  asked listed_ commits "repos/$project/pulls/$number/commits?per_page=100" \
    '.[] | "\(.sha) \((.author.login // "-") | ascii_downcase) \((.committer.login // "-") | ascii_downcase) \(.parents | length)"'
  count_="$(printf '%s\n' "$listed_" | grep -c . || true)"
  [ "$count_" = "$p_commits" ] || refused "pr=$number" "its commits could not all be read ($count_ of $p_commits)"
  while read -r sha_ author_ committer_ parents_; do
    [[ "$sha_" =~ ^[0-9a-f]{40}$ ]] || line CANNOT "pr=$number" "GitHub's list of commits is of a shape this script does not read" 2
    [ "$author_" = "$me" ] && [ "$committer_" = "$me" ] \
      || refused "pr=$number" "its commit ${sha_:0:12} is not authored and committed by $login as GitHub links it (author $(shown "$author_"), committer $(shown "$committer_")): a commit made with another address than the account's, or on GitHub's site"
    [ "$parents_" = 1 ] || refused "pr=$number" "its commit ${sha_:0:12} is a merge"
  done <<<"$listed_"
}

# files_read: the pull request's files, one a line: « <status>\t<name>\t<previous name or -> », in $scratch/files, their
# patches as GitHub gives them in $scratch/patches (each « <name>\t<its patch, one line, \n escaped> »); 100 at most
files_read() {
  local count_
  [ "$p_files" -ge 1 ] && [ "$p_files" -le 100 ] || refused "pr=$number" "$p_files files: one to a hundred"
  asked files_ files "repos/$project/pulls/$number/files?per_page=100" '.[] | "\(.status)\t\(.filename)\t\(.previous_filename // "-")"'
  printf '%s\n' "$files_" | grep . > "$scratch/files"
  count_="$(grep -c . "$scratch/files" || true)"
  [ "$count_" = "$p_files" ] || refused "pr=$number" "its files could not all be listed ($count_ of $p_files)"
}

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
    files_read
    [ "$(cat "$scratch/files")" = "$(printf 'modified\thive/backlog.jsonl\t-')" ] || [ "$(cat "$scratch/files")" = "$(printf 'added\thive/backlog.jsonl\t-')" ] \
      || refused "pr=$number" "it changes more than hive/backlog.jsonl, or renames it"
    commits_mine ;;
  repair)
    [ "$p_ref" != hive-pr/sync ] && [ "$p_ref" != hive-pr/backlog ] || refused "pr=$number" "$(shown "$p_ref") is the way of another kind"
    [ "$p_base" = "$published" ] || refused "pr=$number" "a launch's mend goes into the published branch, $published, not $(shown "$p_base")"
    [ "$paused" = true ] \
      || refused "pr=$number" "hive/project.json on $published does not say \"paused\": true: the launch is over, and a mend of the published branch is the person's"
    launch_not_over
    files_read
    while IFS=$'\t' read -r status_ name_ before_; do
      for path_ in "$name_" "$before_"; do
        case "$path_" in
          hive/project.json|hive/controller.json|.github/workflows/hive.yml|.github/workflows/watchdog.yml)
            refused "pr=$number" "it changes $path_ (the settings, the orders, the pin or the watchdog: the person's)" ;;
          CODEOWNERS|*/CODEOWNERS)
            refused "pr=$number" "it changes $(shown "$path_"), who must review what: the person's" ;;
        esac
      done
      # (nothing of .github/: what runs, when, and with which rights, the judge check the rules require included, is the
      # person's; a launch's mend there goes by their merge.sh. The rehearsal reads the workflows before the launch)
      case "$name_$before_" in
        *.github/*) refused "pr=$number" "it changes $(shown "$name_") in .github/ (what runs, when, with which rights: the person's)" ;;
      esac
    done < "$scratch/files"
    commits_mine ;;
esac

# mergeable: GitHub's word on it, with the rules of its base (clean: the checks it requires passed); read at each reading
mergeable() {
  case "$p_mergeable:$p_merge" in
    true:clean|true:has_hooks) ;;
    null:*|*:unknown) line WAIT "pr=$number commit=$head state=mergeable" "GitHub has not computed whether it merges: run it again in a few minutes" 11 ;;
    *:blocked) line WAIT "pr=$number commit=$head state=blocked" "a check it requires has not passed yet, or a rule holds it: wait for its checks (gh pr checks $number --repo $project --watch), then run it again" 11 ;;
    *:dirty) refused "pr=$number" "it is in conflict with $p_base" ;;
    *) refused "pr=$number" "GitHub says it is $p_merge: not clean" ;;
  esac
}
mergeable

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
fi
# (plainly, a merge commit, its title and message this script's own, of values it checked: no pull request's text reaches
# history; never --admin, never --auto)
bounded 180 "$gh" pr merge "$number" --repo "github.com/$project" --merge --match-head-commit "$head" \
  --subject "Merge pull request #$number: $kind, from $p_ref" \
  --body "A merge with no stake ($kind), made by tools/hive/routine-merge.sh at $head." > "$scratch/merged" 2> "$scratch/said"
code=$?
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
