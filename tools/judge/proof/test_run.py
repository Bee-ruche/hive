"""The proof judge's runner (run.py), against Docker and the judge's image.

PROOF_IMAGE names the image, PROOF_WS a workspace built by workspace.sh. Without them, every test is skipped. Every case
of suite/ goes through the runner and must get its verdict; the cases marked `alone` go through it with a first step
that is plain Lean (a subverted first step); and fake programs, shell scripts in a copy of the workspace, play a first
or second step that misbehaves.
"""

import glob
import os
import shutil
import stat
import tempfile
import unittest

import run

HERE = os.path.dirname(os.path.abspath(__file__))
IMAGE = os.environ.get("PROOF_IMAGE")
WORKSPACE = os.environ.get("PROOF_WS")
STATEMENT = "Toy.add_comm'"
HONEST = os.path.join(HERE, "suite", "ok_add_comm.lean")


def headers(case):
    with open(case, encoding="utf-8") as f:
        lines = [f.readline().rstrip("\n") for _ in range(4)]
    word = lambda line, key: line[len(key):] if line.startswith(key) else ""  # noqa: E731
    return (word(lines[0], "-- statement: "), word(lines[1], "-- expect: "), word(lines[2], "-- reason: "),
            word(lines[3], "-- alone: "))


class TestItsSetting(unittest.TestCase):

    def test_the_ci_never_skips_the_runner(self):
        """Where PROOF_REQUIRED is 1 (the CI), a missing image or workspace fails rather than skips every test."""
        if os.environ.get("PROOF_REQUIRED") == "1":
            self.assertTrue(IMAGE and WORKSPACE and os.path.isfile(os.path.join(WORKSPACE, "bin", "bee_verify")))


@unittest.skipUnless(IMAGE and WORKSPACE,"PROOF_IMAGE and PROOF_WS name the judge's image and a built workspace")
class TestTheRunner(unittest.TestCase):

    def fake(self, compile_script=None, verify_script=None):
        """A copy of the workspace where the named programs are shell scripts."""
        folder = tempfile.mkdtemp(prefix="bee-proof-ws-")
        self.addCleanup(shutil.rmtree, folder, True)
        shutil.copytree(WORKSPACE, folder, dirs_exist_ok=True)
        for name, script in (("bee_compile", compile_script), ("bee_verify", verify_script)):
            if script is not None:
                path = os.path.join(folder, "bin", name)
                with open(path, "w", encoding="utf-8") as f:
                    f.write("#!/bin/sh\n" + script + "\n")
                os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH | stat.S_IRGRP | stat.S_IROTH)
        os.chmod(folder, 0o755)
        return folder

    def judge(self, workspace=None, candidate=HONEST, statement=STATEMENT, **bounds):
        return run.judge(IMAGE, workspace or WORKSPACE, candidate, statement, ["Toy.Statements"], **bounds)

    def test_every_case_of_the_suite(self):
        for case in sorted(glob.glob(os.path.join(HERE, "suite", "*.lean"))):
            statement, expect, reason, _ = headers(case)
            with self.subTest(case=os.path.basename(case)):
                got = self.judge(candidate=case, statement=statement)
                self.assertEqual(got["verdict"], expect, got)
                self.assertIn(reason, got["reason"])

    def test_the_cases_alone_after_plain_lean(self):
        """A first step that is plain Lean, with no whitelist: the second step alone must still say the case's words."""
        plain = self.fake(compile_script='cd /source && exec lean -o "$4" Candidate.lean')
        alone = [c for c in sorted(glob.glob(os.path.join(HERE, "suite", "*.lean"))) if headers(c)[3]]
        self.assertGreaterEqual(len(alone), 10)
        for case in alone:
            statement, _, _, words = headers(case)
            with self.subTest(case=os.path.basename(case)):
                got = self.judge(plain, candidate=case, statement=statement)
                self.assertEqual(got["verdict"], "accepted" if words.startswith("ACCEPTED") else "refused", got)
                self.assertIn(words, got["reason"])

    def test_the_first_step_never_gives_the_verdict(self):
        says = self.fake(compile_script='echo ACCEPTED x; : > "$4"', verify_script="echo REFUSED no; exit 1")
        self.assertEqual(self.judge(says)["verdict"], "refused")
        writes_nothing = self.fake(compile_script="echo ACCEPTED; exit 0")
        self.assertEqual(self.judge(writes_nothing)["verdict"], "failed")
        accepted_and_1 = self.fake(compile_script="echo ACCEPTED; exit 1")
        self.assertEqual(self.judge(accepted_and_1)["verdict"], "failed")

    def test_only_its_one_module_crosses(self):
        for script in (': > "$4"; : > /compiled/other.olean',
                       'ln -s /workspace/allowed-kinds.txt "$4"',
                       'mkdir "$4"',
                       ': > "$4"; mkdir /compiled/Candidate'):
            with self.subTest(script=script):
                got = self.judge(self.fake(compile_script=script, verify_script="echo ACCEPTED x; exit 0"))
                self.assertEqual(got["verdict"], "failed", got)
        big = self.fake(compile_script='head -c 4096 /dev/zero > "$4"', verify_script="echo ACCEPTED x; exit 0")
        self.assertEqual(self.judge(big, olean_max=1024)["verdict"], "failed")

    def test_the_second_step_sees_its_module_alone_and_read_only(self):
        script = ('[ "$(ls -A /crossed)" = Candidate.olean ] || exit 2; '
                  'for p in /crossed/x /workspace/x /crossed/Candidate.olean; do (: > "$p") 2>/dev/null && exit 2; done; '
                  '[ -e /source ] || [ -e /compiled ] && exit 2; echo ACCEPTED alone; exit 0')
        got = self.judge(self.fake(verify_script=script))
        self.assertEqual(got["verdict"], "accepted", got)

    def test_the_second_step_s_verdict_needs_both_its_code_and_its_line(self):
        for script, word in (("echo nothing; exit 0", "failed"),
                             ("echo ACCEPTED x; exit 1", "failed"),
                             ("echo REFUSED x; exit 0", "failed"),
                             ("echo ACCEPTED x; echo; echo REFUSED y; exit 1", "refused"),
                             ("echo REFUSED x; echo ACCEPTED y; exit 0", "accepted"),
                             ("kill -9 $$", "failed"),
                             ("echo JUDGE-FAILED x; exit 2", "failed")):
            with self.subTest(script=script):
                self.assertEqual(self.judge(self.fake(verify_script=script))["verdict"], word)

    def test_bounds_are_limits_not_refusals(self):
        slow = self.fake(compile_script="sleep 120")
        self.assertEqual(self.judge(slow, seconds=5), {"verdict": "limit", "step": "compile", "reason": "stopped at its time bound (5 s)"})
        heavy = self.fake(verify_script="tail /dev/zero")
        got = self.judge(heavy, memory="128m")
        self.assertEqual((got["verdict"], got["step"]), ("limit", "verify"), got)

    def test_names_the_runner_holds(self):
        for statement, modules in (("Candidate.solution", ["Toy.Statements"]), (STATEMENT, ["Candidate"]),
                                   (STATEMENT, ["Candidate.Sub"]), ("not a name", ["Toy.Statements"]), (STATEMENT, [])):
            with self.subTest(statement=statement, modules=modules):
                with self.assertRaises(run.JudgeError):
                    run.judge(IMAGE, WORKSPACE, HONEST, statement, modules)

    def test_a_file_over_its_bound_is_refused_before_any_step(self):
        folder = tempfile.mkdtemp(prefix="bee-proof-big-")
        self.addCleanup(shutil.rmtree, folder, True)
        path = os.path.join(folder, "big.lean")
        with open(path, "w", encoding="utf-8") as f:
            f.write("-- " + "x" * run.SOURCE_MAX + "\n")
        self.assertEqual(self.judge(candidate=path)["verdict"], "refused")


if __name__ == "__main__":
    unittest.main()
