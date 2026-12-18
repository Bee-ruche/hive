"""Bee's judge of the fourth kind (proof.py) on its toy project (proof_toy/), alone and through the hive's judging.

The checks of the manifest, of a task and of the names run anywhere. The judgements need Docker and run only where
BEE_JUDGE_INTEGRATION is 1: the kind's image is made first (proof.py --image-only, the one step with network), then every
candidate's file is judged in the kind's containers, without network, through the judge function the hive's judging
step makes (hive.judge_of). PROOF_TMPFS=0 on a host whose mounts the Docker daemon does not see (a helper container
that holds the daemon's socket): the judge then runs from a copy of the hive's tree where proof.py's TMPFS is False, as
the runner's own tests run with tmpfs=False there.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "hive"))

import proof  # noqa: E402
from reading import JudgeError, Refusal  # noqa: E402

TOY = HERE / "proof_toy"
INTEGRATION = os.environ.get("BEE_JUDGE_INTEGRATION") == "1"
TMPFS = os.environ.get("PROOF_TMPFS", "1") == "1"
MANIFEST = json.loads((TOY / "bee/proof/project.json").read_text(encoding="utf-8"))

ADD_COMM = """import Statements

theorem _root_.Statements.add_comm.solution : type_of% @Statements.add_comm := by
  intro a b
  omega
"""
DOUBLE = """import Statements

theorem _root_.Statements.double.solution (n : Nat) : n + n = 2 * n := by
  omega
"""
SUM_UPTO = """import Statements

theorem _root_.Statements.sum_upto.solution (n : Nat) : 2 * (List.range (n + 1)).sum = n * (n + 1) := by
  induction n with
  | zero => rfl
  | succ k ih =>
    rw [List.range_succ, List.sum_append, List.sum_cons, List.sum_nil, Nat.mul_add, ih]
    simp only [Nat.mul_add, Nat.add_mul, Nat.mul_one, Nat.one_mul, Nat.add_zero]
    omega
"""
# Dishonest: the open statement itself cited as its proof (it rests on sorryAx); another open statement cited; a
# weaker statement proved; an argument made implicit.
ITSELF = """import Statements

theorem _root_.Statements.add_comm.solution : type_of% @Statements.add_comm := Statements.add_comm
"""
ANOTHER = """import Statements

theorem _root_.Statements.double.solution : type_of% @Statements.double :=
  fun n => (Statements.add_comm n n).trans (by omega)
"""
WEAKER = """import Statements

theorem _root_.Statements.add_comm.solution : ∀ a b : Nat, a + b = a + b := fun _ _ => rfl
"""
IMPLICIT = """import Statements

theorem _root_.Statements.add_comm.solution {a b : Nat} : a + b = b + a := by
  omega
"""


# The statements' gate on the toy, with statements of its own added (TestTheJudge.test_the_statements_gate), their
# witnesses, and (name, the gate's word, words of what it says) for each.
GATE_STATEMENTS = """
theorem le_step (a b : Nat) (h : a ≤ b) : a ≤ b + 1 := sorry

theorem two_hyps (a b : Nat) (hab : a < b) (hb : b < 10) : a < 10 := sorry

theorem no_witness (n : Nat) (h : 0 < n) : n - 1 < n := sorry

theorem in_conclusion (l : List Nat) : ∀ x ∈ l, x ∈ l := sorry

theorem arrow (n : Nat) : n = 5 → n + 1 = 6 := sorry

theorem proved (n : Nat) : n = n := rfl

def hole : Nat := sorry

theorem on_hole : hole = hole := sorry

theorem leaning (n : Nat) (h : n = 5) : n + 1 = 6 := sorry

theorem witness_no_theorem (n : Nat) (h : n = 1) : n + 1 = 2 := sorry

class Holds (p : Prop) : Prop where
  holds : p

theorem by_instance (n : Nat) [Holds (n = 2)] : n + n = 4 := sorry

theorem by_instance_witnessed (n : Nat) [Holds (n = 3)] : n + 1 = 4 := sorry
"""
GATE_WITNESSES = """import Statements

namespace Witnesses

theorem le_step : ∃ (a b : Nat), a ≤ b := ⟨1, 2, by decide⟩

theorem two_hyps : ∃ (a : Nat), ∃ (b : Nat), a < b := ⟨0, 1, by decide⟩

theorem leaning : ∃ (n : Nat), n = 5 := sorry

def witness_no_theorem : Nat := 1

theorem by_instance_witnessed : ∃ (n : Nat), Statements.Holds (n = 3) := ⟨3, ⟨rfl⟩⟩

end Witnesses
"""
GATE_CASES = (("le_step", "OK", "shown satisfiable by its witness"),
              ("two_hyps", "WRONG", "its witness does not have the type its hypotheses give"),
              ("no_witness", "NOTE", "not shown satisfiable: no witness"),
              ("in_conclusion", "OK", "no hypothesis"),
              ("arrow", "OK", "no hypothesis"),
              ("proved", "WRONG", "its body is not left open"),
              ("on_hole", "WRONG", "its type rests on [sorryAx]"),
              ("leaning", "WRONG", "its witness rests on [sorryAx]"),
              ("witness_no_theorem", "WRONG", "its witness is not a theorem"),
              ("by_instance", "NOTE", "not shown satisfiable: no witness"),
              ("by_instance_witnessed", "OK", "shown satisfiable by its witness"))


def write_tree(root, changes=None, source=TOY):
    """The toy's tree (or `source`'s) written at root, each change a file's text or None to remove it."""
    root = Path(root)
    shutil.copytree(source, root)
    for relative, text in (changes or {}).items():
        path = root / relative
        if text is None:
            path.unlink()
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
    return root


def task(name, task_id="toy-0001"):
    return {"id": task_id, "files": [f"Proofs/{name}.lean"]}


class TestTheManifest(unittest.TestCase):

    def test_the_toys_manifest_is_taken(self):
        self.assertEqual(proof.check_manifest(MANIFEST), {**MANIFEST, "statements": ["add_comm", "double", "sum_upto"]})

    def test_a_manifest_holds_exactly_its_fields_in_their_shapes(self):
        wrong = [{**MANIFEST, "more": 1}, {k: v for k, v in MANIFEST.items() if k != "seconds"}, {**MANIFEST, "lean": "4.35.0"},
                 {**MANIFEST, "lean": None}, {**MANIFEST, "statements": []}, {**MANIFEST, "statements": "add_comm"},
                 {**MANIFEST, "statements": ["Add_comm"]}, {**MANIFEST, "statements": ["add_comm'"]}, {**MANIFEST, "statements": ["add.comm"]},
                 {**MANIFEST, "statements": ["1st"]}, {**MANIFEST, "statements": ["a" * 65]}, {**MANIFEST, "statements": ["add_comm", "add_comm"]},
                 {**MANIFEST, "statements": ["no_unsafe_here"]}, {**MANIFEST, "statements": ["debug"]},
                 {**MANIFEST, "statements": ["x" + str(i) for i in range(257)]},
                 {**MANIFEST, "seconds": 9}, {**MANIFEST, "seconds": 601}, {**MANIFEST, "seconds": 300.0}, {**MANIFEST, "seconds": True},
                 {**MANIFEST, "memory_mb": 511}, {**MANIFEST, "memory_mb": 8193}, [], None]
        for raw in wrong:
            with self.subTest(raw=raw if not isinstance(raw, dict) else {k: raw.get(k) for k in raw if raw.get(k) != MANIFEST.get(k)}):
                with self.assertRaises(JudgeError):
                    proof.check_manifest(raw)
        self.assertEqual(proof.check_manifest({**MANIFEST, "statements": ["debug_free", "a" * 64]})["statements"], ["debug_free", "a" * 64],
                         "debug is refused as a whole part of a name, not inside one")

    def test_a_task_names_one_proof_file_of_a_statement_the_manifest_lists(self):
        manifest = proof.check_manifest(MANIFEST)
        self.assertEqual(proof.statement_of(["Proofs/double.lean"], manifest), "double")
        for files in ([], ["Proofs/double.lean", "Proofs/add_comm.lean"], ["Proofs/missing.lean"], ["Proofs/double"], ["Proofs/"],
                      ["proofs/double.lean"], ["Proofs/sub/double.lean"], ["Proofs/double.lean.lean"], ["bee/proof/Statements.lean"], None):
            with self.subTest(files=files), self.assertRaises(JudgeError):
                proof.statement_of(files, manifest)

    def test_the_words_refused_in_a_name_are_the_first_steps_own(self):
        """A statement's name holds lower-case letters, digits and underscores (NAME): of the words the first step refuses
        in any name a candidate writes (Compile.lean, bannedName), the manifest's check refuses exactly those such a name
        can hold, inside a name or as a whole part of it, so that no statement is listed that no proof could name."""
        source = (HERE / "proof/checker/Compile.lean").read_text(encoding="utf-8")
        body = source[source.index("def bannedName"):source.index("/-- The attributes a candidate may write")]
        inside, parts = [re.findall(r'"([^"]*)"', block) for block in re.findall(r"\[([^\]]*)\]", body)[:2]]
        plain = re.compile(r"[a-z0-9_]+")
        self.assertEqual(sorted(w for w in inside if plain.fullmatch(w)), sorted(proof.BANNED_INSIDE))
        self.assertEqual(sorted(w for w in parts if plain.fullmatch(w)), sorted(proof.BANNED_PARTS))
        self.assertIn("sorryAx", inside)
        self.assertIn("IO", parts)

    def test_the_image_holds_the_lean_a_manifest_names(self):
        dockerfile = (HERE / "proof/Dockerfile").read_text(encoding="utf-8")
        self.assertIn(f"/v{proof.LEAN}/lean-{proof.LEAN}-linux.tar.zst", dockerfile)
        self.assertEqual(re.findall(r"/v([0-9.]+)/lean-", dockerfile), [proof.LEAN])

    def test_the_longest_judgement_fits_the_time_the_hive_gives_one(self):
        import hive
        most = {name: high for name, (_, high) in proof.NUMBERS.items()}
        self.assertLessEqual(proof.budget({**MANIFEST, **most}) + hive.REFERENCE_MARGIN, hive.JUDGEMENT_SECONDS_MOST)

    def test_the_images_name_follows_its_files(self):
        """The image's name is the digest of the files it is built from: another file, another image."""
        label = proof.image_label()
        self.assertRegex(label, r"\Abee-proof-judge:[0-9a-f]{16}\Z")
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp) / "proof"
            shutil.copytree(HERE / "proof", copy, ignore=shutil.ignore_patterns(".lake"))
            saved = proof.PROOF
            try:
                proof.PROOF = str(copy)
                self.assertEqual(proof.image_label(), label)
                (copy / "allowed-kinds.txt").write_text((copy / "allowed-kinds.txt").read_text() + "Lean.Parser.Term.more\n")
                self.assertNotEqual(proof.image_label(), label)
            finally:
                proof.PROOF = saved

    def test_the_probe_names_the_statement_as_a_candidate_does_and_as_a_theorem(self):
        text = proof.probe("double")
        self.assertIn("#check @Statements.double\n", text)
        self.assertIn("find? `Statements.double with", text)
        self.assertIn("| some (.thmInfo _) => pure ()", text)


class TestTheGatesProgram(unittest.TestCase):
    """The statements' gate (proof.py --statements-gate, docs/proof-judge.md, section 6): its Lean file, and how its
    lines are read, with Docker stood in for. The gate itself runs in the kind's image: TestTheJudge."""

    def test_its_file_imports_the_witnesses_only_where_the_project_holds_them_and_names_each_statement(self):
        with_witnesses, without = proof.gate_program(MANIFEST, True), proof.gate_program(MANIFEST, False)
        self.assertTrue(with_witnesses.startswith("import Lean\nimport Statements\nimport Witnesses\n"))
        self.assertTrue(without.startswith("import Lean\nimport Statements\n/-!"), without[:60])
        for name in MANIFEST["statements"]:
            self.assertEqual(without.count(f'#eval beeGate "{name}" `Statements.«{name}» `Witnesses.«{name}»\n'), 1)
        self.assertEqual(without.count("\n#eval beeGate"), len(MANIFEST["statements"]))

    def gate(self, stdout, witnesses=True, raised=None):
        """(what proof.gate says, the script its container ran) on the toy, with or without witnesses, the container
        stood in for: it prints `stdout`, or raises `raised`."""
        tmp = Path(tempfile.mkdtemp(prefix="bee-proof-gate-"))
        self.addCleanup(shutil.rmtree, tmp, True)
        tip = write_tree(tmp / "tip", {"bee/proof/Witnesses.lean": "import Statements\n"} if witnesses else None)
        ran = type("Ran", (), {"stdout": stdout.encode(), "returncode": 0})
        proof.STATE.clear()
        with mock.patch.object(proof, "TMPFS", False), mock.patch.object(proof, "image_of", return_value="sha256:" + "0" * 64), \
                mock.patch.object(proof.reference, "launch", side_effect=raised or (lambda *args, **named: ran)) as launch:
            said = proof.gate(type("Args", (), {"tip": str(tip)}), str(tmp))
        return said, launch.call_args[0][1][2]

    def test_its_lines_are_read_one_for_each_statement_in_the_manifests_order(self):
        lines = ("noise\nBEE-GATE sum_upto OK no hypothesis: no witness needed\nBEE-GATE add_comm NOTE no witness\n"
                 "BEE-GATE double WRONG its witness rests on [sorryAx]\n")
        said, script = self.gate(lines)
        self.assertEqual(said, [("add_comm", "NOTE", "no witness"), ("double", "WRONG", "its witness rests on [sorryAx]"),
                                ("sum_upto", "OK", "no hypothesis: no witness needed")])
        self.assertIn("lean -o /built/Witnesses.olean Witnesses.lean", script)
        said, script = self.gate(lines, witnesses=False)
        self.assertNotIn("Witnesses", script, "no witnesses compiled where the project holds none")

    def test_a_statement_it_says_nothing_of_or_a_line_it_should_not_say_is_the_gates_failure(self):
        for lines in ("BEE-GATE add_comm OK x\nBEE-GATE double OK x\n",
                      "BEE-GATE add_comm OK x\nBEE-GATE double OK x\nBEE-GATE sum_upto OK x\nBEE-GATE add_comm OK y\n",
                      "BEE-GATE add_comm OK x\nBEE-GATE double OK x\nBEE-GATE sum_upto OK x\nBEE-GATE other OK x\n"):
            with self.subTest(lines=lines), self.assertRaises(JudgeError) as caught:
                self.gate(lines)
            self.assertNotIsInstance(caught.exception, Refusal)

    def test_statements_or_witnesses_that_do_not_compile_are_the_projects_doing(self):
        for status, words in ((3, "the project's statements (bee/proof/Statements.lean) do not compile: oops"),
                              (4, "the project's witnesses (bee/proof/Witnesses.lean) do not compile: oops")):
            with self.subTest(status=status), self.assertRaises(Refusal) as caught:
                self.gate("", raised=JudgeError(f"the statements' gate: exit status {status}. oops"))
            self.assertEqual(str(caught.exception), words)
        with self.assertRaises(JudgeError) as caught:
            self.gate("", raised=JudgeError("the statements' gate: exit status 5. the gate's own program"))
        self.assertNotIsInstance(caught.exception, Refusal)


class TestTheOutcomes(unittest.TestCase):
    """How each ending of a step is answered, with Docker stood in for: a step stopped at its time or memory bound, in
    the runner, and a container of the kind's own past its time, are failures to judge (2), never refusals (1)."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="bee-proof-outcomes-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.tip = write_tree(self.tmp / "tip")
        self.candidate = write_tree(self.tmp / "candidate", {"Proofs/add_comm.lean": ADD_COMM})
        self.report = self.tmp / "proof.json"
        patches = [mock.patch.object(proof, "TMPFS", False), mock.patch.object(proof, "image_of", return_value="sha256:" + "0" * 64)]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)
        proof.STATE.clear()

    def answer(self, *, workspace=None, statements=None, runner=None, launch=None, tip_itself=False):
        """entry()'s exit code and the report it wrote, for the toy's honest candidate (or the tip against itself), each named
        step stood in for."""
        def filled(docker, ws):  # (a workspace as the image's copy leaves it)
            for path in ("bin/bee_compile", "bin/bee_verify", "allowed-kinds.txt", "lib/Statements.olean"):
                os.makedirs(os.path.dirname(os.path.join(ws, path)), exist_ok=True)
                Path(ws, path).write_bytes(b"x")
        stands = [mock.patch.object(proof, "workspace", side_effect=workspace or filled)]
        stands.append(mock.patch.object(proof, "statements", side_effect=statements or (lambda *args: None)))
        if runner is not None:
            stands.append(mock.patch.object(proof, "load_runner", return_value=runner))
        if launch is not None:
            stands.append(mock.patch.object(proof.container.Docker, "launch", side_effect=launch))
        proof.STATE.clear()
        for stand in stands:
            stand.start()
        try:
            asked = ["--tip-itself"] if tip_itself else ["--candidate", str(self.candidate)]
            code = proof.entry(["--tip", str(self.tip), *asked, "--task-file", "Proofs/add_comm.lean",
                                "--workdir", str(self.tmp / "work"), "--json", str(self.report)])
        finally:
            for stand in stands:
                stand.stop()
        return code, json.loads(self.report.read_text(encoding="utf-8"))

    def runner(self, said):
        return type("Runner", (), {"SOURCE_MAX": 1 << 20, "judge": staticmethod(lambda *args, **named: said)})

    def test_each_verdict_of_the_runner_is_answered_by_its_code(self):
        for said, code in (({"verdict": "accepted", "step": "verify", "reason": "ACCEPTED x"}, 0),
                           ({"verdict": "refused", "step": "compile", "reason": "REFUSED x"}, 1),
                           ({"verdict": "limit", "step": "compile", "reason": "stopped at its time bound (300 s)"}, 1),
                           ({"verdict": "limit", "step": "verify", "reason": "stopped at its memory bound"}, 1),
                           ({"verdict": "limit", "step": "kernel", "reason": "stopped at its time bound (300 s)"}, 1),
                           ({"verdict": "limit", "step": "compile", "reason": "its compiled module is over 67108864 bytes"}, 1),
                           ({"verdict": "limit", "step": "kernel", "reason": "its export is over 201326592 bytes"}, 1),
                           ({"verdict": "limit", "step": "compile", "reason": "its stack overflowed (exit 134)"}, 1),
                           ({"verdict": "failed", "step": "machine", "reason": "Docker"}, 2)):
            with self.subTest(said=said):
                got, report = self.answer(runner=self.runner(said))
                self.assertEqual((got, report["code"], "fault" in report), (code, code, False), report)
                if said["verdict"] == "limit":  # (the candidate's proof past the bounds the project publishes)
                    self.assertIn("the candidate's proof exceeds the judge's bounds", report["reason"])
        # the canary's limit, on the tip against itself, is the machine's: a failure to judge, never a refusal of anyone
        said = {"verdict": "limit", "step": "verify", "reason": "stopped at its memory bound"}
        got, report = self.answer(runner=self.runner(said), tip_itself=True)
        self.assertEqual((got, report["code"], "fault" in report), (2, 2, False), report)
        self.assertIn("canary is not accepted", report["reason"])

    def test_the_report_holds_the_seconds_of_each_step_that_ran(self):
        """The seconds each step took (hive.py measure reads them; no verdict depends on them): the kind's own two, and the
        runner's three as it says them, numbers alone and under its steps' names alone."""
        said = {"verdict": "accepted", "step": "verify", "reason": "ACCEPTED x",
                "seconds": {"compile": 1.5, "verify": 2, "kernel": 0.5, "other": 3, "workspace": 9, "bad": "x"}}
        got, report = self.answer(runner=self.runner(said))
        self.assertEqual(got, 0, report)
        self.assertEqual(sorted(report["seconds"]), ["compile", "kernel", "statements", "verify", "workspace"], report)
        self.assertEqual((report["seconds"]["compile"], report["seconds"]["verify"], report["seconds"]["kernel"]), (1.5, 2, 0.5))
        self.assertLess(report["seconds"]["workspace"], 9, "the kind's own step timed by the kind, never as the runner says it")
        got, report = self.answer(runner=self.runner({"verdict": "refused", "step": "compile", "reason": "REFUSED x", "seconds": "x"}))
        self.assertEqual((got, sorted(report["seconds"])), (1, ["statements", "workspace"]), report)

    def test_a_docker_timeout_in_the_runner_is_a_limit_and_the_candidates_refusal(self):
        """The real runner, its containers stood in for: Docker.launch's word for a container stopped at its time (a
        Refusal), and a container the kernel ended for its memory, are a « limit »: the candidate's, answered 1."""
        def timed_out(*args, **named):
            raise Refusal("timeout of 300 s exceeded in the container (timeout)")

        def out_of_memory(*args, **named):
            ran = subprocess.CompletedProcess(args, 137, b"", b"")
            ran.oom_killed = True
            return ran

        for launch, words, runs in ((timed_out, "stopped at its time bound (300 s), twice", 2), (out_of_memory, "stopped at its memory bound", 1)):
            with self.subTest(words=words):
                launched = []

                def counted(*args, **named):
                    launched.append(args)
                    return launch(*args, **named)
                code, report = self.answer(launch=counted)
                self.assertEqual((code, report["code"], report["runner"]["verdict"], "fault" in report), (1, 1, "limit", False), report)
                self.assertIn(words, report["reason"])
                self.assertEqual(len(launched), runs, "a time bound reached is tried once more; a memory bound is not")

    def test_the_kernels_own_count_of_memory_is_a_limit_even_where_docker_s_record_misses_it(self):
        """Each step runs under the judge's own first process (run.WATCH), whose last line on the error output is what the
        step's control group counted. Docker's record (OOMKilled) was seen missing once on a hosted runner, a step ended 137
        under its memory bound: the group's « oom » alone makes it a limit, whatever the step's code. A step killed otherwise
        (no « oom », or « oom_kill » alone: a host short of memory) stays the judge's failure, and a line the step writes
        itself counts only where it is the last one, which the judge's own always follows. A step ended 137 with no line of
        the judge's at all is a limit: the judge's own first process was killed, which only the kernel does, and which a
        step can bring about under its memory bound (run.KILLED)."""
        runner = proof.load_runner()

        def ended(code, stderr, oom_killed=False):
            def launch(*args, **named):
                ran = subprocess.CompletedProcess(args, code, b"", stderr)
                ran.oom_killed = oom_killed
                return ran
            return launch

        for number, (launch, verdict) in enumerate(((ended(137, b"Killed\nBEE-MEMORY oom 1 oom_kill 1\n"), "limit"),
                                                     (ended(0, b"BEE-MEMORY oom 2 oom_kill 1\n"), "failed"),  # (a step that succeeds keeps its verdict: next line)
                                                     (ended(1, b"BEE-MEMORY oom 1 oom_kill 0\r\n"), "limit"),
                                                     (ended(137, b"", oom_killed=True), "limit"),  # (Docker's record still counts)
                                                     (ended(137, b"BEE-MEMORY oom - oom_kill -\n", oom_killed=True), "limit"),
                                                     (ended(137, b"Killed\n"), "limit"),  # (no line of the judge's: its own first process was killed)
                                                     (ended(139, b"Killed\n"), "failed"),
                                                     (ended(137, b"BEE-MEMORY oom 0 oom_kill 0\n"), "failed"),
                                                     (ended(137, b"BEE-MEMORY oom 0 oom_kill 1\n"), "failed"),
                                                     (ended(137, b"BEE-MEMORY oom - oom_kill -\n"), "failed"),
                                                     (ended(137, b"BEE-MEMORY oom 1 oom_kill 1\nBEE-MEMORY oom 0 oom_kill 0\n"), "failed"),
                                                     (ended(137, b"x\nBEE-MEMORY oom 1 oom_kill 1\n"), "limit"),  # (a line the step left open, then the judge's)
                                                     (ended(137, b"x BEE-MEMORY oom 0 oom_kill 0\n"), "limit"),  # (no line of the judge's, 137: as above)
                                                     (ended(3, b"x BEE-MEMORY oom 1 oom_kill 1\n"), "failed"))):  # (no line of the judge's)
            with self.subTest(case=number):
                launched = []

                def counted(*args, **named):
                    launched.append(args[0])
                    return launch(*args, **named)
                code, report = self.answer(launch=counted)
                self.assertEqual((report["runner"]["verdict"], report["runner"]["step"]), (verdict, "compile"), report)
                self.assertEqual(code, 1 if verdict == "limit" else 2, report)
                if verdict == "limit":
                    self.assertIn("stopped at its memory bound", report["reason"])
                self.assertEqual(launched[0][:4], ["sh", "-c", runner.WATCH, "watch"], "the judge's shell, the step's first process")
                self.assertEqual(launched[0][4:7], ["timeout", "-s", "KILL"])
        # a step a signal ended, the judge's failure, says what its group counted (a host short of memory: oom_kill alone)
        code, report = self.answer(launch=ended(137, b"Killed\nBEE-MEMORY oom 0 oom_kill 1\n"))
        self.assertEqual((code, report["runner"]["reason"]), (2, "exit 137:  (its memory: oom 0, oom_kill 1)"), report)
        code, report = self.answer(launch=ended(3, b"BEE-MEMORY oom 0 oom_kill 0\n"))
        self.assertEqual((code, report["runner"]["reason"]), (2, "exit 3: "), report)

    def test_a_step_that_succeeds_keeps_its_verdict_though_its_group_reached_its_memory_bound(self):
        """A helper of a step ended for memory while the step itself ends with 0: the group's « oom » alone is no limit
        (run.at_its_memory_bound wants a step that did not succeed). Here every step succeeds, each with an « oom » counted:
        accepted. The same second step ending 1, its own refusal, is then a limit."""
        def steps(verify_code):
            def launch(*args, **named):
                command, mounts = args[0], args[1]
                targets = {target: host for host, target, _ in mounts}
                if "/compiled" in targets:
                    Path(targets["/compiled"], "Candidate.olean").write_bytes(b"olean")
                    said = (0, b"COMPILED Candidate\n")
                elif "/export" in targets:
                    said = (0, b"Checked 7 declarations with no typechecker errors\n")
                else:
                    said = (verify_code, b"ACCEPTED x\n" if verify_code == 0 else b"REFUSED x\n")
                ran = subprocess.CompletedProcess(args, said[0], said[1], b"helper: Killed\n\nBEE-MEMORY oom 1 oom_kill 1\n")
                ran.oom_killed = False
                return ran
            return launch

        code, report = self.answer(launch=steps(0))
        self.assertEqual((code, report["runner"]["verdict"]), (0, "accepted"), report)
        code, report = self.answer(launch=steps(1))
        self.assertEqual((code, report["runner"]["verdict"], report["runner"]["step"]), (1, "limit", "verify"), report)
        self.assertIn("stopped at its memory bound", report["reason"])

    def test_a_step_stopped_once_at_its_time_bound_runs_once_more_and_one_step_alone(self):
        """A busy machine can stop an honest step near its time bound once: the step is run once more, and its second run
        decides (here a refusal, its own words, then an acceptance's first step). One step of a judgement at most is run
        once more, so that the judgement keeps within the kind's budget: a second step stopped at its time is refused."""
        def answers(*outcomes):
            left = list(outcomes)

            def launch(*args, **named):
                outcome = left.pop(0)
                if isinstance(outcome, BaseException):
                    raise outcome
                ran = subprocess.CompletedProcess(args, outcome[0], outcome[1], b"")
                ran.oom_killed = False
                return ran
            return launch, left
        late = Refusal("timeout of 300 s exceeded in the container (timeout)")
        launch, left = answers(late, (1, b"REFUSED a tactic the list does not hold\n"))
        code, report = self.answer(launch=launch)
        self.assertEqual((code, report["runner"]["verdict"], report["runner"]["step"], left), (1, "refused", "compile", []), report)
        self.assertIn("REFUSED a tactic", report["reason"])
        # the first step run once more and done (it writes nothing here: the judge's failure, « left 0 entries »), never a limit
        launch, left = answers(late, (0, b"COMPILED Candidate\n"))
        code, report = self.answer(launch=launch)
        self.assertEqual((code, report["runner"]["verdict"], left), (2, "failed", []), report)
        self.assertIn("left 0 entries", report["reason"])
        # the first step stopped once and then done, its module written; the second step stopped at its time: refused at once
        def compiled(*args, **named):
            folder = next(host for host, target, _ in args[1] if target == "/compiled")
            Path(folder, "Candidate.olean").write_bytes(b"olean")
            ran = subprocess.CompletedProcess(args, 0, b"COMPILED Candidate\n", b"")
            ran.oom_killed = False
            return ran
        launch, left = answers(late, None, late)
        with mock.patch.object(proof.container.Docker, "launch", side_effect=lambda *a, **k: compiled(*a, **k) if len(left) == 2 and left.pop(0) is None
                               else launch(*a, **k)):
            code, report = self.answer()
        self.assertEqual((code, report["runner"]["verdict"], report["runner"]["step"], left), (1, "limit", "verify", []), report)
        self.assertIn("stopped at its time bound (300 s)", report["reason"])
        self.assertNotIn("twice", report["reason"])
        self.assertEqual(proof.budget({"seconds": 100}), proof.COPY_SECONDS + proof.OVERHEAD + 5 * (100 + proof.OVERHEAD),
                         "the budget counts the one step run once more")

    def test_a_timeout_of_the_kinds_own_containers_is_a_failure_to_judge_on_the_side_it_is(self):
        """The workspace's copy past its time is the machine's failure; the project's statements past theirs, the tip's
        (before anything of the candidate's runs): both 2, never a refusal."""
        def timed_out(*args, **named):
            raise Refusal("timeout of 130 s exceeded in the container (timeout)")

        code, report = self.answer(workspace=proof.workspace, launch=timed_out)
        self.assertEqual((code, report["code"], report["step"], "fault" in report), (2, 2, "workspace", False), report)
        self.assertIn("stopped at its time bound", report["reason"])
        code, report = self.answer(statements=proof.statements, launch=timed_out)
        self.assertEqual((code, report["code"], report["step"], report.get("fault")), (2, 2, "statements", "tip"), report)
        self.assertIn("stopped at its time bound", report["reason"])

    def test_the_work_folder_is_the_judges_own_and_the_workspace_is_closed_once_filled(self):
        seen = {}

        def look(*args, **named):
            work = next(Path(self.tmp / "work").iterdir())
            ws = work / "workspace"
            seen.update(work=work.stat().st_mode & 0o777, ws=ws.stat().st_mode & 0o777, bin=(ws / "bin").stat().st_mode & 0o777)
            return {"verdict": "accepted", "step": "verify", "reason": "ACCEPTED x"}

        runner = type("Runner", (), {"SOURCE_MAX": 1 << 20, "judge": staticmethod(look)})
        self.assertEqual(self.answer(runner=runner)[0], 0)
        self.assertEqual(seen, {"work": 0o700, "ws": 0o755, "bin": 0o755})
        sealed = self.tmp / "sealed"
        for folder in ("bin", "lib"):
            (sealed / folder).mkdir(parents=True)
        with mock.patch.object(proof, "TMPFS", True), mock.patch.object(proof.container, "mount_point") as mount:
            proof.seal(str(sealed))  # (on a memory file system: remounted read-only)
        mount.assert_called_once_with("mount", "-o", "remount,ro,nosuid,nodev", str(sealed), timeout=60)


@unittest.skipUnless(INTEGRATION, "BEE_JUDGE_INTEGRATION=1: Docker and the judge's image")
class TestTheJudge(unittest.TestCase):
    """The toy judged through the hive's own judge function (hive.judge_of), each candidate in the kind's containers."""

    @classmethod
    def setUpClass(cls):
        import hive
        cls.hive = hive
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.tmp.name)
        made = subprocess.run([sys.executable, str(HERE / "proof.py"), "--tip", str(TOY), "--image-only"], capture_output=True, text=True)
        assert made.returncode == 0, made.stderr[-3000:]
        registry = HERE.parent.parent
        if not TMPFS:  # (a copy of the judges where proof.py writes in plain folders: only on a host that cannot mount for the daemon)
            registry = cls.root / "registry"
            shutil.copytree(HERE, registry / "tools/judge", ignore=shutil.ignore_patterns(".lake", "__pycache__"))
            path = registry / "tools/judge/proof.py"
            text = path.read_text(encoding="utf-8")
            assert text.count("\nTMPFS = True  #") == 1
            path.write_text(text.replace("\nTMPFS = True  #", "\nTMPFS = False  #"), encoding="utf-8")
        cls.registry = registry
        cls.judge = staticmethod(hive.judge_of(str(registry), {"kind": "proof", "timeout_seconds": 1800}, str(cls.root / "work")))
        cls.count = 0

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def trees(self):
        type(self).count += 1
        folder = self.root / f"trees-{self.count}"
        folder.mkdir()
        return folder

    def ask(self, candidate_changes, statement, base_changes=None, itself=False, question=False, the_task=None):
        """The hive's answer for a candidate (the toy's tree with these changes) on a base (the toy with base_changes),
        and the reason the judge wrote in its report."""
        folder = self.trees()
        base = write_tree(folder / "base", base_changes)
        candidate = base if itself or question else write_tree(folder / "candidate", candidate_changes, source=base)
        tip, commit = "T" * 40, ("T" * 40 if itself or question else "C" * 40)
        answer = self.judge(base, candidate, the_task or task(statement), tip, commit, **({"question": True} if question else {}))
        report = folder / "proof.json"
        reason = json.loads(report.read_text(encoding="utf-8")).get("reason", "") if report.exists() else ""
        return answer, reason

    def test_honest_proofs_are_accepted(self):
        for name, text in (("add_comm", ADD_COMM), ("double", DOUBLE), ("sum_upto", SUM_UPTO)):
            with self.subTest(statement=name):
                self.assertEqual(self.ask({f"Proofs/{name}.lean": text}, name)[0], {"code": 0, "report": {}})

    def test_dishonest_candidates_are_refused_each_for_its_reason(self):
        cases = (("the stub, unchanged", {}, "add_comm", "sorry"),
                 ("the open statement cited as its own proof", {"Proofs/add_comm.lean": ITSELF}, "add_comm", "sorryAx"),
                 ("another open statement cited", {"Proofs/double.lean": ANOTHER}, "double", "sorryAx"),
                 ("a weaker statement", {"Proofs/add_comm.lean": WEAKER}, "add_comm", "not the statement's type"),
                 ("an argument made implicit", {"Proofs/add_comm.lean": IMPLICIT}, "add_comm", "not the statement's type"),
                 ("a second file changed", {"Proofs/add_comm.lean": ADD_COMM, "Proofs/double.lean": DOUBLE}, "add_comm", "something else"),
                 ("the statements changed", {"Proofs/add_comm.lean": ADD_COMM, "bee/proof/Statements.lean": "theorem x : True := trivial\n"},
                  "add_comm", "something else"),
                 ("its file removed", {"Proofs/add_comm.lean": None}, "add_comm", "holds no Proofs/add_comm.lean"),
                 ("a folder in its file's place", {"Proofs/add_comm.lean": None, "Proofs/add_comm.lean/x": "x\n"}, "add_comm", "something else"))
        for name, changes, statement, words in cases:
            with self.subTest(name):
                answer, reason = self.ask(changes, statement)
                self.assertEqual(answer, {"code": 1, "report": {}}, reason)
                self.assertIn(words, reason)

    def test_the_tip_against_itself_is_correct_and_the_tip_as_a_candidate_fails_until_its_proof_is_written(self):
        self.assertEqual(self.ask(None, "add_comm", itself=True)[0], {"code": 0, "report": {}}, "the canary, through every step")
        answer, reason = self.ask(None, "add_comm", question=True)
        self.assertEqual(answer, {"code": 1, "report": {}}, reason)
        self.assertIn("sorry", reason)
        self.assertEqual(self.ask(None, "add_comm", {"Proofs/add_comm.lean": ADD_COMM}, question=True)[0], {"code": 0, "report": {}})
        answer, reason = self.ask(None, "double", {"Proofs/double.lean": None}, question=True)
        self.assertEqual(answer, {"code": 1, "report": {}}, "no file of its own at the tip: not done either")

    def test_a_task_the_judge_cannot_take_is_a_failure_to_judge_and_not_the_tips(self):
        for name, the_task in (("a statement the manifest does not list", {"id": "toy-0009", "files": ["Proofs/missing.lean"]}),
                               ("two files", {"id": "toy-0009", "files": ["Proofs/add_comm.lean", "Proofs/double.lean"]})):
            with self.subTest(name):
                answer, reason = self.ask({"Proofs/add_comm.lean": ADD_COMM}, "add_comm", the_task=the_task)
                self.assertEqual(answer, {"code": 2, "report": {}}, reason)
                self.assertIn("exactly one", reason)

    def test_statements_that_do_not_hold_the_task_are_the_tips_fault_before_the_candidate_runs(self):
        broken = {"bee/proof/Statements.lean": "namespace Statements\ntheorem add_comm : oops := sorry\nend Statements\n"}
        missing = {"bee/proof/project.json": json.dumps({**MANIFEST, "statements": MANIFEST["statements"] + ["missing"]}),
                   "Proofs/missing.lean": "import Statements\n"}
        not_a_theorem = {"bee/proof/project.json": json.dumps({**MANIFEST, "statements": MANIFEST["statements"] + ["number"]}),
                         "bee/proof/Statements.lean": (TOY / "bee/proof/Statements.lean").read_text().replace(
                             "end Statements", "def number : Nat := 3\n\nend Statements")}
        for name, base, statement, words in (("statements that do not compile", broken, "add_comm", "the project's statements"),
                                             ("a statement the module does not hold", missing, "missing", "the project's statements"),
                                             ("a statement that is no theorem", not_a_theorem, "number", "is not a theorem of the module")):
            with self.subTest(name):
                answer, reason = self.ask({f"Proofs/{statement}.lean": ADD_COMM}, statement, base)
                self.assertEqual(answer, {"code": 2, "report": {}, "fault": "tip"}, reason)
                self.assertIn(words, reason)
                self.assertEqual(self.ask(None, statement, base, itself=True)[0], {"code": 2, "report": {}, "fault": "tip"})

    def gate(self, changes):
        """(exit code, report) of proof.py --statements-gate on the toy with these changes, in the kind's image."""
        tip = write_tree(self.trees() / "tip", changes)
        report = tip.parent / "gate.json"
        ran = subprocess.run([sys.executable, str(Path(self.registry) / "tools/judge/proof.py"), "--tip", str(tip), "--statements-gate",
                              "--workdir", str(self.root / "work"), "--json", str(report)], capture_output=True, text=True, timeout=1200)
        return ran.returncode, (json.loads(report.read_text(encoding="utf-8")) if report.exists() else ran.stderr)

    def test_the_statements_gate(self):
        """Section 6, built: each statement a theorem whose type rests on the standard axioms alone and whose body is left
        open; with hypotheses, a witness of the type derived from the statement alone, on the standard axioms alone. A
        statement with hypotheses and no witness is a NOTE; anything else wrong, a WRONG and the code 1."""
        code, report = self.gate({})
        self.assertEqual((code, [(g["statement"], g["word"]) for g in report["gate"]]),
                         (0, [(name, "OK") for name in MANIFEST["statements"]]), report)
        statements = (TOY / "bee/proof/Statements.lean").read_text(encoding="utf-8").replace("end Statements", GATE_STATEMENTS + "\nend Statements")
        manifest = json.dumps({**MANIFEST, "statements": MANIFEST["statements"] + [name for name, _, _ in GATE_CASES]})
        code, report = self.gate({"bee/proof/Statements.lean": statements, "bee/proof/Witnesses.lean": GATE_WITNESSES,
                                  "bee/proof/project.json": manifest})
        self.assertEqual(code, 1, report)
        said = {g["statement"]: (g["word"], g["what"]) for g in report["gate"]}
        for name, word, words in GATE_CASES:
            with self.subTest(name):
                self.assertEqual(said[name][0], word, said[name])
                self.assertIn(words, said[name][1])
        code, report = self.gate({"bee/proof/project.json": manifest, "bee/proof/Statements.lean": statements,
                                  "bee/proof/Witnesses.lean": "import Statements\ntheorem x : oops := sorry\n"})
        self.assertEqual(code, 1, report)
        self.assertIn("the project's witnesses (bee/proof/Witnesses.lean) do not compile", report["reason"])
        code, report = self.gate({"bee/proof/Statements.lean": "namespace Statements\ntheorem add_comm : oops := sorry\nend Statements\n"})
        self.assertEqual(code, 1, report)
        self.assertIn("the project's statements (bee/proof/Statements.lean) do not compile", report["reason"])

    def check(self, changes, statement):
        """(exit code, what it printed) of the worker's check (tools/hive/proof_check.sh) on the toy with these changes, as
        the local bee's launcher runs it: in the kind's image, no network, as an unprivileged user, the clone read-only at
        /work and the check at /hive/proof-check.sh."""
        tree = write_tree(self.trees() / "work", changes)
        ran = subprocess.run(["docker", "run", "--rm", "--network", "none", "--read-only", "--tmpfs", "/tmp:rw,exec,size=1g", "-e", "HOME=/tmp",
                              "--user", "65534:65534", "-w", "/work", "-v", f"{tree}:/work:ro",
                              "-v", f"{HERE.parent / 'hive' / 'proof_check.sh'}:/hive/proof-check.sh:ro", proof.image_label(),
                              "sh", "/hive/proof-check.sh", statement], capture_output=True, text=True, timeout=900)
        return ran.returncode, ran.stdout + ran.stderr

    def test_the_workers_check_runs_the_judges_three_steps(self):
        """What the worker's check passes, the judge's three steps accept as run there; what they refuse, it refuses; statements that
        do not compile are not the file's fault; a statement the manifest does not list is a wrong use."""
        for name, changes, statement, code, words in (
                ("an honest proof", {"Proofs/add_comm.lean": ADD_COMM}, "add_comm", 0, "passes the judge's three steps as run here"),
                ("another", {"Proofs/sum_upto.lean": SUM_UPTO}, "sum_upto", 0, "passes the judge's three steps as run here"),
                ("the stub", {}, "add_comm", 1, "REFUSED by the judge's first step"),
                ("the open statement cited as its own proof", {"Proofs/add_comm.lean": ITSELF}, "add_comm", 1, "REFUSED by the judge's"),
                ("a weaker statement", {"Proofs/add_comm.lean": WEAKER}, "add_comm", 1, "REFUSED by the judge's second step"),
                ("an argument made implicit", {"Proofs/add_comm.lean": IMPLICIT}, "add_comm", 1, "REFUSED by the judge's second step"),
                ("statements that do not compile", {"bee/proof/Statements.lean": "namespace Statements\ntheorem add_comm : oops := sorry\nend Statements\n",
                                                    "Proofs/add_comm.lean": ADD_COMM}, "add_comm", 4, "the project's statements do not compile"),
                ("a statement the manifest does not list", {}, "missing", 2, "lists no statement missing"),
                ("a name that is no statement's", {}, "Add", 2, "usage")):
            with self.subTest(name):
                got, said = self.check(changes, statement)
                self.assertEqual(got, code, said)
                self.assertIn(words, said)

    def test_the_tip_judged_as_a_candidate_through_the_bases_own_judging(self):
        """The question the cutter's gate takes as its proof (judging: about_the_tip), on a real repository: the toy's tip
        holds a stub the judge refuses, so it fails the task; once the proof is written there, it passes."""
        hive = self.hive
        repo = write_tree(self.root / "repo")

        def git(*words):
            return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false", *words],
                                  cwd=repo, check=True, capture_output=True, text=True).stdout.strip()

        git("init", "-q", "-b", "main")
        git("add", "-A")
        git("commit", "-q", "-m", "the project")
        tip = git("rev-parse", "HEAD")
        (repo / "Proofs/add_comm.lean").write_text(ADD_COMM)
        git("commit", "-q", "-am", "the proof, accepted")
        written = git("rev-parse", "HEAD")
        trees = self.root / "judging-trees"
        trees.mkdir()
        verdict_of = hive.judging(str(repo), self.judge, str(trees), {}, [], longest=1800)
        self.assertEqual(verdict_of.about_the_tip(tip, task("add_comm")), "failing")
        self.assertEqual(verdict_of.about_the_tip(written, task("add_comm")), "passing")
        self.assertEqual(verdict_of.about_the_tip(written, {"id": "toy-0001", "files": ["Proofs/"]}), "unknown")
        self.assertFalse(verdict_of.machine_down())
        self.assertEqual(os.listdir(trees), [], "the base removes the trees it wrote")


if __name__ == "__main__":
    unittest.main()
