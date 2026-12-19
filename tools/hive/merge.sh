#!/usr/bin/env bash
# The person's merge of their project's pull requests, at the heads shown to them, with one typed yes
# (docs/architect.md, "Merging what your AI prepares";
# .claude/skills/bee-architect/SKILL.md, "The person's merges: merge.sh, one typed yes"):
#
#   merge.sh <owner/name> <pull request> [<pull request>...]      (ten at most, in the order they are to be merged)
#
# Run by the person, in their own terminal, with their own gh signed in; their AI gives them the line and never runs it.
# It says first which account merges (its login, and whether a token of the terminal, GH_TOKEN or GITHUB_TOKEN, signs gh
# in rather than gh's stored sign-in), then reads each pull request on GitHub and shows it: its number and its title, the
# branch it comes from and the one it goes into, its commits and files, whether GitHub finds it mergeable, and its head,
# the commit's forty hexadecimal digits. It stops there, before anything is asked, on a number given twice and on a pull
# request that is closed without a merge, a draft, in conflict, or whose head is a branch of another repository than the
# project (a fork's: this command merges the project's own).
# Then it asks one yes, typed at the terminal (/dev/tty: a guard against a run by mistake, as a schedule or an AI's plain
# shell has none; a harness can give an AI a terminal all the same, so what keeps the merge the person's is the guide's
# rule that their AI never runs this, nor types, relays or pipes its yes: a yes an AI relays is not the person's).
# It reads every pull request again, and merges nothing where its head, the branch it goes into or the branch it comes
# from changed since it was shown. Then it merges them one after the other, in the order given, each plainly (a merge
# commit; never --admin, never --auto) with gh pr merge --match-head-commit at the head shown, so that GitHub itself
# refuses a head that moved, each read again just before (the same three); each only once the one before it reads back
# as merged at its head, into the branch shown, and it stops at the first that does not, merging nothing after it.
# GitHub's --match-head-commit binds the head alone: a base edited in the last moment, between that read and the merge,
# is caught only once the merge is made; then it is said (and, for a hive-pr/... head, that its branch may be deleted),
# and nothing after it is merged. A head on a branch hive-pr/... of the project (the branches the architect's AI pushes
# for its pull requests) is deleted once merged; any other head (the published branch, which heads publish.sh's own pull
# request) is left as it is. A pull request merged already is passed over: the same line, run again after a stop, does
# the rest.
# Exit 0 when each is merged; 2 when it stopped before any merge (nothing merged, whether or not it asked); 1 when it
# stopped after one (what was merged is said).
# A title is a text of whoever opened the pull request: shown as data, in printable ASCII alone, its first 120
# characters. tools/hive/test_hive.py (TestTheMergeScript) runs it with a stand-in for gh.
{ builtin set +x +v +a +e +u +o pipefail; builtin unset BASH_ENV ENV CDPATH; } 2>/dev/null
builtin unset GH_HOST GH_REPO GH_ENTERPRISE_TOKEN GITHUB_ENTERPRISE_TOKEN GH_DEBUG DEBUG GH_PAGER GH_PATH GH_FORCE_TTY PAGER GIT_PAGER
for imported in $(builtin compgen -A function); do builtin unset -f "$imported"; done
set -u
export LC_ALL=C GH_PROMPT_DISABLED=1 GH_NO_UPDATE_NOTIFIER=1

merged=0  # (how many this run merged: a stop after one ends with 1, before any with 2)
stop() { echo "merge.sh: $1" >&2; exit 2; }
halt() {
  echo "merge.sh: $1" >&2
  if [ "$merged" -gt 0 ]; then echo "merge.sh: merged before this stop: $done_list; run the same line again once it is mended: what is merged is passed over" >&2; exit 1; fi
  exit 2
}
shown() { printf '%s' "$1" | LC_ALL=C tr -c ' -~' '?' | head -c 300; }  # (printable ASCII alone: no control, no reordering mark)
said_gh() { shown "$(head -c 600 "$scratch/said" 2>/dev/null)"; }
bounded() { if command -v timeout > /dev/null 2>&1; then timeout "$@"; else shift; "$@"; fi; }  # (macOS has no timeout)
# A branch's name, as GitHub gives it, to be shown: a git ref's characters alone (no space, no control).
branchy() { [[ "$1" =~ ^[A-Za-z0-9][A-Za-z0-9._/+-]{0,254}$ && ! "$1" =~ \.\. ]]; }

# One line for a pull request, as GitHub gives it: its fields, each without a space, then its title in printable ASCII
# alone (any other character, a control, a reordering or an invisible one among them, made « ? »), its first 120.
PULL_JQ='[.state, (.draft | tostring), (.merged | tostring), (.head.repo.full_name // "-"), .head.sha, .head.ref, .base.ref,
  (.commits | tostring), (.changed_files | tostring), (.mergeable_state // "unknown"), (.merge_commit_sha // "-"),
  ((.title // "") | explode | map(if . < 32 or . > 126 then 63 else . end) | implode | .[0:120])]
  | map(tostring) | join(" ")'
PAUSE="${HIVE_MERGE_PAUSE:-3}"  # (seconds before a merge gh said it made is read back again, three times at most)
[[ "$PAUSE" =~ ^[0-9]{1,3}$ ]] || { echo "merge.sh: HIVE_MERGE_PAUSE: a number of seconds" >&2; exit 2; }

[ $# -ge 2 ] || stop "merge.sh <owner/name> <pull request> [<pull request>...]: the project, then the numbers of its pull requests, in the order to merge them"
project="$1"
shift
[[ "$project" =~ ^[A-Za-z0-9]([A-Za-z0-9-]{0,37}[A-Za-z0-9])?/[A-Za-z0-9._-]{1,100}$ && ! "$project" =~ \.[Gg][Ii][Tt]$ && ! "$project" =~ /\.+$ ]] \
  || stop "the project as owner/name"
[ $# -le 10 ] || stop "ten pull requests at most in one line"
numbers=""
for number in "$@"; do
  [[ "$number" =~ ^[1-9][0-9]{0,8}$ ]] || stop "a pull request is named by its number alone: $(shown "$number")"
  case " $numbers " in *" $number "*) stop "pull request $number is named twice" ;; esac
  numbers="${numbers:+$numbers }$number"
done
lower="$(printf '%s' "$project" | tr '[:upper:]' '[:lower:]')"

gh="$(command -v gh 2>/dev/null)" || gh=""
case "$gh" in /*) ;; *) stop "no gh on this machine's PATH: install GitHub's gh, then sign it in (gh auth login)" ;; esac
scratch="$(mktemp -d)" || stop "no scratch folder"
trap 'rm -rf "$scratch"' EXIT
api() { bounded 120 "$gh" api --hostname github.com "$@" 2> "$scratch/said"; }

# pull N: the pull request's fields as GitHub gives them now, in p_state ... p_title; 1 when they cannot be read whole
pull() {
  local line
  line="$(api "repos/$project/pulls/$1" --jq "$PULL_JQ")" || return 1
  read -r p_state p_draft p_merged p_from p_head p_ref p_base p_commits p_files p_mergeable p_merge p_title <<<"$line"
  [[ "${p_state:-}" =~ ^(open|closed)$ && "${p_draft:-}" =~ ^(true|false)$ && "${p_merged:-}" =~ ^(true|false)$ && "${p_head:-}" =~ ^[0-9a-f]{40}$ \
     && "${p_commits:-}" =~ ^[0-9]{1,6}$ && "${p_files:-}" =~ ^[0-9]{1,6}$ && "${p_mergeable:-}" =~ ^[a-z_]{1,20}$ \
     && "${p_from:-}" =~ ^(-|[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9._-]{1,100})$ && "${p_merge:-}" =~ ^(-|null|[0-9a-f]{40})$ ]] || return 1
  branchy "$p_ref" && branchy "$p_base" || return 1
  p_title="${p_title:-}"
}
# What GitHub's word on a pull request's mergeability says, in plain words.
mergeable_words() {
  case "$1" in
    clean) echo "its checks passed, mergeable" ;;
    unstable) echo "mergeable; a check it does not require failed" ;;
    has_hooks) echo "mergeable" ;;
    blocked) echo "not mergeable yet: a check it requires has not passed, or a rule of the repository holds it (GitHub decides at the merge)" ;;
    behind) echo "behind the branch it goes into (GitHub decides at the merge)" ;;
    *) echo "whether it is mergeable is not computed by GitHub yet (GitHub decides at the merge)" ;;
  esac
}
# What of the pull request at place I of the list changed since it was shown, in words, or nothing: its head, the
# branch it goes into, or the branch it comes from (its name, its repository). GitHub's --match-head-commit holds the
# head alone: a base edited meanwhile (gh pr edit --base) would take the same head into a branch the person never saw.
moved() {
  if [ "$p_head" != "${heads[$1]}" ]; then printf 'its head moved since it was shown (now %s)' "$p_head"
  elif [ "$p_base" != "${bases[$1]}" ]; then printf 'the branch it goes into is %s now, not %s as it was shown' "$p_base" "${bases[$1]}"
  elif [ "$p_ref" != "${refs[$1]}" ] || [ "$p_from" != "${froms[$1]}" ]; then
    printf 'the branch it comes from is %s of %s now, not %s of %s as it was shown' "$p_ref" "$(shown "$p_from")" "${refs[$1]}" "$(shown "${froms[$1]}")"
  fi
}

login="$(api user --jq .login)" && [[ "$login" =~ ^[A-Za-z0-9]([A-Za-z0-9-]{0,37}[A-Za-z0-9])?$ ]] \
  || stop "gh answers as no account here (gh auth status says why): $(said_gh)"

# ---- the list, as GitHub holds it now, before any question ------------------------------------------------------------
# (the account that merges, said by its login and by what signs gh in here: gh takes GH_TOKEN, then GITHUB_TOKEN, before its
# stored sign-in for github.com, which may be its config folder's or a GH_CONFIG_DIR's, and which this does not tell
# apart; a token the terminal holds is the person's own choice, read here by its name alone)
by="gh's stored sign-in, in this terminal"
if [ -n "${GH_TOKEN:-}" ]; then by="the token in this terminal's GH_TOKEN"
elif [ -n "${GITHUB_TOKEN:-}" ]; then by="the token in this terminal's GITHUB_TOKEN"; fi
echo "On $project, merged by the account $login ($by), in this order:"
count=0 open=0 problems=0
for number in $numbers; do
  count=$((count + 1))
  pull "$number" || stop "pull request $number could not be read on GitHub: $(said_gh)"
  nums[$count]="$number" heads[$count]="$p_head" bases[$count]="$p_base" refs[$count]="$p_ref" froms[$count]="$p_from"
  before[$count]=0 deletes[$count]=0
  echo "  $count. pull request $number: « $p_title »"
  if [ "$p_merged" = true ]; then
    before[$count]=1
    echo "     merged already: passed over"
    continue
  fi
  echo "     from $p_ref into $p_base: $p_commits commit(s), $p_files file(s); $(mergeable_words "$p_mergeable")"
  same=0
  [ "$(printf '%s' "$p_from" | tr '[:upper:]' '[:lower:]')" != "$lower" ] || same=1
  [ "$same" = 1 ] && [[ "$p_ref" == hive-pr/* ]] && deletes[$count]=1
  echo "     its head: $p_head$( [ "${deletes[$count]}" = 0 ] || printf ' (its branch %s deleted once merged)' "$p_ref")"
  why=""
  if [ "$p_state" != open ]; then why="it is closed, and was not merged"
  elif [ "$p_draft" = true ]; then why="it is a draft, which GitHub merges not"
  elif [ "$same" = 0 ]; then why="its head is a branch of another repository ($(shown "$p_from")), not of $project: this command merges the project's own pull requests alone"
  elif [ "$p_mergeable" = dirty ]; then why="it is in conflict with $p_base"
  fi
  if [ -n "$why" ]; then
    echo "     NOT MERGEABLE AS IT IS: $why"
    problems=$((problems + 1))
  else
    open=$((open + 1))
  fi
done
[ "$problems" = 0 ] || stop "$problems pull request(s) cannot be merged as they are (above): nothing was merged"
if [ "$open" = 0 ]; then echo "Nothing to merge: each is merged already."; exit 0; fi

# ---- the person's yes ---------------------------------------------------------------------------------------------------
echo "Each is merged plainly (a merge commit), at the head shown above, the next only once the one before it is merged:"
echo "GitHub refuses a head that moved since, and nothing after it is merged then."
[ -t 0 ] && { exec 3<> /dev/tty; } 2> /dev/null \
  || stop "it asks the person's own yes, typed at their terminal, and there is none here: the person runs this command in their own terminal (a yes an AI relays is not one)"
printf 'Type yes to merge them: ' >&3
IFS= read -r -t 600 answer <&3 || answer=""  # (ten minutes, then no yes: a prompt left alone blocks nothing)
exec 3>&-
[ "$answer" = yes ] || stop "not confirmed: nothing merged"

# ---- every head read again, then the merges, one after the other ----------------------------------------------------------
for ((i = 1; i <= count; i++)); do
  [ "${before[$i]}" = 0 ] || continue
  number="${nums[$i]}"
  pull "$number" || stop "pull request $number could not be read again: $(said_gh); nothing was merged"
  [ "$p_merged" != true ] || continue
  what="$(moved "$i")"
  [ -z "$what" ] || stop "pull request $number: $what: nothing was merged; run the same line again to see it as it is"
done
done_list=""
for ((i = 1; i <= count; i++)); do
  [ "${before[$i]}" = 0 ] || continue
  number="${nums[$i]}" head="${heads[$i]}"
  pull "$number" || halt "pull request $number could not be read again before its merge: $(said_gh); it is not merged, nor any after it"
  if [ "$p_merged" = true ]; then
    echo "pull request $number: merged meanwhile, not by this command: passed over"
    continue
  fi
  [ "$p_state" = open ] || halt "pull request $number is closed now: it is not merged, nor any after it"
  what="$(moved "$i")"
  [ -z "$what" ] || halt "pull request $number: $what: it is not merged, nor any after it"
  if [ "${deletes[$i]}" = 1 ]; then
    bounded 180 "$gh" pr merge "$number" --repo "github.com/$project" --merge --match-head-commit "$head" --delete-branch > "$scratch/merged" 2> "$scratch/said"
  else
    bounded 180 "$gh" pr merge "$number" --repo "github.com/$project" --merge --match-head-commit "$head" > "$scratch/merged" 2> "$scratch/said"
  fi
  code=$?
  cp "$scratch/said" "$scratch/merge-said" 2> /dev/null
  tries=0
  while :; do  # (a merge gh says it made is read back; GitHub may show it a moment later)
    pull "$number" || halt "pull request $number could not be read after its merge: $(said_gh); look at it on GitHub before anything else, and nothing after it is merged"
    [ "$p_merged" != true ] && [ "$code" = 0 ] && [ "$tries" -lt 3 ] || break
    tries=$((tries + 1))
    sleep "$PAUSE"
  done
  if [ "$p_merged" != true ] || [ "$p_head" != "$head" ]; then
    cp "$scratch/merge-said" "$scratch/said" 2> /dev/null
    halt "pull request $number was not merged (gh ended with $code; GitHub's words: $(said_gh)): nothing after it is merged"
  fi
  merged=$((merged + 1))
  done_list="${done_list:+$done_list, }$number"
  echo "MERGED pull request $number at $head$( [ "$p_merge" = - ] || [ "$p_merge" = null ] || printf ', its merge commit %s' "${p_merge:0:12}")"
  [ "$p_base" = "${bases[$i]}" ] || halt "pull request $number was merged into $p_base, not into ${bases[$i]} as it was shown (its base changed during its merge)$( [ "${deletes[$i]}" = 0 ] || printf ', and its branch %s may be deleted' "${refs[$i]}"): look at it on GitHub; nothing after it is merged"
  if [ "$code" != 0 ]; then
    cp "$scratch/merge-said" "$scratch/said" 2> /dev/null
    echo "NOTE pull request $number is merged, and gh ended with $code all the same (its words: $(said_gh))$( [ "${deletes[$i]}" = 0 ] || printf ': its branch %s may be left, to delete on its page' "${p_ref}")"
  fi
done
echo "Done: $merged pull request(s) merged${done_list:+ ($done_list)}."
exit 0
