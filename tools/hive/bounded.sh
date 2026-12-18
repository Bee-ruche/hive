# The controller's bound on a command, in bash alone (macOS has no GNU timeout): sourced by role.sh and revert.sh, from
# the same folder of the hive's clone as they are; controller-tick.sh holds the same text between its own BEGIN and END
# lines (it is run whole from a clone it resets: it sources nothing), which tools/hive/test_hive.py (TestTheBound) holds
# equal to this file's. No program of its own: two functions.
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
  # (each round a second, the first in tenths: a command that ends at once costs no whole second, and the bound is as many rounds)
  while kill -0 "$pid_" 2>/dev/null && [ "$waited_" -lt "$seconds_" ]; do
    if [ "$waited_" = 0 ]; then for q_ in 1 2 3 4 5 6 7 8 9 10; do kill -0 "$pid_" 2>/dev/null || break; sleep 0.1; done; else sleep 1; fi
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
