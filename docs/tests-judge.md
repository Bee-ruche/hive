# The judge's fifth kind: `tests`, its first level (data)

**Status: built, not yet offered.** The founder decided on a fifth kind of judge, `tests`, built in lots (issue 199,
its last comment). This page is its first lot, the **data** level: the kind (`tools/judge/tests/tests.py`), its commands in
the judge's containers (`tools/judge/tests/tests_play.sh`), its step budget (`tools/judge/tests/tests_steps.c`), its toy project
(`tools/judge/tests/tests_toy/`) and its tests (`tools/judge/tests/test_tests.py`). No project can name it yet: the hive's table
of kinds (`JUDGE_MODULES` in `tools/hive/hive.py`), the architect's skill and the settings' kinds do not list it, and a
project file that says `"kind": "tests"` is refused as any unknown kind is. It is offered once it is proven, in a
later lot.

The kind serves a project whose progress is **its tests**: a library in C, and a growing set of cases that pin what
it does. A bee's work is one new case. The judge accepts it when it pins something the tip's cases do not, measured
by the judge itself, in whole numbers.

## What the judge decides

A candidate is **one new case file**: an input, and the answer it expects. The project's protected driver plays it.
Nothing the candidate sends is built or run: its file is read as bytes on the host, and only its input reaches the
tip's driver, in a container.

The candidate is correct when, in the same judgement as the tip's own cases, all three hold:

1. **The answer is the library's.** The library as the tip holds it, run twice on the case's input, gives twice
   exactly the status and the bytes the case expects. A case whose expected answer differs is refused; at this level a
   difference is never taken for a bug in the library (bugs are a later level).
2. **It covers more.** In **one function** of the library, the case covers at least the manifest's `floor` of lines
   that none of the tip's cases covers, **or** at least `floor` branches that none of them takes. Lines and branches are
   gcov's, counted by function, a line or a branch counted once whatever the number of runs.
3. **It kills more.** It kills at least one mutant of the library that none of the tip's cases kills.

So the same case submitted twice is refused the second time (under the same name the tip holds it already; under
another name its input is a tip's case's), and so is any case that adds nothing to what the tip's cases cover and
kill.

The answer is 0 (correct), 1 (refused) or 2 (a failure to judge), as for every kind. The report gives what was
measured, in whole numbers, on a refusal too: `cases`, `mutants`, `stillborn`, `killed_tip`, `killed_tip_by_steps`,
`lines_tip`, `branches_tip`, and for a candidate `new_lines`, `new_branches` (the most in one function), `killed_new`
and `killed_new_by_steps`.

## Words

- The **library** is the project's C files the kind measures and mutates (`library` in the manifest).
- The **driver** is the project's own program around the library (`driver`): it reads a case's input on its
  standard input, writes the library's answer on its standard output and ends with a status from 0 to 63. The
  statuses above 63 are the kind's own (below).
- A **case** is one file, `<cases>/<name>.case`, its name of lower-case letters, digits, `-` and `_`.
- A **mutant** is the library with one change at one place, made by the judge (below). A mutant is **killed** by a case
  when, on that case's input, it answers otherwise than the library does (another status, other bytes, a crash, or past
  the step budget), the same way twice.
- A **stillborn** mutant does not compile or link: it is never played, and counts for nobody.

## The case file

One form, byte for byte, and no other:

```
input <n>
<the n bytes of the input>
answer <status> <m>
<the m bytes of the answer>
```

Each line ends with one line feed (LF), and so do the input's and the answer's bytes, whatever they hold: the file is
`input <n>\n`, the input, `\nanswer <status> <m>\n`, the answer, `\n`, and nothing after. The numbers are decimal with
no leading zero; the status is from 0 to 63. The lengths make the form exact for any bytes, binary included. The whole
file is at most `case_bytes`, the answer at most `answer_bytes`. For instance, the toy's case `1+2`:

```
input 3
1+2
answer 0 2
3

```

(the answer is `3` and its line feed, two bytes, then the file's own last line feed).

## The manifest `bee/tests/project.json`: data

```json
{
 "library": ["lib/calc.c"],
 "include": ["lib"],
 "driver": ["bee/tests/driver.c"],
 "cases": "cases",
 "std": "c99",
 "floor": 2,
 "cases_most": 1000, "case_bytes": 8192, "answer_bytes": 1024, "mutants_most": 2000,
 "steps": 1000000, "run_seconds": 10, "build_seconds": 300, "play_seconds": 600,
 "memory_mb": 1024, "output_mb": 256, "jobs": 4
}
```

Exactly these fields, each checked against a floor and a cap of the kind's own (`tests.NUMBERS`). `library` and
`driver` are C files; `include` the folders given to the compiler (`-I`); `cases` the folder of the cases, apart from
every other path of the manifest and from `bee/`; `std` one of `c89`, `c99`, `c11`, `c17` and their `gnu` forms. The
library and the driver are built by the kind itself (`gcc -std=<std> -O0`), with no build script of the project's.
`floor` is the gain rule's floor; `steps` the step budget of one run; `run_seconds` the clock's bound of one run;
`build_seconds` and `play_seconds` the bounds of the kind's containers (the budget of a judgement is
`build_seconds + 2 × play_seconds + 30`, which must fit `judge.timeout_seconds`); `jobs` how many builds or plays run side
by side in one container. The tip's folder of cases holds case files and nothing else, at most `cases_most` of them,
no two with the same input; a project with no case yet holds no folder (git keeps no empty one), and its first case
makes it.

A project protects the manifest, the library, its headers and the driver (`protected` in its file), as every kind's
files are protected. The folder of the cases is the candidates' to add to.

## The mutants

Made by the judge, on the host, from the library's files as the tip holds them (`tests.mutants`), in a fixed order: the
manifest's order of the files, then the places in a file, then the replacements below. Comments, string and character
literals and preprocessing lines (`#…`, their continuations included) are never changed.

| At the place of | A mutant puts |
| --- | --- |
| `<`, `<=`, `>`, `>=` | two others each: `<` by `<=` and `>=`; `<=` by `<` and `>`; `>` by `>=` and `<=`; `>=` by `>` and `<` |
| `==`, `!=` | the other |
| `&&`, `\|\|` | the other |
| `+`, `-` | the other |
| `*` (a product: after an operand), `/`, `%` | `/`, `*`, `*` |
| `++`, `--`, `+=`, `-=` | the other |
| a decimal integer constant `n` (its suffix kept) | `n + 1` and `n - 1` (`0` by `1` alone) |

**All the mutants are played: no draw, and no list kept apart** (the hive's run holds no secret, and needs none: a
case that kills a mutant pins a behaviour of the library, whoever knows the mutant). A library that gives more than
`mutants_most` is a failure to judge: the project raises the bound, or cuts the library into the files it measures.
Each mutant is compiled on its own: its file rewritten at its one place, compiled where its own folder holds nothing
else (its includes come from the tip's folder through `-iquote`, and `__FILE__` is the same as the library's), and
linked with the library's other files. A mutant that does not compile is stillborn.

A mutant is played on the tip's cases in the order of their names **up to its first kill**: one kill is enough to
count it killed, so the cases after it are not needed. The candidate's case is played on the mutants the tip's cases
leave alive. Every one of those is played.

## Exactness

Every figure is a whole number, and every comparison is between two numbers of the same judgement, on the same
machine, from the same binaries. The tip is measured in the candidate's own judgement, never taken from an earlier
one. What could still differ between two plays is the outcome of one run; the kind fixes it so:

- **A step budget, not a clock, ends a run that goes on.** The library's objects are compiled with
  `-fsanitize-coverage=trace-pc`: the compiler calls the kind's own function (`tests_steps.c`) at the start of every
  basic block of the library's code. A run past `steps` blocks ends at once, with the kind's status 99. The same binary
  on the same input passes the budget, or not, on any machine and at any load. For a mutant, it is a kill (it answers
  otherwise: status 99); for the library on a case, it is the case's refusal (or, on a tip's case, the tip's fault).
- **A run stopped by the clock is never a kill.** The clock (`run_seconds`, through `timeout`: statuses 124 and 137)
  only stands behind the budget, for what the budget does not count (the driver's own code, the system's). A run it
  stops is a failure to judge (2), on whichever side: a stop on a tip's case is the tip's fault, and so is a mutant
  stopped on a tip's case, because a kill missed there would make a candidate's case look like it kills a mutant more.
- **A kill must be the same twice.** A run that answers otherwise than the library is played once more: the same
  answer twice is a kill; two answers is a failure to judge (2), the tip's fault on a tip's case. The library itself is
  run twice on every case: a tip's case it answers two ways is the tip's fault; a candidate's case it answers two ways is
  refused.
- **Each run is alone.** No argument and no environment (`env -i`), its standard output bounded (`ulimit -f`, past it
  the run ends on a signal, which is an answer like another), its address space bounded (`ulimit -v`: a mutant that
  allocates without end fails to allocate, the same each time, rather than being killed by the machine).
- **The coverage is the library's own runs'.** The coverage is read from a build of its own (gcov's counters, written
  when a run ends), run on each case after the library's runs, with no answer-sized bound on what it writes (the
  counters of a large library are far larger than an answer; the container's work folder bounds them). Each of its runs
  must end with the status the library's run of the case ended with, and every file of the library must have its
  counters: otherwise the coverage is not measured, which is a failure to judge (the tip's fault on the tip's cases).

A status from the kind's own range in a run of the library on a case says what ended it: 99 the step budget, 124 or
137 the clock, 128 + n the signal n. On a candidate's case: the step budget, or a signal (a crash), is a refusal (a
crash is a bug, which this level does not take), the clock a failure to judge.

`test_tests.py` holds each of these: two whole judgements of the same case give the same figures, and two judgements of
the tip itself; a library whose mutants never end is measured the same twice, the step budget killing them; a driver
that sleeps on one answer gives a failure to judge, the tip's when the sleeping run is a mutant's on a tip's case; the
library with eight more copies of its code, never called, gives the toy's own coverage and kills.

## One judgement

For a task whose one file is `<cases>/<name>.case`:

1. **Read and check.** The manifest; the task's file; the budget against `judge.timeout_seconds`; the tip's cases. For a
   candidate: its tree is the tip's plus that one file (and the folder of the cases where the tip has none), the tip
   holds nothing at that path, the file is a plain file within `case_bytes`, in the case file's form, and its input is
   no tip's case's. All of this before anything runs.
2. **The mutants** are made on the host, from the library at the tip.
3. **The build** (one container): the library as the tip holds it, and each mutant, into binaries.
4. **The tip's cases** (one container): the library twice on each case, its coverage over them all (gcov, `-b`, on a
   build of its own in that container), and every mutant on them up to its first kill.
5. **The candidate's case** (one container): the library twice on its input, its coverage, and each mutant the tip's
   cases leave alive.
6. **The verdict**, on the host, from what the containers left (read through the safe reader, bounded): the answer, then
   the floor, then the kills.

Steps 3 and 4 run the tip's code on the tip's cases alone: a failure there (a build that fails, a tip's case whose
answer is not the library's, a run stopped by the clock, an unstable kill) is on the tip's side (`"fault": "tip"`), as
the other kinds say it. The tip against itself (`--tip-itself`) stops after step 4, answered 0: the machine builds and
plays, and the tip's cases are sound.

Every container is the common judge's image (gcc, gcov, a POSIX shell), without network, read-only, unprivileged,
bounded in time, memory and processes; what it writes is a memory file system of bounded size, gone when the judgement
ends (`reference.bounded_folder`). The kind's commands are the registry's, mounted read-only. The decisions are taken on
the host: the containers write plain lines and gcov's JSON, which the host reads.

## The feasibility measured

Measured on 20 December 2026 with the toy library (`tests_toy/lib/calc.c`, 157 lines) and with it copied 5 and 20 times
over (769 and 3,064 lines, each copy's functions renamed: a library much of which no case reaches), cases drawn at
random, the kind's commands run as `test_tests.py` runs them (one container, 4 processors, `jobs` 4):

| Library | Mutants (stillborn) | Tip's cases (drawn) | Their kills, lines, branches | Build: the library and every mutant | Play: the tip's cases, every mutant | Whole question about the tip |
| --- | --- | --- | --- | --- | --- | --- |
| 157 lines | 111 (7) | 53 | 81, 87, 68 | 0.7 s | 0.8 s | 1.5 s |
| 157 lines | 111 (7) | 203 | 82, 87, 68 | 0.7 s | 2.7 s | 3.4 s |
| 769 lines | 555 (35) | 53 | 80, 85, 66 | 6.2 s | 8.5 s | 14.7 s |
| 3,064 lines | 2,220 (140) | 53 | 79, 86, 66 | 66 s | 38 s | 104 s |
| 3,064 lines | 2,220 (140) | 203 | 82, 88, 69 | 66 s | 145 s | 211 s |

Docker's own start of each container comes on top (the budget counts 10 s for each of the three). A candidate's case adds
one play of the library and of the mutants the tip's cases leave alive, one run each (two for a kill). A mutant's build
is one compile of its file and one link: about 30 ms each at 3,064 lines, 4 side by side, so it grows with the number of
mutants times the size of the file, about as the square of a file's size.


One compile per mutant fits a judgement of this kind as far as these sizes go: the build of the mutants grows with the
number of mutants times the time to compile the mutated file, and the play with the mutants the tip's cases leave alive
times the cases. A library past a few thousand lines in one file, or with many cases and many survivors, needs one of
two levers, for a later lot: a build once with a mutant selector (each mutant behind a switch read when the run starts),
or the mutants of a line played only on the cases that run that line (gcov says it per case).

## The project's judge check, and the hive

Not yet: the kind is not offered. Before it is, a later lot wires it as the reference kind is wired: its entry in
`JUDGE_MODULES` and `JUDGE_MOUNTS`, its call (`the_tests_judge`), the doctor's and `hive.py measure`'s reading of its
manifest, a task's shape (one case file, the goal « correct »), the architect's skill and the settings' kinds, its
example project and its judge check.

## Tests

```
python3 tools/judge/tests/test_tests.py                          # the reading, the mutants, whole judgements on the toy (gcc and gcov)
BEE_JUDGE_INTEGRATION=1 python3 tools/judge/tests/test_tests.py   # + whole judgements in the judge's containers
```

The first runs anywhere gcc and gcov are (the kind's commands run there without Docker: `launch_here`, the tests' own
stand-in for the container); the second needs Docker and root or `sudo -n` for the bounded folders, as the other kinds'
meta-tests do. The hive's CI runs both, in the job « The judges ».
