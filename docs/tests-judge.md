# The judge's fifth kind: `tests`

**Status: offered.** The founder decided on a fifth kind of judge, `tests`, built in lots (issue 199, its last
comment), and offered it on 21 December 2026. This page is its **data** level, in three lots: the first built it, the
second hardened it (who writes what the host reads, mutants left out, the runner's words, the sanitizers), the third
wired it into the hive (below, "The project's judge check, and the hive"). Its second level, **bugs**, was offered on
22 December 2026: a project takes it by naming `bugs` in its manifest (below, "The bugs level"). The rest of this page
is the data level's. The kind (`tools/judge/tests/tests.py`), its commands in the judge's containers
(`tools/judge/tests/tests_play.sh`), its runner (`tools/judge/tests/tests_run.c`), its step budget
(`tools/judge/tests/tests_steps.c`), its toy project (`tools/judge/tests/tests_toy/`) and its tests
(`tools/judge/tests/test_tests.py`). A project names it with `"kind": "tests"` under `judge` in its file; a project of
kind K2 (build) may take it (`hive/settings.json`). Its file names no `judge.history`: this judge reads no commit.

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
   difference is never taken for a bug in the library.
2. **It covers more.** In **one function** of the library, the case covers at least the manifest's `floor` of lines
   that none of the tip's cases covers, **or** at least `floor` branches that none of them takes. Lines and branches are
   gcov's, counted by function, a line or a branch counted once whatever the number of runs.
3. **It kills more.** It kills at least one mutant of the library that none of the tip's cases kills.

And one more, which refuses: **the library's sanitizers do not report on it.** The library and its driver built with
AddressSanitizer and UndefinedBehaviorSanitizer play the candidate's input too; where they report (or that build ends
otherwise than the library's), the case is refused, as a bug is not taken at this level. A library that cannot be
built with them is played without them (`sanitizers` 0).

So the same case submitted twice is refused the second time (under the same name the tip holds it already; under
another name its input is a tip's case's), and so is any case that adds nothing to what the tip's cases cover and
kill.

The answer is 0 (correct), 1 (refused) or 2 (a failure to judge), as for every kind. The report gives what was
measured, in whole numbers, on a refusal too: `cases`, `mutants`, `stillborn`, `killed_tip`, `killed_tip_by_steps`,
`left_out_tip`, `lines_tip`, `branches_tip`, and for a candidate `new_lines`, `new_branches` (the most in one function),
`killed_new`, `killed_new_by_steps`, `left_out_new` and `sanitizers` (1 where the library could be built with its
sanitizers, which then played the case).

## Words

- The **library** is the project's C files the kind measures and mutates (`library` in the manifest).
- The **driver** is the project's own program around the library (`driver`): it reads a case's input on its
  standard input, writes the library's answer on its standard output and ends with a status from 0 to 63: a run of the
  library that ends otherwise is no answer a case may expect.
- A **case** is one file, `<cases>/<name>.case`, its name of lower-case letters, digits, `-` and `_`.
- A **mutant** is the library with one change at one place, made by the judge (below). A mutant is **killed** by a case
  when, on that case's input, it answers otherwise than the library does (another status, other bytes, a crash, an answer past
  its bound, or past the step budget), the same way three times ("Exactness").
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

Exactly these fields, and `bugs` where the project takes the bugs level (below, "The bugs level"), each checked against a floor and a cap of the kind's own (`tests.NUMBERS`). `library` and `driver` are C files;
`include` the folders given to the compiler (`-I`); `cases` the folder of the cases, apart from every other path of
the manifest and from `bee/`; `std` one of `c89`, `c99`, `c11`, `c17` and their `gnu` forms. The library and the
driver are built by the kind itself (`gcc -std=<std> -O0`), with no build script of the project's. `floor` is the gain
rule's floor; `steps` the step budget of one run; `run_seconds` the clock's bound of one run; `build_seconds` and
`play_seconds` the bounds of the kind's containers (the budget of a judgement is `build_seconds + 2 × play_seconds +
30`, which must fit `judge.timeout_seconds`); `jobs` how many builds or plays run side by side in one container. The
tip's cases are the entries of its folder named `<name>.case`, at most `cases_most` of them, each a plain file in the
case file's form, no two with the same input; any other entry (a `.gitkeep`, a README, a folder of notes) is no case
and is left alone. A project with no case yet may hold no folder (git keeps no empty one), and its first case makes
it.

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
Each mutant is compiled on its own: its file rewritten at its one place, compiled in a folder where it stands in the
place of the library's own file, beside links to what stands beside that file in the tip (a header there has the path it
has for the library, and `__FILE__` is the same as the library's), and
linked with the library's other files. A mutant that does not compile is stillborn.

A mutant is played on the tip's cases in the order of their names **up to its first kill**: one kill is enough to
count it killed, so the cases after it are not needed. The candidate's case is played on the mutants the tip's cases
leave alive. Every one of those is played.

## Exactness

Every figure is a whole number, and every comparison is between two numbers of the same judgement, on the same
machine, from the same binaries. The tip is measured in the candidate's own judgement, never taken from an earlier
one. What could still differ between two plays is the outcome of one run; the kind fixes it so:

- **The runner says how a run ended, from what it saw.** Every run goes through the kind's runner (`tests_run.c`), which
  writes one word: `exit:N`, `signal:N`, `long` (an answer past its bound: `answer_bytes` + 1024 bytes, which the
  runner reads through a pipe, ending the run there), `steps`, `clock`, `oom`, `killed` (a SIGKILL the runner did not
  send and cannot name: the memory bound where the container's count cannot be read, or the program's own) or `setup`
  (the run could not be set up: its files, its bounds, its user, its program). `clock`, `oom`, `killed` and `setup` are
  the runner's own: no exit status a program chooses reads as one of them. `steps` is a mark the program writes on a
  descriptor of the runner's (below): a program could write it itself, which is then its own way of ending, as any
  other. The clock is a deadline the runner keeps itself (`poll`), whatever the run does.
- **A step budget, not a clock, ends a run that goes on.** The library's objects are compiled with
  `-fsanitize-coverage=trace-pc`: the compiler calls the kind's own function (`tests_steps.c`) at the start of every
  basic block of the library's code. A run past `steps` blocks writes its mark where the runner reads it and ends at
  once: `steps`. The same binary on the same input passes the budget, or not, on any machine and at any load. For a
  mutant, it is a kill (it answers otherwise); for the library on a case, it is the case's refusal (or, on a tip's case,
  the tip's fault).
- **A run the clock or the memory bound ends is never a kill.** The clock (`run_seconds`) only stands behind the
  budget, for what the budget does not count (the driver's own code, the system's); the memory bound is the
  container's (`oom`: the runner reads the container's own count of such ends). For the library itself, on its first
  run or its second, such an end (or `killed`, or `setup`) is a failure to judge (2), the tip's fault on a tip's case,
  never the case's refusal. For a mutant, it leaves the mutant out (below); a mutant's run that could not be set up is
  the machine's, a failure to judge.
- **A kill must be the same three times.** A run that answers otherwise than the library is played twice more: the
  same answer three times is a kill. The library itself is run twice on every case: a tip's case it answers two ways is the tip's
  fault; a candidate's case it answers two ways is refused.
- **A mutant left out counts for nobody.** A mutant that answers one input two ways, or whose run the clock or the
  memory bound ended, on a tip's case or on the candidate's, is **left out**: neither a kill, nor a survivor, nor a
  fault of the tip's (`left_out_tip`, `left_out_new`). Left out on a tip's case, it is not played on the candidate's;
  left out on the candidate's, it is no kill of the candidate's. The library itself must be stable for any of this.
- **A kill is the mutation's doing.** Each shard of mutants first plays a control: the library unmutated, linked as a
  mutant is, as that shard's user, once on each case. A case the control does not answer as the library's own run did
  (its answer shows its user, its `HOME` or its `TMPDIR`) is refused; a tip's case, the tip's fault.
- **Each run is alone.** No argument and no environment but the one the kind gives (gcov's folder, the sanitizers'
  options, a `TMPDIR` and `HOME` of its own), the umask 077, its address space bounded (a mutant that allocates without
  end fails to allocate, the same each time), its stack 8 MB whatever the machine gives its own programs (a recursion ends at
  the same depth everywhere; a machine whose hard limit is below sets up no run: `setup`), what it writes into files
  bounded. When it ends, every process of its user is killed and reaped (the runner is their subreaper), and what its
  user owns at the top of `/tmp` and `/dev/shm` and in its `TMPDIR` is removed; the runner then makes sure no process of the user is left, not even a
  zombie, and finds none before a run either: else it fails, and the play with it (a failure to judge).
- **A build says one date; a run reads the machine's clock.** Every compiler is given the same `SOURCE_DATE_EPOCH` (the
  first second of 2000): `__DATE__` and `__TIME__` are the same in every judgement. Nothing fixes the clock a run reads:
  a library whose answer shows the day or the time of its run is not for this kind, since a case that pins such an
  answer is the tip's fault from the next day on.
- **The coverage is the library's own runs'.** The library the kind plays is built with gcov's counters too: the first
  of its two runs on a case leaves them, in a folder of their own, and they are added to the cases' before (gcov-tool,
  as a user of its own). Root takes from that folder only the files the build names, each a plain file (no link, no
  pipe) within its bound, read out by the library's user once no process of it is left.
  Every file of the library must have its counters after a run that ended as a driver ends: otherwise the coverage is
  not measured, which is a failure to judge (the tip's fault on the tip's cases).

On a candidate's case, the library's run ending past the step budget, past its answer's bound, or on a signal (a crash)
is a refusal (a crash is a bug, which this level does not take); the clock or the memory bound, a failure to judge.

The sanitizers' build plays the candidate's case once. Its answer, not only its end, must be the library's: a report
(status 86) or another answer refuses the case. Its step budget is four times the library's (its checks may add blocks
of their own): past it, the sanitizers say nothing either way, which is a failure to judge, as their build ended by the
clock, the memory bound or a run that could not be set up.

## Who writes what

A case is data, but the code it runs on may have a memory bug, in the library or in one of its mutants: a run taken
over by its input must not change what the host reads. So:

- The build container runs as every judge's container does (user 65534, no capability): it compiles, and runs no
  built program.
- A play container starts as root, with no capability but `SETUID` and `SETGID`, the rest of the judges' isolation
  kept (no network, a read-only system, no new privileges, its bounds). Its shell, the kind's own, alone writes what
  the host reads (the answers, the words, the coverage, the outcomes), in folders and files that are root's.
- Every built program runs through the runner under a user of its own, with no group and no capability: the library
  as one user, each shard of mutants as another, gcov and gcov-tool (which read what a run wrote) as a third. A run can
  write none of root's files, nor signal the shell, the runner or a run of another user; when it ends, every process of
  its user is killed, before the next run of that user. Its answer reaches the shell through the runner's pipe alone.
  The runner's own process that kills them holds none of the runner's descriptors.
- What the host reads is read through the safe reader, bounded: the results' memory file system is sized from
  `cases_most`, `answer_bytes`, the library's files and the mutants, its number of files from the cases. Where the
  container's count of memory ends cannot be read, the play says so in the log.

`test_tests.py` plays a driver that, on its input, writes into every file of the play it reaches, creates the files the
host reads, leaves forged counters (a link, a pipe, a large file), files in `/tmp` and its `TMPDIR` for its later runs,
and a process out of its group and session that writes into the answers of later runs of its user, and signals its
parent: the figures and the verdicts are those of the same driver without it, and the driver itself says it reached
the play's files and wrote none of another user's, nor found a former run's state. With the runner's change of user
taken out, the same test fails.

`test_tests.py` holds each of these: two whole judgements of the same case give the same figures, and two judgements of
the tip itself; a library whose mutants never end is measured the same twice, the step budget killing them; a driver
that sleeps on one answer gives a failure to judge, and a mutant that sleeps on a tip's case is left out; a mutant that
answers with an address of its stack is left out; the library with eight more copies of its code, never called, gives
the toy's own coverage and kills; a case on which the sanitizers report is refused; the runner's words, one by one.

## One judgement

For a task whose one file is `<cases>/<name>.case`:

1. **Read and check.** The manifest; the task's file; the budget against `judge.timeout_seconds`; the tip's cases. For a
   candidate: its tree is the tip's plus that one file (and the folder of the cases where the tip has none), the tip
   holds nothing at that path, the file is a plain file within `case_bytes`, in the case file's form, and its input is
   no tip's case's. All of this before anything runs.
2. **The mutants** are made on the host, from the library at the tip.
3. **The build** (one container): the library as the tip holds it, and each mutant, into binaries.
4. **The tip's cases** (one container): the library twice on each case, its coverage over them all (gcov, `-b`), and
   every mutant on them up to its first kill.
5. **The candidate's case** (one container): the library twice on its input, its coverage, the library built with its
   sanitizers once, and each mutant the tip's cases leave alive and do not leave out.
6. **The verdict**, on the host, from what the containers left (read through the safe reader, bounded): the answer, then
   the sanitizers, then the floor, then the kills.

Steps 3 and 4 run the tip's code on the tip's cases alone: a failure there (a build that fails, a tip's case whose
answer is not the library's, the library's run stopped by the clock or unstable) is on the tip's side (`"fault": "tip"`), as
the other kinds say it. The tip against itself (`--tip-itself`) stops after step 4, answered 0: the machine builds and
plays, and the tip's cases are sound.

Every container is the common judge's image (gcc, gcov, a POSIX shell), without network, read-only, bounded in time,
memory and processes, unprivileged but for a play container's two capabilities ("Who writes what"); what it writes is a memory file system of bounded size, gone when the judgement
ends (`reference.bounded_folder`). The kind's commands are the registry's, mounted read-only. The decisions are taken on
the host: the containers write plain lines and gcov's JSON, which the host reads.

## The bugs level

A project takes it by naming `bugs` in its manifest; a project that does not is judged as the rest of this page says.

**What it makes public.** An accepted bug file is a working reproduction of a bug nobody has fixed yet, often one of memory,
in a public repository; so is a refused candidate's, in its author's fork. Take this level for a library whose
maintainers know of it and accept that: one of your own, or one whose maintainers said yes. A library others rely on, whose
maintainers want its bugs told to them in private first, is not for it. The architect answers for this; no part of the
hive checks it.

At this level a bee's work is one new **bug file**: an input on which the library's sanitizers, AddressSanitizer and
UndefinedBehaviorSanitizer, report a bug that no bug file of the tip still shows (a **report**); or, where the manifest
names two references, an input that both references answer the same way and the library otherwise (a **difference**).

**The manifest** takes one optional field, in one of these two forms:

```json
"bugs": {"folder": "bugs", "most": 50, "references": [], "differences": 0}
"bugs": {"folder": "bugs", "most": 50, "differences": 1,
         "references": [{"files": ["bee/ref_a/main.c"], "include": []}, {"files": ["bee/ref_b/main.c"], "include": []}]}
```

`folder` is where the bug files are, apart from the folder of the cases as from every other path of the manifest and
from `bee/`; `most` (1 to 1,000) how many bugs may still show at the tip; `references` is empty or names exactly two
programs ("The references", below); `differences` is how many differences may still be open at the tip: 0 without
references, 1 to `most` with them. Without `bugs` the judge does what the rest of this page says, with the same commands,
figures and verdicts. With it, an ordinary case has the same verdict and figures, but for what the references add ("An
ordinary case, where there are references", below); a refusal for a bug then says where to claim it.

**The bug file** is `<folder>/<name>.case`, its name as a case's: the task's folder says which question is asked. Two
forms, byte for byte, at most `case_bytes`. A report:

```
input <n>
<the n bytes of the input>
report
```

that is `input <n>\n`, the input, `\nreport\n`, and nothing after. It says nothing of the report: the judge sees it. This
form is refused under the folder of the cases. A difference has the case file's form ("The case file"), its status and
its answer being those the references give; without references it is refused.

**What is accepted as a report.** Before anything runs: the candidate's tree is the tip's plus that one new file; the
file has the form; its input is that of no case and of no bug file of the tip; the tip holds fewer than `cases_most` bug
files; and the tip's bug files with this one more fit one play ("The bound on bug files", below). Then, on the library
and driver built with both sanitizers (`reported`), all of these:

1. Fewer than `most` of the tip's bug files still show their bug, or are unread (below).
2. The input is played three times; each run ends with status 86 and leaves one report, of a kind of the list below.
3. The report's place is in the library. Its first stack is read from the top (a later one, where the memory was
   allocated or freed, never is); frames that name no file, or a file that is not the project's (the C library's, the
   sanitizers' own), are passed over; the first that names one of the project's must name a file of `library`, or one
   under a folder of `include` that is neither the driver nor under `bee/`.
4. The three reports are the same: their kind, their file and their function.
5. None of the tip's bug files that still show a bug shows one at that **place**, the file and the function.

**The references.** Two programs written apart from the library and from each other, that answer the same inputs by the
same protocol as the driver: the input on the standard input, the answer on the standard output, a status from 0 to 63.
Each is `files` (its C files) and `include` (its own folders of headers), none of them, nor a folder that holds or is
held by one, the library's, the driver's, the cases', the bugs' or the other reference's; they may be under `bee/`. The
judge builds each from its own files alone, in a folder that holds nothing else, with `std`, `-O0` and the kind's step
budget; one that cannot be built is the tip's fault. It runs each through the runner, as a user of its own, with the
bounds of a run of the library.

A reference that ends with status **64** says that the specification leaves the answer to that input open: nobody's
answer is then wrong. The judge does not check that the references are right, nor that they are independent: the
architect answers for both. An architect who takes the references out of the manifest takes the differences out of the
bugs' folder in the same change: without references, that form is ill-formed, and the tip's fault.

**What is accepted as a difference.** Before anything runs, the same checks as for a report. Then fewer than `most` of
the tip's bug files still show or are open, and fewer than `differences` of its differences are open. Then the input is
played: twice by the library as the cases play it, once by the library with both sanitizers, twice by each reference. All
of these:

1. The two references give one answer, status and bytes, each both times, and neither says 64.
2. That answer is the file's.
3. The library ends as a driver ends, the same way both times, and its answer is another.
4. The library with its sanitizers ends as a driver ends. A report there is refused: it is claimed as a report, where it
   is one this level takes, and the refusal says so.

A reference that crashes, passes its steps or its answer's bound, or answers two ways gives no answer: the difference is
refused. A run of the library or of a reference that the clock, the memory bound or a kill the runner did not send ends
is a failure to judge (2).

**One difference at a time.** Nothing the judge measures says where the cause of a wrong answer is, so it cannot tell
whether two differences are one bug. It counts them: at most `differences` are open at the tip, and another waits for a
fix. At 1, no bug is paid twice as a difference while it is open. An architect who raises it accepts that some may be. A
**report** and a difference may still be one bug: a check that is missing can overflow on one input and only give a wrong
answer on another, and nothing measured links the two. Both may then be taken, once each.

**An ordinary case, where there are references.** They play the candidate's input too, twice each. Where they give one
same answer and the library another, the case is refused, whatever answer it expects: it would pin what looks like a bug,
to be claimed under the bugs' folder. Where they say 64, disagree or give no answer, the verdict is what it is without
them. A reference's run that the clock, the memory bound or a kill ends is a failure to judge.

**One report of a function at a time.** The kind is read, held to the list below and said in the judge's words, but it
does not tell two bugs apart: one check that is missing shows as a `heap-buffer-overflow`, a `SEGV`, a
`negative-size-param` or an undefined behaviour according to the input, and is taken once. The price: another bug in the
same function, truly another, is refused until the first is fixed. The kinds are a closed list:

- AddressSanitizer's `heap-buffer-overflow`, `stack-buffer-overflow`, `stack-buffer-underflow`,
  `dynamic-stack-buffer-overflow`, `global-buffer-overflow`, `heap-use-after-free`, `stack-use-after-scope`,
  `stack-use-after-return`, `SEGV`, `negative-size-param`, `param-overlap` (whatever the function called), `double-free`
  and `bad-free`;
- UndefinedBehaviorSanitizer's messages for C, each by the words it starts with, up to the first value it quotes
  (`undefined: signed integer overflow`; the list is `tests.UNDEFINED_KINDS`).

**A library with `#line` directives** has no bugs level: its reports would name other files than its own, and the judge
could not tell where a bug is. Where a file of the library's, of its folders of headers or of the driver's holds one, a bug
question and the tip against itself are a failure to judge, the tip's fault; an ordinary case is judged as ever. In a
file that is no `.c`, `.h`, `.inc` or `.def`, only a directive with its number written out is taken for one: `#line 12`,
alone or with a name in quotes, and `# 12` with a name in quotes.

**A stack overflow is not taken yet**: the sanitizers' frames are larger than the library's own, and nothing the judge
sees proves that the library overflows without them, since its own run may end by the same signal for another bug. An
ordinary case refused for a crash is told to claim it here only where a report of the sanitizers shows it, and no stack
overflow.

**What is refused as a report**, with a reason that says which: no report, more than one, or one of another kind; a
report in the driver, or at a place the judge cannot read; a bug where the tip already shows one, by the same input or by
another; `most` reached; an input past the step budget (the sanitized library's, four times `steps`), past its answer's
bound, or ended by a signal the sanitizers do not report (`abort()`, for one); a stack overflow. An allocation of an
absurd size that fails is no report by itself: a null pointer then read is one. A candidate's input whose run the clock
or the memory bound ends, a run ended by a kill the runner did not send, and one that could not be set up, are failures
to judge (2), as everywhere in the kind.

**The life of a bug.** An accepted bug file is at the tip, and its place is taken as long as it shows: each bug question,
and the tip against itself, plays the tip's bug files again, twice each. One that shows at either run still shows. Once
the library is fixed, both runs end as a driver ends: the file is then counted as fixed (`bugs_fixed`), its place is
free, it no longer counts towards `most`, and nothing is at fault. The architect moves its input to the folder of the
cases, as an ordinary case with the answer it now has, or removes the file. A bug file of the tip that is ill-formed is
the tip's fault, as is a library that cannot be built with both sanitizers: a bug question is never played without them.
Two bug files of the tip that show the same place are no fault.

A difference of the tip is played twice by the library alone, never by the references: it is fixed once both runs give
the file's answer, and open otherwise, however else they end. One whose run the clock, the memory bound or a kill ends,
and that is not fixed, is unread, and open all the same.

**Neither shown nor fixed.** On the input of a tip's report the library may now show something this level takes no bug
for: a crash with no report, a stack overflow, a run past its steps, a report outside the library. That file is in
`bugs_not_taken`, never in `bugs_fixed`: its place is free and it does not count towards `most`, but the library is not
sound on that input, and the architect has it to look at.

**A bug file never stops the project**, whatever its input makes the library do. One of the tip's whose run the clock,
the memory bound or a kill the runner did not send ends, and that shows nothing at the other, is **unread**: no place is
known from it, and it is no fault. It may still show its bug, so it counts towards `most`, and in `bugs_unread`, never in
`bugs_fixed`. A run that could not be set up stays a failure to judge, the machine's. A run's user has at most 32
processes at once: none takes those the runner needs to end it. The kernel counts them over the whole machine, so that
user is one drawn for each play (30000 to 59999): two judgements side by side that drew the same one are unlikely, not
impossible, and a run then may not be set up, a failure to judge.

**The bound on bug files.** One play holds all the tip's bug files, one after the other, and ends within `play_seconds`.
A bug file takes two runs, and the judge counts each to its clock, however long it takes, and one second more for what it
does around it. So a bug candidate is refused, before anything runs, unless

`(bug files at the tip + 1) × 2 × (run_seconds + 1) ≤ play_seconds`

With `run_seconds` 10 and `play_seconds` 600, that is 27 bug files in the folder, the fixed ones included: the refusal
says that the project must take its fixed bugs out of the folder, or raise `play_seconds`. A manifest under which a
candidate's own runs do not fit is a failure to judge: `4 × (run_seconds + 1)`, or 8 with references. A tip that holds
more bug files than fit is at fault, and the tip against itself says so before anything runs.

**The references on the tip's cases.** For the tip against itself only, and for figures alone: they refuse nothing and
stop nothing. The references play the tip's cases in the order of their names, in the play of the tip's bug files, as
many as fit in what those leave of it, each run counted as above:

`(bug files at the tip × 2 + cases asked × 4) × (run_seconds + 1) ≤ play_seconds`

`references_cases` is how many were asked; it may be 0. `references_apart` (the cases on which the two references give two
answers) and `cases_contradicted` (those on which they give one same answer, which is not the case's) speak of those
`references_cases` first cases alone, not of the others. A case on which a reference says 64, gives no answer or is ended
by the clock, the memory bound or a kill is in neither.

**One judgement.** Three containers at most, within the same budget. A candidate's: the build (the library with both
sanitizers and, with references, those and the library as the cases play it), the tip's bug files, the candidate's input.
The tip against itself: the build, the tip's cases, the tip's bug files and the references on its cases. The figures, in
whole numbers: `bugs_tip` (the bug files the tip holds), `bugs_fixed` (those the library now answers), `bugs_unread`,
`bugs_not_taken` and, on acceptance, `bug` (1) and `bug_report` (1 for a report, 0 for a difference); for the tip against
itself, with references, the three above.

**Who writes what.** The runs are the library's user's, or each reference's own, through the runner, as in "Who writes
what". Of an answer the shell leaves the host one line: the runner's word and the SHA-256 of its bytes. The sanitizers
write their report in a folder that user can write, emptied before every run. Once no process of that user is left, the
shell takes from it one plain file and only where the folder holds nothing else, within 256 KB, read out by that user: a
second entry, a link, a pipe, a folder, a larger file is no report. The shell reads nothing of a report; the host reads
it through the safe reader, by strict patterns, and nothing of it reaches the judge's report but the figures and, in a
refusal's reason, a kind and a place.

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
one play of the library and of the mutants the tip's cases leave alive, one run each (three for a kill). A mutant's build
is one compile of its file and one link: about 30 ms each at 3,064 lines, 4 side by side, so it grows with the number of
mutants times the size of the file, about as the square of a file's size.


One compile per mutant fits a judgement of this kind as far as these sizes go: the build of the mutants grows with the
number of mutants times the time to compile the mutated file, and the play with the mutants the tip's cases leave alive
times the cases. A library past a few thousand lines in one file, or with many cases and many survivors, needs one of
two levers, for a later lot: a build once with a mutant selector (each mutant behind a switch read when the run starts),
or the mutants of a line played only on the cases that run that line (gcov says it per case).

## The project's judge check, and the hive

**A task** of such a project names one file, `<cases>/<name>.case` (or, at the bugs level, `<bugs>/<name>.case`: "A task
that asks for a bug", below), which it creates (`creates`), and its goal is « correct » (the kind gives no figure a goal
could ask; the figures it gives are kept where `judge.metrics` lists them:
`cases`, `mutants`, `killed_tip`, `killed_new`, `new_lines`, `new_branches`, `left_out_new`, and the others of the
report, the bugs level's among them). The tip never holds a new task's case, so a run of the judge cannot show that the
tip fails the task: the kind answers no question about the tip as a candidate, and a new task rests on the architect's word (`hive cut-check
--failing`, `docs/cutter.md`, "The proof at the tip"). `hive doctor` reads the manifest (its library, driver and include
folders in the tip, the folder of the cases not protected, its worst case within the time a judgement is given) and
each task still to do (one case file the tip does not hold yet, its goal « correct »); `hive measure` judges the tip against
itself and proposes `build_seconds` and `play_seconds` from what the build and the play of the tip's cases took, held
with the rest to the time a judgement is given (180 to 3,600 s, less the hive's 120). At the bugs level, `hive doctor`
also reads the references (their files and folders in the tip) and the folder of the bugs (not protected), and says where
the tip's bug files leave an open task that asks for a bug no room; `hive measure` also times the play of the tip's bug
files, and says where no `play_seconds` it could propose leaves room for one more.

**A command in a task's words.** Where a task's context shows how to try an input in the sandbox (the example's
`bee/check.sh`, in `examples/tests-project/`), it shows `try`, which writes nothing, never `case`, which writes the very
file the task asks for. An input that holds a quote, a backslash, a dollar sign, a backquote or a byte beyond ASCII
is typed inside `sh -c '…'`, between double quotes, in one of two ways:

```
sh -c 'printf "%s\n" "a = 1" "b = \"x\ty\"" > /tmp/in && sh bee/check.sh try /tmp/in'
sh -c 'printf "a = \"\303\251\"\n" > /tmp/in && sh bee/check.sh try /tmp/in'
```

- Line by line, for text without a single quote (the first): each word is a line; `\"` is a quote, `\$` a
  dollar sign, `` \` `` a backquote, and `\t` or `\u0041` stay as they are; a backslash that a quote, a
  dollar sign, a backquote or another backslash follows, or that ends its line, is typed twice. A dollar sign or a
  backquote typed without its backslash is taken by the shell: the name after a dollar sign is replaced by its value,
  and what stands between two backquotes is run as a command.
- As one format, for any byte, a single quote included (the second): `\n` is a line feed and `\303` a byte in
  octal; a backslash of the input is typed `\\\\`, a percent sign `%%`, a double quote `\"`, a
  single quote `\047`, a dollar sign `\044`, a backquote `\140`.

**A task that asks for a bug** has its file under the folder of the bugs. The judge does not look for bugs, and nobody can
promise that there is one: such a task may never be done.

- Its context says where to look (one function, one kind of input, one rule of the specification), what is already known
  there, and how to try an input in the sandbox: `bee/check.sh` must run the library and the driver built as the judge
  builds them for this question, and the references where there are any, or the bee works blind. The build: `gcc
  -std=<std> -O0 -g -fsanitize=address,undefined -fno-sanitize-recover=all` (`-O2` may take a bug away). The run:
  `ASAN_OPTIONS=detect_leaks=0:allocator_may_return_null=1` and `UBSAN_OPTIONS=print_stacktrace=1` (a leak, or an
  allocation too large, is no report here). A report the bee sees is not always one the judge takes: "What is refused as
  a report", above, says which are not.
- Where to look is advice: the judge takes a bug anywhere in the library, whatever the task's words say.
- Keep few of them open at once, each on a part of its own: two bees that find the same bug are one acceptance and one
  refusal, and the refused one's work is lost.
- Ask for one only where something says a bug may be: a part no test and no random input reaches, an old report, code
  newly written. On a small library already tried at random, such a task may well cost a volunteer their try.
- Close one that several members gave back or missed: what they looked at says more in the next one's context than another
  try on the same words.
- Once a bug is accepted, fix it before asking for more: it holds its place, counts towards `most`, and is public. The
  fix is the architect's, as every change to the library is (its files are protected): a commit on the hive's branch, that
  moves the bug file's input to the folder of the cases, with the answer the library now gives, in the same change.

Such a task's line, in `hive/tasks.jsonl`:

```json
{"id": "calc-0004", "title": "A bug in the reading of numbers", "files": ["bugs/numbers.case"], "creates": ["bugs/numbers.case"], "size": "M", "tier": 2, "context": "Write one bug file, bugs/numbers.case, in one of the two forms docs/tests-judge.md gives (\"The bugs level\"): an input on which the sanitizers report a bug in the function number (lib/calc.c), or whose answer both references give and the library does not. The judge refuses a bug the tip's bug files already show. Try your inputs inside the project's sandbox (sh bee/check.sh says what each build answers). There may be none: give the task back as out of reach; what you tried is for your user alone."}
```

**The hive's call** (`tests_judge` in `tools/hive/hive.py`) runs `tools/judge/tests/tests.py`, which the hive loads by its
path (`JUDGE_MODULES`: `tests/tests`), and keeps whole numbers of its report alone. The kind's own folder,
`tools/judge/tests/`, is in this kind's judge version alone: a change there changes no other kind's.

**The project's judge check.** `examples/tests-project/.github/workflows/judge-check.yml` is the one to copy: the judge
at the commit the project's run names, the tip asked of itself as the run asks it, and a known failure refused: one
new case file under `bee/judge/known-failure/`, at its path in the folder of the cases, whose expected answer is not the
library's, and in `bee/judge/known-failure.reason` the words of the refusal (« its expected answer is not the
library's »). The toy holds one (`tools/judge/tests/tests_toy/bee/judge/`). One of its steps runs what a worker runs
before it pushes (`check` in `hive/project.json`) on the tip in the workers' sandbox, then holds the case `bee/check.sh`
writes from the input of the tip's first case to that case (`docs/common-judge.md`, "The project's judge check", says why).
A pull request that changes only the tasks, the plan, the charter or the controller's orders skips the steps that judge
(the same section there).

## Tests

```
python3 tools/judge/tests/test_tests.py                          # the reading, the mutants, whole judgements on the toy (gcc and gcov)
BEE_JUDGE_INTEGRATION=1 python3 tools/judge/tests/test_tests.py   # + whole judgements in the judge's containers
```

The first runs anywhere gcc and gcov are, the bugs level's judgements included (libasan's and libubsan's static
libraries, which come with gcc, are needed); the bugs are planted in copies of the toy, never in the toy (the kind's
commands run there without Docker: `launch_here`, the tests' own stand-in for the container); the second needs Docker
and root or `sudo -n` for the bounded folders, as the other kinds' meta-tests do. The hive's CI runs both, in the job
« The judge's fifth kind (tests) ».
