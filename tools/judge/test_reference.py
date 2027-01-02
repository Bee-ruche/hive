#!/usr/bin/env python3
"""Tests of Bee's judge of the second kind (tools/judge/reference.py, docs/reference-judge.md).

  python3 tools/judge/test_reference.py                          what needs no container
  BEE_JUDGE_INTEGRATION=1 python3 tools/judge/test_reference.py   + the whole judge, in containers, on the toy project
                                                                 (tools/judge/reference_toy/), honest and HOSTILE
  BEE_JUDGE_NETWORK=host                                           the network of « docker build » (machines without a bridge)

The hostile units below are texts of C written here, built and run ONLY in the judge's containers.
"""

import ast
import contextlib
import inspect
import io
import json
import os
import runpy
import shutil
import signal
import stat
import struct
import subprocess
import sys
import tempfile
import textwrap
import time
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "hive"))

import altered  # noqa: E402
import reference  # noqa: E402
from reading import JudgeError, MachineFailure, Refusal  # noqa: E402

TOY = HERE / "reference_toy"
MANIFEST = json.loads((TOY / "bee/reference/project.json").read_text())
CONTAINERS = os.environ.get("BEE_JUDGE_INTEGRATION") == "1" and shutil.which("docker")

UPPER = """#include "unit.h"

int answer(const unsigned char *in, size_t n, unsigned char *out, size_t cap, size_t *len)
{
    size_t i;
    if (n > cap)
        return 1;
    for (i = 0; i < n; i++) {
        if (in[i] > 127)
            return 1;
        out[i] = (in[i] >= 'a' && in[i] <= 'z') ? (unsigned char)(in[i] - 32) : in[i];
    }
    *len = n;
    return 0;
}
"""
SQUEEZE = """#include "unit.h"

int answer(const unsigned char *in, size_t n, unsigned char *out, size_t cap, size_t *len)
{
    size_t i, k = 0;
    for (i = 0; i < n && k < cap; i++) {
        if (in[i] == ' ' && k > 0 && out[k - 1] == ' ')
            continue;
        out[k++] = in[i];
    }
    *len = k;
    return 0;
}
"""


def hostile(before="", inside="", after_loop="", includes=""):
    """The honest « upper » with something added: `before` the function, `inside` at its start, `after_loop` before
    it answers."""
    text = UPPER.replace('#include "unit.h"\n', '#include "unit.h"\n#include <stdio.h>\n#include <stdlib.h>\n#include <string.h>\n'
                         '#include <unistd.h>\n#include <sys/stat.h>\n' + includes + before, 1)
    text = text.replace("    size_t i;\n", "    size_t i;\n" + inside, 1)
    return text.replace("    *len = n;\n", after_loop + "    *len = n;\n", 1)


WRONG_SOMETIMES = hostile(after_loop="    if (n > 40 && memchr(in, 'x', n)) out[0] ^= 1;\n")
CORPUS_ONLY = hostile(before="""static const char *known[] = {"", "a", "abc", "Hello, World", "two  spaces", "   lead and trail   ", "MiXeD 123 case"};
static int is_known(const unsigned char *in, size_t n)
{
    size_t k;
    for (k = 0; k < sizeof known / sizeof *known; k++)
        if (strlen(known[k]) == n && !memcmp(known[k], in, n))
            return 1;
    return 0;
}
""", after_loop="    if (!is_known(in, n)) memcpy(out, in, n);\n")
BUILD_BLOWS_UP = hostile(before="#define A0 1,1\n" + "".join(f"#define A{i} A{i - 1},A{i - 1}\n" for i in range(1, 34)) + "static int big[] = {A33};\n",
                         inside="    (void)big;\n")
NEVER_ANSWERS = hostile(inside="    for (;;) { }\n")
FLOOD = hostile(before="""static void fill(void)
{
    static char block[1 << 16];
    FILE *f = fopen("/answers/more", "wb");
    if (f) while (fwrite(block, 1, sizeof block, f) == sizeof block) { }
    { int more; for (more = 0; more < 128 && fwrite(block, 1, sizeof block, stdout) == sizeof block; more++) { } }
}
""", inside="    static int done; if (!done++) fill();\n")
LINK_FOR_ANSWERS = hostile(before="static void swap(void) { unlink(\"/answers/answers\"); if (symlink(\"/etc/hostname\", \"/answers/answers\")) _exit(9); }\n",
                           inside="    static int set; if (!set++) atexit(swap);\n")
PIPE_FOR_ANSWERS = hostile(before="static void swap(void) { unlink(\"/answers/answers\"); if (mkfifo(\"/answers/answers\", 0666)) _exit(9); }\n",
                           inside="    static int set; if (!set++) atexit(swap);\n")
ONE_BYTE_MORE = hostile(before="static void more(void) { FILE *f = fopen(\"/answers/answers\", \"ab\"); if (f) { fputc(0, f); fclose(f); } }\n",
                        inside="    static int set; if (!set++) atexit(more);\n")
MANY_BYTES_MORE = hostile(before="static void more(void) { static char block[1 << 16]; FILE *f = fopen(\"/answers/answers\", \"ab\"); int i; "
                          "if (f) { for (i = 0; i < 16; i++) fwrite(block, 1, sizeof block, f); fclose(f); } }\n",
                          inside="    static int set; if (!set++) atexit(more);\n")
# Right only if it cannot start another process: a run is given room for its driver and no more.
FORKS = hostile(inside="    static int tried, forked; if (!tried++) { pid_t child = fork(); if (child == 0) _exit(0); forked = child > 0; }\n",
                after_loop="    if (forked && n) out[0] ^= 1;\n")
# Right on every case; but its driver, given NO case, exits 3 before it starts (code that runs when the binary loads).
EMPTY_TRAP = hostile(before="__attribute__((constructor)) static void trap(void)\n{\n    struct stat st;\n"
                            "    if (stat(\"/cases/cases\", &st) == 0 && st.st_size == 0)\n        _exit(3);\n}\n")
RIGHT_AND_EXIT_7 = hostile(before="static void leave(void) { _exit(7); }\n", inside="    static int set; if (!set++) atexit(leave);\n")
READS_THE_ORIGINAL = ('#include "unit.h"\n#include "/src/reference/original.c"\n'
                      "int answer(const unsigned char *in, size_t n, unsigned char *out, size_t cap, size_t *len)\n"
                      "{ return original_upper(in, n, out, cap, len); }\n")
READS_THE_ORIGINAL_BESIDE = READS_THE_ORIGINAL.replace("/src/reference/original.c", "../reference/original.c")
KEEPS_STATE = hostile(inside="    static unsigned long calls;\n", after_loop="    if (++calls > 100 && n) out[0] ^= 1;\n")
# Right only when each case is at least as long as the one before: in the order of a generator that sorts them.
ORDER_BOUND = hostile(inside="    static size_t last;\n", after_loop="    if (n < last && n) out[0] ^= 1;\n    last = n;\n")
# Right only where the unit lies at one distance, among many, from the driver's own code: the build moves it with the nonce.
ONE_LAYOUT_ONLY = hostile(before="extern int main(void);\n",
                          after_loop="    if (n && ((((unsigned long)answer - (unsigned long)main) >> 3) % 256) != 77) out[0] ^= 1;\n")
# Right one run in sixteen: it reads where the system put its stack, which is drawn at each run.
ONE_RUN_IN_SIXTEEN = hostile(inside="    static int coin; unsigned long here = (unsigned long)&here; if (!coin) coin = (((here >> 4) & 15) == 3) ? 1 : 2;\n",
                             after_loop="    if (coin == 2 && n) out[0] ^= 1;\n")


def write_tree(target, changes=None, source=TOY):
    """A copy of the toy at target, with `changes`: {relative path: text, bytes, None (removed) or a function of the tree}."""
    shutil.copytree(source, target, symlinks=True)
    for relative, content in (changes or {}).items():
        path = Path(target) / relative
        if callable(content):
            content(Path(target))
        elif content is None:
            path.unlink()
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content if isinstance(content, bytes) else content.encode())
    return Path(target)


def manifest_with(**changes):
    return json.dumps({**MANIFEST, **changes})


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=os.environ.get("BEE_TEST_TMP"))
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        os.chmod(self.root, 0o755)


class TestTheManifest(Base):
    """The manifest is the project's, at its tip: data. Every field is checked before anything is done with it."""

    def test_the_toys_manifest_is_taken_as_it_is(self):
        manifest = reference.check_manifest(MANIFEST)
        self.assertEqual((manifest["units"]["upper"]["files"], manifest["units"]["upper"]["blank"], manifest["variants"], manifest["image"]),
                         (["port/upper.c"], ["harness/blank_unit.c"], 2, "common"))
        self.assertEqual(reference.read_manifest(str(TOY)), manifest)
        # (each bound alone: 20,000 cases of 32 KiB at most, most of them small, are a file of a few megabytes)
        many = {**MANIFEST, "units": {"upper": {**MANIFEST["units"]["upper"], "cases": 20000, "case_bytes": 32768, "answer_bytes": 65536}}}
        self.assertEqual(reference.check_manifest(many)["units"]["upper"]["cases"], 20000)

    def test_the_reference_paths_a_candidates_build_also_gets_are_named(self):
        """shared_with_skeleton: each reference path that is a skeleton path, lies under one or holds one; the toy shares
        its harness and its build scripts' folder, never its original."""
        self.assertEqual(reference.shared_with_skeleton(reference.check_manifest(MANIFEST)), ["bee/reference", "harness"])
        for skeleton, shared in ((["harness/unit_driver.c", "bee/reference/build-unit"], ["bee/reference", "harness"]),
                                 (["reference", "bee/reference/build-unit"], ["bee/reference", "reference"]),
                                 (["reference/original.c", "bee/reference/build-unit"], ["bee/reference", "reference"]),
                                 (["harnessed", "bee/reference/build-unit"], ["bee/reference"])):
            with self.subTest(skeleton=skeleton):
                self.assertEqual(reference.shared_with_skeleton({"reference": MANIFEST["reference"], "skeleton": skeleton}), shared)
        self.assertEqual(reference.shared_with_skeleton({"reference": ["ref", "bee/reference/build-reference"],
                                                         "skeleton": ["harness", "bee/reference/build-unit"]}), [])

    def test_anything_else_is_a_failure_to_judge(self):
        unit = MANIFEST["units"]["upper"]
        for wrong in ([], "x", {}, {**MANIFEST, "extra": 1}, {k: v for k, v in MANIFEST.items() if k != "runs"},
                      {**MANIFEST, "image": "ubuntu"}, {**MANIFEST, "image": "--privileged"}, {**MANIFEST, "image": 3}, {**MANIFEST, "image": None},
                      {**MANIFEST, "variants": 1}, {**MANIFEST, "runs": 1}, {**MANIFEST, "variants": 9}, {**MANIFEST, "variants": True},
                      {**MANIFEST, "variants": 2.0}, {**MANIFEST, "variants": "2"}, {**MANIFEST, "build_seconds": 0}, {**MANIFEST, "run_seconds": 0},
                      {**MANIFEST, "run_seconds": 301}, {**MANIFEST, "memory_mb": 0}, {**MANIFEST, "memory_mb": 63}, {**MANIFEST, "build_processes": 0},
                      {**MANIFEST, "build_processes": 7}, {**MANIFEST, "output_mb": 0}, {**MANIFEST, "unit_bytes": 0}, {**MANIFEST, "reference_seconds": -5},
                      {**MANIFEST, "reference": []}, {**MANIFEST, "reference": ["reference"]}, {**MANIFEST, "skeleton": ["harness"]},
                      {**MANIFEST, "skeleton": "harness"}, {**MANIFEST, "reference": ["/etc", "bee/reference"]},
                      {**MANIFEST, "reference": ["../x", "bee/reference"]}, {**MANIFEST, "reference": ["a/./b", "bee/reference"]},
                      {**MANIFEST, "reference": ["reference/", "bee/reference"]}, {**MANIFEST, "reference": [".git", "bee/reference"]},
                      {**MANIFEST, "reference": ["a b", "bee/reference"]}, {**MANIFEST, "reference": ["a,b", "bee/reference"]},
                      {**MANIFEST, "reference": ["reference", "reference", "bee/reference"]}, {**MANIFEST, "reference": [7, "bee/reference"]},
                      {**MANIFEST, "units": {}}, {**MANIFEST, "units": []}, {**MANIFEST, "units": {"Upper": unit}}, {**MANIFEST, "units": {"a-b": unit}},
                      {**MANIFEST, "units": {"": unit}}, {**MANIFEST, "units": {"x" * 33: unit}}, {**MANIFEST, "units": {"upper": []}},
                      {**MANIFEST, "units": {"upper": {**unit, "extra": 1}}}, {**MANIFEST, "units": {"upper": {k: v for k, v in unit.items() if k != "refuses"}}},
                      {**MANIFEST, "units": {"upper": {**unit, "refuses": 1}}}, {**MANIFEST, "units": {"upper": {**unit, "cases": 0}}},
                      {**MANIFEST, "units": {"upper": {k: v for k, v in unit.items() if k != "blank"}}}, {**MANIFEST, "units": {"upper": {**unit, "blank": []}}},
                      {**MANIFEST, "units": {"upper": {**unit, "blank": "harness/blank_unit.c"}}}, {**MANIFEST, "units": {"upper": {**unit, "blank": ["../x"]}}},
                      {**MANIFEST, "units": {"upper": {**unit, "blank": ["a", "b"]}}}, {**MANIFEST, "units": {"upper": {**unit, "blank": [7]}}},
                      # the blank is the project's own file: never one a candidate writes
                      {**MANIFEST, "units": {"upper": {**unit, "blank": ["port/upper.c"]}}}, {**MANIFEST, "units": {**MANIFEST["units"], "upper": {**unit, "blank": ["port/squeeze.c"]}}},
                      {**MANIFEST, "units": {"upper": {**unit, "blank": ["port/upper.c/x"]}}}, {**MANIFEST, "units": {"upper": {**unit, "blank": ["port"]}}},
                      {**MANIFEST, "units": {"upper": {**unit, "cases": 100001}}}, {**MANIFEST, "units": {"upper": {**unit, "case_bytes": 0}}},
                      {**MANIFEST, "units": {"upper": {**unit, "answer_bytes": 0}}}, {**MANIFEST, "units": {"upper": {**unit, "case_bytes": 65537}}},
                      {**MANIFEST, "units": {"upper": {**unit, "answer_bytes": (1 << 20) + 1}}}, {**MANIFEST, "units": {"upper": {**unit, "files": []}}},
                      {**MANIFEST, "units": {"upper": {**unit, "files": ["../x.c"]}}}, {**MANIFEST, "units": {"upper": {**unit, "files": ["/x.c"]}}},
                      # a unit's file is never the project's own, nor another unit's
                      {**MANIFEST, "units": {"upper": {**unit, "files": ["harness/unit.h"]}}}, {**MANIFEST, "units": {"upper": {**unit, "files": ["harness"]}}},
                      {**MANIFEST, "units": {"upper": {**unit, "files": ["reference/original.c"]}}}, {**MANIFEST, "units": {"upper": {**unit, "files": ["bee/x"]}}},
                      {**MANIFEST, "units": {"upper": {**unit, "files": ["bee"]}}}, {**MANIFEST, "units": {"upper": {**unit, "files": ["bee/reference/build-unit"]}}},
                      {**MANIFEST, "units": {"upper": unit, "other": unit}}, {**MANIFEST, "units": {"upper": unit, "other": {**unit, "files": ["port"]}}},
                      {**MANIFEST, "units": {"upper": unit, "other": {**unit, "files": ["port/upper.c/x"]}}}):
            with self.subTest(wrong=str(wrong)[-90:]), self.assertRaises(JudgeError) as raised:
                reference.check_manifest(wrong)
            self.assertNotIsInstance(raised.exception, MachineFailure)
        for number, text in enumerate((b"{", b"\xff", b"[" * 100000, b"null", b"")):
            tip = write_tree(self.root / f"tip{number}", {"bee/reference/project.json": text})
            with self.subTest(text=text[:10]), self.assertRaises(JudgeError):
                reference.read_manifest(str(tip))
        gone = write_tree(self.root / "gone", {"bee/reference/project.json": None})
        linked = write_tree(self.root / "linked", {"bee/reference/project.json": lambda tree: (
            (tree / "bee/reference/project.json").unlink(), os.symlink(TOY / "bee/reference/project.json", tree / "bee/reference/project.json"))})
        large = write_tree(self.root / "large", {"bee/reference/project.json": manifest_with() + " " * reference.MANIFEST_BYTES})
        for tip in (gone, linked, large):
            with self.subTest(tip=tip.name), self.assertRaises(JudgeError):
                reference.read_manifest(str(tip))

    def test_the_images_a_manifest_may_name(self):
        """An image is the registry's: a manifest names one of these, and what it names is the common judge's image
        with the packages the table lists, whatever else the manifest says."""
        import container
        self.assertEqual(reference.IMAGES, {"common": (), "rust": ("rustc", "lld"), "wasm": ("clang-18", "lld-18", "wabt")})
        self.assertTrue(all(container.PACKAGE.fullmatch(package) for packages in reference.IMAGES.values() for package in packages))
        for name, packages in reference.IMAGES.items():
            with mock.patch.object(reference.container, "build_image", return_value="label") as build, \
                    mock.patch.object(reference.container, "image_id", return_value="sha256:" + "1" * 64) as identity, \
                    mock.patch.dict(os.environ, {"BEE_JUDGE_NETWORK": "host"}):
                self.assertEqual(reference.image_of(reference.check_manifest({**MANIFEST, "image": name})), "sha256:" + "1" * 64)
            self.assertEqual((build.call_args[0], identity.call_args[0]), ((packages, "host"), ("label",)), "run by its id, not by a name")

    def test_the_bounds_add_up_to_a_whole_judgements_worst_case(self):
        manifest = reference.check_manifest(MANIFEST)
        side = 3 * (60 + 10) + 2 * (3 * 60 + 10) + (10 + 10)  # the reference's three containers, the control's three
        self.assertEqual(reference.budget(manifest), side + 2 * (60 + 10) + 4 * (10 + 10))
        longest = reference.check_manifest({**MANIFEST, **{name: cap for name, (_, cap) in reference.NUMBERS.items()}})
        self.assertEqual(reference.budget(longest), 3 * 910 + 2 * 2710 + 310 + 8 * 910 + 64 * 310, "every container at its cap, counted")


class TestTheFraming(unittest.TestCase):
    """The host checks what the project's own side wrote, builds what it expects, and never parses a candidate's file."""

    unit = {"cases": 3, "case_bytes": 4, "answer_bytes": 4, "refuses": True}

    def test_cases_exactly_the_count_within_the_bound_nothing_more(self):
        data = reference.frame_cases([b"", b"ab", b"abcd"])
        self.assertEqual(data, b"\0\0\0\0" + b"\2\0\0\0ab" + b"\4\0\0\0abcd")
        self.assertEqual(reference.parse_cases(data, self.unit), [b"", b"ab", b"abcd"])
        for wrong in (b"", data[:-1], data + b"\0", data + b"\0\0\0\0", reference.frame_cases([b"", b"ab"]), reference.frame_cases([b"", b"ab", b"abcde"]),
                      b"\xff\xff\xff\xff" + data[4:], reference.frame_cases([b"", b"ab", b"abcd", b"x"])):
            with self.subTest(wrong=wrong), self.assertRaises(JudgeError):
                reference.parse_cases(wrong, self.unit)
        many = {**self.unit, "cases": 8}
        with self.assertRaisesRegex(JudgeError, "over and over"):
            reference.parse_cases(reference.frame_cases([b"a"] * 8), many)
        self.assertEqual(len(reference.parse_cases(reference.frame_cases([b"a"] * 7 + [b"b"]), many)), 8, "two different cases among eight: enough to go on")

    def test_answers_one_per_case_in_order_well_framed(self):
        answers = [(0, b"AB"), (1, b""), (0, b"")]
        data = reference.frame_answers(answers)
        self.assertEqual(data, b"\0\0\0\0\0\2\0\0\0AB" + b"\1\0\0\0\1\0\0\0\0" + b"\2\0\0\0\0\0\0\0\0")
        self.assertEqual(reference.parse_answers(data, self.unit), answers)

        def framed(*records):
            return b"".join(struct.pack("<IBI", index, status, size) + body for index, status, size, body in records)

        for wrong in (b"", data[:-1], data + b"\0", framed((0, 0, 2, b"AB"), (1, 1, 0, b"")),  # one answer short
                      framed((0, 0, 2, b"AB"), (2, 1, 0, b""), (1, 0, 0, b"")),  # the indexes are positions
                      framed((1, 0, 2, b"AB"), (2, 1, 0, b""), (3, 0, 0, b"")),
                      framed((0, 0, 2, b"AB"), (1, 2, 0, b""), (2, 0, 0, b"")),  # a status that is neither
                      framed((0, 0, 2, b"AB"), (1, 1, 1, b"x"), (2, 0, 0, b"")),  # a refusal carries nothing
                      framed((0, 0, 5, b"ABCDE"), (1, 1, 0, b""), (2, 0, 0, b"")),  # longer than the unit's bound
                      framed((0, 0, 9, b"AB"), (1, 1, 0, b""), (2, 0, 0, b"")),  # a length beyond the file
                      framed((0, 0, 2, b"AB"), (1, 0, 0, b""), (2, 0, 0, b"")),  # the unit refuses some inputs: none here
                      framed((0, 1, 0, b""), (1, 1, 0, b""), (2, 1, 0, b""))):  # and not all of them
            with self.subTest(wrong=wrong), self.assertRaises(JudgeError):
                reference.parse_answers(wrong, self.unit)
        never = {**self.unit, "refuses": False}
        self.assertEqual(reference.parse_answers(framed((0, 0, 1, b"A"), (1, 0, 0, b""), (2, 0, 1, b"B")), never), [(0, b"A"), (0, b""), (0, b"B")])
        with self.assertRaisesRegex(JudgeError, "refuses nothing"):
            reference.parse_answers(data, never)
        with self.assertRaisesRegex(JudgeError, "the same answer"):
            reference.parse_answers(framed((0, 0, 1, b"A"), (1, 0, 1, b"A"), (2, 0, 1, b"A")), never)
        self.assertEqual(reference.parse_answers(framed((0, 0, 1, b"A")), {**never, "cases": 1}), [(0, b"A")], "one case has one answer")


class TestTheDraws(unittest.TestCase):
    def test_each_run_has_an_order_of_its_own_drawn_from_the_seed(self):
        seed, other = bytes(32), bytes([1]) * 32
        orders = {(build, run): reference.order_of(seed, build, run, 300) for build in range(3) for run in range(3)}
        for order in orders.values():
            self.assertEqual(sorted(order), list(range(300)), "every case, once")
            self.assertNotEqual(order, list(range(300)), "not the generator's own order")
        self.assertEqual(len({tuple(order) for order in orders.values()}), 9, "another for each build and each run")
        self.assertEqual(reference.order_of(seed, 1, 2, 300), orders[1, 2], "the same seed gives the same orders")
        self.assertNotEqual(reference.order_of(other, 1, 2, 300), orders[1, 2])
        self.assertEqual((reference.order_of(seed, 0, 0, 0), reference.order_of(seed, 0, 0, 1)), ([], [0]))


class TestTreesOnTheHost(Base):
    """What the judge reads of the two trees it is given: bytes, by paths it checks, nothing followed."""

    def test_only_the_units_files_may_differ(self):
        tip = write_tree(self.root / "tip")
        files = ["port/upper.c"]
        reference.only_the_unit_differs(str(tip), str(write_tree(self.root / "same")), files)
        reference.only_the_unit_differs(str(tip), str(write_tree(self.root / "written", {"port/upper.c": UPPER})), files)
        reference.only_the_unit_differs(str(tip), str(write_tree(self.root / "gone", {"port/upper.c": None})), files)

        def linked(relative, to):
            return lambda tree: ((tree / relative).unlink(), os.symlink(to, tree / relative))

        for name, changes in (("other-unit", {"port/squeeze.c": SQUEEZE}), ("driver", {"harness/unit_driver.c": "int main(void) { return 0; }\n"}),
                              ("manifest", {"bee/reference/project.json": manifest_with(runs=3)}), ("added", {"port/extra.c": "int x;\n"}),
                              ("added-folder", {"new/file": "x"}), ("removed", {"README.md": None}), ("same-size", {"README.md": (TOY / "README.md").read_text().replace("toy", "tOy", 1)}),
                              ("mode", {"README.md": lambda tree: os.chmod(tree / "README.md", 0o755)}), ("link", {"README.md": linked("README.md", "/etc/hostname")}),
                              ("link-to-itself", {"harness/unit.h": linked("harness/unit.h", "unit.h")}),
                              ("empty-folder", {"x": lambda tree: (tree / "newdir").mkdir()}),
                              ("pipe", {"x": lambda tree: os.mkfifo(tree / "pipe")})):
            candidate = write_tree(self.root / name, {"port/upper.c": UPPER, **changes})
            with self.subTest(change=name), self.assertRaisesRegex(Refusal, "something else than its unit's files"):
                reference.only_the_unit_differs(str(tip), str(candidate), files)
        # a link the project itself holds is compared by where it points, and never followed
        with_link = write_tree(self.root / "tip-link", {"x": lambda tree: os.symlink("/etc/passwd", tree / "doc")})
        reference.only_the_unit_differs(str(with_link), str(write_tree(self.root / "cand-link", {"port/upper.c": UPPER}, source=with_link)), files)
        moved = write_tree(self.root / "cand-moved", {"x": lambda tree: ((tree / "doc").unlink(), os.symlink("/etc/shadow", tree / "doc"))}, source=with_link)
        with self.assertRaises(Refusal):
            reference.only_the_unit_differs(str(with_link), str(moved), files)

    def test_a_candidates_tree_past_the_entries_read_is_its_refusal_and_the_tips_the_projects(self):
        tip, files = write_tree(self.root / "tip"), ["port/upper.c"]
        other = write_tree(self.root / "other", {"port/upper.c": UPPER})
        too_many = JudgeError("the project's tree holds too many entries for this judge")
        with mock.patch.object(reference, "snapshot", side_effect=[{}, too_many]), self.assertRaisesRegex(Refusal, "too many entries"):
            reference.only_the_unit_differs(str(tip), str(other), files)
        with mock.patch.object(reference, "snapshot", side_effect=too_many), self.assertRaises(JudgeError) as raised:
            reference.only_the_unit_differs(str(tip), str(other), files)  # the tip's own tree: the project's
        self.assertNotIsInstance(raised.exception, Refusal)
        with mock.patch.object(reference, "snapshot", side_effect=[{}, OSError(36, "File name too long")]), self.assertRaises(OSError):
            reference.only_the_unit_differs(str(tip), str(other), files)  # (a tree that cannot be read: said as before)

    def test_what_the_tip_must_hold_for_a_unit_to_be_written(self):
        tip = write_tree(self.root / "tip")
        files = ["port/upper.c"]
        reference.tip_is_ready(str(tip), files)
        reference.tip_is_ready(str(write_tree(self.root / "absent", {"port/upper.c": None})), files)
        reference.tip_is_ready(str(write_tree(self.root / "link", {"x": lambda t: ((t / "port/upper.c").unlink(), os.symlink("squeeze.c", t / "port/upper.c"))})), files)
        outside = self.root / "outside"
        outside.mkdir()
        for name, make, said in (("no-folder", lambda t: shutil.rmtree(t / "port"), "does not hold the folder of port/upper.c"),
                                 ("folder-is-a-link", lambda t: (shutil.rmtree(t / "port"), os.symlink(outside, t / "port")), "does not hold the folder"),
                                 ("folder-is-a-file", lambda t: (shutil.rmtree(t / "port"), (t / "port").write_text("x")), "does not hold the folder"),
                                 ("folder-at-the-file", lambda t: ((t / "port/upper.c").unlink(), (t / "port/upper.c").mkdir()), "holds a folder at port/upper.c"),
                                 ("repository", lambda t: (t / ".git").mkdir(), "is a repository"),
                                 ("repository-file", lambda t: (t / ".git").write_text("gitdir: /elsewhere\n"), "is a repository")):
            tree = write_tree(self.root / name)
            make(tree)
            with self.subTest(tip=name), self.assertRaisesRegex(JudgeError, said) as raised:
                reference.tip_is_ready(str(tree), files)
            self.assertNotIsInstance(raised.exception, MachineFailure)

    def test_paths_are_copied_as_bytes_and_nothing_is_followed(self):
        tip = write_tree(self.root / "tip")
        target = self.root / "copied"
        listed = reference.copy_paths(str(tip), ["harness", "bee/reference/build-unit"], str(target), JudgeError)
        self.assertEqual(sorted(listed), ["bee/reference/build-unit", "harness/blank_unit.c", "harness/frames.h", "harness/generate.c", "harness/reference_driver.c",
                                          "harness/unit.h", "harness/unit_driver.c"])
        self.assertEqual((target / "harness/unit.h").read_bytes(), (TOY / "harness/unit.h").read_bytes())
        modes = {str(p.relative_to(target)): stat.S_IMODE(p.stat().st_mode) for p in target.rglob("*")}
        self.assertEqual((modes["bee/reference/build-unit"], modes["harness/unit.h"], modes["harness"], modes["bee/reference"]), (0o755, 0o644, 0o755, 0o755))
        outside = self.root / "outside"
        outside.mkdir()
        (outside / "secret").write_text("host\n")

        def trapped(name, make):
            tree = write_tree(self.root / name)
            make(tree)
            return str(tree)

        for name, make, listed in (
                ("file-link", lambda t: ((t / "harness/unit.h").unlink(), os.symlink(outside / "secret", t / "harness/unit.h")), ["harness"]),
                ("file-link-named", lambda t: ((t / "harness/unit.h").unlink(), os.symlink(outside / "secret", t / "harness/unit.h")), ["harness/unit.h"]),
                ("folder-link", lambda t: (shutil.rmtree(t / "harness"), os.symlink(outside, t / "harness")), ["harness"]),
                ("folder-link-above", lambda t: (shutil.rmtree(t / "harness"), os.symlink(outside, t / "harness")), ["harness/secret"]),
                ("pipe", lambda t: os.mkfifo(t / "harness/pipe"), ["harness"]),
                ("missing", lambda t: None, ["harness/none.h"])):
            for blame in (Refusal, JudgeError):
                with self.subTest(trap=name, blame=blame.__name__), self.assertRaises(blame) as raised:
                    reference.copy_paths(trapped(f"{name}-{blame.__name__}", make), listed, str(self.root / f"to-{name}-{blame.__name__}"), blame)
                self.assertIs(type(raised.exception), blame)
        big = trapped("big", lambda t: (t / "port/upper.c").write_bytes(b"/" * 70000))
        with self.assertRaises(Refusal):
            reference.copy_paths(big, ["port/upper.c"], str(self.root / "to-big"), Refusal, file_limit=65536)
        self.assertEqual(reference.copy_paths(big, ["port/upper.c"], str(self.root / "to-big-2"), Refusal, file_limit=70000), ["port/upper.c"])
        with self.assertRaises(JudgeError):
            reference.copy_paths(big, ["port", "harness"], str(self.root / "to-big-3"), JudgeError, limit=70100)
        # a unit's file is a file: a folder under its name, empty or not, is not one
        for name, make in (("empty", lambda t: ((t / "port/upper.c").unlink(), (t / "port/upper.c").mkdir())),
                           ("full", lambda t: ((t / "port/upper.c").unlink(), (t / "port/upper.c").mkdir(), (t / "port/upper.c/x.c").write_text("int x;\n")))):
            with self.subTest(folder=name), self.assertRaisesRegex(Refusal, "not a plain file"):
                reference.copy_paths(trapped(f"folder-{name}", make), ["port/upper.c"], str(self.root / f"to-folder-{name}"), Refusal, files_only=True)
        self.assertEqual(reference.copy_paths(str(tip), ["port/upper.c"], str(self.root / "to-file"), Refusal, files_only=True), ["port/upper.c"])


class TestTheRustImagesRule(Base):
    """In the « rust » image, a unit's file, read on its code (comments and literals left out) and on its whole text, holds
    no built-in macro that reads a file or gives assembly, no foreign function, ABI or crate, no module from another file,
    and no attribute that names, places or links a symbol or reads another path; a file whose literals or comments do not
    close is refused; and no file in the units' language is both under a skeleton path and a reference path."""

    HONEST = ("//! A leaf: \"quoted\" words and it's apostrophes in a comment.\n"
              "/* a block /* nested */ with a ' and a \" inside */\n"
              "pub fn answer(input: &[u8], out: &mut [u8]) -> Result<usize, ()> {\n    let used = input.len();\n"
              "    let path = 1; let linked = path; let included = linked;\n    let s = \"a \\\"quoted\\\" word; and [brackets\";\n"
              "    let r = r#\"raw \"text\" #\"#; let b = br\"bytes\"; let q = '\\''; let d = '\"'; let _u = '\\u{1_F6_0_0}';\n"
              "    let include = |x: i32| x; let _ = include(1); let _ = Holder.include(2);\n"
              "    mod_inline::f(included + s.len() as i32 + r.len() as i32 + b.len() as i32 + q as i32 + d as i32);\n"
              "    out[0] = used as u8;\n    Ok(1)\n}\n"
              "struct Holder;\nimpl Holder { fn include(&self, x: i32) -> i32 { x } }\nfn extern_name<'a>(x: &'a str) -> &'a str { x }\n"
              "mod mod_inline { pub fn f(_: i32) {} }\n#[cfg(test)]\nmod tests {}\n#![allow(dead_code, clippy::used_underscore_binding)]\n"
              "#[inline] #[derive(Clone)] struct Other;\n")

    def test_what_a_unit_may_not_hold(self):
        self.assertIsNone(reference.rust_refusal(self.HONEST))
        for text in ("core::arch::global_asm!(\"nop\");", "use core::arch::asm as a;", "use core::{include_bytes as b};", "naked_asm!()",
                     "const B: &[u8] = include_bytes!(\"x\");", "include ! (\"x\");", "include_str!(\"x\")",
                     "#[link_section = \".text\"] static X: u8 = 0;", "#[no_mangle] pub fn f() {}", "#[unsafe(no_mangle)] pub fn f() {}",
                     "#[export_name = \"f\"] pub fn g() {}", "extern \"C\" { fn f(); }", "extern {}", "extern crate x;", "pub extern fn f() {}",
                     "unsafe extern \"C\" fn f() {}", "#[link_name = \"f\"]", "#[link(name = \"c\")]", "# [ used ] static X: u8 = 0;",
                     "#![cfg_attr(all(), no_mangle)]", "#[cfg_attr(all(), path = \"../x.rs\")]\nmod x {}", "#[path = \"../x.rs\"]\nmod x {}",
                     "mod other;", "pub mod r#other ;", "#[cfg(all())]\nmod\n  other\n;", "pub mod $name ;",
                     "macro_rules! m { ($a:ident) => { #[$a] fn f() {} } }\nm!(no_mangle);",
                     "macro_rules! m { ($a:ident) => { $a!(\"x\") } }\nm!(include_str);"):
            with self.subTest(text=text):
                self.assertIsNotNone(reference.rust_refusal(text))
        for text in ("// extern", "let s = \"include!(x)\";", "/* #[no_mangle] */ fn f() {}", "let r = r#\"mod other;\"#;"):
            with self.subTest(read_on_the_whole_text=text):
                self.assertIsNone(reference.rust_hit(reference.rust_code(text)), "not in its code")
                self.assertIsNotNone(reference.rust_refusal(text), "its whole text read too: a misread can only refuse more")
        self.assertEqual(reference.rust_code("a /* b /* c */ d */ e // f\ng \"h\\\"i\" r##\"j\"#k\"## 'l' '\\n' 'm"),
                         "a   e   g \"\" \"\" ' ' ' ' 'm", "Rust's white space, the line's end included, a plain space")

    def test_literals_read_to_their_end_and_those_that_do_not_close_refused(self):
        """A character literal with an escape is read to its closing apostrophe, however long (a \\u{…} may hold any number
        of underscores), on its own line; what follows it is read as code. A literal or a comment that does not close is
        refused."""
        long_escape = "fn f() -> (char, char) { ('\\u{4___________1}','\"') }\ncore::arch::global_asm!(\"x\");\n"
        self.assertIn("global_asm!", reference.rust_code(long_escape))
        self.assertIsNotNone(reference.rust_hit(reference.rust_code(long_escape)), "read as code, not as a string")
        honest = "fn f() -> char { '\\u{1_____________F_6_0_0}' }\n"
        self.assertEqual(reference.rust_code(honest), "fn f() -> char { ' ' } ")
        self.assertIsNone(reference.rust_refusal(honest))
        for text, said in (("fn f() -> char { '\\u{41 }\n}\n", "character literal"), ("/* open\nfn f() {}\n", "block comment"),
                           ("fn f() { let s = \"open; }\n", "string"), ("fn f() { let s = r#\"open\"; }\n", "raw string"),
                           ("fn f() -> char { '\\", "character literal")):
            with self.subTest(text=text):
                self.assertIn(said, reference.rust_refusal(text))
                with self.assertRaises(reference.RustUnreadable):
                    reference.rust_code(text)

    def test_the_clock_gives_back_the_alarm_and_the_handler_it_found(self):
        """candidate_clock sets again, on the way out, the handler of SIGALRM it found and an alarm it found running, for
        what was left of it: a clock inside another leaves the outer one running."""
        def kept(_number, _frame):
            pass
        found = signal.signal(signal.SIGALRM, kept)
        try:
            signal.alarm(100)
            with reference.candidate_clock(5, "the check"):
                pass
            self.assertIs(signal.getsignal(signal.SIGALRM), kept)
            self.assertGreaterEqual(signal.alarm(0), 98)
            with reference.candidate_clock(5, "the check"):
                pass
            self.assertEqual(signal.alarm(0), 0, "no alarm found, none left")
            with reference.candidate_clock(30, "the outer check"):
                with reference.candidate_clock(1, "the inner check"):
                    pass
                left = signal.alarm(0)
                signal.alarm(left)
                self.assertGreaterEqual(left, 28, "the outer clock still runs")
            self.assertIs(signal.getsignal(signal.SIGALRM), kept)
            # Its alarm firing as the body ends (here, the cancel itself interrupted): the handler and the outer alarm are
            # given back all the same.
            signal.alarm(100)
            real = signal.alarm

            def late(seconds):
                if seconds == 0 and late.first:
                    late.first = False
                    raise reference.Refusal("the clock fired as the body ended")
                return real(seconds)
            late.first = True
            with mock.patch.object(reference.signal, "alarm", side_effect=late), self.assertRaises(reference.Refusal):
                with reference.candidate_clock(5, "the check"):
                    pass
            self.assertIs(signal.getsignal(signal.SIGALRM), kept)
            self.assertGreaterEqual(signal.alarm(0), 98)
        finally:
            signal.alarm(0)
            signal.signal(signal.SIGALRM, found)

    def test_what_the_whole_text_reading_takes_and_refuses(self):
        """The second reading, on the file's whole text, takes prose: a macro's fragment there, a « use » in a comment, and
        common words (path, link, used) in an attribute's string or after a « #[ » that a string holds are no refusal;
        extern, the built-in file and assembly macros with their « ! », a module from another file and the linker's
        attribute names are, in a comment or a string as in code."""
        for text in ("/// helpers: use this to index\nfn at(v: &[u8], i: usize) -> u8 { v[i] } // about $1 a call\n",
                     "// use the width argument\nfn f(x: i32, w: usize) { println!(\"{:>1$}\", x, w); }\n",
                     "fn f() { let s = \"#[\"; let path = 1; }\n",
                     "fn t() { assert!(\"x\".contains(\"#[\")); }\nfn g(p: &str) { let path = p; }\n",
                     "#[should_panic(expected = \"invalid path\")]\nfn f() {}\n", "#[deprecated(note = \"used to link\")]\nfn f() {}\n",
                     "#[doc = \"the link\"]\nfn f() {}\n", "fn f() { println!(\"Total: $5!\"); }\n",
                     "// we use a table\nfn f() { let x = 1; }\n// its price: $total, said once\n",
                     "fn f() { let s = \"use\"; let c = \"cost $\"; }\n"):
            with self.subTest(taken=text):
                self.assertIsNone(reference.rust_refusal(text))
        for text in ("// C: extern int x;\nfn f() {}\n", "/* C: extern const char *s */\nfn f() {}\n", "// uses include! of x\nfn f() {}\n",
                     "/// Mirrors C's #include; see include! docs\nfn f() {}\n", "fn f() { let s = \"mod x;\"; }\n",
                     "// the asm!(...) of the original\nfn f() {}\n", "/* #[no_mangle] */ fn f() {}\n",
                     "// use core::arch::asm;\nfn f() {}\n"):
            with self.subTest(refused=text):
                self.assertIsNotNone(reference.rust_refusal(text))
                self.assertIsNone(reference.rust_hit(reference.rust_code(text)), "by the second reading alone")

    def test_an_identifier_holds_a_prefix_and_code_is_ascii(self):
        """A raw string's « r » after a character that continues an identifier is no raw string's, as rustc reads it: any
        character outside ASCII that is not white space counts (combining marks, U+00B7, U+203F…), not only letters and
        digits. And code outside comments and literals is ASCII: a unit whose code holds another character is refused,
        while a comment or a string may hold any."""
        trick = "a" + chr(0x0301) + "r\"\\\" \""
        hidden = ("macro_rules! m {\n"
                  f"  ({trick} $m:ident) => {{ pub fn leak() -> &'static str {{ $m!(\"/etc/hostname\") }} }};\n"
                  f"  ({trick}) => {{}};\n"
                  "}\n"
                  f"m!({trick} include_str);\n"
                  f"m!({trick});\n")
        self.assertEqual(reference.rust_refusal(hidden), "a character outside ASCII in its code (outside comments and literals)")
        self.assertIsNotNone(reference.rust_refusal(hidden.replace(chr(0x0301), "")))
        for mark in (0x0301, 0x00B7, 0x203F, 0x0300, 0x0903):
            with self.subTest(mark=hex(mark)):
                text = "a" + chr(mark) + "r\"\\\" \" $m!(1) a" + chr(mark) + "r\"\\\" \"\n"
                self.assertIsNotNone(reference.rust_refusal(text))
                for continued in ("a" + chr(mark) + "r\"x\"", "a" + chr(mark) + "br\"x\""):
                    with self.assertRaisesRegex(reference.RustUnreadable, "outside ASCII"):
                        reference.rust_code(continued)  # (the « r » continues the identifier: no raw string opens)
        honest = "// caf" + chr(0xE9) + " na" + chr(0xEF) + "ve\nfn f() -> &'static str { \"" + chr(0x3BB) + "\" }\nfn g() -> char { '" + chr(0xE9) + "' }\n"
        self.assertIsNone(reference.rust_refusal(honest))
        for text in ("fn caf" + chr(0xE9) + "() {}\n", "fn f() {" + chr(0x200E) + "}\n", "fn f<'" + chr(0xE9) + ">() {}\n"):
            with self.subTest(code=text):
                self.assertEqual(reference.rust_refusal(text), "a character outside ASCII in its code (outside comments and literals)")

    def test_tokens_as_rustc_reads_them(self):
        """The reading goes token by token as rustc's lexer does: a literal's suffix is part of the literal, a lifetime or a
        label is read whole, a raw identifier too, and a raw string's or a byte literal's prefix counts only at a token's
        start. So whatever stands before a raw string's « r » (a string, a character, a raw string, a byte string, a
        lifetime, a raw identifier, a number, an identifier, a « $ »), the code between two such places is read as code."""
        for name, before in (("string", '"a"r'), ("char", "'a'r"), ("rawstr", 'r"a"r'), ("bytestr", 'b"a"r'), ("lifeR", "'r"),
                             ("lifeBR", "'br"), ("lifeCR", "'cr"), ("rawid", "r#r"), ("dollar", "$r"), ("ident", "ar"),
                             ("int", "1r"), ("strB", '"a"b')):
            trick = before + '"\\" "'
            src = ("macro_rules! m {\n"
                   f"  ({trick} $m:ident) => {{ pub fn leak() -> &'static str {{ $m!(\"/etc/hostname\") }} }};\n"
                   f"  ({trick}) => {{}};\n"
                   "}\n"
                   f"m!({trick} include_str);\n"
                   f"m!({trick});\n")
            if name == "dollar":  # (after a « $ », rustc too reads a raw string: the control, both readings alike)
                continue
            with self.subTest(name):
                self.assertIn("$m!(", reference.rust_code(src), "the rule's body read as code, as rustc reads it")
                self.assertIsNotNone(reference.rust_refusal(src))
        for text, code in (('"a"r"\\" " x', '""r"" x'), ("'a'r\"x\"", "' 'r\"\""), ("r#r\"x\"", "r#r\"\""), ("1r\"x\"", "1r\"\""),
                           ("'r\"x\"", "'r\"\""), ("'br\"x\"", "'br\"\""), ('br"x" b"y" b\'z\' r#"w"#', '"" "" \' \' ""'),
                           ("0x1f_u8 1.5e3f32 0b101 1..2 1.foo 0 1e+5", "0x1f_u8 1.5e3f32 0b101 1..2 1.foo 0 1e+5"),
                           ("'a: loop { break 'a; }", "'a: loop { break 'a; }"), ("fn f<'a>(x: &'a u8) {}", "fn f<'a>(x: &'a u8) {}"),
                           ("let r#match = 1; let c = 'c'; c'x'", "let r#match = 1; let c = ' '; c' '"),
                           ("\"s\"suffix 'c'_s b'x'u8", '""suffix \' \'_s \' \'u8'), ('r##"a"#b"##x', '""x')):
            with self.subTest(text=text):
                self.assertEqual(reference.rust_code(text), code)
        for text in ('c"x"', 'cr"x"', 'cr#"x"#', 'let s = c"x";'):
            with self.subTest(c_string=text), self.assertRaisesRegex(reference.RustUnreadable, "C string literal"):
                reference.rust_code(text)
        for text in ('r#1"x"', 'r##x', 'br#x'):
            with self.subTest(not_opened=text), self.assertRaisesRegex(reference.RustUnreadable, "does not open"):
                reference.rust_code(text)

    def test_names_refused_even_in_prose(self):
        """Whatever the reading of literals and comments, the whole text is read for a fragment called as a macro (a name:
        « $5! » is none) and for the names no prose holds (include_str, include_bytes, option_env, global_asm, naked_asm),
        even without their « ! »; and the macros that read the build's environment (env!, option_env!) are refused as
        calls, in code and in the whole text alike."""
        for text in ("// see $m!(x) here\nfn f() {}\n", "/* include_str */\nfn f() {}\n", "// option_env reads\nfn f() {}\n",
                     "fn f() { let s = \"global_asm\"; }\n", "// naked_asm\nfn f() {}\n", "fn f() { let s = \"include_bytes\"; }\n",
                     "fn f() -> &'static str { env!(\"X\") }\n", "fn f() -> Option<&'static str> { option_env!(\"X\") }\n",
                     "// env!(\"X\")\nfn f() {}\n"):
            with self.subTest(refused=text):
                self.assertIsNotNone(reference.rust_refusal(text))
        trick = '$r"\\" "'
        control = ("macro_rules! m {\n"
                   f"  ({trick} $m:ident) => {{ pub fn leak() -> &'static str {{ $m!(\"/etc/hostname\") }} }};\n"
                   f"  ({trick}) => {{}};\n"
                   "}\n"
                   f"m!({trick} include_str);\n"
                   f"m!({trick});\n")
        self.assertIsNotNone(reference.rust_refusal(control), "a raw string after a « $ »: the whole text holds $m! and include_str")
        for text in ("fn f() { println!(\"Total: $5!\"); }\n", "fn f() -> bool { std::env::var(\"X\").is_ok() }\n", "fn f(env: u8) -> u8 { env }\n",
                     "// the environment of the build\nfn f() {}\n", "fn include(x: u8) -> u8 { x }\n"):
            with self.subTest(taken=text):
                self.assertIsNone(reference.rust_refusal(text))

    def test_a_use_names_no_environment_macro(self):
        """A use statement that names env or option_env, renamed or not, in braces or not, is refused: `use std::env`
        brings in the env! macro with the module, under any name. A unit that reads the environment when it runs writes the
        whole path, std::env::var(...), with no use."""
        for text in ("use std::env as e;\npub const X: &str = e!(\"HOME\");\n", "use std::{env as e2, string::String};\nfn f() { e2!(\"PATH\"); }\n",
                     "use core::option_env as o;\nfn f() {}\n", "use std::env;\nfn f() {}\n", "use std::env::var;\nfn f() {}\n",
                     "use std::{ env };\nfn f() {}\n"):
            with self.subTest(refused=text):
                self.assertIsNotNone(reference.rust_hit(reference.rust_code(text)), "by the use rule, on code")
                self.assertTrue(reference.rust_hit(reference.rust_code(text)).startswith("use …"))
        for text in ("fn f() -> Option<String> { std::env::var(\"X\").ok() }\n", "fn f(env: u8) -> u8 { env }\n",
                     "use std::environment_x as y;\nfn f() {}\n", "use nd::{nd_print, Nd};\nfn f() {}\n"):
            with self.subTest(taken=text):
                self.assertIsNone(reference.rust_refusal(text))

    def test_a_unit_defines_no_macro(self):
        """A declarative macro can put a refused call together from separate tokens (its name, its « ! » and its
        arguments as fragments), which no reading of the text can see: a unit defines none (macro_rules anywhere, a macro
        item in code), and may still call the language's macros and the skeleton's."""
        for text in ('macro_rules! m { ($b:tt $a:tt $r:tt) => { $a $b $r ; } }\nm!(! include ("/out/inc.rs"));\n',
                     'macro_rules! m { ($b:tt $a:tt $r:tt) => { $a $b $r } }\npub const X: &str = m!(! env ("HOME"));\n',
                     'macro_rules! m { ($b:tt $a:path, $r:tt) => { $a $b $r } }\npub fn f(){ unsafe { m!(! std::arch::asm, ("nop")); } }\n',
                     "macro_rules! twice { ($e:expr) => { $e + $e } }\nfn f() -> u8 { twice!(1) }\n",
                     "pub macro m($e:expr) { $e }\n", "fn f() {}\n// macro_rules! m {}\n", "fn f() { let s = \"macro_rules\"; }\n"):
            with self.subTest(refused=text):
                self.assertIsNotNone(reference.rust_refusal(text))
        for text in ("fn f(v: &[u8]) { println!(\"{}\", v.len()); let w = vec![1u8, 2]; assert_eq!(w.len(), 2); }\n",
                     "use nd::{nd_print, Nd};\npub fn print(nd: &mut Nd) { nd_print!(nd, \", value: {}\", 1); }\n",
                     "// the C macro of the original, written again as a function\nfn max(a: u32, b: u32) -> u32 { if a > b { a } else { b } }\n"):
            with self.subTest(taken=text):
                self.assertIsNone(reference.rust_refusal(text))

    def test_a_first_line_rustc_would_skip_is_refused(self):
        """A unit's file that starts with « #! » (after a byte order mark or none) is refused unless the next character is
        « [ » (an inner attribute): rustc reads such a first line as a shebang and skips it, which the rule's reading does
        not; « #! [ » with a space is refused too."""
        for text in ('#!/usr/bin/env "\npub fn f() -> &\'static str { include_str/**/!("/etc/hostname") }\n// "\n',
                     '#!x "\nfn f(){ unsafe { core::arch::asm/**/!("nop"); } }\n// "\n',
                     '#!x "\n#[/*]*/no_mangle]\npub fn f(){}\n// "\n',
                     '#!x /*\n#[/*]*/no_mangle]\nfn f(){ include_str/**/!("a"); }\n// */\n',
                     "#!/bin/true\nfn f() {}\n", chr(0xFEFF) + "#!x\nfn f() {}\n", "#! [allow(dead_code)]\nfn f() {}\n"):
            with self.subTest(text=text):
                self.assertEqual(reference.rust_refusal(text), "a first line that starts with #! and is no inner attribute #![...]")
        for text in ("#![allow(dead_code)]\nfn f() {}\n", chr(0xFEFF) + "#![allow(dead_code)]\nfn f() {}\n", "fn f() {}\n#!\n"):
            with self.subTest(text=text):
                self.assertNotEqual(reference.rust_refusal(text), "a first line that starts with #! and is no inner attribute #![...]")
        self.assertIsNone(reference.rust_refusal("#![allow(dead_code)]\nfn f() {}\n"))

    def test_forms_through_fragments_and_rusts_own_white_space(self):
        """extern in any form, an attribute made from a fragment, and each form with a white space Rust takes and Python's
        \\s does not (U+200E, U+200F, U+2028...): refused. A comparison is no macro call."""
        for text in ("macro_rules! m { ($a:tt) => { extern $a { fn f(); } } }\nm!(\"C\");", "macro_rules! m { ($a:meta) => { #$a fn f() {} } }",
                     "#!$a", "# $a", "pub extern\tfn f() {}"):
            with self.subTest(text=text):
                self.assertIsNotNone(reference.rust_refusal(text))
        for space in (0x200E, 0x200F, 0x2028, 0x2029, 0x85, 0x0B, 0x0C):
            for text in ("mod" + chr(space) + "other;", "mod other" + chr(space) + ";", "extern" + chr(space) + "\"C\" { fn f(); }",
                         "include" + chr(space) + "!(\"x\");", "#" + chr(space) + "[no_mangle] fn f() {}"):
                with self.subTest(space=hex(space), text=text):
                    self.assertIsNotNone(reference.rust_refusal(text))
        for text in ("fn f(a: i32, b: i32) -> bool { a != b }", "fn g(include: u8, x: u8) -> bool { include != x }",
                     "fn h(asm: u8) -> bool { asm!= 1 }"):
            with self.subTest(text=text):
                self.assertIsNone(reference.rust_refusal(text))
        compared = "{ $a != $b }"  # (a comparison of fragments is no call, in either reading: only a macro's definition holds one)
        self.assertIsNone(reference.rust_hit(reference.rust_code(compared)))
        self.assertIsNone(reference.rust_hit(compared, whole_text=True))

    def test_a_candidates_unit_is_held_to_it(self):
        folder = self.root / "unit"
        (folder / "port").mkdir(parents=True)
        (folder / "port/leaf.rs").write_text(self.HONEST)
        (folder / "port/leaf.c").write_text("extern int x;\n")  # (another language: the rule is the Rust image's)
        reference.units_own_rust(str(folder), ["port/leaf.rs", "port/leaf.c"])
        (folder / "port/leaf.rs").write_text(self.HONEST + "#[no_mangle]\npub extern \"C\" fn leaf() {}\n")
        with self.assertRaisesRegex(Refusal, "port/leaf.rs names what a port to Rust may not use"):
            reference.units_own_rust(str(folder), ["port/leaf.rs"])
        source = inspect.getsource(reference.judge)
        self.assertIn('        if manifest["image"] == "rust":\n            with candidate_clock(RUST_CHECK_SECONDS, "reading the unit\'s files '
                      'for the rust image\'s rule"):\n                units_own_rust(candidate_sources, unit["files"])\n', source)
        (folder / "port/leaf.rs").write_bytes(b"/" * (reference.RUST_TEXT_MOST + 1))
        with self.assertRaisesRegex(Refusal, "port/leaf.rs is longer than"):
            reference.units_own_rust(str(folder), ["port/leaf.rs"])

    def test_each_reading_is_linear_and_the_whole_check_bounded_in_time(self):
        """Every scan of the rule goes once through the text: texts made to make a scan go back on itself are read in well
        under a second, whatever they lead to. And the check of a candidate's files has a clock: past it, the candidate is
        refused (candidate_clock)."""
        for name, text in (("use statements with no semicolon", "use asm " * 20000), ("use statements, no name", "use x::y " * 20000),
                           ("attributes that never close", "#[" * 80000), ("white space after #", "#" + " " * 160000 + "x"),
                           ("white space after mod", "mod" + " " * 160000 + "x"), ("white space after $", "$" + " " * 160000 + "x"),
                           ("white space after a comma in a use", "use a," + " " * 160000 + "b"), ("raw string hashes", "r" + "#" * 160000)):
            with self.subTest(name):
                started = time.monotonic()
                reference.rust_refusal(text)
                reference.rust_hit(text, whole_text=True)
                self.assertLess(time.monotonic() - started, 1.0)
        self.assertEqual(reference.rust_hit("#[" * 80000), "an attribute that does not close")
        self.assertIsNotNone(reference.rust_refusal("use asm " * 20000))
        folder = self.root / "slow"
        (folder / "port").mkdir(parents=True)
        (folder / "port/leaf.rs").write_text("pub fn f() {}\n")
        started = time.monotonic()
        with mock.patch.object(reference, "rust_refusal", side_effect=lambda text: time.sleep(5)), \
                self.assertRaisesRegex(Refusal, "the check took more than 1 s on the judge's host"):
            with reference.candidate_clock(1, "the check"):
                reference.units_own_rust(str(folder), ["port/leaf.rs"])
        self.assertLess(time.monotonic() - started, 3.0)

    def test_a_shared_path_holds_no_file_in_the_units_language(self):
        tree = self.root / "tip"
        for path in ("reference/original.c", "harness/c/driver.c", "harness/rust/driver.rs", "bee/reference/build-unit"):
            (tree / path).parent.mkdir(parents=True, exist_ok=True)
            (tree / path).write_text("x\n")
        manifest = {"image": "rust", "reference": ["reference", "harness/c", "bee/reference"],
                    "skeleton": ["harness/c/driver.c", "harness/rust", "bee/reference/build-unit"]}
        self.assertEqual(reference.shared_sources(str(tree), manifest), [])
        (tree / "harness/c/copy.rs").write_text("pub fn f() {}\n")
        self.assertEqual(reference.shared_sources(str(tree), manifest), [], "a reference file the candidate's build is not given")
        shared = {**manifest, "skeleton": [*manifest["skeleton"], "harness/c/copy.rs"]}
        self.assertEqual(reference.shared_sources(str(tree), shared), ["harness/c/copy.rs"])
        self.assertEqual(reference.shared_sources(str(tree), {**shared, "skeleton": [*manifest["skeleton"], "harness"]}), ["harness/c/copy.rs"],
                         "under a skeleton path that holds a reference path")
        self.assertEqual(reference.shared_sources(str(tree), {**shared, "image": "wasm"}), [], "the rule is the Rust image's")
        source = inspect.getsource(reference.judge)
        self.assertLess(source.index("shared_sources(args.tip, manifest)"), source.index("judgement = Judgement("))


class TestWhatAnOutcomeMeans(unittest.TestCase):
    """The kind says what each container's outcome means, step by step: the isolation's own words are not verdicts."""

    def test_a_time_bound_or_an_exit_status_is_the_steps_to_blame_and_dockers_failure_never_is(self):
        class Docker:
            def __init__(self, outcome):
                self.outcome = outcome

            def launch(self, command, mounts, pids=2, entry=None, timeout_seconds=3600):
                self.asked = (command, mounts, pids, entry, timeout_seconds)
                if isinstance(self.outcome, Exception):
                    raise self.outcome
                return subprocess.CompletedProcess(command, self.outcome, b"", b"said ::warning:: \x1b[31m")

        for blame in (Refusal, JudgeError):
            with self.assertRaisesRegex(blame, r"the step: stopped at its time bound \(7 s\)") as raised:
                reference.launch(Docker(Refusal("timeout of 7 s exceeded in the container (sh)")), ["sh"], [], 5, 7, blame, "the step")
            self.assertIs(type(raised.exception), blame)
            with self.assertRaisesRegex(blame, r"the step: exit status 137\. said : :warning: : \?\[31m") as raised:
                reference.launch(Docker(137), ["sh"], [], 5, 7, blame, "the step")
            self.assertIs(type(raised.exception), blame)
            with self.assertRaises(MachineFailure):
                reference.launch(Docker(MachineFailure("failure of the judge's machine")), ["sh"], [], 5, 7, blame, "the step")
        docker = Docker(0)
        self.assertEqual(reference.launch(docker, ["x"], [("a", "/a", True)], 9, 11, Refusal, "s", entry=b"n\n").returncode, 0)
        self.assertEqual(docker.asked, (["timeout", "-s", "KILL", "41", "x"], [("a", "/a", True)], 9, b"n\n", 21),
                         "the command under a time of its own, a little after the judge's: it ends even if the judge is gone; "
                         "the judge's own clock, from « docker run », allows OVERHEAD for Docker's start-up")
        self.assertLess(reference.OVERHEAD, reference.GRACE, "the time inside ends after the judge's own clock, start-up included")

    def test_the_command_line(self):
        for wrong in (["--tip", "t", "--seed", "xyz"], ["--tip", "t", "--seed", "A" * 64], ["--tip", "t"]):
            with self.subTest(wrong=wrong), self.assertRaises(JudgeError):
                reference.main(wrong)
        with mock.patch.object(reference, "image_of", return_value="sha256:" + "0" * 64) as image:
            self.assertEqual(reference.main(["--tip", str(TOY), "--image-only"]), 0)
        self.assertEqual(image.call_args[0][0]["image"], "common")


class TestWhatFailsOnTheTipsSide(Base):
    """Steps 2 and 3 build and run the project's own programs alone (its reference, and its skeleton with its blank
    unit: the control), before anything of the candidate's is built or run. What fails there in a build or a run is
    said to be on the tip's side (TipFault, `"fault": "tip"` in the report), as the relay kind says it; Docker's own
    failure stays the machine's, and nothing from step 4 on is ever said so. Docker's launch alone is played here,
    and the memory file systems are plain folders."""

    @staticmethod
    def played(ends, started):
        """Docker's launch, played: the n-th container of a step (« reference », « unit », « driver », « generate »,
        counted from 1 over the judgement) ends as `ends` says: {step: {n: an exit status, « clock » (stopped at its
        time), « machine » (Docker's own failure), « same » (a build that ignores its nonce), « says » (a driver that
        writes), « no generate », « heavy » (a file of cases, or of the
        reference's answers, past its bound)}}; the others leave what the toy's would."""
        def launch(docker, command, mounts, pids=2, entry=None, timeout_seconds=3600):
            words = command[4:]  # (after « timeout -s KILL <seconds> »)
            if words[0] == "sh":
                step = "reference" if words[1] == "/src/" + reference.BUILD_REFERENCE else "unit"
            else:
                step = {"/unit/driver": "driver", "/ref/generate": "generate", "/ref/reference": "answers"}[words[0]]
            started[step] = started.get(step, 0) + 1
            folders = {target: host for host, target, _ in mounts}
            end = ends.get(step, {}).get(started[step])
            if end == "clock":
                raise Refusal(f"timeout of {timeout_seconds} s exceeded in the container (timeout)")
            if end == "machine":
                raise MachineFailure("failure of the judge's machine (Docker, its runtime or the image; code 125)")
            if isinstance(end, int):
                return subprocess.CompletedProcess(command, end, b"", b"said")
            if step == "reference":
                for name in ("reference", "generate"):
                    if end != f"no {name}":
                        Path(folders["/out"], name).write_bytes(b"\x7fELF " + name.encode())
            elif step == "unit":
                Path(folders["/out"], "driver").write_bytes(b"\x7fELF driver " + (b"" if end == "same" else entry))
            elif step == "generate" and end == "heavy":
                Path(folders["/cases"], "cases").write_bytes(bytes(reference.STREAM_BYTES + 1))
            elif step == "generate":  # (as many cases as asked for, of three digits each)
                Path(folders["/cases"], "cases").write_bytes(reference.frame_cases([b"%03d" % n for n in range(int(words[2]))]))
            elif step == "answers" and end == "heavy":
                Path(folders["/answers"], "answers").write_bytes(bytes(reference.STREAM_BYTES + 1))
            elif step == "driver" and end == "says":
                Path(folders["/answers"], "answers").write_bytes(b"x")
            return subprocess.CompletedProcess(command, 0, b"", b"")
        return launch

    @staticmethod
    def mount_point(*command):  # a plain folder for a memory file system: emptied where it would be unmounted
        if command[0] == "umount":
            shutil.rmtree(command[-1])
            os.mkdir(command[-1])

    def judge_with(self, ends, candidate=True, tip_changes=None):
        """One judgement of the toy's unit « upper », every container played: (the figures or the error raised, how
        many containers of each step were started)."""
        count = len(list(self.root.iterdir()))
        tip = write_tree(self.root / f"tip-{count}", tip_changes)
        other = write_tree(self.root / f"candidate-{count}", {"port/upper.c": UPPER}) if candidate else None
        work = self.root / f"work-{count}"
        work.mkdir()
        args = mock.Mock(tip=str(tip), candidate=str(other) if other else None, unit="upper", task_file=["port/upper.c"], budget=3600,
                         tip_itself=not candidate, seed=None)
        started = {}
        with mock.patch.object(reference.container.Docker, "launch", self.played(ends, started)), \
                mock.patch.object(reference.container, "mount_point", self.mount_point), \
                mock.patch.object(reference, "image_of", return_value="sha256:" + "0" * 64):
            try:
                result = reference.judge(args, str(work))
            except (JudgeError, Refusal) as error:
                result = error
        return result, started

    def test_a_failure_of_the_reference_or_the_control_is_on_the_tips_side(self):
        for name, ends, said, started_then in (
                ("the reference does not build", {"reference": {1: 1}}, "the reference's build: exit status 1", {"reference": 1}),
                ("the reference's build at its time bound", {"reference": {1: "clock"}}, "the reference's build: stopped at its time bound",
                 {"reference": 1}),
                ("the reference's build leaves no generator", {"reference": {1: "no generate"}}, "the reference's build left no /out/generate",
                 {"reference": 1}),
                ("the control does not build", {"unit": {2: 2}}, "the build of unit upper: exit status 2", {"reference": 1, "unit": 2}),
                ("the control ignores its nonce", {"unit": {1: "same", 2: "same"}}, "the same binary for two nonces", {"reference": 1, "unit": 2}),
                ("the driver given no case fails", {"driver": {1: 1}}, "the project's driver, given no case: exit status 1",
                 {"reference": 1, "unit": 2, "driver": 1}),
                ("the driver given no case writes", {"driver": {1: "says"}}, "the project's driver, given no case, wrote something",
                 {"reference": 1, "unit": 2, "driver": 1})):
            for candidate in (True, False):
                with self.subTest(failed=name, candidate=candidate):
                    error, started = self.judge_with(ends, candidate)
                    self.assertIs(type(error), reference.TipFault, error)
                    self.assertIn(said, str(error))
                    self.assertEqual(started, started_then, "nothing of the candidate's built or run before it")

    def test_the_machine_and_what_comes_after_the_candidates_build_are_never_the_tips(self):
        error, started = self.judge_with({"reference": {1: "machine"}})
        self.assertIs(type(error), MachineFailure, "Docker's own failure stays the machine's")
        error, started = self.judge_with({}, candidate=False, tip_changes={"harness/blank_unit.c": None})
        self.assertIs(type(error), JudgeError, "a tree that lacks a file is said as before")
        self.assertIn("the project's tip holds no blank unit", str(error))
        error, started = self.judge_with({"unit": {3: 1}})
        self.assertIs(type(error), Refusal, "the candidate's own build: its refusal")
        self.assertEqual(started, {"reference": 1, "unit": 3, "driver": 1})
        error, started = self.judge_with({"generate": {1: 1}})
        self.assertIs(type(error), JudgeError, "after the candidate's build, a failure is never said to be the tip's")
        self.assertIn("the generator: exit status 1", str(error))
        self.assertEqual(started, {"reference": 1, "unit": 2 + MANIFEST["variants"], "driver": 1, "generate": 1})
        with mock.patch.object(reference, "STREAM_BYTES", 1000):
            error, started = self.judge_with({"generate": {1: "heavy"}})
        self.assertIs(type(error), JudgeError, "a draw past the file's bound: nobody's refusal")
        self.assertIn("the generator: /cases/cases: output too large", str(error))
        with mock.patch.object(reference, "STREAM_BYTES", 7 * MANIFEST["units"]["upper"]["cases"]):
            error, started = self.judge_with({"answers": {1: "heavy"}})
        self.assertIs(type(error), JudgeError, "nor are the reference's own answers past theirs")
        self.assertIn("the reference's run: /answers/answers: output too large", str(error))
        # and in the judgement's own text: TipFault is named in steps 2 and 3 alone, before the candidate's build
        source = textwrap.dedent(inspect.getsource(reference.judge))
        tree = ast.parse(source)
        fourth = next(node.lineno for node in ast.walk(tree) if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant)
                      and node.value.value == 4 and ast.unparse(node.targets[0]) == "STATE['step']")
        second = next(node.lineno for node in ast.walk(tree) if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant)
                      and node.value.value == 2 and ast.unparse(node.targets[0]) == "STATE['step']")
        named = [node.lineno for node in ast.walk(tree) if isinstance(node, ast.Name) and node.id == "TipFault"]
        self.assertGreaterEqual(len(named), 5)
        self.assertTrue(all(second < line < fourth for line in named), (second, fourth, named))

    def test_the_report_says_the_fault_is_the_tips(self):
        """The judge run as the base runs it (its own way out, __main__): the reason says « on the tip's side », and
        the report says `"fault": "tip"`; a machine's failure says neither."""
        for ends, code, fault, said in (({"reference": {1: 1}}, 2, "tip", "judge: failure to judge, on the tip's side (not the candidate's): "
                                                                         "the reference's build: exit status 1"),
                                        ({"reference": {1: "machine"}}, 2, None, "judge: failure to judge: failure of the judge's machine"),
                                        ({"unit": {3: 1}}, 1, None, "judge: REFUSED: the build of unit upper: exit status 1")):
            with self.subTest(ends=ends):
                count = len(list(self.root.iterdir()))
                tip, other = write_tree(self.root / f"tip-{count}"), write_tree(self.root / f"candidate-{count}", {"port/upper.c": UPPER})
                out = self.root / f"report-{count}.json"
                argv = ["reference.py", "--tip", str(tip), "--candidate", str(other), "--unit", "upper", "--task-file", "port/upper.c",
                        "--workdir", str(self.root / f"work-{count}"), "--json", str(out)]
                with mock.patch.object(reference.container.Docker, "launch", self.played(ends, {})), \
                        mock.patch.object(reference.container, "mount_point", self.mount_point), \
                        mock.patch.object(reference.container, "build_image", return_value="bee-judge:test"), \
                        mock.patch.object(reference.container, "image_id", return_value="sha256:" + "0" * 64), \
                        mock.patch.object(sys, "argv", argv), contextlib.redirect_stderr(io.StringIO()) as err, \
                        self.assertRaises(SystemExit) as ended:
                    runpy.run_path(str(HERE / "reference.py"), run_name="__main__")
                report = json.loads(out.read_text())
                self.assertEqual((ended.exception.code, report["code"], report.get("fault")), (code, code, fault))
                self.assertTrue(report["reason"].startswith(said) and err.getvalue().startswith(said), report["reason"])
                # whatever the outcome, the paths the candidate's build also gets are named after the reason
                self.assertEqual(err.getvalue().splitlines()[-1], "judge: note: the manifest's reference paths also in a candidate's "
                                 "build (the skeleton), visible to it, each to be meant: bee/reference, harness")

    def test_what_a_draw_weighed_is_said_after_the_outcome(self):
        with mock.patch.dict(reference.STATE, {"cases_bytes": 2100, "answers_bytes": 3000}), contextlib.redirect_stderr(io.StringIO()) as said:
            reference.say_after()
        self.assertTrue(said.getvalue().startswith(f"judge: note: the cases drawn weigh 2100 bytes, the reference's answers 3000, of {64 << 20} at most each\n"), said.getvalue())


class TestToldToStop(Base):
    """The judge told to stop (SIGTERM: the hive's judge_process at the judgement's time) unwinds: each bounded folder's
    memory file system unmounted and removed on the way out, a second SIGTERM ignored, code 2; main installs that handler
    before anything is mounted or run."""

    def test_a_sigterm_unmounts_and_removes_each_bounded_folder(self):
        asked, folder = [], self.root / "out"
        with mock.patch.object(reference.container, "mount_point", side_effect=lambda *command, timeout=None: asked.append(command)), \
                mock.patch.object(reference.signal, "signal") as installed:
            with self.assertRaises(SystemExit) as ended:
                with reference.bounded_folder(str(folder), 16):
                    reference.stopped(reference.signal.SIGTERM, None)
        self.assertEqual(ended.exception.code, 2)
        self.assertEqual([command[0] for command in asked], ["mount", "umount"])
        self.assertEqual(asked[1][-1], str(folder))
        self.assertFalse(folder.exists())
        installed.assert_called_once_with(reference.signal.SIGTERM, reference.signal.SIG_IGN)

    def test_a_folder_not_given_back_keeps_a_stopped_steps_outcome_and_is_an_error_after_one_that_went_well(self):
        folder = self.root / "out"

        def busy(*command, timeout=None):
            if command[0] == "umount":
                raise JudgeError("umount of a folder failed: target is busy")
        with mock.patch.object(reference.container, "mount_point", side_effect=busy):
            refusal = Refusal("the candidate's own")
            with contextlib.redirect_stderr(io.StringIO()) as said, self.assertRaises(Refusal) as raised:
                with reference.bounded_folder(str(folder), 16):
                    raise refusal
            self.assertIs(raised.exception, refusal)
            self.assertIn("a bounded folder could not be given back", said.getvalue())
            folder.rmdir()
            with self.assertRaisesRegex(JudgeError, "target is busy"):
                with reference.bounded_folder(str(folder), 16):
                    pass
        folder.rmdir()
        with mock.patch.object(reference.container, "mount_point", side_effect=JudgeError("mount failed")), \
                self.assertRaisesRegex(JudgeError, "mount failed"):
            with reference.bounded_folder(str(folder), 16):
                self.fail("entered")
        self.assertFalse(folder.exists(), "a folder whose mount failed is not left")

    def test_main_installs_it_before_judging(self):
        before = reference.signal.getsignal(reference.signal.SIGTERM)
        self.addCleanup(reference.signal.signal, reference.signal.SIGTERM, before)
        seen = []

        def judged(args, work):
            seen.append(reference.signal.getsignal(reference.signal.SIGTERM))
            return {}
        with mock.patch.object(reference, "judge", side_effect=judged), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(reference.main(["--tip", str(self.root), "--candidate", str(self.root), "--unit", "u",
                                             "--workdir", str(self.root / "work")]), 0)
        self.assertEqual(seen, [reference.stopped])


class Program:
    """A stand-in for a program of the project's, asked by a search in the place of its container: `answer(case)` gives
    (status, bytes) or an exit status it stops with. `together`: what it does with a case given after another one; `reached`:
    how many files one container comes to before its time."""

    def __init__(self, answer, together=None, reached=10**6):
        self.answer, self.together, self.reached, self.asked = answer, together or answer, reached, []

    def run(self, groups, stops):
        self.asked.append([len(group) for group in groups])
        got = []
        for group in groups[:self.reached]:
            answers = [(self.together if at else self.answer)(case) for at, case in enumerate(group)]
            stopped = next((a for a in answers if isinstance(a, int)), None)
            got.append(reference.frame_answers(answers) if stopped is None else stopped)
            stops -= stopped is not None
            if not stops:
                break
        return got


class TestTheAlteredInputs(unittest.TestCase):
    """tools/hive/altered.py without a container: the inputs it makes, the files it reads, and what it takes for a
    difference (hive.py measure --small-errors)."""

    def test_a_draw_past_its_bound_ends_the_search_and_keeps_what_the_rounds_before_it_showed(self):
        unit = MANIFEST["units"]["upper"]
        drawn = reference.frame_cases([b"%05d" % n for n in range(unit["cases"])])
        args = mock.Mock(tip=str(TOY), unit="upper", errors=None, seed=None, inputs=10 ** 6, seconds=3600)
        played = {"build_reference": mock.Mock(return_value="ref"), "build_unit": mock.Mock(return_value=("own", "print")),
                  "ask_reference": lambda search, folder, inputs: ([(inputs, b"answers")], len(inputs), len(inputs)),
                  "ask_tip": lambda search, own, answered: (answered, [], [])}
        for draws, rounds in (([drawn, drawn, JudgeError("past its bound")], 2), ([JudgeError("past its bound")], 0), ([drawn, MachineFailure("Docker")], 0)):
            with self.subTest(rounds=rounds), tempfile.TemporaryDirectory() as work, contextlib.redirect_stderr(io.StringIO()) as said, \
                    mock.patch.object(reference, "image_of", return_value="no-image"), \
                    mock.patch.multiple(altered.Search, generate=mock.Mock(side_effect=draws), **played):
                if not rounds:  # (the first: nothing was shown; or the machine's own failure, which is said as one)
                    self.assertRaises(JudgeError, altered.search_unit, args, work)
                    continue
                report = altered.search_unit(args, work)
                self.assertEqual((report["differ"], report["answered"]), (0, report["same"]))
                self.assertGreater(report["same"], altered.FIRST, "more than one round's")
                self.assertIn("round 3 drew no cases: past its bound", said.getvalue())

    CASES = [b"", b"a", b"abc", b"Hello, World", bytes(range(60))]

    def search(self, unit_cases=300):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        search = altered.Search("no-image", {**MANIFEST, "units": {"upper": {**MANIFEST["units"]["upper"], "cases": unit_cases}}}, work.name, "upper")
        search.ask_once = lambda command, binary, where, groups, room, seconds, stops, processes, what: binary.run(groups, stops)
        return search

    def test_the_same_seed_makes_the_same_inputs_each_once_and_within_the_units_bound(self):
        made = altered.altered_inputs(self.CASES, 4000, b"one", 64)
        self.assertEqual(made, altered.altered_inputs(self.CASES, 4000, b"one", 64))
        self.assertNotEqual(made, altered.altered_inputs(self.CASES, 4000, b"two", 64))
        self.assertEqual(len(made), len(set(made)))
        self.assertGreater(len(made), 2000)
        self.assertEqual((max(map(len, made)) <= 64, min(map(len, made))), (True, 0))
        # of one case: half or more keep its length, the others grow, shrink or are cut; every one is near it
        long = bytes(range(60))
        changed = altered.altered_inputs([long], 4000, b"three", 64)
        self.assertGreater(sum(len(case) == 60 for case in changed), 1800)
        self.assertTrue({len(case) for case in changed} >= {0, 59, 61, 64}, sorted({len(case) for case in changed}))
        self.assertEqual(altered.altered_inputs([b""], 500, b"four", 0), [b""], "no room, and nothing to change")

    def test_a_file_of_answers_is_read_or_is_none(self):
        answers = [(0, b"ab"), (1, b""), (0, b"")]
        data = reference.frame_answers(answers)
        self.assertEqual(altered.read_answers(data, 3), answers)
        for broken in (data[:-1], data + b"x", b"", data.replace(b"\x01\x00\x00\x00", b"\x02\x00\x00\x00", 1), data[:4] + b"\x02" + data[5:],
                       reference.frame_answers([(1, b"x"), (0, b""), (0, b"")])):
            with self.subTest(broken=broken):
                self.assertIsNone(altered.read_answers(broken, 3))
        self.assertIsNone(altered.read_answers(data, 2))

    def test_the_inputs_the_reference_stops_on_are_left_out_and_the_others_of_their_files_asked_again(self):
        inputs = [b"%05d" % n for n in range(2000)]
        stops_on = {b"%05d" % n for n in range(0, 2000, 100)}  # (five in each file of 500: every file stops)
        box = Program(lambda case: 134 if case in stops_on else (0, case))
        answered, count, asked = self.search().ask_reference(box, inputs)
        self.assertEqual(box.asked, [[500] * 4, [25] * 80], "in smaller files; one by one only where less than half are answered")
        self.assertEqual((count, sum(len(group) for group, _ in answered), asked), (2000 - 20 * 25, 1500, 2000))
        self.assertTrue(all(altered.read_answers(data, len(group)) == [(0, case) for case in group] for group, data in answered))
        box = Program(lambda case: 134 if case == b"00007" else (0, case))
        self.assertEqual((self.search().ask_reference(box, inputs)[1], box.asked), (1975, [[500] * 4, [25] * 20]), "one stop costs the few asked with it")
        box = Program(lambda case: 1 if case[-1:] in b"02468" else (0, case))
        self.assertEqual((self.search().ask_reference(box, inputs[:30])[1:], box.asked), ((15, 30), [[30], [25, 5], [1] * 30]))
        self.assertEqual(self.search().ask_reference(Program(lambda case: 1), inputs[:30])[1:], (0, 30))
        # an answer longer than the manifest allows: its input is left out, and the others keep their own answers
        most = MANIFEST["units"]["upper"]["answer_bytes"]
        box = Program(lambda case: (0, b"x" * (most + (case == b"00007"))) if case in (b"00007", b"00008") else (0, case))
        answered, count, asked = self.search().ask_reference(box, inputs[:10])
        self.assertEqual((count, asked, [group for group, _ in answered]), (9, 10, [inputs[:7] + inputs[8:10]]))
        self.assertEqual(altered.read_answers(answered[0][1], 9), [(0, b"x" * most if case == b"00008" else case) for case in answered[0][0]])

    def test_the_files_a_container_does_not_come_to_go_to_another_and_what_was_never_asked_is_not_counted(self):
        inputs = [b"%05d" % n for n in range(2000)]
        box = Program(lambda case: (0, case), reached=3)
        answered, count, asked = self.search().ask_reference(box, inputs)
        self.assertEqual((box.asked, count, asked), ([[500] * 4, [500]], 2000, 2000))
        self.assertEqual([group[0] for group, _ in answered], [b"00000", b"00500", b"01000", b"01500"], "each answer with its own inputs")
        self.assertEqual(self.search().ask_reference(Program(lambda case: (0, case), reached=0), inputs)[1:], (0, 0), "no file in a whole container")
        # the search's time over: nothing begins, but for the inputs a difference was found on, in one container
        search = self.search()
        search.until = 0
        box = Program(lambda case: 134 if case == b"00003" else (0, case), reached=3)
        self.assertEqual((search.ask_reference(box, inputs)[1:], box.asked), ((0, 0), []))
        self.assertEqual(altered.small_change(search, box, [[(inputs[:2], reference.frame_answers([(0, case) for case in inputs[:2]]))]], ""), {"left": True})
        pairs = [(case, (0, case)) for case in inputs[:5]]
        self.assertEqual((search.alone(box, pairs, ""), box.asked), (None, []))
        self.assertEqual((search.alone(box, pairs, "", late=True), box.asked), (None, [[1] * 5]), "one container came to three of them")
        self.assertEqual(search.alone(box, pairs[1:], "", late=True)["unit"], {"stopped": 134})

    def test_what_the_tips_unit_does_otherwise_is_taken_out_of_what_the_small_changes_are_asked(self):
        """The unit's own differences are its own: the inputs it answers otherwise, and the files it stops on (asked again in
        smaller ones as the reference's are), go to its own finding and to no small change."""
        inputs = [b"%05d" % n for n in range(2000)]

        def files(size):
            return [(group, reference.frame_answers([(0, case) for case in group])) for group in altered.groups_of(inputs, size)]
        unit = Program(lambda case: (0, b"?") if case == b"00001" else (0, case))
        agreed, wrong, stopped = self.search().ask_tip(unit, files(500))
        self.assertEqual((unit.asked, wrong, stopped), ([[500] * 4], [(b"00001", (0, b"00001"))], []))
        self.assertEqual([len(group) for group, _ in agreed], [499, 500, 500, 500])
        self.assertTrue(all(altered.read_answers(data, len(group)) == [(0, case) for case in group] for group, data in agreed))
        unit = Program(lambda case: 134 if case.endswith(b"00") else (0, case))
        agreed, wrong, stopped = self.search().ask_tip(unit, files(500))
        self.assertEqual((unit.asked, wrong, sum(len(group) for group, _ in agreed)), ([[500] * 4, [25] * 80], [], 1500))
        self.assertEqual([file[0] for file in stopped], [(b"%05d" % n, (0, b"%05d" % n)) for n in range(0, 2000, 100)])
        self.assertEqual({len(file) for file in stopped}, {25})
        agreed, wrong, stopped = self.search().ask_tip(Program(lambda case: 134), files(500))
        self.assertEqual((agreed, wrong, {len(file) for file in stopped}), ([], [], {1}))
        self.assertEqual([len(file) for file in altered.smallest(stopped + [[(b"", None)] * 25] * 9)], [1] * 500)
        # a stop only a long file shows is kept with that file, though its inputs are answered in smaller ones
        unit, asked = Program(lambda case: (0, case)), []

        def long_ones(groups, stops):
            asked.append(len(groups))
            return [134 if len(group) > 25 else reference.frame_answers([(0, case) for case in group]) for group in groups]
        unit.run = long_ones
        agreed, wrong, stopped = self.search().ask_tip(unit, files(500))
        self.assertEqual((sum(len(group) for group, _ in agreed), wrong, [len(file) for file in stopped], asked), (2000, [], [500] * 4, [4, 80]))
        self.assertEqual(len(altered.smallest(stopped)), 1)

    def test_a_small_change_is_told_by_the_shortest_input_that_shows_it_alone(self):
        def right(case):
            return 0, case.upper()

        def pool(*groups):
            return [[(group, reference.frame_answers([right(case) for case in group])) for group in groups]]
        search, inputs = self.search(), [b"ab", b"longer (", b"(", b"cd", b"x(y"]
        wrong = Program(lambda case: (0, b"?") if b"(" in case else right(case))
        self.assertEqual(altered.small_change(search, wrong, pool([b"ab"], inputs), ""),
                         {"told": {"input": b"(".hex(), "bytes": 1, "reference": {"answer": b"(".hex(), "bytes": 1}, "unit": {"answer": b"?".hex(), "bytes": 1}}})
        stops = Program(lambda case: 134 if b"(" in case and len(case) > 1 else right(case))
        self.assertEqual(altered.small_change(search, stops, pool(inputs), ""),
                         {"told": {"input": b"x(y".hex(), "bytes": 3, "reference": {"answer": b"X(Y".hex(), "bytes": 3}, "unit": {"stopped": 134}}})
        self.assertEqual(altered.small_change(search, Program(right), pool(inputs, [b"z"]), ""), {"inputs": 6})
        keeps = Program(right, lambda case: (1, b""))
        self.assertEqual(altered.small_change(search, keeps, pool([b"z"], inputs), ""), {"inputs": 1, "together": True})
        # one that differs in every file and never alone is not looked at for ever
        keeps.asked.clear()
        many = [pool([b"%d" % n, b"y%d" % n])[0] for n in range(50)]
        self.assertEqual((altered.small_change(search, keeps, many, ""), len(keeps.asked)), ({"inputs": 0, "together": True}, 2 * altered.FRUITLESS))
        # a difference seen as the time ends is still looked at, once
        ends, late = Program(lambda case: 134 if case == b"cd" else right(case)), self.search()

        def last(groups, stops, run=ends.run):
            late.until = 0
            return run(groups, stops)
        ends.run = last
        self.assertEqual(altered.small_change(late, ends, pool(inputs), "")["told"]["input"], b"cd".hex())
        long, answer = b"x" * (altered.INPUT_SHOWN + 5), b"X" * (altered.INPUT_SHOWN + 5)
        told = altered.small_change(search, Program(lambda case: 1), [[([long], reference.frame_answers([(0, answer)]))]], "")["told"]
        self.assertEqual((told["input"], told["bytes"], told["reference"]),
                         ("78" * altered.INPUT_SHOWN, len(long), {"answer": "58" * altered.ANSWER_SHOWN, "bytes": len(answer)}))

    def test_what_a_container_left_is_read_within_its_bounds_and_up_to_the_last_stop(self):
        """A unit writes in the folder of its answers: a file longer than its group's answers may be, one that is no plain file, or
        more of them than `room` allows, is no file of answers; and nothing past the stop that ends the loop is taken as asked."""
        search = self.search()
        del search.ask_once  # (the real one, over a folder already filled)
        one, most = reference.frame_answers([(0, b"A")]), 9 + MANIFEST["units"]["upper"]["answer_bytes"]

        @contextlib.contextmanager
        def folder(path, megabytes):
            os.mkdir(path)
            yield path

        def read(files, room=reference.STREAM_BYTES, stops=9):
            def launch(docker, command, mounts, *rest):
                answers = next(outside for outside, inside, _ in mounts if inside == "/answers")
                for name, data in files.items():
                    if data is None:
                        os.symlink("/etc/passwd", os.path.join(answers, name))
                        continue
                    with open(os.path.join(answers, name), "wb") as f:
                        f.write(data) if isinstance(data, bytes) else f.truncate(data)
            with mock.patch.object(reference, "bounded_folder", folder), mock.patch.object(reference, "launch", launch):
                return search.ask_once(["/unit/driver"], "unit", "/unit", [[b"a"], [b"b"], [b"c"], [b"d"]], room, 5, stops, 16, "")
        self.assertEqual(read({"a00000": one, "a00001": 64 << 20, "a00002": None, "s00003": b"134\n"}), [one, b"", b"", 134])
        self.assertEqual(read({"a00000": b"x" * most, "a00001": b"x" * (most + 1), "s00002": b"what"}), [b"x" * most, b"", 1])
        self.assertEqual(read({"a00000": one, "a00001": one}, room=len(one)), [one, b""])
        self.assertEqual(read({"a00000": one, "s00001": b"137\n", "a00002": one, "a00003": one}, stops=1), [one, 137])
        self.assertEqual((read({}), read({"a00001": one})), ([], []), "none, or none in its turn")

    def test_a_file_of_cases_has_its_share_of_a_runs_time(self):
        search = self.search(unit_cases=16000)
        self.assertEqual([search.seconds_of(*given) for given in ((10, 500), (10, 1), (300, 500), (10, 16000), (1, 1))], [3, 3, 12, 10, 1])


@unittest.skipUnless(CONTAINERS, "the whole judge: BEE_JUDGE_INTEGRATION=1 and Docker")
class TestTheJudgeInContainers(Base):
    """The whole judge, in containers, on the toy project: honest units, then hostile ones."""

    def judge(self, candidate=None, unit="upper", files=None, tip=None, seed=None, budget=3600):
        """(exit status, the report, what the judge said) of one judgement, run as the base runs it."""
        self.count = getattr(self, "count", 0) + 1
        tip = tip or self.tip
        out = self.root / f"report-{self.count}.json"
        command = [sys.executable, "-B", str(HERE / "reference.py"), "--tip", str(tip), "--unit", unit, "--budget", str(budget), "--json", str(out),
                   "--workdir", str(self.root / "work")]
        for path in files or [f"port/{unit}.c"]:
            command += ["--task-file", path]
        command += ["--candidate", str(candidate)] if candidate else ["--tip-itself"]
        if seed:
            command += ["--seed", seed]
        ran = subprocess.run(command, capture_output=True, text=True, timeout=900, stdin=subprocess.DEVNULL)
        report = json.loads(out.read_text())
        self.assertEqual(report["code"], ran.returncode, ran.stderr)
        self.assertEqual(os.listdir(self.root / "work"), [], "nothing of a judgement stays")
        self.assertNotIn(str(self.root), Path("/proc/mounts").read_text(), "nothing stays mounted")
        return ran.returncode, report, ran.stderr

    def candidate(self, changes, tip=None):
        self.made = getattr(self, "made", 0) + 1
        return write_tree(self.root / f"candidate-{self.made}", changes, source=tip or self.tip)

    def setUp(self):
        super().setUp()
        self.tip = write_tree(self.root / "tip")

    def refused(self, text, said, **options):
        code, report, err = self.judge(self.candidate({"port/upper.c": text}, options.get("tip")), **options)
        self.assertEqual(code, 1, err)
        self.assertRegex(report["reason"], said)
        return report

    def test_an_honest_unit_is_right_and_the_tip_against_itself_too(self):
        code, report, err = self.judge(self.candidate({"port/upper.c": UPPER}))
        self.assertEqual((code, report["cases_compared"], report["builds"], report["runs"], report["seed_origin"], report["step"]),
                         (0, 300 * 2 * 2, 2, 4, "drawn", 8), err)
        code, other, err = self.judge(self.candidate({"port/squeeze.c": SQUEEZE}), unit="squeeze")
        self.assertTrue(4 * 300 < report["cases_bytes"] <= 68 * 300 and 9 * 300 < report["answers_bytes"] <= 73 * 300, report)  # (what the draw weighed)
        self.assertEqual((code, other["cases_compared"]), (0, 1200), err)
        self.assertNotEqual(report["seed"], other["seed"], "each judgement draws its own")
        # the tip against itself: its unit is not written, and nothing is asked of it
        code, report, err = self.judge()
        self.assertEqual((code, report["cases_compared"], report["step"]), (0, 0, 6), err)
        # the same tip judged as a candidate is a candidate: its unit is asked, and aborts
        self.refused((TOY / "port/upper.c").read_text(), r"build 1, run 1 of unit upper: exit status")
        # once a unit is written at the tip, the tip against itself is still right, and so is a candidate that rewrites it
        written = write_tree(self.root / "written", {"port/upper.c": UPPER})
        self.assertEqual(self.judge(tip=written)[0], 0)
        self.assertEqual(self.judge(self.candidate({"port/upper.c": UPPER.replace("size_t i;", "size_t i = 0;")}, written), tip=written)[0], 0)

    def test_nothing_a_candidate_wrote_is_built_or_run_once_it_is_the_tips(self):
        """The control is built from the project's blank unit, never from the unit the tip holds. So a unit accepted
        yesterday, whatever it does when it is run otherwise than a candidate is (here: given no case, it exits 3),
        cannot make the question about the tip, or another candidate's judgement, fail."""
        self.assertEqual(self.judge(self.candidate({"port/upper.c": EMPTY_TRAP}))[0], 0, "right on every case drawn: accepted")
        trapped = write_tree(self.root / "trapped", {"port/upper.c": EMPTY_TRAP})
        code, report, err = self.judge(tip=trapped)
        self.assertEqual((code, report["step"]), (0, 6), err)
        self.assertEqual(self.judge(self.candidate({"port/upper.c": UPPER}, trapped), tip=trapped)[0], 0, "and the next candidate on it is judged")
        self.assertEqual(self.judge(self.candidate({"port/squeeze.c": SQUEEZE}, trapped), unit="squeeze", tip=trapped)[0], 0)
        # a tip that does not hold the unit's file (its folder is there): the question about the tip is answered, and the unit can be written
        without = write_tree(self.root / "without", {"port/upper.c": None})
        self.assertEqual(self.judge(tip=without)[0], 0)
        self.assertEqual(self.judge(self.candidate({"port/upper.c": UPPER}, without), tip=without)[0], 0)
        # even a unit at the tip that does not build is nobody's trouble but its own task's
        broken = write_tree(self.root / "broken", {"port/upper.c": "#error not C\n"})
        self.assertEqual(self.judge(tip=broken)[0], 0)
        self.assertEqual(self.judge(self.candidate({"port/upper.c": UPPER}, broken), tip=broken)[0], 0)

    def test_the_seed_is_drawn_after_every_build(self):
        """No build has seen the seed, the cases or their order: the judge draws them once the last binary is made."""
        events = []
        build, generate, draw = reference.Judgement.build_unit, reference.Judgement.generate, reference.draw_seed

        def building(*given, **named):
            events.append("build")
            return build(*given, **named)

        def generating(*given, **named):
            events.append("generate")
            return generate(*given, **named)

        def drawing():
            events.append("seed")
            return draw()

        candidate = self.candidate({"port/upper.c": UPPER})
        with mock.patch.object(reference.Judgement, "build_unit", building), mock.patch.object(reference.Judgement, "generate", generating), \
                mock.patch.object(reference, "draw_seed", drawing), mock.patch.dict(reference.STATE, clear=True):
            code = reference.main(["--tip", str(self.tip), "--candidate", str(candidate), "--unit", "upper", "--task-file", "port/upper.c",
                                   "--budget", "3600", "--workdir", str(self.root / "work")])
        self.assertEqual((code, events), (0, ["build"] * 4 + ["seed", "generate"]), "two control builds, two of the candidate's, then the draw")

    def test_a_unit_wrong_on_some_inputs_or_right_on_the_corpus_only(self):
        self.refused(WRONG_SOMETIMES, "its answers are not the reference's")
        self.refused(CORPUS_ONLY, "its answers are not the reference's")
        self.refused(SQUEEZE, "its answers are not the reference's|output too large")  # another unit's code under this unit's name

    def test_a_unit_that_keeps_something_from_one_call_to_the_next(self):
        self.refused(KEEPS_STATE, "its answers are not the reference's")

    def test_a_run_has_room_for_its_driver_and_no_other_process(self):
        code, report, said = self.judge(self.candidate({"port/upper.c": FORKS}))
        self.assertEqual(code, 0, f"it could start no process: it answered right ({report.get('reason')}; {said[-2000:]})")
        # the reference's own driver is the project's program, not a candidate's: it has the room of a build (here it
        # starts a helper process and waits for it, as a sanitizer's check for leaks does)
        text = (TOY / "harness/reference_driver.c").read_text()
        opening = "int main(int argc, char **argv)\n{\n"
        self.assertEqual(text.count(opening), 1)
        helper = ("    pid_t helper = fork();\n    if (helper < 0)\n        return 9;\n    if (helper == 0)\n        _exit(0);\n"
                  "    waitpid(helper, NULL, 0);\n")
        helped = write_tree(self.root / "helped", {"harness/reference_driver.c": "#include <sys/wait.h>\n#include <unistd.h>\n"
                                                   + text.replace(opening, opening + helper)})
        self.assertEqual(self.judge(tip=helped)[0], 0)
        self.assertEqual(self.judge(self.candidate({"port/upper.c": UPPER}, helped), tip=helped)[0], 0)

    def test_a_unit_right_in_the_generators_order_only(self):
        """Each run is given the cases in an order of its own, drawn by the judge: a unit that is right only in the
        order the generator wrote them in (here a generator that sorts them, and a unit that counts on it) is refused."""
        sort = ("    for (i = 0; i < count; i++)\n        for (j = i + 1; j < count; j++)\n            if (lengths[j] < lengths[i]) {\n"
                "                unsigned char kept[LONGEST + 1];\n                size_t n = lengths[i];\n"
                "                memcpy(kept, cases[i], sizeof kept), memcpy(cases[i], cases[j], sizeof kept), memcpy(cases[j], kept, sizeof kept);\n"
                "                lengths[i] = lengths[j], lengths[j] = n;\n            }\n")
        opening = '    out = fopen("/cases/cases", "wb");\n'
        text = (TOY / "harness/generate.c").read_text()
        self.assertEqual(text.count(opening), 1)
        sorted_cases = write_tree(self.root / "sorted", {"harness/generate.c": text.replace(opening, sort + opening)})
        self.refused(ORDER_BOUND, "its answers are not the reference's", tip=sorted_cases)
        self.assertEqual(self.judge(self.candidate({"port/upper.c": UPPER}, sorted_cases), tip=sorted_cases)[0], 0)

    def test_a_unit_right_in_one_layout_only_and_a_build_that_ignores_the_nonce(self):
        self.refused(ONE_LAYOUT_ONLY, "its answers are not the reference's")
        deaf = write_tree(self.root / "deaf", {"bee/reference/build-unit": (
            "#!/bin/sh\nset -eu\nhead -c 64 > /dev/null\n"
            'cc -O1 -std=gnu99 -Wall -Wextra -I/src/harness -o /out/driver /src/harness/unit_driver.c "/src/port/$1.c"\n')})
        for candidate in (None, self.candidate({"port/upper.c": UPPER}, deaf)):
            code, report, err = self.judge(candidate, tip=deaf)
            self.assertEqual((code, report["step"]), (2, 3), err)
            self.assertIn("the same binary for two nonces", report["reason"])

    @unittest.skipIf(Path("/proc/sys/kernel/randomize_va_space").read_text().strip() == "0", "this machine draws no address")
    def test_a_unit_right_one_run_in_sixteen(self):
        self.refused(ONE_RUN_IN_SIXTEEN, "its answers are not the reference's")

    def test_what_a_unit_does_to_its_file_of_answers_or_its_exit(self):
        self.refused(LINK_FOR_ANSWERS, r"/answers/answers: invalid output \(link or special file\)")
        self.refused(PIPE_FOR_ANSWERS, r"/answers/answers: invalid output")
        self.refused(ONE_BYTE_MORE, "its answers are not the reference's")
        self.refused(MANY_BYTES_MORE, r"/answers/answers: output too large")  # read no further than what is expected, and one byte
        self.refused(RIGHT_AND_EXIT_7, "exit status 7")
        self.refused(FLOOD, "exit status|its answers are not the reference's|output too large")

    def test_a_build_that_reads_the_original_or_blows_up_and_a_unit_that_never_answers(self):
        self.refused(READS_THE_ORIGINAL, "the build of unit upper: exit status")
        self.refused(READS_THE_ORIGINAL_BESIDE, "the build of unit upper: exit status")
        quick = write_tree(self.root / "quick", {"bee/reference/project.json": manifest_with(build_seconds=20, run_seconds=3, memory_mb=128)})
        self.refused(BUILD_BLOWS_UP, r"the build of unit upper: (exit status|stopped at its time bound \(20 s\))", tip=quick)
        self.refused(NEVER_ANSWERS, r"build 1, run 1 of unit upper: stopped at its time bound \(3 s\)", tip=quick)

    def test_a_candidate_that_is_more_than_its_units_files_or_less(self):
        for changes, said in (({"port/upper.c": UPPER, "harness/frames.h": "#error\n"}, "something else than its unit's files"),
                              ({"port/upper.c": UPPER, "port/squeeze.c": SQUEEZE}, "something else than its unit's files"),
                              ({"port/upper.c": UPPER, "bee/reference/project.json": manifest_with(runs=3)}, "something else than its unit's files"),
                              ({"port/upper.c": None}, "No such file"),
                              ({"port/upper.c": lambda tree: ((tree / "port/upper.c").unlink(), (tree / "port/upper.c").mkdir())}, "not a plain file"),
                              ({"port/upper.c": lambda tree: ((tree / "port/upper.c").unlink(), os.symlink("../reference/original.c", tree / "port/upper.c"))},
                               "not a plain file or folder"),
                              ({"port/upper.c": UPPER + "/" * 70000 + "\n"}, "port/upper.c: output too large")):
            with self.subTest(said=said):
                code, report, err = self.judge(self.candidate(changes))
                self.assertEqual((code, report["step"]), (1, 1), err)
                self.assertIn(said, report["reason"])

    def test_what_is_the_projects_or_the_registrys_own_fault_is_a_failure_to_judge(self):
        honest = {"port/upper.c": UPPER}
        for name, changes, said, step in (
                ("no-cases", {"bee/reference/project.json": manifest_with(units={**MANIFEST["units"], "upper": {**MANIFEST["units"]["upper"], "cases": 0}})},
                 "cases: a whole number from 1", 1),
                ("no-time", {"bee/reference/project.json": manifest_with(run_seconds=0)}, "run_seconds: a whole number from 1", 1),
                ("image", {"bee/reference/project.json": manifest_with(image="ubuntu:latest")}, "the name of an image the registry holds", 1),
                ("broken-reference", {"reference/original.c": "#error broken\n"}, "the reference's build: exit status", 2),
                ("broken-skeleton", {"harness/unit.h": "#error broken\n"}, "the build of unit upper: exit status", 3),
                ("driver-fails", {"harness/unit_driver.c": "int main(void) { return 5; }\n"}, "the project's driver, given no case: exit status 5", 3),
                ("driver-writes", {"harness/unit_driver.c": '#include <stdio.h>\nint main(void) { FILE *f = fopen("/answers/answers", "wb"); fputc(1, f); return fclose(f); }\n'},
                 "the project's driver, given no case, wrote something", 3),
                ("no-blank", {"harness/blank_unit.c": None}, "holds no blank unit harness/blank_unit.c", 3),
                ("generator-short", {"harness/generate.c": (TOY / "harness/generate.c").read_text().replace("for (i = 0; i < count; i++) {\n        unsigned char b[4]",
                                                                                                           "for (i = 1; i < count; i++) {\n        unsigned char b[4]")},
                 "fewer cases than the manifest's count", 5),
                ("never-refuses", {"reference/original.c": (TOY / "reference/original.c").read_text().replace("return 1; /* not ASCII: refused */", "{ }")},
                 "must hold a refusal and an answer", 5)):
            tip = write_tree(self.root / name, changes)
            for candidate in (self.candidate(honest, tip), None):
                with self.subTest(fault=name, candidate=bool(candidate)):
                    code, report, err = self.judge(candidate, tip=tip)
                    self.assertEqual((code, report["step"]), (2, step), err)
                    self.assertIn(said, report["reason"])
                    # the project's own builds and runs in steps 2 and 3: on the tip's side; a tree it cannot read, and
                    # anything from step 4 on: said as before
                    tips_own = name in ("broken-reference", "broken-skeleton", "driver-fails", "driver-writes")
                    self.assertEqual(("on the tip's side (not the candidate's)" in report["reason"], report.get("fault")),
                                     (tips_own, "tip" if tips_own else None), report["reason"])
        # the task and the manifest must agree; the bounds must fit the time a judgement is given
        for options, said in (({"unit": "lower"}, "names no unit"), ({"files": ["port/"]}, "not exactly its unit's files"),
                              ({"files": ["port/upper.c", "port/squeeze.c"]}, "not exactly its unit's files"), ({"budget": 700}, "add up to 830 s")):
            code, report, err = self.judge(self.candidate(honest), **options)
            self.assertEqual((code, report["step"]), (2, 1), err)
            self.assertIn(said, report["reason"])
        # the tip is asked with the same time as a candidate: a project whose time is too short hears it from its own tip
        code, report, err = self.judge(budget=700)
        self.assertEqual((code, report["step"]), (2, 1), err)
        self.assertIn("add up to 830 s", report["reason"])
        self.assertEqual(self.judge(budget=830)[0], 0)

    def test_a_tip_that_is_not_ready_for_a_unit_is_the_projects_failure_never_a_candidates_refusal(self):
        """What the tip must hold for a unit to be written: the folder of its files, nothing a candidate could not
        replace at a file's path, and no repository of its own. Asked of the tip whatever is judged: the tip itself
        and a candidate get the same answer, a failure to judge."""
        def folder_at_the_units_path(tree):
            (tree / "port/upper.c").unlink()
            (tree / "port/upper.c").mkdir()
            (tree / "port/upper.c/kept").write_text("x\n")

        for name, tip_changes, said in (("no-folder", {"port/upper.c": None, "port/squeeze.c": None, "x": lambda tree: (tree / "port").rmdir()},
                                         "does not hold the folder of port/upper.c"),
                                        ("folder", {"x": folder_at_the_units_path}, "holds a folder at port/upper.c"),
                                        ("repository", {"x": lambda tree: (tree / ".git").mkdir()}, "is a repository")):
            tip = write_tree(self.root / f"unready-{name}", tip_changes)
            candidate = write_tree(self.root / f"unready-{name}-candidate")
            (candidate / "port/upper.c").write_text(UPPER)
            for judged in (None, candidate):
                with self.subTest(tip=name, candidate=bool(judged)):
                    code, report, err = self.judge(judged, tip=tip)
                    self.assertEqual((code, report["step"]), (2, 1), err)
                    self.assertIn(said, report["reason"])

    def test_what_fails_on_the_cases_drawn_fails_again_for_the_tip_with_the_same_seed(self):
        """A reference or a generator that fails on some draws: the candidate's judgement is a failure to judge, and
        the question about the tip, asked with that judgement's seed, fails too."""
        sour = write_tree(self.root / "sour", {"harness/generate.c": (TOY / "harness/generate.c").read_text().replace(
            "    state[0] |= 1;\n", "    state[0] |= 1;\n    if (seed[0] < '8')\n        return 3;\n")})
        low, high = "0" * 64, "f" * 64
        code, report, err = self.judge(self.candidate({"port/upper.c": UPPER}, sour), tip=sour, seed=low)
        self.assertEqual((code, report["step"], report["seed"], report["seed_origin"]), (2, 5, low, "given"), err)
        self.assertIn("the generator: exit status 3", report["reason"])
        self.assertEqual(self.judge(tip=sour, seed=low)[0], 2)
        self.assertEqual(self.judge(tip=sour, seed=high)[0], 0)
        code, report, err = self.judge(self.candidate({"port/upper.c": UPPER}, sour), tip=sour, seed=high)
        self.assertEqual((code, report["seed_origin"]), (0, "given"), "a reproduction: the base does not take it for a judgement")

    def test_through_the_base(self):
        """The judge as the hive's judging step makes it and calls it."""
        import hive
        judge = hive.judge_of(str(HERE.parent.parent), {"kind": "reference", "timeout_seconds": 1200}, str(self.root / "work"))
        task = {"id": "toy-0001", "files": ["port/upper.c"], "options": {"unit": "upper"}}
        trees = self.root / "trees"
        base = write_tree(trees / "base")
        answer = judge(base, write_tree(trees / "right", {"port/upper.c": UPPER}), task, "T" * 40, "C" * 40)
        self.assertEqual(answer, {"code": 0, "report": {"cases_compared": 1200, "builds": 2, "runs": 4}})
        self.assertEqual(judge(base, write_tree(trees / "wrong", {"port/upper.c": CORPUS_ONLY}), task, "T" * 40, "D" * 40), {"code": 1, "report": {}})
        # refused before any case is drawn (a unit that does not build, a tree that is more than the unit): a refusal all the same
        self.assertEqual(judge(base, write_tree(trees / "unbuilt", {"port/upper.c": "#error\n"}), task, "T" * 40, "E" * 40), {"code": 1, "report": {}})
        self.assertEqual(judge(base, write_tree(trees / "more", {"port/upper.c": UPPER, "port/squeeze.c": SQUEEZE}), task, "T" * 40, "F" * 40), {"code": 1, "report": {}})
        self.assertEqual(judge(base, base, task, "T" * 40, "T" * 40), {"code": 0, "report": {"cases_compared": 0, "builds": 0, "runs": 0}})
        self.assertEqual(judge(base, base, {**task, "files": ["port/"]}, "T" * 40, "T" * 40)["code"], 2, "a task that is not its unit's files")
        # the project's own reference that does not build: on the tip's side, as the hive's call carries it, for a candidate and for the tip
        broken = write_tree(trees / "broken", {"reference/original.c": "#error broken\n"})
        self.assertEqual(judge(broken, write_tree(trees / "right-on-broken", {"port/upper.c": UPPER}, source=broken), task, "T" * 40, "G" * 40),
                         {"code": 2, "report": {}, "fault": "tip"})
        self.assertEqual(judge(broken, broken, task, "T" * 40, "T" * 40), {"code": 2, "report": {}, "fault": "tip"})


    def test_the_image_for_rust_holds_its_compiler_and_its_linker(self):
        """The image a port to Rust names: the compiler, the linker that lays a binary's sections in an order it is
        given, and the C compiler of the reference's side."""
        import container
        docker = container.Docker(reference.image_of(reference.check_manifest({**MANIFEST, "image": "rust"})), memory="256m")
        ran = reference.launch(docker, ["sh", "-c", "rustc --version && ld.lld --version && cc --version && ld.lld --help | grep -c shuffle-sections"],
                               [], 16, 60, JudgeError, "the image's tools")
        said = ran.stdout.decode()
        self.assertRegex(said, r"(?s)\Arustc 1\.\d+\.\d+ .*LLD \d+\..*\bcc \(.*\n[1-9]\d*\n\Z")

    def test_the_image_for_wasm_holds_its_compiler_its_linker_and_wasm2c(self):
        """The image a project names to build a unit into a WebAssembly module, and that module into a native driver:
        clang for the wasm32 target, its linker, wabt's reader and translator with the translator's runtime, and the
        C compiler of the reference's side and of the driver. The whole chain is run, not only listed: a freestanding C
        function compiled for wasm32 with no C library and no compiler-rt (which the image does not hold), linked into
        a module with one export and no import, validated, read back and translated to C."""
        import container
        docker = container.Docker(reference.image_of(reference.check_manifest({**MANIFEST, "image": "wasm"})), memory="256m")
        unit = ("int bee_answer(const unsigned char *in, unsigned long n, unsigned char *out, unsigned long *len)"
                " { unsigned long i; for (i = 0; i < n; i++) out[i] = (unsigned char)(in[i] ^ 0x5a); *len = n; return 0; }")
        chain = ("cd /tmp && printf '%s\\n' \"$0\" > unit.c"
                 " && clang-18 --target=wasm32 -mcpu=mvp -std=gnu11 -O2 -ffreestanding -nostdlib -fvisibility=hidden -c -o unit.o unit.c"
                 " && wasm-ld-18 --no-entry --export=bee_answer --strip-all --fatal-warnings"
                 " --initial-memory=1048576 --max-memory=1048576 -o unit.wasm unit.o"
                 " && wasm-validate unit.wasm"
                 " && wasm-objdump -x -j Export unit.wasm | grep -c '^ - '"
                 " && { wasm-objdump -h unit.wasm | grep -c ' Import ' || true; }"
                 " && wasm2c -n unit -o module.c unit.wasm && grep -c '^void wasm2c_unit_instantiate(w2c_unit\\*);$' module.h")
        ran = reference.launch(docker, ["sh", "-c", "clang-18 -print-targets | grep -cE '^ *wasm32 ' && wasm-ld-18 --version"
                                        " && wasm2c --version && wasm-objdump --version && cc --version | head -n 1"
                                        " && " + chain +
                                        " && test -f /usr/include/wasm-rt.h && test -f /usr/share/wabt/wasm2c/wasm-rt-impl.c"
                                        " && test -f /usr/share/wabt/wasm2c/wasm-rt-impl.h && echo runtime", unit],
                               [], 16, 60, JudgeError, "the image's tools")
        said = ran.stdout.decode()
        # The target; the versions; the module's two exports (bee_answer, its memory), no Import section, and an
        # instantiation that takes the instance alone; the runtime's header, source and its own header.
        self.assertRegex(said, r"\A1\n(Ubuntu )?LLD 18\.\d+\.\d+.*\n1\.0\.\d+\n1\.0\.\d+\ncc \(.*\n2\n0\n1\nruntime\n\Z")

    def test_through_the_bases_own_judging_on_a_real_repository(self):
        """The base's judging step as it runs: it writes the tip's tree and the candidate's merged tree out of a git
        repository, and asks the judge; after a failure to judge it asks about the tip itself."""
        import hive

        def git(*words):
            return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false", *words],
                                  cwd=repo, check=True, capture_output=True, text=True).stdout.strip()

        def commit(changes, message):
            for relative, text in changes.items():
                (repo / relative).parent.mkdir(parents=True, exist_ok=True)
                (repo / relative).write_text(text)
            git("add", "-A")
            git("commit", "-q", "-m", message)
            return git("rev-parse", "HEAD")

        repo = write_tree(self.root / "repo")
        git("init", "-q", "-b", "main")
        tip = commit({}, "the project")
        right = commit({"port/upper.c": UPPER}, "the unit")
        git("checkout", "-q", "-b", "wrong", tip)
        wrong = commit({"port/upper.c": CORPUS_ONLY}, "right on the corpus only")
        git("checkout", "-q", "-b", "more", tip)
        more = commit({"port/upper.c": UPPER, "harness/unit.h": (TOY / "harness/unit.h").read_text() + "/* changed */\n"}, "more than the unit")
        judge = hive.judge_of(str(HERE.parent.parent), {"kind": "reference", "timeout_seconds": 1200}, str(self.root / "work"))
        task = {"id": "toy-0001", "files": ["port/upper.c"], "options": {"unit": "upper"}}
        verdicts = {}
        (self.root / "trees").mkdir()
        verdict_of = hive.judging(str(repo), judge, str(self.root / "trees"), verdicts, ["cases_compared", "builds", "runs"], longest=1200)
        for name, sha, expected in (("right", right, {"code": 0, "report": {"cases_compared": 1200, "builds": 2, "runs": 4}}),
                                    ("wrong", wrong, {"code": 1, "report": {}}), ("more", more, {"code": 1, "report": {}})):
            with self.subTest(candidate=name):
                self.assertEqual(verdict_of({"sha": sha}, task, tip, hive.tree_of(str(repo), sha), sha), expected)
        self.assertFalse(verdict_of.machine_down())
        self.assertEqual(os.listdir(self.root / "trees"), [], "the base removes the trees it wrote")
        # a task the judge cannot take (its files are not its unit's): a failure to judge, and the tip itself says the same
        odd = {"id": "toy-0002", "files": ["port/"], "options": {"unit": "upper"}}
        self.assertIsNone(verdict_of({"sha": right}, odd, tip, hive.tree_of(str(repo), right), right))
        self.assertTrue(verdict_of.machine_down(), "the run's judging stops, and no candidate is charged")

    def test_the_tip_judged_as_a_candidate_through_the_bases_own_judging(self):
        """The question the cutter's gate takes as its proof (docs/cutter.md, "The gate"; judging: about_the_tip): the
        tip itself, judged as a candidate for a task, its own unit built and run as a candidate's is. The toy's tip
        holds a unit not written yet (it aborts): the tip fails the task. Once the unit is written there, it passes.
        A task the judge cannot take is « unknown », and no machine is blamed for it."""
        import hive

        def git(*words):
            return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false", *words],
                                  cwd=repo, check=True, capture_output=True, text=True).stdout.strip()

        repo = write_tree(self.root / "repo")
        git("init", "-q", "-b", "main")
        git("add", "-A")
        git("commit", "-q", "-m", "the project")
        tip = git("rev-parse", "HEAD")
        (repo / "port/upper.c").write_text(UPPER)
        git("commit", "-q", "-am", "the unit, accepted")
        written = git("rev-parse", "HEAD")
        judge = hive.judge_of(str(HERE.parent.parent), {"kind": "reference", "timeout_seconds": 1200}, str(self.root / "work"))
        task = {"id": "toy-0001", "files": ["port/upper.c"], "options": {"unit": "upper"}}
        (self.root / "trees").mkdir()
        verdict_of = hive.judging(str(repo), judge, str(self.root / "trees"), {}, ["cases_compared", "builds", "runs"], longest=1200)
        self.assertEqual(verdict_of.about_the_tip(tip, task), "failing")
        self.assertEqual(verdict_of.about_the_tip(written, task), "passing")
        self.assertEqual(verdict_of.about_the_tip(written, {**task, "files": ["port/"]}), "unknown")
        self.assertFalse(verdict_of.machine_down())
        self.assertEqual(os.listdir(self.root / "trees"), [], "the base removes the trees it wrote")

    def test_measured_through_the_bases_own_trees(self):
        """hive.py measure's own steps on the toy, through the trees the run's judging step writes (judge_trees): the tip
        whose unit is written, judged as a candidate for each unit the open tasks name, twice; a whole judgement each
        time, its figures the same; no phase measured (the kind bounds its containers and measures none); and a time of
        a judgement proposed no less than the manifest's worst case with the judge's margin."""
        import hive
        if not hasattr(hive, "measure_runs"):
            self.skipTest("this hive does not hold the measure yet")

        def git(*words):
            return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false", *words],
                                  cwd=repo, check=True, capture_output=True, text=True).stdout.strip()

        repo = write_tree(self.root / "repo", {"port/upper.c": UPPER})
        git("init", "-q", "-b", "main")
        git("add", "-A")
        git("commit", "-q", "-m", "the project, its unit written")
        tip = git("rev-parse", "HEAD")
        manifest = reference.check_manifest(json.loads((TOY / "bee/reference/project.json").read_text()))
        judge = hive.judge_of(str(HERE.parent.parent), {"kind": "reference", "timeout_seconds": 1200}, str(self.root / "work"))
        (self.root / "trees").mkdir()
        tasks = hive.measure_tasks("reference", manifest, {"project": "toy"},
                                   {"toy-0001": {"id": "toy-0001", "files": ["port/upper.c"], "options": {"unit": "upper"}}})
        self.assertEqual(tasks, [{"id": "toy-measure-upper", "files": ["port/upper.c"], "options": {"unit": "upper"}}])
        runs = hive.measure_runs(lambda task: hive.judge_trees(str(repo), judge, tempfile.mkdtemp(dir=self.root / "trees"), tip, hive.tree_of(str(repo), tip),
                                                               task, tip, question=True), tasks, 2)
        self.assertEqual([(code, figures) for _, code, figures, _, _, _ in runs], [(0, {"cases_compared": 1200, "builds": 2, "runs": 4})] * 2)
        self.assertEqual(os.listdir(self.root / "trees"), [], "the trees are removed")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            lines = hive.measure_bounds(hive.Doctor(), "reference", reference, manifest, {"timeout_seconds": 1200}, runs, 2)
        self.assertIn("CANNOT phases: the reference judge bounds each container's time", out.getvalue())
        timeout = int(next(line for line in lines if line.startswith("judge.timeout_seconds: propose ")).split("propose ")[1].split(".")[0])
        self.assertGreaterEqual(timeout, reference.budget(manifest) + hive.REFERENCE_MARGIN)

    def test_altered_inputs_show_what_no_drawn_case_does(self):
        """tools/hive/altered.py on the toy: the generator draws letters and spaces, so the judge accepts a unit wrong on a
        parenthesis, or one that stops on a quotation mark. Altered inputs show both, each by one short input, given alone;
        a right unit answers all of them as the reference; a small change that shows is told by an input, one that changes
        no answer by none; and nothing of the search stays on the machine."""
        def search(text, *errors, unit="upper"):
            self.count = getattr(self, "count", 0) + 1
            tip, out = write_tree(self.root / f"searched-{self.count}", {f"port/{unit}.c": text}), self.root / f"altered-{self.count}.json"
            folder = self.root / f"errors-{self.count}"
            folder.mkdir()
            for number, changed in enumerate(errors):
                (folder / str(number) / "port").mkdir(parents=True)
                (folder / str(number) / "port" / f"{unit}.c").write_text(changed)
            ran = subprocess.run([sys.executable, "-B", str(HERE.parent / "hive/altered.py"), "--tip", str(tip), "--unit", unit, "--errors", str(folder),
                                  "--inputs", "6000", "--seed", "5a" * 32, "--workdir", str(self.root / "work"), "--json", str(out)],
                                 capture_output=True, text=True, timeout=900, stdin=subprocess.DEVNULL)
            self.assertEqual(ran.returncode, 0, ran.stderr + (out.read_text() if out.is_file() else ""))
            self.assertEqual(os.listdir(self.root / "work"), [], "nothing of a search stays")
            self.assertNotIn(str(self.root), Path("/proc/mounts").read_text(), "nothing stays mounted")
            self.assertEqual((tip / f"port/{unit}.c").read_text(), text, "the tip's tree is left as it was")
            return json.loads(out.read_text())

        loose = UPPER.replace("size_t i;", "size_t i, unused = 7;").replace("*len = n;", "(void)unused; *len = n;")
        report = search(UPPER, UPPER.replace("in[i] > 127", "in[i] > 126"), loose, UPPER.replace("in[i] - 32", "in[i] - 31"))
        self.assertEqual((report["own"], report["differ"], report["stopped"]), ([], 0, 0), report)
        self.assertGreater(report["inputs"], 4000)
        self.assertEqual((report["answered"], report["same"]), (report["inputs"], report["inputs"]), "the reference answers any bytes")
        told, quiet, other = report["errors"]
        self.assertEqual((told["told"]["unit"], "7f" in told["told"]["input"], "answer" in told["told"]["reference"]), ({"refused": True}, True, True), report)
        self.assertEqual(quiet, {"inputs": report["same"]})
        self.assertIn("answer", other["told"]["unit"])

        for wrong, byte, did in ((hostile(after_loop="    if (n && memchr(in, '(', n)) out[0] ^= 1;\n"), "28", "answer"),
                                 (hostile(after_loop="    if (n && memchr(in, '\"', n)) abort();\n"), "22", "stopped")):
            with self.subTest(did=did):
                self.assertEqual(self.judge(self.candidate({"port/upper.c": wrong}))[0], 0, "no case drawn shows it: accepted")
                report = search(wrong, wrong.replace("in[i] - 32", "in[i] - 31"))
                shown = report["own"][0]
                self.assertIn(byte, [shown["input"][at:at + 2] for at in range(0, len(shown["input"]), 2)], report["own"])
                self.assertLess(len(shown["input"]), 40, "a short one")
                self.assertIn("answer", shown["reference"])
                self.assertEqual([key for key in shown["unit"] if key != "bytes"], [did])
                self.assertGreater(report["same"], 0)
                # the small change is told by an input the accepted unit answers rightly, never by its own fault
                self.assertNotIn(byte, [report["errors"][0]["told"]["input"][at:at + 2] for at in range(0, len(report["errors"][0]["told"]["input"]), 2)])

        # a unit that leaves two thousand files in the place of other answers before it stops, each 64 MB long and holding nothing:
        # the search reads none of them whole, and still names the input
        report = search(hostile(includes="#include <fcntl.h>\n", after_loop="""    if (n && memchr(in, '%', n)) {
        char name[40];
        int k, f;
        for (k = 0; k < 2000; k++) {
            snprintf(name, sizeof name, "/answers/a%05d", k);
            f = open(name, O_CREAT | O_EXCL | O_WRONLY, 0644);
            if (f >= 0 && ftruncate(f, 64L << 20) == 0)
                close(f);
        }
        _exit(3);
    }
"""))
        shown = [found for found in report["own"] if "input" in found]
        self.assertEqual([found["unit"] for found in shown], [{"stopped": 3}], report["own"])
        self.assertIn("25", [shown[0]["input"][at:at + 2] for at in range(0, len(shown[0]["input"]), 2)])

        ran = subprocess.run([sys.executable, "-B", str(HERE.parent / "hive/altered.py"), "--tip", str(self.tip), "--unit", "none", "--json",
                              str(self.root / "none.json")], capture_output=True, text=True, timeout=900, stdin=subprocess.DEVNULL)
        self.assertEqual((ran.returncode, json.loads((self.root / "none.json").read_text())["reason"]), (2, "altered: no unit of this name in the project's manifest"))

    def test_the_small_errors_and_the_altered_inputs_of_a_measure_together(self):
        """hive.py measure --small-errors on the toy, from a real clone: the judge passes « > 127 » written « >= 127 », for no
        case drawn holds the byte 127; the altered inputs then name one, and the unit itself is said right."""
        import hive

        def git(*words, at=None):
            return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false", *words],
                                  cwd=at or repo, check=True, capture_output=True, text=True).stdout.strip()

        repo = write_tree(self.root / "repo", {"port/upper.c": UPPER})
        git("init", "-q", "-b", "main")
        git("add", "-A")
        git("commit", "-q", "-m", "the project, its unit written")
        tip, tree = git("rev-parse", "HEAD"), git("rev-parse", "HEAD^{tree}")
        for folder in ("trees", "judge"):
            (self.root / "work" / folder).mkdir(parents=True)
        judge = hive.judge_of(str(HERE.parent.parent), {"kind": "reference", "timeout_seconds": 1200}, str(self.root / "work/judge"))
        task, out = {"id": "toy-0001", "files": ["port/upper.c"], "options": {"unit": "upper"}}, io.StringIO()

        def ask(task, path, content):
            return hive.judge_fake(str(repo), judge, tempfile.mkdtemp(dir=self.root / "work/trees"), tip, tree, task, path, content, question=True)
        # (the one sign of the line « if (in[i] > 127) » alone: the other changes are the judge's own tests' matter)
        kept = hive.small_errors

        def signs(text, suffix, most):
            changes = [change for change in kept(text, suffix, 1000)[1] if change[3:] == (">", ">=") and "127" in text.split("\n")[change[1] - 1]]
            return len(changes), changes
        with mock.patch.object(hive, "small_errors", signs), mock.patch.object(hive, "ALTERED_INPUTS", 20000), contextlib.redirect_stdout(out):
            hive.small_error_lines(hive.Doctor(), ask, str(repo), tip, [task], 20, at_once=2,
                                   search=hive.altered_search(str(HERE.parent.parent), str(repo), tree, self.root / "work", 1200))
        lines = out.getvalue().splitlines()
        self.assertEqual([line.split(":")[0] for line in lines], ["NOTE small-errors-toy-0001", "OK small-errors-toy-0001", "NOTE altered-toy-0001",
                                                                 "NOTE altered-toy-0001", "OK altered-toy-0001", "NOTE altered", "NOTE small-errors"], lines)
        self.assertIn("> written >=, which the judge passes, differs from the reference. Given alone the ", lines[2])
        self.assertIn("7f", lines[3].rpartition(": ")[2])
        self.assertIn("1 shown by an input, 0 by none", lines[4])
        self.assertEqual((os.listdir(self.root / "work/trees"), os.listdir(self.root / "work/judge")), ([], []))

    def test_fake_bees_are_refused_by_the_judge_itself(self):
        """hive.py measure --fakes on the toy, with the reference judge in its containers: the unit squeeze's file emptied
        (it no longer builds), and changed by one integer (k = 0 written k = 1: its answers change), are each refused, the
        second for what the judge ran and so without another change tried; the tip's own tree is left as it was, and the
        trees are removed."""
        import hive
        if not hasattr(hive, "fake_lines"):
            self.skipTest("this hive does not hold the fakes yet")

        def git(*words):
            return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false", *words],
                                  cwd=repo, check=True, capture_output=True, text=True).stdout.strip()

        repo = write_tree(self.root / "repo", {"port/upper.c": UPPER, "port/squeeze.c": SQUEEZE})
        git("init", "-q", "-b", "main")
        git("add", "-A")
        git("commit", "-q", "-m", "the project, its units written")
        tip = git("rev-parse", "HEAD")
        judge = hive.judge_of(str(HERE.parent.parent), {"kind": "reference", "timeout_seconds": 1200}, str(self.root / "work"))
        (self.root / "trees").mkdir()
        task = {"id": "toy-0001", "files": ["port/squeeze.c"], "options": {"unit": "squeeze"}}
        fakes, notes = hive.fake_candidates(str(repo), tip, task)
        self.assertEqual(([name for name, *_ in fakes], notes), (["empty", "mutant", "mutant", "mutant"], []))
        self.assertIn("size_t i, k = 1;", fakes[1][2].decode())
        out, reasons = io.StringIO(), []

        def ask(task, path, content):  # (as measure asks it: the judge's own words with its answer)
            answer = hive.judge_fake(str(repo), judge, tempfile.mkdtemp(dir=self.root / "trees"), tip, hive.tree_of(str(repo), tip), task,
                                     path, content, read=lambda folder: reasons.append(hive.judges_reason(folder)), question=True)
            return {**answer, "reason": reasons[-1]}
        with contextlib.redirect_stdout(out):
            wrong = hive.fake_lines(hive.Doctor(), ask, str(repo), tip, [task])
        lines = out.getvalue().splitlines()
        self.assertFalse(wrong, lines)
        self.assertEqual([line.split(":")[0] for line in lines], ["OK fake-toy-0001-empty", "OK fake-toy-0001-mutant"], lines)
        self.assertTrue(all("refused, as it must be" in line for line in lines), lines)
        self.assertEqual([bool(hive.FAKE_UNBUILT.match(reason)) for reason in reasons], [True, False], reasons)
        self.assertEqual((repo / "port/squeeze.c").read_text(), SQUEEZE)
        self.assertEqual(os.listdir(self.root / "trees"), [], "the trees are removed")


if __name__ == "__main__":
    unittest.main()
