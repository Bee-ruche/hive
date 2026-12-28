#!/usr/bin/env python3
"""Bee's judge of a fifth kind, « tests »: its first level, data, and its second, bugs, for a project whose manifest names
`bugs` (docs/tests-judge.md, "The bugs level").

A candidate is ONE new case file, an input and the answer it expects, which the project's protected driver plays.
Nothing the candidate sends is built or run: its file is read as bytes on the host, and only its input reaches the
tip's driver, in a container. The candidate is correct when, in the same judgement as the tip's own cases:
  - the library's answer to its input is exactly the answer it expects;
  - it covers, in one function of the library, at least the manifest's floor of lines, or of branches, that none of
    the tip's cases covers;
  - it kills at least one mutant of the library that none of the tip's cases kills.
Coverage and mutants are measured here, as whole numbers. The mutants are made by this file from the library's code as
the tip holds it, and all of them are played: no draw, no list kept apart.

  tests.py --tip TREE --candidate TREE --task-file PATH --budget SECONDS [--tip-itself] [--workdir DIR] [--json FILE] [--keep]
  tests.py --tip TREE --image-only

Exit code: 0 correct, 1 refused (the candidate's doing), 2 failure to judge (the machine's, the project's or the
registry's own).

Who holds what. This file, its commands in the containers (tests_play.sh), the step budget (tests_steps.c), the
isolation (container.py) and the safe reading (reading.py) are the registry's. The project's part is at ITS TIP, under
paths a candidate cannot change: a manifest that is data (bee/tests/project.json), the library's C files, its headers
and the driver. The tip's cases are in the manifest's folder of cases, where a candidate adds one file.

One judgement (the tip's side first, as the reference kind does):
  1. the manifest, the task's one file, the time it needs against the budget; the tip's cases read and checked; for a
     candidate, its tree the tip's plus that one new file and nothing else, the file read once, within its bound;
  2. the mutants made, on the host, from the library's files at the tip;
  3. one container builds the library as the tip holds it, and every mutant, each into a binary of its own;
  4. one container plays the tip's cases: the library twice on each (its answers must be the cases' and the same
     twice), its coverage over them all, and every mutant on them in their order, up to its first kill;
  5. for a candidate, one container plays its case alone: the library twice, its coverage, and each mutant no tip's
     case kills.
Steps 3 and 4 run the tip's own code on the tip's own cases: a failure there is on the tip's side (`"fault": "tip"`).

At the bugs level the one new file is under the manifest's folder of bugs, and holds an input alone: it is taken when the
sanitizers report on that input, in the library, a bug where no bug file of the tip still shows one (judge_bug). Where the
manifest names two references, it may also be in the case file's form: a difference, an answer both references give and the
library does not (difference_shown).
"""

import argparse
import collections
import contextlib
import hashlib
import json
import os
import posixpath
import re
import shutil
import signal
import stat
import sys
import tempfile
import time
import traceback

# (the judges' folder, one up: the isolation, the safe reading and the reference kind this kind builds on)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import container  # noqa: E402
import reference  # noqa: E402  (the second kind's reading of trees, its containers and its bounded folders)
from reading import JudgeError, MachineFailure, Refusal, clean, log, plain, read_output  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))  # this kind's own folder, tools/judge/tests: its commands beside it
MANIFEST = "bee/tests/project.json"
MANIFEST_BYTES = 64 * 1024
KIND_FILES = ("tests_play.sh", "tests_steps.c", "tests_run.c")  # the registry's, mounted read-only in the kind's containers
PATH = reference.PATH
NAME = re.compile(r"[a-z0-9][a-z0-9_-]{0,63}")  # a case's name: cases/<name>.case
SUFFIX = ".case"
STANDARDS = ("c89", "c99", "c11", "c17", "gnu89", "gnu99", "gnu11", "gnu17")
# Every number of the manifest lies between a floor and a cap of the kind's own: (floor, cap).
NUMBERS = {"floor": (1, 1000), "cases_most": (1, 20000), "case_bytes": (16, 1 << 20), "answer_bytes": (1, 1 << 20),
           "mutants_most": (1, 50000), "steps": (1000, 10 ** 10), "run_seconds": (1, 60), "build_seconds": (10, 1800),
           "play_seconds": (10, 1800), "memory_mb": (128, 4096), "output_mb": (16, 4096), "jobs": (1, 16)}
FIELDS = {"library", "include", "driver", "cases", "std", *NUMBERS}
STATUS_MOST = 63      # a driver's own exit statuses: 0 to 63
# How a run ended, as the kind's runner says it (tests_run.c): from what the runner saw, never from a status the program
# chose. "steps" past the step budget, "long" an answer past its bound, "clock" stopped at its time bound, "oom" ended by
# the container's memory bound.
ENDED = re.compile(r"exit:(0|[1-9][0-9]{0,2})|signal:([1-9][0-9]?)|(steps|long|clock|oom|killed|setup)")
# The ends that say nothing of the program's answer: the machine's or the bounds' (a failure to judge for the library
# itself, a mutant left out), and a run that could not be set up (the machine's, always a failure to judge).
NO_ANSWER = ("clock", "oom", "killed", "setup")
SANITIZERS_STATUS = 86  # the status the sanitizers' build ends with where they report (tests_play.sh, ASAN_OPTIONS)
OVERHEAD = reference.OVERHEAD
COVERAGE_BYTES = 32 << 20  # gcov's JSON for one file of the library
BUGS_FIELDS = {"folder", "most", "references", "differences"}
BUGS_MOST = (1, 1000)      # the bounds of the manifest's bugs.most
REPORT_BYTES = 256 << 10   # a sanitizer's report (tests_play.sh: REPORT_BYTES)
REPORT_RUNS = 3            # a candidate's input on the reported library
TIP_RUNS = 2               # a tip's bug file on it: silent both times, it is fixed
REFERENCES_RUNS = 4        # the two references on one input, twice each
CASE_RUNS = 4              # the most a candidate's input is run where there are none: a case's, the library twice, its sanitizers' build once,
                           # and once more for a report (a bug file: REPORT_RUNS)
REFERRED_RUNS = 8          # the most a candidate's input is run where there are references: a difference takes 7 (the library twice, the
                           # reported library once, the references), a case 7 and one more for a report; its mutants' runs are in no sum
LEFT_OPEN = "exit:64"      # a reference's own end: the specification leaves this input's answer open
RUN_OVERHEAD = 1           # seconds counted beside each run for what the kind does around it (0.15 at most measured, whatever it left)
RUN_PROCESSES = 32         # the most processes a run's user may have at once in a play container (tests_play.sh: RUN_PROCESSES)
STATE = {}            # what the report says of a judgement that stops: the step, the case
FIGURES = {}          # what the judgement measured, so far: in the report of a refusal too (whole numbers)
TMPFS = True          # bounded folders as memory file systems (False only in the tests' own copy, test_tests.py)


class TipFault(reference.TipFault):
    """A failure to judge on the TIP's side: the library, the driver or the tip's own cases failed to build or play as
    the kind requires (steps 3 and 4), before anything of the candidate's was played. Said as such (`"fault": "tip"`)."""


# ---------------------------------------------------------------- the manifest: data, every field checked

def check_manifest(raw):
    """The manifest as the kind uses it. Anything else than the fields below, in the shapes below: a failure to judge."""
    if not isinstance(raw, dict) or set(raw) - {"bugs"} != FIELDS:
        raise JudgeError("the manifest: exactly the fields " + ", ".join(sorted(FIELDS)))
    manifest = {"library": reference.paths(raw["library"], "library"), "include": reference.paths(raw["include"], "include", 0),
                "driver": reference.paths(raw["driver"], "driver")}
    for name in ("library", "driver"):
        if not all(path.endswith(".c") for path in manifest[name]):
            raise JudgeError(f"the manifest's {name}: C files (.c)")
    if not isinstance(raw["cases"], str) or not PATH.fullmatch(raw["cases"]):
        raise JudgeError("the manifest's cases: a plain relative path (the folder of the cases)")
    manifest["cases"] = raw["cases"]
    if raw["std"] not in STANDARDS:
        raise JudgeError("the manifest's std: one of " + ", ".join(STANDARDS))
    manifest["std"] = raw["std"]
    for name, bounds in NUMBERS.items():
        manifest[name] = reference.whole(raw[name], bounds, name)
    sources = manifest["library"] + manifest["include"] + manifest["driver"]
    # The folder of the cases is where a candidate writes: never a path the library, its headers or the driver are
    # read from, never under bee/ (the project's own tooling).
    if reference.within(manifest["cases"], sources + ["bee"]):
        raise JudgeError("the manifest's cases: a folder of its own, apart from the library, its headers, the driver and bee/")
    if set(manifest["library"]) & set(manifest["driver"]):
        raise JudgeError("the manifest: a file is both the library's and the driver's")
    if "bugs" in raw:
        manifest["bugs"] = check_bugs(raw["bugs"], manifest, sources + ["bee", manifest["cases"]])
    return manifest


def runs_seconds(runs, manifest):
    """The most so many runs of bug files may take, one after the other, in seconds: each counted to its clock, however
    long it takes."""
    return runs * (manifest["run_seconds"] + RUN_OVERHEAD)


def bugs_fit(count, manifest):
    """Whether so many bug files at the tip fit one play, each at its worst: bounds of the manifest alone, no clock read. So
    no bug files, whatever their runs do, can add up to a play that never ends in time."""
    return runs_seconds(count * TIP_RUNS, manifest) <= manifest["play_seconds"]


def cases_referred(manifest, cases, bugs):
    """How many of the tip's cases its references are asked, in the order of their names: as many as fit, each run counted to
    its clock, in what the tip's bug files leave of the play they share. Bounds alone, no clock read; none is an answer too."""
    left = manifest["play_seconds"] - runs_seconds(bugs * TIP_RUNS, manifest)
    return min(cases, max(0, left // runs_seconds(REFERENCES_RUNS, manifest))) if references_of(manifest) else 0


def play_seconds_least(manifest, held):
    """The least play_seconds the manifest's bugs take with so many bug files at the tip (0 without bugs): a candidate's own
    runs (check_bugs) and one bug file more (bugs_fit), each run counted to its clock."""
    if "bugs" not in manifest:
        return 0
    return runs_seconds(max(REFERRED_RUNS if references_of(manifest) else CASE_RUNS, (held + 1) * TIP_RUNS), manifest)


def too_many_bugs(count, manifest):
    """What is said of so many bug files where they do not fit (bugs_fit)."""
    return (f"{count} bug files, which do not fit play_seconds ({manifest['play_seconds']}) at up to {runs_seconds(TIP_RUNS, manifest)} s each: "
            f"the project must take its fixed bugs out of {manifest['bugs']['folder']}/, or raise play_seconds")


def check_bugs(raw, manifest, others):
    """The manifest's `bugs`: {"folder": where the bug files are, apart from every path of `others`, "most": how many
    bugs may still show at the tip, "references": [] or two (check_references), "differences": how many differences may
    still be open at the tip, 0 without references}."""
    if not isinstance(raw, dict) or set(raw) != BUGS_FIELDS:
        raise JudgeError("the manifest's bugs: exactly the fields " + ", ".join(sorted(BUGS_FIELDS)))
    if not isinstance(raw["folder"], str) or not PATH.fullmatch(raw["folder"]):
        raise JudgeError("the manifest's bugs: folder: a plain relative path")
    if reference.within(raw["folder"], others):
        raise JudgeError("the manifest's bugs: a folder of its own, apart from the cases, the library, its headers, the driver and bee/")
    references = check_references(raw["references"], [path for path in others if path != "bee"] + [raw["folder"]])
    most = reference.whole(raw["most"], BUGS_MOST, "bugs: most")
    differences = reference.whole(raw["differences"], (1, most) if references else (0, 0), "bugs: differences")
    runs = REFERRED_RUNS if references else CASE_RUNS
    if runs_seconds(runs, manifest) > manifest["play_seconds"]:
        raise JudgeError(f"the manifest's bugs: play_seconds ({manifest['play_seconds']}) does not hold a candidate's {runs} runs, "
                         f"{runs_seconds(runs, manifest)} s at the most")
    return {"folder": raw["folder"], "most": most, "references": references, "differences": differences}


def check_references(raw, others):
    """The manifest's bugs.references: none, or two whole programs, each {"files": its C files, "include": its own folders
    of headers}, none of whose paths is one of `others` (the library's, the driver's, the cases', the bugs') nor the other's."""
    if raw == []:
        return []
    if not isinstance(raw, list) or len(raw) != 2 or not all(isinstance(one, dict) and set(one) == {"files", "include"} for one in raw):
        raise JudgeError("the manifest's bugs: references: [], or two, each exactly the fields files, include")
    checked = []
    for one in raw:
        files, include = reference.paths(one["files"], "bugs: a reference's files"), reference.paths(one["include"], "bugs: a reference's include", 0)
        if not all(path.endswith(".c") for path in files):
            raise JudgeError("the manifest's bugs: a reference's files: C files (.c)")
        if any(reference.within(path, others) for path in files + include):
            raise JudgeError("the manifest's bugs: a reference shares a path with the library, its headers, the driver, the cases, the bugs or "
                             "the other reference")
        others = others + files + include
        checked.append({"files": files, "include": include})
    return checked


def references_of(manifest):
    """The manifest's two references, or none."""
    return manifest.get("bugs", {}).get("references", [])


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


def budget(manifest):
    """The worst case of a candidate's whole judgement, in seconds: its three containers each at its time bound."""
    return manifest["build_seconds"] + 2 * manifest["play_seconds"] + 3 * OVERHEAD


# ---------------------------------------------------------------- a case file: its one form

CASE_INPUT = re.compile(rb"input (0|[1-9][0-9]{0,8})\n")
CASE_ANSWER = re.compile(rb"\nanswer (0|[1-9][0-9]?) (0|[1-9][0-9]{0,8})\n")


def parse_case(data, manifest, blame, name):
    """(input, status, answer) of a case file, which has one form alone, byte for byte:
        input <n>\\n<the n bytes of the input>\\nanswer <status> <m>\\n<the m bytes of the answer>\\n
    the numbers in decimal with no leading zero, the status the driver's (0 to 63). Anything else is `blame`'s."""
    if len(data) > manifest["case_bytes"]:
        raise blame(f"{name}: larger than the manifest's case_bytes ({manifest['case_bytes']})")
    first = CASE_INPUT.match(data)
    if first is None:
        raise blame(f"{name}: not a case file (its first line is « input <length> »)")
    at = first.end() + int(first.group(1))
    second = CASE_ANSWER.match(data, at)
    if at > len(data) or second is None:
        raise blame(f"{name}: not a case file (its input is not followed by « answer <status> <length> »)")
    status, size = int(second.group(1)), int(second.group(2))
    if status > STATUS_MOST:
        raise blame(f"{name}: a status above {STATUS_MOST} (the kind's own statuses are above)")
    if size > manifest["answer_bytes"]:
        raise blame(f"{name}: an answer longer than the manifest's answer_bytes ({manifest['answer_bytes']})")
    end = second.end() + size
    if data[end:] != b"\n":
        raise blame(f"{name}: not a case file (its answer is not followed by one line feed, and nothing after)")
    return data[first.end():first.end() + int(first.group(1))], status, data[second.end():end]


def frame_case(given, status, answer):
    """A case file's bytes (parse_case's one form)."""
    return b"input %d\n%s\nanswer %d %d\n%s\n" % (len(given), given, status, len(answer), answer)


BUG_END = b"\nreport\n"


# An answer as a play leaves it and as a file expects it: how the run ended, and the SHA-256 of its bytes.
Answer = collections.namedtuple("Answer", "how digest")


def answer_of(how, data):
    return Answer(how, hashlib.sha256(data).hexdigest())


def parse_bug(data, manifest, blame, name):
    """(input, Answer or None) of a bug file, which has one of two forms, byte for byte:
        input <n>\\n<the n bytes of the input>\\nreport\\n     a report: the sanitizers report on this input, and nothing
                                                         is said of what they say (None);
        a case file's (parse_case)                       a difference: the answer the two references give, and the
                                                         library does not. Only where the manifest has references.
    Anything else is `blame`'s."""
    if len(data) > manifest["case_bytes"]:
        raise blame(f"{name}: larger than the manifest's case_bytes ({manifest['case_bytes']})")
    first = CASE_INPUT.match(data)
    if first is None:
        raise blame(f"{name}: not a bug file (its first line is « input <length> »)")
    at = first.end() + int(first.group(1))
    if at <= len(data) and CASE_ANSWER.match(data, at):
        if not references_of(manifest):
            raise blame(f"{name}: a difference is shown by two references, and the manifest's bugs name none: only a report is taken (its "
                        "input is followed by « report », and nothing after)")
        given, status, answer = parse_case(data, manifest, blame, name)
        return given, answer_of(f"exit:{status}", answer)
    if at > len(data) or data[at:] != BUG_END:
        raise blame(f"{name}: not a bug file (its input is not followed by « report », and nothing after)")
    return data[first.end():at], None


def frame_bug(given):
    """A report's bytes (parse_bug's first form)."""
    return b"input %d\n%s" % (len(given), given) + BUG_END


def case_path(manifest, name):
    return f"{manifest['cases']}/{name}{SUFFIX}"


def case_of(task_files, manifest):
    """The file a task names: its files must be exactly one, <cases>/<name>.case, or <bugs>/<name>.case where the
    manifest has bugs (asks_a_bug says which). Else the task is the project's error."""
    files = list(task_files or [])
    prefixes = [folder + "/" for folder in (manifest["cases"], manifest.get("bugs", {}).get("folder")) if folder]
    if len(files) != 1 or not files[0].endswith(SUFFIX) \
            or not any(files[0].startswith(prefix) and NAME.fullmatch(files[0][len(prefix):-len(SUFFIX)]) for prefix in prefixes):
        raise JudgeError("the task's files must be exactly one, " + " or ".join(f"{prefix}<name>{SUFFIX}" for prefix in prefixes))
    return files[0]


def asks_a_bug(path, manifest):
    """True where the task's one file is a bug file: its folder says which question is asked."""
    return "bugs" in manifest and path.startswith(manifest["bugs"]["folder"] + "/")


# ---------------------------------------------------------------- trees on the host: read as bytes, nothing followed

def tip_files(tip, manifest, folder, blame, what):
    """Each (name, its path, its bytes) of the files the tip holds in a folder of cases, or of bugs (`what`: « case » or
    « bug »), in the order of their names: the folder's entries named <name>.case, each a plain file. Any other entry (a
    .gitkeep, a README, a folder of notes) is none, and is left alone. A project with none yet may hold no folder (git
    keeps no empty one)."""
    try:
        fd = reference.descend(tip, folder.split("/"))
    except FileNotFoundError:
        return
    except OSError as error:
        raise blame(f"the tip's folder of {what}s ({folder}) cannot be read: {clean(str(error), 200)}") from None
    try:
        names = sorted(entry for entry in os.listdir(fd) if entry.endswith(SUFFIX) and NAME.fullmatch(entry[:-len(SUFFIX)]))
    finally:
        os.close(fd)
    if len(names) > manifest["cases_most"]:
        raise blame(f"the tip holds more {what}s than the manifest's cases_most ({manifest['cases_most']})")
    for entry in names:
        name = entry[:-len(SUFFIX)]
        path = f"{folder}/{entry}"
        try:
            mode = os.lstat(os.path.join(tip, path)).st_mode
            data = read_output(tip, path, manifest["case_bytes"] + 1) if stat.S_ISREG(mode) else None
        except (Refusal, OSError) as error:
            raise blame(f"the tip's {what} {path}: {clean(str(error), 200)}") from None
        if data is None:
            raise blame(f"the tip's {what} {path} is not a plain file")
        yield name, path, data


def tip_cases(tip, manifest):
    """[(name, input, status, answer)] of the tip's cases, each in the case file's form, no two of the same input."""
    cases, inputs = [], {}
    for name, path, data in tip_files(tip, manifest, manifest["cases"], JudgeError, "case"):
        given, status, answer = parse_case(data, manifest, JudgeError, f"the tip's case {path}")
        if given in inputs:
            raise JudgeError(f"the tip's cases {inputs[given]} and {name} have the same input")
        inputs[given] = name
        cases.append((name, given, status, answer))
    return cases


def tip_bugs(tip, manifest):
    """[(name, input, Answer or None)] of the tip's bug files, each in a bug file's form: an ill-formed one is the tip's fault. Two of
    the same input, or that show the same bug, are none."""
    return [(name, *parse_bug(data, manifest, TipFault, f"the tip's bug {path}"))
            for name, path, data in tip_files(tip, manifest, manifest["bugs"]["folder"], TipFault, "bug")]


def only_the_case_is_new(tip, candidate, path, called="case file"):
    """Refusal unless the candidate's tree is the tip's plus one plain file at `path`, which the tip does not hold (and
    the folders that lead to it, where the tip holds none): a case is a new file, or nothing. A tip made a repository
    (the hive makes one of the base's tree for a project whose file names judge.history, never of a candidate's) could be
    equalled by no candidate: that is the project's fault, never a refusal."""
    if os.path.lexists(os.path.join(tip, ".git")) and not os.path.lexists(os.path.join(candidate, ".git")):
        raise TipFault("the tip's tree is a repository and the candidate's is not: the project's file names a history, and a project of "
                       "this kind names none (by hand, give two trees made alike)")
    if os.path.lexists(os.path.join(tip, path)):
        raise Refusal(f"the tip already holds {path}: a candidate's {called[:-5]} is a new file")
    ours = reference.snapshot(tip)
    try:
        theirs = reference.snapshot(candidate)
    except JudgeError:
        raise Refusal("the candidate's tree holds too many entries to be read") from None
    what = theirs.pop(path, None)
    if what is None or what[0] != "file":
        raise Refusal(f"the candidate's tree holds no plain file at {path}")
    parts = path.split("/")
    for depth in range(1, len(parts)):
        folder = "/".join(parts[:depth])
        if folder not in ours and theirs.get(folder) == ("folder",):
            del theirs[folder]
    if ours != theirs:
        raise Refusal(f"the candidate changes something else than its one new {called}")
    for relative, seen in ours.items():
        if seen[0] == "file" and not reference.same_bytes(os.path.join(tip, relative), os.path.join(candidate, relative)):
            raise Refusal(f"the candidate changes something else than its one new {called}")


# ---------------------------------------------------------------- the mutants: made here, from the tip's library

PUNCTUATORS = sorted(("...", "<<=", ">>=", "->", "++", "--", "<<", ">>", "<=", ">=", "==", "!=", "&&", "||", "*=", "/=", "%=",
                      "+=", "-=", "&=", "^=", "|=", "##", "[", "]", "(", ")", "{", "}", ".", "&", "*", "+", "-", "~", "!",
                      "/", "%", "<", ">", "^", "|", "?", ":", ";", "=", ",", "#"), key=len, reverse=True)
# Each operator a mutant may put in its place, in this order: the mutants are made in the order of the library's files,
# then of the places in a file, then of this table.
REPLACEMENTS = {"<": ("<=", ">="), "<=": ("<", ">"), ">": (">=", "<="), ">=": (">", "<"), "==": ("!=",), "!=": ("==",),
                "&&": ("||",), "||": ("&&",), "+": ("-",), "-": ("+",), "*": ("/",), "/": ("*",), "%": ("*",),
                "++": ("--",), "--": ("++",), "+=": ("-=",), "-=": ("+=",)}
# A « * » is a product only after an operand: an identifier that is no word of these, a number, a literal, « ) » or
# « ] ». Anywhere else it is a pointer's declarator or a pointer read: no mutant there (it would never compile, or be
# another operator's mutant).
TYPE_WORDS = {"char", "short", "int", "long", "float", "double", "void", "signed", "unsigned", "const", "volatile",
              "restrict", "_Bool", "size_t", "struct", "union", "enum", "static", "extern", "register", "auto", "return",
              "sizeof", "case", "goto", "else", "do"}
DECIMAL = re.compile(r"(0|[1-9][0-9]{0,17})([uUlL]{0,3})\Z")
IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
NUMBER = re.compile(r"\.?[0-9](?:[eEpP][+-]|[0-9A-Za-z_.])*")


def tokens(text):
    """[(offset, token)] of C source text (bytes read as Latin-1, one character a byte), comments, string and character
    literals, white space and preprocessing lines left out: the places a mutant may change. A text the reading cannot
    end (a comment or a literal that never closes) is the project's: JudgeError."""
    found, at, size, line_start = [], 0, len(text), True
    while at < size:
        c = text[at]
        if c == "\n":
            at, line_start = at + 1, True
            continue
        if c in " \t\r\f\v":
            at += 1
            continue
        if text.startswith("/*", at):
            end = text.find("*/", at + 2)
            if end < 0:
                raise JudgeError("a comment of the library never ends")
            at = end + 2
            continue
        if text.startswith("//", at):
            while at < size and text[at] != "\n":
                at += 2 if text.startswith("\\\n", at) else 1
            continue
        if c == "#" and line_start:  # a preprocessing line, its continuations included: no mutant there
            while at < size and text[at] != "\n":
                if text.startswith("/*", at):
                    end = text.find("*/", at + 2)
                    if end < 0:
                        raise JudgeError("a comment of the library never ends")
                    at = end + 2
                else:
                    at += 2 if text.startswith("\\\n", at) else 1
            continue
        line_start = False
        word = IDENTIFIER.match(text, at)
        if word and text[word.end():word.end() + 1] in ("'", '"') and word.group() in ("L", "u", "U", "u8"):
            at = word.end()
            c = text[at]
        elif word:
            found.append((at, word.group()))
            at = word.end()
            continue
        if c in "'\"":
            end = at + 1
            while end < size and text[end] != c:
                if text[end] == "\n":
                    raise JudgeError("a literal of the library does not end on its line")
                end += 2 if text[end] == "\\" else 1
            if end >= size:
                raise JudgeError("a literal of the library never ends")
            found.append((at, "literal"))
            at = end + 1
            continue
        number = NUMBER.match(text, at)
        if number:
            found.append((at, number.group()))
            at = number.end()
            continue
        for punctuator in PUNCTUATORS:
            if text.startswith(punctuator, at):
                found.append((at, punctuator))
                at += len(punctuator)
                break
        else:
            found.append((at, c))  # (a character C does not know: compiled as the tip has it, no mutant there)
            at += 1
    return found


def mutants(sources):
    """[(file index, offset, length, replacement, line)] of every mutant of the library's files, `sources` [(path, bytes)]
    in the manifest's order: each operator of REPLACEMENTS by each of its others, each decimal integer constant by the
    next one up and the next one down (0 by 1). A mutant that does not compile is stillborn: the build says so."""
    made = []
    for index, (_, data) in enumerate(sources):
        text = data.decode("latin-1")
        found = tokens(text)
        for position, (offset, token) in enumerate(found):
            previous = found[position - 1][1] if position else ""
            if token in REPLACEMENTS:
                operand = previous in (")", "]", "literal") or bool(NUMBER.fullmatch(previous)) \
                    or (bool(IDENTIFIER.fullmatch(previous)) and previous not in TYPE_WORDS)
                if token == "*" and not operand:
                    continue  # (a declarator, or a pointer read: never a product)
                choices = REPLACEMENTS[token]
            else:
                number = DECIMAL.match(token)
                if number is None:
                    continue
                value, suffix = int(number.group(1)), number.group(2)
                choices = (f"{value + 1}{suffix}",) + ((f"{value - 1}{suffix}",) if value else ())
            line = text.count("\n", 0, offset) + 1
            made += [(index, offset, len(token), choice, line) for choice in choices]
    return made


# ---------------------------------------------------------------- coverage: gcov's JSON, read on the host

def coverage(data, path):
    """(lines, branches) gcov's JSON says the runs covered in the library's file `path`: {(path, function, line)} of
    each line run at least once, {(path, function, line, branch)} of each branch taken at least once."""
    try:
        report = json.loads(data.decode("utf-8"))
        files = [entry for entry in report["files"] if entry["file"] == path]
        lines, branches = set(), set()
        for entry in files:
            for line in entry["lines"]:
                where = (path, str(line.get("function_name", "")), int(line["line_number"]))
                if int(line["count"]) > 0:
                    lines.add(where)
                for number, branch in enumerate(line.get("branches", [])):
                    if int(branch["count"]) > 0:
                        branches.add(where + (number,))
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError) as error:
        raise JudgeError(f"gcov's report on {path} cannot be read: {clean(str(error), 200)}") from None
    return lines, branches


def gains(tip, new):
    """{function: (new lines, new branches)}: what the candidate's case covers that the tip's cases do not, by function."""
    found = {}
    for which, (ours, theirs) in enumerate(zip(tip, new)):
        for item in theirs - ours:
            key = f"{item[0]}:{item[1]}"
            counts = found.setdefault(key, [0, 0])
            counts[which] += 1
    return {key: tuple(value) for key, value in found.items()}


# ---------------------------------------------------------------- a sanitizer's report: read on the host, by strict patterns

SOURCES_AT = "/src/"  # where a report's frames see the project's files (tests_play.sh: reported)
# The kinds of a report the bugs level takes, and no other. AddressSanitizer's, by the beginning of its first line; an
# overlap is one kind whatever the function, a double and a bad free have names of their own.
ADDRESS = re.compile(r"==[0-9]+==ERROR: AddressSanitizer: (?:"
                     r"(?P<named>heap-buffer-overflow|stack-buffer-overflow|stack-buffer-underflow|dynamic-stack-buffer-overflow|"
                     r"global-buffer-overflow|heap-use-after-free|stack-use-after-scope|stack-use-after-return|SEGV) on "
                     r"|(?P<negative>negative-size-param): |[a-z0-9_]+-(?P<overlap>param-overlap): "
                     r"|attempting (?P<double>double-free) on |attempting (?P<bad>free) on address )")
# UndefinedBehaviorSanitizer's, by the words its message starts with, up to the first value it quotes: every message
# gcc's -fsanitize=undefined gives C code (libubsan's own list).
UNDEFINED = re.compile(r"[^ ]+: runtime error: ([a-z]+(?: [a-z]+)*)(?![a-z(-])")
UNDEFINED_KINDS = {
    "signed integer overflow", "negation of", "division by zero", "division of", "shift exponent", "left shift of",
    "left shift of negative value", "index", "variable length array bound evaluates to", "load of value",
    *(f"{access} {wrong}" for access in ("load of", "store to", "member access within")
      for wrong in ("null pointer of type", "misaligned address", "address")),
    "null pointer passed as argument", "null pointer returned from function declared to never return null",
    "applying zero offset to null pointer", "applying", "addition of unsigned offset to", "subtraction of unsigned offset from",
    "pointer index expression with base", "passing zero to", "execution reached an unreachable program point"}
# Known, and not taken: the sanitizers' frames are larger, and that the library itself ends by a signal on the same input
# does not prove that it overflows.
STACK_OVERFLOW = re.compile(r"==[0-9]+==ERROR: AddressSanitizer: stack-overflow on ")
# What may stand before AddressSanitizer's first line: its rule, and its warning that an allocation far too large failed.
BEFORE = re.compile(r"=+|==[0-9]+==WARNING: AddressSanitizer failed to allocate 0x[0-9a-f]+ bytes")
FRAME = re.compile(r" {4}#(0|[1-9][0-9]{0,3}) 0x[0-9a-f]+ (.*)")
FRAME_PLACE = re.compile(r"in ([^ ].*) ([^ ]+?)(?::[0-9]+){0,2}")
FUNCTION = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def report_kind(lines):
    """(the report's kind or None, the number of its first line): the kind from its first line alone."""
    first = 0
    while first < len(lines) and BEFORE.fullmatch(lines[first]):
        first += 1
    line = lines[first] if first < len(lines) else ""
    found = ADDRESS.match(line)
    if found:
        return found["named"] or found["negative"] or found["overlap"] or found["double"] or "bad-free", first
    found = UNDEFINED.match(line)
    return (f"undefined: {found[1]}" if found and found[1] in UNDEFINED_KINDS else None), first


def is_stack_overflow(lines):
    """Whether a report's lines say a stack overflow, by its first line alone, as report_kind reads it."""
    first = report_kind(lines)[1]
    return first < len(lines) and STACK_OVERFLOW.match(lines[first]) is not None


def first_stack(lines):
    """What the frames of the report's first stack say after their address, from its top: a report's later stacks (where
    the memory was allocated, or freed) are never read. `lines`: those after its first one."""
    frames = []
    for line in lines:
        found = FRAME.fullmatch(line)
        if found is None:
            if frames or not line:  # (the stack's end; or a report with no first stack: a blank line ends its head)
                break
            continue
        if int(found[1]) != len(frames):
            return []
        frames.append(found[2])
    return frames


def project_file(printed, files):
    """The project's file a frame names: its path where it is one of `files`, None where it is none of the project's (the
    C library's, the sanitizers' own), "" where it is said as the project's and is no file the build was given."""
    path = posixpath.normpath(printed[len(SOURCES_AT):] if printed.startswith(SOURCES_AT) else printed)
    if path in files:
        return path
    return None if printed.startswith((".", "/")) and not printed.startswith(SOURCES_AT) else ""


def report_place(data, manifest, files):
    """((kind, file, function), why there is none) of a report's bytes: the kind one of the closed list, the file one of
    the project's (`files`: what the build was given), the function a C identifier. The place is the first frame of the
    first stack that is in a file of the project's, and must be the library's: a library file, or one under an include
    folder that is neither the driver nor under bee/."""
    lines = data.decode("latin-1").split("\n")
    kind, first = report_kind(lines)
    if is_stack_overflow(lines):
        return None, "the sanitizers report a stack overflow, which is not taken at this level"
    if kind is None:
        return None, "the sanitizers' report is of no kind this level takes"
    for frame in first_stack(lines[first + 1:]):
        if frame.endswith(")"):
            continue  # (a module and an offset: no file)
        place = FRAME_PLACE.fullmatch(frame)
        path = project_file(place[2], files) if place else ""
        if path is None:
            continue
        if not path or not FUNCTION.fullmatch(place[1]):
            return None, "the sanitizers' report names a place the judge cannot read"
        if path not in manifest["library"] and (path in manifest["driver"] or reference.within(path, ["bee"])
                                                or not any(path.startswith(folder + "/") for folder in manifest["include"])):
            return None, f"the sanitizers' report is in {path}, which is not the library's"
        return (kind, path, place[1]), None
    return None, "the sanitizers' report names no place in the project"


def place_words(place):
    return f"{place[1]}, function {clean(place[2][:200])}"


# ---------------------------------------------------------------- containers

# Who writes what (docs/tests-judge.md). The build runs as every kind's containers do (container.ISOLATION: user 65534,
# no capability): it runs the compiler on the tip's code, never a built program. The play containers run the built
# programs on the cases, and a run that takes over its program (a memory bug in the library, or in a mutant) must not
# reach what the host reads: so a play container starts as root, with no capability but SETUID and SETGID, everything
# else of the isolation kept (no network, a read-only system, no new privileges, its bounds). Its shell, the kind's own
# (tests_play.sh), alone writes what the host reads, in root's folders; every run goes through the kind's runner
# (tests_run.c) under a user of its own, which can write none of it, nor signal the shell or another run.
PLAY_CAPABILITIES = ("SETUID", "SETGID")


def play_isolation(isolation):
    """container.ISOLATION as a play container takes it: root, and the two capabilities a runner needs to give each
    run its own user. Anything else of it as it is; an isolation that is not the one this reads is the registry's
    error, never guessed at."""
    isolation = list(isolation)
    if isolation.count("--user") != 1 or isolation.count("--cap-drop") != 1 or "--cap-add" in isolation:
        raise JudgeError("the judges' isolation is not the one the tests kind knows (container.ISOLATION)")
    user, drop = isolation.index("--user"), isolation.index("--cap-drop")
    if isolation[user + 1] != "65534:65534" or isolation[drop + 1] != "ALL":
        raise JudgeError("the judges' isolation is not the one the tests kind knows (container.ISOLATION)")
    isolation[user + 1] = "0:0"
    isolation[drop + 2:drop + 2] = [word for capability in PLAY_CAPABILITIES for word in ("--cap-add", capability)]
    return isolation


class PlayDocker(container.Docker):
    """container.Docker for a play container: the same launch, its isolation play_isolation's, and a core limit of 1 byte, hard:
    the runner gives each run that limit (tests_run.c says why), and could not raise a lower one of the daemon's."""

    BOUNDS = container.Docker.BOUNDS + ["--ulimit", "core=1:1"]

    def _launch(self, *args, **named):
        kept = container.ISOLATION
        container.ISOLATION = play_isolation(kept)  # (read by container.Docker._launch when it builds its command)
        try:
            return super()._launch(*args, **named)
        finally:
            container.ISOLATION = kept


def launch_in_docker(steps, command, mounts, pids, seconds, blame, what, play=False):
    return reference.launch(steps.play_docker if play else steps.docker, command, mounts, pids, seconds, blame, what)


LAUNCH = launch_in_docker  # (the tests' own copy runs the same commands without Docker: test_tests.py)


@contextlib.contextmanager
def bounded_folder(path, megabytes, inodes):
    """reference.bounded_folder, its number of files the caller's: a memory file system of its own, root's (as the
    reference kind's: a play container's root may make it 0755), gone when the step ends."""
    os.mkdir(path)
    try:
        container.mount_point("mount", "-t", "tmpfs", "-o", f"size={int(megabytes)}m,nr_inodes={int(inodes)},mode=0777,nosuid,nodev",
                              "tmpfs", path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.rmdir(path)
        raise
    try:
        yield path
    except BaseException:
        try:
            container.mount_point("umount", path)
            os.rmdir(path)
        except (JudgeError, OSError) as error:
            log(f"a bounded folder could not be given back ({clean(str(error), 300)}): the judgement's own outcome stands")
        raise
    container.mount_point("umount", path)
    os.rmdir(path)


class Steps:
    """The containers of one judgement: the image, the manifest's bounds, the work folder."""

    def __init__(self, image, manifest, work):
        memory = f"{manifest['memory_mb']}m"
        self.docker = container.Docker(image, memory=memory) if image else None
        self.play_docker = PlayDocker(image, memory=memory) if image else None
        self.manifest, self.work, self.count = manifest, work, 0

    def folder(self, name):
        self.count += 1
        return os.path.join(self.work, f"{self.count:03d}-{name}")

    @contextlib.contextmanager
    def bounded(self, name, megabytes, inodes=16384):
        path = self.folder(name)
        if TMPFS:
            with bounded_folder(path, megabytes, inodes) as path:
                yield path
            return
        os.mkdir(path)
        os.chmod(path, 0o777)
        try:
            yield path
        finally:
            shutil.rmtree(path, ignore_errors=True)

    def run(self, command, mounts, seconds, blame, what, play=False):
        # (a play container holds, beside the kind's own processes, what its runs may start: RUN_PROCESSES for each of
        # the runs it plays side by side, so that those of one shard never take the runner's own from another)
        pids = (8 + (RUN_PROCESSES if play else 0)) * self.manifest["jobs"] + 64
        return LAUNCH(self, command, mounts, pids, seconds, blame, what, play=play)

    def lists(self, name, entries):
        folder = self.folder(name)
        for file_name, lines in entries.items():
            reference.keep_file(folder, file_name, "".join(f"{line}\n" for line in lines).encode())
        return folder


def kind_folder(steps):
    folder = steps.folder("kind")
    for name in KIND_FILES:
        with open(os.path.join(HERE, name), "rb") as f:
            reference.keep_file(folder, name, f.read())
    return folder


def inputs_folder(steps, numbered):
    folder = steps.folder("cases")
    os.makedirs(folder)
    os.chmod(folder, 0o755)
    for number, given in numbered:
        reference.keep_file(folder, f"c{number}.in", given)
    return folder


def results_files(manifest, cases):
    """What one play container may make for the host: three files a case (its answer, its two lists of words), gcov's
    JSON for each file of the library, three files a shard, a few more."""
    return 3 * cases + len(manifest["library"]) + 3 * manifest["jobs"] + 256


def results_megabytes(manifest, cases, mutants):
    """What one play container may write for the host: each case's answer and its words, gcov's JSON for each file of
    the library, a line for each mutant; never less than 16 MB."""
    answers = cases * (manifest["answer_bytes"] + 1024 + 256)
    return (answers + len(manifest["library"]) * COVERAGE_BYTES + mutants * 64) // (1 << 20) + 16


def built_files(mutants):
    """What the build container may make in its folder: a binary or a mark for each mutant, beside what every build makes
    (its objects, its binaries, each shard's own folder: far fewer than 16,384)."""
    return 16384 + mutants


# What the play says of the library's runs on one case: how its first and its second run ended, whether their answers
# are the same, the first's answer; the sanitizers' build's end and whether its answer is the first's (None, False where
# it did not play), and the report it left where it was asked for one (None where not, or where it left none); each reference's two Answers, where they were asked.
Played = collections.namedtuple("Played", "how again same answer sanitized sanitized_same report references", defaults=(None, ()))

NUMBER_TEXT = r"(0|[1-9][0-9]{0,9})"
ENDED_TEXT = r"(exit:[0-9]{1,3}|signal:[0-9]{1,2}|steps|long)"
# One line of a play's outcomes: a mutant no case killed; a kill, by the case numbered, and how its killing run ended;
# a mutant left out, on the case numbered: a run the clock or the memory bound ended (clock, oom), or two answers for
# one input (unstable).
OUTCOME = re.compile(rf"none {NUMBER_TEXT}|kill {NUMBER_TEXT} {NUMBER_TEXT} {ENDED_TEXT}|(clock|oom|killed|unstable|setup) {NUMBER_TEXT} {NUMBER_TEXT}")
LEFT_OUT = ("clock", "oom", "killed", "unstable")
# One line of a shard's control: a case it did not answer as the library's own run did, and how its run there ended.
CONTROL = re.compile(rf"{NUMBER_TEXT} (exit:[0-9]{{1,3}}|signal:[0-9]{{1,2}}|steps|long|clock|oom|killed|setup)")


def ended(words, blame, what):
    """The runner's words for how a run ended (ENDED), checked."""
    text = words.decode("ascii", "replace").strip()
    if not ENDED.fullmatch(text):
        raise blame(f"the play left no well-formed end for {what}")
    return text


ANSWERED = re.compile(r"([a-z]+(?::[0-9]{1,3})?) ([0-9a-f]{64})")  # one run's line (tests_play.sh, answered)


def answers_left(data, count, blame, what):
    """The Answers of `count` runs, a line each; anything else is `blame`'s."""
    lines = [ANSWERED.fullmatch(line) for line in (data or b"").decode("ascii", "replace").splitlines()]
    if len(lines) != count or None in lines:
        raise blame(f"the play left no well-formed answers for {what}")
    return [Answer(ended(line[1].encode(), blame, what), line[2]) for line in lines]


def by_reference(answers):
    return answers[:2], answers[2:]


def read_play(results, numbers, played, library, manifest, blame, sanitize=False):
    """What one play container left: {case number: Played}, (lines, branches) of its coverage (or, where the play could not measure it, its words why),
    {mutant: (outcome, case number or None, how its killing run ended or None)}, {case number: how the control's run
    ended} for each case a shard's control did not answer as the library's own run did. Anything missing or ill-formed is
    `blame`'s: the container is the kind's own commands."""
    def left(relative, most):
        try:
            return read_output(results, relative, most)
        except Refusal as error:
            raise blame(f"the play: {clean(str(error), 200)}") from None

    def need(relative, most):
        data = left(relative, most)
        if data is None:
            raise blame(f"the play left no {relative}")
        return data
    need("played", 0)
    note = read_output(results, "notes", 512)
    if note:
        log("the play: " + plain(note, 300))
    answers = {}
    for number in numbers:
        how = ended(need(f"p/c{number}.st", 64), blame, f"case {number}")
        words = dict(line.split(" ", 1) for line in need(f"p/c{number}.words", 512).decode("ascii", "replace").splitlines() if " " in line)
        if set(words) not in ({"again", "same"}, {"again", "same", "sanitized", "sanitized_same"}) \
                or any(words.get(key) not in (None, "0", "1") for key in ("same", "sanitized_same")):
            raise blame(f"the play left no well-formed words for case {number}")
        again = ended(words["again"].encode(), blame, f"case {number}, its second run")
        sanitized = ended(words["sanitized"].encode(), blame, f"case {number} under the sanitizers") if "sanitized" in words else None
        answers[number] = Played(how, again, words["same"] == "1", need(f"p/c{number}.out", manifest["answer_bytes"] + 1024),
                                 sanitized, words.get("sanitized_same") == "1", left(f"p/c{number}.report", REPORT_BYTES),
                                 by_reference(answers_left(left(f"p/c{number}.references", 1024), 4, blame, f"case {number}, the references"))
                                 if sanitize and references_of(manifest) else ())
    lines, branches = set(), set()
    fault = left("coverage.fault", 4096)
    for index, path in enumerate(library if fault is None else ()):
        more_lines, more_branches = coverage(need(f"coverage{index}.json", COVERAGE_BYTES), path)
        lines |= more_lines
        branches |= more_branches
    outcomes, said_lines = {}, 0
    for shard in range(manifest["jobs"]):
        need(f"kills{shard}.done", 0)
        for line in need(f"kills{shard}", 16 << 20).decode("ascii", "replace").splitlines():
            said, said_lines = OUTCOME.fullmatch(line), said_lines + 1
            if said is None:
                raise blame("the play wrote an outcome that is not well formed")
            if said.group(1) is not None:
                outcomes[int(said.group(1))] = ("none", None, None)
            elif said.group(2) is not None:
                outcomes[int(said.group(2))] = ("kill", int(said.group(3)), said.group(4))
            else:
                outcomes[int(said.group(6))] = (said.group(5), int(said.group(7)), None)
    if said_lines != len(played) or sorted(outcomes) != sorted(played) or any(case is not None and case not in numbers for _, case, _ in outcomes.values()):
        raise blame("the play's outcomes are not one for each mutant played")
    controls = {}
    for shard in range(manifest["jobs"]):
        for line in need(f"control{shard}", 1 << 20).decode("ascii", "replace").splitlines():
            said = CONTROL.fullmatch(line)
            if said is None or int(said.group(1)) not in numbers:
                raise blame("the play wrote a word of a control's that is not well formed")
            controls.setdefault(int(said.group(1)), said.group(2))
    return answers, (lines, branches) if fault is None else plain(fault, 300), outcomes, controls


def driver_and_library_sources(tip, manifest, steps):
    """(the folder the containers read the tip's library, headers and driver from, the files it holds). Everything in it
    is given one fixed time (container.TIME): the time of the file a compiler reads, which __TIMESTAMP__ says, is then the
    same in every judgement."""
    sources = steps.folder("sources")
    listed = manifest["library"] + manifest["include"] + manifest["driver"]
    files = reference.copy_paths(tip, sorted({p for p in listed if not any(p.startswith(o + "/") for o in listed)}), sources, JudgeError)
    container.fixed_times(sources)
    return sources, files


C_SOURCES = (".c", ".h", ".inc", ".def")  # there, a « #line » followed by anything is the directive (a macro may give its number)
LINE_DIRECTIVE = re.compile(rb'(?m)^[ \t]*#[ \t]*(?:line\b|[0-9]+[ \t]+")')
LINE_WRITTEN = re.compile(rb'(?m)^[ \t]*#[ \t]*(?:line[ \t]+[0-9]+[ \t\r]*(?:"|$)|[0-9]+[ \t]+")')  # (elsewhere, written out: a source may include a file of any name, and a Makefile say « # line endings »)


def no_line_directive(sources, files):
    """TipFault where a file the project's sources may include says that its lines are another file's (« #line », « # 12 "x.y" »): a
    report's frames would then name that other file, and the place of a bug, its key, would not be the judge's to tell."""
    for relative in sorted(files):
        with open(os.path.join(sources, relative), "rb") as f:
            if (LINE_DIRECTIVE if relative.endswith(C_SOURCES) else LINE_WRITTEN).search(f.read()):
                raise TipFault(f"{relative} holds a #line directive: the bugs level cannot tell where a bug of such a library is")


def references_sources(tip, manifest, steps):
    """The folder the build reads the references from, each in a folder of its own that holds nothing else; None without."""
    if not references_of(manifest):
        return None
    folder = steps.folder("references")
    for number, one in enumerate(references_of(manifest)):
        listed = one["files"] + one["include"]
        reference.copy_paths(tip, sorted({p for p in listed if not any(p.startswith(o + "/") for o in listed)}), os.path.join(folder, str(number)), JudgeError)
    container.fixed_times(folder)  # (as the library's own sources: driver_and_library_sources)
    os.chmod(folder, 0o755)
    return folder


def plan_folder(steps, manifest, made):
    theirs = {f"reference{number}{suffix}": one[field] for number, one in enumerate(references_of(manifest))
              for suffix, field in (("", "files"), (".include", "include"))}
    return steps.lists("plan", {**theirs, "library": manifest["library"], "driver": manifest["driver"], "include": manifest["include"],
                                "mutants": [f"{n} {k} {offset} {length} {choice}" for n, (k, offset, length, choice, _) in enumerate(made)]})


def build(steps, sources, plan, kind, built, manifest, what, level=None, references=None):
    """The build container. `level`: None for the data level's own build; « and-reported » for it and the reported
    library; « bugs » for the reported library alone. `references` (references_sources): the two references are built too,
    and with « bugs » the library as the cases play it."""
    started = time.monotonic()
    steps.run(["sh", "/kind/tests_play.sh", "build", "/src", "/plan", "/kind", "/out", manifest["std"], str(manifest["steps"]),
               str(manifest["jobs"])] + ([level or "data", "/references"] if references else [level] if level else []),
              [(sources, "/src", True), (plan, "/plan", True), (kind, "/kind", True), (built, "/out", False)]
              + ([(references, "/references", True)] if references else []),
              manifest["build_seconds"], TipFault, what)
    STATE["seconds"]["build"] = round(time.monotonic() - started, 1)


REFERENCES = ("reference0", "reference1")  # the two references' binaries


def binaries(built, manifest, names):
    """TipFault unless the build ended and left each of these binaries."""
    if read_output(built, "built", 0) is None or any(read_output(built, name, manifest["output_mb"] << 20) is None for name in names):
        raise TipFault("the build of the library left no binary")


# ---------------------------------------------------------------- one judgement

def image_of():
    return container.image_id(container.build_image((), os.environ.get("BEE_JUDGE_NETWORK")))


def judge(args, work):
    """One judgement, step by step (docs/tests-judge.md). Returns the report's figures; Refusal: code 1; JudgeError: code 2."""
    container.new_judgement()
    STATE["step"] = 1
    manifest = read_manifest(args.tip)
    path = case_of(args.task_file, manifest)
    STATE["case"] = path
    needed = budget(manifest)
    if needed > args.budget:
        raise JudgeError(f"the manifest's bounds add up to {needed} s, above the {args.budget} s a judgement of this project is given")
    cases = tip_cases(args.tip, manifest)
    if asks_a_bug(path, manifest) and not args.tip_itself:
        return judge_bug(args, manifest, path, cases, work)
    bugs = tip_bugs(args.tip, manifest) if "bugs" in manifest and args.tip_itself else None  # (a case's own question reads none)
    if bugs is not None and not bugs_fit(len(bugs), manifest):  # (said here, before anything runs: never a play that ends at its bound)
        raise TipFault(f"the tip holds {too_many_bugs(len(bugs), manifest)}")
    if not args.tip_itself:  # what can be told of a candidate without running anything is told first
        only_the_case_is_new(args.tip, args.candidate, path)
        try:
            data = read_output(args.candidate, path, manifest["case_bytes"])
        except Refusal as error:
            raise Refusal(f"{path}: larger than the manifest's case_bytes ({manifest['case_bytes']}), or not a plain file: "
                          f"{clean(str(error), 200)}") from None
        new = parse_case(data, manifest, Refusal, path)
        same = next((name for name, given, _, _ in cases if given == new[0]), None)
        if same is not None:
            raise Refusal(f"{path}: the same input as the tip's case {same}: it adds nothing")
    if len(cases) + 1 > manifest["cases_most"] and not args.tip_itself:
        raise Refusal(f"the tip holds the manifest's cases_most ({manifest['cases_most']}): no case more is taken")

    STATE["step"] = 2
    steps = Steps(None if LAUNCH is not launch_in_docker else image_of(), manifest, work)
    sources, files = driver_and_library_sources(args.tip, manifest, steps)
    if bugs is not None:
        no_line_directive(sources, files)
    library = []
    for relative in manifest["library"]:
        with open(os.path.join(sources, relative), "rb") as f:
            library.append((relative, f.read()))
    made = mutants(library)
    if len(made) > manifest["mutants_most"]:
        raise JudgeError(f"the library gives {len(made)} mutants, above the manifest's mutants_most ({manifest['mutants_most']}): "
                         "every mutant is played, so the manifest allows them all, or the library is cut into fewer files")
    kind = kind_folder(steps)
    plan = plan_folder(steps, manifest, made)
    references = references_sources(args.tip, manifest, steps)

    STATE["step"] = 3
    STATE["seconds"] = {}  # (each container's time on this machine, for hive.py measure: never a figure)
    with steps.bounded("built", manifest["output_mb"], built_files(len(made))) as built:
        build(steps, sources, plan, kind, built, manifest, "the build of the library and its mutants",
              None if bugs is None else "and-reported", references)
        try:
            binaries(built, manifest, ("plain", "runner", "control") + (() if bugs is None else ("reported",)) + (REFERENCES if references else ()))
            stillborn = {n for n in range(len(made)) if read_output(built, f"m/{n}.stillborn", 0) is not None}
            living = [n for n in range(len(made)) if n not in stillborn]
            if any(not os.path.isfile(os.path.join(built, "m", str(n))) for n in living):
                raise TipFault("the build of the mutants left a mutant neither built nor stillborn")
        except Refusal as error:
            raise TipFault(f"the build: {clean(str(error), 200)}") from None
        figures = FIGURES  # (what is measured so far, in the report whatever the outcome)
        figures.update({"cases": len(cases), "mutants": len(made), "stillborn": len(stillborn)})
        log(f"{len(made)} mutants, {len(stillborn)} stillborn, {len(cases)} cases at the tip")

        STATE["step"] = 4
        numbers = list(range(len(cases)))
        started = time.monotonic()
        tip_answers, tip_cover, tip_outcomes, tip_controls = play(steps, sources, plan, built, kind, manifest, numbers,
                                                                  [given for _, given, _, _ in cases], living, TipFault, "the tip's cases")
        STATE["seconds"]["tip_play"] = round(time.monotonic() - started, 1)
        for number, (name, _, status, answer) in enumerate(cases):
            ran = tip_answers[number]
            how, said = ran.how, ran.answer
            library_ran(ran, TipFault, TipFault, f"the tip's case {name}")
            if driver_status(how) is None:
                raise TipFault(f"the library's run on the tip's case {name} {end_words(how)}")
            if (driver_status(how), said) != (status, answer):
                raise TipFault(f"the tip's case {name}: its answer is not the library's")
        if isinstance(tip_cover, str):
            raise TipFault(f"the coverage of the tip's cases: {tip_cover}")
        # A mutant whose run the clock or the memory bound ended, or that answered one input two ways, is left out of
        # every count, the candidate's too: neither a kill, nor a fault of the tip's.
        no_setup(tip_outcomes, TipFault, "the tip's case")
        for at, word in sorted(tip_controls.items()):
            control_differs(word, TipFault, TipFault, f"the tip's case {cases[at][0]}")
        left_out = {mutant for mutant, (outcome, _, _) in tip_outcomes.items() if outcome in LEFT_OUT}
        killed = {mutant for mutant, (outcome, _, _) in tip_outcomes.items() if outcome == "kill"}
        survivors = [mutant for mutant in living if mutant not in killed and mutant not in left_out]
        figures.update({"killed_tip": len(killed), "killed_tip_by_steps": sum(1 for _, _, how in tip_outcomes.values() if how == "steps"),
                        "left_out_tip": len(left_out), "lines_tip": len(tip_cover[0]), "branches_tip": len(tip_cover[1])})
        log(f"the tip's cases kill {len(killed)} of {len(living)} mutants ({len(left_out)} left out) and cover "
            f"{len(tip_cover[0])} lines and {len(tip_cover[1])} branches")
        if args.tip_itself:
            if bugs is not None:
                still_shown(steps, built, kind, manifest, bugs, files, cases)
            STATE["step"] = 6
            return {**figures, "killed_new": 0, "killed_new_by_steps": 0, "left_out_new": 0, "new_lines": 0, "new_branches": 0}

        STATE["step"] = 5
        number = len(cases)
        started = time.monotonic()
        new_answers, new_cover, new_outcomes, new_controls = play(steps, sources, plan, built, kind, manifest, [number], [new[0]], survivors,
                                                                  JudgeError, "the candidate's case", sanitize=True)
        STATE["seconds"]["new_play"] = round(time.monotonic() - started, 1)
    STATE["step"] = 6
    ran = new_answers[number]
    how, said, sanitized = ran.how, ran.answer, ran.sanitized
    library_ran(ran, JudgeError, Refusal, path)
    if driver_status(how) is None:
        raise Refusal(f"{path}: the library's run on its input {end_words(how)}" + (f" ({manifest['steps']})" if how == "steps" else
                      f" (a crash is a bug: {not_a_case(manifest, ran)})" if how.startswith("signal:") else ""))
    outcome, what = references_say(ran.references, manifest) if ran.references else (None, None)
    # (where the sanitizers report on it, that is said below: it is claimed so)
    if outcome == "agree" and what != answer_of(how, said) and sanitized != f"exit:{SANITIZERS_STATUS}":
        taken = sanitized is not None and driver_status(sanitized) is not None  # (else no difference is taken there: difference_shown)
        raise Refusal(f"{path}: the two references give another answer than the library, and the same: a case would pin what looks like a bug"
                      + (f" (claim it as a bug, under {manifest['bugs']['folder']}/, with their answer)" if taken else ""))
    if (driver_status(how), said) != new[1:]:
        raise Refusal(f"{path}: its expected answer is not the library's")
    if outcome == "machine":
        raise JudgeError(f"{path}: {what} (a failure to judge)")
    figures["sanitizers"] = int(sanitized is not None)
    # The sanitizers' build has a step budget four times the library's (its checks may add blocks): past it, or ended
    # by the machine, it says nothing either way, which is a failure to judge, never a refusal nor a pass.
    if sanitized in NO_ANSWER or sanitized == "steps":
        raise JudgeError(f"{path}: the library built with its sanitizers, on its input, {end_words(sanitized)} (a failure to judge)")
    if sanitized is not None and (sanitized != how or not ran.sanitized_same):
        raise Refusal(f"{path}: " + (f"the library's sanitizers report on its input ({not_a_case(manifest, ran)})"
                                     if sanitized == f"exit:{SANITIZERS_STATUS}" else
                                     f"the library built with its sanitizers {end_words(sanitized)} on its input"
                                     + (", and not as the library does" if sanitized != how else ", and answers otherwise than the library")))
    if isinstance(new_cover, str):
        raise JudgeError(f"the coverage of the candidate's case: {new_cover}")
    found = gains(tip_cover, new_cover)
    best = max(found.items(), key=lambda item: (max(item[1]), item[0]), default=("", (0, 0)))
    figures.update({"new_lines": max((lines for lines, _ in found.values()), default=0),
                    "new_branches": max((branches for _, branches in found.values()), default=0)})
    log(f"its case covers, beyond the tip's, at most {figures['new_lines']} lines and {figures['new_branches']} branches of one "
        f"function ({best[0] or 'none'})")
    if max(figures["new_lines"], figures["new_branches"]) < manifest["floor"]:
        raise Refusal(f"{path}: it covers, in no function, the manifest's floor ({manifest['floor']}) of new lines or of new "
                      f"branches (at most {figures['new_lines']} lines, {figures['new_branches']} branches)")
    no_setup(new_outcomes, JudgeError, "the candidate's case")
    if number in new_controls:
        control_differs(new_controls[number], JudgeError, Refusal, path)
    figures["killed_new"] = sum(1 for outcome, _, _ in new_outcomes.values() if outcome == "kill")
    figures["killed_new_by_steps"] = sum(1 for _, _, how in new_outcomes.values() if how == "steps")
    figures["left_out_new"] = sum(1 for outcome, _, _ in new_outcomes.values() if outcome in LEFT_OUT)
    if not figures["killed_new"]:
        raise Refusal(f"{path}: it kills no mutant the tip's cases leave alive ({len(survivors)} of them"
                      + (f", {figures['left_out_new']} left out on its input" if figures["left_out_new"] else "") + ")")
    log(f"its case kills {figures['killed_new']} mutants the tip's cases leave alive")
    return figures


def not_a_case(manifest, ran):
    """Where a bug goes, said to a case that shows one: to the bugs level only where a report of the sanitizers shows it, of
    a kind that level takes, and no stack overflow."""
    if "bugs" not in manifest:
        return "bugs are not taken at this level"
    if ran.sanitized != f"exit:{SANITIZERS_STATUS}":
        return "no report of the sanitizers shows it, and the bugs level takes none without"
    if ran.report is not None and is_stack_overflow(ran.report.decode("latin-1").split("\n")):
        return "a stack overflow, which the bugs level does not take"
    if ran.report is not None and report_kind(ran.report.decode("latin-1").split("\n"))[0] is None:
        return "the sanitizers' report is of no kind the bugs level takes"
    return f"claim it as a bug, under {manifest['bugs']['folder']}/"


def judge_bug(args, manifest, path, cases, work):
    """One judgement of the bugs level: the candidate's one new file under the manifest's folder of bugs, an input on which
    the sanitizers report, or an answer the references give and the library does not. No mutant is made, and the tip's cases are not played. Returns the figures, as judge does."""
    bugs = tip_bugs(args.tip, manifest)
    only_the_case_is_new(args.tip, args.candidate, path, "bug file")
    try:
        data = read_output(args.candidate, path, manifest["case_bytes"])
    except Refusal as error:
        raise Refusal(f"{path}: larger than the manifest's case_bytes ({manifest['case_bytes']}), or not a plain file: "
                      f"{clean(str(error), 200)}") from None
    given, expected = parse_bug(data, manifest, Refusal, path)
    same = next((f"{what} {name}" for what, held in (("case", cases), ("bug", bugs)) for name, theirs, *_ in held if theirs == given), None)
    if same is not None:
        raise Refusal(f"{path}: the same input as the tip's {same}: it adds nothing")
    if len(bugs) + 1 > manifest["cases_most"]:
        raise Refusal(f"the tip holds as many bug files as the manifest's cases_most ({manifest['cases_most']}): no bug more is taken")
    if not bugs_fit(len(bugs) + 1, manifest):
        raise Refusal(f"the tip holds {len(bugs)} bug files, and this one would make {too_many_bugs(len(bugs) + 1, manifest)}")

    STATE["step"] = 2
    steps = Steps(None if LAUNCH is not launch_in_docker else image_of(), manifest, work)
    sources, files = driver_and_library_sources(args.tip, manifest, steps)
    no_line_directive(sources, files)
    kind = kind_folder(steps)
    plan = plan_folder(steps, manifest, [])
    references = references_sources(args.tip, manifest, steps)

    STATE["step"] = 3
    STATE["seconds"] = {}
    with steps.bounded("built", manifest["output_mb"]) as built:
        build(steps, sources, plan, kind, built, manifest, "the build of the library with its sanitizers", "bugs", references)
        try:
            binaries(built, manifest, ("runner", "reported") + (("plain", *REFERENCES) if references else ()))
        except Refusal as error:
            raise TipFault(f"the build: {clean(str(error), 200)}") from None
        STATE["step"] = 4
        shown, differences = still_shown(steps, built, kind, manifest, bugs, files)
        unread = FIGURES["bugs_unread"]
        showing = len(bugs) - FIGURES["bugs_fixed"] - FIGURES["bugs_not_taken"]
        if showing >= manifest["bugs"]["most"]:
            raise Refusal(f"{showing} bugs of the tip still show" + (f" ({unread} of them unread, their runs ended by the clock or the "
                          "memory bound)" if unread else "") + f", and the manifest's bugs allow {manifest['bugs']['most']}: they are fixed before "
                          "another is taken")
        if expected is not None and differences >= manifest["bugs"]["differences"]:
            raise Refusal(f"{path}: {differences} differences of the tip are still open, and the manifest's bugs allow {manifest['bugs']['differences']}: "
                          "nothing the judge measures tells whether two wrong answers are one bug, so another waits for a fix")
        STATE["step"] = 5
        started = time.monotonic()
        (ran,) = play_bugs(steps, built, kind, manifest, [Asked(given, True, expected is not None, expected is not None)],
                            REPORT_RUNS if expected is None else 1, JudgeError, "the candidate's bug")
        STATE["seconds"]["new_play"] = round(time.monotonic() - started, 1)
    STATE["step"] = 6
    no_machine_end(ran, path)
    if expected is not None:
        difference_shown(ran, expected, manifest, files, path)
        log("its input is answered otherwise by the library than by the two references, which agree")
        FIGURES.update({"bug": 1, "bug_report": 0})
        return FIGURES
    found = candidate_place(ran, manifest, files, path)
    known = next((name for name, places in shown.items() if found[1:] in places), None)
    if known is not None:
        raise Refusal(f"{path}: the tip's bug {known} still shows a bug in {place_words(found)}: one is taken there at a time, and this one "
                      f"({found[0]}) waits for its fix")
    log(f"its input shows a bug where no bug file of the tip shows one: {found[0]} in {place_words(found)}")
    FIGURES.update({"bug": 1, "bug_report": 1})
    return FIGURES


# What a play is asked of one input: whether the reported library plays it, the library as the cases play it (twice), the
# two references (twice each).
Asked = collections.namedtuple("Asked", "given reported library references")
# What it says of it: how each run on the reported library ended, and the report each left (None where it left no one
# report); the library's two Answers; each reference's two.
PlayedBug = collections.namedtuple("PlayedBug", "ends reports library references", defaults=((), ()))


def no_machine_end(ran, what, words=NO_ANSWER):
    """A failure to judge where one of the library's runs on a bug file ended in one of `words`: by the clock, the memory bound or a kill
    the runner did not send, or could not be set up."""
    for word in (*ran.ends, *(answer.how for answer in ran.library)):
        if word in words:
            raise JudgeError(f"{what}: the library's run on its input {end_words(word)} (a failure to judge)")


def candidate_place(ran, manifest, files, path):
    """(kind, file, function) of the bug a candidate's input shows, the same at each of its runs, the kind too: an input that
    shows now one, now another depends on what no case file holds. Refusal where it shows none."""
    found = []
    for word, data in zip(ran.ends, ran.reports):
        if word != f"exit:{SANITIZERS_STATUS}":
            raise Refusal(f"{path}: the sanitizers report nothing on its input: the library built with them {end_words(word)}")
        if data is None:
            raise Refusal(f"{path}: the library built with its sanitizers leaves no report on its input, or more than one file")
        place, why = report_place(data, manifest, files)
        if place is None:
            raise Refusal(f"{path}: {why}")
        found.append(place)
    if len(set(found)) != 1:
        raise Refusal(f"{path}: the sanitizers do not report the same bug every time on its input")
    return found[0]


def references_say(references, manifest):
    """What the two references say of one input, each asked twice: ("agree", their Answer), the same status and bytes; or why
    they say none, in words: ("machine", ...) where a run was ended by the clock, the memory bound or a kill, or could not
    be set up; ("none", ...) where one ends otherwise than a driver, or answers two ways; ("open", ...) where one says that
    the specification leaves the answer open; ("apart", ...) where they answer otherwise than each other."""
    said = [("the reference " + one["files"][0], *answers) for one, answers in zip(references_of(manifest), references)]
    for name, *answers in said:
        for answer in answers:
            if answer.how in NO_ANSWER:
                return "machine", f"{name}: its run on the input {end_words(answer.how)}"
    for name, first, again in said:
        if first != again and not first.how == again.how == LEFT_OPEN:
            return "none", f"{name} does not answer the input the same way twice"
        if first.how != LEFT_OPEN and driver_status(first.how) is None:
            return "none", f"{name} gives no answer: its run on the input {end_words(first.how)}"
    for name, first, _ in said:
        if first.how == LEFT_OPEN:
            return "open", f"{name} says that the specification leaves the answer to the input open"
    if said[0][1] != said[1][1]:
        return "apart", "the two references do not give the same answer to the input"
    return "agree", said[0][1]


def difference_shown(ran, expected, manifest, files, path):
    """Refusal unless a candidate's difference is one: the two references give the answer its file expects, the library
    ends as a driver ends and gives another, each the same way twice, and the sanitizers do not report."""
    outcome, what = references_say(ran.references, manifest)
    if outcome == "machine":
        raise JudgeError(f"{path}: {what} (a failure to judge)")
    (word,), (data,) = ran.ends, ran.reports
    if word == f"exit:{SANITIZERS_STATUS}":
        place, why = report_place(data, manifest, files) if data is not None else (None, "they leave no report, or more than one file")
        raise Refusal(f"{path}: the sanitizers report on its input: " + (f"no difference is taken there ({why})" if place is None else
                      "claim it as a report (its input followed by « report », and nothing after)"))
    if driver_status(word) is None:
        raise Refusal(f"{path}: no difference is taken where the library built with its sanitizers {end_words(word)}")
    first, again = ran.library
    if first != again:
        raise Refusal(f"{path}: the library does not answer its input the same way twice")
    if driver_status(first.how) is None:
        raise Refusal(f"{path}: the library's run on its input {end_words(first.how)}: that is no answer, and no difference")
    if outcome != "agree":
        raise Refusal(f"{path}: {what}")
    if what != expected:
        raise Refusal(f"{path}: its expected answer is not the references'")
    if first == expected:
        raise Refusal(f"{path}: the library gives the references' answer: there is no difference")


def still_shown(steps, built, kind, manifest, bugs, files, cases=None):
    """({name: {(file, function)}}, how many differences are open) of the tip's bug files, each played TIP_RUNS times. The
    first: its reports that still show a bug of the library's, by their places.
    One whose every run ends as a driver ends is fixed: counted, known to nobody, never a fault. One that shows none, with a
    run ended by the clock, the memory bound or a kill, is unread: counted, with no place, and never a fault either, whatever
    its input does (it was accepted: it must not stop the project). Any other (a crash with no report, a stack overflow, the
    step budget, a report outside the library) shows what this level takes no bug for: counted by itself, never said fixed.
    A run that could not be set up is the machine's alone.
    A difference is open unless the library now gives its answer at both runs (it is then fixed), however else they end;
    one ended by the machine is unread, and open all the same.
    `cases` (the tip against itself): the references play the first of them in the same play (cases_referred), for two
    figures that stop nothing."""
    asked = [Asked(given, expected is None, expected is not None, False) for _, given, expected in bugs]
    referred = (cases or [])[:cases_referred(manifest, len(cases or []), len(bugs))]
    asked += [Asked(given, False, False, True) for _, given, _, _ in referred]
    ran = []
    if asked:
        started = time.monotonic()
        ran = play_bugs(steps, built, kind, manifest, asked, TIP_RUNS, TipFault, "the tip's bugs")
        STATE["seconds"]["tip_bugs"] = round(time.monotonic() - started, 1)
    shown, unread, other, fixed, differences = {}, 0, 0, 0, 0
    for (name, _, expected), one in zip(bugs, ran):
        no_machine_end(one, f"the tip's bug {name}", ("setup",))
        if expected is not None:
            if all(answer == expected for answer in one.library):
                fixed += 1
            else:
                differences += 1
                unread += any(answer.how in NO_ANSWER for answer in one.library)
            continue
        places = {place[1:] for word, data in zip(one.ends, one.reports) if word == f"exit:{SANITIZERS_STATUS}" and data is not None
                  for place in [report_place(data, manifest, files)[0]] if place is not None}
        if places:
            shown[name] = places
        elif any(word in NO_ANSWER for word in one.ends):
            unread += 1
        elif any(driver_status(word) is None for word in one.ends):
            other += 1
        else:
            fixed += 1
    FIGURES.update({"bugs_tip": len(bugs), "bugs_fixed": fixed, "bugs_unread": unread, "bugs_not_taken": other})
    log(f"{len(bugs)} bug files at the tip, {len(bugs) - fixed - other} of which still show their bug ({unread} unread, {differences} differences), "
        f"{other} that show what is not taken")
    if cases is not None and references_of(manifest):
        figures_of_the_references(referred, ran[len(bugs):], manifest)
    return shown, differences


def figures_of_the_references(cases, ran, manifest):
    """What the references say of these cases of the tip's, in figures alone: how many were asked, on how many they give two
    answers, and on how many the same one, which is not the library's (the case's). A case on which one gives none, leaves
    it open or was ended by the machine is in neither."""
    outcomes = []
    for (name, _, status, answer), one in zip(cases, ran):
        if any(said.how == "setup" for answers in one.references for said in answers):
            raise JudgeError(f"the tip's case {name}: a reference's run on its input could not be set up (the machine's)")
        outcome, what = references_say(one.references, manifest)
        outcomes.append("contradicted" if outcome == "agree" and what != answer_of(f"exit:{status}", answer) else outcome)
        if outcomes[-1] in ("apart", "contradicted"):
            log(f"the tip's case {name}: " + ("the two references do not give the same answer" if outcome == "apart" else
                                              "the two references give the same answer, which is not the library's"))
    FIGURES.update({"references_cases": len(cases), "references_apart": outcomes.count("apart"), "cases_contradicted": outcomes.count("contradicted")})


def library_ran(ran, machine, unstable, what):
    """The library's two runs on a case (Played) as the kind requires them before their answer is read: either ended by
    the clock, the memory bound, a kill the runner did not send, or a run that could not be set up, is the machine's or
    the bounds' (`machine`: a failure to judge, the tip's fault on a tip's case), never the case's; two ends or two
    answers are `unstable`'s (the case refused, or the tip at fault)."""
    for word in (ran.how, ran.again):
        if word in NO_ANSWER:
            raise machine(f"{what}: the library's run on its input {end_words(word)}" + (" (a failure to judge)" if machine is JudgeError else ""))
    if ran.again != ran.how or not ran.same:
        raise unstable(f"{what}: the library does not answer its input the same way twice")


def control_differs(word, machine, other, what):
    """A case that a shard's control (the library unmutated, linked as a mutant is and run as that shard's user) did not
    answer as the library's own run did; `word`: how the control's run ended. Such an answer shows who runs the library, or
    from where (its user, its HOME, its TMPDIR), or how it was linked: every mutant would seem killed by it, whatever its
    mutation. Ended by the machine, it is `machine`'s; otherwise `other`'s (the case refused, or the tip at fault)."""
    if word in NO_ANSWER:
        raise machine(f"{what}: the library's run as a mutant is run, on its input, {end_words(word)}" + (" (a failure to judge)" if machine is JudgeError else ""))
    raise other(f"{what}: the library does not answer its input the same way when it is run as its mutants are (as another user, with "
                "another HOME and TMPDIR): no kill can be told on such a case")


def no_setup(outcomes, blame, where):
    """A mutant's run that could not be set up is the machine's: `blame`'s, never a kill nor a mutant left out."""
    for mutant, (outcome, case, _) in sorted(outcomes.items()):
        if outcome == "setup":
            raise blame(f"mutant {mutant}'s run on {where} (number {case}) could not be set up (the machine's)")


def driver_status(how):
    """The driver's own status, where the run ended as a driver ends (exit 0 to 63); None for any other end."""
    found = ENDED.fullmatch(how)
    return int(found.group(1)) if found and found.group(1) is not None and int(found.group(1)) <= STATUS_MOST else None


def end_words(how):
    """How a run ended, in words."""
    found = ENDED.fullmatch(how)
    if found is None:
        return "ended in a way the runner does not say"
    if found.group(1) is not None:
        return f"ends with status {found.group(1)}" + ("" if int(found.group(1)) <= STATUS_MOST else f" (a driver's are 0 to {STATUS_MOST})")
    if found.group(2) is not None:
        return f"is ended by the signal {found.group(2)}"
    return {"steps": "passes the step budget", "long": "writes more than its answer's bound", "clock": "is stopped at its time bound", "oom": "is ended by the memory bound",
            "killed": "is ended by a kill the runner did not send", "setup": "could not be set up (the machine's)"}[found.group(3)]


def memory_kilobytes(manifest):
    """The address space of one run of the library, a mutant or a reference: the same in every play, or the library could
    answer a bug file otherwise than a case."""
    return manifest["memory_mb"] * 1024 // (manifest["jobs"] + 1)


def play(steps, sources, plan, built, kind, manifest, numbers, given, played, blame, what, sanitize=False):
    """One play container: the cases numbered `numbers` (their inputs `given`), the mutants `played` on them; with
    `sanitize`, the library built with its sanitizers on them too."""
    cases = inputs_folder(steps, zip(numbers, given))
    lists = steps.lists("play", {"cases": numbers, "play": played})
    for name in ("library", "driver", "include"):
        shutil.copyfile(os.path.join(plan, name), os.path.join(lists, name))
        os.chmod(os.path.join(lists, name), 0o644)
    with steps.bounded("work", manifest["output_mb"]) as work, \
            steps.bounded("results", results_megabytes(manifest, len(numbers), len(played)), results_files(manifest, len(numbers))) as results:
        steps.run(["sh", "/kind/tests_play.sh", "play", "/src", "/plan", "/built", "/cases", "/work", "/results",
                   str(manifest["run_seconds"]), str(manifest["answer_bytes"]), str(memory_kilobytes(manifest)),
                   str(manifest["jobs"]), "0" if not sanitize else "bugs" if "bugs" in manifest else "1"],
                  [(sources, "/src", True), (lists, "/plan", True), (built, "/built", True), (cases, "/cases", True), (kind, "/kind", True),
                   (work, "/work", False), (results, "/results", False)], manifest["play_seconds"], blame, f"the play of {what}", play=True)
        return read_play(results, numbers, played, manifest["library"], manifest, blame, sanitize)


def play_bugs(steps, built, kind, manifest, asked, times, blame, what):
    """One play container: these inputs (Asked), the reported library `times` times on each it plays. [PlayedBug]."""
    cases = inputs_folder(steps, enumerate(one.given for one in asked))
    lists = {"cases": [number for number, one in enumerate(asked) if one.reported]}
    megabytes = (len(lists["cases"]) * times * (REPORT_BYTES + 4096) + len(asked) * 4096 + manifest["answer_bytes"]) // (1 << 20) + 16
    if references_of(manifest):
        lists.update({"differences": [number for number, one in enumerate(asked) if one.library],
                      "referred": [number for number, one in enumerate(asked) if one.references]})
    lists = steps.lists("play", lists)
    with steps.bounded("work", manifest["output_mb"]) as work, \
            steps.bounded("results", megabytes, len(asked) * (2 * times + 2) + 256) as results:
        steps.run(["sh", "/kind/tests_play.sh", "bugs", "/plan", "/built", "/cases", "/work", "/results", str(manifest["run_seconds"]),
                   str(manifest["answer_bytes"]), str(times), str(memory_kilobytes(manifest))],
                  [(lists, "/plan", True), (built, "/built", True), (cases, "/cases", True), (kind, "/kind", True),
                   (work, "/work", False), (results, "/results", False)], manifest["play_seconds"], blame, f"the play of {what}", play=True)
        return read_bugs(results, asked, times, blame)


def read_bugs(results, asked, times, blame):
    """What a play of bug files left, read through the safe reader: [PlayedBug]. A report is there or not; anything else
    missing or ill-formed is `blame`'s: the container is the kind's own commands."""
    def left(relative, most):
        try:
            return read_output(results, relative, most)
        except Refusal as error:
            raise blame(f"the play: {clean(str(error), 200)}") from None
    if left("played", 0) is None:
        raise blame("the play left no played")
    note = left("notes", 512)
    if note:
        log("the play: " + plain(note, 300))
    ran = []
    for number, one in enumerate(asked):
        turns = range(1, times + 1) if one.reported else ()
        ends = [ended(left(f"r/b{number}.{turn}.st", 64) or b"", blame, f"bug {number}") for turn in turns]
        reports = [left(f"r/b{number}.{turn}.report", REPORT_BYTES) for turn in turns]
        library = answers_left(left(f"r/b{number}.library", 1024), 2, blame, f"bug {number}") if one.library else ()
        references = by_reference(answers_left(left(f"r/b{number}.references", 1024), 4, blame, f"input {number}, the references")) if one.references else ()
        ran.append(PlayedBug(ends, reports, library, references))
    return ran


def write_report(path, report):
    """The report, whole or not at all."""
    if not path:
        return
    folder = os.path.dirname(os.path.abspath(path))
    os.makedirs(folder, exist_ok=True)
    fd, temporary = tempfile.mkstemp(dir=folder, prefix=".tests-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(json.dumps(report, indent=1, sort_keys=True) + "\n")
        os.replace(temporary, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(temporary)
        raise


def stopped(number, frame):
    """SIGTERM's handler, as the reference kind's: the judgement unwinds (its bounded folders given back), code 2."""
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
    raise SystemExit(2)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Bee's judge of the tests kind: one new case file (or bug file).")
    parser.add_argument("--tip", required=True, help="the project's tip, written out (the base's tree)")
    parser.add_argument("--candidate", help="the candidate's tree, written out")
    parser.add_argument("--task-file", action="append", help="the file the task lists: <cases>/<name>.case (or <bugs>/<name>.case)")
    parser.add_argument("--budget", type=int, default=3600, help="seconds a whole judgement of this project is given")
    parser.add_argument("--tip-itself", action="store_true", help="the commit judged is the tip's: does the machine work?")
    parser.add_argument("--workdir", help="where this judgement's folders are made")
    parser.add_argument("--json", help="where the report is written")
    parser.add_argument("--keep", action="store_true", help="keep the work folder")
    parser.add_argument("--image-only", action="store_true", help="prepare the image, and stop")
    args = parser.parse_args(argv)
    if args.image_only:
        read_manifest(args.tip)
        log("image ready: " + image_of())
        return 0
    if not args.tip_itself and not args.candidate:
        raise JudgeError("--candidate is needed, unless --tip-itself")
    if args.workdir:
        os.makedirs(args.workdir, exist_ok=True)
    work = tempfile.mkdtemp(prefix="tests-", dir=args.workdir)
    os.chmod(work, 0o755)
    signal.signal(signal.SIGTERM, stopped)
    STATE.clear()
    FIGURES.clear()
    try:
        figures = judge(args, work)
    finally:
        if args.keep:
            log(f"work folder kept: {work}")
        else:
            shutil.rmtree(work, ignore_errors=True)
    write_report(args.json, {"kind": "tests", "code": 0, **STATE, **figures})
    log(f"correct: {figures}")
    return 0


def stop(code, message, json_path, fault=None):
    """The judge stops (1 refused, 2 failure to judge): the reason on the error output, and in the report."""
    message = plain(message, 4000)
    print(message, file=sys.stderr)
    try:
        write_report(json_path, {"kind": "tests", "code": code, "reason": message, **({"fault": fault} if fault else {}), **STATE, **FIGURES})
    except (OSError, ValueError):
        pass
    return code


def outcome_of(argv=None):
    """main's outcome as the exit code, every error said as the kind says it (the command line's own entry, and the tests')."""
    where = next((argv[i + 1] for i, word in enumerate(argv[:-1]) if word == "--json"), None) if argv else None
    try:
        return main(argv)
    except Refusal as refusal:
        return stop(1, f"judge: REFUSED: {clean(str(refusal), 2000)}", where)
    except TipFault as error:
        return stop(2, f"judge: failure to judge, on the tip's side (not the candidate's): {clean(str(error), 2000)}", where, "tip")
    except MachineFailure as error:
        return stop(2, f"judge: failure to judge, of the machine: {clean(str(error), 2000)}", where)
    except JudgeError as error:
        return stop(2, f"judge: failure to judge: {clean(str(error), 2000)}", where)
    except Exception:  # noqa: BLE001 — a defect of the judge itself: never a success, never a raw trace
        return stop(2, "judge: internal error: " + clean(traceback.format_exc(), 3000), where)


if __name__ == "__main__":
    sys.exit(outcome_of(sys.argv[1:]))
