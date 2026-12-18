"""The proof judge's runner (docs/proof-judge.md): a candidate's one file judged by the two programs and a
second kernel, each in a fresh container of the judge's image.

    python3 run.py <image> <workspace> <candidate.lean> <statement> <module>...

The workspace is the judge's own folder, built from the judged tip and never written by a candidate: `bin/bee_compile`
and `bin/bee_verify`, `allowed-kinds.txt`, and `lib/`, the project's compiled modules (the search path). It is mounted
read-only in every container.

1. **The first step** (bee_compile) reads the candidate's file and writes its compiled module, `Candidate.olean`, in a
   folder of its own. It gives no verdict: what it prints counts only when it refuses.
2. **Between the two**, only that one file crosses, by a fixed name, a regular file under a bound of size; anything
   else the first step left (another file, a link, a folder) is the judge's failure.
3. **The second step** (bee_verify), in a new container, reads that file from a read-only folder holding it alone and
   gives the verdict: refused on its exit code 1 with a last line `REFUSED`; on its exit code 0 with a last line
   `ACCEPTED`, accepted only if the third step agrees.
4. **The third step**, a second kernel (KERNEL, below), in a new container with that same folder: the solution exported
   by Lean's exporter and checked again by nanoda, a type checker written apart from Lean's kernel. A disagreement is
   the judge's failure.

Prints one line of JSON, `{"verdict", "step", "reason", "seconds"}` (the seconds each step that ran took, which no verdict
depends on), and exits with the verdict's code:
- 0 `accepted`;
- 1 `refused` (the candidate's file, by one of the first two steps' reasons);
- 2 `failed`, the judge's own failure, which says nothing of the proof (any other ending of a step, the second kernel's
  disagreement, and Docker's own failures);
- 3 `limit`, the file's proof past one of the judge's bounds: a step stopped at its time bound twice (it is run once
  more, one step per judgement at most: a busy machine can stop an honest step near its bound once) or at its memory
  bound, or whose stack
  overflowed (Lean's or the second kernel's own words for it, on its error output), or a compiled module or the third
  step's export over its bound (written whole, or stopped by the full memory file system it is written in).

A limit is kept apart from both here, since this runner cannot tell a candidate's file from the kind's canary: the proof
kind refuses a candidate for it (proof.py, docs/proof-judge.md section 4: the bounds are the project's published ones, the
canary shows the machine runs every step within them), and takes the canary's for the machine's failure. Any other crash
of a step stays the judge's failure: a defect of the registry's programs is no candidate's doing. Run as a user that can
run Docker; no network is given to either step.
"""

import errno
import json
import os
import re
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # tools/judge: the common judge's launcher
from container import GRACE, Docker, mount_point, open_folder  # noqa: E402
from reading import JudgeError, MachineFailure, Refusal, clean  # noqa: E402

MODULE = "Candidate"  # the candidate's module name, the runner's and never the candidate's choice
NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_']*(\.[A-Za-z_][A-Za-z0-9_']*)*")
SOURCE_MAX = 1 << 20  # bytes of the candidate's file
OLEAN_MAX = 64 << 20  # bytes of the compiled module that crosses between the two steps
# Bytes of the third step's export, written in a memory file system of its own of this size and a mebibyte more: below the
# size every container may write in a file (container.Docker.BOUNDS, 256 MiB), so that the file system fills first. Its
# pages count in the step's memory.
EXPORT_MAX = 192 << 20
SECONDS = 600  # each step's time bound
MEMORY = "4g"  # each step's memory bound
PIDS = 256  # Lean's threads count as processes
VERDICTS = {"accepted": 0, "refused": 1, "failed": 2, "limit": 3}
# The third step, the second kernel: the solution and all it rests on exported by Lean's own exporter (lean4export, in the
# release), then checked again by nanoda, a type checker written apart from Lean's kernel (in Rust, shipped in the
# release), with the three axioms alone. The export goes to a memory file system of its own first (/export, EXPORT_MAX
# bytes and a mebibyte more: an export past EXPORT_MAX is a limit, the file's): a failed export never feeds the checker a
# part of itself. The exporter ends with 0 even where it panics (a constant not found: it then exports
# nothing, which the checker passes), so the export must leave no error and end with a theorem, the solution, dumped
# after all it rests on.
KERNEL = ('export LEAN_PATH=/workspace/lib:/crossed; '
          'leanexport Candidate -- "$1" > /export/export.ndjson 2> /tmp/export.err || { echo "EXPORT-FAILED $?"; exit 3; }; '
          'if [ -s /tmp/export.err ]; then echo "EXPORT-FAILED $(head -c 160 /tmp/export.err | tr -c "[:print:]" " ")"; exit 3; fi; '
          'tail -n 1 /export/export.ndjson | grep -q \'^{"thm":\' || { echo "EXPORT-FAILED it does not end with the solution"; exit 3; }; '
          'n=$(tail -n 1 /export/export.ndjson | sed -n \'s/.*"name":\\([0-9][0-9]*\\).*/\\1/p\'); '
          'grep -q "^{\\"in\\":$n,\\"str\\":{\\"pre\\":[0-9][0-9]*,\\"str\\":\\"solution\\"}}$" /export/export.ndjson '
          '|| { echo "EXPORT-FAILED its last theorem is not named solution"; exit 3; }; '
          'exec nanoda_bin /settings/nanoda.json < /export/export.ndjson')
NANODA = {"use_stdin": True, "permitted_axioms": ["propext", "Classical.choice", "Quot.sound"],
          "unpermitted_axiom_hard_error": False, "nat_extension": True, "string_extension": True, "print_success_message": True}
CHECKED = re.compile(rb"^Checked [0-9]+ declarations with no typechecker errors", re.M)
# A step whose stack overflowed, in its own words: Lean's runtime (« Stack overflow detected. Aborting. ») or Rust's, for the
# second kernel (« thread 'main' has overflowed its stack »), each then aborting. Only a step that did not end with 0 or 1.
STACK = re.compile(rb"Stack overflow detected|has overflowed its stack")
# A step's memory, in the kernel's own count. Docker's record of a container the kernel ended for its memory (OOMKilled)
# comes from an event Docker receives apart from the container's end, and was seen missing once on a hosted runner (a
# step ended 137 in 0.2 s under a bound of 128 MiB, called the judge's failure): a candidate's file past its memory would
# then cost it nothing. So each step's container has the judge's shell as its first process (WATCH), which the step's
# processes cannot stop (the first process of its own namespace, which the kernel gives no signal it does not catch; those it
# catches do nothing, and run only once the step has ended) and which starts no other process after the step: once
# the step has ended, it ends what the step left, then writes as the last line of its error output (a line feed first,
# so that a line the step left open never joins it) what its control group's memory.events (cgroup v2) counts: « oom »,
# the times the group reached its own memory bound and the kernel had to end a process of it for that (never a host short
# of memory as a whole: that is counted in « oom_kill » alone), and « oom_kill ». A step whose group counts an « oom »
# and that did not end with 0 was stopped at its memory bound (as Docker's record, which still counts too, whatever the
# code); a line a step writes itself can only come before the judge's, and could only refuse it. Without the file
# (cgroup v1), « - »: Docker's record alone. (Containers have a control group namespace of their own, container.ISOLATION: the file is the step's group's.)
WATCH = ('trap : HUP INT QUIT ABRT USR1 USR2 PIPE ALRM TERM; "$@"; c=$?; kill -9 -1 2>/dev/null; o=-; k=-; f=/sys/fs/cgroup/memory.events; '
         'if [ -r $f ]; then while read -r w n; do case $w in oom) o=$n;; oom_kill) k=$n;; esac; done < $f; fi; '
         'printf "\\nBEE-MEMORY oom %s oom_kill %s\\n" "$o" "$k" >&2; exit $c')
COUNTED = re.compile(r"BEE-MEMORY oom ([0-9]+|-) oom_kill ([0-9]+|-)")
# A step that ends with no line of the judge's: WATCH, its container's first process, was ended before it could write one,
# and only the kernel ends it so (SIGKILL, exit 137: no process of its own namespace can). The kernel's memory killer
# takes it when it is the group's likeliest victim, which a step's process of the same user can make it (its
# oom_score_adj raised, the group's memory filled with what no process holds, a tmpfs file): a limit, never the free
# failure. (A container a host or the hive itself kills ends so too, the judge then stopped or its machine failing.)
KILLED = 137


def verdict(word, step, reason):
    return {"verdict": word, "step": step, "reason": clean(reason, 500)}


def last_line(data):
    """The last line that is not blank, lines cut at line feeds alone (the programs' own ends of line): a separator
    Python also splits at (U+2028, a form feed…) inside a message stays in its line."""
    lines = [x.strip(" \t\r") for x in data.decode("utf-8", "replace").split("\n") if x.strip(" \t\r")]
    return lines[-1] if lines else ""


TIME_BOUND = "stopped at its time bound"


def step(docker, command, mounts, seconds, took=None, name=None, again=None, spare=None):
    """One step in its container: (ran, None), or (None, a verdict « limit ») where it was stopped at a bound. A step
    stopped at its time bound is run once more (`again()` first, which gives back what it wrote), and is a limit only if
    it is stopped there again: a busy machine can stop an honest step near its bound once, which a candidate is not
    refused for. One step of a judgement at most is run once more (`spare`: {"runs": n}, shared by its steps), so that
    the judgement keeps within the budget the kind counts (proof.budget). Memory, stack and size limits are a property of the file, not of the machine's load: no second run.
    Docker's own failure (MachineFailure) goes to the caller. The seconds the step took, its runs added, on this
    machine's clock and with its containers' start and end, go to took[name] (hive.py measure reads them: no verdict
    depends on them)."""
    ran, limit = once(docker, command, mounts, seconds, took, name)
    if limit and limit.startswith(TIME_BOUND) and spare is not None and spare["runs"] > 0:
        spare["runs"] -= 1
        if again is not None:
            again()
        ran, limit = once(docker, command, mounts, seconds, took, name)
        if limit and limit.startswith(TIME_BOUND):
            limit += ", twice"
    return ran, limit


def once(docker, command, mounts, seconds, took, name):
    """One run of a step (step)."""
    start = time.monotonic()
    try:
        ran = docker.launch(["sh", "-c", WATCH, "watch", "timeout", "-s", "KILL", str(seconds + GRACE)] + command, mounts, pids=PIDS,
                            timeout_seconds=seconds)
    except MachineFailure:
        raise
    except Refusal:  # Docker.launch's word for a container that ran and was stopped at its time
        return None, f"{TIME_BOUND} ({seconds} s)"
    finally:
        if took is not None:
            took[name] = round(took.get(name, 0) + time.monotonic() - start, 1)
    if ran.oom_killed or at_its_memory_bound(ran):
        return None, "stopped at its memory bound"
    if ran.returncode == KILLED and not COUNTED.fullmatch(last_line(ran.stderr or b"")):
        return None, f"stopped at its memory bound (the judge's own first process killed: exit {KILLED}, no line of its own)"
    if ran.returncode not in (0, 1) and STACK.search(ran.stderr or b""):
        return None, f"its stack overflowed (exit {ran.returncode})"
    return ran, None


def at_its_memory_bound(ran):
    """Whether a step that did not succeed (its code not 0) was stopped at its memory bound, as the judge's last line on its
    error output (WATCH) says its control group counted: a step whose group reached its bound and that still ended with 0
    (a helper of its ended for memory, not the step) keeps its own verdict."""
    counted = COUNTED.fullmatch(last_line(ran.stderr or b""))
    return ran.returncode != 0 and bool(counted) and counted.group(1) not in ("-", "0")


def ended(ran, said):
    """A step's ending that is the judge's failure, in words: its code and its last line; for a step ended by a signal
    (a code past 128), what its control group counted of its memory too (WATCH), for whoever reads the failure."""
    counted = COUNTED.fullmatch(last_line(ran.stderr or b"")) if ran.returncode > 128 else None
    return f"exit {ran.returncode}: {said}" + (f" (its memory: oom {counted.group(1)}, oom_kill {counted.group(2)})" if counted else "")


def emptied(folder):
    """The first step's folder emptied before it runs once more (what its first run left, no link followed)."""
    for name in os.listdir(folder):
        path = os.path.join(folder, name)
        if os.path.isdir(path) and not os.path.islink(path):
            shutil.rmtree(path)
        else:
            os.unlink(path)


def written(folder):
    """The bytes of the regular files the first step left in its folder, no link followed."""
    total = 0
    for name in os.listdir(folder):
        info = os.lstat(os.path.join(folder, name))
        total += info.st_size if stat.S_ISREG(info.st_mode) else 0
    return total


def over_its_bound(said, folder, olean_max):
    """True where the first step could not write its module and its folder could have held one of the bound: Lean's own
    words that the write of /compiled/Candidate.olean failed (it sizes the file first, and leaves nothing when that fails),
    and the folder, after the step, empty, writable and with room for olean_max bytes. A folder that could not have held
    one (the machine's doing) is never the candidate's."""
    if not said.startswith(f"JUDGE-FAILED failed to write '/compiled/{MODULE}.olean'"):
        return False
    try:
        room = os.statvfs(folder)
        return not os.listdir(folder) and os.access(folder, os.W_OK) and room.f_bavail * room.f_frsize >= olean_max
    except OSError:
        return False


def read_candidate(candidate):
    """The candidate's file, read through no link and only if regular, at most SOURCE_MAX + 1 bytes; None where it is a
    link, a folder or a special file (the candidate's own doing: a refusal). A file that is not there, or that the host
    cannot open, is the caller's error."""
    try:
        fd = os.open(candidate, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError as e:
        if e.errno == errno.ELOOP:  # (O_NOFOLLOW's word for a link)
            return None
        raise JudgeError(f"the candidate's file cannot be opened: {e}") from None
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            return None
        data = b""
        while len(data) <= SOURCE_MAX:
            block = os.read(fd, SOURCE_MAX + 1 - len(data))
            if not block:
                break
            data += block
        return data
    finally:
        os.close(fd)


def unmount(folder):
    """A step's tmpfs (the first step's, or the export's) unmounted; where that fails, detached (umount -l) and the
    failure said: never left behind silently."""
    try:
        mount_point("umount", folder, timeout=60)
    except (JudgeError, OSError, subprocess.SubprocessError) as e:
        mount_point("umount", "-l", folder, timeout=60)
        raise MachineFailure(f"the tmpfs {folder} could not be unmounted at once (detached): {e}") from None


def check_workspace(workspace):
    for path in ("bin/bee_compile", "bin/bee_verify", "allowed-kinds.txt", "lib"):
        if not os.path.exists(os.path.join(workspace, path)):
            raise JudgeError(f"the workspace has no {path}")


def judge(image, workspace, candidate, statement, modules, seconds=SECONDS, memory=MEMORY, olean_max=OLEAN_MAX, tmpfs=True,
          export_max=EXPORT_MAX):
    """judged's verdict, with the seconds each step that ran took (« seconds »: {step: seconds}), which no verdict depends on."""
    took = {}
    return {**judged(image, workspace, candidate, statement, modules, seconds, memory, olean_max, tmpfs, took, export_max), "seconds": took}


def judged(image, workspace, candidate, statement, modules, seconds, memory, olean_max, tmpfs, took, export_max=EXPORT_MAX):
    """The verdict on one candidate file, as a dict (see the module's text). Raises JudgeError on a wrong configuration or
    where the host cannot mount. The first step writes in a tmpfs of its own, bounded in size and in files, mounted on the
    host as root or through sudo -n as the common judge's executions are (container.mount_point), and unmounted after:
    nothing it writes reaches the host's disk or outlives the judgement; the third step writes its export in one of its own
    the same way (export_max bytes and a mebibyte more). `tmpfs` False (tests on a host that cannot
    mount) writes in a plain folder instead."""
    if not NAME.fullmatch(statement) or not modules or not all(NAME.fullmatch(m) for m in modules):
        raise JudgeError("a statement and modules must be Lean names")
    if any(m == MODULE or m.startswith(MODULE + ".") for m in modules + [statement]):
        raise JudgeError(f"the name {MODULE} is the candidate's module: no project module or statement may take it")
    workspace = os.path.abspath(workspace)
    check_workspace(workspace)
    docker = Docker(image, memory=memory)
    with tempfile.TemporaryDirectory(prefix="bee-proof-", ignore_cleanup_errors=True) as work:  # (what a step wrote is its user's)
        source, compiled, crossed, settings, exported = (os.path.join(work, n) for n in ("source", "compiled", "crossed", "settings", "exported"))
        os.makedirs(source)
        data = read_candidate(candidate)
        if data is None:
            return verdict("refused", "input", "not a regular file (a link, a folder or a special file)")
        if len(data) > SOURCE_MAX:
            return verdict("refused", "input", f"a file over {SOURCE_MAX} bytes")
        with open(os.path.join(source, MODULE + ".lean"), "wb") as f:
            f.write(data)
        os.chmod(source, 0o555)
        open_folder(compiled)
        if tmpfs:
            mount_point("mount", "-t", "tmpfs", "-o", f"size={olean_max + (1 << 20)},nr_inodes=16,mode=0777,nosuid,nodev,noexec",
                        "tmpfs", compiled, timeout=60)
        lean_path, spare = ["env", "LEAN_PATH=/workspace/lib"], {"runs": 1}  # (one step of the three run once more at most)
        mounted = []  # (the export's tmpfs, once mounted)
        try:
            ran, limit = step(docker, lean_path + ["/workspace/bin/bee_compile", "/workspace/allowed-kinds.txt",
                                                    f"/source/{MODULE}.lean", MODULE, f"/compiled/{MODULE}.olean"] + modules,
                              [(workspace, "/workspace", True), (source, "/source", True), (compiled, "/compiled", False)], seconds, took, "compile",
                              again=lambda: emptied(compiled), spare=spare)
            if limit:
                return verdict("limit", "compile", limit)
            said = last_line(ran.stdout)
            if ran.returncode == 1 and said.startswith("REFUSED "):
                return verdict("refused", "compile", said)
            if ran.returncode != 0 and (written(compiled) > olean_max or over_its_bound(said, compiled, olean_max)):
                return verdict("limit", "compile", f"its compiled module is over {olean_max} bytes")  # (stopped by the full tmpfs)
            if ran.returncode != 0:
                return verdict("failed", "compile", ended(ran, said))
            names = sorted(os.listdir(compiled))
            if names != [MODULE + ".olean"]:
                return verdict("failed", "compile", f"the first step left {len(names)} entries, not its one module")
            info = os.lstat(os.path.join(compiled, names[0]))
            if not stat.S_ISREG(info.st_mode):
                return verdict("failed", "compile", "the first step's module is not a regular file")
            if info.st_size > olean_max:
                return verdict("limit", "compile", f"its compiled module is over {olean_max} bytes")
            os.makedirs(crossed)
            shutil.copyfile(os.path.join(compiled, names[0]), os.path.join(crossed, names[0]))
            os.chmod(os.path.join(crossed, names[0]), 0o444)
            os.chmod(crossed, 0o555)
            ran, limit = step(docker, lean_path + ["/workspace/bin/bee_verify", f"/crossed/{MODULE}.olean", statement] + modules,
                              [(workspace, "/workspace", True), (crossed, "/crossed", True)], seconds, took, "verify", spare=spare)
            if limit:
                return verdict("limit", "verify", limit)
            said = last_line(ran.stdout)
            if ran.returncode == 1 and said.startswith("REFUSED "):
                return verdict("refused", "verify", said)
            if not (ran.returncode == 0 and said.startswith("ACCEPTED ")):
                return verdict("failed", "verify", ended(ran, said))
            accepted = said
            os.makedirs(settings)
            with open(os.path.join(settings, "nanoda.json"), "w", encoding="utf-8") as f:
                json.dump(NANODA, f)
            os.chmod(os.path.join(settings, "nanoda.json"), 0o444)
            os.chmod(settings, 0o555)
            open_folder(exported)
            if tmpfs:
                mount_point("mount", "-t", "tmpfs", "-o", f"size={export_max + (1 << 20)},nr_inodes=16,mode=0777,nosuid,nodev,noexec",
                            "tmpfs", exported, timeout=60)
                mounted.append(exported)
            ran, limit = step(docker, ["sh", "-c", KERNEL, "kernel", f"{statement}.solution"],
                              [(workspace, "/workspace", True), (crossed, "/crossed", True), (settings, "/settings", True),
                               (exported, "/export", False)], seconds, took, "kernel", spare=spare)
            if limit:
                return verdict("limit", "kernel", limit)
            if written(exported) > export_max:  # (stopped by its full tmpfs, or written whole: whatever the step then said)
                return verdict("limit", "kernel", f"its export is over {export_max} bytes")
            if ran.returncode == 0 and CHECKED.search(ran.stdout):
                return verdict("accepted", "verify", accepted)
            return verdict("failed", "kernel", "the second kernel does not agree: " + ended(ran, last_line(ran.stdout)))
        except MachineFailure as e:
            return verdict("failed", "machine", str(e))
        finally:
            try:
                for folder in (source, crossed, settings):
                    if os.path.isdir(folder):
                        os.chmod(folder, 0o755)
            finally:
                try:
                    if tmpfs:
                        unmount(compiled)
                finally:
                    for folder in mounted:
                        unmount(folder)


def main(argv):
    if len(argv) < 5:
        print(__doc__.strip().splitlines()[3].strip(), file=sys.stderr)
        return 2
    image, workspace, candidate, statement, *modules = argv

    def stopped(number, frame):  # a SIGTERM (the hive's judge-process killer) unwinds like an interruption: the tmpfs goes
        raise SystemExit(f"signal {number}")

    signal.signal(signal.SIGTERM, stopped)
    try:
        result = judge(image, workspace, candidate, statement, modules)
    except MachineFailure as e:
        result = verdict("failed", "machine", str(e))
    except JudgeError as e:
        result = verdict("failed", "configuration", str(e))
    except BaseException as e:  # (Docker missing, a file the host cannot read, an interruption): never the code of a refusal
        result = verdict("failed", "runner", f"{type(e).__name__}: {e}")
    print(json.dumps(result, ensure_ascii=True))
    return VERDICTS[result["verdict"]]


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
