#!/usr/bin/env bash
# The controller's revert of an acceptance whose private check failed (docs/controller.md, "The revert"):
#
#   revert.sh --project <owner/name> --sha <commit>
#
# <commit> is the acceptance the tick's own NOTE check line says failed, the hive's branch's tip and the only acceptance
# its publication would bring (pending=1; where others wait after it, waiting=, the branch moved past it: PERSON). The revert is made with git's plumbing alone, in a bare clone of this script's own
# (~/.hive/controller/<owner>__<name>.revert.git): its tree is the commit's first parent's, its one parent the commit
# itself, its message fixed (« Revert <12>: the private check failed »), nothing checked out, no filter, hook or merge
# run, no word of the commit's own printed or copied. Then the branch revert/<commit> pushed with gh's own credential
# helper, and its pull request to the hive's branch opened, title and body fixed. The person merges it; no tool does.
#
# One line on its standard output, « <WORD> revert name=value…: what next », and its exit code:
#   0  OPENED (the pull request), DONE (one already open for this commit);
#   10 PERSON (the hive's branch moved past the commit, a person closed the commit's revert, or the commit is not one
#      revert.sh reverts: a person looks);
#   11 WAIT (GitHub did not answer now: no answer within its bound, a server's error, no network, a rate limit; nothing
#      more done: call again at the next tick, which finds what GitHub may have made unseen);
#   2  REFUSED (a command line it does not read, a commit with no FAIL or that the person released) or CANNOT (git, gh, or GitHub's plain refusal of a question, HTTP 4xx).
# Needs bash, git and gh signed in as the project's publisher. tools/hive/test_hive.py (TestTheRevert) runs it.
{ builtin set +x +v +a +e +u +o pipefail; builtin unset BASH_ENV ENV CDPATH; } 2>/dev/null
builtin unset GH_HOST GH_REPO GH_TOKEN GITHUB_TOKEN GH_ENTERPRISE_TOKEN GITHUB_ENTERPRISE_TOKEN
for imported in $(builtin compgen -A function); do builtin unset -f "$imported"; done
for variable in $(builtin compgen -e); do case "$variable" in GIT_*) builtin unset "$variable" ;; esac; done
set -u
export LC_ALL=C GIT_TERMINAL_PROMPT=0 GCM_INTERACTIVE=never

line() { printf '%s revert%s: %s\n' "$1" "${2:+ $2}" "$3"; exit "$4"; }

project="" sha=""
while [ $# -gt 0 ]; do
  case "$1" in
    --project) [ $# -ge 2 ] || line REFUSED "" "--project needs owner/name" 2; project="$2"; shift 2 ;;
    --sha) [ $# -ge 2 ] || line REFUSED "" "--sha needs the commit" 2; sha="$2"; shift 2 ;;
    *) line REFUSED "" "revert.sh --project <owner/name> --sha <commit>" 2 ;;
  esac
done
[[ "$project" =~ ^[A-Za-z0-9]([A-Za-z0-9-]{0,37}[A-Za-z0-9])?/[A-Za-z0-9._-]{1,100}$ && ! "$project" =~ \.[Gg][Ii][Tt]$ ]] || line REFUSED "" "--project: owner/name" 2
[[ "$sha" =~ ^[0-9a-f]{40}$ ]] || line REFUSED "" "--sha: forty hexadecimal digits" 2
# (run by the controller's session: controller-run.sh exports HIVE_CONTROLLER_PROJECT, which the session's rules let it neither
# set nor change: its project alone, whatever the session was told)
[ -z "${HIVE_CONTROLLER_PROJECT:-}" ] || [ "$(printf '%s' "$project" | tr '[:upper:]' '[:lower:]')" = "$(printf '%s' "$HIVE_CONTROLLER_PROJECT" | tr '[:upper:]' '[:lower:]')" ] \
  || line REFUSED "" "run by the controller's session, revert.sh takes the session's own project alone" 2
gh="$(command -v gh)" || line CANNOT "commit=$sha" "gh is not on this PATH" 2
case "$gh" in *[\"\\\$\`]*) line CANNOT "commit=$sha" "gh's path holds a quote, a backslash, a dollar or a backquote" 2 ;; esac
[ -n "${HOME:-}" ] && [ -d "$HOME/.hive/controller" ] || line CANNOT "commit=$sha" "no ~/.hive/controller" 2
lower="$(printf '%s' "$project" | tr '[:upper:]' '[:lower:]')"
bare="$HOME/.hive/controller/${lower/\//__}.revert.git"
short="${sha:0:12}"

# The bound on what it runs: tools/hive/bounded.sh, beside this script in the hive's clone (in bash alone: macOS has no
# timeout; its process group, and on Windows the tree Windows knows, killed past the bound; no git asks anything)
. "$(dirname "${BASH_SOURCE[0]}")/bounded.sh" 2> /dev/null && declare -F bounded_group > /dev/null || line CANNOT "commit=$sha" "the hive's clone holds no tools/hive/bounded.sh beside revert.sh" 2
bounded() { bounded_group "$@" < /dev/null; }  # bounded SECONDS COMMAND…: the command, its input none, killed past SECONDS (124)
plain() { GIT_CONFIG_NOSYSTEM=1 git -c core.hooksPath=/dev/null -c core.fsmonitor=false --git-dir="$bare" "$@"; }
GH_SECONDS=120  # (each question to GitHub, as publish.sh's: gh, and what it started, killed past it)

# Each question to GitHub as publish.sh asks it (github, unanswered: the same split): its answer, or a line that ends here.
github() {  # github VAR ARG…: gh api ARG…, bounded (GH_SECONDS); its answer in VAR, what gh said on its error stream apart in
  # GITHUB_SAID (each line marked, then gh's own exit code: a notice of gh's never reads as the answer), and gh's exit code
  # (124 past its time)
  local both_ one_ out_="" err_="" code_=""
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
unanswered() {  # unanswered FIELDS HINT: a question GitHub did not answer (github's last): CANNOT (2) when GitHub refused it
  # plainly (HTTP 4xx, but a rate limit, 408 or 429), else WAIT (11), nothing more done: its time ran out, GitHub or the
  # network failed, and the next call asks again (never a failure told for good)
  case "$GITHUB_SAID" in
    *[Rr]"ate limit"*|*"HTTP 408"*|*"HTTP 429"*) ;;
    *"HTTP 4"[0-9][0-9]*) line CANNOT "$1" "$2" 2 ;;
  esac
  case " $1" in *" state="*) ;; *) set -- "$1${1:+ }state=unanswered" "$2" ;; esac
  line WAIT "$1" "GitHub did not answer now: nothing more done; call again at the next tick" 11
}
ask() {  # ask VAR PATH JQ: one GET by gh; its answer in VAR, or the line CANNOT or WAIT
  github "$1" --method GET "$2" --jq "$3" || unanswered "commit=$sha" "GitHub's API refused the question (gh auth status)"
}

ask published "repos/$project" '"\(.default_branch) \(.permissions.push)"'
# (the account gh answers as may push to the project: a session that took the machine's other account, its gh config not
# passed on, wrote nothing as the architect; GitHub says so of the account asking, in the same answer)
can_push="${published#* }" published="${published%% *}"
if [ "$can_push" != true ]; then
  github login --method GET user --jq .login || login=""
  [[ "$login" =~ ^[A-Za-z0-9]([A-Za-z0-9-]{0,37}[A-Za-z0-9])?$ ]] || login="an account GitHub did not name"
  line CANNOT "commit=$sha account=$login" "gh answers as $login, which cannot push to $project: every write here would be refused, or made as the wrong account (the config's gh_config_dir; gh auth status)" 2
fi
github hive --method GET -H "Accept: application/vnd.github.raw+json" "repos/$project/contents/hive/project.json?ref=$published" --jq '.branch // "main"' \
  || unanswered "commit=$sha" "hive/project.json could not be read"
[[ "$hive" =~ ^[A-Za-z0-9._][A-Za-z0-9._/-]{0,199}$ && "$hive" != *..* && "$published" =~ ^[A-Za-z0-9._][A-Za-z0-9._/-]{0,199}$ ]] \
  || line CANNOT "commit=$sha" "a branch's name of a shape this script does not read" 2  # (« branch » left out is main: hive.py's own default)
# (only an acceptance the tick's own private check failed against the published tip as it is now: the word the tick kept
# in .checked/<commit>-<tip>, by the tick alone; a FAIL against another tip, or a file's time, is no such word)
ask published_tip "repos/$project/branches/$published" .commit.sha
[[ "$published_tip" =~ ^[0-9a-f]{40}$ ]] || line CANNOT "commit=$sha" "the published branch's tip does not read" 2
word=""; checked="$HOME/.hive/controller/${lower/\//__}.checked/$sha-${published_tip:0:12}"
[ ! -f "$checked" ] || [ -L "$checked" ] || IFS= read -r word < "$checked"
# (a FAIL of the last six hours alone: the tick runs an older one again, so no revert rests on an old word)
[ -z "$(find "$checked" -maxdepth 0 -mmin +360 2>/dev/null)" ] || word=""
[ "${word%% *}" = fail ] \
  || line REFUSED "commit=$sha state=not-failed" "the tick's private check holds no FAIL of this commit against the published tip: nothing to revert" 2

# (a commit the person read and released, controller.sh release, stands as if its check had passed, as publish.sh takes it)
released="$HOME/.hive/controller/${lower/\//__}.released/$sha"
[ ! -e "$released" ] && [ ! -L "$released" ] \
  || line REFUSED "commit=$sha state=released" "the person read this commit and released it (controller.sh release): nothing to revert" 2

# A pull request already open for this revert: done. One a person closed unmerged stands closed, as publish.sh's: they read
# the commit, and release it; no other is opened.
ask pulls "repos/$project/pulls?state=all&base=$hive&head=${project%%/*}:revert/$sha&per_page=100" \
  '([.[] | select(.state == "open") | .number] | first // "-" | tostring) + " " + ([.[] | select(.state == "closed" and .merged_at == null) | .number] | first // "-" | tostring)'
[[ "$pulls" =~ ^(-|[1-9][0-9]{0,9})\ (-|[1-9][0-9]{0,9})$ ]] || line CANNOT "commit=$sha" "an answer about its pull requests of a shape this script does not read" 2
open="${pulls% *}" closed="${pulls#* }"
[ "$open" = - ] || line DONE "pr=$open commit=$sha" "its pull request is open: the person merges it" 0
[ "$closed" = - ] || line PERSON "pr=$closed commit=$sha state=closed" "a person closed its pull request: no other is opened for this commit" 10

[ -d "$bare" ] || plain init --quiet --bare > /dev/null 2>&1 || line CANNOT "commit=$sha" "its bare clone could not be made" 2
[ "$(plain rev-parse --is-bare-repository 2>/dev/null)" = true ] || line CANNOT "commit=$sha" "$bare is not a bare clone of this script's" 2
bounded 600 env GIT_CONFIG_NOSYSTEM=1 git -c core.hooksPath=/dev/null --git-dir="$bare" fetch --quiet --no-tags "https://github.com/$project" \
  "+refs/heads/$hive:refs/heads/hive" < /dev/null > /dev/null 2>&1 || line CANNOT "commit=$sha" "the hive's branch could not be fetched" 2
tip="$(plain rev-parse --verify --quiet 'refs/heads/hive^{commit}')" || line CANNOT "commit=$sha" "the hive's branch does not read" 2
# Reverted only while the hive's branch is that commit's tree (nothing accepted or written after it): its tree is then its
# first parent's, exactly, with no merge of anyone's text.
plain cat-file -e "$sha^{commit}" 2> /dev/null || line PERSON "commit=$sha state=absent" "the hive's branch does not hold this commit: a person looks" 10
[ "$(plain rev-parse "$tip^{tree}")" = "$(plain rev-parse "$sha^{tree}")" ] && plain merge-base --is-ancestor "$sha" "$tip" \
  || line PERSON "commit=$sha state=moved" "the hive's branch moved past this commit: a person reverts what must be" 10
parent_tree="$(plain rev-parse --verify --quiet "$sha^1^{tree}")" || line PERSON "commit=$sha state=root" "the commit has no parent to go back to" 10
# (its dates the commit's own: the same revert made again is the same commit, so that a call after a WAIT pushes the very
# branch it pushed before, never one that would not move it forward)
when="$(plain log -1 --no-show-signature --format='%ct +0000' "$sha" 2> /dev/null)"
[[ "$when" =~ ^[0-9]{1,11}\ \+0000$ ]] || line CANNOT "commit=$sha" "the commit's date does not read" 2
revert="$(printf 'Revert %s: the private check failed\n' "$short" | GIT_AUTHOR_DATE="$when" GIT_COMMITTER_DATE="$when" \
  plain -c user.name=hive-controller -c user.email=hive-controller@users.noreply.github.com \
  commit-tree "$parent_tree" -p "$tip" 2> /dev/null)" || line CANNOT "commit=$sha" "the revert's commit could not be made" 2
[[ "$revert" =~ ^[0-9a-f]{40}$ ]] || line CANNOT "commit=$sha" "the revert's commit could not be made" 2
# (pushed with gh's own account, the one that opens the pull request)
bounded 600 env GIT_CONFIG_NOSYSTEM=1 git -c core.hooksPath=/dev/null -c credential.helper= -c "credential.helper=!\"$gh\" auth git-credential" \
  --git-dir="$bare" push --quiet "https://github.com/$project" "$revert:refs/heads/revert/$sha" < /dev/null > /dev/null 2>&1 \
  || line CANNOT "commit=$sha" "git could not push the branch revert/$sha" 2
title="Revert $short: the private check failed"
# (no answer is a WAIT: the next call finds the pull request if GitHub opened it, else pushes the same commit again and opens it)
github number --method POST "repos/$project/pulls" -f "title=$title" -f "head=revert/$sha" -f "base=$hive" -f "body=$title" --jq .number \
  || unanswered "commit=$sha" "GitHub did not open the pull request (its branch revert/$sha is pushed)"
[[ "$number" =~ ^[1-9][0-9]{0,9}$ ]] || line CANNOT "commit=$sha" "GitHub's answer named no pull request" 2
line OPENED "pr=$number commit=$sha" "the revert's pull request: the person merges it, then cuts the task again" 0
