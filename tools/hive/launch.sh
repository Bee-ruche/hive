#!/usr/bin/env bash
# The project's launch, with one typed yes (docs/architect.md, "7. The first run"):
#
#   launch.sh <owner/name> --clone <path> [--published <branch>] [--branch <branch>] [--check <name>]
#   launch.sh --rehearse <owner/name> --clone <path> [the same options] [--plugin-runs-here]
#
# Without --published, the published branch is the one the clone's hive/project.json names ("published", read where the
# clone stands), or main; --check names the judge check where its job is not called judge.
#
# --rehearse: the rehearsal, which the architect's AI runs itself before it gives the person the launch's line: no yes,
# nothing written on GitHub, nothing pushed; it checks what the launch would meet after its yes (the branches, the project's
# file, the workflows and the judge check, the doctor, the sandbox's image, the judge on the tip and fake candidates) and
# ends with « REHEARSAL green » or « REHEARSAL not green: N to mend » (tools/hive/rehearse.sh says how).
#
# Run by the person, in their own terminal, with their own gh signed in (gh auth login --scopes workflow); its pushes go
# with that gh's own credential helper, whatever helper the machine's git has. The architect's AI prepares the project's
# three branches in the clone, the pin written
# and the project paused; it never runs this. This script reads what GitHub and the clone hold, prints the whole list of
# what it will do (each branch's commits and files, the workflows and the reusable workflows they call), asks one yes
# typed at the terminal (/dev/tty: no schedule and no plain shell of an AI has one, and a yes an AI relays is not the
# person's; a guard against a run by mistake, as settings.sh's), then, with that gh:
#   1. makes the repository on GitHub, public, if it is not there yet;
#   2. pushes the published branch first (GitHub makes the first branch it receives the default one), then the hive's
#      branch, then hive-state: each new, or moved forward; nothing is ever forced. They are pushed from a bundle of the
#      clone's three branches, made with no hook, filter or helper command of the clone's own;
#   3. sets the repository's settings: settings.sh, read in this same shell, so that this yes covers it, and it alone
#      (run by itself, settings.sh always asks its own); it stops rather than replace whole a ruleset that holds what this
#      list did not show;
#   4. waits for the judge check on the published branch's newest commit (30 minutes at most; at once, said why, where every
#      run of that commit has ended with no job of the check's name, or with no job at all): on a failure it stops,
#      and nothing below is done;
#   5. lifts the pause: a pull request of its own, from a branch it makes (hive-pr/unpause, under the guide's own prefix,
#      which settings.sh leaves out of « hive: other branches »: no push of it goes through the admin's bypass), that
#      changes the one line
#      "paused": true of hive/project.json to false and nothing else, read back before it is merged; merged plainly, at
#      its head, once its check is green; its branch deleted. A branch or a pull request it left on a stop is taken up
#      again where it reads as that change on the published branch's newest commit, or is that commit still, nothing
#      written on it yet, and refused otherwise;
#   6. brings the hive's branch to the published branch: moved forward where it is behind it, never forced; left as it is
#      where it holds the published branch already (ahead of it once the hive has accepted work); a stop where the two
#      have diverged, with the mend (a pull request of the AI's from hive-pr/sync);
#   7. sets the settings again: the published branch's rule now requires the judge check, which has run;
#   8. starts the first run (hive.yml, on the published branch) unless a run has written hive-state since it was
#      pushed, and waits for it (30 minutes at most);
# and reads everything back. Exit 0 when all reads back as wanted, 1 on a WRONG or a stop after the yes (what was done is
# said, and a second run does the rest: each step it finds done is passed over), 2 when it stopped before the yes:
# nothing was done.
# Out of it, the person's own: the logins (GitHub's, their AI's), the bee's line (docs/join.md, pasted in a session of
# its own), the controller's scheduler line (docs/controller.md).
# tools/hive/test_hive.py (TestTheLaunch) runs it with a stand-in for gh and a git that pushes to the stand-in's state.
{ builtin set +x +v +a +e +u +o pipefail; builtin unset BASH_ENV ENV CDPATH; } 2>/dev/null
builtin unset GH_HOST GH_REPO GH_ENTERPRISE_TOKEN GITHUB_ENTERPRISE_TOKEN GH_DEBUG DEBUG GH_PAGER GH_PATH GH_FORCE_TTY PAGER GIT_PAGER
builtin unset HTTPS_PROXY https_proxy HTTP_PROXY http_proxy ALL_PROXY all_proxy SSL_CERT_FILE SSL_CERT_DIR CURL_CA_BUNDLE
builtin unset GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE GIT_OBJECT_DIRECTORY GIT_ALTERNATE_OBJECT_DIRECTORIES GIT_CONFIG GIT_CONFIG_COUNT \
  GIT_CONFIG_PARAMETERS GIT_CONFIG_SYSTEM GIT_CONFIG_GLOBAL GIT_EXEC_PATH GIT_SSH GIT_SSH_COMMAND GIT_PROXY_COMMAND GIT_ASKPASS SSH_ASKPASS \
  GIT_TRACE GIT_TRACE_PACKET GIT_TRACE_SETUP GIT_TRACE_CURL GIT_CURL_VERBOSE GIT_NAMESPACE GIT_CEILING_DIRECTORIES GIT_TEMPLATE_DIR \
  GIT_SSL_NO_VERIFY GIT_SSL_CAINFO GIT_SSL_CAPATH GIT_SSL_CERT GIT_SSL_KEY GIT_EXTERNAL_DIFF GIT_DIFF_OPTS launch_yes
for imported in $(builtin compgen -A function); do builtin unset -f "$imported"; done
set -u
export LC_ALL=C GH_PROMPT_DISABLED=1 GH_NO_UPDATE_NOTIFIER=1 GIT_CONFIG_NOSYSTEM=1 GIT_TERMINAL_PROMPT=0
# (git reads objects as they are: no replacement ref, no graft, no object fetched as it is read)
export GIT_NO_REPLACE_OBJECTS=1 GIT_NO_LAZY_FETCH=1

wrongs=0 cannots=0
say() { echo "$1 $2"; [ "$1" != WRONG ] || wrongs=$((wrongs + 1)); [ "$1" != CANNOT ] || cannots=$((cannots + 1)); }
stop() {
  if [ -n "${rehearsing:-}" ]; then
    say WRONG "$1"
    echo "NOTE rehearsal: it stopped at this one: what comes after it was not read"
    echo "REHEARSAL not green: $wrongs to mend"
    exit 1
  fi
  echo "launch.sh: $1" >&2; exit 2
}
shown() { printf '%s' "$1" | LC_ALL=C tr -c ' -~' '?' | head -c 300; }  # (printable ASCII alone: no control, no reordering mark)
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
PAUSE="${HIVE_LAUNCH_PAUSE:-20}" WAIT="${HIVE_LAUNCH_WAIT:-1800}"  # (seconds between two readings of a check or a run; the longest wait)
[[ "$PAUSE" =~ ^[0-9]{1,4}$ && "$WAIT" =~ ^[0-9]{1,5}$ ]] || stop "HIVE_LAUNCH_PAUSE and HIVE_LAUNCH_WAIT: numbers of seconds"
rehearse="" plugin_here="" rehearsing=""
[ "${1:-}" != --rehearse ] || { rehearse=1; shift; }
project="${1:-}"
[ $# -ge 1 ] && shift || stop "launch.sh [--rehearse] <owner/name> --clone <path> [--published <branch>] [--branch <branch>] [--check <name>]"
[[ "$project" =~ ^[A-Za-z0-9]([A-Za-z0-9-]{0,37}[A-Za-z0-9])?/[A-Za-z0-9._-]{1,100}$ && ! "$project" =~ \.[Gg][Ii][Tt]$ && ! "$project" =~ /\.+$ ]] \
  || stop "the project as owner/name"
clone="" published="" published_given="" branch="hive" check="judge" check_given=""
while [ $# -gt 0 ]; do
  case "$1" in
    --rehearse) rehearse=1; shift ;;
    --plugin-runs-here) plugin_here=1; shift ;;
    --clone) [ $# -ge 2 ] || stop "--clone <path>"; clone="$2"; shift 2 ;;
    --published) [ $# -ge 2 ] || stop "--published <branch>"; published="$2" published_given=1; shift 2 ;;
    --branch) [ $# -ge 2 ] || stop "--branch <branch>"; branch="$2"; shift 2 ;;
    --check) [ $# -ge 2 ] || stop "--check <name>"; check="$2" check_given=1; shift 2 ;;
    *) stop "unknown argument: $1" ;;
  esac
done
[ -n "$clone" ] || stop "--clone <path>: the clone of the project your AI prepared"
[ -z "$plugin_here" ] || [ -n "$rehearse" ] || stop "--plugin-runs-here: for --rehearse alone"
UNPAUSE=hive-pr/unpause  # (under hive-pr/, the branches the guide and this script push for their own pull requests)
branch_name() {
  [[ "$1" =~ ^[A-Za-z0-9][A-Za-z0-9._/-]{0,99}$ && ! "$1" =~ \.\. && ! "$1" =~ // && ! "$1" =~ /$ && ! "$1" =~ \.lock$ && ! "$1" =~ /\. ]] \
    && [[ ! "$1" =~ ^hive-pr/ ]]
}
named='^[A-Za-z0-9][A-Za-z0-9 ._/()-]{0,99}$'
[[ "$check" =~ $named ]] || stop "--check: a check's name"

gh="$(command -v gh 2>/dev/null)" || gh=""
case "$gh" in /*) ;; *) [ -n "$rehearse" ] && gh="" || stop "no gh on this machine's PATH: install GitHub's gh, then gh auth login --scopes workflow" ;; esac
# (git runs gh by this path, in quotes, as its credential helper: below, "the pushes")
[ -n "$rehearse" ] || case "$gh" in *[\"\\\$\`]*) stop "gh's path holds a quote, a backslash, a dollar or a backquote: git could not call it as its credential helper" ;; esac
git="$(command -v git 2>/dev/null)" || git=""
case "$git" in /*) ;; *) stop "no git on this machine's PATH" ;; esac
scratch="$(mktemp -d)" || stop "no scratch folder"
trap 'rm -rf "$scratch"' EXIT
# (the one word taken of git's system settings, which nothing here reads otherwise: the library its pushes speak TLS with,
# where the person's own settings name none. Git for Windows names Windows's own there, which alone knows a company's or an
# antivirus's certificates, as gh does.)
tls="$(env -u GIT_CONFIG_NOSYSTEM "$git" config --system --get http.sslBackend 2>/dev/null)" || tls=""
case "$tls" in schannel|openssl) ;; *) tls="" ;; esac
[ -z "$("$git" -C "$scratch" config --get http.sslBackend 2>/dev/null)" ] || tls=""
api() { "$gh" api --hostname github.com "$@" 2>"$scratch/said"; }
gone() { grep -q "HTTP 404" "$scratch/said"; }  # (the last answer: not there, as against any other failure)
# git on the clone, reading it alone: no hook, no monitor of the work tree, no pager, no signature check, no command of
# its configuration's to list other stores' refs (the clone holding none of those stores, below).
gitc() {
  "$git" --no-pager -c core.hooksPath=/dev/null -c core.fsmonitor=false -c core.pager=cat -c log.showSignature=false \
    -c core.alternateRefsCommand= -c core.alternateRefsPrefixes= -c diff.external= -c core.sshCommand= -c core.gitProxy= \
    -c core.askPass= -c credential.helper= -c core.commitGraph=false -C "$clone" "$@"
}
here="$(cd "$(dirname "$0")" && pwd -P)" || stop "the hive's tools cannot be found"
# (the hive this script is: its tools/hive/address, beside it; the caller's pin is read on its calls, and on its main)
HIVE_REPOSITORY="$(hive_address "$here/address")" || stop "no address of the hive beside this script (tools/hive/address, one line owner/name): take the hive afresh"
settings_sh="$here/settings.sh"
[ -f "$settings_sh" ] || stop "settings.sh is not beside this script: take the hive afresh"
[ -z "$rehearse" ] || [ -f "$here/rehearse.sh" ] || stop "rehearse.sh is not beside this script: take the hive afresh"
# (In a rehearsal, from here on, a stop is a WRONG of the clone's, and ends it: what comes after it reads what it read.)
[ -z "$rehearse" ] || rehearsing=1

# ---- what the clone holds -------------------------------------------------------------------------------------------
[ -d "$clone" ] && [ ! -L "$clone" ] || stop "--clone: $clone is not a folder of its own"
clone="$(cd "$clone" && pwd -P)" || stop "--clone cannot be read"
[ "$(gitc rev-parse --is-inside-work-tree 2>/dev/null)" = true ] || stop "--clone: $clone is not a clone git reads"
stores="$(gitc rev-parse --git-path objects/info/alternates 2>/dev/null)" || stop "--clone: $clone is not a clone git reads"
case "$stores" in /*|[A-Za-z]:/*) ;; *) stores="$clone/$stores" ;; esac  # (C:/: as Git for Windows writes a whole path)
[ ! -e "$stores" ] || stop "the clone borrows objects from another store (objects/info/alternates): a clone of its own, made with git clone, is pushed"
# What would make the list show other objects than those pushed, or fetch some as they are read, is refused: a replacement
# ref, a graft, a shallow clone, a partial one.
[ -z "$(gitc for-each-ref --count 1 refs/replace/ 2>/dev/null)" ] || stop "the clone holds replacement refs (refs/replace/): what it shows would not be what it pushes; a clone made with git clone, with none, is pushed"
for kept in info/grafts shallow; do
  where="$(gitc rev-parse --git-path "$kept" 2>/dev/null)" || stop "--clone: $clone is not a clone git reads"
  case "$where" in /*|[A-Za-z]:/*) ;; *) where="$clone/$where" ;; esac
  [ ! -e "$where" ] || stop "the clone holds $kept: a whole clone made with git clone is pushed"
done
[ -z "$(gitc config --get extensions.partialClone 2>/dev/null)$(gitc config --get-regexp '^remote\..*\.(promisor|partialclonefilter)$' 2>/dev/null)" ] \
  || stop "the clone is a partial one (a promisor remote): a whole clone made with git clone is pushed"
# The published branch, where --published does not name it: the one hive/project.json names where the clone stands (each
# of the project's branches made from it names the same), else main: its first « "published": "<name>" », wherever it
# stands on its line (a file written on one line too). Shown in the list with where it was read, and read back on GitHub
# after the push.
published_from="given: --published"
if [ -z "$published_given" ]; then
  stands="$(gitc symbolic-ref --quiet --short HEAD 2>/dev/null)" || stands=""
  stands="${stands:-a detached HEAD} at $(gitc rev-parse --short=12 HEAD 2>/dev/null)"
  published="$(gitc cat-file blob HEAD:hive/project.json 2>/dev/null | grep -o '"published"[[:space:]]*:[[:space:]]*"[^"]*"' | head -n 1 \
    | sed 's/^.*"\([^"]*\)"$/\1/')"
  if branch_name "$published"; then
    published_from="read from hive/project.json on the clone's $(shown "$stands")"
  else
    published=main published_from="hive/project.json on the clone's $(shown "$stands") names none: main"
  fi
fi
branch_name "$published" && branch_name "$branch" || stop "--published, --branch: a branch's name, none under hive-pr/ (the guide's own, and this script's $UNPAUSE)"
[ "$published" != "$branch" ] && [ "$published" != hive-state ] && [ "$branch" != hive-state ] || stop "the published branch, the hive's branch and hive-state are three branches"
# The three branches by their role (P the published one, B the hive's, S hive-state): name_R, local_R (the clone's commit),
# remote_R (GitHub's, or empty), subject_R, push_R (new, forward, or empty: nothing to push). (No arrays: bash 3.2.)
name_P="$published" name_B="$branch" name_S=hive-state
of() { eval "printf '%s' \"\${$1_$2}\""; }
for role in P B S; do
  name="$(of name $role)"
  sha="$(gitc rev-parse --verify --quiet "refs/heads/$name^{commit}")" || {
    [ "$role" != P ] || [ -n "$published_given" ] || stop "the clone holds no branch $name, the published branch as hive/project.json names it where the clone stands (or main): your AI makes the three branches first; --published <branch> names the branch the project publishes"
    stop "the clone holds no branch $name: your AI makes the three branches first (the published one, $branch, hive-state)"; }
  [[ "$sha" =~ ^[0-9a-f]{40}$ ]] || stop "the clone's branch $name does not read"
  eval "local_$role=\$sha"
  words="$(shown "$(gitc log -1 --format=%s "$sha")")"
  eval "subject_$role=\$words"
done
gitc cat-file -e "$local_P:hive/project.json" 2>/dev/null || stop "$published holds no hive/project.json: your AI writes the project's files first"
caller="$(gitc cat-file blob "$local_P:.github/workflows/hive.yml" 2>/dev/null)" || stop "$published holds no .github/workflows/hive.yml: your AI writes the project's files first"
case "$caller" in *@0000000000000000000000000000000000000000*) stop "the caller on $published still names forty zeros: your AI writes the pin (the hive's commit) first" ;; esac
pin="$(printf '%s\n' "$caller" | grep -i -E "^[[:space:]-]*uses:[[:space:]]*['\"]?${HIVE_REPOSITORY//./\\.}/\.github/workflows/[A-Za-z0-9._-]+@" \
  | sed -E "s/.*@([^[:space:]'\"]*).*/\1/" | LC_ALL=C sort -u)"
[[ "$pin" =~ ^[0-9a-f]{40}$ ]] || stop "the caller on $published names the hive by other than one commit of forty hexadecimal digits (the hive is $HIVE_REPOSITORY, whose tools these are; a call of another hive's workflows names none of its commits): $(shown "$(printf '%s' "$pin" | tr '\n' ' ')")"
# The hive's branch made from the published one; or behind it, as in a clone whose published branch alone was pulled after a
# mend merged on GitHub (a launch run again): then it is pushed nowhere (read below, once GitHub's is known), and step 6
# brings GitHub's forward.
behind_P=""
if gitc merge-base --is-ancestor "$local_P" "$local_B"; then
  # (GitHub runs a branch's workflows at its push: the hive's branch holds the published branch's alone, shown below, and
  # hive-state none)
  gitc diff --quiet --no-ext-diff --no-textconv "$local_P" "$local_B" -- .github || stop "$branch changes .github/ from $published: the workflows pushed are the published branch's alone"
elif gitc merge-base --is-ancestor "$local_B" "$local_P"; then
  behind_P=1
else
  stop "$branch, in the clone, is not made from $published: your AI makes it from $published"
fi
[ -z "$(gitc ls-tree --name-only "$local_S" .github 2>/dev/null)" ] || stop "hive-state holds .github/: it holds the hive's state alone"
# The rehearsal goes on from here, and ends there (exit 0 green, 1 not): nothing below it is done.
if [ -n "$rehearse" ]; then
  . "$here/rehearse.sh"
  exit 1
fi

# ---- what GitHub holds ------------------------------------------------------------------------------------------------
said_pin="$(api --method GET "repos/$HIVE_REPOSITORY/compare/$pin...main" --jq .status)" || stop "the hive's commit the caller names ($pin) could not be read on GitHub: $(said_gh)"
case "$said_pin" in ahead|identical) ;; *) stop "the hive's commit the caller names ($pin) is not on the hive's main: your AI pins a commit of it" ;; esac
login="$(api --method GET user --jq .login)" || stop "gh is not signed in (gh auth login --scopes workflow, in your own terminal): $(said_gh)"
[[ "$login" =~ ^[A-Za-z0-9-]{1,39}$ ]] || stop "gh's account does not read"
exists=""
if line="$(api --method GET "repos/$project" --jq '[.full_name, .default_branch, (.permissions.admin|tostring), .visibility] | join(" ")')"; then
  read -r full default admin visibility <<<"$line"
  [ "$(printf '%s' "$full" | tr 'A-Z' 'a-z')" = "$(printf '%s' "$project" | tr 'A-Z' 'a-z')" ] || stop "GitHub answered about another repository: $(shown "$full")"
  [ "$admin" = true ] || stop "$login is no admin of $project: the repository's admin runs this"
  [ "$visibility" = public ] || stop "$project is $(shown "$visibility"): the hive's run reads it with no account, so it is public. This command never changes a repository's visibility: make it public yourself, in your own terminal (gh api --method PATCH repos/$project -f visibility=public --jq .visibility, which prints public; it works with every version of gh, where gh repo edit --visibility asks a flag that older versions lack), then run this again"
  exists=1
else
  gone || stop "GitHub did not answer about $project: $(said_gh)"
fi
# Each branch: new, there already (or GitHub's further on, from the clone's), or moved forward; never forced.
for role in P B S; do
  name="$(of name $role)" mine="$(of local $role)" there=""
  if [ -n "$exists" ]; then
    if there="$(api --method GET "repos/$project/branches/$name" --jq .commit.sha)"; then :
    elif gone; then there=""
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
[ -z "$behind_P" ] || [ -z "$push_B" ] || stop "$branch, in the clone, is behind $published, and GitHub's $branch is not the clone's: it would be pushed so. Your AI brings it forward to $published in the clone"
# What the settings pushed must say, read before the yes: read back on GitHub after the push alone (below), each would stop
# this launch with the repository made and public, and its mend would take a pull request. (No program here reads JSON:
# the texts a key is given anywhere in the file, as above.)
paused_lines() { grep -c '^[[:space:]]*"paused":[[:space:]]*true[[:space:]]*,\{0,1\}[[:space:]]*$'; }
if [ -n "$push_P" ]; then
  gitc cat-file blob "$local_P:hive/project.json" > "$scratch/project" 2>/dev/null || stop "$published's hive/project.json could not be read"
  given() {  # given KEY: the texts, one a line (a slash may be written \/ in JSON)
    tr '\r\n' '  ' < "$scratch/project" | grep -o "\"$1\"[[:space:]]*:[[:space:]]*\"[^\"]*\"" | sed -e 's/^.*"\([^"]*\)"$/\1/' -e 's#\\/#/#g'
  }
  says="$(given repo)"
  printf '%s\n' "$says" | tr 'A-Z' 'a-z' | grep -Fqx -- "$(printf '%s' "$project" | tr 'A-Z' 'a-z')" \
    || stop "hive/project.json on $published names the repository « $(shown "$says") », not $project: your AI writes \"repo\" so, before anything is public"
  says="$(given published)"
  printf '%s\n' "$says" | grep -Fqx -- "$published" \
    || stop "hive/project.json on $published names the published branch « $(shown "$says") », not $published: your AI writes \"published\" so, before anything is public"
  says="$(given branch)"
  printf '%s\n' "${says:-main}" | grep -Fqx -- "$branch" \
    || stop "hive/project.json on $published names the hive's branch « $(shown "${says:-main}") », not $branch: your AI writes \"branch\" so, before anything is public, or --branch names it"
  ! tr '\r\n' '  ' < "$scratch/project" | grep -q '"paused"[[:space:]]*:[[:space:]]*true' || [ "$(paused_lines < "$scratch/project")" = 1 ] \
    || stop "hive/project.json on $published does not hold one line \"paused\": true alone, the line this launch changes to false: your AI writes it on a line of its own, before anything is public"
fi

# ---- the whole list, and the person's yes ---------------------------------------------------------------------------------
# What a branch pushed brings, as the list shows it: its commits, its files, and for the published branch its workflows
# and every reusable workflow or action they name (what GitHub will run, from the first push on).
brings() {  # brings ROLE
  local mine there commits files
  mine="$(of local "$1")" there="$(of remote "$1")"
  if [ -n "$there" ]; then
    commits="$(gitc rev-list --count "$there..$mine")" files="$(gitc diff --no-ext-diff --no-textconv --name-only "$there" "$mine" | wc -l | tr -d ' ')"
    echo "       $commits commit(s), $files file(s) changed"
  else
    commits="$(gitc rev-list --count "$mine")" files="$(gitc ls-tree -r --name-only "$mine" | wc -l | tr -d ' ')"
    echo "       $commits commit(s), $files file(s)"
  fi
}
{  # (the list, kept to be shown at the terminal too: in this shell, so that a stop in it stops here)
echo "On $project, with the gh of this terminal (signed in as $login), from the clone $(shown "$clone"):"
echo "  (the published branch: $published, $published_from)"
echo "  (rehearsed first? your AI runs this same line with --rehearse, which writes nothing, and gives it to you once it ends « REHEARSAL green »)"
step=0
item() { step=$((step + 1)); echo "  $step. $1"; }
[ -n "$exists" ] || item "make the repository $project on GitHub, public"
for role in P B S; do
  name="$(of name $role)" mine="$(of local $role)" words="$(of subject $role)"
  case "$(of push $role)" in
    new) item "push $name, new, at ${mine:0:12} (« $words »)"; brings $role ;;
    forward) item "push $name forward, from $(of remote $role | head -c 12) to ${mine:0:12} (« $words »)"; brings $role ;;
    *) echo "     ($name is on GitHub already)"; continue ;;
  esac
  if [ "$role" = P ]; then
    # Every workflow GitHub will run, shown whole (its lines, printable ASCII alone): names of another shape refused.
    gitc ls-tree -z --name-only "$mine" .github/workflows/ > "$scratch/flows" || stop "the published branch's workflows could not be listed"
    while IFS= read -r -d '' flow; do
      [[ "$flow" =~ ^\.github/workflows/[A-Za-z0-9._-]{1,100}\.ya?ml$ ]] || stop "a workflow's name of another shape on $published: $(shown "$flow")"
      gitc cat-file blob "$mine:$flow" > "$scratch/flow" 2>/dev/null || stop "the workflow $flow could not be read"
      echo "       $flow, whole ($(wc -l < "$scratch/flow" | tr -d ' ') lines):"
      LC_ALL=C tr -c ' -~\n' '?' < "$scratch/flow" | sed 's/^/         | /'
    done < "$scratch/flows"
  fi
done
item "set the repository's settings (settings.sh), as follows:"
if [ -n "$exists" ] && [ -z "$push_P$push_B$push_S" ]; then
  plan="$(bash "$settings_sh" "$project" --published "$published" ${check_given:+--check "$check"} --plan 2>&1 < /dev/null)" \
    || stop "settings.sh could not read the settings: $(shown "$plan")"
  printf '%s\n' "$plan" | sed -n '2,$p' | sed 's/^/   /'
else
  echo "     - the default branch: $published"
  echo "     - rulesets made, or set again as they are (a ruleset of these names that holds anything else stops it: run"
  echo "       settings.sh alone to see what it would replace):"
  echo "       « hive: other branches » (every branch but $published, $branch, hive-state, publish/*, cutter/*, revert/*,"
  echo "       hive-own/**/* and hive-pr/**: creation, update and deletion restricted; bypass: Repository admin), « hive: the hive's branches »"
  echo "       ($branch and hive-state: no force-push, no deletion), « hive: tags » (creation, update and deletion"
  echo "       restricted; bypass: Repository admin), « hive: the published branch » ($published: by pull request, no deletion,"
  echo "       no force-push, no bypass)"
  echo "     - a fork pull request's workflows wait for someone's approval, for every outside contributor (all_external_contributors)"
  echo "     - the other Actions settings read, not changed"
fi
item "wait for the judge check \"$check\" on $published's newest commit ($((WAIT / 60)) minutes at most): on a failure, stop here"
item "lift the pause, if hive/project.json on $published says \"paused\": true: a pull request from a branch $UNPAUSE that changes that one line to false, read back, merged plainly once its check is green, its branch deleted"
item "bring $branch to $published (moved forward where it is behind it, never forced; left as it is where it holds $published already)"
item "set the settings again: $published's rule then requires the check \"$check\""
item "start the first run (hive.yml on $published), unless a run has written hive-state since this push, and wait for it ($((WAIT / 60)) minutes at most)"
echo "Then everything is read back. Nothing is ever forced or deleted but the branch $UNPAUSE it makes."
} > "$scratch/list"
cat "$scratch/list"
[ -t 0 ] && { exec 3<> /dev/tty; } 2> /dev/null || stop "it asks the person's own yes, typed at their terminal, and there is none here: the person runs this command in their own terminal (a yes an AI relays is not one)"
[ -t 1 ] || cat "$scratch/list" >&3  # (the person sees what they answer, even where this command's output goes elsewhere)
printf 'Type yes to do all of it: ' >&3
answer=""
IFS= read -r -t 600 answer <&3 || answer=""
answer="${answer%$'\r'}"
[ "$answer" = yes ] || stop "not confirmed: nothing done"

done_steps=""
did() { done_steps="${done_steps:+$done_steps; }$1"; }
halt() { say WRONG "$1: done before it: ${done_steps:-nothing}; run this again to finish (what is done is passed over)"; readback; exit 1; }
readback() {
  local now p b
  now="$(api --method GET "repos/$project" --jq .default_branch)" || now="(not read)"
  [ "$now" = "$published" ] && say OK "default branch: $published" || say WRONG "default branch: $(shown "$now"), not $published"
  now="$(api --method GET "repos/$project/contents/hive/project.json?ref=$published" --jq '.content | gsub("\n"; "") | @base64d | fromjson | (.paused // false) | tostring')" || now="(not read)"
  [ "$now" = false ] && say OK "the pause is lifted on $published" || say WRONG "hive/project.json on $published: paused $(shown "$now")"
  p="$(api --method GET "repos/$project/branches/$published" --jq .commit.sha)" || p=""
  b="$(api --method GET "repos/$project/branches/$branch" --jq .commit.sha)" || b=""
  if [ -n "$p" ] && [ "$p" = "$b" ]; then say OK "$branch is at $published's commit ${p:0:12}"
  else say NOTE "$branch ($(shown "${b:0:12}")) and $published ($(shown "${p:0:12}")) differ: $branch holds what $published holds once a merge brings it"; fi
}
now_s() { date +%s; }
# check_state SHA: the judge check's state on that commit, from GitHub Actions' own runs: success, failure, pending or none
check_state() {
  local said
  said="$(api --method GET "repos/$project/commits/$1/check-runs?check_name=$(printf '%s' "$check" | sed 's/ /%20/g; s/(/%28/g; s/)/%29/g')&per_page=100" \
    --jq '[.check_runs[] | select(.app.slug == "github-actions")] | if length == 0 then "none" elif any(.status != "completed") then "pending" elif all(.conclusion == "success") then "success" else "failure" end')" || said="unread"
  printf '%s' "$said"
}
# never_coming SHA: where the check has not appeared on that commit, why it will not, as GitHub Actions' own runs tell it:
# words only when every run of a push or a pull request at that commit has ended and none ran a job of the check's name
# (a run that ended with no job at all: GitHub could not start its workflow, most often a file it cannot read); nothing
# while such a run is queued or going, when there is none, or when an answer does not read (the wait goes on, as before)
never_coming() {
  local runs id status conclusion path jobs job names="" bad="" ended="" words=""
  runs="$(api --method GET "repos/$project/actions/runs?head_sha=$1&per_page=100" \
    --jq '.workflow_runs[] | select(((.head_repository.full_name // "") | ascii_downcase) == ((.repository.full_name // "'"$(printf '%s' "$project" | tr '[:upper:]' '[:lower:]')"'") | ascii_downcase) and (.event == "push" or .event == "pull_request")) | [.id, .status, (.conclusion // "none"), (.path // "?")] | map(tostring) | join(" ")')" \
    || return 0
  [ -n "$runs" ] || return 0
  while read -r id status conclusion path; do
    [[ "$id" =~ ^[0-9]{1,20}$ ]] && [ "$status" = completed ] || return 0
    jobs="$(api --method GET "repos/$project/actions/runs/$id/jobs?per_page=100" --jq '.jobs[].name' < /dev/null)" || return 0
    if [ -z "$jobs" ]; then
      case "$conclusion" in
        failure|startup_failure) bad="${bad:+$bad, }$(shown "$path") (https://github.com/$project/actions/runs/$id)" ;;
        action_required) return 0 ;;   # (a run waiting for someone's approval may still run the check: the wait goes on)
        success) ;;
        *) ended="${ended:+$ended, }$(shown "$path") ended $(shown "$conclusion") with no job (https://github.com/$project/actions/runs/$id)" ;;
      esac
      continue
    fi
    while IFS= read -r job; do
      [ "$job" != "$check" ] || return 0   # (it ran: the check's own state says the rest)
      names="${names:+$names, }\"$(shown "$job")\""
    done <<< "$jobs"
  done <<< "$runs"
  [ -z "$bad" ] || words="GitHub could not start the workflow $bad: no job of it ran, most often a file it cannot read (its page says « workflow file issue »: YAML that does not parse, or a key it does not know); your AI mends that file"
  [ -z "$ended" ] || words="${words:+$words; }$ended"
  if [ -n "$names" ]; then
    words="${words:+$words; }the jobs that ran on it are named $names, none \"$check\": the judge check's job is named $check (its key under jobs: in .github/workflows/judge-check.yml), or this command is given --check <its name>"
  elif [ -z "$words" ]; then
    words="no job named \"$check\" ran on it"
  fi
  printf '%s' "$words"
}
# wait_check SHA WHAT: waits for the check on that commit, WAIT seconds at most by the clock; 0 on success, 1 otherwise
# (said). A check that will not come (never_coming, read so twice in a row) stops the wait at once, with its reason.
wait_check() {
  local deadline state why seen="" runs
  deadline=$(( $(now_s) + WAIT ))
  while :; do
    state="$(check_state "$1")"
    why=""
    case "$state" in
      success) say OK "the check \"$check\" is green on $2 (${1:0:12})"; return 0 ;;
      failure) say WRONG "the check \"$check\" failed on $2 (${1:0:12}): its log is on https://github.com/$project/commit/$1/checks; your AI reads it and mends what is its to mend; where it failed for a machine's or the network's reason, « Re-run failed jobs » on its page is the mend, then this command again"; return 1 ;;
      none) why="$(never_coming "$1")" ;;
    esac
    if [ -n "$why" ] && [ "$why" = "$seen" ]; then
      say WRONG "the check \"$check\" will not come on $2 (${1:0:12}): $why"; return 1
    fi
    seen="$why"
    if [ "$(now_s)" -ge "$deadline" ]; then
      runs=""
      if [ "$state" = none ] && [ "$(api --method GET "repos/$project/actions/runs?head_sha=$1&per_page=1" --jq .total_count)" = 0 ]; then
        runs=" (no workflow ran at that commit: the judge check's workflow runs on each push to $published and each pull request, as its on: says; a push made while GitHub Actions was off never starts it: turned on, it takes a new commit there)"
      fi
      say WRONG "the check \"$check\" on $2 (${1:0:12}) is $state after $((WAIT / 60)) minutes$runs: https://github.com/$project/commit/$1/checks"; return 1
    fi
    sleep "$PAUSE"
  done
}
# settings: settings.sh read in a shell of its own, as this script's: the yes typed above covers it (run alone, it asks its
# own), and it stops before setting anything should a ruleset of its names hold what this list did not show.
settings() (
  set -- "$project" --published "$published" ${check_given:+--check "$check"}
  launch_yes=given
  . "$settings_sh"
)
# settings_mend CODE: the halt's words after settings.sh ended otherwise than with 0, with the mend for that code
settings_mend() {
  local alone="bash \"$settings_sh\" $project --published $published${check_given:+ --check \"$check\"}"
  case "$1" in
    1) printf '%s' "settings.sh ended with 1, a WRONG after its setting: each WRONG line of its above names its mend (a command of gh's, typed by you, or a ruleset to leave a branch out of); once mended, run this again, or settings.sh alone to read it back: $alone" ;;
    2) printf '%s' "settings.sh stopped before setting anything (its line above says why): where a ruleset holds what this list did not show, run settings.sh alone in your own terminal, read what it would replace and answer it: $alone" ;;
    *) printf '%s' "settings.sh ended with $1 (its lines above say what): run it alone in your own terminal to read it: $alone" ;;
  esac
}
# unpause_reads SHA: whether the commit SHA is the published branch's $head and one commit more, which changes
# hive/project.json alone, and in it "paused" alone, to false (read on GitHub): 0 where it is, 1 where it is not, 2 where
# GitHub did not answer
unpause_reads() {
  local files same before
  files="$(api --method GET "repos/$project/compare/$head...$1" --jq '[(.ahead_by|tostring), (.behind_by|tostring), ([.files[].filename] | join(","))] | join(" ")')" || return 2
  [ "$files" = "1 0 hive/project.json" ] || return 1
  same="$(api --method GET "repos/$project/contents/hive/project.json?ref=$1" --jq '.content | gsub("\n"; "") | @base64d | fromjson | [(.paused | tostring), (del(.paused) | tojson)] | join(" ")')" || return 2
  before="$(api --method GET "repos/$project/contents/hive/project.json?ref=$head" --jq '.content | gsub("\n"; "") | @base64d | fromjson | del(.paused) | tojson')" || return 2
  [ "$same" = "false $before" ]
}
# by_pull_request: the rulesets GitHub applies to the published branch that take its changes by pull request alone, as
# « name » (id), joined; nothing when none, or when GitHub's answer does not read
by_pull_request() {
  local ids listed number found="" named n rest
  ids="$(api --method GET "repos/$project/rules/branches/$published?per_page=100" --jq '[.[] | select(.type == "pull_request") | .ruleset_id | tostring] | unique | join(" ")')" || return 0
  listed="$(api --method GET "repos/$project/rulesets?includes_parents=false&per_page=100" --jq '.[] | "\(.id) \(.name)"')" || listed=""
  for number in $ids; do
    [[ "$number" =~ ^[0-9]{1,12}$ ]] || continue
    named=""
    while IFS=' ' read -r n rest; do [ "$n" = "$number" ] && { named="$rest"; break; }; done <<<"$listed"
    found="${found:+$found, }« $(shown "${named:-unnamed}") » ($number)"
  done
  printf '%s' "$found"
}

# ---- 1. the repository --------------------------------------------------------------------------------------------------
if [ -z "$exists" ]; then
  owner="${project%%/*}" name="${project#*/}"
  if [ "$(printf '%s' "$owner" | tr 'A-Z' 'a-z')" = "$(printf '%s' "$login" | tr 'A-Z' 'a-z')" ]; then where=user/repos; else where="orgs/$owner/repos"; fi
  api --method POST "$where" -f "name=$name" -F private=false -F has_wiki=false --jq .full_name > /dev/null || halt "GitHub refused to make $project: $(said_gh)"
  did "the repository made"
fi

# ---- 2. the pushes, from a bundle of the clone's three branches -----------------------------------------------------------
if [ -n "$push_P$push_B$push_S" ]; then
  gitc bundle create --quiet "$scratch/branches.bundle" "refs/heads/$published" "refs/heads/$branch" refs/heads/hive-state 2>"$scratch/said" \
    || halt "the clone's branches could not be bundled: $(said_gh)"
  heads="$("$git" bundle list-heads "$scratch/branches.bundle" 2>/dev/null | LC_ALL=C sort)"
  [ "$heads" = "$(printf '%s refs/heads/%s\n' "$local_P" "$published" "$local_B" "$branch" "$local_S" hive-state | LC_ALL=C sort)" ] \
    || halt "the clone's branches moved since the list was shown: run this again"
  "$git" init --quiet --bare "$scratch/out.git" || halt "no room for a copy of the branches"
  "$git" -C "$scratch/out.git" fetch --quiet --no-tags "$scratch/branches.bundle" \
    "refs/heads/$published:refs/heads/$published" "refs/heads/$branch:refs/heads/$branch" refs/heads/hive-state:refs/heads/hive-state 2>"$scratch/said" \
    || halt "the clone's branches could not be copied: $(said_gh)"
  # (Pushed with gh's own credential, the account of every other step: this machine's git may keep another helper, in its
  # system settings, which this script does not read (Git for Windows: credential.helper=manager), or another account's.)
  for role in P B S; do  # (the published branch first: GitHub makes the first branch it receives the default one)
    [ -n "$(of push $role)" ] || continue
    name="$(of name $role)"
    if ! "$git" -c credential.helper= -c "credential.helper=!\"$gh\" auth git-credential" ${tls:+-c "http.sslBackend=$tls"} -C "$scratch/out.git" push --quiet "https://github.com/$project.git" "refs/heads/$name:refs/heads/$name" 2>"$scratch/said"; then
      refused="$(said_gh)" rules=""
      [ "$role" != P ] || [ -z "$(of remote P)" ] || rules="$(by_pull_request)"
      [ -z "$rules" ] || halt "the push of $name was refused (GitHub's words: $refused): the ruleset $rules takes every change of $name by pull request alone (an earlier launch set it). Your AI makes its mend on a branch hive-pr/<one word> from GitHub's $name, never on the clone's, and opens its pull request; you merge it; then run this same line again"
      halt "the push of $name was refused (GitHub's words: $refused; a token without the workflow scope is refused any change of .github/workflows: gh auth refresh -h github.com -s workflow)"
    fi
    did "$name pushed"
  done
fi
# What GitHub holds now names this project, this published branch and this hive's branch.
line="$(api --method GET "repos/$project/contents/hive/project.json?ref=$published" --jq '.content | gsub("\n"; "") | @base64d | fromjson | [(.repo // ""), (.published // ""), (.branch // "main"), ((.paused // false) | tostring)] | join(" ")')" \
  || halt "hive/project.json on $published could not be read on GitHub: $(said_gh)"
read -r said_repo said_published said_branch paused <<<"$line"
[ "$(printf '%s' "$said_repo" | tr 'A-Z' 'a-z')" = "$(printf '%s' "$project" | tr 'A-Z' 'a-z')" ] && [ "$said_published" = "$published" ] && [ "$said_branch" = "$branch" ] \
  || halt "hive/project.json names $(shown "$said_repo"), published $(shown "$said_published"), branch $(shown "$said_branch"): not $project, $published, $branch"
state_pushed="$(api --method GET "repos/$project/branches/hive-state" --jq .commit.sha)" || halt "hive-state could not be read: $(said_gh)"

# ---- 3. the settings ------------------------------------------------------------------------------------------------------
settings; code=$?
[ "$code" -eq 0 ] || halt "$(settings_mend "$code")"
did "the settings set"

# ---- 4. the judge check on the published branch -----------------------------------------------------------------------
head="$(api --method GET "repos/$project/branches/$published" --jq .commit.sha)" || halt "$published could not be read: $(said_gh)"
wait_check "$head" "$published" || halt "the judge check is not green on $published (its mend goes into $published alone: no pull request into $branch, which this command brings forward itself)"

# ---- 5. the pause lifted, by a pull request of this script's own ----------------------------------------------------------
if [ "$paused" = true ]; then
  if pr_head="$(api --method GET "repos/$project/branches/$UNPAUSE" --jq .commit.sha)"; then made=1
  else
    gone || halt "the branch $UNPAUSE could not be read: $(said_gh)"
    pr_head="$head" made=""
  fi
  # (Left by an earlier run that stopped: taken up again where it reads as that one change, on this commit; one still at this
  # commit was stopped before its change was written: it is written now.)
  if [ "$pr_head" != "$head" ]; then
    unpause_reads "$pr_head"; code=$?
    [ "$code" -ne 2 ] || halt "the branch $UNPAUSE could not be compared with $published ($(said_gh)): run this again; where it says so each time, delete that branch (gh api -X DELETE repos/$project/git/refs/heads/$UNPAUSE)"
    [ "$code" -eq 0 ] || halt "a branch $UNPAUSE is on GitHub that reads otherwise than this script's one change of \"paused\" on $published's newest commit: delete it (gh api -X DELETE repos/$project/git/refs/heads/$UNPAUSE), then run this again"
  else
    text="$(api --method GET "repos/$project/contents/hive/project.json?ref=$head" --jq '.content | gsub("\n"; "") | @base64d')" || halt "hive/project.json could not be read: $(said_gh)"
    blob="$(api --method GET "repos/$project/contents/hive/project.json?ref=$head" --jq .sha)" || halt "hive/project.json could not be read: $(said_gh)"
    count="$(printf '%s\n' "$text" | paused_lines)"
    [ "$count" = 1 ] || halt "hive/project.json does not hold one line \"paused\": true alone: lift the pause by a pull request of your AI's, then run this again"
    printf '%s\n' "$text" | sed 's/^\([[:space:]]*"paused":[[:space:]]*\)true\([[:space:]]*,\{0,1\}[[:space:]]*\)$/\1false\2/' > "$scratch/unpaused"
    [ -n "$made" ] || api --method POST "repos/$project/git/refs" -f "ref=refs/heads/$UNPAUSE" -f "sha=$head" --jq .ref > /dev/null \
      || halt "the branch $UNPAUSE could not be made: $(said_gh)"
    api --method PUT "repos/$project/contents/hive/project.json" -f "message=Lift the pause (launch.sh)" -f "branch=$UNPAUSE" -f "sha=$blob" \
      -f "content=$(base64 < "$scratch/unpaused" | tr -d '\n')" --jq .commit.sha > "$scratch/commit" || halt "the pause's change could not be written: $(said_gh)"
    pr_head="$(tr -d '\n' < "$scratch/commit")"
    [[ "$pr_head" =~ ^[0-9a-f]{40}$ ]] || halt "GitHub's answer about the pause's change does not read"
    # Read back: the branch is the published branch's commit and one more, which changes hive/project.json alone, and only
    # its "paused", to false.
    unpause_reads "$pr_head"; code=$?
    [ "$code" -ne 2 ] || halt "the pause's branch could not be read back: $(said_gh)"
    [ "$code" -eq 0 ] || halt "the pause's branch reads otherwise than one change of hive/project.json, \"paused\" alone, to false"
  fi
  number="$(api --method GET "repos/$project/pulls?state=open&base=$published&head=${project%%/*}:$UNPAUSE&per_page=10" --jq '[.[] | select(.head.sha == "'"$pr_head"'") | .number] | first // empty')" \
    || halt "the open pull requests could not be read: $(said_gh)"
  if [ -z "$number" ]; then
    number="$(api --method POST "repos/$project/pulls" -f "title=Lift the pause" -f "head=$UNPAUSE" -f "base=$published" \
      -f "body=Made by tools/hive/launch.sh after its one typed yes: \"paused\" set to false in hive/project.json, nothing else." --jq .number)" \
      || halt "the pause's pull request could not be opened: $(said_gh)"
  fi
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

# ---- 6. the hive's branch brought to the published branch: moved forward where it is behind it (GitHub's comparison, the
# hive's branch as its base: the published branch « ahead »), left as it is where it holds the published branch already
# (« identical », or « behind »: the hive's accepted work on it, as once a run has accepted any), a stop where the two
# have diverged --------------------------------------------------------------------------------------------------------------
at="$(api --method GET "repos/$project/branches/$branch" --jq .commit.sha)" || halt "$branch could not be read: $(said_gh)"
[[ "$at" =~ ^[0-9a-f]{40}$ ]] || halt "GitHub's answer about $branch does not read"
if [ "$at" != "$head" ]; then
  where="$(api --method GET "repos/$project/compare/$at...$head" --jq .status)" || where=""
  case "$where" in
    ahead)
      api --method PATCH "repos/$project/git/refs/heads/$branch" -f "sha=$head" -F force=false --jq .object.sha > /dev/null \
        || halt "$branch could not be moved forward to $published (GitHub's words: $(said_gh)): run this again"
      did "$branch brought to $published" ;;
    identical|behind) say OK "$branch (${at:0:12}) holds $published's commit ${head:0:12} already: left as it is" ;;
    diverged) halt "$branch and $published have diverged ($branch holds commits $published lacks, and $published commits $branch lacks): your AI merges $published into it by a pull request from a branch hive-pr/sync made at $published's tip, never from $published itself" ;;
    *) halt "$branch and $published could not be compared on GitHub (${where:+its answer: $(shown "$where"); }$(said_gh))" ;;
  esac
fi

# ---- 7. the settings again, now that the check has run ------------------------------------------------------------------
settings; code=$?
[ "$code" -eq 0 ] || halt "$(settings_mend "$code")"
did "the check required on $published"

# ---- 8. the first run: none when a run at this very commit ended well and has written hive-state since its push (its feed
# there, its commit moved on): a run at an older commit of the published branch exercised neither the pause lifted, nor the
# workflows, nor the pin of this one (lot K's read). The runs read, or no shortcut: a question that failed never skips it.
runs_here="$(api --method GET "repos/$project/actions/workflows/hive.yml/runs?event=workflow_dispatch&per_page=50" \
  --jq '[.workflow_runs[] | select(.head_sha == "'"$head"'" and .status == "completed")] | [([.[] | select(.conclusion != "success")] | length), ([.[] | select(.conclusion == "success")] | length)] | map(tostring) | join(" ")')" || runs_here=""
failed_here=1 succeeded_here=0
[[ "$runs_here" =~ ^([0-9]{1,3})\ ([0-9]{1,3})$ ]] && failed_here="${BASH_REMATCH[1]}" succeeded_here="${BASH_REMATCH[2]}"
if [ -z "$push_S" ] && [ "$failed_here" = 0 ] && [ "$succeeded_here" != 0 ]; then
  if api --method GET "repos/$project/contents/feed.json?ref=hive-state" --jq .sha > /dev/null; then ran_before=1
  elif gone; then ran_before=""
  else halt "hive-state's feed could not be read: $(said_gh)"; fi
  if [ -n "$ran_before" ] && [ "$state_pushed" != "$local_S" ]; then
    say OK "a run has written hive-state already: no first run started"
    readback
    [ "$wrongs" -eq 0 ] || exit 1
    echo "Done: the project runs."
    exit 0
  fi
fi
runs_known() { api --method GET "repos/$project/actions/workflows/hive.yml/runs?event=workflow_dispatch&per_page=50" --jq '[.workflow_runs[].id | tostring] | join(" ")'; }
before="$(runs_known)" || halt "the project's runs could not be read: $(said_gh)"
# (a first run an earlier launch started at this commit, still going or ended well, is waited for, never started twice; one
# that failed there, or one of another commit, is no first run of this launch's: another is started)
live="$(api --method GET "repos/$project/actions/workflows/hive.yml/runs?event=workflow_dispatch&per_page=50" \
  --jq '[.workflow_runs[] | select(.head_sha == "'"$head"'" and (.status != "completed" or .conclusion == "success")) | .id | tostring] | first // empty')" \
  || halt "the project's runs could not be read: $(said_gh)"
if [[ "$live" =~ ^[0-9]{1,15}$ ]]; then
  say NOTE "a run started by hand at this commit is there already ($live): waited for, no other started"
  before="$(printf '%s\n' $before | grep -vx "$live" | tr '\n' ' ')"  # (the one waited for left out of those known)
else
  tries=0
  until api --method POST "repos/$project/actions/workflows/hive.yml/dispatches" -f "ref=$published" > /dev/null; do
    tries=$((tries + 1))
    [ "$tries" -lt 5 ] || halt "the first run could not be started: $(said_gh)"
    sleep "$PAUSE"  # (a workflow pushed a moment ago: GitHub may not know it yet)
  done
  did "the first run started"
fi
# (the run's own work is its hive job's, run.yml's plan, record, judge and apply; its last job, next.yml's next, waits up
# to next_minutes after the run's first job began, then asks for the following run (and its job again takes that wait up only
# if next did not come to its end): once next has begun, the hive job has
# ended, and the first run is judged by it alone. GitHub names a called job « <the caller's job> / <its own key> », and
# these keys are the hive's own, whatever the project calls its jobs; any other job (a signal's) is not read here.
# GitHub may also take a while to give the run's first job a runner, or hold the run behind another of the project's:
# a run with no job yet has not started.)
first_run_jobs() {  # <run id>: none (no job yet), going, well, or the first job of the hive's part that did not end well
  api --method GET "repos/$project/actions/runs/$1/jobs?per_page=100" --jq '[.jobs[] | select(.name | test(" / (plan|record|judge|apply)$"))] as $hive
    | [.jobs[] | select(.name | endswith(" / next"))] as $next
    | if (.jobs | length) == 0 then "none"
      elif ($next | length) == 0 or ($hive | length) == 0 or any($hive[]; .status != "completed") then "going"
      elif all($hive[]; .conclusion == "success" or .conclusion == "skipped") and any($hive[]; .conclusion == "success") then "well"
      else [$hive[] | select(.conclusion != "success" and .conclusion != "skipped") | "\(.name) ended \(.conclusion // "none")"] | first // "going" end'
}
deadline=$(( $(now_s) + WAIT )) jobs_said=""
while :; do
  run="$(api --method GET "repos/$project/actions/workflows/hive.yml/runs?event=workflow_dispatch&per_page=50" \
    --jq '[.workflow_runs[] | select((.id | tostring) as $id | " '"$before"' " | contains(" " + $id + " ") | not)] | last // empty | [(.id|tostring), .status, (.conclusion // "none")] | join(" ")')" || run=""
  id="" status="" conclusion=""
  read -r id status conclusion <<<"$run"
  if [[ "$id" =~ ^[0-9]{1,15}$ ]] && [ "$status" = completed ]; then
    if [ "$conclusion" = success ]; then say OK "the first run ended well: https://github.com/$project/actions/runs/$id"
    else say WRONG "the first run ended $(shown "$conclusion"): https://github.com/$project/actions/runs/$id; your AI reads its log with you"; fi
    break
  fi
  if [[ "$id" =~ ^[0-9]{1,15}$ ]]; then
    jobs_said="$(first_run_jobs "$id")" || jobs_said=""
    case "$jobs_said" in
      well) say OK "the first run ended well: https://github.com/$project/actions/runs/$id (its last job, next, waits to ask for the following run: nothing to do)"; break ;;
      ""|none|going) ;;
      *) say WRONG "the first run's job $(shown "$jobs_said"): https://github.com/$project/actions/runs/$id; your AI reads its log with you"; break ;;
    esac
  fi
  if [ "$(now_s)" -ge "$deadline" ]; then
    if [[ "$id" =~ ^[0-9]{1,15}$ ]] && [ "$jobs_said" = none ]; then
      say WRONG "the first run has not started after $((WAIT / 60)) minutes: GitHub has not begun it yet, with no runner yet or behind another run of the project (https://github.com/$project/actions/runs/$id); run this same command again later: it waits for that run and starts no other"
    else
      say WRONG "the first run has not ended after $((WAIT / 60)) minutes: https://github.com/$project/actions; run this same command again later: it waits for that run and starts no other"
    fi
    break
  fi
  sleep "$PAUSE"
done

readback
[ "$wrongs" -eq 0 ] || exit 1
echo "Done: the project runs. Next, your own bee (a new session of your AI, in an empty folder, where you paste the trusted line of docs/join.md)."
[ "$(api --method GET "repos/$project" --jq .owner.type)" != Organization ] \
  || echo "The repository is an organization's: your bee works from a fork of your account's, made first: gh repo fork $project --clone=false --default-branch-only"
exit 0
