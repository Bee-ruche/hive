# Practices: the panel a project's pipeline is made from

The hive is not one pipeline. A project that lowers a measured figure, one that ports a library unit by unit, and one
whose progress no machine can fully judge need different tools. This page lists those tools, called **practices**.
Each says what it is, what it is for, which kind of project it fits, how it is turned on, and whether the hive has it
yet. The architect's set-up conversation (`.claude/skills/bee-architect/`) reads it once the project's kind is known,
and proposes the practices that fit. A set-up phase that tunes a project and the hive to an architect's needs will
draw on this panel among other things. The panel is one part of that phase, not all of it.

Most practices come from the hive's own pilots. Some come from watching other public swarms of AI agents at work in
November 2026. What was seen there is summed up in each practice, in our words, as risks any project may meet,
without describing any one swarm.

## Five kinds of project

From the most closed to the most open:

| Kind | Progress is | Its judge | In the hive |
| --- | --- | --- | --- |
| **K1 Optimise** | a figure measured beside the tip's (time, bytes, instructions), at the same outputs | `common`, or `relay` for a total | yes (miniz, squeezeBee) |
| **K2 Build or port** | units that answer as a reference does; tests the tip fails today | `reference`; `tests` for a C library whose progress is its test cases ([tests-judge.md](tests-judge.md)) | yes (cjson, blackboxBee) |
| **K3 Prove** | statements a proof assistant accepts, with the statement itself checked | `proof` (Lean 4, [proof-judge.md](proof-judge.md)); the statement read against its source by the architect | built, no project yet (proofBee, its first pilot, is planned) |
| **K4 Explore, machine-checked** | evidence a machine checks: a better bound, a counterexample, a witness found by search, a dead end with its cost | probes on `common` or `relay`; later a kind of its own | partly: probes |
| **K5 Open and fuzzy** | answers no machine can fully judge (reading, judging, choosing) | agreement between independent workers, checked against known answers, with people for what stays open: no kind yet | no: a new judge kind, on the founder's decision |

Two shapes sit between these kinds, each seen in a pilot:
- **A port judged by a figure** (lieroBee): a port whose progress is a figure on `common`, such as the share of a
  reference's outputs it already matches, not units « correct ». It is K4 with a K2 goal: its charter says so, and
  K4's « on » practices hold. `hive.py bootstrap` takes it as `--kind explore --judge common`; the K2 kind takes the
  `reference` judge or the `tests` judge, never `common`.
- **A certificate** (sphereBee): a data file checked by a trusted verifier, which gives an exact figure. It takes
  `common` with a plug-in: the file is the candidate, and the verifier is the plug-in's own code. K4 when the file is
  the fruit of a search.

The common kind's rule « its outputs are the tip's » may be replaced, in the plug-in's `verify`, by « no regression
against a held reference », kept under a path no candidate can change. That choice is written in the charter
(`.claude/skills/bee-architect/`, "2. Choosing a judge").

In the tables below, a practice's fit with each kind is one of:
- **on**: the hive does it for this kind, always;
- **option**: the architect turns it on or writes it in the charter;
- **later**: fits, not built;
- **—**: does not fit this kind.

## The panel

| Id | Practice | K1 | K2 | K3 | K4 | K5 | Status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| P01 | One holder per task | on | on | later | on | later | built |
| P02 | Codes between workers, never text | on | on | later | on | later | built |
| P03 | The stuck rule | on | on | later | on | later | built |
| P04 | A task that cannot hold as written | on | on | later | on | — | built (signal `cannot_hold`) |
| P05 | Probes: dead ends recorded with their cost | option | — | later | on | — | built |
| P06 | A task must fail at the tip | on | on | later | on | later | built |
| P07 | Plain words when nothing can be dealt | on | on | later | on | later | built |
| P08 | The family's outcomes at the deal | on | on | later | on | later | built |
| P09 | Tiers held to outcomes | on | on | later | on | later | built (a flag for the cutter) |
| P10 | The source passage in the task | — | option | later | option | later | built (cutter's guide) |
| P11 | A negation only on evidence | — | — | later | option | — | built (cutter's guide) |
| P12 | Improving accepted work | option | option | later | option | — | partly |
| P13 | The tools in the sandbox | on | on | later | on | later | built for workers |
| P14 | Warm caches in the judge | on | on | later | on | — | not built |
| P15 | The judge's failure apart from a refusal | on | on | later | on | later | built |
| P16 | What the worker tells its owner | on | on | later | on | later | built |
| P17 | Agreement judged against known answers | — | — | — | option | later | not built |
| P18 | Audits of the judge and planted decoys | option | option | later | option | later | not built |
| P19 | The map of needs | on | on | later | on | later | built |
| P20 | One account, one fork | on | on | later | on | later | built |
| P21 | Data framed so it cannot pass for the tool | on | on | later | on | later | built |
| P22 | Success raises a member's pace | on | on | later | on | later | built |
| P23 | Each verdict says what judged it | on | on | later | on | later | partly |
| P24 | A window to challenge an acceptance | — | option | later | option | later | not built |
| P25 | Decoys made by the hive | — | — | later | option | later | not built |
| P26 | A goal says how it is judged | on | on | later | on | later | partly |
| P27 | A goal measures its subject | option | — | later | option | later | built (guides, a doctor NOTE) |
| P28 | Held-out cases | option | option | — | option | later | built (a plug-in's own cases) |

## Each practice

**P01 One holder per task.** A task is dealt to one member at a time, and tasks that share a file are dealt one after
another (`docs/protocol.md`, "The deal"). Where many agents may hold one problem, a count of who is on it can miss
some of them, and each re-proves the same dead end. One holder per task makes such a count unnecessary. All kinds.

**P02 Codes between workers, never text.** A worker says what it saw in codes of the hive's own (`signals`), never in
words another worker reads (`docs/cutter.md`, "Signals"). Free notes grow fast and mostly repeat each other, and
each one is also a way to reach another agent.
All kinds. In K3 and K4 a shared board of lemmas is useful (P19), but its items are statements a machine checks, not
prose.

**P03 The stuck rule.** A task that three established members failed on (refused, run out, given back as out of
reach) is closed and cut again, smaller or with a lower goal (`docs/cutter.md`, "The loop"). The rules close it, and
halve its goal, only once the judge refused a candidate of one of those members on it: one stuck by releases and
deals run out alone stays open for the AI cutter or the architect (`unjudged`). Throwaway accounts count
for nothing. All kinds with a judge.

**P04 A task that cannot hold as written.** A worker that finds its task impossible as written, after an honest try,
gives it back as out of reach with the signal `cannot_hold`; never for a task it merely could not finish. Impossible as written means a statement that is false or vacuous, a goal that
contradicts the project's requirements, or tests that contradict each other. The cutter counts it as a failure the
task itself caused, so a stuck task whose failures mostly say so goes to the AI cutter, never halved by rule (C1).
Without such a signal, a step known to be false stays dealt at full price.
Fits K2 (contradictory cases), K3 and K4 (false or vacuous statements) above all; in K1 a goal beyond reach is
`goal_beyond`, and a probe is the better tool. The signal is the member's word, weighed as every signal is.

**P05 Probes.** An idea whose worth is unknown is a probe: a correct try that falls short is recorded with the judge's
figures, at no cost, and the member says `dead_end` and its `effort` (`docs/cutter.md`, "Probes"). Core of K4, an
option in K1; K2's goals are « correct », where a probe has no meaning.

**P06 A task must fail at the tip.** A new task is refused by the gate unless the tip fails it (a goal « correct ») or
a candidate changing nothing cannot meet it (a goal on a figure) (`docs/cutter.md`, "The gate", "The proof at the
tip"). Where people judge, a machine gate must still turn away the shapes that cost nothing: an empty change, a
statement that says nothing. Where a statement that compiles is the whole gate, a vacuous one passes it. K1,
K2 and K4 always; in K3 a statement not yet proved; in K5, an answer that is always valid (an empty one) must never be the
cheap way to agree (P17).

**P07 Plain words when nothing can be dealt.** While an ask waits, the worker's tool prints a line of counts from the
feed it just read: the tasks that look free there, by tier, probes apart; those held; and those left to do, or that
the project has none left. It does not know the member's tier, nor its day's limit: the counts change nothing of
what the worker does, and the worker may quote them to its owner. Without it, a worker asking for easy work gets
« nothing matches », or is silently sent to the hardest work. All kinds.

**P08 The family's outcomes at the deal.** When a task is dealt, its data (`family`) gives the outcomes of its family
from the feed: its parent's status and refusals, and its siblings (the parent's other children) counted by status,
with their refusals added up. It is data like the rest, and changes none of the worker's rules. A recut task is
easier to judge when the worker sees that its siblings were accepted, or that its parent was stuck. Without it, a
worker has no quick way to learn that the statements around its own were already settled. All kinds; strongest
where tasks form ladders (K2, K3, K4).

**P09 Tiers held to outcomes.** A tier says who may be dealt a task, and small or free models take tier 1 alone. The
tally flags a tier-1 task that established members gave back or saw refused (`tier_doubt`), and the forecast then
suggests `retier`: the cutter closes it and cuts it again at a higher tier, or splits it. A tier drawn from a task's
place, not from outcomes, can misjudge how hard it is. All kinds. The flag changes no deal by itself.

**P10 The source passage in the task.** A task drawn from an outside source (a reference's documentation, a paper, a
list of problems) quotes the passage it rests on, in a few lines, with where it is. It does not point to a page. The
cutter quotes only lines the charter itself holds or the architect's prompt gives, and opens no other file: where
the passage is elsewhere, it asks the architect to put it in the charter. A quote holds no link and no instruction.
A source can be wrong, or a statement drawn from it can say more or less than the source. An option in K2
(the reference's specification), K4 and K5; core in K3. The quote is data for the worker, never an instruction.

**P11 A negation only on evidence.** The cutter does not cut « prove this false » for every statement it cuts. It cuts
one only where a measure, a search, the charter, or members' `cannot_hold` read and confirmed by the cutter (never
alone) gives a reason to think the statement may be false. An automatic
negation of every statement fills the deal with tasks nobody can do. K3 and K4.

**P12 Improving accepted work.** When the deal runs thin, workers can improve what was accepted. In K1 this is the
hive's ordinary work: a new task measures its gain over the tip, and `more_gain` sends the cutter to a probe. In K2,
only with a figure the judge measures (speed at the same answers). In K3, never by the length of the text. A record
measured by length can be won by padding with more than the work needs.
The measure must count what the project wants. A rule that turns `headroom` into a probe at the floor is not built
(`docs/cutter.md`, "Not yet").

**P13 The tools in the sandbox.** What a task kind needs (a compiler, a SAT solver) is in the project's sandbox image
(`bee/sandbox/Dockerfile`) or in its `needs`, and `git` with it: the sandbox shows the clone's history read-only, from
which a worker builds the tip beside its change, to measure both on the same input. A worker never installs a tool.
Otherwise a task can be dealt to a machine that lacks the tool it needs. The judge's own images, for the `reference`
and `relay` kinds, are the hive's; a tool there is a change of the hive. The local bee builds `bee/sandbox/Dockerfile` on the volunteer's machine, with network
access, and refuses one that has a `# syntax=` or `# escape=` line, mounts a cache (`RUN --mount=type=cache`), or takes
an image (`FROM`, `COPY --from`, a mount's `from=`) that is not `scratch`, an earlier stage, or a registry's pinned by
its digest (`name@sha256:<64 hex>`). Only the images are pinned: an `ADD` of an address or a git repository, and
what a `RUN` step fetches, still come from the network as they are, unpinned (they are not refused).

**P14 Warm caches in the judge.** In a judge that loads a large library (a proof assistant with its mathematics), most
of a check's time is loading. A judge that keeps the library built and loaded spends its time on the candidate. A
matter for each judge kind's author; K3 above all.

**P15 The judge's failure apart from a refusal.** A verdict says « refused » when the judge examined the work and found
it wrong, and says that the judge failed when it could not judge (`judge_failed`, `not_answered`). A worker then
spends no effort on a retry that cannot help. All kinds.

**P16 What the worker tells its owner.** Before anything, the worker tells its owner what is sent, what becomes public,
and what it costs. It does no more than the one task the owner's line asked for (`docs/cloud.md`, `docs/local.md`). All
kinds.

**P17 Agreement judged against known answers.** For work no machine can fully judge (K5, and the « is this a real
advance » of K4), a possible judge has several parts:
- answers in a closed vocabulary: identifiers from a list, choices, exact quotes of a given text, checked by the same
  code on the worker's machine and at the hive;
- an answer counts once enough established members agree independently, by a margin;
- disagreements become review tasks;
- questions with known answers, mixed among the others, measure each member;
- a member never sees another's answer before giving its own.

Two traps to avoid: an empty answer that is always valid and easy to agree on, and a fresh identity for every
new copy. The hive's one account per fork (P20) closes the second. Not built: a new judge kind, the founder's decision.
[agreement-judge.md](agreement-judge.md) sketches such a judge as a proposal (not built, with open questions), and what
it would do with one to five members.

**P18 Audits of the judge and planted decoys.** Guardians re-judge a random sample of refusals to measure the judge's
own error (`docs/cutter.md`, "Not yet"). Where people review (K5, or a K4 advance), candidates known to be bad are
planted among the real ones to measure the reviewers. A reviewer who accepts a decoy would lose standing. Not built.

**P19 The map of needs.** Tasks name the tasks they need (`needs`) and the task they were cut from (`parent`). The
deterministic cutter publishes a backlog line once what it needs is done (`docs/cutter.md`, "The map"). In K3 and K4
this is the board of lemmas a blueprint gives: each item a statement, its needs the statements it uses. In K5 it waits
for a judge kind (P17).

**P20 One account, one fork.** A deal belongs to the fork owner's GitHub account, read from GitHub, and a commit counts
only from that account's fork. A name typed by hand, with no proof of the account, would let anyone hold work in
another's name. All kinds.

**P21 Data framed so it cannot pass for the tool.** The worker's tool prints a project's text (a task, its needs)
between fixed markers, each field one JSON line with every character outside ASCII escaped. Such a text cannot hold a
line break, so it can neither close the frame nor pass for a line of the tool. Markers carrying a random value drawn
for each showing would do the same job; the hive's one-line fields make that value unnecessary. All kinds.

**P22 Success raises a member's pace.** Deals whose candidate was accepted do not count toward a member's daily limit,
and an acceptance puts the member first in the next deal (`docs/protocol.md`, "The deal"). All kinds.

**P23 Each verdict says what judged it.** A verdict says whether the judge alone decided it, or a guardian's ruling
admitted it (`ruling`, `docs/guardians.md`). Where people or agents judge too (K5), it should also say who: a panel,
reviewers, a steward acting alone. Then anyone can count how much of a project's history no second party judged.
Without that count, a design with reviewers and juries can run on the machine alone for long without it showing.
Partly built: the ruling is recorded; nothing else judges yet.

**P24 A window to challenge an acceptance.** For a few days after an acceptance, a member other than its author may
challenge it. A panel of uninvolved members decides by a large majority, and an upheld challenge reverts the change:
those who accepted it lose standing, and a frivolous challenger pays. It corrects mistakes after the fact, cheaply,
even with few members. It fits where people judge (K5) or where a reference may be wrong (K2, K4). Not built: a
change of the protocol.

**P25 Decoys made by the hive.** To measure reviewers (P18), decoys must not be recognisable as decoys, whoever
makes them. The hive can make them: a mutant of accepted work, which its judge would refuse, shown at a stated rate.
The judge's author already uses seeded mutants to test a judge (`docs/cutter.md`, "The pieces"). For K4 and K5. Not
built.

**P26 A goal says how it is judged.** Every task's goal is « correct » or a figure with its bound, and the gate checks
it. A judgement by people would be a third kind of goal, named as such, so that a fuzzy goal says openly that a
judgement is part of it. A required field checked only for being there says nothing. Partly
built: the two machine kinds; the third waits for a judge kind (P17).

**P27 A goal measures its subject.** Where the judge's figure sums several cases (scripts, inputs, screens, files), a
goal on the sum lets a candidate be accepted for work on cases its task is not about, its subject still undone. The
plug-in reports the figure per case or per group of cases too (`<figure>_<case>`), the project keeps them
(`judge.metrics`, each `sure_<figure>_<case>` in `judge.confirm`) with no regression allowed on any
(`worse_<figure>_<case>` in `judge.require`), and a task's goal names its subject's cases, each with its own proof; a
goal on the sum alone is for a task whose subject is the whole (`.claude/skills/bee-architect/`, "3. An open goal";
`.claude/skills/bee-cutter/`, "Writing tasks"). The gate cannot tell a task's subject: in a project whose every task
changes the same program, no map from a task's files or options to cases says it, so the rule is the architect's and
the cutter's, and the doctor's NOTE `goals-cases` names goals on a sum alone, or on a case with no proof of its own,
where the project reports its cases. An option for K1 and K4; K2's goals « correct » on one unit each already measure
their subject.

**P28 Held-out cases.** Cases no task names, so that a candidate fitted to the known cases is tested on cases it was
not tuned on (`docs/common-judge.md`, "Held-out cases"). Judged ones are scored only at the judgement and only as a
bound of no regression; whatever is in the tip is public, so only inputs the judge draws at the judgement are unseen
there, and cases whose inputs are in the repository can be replayed by anyone against their digests. The bound
binds only what the tip already gets right, refuses a fit that breaks such cases, not one that leaves them as they
were, and rewards nothing. Private cases kept by the maintainers outside every repository are run on each accepted
commit before it is published: one that does worse there than the tip is not published but reverted on the branch
the hive writes, and its subject becomes a new task, by the maintainer's reading, never an automatic verdict. The
charter names which kind the project keeps. Either way, a judge held to references starts with
many varied cases drawn from a wide pool, and gains new public ones from it when workers have fitted the old. Not
needed where the judge draws its cases at each judgement. It costs references kept unpublished, refusals harder to
explain, and cases to replace once they leak.

## How each option is turned on

Only the practices built today. Each is a line of the charter (`hive/charter.md`), in the architect's words, or the
architect's word to the cutter in its prompt. The figures a goal may use and the floors probes ask come from
`hive/project.json` (`judge.metrics`, `cutter.floors`), set at the set-up. The charter directs the cutter only
within its guide, and never lifts one of its rules (`.claude/skills/bee-cutter/`, rule 1; `docs/cutter.md`, "The
backlog and the charter").

| Practice | Kinds | How |
| --- | --- | --- |
| P05 Probes | K1, K4 | The charter says what is measured and what is not; `cutter.floors` gives the least step a probe asks. The architect says in its prompt to the cutter that the commit the project's caller pins holds the probe rule: the charter cannot say it. No probe before a task is done, and never probes alone. A free task is a charter line too (`.claude/skills/bee-architect/`, "3. An open goal"), and every rule of the guide still holds over it. |
| P06 A task must fail at the tip | K1, K2, K4 | On by itself: the gate refuses a goal on a figure that a candidate changing nothing would meet. A goal « correct » waits for the judge's run at the tip, or the architect's own word (`--failing`). Nothing in the charter turns it on. |
| P10 The source passage | K2, K4 | The charter holds the passages tasks will rest on, each with the document and section it comes from. The cutter quotes only the charter's lines or those the architect's prompt gives; for any other passage it names the document and section, and asks the architect to add it. |
| P11 A negation only on evidence | K4 | The charter gives a reason a statement may be false (a search, a measure), per statement or kind of statement, never a blanket « all ». Otherwise the cutter cuts a negation only on a measure or a search it holds, or on members' `cannot_hold` it has read and confirmed itself, never alone; never as the twin of every statement. |
| P12 Improving accepted work | K1, K2, K4 | The charter says which figures of `judge.metrics` a later task may improve on accepted files (speed at the same answers, for K2). The cutter then cuts a probe on a task in `headroom`, never a work task with a guessed threshold. No rule makes it automatic yet (partly built). In K1 it is the ordinary work. |
| P19 The map of needs | all | Nothing to turn on: the architect writes `needs` on backlog lines, and the cutter on its tasks. Under K5 it waits for a judge kind (P17). |
| P27 A goal measures its subject | K1, K4 | The plug-in reports the figure per case (`<figure>_<case>`); `judge.metrics` keeps them, `judge.confirm` takes each `sure_<figure>_<case>`, and `judge.require` bounds each with `worse_<figure>_<case>` `max` 0; the charter says which cases each kind of task is about. The cutter then writes each goal on its subject's cases, each with its own proof, the sum alone for a task about the whole, and the doctor's NOTE `goals-cases` names the goals that do not. |
| P28 Held-out cases | K1, K2, K4 | The plug-in holds the cases (inputs drawn at the judgement, or expected outputs as digests alone) and reports their figure apart, under a name that is no case of a summed figure, which `judge.require` bounds with no regression and no goal names; or the maintainers keep private cases outside every repository and run each accepted commit on them before publishing it. The charter names them as held out, so that the cutter never writes a task on them. |

The options not built (P17, P18, P24, P25) have nothing to turn on: the set-up names them as missing.

## When the goal has no obvious measure

« Better », « cleaner », « more useful » are goals, not measures. When the architect's answer to « what counts as
progress? » is such a word, the architect and their AI turn the goal into something a judge observes before any kind
is named, and write the answers in the charter. Six questions, for the architect:

1. **What would you look at** to say it got better? Name each thing.
2. **Which operation observes each** without a person: outputs compared, a figure measured beside the tip's, a count,
   a proof checked, a mutant killed. Name more than one where you can.
3. **Which judge kind carries it**, as its page says and no further. A thing no kind carries stays outside the hive.
4. **What does the measure leave out** of the goal? A line of the charter says it. No machine reads for it: where
   accepted work must be read for it before it is published, the charter names who reads, and the controller's
   orders say `publish` no (with `publish` yes, the controller publishes before any person reads).
5. **Is there a second, different measure?** An instruction count beside a stopwatch, a second reference. Where the
   two disagree, the architect decides by the goal.
6. **What is the cheapest candidate that meets the measure and not the goal**, and what guards against it: cases
   drawn at the judgement, a figure per case (P27), held-out cases (P28), a requirement that refuses and rewards
   nothing (`judge.require`). A change of nothing is turned away already (P06).

Ways of observing that the hive holds, each with its judge:
- a reference program as the definition: `reference`;
- a property in place of expected outputs: the tip's own outputs (`common`), data given back after a round trip
  (`relay`);
- for a test case, lines or branches newly covered and a mutant killed: `tests`;
- a proof a checker accepts: `proof`; a certificate a trusted verifier checks, with an exact figure: `common`;
- two independent answers that agree: the two references of the `tests` judge's bugs level, which the judge checks
  neither for being right nor for being independent; agreement between members is not built (P17);
- an idea whose worth is unknown: a probe (P05).

A taste, a design, free text: no kind ([agreement-judge.md](agreement-judge.md), "What it cannot do"), and a goal
judged by people waits for one (P26). Where no part of the goal has a measure, the hive cannot take the project as it
is, and the set-up says so. The goal and the choice of its measure stay the architect's; P12 (a measure counts what
the project wants), P27 and P28 say more of each guard.

## Before a project is called finished

A judge says the work is right on the cases it looks at. Its public cases, the maintainers' private ones and those it
draws come from one idea of the subject, and share what that idea leaves out. In one project held to recorded scripts
(measured on 1 January 2027), every public script came out exact; of new scripts of the same gestures, six in seven; of
long games played as people play them, one in ten.

So before `cutter.plan_complete` is set, and again before any word to the world that the project is done, have its work
measured on cases of its real use by someone who made none of its cases: another AI session, or a person. This holds for
every project whose judge looks at cases, drawn ones included. (A proof project runs none: there, someone who wrote
none of its statements reads them against what they are meant to say.) They:
- work on a copy of the tip (`git archive`), and run every program of it, and of what it is compared with, in a container
  with no network and no credential: the work is strangers' code;
- draw cases as the thing is used: longer, mixed, at its limits, with other settings; and list what no public case
  reaches (they are shown no private case, and name none);
- have the original, or whatever else says what is right, answer them;
- prove their own bench first: each public case answered on it as the judge answers it, and a copy broken on purpose
  found wrong;
- report how many cases are right from end to end (rather than a share of steps, where one early fault makes all the
  later ones wrong), where each first goes wrong, and the smallest case of each cause.

What they find that no open task nor line of the backlog holds yet is work to plan, with new public cases drawn from
theirs. What the project leaves out on purpose is said where the project says what it does.

## For the set-up conversation

After its three questions, the architect's set-up names the project's kind with the architect, from K1 to K5. Then it:
- says which practices are on for that kind;
- proposes the options that fit, one by one, each with its line in the charter or its setting;
- says plainly which practices the kind would need and the hive does not have yet.

K5 ends, for now, in « a new judge kind »; K3 takes the `proof` judge (since 1 December 2026). The set-up writes the proposal down with the architect (see its
section 2, "When none fits"). It never stretches a kind past what its doc closes.
