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
CODEX_ANSWER_BYTES=65536      # the cutter's answer of before, given back to it for another try: a longer one gets no other try (never given cut short)
CODEX_WHOLE_TASKS=3           # the finished tasks whose context the cutter is given all the same, the last ones: how one is written here
CODEX_LEFT_OUT="(left out: this task is finished)"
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

# codex_mark: a mark drawn for one asking, on standard output (status 1: none could be)
codex_mark() {
  local mark
  mark="$(od -An -N16 -tx1 /dev/urandom | tr -d ' \n')"
  [[ "$mark" =~ ^[0-9a-f]{32}$ ]] && printf '%s' "$mark"
}

# codex_cut_files FROM INTO ITEM: what cutter.sh read wrote (FROM), put in INTO for the cutter's one input. Each file as it is, but two
# that grow with the project for ever, made shorter:
#   backlog.jsonl   without the lines whose id is a task of proposal.jsonl, where the same line is;
#   proposal.jsonl  every task, the context of the finished ones (done or closed, by the tally) given as CODEX_LEFT_OUT, but for the last
#                   CODEX_WHOLE_TASKS, and for those there is work on: ITEM, and each one that cut.json, or the tally out of its table of
#                   the tasks, names (one closed as stuck that the cutter is to cut again, above all). A probe is never finished here:
#                   its answers are read with what it asked to try, and it may be done when they are. The rest of a line is kept.
# On standard output, how many: contexts=<left out> lines=<left out of the backlog> of=<its lines>. Status 1: a file could not be put
# there. For the AI's eyes alone: what is published is made from FROM (role.sh, cut_files). Where the tally does not read, nothing is
# finished, and every context is given.
codex_cut_files() {
  local from="$1" into="$2" item="$3" file from_=()
  for file in "$from"/*; do
    [ -f "$file" ] && [ ! -L "$file" ] && [[ "${file##*/}" =~ ^[A-Za-z0-9._-]{1,64}$ ]] || continue
    case "${file##*/}" in proposal.jsonl|backlog.jsonl) ;; *) cat "$file" > "$into/${file##*/}" || return 1 ;; esac
  done
  [ -f "$from/proposal.jsonl" ] && [ ! -L "$from/proposal.jsonl" ] && : > "$into/proposal.jsonl" || return 1
  for file in tally.json cut.json; do
    [ ! -f "$from/$file" ] || [ -L "$from/$file" ] || from_+=("from_=$file" "$from/$file")
  done
  from_+=(from_=count "$from/proposal.jsonl" from_=proposal "$from/proposal.jsonl")
  if [ -f "$from/backlog.jsonl" ] && [ ! -L "$from/backlog.jsonl" ]; then
    : > "$into/backlog.jsonl" || return 1
    from_+=(from_=backlog "$from/backlog.jsonl")
  fi
  LC_ALL=C awk -v BINMODE=3 -v tasks="$into/proposal.jsonl" -v plans="$into/backlog.jsonl" -v item="$item" -v whole="$CODEX_WHOLE_TASKS" -v left="$CODEX_LEFT_OUT" '
    function names(s) {
      while (match(s, /"[a-z0-9][a-z0-9-]*-[0-9][0-9][0-9][0-9]+"/)) { named[substr(s, RSTART + 1, RLENGTH - 2)]; s = substr(s, RSTART + RLENGTH) }
    }
    # (a line of JSON by its structure alone, every escaped backslash and quote set aside first: id, and at, the piece that holds its context)
    function parse(s,   i, j, c, depth, key, after) {
      gsub(/\\\\/, "\001", s); gsub(/\\"/, "\002", s)
      pieces = split(s, piece, "\""); id = ""; at = 0
      for (i = 1; i <= pieces; i++) {
        if (i % 2 == 1) {
          for (j = 1; j <= length(piece[i]); j++) { c = substr(piece[i], j, 1); if (c == "{" || c == "[") depth++; else if (c == "}" || c == "]") depth-- }
          continue
        }
        if (depth != 1) continue
        after = piece[i + 1]; sub(/^[ \t]+/, "", after)
        if (substr(after, 1, 1) == ":") key = piece[i]
        else if (key == "id") id = piece[i]
        else if (key == "context") at = i
      }
    }
    function put_back(s, set_aside, was,   n, i, part, out) {
      n = split(s, part, set_aside); out = part[1]
      for (i = 2; i <= n; i++) out = out was part[i]
      return out
    }
    from_ == "tally.json" {
      if ($0 ~ /^ "tasks": \{/) rows = 1
      else if (rows && $0 ~ /^ \}/) rows = 0
      else if (!rows) names($0)
      else if ($0 ~ /^  "[^"]*": \{/) { split($0, piece, "\""); row = piece[2] }
      else if ($0 ~ /^   "kind": "probe"/) probe = row  # (before its status: the keys are in order)
      else if ($0 ~ /^   "status": "(done|closed)"/ && row != probe) finished[row]
      next
    }
    from_ == "cut.json" { names($0); next }
    from_ == "count" { parse($0); if (at && id in finished && !(id in named) && id != item) { turn[FNR] = ++over }; next }
    from_ == "proposal" {
      parse($0); published[id]
      if (!(FNR in turn) || turn[FNR] > over - whole || length(piece[at]) <= length(left)) { print > tasks; next }
      piece[at] = left; out = piece[1]
      for (i = 2; i <= pieces; i++) out = out "\"" piece[i]
      print put_back(put_back(out, "\002", "\\\""), "\001", "\\\\") > tasks
      contexts++; next
    }
    { lines++; parse($0); if (id != "" && id in published) dropped++; else print > plans }
    END { printf "contexts=%d lines=%d of=%d\n", contexts, dropped, lines }' "${from_[@]}"
}

# codex_result FILE TEXT [whole]: Codex's events (--json: one object of JSON a line), read with awk alone, into what role.sh reads of
# Claude Code's result: the text of its last message written to TEXT (where the turn failed, what it said of it), and on
# standard output json=1, is_error=true|false, denials=<how many events are no message, no reasoning and no warning (an
# item « error »: a connection taken up another way): a tool called, or anything this script does not know>, and for the first four, denied=<its kind> <its tool>. An answer counts only where the
# turn completed. Read by structure alone: every escaped backslash and quote set aside first. An escaped backslash comes out as « ? »,
# and so does a character written by its number; with « whole », for an answer whose very bytes count (the cutter's), a backslash comes
# out as itself, and numbered=<how many> says the characters of the answer written by their number, which are not read (as claude_result).
codex_result() {
  LC_ALL=C awk -v text="$2" -v whole_="${3:-}" '
    function plain(s) { gsub(/[^A-Za-z0-9_.-]/, "?", s); return substr(s, 1, 40) }
    function said(s) {
      gsub(/\\n/, "\n", s); gsub(/\\t/, "\t", s); gsub(/\\r/, "", s); gsub(/\\\//, "/", s); gsub(/\\[bf]/, " ", s)
      by_number = gsub(/\\u[0-9a-fA-F][0-9a-fA-F][0-9a-fA-F][0-9a-fA-F]/, "?", s); gsub("\002", "\"", s); gsub("\001", whole_ == "" ? "?" : "\\", s)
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
        if (item == "agent_message") { if (kind == "item.completed") { answer = said(message); numbered = by_number }; next }
        if (id != "" && id in seen) next  # (counted once, whether it began, went on or ended)
        seen[id] = 1
      }
      calls++
      if (calls <= 4) what[calls] = plain(item == "" ? kind : item) " " plain(tool)
    }
    END {
      bad = (failed || completed != 1 || strange)
      printf "%s\n", (bad ? (why == "" ? answer : why) : answer) > text
      if (whole_ != "") print "numbered=" numbered + 0
      print "json=1"; print "is_error=" (bad ? "true" : "false"); print "denials=" (calls > 999999 ? 999999 : calls + 0)
      for (i = 1; i <= calls && i <= 4; i++) print "denied=" what[i]
    }' "$1"
}
