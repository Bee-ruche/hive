#!/usr/bin/env bash
# What an architect's machine needs before step 2 (docs/architect.md, "What you need"), checked and changed in nothing:
#
#   bash ~/.hive/architect/tools/hive/preflight.sh [--controller]
#
# One line each: OK, MISSING (with the person's fix), or NOTE. Exit 0 when nothing is MISSING, 1 otherwise; 2 on a word
# it does not read.
#   - git, and a bash (this one);
#   - gh, signed in (gh auth status), its token holding the workflow scope (every pin changes .github/workflows/);
#   - git pushing to github.com through gh (gh auth setup-git), as the local bee's launcher reads the account git pushes as;
#   - Docker answering without sudo (docker info): on Linux, the person in the docker group, which is as good as root
#     on this machine, added by the person themself; and its buildx component (docker buildx version), which Ubuntu's
#     docker.io package leaves out;
#   - on Linux, python3 (the hive's tool runs there; elsewhere it runs in its own container);
#   - the assistants (docs/architect.md, "Which assistants fit"): claude (Claude Code), whose version it asks (claude
#     --version, which calls no model), and codex (Codex CLI), if either is on this PATH. The architect's session and the
#     bee's (step 3) each need an assistant with a file reader of its own that runs shell commands; the controller's session
#     and its roles (step 4) run Claude Code itself, headless (claude -p, with Claude Code's own permission flags), whatever
#     assistant the person talks to. What tools a session holds is not read here: what is on this PATH is. With --controller
#     (the controller wanted), no claude is MISSING; without it, a NOTE.
# It reads no file of gh's or git's credentials: gh and git say what they hold. It may run in an AI's shell, read-only;
# every fix it prints is the person's to type. tools/hive/test_hive.py (TestThePreflight) runs it with stand-ins.
{ builtin set +x +v +a +e +u +o pipefail; builtin unset BASH_ENV ENV CDPATH; } 2>/dev/null
builtin unset GH_DEBUG DEBUG GH_PAGER GH_FORCE_TTY
for imported in $(builtin compgen -A function); do builtin unset -f "$imported"; done
set -u
export LC_ALL=C GH_PROMPT_DISABLED=1 GH_NO_UPDATE_NOTIFIER=1
missing=0
say() { echo "$1 $2"; [ "$1" != MISSING ] || missing=$((missing + 1)); }
bounded() { if command -v timeout > /dev/null 2>&1; then timeout "$@"; else shift; "$@"; fi; }  # (macOS has no timeout)
system="$(uname -s 2>/dev/null)"
controller=""
case "${1:-}" in
  "") ;;
  --controller) controller=1 ;;
  *) echo "preflight.sh [--controller]: --controller when this machine is to run the project's controller (step 4)" >&2; exit 2 ;;
esac
[ $# -le 1 ] || { echo "preflight.sh [--controller]" >&2; exit 2; }

say OK "bash ${BASH_VERSION:-unknown}"
if command -v git > /dev/null 2>&1; then
  say OK "git: $(git --version 2>/dev/null | head -n 1)"
  # (Every commit names its author: a machine with no identity of git's makes none. GitHub's noreply address keeps the
  # person's own e-mail out of the project's public history.)
  if [ -n "$(git config --get user.name 2>/dev/null)" ] && [ -n "$(git config --get user.email 2>/dev/null)" ]; then say OK "git has an identity for your commits"
  else say MISSING "git has no identity for your commits: git config --global user.name \"<your name>\"; git config --global user.email \"<your account's number>+<your login>@users.noreply.github.com\" (GitHub's noreply address: your own e-mail stays out of the project's history; gh api user --jq .id gives the number)"; fi
else say MISSING "git: install it (on Ubuntu: sudo apt install git; on macOS: xcode-select --install; on Windows: Git for Windows, with Git Bash)"; fi

if ! command -v gh > /dev/null 2>&1; then
  say MISSING "gh: install GitHub's gh (https://cli.github.com), then: gh auth login --scopes workflow, then: gh auth setup-git"
else
  status="$(bounded 60 gh auth status --hostname github.com 2>&1)"; code=$?
  # (gh lists each account it holds, and fails when any one of them is stale: the active one's lines alone are read; a gh
  # that names no active account is read whole, and its exit code decides)
  active="$(printf '%s\n' "$status" | awk '/ to github\.com account / { if (on) { printf "%s", block; done = 1; exit } block = "" } { block = block $0 "\n" } /Active account: true/ { on = 1 } END { if (on && !done) printf "%s", block }')"
  if [ -z "$active" ]; then [ "$code" -ne 0 ] || active="$status"
  else case "$active" in *"Logged in to github.com account"*) ;; *) active="" ;; esac; fi
  if [ "$code" -eq 124 ]; then
    say NOTE "gh auth status did not answer within 60 seconds: whether gh is signed in is not told here; run it yourself, then run this again"
  elif [ -z "$active" ]; then
    say MISSING "gh is not signed in to github.com: gh auth login --scopes workflow (then: gh auth setup-git)"
  else
    account="$(printf '%s\n' "$active" | sed -n 's/.*Logged in to github\.com account \([A-Za-z0-9-]\{1,39\}\).*/\1/p' | head -n 1)"
    say OK "gh signed in to github.com${account:+ as $account}"
    scopes="$(printf '%s\n' "$active" | sed -n "s/.*Token scopes: *//p" | head -n 1)"
    if [ -z "$scopes" ]; then
      say NOTE "gh's token scopes are not shown (a token given by GH_TOKEN, or a fine-grained one): it must let gh push .github/workflows/, as the workflow scope does"
    elif printf '%s' "$scopes" | grep -q "'workflow'"; then
      say OK "gh's token holds the workflow scope"
    else
      say MISSING "gh's token lacks the workflow scope, which every push of .github/workflows/ needs (the pin): gh auth refresh -h github.com -s workflow"
    fi
  fi
  helper="$(git config --get-urlmatch credential.helper https://github.com 2>/dev/null)"
  through_gh="gh(\.exe)?['\"]? auth git-credential"  # (gh auth setup-git writes gh's path, quoted or not)
  if [[ "$helper" =~ $through_gh ]]; then say OK "git pushes to github.com through gh"
  elif [ -z "$helper" ]; then say MISSING "git has no credential for github.com: gh auth setup-git (git then pushes as the account gh is signed in as)"
  else say NOTE "git pushes to github.com through another credential helper than gh's: the hive's tools read the account git pushes as; gh auth setup-git makes it gh's"; fi
fi

if ! command -v docker > /dev/null 2>&1; then
  say MISSING "docker: install Docker (Docker Desktop on Windows and macOS; Docker Engine on Linux), then start it"
elif said="$(bounded 60 docker info 2>&1 > /dev/null)"; then
  say OK "Docker answers without sudo"
  # (Docker builds every image through buildx: Ubuntu's docker.io package leaves it out)
  if bounded 60 docker buildx version > /dev/null 2>&1; then say OK "Docker's buildx component answers"
  else say MISSING "Docker's buildx component is missing (docker buildx version does not answer), and Docker builds the hive's images through it: on Ubuntu's own Docker (docker.io): sudo apt install docker-buildx; with Docker's own packages: sudo apt install docker-buildx-plugin; Docker Desktop holds it"; fi
elif [ "$system" = Linux ] && printf '%s' "$said" | grep -qi "permission denied" && ! id -nG 2>/dev/null | tr ' ' '\n' | grep -qx docker; then
  say MISSING "Docker does not answer without sudo, and you are not in the docker group. Being in it is as good as being root on this machine: if you accept that, add yourself (sudo usermod -aG docker \"\$USER\"), then open a new session (or: newgrp docker)"
else
  say MISSING "Docker does not answer: start it (Docker Desktop on Windows and macOS; sudo systemctl start docker on Linux), then run this again"
fi

if [ "$system" = Linux ]; then
  if command -v python3 > /dev/null 2>&1; then say OK "python3: $(python3 --version 2>&1 | head -n 1)"
  else say MISSING "python3: install it (on Ubuntu: sudo apt install python3)"; fi
fi

# The assistants. The architect's session and the bee's (step 3) each need one with a file reader of its own (it opens a file
# by its path, with no shell command: docs/local.md, rule 4) that runs shell commands; the controller (step 4) runs Claude
# Code itself, headless.
if command -v claude > /dev/null 2>&1; then
  version="$(bounded 30 claude --version < /dev/null 2> /dev/null | head -n 1 | tr -d '\r\n' | LC_ALL=C tr -c ' -~' '?' | head -c 80)"
  if [ -n "$version" ]; then
    say OK "claude (Claude Code) answers here ($version): it is installed, which is all a version tells (its sign-in is not read here: claude auth status says it); Claude Code has a file reader and runs shell commands, as your AI's session and your bee's (step 3) need, and the controller (step 4) runs it headless (claude -p)"
  else
    say NOTE "claude is on this PATH and did not answer claude --version within 30 seconds: run it yourself, then this again"
  fi
elif [ -n "$controller" ]; then
  say MISSING "claude (Claude Code) is not on this PATH, and the controller runs it headless (claude -p, with Claude Code's own permission flags), whatever assistant you talk to: install Claude Code with its official installer, sign it in once in your own terminal (claude auth login), then run this again"
else
  say NOTE "claude (Claude Code) is not on this PATH: your AI's session and your bee's (step 3) each need an assistant with a file reader of its own that runs shell commands, and the controller (step 4) runs Claude Code headless (claude -p), whatever assistant you talk to. With another assistant alone (Codex CLI, say), install Claude Code and sign it in (claude auth login), for all three (docs/architect.md, \"Which assistants fit\")"
fi
if command -v codex > /dev/null 2>&1; then
  say NOTE "codex (Codex CLI) is on this PATH: your AI's session needs a file reader of its own, which Codex CLI has not; your bee may be Codex CLI, reading its clone through the launcher (docs/local.md, rule 4 and section 3, since 20 December 2026; no whole task tried yet); and the controller runs claude -p alone: Claude Code serves the three"
fi
if [ "$missing" -gt 0 ]; then
  echo "In this order on a new machine: gh auth login --scopes workflow; gh auth setup-git; then push the published branch first (docs/architect.md, \"What you need\")."
  exit 1
fi
exit 0
