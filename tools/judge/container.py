"""Bee's common judge: image, isolated containers and execution under the chrono launcher.

Every execution of code from the PR goes through `Docker.launch`: no network, a read-only file
system, no capability, no privilege escalation, user 65534, a non-executable /tmp, a bounded
number of processes and memory. The container sees only what is mounted for it.
"""

import contextlib
import hashlib
import json
import os
import re
import secrets
import shutil
import stat
import subprocess
import tempfile
import threading
import time

from reading import JudgeError, MachineFailure, Refusal, clean, copy_out, log, plain

HERE = os.path.dirname(os.path.abspath(__file__))
# A control group namespace of its own for every container (`--cgroupns`, Docker 20.10 or later), whatever the daemon's
# default (private under cgroup v2, the host's under v1): /sys/fs/cgroup is the container's own group (the proof judge
# reads its memory.events there, proof/run.py WATCH), and nothing of the host's groups shows.
ISOLATION = ["--network", "none", "--read-only", "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
             "--user", "65534:65534", "--tmpfs", "/tmp:rw,noexec,nosuid,size=64m", "-e", "HOME=/tmp", "-e", "LC_ALL=C",
             "--cgroupns", "private"]  # (and « --hostname », the judgement's own: judgement_host())
PACKAGE = re.compile(r"[a-z0-9][a-z0-9+.-]{0,63}")
HARNESS = "/variant/execution"  # what follows it in a plan command reaches it on its descriptor 0, not in argv
CHRONO = "/chrono/chrono"  # the executions' launcher, as a container's command (Execution.launch)
EXECUTION_FILES = 4096  # the executions' limit on open files (Docker.EXECUTION_BOUNDS)
TIME = 946684800  # access and modification times of everything mounted for an execution, set before each container
# Each execution's own tmpfs (ruche-0117), mounted just before its container and gone once its outputs are copied out: all the
# container sees of the judge (chrono, the harness, its inputs, /etc files Docker would write on the host's disk, its outputs) is
# created there anew, in a fixed order: no inode, link count, time, free space or mount line follows the run's progress.
TMPFS = "size=4g,nr_inodes=262144,mode=0755,nosuid,nodev"
ETC = {"hostname": "", "hosts": "127.0.0.1\tlocalhost\n", "resolv.conf": ""}  # (/etc/hostname: etc_texts, the judgement's name)
# The judgement's host name (judgement_host): drawn once when a judgement starts (new_judgement), then the same in every
# container of that judgement (Docker.launch's --hostname, a retry included) and in the /etc/hostname every execution and
# every relay phase is given, written with the other files of /etc and given the same fixed times: every container of a
# judgement sees the same, and two judgements different ones.
JUDGEMENT = {}


def hostname():
    """A host name drawn anew: twelve lower-case hexadecimal digits, the shape Docker gives a container by default (its id's
    beginning)."""
    return secrets.token_hex(6)


def new_judgement():
    """A judgement starts (each kind's own start: judge.judged, reference.judge, relay.judge, proof.judge): its host name
    is drawn, and every container it launches gets it. Returns it."""
    JUDGEMENT["host"] = hostname()
    return JUDGEMENT["host"]


def judgement_host():
    """The current judgement's host name (new_judgement); one drawn then, on first use, where no judgement started."""
    return JUDGEMENT.get("host") or new_judgement()


def etc_texts():
    """The texts of the /etc files a container is given (ETC's names), the judgement's host name in /etc/hostname."""
    return {**ETC, "hostname": judgement_host() + "\n"}


# Docker (up to 29.0) mounts folders of equal depth in an order drawn for each container: each folder the judge mounts, in every
# container, is given at a depth of its own from DEPTH on, deeper than any of Docker's own mounts (4 at most:
# /sys/fs/cgroup/cpu under cgroup v1), through the image's link to its root (Dockerfile.base) (ruche-0136).
LINK = "/.root"
DEPTH = 8
GRACE = 30  # a container the judge launches for its own commands ends itself this many seconds after its time bound, should the judge be gone
# The judge's caller may name every container of one judgement by a label of its own (BEE_JUDGE_LABEL, the hive's common kind),
# to remove those left running by a judge it had to kill (hive.py: judge_process).
LABEL = re.compile(r"[0-9a-f]{16,64}")
# An image build reaches the network (the base image's mirror, Ubuntu's archive), which fails at times for minutes: a failed
# build is tried again after each of these pauses (seconds). A build that fails for the project's own reason (a package
# that does not exist) fails the same way each time, and the judge says so once they are spent.
BUILD_PAUSES = (30, 90)
# The seconds each variant's own containers took in this process ({"A": s, "B": s}: its build, its surveys, its executions,
# the one in flight when the judge was stopped included), on the monotonic clock: judge.py tells by them whether a judgement
# that ran out of its time ran out of it on the candidate's doing (judge.too_slow).
SPENT = {}
# The bounded folders not given back while an outcome was in flight (container.bounded): given back again (give_back_left).
LEFT = []


@contextlib.contextmanager
def charged(who):
    """The time spent inside, however it ends, added to SPENT[who] (nothing for who None: the judge's own containers)."""
    start = time.monotonic()
    try:
        yield
    finally:
        if who is not None:
            SPENT[who] = SPENT.get(who, 0.0) + time.monotonic() - start


def place_at(mounts):
    """The judge's folders (targets « /name »), each at its own depth in the given order; /etc's files stay where they are."""
    folders = [target for _, target, _ in mounts if target.count("/") == 1]
    return [(h, LINK * (DEPTH - 1 + folders.index(c)) + c if c in folders else c, l) for h, c, l in mounts]


def fixed_times(*folders):
    """Fixed times on these folders (the judge's own) and everything in them, no link followed."""
    for folder in folders:
        for root, subfolders, names in os.walk(folder):
            for path in [root] + [os.path.join(root, n) for n in subfolders + names]:
                os.utime(path, (TIME, TIME), follow_symlinks=False)


def mount_point(*command, timeout=None):
    """mount or umount, as root or through sudo -n (a hosted runner's way); failing is an error of the environment. With
    a timeout (seconds), subprocess.TimeoutExpired past it."""
    r = subprocess.run(([] if os.geteuid() == 0 else ["sudo", "-n"]) + list(command), capture_output=True, text=True, timeout=timeout)
    if r.returncode != 0:
        raise JudgeError(f"{command[0]} of an execution's tmpfs failed (root or sudo -n required): " + clean(r.stderr, 300))


def copy_tree(source, target):
    """A folder of the judge copied in a fixed order (names sorted), modes kept: the same tree gets the same inodes."""
    for folder, subfolders, names in os.walk(source):
        subfolders.sort()
        os.makedirs(os.path.join(target, os.path.relpath(folder, source)), exist_ok=True)
        for n in sorted(names):
            shutil.copy(os.path.join(folder, n), os.path.join(target, os.path.relpath(folder, source), n))


class Docker:
    # No file above reading.OUTPUT_FILE_MAX, no log on the host's disk; the host keeps OUTPUT_MAX of stdout (start), stderr (end).
    BOUNDS = ["--ulimit", f"fsize={256 << 20}", "--log-driver", "none"]
    # The executions' limit on open files, fixed whatever the daemon gives (a daemon at LimitNOFILE=infinity gives more than a
    # descriptor can reach): chrono puts Valgrind's own log on the highest descriptor below it. The builds keep the daemon's.
    EXECUTION_BOUNDS = ["--ulimit", f"nofile={EXECUTION_FILES}:{EXECUTION_FILES}"]
    OUTPUT_MAX = 1 << 20

    def __init__(self, image, memory="4g"):
        self.image, self.memory = image, memory

    def launch(self, command, mounts, pids=2, entry=None, timeout_seconds=3600):
        # The judgement's host name (judgement_host), read once: a container started once more gets the same.
        name = judgement_host()
        # A container Docker's own record says never started (its runtime failed while setting it up: seen on GitHub's
        # runners as a Go runtime's crash, then "bind-mount /proc/N/ns/net … no such file or directory") ran nothing of
        # what it was given: it is started once more, with the same command, mounts and entry, before the machine is
        # blamed. A container that started is never started again.
        try:
            return self._launch(command, mounts, pids, entry, timeout_seconds, name)
        except NeverStarted as first:
            log(f"the container never started ({first}); started once more")
        try:
            return self._launch(command, mounts, pids, entry, timeout_seconds, name)
        except NeverStarted as second:
            raise MachineFailure(str(second)) from None

    def _launch(self, command, mounts, pids, entry, timeout_seconds, host_name=None):
        name = "bee-judge-" + secrets.token_hex(6)
        cmd = ["docker", "run", "--name", name, "--pids-limit", str(pids), "--memory", self.memory, "--memory-swap", self.memory] \
            + self.BOUNDS + ISOLATION + ["--hostname", host_name or judgement_host()]
        if command[:1] == [CHRONO]:
            cmd += self.EXECUTION_BOUNDS
        label = os.environ.get("BEE_JUDGE_LABEL")
        if label is not None:
            if not LABEL.fullmatch(label):
                raise JudgeError("invalid BEE_JUDGE_LABEL (16 to 64 lower-case hexadecimal digits)")
            cmd += ["--label", "bee.judge=" + label]  # (Docker's own record: nothing the container sees)
        if entry is not None:
            cmd.append("-i")
        for host, target, read_only in place_at(mounts):
            if "," in host or "," in target:
                raise JudgeError(f"invalid mount path: {host}")
            cmd += ["--mount", f"type=bind,source={host},target={target}" + (",readonly" if read_only else "")]
        cmd += [self.image] + command
        with subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as p:
            kept = (bytearray(), bytearray())
            readers = [threading.Thread(target=_keep, args=(f, g, self.OUTPUT_MAX, end), daemon=True)
                       for f, g, end in ((p.stdout, kept[0], False), (p.stderr, kept[1], True))]
            for f in readers:
                f.start()
            try:
                with contextlib.suppress(BrokenPipeError):  # a token and a plan: far below a pipe's capacity
                    p.stdin.write(entry or b"")
                    p.stdin.close()
                p.wait(timeout=timeout_seconds)
            except subprocess.TimeoutExpired:
                state = survey(name, kill_it=True)
                p.kill()
                if state.get("Status") in (None, "created"):  # never started: the machine's failure; once run, a refusal
                    raise MachineFailure(f"failure of the judge's machine: container never started within {timeout_seconds} s ({command[0]})")
                raise Refusal(f"timeout of {timeout_seconds} s exceeded in the container ({command[0]})")
            except BaseException:  # the judge itself stopped (judge.py: its time, or its caller's SIGTERM): its container goes first
                try:
                    subprocess.run(["docker", "rm", "-f", name], capture_output=True, timeout=120)
                finally:
                    p.kill()
                raise
            finally:
                for f in readers:
                    f.join()
        # Docker's own record, never the code or the error stream the judged code writes: a container that was not created, did
        # not run to its end, or whose code is not its process's is a failure of the machine, never a refusal (ruche-0136).
        state = survey(name)
        if (state.get("Status"), state.get("Error"), state.get("ExitCode")) != ("exited", "", p.returncode):
            log("docker run's errors (kept out of the reason): " + clean(bytes(kept[1]), 500))
            said = f"failure of the judge's machine (Docker, its runtime or the image; code {p.returncode})"
            if never_started(state):
                raise NeverStarted(said)
            raise MachineFailure(said)
        ran = subprocess.CompletedProcess(cmd, p.returncode, bytes(kept[0]), bytes(kept[1]))
        # One more field of the same record, for a caller that must tell a container the kernel ended for its memory from
        # one the machine ended otherwise (both exit 137): True only where Docker itself says so.
        ran.oom_killed = state.get("OOMKilled") is True
        return ran


class NeverStarted(MachineFailure):
    """A failure of the machine before the container's process ran (Docker.launch starts it once more)."""


def never_started(state):
    """Whether Docker's record of a container says its process never started: still `created`, or a runtime's error with
    no start time (Go's zero time, which Docker writes until a container starts). An empty or unread record is not that."""
    started = state.get("StartedAt")
    return state.get("Status") == "created" or (bool(state.get("Error")) and isinstance(started, str) and started.startswith("0001-01-01"))


def survey(name, kill_it=False):
    """Docker's record of a container ({} if none or unreadable), read before the container is (killed and) removed."""
    state = subprocess.run(["docker", "inspect", "--format", "{{json .State}}", name], capture_output=True, text=True)
    if kill_it:
        subprocess.run(["docker", "kill", name], capture_output=True)
    subprocess.run(["docker", "rm", "-f", name], capture_output=True)
    try:
        state = json.loads(state.stdout) if state.returncode == 0 else None
    except ValueError:
        state = None
    return state if isinstance(state, dict) else {}


def dockerfile(packages):
    """The Dockerfile's text: the common image, the project's packages, the unprivileged user."""
    with open(os.path.join(HERE, "Dockerfile.base"), encoding="utf-8") as f:
        text = f.read().rstrip("\n") + "\n"
    packages = list(packages or [])
    for p in packages:
        if not PACKAGE.fullmatch(p):
            raise JudgeError(f"invalid package name in the plugin: {p!r}")
    if packages:
        text += ("\n# The project's own packages (the plugin's PACKAGES).\n"
                 "RUN apt-get -o Acquire::Retries=5 update -q \\\n"
                 " && DEBIAN_FRONTEND=noninteractive apt-get -o Acquire::Retries=5 install -y -q \\\n"
                 "      --no-install-recommends \\\n"
                 f"      {' '.join(packages)} \\\n"
                 " && rm -rf /var/lib/apt/lists/*\n")
    return text + "\n# The unprivileged user everything else runs as (Docker.launch passes --user too).\nUSER 65534:65534\nWORKDIR /\n"


def docker_build(command):
    """Runs an image build (`docker build …`), tried again after each of BUILD_PAUSES while it fails; the last attempt's
    result is returned, success or not. A Docker that does not answer at all is not waited for: no pause brings it back."""
    for pause in BUILD_PAUSES:
        r = subprocess.run(command, capture_output=True, text=True)
        if r.returncode == 0 or "Cannot connect to the Docker daemon" in r.stderr:
            return r
        log(f"the image build failed ({clean(r.stderr[-300:], 300)}); tried again in {pause} s")
        time.sleep(pause)
    return subprocess.run(command, capture_output=True, text=True)


def build_image(packages, network=None):
    text = dockerfile(packages)
    label = "bee-common-judge:" + hashlib.sha256(text.encode()).hexdigest()[:16]
    if subprocess.run(["docker", "image", "inspect", label], capture_output=True).returncode == 0:
        return label
    log(f"building the image {label} (the only step with network, before any file of the PR)")
    context = tempfile.mkdtemp(prefix="bee-image-")
    try:
        with open(os.path.join(context, "Dockerfile"), "w", encoding="utf-8") as f:
            f.write(text)
        command = ["docker", "build", "-q", "-t", label] + (["--network", network] if network else []) + [context]
        r = docker_build(command)
    finally:
        shutil.rmtree(context, ignore_errors=True)
    if r.returncode != 0:
        raise JudgeError("image build failed: " + clean(r.stderr[-2000:], 2000))
    return label


def image_id(label):
    """The image's id, the SHA-256 of its configuration (which names its layers): containers run it, judge.json records it."""
    r = subprocess.run(["docker", "image", "inspect", "--format", "{{.Id}}", label], capture_output=True, text=True)
    if r.returncode != 0 or not re.fullmatch(r"sha256:[0-9a-f]{64}", r.stdout.strip()):
        raise JudgeError(f"unreadable id of the image {label}: " + clean(r.stderr, 300))
    return r.stdout.strip()


def _keep(stream, keeper, maximum, end):
    """Reads a container's stream to its end, keeping at most `maximum` bytes of it: its start, or its end (`end`)."""
    for block in iter(lambda: stream.read(1 << 16), b""):
        keeper += block if end else block[:maximum - len(keeper)]
        del keeper[:-maximum if end else 0]


def open_folder(path):
    """A folder the container (user 65534) can write to."""
    os.makedirs(path, exist_ok=True)
    os.chmod(path, 0o777)
    return path


def own_command(docker, command, mounts, pids, seconds, blame, what, who=None):
    """A container of a command the judge chooses (a variant's build, its surveys, chrono's compilation), to its end or its
    time bound. The command runs under « timeout », inside, GRACE seconds after the judge's own clock: the container ends even
    if the judge is gone (killed by its caller). Its time bound reached is `blame`'s (B's: Refusal; A's: judge.TipFault; the
    judge's own chrono: JudgeError); Docker's own failure is always the machine's. Its time is charged to `who` (SPENT)."""
    try:
        with charged(who):
            return docker.launch(["timeout", "-s", "KILL", str(seconds + GRACE)] + command, mounts, pids=pids, timeout_seconds=seconds)
    except MachineFailure:
        raise
    except Refusal:  # Docker.launch's word for a container that ran and was stopped at its time
        raise blame(f"{what}: stopped at its time bound ({seconds} s)") from None


def compile_stopwatch(docker, workdir):
    """Compiles the COMMON JUDGE's chrono launcher (never a line of the project or of the PR), in the container."""
    source = os.path.join(workdir, "chrono-source")
    os.makedirs(source)
    shutil.copyfile(os.path.join(HERE, "chrono.c"), os.path.join(source, "chrono.c"))
    output = open_folder(os.path.join(workdir, "chrono-build"))
    r = own_command(docker, ["sh", "-c", "umask 000 && cc -O2 -std=gnu99 -Wall -Wextra /source/chrono.c -o /output/chrono"],
                    [(source, "/source", True), (output, "/output", False)], 64, 300, JudgeError, "chrono's compilation")
    if r.returncode != 0:
        raise JudgeError("chrono's compilation failed: " + clean(r.stderr))
    stopwatch = os.path.join(workdir, "chrono")
    os.makedirs(stopwatch)
    shutil.copyfile(os.path.join(output, "chrono"), os.path.join(stopwatch, "chrono"))
    os.chmod(os.path.join(stopwatch, "chrono"), 0o755)
    os.chmod(stopwatch, 0o755)
    return stopwatch


def give_back(root, quiet=False, mounted=True, what="an execution's tmpfs", then="given back at the next launch, or an error then"):
    """An execution's tmpfs unmounted at once (never detached: one still in use is an error, ruche-0117) and its folder
    removed. With an exception already in flight (`quiet`), a failure here is said in the log and replaces nothing (a
    refusal stays a refusal, the judge's stop its stop); the folder then stays, and the next launch gives it back first
    (`mounted` False: unmounted only if it still is), or stops with the error. (`what`, `then`: the log's words.) True when
    given back."""
    try:
        if mounted or os.path.ismount(root):
            mount_point("umount", root)
        os.rmdir(root)
    except (JudgeError, OSError, subprocess.SubprocessError) as error:
        if not quiet:
            raise
        log(f"{what} could not be given back ({clean(str(error), 300)}): {then}")
        return False
    return True


@contextlib.contextmanager
def bounded(path, megabytes, inodes=16384, what="a bounded folder"):
    """A new folder containers may write in (mode 0777), of bounded size and number of files: a memory file system of its
    own, mounted on entry and given back on the way out (give_back), whoever owns what was written in it and whatever its
    modes. Leaving normally, a failure to give it back is an error (JudgeError: the machine is not clean); leaving on an
    exception (a refusal, a failure to judge, the judge's stop), that failure is said in the log and the exception in flight
    stays what it is."""
    os.mkdir(path)
    try:
        mount_point("mount", "-t", "tmpfs", "-o", f"size={int(megabytes)}m,nr_inodes={int(inodes)},mode=0777,nosuid,nodev,"
                    f"uid={os.getuid()},gid={os.getgid()}", "tmpfs", path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.rmdir(path)
        raise
    try:
        yield path
    except BaseException:
        if not give_back(path, quiet=True, what=what, then="the judgement's own outcome stands; given back again before the work "
                         "folder is removed"):
            LEFT.append((path, what))
        raise
    give_back(path, what=what)


def give_back_left(quiet=False):
    """The bounded folders that could not be given back while an outcome was in flight (bounded), given back now, before
    the work folder they lie in is removed, as an execution's tmpfs is at the next launch: a failure again is an error, or
    said in the log with an outcome in flight (`quiet`), and that folder is then left as it is (remove_tree never enters a
    folder still mounted)."""
    while LEFT:
        path, what = LEFT.pop()
        if os.path.lexists(path):
            give_back(path, quiet=quiet, mounted=False, what=what, then="left mounted")


def remove_tree(path, quiet=False):
    """A folder of the judge removed with everything in it. What cannot be removed is an error (JudgeError: the machine is
    not left clean), never silently left; with an exception already in flight (`quiet`), it is said in the log instead and
    replaces nothing."""
    if not os.path.lexists(path):
        return
    failed = []

    def keep(where, error):
        failed.append(f"{where}: {error}")
    # One folder at a time from a list, never by recursion: a tree of any depth is removed (or said) the same way. A link
    # is removed as itself, never followed.
    pending = [(path, False)]
    while pending:
        where, emptied = pending.pop()
        try:
            if emptied:
                os.rmdir(where)
            elif not stat.S_ISDIR(os.lstat(where).st_mode):
                os.unlink(where)
            elif os.path.ismount(where):  # (a memory file system still mounted: never entered, said)
                raise OSError(f"{where} is still mounted")
            else:
                with os.scandir(where) as entries:
                    inside = [(e.path, False) for e in entries]
                pending.append((where, True))
                pending.extend(inside)
        except OSError as error:
            keep(where, error)
    if failed:
        message = f"{len(failed)} path(s) of the work folder could not be removed (first: {clean(failed[0], 300)})"
        if not quiet:
            raise JudgeError(message)
        log(message)


class Execution:
    """Runs a plan of commands in a container, under the common judge's chrono launcher."""

    def __init__(self, docker, stopwatch, builds, workdir):
        self.docker, self.stopwatch, self.builds, self.workdir = docker, stopwatch, builds, workdir

    def launch(self, variant, inputs, outputs, plan, valgrind=False, timeout_seconds=1800):
        """plan: [(label, [program, arguments…])], HARNESS among them. Returns {label: measurement}.
        Plan, options and the harness's arguments go through standard inputs: same argv and files in every mode.
        What fails in B's container (its end, its time bound, its outputs, its measurements) is a refusal; in A's, the
        base's, a failure to judge (JudgeError), never the candidate's refusal. So is the launcher's own failure once a
        command of the plan has run (its exit code 3, or a later command it could not start); before that it is the
        judge's, for both. No errno of such a later failure is set apart as the machine's: what an earlier command leaves
        (memory still charged to the container, a changed limit of the launcher's process) counts against the limits
        the launcher works under, so that ENOMEM, ENFILE and EAGAIN may each come from it. Not the tip's fault said as such either
        (judge.TipFault): A runs here once B is built, and the hive asks then about the tip itself."""
        blame = JudgeError if variant == "A" else Refusal
        lines = []
        for label, command in plan:
            i = command.index(HARNESS) + 1 if HARNESS in command else len(command)
            if i == len(command) or any(c in x for x in [label] + command for c in "\t\n"):
                raise JudgeError(f"invalid plan command: {clean(label, 80)}")
            lines.append("\t".join([label, " ".join(command[i:])] + command[:i]))
        open_folder(outputs)
        token = secrets.token_hex(16)
        entry = "\n".join([token, f"{int(timeout_seconds)} {int(bool(valgrind))}"] + lines) + "\n"
        root = os.path.join(self.workdir, "execution")  # the same path each time: one execution at a time
        if os.path.lexists(root):  # left by a launch whose tmpfs could not be given back while an exception was in flight
            give_back(root, mounted=False)
        os.mkdir(root)
        mount_point("mount", "-t", "tmpfs", "-o", f"{TMPFS},uid={os.getuid()},gid={os.getgid()}", "tmpfs", root)
        try:
            copy_tree(self.stopwatch, os.path.join(root, "chrono"))
            copy_tree(self.builds[variant], os.path.join(root, "variant"))
            os.mkdir(os.path.join(root, "etc"))
            for name, text in etc_texts().items():
                with open(os.path.join(root, "etc", name), "w", encoding="ascii") as f:
                    f.write(text)
            open_folder(os.path.join(root, "outputs"))
            copy_tree(inputs, os.path.join(root, "inputs"))  # last: the other inodes do not depend on the inputs
            fixed_times(root)
            mounts = [(os.path.join(root, n), "/" + n, n != "outputs") for n in ("chrono", "variant", "inputs", "outputs")]
            mounts += [(os.path.join(root, "etc", n), "/etc/" + n, True) for n in ETC]
            try:
                with charged(variant):
                    r = self.docker.launch([CHRONO], mounts, pids=2, entry=entry.encode(), timeout_seconds=timeout_seconds * len(plan) + 300)
                copy_out(os.path.join(root, "outputs"), outputs)
            except MachineFailure:
                raise
            except Refusal as error:  # its time bound reached, or outputs that cannot be read
                if blame is Refusal:
                    raise
                raise blame(f"{variant}: {error}") from None
        except BaseException:
            give_back(root, quiet=True)  # (what is in flight, a refusal or the judge's stop, stays what it is)
            raise
        give_back(root)
        if r.returncode == 2:  # (chrono's own failure: its code, as process 1, is no command's; the judge's, never a refusal)
            raise JudgeError(f"the judge's launcher failed for {variant}: " + plain(r.stderr))
        if r.returncode != 0:
            raise blame(f"the launcher failed for {variant} (code {r.returncode}): " + plain(r.stderr))
        measurements = {}
        lines = [l for l in r.stdout.decode("utf-8", "replace").splitlines() if l.strip()]
        if len(lines) != len(plan):
            raise blame(f"{variant}: {len(lines)} measurement(s) for {len(plan)} command(s)")
        for line, (label, _) in zip(lines, plan):
            try:
                m = json.loads(line)
            except ValueError:
                raise blame(f"{variant}: unreadable measurement line ({label})")
            if not isinstance(m, dict) or m.get("token") != token or m.get("label") != label:
                raise blame(f"{variant}: measurement line not authentic ({label})")
            if m.get("setup"):  # (chrono could not start the command: said apart from any exit status, which the command gives)
                kind = blame if measurements else JudgeError  # (after a command of this plan has run: the side's)
                raise kind(f"{variant}/{label}: the judge's launcher could not start the command (errno {clean(str(m.get('setup')), 20)})")
            if m.get("code") != 0 or m.get("signal") != 0:
                raise blame(f"{variant}/{label}: code {m.get('code')}, signal {m.get('signal')}. " + plain(r.stderr, 800))
            if valgrind and not isinstance(m.get("instructions"), int):
                raise blame(f"{variant}/{label}: Valgrind's summary missing or unreadable")
            measurements[label] = m
        return measurements
