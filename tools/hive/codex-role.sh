# How a role runs under Codex CLI (docs/controller.md, "The roles under Codex"): read by role.sh, beside it, where the
# machine's config says ai_kind=codex. Codex has no list of the tools it may use, only flags that take some away, so the
# role is given none at all: its guide and its files on its input, its answer on its output, and any tool it calls ends it.
# Two bars, both at each run, since either alone left tools that read files: the flags below, and the hive's own catalog of
# models (codex-models.json), whose entry names no tool. What the two leave was read from what Codex sends its model, with
# a server of ours on the loopback (tools/hive/codex_tools.py, which any new version is to pass before it is added to
# CODEX_PROVEN): request_user_input alone, a question to the person, which « codex exec » does not take.
# Neither bar holds against the machine's own settings of Codex (/etc/codex, managed_config.toml), read before and after the
# flags: a server they name was given to the model (seen on 0.179.0). Nor does an environment held to little hold against the
# .env of Codex's folder, whose variables Codex takes by itself (seen too). Where there are any, no role runs (codex_settings).
# What is left of the person's own: the AGENTS.md of Codex's folder, their words, which no flag keeps out of the prompt.
# bash 3.2 and awk alone, as role.sh. tools/hive/test_hive.py (TestTheRolesUnderCodex).

CODEX_PROVEN="linux:0.179.0"  # the systems and versions codex_tools.py was run on, and held: any other is waited for
CODEX_INPUT_BYTES=400000      # the guide and the files, together: past them the role is not asked. (Its context is 272000 tokens: prose and code, at
                              # two bytes and more to one, fit; a dense table of figures may not, and the turn then ends in error, as a failure of the AI's)
CODEX_OFF="shell_tool unified_exec apps plugins image_generation view_image multi_agent goals sleep_tool computer_use browser_use hooks tool_suggest"

codex_proven() {  # codex_proven VERSION: one of CODEX_PROVEN, on this system (as the system names itself: bash keeps an
  # OSTYPE that its environment holds, whatever the machine)
  local system="other"
  case "$(uname -s 2> /dev/null)" in Linux) system=linux ;; Darwin) system=darwin ;; esac
  [[ " $CODEX_PROVEN " == *" $system:$1 "* ]]
}

# codex_settings: the first place where this machine holds settings of Codex's that nothing here sets aside (status 1: none)
CODEX_MACHINE=/etc/codex
codex_settings() {
  local place
  for place in "$CODEX_MACHINE" "${CODEX_HOME:-${HOME:-}/.codex}/managed_config.toml" "${CODEX_HOME:-${HOME:-}/.codex}/.env"; do
    if [ -e "$place" ] || [ -L "$place" ]; then printf '%s' "$place"; return 0; fi
  done
  return 1
}

# codex_env: CODEX_ENV, all that Codex is given of the environment: where its programs, its sign-in and its network are.
# Nothing else of the person's: no key or token, no variable that would change where it asks. (Nor CODEX_CA_CERTIFICATE, a
# certificate for Codex alone. SSL_CERT_FILE and SSL_CERT_DIR are passed in a run by hand only: controller-run.sh takes them
# away from every session)
codex_env() {
  local name
  CODEX_ENV=()
  for name in PATH HOME CODEX_HOME TMPDIR LANG LC_ALL SSL_CERT_FILE SSL_CERT_DIR \
    HTTPS_PROXY HTTP_PROXY ALL_PROXY NO_PROXY https_proxy http_proxy all_proxy no_proxy; do
    [ -z "${!name:-}" ] || CODEX_ENV+=("$name=${!name}")
  done
}

# codex_run COMMAND…: this process becomes COMMAND, in a subshell of the caller's, with CODEX_ENV for its environment (and
# the two names bash adds of its own, SHLVL and _).
# The values go through a pipe, to a bash that starts with none: on the command line of « env -i » a proxy's password would
# be shown to every account of the machine (ps) until env had handed over
codex_run() {
  exec env -i "$BASH" -c 'while IFS= read -r -d "" one <&4; do export "$one"; done; exec 4<&-; unset PWD; exec "$@"' codex_run "$@" \
    4< <(printf '%s\0' "${CODEX_ENV[@]}")
  exit 127  # (env not found, in a shell told to go on after it: nothing after this runs)
}

# codex_args CATALOG: CODEX_ARGS, what « codex » is given, its prompt on its input. The person's own config and rules are
# not read; nothing is kept of the session; the sandbox is read-only, though no command can ask for it. No folder above the
# role's own is looked in (project_root_markers): where one is a git repository's that the person had Codex trust, a .codex/ in
# it gave the model a server of tools (seen on 0.179.0). The config unread says so already, since it names what is trusted.
codex_args() {
  local feature
  CODEX_ARGS=(exec --json --ephemeral --skip-git-repo-check --ignore-user-config --ignore-rules --sandbox read-only --no-subagents)
  for feature in $CODEX_OFF; do CODEX_ARGS+=(--disable "$feature"); done
  CODEX_ARGS+=(-c 'web_search="disabled"' -c project_doc_max_bytes=0 -c 'project_root_markers=[]' -c "model_catalog_json=\"$1\"")
}

# codex_input MARK FOLDER: the prompt's second half, on standard output: the guide, then every other file of FOLDER, each
# whole between two lines of MARK, which nothing in them can hold (drawn for this run); status 1 where one could not be read
codex_input() {
  local mark="$1" folder="$2" file name
  for name in guide.md "$folder"/*; do
    file="$folder/${name##*/}"
    [ -f "$file" ] && [ ! -L "$file" ] && [ "$name" != "$folder/guide.md" ] || continue
    printf '=== %s begins %s (%s lines)\n' "$mark" "${file##*/}" "$(awk 'END { print NR }' "$file")"
    cat "$file" || return 1
    printf '\n=== %s ends %s\n' "$mark" "${file##*/}"
  done
}

# codex_result FILE TEXT: Codex's events (--json: one object of JSON a line), read with awk alone, into what role.sh reads of
# Claude Code's result: the text of its last message written to TEXT (where the turn failed, what it said of it), and on
# standard output json=1, is_error=true|false, denials=<how many events are no message, no reasoning and no warning (an
# item « error »: a connection taken up another way): a tool called, or anything this script does not know>, and for the first four, denied=<its kind> <its tool>. An answer counts only where the
# turn completed. Read by structure alone: every escaped backslash and quote set aside first.
codex_result() {
  LC_ALL=C awk -v text="$2" '
    function plain(s) { gsub(/[^A-Za-z0-9_.-]/, "?", s); return substr(s, 1, 40) }
    function said(s) {
      gsub(/\\n/, "\n", s); gsub(/\\t/, "\t", s); gsub(/\\r/, "", s); gsub(/\\\//, "/", s); gsub(/\\[bf]/, " ", s)
      gsub(/\\u[0-9a-fA-F][0-9a-fA-F][0-9a-fA-F][0-9a-fA-F]/, "?", s); gsub("\002", "\"", s); gsub("\001", "?", s)
      return s
    }
    { sub(/\r$/, "") }
    /^[ \t]*$/ { next }
    {
      t = $0; gsub(/[\001\002]/, "?", t); gsub(/\\\\/, "\001", t); gsub(/\\"/, "\002", t)
      n = split(t, p, "\""); depth = 0; split("", key); kind = ""; item = ""; id = ""; message = ""; tool = ""; error = ""; closed = 0
      if (t !~ /^[ \t]*\{/ || t !~ /\}[ \t]*$/ || n % 2 == 0) { strange++; next }
      for (i = 1; i <= n; i++) {
        if (i % 2 == 1) {
          for (j = 1; j <= length(p[i]); j++) {
            c = substr(p[i], j, 1)
            if (c == "{" || c == "[") { depth++; key[depth] = "" } else if ((c == "}" || c == "]") && --depth == 0) closed++
          }
          continue
        }
        after = p[i + 1]; sub(/^[ \t]+/, "", after)
        if (substr(after, 1, 1) == ":") { key[depth] = p[i]; continue }
        if (depth == 1 && key[1] == "type") kind = p[i]
        if (depth == 1 && key[1] == "message") error = p[i]
        if (depth == 2 && key[1] == "error" && key[2] == "message") error = p[i]
        if (depth == 2 && key[1] == "item" && key[2] == "type") item = p[i]
        if (depth == 2 && key[1] == "item" && key[2] == "id") id = p[i]
        if (depth == 2 && key[1] == "item" && key[2] == "text") message = p[i]
        if (depth == 2 && key[1] == "item" && (key[2] == "tool" || key[2] == "command")) tool = p[i]
      }
      if (closed != 1 || depth != 0) { strange++; next }  # (one object a line: of two, one would go unread)
      if (kind == "thread.started" || kind == "turn.started") next
      if (kind == "turn.completed") { completed++; next }
      # (an « error » alone may be a connection taken up again: what counts is how the turn ended)
      if (kind == "error" || kind == "turn.failed") { why = said(error); if (kind == "turn.failed") failed = 1; next }
      if (kind ~ /^item\./) {
        if (item == "reasoning" || item == "error") next
        if (item == "agent_message") { if (kind == "item.completed") answer = said(message); next }
        if (id != "" && id in seen) next  # (counted once, whether it began, went on or ended)
        seen[id] = 1
      }
      calls++
      if (calls <= 4) what[calls] = plain(item == "" ? kind : item) " " plain(tool)
    }
    END {
      bad = (failed || completed != 1 || strange)
      printf "%s\n", (bad ? (why == "" ? answer : why) : answer) > text
      print "json=1"; print "is_error=" (bad ? "true" : "false"); print "denials=" (calls > 999999 ? 999999 : calls + 0)
      for (i = 1; i <= calls && i <= 4; i++) print "denied=" what[i]
    }' "$1"
}
