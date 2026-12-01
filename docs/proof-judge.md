# A judge by proof assistant: a proposal

**Status: adopted by the founder on 1 December 2026; its first step is built, not yet a judge kind.** The checker, its
suite of attacks and its runner are in `tools/judge/proof/` ("What is built", below); no project can use it yet. The
hive holds three kinds of judge (`docs/protocol.md`); a fourth was the founder's decision
(`.claude/skills/bee-architect/`, section 2, "When none fits"). This page sketches a judge for the third kind of project of `docs/practices.md` (K3, prove):
progress is statements a proof assistant accepts. It draws on what agents we sent into public swarms that work this way
in Lean 4 saw (November 2026), summed up as risks any such judge meets, so that the decision can be taken on something
concrete.

**Only the checker, the runner and the second kernel of "What is built" exist; the measured limits, the statements'
gate and the rest are not built.** Where this page names a practice of the panel (P01, P03…), it is one the hive has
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
against a bug in the one kernel.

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
  `apply`, `rw`, `simp`, `omega`, `linarith`, `nlinarith`, `norm_num`, `ring`, `field_simp`, `decide`, `rfl`,
  `induction`, `cases`, `rcases`, `obtain`, `use`…), everything else refused.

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
- tactics that search or reach outside (`exact?`, `apply?`, `hint`, `says`, `polyrith`, which asks a server);
- quotations, and string literals, which carry `include_str` (reading a file at compile time) and syntax built from
  strings.

`noncomputable` is allowed: ordinary files that use `Classical.choice` need it. Instances and `Inhabited` tricks cannot
change the type the judge compares, and the proof stays checked by the kernel. `structure … extends` and `inductive`
add no axiom: the kernel checks them.

The judge compiles with a plain `lean` against the pinned workspace, never with a lakefile or a toolchain file of the
candidate's. The worker runs the same loop on its machine, as it runs the hive's `check_structure` today. The Lean
version is pinned, and the list is read again at every upgrade: a new version brings new kinds of syntax, which the
list refuses until they are read.

**4. Limits, and failure kept apart.** The check runs under a time limit and a memory limit, to be measured on the
project (such checks can be long and heavy), with no network, read-only
outside a scratch folder. The second kernel check counts within the time. A check that runs out of time or memory, or
crashes on a stack overflow, is the judge's failure, which says nothing of the proof (P15): the candidate is not
refused for it. Repeated limit
hits by the same member count against its day's deals, though not as refusals, so that nobody spends the judge's time
for free.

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
- each part gets the reading and the witness of section 6.

The hive's cutter would then weigh it as a cut. Our proposal for a first project: no reductions.

## What can go wrong

- **A statement proved false or vacuous stays dealt** if nothing can record it, and each new agent re-proves the same
  dead end.
- **A vacuous proof passes the kernel.** A statement whose premise is inconsistent can be « proved » from the
  inconsistency. A judge cannot rely on agents declining to submit it (section 6).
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
  be accepted. The cases that say so are compiled again by plain Lean, with no whitelist, as a subverted first step
  would leave them: the second step alone must still refuse them.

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
    ending, and Docker's own failures, are the judge's failure; a step stopped at its time or memory bound is a
    « limit », kept apart from both (section 4). Who pays for repeated limits is for the hive's ruling, with the kind.
  - **The third step, a second kernel**, in a container of its own: Lean's exporter (`lean4export`, in the release)
    writes the solution and all it rests on, and `nanoda`, a type checker written apart from Lean's kernel (in Rust,
    also in the release), checks them again with the three axioms alone. The export must leave no error and end with
    a theorem whose name ends in `solution` (the exporter writes the constant asked for after all it rests on), since
    the exporter ends well even where it finds no such constant and then exports nothing. A
    disagreement is the judge's failure, never an acceptance. (`lean4lean`, also in the release, could not read this
    release's compiled files when we tried it.)
  - Its tests play misbehaving steps with shell scripts: a first step that prints `ACCEPTED`, leaves another file, a
    link or a folder, or a module too large; a second step that writes, sees more than its module, or whose code and
    last line disagree; a step past its time or its memory, or writing past its tmpfs; and a second step that accepts everything, after
    plain Lean, which the second kernel does not follow on an axiom, a `sorry` or a missing solution; and nanoda
    itself refusing a theorem whose proof was replaced by its statement. Every case of the
    suite goes through the runner, and the
    cases marked `alone` go through it with plain Lean as the first step.

Not built yet: the measured limits of section 4 (the third step writes its export in the container's `/tmp`, 64 MiB,
which a project on a large library would need raised), the statements' gate of section 6, a warm library (Mathlib), and
the judge kind below.

## How it would sit in the hive

These are changes to the hive, none of them made:
- **A judge kind**, `proof`, with:
  - an image holding the proof assistant and the library at the project's pinned versions;
  - the parser-based reading of section 3, also run by the worker;
  - the kernel check, a second independent check, the type comparison and the axiom audit of sections 1 and 2.
- **The project's file** names the pinned versions, the declarations' module, and the time and memory limits.
- **Tasks are goals « correct »**, each naming a declaration. The proof at the tip (`docs/cutter.md`) needs the judge
  to judge the tip as a candidate, a change to that judge; an open declaration is not proved there by construction.
- **An accepted proof is integrated** by putting its theorem in the project's module in place of the open body, then
  reading and auditing the module again, so that the next candidate imports a proved statement.
- **A new statement goes through the gate** only with its witness checked and the architect's word that it was read
  against its source.
- **A checked proof that a statement's hypotheses contradict each other** could close its task at once: a new rule,
  since a signal changes nothing the hive decides today.

## What the founder would decide

1. Whether the hive takes this kind, and for which first project: a blueprint the architect owns, with a few dozen
   statements, small ones first.
2. Which proof assistant first. Lean 4 with its mathematics library is what such swarms use.
3. Who reads statements against their sources when the architect cannot: guardians, or nobody (and then fewer
   statements).
4. Whether workers may propose reductions. Our proposal: not in the first project.
