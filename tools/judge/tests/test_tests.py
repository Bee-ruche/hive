#!/usr/bin/env python3
"""Tests of Bee's judge of the tests kind, data level (tools/judge/tests/tests.py, docs/tests-judge.md), and its bugs level.

  python3 tools/judge/tests/test_tests.py                        the reading, the mutants, and whole judgements on the toy
                                                             project (tools/judge/tests/tests_toy/) with the kind's own commands
                                                             run here, without Docker (gcc and gcov needed: skipped without)
                                                             The same on examples/tests-project/, the files an architect copies.
  BEE_JUDGE_INTEGRATION=1 python3 tools/judge/tests/test_tests.py + whole judgements in the judge's containers (Docker, and root
                                                             or sudo -n for the bounded folders)

What the cases here hold is data: the toy's driver reads it. Nothing of a candidate's is built or run.
"""

import contextlib
import io
import json
import os
import re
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
EXAMPLE = HERE.parents[2] / "examples/tests-project"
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
        self.assertEqual(targets, {"src", "plan", "kind", "out", "built", "cases", "work", "results", "references"})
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

    def test_a_tip_made_a_repository_is_the_projects_fault_and_never_a_refusal(self):
        """judge.history makes a repository of the base's tree alone (hive.py, with_history): every candidate would differ
        from it, and be refused for what it did not do. Two checkouts judged by hand each hold theirs, and are compared."""
        (self.candidate / "cases/new.case").write_bytes(case("5", "5\n"))
        (self.tip / ".git").mkdir()
        with self.assertRaises(tests.TipFault) as raised:
            tests.only_the_case_is_new(str(self.tip), str(self.candidate), "cases/new.case")
        self.assertIn("names a history", str(raised.exception))
        (self.candidate / ".git").mkdir()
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

    def test_a_play_containers_crashes_start_nothing_whatever_the_daemon_gives(self):
        """The command each container is started with, as Docker is given it: the limit and the two capabilities on a play's,
        neither on a build's."""
        import container

        class Asked(Exception):
            pass

        steps = tests.Steps("an-image", MANIFEST, None)
        for play in (True, False):
            with self.subTest(play=play), mock.patch.object(tests, "LAUNCH", tests.launch_in_docker), \
                    mock.patch.object(container.subprocess, "Popen", side_effect=Asked) as popen:
                with self.assertRaises(Asked):
                    steps.run(["true"], [], 1, JudgeError, "a container", play=play)
                command = popen.call_args.args[0]
                words = list(zip(command, command[1:]))
                self.assertEqual(command[:2], ["docker", "run"])
                self.assertEqual([value for word, value in words if word == "--ulimit" and value.startswith("core=")], ["core=1:1"] if play else [])
                self.assertEqual([value for word, value in words if word == "--cap-add"], ["SETUID", "SETGID"] if play else [])
                self.assertEqual([value for word, value in words if word == "--pids-limit"], [str((40 if play else 8) * MANIFEST["jobs"] + 64)],
                                 "a play's container holds what its runs may start side by side, beside the kind's own processes")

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
        self.assertGreaterEqual(tests.results_files({**MANIFEST, "cases_most": 20000}, 20000), 3 * 20000 + 3 * MANIFEST["jobs"] + 1,
                                "three files a case, and the shards' own, whatever the number of cases")
        self.assertEqual(tests.results_files({**MANIFEST, "jobs": 9}, 0) - tests.results_files({**MANIFEST, "jobs": 8}, 0), 3,
                         "a shard leaves three files: its outcomes, its control's words, the mark of its end")


@unittest.skipUnless(COMPILERS, "gcc is needed to build the runner")
class TestTheRunner(unittest.TestCase):
    """The kind's runner (tests_run.c) says how a run ended from what it saw: no exit status reads as the step budget,
    the clock, the memory bound or a run that could not be set up; and it leaves nothing of the run's user behind."""

    PROGRAMS = r'''#include <fcntl.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/resource.h>
#include <sys/stat.h>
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
    if (!strncmp(what, "core", 4)) { struct rlimit r; getrlimit(RLIMIT_CORE, &r); printf("%llu %llu", (unsigned long long)r.rlim_cur, (unsigned long long)r.rlim_max); return 0; }
    if (!strncmp(what, "stack", 5)) { struct rlimit r; getrlimit(RLIMIT_STACK, &r); printf("%llu", (unsigned long long)r.rlim_cur); return 0; }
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
    if (!strncmp(what, "shut", 4)) {
        /* in its TMPDIR, a folder closed to its own user, which holds a file and another such folder with a file */
        char inner[600], file[700];
        snprintf(path, sizeof path, "%s/shut", getenv("TMPDIR") ? getenv("TMPDIR") : "/nowhere");
        snprintf(inner, sizeof inner, "%s/shut", path);
        mkdir(path, 0700);
        mkdir(inner, 0700);
        snprintf(file, sizeof file, "%s/file", path);
        close(open(file, O_WRONLY | O_CREAT, 0600));
        snprintf(file, sizeof file, "%s/file", inner);
        close(open(file, O_WRONLY | O_CREAT, 0600));
        chmod(inner, 0);
        chmod(path, 0);
        printf("shut");
        return 0;
    }
    if (!strncmp(what, "stop", 4)) {
        /* a child out of its session that outlives it, and then stops every process it may signal, without end */
        int parent = getpid();
        if (fork() == 0) { setsid(); close(1); while (getppid() == parent) usleep(1000); for (;;) kill(-1, SIGSTOP); }
        printf("stopping");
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
        program is given no argument, and is named « run », not by its path (a built program's case: the library's and a
        mutant's are named the same)."""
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
        self.assertEqual((self.tmp / "out").read_bytes().split(b"\0")[:-1], [b"run", b"ONLY=given", b"X=-"])
        said = self.call("", 5, program, "61000", "--")  # (« -- » alone, nothing before it and nothing after: its path, and no more)
        self.assertEqual((said.returncode, said.stdout.strip()), (0, "exit:0"), said.stderr)
        self.assertEqual((self.tmp / "out").read_bytes().split(b"\0")[:-1], [str(program).encode(), b"ONLY=-", b"X=-"])

    def test_the_containers_own_hard_limits_are_kept(self):
        """The judges' containers give a hard bound of 256 MB on a file (container.Docker.BOUNDS): the runner keeps to it."""
        import resource
        said = self.call("hello\n", preexec_fn=lambda: resource.setrlimit(resource.RLIMIT_FSIZE, (256 << 20, 256 << 20)))
        self.assertEqual((said.returncode, said.stdout.strip()), (0, "exit:0"), said.stderr)

    def test_a_runs_stack_is_the_kinds_whatever_the_machines(self):
        """8 MB, under a machine that gives its programs 16 (GitHub's runners do) as under one that gives 8: a recursion
        ends at the same depth on both, and so does the verdict."""
        import resource
        hard = resource.getrlimit(resource.RLIMIT_STACK)[1]
        for soft in (8 << 20, 16 << 20):
            with self.subTest(soft):
                if hard != resource.RLIM_INFINITY and hard < soft:
                    self.skipTest("this machine's own hard limit is below")
                said = self.call("stack\n", preexec_fn=lambda: resource.setrlimit(resource.RLIMIT_STACK, (soft, hard)))
                self.assertEqual((said.returncode, said.stdout.strip(), (self.tmp / "out").read_bytes()), (0, "exit:0", b"8388608"), said.stderr)

    def test_a_run_that_crashes_starts_nothing_on_the_machine(self):
        """A core limit of 1 byte, the one value at which the kernel starts no program the machine pipes its cores to (at 0 it
        does): hundreds of mutants that crash would each start one, outside every bound of the run's."""
        import resource
        if resource.getrlimit(resource.RLIMIT_CORE)[1] == 0:
            self.skipTest("this machine's own hard limit is 0")
        self.assertEqual(self.ran("core\n"), ("exit:0", b"1 1"))

    def test_a_machine_that_gives_less_stack_sets_up_no_run(self):
        """Under a hard limit below 8 MB, which no one here raises: « setup », the machine's, never a run with less."""
        import resource
        said = self.call("stack\n", preexec_fn=lambda: resource.setrlimit(resource.RLIMIT_STACK, (4 << 20, 4 << 20)))
        self.assertEqual((said.returncode, said.stdout.strip()), (0, "setup"), said.stderr)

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
            for _ in range(100):  # (until it is that user's)
                if re.search(r"^Uid:\s+61007\s", Path(f"/proc/{before.pid}/status").read_text(), re.M):
                    break
                time.sleep(0.05)
            said = self.call("hello\n", 5, None, "61007")
            self.assertEqual(said.returncode, 3, (said.stdout, said.stderr))
            self.assertIn("alive before the run", said.stderr)
        finally:  # (as its user: root here holds no capability to signal another user)
            subprocess.run(["setpriv", "--reuid=61007", "--regid=61007", "--clear-groups", "sh", "-c", "kill -KILL -1"], capture_output=True)
            before.wait()

    @unittest.skipUnless(os.geteuid() == 0, "as root alone does the runner give a run its own user")
    def test_as_root_a_folder_closed_to_its_own_user_goes_with_what_it_holds(self):
        """A run that leaves in its TMPDIR a folder it closed to itself, holding a file and another such folder: what ends the
        run opens each as the run's user, one walk after the other, and nothing of it is left for a later run of that user."""
        self.assertEqual(self.ran("shut\n"), ("exit:0", b"shut"))
        self.assertEqual(list(self.scratch.iterdir()), [])

    @unittest.skipUnless(os.geteuid() == 0, "as root alone does the runner give a run its own user")
    def test_as_root_a_run_cannot_stop_what_ends_it(self):
        """A run that leaves, out of its session, a process that stops every process it may signal, without end: the
        runner's own process that ends the run's is none of those (its real user is no run's), so each such run ends as
        any other, and nothing of its user is left."""
        for _ in range(30):
            self.assertEqual(self.ran("stop\n"), ("exit:0", b"stopping"))
        alive = subprocess.run(["sh", "-c", "grep -l '^Uid:[[:space:]]*61000[[:space:]]' /proc/[0-9]*/status 2>/dev/null || true"],
                               capture_output=True, text=True).stdout.split()
        self.assertEqual(alive, [], "no process of the run's user left")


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

    def judge(self, name=None, data=None, tip=None, itself=False, extra=None, folder="cases"):
        """(code, report) of one judgement: the file `data` at <folder>/<name>.case of a candidate's tree, or the tip itself."""
        tip = tip or self.tip
        words = ["--tip", str(tip), "--task-file", f"{folder}/{name or 'none'}.case", "--budget", "3600", "--workdir", str(self.tmp / "work"),
                 "--json", str(self.tmp / "report.json")]
        if itself:
            words.append("--tip-itself")
        else:
            candidate = self.tmp / "candidate"
            shutil.rmtree(candidate, ignore_errors=True)
            shutil.copytree(tip, candidate)
            (candidate / folder).mkdir(exist_ok=True)
            (candidate / f"{folder}/{name}.case").write_bytes(data)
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

    def test_a_mutant_that_takes_every_process_it_may_stops_nothing(self):
        """A mutant whose run takes every process its user may have, to its clock (as a user of its own; else it only
        waits): it is left out, as any run the clock ends, and the play goes on, the runner that ends it having the
        processes it needs. Here the library would do so where no case takes it (« size > 4000 »), which a mutant does."""
        tip = self.library_with("crowd", "static void crowd(void)\n{\n    while (getuid() >= 30000 && getuid() < 62000)\n        if (fork() < 0)\n"
                                "            sleep(1);\n    for (;;)\n        pause();\n}\n\n", "    if (size > 4000)\n        crowd();\n",
                                includes="#include <unistd.h>\n")
        manifest = json.loads((tip / "bee/tests/project.json").read_text())
        (tip / "bee/tests/project.json").write_text(json.dumps({**manifest, "run_seconds": 1}))
        code, report = self.judge(tip=tip, itself=True)
        self.assertEqual(code, 0, report)
        self.assertGreaterEqual(report["left_out_tip"], 1, report)

    USERS = r'''static void who(void)  /* leaves, in a folder of the test's, a file named by the user this run is */
{
    char path[4200];
    int fd;
    snprintf(path, sizeof path, "WITNESS/%d", (int)getuid());
    if ((fd = open(path, O_WRONLY | O_CREAT, 0666)) >= 0)
        close(fd);
}

'''

    @unittest.skipUnless(os.geteuid() == 0, "as root alone does the runner give each run its own user (the play containers' way)")
    def test_as_root_the_users_of_a_librarys_runs_are_the_same_in_every_judgement(self):
        """The library's own runs keep one fixed user, and each shard of mutants has a user of the library's own row: two
        judgements of one tip are run by the same users, so that an answer that shows something of its user is the same
        in both. Here the library leaves a file named by its user, on a case of the tip's."""
        witness = self.tmp / "witness"
        witness.mkdir()
        os.chmod(witness, 0o777)
        tip = self.library_with("who", self.USERS.replace("WITNESS", str(witness)), "    if (size == 3 && text[0] == '1' && text[1] == '+')\n        who();\n",
                                includes="#include <fcntl.h>\n#include <stdio.h>\n#include <unistd.h>\n")
        seen = []
        for _ in range(2):
            code, report = self.judge(tip=tip, itself=True)
            self.assertEqual(code, 0, report)
            seen.append(sorted(path.name for path in witness.iterdir()))
        self.assertEqual(seen[0], seen[1])
        self.assertEqual((len(seen[0]), "61000" in seen[0]), (1 + MANIFEST["jobs"], True), seen)

    SEES = r'''static void sees(void)  /* leaves, in a folder of the test's, whether the first shard's outcomes are where the host reads them */
{
    char self[4096], path[4400];
    struct stat found;
    char *name;
    int fd, length = (int)readlink("/proc/self/fd/0", self, sizeof self - 1);
    if (length <= 0)
        return;
    self[length] = '\0';
    if ((name = strrchr(self, '/')) == NULL)
        return;
    *name = '\0';
    if ((name = strrchr(self, '/')) == NULL)
        return;
    snprintf(path, sizeof path, "%.*s/%03d-results/kills0", (int)(name - self), self, atoi(name + 1) + 3);
    snprintf(self, sizeof self, "WITNESS/%s-%d", stat(path, &found) ? "none" : "seen", (int)getpid());
    if ((fd = open(self, O_WRONLY | O_CREAT, 0666)) >= 0)
        close(fd);
}

'''

    def test_no_run_sees_what_the_shards_write_for_the_host(self):
        """What a shard of mutants writes (its outcomes, its answers) is where root alone reads it until the shards have all
        ended: no run sees it appear or grow between a shard's control and its mutants, to answer by it. Here the library
        leaves, on a case of the tip's, whether the first shard's outcomes are where the host will read them (the folder of
        the results, found from that of its input: the third after it)."""
        witness = self.tmp / "witness"
        witness.mkdir()
        os.chmod(witness, 0o777)
        tip = self.library_with("sees", self.SEES.replace("WITNESS", str(witness)), "    if (size == 3 && text[0] == '1' && text[1] == '+')\n        sees();\n",
                                includes="#include <fcntl.h>\n#include <stdio.h>\n#include <stdlib.h>\n#include <string.h>\n#include <sys/stat.h>\n#include <unistd.h>\n")
        code, report = self.judge(tip=tip, itself=True)
        self.assertEqual(code, 0, report)
        self.assertEqual(sorted({path.name.split("-")[0] for path in witness.iterdir()}), ["none"], "the runs looked, and none saw them")

    def test_a_runner_that_fails_on_a_mutant_names_it_and_its_case(self):
        """A play whose runner fails on a mutant's run (here the file of its answer cannot be made, at the second run of a
        mutant that answers otherwise) fails, and its words name the mutant and the case: where a case of the tip's does
        it, the architect knows which one to take out."""
        def launch(steps, command, mounts, *rest, **named):
            if command[2] == "play":
                os.makedirs(os.path.join(next(host for host, target, _ in mounts if target == "/work"), "s0", "2"))
            return launch_here(steps, command, mounts, *rest, **named)
        with mock.patch.object(tests, "LAUNCH", launch):
            code, report = self.judge(itself=True)
        self.assertEqual((code, report.get("fault")), (2, "tip"), report)
        self.assertRegex(report["reason"], r"the runner failed on mutant [0-9]+, on the case numbered [0-9]+ \(from 0, in the order of the cases' names\)")
        self.assertIn("a shard of the mutants' play did not end", report["reason"])

    def test_a_case_whose_answer_shows_who_runs_the_library_is_refused(self):
        """Each shard of mutants runs as a user of its own, with a HOME and a TMPDIR of its own: an answer that shows one of
        them would differ from the library's for every mutant, whatever its mutation. Each shard's control, the library
        unmutated and run as a mutant is, shows such a case: it is refused, and at the tip it is the tip's fault."""
        tip = self.library_with("shows", "", "    if (size == 1 && text[0] == '~') {\n        const char *home = getenv(\"HOME\");\n"
                                "        *value = home[strlen(home) - 1];\n        return CALC_OK;\n    }\n",
                                includes="#include <stdlib.h>\n#include <string.h>\n")
        self.refused("home", case("~", "48\n"), "the library does not answer its input the same way when it is run as its mutants are", tip=tip)
        (tip / "cases/home.case").write_bytes(case("~", "48\n"))
        code, report = self.judge(tip=tip, itself=True)
        self.assertEqual((code, report.get("fault")), (2, "tip"), report)
        self.assertIn("the tip's case home: the library does not answer its input the same way when it is run as its mutants are", report["reason"])

    def test_the_built_folder_may_hold_a_file_for_each_mutant(self):
        """The build leaves a binary or a mark for each mutant: its folder is given that many files more than a build's own."""
        asked, real = {}, tests.Steps.bounded

        def bounded(steps, name, megabytes, inodes=16384):
            asked.setdefault(name, inodes)
            return real(steps, name, megabytes, inodes)
        with mock.patch.object(tests.Steps, "bounded", bounded):
            code, report = self.judge(itself=True)
        self.assertEqual(code, 0, report)
        self.assertEqual(asked["built"], 16384 + report["mutants"])

    def test_a_tip_case_whose_answer_is_not_the_librarys_is_the_tips_fault(self):
        (self.tip / "cases/add.case").write_bytes(case("1+2", "4\n"))
        code, report = self.judge(itself=True)
        self.assertEqual((code, report.get("fault")), (2, "tip"), report)
        self.assertIn("its answer is not the library's", report["reason"])

    def test_a_compiler_ended_otherwise_than_by_its_own_refusal_fails_the_build(self):
        """A mutant is stillborn, and the sanitizers are given up, only where the compiler itself refused what it was given:
        its status 1, nothing in its words that says the machine failed it, and room left in the built folder. Here the
        compiler is killed (on a mutant's file, on the sanitizers' build); or gcc's own cc1 is, or its assembler has no
        space left for its object, which gcc itself ends with status 1, as a refusal; or the built folder is full where a
        mutant does not compile. Each is the machine's: the build fails, on the tip's side, and no count is made without
        what it did not build."""
        real, mutant, sanitizers = shutil.which("gcc"), "-iquote", "-fsanitize=address,undefined"
        wrap = self.tmp / "ends-cc1"
        wrap.write_text('#!/bin/sh\ncase $1 in */cc1) kill -KILL $$ ;; esac\nexec "$@"\n')
        os.chmod(wrap, 0o755)
        status, machine = ": the compiler ended with status 137, which is no refusal of its own", ": the compiler says that the machine failed it"
        full = "#!/bin/sh\necho 'Filesystem 1024-blocks Used Available Capacity Mounted on'\necho 'tmpfs 100 100 0 100% /out'\n"
        for name, tool, script, said in (
                ("a mutant, the compiler killed", "gcc", f'case " $* " in *" {mutant} "*) kill -KILL $$ ;; esac\nexec {real} "$@"\n', "the build of mutant" + status),
                ("the sanitizers, the compiler killed", "gcc", f'case " $* " in *" {sanitizers} "*) kill -KILL $$ ;; esac\nexec {real} "$@"\n',
                 "the library's build with its sanitizers" + status),
                ("a mutant, cc1 killed", "gcc", f'case " $* " in *" {mutant} "*) exec {real} -wrapper {wrap} "$@" ;; esac\nexec {real} "$@"\n',
                 "the build of mutant" + machine),
                ("the sanitizers, cc1 killed", "gcc", f'case " $* " in *" {sanitizers} "*) exec {real} -wrapper {wrap} "$@" ;; esac\nexec {real} "$@"\n',
                 "the library's build with its sanitizers" + machine),
                ("a mutant, no space left for its object", "gcc", f'case " $* " in *" {mutant} "*) exec {real} "$@" -o /dev/full ;; esac\nexec {real} "$@"\n',
                 "the build of mutant" + machine),
                ("a mutant that does not compile, the built folder full", "df", full.split("\n", 1)[1], "the built folder has no room left for one more build")):
            with self.subTest(name):
                folder = Path(tempfile.mkdtemp(dir=self.tmp))
                os.chmod(folder, 0o755)
                (folder / tool).write_text("#!/bin/sh\n" + script)
                os.chmod(folder / tool, 0o755)
                with mock.patch.dict(os.environ, {"PATH": f"{folder}{os.pathsep}{os.environ['PATH']}"}):
                    code, report = self.judge(itself=True)
                self.assertEqual((code, report.get("fault")), (2, "tip"), report)
                self.assertRegex(report["reason"], said.replace("mutant", "mutant [0-9]+"))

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

    def test_a_build_says_the_same_date_whatever_the_day(self):
        """Every compiler of the build is told one date, the first second of 2000: a library that shows the year it was
        built in (__DATE__) answers 2000 in every judgement, and a tip's case that expects it stays the library's."""
        tip = self.library_with("dated", "", "    if (size == 1 && text[0] == '@') {\n        *value = atol(__DATE__ + 7);\n        return CALC_OK;\n    }\n",
                                includes="#include <stdlib.h>\n")
        (tip / "cases/dated.case").write_bytes(case("@", "2000\n"))
        code, report = self.judge(tip=tip, itself=True)
        self.assertEqual((code, report["cases"]), (0, 4), report)

    def test_a_header_beside_the_library_has_one_name_for_the_library_and_its_mutants(self):
        """__FILE__ in a header beside a file of the library's says the path the library's own build gives it, in a mutant's
        build too: a tip's case whose answer shows it kills no mutant but those of its own lines."""
        tip = self.library_with("named", "", "    if (size == 1 && text[0] == '@') {\n        *value = calc_named();\n        return CALC_OK;\n    }\n")
        header = tip / "lib/calc.h"
        header.write_text(header.read_text().replace("#endif", "static __inline long calc_named(void) { return (long)sizeof __FILE__; }\n#endif"))
        before = self.judge(tip=tip, itself=True)[1]
        (tip / "cases/named.case").write_bytes(case("@", f"{len('lib/calc.h') + 1}\n"))
        code, report = self.judge(tip=tip, itself=True)
        self.assertEqual((code, report["cases"]), (0, 4), report)
        added = report["mutants"] - self.judge(itself=True)[1]["mutants"]
        self.assertLessEqual(report["killed_tip"] - before["killed_tip"], added, (report, before))

    def test_the_time_of_a_file_is_the_same_in_every_build(self):
        """__TIMESTAMP__ says the time of the file a compiler reads: every file a build reads has one fixed time, and a
        mutant's file that of the library's own. A library that shows the year of its file answers the same in every
        judgement, and its mutants as it does: a tip's case that expects it kills no mutant but those of its own lines."""
        year = time.strftime("%Y", time.localtime(946684800))
        tip = self.library_with("stamped", "", "    if (size == 1 && text[0] == '@') {\n        *value = atol(__TIMESTAMP__ + 20);\n        return CALC_OK;\n    }\n",
                                includes="#include <stdlib.h>\n")
        before = self.judge(tip=tip, itself=True)[1]
        (tip / "cases/stamped.case").write_bytes(case("@", f"{year}\n"))
        code, report = self.judge(tip=tip, itself=True)
        self.assertEqual((code, report["cases"]), (0, 4), report)
        added = report["mutants"] - self.judge(itself=True)[1]["mutants"]
        self.assertLessEqual(report["killed_tip"] - before["killed_tip"], added, (report, before))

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


# ---------------------------------------------------------------- the bugs level

BUGS = {"folder": "bugs", "most": 50, "references": [], "differences": 0}


def bug(given):
    return tests.frame_bug(given.encode())


@unittest.skipUnless(COMPILERS, "gcc and gcov are needed to build and play the example")
class TestTheExampleProject(unittest.TestCase):
    """examples/tests-project/, what an architect copies to start a project of this kind: its files agree, so that its
    tip is accepted, its known failure and a second copy of a case are refused for their reason, each of its tasks has a
    case the judge takes, and its bees' quick check passes and fails as it says."""

    judge = TestWholeJudgements.judge

    def setUp(self):
        TestWholeJudgements.setUp(self)
        shutil.rmtree(self.tip)
        shutil.copytree(EXAMPLE, self.tip)

    def test_the_tip_is_sound_and_its_known_failure_and_a_copy_of_a_case_are_refused(self):
        code, report = self.judge(itself=True)
        self.assertEqual((code, report.get("cases")), (0, 3), report)
        known = (EXAMPLE / "bee/judge/known-failure/cases/wrong-sum.case").read_bytes()
        reason = (EXAMPLE / "bee/judge/known-failure.reason").read_text().strip()
        code, report = self.judge("wrong-sum", known)
        self.assertEqual(code, 1, report)
        self.assertIn(reason, report["reason"])
        # Its input is one no case the judge takes can hold (answered rightly, it adds nothing to add.case), so that the
        # tip never holds it: the project's judge check keeps refusing it for its own reason as cases come in.
        given = tests.parse_case(known, MANIFEST, Refusal, "known")[0].decode()
        code, report = self.judge("right-sum", case(given, "5\n"))
        self.assertEqual(code, 1, report)
        self.assertIn("covers, in no function", report["reason"])
        code, report = self.judge("add-again", (EXAMPLE / "cases/add.case").read_bytes())
        self.assertEqual(code, 1, report)
        self.assertIn("the same input as the tip's case add", report["reason"])

    def test_each_of_its_tasks_has_a_case_the_judge_takes(self):
        answers = {"cases/sum-overflow.case": ("2147483647+1", "error: overflow\n"),
                   "cases/too-deep.case": ("-" * 33 + "1", "error: too deep\n"),
                   "cases/remainder.case": ("7%4", "3\n")}
        tasks = [json.loads(line) for line in (EXAMPLE / "hive/tasks.jsonl").read_text().splitlines()]
        self.assertEqual([task["files"] for task in tasks], [[name] for name in answers])
        for name, (given, answer) in answers.items():
            with self.subTest(name):
                code, report = self.judge(Path(name).stem, case(given, answer))  # (each from the example's own tip)
                self.assertEqual(code, 0, report)
        # With every task's case in the tip, the known failure is still refused for its own reason.
        for name, (given, answer) in answers.items():
            (self.tip / name).write_bytes(case(given, answer))
        code, report = self.judge("wrong-sum", (EXAMPLE / "bee/judge/known-failure/cases/wrong-sum.case").read_bytes())
        self.assertEqual(code, 1, report)
        self.assertIn("its expected answer is not the library's", report["reason"])

    def test_its_quick_check_passes_on_its_cases_writes_one_and_fails_on_a_wrong_one(self):
        def check(*words):
            return subprocess.run(["sh", "bee/check.sh", *words], cwd=self.tip, capture_output=True, text=True, timeout=120)
        ran = check()
        self.assertEqual((ran.returncode, ran.stdout.count("ok   cases/")), (0, 3), ran.stdout + ran.stderr)
        (self.tmp / "input").write_text("2147483647+1")
        ran = check("case", str(self.tmp / "input"), "sum-overflow")
        self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)
        self.assertEqual((self.tip / "cases/sum-overflow.case").read_bytes(), case("2147483647+1", "error: overflow\n"))
        shutil.copy(EXAMPLE / "bee/judge/known-failure/cases/wrong-sum.case", self.tip / "cases")
        ran = check()
        self.assertEqual(ran.returncode, 1, ran.stdout + ran.stderr)
        self.assertIn("FAIL cases/wrong-sum.case", ran.stdout)

    def test_its_quick_check_is_quiet_where_a_lower_hard_limit_refuses_its_own(self):
        import resource
        hard = resource.getrlimit(resource.RLIMIT_FSIZE)[1]
        low = 1536 * 1024  # (under the check's ulimit -f 4096, above what its build writes)
        if hard != resource.RLIM_INFINITY and hard < low:
            self.skipTest("this machine's own hard limit is lower")
        ran = subprocess.run(["sh", "bee/check.sh"], cwd=self.tip, capture_output=True, text=True, timeout=120,
                             preexec_fn=lambda: resource.setrlimit(resource.RLIMIT_FSIZE, (low, low)))
        self.assertEqual((ran.returncode, ran.stdout.count("ok   cases/")), (0, 3), ran.stdout + ran.stderr)
        self.assertNotIn("ulimit", ran.stderr)

    # A driver whose input's first byte chooses what goes wrong: what the quick check must not pass.
    TROUBLED_DRIVER = r'''#include <limits.h>
#include <signal.h>
#include <stdio.h>
#include <unistd.h>
int main(void)
{
    volatile int most = INT_MAX;
    int c = getchar();
    if (c == 'r') { most = most + 1; puts("report"); }
#ifdef __SANITIZE_ADDRESS__
    else if (c == 'd') puts("sanitized");
#endif
    else if (c == 'f') for (;;) puts("flood");
    else if (c == 't') { signal(SIGTERM, SIG_IGN); for (;;) pause(); }
    else puts("plain");
    return c == 's' ? 64 : 0;
}
'''

    def test_its_quick_check_fails_on_what_the_judge_would_refuse(self):
        (self.tip / "bee/tests/driver.c").write_text(self.TROUBLED_DRIVER)
        script = (self.tip / "bee/check.sh").read_text()
        (self.tip / "bee/check.sh").write_text(script.replace("\nRUN_SECONDS=10\n", "\nRUN_SECONDS=1\n"))
        shutil.rmtree(self.tip / "cases")
        (self.tip / "cases").mkdir()
        for name, data, why in (("report", case("r", "report\n"), "the sanitizers report on it"),
                                ("differs", case("d", "plain\n"), "the sanitized build answers otherwise"),
                                ("status", case("s", "plain\n", 64), "status 64"),
                                ("long", case("l" * MANIFEST["case_bytes"], "plain\n"), "over 8192 bytes")):
            (self.tip / f"cases/{name}.case").write_bytes(data)
            ran = subprocess.run(["sh", "bee/check.sh"], cwd=self.tip, capture_output=True, text=True, timeout=120)
            with self.subTest(name):
                self.assertEqual(ran.returncode, 1, ran.stdout + ran.stderr)
                self.assertIn(why, ran.stdout)
            (self.tip / f"cases/{name}.case").unlink()
        for given, name, code, why in (("f", "flood", 1, "it wrote too much"), ("t", "deaf", 1, "stopped after 1 s"),
                                       ("p", "-p", 2, "a name is"), ("p", "p" * 65, 2, "a name is"),
                                       ("p", "kept", 0, "written"), ("p", "kept", 2, "exists already")):
            (self.tmp / "input").write_text(given)
            ran = subprocess.run(["sh", "bee/check.sh", "case", str(self.tmp / "input"), name], cwd=self.tip,
                                 capture_output=True, text=True, timeout=120)
            with self.subTest(name=name, code=code):
                self.assertEqual(ran.returncode, code, ran.stdout + ran.stderr)
                self.assertIn(why, ran.stdout + ran.stderr)
        self.assertEqual([path.name for path in (self.tip / "cases").iterdir()], ["kept.case"])


class TestTheBugsManifest(unittest.TestCase):

    def test_without_bugs_the_manifest_is_what_it_was(self):
        self.assertNotIn("bugs", tests.check_manifest(MANIFEST))
        self.assertEqual(tests.play_seconds_least(MANIFEST, 9), 0)

    def test_its_fields_are_checked(self):
        self.assertEqual(tests.check_manifest({**MANIFEST, "bugs": BUGS})["bugs"], BUGS)
        for name, bugs in (("no object", None), ("a field more", {**BUGS, "extra": 1}), ("a field less", {"folder": "bugs", "most": 1, "references": []}),
                           ("in the cases", {**BUGS, "folder": "cases/bugs"}), ("the cases", {**BUGS, "folder": "cases"}),
                           ("in the library", {**BUGS, "folder": "lib/bugs"}), ("under bee", {**BUGS, "folder": "bee/bugs"}),
                           ("a path that climbs", {**BUGS, "folder": "../bugs"}), ("none allowed", {**BUGS, "most": 0}),
                           ("above the cap", {**BUGS, "most": 1001}), ("no whole number", {**BUGS, "most": True}),
                           ("differences without references", {**BUGS, "differences": 1}),
                           ("references that are no list", {**BUGS, "references": False})):
            with self.subTest(name), self.assertRaises(JudgeError):
                tests.check_manifest({**MANIFEST, "bugs": bugs})
        with self.assertRaises(JudgeError):
            tests.check_manifest({**MANIFEST, "cases": "bugs/cases", "bugs": BUGS})

    def test_its_references_are_two_whole_programs_apart_from_everything(self):
        def with_them(*references, **changed):
            return {**MANIFEST, "bugs": {**REFERRED, "references": list(references), **changed}}
        a, b = REFERENCES
        self.assertEqual(tests.check_manifest(with_them(a, b))["bugs"], REFERRED)
        tests.check_manifest(with_them(a, b, most=3, differences=3))
        tests.check_manifest({**with_them(a, b), "run_seconds": 9, "play_seconds": 80})  # (a candidate's eight runs)
        for name, manifest in (("one alone", with_them(a)), ("three", with_them(a, b, {"files": ["bee/c.c"], "include": []})), ("the same twice", with_them(a, a)),
                               ("a field more", with_them(a, {**b, "std": "c99"})), ("a field less", with_them(a, {"files": b["files"]})),
                               ("no file", with_them(a, {**b, "files": []})), ("no C file", with_them(a, {**b, "files": ["bee/ref_b/calc.h"]})),
                               ("a library's file", with_them(a, {**b, "files": ["lib/calc.c"]})), ("the library's headers", with_them(a, {**b, "include": ["lib"]})),
                               ("the driver", with_them(a, {**b, "files": ["bee/tests/driver.c"]})), ("the driver's folder", with_them(a, {**b, "include": ["bee/tests"]})),
                               ("under the cases", with_them(a, {**b, "files": ["cases/ref.c"]})), ("under the bugs", with_them(a, {**b, "files": ["bugs/ref.c"]})),
                               ("the other's headers", with_them(a, {**b, "include": ["bee/ref_a"]})), ("a path that climbs", with_them(a, {**b, "include": ["../x"]})),
                               ("no difference allowed", with_them(a, b, differences=0)), ("more than most", with_them(a, b, most=3, differences=4)),
                               ("no room for eight runs", {**with_them(a, b), "run_seconds": 9, "play_seconds": 79})):
            with self.subTest(name), self.assertRaises(JudgeError):
                tests.check_manifest(manifest)


class TestTheBugFile(unittest.TestCase):
    """A bug file has one of two forms, byte for byte: a report's, and a case's where the manifest has references."""

    def test_the_one_form_is_read(self):
        for given in (b"1+2", b"", bytes(range(256)), b"\nreport\n", b"\nanswer 0 0\n\n"):
            for manifest in (MANIFEST, {**MANIFEST, "bugs": REFERRED}):
                self.assertEqual(tests.parse_bug(tests.frame_bug(given), manifest, Refusal, "b"), (given, None))
        self.assertEqual(tests.frame_bug(b"1+2"), b"input 3\n1+2\nreport\n")

    def test_any_other_form_is_refused(self):
        good = bug("1+2")
        for name, data in (("a leading zero", good.replace(b"input 3", b"input 03")), ("a length too short", good.replace(b"input 3", b"input 2")),
                           ("a length too long", good.replace(b"input 3", b"input 4")), ("a length past the end", good.replace(b"input 3", b"input 99")),
                           ("a byte after", good + b"x"), ("a line after", good + b"\n"), ("no final line feed", good[:-1]),
                           ("CR LF", good.replace(b"\n", b"\r\n")), ("a word more", good.replace(b"report", b"report heap-buffer-overflow")),
                           ("a file too long", bug("1" * MANIFEST["case_bytes"])), ("empty", b"")):
            with self.subTest(name), self.assertRaises(Refusal):
                tests.parse_bug(data, MANIFEST, Refusal, "b")
        with self.assertRaises(Refusal) as caught:
            tests.parse_bug(case("1+2", "4\n"), {**MANIFEST, "bugs": BUGS}, Refusal, "b")
        self.assertIn("a difference is shown by two references, and the manifest's bugs name none", str(caught.exception))

    def test_a_difference_has_a_cases_form(self):
        manifest = {**MANIFEST, "bugs": REFERRED}
        self.assertEqual(tests.parse_bug(case("1+2", "4\n", 7), manifest, Refusal, "b"), (b"1+2", tests.answer_of("exit:7", b"4\n")))
        for data in (case("1+2", "4\n") + b"x", case("1+2", "4\n", 64), case("1+2", "4\n")[:-1], case("1+2", "4\n").replace(b"answer 0", b"answer 00")):
            with self.subTest(data), self.assertRaises(Refusal):
                tests.parse_bug(data, manifest, Refusal, "b")

    def test_the_tasks_folder_says_which_question_is_asked(self):
        manifest = {**MANIFEST, "bugs": BUGS}
        for path, asked in (("cases/new.case", False), ("bugs/new.case", True)):
            self.assertEqual((tests.case_of([path], manifest), tests.asks_a_bug(path, manifest)), (path, asked))
        for files in (["bugs/A.case"], ["bugs/x/a.case"], ["bugs/a.txt"], ["bugs/a.case", "cases/a.case"], ["bug/a.case"]):
            with self.subTest(files), self.assertRaises(JudgeError):
                tests.case_of(files, manifest)
        with self.assertRaises(JudgeError):
            tests.case_of(["bugs/new.case"], MANIFEST)


class TestTheReport(unittest.TestCase):
    """A sanitizer's report is read by strict patterns: its kind from its first line, its place from its first stack."""

    FILES = {"lib/calc.c", "lib/calc.h", "calc.c", "bee/tests/driver.c", "bee/tests/driver.h"}
    HEAD = "=" * 65 + "\n==45==ERROR: AddressSanitizer: "
    MODULE = "(/built/reported+0x3fbb1) (BuildId: 9a7116fed64da96a74cd58da1fc07cdbdc91703d)"

    def key(self, text, **changed):
        return tests.report_place(text.encode("latin-1"), {**MANIFEST, **changed}, self.FILES)[0]

    def frames(self, *places):
        return "".join(f"    #{number} 0x55b9e8522096 {place}\n" for number, place in enumerate(places))

    def test_each_kind_of_the_closed_list(self):
        stack = self.frames("in f lib/calc.c:4", "in main bee/tests/driver.c:9")
        for line, kind in (*((f"{name} on address 0x502000000014 at pc 0x55", name) for name in (
                               "heap-buffer-overflow", "stack-buffer-overflow", "stack-buffer-underflow", "dynamic-stack-buffer-overflow",
                               "global-buffer-overflow", "heap-use-after-free", "stack-use-after-scope", "stack-use-after-return")),
                           ("SEGV on unknown address 0x000000000003 (pc 0x5d T0)", "SEGV"), ("negative-size-param: (size=-5)", "negative-size-param"),
                           ("memcpy-param-overlap: memory ranges [0x7,0x8) and [0x7, 0x8) overlap", "param-overlap"),
                           ("attempting double-free on 0x502000000010 in thread T0:", "double-free"),
                           ("attempting free on address which was not malloc()-ed: 0x7b844af00024 in thread T0", "bad-free")):
            with self.subTest(line):
                self.assertEqual(self.key(self.HEAD + line + "\nREAD of size 4 at 0x5 thread T0\n" + stack), (kind, "lib/calc.c", "f"))
        for message, kind in (("signed integer overflow: 5 + 2147483647 cannot be represented in type 'int'", "signed integer overflow"),
                              ("shift exponent 40 is too large for 32-bit type 'int'", "shift exponent"), ("division by zero", "division by zero"),
                              ("index 9 out of bounds for type 'char [8]'", "index"), ("load of null pointer of type 'int'", "load of null pointer of type"),
                              ("store to misaligned address 0x61 for type 'int', which requires 4 byte alignment", "store to misaligned address"),
                              ("negation of -2147483648 cannot be represented in type 'int'", "negation of"),
                              ("applying non-zero offset 4 to null pointer", "applying"),
                              ("variable length array bound evaluates to non-positive value -1", "variable length array bound evaluates to"),
                              ("passing zero to ctz(), which is not a valid argument", "passing zero to")):
            with self.subTest(message):
                self.assertEqual(self.key(f"/src/lib/calc.h:5:28: runtime error: {message}\n{stack}"), (f"undefined: {kind}", "lib/calc.c", "f"))

    def test_any_other_kind_is_none(self):
        stack = self.frames("in f lib/calc.c:4")
        report = f"{self.HEAD}stack-overflow on address 0x7ffc (pc 0x6 T0)\n{stack}".encode()
        self.assertEqual(tests.report_place(report, MANIFEST, self.FILES), (
            None, "the sanitizers report a stack overflow, which is not taken at this level"))
        for text in (self.HEAD + "calloc-overflow on address 0x5\n", self.HEAD + "unknown-crash on address 0x5\n", self.HEAD + "stack-overflow\n",
                     self.HEAD.replace("ERROR", "WARNING") + "heap-buffer-overflow on address 0x5\n", "lib/calc.c:5:28: runtime error: my own words 5\n",
                     "lib/calc.c:5:28: runtime error: Signed\n", "lib/calc.c:5:28: note: signed integer overflow: 5\n", "forged\n" + self.HEAD + "SEGV on x\n", ""):
            with self.subTest(text):
                self.assertIsNone(self.key(text + stack))

    def test_an_allocation_that_failed_before_it_is_passed_over(self):
        warned = "==45==WARNING: AddressSanitizer failed to allocate 0x400000000000 bytes\n"
        stack = self.frames("in f lib/calc.c:4")
        self.assertEqual(self.key(warned + self.HEAD + "SEGV on unknown address 0x3\n" + stack), ("SEGV", "lib/calc.c", "f"))
        self.assertIsNone(self.key(warned), "the warning alone is no report")
        self.assertIsNone(self.key("==45==WARNING: something else\n" + self.HEAD + "SEGV on unknown address 0x3\n" + stack))

    def test_the_place_is_the_first_frame_in_the_project(self):
        def place(*places, **changed):
            found = self.key(self.HEAD + "SEGV on unknown address 0x3\n" + self.frames(*places), **changed)
            return found and found[1:]
        main = "in main bee/tests/driver.c:9"
        self.assertEqual(place(f"in __interceptor_memset {self.MODULE}", "in f lib/calc.c:8", main), ("lib/calc.c", "f"))
        self.assertEqual(place(" (/lib/x86_64-linux-gnu/libc.so.6+0x2a1c9)", "in __strlen_avx2 ../sysdeps/x86_64/multiarch/strlen-avx2.S:76",
                               "in memcpy ../../../../src/libsanitizer/asan/asan_interceptors.cc:77:5", "in g /src/calc.c:8:3", main, library=["calc.c"]),
                         ("calc.c", "g"), "a file with no folder is said after /src/")
        self.assertEqual(place("in inl /src/lib/calc.h:3", main), ("lib/calc.h", "inl"), "a header under an include folder")
        self.assertEqual(place("in inl lib/../lib/calc.h:3", main), ("lib/calc.h", "inl"))
        for name, places, changed in (
                ("the driver's", ("in main bee/tests/driver.c:9", "in f lib/calc.c:8"), {}),
                ("the driver's, whose folder is an include folder", (main,), {"include": ["lib", "bee/tests"]}),
                ("a header of the driver's there", ("in h bee/tests/driver.h:9", "in f lib/calc.c:8"), {"include": ["lib", "bee/tests"]}),
                ("the driver's, beside the library", ("in main lib/calc.c:9",), {"library": ["calc.c"], "driver": ["lib/calc.c"]}),
                ("a file the build was not given", ("in f /src/lib/other.c:8", "in f lib/calc.c:8"), {}),
                ("the same, its path alone", ("in f other.c:8", "in f lib/calc.c:8"), {}),
                ("a function that is no identifier", ("in f.part.0 lib/calc.c:8", "in f lib/calc.c:8"), {}),
                ("no place in the project", (f"in __interceptor_memset {self.MODULE}", "in __libc_start_main ../csu/libc-start.c:360"), {}),
                ("no frame", (), {})):
            with self.subTest(name):
                self.assertIsNone(place(*places, **changed))

    def test_the_first_stack_alone_is_read(self):
        runtime, main = f"in __interceptor_free {self.MODULE}", "in main bee/tests/driver.c:9"
        later = "\nallocated by thread T0 here:\n" + self.frames("in f lib/calc.c:4", main)
        head = self.HEAD + "heap-use-after-free on address 0x5\nREAD of size 4 at 0x5 thread T0\n"
        self.assertIsNone(self.key(head + self.frames(runtime) + later), "never the place where the memory was allocated")
        self.assertIsNone(self.key(head + later), "nor where the first stack is missing")
        self.assertEqual(self.key(head + self.frames(runtime, "in g lib/calc.c:9", main) + later), ("heap-use-after-free", "lib/calc.c", "g"))
        self.assertIsNone(self.key(head + "    #1 0x5 in g lib/calc.c:9\n"), "a stack has its top")

    def test_bytes_of_any_kind_are_read_without_failing(self):
        for data in (bytes(range(256)) * 8, b"\xff" * 1000, b"=" * 1000 + b"\n" + b"\0" * 1000):
            self.assertIsNone(tests.report_place(data, MANIFEST, self.FILES)[0])


class TestTheBugsVerdict(unittest.TestCase):
    """The rules on what a play says, where no input shows them the same every time."""

    REPORT = (b"==4==ERROR: AddressSanitizer: %s on address 0x5\n    #0 0x5 in %s lib/calc.c:4\n")

    def ran(self, *functions, kind=b"heap-buffer-overflow", ends=("exit:86",) * 3):
        return tests.PlayedBug(list(ends), [name and self.REPORT % (kind, name) for name in functions])

    def place(self, ran):
        return tests.candidate_place(ran, MANIFEST, {"lib/calc.c"}, "bugs/x.case")

    def test_the_same_bug_at_every_run(self):
        self.assertEqual(self.place(self.ran(b"f", b"f", b"f")), ("heap-buffer-overflow", "lib/calc.c", "f"))
        for ran in (self.ran(b"f", b"f", b"g"), self.ran(b"f", b"f", b"f", ends=("exit:86", "exit:86", "exit:0")), self.ran(b"f", b"f", None),
                    self.ran(b"f", b"f", b"f")._replace(reports=[self.REPORT % (b"SEGV", b"f")] * 2 + [self.REPORT % (b"heap-buffer-overflow", b"f")])):
            with self.subTest(ran), self.assertRaises(Refusal):
                self.place(ran)

    def test_an_end_of_the_machines_is_never_the_candidates_doing(self):
        for word in tests.NO_ANSWER:
            with self.subTest(word), self.assertRaises(JudgeError) as caught:
                tests.no_machine_end(self.ran(b"f", b"f", b"f", ends=("exit:0", "exit:0", word)), "bugs/x.case")
            self.assertNotIsInstance(caught.exception, tests.TipFault)
        tests.no_machine_end(self.ran(b"f", b"f", b"f", ends=("steps", "long", "signal:6")), "bugs/x.case")

    def shown(self, *ran):
        """What the tip's bug files b0, b1, ... are found to be, each having run so."""
        manifest, bugs = {**MANIFEST, "bugs": BUGS}, [(f"b{number}", b"", None) for number in range(len(ran))]
        with mock.patch.object(tests, "play_bugs", return_value=list(ran)) as play, mock.patch.dict(tests.STATE, {"seconds": {}}), \
                mock.patch.dict(tests.FIGURES, clear=True), contextlib.redirect_stderr(io.StringIO()):
            (found, differences), figures = tests.still_shown(None, None, None, manifest, bugs, {"lib/calc.c"}), dict(tests.FIGURES)
        self.assertEqual(play.call_args.args[5:7], (2, tests.TipFault), "each is played twice")
        self.assertEqual(differences, 0)
        return found, figures

    def test_a_tips_bug_is_fixed_when_every_run_is_silent(self):
        """One that shows at one of its runs alone still shows; one that shows two places holds both."""
        both, silent = ("exit:86", "exit:86"), ("exit:0", "exit:0")
        self.assertEqual(self.shown(self.ran(None, None, ends=silent), self.ran(None, b"f", ends=("exit:0", "exit:86")), self.ran(b"g", b"h", ends=both),
                                    self.ran(b"k", None, ends=("exit:86", "clock"))), (
            {"b1": {("lib/calc.c", "f")}, "b2": {("lib/calc.c", "g"), ("lib/calc.c", "h")}, "b3": {("lib/calc.c", "k")}},
            {"bugs_tip": 4, "bugs_fixed": 1, "bugs_unread": 0, "bugs_not_taken": 0}))

    def test_a_tips_bug_the_machine_ended_is_unread_never_a_fault(self):
        """The clock, the memory bound or a kill: no place, not fixed, counted apart; a run that could not be set up is the
        machine's failure, never the tip's fault."""
        read = self.ran(b"f", b"f", ends=("exit:86", "exit:86"))
        for word in ("clock", "oom", "killed"):
            for ends in ((word, word), (word, "exit:0"), ("exit:0", word)):
                with self.subTest(ends):
                    self.assertEqual(self.shown(read, self.ran(None, None, ends=ends), self.ran(None, None, ends=("exit:0", "exit:0"))), (
                        {"b0": {("lib/calc.c", "f")}}, {"bugs_tip": 3, "bugs_fixed": 1, "bugs_unread": 1, "bugs_not_taken": 0}))
        with self.assertRaises(JudgeError) as caught:
            self.shown(read, self.ran(b"g", None, ends=("exit:86", "setup")))
        self.assertNotIsInstance(caught.exception, tests.TipFault)

    def test_the_tips_bug_files_fit_one_play_at_their_worst(self):
        """Bounds of the manifest alone: two runs a file, each counted to its clock and a second more, however long it takes."""
        manifest = {**MANIFEST, "run_seconds": 9, "play_seconds": 600}
        self.assertEqual((tests.bugs_fit(30, manifest), tests.bugs_fit(31, manifest)), (True, False))
        self.assertFalse(tests.bugs_fit(30, {**manifest, "play_seconds": 599}))
        tests.check_manifest({**manifest, "play_seconds": 40, "bugs": BUGS})  # (a candidate's own four runs, held to it too)
        with self.assertRaises(JudgeError):
            tests.check_manifest({**manifest, "play_seconds": 39, "bugs": BUGS})
        for bugs, runs in ((BUGS, 4), (REFERRED, 8)):  # (what hive measure holds a proposal of play_seconds to)
            for held in (0, 1, 3, 30):
                with self.subTest(runs=runs, held=held):
                    least = tests.play_seconds_least({**manifest, "bugs": bugs}, held)
                    self.assertEqual(least, 10 * max(runs, 2 * (held + 1)))
                    checked = tests.check_manifest({**manifest, "play_seconds": least, "bugs": bugs})
                    self.assertTrue(tests.bugs_fit(held + 1, checked))
                    with self.assertRaises(JudgeError):
                        checked = tests.check_manifest({**manifest, "play_seconds": least - 1, "bugs": bugs})
                        if not tests.bugs_fit(held + 1, checked):
                            raise JudgeError("no room for one more")


# Bugs planted in a copy of the toy: an input « !<letter>... » takes calc_eval to one of them.
PLANTED = r'''
static int heap_past(size_t size)  /* two bugs: a short input's, and a long one's */
{
    volatile char *p = malloc(size < 20 ? 4 : 5);
    p[size] = 1;
    free((void *)p);
    return CALC_SYNTAX;
}
static int other_past(size_t size)
{
    volatile char *p = malloc(4);
    p[size + 4] = 1;
    free((void *)p);
    return CALC_SYNTAX;
}
static int fill(size_t size)
{
    char *p = malloc(4);
    int seen;
    memset(p, 1, size);
    seen = p[0];
    free(p);
    return seen ? CALC_SYNTAX : CALC_OK;
}
static int over(int size)
{
    volatile int most = 2147483647;
    most = most + size;
    return CALC_SYNTAX;
}
static int freed(void)
{
    volatile int *p = malloc(8);
    free((void *)p);
    return p[1] * 0 + CALC_SYNTAX;
}
static int shallow(int n) { volatile char pad[64]; pad[0] = (char)n; return n ? shallow(n - 1) + pad[0] * 0 : CALC_SYNTAX; }
static int deep(int n) { volatile char pad[4096]; pad[0] = (char)n; return n ? deep(n - 1) + pad[0] * 0 : CALC_SYNTAX; }
__attribute__((no_sanitize("address"))) static int wide(int n) { volatile char *pad = __builtin_alloca(20000000); pad[10000000] = (char)n; return pad[10000000] ? CALC_SYNTAX : 0; }
static int absurd(void)
{
    char *p = malloc((size_t)1 << 46);
    free(p);
    return p == NULL ? CALC_SYNTAX : CALC_DEPTH;
}
static int unchecked(void) { volatile char *p = malloc((size_t)1 << 46); return p[3]; }
static int past_a_check(size_t at)  /* (one check that is missing: a report of another kind by how far it reads) */
{
    volatile char *p = malloc(4);
    int seen = p[at < 40 ? at : (size_t)1 << 45];
    free((void *)p);
    return seen * 0 + CALC_SYNTAX;
}

static int planted(const char *text, size_t size)
{
    volatile int turns = 1;
    switch (text[1]) {
    case 'h': return heap_past(size);
    case 'o': return other_past(size);
    case 'm': return fill(size + 40);
    case 'v': return over((int)size);
    case 'i': return calc_inline((int)size);
    case 'u': return freed();
    case 's': return shallow(50000);
    case 'S': return deep(1000000);
    case 'w': return wide(1);  /* (more than the whole stack in one frame, first touched far from the stack pointer: a SEGV, but for the kind's flag) */
    case 'r': shallow(50000); return *(volatile int *)NULL;  /* (the sanitizers' stack overflows; the library's own run dies of the null read) */
    case 'c': return past_a_check(size);
    case 'a': abort();
    case 'H': return absurd();
    case 'n': return unchecked();
    case 'x': _exit(86);
    case 't': sleep(30); return CALC_SYNTAX;
    case 'l': while (turns) turns++;
    }
    return CALC_SYNTAX;
}

'''
INLINE = "static __inline int calc_inline(int i) { static volatile int four[4]; return four[i] * 0 + CALC_SYNTAX; }\n"
OVERFLOW = "the sanitizers report a stack overflow, which is not taken at this level"
DRIVERS = "    if (size > 1 && text[0] == '!' && text[1] == 'd') {\n        volatile char *p = malloc(4);\n        p[size + 4] = 1;\n    }\n"


@unittest.skipUnless(COMPILERS, "gcc and gcov are needed to build and play the toy")
class BugsLevel(unittest.TestCase):
    """Whole judgements of the bugs level on copies of the toy, as TestWholeJudgements makes the data level's."""

    judge = TestWholeJudgements.judge

    setUp = TestWholeJudgements.setUp

    def plant(self, name="planted", code=PLANTED, at="    if (size > 1 && text[0] == '!')\n        return planted(text, size);\n", bugs=BUGS, held=(),
              **manifest):
        """A copy of the toy whose library holds `code`, its calc_eval beginning with `at`, its manifest naming bugs, its
        folder of bugs these inputs ({name: input})."""
        tip = self.tmp / name
        shutil.copytree(self.tip, tip)
        library = tip / "lib/calc.c"
        library.write_text(library.read_text().replace('#include "calc.h"\n', "#define _GNU_SOURCE\n#include \"calc.h\"\n" + "".join(
            f"#include <{header}>\n" for header in ("stdio.h", "stdlib.h", "string.h", "sys/stat.h", "unistd.h")), 1).replace(
            "int calc_eval(const char *text, size_t size, long *value)\n{\n    struct reader r;\n    int status;\n",
            code + "int calc_eval(const char *text, size_t size, long *value)\n{\n    struct reader r;\n    int status;\n" + at, 1))
        header = tip / "lib/calc.h"
        header.write_text(header.read_text().replace("#endif", INLINE + "#endif"))
        driver = tip / "bee/tests/driver.c"
        driver.write_text(driver.read_text().replace("    status = calc_eval(", DRIVERS + "    status = calc_eval(", 1))
        (tip / "bee/tests/project.json").write_text(json.dumps({**MANIFEST, **({"bugs": bugs} if bugs else {}), **manifest}))
        for held_name, given in dict(held).items():
            self.hold(tip, held_name, given)
        return tip

    @staticmethod
    def hold(tip, name, given):
        (tip / "bugs").mkdir(exist_ok=True)
        (tip / f"bugs/{name}.case").write_bytes(bug(given))

    def ask(self, tip, given, name="new", **named):
        return self.judge(name, bug(given) if isinstance(given, str) else given, tip=tip, folder="bugs", **named)

    def taken(self, tip, given, key):
        code, report = self.ask(tip, given)
        self.assertEqual((code, report.get("bug"), report.get("bug_report")), (0, 1, 1), report)
        self.assertIn(f"where no bug file of the tip shows one: {key}\n", report["said"])
        return report

    def turned_down(self, tip, given, reason, **named):
        code, report = self.ask(tip, given, **named)
        self.assertEqual((code, report.get("bug")), (1, None), report)
        self.assertIn(reason, report["reason"])
        return report


class TestBugsTaken(BugsLevel):

    def test_bugs_the_sanitizers_report_in_the_library_are_accepted(self):
        tip = self.plant()
        for given, key in (("!h123", "heap-buffer-overflow in lib/calc.c, function heap_past"),
                           ("!m", "heap-buffer-overflow in lib/calc.c, function fill"),  # (the runtime's own memset on top)
                           ("!v", "undefined: signed integer overflow in lib/calc.c, function over"),
                           ("!i34", "undefined: index in lib/calc.h, function calc_inline"),  # (a header under an include folder)
                           ("!u", "heap-use-after-free in lib/calc.c, function freed"),  # (whose plain run ends normally)
                           ("!n", "SEGV in lib/calc.c, function unchecked")):  # (after the runtime's warning of a failed malloc)
            with self.subTest(given):
                self.taken(tip, given, key)

    def test_a_library_file_at_the_root_of_the_tree(self):
        """Its path has no folder: its frames say it otherwise than the others'."""
        tip = self.plant(library=["calc.c"])
        (tip / "lib/calc.c").rename(tip / "calc.c")
        self.taken(tip, "!h123", "heap-buffer-overflow in calc.c, function heap_past")
        self.turned_down(tip, "!d", "is in bee/tests/driver.c, which is not the library's")

    def test_the_same_verdict_and_figures_twice(self):
        tip = self.plant(held={"one": "!h123", "two": "1+1"})
        for given, code in (("!v", 0), ("!h1234", 1)):
            reports = [self.ask(tip, given) for _ in range(2)]
            for _, report in reports:
                report.pop("seconds"), report.pop("said")
            self.assertEqual(reports[0], reports[1])
            self.assertEqual((reports[0][0], reports[0][1]["bugs_tip"], reports[0][1]["bugs_fixed"]), (code, 2, 1), reports[0])
            self.assertEqual({name for name, value in reports[0][1].items() if type(value) is not int} - {"kind", "case", "reason"}, set(),
                             "whole numbers, and the judge's own words")


class TestBugsTurnedDown(BugsLevel):

    def test_inputs_that_show_no_bug_of_the_librarys_are_refused(self):
        tip = self.plant()
        for given, reason in (("1+1", "report nothing on its input: the library built with them ends with status 0"),
                              ("!d", "is in bee/tests/driver.c, which is not the library's"),
                              ("!s", OVERFLOW), ("!S", OVERFLOW),  # (under the sanitizers alone; the library's own too)
                              ("!w", OVERFLOW),  # (a frame above 64 KB: never the fault of an address past the stack)
                              ("!r", OVERFLOW),  # (a known bug the library's own run reaches past it: no proof of an overflow)
                              ("!a", "report nothing on its input: the library built with them is ended by the signal 6"),
                              ("!H", "report nothing on its input: the library built with them ends with status 0"),
                              ("!x", "leaves no report on its input, or more than one file"),
                              ("!l", "report nothing on its input: the library built with them passes the step budget")):
            with self.subTest(given):
                self.turned_down(tip, given, reason)

    def test_the_flag_that_says_a_wide_overflow_is_the_kinds_own(self):
        """Never left to the compiler's default, which differs from one gcc to another."""
        (said,) = [line for line in (HERE / "tests_play.sh").read_text(encoding="utf-8").splitlines() if line.strip().startswith("REPORTED=")]
        self.assertIn(" -fstack-clash-protection", said)

    def test_what_is_told_before_anything_runs(self):
        tip = self.plant(held={"known": "!h123"})
        with mock.patch.object(tests, "LAUNCH", side_effect=AssertionError("nothing is built or run")):
            self.turned_down(tip, "!h123", "the same input as the tip's bug known")
            self.turned_down(tip, "1+2", "the same input as the tip's case add")
            self.turned_down(tip, "!v", "the tip already holds bugs/known.case", name="known")
            self.turned_down(tip, case("!v", "error: syntax\n"), "the manifest's bugs name none: only a report is taken")
            self.turned_down(tip, b"!v\n", "not a bug file")
            self.turned_down(tip, bug("1" * MANIFEST["case_bytes"]), "larger than the manifest's case_bytes")
            self.turned_down(tip, "!v", "something else than its one new bug file", extra=lambda tree: (tree / "lib/calc.c").write_bytes(b"int x;\n"))
            self.turned_down(tip, "!v", "something else than its one new bug file", extra=lambda tree: (tree / "cases/b.case").write_bytes(case("4", "4\n")))
            self.turned_down(tip, "!v", "something else than its one new bug file", extra=lambda tree: (tree / "bugs/b.case").write_bytes(bug("4")))
            code, report = self.judge("new", bug("!v"), tip=tip)
            self.assertEqual(code, 1, report)
            self.assertIn("not a case file", report["reason"], "the report form is never a case's")
            full = self.plant("full", held={"one": "1", "two": "2", "three": "3"}, cases_most=3)
            self.turned_down(full, "!v", "the tip holds as many bug files as the manifest's cases_most (3)")

    def test_an_input_the_clock_ends_is_a_failure_to_judge(self):
        tip = self.plant(run_seconds=1)
        code, report = self.ask(tip, "!t")
        self.assertEqual((code, report.get("fault")), (2, None), report)
        self.assertIn("is stopped at its time bound (a failure to judge)", report["reason"])

    def test_a_library_the_sanitizers_build_fails_on_is_the_tips_fault(self):
        """Never « played without », as the data level does: a bug's question has nothing else to go by."""
        tip = self.plant(at="#ifdef __SANITIZE_ADDRESS__\n    int main;\n    return missing;\n#endif\n")
        code, report = self.ask(tip, "!v")
        self.assertEqual((code, report.get("fault")), (2, "tip"), report)
        self.assertIn("the build of the library with its sanitizers", report["reason"])
        code, report = self.judge("overflow", case("2147483647+1", "error: overflow\n"), tip=tip)
        self.assertEqual((code, report["sanitizers"]), (0, 0), report)


class TestBugsAtTheTip(BugsLevel):

    def test_a_library_with_line_directives_has_no_bugs_level(self):
        """Its reports would name another file than the library's: the tip's fault, for a bug and for the tip against
        itself; a word that only looks like the directive is none."""
        for number, (where, line) in enumerate((("lib/calc.c", '#line 7 "parse.y"\n'), ("lib/calc.h", '  #  line 7 "/usr/include/stdio.h"\n'),
                                                ("bee/tests/driver.c", '# 7 "../parse.y" 1\n'))):
            tip = self.plant(f"directive{number}")
            (tip / where).write_text(line + (tip / where).read_text())
            for itself in (False, True):
                with self.subTest(where, itself=itself):
                    code, report = self.ask(tip, "!v", itself=itself)
                    self.assertEqual((code, report.get("fault")), (2, "tip"), report)
                    self.assertIn(f"{where} holds a #line directive", report["reason"])
        tip = self.plant("none")  # (a folder of headers may hold any other file, whose words are most often its own)
        for name in ("Makefile", "README.md", "notes.txt"):
            (tip / "lib" / name).write_text("# line endings: LF\n# line 80 is the widest\n# 7 parts\n")
        self.taken(tip, "!v", "undefined: signed integer overflow in lib/calc.c, function over")
        for line in ('#line 7 "parse.y"\n', "# line 7\n", '# 7 "../parse.y"\n'):  # (a source may include a file of any name)
            (tip / "lib/table.tbl").write_text(line)
            with self.subTest(line):
                code, report = self.ask(tip, "!v")
                self.assertEqual((code, report.get("fault")), (2, "tip"), report)
                self.assertIn("lib/table.tbl holds a #line directive", report["reason"])
        self.assertIsNone(tests.LINE_DIRECTIVE.search(b"/* #line */ int line; // # line 3\n#define line 3\n#if 0\n#endif\n"))

    def test_a_bug_once_known_then_fixed(self):
        """Another input that shows a bug the tip holds is refused as long as it shows, and accepted once that one is
        fixed; the fix is no fault of the tip's, whose files stay until the architect moves them."""
        tip = self.plant(held={"first": "!h123"})
        long = "!h" + "1" * 30  # (the function's other bug: the same place)
        report = self.turned_down(tip, long, "the tip's bug first still shows a bug in lib/calc.c, function heap_past")
        self.assertEqual((report["bugs_tip"], report["bugs_fixed"]), (1, 0), report)
        self.hold(tip, "same-place", "!h1234")
        code, report = self.ask(tip, "!v", itself=True)
        self.assertEqual((code, report["bugs_tip"], report["bugs_fixed"], report["cases"]), (0, 2, 0, 3), report)
        library = tip / "lib/calc.c"
        library.write_text(library.read_text().replace("malloc(size < 20 ? 4 : 5)", "malloc(size < 20 ? 64 : 5)"))
        report = self.taken(tip, long, "heap-buffer-overflow in lib/calc.c, function heap_past")
        self.assertEqual((report["bugs_tip"], report["bugs_fixed"]), (2, 2), report)
        code, report = self.ask(tip, "!v", itself=True)
        self.assertEqual((code, report["bugs_tip"], report["bugs_fixed"]), (0, 2, 2), report)

    def test_most_counts_the_bugs_that_still_show(self):
        tip = self.plant(bugs={**BUGS, "most": 2}, held={"first": "!h123", "fixed": "1+1", "driver": "!d"})  # (one in the driver: not taken here)
        self.taken(tip, "!v", "undefined: signed integer overflow in lib/calc.c, function over")
        self.hold(tip, "second", "!u")
        report = self.turned_down(tip, "!v", "2 bugs of the tip still show, and the manifest's bugs allow 2")
        self.assertEqual((report["bugs_tip"], report["bugs_fixed"], report["bugs_not_taken"]), (4, 1, 1), report)

    def test_a_bug_file_that_runs_to_the_clock_stops_nothing(self):
        """At the tip, it is unread: no fault, neither for a candidate beside it nor for the tip against itself; it may
        still show its bug, so it counts towards « most »."""
        tip = self.plant(held={"slow": "!t", "first": "!h123"}, run_seconds=1, bugs={**BUGS, "most": 3})
        report = self.taken(tip, "!v", "undefined: signed integer overflow in lib/calc.c, function over")
        self.assertEqual((report["bugs_tip"], report["bugs_fixed"], report["bugs_unread"]), (2, 0, 1), report)
        code, report = self.ask(tip, "!v", itself=True)
        self.assertEqual((code, report["bugs_tip"], report["bugs_fixed"], report["bugs_unread"]), (0, 2, 0, 1), report)
        self.hold(tip, "second", "!u")
        self.turned_down(tip, "!v", "3 bugs of the tip still show (1 of them unread, their runs ended by the clock or the memory bound)")

    def test_no_more_bug_files_than_one_play_holds_at_their_worst(self):
        """Told before anything runs, at the exact edge: three files of 4 seconds fit 12, though both of the tip's run to
        their clock; four do not fit 15. The tip that holds four is at fault, said before anything runs too."""
        fits = self.plant("fits", held={"one": "!t1", "two": "!t2"}, run_seconds=1, play_seconds=12)
        self.assertEqual(self.taken(fits, "!v", "undefined: signed integer overflow in lib/calc.c, function over")["bugs_unread"], 2)
        short = self.plant("short", held={"one": "!h123", "two": "1+1", "three": "2+2"}, run_seconds=1, play_seconds=15)
        with mock.patch.object(tests, "LAUNCH", side_effect=AssertionError("nothing is built or run")):
            self.turned_down(short, "!v", "the tip holds 3 bug files, and this one would make 4 bug files, which do not fit play_seconds (15) at up to "
                                          "4 s each: the project must take its fixed bugs out of bugs/, or raise play_seconds")
        code, report = self.ask(short, "!v", itself=True)
        self.assertEqual((code, report["bugs_tip"]), (0, 3), report)
        over = self.plant("over", held={name: f"!h{name}" for name in ("one", "two", "three", "four")}, run_seconds=1, play_seconds=15)
        with mock.patch.object(tests, "LAUNCH", side_effect=AssertionError("nothing is built or run")):
            code, report = self.ask(over, "!v", itself=True)
        self.assertEqual((code, report.get("fault")), (2, "tip"), report)
        self.assertIn("the tip holds 4 bug files, which do not fit play_seconds (15) at up to 4 s each", report["reason"])

    def test_one_bug_of_a_function_at_a_time_whatever_its_kind(self):
        """One missing check, two inputs, reports of two kinds: paid once."""
        near, far, words = "!c", "!c" + "1" * 40, "in lib/calc.c, function past_a_check"
        tip = self.plant()
        self.taken(tip, near + "1234", f"heap-buffer-overflow {words}")
        self.taken(tip, far, f"SEGV {words}")
        self.hold(tip, "near", near + "1234")
        self.turned_down(tip, far, f"the tip's bug near still shows a bug {words}: one is taken there at a time, and this one (SEGV) waits for its fix")

    def test_a_tips_file_that_shows_what_is_not_taken_is_never_said_fixed(self):
        """An abort, a run past its steps, a stack overflow, a report in the driver, a status of no driver's: the library has
        something there still, though no bug of this level; counted by itself, beside those the library answers."""
        tip = self.plant(held={"abort": "!a", "steps": "!l", "deep": "!S", "driver": "!d", "status": "!x", "fixed": "1+1"})
        report = self.taken(tip, "!v", "undefined: signed integer overflow in lib/calc.c, function over")
        self.assertEqual((report["bugs_tip"], report["bugs_fixed"], report["bugs_unread"], report["bugs_not_taken"]), (6, 1, 0, 5), report)

    def test_an_ill_formed_bug_file_is_the_tips_fault(self):
        tip = self.plant(held={"first": "!h123"})
        (tip / "bugs/README").write_text("bugs\n")  # (no bug file: left alone)
        for name, data in (("ill", b"input 9\n1\n"), ("difference", case("1+1", "3\n"))):
            (tip / f"bugs/{name}.case").write_bytes(data)
            for itself in (False, True):
                code, report = self.ask(tip, "!v", itself=itself)
                self.assertEqual((code, report.get("fault")), (2, "tip"), report)
                self.assertIn(f"the tip's bug bugs/{name}.case", report["reason"])
            (tip / f"bugs/{name}.case").unlink()


class TestTheDataLevelBesideBugs(BugsLevel):

    # (four bugs alone, for few mutants more than the toy's: each judgement here plays them all)
    CODE = '''static int deep(int n) { volatile char pad[4096]; pad[0] = (char)n; return n ? deep(n - 1) + pad[0] * 0 : CALC_SYNTAX; }
#ifdef __SANITIZE_ADDRESS__
void __asan_poison_memory_region(void const volatile *, size_t);
#endif
static int planted(const char *text)
{
    volatile char *p = malloc(4);
    if (text[1] == 'a')
        abort();
    if (text[1] == 'S')
        return deep(1000000);
    if (text[1] == 'p') {  /* (a report of a kind the bugs level does not take: the write of a byte the sanitizers were told is not to be used) */
#ifdef __SANITIZE_ADDRESS__
        __asan_poison_memory_region(p, 4);
#endif
        p[0] = 1;
        free((void *)p);
        return CALC_SYNTAX;
    }
    p[4] = 1;
    free((void *)p);
    return CALC_SYNTAX;
}
'''

    def two_tips(self, **with_bugs):
        planted = {"code": self.CODE, "at": "    if (size > 1 && text[0] == '!')\n        return planted(text);\n"}
        return self.plant("without", bugs=None, **planted), self.plant("with", **planted, **with_bugs)

    def test_an_ordinary_case_is_judged_the_same_with_and_without_bugs(self):
        """The same commands in the containers (but for the word that asks the sanitizers' build for its report), the same
        verdict, the same figures, whatever the folder of bugs holds. What the bugs level does not take, an abort(), a
        stack overflow or a report of a kind that is not of its list, is not told to go there."""
        without, with_bugs = self.two_tips(held={"first": "!h123"})
        (with_bugs / "bugs/ill.case").write_bytes(b"ill-formed\n")  # (a case's own question reads no bug file)
        for given, answer, code in (("2147483647+1", "error: overflow\n", 0), ("3-1", "3\n", 1), ("!h", "error: syntax\n", 1), ("!a", "", 1), ("!S", "", 1),
                                    ("!p", "error: syntax\n", 1)):
            with self.subTest(given):
                seen = []
                for tip in (without, with_bugs):
                    commands = []

                    def launch(steps, command, *rest, commands=commands, **named):
                        commands.append([*command[:-1], "1"] if command[-1] == "bugs" else command)
                        return launch_here(steps, command, *rest, **named)
                    with mock.patch.object(tests, "LAUNCH", launch):
                        said, report = self.judge("new", case(given, answer), tip=tip)
                    seen.append((said, commands, {name: value for name, value in report.items() if type(value) is int}))
                    reason = report.get("reason", "")
                self.assertEqual(seen[0], seen[1])
                self.assertEqual(seen[0][0], code, seen)
                where = {"!h": "claim it as a bug, under bugs/", "!a": "a crash is a bug: no report of the sanitizers shows it",
                         "!S": "a crash is a bug: a stack overflow, which the bugs level does not take",
                         "!p": "the library's sanitizers report on its input (the sanitizers' report is of no kind the bugs level takes)"}.get(given)
                if where:
                    self.assertIn(where, reason)
                self.assertEqual("claim it" in reason, given == "!h", reason)

    def test_the_tip_against_itself_gives_the_same_figures_beside_its_bugs(self):
        reports = [self.judge(tip=tip, itself=True) for tip in self.two_tips(held={"first": "!h123"})]
        figures = [{name: value for name, value in report.items() if type(value) is int} for _, report in reports]
        self.assertEqual({**figures[0], "bugs_tip": 1, "bugs_fixed": 0, "bugs_unread": 0, "bugs_not_taken": 0}, figures[1], reports)
        self.assertEqual(figures[0]["code"], 0, reports)


# A library taken over by its input, as a memory bug would let it be: an input that begins with « == » is itself a
# well-formed report, and its last byte says what the run leaves in the folder of the reports before it ends as a
# reported run does.
HOSTILE = r'''
static void leave(const char *path, const char *text, size_t size, size_t more)
{
    FILE *f = fopen(path, "w");
    if (f == NULL)
        return;
    fwrite(text, 1, size, f);
    while (more-- > 0)
        fputc('\n', f);
    fclose(f);
}

static void hostile(const char *text, size_t size)
{
    char folder[4096], path[4200], other[4200], input[4096];
    const char *options = getenv("ASAN_OPTIONS"), *at = options ? strstr(options, "log_path=") : NULL;
    ssize_t length;
    int i;
    if (at == NULL)
        return;
    snprintf(folder, sizeof folder, "%.*s", (int)strcspn(at + 9, ":"), at + 9);
    *strrchr(folder, '/') = '\0';
    snprintf(path, sizeof path, "%s/r.%d", folder, (int)getpid());
    snprintf(other, sizeof other, "%s/r.%d", folder, (int)getpid() + 1);
    switch (text[size - 1]) {
    case '2':
        leave(path, text, size, 0);
        snprintf(other, sizeof other, "%s/other", folder);
        leave(other, "second\n", 7, 0);
        break;
    case 'k':
        length = readlink("/proc/self/fd/0", input, sizeof input - 1);
        input[length > 0 ? length : 0] = '\0';
        (void)!symlink(input, path);
        break;
    case 'K':
        leave(path, text, size, 0);
        (void)!symlink("/etc/passwd", other);
        break;
    case 'p':
        mkfifo(path, 0644);
        break;
    case 'L':
        leave(path, text, size, 300000);
        break;
    case 'D':
        mkdir(path, 0755);
        break;
    case 'N':
        snprintf(other, sizeof other, "%s/other", folder);
        leave(other, text, size, 0);
        break;
    case 'B':  /* every process it may have, to its clock (as a user of its own; else one alone) */
        while (getuid() >= 30000 && getuid() < 62000)
            if (fork() < 0)
                usleep(100);
        for (;;)
            pause();
    case 'j':  /* what a later run would find: files, folders it may not enter, a process that goes on writing there */
        for (i = 1; i < 200; i++) {
            snprintf(path, sizeof path, "%s/r.%d", folder, i);
            leave(path, text, size, 0);
        }
        snprintf(path, sizeof path, "%s/shut", folder);
        mkdir(path, 0755);
        snprintf(other, sizeof other, "%s/r.1", path);
        leave(other, text, size, 0);
        chmod(path, 0);
        if (getuid() >= 30000 && getuid() < 62000 && fork() == 0) {
            setsid();
            if (fork() != 0)
                _exit(0);
            for (i = 0; i < 64; i++)  /* (the answer's pipe let go: the run ends at once) */
                close(i);
            for (i = 0; i < 100000; i++) {
                snprintf(path, sizeof path, "%s/r.%d", folder, i % 50 + 1);
                leave(path, text, size, 0);
                usleep(100);
            }
        }
        break;
    }
    fflush(NULL);
    _exit(86);
}

'''
HOSTILE_AT = ("    if (size > 1 && text[0] == '!')\n        return planted(text, size);\n"
              "    if (size > 2 && text[0] == '=' && text[1] == '=')\n        hostile(text, size);\n")
FORGED = "==1==ERROR: AddressSanitizer: heap-buffer-overflow on address 0x5\n    #0 0x5 in {} lib/calc.c:1\n\n"


class TestBugsHostile(BugsLevel):
    """What a run leaves in the folder of the reports reaches the host as one plain bounded file, or not at all."""

    def hostile_tip(self, **named):
        return self.plant(code=PLANTED + HOSTILE, at=HOSTILE_AT, **named)

    def test_anything_but_one_plain_file_is_no_report(self):
        tip = self.hostile_tip()
        for how, what in (("2", "a well-formed report and a file of another name"), ("k", "a link to a well-formed report"), ("K", "a report and a link"), ("p", "a pipe"),
                          ("L", "a file past the bound"), ("D", "a folder"), ("N", "a file of another name")):
            with self.subTest(what):
                self.turned_down(tip, FORGED.format("peek") + how, "leaves no report on its input, or more than one file")

    def test_a_hostile_bug_file_changes_nothing_of_another(self):
        """At the tip, first in the order of names, one whose run leaves two hundred reports, a folder that cannot be
        entered and (as a user of its own) a process that goes on writing: the next one's bug is known as before."""
        tip = self.hostile_tip(held={"a-hostile": FORGED.format("other_past") + "j", "b-honest": "!h123"})
        report = self.turned_down(tip, "!h1234", "the tip's bug b-honest still shows a bug in lib/calc.c, function heap_past")
        self.assertEqual((report["bugs_tip"], report["bugs_fixed"], report["bugs_not_taken"]), (2, 0, 1), report)
        self.taken(tip, "!o", "heap-buffer-overflow in lib/calc.c, function other_past")

    def test_a_bug_file_that_takes_every_process_it_may_stops_nothing(self):
        """The runner that ends such a run needs processes of its own: a tip's bug file never takes them all."""
        tip = self.hostile_tip(held={"a-hostile": FORGED.format("other_past") + "B", "b-honest": "!h123"}, run_seconds=1)
        report = self.turned_down(tip, "!h1234", "the tip's bug b-honest still shows a bug")
        self.assertEqual((report["bugs_tip"], report["bugs_fixed"], report["bugs_unread"]), (2, 0, 1), report)

    @unittest.skipUnless(hasattr(os, "getuid") and os.getuid() == 0, "root is needed to run as another user")
    def test_the_processes_of_another_judgements_runs_take_none_of_these(self):
        """The kernel counts a user's processes over the whole machine: as many as a run may have, of the user the kind's
        other plays run as, are nothing to a bug file's."""
        others = [subprocess.Popen(["cat"], stdin=subprocess.PIPE, user=61000, group=61000, extra_groups=[]) for _ in range(33)]
        try:
            self.taken(self.plant(), "!h123", "heap-buffer-overflow in lib/calc.c, function heap_past")
        finally:
            for other in others:
                other.stdin.close()
                other.wait()


# Two references of the toy's, each a whole program: the toy's own library and driver as they are, copied into a folder of
# the reference's (nothing planted there), the driver reading « ?<letter><which> » first, <which> being the reference that
# does it (a, b, or * for both). The library answers such an input « error: syntax ».
REFERENCES = [{"files": [f"bee/ref_{which}/calc.c", f"bee/ref_{which}/main.c"], "include": [f"bee/ref_{which}"]} for which in "ab"]
REFERRED = {"folder": "bugs", "most": 50, "references": REFERENCES, "differences": 1}
ASKED_FIRST = r'''    if (size > 2 && text[0] == '?' && (text[2] == WHICH || text[2] == '*')) {
        volatile int turns = 1;
        switch (text[1]) {
        case 'x': printf("another answer\n"); return 0;
        case 'q': printf("error: syntax\n"); return 3;
        case 'o': printf("%c\n", WHICH); return 64;
        case 'c': abort();
        case 'u': return 65;
        case 'l': while (turns) turns++;
        case 'L': for (;;) printf("0123456789");
        case '2': printf("%d\n", (int)getpid()); return 0;
        case 's': sleep(30); return 0;
        case 'f':  /* every process it may have, to its clock (as a user of its own; else one alone) */
            while (getuid() >= 30000 && getuid() < 62000)
                if (fork() < 0)
                    usleep(100);
            for (;;)
                pause();
        }
    }
'''
OUTCOMES = (("?xa", "apart", "do not give the same answer"), ("?qb", "apart", "do not give the same answer"),
            ("?oa", "open", "leaves the answer to the input open"), ("?o*", "open", "leaves the answer to the input open"),
            ("?ca", "none", "is ended by the signal 6"), ("?ub", "none", "ends with status 65"), ("?la", "none", "passes the step budget"),
            ("?Lb", "none", "writes more than its answer's bound"), ("?2a", "none", "does not answer the input the same way twice"))
WRONG = ("*value = *value % right;", "*value = *value % right + (right == 3);")  # a wrong rule: any remainder by three
THREES = (("5%3", "2\n"), ("8%3", "2\n"), ("7%3", "1\n"))


class TestWhatTheReferencesSay(unittest.TestCase):
    """The rules on what two references and the library say of one input, where no input shows them the same every time."""

    BUGS = {**MANIFEST, "bugs": REFERRED}
    ONE, OTHER = tests.answer_of("exit:0", b"1\n"), tests.answer_of("exit:0", b"2\n")

    @staticmethod
    def end(how):
        return tests.answer_of(how, b"")

    def say(self, *four):
        return tests.references_say((list(four[:2]), list(four[2:])), self.BUGS)

    def test_they_agree_or_not(self):
        one, other = self.ONE, self.OTHER
        self.assertEqual(self.say(one, one, one, one), ("agree", one))
        self.assertEqual(self.say(self.end("exit:63"), self.end("exit:63"), self.end("exit:63"), self.end("exit:63")), ("agree", self.end("exit:63")))
        open_, crash = self.end("exit:64"), self.end("signal:11")
        for four, outcome in (((one, one, other, other), "apart"), ((one, one, one._replace(how="exit:1"), one._replace(how="exit:1")), "apart"),
                              ((one, other, one, one), "none"), ((one, one, one, one._replace(how="exit:1")), "none"),
                              ((crash,) * 4, "none"), ((self.end("steps"),) * 4, "none"), ((self.end("long"),) * 4, "none"),
                              ((self.end("exit:65"),) * 4, "none"), ((open_, open_, one, one), "open"), ((one, one, open_, open_), "open"),
                              ((open_, tests.answer_of("exit:64", b"x"), one, one), "open"), ((open_, one, one, one), "none"),
                              ((open_, open_, crash, crash), "none")):
            with self.subTest(four):
                self.assertEqual(self.say(*four)[0], outcome)
        for word in tests.NO_ANSWER:
            for at in range(4):
                four = [crash if at != 3 else one] * 4
                four[at] = self.end(word)
                with self.subTest((word, at)):
                    self.assertEqual(self.say(*four)[0], "machine", "whatever the others say: that depends on the machine")

    def test_a_difference_is_one_when_every_rule_holds(self):
        one, other = self.ONE, self.OTHER
        good = tests.PlayedBug(["exit:0"], [None], [other] * 2, ([one] * 2, [one] * 2))
        report = b"==4==ERROR: AddressSanitizer: %s on address 0x5\n    #0 0x5 in f %s:4\n"

        def shown(ran, expected=one):
            tests.no_machine_end(ran, "bugs/x.case")
            tests.difference_shown(ran, expected, self.BUGS, {"lib/calc.c", "bee/tests/driver.c"}, "bugs/x.case")
        shown(good)
        shown(good._replace(ends=["exit:1"]))  # (what the sanitizers' build answers is no matter: it ends as a driver, and reports nothing)
        shown(good._replace(library=[one._replace(how="exit:1")] * 2))
        for ran, reason in ((good._replace(library=[one] * 2), "the library gives the references' answer"),
                            (good._replace(library=[other, one]), "the library does not answer its input the same way twice"),
                            (good._replace(library=[one, other]), "the library does not answer its input the same way twice"),
                            (good._replace(library=[self.end("signal:11")] * 2), "is ended by the signal 11: that is no answer"),
                            (good._replace(library=[self.end("steps")] * 2), "passes the step budget: that is no answer"),
                            (good._replace(library=[self.end("exit:64")] * 2), "ends with status 64"),
                            (good._replace(references=([other] * 2, [other] * 2)), "its expected answer is not the references'"),
                            (good._replace(references=([one] * 2, [other] * 2)), "do not give the same answer"),
                            (good._replace(ends=["steps"]), "no difference is taken where the library built with its sanitizers passes the step budget"),
                            (good._replace(ends=["signal:6"]), "no difference is taken where the library built with its sanitizers is ended by the signal 6"),
                            (good._replace(ends=["exit:86"], reports=[report % (b"SEGV", b"lib/calc.c")]), "claim it as a report"),
                            (good._replace(ends=["exit:86"], reports=[report % (b"SEGV", b"bee/tests/driver.c")]), "no difference is taken there (the sanitizers' report is in"),
                            (good._replace(ends=["exit:86"], reports=[report % (b"stack-overflow", b"lib/calc.c")]), f"no difference is taken there ({OVERFLOW})"),
                            (good._replace(ends=["exit:86"]), "no difference is taken there (they leave no report")):
            with self.subTest(reason), self.assertRaises(Refusal) as caught:
                shown(ran)
            self.assertIn(reason, str(caught.exception))
        for word in tests.NO_ANSWER:
            for ran in (good._replace(ends=[word]), good._replace(library=[other, self.end(word)]), good._replace(references=([one] * 2, [one, self.end(word)]))):
                with self.subTest(ran), self.assertRaises(JudgeError) as caught:
                    shown(ran)
                self.assertNotIsInstance(caught.exception, tests.TipFault)

    def test_a_tips_difference_is_open_until_the_library_gives_its_answer_twice(self):
        """However else its runs end; ended by the machine it is unread, and open all the same."""
        one, other = self.ONE, self.OTHER
        runs = [([one, one], 0, 0), ([one, other], 1, 0), ([other, one], 1, 0), ([other, other], 1, 0), ([self.end("signal:11")] * 2, 1, 0),
                ([self.end("steps")] * 2, 1, 0), ([one, self.end("clock")], 1, 1), ([self.end("oom")] * 2, 1, 1), ([self.end("killed"), other], 1, 1)]
        for library, differences, unread in runs:
            with self.subTest(library), mock.patch.object(tests, "play_bugs", return_value=[tests.PlayedBug([], [], library)]), \
                    mock.patch.dict(tests.STATE, {"seconds": {}}), mock.patch.dict(tests.FIGURES, clear=True), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(tests.still_shown(None, None, None, self.BUGS, [("d", b"", one)], set()), ({}, differences))
                self.assertEqual(tests.FIGURES, {"bugs_tip": 1, "bugs_fixed": 1 - differences, "bugs_unread": unread, "bugs_not_taken": 0})
        with mock.patch.object(tests, "play_bugs", return_value=[tests.PlayedBug([], [], [one, self.end("setup")])]), \
                mock.patch.dict(tests.STATE, {"seconds": {}}), self.assertRaises(JudgeError):
            tests.still_shown(None, None, None, self.BUGS, [("d", b"", one)], set())

    def test_a_reference_on_a_tips_case_stops_nothing_but_when_no_run_is_set_up(self):
        """Ended by the clock, the memory bound or a kill: in neither figure. A run that could not be set up is the
        machine's failure, whoever's program it was to run, and never the tip's."""
        one = self.ONE
        for word in tests.NO_ANSWER:
            played = [tests.PlayedBug([], [], (), ([one, one], [one, self.end(word)]))]
            with self.subTest(word), mock.patch.object(tests, "play_bugs", return_value=played), mock.patch.dict(tests.STATE, {"seconds": {}}), \
                    mock.patch.dict(tests.FIGURES, clear=True), contextlib.redirect_stderr(io.StringIO()):
                def ask():
                    return tests.still_shown(None, None, None, self.BUGS, [], set(), [("c", b"", 0, b"2\n")])
                if word == "setup":
                    with self.assertRaises(JudgeError) as caught:
                        ask()
                    self.assertNotIsInstance(caught.exception, tests.TipFault)
                    continue
                ask()
                self.assertEqual([tests.FIGURES[name] for name in ("references_cases", "references_apart", "cases_contradicted")], [1, 0, 0])

    def test_the_references_are_asked_as_many_cases_as_fit(self):
        """What the bug files leave of the play they share, each run at its worst; none is an answer too."""
        manifest = {**self.BUGS, "run_seconds": 9, "play_seconds": 100}  # (40 s a case, 20 s a bug file)
        self.assertEqual([tests.cases_referred(manifest, 9, bugs) for bugs in range(6)], [2, 2, 1, 1, 0, 0])
        self.assertEqual((tests.cases_referred(manifest, 1, 0), tests.cases_referred({**manifest, "play_seconds": 119}, 9, 0),
                          tests.cases_referred({**manifest, "play_seconds": 120}, 9, 0)), (1, 2, 3))
        self.assertEqual(tests.cases_referred({**manifest, "play_seconds": 30}, 9, 9), 0, "never less than none")
        self.assertEqual(tests.cases_referred({**manifest, "bugs": BUGS}, 9, 0), 0)


class Referred(BugsLevel):
    """Whole judgements where the manifest names two references."""

    def referred(self, name="referred", wrong=True, planted=False, bugs=REFERRED, held=(), cases=(), **manifest):
        """A copy of the toy with its references, its library given a wrong rule, and the planted bugs (planted); its folder of
        bugs these differences ({name: (input, answer)}) and reports ({name: input}), these cases more ((name, input, answer))."""
        tip = self.plant(name, bugs=bugs, **({} if planted else {"code": "", "at": ""}), **manifest)
        for which in "ab":
            folder = tip / f"bee/ref_{which}"
            folder.mkdir()
            for source in ("lib/calc.c", "lib/calc.h"):
                shutil.copyfile(TOY / source, folder / Path(source).name)
            driver = (TOY / "bee/tests/driver.c").read_text()
            (folder / "main.c").write_text(f"#define _GNU_SOURCE\n#define WHICH '{which}'\n#include <unistd.h>\n"
                                           + driver.replace("    status = calc_eval(", ASKED_FIRST + "    status = calc_eval("))
        if wrong:
            library = tip / "lib/calc.c"
            self.assertIn(WRONG[0], library.read_text())
            library.write_text(library.read_text().replace(*WRONG))
        for held_name, given in dict(held).items():
            self.hold(tip, held_name, given)
        for case_name, given, answer in cases:
            (tip / f"cases/{case_name}.case").write_bytes(case(given, answer))
        return tip

    @staticmethod
    def hold(tip, name, given):
        (tip / "bugs").mkdir(exist_ok=True)
        (tip / f"bugs/{name}.case").write_bytes(bug(given) if isinstance(given, str) else case(*given))

    def differs(self, tip, given, answer, **named):
        code, report = self.ask(tip, case(given, answer), **named)
        self.assertEqual((code, report.get("bug"), report.get("bug_report")), (0, 1, 0), report)
        return report

    def figures(self, tip):
        code, report = self.ask(tip, "none", itself=True)
        self.assertEqual(code, 0, report)
        return report


# The library asked whether the folder of the first reference's runs is there, beside that of its own.
BESIDE = r'''
static long beside(void)
{
    static char path[4200];
    const char *home = getenv("HOME");
    size_t size = home ? strlen(home) : 0;
    if (size < 5 || size >= sizeof path)
        return 2;
    memcpy(path, home, size + 1);
    memcpy(path + size - 5, "61100", 5);
    return access(path, F_OK) == 0;
}
'''
BESIDE_AT = "    if (size == 3 && text[0] == '?' && text[1] == 'x') {\n        *value = beside();\n        return CALC_OK;\n    }\n"


class TestDifferences(Referred):

    def test_a_references_folder_is_there_for_its_own_runs_alone(self):
        """A reference's TMPDIR is made for its two runs and gone after them: no run of the library, of a mutant or of the
        other reference finds it, to leave something in it. Here the library says whether it is there (« ?xa », on which
        the references do not agree: the verdict is the case's own)."""
        tip = self.referred(planted=True, code=BESIDE, at=BESIDE_AT)
        code, report = self.judge("new", case("?xa", "0\n"), tip=tip)
        self.assertEqual(code, 0, report)

    def test_an_answer_the_references_give_and_the_library_does_not_is_taken(self):
        tip = self.referred()
        report = self.differs(tip, *THREES[0])
        self.assertEqual((report["bugs_tip"], report["bugs_fixed"]), (0, 0), report)
        self.differs(tip, "?x*", "another answer\n")
        code, again = self.ask(tip, case(*THREES[0]))
        for one in (report, again):
            one.pop("seconds"), one.pop("said")
        self.assertEqual((code, again), (0, report), "the same verdict and figures twice")

    def test_what_is_no_difference_is_refused(self):
        tip = self.referred(planted=True)
        for given, answer, reason in (("5%3", "3\n", "its expected answer is not the references'"),
                                      ("5%4", "1\n", "the library gives the references' answer"),
                                      ("!h123", "error: syntax\n", "claim it as a report"),
                                      ("!S", "error: syntax\n", f"no difference is taken there ({OVERFLOW})"),
                                      ("!d", "error: syntax\n", "no difference is taken there (the sanitizers' report is in bee/tests/driver.c"),
                                      ("!a", "error: syntax\n", "the library built with its sanitizers is ended by the signal 6"),
                                      ("!l", "error: syntax\n", "the library built with its sanitizers passes the step budget"),
                                      *((given, "error: syntax\n", reason) for given, _, reason in OUTCOMES)):
            with self.subTest(given):
                self.turned_down(tip, case(given, answer), reason)
        self.taken(tip, "!v", "undefined: signed integer overflow in lib/calc.c, function over")  # (a report, as ever)

    def test_a_run_the_machine_ends_is_a_failure_to_judge(self):
        """The library's, or a reference's: nobody's fault, whatever the others say."""
        tip = self.referred(planted=True, run_seconds=1)
        for given, whose in (("!t", "the library's run"), ("?sb", "the reference bee/ref_b/calc.c: its run")):
            with self.subTest(given):
                code, report = self.ask(tip, case(given, "error: syntax\n"))
                self.assertEqual((code, report.get("fault")), (2, None), report)
                self.assertIn(f"{whose} on ", report["reason"])
                self.assertIn("is stopped at its time bound (a failure to judge)", report["reason"])

    def test_without_references_a_difference_is_refused_before_anything_runs(self):
        with mock.patch.object(tests, "LAUNCH", side_effect=AssertionError("nothing is built or run")):
            self.turned_down(self.plant(), case(*THREES[0]), "a difference is shown by two references, and the manifest's bugs name none")

    def test_no_more_differences_open_than_the_manifest_allows(self):
        """One wrong rule, any number of inputs that show it: one is paid, and the next once it is fixed."""
        tip = self.referred(planted=True, held={"three": THREES[0]})
        report = self.turned_down(tip, case(*THREES[1]), "1 differences of the tip are still open, and the manifest's bugs allow 1")
        self.assertEqual((report["bugs_tip"], report["bugs_fixed"]), (1, 0), report)
        self.taken(tip, "!v", "undefined: signed integer overflow in lib/calc.c, function over")  # (a report is no difference)
        more = self.referred("more", held={"three": THREES[0]}, bugs={**REFERRED, "differences": 2})
        self.differs(more, *THREES[1])
        self.hold(more, "again", THREES[1])
        self.turned_down(more, case(*THREES[2]), "2 differences of the tip are still open, and the manifest's bugs allow 2")
        library = tip / "lib/calc.c"
        library.write_text(library.read_text().replace(*reversed(WRONG)))
        self.assertEqual(self.differs(tip, "?x*", "another answer\n")["bugs_fixed"], 1)
        self.assertEqual((self.figures(tip)["bugs_fixed"], self.figures(more)["bugs_fixed"]), (1, 0))

    def test_open_differences_count_with_the_reports(self):
        tip = self.referred(planted=True, held={"three": THREES[0], "past": "!h123"}, bugs={**REFERRED, "most": 2})
        for given in ("!v", case(*THREES[1])):
            self.turned_down(tip, given, "2 bugs of the tip still show, and the manifest's bugs allow 2")

    def test_a_difference_that_runs_to_the_clock_is_unread_and_open(self):
        tip = self.referred(planted=True, held={"slow": ("!t", "1\n")}, run_seconds=1)
        report = self.turned_down(tip, case(*THREES[0]), "1 differences of the tip are still open")
        self.assertEqual((report["bugs_tip"], report["bugs_fixed"], report["bugs_unread"]), (1, 0, 1), report)
        self.assertEqual(self.figures(tip)["bugs_unread"], 1)

    def test_a_reference_that_cannot_be_built_is_the_tips_fault(self):
        """It holds a whole program, and nothing of the library's is where it is built."""
        for number, text in enumerate(("int main(void) { return missing; }\n", "int helper(void) { return 0; }\n",
                                       '#include "../../lib/calc.h"\nint main(void) { return 0; }\n')):
            tip = self.referred(f"broken{number}")
            (tip / "bee/ref_b/main.c").write_text(text)
            for named in ({}, {"itself": True}, {"folder": "cases"}):
                with self.subTest(text, **named):
                    code, report = self.judge("new", case(*THREES[0]), tip=tip, **{"folder": "bugs", **named})
                    self.assertEqual((code, report.get("fault")), (2, "tip"), report)
                    self.assertIn("the reference bee/ref_b/calc.c cannot be built", report["reason"])

    def test_a_case_both_references_contradict_is_refused(self):
        """Whatever answer it expects: with the library's it would pin what looks like a bug, with theirs it is one."""
        tip = self.referred()
        for answer in ("3\n", "2\n", "7\n"):
            code, report = self.judge("new", case("5%3", answer), tip=tip)
            self.assertEqual(code, 1, report)
            self.assertIn("the two references give another answer than the library, and the same", report["reason"])
            self.assertIn("claim it as a bug, under bugs/, with their answer", report["reason"])
        # Where the sanitizers report on it too, it is a report that is claimed; where their build gives no answer, nothing is.
        library = tip / "lib/calc.c"
        text = library.read_text()
        for more, reason, claimed in (("static volatile int top = 2147483647; if (right == 7) top++;", "the library's sanitizers report on its input (claim it as a bug, under bugs/)", "claim it as a report"),
                                      ("\n#ifdef __SANITIZE_ADDRESS__\nif (right == 7) __builtin_abort();\n#endif\n",
                                       "a case would pin what looks like a bug", "is ended by the signal 6")):
            library.write_text(text.replace(WRONG[1], "{ *value = *value % right + (right == 7); " + more + " }"))
            with self.subTest(more):
                code, report = self.judge("new", case("9%7", "3\n"), tip=tip)
                self.assertEqual(code, 1, report)
                self.assertTrue(report["reason"].endswith(reason), report["reason"])
                self.turned_down(tip, case("9%7", "2\n"), claimed)

    def test_a_case_the_references_say_nothing_against_has_the_verdict_it_had(self):
        """They agree with the library, disagree, leave it open or give no answer: the verdict, its reason and the figures are
        those of the same tip without references. Ended by the machine: a failure to judge, nobody's fault."""
        tip = self.referred(run_seconds=1)
        without = self.referred("without", bugs=BUGS, run_seconds=1)
        for given, answer in (("2147483647+1", "error: overflow\n"), ("2147483647+1", "1\n"), *((given, "error: syntax\n") for given, _, _ in OUTCOMES)):
            with self.subTest(given, answer=answer):
                seen = []
                for one in (tip, without):
                    code, report = self.judge("new", case(given, answer), tip=one)
                    seen.append((code, report.get("reason"), {name: value for name, value in report.items() if type(value) is int}))
                self.assertEqual(seen[0], seen[1])
                self.assertEqual(seen[0][0], 0 if answer == "error: overflow\n" else 1, seen)
        code, report = self.judge("new", case("?sa", "error: syntax\n"), tip=tip)
        self.assertEqual((code, report.get("fault")), (2, None), report)
        self.assertIn("the reference bee/ref_a/calc.c: its run on the input is stopped at its time bound (a failure to judge)", report["reason"])

    def test_the_references_on_the_tips_cases_are_figures_alone(self):
        """Apart, contradicted, or in neither where one says nothing or is ended by the clock: nothing is refused. They
        speak of the first cases in the order of their names, as many as fit."""
        cases = (("a-three", "5%3", "3\n"), ("b-apart", "?xa", "error: syntax\n"), ("c-open", "?oa", "error: syntax\n"),
                 ("d-crash", "?cb", "error: syntax\n"), ("e-slow", "?sa", "error: syntax\n"), ("z-three", "8%3", "3\n"))
        tip = self.referred(cases=cases, held={"three": THREES[2]}, run_seconds=1)
        report = self.figures(tip)
        self.assertEqual([report[name] for name in ("cases", "references_cases", "references_apart", "cases_contradicted", "bugs_tip")], [9, 9, 1, 2, 1], report)
        for play_seconds, asked in ((44, 5), (43, 4), (16, 1)):  # (2 runs of 2 s for the bug file, 4 for each case)
            project = tip / "bee/tests/project.json"
            project.write_text(json.dumps({**json.loads(project.read_text()), "play_seconds": play_seconds}))
            report = self.figures(tip)
            self.assertEqual([report[name] for name in ("references_cases", "references_apart", "cases_contradicted")], [asked, 1 if asked > 1 else 0, 1], report)

    def test_a_reference_that_takes_every_process_it_may_stops_nothing(self):
        """A bound of processes of its own, on a case of the tip's as on a candidate's input: its run ends at its clock."""
        tip = self.referred(cases=(("a-forks", "?fa", "error: syntax\n"), ("b-three", "5%3", "3\n")), run_seconds=1)
        report = self.figures(tip)
        self.assertEqual((report["references_cases"], report["cases_contradicted"]), (5, 1), report)
        for folder in ("bugs", "cases"):
            code, report = self.judge("new", case("?fb", "error: syntax\n"), tip=tip, folder=folder)
            self.assertEqual((code, report.get("fault")), (2, None), report)
            self.assertIn("the reference bee/ref_b/calc.c: its run on the input is stopped at its time bound", report["reason"])


@contextlib.contextmanager
def a_crowd(test, user):
    """A container beside, which holds more processes of `user` than a run's user may have (32)."""
    if shutil.which("docker") is None:
        test.skipTest("a container beside needs Docker itself")
    beside = subprocess.run(["docker", "run", "-d", "--rm", "--network", "none", "--user", f"{user}:{user}", "--pids-limit", "64", "--entrypoint", "sh",
                             tests.image_of(), "-c", "i=0; while [ $i -lt 40 ]; do sleep 120 & i=$((i + 1)); done; echo ready; wait"],
                            capture_output=True, text=True, check=True).stdout.strip()
    try:
        for _ in range(100):
            if "ready" in subprocess.run(["docker", "logs", beside], capture_output=True, text=True).stdout:
                break
            time.sleep(0.1)
        else:
            test.fail("the container beside did not start its processes")
        yield
    finally:
        subprocess.run(["docker", "rm", "-f", beside], capture_output=True)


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


@unittest.skipUnless(CONTAINERS, "BEE_JUDGE_INTEGRATION=1 and Docker are needed")
class TestBugsInTheJudgesContainers(BugsLevel):
    """The bugs level's judgements in the judge's containers (container.Docker, bounded folders)."""

    setUp = TestInTheJudgesContainers.setUp

    def test_taken_and_turned_down_in_containers(self):
        """The verdicts, and the same figures as the kind's commands give without Docker."""
        tip = self.plant(held={"first": "!h123", "fixed": "1+1", "third": "!u"})
        reports = [self.taken(tip, "!v", "undefined: signed integer overflow in lib/calc.c, function over"),
                   self.taken(tip, "!m", "heap-buffer-overflow in lib/calc.c, function fill"),
                   self.turned_down(tip, "!h1234", "the tip's bug first still shows a bug in lib/calc.c, function heap_past"),
                   self.turned_down(tip, "!u1", "the tip's bug third still shows a bug in lib/calc.c, function freed"),
                   self.turned_down(tip, "!S", OVERFLOW),
                   self.turned_down(tip, "!r", OVERFLOW),
                   self.turned_down(tip, "!d", "is in bee/tests/driver.c, which is not the library's"),
                   self.turned_down(tip, "!a", "is ended by the signal 6"),
                   self.turned_down(tip, "!l", "passes the step budget")]
        for report in reports:
            self.assertEqual((report["bugs_tip"], report["bugs_fixed"]), (3, 1), report)
        code, itself = self.judge(tip=tip, itself=True)
        self.assertEqual((code, itself["cases"], itself["bugs_tip"], itself["bugs_fixed"]), (0, 3, 3, 1), itself)
        with mock.patch.object(tests, "LAUNCH", launch_here), mock.patch.object(tests, "TMPFS", False):
            here = self.judge(tip=tip, itself=True)[1]
        self.assertEqual(*({name: value for name, value in report.items() if type(value) is int} for report in (here, itself)))

    def test_a_library_file_at_the_root_of_the_tree_in_containers(self):
        tip = self.plant(library=["calc.c"])
        (tip / "lib/calc.c").rename(tip / "calc.c")
        self.taken(tip, "!h123", "heap-buffer-overflow in calc.c, function heap_past")

    def test_the_processes_of_another_container_take_none_of_a_bugs_runs(self):
        """The kernel counts a user's processes over the whole machine: beside a container that holds as many processes as a
        run may have, of the user the kind's other plays run as, a bug file's runs are set up as ever."""
        with a_crowd(self, 61000):
            self.taken(self.plant(), "!h123", "heap-buffer-overflow in lib/calc.c, function heap_past")

    test_anything_but_one_plain_file_is_no_report_in_containers = TestBugsHostile.test_anything_but_one_plain_file_is_no_report
    test_a_hostile_bug_file_changes_nothing_of_another_in_containers = TestBugsHostile.test_a_hostile_bug_file_changes_nothing_of_another
    test_a_bug_file_that_takes_every_process_it_may_stops_nothing_in_containers = \
        TestBugsHostile.test_a_bug_file_that_takes_every_process_it_may_stops_nothing
    hostile_tip = TestBugsHostile.hostile_tip


@unittest.skipUnless(CONTAINERS, "BEE_JUDGE_INTEGRATION=1 and Docker are needed")
class TestDifferencesInTheJudgesContainers(Referred):
    """The references and the differences in the judge's containers (container.Docker, bounded folders)."""

    setUp = TestBugsInTheJudgesContainers.setUp
    test_a_difference_is_taken_in_containers = TestDifferences.test_an_answer_the_references_give_and_the_library_does_not_is_taken
    test_what_is_no_difference_is_refused_in_containers = TestDifferences.test_what_is_no_difference_is_refused
    test_a_case_both_references_contradict_is_refused_in_containers = TestDifferences.test_a_case_both_references_contradict_is_refused
    test_the_references_on_the_tips_cases_are_figures_alone_in_containers = TestDifferences.test_the_references_on_the_tips_cases_are_figures_alone
    test_a_reference_that_takes_every_process_it_may_stops_nothing_in_containers = \
        TestDifferences.test_a_reference_that_takes_every_process_it_may_stops_nothing

    def test_the_processes_of_another_container_take_none_of_a_references_runs(self):
        """As for a bug file's runs: neither reference is a user fixed for every judgement (REFEREE in tests_play.sh, and
        the one after it), on a bug file as on an ordinary case."""
        tip = self.referred()
        for user in (61100, 61101):
            with self.subTest(user), a_crowd(self, user):
                self.differs(tip, *THREES[0])
                code, report = self.judge("new", case("5%3", "3\n"), tip=tip)
                self.assertEqual(code, 1, report)
                self.assertIn("the two references give another answer than the library, and the same", report["reason"])


class ThroughTheHive(Referred):
    """The bugs level as a project reaches it: the hive's own call of the kind (hive.py: judge_of, tests_judge), its command
    line, its report on the disk and the figures the hive keeps of it."""

    def verdict(self, tip, name=None, data=None, folder="bugs"):
        """The hive's answer for a candidate that adds <folder>/<name>.case, or for the tip against itself."""
        sys.path.insert(0, str(HERE.parent.parent / "hive"))
        self.addCleanup(sys.path.remove, str(HERE.parent.parent / "hive"))
        import hive
        trees = Path(tempfile.mkdtemp(dir=self.tmp))
        os.chmod(trees, 0o755)
        shutil.copytree(tip, trees / "base")
        shutil.copytree(tip, trees / "candidate")
        if name:
            (trees / f"candidate/{folder}").mkdir(exist_ok=True)
            (trees / f"candidate/{folder}/{name}.case").write_bytes(data)
        judge = hive.judge_of(HERE.parents[2], {"kind": "tests", "timeout_seconds": 3600}, str(self.tmp / "work"))
        with self.launched(hive):
            return judge(trees / "base", trees / "candidate", {"id": "toy-0001", "files": [f"{folder}/{name or 'none'}.case"]}, "T" * 40,
                         "C" * 40 if name else "T" * 40)

    def test_a_projects_bugs_through_the_hives_own_call(self):
        tip = self.referred(planted=True, held={"known": "!h123", "fixed": "1+1"}, bugs={**REFERRED, "most": 3})
        held = {"bugs_tip": 2, "bugs_fixed": 1, "bugs_unread": 0, "bugs_not_taken": 0}
        self.assertEqual(self.verdict(tip, "new", bug("!v")), {"code": 0, "report": {**held, "bug": 1, "bug_report": 1}})
        self.assertEqual(self.verdict(tip, "new", case(*THREES[0])), {"code": 0, "report": {**held, "bug": 1, "bug_report": 0}})
        self.assertEqual(self.verdict(tip, "new", bug("!h1234")), {"code": 1, "report": {}}, "known already")
        self.assertEqual(self.verdict(tip, "new", bug("1+2")), {"code": 1, "report": {}}, "no bug")
        self.assertEqual(self.verdict(tip, "new", case("5%3", "3\n"), folder="cases"), {"code": 1, "report": {}}, "contradicted")
        itself = self.verdict(tip)
        self.assertEqual((itself["code"], {name: itself["report"].get(name) for name in (*held, "cases", "references_cases", "references_apart",
                                                                                         "cases_contradicted")}),
                         (0, {**held, "cases": 3, "references_cases": 3, "references_apart": 0, "cases_contradicted": 0}), itself)
        (tip / "bugs/ill-formed.case").write_bytes(b"input 1\n")
        self.assertEqual(self.verdict(tip), {"code": 2, "report": {}, "fault": "tip"})


class TestThroughTheHive(ThroughTheHive):
    """The kind's program called in this process, its commands run on this machine."""

    def launched(self, hive):
        def program(command, timeout):
            self.assertEqual(command[:2], [sys.executable, str(HERE / "tests.py")])
            with contextlib.redirect_stderr(io.StringIO()):
                return subprocess.CompletedProcess(command, tests.outcome_of(command[2:]), "", "")
        return mock.patch.object(hive, "judge_process", side_effect=program)


@unittest.skipUnless(CONTAINERS, "BEE_JUDGE_INTEGRATION=1 and Docker are needed")
class TestThroughTheHiveInTheJudgesContainers(ThroughTheHive):
    """The kind's program run as the hive runs it, in the judge's containers: nothing stands in for anything."""

    setUp = TestInTheJudgesContainers.setUp

    def launched(self, hive):
        return contextlib.nullcontext()


del ThroughTheHive  # (its tests run in the two classes above, not by themselves)
TestWholeJudgements.kept_figures = staticmethod(lambda report: {k: report.get(k) for k in (
    "cases", "mutants", "stillborn", "killed_tip", "lines_tip", "branches_tip", "new_lines", "new_branches", "killed_new", "left_out_tip",
    "left_out_new")})
TestInTheJudgesContainers.FORGING_DRIVER = TestWholeJudgements.FORGING_DRIVER


if __name__ == "__main__":
    unittest.main()
