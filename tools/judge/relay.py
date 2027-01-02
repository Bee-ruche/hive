#!/usr/bin/env python3
"""Bee's judge of the third kind, « relay »: a program is run in two phases, and the second sees nothing of the
first but the message it left (docs/relay-judge.md).

  relay.py --tip TREE --candidate TREE [--task-file PATH …] --budget SECONDS [--tip-itself] [--workdir DIR]
           [--recorded KEY:BYTES …] [--json FILE] [--keep]
  relay.py --tip TREE --image-only

Exit code: 0 correct, 1 refused (the candidate's doing), 2 failure to judge (the machine's, the project's or the
hive's own).

What is judged. A project of this kind holds DATA (one fixed file) and a PROGRAM (source files, the only paths a
candidate may change). The program is built, then run in two phases, each in a container of its own:
  encode   sees the data and leaves a MESSAGE;
  decode   sees that message, and nothing else the first phase saw or wrote, and must leave the data again.
The measure is exact: total_bytes = the message's bytes + the program's bytes, where the program is the one file the
build leaves (/out/run), read by the host: the very bytes both phases then run, and no others. A compressor and its
decompressor are one such program; so is anything whose worth is « how little must be handed over for the rest to
be rebuilt ».

Who holds what. This file, the isolation (container.py), the safe reading (reading.py), the launcher that reads the
kernel's own clock (chrono.c) and the gate that shuts a program off from the system's calls (gate.c) are the hive's. The project's part is at ITS TIP,
under paths a candidate cannot change: a manifest that is data (bee/relay/project.json), a build script and whatever
that script needs beside the program (the skeleton), and the data, or its address and fingerprint. Nothing of the tip
and nothing of the candidate runs on the host: the build and both phases run in containers without network.

The rules (docs/relay-judge.md):
  R1  a phase runs in a container whose image holds NOTHING (no system, no library, no text), on a memory file system
      made for that phase alone, which holds its own copies of the launcher, the gate, the program and the one file
      the phase reads, and is gone when the phase ends: no folder of the host is ever given to two containers. The
      decode phase's one file is the message, as bytes the host read and wrote again;
  R2  what is counted is what runs: the built program's every byte, and a phase's container holds that file and no
      other of the candidate's; a candidate's tree is the tip's everywhere but under the manifest's program paths, and
      a build is given those paths and the tip's skeleton, never the data;
  R3  the figure repeats: the tip and the candidate each encode twice, in containers of their own, and each one's two
      messages are the same bytes; the tip decodes once and the candidate twice, and each decoding is the data. The two
      encodings of one side, and the candidate's two decodings, run at once where the machine has room for two;
  R4  a phase is one process, which is native code and is taken for no more: once the gate has opened its two files
      it can read and write the descriptors it holds, use its own memory, and end; every other system call is refused
      before it is carried out (gate.c). Its processor time and its memory are bounded from outside it;
  R5  the tip is held to the least it was ever counted at: its total is the smaller of what it measures now and what an
      earlier judgement recorded (--recorded) for the same build and data (weighed_from).
"""

import argparse
import contextlib
import hashlib
import http.client
import io
import json
import math
import os
import re
import secrets
import shutil
import signal
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import traceback
import urllib.request
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import container  # noqa: E402
from reading import JudgeError, MachineFailure, Refusal, clean, log, plain, read_output  # noqa: E402
# The reading of trees as bytes, the bounded folders and what a build's outcome means are the second kind's own
# functions, used as they are: one copy to keep right.
from reference import (GRACE, IMAGES, OVERHEAD, PATH, bounded_folder, keep_file, launch, left, megabytes,  # noqa: E402
                       paths, regular_files, same_bytes, snapshot, whole, within)

MANIFEST = "bee/relay/project.json"
BUILD = "bee/relay/build"
MANIFEST_BYTES = 256 * 1024
# Every number of the manifest lies between a floor and a cap of the kind's own: (floor, cap).
NUMBERS = {"build_seconds": (5, 900), "build_processes": (8, 256), "encode_seconds": (1, 900), "decode_seconds": (1, 900),
           "memory_mb": (64, 8192), "output_mb": (1, 1024), "program_bytes": (1, 2 << 20), "program_files": (1, 256)}
DATA_BYTES = 200 << 20       # the data, and what is fetched to get it: below reading.py's bound on one file
MESSAGE_ROOM = 1 << 20       # a message may weigh the data's bytes plus this: more is no message
SHA256 = re.compile(r"[0-9a-f]{64}")
# No credentials, no query, no port. http is taken as https is: what is fetched is held to the manifest's fingerprint, and nothing is sent.
URL = re.compile(r"https?://[a-z0-9][a-z0-9.-]{0,200}/[A-Za-z0-9._~/-]{1,300}")
MEMBER = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,99}")
DATA_FROM_TREE, DATA_FROM_URL = {"path", "bytes", "sha256"}, {"url", "fetched_bytes", "fetched_sha256", "member", "bytes", "sha256"}
FETCH_SECONDS = 600          # the image step's one download
DATA_SECONDS = 60            # counted in a judgement's worst case for the host's own reading and comparing of the data
LAUNCHER_SECONDS = 60        # the launcher's and the gate's own build: two small files of C
DEPTH = 32                   # folders a candidate's tree may nest: deeper is no tree the judge reads
PAIR_PROCESSORS = 4          # two phases of one side run at once only where the judge may use this many: what was measured (docs/relay-judge.md)
PAIR_SPARE_MB = 1024         # and only where this much memory would be left, both containers at their bound
PAIR_APART = 5               # seconds between their starts: two that read the time in seconds do not read the same
STOP_SECONDS = 40            # a judge told to stop waits this long for two phases' containers to be removed and their folders given back
LOOK_SECONDS = 0.1           # between two looks at whether phases run at once have ended
REAPER = 15                  # seconds the launcher's own clock waits, for a build, beyond the gate's (which ends the whole build)
# Every build is given one date, a compiler's word for « now » (__DATE__, an archive's times): the one its files carry.
BUILD_DATE = f"SOURCE_DATE_EPOCH={container.TIME}"
HERE = os.path.dirname(os.path.abspath(__file__))
# What a total is counted by and made with, beside the data and the build's own files (weighed_from): this kind's code, and
# the image's packages that compile and link.
WEIGHERS = ("relay.py", "reference.py", "reading.py", "container.py", "chrono.c", "gate.c")
TOOLCHAIN = re.compile(r"(?:binutils|clang|cpp|g\+\+|gcc|libc6|libclang|libgcc|libllvm|libstd-rust|libstdc\+\+|lld|llvm|make|rustc|wabt)")
KEY_BYTES = 6                # of a SHA-256, as a number the hive's ledger holds exactly
RECORDED = re.compile(r"([1-9][0-9]{0,14}):([1-9][0-9]{0,11})")
GATE_SOURCE = os.path.join(HERE, "gate.c")  # the kind's own: what shuts a phase's program off from the system's calls
# The image a phase runs in: nothing but the link the hive's mounts go through (container.LINK). Its name says what
# it is made of: another content would be another name.
BARE = "bee-relay-bare:1"
PHASES = {"encode": ("data", "message"), "decode": ("message", "data")}  # phase: (the file it is given, the file it leaves)
STATE = {}                   # what the report says of a judgement that stops: the step


class TipFault(JudgeError):
    """A failure to judge on the TIP's side: its build, one of its phases, its two encodings that differ, its decoding
    that does not give the data back. Still a 2 (the candidate is not judged), and said as such in the reason (« on the
    tip's side ») and in the report (`"fault": "tip"`), so that a report can be searched for it. It is taken as
    the tip's; it does not prove the tip's code wrong (a kill for memory, processor time stretched past the tip's
    bound, a fault of the hardware may be the machine's): those failures are run once more first (Wavered)."""


class Wavered(TipFault):
    """A failure of the tip's own build or phase that its bytes do not decide: ended by a signal, past its processor
    time, its container ended by the kernel for its memory, a build stopped at its clock with its time used, a build
    whose shell reports a process of it killed (status 137), the gate that could not set itself up (status 126). The
    host may be the cause (short of memory, a stalled processor): the same step is run once more before the tip is said
    to be at fault (once_more). What its bytes decide (another exit status, two encodings that differ, a decoding that
    is not the data, no file left) is not run again: the tip's two encodings keep meaning what they mean."""


# The line the log holds when a step of the tip's failed once and was run again: a person can search for it.
ONCE_MORE = "the tip's own step failed once and is run once more"
# Two exit statuses that are no answer of the program's bytes. The gate's own, when it could not set itself up before
# the program started (gate.c: a file, a page, the filter). And, for a build alone, a shell's word for a process of
# the build ended by SIGKILL: the kernel's way to end one for memory, which a build's processes do not use on each
# other (at the clock the gate ends itself with the build, and the launcher reads a signal, not a status). A phase is
# one process that cannot start another: its 137 is its program's own exit status.
GATE_FAILED = 126
KILLED_IN_A_BUILD = 128 + signal.SIGKILL


def undecided(blame, text):
    """`blame`'s failure, for a cause the program's bytes do not decide: for the tip, Wavered (run once more); for a
    candidate, the same refusal as any other (a candidate's step is never run twice)."""
    return Wavered(text) if isinstance(blame, type) and issubclass(blame, TipFault) else blame(text)


def once_more(step):
    """A step of the tip's (its build, one of its phases), run once more when it fails in a way its bytes do not decide
    (Wavered): if the second run passes, the judgement goes on with it, and the log says the first failed (ONCE_MORE);
    if it fails again, the tip is at fault. A step that fails in a way its bytes decide is not run again. The report
    counts the steps run once more (`tip_retried`), whatever the judgement then answers: the hive's call says so in
    its own log, where the judge's log is not shown."""
    try:
        return step()
    except Wavered as first:
        said = str(first)
    return again(step, said)


def again(step, said):
    """The second run of a step of the tip's whose first failed as `said` (once_more)."""
    log(f"{ONCE_MORE}: {clean(said, 400)}")
    STATE["tip_retried"] = STATE.get("tip_retried", 0) + 1
    try:
        return step()
    except Wavered as second:
        raise TipFault(f"{second} (run twice: it failed the first time too)") from None


def wall_of(seconds):
    """The clock a phase is stopped at, for a bound of `seconds` of processor time: half as much again, so that a
    machine that is merely busy does not stop a program that keeps its bound."""
    return seconds + seconds // 2 + 5


def tip_bound(seconds):
    """The processor time the TIP's own program is given: a quarter more than a candidate's. A program accepted
    within the bound stays the tip's on a machine a quarter slower; beyond that the machine is what failed."""
    return seconds + seconds // 4


# ---------------------------------------------------------------- the manifest: data, every field checked

def check_manifest(raw):
    """The manifest as the kind uses it. Anything else than the fields below, in the shapes below: a failure to judge."""
    if not isinstance(raw, dict) or set(raw) != {"image", "data", "skeleton", "program", *NUMBERS}:
        raise JudgeError("the manifest: exactly the fields image, data, skeleton, program, " + ", ".join(sorted(NUMBERS)))
    if not isinstance(raw["image"], str) or raw["image"] not in IMAGES:
        raise JudgeError("the manifest's image: the name of an image the hive holds (" + ", ".join(sorted(IMAGES)) + ")")
    manifest = {"image": raw["image"], "skeleton": paths(raw["skeleton"], "skeleton"), "program": paths(raw["program"], "program")}
    for name, bounds in NUMBERS.items():
        manifest[name] = whole(raw[name], bounds, name)
    if not any(BUILD == p or BUILD.startswith(p + "/") for p in manifest["skeleton"]):
        raise JudgeError(f"the manifest's skeleton must hold {BUILD}")
    for path in manifest["program"]:
        # The program is the candidate's: never a path the skeleton is read from, never the project's own tooling or
        # its hive settings, never the manifest's own folder.
        if within(path, manifest["skeleton"]) or path.split("/")[0] in ("bee", "hive") or within(path, manifest["program"][:manifest["program"].index(path)]):
            raise JudgeError(f"the manifest's program: {path} is also the project's own, or listed under another")
    data = raw["data"]
    if not isinstance(data, dict) or set(data) not in (DATA_FROM_TREE, DATA_FROM_URL):
        raise JudgeError("the manifest's data: either path, bytes, sha256 (a file of the tip), or url, fetched_bytes, "
                         "fetched_sha256, member, bytes, sha256 (fetched once, at the image step)")
    checked = {"bytes": whole(data["bytes"], (1, DATA_BYTES), "data: bytes")}
    for key in ("sha256", "fetched_sha256"):
        if key in data:
            if not isinstance(data[key], str) or not SHA256.fullmatch(data[key]):
                raise JudgeError(f"the manifest's data: {key}: 64 hexadecimal digits")
            if set(data[key]) == {"0"}:  # as a workflow's forty zeros name no commit
                raise JudgeError(f"the manifest's data: {key}: sixty-four zeros name no data (the project has not said which data it is judged on)")
            checked[key] = data[key]
    if "path" in data:
        if not isinstance(data["path"], str) or not PATH.fullmatch(data["path"]):
            raise JudgeError("the manifest's data: path: a plain relative path")
        # The data is given to the encode phase alone: never to a build, which reads the skeleton and the program.
        if within(data["path"], manifest["skeleton"] + manifest["program"]):
            raise JudgeError("the manifest's data: its path lies in the skeleton or in the program: a build would be given the data")
        checked["path"] = data["path"]
    else:
        if not isinstance(data["url"], str) or not URL.fullmatch(data["url"]):
            raise JudgeError("the manifest's data: url: http or https, a host and a plain path, nothing else")
        if data["member"] is not None and (not isinstance(data["member"], str) or not MEMBER.fullmatch(data["member"])):
            raise JudgeError("the manifest's data: member: null (what is fetched is the data), or a plain name in the zip archive fetched")
        checked.update(url=data["url"], member=data["member"], fetched_bytes=whole(data["fetched_bytes"], (1, DATA_BYTES), "data: fetched_bytes"))
    manifest["data"] = checked
    return manifest


def budget(manifest):
    """The worst case of a candidate's whole judgement, in seconds: every container at its clock. The launcher's
    build; the tip's build, its two encodings and its one decoding, each of them run twice (once_more: a first
    failure its bytes do not decide, at the clock, then a second run, to the clock); the candidate's build, two
    encodings and two decodings; and the host's own work on the data. Three builds, six encodings, four decodings."""
    builds = LAUNCHER_SECONDS + OVERHEAD + 3 * (wall_of(manifest["build_seconds"]) + REAPER + OVERHEAD)
    encodings = 6 * (wall_of(manifest["encode_seconds"]) + OVERHEAD)
    decodings = 4 * (wall_of(manifest["decode_seconds"]) + OVERHEAD)
    return builds + encodings + decodings + DATA_SECONDS


def read_manifest(tip):
    try:
        data = read_output(tip, MANIFEST, MANIFEST_BYTES)
    except (Refusal, OSError) as error:
        raise JudgeError(f"the project's manifest ({MANIFEST}) cannot be read: {clean(str(error), 200)}") from None
    if data is None:
        raise JudgeError(f"the project's tip holds no manifest ({MANIFEST})")
    try:
        return check_manifest(json.loads(data.decode("utf-8")))
    except (ValueError, RecursionError) as error:
        raise JudgeError(f"the project's manifest is not JSON: {clean(str(error), 200)}") from None


# ---------------------------------------------------------------- trees on the host: read as bytes, nothing followed

def under(path, roots):
    return any(path == root or path.startswith(root + "/") for root in roots)


def tip_is_ready(tip, manifest):
    """What is asked of the tip whatever is judged: no repository of its own (a candidate's tree is plain files and
    could never equal it), and each program path there."""
    if os.path.lexists(os.path.join(tip, ".git")):
        raise JudgeError("the tip's tree is a repository (the project's file names a history): a project of this kind names none")
    for path in manifest["program"]:
        if not os.path.lexists(os.path.join(tip, path)):
            raise JudgeError(f"the tip does not hold the program's path {path}")


def only_the_program_differs(tip, candidate, program):
    """Refusal unless the candidate's tree is the tip's everywhere but under the program's paths. The hive integrates
    the whole tree a candidate gives: what this judge does not count must be what the project already holds."""
    try:
        ours = snapshot(tip)
    except (RecursionError, OSError) as error:
        raise JudgeError(f"the tip's tree cannot be read: {clean(str(error), 200)}") from None
    try:
        theirs = snapshot(candidate)
    except (JudgeError, RecursionError, OSError):  # more entries, or deeper, than the judge reads: the candidate's own tree
        raise Refusal("the candidate's tree holds too many entries, or is nested too deep, to be read") from None
    if any(relative.count("/") >= DEPTH for relative in theirs):
        raise Refusal(f"the candidate's tree is nested deeper than {DEPTH} folders")
    for seen in (ours, theirs):
        for relative in [r for r in seen if under(r, program)]:
            del seen[relative]
    if ours != theirs:
        raise Refusal("the candidate changes something else than the program's files")
    try:
        for relative, what in ours.items():
            if what[0] == "file" and not same_bytes(os.path.join(tip, relative), os.path.join(candidate, relative)):
                raise Refusal("the candidate changes something else than the program's files")
    except OSError as error:  # the trees are the base's own writing: one that cannot be read is no candidate's doing
        raise JudgeError(f"a tree the judge was given cannot be read: {clean(str(error), 200)}") from None


def program_files(tree, manifest, blame):
    """The program's files in a tree: [(relative path, bytes)], sorted. Plain files under plain folders, plain names,
    within the manifest's count and weight; anything else is `blame`'s."""
    found = []
    try:
        for relative in manifest["program"]:
            regular_files(tree, relative, found)
    except (OSError, ValueError) as error:
        raise blame(f"the program: a path that is not a plain file or folder ({clean(str(error), 200)})") from None
    if len(found) > manifest["program_files"]:
        raise blame(f"the program holds {len(found)} files, the project's bound is {manifest['program_files']}")
    files, total = [], 0
    for relative, _ in sorted(found):
        if not PATH.fullmatch(relative):
            raise blame("the program: a file's path is not a plain name")
        try:
            data = read_output(tree, relative, max(0, manifest["program_bytes"] - total))
        except Refusal:
            raise blame(f"the program's files weigh more than the project's bound ({manifest['program_bytes']} bytes), or one is no plain file") from None
        if data is None:
            raise blame(f"the program: {relative} is missing")
        total += len(data)
        files.append((relative, data))
    return files


def copy_skeleton(tip, manifest, target):
    """The tip's skeleton written under target: what a build is given beside the program, whatever is built."""
    found = []
    try:
        for relative in manifest["skeleton"]:
            regular_files(tip, relative, found)
        for relative, executable in found:
            data = read_output(tip, relative, 64 << 20)
            if data is None:
                raise ValueError(f"{relative} is missing")
            keep_file(os.path.dirname(os.path.join(target, relative)), os.path.basename(relative), data, executable)
    except (OSError, ValueError, Refusal) as error:
        raise JudgeError(f"the tip's skeleton: {clean(str(error), 200)}") from None


def sources_of(tip, manifest, files, target):
    """What one build is given, and nothing else: the tip's skeleton and one program's files, readable by the
    container's user, with fixed times and no mode of the candidate's own (a file's path and bytes are all it brings)."""
    copy_skeleton(tip, manifest, target)
    for relative, data in files:
        keep_file(os.path.dirname(os.path.join(target, relative)), os.path.basename(relative), data)
    for folder, _, _ in os.walk(target):
        os.chmod(folder, 0o755)
    container.fixed_times(target)
    return target


def weighed_from(sources, manifest, toolchain):
    """What a program's total is counted from, as one number: this kind's own code (WEIGHERS), the image's compilers and
    linkers (`toolchain`: launcher_of), the data (its SHA-256), the memory every container has, and every file the build
    is given (sources_of: path, bytes and whether it may be run). Two judgements of one key weigh the same thing, so
    their totals may be compared; a change of any of them is another key. It is worked out from what the build is GIVEN,
    before it starts: nothing a program does or leaves changes it."""
    given = sorted(os.path.relpath(os.path.join(folder, name), sources) for folder, _, names in os.walk(sources) for name in names)
    digest = hashlib.sha256(json.dumps([manifest["data"]["sha256"], manifest["memory_mb"], toolchain]).encode())
    for root, relative in [(HERE, name) for name in WEIGHERS] + [(sources, relative) for relative in given]:
        path = os.path.join(root, relative)
        with open(path, "rb") as f:
            executable = root == sources and os.stat(path).st_mode & 0o111 != 0
            digest.update(json.dumps([relative, executable, hashlib.sha256(f.read()).hexdigest()]).encode())
    return int.from_bytes(digest.digest()[:KEY_BYTES], "big") or 1


# ---------------------------------------------------------------- the data: a file of the tip, or fetched once and kept

def checked(blob, size, fingerprint, what):
    if len(blob) != size or hashlib.sha256(blob).hexdigest() != fingerprint:
        raise JudgeError(f"{what}: not the {size} bytes whose SHA-256 the manifest gives ({len(blob)} bytes, {hashlib.sha256(blob).hexdigest()})")
    return blob


def docker(*words, limit=600, stdin=None):
    try:
        return subprocess.run(["docker", *words], capture_output=True, input=stdin, timeout=limit)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise MachineFailure(f"failure of the judge's machine: docker {words[0]}: {clean(str(error), 200)}") from None


def data_label(data):
    """The name the fetched data is kept under, in the machine's own Docker: an image that holds one file."""
    return "bee-relay-data:" + data["sha256"][:32]


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """An address that answers with another one is not followed: the manifest's address is the only one asked."""

    def http_error_302(self, req, fp, code, msg, headers):
        raise OSError("its address sends to another one: the manifest gives the address that holds the data itself")

    http_error_301 = http_error_303 = http_error_307 = http_error_308 = http_error_302


def fetch(data):
    """The image step's one download: the bytes at the manifest's address and at no other (NoRedirect), held to its size
    and fingerprint, then the data itself (what was fetched, or one member of that zip archive), held to its own. The
    whole download has FETCH_SECONDS, its connection and the answer's headers included, however slowly the host sends:
    an alarm ends it wherever it waits."""
    def too_long(_number, _frame):  # (no OSError: an attempt to connect that takes one goes on to the next address)
        raise JudgeError(f"the data could not be fetched: not within {FETCH_SECONDS} s")

    blocks, size = [], 0
    previous = signal.signal(signal.SIGALRM, too_long)
    signal.alarm(FETCH_SECONDS)
    try:
        with urllib.request.build_opener(NoRedirect).open(data["url"], timeout=60) as answer:
            while size <= data["fetched_bytes"]:
                block = answer.read(1 << 20)
                if not block:
                    break
                blocks.append(block)
                size += len(block)
    except (OSError, ValueError, http.client.HTTPException) as error:
        raise JudgeError(f"the data could not be fetched: {clean(str(error), 300)}") from None
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, previous)
    fetched = checked(b"".join(blocks), data["fetched_bytes"], data["fetched_sha256"], "what was fetched")
    if data["member"] is not None:
        try:
            with zipfile.ZipFile(io.BytesIO(fetched)) as archive, archive.open(data["member"]) as member:
                fetched = member.read(data["bytes"] + 1)
        except (OSError, ValueError, KeyError, zipfile.BadZipFile, RuntimeError) as error:
            raise JudgeError(f"the archive fetched does not hold the data: {clean(str(error), 300)}") from None
    return checked(fetched, data["bytes"], data["sha256"], "the data fetched")


def keep_data(data, blob):
    """The data kept as an image of one file, made without network from a folder that holds it."""
    folder = tempfile.mkdtemp(prefix="bee-data-")
    try:
        with open(os.path.join(folder, "data"), "wb") as f:
            f.write(blob)
        with open(os.path.join(folder, "Dockerfile"), "w", encoding="ascii") as f:
            f.write("FROM scratch\nCOPY data /data\n")
        made = docker("build", "-q", "--network", "none", "-t", data_label(data), folder)
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    if made.returncode != 0:
        raise JudgeError("the data could not be kept as an image: " + clean(made.stderr, 600))


def kept_data(data):
    """The data as the image step kept it, or None: read out of its image as bytes, and held to its fingerprint again."""
    label = data_label(data)
    if docker("image", "inspect", label).returncode != 0:
        return None
    made = docker("create", label, "/data")
    name = made.stdout.decode("ascii", "replace").strip()
    if made.returncode != 0 or not re.fullmatch(r"[0-9a-f]{12,64}", name):
        raise MachineFailure("failure of the judge's machine: the image that holds the data gives no container")
    try:
        archive = docker("cp", f"{name}:/data", "-")
    finally:
        docker("rm", "-f", name)
    try:
        with tarfile.open(fileobj=io.BytesIO(archive.stdout), mode="r:") as tar:
            member = tar.next()
            blob = tar.extractfile(member).read(data["bytes"] + 1) if member is not None and member.isreg() else None
    except (tarfile.TarError, OSError, AttributeError):
        blob = None
    if archive.returncode != 0 or blob is None:
        raise MachineFailure("failure of the judge's machine: the image that holds the data could not be read")
    return checked(blob, data["bytes"], data["sha256"], "the data kept at the image step")


def the_data(tip, manifest):
    """The data of a judgement: the tip's own file, or what the image step fetched; never fetched while judging."""
    data = manifest["data"]
    if "path" in data:
        try:
            blob = read_output(tip, data["path"], data["bytes"])
        except (Refusal, OSError) as error:
            raise JudgeError(f"the project's data ({data['path']}): {clean(str(error), 200)}") from None
        if blob is None:
            raise JudgeError(f"the project's tip holds no data ({data['path']})")
        return checked(blob, data["bytes"], data["sha256"], "the tip's data")
    blob = kept_data(data)
    if blob is None:
        raise JudgeError("the project's data is fetched at the image step (--image-only), which has not run on this machine")
    return blob


def image_of(manifest):
    label = container.build_image(IMAGES[manifest["image"]], os.environ.get("BEE_JUDGE_NETWORK"))
    return container.image_id(label)


def bare_image():
    """The image every phase runs in: one link and nothing else (the link to the root that the hive's mounts go
    through). Made here, without network, from an archive of that one entry. A program finds no file of any system
    there, no library and no text: it brings all it needs in the one file that is counted (it is linked statically),
    and what it did not bring does not exist."""
    if docker("image", "inspect", BARE).returncode != 0:
        archive = io.BytesIO()
        with tarfile.open(fileobj=archive, mode="w") as tar:
            link = tarfile.TarInfo(container.LINK.strip("/"))
            link.type, link.linkname, link.mode = tarfile.SYMTYPE, "/", 0o777
            tar.addfile(link)
        made = docker("import", "-", BARE, stdin=archive.getvalue())
        if made.returncode != 0:
            raise MachineFailure("failure of the judge's machine: the image the phases run in could not be made")
    return container.image_id(BARE)


def launcher_of(docker_, work):
    """What stands around a program in a container: two programs of the hive, never a line of the project's or of a
    candidate's, built in the judge's image and linked statically (a phase's container holds no library). `chrono`
    (chrono.c) starts a command and reads its times from the kernel; `gate` (gate.c) opens a phase's two files, shuts
    the system's calls and starts the program. Returns ({name: bytes}, the image's toolchain): each container is given
    copies of its own; the toolchain is the image's packages of TOOLCHAIN with their versions, from the image's own record
    (each machine makes its image from the packages of the day, so an image's id does not say what compiles in it)."""
    source = os.path.join(work, "launcher-source")
    for name, path in (("chrono.c", os.path.join(HERE, "chrono.c")), ("gate.c", GATE_SOURCE)):
        with open(path, "rb") as f:
            keep_file(source, name, f.read())
    compiler = "cc -O2 -std=gnu99 -Wall -Wextra -static"
    command = ["sh", "-c", f"{compiler} /source/chrono.c -o /output/chrono && {compiler} /source/gate.c -o /output/gate && "
                           "dpkg-query -W -f '${Package} ${Version}\\n' > /output/packages"]
    built = {}
    with bounded_folder(os.path.join(work, "launcher-out"), 16) as out:
        launch(docker_, command, [(source, "/source", True), (out, "/output", False)], 64, LAUNCHER_SECONDS, JudgeError, "the launcher's build")
        for name in ("chrono", "gate", "packages"):
            built[name] = left(out, name, 16 << 20, JudgeError, f"the launcher's build: /output/{name}")
            if not built[name]:
                raise JudgeError(f"the launcher's build left no /output/{name}")
    packages = built.pop("packages").decode("utf-8", "replace").splitlines()
    return built, sorted(line for line in packages if TOOLCHAIN.match(line))


def prepare(tip):
    """The image step: the image the manifest names, and the data when the manifest gives its address. The one step
    with network, before any candidate's code is on the machine."""
    manifest = read_manifest(tip)
    image = image_of(manifest)
    bare_image()
    data = manifest["data"]
    if "url" in data and kept_data(data) is None:
        log("fetching the project's data (the only download; held to the manifest's SHA-256)")
        keep_data(data, fetch(data))
        if kept_data(data) is None:
            raise JudgeError("the data was fetched and could not be kept")
    return image


# ---------------------------------------------------------------- containers: what each outcome means is said here

def measured(ran, token, label, blame, what):
    """The launcher's one line for the command it ran (chrono.c: times and memory read by the kernel, under a token
    the command never saw). Anything else is the judge's own failure: the command cannot write there. One case
    aside: a container that ended with status 137 and no line, which Docker's own record says the kernel ended for
    its memory (`oom_killed`, which container.Docker.launch hands back from that record): a host that ends a
    container's whole group when it passes its memory ended the launcher with it, and that is `blame`'s (for the
    tip, run once more: undecided). A 137 without that record (Docker restarted, a run cancelled) is the machine's.
    Whether a host short of memory as a whole sets that record too is not established (docs/relay-judge.md, "Memory")."""
    lines = [line for line in ran.stdout.decode("utf-8", "replace").splitlines() if line.strip()]
    try:
        m = json.loads(lines[0]) if ran.returncode == 0 and len(lines) == 1 else None
    except ValueError:
        m = None
    numbers = ("code", "signal", "user_s", "system_s", "wall_s", "maxrss_kb")
    if not isinstance(m, dict) or m.get("token") != token or m.get("label") != label \
            or any(type(m.get(key)) not in (int, float) for key in numbers):
        if ran.returncode == 137 and not lines and getattr(ran, "oom_killed", False) is True:
            raise undecided(blame, f"{what}: its container was ended by the kernel for its memory, the judge's launcher with it")
        raise JudgeError(f"{what}: the judge's launcher gave no measurement (its code: {ran.returncode})")
    return m


def outcome(m, cpu_most, wall, blame, what, said=b"", build=False):
    """What a measurement means, of a phase or of a build. Past its processor time, ended by a signal, or a status
    that is not 0: `blame`'s (Refusal: the candidate's doing; TipFault: the tip's side, where the first three are run
    once more before it is said: undecided, and so are the gate's own status and a build's 137: GATE_FAILED,
    KILLED_IN_A_BUILD). A candidate's program can end with either status itself: for a candidate they stay its
    refusal, as any other status is. Stopped by the clock while it
    had NOT used its processor time: behind the gate a phase has no call that waits and no signal that stops it, so
    the machine did not give it a processor; a build may also wait on its own processes. Neither is held against
    anyone: a failure to judge, after which the hive asks about the tip itself."""
    cpu = m["user_s"] + m["system_s"]
    # What the program wrote on its error output is a stranger's text: one line of it goes to the judge's own log, and
    # the reason, which the hive shows, says the step and how it ended alone.
    if said and (m["signal"] or m["code"]):
        log(f"{what}: its error output: {plain(said, 400)}")
    # A signal, the processor time, the memory: what the bytes do not decide alone (undecided: the tip's are run once
    # more). An exit status that is not 0: what they decide.
    if m["signal"] == signal.SIGKILL and m["wall_s"] >= wall - 1:
        if cpu > cpu_most:
            raise undecided(blame, f"{what}: stopped after {cpu:.1f} s of processor time; its bound is {cpu_most} s")
        raise JudgeError(f"{what}: stopped by the clock at {wall} s with {cpu:.1f} s of processor time used, within its bound of "
                         f"{cpu_most} s: the machine gave it no processor, or it waits for something; the judge cannot say which")
    if m["signal"]:
        killed = " (killed: past its memory bound, most likely)" if m["signal"] == signal.SIGKILL else ""
        raise undecided(blame, f"{what}: ended by signal {m['signal']}{killed}")
    if m["code"] == GATE_FAILED:
        raise undecided(blame, f"{what}: exit status {GATE_FAILED} (the gate could not set itself up, or the program said so)")
    if build and m["code"] == KILLED_IN_A_BUILD:
        raise undecided(blame, f"{what}: exit status {KILLED_IN_A_BUILD} (a process of the build was killed: past its memory bound, "
                               "most likely)")
    if m["code"]:
        raise blame(f"{what}: exit status {m['code']}")
    if cpu > cpu_most:
        raise undecided(blame, f"{what}: took {cpu:.1f} s of processor time; its bound is {cpu_most} s")


def how_it_differs(back, data):
    if len(back) != len(data):
        return f"{len(back)} bytes where the data holds {len(data)}"
    at = next(i for i in range(0, len(data), 1 << 16) if back[i:i + (1 << 16)] != data[i:i + (1 << 16)])
    at += next(i for i, (x, y) in enumerate(zip(back[at:at + (1 << 16)], data[at:at + (1 << 16)])) if x != y)
    return f"the same length, another byte at offset {at}"


def two_fit(megabytes_each, meminfo="/proc/meminfo"):
    """Whether two phases may run at once on this machine: a processor for each with as many left (PAIR_PROCESSORS), and
    the memory of both at their bound, with PAIR_SPARE_MB over. What cannot be read is a no: one after the other."""
    try:
        with open(meminfo, encoding="ascii") as f:
            free = next(int(line.split()[1]) for line in f if line.startswith("MemAvailable:")) // 1024
        processors = len(os.sched_getaffinity(0))
    except (OSError, ValueError, IndexError, StopIteration, AttributeError):
        return False
    return processors >= PAIR_PROCESSORS and free >= 2 * megabytes_each + PAIR_SPARE_MB


def remove_running(until):
    """docker rm -f of every container of this judgement (its label: main gives one where the judge's caller gave none), in
    the time there is until `until` (a second for each call at the least)."""
    def rest():
        return max(1, until - time.monotonic())

    try:
        listed = subprocess.run(["docker", "ps", "-aq", "--filter", "label=bee.judge=" + os.environ["BEE_JUDGE_LABEL"]],
                                capture_output=True, text=True, timeout=rest())
        if listed.returncode == 0 and listed.stdout.split():
            subprocess.run(["docker", "rm", "-f", *listed.stdout.split()], capture_output=True, timeout=rest())
    except (OSError, KeyError, subprocess.SubprocessError) as error:
        log("the judgement's containers could not be removed: " + clean(str(error), 300))


def together(steps, apart=0):
    """Steps of one side, run at the same time, each in a thread of its own and each to its own end whatever the others do;
    each is begun `apart` seconds after the one before. Returns, in the steps' order, (what the step returned, None) or
    (None, what it raised). A judge told to stop hears it in this thread alone, which only waits: it then begins no other
    step, removes the judgement's containers, again until every step begun has ended (one may have been about to start its
    own) and given its folder back, and lets the stop go on. A step's end is its own word, never the Thread's: in Python 3.12 (Ubuntu 24.04's) a join that a signal's handler interrupts marks
    a thread that still runs as ended."""
    ends, begun = [None] * len(steps), 0

    def run(number, step):
        try:
            end = (step(), None)
        except BaseException as error:  # noqa: BLE001 — handed to the caller, in the steps' order
            end = (None, error)
        ends[number] = end

    try:
        for number, step in enumerate(steps):
            if number:
                time.sleep(apart)
            begun += 1  # (counted first: a stop heard while it starts waits for it)
            try:
                threading.Thread(target=run, args=(number, step), daemon=True).start()
            except Exception:  # (no thread: no word of it will come)
                begun -= 1
                raise
        while None in ends:
            time.sleep(LOOK_SECONDS)
    except BaseException:
        signal.signal(signal.SIGTERM, signal.SIG_IGN)  # (the judgement ends here: a word to stop does not cut this short)
        until = time.monotonic() + STOP_SECONDS
        while None in ends[:begun] and time.monotonic() < until:
            remove_running(until)
            time.sleep(LOOK_SECONDS)
        raise
    return ends


class Judgement:
    """The containers of one judgement: the image builds run in, the bare image phases run in, the manifest's
    bounds, the work folder, the launcher and the gate."""

    def __init__(self, image, manifest, work):
        memory = f"{manifest['memory_mb']}m"
        self.docker, self.bare = container.Docker(image, memory=memory), container.Docker(bare_image(), memory=memory)
        self.manifest, self.work, self.count = manifest, work, 0
        self.builds = self.runs = 0  # every build and every phase started, a step of the tip's run once more included
        self.launcher, self.toolchain = launcher_of(self.docker, work)

    def folder(self, name):
        self.count += 1
        return os.path.join(self.work, f"{self.count:03d}-{name}")

    def launcher_in(self, folder):
        """This container's own copy of the launcher and the gate."""
        for name, binary in sorted(self.launcher.items()):
            keep_file(folder, name, binary, executable=True)
        return folder

    def timed(self, docker_, command, mounts, processes, seconds, cpu_most, blame, what, many=False):
        """One command under the hive's launcher, alone in a container, to its end or its clock: its measurement, once
        `outcome` has let it through. `seconds` is a bound on processor time; the clock is set above it (wall_of).
        `many`: the command starts processes of its own (a build). The launcher ends its own child alone, so the gate
        stands between them (gate --build): at the clock it ends every process of the container, and the launcher,
        whose own clock waits REAPER seconds more, reads its end and all their processor time."""
        wall, token = wall_of(seconds), secrets.token_hex(16)
        if many:
            command = ["/chrono/gate", "--build", str(wall)] + command
        entry = f"{token}\n{wall + REAPER if many else wall} 0\nrun\trun\t" + "\t".join(command) + "\n"
        try:
            ran = docker_.launch(["/chrono/chrono"], mounts, pids=processes, entry=entry.encode(), timeout_seconds=wall + REAPER + GRACE)
        except MachineFailure:
            raise
        except Refusal:  # the launcher stops its command at the clock; a container that outlives both is not the command's doing
            raise JudgeError(f"{what}: its container outlived the judge's own clock ({wall} s)") from None
        m = measured(ran, token, "run", blame, what)
        outcome(m, cpu_most, wall, blame, what, ran.stderr, build=many)
        return m

    def build(self, sources, blame, what):
        """A program as the tip's own script builds it from `sources`: the bytes of /out/run, read by the host. Those
        bytes are what the program weighs and what every phase is given a copy of. The build's bound is processor
        time, all its processes together, as a phase's is. Every build is given the same date (BUILD_DATE)."""
        self.builds += 1
        launcher = self.launcher_in(self.folder("launcher"))  # (a copy of its own: no folder is given to two containers)
        container.fixed_times(launcher)
        with bounded_folder(self.folder("out"), self.manifest["output_mb"]) as out:
            self.timed(self.docker, ["/usr/bin/env", BUILD_DATE, "/bin/sh", "/src/" + BUILD],
                       [(launcher, "/chrono", True), (sources, "/src", True), (out, "/out", False)],
                       self.manifest["build_processes"], self.manifest["build_seconds"], self.manifest["build_seconds"], blame, what, many=True)
            binary = left(out, "run", self.manifest["output_mb"] << 20, blame, what + ": /out/run")
        if not binary:
            raise blame(what + " left no /out/run")
        return binary

    def sees(self, root):
        """What a phase's container is given, all of it on that phase's own memory file system: the launcher and the
        gate, the program, the one file it reads, a folder to write in, and the three files of /etc a container
        always has, with fixed texts."""
        return ([(os.path.join(root, name), "/" + name, name != "out") for name in ("chrono", "program", "in", "out")]
                + [(os.path.join(root, "etc", name), "/etc/" + name, True) for name in container.ETC])

    def place(self):
        """One more phase, counted, and the folder it will have for itself."""
        self.runs += 1
        return self.folder("phase")

    def phase(self, program, phase, given, most, seconds, cpu_most, blame, what, root=None):
        """One phase of a program (its bytes), alone in a container of its own, on a memory file system of its own:
        the gate opens /in/<name> and creates /out/<name> (PHASES), shuts the system's calls, and starts
        `/program/run <phase>` with the two as its descriptors 3 and 4. The file system holds this phase's copies of
        everything the container sees, has room for `most` bytes of output and no more, and is unmounted when the
        phase ends. Returns the bytes the phase left, read by the host, and the launcher's measurement. (`root`: its
        folder, where the caller took it already: place.)"""
        name, wanted = PHASES[phase]
        root = root or self.place()
        os.mkdir(root)
        room = self.room(program, given, most)
        container.mount_point("mount", "-t", "tmpfs", "-o", f"size={room}m,nr_inodes=64,mode=0755,nosuid,nodev,uid={os.getuid()},gid={os.getgid()}",
                              "tmpfs", root)
        try:
            self.launcher_in(os.path.join(root, "chrono"))
            keep_file(os.path.join(root, "program"), "run", program, executable=True)
            keep_file(os.path.join(root, "in"), name, given)
            for file, text in container.etc_texts().items():  # (the judgement's host name, as Docker.launch gives it)
                keep_file(os.path.join(root, "etc"), file, text.encode("ascii"))
            container.open_folder(os.path.join(root, "out"))
            container.fixed_times(root)  # (access and modification times; the others are the kernel's, and the gate lets no call read any)
            m = self.timed(self.bare, ["/chrono/gate", f"/in/{name}", f"/out/{wanted}", "/program/run", phase], self.sees(root), 2,
                           seconds, cpu_most, blame, what)
            written = left(os.path.join(root, "out"), wanted, most, blame, f"{what}: /out/{wanted}")
        except BaseException:  # (what is in flight, a refusal or the judge's stop, stays what it is: container.give_back)
            container.give_back(root, quiet=True, what="a phase's memory file system", then="the judgement's own outcome stands")
            raise
        container.give_back(root, what="a phase's memory file system")
        if written is None:
            raise blame(f"{what} left no /out/{wanted}")
        return written, m

    def room(self, program, given, most):
        """The megabytes of a phase's memory file system."""
        return megabytes(most + len(given) + len(program) + sum(len(binary) for binary in self.launcher.values()))

    def encode(self, program, data, cpu_most, blame, what, root=None):
        return self.phase(program, "encode", data, len(data) + MESSAGE_ROOM, self.manifest["encode_seconds"], cpu_most, blame, what, root)

    def decode(self, program, message, size, cpu_most, blame, what, root=None):
        """The data a program gives back for a message: no more than `size` bytes and one are ever read of it."""
        return self.phase(program, "decode", message, size + 1, self.manifest["decode_seconds"], cpu_most, blame, what, root)

    def at_once(self, megabytes_each, runs):
        """Phases of one side (`runs`: functions of the folder each is given), in containers and folders of their own: at
        once where the machine has room for both (two_fit), begun PAIR_APART seconds one after the other; else one after the
        other. Gives what each returned, one by one and in their order, or raises what it raised: the first failure in order
        is the caller's answer, in both ways. One after the other, the next is run only once the caller asks for it; at once,
        every one has ended before the first is given. One of the tip's that wavered is run once more, alone (once_more); a
        candidate's never wavers (undecided)."""
        if not two_fit(megabytes_each):
            log("the machine has no room for two phases at once: one after the other")
            yield from (once_more(run) for run in runs)
            return
        # (the folders are taken here, in order: the threads share no count)
        for run, (ended, error) in zip(runs, together([lambda run=run, root=self.place(): run(root) for run in runs], PAIR_APART)):
            if isinstance(error, Wavered):
                error.__traceback__ = None  # (its frames hold what the phase was given, an encoding's data: not kept with it)
                ended = again(run, str(error))
            elif error is not None:
                raise error
            yield ended

    def encodings(self, program, data, cpu_most, blame, whats):
        """Encodings of the data, each named in `whats` (at_once): of each, the message and the launcher's measurement."""
        return self.at_once(self.manifest["memory_mb"] + self.room(program, data, len(data) + MESSAGE_ROOM),
                            [lambda root=None, what=what: self.encode(program, data, cpu_most, blame, what, root) for what in whats])

    def decodings(self, program, message, size, fingerprint, cpu_most, blame, whats):
        """Decodings of one message, each named in `whats` (at_once): of each, None where it gave the data back, else what it
        gave; and the launcher's measurement. A right answer is the data: it is let go at once, another decoder may still
        be running."""
        def decoding(what, root):
            back, m = self.decode(program, message, size, cpu_most, blame, what, root)
            return (None if gives_back(back, size, fingerprint) else back), m

        return self.at_once(self.manifest["memory_mb"] + self.room(program, message, size + 1),
                            [lambda root=None, what=what: decoding(what, root) for what in whats])


# ---------------------------------------------------------------- one judgement

def gives_back(back, size, fingerprint):
    """True if what a decoding gave back is the data, told by its length and SHA-256 alone: while a decoder runs, the
    judge holds no copy of the data, only those two (the bytes are let go, not wiped), but for the time it takes to read
    a right answer where another decoder still runs (together)."""
    return len(back) == size and hashlib.sha256(back).hexdigest() == fingerprint


def seconds_of(*measurements):
    return round(max(m["user_s"] + m["system_s"] for m in measurements), 2)


def judge(args, work):
    """One judgement, step by step (docs/relay-judge.md). Returns the report's figures; Refusal: code 1; JudgeError: code 2."""
    container.new_judgement()  # (its host name, the same in every container of it)
    STATE["step"], STATE["tip_retried"] = 1, 0
    manifest = read_manifest(args.tip)
    if any(not isinstance(path, str) or not PATH.fullmatch(path.rstrip("/")) or not under(path.rstrip("/"), manifest["program"])
           for path in args.task_file or []):
        raise JudgeError("the task lists a path that is not the program's")
    needed = budget(manifest)
    if needed > args.budget:
        raise JudgeError(f"the manifest's bounds add up to {needed} s, above the {args.budget} s a judgement of this project is given")
    tip_is_ready(args.tip, manifest)

    STATE["step"] = 2  # what can be told without running anything is told first
    tip_files = program_files(args.tip, manifest, JudgeError)
    if args.tip_itself:
        files = tip_files
    else:
        only_the_program_differs(args.tip, args.candidate, manifest["program"])
        files = program_files(args.candidate, manifest, Refusal)
    data = the_data(args.tip, manifest)

    STATE["step"] = 3  # the tip's build: given the tip's skeleton and its program, and not the data
    judgement = Judgement(image_of(manifest), manifest, work)

    def built(program, folder, blame, what):
        """(the program as its build left it, what its total is counted from: weighed_from)."""
        sources = sources_of(args.tip, manifest, program, judgement.folder(folder))
        key = weighed_from(sources, manifest, judgement.toolchain)
        return judgement.build(sources, blame, what), key

    # Each step of the tip's is run once more if it fails in a way its bytes do not decide (once_more), and only then
    # taken for the tip's fault.
    tip_program, tip_key = once_more(lambda: built(tip_files, "tip-sources", TipFault, "the tip's build"))

    # The tip's whole figure comes first, before anything of the candidate's is built or run: a failure on the tip's side
    # (TipFault) then has nothing of this candidate's in it, and the base may take it for that (it stops judging, and
    # charges no candidate).
    STATE["step"] = 4  # the tip's own figure, measured in this judgement as the candidate's is
    encode_most, decode_most = manifest["encode_seconds"], manifest["decode_seconds"]
    (tip_message, tip_time), (other, tip_again) = judgement.encodings(
        tip_program, data, tip_bound(encode_most), TipFault, ["the tip's first encoding", "the tip's second encoding"])  # (at_once runs one once more)
    if other != tip_message:  # R3 holds for the tip too: a tip whose figure moved would hand the next candidate a gain it did not make
        raise TipFault(f"the tip's own two encodings of the data are not the same bytes ({len(tip_message)} and {len(other)} bytes): "
                         "the project's program does not repeat, and nothing can be measured against it")
    del other
    size, fingerprint = len(data), hashlib.sha256(data).hexdigest()
    del data  # (no copy of the data in the judge while a decoder runs: its length and fingerprint only)
    # The tip decodes once, in every judgement: a tip whose decoder stopped working (another compiler, another machine)
    # is seen at the first judgement after, not when somebody asks.
    back, back_time = once_more(lambda: judgement.decode(tip_program, tip_message, size, tip_bound(decode_most), TipFault, "the tip's decoding"))
    if not gives_back(back, size, fingerprint):
        raise TipFault("the tip's own program does not give the data back: " + how_it_differs(back, the_data(args.tip, manifest)))
    del back
    tip_weight = len(tip_program)
    tip_measured = len(tip_message) + tip_weight
    if args.tip_itself:  # does the machine work, and the project's own tip: that was all of it
        return {"message_bytes": len(tip_message), "program_bytes": tip_weight, "total_bytes": tip_measured, "tip_total_bytes": tip_measured,
                "tip_measured_bytes": tip_measured, "weighed_from": tip_key, "tip_weighed_from": tip_key,
                "gain_total_bytes": 0.0, "sure_total_bytes": 0, "encode_seconds": seconds_of(tip_time, tip_again), "decode_seconds": seconds_of(back_time),
                "encode_memory_kb": max(tip_time["maxrss_kb"], tip_again["maxrss_kb"]), "decode_memory_kb": back_time["maxrss_kb"],
                "builds": judgement.builds, "runs": judgement.runs, "tip_retried": STATE["tip_retried"]}
    del tip_message
    # R5: a candidate gains on the least the tip was counted at, now or before, from the same build and data.
    tip_total = min([tip_measured] + [total for key, total in args.recorded or () if key == tip_key])

    STATE["step"] = 5  # the candidate's build (the tip's skeleton, its program, not the data); then R3: the same data twice
    program, key = built(files, "candidate-sources", Refusal, "the candidate's build")
    data = the_data(args.tip, manifest)  # (read again, and held to its fingerprint again)
    (message, first), (other, second) = judgement.encodings(program, data, encode_most, Refusal,
                                                            ["the candidate's first encoding", "the candidate's second encoding"])
    del data
    if other != message:
        raise Refusal(f"the candidate's two encodings of the same data are not the same bytes ({len(message)} and {len(other)} bytes): "
                      "a figure that changes from one run to the next is no figure")
    del other

    STATE["step"] = 6  # R1: each decoding sees the message alone, in a container that never held the data
    whats = [f"the candidate's {run} decoding" for run in ("first", "second")]
    times = []
    for what, (wrong, m) in zip(whats, judgement.decodings(program, message, size, fingerprint, decode_most, Refusal, whats)):
        if wrong is not None:  # (no decoder runs now, and none will: the data may be read again)
            raise Refusal(f"{what} does not give the data back: " + how_it_differs(wrong, the_data(args.tip, manifest)))
        times.append(m)

    STATE["step"] = 7
    weight = len(program)
    total = len(message) + weight
    return {"message_bytes": len(message), "program_bytes": weight, "total_bytes": total, "tip_total_bytes": tip_total,
            "tip_measured_bytes": tip_measured, "weighed_from": key, "tip_weighed_from": tip_key,
            # (rounded DOWN to a millionth: a gain is never written larger than it is)
            "gain_total_bytes": math.floor((1.0 - total / tip_total) * 1e6) / 1e6,
            # The proof: the candidate's exact total is below the tip's, both counted from outside both programs (the tip's
            # here, or in an earlier judgement of the same build and data where it was less), and the candidate's own was
            # the same at each of its runs. There is no noise to be beyond.
            "sure_total_bytes": 1 if total < tip_total else 0,
            "encode_seconds": seconds_of(first, second), "decode_seconds": seconds_of(*times),
            "encode_memory_kb": max(first["maxrss_kb"], second["maxrss_kb"]), "decode_memory_kb": max(m["maxrss_kb"] for m in times),
            # (every build and phase started; each step of the tip's run once more adds one of them, and is counted here too)
            "builds": judgement.builds, "runs": judgement.runs, "tip_retried": STATE["tip_retried"]}


def write_report(path, report):
    """The report, whole or not at all."""
    if not path:
        return
    folder = os.path.dirname(os.path.abspath(path))
    os.makedirs(folder, exist_ok=True)
    fd, temporary = tempfile.mkstemp(dir=folder, prefix=".relay-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(json.dumps(report, indent=1, sort_keys=True) + "\n")
        os.replace(temporary, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(temporary)
        raise


def recorded(text):
    """--recorded's value: (what a total was counted from, that total), as an earlier report gives them (weighed_from,
    total_bytes)."""
    match = RECORDED.fullmatch(text)
    if not match:
        raise argparse.ArgumentTypeError("KEY:BYTES, two whole numbers of an earlier report")
    return int(match.group(1)), int(match.group(2))


def stopped(number, frame):
    """SIGTERM's handler (the hive's judge_process, at the judgement's time, or a cancelled run): the judgement unwinds,
    and a second word to stop does not cut that short. Code 2."""
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
    sys.exit(2)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Bee's judge of the third kind: two phases, the second with the first's message alone.")
    parser.add_argument("--tip", required=True, help="the project's tip, written out (the base's tree)")
    parser.add_argument("--candidate", help="the candidate's tree, written out")
    parser.add_argument("--task-file", action="append", help="a file the task lists (repeat)")
    parser.add_argument("--budget", type=int, default=3600, help="seconds a whole judgement of this project is given")
    parser.add_argument("--tip-itself", action="store_true", help="the commit judged is the tip's: does the machine work?")
    parser.add_argument("--recorded", action="append", type=recorded, metavar="KEY:BYTES",
                        help="what an earlier judgement's total was counted from, and that total (repeat)")
    parser.add_argument("--workdir", help="where this judgement's folders are made")
    parser.add_argument("--json", help="where the report is written")
    parser.add_argument("--keep", action="store_true", help="keep the work folder")
    parser.add_argument("--image-only", action="store_true", help="prepare the image the tip's manifest names and the data it gives the address of, and stop")
    args = parser.parse_args(argv)
    if args.image_only:
        log("image ready: " + prepare(args.tip))
        return 0
    if not args.tip_itself and not args.candidate:
        raise JudgeError("--candidate is needed, unless --tip-itself")
    if args.workdir:
        os.makedirs(args.workdir, exist_ok=True)
    work = tempfile.mkdtemp(prefix="relay-", dir=args.workdir)
    os.chmod(work, 0o755)
    # A judgement that is told to end (a cancelled run) removes its containers, unmounts what it mounted and removes its
    # folder on the way out. Its containers are known by their label, its caller's or one drawn here (together).
    signal.signal(signal.SIGTERM, stopped)
    labelled = "BEE_JUDGE_LABEL" in os.environ
    os.environ.setdefault("BEE_JUDGE_LABEL", secrets.token_hex(16))
    try:
        figures = judge(args, work)
    finally:
        if not labelled:
            del os.environ["BEE_JUDGE_LABEL"]
        if args.keep:
            log(f"work folder kept: {work}")
        else:
            shutil.rmtree(work, ignore_errors=True)
    write_report(args.json, {"kind": "relay", "code": 0, **STATE, **figures})
    log(f"correct: {figures}")
    return 0


def stop(code, message, json_path, fault=None):
    """The judge stops (1 refused, 2 failure to judge): the reason on the error output, and in the report."""
    message = plain(message, 4000)  # (one line, no mention, no link: whatever the reason quotes)
    print(message, file=sys.stderr)
    try:
        write_report(json_path, {"kind": "relay", "code": code, "reason": message, **({"fault": fault} if fault else {}), **STATE})
    except (OSError, ValueError):
        pass
    return code


if __name__ == "__main__":
    where = next((sys.argv[i + 1] for i, word in enumerate(sys.argv[:-1]) if word == "--json"), None)
    try:
        sys.exit(main())
    except Refusal as refusal:
        sys.exit(stop(1, f"judge: REFUSED: {clean(str(refusal), 2000)}", where))
    except TipFault as error:
        sys.exit(stop(2, f"judge: failure to judge, on the tip's side (not the candidate's): {clean(str(error), 2000)}", where, "tip"))
    except JudgeError as error:
        sys.exit(stop(2, f"judge: failure to judge: {clean(str(error), 2000)}", where))
    except Exception:  # noqa: BLE001 — a defect of the judge itself: never a success, never a raw trace
        sys.exit(stop(2, "judge: internal error: " + clean(traceback.format_exc(), 3000), where))
