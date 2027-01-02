#!/usr/bin/env python3
"""Bee's judge of the second kind, « reference »: a candidate is right when its unit answers exactly as a
reference does, on cases drawn when it is judged (docs/reference-judge.md).

  reference.py --tip TREE --candidate TREE --unit NAME --task-file PATH [--task-file PATH …] --budget SECONDS
               [--tip-itself] [--seed HEX] [--workdir DIR] [--json FILE] [--keep]
  reference.py --tip TREE --image-only

Exit code: 0 correct, 1 refused (the candidate's doing), 2 failure to judge (the machine's, the project's or the
registry's own).

Who holds what. This file, the isolation (container.py) and the safe reading (reading.py) are the registry's: they
run on the judge's machine. The project's part is at ITS TIP, under paths a candidate cannot change: a manifest
that is data (bee/reference/project.json), two build scripts, two drivers, a generator, the reference itself. The
candidate brings the files of ONE unit. Nothing of the tip and nothing of the candidate runs on the host: scripts,
compilers, drivers and the generator run in containers without network, each bounded by this file.

The two rules (docs/reference-judge.md):
  R1  a candidate answers only for binaries of its own unit, built from the tip's skeleton and its own files;
  R2  a unit is right when it is right in every build and every run drawn for it: several binaries built with
      different nonces, each run several times on the cases in different orders, every file of answers exactly
      the expected one.
"""

import argparse
import contextlib
import hashlib
import json
import math
import os
import random
import re
import secrets
import shutil
import signal
import stat
import struct
import sys
import tempfile
import time
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import container  # noqa: E402
from reading import JudgeError, MachineFailure, Refusal, clean, log, plain, read_output  # noqa: E402

MANIFEST = "bee/reference/project.json"
BUILD_REFERENCE, BUILD_UNIT = "bee/reference/build-reference", "bee/reference/build-unit"
MANIFEST_BYTES = 256 * 1024
NAME = re.compile(r"[a-z0-9_]{1,32}")
# A path of the project's tree as the manifest may name one: plain names, no « . » or « .. », nothing hidden.
PATH = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,99}(?:/[A-Za-z0-9_][A-Za-z0-9_.-]{0,99}){0,15}")
# Every number of the manifest lies between a floor and a cap of the kind's own: (floor, cap).
NUMBERS = {"variants": (2, 8), "runs": (2, 8), "build_seconds": (5, 900), "run_seconds": (1, 300),
           "reference_seconds": (5, 900), "memory_mb": (64, 4096), "build_processes": (8, 256), "output_mb": (1, 1024),
           "unit_bytes": (1, 1 << 20)}
UNIT_NUMBERS = {"cases": (1, 100000), "case_bytes": (1, 65536), "answer_bytes": (1, 1 << 20)}
STREAM_BYTES = 64 << 20  # a whole file of cases, or of answers: as it is written, never the product of the manifest's bounds (most cases are
#                          small, and a rare large one among them is no reason to draw few: a manifest of 32 KiB cases could ask for 2,047)
SOURCE_BYTES = 64 << 20  # what one container is given of the project's tree
ENTRIES = 20000          # files and folders under the paths one container is given
# An image's name -> the packages added to the common judge's image (tools/judge/Dockerfile.base). « rust »: the
# compiler and the linker a port to Rust is built with, as the system's own release packages them. « wasm »: what a
# project builds a unit into a WebAssembly module with, and that module into a native driver: clang 18 for the wasm32
# target, its linker (wasm-ld), and wabt (wasm-objdump, wasm-validate, wasm2c and its runtime), from the same release.
# Deliberately not compiler-rt for wasm32 (libclang-rt-18-dev-wasm32): a unit's module links with no runtime library,
# so what would need one (128-bit integers, long double) stops its link. The relay kind reads the same table (relay.py).
IMAGES = {"common": (), "rust": ("rustc", "lld"), "wasm": ("clang-18", "lld-18", "wabt")}
CONTROL = 3              # the control's builds are given this many times a candidate's time
GRACE = 30               # a container ends itself this many seconds after its time bound, should the judge be gone (above OVERHEAD)
OVERHEAD = 10            # seconds counted for one container's start and end: allowed on top of its bound for Docker's start-up (launch)
SEED = re.compile(r"[0-9a-f]{64}")
STATE = {}               # what the report says of a judgement that stops: the step, the seed
SHARED = []              # the manifest's reference paths a candidate's build also gets (shared_with_skeleton), said after the outcome
# What a unit's file in the « rust » image may not hold (rust_refusal), read twice: on its code (rust_code: comments and
# literals left out) and on its whole text, each of Rust's white-space characters a plain space in both. What brings in
# code, bytes or a symbol that is not the port's own Rust: a built-in macro that reads a file at compile time or gives
# assembly, called by name or through a macro's fragment (RUST_FORMS), or named in a use statement, as is any fragment
# there (RUST_USE_NAMES); the keyword extern, in any form; a module read from another file; an attribute made from a
# macro's fragment; and, inside an attribute (#[...] or #![...], cfg_attr included), what names or places a symbol for the
# linker, links a library or reads a module from another path, or a macro's fragment (RUST_ATTRIBUTE_WORDS). And a
# macro's definition (macro_rules, a macro item): a declarative macro can put any of those calls together from separate
# tokens, so a unit defines none (it may call the skeleton's and the language's). Every scan is linear in the
# text; the text is RUST_TEXT_MOST characters at most, and the whole rule has RUST_CHECK_SECONDS.
RUST_MACROS = ("include", "include_str", "include_bytes", "asm", "global_asm", "naked_asm")
# What reads the build's environment at compile time: refused as calls, and named in a use statement (`use std::env`
# brings in the macro with the module, renamed or not): a unit that reads the environment when it runs writes the whole
# path, std::env::var(...), with no use. A plain identifier of that name (a variable env) is none.
RUST_ENVIRONMENT = ("env", "option_env")
RUST_FORMS = re.compile(r"\b(?:" + "|".join(RUST_MACROS + RUST_ENVIRONMENT) + r")\s*!(?!=)"
                        r"|\$\s*\w+\s*!(?!=)"
                        r"|\bextern\b"
                        r"|#\s*(?:!\s*)?\$"
                        r"|\bmod\s+(?:r#|\$\s*)?\w+\s*;"
                        r"|\bmacro_rules\b|\bmacro\b")  # (a unit defines no macro: one can put any call together from tokens)
RUST_USE = re.compile(r"\buse\b")
RUST_USE_NAMES = re.compile(r"(?:\buse|::|[{,])\s*(?:r#)?(?:" + "|".join(RUST_MACROS + RUST_ENVIRONMENT) + r")\b|\$")
RUST_ATTRIBUTE = re.compile(r"#\s*(?:!\s*)?\[")
RUST_ATTRIBUTE_WORDS = re.compile(r"\b(?:no_mangle|export_name|link_name|link_section|link|used|path)\b|\$")
# The same, read on a file's whole text (rust_hit's second reading), where comments and literals are words of prose: no
# fragment in a use statement or an attribute (one means something in code alone, which the first reading reads), and
# inside an attribute only the names that name or place a symbol for the linker, never common words (path, link, used)
# a string may hold.
# A fragment called as a macro is refused there too (a name, never a number: « $5! » in prose is none), and so are the
# names no prose holds, even with no « ! » after them (RUST_WORDS_TEXT): a macro's name given to a fragment as a word.
RUST_WORDS_TEXT = ("include_str", "include_bytes", "option_env", "global_asm", "naked_asm", "macro_rules")
RUST_FORMS_TEXT = re.compile(r"\b(?:" + "|".join(RUST_MACROS + RUST_ENVIRONMENT) + r")\s*!(?!=)|\bextern\b|\bmod\s+(?:r#)?\w+\s*;"
                             r"|\$\s*[A-Za-z_]\w*\s*!(?!=)|\b(?:" + "|".join(RUST_WORDS_TEXT) + r")\b")
RUST_USE_NAMES_TEXT = re.compile(r"(?:\buse|::|[{,])\s*(?:r#)?(?:" + "|".join(RUST_MACROS + RUST_ENVIRONMENT) + r")\b")
RUST_ATTRIBUTE_WORDS_TEXT = re.compile(r"\b(?:no_mangle|export_name|link_name|link_section)\b")

# Rust's Pattern_White_Space, which Python's \s does not wholly hold (U+200E, U+200F): each a plain space where the rule reads.
RUST_SPACES = {code: " " for code in (*range(0x09, 0x0E), 0x20, 0x85, 0x200E, 0x200F, 0x2028, 0x2029)}
RUST_TEXT_MOST = 1 << 20      # bytes of a unit's file the rule reads (the most unit_bytes allows): a longer file is refused
RUST_CHECK_SECONDS = 60       # the rule's time on the judge's host for one candidate's files; past it, the candidate is refused
UNIT_LANGUAGES = {"rust": (".rs",)}  # the image's units' language: a reference path shared with the skeleton holds no such file


class TipFault(JudgeError):
    """A failure to judge on the TIP's side: the project's own reference, or its skeleton with its blank unit in the
    unit's place (the control), failed to build or to run, in steps 2 and 3. Nothing of the candidate's has been
    built or run by then in the judgement: its files were only read. Still a 2 (the candidate is not judged), said as
    such in the reason (« on the tip's side ») and in the report (`"fault": "tip"`), as the relay kind says it: the
    base then stops judging and charges no candidate. It is taken as the tip's; it does not prove the tip's code
    wrong (a time bound reached on a slow machine is the machine's). Docker's own failure stays the machine's
    (MachineFailure), and a tree the judge cannot read is said as before: the steps that build or run alone say it."""


# ---------------------------------------------------------------- the manifest: data, every field checked

def whole(value, bounds, name):
    low, high = bounds
    if type(value) is not int or not low <= value <= high:
        raise JudgeError(f"the manifest's {name}: a whole number from {low} to {high}")
    return value


def paths(value, name, least=1):
    if not isinstance(value, list) or not least <= len(value) <= 64 or not all(isinstance(p, str) and PATH.fullmatch(p) for p in value):
        raise JudgeError(f"the manifest's {name}: a list of plain relative paths")
    if len(set(value)) != len(value):
        raise JudgeError(f"the manifest's {name}: a path is listed twice")
    return list(value)


def within(path, others):
    """True if path is one of others, or lies under one, or holds one."""
    return any(path == o or path.startswith(o + "/") or o.startswith(path + "/") for o in others)


def check_manifest(raw):
    """The manifest as the kind uses it. Anything else than the fields below, in the shapes below: a failure to judge."""
    if not isinstance(raw, dict) or set(raw) != {"image", "reference", "skeleton", "units", *NUMBERS}:
        raise JudgeError("the manifest: exactly the fields image, reference, skeleton, units, " + ", ".join(sorted(NUMBERS)))
    if not isinstance(raw["image"], str) or raw["image"] not in IMAGES:
        raise JudgeError("the manifest's image: the name of an image the registry holds (" + ", ".join(sorted(IMAGES)) + ")")
    manifest = {"image": raw["image"], "reference": paths(raw["reference"], "reference"), "skeleton": paths(raw["skeleton"], "skeleton")}
    for name, bounds in NUMBERS.items():
        manifest[name] = whole(raw[name], bounds, name)
    for needed, where in ((BUILD_REFERENCE, "reference"), (BUILD_UNIT, "skeleton")):
        if not any(needed == p or needed.startswith(p + "/") for p in manifest[where]):
            raise JudgeError(f"the manifest's {where} must hold {needed}")
    units = raw["units"]
    if not isinstance(units, dict) or not 1 <= len(units) <= 256 or not all(isinstance(n, str) and NAME.fullmatch(n) for n in units):
        raise JudgeError("the manifest's units: names of lower-case letters, digits and underscores")
    manifest["units"], taken = {}, []
    for name, unit in units.items():
        if not isinstance(unit, dict) or set(unit) != {"files", "blank", "refuses", *UNIT_NUMBERS}:
            raise JudgeError(f"the manifest's unit {name}: exactly the fields files, blank, refuses, " + ", ".join(sorted(UNIT_NUMBERS)))
        files = paths(unit["files"], f"unit {name}: files")
        if not isinstance(unit["blank"], list) or len(unit["blank"]) != len(files) or not all(isinstance(p, str) and PATH.fullmatch(p) for p in unit["blank"]):
            raise JudgeError(f"the manifest's unit {name}: blank: one plain relative path for each of its files")
        if type(unit["refuses"]) is not bool:
            raise JudgeError(f"the manifest's unit {name}: refuses is true or false")
        checked = {"files": files, "blank": list(unit["blank"]), "refuses": unit["refuses"]}
        for key, bounds in UNIT_NUMBERS.items():
            checked[key] = whole(unit[key], bounds, f"unit {name}: {key}")
        for path in files:
            # A unit's file is the candidate's: never a path the reference's side or the skeleton is read from, never
            # under bee/ (the project's own tooling), never another unit's.
            if within(path, manifest["reference"] + manifest["skeleton"] + taken) or path == "bee" or path.startswith("bee/"):
                raise JudgeError(f"the manifest's unit {name}: {path} is also the project's own, or another unit's")
        taken += files
        manifest["units"][name] = checked
    for name, unit in manifest["units"].items():  # a blank is the project's own file: never one a candidate writes
        if any(within(path, taken) or path == "bee" for path in unit["blank"]):
            raise JudgeError(f"the manifest's unit {name}: a blank file is a unit's own file")
    return manifest


class RustUnreadable(ValueError):
    """A unit's file the rule's reading cannot take apart: a literal or a comment it opens and never closes."""


def rust_code(text):
    """A Rust file's code as rustc's lexer reads it, token by token: its comments (line, block, nested) replaced by a space
    and each literal (string, byte string, raw string, raw byte string, character, byte) by an empty one ("" or ' '),
    its suffix kept after it; numbers, identifiers, raw identifiers (r#name), lifetimes and labels ('name) as they are;
    each of Rust's white-space characters a plain space (RUST_SPACES). A literal's prefix (r, b, br) counts only at a
    token's start, and a literal's suffix (an identifier right after it) is part of it, as for rustc: so no character
    is read as opening or closing a literal where rustc reads none. A literal or a comment that does not open or close as
    rustc reads it, a C string literal (c"…", cr"…", which no edition this image's rule reads keeps in one form), and code
    that holds a character outside ASCII (a port's code is ASCII) are RustUnreadable. A byte order mark that opens the
    file is no part of it, as for rustc."""
    out, n = [], len(text)
    i = 1 if text.startswith(chr(0xFEFF)) else 0

    def at(k):
        return text[k] if k < n else ""

    def identifier_end(k):
        while k < n and identifier_part(text[k]):
            k += 1
        return k

    def suffix_end(k):  # (rustc's eat_literal_suffix: an identifier right after a literal is its suffix)
        return identifier_end(k + 1) if k < n and identifier_start(text[k]) else k

    def double_quoted(k, what):  # (k just past the opening quote; the index past the closing one)
        while k < n:
            if text[k] == '"':
                return k + 1
            k += 2 if text[k] == "\\" and at(k + 1) in ("\\", '"') else 1
        raise RustUnreadable(f"a {what} that does not close")

    def raw_quoted(k, what):  # (k at the first « # » or « " » after the prefix)
        start = k
        while k < n and text[k] == "#":
            k += 1
        hashes = k - start
        if at(k) != '"' or hashes > 255:
            raise RustUnreadable(f"a raw {what} that does not open as rustc reads one")
        end = text.find('"' + "#" * hashes, k + 1)
        if end < 0:
            raise RustUnreadable(f"a raw {what} that does not close")
        return end + 1 + hashes

    def single_quoted(k, what):  # (rustc's single_quoted_string: k just past the opening apostrophe)
        if at(k + 1) == "'" and at(k) != "\\":
            return k + 2
        while k < n:
            c = text[k]
            if c == "'":
                return k + 1
            if c == "/" or (c == "\n" and at(k + 1) != "'"):
                break
            k += 2 if c == "\\" else 1
        raise RustUnreadable(f"a {what} that does not close")

    def digits_end(k, hexadecimal=False):
        allowed = "0123456789abcdefABCDEF_" if hexadecimal else "0123456789_"
        while k < n and text[k] in allowed:
            k += 1
        return k

    def exponent_end(k):
        if at(k) in ("-", "+"):
            k += 1
        return digits_end(k)

    def number_end(k):  # (rustc's number: k at its first digit)
        first, k = text[k], k + 1
        if first == "0" and at(k) in ("b", "o", "x"):
            start, hexadecimal = k + 1, at(k) == "x"
            k = digits_end(start, hexadecimal)
            if not any(c in ("0123456789abcdefABCDEF" if hexadecimal else "0123456789") for c in text[start:k]):
                return k
        elif first == "0" and at(k) not in ("0", "1", "2", "3", "4", "5", "6", "7", "8", "9", "_", ".", "e", "E"):
            return k
        else:
            k = digits_end(k)
        if at(k) == "." and at(k + 1) != "." and not identifier_start(at(k + 1)):
            k += 1
            if at(k) in ("0", "1", "2", "3", "4", "5", "6", "7", "8", "9"):
                k = digits_end(k)
                if at(k) in ("e", "E"):
                    k = exponent_end(k + 1)
        elif at(k) in ("e", "E"):
            k = exponent_end(k + 1)
        return k

    def literal(end, placeholder):  # (the literal up to `end`, then its suffix)
        j = suffix_end(end)
        out.append(placeholder + text[end:j])
        return j

    while i < n:
        c, first, second = text[i], at(i + 1), at(i + 2)
        if c == "/" and first == "/":
            j = text.find("\n", i)
            i = n if j < 0 else j
            out.append(" ")
        elif c == "/" and first == "*":
            depth, i = 1, i + 2
            while i < n and depth:
                if text.startswith("/*", i):
                    depth, i = depth + 1, i + 2
                elif text.startswith("*/", i):
                    depth, i = depth - 1, i + 2
                else:
                    i += 1
            if depth:
                raise RustUnreadable("a block comment that does not close")
            out.append(" ")
        elif ord(c) in RUST_SPACES:
            out.append(c)
            i += 1
        elif c == "r" and first == "#" and identifier_start(second):  # a raw identifier
            j = identifier_end(i + 3)
            out.append(text[i:j])
            i = j
        elif c == "r" and first in ("#", '"'):
            i = literal(raw_quoted(i + 1, "string"), '""')
        elif c == "b" and first == "'":
            i = literal(single_quoted(i + 2, "byte literal"), "' '")
        elif c == "b" and first == '"':
            i = literal(double_quoted(i + 2, "byte string"), '""')
        elif c == "b" and first == "r" and second in ("#", '"'):
            i = literal(raw_quoted(i + 2, "byte string"), '""')
        elif c == "c" and (first == '"' or (first == "r" and second in ("#", '"'))):
            raise RustUnreadable("a C string literal (c\"…\", cr\"…\"), which this image's rule does not read")
        elif identifier_start(c):  # an identifier or a keyword
            j = identifier_end(i + 1)
            out.append(text[i:j])
            i = j
        elif c in ("0", "1", "2", "3", "4", "5", "6", "7", "8", "9"):
            end = number_end(i)
            j = suffix_end(end)
            out.append(text[i:j])
            i = j
        elif c == "'":
            if second != "'" and first and (identifier_start(first) or first in ("0", "1", "2", "3", "4", "5", "6", "7", "8", "9")):
                j = identifier_end(i + 2)  # (rustc's lifetime_or_char: past its first character, what continues an identifier)
                if at(j) == "'":  # (a character literal of more than one character: rustc refuses it later)
                    out.append("' '")
                    i = j + 1
                else:  # a lifetime or a label
                    out.append(text[i:j])
                    i = j
            else:
                i = literal(single_quoted(i + 1, "character literal"), "' '")
        elif c == '"':
            i = literal(double_quoted(i + 1, "string"), '""')
        else:
            out.append(c)
            i += 1
    code = "".join(out)
    if not code.isascii():
        raise RustUnreadable("a character outside ASCII in its code (outside comments and literals)")
    return code.translate(RUST_SPACES)


def identifier_start(c):
    """True for a character that may start an identifier as rustc reads one: an ASCII letter, « _ », and any other
    character outside ASCII that is not one of Rust's white space (the code's ASCII rule refuses those)."""
    return (c.isascii() and (c.isalpha() or c == "_")) or (bool(c) and not c.isascii() and ord(c) not in RUST_SPACES)


def identifier_part(c):
    """True for a character that may continue an identifier as rustc reads one: an ASCII letter or digit, « _ », and any
    other character outside ASCII that is not one of Rust's white space (each of Unicode's XID_Continue, combining marks
    and connectors included, is one; any other makes rustc stop on the file anyway)."""
    return (c.isascii() and (c.isalnum() or c == "_")) or (bool(c) and not c.isascii() and ord(c) not in RUST_SPACES)


def rust_hit(code, whole_text=False):
    """The first of the rule's forms some text holds (RUST_FORMS; a use statement, read to its semicolon, that names a
    built-in macro of RUST_MACROS or holds a fragment; an attribute, its brackets matched in one pass, that holds a word of
    RUST_ATTRIBUTE_WORDS), said in a few words, or None. Every scan goes once through the text. On code (whole_text
    False: literals and comments gone), an attribute whose brackets do not close is a hit. On a file's whole text
    (whole_text True), the forms of RUST_FORMS_TEXT, RUST_USE_NAMES_TEXT and RUST_ATTRIBUTE_WORDS_TEXT, and an attribute
    whose brackets do not close (a bracket in a literal or a comment) is read to the text's end."""
    forms, names, words = (RUST_FORMS_TEXT, RUST_USE_NAMES_TEXT, RUST_ATTRIBUTE_WORDS_TEXT) if whole_text else \
        (RUST_FORMS, RUST_USE_NAMES, RUST_ATTRIBUTE_WORDS)
    found = forms.search(code)
    if found:
        return " ".join(found.group(0).split())[:60]
    position = 0
    while True:
        use = RUST_USE.search(code, position)
        if use is None:
            break
        end = code.find(";", use.end())
        end = len(code) if end < 0 else end
        name = names.search(code, use.start(), end)
        if name:
            return "use … " + " ".join(name.group(0).split())[:40]
        position = end + 1
    position, n = 0, len(code)
    while True:
        attribute = RUST_ATTRIBUTE.search(code, position)
        if attribute is None:
            return None
        depth, i = 1, attribute.end()
        while i < n and depth:
            if code[i] == "[":
                depth += 1
            elif code[i] == "]":
                depth -= 1
            i += 1
        if depth and not whole_text:
            return "an attribute that does not close"
        word = words.search(code, attribute.end(), i - 1 if not depth else n)
        if word:
            return f"#[… {word.group(0)} …]"
        position = i


def rust_refusal(text):
    """What a unit's file holds that the « rust » image's rule refuses (rust_hit), read on its code (rust_code) and then
    on its whole text (its white space made plain), the first found, or None: a mistake of the code's reading can only
    refuse more. A file whose code cannot be read (RustUnreadable) is refused, and so is one whose first line rustc would
    read as a shebang and skip: it starts with « #! » (after a byte order mark or none) and the next character is not
    « [ ». A unit needs no shebang; « #! [ » with a space between is refused too."""
    body = text[1:] if text.startswith(chr(0xFEFF)) else text
    if body.startswith("#!") and not body.startswith("#!["):
        return "a first line that starts with #! and is no inner attribute #![...]"
    try:
        code = rust_code(text)
    except RustUnreadable as error:
        return str(error)
    return rust_hit(code) or rust_hit(text.translate(RUST_SPACES), whole_text=True)


@contextlib.contextmanager
def candidate_clock(seconds, what):
    """A bound on a check the judge makes on its own host of a candidate's files: past `seconds`, the candidate is refused
    (the time went to what it gave). SIGALRM; on the way out, the handler it found is set again, and an alarm it found
    running is set again for what was left of it (at least a second: one due while the clock ran comes just after)."""
    def expired(_number, _frame):
        raise Refusal(f"{what} took more than {seconds} s on the judge's host")
    previous = signal.signal(signal.SIGALRM, expired)
    left, started = signal.alarm(seconds), time.monotonic()
    try:
        yield
    finally:
        try:
            signal.alarm(0)  # (cancelled first: should it fire as the body ends, what follows is given back all the same)
        finally:
            signal.signal(signal.SIGALRM, previous)
            if left:
                signal.alarm(max(1, math.ceil(left - (time.monotonic() - started))))


def units_own_rust(folder, files):
    """Refusal where one of a unit's files, as the candidate gives it (copied to `folder`), names what a port to Rust may not
    use (rust_refusal): the « rust » image's rule, whatever the project's own build refuses."""
    for relative in files:
        if not relative.endswith(".rs"):
            continue
        with open(os.path.join(folder, relative), "rb") as f:
            data = f.read(RUST_TEXT_MOST + 1)
        if len(data) > RUST_TEXT_MOST:
            raise Refusal(f"the unit's file {relative} is longer than the {RUST_TEXT_MOST} bytes this image's rule reads")
        said = rust_refusal(data.decode("utf-8", "replace"))
        if said is not None:
            raise Refusal(f"the unit's file {relative} names what a port to Rust may not use in this image ({clean(said, 40)}): "
                          "no assembly, no file read at compile time, no symbol named or placed for the linker, no foreign code "
                          "or module from another file (docs/reference-judge.md)")


def shared_sources(root, manifest):
    """The files in the units' own language (UNIT_LANGUAGES) that are both under a skeleton path (given to every
    candidate's build) and under a reference path, sorted: the reference's side given to a candidate's build in the
    language it writes, given whole to its build. No link is followed."""
    endings, found = UNIT_LANGUAGES.get(manifest["image"]), set()
    if not endings:
        return []
    for path in manifest["skeleton"]:
        top = os.path.join(root, path)
        if os.path.islink(top):
            continue
        if os.path.isfile(top):
            names = [path]
        else:
            names = []
            for folder, folders, files in os.walk(top):
                folders[:] = [n for n in folders if not os.path.islink(os.path.join(folder, n))]
                names += [os.path.relpath(os.path.join(folder, n), root).replace(os.sep, "/") for n in files]
        found |= {name for name in names if name.endswith(endings)
                  and any(name == p or name.startswith(p + "/") for p in manifest["reference"])}
    return sorted(found)


def shared_with_skeleton(manifest):
    """The manifest's reference paths that are also skeleton paths, lie under one or hold one, sorted: what of the
    reference's side every candidate's build also gets (container mounts of the skeleton). A project may share files
    on purpose (drivers, headers, build scripts, the original sources a port links against); the judge and the doctor
    say which, so that the project's architect sees each one."""
    return sorted(p for p in manifest["reference"] if within(p, manifest["skeleton"]))


def budget(manifest):
    """The worst case of a candidate's whole judgement, in seconds: every container at its time bound. The question
    about the tip itself needs less, and is asked the same: a project whose time does not fit a candidate's
    judgement is told so by the tip's own answer, not by its candidates' failures."""
    reference = 3 * (manifest["reference_seconds"] + OVERHEAD)  # its build, the generator, its run
    control = 2 * (CONTROL * manifest["build_seconds"] + OVERHEAD) + manifest["run_seconds"] + OVERHEAD
    return (reference + control + manifest["variants"] * (manifest["build_seconds"] + OVERHEAD)
            + manifest["variants"] * manifest["runs"] * (manifest["run_seconds"] + OVERHEAD))


# ---------------------------------------------------------------- trees on the host: read as bytes, nothing followed

def descend(root, parts):
    """A descriptor on root/parts…, each part a real folder (a link is not followed: OSError)."""
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
    try:
        for part in parts:
            deeper = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            os.close(fd)
            fd = deeper
    except BaseException:
        os.close(fd)
        raise
    return fd


def regular_files(root, relative, found):
    """The regular files at root/relative, a file or a folder: [(relative path, executable)] added to found. A link,
    a special file, a missing path, too many entries: OSError or ValueError."""
    parts = relative.split("/")
    fd = descend(root, parts[:-1])
    try:
        mode = os.stat(parts[-1], dir_fd=fd, follow_symlinks=False).st_mode
    finally:
        os.close(fd)
    if stat.S_ISREG(mode):
        found.append((relative, bool(mode & 0o111)))
    elif stat.S_ISDIR(mode):
        fd = descend(root, parts)
        try:
            names = sorted(os.listdir(fd))
        finally:
            os.close(fd)
        for name in names:
            if len(found) > ENTRIES or relative.count("/") > 32:
                raise ValueError("too many entries")
            regular_files(root, f"{relative}/{name}", found)
    else:
        raise ValueError(f"{relative} is neither a file nor a folder")


def copy_paths(root, listed, target, blame, limit=SOURCE_BYTES, file_limit=None, files_only=False):
    """The files at root/<each listed path> written under target with the same relative paths, readable by the
    container's user. Nothing is followed and nothing special is copied; blame says whose fault a bad path is.
    files_only: each listed path is a file itself (a unit's files), never a folder."""
    found = []
    try:
        for relative in listed:
            regular_files(root, relative, found)
    except (OSError, ValueError) as error:
        raise blame(f"a path that is not a plain file or folder ({clean(str(error), 200)})") from None
    if files_only and sorted(relative for relative, _ in found) != sorted(listed):
        raise blame("a unit's file that is not a plain file")
    total = 0
    for relative, executable in found:
        try:
            data = read_output(root, relative, min(limit - total, file_limit or limit) if limit > total else 0)
        except Refusal as error:
            raise blame(f"{relative}: {clean(str(error), 200)}") from None
        if data is None:
            raise blame(f"{relative}: missing")
        total += len(data)
        path = os.path.join(target, relative)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "xb") as f:
            f.write(data)
        os.chmod(path, 0o755 if executable else 0o644)
    for folder, _, _ in os.walk(target):
        os.chmod(folder, 0o755)
    return [relative for relative, _ in found]


def snapshot(root):
    """{relative path: what it is} of a whole tree, no link followed: a file's size and mode, a link's target."""
    seen = {}
    for folder, folders, files in os.walk(root):
        for name in folders + files:
            path = os.path.join(folder, name)
            relative = os.path.relpath(path, root).replace(os.sep, "/")
            status = os.lstat(path)
            if stat.S_ISLNK(status.st_mode):
                seen[relative] = ("link", os.readlink(path))
            elif stat.S_ISDIR(status.st_mode):
                seen[relative] = ("folder",)
            elif stat.S_ISREG(status.st_mode):
                seen[relative] = ("file", status.st_size, status.st_mode & 0o111 != 0)
            else:
                seen[relative] = ("other",)
            if len(seen) > 400000:
                raise JudgeError("the project's tree holds too many entries for this judge")
    return seen


def same_bytes(one, other):
    with open(one, "rb") as a, open(other, "rb") as b:
        while True:
            block = a.read(1 << 20)
            if block != b.read(1 << 20):
                return False
            if not block:
                return True


def tip_is_ready(tip, files):
    """What the tip must hold for a unit to be written at all, asked of the tip whatever is judged (so that a tip
    that is not ready is the project's failure to judge, never a candidate's refusal): no repository of its own
    (a candidate's tree is plain files and could never equal it), the folder of each of the unit's files, and
    nothing at a file's path that a candidate could not replace by a file (a folder)."""
    if os.path.lexists(os.path.join(tip, ".git")):
        raise JudgeError("the tip's tree is a repository (the project's file names a history): a project of this kind names none")
    for relative in files:
        parts = relative.split("/")
        try:
            os.close(descend(tip, parts[:-1]))
        except OSError:
            raise JudgeError(f"the tip does not hold the folder of {relative}: the project keeps a file there, written or not") from None
        try:
            mode = os.lstat(os.path.join(tip, relative)).st_mode
        except FileNotFoundError:
            continue
        if stat.S_ISDIR(mode):
            raise JudgeError(f"the tip holds a folder at {relative}, where a unit's file goes")


def only_the_unit_differs(tip, candidate, files):
    """Refusal unless the candidate's tree is the tip's everywhere but at the unit's files. The base integrates the
    whole tree a candidate gives: what this judge does not build must be what the project already holds. A candidate's
    tree with more entries than the judge reads is its own (a refusal, as in the relay kind); the tip's, the project's."""
    ours = snapshot(tip)
    try:
        theirs = snapshot(candidate)
    except JudgeError:  # (snapshot's bound on entries: Refusal is no JudgeError, and an unreadable tree is said as before)
        raise Refusal("the candidate's tree holds too many entries to be read") from None
    for relative in files:  # the unit's files are the candidate's to hold, whether the tip has them or not
        ours.pop(relative, None), theirs.pop(relative, None)
    if ours != theirs:
        raise Refusal("the candidate changes something else than its unit's files")
    for relative, what in ours.items():
        if what[0] == "file" and not same_bytes(os.path.join(tip, relative), os.path.join(candidate, relative)):
            raise Refusal("the candidate changes something else than its unit's files")


# ---------------------------------------------------------------- containers: what each outcome means is said here

@contextlib.contextmanager
def bounded_folder(path, megabytes):
    """A folder a container may write in, of bounded size: a memory file system of its own, gone when the step ends. A
    failure to give it back is an error after a step that went well; after a step that stopped (a refusal, an error, the
    judge's stop), it is said in the log, and the step's own outcome stands (as container.bounded does)."""
    os.mkdir(path)
    try:
        container.mount_point("mount", "-t", "tmpfs", "-o", f"size={megabytes}m,nr_inodes=16384,mode=0777,nosuid,nodev", "tmpfs", path)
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


def launch(docker, command, mounts, pids, seconds, blame, what, entry=None):
    """One container, to its end. A time bound reached, or an exit status that is not 0, is `blame`'s (Refusal: the
    candidate's doing; JudgeError: the project's or the machine's). Docker's own failure is always the machine's."""
    # The judge stops a container at its time bound (container.Docker.launch), counted from « docker run »: Docker's own
    # start-up is allowed OVERHEAD seconds on top of it (budget counts them), so that a step near its bound on a busy
    # machine is not stopped for the time Docker took. Should the judge itself be killed, the container still ends: the
    # command runs under « timeout », inside, a little later.
    command = ["timeout", "-s", "KILL", str(seconds + GRACE)] + command
    try:
        ran = docker.launch(command, mounts, pids=pids, entry=entry, timeout_seconds=seconds + OVERHEAD)
    except MachineFailure:
        raise
    except Refusal:  # container.Docker.launch's word for a container that ran and was stopped at its time
        raise blame(f"{what}: stopped at its time bound ({seconds} s)") from None
    if ran.returncode != 0:
        raise blame(f"{what}: exit status {ran.returncode}. " + plain(ran.stderr, 600))
    return ran


def left(root, name, maximum, blame, what):
    """A file a container left in root, read without following anything, or None when there is none."""
    try:
        return read_output(root, name, maximum)
    except Refusal as error:
        raise blame(f"{what}: {clean(str(error), 200)}") from None


def keep_file(folder, name, data, executable=False):
    os.makedirs(folder, exist_ok=True)
    os.chmod(folder, 0o755)
    with open(os.path.join(folder, name), "xb") as f:
        f.write(data)
    os.chmod(os.path.join(folder, name), 0o755 if executable else 0o644)
    return folder


def megabytes(size):
    return size // (1 << 20) + 2


class Judgement:
    """The containers of one judgement: the image, the manifest's bounds, the work folder."""

    def __init__(self, image, manifest, work):
        self.docker, self.manifest, self.work, self.count = container.Docker(image, memory=f"{manifest['memory_mb']}m"), manifest, work, 0

    def folder(self, name):
        self.count += 1
        return os.path.join(self.work, f"{self.count:03d}-{name}")

    def build_reference(self, sources, blame=JudgeError):
        """The reference's driver and the generator, as the tip's own script leaves them: a folder to mount."""
        kept = self.folder("reference")
        with bounded_folder(self.folder("out"), self.manifest["output_mb"]) as out:
            launch(self.docker, ["sh", "/src/" + BUILD_REFERENCE], [(sources, "/src", True), (out, "/out", False)],
                   self.manifest["build_processes"], self.manifest["reference_seconds"], blame, "the reference's build")
            for name in ("reference", "generate"):
                data = left(out, name, self.manifest["output_mb"] << 20, blame, f"the reference's build: /out/{name}")
                if data is None:
                    raise blame(f"the reference's build left no /out/{name}")
                keep_file(kept, name, data, executable=True)
        return kept

    def build_unit(self, sources, unit, blame, factor=1):
        """One binary of a unit, built with a nonce of its own: (a folder that holds it, its fingerprint)."""
        nonce, what = secrets.token_hex(32), f"the build of unit {unit}"
        with bounded_folder(self.folder("out"), self.manifest["output_mb"]) as out:
            launch(self.docker, ["sh", "/src/" + BUILD_UNIT, unit], [(sources, "/src", True), (out, "/out", False)],
                   self.manifest["build_processes"], factor * self.manifest["build_seconds"], blame, what, entry=(nonce + "\n").encode())
            binary = left(out, "driver", self.manifest["output_mb"] << 20, blame, what + ": /out/driver")
        if not binary:
            raise blame(what + " left no /out/driver")
        return keep_file(self.folder("unit"), "driver", binary, executable=True), hashlib.sha256(binary).hexdigest()

    def generate(self, reference, unit, count, seed):
        with bounded_folder(self.folder("cases"), megabytes(STREAM_BYTES)) as out:
            launch(self.docker, ["/ref/generate", unit, str(count)], [(reference, "/ref", True), (out, "/cases", False)],
                   self.manifest["build_processes"], self.manifest["reference_seconds"], JudgeError, "the generator", entry=(seed.hex() + "\n").encode())
            data = left(out, "cases", STREAM_BYTES, JudgeError, "the generator: /cases/cases")
        if data is None:
            raise JudgeError("the generator left no /cases/cases")
        return data

    def answers(self, command, binary, where, cases, most, seconds, blame, what, processes=2):
        """The file of answers a driver writes for a file of cases, or None; `most` bytes of it are read at most.
        A unit's driver has room for itself and no other process (two: the container's own clock is one). The
        reference's driver is the project's own program: it is given the room of a build (a sanitizer's own
        helper process, for one, needs it)."""
        given = keep_file(self.folder("given"), "cases", cases)
        with bounded_folder(self.folder("answers"), megabytes(most)) as out:
            launch(self.docker, command, [(binary, where, True), (given, "/cases", True), (out, "/answers", False)], processes, seconds, blame, what)
            return left(out, "answers", most, blame, what + ": /answers/answers")


# ---------------------------------------------------------------- the framing: the host builds what it expects

def parse_cases(data, unit):
    """The cases the generator wrote: exactly the manifest's count, each within its bound, nothing more."""
    cases, at = [], 0
    for _ in range(unit["cases"]):
        if at + 4 > len(data):
            raise JudgeError("the generator wrote fewer cases than the manifest's count")
        (size,) = struct.unpack_from("<I", data, at)
        at += 4
        if size > unit["case_bytes"] or at + size > len(data):
            raise JudgeError("the generator wrote a case longer than the manifest's bound, or cut short")
        cases.append(data[at:at + size])
        at += size
    if at != len(data):
        raise JudgeError("the generator wrote more than the manifest's count of cases")
    if len(set(cases)) < (len(cases) + 3) // 4:
        raise JudgeError("the generator wrote the same cases over and over")
    return cases


def parse_answers(data, unit):
    """The reference's answers, one per case in order: [(status, bytes)]. Checked on the reference only: a
    candidate's file is never parsed, it is compared whole."""
    answers, at = [], 0
    for index in range(unit["cases"]):
        if at + 9 > len(data):
            raise JudgeError("the reference answered fewer cases than it was given")
        position, status, size = struct.unpack_from("<IBI", data, at)
        at += 9
        if position != index or status not in (0, 1) or size > unit["answer_bytes"] or (status == 1 and size) or at + size > len(data):
            raise JudgeError("the reference wrote an answer that is not well framed")
        answers.append((status, data[at:at + size]))
        at += size
    if at != len(data):
        raise JudgeError("the reference wrote more than one answer per case")
    refused = sum(status for status, _ in answers)
    if unit["refuses"] and (refused == 0 or refused == len(answers)):
        raise JudgeError("the manifest says the unit refuses some inputs: the cases drawn must hold a refusal and an answer")
    if not unit["refuses"] and refused:
        raise JudgeError("the manifest says the unit refuses nothing, and the reference refused a case")
    if len(answers) > 1 and len(set(answers)) < 2:
        raise JudgeError("every case drawn has the same answer: a unit that always says it would pass")
    return answers


def frame_cases(cases):
    return b"".join(struct.pack("<I", len(case)) + case for case in cases)


def frame_answers(answers):
    return b"".join(struct.pack("<IBI", index, status, len(data)) + data for index, (status, data) in enumerate(answers))


def draw_seed():
    """The seed of one judgement: from the system's own randomness, when the judge asks, never before."""
    return secrets.token_bytes(32)


def order_of(seed, build, run, count):
    """The order one run is given its cases in: drawn from the judgement's seed, another for each build and run."""
    order = list(range(count))
    random.Random(hashlib.sha256(seed + f"/order/{build}/{run}".encode()).digest()).shuffle(order)
    return order


# ---------------------------------------------------------------- one judgement

def image_of(manifest):
    label = container.build_image(IMAGES[manifest["image"]], os.environ.get("BEE_JUDGE_NETWORK"))
    return container.image_id(label)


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


def judge(args, work):
    """One judgement, step by step (docs/reference-judge.md). Returns the report's figures; Refusal: code 1; JudgeError: code 2."""
    container.new_judgement()  # (its host name, the same in every container of it)
    STATE["step"] = 1
    manifest = read_manifest(args.tip)
    SHARED[:] = shared_with_skeleton(manifest)
    if not NAME.fullmatch(args.unit or "") or args.unit not in manifest["units"]:
        raise JudgeError("the task names no unit of the project's manifest")
    unit = manifest["units"][args.unit]
    if sorted(args.task_file or []) != sorted(unit["files"]):
        raise JudgeError("the task's files are not exactly its unit's files")
    needed = budget(manifest)
    if needed > args.budget:
        raise JudgeError(f"the manifest's bounds add up to {needed} s, above the {args.budget} s a judgement of this project is given")
    tip_is_ready(args.tip, unit["files"])
    shared = shared_sources(args.tip, manifest)
    if shared:
        raise JudgeError(f"the manifest shares with the skeleton reference files in the units' own language ({', '.join(shared[:3])}"
                         f"{', ...' if len(shared) > 3 else ''}): a candidate's build would get them whole; keep them on the reference's side alone")
    judgement = Judgement(image_of(manifest), manifest, work)
    if not args.tip_itself:  # what can be told of a candidate without running anything is told first
        only_the_unit_differs(args.tip, args.candidate, unit["files"])
        candidate_sources = judgement.folder("candidate-sources")
        copy_paths(args.candidate, unit["files"], candidate_sources, Refusal, file_limit=manifest["unit_bytes"], files_only=True)
        if manifest["image"] == "rust":
            with candidate_clock(RUST_CHECK_SECONDS, "reading the unit's files for the rust image's rule"):
                units_own_rust(candidate_sources, unit["files"])

    # Steps 2 and 3 build and run the project's own programs alone, before anything of the candidate's is built or
    # run: what fails there in a build or a run is on the tip's side (TipFault), and the base may take it for that (it
    # stops judging, and charges no candidate). Never after: from step 4 on, the candidate's build has run.
    STATE["step"] = 2
    sources = judgement.folder("reference-sources")
    copy_paths(args.tip, manifest["reference"], sources, JudgeError)
    reference = judgement.build_reference(sources, TipFault)

    # The control: the skeleton with the project's BLANK unit in the unit's place builds, twice, into two different
    # binaries, and its driver starts. Never the unit the tip holds: that one was a candidate's, and nothing a
    # candidate wrote is built or run in another's judgement, or in the question about the tip itself. (The tip judged
    # AS A CANDIDATE for a task, which the base asks for its cutter, is a candidate's judgement: there the unit the tip
    # holds is built and run as a candidate's, for its own unit and in steps 4 and 7 alone, never in the control.)
    STATE["step"] = 3
    control_sources = judgement.folder("control-sources")
    copy_paths(args.tip, manifest["skeleton"], control_sources, JudgeError)
    for path, blank in zip(unit["files"], unit["blank"]):
        try:
            data = read_output(args.tip, blank, manifest["unit_bytes"])
        except (Refusal, OSError) as error:
            raise JudgeError(f"the project's blank unit {blank}: {clean(str(error), 200)}") from None
        if data is None:
            raise JudgeError(f"the project's tip holds no blank unit {blank}")
        keep_file(os.path.dirname(os.path.join(control_sources, path)), os.path.basename(path), data)
    (control, first), (_, second) = (judgement.build_unit(control_sources, args.unit, TipFault, CONTROL) for _ in range(2))
    if first == second:
        raise TipFault("the project's build gives the same binary for two nonces: it must make the binary follow the nonce")
    nothing = judgement.answers(["/unit/driver"], control, "/unit", b"", 1, manifest["run_seconds"], TipFault, "the project's driver, given no case")
    if nothing:
        raise TipFault("the project's driver, given no case, wrote something")

    binaries = []
    if not args.tip_itself:
        STATE["step"] = 4  # the skeleton is the tip's, whatever the candidate's tree holds; the unit's files are the candidate's
        copy_paths(args.tip, manifest["skeleton"], candidate_sources, JudgeError)
        binaries = [judgement.build_unit(candidate_sources, args.unit, Refusal)[0] for _ in range(manifest["variants"])]

    STATE["step"] = 5  # only now: no build of the candidate's has seen the seed, the cases or their order
    seed = bytes.fromhex(args.seed) if args.seed else draw_seed()
    STATE["seed"], STATE["seed_origin"] = seed.hex(), "given" if args.seed else "drawn"
    drawn = judgement.generate(reference, args.unit, unit["cases"], seed)
    STATE["cases_bytes"] = len(drawn)
    cases = parse_cases(drawn, unit)
    written = judgement.answers(["/ref/reference", args.unit], reference, "/ref", frame_cases(cases), STREAM_BYTES,
                                manifest["reference_seconds"], JudgeError, "the reference's run", processes=manifest["build_processes"])
    if written is None:
        raise JudgeError("the reference's run left no /answers/answers")
    STATE["answers_bytes"] = len(written)
    expected = parse_answers(written, unit)

    STATE["step"] = 6
    if args.tip_itself:
        return {"cases_compared": 0, "builds": 0, "runs": 0}

    STATE["step"], runs = 7, 0
    for build, binary in enumerate(binaries):
        for run in range(manifest["runs"]):
            order = order_of(seed, build, run, len(cases))
            wanted = frame_answers([expected[index] for index in order])
            what = f"build {build + 1}, run {run + 1} of unit {args.unit}"
            given = judgement.answers(["/unit/driver"], binary, "/unit", frame_cases([cases[index] for index in order]), len(wanted) + 1,
                                      manifest["run_seconds"], Refusal, what)
            STATE["step"] = 8
            if given != wanted:
                raise Refusal(f"{what}: its answers are not the reference's")
            STATE["step"], runs = 7, runs + 1
    STATE["step"] = 8
    return {"cases_compared": len(cases) * runs, "builds": len(binaries), "runs": runs}  # what was done, not what was asked


def write_report(path, report):
    """The report, whole or not at all."""
    if not path:
        return
    folder = os.path.dirname(os.path.abspath(path))
    os.makedirs(folder, exist_ok=True)
    fd, temporary = tempfile.mkstemp(dir=folder, prefix=".reference-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(json.dumps(report, indent=1, sort_keys=True) + "\n")
        os.replace(temporary, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(temporary)
        raise


def stopped(number, frame):
    """SIGTERM's handler (the hive's judge_process, at the judgement's time, or a cancelled run): the judgement unwinds as
    an exit (SystemExit, which no « except Exception » holds), so that each bounded folder's memory file system is unmounted
    and removed (bounded_folder), the container that runs removed (container.Docker.launch) and the work folder removed
    (main) on the way out; a second SIGTERM no longer cuts that short. The judge then ends with code 2."""
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
    raise SystemExit(2)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Bee's judge of the second kind: answers as a reference does.")
    parser.add_argument("--tip", required=True, help="the project's tip, written out (the base's tree)")
    parser.add_argument("--candidate", help="the candidate's tree, written out")
    parser.add_argument("--unit", help="the unit the task writes")
    parser.add_argument("--task-file", action="append", help="a file the task lists (repeat)")
    parser.add_argument("--budget", type=int, default=3600, help="seconds a whole judgement of this project is given")
    parser.add_argument("--tip-itself", action="store_true", help="the commit judged is the tip's: does the machine work?")
    parser.add_argument("--seed", help="64 hexadecimal digits instead of a seed drawn here: a reproduction, never a judgement")
    parser.add_argument("--workdir", help="where this judgement's folders are made")
    parser.add_argument("--json", help="where the report is written")
    parser.add_argument("--keep", action="store_true", help="keep the work folder")
    parser.add_argument("--image-only", action="store_true", help="prepare the image the tip's manifest names, and stop")
    args = parser.parse_args(argv)
    if args.image_only:
        log("image ready: " + image_of(read_manifest(args.tip)))
        return 0
    if args.seed is not None and not SEED.fullmatch(args.seed):
        raise JudgeError("--seed: 64 hexadecimal digits")
    if not args.tip_itself and not args.candidate:
        raise JudgeError("--candidate is needed, unless --tip-itself")
    if args.workdir:
        os.makedirs(args.workdir, exist_ok=True)
    work = tempfile.mkdtemp(prefix="reference-", dir=args.workdir)
    os.chmod(work, 0o755)
    signal.signal(signal.SIGTERM, stopped)  # (told to stop: what it mounted unmounted, its containers and folder removed)
    SHARED.clear()
    try:
        figures = judge(args, work)
    finally:
        if args.keep:
            log(f"work folder kept: {work}")
        else:
            shutil.rmtree(work, ignore_errors=True)
    write_report(args.json, {"kind": "reference", "code": 0, "unit": args.unit, **STATE, **figures})
    log(f"correct: {figures}")
    say_after()
    return 0


def say_after():
    """Said after the outcome whatever it is (a stop's reason stays the first line), so that the project's architect sees it at
    every judgement: what the draw weighed beside its bound, and the manifest's reference paths a candidate's build also gets."""
    if "answers_bytes" in STATE:
        log(f"note: the cases drawn weigh {STATE['cases_bytes']} bytes, the reference's answers {STATE['answers_bytes']}, of {STREAM_BYTES} at most each")
    if SHARED:
        log("note: the manifest's reference paths also in a candidate's build (the skeleton), visible to it, each to be meant: "
            + ", ".join(SHARED))


def stop(code, message, json_path, fault=None):
    """The judge stops (1 refused, 2 failure to judge): the reason on the error output, and in the report."""
    message = plain(message, 4000)  # (one line, no mention, no link: whatever the reason quotes)
    print(message, file=sys.stderr)
    say_after()
    try:
        write_report(json_path, {"kind": "reference", "code": code, "reason": message, **({"fault": fault} if fault else {}), **STATE})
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
    except SystemExit as ended:  # (told to stop: SIGTERM, code 2; main said it already after a judgement it completed)
        if ended.code not in (0, None):
            say_after()
        raise
