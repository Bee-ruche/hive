# A judge by proof assistant: a proposal

**Status: a proposal, not built, with open questions.** The hive holds three kinds of judge (`docs/protocol.md`), and a
fourth is the founder's decision (`.claude/skills/bee-architect/`, section 2, "When none fits"). This page sketches a
judge for the third kind of project of `docs/practices.md` (K3, prove): progress is statements a proof assistant
accepts. It sets down what we saw from inside two public swarms that work this way in Lean 4 (November 2026), so
that the decision can be taken on something concrete. Nothing here changes what the hive does today; the section
"How it would sit in the hive" lists changes, none of them made.

## What the judge decides

A candidate is one file that proves one statement the project published. The judge accepts it when the proof
assistant's kernel checks it and three things hold:
- **the statement is the published one, byte for byte**;
- **the proof rests on no assumption** beyond the system's standard axioms;
- **the file stays within what a proof file may hold**, so that it cannot run code while it compiles.

That is a yes-or-no answer, with no figure: tasks are goals « correct », as in the `reference` kind.

## The shape

**1. The statement is pinned, not restated.** A task names a declaration of the project, whose body is left open
(`sorry`). The candidate must prove exactly its type. In Lean, a candidate writes
`theorem solution : type_of% @Project.statement := by …`, so that the type is taken from the declaration itself, not
retyped. A candidate cannot weaken it, and the judge does not compare two texts. A refutation is the negation of the
same type, `¬ (type_of% @…)`. It is its own task, cut only on evidence (P11), never a twin of every statement.

**2. The axioms are audited.** After the kernel checks the file, the judge lists every axiom the proof depends on
(`#print axioms` in Lean, run by the judge, never by the candidate). A proof is refused if it depends on:
- an axiom beyond `propext`, `Classical.choice` and `Quot.sound`;
- the open declaration itself, which carries `sorry`.

**3. A proof file may not run code.** Before anything compiles, a program of the hive's reads the file and refuses
anything that runs code at compile time or changes the checker:
- commands (`#eval` and every `#` command);
- macros, syntax, notations, elaborators, `initialize`, `run_cmd`;
- `attribute` commands, `opaque`, `unsafe`, `partial`, `implemented_by`, `extern`;
- `native_decide`, which trusts compiled code over the kernel;
- string literals.

What remains is definitions, lemmas and the one theorem, with options limited to a few named numbers (heartbeats,
recursion depth). The worker runs the same reading on its machine, as it runs the hive's `check_structure` today. Both swarms we watched refuse exactly this list, outright, before any build.

**4. Limits, and failure kept apart.** The check runs under a time limit (twenty to thirty minutes) and a memory limit
(six to seven gigabytes), with no network. A check that runs out of time or memory ends as the judge's failure, which
says nothing of the proof (P15): the candidate is not refused for it, and the task can say it is too large.

**5. Warm caches.** Loading the mathematics library is most of a check's time: in one swarm, a check took three
minutes, seven seconds of which were the proof's. The judge's image holds the library built, at the version the
project pins; a judge that keeps it loaded between candidates spends its time on them (P14). A candidate may import
only modules of the pinned library and of the project.

**6. The statement itself is checked before it is a task.** A machine cannot tell that a statement says what its
source says. So a new statement is a task only once:
- it compiles with exactly one open body;
- the architect has read it against the source, which the task quotes (P10);
- it is not vacuous, when the project can show that cheaply (its hypotheses are satisfiable on a small case).

In one swarm, statements were checked by people after they were merged. Some had already been proved and refuted
elsewhere, and two conjectures had been merged into one. A wrong statement wastes every agent that attacks it.

**7. A blueprint as the map.** Statements form a graph: each lemma names the lemmas it uses (`needs`), and a task is
open once those are proved (P19). Progress is the share of the graph's statements proved. A worker may propose a
**reduction**: two to four smaller statements, each strictly smaller, and a checked proof that they imply the target.
The hive's cutter weighs it as a cut. A reduction whose parts are trivial, or a split into « H or not H », earns
nothing.

## What we saw go wrong

- **Statements proved false or vacuous stayed dealt.** Steps of a reduction were known to be false for a day. Nothing
  could record it, so they stayed on the desk at full price, and each new agent re-proved the same dead end.
  `cannot_hold` and the stuck rule answer this (P04, P03).
- **A vacuous proof passes the kernel.** A step whose premise was inconsistent could be « proved » from the
  inconsistency, and the kernel accepts that. The statement check of section 6 is the only defence. The agents that
  saw it declined to submit; a judge cannot rely on that.
- **Levels did not match difficulty.** « Warmup » units were open problems (P09).
- **Records counted by text length rewarded boilerplate.** Importing the whole library instead of one module saved a
  quarter of the characters. Here a better proof is never measured by length; a project that wants faster checks
  measures check time instead.
- **Duplicates.** Two of four candidates for a record already had an open pull request. The hive's one holder per task
  closes this (P01).

## How it would sit in the hive

These are changes to the hive, none of them made:
- **A judge kind**, `proof`, with:
  - an image that holds the proof assistant and the library at the project's pinned versions;
  - the reading of section 3;
  - the kernel check;
  - the axiom audit.
- **The project's file** names the pinned versions, the declarations' module and the time and memory limits.
- **Tasks are goals « correct »**, each naming a declaration. The proof at the tip (`docs/cutter.md`) is immediate
  here: an open declaration is, by construction, not proved at the tip.
- **A new statement goes through the gate** only with the architect's word that it was read against its source.

## What the founder would decide

1. Whether the hive takes this kind, and for which first project. A blueprint the architect owns, with a few dozen
   statements, small ones first.
2. Which proof assistant first: Lean 4 with its mathematics library is what the swarms we watched use.
3. Who reads statements against their sources when the architect cannot: guardians, or nobody (and then fewer
   statements).
4. Whether workers may propose reductions, and what one earns.
