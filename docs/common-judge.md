# Common judge: one isolated judge for every project (specification)

Status: version 5, tag `judge-v5` (the judges entirely in English, one plugin contract), for the founder to tag. Version 4,
tag `judge-v4` (ruche-0148), read a plugin in English or in French; versions 1 to 3 (from 28 October 2026) carry the
registry's earlier tag names, `juge-v1` to `juge-v3`.

*In this text, « the registry » is `Bee-ruche/registre`, where the common judge was written. This repository holds its
`tools/judge/`, extracted at commit 2baa4d2 and put entirely in English in version 5. The hive calls the judge through its
judging step alone ([protocol.md](protocol.md)). A label `ruche-NNNN` names the registry's task under which a change was
made.*

## The problem

minizBee's isolated judge (the fork's first judge) mixed two things:
- **what protects** and depends on no project: the image and the isolation in a container, the
  `chrono` launcher (times read by the kernel, Valgrind's summary), the safe reading of outputs, the analysis of
  compiled objects, the seed drawn after the build, the A/B statistics, the report;
- **what judges miniz**: the harness that calls the library, the inputs (corpus, randomly drawn
  data, zlib streams), the verification rule (outputs identical to the base, round trip through
  the host's zlib), the scenarios and their metrics.

Copying the whole into each project would make as many copies to fix as there are projects. The adversarial
review of 27 October showed it: a flaw in the judge is fixed once, or it stays open elsewhere.

## The split

| In this repository (`tools/judge/`) | In each project (`bee/judge/`, at its tip) |
| --- | --- |
| `Dockerfile.base` (pinned image, common packages) and the isolation (`isolate.sh`) | The project's own packages (one `RUN` line added to the common image) |
| `chrono.c`: launcher, measurements through `wait4`, token, reading of Valgrind's summary | `execution.c`: the harness, which reads `/inputs/list` and writes in `/outputs` |
| `reading.py`: safe reading of outputs (no link, no special file, bounded size); `inputs.py`: the inputs and their helpers | `project.py`: the plugin described below; `build.sh`: its build script |
| `analysis.py`: suspicious constructs (list of allowed functions supplied by the plugin); `suspects.py`: that reading on a build of one's own, for a project's check | The corpus and its generator (`bee/corpus/`, for one) |
| `judge.py`: the orchestration (build A and B, analyze, draw the seed, verify, measure, instructions, report in `ab.py`'s format + a `judge` section); `report.py`: the report's figures and their check | The project's own tests of its plugin |
| The common judge's tests and meta-tests on a toy project (`tools/judge/toy/`, `test_judge.py`; workflow `tests.yml`) | |

## A project's plugin (`bee/judge/project.py`)

A `Project` class with no state of its own (it receives the options `--option KEY=VALUE` when it is created), read by
the common judge **from the PR's base** (never from the PR), at `bee/judge/project.py` and nowhere else: every component
of that path is a real folder or file, never a link. A full, commented model, the meta-tests' toy project:
`tools/judge/toy/bee/judge/project.py`. The PR's tree must hold, at every file the judge takes from the base and runs, the
base's own: the plugin, its `BUILD` script and its `TOOLING` folders (`judges_files_untouched`; its headers are
its own to change, the harness being compiled with the base's); a PR that changes or removes one is refused (only a tree of
its sources alone, `judge.sources_alone`, as the meta-tests give, may hold none of them; `outside_untouched` refuses such
a tree wherever the base holds any other file, so a base that held nothing but the judge's files and its sources would
let a candidate of its sources alone leave the judge's files out of the tree it integrates: every real project holds
more, its `hive/` files at least), whatever the project protects, since the project integrates the PR's whole tree and the next
judgement would run them unjudged, the plugin in the judge's own process. The whole of `bee/` is compared, and there the
PR's tree may hold no compiled Python (a `__pycache__` folder, a `.pyc` file: Python can load one in place of its source);
the plugin itself runs compiled from the bytes of `project.py` the judge fingerprints, never from a compiled file beside it.

**Nothing outside `SOURCES`.** The judge builds and measures the files `SOURCES` names, and nothing else of the
PR's tree; the project integrates that whole tree. So the PR's tree must be the base's everywhere but at the files its
plugin's `SOURCES` patterns name (in either tree, as the judge copies them: `glob`, where `*` stays within one folder)
and at the judge's own files above (the base's own, or none in a tree of its sources alone): a file added, changed or removed anywhere else (a
build file, a configuration, a script, a test) is the PR's refusal (`judge.outside_untouched`), as the reference, relay
and proof kinds refuse it. Entries are compared by kind, executable bit, a link's target and a file's bytes, no link
followed; folders are not compared; the base's own repository (`.git` at its root, which `judge.history` makes) and its
Python caches are left out of its side. A task of a common project therefore names files `SOURCES` covers: `hive.py
doctor` says WRONG (`judge-sources`) for a task still to do or a backlog line whose file no pattern of `SOURCES` matches, or
whose folder holds at the tip no file a pattern matches and lies above no pattern (a NOTE for a folder that also holds
files `SOURCES` does not cover), when it can read `SOURCES` as a literal of `class Project` (a `SOURCES` set when the plugin is created, from a
task's option, is a NOTE there: the judge alone knows it).

| Element | Role |
| --- | --- |
| `NAME`, `PACKAGES` | the project's name; packages added to the common image (one `RUN` line, names checked) |
| `SOURCES`, `REQUIRED_SOURCES` | glob patterns of the project's files copied into the container and compiled (`miniz.c`, `src/*.c`…); any symbolic link is refused; the text analysis reads these same files, whole |
| `TOOLING`, `BASE_HEADERS`, `BUILD` | folders of the base mounted on `/tooling`; headers of the base copied into `/tooling/base/` (the harness is compiled with them); build script, run as `sh /tooling/<BUILD> /sources /tooling /output`, which must produce `/output/execution` and leave **each object of the project in `/output/obj/`**, one `obj/<name>.o` per translation unit of `SOURCES` (`.c`, `.S`, `.cc`…), two units with the same name being refused (otherwise the judge stops) |
| `PREFIXES`, `ALLOWED` | the project's namespace (at least one prefix, each a word ending in `_`: `mz_`, `yaml_`) and external functions allowed on top of the common list (64 at most). The functions that serve to fool the measurement (clock, processes, environment, signals, system calls: `analysis.NEVER_ALLOWED`) are never allowed and are flagged by their exact name (a version suffix `@…` aside; the C library's other public names of them are listed too), before any exemption |
| `SIDES` | input sides (`f`, `z`…, one lower-case letter each): never two sides mounted together; in verification, one container per side; in the measurements, one per scenario (below) |
| `SCENARIOS`, `INSTRUCTIONS`, `METRICS`, `METHOD` | scenarios measured on the timer and their side; those whose instructions are counted; metrics (name, direction `higher` or `lower`, unit); method texts added to the report. A figure that sums several cases is given by case too, one metric `<figure>_<case>` for each subject a task may have (docs/practices.md, P27) |
| `EXACT` (optional) | names of `METRICS` that are exact: the same number at every run, judged without a statistical test ("Exact figures", below) |
| `VERIFICATION` (optional) | keys the plugin adds to `judge.verification` in the report |
| `corpus(tooling)` | the base's corpus, `[(name, bytes)]` (helper: `inputs.load_corpus`) |
| `verification(rng, corpus)` | verification inputs (`inputs.Input`): corpus, randomly drawn data, derived data (streams produced by the host), invalid inputs |
| `verify(a, b, inputs)` | correctness rule on the outputs of the `verify` mode; raises `Refusal` at the first discrepancy, `JudgeError` if the base itself is wrong; returns the number of outputs compared |
| `fixed(outputs, corpus)` | metrics that do not depend on time (compression ratio…), read on the verification outputs |
| `repetition(rng, corpus)`, `instructions(rng, corpus, prefix)` | inputs of the measurements, perturbed at each call (the common judge renames everything; it runs verification inputs again in the measured modes apart, never mixed into these) |
| `scenario(s, a, b, inputs, measurement)` | checks **each** output of a measured scenario by `verify`'s rule and derives the metrics from them (from chrono's measurement); returns `(values, outputs compared)` |

**What a plugin imports.** The judge puts its own folder first on the import path; a plugin imports two of its modules
by name and uses these names alone:
- `inputs`: `Input`, a named tuple `(side, name, data, size, expected)` (`expected` optional, `None` by default: what the
  host expects of the input, known to the plugin alone; the judge renames every input, `e0000`…, so a plug-in that
  needs to know which case an input is, a script's name or its reference, carries it in `expected`); `perturb(rng, files, prefix=None, spliced=False)`, a copy of
  `[(name, bytes)]`, the same names and lengths: by default a few bytes changed at random (one per 64 KiB, at least one),
  as it always did, which keeps structured inputs (a compressed stream, a document, a capture) as valid as before; with
  `spliced=True`, which a plugin asks for when any bytes of its inputs stay valid, each file of 4 KiB or more made of
  windows of 4 to 64 KiB drawn at random offsets of itself or of another file of the corpus, then one byte in 256 changed
  (`inputs.WINDOW_LEAST`, `WINDOW_MOST`, `FLIP_EVERY`), a shorter one changed as by default;
  `load_corpus(tooling, generator, folder, name_prefix="k", seed=None)`, which runs the base's
  generator (python, on the host) and reads the files it leaves, under neutral names (`k000`…). The generator finds the
  judgement's seed, drawn after the builds, in `BEE_CORPUS_SEED` (hexadecimal): one that draws its files from it gives a
  corpus no candidate knew beforehand; one that ignores it, the same corpus at every judgement. **The limit:** neither mode makes
  the inputs secret: they are made from a corpus the project publishes. A project whose proof rests on its inputs draws
  its corpus from the seed or keeps it private. Of the pilot plugins, minizBee and sphereBee call `perturb` in its
  default mode (their figures stay comparable with the earlier ones); lieroBee does not call it. The generator and the folder
  are plain relative paths under `bee/`, with no link at any level; the generator runs from the base's folder with no standard
  input, no `PYTHON*` variable (for the programs it starts too) and no bytecode written, its error stream 64 MiB at most,
  in a process group of its own ended after 900 s (`inputs.GENERATOR_SECONDS`); the folder is read without following any
  link, 4,096 files and 512 MiB at most. Anything else is the base's error (code 2).
- `reading`: `JudgeError` (code 2: the environment, the base or the plugin is wrong), `Refusal` (code 1: B is refused),
  `clean(text)` (bytes from the container made safe to put in a message), and the `Outputs` view it is given:
  `require(side, path)` (the bytes, or a refusal if missing; for A's outputs, a `JudgeError`), `read(side, path)` (the bytes
  or `None`), `status(side, path)` (a harness's status file « CODE INTEGER »: two integers).

A scenario's `measurement` is chrono's line for it: `user_s` and `system_s` (processor time, read by `wait4`), `wall_s`,
`maxrss_kb` (maximum memory), `instructions` (under Valgrind, else `None`), `code` and `signal`.

**The instruction count's own channel.** Valgrind does not write its summary on the harness's error output, which the
judged code shares and controls: `chrono` gives Valgrind a channel of its own, the writing end of a pipe of mode 0 on the
highest descriptor the child may hold, inside the range Valgrind keeps for itself (the judged code cannot write on it,
close it or replace it there), and inserts `--log-fd=<that descriptor>` and `--trace-children=yes` after Valgrind's name.
Executions run under a fixed limit on open files (`--ulimit nofile=4096:4096`, `container.EXECUTION_FILES`; chrono also
keeps it within `/proc/sys/fs/nr_open`), so that descriptor is always one the kernel lets a process hold. The count is that
channel's last line, written by Valgrind once the program has ended, accepted only in Valgrind's exact form
(`==<pid>== I refs: <n>`) for the child's own process id, and only from a log on which Valgrind announced one program
alone (`==<pid>== Command:`, counted over the whole log): a program the judged code executes in its own place runs under
Valgrind too, which announces it, and leaves no count. The judged code can still reach the pipe, by a copy of the
descriptor (`dup`, `fcntl`) or by opening it again through `/proc/self/fd` once it has given the pipe back its permissions
(`chmod`); what it writes there comes before Valgrind's last line, and those calls are refused by name (below). What
protects the count is that order and the single announcement, not the pipe's mode. chrono's own setup of a command that
fails (`setup` in its measurement, an errno) and chrono's own failure (its exit code 2) before any command of its
container has run are failures to judge, never a refusal. After one has run, the same (a later `setup`, exit code 3)
is the measured side's: B is refused; on A, a failure to judge.

**The counted inputs' length is drawn.** The prefix the plugin's `instructions(rng, corpus, prefix)` is given is drawn
for each judgement from the judge's seed, between half of `--instructions-prefix` (131,072 bytes by default) and all of
it (`judge.drawn_prefix`; `judge.json` says it, `judge.verification.instructions_prefix`); `--instructions-prefix 0`
counts nothing, as `--no-instructions` (`judge.counts_instructions`; `inputs.perturb` cuts a prefix of 0 to nothing). Which verification inputs run again under the counter, and so which counted scenarios get none,
is read on `--instructions-prefix` itself (`judge.light_inputs`): the same at every judgement of the same candidate.
An instruction count is never a proof on its own (`sure_` is the stopwatch's alone): a goal that counts instructions
should also ask a stopwatch gain beside it, in the same goal's `and` (`gain_<timed metric>` with a `min` above 0, beside
its `sure_<timed metric>`); `hive.py doctor` says it in a NOTE (`goals-instructions`) for a goal still to do that does
not. A timed metric is one of the plugin's `METRICS` whose unit is a time or a rate per time (`s`, `ms`, `MB/s`…), as the
doctor reads them in the plugin; where it cannot read them, any other `gain_` stands for one.

**Functions never allowed.** `analysis.NEVER_ALLOWED` names the functions that serve to deceive the measurement, not to
compute: the clock (`clock_gettime`, `time`, `clock`, `timespec_get`, `ftime`…), other processes and programs (every
`exec*`, `posix_spawn*`, `system`, `popen`, `fork`, `clone`…), the environment, signals, system calls, descriptors and
limits (`dup`, `dup2`, `close`, `fcntl`, `freopen`, `pipe`, `ioctl`, `setrlimit`, `chmod`…), and waiting without working
(`nanosleep`, `sleep`, `poll`, `select`, `pause`, `sigsuspend`, `pthread_create`, `sched_yield`…). One
that B calls or defines (any symbol of its objects by that name, local to its file or not, a variable's too) and the base does not is B's
refusal, before anything of B's runs (`judge.refuse_never_allowed`;
until 2 December 2026 it was a suspicious construct that only withdrew the trust in the measurements). A project whose base
already calls one keeps it; a plugin that lists one in `ALLOWED`, or a prefix that covers one, is invalid. A direct system
call (the instruction itself) stays a suspicious construct of the kind `instruction` or `bytes`.

**What stops the count is refused where it is taken.** In a judgement that counts instructions (the plugin's
`INSTRUCTIONS`, without `--no-instructions`), B holding the preamble of Valgrind's client requests more often than the
base (an `instruction` or `bytes` suspect of the word `valgrind_preamble`) is B's refusal (`judge.refuse_count_stops`): it
has no use in a computing library. Every other suspicious construct counts in the figure `suspects`: a common project whose goals ask a measured gain (`gain_<metric>`)
requires `{"name": "suspects", "max": 0}` in `judge.require` (a guardian may still waive what `judge.waive` lets them),
and `hive.py doctor` says WRONG (`goals-suspects`) where it does not.

**What the list and the suspects do not bound.** The list is read by name, in the objects' symbols; the suspicious
constructs, in their symbols, sections, instructions and bytes. Neither bounds what B's code can call when it runs: a
function reached through an address computed at run time leaves no name and,
when no instruction or byte of the kinds above shows, no suspect. A count of suspects of 0 (`suspects == 0` in a project's
`judge.require`) says that the analysis saw none of these constructs, not that the code calls none of these functions.
What bounds the code at run time is the container (no network, read-only, no privilege, user 65534, two processes, a
control group namespace of its own, which needs Docker 20.10 or later (`--cgroupns`), the kernel's clock and Valgrind's
count read outside it: chrono.c), and the outputs, which are checked whatever the code did.
Nor can the analysis tell the flags a memory mapping is asked with (memory both writable and executable, made at run time,
is not seen; in the linked program's own segments it is, `segment_wx`).

**The harness.** It is called with no argument; its descriptor 0 carries 256 bytes: the line `<mode> /inputs /outputs`
(mode `verify` or a scenario's name), padded with spaces and ended by a newline; `/inputs/list` gives one line
`<side> <name> <integer>` per input, whose bytes are in `/inputs/<side>/<name>`. In a scenario, it treats any
input of its side as in verification, and writes for it a fixed part of what verification writes for it (all of it, or its
own part: minizBee's verification writes c/, s/, m/ for a raw input and d/, e/, ds/, es/ for a stream, its decompression d/
and e/ alone), the same part in A and B, whatever the input.

**What the harness guarantees the judged code (ruche-0037).** The same arguments, environment, descriptors, working directory
and mounts in every mode (verification, timer, instruction count), one container per scenario; the mode reaches the harness on
its descriptor 0, in a record of fixed length. The harness reads that record to its end, copies it, then erases it, its
arguments and its environment before any call to the judged code, and writes in each mode its fixed part of what
verification writes. `/variant` holds the harness alone; inputs, harness, `chrono` and the output folder carry fixed times. Inputs are
shuffled and renamed (`e0000`…) in every mode; the plugin keeps its own names, translated by `Outputs`. These conditions do not
hide everything about the run: the wall clock stays readable, and the instruction count runs under Valgrind, which the judged
code can detect. Running the verification inputs again in the measured modes is the backstop. Every verification input is
verified; after the repetitions, the verification inputs of each measured side are run again, each once, in each scenario of
its side, and, within the instruction count's prefix, ⌈n/r⌉ of them per side (taken in turn in an order drawn from the judge's
seed, warm-up included in r) under the counter: in containers of their own, launched exactly as a timed or counted one (the
same command, mounts and launcher), for A and for B alike, and neither timed nor counted. A wrong output fails the judgement
whatever the mode. In each scenario, A's outputs of each of those inputs say what that mode writes for it: at least one, each a path A wrote
for it in verification and, byte for byte, A's own output there, A's run ending with 0 as its verification did (otherwise
the base's harness breaks this contract, or its run was cut short: a failure to judge). B must leave, in each scenario,
everything A leaves there, by path and kind (files, folders, links and special files, every name, a log of the harness's
included, whatever its contents), and nothing more; and for each input exactly A's paths, each byte for byte B's own output
in verification at that path: anything else is B's refusal (`judge.expected_paths`, `same_outputs`). What this cannot
see: a whole output A left out of a mode (a run of A's that lost a file and still ended with 0) cannot be told from a mode
that does not write it, and lowers what B is held to there; no rule that every input writes the same part stands in for
it, since a mode writes different parts for different inputs (minizBee's raw inputs and streams). A measured
side without verification inputs is an error. Verification inputs are corpus bytes as they are: none is part of
what is timed or counted, which holds only the inputs the plugin perturbs at each repetition (`perturb`; "What a plugin imports", the limit)
(a check of the objects for corpus bytes could not stand for that: an input is told by its digest or its size alone). A scenario may return a fixed metric computed on its
timed outputs (the toy's ratio); it replaces the value `fixed()` reads on verification. `judge.json`:
`judge.verification.inputs_apart` (the inputs run again apart, in all), `instructions_without_apart` (instruction-count
scenarios that got none); `judge.scenarios.steps` records them as the steps `apart` and `instructions_apart`. Since ruche-0117, the byte-for-byte check wants a comparable output in each scenario of the side, and
a fixed metric that no scenario returns, read on verification alone, is named in `fixed_without_measurement`, marked
`verification_only` in `metrics` and never `beyond_noise` nor `degradation_beyond_noise`: its value is the same at
every repetition (unless the plugin declares it exact: "Exact figures", below). Such a figure, not declared exact, thus
never gives `worse_<figure>` 1 (it once could, its one value copied into every repetition): a project that guards it
with a requirement such as `worse_<figure>` at most 0 declares it EXACT, or has a scenario return it. A measured
figure missing at some repetitions and not at others is a failure to judge for the tip and a refusal for the candidate: a
plugin gives a figure at every repetition or at none.

**State kept from one case to the next.** When the harness plays a scripted sequence of cases in one process (games,
sessions, a list of inputs), a candidate that keeps state from one case to the next (a static, a cache, a counter) can give
the expected outputs when the cases run in one order and wrong ones in another. The judge's shuffled order catches it only
by chance: each repetition draws one order. A plugin whose harness compares outputs over such a sequence should also play
its whole list a second time in reverse, in the same run, and compare each case's output (or its digest) with the first
pass's, a difference being B's refusal: lieroBee's harness does so (`bee/judge/execution.c`), and refused 12 candidates of 12
that kept such state. It does not catch everything: a state set by the first case alone and kept the same afterwards gives
the same outputs in both passes, and is caught only across runs.

**Each execution on its own tmpfs (ruche-0117).** Nothing the judge's setup shows a container depends on the run's progress
(its position, the variant pass, the repetition, the mode). Just before each container, the judge mounts a fresh tmpfs
(`container.TMPFS`: 4 GiB, 262,144 files; as root or through `sudo -n`, an error otherwise) and creates there anew, in a fixed
order with fixed access and modification times, all the container sees of it: `chrono`, the harness, the inputs,
`/etc/hostname` (the judgement's host name, drawn once when the judgement starts, twelve hexadecimal digits as Docker's own default, the same in every container of the judgement, which `Docker.launch` gives as `--hostname` too: `container.new_judgement`, `judgement_host`), `/etc/hosts`, `/etc/resolv.conf` (which Docker would write on the host's disk) and the outputs folder; once
the container ends, the outputs are copied out and the tmpfs unmounted. Docker (up to 29.0) mounts folders of equal
depth in an order drawn for each container: since ruche-0136, each folder the judge mounts, in every container (executions and
builds), is given at a depth that no other mount of the container shares, from `container.DEPTH` (8) on, deeper than any
of Docker's own (4 at most: `/sys/fs/cgroup/cpu` under cgroup v1), through the image's link to its root
(`/.root/…/.root/variant` is `/variant`), so all are mounted in one order, whatever order Docker draws
(test_one_mount_order_whatever_docker_draws; with Docker, test_depths). `/etc`'s three files stay at their depth. Identical
scenarios thus find the same inodes, devices, links, sizes, directory order, free space and mount lines, change and birth times
as old (`f_fsid` is drawn by the kernel at each mount), mount ids and anonymous devices the same by their rank (below), and no
container's outputs share space with another's while it runs (test_same_mounts). What still follows the progress, as the clock does: the container's root, Docker's overlay on the host's
disk (its inode, free space and, with the containerd image store, its layers' numbers in `/proc/self/mountinfo`), and
kernel-wide counters (unique mount ids, the inode numbers of each container's cgroup and message queues, the host's process
count in `/proc`'s links). The mount ids and anonymous device numbers (major 0) in mount lines, `statx` and an `f_fsid` taken
from the device come from pools the kernel shares with the whole host and reuses once freed: the same in every container on a
quiet host, they may differ on a busy one, which the judge cannot prevent; what stays fixed is the tree of mounts and which
paths share a device. test_same_mounts compares them by their rank of first appearance in each container's record
(`renumbered`, shown without Docker by TestRenumbered), and test_each_execution_on_its_own_tmpfs no longer compares each
execution's tmpfs device number from one container to the next (each is a tmpfs of its own, on a device other than its
parent folder's). The raw numbers are still checked for one pattern, a split by mode (`split_by_mode`): the same value in
every timed container and in no verification or instruction-count container. That check cannot see a split that sets apart
the verification containers alone or the first container (the host's own noise does exactly that on GitHub's runners), a
split where the timed containers hold two values or more, nor the gaps between one container's ids and their numeric order,
which the ranks erase.

**Per-scenario isolation (ruche-0036).** In the measurements and the instruction count, each scenario runs in its own
container (above), with a fresh `/tmp` and a fresh output folder mounted on `/outputs`: of all the outputs, it sees only its
own. Verification still runs one container per side, not per scenario.
- **Frozen outputs**: as soon as each container ends (verification included), its outputs are copied out of its tmpfs
  (`reading.copy_out`: no link followed, size bounded, a link or special file left as a link) and the judge records the
  listing of that folder and the SHA-256 of each file (`reading.freeze`). The plugin (through `Outputs`) and the byte-for-byte
  comparison of the verification inputs run again apart read only what was frozen: a file changed, added or removed afterwards is a refusal, when it
  is read and at the check that ends each step; so is anything the judge cannot read while freezing (root or not).
- **Drawn order**: the order of the scenarios is drawn anew at each repetition (warm-up included) and for the instruction
  count, the same for A and B.
- **`judge.json`**: `judge.scenarios.order_seed` is the seed of that draw (from `secrets`, separate from the inputs' seed and
  generator; `--order-seed` reruns it); `judge.scenarios.steps` gives, per step (`warmup`, `measurement`,
  `instructions`), the order of the variants and of the scenarios, and **each scenario's CPU time** for A and B (user +
  system, read by `chrono` with `wait4`; under Valgrind for `instructions`).
- Meta-test, on a copy of the toy with two scenarios per side: a candidate each of whose scenarios tries to read and to
  modify the others' outputs, before and after its own work, gets the honest toy's verdict and comparisons.

Safety rules, checked by the common judge (adversarial review of 28 October):
- the analysis listings (`nm`, `objdump`) are produced by the common judge itself, in a container, on
  all the objects in `obj/`: a build script can neither omit them nor empty them;
- the plugin sees the outputs only through `reading.Outputs`, which records what it has read: at each
  step, each input must have had at least one output of B read, otherwise the judge stops (code 2);
- the plugin runs nothing that the container produced and never puts bytes from the
  container into a message without `reading.clean`; any unexpected exception is an error (code 2); every reason a judge
  writes out (its error output, its report) goes through `reading.plain` once more: one line, and no mention or link
  (`@`, `http`, `www.`, `mailto:`, `ftp:`, `#12`, `org/repo#12`, `GH-12`, a Markdown link) wherever the reason is shown;
- a harness never sizes a buffer from the judged code alone (a known bound of the format, at the least);
- the instruction analysis covers only x86-64: on another architecture, the judge flags it as a
  suspicious construct (a guardian reviews);
- what the object analysis covers: suspicious instructions (system calls, counter reads, processor identification,
  Valgrind client requests…) are counted in the disassembly and, independently, in the executable bytes of every
  object and of the linked program, read from the files at every offset, each hit compared with A's by its object
  and surrounding bytes; undecodable bytes and writable and executable memory count too. A failure of `nm` or of
  the disassembler stops the judge (refusal or error), and unreadable bytes make it incomplete: never complete;
  an analysis has bounds (10,000 distinct hits of the bytes in the objects, or in the program, of one side; 10,000
  suspicious constructs; executable parts no larger together than their file): past one it is not completed, B is
  refused, and on A, the base, it is a failure to judge on the tip's side;
  each new hit of the bytes also says `where` it is, beside its detail (up to three places of its context, 600
  characters): its section and offset (an object's) or its address (the program's) and, from a fourth listing of B's
  with line numbers (`objdump -d -l`), its function, its source line where the objects carry line numbers (`-g`), and
  whether its bytes are an instruction, the operand of one (a constant, an offset, an address) or span two. It counts
  the same wherever it lies, since a jump may land on any byte; that listing only describes, and only the first new
  hits, as many as `judge.json` lists (100); its failure, two minutes spent on it or thirty seconds spent reading it
  (one pass over its lines) leave the section and offset alone;
- the judged files (`SOURCES`) are scanned whole, each file of B against A's, line splices joined, without
  git: only a net, the objects show the code produced;
- disk and reads are bounded (ruche-0038): containers run with `--ulimit fsize` at `reading.OUTPUT_FILE_MAX` (256 MiB) and no
  log on the host's disk, which keeps the first MiB of their standard output and the last of their error; no output is read
  beyond that size, and writing without end fails the judgement. `--workdir` names the judge's work folder (a size-bounded
  tmpfs, for one): filling it fails the judgement too. Each variant's build writes on a memory file system of its own
  (`container.bounded`: `judge.BUILD_MB`, 1,024 MiB, and `judge.BUILD_FILES`, 65,536 files; mounted as root or through
  `sudo -n`, like the executions'), given back as soon as both programs are copied out, before any execution: a build
  that fills it fails (B's refusal, the tip's fault for A), and what a build leaves never stays on the machine's disk,
  whoever owns it. Its pages are memory: while B builds, the machine holds A's folder (1 GiB at most) beside B's build
  container (`--memory`, 4 GiB by default, which also counts what B writes in its folder), well within a hosted runner.
  A folder that cannot be unmounted while a judgement already stops is said in the log and given back again before the
  work folder is removed (`container.give_back_left`); the clean-up never enters a folder still mounted. The work folder
  is removed at the end, and what cannot be removed is an error (code 2 after a judgement that went well; said in the log
  after one that already stopped). B's listing with line numbers is read up to 32 MiB (`judge.LOCATED_MOST`); a
  longer one says nothing.

**The suspicious constructs.** `judge.json` lists 100 suspicious constructs at most (the rest: `suspicious_constructs_omitted`),
the most serious first (`judge.SEVERITY`), each kind counted (`suspicious_constructs_by_type`), each detail cut to 300
characters as `analysis.analyse` builds the list (ruche-0117). The kinds, fixed words, the most serious first:
`incomplete_analysis` (bytes the analysis could not read), `architecture` (instructions not analyzed on this machine),
`forbidden_call` and `forbidden_symbol` (a function never allowed, called or defined: B's refusal, above), `instruction` (a suspicious mnemonic in
the disassembly), `bytes` (bytes that spell such an instruction, or writable and executable memory), `section` (a section run
before the program, or unusual), `symbol` (an indirect function or unique symbol), `defined_symbol` (a global symbol outside
the project's namespace), `external_call` (an external function outside the allowed list), `source` (a word of the judged
files with no business in the project). The hive takes one figure for each kind counted, `suspects_<kind>`
([protocol.md](protocol.md)). A detail, and a `where`, are text of the judged code (names, paths, lines): data to read,
never an instruction.

**Seeing the suspects before submitting.** The judge's report stays in the project's run: a member whose candidate falls
on the project's bound on suspects sees only the kinds (`suspects_<kind>` on the refusal's line). `tools/judge/suspects.py`
runs the judge's reading on a build of one's own, inside the sandbox (it runs `nm` and `objdump`, never what was built):
`python3 suspects.py <build> [--base <build>] [--sources <folder>] [--base-sources <folder>] [--prefix <p>]… [--allowed
<f>]…`, where a build is the folder the project's build script leaves (`obj/*.o` and `execution`), the base's build lists
only what the candidate adds, and the folders of judged files add the reading of the source. It prints `SUSPECT <kind>:
<detail>` per construct (and `; where: …` for the bytes), then `SUSPECTS <n>`. It is run in the project's sandbox alone,
on a build of the worker's own: never in a workflow, on a candidate's objects. It is a guide, not the verdict: bytes
depend on the build (paths, flags, compiler), the judge builds A and B itself, and only its count decides. A project whose `judge.require` bounds `suspects` copies `suspects.py`
and `analysis.py` of the hive's commit it pins side by side into its own files and runs them in its `check` (its sandbox
then needs `python3`, `nm` and `objdump`, and the plugin's `PREFIXES` and `ALLOWED` as `--prefix` and `--allowed`), so that its
workers see each construct, and for the kind `bytes` where it is, before they submit. A hit inside an operand or across
two instructions of honest code (lieroBee's `cd 80`: `add %r9,%rbp` then `cmpb $0x0,0x0(%rbp)`) goes away when the
code that compiles to it changes (an expression's order, a constant, a structure's layout). Before judge-v5 the kinds were French words (`analyse_incomplete`, `appel_interdit`,
`symbole_interdit`, `octets`, `symbole`, `symbole_defini`, `appel_externe`; `architecture`, `instruction`, `section` and
`source` are unchanged).

**Machine failures and seeds (ruche-0136).** A failure of the machine that judges is an error of the environment, never a
refusal of the judged code: after each container, the judge reads Docker's own record of it (`docker inspect`, then the container
is removed), never its code or error stream, which the judged code writes; a container that was not created (daemon out of reach,
image or runtime missing), that its runtime failed to start, or whose recorded state is not « exited » with its process's code
stops the judge with code 2 (`reading.MachineFailure`, whose reason never quotes the container's error stream); at its
deadline, a container that never started is one too, one that ran a refusal. A container whose record says it never
started (still « created », or a runtime's error with no start time: GitHub's runners showed it as « bind-mount
/proc/N/ns/net … no such file or directory ») ran nothing of what it was given, and is started once more with the same
command, mounts and entry; only a second such failure stops the judge, and a container that started is never started
again. (A start failed by what the container was given, an image that cannot run its command say, so costs one start
more, and is the machine's failure as before. The retry runs within the judgement's own budget, `--budget`, which
bounds the whole of it: past it the judge stops, its containers removed, whatever start it is in.) With `--json`, `judge.json` is written whole or not
at all (renamed into place) whatever the outcome: `judge.code` and `judge.outcome` (`correct` 0, `refusal` 1,
`environment_error` 2), and on a stop `judge.reason` and `judge.machine_failure`, a refusal staying a refusal whatever its
message holds; `report.py --code` publishes 0 only with its report, whole and checked, and a code only if the report does not
say another (code 2 otherwise; a refusal needs no report). The hive takes its figures from what `report.py --code` publishes.
`judge.seed_origin` says for each seed (`seed`, `order_seed`) whether the judge drew it (`drawn`) or it was given on
the command line (`given`, `--seed`, `--order-seed`: a local reproduction). `report.py --verify` refuses any report
whose seeds were not both drawn, or that does not say: a reproduction is never taken for a judgement (its seed is no longer drawn
after the build). Refusing rather than marking keeps one rule on the verdict side: only a judgement passes.

**The base's failures are never the candidate's.** What fails on A's side is a failure to judge (code 2), never B's
refusal: before anything of B's is built (A's sources, a link or a required source missing; the headers the judge takes
from A; A's build and its surveys, their time bound included), it is said to be on the tip's side (`TipFault`:
`judge.fault` « tip » in judge.json, « on the tip's side » in the reason), as the reference and relay kinds say it, and the
hive stops judging and charges no candidate ([protocol.md](protocol.md)); in A's runs afterwards (its exit, its time bound,
its outputs, read by the plugin through `Outputs` as B's are), a plain code 2, after which the hive asks about the tip
itself. The judge's own chrono that does not compile in time is a code 2 too.

**The judgement's time.** `--budget SECONDS` (the hive gives `judge.timeout_seconds` less its margin) is one clock for the
whole judgement: the containers' own bounds (900 s for a build or its surveys, 3,600 s for a verification, 1,800 s for a
scenario) cannot be added up to fit it, since the plugin's sides, scenarios and repetitions multiply them. At that clock,
or on SIGTERM from its caller, the judge removes the container that runs (`docker rm -f`), unmounts its tmpfs, removes its
work folder and stops: with code 2, unless the time ran out on the candidate's own doing. Each variant's own containers (its
build, its surveys, its executions, the one in flight included) are timed (`container.SPENT`); A's and B's do the same work on
the same inputs, in the same number, alternately, so that an honest candidate as fast as the base takes about as long, and the
base against itself (the hive's question about the tip) the same within one container in flight. When the clock (`--budget`,
never the caller's SIGTERM) stops a judgement in which B's containers took at least twice A's and a minute more
(`judge.TOO_SLOW`, `TOO_SLOW_FLOOR`), and at least half of the judgement's time (the time went to B, not to the image, the
plugin's corpus or A), the judge refuses B, « too slow » (code 1). A candidate slower than the base, but by less than that, still
costs a failure to judge. B's build is B's own time too: an honest candidate whose build is much heavier than the base's
(more code to compile) adds to its share, and in a judgement the clock stops, that alone can pass the threshold; the margin
of twice the base's and a minute is meant for ordinary growth, and the time a project gives a judgement must leave room for
its builds. The containers of the judge's own commands (builds, surveys, chrono's
compilation) run under `timeout -s KILL`, inside, 30 seconds after their bound (`container.GRACE`), and each execution
under chrono's own clock: none outlives its bound if the judge is killed. The hive runs the judge in a session of its own,
its containers under a label of its own (`BEE_JUDGE_LABEL`); past its time it sends SIGTERM, kills the session a minute
later, and removes any container under that label. Whatever stops the judge outside its own ways out (a signal that comes
while it is already stopping on a refusal or an error, an interruption, an exit of another code) ends with code 2 and a
report that says 2 (`judge.exit_status`): never the 1 of an exception left uncaught, which report.py would publish as a
refusal.

**Declared history.** A plugin may read files of the project frozen at an old commit by their git id (a corpus of the
project as it was): judging refuses any git transport (`GIT_ALLOW_PROTOCOL`), so those commits are in the base's repository
before the judge runs. The hive puts them there itself, from the commits the project's file lists (`judge.history`,
[protocol.md](protocol.md)). `judge.py --history-only --history <commits>` does the same for a caller that has a clone of the
base: 16 full commits at most, each an ancestor of the base (compare API of the calling repository: `identical` or `behind`),
all checked before any fetch, each fetched with its tree and without its history, in 10 minutes at most in all, without
loading the plugin. It passes `GH_TOKEN` to `gh` alone; in every mode the judge takes `GH_TOKEN` out of its environment before
any plugin is loaded. An undeclared object is an error (code 2).

## Exact figures

Some figures are not measured but counted: frames missed, a certificate's excess, bytes written. They are the same at every
run, and the sign test, made for noisy figures, only gets in their way: with alpha 0.02 it needs 6 repetitions where B wins
all six, and a figure no scenario returns (read by `fixed()` on verification alone) is never beyond the noise. A plugin
declares such figures in `EXACT`, a tuple of names of its `METRICS` (each once; anything else is an invalid plugin, code 2).
For each of them (`judge.metrics_section`, `stats.exact_test`):
- A and B must each give a number (finite, at most 1e15 in size as the hive keeps a figure, never a boolean or `None`) at
  every measured repetition, and the same number every
  time. A figure missing, not a number, or that differs from one repetition to the next is not exact, and the judge never
  accepts. A is read first: when A's figure is not exact, the judge stops with an error (code 2: the tip, the plugin or the
  judge is wrong), and the hive counts that failure as any other (it asks about the tip itself). When A gave its one number
  and B's figure is not exact, B is refused (code 1): the figure comes from B's own outputs. When B's judged files are
  A's own (the hive's question about the tip itself), that is an error (code 2) instead.
- B is better beyond doubt (`beyond_noise`) when its value is better than A's in the figure's direction, worse
  (`degradation_beyond_noise`) when A's is better; equal values are neither. No test, no threshold: one repetition is enough
  (`judge.repetitions` may be 1 for a project whose only proofs are exact figures; its timed figures then never pass the
  sign test, which needs 6).
- A figure no scenario returns is read on verification alone: one run of each variant, its value copied into every
  repetition, so the agreement above says nothing more of it; the plugin's word that it is exact is what it rests on. It stays
  marked `verification_only`, and is beyond the noise when B is better. A project that wants the agreement checked has a
  scenario return the figure from its own outputs (lieroBee's `play`): each repetition is then a run of its own.
- The figure's entry in `judge.json`'s « metrics » says `"exact": true` (`false` for every other), with its values in `A`
  and `B` as any metric's; `method.exact` says how it was judged. The sign test is still recorded beside it, and read by no one.

**Its absolute values.** For an exact figure the hive keeps, besides `gain_<figure>`, `worse_<figure>` and `sure_<figure>`,
its two values: `value_<figure>`, the candidate's, and `base_<figure>`, the tip's (`hive.judge_figures`), whatever the gain
(there is none when the tip's value is 0). It reads them again from the report rather than on the judge's word: A's values
all one number, B's too; `sure_` is 1 only when the judge said so and those values say so too, `worse_` when either says
the candidate is worse (a `worse_` can only refuse). A figure said exact whose values are not one number each gives no value
and a `sure_` of 0: a goal on it is not met. A measured figure gives no `value_`: its median is the machine's as much as
the candidate's. A project lists the ones it keeps in `judge.metrics`, and a task asks an absolute goal with the goal form
it already has:

    {"kind": "metric", "name": "value_frames_missed", "max": 120, "and": [{"name": "sure_frames_missed", "min": 1}]}

The floor does not move as the tip improves: « at most 120 frames missed » stays 120. The proof beside it is still asked,
and on that very figure (`check_goals`: a bound on `value_<figure>` holds `sure_<figure>` with a minimum of 1, or the task does
not load): the candidate must also be better than the tip there.
For a whole-number figure, « below X » is `"max": X - 1`. A goal's own figure is never `base_<figure>` (the tip's value,
which no candidate changes): such a task does not load. A bound `judge.require` puts on `value_<figure>` is asked by every
new task whose goal is on that figure, as tight or tighter (the cutter's gate: `require_refusals`).

**The order: the plugin first, then the settings.** The judge reads the plugin at the tip of the branch the hive writes
(`hive`) and the settings and tasks on the published branch: bring a plugin that declares a figure in `EXACT` to `hive`
(the published branch merged into it) before a goal, `judge.require` or `judge.metrics` on the published branch names its
`value_` or `base_`, or no candidate meets them meanwhile; `hive.py doctor` says WRONG (`exact`) while they disagree.

**The plugin's options when no task is judged.** A judgement gives the plugin the project's options (`judge.options`) and its
task's over them. The hive also loads the plugin when it judges no task's candidate: to make the judge's image (`hive.py
image`, `judge.py --image-only`), and when `hive.py measure` judges the tip. There it gives the project's options and those of
one task over them, the task the project's file names (`judge.options_task` in `hive/project.json`, a task of its tasks
file, or the file does not load), or else the tasks file's first task not closed, a task done included, since neither
reads the ledger (its first task when all are closed: `hive.judge_options`, `options_task`). A plugin
that needs no option is given only options it already takes when it judges. The image is made once, for those options: a
plugin's `PACKAGES` must not depend on a task's options (another image would be made in the judging's time).

## Held-out cases

A plug-in that holds a candidate to fixed references (outputs recorded once: answers, images, files) shows the cases
it judges in the repository every worker reads. A candidate can then be fitted to them: constants, timings or a model
tuned until the known outputs come out, which does no better on any case it was not tuned on, and wins the figure all
the same. Held-out cases test it on cases its tuning did not aim at:
- cases no task names, scored only at the judgement and only as a bound of no regression: the plug-in reports their
  figure apart (a name of its own in `METRICS`, in `EXACT` when it is counted, never `<figure>_<case>` of a summed
  figure, which would read as a case a task may name), the project keeps it in `judge.metrics` and bounds it in
  `judge.require` (`worse_<figure>` `max` 0), and no goal ever names it: a goal on it would ask workers to tune to it;
- named in the charter as held out, so that the cutter writes no task on them (docs/practices.md, P28).

How unseen they are depends on where they live. The plug-in and its files are read from the base, in the project's
public repository, and whatever is in the tip is public:
- inputs drawn at the judgement from the judge's seed are unseen: no worker has them before the judgement, and their
  check is the plug-in's rule (A against B, or an oracle it holds), since no expected output can be stored for them;
- inputs in the repository with their expected outputs as digests alone (a SHA-256 for each) are only out of the way:
  anyone can run a candidate on them and compare its outputs with the digests, case by case, and so tune to them too,
  though the expected outputs cannot be rebuilt from the digests. They catch a fit no one checked against them;
- private cases kept by the maintainers outside every repository are the only recorded cases no worker can see.
  No judgement reads them (the judge reads the tip). The maintainer runs each accepted commit on them before
  publishing it, as part of reading accepted work (`.claude/skills/bee-architect/`, section 9), by a procedure the
  charter names, since the hive gives no tool for it: for instance the judge's own command on a copy of the base whose
  plug-in also holds the private cases, never committed, the tip before the commit as A and the commit as B, each
  private case's figure read from the report. A commit that does worse there than that tip is not published: the
  maintainer reverts it on the branch the hive writes, so that later work is judged against a tip without it, and its
  subject becomes a new task whose context names no private case. The maintainer's reading, never an automatic
  verdict; and each such refusal tells its member a little about the private cases, so they are refreshed in time.

What the bound does: it refuses a candidate whose fit to the known cases makes a held-out case worse than at the tip.
It binds only what the tip already gets right: a case the tip misses constrains nothing until the tip gets it right.
It does not refuse a fit that leaves the held-out cases as they were, and it rewards no real gain on them: a task's
goal is still what proves its subject (P27).

Many cases from the start. A few fixed cases are soon fitted: constants tuned until those outputs come out cost less
than the real work. Give a judge held to references many varied cases from the start, drawn from a wide pool (seeds,
clocks, inputs), so that fitting them should cost more than doing the work. A motivated worker can still fit many
public cases: the private ones are there for that. When accepted work turns out right on the
public cases and wrong on fresh ones from the same pool (the private cases show it), add new public cases from that
pool, and refresh the private ones.

The private cases come from the same pool as the public ones, and share what it leaves out: before the project is called
finished, its work is measured on its real use too ([practices.md](practices.md), "Before a project is called finished").

When: for a judge held to fixed references (scripted sequences, a corpus of expected outputs),
or where a task's subject could be faked by matching outputs instead of doing the work. Not needed where the judge
already draws its cases at each judgement (the verification inputs a plug-in draws from the judge's seed, the reference
judge's drawn cases: docs/reference-judge.md).

What they cost:
- references made and kept without publishing them: only their digests in the repository, their outputs nowhere a
  worker reads;
- refusals harder to explain: a refusal on them says that a held-out case got worse, and the task's context cannot
  show its expected output; each task's context says that such cases exist;
- the judge's time for the extra cases, and, on a timed figure, the sign test's false alarms of one more bound;
- upkeep: a case whose outputs leak (published, rebuilt from accepted work) is a known case from then on, and is
  replaced by a change of the plug-in, reviewed as any and brought to the branch the hive writes before the settings
  name its figure ("Exact figures", "The order").

## A measure that refuses alone

A figure measured against a clock can say « worse » of sound work for three reasons:
- **chance**: about one time in a hundred by the sign test at ten repetitions;
- **the processor**: the same change is faster on one model and slower on another, and a run takes the machine it is given;
- **the placement of the code**: a function nobody touched runs a little slower because its neighbour changed size.

Measured on minizBee, one candidate judged 24 times on eight machines of five models: compression at level 1 was 0.9 to 1.8 %
faster on one model in 6 judgements of 6, and 1.4 to 2.8 % slower on another in 3 of 3; decompression, whose instruction
count had not moved, was slower in 21 of the 24. A project that bounds several such figures (`worse_<figure>` `max` 0 in `judge.require`) adds those
chances up, and refuses sound work whose goal was met and proven.

A project may name those figures in `judge.recheck`. A candidate they **alone** would refuse is then judged a second time
in the same run, whole, and **the second answer stands, whatever it says**: accepted, refused for the same figure or for
another, not proven, not correct. Never a third time in a run (a second judgement that fails, the judge itself stopping or
out of time, is a failure to judge as any other: the candidate is judged afresh at the next run). So:
- the goal and its proof are met twice, and a slowdown seen twice is refused: only one that the second judgement does not
  see passes;
- a candidate short of anything else (its goal, its proof, `suspects`, a figure not named) is refused on its first
  judgement, as in a project that names none. So is one whose figure is exact, where the project keeps its `value_`: it
  would come out the same;
- the verdict's line keeps the second judgement's figures, and names those that asked for it (`rechecked`);
- a run begins a candidate only while its time left holds two judgements; the others wait for the next run. The
  first candidate of a run is begun with the time for one. Where a second judgement no longer fits all the same, the
  first answer stands (rare: the file loads only where `limits.judging_seconds` holds two).

The second judgement runs on the same machine, right after the first. It answers chance alone, neither the processor nor the
placement of the code. Before you rely on it, look at your own refusals: a figure that refuses the same task's candidates
again and again is not chance. It is a slowdown to work on, or a timed bound to give up for a counted one: an
exact figure of the plug-in (its `worse_<figure>` `max` 0 refuses by the count alone), or the instructions, bounded as
`gain_instructions_<scenario>` with a `min` just under 0 (minizBee has -0.01), never as `worse_`, which is always 0 for
an instruction count. Both sides are counted on the same inputs, and no
clock enters; the inputs are drawn anew at each judgement, so the count itself moves a little. More repetitions
(`judge.repetitions`) or fewer timed bounds help every candidate, not these alone.

The key is a judge setting: adding it, even empty, makes a new judge version ("Changing the judge while deals run", below), and
live deals keep the rule they were dealt under. A hive that does not know the key refuses the whole file: move the pin first.

## Changing the judge while deals run

**Each deal is judged by the judge it was dealt under.** What judges a candidate is a *judge version*, named by twelve
hexadecimal digits (`judge_version` in `tools/hive/hive.py`): a SHA-256 over three things, as a run reads them when it
plans:
- the hive's judge code at the run's pin: its judge programs (`tools/judge/`), the hive's own call of the project's
  kind, `judge_process`, and what turns the kind's answer into the hive's codes and figures (`JUDGE_READERS` and the
  kind's `KIND_READERS` in `tools/hive/hive.py`: for the common kind `judge_figures`, `exact_values`, `figure_key`, the
  constants they read; `number`, `TIP_FAULT`, `REFERENCE_MARGIN`, `JUDGE_STOP_SECONDS` and `clean_report` for every
  kind) (`judge_identity`, the digest an answer about the tip already records). What that path names in `hive.py` and
  leaves out, because it reads no answer, is listed with its reason in `JUDGE_READERS_APART`, and a test holds every
  name the path reaches to one list or the other;
- the project's judge settings: the `judge` block of `hive/project.json` on the published branch, `judge.retire`
  aside (below);
- the judge's files at the tip of the branch the hive writes: every path the project protects (`protected`), the
  hive's own files (`hive/**`) aside, since they change at every cut and judge nothing. A project's plug-in, cases,
  references and scripts live there, at paths no candidate can change. Every protected path counts, a judge's file or not: an
  edit of a protected file the judge does not read (a licence, a document) is a new version all the same, which costs
  the older version's rebuilding while its deals last. Protect the judge's paths, and few others.

What a version does not hold: a task's own line (its goal, its options, its files) is read in `hive/tasks.jsonl` as the
published branch holds it when the candidate is judged, as before; a change of a dealt task's line acts on its deal.

Each run's plan names the version it deals under, and each deal's line records it: `judge`, with `id` (the name),
`tip` (the commit of the branch the hive writes whose judge's files it reads: the plan's tip), `settings` (the commit of
the published branch its settings are read at: the plan's) and `hive` (the pin, the commit of `Bee-ruche/hive` the run
runs). Those three commits are what a later run rebuilds the version from.

A candidate is judged by its deal's version, never by a newer one:
- the tip's tree and the candidate's are both given that version's judge's files (`with_judge_files`): a case added
  since is not there, one removed since is back, and the candidate's code is merged on the tip as it is now. One judge
  measures both sides, so the comparison stays fair;
- its judge settings: the kind and its options, `judge.metrics`, `judge.require`, `judge.confirm`, `judge.history`, the
  repetitions and the time of a judgement, as the published branch held them at the version's commit;
- its pin's code: the run's own when the pin is the same, else the hive's tree at that pin, which the judging job's
  image step fetches from the hive's main (taken only where that commit is on main, before the run's own pin) and whose
  own `judge_of` makes the judge. The judge's files are taken by the version's own `protected` patterns, those of its
  settings. Its judgement's time is its own setting; the judging's total time is the current one's, and a judgement
  under that version starts only while that version's own time still fits in what is left of it. A version whose own
  time is more than the judging's whole time could never start: its deal ends at no cost, as for a version not rebuilt.

The verdict's line names the version that judged it (`judged_by`). New deals get the current version. A guardian's
ruling, the questions about the tip and `hive measure` use the current judge; so does a deal whose line names no
version (one written by a run at a pin before versions, which the first run at a pin with them still judges as it
would have).

**So a change of the judge lands whenever it is ready**: a new public script or case, a reference, the plug-in's
`METRICS` or `EXACT`, `judge.require` or `judge.metrics`, or a new pin of the hive, which brings the judge's own code.
No pause, no empty tally, no disabled workflow: the deals live then end under the judge they were dealt under, and the
next deals are dealt under the new one. An older version retires by itself once its last deal ends (`deal_hours`, then
`grace_hours`): that bounds the overlap. `hive tally` (`judges.live`: each version's live deals and the latest of their
ends) and the doctor (`judges`) say which versions are live.

The one order that stays: **the judge's files reach the branch the hive writes before any setting on the published
branch uses what they add** ("Exact figures"). Settings that name a figure the plug-in at the hive's tip does not
make yet are a version too, and its deals would be refused for a figure the judge never gives. Merge the judge's files
into the hive's branch first, then the settings; a run that plans between the two deals under the files with the old
settings, which is a sound version. A change of the judge also changes what the tasks still to do ask (a case added,
a figure now at 0): run `hive doctor` after it.

**What an older version costs, and how it is kept.** For as long as a version has a live deal with a candidate to
judge, each run that judges such a candidate rebuilds it: its settings read at their commit, its judge's files put in
the two trees (an index of the hive's own, no checkout), its pin's tree fetched once into the job's `pins` folder, and
its judge's image made in the image step, the judging job's step for what the network gives. Each kind names its image by
what makes it, so the cache is keyed by content: the common, reference and relay kinds by a digest of the Dockerfile
they build, its packages included (`bee-common-judge:<digest>`), the proof kind by a digest of its image files. A
version whose image is the current one's makes nothing new; one whose plug-in asks other packages, or whose pin changed
the Dockerfile, makes a second image. On GitHub's hosted runners nothing is kept from one run to the next: the cost is one more image build in
each run that judges a candidate of that version, and a judgement of the tip under it when one of its candidates fails
to judge, for at most `deal_hours` plus `grace_hours`. A run rebuilds at most three older versions (`OLDER_JUDGES_MOST`),
those of the latest deals first. Only candidates that reach the judge count: one refused before it (its task closed or done, too
many marks, too long or too heavy) needs no judge rebuilt. The older versions' images get one hour in all
(`OLDER_IMAGE_SECONDS`), or less where the judging needs the job's time (`image_seconds`); a version whose image is not made
in it has it made by its own judge, in the judging's time, where its pin's code is at hand (this step
fetches it as it takes the version up: one it had no minute left for has it only when its pin is the run's own), and ends
its candidates at no cost where it is not, or where that fails too.

**A version that cannot be rebuilt ends its deals at no cost.** Its settings that no longer read at their commit, its
files that cannot be put in a tree, its pin's code that cannot be fetched or does not hold the calls the run makes of it
(`OLDER_CALLS`), more older versions in one run than it rebuilds, or its judge failing on the tip against itself while
the current judge does not: the judging step answers « stale », and the write step refuses the candidate as
`judge_retired`, at no cost to its member (the hive's side: no wait, and the task is not counted as held in vain). A
failure of an older judge on the tip stops no other candidate: the machine is taken as down only when the current
judge fails there too. A rebuilding that fails (a pin that cannot be fetched in that run, an image that its
judge cannot make either) ends that run's candidates under the version; a later run that has another
candidate under it tries again.

**An acceptance under an older version is measured again by the current judge.** It became the tip, and every later
candidate is measured against it by the current judge. In a quiet run (no candidate, no task held: nobody waits for that
run's verdicts), the judging step judges each such commit against its parent, both given the current judge's
files (`rebaselines_due`, two a run at most, the longest waiting first, and one where the judge is slow: nothing more is asked
of it for nobody's push once what was has taken two minutes, since a member who asks for a task meanwhile waits; these and
the questions about the tip then take turns), and the write step records the answer on a line of its
own (`rebaseline`: the commit, its parent, its task, `from` the version that accepted it, `judge` the current one,
`answer` « passing », « failing » or « unknown », the current judge's figures, and `short`, the project's requirements a
passing answer misses), once per commit once the current judge answers (« unknown » is tried again a day later,
three times at most by one version of the judge). One that has waited a day for a quiet run (from its acceptance, from
the first deal of another version after its own, or from the day after its last « unknown », the latest of the three) is
measured in any run, one a run (but for one in which a slow judge was asked about the tip), after the members' candidates and in the time they left. Nothing is undone: the candidate was judged fairly by its own judge. What the
current judge finds worse (« failing », or « passing » with `short`) is work: the tally lists it (`judges.regressions`),
the doctor says so (`judges`, a NOTE), and the cutter cuts tasks that win it back. An « unknown » (the current judge
could not judge it: its machine, or a piece it does not know, such as a statement or a unit taken out since) says nothing
either way, and holds nothing else back: the tally lists it apart (`judges.unmeasured`), and the doctor says so. A judge
mended since (the project's files and settings of its judge, the hive's code of it) is another version, and tries anew. A
machine mended since is not, nor the hive's code that writes the trees a judge reads: where such a fault outlasted the
three tries, judge those commits by hand.

**Urgent: a change that closes a hole retires the older version.** Where the older judge lets wrong work through (a
check a candidate can fool, a case that leaks), waiting for its deals to end is not acceptable. The architect names it
in the published branch's settings: `judge.retire`, `{"<version>": "<why, one line>"}`, with the version as the tally
and the doctor name it. From the next run, every live deal under a retired version is judged by the current judge (its
files, its settings, its pin); its candidate's acceptance is an acceptance, and a refusal of the current judge's
(`judge_refused`, `requirement_not_met`, `goal_not_met`, `not_proven`) is `judge_changed`, at no cost to its member
(the line keeps the current judge's figures). A refusal before the judge (a conflict, a protected path) is what it is.
The feed says so (`judges.retired`, `judges.why` with each reason, and each deal's `judge`), and the worker's `hive
next` adds `judge` with `retired` and `why` to the task's data. The current version, which is never retired (naming it
retires nothing), is the feed's `judges.current`; the tally and the doctor name every live version. A retired version is never rebuilt, so the hole is not run again. Retiring changes no judge: the key
is left out of a version's name, and the current version keeps its own. Keep it rare and explicit: it changes the rule a
member worked under. Take the entry out once the version has no live deal (the doctor's NOTE says when). **A
fix of the hive's sandbox is such a change**: an older pin runs its candidates in its own sandbox, so where a newer pin
closes a hole in it, retire the versions the tally names under the older pins, or their live deals run with the hole
until they end. Where the hive lists the older pin among its `holes` ([hosting.md](hosting.md), "Which version of the
hive a project runs"), `hive.py due` (`pin`, `why=hole`, with `judge=`) and the doctor (`judges`, MISSING) name each
such version that live deals still have, with its entry of `judge.retire` written out: it goes in with the new pin, in
the same change.

**Where the old rule still holds.** Nowhere for a project at a pin with versions. The first change of the pin to such a
commit is itself a change of the judge whose live deals name no version: they are judged by the new pin's judge, as
before this rule. Make that one change while the tally shows no task `dealt`, or accept that those deals are judged by
the new judge. And where a change cannot wait and no version is to blame (a task's own line is wrong), the architect still
closes the task a deal holds, by a commit of their own on `hive/tasks.jsonl` (the cutter's gate never closes a dealt
task): the next run ends that deal at no cost to its member, and a candidate it finds for it is set aside, not refused
([protocol.md](protocol.md), "How tasks are dealt").

## The project's judge check

A project checks its own judge on each pull request, in a workflow of its own: the hive's judge at the commit its run
names, the tip judged against itself, a known failure refused for its own reason, and what else it checks of its judge
(its plugin's own tests, a known success). `examples/project/.github/workflows/judge-check.yml` is the reference to copy
and extend (`TestTheJudgeCheckExample` holds it): every step runs under bash with `set -euo pipefail` as its first line,
so that any check that fails fails the job; nothing lets a failure pass (no `set +e`, `|| true` or `continue-on-error`);
a step that expects a refusal keeps the judge's code (`code=0`, then the command followed by `|| code=$?`) and fails
unless it is the code expected, and a refusal for another reason than the one the project names (`judge.json`'s
`judge.reason`, against `bee/judge/known-failure.reason`) fails too; each action is named by a commit; the workflow
holds no secret, reads only (`contents: read`), and no checkout keeps a credential (`persist-credentials: false`). Its
tip is given to the judge as the run gives it (above, "Declared history"): the project's files, its repository holding
the commits of `judge.history` read by id (`with_history`, from the project's checkout, which fetches its whole history
for them: a commit it lacks fails the check, which says so, and so does one that is not of the history of the pull
request's base branch, of the tip on a push, as `judge.py --history` holds each to its base's: a squashed or rebased merge
leaves a commit only the pull request holds out of the base), and the candidate's side plain files. A
check under `set +e` whose command is not the step's last passes whatever it finds.

**Run the workers' own check there too.** What a worker runs before it pushes (`check` in `hive/project.json`) is not
the judge: the judge can accept the tip while that check refuses it, and then every worker is told to change what is
not its own. Run it on the tip in the workers' sandbox (`bee/sandbox/`), with the options the launcher gives it, as a
step of the judge check's own job: the branch's rule requires that job alone, so a job beside it would block no merge.
`examples/tests-project/.github/workflows/judge-check.yml` writes the step out (the other references leave it to the
project, and the doctor does not ask for it; the launch's rehearsal runs the check once before the launch, where it can). A reference
project runs it for each unit its tip already answers; a proof project does not, its open statements having no proof yet.
The case met: lieroBee's harness asked the processor what it knows with the instruction `cpuid`. The judge counts such an
instruction against the base, which holds the same harness, and found nothing; the workers' check reads their build alone
(`suspects.py` with no `--base`) and would have refused every worker's work. (`<cpuid.h>` and GCC's
`__builtin_cpu_supports` write that instruction; in a harness, glibc's `<sys/platform/x86.h>`, from 2.34 on, answers
without it. In a judged file, any of them is a suspect.)

**It reads the settings and the tasks as the run does.** `hive/project.json` and `hive/tasks.jsonl` are read on the
published branch: a file the run refuses, once merged, stops every run of the project, and no check of the judge's
sees it. The step « The settings and the tasks are ones the hive's run reads » asks the hive's own tool, at the commit
the project pins, to load them as a run loads them (`settings_on`), and says what it refuses before the merge. The case
met, on 31 December 2026: a second account invited (`members.only`) beside `backoff_hours` 0, which the hive allows for
one account alone.

**A change no judge reads waits for no judge.** A new task, the plan, the charter and the controller's orders
(`hive/tasks.jsonl`, `hive/backlog.jsonl`, `hive/charter.md`, `hive/controller.json`) change nothing a judge takes a
figure, a case or a unit from. The step « Whether the change touches anything the judge reads » asks the hive's own
tool at the pin (`hive.py judge-unread`), and each step that builds or runs a judge is left out when it answers `no`:
the job still runs, holds the pin and the settings, and passes in seconds, so that a rule that requires it is met. It
answers `no` for a pull request alone (every push is judged whole), when all it changes is those files, each still a
plain file, when no program under `bee/` names one of the hive's four that it changes (a document, `*.md`, may), and when
the tasks give the common judge the options they gave (`judge_options`); for anything else, no file changed included, and
whenever it cannot tell, it answers `yes`.

What the project's own check must keep for it: the project's checkout names no `ref:` of its own, so that it holds
GitHub's merge of the pull request (`GITHUB_SHA`), with its base's commit beside it (`fetch-depth: 2`, or 0). A check
that takes the pull request's own head (`github.event.pull_request.head.sha`) is always judged whole: where that head is a
merge made by hand, what lies between it and its first parent leaves out the pull request's own earlier work. Never write
the condition on a step that reads one of those files itself, which the command sees only where a program under `bee/` writes
the file's name (never through the hive's own tool, from a list of the folder, or in a script elsewhere) (a
judge's own check that takes its goal from the tasks, a workers' check that reads the charter's figures): that step
runs each time, and so does the step that builds its image. A step the project added keeps running until the architect
writes the condition on it. A project whose README or other document no judge reads names it: `--also README.md`, once
for each file, never one of `bee/`, `.github/` or `hive/`. A project takes the step with a pin that knows the command
(the doctor says WRONG when its own is older), never before: the check of an older pin fails on it. The case met, on
31 December 2026: on four projects each new task waited three to five minutes for the whole judge, and the bees with it.

**A project that runs without a judge check, or with a copy older than the reference, adopts it.** The doctor's NOTE
`judge-check` says what the project's own lacks: no workflow that checks out `Bee-ruche/hive`, a step of more than one
command that does not begin with `set -euo pipefail`, a failure let pass, no step that compares the commit it checks
out with the caller's, no known failure, and, in a check that runs the common, the reference or the tests judge, no step
that asks whether a judge reads the change. Copy the reference, keep the project's own checks as steps written its way,
and write in it the pin, the branches and the known failure. The known failure adds files under `bee/judge/`
(`known-failure/` and `known-failure.reason`), the judge's own folder: merge them as a change of the judge ("Changing
the judge while deals run"): into the hive's branch, and on the published branch.

**One line fewer to move with a pin.** The judge check may take the hive's commit from the caller's own file as it runs,
instead of writing it a third time. Its checkout of the hive then says `ref: ${{ steps.pin.outputs.commit }}`, and this
step comes before it, right after the project's own checkout (`actions/checkout`, with no `repository:`, and no `ref:`
but the pull request's head), whose folder it reads, `project` here:

```yaml
      - name: The commit of the hive that hive.yml runs
        id: pin
        run: |
          set -euo pipefail
          runs="$(sed -n 's|^ *uses: Bee-ruche/hive/\.github/workflows/run\.yml@\([0-9a-f]\{40\}\)$|\1|p' project/.github/workflows/hive.yml)"
          [ -n "$runs" ] || { echo "::error::hive.yml names no commit of the hive"; exit 1; }
          echo "commit=$runs" >> "$GITHUB_OUTPUT"
```

The doctor reads that step line for line, since any other could give another commit than the caller's: the step's name,
its id, its variable and the words of its stop are yours, and nothing else. A `defaults:` of the file that gives more
than `shell: bash` (a folder, another shell) is not read either: the doctor then says CANNOT.

## Versions

- The common judge is versioned by tag: `judge-v4`, `judge-v5`… (the registry's `juge-v1` to `juge-v3` before; each number
  has one name; ruche-0148). `judge.json`, and a project's records after it, carry `judge.version` (an integer: 2 for
  minizBee's judge of miniz-0031, 3 for the common judge, from v1 on), `judge.common` (`judge-v5`, `common_tag()`),
  `judge.source` (`--judge-source`: the judge's code, REPO@COMMIT, when the caller names it), `judge.project` and
  `judge.plugin` (SHA-256 fingerprint of the plugin): a verdict says by which judge it was rendered.
- A project moves up a version when the hive's judge does: its plugin, harness and build script keep the contract of the
  version the hive runs.

## Version 5: the judges in English

Version 5 is version 4's judge entirely in English; what it checks does not change. Version 4's second plugin contract, in
French, is read no more, and `report.py` reads only English reports (`judge.json` is English since version 4). A project's
plugin, harness and build script use the names this text gives: the modules a plugin imports and their names, chrono's
measurement keys, the harness's list of inputs (`list`) and verification mode (`verify`), the folders the harness and the
build script are given (`/inputs`, `/outputs`; `/sources`, `/tooling`, `/output`). The image's label,
`bee-common-judge:<fingerprint>`, the fingerprint of the Dockerfile's whole text, changes with version 5's text. The
suspects' kinds are English words (above): a project that keeps their figures lists `suspects_<kind>` under them.

## Three plugins side by side

The contract was checked on two real projects (miniz, with a trial plugin giving exactly the
results of miniz-0031's judge) and on the toy; for libyaml (libyaml-0005), it is filled in as follows:

| Element | toy | miniz | libyaml (planned) |
| --- | --- | --- | --- |
| `SOURCES` | `rle.c`, `rle.h` | `miniz*.c`, `miniz*.h` | `src/*.c`, `src/*.h`, `include/yaml.h` |
| `BASE_HEADERS` | `rle.h` | `miniz*.h` | `include/yaml.h` (harness compiled with `-I/tooling/base/include`) |
| `SIDES` | `f` raw, `z` streams | `f` raw, `z` zlib streams | `f` documents (no derived data) |
| `SCENARIOS` | compression, decompression | n1, n6, n9, decompression, memory | parsing, loading, emitting, memory |
| correctness | output identical to the base, reference codec in Python | identical to the base, the host's zlib | serialized event stream and emitter output identical to the base; invalid inputs: same error, same positions |
| `PREFIXES` | `rle_` | `mz_`, `tdefl_`, `tinfl_`, `miniz_`, `MZ_` | `yaml_` |
