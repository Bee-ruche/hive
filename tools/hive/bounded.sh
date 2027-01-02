# The controller's bound on a command, in bash alone (macOS has no GNU timeout): sourced by role.sh and revert.sh, from
# the same folder of the hive's clone as they are; controller-tick.sh holds the same text between its own BEGIN and END
# lines (it is run whole from a clone it resets: it sources nothing), which tools/hive/test_hive.py (TestTheBound) holds
# equal to this file's. No program of its own: two functions, and below them own_group and scrub, which the tick does not hold.
# BEGIN bounded
bounded_group() {  # bounded_group SECONDS COMMAND…: the command (its input and output as the caller gives them), killed past
  # SECONDS (124) with what it started: its own process group (job control), TERM then KILL, and on Windows (Git Bash,
  # MSYS2, Cygwin) the tree Windows knows (taskkill): a native program it started (git-remote-https, gh, docker) is in no
  # group of bash's. No git asks anyone for anything: a prompt on the terminal would stop the group until the bound
  local seconds_="$1" pid_ waited_=0 q_
  shift
  set -m
  GIT_TERMINAL_PROMPT=0 GCM_INTERACTIVE=never "$@" &
  pid_=$!
  set +m
  # (each round a second, the first in nine looks, the soonest first: a command that ends at once costs next to nothing, and the bound is as many rounds)
  while kill -0 "$pid_" 2>/dev/null && [ "$waited_" -lt "$seconds_" ]; do
    if [ "$waited_" = 0 ]; then for q_ in 0.02 0.03 0.05 0.1 0.1 0.15 0.15 0.2 0.2; do kill -0 "$pid_" 2>/dev/null || break; sleep "$q_"; done; else sleep 1; fi
    waited_=$((waited_ + 1))
  done
  if kill -0 "$pid_" 2>/dev/null; then kill_group "$pid_"; return 124; fi
  wait "$pid_"
}

kill_group() {  # kill_group PID: the process group PID leads, TERM then KILL (the process alone where groups are not had);
  # first, where Windows runs it, the tree of the Windows process behind PID (taskkill /T), while that process still is
  local winpid_=""
  [ ! -r "/proc/$1/winpid" ] || winpid_="$(head -c 20 "/proc/$1/winpid" 2>/dev/null)"
  if [[ "$winpid_" =~ ^[1-9][0-9]{0,9}$ ]] && command -v taskkill > /dev/null 2>&1; then
    MSYS_NO_PATHCONV=1 MSYS2_ARG_CONV_EXCL='*' taskkill /F /T /PID "$winpid_" > /dev/null 2>&1
  fi
  kill -TERM -- "-$1" 2>/dev/null || kill -TERM "$1" 2>/dev/null
  sleep 1
  kill -KILL -- "-$1" 2>/dev/null || kill -KILL "$1" 2>/dev/null
  wait "$1" 2>/dev/null
}
# END bounded

own_group() {  # own_group COMMAND…: the command run in a process group of its own, and waited for: what role.sh and cutter.sh
  # do once stopped, so that it is done even if they are killed meanwhile (a kill of the caller's group does not reach it).
  # It says nothing and reads nothing; redirected here, never on a call of this function, for which bash keeps a copy of the
  # output that the group would hold open: who reads the killed script would wait for the group's end
  local pid_
  set -m
  "$@" < /dev/null > /dev/null 2>&1 &
  pid_=$!
  set +m
  wait "$pid_"
}

# scrub [hex]: what a program said, made fit for a file the person reads (role.sh's .role-errors, controller-run.sh's
# .replies): printable, and anything like a key cut short. A value after a name like a key's, whatever its case (quoted,
# "…" or '…', whole; else up to the next space), a cookie's line, a known token's prefix, and a long run of letters and
# digits; a quote left open, its value to the line's end. With « hex », a run of lowercase hexadecimal digits alone (a
# commit's, a digest's), which a reply to the person names, is kept whole. Below the text the tick holds: the tick keeps no
# program's words. (Its patterns made at each call: each letter of a word in both cases, [bB][eE]...)
scrub_ci_() { printf '%s\n' "$1" | awk '{ out = ""; for (i = 1; i <= length($0); i++) { c = substr($0, i, 1); out = out (c ~ /[a-z]/ ? "[" c toupper(c) "]" : c) } printf "%s", out }'; }
scrub() {
  local named_ scheme_ cookie_
  named_="($(scrub_ci_ bearer)|$(scrub_ci_ basic)|$(scrub_ci_ token)|$(scrub_ci_ authorization)|$(scrub_ci_ password)|$(scrub_ci_ passwd)|$(scrub_ci_ secret)|$(scrub_ci_ api)[_-]?$(scrub_ci_ key)|$(scrub_ci_ credential))"
  scheme_="(($(scrub_ci_ bearer)|$(scrub_ci_ basic)|$(scrub_ci_ digest)|$(scrub_ci_ token))[[:space:]]+)?" cookie_="$(scrub_ci_ cookie)"
  tr -c '[:print:]\n' ' ' \
    | sed -E "s/([A-Za-z0-9_-]*$named_[A-Za-z0-9_-]*)([\"']?[[:space:]]*[=:][[:space:]]*|[[:space:]]+)$scheme_(\"[^\"]*\"|'[^']*'|[^[:space:]\"'][^[:space:]]*|[\"'][^\"']*\$)/\\1\\3.../g; s/($cookie_:?).*/\\1 .../" \
    | sed -E 's/(sk-[A-Za-z]{0,3})[A-Za-z0-9_-]{6,}/\1.../g; s/(github_pat_|gh[pousr]_)[A-Za-z0-9_]+/\1.../g' \
    | if [ "${1:-}" = hex ]; then
        # (each run of the long-run rule's letters, cut as it cuts it, but a run of lowercase hexadecimal digits alone)
        LC_ALL=C awk '{ line = $0; out = ""
          while (match(line, /[A-Za-z0-9_-]+/)) {
            run = substr(line, RSTART, RLENGTH); out = out substr(line, 1, RSTART - 1); line = substr(line, RSTART + RLENGTH)
            if (length(run) >= 28 && run !~ /^[0-9a-f]+$/ && match(run, /[A-Za-z0-9][A-Za-z0-9][A-Za-z0-9][A-Za-z0-9]/) && length(run) - RSTART + 1 >= 28)
              run = substr(run, 1, RSTART + 3) "..."
            out = out run
          }
          print out line }'
      else
        sed -E 's/([A-Za-z0-9]{4})[A-Za-z0-9_-]{24,}/\1.../g'
      fi
}
