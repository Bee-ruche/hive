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


def launch_here(steps, command, mounts, pids, seconds, blame, what):
    """The kind's command run on this machine, without a container: each folder named by its mount point in the command
    is the host's folder (the tests' stand-in for container.Docker, the commands and the verdicts unchanged)."""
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

    def test_the_tips_folder_of_cases_holds_cases_alone(self):
        self.assertEqual([name for name, *_ in tests.tip_cases(str(self.tip), MANIFEST)], ["add", "divide", "nested"])
        (self.tip / "cases/README").write_text("cases\n")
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


@unittest.skipUnless(COMPILERS, "gcc and gcov are needed to build and play the toy")
class TestWholeJudgements(unittest.TestCase):
    """Whole judgements on the toy, the kind's own commands run on this machine (launch_here)."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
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
        """A run stopped by the clock (not by the step budget) is a failure to judge, on whichever side: the tip's case
        (its fault), a mutant on the tip's case (its fault: a kill missed there would make a candidate's case look like it
        kills more), the candidate's case. The driver here sleeps when the library answers 999."""
        tip = self.tmp / "sleeps"
        shutil.copytree(self.tip, tip)
        manifest = json.loads((tip / "bee/tests/project.json").read_text())
        (tip / "bee/tests/project.json").write_text(json.dumps({**manifest, "run_seconds": 1}))
        driver = (tip / "bee/tests/driver.c").read_text()
        (tip / "bee/tests/driver.c").write_text(driver.replace("#include \"calc.h\"\n", "#include \"calc.h\"\n#include <unistd.h>\n").replace(
            "    if (status == CALC_OK)\n", "    if (status == CALC_OK && value == 999)\n        sleep(30);\n    if (status == CALC_OK)\n"))
        code, report = self.judge("slow", case("998+1", "999\n"), tip=tip)
        self.assertEqual((code, report.get("fault")), (2, None), report)
        self.assertIn("stopped at the time bound of one run", report["reason"])
        # « 1000+1 » first at the tip: the mutant « + » made « - » answers 999 and sleeps: never taken for a kill
        (tip / "cases/a-thousand.case").write_bytes(case("1000+1", "1001\n"))  # (first in the order of names)
        code, report = self.judge(tip=tip, itself=True)
        self.assertEqual((code, report.get("fault")), (2, "tip"), report)
        self.assertIn("never a kill", report["reason"])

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

    def judge(self, name, data):
        candidate = self.tmp / "candidate"
        shutil.rmtree(candidate, ignore_errors=True)
        shutil.copytree(self.tip, candidate)
        (candidate / f"cases/{name}.case").write_bytes(data)
        words = ["--tip", str(self.tip), "--candidate", str(candidate), "--task-file", f"cases/{name}.case", "--budget", "3600",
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


TestWholeJudgements.kept_figures = staticmethod(lambda report: {k: report.get(k) for k in (
    "cases", "mutants", "stillborn", "killed_tip", "lines_tip", "branches_tip", "new_lines", "new_branches", "killed_new")})


if __name__ == "__main__":
    unittest.main()
