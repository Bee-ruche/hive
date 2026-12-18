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
#     whether it holds the programs the tasks need;
#   - the judge on the tip and fake candidates refused: hive.py measure --times 1 --fakes, on the throwaway clone, where
#     this machine can run the judge (Linux, Docker, root or sudo with no password; for a common judge,
#     --plugin-runs-here, the architect's to give: its plug-in runs in the judge's own process).
# It ends with « REHEARSAL green » (exit 0) when no line is WRONG, else « REHEARSAL not green: N to mend » (exit 1). A
# CANNOT is no fault: each says what is not read on this machine, and the launch reads it in its place.
# The project's code runs only in containers: the judge's (measure), and the sandbox's image (its build has the network,
# as the local bee's has; the program check has none). tools/hive/test_hive.py (TestTheRehearsal) holds it.

finish() {
  if [ "$wrongs" -eq 0 ]; then
    if [ "$cannots" -eq 0 ]; then echo "REHEARSAL green"; else echo "REHEARSAL green ($cannots CANNOT: not read on this machine, each said above)"; fi
    exit 0
  fi
  echo "REHEARSAL not green: $wrongs to mend"
  exit 1
}
last_lines() { shown "$(tail -n "${2:-3}" "$1" 2>/dev/null | tr '\n' ' ')"; }
bounded_run() {  # <seconds> <command...>: the command, ended after that long where this machine has timeout
  local seconds="$1"; shift
  if command -v timeout > /dev/null 2>&1; then timeout "$seconds" "$@"; else "$@"; fi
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
  if said_pin="$(api --method GET "repos/Bee-ruche/hive/compare/$pin...main" --jq .status)"; then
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
    say OK "github-repo: $project is not on GitHub yet: the launch makes it, public, under $login's gh"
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
kind="" dockerfile="" programs=""
if [ -z "$python" ]; then
  say CANNOT "files: no Python 3 on this machine: hive/project.json, the workflows, the judge check and the sandbox's recipe are not read here (they are in WSL, or in a Linux container with the clone)"
elif ! "$python" -I -B "$here/rehearse.py" read --repo "$clone" --project "$project" --published "$published" --published-commit "$local_P" \
       --branch "$branch" --hive-commit "$local_B" --check "$check" --pin "$pin" > "$scratch/read" 2> "$scratch/read.err"; then
  say CANNOT "files: rehearse.py could not read the clone: $(last_lines "$scratch/read.err")"
else
  while IFS= read -r line; do
    word="${line%% *}" rest="${line#* }"
    case "$word" in
      FACT)
        case "$rest" in
          "kind "*) kind="${rest#kind }" ;;
          "dockerfile "*) dockerfile="${rest#dockerfile }" ;;
          "program "*) programs="$programs ${rest#program }" ;;
        esac ;;
      OK|WRONG|CANNOT|NOTE) say "$word" "$rest" ;;
    esac
  done < "$scratch/read"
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
elif ! make_view; then
  say CANNOT "doctor: no throwaway clone of the clone could be made: $(last_lines "$scratch/view.err")"
else
  code=0
  "$python" -I -B "$here/hive.py" doctor --project "$project" --repo "$view" > "$scratch/doctor" 2> "$scratch/doctor.err" || code=$?
  if [ "$code" -eq 2 ]; then
    say WRONG "doctor: it could not read the project: $(last_lines "$scratch/doctor.err")"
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
    say "$summary" "doctor: $d_oks OK, $d_notes NOTE, $d_cannots CANNOT (the repository's settings are read once it is on GitHub), $faults to mend above; its NOTE and DECIDE lines are read with the architect (hive.py doctor)"
  fi
fi

# ---- the sandbox's image: built, then asked, with no network, for the programs the tasks need -----------------------------
docker="$(command -v docker 2>/dev/null)" || docker=""
docker_up=""
[ -n "$docker" ] && "$docker" info > /dev/null 2>&1 && docker_up=1
if [ "$dockerfile" = ok ]; then
  if [ -z "$docker_up" ]; then
    say CANNOT "sandbox: no Docker answers on this machine: the sandbox's image is not built here (the local bee builds it on the person's machine)"
  else
    context="$scratch/sandbox"
    mkdir -p "$context" "$scratch/docker-config"
    gitc archive --format=tar "$local_B" bee/sandbox 2> /dev/null | tar -x -C "$context" 2> /dev/null
    tag="hive-rehearse-sandbox:$(printf '%s' "$project" | tr 'A-Z' 'a-z' | cksum | cut -d ' ' -f 1)"
    if [ ! -f "$context/bee/sandbox/Dockerfile" ]; then
      say CANNOT "sandbox: bee/sandbox could not be taken from $branch"
    elif ! bounded_run 1800 env DOCKER_CONFIG="$scratch/docker-config" "$docker" build --quiet -t "$tag" "$context/bee/sandbox" > "$scratch/build" 2>&1; then
      say WRONG "sandbox: bee/sandbox/Dockerfile on $branch did not build ($(last_lines "$scratch/build")): mend it, as the local bee builds it on each bee's machine"
    else
      # (each group: one of its programs at least; sh runs the asking, every project's check being a sh script)
      # shellcheck disable=SC2086  # (one word each)
      said="$(bounded_run 120 "$docker" run --rm --network none --pull never --user 65534:65534 --entrypoint "" "$tag" sh -c \
        'missing=""; for group do found=""; IFS="|"; for p in $group; do command -v "$p" > /dev/null 2>&1 && found=1; done; unset IFS; [ -n "$found" ] || missing="$missing $group"; done; echo "missing:$missing"' \
        sh $programs 2>&1)"
      case "$said" in
        *missing:*)
          missing="$(printf '%s\n' "$said" | sed -n 's/^.*missing: *//p' | tail -n 1)"
          if [ -n "$missing" ]; then
            say WRONG "sandbox: the image of bee/sandbox/Dockerfile holds no$(for group in $missing; do printf ' %s,' "$(printf '%s' "$group" | sed 's/|/ or /g')"; done | sed 's/,$//'), which the project's check or its tasks' files ask: install it in the Dockerfile (a bee runs every command of the project's in that image, with no network)"
          else
            say OK "sandbox: bee/sandbox/Dockerfile builds, and its image holds what the check and the tasks ask:${programs:- nothing named}"
          fi ;;
        *) say WRONG "sandbox: the image of bee/sandbox/Dockerfile runs no sh as a user of no rights ($(shown "$(printf '%s' "$said" | tail -n 2 | tr '\n' ' ')")): every project's check is a sh script; give it a shell" ;;
      esac
    fi
    "$docker" image rm -f "$tag" > /dev/null 2>&1 || :
  fi
fi

# ---- the judge on the tip, and fake candidates: hive.py measure --times 1 --fakes -------------------------------------------
not_here="the launch's wait for the judge check is then the judge's first run, and a failure there is mended by a pull request"
if [ -z "$python" ] || [ -z "$linux" ]; then
  say CANNOT "judge: the judge runs on Linux alone, with Python 3 and Docker: it is not run here; $not_here"
elif [ -z "$docker_up" ]; then
  say CANNOT "judge: no Docker answers on this machine: the judge is not run here; $not_here"
elif [ "$(id -u 2>/dev/null)" != 0 ] && ! sudo -n true > /dev/null 2>&1; then
  say CANNOT "judge: the judge mounts memory file systems, as root or through sudo with no password, and neither is here: it is not run here (no rule of sudo is written for a rehearsal); $not_here"
elif [ "$kind" = common ] && [ -z "$plugin_here" ]; then
  say CANNOT "judge: the common judge loads the project's plug-in (bee/judge/project.py) in its own process, on this machine: once the architect has read it (the guide, section 5), rehearse again with --plugin-runs-here; $not_here"
elif ! make_view; then
  say CANNOT "judge: no throwaway clone of the clone could be made: $(last_lines "$scratch/view.err")"
else
  judged="$("$git" -C "$here" rev-parse --verify --quiet HEAD 2>/dev/null)" || judged=""
  if [ "$judged" != "$pin" ]; then
    say NOTE "judge: judged here with the hive of $(shown "$here")${judged:+ at ${judged:0:12}}, where the launch's check judges with the hive at ${pin:0:12}: a judge changed between the two may answer otherwise"
  fi
  code=0
  "$python" -I -B "$here/hive.py" measure --project "$project" --repo "$view" --times 1 --fakes ${plugin_here:+--plugin-runs-here} \
    > "$scratch/measure" 2> "$scratch/measure.err" < /dev/null || code=$?
  faults=0
  while IFS= read -r line; do
    [ "$line" != DECIDE ] || break
    word="${line%% *}" rest="${line#* }"
    case "$word" in
      OK|NOTE|CANNOT) say "$word" "judge/$rest" ;;
      WRONG|MISSING) faults=$((faults + 1)); say WRONG "judge/$rest" ;;
    esac
  done < "$scratch/measure"
  if [ "$code" -eq 2 ]; then
    say WRONG "judge: measure could not judge the tip: $(last_lines "$scratch/measure.err")"
  elif [ "$code" -ne 0 ] && [ "$faults" -eq 0 ]; then
    say WRONG "judge: measure ended with $code: $(last_lines "$scratch/measure.err")"
  fi
  say NOTE "judge: the known failure is not laid over the tip here (the judge check does it on GitHub), and its DECIDE lines (the bounds) are section 5's"
fi

finish
