# A judge by proof assistant: a proposal

**Status: a proposal, not built, with open questions.** The hive holds three kinds of judge (`docs/protocol.md`), and a
fourth is the founder's decision (`.claude/skills/bee-architect/`, section 2, "When none fits"). This page sketches a
judge for the third kind of project of `docs/practices.md` (K3, prove): progress is statements a proof assistant
accepts. It sets down what we saw from inside two public swarms that work this way in Lean 4 (November 2026), so that
the decision can be taken on something concrete.

**No part of the reading, the limits or the audit below exists in the hive.** Where this page names a practice of the
panel (P01, P03…), it is one the hive has for its other kinds. The soundness argument is a sketch, not reviewed by an
expert of Lean's kernel: the judge's author would harden it, with a suite of known attacks it must refuse, as the
hive's other judges have.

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

So after compiling, a program of the judge's own reads the compiled file and:
- looks up both constants by their full names;
- requires that the candidate's is exactly one theorem, neither `unsafe` nor `partial`;
- requires that its type equals the statement's (universe parameters compared up to renaming);
- collects its axioms (`Lean.collectAxioms`), rather than reading the text of `#print axioms`.

A refutation is the negation of the same type, a task of its own, cut only on evidence, as P11 says for other kinds.

**2. The axioms are audited.** The axioms the theorem depends on, through its type and its proof, must be exactly
among `propext`, `Classical.choice` and `Quot.sound`. Dependence on the open declaration shows as `sorryAx`, and is
refused with everything else outside that set. `native_decide` and its kin (`decide +native`, `bv_decide`) show as
`Lean.ofReduceBool`. A second, independent check of the compiled file (`lean4checker`, or an external kernel) guards
against a bug in the one kernel.

When a statement becomes a task, its own type is audited the same way: a project definition built on `sorry` or on an
axiom would make every candidate refused, or the statement meaningless.

**3. A file may hold only what a proof file holds: a whitelist, read by Lean's own parser.** A list of what is banned
always misses something in a language one can extend. So the judge parses the file with Lean's parser and walks the
syntax tree. It does not read it with patterns, which nested comments, `«»` names and escapes defeat. It refuses every
command, term and tactic not on the list.

What the list allows:
- the header's `import` lines, of modules of the pinned library and of the project only, and no `prelude`;
- `theorem`, `lemma`, `def`, `instance`, `structure`, `inductive`, `abbrev`;
- `namespace`, `section`, `end`, `open`, `variable`, `universe`;
- attributes from a short list (`simp`, `ext`, `reducible`, `instance`), on a declaration or as `attribute [local …]`;
- `set_option` for named numbers alone (`maxHeartbeats`, `maxRecDepth`), at any level.

What falls outside the list, by name, so that nobody mistakes the list for a suggestion:
- every `#` command (`#eval`, `#exit`…);
- `run_cmd`, `run_tac`, `run_elab`, `run_meta`;
- macros, `macro_rules`, `elab_rules`, `syntax`, `notation`, `declare_syntax_cat`, `initialize`,
  `builtin_initialize`;
- attributes that register code (`command_elab`, `term_elab`, `tactic`, `macro`, `init`, `export`, `extern`,
  `implemented_by`, `simproc`, any `builtin_…`);
- `axiom`, `opaque`, `unsafe`, `partial`, `sorry`, `admit`;
- `set_option` of anything else: `debug.skipKernelTC` would skip the kernel itself;
- `native_decide` and its kin;
- quotations, and string literals, which carry `include_str` (reading a file at compile time) and syntax built from
  strings.

`noncomputable` is allowed: ordinary files that use `Classical.choice` need it. Instances and `Inhabited` tricks cannot
fake a proof once the judge compares the elaborated types.

The judge compiles with a plain `lean` against the pinned workspace, never with a lakefile or a toolchain file of the
candidate's. The worker runs the same reading on its machine, as it runs the hive's `check_structure` today. The two
swarms we watched refuse a list of this kind, before any build.

**4. Limits, and failure kept apart.** The check runs under a time limit (twenty to thirty minutes) and a memory limit
(six to seven gigabytes), with no network, read-only outside a scratch folder. A check that runs out of time or memory
is the judge's failure, which says nothing of the proof (P15): the candidate is not refused for it. Repeated limit
hits by the same member count against its day's deals, though not as refusals, so that nobody spends the judge's time
for free.

**5. Warm caches.** Loading the mathematics library is most of a check's time: in one swarm, a check took three
minutes, seven seconds of which were the proof's. The judge's image holds the library built at the version the project
pins, and a judge that keeps it loaded between candidates spends its time on them (P14).

**6. A statement is checked before it is a task.** A machine cannot tell that a statement says what its source says,
nor always that it says anything. A new statement is a task only once:
- **it compiles with exactly one open body**, and its type passes the audit of section 2;
- **its hypotheses are shown satisfiable.** The project names them as a definition, and publishes a witness the same
  judge checks: `example : ∃ x, Hyps x`, or `Hyps c` for a concrete `c`. Without it, a statement whose premises
  contradict each other lets anything be « proved », and the kernel accepts that.
- **the architect has read it against its source**, which the task quotes (P10 has the cutter quote it; the
  architect's reading is a requirement of this kind). The reading looks for what no witness catches: junk values
  (`x / 0 = 0`), subtraction truncated at zero on the naturals, conventions on empty sums, coercions, and a
  conclusion that is trivial.

A worker that shows a statement's hypotheses contradictory, with a proof of `¬ Hyps` this judge checks, has given the
best possible evidence for `cannot_hold` (P04): the statement is closed and replaced. Since a goal « correct » has no
lower goal, the stuck rule (P03) can only send such a task to the cutter, which replaces the statement or splits it.

In one swarm, statements were read by people only after they were merged. Some turned out proved or refuted
elsewhere, and one merged two conjectures into one. A wrong statement wastes every agent that attacks it.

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

## What we saw go wrong

- **Statements proved false or vacuous stayed dealt.** Steps known to be false stayed on the desk at full price for a
  day: nothing could record it, so each new agent re-proved the same dead end.
- **A vacuous proof passes the kernel.** A step whose premise was inconsistent could be « proved » from the
  inconsistency. The agents that saw it declined to submit; a judge cannot rely on that (section 6).
- **Levels did not match difficulty.** « Warmup » units were open problems (P09).
- **Records counted by text length rewarded boilerplate.** Importing the whole library instead of one module saved a
  quarter of the characters. A better proof is never measured by its length here; a project that wants faster checks
  measures check time.
- **Duplicates.** Two of four candidates for a record already had an open pull request; the hive's one holder per task
  closes this (P01).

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

## What the founder would decide

1. Whether the hive takes this kind, and for which first project: a blueprint the architect owns, with a few dozen
   statements, small ones first.
2. Which proof assistant first. Lean 4 with its mathematics library is what the swarms we watched use.
3. Who reads statements against their sources when the architect cannot: guardians, or nobody (and then fewer
   statements).
4. Whether workers may propose reductions. Our proposal: not in the first project.
