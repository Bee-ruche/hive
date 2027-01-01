# A judge by proof assistant: a proposal

**Status: adopted by the founder on 1 December 2026; the hive's fourth judge kind, `proof`, since that day.** The
checker, its suite of attacks and its runner are in `tools/judge/proof/`, the kind in `tools/judge/proof.py`, tried on
its toy project (`tools/judge/proof_toy/`) alone and through the hive's own judging ("What is built", "How it sits in
the hive", below). It has judged no project on a hosted runner yet. A fourth kind was the founder's decision
(`.claude/skills/bee-architect/`, section 2). This page describes a judge for the third kind of project of
`docs/practices.md` (K3, prove): progress is statements a proof assistant accepts. It draws on what agents we sent into
public swarms that work this way in Lean 4 saw (November 2026), summed up as risks any such judge meets.

**The checker, the runner, the second kernel, the judge kind and the statements' gate of "What is built" exist; the
measured limits, reductions and the rest are not built.** Where this page names a practice of the panel (P01, P03…), it is one the hive has
for its other kinds. The soundness argument
is a sketch, not reviewed by an expert of Lean's kernel: the judge's author hardens it with a suite of known attacks it
must refuse, as the hive's other judges have.

## What the judge decides

A candidate is one file that proves one statement the project published. The judge accepts it when the proof
assistant's kernel checks it and three things hold:
- **its theorem's type is the published statement's type**, compared by the judge;
- **the proof rests on no assumption** beyond the system's standard axioms;
- **the file holds only what a proof file may hold**, so that it cannot run code while it compiles nor change how it
  is checked.

The answer is yes or no, with no figure. The tasks' goals are « correct », the word the `reference` kind uses; the
`reference` kind itself cannot host this judge (it runs drivers on drawn cases, not a kernel).

## The shape

**1. The judge compares the types.** A task names a declaration of the project whose body is left open (`sorry`), say
`Project.statement`. The candidate declares a theorem named from the task, `Project.statement.solution`, at the root
of the namespaces (`_root_.`), and may write its type as `type_of% @Project.statement`. That is a convenience for the
worker, not the check: names resolve in the candidate's own scope, and a declaration of its own, an `open` or a
`variable` could make the written type another one.

So a program of the judge's own, in the environment the compilation built:
- looks up both constants by their full names in the environment (`env.find?`), never through name resolution, an
  `open` or an alias;
- requires that the statement is a theorem whose type is a proposition (a `def … : Prop` would make the comparison
  empty), and that the candidate's is exactly one theorem, neither `unsafe` nor `partial` nor `private`;
- requires that the two types are the same term up to binder names and annotations (`Expr.eqv` after removing
  metadata), never by unfolding (`isDefEq` would accept a changed statement). Instance arguments, hypotheses a
  `variable` adds and implicit arguments are all part of the elaborated type, so a change to any of them is a
  difference. Universe parameters must be as many, compared by position, with levels compared by `Level.isEquiv`;
- collects its axioms (`Lean.collectAxioms`), rather than reading the text of `#print axioms`.

The environment is built from the project's modules as they are at the judged tip, already compiled. The candidate is
exactly one file, whose module name collides with no imported module, and its imports resolve to the tip's compiled
modules, never to files the candidate brings. The compilation must end with no error at all: an elaboration error
inserts `sorryAx`, which the audit would catch, but the file is refused before that.

A refutation is the negation of the same type, a task of its own, cut only on evidence, as P11 says for other kinds.

**2. The axioms are audited.** The axioms the theorem depends on, through its type and its proof, must be exactly
among `propext`, `Classical.choice` and `Quot.sound`. Dependence on the open declaration shows as `sorryAx`, and is
refused with everything else outside that set. `native_decide` and its kin (`decide +native`, `bv_decide`) show as
`Lean.ofReduceBool`. A second, independent check of the compiled file (`lean4checker`, or an external kernel) guards
against a bug in the one kernel. (Built, "What is built": that second kernel re-checks that the solution type-checks; the
comparison with the statement's type and the audit of the axioms stay Lean's own kernel's, in the second step.)

When a statement becomes a task, its own type is audited the same way: a project definition built on `sorry` or on an
axiom would make every candidate refused, or the statement meaningless.

**3. A file may hold only what a proof file holds: a whitelist, read by Lean's own parser, inside the compilation.**
A list of what is banned always misses something in a language one can extend. So the judge refuses every command,
term and tactic whose kind of syntax node is not on the list. It does not read the file with patterns, which nested
comments, `«»` names and escapes defeat.

The reading runs inside the real compilation loop: each command is parsed, checked against the list, and only then
elaborated, in the same environment. A reading done apart, before compiling, can parse differently: what a command
parses to depends on syntax that imports and earlier `open` commands bring.

What the list allows:
- the header's `import` lines, of modules of the pinned library and of the project only, and no `prelude`;
- `theorem`, `lemma`, `def`, `instance`, `structure`, `inductive`, `abbrev`, `class`;
- among a declaration's modifiers, `noncomputable` and `protected` only;
- `namespace`, `section`, `end`, `open` (with no renaming or hiding), `variable`, `universe`;
- attributes from a short list (`simp`, `ext`, `reducible`, `instance`), on a declaration or as `attribute [local …]`;
- `deriving` of `DecidableEq`, `Inhabited`, `Nonempty`, `Fintype`, `Ord`, `Repr` alone: their handlers are Lean's own
  code, not the candidate's;
- `set_option` for named numbers alone, with a ceiling (`maxHeartbeats` at most a million, `maxRecDepth` at most ten
  thousand), at any level;
- in proofs and terms, a named list of kinds (`by`, `fun`, `show`, `have`, `calc`, `exact`, `refine`, `intro`,
  `apply`, `rw`, `simp`, `omega`, `decide`, `rfl`, `induction`, `cases`, `rcases`, `obtain`, `·`, `case`, `next`,
  `by_cases`, and the shorthand `simpa`, `rintro`, `left`, `right`, `rwa`, `congr`, `funext`, `match`, `nomatch`, `▸`,
  and `grind`…), everything else refused. Each name of the list is one Lean really gives: the suite fails on a name no
  accepted case produces (proofBee, the first real project, found constructs the list meant to allow refused for want
  of that check: the focusing dot, `calc`, `next`, `by_cases`, doc comments, sections).

What falls outside the list, by name, so that nobody mistakes the list for a suggestion:
- every `#` command (`#eval`, `#exit`…);
- `run_cmd`, `run_tac`, `run_elab`, `run_meta`;
- macros, `macro_rules`, `elab_rules`, `syntax`, `notation`, `declare_syntax_cat`, `initialize`,
  `builtin_initialize`;
- attributes that register code (`command_elab`, `term_elab`, `tactic`, `macro`, `init`, `export`, `extern`,
  `implemented_by`, `simproc`, any `builtin_…`);
- `axiom`, `opaque`, `unsafe`, `partial`, `sorry`, `admit`;
- `set_option` of anything else: `debug.skipKernelTC` would skip the kernel itself;
- `native_decide` and its kin, and any name ending in `reduceBool`, `reduceNat`, `ofReduceBool` or `trustCompiler`:
  written as a term, they make the kernel run the candidate's compiled code while it checks, before the audit could
  refuse it (`decide +kernel` stays allowed: the kernel evaluates terms, not compiled code);
- `export`, `deriving instance`, the modifiers `partial`, `unsafe`, `private`, `nonrec`, and the attributes
  `csimp`, `implemented_by`, `extern`, `export`;
- tactics that search or reach outside (`exact?`, `apply?`, `hint`, `says`, `polyrith`, which asks a server), and
  `grind?` and `grind =>`, its suggestion and its interactive mode;
- a section marked `meta` or `public`, or with attributes: `noncomputable section` alone;
- quotations, and string literals, which carry `include_str` (reading a file at compile time) and syntax built from
  strings.

`noncomputable` is allowed: ordinary files that use `Classical.choice` need it. Instances and `Inhabited` tricks cannot
change the type the judge compares, and the proof stays checked by the kernel. `structure … extends` and `inductive`
add no axiom: the kernel checks them.

The judge compiles with a plain `lean` against the pinned workspace, never with a lakefile or a toolchain file of the
candidate's. The worker runs the same loop on its machine, as it runs the hive's `check_structure` today (built: a
proof project with no sandbox of its own gets the hive's proof checker, the judge's image built from the hive at the
commit the project's run uses, and the CHECK line `sh /hive/proof-check.sh <statement>`, which runs the three steps
there: `tools/hive/proof_check.sh`, `docs/local.md`; a cloud session runs the same check with no image built,
`tools/hive/proof-checker.sh`, `docs/cloud.md`). The Lean
version is pinned, and the list is read again at every upgrade: a new version brings new kinds of syntax, which the
list refuses until they are read.

**4. Limits, and failure kept apart.** The check runs under a time limit and a memory limit, to be measured on the
project (such checks can be long and heavy), with no network, read-only
outside a scratch folder. The second kernel check counts within the time. A candidate's check that runs out of time or
memory, whose stack overflows, or whose compiled module or export is over its bound, is refused: the candidate's proof
exceeds the judge's bounds. A step stopped at its time bound is first run once more (one step of a judgement at most, which the
kind's budget counts): the load of a busy machine can stop an honest proof near its bound once, and only a second stop
refuses it; memory, a stack overflow and the module's or the export's size are the file's own, refused at once. Taking such a check for the judge's failure (P15: it says nothing of whether a proof exists) would
leave it to the candidate's own file whether it is judged at all. The bounds are the project's, published in its manifest and measured on the run's machine
(`hive.py measure`), and the kind's canary shows, at each question about the tip, that this machine runs every step
within them: a proof that does not fit them is the candidate's doing, as a unit past its time is in the reference kind.
The workspace, the project's statements and the canary stay the judge's own: a limit there is a failure to judge. Any
other crash of a step stays the judge's failure too: a defect of the registry's programs is no candidate's doing.

**5. Warm caches.** Loading the mathematics library is most of a check's time: the proof itself takes a few
seconds. The judge's image holds the library built at the version the project
pins, and a judge that keeps it loaded between candidates spends its time on them (P14).

**6. A statement is checked before it is a task.** A machine cannot tell that a statement says what its source says,
nor always that it says anything. A new statement is a task only once:
- **it compiles with exactly one open body**, and its type passes the audit of section 2;
- **its hypotheses are shown satisfiable.** Every statement has the shape « for all these, `Hyps` of them implies the
  conclusion », with `Hyps` a constant of the project. From that shape the judge derives, mechanically, the type a
  witness must have, « there exist these such that `Hyps` of them », and the project publishes a witness in a module
  of its own (the statement's module holds a `sorry` the reading refuses). The same judge checks it. A witness about
  another constant does not count, and a statement with no hypotheses needs none. Without a witness, a statement whose
  premises contradict each other lets anything be « proved », and the kernel accepts that. A witness made of
  degenerate values still passes: that is for the architect's reading.
  (Built, "What is built": the statements' gate, which derives the witness's type from the statement's binders, as
  said there, rather than from a constant `Hyps`. What it does not catch:
  - a statement whose hypotheses contradict each other and that has no witness: a NOTE, and the gate's code is 0;
    a witness is not required;
  - a premise written in the conclusion, as an arrow (`P → Q`) or a bounded quantifier (`∀ x ∈ s, …`): it is the
    conclusion's, and no witness is asked of it. A statement written `∀ n, False → n = 0` passes with no witness;
  - a statement trivially true, or one that says less than its source: that stays the architect's reading.
  An instance binder whose type is a proposition (`[Fact p]`, named or not) is a hypothesis like a named one.)
- **the architect has read it against its source**, which the task quotes (P10 has the cutter quote it; the
  architect's reading is a requirement of this kind). The reading looks for what no witness catches: junk values
  (`x / 0 = 0`), subtraction truncated at zero on the naturals, conventions on empty sums, coercions, and a
  conclusion that is trivial.

A worker that shows a statement's hypotheses contradictory, with a proof this judge checks of their negation (whose
type the judge derives from the statement as for the witness), has given strong evidence for `cannot_hold` (P04), and
the task goes to the cutter. Closing a task at once on such a proof would be a new rule (below). Since a goal
« correct » has no lower goal, the stuck rule (P03) can only send such a task to the cutter, which replaces the
statement or splits it.

A statement read by people only after it is merged may turn out wrong, or say more or less than its source.
A wrong statement wastes every agent that attacks it.

**7. A blueprint as the map.** Statements form a graph: each lemma names the lemmas it uses (`needs`), as P19 does for
other kinds, and a task is open once those are proved. Progress is the share of the architect's root statements
proved, not of all statements: parts added later would raise or dilute the share without moving the roots.

**Reductions**, two to four smaller statements and a checked proof that they imply the target, are where gaming lies:
- false parts make the implication true for nothing;
- parts that restate the target, or a pair that implies each other, move nothing;
- new definitions can make a part a tautology;
- a split into cases can hide a target as hard as before.

A reduction would pass only gates of its own:
- its parts use only constants of the library and of the project, no new definition;
- no part names the target;
- no part is closed, nor refuted, by a fixed cheap battery (`decide`, `simp`, `omega`, `trivial`);
- each part is smaller than the target by a measure on its elaborated term;
- each part gets the reading and the witness of point 6.

The hive's cutter would then weigh it as a cut. Our proposal for a first project: no reductions.

## What can go wrong

- **A statement proved false or vacuous stays dealt** if nothing can record it, and each new agent re-proves the same
  dead end.
- **A vacuous proof passes the kernel.** A statement whose premise is inconsistent can be « proved » from the
  inconsistency. A judge cannot rely on agents declining to submit it (point 6).
- **Levels can miss difficulty.** A level drawn from a statement's place, not from outcomes, can misjudge how hard
  it is (P09).
- **A record counted by text length rewards padding.**
  A better proof is never measured by its length here; a project that wants faster checks measures check time.
- **Duplicates.** Without one holder per task, several agents race on the same record; the hive's one holder per task
  closes this (P01).

## What is built

`tools/judge/proof/`, run by the CI job « The proof judge's checker »:
- **The image** (`Dockerfile`): Lean 4.36.0, the release's archive held to its SHA-256, on the common judge's pinned
  base. Building it is the only step with network.
- **The first step** (`checker/Compile.lean`, the program `bee_compile`): the candidate's file compiled command by
  command. Each command's syntax is read, in that same loop and environment, against `allowed-kinds.txt` before it is
  elaborated. Attributes, `set_option` (two options, each with a ceiling, never 0) and `deriving` have short lists of
  their own. A tactic's configuration may only switch an option on or off (`+arith`, `-zeta`): a value written there
  (`(config := …)`) would be evaluated as compiled code while the file compiles. Names that run code, reach the
  system or make the kernel run compiled code are refused. Only the project's modules may be imported (and `Init`), with no mark
  (`all`, `public`, `meta`). Any error refuses the candidate. The step writes the candidate's compiled module; it gives
  no verdict.
- **The second step** (`checker/Verify.lean`, the program `bee_verify`), in a process of its own, gives the verdict:
  - it never imports the candidate's module, whose precomputed data its own code wrote;
  - it imports the project's modules, and reads the candidate's constants from the compiled file as data;
  - before the kernel sees them, it refuses an axiom, a name the project holds, and any constant that names one making
    the kernel run compiled code (or `sorryAx`); an unsafe constant, the compiler's alone (deriving makes such
    helpers), is left out, and the kernel refuses any safe constant that would use it;
  - it has the kernel check each constant again there (`replay`), and reads the solution from what the kernel checked;
  - it finds `<statement>.solution`, a theorem, and compares its type with the statement's: term for term
    (`Expr.eqv`), each binder's annotation too (an argument made implicit is another statement), the universe
    parameters as many;
  - it walks the solution's axioms through the candidate's own bodies, and takes `propext`, `Classical.choice` and
    `Quot.sound` alone.
- **The suite** (`suite/`, `suite.sh`, on the toy `toy/Toy/Statements.lean`): honest proofs that must be accepted, and
  attacks that must each be refused for their own reason. Among the attacks: `#eval`, `run_cmd`, macros, `notation`,
  `elab`, `axiom`, `sorry`, `native_decide` and `decide +native`, `Lean.ofReduceBool`, `set_option debug.skipKernelTC`,
  `maxHeartbeats 0`, `implemented_by`, `@[init]`, `prelude`, other imports, strings, `unsafe`, `partial`, `private`,
  `opaque`, `export`, `open … renaming`, `exact?`, `#exit`, tactic configurations with values, `unsafeBaseIO`,
  `import all`, `maxHeartbeats` past its ceiling, a weaker statement, an added hypothesis, an argument made implicit,
  local instances that change what `+` means, another universe, a name holding a line break. Honest files with
  structures, inductive types, `deriving`, `@[simp]`, recursive definitions and a `set_option` within its ceiling must
  be accepted, and a corpus (`ok_corpus.lean`, `ok_widened.lean`, `ok_grind.lean`) holds between them every kind of
  the list, which `suite.sh` checks with `bee_compile --kinds`. The cases that say so are compiled again by plain
  Lean, with no whitelist, as a subverted first step would leave them: the second step alone must still refuse them.

- **The runner** (`run.py`, tested by `test_run.py` in the same CI job) runs the two programs, each in a fresh
  container of the image, with the common judge's launcher: no network, a read-only system, no capability, user 65534,
  bounds of time, memory and processes.
  - The judge's workspace (the two programs, the list of kinds, the project's compiled modules: `workspace.sh` builds
    the toy's) is mounted read-only in both. The candidate's module name is the runner's, `Candidate`, and no project
    module may take it.
  - The first step writes in a tmpfs of its own, bounded in size and in files, mounted on the host and unmounted after
    (as the common judge's executions): nothing it writes reaches the host's disk or outlives the judgement. The
    candidate's file is read only if it is a regular file, through no link, under a bound of size; a link, a folder
    or a special file is refused.
  - Only the first step's one compiled file crosses, a regular file under a bound of size, into a read-only folder
    holding it alone; anything else the first step left is the judge's failure.
  - The verdict comes from the second step: refused on its exit code 1 with a last line `REFUSED`; on its exit code 0
    with a last line `ACCEPTED`, a third step must agree before the candidate is accepted. What the first step prints
    counts only when it refuses. Any other
    ending, and Docker's own failures, are the judge's failure; a step stopped at its time or memory bound (the
    memory: Docker's record of the container, or, since that record was once seen missing, the step's control group's
    own count of it, « oom » in its `memory.events`, which the judge's shell, the container's first process, reads once
    the step has ended: `run.WATCH`; that count is only as strong as the host's ptrace policy, `kernel.yama.ptrace_scope`
    1 or more as on Ubuntu's runners, under which a step's process, of the same user, cannot trace that shell, its
    ancestor; Docker's own record still counts either way), or whose
    stack overflowed (Lean's or Rust's own words for it), or a compiled module over its bound (written whole, or stopped by
    the full tmpfs it is written in), is a « limit », kept apart from both by the runner, which cannot tell a candidate
    from the canary: the kind refuses a candidate for it, and takes the canary's for the machine's (section 4). A step
    stopped at its time bound is run once more first, one step per judgement at most, and is a limit only if stopped there
    again (« twice » in the reason).
  - **The third step, a second kernel**, in a container of its own: Lean's exporter (`lean4export`, in the release)
    writes the solution and all it rests on, and `nanoda`, a type checker written apart from Lean's kernel (in Rust,
    also in the release), checks again that they type-check. It is no audit of the statement: it compares no type with
    the statement's, and runs with the three axioms listed but `unpermitted_axiom_hard_error` false. The guarantees on
    the statement's type and on the axioms are the second step's (Lean's own kernel, `Verify.lean`); this step guards
    against a bug in that kernel's type checking. (In the runner's tests nanoda also refuses an export that holds an
    axiom or a `sorry`, by an error of its own; the judge does not rely on it.) The export must leave no error and end with
    a theorem whose name ends in `solution` (the exporter writes the constant asked for after all it rests on), since
    the exporter ends well even where it finds no such constant and then exports nothing. The export is written in a
    memory file system of its own, mounted on the host as the first step's is, of 192 MiB and a mebibyte more
    (`run.EXPORT_MAX`, below the 256 MiB any container may write in a file; its pages count in the step's memory): an
    export over 192 MiB, written whole or stopped by that full file system, is a « limit » whatever the step then said,
    never the judge's failure. A
    disagreement is the judge's failure, never an acceptance. (`lean4lean`, also in the release, could not read this
    release's compiled files when we tried it.)
  - Its tests play misbehaving steps with shell scripts: a first step that prints `ACCEPTED`, leaves another file, a
    link or a folder, or a module too large; a second step that writes, sees more than its module, or whose code and
    last line disagree; a step past its time or its memory, or writing past its tmpfs; and a second step that accepts everything, after
    plain Lean, which the second kernel does not follow on an axiom, a `sorry` or a missing solution; and nanoda
    itself refusing a theorem whose proof was replaced by its statement. Every case of the
    suite goes through the runner, and the
    cases marked `alone` go through it with plain Lean as the first step.
- **The statements' gate** (`proof.py --statements-gate`, its Lean program `gate/Gate.lean`, tested by
  `tools/judge/test_proof.py`), point 6's first two points, in the kind's image without network: the project's
  statements compiled, its witnesses (`bee/proof/Witnesses.lean`, the module `Witnesses`, theorems
  `Witnesses.<statement>`) compiled where it holds them, then one line for each statement of the manifest:
  - WRONG where the statement is no theorem of the module, its type is no proposition, its type rests on an axiom
    beyond the standard three (a definition built on `sorry` or on an axiom), or its body is not left open (it does not
    rest on `sorryAx`: a task for it would be done already);
  - with hypotheses, its witness's type is derived from the statement alone: its binders up to its last hypothesis,
    each data binder (and each hypothesis a later binder names) made `∃`, each other hypothesis `∧`, in their order.
    A hypothesis is a binder whose type is a proposition and whose name is the author's own, as `(h : P)` writes one,
    or an instance binder whose type is a proposition, named or not;
    a premise written in the conclusion (`P → Q`, `∀ x ∈ s, …`) gets a name of Lean's making and stays the
    conclusion's. The witness must be a theorem of that type (up to definitional equality: a proof of the one is a
    proof of the other), with the statement's universe parameters, resting on the standard axioms alone: WRONG
    otherwise, and a NOTE where there is none (its hypotheses are not shown satisfiable, and the architect's reading
    stands for them, as the founder chose for the first project);
  - OK otherwise.
  Exit code 0 when no line says WRONG, 1 when one does or the statements or the witnesses do not compile, 2 when the
  gate could not run. `hive.py measure` runs it first; the architect's private check (`tools/hive/private-proofs.sh`) runs its
  program on a commit that brings statements, witnesses or a manifest over the published branch; a project's own check can
  run it on a pull request. Its axioms
  are read as Lean's `collectAxioms` reads them, from what each module's compilation recorded: the gate guards against
  the architect's mistakes, not against a statements file written to fool it. It is not run by the hive's run: a task
  is still cut on the architect's reading.
- **The judge kind** (`tools/judge/proof.py`, tested by `tools/judge/test_proof.py` on the toy `tools/judge/proof_toy/`,
  in the same CI job): what the hive's judging step calls, as it calls the other kinds (below, "How it sits in the
  hive").
  - The image is `Dockerfile`'s, named after the digest of the files it is built from, and now holds the two programs
    and the list of kinds, built there once (`/opt/bee`): no judgement builds them.
  - One judgement takes the tip's side first. The manifest, the task's one file and the statement it names, the time
    the bounds need against the judgement's; for a candidate, its tree the tip's everywhere but at that file
    (`reference.only_the_unit_differs`), and the file's bytes read once, through no link. Then, in a memory file
    system of its own, the workspace: the two programs and the list copied from the image, and the kind's canary
    statement compiled (`proof/canary/`); a failure there is the machine's. Then the project's statements, compiled
    from the tip's tree, never the candidate's, and the statement the task names found there as a theorem, written as
    a candidate writes it: a failure there is on the tip's side (`"fault": "tip"`), before anything of the
    candidate's runs. The workspace is then closed to every writer (remounted read-only), and the judgement's folder is
    the judge's alone (mode 0700: Docker's daemon, root, mounts from it). Last the runner, on the candidate's file.
  - Accepted is 0, refused 1. A candidate's step stopped at one of the judge's bounds (a « limit » of the runner) is a
    refusal (1), as section 4 says: the candidate's proof exceeds the judge's bounds. The runner's own failures are 2.
  - The tip against itself compiles the project's statements, finds the task's, and judges the canary's proof
    (`proof/canary/Solution.lean`) through every container a candidate's judgement takes: a machine that cannot mount,
    or run the three steps, says so before any candidate is charged.
  - Its tests judge the toy's honest proofs, and refuse: the stub left as it is, the open statement cited as its own
    proof, another open statement cited, a weaker statement, an argument made implicit, a second file changed, the
    statements changed, the file removed, a folder in its place. A task the judge cannot take (a statement the manifest
    does not list, two files) is a failure to judge; statements that do not compile, a statement the module does not
    hold, one that is no theorem, are the tip's fault, for a candidate and for the tip itself. The tip judged as a
    candidate fails while its file is a stub, and passes once the proof is there, through the hive's own judging on a
    real repository.

## How it sits in the hive

- **A judge kind**, `proof` (`judge.kind`), with the other four in `tools/hive/hive.py` (`JUDGES`, `JUDGE_IMAGES`,
  `JUDGE_MODULES`, `JUDGE_MOUNTS`, `TIP_KINDS`), its image made at the judging job's image step (`hive.py image`,
  `proof.py --image-only`), as for every kind: the reusable run workflow does not change.
- **What a project holds**, at the tip of the branch the hive writes, under paths no candidate may change: a manifest
  `bee/proof/project.json`, exactly `{"lean": "4.36.0", "statements": [...], "seconds": ..., "memory_mb": ...}` (the
  Lean release the image holds; the statements' names, lower-case letters, digits and underscores, a letter first;
  each step's time bound, 10 to 600 s, and memory bound, 512 to 8192 MB); and its statements, one Lean module,
  `bee/proof/Statements.lean` (the module `Statements`), on Lean's own library alone (the image holds no Mathlib),
  each statement a theorem `Statements.<name>` whose body is left open (`sorry`). It holds a folder `Proofs`, with a
  stub `Proofs/<name>.lean` for each statement, which the judge refuses (a `sorry`): the tip then fails each task,
  which the judge can be asked (below).
- **A task is a goal « correct »** whose one file is `Proofs/<name>.lean`, for a statement the manifest lists. The
  candidate replaces the stub with a proof of `Statements.<name>` by the runner's contract: `theorem
  _root_.Statements.<name>.solution : type_of% @Statements.<name> := …`, importing `Statements` alone. A proof file
  imports no other proof in this first version: nothing a later candidate writes rests on an earlier one.
- **An accepted proof is integrated** as any candidate is: its file replaces the stub. The statements stay as they
  are, their bodies open: the next candidate imports the statements alone, never a proof.
- **The proof at the tip** (`docs/cutter.md`): a planned task whose file at the tip is still its stub is shown to fail
  by reading it, and published at the next cut: keep the stub's form (`import Statements`, then the theorem of the
  contract above with `sorry` for its body, and lines of comment if any). For any other file, the tip judged as a
  candidate for the task, its own file of the
  task judged as a candidate's is: one the judge refuses, « failing »; a proof, « passing ». An answer records the kind's own call
  and every file of `tools/judge/proof/` beside the protocol's other judge programs (`judge_identity`), and holds
  across the commits that change only other tasks' files, for the reason `docs/cutter.md` gives.
- **The doctor and the measure** read the manifest as the kind does; the doctor holds each open task to one statement's
  proof file, notes a statement whose proof file the tip does not hold, and holds the witnesses to a plain file (it
  runs no file of the project: their gate is the measure's). The measure runs the statements' gate, judges the tip
  against itself (the canary through every step), then the project's own proofs as candidates (a `--proofs` folder of
  the architect's, and the tip's proof files that are no stubs). The kind's report says the seconds each step took
  (its own two, and the runner's three), which no verdict depends on: the measure says the longest beside the
  manifest's `seconds`, and proposes a bound from the project's own steps. It measures no memory of a step, and says
  the manifest's `memory_mb` beside the memory of the machine it runs on.

## Not built yet

- The measured limits of section 4: each step's bounds are the manifest's, and the third step's export has a fixed bound
  (192 MiB, `run.EXPORT_MAX`), not the manifest's. A limit hit by a candidate is its refusal (section 4).
- Bounds that fit the run's machine: the canary passes on any machine, so a manifest whose `memory_mb` or `seconds` the
  machine that judges cannot give (the hosted runner of the project's run) stops honest proofs at a limit, and each
  is refused. `hive.py measure` says `memory_mb` beside the memory of the machine it runs on (NOTE
  memory) and the seconds of each step of the canary and of the project's proofs on that machine; the architect keeps
  the bounds within the run's machine.
- The statements' gate in the run: `hive.py measure` and a project's own check run it, but a task is cut on the
  architect's reading, and no run stops a statement the gate refuses. A witness is not required: a statement with
  hypotheses and none is a NOTE.
- A warm library (Mathlib) and its versions in the manifest: the first project uses Lean's own library alone.
- The blueprint of section 7: a proof that imports other proofs, reductions, progress over root statements.
- A checked proof that a statement's hypotheses contradict each other closing its task: a new rule.

## What the founder decided

On 1 December 2026, for the first project (`docs/decisions.md`): a new pilot, proofBee, with 10 to 20 elementary
statements (lists, naturals, divisibility) from a known public source, small ones first; Lean 4 alone, no Mathlib;
statements read against their source by the project's architect, with no guardians; workers propose no reductions (no
new statements).
