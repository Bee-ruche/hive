# The launch's rehearsal (launch.sh --rehearse, docs/architect.md, "7. The first run"), read by launch.sh in its own shell
# once it has read the clone's three branches as the launch reads them (a fault there is said WRONG, and the rehearsal
# stops on it). The architect's AI runs it itself: it asks no yes, writes nothing on GitHub and pushes nothing; it reads
# GitHub through gh where gh is there and signed in, and reads the clone. Then, one line each (OK, WRONG with its mend,
# CANNOT with why, NOTE):
#   - the branches as the launch would push them, and GitHub's (the hive's commit on the hive's main, the repository, its
#     branches behind the clone's);
#   - hive/project.json as the launch reads it back (repo, published, branch, one line « "paused": true »), every workflow
#     of the published branch read as YAML GitHub reads, and the judge check the launch waits for (its job's name, its
#     events, the hive's commit it judges with, its permissions, hive.yml's lines as its first step reads them, its known
#     failure): tools/hive/rehearse.py;
#   - the doctor, on a throwaway clone of the clone, as the guide reads it before the launch;
#   - the sandbox's image: bee/sandbox/Dockerfile, read as the local bee's launcher reads it, built (with network, no
#     sign-in of the machine's: an empty Docker configuration), and asked with no network, as a user of no rights,
#     whether it holds the programs the tasks need; then the project's check (hive/project.json), which every bee runs on
#     its work before it submits, run in it on the tip as a bee's launcher runs it: a check that refuses the tip refuses
#     every bee;
#   - the judge on the tip and fake candidates refused: hive.py measure --times 1 --fakes, on the throwaway clone, where
#     this machine can run the judge (Linux, Docker, root or sudo with no password; for a common judge,
#     --plugin-runs-here, the architect's to give: its plug-in runs in the judge's own process).
# It ends with « REHEARSAL green » (exit 0) when no line is WRONG, else « REHEARSAL not green: N to mend » (exit 1). A
# CANNOT is no fault: each says what is not read on this machine, and the launch reads it in its place.
# The project's code runs only in containers: the judge's (measure), and the sandbox's image (its build has the network,
# as the local bee's has; the program check and the project's have none). tools/hive/test_hive.py (TestTheRehearsal)
# holds it.

finish() {
  # (a rehearsal is green only with the project's files read: without them, it said too little to stand for the launch)
  [ -z "$files_unread" ] || say WRONG "rehearsal: the project's files were not all read ($files_unread): a rehearsal is green only once they are; rehearse where they are (WSL, or a Linux machine with Python 3)"
  # (what the reading cannot tell, it cannot tell on any machine: the file is what changes)
  [ -z "$files_untold" ] || say WRONG "rehearsal: a workflow of $published is written in a way this reading does not read, on any machine ($files_untold): its CANNOT line above names the file; write it there without that (an anchor, an alias or a tag written out, the judge check's job named in plain words), then rehearse again"
  [ "$cannots" -eq 0 ] || echo "NOTE rehearsal: $cannots CANNOT above, each what this machine does not read (no fault: the launch reads it in its place)"
  if [ "$wrongs" -eq 0 ]; then echo "REHEARSAL green"; exit 0; fi
  echo "REHEARSAL not green: $wrongs to mend"
  exit 1
}
last_lines() { shown "$(tail -n "${2:-3}" "$1" 2>/dev/null | tr '\n' ' ')"; }
# Every command of the rehearsal that may last (rehearse.py, the doctor, Docker, measure) is bounded by timeout, held to
# work first (timeout 1 true: a timeout of another kind, Windows' own, answers otherwise); with none, each of those parts
# is a CANNOT, never run unbounded.
bound_here=""
timeout 1 true > /dev/null 2>&1 && bound_here=1
unbounded="this machine has no timeout command that works (timeout 1 true), and the rehearsal runs nothing unbounded"
bounded_run() {  # <seconds> <command...>: the command, ended (killed) after that long
  local seconds="$1"; shift
  timeout "$seconds" "$@"
}

echo "Rehearsal of the launch of $project, from the clone $(shown "$clone") (nothing is written on GitHub, nothing pushed):"

# ---- the branches, as the launch would push them ------------------------------------------------------------------------
if [ -n "$behind_P" ]; then
  say NOTE "branches: $branch (${local_B:0:12}) is behind $published (${local_P:0:12}) in the clone: the launch pushes it nowhere and brings GitHub's forward, where GitHub's $branch is the clone's (read below)"
else
  say OK "branches: $published at ${local_P:0:12}; $branch made from it at ${local_B:0:12}, with the same .github/; hive-state at ${local_S:0:12}, with no .github/; none under hive-pr/"
fi
say OK "pin: hive.yml on $published runs the hive at $pin"

# ---- what GitHub holds, read alone ---------------------------------------------------------------------------------------
if [ -z "$gh" ]; then
  say CANNOT "github: no gh on this machine's PATH: whether the hive's commit is on its main, and the repository and its branches, are read by the launch itself"
elif ! login="$(api --method GET user --jq .login)" || ! [[ "$login" =~ ^[A-Za-z0-9-]{1,39}$ ]]; then
  say CANNOT "github: gh is not signed in here: whether the hive's commit is on its main, and the repository and its branches, are read by the launch itself"
else
  if said_pin="$(api --method GET "repos/$HIVE_REPOSITORY/compare/$pin...main" --jq .status)"; then
    case "$said_pin" in
      ahead|identical) say OK "github-pin: the hive's commit $pin is on the hive's main" ;;
      *) say WRONG "github-pin: the hive's commit $pin is not on the hive's main ($(shown "$said_pin")): write in its place the advised commit of the hive's hive/pins.json, in the three lines that name it" ;;
    esac
  elif gone; then
    say WRONG "github-pin: the hive's commit $pin is no commit of the hive on GitHub: write in its place the advised commit of the hive's hive/pins.json, in the three lines that name it"
  else
    say CANNOT "github-pin: the hive's commit $pin could not be read on GitHub: $(said_gh)"
  fi
  exists="" remote_B=""
  if line="$(api --method GET "repos/$project" --jq '[.full_name, .default_branch, (.permissions.admin|tostring), .visibility] | join(" ")')"; then
    read -r full default admin visibility <<<"$line"
    exists=1
    if [ "$(printf '%s' "$full" | tr 'A-Z' 'a-z')" != "$(printf '%s' "$project" | tr 'A-Z' 'a-z')" ]; then
      say WRONG "github-repo: GitHub answered about another repository, $(shown "$full"): name the project as GitHub names it"
      exists=""
    else
      [ "$admin" = true ] && say OK "github-repo: $project is on GitHub, and $login is its admin" \
        || say WRONG "github-repo: $login, the account of this gh, is no admin of $project: the launch is run by the repository's admin, with their own gh"
      [ "$visibility" = public ] || say WRONG "github-repo: $project is $(shown "$visibility"): the launch never changes a repository's visibility; the person makes it public in their own terminal (gh api --method PATCH repos/$project -f visibility=public --jq .visibility)"
    fi
  elif gone; then
    owner="$(printf '%s' "${project%%/*}" | tr 'A-Z' 'a-z')"
    [ "$owner" = "$(printf '%s' "$login" | tr 'A-Z' 'a-z')" ] && owner="" || owner=" (whether ${project%%/*} lets this account make one is not read here)"
    say OK "github-repo: $project is not on GitHub yet: the launch makes it, public, under $login's gh$owner"
  else
    say CANNOT "github-repo: GitHub did not answer about $project: $(said_gh)"
  fi
  if [ -n "$exists" ]; then
    for role in P B S; do
      name="$(of name $role)" mine="$(of local $role)" there=""
      if there="$(api --method GET "repos/$project/branches/$name" --jq .commit.sha)"; then :
      elif gone; then there=""
      else say CANNOT "github-branches: GitHub's $name could not be read: $(said_gh)"; continue; fi
      [ "$role" != B ] || remote_B="$there"
      if [ -z "$there" ]; then say OK "github-branches: $name: not on GitHub yet: pushed new"
      elif [ "$there" = "$mine" ]; then say OK "github-branches: $name: on GitHub at the clone's commit already"
      elif gitc cat-file -e "$there^{commit}" 2>/dev/null && gitc merge-base --is-ancestor "$there" "$mine"; then say OK "github-branches: $name: GitHub's (${there:0:12}) is behind the clone's: pushed forward"
      elif api --method GET "repos/$project/compare/$mine...$there" --jq .status 2>/dev/null | grep -qxE 'ahead|identical'; then say OK "github-branches: $name: GitHub's (${there:0:12}) holds the clone's already: nothing pushed"
      else say WRONG "github-branches: GitHub's $name (${there:0:12}) is not behind the clone's, and nothing is ever forced: fetch it into the clone and bring the two together"
      fi
    done
  fi
  if [ -n "$behind_P" ] && { [ -z "$exists" ] || [ "$remote_B" != "$local_B" ]; }; then
    say WRONG "branches: $branch, in the clone, is behind $published and would be pushed so: bring it forward to $published in the clone (git branch -f $branch $published, with the person's yes)"
  fi
fi

# ---- the project's file, the workflows, the judge check, the sandbox's recipe: rehearse.py --------------------------------
python=""
for candidate in python3 python; do
  found="$(command -v "$candidate" 2>/dev/null)" || continue
  "$found" -I -c 'import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)' > /dev/null 2>&1 && { python="$found"; break; }
done
linux=""
[ "$(uname -s 2>/dev/null)" = Linux ] && linux=1
kind="" dockerfile="" programs="" worker_check="" files_unread="" files_untold=""
if [ -z "$python" ]; then
  say CANNOT "files: no Python 3 on this machine: hive/project.json, the workflows, the judge check and the sandbox's recipe are not read here (they are in WSL, or in a Linux container with the clone)"
  files_unread="no Python 3 on this machine"
else
  code=0 said_lines=0
  # (rehearse.py bounds itself, on every system, to two minutes; timeout bounds it once more where it works)
  runner=""
  [ -z "$bound_here" ] || runner="timeout 150"
  $runner "$python" -I -B "$here/rehearse.py" read --repo "$clone" --project "$project" --published "$published" --published-commit "$local_P" \
    --branch "$branch" --hive-commit "$local_B" --check "$check" --pin "$pin" --hive "$HIVE_REPOSITORY" > "$scratch/read" 2> "$scratch/read.err" < /dev/null || code=$?
  while IFS= read -r line; do
    word="${line%% *}" rest="${line#* }"
    case "$word" in
      FACT)
        case "$rest" in
          "kind "*) kind="${rest#kind }" ;;
          "dockerfile "*) dockerfile="${rest#dockerfile }" ;;
          "program "*) programs="$programs ${rest#program }" ;;
          "guess "*) programs="$programs +${rest#guess }" ;;
          "check "*) worker_check="${rest#check }" ;;
        esac ;;
      CANNOT)
        said_lines=$((said_lines + 1)); say "$word" "$rest"
        case "$rest" in *": this reading cannot tell "*) files_untold="${rest%%:*}" ;; *) files_unread="${rest%%:*} not read here" ;; esac ;;
      OK|WRONG|NOTE) said_lines=$((said_lines + 1)); say "$word" "$rest" ;;
    esac
  done < "$scratch/read"
  [ "$code" -ne 0 ] || [ "$said_lines" -gt 0 ] || code="0, with nothing said"
  [ "$code" != 124 ] || code="124, not done within 2 minutes (a file it reads without end)"
  # (what it printed is said; an end of it otherwise than with 0 is a WRONG: what it did not read is no reading, never a green)
  [ "$code" = 0 ] || say WRONG "files: rehearse.py ended with $code ($(last_lines "$scratch/read.err")): what it did not read is not checked; rehearse again once it ends with 0, and tell the hive's founder if the project's files hold nothing wrong"
fi

# ---- the doctor, on a throwaway clone of the clone (its branches under origin, the published one its origin's own) ---------
view="$scratch/view"
view_made=""
make_view() {
  [ -z "$view_made" ] || return 0
  "$git" -c core.hooksPath=/dev/null clone --quiet --no-checkout "$clone" "$view" > /dev/null 2> "$scratch/view.err" \
    && "$git" -C "$view" remote set-head origin "$published" > /dev/null 2>> "$scratch/view.err" && view_made=1
}
if [ -z "$python" ] || [ -z "$linux" ]; then
  say CANNOT "doctor: it runs on Linux alone, with Python 3: read here, it says nothing; in WSL, or in a Linux container with the clone, the rehearsal runs it"
elif [ -z "$bound_here" ]; then
  say CANNOT "doctor: $unbounded"
elif ! make_view; then
  say CANNOT "doctor: no throwaway clone of the clone could be made: $(last_lines "$scratch/view.err")"
else
  code=0
  bounded_run 600 "$python" -I -B "$here/hive.py" doctor --project "$project" --repo "$view" > "$scratch/doctor" 2> "$scratch/doctor.err" < /dev/null || code=$?
  if [ "$code" -eq 2 ]; then
    say WRONG "doctor: it could not read the project: $(last_lines "$scratch/doctor.err")"
  elif [ "$code" -ne 0 ] && [ "$code" -ne 1 ]; then
    say WRONG "doctor: it ended with $code$( [ "$code" -ne 124 ] || printf ', not done within 10 minutes') ($(last_lines "$scratch/doctor.err")): what it read is no reading"
  else
    d_oks=0 d_notes=0 d_cannots=0 faults=0
    while IFS= read -r line; do
      [ "$line" != DECIDE ] || break
      word="${line%% *}" rest="${line#* }"
      case "$word" in
        OK) d_oks=$((d_oks + 1)) ;;
        NOTE) d_notes=$((d_notes + 1)) ;;
        CANNOT) d_cannots=$((d_cannots + 1)) ;;
        WRONG) faults=$((faults + 1)); say WRONG "doctor/$rest" ;;
        MISSING) faults=$((faults + 1)); say WRONG "doctor/$rest (missing)" ;;
      esac
    done < "$scratch/doctor"
    summary=OK
    [ "$faults" -eq 0 ] || summary=NOTE
    if [ $((d_oks + d_notes)) -eq 0 ]; then
      say WRONG "doctor: it said no OK and no NOTE ($(last_lines "$scratch/doctor.err")): what it read is no reading"
      summary=NOTE
    elif [ "$code" -eq 1 ] && [ "$faults" -eq 0 ]; then
      say WRONG "doctor: it ended with 1, a fault, and said no WRONG nor MISSING: run hive.py doctor on a throwaway clone (the guide, section 4) and read it"
      summary=NOTE
    fi
    say "$summary" "doctor: $d_oks OK, $d_notes NOTE, $d_cannots CANNOT (the repository's settings are read once it is on GitHub), $faults to mend above; its NOTE and DECIDE lines are read with the architect (hive.py doctor)"
  fi
fi

# ---- the sandbox's image: built, then asked, with no network, for the programs the tasks need -----------------------------
# Docker as the local bee's launcher takes it for a project's build (local.sh, build_settings, project_builder): the daemon
# of this machine's own (the current context's, unix:// or npipe:// alone), with settings of the rehearsal's own (no
# sign-in, credential helper or proxy of the user's: DOCKER_CONFIG, a folder whose one setting is where the user's plugins
# of docker lie, buildx among them); the image built in a builder of its own, in a container of Docker's bounded to 2
# processors and 4 GiB (never the user's default builder), removed after; the program check run as local.sh runs a
# sandbox (no network, read-only, no capability, no privilege gained, bounded processes and memory, under an init), in a
# container named for this run, removed at its bound. Every name is this run's own: nothing of another's is touched.
docker="$(command -v docker 2>/dev/null)" || docker=""
host_path() { if command -v cygpath > /dev/null 2>&1; then cygpath -m "$1"; else printf '%s' "$1"; fi; }
endpoint="" docker_why="no Docker answers on this machine"
if [ -n "$docker" ]; then
  if [ -n "$bound_here" ]; then
    endpoint="$(bounded_run 30 "$docker" context inspect --format '{{.Endpoints.docker.Host}}' 2>/dev/null)" || endpoint=""
  else
    docker_why="$unbounded" docker=""
  fi
  case "$endpoint" in
    ""|unix://*|npipe://*) ;;
    *) docker_why="Docker's current context names a daemon that is not this machine's own ($(shown "$endpoint"); only unix:// and npipe:// are taken, as the local bee's launcher takes them): switch to this machine's own context (docker context use default), then rehearse again"
       docker="" ;;
  esac
fi
dkcmd=()
if [ -n "$docker" ]; then
  mkdir -p "$scratch/docker-config"
  plugins="\"$(host_path "$HOME/.docker/cli-plugins")\""
  case "$docker" in */resources/bin/docker|*/resources/bin/docker.exe) plugins="$plugins, \"$(host_path "${docker%/bin/docker*}/cli-plugins")\"" ;; esac
  case "$plugins" in *\\*|*[[:cntrl:]]*) plugins="" ;; esac
  printf '{"cliPluginsExtraDirs": [%s]}\n' "$plugins" > "$scratch/docker-config/config.json"
  # (MSYS_…: Git Bash rewrites what looks like a path in a program's arguments, a place in the container too: never here,
  # where each place of this machine is given in the form Docker takes, host_path)
  dkcmd=(env MSYS_NO_PATHCONV=1 "MSYS2_ARG_CONV_EXCL=*" "DOCKER_CONFIG=$(host_path "$scratch/docker-config")")
  [ -z "$endpoint" ] || dkcmd+=("DOCKER_HOST=$endpoint")
  dkcmd+=("$docker")
fi
dk() { "${dkcmd[@]}" "$@"; }
docker_up=""
if [ -n "$docker" ]; then
  # (Linux containers alone, as local.sh holds them: a Docker of Windows containers runs no image of the hive's)
  ostype="$(bounded_run 60 "${dkcmd[@]}" info --format '{{.OSType}}' 2> /dev/null)" || ostype=""
  case "$ostype" in
    linux) docker_up=1 ;;
    "") ;;
    *) docker_why="Docker runs $(shown "$ostype") containers here: switch it to Linux containers, then rehearse again" ;;
  esac
fi
unique="$$-$(date +%s)-$RANDOM"
built="" builder="" running=""
leave() {
  [ -z "$running" ] || dk rm -f "$running" > /dev/null 2>&1
  [ -z "$built" ] || dk image rm -f "$built" > /dev/null 2>&1
  [ -z "$builder" ] || dk buildx rm "$builder" > /dev/null 2>&1
  running="" built="" builder=""
}
trap 'leave; rm -rf "$scratch"' EXIT
# (local.sh's GUARDED and GIT_VIEW, what the sandbox shows a command read-only: TestTheRehearsal holds each equal)
GUARDED="bee .claude .mcp.json .cursor .cursorrules .github AGENTS.md CLAUDE.md CLAUDE.local.md GEMINI.md .gemini .codex .windsurf \
.windsurfrules .clinerules .roo .continue .aider.conf.yml .aiderignore .vscode .idea .devcontainer .envrc hive .gitignore .gitattributes .gitmodules"
GIT_VIEW="HEAD refs packed-refs objects shallow index"
# (what the container runs: any failure of the check's own ends it with 1, so that 125 is Docker's word alone, and 124 the bound's)
HELD='sh -c "$1" || { echo "(it ended with $?)"; exit 1; }'
# check_the_tip: the project's check run on the hive's branch's tip, in the sandbox's image just built, as local.sh runs a
# bee's command (its user, bounds, /tmp, what it sees of .git, and the guarded names read-only, a link among them left
# out), in a clone of this run's own, whose files no setting of this machine's git changes.
check_the_tip() {
  local tree="$scratch/tip" user mounts name code=0
  local plain=("$git" -c core.hooksPath=/dev/null -c core.fsmonitor=false -c core.attributesFile=/dev/null -c core.autocrlf=false -c core.eol=lf)
  # (--no-hardlinks: a file of the clone's own .git is never this copy's, whose rights are opened below)
  if ! { bounded_run 600 "${plain[@]}" clone --quiet --no-checkout --no-hardlinks --no-recurse-submodules --template= "$clone" "$tree" \
         && bounded_run 600 "${plain[@]}" -C "$tree" checkout --quiet --detach "$local_B" && chmod -R a+rwX "$tree"; } > "$scratch/tip.err" 2>&1; then
    say CANNOT "worker-check: no copy of $branch's tip could be made ($(last_lines "$scratch/tip.err")): the project's check is not run here"
    return
  fi
  user="$(id -u):$(id -g)"
  [ "${user%%:*}" != 0 ] || user=65534:65534  # (the sandbox is never root)
  mounts=(--mount "type=bind,source=$(host_path "$tree"),target=/work")
  for name in $GUARDED; do
    [ -L "$tree/$name" ] || [ ! -e "$tree/$name" ] || mounts+=(--mount "type=bind,source=$(host_path "$tree/$name"),target=/work/$name,readonly")
  done
  mounts+=(--mount "type=tmpfs,target=/work/.git,tmpfs-size=67108864")
  for name in $GIT_VIEW; do
    [ ! -e "$tree/.git/$name" ] || mounts+=(--mount "type=bind,source=$(host_path "$tree/.git/$name"),target=/work/.git/$name,readonly")
  done
  echo "  (running the project's check on $branch's tip, in that image, with no network, as each bee runs it: 30 minutes at most)"
  running="hive-rehearse-check-$unique"
  bounded_run 1800 "${dkcmd[@]}" run --rm --init --read-only --cap-drop ALL --security-opt no-new-privileges --pids-limit 512 \
    --cpus 2 --memory 2g --memory-swap 2g --pull never --network none --user "$user" --name "$running" --entrypoint /bin/sh --no-healthcheck \
    -e HOME=/tmp/home -e LANG=C.UTF-8 --tmpfs /tmp:rw,exec,mode=1777,size=1g -w /work "${mounts[@]}" "$tag" -c "$HELD" hive-check "$worker_check" \
    2>&1 < /dev/null | tail -c 65536 > "$scratch/check"
  code="${PIPESTATUS[0]}"
  dk rm -f "$running" > /dev/null 2>&1
  running=""
  chmod -R u+rwX "$tree" 2> /dev/null  # (a folder the check closed would stay behind, as this run's folder is removed)
  case "$code" in
    0) say OK "worker-check: « $(shown "$worker_check") », which every bee runs before it submits, passes on $branch's tip in the sandbox's image" ;;
    125) say CANNOT "worker-check: docker could not run the project's check here ($(last_lines "$scratch/check")): it is not asked of the tip" ;;
    124) say CANNOT "worker-check: « $(shown "$worker_check") » did not end within the rehearsal's 30 minutes on $branch's tip, with 2 processors and 2 GB as a bee has (which waits for it on every task, three hours at most): whether it passes is not known here; a quicker check is worth writing" ;;
    *) say WRONG "worker-check: « $(shown "$worker_check") », which every bee runs before it submits, refuses $branch's tip in the sandbox's image ($(last_lines "$scratch/check" 4)): every bee would be told to change what is not its own; mend the check, or what it finds (it asks what any sound work holds, never a task's own gain)" ;;
  esac
}
if [ "$dockerfile" = ok ]; then
  if [ -z "$docker_up" ]; then
    say CANNOT "sandbox: $docker_why: the sandbox's image is not built here (the local bee builds it on the person's machine)"
  elif [ -z "$bound_here" ]; then
    say CANNOT "sandbox: $unbounded: the sandbox's image is not built here"
  else
    context="$scratch/sandbox"
    mkdir -p "$context"
    gitc archive --format=tar "$local_B" bee/sandbox 2> /dev/null | tar -x -C "$context" 2> /dev/null
    tag="hive-rehearse-sandbox:$unique"
    if [ ! -f "$context/bee/sandbox/Dockerfile" ]; then
      say CANNOT "sandbox: bee/sandbox could not be taken from $branch"
    elif ! bounded_run 300 "${dkcmd[@]}" buildx create --name "hive-rehearse-$unique" --driver docker-container --driver-opt memory=4g \
           --driver-opt memory-swap=4g --driver-opt cpu-period=100000 --driver-opt cpu-quota=200000 > "$scratch/builder" 2>&1; then
      say CANNOT "sandbox: no builder of the rehearsal's own could be made here (docker buildx create --driver docker-container, bounded: $(last_lines "$scratch/builder")): the image is not built here, never in Docker's default builder; it is built at the launch, on each bee's machine"
    else
      builder="hive-rehearse-$unique"
      echo "  (building the sandbox's image from bee/sandbox/Dockerfile, with network, in a builder of its own, as a bee's machine builds it: 30 minutes at most)"
      built="$tag" code=0
      bounded_run 1800 "${dkcmd[@]}" buildx build --builder "$builder" --load --quiet -t "$tag" "$(host_path "$context/bee/sandbox")" > "$scratch/build" 2>&1 || code=$?
      if [ "$code" -ne 0 ]; then
        # (a step of the recipe that failed, or an image it names that is not there, is the recipe's; anything else, this
        # machine's: Docker's builder missing, a build cut at its bound, the network gone, a registry that did not answer)
        if [ "$code" -ne 124 ] && ! grep -q -i -E 'Temporary failure in name resolution|Could not resolve|no such host|dial tcp|i/o timeout|TLS handshake timeout|connection refused|connection reset|50[234] (Bad Gateway|Service Unavailable|Gateway Time)|failed to do request|network is unreachable' "$scratch/build" \
          && grep -q -E 'failed to solve|returned a non-zero code|did not complete successfully|manifest unknown|not found: manifest|COPY failed|failed to compute cache key|dockerfile parse error|unknown instruction' "$scratch/build"; then
          say WRONG "sandbox: bee/sandbox/Dockerfile on $branch did not build ($(last_lines "$scratch/build")): mend it, as the local bee builds it on each bee's machine"
        else
          say CANNOT "sandbox: the sandbox's image could not be built on this machine ($( [ "$code" -eq 124 ] && echo "not done in 30 minutes" || last_lines "$scratch/build")): the programs in it are not asked here"
        fi
      else
        # (each group: one of its programs at least; sh runs the asking, every project's check being a sh script)
        running="hive-rehearse-$unique" code=0 image_ok=""
        # shellcheck disable=SC2086  # (one word each)
        said="$(bounded_run 120 "${dkcmd[@]}" run --rm --init --read-only --cap-drop ALL --security-opt no-new-privileges --pids-limit 512 \
          --cpus 2 --memory 2g --pull never --network none --user 65534:65534 --name "$running" --entrypoint "" "$tag" sh -c \
          'missing=""; for group do found=""; IFS="|"; for p in $group; do command -v "${p#+}" > /dev/null 2>&1 && found=1; done; unset IFS; [ -n "$found" ] || missing="$missing $group"; done; echo "missing:$missing"' \
          sh $programs 2>&1)" || code=$?
        dk rm -f "$running" > /dev/null 2>&1  # (gone already, --rm, unless its bound ended it first)
        running=""
        case "$code:$said" in
          124:*) say CANNOT "sandbox: the image did not answer within 2 minutes which programs it holds: they are not asked here" ;;
          12[67]:*"executable file not found"*|12[67]:*"no such file or directory"*) ;;  # (no sh in the image: the recipe's, below)
          12[5-9]:*|1[3-9][0-9]:*|2[0-9][0-9]:*)
            say CANNOT "sandbox: docker could not run the image here (docker run ended with $code: $(shown "$(printf '%s' "$said" | tail -n 2 | tr '\n' ' ')")): docker's own failure, not the recipe's; the programs in it are not asked here"
            code=handled ;;
        esac
        [ "$code" = handled ] || case "$code:$said" in
          124:*) ;;
          *missing:*)
            missing="$(printf '%s\n' "$said" | sed -n 's/^.*missing: *//p' | tail -n 1)"
            firm="" guessed=""
            for group in $missing; do
              words="$(printf '%s' "$group" | sed 's/^+//; s/|/ or /g')"
              case "$group" in "+"*) guessed="$guessed${guessed:+, }$words" ;; *) firm="$firm${firm:+, }$words" ;; esac
            done
            [ -n "$firm" ] || image_ok=1
            [ -z "$firm" ] || say WRONG "sandbox: the image of bee/sandbox/Dockerfile holds no $firm, which the project's check, its needs or its tasks' files ask: install it in the Dockerfile (a bee runs every command of the project's in that image, with no network)"
            [ -z "$guessed" ] || say NOTE "sandbox: the image holds no $guessed, which the check's script only probes for, or the tasks' files suggest by their suffix: where the bees need it, install it in the Dockerfile"
            [ -n "$firm$guessed" ] || say OK "sandbox: bee/sandbox/Dockerfile builds, and its image holds what the check and the tasks ask:$(printf ' %s' $programs | sed 's/ +/ /g')"
            [ -z "$guessed" ] || [ -n "$firm" ] || say OK "sandbox: bee/sandbox/Dockerfile builds, and its image holds what the check and its needs ask" ;;
          *) say WRONG "sandbox: the image of bee/sandbox/Dockerfile runs no sh as a user of no rights ($(shown "$(printf '%s' "$said" | tail -n 2 | tr '\n' ' ')")): every project's check is a sh script; give it a shell" ;;
        esac
        [ -z "$image_ok" ] || [ -z "$worker_check" ] || check_the_tip
      fi
    fi
    leave
  fi
fi

# ---- the judge on the tip, and fake candidates: hive.py measure --times 1 --fakes -------------------------------------------
# (measure itself tries a mount first, as root or through sudo that asks no password, and stops before judging where it
# cannot: that stop is a CANNOT here, and no rule of sudo is ever written for a rehearsal)
not_here="the launch's wait for the judge check is then the judge's first run, and a failure there is mended by a pull request"
if [ -z "$python" ] || [ -z "$linux" ]; then
  say CANNOT "judge: the judge runs on Linux alone, with Python 3 and Docker: it is not run here; $not_here"
elif [ -z "$docker_up" ]; then
  say CANNOT "judge: $docker_why: the judge is not run here; $not_here"
elif [ -z "$bound_here" ]; then
  say CANNOT "judge: $unbounded: the judge is not run here; $not_here"
elif [ "$kind" = common ] && [ -z "$plugin_here" ]; then
  say CANNOT "judge: the common judge loads the project's plug-in (bee/judge/project.py) in its own process, on this machine: once the architect has read it (the guide, section 5), rehearse again with --plugin-runs-here; $not_here"
elif ! make_view; then
  say CANNOT "judge: no throwaway clone of the clone could be made: $(last_lines "$scratch/view.err")"
else
  judged="$("$git" -C "$here" rev-parse --verify --quiet HEAD 2>/dev/null)" || judged=""
  if [ "$judged" != "$pin" ]; then
    say NOTE "judge: judged here with the hive of $(shown "$here")${judged:+ at ${judged:0:12}}, where the launch's check judges with the hive at ${pin:0:12}: a judge changed between the two may answer otherwise"
  fi
  echo "  (judging $branch's tip once, then fake candidates for each of the first ten open tasks, as the run judges them; past an hour of these, no other task's are begun: four hours at most in all, most often well under one)"
  code=0
  bounded_run 14400 "$python" -I -B "$here/hive.py" measure --project "$project" --repo "$view" --times 1 --fakes ${plugin_here:+--plugin-runs-here} \
    > "$scratch/measure" 2> "$scratch/measure.err" < /dev/null || code=$?
  if [ "$code" -eq 2 ] && grep -q "needs root, or sudo that asks no password" "$scratch/measure.err"; then
    say CANNOT "judge: the judge mounts memory file systems, as root or through sudo that asks no password, and neither works here: it is not run here (no rule of sudo is written for a rehearsal); $not_here"
  else
    faults=0 told=0
    while IFS= read -r line; do
      [ "$line" != DECIDE ] || break
      word="${line%% *}" rest="${line#* }"
      case "$word" in
        OK|NOTE) told=$((told + 1)); say "$word" "judge/$rest" ;;
        CANNOT) say "$word" "judge/$rest" ;;
        WRONG|MISSING) faults=$((faults + 1)); say WRONG "judge/$rest" ;;
      esac
    done < "$scratch/measure"
    if [ "$code" -eq 124 ]; then
      say CANNOT "judge: measure did not end within four hours here: the lines it had said by then count, the rest of the judge is not read here; $not_here"
    elif [ "$code" -eq 2 ]; then
      say WRONG "judge: measure could not judge the tip: $(last_lines "$scratch/measure.err")"
    elif [ "$code" -ne 0 ] && { [ "$code" -ne 1 ] || [ "$faults" -eq 0 ]; }; then
      say WRONG "judge: measure ended with $code: $(last_lines "$scratch/measure.err")"
    elif [ "$told" -eq 0 ]; then
      say WRONG "judge: measure said no OK and no NOTE ($(last_lines "$scratch/measure.err")): what it judged is no judgement"
    fi
    say NOTE "judge: the known failure is not laid over the tip here (the judge check does it on GitHub), and its DECIDE lines (the bounds) are section 5's"
  fi
fi

finish
