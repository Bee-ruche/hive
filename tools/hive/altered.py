#!/usr/bin/env python3
"""Altered inputs: what the cases of a « reference » project's judge do not show (hive.py measure --small-errors,
docs/hosting.md, "Measuring a project"). The project's own generator draws cases as at a judgement, each is changed at
random in one to four places, and the project's reference and the unit its tip holds answer them.

  altered.py --tip TREE --unit NAME --json FILE [--errors DIR] [--inputs N] [--seconds S] [--seed HEX] [--workdir DIR]

--errors: a folder of small changes of the unit's files the judge passed, 0/<path>, 1/<path>, and so on, each holding
the file it changes. Each is laid over the tip's unit, built, and asked the inputs the tip's own unit answered as the
reference does: an input it answers otherwise tells it from the unit.

It judges nothing: no verdict reads its report. An altered input may be one the project never promised to answer, so a
person reads each difference before calling it a fault. Where the reference itself stops on an input (its sanitizer, a
time bound), the input is left out and counted.

Everything of the project (its scripts, its programs, the unit) runs in the judge's containers, as at a judgement
(tools/judge/reference.py: Judgement), but for one thing: a program is asked many files of cases in one container, by a
small shell loop, so it has room for a few processes. This program changes nothing under tools/judge, whose files are part
of every project's judge version.

Exit code: 0, the report written; 2, the search could not be made (the report says why, where it could be written).
"""

import argparse
import contextlib
import hashlib
import math
import os
import random
import shutil
import signal
import struct
import sys
import tempfile
import time
import traceback

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "judge"))

import container  # noqa: E402
import reference  # noqa: E402
from reading import JudgeError, Refusal, clean, log, plain, read_output  # noqa: E402

# The altered inputs asked of the tip's own unit. The rarest fault this search has found (cjsonRustBee, 29 December 2026: a
# unit accepted that stops where the original answers) showed on one altered input in 150,000: missed once in 800 at this many.
INPUTS = 1_000_000
ERROR_INPUTS = 300_000    # those asked of each small change: a change often shows on many more inputs than a fault left in
SECONDS = 600             # no step of the search is begun past this
FIRST, ROUND = 10_000, 100_000  # the inputs of the first round, which says how long they and their answers are; the most of the next ones
ROUND_BYTES = 32 << 20    # the most bytes of inputs in one round, and of answers as the rounds before it foretell them
GROUPS = (500, 25, 1)     # the inputs of one file of cases; the smaller ones where a program stops on most of the files
FILES_MOST = 4000         # the most files of cases one container is given
ASK_SECONDS = 60          # one container that asks
ALONE_MOST = 500          # the most inputs asked one by one, the shortest first, to find one that shows a difference by itself (a file's, whole)
PROCESSES = 16            # what a unit's container has room for: the shell's loop, the clock and the driver
# What a changed byte becomes, half the time or so: the bounds of a byte, and what texts and formats are made of.
WORTH = bytes([0, 1, 2, 3, 4, 7, 8, 0x0A, 0x1F, 0x20, 0x3F, 0x40, 0x7F, 0x80, 0x81, 0xC0, 0xFE, 0xFF]) + b"-+019azA()[]{}\"'=,.\\;:*/%<>&#"
# One file of cases after another, each in the place where a driver reads its cases; its answers kept under the file's number,
# or the exit status it stopped with (137: killed at its time). $1: how many stops end the loop; $2: the seconds of one file.
LOOP = """most=$1 seconds=$2 stops=0
shift 2
for given in /given/*; do
  number=${given##*/}
  rm -f /answers/answers
  cp "$given" /cases/cases || exit 9
  timeout -s KILL "$seconds" "$@" </dev/null >/dev/null 2>&1
  code=$?
  if [ "$code" = 0 ] && [ -f /answers/answers ]; then
    mv /answers/answers "/answers/a$number"
  else
    echo "$code" > "/answers/s$number"
    stops=$((stops + 1))
    [ "$stops" -lt "$most" ] || exit 0
  fi
done
"""


class Cut(Exception):
    """A container that asks ended before its last file (its time, its memory): what it left until then stands."""


# ---------------------------------------------------------------- the inputs

def alter(case, others, draw, most):
    """A case changed in one to four places, `most` bytes long at most. Half the time its length stays (a byte drawn, one of
    WORTH, a bit turned, a byte one more or one less), so that a format with lengths in it is still one; otherwise a byte or a
    piece may come, go or come twice, a piece of another case may come in, and the end may go. `draw()`: a number from 0 to 1."""
    data, ways = bytearray(case), 4 if draw() < 0.5 else 9
    for _ in range(1 + int(4 * draw())):
        size, way = len(data), int(ways * draw())
        at = int(size * draw())
        if way < 4 or way == 5:
            if not size:
                continue
            if way == 0:
                data[at] = int(256 * draw())
            elif way == 1:
                data[at] = WORTH[int(len(WORTH) * draw())]
            elif way == 2:
                data[at] ^= 1 << int(8 * draw())
            elif way == 3:
                data[at] = (data[at] + (1 if draw() < 0.5 else 255)) & 255
            else:
                del data[at]
        elif way == 8:
            del data[int((size + 1) * draw()):]
        else:
            if way == 4:
                piece = bytes([WORTH[int(len(WORTH) * draw())]])
            elif way == 6:
                piece = bytes(data[at:at + 1 + int(8 * draw())])
            else:
                other = others[int(len(others) * draw())]
                start = int(len(other) * draw())
                piece = other[start:start + 1 + int(40 * draw())]
            if size + len(piece) <= most:
                place = int((size + 1) * draw())
                data[place:place] = piece
    return bytes(data)


def altered_inputs(cases, count, seed, most):
    """`count` altered cases at most, each once, drawn from the seed alone."""
    draw = random.Random(seed).random
    return list(dict.fromkeys(alter(cases[int(len(cases) * draw())], cases, draw, most) for _ in range(count)))


def groups_of(inputs, size):
    return [inputs[at:at + size] for at in range(0, len(inputs), size)]


def read_answers(data, count):
    """[(status, bytes)]: a file of `count` answers taken apart, or None where it is not one."""
    answers, at, end = [], 0, len(data)
    for index in range(count):
        if at + 9 > end:
            return None
        position, status, size = struct.unpack_from("<IBI", data, at)
        at += 9
        if position != index or status not in (0, 1) or (status and size) or at + size > end:
            return None
        answers.append((status, data[at:at + size]))
        at += size
    return answers if at == end else None


# ---------------------------------------------------------------- asking

class Search(reference.Judgement):
    """The containers of one search: a judgement's, and the loop that asks a program many files of cases in one container."""

    def __init__(self, image, manifest, work, name):
        super().__init__(image, manifest, work)
        self.name, self.unit = name, manifest["units"][name]

    def seconds_of(self, bound, size):
        """The seconds a file of `size` cases has, where all of a judgement's have `bound`: its share, two more to start in."""
        return min(bound, math.ceil(bound * size / self.unit["cases"]) + 2)

    def ask(self, command, binary, where, groups, seconds, stops, processes, what):
        """What a program does with each group of inputs, as a file of cases of its own: its file of answers (bytes), the exit
        status it stopped with (a whole number), or None where the loop ended before that group."""
        given = self.folder("given")
        os.mkdir(given)
        for number, group in enumerate(groups):
            reference.keep_file(given, f"{number:05d}", reference.frame_cases(group))
        most = max((sum(4 + len(case) for case in group) for group in groups), default=0)
        got = []
        with reference.bounded_folder(self.folder("cases"), reference.megabytes(most)) as cases, \
                reference.bounded_folder(self.folder("answers"), reference.megabytes(reference.STREAM_BYTES)) as answers:
            try:
                reference.launch(self.docker, ["sh", "-c", LOOP, "ask", str(stops), str(seconds), *command],
                                 [(binary, where, True), (given, "/given", True), (cases, "/cases", False), (answers, "/answers", False)],
                                 processes, ASK_SECONDS, Cut, what)
            except Cut as cut:
                log(f"{cut}: what it answered until then stands")
            for number in range(len(groups)):
                stopped = self.left_by(answers, f"s{number:05d}", 16)
                if stopped is not None:
                    got.append(int(stopped) if stopped.strip().isdigit() else 1)
                else:
                    got.append(self.left_by(answers, f"a{number:05d}", reference.STREAM_BYTES))
        shutil.rmtree(given, ignore_errors=True)
        return got

    @staticmethod
    def left_by(folder, name, most):
        """A file the loop left, or None (none there, or not a plain file within its bound)."""
        try:
            return read_output(folder, name, most)
        except (Refusal, OSError):
            return None

    def ask_reference(self, folder, inputs):
        """([(group, its file of answers)], how many inputs these hold) of the inputs the reference answers. It is asked files
        of 500, then the inputs of those it stopped on again by 25, then one by one, as long as less than half are answered:
        a file is lost for one input the reference does not take."""
        answered, count, left_over = [], 0, inputs
        for size in GROUPS:
            groups = groups_of(left_over, size)[:FILES_MOST]
            if not groups:
                break
            got = self.ask(["/ref/reference", self.name], folder, "/ref", groups, self.seconds_of(self.manifest["reference_seconds"], size),
                           len(groups) + 1, self.manifest["build_processes"] + 4, "the reference, on altered inputs")
            left_over = []
            for group, answers in zip(groups, got):
                if isinstance(answers, bytes) and read_answers(answers, len(group)) is not None:
                    answered.append((group, answers))
                    count += len(group)
                elif isinstance(answers, int):
                    left_over += group
            if 2 * count >= len(inputs):
                break
        return answered, count

    def ask_unit(self, folder, groups, stops, what):
        size = max((len(group) for group in groups), default=1)
        return self.ask(["/unit/driver"], folder, "/unit", groups, self.seconds_of(self.manifest["run_seconds"], size), stops, PROCESSES, what)

    def ask_tip(self, folder, files):
        """What the tip's own unit does with the files the reference answered, [(group, the reference's file of answers)]: those it
        answers the same way, without the inputs it answers otherwise; these inputs, each with the reference's answer; and the
        files it stopped on, each a list of the same pairs. They are asked again in smaller files, as the reference's are, as
        long as less than half of the inputs are answered."""
        agreed, wrong, count, whole = [], [], 0, sum(len(group) for group, _ in files)
        for size in (*GROUPS[1:], None):
            stopped = []
            for (group, expected), answers in zip(files, self.ask_unit(folder, [group for group, _ in files], len(files) + 1,
                                                                       "the tip's unit, on altered inputs")):
                if answers == expected:
                    agreed.append((group, expected))
                elif isinstance(answers, bytes):
                    others = differing(group, expected, answers)
                    wrong += others
                    shown = {case for case, _ in others}
                    kept = [pair for pair in zip(group, read_answers(expected, len(group))) if pair[0] not in shown]
                    if kept:
                        agreed.append(framed(kept))
                else:
                    if answers is not None:
                        stopped.append(list(zip(group, read_answers(expected, len(group)))))
                    continue
                count += len(group)
            if size is None or not stopped or 2 * count >= whole:
                return agreed, wrong, stopped
            files = [framed(part) for pairs in stopped for part in groups_of(pairs, size)][:FILES_MOST]

    def alone(self, folder, suspects, what):
        """The shortest of these inputs, (input, the reference's (status, bytes)), that a unit's driver answers otherwise when it
        is given that input alone, with what it did; or None. ALONE_MOST of them are asked, in one container that ends at the
        first stop: each before it was answered."""
        suspects = by_length(suspects)[:ALONE_MOST]
        got = self.ask_unit(folder, [[case] for case, _ in suspects], 1, what)
        for (case, expected), answers in zip(suspects, got):
            if answers is None:
                break
            if answers != reference.frame_answers([expected]):
                own = answers if isinstance(answers, int) else (read_answers(answers, 1) or [None])[0]
                return {"input": case.hex(), "reference": said(expected), "unit": said(own)}
        return None


def said(answer):
    """What a program did with one input, for the report."""
    if isinstance(answer, int):
        return {"stopped": answer}
    if answer is None:
        return {"unread": True}
    status, data = answer
    return {"refused": True} if status else {"answer": data.hex()}


def framed(pairs):
    """(the inputs, their file of answers) of [(input, the reference's answer)]."""
    return [case for case, _ in pairs], reference.frame_answers([right for _, right in pairs])


def by_length(suspects):
    """[(input, the reference's answer)], the shortest inputs first."""
    return sorted(suspects, key=lambda suspect: (len(suspect[0]), suspect[0]))


def differing(group, expected, answers):
    """[(input, the reference's answer)] of a group's inputs the unit answered otherwise; every one where its file of answers
    is not one."""
    theirs, ours = read_answers(answers, len(group)), read_answers(expected, len(group))
    return [(case, right) for number, (case, right) in enumerate(zip(group, ours)) if theirs is None or theirs[number] != right]


# ---------------------------------------------------------------- the search

def small_change(search, folder, pool, what):
    """What tells a built small change from the tip's unit, over the inputs of `pool` that both the reference and that unit
    answer the same: {"told": one input it answers otherwise, alone}, or {"inputs": how many it answered as they do}, with
    "together": true where it answered otherwise among other inputs and never alone."""
    count, together = 0, False
    for groups in pool:
        for (group, expected), answers in zip(groups, search.ask_unit(folder, [group for group, _ in groups], 1, what)):
            if answers is None:
                break
            if answers == expected:
                count += len(group)
                continue
            suspects = list(zip(group, read_answers(expected, len(group)))) if isinstance(answers, int) else differing(group, expected, answers)
            found = search.alone(folder, suspects, what)
            if found is not None:
                return {"told": found}
            together = True
    return {"inputs": count, **({"together": True} if together else {})}


def search_unit(args, work):
    """The whole search: the report's fields."""
    container.new_judgement()  # (its host name, the same in every container of it)
    began = time.monotonic()
    manifest = reference.read_manifest(args.tip)
    if args.unit not in manifest["units"]:
        raise JudgeError("no unit of this name in the project's manifest")
    unit = manifest["units"][args.unit]
    errors = sorted((name for name in os.listdir(args.errors) if name.isdigit()), key=int) if args.errors else []
    search = Search(reference.image_of(manifest), manifest, work, args.unit)

    sources = search.folder("reference-sources")
    reference.copy_paths(args.tip, manifest["reference"], sources, JudgeError)
    folder = search.build_reference(sources)
    built = search.folder("unit-sources")
    reference.copy_paths(args.tip, unit["files"], built, JudgeError, file_limit=manifest["unit_bytes"], files_only=True)
    reference.copy_paths(args.tip, manifest["skeleton"], built, JudgeError)
    own, _ = search.build_unit(built, args.unit, JudgeError)

    seed = bytes.fromhex(args.seed) if args.seed else reference.draw_seed()
    report = {"unit": args.unit, "seed": seed.hex(), "inputs": 0, "answered": 0, "same": 0, "differ": 0, "stopped": 0, "own": [], "errors": []}
    size = max(1, min(FIRST, args.inputs, reference.STREAM_BYTES // (9 + unit["answer_bytes"]), ROUND_BYTES // (4 + unit["case_bytes"])))
    pool, pooled, differs, stops, bytes_in, bytes_out, number = [], 0, [], [], 0, 0, 0
    # (half of the time for the tip's own unit where small changes wait behind it)
    until = args.seconds / 2 if errors else args.seconds
    while report["inputs"] < args.inputs and (number == 0 or time.monotonic() - began < until):
        drawn = reference.parse_cases(search.generate(folder, args.unit, unit["cases"], hashlib.sha256(seed + f"/cases/{number}".encode()).digest()), unit)
        inputs = altered_inputs(drawn, min(size, args.inputs - report["inputs"]), hashlib.sha256(seed + f"/altered/{number}".encode()).digest(), unit["case_bytes"])
        number += 1
        report["inputs"] += len(inputs)
        answered, count = search.ask_reference(folder, inputs)
        report["answered"] += count
        agreed, wrong, stopped = search.ask_tip(own, answered) if answered else ([], [], [])
        report["same"] += sum(len(group) for group, _ in agreed)
        report["differ"], report["stopped"] = report["differ"] + len(wrong), report["stopped"] + len(stopped)
        differs = by_length(differs + wrong)[:ALONE_MOST]
        stops = sorted(stops + stopped, key=lambda file: (len(file), sum(len(case) for case, _ in file)))[:ALONE_MOST]
        if errors and pooled < ERROR_INPUTS and agreed:
            pool.append(agreed)
            pooled += sum(len(group) for group, _ in agreed)
        if not agreed and not wrong:  # (the reference, or the unit, stops on every input: other draws would do the same)
            break
        bytes_in += sum(4 + len(case) for group, _ in answered for case in group)
        bytes_out += sum(len(expected) for _, expected in answered)
        size = max(1, min(ROUND, 10 * size, ROUND_BYTES * report["answered"] // bytes_in, ROUND_BYTES * report["answered"] // bytes_out))

    stopping = []
    for file in stops:  # (the smallest files it stopped on, as many as are asked whole)
        if stopping and len(stopping) + len(file) > ALONE_MOST:
            break
        stopping += file
    for suspects, what in ((differs, "differ"), (stopping, "stopped")):
        if suspects:
            found = search.alone(own, suspects, "the tip's unit, one altered input at a time")
            report["own"].append(found if found is not None else {"together": what})

    for name in errors:
        if time.monotonic() - began >= args.seconds or not pool:
            report["errors"].append({"left": True})
            continue
        changed = {}
        for path in unit["files"]:
            try:
                data = read_output(args.errors, f"{name}/{path}", manifest["unit_bytes"])
            except (Refusal, OSError) as error:
                raise JudgeError(f"--errors: {name}/{path}: {clean(str(error), 200)}") from None
            if data is not None:
                changed[path] = data
        if not changed:
            raise JudgeError(f"--errors: {name} holds no file of the unit")
        kept = {}
        for path, data in changed.items():
            with open(os.path.join(built, path), "rb") as f:
                kept[path] = f.read()
            put(built, path, data)
        try:
            driver, _ = search.build_unit(built, args.unit, Refusal)
            report["errors"].append(small_change(search, driver, pool, "the unit with a small change, on altered inputs"))
        except Refusal as refusal:  # (built a moment ago by the judge: a build at the edge of its time, say)
            report["errors"].append({"unbuilt": plain(str(refusal), 200)})
        finally:
            for path, data in kept.items():
                put(built, path, data)
    return report


def put(folder, path, data):
    """One of the unit's files written over the copy this program made of it (copy_paths: a plain file of its own)."""
    with open(os.path.join(folder, path), "wb") as f:
        f.write(data)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Altered inputs asked of a reference project's reference and unit.")
    parser.add_argument("--tip", required=True, help="the project's tip, written out")
    parser.add_argument("--unit", required=True, help="a unit the tip holds written")
    parser.add_argument("--errors", help="a folder of small changes of the unit's files: 0/<path>, 1/<path>, ...")
    parser.add_argument("--inputs", type=int, default=INPUTS, help="the altered inputs asked of the tip's own unit")
    parser.add_argument("--seconds", type=int, default=SECONDS, help="no step is begun past this")
    parser.add_argument("--seed", help="64 hexadecimal digits instead of a seed drawn here: the same inputs again")
    parser.add_argument("--workdir", help="where the search's folders are made")
    parser.add_argument("--json", required=True, help="where the report is written")
    args = parser.parse_args(argv)
    if args.seed is not None and not reference.SEED.fullmatch(args.seed):
        raise JudgeError("--seed: 64 hexadecimal digits")
    if args.inputs < 1 or args.seconds < 1:
        raise JudgeError("--inputs, --seconds: from 1")
    if args.workdir:
        os.makedirs(args.workdir, exist_ok=True)
    work = tempfile.mkdtemp(prefix="altered-", dir=args.workdir)
    os.chmod(work, 0o755)
    signal.signal(signal.SIGTERM, reference.stopped)  # (told to stop: what it mounted unmounted, its containers and folder removed)
    try:
        report = search_unit(args, work)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    reference.write_report(args.json, {"kind": "altered", "code": 0, **report})
    return 0


def stop(message, path):
    """The search stops: the reason on the error output, and in the report."""
    message = plain(message, 4000)
    print(message, file=sys.stderr)
    with contextlib.suppress(OSError, ValueError):
        reference.write_report(path, {"kind": "altered", "code": 2, "reason": message})
    return 2


if __name__ == "__main__":
    where = next((sys.argv[i + 1] for i, word in enumerate(sys.argv[:-1]) if word == "--json"), None)
    try:
        sys.exit(main())
    except JudgeError as error:
        sys.exit(stop(f"altered: {clean(str(error), 2000)}", where))
    except Exception:  # noqa: BLE001 (a defect of this program: said, never a raw trace)
        sys.exit(stop("altered: internal error: " + clean(traceback.format_exc(), 3000), where))
