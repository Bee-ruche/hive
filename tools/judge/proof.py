#!/usr/bin/env python3
"""Bee's judge of the fourth kind, « proof »: a candidate is right when its one file is a proof, which Lean's kernel
accepts, of the statement its task names among those the project published (docs/proof-judge.md).

  proof.py --tip TREE --candidate TREE --task-file PATH --budget SECONDS [--tip-itself] [--workdir DIR] [--json FILE]
           [--keep]
  proof.py --tip TREE --image-only
  proof.py --tip TREE --statements-gate [--workdir DIR] [--json FILE]

Exit code: 0 correct, 1 refused (the candidate's doing), 2 failure to judge (the machine's, the project's or the
registry's own).
With --statements-gate (gate_main): 0 every statement passes the gate of docs/proof-judge.md, section 6 (or lacks a
witness alone: a NOTE), 1 one does not (the project's doing), 2 the gate could not run.

Who holds what. This file, the runner and its two programs (proof/run.py, proof/checker/), the list of kinds a proof
file may hold (proof/allowed-kinds.txt), the image (proof/Dockerfile), the canary (proof/canary/) and the isolation
(container.py, reading.py) are the registry's. The project's part is at ITS TIP, under paths a candidate cannot change: a
manifest that is data (bee/proof/project.json) and its statements, one Lean module (bee/proof/Statements.lean, the
module `Statements`), each statement a theorem `Statements.<name>` whose body the project leaves open. The candidate
brings ONE file, `Proofs/<name>.lean`, which proves `Statements.<name>` as the runner's contract says:
`theorem _root_.Statements.<name>.solution : type_of% @Statements.<name> := …`, importing `Statements` alone (and
Lean's `Init`).

One judgement, the tip's side first (as the reference and relay kinds do):
  1. the manifest, the task's one file and the statement it names, the time it needs against the budget, the tip's own
     shape; for a candidate, its tree the tip's everywhere but at that file, and the file's bytes read once;
  2. the workspace (a memory file system of its own): the two programs and the list of kinds, copied from the image, and
     the canary's statement, compiled there; a failure is the machine's or the registry's;
  3. the project's statements compiled from the TIP's tree, never the candidate's, and the statement the task names
     found there as a theorem; a failure is on the tip's side (`"fault": "tip"`): nothing of the candidate's has run;
  4. the candidate's file judged by the runner (proof/run.py): compiled under the whitelist, checked again by the kernel
     in a process of its own, its type compared with the statement's, its axioms audited, and checked by a second
     kernel. Accepted: 0. Refused: 1. A candidate's step stopped at its time, memory or stack bound, or a compiled
     module over its bound, is the candidate's proof past the bounds the project publishes: refused (docs/proof-judge.md,
     section 4). The workspace and the canary are the judge's own: their failures, a limit included, are failures to judge.
The tip against itself stops after step 3 and judges the canary's own proof through step 4's every container instead:
a machine that cannot mount or run the three steps says so before any candidate is charged for it.
"""

import argparse
import contextlib
import hashlib
import importlib.util
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import container  # noqa: E402
import reference  # noqa: E402  (the second kind's reading of trees and its bounded folders, as the relay kind uses them)
from reading import JudgeError, MachineFailure, Refusal, clean, log, plain, read_output  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
PROOF = os.path.join(HERE, "proof")
MANIFEST = "bee/proof/project.json"
MANIFEST_BYTES = 64 * 1024
STATEMENTS = "bee/proof/Statements.lean"  # the project's statements: the Lean module `Statements`
STATEMENTS_BYTES = 1 << 20
MODULE = "Statements"
PROOFS = "Proofs"  # a task's one file: Proofs/<name>.lean
WITNESSES = "bee/proof/Witnesses.lean"  # the project's witnesses, where it holds them: the Lean module `Witnesses` (section 6)
WITNESSES_MODULE = "Witnesses"
GATE = os.path.join(PROOF, "gate", "Gate.lean")  # the statements' gate's own program (gate_main)
GATE_LINE = re.compile(r"BEE-GATE ([a-z][a-z0-9_]*) (OK|NOTE|WRONG) (.*)")
LEAN = "4.36.0"  # the Lean release the image holds (proof/Dockerfile): a project's manifest names it, and no other
# A statement's name, as the manifest lists it and a task's file names it: lower-case, so that no file system folds two
# into one, and with no « ' », which a file name would carry badly.
NAME = re.compile(r"[a-z][a-z0-9_]{0,63}")
# What the first step refuses in any name a candidate writes (proof/checker/Compile.lean, bannedName), among what a
# NAME can hold: a statement whose name holds one of these could never be proved (`Statements.<name>.solution`).
# test_proof.py holds this list to Compile.lean's.
BANNED_INSIDE = ("native_decide", "implemented_by", "unsafe")
BANNED_PARTS = ("debug",)
NUMBERS = {"seconds": (10, 600), "memory_mb": (512, 8192)}  # each step's time bound and memory bound
OVERHEAD = 10  # seconds counted for one container's start and end, as the reference kind counts them
COPY_SECONDS = 120  # the workspace's copy from the image, and the canary's compilation: the kind's own files
OLEAN_BYTES = 64 << 20  # the project's compiled statements, as the workspace takes them
WORKSPACE_MB = 1024  # the workspace's memory file system: the two programs (about 470 MB) and the compiled modules
BUILT_MB = 128  # the project's statements compiled: what that container may write
CANARY = "BeeCanary.zero_add"
# The image's own name, from the files it is built from (the registry's: proof/Dockerfile and what it copies): an
# image built from other files is another image, never taken for this one.
IMAGE_FILES = ("Dockerfile", "allowed-kinds.txt", "checker/Compile.lean", "checker/Verify.lean", "checker/lakefile.lean")
TMPFS = True  # the workspace and the first step's output on memory file systems (False only in a copy the tests make,
#               on a host whose mounts the Docker daemon does not see: test_proof.py)
STATE = {}  # what the report says of a judgement that stops: the step, the statement, the runner's word


class TipFault(JudgeError):
    """A failure to judge on the TIP's side: the project's statements do not compile, or do not hold the statement the
    task names as a theorem (step 3). Nothing of the candidate's has run by then: its file was only read. Said as such
    in the report (`"fault": "tip"`), as the reference and relay kinds say it: the base then stops judging and charges
    no candidate."""


class Stopped(JudgeError):
    """The judge's caller told it to stop (SIGTERM: the hive's judge_process at its time): unwound as a failure to
    judge, its containers removed and its memory file systems unmounted on the way."""


# ---------------------------------------------------------------- the manifest: data, every field checked

def banned(name):
    return any(word in name for word in BANNED_INSIDE) or any(part in name.split(".") for part in BANNED_PARTS)


def check_manifest(raw):
    """The manifest as the kind uses it. Anything else than the fields below, in the shapes below: a failure to judge."""
    if not isinstance(raw, dict) or set(raw) != {"lean", "statements", *NUMBERS}:
        raise JudgeError("the manifest: exactly the fields lean, statements, " + ", ".join(sorted(NUMBERS)))
    if raw["lean"] != LEAN:
        raise JudgeError(f"the manifest's lean: {LEAN}, the release the judge's image holds")
    names = raw["statements"]
    if not isinstance(names, list) or not 1 <= len(names) <= 256 or not all(isinstance(n, str) and NAME.fullmatch(n) for n in names):
        raise JudgeError("the manifest's statements: 1 to 256 names of lower-case letters, digits and underscores, a letter first")
    if len(set(names)) != len(names):
        raise JudgeError("the manifest's statements: a name is listed twice")
    for name in names:
        if banned(name):
            raise JudgeError(f"the manifest's statement {name}: its name holds a word the first step refuses in any name, so no proof of it "
                             "could be written")
    manifest = {"lean": LEAN, "statements": list(names)}
    for name, (low, high) in NUMBERS.items():
        if type(raw[name]) is not int or not low <= raw[name] <= high:
            raise JudgeError(f"the manifest's {name}: a whole number from {low} to {high}")
        manifest[name] = raw[name]
    return manifest


def proof_file(name):
    return f"{PROOFS}/{name}.lean"


def budget(manifest):
    """The worst case of a candidate's whole judgement, in seconds: every container at its time bound (the workspace's
    copy, the statements, then the runner's three steps, one of which is run once more where it is stopped at its time
    bound, proof/run.py). The question about the tip itself needs as much (the canary goes through the same three) and is
    asked the same."""
    return COPY_SECONDS + OVERHEAD + 5 * (manifest["seconds"] + OVERHEAD)


def statement_of(task_files, manifest):
    """The statement a task names: its files must be exactly one, Proofs/<name>.lean, with <name> in the manifest. Else the
    task is the project's error, never a candidate's."""
    files = list(task_files or [])
    found = re.fullmatch(rf"{PROOFS}/([a-z][a-z0-9_]*)\.lean", files[0]) if len(files) == 1 else None
    if found is None or found.group(1) not in manifest["statements"]:
        raise JudgeError(f"the task's files must be exactly one, {PROOFS}/<statement>.lean, for a statement the manifest lists")
    return found.group(1)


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


# ---------------------------------------------------------------- the image

def image_label():
    digest = hashlib.sha256()
    for relative in IMAGE_FILES:
        with open(os.path.join(PROOF, relative), "rb") as f:
            digest.update(relative.encode() + b"\0" + f.read() + b"\0")
    return "bee-proof-judge:" + digest.hexdigest()[:16]


def image_of():
    """The image's id, built from the registry's own files where the machine does not hold it yet (the only step with
    network: a build context of those files alone, no candidate's or project's file on the machine for it)."""
    label = image_label()
    if subprocess.run(["docker", "image", "inspect", label], capture_output=True).returncode != 0:
        log(f"building the image {label} (the only step with network, before any candidate's file)")
        context = tempfile.mkdtemp(prefix="bee-proof-image-")
        try:
            for relative in IMAGE_FILES:
                os.makedirs(os.path.dirname(os.path.join(context, relative)), exist_ok=True)
                shutil.copyfile(os.path.join(PROOF, relative), os.path.join(context, relative))
            network = os.environ.get("BEE_JUDGE_NETWORK")
            command = ["docker", "build", "-q", "-t", label] + (["--network", network] if network else []) + [context]
            built = container.docker_build(command)
        finally:
            shutil.rmtree(context, ignore_errors=True)
        if built.returncode != 0:
            raise JudgeError("the proof judge's image could not be built: " + clean(built.stderr[-2000:], 2000))
    return container.image_id(label)


def load_runner():
    """The runner (proof/run.py), under a name of its own: never `run` in a process that imports this kind (the hive's
    doctor and measure). No compiled file is written beside it: the kind's folder is what an answer about the tip records
    (the hive's judge_identity)."""
    spec = importlib.util.spec_from_file_location("bee_proof_run", os.path.join(PROOF, "run.py"))
    module = importlib.util.module_from_spec(spec)
    before, sys.dont_write_bytecode = sys.dont_write_bytecode, True
    try:
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = before
    return module


# ---------------------------------------------------------------- one judgement

@contextlib.contextmanager
def scratch(path, megabytes):
    """A folder containers write in, of bounded size (reference.bounded_folder), gone when the step ends."""
    if TMPFS:
        with reference.bounded_folder(path, megabytes) as folder:
            yield folder
    else:  # (as the memory file system would be: mode 0777, the containers' user writes there)
        os.mkdir(path)
        os.chmod(path, 0o777)
        yield path


def probe(name):
    """The judge's own Lean file, compiled against the project's statements: the statement the task names is found
    there, written as a candidate writes it (an identifier: `#check`), and by its full name as a theorem."""
    return ("import Lean\nimport Statements\n"
            f"#check @Statements.{name}\n"
            "open Lean Elab Command in\n"
            "#eval show CommandElabM Unit from do\n"
            f"  match (← getEnv).find? `Statements.{name} with\n"
            "  | some (.thmInfo _) => pure ()\n"
            f"  | _ => throwError \"BEE-PROBE: Statements.{name} is not a theorem of the module\"\n")


def workspace(docker, ws):
    """Step 2: the two programs and the list of kinds copied from the image, and the canary's statement compiled, in the
    workspace. The kind's own files alone: a failure is the machine's or the registry's (JudgeError)."""
    canary = os.path.join(os.path.dirname(ws), "canary")
    os.makedirs(canary)
    shutil.copyfile(os.path.join(PROOF, "canary", "BeeCanary.lean"), os.path.join(canary, "BeeCanary.lean"))
    os.chmod(canary, 0o755)
    for folder in ("bin", "lib"):
        container.open_folder(os.path.join(ws, folder))
    script = ("set -e; cp /opt/bee/bin/bee_compile /opt/bee/bin/bee_verify /ws/bin/; cp /opt/bee/allowed-kinds.txt /ws/; "
              "cd /canary && lean -o /ws/lib/BeeCanary.olean BeeCanary.lean > /dev/null")
    reference.launch(docker, ["sh", "-c", script], [(canary, "/canary", True), (ws, "/ws", False)], 64, COPY_SECONDS, JudgeError,
                     "the workspace's copy from the image")


def statements(docker, tip, name, work, ws, seconds):
    """Step 3: the project's statements, read from the TIP's tree, compiled; the statement `name` found there as a
    theorem (probe). Only the compiled module crosses into the workspace, a regular file within OLEAN_BYTES. What fails
    is on the tip's side (TipFault)."""
    try:
        data = read_output(tip, STATEMENTS, STATEMENTS_BYTES)
    except (Refusal, OSError) as error:
        raise TipFault(f"the project's statements ({STATEMENTS}): {clean(str(error), 200)}") from None
    if data is None:
        raise TipFault(f"the project's tip holds no statements ({STATEMENTS})")
    source = os.path.join(work, "statements")
    reference.keep_file(source, f"{MODULE}.lean", data)
    reference.keep_file(source, "Probe.lean", probe(name).encode())
    with scratch(os.path.join(work, "built"), BUILT_MB) as built:
        script = (f"set -e; cd /statements; "
                  f"lean -o /built/{MODULE}.olean {MODULE}.lean > /built/log 2>&1 || {{ tail -c 600 /built/log >&2; exit 3; }}; "
                  "LEAN_PATH=/built lean Probe.lean > /built/log 2>&1 || { tail -c 600 /built/log >&2; exit 4; }")
        reference.launch(docker, ["sh", "-c", script], [(source, "/statements", True), (built, "/built", False)], 256, seconds, TipFault,
                         "the project's statements")
        compiled = reference.left(built, f"{MODULE}.olean", OLEAN_BYTES, TipFault, "the project's statements")
        if compiled is None:
            raise TipFault("the project's statements: no compiled module")
    reference.keep_file(os.path.join(ws, "lib"), f"{MODULE}.olean", compiled)


def seal(ws):
    """The workspace, once filled, closed to every writer: its folders no longer open to all (the containers' user wrote
    there), and its memory file system remounted read-only, so that no other user of a shared host, and no later step,
    can change a program or a module between the steps (the steps mount it read-only besides)."""
    for folder in ("bin", "lib"):
        os.chmod(os.path.join(ws, folder), 0o755)
    if TMPFS:
        container.mount_point("mount", "-o", "remount,ro,nosuid,nodev", ws, timeout=60)
    else:
        os.chmod(ws, 0o755)


def timed(name, step, *words):
    """A step of the kind's own, its seconds on this machine's clock in the report (STATE["seconds"], which hive.py measure
    reads: no verdict depends on them), whether it ends well or not."""
    start = time.monotonic()
    try:
        return step(*words)
    finally:
        STATE["seconds"][name] = round(time.monotonic() - start, 1)


def steps_of(said):
    """The seconds the runner says each of its steps took ({step: seconds}), as numbers alone."""
    seconds = said.get("seconds") if isinstance(said, dict) else None
    return {step: value for step, value in (seconds or {}).items() if step in ("compile", "verify", "kernel")
            and type(value) in (int, float) and 0 <= value < 1e6} if isinstance(seconds, dict) else {}


def verdict_of(said, what):
    """The runner's verdict as this kind answers it: accepted, or Refusal, or a failure to judge (JudgeError)."""
    STATE["runner"] = said
    if said["verdict"] == "accepted":
        return
    if said["verdict"] == "refused":
        raise Refusal(f"{what}: {said['step']}: {said['reason']}")
    if said["verdict"] == "limit":
        raise Refusal(f"{what}: the candidate's proof exceeds the judge's bounds ({said['step']}: {said['reason']}; docs/proof-judge.md, "
                      "section 4)")
    raise JudgeError(f"{what}: the judge failed ({said['step']}: {said['reason']})")


def judge(args, work):
    """One judgement, step by step (the module's text). Returns the report's figures; Refusal: code 1; JudgeError: code 2."""
    container.new_judgement()  # (its host name, the same in every container of it)
    STATE["step"] = "manifest"
    manifest = read_manifest(args.tip)
    name = statement_of(args.task_file, manifest)
    STATE["statement"] = name
    needed = budget(manifest)
    if needed > args.budget:
        raise JudgeError(f"the manifest's bounds add up to {needed} s, above the {args.budget} s a judgement of this project is given")
    path = proof_file(name)
    reference.tip_is_ready(args.tip, [path])
    runner, candidate = load_runner(), None
    if not args.tip_itself:  # what can be told of a candidate without running anything is told first
        STATE["step"] = "candidate's tree"
        reference.only_the_unit_differs(args.tip, args.candidate, [path])
        try:
            data = read_output(args.candidate, path, runner.SOURCE_MAX)
        except Refusal as error:
            raise Refusal(f"{path}: not a plain file within {runner.SOURCE_MAX} bytes ({clean(str(error), 200)})") from None
        if data is None:
            raise Refusal(f"the candidate holds no {path}")
        candidate = os.path.join(reference.keep_file(os.path.join(work, "candidate"), f"{name}.lean", data), f"{name}.lean")
    image = image_of()
    docker = container.Docker(image, memory=f"{manifest['memory_mb']}m")
    with scratch(os.path.join(work, "workspace"), WORKSPACE_MB) as ws:
        STATE["step"], STATE["seconds"] = "workspace", {}
        timed("workspace", workspace, docker, ws)
        STATE["step"] = "statements"
        timed("statements", statements, docker, args.tip, name, work, ws, manifest["seconds"])
        seal(ws)
        bounds = {"seconds": manifest["seconds"], "memory": f"{manifest['memory_mb']}m", "tmpfs": TMPFS}
        if args.tip_itself:
            STATE["step"] = "canary"
            said = runner.judge(image, ws, os.path.join(PROOF, "canary", "Solution.lean"), CANARY, ["BeeCanary"], **bounds)
            STATE["runner"] = said
            STATE["seconds"].update(steps_of(said))
            if said["verdict"] != "accepted":
                raise JudgeError(f"the kind's own canary is not accepted on this machine ({said['verdict']}, {said['step']}: {said['reason']})")
            return {}
        STATE["step"] = "judged"
        said = runner.judge(image, ws, candidate, f"{MODULE}.{name}", [MODULE], **bounds)
        STATE["seconds"].update(steps_of(said))
        verdict_of(said, path)
    return {}


# ---------------------------------------------------------------- the statements' gate (docs/proof-judge.md, section 6)

def gate_program(manifest, witnesses):
    """The gate's Lean file: the imports, the gate's own program (gate/Gate.lean), and one line per statement of the
    manifest. The names are the manifest's, checked (NAME), and written between « » as Lean reads any name."""
    with open(GATE, encoding="utf-8") as f:
        program = f.read()
    imports = "import Lean\nimport Statements\n" + (f"import {WITNESSES_MODULE}\n" if witnesses else "")
    lines = "".join(f'#eval beeGate "{name}" `Statements.«{name}» `{WITNESSES_MODULE}.«{name}»\n' for name in manifest["statements"])
    return imports + program + "\n" + lines


def gate(args, work):
    """The statements of the tip (--tip) through the gate of section 6, in the kind's image, without network: the
    statements compiled, the witnesses compiled where the project holds them (WITNESSES), then the gate's program
    (gate/Gate.lean), whose lines say, for each statement of the manifest, OK, NOTE or WRONG and why. [(name, word,
    what)], in the manifest's order. Statements or witnesses that do not compile: Refusal (the project's doing). The
    machine's failures, or a program that does not say one line for each statement: JudgeError."""
    STATE["step"] = "manifest"
    manifest = read_manifest(args.tip)
    sources = {}
    for path, module in ((STATEMENTS, MODULE), (WITNESSES, WITNESSES_MODULE)):
        try:
            data = read_output(args.tip, path, STATEMENTS_BYTES)
        except (Refusal, OSError) as error:
            raise Refusal(f"{path}: not a plain file within {STATEMENTS_BYTES} bytes ({clean(str(error), 200)})") from None
        if data is not None:
            sources[module] = data
    if MODULE not in sources:
        raise Refusal(f"the project's tip holds no statements ({STATEMENTS})")
    witnesses = WITNESSES_MODULE in sources
    source = os.path.join(work, "statements")
    for module, data in sources.items():
        reference.keep_file(source, f"{module}.lean", data)
    reference.keep_file(source, "Gate.lean", gate_program(manifest, witnesses).encode("utf-8"))
    docker = container.Docker(image_of(), memory=f"{manifest['memory_mb']}m")
    STATE["step"] = "gate"
    with scratch(os.path.join(work, "built"), BUILT_MB) as built:
        script = (f"set -e; cd /statements; "
                  f"lean -o /built/{MODULE}.olean {MODULE}.lean > /built/log 2>&1 || {{ tail -c 600 /built/log >&2; exit 3; }}; "
                  + (f"LEAN_PATH=/built lean -o /built/{WITNESSES_MODULE}.olean {WITNESSES_MODULE}.lean > /built/log 2>&1 "
                     "|| { tail -c 600 /built/log >&2; exit 4; }; " if witnesses else "")
                  + "LEAN_PATH=/built lean Gate.lean 2> /built/log || { tail -c 600 /built/log >&2; exit 5; }")
        try:
            ran = reference.launch(docker, ["sh", "-c", script], [(source, "/statements", True), (built, "/built", False)], 256,
                                   3 * manifest["seconds"], JudgeError, "the statements' gate")
        except MachineFailure:
            raise
        except JudgeError as error:
            said = str(error)
            if "exit status 3." in said:
                raise Refusal(f"the project's statements ({STATEMENTS}) do not compile: {said.partition('exit status 3.')[2].strip()}") from None
            if "exit status 4." in said:
                raise Refusal(f"the project's witnesses ({WITNESSES}) do not compile: {said.partition('exit status 4.')[2].strip()}") from None
            raise
    found = {}
    for line in ran.stdout.decode("utf-8", "replace").splitlines():
        heard = GATE_LINE.fullmatch(line.strip())
        if heard is None:
            continue
        name, word, what = heard.groups()
        if name not in manifest["statements"] or name in found:
            raise JudgeError(f"the gate's program said a line it should not ({clean(line, 200)})")
        found[name] = (word, clean(what, 300))
    missing = [name for name in manifest["statements"] if name not in found]
    if missing:
        raise JudgeError(f"the gate's program said nothing of {len(missing)} statement(s) ({', '.join(missing[:5])})")
    return [(name, *found[name]) for name in manifest["statements"]]


def gate_main(args):
    """--statements-gate: the gate (gate), its lines on the standard output, one per statement, and its report (--json):
    {"kind": "proof", "gate": [{"statement", "word", "what"}], "code"}. 0 when no line says WRONG, 1 when one does or the
    statements or witnesses do not compile, 2 when the gate could not run (entry, as a judgement's)."""
    if args.workdir:
        os.makedirs(args.workdir, exist_ok=True)
    work = tempfile.mkdtemp(prefix="proof-gate-", dir=args.workdir)
    try:
        said = gate(args, work)
    except Refusal as refusal:
        message = f"the statements' gate: WRONG: {clean(str(refusal), 2000)}"
        print(message, file=sys.stderr)
        write_report(args.json, {"kind": "proof", "code": 1, "reason": message, **STATE})
        return 1
    finally:
        shutil.rmtree(work, ignore_errors=True)
    for name, word, what in said:
        print(f"{word} {name}: {what}")
    code = 1 if any(word == "WRONG" for _, word, _ in said) else 0
    write_report(args.json, {"kind": "proof", "code": code, "gate": [{"statement": n, "word": w, "what": t} for n, w, t in said], **STATE})
    return code


def write_report(path, report):
    """The report, whole or not at all."""
    if not path:
        return
    folder = os.path.dirname(os.path.abspath(path))
    os.makedirs(folder, exist_ok=True)
    fd, temporary = tempfile.mkstemp(dir=folder, prefix=".proof-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(json.dumps(report, indent=1, sort_keys=True) + "\n")
        os.replace(temporary, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(temporary)
        raise


def main(argv=None):
    parser = argparse.ArgumentParser(description="Bee's judge of the fourth kind: a proof Lean's kernel accepts.")
    parser.add_argument("--tip", required=True, help="the project's tip, written out (the base's tree)")
    parser.add_argument("--candidate", help="the candidate's tree, written out")
    parser.add_argument("--task-file", action="append", help="the file the task lists: Proofs/<statement>.lean")
    parser.add_argument("--budget", type=int, default=3600, help="seconds a whole judgement of this project is given")
    parser.add_argument("--tip-itself", action="store_true", help="the commit judged is the tip's: does the machine work?")
    parser.add_argument("--workdir", help="where this judgement's folders are made")
    parser.add_argument("--json", help="where the report is written")
    parser.add_argument("--keep", action="store_true", help="keep the work folder")
    parser.add_argument("--image-only", action="store_true", help="prepare the judge's image, and stop")
    parser.add_argument("--statements-gate", action="store_true", help="the tip's statements and witnesses through the gate of section 6, and stop")
    args = parser.parse_args(argv)
    if args.statements_gate:
        return gate_main(args)
    if args.image_only:
        read_manifest(args.tip)  # (a manifest the judge cannot take stops the run's image step: nothing would be judged)
        log("image ready: " + image_of())
        return 0
    if not args.tip_itself and not args.candidate:
        raise JudgeError("--candidate is needed, unless --tip-itself")
    if args.workdir:
        os.makedirs(args.workdir, exist_ok=True)
    work = tempfile.mkdtemp(prefix="proof-", dir=args.workdir)  # (0700: Docker's daemon, root, mounts what is in it; no other user reads it)
    try:
        figures = judge(args, work)
    finally:
        if args.keep:
            log(f"work folder kept: {work}")
        else:
            shutil.rmtree(work, ignore_errors=True)
    write_report(args.json, {"kind": "proof", "code": 0, **STATE, **figures})
    log(f"correct: {STATE.get('statement')}")
    return 0


def stop(code, message, json_path, fault=None):
    """The judge stops (1 refused, 2 failure to judge): the reason on the error output, and in the report."""
    message = plain(message, 4000)  # (one line, no mention, no link: whatever the reason quotes)
    print(message, file=sys.stderr)
    try:
        write_report(json_path, {"kind": "proof", "code": code, "reason": message, **({"fault": fault} if fault else {}), **STATE})
    except (OSError, ValueError):
        pass
    return code


def stopped(number, frame):
    raise Stopped(f"stopped by its caller (signal {number})")


def entry(argv):
    """The judge's exit code for its command line: main's, or the code of how it stopped (1 refused; 2 a failure to judge,
    on the tip's side or not; 2 a defect of the judge's own), with the report written as it stopped."""
    where = next((argv[i + 1] for i, word in enumerate(argv[:-1]) if word == "--json"), None)
    try:
        return main(argv)
    except Refusal as refusal:
        return stop(1, f"judge: REFUSED: {clean(str(refusal), 2000)}", where)
    except TipFault as error:
        return stop(2, f"judge: failure to judge, on the tip's side (not the candidate's): {clean(str(error), 2000)}", where, "tip")
    except JudgeError as error:
        return stop(2, f"judge: failure to judge: {clean(str(error), 2000)}", where)
    except Exception:  # noqa: BLE001 — a defect of the judge itself: never a success, never a raw trace
        return stop(2, "judge: internal error: " + clean(traceback.format_exc(), 3000), where)


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, stopped)
    sys.exit(entry(sys.argv[1:]))
