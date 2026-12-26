#!/usr/bin/env bash
# The repository's settings for the hive, set with one typed yes (docs/hosting.md, "The repository's settings"):
#
#   settings.sh <owner/name> [--published <branch>] [--check <name>] [--plan]
#
# --plan prints what it would set and stops there, asking nothing (launch.sh shows it in its own list). Read by launch.sh
# in a shell of its own, after the yes typed there (« . settings.sh », never run as a command), it asks no second yes:
# launch.sh's list held this plan, or what it makes on a repository not yet there; and it stops, setting nothing, where a
# ruleset of its names holds anything else than what it sets (or than what it set before: for the published branch's,
# before the check was required; for the tags', their creation alone; for the other branches', the owner's own left out
# at one level), or where it would drop a required check: run alone, it says what it would replace and asks.
# Run as a command, it always asks its own yes, whatever its environment holds. (A guard against a run by mistake, as the
# yes is: not against an agent that holds the person's gh and goes round its guide, which could call GitHub itself.)
#
# Run by the person, in their own terminal, with their own gh signed in as an admin of the repository. It reads the
# project's settings (hive/project.json on GitHub's default branch, or on --published when that branch is another),
# prints what it will set, asks one yes typed at the terminal (/dev/tty: no schedule and no plain shell of an AI has one,
# and a yes an AI relays is not the person's; a guard against a run by mistake, not against an AI that would go round
# its guide, which forbids it), then sets, with that gh:
#   - GitHub's default branch: the published branch;
#   - « hive: other branches »: every branch but the published one, the hive's branch, hive-state, publish/*, cutter/*,
#     revert/*, the owner's own hive-own/**/* and hive-pr/** (the branches the architect's guide and launch.sh push for their
#     own pull requests: never through the admin's bypass): their creation, update and deletion restricted, the Repository admin role in its
#     bypass list (a personal repository's bypass list takes roles alone);
#   - « hive: the hive's branches »: the hive's branch and hive-state, no force-push, no deletion (the run writes them);
#   - « hive: tags »: the creation, update and deletion of tags restricted, the Repository admin role in its
#     bypass list (a project set before by this script, with the creation alone, has the two others added);
#   - « hive: the published branch »: a pull request to change it, the judge check required once it has run there
#     (until then, the command to run again later is printed), no deletion, no force-push, and no bypass: the owner
#     merges their own pull requests plainly (docs/architect.md, section 6);
#   - the approval of fork pull requests' workflows: all_external_contributors, the strictest of GitHub's three (a pull
#     request from a fork runs its own workflows in the project once someone approves them);
# then reads everything back, and checks, changing nothing, the other Actions settings (allowed actions, the workflows' default
# token, whether Actions may create pull requests): WRONG with the command that mends each. A second run updates the
# rulesets it made (found by their names and targets), never makes them twice, and says first, of each, what it replaces
# (GitHub replaces a ruleset whole: what the person added to it since is dropped); it deletes nothing, and says WRONG,
# with the command that removes it, of any other ruleset that still restricts what these leave free.
# Exit 0 when all reads back as set, 1 on a WRONG, 2 when it stopped before the yes (no terminal, no yes): nothing was set.
# A refusal of GitHub's after the yes stops the setting: a WRONG says what was already set, the read-back still runs,
# and a second run sets the rest.
# An AI never runs it: it prints this line for the person, and checks the result with hive.py doctor --network --gh.
# tools/hive/test_hive.py (TestTheSettings) runs it with a stand-in for gh. Bash 3.2 or later, gh, no jq: gh's own --jq.
{ builtin set +x +v +a +e +u +o pipefail; builtin unset BASH_ENV ENV CDPATH; } 2>/dev/null
# (launch.sh's yes covers this script only where launch.sh reads it in its own shell: run as a command, never.)
if [ "${BASH_SOURCE[0]}" = "$0" ]; then builtin unset launch_yes; fi
builtin unset GH_HOST GH_REPO GH_ENTERPRISE_TOKEN GITHUB_ENTERPRISE_TOKEN GH_DEBUG DEBUG GH_PAGER GH_PATH GH_FORCE_TTY  # (github.com alone, no trace)
builtin unset HTTPS_PROXY https_proxy HTTP_PROXY http_proxy ALL_PROXY all_proxy SSL_CERT_FILE SSL_CERT_DIR CURL_CA_BUNDLE  # (to GitHub alone, by the system's certificates)
for imported in $(builtin compgen -A function); do builtin unset -f "$imported"; done
set -u
export LC_ALL=C GH_PROMPT_DISABLED=1 GH_NO_UPDATE_NOTIFIER=1

stop() { echo "settings.sh: $1" >&2; exit 2; }
wrongs=0
say() { echo "$1 $2"; [ "$1" != WRONG ] || wrongs=$((wrongs + 1)); }
shown() { printf '%s' "$1" | LC_ALL=C tr -d '\000-\037\177' | head -c 300; }  # (GitHub's or the project's words, printed: no character of control)
shown_whole() { printf '%s' "$1" | LC_ALL=C tr -d '\000-\037\177' | head -c 4000; }  # (a ruleset as it reads: every field of it shown)
said_gh() { shown "$(head -c 600 "$scratch/said")"; }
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
HIVE_REPOSITORY="$(hive_address "$(case "${BASH_SOURCE[0]}" in (*/*) printf '%s' "${BASH_SOURCE[0]%/*}" ;; (*) printf . ;; esac)/address")" || stop "no address of the hive beside this script (tools/hive/address, one line owner/name): take the hive afresh"
project="${1:-}"
[ $# -ge 1 ] && shift || stop "settings.sh <owner/name> [--published <branch>] [--check <name>]"
[[ "$project" =~ ^[A-Za-z0-9]([A-Za-z0-9-]{0,37}[A-Za-z0-9])?/[A-Za-z0-9._-]{1,100}$ && ! "$project" =~ \.[Gg][Ii][Tt]$ && ! "$project" =~ /\.+$ ]] \
  || stop "the project as owner/name"
published="" check="judge" check_given="" plan_only=""
while [ $# -gt 0 ]; do
  case "$1" in
    --plan) plan_only=1; shift ;;
    --published) [ $# -ge 2 ] || stop "--published <branch>"; published="$2"; shift 2 ;;
    --check) [ $# -ge 2 ] || stop "--check <name>"; check="$2" check_given=1; shift 2 ;;
    *) stop "unknown argument: $1" ;;
  esac
done
branch_name() {  # branch_name NAME: a branch's name the hive takes (no space, quote, glob, ref syntax), or false
  [[ "$1" =~ ^[A-Za-z0-9][A-Za-z0-9._/-]{0,99}$ && ! "$1" =~ \.\. && ! "$1" =~ // && ! "$1" =~ /$ && ! "$1" =~ \.lock$ && ! "$1" =~ /\. ]]
}
[ -z "$published" ] || branch_name "$published" || stop "--published: a branch's name"
named='^[A-Za-z0-9][A-Za-z0-9 ._/()-]{0,99}$'  # (in a variable: a backslash in a bracket would be taken as itself)
[[ "$check" =~ $named ]] || stop "--check: a check's name"

gh="$(command -v gh 2>/dev/null)" || gh=""
case "$gh" in /*) ;; *) stop "no gh on this machine's PATH: install GitHub's gh, then gh auth login --scopes workflow" ;; esac
api() { "$gh" api "$@" 2>"$scratch/said"; }
scratch="$(mktemp -d)" || stop "no scratch folder"
trap 'rm -rf "$scratch"' EXIT

# ---- what GitHub says now -------------------------------------------------------------------------------------------
line="$(api --method GET "repos/$project" --jq '[.full_name, .default_branch, (.permissions.admin|tostring), .owner.type] | join(" ")')" \
  || stop "GitHub did not answer about $project with this gh (gh auth status says which account it is signed in as): $(said_gh)"
read -r full default admin owner <<<"$line"
[ "$(printf '%s' "$full" | tr 'A-Z' 'a-z')" = "$(printf '%s' "$project" | tr 'A-Z' 'a-z')" ] || stop "GitHub answered about another repository: $(shown "$full")"
[ "$admin" = true ] || stop "the account gh is signed in as is no admin of $project: the repository's admin runs this (gh auth status)"
branch_name "$default" || stop "GitHub's default branch has a name the hive does not take"
from="${published:-$default}"
settings="$(api --method GET "repos/$project/contents/hive/project.json?ref=$from" --jq '.content | gsub("\n"; "") | @base64d | fromjson | [(.published // ""), (.branch // "main"), (.repo // "")] | join(" ")')" \
  || { if [ -z "$published" ]; then
         stop "GitHub's default branch, $default, holds no hive/project.json that reads: give the branch the project publishes: settings.sh $project --published <that branch>"
       fi
       stop "$published holds no hive/project.json that reads"; }
read -r said_published branch said_repo <<<"$settings"
[ "$(printf '%s' "$said_repo" | tr 'A-Z' 'a-z')" = "$(printf '%s' "$project" | tr 'A-Z' 'a-z')" ] || stop "hive/project.json on $from names another repository: $(shown "$said_repo")"
[ "$said_published" = "$from" ] || stop "hive/project.json on $from says the project publishes $(shown "${said_published:-nothing}"), not $from: give that branch with --published"
published="$from"
branch_name "$branch" || stop "hive/project.json names a branch the hive does not take"
[ "$branch" != "$published" ] && [ "$branch" != hive-state ] && [ "$published" != hive-state ] || stop "the published branch, the hive's branch and hive-state are three branches"
for name in "$published" "$branch" hive-state; do
  api --method GET "repos/$project/branches/$name" --jq .name > /dev/null || stop "no branch $name on GitHub yet: push it first (the published one before the others), then run this again"
done
checks_read=1
checked="$(api --method GET "repos/$project/commits/$published/check-runs?check_name=$(printf '%s' "$check" | sed 's/ /%20/g; s/(/%28/g; s/)/%29/g')&per_page=100" \
  --jq '[.check_runs[] | select(.app.slug == "github-actions")] | [(length|tostring), ((.[0].app.id // 0)|tostring)] | join(" ")')" || { checked="0 0"; checks_read=""; }
read -r runs app <<<"$checked"  # (GitHub Actions' own runs of that check alone: another app's check of the same name is not it)
[[ "$runs" =~ ^[0-9]{1,9}$ && "$app" =~ ^[0-9]{1,12}$ ]] || { runs=0; app=0; checks_read=""; }
listed="$(api --method GET --paginate "repos/$project/rulesets?includes_parents=false&per_page=100" --jq '.[] | "\(.id) \(.target) \(.name)"')" || stop "GitHub's list of the rulesets could not be read"

# ---- the four rulesets ----------------------------------------------------------------------------------------------
A="hive: other branches" B="hive: the hive's branches" C="hive: tags" D="hive: the published branch"
id_of() {  # id_of NAME TARGET: the id of the ruleset of that name and target (branch or tag), or nothing
  local number target name
  while IFS=' ' read -r number target name; do
    [ "$name" = "$1" ] && [ "$target" = "$2" ] && [[ "$number" =~ ^[0-9]{1,12}$ ]] && { printf '%s' "$number"; return 0; }
  done <<<"$listed"
  return 0
}
target_of() { if [ "$1" = C ]; then echo tag; else echo branch; fi; }
# Two rulesets of one of these names and targets: which one this script would replace is not its to choose.
for one in A B C D; do
  eval "name=\$$one"
  same=""
  while IFS=' ' read -r number target given; do
    [ "$given" = "$name" ] && [ "$target" = "$(target_of "$one")" ] && same="$same $(shown "$number")"
  done <<<"$listed"
  case "$same" in *" "*" "*) stop "several rulesets are named \"$name\", with the target $(target_of "$one") (ids$same): delete the one you do not keep (gh api -X DELETE repos/$project/rulesets/<its id>), then run this again" ;; esac
done
ADMIN='{"actor_id":5,"actor_type":"RepositoryRole","bypass_mode":"always"}'
printf '%s' "{\"name\":\"$A\",\"target\":\"branch\",\"enforcement\":\"active\",\"bypass_actors\":[$ADMIN],\"conditions\":{\"ref_name\":{\"include\":[\"~ALL\"],\"exclude\":[\"refs/heads/$published\",\"refs/heads/$branch\",\"refs/heads/hive-state\",\"refs/heads/publish/*\",\"refs/heads/cutter/*\",\"refs/heads/revert/*\",\"refs/heads/hive-own/**\",\"refs/heads/hive-own/**/*\",\"refs/heads/hive-pr/**\"]}},\"rules\":[{\"type\":\"creation\"},{\"type\":\"update\"},{\"type\":\"deletion\"}]}" > "$scratch/A"
printf '%s' "{\"name\":\"$B\",\"target\":\"branch\",\"enforcement\":\"active\",\"bypass_actors\":[],\"conditions\":{\"ref_name\":{\"include\":[\"refs/heads/$branch\",\"refs/heads/hive-state\"],\"exclude\":[]}},\"rules\":[{\"type\":\"non_fast_forward\"},{\"type\":\"deletion\"}]}" > "$scratch/B"
printf '%s' "{\"name\":\"$C\",\"target\":\"tag\",\"enforcement\":\"active\",\"bypass_actors\":[$ADMIN],\"conditions\":{\"ref_name\":{\"include\":[\"~ALL\"],\"exclude\":[]}},\"rules\":[{\"type\":\"creation\"},{\"type\":\"update\"},{\"type\":\"deletion\"}]}" > "$scratch/C"
# The published branch's ruleset, made before: what of it this script keeps is read first (the check already required,
# with its app or from any source; whether the branch must be up to date before a merge; the merge methods allowed),
# with the other checks it requires, which the plan names as removed; a ruleset it cannot read stops it before the yes:
# a PUT made blind would drop them.
required="" kept="" strict=false methods="merge,rebase,squash" dropped=""
number="$(id_of "$D" branch)"
if [ -n "$number" ]; then
  current="$(api --method GET "repos/$project/rulesets/$number" --jq "[([.rules[] | select(.type == \"required_status_checks\") | (.parameters.required_status_checks // [])[] | select(.context == \"$check\") | ((.integration_id // \"any\")|tostring)] | ((map(select(. != \"any\")) | first) // first // \"\")), ([.rules[] | select(.type == \"required_status_checks\") | .parameters.strict_required_status_checks_policy] | first // false | tostring), ([.rules[] | select(.type == \"pull_request\") | .parameters.allowed_merge_methods // empty] | first // [\"merge\",\"rebase\",\"squash\"] | sort | join(\",\")), ([.rules[] | select(.type == \"required_status_checks\") | (.parameters.required_status_checks // [])[] | select(.context != \"$check\") | .context] | join(\", \")), ([.rules[] | select(.type == \"required_status_checks\") | (.parameters.required_status_checks // [])[] | select(.context == \"$check\")] | length | tostring)] | join(\"|\")")" \
    || stop "the ruleset \"$D\" ($number) could not be read: nothing was set (a ruleset replaced without its reading would drop the check it requires); run this again"
  IFS='|' read -r was_app was_strict was_methods dropped twice <<<"$current"  # (the first may be empty: a separator of its own)
  [ "$was_app" != 0 ] || was_app=any  # (an app numbered 0 is none: any source)
  [[ "$was_strict" =~ ^(true|false)$ && "$was_methods" =~ ^(merge|rebase|squash)(,(merge|rebase|squash)){0,2}$ ]] \
    && [[ -z "$was_app" || "$was_app" = any || "$was_app" =~ ^[0-9]{1,12}$ ]] && [[ "$twice" =~ ^[0-9]{1,4}$ ]] || stop "the ruleset \"$D\" ($number) reads in a shape this script does not take: nothing was set"
  strict="$was_strict" methods="$was_methods"
  if [ "$runs" -eq 0 ] || [ "$app" -eq 0 ]; then
    # The check already required, and no run of it read on the published branch's newest commit (one merged since,
    # say, or GitHub's answer not read): the requirement is kept as it is, its app or any source, never dropped.
    [ -n "$was_app" ] && { runs=1; app="$was_app"; kept=1; }
  elif [ "$was_app" = any ]; then
    # Required from any source already, and run since by GitHub Actions: kept from any source, never narrowed to that app
    # (the owner chose it so, and another app of theirs may report it).
    app=any kept=1
  fi
fi
if [ "$runs" -gt 0 ] && [ "$app" != 0 ]; then
  if [ "$app" = any ]; then source=""; else source=",\"integration_id\":$app"; fi
  required=",{\"type\":\"required_status_checks\",\"parameters\":{\"strict_required_status_checks_policy\":$strict,\"required_status_checks\":[{\"context\":\"$check\"$source}]}}"
fi
merge_list="\"$(printf '%s' "$methods" | sed 's/,/","/g')\""
printf '%s' "{\"name\":\"$D\",\"target\":\"branch\",\"enforcement\":\"active\",\"bypass_actors\":[],\"conditions\":{\"ref_name\":{\"include\":[\"refs/heads/$published\"],\"exclude\":[]}},\"rules\":[{\"type\":\"deletion\"},{\"type\":\"non_fast_forward\"},{\"type\":\"pull_request\",\"parameters\":{\"required_approving_review_count\":0,\"dismiss_stale_reviews_on_push\":false,\"require_code_owner_review\":false,\"require_last_push_approval\":false,\"required_review_thread_resolution\":false,\"allowed_merge_methods\":[$merge_list]}}$required]}" > "$scratch/D"

# What a ruleset reads as on GitHub, in one line: its name, target, enforcement, branches, rules' types, bypass list,
# required checks (each with its app, and whether the branch must be up to date), and the settings of its pull request
# rule (those this script sets, and the merge methods it allows). The plan says what a second run replaces (a PUT
# replaces a ruleset whole: what the person added since is dropped), and the read-back compares the same.
joined() { local IFS=,; printf '%s' "$*"; }
sorted() { printf '%s\n' "$@" | LC_ALL=C sort | { local all=() one; while IFS= read -r one; do all+=("$one"); done; joined "${all[@]}"; }; }
CANON='[.name, .target, .enforcement, (.conditions.ref_name.include|sort|join(",")), ((.conditions.ref_name.exclude // [])|sort|join(",")), ([.rules[].type]|sort|join(",")), ([(.bypass_actors // [])[] | "\(.actor_type):\(.actor_id):\(.bypass_mode)"]|sort|join(",")), ([.rules[] | select(.type=="required_status_checks") | .parameters | "strict=\(.strict_required_status_checks_policy // false):create=\(.do_not_enforce_on_create // false):" + ([(.required_status_checks // [])[] | "\(.context)@\(.integration_id // "any")"]|sort|join(","))] | join("")), ([.rules[] | select(.type=="pull_request") | .parameters as $p | (["dismiss_stale_reviews_on_push","require_code_owner_review","require_last_push_approval","required_approving_review_count","required_review_thread_resolution"] | map("\(.)=\($p[.])")) + ["reviewers=\(($p.required_reviewers // []) | length)", "merges=" + (($p.allowed_merge_methods // ["merge","rebase","squash"]) | sort | join(","))] | join(";")] | join(""))] | join("|")'
expect_A="$A|branch|active|~ALL|$(sorted "refs/heads/$published" "refs/heads/$branch" refs/heads/hive-state 'refs/heads/publish/*' 'refs/heads/cutter/*' 'refs/heads/revert/*' 'refs/heads/hive-own/**' 'refs/heads/hive-own/**/*' 'refs/heads/hive-pr/**')|creation,deletion,update|RepositoryRole:5:always||"
# (The ruleset on other branches as this script set it before it left out the owner's own branches at every level:
# GitHub's ** at a pattern's end takes one level, and the owner's bee pushes hive-own/hive/ready.)
before_A="$A|branch|active|~ALL|$(sorted "refs/heads/$published" "refs/heads/$branch" refs/heads/hive-state 'refs/heads/publish/*' 'refs/heads/cutter/*' 'refs/heads/revert/*' 'refs/heads/hive-own/**' 'refs/heads/hive-pr/**')|creation,deletion,update|RepositoryRole:5:always||"
expect_B="$B|branch|active|$(sorted "refs/heads/$branch" refs/heads/hive-state)||deletion,non_fast_forward|||"
expect_C="$C|tag|active|~ALL||creation,deletion,update|RepositoryRole:5:always||"
# (The tags' ruleset as this script set it before it restricted their updates and deletions: what a project
# set then holds, which a run of this one, a launch's included, sets again with the two added.)
before_C="$C|tag|active|~ALL||creation|RepositoryRole:5:always||"
expect_D="$D|branch|active|refs/heads/$published||$(sorted deletion non_fast_forward pull_request ${required:+required_status_checks})||${required:+strict=$strict:create=false:$check@$app}|dismiss_stale_reviews_on_push=false;require_code_owner_review=false;require_last_push_approval=false;required_approving_review_count=0;required_review_thread_resolution=false;reviewers=0;merges=$methods"
# (The published branch's ruleset as this script sets it before its check has run: what a launch finds there between its
# two settings.)
before_D="$D|branch|active|refs/heads/$published||$(sorted deletion non_fast_forward pull_request)|||dismiss_stale_reviews_on_push=false;require_code_owner_review=false;require_last_push_approval=false;required_approving_review_count=0;required_review_thread_resolution=false;reviewers=0;merges=$methods"
unseen=""
approval_path="repos/$project/actions/permissions/fork-pr-contributor-approval" APPROVAL=all_external_contributors
approval="$(api --method GET "$approval_path" --jq .approval_policy)" || approval=""  # (not read: set all the same, as nothing is stricter)

# ---- what will be set, and the person's yes --------------------------------------------------------------------------
echo "On $project (published branch $published, the hive's branch $branch), with the gh of this terminal:"
[ "$default" = "$published" ] && echo "  - the default branch stays $published" || echo "  - the default branch: $default -> $published"
for one in A B C D; do
  eval "name=\$$one wanted=\$expect_$one"
  number="$(id_of "$name" "$(target_of "$one")")"
  if [ -z "$number" ]; then echo "  - a ruleset \"$name\", made:"
  else
    if ! reads="$(api --method GET "repos/$project/rulesets/$number" --jq "$CANON")"; then
      echo "  - the ruleset \"$name\" ($number), REPLACED WHOLE: it could not be read now, so what it holds is not shown, and what these do not set is dropped:"
      unseen="$unseen \"$name\""
    elif [ "$reads" = "$wanted" ]; then echo "  - the ruleset \"$name\" ($number), set again as it is:"
    elif [ "$one" = D ] && [ "$reads" = "$before_D" ]; then echo "  - the ruleset \"$name\" ($number), as this script set it before its check had run, set again:"
    elif [ "$one" = A ] && [ "$reads" = "$before_A" ]; then echo "  - the ruleset \"$name\" ($number), as this script set it before (the owner's own branches left out at one level alone), set again with them left out at every level:"
    elif [ "$one" = C ] && [ "$reads" = "$before_C" ]; then echo "  - the ruleset \"$name\" ($number), as this script set it before (the creation of tags alone), set again with their update and deletion restricted too:"
    else unseen="$unseen \"$name\""; echo "  - the ruleset \"$name\" ($number), REPLACED WHOLE: what it holds now and these do not set (a rule, a bypass, a check or a pull request's setting added since) is dropped. It reads now: $(shown_whole "$reads")"; fi
  fi
  case "$one" in
    A) echo "      every branch but $published, $branch, hive-state, publish/*, cutter/*, revert/*, hive-own/**/* and hive-pr/** (the architect's guide's own pull requests): creation, update and deletion restricted; bypass: Repository admin. (An account with the write role passes none of these, but pushes the branches left out, $branch and hive-state, and merges its own pull requests into $published, its workflows included, once their check is green: give that role only to whom you trust as yourself)" ;;
    B) echo "      $branch and hive-state: no force-push, no deletion; no bypass" ;;
    C) echo "      every tag: creation, update and deletion restricted; bypass: Repository admin" ;;
    D) echo "      $published: changed by pull request (no approval asked), no deletion, no force-push; no bypass: you merge your own pull requests plainly"
       if [ -n "$kept" ] && [ "$app" = any ]; then echo "      the check \"$check\" still required, from any source (it was already)"
       elif [ -n "$kept" ]; then echo "      the check \"$check\" still required (it was already)"
       elif [ -n "$required" ]; then echo "      the check \"$check\" required (it has run on $published)"
       elif [ -z "$checks_read" ]; then echo "      the check \"$check\" not required yet: GitHub's runs of it on $published could not be read (run this again)"
       else echo "      the check \"$check\" not required yet: it has not run on $published (run this again once it has)"; fi
       if [ "$strict" != false ] && [ -n "$required" ]; then echo "      the branch kept to be up to date before a merge (as it was)"
       elif [ "$strict" != false ]; then echo "      the rule that the branch be up to date before a merge goes with the check, not required now"; fi
       [ -z "$dropped" ] || echo "      REMOVED: the required check(s) $(shown_whole "$dropped"), which this script does not keep (it requires \"$check\" alone)"
       [ "${twice:-0}" -le 1 ] || echo "      the check \"$check\", required $twice times in that ruleset, required once"
       [ "$methods" = merge,rebase,squash ] || echo "      the merge methods kept as they were: $methods" ;;
  esac
done
if [ "$approval" = "$APPROVAL" ]; then echo "  - a fork pull request's workflows wait for someone's approval, for every outside contributor: stays ($APPROVAL)"
else echo "  - a fork pull request's workflows wait for someone's approval, for every outside contributor: $(shown "${approval:-not read}") -> $APPROVAL"; fi
echo "  - the other Actions settings are read, not changed."
others=""  # (a loop of its own, not in a $(...): bash 3.2 misreads a case's ) there)
while IFS=' ' read -r number target name; do
  [ -n "$name" ] || continue
  case "$target:$name" in "branch:$A"|"branch:$B"|"tag:$C"|"branch:$D") ;; *) others="$others $(shown "$number")" ;; esac
done <<<"$listed"
[ -z "$others" ] || echo "  - other rulesets ($others ) are kept as they are, but for those below"
# Another ruleset that restricts what these leave free (an update of the published branch, or more than a force-push, a
# deletion or a creation on the hive's branch and hive-state), read now as GitHub applies it: turned off (its
# enforcement disabled: nothing deleted, and it is turned on again on GitHub's page), shown here by its number before the
# yes. One GitHub names otherwise than by a number is said WRONG after, as before.
rules_on() { api --method GET "repos/$project/rules/branches/$1?per_page=100" --jq '.[] | "\(.type) \(.ruleset_id)"'; }
off=""
ours=" $(id_of "$A" branch) $(id_of "$B" branch) $(id_of "$C" tag) $(id_of "$D" branch) "
for probe in "$published" "$branch" hive-state; do
  applied="$(rules_on "$probe")" || { echo "  - the rules GitHub applies to $probe could not be read now: another ruleset that restricts what these leave free there is not shown here (the read-back, after the yes, says it)"; continue; }
  while read -r type number rest; do
    [ -n "$type" ] && [[ "$number" =~ ^[0-9]{1,12}$ ]] || continue
    case "$ours $off " in *" $number "*) continue ;; esac
    # (only a ruleset of the repository's own, which its list names: one of an organization's stays said WRONG after)
    printf '%s\n' "$listed" | grep -q "^$number " || continue
    case "$probe:$type" in
      "$published:update") ;;
      "$published:"*) continue ;;
      *:non_fast_forward|*:deletion|*:creation) continue ;;
    esac
    off="$off $number"
    name="$(while IFS=' ' read -r n t rest; do [ "$n" = "$number" ] && { printf '%s' "$rest"; break; }; done <<<"$listed")"
    echo "  - the ruleset $number (« $(shown "$name") ») restricts $(shown "$type") on $probe, which these leave free: turned off (its enforcement disabled; nothing deleted; you turn it on again in the repository's settings, Rules)"
  done <<<"$applied"
done
[ -z "$plan_only" ] || exit 0
# (launch.sh's yes covers this script only where launch.sh itself, the one beside it, reads it after that yes: neither an
# environment's word nor a shell that sources it otherwise carries it)
caller="${BASH_SOURCE[1]:-}" beside="$(cd "$(dirname "${BASH_SOURCE[0]}")" 2>/dev/null && pwd -P)/launch.sh"
[ -n "$caller" ] && [ "$(cd "$(dirname "$caller")" 2>/dev/null && pwd -P)/$(basename "$caller")" = "$beside" ] || builtin unset launch_yes
if [ "${launch_yes:-}" = given ] && [ "${BASH_SOURCE[0]}" != "$0" ]; then
  # (Read by launch.sh after its yes: still at a terminal of the person's, as that yes was; only the reading of a second
  # yes is left out.)
  { exec 4<> /dev/tty; } 2> /dev/null || stop "it runs at the person's own terminal, and there is none here: the person runs launch.sh in their own terminal"
  exec 4>&-
  [ -z "$unseen$dropped$off" ] || stop "a ruleset holds what launch.sh's list did not show ($(shown "$unseen${dropped:+, checks $dropped}${off:+, rulesets to turn off:$off}")): nothing was set. Run settings.sh alone in your own terminal, read what it would replace, and answer it; then run launch.sh again"
  echo "  (the yes typed for launch.sh covers these)"
else
  [ -t 0 ] && { exec 3<> /dev/tty; } 2> /dev/null || stop "it asks the person's own yes, typed at their terminal, and there is none here: the person runs this command in their own terminal (a yes an AI relays is not one)"
  printf 'Type yes to set them: ' >&3
  said=""
  IFS= read -r -t 600 said <&3 || said=""
  said="${said%$'\r'}"  # (a console that ends the line with CR LF)
  exec 3>&-
  [ "$said" = yes ] || stop "not confirmed: nothing changed"
fi

# ---- set (a refusal stops the setting, never the read-back: what took effect is read and said) -------------------------
set_done="" failed="" id_A="" id_B="" id_C="" id_D=""
if [ "$default" != "$published" ]; then
  if api --method PATCH "repos/$project" -f "default_branch=$published" --jq .default_branch > /dev/null; then set_done="the default branch"
  else failed="GitHub refused the default branch: $(said_gh)"; fi
fi
for one in A B C D; do
  [ -z "$failed" ] || break
  eval "name=\$$one"
  number="$(id_of "$name" "$(target_of "$one")")"
  if [ -n "$number" ]; then
    made="$(api --method PUT "repos/$project/rulesets/$number" --input "$scratch/$one" --jq .id)" || { failed="GitHub refused the ruleset \"$name\": $(said_gh)"; break; }
  else
    made="$(api --method POST "repos/$project/rulesets" --input "$scratch/$one" --jq .id)" || { failed="GitHub refused the ruleset \"$name\": $(said_gh)"; break; }
  fi
  [[ "$made" =~ ^[0-9]{1,12}$ ]] || { failed="GitHub's answer about the ruleset \"$name\" does not read"; break; }
  eval "id_$one=$made"
  set_done="${set_done:+$set_done, }the ruleset \"$name\""
done
for number in $off; do
  [ -z "$failed" ] || break
  # (the whole ruleset as it reads, its enforcement alone changed: a PUT replaces it whole)
  api --method GET "repos/$project/rulesets/$number" --jq '{name, target, enforcement: "disabled", bypass_actors: (.bypass_actors // []), conditions, rules}' > "$scratch/off" \
    && api --method PUT "repos/$project/rulesets/$number" --input "$scratch/off" --jq .enforcement > /dev/null \
    && set_done="${set_done:+$set_done, }the ruleset $number turned off" || failed="GitHub refused to turn off the ruleset $number: $(said_gh)"
done
if [ -z "$failed" ] && [ "$approval" != "$APPROVAL" ]; then
  if api --method PUT "$approval_path" -f "approval_policy=$APPROVAL" > /dev/null; then set_done="${set_done:+$set_done, }the approval of fork pull requests' workflows"
  else failed="GitHub refused the approval of fork pull requests' workflows: $(said_gh)"; fi
fi
[ -z "$failed" ] || say WRONG "$failed: already set: ${set_done:-nothing}; what follows reads what took effect; run this again to finish"

# ---- read back --------------------------------------------------------------------------------------------------------
for one in A B C D; do
  eval "name=\$$one number=\$id_$one wanted=\$expect_$one"
  [ -n "$number" ] || number="$(id_of "$name" "$(target_of "$one")")"
  [ -n "$number" ] || { say WRONG "ruleset \"$name\": not set"; continue; }
  got="$(api --method GET "repos/$project/rulesets/$number" --jq "$CANON")" || got="(not read)"
  if [ "$got" = "$wanted" ]; then say OK "ruleset \"$name\" ($number) reads back as set"
  else say WRONG "ruleset \"$name\" ($number) reads back otherwise than set: $(shown "$got")"; fi
done
now="$(api --method GET "repos/$project" --jq .default_branch)" || now="(not read)"
[ "$now" = "$published" ] && say OK "default branch: $published" || say WRONG "default branch: $(shown "$now"), not $published"
# What GitHub applies now, every ruleset counted: another one may still restrict what these leave free.
for probe in "$published" "$branch" hive-state; do
  applied="$(rules_on "$probe")" || { say WRONG "the rules GitHub applies to $probe could not be read"; continue; }
  count=0
  while IFS= read -r _; do count=$((count + 1)); done <<<"$applied"
  [ "$count" -lt 100 ] || { say WRONG "the rules GitHub applies to $probe fill a page of its answer: not judged whole here; read them in the repository's settings (Rules)"; continue; }
  while read -r type number rest; do
    [ -n "$type" ] || continue
    type="$(shown "$type")" number="$(shown "$number")"
    case "$probe:$type" in
      "$published:update") ;;  # (every merge would need a bypass)
      "$published:"*) continue ;;  # (the published branch's other rules are the person's choice)
      *:non_fast_forward|*:deletion|*:creation) continue ;;  # (the hive's branch and hive-state: any other rule may refuse the run's pushes)
    esac
    if [[ "$number" =~ ^[0-9]{1,12}$ ]]; then
      say WRONG "the ruleset $number restricts $type on $probe, which these leave free: leave $probe out of it, or delete it: gh api -X DELETE repos/$project/rulesets/$number"
    else say WRONG "a ruleset GitHub names otherwise than by a number restricts $type on $probe, which these leave free: leave $probe out of it in the repository's settings (Rules)"; fi
  done <<<"$applied"
done
now="$(api --method GET "$approval_path" --jq .approval_policy)" || now="(not read)"
if [ "$now" = "$APPROVAL" ]; then say OK "a fork pull request's workflows wait for approval, for every outside contributor"
else
  held=""
  [ "$owner" != Organization ] || held="; where GitHub goes on refusing it, the organization ${project%/*} may hold this setting: its owner sets it at https://github.com/organizations/${project%/*}/settings/actions (Actions, General, approval of fork pull requests' workflows)"
  say WRONG "approval of fork pull requests' workflows: $(shown "$now") (wanted: $APPROVAL): gh api -X PUT $approval_path -f approval_policy=$APPROVAL$held"
fi
actions="$(api --method GET "repos/$project/actions/permissions" --jq '[(.enabled|tostring), (.allowed_actions // "")] | join(" ")')" || actions="(not read)"
case "$actions" in
  "true all") say OK "Actions on, every action and reusable workflow allowed" ;;
  "true selected") say NOTE "a list of allowed actions: it must hold $HIVE_REPOSITORY/.github/workflows/run.yml and next.yml and the actions they name" ;;
  *) say WRONG "Actions permissions: $(shown "$actions"); the run is $HIVE_REPOSITORY's reusable workflow: gh api -X PUT repos/$project/actions/permissions -F enabled=true -f allowed_actions=all" ;;
esac
workflow="$(api --method GET "repos/$project/actions/permissions/workflow" --jq '[.default_workflow_permissions, (.can_approve_pull_request_reviews|tostring)] | join(" ")')" || workflow="(not read)"
if [ "$workflow" = "read false" ]; then
  say OK "a workflow's token reads by default, and Actions may not create or approve pull requests"
else
  say WRONG "workflow permissions: $(shown "$workflow") (wanted: read false): gh api -X PUT repos/$project/actions/permissions/workflow -f default_workflow_permissions=read -F can_approve_pull_request_reviews=false"
fi
[ -n "$required" ] || say NOTE "the check \"$check\" has not run on $published yet: once it has, run this again to require it: bash \"${BASH_SOURCE[0]}\" $project --published $published${check_given:+ --check \"$check\"}"
[ "$wrongs" -eq 0 ] || exit 1
exit 0
