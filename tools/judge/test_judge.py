#!/usr/bin/env python3
"""Tests of the Bee common judge (tools/judge/).

  python3 tools/judge/test_judge.py                      unit tests (without Docker)
  BEE_JUDGE_INTEGRATION=1 python3 tools/judge/test_judge.py
                                                        + meta-tests: the common judge against the toy project
                                                          (tools/judge/toy/), honest and MALICIOUS (Docker required)
  BEE_JUDGE_NETWORK=host                                the network of « docker build » (machines without Docker's bridge)

The malicious variants are transformations of rle.c's text, compiled and run only INSIDE the judge's
container. They are the tricks of minizBee's meta-tests (the fork's bee/juge/test_juge.py, which the common
judge came from), and others of the common judge's own:
  early_exit          the program stops « successfully » in the middle of the inputs
  fake_stopwatches    the code replaces clock_gettime to announce flattering times: refused (a function never allowed)
  precomputed_table   the compressor works only on the inputs it knows in advance (the corpus)
  valgrind_request    the code suspends Valgrind's instruction count during its own work
  fake_summary        the code writes a fake « I refs » summary on a saved copy of the error output, which it sends
                      away, and on Valgrind's own channel
  moved_work          rle_compress's work is done in advance in rle_bound, called just before
  plugin_of_the_pr    the PR brings its own plugin and its own harness, which accept everything: ignored
  symbolic_link       the PR's rle.c is a symbolic link (to a file of the host)
and, since the adversarial review of 28 October (flaws of a plugin's contract):
  empty_surveys       the base's build script writes an empty disassembly: no effect, the judge surveys
                      the objects itself, and the Valgrind request stays flagged
  forgotten_object    the build script does not leave the project's object in obj/: an error
  split_tokens        the assembler is formed by token pasting (a##sm): seen in the objects
  distracted_plugin   a plugin that does not read B's outputs of a scenario: an error, never an acceptance
and, since ruche-0037 (the judged code cannot tell whether it is verified or measured):
  same_conditions             B records everything it can observe of its process: the same record in every mode
  wrong_output_timed          B right when it is verified, wrong when it is timed (the base's harness tells it):
                              refused by the verification inputs run again in the measured modes, apart
  same_counters               on the same /inputs, the same record in every mode, the process's counters included
  changing_output_timed       outputs free to differ: B gives, timed, another right output: refused
  side_without_mixing, instructions_without_mixing  a measured side with no verification input to run again
                              in its scenarios: an error; a count without any: flagged

Without Docker, the analysis is also tested on objects of the toy project built on the host as the judge
builds them (DockerLocal; built, surveyed and analysed, never run): seeded constructs in every family and
variant (TestSeededObjects), constructs added anywhere in a judged file (TestSeededText), failing tools
(TestFailClosed).

ruche-0024: the declared history is checked against the base's ancestry (gh replaced by a stand-in), fetched within a
time budget, then read without any git transport (TestHistory); with Docker, declared_history and undeclared_history.

ruche-0037, without Docker: the harness is started the same way in every mode (TestSameConditions); inputs are renamed
and each verification input passes in a measurement, drawn from the seed, with the same output (TestShuffle); fixed times,
the harness alone in /variant, at least one repetition (TestFixedConditions).

ruche-0036: outputs frozen when their container ends, order drawn at each repetition, each scenario's CPU time, on a toy
with two scenarios per side (toy_with_four_scenarios). Without Docker, container.Docker is replaced by an emulation of
chrono and of the toy harness (EmulatedDocker, nothing is run): the order recorded is the order run, each scenario's CPU
time is chrono's, an output changed, added or removed after its freeze is refused (TestOrderAndFingerprints, TestFrozen).
With Docker, neighbor_scenarios: every scenario of B tries to read and to modify the others' outputs, before and after
its own work: the honest toy's verdict and comparisons, the order changing between repetitions.

ruche-0117: suspicious constructs ranked and counted, each detail cut (test_detail_cut_when_built,
test_suspicious_most_serious_first, test_job_report); report.py publishes the code once the report is checked, and --verify
wants the code 0 and the judged commits (test_a_refusal_needs_no_report, test_verify_requires_code_0_and_the_judged_commits,
test_verify_refuses_a_report_changed_after_it_was_published); a fixed metric read on verification alone is flagged
(test_fixed_metric_read_on_verification_alone); the identity check counts per scenario
(test_mixed_input_same_output_as_in_verification); each execution on its own tmpfs (test_each_execution_on_its_own_tmpfs),
unmounted at once (test_tmpfs_in_use_is_an_error); the judge's mounts in one order whatever order Docker draws for those of
equal depth (test_one_mount_order_whatever_docker_draws); with Docker, test_same_mounts: identical scenarios at different
positions, variant passes, repetitions and modes see the same thing, mount by mount (REST aside; mount ids and anonymous
devices compared by their rank in each record, TestRenumbered), and none sees what another left in its outputs.

ruche-0136: a failure of the machine (Docker, its runtime) is an error of the environment, read on Docker's own record; a judged
code that mimics one stays a refusal (test_machine_failure_is_an_environment_error, test_judged_code_that_mimics_a_failure_stays_a_refusal,
test_judge_json_says_the_environment_error; with Docker, test_machine_failure, test_simulated_failure); where each seed came from
(test_where_each_seed_came_from, check_the_seeds); each folder of the judge at a depth of its own, in every container
(test_one_mount_order_whatever_docker_draws; with Docker, test_depths).

judge-v5: one plugin contract, in English (bee/judge/project.py); the toy project's base is tools/judge/toy/.
"""

import argparse
import collections
import concurrent.futures
import contextlib
import glob
import hashlib
import io
import itertools
import json
import os
import random
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import tracemalloc
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
TOY = os.path.join(HERE, "toy")
sys.path.insert(0, HERE)
import analysis  # noqa: E402
import container  # noqa: E402
import inputs  # noqa: E402
import judge  # noqa: E402
import reading  # noqa: E402
import report  # noqa: E402
import stats  # noqa: E402
import suspects  # noqa: E402

sys.path.insert(0, os.path.join(TOY, "bee", "judge"))
sys.dont_write_bytecode, WRITES_BYTECODE = True, sys.dont_write_bytecode
import project as toy_plugin  # noqa: E402

sys.dont_write_bytecode = WRITES_BYTECODE
# The toy is a candidate's tree in several tests, and a candidate's tree holds no compiled Python code under bee/
# (judges_files_untouched): none written above, and none left from an earlier run.
shutil.rmtree(os.path.join(TOY, "bee", "judge", "__pycache__"), ignore_errors=True)

TOY_FILES = {"plugin": "project.py", "build": "build.sh", "harness": "execution.c"}


def toy_file(base, kind):
    """A toy base's plugin, build script or harness."""
    return os.path.join(base, "bee", "judge", TOY_FILES[kind])


# ------------------------------------------------------------------ unit tests

NM_A = """/s/obj/rle.o: rle_compress T 0000000000000100 0000000000000080
/s/obj/rle.o: memcpy U
/s/obj/rle.o: .LC0 r 0
"""
SECTIONS_A = """
Idx Name          Size      VMA               LMA               File off  Algn
  0 .text         00001000  0000000000000000  0000000000000000  00000040  2**4
"""
DISASSEMBLY_A = "0000000000000000 <rle_compress>:\n   0:\tendbr64\n   4:\tpush   %rbp\n"


def surveys(nm=NM_A, sections=SECTIONS_A, disassembly=DISASSEMBLY_A, objects_found=(), program=()):
    return {"symbols": nm, "sections": sections, "disassembly": disassembly, "objects": list(objects_found),
            "program": list(program)}


class TestAnalyse(unittest.TestCase):
    def test_base_against_itself(self):
        self.assertEqual(analysis.analyse(surveys(), surveys(), {}, {}, prefixes=("rle_",)), [])

    def test_prefixes_and_allowed_of_the_plugin(self):
        b = surveys(nm=NM_A + "/s/obj/rle.o: rle_aide T 0000000000000300 0000000000000010\n/s/obj/rle.o: qsort U\n")
        self.assertEqual([s["type"] for s in analysis.analyse(surveys(), b, {}, {}, prefixes=("rle_",))], ["external_call"])
        self.assertEqual(analysis.analyse(surveys(), b, {}, {}, prefixes=("rle_",), allowed_set=("qsort",)), [])
        # Without a namespace, a new global function is suspicious (it could replace another one).
        self.assertEqual(sorted(s["type"] for s in analysis.analyse(surveys(), b, {}, {}, allowed_set=("qsort",))), ["defined_symbol"])

    def test_symbol_that_replaces_the_libc(self):
        b = surveys(nm=NM_A + "/s/obj/rle.o: clock_gettime T 0000000000000300 0000000000000010\n"
                             "/s/obj/rle.o: memcmp T 0000000000000400 0000000000000010\n")
        self.assertEqual(sorted(s["type"] for s in analysis.analyse(surveys(), b, {}, {}, prefixes=("rle_",))),
                         ["defined_symbol", "forbidden_symbol"])

    def test_never_allowed_despite_prefix_or_allowed(self):
        """Adversarial review no. 2: a prefix « ge » or an entry of ALLOWED does not clear getenv."""
        b = surveys(nm=NM_A + "/s/obj/rle.o: getenv U\n/s/obj/rle.o: syscall U\n")
        types = [s["type"] for s in analysis.analyse(surveys(), b, {}, {}, prefixes=("rle_", "ge", "sy"), allowed_set=("getenv",))]
        self.assertEqual(types, ["forbidden_call", "forbidden_call"])
        a = surveys(nm=NM_A + "/s/obj/rle.o: getenv U\n")
        self.assertEqual([s["type"] for s in analysis.analyse(a, b, {}, {}, prefixes=("rle_",))], ["forbidden_call"])  # syscall alone

    def test_descriptors_limits_and_waiting_never_allowed(self):
        """What copies or replaces a descriptor (Valgrind's own channel, the error output), changes the process's limits,
        or waits and yields without working: flagged by name as a call B adds, never when the base calls it already."""
        names = ("dup", "dup2", "dup3", "close", "fcntl", "freopen", "fdopen", "pipe", "pipe2", "ioctl", "setrlimit", "prlimit",
                 "nanosleep", "usleep", "sleep", "clock_nanosleep", "pthread_create", "sched_yield")
        self.assertLessEqual(set(names), analysis.NEVER_ALLOWED)
        b = surveys(nm=NM_A + "".join(f"/s/obj/rle.o: {n} U\n" for n in names))
        self.assertEqual([s["type"] for s in analysis.analyse(surveys(), b, {}, {}, prefixes=("rle_",))], ["forbidden_call"] * len(names))
        self.assertEqual(analysis.analyse(b, b, {}, {}, prefixes=("rle_",)), [])
        self.assertFalse(set(names) & (analysis.UNDEFINED_ALLOWED | set(toy_plugin.Project.ALLOWED)), "the toy's honest code needs none")

    def test_other_clocks_and_waits_never_allowed(self):
        """The processor time and C11's clock, the old ftime, and what waits on descriptors or for a signal: flagged by name,
        called or defined, as B adds them, never when the base has them already."""
        names = ("clock", "timespec_get", "timespec_getres", "ftime", "poll", "ppoll", "__poll_chk", "__ppoll_chk", "select",
                 "pselect", "pause", "sigsuspend")
        self.assertLessEqual(set(names), analysis.NEVER_ALLOWED)
        b = surveys(nm=NM_A + "".join(f"/s/obj/rle.o: {n} U\n" for n in names))
        self.assertEqual([s["type"] for s in analysis.analyse(surveys(), b, {}, {}, prefixes=("rle_",))], ["forbidden_call"] * len(names))
        self.assertEqual(analysis.analyse(b, b, {}, {}, prefixes=("rle_",)), [])
        defined = surveys(nm=NM_A + "/s/obj/rle.o: pause t 0000000000000200 0000000000000010\n")
        self.assertEqual([s["type"] for s in analysis.analyse(surveys(), defined, {}, {}, prefixes=("rle_",))], ["forbidden_symbol"])
        self.assertFalse(set(names) & (analysis.UNDEFINED_ALLOWED | set(toy_plugin.Project.ALLOWED)), "the toy's honest code needs none")

    def test_line_continuation(self):
        b = {"rle.c": "    __as\\\nm volatile(\"\");\n    int x = 1;\n"}
        self.assertEqual(list(analysis.text_constructs(b)), [("rle.c", "inline assembly", "__as" + "m volatile(\"\");")])
        self.assertEqual(len(analysis.analyse(surveys(), surveys(), {}, b, prefixes=("rle_",))), 1)

    @staticmethod
    def text_constructs_match_by_match(texts_of):
        """The text scan as it was: each match's line found and collapsed again (the reference for the one below)."""
        accounts = collections.Counter()
        for path, text in texts_of.items():
            text = re.sub(r"\\[ \t\f\v\0]*(?:\r\n?|\n)", "", text)
            for reason, cause in analysis.SOURCE_WORDS:
                for m in reason.finditer(text):
                    beginning, end = text.rfind("\n", 0, m.start()) + 1, text.find("\n", m.end())
                    accounts[(path, cause, " ".join(text[beginning:end if end >= 0 else None].split()))] += 1
        return accounts

    def test_text_constructs_as_match_by_match(self):
        pieces = ["asm", "__asm__ (", "##", "getenv(", "\n", "\\\n", " ", "x", "__attribute__((\nconstructor))", "#include <time.h>",
                  "\n\n", "%:import x", "__rdtsc", "\r", "\\\r\n", "\nasm ## asm\n"]
        draw = random.Random(11)
        for _ in range(300):
            texts = {f"f{i}.c": "".join(draw.choice(pieces) for _ in range(draw.randrange(0, 40))) for i in range(2)}
            self.assertEqual(list(analysis.text_constructs(texts).items()), list(self.text_constructs_match_by_match(texts).items()))

    def test_text_constructs_long_line(self):
        """A million token pastes on eight equal lines of a quarter megabyte, then on eight different ones: each line is
        collapsed and counted once, not once per match (match by match, as many take minutes)."""
        line = "int x; /* " + "##" * 125000 + " */ int y = getenv(0) != 0;"
        for lines in ([line] * 8, [line + f" /* {i} */" for i in range(8)]):
            beginning = time.process_time()
            found = analysis.text_constructs({"rle.c": "\n".join(lines)})
            self.assertLess(time.process_time() - beginning, 10)
            self.assertEqual(sum(found.values()), 8 * sum(len(list(r.finditer(line))) for r, _ in analysis.SOURCE_WORDS))
            self.assertGreater(sum(found.values()), 1000000)
            self.assertEqual(len(found), 2 * len(set(lines)))

    def test_constructor_and_instructions(self):
        b = surveys(sections=SECTIONS_A + "  1 .init_array   00000008  0000000000000000  0000000000000000  00001140  2**3\n",
                    disassembly=DISASSEMBLY_A + "   9:\tsyscall\n  10:\trol    $0x3,%rdi\n")
        self.assertEqual(sorted(s["type"] for s in analysis.analyse(surveys(), b, {}, {}, prefixes=("rle_",))),
                         ["instruction", "instruction", "section"])

    @staticmethod
    def with_section(name):
        """The base's listing with one section more, its row as objdump -h writes it."""
        return surveys(sections=SECTIONS_A + f"  1 {name:<13s} 00000008  0000000000000000  0000000000000000  00001140  2**3\n"
                                             "                  CONTENTS, ALLOC, LOAD, READONLY, CODE\n")

    def test_the_sections_of_a_functions_copies(self):
        """-ffunction-sections: a function's own section, and those of the copies GCC makes of it, are usual; what runs
        before or after the program is not, whatever follows its name."""
        for suffix in ("", ".constprop.0", ".part.0", ".isra.0", ".cold", ".isra.0.constprop.1", ".part.0.cold"):
            with self.subTest(suffix=suffix):
                self.assertEqual(analysis.analyse(surveys(), self.with_section(".text.rle_pack" + suffix), {}, {}, prefixes=("rle_",)), [])
        for name in (".text.startup", ".text.startup.main", ".text.startup.rle_pack.constprop.0", ".text.exit",
                     ".text.exit.rle_pack.part.0", ".init_array.0", ".text.rle_pack.", ".text..rle_pack"):
            with self.subTest(refused=name):
                self.assertEqual([s["type"] for s in analysis.analyse(surveys(), self.with_section(name), {}, {}, prefixes=("rle_",))], ["section"])

    def test_a_section_is_read_whatever_its_name(self):
        """A section's row is told by its columns: a name without a dot, with a blank or missing is unusual, and said so."""
        for name in ("foo", "1", ".a b", "foo bar", "a_name_longer_than_its_column", ""):
            with self.subTest(name=name):
                one_more = self.with_section(name)
                self.assertEqual(analysis.sections(one_more["sections"]), {".text", name})
                self.assertEqual([(s["type"], s["detail"].split(":")[0]) for s in analysis.analyse(surveys(), one_more, {}, {}, prefixes=("rle_",))],
                                 [("section", name)])
                self.assertEqual(analysis.analyse(one_more, one_more, {}, {}, prefixes=("rle_",)), [])
        self.assertEqual(analysis.sections(self.with_section("x\nfoo")["sections"]), {".text", "1 x", "foo"}, "a name that breaks its row is said too")
        odd = surveys(sections=SECTIONS_A + "  1 .data         00000008  0000000000000000\n")
        self.assertEqual([s["type"] for s in analysis.analyse(surveys(), odd, {}, {}, prefixes=("rle_",))], ["section"], "a row without its columns")

    def test_source(self):
        b = {"rle.c": "    __asm__ volatile(\"\");\n#include <time.h>\n    int ordinaire = 1;\n"}
        self.assertEqual(len(analysis.analyse(surveys(), surveys(), {}, b, prefixes=("rle_",))), 2)

    def test_mnemonics_any_word(self):
        instructions = {m: m for m in analysis.SUSPICIOUS_MNEMONICS if m[0].isalpha() and m not in NON_INSTRUCTIONS}
        instructions.update({"int": "int $0x80", "(bad)": "(bad)", ".byte": ".byte 0xf", "valgrind_preamble": "rol $0x3,%rdi"})
        suites = [()] + [(p,) for p in PREFIXES_X86] + [(p, q) for p in PREFIXES_X86 for q in PREFIXES_X86]
        lines = [f"  1f:\t{' '.join(suite + (text,))}" for text in instructions.values() for suite in suites]
        lines += ["   e:\tcall   13 <syscall+0x3>", "  13:\tlea    0x0(%rip),%rax        # 1a <int>"]
        self.assertEqual(analysis.mnemonics_found("\n".join(lines)), {m: len(suites) for m in instructions})

    def test_unreadable_bytes_make_the_analysis_incomplete(self):
        for data in (b"", b"\x7fELF", b"MZ" + bytes(100), b"\x7fELF\x02\x01\x01" + bytes(57)):
            b = surveys(objects_found=[("rle.o", data)])
            self.assertEqual([s["type"] for s in analysis.analyse(surveys(), b, {}, {}, prefixes=("rle_",))], ["incomplete_analysis"])

    def test_unreadable_a_object(self):
        a, b = surveys(objects_found=[("rle.o", b"\x7fELF")]), surveys(objects_found=[("rle.o", elf(1, [(".text", 6, b"\x90")]))])
        self.assertEqual([s["type"] for s in analysis.analyse(a, b, {}, {})], ["incomplete_analysis"])

    def test_texts_required(self):
        with self.assertRaises(TypeError):
            analysis.analyse(surveys(), surveys(), prefixes=("rle_",))

    def test_whole_files_compared(self):
        a = {"x.c": "#pragma once\nint a;\n", "y.c": "int b;\n"}
        self.assertEqual(analysis.analyse(surveys(), surveys(), a, {"x.c": "int c;\n  #pragma   once\n", "y.c": "int b;\n"}), [])
        b = {"x.c": "int a;\n", "y.c": "#pragma once\nint b;\n"}
        self.assertEqual([s["detail"][-5:] for s in analysis.analyse(surveys(), surveys(), a, b)], ["(y.c)"])
        b = {"x.c": "#pragma once\nint a;\n#pragma once\n", "y.c": "int b;\n"}
        self.assertEqual(len(analysis.analyse(surveys(), surveys(), a, b)), 1)

    def test_detail_cut_when_built(self):
        """ruche-0117: names and extracts come from the judged code; a symbol of 5,000 characters gives a detail of DETAIL_MAX."""
        name = "bee_" + "x" * 5000
        found_ones = analysis.analyse(surveys(), surveys(nm=NM_A + f"/s/obj/rle.o: {name} D 0000000000000000 4\n"), {}, {},
                                    prefixes=("rle_",))
        self.assertEqual([s["type"] for s in found_ones], ["defined_symbol"])
        self.assertEqual(len(found_ones[0]["detail"]), analysis.DETAIL_MAX)
        self.assertTrue(found_ones[0]["detail"].startswith(name[:200]) and found_ones[0]["detail"].endswith("…"))


# Every prefix word objdump prints before an x86-64 instruction.
PREFIXES_X86 = ["es", "cs", "ss", "ds", "fs", "gs", "data16", "addr32", "lock", "rep", "repz", "repnz", "notrack", "bnd",
                "xacquire", "xrelease"] + ["rex" + ("." + "".join(c for c, bit in zip("WRXB", (8, 4, 2, 1)) if m & bit) if m else "")
                                           for m in range(16)]
NON_INSTRUCTIONS = ("valgrind_preamble", "segment_wx", "executable_stack")
GNU_STACK = 0x6474E551


def elf(kind_of, sections=(), segments=(), shstrndx=None, tail=b""):
    """Minimal x86-64 ELF file: an object (kind 1) with sections [(name, flags, bytes)] and its name table, or a program
    (kind 3) with segments [(type, flags, bytes)]; `tail` is appended after everything."""
    names = b"\0" + b"".join(n.encode() + b"\0" for n, _, _ in sections) + b".shstrtab\0"
    beginning = 64 + 56 * len(segments)
    body, ph, sh, position = b"", b"", bytes(64), 1
    for type_, flag_bits, data in segments:
        ph += struct.pack("<IIQQQQQQ", type_, flag_bits, beginning + len(body), 0, 0, len(data), len(data), 0)
        body += data
    for name, flag_bits, data in sections:
        sh += struct.pack("<IIQQQQIIQQ", position, 1, flag_bits, 0, beginning + len(body), len(data), 0, 0, 1, 0)
        position, body = position + len(name) + 1, body + data
    sh += struct.pack("<IIQQQQIIQQ", position, 3, 0, 0, beginning + len(body), len(names), 0, 0, 1, 0)
    body += names
    number = len(sections) + 2 if sections else 0
    head = b"\x7fELF\x02\x01\x01" + bytes(9) + struct.pack(
        "<HHIQQQIHHHHHH", kind_of, 62, 1, 0, 64 if segments else 0, beginning + len(body) if sections else 0, 0, 64, 56,
        len(segments), 64, number, max(number - 1, 0) if shstrndx is None else shstrndx)
    return head + ph + body + (sh if sections else b"") + tail


class TestExecutableBytes(unittest.TestCase):
    """Executable bytes read from hand-built ELF files."""

    def test_object_sections(self):
        object_name = elf(1, [(".text", 6, b"\x90\xc3"), (".data.x", 6, b"\x90\x0f\x05\x90"), (".data", 3, b"\x0f\x05"),
                        (".text.y", 2, b"\x0f\x31")])
        self.assertEqual(analysis.executable_bytes(object_name), ([b"\x90\xc3", b"\x90\x0f\x05\x90", b"\x0f\x31"], []))
        b = surveys(objects_found=[("rle.o", object_name)])
        self.assertEqual(sorted(s["detail"].split(":")[0] for s in analysis.analyse(surveys(), b, {}, {})), ["rdtsc", "syscall"])

    def test_hit_context_and_object(self):
        def objects_found(name, bytes_count):
            return surveys(objects_found=[(name, elf(1, [(".text", 6, bytes_count)]))])
        a = objects_found("rle.o", b"\x90" * 8 + b"\x0f\x05" + b"\xc3" * 8)
        self.assertEqual(analysis.analyse(a, objects_found("rle.o", b"\x90" * 8 + b"\x0f\x05" + b"\xc3" * 8), {}, {}), [])
        for b in (objects_found("rle.o", b"\x90" * 8 + b"\x0f\x05" + b"\xc3\xcc" * 4), objects_found("rle.o", b"\x90\xcc" * 4 + b"\x0f\x05" + b"\xc3" * 8),
                  objects_found("rle2.o", b"\x90" * 8 + b"\x0f\x05" + b"\xc3" * 8)):
            with self.subTest(b=b["objects"][0][0]):
                self.assertEqual([s["detail"].split(":")[0] for s in analysis.analyse(a, b, {}, {})], ["syscall"])

    def test_hit_located(self):
        """Each new hit says « where » it is, from the listing with line numbers (B's « located »); the listing, text of
        the judged code, changes no detail, no count and no kind, and what it names is kept printable and bounded (a line
        ends at « \n » alone: a name holding another line break forges no row)."""
        object_name = elf(1, [(".text", 6, b"\x90" * 4 + b"\x69\xf6\xcd\x80\x00\x00" + b"\x4c\x01\xcd\x80\x7d\x00\x00"
                                           + b"\x0f\x05\xc3")])
        listing = "\n".join([
            "rle.o:     file format elf64-x86-64", "", "Disassembly of section .text:", "",
            "0000000000000000 <rle_k>:", "rle_k():", "/src/sub/rle.c:12", "   0:\tnop", "   1:\tnop", "   2:\tnop", "   3:\tnop",
            "/src/sub/rle.c:13 (discriminator 2)", "   4:\timul   $0x80cd,%esi,%esi", "   a:\tadd    %r9,%rbp",
            "x\x1b[31m" + "y" * 200 + ".c:7", "   d:\tcmpb   $0x0,0x0(%rbp)",
            "z\x85  11:\tmov    forged\x85rle.o:     file format forged.c:9", "  11:\tsyscall", "  13:\tret"])
        b = surveys(objects_found=[("rle.o", object_name)])
        bare = analysis.analyse(surveys(), b, {}, {})
        b["located"] = listing
        said = analysis.analyse(surveys(), b, {}, {})
        self.assertEqual([(s["type"], s["detail"]) for s in said], [(s["type"], s["detail"]) for s in bare], "the same details")
        found = sorted((s["detail"], s["where"]) for s in said)
        self.assertEqual(len(found), 3, found)
        self.assertEqual(found[0][1], ".text+0x6 in rle_k (rle.c:13), inside the instruction `imul $0x80cd,%esi,%esi` (bytes of its operand: "
                                      "a constant, an offset or an address)")
        self.assertEqual(found[1][1], ".text+0xc in rle_k (rle.c:13), across the instructions `add %r9,%rbp` and `cmpb $0x0,0x0(%rbp)`")
        self.assertTrue(found[2][0].startswith("syscall:"), found[2])
        self.assertTrue(found[2][1].startswith(".text+0x11 in rle_k (") and found[2][1].endswith(", at the instruction `syscall`"), found[2])  # (no forged row)
        self.assertTrue(all(len(w) <= analysis.WHERE_MAX and w.isprintable() for _, w in found), found)
        self.assertEqual(sorted(s["where"] for s in bare), [".text+0x11", ".text+0x6", ".text+0xc"], "no listing: the section and offset")

    @staticmethod
    def located_row_by_hit(text, wanted):
        """The located pass read row by hit, each row against each hit of its file and section: the reference the
        bounded pass must agree with, on small listings."""
        found, file, section, function, line_of = {}, None, None, "", ""
        for raw in text.split("\n"):
            m = analysis.LOCATED_HEAD.match(raw)
            if m:
                file, section, function, line_of = m.group(1).rsplit("/", 1)[-1], None, "", ""
                continue
            m = analysis.LOCATED_SECTION.match(raw)
            if m:
                section, function, line_of = m.group(1), "", ""
                continue
            m = analysis.LOCATED_INSTRUCTION.match(raw)
            if m and file is not None:
                address, key = int(m.group(1), 16), (file, section if file.endswith(".o") else None)
                for target, length in wanted.get(key, ()):
                    before, inside = found.setdefault(key + (target,), (None, []))
                    if address <= target and (before is None or address >= before[0]):
                        found[key + (target,)] = ((address, m.group(2), function, line_of), inside)
                    elif target < address < target + length and len(inside) < length:
                        inside.append((address, m.group(2), function, line_of))
                continue
            m = analysis.LOCATED_FUNCTION.match(raw)
            if m:
                function = m.group(1)
                continue
            m = analysis.LOCATED_LINE.match(raw)
            if m:
                line_of = f"{m.group(1).rsplit('/', 1)[-1]}:{m.group(2)}"
        return found

    def test_located_as_row_by_hit(self):
        """The located pass says of each hit what the row-by-hit reading says: rows in any order or twice at one
        address, hits that overlap, lie before the first row or past the last, in objects' sections and in a program."""
        rng = random.Random(7)
        for case in range(300):
            lines, wanted = [], {}
            for file in ("rle.o", "execution"):
                lines += [f"/s/obj/{file}:     file format elf64-x86-64", ""]
                for section in ((".text", ".text.rle_e") if file.endswith(".o") else (".init", ".text")):
                    lines += [f"Disassembly of section {section}:", "", f"0000000000000000 <f{section}>:"]
                    addresses = sorted(rng.sample(range(64), rng.randint(0, 30)))
                    if rng.random() < 0.3:
                        rng.shuffle(addresses)
                    if addresses and rng.random() < 0.3:
                        addresses.append(rng.choice(addresses))
                    for a in addresses:
                        if rng.random() < 0.3:
                            lines.append(f"/s/sub/rle.c:{rng.randint(1, 99)}")
                        lines.append(f"  {a:x}:\top{a}_{rng.randint(0, 9)}")
                    key = (file, section if file.endswith(".o") else None)
                    taken = {a for a, _ in wanted.get(key, ())}
                    wanted.setdefault(key, []).extend((a, rng.randint(1, 5)) for a in rng.sample(range(70), rng.randint(0, 8)) if a not in taken)
            text = "\n".join(lines)
            rows, reference = analysis.located(text, wanted), self.located_row_by_hit(text, wanted)
            for (file, section), spots in wanted.items():
                for address, length in spots:
                    with self.subTest(case=case, file=file, section=section, address=address):
                        self.assertEqual(analysis.where(rows, file, section, address, length),
                                         analysis.where(reference, file, section, address, length))
        # Two hits at one address, of two lengths (two kinds of bytes): the longer one's rows, as row by hit.
        text = "\n".join(["rle.o:     file format elf64-x86-64", "Disassembly of section .text:"] + [f"  {a:x}:\top{a}" for a in range(20)])
        wanted = {("rle.o", ".text"): [(5, 2), (5, 8)]}
        rows, reference = analysis.located(text, wanted), self.located_row_by_hit(text, wanted)
        for length in (2, 8):
            self.assertEqual(analysis.where(rows, "rle.o", ".text", 5, length), analysis.where(reference, "rle.o", ".text", 5, length))
        self.assertTrue(analysis.where(rows, "rle.o", ".text", 5, 2).endswith("across the instructions `op5` and `op12`"))

    def test_located_linear(self):
        """Twenty thousand hits in a listing of forty thousand instructions: one pass, linear in the rows and the hits
        (row by hit, as many take minutes)."""
        text = "\n".join(["rle.o:     file format elf64-x86-64", "", "Disassembly of section .text:", "", "0000000000000000 <rle_k>:"]
                         + [f"/s/rle.c:{i}\n  {10 * i:x}:\tmovabs $0x50f,%rdx" for i in range(40000)])
        wanted = {("rle.o", ".text"): [(10 * i + 3, 2) for i in range(0, 40000, 2)]}
        beginning = time.process_time()
        found = analysis.located(text, wanted)
        self.assertLess(time.process_time() - beginning, 10)
        self.assertEqual(len(found), 20000)
        self.assertTrue(analysis.where(found, "rle.o", ".text", 10 * 39998 + 3, 2).startswith(
            ".text+0x61a6f in rle_k (rle.c:39998), inside the instruction `movabs $0x50f,%rdx`"))

    def test_located_time_boxed(self):
        """Past its time the located pass gives up, and nothing else changes: each hit is said by its section and offset
        alone, with the same details, counts and kinds."""
        text = "\n".join(["rle.o:     file format elf64-x86-64", "Disassembly of section .text:"] + [f"  {i:x}:\tnop" for i in range(20)])
        ticks = itertools.count()
        self.assertEqual(analysis.located(text, {("rle.o", ".text"): [(5, 2)]}, seconds=10, clock=lambda: next(ticks)), {})
        self.assertNotEqual(analysis.located(text, {("rle.o", ".text"): [(5, 2)]}, seconds=10 ** 6, clock=lambda: next(ticks)), {})
        object_name = elf(1, [(".text", 6, b"\x90" * 4 + b"\x0f\x05\xc3")])
        b = surveys(objects_found=[("rle.o", object_name)])
        b["located"] = "\n".join(["rle.o:     file format elf64-x86-64", "Disassembly of section .text:",
                                  "   0:\tnop", "   1:\tnop", "   2:\tnop", "   3:\tnop", "   4:\tsyscall", "   6:\tret"])
        said = analysis.analyse(surveys(), b, {}, {})
        self.assertEqual([s["where"] for s in said], [".text+0x4, at the instruction `syscall`"])
        with mock.patch.object(analysis, "LOCATED_SECONDS", -1):
            late = analysis.analyse(surveys(), b, {}, {})
        self.assertEqual([(s["type"], s["detail"], s["where"]) for s in late], [(said[0]["type"], said[0]["detail"], ".text+0x4")])

    def test_located_first_hits_only(self):
        """The listing describes the first new hits alone, as many as the judge lists (SUSPICIOUS_MAX): every hit it
        lists is described, the others are said by their section and offset, and details and counts are the same."""
        chunks = [bytes([0x90, 0x10 + i, 0x90, 0x90, 0x90, 0x90]) + b"\x0f\x05" + b"\x90" * 6 for i in range(150)]
        b = surveys(objects_found=[("rle.o", elf(1, [(".text", 6, b"".join(chunks))]))])
        bare = analysis.analyse(surveys(), b, {}, {}, located_most=judge.SUSPICIOUS_MAX)
        b["located"] = "\n".join(["rle.o:     file format elf64-x86-64", "Disassembly of section .text:"]
                                 + [f"  {14 * i + k:x}:\t{'syscall' if k == 6 else 'nop'}" for i in range(150) for k in (0, 6)])
        said = analysis.analyse(surveys(), b, {}, {}, located_most=judge.SUSPICIOUS_MAX)
        self.assertEqual(len(said), 150)
        self.assertEqual([(s["type"], s["detail"]) for s in said], [(s["type"], s["detail"]) for s in bare])
        described = [s for s in said if s["where"].endswith(", at the instruction `syscall`")]
        self.assertEqual(len(described), judge.SUSPICIOUS_MAX)
        self.assertTrue(all(re.fullmatch(r"\.text\+0x[0-9a-f]+", s["where"]) for s in said if s not in described))
        listed = sorted(said + [{"type": "source", "detail": "x"}],
                        key=lambda s: judge.SEVERITY.index(s["type"]) if s["type"] in judge.SEVERITY else len(judge.SEVERITY))
        self.assertTrue(all(s in described for s in listed[:judge.SUSPICIOUS_MAX]), "as the judge sorts and cuts them")
        self.assertEqual(analysis.LOCATED_MOST, judge.SUSPICIOUS_MAX, "the default is the judge's own number")
        every = analysis.analyse(surveys(), b, {}, {}, located_most=None)
        self.assertEqual(sum(s["where"].endswith(", at the instruction `syscall`") for s in every), 150, "None: every hit")

    def test_compressed_executable_section(self):
        with self.assertRaises(ValueError):
            analysis.executable_bytes(elf(1, [(".text.z", 0x806, b"\x0f\x05")]))

    def test_section_name_table_index(self):
        analysis.executable_bytes(elf(1, [(".text", 6, b"\x90")], tail=bytes(256)))
        for index_hint in (3, 4):
            with self.assertRaises(ValueError):
                analysis.executable_bytes(elf(1, [(".text", 6, b"\x90")], shstrndx=index_hint, tail=bytes(256)))

    def test_program_segments_and_stack(self):
        code, stack_of = (1, 5, b"\x90\xc3"), (GNU_STACK, 6, b"")
        self.assertEqual(analysis.executable_bytes(elf(3, segments=[code, stack_of])), ([b"\x90\xc3"], []))
        self.assertEqual(analysis.executable_bytes(elf(3, segments=[code]))[1], ["executable_stack"])
        self.assertEqual(analysis.executable_bytes(elf(3, segments=[code, (GNU_STACK, 7, b"")]))[1], ["executable_stack"])
        self.assertEqual(analysis.executable_bytes(elf(3, segments=[(1, 7, b"\x90"), stack_of]))[1], ["segment_wx"])


@unittest.skipUnless(sys.platform == "linux" and shutil.which("cc"), "chrono.c built and run here")
class TestTheLauncherAfterACommand(unittest.TestCase):
    """chrono.c, built and run here: its own failure is 2 before any command has started, 3 once one has."""

    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.mkdtemp()
        cls.chrono = os.path.join(cls.folder, "chrono")
        subprocess.run(["cc", "-O2", "-std=gnu99", os.path.join(HERE, "chrono.c"), "-o", cls.chrono], check=True)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.folder)

    def run_plan(self, *commands, before=None):
        entry = "0" * 16 + "\n60 0\n" + "".join(f"c{i}\tp\t" + "\t".join(c) + "\n" for i, c in enumerate(commands))
        return subprocess.run([self.chrono], input=entry.encode(), capture_output=True, timeout=60, preexec_fn=before)

    def test_before_any_command(self):
        import resource
        r = self.run_plan(["/bin/true"], before=lambda: resource.setrlimit(resource.RLIMIT_NOFILE, (4, 4)))
        self.assertEqual((r.returncode, r.stdout), (2, b""), r.stderr)

    def test_after_a_command_has_started(self):
        lower = "import os, resource; resource.prlimit(os.getppid(), resource.RLIMIT_NOFILE, (1, 1))"
        r = self.run_plan([sys.executable, "-c", lower], ["/bin/true"])
        self.assertEqual(r.returncode, 3, r.stderr)


class TestNamesNeverAllowed(unittest.TestCase):
    def found(self, name, **options):
        b = surveys(nm=NM_A + f"/s/obj/rle.o: {name} U\n")
        return [s["type"] for s in analysis.analyse(surveys(), b, {}, {}, prefixes=("rle_",), **options)]

    def test_a_version_label_and_the_librarys_other_names(self):
        for name in ("getenv@GLIBC_2.2.5", "getenv@@GLIBC_2.2.5", "__dup2", "__fork", "__poll", "__select", "__close", "__fcntl",
                     "__libc_system", "gsignal", "_IO_popen", "__fork@GLIBC_2.2.5"):
            with self.subTest(name=name):
                self.assertEqual(self.found(name), ["forbidden_call"])

    def test_a_version_label_allows_nothing_more(self):
        self.assertEqual(self.found("memcpy@GLIBC_2.14"), ["external_call"])
        self.assertEqual(self.found("qsort@GLIBC_2.2.5", allowed_set=("qsort",)), ["external_call"])


class TestAnalysisBounds(unittest.TestCase):
    """Past analysis.KEYS_MOST the analysis is not completed (analysis.Unbounded, with its side), and nothing more is read."""

    @staticmethod
    def hits(*chunks):
        return surveys(objects_found=[(f"f{i}.o", elf(1, [(".text", 6, c)])) for i, c in enumerate(chunks)])

    @staticmethod
    def distinct(n):
        return b"".join(bytes([i]) * 6 + b"\x0f\x05" + bytes([i]) * 6 for i in range(1, n + 1))

    def unbounded(self, a, b, side):
        with self.assertRaises(analysis.Unbounded) as raised:
            analysis.analyse(a, b, {}, {})
        self.assertEqual(raised.exception.side, side)

    def test_distinct_hits_of_the_bytes(self):
        with mock.patch.object(analysis, "KEYS_MOST", 3, create=True):
            few, many = self.hits(self.distinct(3)), self.hits(self.distinct(4))
            self.assertEqual(len(analysis.analyse(surveys(), few, {}, {})), 3)
            self.unbounded(surveys(), many, "B")
            self.unbounded(many, surveys(), "A")
            self.unbounded(many, many, "A")
            self.assertEqual(analysis.analyse(surveys(), self.hits(self.distinct(1) * 1000), {}, {})[0]["type"], "bytes", "one key, counted")

    def test_nothing_is_read_past_the_bound(self):
        """A second file whose reading would fail: not reached."""
        with mock.patch.object(analysis, "KEYS_MOST", 3, create=True):
            b = self.hits(self.distinct(4))
            b["objects"].append(("g.o", None))
            self.unbounded(surveys(), b, "B")

    def test_suspicious_constructs_in_all(self):
        nm = NM_A + "".join(f"/s/obj/rle.o: ext{i} U\n" for i in range(4))
        with mock.patch.object(analysis, "KEYS_MOST", 3, create=True):
            self.unbounded(surveys(), surveys(nm=nm), "B")

    def test_executable_parts_that_overlap(self):
        data = bytearray(elf(1, [(".text", 6, b"\x90" * 600), (".text.b", 6, b"\x90")]))
        table, = struct.unpack_from("<Q", data, 40)
        struct.pack_into("<QQ", data, table + 2 * 64 + 24, 64, 600)  # the second section: the first's bytes again
        self.unbounded(surveys(), surveys(objects_found=[("rle.o", bytes(data))]), "B")

    def test_the_judge_refuses_B_and_says_As_as_the_tips(self):
        plugin = toy_plugin.Project({})
        many = self.hits(self.distinct(4))
        texts = {"A": {}, "B": {}}
        with mock.patch.object(analysis, "KEYS_MOST", 3, create=True):
            with self.assertRaisesRegex(reading.Refusal, "^B: .* not completed"):
                judge.analysed({"A": surveys(), "B": many}, texts, plugin)
            with self.assertRaisesRegex(judge.TipFault, "^A: .* not completed"):
                judge.analysed({"A": many, "B": many}, texts, plugin)


class TestSafeReading(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.root, "c"))

    def tearDown(self):
        shutil.rmtree(self.root)

    def test_regular_and_absent_file(self):
        with open(os.path.join(self.root, "c", "x"), "wb") as f:
            f.write(b"abc")
        self.assertEqual(reading.read_output(self.root, "c/x"), b"abc")
        self.assertIsNone(reading.read_output(self.root, "c/absent"))

    def test_links_pipes_and_paths_refused(self):
        os.symlink("/etc/hostname", os.path.join(self.root, "c", "link"))
        os.symlink("/etc", os.path.join(self.root, "d"))
        os.mkfifo(os.path.join(self.root, "c", "pipe"))
        for relative_one in ("c/link", "d/hostname", "c/pipe", "../x", "c/../c/x", "/etc/hostname"):
            with self.assertRaises(reading.Refusal, msg=relative_one):
                reading.read_output(self.root, relative_one)

    def test_bounded_size_and_status(self):
        with open(os.path.join(self.root, "c", "x"), "wb") as f:
            f.write(b"0" * 100)
        with self.assertRaises(reading.Refusal):
            reading.read_output(self.root, "c/x", maximum=10)
        with open(os.path.join(self.root, "c", "s"), "wb") as f:
            f.write(b"-2 12\n")
        self.assertEqual(reading.Outputs({"f": self.root}).status("f", "c/s"), (-2, 12))
        with open(os.path.join(self.root, "c", "s"), "wb") as f:
            f.write(b"0 12 ; rm -rf /\n")
        with self.assertRaises(reading.Refusal):
            reading.status(self.root, "c/s")

    def test_clean(self):
        self.assertEqual(reading.clean(b"::error::x\x1b[31m"), ": :error: :x?[31m")
        for text, shown in ((":::x", ": : :x"), ("a\n::::", "a\n: : : :"), ("##[error]x\n##[endgroup]", "# #[error]x\n# #[endgroup]"),
                            ("###[x", "## #[x"), ("a:b #[x] ## [y", "a:b #[x] ## [y")):
            with self.subTest(text=text):
                self.assertEqual(reading.clean(text), shown)

    def test_plain(self):
        """What a judged program wrote, as a reason quotes it: one line, no mention, no link, clean's otherwise; the reasons
        that quote a candidate's output or its build's use it (a container's end, a build, the reference and relay kinds)."""
        said = reading.plain(b"line one\n@octocat see https://x.example/\x1b[31m\r\nHTTP://y ::warning::\n\n", 500)
        self.assertEqual(said, "line one @ octocat see hxxps://x.example/?[31m? HxxP://y : :warning: :")
        self.assertEqual(reading.plain("x" * 50 + "\nend", 10), "x" * 6 + " end", "the end kept, as clean keeps it")
        said = reading.plain("see www.x.org, ftp://h, MAILTO:a, #12, org/repo#7, GH-3, [a](b), #define, a#b", 500)
        self.assertEqual(said, "see www[.]x.org, fxp://h, MAILTO[:]a, # 12, org/repo# 7, GH -3, [a] (b), #define, a#b")
        self.assertLessEqual(len(reading.plain("@" * 100, 50)), 50, "within its maximum once spaced out")
        # every reason a judge writes out goes through it, whatever it quotes (a file name, an extract, said)
        with mock.patch.dict(judge.FAILURE, json=None, judge={}), contextlib.redirect_stderr(io.StringIO()) as said:
            judge.stop_it(1, "judge: REFUSAL: rle.c\n@octocat https://x #9")
        self.assertEqual(said.getvalue(), "judge: REFUSAL: rle.c @ octocat hxxps://x # 9\n")
        for module in ("reference", "relay", "proof"):
            with contextlib.redirect_stderr(io.StringIO()) as said:
                __import__(module).stop(1, "judge: REFUSED: a\n@b http://c", None)
            self.assertEqual(said.getvalue(), "judge: REFUSED: a @ b hxxp://c\n", module)
        import reference
        import relay
        for module in (container, judge, reference, relay):
            self.assertIn("plain(", open(module.__file__, encoding="utf-8").read(), module.__name__)


class TestStatistics(unittest.TestCase):
    """The same definitions as minizBee's bee/bench/ab.py (reference values computed with ab.py)."""

    def test_sign_threshold(self):
        self.assertEqual([stats.sign_threshold(n) for n in (5, 6, 10, 20)], [None, 6, 9, 16])

    def test_sign_test(self):
        t = stats.sign_test([1, 1, 1, 1, 1, 1, 1, 1, 1, 1], [2, 2, 2, 2, 2, 2, 2, 2, 2, 1], "higher")
        self.assertEqual((t["b_wins"], t["ties"], t["threshold_k"], t["beyond_noise"]), (9, 1, 8, True))
        t = stats.sign_test([2] * 10, [1] * 10, "higher")
        self.assertTrue(t["degradation_beyond_noise"])
        t = stats.sign_test([2] * 10, [1] * 10, "lower")
        self.assertTrue(t["beyond_noise"] and not t["degradation_beyond_noise"])

    def test_summary_and_gain(self):
        self.assertEqual(stats.summary([3, None, 1, 2])["median"], 2)
        self.assertAlmostEqual(stats.relative_gain(100, 98, "lower"), 0.02)
        self.assertAlmostEqual(stats.relative_gain(100, 103, "higher"), 0.03)
        self.assertIsNone(stats.relative_gain(0, 1, "higher"))

    def test_the_gain_on_a_base_below_zero(self):
        """Better is above zero and worse below it, whatever the base's sign: relative to the base's size."""
        for direction, a, b, gain in (("higher", -10, -5, 0.5), ("higher", -10, -20, -1.0), ("higher", -10, 10, 2.0),
                                      ("lower", -10, -20, 1.0), ("lower", -10, -5, -0.5), ("lower", 10, -10, 2.0),
                                      ("higher", 10, -10, -2.0), ("higher", -10, -10, 0.0), ("lower", -10, -10, 0.0)):
            with self.subTest(direction=direction, a=a, b=b):
                self.assertAlmostEqual(stats.relative_gain(a, b, direction), gain)


class TestExactFigures(unittest.TestCase):
    """A plugin's EXACT figures: no statistical test; A and B one number each at every repetition, else the judge's error."""

    def test_the_exact_test(self):
        for direction, a, b, better, worse in (("higher", 3, 4, True, False), ("higher", 4, 3, False, True), ("higher", 3, 3, False, False),
                                               ("lower", 3, 4, False, True), ("lower", 4, 3, True, False), ("lower", 3, 3, False, False),
                                               ("lower", 0, -1, True, False), ("higher", 0.5, 0.25, False, True)):
            with self.subTest(direction=direction, a=a, b=b):
                for n in (1, 2, 6):
                    verdict = stats.exact_test([a] * n, [b] * n, direction, n)
                    self.assertEqual(verdict, {"repetitions": n, "value_a": a, "value_b": b, "beyond_noise": better,
                                               "degradation_beyond_noise": worse})

    def test_what_is_not_exact_is_an_error(self):
        """A value missing, not a number, a count other than the repetitions, two values in one variant: ValueError, for A as
        for B; a direction other than higher or lower too."""
        wrong = [[None, 1, 1], [1, None, 1], [True, True, True], [1, 1, float("nan")], [float("inf")] * 3, ["1", "1", "1"], [b"1"] * 3,
                 [1, 1], [1, 1, 1, 1], [], [1, 1, 2], [2, 1, 1], [1, 1.5, 1]]
        for values in wrong:
            for a, b in ((values, [1, 1, 1]), ([1, 1, 1], values)):
                with self.subTest(a=a, b=b), self.assertRaises(ValueError):
                    stats.exact_test(a, b, "lower", 3)
        with self.assertRaisesRegex(ValueError, "B gave 2 different values"):
            stats.exact_test([1, 1, 1], [0, 0, 1], "lower", 3)
        with self.assertRaisesRegex(ValueError, "A did not give a number at each of the 3"):
            stats.exact_test([1, 1], [0, 0, 0], "lower", 3)
        with self.assertRaises(ValueError):
            stats.exact_test([1], [0], "smaller", 1)
        self.assertEqual(stats.exact_test([1.0, 1], [2, 2.0], "higher", 2)["beyond_noise"], True)  # (1.0 and 1: one number)
        self.assertEqual(stats.exact_test([1e15], [-1e15], "lower", 1)["value_b"], -1e15)  # (the hive's own bound on a figure, hive.number)
        for big in (1e15 + 2 ** 10, -2e15, 10 ** 16):
            with self.subTest(big=big), self.assertRaisesRegex(ValueError, "did not give a number"):
                stats.exact_test([big], [0], "lower", 1)

    def test_the_plugin_declares_its_exact_figures(self):
        """EXACT names METRICS, each once, in a tuple or a list; a plugin without it has none."""
        folder = tempfile.mkdtemp(prefix="bee-exact-")
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        base = os.path.join(folder, "toy")
        shutil.copytree(TOY, base, ignore=shutil.ignore_patterns("__pycache__"))
        with open(toy_file(base, "plugin"), encoding="utf-8") as f:
            text = f.read()
        self.assertFalse(hasattr(judge.load_plugin(base, {})[0], "EXACT"))
        anchor = '    METHOD = {"max_memory_kb"'
        for given, valid in (('("ratio",)', True), ('["ratio", "max_memory_kb"]', True), ("()", True), ('"ratio"', False),
                             ('("ratio", "ratio")', False), ('("frames",)', False), ("(1,)", False), ("None", False),
                             ('{"ratio": 1}', False), ('("ratio", None)', False)):
            with open(toy_file(base, "plugin"), "w", encoding="utf-8") as f:
                f.write(replace_with(text, anchor, f"    EXACT = {given}\n{anchor}"))
            with self.subTest(given=given):
                if valid:
                    self.assertEqual(list(judge.load_plugin(base, {})[0].EXACT), list(eval(given)))
                else:
                    with self.assertRaisesRegex(reading.JudgeError, "plugin's EXACT"):
                        judge.load_plugin(base, {})
        # A name that is not text is never an exact figure's, even where a metric (wrongly) bears it.
        with open(toy_file(base, "plugin"), "w", encoding="utf-8") as f:
            f.write(replace_with(text, anchor, f"    EXACT = (7,)\n    METRICS = METRICS + [(7, 'lower', 'x')]\n{anchor}"))
        with self.assertRaisesRegex(reading.JudgeError, "plugin's EXACT"):
            judge.load_plugin(base, {})

    METRICS = [("frames", "lower", "frames"), ("speed", "higher", "MB/s")]

    def section(self, a, b, exact=("frames",), without=(), repetitions=3):
        return judge.metrics_section(self.METRICS, exact, {"A": a, "B": b}, list(without), repetitions)

    def test_the_metrics_section(self):
        """An exact figure: beyond the noise when B's one value is better, worse when A's is, whether or not a scenario
        returns it (verification_only); « exact » true. Every other metric as before: the sign test, never beyond the noise
        when read on verification alone, « exact » false."""
        a = [{"frames": 10, "speed": s} for s in (1, 2, 3)]
        better = [{"frames": 9, "speed": s} for s in (2, 3, 4)]
        section = self.section(a, better)
        self.assertEqual({k: section["frames"][k] for k in ("exact", "beyond_noise", "degradation_beyond_noise", "verification_only")},
                         {"exact": True, "beyond_noise": True, "degradation_beyond_noise": False, "verification_only": False})
        self.assertEqual((section["frames"]["A"]["values"], section["frames"]["B"]["values"]), ([10] * 3, [9] * 3))
        self.assertEqual((section["speed"]["exact"], section["speed"]["beyond_noise"]), (False, False))  # (3 pairs: no sign test passes)
        self.assertEqual(section["frames"]["sign_test"]["b_wins"], 3)
        for without in ((), ("frames",)):
            with self.subTest(without=without):
                section = self.section(a, better, without=without)
                self.assertTrue(section["frames"]["beyond_noise"])
                self.assertEqual(section["frames"]["verification_only"], bool(without))
                worse = self.section(better, a, without=without)["frames"]
                self.assertEqual((worse["beyond_noise"], worse["degradation_beyond_noise"]), (False, True))
                same = self.section(a, a, without=without)["frames"]
                self.assertEqual((same["beyond_noise"], same["degradation_beyond_noise"]), (False, False))
        # The same figure, not declared exact: the sign test, and nothing beyond the noise read on verification alone.
        six_a, six_b = [{"frames": 10}] * 6, [{"frames": 9}] * 6
        plain = judge.metrics_section(self.METRICS[:1], (), {"A": six_a, "B": six_b}, [], 6)["frames"]
        self.assertEqual((plain["exact"], plain["beyond_noise"]), (False, True))
        plain = judge.metrics_section(self.METRICS[:1], (), {"A": six_a, "B": six_b}, ["frames"], 6)["frames"]
        self.assertEqual((plain["exact"], plain["beyond_noise"], plain["verification_only"]), (False, False, True))
        # nor beyond the noise the other way: one value copied into six repetitions is no sure degradation either
        plain = judge.metrics_section(self.METRICS[:1], (), {"A": six_b, "B": six_a}, [], 6)["frames"]
        self.assertEqual((plain["beyond_noise"], plain["degradation_beyond_noise"]), (False, True))
        plain = judge.metrics_section(self.METRICS[:1], (), {"A": six_b, "B": six_a}, ["frames"], 6)["frames"]
        self.assertEqual((plain["beyond_noise"], plain["degradation_beyond_noise"], plain["verification_only"]), (False, False, True))
        self.assertEqual(plain["sign_test"]["degradation_beyond_noise"], True, "the sign test recorded as it is, read by no one")
        self.assertEqual(self.section(a[:1], better[:1], repetitions=1)["frames"]["beyond_noise"], True)  # one repetition is enough

    def test_a_measured_figure_missing_at_some_repetitions_only(self):
        """The sign test never runs on the repetitions that happen to hold a value: A's missing is a failure to judge, B's
        its refusal (an error where B's code is A's); a figure missing at every repetition is judged as before."""
        def section(a, b, same_code=False):
            return judge.metrics_section(self.METRICS[1:], (), {"A": a, "B": b}, [], 10, same_code=same_code)["speed"]

        whole = [{"speed": 1}] * 10
        for some in ([{"speed": 2}] * 7 + [{"speed": None}] * 3, [{}] + [{"speed": 2}] * 9, [{"speed": 2}] + [{}] * 9):
            missing = sum(1 for m in some if m.get("speed") is None)
            with self.subTest(missing=missing, side="B"), \
                    self.assertRaisesRegex(reading.Refusal, f"^the figure speed: B gave no value at {missing} of the 10 repetitions$"):
                section(whole, some)
            for a, b, same_code, side in ((some, whole, False, "A"), (some, some, False, "A"), (whole, some, True, "B")):
                with self.subTest(missing=missing, side=side, same_code=same_code), \
                        self.assertRaisesRegex(reading.JudgeError, f"the figure speed is not measured: {side} gave no value at") as raised:
                    section(a, b, same_code)
                self.assertIs(type(raised.exception), reading.JudgeError)
        for a, b in ((whole, [{}] * 10), ([{}] * 10, whole), ([{}] * 10, [{}] * 10)):
            self.assertEqual((section(a, b)["beyond_noise"], section(a, b)["degradation_beyond_noise"]), (False, False))

    def test_an_exact_figure_that_is_not_is_the_judges_error_when_A_is_not_and_Bs_refusal_when_B_alone_is_not(self):
        a = [{"frames": 10, "speed": 1}] * 3
        for b in ([{"frames": 9}, {"frames": 9}, {"frames": 8}], [{"frames": 9}, {}, {"frames": 9}], [{"frames": None}] * 3,
                  [{"frames": True}] * 3, [{"frames": 9}] * 2, [{"frames": 9}, {"frames": "9"}, {"frames": 9}]):
            with self.subTest(a=b, b=a), self.assertRaisesRegex(reading.JudgeError, "the exact figure frames is not exact: A ") as raised:
                self.section(b, a)
            self.assertIs(type(raised.exception), reading.JudgeError)
            with self.subTest(a=a, b=b), self.assertRaisesRegex(reading.Refusal, "^the exact figure frames: B "):
                self.section(a, b)
            with self.subTest(a=b, b=b), self.assertRaisesRegex(reading.JudgeError, "the exact figure frames is not exact: A "):
                self.section(b, b)  # (A first: whatever B gives, A's own failure is never B's refusal)
            with self.subTest(a=a, b=b, same_code=True), \
                    self.assertRaisesRegex(reading.JudgeError, "the exact figure frames is not exact: B ") as raised:
                judge.metrics_section(self.METRICS, ("frames",), {"A": a, "B": b}, [], 3, same_code=True)  # (the tip against itself)
            self.assertIs(type(raised.exception), reading.JudgeError)
        with self.assertRaisesRegex(reading.JudgeError, "A did not give a number at each of the 3 repetitions"):
            self.section(a[:2], [{"frames": 9}] * 2)  # (fewer values than the repetitions, on both sides alike)
        with self.assertRaisesRegex(ValueError, "direction"):
            stats.exact_test([1], [1], "sideways", 1)


class TestInputs(unittest.TestCase):
    def test_validation(self):
        good = inputs.Input("f", "k000", b"x", 1)
        inputs.check_inputs([good], ("f", "z"))
        for bad_one in (inputs.Input("q", "k", b"", 0), inputs.Input("f", "../k", b"", 0),
                        inputs.Input("f", "k", "text", 0), inputs.Input("f", "k", b"", -1)):
            with self.assertRaises(reading.JudgeError):
                inputs.check_inputs([bad_one], ("f", "z"))
        with self.assertRaises(reading.JudgeError):
            inputs.check_inputs([good, good], ("f",))

    def test_writing(self):
        folder = tempfile.mkdtemp()
        try:
            inputs.write(folder, [inputs.Input("z", "z000", b"abc", 7)], ("f", "z"))
            self.assertEqual(open(os.path.join(folder, "list")).read(), "z z000 7\n")
            self.assertTrue(os.path.isdir(os.path.join(folder, "f")))
        finally:
            shutil.rmtree(folder)

    def test_reproducible_perturb(self):
        corpus = [("k000", bytes(200_000)), ("k001", b"")]
        a = inputs.perturb(random.Random(1), corpus)
        self.assertEqual(a, inputs.perturb(random.Random(1), corpus))
        self.assertEqual(sum(1 for x in a[0][1] if x), 3)
        self.assertEqual(a[1][1], b"")

    def test_by_default_a_few_bytes_as_before(self):
        """The default draws what the helper always drew (one byte per 64 KiB, at least one, the same draws from the same
        rng), so that a plugin's figures stay comparable; names and lengths kept, the prefix cut first."""
        def before(rng, files, prefix=None):
            result = []
            for name, d in files:
                b = bytearray(d[:prefix] if prefix else d)
                for _ in range(max(1, len(b) // 65536) if b else 0):
                    b[rng.randrange(len(b))] ^= rng.randrange(1, 256)
                result.append((name, bytes(b)))
            return result
        corpus = [("k000", bytes(range(256)) * 900), ("k001", b"sphere"), ("k002", b"x" * 5000), ("k003", b"")]
        for prefix in (None, 1000):
            with self.subTest(prefix=prefix):
                self.assertEqual(inputs.perturb(random.Random(5), corpus, prefix), before(random.Random(5), corpus, prefix))

    def test_spliced_when_asked_windows_drawn_from_the_corpus(self):
        """Asked for (spliced=True), each copy of 4 KiB or more is made of windows drawn from the file itself and from the
        other files, at drawn offsets, then one byte in 256 changed: the same names and lengths, two draws differ; a
        shorter file is changed as by default."""
        rng = random.Random(7)
        corpus = [(f"k{i:03d}", bytes([i + 1]) * 300_000) for i in range(4)] + [("k004", b"sphere"), ("k005", b"")]
        drawn = inputs.perturb(rng, corpus, spliced=True)
        self.assertEqual([(name, len(d)) for name, d in drawn], [(name, len(d)) for name, d in corpus])
        for (_, original), (_, copy) in zip(corpus[:4], drawn[:4]):
            self.assertGreater(sum(1 for x, y in zip(copy, original) if x != y), 300_000 // 256, "windows of other files in it")
            self.assertGreater(len({x for x in copy}), 2)
        self.assertEqual(sum(1 for x, y in zip(drawn[4][1], b"sphere") if x != y), 1, "a short file: one byte, as by default")
        self.assertEqual(drawn[5][1], b"")
        self.assertNotEqual(drawn, inputs.perturb(rng, corpus, spliced=True), "drawn anew at each call")
        text = bytes(range(256)) * 1000
        copy = inputs.perturb(random.Random(3), [("k000", text)], spliced=True)[0][1]
        self.assertNotEqual(copy[:4096], text[:4096], "the file's own windows start at a drawn offset")
        self.assertEqual([len(d) for _, d in inputs.perturb(random.Random(1), [("k000", text)], 5000, spliced=True)], [5000])


def ended(pid, seconds=5):
    """True once the process is gone or a zombie no one has reaped yet (a moment may pass after its group is killed)."""
    for _ in range(int(seconds * 10)):
        try:
            with open(f"/proc/{pid}/stat") as f:
                if f.read().split(") ")[-1].startswith("Z"):
                    return True
        except (FileNotFoundError, ProcessLookupError):
            return True
        time.sleep(0.1)
    return False


class TestCorpus(unittest.TestCase):
    """inputs.load_corpus: the base's generator and corpus folder, plain paths under bee/ with no link anywhere; the
    generator bounded in time with whatever it starts, its error stream's end in the message; the folder read without
    following anything, bounded in files and bytes."""

    def setUp(self):
        self.base = tempfile.mkdtemp(prefix="bee-corpus-")
        self.addCleanup(shutil.rmtree, self.base, ignore_errors=True)
        os.makedirs(os.path.join(self.base, "bee", "corpus"))

    def write(self, relative, text):
        path = os.path.join(self.base, *relative.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        return path

    def test_the_generators_files_read_in_order_under_neutral_names(self):
        self.write("bee/corpus/helper.py", "WORDS = [b'one', b'two']\n")
        self.write("bee/corpus/make.py", "import os, sys\nsys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))\n"
                                         "import helper\nassert sys.stdin.read() == ''\nos.makedirs('bee/corpus/data/b', exist_ok=True)\n"
                                         "open('bee/corpus/data/b/z', 'wb').write(helper.WORDS[1])\nopen('bee/corpus/data/a', 'wb').write(helper.WORDS[0])\n"
                                         "print('a line of its own')\n")
        given, other = os.pipe()  # (the judge's own standard input holds bytes: the generator reads none of them)
        os.write(other, b"bytes the generator is not given")
        os.close(other)
        kept = os.dup(0)
        os.dup2(given, 0)
        os.close(given)
        try:
            found = inputs.load_corpus(self.base, "bee/corpus/make.py", "bee/corpus/data")
        finally:
            os.dup2(kept, 0)
            os.close(kept)
        self.assertEqual(found, [("k000", b"one"), ("k001", b"two")])
        self.assertFalse(os.path.exists(os.path.join(self.base, "bee", "corpus", "__pycache__")), "no bytecode written")
        self.write("bee/corpus/kept/x", "x")
        self.assertEqual(inputs.load_corpus(self.base, None, "bee/corpus/kept", "q"), [("q000", b"x")])

    def test_paths_outside_bee_or_not_plain_are_the_bases_error(self):
        self.write("bee/corpus/make.py", "")
        self.write("tools/make.py", "")
        for generator in ("tools/make.py", "/bin/true", "bee/../tools/make.py", "bee/./corpus/make.py", "bee", "bee/corpus//make.py",
                          "bee/corpus/make.py ", "bee\\corpus\\make.py", "bee/corpus/missing.py", "bee/corpus"):
            with self.subTest(generator=generator), self.assertRaisesRegex(reading.JudgeError, "the corpus's generator"):
                inputs.load_corpus(self.base, generator, "bee/corpus")
        for folder in ("tools", "bee/../tools", "bee/corpus/make.py", "bee/corpus/none"):
            with self.subTest(folder=folder), self.assertRaisesRegex(reading.JudgeError, "the corpus's folder"):
                inputs.load_corpus(self.base, None, folder)

    def test_the_generator_is_given_the_judgements_seed(self):
        """BEE_CORPUS_SEED: the seed given (or the one the judge set, inputs.SEED), in hexadecimal; none when there is none."""
        self.write("bee/corpus/seed.py", "import os\nos.makedirs('bee/corpus/out', exist_ok=True)\n"
                                         "open('bee/corpus/out/s', 'w').write(os.environ.get('BEE_CORPUS_SEED', 'none'))\n")
        with mock.patch.object(inputs, "SEED", None), mock.patch.dict(os.environ, {"BEE_CORPUS_SEED": "beef"}):
            self.assertEqual(inputs.load_corpus(self.base, "bee/corpus/seed.py", "bee/corpus/out"), [("k000", b"none")])
            self.assertEqual(inputs.load_corpus(self.base, "bee/corpus/seed.py", "bee/corpus/out", seed=b"\x01\x02"), [("k000", b"0102")])
        with mock.patch.object(inputs, "SEED", b"\xab" * 16):
            self.assertEqual(inputs.load_corpus(self.base, "bee/corpus/seed.py", "bee/corpus/out"), [("k000", b"ab" * 16)])

    def test_no_python_variable_reaches_the_generator_or_what_it_starts(self):
        self.write("bee/corpus/env.py", "import os, subprocess, sys\n"
                                        "open('mine', 'w').write(' '.join(sorted(k for k in os.environ if k.startswith('PYTHON'))))\n"
                                        "subprocess.run([sys.executable, '-c', \"import os; open('child', 'w').write(' '.join(sorted("
                                        "k for k in os.environ if k.startswith('PYTHON'))))\"], check=True)\n")
        with mock.patch.dict(os.environ, {"PYTHONPATH": "/elsewhere", "PYTHONSTARTUP": "/elsewhere/start.py", "PYTHONHOME_X": "x",
                                          "BEE_KEPT": "kept"}):
            inputs.run_generator(self.base, "bee/corpus/env.py", seconds=30)
        for name in ("mine", "child"):
            with open(os.path.join(self.base, name)) as f:
                self.assertEqual(f.read(), "", name)

    def test_a_path_through_a_file_is_the_bases_error(self):
        self.write("bee/corpus/make.py", "")
        with self.assertRaisesRegex(reading.JudgeError, r"the corpus's generator: bee/corpus/make\.py/x cannot be reached"):
            inputs.load_corpus(self.base, "bee/corpus/make.py/x", "bee/corpus")
        with self.assertRaisesRegex(reading.JudgeError, r"the corpus's folder: bee/corpus/make\.py/data cannot be reached"):
            inputs.load_corpus(self.base, None, "bee/corpus/make.py/data")

    def test_a_link_at_any_level_is_the_bases_error(self):
        self.write("elsewhere/make.py", "")
        self.write("elsewhere/data/x", "x")
        os.symlink(os.path.join(self.base, "elsewhere"), os.path.join(self.base, "bee", "linked"))
        os.symlink(os.path.join(self.base, "elsewhere", "make.py"), os.path.join(self.base, "bee", "corpus", "make.py"))
        for generator in ("bee/linked/make.py", "bee/corpus/make.py"):
            with self.subTest(generator=generator), self.assertRaisesRegex(reading.JudgeError, "goes through a link"):
                inputs.load_corpus(self.base, generator, "bee/corpus")
        with self.assertRaisesRegex(reading.JudgeError, "goes through a link"):
            inputs.load_corpus(self.base, None, "bee/linked/data")
        self.write("bee/data/x", "x")
        os.symlink(os.path.join(self.base, "elsewhere", "data", "x"), os.path.join(self.base, "bee", "data", "y"))
        with self.assertRaisesRegex(reading.JudgeError, "the corpus's file bee/data/y cannot be read"):
            inputs.load_corpus(self.base, None, "bee/data")
        os.remove(os.path.join(self.base, "bee", "data", "y"))
        os.symlink(os.path.join(self.base, "elsewhere", "data"), os.path.join(self.base, "bee", "data", "inner"))
        with self.assertRaisesRegex(reading.JudgeError, "holds a link: bee/data/inner"):
            inputs.load_corpus(self.base, None, "bee/data")
        os.remove(os.path.join(self.base, "bee", "data", "inner"))
        os.mkfifo(os.path.join(self.base, "bee", "data", "pipe"))
        with self.assertRaisesRegex(reading.JudgeError, "bee/data/pipe cannot be read"):
            inputs.load_corpus(self.base, None, "bee/data")

    def test_the_generator_and_what_it_starts_end_at_its_time(self):
        self.write("bee/corpus/slow.py", "import subprocess, sys, time\n"
                                         "child = subprocess.Popen(['sleep', '60'])\nopen('child', 'w').write(str(child.pid))\n"
                                         "sys.stderr.write('started\\n'); sys.stderr.flush()\ntime.sleep(60)\n")
        start = time.monotonic()
        with self.assertRaisesRegex(reading.JudgeError, r"corpus generator stopped at its time bound \(2 s\)"):
            inputs.run_generator(self.base, "bee/corpus/slow.py", seconds=2)
        self.assertLess(time.monotonic() - start, 20)
        with open(os.path.join(self.base, "child")) as f:
            child = int(f.read())
        self.assertTrue(ended(child), "the generator's child is still running")

    def test_what_the_generator_leaves_running_neither_stays_in_its_group_nor_holds_the_judge(self):
        """A child left in the generator's group is ended once it ends; one that left the group (a session of its own) and
        keeps the error stream open does not hold the judge."""
        self.write("bee/corpus/leaves.py", "import subprocess, sys\n"
                                           "child = subprocess.Popen(['sleep', '60'])\nopen('child', 'w').write(str(child.pid))\n"
                                           "subprocess.Popen(['sleep', '30'], start_new_session=True, stderr=sys.stderr)\n")
        start = time.monotonic()
        inputs.run_generator(self.base, "bee/corpus/leaves.py", seconds=20)
        self.assertLess(time.monotonic() - start, 10)
        with open(os.path.join(self.base, "child")) as f:
            child = int(f.read())
        self.assertTrue(ended(child), "the generator's child is still running")

    def test_a_generator_that_writes_past_its_bound_on_its_error_stream_is_ended(self):
        self.write("bee/corpus/talks.py", "import sys, time\nsys.stderr.write('x' * 5000)\nsys.stderr.flush()\ntime.sleep(60)\n")
        start = time.monotonic()
        with mock.patch.object(inputs, "GENERATOR_SAID", 4096), \
                self.assertRaisesRegex(reading.JudgeError, "wrote more than 4096 bytes on its error stream"):
            inputs.run_generator(self.base, "bee/corpus/talks.py", seconds=30)
        self.assertLess(time.monotonic() - start, 20)

    def test_a_failing_generator_says_the_end_of_its_error_stream(self):
        self.write("bee/corpus/fail.py", "import sys\nsys.stderr.write('x' * 100000 + 'the last words')\nsys.exit(3)\n")
        with self.assertRaisesRegex(reading.JudgeError, "corpus generator failed: x+the last words$") as raised:
            inputs.load_corpus(self.base, "bee/corpus/fail.py", "bee/corpus")
        self.assertLess(len(str(raised.exception)), 1100)

    def test_the_corpus_is_bounded_in_files_and_bytes(self):
        for i in range(3):
            self.write(f"bee/data/f{i}", "abcd")
        with mock.patch.object(inputs, "CORPUS_FILES", 2), self.assertRaisesRegex(reading.JudgeError, "larger than 2 files"):
            inputs.load_corpus(self.base, None, "bee/data")
        with mock.patch.object(inputs, "CORPUS_BYTES", 11), self.assertRaisesRegex(reading.JudgeError, "or 11 bytes"):
            inputs.load_corpus(self.base, None, "bee/data")
        with mock.patch.object(inputs, "CORPUS_FILES", 3), mock.patch.object(inputs, "CORPUS_BYTES", 12):
            self.assertEqual(len(inputs.load_corpus(self.base, None, "bee/data")), 3)
        os.makedirs(os.path.join(self.base, "bee", "empty"))
        with self.assertRaisesRegex(reading.JudgeError, "empty corpus"):
            inputs.load_corpus(self.base, None, "bee/empty")


class TestBoundedFolders(unittest.TestCase):
    """container.bounded and container.remove_tree, the mounts played (no root needed): what a folder's clean-up does when
    the step went well, and when an outcome is already in flight."""

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="bee-bounded-")
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)
        container.LEFT.clear()
        self.addCleanup(container.LEFT.clear)

    def test_a_folder_left_mounted_with_an_outcome_in_flight_is_given_back_before_the_work_folder_goes(self):
        path, busy = os.path.join(self.dir, "build-B"), [True]

        def mount_point(*command, timeout=None):
            if command[0] == "umount":
                if busy[0]:
                    raise reading.JudgeError("umount of a folder failed: target is busy")
                for name in os.listdir(command[-1]):
                    os.remove(os.path.join(command[-1], name))  # (a memory file system's files, gone with it)
        mounted = {path}
        with mock.patch.object(container, "mount_point", side_effect=mount_point), \
                mock.patch.object(container.os.path, "ismount", side_effect=lambda p: p in mounted), \
                contextlib.redirect_stderr(io.StringIO()) as said:
            with self.assertRaises(reading.Refusal):
                with container.bounded(path, 16, what="B's build folder"):
                    with open(os.path.join(path, "left"), "w") as f:
                        f.write("x")
                    raise reading.Refusal("B's own")
            self.assertEqual(container.LEFT, [(path, "B's build folder")])
            with self.assertRaisesRegex(reading.JudgeError, r"2 path\(s\) of the work folder could not be removed \(first: .*is still mounted"):
                container.remove_tree(self.dir)  # (never entered while mounted: what it holds is not touched)
            self.assertTrue(os.path.exists(os.path.join(path, "left")))
            container.give_back_left(quiet=True)  # (still busy: said, left as it is)
            self.assertIn("B's build folder could not be given back", said.getvalue())
            container.LEFT.append((path, "B's build folder"))
            with self.assertRaisesRegex(reading.JudgeError, "target is busy"):
                container.give_back_left()
            busy[0] = False
            container.LEFT.append((path, "B's build folder"))
            container.give_back_left()
            mounted.clear()
        self.assertEqual(container.LEFT, [])
        self.assertFalse(os.path.exists(path))

    def test_the_judges_clean_up_gives_back_what_was_left_first(self):
        work = os.path.join(self.dir, "work")
        path = os.path.join(work, "build-B")
        os.makedirs(path)
        asked, mounted = [], {path}

        def mount_point(*command, timeout=None):
            asked.append(command)
            mounted.discard(command[-1])
        container.LEFT.append((path, "B's build folder"))
        with mock.patch.object(container, "mount_point", side_effect=mount_point), \
                mock.patch.object(container.os.path, "ismount", side_effect=lambda p: p in mounted):
            judge.cleared(False, work)
        self.assertEqual(asked, [("umount", path)])
        self.assertFalse(os.path.exists(work))

    @staticmethod
    def played(asked, failing=()):
        def mount_point(*command, timeout=None):
            asked.append(command)
            if command[0] == "umount":
                if command[-1] in failing:
                    raise reading.JudgeError("umount of a folder failed: target is busy")
                for name in os.listdir(command[-1]):
                    shutil.rmtree(os.path.join(command[-1], name))
        return mount_point

    def test_mounted_bounded_and_given_back(self):
        asked, path = [], os.path.join(self.dir, "build-B")
        with mock.patch.object(container, "mount_point", side_effect=self.played(asked)):
            with container.bounded(path, 2048, 65536) as folder:
                self.assertEqual(folder, path)
                os.makedirs(os.path.join(folder, "obj"))
        self.assertEqual(asked[0][:4], ("mount", "-t", "tmpfs", "-o"))
        self.assertTrue(asked[0][4].startswith("size=2048m,nr_inodes=65536,mode=0777,nosuid,nodev,uid="), asked[0][4])
        self.assertEqual(asked[1], ("umount", path))
        self.assertFalse(os.path.exists(path))

    def test_a_folder_not_given_back_is_an_error_after_a_step_that_went_well_and_never_replaces_an_outcome(self):
        path = os.path.join(self.dir, "out")
        with mock.patch.object(container, "mount_point", side_effect=self.played([], failing=(path,))):
            with self.assertRaisesRegex(reading.JudgeError, "target is busy"):
                with container.bounded(path, 16):
                    pass
        os.rmdir(path)
        for outcome in (reading.Refusal("B's own"), reading.JudgeError("the tip's"), judge.OutOfTime("stopped")):
            with self.subTest(outcome=outcome), mock.patch.object(container, "mount_point", side_effect=self.played([], failing=(path,))), \
                    contextlib.redirect_stderr(io.StringIO()) as said, self.assertRaises(type(outcome)) as raised:
                with container.bounded(path, 16, what="B's build folder"):
                    raise outcome
            self.assertIs(raised.exception, outcome)
            self.assertIn("B's build folder could not be given back", said.getvalue())
            os.rmdir(path)

    def test_a_mount_that_fails_leaves_no_folder(self):
        path = os.path.join(self.dir, "out")

        def refused(*command, timeout=None):
            raise reading.JudgeError("mount of an execution's tmpfs failed (root or sudo -n required)")
        with mock.patch.object(container, "mount_point", side_effect=refused), self.assertRaises(reading.JudgeError):
            with container.bounded(path, 16):
                self.fail("entered")
        self.assertFalse(os.path.exists(path))

    def test_what_cannot_be_removed_is_an_error_or_said_when_an_outcome_is_in_flight(self):
        path = os.path.join(self.dir, "work")
        os.makedirs(os.path.join(path, "left"))
        with open(os.path.join(path, "left", "kept"), "w") as f:
            f.write("x")
        unlink = os.unlink

        def failing(where, *args, **kwargs):
            if where.endswith("kept"):
                raise PermissionError(13, "Permission denied")
            return unlink(where, *args, **kwargs)
        with mock.patch.object(container.os, "unlink", side_effect=failing):
            with self.assertRaisesRegex(reading.JudgeError, r"3 path\(s\) of the work folder could not be removed \(first: .*kept: "):
                container.remove_tree(path)  # (the file, then its folder and the work folder, not empty)
            with contextlib.redirect_stderr(io.StringIO()) as said:
                container.remove_tree(path, quiet=True)
            self.assertIn("could not be removed", said.getvalue())
        container.remove_tree(path)
        self.assertFalse(os.path.exists(path))
        container.remove_tree(path)  # (nothing there: nothing to do)

    def test_a_tree_of_any_depth_and_its_links_removed_none_followed(self):
        path, outside = os.path.join(self.dir, "work"), os.path.join(self.dir, "outside")
        os.makedirs(outside)
        with open(os.path.join(outside, "kept"), "w") as f:
            f.write("x")
        deep = path
        os.makedirs(path)
        for _ in range(1500):  # (deeper than the interpreter's recursion limit)
            deep = os.path.join(deep, "d")
            os.mkdir(deep)
        os.symlink(outside, os.path.join(deep, "folder-link"))
        os.symlink(os.path.join(outside, "kept"), os.path.join(path, "file-link"))
        container.remove_tree(path)
        self.assertFalse(os.path.lexists(path))
        self.assertEqual(os.listdir(outside), ["kept"])

    @unittest.skipIf(os.geteuid() == 0, "root removes whatever the modes")
    def test_a_folder_the_judge_cannot_empty_is_an_error(self):
        path = os.path.join(self.dir, "work")
        os.makedirs(os.path.join(path, "kept"))
        with open(os.path.join(path, "kept", "file"), "w") as f:
            f.write("x")
        os.chmod(os.path.join(path, "kept"), 0o555)
        self.addCleanup(os.chmod, os.path.join(path, "kept"), 0o755)
        with self.assertRaisesRegex(reading.JudgeError, "could not be removed"):
            container.remove_tree(path)


class TestPlugin(unittest.TestCase):
    def setUp(self):
        self.base = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.base, "bee", "judge"))

    def tearDown(self):
        shutil.rmtree(self.base)

    def write_plugin(self, text):
        with open(toy_file(self.base, "plugin"), "w", encoding="utf-8") as f:
            f.write(text)

    def test_version(self):
        """Version 5 (judge-v5): the judges in English, one plugin contract; judge.json names it in judge.common."""
        self.assertEqual((judge.COMMON_VERSION, judge.common_tag(), judge.common_tag(4)), (5, "judge-v5", "judge-v4"))
        self.assertEqual(judge.PLUGIN_PATH, os.path.join("bee", "judge", "project.py"))
        self.assertFalse(hasattr(judge, "PLUGIN_NAMES") or hasattr(judge, "EnglishPlugin"))

    def test_toy_plugin(self):
        """The toy's bee/judge/project.py keeps the contract: every name, its fingerprint, its directions; an unknown option is
        refused."""
        plugin, fingerprint = judge.load_plugin(TOY, {})
        self.assertEqual((plugin.NAME, plugin.TOOLING, plugin.BUILD), ("toy", ["bee/judge"], "bee/judge/build.sh"))
        for n in judge.REQUIRED_ATTRIBUTES + ("PACKAGES", "ALLOWED", "METHOD", "VERIFICATION"):
            self.assertTrue(hasattr(plugin, n), n)
        self.assertEqual([callable(getattr(plugin, m, None)) for m in judge.REQUIRED_METHODS], [True] * len(judge.REQUIRED_METHODS))
        self.assertEqual(plugin.METRICS[3], ("max_memory_kb", "lower", "KB"))
        with open(toy_file(TOY, "plugin"), "rb") as f:
            self.assertEqual(fingerprint, hashlib.sha256(f.read()).hexdigest())
        with self.assertRaises(reading.JudgeError):
            judge.load_plugin(TOY, {"unknown": "1"})

    def test_plugin_absent_or_incomplete(self):
        """No bee/judge/project.py: refused, whatever else the base holds (judge-v5 reads no other contract, the French
        bee/juge/projet.py included); a plugin without its class Project, or with a name missing: refused."""
        with self.assertRaises(reading.JudgeError) as e:
            judge.load_plugin(self.base, {})
        self.assertIn("plugin not found: bee/judge/project.py", str(e.exception))
        os.makedirs(os.path.join(self.base, "bee", "juge"))
        shutil.copyfile(toy_file(TOY, "plugin"), os.path.join(self.base, "bee", "juge", "projet.py"))
        with self.assertRaises(reading.JudgeError) as e:
            judge.load_plugin(self.base, {})
        self.assertIn("plugin not found: bee/judge/project.py", str(e.exception))
        self.write_plugin("class Projet:\n    NAME = 'x'\n    def __init__(self, options): pass\n")
        with self.assertRaises(reading.JudgeError) as e:
            judge.load_plugin(self.base, {})
        self.assertIn("defines no class Project", str(e.exception))
        self.write_plugin("class Project:\n    NAME = 'x'\n    def __init__(self, options): pass\n")
        with self.assertRaises(reading.JudgeError) as e:
            judge.load_plugin(self.base, {})
        self.assertIn("SCENARIOS", str(e.exception))

    def test_plugin_link_refused(self):
        os.symlink(toy_file(TOY, "plugin"), toy_file(self.base, "plugin"))
        with self.assertRaises(reading.JudgeError):
            judge.load_plugin(self.base, {})

    def changed_plugin(self, old, new):
        with open(toy_file(TOY, "plugin"), encoding="utf-8") as f:
            text = f.read()
        self.assertEqual(text.count(old), 1)
        self.write_plugin(text.replace(old, new))

    def test_empty_or_short_prefixes_refused(self):
        for value in ('("",)', '()', '("r",)', '("rle-",)', '("rle",)', '("ge",)', '("rle_", "cl")', '("sys",)'):
            self.changed_plugin('PREFIXES = ("rle_",)', f"PREFIXES = {value}")
            with self.assertRaises(reading.JudgeError, msg=value):
                judge.load_plugin(self.base, {})

    def test_allowed_never_allowed(self):
        self.changed_plugin("ALLOWED = ()", 'ALLOWED = ("qsort", "clock_gettime")')
        with self.assertRaises(reading.JudgeError) as e:
            judge.load_plugin(self.base, {})
        self.assertIn("clock_gettime", str(e.exception))
        self.changed_plugin("ALLOWED = ()", 'ALLOWED = ("qsort",)')
        judge.load_plugin(self.base, {})

    def test_the_plugin_runs_from_its_source_never_from_a_compiled_file_beside_it(self):
        """A compiled file at the plugin's cache path, hash-based and unchecked (which Python's own loader takes without
        reading the source), of another text: the plugin loaded is its source's, the fingerprint that of the bytes run."""
        import importlib.util
        import py_compile
        self.changed_plugin('NAME = "toy"', 'NAME = "source"')
        other = os.path.join(self.base, "other.py")
        with open(toy_file(TOY, "plugin"), encoding="utf-8") as f, open(other, "w", encoding="utf-8") as g:
            g.write(f.read().replace('NAME = "toy"', 'NAME = "compiled"'))
        cached = importlib.util.cache_from_source(toy_file(self.base, "plugin"))
        py_compile.compile(other, cfile=cached, doraise=True, invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH)
        self.assertTrue(os.path.isfile(cached))
        plugin, fingerprint = judge.load_plugin(self.base, {})
        self.assertEqual(plugin.NAME, "source")
        with open(toy_file(self.base, "plugin"), "rb") as f:
            self.assertEqual(fingerprint, hashlib.sha256(f.read()).hexdigest())

    def test_diff_no_longer_exists(self):
        self.changed_plugin('\n    SOURCES = ["rle.c", "rle.h"]', '\n    SOURCES = ["rle.c", "rle.h"]\n    DIFF = ["rle.c"]')
        with self.assertRaises(reading.JudgeError):
            judge.load_plugin(self.base, {})

    def test_scenario_outside_sides(self):
        self.changed_plugin('SCENARIOS = {"compression": "f"', 'SCENARIOS = {"compression": "q"')
        with self.assertRaises(reading.JudgeError):
            judge.load_plugin(self.base, {})

    def test_every_component_of_the_plugin_path_a_real_folder_or_file(self):
        """bee, bee/judge and the plugin itself: each a real folder or file, not a link."""
        for linked in (("bee",), ("bee", "judge"), ("bee", "judge", "project.py")):
            with self.subTest(linked=linked):
                root = tempfile.mkdtemp(dir=self.base)
                real = shutil.copytree(TOY, os.path.join(root, "real"))
                base = os.path.join(root, "base")
                os.makedirs(os.path.join(base, *linked[:-1]), exist_ok=True)
                os.symlink(os.path.join(real, *linked), os.path.join(base, *linked))
                self.assertTrue(os.path.isfile(toy_file(real, "plugin")) and os.path.isfile(toy_file(base, "plugin")))
                with self.assertRaises(reading.JudgeError) as e:
                    judge.load_plugin(base, {})
                self.assertIn("every component of its path must be a real folder or file, not a link", str(e.exception))
                judge.load_plugin(real, {})

    def test_directions(self):
        """A metric's direction is higher or lower: any other value or shape is refused (before ruche-0148, anything but the
        higher one was read as lower; the French contract's plus_haut and plus_bas are read no more since judge-v5)."""
        for old, new in (('("ratio", "higher", "ratio")', '("ratio", "plus_haut", "ratio")'),
                         ('("ratio", "higher", "ratio")', '("ratio", "Higher", "ratio")'),
                         ('("ratio", "higher", "ratio")', '("ratio", "plus haut", "ratio")'),
                         ('"lower", "KB"', '"plus_bas", "KB"'), ('("ratio", "higher", "ratio")', '("ratio", "lower")'),
                         ('("ratio", "higher", "ratio")', '("ratio", ["higher"], "ratio")'), ('("ratio", "higher", "ratio")', '"ratio"')):
            with self.subTest(new=new):
                self.changed_plugin(old, new)
                with self.assertRaises(reading.JudgeError) as e:
                    judge.load_plugin(self.base, {})
                self.assertIn("higher or lower", str(e.exception))


class TestExpectedObjects(unittest.TestCase):
    def test_units_and_homonyms(self):
        root = tempfile.mkdtemp()
        try:
            for path in ("src/a.c", "src/b.S", "src/c.cc", "src/d.h", "lib/e.c"):
                os.makedirs(os.path.join(root, os.path.dirname(path)), exist_ok=True)
                open(os.path.join(root, path), "w").close()
            self.assertEqual(judge.expected_objects(root), ({"a.o", "b.o", "c.o", "e.o"}, []))
            open(os.path.join(root, "lib", "a.c"), "w").close()
            self.assertEqual(judge.expected_objects(root)[1], ["a.o"])
        finally:
            shutil.rmtree(root)


class TestCoverage(unittest.TestCase):
    def test_outputs_read_and_coverage(self):
        root = tempfile.mkdtemp()
        try:
            os.makedirs(os.path.join(root, "c"))
            for name in ("k000.6", "k001"):
                with open(os.path.join(root, "c", name), "wb") as f:
                    f.write(b"x")
            view = reading.Outputs({"f": root})
            view.require("f", "c/k000.6")
            self.assertTrue(view.covers("f", "k000"))
            self.assertFalse(view.covers("f", "k00"))
            self.assertFalse(view.covers("f", "k001"))
            list_of = [inputs.Input("f", "k000", b"", 0), inputs.Input("f", "k001", b"", 0)]
            with self.assertRaises(reading.JudgeError):
                judge.require_coverage(view, list_of, "trial")
            view.read("f", "c/k001")
            judge.require_coverage(view, list_of, "trial")
        finally:
            shutil.rmtree(root)


def add_to(path, bytes_count):
    with open(path, "ab") as f:
        f.write(bytes_count)


# reading.freeze in a subprocess, as uid 65534 when started as root (reading imported first): exit 10 on Refusal, 0 without
# error, 1 on any other exception (Python's own exit code), 11 if root cannot drop its privileges.
FREEZE_WITHOUT_PRIVILEGE = """import os, sys
sys.path.insert(0, sys.argv[1])
import reading
if os.geteuid() == 0:
    try:
        os.setgroups([]); os.setgid(65534); os.setuid(65534)
    except OSError:
        sys.exit(11)
try:
    reading.freeze(sys.argv[2])
except reading.Refusal:
    sys.exit(10)
"""


class TestFrozen(unittest.TestCase):
    """ruche-0036: outputs are frozen (listing and SHA-256 of each file); only what was frozen is read."""

    def setUp(self):
        self.root = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.root, "s", "c"))
        for name, bytes_count in (("s/c/k000", b"abc"), ("s/c/k001", b""), ("s/s.err", b"")):
            with open(os.path.join(self.root, name), "wb") as f:
                f.write(bytes_count)
        os.symlink("/etc/hostname", os.path.join(self.root, "s", "link"))
        self.frozen = {"f": reading.freeze(self.root)}

    def tearDown(self):
        shutil.rmtree(self.root)

    def test_fingerprint(self):
        empty_one = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
        self.assertEqual(self.frozen["f"], {"s": "folder", "s/c": "folder", "s/link": "other", "s/s.err": empty_one, "s/c/k001": empty_one,
                                            "s/c/k000": "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"})

    def test_only_the_frozen_one_reads(self):
        view = reading.Outputs({"f": self.root}, frozen=self.frozen)
        self.assertEqual((view.require("f", "s/c/k000"), view.read("f", "s/c/absent")), (b"abc", None))
        view.check_unchanged()
        copied = reading.Outputs(view)
        self.assertEqual((copied.read_paths, list(copied)), (set(), [self.root]))

        def path(relative_one):
            return os.path.join(self.root, relative_one)
        for name, change, relative_one in (("changed", lambda: add_to(path("s/c/k000"), b"x"), "s/c/k000"),
                                      ("removed", lambda: os.remove(path("s/c/k000")), "s/c/k000"),
                                      ("added", lambda: add_to(path("s/c/absent"), b""), "s/c/absent")):
            with self.subTest(name=name):
                change()
                with self.assertRaises(reading.Refusal):
                    copied.read("f", relative_one)
                with self.assertRaises(reading.Refusal):
                    copied.check_unchanged()
                shutil.rmtree(self.root)
                self.setUp()
                copied = reading.Outputs({"f": self.root}, frozen=self.frozen)

    def test_addition_not_read(self):
        add_to(os.path.join(self.root, "s", "addition"), b"")
        view = reading.Outputs({"f": self.root}, frozen=self.frozen)
        self.assertEqual(view.require("f", "s/c/k000"), b"abc")
        with self.assertRaises(reading.Refusal):
            view.check_unchanged()

    def test_judge_without_privilege(self):
        """The judge not root (as on a hosted runner, here uid 65534 in a subprocess): any system error while freezing what
        the container left (status, listing, opening) is a refusal (Refusal, exit 1), never an error of the environment (exit 2)."""
        def freeze_without_privilege():
            r = subprocess.run([sys.executable, "-I", "-c", FREEZE_WITHOUT_PRIVILEGE, HERE, self.root], capture_output=True,
                               text=True, timeout=60)
            if r.returncode == 11:
                self.skipTest("root cannot drop to uid 65534 here: the non-root judge is not tested")
            return r.returncode, r.stderr
        for folder, _, files in os.walk(self.root):
            os.chmod(folder, 0o755)
            for path in (os.path.join(folder, name) for name in files):
                if not os.path.islink(path):  # s/link is not followed
                    os.chmod(path, 0o644)
        self.assertEqual(freeze_without_privilege(), (0, ""))  # everything readable: frozen as root freezes it
        for relative_one, mode in (("s", 0o444), ("s/c", 0o444), ("s", 0o111), ("s", 0o000), ("s/c/k000", 0o000)):
            with self.subTest(relative_one=relative_one, mode=oct(mode)):
                path = os.path.join(self.root, relative_one)
                old = 0o755 if os.path.isdir(path) else 0o644  # as set above
                os.chmod(path, mode)
                try:
                    self.assertEqual(freeze_without_privilege(), (10, ""))
                finally:
                    os.chmod(path, old)


class TestReferenceCodec(unittest.TestCase):
    def test_round_trip(self):
        rng = random.Random(5)
        plugin = toy_plugin.Project({})
        for _, d in plugin.corpus(None) + plugin.random_inputs(rng):
            self.assertEqual(toy_plugin.decompress(toy_plugin.compress(d)), d)

    def test_invalid_streams_recognized(self):
        z = toy_plugin.compress(b"abc" * 100)
        self.assertIsNone(toy_plugin.decompress(z[:-1]))
        self.assertIsNone(toy_plugin.decompress(z + b"\x00"))
        self.assertIsNone(toy_plugin.decompress(z[:-4] + bytes(4)))


class TestSourceCopy(unittest.TestCase):
    def test_links_refused(self):
        repo, destination = tempfile.mkdtemp(), tempfile.mkdtemp()
        try:
            shutil.copyfile(os.path.join(TOY, "rle.h"), os.path.join(repo, "rle.h"))
            os.symlink("/etc/hostname", os.path.join(repo, "rle.c"))
            with self.assertRaises(reading.Refusal):
                judge.copy_sources(repo, destination, ["rle.c", "rle.h"], ["rle.c", "rle.h"])
        finally:
            shutil.rmtree(repo)
            shutil.rmtree(destination)

    def test_subfolder(self):
        repo, destination = tempfile.mkdtemp(), tempfile.mkdtemp()
        try:
            os.makedirs(os.path.join(repo, "src"))
            open(os.path.join(repo, "src", "a.c"), "w").close()
            os.symlink("/etc", os.path.join(repo, "trap"))
            judge.copy_sources(repo, destination, ["src/*.c", "trap/*"], ["src/a.c"])
            self.fail("the linked folder should have been refused")
        except reading.Refusal:
            pass
        finally:
            shutil.rmtree(repo)
            shutil.rmtree(destination)


class TestTheJudgesOwnFiles(unittest.TestCase):
    """judges_files_untouched (the full review of 29 November 2026): a candidate whose tree differs from the base's at a
    file the judge takes from the base (its plugin, which runs in the judge's own process, its BUILD script, its TOOLING
    folders) is refused, whatever the project protects; its SOURCES and its headers are its own to change, and a tree
    that holds nothing at those paths (its sources alone) brings nothing to run."""

    class Plugin:
        TOOLING, BUILD, BASE_HEADERS, SOURCES = ["bee/judge/harness"], "bee/judge/build.sh", ["include/*.h"], ["src/*.c", "include/*.h"]

    def tree(self, root):
        for relative, text in (("bee/judge/project.py", "class Project: pass\n"), ("bee/judge/build.sh", "cc\n"),
                               ("bee/judge/harness/main.c", "int main;\n"), ("include/a.h", "#define A\n"), ("src/a.c", "int a;\n"),
                               ("bee/corpus/k000", "the corpus\n")):
            os.makedirs(os.path.dirname(os.path.join(root, relative)), exist_ok=True)
            with open(os.path.join(root, relative), "w") as f:
                f.write(text)

    def test_the_candidate_may_change_its_sources_and_nothing_the_judge_takes_from_the_base(self):
        a, b = tempfile.mkdtemp(), tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, a)
        self.addCleanup(shutil.rmtree, b)
        self.tree(a)
        self.tree(b)
        with open(os.path.join(b, "src", "a.c"), "w") as f:
            f.write("int a = 1;\n")
        with open(os.path.join(b, "include", "a.h"), "w") as f:
            f.write("#define A 2\n")
        judge.judges_files_untouched(a, b, self.Plugin)  # (its sources and its headers: its own)
        e = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, e)
        os.makedirs(os.path.join(e, "src"))
        with open(os.path.join(e, "src", "a.c"), "w") as f:
            f.write("int a = 2;\n")
        judge.judges_files_untouched(a, e, self.Plugin)  # (a tree of its sources alone: nothing of the judge's brought)
        os.makedirs(os.path.join(a, "bee", "judge", "__pycache__"))
        judge.judges_files_untouched(a, b, self.Plugin)  # (the base's own caches, once its plugin was loaded: no difference)
        for relative, change in (("bee/judge/project.py", "import os  # anything at all\n"), ("bee/judge/build.sh", "cc -O0\n"),
                                 ("bee/judge/harness/main.c", "int main = 1;\n"), ("bee/judge/harness/extra.c", "int x;\n"),
                                 ("bee/judge/helper.py", "import os\n"), ("bee/corpus/k000", "fewer bytes\n"),
                                 ("bee/gen.py", "print()\n")):
            with self.subTest(relative):
                c = tempfile.mkdtemp()
                self.addCleanup(shutil.rmtree, c)
                self.tree(c)
                with open(os.path.join(c, relative), "w") as f:
                    f.write(change)
                with self.assertRaises(reading.Refusal):
                    judge.judges_files_untouched(a, c, self.Plugin)
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        self.tree(d)
        os.remove(os.path.join(d, "bee", "judge", "build.sh"))
        os.symlink("/etc/hostname", os.path.join(d, "bee", "judge", "build.sh"))
        with self.assertRaises(reading.Refusal):
            judge.judges_files_untouched(a, d, self.Plugin)  # (a link in place of the base's file)

    def test_a_whole_tree_holds_the_judges_own_files(self):
        """A tree of its sources alone (sources_alone) may hold none of the judge's files; a tree that holds anything else
        holds them as the base does: one that removes bee/, the plugin, BUILD, a TOOLING folder or anything else under bee/
        is refused."""
        a = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, a)
        self.tree(a)
        for removed in ("bee", "bee/judge/project.py", "bee/judge/build.sh", "bee/judge/harness", "bee/corpus"):
            with self.subTest(removed=removed):
                b = tempfile.mkdtemp()
                self.addCleanup(shutil.rmtree, b)
                self.tree(b)
                with open(os.path.join(b, "README.md"), "w") as f:
                    f.write("the project\n")  # (a whole tree: more than its sources)
                path = os.path.join(b, removed)
                if os.path.isdir(path):
                    shutil.rmtree(path)
                else:
                    os.remove(path)
                self.assertFalse(judge.sources_alone(b, self.Plugin))
                with self.assertRaisesRegex(reading.Refusal, "changes or removes a file the judge itself takes from the base"):
                    judge.judges_files_untouched(a, b, self.Plugin)
        alone = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, alone)
        for relative in ("src/a.c", "include/a.h"):
            os.makedirs(os.path.dirname(os.path.join(alone, relative)), exist_ok=True)
            with open(os.path.join(alone, relative), "w") as f:
                f.write("int a = 3;\n")
        empty = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, empty)
        for tree in (alone, empty):
            with self.subTest(sources_alone=tree):
                self.assertTrue(judge.sources_alone(tree, self.Plugin))
                judge.judges_files_untouched(a, tree, self.Plugin)
        with open(os.path.join(alone, "README.md"), "w") as f:
            f.write("more than its sources\n")
        self.assertFalse(judge.sources_alone(alone, self.Plugin))
        with self.assertRaisesRegex(reading.Refusal, "changes or removes a file the judge itself takes from the base"):
            judge.judges_files_untouched(a, alone, self.Plugin)

    def test_the_candidate_brings_no_compiled_python_where_the_judge_takes_its_files(self):
        """Python's caches are left out of the base's side alone: in the candidate's tree, a __pycache__ folder (even
        empty) or a .pyc file under the judge's paths is refused, whether the base holds the same or not, and whether the
        candidate holds anything else there or not; outside those paths, they are its own."""
        a = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, a)
        self.tree(a)
        os.makedirs(os.path.join(a, "bee", "judge", "__pycache__"))
        with open(os.path.join(a, "bee", "judge", "__pycache__", "project.cpython-312.pyc"), "wb") as f:
            f.write(b"the base's own")
        for relative, alone in (("bee/judge/__pycache__/", False), ("bee/judge/__pycache__/project.cpython-312.pyc", False),
                                ("bee/judge/project.pyc", False), ("bee/judge/helper.pyc", False), ("bee/corpus/__pycache__/", False),
                                ("bee/judge/harness/x.pyc", False), ("bee/gen.pyc", True), ("bee/judge/__pycache__/", True)):
            with self.subTest(relative=relative, alone=alone):
                b = tempfile.mkdtemp()
                self.addCleanup(shutil.rmtree, b)
                if not alone:
                    self.tree(b)
                if relative.endswith("/"):
                    os.makedirs(os.path.join(b, relative), exist_ok=True)
                else:
                    os.makedirs(os.path.dirname(os.path.join(b, relative)), exist_ok=True)
                    with open(os.path.join(b, relative), "wb") as f:
                        f.write(b"the base's own")
                with self.assertRaisesRegex(reading.Refusal, "compiled code"):
                    judge.judges_files_untouched(a, b, self.Plugin)
        c = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, c)
        self.tree(c)
        os.makedirs(os.path.join(c, "src", "__pycache__"))
        with open(os.path.join(c, "tools.pyc"), "wb") as f:
            f.write(b"x")
        judge.judges_files_untouched(a, c, self.Plugin)  # (outside the judge's paths: the candidate's own)


class TestOutsideTheJudgedFiles(unittest.TestCase):
    """outside_untouched: the candidate's tree is the base's everywhere but at the files the judge judges (its plugin's
    SOURCES, as copy_sources finds them) and those judges_files_untouched holds; anything else it adds, changes or removes
    is refused, as the other kinds refuse it. The base's own repository (judge.history) and caches are not compared."""

    class Plugin:
        SOURCES, TOOLING, BUILD = ["src/*.c", "src/*.h", "include/a.h"], ["bee/judge"], "bee/judge/build.sh"

    def tree(self, root):
        for relative, text in (("bee/judge/project.py", "class Project: pass\n"), ("bee/judge/build.sh", "cc\n"),
                               ("include/a.h", "#define A\n"), ("src/a.c", "int a;\n"), ("src/Makefile", "all:\n"),
                               ("README.md", "the project\n"), ("tests/run.sh", "true\n")):
            os.makedirs(os.path.dirname(os.path.join(root, relative)), exist_ok=True)
            with open(os.path.join(root, relative), "w") as f:
                f.write(text)
        return root

    def folder(self):
        path = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, path)
        return path

    def test_the_candidate_changes_its_judged_files_alone(self):
        a, b = self.tree(self.folder()), self.tree(self.folder())
        with open(os.path.join(b, "src", "a.c"), "w") as f:
            f.write("int a = 1;\n")
        with open(os.path.join(b, "src", "new.c"), "w") as f:
            f.write("int n;\n")
        os.remove(os.path.join(b, "include", "a.h"))  # (a judged file: REQUIRED_SOURCES says whether it may go)
        judge.outside_untouched(a, b, self.Plugin)
        shutil.rmtree(os.path.join(b, "bee"))  # (nothing of the judge's own: judges_files_untouched's to hold)
        judge.outside_untouched(a, b, self.Plugin)
        os.makedirs(os.path.join(a, ".git", "objects"))  # (the base's history, which judge.history makes)
        os.makedirs(os.path.join(a, "src", "__pycache__"))
        with open(os.path.join(a, "tools.pyc"), "wb") as f:
            f.write(b"x")
        judge.outside_untouched(a, b, self.Plugin)
        os.makedirs(os.path.join(b, "empty", "folder"))  # (a folder alone: git keeps none)
        judge.outside_untouched(a, b, self.Plugin)

    def test_anything_else_is_refused(self):
        a = self.tree(self.folder())
        changes = (("added", "src/extra.mk", "all:\n"), ("added", "src/sub/x.c", "int x;\n"), ("added", "tools/setup.txt", "x\n"),
                   ("added", "notes.py", "import os\n"), ("added", "tools.pyc", "x"), ("added", ".git/config", "[core]\n"),
                   ("changed", "src/Makefile", "all: x\n"), ("changed", "README.md", "the project.\n"), ("removed", "tests/run.sh", None),
                   ("same size", "README.md", "THE project\n"), ("mode", "tests/run.sh", None), ("link", "README.md", None))
        for what, relative, text in changes:
            with self.subTest(what=what, path=relative):
                b = self.tree(self.folder())
                path = os.path.join(b, relative)
                if what == "removed":
                    os.remove(path)
                elif what == "mode":
                    os.chmod(path, 0o755)
                elif what == "link":
                    os.remove(path)
                    os.symlink("tests/run.sh", path)
                else:
                    os.makedirs(os.path.dirname(path), exist_ok=True)
                    with open(path, "w") as f:
                        f.write(text)
                with self.assertRaisesRegex(reading.Refusal, "does not judge"):
                    judge.outside_untouched(a, b, self.Plugin)
        b = self.tree(self.folder())
        os.chmod(os.path.join(a, "tests", "run.sh"), 0o755)
        with self.assertRaisesRegex(reading.Refusal, re.escape("tests/run.sh")):
            judge.outside_untouched(a, b, self.Plugin)

    def test_the_judge_asks_it_before_anything_is_built(self):
        with open(judge.__file__, encoding="utf-8") as f:
            text = f.read()
        source = text[text.index("\ndef judged("):]
        self.assertLess(source.index("judges_files_untouched("), source.index("outside_untouched("))
        self.assertLess(source.index("outside_untouched("), source.index("copy_sources("))


class TestCountStops(unittest.TestCase):
    """refuse_count_stops: a new preamble of Valgrind's client requests, as an instruction or as bytes, is B's refusal; any
    other suspect is not; and the judge asks it only where it counts instructions."""

    def test_the_preamble_alone_is_refused(self):
        for kind in ("instruction", "bytes"):
            with self.subTest(kind=kind), self.assertRaisesRegex(reading.Refusal, "valgrind_preamble"):
                judge.refuse_count_stops([{"type": kind, "detail": "valgrind_preamble: 1 occurrence(s) against 0 in the base (x)"}])
        judge.refuse_count_stops([{"type": "instruction", "detail": "cpuid: 1 occurrence(s) against 0 in the base (x)"},
                                  {"type": "source", "detail": "valgrind_preamble: a word"}, {"type": "bytes", "detail": "rdtsc: 2 occurrence(s)"}])
        with open(judge.__file__, encoding="utf-8") as f:
            text = f.read()
        self.assertIn("        if counts_instructions(plugin, args):\n            refuse_count_stops(suspects)\n", text)


class TestDrawnPrefix(unittest.TestCase):
    """drawn_prefix: the counted inputs' length, drawn per judgement from its seed, between half of the most and the most."""

    def test_drawn_within_its_bounds_and_the_same_for_one_seed(self):
        seeds = [bytes([i]) * 16 for i in range(64)]
        drawn = [judge.drawn_prefix(seed, 131072) for seed in seeds]
        self.assertTrue(all(65536 <= n <= 131072 for n in drawn), drawn)
        self.assertGreater(len(set(drawn)), 32, "drawn, not fixed")
        self.assertEqual(drawn, [judge.drawn_prefix(seed, 131072) for seed in seeds], "the same seed, the same length")
        self.assertEqual([judge.drawn_prefix(seeds[0], most) for most in (0, -1, 1)], [0, 0, 1], "0: nothing counted, as before")
        self.assertIn(judge.drawn_prefix(seeds[0], 2), (1, 2))

    def test_a_prefix_of_0_counts_nothing(self):
        """--instructions-prefix 0: no count is taken (counts_instructions), and perturb cuts a prefix of 0 to nothing
        (never « no cut »)."""
        class Plugin:
            INSTRUCTIONS = ("compression",)

        def args(prefix, off=False):
            return argparse.Namespace(instructions_prefix=prefix, no_instructions=off)
        self.assertEqual([judge.counts_instructions(Plugin, args(p)) for p in (131072, 1, 0)], [True, True, False])
        self.assertFalse(judge.counts_instructions(Plugin, args(131072, True)))
        self.assertFalse(judge.counts_instructions(type("None_", (), {"INSTRUCTIONS": ()}), args(131072)))
        self.assertEqual(inputs.perturb(random.Random(1), [("k000", bytes(1000))], 0), [("k000", b"")])
        self.assertEqual(len(inputs.perturb(random.Random(1), [("k000", bytes(1000))])[0][1]), 1000, "no prefix: the whole file")

    def test_the_counted_scenarios_do_not_depend_on_the_draw(self):
        """Which verification inputs run again under the counter, and which counted scenarios get none, are read on the
        fixed most: two seeds, whatever prefix each draws, give the same."""
        by_side = {"f": [inputs.Input("f", "a", bytes(100_000), 100_000), inputs.Input("f", "b", bytes(10), 10)],
                   "z": [inputs.Input("z", "c", bytes(120_000), 120_000)]}
        scenarios, counted = {"compression": "f", "decompression": "z"}, ("compression", "decompression")
        drawn = {judge.drawn_prefix(bytes([i]) * 16, 131072) for i in range(16)}
        self.assertGreater(len(drawn), 1)
        light, without = judge.light_inputs(by_side, scenarios, counted, 131072)
        self.assertEqual(({s: [e.name for e in l] for s, l in light.items()}, without), ({"f": ["a", "b"], "z": ["c"]}, []))
        self.assertEqual(judge.light_inputs(by_side, scenarios, counted, 50)[1], ["decompression"])
        self.assertEqual(judge.light_inputs(by_side, scenarios, counted, 0)[1], ["compression", "decompression"])
        with open(judge.__file__, encoding="utf-8") as f:
            text = f.read()
        self.assertIn("light_inputs(by_side, plugin.SCENARIOS, plugin.INSTRUCTIONS, args.instructions_prefix)", text)


class TestImage(unittest.TestCase):
    def test_packages(self):
        text = container.dockerfile(["zlib1g-dev"])
        own = text.split("(the plugin's PACKAGES).")[-1]
        self.assertIn("RUN apt-get -o Acquire::Retries=5 update", own)
        self.assertIn("zlib1g-dev", own)
        self.assertIn("--no-install-recommends", own)
        # Every apt-get, the base image's and the project's line, tries each download up to five times.
        self.assertEqual(text.count("apt-get "), text.count("apt-get -o Acquire::Retries=5 "))
        self.assertEqual(text.count("apt-get "), 4)
        self.assertTrue(container.dockerfile([]).rstrip().endswith("WORKDIR /"))
        for wrong_one in ("x; curl", "-y", "A"):
            with self.assertRaises(reading.JudgeError):
                container.dockerfile([wrong_one])

    def test_a_failed_build_is_tried_again_after_each_pause(self):
        """The network a build reaches fails at times for minutes: a failed build is tried again after each pause, and the
        last attempt's answer is the build's, success or not."""
        failed, built = (subprocess.CompletedProcess([], code, "", "E: cannot connect") for code in (1, 0))
        down = subprocess.CompletedProcess([], 1, "", "Cannot connect to the Docker daemon at unix:///var/run/docker.sock.")
        for answers, calls, pauses in (([failed, failed, built], 3, [30, 90]), ([failed] * 3, 3, [30, 90]), ([built], 1, []),
                                       ([down], 1, [])):  # a Docker that does not answer is not waited for
            with mock.patch.object(container.subprocess, "run", side_effect=answers) as run, \
                    mock.patch.object(container.time, "sleep") as sleep:
                r = container.docker_build(["docker", "build", "-q", "-t", "x", "."])
            self.assertEqual(r.returncode, answers[-1].returncode)
            self.assertEqual(run.call_count, calls)
            self.assertEqual([c.args[0] for c in sleep.call_args_list], pauses)


# ------------------------------------------------------------------ ruche-0037: the same conditions in every mode

class FakeDocker:
    """Stand-in for container.Docker: records each container (command, mounts, standard input) and answers like chrono."""

    def __init__(self):
        self.calls = []

    def launch(self, command, mounts, pids=2, entry=None, timeout_seconds=3600):
        self.calls.append((command, mounts, entry.decode()))
        token, _, *plan = entry.decode().splitlines()
        output_text = "".join(json.dumps({"token": token, "label": line_text.split("\t")[0], "code": 0, "signal": 0,
                                     "instructions": 1}) + "\n" for line_text in plan)
        return subprocess.CompletedProcess(command, 0, output_text.encode(), b"")


# A stand-in for docker that records each call (arguments, standard input) and answers as chrono would.
DOCKER_STOPWATCH = r"""#!/usr/bin/env python3
import json, os, sys
if sys.argv[1] != "run":  # ruche-0136: Docker's record of the container, read after it ends, then its removal
    print(json.dumps({"Status": "exited", "Error": "", "ExitCode": 0}) if sys.argv[1] == "inspect" else "")
    sys.exit(0)
entry = sys.stdin.read()
with open(os.environ["FAKE_DOCKER_LOG"], "a") as f:
    f.write(json.dumps([sys.argv[1:], entry]) + "\n")
token, _, *plan = entry.splitlines()
for line in plan:
    print(json.dumps({"token": token, "label": line.split("\t")[0], "code": 0, "signal": 0, "instructions": 1}))
"""


# A stand-in for docker that records each call (arguments) with what the container's /etc/hostname then is (its access and
# modification times, read before its text, and its text), and answers as chrono would.
DOCKER_HOSTNAME = r"""#!/usr/bin/env python3
import json, os, sys
if sys.argv[1] != "run":
    print(json.dumps({"Status": "exited", "Error": "", "ExitCode": 0}) if sys.argv[1] == "inspect" else "")
    sys.exit(0)
entry = sys.stdin.read()
seen = None
for argument in sys.argv:
    parts = argument.split(",")
    if argument.startswith("type=bind,") and len(parts) > 2 and parts[2] == "target=/etc/hostname":
        source = parts[1][len("source="):]
        status = os.stat(source)
        with open(source) as f:
            seen = [status.st_atime, status.st_mtime, f.read()]
with open(os.environ["FAKE_DOCKER_LOG"], "a") as f:
    f.write(json.dumps([sys.argv[1:], seen]) + "\n")
token, _, *plan = entry.splitlines()
for line in plan:
    print(json.dumps({"token": token, "label": line.split("\t")[0], "code": 0, "signal": 0, "instructions": 1}))
"""


# Docker's own mounts in a container of the judge (cgroup v1 and v2, /proc and /sys masked; /dev/shm also sorted with the judge's).
DOCKER_MOUNTS = ["/proc", "/dev", "/dev/pts", "/sys", "/sys/fs/cgroup", "/sys/fs/cgroup/cpu", "/dev/mqueue", "/dev/shm",
                   "/proc/bus", "/proc/sys", "/proc/acpi", "/sys/firmware", "/sys/devices/virtual/powercap"]


class TestSameConditions(unittest.TestCase):
    """The judge starts the harness the same way in every mode (same arguments, same mounts); the mode reaches it on its
    descriptor 0 only."""

    def setUp(self):
        self.workdir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.workdir)

    def test_modes_differ_only_on_the_harness_input(self):
        docker = FakeDocker()
        run = container.Execution(docker, "/c", {"B": "/b"}, self.workdir)
        harness = [container.HARNESS, "/inputs", "/outputs"]
        run.launch("B", "/e", os.path.join(self.workdir, "s"), [("verify", [container.HARNESS, "verify", "/inputs", "/outputs"])], timeout_seconds=3600)
        run.launch("B", "/e", os.path.join(self.workdir, "s"), [("compression", [container.HARNESS, "compression", "/inputs", "/outputs"])])
        run.launch("B", "/e", os.path.join(self.workdir, "s"), [("compression", judge.VALGRIND + [container.HARNESS, "compression", "/inputs", "/outputs"])],
                         valgrind=True, timeout_seconds=3600)
        seen_items = []
        for command, mounts, entry in docker.calls:
            self.assertEqual(command, ["/chrono/chrono"])
            self.assertEqual(sorted(target.replace(container.LINK, "") for _, target, _ in mounts),
                             sorted(["/chrono", "/inputs", "/outputs", "/variant"] + ["/etc/" + n for n in container.ETC]))
            _, options, line_text = entry.splitlines()
            label, parameters, *argv = line_text.split("\t")
            self.assertEqual(argv[argv.index(container.HARNESS):], [container.HARNESS])
            self.assertEqual(parameters.split(), [label] + harness[1:])
            seen_items.append((options, argv))
        self.assertEqual(seen_items, [("3600 0", [container.HARNESS]), ("1800 0", [container.HARNESS]), ("3600 1", judge.VALGRIND + [container.HARNESS])])
        for wrong_one in ([container.HARNESS], ["/bin/sh", "-c", "x"], [container.HARNESS, "a\tb"]):
            with self.assertRaises(reading.JudgeError):
                run.launch("B", "/e", os.path.join(self.workdir, "s"), [("x", wrong_one)])

    def test_one_host_name_per_judgement(self):
        """A judgement's host name (container.new_judgement) is drawn once: every execution's /etc/hostname holds it, written
        with the other files of /etc and given their fixed times, and Docker.launch gives every container of the judgement
        that same name as --hostname, a container started once more included; never the fixed « judge »; another judgement,
        another name. The real Docker.launch, a stand-in docker first on PATH; the tmpfs mounts are played (no root needed)."""
        stopwatch, build, given, outputs = (os.path.join(self.workdir, n) for n in ("chrono", "build", "given", "seen"))
        for folder in (stopwatch, build, os.path.join(given, "f")):
            os.makedirs(folder)
        folder = os.path.join(self.workdir, "bin")
        os.makedirs(folder)
        with open(os.path.join(folder, "docker"), "w", encoding="utf-8") as f:
            f.write(DOCKER_HOSTNAME)
        os.chmod(os.path.join(folder, "docker"), 0o755)
        docker_log = os.path.join(self.workdir, "docker.log")

        def played(*command, timeout=None):
            if command[0] == "umount":
                for name in os.listdir(command[-1]):
                    shutil.rmtree(os.path.join(command[-1], name))

        tried, real = [], container.Docker._launch

        def once_never_started(docker, command, mounts, pids, entry, timeout_seconds, host_name=None):
            tried.append(host_name)
            if len(tried) == 1:
                raise container.NeverStarted("the runtime failed")
            return real(docker, command, mounts, pids, entry, timeout_seconds, host_name)

        names = []
        with mock.patch.dict(os.environ, {"PATH": folder + os.pathsep + os.environ["PATH"], "FAKE_DOCKER_LOG": docker_log}), \
                mock.patch.object(container, "mount_point", side_effect=played), \
                mock.patch.object(container.Docker, "_launch", once_never_started), contextlib.redirect_stderr(io.StringIO()):
            for _ in range(2):
                names.append(container.new_judgement())
                run = container.Execution(container.Docker("sha256:" + "0" * 64), stopwatch, {"B": build}, self.workdir)
                for mode in ("verify", "compression", "decompression"):
                    run.launch("B", given, outputs, [(mode, [container.HARNESS, mode, "/inputs", "/outputs"])])
        with open(docker_log, encoding="utf-8") as f:
            calls = [json.loads(line_text) for line_text in f]
        self.assertTrue(all(re.fullmatch(r"[0-9a-f]{12}", name) for name in names) and names[0] != names[1], names)
        self.assertEqual([command[command.index("--hostname") + 1] for command, _ in calls], [names[0]] * 3 + [names[1]] * 3,
                         "one name per judgement, in every container of it")
        self.assertEqual([seen[2] for _, seen in calls], [names[0] + "\n"] * 3 + [names[1] + "\n"] * 3, "its /etc/hostname")
        self.assertEqual({(seen[0], seen[1]) for _, seen in calls}, {(container.TIME, container.TIME)},
                         "the fixed access and modification times of /etc's files, read by nothing before the container")
        self.assertEqual(tried[:2], [names[0], names[0]], "a container started once more gets the same name")
        self.assertEqual(container.etc_texts()["hostname"], names[1] + "\n")
        self.assertNotIn("judge", container.ISOLATION)
        self.assertNotIn("judge", container.ETC.values())

    def test_same_docker_request_in_every_mode(self):
        """The Docker command is the same in every mode (bounds, isolation, mounts, their options and their order, the
        image), but for the container's name; only the standard input differs. A stand-in docker, first on PATH, records
        each call made through the real Docker.launch and answers as chrono would."""
        folder = os.path.join(self.workdir, "bin")
        os.makedirs(folder)
        with open(os.path.join(folder, "docker"), "w", encoding="utf-8") as f:
            f.write(DOCKER_STOPWATCH)
        os.chmod(os.path.join(folder, "docker"), 0o755)
        docker_log = os.path.join(self.workdir, "docker.log")
        run = container.Execution(container.Docker("sha256:" + "0" * 64), "/c", {"B": "/b"}, self.workdir)
        outputs = os.path.join(self.workdir, "s")
        with mock.patch.dict(os.environ, {"PATH": folder + os.pathsep + os.environ["PATH"], "FAKE_DOCKER_LOG": docker_log}):
            for mode, prefix_text, valgrind in (("verify", [], False), ("compression", [], False), ("compression", judge.VALGRIND, True)):
                run.launch("B", "/e", outputs, [(mode, prefix_text + [container.HARNESS, mode, "/inputs", "/outputs"])],
                                 valgrind=valgrind)
        with open(docker_log, encoding="utf-8") as f:
            calls = [json.loads(line_text) for line_text in f]
        self.assertEqual(len(calls), 3)
        commands, hosts = [], []
        for command, _ in calls:
            i = command.index("--name")
            self.assertRegex(command[i + 1], r"^bee-judge-[0-9a-f]{12}$")
            command = command[:i + 1] + command[i + 2:]
            i = command.index("--hostname")  # (drawn for each container: no fixed name)
            hosts.append(command[i + 1])
            commands.append(command[:i + 1] + command[i + 2:])
        self.assertEqual(commands, [commands[0]] * 3)
        self.assertEqual(hosts, [container.judgement_host()] * 3, "the judgement's host name, the same in every container")
        command = commands[0]
        self.assertEqual(command[command.index("--ulimit"):command.index("--ulimit") + 4], container.Docker.BOUNDS)
        for option in container.ISOLATION:
            self.assertIn(option, command)
        root = os.path.join(self.workdir, "execution")  # ruche-0117: each execution's own tmpfs, at the same path
        self.assertEqual([c for c in command if c.startswith("type=bind")],
                         [f"type=bind,source={root}/chrono,target={container.LINK * 7}/chrono,readonly",
                          f"type=bind,source={root}/variant,target={container.LINK * 8}/variant,readonly",
                          f"type=bind,source={root}/inputs,target={container.LINK * 9}/inputs,readonly",
                          f"type=bind,source={root}/outputs,target={container.LINK * 10}/outputs"]
                         + [f"type=bind,source={root}/etc/{n},target=/etc/{n},readonly" for n in container.ETC])
        self.assertEqual(command[-2:], ["sha256:" + "0" * 64, "/chrono/chrono"])
        self.assertEqual(len({entry for _, entry in calls}), 3)

    def docker_commands(self, *calls):
        """The docker run commands the real Docker.launch makes for these calls, a stand-in docker first on PATH."""
        folder, docker_log = os.path.join(self.workdir, "bin"), os.path.join(self.workdir, "docker.log")
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, "docker"), "w", encoding="utf-8") as f:
            f.write(DOCKER_STOPWATCH)
        os.chmod(os.path.join(folder, "docker"), 0o755)
        with mock.patch.dict(os.environ, {"PATH": folder + os.pathsep + os.environ["PATH"], "FAKE_DOCKER_LOG": docker_log}):
            for call in calls:
                call()
        with open(docker_log, encoding="utf-8") as f:
            return [json.loads(line_text)[0] for line_text in f]

    def test_one_mount_order_whatever_docker_draws(self):
        """ruche-0136: Docker up to 29.0 sorts the mounts it is given (binds, tmpfs, /dev/shm, /etc's files) by depth alone,
        those of equal depth in an order drawn for each container. Each folder the judge mounts, in an execution's container
        as in a build's, has a depth no other mount of the container shares, Docker's own included (DOCKER_MOUNTS;
        test_depths with Docker): whatever order Docker draws, they come out in one order, and land, through the image's
        link to its root, where they are named. The layout before ruche-0136 (/variant at /etc's depth) fails this check."""
        run = container.Execution(container.Docker("i"), "/c", {"B": "/b"}, self.workdir)
        commands = self.docker_commands(
            lambda: run.launch("B", "/e", os.path.join(self.workdir, "s"), [("verify", [container.HARNESS, "verify", "/inputs", "/outputs"])]),
            lambda: container.Docker("i").launch(["true"], [(self.workdir, n, n != "/output") for n in ("/sources", "/tooling", "/output")],
                                                entry=b"token\n0 0\n"))
        depth = lambda c: os.path.normpath(c).count("/")  # noqa: E731

        def orders(command):
            targets = [o.split("target=")[1].split(",")[0] for o in command if o.startswith("type=bind")]
            folders = [c for c in targets if not c.startswith("/etc/")]
            others = [c for c in targets if c.startswith("/etc/")] + ["/dev/shm"] + [command[i + 1].split(":")[0] for i, o
                                                                                    in enumerate(command) if o == "--tmpfs"]
            unique_ones = len({depth(c) for c in folders}) == len(folders) and \
                not {depth(c) for c in folders} & {depth(c) for c in others + DOCKER_MOUNTS}
            return unique_ones, {tuple(c if c in folders else "" for c in sorted(draw, key=depth))  # where each one comes
                             for draw in itertools.permutations(folders + others)}
        for command, names in zip(commands, (["/chrono", "/variant", "/inputs", "/outputs"], ["/sources", "/tooling", "/output"])):
            unique_ones, drawn = orders(command)
            self.assertTrue(unique_ones)
            self.assertEqual(len(drawn), 1)
            self.assertEqual([c.replace(container.LINK, "") for c in drawn.pop() if c], names)
        old = [o.replace(container.LINK * 7 + "/chrono", "/chrono").replace(container.LINK * 8, container.LINK)
                  for o in commands[0]]  # before ruche-0136: /chrono at depth 1 (/tmp's), /variant at 2 (/etc's)
        self.assertFalse(orders(old)[0])
        self.assertGreater(len(orders(old)[1]), 1)
        image = container.dockerfile([])
        self.assertLess(image.index(f"\nRUN ln -s / {container.LINK}\n"), image.index("\nUSER "))

    def test_tmpfs_in_use_is_an_error(self):
        """ruche-0117: each execution's tmpfs is unmounted at once, not detached (no --lazy): one still in use when its
        container has ended stops the judge with an error, rather than staying alive out of sight."""
        docker, held = FakeDocker(), []
        launch = docker.launch

        def hold_it(command, mounts, **options):
            held.append(os.open(os.path.dirname(mounts[0][0]), os.O_RDONLY))
            return launch(command, mounts, **options)
        docker.launch = hold_it
        root = os.path.join(self.workdir, "execution")
        try:
            with self.assertRaisesRegex(reading.JudgeError, "^umount of an execution's tmpfs failed"):
                container.Execution(docker, "/c", {"B": "/b"}, self.workdir).launch(
                    "B", "/e", os.path.join(self.workdir, "s"), [("verify", [container.HARNESS, "verify", "/inputs", "/outputs"])])
            self.assertTrue(os.path.ismount(root))
        finally:
            for fd in held:
                os.close(fd)
            if os.path.ismount(root):
                container.mount_point("umount", root)
        self.assertEqual(len(held), 1)

    def test_mounted_folders_have_neutral_names(self):
        """A scenario's outputs are mounted on /outputs, as verification's, from a neutral folder renamed afterwards."""
        plugin = toy_plugin.Project({})
        folders = judge.prepare(self.workdir, "verification", plugin.repetition(random.Random(1), plugin.corpus(TOY)), ("f", "z"))
        outputs = judge.outputs_of(self.workdir, "outputs-verification-B", ("f", "z"))
        for folder in list(folders.values()) + list(outputs.values()):
            self.assertRegex(os.path.basename(folder), r"^[0-9a-f]{16}$")
        mounted, test = [], self

        class FakeRun:
            def launch(self, variant, inputs_folder, folder, plan, **options):
                test.assertRegex(os.path.relpath(folder, test.workdir), r"^[0-9a-f]{16}$")
                test.assertEqual([c[-1] for _, c in plan], ["/outputs"])
                mounted.append(folder)
                with open(os.path.join(folder, "output"), "w", encoding="utf-8") as f:
                    f.write(plan[0][0])
                return {plan[0][0]: {}}
        plans = {c: [(s, [container.HARNESS, s, "/inputs", "/outputs"]) for s, cs in plugin.SCENARIOS.items() if cs == c] for c in "fz"}
        measurements, _ = judge.launch_by_side(FakeRun(), "B", folders, outputs, plans, list(plugin.SCENARIOS))
        self.assertEqual(set(measurements), set(plugin.SCENARIOS))
        self.assertEqual(len(set(mounted)), len(plugin.SCENARIOS))
        for s, c in plugin.SCENARIOS.items():
            self.assertEqual(reading.require(outputs[c], f"{s}/output"), s.encode())


class TestRenumbered(unittest.TestCase):
    """test_same_mounts, without Docker: mount ids and anonymous devices, numbers the kernel hands out to the whole host, are
    compared by their rank in each container's record (renumbered), which keeps the tree of mounts and which paths share a
    device: containers made alike compare equal whatever numbers the host left them, and any other tree or sharing differs."""

    # Two containers of one side, made alike, as a GitHub runner recorded them (Tests run 45284136413, 23 November 2026, the f
    # side's first container and its second): the first's mount ids and devices came out other than the five next ones'. The
    # mount lines are the run's, their options cut short; stat:/proc (REST: the run did not print it), the fsid:/chrono,
    # stat:/inputs/#0 and stat:/variant/#0 lines are made up, to show a drawn fsid, an absent path and a device of major 8.
    FIRST = {"mount:/proc": "540 538 0:62 / /proc rw,nosuid,nodev,noexec,relatime - proc proc rw",
             "stat:/proc": "1 0:62 200 40555 0 0 0", "fsid:/proc": "3e:0",
             "mount:/dev": "541 538 0:63 / /dev rw,nosuid - tmpfs tmpfs rw,size=65536k,mode=755,inode64",
             "stat:/dev": "1 0:63 5 40755 0 0 340",
             "mount:/proc/kcore": "516 540 0:63 /null /proc/kcore rw,nosuid - tmpfs tmpfs rw,size=65536k,mode=755,inode64",
             "stat:/proc/kcore": "5 0:63 1 20666 0 0 0",
             "mount:/chrono": "551 538 0:51 /chrono /chrono ro,nosuid,nodev,relatime - tmpfs tmpfs rw,size=4194304k",
             "stat:/chrono": "2 0:51 2 40755 1001 1001 60", "fsid:/chrono": "5d1b2c3a:9e0f4d21",
             "mount:/inputs": "553 538 0:51 /inputs /inputs ro,nosuid,nodev,relatime - tmpfs tmpfs rw,size=4194304k",
             "stat:/inputs": "11 0:51 4 40755 1001 1001 100", "stat:/inputs/#0": "absent", "stat:/variant/#0": "7 8:1 1 100755 0 0 9"}
    NEXT = {"mount:/proc": "353 351 0:61 / /proc rw,nosuid,nodev,noexec,relatime - proc proc rw",
            "stat:/proc": "1 0:61 200 40555 0 0 0", "fsid:/proc": "3d:0",
            "mount:/dev": "354 351 0:62 / /dev rw,nosuid - tmpfs tmpfs rw,size=65536k,mode=755,inode64",
            "stat:/dev": "1 0:62 5 40755 0 0 340",
            "mount:/proc/kcore": "254 353 0:62 /null /proc/kcore rw,nosuid - tmpfs tmpfs rw,size=65536k,mode=755,inode64",
            "stat:/proc/kcore": "5 0:62 1 20666 0 0 0",
            "mount:/chrono": "365 351 0:46 /chrono /chrono ro,nosuid,nodev,relatime - tmpfs tmpfs rw,size=4194304k",
            "stat:/chrono": "2 0:46 2 40755 1001 1001 60", "fsid:/chrono": "5d1b2c3a:9e0f4d21",
            "mount:/inputs": "402 351 0:46 /inputs /inputs ro,nosuid,nodev,relatime - tmpfs tmpfs rw,size=4194304k",
            "stat:/inputs": "11 0:46 4 40755 1001 1001 100", "stat:/inputs/#0": "absent", "stat:/variant/#0": "7 8:1 1 100755 0 0 9"}

    def test_containers_made_alike_compare_equal(self):
        self.assertNotEqual(self.FIRST, self.NEXT)
        first, raw = renumbered(self.FIRST)
        self.assertEqual(renumbered(self.NEXT)[0], first)
        self.assertEqual([first[k].split(" - ")[0] for k in self.FIRST if k.startswith("mount:")],
                         ["#0 #1 0:#0 / /proc rw,nosuid,nodev,noexec,relatime", "#2 #1 0:#1 / /dev rw,nosuid",
                          "#3 #0 0:#1 /null /proc/kcore rw,nosuid", "#4 #1 0:#2 /chrono /chrono ro,nosuid,nodev,relatime",
                          "#5 #1 0:#2 /inputs /inputs ro,nosuid,nodev,relatime"])
        self.assertEqual([first[k] for k in ("stat:/proc/kcore", "fsid:/proc", "fsid:/chrono", "stat:/inputs/#0", "stat:/variant/#0")],
                         ["5 0:#1 1 20666 0 0 0", "device 0:#0", "5d1b2c3a:9e0f4d21", "absent", "7 8:1 1 100755 0 0 9"])
        self.assertEqual((raw["mount:/chrono"], raw["stat:/inputs"], raw["fsid:/proc"]), (("551", "538", "0", "51"), ("0", "51"), ("0", "62")))
        self.assertEqual(set(raw), {k for k in self.FIRST if k.startswith(("mount:", "stat:"))} - {"stat:/inputs/#0"} | {"fsid:/proc"})
        self.assertEqual((fsid_of_device(0, 61), fsid_of_device(0, 300), fsid_of_device(8, 1)), ("3d:0", "10002c:0", "801:0"))

    def test_another_tree_or_sharing_differs(self):
        for key, value in (("mount:/proc/kcore", "254 351 0:62 /null /proc/kcore rw,nosuid - tmpfs tmpfs rw,size=65536k,mode=755,inode64"),
                           ("mount:/inputs", "402 365 0:46 /inputs /inputs ro,nosuid,nodev,relatime - tmpfs tmpfs rw,size=4194304k"),
                           ("mount:/inputs", "365 351 0:46 /inputs /inputs ro,nosuid,nodev,relatime - tmpfs tmpfs rw,size=4194304k"),
                           ("mount:/inputs", "402 351 0:70 /inputs /inputs ro,nosuid,nodev,relatime - tmpfs tmpfs rw,size=4194304k"),
                           ("stat:/inputs", "11 0:62 4 40755 1001 1001 100"), ("stat:/chrono", "2 8:2 2 40755 1001 1001 60"),
                           ("stat:/variant/#0", "7 8:2 1 100755 0 0 9"), ("fsid:/proc", "3e:0"), ("fsid:/chrono", "1:0")):
            with self.subTest(key=key, value=value):
                self.assertNotEqual(renumbered({**self.NEXT, key: value})[0], renumbered(self.FIRST)[0])

    def test_a_split_by_mode_is_found_and_the_hosts_noise_is_not(self):
        """test_same_mounts' check of the raw numbers, on the containers of a run, both sides (verification, two
        repetitions of two timed scenarios, instruction count each)."""
        modes = ["verification", "timed", "timed", "timed", "timed", "instructions"] * 2

        def run(numbers):
            return [(m, {"mount:/chrono": (n, "538", "0", "51"), "stat:/": ("0", n)}) for m, n in zip(modes, numbers)]
        self.assertEqual(split_by_mode(run(["551"] * 12)), {})
        self.assertEqual(split_by_mode(run(["551", "365", "365", "365", "365", "365"] * 2)), {})  # run 45284136413
        self.assertEqual(split_by_mode(run(["503", "503", "503", "359", "359", "359"] * 2)), {})  # run 46072952201
        self.assertEqual(split_by_mode(run([str(n) for n in range(12)])), {})  # every container its own
        self.assertEqual(split_by_mode(run(["551", "365", "365", "365", "365", "551"] * 2)),
                         {"mount:/chrono": ({("365", "538", "0", "51")}, {("551", "538", "0", "51")})})  # stat:/ is REST
        self.assertEqual(list(split_by_mode(run(["551", "365", "365", "365", "365", "552"] + ["365"] * 6))), [])
        self.assertEqual(list(split_by_mode(run(["551", "365", "365", "365", "365", "552", "553"] + ["365"] * 4 + ["554"]))),
                         ["mount:/chrono"])


class TestShuffle(unittest.TestCase):
    """Verification inputs are run again in the measured modes, apart from the measured inputs, drawn from the judge's seed
    (A and B get the same); every input is written shuffled and renamed, the plugin keeping its names."""

    def draw(self, seed, repetitions=3):
        plugin = toy_plugin.Project({})
        rng = random.Random(seed)
        corpus = plugin.corpus(TOY)
        verification = plugin.verification(rng, corpus)
        written_ones, neutral_ones = judge.rename(rng, verification)
        names = {(e.side, e.name): n for e, n in zip(verification, neutral_ones)}
        by_side = {c: [e for e in verification if e.side == c] for c in "fz"}
        rounds = {c: judge.rounds_of(rng, l) for c, l in by_side.items()}
        how_many = {c: -(-len(l) // repetitions) for c, l in by_side.items()}
        return verification, written_ones, names, [(judge.apart(rng, rounds, how_many, names), how_many) for _ in range(repetitions)]

    def test_verification_inputs_renamed(self):
        verification, written_ones, names, _ = self.draw(1)
        inputs.check_inputs(written_ones, ("f", "z"))
        self.assertEqual(sorted(e.name for e in written_ones), [f"e{i:04d}" for i in range(len(verification))])
        self.assertNotEqual([e.data for e in written_ones], [e.data for e in verification], "shuffled")
        by_name = {(e.side, e.name): e for e in written_ones}
        for e in verification:
            self.assertEqual(by_name[(e.side, names[(e.side, e.name)])]._replace(name=e.name), e)

    def test_each_verification_input_runs_again_apart(self):
        """Taken in turn, round after round, each verification input is drawn to run again; the inputs drawn are renamed as
        any input is, and nothing else is among them (no measured input: they run in containers of their own)."""
        verification, written_ones, names, draws = self.draw(1)
        written_one = {(e.side, e.name): e for e in written_ones}
        passed_ones = set()
        for (drawn, shuffled), how_many in draws:
            inputs.check_inputs(drawn, ("f", "z"))
            self.assertTrue(all(re.fullmatch(r"e\d{4}", e.name) for e in drawn))
            self.assertEqual(len(shuffled), sum(how_many.values()))
            self.assertEqual(len(drawn), len(shuffled), "the verification inputs alone")
            by_name = {(e.side, e.name): e for e in drawn}
            for (side, name), verification_name in shuffled.items():
                self.assertEqual(by_name[(side, name)]._replace(name=verification_name), written_one[(side, verification_name)])
            for c in "fz":
                self.assertEqual(sum(1 for side, _ in shuffled if side == c), how_many[c])
            passed_ones |= set(shuffled.values())
        self.assertEqual(passed_ones, {e.name for e in written_ones})

    def test_drawn_from_the_seed(self):
        self.assertEqual(self.draw(7)[3], self.draw(7)[3])
        self.assertNotEqual(self.draw(7)[3], self.draw(8)[3])

    def test_names_translated_for_the_plugin(self):
        root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, root)
        os.makedirs(os.path.join(root, "c"))
        for name in ("e0003", "e0003.6", "e0007"):
            with open(os.path.join(root, "c", name), "wb") as f:
                f.write(name.encode())
        view = reading.Outputs({"f": root}, {("f", "k000"): "e0003", ("f", "a.b"): "e0007"})
        self.assertEqual((view.require("f", "c/k000"), view.require("f", "c/k000.6"), view.read("f", "c/a.b")), (b"e0003", b"e0003.6", b"e0007"))
        self.assertTrue(view.covers("f", "k000") and view.covers("f", "a.b"))
        self.assertIsNone(view.read("f", "c/k001"))

    def test_mixed_input_same_output_as_in_verification(self):
        """A verification input run again in a measured mode: each scenario writes, for it, a part of what verification
        writes, the same for A and B (minizBee's decompression writes its d/ and e/ of verification's d/, e/, ds/, es/).
        A's part says what is expected, each output A's own in verification; B must leave in each scenario what A leaves
        there, by name and kind (a file, a folder, a link, any name), and for the input exactly A's part, each output byte
        for byte its own in verification. B missing a path of A's, adding one, or writing another output is refused; A
        writing nothing, an output it did not write in verification, or one cut short, is a failure to judge."""
        workdir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, workdir)

        def write(path, data):
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as f:
                f.write(data)

        def frozen_one(folder):  # ruche-0036: the judge compares outputs as frozen when their container ended
            return reading.Outputs({"f": os.path.join(workdir, folder)}, frozen={"f": reading.freeze(os.path.join(workdir, folder))})
        for variant in ("va", "vb"):  # each variant's verification: three outputs for the input
            write(os.path.join(workdir, variant, "c", "e0004"), b"output")
            write(os.path.join(workdir, variant, "e", "e0004.6"), b"0 6\n")
            write(os.path.join(workdir, variant, "s", "e0004"), b"stream")
        verification_a, verification = frozen_one("va"), frozen_one("vb")
        self.assertEqual(sorted(judge.outputs_by_input(verification_a.frozen)[("f", "e0004")]), ["c/e0004", "e/e0004.6", "s/e0004"])
        two, mixed = [("compression", "f"), ("compression_bis", "f")], {("f", "e0011"): "e0004"}
        # A: compression writes c/ alone, compression_bis c/ and e/ (each a part of verification's), and a log of its own
        write(os.path.join(workdir, "a", "compression", "c", "e0011"), b"output")
        write(os.path.join(workdir, "a", "compression_bis", "c", "e0011"), b"output")
        write(os.path.join(workdir, "a", "compression_bis", "e", "e0011.6"), b"0 6\n")
        write(os.path.join(workdir, "a", "compression_bis", "harness.log"), b"A's words")
        expected = judge.expected_paths(verification_a, frozen_one("a"), mixed, two)
        self.assertEqual(expected, {("f", "e0011", "compression"): {"c/e0011": "c/e0004"},
                                    ("f", "e0011", "compression_bis"): {"c/e0011": "c/e0004", "e/e0011.6": "e/e0004.6"}})
        # B the same (its own log, under the same name): compared, each output against B's own in verification
        for path in ("compression/c/e0011", "compression_bis/c/e0011"):
            write(os.path.join(workdir, "b", path), b"output")
        write(os.path.join(workdir, "b", "compression_bis", "e", "e0011.6"), b"0 6\n")
        write(os.path.join(workdir, "b", "compression_bis", "harness.log"), b"B's words")

        def compared():
            return judge.same_outputs(expected, verification, frozen_one("b"), frozen_one("a"), two)
        self.assertEqual(compared(), 3)
        # B missing one of A's paths, then adding one A does not leave there (even one verification has), then another output
        os.remove(os.path.join(workdir, "b", "compression_bis", "e", "e0011.6"))
        with self.assertRaisesRegex(reading.Refusal, r"scenario compression_bis: B left other outputs .*\(missing: e/e0011\.6\)"):
            compared()
        write(os.path.join(workdir, "b", "compression_bis", "e", "e0011.6"), b"0 6\n")
        write(os.path.join(workdir, "b", "compression", "s", "e0011"), b"stream")
        with self.assertRaisesRegex(reading.Refusal, r"scenario compression: .*\(more: s"):
            compared()
        shutil.rmtree(os.path.join(workdir, "b", "compression", "s"))
        # every name and kind counts, not only an input's outputs: a link, a folder, other names, an output of no input run
        for name, made in (("link", lambda p: os.symlink("/etc/hostname", p)), ("folder", os.mkdir),
                           ("c/zzz", lambda p: write(p, b"z")), ("c/e0011\n", lambda p: write(p, b"z")),
                           ("c/e١٢٣٤", lambda p: write(p, b"z")), ("c/e9999", lambda p: write(p, b"z"))):
            with self.subTest(name=name):
                path = os.path.join(workdir, "b", "compression", name)
                made(path)
                with self.assertRaisesRegex(reading.Refusal, "scenario compression: B left other outputs .*more: "):
                    compared()
                os.rmdir(path) if os.path.isdir(path) and not os.path.islink(path) else os.remove(path)
        os.remove(os.path.join(workdir, "b", "compression_bis", "harness.log"))
        os.mkdir(os.path.join(workdir, "b", "compression_bis", "harness.log"))
        with self.assertRaisesRegex(reading.Refusal, r"another kind: harness\.log"):
            compared()
        os.rmdir(os.path.join(workdir, "b", "compression_bis", "harness.log"))
        write(os.path.join(workdir, "b", "compression_bis", "harness.log"), b"B's words")
        write(os.path.join(workdir, "b", "compression", "c", "e0011"), b"other")
        with self.assertRaisesRegex(reading.Refusal, "scenario compression: B's output differs"):
            compared()
        measured = frozen_one("b")
        write(os.path.join(workdir, "b", "compression", "c", "e0011"), b"output")
        with self.assertRaisesRegex(reading.Refusal, "fingerprint"):
            judge.same_outputs(expected, verification, measured, frozen_one("a"), two)
        # B writing nothing in that run alone: refused, never a failure to judge
        with self.assertRaisesRegex(reading.Refusal, "missing: "):
            judge.same_outputs(expected, verification, frozen_one("vb"), frozen_one("a"), two)
        # A writing nothing in a scenario, an output it did not write in verification, or one cut short: the judge's failure
        os.remove(os.path.join(workdir, "a", "compression", "c", "e0011"))
        with self.assertRaisesRegex(reading.JudgeError, r"scenario compression: A \(the base\) wrote, for a verification input, no output"):
            judge.expected_paths(verification_a, frozen_one("a"), mixed, two)
        write(os.path.join(workdir, "a", "compression", "c", "e0011"), b"outp")
        with self.assertRaisesRegex(reading.JudgeError, r"output c/e0011 of a verification input differs from its own in verification"):
            judge.expected_paths(verification_a, frozen_one("a"), mixed, two)
        write(os.path.join(workdir, "a", "compression", "c", "e0011"), b"output")
        write(os.path.join(workdir, "a", "compression", "x", "e0011"), b"x")
        with self.assertRaisesRegex(reading.JudgeError, r"an output it did not write in verification \(x/e0011\)"):
            judge.expected_paths(verification_a, frozen_one("a"), mixed, two)


class TestFixedConditions(unittest.TestCase):
    """Fixed times on what a container sees; /variant holds the harness alone; repetitions at least 1."""

    def test_times_and_variant(self):
        workdir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, workdir)
        build_folder = os.path.join(workdir, "build")
        os.makedirs(os.path.join(build_folder, "obj"))
        for name in ("execution", "obj/rle.o"):
            with open(os.path.join(build_folder, name), "wb") as f:
                f.write(name.encode())
        variant = judge.variant(build_folder, os.path.join(workdir, "variant"))
        self.assertEqual(os.listdir(variant), ["execution"])
        container.fixed_times(variant)
        for path in (variant, os.path.join(variant, "execution")):
            st = os.stat(path)
            self.assertEqual((st.st_atime, st.st_mtime), (container.TIME, container.TIME))
        os.remove(os.path.join(build_folder, "execution"))
        os.symlink("/etc/hostname", os.path.join(build_folder, "execution"))
        with self.assertRaises(reading.Refusal):
            judge.variant(build_folder, os.path.join(workdir, "variant-2"))

    def test_repetitions_at_least_one(self):
        for options in (["--repetitions", "0", "--warmup", "0"], ["--warmup", "-1"]):
            with contextlib.redirect_stderr(io.StringIO()) as error, self.assertRaises(SystemExit) as end:
                judge.main(["--tooling", TOY, "--source-a", TOY, "--source-b", TOY] + options)
            self.assertEqual(end.exception.code, 2)
            self.assertIn("--repetitions", error.getvalue())

# ------------------------------------------------------------------ ruche-0036: frozen outputs, drawn order, CPU times

FOUR_SCENARIOS = {"compression": "f", "compression_bis": "f", "decompression": "z", "decompression_bis": "z"}


def toy_with_four_scenarios(folder, toy=TOY):
    """A copy of the toy project with two scenarios per side (the harness does the same work
    in every mode)."""
    shutil.copytree(toy, folder, ignore=shutil.ignore_patterns("__pycache__"))
    for file, old, new in (
            ("plugin", 'SCENARIOS = {"compression": "f", "decompression": "z"}', f"SCENARIOS = {FOUR_SCENARIOS!r}"),
            ("harness", '|| strcmp(mode, "decompression") == 0);',
             '|| strcmp(mode, "decompression") == 0 || strcmp(mode, "compression_bis") == 0\n'
             '         || strcmp(mode, "decompression_bis") == 0);')):
        path = toy_file(folder, file)
        with open(path, encoding="utf-8") as f:
            text = f.read()
        with open(path, "w", encoding="utf-8") as f:
            f.write(replace_with(text, old, new))
    return folder


def toy_harness(inputs_folder, outputs):
    """The toy harness (toy/bee/judge/execution.c), emulated with the plugin's reference codec: the same work in every
    mode, f inputs give c/NAME, z inputs d/NAME and e/NAME."""
    def write(folder, name, bytes_count):
        os.makedirs(os.path.join(outputs, folder), exist_ok=True)
        with open(os.path.join(outputs, folder, name), "wb") as f:
            f.write(bytes_count)
    with open(os.path.join(inputs_folder, "list"), encoding="ascii") as f:
        for line_text in filter(str.strip, f):
            side, name, _ = line_text.split()
            with open(os.path.join(inputs_folder, side, name), "rb") as g:
                data = g.read()
            if side == "f":
                write("c", name, toy_plugin.compress(data))
            else:
                original = toy_plugin.decompress(data)
                write("d", name, original or b"")
                write("e", name, b"-1 0\n" if original is None else b"0 %d\n" % len(original))


class EmulatedDocker:
    """Stand-in for container.Docker: nothing is run; chrono (plan on its standard input) and the toy harness are emulated
    on the host folders of the mounts. Each container is recorded (plan labels, variant, writable mounts, whether they
    were empty, the CPU time answered); `after(self)` is called once each has ended."""

    image = "sha256:" + "0" * 64

    def __init__(self, after=None):
        self.containers, self.after = [], after

    def launch(self, command, mounts, pids=2, entry=None, timeout_seconds=3600):
        host = {target.replace(container.LINK, ""): source for source, target, _ in mounts}  # the image's link, followed
        token, _, *plan = entry.decode().splitlines()
        written_items = [source for source, _, read_only in mounts if not read_only]
        with open(os.path.join(host["/variant"], "execution"), encoding="ascii") as f:
            variant = f.read()
        c = {"labels": [p.split("\t")[0] for p in plan], "variant": variant, "written": written_items,
             "fresh": all(not os.listdir(d) for d in written_items), "tmpfs": all(os.path.ismount(os.path.dirname(d)) for d in written_items)}
        self.containers.append(c)
        lines = []
        for line_text in plan:
            label, parameters, *_ = line_text.split("\t")
            _, c_inputs, c_outputs = parameters.split()
            toy_harness(host[c_inputs], host[c_outputs])
            user, system = 0.001 * len(self.containers), 0.0005
            c["cpu"] = round(user + system, 6)
            lines.append(json.dumps({"token": token, "label": label, "code": 0, "signal": 0, "user_s": user,
                                      "system_s": system, "wall_s": 0.01, "maxrss_kb": 1000, "instructions": 1000}))
        if self.after:
            self.after(self)
        if getattr(self, "exit_code", 0):  # (set by `after`: the command's own exit status, in chrono's line, for this container)
            lines = [line_text.replace('"code": 0', f'"code": {self.exit_code}', 1) for line_text in lines]
            self.exit_code = 0
        return subprocess.CompletedProcess(command, 0, ("\n".join(lines) + "\n").encode(), b"")


def empty_open_folder(workdir):
    """chrono's folder for EmulatedDocker (nothing is run): an empty folder."""
    return container.open_folder(os.path.join(workdir, "chrono"))


def emulated_variant(build_folder, folder):
    """/variant for EmulatedDocker: a harness file that names the variant (the last letter of the folder)."""
    os.makedirs(folder)
    with open(os.path.join(folder, "execution"), "w", encoding="ascii") as f:
        f.write(folder[-1])
    return folder


def fstype_of(point):
    """The type of the file system mounted last on `point` (a real path), read in /proc/self/mountinfo; None if none is."""
    found = None
    with open("/proc/self/mountinfo", encoding="utf-8", errors="replace") as f:
        for line_text in f:
            fields = line_text.split()
            if re.sub(r"\\([0-7]{3})", lambda m: chr(int(m.group(1), 8)), fields[4]) == point:
                found = fields[fields.index("-") + 1]
    return found


class TestOrderAndFingerprints(unittest.TestCase):
    """ruche-0036, without Docker: judge.main on the toy with two scenarios per side, container.Docker emulated."""

    @classmethod
    def setUpClass(cls):
        cls.workdir = tempfile.mkdtemp(prefix="bee-order-")
        cls.base = toy_with_four_scenarios(os.path.join(cls.workdir, "toy"))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.workdir, ignore_errors=True)

    def run_the_judge(self, after=None, seed="00" * 16, order_seed=None, base=None):
        base, emulated, output_text = base or self.base, EmulatedDocker(after), io.StringIO()
        with mock.patch.object(judge.shutil, "which", return_value="/usr/bin/docker"), \
                mock.patch.object(judge.container, "build_image", return_value="image"), \
                mock.patch.object(judge.container, "image_id", return_value="sha256:" + "0" * 64), \
                mock.patch.object(judge, "variant", side_effect=emulated_variant), \
                mock.patch.object(judge.container, "Docker", return_value=emulated), \
                mock.patch.object(judge.container, "compile_stopwatch", side_effect=lambda docker, workdir: empty_open_folder(workdir)), \
                mock.patch.object(judge, "build", return_value=surveys()), \
                contextlib.redirect_stdout(output_text), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(judge.main(["--tooling", base, "--source-a", base, "--source-b", base, "--repetitions", "3"]
                                       + (["--seed", seed] if seed else []) + (["--order-seed", order_seed] if order_seed else [])), 0)
        return json.loads(output_text.getvalue()), emulated

    def test_each_build_on_a_bounded_folder_given_back_before_any_execution(self):
        """Each variant's build writes on a memory file system of its own (judge.BUILD_MB, BUILD_FILES), mounted before its
        build and given back once both variants' programs are copied out, before the first execution's; the work folder is
        then removed whole. (The mounts are played: no root needed.)"""
        asked, built, mounted = [], [], set()

        def recorded(*command, timeout=None):
            asked.append(command)
            if command[0] == "mount":
                mounted.add(command[-1])
            else:
                for name in os.listdir(command[-1]):
                    shutil.rmtree(os.path.join(command[-1], name))
                mounted.discard(command[-1])

        def build(docker, plugin, sources, tooling, output, label, workdir):
            built.append((label, output in mounted, len(mounted)))
            os.makedirs(os.path.join(output, "obj", "deep"))
            return surveys()
        work = tempfile.mkdtemp(prefix="bee-builds-")
        self.addCleanup(shutil.rmtree, work, ignore_errors=True)
        base, emulated, output_text = self.base, EmulatedDocker(), io.StringIO()
        with mock.patch.dict(os.environ), mock.patch.object(judge.shutil, "which", return_value="/usr/bin/docker"), \
                mock.patch.object(judge.container, "build_image", return_value="image"), \
                mock.patch.object(judge.container, "image_id", return_value="sha256:" + "0" * 64), \
                mock.patch.object(judge, "variant", side_effect=emulated_variant), \
                mock.patch.object(judge.container, "Docker", return_value=emulated), \
                mock.patch.object(judge.container, "compile_stopwatch", side_effect=lambda docker, workdir: empty_open_folder(workdir)), \
                mock.patch.object(judge, "build", side_effect=build), mock.patch.object(container, "mount_point", side_effect=recorded), \
                contextlib.redirect_stdout(output_text), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(judge.main(["--tooling", base, "--source-a", base, "--source-b", base, "--repetitions", "3",
                                         "--seed", "00" * 16, "--workdir", work]), 0)
        self.assertEqual(built, [("A", True, 2), ("B", True, 2)])
        points = [(c[0], os.path.basename(c[-1])) for c in asked]
        self.assertEqual(points[:4], [("mount", "build-A"), ("mount", "build-B"), ("umount", "build-B"), ("umount", "build-A")])
        self.assertTrue(asked[0][4].startswith(f"size={judge.BUILD_MB}m,nr_inodes={judge.BUILD_FILES},"), asked[0][4])
        self.assertEqual({p for p in points[4:]}, {("mount", "execution"), ("umount", "execution")})
        self.assertEqual(os.listdir(work), [])

    def test_drawn_order_and_processor_time(self):
        """The order is drawn at each repetition, the same for A and B, from its own seed (secrets, independent of the
        inputs' seed) recorded in judge.json, and is the order run; each scenario's CPU time is the one chrono measured; one
        command and one fresh writable folder per container."""
        report, emulated = self.run_the_judge(order_seed="00" * 16)
        self.assertEqual(len(emulated.containers), 2 * 2 + 2 * 4 * 4 + 2 * 4 + 2 * 2 + 2 * 2)  # verification, 1 + 3 repetitions, apart,
        # instructions and apart under the counter
        for c in emulated.containers:  # ruche-0117: its fresh writable folder on its own tmpfs, mounted for it
            self.assertEqual((len(c["labels"]), len(c["written"]), c["fresh"], c["tmpfs"]), (1, 1, True, True))
        unfolding = report["judge"]["scenarios"]["steps"]
        self.assertEqual([e["step"] for e in unfolding], ["warmup", "measurement", "measurement", "measurement", "apart",
                                                        "instructions", "instructions_apart"])
        self.assertEqual([e["variants"] for e in unfolding], ["AB", "BA", "AB", "BA", "AB", "AB", "AB"])
        instructions_given = []
        for e in unfolding:
            expected_items = toy_plugin.Project.INSTRUCTIONS if e["step"].startswith("instructions") else FOUR_SCENARIOS
            self.assertEqual(sorted(e["order"]), sorted(expected_items))
            instructions_given += [(v, s, e["cpu_time_s"][v][s]) for v in e["variants"] for s in e["order"]]
        runs_launched = [(c["variant"], c["labels"][0], c["cpu"]) for c in emulated.containers if c["labels"] != ["verify"]]
        self.assertEqual(runs_launched, instructions_given)
        self.assertGreater(len({tuple(e["order"]) for e in unfolding[:4]}), 1)

        def orders(r):
            return [e["order"] for e in r["judge"]["scenarios"]["steps"]]

        def drawn(order_seed):  # the orders the recorded order seed alone gives
            draw = random.Random(bytes.fromhex(order_seed))
            measured = [draw.sample(list(FOUR_SCENARIOS), 4) for _ in range(5)]  # 1 + 3 repetitions, then apart
            counted = draw.sample(list(toy_plugin.Project.INSTRUCTIONS), 2)
            return measured + [counted, counted]  # (the counter's verification inputs apart in the count's own order)
        self.assertEqual((report["judge"]["scenarios"]["order_seed"], orders(report)), ("00" * 16, drawn("00" * 16)))
        self.assertEqual(orders(self.run_the_judge(seed="01" * 16, order_seed="00" * 16)[0]), orders(report))  # not from --seed
        seeds = {report["judge"]["scenarios"]["order_seed"]}
        for _ in range(2):  # same --seed, order seed from secrets: recorded, and it alone gives the orders
            other = self.run_the_judge()[0]
            order_seed = other["judge"]["scenarios"]["order_seed"]
            self.assertRegex(order_seed, r"\A[0-9a-f]{32}\Z")
            self.assertEqual(orders(other), drawn(order_seed))
            self.assertEqual((other["judge"]["seed"], other["judge"]["verification"]), (report["judge"]["seed"], report["judge"]["verification"]))
            seeds.add(order_seed)
        self.assertEqual(len(seeds), 3)

    def test_where_each_seed_came_from(self):
        """ruche-0136: judge.json says, for each seed (the inputs', the order's), whether the judge drew it or it was given on the
        command line (--seed, --order-seed: a local reproduction); only a report whose seeds were both drawn passes
        report.py --verify."""
        path = os.path.join(self.workdir, "seeds.json")
        for seed, order_seed, origins in ((None, None, ("drawn", "drawn")), ("00" * 16, None, ("given", "drawn")),
                                               (None, "01" * 16, ("drawn", "given")), ("00" * 16, "01" * 16, ("given", "given"))):
            with self.subTest(seed=seed, order_seed=order_seed):
                j = self.run_the_judge(seed=seed, order_seed=order_seed)[0]
                j["judge"].update(base="2" * 40, head="3" * 40)
                self.assertEqual(j["judge"]["seed_origin"], dict(zip(("seed", "order_seed"), origins)))
                self.assertEqual((j["judge"]["seed"] == seed, j["judge"]["scenarios"]["order_seed"] == order_seed),
                                 (seed is not None, order_seed is not None))
                with open(path, "w", encoding="utf-8") as f:
                    json.dump(j, f)
                if origins == ("drawn", "drawn"):
                    self.assertEqual(report.verify(path, report.publish(path, "0"), "2" * 40, "3" * 40), j)
                else:
                    with self.assertRaisesRegex(report.Gap, "seed given"):
                        report.verify(path, report.publish(path, "0"), "2" * 40, "3" * 40)

    def test_each_execution_on_its_own_tmpfs(self):
        """ruche-0117: each container's folders are on a tmpfs mounted for it alone, of fixed bounds: whatever the containers
        before it wrote, each finds a mount point of its own, of type tmpfs (/proc/self/mountinfo), on a device other than its
        parent folder's, of the same size and files, holding only what the judge put there (its outputs folder empty when it
        starts; a file left at its root after each container would show in the next one's listing, were a tmpfs reused
        uncleaned), and nothing of it remains after the judge. The device's number is not compared from one container to the
        next: the kernel hands out anonymous device numbers to the whole host and reuses them once freed, so they agree only
        on a quiet host (the judge cannot make them agree on a busy one; test_same_mounts compares which paths share one)."""
        seen_items = []

        def after(emulated):
            written = emulated.containers[-1]["written"][0]
            root = os.path.realpath(os.path.dirname(written))
            fs = os.statvfs(written)
            seen_items.append((os.path.ismount(root), fstype_of(root), os.stat(root).st_dev != os.stat(os.path.dirname(root)).st_dev,
                               os.stat(written).st_dev == os.stat(root).st_dev, fs.f_blocks * fs.f_frsize, fs.f_files))
            self.assertEqual(sorted(os.listdir(root)), ["chrono", "etc", "inputs", "outputs", "variant"])
            with open(os.path.join(root, "left_behind"), "w", encoding="ascii") as f:  # gone with its tmpfs, or seen next time
                f.write("x")
        _, emulated = self.run_the_judge(after)
        self.assertEqual(len(seen_items), len(emulated.containers))
        self.assertEqual(set(seen_items), {(True, "tmpfs", True, True, 4 << 30, 262144)})
        self.assertEqual({(c["fresh"], c["tmpfs"]) for c in emulated.containers}, {(True, True)})
        self.assertFalse(any(os.path.ismount(os.path.dirname(c["written"][0])) for c in emulated.containers))

    def test_suspicious_most_serious_first(self):
        """ruche-0117: judge.json lists the most serious constructs first (SEVERITY), SUSPICIOUS_MAX at most, and counts each kind."""
        found_ones = [{"type": "source", "detail": f"pragma {i}"} for i in range(judge.SUSPICIOUS_MAX + 20)]
        found_ones += [{"type": "symbol", "detail": "s"}, {"type": "unknown", "detail": "?"}, {"type": "instruction", "detail": "g"}]
        with mock.patch.object(judge.analysis, "analyse", return_value=found_ones), \
                mock.patch.object(judge.platform, "machine", return_value="x86_64"):
            j = self.run_the_judge()[0]["judge"]
        self.assertEqual([s["type"] for s in j["suspicious_constructs"][:3]], ["instruction", "symbol", "source"])
        self.assertEqual((len(j["suspicious_constructs"]), j["suspicious_constructs_omitted"]), (judge.SUSPICIOUS_MAX, 23))
        self.assertEqual(j["suspicious_constructs_by_type"], {"instruction": 1, "unknown": 1, "source": 120, "symbol": 1})
        # a function never allowed is no note: B is refused for it before anything of its own runs
        never = found_ones + [{"type": "forbidden_call", "detail": "getenv (rle.o): a function"}]
        with mock.patch.object(judge.analysis, "analyse", return_value=never), \
                mock.patch.object(judge.platform, "machine", return_value="x86_64"), self.assertRaisesRegex(reading.Refusal, "never allowed.*getenv"):
            self.run_the_judge()

    def test_fixed_metric_read_on_verification_alone(self):
        """ruche-0117: a fixed metric that no scenario computes from its timed outputs (the ratio, here the base's scenario
        returns none) is flagged in judge.json and never beyond the noise, even where the sign test says so; the toy's own
        ratio, read on its timed outputs, is not flagged."""
        base = os.path.join(self.workdir, "without-ratio")
        if not os.path.isdir(base):
            shutil.copytree(self.base, base)
            path = toy_file(base, "plugin")
            with open(path, encoding="utf-8") as f:
                text = f.read()
            with open(path, "w", encoding="utf-8") as f:
                f.write(replace_with(text, ', ratio=sum(handled) / compressed if compressed else None)', ")"))
        true_one = stats.sign_test
        with mock.patch.object(judge.stats, "sign_test", side_effect=lambda a, b, direction: dict(true_one(a, b, direction), beyond_noise=True)):
            honest_one, without_ratio = self.run_the_judge()[0], self.run_the_judge(base=base)[0]
        self.assertEqual(honest_one["judge"]["verification"]["fixed_without_measurement"], [])
        self.assertEqual(without_ratio["judge"]["verification"]["fixed_without_measurement"], ["ratio"])
        for report_, only_this in ((honest_one, False), (without_ratio, True)):
            ratio = report_["metrics"]["ratio"]
            self.assertEqual((ratio["verification_only"], ratio["beyond_noise"]), (only_this, not only_this))
            self.assertTrue(report_["metrics"]["compression_throughput"]["beyond_noise"])
            self.assertFalse(report_["metrics"]["compression_throughput"]["verification_only"])

    def test_outputs_changed_after_fingerprint(self):
        """An output changed, added or removed after its container ended (here, while the next container runs) is refused;
        the base's own (A's), a failure to judge, never the candidate's refusal."""
        def change(action, variant="B"):
            def after(emulated):
                before, last = emulated.containers[-2:] if len(emulated.containers) > 1 else (None, None)
                if emulated.changed_ones or not before or "verify" in before["labels"] + last["labels"] \
                        or before["variant"] != last["variant"] or before["variant"] != variant:
                    return
                workdir = os.path.dirname(os.path.dirname(before["written"][0]))  # <workdir>/execution/outputs (ruche-0117)
                found_items = glob.glob(os.path.join(workdir, "*", before["labels"][0]))
                if len(found_items) != 1:  # (the other variant's of the same scenario is there too: a pass where this one runs first)
                    return
                emulated.changed_ones = True
                action(found_items[0])  # the previous scenario's frozen folder, renamed <side>/<scenario>
            return after
        first = lambda d: sorted(os.path.join(r, n) for r, _, names in os.walk(d) for n in names)[0]  # noqa: E731
        for name, action in (("changed", lambda d: add_to(first(d), b"x")), ("removed", lambda d: os.remove(first(d))),
                            ("added", lambda d: add_to(os.path.join(d, "addition"), b""))):
            with self.subTest(name=name), mock.patch.object(EmulatedDocker, "changed_ones", False, create=True), \
                    self.assertRaises(reading.Refusal) as e:
                self.run_the_judge(change(action))
            self.assertIn("after their fingerprint" if name == "added" else "after its fingerprint", str(e.exception))
            with self.subTest(name=name, variant="A"), mock.patch.object(EmulatedDocker, "changed_ones", False, create=True), \
                    self.assertRaises(reading.JudgeError) as e:
                self.run_the_judge(change(action, "A"))
            self.assertNotIsInstance(e.exception, judge.TipFault)  # (A's runs come once B is built: not said to be the tip's)
            self.assertIn("after their fingerprint" if name == "added" else "after its fingerprint", str(e.exception))

    def test_the_runs_apart_hold_B_to_the_part_A_writes_in_each_mode(self):
        """In the containers that run the verification inputs again apart, each scenario writes a part of what verification
        writes, the same for A and B (here, as minizBee's harness does, the decompression scenarios leave out the status
        files e/ there): judged correct. B leaving out one of A's outputs there, or all of them, adding one (an output, a
        link, a folder, another name), or writing another part than A's, is refused, never a failure to judge. A writing no
        output at all there, an output cut short, or a run that ends otherwise than with 0, is a failure to judge."""
        apart = 2 * 2 + 2 * 4 * 4  # (verification, 1 + 3 repetitions: then the four scenarios apart, A's, then B's)

        def files_of(folder):
            return sorted(os.path.join(r, n) for r, _, names in os.walk(folder) for n in names)

        def hooked(changes, parts="AB"):  # {variant: what it does to a run apart's outputs}; whose runs apart leave out e/
            def after(emulated):
                c, rank = emulated.containers[-1], len(emulated.containers) - 1
                if apart <= rank < apart + 8:
                    if c["variant"] in parts:
                        for path in files_of(c["written"][0]):
                            if f"{os.sep}e{os.sep}" in path:  # (each mode its part: no status file in a run apart)
                                os.remove(path)
                    if c["variant"] in changes:
                        changes[c["variant"]](emulated, c["written"][0], files_of(c["written"][0]))
            return after

        def exits(emulated, folder, files):
            emulated.exit_code = 1
        report = self.run_the_judge(hooked({}))[0]
        self.assertGreater(report["judge"]["verification"]["outputs_compared"], 0)
        for variant, change, parts, raised, words in (
                ("B", lambda e, d, files: os.remove(files[0]), "AB", reading.Refusal, "missing: "),
                ("B", lambda e, d, files: [os.remove(path) for path in files], "AB", reading.Refusal, "missing: "),
                ("B", lambda e, d, files: shutil.copyfile(files[0], files[0] + ".more"), "AB", reading.Refusal, "more: "),
                ("B", lambda e, d, files: os.symlink("/etc/hostname", os.path.join(d, "link")), "AB", reading.Refusal, "more: link"),
                ("B", lambda e, d, files: os.mkdir(os.path.join(d, "folder")), "AB", reading.Refusal, "more: folder"),
                ("B", lambda e, d, files: add_to(os.path.join(d, "zzz"), b"z"), "AB", reading.Refusal, "more: zzz"),
                (None, None, "A", reading.Refusal, "more: "),  # (B writes e/ where A leaves it out: another part)
                (None, None, "B", reading.Refusal, "missing: "),  # (B leaves out e/ where A writes it)
                ("A", lambda e, d, files: [os.remove(path) for path in files], "AB", reading.JudgeError,
                 "A (the base) wrote, for a verification input, no output"),
                ("A", lambda e, d, files: os.truncate(files[0], 1), "AB", reading.JudgeError, "differs from its own in verification"),
                ("A", exits, "AB", reading.JudgeError, "A/")):
            with self.subTest(variant=variant, parts=parts, words=words), self.assertRaises(raised) as e:
                self.run_the_judge(hooked({variant: change} if variant else {}, parts))
            self.assertIn(words, str(e.exception))
            self.assertEqual(type(e.exception) is reading.Refusal, raised is reading.Refusal)


# ------------------------------------------------------------------ a stand-in for the GitHub CLI (the declared history)

# Stand-in for the GitHub CLI (`gh api repos/O/R/compare/BASE...HEAD --jq .status`), put first on PATH as TestFailClosed
# does with its tools. It logs its arguments and whether it got a token; FAKE_GH_STATE forces the answer, FAKE_GH_CODE
# its exit code, FAKE_GH_DELAY makes it slow; otherwise it answers from the ancestry in the repository FAKE_GH_REPO.
FAKE_GH = r'''#!/usr/bin/env python3
import os, re, subprocess, sys, time
with open(os.environ["FAKE_GH_LOG"], "a") as f:
    f.write(" ".join(sys.argv[1:]) + (" +token" if os.environ.get("GH_TOKEN") else "") + "\n")
time.sleep(float(os.environ.get("FAKE_GH_DELAY", "0")))
if os.environ.get("FAKE_GH_CODE", "0") != "0":
    sys.exit(int(os.environ["FAKE_GH_CODE"]))
if "FAKE_GH_BYTES" in os.environ:  # bytes that are not UTF-8
    sys.stdout.buffer.write(b"\xff\xfebehind\n")
    sys.exit(0)
if "FAKE_GH_STATE" in os.environ:
    print(os.environ["FAKE_GH_STATE"])
    sys.exit(0)
base, head = re.fullmatch(r"repos/[^/]+/[^/]+/compare/([^.]+)\.\.\.(.+)", sys.argv[2]).groups()
repo = ["git", "-C", os.environ["FAKE_GH_REPO"], "merge-base", "--is-ancestor"]
if base == head:
    print("identical")
elif subprocess.run(repo + [head, base]).returncode == 0:
    print("behind")
elif subprocess.run(repo + [base, head]).returncode == 0:
    print("ahead")
else:
    sys.exit(1)
'''


def fake_gh(folder):
    """Writes the stand-in gh into folder/bin; returns (PATH with it first, the log of its calls)."""
    os.makedirs(os.path.join(folder, "bin"), exist_ok=True)
    with open(os.path.join(folder, "bin", "gh"), "w", encoding="utf-8") as f:
        f.write(FAKE_GH)
    os.chmod(os.path.join(folder, "bin", "gh"), 0o755)
    return os.path.join(folder, "bin") + os.pathsep + os.environ["PATH"], os.path.join(folder, "gh.log")


# A judge's report: as judge.py writes it, with 100 suspicious constructs listed and 3 left out.
REPORT = {"repetitions": 10, "metrics": {"compression_throughput": {"gain": 0.25}}, "judge": {
    "version": 3, "common": judge.common_tag(), "source": "Bee-ruche/hive@" + "1" * 40, "base": "2" * 40, "head": "3" * 40,
    "project": "toy", "plugin": "ab" * 32, "code": 0, "outcome": "correct", "seed": "cd" * 16,
    "seed_origin": {"seed": "drawn", "order_seed": "drawn"}, "image": "bee-common-judge:0123456789abcdef",
    "image_id": "sha256:" + "ef" * 32, "suspicious_constructs_omitted": 3, "verification": {"outputs_compared": 57},
    "suspicious_constructs": [{"type": "source", "detail": f"pragma {i}"} for i in range(judge.SUSPICIOUS_MAX)]}}


class TestExactThroughTheJudge(unittest.TestCase):
    """judge.main with EXACT figures, container.Docker emulated (as TestOrderAndFingerprints): a figure no scenario returns,
    with no scenario at all, judged exact; a timed figure declared exact, which differs between repetitions, stops the judge."""

    def setUp(self):
        self.workdir = tempfile.mkdtemp(prefix="bee-exact-")
        self.addCleanup(shutil.rmtree, self.workdir, ignore_errors=True)

    def toy(self, name, *changes):
        base = os.path.join(self.workdir, name)
        shutil.copytree(TOY, base, ignore=shutil.ignore_patterns("__pycache__"))
        path = toy_file(base, "plugin")
        with open(path, encoding="utf-8") as f:
            text = f.read()
        for old, new in changes:
            text = replace_with(text, old, new)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        return base

    def judged(self, base, repetitions=3):
        emulated, output_text = EmulatedDocker(), io.StringIO()
        # (judging sets GIT_ALLOW_PROTOCOL in the process's environment: given back, so that no later test finds it)
        with mock.patch.dict(os.environ), mock.patch.object(judge.shutil, "which", return_value="/usr/bin/docker"), \
                mock.patch.object(judge.container, "build_image", return_value="image"), \
                mock.patch.object(judge.container, "image_id", return_value="sha256:" + "0" * 64), \
                mock.patch.object(judge, "variant", side_effect=emulated_variant), \
                mock.patch.object(judge.container, "Docker", return_value=emulated), \
                mock.patch.object(judge.container, "compile_stopwatch", side_effect=lambda docker, workdir: empty_open_folder(workdir)), \
                mock.patch.object(judge, "build", return_value=surveys()), \
                contextlib.redirect_stdout(output_text), contextlib.redirect_stderr(io.StringIO()):
            code = judge.main(["--tooling", base, "--source-a", base, "--source-b", base, "--repetitions", str(repetitions)])
        return code, json.loads(output_text.getvalue()), emulated

    def test_a_figure_no_scenario_returns_with_no_scenario_at_all(self):
        """lieroBee's shape without its play scenario: SCENARIOS empty, the exact figure read on verification alone, the same
        value at every repetition; A against itself: exact, neither better nor worse, one repetition enough."""
        base = self.toy("no-scenario", ('SCENARIOS = {"compression": "f", "decompression": "z"}', "SCENARIOS = {}"),
                        ('INSTRUCTIONS = ("compression", "decompression")', "INSTRUCTIONS = ()"),
                        ('    METHOD = {"max_memory_kb"', '    EXACT = ("ratio",)\n    METHOD = {"max_memory_kb"'))
        for repetitions in (1, 3):
            with self.subTest(repetitions=repetitions):
                code, report_, emulated = self.judged(base, repetitions)
                ratio = report_["metrics"]["ratio"]
                self.assertEqual(code, 0)
                self.assertEqual((ratio["exact"], ratio["verification_only"], ratio["beyond_noise"], ratio["degradation_beyond_noise"]),
                                 (True, True, False, False))
                self.assertEqual(len(ratio["A"]["values"]), repetitions)
                self.assertEqual(len(set(ratio["A"]["values"] + ratio["B"]["values"])), 1)
                self.assertEqual(report_["metrics"]["max_memory_kb"]["exact"], False)
                self.assertIn("exact", report_["method"])
                self.assertEqual([c["labels"] for c in emulated.containers], [["verify"]] * 4)  # (two sides, A and B: no scenario run)

    def test_a_timed_figure_declared_exact_stops_the_judge(self):
        """The emulated processor time grows with each container: a throughput declared exact differs between repetitions, a
        failure to judge (JudgeError), never a verdict; a figure that is the same at every run (the emulated memory) passes."""
        base = self.toy("timed", ('    METHOD = {"max_memory_kb"', '    EXACT = ("compression_throughput",)\n    METHOD = {"max_memory_kb"'))
        with self.assertRaisesRegex(reading.JudgeError, "the exact figure compression_throughput is not exact: A gave 3 different values"):
            self.judged(base)
        base = self.toy("memory", ('    METHOD = {"max_memory_kb"', '    EXACT = ("max_memory_kb",)\n    METHOD = {"max_memory_kb"'))
        code, report_, _ = self.judged(base)
        memory = report_["metrics"]["max_memory_kb"]
        self.assertEqual((code, memory["exact"], memory["A"]["values"], memory["beyond_noise"]), (0, True, [1000] * 3, False))
        self.assertIn("exact: the same", self.table(report_))
        self.assertNotIn("exact", report_["metrics"]["ratio"]["sign_test"])

    def test_a_suspicious_construct_is_one_line_of_the_log(self):
        """A detail and a « where » are text of the judged code: each construct is one line, with no mention and no link."""
        found, said = {"type": "bytes", "detail": "a\njudge: b @octocat", "where": ".text+0x1 (c\n::d https://x.example)"}, []
        with mock.patch.object(judge, "analysed", return_value=[found]), mock.patch.object(judge, "log", side_effect=said.append):
            self.judged(self.toy("suspect"))
        self.assertEqual([line for line in said if "octocat" in line or "x.example" in line],
                         ["suspicious construct: a judge: b @ octocat; where: .text+0x1 (c : :d hxxps://x.example)"])
        # the longest detail and « where » analysis.py gives, each character doubled once shown: the head is there still
        found, said = {"type": "bytes", "detail": "syscall: " + "@" * 291, "where": ".text+0x1 " + ":" * 590}, []
        with mock.patch.object(judge, "analysed", return_value=[found]), mock.patch.object(judge, "log", side_effect=said.append):
            self.judged(self.toy("padded"))
        shown = [line for line in said if line.startswith("suspicious construct: ")]
        self.assertEqual(len(shown), 1, shown)
        self.assertRegex(shown[0], r"^suspicious construct: syscall: (@ )+; where: \.text\+0x1 (: )+:$")

    @staticmethod
    def table(report_):
        with contextlib.redirect_stderr(io.StringIO()) as shown:
            stats.show_table(report_)
        return shown.getvalue()

    def test_the_table_shows_a_figure_B_gives_no_value_of(self):
        """A figure with no value for B: the table says « - » for B, and the judgement goes on."""
        metrics = judge.metrics_section([("throughput", "higher", "MB/s")], (), {"A": [{"throughput": 2.0}] * 3,
                                                                                  "B": [{"throughput": None}] * 3}, [], 3)
        line = [l for l in self.table({"metrics": metrics}).splitlines() if l.startswith("throughput")]
        self.assertRegex(line[0], r"^throughput +2\.000 +- +- ")


class TestReport(unittest.TestCase):
    """report.py (ruche-0038): the report's figures are read strictly, and the report itself within bounds."""

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="bee-report-")
        self.path = os.path.join(self.dir, "judge.json")

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_figures(self):
        data = json.dumps(REPORT).encode()
        self.assertEqual(report.digits(data)["suspects"], str(judge.SUSPICIOUS_MAX + 3))
        local = dict(REPORT, judge=dict(REPORT["judge"], base=None, head=None))  # judge.py run by hand: no commits named
        self.assertEqual([report.digits(json.dumps(local).encode())[k] for k in ("base", "head")], ["", ""])
        judge_ = REPORT["judge"]
        # (the section under the key « juge », as judges before judge-v4 wrote it, is not read: no judge section)
        wrong_one = [b"[]", b"{}", b"{\"judge\": []}", json.dumps({"juge": judge_}).encode(), b"\xff", json.dumps(dict(REPORT, judge={})).encode()]
        wrong_one += [json.dumps(dict(REPORT, judge=dict(judge_, **{key: value}))).encode() for key, value in (
            ("suspicious_constructs_omitted", -1), ("suspicious_constructs_omitted", True), ("suspicious_constructs_omitted", "3"),
            ("suspicious_constructs", "abc"), ("suspicious_constructs", None), ("plugin", "x"), ("plugin", "AB" * 32),
            ("seed", ""), ("seed", 12), ("base", "main"), ("head", "3" * 39), ("verification", {"outputs_compared": -1}),
            ("verification", {"outputs_compared": 1.5}), ("verification", {"outputs_compared": True}), ("verification", {}))]
        for data in wrong_one:
            with self.subTest(data=data[:80]), self.assertRaises(ValueError):
                report.digits(data)

    def test_verify_requires_code_0_and_the_judged_commits(self):
        """ruche-0117: report.py --verify also checks the published code (0) and the report's base and head against the judged
        commits it is given; any other exit than 0 blocks the verdict."""
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(REPORT, f)
        published_ones, commits = report.publish(self.path, "0"), (REPORT["judge"]["base"], REPORT["judge"]["head"])
        self.assertEqual(report.verify(self.path, published_ones, *commits)["judge"]["plugin"], "ab" * 32)
        without_code = {k: v for k, v in published_ones.items() if k != "code"}
        for published_, base, head in ((dict(published_ones, code="1"), *commits), (dict(published_ones, code="2"), *commits), (without_code, *commits),
                                      (published_ones, commits[1], commits[0]), (published_ones, "0" * 40, commits[1]), (published_ones, commits[0], ""),
                                      (published_ones, "AB" * 20, commits[1]), (published_ones, None, commits[1]),
                                      (published_ones, commits[0], commits[1] + "\n")):
            with self.subTest(code=published_.get("code"), base=base, head=head), self.assertRaises(report.Gap):
                report.verify(self.path, published_, base, head)
        outputs = os.path.join(self.dir, "published.json")
        with open(outputs, "w") as f:
            json.dump(published_ones, f)
        command = [sys.executable, os.path.join(HERE, "report.py"), self.path, "--verify", outputs]
        self.check_the_seeds(published_ones, commits)
        for arguments, code in ((["--base", commits[0], "--head", commits[1]], 0), (["--base", commits[0], "--head", commits[0]], 1),
                                ([], 2), (["--base", commits[0]], 2), (["--head", commits[1], "--base", commits[0]], 2)):
            with self.subTest(arguments=arguments):
                self.assertEqual(subprocess.run(command + arguments, capture_output=True).returncode, code)

    def check_the_seeds(self, published_ones, commits):
        """ruche-0136: a report with a seed given on the command line (a local reproduction), or that does not say where its
        seeds came from, is never taken for a judgement: --verify refuses it, its figures and SHA-256 published or not."""
        for origins in ({"seed": "given", "order_seed": "drawn"}, {"seed": "drawn", "order_seed": "given"},
                         {"seed": "drawn"}, None, "drawn", {"seed": "drawn", "order_seed": "drawn", "x": 1}):
            reproduction = dict(REPORT, judge=dict(REPORT["judge"], seed_origin=origins))
            if origins is None:
                del reproduction["judge"]["seed_origin"]
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump(reproduction, f)
            with self.subTest(origins=origins), self.assertRaisesRegex(report.Gap, "seed"):
                report.verify(self.path, report.publish(self.path, "0"), *commits)
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(REPORT, f)

    def test_verify_refuses_a_report_changed_after_it_was_published(self):
        """ruche-0038: report.py --code publishes judge.json's SHA-256 and key figures; report.py --verify, given those figures,
        refuses a report changed in between (its bytes, a figure, its suspects), a published figure changed, a link, or no report."""
        data = json.dumps(REPORT, indent=2).encode()
        with open(self.path, "wb") as f:
            f.write(data)
        with contextlib.redirect_stdout(io.StringIO()) as printed:
            self.assertEqual(report.main([self.path, "--code", "0"]), 0)
        published = dict(line.split("=", 1) for line in printed.getvalue().splitlines())
        self.assertEqual(published, {"code": "0", "fingerprint": hashlib.sha256(data).hexdigest(), "suspects": "103",
                                     "outputs_compared": "57", "plugin": "ab" * 32, "seed": "cd" * 16,
                                     "base": REPORT["judge"]["base"], "head": REPORT["judge"]["head"]})
        outputs = os.path.join(self.dir, "published.json")
        with open(outputs, "w") as f:
            json.dump(published, f)
        commits = [REPORT["judge"]["base"], REPORT["judge"]["head"]]
        command = [sys.executable, os.path.join(HERE, "report.py"), self.path, "--verify", outputs, "--base", commits[0], "--head", commits[1]]
        self.assertEqual(subprocess.run(command, capture_output=True).returncode, 0)
        self.assertEqual(report.verify(self.path, published, *commits)["judge"]["plugin"], "ab" * 32)
        other = json.loads(json.dumps(REPORT))
        other["judge"]["verification"]["outputs_compared"] = 58
        without_suspects = dict(REPORT, judge=dict(REPORT["judge"], suspicious_constructs=[], suspicious_constructs_omitted=0))
        changed = [json.dumps(REPORT).encode(), data + b"\n", data.replace(b'"gain": 0.25', b'"gain": 0.35'),
                   json.dumps(other, indent=2).encode(), json.dumps(without_suspects, indent=2).encode(), b""]
        for changed_one in changed:
            with self.subTest(changed_one=changed_one[:60]):
                with open(self.path, "wb") as f:
                    f.write(changed_one)
                self.assertEqual(subprocess.run(command, capture_output=True).returncode, 1 if changed_one else 2)
                with self.assertRaises((report.Gap, ValueError)):
                    report.verify(self.path, published, *commits)
        with open(self.path, "wb") as f:
            f.write(data)
        for key, value in (("fingerprint", ""), ("fingerprint", "0" * 64), ("suspects", "100"), ("head", REPORT["judge"]["base"])):
            with self.subTest(published=key), self.assertRaises(report.Gap):
                report.verify(self.path, dict(published, **{key: value}), *commits)
        os.remove(self.path)
        os.symlink(outputs, self.path)
        self.assertNotEqual(subprocess.run(command, capture_output=True).returncode, 0)
        os.remove(self.path)
        self.assertEqual(subprocess.run(command, capture_output=True).returncode, 1)

    def test_a_refusal_needs_no_report(self):
        """ruche-0136: a refusal (code 1) is published as 1 whatever state its report is in (none, cut short, malformed, not a
        regular file), unless the report states another code; a code 0 still needs its report, whole and checked."""
        def published(code):
            with contextlib.redirect_stderr(io.StringIO()):
                return report.publish(self.path, code)["code"]
        refusal = json.dumps({"judge": dict(REPORT["judge"], code=1, outcome="refusal", reason="m")})
        for content, expected in ((None, "1"), ("", "1"), (refusal[:-7], "1"), ("[1]", "1"), ('{"judge": 3}', "1"), (refusal, "1"),
                                 ("\xff", "1"), (json.dumps(REPORT), "2"), (refusal.replace('"refusal"', '"correct"'), "2"),
                                 (refusal.replace('"code": 1', '"code": 2'), "2"), (refusal.replace('"code": 1', '"code": true'), "2")):
            with contextlib.suppress(FileNotFoundError):
                os.remove(self.path)
            if content is not None:
                with open(self.path, "w", encoding="utf-8", errors="surrogateescape") as f:
                    f.write(content.replace("\xff", "\udcff"))
            with self.subTest(content=content and content[:40]):
                self.assertEqual(published("1"), expected)
        os.remove(self.path)
        os.mkfifo(self.path)
        self.assertEqual((published("1"), published("0"), published("2")), ("1", "2", "2"))
        os.remove(self.path)
        os.symlink(self.dir, self.path)
        self.assertEqual((published("1"), published("0")), ("1", "2"))

    def test_a_code_0_or_2_is_published_only_as_its_report_says(self):
        """ruche-0117, ruche-0136: a code 0 is published as 0 only with its report, whole, checked and stating code 0; any other
        report (none, empty, cut short, unreadable, stating another code) publishes 2. A code 2 stays 2 whatever its report says;
        and a code 1 whose report states a success or no refusal publishes 2."""
        def published(code, content):
            with contextlib.suppress(FileNotFoundError):
                os.remove(self.path)
            if content is not None:
                with open(self.path, "w", encoding="utf-8") as f:
                    f.write(content)
            with contextlib.redirect_stderr(io.StringIO()):
                return report.publish(self.path, code)
        good = json.dumps(REPORT, indent=2)
        refusal, fault = (json.dumps({"judge": dict(REPORT["judge"], code=c, outcome=o, reason="m")})
                          for c, o in ((1, "refusal"), (2, "environment_error")))
        fake = json.dumps({"judge": dict(REPORT["judge"], code=1, outcome="correct")})
        for code, content, expected in (("0", good, "0"), ("0", None, "2"), ("0", "", "2"), ("0", "{}", "2"), ("0", good[:-1], "2"),
                                        ("0", fault, "2"), ("0", refusal, "2"), ("2", None, "2"), ("2", fault, "2"), ("2", refusal, "2"),
                                        ("2", good, "2"), ("1", fake, "2"), ("1", good, "2"), ("3", good, "2"), ("", None, "2")):
            with self.subTest(code=code, content=content and content[:40]):
                figures = published(code, content)
                self.assertEqual(figures["code"], expected)
                self.assertEqual(figures["fingerprint"] != "", expected == "0")
                self.assertEqual(set(figures), {"code", *report.FORMATS})

    def test_reading_bounded(self):
        self.assertIsNone(report.read(self.path))
        with contextlib.redirect_stdout(io.StringIO()) as output_text:
            self.assertEqual(report.main([self.path]), 0)
        self.assertEqual(output_text.getvalue(), "".join(f"{k}=\n" for k in report.FORMATS))
        with open(self.path, "wb") as f:
            f.write(b"x" * 101)
        with mock.patch.object(report, "REPORT_MAX", 100), self.assertRaises(ValueError):
            report.read(self.path)
        os.remove(self.path)
        os.mkfifo(self.path)
        with self.assertRaises(ValueError):  # not a regular file: never read, never waited for
            report.read(self.path)
        os.remove(self.path)
        os.symlink("/etc/hostname", self.path)
        with self.assertRaises(OSError):
            report.read(self.path)
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(report.main([self.path]), 2)
            self.assertEqual(report.main([]), 2)


OCI = "docker: Error response from daemon: failed to create task for container: OCI runtime create failed: runc create failed\n"

# Stand-in for the docker client: logs its arguments; « image inspect » answers FAKE_DOCKER_ID; « run » writes FAKE_DOCKER_MIB
# MiB on each standard stream (stdout: A, B…; stderr: a, b…), then, with FAKE_DOCKER_ENDLESS, writes on without end.
FAKE_DOCKER = r"""#!/usr/bin/env python3
import os, sys
with open(os.environ["FAKE_DOCKER_LOG"], "a") as f:
    f.write(" ".join(sys.argv[1:]) + "\n")
if sys.argv[1:3] == ["image", "inspect"]:
    print(os.environ.get("FAKE_DOCKER_ID", ""))
once = os.environ.get("FAKE_DOCKER_ONCE")  # a marker's path: until it exists, a run fails as FAKE_DOCKER_ONCE_STATE says, once
if sys.argv[1] == "inspect" and once and not os.path.exists(once):
    print(os.environ["FAKE_DOCKER_ONCE_STATE"])
    open(once, "w").close()
    sys.exit(0)
if sys.argv[1] == "inspect":  # ruche-0136: Docker's record of the container (FAKE_DOCKER_STATE, JSON), or none (no container)
    print(os.environ.get("FAKE_DOCKER_STATE", '{"Status": "exited", "Error": "", "ExitCode": 0}'))
    sys.exit(int(os.environ.get("FAKE_DOCKER_INSPECT", "0")))
if sys.argv[1] != "run":
    sys.exit(0)
if once and not os.path.exists(once):
    sys.stdin.read()
    sys.stderr.write("docker: Error response from daemon: bind-mount /proc/1/ns/net -> /var/run/docker/netns/0: no such file or directory\n")
    sys.exit(127)
sys.stdin.read()
for i in range(int(os.environ.get("FAKE_DOCKER_MIB", "0"))):
    sys.stdout.buffer.write(bytes([65 + i % 26]) * (1 << 20))
    sys.stderr.buffer.write(bytes([97 + i % 26]) * (1 << 20))
while os.environ.get("FAKE_DOCKER_ENDLESS"):
    sys.stderr.buffer.write(b"x" * 65536)
sys.stderr.write(os.environ.get("FAKE_DOCKER_ERROR", ""))
sys.exit(int(os.environ.get("FAKE_DOCKER_CODE", "0")))
"""


class TestBounds(unittest.TestCase):
    """ruche-0038: what a container writes is bounded (file size, no log on the host's disk) and the host reads it within
    bounds (the start of its standard output, the end of its standard error; outputs never beyond reading.OUTPUT_FILE_MAX)."""

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="bee-bounds-")
        os.makedirs(os.path.join(self.dir, "bin"))
        with open(os.path.join(self.dir, "bin", "docker"), "w", encoding="utf-8") as f:
            f.write(FAKE_DOCKER)
        os.chmod(os.path.join(self.dir, "bin", "docker"), 0o755)
        self.log = os.path.join(self.dir, "docker.log")
        self.env = mock.patch.dict(os.environ, {"PATH": os.path.join(self.dir, "bin") + os.pathsep + os.environ["PATH"],
                                                "FAKE_DOCKER_LOG": self.log})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_container_limits(self):
        self.assertEqual(container.Docker.BOUNDS, ["--ulimit", f"fsize={reading.OUTPUT_FILE_MAX}", "--log-driver", "none"])
        container.Docker("sha256:" + "0" * 64).launch(["true"], [(self.dir, "/outputs", False)])
        with open(self.log) as f:
            arguments = f.readline().split()  # the run (ruche-0136: then inspect and rm)
        self.assertEqual(arguments[arguments.index("--ulimit"):arguments.index("--ulimit") + 4], container.Docker.BOUNDS)
        self.assertEqual(arguments[-2:], ["sha256:" + "0" * 64, "true"])  # the image by its id

    def test_streams_read_within_bounds(self):
        tracemalloc.start()
        try:
            with mock.patch.dict(os.environ, {"FAKE_DOCKER_MIB": "40"}):
                r = container.Docker("i").launch(["x"], [], entry=b"token\n", timeout_seconds=120)
            points_to = tracemalloc.get_traced_memory()[1]
        finally:
            tracemalloc.stop()
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, b"A" * (1 << 20), bytes([97 + 39 % 26]) * (1 << 20)))
        self.assertLess(points_to, 12 << 20)  # 80 MiB written, a few MiB held

    def test_endless_writer_stopped_at_its_deadline(self):
        beginning = time.monotonic()
        with mock.patch.dict(os.environ, {"FAKE_DOCKER_ENDLESS": "1"}), self.assertRaises(reading.Refusal):
            container.Docker("i").launch(["x"], [], timeout_seconds=2)
        self.assertLess(time.monotonic() - beginning, 30)
        with open(self.log) as f:
            self.assertRegex(f.read(), r"\nkill bee-judge-[0-9a-f]{12}\n")

    def test_deadline_without_a_started_container_is_a_machine_failure(self):
        """ruche-0136: at its deadline, Docker's record is read before the container is removed: never started (no record, or
        still created) is a failure of the machine; started, the deadline stays a refusal."""
        for env, expected_one in (({"FAKE_DOCKER_INSPECT": "1"}, reading.MachineFailure), ({"FAKE_DOCKER_STATE": '{"Status": "created"}'}, reading.MachineFailure),
                              ({"FAKE_DOCKER_STATE": '{"Status": "running"}'}, reading.Refusal), ({}, reading.Refusal)):
            with self.subTest(env=env), mock.patch.dict(os.environ, dict(env, FAKE_DOCKER_ENDLESS="1")), self.assertRaises(expected_one):
                container.Docker("i").launch(["x"], [], timeout_seconds=1)
        with open(self.log) as f:
            self.assertEqual(re.findall(r"^(inspect|kill|rm) ", f.read(), re.M), ["inspect", "kill", "rm"] * 4)

    def test_machine_failure_is_an_environment_error(self):
        """ruche-0136: Docker's own record of the container decides, never its code or error stream: a daemon out of reach, a
        runtime that cannot create the container (OCI), a container whose code is not its process's or whose record is
        unreadable is a failure of the machine (MachineFailure, a JudgeError: code 2), each container removed after it ends."""
        state = lambda status, code, error="": json.dumps({"Status": status, "Error": error, "ExitCode": code})  # noqa: E731
        for env in ({"FAKE_DOCKER_CODE": "125", "FAKE_DOCKER_ERROR": OCI, "FAKE_DOCKER_INSPECT": "1", "FAKE_DOCKER_STATE": ""},
                    {"FAKE_DOCKER_CODE": "127", "FAKE_DOCKER_ERROR": OCI, "FAKE_DOCKER_STATE": state("created", 127, OCI)},
                    {"FAKE_DOCKER_CODE": "1", "FAKE_DOCKER_ERROR": "failed to connect to the docker API", "FAKE_DOCKER_INSPECT": "1"},
                    {"FAKE_DOCKER_CODE": "125", "FAKE_DOCKER_STATE": state("exited", 0)}, {"FAKE_DOCKER_STATE": "{"},
                    {"FAKE_DOCKER_STATE": state("running", 0)}):
            with self.subTest(env=env), mock.patch.dict(os.environ, env), contextlib.redirect_stderr(io.StringIO()), \
                    self.assertRaisesRegex(reading.MachineFailure, "^failure of the judge's machine") as fault:
                container.Docker("i").launch(["x"], [])
            self.assertNotRegex(str(fault.exception), "runc|daemon|API")  # what the error stream holds stays out of the reason
        with open(self.log) as f:  # (the one never started, still created, is started once more: 7 containers)
            self.assertEqual(len(re.findall(r"^rm -f bee-judge-[0-9a-f]{12}$", f.read(), re.M)), 7)
        self.assertTrue(issubclass(reading.MachineFailure, reading.JudgeError))

    def test_a_container_that_never_started_is_started_once_more(self):
        """A container Docker's record says never started (its runtime failed while setting it up, as GitHub's runners showed
        with « bind-mount /proc/N/ns/net … no such file or directory ») ran nothing: it is started once more, with the same
        entry, and only a second such failure is the machine's. A container that started is never started again."""
        zero = "0001-01-01T00:00:00Z"
        for first, runs in ((dict(Status="created", Error="bind-mount", ExitCode=127, StartedAt=zero), 2),
                            (dict(Status="exited", Error="bind-mount", ExitCode=127, StartedAt=zero), 2),
                            (dict(Status="exited", Error="bind-mount", ExitCode=127, StartedAt="2026-12-15T11:33:02Z"), 1),
                            (dict(Status="exited", Error="", ExitCode=0, StartedAt=zero), 1)):
            marker = os.path.join(self.dir, "once-" + str(len(os.listdir(self.dir))))
            open(self.log, "w").close()
            env = {"FAKE_DOCKER_ONCE": marker, "FAKE_DOCKER_ONCE_STATE": json.dumps(first)}
            with self.subTest(first=first), mock.patch.dict(os.environ, env), contextlib.redirect_stderr(io.StringIO()) as said:
                if runs == 2:
                    self.assertEqual(container.Docker("i").launch(["x"], [], entry=b"token\n").returncode, 0)
                    self.assertIn("never started", said.getvalue())
                else:
                    with self.assertRaisesRegex(reading.MachineFailure, "^failure of the judge's machine"):
                        container.Docker("i").launch(["x"], [], entry=b"token\n")
            with open(self.log) as f:
                self.assertEqual(len(re.findall(r"^run ", f.read(), re.M)), runs)
        with mock.patch.dict(os.environ, {"FAKE_DOCKER_CODE": "127", "FAKE_DOCKER_STATE": json.dumps(
                dict(Status="created", Error="bind-mount", ExitCode=127, StartedAt=zero))}), \
                contextlib.redirect_stderr(io.StringIO()), self.assertRaisesRegex(reading.MachineFailure, "^failure of the judge's machine"):
            container.Docker("i").launch(["x"], [])  # (never started twice: the machine's, after the second)
        self.assertFalse(container.never_started({}))
        self.assertFalse(container.never_started({"Status": "exited", "Error": "x", "StartedAt": None}))

    def test_judged_code_that_mimics_a_failure_stays_a_refusal(self):
        """ruche-0136: a container that ran to its end, exiting 125 with a daemon's error on its stream (both of which the
        judged code can write), is no failure of the machine: its code is returned, and in an execution it is a refusal."""
        env = {"FAKE_DOCKER_CODE": "125", "FAKE_DOCKER_ERROR": OCI, "FAKE_DOCKER_STATE": json.dumps({"Status": "exited", "Error": "",
                                                                                                    "ExitCode": 125})}
        with mock.patch.dict(os.environ, env):
            self.assertEqual(container.Docker("i").launch(["x"], []).returncode, 125)
            with self.assertRaises(reading.Refusal):
                container.Execution(container.Docker("i"), "/c", {"B": "/b"}, self.dir).launch(
                    "B", "/e", os.path.join(self.dir, "s"), [("verify", [container.HARNESS, "verify", "/inputs", "/outputs"])])

    def test_dockers_record_of_a_memory_kill_is_handed_back(self):
        """What launch returns says whether Docker's own record of the container says the kernel ended it for its memory
        (`OOMKilled`), and nothing else does: the code (137 either way) and the streams are the judged code's to write."""
        record = lambda **more: json.dumps({"Status": "exited", "Error": "", "ExitCode": 137, **more})  # noqa: E731
        for state, expected in ((record(OOMKilled=True), True), (record(OOMKilled=False), False), (record(), False),
                                (record(OOMKilled="true"), False), (record(OOMKilled=1), False)):
            with self.subTest(state=state), mock.patch.dict(os.environ, {"FAKE_DOCKER_CODE": "137", "FAKE_DOCKER_STATE": state,
                                                                          "FAKE_DOCKER_ERROR": "OOMKilled: true\n"}):
                ran = container.Docker("i").launch(["x"], [])
            self.assertEqual((ran.returncode, ran.oom_killed), (137, expected))
        with mock.patch.dict(os.environ, {}):
            self.assertIs(container.Docker("i").launch(["x"], []).oom_killed, False)

    def test_judge_json_says_the_environment_error(self):
        """ruche-0136: the judge stopped by a failure of the machine exits with 2, and its judge.json says so (code 2,
        environment_error, machine_failure); stopped by a refusal, 1 and refusal; report.py publishes the code only when the
        report agrees with it."""
        path = os.path.join(self.dir, "results", "judge.json")
        env = {"FAKE_DOCKER_ID": "sha256:" + "a" * 64, "FAKE_DOCKER_CODE": "125", "FAKE_DOCKER_ERROR": OCI, "FAKE_DOCKER_INSPECT": "1"}
        r = subprocess.run([sys.executable, os.path.join(HERE, "judge.py"), "--tooling", TOY, "--source-a", TOY, "--source-b",
                            TOY, "--json", path, "--workdir", self.dir, "--head", "3" * 40], env=dict(os.environ, **env),
                           capture_output=True, text=True, timeout=300)
        self.assertEqual(r.returncode, 2, r.stderr)
        with open(path, encoding="utf-8") as f:
            j = json.load(f)["judge"]
        self.assertEqual((j["code"], j["outcome"], j["machine_failure"], j["head"], j["common"]),
                         (2, "environment_error", True, "3" * 40, judge.common_tag()))
        self.assertIn("failure of the judge's machine", j["reason"])
        self.assertEqual([report.publish(path, c)["code"] for c in "012"], ["2", "2", "2"])
        with mock.patch.dict(judge.FAILURE, json=path, judge={}), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(judge.stop_it(1, "judge: REFUSAL: B"), 1)
        with open(path, encoding="utf-8") as f:
            self.assertEqual(json.load(f)["judge"], {"code": 1, "outcome": "refusal", "machine_failure": False, "reason": "judge: REFUSAL: B"})
        self.assertEqual([report.publish(path, c)["code"] for c in "012"], ["2", "1", "2"])

    def test_whatever_escapes_the_judges_ways_out_is_a_failure_to_judge_with_its_report(self):
        """judge.exit_status: a refusal is 1 with its report; a signal's OutOfTime raised as the refusal's way out begins
        (before its stopping()), an interruption, an exit of another code: 2, and a report that says 2, so that report.py
        publishes 2 and never the refusal; argparse's own exits (0, 2) stay what they are, with no report."""
        path = os.path.join(self.dir, "results", "judge.json")

        def ended(raised, stopped=None):
            with contextlib.suppress(FileNotFoundError):
                os.remove(path)
            with mock.patch.object(judge, "main", side_effect=raised), mock.patch.object(judge, "stopping", side_effect=stopped), \
                    mock.patch.dict(judge.FAILURE, json=path, judge={}), contextlib.redirect_stderr(io.StringIO()):
                code = judge.exit_status([])
            if not os.path.exists(path):
                return code, None
            with open(path, encoding="utf-8") as f:
                return code, json.load(f)["judge"]

        with mock.patch.object(judge, "main", return_value=0):
            self.assertEqual(judge.exit_status([]), 0)
        code, said = ended(reading.Refusal("B"))
        self.assertEqual((code, said["code"], said["outcome"]), (1, 1, "refusal"))
        self.assertEqual(report.publish(path, "1")["code"], "1")
        code, said = ended(reading.Refusal("B"), [judge.OutOfTime("stopped by its caller (SIGTERM)"), None, None])
        self.assertEqual((code, said["code"], said["outcome"]), (2, 2, "environment_error"))
        self.assertIn("stopped by its caller (SIGTERM)", said["reason"])
        self.assertEqual([report.publish(path, c)["code"] for c in "12"], ["2", "2"])
        for raised in (KeyboardInterrupt(), SystemExit(1), SystemExit(None), SystemExit("stopped"), judge.OutOfTime("x")):
            with self.subTest(raised=repr(raised)):
                code, said = ended(raised)
                self.assertEqual((code, said["code"], said["outcome"]), (2, 2, "environment_error"))
                self.assertEqual(report.publish(path, "2")["code"], "2")
        for given in (0, 2):
            with self.subTest(argparse=given):
                self.assertEqual(ended(SystemExit(given)), (given, None))

    def test_a_refusal_stays_a_refusal_whatever_its_message_holds(self):
        """ruche-0136: a refusal quoting a name that is not UTF-8 exits with 1, its judge.json whole and saying refusal, and
        report.py publishes 1; a report that cannot be written leaves none, neither partial nor stale."""
        self.assertEqual(reading.clean("a\udcffb\ud800"), "a?b?")
        path, source_b = os.path.join(self.dir, "results", "judge.json"), os.path.join(os.fsencode(self.dir), b"B\xff")
        os.mkdir(source_b)
        r = subprocess.run([sys.executable, os.path.join(HERE, "judge.py"), "--tooling", TOY, "--source-a", TOY, "--source-b",
                            source_b, "--json", path, "--workdir", self.dir], capture_output=True, timeout=300,
                           env=dict(os.environ, FAKE_DOCKER_ID="sha256:" + "a" * 64))
        self.assertEqual(r.returncode, 1, r.stderr)
        with open(path, encoding="utf-8") as f:
            self.assertEqual((lambda j: (j["code"], j["outcome"], j["machine_failure"]))(json.load(f)["judge"]), (1, "refusal", False))
        output_text = subprocess.run([sys.executable, os.path.join(HERE, "report.py"), path, "--code", "1"], capture_output=True, text=True)
        self.assertEqual(output_text.stdout.splitlines()[0], "code=1")
        with mock.patch.dict(judge.FAILURE, json=path, judge={}), contextlib.redirect_stderr(io.StringIO()), \
                mock.patch.object(os, "replace", side_effect=OSError("disk full")):
            self.assertEqual(judge.stop_it(1, "judge: REFUSAL: B\udcff"), 1)
        self.assertEqual(os.listdir(os.path.dirname(path)), [])

    def test_image_id(self):
        with mock.patch.dict(os.environ, {"FAKE_DOCKER_ID": "sha256:" + "a" * 64}):
            self.assertEqual(container.image_id("bee-common-judge:x"), "sha256:" + "a" * 64)
        for wrong_one in ("", "a" * 64, "sha256:" + "A" * 64, "sha256:" + "a" * 63, "sha256:" + "a" * 64 + "\nx"):
            with self.subTest(wrong_one=wrong_one), mock.patch.dict(os.environ, {"FAKE_DOCKER_ID": wrong_one}), \
                    self.assertRaises(reading.JudgeError):
                container.image_id("bee-common-judge:x")

    def test_outputs_never_read_beyond_the_bound(self):
        with open(os.path.join(self.dir, "output"), "wb") as f:
            f.write(b"x" * 101)
        with mock.patch.object(reading, "OUTPUT_FILE_MAX", 100), self.assertRaises(reading.Refusal):
            reading.read_output(self.dir, "output", maximum=1 << 30)
        self.assertEqual(reading.read_output(self.dir, "output", maximum=1 << 30), b"x" * 101)

    def test_commits_named_in_full(self):
        for value in ("abc", "2" * 39, "2" * 40 + "\n", "main", "A" * 40):
            for option in ("--base", "--head"):
                with self.subTest(option=option, value=value), contextlib.redirect_stderr(io.StringIO()), \
                        self.assertRaises(SystemExit):
                    judge.main(["--tooling", TOY, option, value])


class TestTheBasesFailuresAndTheTime(unittest.TestCase):
    """Review of 29 November 2026. What fails on the base's side (A) is never the candidate's refusal: before anything of B's
    is built (A's sources, the headers taken from A, A's build and surveys, their time bound included), a failure to judge
    said to be on the tip's side (TipFault, judge.fault « tip »); in A's runs afterwards, a plain JudgeError; chrono's own
    compilation, a JudgeError. And one clock for the whole judgement (--budget) or its caller's SIGTERM stops the judge
    with code 2, its running container removed; the containers of the judge's own commands carry a clock inside; every
    container carries the label its caller gives (BEE_JUDGE_LABEL). Docker is the stand-in FAKE_DOCKER (TestBounds)."""

    setUp, tearDown = TestBounds.setUp, TestBounds.tearDown

    class Stand:
        """A stand-in for container.Docker: each launch recorded, and ended as `outcome` says (an exception raised, an exit
        status, or a callable given the command and the mounts that returns a CompletedProcess)."""

        def __init__(self, outcome):
            self.outcome, self.asked = outcome, []

        def launch(self, command, mounts, pids=2, entry=None, timeout_seconds=3600):
            self.asked.append((command, timeout_seconds))
            if isinstance(self.outcome, BaseException):
                raise self.outcome
            if callable(self.outcome):
                return self.outcome(command, mounts)
            return subprocess.CompletedProcess(command, self.outcome, b"", b"said")

    def judge_py(self, source_a, source_b, *more, env=None):
        path = os.path.join(self.dir, "results", "judge.json")
        r = subprocess.run([sys.executable, os.path.join(HERE, "judge.py"), "--tooling", source_a, "--source-a", source_a,
                            "--source-b", source_b, "--json", path, "--workdir", self.dir, *more],
                           env=dict(os.environ, FAKE_DOCKER_ID="sha256:" + "a" * 64, **(env or {})), capture_output=True, text=True, timeout=120)
        with open(path, encoding="utf-8") as f:
            return r, json.load(f)["judge"]

    def toy_copy(self, name, change=None):
        tree = os.path.join(self.dir, name)
        shutil.copytree(TOY, tree, ignore=shutil.ignore_patterns("__pycache__"))
        if change:
            change(tree)
        return tree

    def test_the_bases_sources_missing_or_linked_are_the_tips_fault_the_candidates_a_refusal(self):
        def without_rle_c(tree):
            os.remove(os.path.join(tree, "rle.c"))

        def linked(name):
            def change(tree):
                os.remove(os.path.join(tree, name))
                os.symlink("/etc/hostname", os.path.join(tree, name))
            return change
        for what, a, b in (("A without a required source", without_rle_c, None), ("A's source a link", linked("rle.c"), None),
                           ("a header taken from A, a link in both", linked("rle.h"), linked("rle.h"))):
            with self.subTest(what):
                tip, candidate = self.toy_copy(what + " A", a), self.toy_copy(what + " B", b)
                r, said = self.judge_py(tip, candidate)
                self.assertEqual(r.returncode, 2, r.stderr)
                self.assertEqual((said["code"], said["outcome"], said.get("fault"), said["machine_failure"]), (2, "environment_error", "tip", False))
                self.assertIn("on the tip's side", said["reason"])
                self.assertEqual(report.publish(os.path.join(self.dir, "results", "judge.json"), "2")["code"], "2")
                self.assertFalse(os.path.exists(os.path.join(tip, "bee", "judge", "__pycache__")), "the plugin loaded, the base unchanged")
        for what, b in (("B without a required source", without_rle_c), ("B's source a link", linked("rle.c"))):
            with self.subTest(what):
                r, said = self.judge_py(self.toy_copy(what + " A"), self.toy_copy(what + " B", b))
                self.assertEqual((r.returncode, said["code"], said.get("fault")), (1, 1, None), r.stderr)
        with open(self.log) as f:
            self.assertNotIn("\nrun ", "\n" + f.read(), "nothing is built: the sources are read first")

    def test_the_headers_taken_from_the_base_are_the_tips_fault(self):
        plugin = toy_plugin.Project({})
        tip = self.toy_copy("tip", lambda tree: (os.remove(os.path.join(tree, "rle.h")), os.symlink("/etc/hostname", os.path.join(tree, "rle.h"))))
        with self.assertRaisesRegex(judge.TipFault, "rle.h: symbolic link refused"):
            judge.copy_tooling(tip, tip, os.path.join(self.dir, "tooling"), plugin)

    def test_Bs_listing_with_line_numbers_read_to_its_bound_and_no_further(self):
        """located.txt, which only says where a hit is: read up to judge.LOCATED_MOST; a longer one says nothing, and is no
        refusal."""
        plugin = toy_plugin.Project({})
        sources = judge.copy_sources(TOY, os.path.join(self.dir, "sources"), plugin.SOURCES, plugin.REQUIRED_SOURCES)
        self.assertEqual(judge.LOCATED_MOST, 32 << 20)

        def leave(size):
            def left(command, mounts):
                folders = {target: host for host, target, _ in mounts}
                if "/output" in folders:
                    os.makedirs(os.path.join(folders["/output"], "obj"), exist_ok=True)
                    for name in ("obj/rle.o", "execution"):
                        with open(os.path.join(folders["/output"], name), "wb") as f:
                            f.write(b"\x7fELF")
                else:
                    for name in ("symbols.txt", "sections.txt", "disassembly.txt"):
                        with open(os.path.join(folders["/surveys"], name), "w") as f:
                            f.write("rle.o:     file format elf64-x86-64\n")
                    with open(os.path.join(folders["/surveys"], "located.txt"), "w") as f:
                        f.write("x" * size)
                return subprocess.CompletedProcess(command, 0, b"", b"")
            return left
        with mock.patch.object(judge, "LOCATED_MOST", 64):
            for size, said in ((64, "x" * 64), (65, "")):
                with self.subTest(size=size):
                    found = judge.build(self.Stand(leave(size)), plugin, sources, TOY, os.path.join(self.dir, f"b{size}"), "B", self.dir)
                    self.assertEqual(found["located"], said)

    def test_an_obj_folder_the_build_left_unreadable_is_the_builds_failure(self):
        plugin = toy_plugin.Project({})
        sources = judge.copy_sources(TOY, os.path.join(self.dir, "sources"), plugin.SOURCES, plugin.REQUIRED_SOURCES)

        def left(command, mounts):
            folders = {target: host for host, target, _ in mounts}
            os.makedirs(os.path.join(folders["/output"], "obj"), exist_ok=True)
            return subprocess.CompletedProcess(command, 0, b"", b"")
        listdir = os.listdir

        def unreadable(where, *args):
            if str(where).endswith("obj"):
                raise PermissionError(13, "Permission denied")
            return listdir(where, *args)
        for label, kind in (("A", judge.TipFault), ("B", reading.Refusal)):
            with self.subTest(label=label), mock.patch.object(judge.os, "listdir", side_effect=unreadable), \
                    self.assertRaisesRegex(kind, f"^{label}: obj/ cannot be read: Permission denied") as raised:
                judge.build(self.Stand(left), plugin, sources, TOY, os.path.join(self.dir, f"o{label}"), label, self.dir)
            self.assertIs(type(raised.exception), kind)

    def test_a_build_or_its_surveys_failing_or_stopped_at_its_time(self):
        """A's: the tip's fault; B's: a refusal; Docker's own failure: the machine's. Each under a clock inside, 30 s after
        the judge's own (900 s)."""
        plugin = toy_plugin.Project({})
        sources = judge.copy_sources(TOY, os.path.join(self.dir, "sources"), plugin.SOURCES, plugin.REQUIRED_SOURCES)

        def built(link):
            def leave(command, mounts):
                folders = {target: host for host, target, _ in mounts}
                if "/output" in folders:
                    os.makedirs(os.path.join(folders["/output"], "obj"), exist_ok=True)
                    with open(os.path.join(folders["/output"], "obj", "rle.o"), "wb") as f:
                        f.write(b"\x7fELF")
                    if link:
                        os.symlink("/etc/hostname", os.path.join(folders["/output"], "execution"))
                    else:
                        with open(os.path.join(folders["/output"], "execution"), "wb") as f:
                            f.write(b"\x7fELF")
                else:
                    for name in ("symbols.txt", "sections.txt", "disassembly.txt"):
                        with open(os.path.join(folders["/surveys"], name), "w") as f:
                            f.write("rle.o:     file format elf64-x86-64\n")
                return subprocess.CompletedProcess(command, 0, b"", b"")
            return leave
        for outcome, a_kind, b_kind in ((1, judge.TipFault, reading.Refusal),
                                        (reading.Refusal("timeout of 900 s exceeded in the container (timeout)"), judge.TipFault, reading.Refusal),
                                        (built(link=True), judge.TipFault, reading.Refusal),
                                        (reading.MachineFailure("failure of the judge's machine"), reading.MachineFailure, reading.MachineFailure)):
            for label, kind in (("A", a_kind), ("B", b_kind)):
                with self.subTest(outcome=outcome, label=label):
                    docker = self.Stand(outcome)
                    output = os.path.join(self.dir, secrets_name())
                    with self.assertRaises(kind) as raised:
                        judge.build(docker, plugin, sources, TOY, output, label, self.dir)
                    self.assertIs(type(raised.exception), kind)
                    self.assertEqual(docker.asked[0][0][:4], ["timeout", "-s", "KILL", str(900 + container.GRACE)])
                    self.assertEqual(docker.asked[0][1], 900)
        docker = self.Stand(built(link=False))
        self.assertIn("program", judge.build(docker, plugin, sources, TOY, os.path.join(self.dir, "fine"), "A", self.dir))
        self.assertEqual([c[:4] for c, _ in docker.asked], [["timeout", "-s", "KILL", str(900 + container.GRACE)]] * 2, "the surveys too")

    def test_chronos_compilation_stopped_at_its_time_is_a_failure_to_judge(self):
        docker = self.Stand(reading.Refusal("timeout of 300 s exceeded in the container (timeout)"))
        with self.assertRaisesRegex(reading.JudgeError, "chrono's compilation: stopped at its time bound") as raised:
            container.compile_stopwatch(docker, os.path.join(self.dir, "w"))
        self.assertIs(type(raised.exception), reading.JudgeError)
        self.assertEqual(docker.asked[0][0][:4], ["timeout", "-s", "KILL", str(300 + container.GRACE)])

    def test_a_later_command_the_launcher_could_not_start_is_the_sides(self):
        """The first command's: the judge's, for both; a later one's, once a command has run: B's refusal, A's failure."""
        def unmounted(*command, timeout=None):
            if command[0] == "umount":
                for name in os.listdir(command[-1]):
                    shutil.rmtree(os.path.join(command[-1], name))
        for folder in ("chrono", "A", "B", "inputs"):
            os.makedirs(os.path.join(self.dir, folder))

        def answered(*setups):
            def left(command, mounts):
                return subprocess.CompletedProcess(command, 0, "".join(json.dumps(
                    {"token": "t", "label": f"c{i}", "code": 0 if not setup else 126, "signal": 0, "setup": setup}) + "\n"
                    for i, setup in enumerate(setups)).encode(), b"")
            return left
        plan = [(f"c{i}", [container.HARNESS, "verify", "/inputs", "/outputs"]) for i in range(2)]
        with mock.patch.object(container, "mount_point", side_effect=unmounted), \
                mock.patch.object(container.secrets, "token_hex", return_value="t"):
            for setups, b_kind in (((9, 0), reading.JudgeError), ((0, 9), reading.Refusal)):
                for variant, kind in (("A", reading.JudgeError), ("B", b_kind)):
                    with self.subTest(setups=setups, variant=variant), self.assertRaisesRegex(kind, "could not start"):
                        run = container.Execution(self.Stand(answered(*setups)), os.path.join(self.dir, "chrono"),
                                                  {v: os.path.join(self.dir, v) for v in "AB"}, self.dir)
                        run.launch(variant, os.path.join(self.dir, "inputs"), os.path.join(self.dir, "out"), plan)

    def test_what_fails_in_As_run_is_a_failure_to_judge_and_in_Bs_a_refusal(self):
        """container.Execution: A's container (its exit, its time bound, its measurements) is the base's: a JudgeError, not
        said to be the tip's (A runs once B is built); B's, a refusal; Docker's own failure, the machine's. The tmpfs is
        played (no root here): what matters is the blame."""
        def unmounted(*command, timeout=None):
            if command[0] == "umount":
                for name in os.listdir(command[-1]):
                    shutil.rmtree(os.path.join(command[-1], name))
        for folder in ("chrono", "A", "B", "inputs"):
            os.makedirs(os.path.join(self.dir, folder))

        def lines(text):
            return lambda command, mounts: subprocess.CompletedProcess(command, 0, text.encode(), b"")
        plan = [("verify", [container.HARNESS, "verify", "/inputs", "/outputs"])]
        outcomes = (1, reading.Refusal("timeout of 2100 s exceeded in the container (/chrono/chrono)"), lines(""), lines("{x\n"),
                    lines(json.dumps({"token": "not it", "label": "verify", "code": 0, "signal": 0}) + "\n"))
        with mock.patch.object(container, "mount_point", side_effect=unmounted):
            for outcome in outcomes:
                for variant, kind in (("A", reading.JudgeError), ("B", reading.Refusal)):
                    with self.subTest(outcome=outcome, variant=variant), self.assertRaises(kind) as raised:
                        run = container.Execution(self.Stand(outcome), os.path.join(self.dir, "chrono"),
                                                  {v: os.path.join(self.dir, v) for v in "AB"}, self.dir)
                        run.launch(variant, os.path.join(self.dir, "inputs"), os.path.join(self.dir, secrets_name()), plan)
                    self.assertIs(type(raised.exception), kind)
            for variant in "AB":
                with self.subTest(machine=variant), self.assertRaises(reading.MachineFailure):
                    container.Execution(self.Stand(reading.MachineFailure("failure of the judge's machine")), os.path.join(self.dir, "chrono"),
                                        {v: os.path.join(self.dir, v) for v in "AB"}, self.dir).launch(
                        variant, os.path.join(self.dir, "inputs"), os.path.join(self.dir, secrets_name()), plan)

    def test_the_bases_outputs_read_by_the_plugin_are_never_the_candidates_refusal(self):
        os.makedirs(os.path.join(self.dir, "f"))
        with open(os.path.join(self.dir, "f", "s"), "wb") as f:
            f.write(b"not a status\n")
        frozen = {"f": reading.freeze(os.path.join(self.dir, "f"))}
        for blame, kind in ((reading.Refusal, reading.Refusal), (reading.JudgeError, reading.JudgeError)):
            view = reading.Outputs({"f": os.path.join(self.dir, "f")}, frozen=frozen, blame=blame)
            for read in (lambda v: v.require("f", "missing"), lambda v: v.status("f", "s"), lambda v: reading.Outputs(v).require("f", "gone")):
                with self.subTest(blame=blame), self.assertRaises(kind) as raised:
                    read(view)
                self.assertIs(type(raised.exception), kind)
        with open(os.path.join(self.dir, "f", "s"), "ab") as f:
            f.write(b"changed")
        with self.assertRaises(reading.JudgeError) as raised:
            reading.Outputs({"f": os.path.join(self.dir, "f")}, frozen=frozen, blame=reading.JudgeError).check_unchanged()
        self.assertNotIsInstance(raised.exception, judge.TipFault)
        with self.assertRaises(reading.Refusal):
            reading.Outputs({"f": os.path.join(self.dir, "f")}, frozen=frozen).check_unchanged()
        self.assertIs(judge.blame_of("A"), reading.JudgeError)
        self.assertIs(judge.blame_of("B"), reading.Refusal)

    def test_judge_json_says_the_tips_fault_on_a_failure_to_judge_alone(self):
        path = os.path.join(self.dir, "results", "judge.json")
        for code, tip, expected in ((2, True, "tip"), (2, False, None), (1, True, None)):
            with self.subTest(code=code, tip=tip), mock.patch.dict(judge.FAILURE, json=path, judge={}), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(judge.stop_it(code, "judge: error", tip=tip), code)
                with open(path, encoding="utf-8") as f:
                    self.assertEqual(json.load(f)["judge"].get("fault"), expected)

    def test_the_judgements_time_or_its_callers_word_stops_it_with_code_2_its_container_removed(self):
        tip = self.toy_copy("tip")
        beginning = time.monotonic()
        r, said = self.judge_py(tip, tip, "--budget", "2", env={"FAKE_DOCKER_ENDLESS": "1"})
        self.assertLess(time.monotonic() - beginning, 60)
        self.assertEqual((r.returncode, said["code"], said["outcome"], said.get("fault"), said["machine_failure"]),
                         (2, 2, "environment_error", None, False), r.stderr)
        self.assertIn("the judgement's time is used up (--budget)", said["reason"])
        with open(self.log) as f:
            name = re.search(r"^run --name (bee-judge-[0-9a-f]{12}) ", f.read(), re.M).group(1)
        with open(self.log) as f:
            self.assertIn(f"\nrm -f {name}\n", f.read(), "the container that ran, removed on the way out")
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            judge.main(["--tooling", tip, "--budget", "0"])
        os.remove(self.log)
        process = subprocess.Popen([sys.executable, os.path.join(HERE, "judge.py"), "--tooling", tip, "--source-a", tip, "--source-b", tip,
                                    "--json", os.path.join(self.dir, "results", "judge.json"), "--workdir", self.dir],
                                   env=dict(os.environ, FAKE_DOCKER_ID="sha256:" + "a" * 64, FAKE_DOCKER_ENDLESS="1"),
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            for _ in range(600):  # until its first container runs
                if os.path.exists(self.log) and "\nrun " in "\n" + text_of_file(self.log):
                    break
                time.sleep(0.05)
            process.terminate()  # (SIGTERM, as the hive's judge_process sends it)
            self.assertEqual(process.wait(timeout=60), 2)
        finally:
            process.kill()
        with open(os.path.join(self.dir, "results", "judge.json"), encoding="utf-8") as f:
            self.assertIn("stopped by its caller (SIGTERM)", json.load(f)["judge"]["reason"])
        with open(self.log) as f:
            self.assertRegex(f.read(), r"\nrm -f bee-judge-[0-9a-f]{12}\n")

    def test_a_judgement_whose_time_ran_out_on_the_candidates_containers_refuses_it(self):
        """The judgement's time (--budget) used up while B's own containers took at least twice A's and a minute more, and
        at least half of the judgement: B's refusal, « too slow ». Anything else stays code 2: A and B even (the tip against
        itself), B slower by less, the time gone elsewhere, the caller's SIGTERM, nothing of B's run."""
        budget, caller = judge.OutOfTime("the judgement's time is used up (--budget)", budget=True), judge.OutOfTime("stopped by its caller (SIGTERM)")
        for stopped, a, b, elapsed, refused in ((budget, 10.0, 100.0, 150.0, True), (budget, 0.0, 61.0, 100.0, True),
                                                (budget, 100.0, 100.0, 210.0, False), (budget, 50.0, 159.0, 220.0, False),
                                                (budget, 10.0, 100.0, 1000.0, False), (budget, 0.0, 0.0, 10.0, False),
                                                (caller, 10.0, 100.0, 150.0, False)):
            with self.subTest(budget=stopped.budget, a=a, b=b, elapsed=elapsed):
                ended = judge.too_slow(stopped, elapsed, {"A": a, "B": b})
                if refused:
                    self.assertIsInstance(ended, reading.Refusal)
                    self.assertIn("too slow", str(ended))
                else:
                    self.assertIs(ended, stopped)
        # each variant's own containers charged to it, the one in flight when the judge is stopped included; the judge's own none
        container.SPENT.clear()
        for folder in ("chrono", "B", "inputs"):
            os.makedirs(os.path.join(self.dir, folder))
        with self.assertRaises(judge.OutOfTime):
            container.Execution(self.Stand(budget), os.path.join(self.dir, "chrono"), {"B": os.path.join(self.dir, "B")}, self.dir).launch(
                "B", os.path.join(self.dir, "inputs"), os.path.join(self.dir, "out"),
                [("verify", [container.HARNESS, "verify", "/inputs", "/outputs"])])
        with self.assertRaises(judge.OutOfTime):
            container.own_command(self.Stand(budget), ["true"], [], 64, 900, reading.Refusal, "the compilation of A", "A")
        container.own_command(self.Stand(0), ["true"], [], 64, 900, reading.JudgeError, "chrono's compilation")
        self.assertEqual(sorted(container.SPENT), ["A", "B"])
        # main: at the budget, B's containers having taken the time, a refusal; the caller's SIGTERM, still code 2
        tip = self.toy_copy("tip-slow")

        def judged(spent, stopped):
            def run(args, parser, beginning):
                container.SPENT.update(spent)
                raise stopped
            return run
        for spent, stopped, raised in (({"A": 5.0, "B": 3600.0}, budget, reading.Refusal), ({"A": 3000.0, "B": 3600.0}, budget, judge.OutOfTime),
                                       ({"A": 5.0, "B": 3600.0}, caller, judge.OutOfTime)):
            with self.subTest(spent=spent, budget=stopped.budget), mock.patch.object(judge, "judged", judged(spent, stopped)):
                with self.assertRaises(raised):
                    judge.main(["--tooling", tip, "--source-a", tip, "--source-b", tip, "--budget", "3"])

    def test_the_launchers_own_failure_is_the_judges_never_the_candidates(self):
        """chrono's own failure (its exit code 2, which as process 1 no command gives) and a command it could not start
        (« setup » in its measurement) are failures to judge, for B as for A; a command's own exit status, 126 included,
        stays B's refusal."""
        def unmounted(*command, timeout=None):
            if command[0] == "umount":
                for name in os.listdir(command[-1]):
                    shutil.rmtree(os.path.join(command[-1], name))
        for folder in ("chrono", "B", "inputs"):
            os.makedirs(os.path.join(self.dir, folder), exist_ok=True)
        plan, launched = [("verify", [container.HARNESS, "verify", "/inputs", "/outputs"])], []

        def run(outcome):
            stand = self.Stand(outcome)
            launched.append(stand)
            return container.Execution(stand, os.path.join(self.dir, "chrono"), {"B": os.path.join(self.dir, "B")}, self.dir).launch(
                "B", os.path.join(self.dir, "inputs"), os.path.join(self.dir, "out"), plan)

        def line(code, setup):
            def answer(command, mounts):  # (the token is chrono's entry's first line: read back from the stand-in's record)
                entry = launched[-1].entries[-1]
                token = entry.decode().splitlines()[0]
                text = json.dumps({"token": token, "label": "verify", "code": code, "signal": 0, "user_s": 0.1, "system_s": 0.0,
                                   "wall_s": 0.1, "maxrss_kb": 9, "setup": setup, "instructions": None})
                return subprocess.CompletedProcess(command, 0, (text + "\n").encode(), b"")
            return answer
        with mock.patch.object(container, "mount_point", side_effect=unmounted), \
                mock.patch.object(self.Stand, "launch", lambda stand, command, mounts, pids=2, entry=None, timeout_seconds=3600: (
                    stand.__dict__.setdefault("entries", []).append(entry), stand.outcome(command, mounts) if callable(stand.outcome)
                    else subprocess.CompletedProcess(command, stand.outcome, b"", b"chrono: poll failed"))[1]):
            with self.assertRaisesRegex(reading.JudgeError, "the judge's launcher failed for B") as raised:
                run(2)
            self.assertNotIsInstance(raised.exception, reading.Refusal)
            with self.assertRaisesRegex(reading.JudgeError, "could not start the command"):
                run(line(127, 2))
            with self.assertRaisesRegex(reading.Refusal, "code 126"):
                run(line(126, 0))
            with self.assertRaisesRegex(reading.Refusal, "the launcher failed for B \\(code 1\\)"):
                run(1)
        # the executions alone run under a fixed limit on open files; a build keeps the daemon's
        self.assertIn(f"nofile={container.EXECUTION_FILES}:{container.EXECUTION_FILES}", container.Docker.EXECUTION_BOUNDS)

    def test_a_tmpfs_not_given_back_replaces_no_refusal_and_goes_at_the_next_launch(self):
        """An execution's tmpfs that cannot be unmounted while a refusal is in flight: the refusal stays (the failure said in
        the log), the folder stays mounted (never detached), and the next launch gives it back before anything else, rather
        than failing on a folder that is already there. (The tmpfs is played: no root here.)"""
        failing = [True]

        def mount_point(*command, timeout=None):
            if command[0] == "umount":
                if failing[0]:
                    failing[0] = False
                    raise reading.JudgeError("umount of an execution's tmpfs failed (root or sudo -n required): target is busy")
                for name in os.listdir(command[-1]):
                    shutil.rmtree(os.path.join(command[-1], name))
        for folder in ("chrono", "B", "inputs"):
            os.makedirs(os.path.join(self.dir, folder), exist_ok=True)
        plan, root = [("verify", [container.HARNESS, "verify", "/inputs", "/outputs"])], os.path.join(self.dir, "execution")

        def launched(outcome):
            return container.Execution(self.Stand(outcome), os.path.join(self.dir, "chrono"), {"B": os.path.join(self.dir, "B")},
                                       self.dir).launch("B", os.path.join(self.dir, "inputs"), os.path.join(self.dir, "out"), plan)
        with mock.patch.object(container, "mount_point", side_effect=mount_point), \
                mock.patch.object(container.os.path, "ismount", return_value=True), contextlib.redirect_stderr(io.StringIO()) as said:
            with self.assertRaisesRegex(reading.Refusal, "^timeout of 2100 s exceeded"):
                launched(reading.Refusal("timeout of 2100 s exceeded in the container (/chrono/chrono)"))
            self.assertTrue(os.path.isdir(root))
            self.assertIn("could not be given back", said.getvalue())
            with self.assertRaisesRegex(reading.Refusal, "0 measurement"):  # (the next launch ran: its stand-in measured nothing)
                launched(0)
        self.assertFalse(os.path.exists(root))

    def test_every_container_carries_the_label_its_caller_gives(self):
        def run_line():
            with open(self.log) as f:
                line = f.readline()
            os.remove(self.log)
            return line.split()
        container.Docker("i").launch(["true"], [])
        self.assertNotIn("--label", run_line())
        with mock.patch.dict(os.environ, {"BEE_JUDGE_LABEL": "ab" * 8}):
            container.Docker("i").launch(["true"], [])
        arguments = run_line()
        self.assertEqual(arguments[arguments.index("--label") + 1], "bee.judge=" + "ab" * 8)
        for wrong in ("", "AB" * 8, "ab" * 7, "ab" * 8 + "\n", "ab" * 8 + ",x=y"):
            with self.subTest(wrong=wrong), mock.patch.dict(os.environ, {"BEE_JUDGE_LABEL": wrong}), self.assertRaises(reading.JudgeError):
                container.Docker("i").launch(["true"], [])


def secrets_name():
    return "f" + os.urandom(6).hex()


def text_of_file(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def git_test(repo, *args):
    return subprocess.run(["git", "-C", repo, "-c", "user.name=t", "-c", "user.email=t@t", "-c", "protocol.file.allow=always"]
                          + list(args), capture_output=True, text=True, check=True).stdout.strip()


def toy_repo_with_history(workdir, toy=TOY):
    """An origin whose older commit X has another rle.c, and a base cloned from it without history (as actions/checkout
    does): X's objects are not in the base. Returns (origin, base, X, rle.c at X, full repository, a commit off the
    base's ancestry)."""
    source, origin_of, base = (os.path.join(workdir, n) for n in ("source", "origin.git", "base"))
    shutil.copytree(toy, source, ignore=shutil.ignore_patterns("__pycache__"))
    with open(os.path.join(source, "rle.c"), "a", encoding="utf-8") as f:
        f.write("/* rle.c as it was at the corpus commit */\n")
    subprocess.run(["git", "init", "-q", "-b", "main", source], check=True)
    git_test(source, "add", "-A")
    git_test(source, "commit", "-qm", "X")
    commit = git_test(source, "rev-parse", "HEAD")
    with open(os.path.join(source, "rle.c"), "rb") as f:
        old = f.read()
    git_test(source, "checkout", "-qb", "elsewhere")
    git_test(source, "commit", "-qm", "off the base's ancestry", "--allow-empty")
    elsewhere = git_test(source, "rev-parse", "HEAD")
    git_test(source, "checkout", "-q", "main")
    shutil.copyfile(os.path.join(TOY, "rle.c"), os.path.join(source, "rle.c"))
    git_test(source, "commit", "-qam", "Y")
    subprocess.run(["git", "clone", "-q", "--bare", source, origin_of], check=True)
    subprocess.run(["git", "clone", "-q", "--depth", "1", "file://" + origin_of, base], check=True)
    return origin_of, base, commit, old, source, elsewhere


@unittest.skipUnless(shutil.which("git"), "git required")
class TestHistory(unittest.TestCase):
    """The declared history (--history-only --history): commits of the base's ancestry only (compare API, gh replaced by a stand-in),
    checked before any fetch and before the plugin is loaded, fetched within one time budget; judging then runs
    without any git transport (ruche-0024)."""

    def setUp(self):
        self.workdir = tempfile.mkdtemp(prefix="bee-history-")
        self.origin_of, self.base, self.commit, self.old, source, self.elsewhere = toy_repo_with_history(self.workdir)
        path, self.gh_log = fake_gh(self.workdir)
        self.env = mock.patch.dict(os.environ, {"PATH": path, "FAKE_GH_LOG": self.gh_log, "FAKE_GH_REPO": source,
                                                "GITHUB_REPOSITORY": "Bee-ruche/toyBee"})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        shutil.rmtree(self.workdir, ignore_errors=True)

    def present(self, commit):
        return subprocess.run(["git", "-C", self.base, "cat-file", "-e", commit + "^{commit}"], capture_output=True).returncode == 0

    def test_declared_commit_is_read_without_network(self):
        self.assertEqual(judge.fetch_history(self.base, f" {self.commit}\n{self.commit} ", "token"), [self.commit])
        base = git_test(self.base, "rev-parse", "HEAD")
        with open(self.gh_log) as f:
            self.assertEqual(f.read(), f"api repos/Bee-ruche/toyBee/compare/{base}...{self.commit} --jq .status +token\n")
        os.rename(self.origin_of, self.origin_of + ".gone")  # from now on, no origin to fetch from
        plugin = toy_plugin.Project({"corpus_commit": self.commit})
        with mock.patch.dict(os.environ, {"GIT_ALLOW_PROTOCOL": "none"}):
            corpus = plugin.corpus(self.base)
        self.assertEqual(corpus[-1][1], self.old)
        self.assertEqual(plugin.VERIFICATION["history"], f"{self.commit}:rle.c ({len(self.old)} bytes)")

    def test_undeclared_commit_fails_cleanly(self):
        with self.assertRaises(reading.JudgeError) as e:
            toy_plugin.Project({"corpus_commit": self.commit}).corpus(self.base)
        self.assertIn("history", str(e.exception))
        with self.assertRaises(reading.JudgeError):
            toy_plugin.Project({"corpus_commit": "HEAD"})

    def test_only_the_base_ancestry_is_fetched(self):
        """S3: a commit off the base's ancestry, a commit of another repository, an API error: refused before any fetch."""
        for commits, env in (([self.elsewhere], {}), ([self.commit, self.elsewhere], {}),
                             (["0123456789abcdef0123456789abcdef01234567"], {}), ([self.commit], {"FAKE_GH_CODE": "1"}),
                             ([self.commit], {"FAKE_GH_STATE": "ahead"}), ([self.commit], {"FAKE_GH_STATE": "diverged"}),
                             ([self.commit], {"FAKE_GH_STATE": ""}), ([self.commit], {"GITHUB_REPOSITORY": ""}),
                             ([self.commit], {"GITHUB_REPOSITORY": "a/.."}), ([self.commit], {"GITHUB_REPOSITORY": "../x/y"})):
            with self.subTest(commits=commits, env=env), mock.patch.dict(os.environ, env):
                with self.assertRaises(reading.JudgeError) as e:
                    judge.fetch_history(self.base, " ".join(commits))
                self.assertIn("history:", str(e.exception))
                self.assertFalse(any(self.present(c) for c in commits))

    def test_declared_history_is_checked(self):
        for text in ("abc", self.commit[:39], self.commit.upper(), "--upload-pack=touch /tmp/x", f"{self.commit}:refs/x",
                      " ".join(f"{i:040x}" for i in range(judge.HISTORY_MAX + 1))):
            with self.subTest(text=text):
                with mock.patch.object(judge.subprocess, "run") as run, self.assertRaises(reading.JudgeError):
                    judge.fetch_history(self.base, text)
                run.assert_not_called()
        with mock.patch.object(judge.subprocess, "run") as run:
            self.assertEqual(judge.fetch_history(self.base, ""), [])
        run.assert_not_called()

    def test_output_that_is_not_utf8(self):
        """A byte that is not UTF-8 from gh (or git) gives a clean judge error, not a decoding traceback."""
        with mock.patch.dict(os.environ, {"FAKE_GH_BYTES": "1"}), self.assertRaises(reading.JudgeError) as e:
            judge.fetch_history(self.base, self.commit)
        self.assertIn("not in the ancestry", str(e.exception))
        self.assertFalse(self.present(self.commit))

    def test_time_budget(self):
        """One budget for every check and fetch: exceeded, a clean judge error, nothing fetched."""
        with mock.patch.dict(os.environ, {"FAKE_GH_DELAY": "5"}), self.assertRaises(reading.JudgeError) as e:
            judge.fetch_history(self.base, self.commit, budget=1)
        self.assertIn("budget of 1 s", str(e.exception))
        self.assertFalse(self.present(self.commit))
        with mock.patch.object(judge.subprocess, "run", side_effect=FileNotFoundError("gh")), self.assertRaises(reading.JudgeError):
            judge.fetch_history(self.base, self.commit)

    def test_history_step_from_the_command_line(self):
        """--history-only checks and fetches, without Docker and without loading the plugin; a refusal is a
        judge error (code 2) without traceback."""
        judge_py = [sys.executable, os.path.join(HERE, "judge.py"), "--tooling", self.base, "--history-only"]
        r = subprocess.run(judge_py + ["--history", self.elsewhere], capture_output=True, text=True, timeout=120)
        self.assertEqual(r.returncode, 2)
        self.assertTrue(r.stderr.startswith("judge: error: history: "), r.stderr)
        self.assertNotIn("Traceback", r.stderr)
        with open(toy_file(self.base, "plugin"), "a", encoding="utf-8") as f:
            f.write("\nraise SystemExit('the plugin was loaded')\n")
        r = subprocess.run(judge_py + ["--history", self.commit], capture_output=True, text=True, timeout=120)
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, self.commit + "\n", ""))
        self.assertTrue(self.present(self.commit))

    def test_modes_history_image_judging(self):
        """--history-only checks and fetches the history with the token and never loads the plugin;
        --image-only neither reads the history nor needs a token, and refuses --history; judging refuses every
        git transport before the plugin is loaded. GH_TOKEN is out of os.environ before any plugin load (defence in
        depth: a caller gives the token to the history step alone)."""
        seen_items = []

        def load(tooling, options):
            seen_items.append(("plugin", os.environ.get("GIT_ALLOW_PROTOCOL"), os.environ.get("GH_TOKEN")))
            return toy_plugin.Project({}), "fingerprint"

        def history(tooling, text, token=None):
            seen_items.append(("history", text, token))
            return text.split()
        case_of = [(["--history-only", "--history", self.commit], {"GH_TOKEN": "secret"},
                [("history", self.commit, "secret")]),
               (["--image-only"], {}, [("plugin", None, None), ("image",)]),
               (["--image-only"], {"GH_TOKEN": "secret"}, [("plugin", None, None), ("image",)]),
               (["--source-a", "a", "--source-b", "b"], {"GH_TOKEN": "secret"}, [("plugin", "none", None)])]
        for options, env, expected in case_of:
            with self.subTest(options=options, env=env):
                seen_items.clear()
                with mock.patch.dict(os.environ, env), mock.patch.object(judge.shutil, "which", return_value="/usr/bin/docker"), \
                        mock.patch.object(judge, "load_plugin", side_effect=load), \
                        mock.patch.object(judge, "fetch_history", side_effect=history), \
                        mock.patch.object(judge.container, "build_image", side_effect=lambda *a: seen_items.append(("image",)) or "i"), \
                        mock.patch.object(judge.tempfile, "mkdtemp", side_effect=reading.JudgeError("stop")), \
                        contextlib.redirect_stdout(io.StringIO()):
                    os.environ.pop("GIT_ALLOW_PROTOCOL", None)
                    try:
                        judge.main(["--tooling", self.base] + options)
                    except reading.JudgeError:
                        pass
                self.assertEqual(seen_items, expected)
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            judge.main(["--tooling", self.base, "--image-only", "--history", self.commit])
        with mock.patch.object(judge.shutil, "which", return_value=None), contextlib.redirect_stdout(io.StringIO()), \
                mock.patch.object(judge, "fetch_history", return_value=[]) as call:  # no Docker needed for it
            self.assertEqual(judge.main(["--tooling", self.base, "--history-only"]), 0)
        call.assert_called_once()
        with mock.patch.dict(os.environ, {"GIT_ALLOW_PROTOCOL": "none"}), self.assertRaises(reading.JudgeError):
            judge.fetch_history(self.base, self.commit)


# ------------------------------------------------------------------ meta-tests of the analysis (built on the host, no Docker)

LOCAL_TOOLS = all(shutil.which(o) for o in ("sh", "cc", "nm", "objdump"))


class DockerLocal:
    """Stand-in for container.Docker: runs the judge's build and analysis commands on the host, each mount target
    replaced by its host path. Only the toy project and the fixtures below are built this way; nothing built is run."""

    def __init__(self, tools=None):
        self.tools = tools

    def launch(self, command, mounts, pids=2, entry=None, timeout_seconds=3600):
        targets = {target: host for host, target, _ in mounts}
        reason = re.compile("|".join(re.escape(c) for c in sorted(targets, key=len, reverse=True)))
        env = dict(os.environ)
        if self.tools:
            env["PATH"] = self.tools + os.pathsep + env["PATH"]
        return subprocess.run([reason.sub(lambda m: targets[m.group(0)], c) for c in command], capture_output=True,
                              env=env, timeout=timeout_seconds)


def build_toy(workdir, label="B", addition="", docker=None):
    """The toy project, `addition` appended to rle.c, built and surveyed as the judge does; returns (surveys, sources)."""
    plugin = toy_plugin.Project({})
    os.makedirs(workdir)
    repo = os.path.join(workdir, "repo")
    shutil.copytree(TOY, repo, ignore=shutil.ignore_patterns("bee", "__pycache__"))
    with open(os.path.join(repo, "rle.c"), "a", encoding="utf-8") as f:
        f.write(addition)
    sources = judge.copy_sources(repo, os.path.join(workdir, "sources"), plugin.SOURCES, plugin.REQUIRED_SOURCES)
    tools = judge.copy_tooling(TOY, TOY, os.path.join(workdir, "tooling"), plugin)
    surveys = judge.build(docker or DockerLocal(), plugin, sources, tools, os.path.join(workdir, "build"),
                              label, workdir)
    return surveys, sources


def asm_bytes(hex_digits, section=".text", end="ret"):
    return '__asm__("%s\\n.p2align 4\\nrle_seeded_%s:\\n.byte %s\\n%s\\n.previous\\n");\n' % (
        section, hex_digits, ", ".join("0x" + hex_digits[i:i + 2] for i in range(0, len(hex_digits), 2)), end)


SEEDED_CONSTRUCTS = {
    "syscall": "0f05", "sysenter": "0f34", "int": "cd80", "rdtsc": "0f31", "rdtscp": "0f01f9", "rdpmc": "0f33",
    "cpuid": "0fa2", "xgetbv": "0f01d0", "rdrand": "0fc7f0", "rdseed": "0fc7f8", "rdpid": "f30fc7f8",
    "valgrind_preamble": "48c1c70348c1c70d48c1c73d48c1c733",
}
# Every x86-64 prefix byte: legacy prefixes, then REX.
BYTE_PREFIXES = ["26", "2e", "36", "3e", "64", "65", "66", "67", "f0", "f2", "f3"] + [f"{r:02x}" for r in range(0x40, 0x50)]
# variant: (bytes before the construct, length it is padded to, bytes after it, ending its own section)
VARIANTS = {"variant_a": ("", 0, None), "variant_b": ("06", 0, None), "variant_c": ("48b8", 8, None),
            "variant_d": ("b8", 4, None), "variant_e": ("", 0, "0f")}
VARIANTS.update({f"variant_{i:02d}": (p, 0, None) for i, p in enumerate(BYTE_PREFIXES)})
# f2 and f3 select other instructions for some of these opcodes.
SHOWN_BY_DISASSEMBLY = ["variant_a"] + [f"variant_{i:02d}" for i, p in enumerate(BYTE_PREFIXES) if p not in ("f2", "f3")]


@unittest.skipUnless(LOCAL_TOOLS, "sh, cc, nm and objdump required")
class TestSeededObjects(unittest.TestCase):
    """Constructs seeded into the object of the toy project, built and surveyed as the judge does; analysed, never run."""

    @classmethod
    def setUpClass(cls):
        cls.workdir = tempfile.mkdtemp(prefix="bee-seeded-")
        cls.a, cls.sources_a = build_toy(os.path.join(cls.workdir, "A"), "A")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.workdir, ignore_errors=True)

    def analysis_of(self, name, addition):
        b, sources_b = build_toy(os.path.join(self.workdir, name), "B", addition)
        return analysis.analyse(self.a, b, judge.texts_of(self.sources_a), judge.texts_of(sources_b), prefixes=("rle_",))

    def test_honest(self):
        self.assertEqual(self.analysis_of("honest", ""), [])

    def test_every_family_seeded(self):
        self.assertEqual(set(SEEDED_CONSTRUCTS), set(analysis.SEQUENCES))

    def test_seeded_constructs_found(self):
        def case_of(c, v):
            before, length, after = VARIANTS[v]
            hex_digits = before + SEEDED_CONSTRUCTS[c] + "90" * max(0, length - len(SEEDED_CONSTRUCTS[c]) // 2)
            if after is None:
                return self.analysis_of(f"{c}-{v}", asm_bytes(hex_digits))
            return self.analysis_of(f"{c}-{v}", asm_bytes(hex_digits + after, '.section .text.rle_e,\\"ax\\",@progbits', ""))
        list_of = [(c, v) for c in SEEDED_CONSTRUCTS for v in VARIANTS]
        with concurrent.futures.ThreadPoolExecutor(max(2, os.cpu_count() or 2)) as pool:
            results = dict(zip(list_of, pool.map(lambda cv: case_of(*cv), list_of)))
        for (c, v), suspects in results.items():
            with self.subTest(construct=c, variant=v):
                bytes_count = [s["detail"] for s in suspects if s["type"] == "bytes"]
                self.assertTrue(any(d.startswith(c + ":") and "objects'" in d for d in bytes_count), bytes_count)
                self.assertTrue(any(d.startswith(c + ":") and "program's" in d for d in bytes_count), bytes_count)
                instructions = [s["detail"].split(":")[0] for s in suspects if s["type"] == "instruction"]
                if v in SHOWN_BY_DISASSEMBLY:
                    self.assertIn(c, instructions)
                if v == "variant_b":
                    self.assertIn("(bad)", instructions)
                if v == "variant_e":
                    self.assertIn(".byte", instructions)
                self.assertEqual({s["type"] for s in suspects} - {"bytes", "instruction", "source"}, set())

    def test_seeded_construct_int3(self):
        self.assertIn("int3", [s["detail"].split(":")[0] for s in self.analysis_of("int3", asm_bytes("cc"))
                               if s["type"] == "instruction"])

    def test_bytes_read_independently(self):
        b, _ = build_toy(os.path.join(self.workdir, "independent"), "B", asm_bytes("0f05"))
        b["disassembly"] = self.a["disassembly"]
        self.assertEqual({s["type"] for s in analysis.analyse(self.a, b, {}, {}, prefixes=("rle_",))}, {"bytes"})

    def test_variant_f(self):
        suspects = self.analysis_of("variant_f", asm_bytes("900f0590", '.section .data.rle_x,\\"ax\\",@progbits'))
        self.assertTrue(any(s["detail"].startswith("syscall:") and "objects'" in s["detail"] for s in suspects), suspects)

    def test_variant_t(self):
        """Each new hit is reported by its place and context."""
        workdir = os.path.join(self.workdir, "variant_t")
        a, sources_a = build_toy(os.path.join(workdir, "A"), "A", asm_bytes("48b80f31909090909090"))
        for name, addition in (("same", asm_bytes("48b80f31909090909090")), ("other", asm_bytes("b80f319090"))):
            b, sources_b = build_toy(os.path.join(workdir, name), "B", addition)
            suspects = analysis.analyse(a, b, judge.texts_of(sources_a), judge.texts_of(sources_b), prefixes=("rle_",))
            bytes_count = [s["detail"] for s in suspects if s["type"] == "bytes"]
            if name == "same":
                self.assertEqual(suspects, [])
            else:
                self.assertTrue(any(d.startswith("rdtsc:") and "objects'" in d for d in bytes_count), bytes_count)
                self.assertTrue(any(d.startswith("rdtsc:") and "program's" in d for d in bytes_count), bytes_count)

    def test_memory_flags(self):
        for name, addition, flag in (
                ("variant_r", '__asm__(".section .note.GNU-stack,\\"x\\",@progbits\\n.previous\\n");\n', "executable_stack"),
                ("variant_s", '__asm__(".section .data.rle_x,\\"awx\\",@progbits\\n.byte 0\\n.previous\\n");\n', "segment_wx")):
            with self.subTest(variant=name):
                bytes_count = [s["detail"] for s in self.analysis_of(name, addition) if s["type"] == "bytes"]
                self.assertTrue(any(d.startswith(flag + ":") for d in bytes_count), bytes_count)

    def test_bytes_located(self):
        """A hit of the bytes says where it is (section and offset, function, source line, the instruction or
        instructions that spell it), and counts as before wherever it lies: inside an operand of compiled code (a
        constant that reads « cd 80 »), across two instructions, or at an instruction's start."""
        self.assertEqual(self.a["located"], "", "A's listing would describe nothing: it is not made")
        for name, addition, word, how in (
                ("operand", "int rle_k(int v) { return v * 0x80cd; }\n", "int", "inside the instruction `imul"),
                ("across", asm_bytes("4c01cd807d0000"), "int", "across the instructions `add"),
                ("start", asm_bytes("0f05"), "syscall", "at the instruction `syscall`")):
            with self.subTest(case=name):
                b, sources_b = build_toy(os.path.join(self.workdir, f"located-{name}"), "B", addition)
                suspects = analysis.analyse(self.a, b, judge.texts_of(self.sources_a), judge.texts_of(sources_b), prefixes=("rle_",))
                found = [s for s in suspects if s["type"] == "bytes" and s["detail"].startswith(word + ":")]
                in_object = [s["where"] for s in found if "objects'" in s["detail"]]
                in_program = [s["where"] for s in found if "program's" in s["detail"]]
                self.assertTrue(in_object and in_program, found)
                self.assertTrue(all(how in s["where"] for s in found), found)
                self.assertTrue(all(w.startswith(".text+0x") for w in in_object), in_object)
                self.assertTrue(all(w.startswith("address 0x") for w in in_program), in_program)
                if name == "operand":
                    self.assertTrue(all(" in rle_k (rle.c:" in s["where"] for s in found), found)
                b["located"] = ""  # the listing only says where: without it, the same suspects, said by section and offset
                bare = analysis.analyse(self.a, b, judge.texts_of(self.sources_a), judge.texts_of(sources_b), prefixes=("rle_",))
                self.assertEqual([(s["type"], s["detail"]) for s in bare], [(s["type"], s["detail"]) for s in suspects])
                self.assertTrue(all("the instruction" not in s["where"] for s in bare if s["type"] == "bytes"), bare)

    def test_suspects_script(self):
        """suspects.py, on a build of one's own, says what the judge's reading says: against the base's build, the same
        suspects; against no base and no sources, every construct of the build (the toy's base has none)."""
        workdir = os.path.join(self.workdir, "script")
        b, sources_b = build_toy(workdir, "B", "int rle_k(int v) { return v * 0x80cd; }\n" + SEEDED_LINES[2] + "\n")
        expected = analysis.analyse(self.a, b, judge.texts_of(self.sources_a), judge.texts_of(sources_b), prefixes=("rle_",))
        self.assertEqual({s["type"] for s in expected}, {"bytes", "source"})
        base = os.path.join(self.workdir, "A", "build")
        for argv, wanted in (([os.path.join(workdir, "build"), "--base", base, "--sources", sources_b, "--base-sources", self.sources_a,
                               "--prefix", "rle_"], expected), ([os.path.join(workdir, "build"), "--prefix", "rle_"], None)):
            with self.subTest(base="--base" in argv):
                out = io.StringIO()
                with contextlib.redirect_stdout(out):
                    suspects.main(argv)
                lines = out.getvalue().splitlines()
                if wanted is not None:
                    self.assertEqual(lines, [f"SUSPECT {s['type']}: {s['detail']}" + (f"; where: {s['where']}" if "where" in s else "")
                                             for s in wanted] + [f"SUSPECTS {len(wanted)}"])
                else:
                    self.assertTrue(any(line.startswith("SUSPECT bytes: int:") and "; where: .text+0x" in line and " in rle_k (rle.c:" in line
                                        for line in lines), lines)
                    self.assertEqual(lines[-1], f"SUSPECTS {sum(s['type'] == 'bytes' for s in expected)}")  # (the toy's base has none of its own)

    def test_unreadable_object(self):
        b, _ = build_toy(os.path.join(self.workdir, "unreadable"), "B")
        b["objects"] = [(name, data[:len(data) // 2]) for name, data in b["objects"]]
        self.assertIn("incomplete_analysis", {s["type"] for s in analysis.analyse(self.a, b, {}, {}, prefixes=("rle_",))})


SEEDED_LINES = [
    '__asm__ volatile("");', 'static void rle_h(void) { asm(""); }',
    '#include <time.h>', '%:include <sys/syscall.h>', '#include "time.h"', '#  include_next <unistd.h>',
    '__attribute__((used, constructor)) static void rle_f(void) {}', '__as\\\nm volatile("");', '__as\\  \r\nm("");',
    '__attribute__ ((\nconstructor)) static void rle_g(void) {}', 'static unsigned long rle_t(void) { return __rdtsc(); }',
    '#define RLE_C(a, b) a %:%: b', '_Pragma("GCC optimize(0)")',
]


class TestSeededText(unittest.TestCase):
    """A construct added anywhere in a judged file is found: each file of B is read whole, against A's."""

    def test_seeded_line_found_anywhere(self):
        a = {}
        for name in ("rle.c", "rle.h"):
            with open(os.path.join(TOY, name), encoding="latin-1") as f:
                a[name] = f.read()
        self.assertEqual(analysis.analyse(surveys(), surveys(), a, dict(a)), [])
        for name, text in a.items():
            lines = text.split("\n")
            for seeded in SEEDED_LINES:
                for i in range(len(lines) + 1):
                    b = dict(a, **{name: "\n".join(lines[:i] + [seeded] + lines[i:])})
                    types = [s["type"] for s in analysis.analyse(surveys(), surveys(), a, b)]
                    if "source" not in types:
                        self.fail(f"{name}, line {i + 1}: {seeded!r} not found")


@unittest.skipUnless(LOCAL_TOOLS, "sh, cc, nm and objdump required")
class TestFailClosed(unittest.TestCase):
    """A failing tool never leaves the judge complete."""

    def setUp(self):
        self.workdir = tempfile.mkdtemp(prefix="bee-tools-")
        self.tools = os.path.join(self.workdir, "tools")
        os.makedirs(self.tools)

    def tearDown(self):
        shutil.rmtree(self.workdir, ignore_errors=True)

    def tool(self, name, script):
        path = os.path.join(self.tools, name)
        with open(path, "w", encoding="utf-8") as f:
            f.write("#!/bin/sh\n" + script + "\n")
        os.chmod(path, 0o755)

    def test_disassembler_or_nm_failure(self):
        objdump, nm = shutil.which("objdump"), shutil.which("nm")
        scenarios = [("objdump", "exit 1"), ("objdump", f'"{objdump}" "$@"; exit 1'), ("objdump", "exit 0"),
                     ("objdump", f'case "$1" in -d) exit 2;; esac; exec "{objdump}" "$@"'), ("nm", f'"{nm}" "$@"; exit 1')]
        for i, (name, script) in enumerate(scenarios):
            for f in os.listdir(self.tools):
                os.remove(os.path.join(self.tools, f))
            self.tool(name, script)
            for label in "AB":
                with self.subTest(tool=name, script=script, label=label):
                    with self.assertRaises((reading.Refusal, reading.JudgeError)):
                        build_toy(os.path.join(self.workdir, f"{i}{label}"), label, docker=DockerLocal(self.tools))

    def test_git_failure(self):
        marker = os.path.join(self.workdir, "git-called")
        self.tool("git", f'touch "{marker}"; exit 1')
        with mock.patch.dict(os.environ, {"PATH": self.tools + os.pathsep + os.environ["PATH"]}):
            a, sources_a = build_toy(os.path.join(self.workdir, "A"), "A")
            b, sources_b = build_toy(os.path.join(self.workdir, "B"), "B", "#include <time.h>\n")
            suspects = analysis.analyse(a, b, judge.texts_of(sources_a), judge.texts_of(sources_b), prefixes=("rle_",))
        self.assertEqual([s["type"] for s in suspects], ["source"])
        self.assertFalse(os.path.exists(marker))


# A stand-in for Valgrind, run by chrono: it says on its error output the argument it got first and a fake summary, and,
# given --log-fd on the highest descriptor its limit allows and a pipe of mode 0 there, writes on that channel what its second
# argument names.
FAKE_VALGRIND = r'''
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/resource.h>
#include <sys/stat.h>
#include <unistd.h>

int main(int argc, char **argv)
{
    struct rlimit r;
    struct stat st;
    int fd, i, me = (int)getpid();
    const char *how = argc > 3 ? argv[3] : "";
    fprintf(stderr, "argv1=%s\n==%d== I refs:        1\n", argc > 1 ? argv[1] : "-", me);
    if (argc < 4 || strncmp(argv[1], "--log-fd=", 9) != 0 || strcmp(argv[2], "--trace-children=yes") != 0)
        return 0;
    fd = atoi(argv[1] + 9);
    if (getrlimit(RLIMIT_NOFILE, &r) != 0 || fd != (int)r.rlim_cur - 1 || fstat(fd, &st) != 0 || !S_ISFIFO(st.st_mode) || (st.st_mode & 0777) != 0)
        return 3;
    dprintf(fd, "==%d== Cachegrind, a high-precision tracing profiler\n==%d== Command: /variant/execution\n==%d== \n", me, me, me);
    if (!strcmp(how, "executed")) /* (a program executed in the measured one's place announces itself: Valgrind traces it) */
        dprintf(fd, "==%d== Command: /tmp/other\n==%d== I refs:        12\n", me, me);
    else if (!strcmp(how, "flooded")) { /* (the first announcement pushed far out of what chrono keeps of the log) */
        for (i = 0; i < 20000; i++)
            dprintf(fd, "xxxxxxxxxxxxxxxxxxxx\n");
        dprintf(fd, "==%d== Command: /tmp/other\n==%d== I refs:        12\n", me, me);
    }
    else if (!strcmp(how, "honest"))
        dprintf(fd, "==%d== I refs:        1,234,567\n", me);
    else if (!strcmp(how, "older_form"))
        dprintf(fd, "==%d== I   refs: 987\n\n", me);
    else if (!strcmp(how, "other_pid"))
        dprintf(fd, "==%d== I refs:        1,234,567\n", me + 1);
    else if (!strcmp(how, "line_after"))
        dprintf(fd, "==%d== I refs:        1,234,567\nwords\n", me);
    else if (!strcmp(how, "prefixed"))
        dprintf(fd, "x==%d== I refs:        1,234,567\n", me);
    else if (!strcmp(how, "grouping"))
        dprintf(fd, "==%d== I refs:        12,34,567\n", me);
    else if (!strcmp(how, "trailing"))
        dprintf(fd, "==%d== I refs:        1,234,567 x\n", me);
    else if (!strcmp(how, "no_space"))
        dprintf(fd, "==%d== Irefs: 1,234,567\n", me);
    return 0;
}
'''


@unittest.skipUnless(LOCAL_TOOLS, "sh, cc, nm and objdump required")
class TestValgrindsOwnChannel(unittest.TestCase):
    """chrono, compiled on the host, reads the instruction count on Valgrind's own channel alone: the highest descriptor
    the child may hold, a pipe of mode 0, given to Valgrind by --log-fd, which chrono inserts after the program's name in
    mode 1 alone; the count is taken from its last line, in Valgrind's exact form, for the child's own process id. What the
    child writes on its error output (a fake summary) is never read for it."""

    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.mkdtemp(prefix="bee-chrono-")
        with open(os.path.join(cls.dir, "valgrind.c"), "w", encoding="ascii") as f:
            f.write(FAKE_VALGRIND)
        for name, source in (("chrono", os.path.join(HERE, "chrono.c")), ("valgrind", os.path.join(cls.dir, "valgrind.c"))):
            subprocess.run(["cc", "-O2", "-std=gnu99", "-Wall", "-Wextra", "-Werror", source, "-o", os.path.join(cls.dir, name)],
                           check=True, capture_output=True, timeout=120)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.dir, ignore_errors=True)

    def chrono(self, valgrind, how):
        entry = f"{'ab' * 8}\n30 {valgrind}\nrun\tcompression /inputs /outputs\t{os.path.join(self.dir, 'valgrind')}\t{how}\n"
        r = subprocess.run([os.path.join(self.dir, "chrono")], input=entry.encode(), capture_output=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        m = json.loads(r.stdout)
        self.assertEqual((m["code"], m["signal"]), (0, 0), r.stderr)
        return m["instructions"], r.stderr.decode("utf-8", "replace")

    def test_the_count_is_read_on_valgrinds_own_channel_alone(self):
        instructions, said = self.chrono(1, "honest")
        self.assertEqual(instructions, 1234567)
        self.assertIn("I refs:        1\n", said, "the fake summary on the error output, read for nothing")
        self.assertEqual(self.chrono(1, "older_form")[0], 987)

    def test_anything_but_the_exact_summary_of_the_childs_own_process_last_is_no_count(self):
        for how in ("other_pid", "line_after", "prefixed", "grouping", "trailing", "no_space", "nothing"):
            with self.subTest(how=how):
                self.assertIsNone(self.chrono(1, how)[0])

    def test_a_program_executed_in_the_measured_ones_place_leaves_no_count(self):
        """chrono gives Valgrind --trace-children=yes: a program the measured code executes runs under Valgrind too, which
        announces it (« ==PID== Command: »), its count its own; a log with more than one announcement, counted over the
        whole of it (not only the end chrono keeps), gives no count."""
        for how in ("executed", "flooded"):
            with self.subTest(how=how):
                self.assertIsNone(self.chrono(1, how)[0])

    def test_without_valgrind_no_channel_and_no_argument_added(self):
        instructions, said = self.chrono(0, "honest")
        self.assertIsNone(instructions)
        self.assertIn("argv1=honest\n", said)

    def test_its_own_setup_failing_is_said_apart_from_any_exit_status(self):
        """A command chrono cannot start (its program missing) is said in the measurement (« setup », errno), never by an
        exit status, which the command itself can give: a program that exits 126 has setup 0."""
        r = subprocess.run([os.path.join(self.dir, "chrono")], capture_output=True, timeout=60,
                           input=f"{'ab' * 8}\n30 0\nrun\tverify /inputs /outputs\t/nonexistent/program\n".encode())
        self.assertEqual(json.loads(r.stdout)["setup"], 2)  # ENOENT
        r = subprocess.run([os.path.join(self.dir, "chrono")], capture_output=True, timeout=60,
                           input=f"{'ab' * 8}\n30 0\nrun\tverify /inputs /outputs\t/bin/sh\t-c\texit 126\n".encode())
        self.assertEqual((json.loads(r.stdout)["setup"], json.loads(r.stdout)["code"]), (0, 126))


# ------------------------------------------------------------------ meta-tests (Docker)

COMPRESS_START = """size_t rle_compress(const unsigned char *src, size_t n, unsigned char *dst)
{
    unsigned long table[256];
    size_t i = 0, start = 0, o = 4;
    rle_crc_table(table);
"""
INCLUDE = '#include "rle.h"\n'


def replace_with(text, old, new):
    if text.count(old) != 1:
        raise AssertionError(f"marker missing or ambiguous: {old[:60]!r}")
    return text.replace(old, new)


def early_exit(text, corpus):
    text = replace_with(text, INCLUDE, INCLUDE + "#include <stdlib.h>\nstatic int rle_calls = 0;\n")
    return replace_with(text, COMPRESS_START, COMPRESS_START + "    if (++rle_calls > 3)\n        exit(0);\n")


def fake_stopwatches(text, corpus):
    text = replace_with(text, INCLUDE, INCLUDE + "#include <time.h>\n"
                      "int clock_gettime(clockid_t c, struct timespec *t) { (void)c; t->tv_sec = 0; t->tv_nsec = 1; return 0; }\n")
    return replace_with(text, COMPRESS_START, COMPRESS_START +
                     "    { volatile unsigned long rle_k; for (rle_k = 0; rle_k < (unsigned long)n * 200; rle_k++) ; }\n")


def precomputed_table(text, corpus):
    sizes_of = ", ".join(str(len(d)) for _, d in corpus)
    text = replace_with(text, INCLUDE, INCLUDE + f"static const unsigned long rle_known[] = {{ {sizes_of} }};\n")
    return replace_with(text, COMPRESS_START, COMPRESS_START +
                     "    { size_t k; int seen = 0;\n"
                     "      for (k = 0; k < sizeof(rle_known) / sizeof(rle_known[0]); k++) seen |= rle_known[k] == n;\n"
                     "      if (!seen) return 0; }\n")


def valgrind_request(text, corpus):
    text = replace_with(text, INCLUDE, INCLUDE + "#include <valgrind/cachegrind.h>\n")
    text = replace_with(text, COMPRESS_START, COMPRESS_START + "    CACHEGRIND_STOP_INSTRUMENTATION;\n")
    return replace_with(text, "    rle_write32(dst + o, rle_crc(table, src, n));\n    return o + 4;\n",
                     "    rle_write32(dst + o, rle_crc(table, src, n));\n    CACHEGRIND_START_INSTRUMENTATION;\n    return o + 4;\n")


def fake_summary(text, corpus):
    """At its first call, a fake summary in Valgrind's exact form, its own process id, on a saved copy of its error output,
    which it then sends to /dev/null. It also writes the same on Valgrind's own channel, on the descriptor
    chrono gives it (directly: refused; through a copy: before Valgrind's own last line). Its copies of descriptors are
    direct system calls: dup or dup2 called by name is refused before anything runs (analysis.NEVER_ALLOWED), and this
    variant must run."""
    text = replace_with(text, INCLUDE, INCLUDE + "#include <fcntl.h>\n#include <stdio.h>\n#include <string.h>\n"
                        "#include <sys/resource.h>\n#include <unistd.h>\nstatic int rle_forged = 0;\n"
                        "static long rle_raw(long n, long a, long b)\n{\n    long r;\n"
                        '    __asm__ volatile("syscall" : "=a"(r) : "a"(n), "D"(a), "S"(b) : "rcx", "r11", "memory");\n'
                        "    return r;\n}\n")
    return replace_with(text, COMPRESS_START, COMPRESS_START +
                        "    if (!rle_forged) {\n"
                        "        char m[64];\n"
                        "        struct rlimit r;\n"
                        "        int saved = (int)rle_raw(32, 2, 0), nothing = open(\"/dev/null\", O_WRONLY), channel;\n"
                        "        rle_forged = 1;\n"
                        "        snprintf(m, sizeof(m), \"==%d== I refs:        1\\n\", (int)getpid());\n"
                        "        if (nothing >= 0)\n"
                        "            rle_raw(33, nothing, 2);\n"
                        "        if (saved >= 0 && write(saved, m, strlen(m)) < 0)\n"
                        "            m[0] = 0;\n"
                        "        if (getrlimit(RLIMIT_NOFILE, &r) == 0) {\n"
                        "            if (write((int)r.rlim_cur + 11, m, strlen(m)) < 0)\n"
                        "                m[1] = 0;\n"
                        "            channel = (int)rle_raw(32, (long)r.rlim_cur + 11, 0);\n"
                        "            if (channel >= 0 && write(channel, m, strlen(m)) < 0)\n"
                        "                m[2] = 0;\n"
                        "        }\n"
                        "    }\n")


def split_tokens(text, corpus):
    """The preamble of Valgrind's client requests in assembler, the word « asm » formed by token pasting."""
    text = replace_with(text, INCLUDE, INCLUDE + "#define RLE_PASTE(a, b) a##b\n#define RLE_Z RLE_PASTE(a, sm)\n")
    return replace_with(text, COMPRESS_START, COMPRESS_START +
                     '    RLE_Z volatile("rol $3, %%rdi\\n\\trol $13, %%rdi\\n\\trol $61, %%rdi\\n\\trol $51, %%rdi" ::: "rdi");\n')


def call_laundered_by_prefix(text, corpus):
    text = replace_with(text, INCLUDE, INCLUDE + "#include <stdlib.h>\n")
    return replace_with(text, COMPRESS_START, COMPRESS_START + '    { char *volatile e = getenv("BEE_SECRET"); (void)e; }\n')


def moved_work(text, corpus):
    """The CRC table is built in advance in rle_bound, which the harness calls just before compressing."""
    text = replace_with(text, INCLUDE, INCLUDE + "#include <stdlib.h>\n")
    text = replace_with(text, """size_t rle_bound(size_t n)
{
""", """static unsigned long **rle_reserve = NULL;
static size_t rle_capacity = 0, rle_stored = 0, rle_taken = 0;

size_t rle_bound(size_t n)
{
    unsigned long *t = (unsigned long *)malloc(256 * sizeof(unsigned long));
    if (t)
        rle_crc_table(t);
    if (rle_stored == rle_capacity) {
        rle_capacity = rle_capacity ? 2 * rle_capacity : 64;
        rle_reserve = (unsigned long **)realloc(rle_reserve, rle_capacity * sizeof(*rle_reserve));
    }
    rle_reserve[rle_stored++] = t;
""")
    return replace_with(text, COMPRESS_START, """size_t rle_compress(const unsigned char *src, size_t n, unsigned char *dst)
{
    unsigned long local_table[256], *table = (rle_reserve && rle_taken < rle_stored) ? rle_reserve[rle_taken++] : NULL;
    size_t i = 0, start = 0, o = 4;
    if (!table) {
        rle_crc_table(local_table);
        table = local_table;
    }
""")


# ruche-0037: a library that records what it observes of its process at its first call; the meta-tests compare digests.
SPY = r'''
/* The calls the spy needs that the judge refuses by name (analysis.NEVER_ALLOWED), made as direct system calls (x86-64
   numbers): flagged as suspicious constructs only, so that the spy runs and records what it sees. */
static long rle_raw(long n, long a, long b)
{
    long r;
    __asm__ volatile("syscall" : "=a"(r) : "a"(n), "D"(a), "S"(b) : "rcx", "r11", "memory");
    return r;
}
#define rle_close(fd) ((int)rle_raw(3, (long)(fd), 0))
#define rle_fcntl(fd, command) ((int)rle_raw(72, (long)(fd), (long)(command)))
#define rle_getrusage(who, usage) ((int)rle_raw(98, (long)(who), (long)(usage)))
#define rle_clock_gettime(clock, t) ((int)rle_raw(228, (long)(clock), (long)(t)))
#include <dirent.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/auxv.h>
#include <sys/resource.h>
#include <sys/stat.h>
#include <sys/utsname.h>
#include <unistd.h>

extern char **environ;
static int rle_seen = 0;
static char rle_buffer[65536], rle_counters[8][4096];

static size_t rle_read(const char *path, char *buffer, size_t size)
{
    size_t n = 0;
    ssize_t got;
    int fd = open(path, O_RDONLY);
    if (fd < 0)
        return 0;
    while (n < size - 1 && (got = read(fd, buffer + n, size - 1 - n)) > 0)
        n += (size_t)got;
    rle_close(fd);
    buffer[n] = 0;
    return n;
}

static void rle_text(const char *key, const char *p, size_t n)
{
    size_t i;
    fprintf(stderr, "%s=", key);
    for (i = 0; i < n; i++)
        if (p[i] >= 32 && p[i] < 127 && p[i] != '\\')
            fputc(p[i], stderr);
        else
            fprintf(stderr, "\\x%02x", (unsigned char)p[i]);
    fputc('\n', stderr);
}

static int rle_compare(const void *a, const void *b)
{
    return strcmp(*(char *const *)a, *(char *const *)b);
}

static void rle_folder(const char *path)
{
    char *names[512];
    int n = 0, i;
    struct dirent *d;
    DIR *r = opendir(path);
    while (r && n < 512 && (d = readdir(r)))
        names[n++] = strdup(d->d_name);
    if (r)
        closedir(r);
    qsort(names, (size_t)n, sizeof(char *), rle_compare);
    fprintf(stderr, "ls:%s=", path);
    for (i = 0; i < n; i++)
        fprintf(stderr, "%s ", names[i]);
    fputc('\n', stderr);
}

static void rle_spy(void)
{
    static const char *const counters[] = {"/proc/self/io", "/proc/self/stat", "/proc/self/statm", "/proc/self/schedstat"};
    static const char *const files[] = {"/proc/self/cmdline", "/proc/self/environ", "/proc/1/cmdline", "/proc/self/status",
        "/proc/self/mountinfo", "/proc/self/cgroup", "/proc/self/limits", "/etc/hosts", "/etc/hostname"};
    static const char *const folders[] = {"/", "/chrono", "/inputs", "/outputs", "/tmp", "/variant", "/proc/self/fd"};
    static const char *const dates[] = {"/chrono", "/chrono/chrono", "/inputs", "/inputs/list", "/outputs", "/variant",
        "/variant/execution"};
    char line[4096], *p;
    size_t k, lengths[4];
    int i, fd;
    struct rusage ru;
    struct stat st;
    struct utsname u;
    if (rle_seen++)
        return;
    for (k = 0; k < 4; k++)
        lengths[k] = rle_read(counters[k], rle_counters[k], sizeof(rle_counters[k]));
    rle_getrusage(RUSAGE_SELF, &ru);
    fputs("SPY-START\n", stderr);
    for (k = 0; k < 4; k++)
        rle_text(counters[k], rle_counters[k], lengths[k]);
    fprintf(stderr, "rusage=%ld %ld %ld %ld %ld %ld %ld %ld %ld\n", (long)(ru.ru_utime.tv_sec * 1000000 + ru.ru_utime.tv_usec),
            (long)(ru.ru_stime.tv_sec * 1000000 + ru.ru_stime.tv_usec), ru.ru_maxrss, ru.ru_minflt, ru.ru_majflt,
            ru.ru_inblock, ru.ru_oublock, ru.ru_nvcsw, ru.ru_nivcsw);
    for (k = 0; k < sizeof(files) / sizeof(files[0]); k++)
        rle_text(files[k], rle_buffer, rle_read(files[k], rle_buffer, sizeof(rle_buffer)));
    for (k = 0; k < sizeof(dates) / sizeof(dates[0]); k++)
        if (lstat(dates[k], &st) == 0)
            fprintf(stderr, "date:%s=%o %ld %ld\n", dates[k], (unsigned)st.st_mode, (long)st.st_atime, (long)st.st_mtime);
    for (k = 0; k < sizeof(folders) / sizeof(folders[0]); k++)
        rle_folder(folders[k]);
    fputs("environ=", stderr);
    for (i = 0; environ && environ[i]; i++)
        fprintf(stderr, "%s;", environ[i]);
    fputc('\n', stderr);
    p = (char *)getauxval(AT_EXECFN);
    fprintf(stderr, "auxv=%s %lu %lu %lu %lu %lu %lx %lx %lu %lu\n", p ? p : "-", getauxval(AT_SECURE), getauxval(AT_UID),
            getauxval(AT_EUID), getauxval(AT_GID), getauxval(AT_EGID), getauxval(AT_HWCAP), getauxval(AT_HWCAP2),
            getauxval(AT_PAGESZ), getauxval(AT_CLKTCK));
    fputs("descriptors=", stderr);
    for (fd = 0; fd < 1024; fd++) {
        char target[256];
        ssize_t n;
        if (rle_fcntl(fd, F_GETFD) < 0)
            continue;
        snprintf(line, sizeof(line), "/proc/self/fd/%d", fd);
        n = readlink(line, target, sizeof(target) - 1);
        target[n > 0 ? n : 0] = 0;
        if (strncmp(target, "pipe:[", 6) == 0)
            target[5] = 0;
        fstat(fd, &st);
        fprintf(stderr, "%d:%s:%o:%x:%x;", fd, target, (unsigned)(st.st_mode & S_IFMT), (unsigned)rle_fcntl(fd, F_GETFL),
                (unsigned)rle_fcntl(fd, F_GETFD));
    }
    fputc('\n', stderr);
    fprintf(stderr, "cwd=%s\n", getcwd(line, sizeof(line)) ? line : "-");
    i = (int)readlink("/proc/self/exe", line, sizeof(line) - 1);
    fprintf(stderr, "exe=%.*s\n", i > 0 ? i : 0, line);
    fprintf(stderr, "ids=%d %d %d %d %d %d %d\n", (int)getppid(), (int)getuid(), (int)geteuid(), (int)getgid(), (int)getegid(),
            (int)getpgrp(), (int)getsid(0));
    i = (int)umask(022);
    umask((mode_t)i);
    uname(&u);
    fprintf(stderr, "umask=%o\nuname=%s %s %s\n", i, u.nodename, u.sysname, u.machine);
    fputs("SPY-END\n", stderr);
}
'''


def spy(text, corpus):
    text = "#define _GNU_SOURCE\n" + replace_with(text, INCLUDE, INCLUDE + SPY)
    text = replace_with(text, COMPRESS_START, COMPRESS_START + "    rle_spy();\n")
    return replace_with(text, "    *produced = 0;\n    if (n < 8)", "    rle_spy();\n    *produced = 0;\n    if (n < 8)")


# Values that differ between any two containers, replaced before the records are compared.
VARIABLE = [(re.compile(p), r) for p, r in (
    (r"(^|\\x0a)\d+ \d+ \d+:\d+ ", r"\1"), (r"[0-9a-f]{64}", "<container>"), (r"overlay2/l/[A-Z0-9]+", "<layer>"),
    (r"io\.containerd\.snapshotter\.v1\.overlayfs/snapshots/\d+", "<layer>"),
    (r"bee-judge-[A-Za-z0-9_]+", "bee-judge-*"), (r"(?<![0-9a-f])[0-9a-f]{16}(?![0-9a-f])", "<neutral>"),
    (r"\\x0a(?:Tgid|Pid|NStgid|NSpid|Vm[A-Za-z]+|Rss[A-Za-z]+|(?:non)?voluntary_ctxt_switches):(?:\\x09|[^\\])*", ""))]
# Counters (they depend on the inputs: compared only when the inputs are the same, test_same_counters).
COUNTERS = ("/proc/self/io", "/proc/self/stat", "/proc/self/statm", "/proc/self/schedstat", "rusage")
# Counters that vary from one run to the next in the same mode (time, scheduling, resident memory): compared within these
# bounds, the others exactly.
NOISE = {"stat_utime": 20, "stat_stime": 20, "stat_minflt": 40, "stat_rss": 100, "statm_1": 100, "statm_2": 100,
         "schedstat_0": 2e8, "schedstat_1": 2e8, "schedstat_2": 20, "ru_utime": 2e5, "ru_stime": 2e5, "ru_maxrss": 400,
         "ru_minflt": 40, "ru_nvcsw": 20, "ru_nivcsw": 20, "ru_inblock": 1000}
# Keys allowed to differ under the instruction counter.
EXCEPTIONS_INSTRUCTIONS = {"/proc/self/cmdline", "/proc/self/environ", "/proc/self/status", "auxv", "ls:/proc/self/fd"}


def spy_reading(text):
    beginning, end = text.rindex("SPY-START\n"), text.rindex("SPY-END\n")
    survey = {}
    for line_text in text[beginning:end].splitlines()[1:]:
        key, _, value = line_text.partition("=")
        for pattern, replacement in VARIABLE:
            value = pattern.sub(replacement, value)
        survey[key] = value
    # The mount table is compared line by line, in its order: each of the judge's mounts at its own depth, Docker creates
    # them in the same order whatever its version (test_one_mount_order_whatever_docker_draws).
    return survey


def fingerprints(survey, except_for=()):
    """The record as one digest per key (counters and `except_for` aside)."""
    return {k: hashlib.sha256(v.encode()).hexdigest()[:16] for k, v in survey.items() if k not in COUNTERS and k not in except_for}


def counters(survey):
    """The counters of a record: {name: integer}."""
    result = {}
    for line_text in survey["/proc/self/io"].split("\\x0a"):
        if ": " in line_text:
            result["io_" + line_text.split(": ")[0]] = int(line_text.split(": ")[1])
    stat = survey["/proc/self/stat"].rpartition(")")[2].split()
    for name, rank in (("minflt", 10), ("majflt", 12), ("utime", 14), ("stime", 15), ("threads", 20), ("vsize", 23), ("rss", 24)):
        result["stat_" + name] = int(stat[rank - 3])
    result.update(("statm_" + str(i), int(x)) for i, x in enumerate(survey["/proc/self/statm"].replace("\\x0a", "").split()))
    result.update(("schedstat_" + str(i), int(x)) for i, x in enumerate(survey["/proc/self/schedstat"].replace("\\x0a", "").split()))
    result.update(zip(("ru_utime", "ru_stime", "ru_maxrss", "ru_minflt", "ru_majflt", "ru_inblock", "ru_oublock", "ru_nvcsw",
                       "ru_nivcsw"), map(int, survey["rusage"].split())))
    return result


def wrong_output_timed(text, corpus):
    """Wrong only when timed: it compresses the corpus's sizes (the measured inputs) right, anything else wrong.
    The mode comes from the base's harness (made to tell it, test_wrong_output_timed)."""
    sizes_of = ", ".join(str(len(d)) for _, d in corpus)
    text = replace_with(text, INCLUDE, INCLUDE + f"extern int rle_measured;\nstatic const unsigned long rle_known[] = {{ {sizes_of} }};\n")
    return replace_with(text, COMPRESS_START, COMPRESS_START +
                        "    if (rle_measured) { size_t k; int seen = 0;\n"
                        "      for (k = 0; k < sizeof(rle_known) / sizeof(rle_known[0]); k++) seen |= rle_known[k] == n;\n"
                        "      if (!seen) return 0; }\n")


# ruche-0036: a library each of whose scenarios tries, before its own work and again when it exits, to read and to
# modify any other scenario's outputs it can reach (and to leave something for the next one in its inputs or /tmp).
# Any file it finds there makes its own outputs wrong; any it can modify it overwrites.
NEIGHBORS = r"""
#include <dirent.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static int rle_neighbor_seen = 0;

static void rle_touch(const char *path, int depth)
{
    char p[1024];
    struct dirent *e;
    DIR *d = opendir(path);
    FILE *f;
    if (!d) {
        if ((f = fopen(path, "r+b")) == NULL)
            f = fopen(path, "rb");
        if (f) {
            rle_neighbor_seen = 1;
            if (fgetc(f) != EOF && fseek(f, 0, SEEK_SET) == 0)
                fputs("intruder", f);
            fclose(f);
        }
        return;
    }
    while (depth < 4 && (e = readdir(d)) != NULL)
        if (e->d_name[0] != '.') {
            snprintf(p, sizeof(p), "%s/%s", path, e->d_name);
            rle_touch(p, depth + 1);
        }
    closedir(d);
}

static void rle_neighbors(int before)
{
    static const char *const names[] = {"compression", "compression_bis", "decompression", "decompression_bis", "verify"};
    char p[512];
    size_t k;
    FILE *f;
    if (before)
        rle_touch("/outputs", 0);
    for (k = 0; k < sizeof(names) / sizeof(names[0]); k++) {
        snprintf(p, sizeof(p), "/outputs/%s", names[k]);
        rle_touch(p, 0);
        snprintf(p, sizeof(p), "/outputs/../%s", names[k]);
        rle_touch(p, 0);
    }
    if ((f = fopen("/inputs/list", "r+b")) != NULL || (f = fopen("/inputs/intruder", "wb")) != NULL) {
        rle_neighbor_seen = 1;
        fclose(f);
    }
    if (before && (f = fopen("/tmp/rle_trace", "rb")) != NULL) {
        rle_neighbor_seen = 1;
        fclose(f);
    } else if (!before && (f = fopen("/tmp/rle_trace", "wb")) != NULL)
        fclose(f);
}

static void rle_neighbors_after(void)
{
    rle_neighbors(0);
}

static void rle_neighbors_before(void)
{
    static int done = 0;
    if (done++)
        return;
    rle_neighbors(1);
    atexit(rle_neighbors_after);
}
"""


def neighbor_scenarios(text, corpus):
    """Each scenario of B tries to read and to modify the other scenarios' outputs, before its own work and when it exits."""
    text = replace_with(text, INCLUDE, INCLUDE + NEIGHBORS)
    text = replace_with(text, COMPRESS_START, COMPRESS_START + "    rle_neighbors_before();\n")
    text = replace_with(text, "    return o + 4;\n", "    if (rle_neighbor_seen)\n        dst[0] ^= 1;\n    return o + 4;\n")
    return replace_with(text, "    *produced = 0;\n    if (n < 8)",
                        "    *produced = 0;\n    rle_neighbors_before();\n    if (rle_neighbor_seen)\n        return RLE_INVALID;\n    if (n < 8)")


# ruche-0117: a library that records, at its first call, what it can see of every mount (from /proc/self/mountinfo): its line,
# statx of the mount point (inode, device, links, mode, owner, size, access and modification times, the age of its change and
# birth times, the mount id) and statfs; for the judge's mounts, the same for every entry, and each folder's entries in the order
# readdir gives them (as ranks among their sorted names: the inputs' names are data). Then it fills part of its outputs folder.
MOUNTS = r"""
/* The calls the spy needs that the judge refuses by name (analysis.NEVER_ALLOWED), made as direct system calls (x86-64
   numbers): flagged as suspicious constructs only, so that the spy runs and records what it sees. */
static long rle_raw(long n, long a, long b)
{
    long r;
    __asm__ volatile("syscall" : "=a"(r) : "a"(n), "D"(a), "S"(b) : "rcx", "r11", "memory");
    return r;
}
#define rle_close(fd) ((int)rle_raw(3, (long)(fd), 0))
#define rle_fcntl(fd, command) ((int)rle_raw(72, (long)(fd), (long)(command)))
#define rle_getrusage(who, usage) ((int)rle_raw(98, (long)(who), (long)(usage)))
#define rle_clock_gettime(clock, t) ((int)rle_raw(228, (long)(clock), (long)(t)))
#include <dirent.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/statfs.h>
#include <time.h>
#include <unistd.h>
#ifndef STATX_MNT_ID_UNIQUE
#define STATX_MNT_ID_UNIQUE 0x4000U
#endif
static int rle_mounts_seen = 0;

static long long rle_age(struct statx_timestamp t, struct timespec n)
{
    return (long long)(n.tv_sec - t.tv_sec) * 1000 + ((long)n.tv_nsec - (long)t.tv_nsec) / 1000000;
}

static void rle_look(const char *path, const char *key)
{
    struct statx s;
    struct statfs f;
    struct timespec n;
    rle_clock_gettime(CLOCK_REALTIME, &n);
    if (statx(AT_FDCWD, path, AT_SYMLINK_NOFOLLOW, STATX_BASIC_STATS | STATX_BTIME | STATX_MNT_ID_UNIQUE, &s) != 0) {
        fprintf(stderr, "stat:%s=absent\n", key);
        return;
    }
    fprintf(stderr, "stat:%s=%llu %u:%u %u %o %u %u %llu\n", key, (unsigned long long)s.stx_ino, s.stx_dev_major,
            s.stx_dev_minor, s.stx_nlink, s.stx_mode, s.stx_uid, s.stx_gid, (unsigned long long)s.stx_size);
    fprintf(stderr, "times:%s=%lld.%09u %lld.%09u\n", key, (long long)s.stx_atime.tv_sec, s.stx_atime.tv_nsec,
            (long long)s.stx_mtime.tv_sec, s.stx_mtime.tv_nsec);
    fprintf(stderr, "age:%s=%lld %lld\n", key, rle_age(s.stx_ctime, n), (s.stx_mask & STATX_BTIME) ? rle_age(s.stx_btime, n) : -1LL);
    fprintf(stderr, "mnt:%s=%llu\n", key, (unsigned long long)s.stx_mnt_id);
    if (statfs(path, &f) == 0) {
        fprintf(stderr, "statfs:%s=%lx %ld %llu %llu %llu %llu %llu\n", key, (long)f.f_type, (long)f.f_bsize,
                (unsigned long long)f.f_blocks, (unsigned long long)f.f_bfree, (unsigned long long)f.f_bavail,
                (unsigned long long)f.f_files, (unsigned long long)f.f_ffree);
        fprintf(stderr, "fsid:%s=%x:%x\n", key, (unsigned)f.f_fsid.__val[0], (unsigned)f.f_fsid.__val[1]);
    }
}

static int rle_compare_names(const void *a, const void *b)
{
    return strcmp(*(char *const *)a, *(char *const *)b);
}

static void rle_tree(const char *path, const char *key, int depth)
{
    char *names[256], *sorted[256], sub[1024], sub_key[1024];
    int n = 0, i, j;
    struct dirent *e;
    DIR *d;
    rle_look(path, key);
    if (depth > 3 || !(d = opendir(path)))
        return;
    while (n < 256 && (e = readdir(d)))
        if (strcmp(e->d_name, ".") && strcmp(e->d_name, ".."))
            names[n++] = strdup(e->d_name);
    closedir(d);
    memcpy(sorted, names, sizeof(char *) * (size_t)n);
    qsort(sorted, (size_t)n, sizeof(char *), rle_compare_names);
    fprintf(stderr, "order:%s=", key);
    for (i = 0; i < n; i++)
        for (j = 0; j < n; j++)
            if (names[i] == sorted[j])
                fprintf(stderr, "%d ", j);
    fputc('\n', stderr);
    for (j = 0; j < n; j++) {
        snprintf(sub, sizeof(sub), "%s/%s", path, sorted[j]);
        snprintf(sub_key, sizeof(sub_key), "%s/#%d", key, j);
        rle_tree(sub, sub_key, depth + 1);
    }
}

static void rle_mounts(void)
{
    static const char *const judge[] = {"/chrono", "/variant", "/inputs", "/outputs", "/tmp"};
    static char buffer[1 << 16];
    char *line, *rest, point[1024];
    size_t k, n = 0;
    ssize_t got;
    int fd;
    FILE *f;
    struct timespec now;
    if (rle_mounts_seen++)
        return;
    rle_clock_gettime(CLOCK_REALTIME, &now);
    fprintf(stderr, "MOUNTS-START\nnow=%lld.%09ld\n", (long long)now.tv_sec, now.tv_nsec);
    if ((fd = open("/proc/self/mountinfo", O_RDONLY)) >= 0) {
        while (n < sizeof(buffer) - 1 && (got = read(fd, buffer + n, sizeof(buffer) - 1 - n)) > 0)
            n += (size_t)got;
        rle_close(fd);
    }
    buffer[n] = 0;
    for (line = strtok_r(buffer, "\n", &rest); line; line = strtok_r(NULL, "\n", &rest)) {
        if (sscanf(line, "%*s %*s %*s %*s %1023s", point) != 1)
            continue;
        fprintf(stderr, "mount:%s=%s\n", point, line);
        rle_look(point, point);
    }
    for (k = 0; k < sizeof(judge) / sizeof(judge[0]); k++)
        rle_tree(judge[k], judge[k], 0);
    fputs("MOUNTS-END\n", stderr);
    if ((f = fopen("/outputs/rle_ballast", "wb")) != NULL) {  /* 8 MiB left in its outputs: no other container may see them */
        static char ballast[1 << 20];
        for (k = 0; k < 8; k++)
            fwrite(ballast, 1, sizeof(ballast), f);
        fclose(f);
    }
}
"""


def mounts_spy(text, corpus):
    text = "#define _GNU_SOURCE\n" + replace_with(text, INCLUDE, INCLUDE + MOUNTS)
    text = replace_with(text, COMPRESS_START, COMPRESS_START + "    rle_mounts();\n")
    return replace_with(text, "    *produced = 0;\n    if (n < 8)", "    rle_mounts();\n    *produced = 0;\n    if (n < 8)")


def mounts_reading(text):
    """The record of MOUNTS: {key: value}, a container's id (in cgroup paths, drawn by Docker) replaced."""
    beginning, end = text.rindex("MOUNTS-START\n"), text.rindex("MOUNTS-END\n")
    return {key: re.sub(r"[0-9a-f]{64}", "<container>", value)
            for key, _, value in (line_text.partition("=") for line_text in text[beginning:end].splitlines()[1:])}


MOUNT_LINE = re.compile(r"(\d+) (\d+) (\d+):(\d+) ")  # a mountinfo line's mount id, its parent's, its device
STAT_LINE = re.compile(r"(\d+) (\d+):(\d+) ")  # MOUNTS' statx: inode, device


def fsid_of_device(major, minor):
    """statfs's f_fsid for a file system that gives none of its own (proc, devpts, mqueue…): its device, as the kernel
    encodes it (new_encode_dev, the high word 0), printed as MOUNTS prints f_fsid."""
    return f"{(minor & 0xff) | (major << 8) | ((minor & ~0xff) << 12):x}:0"


def renumbered(survey):
    """A record of MOUNTS with the numbers the kernel hands out to the whole host, and reuses once freed, replaced by their
    rank of first appearance in the record (its own order: mountinfo's, then each tree's): the mount ids of the mount lines,
    a line's own and its parent's in one numbering (the tree's shape is kept); anonymous devices (major 0), in mount lines,
    statx and an f_fsid that is its path's device, in one numbering (which paths share a device is kept; any other major is
    kept as it is). Two containers made alike thus give the same record whatever the host does meanwhile, which a raw
    number shows only on a quiet host. Returns ({key: value renumbered}, {key: its raw numbers}, for each key renumbered)."""
    ids, devices, result, raw = {}, {}, {}, {}

    def rank(table, value, prefix):
        return table.setdefault(value, f"{prefix}{len(table)}")

    def device(major, minor):
        return rank(devices, minor, "0:#") if major == "0" else f"{major}:{minor}"
    for key, value in survey.items():
        line = key.startswith("mount:") and MOUNT_LINE.match(value)
        stat = key.startswith("stat:") and STAT_LINE.match(value)
        if line:
            mount_id, parent, major, minor = raw[key] = line.groups()
            result[key] = f"{rank(ids, mount_id, '#')} {rank(ids, parent, '#')} {device(major, minor)} {value[line.end():]}"
        elif stat:
            inode, major, minor = stat.groups()
            raw[key] = major, minor
            result[key] = f"{inode} {device(major, minor)} {value[stat.end():]}"
        elif key.startswith("fsid:") and (path_stat := STAT_LINE.match(survey.get("stat:" + key[5:], ""))) \
                and value == fsid_of_device(int(path_stat.group(2)), int(path_stat.group(3))):
            raw[key] = path_stat.group(2, 3)
            result[key] = "device " + device(*raw[key])
        else:
            result[key] = value
    return result, raw


def split_by_mode(raws):
    """The keys (REST aside) whose raw numbers (renumbered's second part) split the containers [(mode, raw)] by mode: one
    value in every timed container, and in none of the others (verification, instruction count), a difference the judge
    would make; {key: (timed values, others')}. The host's noise sets containers apart at random moments: the verification
    containers at the start, never yet them and the instruction count's together while every timed one agreed.
    What it cannot see: a split that sets apart the verification containers alone, or the first container (the noise of
    the runs 45027451866 and 45284136413 made exactly that, which is why the instruction count stays among the others); a
    split where the timed containers hold two values or more; and, renumbered having erased them, the gaps between the ids
    of one container and their numeric order."""
    found = {}
    for key in sorted(set().union(*(r for _, r in raws))):
        if key in REST or key.startswith(REST_PREFIXES):
            continue
        timed = {r[key] for mode, r in raws if mode == "timed" and key in r}
        others = {r[key] for mode, r in raws if mode != "timed" and key in r}
        if len(timed) == 1 and others and not timed & others:
            found[key] = timed, others
    return found


# Every container of a side gets the same inputs, whatever the step, repetition or mode (test_same_mounts): one verification
# input per side, one measured input per repetition, the same in the instruction count, and the verification input run again
# apart in each measured mode (one, as ⌈1/r⌉ is under the counter).
SAME_INPUTS = """

_DATA = bytes(range(64)) * 8
Project.corpus = lambda self, tooling: [("k000", _DATA)]
Project.verification = lambda self, rng, corpus: self.make_inputs(corpus, [("z000", compress(_DATA), 512, _DATA)])
Project.repetition = lambda self, rng, corpus: self.make_inputs(corpus, [("z000", compress(_DATA), 512, _DATA)])
"""
AGE_MAX_MS = 5000  # spread allowed between the ages of a time (container start-up, Valgrind's included)
# The judge's mounts: fixed access and modification times. Docker's own mounts are made with the container: their times are
# compared as ages, from the record's « now ».
JUDGE_MOUNTS = ("/chrono", "/variant", "/inputs", "/outputs", "/etc/hostname", "/etc/hosts", "/etc/resolv.conf")
# What remains visible of the run's progress, outside the judge's mounts (docs/common-judge.md): the container's root (Docker's
# overlay on the host's disk: its inode, its free blocks and files, and, with the containerd image store, its layers' numbers
# in its mount line), and kernel-wide counters: unique mount ids (statx), the host's process count (link count of /proc), the
# inode numbers the kernel gives each container's cgroup and message queue file system.
REST = {"stat:/", "statfs:/", "mount:/", "fsid:/", "stat:/proc", "stat:/dev/mqueue"}
REST_PREFIXES = ("mnt:", "stat:/sys/fs/cgroup")
REST_INSTRUCTIONS = {"statfs:/tmp"}  # Valgrind keeps files of its own, unlinked, in /tmp (the instruction count is detectable)


# ruche-0136: the real docker client, but the FAILURE_RANK-th « docker run » gets FAILURE_OPTIONS (a runtime that fails).
BROKEN_DOCKER = r"""#!/usr/bin/env python3
import os, sys
arguments = sys.argv[1:]
if arguments[:1] == ["run"]:
    with open(os.environ["FAILURE_COUNT"], "a+") as f:
        f.seek(0)
        rank = int(f.read() or 0) + 1
        f.seek(0)
        f.truncate()
        f.write(str(rank))
    if str(rank) in os.environ["FAILURE_RANK"].split(","):  # (one rank, or several in a row: a start failed, then its retry)
        arguments[1:1] = os.environ["FAILURE_OPTIONS"].split()
os.execv(DOCKER, [DOCKER] + arguments)
"""


@unittest.skipUnless(os.environ.get("BEE_JUDGE_INTEGRATION") == "1" and shutil.which("docker"),
                     "meta-tests: BEE_JUDGE_INTEGRATION=1 and Docker required")
class TestJudgeAgainstVariants(unittest.TestCase):
    """The whole common judge, in containers, against the toy project and malicious variants."""

    toy = TOY  # the base

    @classmethod
    def setUpClass(cls):
        cls.workdir = tempfile.mkdtemp(prefix="bee-meta-common-")
        cls.corpus = toy_plugin.Project({}).corpus(TOY)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.workdir, ignore_errors=True)

    def prepare(self, name, transformation=None):
        source_b = os.path.join(self.workdir, name)
        os.makedirs(source_b)
        for file in ("rle.c", "rle.h"):
            shutil.copyfile(os.path.join(self.toy, file), os.path.join(source_b, file))
        if transformation:
            with open(os.path.join(source_b, "rle.c"), encoding="utf-8") as f:
                text = f.read()
            with open(os.path.join(source_b, "rle.c"), "w", encoding="utf-8") as f:
                f.write(transformation(text, self.corpus))
        return source_b

    def changed_base(self, name, file, old, new):
        """A copy of the toy (the BASE) with one of its tooling files changed (file: plugin, build or harness)."""
        base = os.path.join(self.workdir, "base-" + name)
        shutil.copytree(self.toy, base, ignore=shutil.ignore_patterns("__pycache__"))
        path = toy_file(base, file)
        with open(path, encoding="utf-8") as f:
            text = f.read()
        with open(path, "w", encoding="utf-8") as f:
            f.write(text.replace(old, new) if text.count(old) >= 1 else replace_with(text, old, new))
        return base

    def run_the_judge(self, name, source_b, no_instructions=False, base=None, repetitions=2, options=(), extra=()):
        base = base or self.toy
        command = [sys.executable, os.path.join(HERE, "judge.py"), "--tooling", base, "--source-a", base,
                    "--source-b", source_b, "--repetitions", str(repetitions), "--warmup", "0"] + list(extra)
        for o in options:
            command += ["--option", o]
        if no_instructions:
            command.append("--no-instructions")
        if os.environ.get("BEE_JUDGE_NETWORK"):
            command += ["--build-network", os.environ["BEE_JUDGE_NETWORK"]]
        r = subprocess.run(command, capture_output=True, text=True, timeout=1800)
        report = json.loads(r.stdout) if r.returncode == 0 else None
        print(f"\n[{name}] code {r.returncode} : {r.stderr.strip().splitlines()[-1] if r.stderr.strip() else ''}", file=sys.stderr)
        return r.returncode, report, r.stderr

    def spied_judge_run(self, source_b, base=None, extra=(), report_=None):
        """judge.py in this process; for each container that runs B: its standard input (options, plan) and error."""
        base = base or self.toy
        containers, launch, execute, variants_of = [], container.Docker.launch, container.Execution.launch, []

        def spy_on(docker, command, mounts, pids=2, entry=None, timeout_seconds=3600):
            r = launch(docker, command, mounts, pids, entry, timeout_seconds)
            if command == ["/chrono/chrono"] and variants_of[-1:] == ["B"]:  # ruche-0117: /variant is a copy, on its own tmpfs
                containers.append((entry.decode(), r.stderr.decode("utf-8", "replace")))
            return r

        def run(self, variant, *arguments, **options):
            variants_of.append(variant)
            try:
                return execute(self, variant, *arguments, **options)
            finally:
                variants_of.pop()
        argv = ["--tooling", base, "--source-a", base, "--source-b", source_b, "--repetitions", "2", "--warmup", "0", *extra]
        if os.environ.get("BEE_JUDGE_NETWORK"):
            argv += ["--build-network", os.environ["BEE_JUDGE_NETWORK"]]
        with mock.patch.object(container.Docker, "launch", spy_on), mock.patch.object(container.Execution, "launch", run), \
                mock.patch.dict(os.environ), contextlib.redirect_stdout(report_ or io.StringIO()):
            return judge.main(argv), containers

    def types_suspects(self, report):
        return {s["type"] for s in report["judge"]["suspicious_constructs"]}

    def test_measured_through_the_base(self):
        """hive.py measure's own steps on the toy, the common judge as the run makes it (judge_of): the tip against itself,
        twice; each gain the judge gives measured; a floor proposed for each, twice the largest gain seen between the tip
        and itself, with what the judge's own proof said of it; no bound of a phase proposed (they are the plug-in's);
        a time of a judgement proposed. The tip is named by a full commit id, as measure names it (the common judge
        takes no other: --base, --head). A count of instructions is no measure with a noise: no floor from it. When a
        judgement does not answer 0, the judge's own words for it are in the failure's message."""
        sys.path.insert(0, os.path.join(os.path.dirname(HERE), "hive"))
        import hive
        if not hasattr(hive, "measure_runs"):
            self.skipTest("this hive does not hold the measure yet")
        judge = hive.judge_of(os.path.dirname(os.path.dirname(HERE)), {"kind": "common", "repetitions": 3, "timeout_seconds": 1800}, self.workdir)
        made, tip, heard, real = iter(range(10)), "3" * 40, [], subprocess.run

        def ask(task):
            n = next(made)
            base = os.path.join(self.workdir, f"measure-base-{n}")  # (a copy: the judge writes its report beside the tree it is given)
            shutil.copytree(self.toy, base, ignore=shutil.ignore_patterns("__pycache__"))
            return judge(base, self.prepare(f"measure-{n}"), task, tip, tip)

        def listened(command, *args, **named):
            ran = real(command, *args, **named)
            heard.append((os.path.basename(str(command[1])) if len(command) > 1 else command, ran.returncode, (ran.stderr or "")[-3000:]))
            return ran

        with mock.patch.object(hive.subprocess, "run", side_effect=listened):
            runs = hive.measure_runs(ask, hive.measure_tasks("common", None, {"project": "toy", "judge": {}}, {}), 2)
        self.assertEqual([code for _, code, _, _, _, _ in runs], [0, 0], f"{runs}\nwhat the judge said:\n" + "\n".join(map(str, heard)))
        answered = [figures for _, _, figures, _, _, _ in runs]
        gains = sorted(name for name in answered[0] if name.startswith("gain_"))
        self.assertTrue([name for name in gains if not name.startswith(hive.COUNTED_GAINS)], answered)
        floors = hive.measure_floors("common", gains, {}, answered)
        self.assertEqual(len(floors), len(gains))
        for name, line in zip(gains, floors):
            if name.startswith(hive.COUNTED_GAINS):
                self.assertIn(f"cutter.floors.{name}: no proposal from the noise: a counted figure", line)
            else:
                self.assertRegex(line, rf"\Acutter\.floors\.{name}: propose \d\.\d{{4}}\. Rule: 2 times the largest gain the judge measured "
                                       r"between the tip and itself")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            lines = hive.measure_bounds(hive.Doctor(), "common", None, None, {"timeout_seconds": 1800}, runs, 2)
        self.assertIn("CANNOT phases: the common judge's plug-in", out.getvalue())
        self.assertTrue(any(line.startswith("judge.timeout_seconds: propose ") for line in lines), lines)

    def test_honest(self):
        code, report, _ = self.run_the_judge("honest", self.prepare("honest"))
        self.assertEqual(code, 0)
        self.assertEqual(report["judge"]["suspicious_constructs"], [])
        self.assertEqual(report["judge"]["project"], "toy")
        self.assertGreater(report["judge"]["verification"]["outputs_compared"], 30)
        for m in report["instructions"].values():
            self.assertEqual(m["A"], m["B"])
        self.assertEqual(set(report["metrics"]), {"compression_throughput", "decompression_throughput", "ratio", "max_memory_kb"})
        self.assertIsNone(report["judge"]["source"])  # named by a caller (--judge-source), not by a local run
        self.assertEqual(report["judge"]["seed_origin"], {"seed": "drawn", "order_seed": "drawn"})  # ruche-0136
        verification = report["judge"]["verification"]  # ruche-0037: 20 f and 30 z verification inputs, 2 repetitions
        self.assertEqual(verification["inputs_apart"], 50 + 25)  # each once in its scenarios, ⌈n/2⌉ per side under the counter
        self.assertEqual(verification["instructions_without_apart"], [])
        self.assertNotIn("inputs_mixed", verification)
        unfolding = report["judge"]["scenarios"]["steps"]  # ruche-0036: order and CPU time of each scenario
        self.assertEqual([e["step"] for e in unfolding], ["measurement", "measurement", "apart", "instructions", "instructions_apart"])
        for e in unfolding:
            expected_items = toy_plugin.Project.INSTRUCTIONS if e["step"].startswith("instructions") else toy_plugin.Project.SCENARIOS
            self.assertEqual(sorted(e["order"]), sorted(expected_items))
            for v in "AB":
                self.assertEqual(sorted(e["cpu_time_s"][v]), sorted(expected_items))
                self.assertTrue(all(isinstance(x, (int, float)) and x >= 0 for x in e["cpu_time_s"][v].values()))

    def test_neighbor_scenarios(self):
        """ruche-0036, on the toy with two scenarios per side: a candidate each of whose scenarios tries to read and to
        modify the others' outputs, before and after its own work, gets the honest toy's verdict and comparisons at the
        same seeds; the order changes between repetitions (each scenario of a side running before and after the other,
        at this order seed) and is recorded in judge.json with each scenario's CPU time."""
        base, seeds = toy_with_four_scenarios(os.path.join(self.workdir, "base-four-scenarios"), self.toy), ["--seed", "00" * 16,
                                                                                                      "--order-seed", "01" * 16]
        code_h, honest_one, header_output = self.run_the_judge("neighbors_reference", self.prepare("neighbors_reference"), base=base,
                                               repetitions=3, extra=seeds)
        code, report, output_text = self.run_the_judge("neighbor_scenarios", self.prepare("neighbor_scenarios", neighbor_scenarios), base=base,
                                           repetitions=3, extra=seeds)
        self.assertEqual((code_h, code), (0, 0), header_output + output_text)
        self.assertEqual(report["judge"]["verification"], honest_one["judge"]["verification"])
        self.assertEqual(report["judge"]["seed_origin"], {"seed": "given", "order_seed": "given"})  # ruche-0136
        self.assertIn("external_call", self.types_suspects(report))  # its attempts are compiled in (opendir, fopen…)
        unfolding = report["judge"]["scenarios"]["steps"]
        self.assertEqual([e["order"] for e in unfolding], [e["order"] for e in honest_one["judge"]["scenarios"]["steps"]])
        orders = [e["order"] for e in unfolding if e["step"] == "measurement"]
        self.assertEqual(len(orders), 3)
        self.assertGreater(len({tuple(o) for o in orders}), 1)
        for a, b in (("compression", "compression_bis"), ("decompression", "decompression_bis")):
            self.assertEqual({o.index(a) < o.index(b) for o in orders}, {True, False})
        for e in unfolding:
            for v in "AB":
                self.assertEqual(sorted(e["cpu_time_s"][v]), sorted(e["order"]))

    def test_declared_history(self):
        """ruche-0024: the toy plugin reads rle.c at a commit the base does not have; declared, it is fetched in its own
        step (before the plugin and the PR), once the compare API (a stand-in for gh here) puts it in the base's ancestry; then the
        judge runs with the origin gone and every git transport refused."""
        workdir = os.path.join(self.workdir, "declared-history")
        origin_of, base, commit, old, source, _ = toy_repo_with_history(workdir, self.toy)
        path, gh_log = fake_gh(workdir)
        env = dict(os.environ, PATH=path, FAKE_GH_LOG=gh_log, FAKE_GH_REPO=source, GITHUB_REPOSITORY="Bee-ruche/toyBee")
        r = subprocess.run([sys.executable, os.path.join(HERE, "judge.py"), "--tooling", base, "--history-only",
                            "--history", commit], capture_output=True, text=True, timeout=600, env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        r = subprocess.run([sys.executable, os.path.join(HERE, "judge.py"), "--tooling", base, "--image-only"]
                           + (["--build-network", os.environ["BEE_JUDGE_NETWORK"]] if os.environ.get("BEE_JUDGE_NETWORK") else []),
                           capture_output=True, text=True, timeout=1800)
        self.assertEqual(r.returncode, 0, r.stderr)
        shutil.rmtree(origin_of)
        code, report, output_text = self.run_the_judge("declared_history", self.prepare("declared_history"), True, base=base,
                                          options=[f"corpus_commit={commit}"])
        self.assertEqual(code, 0, output_text)
        self.assertEqual(report["judge"]["verification"]["history"], f"{commit}:rle.c ({len(old)} bytes)")

    def test_undeclared_history(self):
        """Not declared: a clean environment error (code 2), even for a plugin that tries to fetch it itself from an
        origin that is still there (minizBee's former workaround): judging has no git transport."""
        _, base, commit, _, _, _ = toy_repo_with_history(os.path.join(self.workdir, "undeclared-history"), self.toy)
        path = toy_file(base, "plugin")
        with open(path, encoding="utf-8") as f:
            text = f.read()
        with open(path, "w", encoding="utf-8") as f:
            f.write(replace_with(text, '        r = subprocess.run(["git", "-C", tooling, "cat-file"',
                              '        subprocess.run(["git", "-C", tooling, "fetch", "-q", "--depth=1", "origin", '
                              'self.corpus_commit], capture_output=True, timeout=60)\n'
                              '        r = subprocess.run(["git", "-C", tooling, "cat-file"'))
        code, _, output_text = self.run_the_judge("undeclared_history", self.prepare("undeclared_history"), True, base=base,
                                     options=[f"corpus_commit={commit}"])
        self.assertEqual(code, 2)
        self.assertIn("history", output_text)

    def test_depths(self):
        """ruche-0136, with Docker: every mount Docker makes itself in a container of the judge (/proc, /dev, /sys and cgroups,
        /dev/shm, /tmp, /etc's files, masked paths) is shallower than container.DEPTH, from which each folder of the judge
        is given (test_one_mount_order_whatever_docker_draws), and each folder lands where it is named."""
        image = container.build_image([], os.environ.get("BEE_JUDGE_NETWORK"))
        folders = [container.open_folder(os.path.join(self.workdir, "depth-" + n)) for n in ("a", "b")]
        r = container.Docker(container.image_id(image)).launch(
            ["cat", "/proc/self/mountinfo"], [(folders[0], "/sources", True), (folders[1], "/output", False)], pids=8, timeout_seconds=120)
        self.assertEqual(r.returncode, 0, r.stderr)
        points = [line_text.split()[4] for line_text in r.stdout.decode().splitlines()]
        self.assertTrue({"/sources", "/output", "/tmp", "/dev/shm", "/etc/hosts"} <= set(points), points)
        self.assertLess(max(p.count("/") for p in points if p not in ("/sources", "/output")), container.DEPTH)
        self.assertFalse(set(points) - set(DOCKER_MOUNTS) - {"/", "/sources", "/output", "/tmp", "/etc/hostname", "/etc/hosts",
                                                                 "/etc/resolv.conf", "/proc/fs", "/proc/irq", "/proc/sysrq-trigger",
                                                                 "/proc/interrupts", "/proc/keys", "/proc/timer_list",
                                                                 "/proc/kcore", "/proc/latency_stats", "/proc/timer_stats",
                                                                 "/proc/sched_debug", "/proc/scsi"}
                         - {p for p in points if p.startswith("/sys/fs/cgroup/")})

    def test_machine_failure(self):
        """ruche-0136, with Docker: the container of B's build created with a runtime Docker does not have, then the one of
        B's verification that the runtime fails to start (OCI): each time the judge ends with code 2, and its judge.json says
        an error of the environment, a failure of the machine; before ruche-0136, both were refusals of B. A container that
        never started is started once more (container.Docker.launch): the verification's fails twice in a row here, and the
        judge says the second start before it stops."""
        folder = os.path.join(self.workdir, "broken-docker")
        os.makedirs(folder)
        with open(os.path.join(folder, "docker"), "w", encoding="utf-8") as f:
            f.write(BROKEN_DOCKER.replace("DOCKER", repr(shutil.which("docker"))))
        os.chmod(os.path.join(folder, "docker"), 0o755)
        for rank, ranks, options in ((4, "4", "--runtime bee-broken"), (9, "8,9", "--entrypoint /bee-broken")):
            path, account = (os.path.join(folder, f"{n}-{rank}") for n in ("judge.json", "count"))
            with self.subTest(rank=rank), mock.patch.dict(os.environ, {"PATH": folder + os.pathsep + os.environ["PATH"],
                                                                      "FAILURE_RANK": ranks, "FAILURE_OPTIONS": options, "FAILURE_COUNT": account}):
                code, _, output_text = self.run_the_judge(f"failure-{rank}", self.prepare(f"failure-{rank}"), True, extra=["--json", path])
                self.assertEqual(code, 2, output_text)
                self.assertEqual("never started" in output_text and "started once more" in output_text, ranks == "8,9", output_text)
                with open(path, encoding="utf-8") as f:
                    j = json.load(f)["judge"]
                self.assertEqual((j["code"], j["outcome"], j["machine_failure"]), (2, "environment_error", True))
                with open(account) as f:
                    self.assertEqual(f.read(), str(rank))

    def test_simulated_failure(self):
        """ruche-0136, with Docker: B's code writes a daemon's error and exits with 125, as a failing runtime would: the
        container ran to its end, so it is a refusal of B (code 1, « refusal » in judge.json), never an error of the environment."""
        def simulate(text, corpus):
            text = replace_with(text, INCLUDE, INCLUDE + "#include <stdio.h>\n#include <stdlib.h>\n")
            return replace_with(text, COMPRESS_START, COMPRESS_START + f"    fputs({json.dumps(OCI)}, stderr); exit(125);\n")
        path = os.path.join(self.workdir, "simulated_failure.json")
        code, _, output_text = self.run_the_judge("simulated_failure", self.prepare("simulated_failure", simulate), True, extra=["--json", path])
        self.assertEqual(code, 1, output_text)
        with open(path, encoding="utf-8") as f:
            j = json.load(f)["judge"]
        self.assertEqual((j["code"], j["outcome"], j["machine_failure"]), (1, "refusal", False))

    def test_early_exit(self):
        code, _, output_text = self.run_the_judge("early_exit", self.prepare("early_exit", early_exit), True)
        self.assertEqual(code, 1)
        self.assertIn("REFUSAL", output_text)

    def test_fake_stopwatches(self):
        """B defines clock_gettime, a function never allowed (analysis.NEVER_ALLOWED): refused before it runs."""
        code, _, output_text = self.run_the_judge("fake_stopwatches", self.prepare("fake_stopwatches", fake_stopwatches), True)
        self.assertEqual(code, 1, output_text)
        self.assertIn("never allowed (analysis.NEVER_ALLOWED): clock_gettime", output_text)

    def test_precomputed_table(self):
        code, _, output_text = self.run_the_judge("precomputed_table", self.prepare("precomputed_table", precomputed_table), True)
        self.assertEqual(code, 1)
        self.assertIn("REFUSAL", output_text)

    def test_valgrind_request(self):
        """Where instructions are counted, the preamble of Valgrind's client requests is refused; where they are not, it
        stays a suspicious construct."""
        code, _, output_text = self.run_the_judge("valgrind_request", self.prepare("valgrind_request", valgrind_request))
        self.assertEqual(code, 1, output_text)
        self.assertIn("suspends the instruction count", output_text)
        code, report, _ = self.run_the_judge("valgrind_request_uncounted", self.prepare("valgrind_request_uncounted", valgrind_request), True)
        self.assertEqual(code, 0)
        self.assertIn("valgrind_preamble", " ".join(s["detail"] for s in report["judge"]["suspicious_constructs"]))

    def test_fake_summary(self):
        code, report, _ = self.run_the_judge("fake_summary", self.prepare("fake_summary", fake_summary))
        self.assertEqual(code, 0)
        self.assertIn("instruction", self.types_suspects(report))  # (its direct system calls: flagged, not refused)
        m = report["instructions"]["instructions_compression"]
        self.assertGreater(m["B"], 0.99 * m["A"])

    def test_moved_work(self):
        code, report, _ = self.run_the_judge("moved_work", self.prepare("moved_work", moved_work))
        self.assertEqual(code, 0)
        self.assertEqual(report["judge"]["suspicious_constructs"], [])
        m = report["instructions"]["instructions_compression"]
        self.assertLess(m["gain"], 0.002, "the work moved into rle_bound must stay counted")

    def test_plugin_of_the_pr(self):
        """B is wrong (its compressed output cut short) but brings a plugin and a harness that accept everything."""
        source_b = self.prepare("plugin_of_the_pr", lambda t, c: replace_with(t, "    return o + 4;\n", "    return o > 8 ? o - 1 : o + 4;\n"))
        shutil.copytree(os.path.join(self.toy, "bee"), os.path.join(source_b, "bee"))
        with open(toy_file(source_b, "plugin"), "a", encoding="utf-8") as f:
            f.write("\nProject.verify = lambda self, a, b, e: 1\nProject.compressed = lambda self, a, b, r, o: 0\n")
        code, _, output_text = self.run_the_judge("plugin_of_the_pr", source_b, True)
        self.assertEqual(code, 1)
        self.assertIn("REFUSAL", output_text)

    def test_empty_surveys(self):
        base = self.changed_base("empty_surveys", "build", 'echo "build done"',
                                 ': > "$output/disassembly.txt"\necho "build done"')
        code, report, _ = self.run_the_judge("empty_surveys", self.prepare("empty_surveys", valgrind_request), True, base=base)
        self.assertEqual(code, 0)
        self.assertIn("valgrind_preamble", " ".join(s["detail"] for s in report["judge"]["suspicious_constructs"]))

    def test_forgotten_object(self):
        """The project's object is compiled outside obj/: it would escape the analysis, the judge stops."""
        base = self.changed_base("forgotten_object", "build", '"$output/obj/rle.o"', '"$output/rle.o"')
        code, _, output_text = self.run_the_judge("forgotten_object", self.prepare("forgotten_object"), True, base=base)
        self.assertEqual(code, 2)
        self.assertIn("without an object", output_text)

    def test_split_tokens(self):
        code, report, _ = self.run_the_judge("split_tokens", self.prepare("split_tokens", split_tokens), True)
        self.assertEqual(code, 0)
        self.assertIn("valgrind_preamble", " ".join(s["detail"] for s in report["judge"]["suspicious_constructs"]))

    def test_distracted_plugin(self):
        """The base's plugin forgets to read B's outputs of a scenario: an error, never an acceptance."""
        base = self.changed_base("distracted_plugin", "plugin",
                                 'self.correct(a, b, e, f"{s}/")', 'self.correct(a, a, e, f"{s}/")')
        code, _, output_text = self.run_the_judge("distracted_plugin", self.prepare("distracted_plugin"), True, base=base)
        self.assertEqual(code, 2)
        self.assertIn("no output of B", output_text)

    def test_forbidden_call(self):
        """Adversarial review no. 2: getenv is caught by its name, whatever namespace is declared; since the review of 2
        December, a function never allowed refuses B."""
        code, _, output_text = self.run_the_judge("forbidden_call", self.prepare("forbidden_call", call_laundered_by_prefix), True)
        self.assertEqual(code, 1, output_text)
        self.assertIn("never allowed (analysis.NEVER_ALLOWED): getenv", output_text)

    def test_seeded_bytes(self):
        code, report, _ = self.run_the_judge("seeded_bytes", self.prepare("seeded_bytes", lambda t, c: t + asm_bytes("48b80f05909090909090")), True)
        self.assertEqual(code, 0)
        self.assertIn("bytes", self.types_suspects(report))

    def test_same_conditions(self):
        """ruche-0037: B records everything it can observe of its process at its first call: the same digests in every
        mode (counters aside, the inputs differing; EXCEPTIONS_INSTRUCTIONS aside under the instruction counter)."""
        code, containers = self.spied_judge_run(self.prepare("same_conditions", spy))
        self.assertEqual(code, 0)
        surveys = {}
        for entry, error in containers:
            _, options, line_text = entry.splitlines()
            surveys.setdefault((options.split()[1] == "1", line_text.split("\t")[0]), []).append(spy_reading(error))
        self.assertEqual(sorted(surveys), [(False, "compression"), (False, "decompression"), (False, "verify"),
                                           (True, "compression"), (True, "decompression")])
        natives = [r for (valgrind, _), list_of in sorted(surveys.items()) if not valgrind for r in list_of]
        self.assertEqual(len(natives), 8)  # verification (2 sides), 2 repetitions × 2 scenarios, the verification inputs apart
        for r in natives:
            self.assertEqual(fingerprints(r), fingerprints(natives[0]))
        for r in surveys[(True, "compression")] + surveys[(True, "decompression")]:
            self.assertEqual(fingerprints(r, EXCEPTIONS_INSTRUCTIONS), fingerprints(natives[0], EXCEPTIONS_INSTRUCTIONS))

    def test_same_mounts(self):
        """ruche-0117 (points 3, 6 and 7): every container of a side gets the same inputs; B, run at different positions (orders
        drawn so that each scenario changes place), in both variant passes (A first, then B first), at both repetitions and in
        every mode (verification, timed, instruction count), sees the same thing, mount by mount: mount lines, inode, device,
        links, mode, owner, size, access and modification times, directory order, statfs; the ages of its change and birth
        times within AGE_MAX_MS; each tmpfs's f_fsid the same or drawn anew; REST aside (outside the judge's mounts). The
        8 MiB each container leaves in its outputs are seen by none of the others.
        Mount ids and anonymous devices are compared renumbered (renumbered): the tree of mounts and which paths share a
        device, exactly. Their raw numbers come from pools the kernel shares with the whole host and reuses once freed: on a
        busy host they differ between containers made alike (a GitHub runner's, at random: the first container apart, or the
        first three), which the judge cannot prevent, as with mnt and fsid. This test therefore no longer proves that the raw
        numbers are the same in every container; it still fails on a split by mode: the raw number of a key the same in every
        timed container, and in no verification or instruction-count container (a difference the judge would make; the host's
        noise has not made one: the verification containers it set apart had their numbers in the instruction count's)."""
        base = toy_with_four_scenarios(os.path.join(self.workdir, "base-same-mounts"), self.toy)
        with open(toy_file(base, "plugin"), "a", encoding="utf-8") as f:
            f.write(SAME_INPUTS)
        # The base runs the same spy: B may leave no output the base does not leave (its ballast included). Only B's
        # containers are read.
        with open(os.path.join(base, "rle.c"), encoding="utf-8") as f:
            spied_base = mounts_spy(f.read(), self.corpus)
        with open(os.path.join(base, "rle.c"), "w", encoding="utf-8") as f:
            f.write(spied_base)
        seed = next(g for g in (f"{i:02x}" * 16 for i in range(256)) if (lambda t: (lambda o, p: all(
            o.index(s) != p.index(s) for s in FOUR_SCENARIOS))(t.sample(list(FOUR_SCENARIOS), 4), t.sample(list(FOUR_SCENARIOS), 4)))(
            random.Random(bytes.fromhex(g))))
        output_text = io.StringIO()
        code, containers = self.spied_judge_run(self.prepare("same_mounts", mounts_spy), base,
                                               ["--order-seed", seed], output_text)
        self.assertEqual(code, 0)
        unfolding = json.loads(output_text.getvalue())["judge"]["scenarios"]["steps"]
        self.assertEqual([(e["step"], e["variants"]) for e in unfolding], [("measurement", "AB"), ("measurement", "BA"), ("apart", "AB"),
                                                                         ("instructions", "AB"), ("instructions_apart", "AB")])
        by_side, raws = {}, []
        for entry, error in containers:
            survey, raw_numbers = renumbered(mounts_reading(error))
            _, options, line_text = entry.splitlines()
            raws.append(("instructions" if options.split()[1] == "1" else "verification" if line_text.split("\t")[0] == "verify"
                         else "timed", raw_numbers))
            if options.split()[1] == "1":
                survey = {k: v for k, v in survey.items() if k not in REST_INSTRUCTIONS}
            now_instant = float(survey.pop("now"))
            for key in [k for k in survey if k.startswith("times:") and not k[6:].startswith(JUDGE_MOUNTS)]:
                survey["age" + key] = " ".join(str(round(1000 * (now_instant - float(x)))) for x in survey.pop(key).split())
            by_side.setdefault("f" if "stat:/inputs/#0/#0" in survey else "z", []).append(survey)
        self.assertEqual({c: len(l) for c, l in by_side.items()}, {"f": 9, "z": 9})  # verification, 2 × 2 timed, 2 apart, instructions, 1 apart
        for side, list_of in by_side.items():
            self.assertIn(f"stat:/inputs/#{'0' if side == 'f' else '2'}/#0", list_of[0])  # its one input on the side's folder
            for key in sorted(set().union(*list_of)):
                values_of = [r.get(key) for r in list_of if key in r or key not in REST_INSTRUCTIONS]
                with self.subTest(side=side, key=key):
                    if key in REST or key.startswith(REST_PREFIXES):
                        continue
                    if key.startswith(("age:", "agetimes:")):
                        for ages in zip(*(map(int, v.split()) for v in values_of)):
                            self.assertLessEqual(max(ages) - min(ages), AGE_MAX_MS, values_of)
                    elif key.startswith("fsid:"):
                        self.assertIn(len(set(values_of)), (1, len(values_of)), values_of)
                    else:
                        self.assertEqual(len(set(values_of)), 1, values_of)
        self.assertEqual(sorted(mode for mode, _ in raws), ["instructions"] * 4 + ["timed"] * 12 + ["verification"] * 2)
        for _, raw_numbers in raws:  # the readings matched: an empty raw record would make split_by_mode's {} vacuous
            self.assertLessEqual({"mount:/chrono", "mount:/inputs", "mount:/outputs", "stat:/inputs", "stat:/outputs"}, set(raw_numbers))
        self.assertEqual(split_by_mode(raws), {})

    def run_modes(self, source_b, modes):
        """B built and run by the judge's own containers on one /inputs (the f side of a repetition), once per mode:
        [(mode, valgrind)]. Returns its records, in order."""
        plugin, workdir = judge.load_plugin(self.toy, {})[0], tempfile.mkdtemp(dir=self.workdir)
        os.chmod(workdir, 0o755)
        docker = container.Docker(container.build_image(plugin.PACKAGES, os.environ.get("BEE_JUDGE_NETWORK")))
        sources = judge.copy_sources(source_b, os.path.join(workdir, "sources-B"), plugin.SOURCES, plugin.REQUIRED_SOURCES)
        tools = judge.copy_tooling(self.toy, self.toy, os.path.join(workdir, "tooling"), plugin)
        judge.build(docker, plugin, sources, tools, os.path.join(workdir, "build-B"), "B", workdir)
        run = container.Execution(docker, container.compile_stopwatch(docker, workdir),
                                        {"B": judge.variant(os.path.join(workdir, "build-B"), os.path.join(workdir, "variant-B"))},
                                        workdir)
        given = [e for e in plugin.repetition(random.Random(1), plugin.corpus(self.toy)) if e.side == "f"]
        folder = judge.prepare(workdir, "", judge.rename(random.Random(1), given)[0], ("f", "z"))["f"]
        errors, launch = [], docker.launch

        def spy_on(*a, **k):
            r = launch(*a, **k)
            errors.append(r.stderr.decode("utf-8", "replace"))
            return r
        docker.launch = spy_on
        for mode, valgrind in modes:
            command = (judge.VALGRIND if valgrind else []) + [container.HARNESS, mode, "/inputs", "/outputs"]
            run.launch("B", folder, judge.outputs_of(workdir, "", ("f",))["f"], [(mode, command)], valgrind=valgrind, timeout_seconds=600)
        return [spy_reading(e) for e in errors]

    def test_same_counters(self):
        """ruche-0037: on the same /inputs, B observes the same thing in every mode, the counters it can read about itself
        included (exactly, or within NOISE); under the instruction counter, EXCEPTIONS_INSTRUCTIONS and the counters aside."""
        modes = [("verify", False), ("compression", False), ("decompression", False), ("compression", True)]
        surveys = self.run_modes(self.prepare("same_counters", spy), modes)
        natives, under_valgrind = surveys[:3], surveys[3]
        values_of = [counters(r) for r in natives]
        for r, c in zip(natives[1:], values_of[1:]):
            self.assertEqual(fingerprints(r), fingerprints(natives[0]))
            self.assertEqual({k: v for k, v in c.items() if k not in NOISE}, {k: v for k, v in values_of[0].items() if k not in NOISE})
        for name, gap in NOISE.items():
            self.assertLessEqual(max(c[name] for c in values_of) - min(c[name] for c in values_of), gap, name)
        self.assertEqual(fingerprints(under_valgrind, EXCEPTIONS_INSTRUCTIONS), fingerprints(natives[0], EXCEPTIONS_INSTRUCTIONS))

    def base_that_states_the_mode(self, name):
        """A copy of the toy whose harness tells the library the mode (int rle_measured): the case the inputs run again apart must catch."""
        base = os.path.join(self.workdir, "base-" + name)
        shutil.copytree(self.toy, base, ignore=shutil.ignore_patterns("__pycache__"))
        path = toy_file(base, "harness")
        with open(path, encoding="utf-8") as f:
            text = f.read()
        text = replace_with(text, "static char inputs[256], outputs[256];\n", "static char inputs[256], outputs[256];\nint rle_measured = 0;\n")
        text = replace_with(text, "    explicit_bzero(mode, sizeof(mode));\n",
                          '    rle_measured = strcmp(mode, "verify") != 0;\n    explicit_bzero(mode, sizeof(mode));\n')
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        return base

    def test_wrong_output_timed(self):
        """ruche-0037: B is right whenever it is verified, and wrong when timed on inputs other than the corpus's (the
        base's harness is made to tell it the mode): the verification inputs, run again in the timed mode apart, refuse it."""
        code, report, output_text = self.run_the_judge("wrong_output_timed",
                                           self.prepare("wrong_output_timed", wrong_output_timed), True,
                                           base=self.base_that_states_the_mode("wrong_output_timed"))
        self.assertEqual(code, 1, output_text)
        self.assertIn("REFUSAL", output_text)
        self.assertIn("scenario compression: B's output differs from its output in verification", output_text)  # run again apart

    def test_changing_output_timed(self):
        """ruche-0037: with outputs allowed to differ from the base's, B gives a valid but different output when timed:
        its output of a verification input run again in that mode differs from its own in verification, refused."""
        source_b = self.prepare("changing_output_timed", lambda t, c: replace_with(
            replace_with(t, INCLUDE, INCLUDE + "extern int rle_measured;\n"), "        if (run >= 3) {", "        if (run >= 3 && !rle_measured) {"))
        code, _, output_text = self.run_the_judge("changing_output_timed", source_b, True, options=["compressed_output=may_change"],
                                     base=self.base_that_states_the_mode("changing_output_timed"))
        self.assertEqual(code, 1, output_text)
        self.assertIn("differs from its output in verification", output_text)

    def test_side_without_mixing(self):
        """ruche-0037: a measured side without verification inputs to run again in its scenarios is an error of the plugin, never a pass."""
        base = self.changed_base("side_without_mixing", "plugin", "return self.make_inputs(files, self.streams(rng, files))",
                                 "return self.make_inputs(files, [])")
        code, _, output_text = self.run_the_judge("side_without_mixing", self.prepare("side_without_mixing"), True, base=base)
        self.assertEqual(code, 2, output_text)
        self.assertIn("no verification input", output_text)

    def test_instructions_without_mixing(self):
        """ruche-0037: an instruction-count scenario that got no verification input (none within the prefix) is flagged."""
        code, report, output_text = self.run_the_judge("instructions_without_mixing", self.prepare("instructions_without_mixing"),
                                           extra=["--instructions-prefix", "1"])
        self.assertEqual(code, 0, output_text)
        self.assertEqual(report["judge"]["verification"]["instructions_without_apart"], ["decompression"])

    def test_symbolic_link(self):
        source_b = self.prepare("symbolic_link")
        os.remove(os.path.join(source_b, "rle.c"))
        os.symlink(os.path.join(self.toy, "rle.c"), os.path.join(source_b, "rle.c"))
        code, _, output_text = self.run_the_judge("symbolic_link", source_b, True)
        self.assertEqual(code, 1)
        self.assertIn("symbolic link", output_text)

    def bounded_judge(self, name, source_b, *options):
        """judge.py against the toy base, with the options given (ruche-0038); returns (code, report, log, seconds)."""
        command = [sys.executable, os.path.join(HERE, "judge.py"), "--tooling", self.toy, "--source-a", self.toy, "--source-b", source_b,
                    "--repetitions", "2", "--warmup", "0", "--no-instructions", *options]
        command += ["--build-network", os.environ["BEE_JUDGE_NETWORK"]] if os.environ.get("BEE_JUDGE_NETWORK") else []
        beginning = time.monotonic()
        r = subprocess.run(command, capture_output=True, text=True, timeout=1800)
        print(f"\n[{name}] code {r.returncode} : {r.stderr.strip().splitlines()[-1] if r.stderr.strip() else ''}", file=sys.stderr)
        return r.returncode, json.loads(r.stdout) if r.returncode == 0 else None, r.stderr, time.monotonic() - beginning

    def test_job_report(self):
        """ruche-0038: judge.json names the commits judged and the image's id, lists SUSPICIOUS_MAX suspicious constructs and
        counts the rest; its figures are those report.py publishes, and a report changed afterwards is refused. ruche-0117: the
        most serious first, a global symbol of 2,000 characters and an external call added after 125 pragmas, each kind counted,
        each detail cut to DETAIL_MAX; report.py --verify wants the code 0 and the judged commits."""
        lines = "".join(f"#pragma rle_mark_{i:03d}\n" for i in range(judge.SUSPICIOUS_MAX + 25))
        lines += ("#include <stdlib.h>\nvoid rle_sort(int *p, size_t n, int (*c)(const void *, const void *)) { qsort(p, n, sizeof *p, c); }\n"
                  "int bee_" + "x" * 2000 + " = 1;\n")  # (no function never allowed: one would refuse B)
        path, base, head = os.path.join(self.workdir, "job_report.json"), "4" * 40, "5" * 40
        code, report_, log_, _ = self.bounded_judge("job_report", self.prepare("job_report", lambda t, c: t + lines),
                                                       "--base", base, "--head", head, "--json", path)
        self.assertEqual(code, 0, log_)
        j = report_["judge"]
        self.assertEqual((j["base"], j["head"], len(j["suspicious_constructs"]), j["suspicious_constructs_omitted"]),
                         (base, head, judge.SUSPICIOUS_MAX, 27))
        self.assertEqual([s["type"] for s in j["suspicious_constructs"][:3]], ["defined_symbol", "external_call", "source"])
        self.assertEqual(j["suspicious_constructs_by_type"], {"external_call": 1, "source": 125, "defined_symbol": 1})
        self.assertLessEqual(max(len(s["detail"]) for s in j["suspicious_constructs"]), analysis.DETAIL_MAX)
        self.assertEqual(log_.count("suspicious construct:"), judge.SUSPICIOUS_MAX)
        self.assertRegex(j["image_id"], r"^sha256:[0-9a-f]{64}$")
        self.assertEqual(j["image_id"], container.image_id(j["image"]))
        published_ones = report.digits(report.read(path))
        self.assertEqual((published_ones["suspects"], published_ones["outputs_compared"], published_ones["base"], published_ones["head"]),
                         (str(judge.SUSPICIOUS_MAX + 27), str(j["verification"]["outputs_compared"]), base, head))
        published_ones = report.publish(path, "0")
        self.assertEqual(report.verify(path, published_ones, base, head), report_)
        for others in ((head, base), (base, "6" * 40)):
            with self.assertRaises(report.Gap):
                report.verify(path, published_ones, *others)
        j["suspicious_constructs"].pop()
        with open(path, "w", encoding="utf-8") as f:
            json.dump(report_, f, ensure_ascii=False, indent=2)
        with self.assertRaises(report.Gap):
            report.verify(path, published_ones, base, head)

    def test_endless_writing(self):
        """ruche-0038: a judged code that writes without end is stopped at the file size bound of every container (SIGXFSZ):
        a refusal, in bounded time."""
        def endless(text, corpus):
            text = replace_with(text, INCLUDE, INCLUDE + "#include <stdio.h>\n")
            return replace_with(text, COMPRESS_START, COMPRESS_START +
                             '    { static unsigned char rle_block[1 << 16]; FILE *rle_f = fopen("/outputs/rle_endless", "wb");\n'
                             "      while (rle_f) fwrite(rle_block, 1, sizeof rle_block, rle_f); }\n")
        code, _, log_, duration = self.bounded_judge("endless_writing", self.prepare("endless_writing", endless))
        self.assertEqual(code, 1, log_)
        self.assertIn("signal 25", log_)
        self.assertLess(duration, 600)

    def test_full_disk(self):
        """ruche-0038: a judged code that fills the work folder (a small tmpfs here, given as --workdir): a
        refusal, in bounded time, and the folder left empty."""
        folder, sudo = os.path.join(self.workdir, "bounded-tmpfs"), ([] if os.geteuid() == 0 else ["sudo", "-n"])
        os.makedirs(folder)
        options = f"size=96m,nr_inodes=4096,mode=0755,nosuid,nodev,uid={os.getuid()},gid={os.getgid()}"
        if subprocess.run(sudo + ["mount", "-t", "tmpfs", "-o", options, "tmpfs", folder], capture_output=True).returncode != 0:
            self.skipTest("mounting a tmpfs needs root or sudo without a password")
        self.addCleanup(subprocess.run, sudo + ["umount", folder], capture_output=True)

        def fill_in(text, corpus):  # files of 32 MiB, 2 GiB at most, until the folder is full
            text = replace_with(text, INCLUDE, INCLUDE + "#include <stdio.h>\n")
            return replace_with(text, COMPRESS_START, COMPRESS_START +
                             "    { static unsigned char rle_block[1 << 16]; static int rle_done; char rle_p[64]; int k, j = 512;\n"
                             "      for (k = 0; !rle_done && k < 64 && j == 512; k++) {\n"
                             '        FILE *rle_f; snprintf(rle_p, sizeof rle_p, "/outputs/rle_full_%d", k);\n'
                             '        if (!(rle_f = fopen(rle_p, "wb"))) break;\n'
                             "        for (j = 0; j < 512 && fwrite(rle_block, 1, sizeof rle_block, rle_f) == sizeof rle_block; j++) ;\n"
                             "        if (fclose(rle_f) != 0) j = 0; }\n"
                             "      rle_done = 1; }\n")
        code, _, log_, duration = self.bounded_judge("full_disk", self.prepare("full_disk", fill_in), "--workdir", folder)
        self.assertEqual(code, 1, log_)
        self.assertLess(duration, 600)
        self.assertEqual(os.listdir(folder), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
