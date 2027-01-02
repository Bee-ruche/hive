# The judge's second kind: `reference` (a candidate answers as a reference does)

Status: built in the registry, `Bee-ruche/registre`, which runs the hive for the two test projects
(`tools/judge/reference.py`, which this repository holds as of the registry's commit 2baa4d2), tried on a toy project in its tests
(`tools/judge/reference_toy/`, `tools/judge/test_reference.py`). Its first project is in service since
17 November 2026, by invitation to the founder's own account alone: `cjson` (below).

A project names its judge's kind in its file (`judge.kind`, [protocol.md](protocol.md)). The first kind,
`common` ([common-judge.md](common-judge.md)), compares a candidate with the project's own tip and measures it.
This one serves projects of another nature: a **port**, or a rewrite against something that already runs. A
candidate is right when the unit it writes answers **exactly as the reference does**, on cases drawn when it is
judged: the same bytes, or the same refusal. Nothing is measured.

Nothing of a language, a format or a project is in the kind: it knows containers, files of bytes and an exact
comparison. What knows the project is the project's, at its tip.

## Who holds what

| Part | Where | Runs |
| --- | --- | --- |
| The kind: the steps below, the isolation (`container.py`), the safe reading (`reading.py`), the draws, the comparison, the verdict | the registry | on the judge's machine |
| The image | the registry: the manifest names an image the registry holds and never brings one: `common` (the common judge's), `rust` (the same with the system's `rustc` and `lld`), `wasm` (the same with the system's `clang-18`, `lld-18` and `wabt`: a unit built into a WebAssembly module, and the module into a native driver by `wasm2c`; deliberately without compiler-rt for wasm32, `libclang-rt-18-dev-wasm32`, so a module links with no runtime library) | — |
| The manifest `bee/reference/project.json`: data | the project's tip, a path no candidate can change | never: it is read, every field checked against a floor and a cap |
| `bee/reference/build-reference`, `bee/reference/build-unit`, the reference, the two drivers, the generator of cases, a blank unit | the project's tip, paths no candidate can change | in containers only |
| A unit's files | the candidate, for the unit of its task | read as bytes on the host; built and run in containers only |

Nothing of the tip and nothing of the candidate runs on the judge's machine itself.

## Words

- A **unit** is what one task writes: a name, its files, and a total function « bytes in → bytes out, or a
  refusal ». Units do not build on one another: a unit's binary holds the project's skeleton and that unit's files.
- A **case** is one input of one unit. An **answer** is a status (0 answered, 1 refused) and, when answered, bytes.
- A **driver** reads a file of cases of one unit and writes a file of answers, one per case, in order. The
  project holds two: the reference's (it calls the original) and the unit's (it calls the unit under judgement).
- The framing is the kind's, little-endian: cases `<u32 length><bytes>`…; answers `<u32 index><u8 status>
  <u32 length><bytes>`…; the index is the case's position; a refusal carries no bytes.
- A **nonce** is random bytes the kind gives each build of a unit. The project's build makes the binary's
  layout follow it.
- A **blank unit** is the project's own stand-in for a unit: files that build in the unit's place and do nothing
  (they abort if called). The judge builds its control with them.

## The two rules

1. **A candidate answers only for binaries of its own unit**, built from the skeleton at the tip and its own
   files. No other unit is built or run for it, and the rest of its tree must be the tip's, byte for byte.
   Nothing a candidate wrote is built or run in another candidate's judgement, nor in the question about the tip
   itself: a unit that was accepted is, from then on, only ever built again as a candidate's.
2. **A unit is right when it is right in every build and every run drawn for it**: several binaries built with
   different nonces, each run several times on the cases in orders the judge draws, every file of answers exactly
   the expected one and every exit status 0.

## One judgement

For a task whose unit is U, the tip's tree and the candidate's tree written out by the base:

0. **Budget.** The manifest's bounds, every container of a candidate's judgement at its time, must fit the time
   the project's file gives a judgement (`judge.timeout_seconds`). The question about the tip is asked the same.
   The hive runs the judge as it runs every kind's (`judge_process`): in a session of its own, its containers under a
   label of its own (`BEE_JUDGE_LABEL`); a minute before that time it sends SIGTERM, on which the judge unwinds (each
   bounded folder's memory file system unmounted, the container that runs removed, code 2), then it kills what is left
   and removes any container under the label. The relay kind is run the same way.
1. **Read and check.** The manifest; the task's files, which must be exactly U's files; the tip, which must hold
   the folder of each of U's files, nothing but a file (or nothing) at their paths, and no repository of its own
   (a project of this kind names no `judge.history`); then the candidate's tree, which must equal the tip's
   everywhere else, and U's files, which must be plain files within the manifest's bound. What is asked of the
   tip is asked whatever is judged: a tip that is not ready is the project's failure, never a candidate's refusal.
2. **The reference** is built in its own container: its driver and the generator.
3. **The control.** The skeleton with the project's blank unit in U's place is built twice, with two nonces: the
   two binaries must differ; one is run on no case and must write nothing and exit 0. This tells a broken
   toolchain, skeleton or driver from a candidate that does not build. The unit the tip holds is not part of it.
4. **The candidate's binaries** of U are built, one per nonce, from the tip's skeleton and the candidate's files.
5. **The draw.** Only now a seed is drawn. The generator writes U's cases (exactly the manifest's count, each
   within its bound); the reference answers them. The host checks both files against the framing. At least a
   quarter of the cases must be distinct (« the generator wrote the same cases over and over » otherwise): a unit with
   few inputs, n of them, takes a generator that writes them in turn (the i-th case the (i mod n)-th input) and a count
   of cases at most 4 n, or each input once; a draw at random among few inputs would be refused at times.
6. **The tip against itself** stops here, answered 0: nothing is asked of U, and nothing of U is built or run,
   whether the tip holds it written, unwritten, or not yet (its folder is there).
7. **The runs.** Each binary is run several times, each time on the cases in another order.
8. **The comparison**, on the host: each file of answers is read through the safe reader, no further than the
   expected length plus one byte, and must be exactly what the host built from the reference's answers. A file that
   reaches that byte is refused there, its reason `output too large: /answers/answers`; a file of the right length or
   shorter that differs is refused as `its answers are not the reference's`. A known failure's reason file (below,
   "The project's judge check") names the one its candidate gets: one that answers too much gets the first.

The verdict:

- **0, correct**: every build, every run, every byte.
- **1, refused**: what the candidate brings or does: a tree that differs elsewhere (or that holds more entries than the
  judge reads, 400,000; the tip's own such tree is a failure to judge), a unit that does not build
  within its bounds, a run that fails, passes its bounds or does not give exactly the expected file.
- **2, failure to judge**: what the candidate has no part in: the manifest, the task, the reference's side, the
  control, the machine. The base then asks about the tip itself ([protocol.md](protocol.md)); that question is
  asked with the seed of the judgement that failed, so that the same cases are drawn.

**On the tip's side.** Steps 2 and 3 build and run the project's own programs alone: the reference, and the
skeleton with the blank unit. By then the candidate's files have only been read, and nothing of the candidate's has
been built or run in the judgement. So when one of those builds or runs fails (an exit status that is not 0, a time
bound reached, nothing left where a file is expected, the same binary for two nonces, a driver that writes when given
no case), the judge says the failure is on the tip's side: « on the tip's side (not the candidate's) » in the reason,
and `"fault": "tip"` in the report, as the relay kind says it ([relay-judge.md](relay-judge.md), "When the tip is at
fault"). The base then asks no question about the tip itself: it stops judging for the run and charges no candidate.
That is taken as the tip's; it does not prove the tip's code wrong (a time bound reached on a slow machine is the
machine's). Docker's own failure stays the machine's, and a tree the judge cannot read is said as before. From step 4
on, the candidate's build has run, and no failure is said to be on the tip's side: there the question about the tip
itself, with the same seed, tells the machine and the tip from the candidate. Unlike the relay kind, no step is run
once more first. A retry would count those steps twice in the worst case the manifest must fit in
`judge.timeout_seconds`, and the control alone is two builds at three times a unit's build time. A project whose
bounds fit today could then fit no longer, and every judgement would be a 2 (cjson's worst case would go from 1,730 s
to 2,630 s, above the 2,280 s it has). So a time bound reached once in those steps, on a slow or crowded machine,
costs the run's judging: every candidate of the run waits for the next one, and none is charged.

**The tip as a candidate.** For the project's cutter, in a quiet run (no candidate, no task held), the base also asks
whether the tip already does what a planned task asks ([cutter.md](cutter.md), "The proof at the tip"). That is not the tip against itself: it is a candidate's
whole judgement (steps 0 to 8), where the candidate's tree is the tip's own, written out as a candidate's is. The unit
the tip holds is built and run as a candidate's, for its own task, which is what rule 1 lets a unit that was
accepted be. Refused (1): the tip fails the task, which is worth publishing. Correct (0): the tip passes it already.
A failure to judge (2) says nothing, and blames no machine: a planned task may name a unit the manifest does not
know yet. The kind's program is the same; the base gives it `--candidate` with the tip's tree.

Of the judge's report the base keeps numbers only: `cases_compared`, `builds`, `runs` (what was done).

## The manifest

```json
{
  "image": "common",
  "reference": ["reference", "harness", "bee/reference"],
  "skeleton": ["harness/unit_driver.c", "harness/unit.h", "bee/reference/build-unit"],
  "units": {"upper": {"files": ["port/upper.c"], "blank": ["harness/blank_unit.c"],
                      "cases": 300, "case_bytes": 64, "answer_bytes": 64, "refuses": true}},
  "variants": 2, "runs": 2,
  "build_seconds": 60, "run_seconds": 10, "reference_seconds": 60,
  "memory_mb": 256, "build_processes": 64, "output_mb": 16, "unit_bytes": 65536
}
```

`reference`: what the reference's container is given. `skeleton`: what a unit's build is given beside the
unit's own files. `blank`: for each of the unit's files, the project's file that stands in its place in the
control. `cases`: how many cases one judgement draws, 100000 at most; every build and every run gets those same cases,
in another order, so this number, with the way the generator draws, says how rare an error is still seen. An error on one
drawn input in N passes N cases 37 times in 100, three times as many 5 times in 100, ten times as many once in 20,000.
More cases cost the time their answers take, and are the cheapest way to see more: where a judgement is short, ask thousands.
Two bounds: the file of cases one draw writes, and the file of the reference's answers, are 64 MiB at most each, as they are
written (a case takes its bytes and 4, an answer its bytes and 9). A draw that passes one is a failure to judge: the
run judges nothing more, and its candidates wait for the next one, none charged. So let an ordinary draw weigh half of
that at most: the judge run by itself says what its draw weighed, in the log of your `judge-check.yml` for each unit, or by
hand (`cases_bytes` and `answers_bytes` in its report). What
`case_bytes` and `answer_bytes` allow bounds one case, not the sum. Both files are in memory, and count in `memory_mb`
with what the program that writes them uses. And a unit whose run passes `run_seconds` is refused, however right it is, so keep a run far under it. Measure a
judgement before and after (`hive.py measure`). `refuses`: whether the unit refuses some inputs
(the cases drawn must then hold a refusal and an answer). `variants`: builds per candidate; `runs`: runs per build; both at least 2. A unit's file is a plain
file, never a path of `reference` or `skeleton`, never under `bee/`, never another unit's; a blank file is never
a unit's.

A path of `reference` that is also in `skeleton` (the same path, one under the other, or one holding the other) is
given to every candidate's build too: what it holds is visible to the candidate's build. Projects share such paths on
purpose: the drivers' headers, the build scripts, the original sources a port links against. Keep the reference code
itself in `reference` only. The judge names the shared paths in its log at the end of every judgement, whatever its
outcome (`reference.shared_with_skeleton`), so that the project's architect confirms each one is intended.

**The `rust` image's own rule.** In a project of the `rust` image, no file in the units' own language (`.rs`) is both under a
skeleton path and under a reference path: the judge refuses to judge with one (a failure to judge, the project's to mend: `reference.shared_sources`), and
`hive.py doctor` says WRONG on `judge`. And each `.rs` file of a candidate's unit is refused (`reference.units_own_rust`)
when its code (read token by token as rustc's lexer reads it, a literal's suffix part of the literal, lifetimes, labels
and raw identifiers whole, a literal's prefix only at a token's start; its comments and its literals left out, and each
of Rust's white-space characters as a plain space: `reference.rust_code`) calls `include!`, `include_str!`, `include_bytes!`, `asm!`,
`global_asm!` or `naked_asm!`, or `env!` or `option_env!` (which read the build's environment), imports one of them
with `use` (`env` and `option_env` too, as a segment of the path, renamed or not, in braces or not: `use std::env`
brings in the `env!` macro with the module, so a unit that reads the environment when it runs writes the whole path,
`std::env::var(…)`, with no `use`), or calls a macro through a macro's fragment (`$name!`;
`!=` is no call); holds the keyword `extern`, in any form; declares a module read from another file (`mod name;`, in any
spelling); holds an attribute made from a macro's fragment (`#$name`, `#!$name`); or holds, inside an attribute (`#[…]`
or `#![…]`, `cfg_attr` included), `no_mangle`, `export_name`, `link_name`, `link_section`, `link`, `used`, `path` or a
macro's fragment; or defines a macro (`macro_rules!`, a `macro` item): a declarative macro can put any call together
from separate tokens (its name, its `!` and its arguments, each a fragment), which no reading of the text can see, so a
unit defines none; it may call the language's macros (`println!`, `vec!`, `assert_eq!`…) and the skeleton's. A second reading then goes through the file's whole text, its white space made plain, comments and
strings included, and refuses there too. **What a port's author must not write, even in a comment or a string:** the
word `extern`; `include!`, `include_str!`, `include_bytes!`, `asm!`, `global_asm!`, `naked_asm!`, `env!` or
`option_env!` (with their `!`); the words `include_str`, `include_bytes`, `option_env`, `global_asm` and `naked_asm`,
even without it; the word `macro_rules`; a fragment called as a macro (`$name!`); `mod name;`; a `use` naming one of those macros, `env` or `option_env` (write `std::env::var(…)` in full); and
`no_mangle`, `export_name`, `link_name` or `link_section` inside `#[…]`. So a port that quotes the original's comments
rewords them where they hold one of those (« external » for `extern`, say). The words `include` and `asm` alone, a
fragment in a `use` or an attribute, and the words `path`, `link` and `used` count in code alone, and an identifier
of one of those names (`fn include`, a module `env`) is no refusal. A file whose code cannot be read
(a literal or a comment that does not open or close as rustc reads it) is refused, and so is one that holds a C string
literal (`c"…"`, `cr"…"`, which editions do not all read the same way), as is a file whose code, outside comments and literals, holds a character outside ASCII (a
port's identifiers are ASCII; its comments and strings may hold any), and so is a file whose first line starts with `#!` (after a byte order mark or none) and is no
inner attribute `#![…]` (`#! [` with a space is refused too): rustc would skip that line as a shebang, and a unit
needs none. A port is the unit's own Rust, never assembly, bytes read at compile time, a symbol named or
placed for the linker, or foreign code it links to, whatever the project's own build refuses on top. The rule reads a
unit's file of 1 MiB at most (`reference.RUST_TEXT_MOST`: a longer one is refused), each of its scans once through the
text, and it has 60 seconds on the judge's host for a candidate's files (`reference.RUST_CHECK_SECONDS`, `candidate_clock`):
past them, the candidate is refused. The other images have no such rule: their units are in the reference's
language, and what a project shares there (drivers, headers) is the project's to mean.

**For the architect who writes the skeleton: its macros.** The rule reads a unit's files, never the skeleton, and a unit
may call the skeleton's macros. So a skeleton's macros never place a caller's tokens where a macro name or a `!` goes,
and never re-emit them as items or statements (`$($t)*`, or a `$name:ident` followed by `!`): a unit could then put a
refused call together through them. A skeleton macro that only forwards to a fixed macro, as tcpdump's `nd_print!` does
into `format_args!`, the caller's tokens staying its arguments, is fine. Nor does a skeleton re-export, under any name,
`env`, `option_env`, or the include and asm macros (`pub use std::env as e;`): a unit's `use` of that name would read
as none of them.

## What the project's programs are given

| Program | Container sees | Asked |
| --- | --- | --- |
| `sh /src/bee/reference/build-reference` | `/src` (the `reference` paths), `/out` | leave `/out/reference` and `/out/generate` |
| `/ref/generate <unit> <count>`, the seed (hexadecimal) on its input | `/ref`, `/cases` | write `/cases/cases` |
| `/ref/reference <unit>` | `/ref`, `/cases`, `/answers` | write `/answers/answers` |
| `sh /src/bee/reference/build-unit <unit>`, the nonce (hexadecimal) on its input | `/src` (skeleton and the unit's files), `/out` | leave `/out/driver` |
| `/unit/driver` | `/unit`, `/cases`, `/answers` | write `/answers/answers`, exit 0 |

Every container is without network, read-only, unprivileged, bounded in time, memory, processes and bytes
written; a run of a unit has room for its driver and no other process (the reference's own programs have the
room of a build); a folder a container writes in is a memory file
system of bounded size, gone when the step ends. The judge stops a container at its bound counted from `docker
run`, plus 10 seconds for Docker's own start-up (`OVERHEAD`, which the budget already counts for each container):
a step near its bound on a busy machine is not stopped for the time Docker took to start it. A container's command
also carries a time of its own, a little after the judge's (`GRACE`, 30 seconds past its bound, counted inside):
it ends even if the judge is no longer there to stop it.
These bounds are time elapsed on the judging machine's clock, not the processor time of the step: a unit whose build or
run is stopped at its bound is refused, even where a busy machine slowed it: this kind runs no step once more (above,
"On the tip's side"). A project gives its unit's bounds room for the machine that judges it.

**A unit's driver runs in the judge's whole image.** Its build and its runs are containers of the image the manifest
names (`common`, `rust` or `wasm`), which holds a compiler, `python3` and the system's libraries and tools: a candidate's
unit could call tools present in the image. The kind does not bound what the unit uses; it checks the answers, which must
be exactly the reference's whatever the unit used to write them.

**`/tmp` is small and not executable.** In every container, `/tmp` is a memory file system of 64 MB, mounted
`noexec`, and `HOME` points there. A build that runs a program it wrote in `/tmp`, or keeps a large cache there (a
compiler's, a package manager's), fails; in the reference's build or the control, that failure is on the tip's side.
Build in `/out`, which allows running what is written there, and holds `output_mb` megabytes and 16,384 files at most.

**No packages of the project's own.** The manifest names one of the three images, and nothing more: a reference
project cannot add packages to its judge's image today (the common kind's plug-in can, with `PACKAGES`). That is a
known limit. Where the reference needs a library none of the images holds, one way, which tcpdumpRustBee took in
December 2026 (https://github.com/Bee-ruche/tcpdumpRustBee): the library's answers written once into a corpus, in an
image of the project's own, outside the judge; the corpus kept at the tip under a path no candidate can change, the
reference's side working from it in the judge's image; and the project's own check on each pull request writing the
corpus again in that image and comparing it with the tip's. That image's recipe and the check are kept under
`protected` too, and a pull request that changes them is read as code by the maintainer who merges it.

## For the base

A task of such a project names its unit (`options.unit`) and lists exactly that unit's files. A file of the unit
that the tip does not hold yet is named in the task's `creates` too ([cutter.md](cutter.md), "The backlog and the
charter"). The project's file says `"kind": "reference"` under `judge`, and lists in `judge.metrics` the figures it
keeps (`cases_compared`).

## The project's judge check

A reference project checks its judge on each pull request as a common one does (`docs/common-judge.md`, "The
project's judge check": the same rules, every step under `set -euo pipefail`, nothing that lets a failure pass, a
refusal expected by its code and its reason). Its reference to copy is
`examples/reference-project/.github/workflows/judge-check.yml` (`TestTheReferenceJudgeCheckExample` holds it): the
judge at the commit the caller runs, each unit of the manifest asked of the tip with `--tip-itself` as the run asks it
(the reference built, the control, the draw: does the machine work?), and a known failure refused. Add to it the workers'
own check, `sh bee/check.sh <unit>`, in the workers' sandbox, for each unit the tip already answers as the reference does
(the same section there; a unit still to be written passes none).
That check draws its own cases, so it may show everything of a failure: let it print the first case whose answer differs,
the answer given and the one expected (as tcpdumpRustBee's does). An offset in a file of answers tells a worker nothing,
and each round spent on finding the case is one less on the work. The judge is given
what the run gives it: `judge.timeout_seconds` less the 120 seconds the hive keeps for its own copies and checks. (The judge's own command is
`python3 tools/judge/reference.py --tip <tree> --candidate <tree> --unit <unit> --task-file <its file, repeated> --budget <seconds>
--workdir <folder> --json <report>`, in this repository at the pin; it mounts small memory file systems, so it needs
root, or `sudo -n`.)

The known failure is the files of one unit, exactly those the manifest lists for it, under `bee/judge/known-failure/`
(laid over the tip), and in `bee/judge/known-failure.reason` words of the reason the judge refuses them for: the check
finds the unit by those files, and stops when they are not exactly one unit's. A wrong answer is refused as `its
answers are not the reference's`, an answer longer than the reference's as `output too large` ("One judgement", step
8), a unit that does not build with the build's own reason: write the one the files get. Only a known failure refused
for its answers shows that the judge catches a wrong answer of the reference's size: refused for any other reason, the
check says so in a notice, and the doctor in a NOTE on its line `judge-check`. Its forty zeros stay until
the pin, which writes the same commit there and in the caller's lines at once (`.claude/skills/bee-architect/`, section
7, step 2). A pull request that changes only the tasks, the plan, the charter or the controller's orders skips the steps
that judge (`docs/common-judge.md`, "The project's judge check": a change no judge reads waits for no judge).

## The first project of this kind: `cjson`

A port of [cJSON](https://github.com/DaveGamble/cJSON) (a JSON library in C, MIT) to Rust, leaf by leaf
(its settings and tasks: `examples/reference-project/`, which its own repository is to hold as `hive/project.json` and
`hive/tasks.jsonl`): the hive's second test project, of another nature than
the first, so that the base is shaped by neither. Its repository holds cJSON's own files unchanged, with their
licence, as the reference; a leaf is one Rust file over `core` alone (the project's build refuses `std`,
allocation, `unsafe` and what its own rule lists), and a task writes one leaf. Five leaves to start with: four hexadecimal digits, a `\uXXXX` escape to UTF-8, the
minifier, the string printer, the comparison of names without regard to case. The project is independent of
cJSON's own: nothing is ever proposed to it from the hive.

The project is declared **by invitation**, for the founder's own account alone (`members.only`). Its repository
exists since 17 November 2026, and its file no longer says `"paused": true`. Its workflow file names a
commit that holds that change since 17 November 2026, on the founder's decision
(the registry's [hive-workflow.md](https://github.com/Bee-ruche/registre/blob/2baa4d2/docs/hive-workflow.md)): the hive's hourly run
works for it, from `Bee-ruche/registre` until the project calls the hive's run itself ([hosting.md](hosting.md)). A deal needs what any project's does: a
fork of the project under the invited account, and that fork's ask.

On 17 November 2026 the five leaves were dealt to the founder's worker, one after another, and every candidate was
judged correct on a hosted runner (for each: three builds, executed six times in all, and 18,000 to 36,000 cases
compared) and integrated on the project's `hive` branch. In service, this kind has not refused a candidate yet,
and none of its judgements has failed.
