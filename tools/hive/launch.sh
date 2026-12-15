#!/usr/bin/env bash
# The project's launch, with one typed yes (docs/architect.md, "6. The repository's settings" and "7. The first run"):
#
#   launch.sh <owner/name> --clone <path> [--published <branch>] [--branch <branch>] [--check <name>]
#
# Run by the person, in their own terminal, with their own gh signed in (gh auth login --scopes workflow) and git pushing
# through it (gh auth setup-git). The architect's AI prepares the project's three branches in the clone, the pin written
# and the project paused; it never runs this. This script reads what GitHub and the clone hold, prints the whole list of
# what it will do, asks one yes typed at the terminal (/dev/tty: no schedule and no plain shell of an AI has one, and a
# yes an AI relays is not the person's; a guard against a run by mistake, as settings.sh's), then, with that gh:
#   1. makes the repository on GitHub, public, if it is not there yet;
#   2. pushes the published branch first (GitHub makes the first branch it receives the default one), then the hive's
#      branch, then hive-state: each new, or moved forward; nothing is ever forced;
#   3. sets the repository's settings: settings.sh, whose own plan is printed in the list (or, for a repository not
#      there yet, what it makes);
#   4. waits for the judge check on the published branch's newest commit (30 minutes at most): on a failure it stops,
#      and nothing below is done;
#   5. lifts the pause: a pull request of its own, from a branch it makes (hive-unpause), that changes the one line
#      "paused": true of hive/project.json to false and nothing else, read back before it is merged; merged plainly,
#      at its head, once its check is green; its branch deleted;
#   6. brings the hive's branch to the published branch (moved forward, never forced);
#   7. sets the settings again: the published branch's rule now requires the judge check, which has run;
#   8. starts the first run (hive.yml, on the published branch) and waits for it (30 minutes at most);
# and reads everything back. Exit 0 when all reads back as wanted, 1 on a WRONG or a stop after the yes (what was done is
# said, and a second run does the rest: each step it finds done is passed over), 2 when it stopped before the yes:
# nothing was done.
# Out of it, the person's own: the logins (GitHub's, their AI's), the bee's line (docs/join.md, pasted in a session of
# its own), the controller's scheduler line (docs/controller.md).
# tools/hive/test_hive.py (TestTheLaunch) runs it with a stand-in for gh and a git that pushes to local folders.
{ builtin set +x +v +a +e +u +o pipefail; builtin unset BASH_ENV ENV CDPATH; } 2>/dev/null
builtin unset GH_HOST GH_REPO GH_ENTERPRISE_TOKEN GITHUB_ENTERPRISE_TOKEN GH_DEBUG DEBUG GH_PAGER GH_PATH GH_FORCE_TTY
builtin unset HTTPS_PROXY https_proxy HTTP_PROXY http_proxy ALL_PROXY all_proxy SSL_CERT_FILE SSL_CERT_DIR CURL_CA_BUNDLE
builtin unset GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE GIT_OBJECT_DIRECTORY GIT_ALTERNATE_OBJECT_DIRECTORIES GIT_CONFIG GIT_CONFIG_COUNT \
  GIT_CONFIG_PARAMETERS GIT_CONFIG_SYSTEM GIT_EXEC_PATH GIT_SSH GIT_SSH_COMMAND GIT_PROXY_COMMAND GIT_ASKPASS SSH_ASKPASS GIT_TRACE \
  GIT_TRACE_PACKET GIT_TRACE_SETUP GIT_NAMESPACE GIT_CEILING_DIRECTORIES GIT_TEMPLATE_DIR
for imported in $(builtin compgen -A function); do builtin unset -f "$imported"; done
set -u
export LC_ALL=C GH_PROMPT_DISABLED=1 GH_NO_UPDATE_NOTIFIER=1 GIT_CONFIG_NOSYSTEM=1 GIT_TERMINAL_PROMPT=0

stop() { echo "launch.sh: $1" >&2; exit 2; }
wrongs=0
say() { echo "$1 $2"; [ "$1" != WRONG ] || wrongs=$((wrongs + 1)); }
shown() { printf '%s' "$1" | LC_ALL=C tr -d '\000-\037\177' | head -c 300; }
said_gh() { shown "$(head -c 600 "$scratch/said")"; }
PAUSE="${HIVE_LAUNCH_PAUSE:-20}" WAIT="${HIVE_LAUNCH_WAIT:-1800}"  # (seconds between two readings of a check or a run; the longest wait)
[[ "$PAUSE" =~ ^[0-9]{1,4}$ && "$WAIT" =~ ^[0-9]{1,5}$ ]] || stop "HIVE_LAUNCH_PAUSE and HIVE_LAUNCH_WAIT: numbers of seconds"
project="${1:-}"
[ $# -ge 1 ] && shift || stop "launch.sh <owner/name> --clone <path> [--published <branch>] [--branch <branch>] [--check <name>]"
[[ "$project" =~ ^[A-Za-z0-9]([A-Za-z0-9-]{0,37}[A-Za-z0-9])?/[A-Za-z0-9._-]{1,100}$ && ! "$project" =~ \.[Gg][Ii][Tt]$ && ! "$project" =~ /\.+$ ]] \
  || stop "the project as owner/name"
clone="" published="main" branch="hive" check="judge" check_given=""
while [ $# -gt 0 ]; do
  case "$1" in
    --clone) [ $# -ge 2 ] || stop "--clone <path>"; clone="$2"; shift 2 ;;
    --published) [ $# -ge 2 ] || stop "--published <branch>"; published="$2"; shift 2 ;;
    --branch) [ $# -ge 2 ] || stop "--branch <branch>"; branch="$2"; shift 2 ;;
    --check) [ $# -ge 2 ] || stop "--check <name>"; check="$2" check_given=1; shift 2 ;;
    *) stop "unknown argument: $1" ;;
  esac
done
[ -n "$clone" ] || stop "--clone <path>: the clone of the project your AI prepared"
branch_name() {
  [[ "$1" =~ ^[A-Za-z0-9][A-Za-z0-9._/-]{0,99}$ && ! "$1" =~ \.\. && ! "$1" =~ // && ! "$1" =~ /$ && ! "$1" =~ \.lock$ && ! "$1" =~ /\. ]]
}
branch_name "$published" && branch_name "$branch" || stop "--published, --branch: a branch's name"
[ "$published" != "$branch" ] && [ "$published" != hive-state ] && [ "$branch" != hive-state ] || stop "the published branch, the hive's branch and hive-state are three branches"
named='^[A-Za-z0-9][A-Za-z0-9 ._/()-]{0,99}$'
[[ "$check" =~ $named ]] || stop "--check: a check's name"
UNPAUSE=hive-unpause

gh="$(command -v gh 2>/dev/null)" || gh=""
case "$gh" in /*) ;; *) stop "no gh on this machine's PATH: install GitHub's gh, then gh auth login --scopes workflow" ;; esac
git="$(command -v git 2>/dev/null)" || git=""
case "$git" in /*) ;; *) stop "no git on this machine's PATH" ;; esac
scratch="$(mktemp -d)" || stop "no scratch folder"
trap 'rm -rf "$scratch"' EXIT
api() { "$gh" api "$@" 2>"$scratch/said"; }
# git on the clone, reading it alone: no hook, no monitor of the work tree, no other configuration than the person's own.
gitc() { "$git" -c core.hooksPath=/dev/null -c core.fsmonitor=false -C "$clone" "$@"; }
here="$(cd "$(dirname "$0")" && pwd -P)" || stop "the hive's tools cannot be found"
settings_sh="$here/settings.sh"
[ -f "$settings_sh" ] || stop "settings.sh is not beside this script: take the hive afresh"

# ---- what the clone holds -------------------------------------------------------------------------------------------
[ -d "$clone" ] && [ ! -L "$clone" ] || stop "--clone: $clone is not a folder of its own"
clone="$(cd "$clone" && pwd -P)" || stop "--clone cannot be read"
[ "$(gitc rev-parse --is-inside-work-tree 2>/dev/null)" = true ] || stop "--clone: $clone is not a clone git reads"
# The three branches by their role (P the published one, B the hive's, S hive-state): name_R, local_R (the clone's commit),
# remote_R (GitHub's, or empty), subject_R, push_R (new, forward, or empty: nothing to push). (No arrays: bash 3.2.)
name_P="$published" name_B="$branch" name_S=hive-state
of() { eval "printf '%s' \"\${$1_$2}\""; }
for role in P B S; do
  name="$(of name $role)"
  sha="$(gitc rev-parse --verify --quiet "refs/heads/$name^{commit}")" || stop "the clone holds no branch $name: your AI makes the three branches first (the published one, $branch, hive-state)"
  eval "local_$role=\$sha"
  words="$(shown "$(gitc log -1 --format=%s "$sha")")"
  eval "subject_$role=\$words"
done
gitc show "$local_P:hive/project.json" > /dev/null 2>&1 || stop "$published holds no hive/project.json: your AI writes the project's files first"
caller="$(gitc show "$local_P:.github/workflows/hive.yml" 2>/dev/null)" || stop "$published holds no .github/workflows/hive.yml: your AI writes the project's files first"
case "$caller" in *@0000000000000000000000000000000000000000*) stop "the caller on $published still names forty zeros: your AI writes the pin (the hive's commit) first" ;; esac
gitc merge-base --is-ancestor "$local_P" "$local_B" || stop "$branch, in the clone, is not made from $published: your AI makes it from $published"

# ---- what GitHub holds ------------------------------------------------------------------------------------------------
login="$(api --method GET user --jq .login)" || stop "gh is not signed in (gh auth login --scopes workflow, in your own terminal): $(said_gh)"
[[ "$login" =~ ^[A-Za-z0-9-]{1,39}$ ]] || stop "gh's account does not read"
exists=""
if line="$(api --method GET "repos/$project" --jq '[.full_name, .default_branch, (.permissions.admin|tostring), .visibility] | join(" ")')"; then
  read -r full default admin visibility <<<"$line"
  [ "$(printf '%s' "$full" | tr 'A-Z' 'a-z')" = "$(printf '%s' "$project" | tr 'A-Z' 'a-z')" ] || stop "GitHub answered about another repository: $(shown "$full")"
  [ "$admin" = true ] || stop "$login is no admin of $project: the repository's admin runs this"
  [ "$visibility" = public ] || stop "$project is $(shown "$visibility"): the hive's run reads it with no account, so it is public"
  exists=1
else
  grep -q "HTTP 404" "$scratch/said" || stop "GitHub did not answer about $project: $(said_gh)"
fi
# Each branch: new, there already (or GitHub's further on, from the clone's), or moved forward; never forced.
for role in P B S; do
  name="$(of name $role)" mine="$(of local $role)" there=""
  if [ -n "$exists" ]; then
    if there="$(api --method GET "repos/$project/branches/$name" --jq .commit.sha)"; then :
    elif grep -q "HTTP 404" "$scratch/said"; then there=""
    else stop "GitHub's branch $name could not be read: $(said_gh)"; fi
    [ -z "$there" ] || [[ "$there" =~ ^[0-9a-f]{40}$ ]] || stop "GitHub's branch $name does not read"
  fi
  if [ -z "$there" ]; then how=new
  elif [ "$there" = "$mine" ]; then how=""
  elif gitc cat-file -e "$there^{commit}" 2>/dev/null && gitc merge-base --is-ancestor "$there" "$mine"; then how=forward
  elif api --method GET "repos/$project/compare/$mine...$there" --jq .status 2>/dev/null | grep -qxE 'ahead|identical'; then how=""
  else stop "GitHub's $name (${there:0:12}) is not behind the clone's: nothing is forced. Fetch it into the clone, and let your AI bring the two together"
  fi
  eval "remote_$role=\$there push_$role=\$how"
done

# ---- the whole list, and the person's yes ---------------------------------------------------------------------------------
echo "On $project, with the gh of this terminal (signed in as $login), from the clone $clone:"
step=0
item() { step=$((step + 1)); echo "  $step. $1"; }
[ -n "$exists" ] || item "make the repository $project on GitHub, public"
for role in P B S; do
  name="$(of name $role)" mine="$(of local $role)" words="$(of subject $role)"
  case "$(of push $role)" in
    new) item "push $name, new, at ${mine:0:12} (« $words »)" ;;
    forward) item "push $name forward, from $(of remote $role | head -c 12) to ${mine:0:12} (« $words »)" ;;
    *) echo "     ($name is on GitHub already)" ;;
  esac
done
item "set the repository's settings (settings.sh), as follows:"
if [ -n "$exists" ] && [ -z "$push_P$push_B$push_S" ]; then
  plan="$(bash "$settings_sh" "$project" --published "$published" ${check_given:+--check "$check"} --plan 2>&1 < /dev/null)" \
    || stop "settings.sh could not read the settings: $(shown "$plan")"
  printf '%s\n' "$plan" | sed -n '2,$p' | sed 's/^/   /'
else
  echo "     - the default branch: $published"
  echo "     - rulesets made (a second run of settings.sh replaces only its own, by name, and says what it replaces):"
  echo "       « hive: other branches » (every branch but $published, $branch, hive-state, publish/*, cutter/*, revert/* and"
  echo "       hive-own/**: creation, update and deletion restricted; bypass: Repository admin), « hive: the hive's branches »"
  echo "       ($branch and hive-state: no force-push, no deletion), « hive: tags » (creation restricted; bypass: Repository"
  echo "       admin), « hive: the published branch » ($published: by pull request, no deletion, no force-push, no bypass)"
  echo "     - the Actions settings read, not changed"
fi
item "wait for the judge check \"$check\" on $published's newest commit ($((WAIT / 60)) minutes at most): on a failure, stop here"
item "lift the pause, if hive/project.json on $published says \"paused\": true: a pull request from a branch $UNPAUSE that changes that one line to false, read back, merged plainly once its check is green, its branch deleted"
item "bring $branch to $published (moved forward, never forced)"
item "set the settings again: $published's rule then requires the check \"$check\""
item "start the first run (hive.yml on $published), unless a run has written hive-state already, and wait for it ($((WAIT / 60)) minutes at most)"
echo "Then everything is read back. Nothing is ever forced or deleted but the branch $UNPAUSE it makes."
{ exec 3<> /dev/tty; } 2> /dev/null || stop "it asks the person's own yes, typed at their terminal, and there is none here: the person runs this command in their own terminal (a yes an AI relays is not one)"
printf 'Type yes to do all of it: ' >&3
answer=""
IFS= read -r -t 600 answer <&3 || answer=""
answer="${answer%$'\r'}"
[ "$answer" = yes ] || stop "not confirmed: nothing done"
export HIVE_ONE_YES=given  # (settings.sh, below: this yes covers it, typed at this same terminal, its fd 3)

done_steps=""
did() { done_steps="${done_steps:+$done_steps; }$1"; }
halt() { say WRONG "$1: done before it: ${done_steps:-nothing}; run this again to finish (what is done is passed over)"; readback; exit 1; }
readback() {
  local now
  now="$(api --method GET "repos/$project" --jq .default_branch)" || now="(not read)"
  [ "$now" = "$published" ] && say OK "default branch: $published" || say WRONG "default branch: $(shown "$now"), not $published"
  now="$(api --method GET "repos/$project/contents/hive/project.json?ref=$published" --jq '.content | @base64d | fromjson | (.paused // false) | tostring')" || now="(not read)"
  [ "$now" = false ] && say OK "the pause is lifted on $published" || say NOTE "hive/project.json on $published: paused $(shown "$now")"
  local p b
  p="$(api --method GET "repos/$project/branches/$published" --jq .commit.sha)" || p=""
  b="$(api --method GET "repos/$project/branches/$branch" --jq .commit.sha)" || b=""
  if [ -n "$p" ] && [ "$p" = "$b" ]; then say OK "$branch is at $published's commit ${p:0:12}"
  else say NOTE "$branch ($(shown "${b:0:12}")) and $published ($(shown "${p:0:12}")) differ: $branch holds what $published holds once a merge brings it"; fi
}

# check_state SHA: the judge check's state on that commit, from GitHub Actions' own runs: success, failure, pending or none
check_state() {
  local said
  said="$(api --method GET "repos/$project/commits/$1/check-runs?check_name=$(printf '%s' "$check" | sed 's/ /%20/g; s/(/%28/g; s/)/%29/g')&per_page=100" \
    --jq '[.check_runs[] | select(.app.slug == "github-actions")] | if length == 0 then "none" elif any(.status != "completed") then "pending" elif all(.conclusion == "success") then "success" else "failure" end')" || said="unread"
  printf '%s' "$said"
}
# wait_check SHA WHAT: waits for the check on that commit; returns 0 on success, 1 otherwise (said)
wait_check() {
  local waited=0 state
  while :; do
    state="$(check_state "$1")"
    case "$state" in
      success) say OK "the check \"$check\" is green on $2 (${1:0:12})"; return 0 ;;
      failure) say WRONG "the check \"$check\" failed on $2 (${1:0:12}): its log is on https://github.com/$project/commit/$1/checks; your AI reads it and mends what is its to mend"; return 1 ;;
    esac
    [ "$waited" -lt "$WAIT" ] || { say WRONG "the check \"$check\" on $2 (${1:0:12}) is $state after $((WAIT / 60)) minutes: https://github.com/$project/commit/$1/checks"; return 1; }
    sleep "$PAUSE"; waited=$((waited + (PAUSE > 0 ? PAUSE : 1)))
  done
}

# ---- 1. the repository --------------------------------------------------------------------------------------------------
if [ -z "$exists" ]; then
  owner="${project%%/*}" name="${project#*/}"
  if [ "$(printf '%s' "$owner" | tr 'A-Z' 'a-z')" = "$(printf '%s' "$login" | tr 'A-Z' 'a-z')" ]; then where=user/repos; else where="orgs/$owner/repos"; fi
  api --method POST "$where" -f "name=$name" -F private=false -F has_wiki=false --jq .full_name > /dev/null || halt "GitHub refused to make $project: $(said_gh)"
  did "the repository made"
fi

# ---- 2. the pushes, from a copy of the clone's three branches (its own configuration never read) -----------------------
if [ -n "$push_P$push_B$push_S" ]; then
  "$git" init --quiet --bare "$scratch/out.git" || halt "no room for a copy of the branches"
  "$git" -C "$scratch/out.git" -c protocol.file.allow=always fetch --quiet --no-tags "file://$clone" \
    "$local_P:refs/heads/$published" "$local_B:refs/heads/$branch" "$local_S:refs/heads/hive-state" 2>"$scratch/said" \
    || halt "the clone's branches could not be copied: $(said_gh)"
  for role in P B S; do  # (the published branch first: GitHub makes the first branch it receives the default one)
    [ -n "$(of push $role)" ] || continue
    name="$(of name $role)"
    "$git" -C "$scratch/out.git" push --quiet "https://github.com/$project.git" "refs/heads/$name:refs/heads/$name" 2>"$scratch/said" \
      || halt "the push of $name was refused (GitHub's words: $(said_gh); a token without the workflow scope is refused any change of .github/workflows: gh auth refresh -h github.com -s workflow)"
    did "$name pushed"
  done
fi
# What GitHub holds now names this project, this published branch and this hive's branch.
line="$(api --method GET "repos/$project/contents/hive/project.json?ref=$published" --jq '.content | @base64d | fromjson | [(.repo // ""), (.published // ""), (.branch // "main"), ((.paused // false) | tostring)] | join(" ")')" \
  || halt "hive/project.json on $published could not be read on GitHub: $(said_gh)"
read -r said_repo said_published said_branch paused <<<"$line"
[ "$(printf '%s' "$said_repo" | tr 'A-Z' 'a-z')" = "$(printf '%s' "$project" | tr 'A-Z' 'a-z')" ] && [ "$said_published" = "$published" ] && [ "$said_branch" = "$branch" ] \
  || halt "hive/project.json names $(shown "$said_repo"), published $(shown "$said_published"), branch $(shown "$said_branch"): not $project, $published, $branch"

# ---- 3. the settings ------------------------------------------------------------------------------------------------------
settings() { bash "$settings_sh" "$project" --published "$published" ${check_given:+--check "$check"}; }
settings; code=$?
[ "$code" -eq 0 ] || halt "settings.sh ended with $code (its lines above say what)"
did "the settings set"

# ---- 4. the judge check on the published branch -----------------------------------------------------------------------
head="$(api --method GET "repos/$project/branches/$published" --jq .commit.sha)" || halt "$published could not be read: $(said_gh)"
wait_check "$head" "$published" || halt "the judge check is not green on $published"

# ---- 5. the pause lifted, by a pull request of this script's own ----------------------------------------------------------
if [ "$paused" = true ]; then
  text="$(api --method GET "repos/$project/contents/hive/project.json?ref=$head" --jq '.content | @base64d')" || halt "hive/project.json could not be read: $(said_gh)"
  blob="$(api --method GET "repos/$project/contents/hive/project.json?ref=$head" --jq .sha)" || halt "hive/project.json could not be read: $(said_gh)"
  count="$(printf '%s\n' "$text" | grep -c '^[[:space:]]*"paused":[[:space:]]*true[[:space:]]*,\{0,1\}[[:space:]]*$')"
  [ "$count" = 1 ] || halt "hive/project.json does not hold one line \"paused\": true alone: lift the pause by a pull request of your AI's, then run this again"
  printf '%s\n' "$text" | sed 's/^\([[:space:]]*"paused":[[:space:]]*\)true\([[:space:]]*,\{0,1\}[[:space:]]*\)$/\1false\2/' > "$scratch/unpaused"
  api --method POST "repos/$project/git/refs" -f "ref=refs/heads/$UNPAUSE" -f "sha=$head" --jq .ref > /dev/null \
    || { api --method PATCH "repos/$project/git/refs/heads/$UNPAUSE" -f "sha=$head" -F force=true --jq .ref > /dev/null; } \
    || halt "the branch $UNPAUSE could not be made: $(said_gh)"
  api --method PUT "repos/$project/contents/hive/project.json" -f "message=Lift the pause (launch.sh)" -f "branch=$UNPAUSE" -f "sha=$blob" \
    -f "content=$(base64 < "$scratch/unpaused" | tr -d '\n')" --jq .commit.sha > "$scratch/commit" || halt "the pause's change could not be written: $(said_gh)"
  # Read back: the branch is the published branch's commit and one more, which changes hive/project.json alone, and only
  # its "paused", to false.
  pr_head="$(tr -d '\n' < "$scratch/commit")"
  files="$(api --method GET "repos/$project/compare/$head...$pr_head" --jq '[(.ahead_by|tostring), (.behind_by|tostring), ([.files[].filename] | join(","))] | join(" ")')" || halt "the pause's change could not be read back: $(said_gh)"
  [ "$files" = "1 0 hive/project.json" ] || halt "the pause's branch reads otherwise than one change of hive/project.json: $(shown "$files")"
  same="$(api --method GET "repos/$project/contents/hive/project.json?ref=$pr_head" --jq '.content | @base64d | fromjson | [(.paused | tostring), (del(.paused) | tojson)] | join(" ")')" || halt "the pause's change could not be read back: $(said_gh)"
  before="$(api --method GET "repos/$project/contents/hive/project.json?ref=$head" --jq '.content | @base64d | fromjson | del(.paused) | tojson')" || halt "hive/project.json could not be read: $(said_gh)"
  [ "$same" = "false $before" ] || halt "the pause's change reads otherwise than \"paused\" alone, to false"
  number="$(api --method POST "repos/$project/pulls" -f "title=Lift the pause" -f "head=$UNPAUSE" -f "base=$published" \
    -f "body=Made by tools/hive/launch.sh after its one typed yes: \"paused\" set to false in hive/project.json, nothing else." --jq .number)" \
    || halt "the pause's pull request could not be opened: $(said_gh)"
  [[ "$number" =~ ^[0-9]{1,9}$ ]] || halt "GitHub's answer about the pull request does not read"
  did "pull request $number opened"
  wait_check "$pr_head" "pull request $number" || halt "the judge check is not green on the pause's pull request $number"
  api --method PUT "repos/$project/pulls/$number/merge" -f "sha=$pr_head" -f merge_method=merge --jq .sha > "$scratch/merged" \
    || halt "pull request $number could not be merged at its head: $(said_gh)"
  api --method DELETE "repos/$project/git/refs/heads/$UNPAUSE" > /dev/null || say NOTE "the branch $UNPAUSE could not be deleted: delete it on GitHub's page"
  did "the pause lifted (pull request $number merged)"
  head="$(api --method GET "repos/$project/branches/$published" --jq .commit.sha)" || halt "$published could not be read: $(said_gh)"
  # (The check on the merge's own commit: the rule requires it once it has run on the published branch's newest commit.)
  wait_check "$head" "$published, the pause lifted" || halt "the judge check is not green on $published with the pause lifted"
fi

# ---- 6. the hive's branch brought to the published branch ----------------------------------------------------------------
at="$(api --method GET "repos/$project/branches/$branch" --jq .commit.sha)" || halt "$branch could not be read: $(said_gh)"
if [ "$at" != "$head" ]; then
  api --method PATCH "repos/$project/git/refs/heads/$branch" -f "sha=$head" -F force=false --jq .object.sha > /dev/null \
    || halt "$branch could not be moved forward to $published (it holds commits $published lacks): your AI merges $published into it by a pull request"
  did "$branch brought to $published"
fi

# ---- 7. the settings again, now that the check has run ------------------------------------------------------------------
settings; code=$?
[ "$code" -eq 0 ] || halt "settings.sh ended with $code (its lines above say what)"
did "the check required on $published"

# ---- 8. the first run (none when a run has written hive-state's feed already) ----------------------------------------------
if api --method GET "repos/$project/contents/feed.json?ref=hive-state" --jq .sha > /dev/null; then
  say OK "a run has written hive-state already: no first run started"
  readback
  [ "$wrongs" -eq 0 ] || exit 1
  exit 0
fi
since="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
api --method POST "repos/$project/actions/workflows/hive.yml/dispatches" -f "ref=$published" > /dev/null || halt "the first run could not be started: $(said_gh)"
did "the first run started"
waited=0 run=""
while :; do
  run="$(api --method GET "repos/$project/actions/workflows/hive.yml/runs?event=workflow_dispatch&branch=$published&per_page=5" \
    --jq "[.workflow_runs[] | select(.created_at >= \"$since\")] | last // empty | [(.id|tostring), .status, (.conclusion // \"none\")] | join(\" \")")" || run=""
  read -r id status conclusion <<<"$run"
  if [[ "${id:-}" =~ ^[0-9]{1,15}$ ]] && [ "$status" = completed ]; then
    if [ "$conclusion" = success ]; then say OK "the first run ended well: https://github.com/$project/actions/runs/$id"
    else say WRONG "the first run ended $(shown "$conclusion"): https://github.com/$project/actions/runs/$id; your AI reads its log with you"; fi
    break
  fi
  [ "$waited" -lt "$WAIT" ] || { say WRONG "the first run has not ended after $((WAIT / 60)) minutes: https://github.com/$project/actions"; break; }
  sleep "$PAUSE"; waited=$((waited + (PAUSE > 0 ? PAUSE : 1)))
done

readback
[ "$wrongs" -eq 0 ] || exit 1
echo "Done: the project runs. Next, your own bee (a new session of your AI, in an empty folder, where you paste the trusted line of docs/join.md)."
exit 0
