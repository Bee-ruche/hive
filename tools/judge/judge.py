#!/usr/bin/env python3
"""Bee's common judge: run a PR's code in containers and judge it from outside, for any project.

Specification: docs/common-judge.md. The common judge does what protects and depends on no project; the project's
PLUGIN (bee/judge/project.py, read from the PR's BASE, never from the PR) says how to build, which inputs to give, how
to verify and what to measure.

What the common judge guarantees, whatever the plugin:
- this program (the host) NEVER executes a file from the PR. Compilation, execution and instruction
  counting take place in containers without network, read-only, without privilege, limited to
  two processes for execution, which see only their inputs and an outputs folder;
- each side of inputs (« f », « z »…) has its own container: a harness never sees the inputs
  of another side; each scenario has its own, with its own outputs only, frozen (SHA-256) as soon as the
  container ends: the comparison reads only what was frozen; their order is drawn at each repetition;
- the seed of the inputs drawn at random is chosen here, AFTER compilation; the plugin perturbs the
  measurements' inputs at each repetition;
- processor time and memory are measured by the kernel (wait4) in the common judge's chrono launcher,
  compiled separately; the instruction count covers the harness's whole process and is read on the last
  line of Valgrind's own channel, apart from the harness's error output (chrono.c);
- the outputs are read only through reading.py (no link, no special file, bounded size);
- an analysis of the compiled objects (analysis.py) lists the suspicious constructs.

Usage:
  python3 tools/judge/judge.py --tooling BASE --image-only
  python3 tools/judge/judge.py --tooling BASE --source-a FOLDER --source-b FOLDER [--option KEY=VALUE]…
                              [--repetitions 10] [--warmup 1] [--no-instructions] [--instructions-prefix 131072]
                              [--json judge.json] [--seed HEX]
                              [--build-network host] [--budget SECONDS]
  --tooling: copy of the PR's BASE (its bee/judge/project.py is the plugin)
  --source-a / --source-b: repositories of the reference (A, the base) and of the candidate (B, the PR)
  --budget: the whole judgement's time; past it, or on SIGTERM, every container is removed and the judge stops with code 2,
            or 1 when the time ran out on B's own containers (too_slow)
Output: a JSON report in ab.py's format (measurements, metrics, instructions) plus a « judge » section.
Exit code: 0 if all of B's outputs are correct, 1 if the judge refuses B, 2 if the environment
is not suitable (Docker missing, a base that does not compile, an invalid plugin, a badly set-up judge), a failure of the machine
(Docker, its runtime, the image) included. With --json, judge.json says it in every case (judge.code, judge.outcome: ISSUES); its keys
and values are English (ruche-0148). What fails on the base's side is never B's refusal: before B is built (A's sources, its build), it
is the tip's fault (TipFault: judge.fault « tip »); in A's runs afterwards, a plain code 2.
"""

import argparse
import collections
import contextlib
import glob
import hashlib
import importlib.util
import json
import os
import platform
import random
import re
import secrets
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import analysis  # noqa: E402
import container  # noqa: E402
import inputs as inputs_module  # noqa: E402
import stats  # noqa: E402
from reading import JudgeError, MachineFailure, Outputs, Refusal, clean, freeze, log, plain, read_output, require  # noqa: E402

COMMON_VERSION = 5   # the tag judge-v5
JUDGE_VERSION = 3      # verdict.json's numbering: 2 = minizBee's judge (miniz-0031), 3 = the common judge (its tag in « common »)
ISSUES = {0: "correct", 1: "refusal", 2: "environment_error"}  # judge.json's judge.outcome for each exit code (ruche-0136)
FAILURE = {}  # what judge.json says when the judge stops (code 1 or 2): its path and the judge's identity, set by main
# A base holds its plugin at PLUGIN_PATH; its names are those below (docs/common-judge.md), its metrics' directions DIRECTIONS.
PLUGIN_PATH = os.path.join("bee", "judge", "project.py")
HIVE_FOLDER = "bee"  # what the project holds for the hive: the judge's plugin and whatever it reads, never a candidate's to change
DIRECTIONS = ("higher", "lower")  # a metric's direction: which value is the better
REQUIRED_ATTRIBUTES = ("NAME", "SOURCES", "REQUIRED_SOURCES", "TOOLING", "BASE_HEADERS", "BUILD",
                       "PREFIXES", "SIDES", "SCENARIOS", "INSTRUCTIONS", "METRICS")
REQUIRED_METHODS = ("corpus", "verification", "verify", "fixed", "repetition", "instructions", "scenario")
SURVEYS = (("symbols", "symbols.txt"), ("sections", "sections.txt"), ("disassembly", "disassembly.txt"))
OBJECT = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.+-]{0,127}\.o")
IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,63}")
PREFIX = re.compile(r"[A-Za-z][A-Za-z0-9]{0,30}_")  # a word followed by « _ »: an identifier boundary
ALLOWED_MAX = 64
SUSPICIOUS_MAX = 100  # judge.json lists at most this many suspicious constructs and counts the rest (suspicious_constructs_omitted)
# Each variant's build writes on a memory file system of its own (container.bounded): at most this many megabytes and files.
BUILD_MB, BUILD_FILES = 1024, 65536  # (at most two at once, A's and B's, both gone before any execution)
# The most read of B's listing with line numbers (located.txt): it only says where a hit is, and a longer one says nothing.
LOCATED_MOST = 32 << 20
# Kinds of suspicious construct, the most serious first: judge.json lists them in this order, and counts each kind (ruche-0117).
SEVERITY = ("incomplete_analysis", "architecture", "forbidden_call", "forbidden_symbol", "instruction", "bytes", "section", "symbol",
            "defined_symbol", "external_call", "source")
NEVER_ALLOWED = analysis.NEVER_ALLOWED
UNITS = (".c", ".S", ".s", ".cc", ".cpp", ".cxx")  # translation units: each must leave its object
ANALYSED_ARCHITECTURES = ("x86_64", "amd64")  # mnemonics and Valgrind preamble known to analysis.py
VALGRIND = ["/usr/bin/valgrind", "--tool=cachegrind", "--cache-sim=no", "--vgdb=no", "--cachegrind-out-file=/dev/null"]
COMMIT, HISTORY_MAX, REPO = re.compile(r"[0-9a-f]{40}"), 16, re.compile(r"[A-Za-z0-9-]+/(?!\.\.?$)[A-Za-z0-9_.-]+")


def common_tag(version=COMMON_VERSION):
    """The tag of this judge: judge-v<version>."""
    return f"judge-v{version}"


class TipFault(JudgeError):
    """A failure to judge on the TIP's side (A, the base): its sources (a link, a required source missing), the headers the
    judge takes from it, its build or its surveys failed or passed their time bound, before anything of the candidate's is
    built (B's files have only been read and copied). Still a 2 (the candidate is not judged), said as such in judge.json
    (`judge.fault`: « tip »), as the reference and relay kinds say it: the base then stops judging and charges no candidate.
    It is taken as the tip's; it does not prove the tip's code wrong (a time bound reached on a slow machine is the
    machine's). So is an analysis of A's build that could not be completed (analysed). What fails in A's runs, once B is
    built, is a plain JudgeError: the base then asks about the tip itself.
    Docker's own failure stays the machine's (MachineFailure)."""


class OutOfTime(BaseException):
    """The judgement's whole time is used up (--budget: `budget` True), or the judge's caller stopped it (SIGTERM). A
    BaseException, so that no plugin's « except Exception » holds it: every container is removed and every folder given back
    on the way out (container.Docker.launch, container.Execution.launch, main's finally), and the judge stops with code 2,
    unless the time ran out on the candidate's own doing (too_slow)."""

    def __init__(self, message, budget=False):
        super().__init__(message)
        self.budget = budget


# When the judgement's time (--budget) runs out, B's own containers (its build, its surveys, its executions, the one in flight
# included: container.SPENT) are weighed against A's, which do the same work on the same inputs, in the same number, A and B
# alternating: an honest candidate as fast as the base takes about as long, the base against itself (the hive's question
# about the tip) the same within one container in flight. The time ran out on B's doing, a refusal (« too slow »), when B's
# took at least TOO_SLOW times A's and TOO_SLOW_FLOOR seconds more, and at least half of the judgement's time: the time went to
# B's containers, not to the image, the plugin's corpus or A. Otherwise, or on the caller's SIGTERM, a failure to judge (2).
TOO_SLOW, TOO_SLOW_FLOOR = 2, 60


def too_slow(stopped, elapsed, spent):
    """What a judgement stopped by OutOfTime ends with: a Refusal when its time (--budget) ran out on B's doing (above), else
    `stopped` itself (code 2). `elapsed`: the judgement's seconds; `spent`: container.SPENT."""
    a, b = spent.get("A", 0.0), spent.get("B", 0.0)
    if getattr(stopped, "budget", False) and b >= TOO_SLOW * a + TOO_SLOW_FLOOR and b >= elapsed / 2:
        return Refusal(f"too slow: the judgement's time ran out, B's own containers having taken {b:.0f} s of its {elapsed:.0f} s, "
                       f"the base's {a:.0f} s for the same work")
    return stopped


def stopping():
    """From here on the judge only gives back what it holds and says how it stopped: neither its clock nor its caller's
    SIGTERM cuts that short (an exception left uncaught would exit with 1, a refusal's code)."""
    signal.alarm(0)
    for each in (signal.SIGALRM, signal.SIGTERM):
        signal.signal(each, signal.SIG_IGN)


def out_of_time(received, _frame):
    """The handler of SIGALRM (--budget) and SIGTERM: once only, so that the way out is not cut short again."""
    stopping()
    raise OutOfTime("the judgement's time is used up (--budget)" if received == signal.SIGALRM else "stopped by its caller (SIGTERM)",
                    budget=received == signal.SIGALRM)


# ------------------------------------------------------------------ plugin

def load_plugin(tooling, options):
    """Loads the tooling's plugin (the BASE's bee/judge/project.py) and checks that it keeps the contract."""
    path, parts = os.path.join(tooling, PLUGIN_PATH), PLUGIN_PATH.split(os.sep)
    if not os.path.isfile(path):
        raise JudgeError(f"plugin not found: {PLUGIN_PATH} in {tooling}")
    if any(os.path.islink(os.path.join(tooling, *parts[:i + 1])) for i in range(len(parts))):
        raise JudgeError(f"plugin {PLUGIN_PATH}: every component of its path must be a real folder or file, not a link")
    with open(path, "rb") as f:
        source = f.read()
    fingerprint = hashlib.sha256(source).hexdigest()
    spec = importlib.util.spec_from_file_location("bee_judge_plugin", path)
    module = importlib.util.module_from_spec(spec)
    # No bytecode written beside the plugin: the base is the judge's to read, never to change (its bee/judge/__pycache__
    # would make every candidate's tree differ from it where judges_files_untouched compares them). And none read: the
    # plugin runs compiled from the very bytes fingerprinted above, never from a compiled file found beside it (a
    # hash-based one is taken unchecked by Python's own loader).
    before, sys.dont_write_bytecode = sys.dont_write_bytecode, True
    try:
        exec(compile(source, path, "exec", dont_inherit=True), module.__dict__)  # noqa: S102
    finally:
        sys.dont_write_bytecode = before
    if not hasattr(module, "Project"):
        raise JudgeError("the plugin defines no class Project")
    plugin = module.Project(dict(options))
    missing = [a for a in REQUIRED_ATTRIBUTES if not hasattr(plugin, a)] + \
              [m for m in REQUIRED_METHODS if not callable(getattr(plugin, m, None))]
    if missing:
        raise JudgeError("incomplete plugin: " + ", ".join(missing))
    if any(not (isinstance(m, (tuple, list)) and len(m) == 3 and m[1] in DIRECTIONS) for m in plugin.METRICS):
        raise JudgeError("plugin's METRICS: (name, direction, unit) each, the direction higher or lower")
    exact, names = getattr(plugin, "EXACT", ()), [m[0] for m in plugin.METRICS]
    if not isinstance(exact, (tuple, list)) or any(not isinstance(n, str) or n not in names for n in exact) or len(set(exact)) != len(exact):
        raise JudgeError("plugin's EXACT: names of its METRICS, each once (the figures that are exact: the same at every run)")
    sides = tuple(plugin.SIDES)
    if not sides or any(not inputs_module.SIDE_ALLOWED.fullmatch(s) for s in sides) or len(set(sides)) != len(sides):
        raise JudgeError("plugin's SIDES invalid")
    for s, side in plugin.SCENARIOS.items():
        if side not in sides or not inputs_module.NAME_ALLOWED.fullmatch(s):
            raise JudgeError(f"invalid scenario in the plugin: {s}")
    if any(s not in plugin.SCENARIOS for s in plugin.INSTRUCTIONS):
        raise JudgeError("plugin's INSTRUCTIONS: unknown scenario")
    # Namespace and allowed functions: an empty or too short prefix would switch off two categories of
    # the objects' analysis (adversarial review of 28 October); the functions that deceive the measurement are never allowed.
    prefixes, allowed = tuple(plugin.PREFIXES), tuple(getattr(plugin, "ALLOWED", ()))
    if not prefixes or any(not isinstance(p, str) or not PREFIX.fullmatch(p) for p in prefixes):
        raise JudgeError("plugin's PREFIXES invalid: at least one prefix, each a word ending in « _ » (mz_, yaml_…)")
    covering = sorted(n for n in NEVER_ALLOWED if n.startswith(prefixes))
    if covering:
        raise JudgeError("plugin's PREFIXES: they would cover functions never allowed: " + ", ".join(covering))
    if len(allowed) > ALLOWED_MAX or any(not isinstance(n, str) or not IDENTIFIER.fullmatch(n) for n in allowed):
        raise JudgeError(f"plugin's ALLOWED invalid: at most {ALLOWED_MAX} function names")
    forbidden = sorted(set(allowed) & NEVER_ALLOWED)
    if forbidden:
        raise JudgeError("plugin's ALLOWED: functions never allowed: " + ", ".join(forbidden))
    if hasattr(plugin, "DIFF"):
        raise JudgeError("DIFF no longer exists: the diff analyzed is SOURCES' (adversarial review of 28 October)")
    for relative in list(plugin.TOOLING) + [plugin.BUILD]:
        if os.path.isabs(relative) or ".." in relative.split("/"):
            raise JudgeError(f"invalid tooling path in the plugin: {relative}")
    return plugin, fingerprint


# ------------------------------------------------------------------ preparation and build

def _no_link(repo, relative, blame=Refusal):
    """True if no component of repo/relative is a symbolic link and it is a regular file."""
    path = repo
    parts = relative.split(os.sep)
    for i, p in enumerate(parts):
        path = os.path.join(path, p)
        st = os.lstat(path)
        if stat.S_ISLNK(st.st_mode):
            raise blame(f"{relative}: symbolic link refused")
        if i < len(parts) - 1 and not stat.S_ISDIR(st.st_mode):
            return False
    return stat.S_ISREG(os.lstat(path).st_mode)


def copy_sources(repo, destination, patterns, required, blame=Refusal):
    """Copies the project's files (glob patterns relative to the root), refusing any symbolic link. A link or a required
    file missing is `blame`'s: the candidate's refusal for B, the tip's fault (TipFault) for the base's own files."""
    os.makedirs(destination, exist_ok=True)
    repo = os.path.abspath(repo)
    found = set()
    for pattern in patterns:
        if os.path.isabs(pattern) or ".." in pattern.split("/"):
            raise JudgeError(f"invalid sources pattern: {pattern}")
        for path in sorted(glob.glob(os.path.join(glob.escape(repo), pattern))):
            relative = os.path.relpath(path, repo)
            if relative in found or not _no_link(repo, relative, blame):
                continue
            target = os.path.join(destination, relative)
            os.makedirs(os.path.dirname(target), exist_ok=True)
            shutil.copyfile(path, target)
            found.add(relative)
    for r in required:
        if r not in found:
            raise blame(f"{r} not found in {repo}")
    return destination


def judges_files_untouched(tooling, source_b, plugin):
    """Refusal unless the candidate's tree (B) holds, at every file this judge takes from the base and runs, either
    nothing or exactly what the base holds there: its plugin (PLUGIN_PATH, which runs in this very process), its BUILD
    script, its TOOLING folders and the whole of the hive's folder (bee/), as `tooling` (the base the judge loads them from) holds them. The judge runs the
    base's and never judges B's, while the project integrates B's whole tree: an edit of them would reach the next
    judgement unjudged, the plugin outside any container. A project protects them (bee/**), and the reference and relay
    kinds hold the same of their own files; this holds it whatever the project's list says. B may hold nothing there only
    when it is a tree of its sources alone (sources_alone, as the meta-tests give it), which brings nothing to run; a
    tree that holds anything else holds the base's own there, a folder or a file it would remove included. The base's
    headers (BASE_HEADERS) are
    no part of it: a candidate may change a header of its own work, and the harness is compiled with the base's copy.
    Python's compiled files (a __pycache__ folder, a .pyc file) are left out of the base's side, which may hold its own;
    on the candidate's, any one there is its refusal: Python can load one in place of its source, or with no source."""
    def listing(root, relative, candidate=False):
        """{path below root: ("file", sha256) | ("link", target) | ("other", None)} for a file or a folder, links not
        followed, Python's caches left out (the base's own may hold them once its plugin was loaded); in the candidate's
        tree, one is a Refusal."""
        found, stack = {}, [os.path.join(root, relative)]
        while stack:
            path = stack.pop()
            try:
                mode = os.lstat(path).st_mode
            except FileNotFoundError:
                continue
            name = os.path.relpath(path, root)
            if os.path.basename(path) == "__pycache__" or path.endswith(".pyc"):
                if candidate:
                    raise Refusal(f"the candidate brings Python's compiled code where the judge takes its files from the base "
                                  f"({clean(name, 120)})")
                continue
            if stat.S_ISLNK(mode):
                found[name] = ("link", os.readlink(path))
            elif stat.S_ISDIR(mode):
                stack.extend(os.path.join(path, entry) for entry in os.listdir(path))
            elif stat.S_ISREG(mode):
                with open(path, "rb") as f:
                    found[name] = ("file", hashlib.sha256(f.read()).hexdigest())
            else:
                found[name] = ("other", None)
        return found

    # The whole of the hive's folder (bee/) too: the plugin may import a module beside it, run a corpus generator or
    # read a corpus there, on the host, none of which it names to the judge (the review of 2 December 2026).
    alone = sources_alone(source_b, plugin)
    for relative in [HIVE_FOLDER, PLUGIN_PATH, plugin.BUILD, *plugin.TOOLING]:
        theirs = listing(source_b, relative, candidate=True)
        if (theirs or not alone) and theirs != listing(tooling, relative):
            raise Refusal(f"the candidate changes or removes a file the judge itself takes from the base ({clean(relative, 120)})")


def sources_alone(source_b, plugin):
    """True when the candidate's tree holds nothing but files its plugin's SOURCES names (judged_paths), no folder or file
    of the judge's and nothing else: a tree of its sources alone, as a caller that judges sources gives it (the
    meta-tests), never a project's whole tree. An empty tree is one."""
    judged = judged_paths(source_b, plugin.SOURCES)
    return all(relative in judged for relative in tree_entries(source_b, False))


# The most entries (files, links, folders) of a tree the judge reads whole (outside_untouched): far above any project's.
TREE_ENTRIES_MOST = 400000


def judged_paths(repo, patterns):
    """The files of `repo` its SOURCES patterns name, as copy_sources finds them (glob, relative paths with « / »)."""
    repo, found = os.path.abspath(repo), set()
    for pattern in patterns:
        for path in glob.glob(os.path.join(glob.escape(repo), pattern)):
            found.add(os.path.relpath(path, repo).replace(os.sep, "/"))
    return found


def tree_entries(root, base):
    """{relative path (« / »): what} of every entry of a tree that is not a folder, no link followed: a file's size and
    whether it is executable, a link's target, anything else as such. A link to a folder is a link. The base's own
    repository (.git at its root, which judge.history makes: hive.with_history) and Python's compiled files are left
    out of the base's side, which may hold them; on the candidate's side they count as any entry. Past
    TREE_ENTRIES_MOST, a failure to judge for the base, the candidate's refusal for B."""
    seen, count = {}, 0
    for folder, folders, files in os.walk(root):
        if base:
            if folder == root and ".git" in folders:
                folders.remove(".git")
            folders[:] = [name for name in folders if name != "__pycache__"]
        for name in folders + files:
            count += 1
            if count > TREE_ENTRIES_MOST:
                if base:
                    raise JudgeError("the base's tree holds too many entries for this judge")
                raise Refusal("the candidate's tree holds too many entries to be read")
            path = os.path.join(folder, name)
            relative = os.path.relpath(path, root).replace(os.sep, "/")
            status = os.lstat(path)
            if stat.S_ISDIR(status.st_mode):
                continue
            if base and name.endswith(".pyc"):
                continue
            if stat.S_ISLNK(status.st_mode):
                seen[relative] = ("link", os.readlink(path))
            elif stat.S_ISREG(status.st_mode):
                seen[relative] = ("file", status.st_size, status.st_mode & 0o111 != 0)
            else:
                seen[relative] = ("other",)
    return seen


def outside_untouched(source_a, source_b, plugin):
    """Refusal unless the candidate's tree (B) is the base's (A) everywhere but at the files this judge judges: those
    its plugin's SOURCES name (in either tree) and those judges_files_untouched holds (bee/, the plugin, BUILD, TOOLING:
    the base's own, or nothing in a tree of its sources alone). The project integrates the whole tree a candidate gives, and the judge
    reads SOURCES alone: a file elsewhere (a build file, a configuration, a script) would land unjudged, as the
    reference, relay and proof kinds already refuse. Compared by kind, executable bit, a link's target and a file's
    bytes, no link followed; a file B removes is a change too. Folders are not compared (git keeps none of its own)."""
    judged = judged_paths(source_a, plugin.SOURCES) | judged_paths(source_b, plugin.SOURCES)
    own = [p.replace(os.sep, "/") for p in (HIVE_FOLDER, PLUGIN_PATH, plugin.BUILD, *plugin.TOOLING)]

    def outside(relative):
        return relative not in judged and not any(relative == p or relative.startswith(p.rstrip("/") + "/") for p in own)

    ours = {k: v for k, v in tree_entries(source_a, True).items() if outside(k)}
    theirs = {k: v for k, v in tree_entries(source_b, False).items() if outside(k)}
    changed = sorted(set(ours) ^ set(theirs)) or sorted(k for k in ours if ours[k] != theirs[k])
    if not changed:
        changed = [k for k in sorted(ours) if ours[k][0] == "file"
                   and not same_file_bytes(os.path.join(source_a, k), os.path.join(source_b, k))][:1]
    if changed:
        raise Refusal("the candidate changes a file this judge does not judge (outside its plugin's SOURCES, which alone are "
                      f"built and measured): {clean(changed[0], 120)}" + (f" and {len(changed) - 1} more" if len(changed) > 1 else ""))


def same_file_bytes(one, other):
    """True when the two files hold the same bytes (read by blocks)."""
    with open(one, "rb") as a, open(other, "rb") as b:
        while True:
            block = a.read(1 << 20)
            if block != b.read(1 << 20):
                return False
            if not block:
                return True


def copy_tooling(tooling, source_a, destination, plugin):
    """What the BASE gives the container: its tooling folders (TOOLING) and its headers (BASE_HEADERS).

    The base's headers are copied into /tooling/base/: the harness is compiled with them, not with
    the PR's (a macro slipped into a header of the PR cannot rewrite the harness)."""
    for relative in plugin.TOOLING:
        source = os.path.join(tooling, relative)
        if os.path.islink(source) or not os.path.isdir(source):
            raise JudgeError(f"tooling folder missing from the base: {relative}")
        shutil.copytree(source, os.path.join(destination, relative), symlinks=True,
                        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    copy_sources(source_a, os.path.join(destination, "base"), plugin.BASE_HEADERS, (), TipFault)
    return destination


def expected_objects(sources):
    """One object obj/<name>.o per translation unit (.c, .S, .cc…) copied from the variant's SOURCES.

    Two units of the same name in two folders cannot each leave its object: refused (listed as duplicates)."""
    seen = {}
    for folder, _, names in os.walk(sources):
        for n in names:
            root, extension = os.path.splitext(n)
            if extension in UNITS:
                seen.setdefault(root + ".o", []).append(os.path.relpath(os.path.join(folder, n), sources))
    duplicates = sorted(c for c, l in seen.items() if len(l) > 1)
    return set(seen), duplicates


def build(docker, plugin, sources, tooling, output, label, workdir):
    """Compiles a variant in the container (the base's BUILD script), then surveys its objects.

    The script's contract: the linked harness in <output>/execution, and EACH object of the project in
    <output>/obj/<name>.o (one per .c file of SOURCES). The analysis surveys (nm, objdump) are then produced
    by the common judge itself, on all these objects: a build script can neither omit
    nor empty them (adversarial review of 28 October)."""
    container.open_folder(output)
    failure = TipFault if label == "A" else Refusal  # (A is built first, before anything of B's)
    command = ["sh", "/tooling/" + plugin.BUILD, "/sources", "/tooling", "/output"]
    r = container.own_command(docker, command, [(sources, "/sources", True), (tooling, "/tooling", True), (output, "/output", False)],
                              64, 900, failure, f"the compilation of {label}", label)
    if r.returncode != 0:
        raise failure(f"the compilation of {label} failed: " + plain(r.stderr))
    obj_folder = os.path.join(output, "obj")
    if os.path.islink(obj_folder) or not os.path.isdir(obj_folder):
        raise failure(f"{label}: no obj/ folder after the build")
    objects = []
    try:  # (a folder the build left unreadable is the build's failure, as a missing one is)
        for n in sorted(os.listdir(obj_folder)):
            st = os.lstat(os.path.join(obj_folder, n))
            if not n.endswith(".o"):
                continue
            if not OBJECT.fullmatch(n) or not stat.S_ISREG(st.st_mode):
                raise failure(f"{label}: invalid object in obj/: {clean(n, 80)}")
            objects.append(n)
    except OSError as error:
        raise failure(f"{label}: obj/ cannot be read: {clean(error.strerror or str(error), 80)}") from None
    expected, duplicates = expected_objects(sources)
    if duplicates:
        raise failure(f"{label}: translation units of the same name (only one object possible in obj/): "
                      + ", ".join(clean(d, 80) for d in duplicates[:10]))
    missing = sorted(expected - set(objects))
    if missing:
        raise failure(f"{label}: source file(s) without an object in obj/ (not compiled or not surveyable): "
                      + ", ".join(clean(m, 80) for m in missing[:10]))
    if not objects:
        raise failure(f"{label}: no object in obj/")
    surveys_folder = container.open_folder(os.path.join(workdir, f"surveys-{label}"))
    # B's fourth survey, located.txt, only says where a new hit of the bytes is (analysis.where): a failure of it, or two
    # minutes passed, empties it, and the hit is then said by its section and offset alone; it counts nothing. A's
    # would say nothing (only what B adds is described): it is not made.
    script = ('umask 000 && cd /build/obj && nm -P -A "$@" > /surveys/symbols.txt'
              ' && objdump -h "$@" > /surveys/sections.txt && objdump -d --no-show-raw-insn "$@" > /surveys/disassembly.txt'
              + (' && { timeout 120 objdump -d -l --no-show-raw-insn "$@" ../execution > /surveys/located.txt 2>/dev/null'
                 ' || : > /surveys/located.txt; }' if label == "B" else ''))
    r = container.own_command(docker, ["sh", "-c", script, "surveys"] + objects,
                              [(output, "/build", True), (surveys_folder, "/surveys", False)], 64, 900, failure, f"{label}: analysis surveys", label)
    if r.returncode != 0:
        raise failure(f"{label}: analysis surveys failed: " + plain(r.stderr))
    try:  # (what the build left, read: a link, a special file, a file missing or too large is `failure`'s)
        surveys = {key: require(surveys_folder, name, 256 << 20).decode("utf-8", "replace") for key, name in SURVEYS}
        for o in objects:  # each object is in each survey (objdump: « <object>:     file format … »)
            if not any(line.startswith(o + ":") for line in surveys["disassembly"].splitlines()) or \
               not any(line.startswith(o + ":") for line in surveys["sections"].splitlines()):
                raise JudgeError(f"{label}: {o} missing from the analysis surveys: judge badly set up")
        surveys["objects"] = [(o, require(obj_folder, o)) for o in objects]
        surveys["program"] = [("execution", require(output, "execution"))]
        try:  # (only says where: a listing missing or too large says nothing, and counts nothing)
            surveys["located"] = (read_output(surveys_folder, "located.txt", LOCATED_MOST) or b"").decode("utf-8", "replace") if label == "B" else ""
        except Refusal:
            surveys["located"] = ""
    except Refusal as error:
        if failure is Refusal:
            raise
        raise failure(f"{label}: {error}") from None
    return surveys


def analysed(surveys, texts, plugin):
    """analysis.analyse of the two builds. An analysis it could not complete (analysis.Unbounded) accepts nothing: B's is a
    refusal; A's, the base's, a failure to judge on the tip's side (TipFault)."""
    try:
        return analysis.analyse(surveys["A"], surveys["B"], texts["A"], texts["B"],
                                prefixes=plugin.PREFIXES, allowed_set=getattr(plugin, "ALLOWED", ()), located_most=SUSPICIOUS_MAX)
    except analysis.Unbounded as error:
        if error.side == "A":
            raise TipFault(f"A: the analysis of the compiled code was not completed: {error}") from None
        raise Refusal(f"B: the analysis of the compiled code was not completed: {error}") from None


NEVER = ("forbidden_call", "forbidden_symbol")  # the kinds of suspicious construct that refuse B (refuse_never_allowed)


def refuse_never_allowed(suspects):
    """Refusal where B calls or defines, and the base does not, a function of analysis.NEVER_ALLOWED: they serve to deceive
    the measurement (the clock, other programs, descriptors, limits, waiting), never to compute, and no plugin may allow one.
    Before anything of B's runs. (Until the review of 2 December 2026 they were suspicious constructs that only withdrew the
    trust in the measurements, as every other kind still does.)"""
    names = sorted({s["detail"].split(" ", 1)[0] for s in suspects if s["type"] in NEVER})
    if names:
        raise Refusal("B calls or defines a function that is never allowed (analysis.NEVER_ALLOWED): "
                      + ", ".join(clean(n, 64) for n in names[:10]) + (f" and {len(names) - 10} more" if len(names) > 10 else "")
                      + " (a name B defines counts too, even local to its file: rename it)")


COUNT_STOPS = ("valgrind_preamble",)  # what suspends the instruction count: refused where it is taken (refuse_count_stops)


def refuse_count_stops(suspects):
    """Refusal where B holds, more often than the base, the preamble of Valgrind's client requests (an `instruction` or
    `bytes` suspect of that word), in a judgement that counts instructions (the plugin's INSTRUCTIONS, not
    --no-instructions): it has no use in a computing library. Where nothing is counted it stays a
    suspicious construct, as every other kind."""
    found = sorted({s["detail"].split(":", 1)[0] for s in suspects
                    if s["type"] in ("instruction", "bytes") and s["detail"].split(":", 1)[0] in COUNT_STOPS})
    if found:
        raise Refusal("B holds what suspends the instruction count, more often than the base, in a judgement that counts "
                      "instructions: " + ", ".join(found))


def texts_of(folder):
    """The judged files of a variant (those copied from SOURCES), whole: {relative path: text} (latin-1 keeps every byte)."""
    result = {}
    for root, _, names in os.walk(folder):
        for n in names:
            with open(os.path.join(root, n), encoding="latin-1") as f:
                result[os.path.relpath(os.path.join(root, n), folder)] = f.read()
    return result


# ------------------------------------------------------------------ execution

def prepare(workdir, name, inputs, sides):
    """Writes the inputs, one folder per side; returns {side: folder}."""
    inputs_module.check_inputs(inputs, sides)
    folders = {}
    for s in sides:
        folders[s] = os.path.join(workdir, secrets.token_hex(8))  # a neutral name, the same kind in every mode
        inputs_module.write(folders[s], [e for e in inputs if e.side == s], sides)
    return folders


def outputs_of(workdir, name, sides):
    return {s: container.open_folder(os.path.join(workdir, secrets.token_hex(8))) for s in sides}


def launch_by_side(run, variant, folders, outputs, plans, order, **options):
    """One container per scenario, in the drawn order (ruche-0036), its outputs on /outputs as in verification (a neutral
    folder, then <side>/<scenario>), frozen as soon as the container ends. Returns (measurements, an Outputs that reads only the frozen)."""
    measurements, commands, frozen = {}, {s: (side, command) for side, plan in plans.items() for s, command in plan}, {side: {} for side in outputs}
    for label in order:
        side, command = commands[label]
        folder = container.open_folder(os.path.join(os.path.dirname(outputs[side]), secrets.token_hex(8)))
        measurements.update(run.launch(variant, folders[side], folder, [(label, command)], **options))
        frozen[side][label] = "folder"
        frozen[side].update((f"{label}/{k}", e) for k, e in freeze_of(variant, folder).items())
        os.rename(folder, os.path.join(outputs[side], label))
    return measurements, Outputs(outputs, frozen=frozen, blame=blame_of(variant))


def blame_of(variant):
    """What fails in a variant's run, once B is built: B's is a refusal; A's, the base's, a failure to judge (the base then
    asks about the tip itself), never the candidate's refusal (container.Execution.launch says the same of its containers)."""
    return JudgeError if variant == "A" else Refusal


def freeze_of(variant, folder):
    """freeze of the outputs a variant's container left: what cannot be read is blame_of(variant)'s."""
    try:
        return freeze(folder)
    except Refusal as error:
        if blame_of(variant) is Refusal:
            raise
        raise blame_of(variant)(f"{variant}: {error}") from None


def step(name, variants, order, measurements):
    """A step of judge.json: order of the variants and of the scenarios, processor time of each scenario (wait4, chrono)."""
    return {"step": name, "variants": "".join(variants), "order": list(order), "cpu_time_s": {
        v: {s: round(m[s]["user_s"] + m[s]["system_s"], 6) for s in order} for v, m in sorted(measurements.items())}}


def rounds_of(rng, inputs):
    """The verification inputs in an order drawn from the judge's seed, round after round: each passes once per round."""
    while inputs:
        order = list(inputs)
        rng.shuffle(order)
        yield from order


def rename(rng, inputs):
    """Inputs as written in every mode, shuffled and renamed (e0000…); also the new name of each input, in the given order."""
    order, neutral = list(range(len(inputs))), [""] * len(inputs)
    rng.shuffle(order)
    for rank, i in enumerate(order):
        neutral[i] = f"e{rank:04d}"
    return [inputs[i]._replace(name=neutral[i]) for i in order], neutral


def apart(rng, rounds, how_many, names):
    """`how_many[side]` verification inputs per side from `rounds[side]`, shuffled and renamed (e0000…) as every input is,
    to be run again in a measured mode, in containers of their own that are neither timed nor counted. Returns (inputs,
    {(side, written name): the same input's name in verification, `names`})."""
    addition = [next(rounds[s]) for s, k in how_many.items() for _ in range(k)]
    inputs, neutral = rename(rng, addition)
    return inputs, {(e.side, neutral[j]): names[(e.side, e.name)] for j, e in enumerate(addition)}


def run_apart(run, workdir, label, inputs, mixed, sides, plans, order, verifications, scenarios, **options):
    """The verification inputs `apart` drew, run again in the measured modes `plans` names (one container per scenario,
    launched exactly as a timed or counted one: the same command, mounts and launcher), for A and for B, so that both
    variants take the same work and time. `verifications`: {variant: its verification's Outputs, frozen}. A's outputs
    say what each scenario writes for each input (expected_paths: a part of what A wrote in verification, each output as
    it was there; A's run ending otherwise than with 0, as its verification did, is already a failure to judge,
    container.Execution); B's must be, in each scenario, the same listing as A's, by name and kind, and for each input
    exactly A's paths, each byte for byte its own output in verification (same_outputs): anything else is B's refusal.
    Neither timed nor counted: an output recognised and answered from a table here gains nothing. Returns (outputs
    compared, the containers' measurements by variant, for the step's record)."""
    folders = prepare(workdir, label, inputs, sides)
    raw, outputs = {}, {}
    for v in "AB":
        raw[v], outputs[v] = launch_by_side(run, v, folders, outputs_of(workdir, f"outputs-{label}-{v}", sides), plans, order, **options)
    expected = expected_paths(verifications["A"], outputs["A"], mixed, scenarios)
    compared = same_outputs(expected, verifications["B"], outputs["B"], outputs["A"], scenarios)
    for v in "AB":
        outputs[v].check_unchanged()
    erase(outputs["A"], outputs["B"], folders)
    return compared, raw


OUTPUT_NAME = re.compile(r"(e[0-9]{4,})(\..*)?", re.ASCII | re.DOTALL)  # an input's output: its written name, then any suffix


def outputs_by_input(frozen):
    """A variant's outputs, as frozen: {(side, written name): [paths relative to the side's folder]}."""
    index = {}
    for side, fingerprint in frozen.items():
        for path, e in fingerprint.items():
            m = OUTPUT_NAME.fullmatch(path.rpartition("/")[2])
            if m and e != "folder":
                index.setdefault((side, m.group(1)), []).append(path)
    return index


def written_in(written, side, name, scenario):
    """The paths, relative to a scenario's folder, a variant wrote there for one input (`written`: outputs_by_input)."""
    return {p[len(scenario) + 1:] for p in written.get((side, name), []) if p.startswith(scenario + "/")}


def listing(outputs, side, scenario):
    """Everything a variant left in a scenario's folder, as frozen: {path below it: « file », « folder » or « other » (a link,
    a special file)}, every name."""
    kinds = {}
    for path, e in outputs.frozen[side].items():
        if path.startswith(scenario + "/"):
            kinds[path[len(scenario) + 1:]] = e if e in ("folder", "other") else "file"
    return kinds


def expected_paths(verification, outputs, mixed, scenarios):
    """What each verification input run again in a measured mode (run_apart) must leave, in each scenario of its side: the
    paths A, the base, wrote there for it. A mode writes, for an input, a fixed part of what verification writes, the same
    for A and B (docs/common-judge.md: a scenario may write only its own part, minizBee's decompression its d/ and e/ of
    the d/, e/, ds/, es/ verification writes). A's part must hold at least one path, each one A wrote for the input in
    verification (its name there in place of its name in verification), each output byte for byte A's own there (one cut
    short, by a run killed or a partial write, would lower what B is held to); else a failure to judge. A file A left out
    altogether cannot be told from a mode that does not write it: that stays (docs/common-judge.md). `verification`: A's
    verification, frozen. Returns {(side, name, scenario): {path there: its path in verification}}."""
    index, written, expected = outputs_by_input(verification.frozen), outputs_by_input(outputs.frozen), {}
    for (side, name), verification_name in mixed.items():
        renamed = {}
        for relative in index.get((side, verification_name), []):
            head, bar, last = relative.rpartition("/")
            renamed[f"{head}{bar}{name}{last[len(verification_name):]}"] = relative
        for s in (s for s, c in scenarios if c == side):
            found = written_in(written, side, name, s)
            if not found or not found <= set(renamed):
                raise JudgeError(f"scenario {s}: A (the base) wrote, for a verification input, "
                                 + (f"an output it did not write in verification ({clean(sorted(found - set(renamed))[0], 120)})"
                                    if found else "no output") + ": the base's harness breaks the contract of its modes")
            for path in sorted(found):
                if outputs.frozen[side][f"{s}/{path}"] != verification.frozen[side][renamed[path]]:
                    raise JudgeError(f"scenario {s}: A's (the base's) output {clean(path, 120)} of a verification input differs from its "
                                     "own in verification (cut short, or its harness breaks the contract of its modes)")
            expected[(side, name, s)] = {p: renamed[p] for p in sorted(found)}
    return expected


def same_outputs(expected, verification, outputs, base, scenarios):
    """B's outputs of the verification inputs run again in a measured mode (run_apart): in each scenario, everything it left
    there (every name, every kind: file, folder, link or special file) as A, the base, left it there (`base`), by path
    and kind; for each input, exactly the paths A wrote for it (expected_paths), each, byte for byte, B's own output in
    verification at that path. Anything else is B's refusal. Returns the number compared."""
    for s, side in scenarios:
        theirs, ours = listing(outputs, side, s), listing(base, side, s)
        if theirs != ours:
            more = sorted(set(theirs) - set(ours))
            missing = sorted(set(ours) - set(theirs))
            other = sorted(p for p in set(theirs) & set(ours) if theirs[p] != ours[p])
            raise Refusal(f"scenario {s}: B left other outputs than the base leaves in that mode ("
                          + "; ".join(([f"missing: {clean(missing[0], 120)}"] if missing else [])
                                      + ([f"more: {clean(more[0], 120)}"] if more else [])
                                      + ([f"another kind: {clean(other[0], 120)}"] if other else [])) + ")")
    written, compared = outputs_by_input(outputs.frozen), 0
    for (side, name, s), paths in expected.items():
        found = written_in(written, side, name, s)
        if found != set(paths):
            missing, more = sorted(set(paths) - found), sorted(found - set(paths))
            raise Refusal(f"scenario {s}: B wrote other outputs for a verification input than the base writes in that mode ("
                          + "; ".join(([f"missing: {clean(missing[0], 120)}"] if missing else [])
                                      + ([f"more: {clean(more[0], 120)}"] if more else [])) + ")")
        for path, relative in paths.items():
            if outputs.written(side, f"{s}/{path}") != verification.written(side, relative):
                raise Refusal(f"scenario {s}: B's output differs from its output in verification for the same input")
            compared += 1
    return compared


def variant(build_folder, folder):
    """/variant: the harness alone, copied (no link followed) into a folder of the judge, which sets its times."""
    os.makedirs(folder)
    with open(os.path.join(folder, "execution"), "wb") as f:
        f.write(require(build_folder, "execution"))
    os.chmod(os.path.join(folder, "execution"), 0o755)
    os.chmod(folder, 0o755)
    return folder


def erase(*groups):
    for group in groups:
        for folder in (group.values() if isinstance(group, dict) else group):
            container.remove_tree(folder)


def cleared(keep, workdir, quiet=False):
    """The work folder at the judgement's end: kept with --keep (its builds' memory file systems already given back), else
    removed, and what cannot be removed is an error (container.remove_tree; `quiet`: an outcome is already in flight)."""
    container.give_back_left(quiet)  # (a build folder not given back while an outcome was in flight: given back now)
    if keep:
        log(f"work folder kept: {workdir}")
    else:
        container.remove_tree(workdir, quiet=quiet)


def counted_integer(n):
    if not isinstance(n, int) or isinstance(n, bool) or n < 0:
        raise JudgeError("the plugin must return a number of outputs compared (a positive integer)")
    return n


def require_coverage(outputs_b, inputs, step):
    """Each input must have had at least one output of B read by the plugin during the step."""
    forgotten = [e.name for e in inputs if not outputs_b.covers(e.side, e.name)]
    if forgotten:
        raise JudgeError(f"{step}: the plugin read no output of B for {len(forgotten)} input(s) "
                         f"({', '.join(forgotten[:5])}): judge badly set up")


# ------------------------------------------------------------------ declared history

def fetch_history(tooling, text, token=None, budget=600):
    """Fetches into the base's repository the commits its plugin reads (--history), with their trees and blobs but
    no history. Each must be in the base's ancestry, as GitHub's compare API on the calling repository
    (GITHUB_REPOSITORY) says (identical or behind), all checked before any fetch; checks and fetches share one time
    budget. A caller runs it in its own step (--history-only), the only call of judge.py given a token (GH_TOKEN,
    passed to gh alone), before anything loads the plugin and before the PR."""
    commits, repo = sorted(set(text.split())), os.environ.get("GITHUB_REPOSITORY", "")
    if len(commits) > HISTORY_MAX or not all(COMMIT.fullmatch(c) for c in commits):
        raise JudgeError(f"history: at most {HISTORY_MAX} full commit SHAs (40 hexadecimal digits), separated by blanks")
    if not commits:
        return []
    end = time.monotonic() + budget

    def launch(command, env=None):
        try:
            return subprocess.run(command, capture_output=True, text=True, errors="replace", env=env,
                                  timeout=max(0.01, end - time.monotonic()))
        except subprocess.TimeoutExpired:
            raise JudgeError(f"history: checks and fetches exceeded their budget of {budget} s")
        except OSError as e:
            raise JudgeError(f"history: {command[0]} unavailable ({clean(str(e), 200)})")
    base = launch(["git", "-C", tooling, "rev-parse", "HEAD"]).stdout.strip()
    if not REPO.fullmatch(repo) or not COMMIT.fullmatch(base):
        raise JudgeError("history: the calling repository (GITHUB_REPOSITORY, owner/name) and the base's commit are required")
    for c in commits:
        r = launch(["gh", "api", f"repos/{repo}/compare/{base}...{c}", "--jq", ".status"],
                   {**os.environ, "GH_TOKEN": token} if token else None)
        if r.returncode != 0 or r.stdout.strip() not in ("identical", "behind"):
            raise JudgeError(f"history: {c} is not in the ancestry of the base ({clean(r.stdout.strip() or r.stderr, 300)})")
    for c in commits:
        r = launch(["git", "-C", tooling, "fetch", "--quiet", "--no-tags", "--depth=1", "origin", f"{c}:refs/bee/history/{c}"])
        if r.returncode != 0:
            raise JudgeError(f"history: commit {c} not fetched from the base's origin: " + clean(r.stderr, 500))
    return commits


# ------------------------------------------------------------------ program

def counts_instructions(plugin, args):
    """Whether this judgement counts instructions: the plugin names scenarios to count (INSTRUCTIONS), and neither
    --no-instructions nor an --instructions-prefix of 0 (nothing to count) says otherwise."""
    return bool(plugin.INSTRUCTIONS) and not args.no_instructions and args.instructions_prefix > 0


def light_inputs(by_side, scenarios, instructions, most):
    """(light, without_apart): for each side an instruction-count scenario measures, its verification inputs no longer than
    `most` (--instructions-prefix, never the prefix drawn: drawn_prefix), which run again under the counter; and the
    instruction-count scenarios whose side has none. The same at every judgement of the same candidate."""
    light = {s: [e for e in l if max(len(e.data), e.size) <= most]
             for s, l in by_side.items() if s in {scenarios[c] for c in instructions}}
    return light, sorted(c for c in instructions if not light.get(scenarios[c]))


def drawn_prefix(seed, most):
    """The length of the counted inputs' prefix for one judgement (--instructions-prefix is its most): drawn from the
    judge's seed (drawn after the builds), between half of it and all of it, from a generator of its own so that the
    inputs' draw is unchanged. It bounds only how much of the counted inputs is given: which inputs and scenarios are
    counted (the light verification inputs run again under the counter) is read on --instructions-prefix itself, the
    same at every judgement. A most of 0 or less is none, as before."""
    if most <= 0:
        return 0
    draw = random.Random(int.from_bytes(hashlib.sha256(b"instructions-prefix\0" + seed).digest(), "big"))
    return draw.randint((most + 1) // 2, most)


def options_of(given):
    options = {}
    for o in given or []:
        if "=" not in o:
            raise JudgeError(f"invalid option (KEY=VALUE expected): {o}")
        key, value = o.split("=", 1)
        options[key.strip()] = value.strip()
    return options


def main(argv=None):
    parser = argparse.ArgumentParser(description="Bee's common judge (see the module's help).")
    parser.add_argument("--tooling", required=True, help="copy of the PR's BASE (plugin bee/judge/project.py)")
    parser.add_argument("--source-a")
    parser.add_argument("--source-b")
    parser.add_argument("--image-only", action="store_true",
                        help="builds the container's image (with network, before the PR) and prints its label")
    parser.add_argument("--history-only", action="store_true",
                        help="checks and fetches the declared history (--history) into the base, without loading the plugin")
    parser.add_argument("--history", default="", help="with --history-only: commits fetched into the base")
    parser.add_argument("--judge-source", help="REPO@COMMIT of this judge's code, recorded in judge.json")
    parser.add_argument("--base", help="commit of A, recorded in judge.json")
    parser.add_argument("--head", help="commit of B, recorded in judge.json")
    parser.add_argument("--workdir", help="folder of the work directory (a size-bounded tmpfs, for one)")
    parser.add_argument("--option", action="append", default=[], help="plugin option, KEY=VALUE (repeatable)")
    parser.add_argument("--repetitions", type=int, default=10)
    parser.add_argument("--warmup", type=int, default=1)
    parser.add_argument("--no-instructions", action="store_true")
    parser.add_argument("--instructions-prefix", type=int, default=131072)
    parser.add_argument("--instructions-threshold", type=float, default=0.002)
    parser.add_argument("--json")
    parser.add_argument("--seed", help="hexadecimal seed (local reproduction); default: drawn at random")
    parser.add_argument("--order-seed", help="hexadecimal seed of the scenarios' order (local reproduction); default: drawn at random, separately")
    parser.add_argument("--build-network", help="docker build's network ('host' without Docker's bridge)")
    parser.add_argument("--memory", default="4g")
    parser.add_argument("--keep", action="store_true")
    parser.add_argument("--budget", type=int, help="seconds the whole judgement is given (the hive's: judge.timeout_seconds less its "
                                                   "margin); past them, the judge stops with code 2 (OutOfTime); default: no bound")
    args = parser.parse_args(argv)
    if args.repetitions < 1 or args.warmup < 0:
        parser.error("--repetitions: at least 1; --warmup: at least 0")
    if args.instructions_prefix < 0:
        parser.error("--instructions-prefix: 0 (nothing counted) or more")
    if args.budget is not None and args.budget < 1:
        parser.error("--budget: at least 1 second")
    if args.history and not args.history_only:
        parser.error("--history requires --history-only")
    if any(c is not None and not COMMIT.fullmatch(c) for c in (args.base, args.head)):
        parser.error("--base, --head: full commits (40 hexadecimal digits)")
    # Defence in depth: the plugin, loaded later in this process, does not find GH_TOKEN in os.environ (the value
    # stays in /proc/<pid>/environ: a caller gives the token to the --history-only call alone).
    token = os.environ.pop("GH_TOKEN", None)
    FAILURE.update(json=args.json, judge={"version": JUDGE_VERSION, "common": common_tag(), "source": args.judge_source,
                                          "base": args.base, "head": args.head})
    if args.history_only:
        print(" ".join(fetch_history(os.path.abspath(args.tooling), args.history, token)))
        return 0

    beginning, start = time.time(), time.monotonic()
    container.SPENT.clear()
    if args.budget is not None and not args.image_only:
        # One clock for the whole judgement: the containers' own bounds (900 s for a build, 1800 s for a scenario…) are far
        # above any judgement's time once added up, and depend on the plugin. At the clock, code 2, unless B's own containers
        # took the time (too_slow): B's refusal.
        signal.signal(signal.SIGALRM, out_of_time)
        signal.alarm(args.budget)
    try:
        return judged(args, parser, beginning)
    except OutOfTime as stopped:
        raise too_slow(stopped, time.monotonic() - start, container.SPENT) from None
    finally:
        signal.alarm(0)


def judged(args, parser, beginning):
    """The judgement itself (main, once its clock is set)."""
    if shutil.which("docker") is None:
        raise JudgeError("docker not found")
    tooling = os.path.abspath(args.tooling)
    if not args.image_only:
        os.environ["GIT_ALLOW_PROTOCOL"] = "none"  # judging: no git transport at all, the declared history is already here
    plugin, plugin_fingerprint = load_plugin(tooling, options_of(args.option))
    if args.image_only:
        print(container.build_image(getattr(plugin, "PACKAGES", ()), args.build_network))
        return 0
    if not (args.source_a and args.source_b):
        parser.error("--source-a and --source-b are required")
    sides = tuple(plugin.SIDES)
    container.LEFT.clear()  # (this judgement's own: none left from another in the same process)
    container.new_judgement()  # (its host name, the same in every container of it)
    workdir = tempfile.mkdtemp(prefix="bee-judge-", dir=args.workdir)
    os.chmod(workdir, 0o755)
    try:
        image = container.build_image(getattr(plugin, "PACKAGES", ()), args.build_network)
        docker = container.Docker(container.image_id(image), args.memory)  # every container runs the image by its id
        judges_files_untouched(tooling, os.path.abspath(args.source_b), plugin)
        outside_untouched(os.path.abspath(args.source_a), os.path.abspath(args.source_b), plugin)
        source_a = copy_sources(args.source_a, os.path.join(workdir, "sources-A"), plugin.SOURCES, plugin.REQUIRED_SOURCES, TipFault)
        source_b = copy_sources(args.source_b, os.path.join(workdir, "sources-B"), plugin.SOURCES, plugin.REQUIRED_SOURCES)
        tools = copy_tooling(tooling, source_a, os.path.join(workdir, "tooling"), plugin)
        stopwatch = container.compile_stopwatch(docker, workdir)
        # Each build writes on a memory file system of its own, bounded (BUILD_MB, BUILD_FILES) and given back once the
        # variant's program is copied out: what a build leaves, whoever owns it, never stays on the machine's disk.
        with contextlib.ExitStack() as held:
            builds = {v: held.enter_context(container.bounded(os.path.join(workdir, f"build-{v}"), BUILD_MB, BUILD_FILES,
                                                              f"{v}'s build folder")) for v in "AB"}
            surveys = {"A": build(docker, plugin, source_a, tools, builds["A"], "A", workdir),
                       "B": build(docker, plugin, source_b, tools, builds["B"], "B", workdir)}
            variants = {v: variant(builds[v], os.path.join(workdir, f"variant-{v}")) for v in "AB"}
        log("A and B compiled in the container")

        texts = {"A": texts_of(source_a), "B": texts_of(source_b)}
        suspects = analysed(surveys, texts, plugin)
        same_code, texts = texts["A"] == texts["B"], None  # (B's judged files the base's own: the hive's question about the tip)
        architecture = platform.machine().lower()
        if architecture not in ANALYSED_ARCHITECTURES:
            # analysis.py knows only x86-64 instructions: elsewhere, the disassembly is not analyzed.
            suspects.append({"type": "architecture", "detail": f"{architecture}: the objects' instructions not analyzed "
                                                               "(analysis.py covers only x86-64)"})
        refuse_never_allowed(suspects)
        if counts_instructions(plugin, args):
            refuse_count_stops(suspects)
        by_type = dict(sorted(collections.Counter(s["type"] for s in suspects).items()))
        suspects.sort(key=lambda s: SEVERITY.index(s["type"]) if s["type"] in SEVERITY else len(SEVERITY))
        omitted, suspects = max(0, len(suspects) - SUSPICIOUS_MAX), suspects[:SUSPICIOUS_MAX]
        for s in suspects:
            # (twice the bounds analysis.py cut them to: plain at most doubles a text, and keeps its end; the head names the construct)
            log(f"suspicious construct: {plain(s['detail'], 600)}" + (f"; where: {plain(s['where'], 1200)}" if "where" in s else ""))

        # The seed is drawn now, after compilation: nothing that was compiled knows it.
        seed = bytes.fromhex(args.seed) if args.seed else secrets.token_bytes(16)
        rng = random.Random(int.from_bytes(seed, "big"))
        prefix = drawn_prefix(seed, args.instructions_prefix)  # (the counted inputs' length: drawn per judgement)
        inputs_module.SEED = seed  # (a corpus generator may draw from it: inputs.load_corpus)
        corpus = plugin.corpus(tooling)
        run = container.Execution(docker, stopwatch, variants, workdir)
        compared = 0

        # 1. Verification: the plugin chooses the inputs (corpus, drawn at random, invalid) and the rule.
        inputs = plugin.verification(rng, corpus)
        inputs_module.check_inputs(inputs, sides)
        written, neutral = rename(rng, inputs)  # the plugin keeps its names, read through `names`
        names = {(e.side, e.name): n for e, n in zip(inputs, neutral)}
        folders = prepare(workdir, "verification", written, sides)
        roots = {}
        command = [container.HARNESS, "verify", "/inputs", "/outputs"]
        for v in "AB":
            roots[v], frozen = outputs_of(workdir, f"outputs-verification-{v}", sides), {}
            for side in sides:
                run.launch(v, folders[side], roots[v][side], [("verify", command)], timeout_seconds=3600)
                frozen[side] = freeze_of(v, roots[v][side])  # as soon as the container ends: only the frozen will be read
            roots[v] = Outputs(roots[v], names, frozen, blame=blame_of(v))
        view_b = Outputs(roots["B"], names)
        compared += counted_integer(plugin.verify(Outputs(roots["A"], names), view_b, inputs))
        require_coverage(view_b, inputs, "verification")
        if compared == 0:
            raise JudgeError("verification: no output compared: judge badly set up")
        fixed = {v: dict(plugin.fixed(Outputs(roots[v], names), corpus)) for v in "AB"}
        for v in "AB":
            roots[v].check_unchanged()
        erase(roots["A"], folders)
        log(f"verification: {compared} outputs of B correct ({len(inputs)} inputs)")
        # Verification inputs run again in every measured mode (ruche-0037), in containers of their own, never timed nor
        # counted: unperturbed corpus bytes, which a candidate could recognise and answer from a table, are no part of what
        # is measured. Each of a measured side's passes once in each of its scenarios; within the prefix, as many as one
        # repetition used to take (⌈n/r⌉ per side) pass once under the instruction counter.
        by_side = {s: [e for e in inputs if e.side == s] for s in set(plugin.SCENARIOS.values())}
        if not all(by_side.values()):
            raise JudgeError("a measured side has no verification input to run again in its scenarios: invalid plugin")
        how_many = {s: -(-len(l) // (args.warmup + args.repetitions)) for s, l in by_side.items()}
        light, without_apart = light_inputs(by_side, plugin.SCENARIOS, plugin.INSTRUCTIONS, args.instructions_prefix)
        inputs_apart = 0

        # 2. Stopwatch measurements (the child's processor time, read by the kernel), A and B interleaved; the order of the
        #    scenarios is drawn at each repetition, the same for A and B, from a generator of its own whose seed (secrets,
        #    recorded in judge.scenarios.order_seed) does not depend on the inputs' seed.
        order_seed = bytes.fromhex(args.order_seed) if args.order_seed else secrets.token_bytes(16)
        measurements, draw, steps, timed = {"A": [], "B": []}, random.Random(order_seed), [], set()
        plans = {side: [(s, [container.HARNESS, s, "/inputs", "/outputs"]) for s, ss in plugin.SCENARIOS.items() if ss == side]
                 for side in sides}
        for i in range(args.warmup + args.repetitions):
            inputs, _ = rename(rng, plugin.repetition(rng, corpus))
            folders = prepare(workdir, f"repetition-{i}", inputs, sides)
            outputs, raw, order = {}, {}, draw.sample(list(plugin.SCENARIOS), len(plugin.SCENARIOS))
            variants = ("A", "B") if i % 2 == 0 else ("B", "A")
            for v in variants:
                raw[v], outputs[v] = launch_by_side(run, v, folders, outputs_of(workdir, f"outputs-{i}-{v}", sides), plans,
                                                    order)
            for v in "AB":
                values = dict(fixed[v])  # a scenario's value of a fixed metric, read on its timed outputs, replaces it
                for s, side in plugin.SCENARIOS.items():
                    view = Outputs(outputs[v])
                    vals, n = plugin.scenario(s, Outputs(outputs["A"]), view, inputs, raw[v][s])
                    compared += counted_integer(n)
                    require_coverage(view, [e for e in inputs if e.side == side], f"scenario {s} ({v})")
                    values.update(vals)
                    timed |= set(vals)
                if i >= args.warmup:
                    measurements[v].append(values)
                outputs[v].check_unchanged()
            steps.append(step("warmup" if i < args.warmup else "measurement", variants, order, raw))
            erase(outputs["A"], outputs["B"], folders)
            log(f"repetition {i + 1}/{args.warmup + args.repetitions} ({'warmup' if i < args.warmup else 'measured'}) done")

        # 2b. The verification inputs of each measured side, each once, in each of its scenarios, apart (run_apart).
        inputs, mixed = apart(rng, {s: rounds_of(rng, l) for s, l in by_side.items()}, {s: len(l) for s, l in by_side.items()}, names)
        inputs_apart += len(mixed)
        order = draw.sample(list(plugin.SCENARIOS), len(plugin.SCENARIOS))
        n, raw = run_apart(run, workdir, "apart", inputs, mixed, sides, plans, order, roots, plugin.SCENARIOS.items(),
                           timeout_seconds=3600)  # (every verification input of the side: verification's own bound)
        compared += n
        steps.append(step("apart", "AB", order, raw))
        log(f"verification inputs run again in the scenarios: {n} outputs of B the same as in verification")

        report = {
            "repetitions": args.repetitions, "warmup": args.warmup, "order": "A, B then B, A, alternately; scenarios: judge.scenarios",
            "machine": stats.description_machine(),
            "method": {
                "retained_value": "median of the repetitions",
                "gain": "(B - A) / |A| (higher); (A - B) / |A| (lower), A and B the medians; positive = better",
                "beyond_noise": f"sign test on the interleaved pairs, as in ab.py (k = {stats.sign_threshold(args.repetitions)} of {args.repetitions})",
                "stopwatch": ("processor time (user + system) of the process that runs a scenario, read by the "
                              "common judge's chrono launcher with wait4; one execution per scenario and per repetition, "
                              "on inputs perturbed at each repetition"),
            },
            "metrics": {}, "measurements": {"A": {}, "B": {}},
        }
        report["method"].update(getattr(plugin, "METHOD", {}))
        exact = tuple(getattr(plugin, "EXACT", ()))
        if exact:
            report["method"]["exact"] = EXACT_METHOD
        # A fixed metric that no scenario computes from its timed outputs is read on verification alone (ruche-0117): flagged, and
        # never beyond the noise either way, better or worse (its value is the same at every repetition, which the sign test would
        # take for a sure gain or a sure degradation), unless the plugin declares it exact (EXACT: metrics_section).
        without_measurement = sorted((set(fixed["A"]) | set(fixed["B"])) - timed)
        report["metrics"] = metrics_section(plugin.METRICS, exact, measurements, without_measurement, args.repetitions,
                                            same_code=same_code)
        for name, metric in report["metrics"].items():
            report["measurements"]["A"][name] = metric["A"]["median"]
            report["measurements"]["B"][name] = metric["B"]["median"]

        # 3. Instruction count: Valgrind in the container, the whole process, its summary read by chrono.
        if counts_instructions(plugin, args):
            inputs, _ = rename(rng, plugin.instructions(rng, corpus, prefix))
            folders = prepare(workdir, "instructions", inputs, sides)
            plans = {side: [(s, VALGRIND + [container.HARNESS, s, "/inputs", "/outputs"])
                            for s in plugin.INSTRUCTIONS if plugin.SCENARIOS[s] == side] for side in sides}
            counts, outputs, order = {}, {}, draw.sample(list(plugin.INSTRUCTIONS), len(plugin.INSTRUCTIONS))
            for v in "AB":
                counts[v], outputs[v] = launch_by_side(run, v, folders, outputs_of(workdir, f"outputs-instructions-{v}", sides),
                                                       plans, order, valgrind=True, timeout_seconds=3600)
            for s in plugin.INSTRUCTIONS:
                view = Outputs(outputs["B"])
                _, n = plugin.scenario(s, Outputs(outputs["A"]), view, inputs, counts["B"][s])
                compared += counted_integer(n)
                require_coverage(view, [e for e in inputs if e.side == plugin.SCENARIOS[s]], f"instructions {s}")
            for v in "AB":
                outputs[v].check_unchanged()
            steps.append(step("instructions", "AB", order, counts))
            erase(outputs["A"], outputs["B"], folders)
            # The light verification inputs, run again under the counter in containers of their own (run_apart): not counted.
            inputs, mixed = apart(rng, {s: rounds_of(rng, l) for s, l in light.items()},
                                  {s: min(how_many[s], len(l)) for s, l in light.items()}, names)
            counted_apart = [s for s in order if s not in without_apart]
            if mixed:
                inputs_apart += len(mixed)
                plans_apart = {side: [(s, c) for s, c in plan if s in counted_apart] for side, plan in plans.items()}
                n, raw = run_apart(run, workdir, "instructions-apart", inputs, mixed, sides, plans_apart, counted_apart, roots,
                                   [(s, plugin.SCENARIOS[s]) for s in counted_apart], valgrind=True, timeout_seconds=3600)
                compared += n
                steps.append(step("instructions_apart", "AB", counted_apart, raw))
            report["instructions"] = {}
            for s in plugin.INSTRUCTIONS:
                a, b = counts["A"][s]["instructions"], counts["B"][s]["instructions"]
                gain = stats.relative_gain(a, b, "lower")
                report["instructions"]["instructions_" + s] = {
                    "direction": "lower", "unit": "instructions", "A": a, "B": b, "gain": gain,
                    "beyond_noise": gain is not None and abs(gain) > args.instructions_threshold}
            report["method"]["instructions"] = (
                f"valgrind --tool=cachegrind in the container, the harness's whole process (nothing escapes the count), "
                f"the plugin's inputs (a prefix of {prefix} bytes, drawn from the judge's seed between half of {args.instructions_prefix} and "
                f"{args.instructions_prefix}), perturbed; summary read by "
                f"chrono on the last line of Valgrind's own channel (never the harness's error output); beyond the noise if the difference exceeds {100 * args.instructions_threshold:.2f}%")

        verification = {"outputs_compared": compared, "inputs_apart": inputs_apart, "instructions_without_apart": without_apart,
                        "fixed_without_measurement": without_measurement,
                        "instructions_prefix": prefix if counts_instructions(plugin, args) else None}
        verification.update(getattr(plugin, "VERIFICATION", {}))
        report["judge"] = {
            "version": JUDGE_VERSION,
            "common": common_tag(),
            "source": args.judge_source,
            "base": args.base, "head": args.head,
            "project": plugin.NAME,
            "plugin": plugin_fingerprint,
            "code": 0, "outcome": ISSUES[0],
            "seed": seed.hex(),
            # A seed given on the command line is a local reproduction, never a judgement: report.py --verify refuses it.
            "seed_origin": {"seed": "given" if args.seed else "drawn", "order_seed": "given" if args.order_seed else "drawn"},
            "image": image,
            "image_id": docker.image,
            "suspicious_constructs_omitted": omitted, "suspicious_constructs_by_type": by_type,
            "isolation": " ".join(container.ISOLATION + container.Docker.BOUNDS) + " --hostname (drawn for each judgement, the same in all its containers) --pids-limit 2 and "
                         + " ".join(container.Docker.EXECUTION_BOUNDS) + " (execution), --pids-limit 64 (compilation); "
                         f"each execution on its own tmpfs ({container.TMPFS}), filled anew",
            "verification": verification,
            "analysis": {"architecture": platform.machine().lower(), "prefixes": list(plugin.PREFIXES),
                         "allowed": list(getattr(plugin, "ALLOWED", ()))},
            "suspicious_constructs": suspects,
            "scenarios": {"separation": "one container per scenario (verification: one per side); its outputs frozen (SHA-256 of each "
                          "file, and the listing) when the container ends, the only ones read: a difference afterwards is a refusal",
                          "order": "drawn at each repetition, the same for A and B", "order_seed": order_seed.hex(),
                          "cpu_time": "user + system, wait4 in chrono (not the cgroup); under Valgrind in « instructions »",
                          "steps": steps},
        }
        report["duration_s"] = round(time.time() - beginning, 1)
    except BaseException:  # (the outcome in flight, a refusal, an error or the judge's stop, stays what it is)
        cleared(args.keep, workdir, quiet=True)
        raise
    cleared(args.keep, workdir)

    stats.show_table(report)
    text = write_report(args.json, report)
    print(text)
    return 0


EXACT_METHOD = ("an exact figure (the plugin's EXACT) takes no statistical test: A must give one and the same number at every measured "
                "repetition, or the judge stops with an error (code 2: never an acceptance); then B must too, or B is refused (code 1, "
                "its own outputs give the figure; an error when B's judged files are A's own); B is better beyond doubt when "
                "its value is better than A's. A figure no scenario returns is read on verification alone, one run of each variant, "
                "the same value at every repetition")


def metrics_section(metrics, exact, measurements, without_measurement, repetitions, same_code=False):
    """judge.json's « metrics »: for each of the plugin's METRICS (name, direction, unit), A's and B's values over the measured
    repetitions (`measurements`: {variant: [{name: value}], one per repetition}), the median gain, and whether B is better or
    worse beyond the noise.

    A measured figure takes the sign test (stats.sign_test), whose pairs are the repetitions: a value missing at some of
    them but not at all would leave the test to the others, and is JudgeError for A's, B's refusal, as an exact figure's
    is below. A fixed figure no scenario returns (`without_measurement`, read on verification alone) is never beyond the
    noise, better or worse, the same value at every repetition. A figure the plugin declares EXACT takes
    stats.exact_test instead, whether a scenario returns it or not: one number for A and one for B at every repetition, else
    JudgeError, or B's refusal when A gave its one number and B's judged files are not A's own (`same_code` False); B better
    than A, or worse, is then certain. Its entry says « exact »: true (false for every other)."""
    section = {}
    for name, direction, unit in metrics:
        values_a = [m.get(name) for m in measurements["A"]]
        values_b = [m.get(name) for m in measurements["B"]]
        verdict = None
        if name in exact:  # (first: a value that is no number is said so, before any statistic reads it)
            try:
                verdict = stats.exact_test(values_a, values_b, direction, repetitions)
            except stats.NotExact as error:
                if error.side == "B" and not same_code:  # (A gave one number each time, and B's code is its own: B's doing)
                    raise Refusal(f"the exact figure {clean(name, 60)}: {error}") from None
                raise JudgeError(f"the exact figure {clean(name, 60)} is not exact: {error}: the plugin or the judge is wrong") from None
            except ValueError as error:
                raise JudgeError(f"the exact figure {clean(name, 60)} is not exact: {error}: the plugin or the judge is wrong") from None
        else:
            for side, values in (("A", values_a), ("B", values_b)):  # (A first: its own failure is never B's refusal)
                missing = sum(1 for value in values if value is None)
                if 0 < missing < len(values):
                    error = f"{side} gave no value at {missing} of the {len(values)} repetitions"
                    if side == "B" and not same_code:
                        raise Refusal(f"the figure {clean(name, 60)}: {error}")
                    raise JudgeError(f"the figure {clean(name, 60)} is not measured: {error}: the plugin or the judge is wrong")
        a, b = stats.summary(values_a), stats.summary(values_b)
        sign = stats.sign_test(values_a, values_b, direction)
        entry = {
            "direction": direction, "unit": unit, "A": a, "B": b, "gain": stats.relative_gain(a["median"], b["median"], direction),
            "beyond_noise": sign["beyond_noise"] and name not in without_measurement,
            "degradation_beyond_noise": sign["degradation_beyond_noise"] and name not in without_measurement,
            "verification_only": name in without_measurement,
            "sign_test": sign, "exact": False,
            "minmax_disjoint": (a["median"] is not None and b["median"] is not None and (a["max"] < b["min"] or b["max"] < a["min"])),
        }
        if verdict is not None:
            entry.update(exact=True, beyond_noise=verdict["beyond_noise"], degradation_beyond_noise=verdict["degradation_beyond_noise"])
        section[name] = entry
    return section


def write_report(path, report):
    """judge.json, whole or not at all (a temporary file renamed onto it); its text, every lone surrogate replaced."""
    text = re.sub("[\ud800-\udfff]", "\ufffd", json.dumps(report, ensure_ascii=False, indent=2))
    if path:
        folder = os.path.dirname(os.path.abspath(path))
        os.makedirs(folder, exist_ok=True)
        fd, temporary = tempfile.mkstemp(dir=folder, prefix=".judge-")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(text + "\n")
            os.replace(temporary, path)
        except BaseException:
            with contextlib.suppress(OSError):
                os.unlink(temporary)
            raise
    return text


def stop_it(code, message, fault=False, tip=False):
    """The judge stops (1 refusal, 2 error): the message on standard error and, with --json, in judge.json (ruche-0136);
    `fault`: a failure of the machine (judge.machine_failure); `tip`: the tip's fault (TipFault, judge.fault « tip »)."""
    message = plain(message, 4000)  # (one line, no mention, no link: whatever the reason quotes)
    print(message, file=sys.stderr)
    try:
        write_report(FAILURE.get("json"), {"judge": dict(FAILURE.get("judge", {}), code=code, outcome=ISSUES[code], machine_failure=fault,
                                                         reason=message, **({"fault": "tip"} if tip and code == 2 else {}))})
    except (OSError, ValueError):  # no report, never a stale or partial one: report.py --code keeps the exit code
        with contextlib.suppress(OSError, TypeError):
            os.unlink(FAILURE.get("json"))
    return code


def exit_status(argv=None):
    """The judge's exit code, main's or that of the way it stopped (stop_it), its report written. What escapes the ways
    below, a signal's OutOfTime raised while one of them begins (before its stopping()), an interruption or an exit of
    another code, is a failure to judge (2, with its report), never the 1 of an exception left uncaught, which reads as a
    refusal; argparse's own exits (0 for its help, 2 for a wrong command line) stay what they are."""
    try:
        try:
            return main(argv)
        except Refusal as e:
            stopping()
            return stop_it(1, f"judge: REFUSAL: {clean(str(e), 3000)}")
        except OutOfTime as e:
            return stop_it(2, f"judge: error: {clean(str(e), 3000)}")
        except TipFault as e:
            stopping()
            return stop_it(2, f"judge: error, on the tip's side: {clean(str(e), 3000)}", tip=True)
        except JudgeError as e:
            stopping()
            return stop_it(2, f"judge: error: {clean(str(e), 3000)}", isinstance(e, MachineFailure))
        except Exception:  # noqa: BLE001 — a defect of the judge or of the plugin: never a success, never a raw traceback
            stopping()
            return stop_it(2, "judge: internal error (judge or plugin): " + clean(traceback.format_exc(), 3000))
    except SystemExit as e:
        if type(e.code) is int and e.code in (0, 2):
            return e.code
        stopping()
        return stop_it(2, f"judge: error: an exit with the code {clean(repr(e.code), 100)}, taken for a failure to judge")
    except BaseException as e:  # noqa: BLE001
        stopping()
        return stop_it(2, f"judge: error: stopped on its way out ({type(e).__name__}: {clean(str(e), 3000)})")


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, out_of_time)  # its caller's word to stop: its containers removed on the way out (OutOfTime)
    try:
        status = exit_status()
        stopping()  # (its outcome known: no signal turns it into another between here and the exit)
    except BaseException:  # noqa: BLE001 — (a signal inside exit_status's last ways out: still never a refusal's 1)
        status = 2
    sys.exit(status)
