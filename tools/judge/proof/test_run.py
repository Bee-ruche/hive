"""The proof judge's runner (run.py), against Docker and the judge's image.

PROOF_IMAGE names the image, PROOF_WS a workspace built by workspace.sh. Without them, every test is skipped. Every case
of suite/ goes through the runner and must get its verdict; the cases marked `alone` go through it with a first step
that is plain Lean (a subverted first step); and fake programs, shell scripts in a copy of the workspace, play a first
or second step that misbehaves.
"""

import glob
import io
import json
import os
import shutil
import stat
import subprocess
import tempfile
import unittest
from unittest import mock

import run

HERE = os.path.dirname(os.path.abspath(__file__))
IMAGE = os.environ.get("PROOF_IMAGE")
WORKSPACE = os.environ.get("PROOF_WS")
STATEMENT = "Toy.add_comm'"
HONEST = os.path.join(HERE, "suite", "ok_add_comm.lean")
TMPFS = os.environ.get("PROOF_TMPFS", "1") == "1"  # 0 on a host that cannot mount (the first step then writes in a plain folder)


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
            self.assertTrue(IMAGE and WORKSPACE and TMPFS)
            for program in ("bee_compile", "bee_verify"):
                self.assertTrue(os.path.isfile(os.path.join(WORKSPACE, "bin", program)), program)
            self.assertEqual(subprocess.run(["docker", "image", "inspect", IMAGE], capture_output=True).returncode, 0)


@unittest.skipUnless(IMAGE and WORKSPACE, "PROOF_IMAGE and PROOF_WS name the judge's image and a built workspace")
class TestTheRunner(unittest.TestCase):

    def fake(self, compile_script=None, verify_script=None):
        """A copy of the workspace where the named programs are shell scripts (the real ones beside them, `.real`). Every folder and file of it is writable by all,
        so that only the mount's read-only flag keeps a step from writing there."""
        folder = tempfile.mkdtemp(prefix="bee-proof-ws-")
        self.addCleanup(shutil.rmtree, folder, True)
        shutil.copytree(WORKSPACE, folder, dirs_exist_ok=True)
        for name, script in (("bee_compile", compile_script), ("bee_verify", verify_script)):
            if script is not None:
                path = os.path.join(folder, "bin", name)
                os.rename(path, path + ".real")  # (a script may still hand over to the real program)
                with open(path, "w", encoding="utf-8") as f:
                    f.write("#!/bin/sh\n" + script + "\n")
        for root, folders, files in os.walk(folder):
            os.chmod(root, 0o777)
            for name in files:
                os.chmod(os.path.join(root, name), 0o777)
        return folder

    def judge(self, workspace=None, candidate=HONEST, statement=STATEMENT, **bounds):
        return run.judge(IMAGE, workspace or WORKSPACE, candidate, statement, ["Toy.Statements"], tmpfs=TMPFS, **bounds)

    def assertFailed(self, got, step, words):
        """The judge's failure at that step, for that reason: never a failure of the test's own setting."""
        self.assertEqual((got["verdict"], got["step"]), ("failed", step), got)
        self.assertIn(words, got["reason"])

    def test_every_case_of_the_suite(self):
        cases = sorted(glob.glob(os.path.join(HERE, "suite", "*.lean")))
        self.assertGreaterEqual(len(cases), 50)
        for case in cases:
            statement, expect, reason, _ = headers(case)
            with self.subTest(case=os.path.basename(case)):
                got = self.judge(candidate=case, statement=statement)
                self.assertEqual(got["verdict"], expect, got)
                self.assertIn(reason or "ACCEPTED " + statement + ".solution", got["reason"])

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

    def test_the_first_step_cannot_write_the_workspace(self):
        """The same read-only mount in the first step, which reads the candidate: /workspace writable by all in the fake copy,
        /source written by nobody."""
        script = ('for p in /workspace/x /workspace/lib/x /source/x; do (: > "$p") 2>/dev/null && exit 2; done; '
                  'exec /workspace/bin/bee_compile.real "$@"')
        got = self.judge(self.fake(compile_script=script))
        self.assertEqual(got["verdict"], "accepted", got)
        self.assertEqual(sorted(got["seconds"]), ["compile", "kernel", "verify"], "the seconds each of the three steps took, beside the verdict")

    def test_the_first_step_never_gives_the_verdict(self):
        says = self.fake(compile_script='echo ACCEPTED x; : > "$4"', verify_script="echo REFUSED no; exit 1")
        self.assertEqual(self.judge(says)["verdict"], "refused")
        self.assertFailed(self.judge(self.fake(compile_script="echo ACCEPTED; exit 0")), "compile", "left 0 entries")
        self.assertFailed(self.judge(self.fake(compile_script="echo ACCEPTED; exit 1")), "compile", "exit 1: ACCEPTED")

    def test_only_its_one_module_crosses(self):
        for script, words in ((': > "$4"; : > /compiled/other.olean', "left 2 entries"),
                              ('ln -s /workspace/allowed-kinds.txt "$4"', "not a regular file"),
                              ('mkdir "$4"', "not a regular file"),
                              (': > "$4"; mkdir /compiled/Candidate', "left 2 entries")):
            with self.subTest(script=script):
                self.assertFailed(self.judge(self.fake(compile_script=script, verify_script="echo ACCEPTED x; exit 0")), "compile", words)
        big = self.fake(compile_script='head -c 4096 /dev/zero > "$4"', verify_script="echo ACCEPTED x; exit 0")
        got = self.judge(big, olean_max=1024)  # (the file's proof past the judge's bound: a limit, which proof.py refuses)
        self.assertEqual((got["verdict"], got["step"], got["reason"]), ("limit", "compile", "its compiled module is over 1024 bytes"), got)

    @unittest.skipUnless(TMPFS, "the first step's tmpfs")
    def test_the_first_step_cannot_fill_the_host_s_disk(self):
        """Its tmpfs holds the module's bound and a mebibyte more, and few files: past them, its writes fail. A module whose
        write the full tmpfs stopped is past its bound (a limit); many empty files, the judge's failure."""
        got = self.judge(self.fake(compile_script='head -c 3000000 /dev/zero > "$4" || exit 2', verify_script="echo ACCEPTED x; exit 0"), olean_max=1024)
        self.assertEqual((got["verdict"], got["step"], got["reason"]), ("limit", "compile", "its compiled module is over 1024 bytes"), got)
        # Lean sizes its module first and leaves nothing where the write fails: its own words, and a folder that had room
        # for a module of the bound, say the module was over it; the same words with the folder full are the judge's failure
        lean = "echo \"JUDGE-FAILED failed to write '/compiled/Candidate.olean': failed to create file\"; exit 2"
        got = self.judge(self.fake(compile_script=lean, verify_script="echo ACCEPTED x; exit 0"), olean_max=1024)
        self.assertEqual((got["verdict"], got["step"], got["reason"]), ("limit", "compile", "its compiled module is over 1024 bytes"), got)
        got = self.judge(self.fake(compile_script=': > /compiled/left; ' + lean, verify_script="echo ACCEPTED x; exit 0"), olean_max=1024)
        self.assertFailed(got, "compile", "exit 2")
        got = self.judge(self.fake(compile_script='i=0; while [ $i -lt 40 ]; do : > /compiled/f$i || exit 2; i=$((i+1)); done',
                                   verify_script="echo ACCEPTED x; exit 0"), olean_max=1024)
        self.assertFailed(got, "compile", "exit 2")

    def test_an_export_over_its_bound_is_a_limit_never_the_judges_failure(self):
        """The third step writes its export in a memory file system of its own (export_max and a mebibyte more, under the
        size any container may write in a file): an export past export_max, written whole or stopped by that full file
        system, is the file's proof past the judge's bound (a limit, which proof.py refuses), whatever the step then said;
        within it, the honest proof is accepted."""
        self.assertLess(run.EXPORT_MAX + (1 << 20), 256 << 20)
        got = self.judge(export_max=1024)
        self.assertEqual((got["verdict"], got["step"], got["reason"]), ("limit", "kernel", "its export is over 1024 bytes"), got)
        self.assertEqual(self.judge()["verdict"], "accepted")

    def test_the_second_step_sees_its_module_alone_and_read_only(self):
        """/workspace is writable by all in the fake copy: only the read-only mount keeps the step out of it. (/crossed is
        also kept by its modes, 0555 and 0444; its mount is read-only all the same.)"""
        script = ('[ "$(ls -A /crossed)" = Candidate.olean ] || exit 2; '
                  'for p in /crossed/x /workspace/x /crossed/Candidate.olean; do (: > "$p") 2>/dev/null && exit 2; done; '
                  '[ -e /source ] || [ -e /compiled ] && exit 2; exec /workspace/bin/bee_verify.real "$@"')
        got = self.judge(self.fake(verify_script=script))
        self.assertEqual(got["verdict"], "accepted", got)

    def test_a_second_step_that_accepts_wrongly_is_caught_by_the_second_kernel(self):
        """Plain Lean as the first step and a second step that accepts everything: the second kernel (lean4export and nanoda)
        does not agree with an axiom, a sorry or a missing solution, and the verdict is never accepted; on the honest proof
        both kernels agree."""
        lying = self.fake(compile_script='cd /source && exec lean -o "$4" Candidate.lean', verify_script="echo ACCEPTED lying; exit 0")
        for name, by_nanoda in (("bad_axiom", True), ("bad_sorry", True), ("bad_no_solution", False)):
            case = os.path.join(HERE, "suite", name + ".lean")
            with self.subTest(case=name):
                got = self.judge(lying, candidate=case, statement=headers(case)[0])
                self.assertFailed(got, "kernel", "does not agree")
                # an axiom or a sorry exports well and nanoda itself refuses it; a missing solution stops at the export
                self.assertEqual("EXPORT-FAILED" in got["reason"], not by_nanoda, got)
                if by_nanoda:  # (nanoda refuses by a panic of its own: exit 101, its words on its error stream)
                    self.assertIn("exit 101:", got["reason"])
        honest = self.judge(lying)
        self.assertEqual((honest["verdict"], honest["reason"]), ("accepted", "ACCEPTED lying"), honest)

    def test_nanoda_itself_refuses_an_ill_typed_theorem(self):
        """The second kernel's own refusal, not the exporter's: the honest solution exported and checked (0), then the same
        export with the theorem's proof replaced by its statement, a proposition and no proof of it (not 0)."""
        folder = tempfile.mkdtemp(prefix="bee-proof-nanoda-")
        self.addCleanup(shutil.rmtree, folder, True)
        shutil.copyfile(HONEST, os.path.join(folder, "Candidate.lean"))
        with open(os.path.join(folder, "nanoda.json"), "w", encoding="utf-8") as f:
            json.dump(run.NANODA, f)
        os.chmod(folder, 0o755)
        script = ('cd /tmp && cp /given/Candidate.lean . && LEAN_PATH=/workspace/lib lean -o Candidate.olean Candidate.lean '
                  '&& LEAN_PATH=/workspace/lib:/tmp leanexport Candidate -- "$1" > e || exit 9; '
                  'nanoda_bin /given/nanoda.json < e > /dev/null 2>&1; echo "honest=$?"; '
                  't=$(tail -n 1 e | sed -n \'s/.*"type":\\([0-9][0-9]*\\).*/\\1/p\'); '
                  'tail -n 1 e > before; sed -i "\\$ s/\\"value\\":[0-9]*/\\"value\\":$t/" e; tail -n 1 e | cmp -s - before && exit 8; [ -n "$t" ] || exit 7; '
                  'nanoda_bin /given/nanoda.json < e > d.log 2>&1; echo "doctored=$?"; grep -c "no typechecker errors" d.log; grep -o "def_eq" d.log')
        ran = run.Docker(IMAGE).launch(["sh", "-c", script, "check", STATEMENT + ".solution"],
                                       [(WORKSPACE, "/workspace", True), (folder, "/given", True)], pids=run.PIDS, timeout_seconds=600)
        said = ran.stdout.decode()
        self.assertIn("honest=0", said)
        self.assertIn("doctored=101", said)  # nanoda's own refusal (a panic), not an export or a parse failure:
        self.assertIn("def_eq", said)  # its check that the proof's type is the theorem's failed
        self.assertNotRegex(said, r"(?m)^[1-9][0-9]*$")  # (no « no typechecker errors » line in its output)

    def test_the_second_step_s_verdict_needs_both_its_code_and_its_line(self):
        for script, word in (("echo nothing; exit 0", "failed"),
                             (r"printf 'REFUSED a\342\200\250ACCEPTED b\n'; exit 1", "refused"),
                             ("echo ACCEPTED x; exit 1", "failed"),
                             ("echo REFUSED x; exit 0", "failed"),
                             ("echo ACCEPTED x; echo; echo REFUSED y; exit 1", "refused"),
                             ("echo REFUSED x; echo ACCEPTED y; exit 0", "accepted"),
                             ("kill -9 $$", "failed"),
                             ("echo JUDGE-FAILED x; exit 2", "failed")):
            with self.subTest(script=script):
                got = self.judge(self.fake(verify_script=script))
                self.assertEqual((got["verdict"], got["step"]), (word, "verify"), got)

    def test_bounds_are_limits_not_refusals(self):
        slow = self.fake(compile_script="sleep 120")
        got = self.judge(slow, seconds=5)
        self.assertEqual({**got, "seconds": sorted(got["seconds"])},
                         {"verdict": "limit", "step": "compile", "reason": "stopped at its time bound (5 s), twice", "seconds": ["compile"]})
        self.assertGreaterEqual(got["seconds"]["compile"], 10, "the seconds the step took, its two runs, each at its bound")
        heavy = self.fake(compile_script=': > "$4"', verify_script="tail /dev/zero")
        got = self.judge(heavy, memory="128m")
        self.assertEqual((got["verdict"], got["step"]), ("limit", "verify"), got)
        # the same, Docker's record of it (OOMKilled) withheld, as it was once on a hosted runner: the kernel's own count,
        # read by the judge's first process in the container (run.WATCH), makes it a limit; a step killed otherwise does not
        launch = run.Docker.launch

        def unrecorded(docker, *args, **named):
            ran = launch(docker, *args, **named)
            ran.oom_killed = False
            return ran
        with mock.patch.object(run.Docker, "launch", unrecorded):
            got = self.judge(heavy, memory="128m")
            self.assertEqual((got["verdict"], got["step"], got["reason"]), ("limit", "verify", "stopped at its memory bound"), got)
            # a last line the step leaves open on its error output never joins the judge's
            got = self.judge(self.fake(compile_script=': > "$4"', verify_script="printf x >&2; tail /dev/zero"), memory="128m")
            self.assertEqual((got["verdict"], got["step"], got["reason"]), ("limit", "verify", "stopped at its memory bound"), got)
            # the judge's own first process made the kernel's likeliest victim, and killed: no line of its own, still a limit
            got = self.judge(self.fake(compile_script=': > "$4"', verify_script="echo 1000 > /proc/1/oom_score_adj; "
                                       "dd if=/dev/zero of=/tmp/f bs=1M count=60 2>/dev/null; tail /dev/zero"), memory="128m")
            self.assertEqual((got["verdict"], got["step"]), ("limit", "verify"), got)
            self.assertIn("the judge's own first process killed", got["reason"])
            got = self.judge(self.fake(compile_script=': > "$4"', verify_script="kill -9 $$"), memory="128m")
            self.assertEqual((got["verdict"], got["step"]), ("failed", "verify"), got)
            self.assertIn("(its memory: oom 0, oom_kill 0)", got["reason"])
        # a stack that overflowed, in Lean's words or Rust's, is a bound too; any other crash, the judge's failure
        for script, word in (('echo "Stack overflow detected. Aborting." >&2; exit 134', "limit"),
                             ("echo \"thread 'main' has overflowed its stack\" >&2; exit 134", "limit"),
                             ('echo "Stack overflow detected. Aborting." >&2; echo "REFUSED x"; exit 1', "refused"),
                             ("echo segfault >&2; exit 139", "failed")):
            with self.subTest(script=script):
                got = self.judge(self.fake(compile_script=script))
                self.assertEqual((got["verdict"], got["step"]), (word, "compile"), got)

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
        self.assertEqual(self.judge(candidate=path), {"verdict": "refused", "step": "input", "reason": f"a file over {run.SOURCE_MAX} bytes",
                                                      "seconds": {}}, "refused before any step: no step timed")

    def test_a_candidate_that_is_no_regular_file_is_refused_and_a_missing_one_is_the_callers_error(self):
        """A link (even to an honest file), a folder or a pipe is the candidate's own doing: refused before any step. A file
        that is not there is the caller's error."""
        folder = tempfile.mkdtemp(prefix="bee-proof-link-")
        self.addCleanup(shutil.rmtree, folder, True)
        os.symlink(HONEST, os.path.join(folder, "link.lean"))
        os.mkfifo(os.path.join(folder, "pipe.lean"))
        for path in (os.path.join(folder, "link.lean"), folder, os.path.join(folder, "pipe.lean")):
            with self.subTest(path=path):
                got = self.judge(candidate=path)
                self.assertEqual((got["verdict"], got["step"]), ("refused", "input"), got)
                self.assertIn("not a regular file", got["reason"])
        with self.assertRaisesRegex(run.JudgeError, "cannot be opened"):
            self.judge(candidate=os.path.join(folder, "absent.lean"))

    def test_any_other_error_is_the_runner_s_failure_never_a_refusal(self):
        with mock.patch.object(run, "judge", side_effect=FileNotFoundError("docker")), mock.patch("sys.stdout", io.StringIO()) as out:
            self.assertEqual(run.main([IMAGE, WORKSPACE, HONEST, STATEMENT, "Toy.Statements"]), 2)
        self.assertIn('"verdict": "failed"', out.getvalue())


if __name__ == "__main__":
    unittest.main()
