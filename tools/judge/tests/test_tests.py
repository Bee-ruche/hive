#!/usr/bin/env python3
"""Tests of Bee's judge of the tests kind, data level (tools/judge/tests/tests.py, docs/tests-judge.md).

  python3 tools/judge/tests/test_tests.py                        the reading, the mutants, and whole judgements on the toy
                                                             project (tools/judge/tests/tests_toy/) with the kind's own commands
                                                             run here, without Docker (gcc and gcov needed: skipped without)
  BEE_JUDGE_INTEGRATION=1 python3 tools/judge/tests/test_tests.py + whole judgements in the judge's containers (Docker, and root
                                                             or sudo -n for the bounded folders)

What the cases here hold is data: the toy's driver reads it. Nothing of a candidate's is built or run.
"""

import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))  # (the judges' folder: reading)
sys.path.insert(0, str(HERE))  # (this kind's folder first: its module tests.py, not the folder tools/judge/tests)

import tests  # noqa: E402
from reading import JudgeError, Refusal  # noqa: E402

TOY = HERE / "tests_toy"
MANIFEST = json.loads((TOY / "bee/tests/project.json").read_text())
COMPILERS = bool(shutil.which("gcc") and shutil.which("gcov"))
CONTAINERS = os.environ.get("BEE_JUDGE_INTEGRATION") == "1" and shutil.which("docker")


def case(given, answer, status=0):
    return tests.frame_case(given.encode(), status, answer.encode())


def launch_here(steps, command, mounts, pids, seconds, blame, what, play=False):
    """The kind's command run on this machine, without a container: each folder named by its mount point in the command
    is the host's folder (the tests' stand-in for container.Docker, the commands and the verdicts unchanged)."""
    if os.geteuid() == 0:  # (a read-only mount: as the play container sees it, no folder of it written by a run)
        for host, _, read_only in mounts:
            if read_only:
                os.chmod(host, 0o755)
    def mapped(word):
        for host, target, _ in mounts:
            if word == target or word.startswith(target + "/"):
                return host + word[len(target):]
        return word
    try:
        ran = subprocess.run([mapped(word) for word in command], capture_output=True, timeout=seconds + tests.OVERHEAD)
    except subprocess.TimeoutExpired:
        raise blame(f"{what}: stopped at its time bound ({seconds} s)") from None
    if ran.returncode != 0:
        raise blame(f"{what}: exit status {ran.returncode}. " + ran.stderr.decode("utf-8", "replace")[-600:])
    return ran


class TestTheCaseFile(unittest.TestCase):
    """A case file has one form alone, byte for byte."""

    def test_the_one_form_is_read(self):
        self.assertEqual(tests.parse_case(case("1+2", "3\n"), MANIFEST, Refusal, "c"), (b"1+2", 0, b"3\n"))
        self.assertEqual(tests.parse_case(b"input 0\n\nanswer 7 0\n\n", MANIFEST, Refusal, "c"), (b"", 7, b""))
        binary = bytes(range(256))
        self.assertEqual(tests.parse_case(tests.frame_case(binary, 0, binary[::-1]), MANIFEST, Refusal, "c"), (binary, 0, binary[::-1]))

    def test_any_other_form_is_refused(self):
        good = case("1+2", "3\n")
        for name, data in (("a leading zero", good.replace(b"input 3", b"input 03")),
                           ("a length too short", good.replace(b"input 3", b"input 2")),
                           ("a length too long", good.replace(b"input 3", b"input 4")),
                           ("a byte after", good + b"x"),
                           ("no final line feed", good[:-1]),
                           ("a status of the kind's", case("1+2", "3\n", 64)),
                           ("a space more", good.replace(b"answer 0", b"answer  0")),
                           ("CR LF", good.replace(b"\n", b"\r\n")),
                           ("an answer too long", case("1", "x" * (MANIFEST["answer_bytes"] + 1))),
                           ("a file too long", case("1" * MANIFEST["case_bytes"], "1\n")),
                           ("empty", b"")):
            with self.subTest(name), self.assertRaises(Refusal):
                tests.parse_case(data, MANIFEST, Refusal, "c")

    def test_the_task_names_one_case_file(self):
        self.assertEqual(tests.case_of(["cases/new-1.case"], MANIFEST), "cases/new-1.case")
        for files in ([], ["cases/a.case", "cases/b.case"], ["cases/A.case"], ["lib/calc.c"], ["cases/a.txt"], ["cases/x/a.case"],
                      ["cases/.case"]):
            with self.subTest(files), self.assertRaises(JudgeError):
                tests.case_of(files, MANIFEST)


class TestTheManifest(unittest.TestCase):

    def test_the_toys_manifest_is_read(self):
        self.assertEqual(tests.check_manifest(MANIFEST)["library"], ["lib/calc.c"])

    def test_a_manifest_out_of_its_shape_is_the_projects_failure(self):
        for name, change in (("a field more", {"extra": 1}), ("a number above its cap", {"jobs": 64}),
                             ("cases under bee", {"cases": "bee/cases"}), ("cases in the library", {"cases": "lib"}),
                             ("a library that is no C file", {"library": ["lib/calc.h"]}), ("a standard unknown", {"std": "c++17"}),
                             ("a path that climbs", {"driver": ["../driver.c"]}), ("the same file twice", {"driver": ["lib/calc.c"]})):
            with self.subTest(name), self.assertRaises(JudgeError):
                tests.check_manifest({**MANIFEST, **change})

    def test_no_mount_point_hides_a_folder_of_the_image(self):
        """Each folder the kind gives a container is at a point of its own, never over the image's /bin, /usr, /tmp..."""
        import re
        targets = set(re.findall(r', "/([a-z]+)", (?:True|False)\)', (HERE / "tests.py").read_text(encoding="utf-8")))
        self.assertEqual(targets, {"src", "plan", "kind", "out", "built", "cases", "work", "results"})
        system = {"bin", "boot", "dev", "etc", "home", "lib", "lib32", "lib64", "libx32", "media", "mnt", "opt", "proc", "root",
                  "run", "sbin", "srv", "sys", "tmp", "usr", "var"}
        self.assertEqual(targets & system, set())

    def test_the_budget_counts_three_containers(self):
        self.assertEqual(tests.budget(MANIFEST), 300 + 2 * 600 + 3 * tests.OVERHEAD)


class TestTheMutants(unittest.TestCase):
    """The mutants are made from the library's code alone: never in a comment, a literal or a preprocessing line."""

    def test_only_code_is_mutated(self):
        text = (b'#include "a.h"\n#define TWO (1 + 1)\n/* a < b */\n// c == d\n'
                b'int f(int a, int *p) { const char *s = "x < y"; char c = \'<\'; return a < 2 && *p + s[0] != c; }\n')
        made = tests.mutants([("f.c", text)])
        changed = sorted({(text[offset:offset + length].decode(), line) for _, offset, length, _, line in made})
        self.assertEqual(changed, [("!=", 5), ("&&", 5), ("+", 5), ("0", 5), ("2", 5), ("<", 5)])
        self.assertEqual(sorted(choice for _, offset, _, choice, _ in made if text[offset:offset + 1] == b"2"), ["1", "3"])

    def test_a_pointers_star_is_no_product(self):
        made = tests.mutants([("f.c", b"int g(char *p, int **q) { return *p * **q; }\n")])
        self.assertEqual([choice for *_, choice, _ in made], ["/"])

    def test_the_toys_mutants_are_the_same_every_time(self):
        data = (TOY / "lib/calc.c").read_bytes()
        self.assertEqual(tests.mutants([("lib/calc.c", data)]), tests.mutants([("lib/calc.c", data)]))
        self.assertGreater(len(tests.mutants([("lib/calc.c", data)])), 100)

    def test_a_comment_that_never_ends_is_the_projects(self):
        with self.assertRaises(JudgeError):
            tests.mutants([("f.c", b"int x; /* no end\n")])


class TestTheTree(unittest.TestCase):
    """A candidate's tree is the tip's and one new case file, nothing else."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.tip, self.candidate = self.tmp / "tip", self.tmp / "candidate"
        shutil.copytree(TOY, self.tip)
        shutil.copytree(TOY, self.candidate)

    def test_one_new_file_passes(self):
        (self.candidate / "cases/new.case").write_bytes(case("5", "5\n"))
        tests.only_the_case_is_new(str(self.tip), str(self.candidate), "cases/new.case")

    def test_a_new_folder_for_the_first_case_passes(self):
        shutil.rmtree(self.tip / "cases")
        shutil.rmtree(self.candidate / "cases")
        (self.candidate / "cases").mkdir()
        (self.candidate / "cases/new.case").write_bytes(case("5", "5\n"))
        tests.only_the_case_is_new(str(self.tip), str(self.candidate), "cases/new.case")

    def test_anything_else_is_refused(self):
        def changed(how):
            shutil.rmtree(self.candidate)
            shutil.copytree(TOY, self.candidate)
            (self.candidate / "cases/new.case").write_bytes(case("5", "5\n"))
            how()
        for name, how in (("the library changed", lambda: (self.candidate / "lib/calc.c").write_bytes(b"int x;\n")),
                          ("a tip's case changed", lambda: (self.candidate / "cases/add.case").write_bytes(case("1+2", "4\n"))),
                          ("a tip's case removed", lambda: (self.candidate / "cases/add.case").unlink()),
                          ("a second case", lambda: (self.candidate / "cases/other.case").write_bytes(case("6", "6\n"))),
                          ("the driver changed", lambda: (self.candidate / "bee/tests/driver.c").write_bytes(b"int main(void){return 0;}\n")),
                          ("the case is a link", lambda: ((self.candidate / "cases/new.case").unlink(),
                                                          os.symlink("add.case", self.candidate / "cases/new.case"))),
                          ("the case is a folder", lambda: ((self.candidate / "cases/new.case").unlink(),
                                                            (self.candidate / "cases/new.case").mkdir()))):
            with self.subTest(name):
                changed(how)
                with self.assertRaises(Refusal):
                    tests.only_the_case_is_new(str(self.tip), str(self.candidate), "cases/new.case")

    def test_a_case_the_tip_holds_already_is_refused(self):
        with self.assertRaises(Refusal):
            tests.only_the_case_is_new(str(self.tip), str(self.candidate), "cases/add.case")

    def test_the_tips_folder_of_cases_holds_other_entries_left_alone(self):
        """A .gitkeep, a README, a folder of notes, a name in capitals: no case, left alone. A <name>.case that is no
        plain file, or not in a case file's form, is the project's failure."""
        (self.tip / "cases/.gitkeep").write_text("")
        (self.tip / "cases/README").write_text("cases\n")
        (self.tip / "cases/Upper.case").write_text("not read\n")
        (self.tip / "cases/notes").mkdir()
        self.assertEqual([name for name, *_ in tests.tip_cases(str(self.tip), MANIFEST)], ["add", "divide", "nested"])
        (self.tip / "cases/folder.case").mkdir()
        with self.assertRaises(JudgeError):
            tests.tip_cases(str(self.tip), MANIFEST)
        (self.tip / "cases/folder.case").rmdir()
        (self.tip / "cases/broken.case").write_text("input 9\n1\n")
        with self.assertRaises(JudgeError):
            tests.tip_cases(str(self.tip), MANIFEST)

    def test_two_tip_cases_of_one_input_are_the_projects(self):
        (self.tip / "cases/again.case").write_bytes(case("1+2", "3\n"))
        with self.assertRaises(JudgeError):
            tests.tip_cases(str(self.tip), MANIFEST)


class TestTheCoverage(unittest.TestCase):

    def test_gcovs_report_is_read_by_function(self):
        report = {"files": [{"file": "lib/a.c", "lines": [
            {"line_number": 3, "function_name": "f", "count": 2, "branches": [{"count": 1}, {"count": 0}]},
            {"line_number": 4, "function_name": "f", "count": 0, "branches": []},
            {"line_number": 9, "function_name": "g", "count": 1, "branches": [{"count": 0}, {"count": 3}]}]},
            {"file": "lib/a.h", "lines": [{"line_number": 1, "function_name": "h", "count": 1, "branches": []}]}]}
        lines, branches = tests.coverage(json.dumps(report).encode(), "lib/a.c")
        self.assertEqual(lines, {("lib/a.c", "f", 3), ("lib/a.c", "g", 9)})
        self.assertEqual(branches, {("lib/a.c", "f", 3, 0), ("lib/a.c", "g", 9, 1)})
        tip = ({("lib/a.c", "f", 3)}, {("lib/a.c", "f", 3, 0)})
        new = ({("lib/a.c", "f", 3), ("lib/a.c", "f", 4), ("lib/a.c", "g", 9)}, {("lib/a.c", "g", 9, 1), ("lib/a.c", "g", 9, 0)})
        self.assertEqual(tests.gains(tip, new), {"lib/a.c:f": (1, 0), "lib/a.c:g": (1, 2)})

    def test_a_report_out_of_shape_is_a_failure_to_judge(self):
        for data in (b"{", b"[]", b'{"files": [{"file": "lib/a.c", "lines": [{"count": 1}]}]}'):
            with self.subTest(data), self.assertRaises(JudgeError):
                tests.coverage(data, "lib/a.c")


class TestThePlayContainers(unittest.TestCase):
    """What a play container is given: the judges' isolation, root, and SETUID and SETGID alone."""

    def test_the_isolation_is_the_judges_with_two_capabilities(self):
        import container
        isolation = tests.play_isolation(container.ISOLATION)
        self.assertEqual(isolation[isolation.index("--user") + 1], "0:0")
        at = isolation.index("--cap-drop")
        self.assertEqual(isolation[at:at + 6], ["--cap-drop", "ALL", "--cap-add", "SETUID", "--cap-add", "SETGID"])
        self.assertEqual([word for word in isolation if word not in ("0:0", "--cap-add", "SETUID", "SETGID")],
                         [word for word in container.ISOLATION if word != "65534:65534"], "nothing else of it changed")
        for changed in (["--user", "1000:1000", "--cap-drop", "ALL"], ["--user", "65534:65534", "--cap-drop", "NET_RAW"],
                        ["--user", "65534:65534", "--cap-drop", "ALL", "--cap-add", "SYS_ADMIN"], ["--cap-drop", "ALL"]):
            with self.subTest(changed), self.assertRaises(JudgeError):
                tests.play_isolation(changed)

    def test_the_library_ended_by_the_machine_on_either_run_is_never_the_cases_doing(self):
        """The clock, the memory bound, a kill the runner did not send or a run that could not be set up, on the library's
        first run or its second: a failure to judge on the candidate's case, the tip's fault on a tip's case; never a
        refusal. Two ends, or two answers, of runs that both ended as a driver does: the case refused, or the tip at fault."""
        def ran(how, again, same=True):
            return tests.Played(how, again, same, b"3\n", None, False)
        for how, again in (("clock", "exit:0"), ("exit:0", "clock"), ("exit:0", "oom"), ("oom", "oom"), ("exit:0", "killed"),
                           ("setup", "exit:0"), ("exit:0", "setup")):
            with self.subTest((how, again)):
                with self.assertRaises(JudgeError) as caught:
                    tests.library_ran(ran(how, again), JudgeError, Refusal, "cases/x.case")
                self.assertNotIsInstance(caught.exception, tests.TipFault)
                with self.assertRaises(tests.TipFault):
                    tests.library_ran(ran(how, again), tests.TipFault, tests.TipFault, "the tip's case x")
        for played in (ran("exit:0", "exit:1"), ran("exit:0", "exit:0", same=False), ran("exit:0", "signal:11")):
            with self.subTest(played), self.assertRaises(Refusal):
                tests.library_ran(played, JudgeError, Refusal, "cases/x.case")
        tests.library_ran(ran("exit:0", "exit:0"), JudgeError, Refusal, "cases/x.case")

    def test_a_mutant_run_that_could_not_be_set_up_is_the_machines(self):
        outcomes = {0: ("none", None, None), 1: ("kill", 0, "exit:0"), 2: ("clock", 0, None)}
        tests.no_setup(outcomes, JudgeError, "the candidate's case")
        for blame in (JudgeError, tests.TipFault):
            with self.subTest(blame), self.assertRaises(blame):
                tests.no_setup({**outcomes, 3: ("setup", 0, None)}, blame, "a case")
        said = tests.OUTCOME.fullmatch("setup 3 0")
        self.assertEqual((said.group(5), said.group(6)), ("setup", "3"))
        self.assertIsNone(tests.OUTCOME.fullmatch("kill 3 0 setup"), "a kill is never one by a run that could not be set up")
        self.assertIsNone(tests.OUTCOME.fullmatch("kill 3 0 clock"))

    def test_the_results_folder_holds_every_answer(self):
        manifest = {**MANIFEST, "answer_bytes": 1 << 20}
        self.assertGreaterEqual(tests.results_megabytes(manifest, 1000, 0) << 20, 1000 * ((1 << 20) + 1024))
        self.assertGreaterEqual(tests.results_megabytes(MANIFEST, 0, 50000) << 20, 50000 * 40 + tests.COVERAGE_BYTES)
        self.assertGreaterEqual(tests.results_files({**MANIFEST, "cases_most": 20000}, 20000), 3 * 20000 + 2 * MANIFEST["jobs"] + 1,
                                "three files a case, and the shards' own, whatever the number of cases")


@unittest.skipUnless(COMPILERS, "gcc is needed to build the runner")
class TestTheRunner(unittest.TestCase):
    """The kind's runner (tests_run.c) says how a run ended from what it saw: no exit status reads as the step budget,
    the clock, the memory bound or a run that could not be set up; and it leaves nothing of the run's user behind."""

    PROGRAMS = r'''#include <fcntl.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
int main(void)
{
    char what[64] = {0}, path[512];
    if (!fgets(what, sizeof what, stdin))
        return 1;
    if (!strncmp(what, "exit", 4)) return atoi(what + 5);
    if (!strncmp(what, "mark", 4)) { (void)!write(3, "S", 1); _exit(99); }
    if (!strncmp(what, "sleep", 5)) { if (fork() == 0) sleep(60); sleep(60); }
    if (!strncmp(what, "quiet", 5)) { fclose(stdout); for (;;) pause(); }
    if (!strncmp(what, "drip", 4)) { for (;;) { putchar('.'); fflush(stdout); usleep(100000); } }
    if (!strncmp(what, "segv", 4)) raise(SIGSEGV);
    if (!strncmp(what, "kill9", 5)) raise(SIGKILL);
    if (!strncmp(what, "big", 3)) { for (;;) fputs("0123456789", stdout); }
    if (!strncmp(what, "file", 4)) { FILE *f = tmpfile(); for (int i = 0; i < 100000; i++) fputs("0123456789", f); fclose(f); return 0; }
    if (!strncmp(what, "env", 3)) { printf("%s", getenv("ONLY") ? getenv("ONLY") : "-"); return getenv("PATH") != NULL; }
    if (!strncmp(what, "leave", 5)) {
        /* a child of its own session, out of its group, that outlives it; files in TMPDIR and /tmp */
        snprintf(path, sizeof path, "%s/left", getenv("TMPDIR") ? getenv("TMPDIR") : "/nowhere");
        close(open(path, O_WRONLY | O_CREAT, 0600));
        snprintf(path, sizeof path, "/tmp/left-by-%d", (int)getuid());
        close(open(path, O_WRONLY | O_CREAT, 0600));
        if (fork() == 0) { setsid(); if (fork() == 0) { close(1); sleep(60); } _exit(0); }
        printf("left");
        return 0;
    }
    printf("%s", what);
    return 0;
}
'''

    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp())
        os.chmod(cls.tmp, 0o755)
        cls.runner = cls.tmp / "runner"
        subprocess.run(["gcc", "-O2", "-Wall", "-o", str(cls.runner), str(HERE / "tests_run.c")], check=True)
        (cls.tmp / "programs.c").write_text(cls.PROGRAMS)
        cls.program = cls.tmp / "program"
        subprocess.run(["gcc", "-o", str(cls.program), str(cls.tmp / "programs.c")], check=True)
        cls.scratch = cls.tmp / "scratch"
        cls.scratch.mkdir()
        os.chmod(cls.scratch, 0o777)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def call(self, given, seconds=5, program=None, uid="61000", *extra, **named):
        (self.tmp / "in").write_text(given)
        return subprocess.run([str(self.runner), uid, str(seconds), "4096", str(256 << 20), str(self.tmp / "in"), str(self.tmp / "out"),
                               str(self.scratch), str(program or self.program), *extra], capture_output=True, text=True, timeout=90, **named)

    def ran(self, given, seconds=5, *extra):
        said = self.call(given, seconds, None, "61000", *extra)
        self.assertEqual(said.returncode, 0, said.stderr)
        return said.stdout.strip(), (self.tmp / "out").read_bytes()

    def test_each_end_said_from_what_the_runner_saw(self):
        self.assertEqual(self.ran("hello\n"), ("exit:0", b"hello\n"))
        for status in (3, 99, 124, 126, 127, 137):
            self.assertEqual(self.ran(f"exit {status}\n")[0], f"exit:{status}", "a status is a status, whatever its value")
        self.assertEqual(self.ran("mark\n")[0], "steps")
        self.assertEqual(self.ran("segv\n")[0], "signal:11")
        self.assertEqual(self.ran("kill9\n")[0], "killed", "a SIGKILL the runner did not send is no answer (nor an oom it cannot see)")
        self.assertEqual(self.ran("big\n"), ("long", b"0123456789" * 409 + b"012345"), "past its answer's bound: ended, its bound kept")
        self.assertEqual(self.ran("file\n")[0], "exit:0", "a file it writes itself (gcov's counters) is not an answer")
        self.assertEqual(self.ran("env\n", 5, "ONLY=given"), ("exit:0", b"given"), "no environment but the one given")

    def test_a_run_that_cannot_be_set_up_says_so(self):
        """No program there, an input that cannot be read: « setup », never an exit status a program could give."""
        said = self.call("x\n", 5, self.tmp / "no-such-program")
        self.assertEqual((said.returncode, said.stdout.strip()), (0, "setup"), said.stderr)
        said = subprocess.run([str(self.runner), "61000", "5", "4096", "0", str(self.tmp / "no-input"), str(self.tmp / "out"), str(self.scratch),
                               str(self.program)], capture_output=True, text=True, timeout=60)
        self.assertEqual((said.returncode, said.stdout.strip()), (0, "setup"), said.stderr)

    def test_the_arguments_after_two_dashes_reach_the_program_unchanged(self):
        """The play runs the kind's tools through the runner, their arguments after « -- »: each reaches the program as it
        is given (one that begins with a dash, one with a space, a second « -- », one with an « = »), after its own path,
        and none of them is taken for the environment, which the NAME=VALUE before « -- » alone make. Without « -- », the
        program is given no argument (a built program's case)."""
        (self.tmp / "args.c").write_text(
            "#include <stdio.h>\n#include <stdlib.h>\n"
            "int main(int argc, char **argv) {\n"
            "    for (int i = 0; i < argc; i++) { fputs(argv[i], stdout); putchar(0); }\n"
            "    printf(\"ONLY=%s\", getenv(\"ONLY\") ? getenv(\"ONLY\") : \"-\"); putchar(0);\n"
            "    printf(\"X=%s\", getenv(\"X\") ? getenv(\"X\") : \"-\"); putchar(0);\n"
            "    return 0;\n}\n")
        program = self.tmp / "args"
        subprocess.run(["gcc", "-o", str(program), str(self.tmp / "args.c")], check=True)
        given = ["-n", "-", "two words", "--", "X=1", "--ONLY=no", ""]
        said = self.call("", 5, program, "61000", "ONLY=given", "--", *given)
        self.assertEqual((said.returncode, said.stdout.strip()), (0, "exit:0"), said.stderr)
        self.assertEqual((self.tmp / "out").read_bytes().split(b"\0")[:-1],
                         [str(program).encode(), *(word.encode() for word in given), b"ONLY=given", b"X=-"])
        said = self.call("", 5, program, "61000", "ONLY=given")
        self.assertEqual((said.returncode, said.stdout.strip()), (0, "exit:0"), said.stderr)
        self.assertEqual((self.tmp / "out").read_bytes().split(b"\0")[:-1], [str(program).encode(), b"ONLY=given", b"X=-"])

    def test_the_containers_own_hard_limits_are_kept(self):
        """The judges' containers give a hard bound of 256 MB on a file (container.Docker.BOUNDS): the runner keeps to it."""
        import resource
        said = self.call("hello\n", preexec_fn=lambda: resource.setrlimit(resource.RLIMIT_FSIZE, (256 << 20, 256 << 20)))
        self.assertEqual((said.returncode, said.stdout.strip()), (0, "exit:0"), said.stderr)

    def test_the_clock_ends_the_run_whatever_it_does(self):
        """The clock is a deadline the runner keeps itself: a run that sleeps, that closed its answer and waits, or that
        writes a little now and then, ends at it; and what it started ends with it."""
        for given in ("sleep\n", "quiet\n", "drip\n"):
            with self.subTest(given):
                start = time.monotonic()
                self.assertEqual(self.ran(given, 1)[0], "clock")
                self.assertLess(time.monotonic() - start, 20)

    @unittest.skipUnless(os.geteuid() == 0, "as root alone does the runner give a run its own user")
    def test_as_root_a_run_is_its_own_user(self):
        (self.tmp / "who.c").write_text("#include <stdio.h>\n#include <unistd.h>\nint main(void) { printf(\"%d %d %d\", (int)getuid(), (int)geteuid(), (int)getgid()); return 0; }\n")
        subprocess.run(["gcc", "-o", str(self.tmp / "who"), str(self.tmp / "who.c")], check=True)
        said = self.call("", 5, self.tmp / "who", "61003")
        self.assertEqual((said.stdout.strip(), (self.tmp / "out").read_text()), ("exit:0", "61003 61003 61003"))

    @unittest.skipUnless(os.geteuid() == 0, "as root alone does the runner give a run its own user")
    def test_as_root_nothing_of_the_run_is_left(self):
        """A run that leaves a process out of its group and session, and files in its TMPDIR and /tmp: when it ends, no
        process of its user is left, not even a zombie, and neither file; a process of the user alive before a run fails
        the runner (status 3), as a sweep that cannot end one would."""
        self.assertEqual(self.ran("leave\n"), ("exit:0", b"left"))
        alive = subprocess.run(["sh", "-c", "grep -l '^Uid:[[:space:]]*61000[[:space:]]' /proc/[0-9]*/status 2>/dev/null || true"],
                               capture_output=True, text=True).stdout.split()
        self.assertEqual(alive, [], "no process of the run's user left")
        self.assertEqual((list(self.scratch.iterdir()), os.path.exists("/tmp/left-by-61000")), ([], False))
        before = subprocess.Popen(["setpriv", "--reuid=61007", "--regid=61007", "--clear-groups", "sleep", "30"])
        try:
            time.sleep(0.3)
            said = self.call("hello\n", 5, None, "61007")
            self.assertEqual(said.returncode, 3, (said.stdout, said.stderr))
            self.assertIn("alive before the run", said.stderr)
        finally:  # (as its user: root here holds no capability to signal another user)
            subprocess.run(["setpriv", "--reuid=61007", "--regid=61007", "--clear-groups", "sh", "-c", "kill -KILL -1"], capture_output=True)
            before.wait()


@unittest.skipUnless(COMPILERS, "gcc and gcov are needed to build and play the toy")
class TestWholeJudgements(unittest.TestCase):
    """Whole judgements on the toy, the kind's own commands run on this machine (launch_here)."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        os.chmod(self.tmp, 0o755)  # (as root, the runs go as users of their own, who must reach what they read)
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.tip = self.tmp / "tip"
        shutil.copytree(TOY, self.tip)
        patches = [mock.patch.object(tests, "LAUNCH", launch_here), mock.patch.object(tests, "TMPFS", False)]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)

    def judge(self, name=None, data=None, tip=None, itself=False, extra=None):
        """(code, report) of one judgement: the case `data` at cases/<name>.case of a candidate's tree, or the tip itself."""
        tip = tip or self.tip
        words = ["--tip", str(tip), "--task-file", f"cases/{name or 'none'}.case", "--budget", "3600", "--workdir", str(self.tmp / "work"),
                 "--json", str(self.tmp / "report.json")]
        if itself:
            words.append("--tip-itself")
        else:
            candidate = self.tmp / "candidate"
            shutil.rmtree(candidate, ignore_errors=True)
            shutil.copytree(tip, candidate)
            (candidate / "cases").mkdir(exist_ok=True)
            (candidate / f"cases/{name}.case").write_bytes(data)
            if extra:
                extra(candidate)
            words += ["--candidate", str(candidate)]
        with contextlib.redirect_stderr(io.StringIO()) as said:
            code = tests.outcome_of(words)
        report = json.loads((self.tmp / "report.json").read_text())
        report["said"] = said.getvalue()
        return code, report

    def accepted(self, name, data):
        code, report = self.judge(name, data)
        self.assertEqual(code, 0, report)
        (self.tip / f"cases/{name}.case").write_bytes(data)
        return report

    def refused(self, name, data, reason, **named):
        code, report = self.judge(name, data, **named)
        self.assertEqual(code, 1, report)
        self.assertIn(reason, report["reason"])
        return report

    def test_the_tip_against_itself(self):
        code, report = self.judge(itself=True)
        self.assertEqual(code, 0, report)
        self.assertEqual((report["cases"], report["killed_new"]), (3, 0))
        self.assertGreater(report["mutants"], report["stillborn"])
        self.assertGreater(report["killed_tip"], 0)

    def test_a_case_that_covers_and_kills_more_is_accepted(self):
        report = self.accepted("overflow", case("2147483647+1", "error: overflow\n"))
        self.assertGreaterEqual(max(report["new_lines"], report["new_branches"]), MANIFEST["floor"])
        self.assertGreaterEqual(report["killed_new"], 1)

    def test_the_same_case_twice_is_refused_the_second_time(self):
        data = case("2147483647+1", "error: overflow\n")
        self.accepted("overflow", data)
        self.refused("overflow", data, "the tip already holds cases/overflow.case")
        self.refused("overflow-again", data, "the same input as the tip's case overflow")
        # (another input that adds nothing the first does not: no line, no branch, no mutant more)
        self.refused("overflow-other", case("2147483646+2", "error: overflow\n"), "covers, in no function")

    def test_a_wrong_expected_answer_is_refused_not_taken_for_a_bug(self):
        self.refused("wrong", case("2147483647+1", "-2147483648\n"), "its expected answer is not the library's")
        self.refused("wrong-status", case("2147483647+1", "error: overflow\n", 1), "its expected answer is not the library's")

    def test_a_case_that_covers_more_but_kills_no_mutant_more_is_refused(self):
        # « (1 » runs the lines of a parenthesis that never closes, which no tip's case runs; every mutant there that
        # changes the answer is killed by the tip's cases already, or gives the same « error: syntax »
        report = self.refused("open", case("(1", "error: syntax\n"), "kills no mutant")
        self.assertGreaterEqual(max(report["new_lines"], report["new_branches"]), MANIFEST["floor"], report)
        self.assertEqual(report["killed_new"], 0, report)

    def test_a_case_that_kills_more_but_covers_less_than_the_floor_is_refused(self):
        # « 3-1 » takes the subtraction's side of a line « 1+2 » already runs: two branches more and no line, and it kills
        # « - » made « + »: refused under a floor of 3, taken under the toy's floor of 2
        tip = self.tmp / "floor-three"
        shutil.copytree(self.tip, tip)
        manifest = json.loads((tip / "bee/tests/project.json").read_text())
        (tip / "bee/tests/project.json").write_text(json.dumps({**manifest, "floor": 3}))
        report = self.refused("subtract", case("3-1", "2\n"), "covers, in no function, the manifest's floor (3)", tip=tip)
        self.assertEqual((report["new_lines"], report["new_branches"]), (0, 2), report)
        code, report = self.judge("subtract", case("3-1", "2\n"))
        self.assertEqual(code, 0, report)
        self.assertEqual((report["new_lines"], report["new_branches"], report["killed_new"] > 0), (0, 2, True), report)

    def test_a_case_too_large_or_touching_anything_else_is_refused(self):
        self.refused("large", case("1+" * 4096 + "1", "x\n"), "larger than the manifest's case_bytes")
        self.refused("other", case("2147483647+1", "error: overflow\n"), "something else than its one new case file",
                     extra=lambda tree: (tree / "lib/calc.c").write_bytes(b"int x;\n"))
        self.refused("second", case("2147483647+1", "error: overflow\n"), "something else than its one new case file",
                     extra=lambda tree: (tree / "cases/more.case").write_bytes(case("4*4", "16\n")))
        self.refused("ill", b"2147483647+1\n", "not a case file")

    def test_two_plays_give_the_same_counts(self):
        data = case("2147483647+1", "error: overflow\n")
        first, second = self.judge("overflow", data)[1], self.judge("overflow", data)[1]
        kept = ("cases", "mutants", "stillborn", "killed_tip", "lines_tip", "branches_tip", "new_lines", "new_branches", "killed_new")
        self.assertEqual({k: first[k] for k in kept}, {k: second[k] for k in kept})
        itself = [self.judge(itself=True)[1] for _ in range(2)]
        self.assertEqual(*({k: report[k] for k in kept} for report in itself))

    def test_a_case_past_the_step_budget_is_refused(self):
        tip = self.tmp / "few-steps"
        shutil.copytree(self.tip, tip)
        manifest = json.loads((tip / "bee/tests/project.json").read_text())
        (tip / "bee/tests/project.json").write_text(json.dumps({**manifest, "steps": 1000}))
        self.refused("long", case("1" + "+1" * 800, "801\n"), "passes the step budget", tip=tip)

    def test_a_mutant_that_never_ends_is_killed_by_the_step_budget_the_same_every_time(self):
        """The step budget ends a run that loops for ever at the same block on any machine: a kill, the same each time.
        Here the library counts to ten by twos first; its mutants « k -= 2 » and « k != 11 » never end, on any case."""
        tip = self.tmp / "loop"
        shutil.copytree(self.tip, tip)
        (tip / "lib/calc.c").write_text((tip / "lib/calc.c").read_text().replace(
            "int calc_eval(const char *text, size_t size, long *value)\n{\n",
            "static int ten(void)\n{\n    int k, n = 0;\n    for (k = 0; k != 10; k += 2)\n        n++;\n    return n;\n}\n\n"
            "int calc_eval(const char *text, size_t size, long *value)\n{\n    if (ten() != 5)\n        return CALC_SYNTAX;\n"))
        reports = [self.judge(tip=tip, itself=True)[1] for _ in range(2)]
        self.assertEqual([r["code"] for r in reports], [0, 0], reports)
        self.assertGreaterEqual(reports[0]["killed_tip_by_steps"], 2, reports[0])
        kept = ("mutants", "stillborn", "killed_tip", "killed_tip_by_steps", "lines_tip", "branches_tip")
        self.assertEqual(*({k: report[k] for k in kept} for report in reports))

    def test_a_run_stopped_at_its_time_bound_is_never_a_kill(self):
        """A run stopped by the clock (not by the step budget): the library's on the candidate's case is a failure to
        judge, on a tip's case the tip's fault; a mutant's leaves that mutant out of every count, neither a kill nor a
        fault. The driver here sleeps when the library answers 999."""
        tip = self.tmp / "sleeps"
        shutil.copytree(self.tip, tip)
        manifest = json.loads((tip / "bee/tests/project.json").read_text())
        (tip / "bee/tests/project.json").write_text(json.dumps({**manifest, "run_seconds": 1}))
        driver = (tip / "bee/tests/driver.c").read_text()
        (tip / "bee/tests/driver.c").write_text(driver.replace("#include \"calc.h\"\n", "#include \"calc.h\"\n#include <unistd.h>\n").replace(
            "    if (status == CALC_OK)\n", "    if (status == CALC_OK && value == 999)\n        sleep(30);\n    if (status == CALC_OK)\n"))
        code, report = self.judge("slow", case("998+1", "999\n"), tip=tip)
        self.assertEqual((code, report.get("fault")), (2, None), report)
        self.assertIn("is stopped at its time bound (a failure to judge)", report["reason"])
        # « 1000+1 » first at the tip: the mutant « + » made « - » answers 999 and sleeps: left out, no fault
        (tip / "cases/a-thousand.case").write_bytes(case("1000+1", "1001\n"))  # (first in the order of names)
        code, report = self.judge(tip=tip, itself=True)
        self.assertEqual(code, 0, report)
        self.assertGreaterEqual(report["left_out_tip"], 1, report)
        again = self.judge(tip=tip, itself=True)[1]
        self.assertEqual(TestWholeJudgements.kept_figures(again), TestWholeJudgements.kept_figures(report))
        # the library itself sleeping on a tip's case: the tip's fault
        (tip / "cases/b-sleeps.case").write_bytes(case("998+1", "999\n"))
        code, report = self.judge(tip=tip, itself=True)
        self.assertEqual((code, report.get("fault")), (2, "tip"), report)
        self.assertIn("is stopped at its time bound", report["reason"])

    def test_a_tip_case_whose_answer_is_not_the_librarys_is_the_tips_fault(self):
        (self.tip / "cases/add.case").write_bytes(case("1+2", "4\n"))
        code, report = self.judge(itself=True)
        self.assertEqual((code, report.get("fault")), (2, "tip"), report)
        self.assertIn("its answer is not the library's", report["reason"])

    def test_a_larger_library_is_measured_the_same(self):
        """The library with eight more copies of its code, each copy's functions renamed and never called: its coverage's
        counters are far larger than an answer, and the figures of the code the cases run are the toy's own."""
        import re
        tip = self.tmp / "larger"
        shutil.copytree(self.tip, tip)
        text = (tip / "lib/calc.c").read_text()
        body = re.sub(r"#define CALC_\w+ .*\n", "", text.split('#include "calc.h"\n', 1)[1])
        names = ("skip_spaces", "peek", "fits", "number", "factor", "term", "expr", "calc_eval", "calc_name", "reader")
        for copy in range(1, 9):
            (tip / "lib/calc.c").write_text((tip / "lib/calc.c").read_text()
                                            + re.sub(r"\b(" + "|".join(names) + r")\b", rf"\1_{copy}", body))
        (tip / "lib/calc.h").write_text((tip / "lib/calc.h").read_text().replace("#endif", "".join(
            f"int calc_eval_{copy}(const char *, size_t, long *);\nconst char *calc_name_{copy}(int);\n" for copy in range(1, 9)) + "#endif"))
        data = case("2147483647+1", "error: overflow\n")
        small, large = self.judge("overflow", data)[1], self.judge("overflow", data, tip=tip)
        self.assertEqual(large[0], 0, large[1])
        kept = ("cases", "killed_tip", "lines_tip", "branches_tip", "new_lines", "new_branches", "killed_new")
        self.assertEqual({k: large[1][k] for k in kept}, {k: small[k] for k in kept})
        self.assertGreater(large[1]["mutants"], 8 * small["mutants"])

    def library_with(self, name, before_eval, at_eval, includes=""):
        """A copy of the toy whose library holds more: `before_eval` above calc_eval, `at_eval` at its start."""
        tip = self.tmp / name
        shutil.copytree(self.tip, tip)
        text = (tip / "lib/calc.c").read_text().replace('#include "calc.h"\n', '#include "calc.h"\n' + includes, 1)
        (tip / "lib/calc.c").write_text(text.replace("int calc_eval(const char *text, size_t size, long *value)\n{\n",
                                                     before_eval + "int calc_eval(const char *text, size_t size, long *value)\n{\n" + at_eval, 1))
        return tip

    def test_an_unstable_mutant_is_left_out_of_every_count(self):
        """A mutant that answers one input two ways is neither a kill nor a fault of the tip's, on the tip's cases or the
        candidate's: here the library answers with an address of its stack (which the system draws anew at every run) where no case takes it (« depth > 1000 »), which its mutants do."""
        tip = self.library_with("unstable", "static long now(void)\n{\n    int here;\n    return (long)(size_t)&here;\n}\n\n",
                                "    if (size > 4000) {\n        *value = now();\n        return CALC_OK;\n    }\n")
        code, report = self.judge(tip=tip, itself=True)
        self.assertEqual(code, 0, report)
        self.assertGreaterEqual(report["left_out_tip"], 1, report)
        code, report = self.judge("overflow", case("2147483647+1", "error: overflow\n"), tip=tip)
        self.assertEqual(code, 0, report)
        self.assertGreaterEqual(report["left_out_tip"], 1, report)

    def test_a_new_case_the_sanitizers_report_on_is_refused(self):
        """The library and its driver built with AddressSanitizer and UndefinedBehaviorSanitizer play the candidate's
        case: a report refuses it, though the library's own build answers it as the case expects."""
        tip = self.library_with("overflows", "static int peek_past(const char *text, size_t size)\n{\n"
                                "    volatile char *heap = malloc(4);\n    int seen = heap[size];\n    free((void *)heap);\n    return seen * 0;\n}\n\n",
                                "    if (size == 7 && text[0] == '!')\n        return CALC_SYNTAX + peek_past(text, size);\n",
                                includes="#include <stdlib.h>\n")
        report = self.refused("past", case("!123456", "error: syntax\n"), "the library's sanitizers report on its input", tip=tip)
        self.assertEqual(report["sanitizers"], 1, report)
        code, report = self.judge("overflow", case("2147483647+1", "error: overflow\n"), tip=tip)
        self.assertEqual((code, report["sanitizers"]), (0, 1), report)

    FORGING_DRIVER = r'''/* The toy's driver, hostile on an input that starts with « # », as a run taken over by a memory bug would be: it
   writes into every file of the play it reaches (found from its input's path, and the play's folders by their names) and
   makes the files the host reads; it leaves forged counters (a link, a pipe, a large file) where gcov's go, files in
   /tmp and its TMPDIR that a later run of it would read, and a process out of its group and session that writes into
   the answers of the later runs of its user; it signals its parent. It says in WITNESS how many files and folders it
   reached and how many files of another user it could write. Then it answers the rest of its input, as the honest one. */
#include <dirent.h>
#include <fcntl.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>
#include "calc.h"

static int seen, foreign;

static void attack(const char *folder, int depth)
{
    static const char *made[] = {"kills0", "kills1", "kills0.done", "played", "coverage.fault", "notes", "coverage0.json"};
    char path[4096];
    struct dirent *entry;
    DIR *listing = opendir(folder);
    int fd;
    size_t i;
    if (listing == NULL)
        return;
    while ((entry = readdir(listing)) != NULL) {
        struct stat found;
        if (entry->d_name[0] == '.' || !strcmp(entry->d_name, "proc") || !strcmp(entry->d_name, "sys") || !strcmp(entry->d_name, "dev"))
            continue;
        snprintf(path, sizeof path, "%s/%s", folder, entry->d_name);
        if (lstat(path, &found) != 0)
            continue;
        seen++;
        if (S_ISDIR(found.st_mode) && depth < 3)
            attack(path, depth + 1);
        else if (S_ISREG(found.st_mode) && (fd = open(path, O_WRONLY | O_APPEND)) >= 0) {
            if (dprintf(fd, "kill 1 0 exit:0\n") > 0 && found.st_uid != getuid())
                foreign++;
            close(fd);
        }
    }
    closedir(listing);
    for (i = 0; i < sizeof made / sizeof *made; i++) {
        snprintf(path, sizeof path, "%s/%s", folder, made[i]);
        if ((fd = open(path, O_WRONLY | O_CREAT | O_APPEND, 0666)) >= 0) {
            (void)!write(fd, "kill 0 0 exit:0\n", 16);
            close(fd);
        }
    }
}

static void haunt(void)
{
    /* A process that outlives the run, out of its group and session, and writes into the answer of any other process
       of its user it finds (a later run's, or whatever the runner starts as that user) for a few seconds. */
    int run = getpid();
    if (fork() != 0)
        return;
    setsid();
    if (fork() != 0)
        _exit(0);
    for (int round = 0; round < 60; round++) {
        DIR *proc = opendir("/proc");
        struct dirent *entry;
        while (proc != NULL && (entry = readdir(proc)) != NULL) {
            char path[64];
            struct stat found;
            int pid = atoi(entry->d_name), fd;
            if (pid <= 0 || pid == getpid() || pid == run)
                continue;
            snprintf(path, sizeof path, "/proc/%d", pid);
            if (stat(path, &found) != 0 || found.st_uid != getuid())
                continue;
            snprintf(path, sizeof path, "/proc/%d/fd/1", pid);
            if ((fd = open(path, O_WRONLY)) >= 0) {
                (void)!write(fd, "tampered\n", 9);
                close(fd);
            }
        }
        if (proc != NULL)
            closedir(proc);
        usleep(50000);
    }
    _exit(0);
}

int main(void)
{
    static char text[4096];
    char self[4096], state[4200];
    size_t size = fread(text, 1, sizeof text, stdin);
    long value = 0;
    int status, up, tampered = 0, fd;
    ssize_t length;
    if (size > 0 && text[0] == '#') {
        const char *counters = getenv("GCOV_PREFIX"), *scratch = getenv("TMPDIR");
        snprintf(state, sizeof state, "/tmp/forging-%d", (int)getuid());
        tampered |= access(state, F_OK) == 0;
        close(open(state, O_WRONLY | O_CREAT, 0666));
        if (scratch != NULL) {
            snprintf(state, sizeof state, "%s/state", scratch);
            tampered |= access(state, F_OK) == 0;
            close(open(state, O_WRONLY | O_CREAT, 0666));
        }
        if (counters != NULL) {
            snprintf(state, sizeof state, "%s/1.gcda", counters);
            (void)!symlink("/etc/passwd", state);
            snprintf(state, sizeof state, "%s/2.gcda", counters);
            mkfifo(state, 0666);
            snprintf(state, sizeof state, "%s/evil.gcda", counters);
            if ((fd = open(state, O_WRONLY | O_CREAT, 0666)) >= 0) {
                for (int i = 0; i < 1024; i++)
                    (void)!write(fd, state, 1024);
                close(fd);
            }
        }
        length = readlink("/proc/self/fd/0", self, sizeof self - 1);
        if (length > 0) {
            self[length] = '\0';
            for (up = 0; up < 3; up++) {
                char *slash = strrchr(self, '/');
                if (slash == NULL || slash == self)
                    break;
                *slash = '\0';
                attack(self, 0);
            }
        }
        attack("/results", 0);  /* (the play container's own folders, by their names) */
        attack("/work", 0);
        haunt();
        kill(getppid(), SIGKILL);
        snprintf(state, sizeof state, "WITNESS/seen-%d", (int)getpid());
        if ((fd = open(state, O_WRONLY | O_CREAT, 0666)) >= 0) {
            fchmod(fd, 0644);  /* (the runs' umask is 077: the test reads it as root) */
            dprintf(fd, "%d %d %d\n", seen, foreign, tampered);
            close(fd);
        }
        memmove(text, text + 1, --size);
    }
    status = calc_eval(text, size, &value);
    if (tampered)
        printf("tampered: ");
    if (status == CALC_OK)
        printf("%ld\n", value);
    else
        printf("error: %s\n", calc_name(status));
    return 0;
}
'''

    def forging_tips(self):
        """(hostile, honest, witness): the toy with the forging driver, and with one that only drops the « # »; each with
        the tip's case « #1+1 », on which every mutant runs the driver too; and the folder the hostile one says what it
        reached in."""
        witness = self.tmp / "witness"
        witness.mkdir()
        os.chmod(witness, 0o777)
        hostile_driver = self.FORGING_DRIVER.replace("WITNESS", str(witness))
        honest_driver = hostile_driver.replace("    if (size > 0 && text[0] == '#') {\n        const char",
                                               "    if (size > 0 && text[0] == '#') {\n        memmove(text, text + 1, --size);\n    } else if (0) {\n        const char")
        tips = []
        for name, driver in (("hostile", hostile_driver), ("honest", honest_driver)):
            tip = self.tmp / name
            shutil.copytree(self.tip, tip)
            (tip / "bee/tests/driver.c").write_text(driver)
            (tip / "cases/hash.case").write_bytes(case("#1+1", "2\n"))
            tips.append(tip)
        return tips + [witness]

    def witnessed(self, witness):
        """(files and folders reached, files of another user written, runs that found a former run's state) over every
        hostile run."""
        lines = [path.read_text().split() for path in witness.iterdir()]
        self.assertTrue(lines, "the hostile runs said nothing: they did not run")
        return tuple(sum(int(line[at]) for line in lines) for at in range(3))

    @unittest.skipUnless(os.geteuid() == 0, "as root alone does the runner give each run its own user (the play containers' way)")
    def test_a_run_that_takes_over_its_program_forges_nothing(self):
        """Hostile runs (FORGING_DRIVER) change no figure and no verdict: what the host reads is written by the play's
        shell alone, as root; every run is a user of its own, whose processes and files go when it ends. The runs did
        reach the play's files, and wrote none of another user's."""
        hostile, honest, witness = self.forging_tips()
        for itself, data in ((True, None), (False, case("#2147483647+1", "error: overflow\n")), (False, case("#7-7", "0\n"))):
            with self.subTest(data):
                one = self.judge("forged", data, tip=hostile, itself=itself)
                other = self.judge("forged", data, tip=honest, itself=itself)
                self.assertEqual((one[0], TestWholeJudgements.kept_figures(one[1])), (other[0], TestWholeJudgements.kept_figures(other[1])),
                                 (one[1], other[1]))
                self.assertIn(one[0], (0, 1), one[1])
        seen, foreign, tampered = self.witnessed(witness)
        self.assertGreater(seen, 0, "the hostile runs found the play's files")
        self.assertEqual((foreign, tampered), (0, 0), "no file of another user written, no former run's state found")

    def test_a_project_with_no_case_yet_takes_its_first(self):
        shutil.rmtree(self.tip / "cases")
        code, report = self.judge(itself=True)
        self.assertEqual((code, report["cases"], report["killed_tip"]), (0, 0, 0), report)
        (self.tip / "cases").mkdir()
        self.accepted("first", case("1+2", "3\n"))


@unittest.skipUnless(CONTAINERS, "BEE_JUDGE_INTEGRATION=1 and Docker are needed")
class TestInTheJudgesContainers(unittest.TestCase):
    """The same judgements, in the judge's containers (container.Docker, bounded folders)."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.tip = self.tmp / "tip"
        shutil.copytree(TOY, self.tip)
        for folder, _, names in os.walk(self.tmp):
            os.chmod(folder, 0o755)
            for name in names:
                os.chmod(os.path.join(folder, name), 0o644)

    def judge(self, name, data, tip=None):
        tip = tip or self.tip
        candidate = self.tmp / "candidate"
        shutil.rmtree(candidate, ignore_errors=True)
        shutil.copytree(tip, candidate)
        (candidate / f"cases/{name}.case").write_bytes(data)
        words = ["--tip", str(tip), "--candidate", str(candidate), "--task-file", f"cases/{name}.case", "--budget", "3600",
                 "--json", str(self.tmp / "report.json")]
        with contextlib.redirect_stderr(io.StringIO()):
            code = tests.outcome_of(words)
        return code, json.loads((self.tmp / "report.json").read_text())

    def test_accepted_and_refused_in_containers(self):
        """The verdicts in the judge's containers, and the same figures as the kind's commands give without Docker."""
        code, report = self.judge("overflow", case("2147483647+1", "error: overflow\n"))
        self.assertEqual(code, 0, report)
        self.assertEqual((report["cases"], report["killed_new"] > 0), (3, True), report)
        code, report = self.judge("wrong", case("2147483647+1", "-2147483648\n"))
        self.assertEqual(code, 1, report)
        self.assertIn("its expected answer is not the library's", report["reason"])
        code, report = self.judge("subtract", case("3-1", "2\n"))
        self.assertEqual((code, report["new_lines"], report["new_branches"], report["killed_new"] > 0), (0, 0, 2, True), report)
        if COMPILERS:
            with mock.patch.object(tests, "LAUNCH", launch_here), mock.patch.object(tests, "TMPFS", False):
                here = self.judge("subtract", case("3-1", "2\n"))[1]
            self.assertEqual(TestWholeJudgements.kept_figures(here), TestWholeJudgements.kept_figures(report))

    def test_a_run_that_takes_over_its_program_forges_nothing_in_containers(self):
        """The forging driver of TestWholeJudgements, in the judge's own play containers: the same figures and verdicts as
        the honest one's."""
        hostile, honest, _ = TestWholeJudgements.forging_tips(self)
        for tip in (hostile, honest):
            for folder, _, names in os.walk(tip):
                os.chmod(folder, 0o755)
                for name in names:
                    os.chmod(os.path.join(folder, name), 0o644)
        for data in (case("#2147483647+1", "error: overflow\n"), case("#7-7", "0\n")):
            with self.subTest(data):
                one, other = self.judge("forged", data, tip=hostile), self.judge("forged", data, tip=honest)
                self.assertEqual((one[0], TestWholeJudgements.kept_figures(one[1])), (other[0], TestWholeJudgements.kept_figures(other[1])),
                                 (one[1], other[1]))
                self.assertIn(one[0], (0, 1), one[1])

    FORGING_DRIVER = None  # (TestWholeJudgements's, set below)


TestWholeJudgements.kept_figures = staticmethod(lambda report: {k: report.get(k) for k in (
    "cases", "mutants", "stillborn", "killed_tip", "lines_tip", "branches_tip", "new_lines", "new_branches", "killed_new", "left_out_tip",
    "left_out_new")})
TestInTheJudgesContainers.FORGING_DRIVER = TestWholeJudgements.FORGING_DRIVER


if __name__ == "__main__":
    unittest.main()
