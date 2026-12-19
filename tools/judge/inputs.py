"""Bee's common judge: inputs given to a project's harness.

An input has a side (« f », « z »…), a name, bytes, an integer passed to the harness (often the
size, or the size of the buffer to provide) and what the host expects of it (known to the plugin alone).
Each side has its own container: a harness never sees the inputs of another side (for
miniz, a decompression never sees the originals it could copy).

Format read by the harness (folder mounted on /inputs):
  list             one line per input: « <side> <name> <integer> »
  <side>/<name>    the input's bytes
"""

import collections
import contextlib
import os
import re
import signal
import stat
import subprocess
import sys
import tempfile
import time

from reading import JudgeError

Input = collections.namedtuple("Input", "side name data size expected")
Input.__new__.__defaults__ = (None,)

NAME_ALLOWED = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,62}")  # 63 characters at most: the harnesses' « %63s »
SIDE_ALLOWED = re.compile(r"[a-z]")


def check_inputs(inputs, sides):
    names = set()
    for e in inputs:
        if e.side not in sides or not SIDE_ALLOWED.fullmatch(e.side):
            raise JudgeError(f"unknown side for {e.name!r}: {e.side!r}")
        if not NAME_ALLOWED.fullmatch(e.name) or (e.side, e.name) in names:
            raise JudgeError(f"invalid or duplicate input name: {e.name!r}")
        if not isinstance(e.data, bytes) or not isinstance(e.size, int) or e.size < 0:
            raise JudgeError(f"malformed input: {e.name!r}")
        names.add((e.side, e.name))


def write(folder, inputs, sides):
    """Writes the inputs of ONE side (already filtered); every side's subfolder exists, even empty."""
    for s in sides:
        os.makedirs(os.path.join(folder, s), exist_ok=True)
    lines = []
    for e in inputs:
        with open(os.path.join(folder, e.side, e.name), "wb") as f:
            f.write(e.data)
        lines.append(f"{e.side} {e.name} {e.size}")
    with open(os.path.join(folder, "list"), "w", encoding="ascii") as f:
        f.write("\n".join(lines) + "\n")


# perturb's spliced mode: each file's copy is made of windows of WINDOW_LEAST to WINDOW_MOST bytes, drawn at random offsets of the file
# itself or of another file of the corpus (OWN_SHARE of them the file's own), then one byte in FLIP_EVERY changed.
WINDOW_LEAST, WINDOW_MOST, OWN_SHARE, FLIP_EVERY = 4096, 65536, 0.5, 256


def window(source, start, length):
    """`length` bytes of `source` from `start` on, going round to its beginning as often as needed."""
    out = bytearray()
    while len(out) < length:
        out += source[start:start + length - len(out)]
        start = 0
    return out


def perturb(rng, files, prefix=None, spliced=False):
    """Copy of files [(name, bytes)], the same names and lengths (each cut to `prefix` first, if given), reproducible from
    `rng` alone.

    By default, a few bytes changed at random (one per 64 KiB, at least one), as before: the same shapes as the corpus,
    unpredictable answers, so nothing can be cached from one repetition to the next. With `spliced` (a plugin asks for it,
    for inputs any bytes of which stay valid), each file of WINDOW_LEAST bytes or more is made anew of windows of
    WINDOW_LEAST to WINDOW_MOST bytes taken at random offsets of itself or of another file of the corpus, then one byte in
    FLIP_EVERY changed at random; a shorter file is changed as by default. Neither makes the inputs secret."""
    pool = [d for _, d in files if d]
    result = []
    for name, d in files:
        b = bytearray(d if prefix is None else d[:max(0, prefix)])
        if spliced and len(b) >= WINDOW_LEAST:
            length, b = len(b), bytearray()
            while len(b) < length:
                size = min(length - len(b), rng.randint(WINDOW_LEAST, WINDOW_MOST))
                source = d if rng.random() < OWN_SHARE else rng.choice(pool)
                b += window(source, rng.randrange(len(source)), size)
            for _ in range(max(1, length // FLIP_EVERY)):
                b[rng.randrange(length)] ^= rng.randrange(1, 256)
        else:
            for _ in range(max(1, len(b) // 65536) if b else 0):
                b[rng.randrange(len(b))] ^= rng.randrange(1, 256)
        result.append((name, bytes(b)))
    return result


# The corpus's generator and folder: plain relative paths under bee/ (the base's own, which no candidate changes: the judge
# compares the whole of bee/), no link at any level. The generator's time; the corpus's files and bytes read at most.
CORPUS_PATH = re.compile(r"bee(?:/[A-Za-z0-9_][A-Za-z0-9_.-]{0,99}){1,16}")
GENERATOR_SECONDS = 900
GENERATOR_SAID = 64 << 20  # the most its error stream may hold while it runs
CORPUS_FILES, CORPUS_BYTES = 4096, 512 << 20


def _within_bee(tooling, relative, what):
    """tooling/relative, when relative is a plain path under bee/ and no part of it, the last included, is a link; else
    JudgeError (the base or its plugin is wrong). The path itself may be missing (None then)."""
    if not isinstance(relative, str) or not CORPUS_PATH.fullmatch(relative):
        raise JudgeError(f"the corpus's {what}: a plain relative path under bee/ (letters, digits, « _ . - »)")
    path = tooling
    for part in relative.split("/"):
        path = os.path.join(path, part)
        try:
            mode = os.lstat(path).st_mode
        except FileNotFoundError:
            return None
        except OSError as error:  # (a file where a folder is named, a folder it cannot read: the base's)
            raise JudgeError(f"the corpus's {what}: {relative} cannot be reached ({error.strerror or error})") from None
        if stat.S_ISLNK(mode):
            raise JudgeError(f"the corpus's {what}: {relative} goes through a link")
    return path


SEED = None  # the judgement's seed (bytes), set by the judge before it asks the plugin for its corpus: load_corpus gives it on


def run_generator(tooling, generator, seconds=GENERATOR_SECONDS, seed=None):
    """The base's generator, a python script, run on the host from the base's folder: no standard input, its output
    dropped, its error stream in a file of its own (GENERATOR_SAID bytes at most) whose end is kept for the message, no
    PYTHON* variable in its environment or in that of anything it starts, no user site, no bytecode written. It runs in a process group of its own, ended when the generator ends (what it left running), at
    `seconds`, or when the judge itself stops; the group is ended before the generator is reaped, so that its number is
    still its own. A failure is the base's (JudgeError)."""
    path = _within_bee(tooling, generator, "generator")
    if path is None or not stat.S_ISREG(os.lstat(path).st_mode):
        raise JudgeError(f"the corpus's generator: {generator} is not a file of the base")
    with tempfile.TemporaryFile() as said:
        p = None
        try:
            # (no PYTHON* variable for the generator nor for any program it starts: -E alone holds for it only)
            environment = {k: v for k, v in os.environ.items() if not k.startswith("PYTHON") and k != "BEE_CORPUS_SEED"}
            if seed is not None:
                environment["BEE_CORPUS_SEED"] = seed.hex()  # (the judgement's seed, drawn after the builds: a generator may draw from it)
            p = subprocess.Popen([sys.executable, "-E", "-s", "-B", path], cwd=tooling, stdin=subprocess.DEVNULL, env=environment,
                                 stdout=subprocess.DEVNULL, stderr=said, start_new_session=True)
            deadline = time.monotonic() + seconds
            # (WNOWAIT: the generator's end seen, and it left unreaped until its group is ended)
            while os.waitid(os.P_PID, p.pid, os.WEXITED | os.WNOWAIT | os.WNOHANG) is None:
                if time.monotonic() > deadline:
                    raise subprocess.TimeoutExpired(path, seconds)
                if os.fstat(said.fileno()).st_size > GENERATOR_SAID:
                    raise JudgeError(f"corpus generator wrote more than {GENERATOR_SAID} bytes on its error stream")
                time.sleep(0.05)
        except BaseException as error:  # its time, or the judge's own stop: the generator and what it started end first
            if p is not None:
                with contextlib.suppress(OSError):
                    os.killpg(p.pid, signal.SIGKILL)
                p.wait()
            if isinstance(error, subprocess.TimeoutExpired):
                raise JudgeError(f"corpus generator stopped at its time bound ({seconds} s)") from None
            raise
        with contextlib.suppress(OSError):
            os.killpg(p.pid, signal.SIGKILL)  # (anything it left running in its group)
        code = p.wait()
        if code != 0:
            said.seek(max(0, os.fstat(said.fileno()).st_size - 4096))
            raise JudgeError("corpus generator failed: " + said.read(4096).decode("utf-8", "replace")[-1000:])


def load_corpus(tooling, generator, folder, name_prefix="k", seed=None):
    """Runs the BASE's corpus generator (python, on the host: run_generator), then reads the files produced, sorted.
    The generator finds the judgement's seed in its environment, BEE_CORPUS_SEED (hexadecimal: `seed`, else the one the
    judge set, SEED), drawn after the builds: a generator that draws its files from it gives a corpus no candidate knew;
    one that ignores it gives the same corpus as before.

    Returns [(name, bytes)] with neutral names (k000, k001…): the harness does not see the original names. The folder is
    read without following any link (a link or a special file in it is the base's error), CORPUS_FILES files and
    CORPUS_BYTES bytes at most."""
    if generator:
        run_generator(tooling, generator, seed=seed if seed is not None else SEED)
    root = _within_bee(tooling, folder, "folder")
    if root is None or not stat.S_ISDIR(os.lstat(root).st_mode):
        raise JudgeError(f"the corpus's folder: {folder} is not a folder of the base")
    files, total = [], 0
    for path, folders, names in os.walk(root):
        folders.sort()
        for n in sorted(folders):
            if os.path.islink(os.path.join(path, n)):
                raise JudgeError(f"the corpus's folder holds a link: {os.path.relpath(os.path.join(path, n), tooling)}")
        for n in sorted(names):
            fd = None
            try:
                fd = os.open(os.path.join(path, n), os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
                st = os.fstat(fd)
                if not stat.S_ISREG(st.st_mode):
                    raise OSError("not a regular file")
                total += st.st_size
                if len(files) >= CORPUS_FILES or total > CORPUS_BYTES:
                    raise JudgeError(f"the corpus is larger than {CORPUS_FILES} files or {CORPUS_BYTES} bytes")
                with os.fdopen(fd, "rb") as f:
                    fd = None
                    data = f.read(st.st_size + 1)
            except OSError as error:
                raise JudgeError(f"the corpus's file {os.path.relpath(os.path.join(path, n), tooling)} cannot be read: {error}") from None
            finally:
                if fd is not None:
                    os.close(fd)
            if len(data) != st.st_size:
                raise JudgeError(f"the corpus's file {os.path.relpath(os.path.join(path, n), tooling)} changed while read")
            files.append((f"{name_prefix}{len(files):03d}", data))
    if not files:
        raise JudgeError("empty corpus")
    return files
