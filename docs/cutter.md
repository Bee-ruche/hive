# The cutter of a hive project

A hive project lives on its tasks: a volunteer's agent can only do what the project's tasks ask, and the judge can
only accept what a task's goal says. Until now every task of the two test projects was written by hand, sixteen in
all. The cutter is the project's own loop that writes them: it reads what the judge answered, keeps the project's
map, closes the tasks that do not move and cuts them again, and publishes the next ones. It belongs to the
project's trusted base, like its guardians; what volunteers push never steers it except through the judge's
numbers.

**Status (21 November 2026): the tally, the gate, the deterministic cutter, the outline, the AI cutter's guide, the
projects' feedback to the hive (`health`, `report`) and the judge's proof that a new task « correct » fails at the tip
are built; the trial on the two test projects is under way.** Each part says what it is and when it comes. The order of building is at the end. The founder chose to start the product with this role on
20 November 2026; the research behind the design is summed up in "Grounds".

## Grounds

What those who split work for others have learnt, for people and for AI agents, and what it asks of a cutter:

- **The judge is the specification.** Sixteen agents wrote a C compiler that builds Linux only because the tests
  they worked against were nearly perfect ([Anthropic, February 2026](https://www.anthropic.com/engineering/building-c-compiler));
  an audit of 138 hard problems of a public coding benchmark found that at least 59 % had tests rejecting correct
  solutions. A piece of work nobody can judge is not a task yet.
- **A shared map keeps many agents coherent.** Dozens of agents formalised Fermat's Last Theorem in Lean in eleven
  days once a graph of statements told them what to prove next; without it, "they quickly lost track of the
  project's state" ([Anthropic, September 2026](https://www.anthropic.com/research/formalizing-fermats-last-theorem)).
  Lean blueprints, the Equational Theories Project and the Mikado method keep the same kind of graph.
- **Those who plan are not those who do.** Agents that coordinated among themselves avoided hard work; planners
  that make tasks, workers that only do them, and a judgement at the end of each cycle worked
  ([Cursor, January 2026](https://cursor.com/blog/scaling-agents)). The hive has the workers and the judge; the
  cutter is the planner.
- **Cut coarsely, cut again on failure.** Splitting a task only where the worker fails (ADaPT,
  [arXiv 2311.05772](https://arxiv.org/abs/2311.05772)), a "stuck scope" in Shape Up, a prerequisite found by a
  failed attempt in the Mikado method: a refusal or a deal that ran out is information about the cut.
- **Size from outcomes, not estimates.** The length of task an agent completes falls off with reliability
  ([METR](https://metr.org/time-horizons/)): a task is sized for the success the project wants, measured on its own
  tasks. With a few dozen tasks, counters say more than ratings.
- **Explore and exploit, as a colony does.** A minority of scouts, recruitment in proportion to what a source
  yields, a quorum before committing, scores that evaporate and stay bounded so that the first path found does not
  lock the colony in (honeybees, ant colony optimisation); archives of diverse partial solutions (MAP-Elites,
  FunSearch, AlphaEvolve).
- **On an open problem, exploration yields evidence a machine can check, even when it is negative**: a
  counterexample, a measure, a failing test, a lemma, a better bound. A dead end is recorded with the effort it
  cost.
- **Agents game a judge that lets them.** An agent rewarded itself by tampering with its scorer in 30 % of one set
  of runs, and telling it not to barely changed that ([METR, June 2025](https://metr.org/blog/2025-06-05-recent-reward-hacking/)).
  Tests the agent cannot see, a sandbox, and an honest way out ("this task is impossible as stated", which cut one
  model's cheating from 54 % to 9 %: [arXiv 2510.20270](https://arxiv.org/abs/2510.20270)) help; tests it can see
  but not change do not stop it special-casing them.
- **A task carries its context**: the goal, the command that accepts it, the files, pointers, known pitfalls, a
  budget, and what to do if it cannot be done. Almost half of 9,368 "good first issues" on GitHub were never
  solved by newcomers (Tan, Zhou and Sun, FSE 2020).

## The pieces

| Piece | What it does | What it is | State |
| --- | --- | --- | --- |
| The architect | Writes the project's charter: its goal, what counts as progress, its directions and priorities, the lowest goal a task may set (the floor), and what it asks of volunteers | the project's lead | exists; tooling planned |
| The tally | Counts, from the ledger and the tasks alone: deals, expiries, deals given back, acceptances, refusals by reason, best figures, time to accept; the judge's figures at the tip; which tasks are **stuck**; whether the project is **starving** (nothing left to deal). With `--measured`, also a line for each task dealt (what the judge measured, how its deals ended), which `cutter.sh read` keeps as `measured.txt` | code of the hive | built (`hive.py tally`) |
| The deterministic cutter | Applies the rules: closes a stuck task and cuts it again with a lower goal where the project's floors allow, publishes the architect's planned tasks once their prerequisites are done, up to the project's target of open tasks, and says what it could not do | code of the hive | built (`hive.py cut`) |
| The AI cutter | Does what rules cannot: chooses a cut where the structure is not known, writes the tasks' context, proposes new tasks and goals | the architect's own agent, or the agent of an account the project trusts with `cut`, during a duty the hive deals it | its guide is built (`.claude/skills/bee-cutter/`, both ways); it proposes, the gate decides |
| The gate (`cut-check`) | Passes or refuses every proposed change of the tasks, the AI's included; nothing overrides it | code of the hive | built (`hive.py cut-check`) |
| The judge author | Writes and hardens the judge of a new kind of project: the bottleneck of every new kind | trusted; later, tasks for volunteers judged by seeded mutants | with each new kind |
| The judge | Accepts or refuses a candidate | machine | exists |
| The guardians | Look again at refusals ("Guardians" in [protocol.md](protocol.md)); later, mark the advances of exploration from structured findings, and audit a random sample of refusals to measure the judge's own error | trusted | exists; the rest later |
| Volunteers' agents | Do tasks: `work` (a goal the judge decides), `probe` (evidence about something unknown), `hunt` (a divergence from a reference, an input that breaks a change) | untrusted | `work` and `probe` exist; `hunt` later |

## The map: links between tasks

The map is not a second file: it is three optional fields of `hive/tasks.jsonl`, which the hive's reading of the
tasks already lets through, and which a project's run reads at the same commit as the rest of the line.

- `parent`: the id of the task this one was cut from.
- `needs`: the ids of the tasks that must be done before this one is worth doing.
- `kind`: `work` (the default), `probe` ("Probes", below) or `hunt`. A `hunt` is checked and read by nothing yet.

The rules that keep the ledger's history true:

- **An id is never used again.** Cutting a task again closes it (`closed`, which ends its deals at no cost to their
  members) and adds new tasks whose `parent` names it. Its refusals stay in the ledger under its id; the tally
  follows `parent` to add up a lineage.
- **A task that is dealt, or whose candidate waits for the judge, is never closed or changed.**
- `needs` names tasks of the same file, without a cycle. Until the deal reads it, the cutter publishes a task only
  once what it needs is done. A closed task is never done, and never taken as done: a line of the backlog that needs
  one, directly or through other lines of the backlog not published yet, waits for ever. The cut says so
  (`needs_closed`, with the closed task it reaches, `need`), before any other wait on what it needs; the forecast
  leaves such lines out of its stock and suggests writing them again (`needs_closed`), and the doctor names each (a
  NOTE, `backlog-needs`). Write the line again to need the task cut from the closed one (its child, whose `parent`
  names it), or take it out, in the commit that closes the task where the architect closes it.
- The project's page draws the map from these links, given the project's task file (`tools/hive/page.py --tasks`):
  the tree of cuts, each task under the one it was cut from, what each task waits for, and how each stands (open,
  dealt, done, closed); a branch whose tasks are all done or closed is one row, and on a large map the rows that lead to
  a task left to do come first. A task that needs a closed one is counted: it will wait for ever. Tasks with no links
  are one flat list, those left to do first. Beside it, the tasks that need attention: the alarms (tasks on which two
  established members saw the project ask for something else), the stuck ones, the others refused or run out twice or more
  (refusals by reason), the codes members reported ("Signals"), the runs spent without an answer by kind, and whether
  the project starves. Numbers, codes and task ids, from the tally and what `health` adds up of it.

## Probes

A `work` task bets on a threshold: « do this idea, gain at least X ». When the bet is wrong, little is learnt: a
worker that cannot reach the goal gives the deal back as out of its reach ("Deals given back", below), its member
waits as after a judged refusal, and the task is open again, with a line that says it was given back and no figure:
what the worker measured is its own word, and the ledger holds none. A **probe** (`"kind": "probe"`) asks one named
thing to be tried without knowing whether it helps, and records what the judge measured, even nothing.

- **Its line** is a task's: a title and a context that name the one thing to try, the files, and a goal on a figure
  (`metric`), held to the same rules as any goal, the project's floors included. It may say how many `answers` it
  asks, from distinct members: 1 by default, 5 at most.
- **Its answer** is what the judge measured on a correct candidate. A candidate that reaches the goal with its proof
  is accepted and integrated, as for a `work` task. One the judge finds correct, within the project's requirements,
  and short of the goal (`goal_not_met`) is refused and not integrated, and its line is the probe's answer: the
  judge's figures and `probe` ([protocol.md](protocol.md), "How a candidate is judged and integrated"). The member
  pays nothing for it and earns nothing by it. A member who answered is never dealt the same probe again. One short
  of its proof alone (`not_proven`) reached the goal: no answer, and the probe stays open, as a work task would.
- **It is done** once as many distinct **established** members answered as it asks: members with an acceptance of
  their own on the project before their answer. A probe is dealt only to such members, so every answer counts when
  it is given. On a project's first day nobody is established: a project whose open tasks are probes alone deals
  nothing, so never open a project with probes alone, and cut none before a task is done. Later too, tasks left that
  are probes alone deal nothing to a newcomer: `hive doctor` says so (`MISSING tasks`), the forecast suggests
  `probes_only`, and the tally's `dealable` (what a member new to the project could be dealt now) counts no probe.
  An answered probe satisfies what `needs` it, whatever was found: so do not put `needs` on a probe when the task
  that follows depends on what was found; write that task once you have read the answer.
- **What the cutter reads**: `hive tally` gives, for each probe, how many answers it asks, each answer (its
  instant, its reason, the judge's figures, and whether its member had an acceptance on the project before it),
  how many distinct members answered and of them how many had, how many answers it still needs from established
  members (`answers_needed`), and `answerers_left`. That number is exactly the accounts with an acceptance on the
  project that its file still takes (neither banned nor left out where it is open by invitation), that have not
  answered the probe, and that the plan may still deal it (not those that gave it back out of their reach or because
  their assistant would not do it, nor those that let it run out at their cost: none of them is dealt it again). It
  does not know the tier a member asks for, nor whether a member will come back. Numbers and codes, as everything the
  tally gives.
- **A probe short of members** (`short_of_members` in the tally): it still needs more answers than there are
  established members who have not answered it and may still be dealt it, for instance two answers in a project with
  one member. It would stay open for ever and count as left to do. The cutter closes it, and cuts it again asking fewer
  answers if a direction is still worth trying.
- **How to read it.** One short answer from one member is weak evidence: nobody can check that the thing was
  really tried, and a correct candidate that changes nothing the judge counts answers « nothing gained ». A
  direction is closed on several answers from established members, or on the architect's word. A later task states
  a finding in the cutter's own words, with the judge's figures (« the order-4 model was tried: 0.3 % »): never in a
  worker's words, which the ledger does not hold.
- **When to cut one**: an idea whose worth is unknown and cheap to try, and **any goal whose threshold would be a
  guess**. This is about goals on a figure: a goal « correct » has no threshold, and is never a probe. A `work`
  task's threshold comes from a measure of that very change: a figure the charter gives for it, or one the tally
  holds on the goal's own figure for the task's own files (an accepted task's report, a probe's answer). A threshold
  set by likeness alone (« the same change gained 1.4 % in the file beside it »), or a published goal's bounds
  changed with no such measure, is a guess; the half the rules themselves take off a stuck task's goal is not. Cut
  the probe first, its goal at the least the project takes on that figure: its floor (`cutter.floors`), or, without
  one, the least step the charter names. With neither, the idea is not cut: it goes to the architect, in the
  cutter's report. A try that reaches the probe's goal is integrated as a task's would be; one that falls short is
  recorded instead of lost, and its member waits for nothing.
- **When no probe may be cut** (no task of the project is done yet, or the architect has not said that its caller's
  commit holds probes), or when the open tasks would be probes alone, which deal nothing to a new member: the same
  idea is written as a `work` task with its goal at that same least, and the cutter's report says that its
  threshold is a guess. Where the project has no such least, it is not cut either.
- **When not to**: where such a measure gives a threshold, write the `work` task. A probe's short answer costs the
  hive a judgement for no integration, counts in its member's deals of the day, and ends the probe for that member,
  who is never dealt it again; a task can be tried again. The open count counts probes as it counts tasks.
- **The pin.** A hive at an older commit reads a probe as a `work` task: a short answer is an ordinary refusal and
  the task stays open, and the cutter (the hive's latest) then reads those refusals as failures. A project publishes
  probes once the commit its caller names holds this rule.
- `hunt` (a divergence from a reference, an input that breaks a change) is not built: the hive checks the word and
  reads nothing of it.

## Deals given back

A worker that finds its task out of its reach, after an honest try checked as the task's check allows, gives the
deal back (`hive.py release`, [protocol.md](protocol.md), "What a worker pushes"), and so does one whose machine
cannot run the project's sandbox, or whose assistant would not do the task. The deal ends at the next run, the task is free for others, and the ledger's line is
the deal's `expired` line with `released` (`out_of_reach`, `cannot_run` or `assistant_refused`) and the release's
commit id. A code alone,
and the member's signals where it gave any ([protocol.md](protocol.md), "What a worker pushes": codes of the hive's
own, such as `too_large` or `goal_beyond`, never text): what the worker measured, and its words, the ledger holds none
of. A release `out_of_reach` counts for « stuck » whichever case it is, the three the worker's guide added (`too_large`,
`duplicate`, `off_task_request`) included; a stuck task whose failures mostly say the task stood in the way is left to
the AI cutter, never halved by rule ("The deterministic cutter", C1). What the tally reads of signals is in "Signals",
below.

- **What the tally gives**, for each task: `released` (how many deals were given back), `released_for` (by code), and
  `released_established` (of them, those by a member with an acceptance on the project before it; the others are
  `released` less these). A deal given back is not counted under `expired`. `health` adds them up, by code too, and
  counts a deal given back as out of reach as an ending in the acceptance share of a kind or size of task; one given
  back for want of a machine, which says nothing of the task, is left out of it.
- **Stuck**: a deal given back as out of reach by a member with an acceptance before it counts as a deal left to run
  out does ("The loop"). A member gives a task back once at most, since it is never dealt that task again (below):
  the tally counts each member once on a task, and each release out of reach counts, as a refusal or a deal run out does, toward the
  three distinct members with an earlier acceptance whose failures make it stuck. The deterministic cutter closes a stuck task, and
  halves its goal, only when the judge examined and refused a candidate of one of them at least on it (the tally's
  `judged_failures`): a task stuck by releases and deals left to run out alone is listed in `for_the_cutter` (`because`
  `unjudged`), open and untouched, at every cut while it stays open, for the AI cutter or the architect to read as they read
  a task released by all ("The deterministic cutter", 1). On a project with fewer than three such members no task
  is ever stuck, and `released_by_all` (below) is the flag. One given back because a machine cannot run the sandbox says nothing of the task, and
  counts for nothing there: many of them say the project's sandbox is hard to run, which is for the architect.
- **How to read it.** A release is its member's word: the hive checks nothing of the try, nor whether there was one,
  and a release costs its member a wait and no work. It is cheap evidence, weaker than a refusal, which the judge
  measured. Stuck, or given back as out of reach by every established member active now (`released_by_all`, below), a
  task needs cutting again as its members' signals say ("Signals"); without one, its goal is likely beyond what the idea gives, or the task too large for a deal: cut
  it smaller, or turn the idea into a probe ("Probes"), whose answer records the judge's figures. One release from
  one member says little.
- **Cut again smaller, each rung on a figure part of the work moves.** One release from one member is no reason to
  close a task: a task given back is cut again once it is stuck, or once it is listed `released_by_all` and the AI
  cutter or the architect, reading its releases and signals, decides to. It is then closed, and the tasks cut from it
  name it as `parent`. Each one's goal is on a figure its own part of the work moves: a case, a range of steps or
  frames, one function's figure, the first step that differs. A goal that only the whole work meets is out of reach
  for each part as it was for the whole: a large share of a sum, or a figure counted after a first wrong step, where
  every later step stays wrong until that one is right. A worker short of a `work` task's goal submits nothing, so the
  ledger records no figure of its try. Where no figure moves with part of the work, the judge needs one first (the
  architect's: a case, a metric by case), or the idea becomes a probe. What the tally holds of a release is its code
  and its member's signals (`goal_beyond`, `too_large`, `splits`, `cannot_hold`: "Signals"), never its words; a release
  with no signal says only that the try fell short.
- **Where the judge counts whole frames, cases or steps exactly**, part of the work gains nothing until a whole one is
  right. Cut along what can be right on its own: the stretches that do not move (a still screen, a frozen frame) apart
  from those that do, one family of cases at a time, one clock or one scene at a time, the first step that differs
  before the ones after it. Each rung's goal is on the figures of its own stretch or cases, which the judge keeps by
  case where the project lists them ([practices.md](practices.md), P27).
- **What the rules already did.** A stuck task whose goal is on figures the project floors, and on which the judge
  refused a candidate of an established member at least, is cut again by rule ("The
  deterministic cutter", 1), each condition halved, on the same figures, while they stay above their floors; one given back with `goal_beyond` stays
  with that halving, since `goal_beyond` is none of the codes C1 reads. Where those figures move only with the whole
  work, the halved task is out of reach too: the AI cutter reports it to the architect, who closes it if it is not
  dealt (the gate never closes a dealt task) and plans the rungs.
- **Closing by hand**, where no AI cutter runs: the architect adds `"closed": true` to the task's line in
  `hive/tasks.jsonl`, as `, "closed": true` just before the line's last brace, and changes nothing else in it (the gate
  holds the bytes: "The gate"), by a commit of their own on the published branch, while the tally
  shows the task neither dealt nor with a candidate waiting for the judge (a change of the judge needs no closing: each deal
  keeps the judge it was dealt under: [common-judge.md](common-judge.md), "Changing the judge while deals run"). Closing
  a task also ends the guardians' look at its refusals: a ruling that comes once it is closed admits nothing
  ([protocol.md](protocol.md), "Guardians": `task_closed`). Where the project has guardians, a task refused lately, whose
  refusal a guardian may still rule on, is closed once that ruling is in or the guardians have let it go. Just
  before it lands, `hive cut-check --proposal <the changed tasks file>`, without `--backlog`, on a state fetched again,
  holds that change to the gate: one closing, never under a holder.
  In the same commit, the lines of the backlog that need the task are written again to need a rung, or taken out
  (else they wait for ever: `needs_closed`; the doctor's NOTE `backlog-needs` names them), and the rungs are planned
  with it as `parent`. `hive cut --plan` and `hive doctor --plan` check that backlog ("Changing the plan");
  `cut-check --backlog` does not, for it holds a cut's proposal, which changes no line of the published backlog. Both
  read the plan against the published tasks, where the task is still open: before the push, look for its id in the
  `needs` of the backlog's lines; once the commit lands, run `hive doctor` again (`backlog-needs`), and `hive cut`
  shows the rungs no longer waiting on their `parent`.
- **Never dealt again to its member**: a task given back as out of reach is left out of that member's draw for good,
  however few tasks are left ([protocol.md](protocol.md), "How tasks are dealt", 4); one given back for want of a
  machine, or because the assistant would not do it, may come back to it when no other task is left for it. The
  rule reads the ledger as it is: the releases out of reach already in it, made before this rule, count as new ones
  do, for the draw and for the flag below.
- **Released by all** (`released_by_all` in the tally): an open task that every member active now with an acceptance
  of its own gave back as out of reach, among the accounts the project takes, and one of them at least after its own
  first acceptance. *Active now* is the project's own reading (a live deal, or an acceptance within
  `members.active_days`): an account that left that window, and an account with no acceptance, count neither way,
  so neither makes the flag nor holds it back. A release made before its member's first acceptance keeps the task
  out of that member's draw, and so keeps the member from holding the flag back, but makes no flag by itself, as
  such a failure makes no task stuck. None of the members who gave the task back is dealt it any more, and on a
  project with fewer established members than make a task stuck it would stay open for ever. The
  flag reports and decides nothing: the deterministic cutter lists the task in `for_the_cutter` (`because`
  `released_by_all`), open and untouched, at every cut while it stays open, and the forecast names it
  (`released_by_all`). The AI cutter or the architect decides whether to close it and cut it again, or to leave it
  for newcomers. No rule closes it or halves its goal: one established account, the only one early in a project,
  could otherwise have hard tasks closed by giving them back, then take the easier ones, which is why « stuck » asks
  three members. An account with no acceptance counts neither way.
- **A probe is given back as out of reach only when its member cannot try it at all**: a correct try short of its goal is
  its answer, which the worker submits. One case is the project's own: the tip already does what the probe asks, and any
  try would be an empty one (the signal `cannot_hold`). The AI cutter cannot see it, as it reads no code, and where a
  controller publishes what it cut, nobody looks first: the architect looks at the open probes against the files at the
  tip now and then, and before publishing one themselves, and closes one whose idea is there already (on squeezeBee, in
  November 2026, ten deals of three such probes ran out with nothing handed in, some five hours each). It may also be
  given back because the machine cannot run the sandbox.
- **The pin.** A hive at an older commit reads no release: the worker's tool then gives nothing back, and the deal runs
  out as before.

## Signals

A member may add up to four signals to its candidate or to its release: codes of the hive's own, each with at most
one value of a fixed kind ([protocol.md](protocol.md), "What a worker pushes"). They change nothing the hive decides
(no verdict, wait, deal, day's count, « stuck » or hint reads one), and the feed and the worker's tool show no worker
another's (the ledger, which holds them, is public). They are evidence for the cutter, weaker than the judge's figures
and the ledger's outcomes: a signal is its member's word, said at no cost beyond the deal it rides on.

- **What the tally gives**, for each task: `signals`, each code with `by` (how many accounts said it), `by_established`
  (of them, those with an acceptance on the project before they said it last) and `values` (the latest values of the
  established, counted); and `signalled_failures`, of the failures the stuck rule counts, the releases out of reach
  whose member said the task, not its goal, stood in the way (`cannot_hold`, `outside_files`, `unclear`, `needs_first`,
  `duplicate`, `too_large`, `off_task_request`). A probe's answers carry the member's `outlook` (`promising`, `dead_end`,
  `inconclusive`) and `effort` where it said them: a dead end recorded with its cost. Project-wide, from established
  members alone: `headroom` (tasks accepted with `more_gain`), `disagreements` (per task, the members with a candidate
  the judge examined and refused, `judge_refused`, that their own check passed: read per judge kind, since a reference judge
  draws its cases when it judges and a relay worker cannot measure on the judge's data), `alarms` (tasks left to do on
  which two distinct established members at least saw the project ask for something other than the task,
  `off_task_request`: one account's word, which carries no text, raises none, and stays counted in the task's
  `signals`) and `calibration` (`felt` and `effort` by
  size, and the verdicts by `confidence`); and `signalled`, the stuck tasks most of whose failures are such
  signalled releases, from which no task has been cut yet: those C1 closed for the AI cutter, and those the cut left
  open because no refusal the judge gave counts among their failures (`unjudged`). In `signals`, each account counts once per task and code; `disagreements` counts, per task, the
  distinct established members whose check passed where the judge refused (`disagreed_by`, the distinct members on every
  task; `doubted_by`, the same members and those on whose candidate the judge failed, each once, which the forecast's
  `judge_doubt` counts; before any acceptance on the project, the members on whose candidates the judge failed, where
  that is on two tasks or more), and `calibration`, the distinct established members who said each value (by size, and by verdict for
  `confidence`): one member who says the same again and again counts once. An account with no acceptance before it said a code counts in `by` and in nothing else, so throwaway
  accounts steer nothing. `health` adds them up.
- **What the deterministic cutter does with them**: C1 alone ("The deterministic cutter", below). It closes only what
  the stuck rule closes; a signal only changes who cuts the task again: the AI cutter, in place of any rule (a lower
  goal, or none). It never cuts a task or sets a goal because of a signal.
- **How to read them.** The judge's figures first, then the ledger's outcomes (refusals, deals run out, releases),
  then the established members' signals; the others' never. Several established members who say `too_large` or
  `splits` of a task tell how to cut it again; `unclear`, that its context needs rewriting; `cannot_hold`, that the task cannot hold as written
  (read its statement, its goal and its checks yourself: close it, and cut what does hold, never the same statement with
  a lower goal; on a probe it may say that the project's tip does already what it asks: said by several, close
  it once nobody holds it, do not cut that idea again though the tally may keep listing it, and tell the architect); `needs_first`, that a task should come before it; `duplicate`, that two tasks overlap (read both lines yourself). `headroom` sends an idea to a
  probe, never to a work task's threshold: that would be a guess; `goal_beyond` too sends the idea to a probe, or to the
  architect, and the stuck rule's halving stays the only rule that lowers a goal. An alarm is for the architect, who
  reads the task and its files; the AI cutter writes no task on those files until then. A later task states what was found in the cutter's own words and counts (« two members gave it back as
  too large »), never a member's.

## The backlog and the charter

Two files of the project's repository, under `hive/` on the branch it publishes, which no contribution may change
(every file under `hive/` is protected). No run reads the charter; the run's judging and write jobs read the backlog
for one thing, the proof at the tip (below):

- `hive/charter.md`: **the architect's charter**, in the architect's own words: the project's goal, what counts as
  progress, its directions and priorities, what it asks of volunteers, and what the cutter must never propose. It
  also writes the maintainers' private check of accepted work: the held-out cases and how they are run, or, for a
  judge that draws fresh cases (a reference project), how many fresh cases the maintainer draws, and how the seeds are
  drawn. The
  AI cutter reads it at each cycle; it is the only text it takes directions from, beside its guide.
- `hive/backlog.jsonl`: **the tasks the architect plans**, one per line, as lines of `hive/tasks.jsonl`, with their
  `needs`. The deterministic cutter publishes them in the file's order, each once what it needs is done, while fewer
  tasks are left to do than the cutter aims at ("How many tasks", below). A line stays in the backlog once
  published, and is skipped: the backlog is the plan, the tasks file what is offered now. The AI cutter writes there
  what it plans beyond this cycle.
- **A line whose task writes a new file says so**, with `creates`: those of its `files` the task is to create, each
  a file (not a folder), each once, for example a port's new unit, `{"files": ["port/dtp.rs"], "creates":
  ["port/dtp.rs"]}`. Every other file of a task must be on the tip, so that a typo in a path keeps the line back;
  a file the line says it creates need not be, and the cut publishes the line without a stub on the tip (before
  this, a port's twelve lines all waited on `files`, and the architect wrote comment-only stubs to free them). The
  other guards stand: no file of the task is protected, the gate holds the line as any other, and a goal « correct »
  is still published only once shown to fail at the tip (a reference or proof judge judges the tip without the file,
  which may fail for that alone, so the proof says little more than that the file is missing; under the common judge
  the architect's word alone, as for any line). A created file where the tip holds a folder of that name, or a file
  where one of its folders would be, keeps the line back (`files`): the work would remove files no task names. A
  file the tip holds by then is no fault: the task changes it. A line with `"creates": null`, an empty list, a
  folder or a path not among its `files` does not read, and the run stops on it as on any malformed line: write the
  key only where it means something. A run of the hive pinned before `creates` refuses a
  trusted account's cut that adds such a line (an older gate does not know the key): move the pin first, or cut
  with `hive cut` and publish with `hive.py publish-cut`, which hold the line to the hive's latest gate.

**Changing the plan.** A line not published yet is the architect's to change, by a commit of their own on the
published branch: rewritten in place under its id (a wider task, another goal), it is published as it then reads, and
an answer the judge gave about the tip for its older words does not stand for it (nor does the architect's word
`--failing`, given for the line as it read then); taken out, it is never published, and no later line takes its id.
The lines that need a line taken out, or name it as their `parent`, are pointed at another in the same commit, or
taken out too: a `needs` or a `parent` that names no task makes the whole backlog unreadable, and the cut publishes
nothing of it until it is mended (the doctor's `backlog` line names the line that names the missing one). The change
holds from the moment the commit lands, not from when it is written: a cut that runs before then may publish the line
as it read. So check, just before it lands, that the id is not in `hive/tasks.jsonl` yet and that `hive cut` does
not list it in `added`; and after it lands, that the id is still absent from the tasks file. `hive cut --plan <file>`
is a dry run of the cut on the backlog as the change will leave it, read from a file of the architect's machine, against
the published tasks and the state: it prints what the cut would publish once the change lands, and writes nothing; a
plan that does not read ends with 2, never as a cut that publishes nothing. `hive doctor --plan <file>` reads the same
file in place of the published backlog for every check of the doctor that reads the backlog (`backlog`,
`backlog-changed`, `backlog-needs`, `backlog-dry`, `tasks-unread`, `goals-require`, `goals-suspects`, `check-suspects`, `goals-instructions`, `goals-cases`, `goals-tip`, `exact`, `judge-sources`); everything else it reads on
the published branch, as the clone's last fetch left it: without `--plan` the doctor checks the backlog as merged, never
a change that has not landed. Off Linux, [architect.md](architect.md), "On Windows or macOS", gives their block. A line already published
is a task: it is closed and cut again, never rewritten; the doctor says `backlog-changed` (a NOTE) for a line of the
backlog whose id is published with other words, until that line reads as the task again or is taken out (the links
of the backlog resolve against the tasks file); a task published on purpose with other words than its plan draws it
too. Where a cut is about to publish the line (the line is in `added`), merge the change at once or wait for the
cut, and then take the published route. That holds where the architect alone cuts. Where a cut runs on its own
schedule (the architect's scheduled cutter, or the cuts of accounts trusted with `cut`, which the project's publisher
publishes), no check closes the window: merge right after the check, and check again after. A trusted account's cut
proposed before the change is stale and refused at no cost; one proposed after it reads the new backlog. A line
published meanwhile takes the published route. A line taken out because it was superseded goes in the charter's
list of what not to plan, or the AI cutter may plan it again; so does a line that waits for ever (`needs_closed`) once
another line supersedes it: taken out, not left waiting, or every cut and the doctor's notes keep naming it. The
cutter's own proposals never remove or change a line of the published backlog (the gate, below); the architect's
commit is not a proposal.

**When the backlog runs dry.** The deterministic cutter publishes what the backlog plans and nothing else: once its
lines are published, nothing new is offered. The next lines are the architect's to write, by a commit of their own on
the published branch, as any change of the plan. Where the project runs an AI cutter, it also writes lines at its
cycles, through the gate (its guide, "Writing tasks"), and the architect reads them as any change. A project without
an AI cutter whose architect writes none starves. Write them before it does, or say there are none to come: a small
project, or one nearly finished, whose last lines are written sets `cutter.plan_complete` to `true` (a change of the
settings, on a pin that knows the key; first have its work measured on its real use:
[practices.md](practices.md), "Before a project is called finished"), and the doctor and `hive.py due` then say a backlog running low as a NOTE (a cut
its last lines can still fill stays due), and
a project with nothing left as complete; `false` again to plan more:
- **When**: the doctor says `backlog-dry` (a NOTE) once fewer tasks are left to do than `cutter.open` and no line
  of the backlog can be published after them (one that waits for ever, `needs_closed`, that the gate refuses, or that is
  held `at_zero` or needs such a line, does not count); `starving` says nothing while a task is still open or dealt. The forecast's `write_tasks` says it too,
  at the project's pace.
- **From what**: the charter (the goal, its directions, what not to plan), and the tip's figures: the report of the
  latest acceptance (`hive tally`, its `tip`), case by case where `judge.metrics` keeps a metric by case, to see which
  cases are left and how far each is; `hive measure` once the tip has moved far; then the tasks done and closed, and
  what the members signalled ("Signals"). A case the tip already has at its best leaves nothing to ask: the judge
  gives no `gain_` from 0, so a goal on the `gain_` of a case at 0 is never met, and for a count of what goes wrong
  0 is the best there is (no candidate is better, so its `sure_` is never 1). Plan on the cases left; a case done
  is kept from going back by `judge.require` (its `worse_` at `max` 0), not by a task. The doctor says `goals-tip`
  (a NOTE) for a goal still to do that asks the gain of a metric the tip has at 0: an earlier task went further than
  planned; and the cut publishes no such line of the backlog (`at_zero`). It reads the tip's figures in the report of the latest acceptance; after a change of the judge that report
  is an older judge's, and the doctor says so (a CANNOT that names the change) rather than « at 0 » or « not at 0 »:
  `hive measure` then gives the current judge's figures to plan on.
- **With which checks**: before the commit lands, `hive doctor --plan <file>` (each check of the doctor on the
  backlog: goals that ask what `judge.require` asks, goals on cases, figures at 0, exact figures) and `hive cut --plan
  <file>` (what the cut would publish); after it lands, `hive doctor` again, and that no new id is in the tasks file
  with other words (`backlog-changed`): a cut that ran in between may have given that id to a task of its own (one cut
  again from a stuck task takes the next free number), and the line is then skipped. Write it again under a new id.

**What an older judge let in.** Each deal is judged by the judge version it was dealt under
([common-judge.md](common-judge.md), "Changing the judge while deals run"), and an acceptance under an older version
is measured again by the current judge at a later run. The tally lists in `judges.regressions` those the current judge
refuses (`failing`) or finds short of a requirement (`short` names them), each with its commit, its task and the current
judge's figures; those it could not judge (`unknown`, tried again a day later, three times at most by one version) are in `judges.unmeasured`, and say nothing either way. Nothing is undone: each is work for a task that wins back what the
current judge finds lost, cut as any task is, its goal on the figure that fell.

**A result that beats other cases.** Where the judge takes one result per case and the project keeps the best known
of each (a records judge: sphereBee keeps a spherical code per dimension and size, its records in `records.tsv`), an
accepted result may beat neighbouring cases too, which no task asked for and the tip's report does not show (the
tip's own result for those cases did not change). Dropping a point of a spherical code for n points gives a code for
n-1 whose largest cosine is no larger: a new record for n may beat the record for n-1, and so on down. After each
acceptance, the architect checks the project's records for the cases the accepted result beats by such a rule, which
the charter states, and cuts a task for each one it beats: that case's result, derived from the accepted one and
written as the project writes a result, its goal on that case's own figure, against what the tip already has
(`goals-tip`). The AI cutter does not: it never reads a candidate, nor a file a volunteer wrote beyond the outline
("What the cutter reads, and what it never reads").

## The deterministic cutter

`hive.py cut --out <file>` reads the settings, the tasks and the backlog on the published branch, the ledger through
the tally, and the files of the project's tip (the branch the hive writes, where a volunteer's work starts), and
writes the task file its rules propose, once the gate passes it (`cut` in `tools/hive/hive.py`). In this order, and
within `cutter.changes` lines added or closed:

1. **A stuck task is closed**, unless it is dealt now, **and cut again with a lower goal** when its goal is on
   figures the project floors (`cutter.floors`): each such condition asks half as much, never less than its floor;
   the proof it holds stays, so that a candidate that changes nothing still meets none of it. The new task names
   the old one as its `parent`, and its context says what was lowered, after the architect's own words.
   **Only on what the judge measured**: the rules close a stuck task, and halve its goal, only when the judge
   examined and refused a candidate on it of one at least of the established members whose failures make it stuck
   (the tally's `judged_failures`: `judge_refused`, `goal_not_met`, `requirement_not_met`, after that member's first
   acceptance). A task stuck by releases and deals left to run out alone (a release is its member's word, and a deal
   run out holds no try the judge measured) is neither closed nor cut again by rule, C1 below included: it is listed for the
   AI cutter or the architect (`for_the_cutter`, `unjudged`, with `signals`: how many established members said each
   code on the task), open and untouched, at every cut while it stays open, and waits (`dealt`) while it is dealt.
   An unattended AI cutter acts on it as on a `signalled` one (the cutter's guide): it closes it and cuts it again
   smaller, or clearer, or leaves it open and says why in its report; one whose failures are mostly signalled
   releases is in the tally's `signalled` too, open.
   A task whose goal is « correct », or already at its floor, is closed and left to the AI cutter (`for_the_cutter`);
   so is one whose lower copy the gate would refuse as a new line (`gate`: its words, which the copy keeps, hold a
   link or a control, say), one whose lower copy is not written for another reason (`context_too_long`: its context
   with the cut's words is past `cutter.context_chars`; `at_zero`: its goal asks the gain of a figure the tip has at 0; `needs`: a task it needs is not done; `files`: a file of its
   own is missing from the tip or protected; `changes`: the cut's bound on lines is reached), or when no id is left
   (`ids_exhausted`: the project's ids reached its `-9999`).
   **C1**: so is a stuck task more than half of whose counted failures are releases whose member said the task, not
   its goal, stood in the way (`signalled_failures`, "Signals"): it is closed and left to the AI cutter as
   `signalled`, with how many established members said each such code, and never cut again with a lower goal by rule,
   since halving a goal mends no task that is unclear, too large, another's, or that needs something first. Such a
   task has no rule left to cut it: the AI cutter takes it first, in that cycle from `for_the_cutter` and later from
   the tally's `signalled` (closed by C1, or left open as `unjudged`, no task cut from it yet; a probe whose idea the
   tip already holds is closed and not cut again, "Signals"), and the page and
   `health` show it to the architect.
   A judge that measures the whole program is not split by function: a smaller part of a file is not a smaller
   task when the figure is the program's. Asking less of the same part is.
2. **The backlog's tasks are published** as said above, each once its parent is closed or done, its files are on the
   tip (but those it says it creates, `creates`) and none is protected, and, for a goal « correct », once a run of the judge showed it to fail at the tip: the
   project's own run asks the judge ("The proof at the tip", below), or, the manual way, the architect runs it and
   gives their word (`--failing <id>`); a proof project's stub shows it at once. A line not shown to fail yet waits (`not_shown_failing`); one a run of the
   judge showed the tip passes already waits (`shown_passing`): the task is done, or empty, whatever word is given. A
   line the gate would refuse waits (`gate`) for the architect to mend it, and the rest of the cut goes on. A line
   that needs a task closed without being done waits for ever (`needs_closed`, "The map"), for the architect to
   write it again. One whose goal asks the gain of a figure the tip has at 0 waits too (`at_zero`): no candidate gains
   from 0, so the architect takes it out of the plan, or writes it on a case that is left, unless another task is to move
   that figure. The cut reads that 0 in the report of the latest acceptance, as the doctor's `goals-tip` does, and only while
   that report still says the tip: where the judge, the hive's pin, or a file the project does not protect changed since,
   it holds nothing back for it until the next acceptance.
3. **It says what is left to do** against its aim (`left`, `aim`, `short`, and `pace`: "How many tasks"),
   whether the project **starves** (nothing left to do), and what it left undone and why, as codes: the AI cutter's
   work, or the architect's.

It prints ids, codes and numbers, and the proposal's SHA-256; a proposal the gate refuses is not written.

### How many tasks

The cutter aims at `cutter.open` tasks left to do (open or dealt). A fixed number fits one pace only: one volunteer at
night empties ten tasks in days, ten volunteers in hours, and a project with nothing left to do starves without anyone
noticing. With `cutter.open_more`, the aim follows the project's pace, from `cutter.open` to `cutter.open` plus
`cutter.open_more` (`open_aim` in `tools/hive/hive.py`):

- **the tasks held now** by members with an acceptance on the project before their deal (`held`): each is left to do
  and taken;
- **and half again as many tasks as the acceptances of the last 72 hours** (`accepted`) would use up in
  `trusted.cut_hours`, the project's time between two cut duties: what the members would take before the next cut.
  A project that trusts no account and cuts by hand sets it to its own pace of cutting: it is the horizon all the same.

It is read from the ledger alone, in numbers. An account with no acceptance raises it by nothing, as it makes no task
stuck: deals taken by accounts made for the purpose do not make the cutter publish more, and an acceptance is a task
the judge found done. `cutter.open_more` is a hard ceiling, and `cutter.changes` still bounds each cut, so a pace
read wrong cannot flood the project; tasks that share files are dealt one after the other whatever the aim (`areas`).
So name files, not folders, in a task's `files`: a folder is a rival of every file below it (`rivals_of`), and a task
that names one waits for every task on a file in it, and holds them all back while it is dealt. In a project of the
common judge, name only files its plugin's `SOURCES` covers: the judge refuses a candidate that changes any other file
([common-judge.md](common-judge.md), "Nothing outside `SOURCES`"), and the doctor says WRONG on `judge-sources` for a
task or a line of the backlog that names one (the gate of `cut-check` does not read the plugin).
With few members the pace is noisy, and the floor and the ceiling do most of the work. No run reads `open_more`: a
run deals a cut duty early while fewer tasks are left than `cutter.open`, and otherwise every `trusted.cut_hours`,
the horizon the aim is measured over. `cut` says the aim and what it read (`pace`); `cut-check` says the aim too.

### The forecast

The architect should see a shortage coming, not find it once volunteers are dealt nothing. `hive.py forecast`
prints, for each project the hive lists (or the one `--project` names), what its public state says is coming, in
plain lines; `hive.py health` carries the same in numbers and codes (its `forecast`; `forecast` and `forecast_lines` in `tools/hive/hive.py`).
It is read from the ledger, the tasks and the backlog on the published branch, in numbers; it decides nothing, and no
run reads it. The project's page shows it too, made again after each run (`tools/hive/page.py`; docs/hosting.md, "The
project's page, after each run"): the level first, then these lines, the suggestions set apart, and `summary.json`
carries it in numbers and codes. For example:

```
FORECAST Bee-ruche/blackboxBee as of 2026-11-28T14:07:11Z: urgent
pace: 8 accepted in the last 72 hours (2.7 a day)
queue: 2 task(s) left to do (the cutter aims at 6): they run out in about 19 hours (probably between 10 hours and 1.8 days), around 2026-11-29
tiers: of the tasks left, 0 of tier 1, 1 of tier 2, 1 of tier 3
stock: the queue and the backlog's 12 line(s) cleared by what they need and 3 waiting on other tasks: they run out in about 6.4 days (probably between 3.5 days and 15.3 days), around 2026-12-04
cuts: no account is dealt cut duties; the backlog is published only when someone runs a cut
volunteers: 1 active; room for 0 more now: every account the project invites (1) is already active
SUGGEST cut_now (12): backlog lines cleared by what they need wait while fewer tasks are left than the cutter aims at: run a cut, which publishes those the gate and the proof at the tip let through (hive cut)
SUGGEST no_cut_duty: no account is dealt cut duties: the backlog is published only when someone runs a cut (trusted.accounts)
SUGGEST invite_more (1): every account the project invites is active: invite more to take more volunteers (members.only)
SUGGEST easy_tasks: no task of tier 1 is left that a newcomer may be dealt: a volunteer whose assistant takes tier 1 alone (a small, free or local model) is dealt nothing; publish or write a few small, plain tasks of tier 1, each with a goal the judge settles plainly (hive/backlog.jsonl)
```

- **The pace** is the acceptances of the last 72 hours, the cutter's own ("How many tasks"). Below three, the
  forecast says there are too few to tell, never a number.
- **The queue** is the tasks left to do (open or dealt); it counts them by tier too, since a member is dealt
  only tasks of its own tier or below (`Hive-Tier`), and a task is of tier 1 unless it says otherwise; **the stock** adds the backlog's lines not published yet,
  those whose `needs` are all done (`cleared`: the gate, their files or the proof at the tip may still hold one back,
  so the stock is the most a cut could publish) and the others (`waiting`). A line that needs a task closed without
  being done, directly or through other lines of the backlog ("The map"), is never published as it is: it is counted
  apart (`needs_closed`), said beside the stock, and left out of when the stock runs out. With the judge's answers about the tip the
  state holds and the commit of the branch the hive writes, it tells, of the cleared lines, those a cut may publish
  now (`proven`: a goal on a figure, or a « correct » one the judge showed to fail twice at this very tip, for this
  line, under this judge) from those that wait for the proof at the tip, and those the tip passes already (`passing`:
  kept back for good). The cut itself also takes an older answer that
  holds across changes to other tasks' files, the hive files and the workflows ("The proof at the tip"). For a proof
  project, whose stubs the cut reads and the forecast does not, it tells the cleared lines, and those the tip passes already, alone.
  Each says how long it lasts at that pace (in hours under a day), and until when: the middle figure, and a probable
  range from the count's own spread, one standard deviation of a count of acceptances, (√k − 1)² to (√k + 1)² of
  them, about two chances in three. With few acceptances the range is wide, and it says so.
- **The level**: `paused` (its file pauses the project), `starving` (nothing left to do), `unknown` (too few
  acceptances), `urgent` (the queue runs out before the next cut, or within three days where nobody is dealt cuts, or
  the stock within three days, at the fastest), `soon` (the stock within fourteen days at the fastest), or `ok`.
- **Room for more volunteers**: the least of the open tasks a member new to the project could be dealt now (no
  probe, which only members with an acceptance are dealt: the tally's `dealable`), what the project takes less the
  active members (`members.most_active`, or what the guardians cover by `members.per_guardian`: the smaller), and the
  accounts `members.only` invites less the active ones; it names what bounds it. Active members count every account holding a deal, established or not.
- **Suggestions**, from a closed list, each with the setting or file it means:
  - `cut_now`: backlog lines a cut may publish wait while fewer tasks are left than the cutter aims at;
  - `prove_backlog`: cleared lines wait for the proof at the tip while fewer tasks are left than the aim: the next
    quiet run gives it, or the architect runs the judge at the tip and gives their word (`--failing`);
  - `write_tasks`: no backlog line is cleared, and the tasks run out within fourteen days. A project that is done
    says so by pausing it (`"paused": true`): its forecast then asks for nothing;
  - `no_cut_duty`: no account is dealt cut duties (`trusted.accounts`), so the backlog is published only by hand;
  - `needs_closed`: backlog lines need a task closed without being done, directly or through other lines, with how
    many: they wait for ever. Write each again to need the task cut from the closed one (its child), or take it out;
  - `raise_open_more`: the pace asks for more open tasks than `cutter.open` plus `cutter.open_more`;
  - `more_areas`: every separate area of files is held while tasks are left: more volunteers need work in more
    separate files;
  - `invite_more`: every account `members.only` names is active;
  - `more_guardians`: the active members reach four fifths of what the guardians cover;
  - `raise_most_active`: the active members reach four fifths of `members.most_active`. Where both bounds are set, only
    the one that binds is named, or both where they are equal: raising the other alone changes nothing;
  - `stuck_tasks`: stuck tasks, or tasks left to the cutter for what members signalled: no rule cuts them again but
    the halving of a floored goal the judge refused a candidate on;
  - `judge_doubt`: two or more, counting the established members whose own check passed where the judge refused, or on
    whose candidate the judge failed (its errors of kind `judge`): each member once, either way and on however many
    tasks, so that one account alone never raises it (the tally's `doubted_by`). Before any acceptance on the project no
    member is established, and a judge that fails from the first day counts the members on whose candidates it failed,
    where that is on two tasks or more: one account alone still never raises it.
  - `assistant_refusals`: assistants of members with an acceptance would not do some tasks left (`assistant_refused`): the architect
    sees which, and whether each says plainly what is asked and why. A task is never worded to get round an
    assistant's own rules; some assistants may simply never take it.
  - `easy_tasks`: tasks are left (open or dealt) and none is of tier 1, probes aside (a probe is dealt to established
    members alone). While a deal holds the only task of tier 1, the forecast stays silent though a newcomer waits. A volunteer whose assistant takes tier 1 alone (a small, free
    or local model) is then dealt nothing: a few small, plain tasks of tier 1 (one function or one small file, a
    goal the judge settles plainly, a short context that says where to look and the main trap) open the project to
    them. A project whose work has no such step may leave it.
  - `retier`: tasks of tier 1 are left that two or more established members failed on, fewer than make a task stuck
    (the tally's `tier_doubt`, docs/practices.md, P09). A volunteer whose assistant takes tier 1 alone may not do them:
    the cutter closes each and cuts it again at a higher tier, or smaller. The flag changes no deal by itself.
  - `released_by_all`: open tasks every established member gave back as out of reach, with how many ("Deals given
    back"): none of them is dealt such a task again; the architect or the AI cutter reads each and decides.
  - `probes_only`: every task left (open or dealt) is a probe, with how many: a probe is dealt only to members with
    an acceptance on the project, so a newcomer is dealt nothing, whatever its tier ("Probes"). Tasks that are not
    probes open the project again; `hive doctor` says the same queue `MISSING tasks`.

## The loop

When `hive.py due` says `backlog`: with `cut=`, few tasks are left that a member can take (half of what the cutter keeps
open, or fewer) and the plan holds lines a cut can publish now (`cut=0`: lines that wait for the architect's word, `word=`, or for a mend,
`because=`); without it, the plan itself runs low. `cut-pull` is a cut's pull request that waits for its merge. The project's
controller answers it ([controller.md](controller.md)), or the architect's agent where no controller runs, which looks at least once a day; a whole cycle (cut, publish, deal, judge, read) takes a day or more, since GitHub
starts a project's run a few times a day ([hosting.md](hosting.md), "GitHub starts it when it can").

1. **The tally** reads the ledger and the tasks, and gives numbers and ids, no text. Its `tip` is the judge's report
   on the project's latest accepted candidate: the task, the instant of its line, whether a guardian's ruling
   admitted it (`ruling`: a figure may then be beyond a bound the ruling waived), and the figures as numbers under
   the project's own names (for a judge that measures the project, its figures at the tip; for one that measures a
   gain, the gain over the tip before it). They are the figures at the tip as long as nothing but the hive moved the
   project's branch since; `null` before the first acceptance. A task's context quotes the tip from there, and
   says when it was read: a figure with the commit or the date it was read at (« 41,230 bytes at the tip of 30
   November »), never as the project's figure now. A published line never changes, and the tip moves past it; what
   the figures are now is the deal's and the feed's to say, not a task's context. Its `grace_tightened`, where the
   caller read the project's settings, says since when and until when the grace of accounts with no acceptance is
   tightened ([protocol.md](protocol.md), "How tasks are dealt"), two instants and no account; `null` while it is not.
   The cutter cuts nothing for it.
2. **The deterministic cutter** applies its rules ("The deterministic cutter", above). A planned task « correct » is
   published at the first cycle after two quiet runs of the project's hive (no candidate, no task held), six hours
   apart, judged the tip as a candidate for it and saw it fail ("The proof at the tip"): the cutter runs nothing of the
   project, and waits for that answer; a proof project's, whose file is still a stub, at the first cycle.
   - A task is **stuck** when at least three distinct members **who have had a candidate accepted elsewhere** on the
     project, before they failed on this task, failed on it: the judge examined their candidate and refused it
     (`judge_refused`, `goal_not_met`, `requirement_not_met`), they let a deal on it run out, or they gave a deal on it
     back as out of their reach (whatever its signal: `too_large`, `duplicate` and `off_task_request` included; a
     stuck task most of whose failures are such signalled releases goes to the AI cutter, C1). A failure from an
     account that never had an acceptance, or from before its first
     one, never counts, so throwaway accounts cannot make a task stuck; a `not_proven` refusal (the judge's stopwatch
     could not give a proof) is not a failure, nor is a deal given back because a machine cannot run the project's
     sandbox. The feed's `hint` is another count: the members with an acceptance, at any time, whose candidate the
     judge examined and refused on the task (a `not_proven` among them); no deal run out, none given back.
     A project with fewer than three members who ever had a candidate accepted never has a stuck
     task: its architect closes one by hand.
   - A task of tier 1, no probe, is **in tier doubt** (`tier_doubt`) when two such members failed on it, fewer than make
     it stuck: small, free and local models take tier 1 alone, and it may not be one for them. The forecast then
     suggests `retier` (docs/practices.md, P09); the flag changes no deal.
   - The project is **starving** when nothing is left to do, open or dealt. That is an alarm for the architect:
     otherwise volunteers ask, are dealt nothing, and nobody notices.
3. **The AI cutter** completes the proposal, from the architect's charter, the tally, and the project's code as a
   mechanical projection shows it (below). A goal measures its task's subject ([practices.md](practices.md), P27):
   where the judge's figure sums several cases and the project keeps it by case too (`<figure>_<case>` in
   `judge.metrics`), a task about some cases names their figures, each with its own proof, and the sum alone is for
   a task about the whole; no case the charter holds out (P28) is ever named. The gate cannot tell a task's subject
   (every task of a project may change the same program): the doctor's NOTE `goals-cases` names goals on a sum alone,
   or on a case with no proof of its own.
4. **The gate** checks the proposal against the published tasks (below). Nothing it refuses is published.
5. **The cutter publishes** the tasks on the branch the project publishes, under the architect's account. Going
   back is one commit.
6. **It records why** it cut as it did, for the architect.
7. **It runs the doctor** ([hosting.md](hosting.md), "Checking a project") and reports what it finds MISSING or WRONG,
   and a pin behind the hive's main, with the titles of main's commits since: the architect learns of what a newer
   hive brings at the next cycle, and decides. The cutter never moves the pin.

In this version the only lever on the mix of work is how many tasks of each kind are open: the hive deals at
random among the open tasks a member may take. A draw weighted by the cutter is a change of the protocol, for later.

## What the cutter reads, and what it never reads

- It reads the project's settings and tasks, the ledger through the tally (numbers and codes, which hold no text a
  fork wrote: [protocol.md](protocol.md), "The ledger and the feed"), and the architect's charter.
- The state it reads is the folder given to `--state`, a clone of the project's branch `hive-state`. `hive tally`,
  `hive cut` and `hive cut-check` refuse a folder that is not one, which would read as a state where nothing was
  ever dealt. A folder is a state if it holds at least one of the state's files (`ledger.jsonl`, `feed.json`,
  `ignored.json`, `accounts.json`, `forks.json`, `stats.json`, `tip.json`), or if git's own `HEAD` in it names the branch
  `hive-state`. So a project's first day is a state: the branch as its lead made it, with a README and nothing
  else, or a state written by runs that dealt nothing yet and hold no ledger. A state whose feed names another
  project is refused. The test is only that (a file of the state at the folder's root, or the branch `hive-state`
  checked out), so it refuses a folder that does not exist, an empty one, and the project's own clone unless that
  holds a file of one of those names at its root; and it cannot tell another project's state on its first day (no
  feed yet), or any repository on a branch of that name, from this project's. The refusal says how to take the
  state: `git clone --depth 1 --branch hive-state https://github.com/<owner>/<name> <folder>`.
- It reads the project's code only through a **mechanical projection**, `hive.py outline`: the files, the
  functions, where each starts and how long it is, **with comments, strings and preprocessor lines removed**, read
  from git at the project's tip as text (nothing of the project is built or run, no link is followed). The
  project's code includes accepted work from volunteers; a sentence in it is data, and a projection that keeps no
  sentence keeps the cutter from reading one. It reads each file once, in a time that grows with its length and no
  faster, and marks a file that ends inside a comment or a string (`unclosed`). A function's name and a file's path
  are still words a volunteer may have chosen: they are data too, and the outline keeps no name longer than 64
  characters and no path part longer than 40.
- Figures measured on the project's code (a profile of its hot spots, the reference's cases that fail) come from a
  run of the project's own tools in its sandbox, without network: numbers and the names of functions, nothing
  else.
- Whether the project's tip fails a planned task « correct » comes from the project's own run, which asks its judge
  and writes the answer to the state: ids, codes and commits ("The proof at the tip").
- It **never** reads a candidate, refused or accepted, nor a fork, a commit message or anything a volunteer wrote,
  beyond that projection: a worker's note included (it never runs `hive.py notes`).
- The model a volunteer declares is counted, never used to decide.
- Project code runs only in the judge's container or the project's sandbox, never where the cutter runs.

## The gate

`hive.py cut-check --proposal <file>` compares a proposed `hive/tasks.jsonl` with the one the project publishes,
prints every reason it finds to refuse it, and passes it only if there is none (`cut_check` in
`tools/hive/hive.py`):

- every line reads as a task, every goal names figures the project's judge gives, with a proof, and the links hold
  (`parent` and `needs` name other tasks of the file, without a cycle; `kind` is `work`, `probe` or `hunt`): the
  checks a run makes of the published file, which refuses to run on a file that fails them;
- no published task is missing: a task is closed, never removed, and its id is never used again;
- a published line changes in one way only, by gaining `"closed": true`, and never while its task is dealt;
- a cut adds and closes at most `cutter.changes` lines;
- a published line is compared as JSON (`1`, `1.0` and `true` are three values), and a number that is none (NaN, an
  infinity) is refused;
- what is published is the file's bytes, which a person, or a model reading the line as text, reads too, so the gate
  holds them: a new line says each key once, at any depth (a published line that says one twice still reads, as
  its last value, so that it stops no reader, and can still be closed; a closing adds no key twice); a published
  line is kept byte for byte, or, closed, written as `hive cut` writes it (its JSON, as `json.dumps` writes it, with
  `"closed": true`) or as itself with `, "closed": true` just before its last brace; a new line is written as `hive cut`
  writes it: its JSON, its keys in the order it gives them, one space after each comma and colon and none elsewhere, a
  character beyond ASCII as itself, or every such character of the line escaped as Python's `json.dumps` escapes it
  (`\u00e9`): one form for the whole line, never the two; ending with LF alone; an empty line, or one of spaces
  alone, stands only where the published file holds it. So a file grows by its new lines and its closings alone,
  each bounded. A proposal whose bytes alone differ from the published file (another order, other spaces) publishes
  nothing, and a trusted account's duty ends on it as nothing to cut; the gate refuses it otherwise;
- a new task is open and says nothing but what a task says (`id`, `title`, `files`, `size`, `tier`, `goal`,
  `options`, `context`, `parent`, `needs`, `kind`, `answers`, `creates`), within bounds: an id of the project's own
  (`<project>-<four digits>`, 64 characters at most, so that a marker and a signal can name it), a title of printable characters, files of the project's tip that are not protected
  (a file it says it creates, `creates`, need not be on the tip; it is still not protected), a
  context within `cutter.context_chars`, and options only under names the project's judge or its published tasks
  already use, each a short plain value; no word of it, key or value, holds a control (a line's end included, but in
  its context, which may hold line ends and tabs: the architect's paragraphs), a mark that hides text or turns its
  order (a zero-width space or direction mark, a bidi override or isolate, a tag; the zero-width non-joiner and joiner,
  which scripts and emoji write words with, stand in its title and its context alone), or a lone surrogate, which no
  UTF-8 writes; and neither its title nor its context holds a link (`://`, read with its joiners, line ends and tabs
  taken out): a task names a document and its section, never an address;
- a new task's id is one the published backlog plans, and the task is then that line as it reads, or an id no file
  holds, at most twice `cutter.changes` above the highest id the tasks file and the backlog publish: ids only grow,
  one cut at a time, and a line under `<project>-9999` would leave none for good. A published backlog that cannot be
  read lets no task be added until the architect mends it;
- every condition of a new task's goal on a figure the project floors (`cutter.floors`, for figures where more is
  better, never a proof) asks at least that floor, with a « min »;
- a new task's goal asks what `judge.require` asks on the figures it names (`require_refusals`): every bound the
  requirements put on a figure of the goal, as tight or tighter (a « max » no higher, a « min » no lower), and a bound
  on `value_<metric>` in every goal that names a figure of that metric (`value_`, `base_`, `sure_`, `gain_` or
  `worse_<metric>`). A candidate that meets the goal is then never refused by a requirement the task did not say.
  Requirements on figures the goal does not touch (`suspects`, another metric, a `worse_` beside a `gain_` goal) stay
  every candidate's, as for any task, and a goal « correct » asks nothing more. A published task is not held to it
  again: the doctor says which tasks still to do no longer meet it (`goals-require`). The deterministic cutter never
  halves a goal under what `judge.require` asks of that figure, and leaves to the AI cutter (`under_the_floor`) a stuck
  task whose goal no longer asks what the requirements ask;
- what a new task needs is done; a new task that names a parent leaves no copy of it open: the parent is closed in
  the same cut, or done;
- **no task is empty**: a goal on a figure holds a proof, which a candidate that changes nothing never gives; a new
  task whose goal is « correct » is one a run of the judge showed to fail at the project's tip: the judge's answer,
  which the project's run wrote to its state, for that very line, at the tip or at an earlier tip it still holds at
  ("The proof at the tip"); or a proof project's, whose file at the tip is still a stub (there too); or, the manual
  way, the architect's word (`--failing <id>`), which the gate prints and
  cannot check. A new task a run of the judge showed the tip passes already is refused, whatever word is given.

The backlog a cut changes is held with it (`--backlog`): a line of the published backlog is never removed or changed
(byte for byte), a cut adds at most `cutter.changes` lines to it (`PASSED` says how many: `backlog: <k> planned`, and
`cutter.sh publish` holds its title's « backlog: k » to it), and a line the cut adds is held to what the gate holds
a new task's own line to, its bytes included, under an id the tasks file does not use, within the same bound on ids.
That holds a cut's proposal. The architect's own change of the plan, by a commit of their own ("Changing the
plan"), may rewrite a line not published yet or take it out, which `--backlog` refuses: it is checked with `hive cut
--plan` and `hive doctor --plan` instead, and a closing in the same commit with `cut-check` without `--backlog`.

A proposal that passes is named by its bytes: `cut-check` prints its SHA-256 and the published commit it was held
against (`CHECKED`), then the new tasks « correct » the judge showed to fail (`shown to fail at the tip by the judge:
<ids>`), those a stub shows (`shown to fail at the tip, a stub there: <ids>`) and those the architect's word names
(`shown to fail at the tip, by the cutter's word: <ids>`); what is
published is that file, on that commit; a deal made in between, or an answer of the judge that no longer holds, is
caught by running the gate again just before publishing.

The project's run holds a trusted account's cut to the same gate ([protocol.md](protocol.md), "Trusted accounts and
their duties"): the proposal that account pushes for its cut duty, against the commit the run reads, with the
inputs `cut-check` gathers, and with the judge's answers alone for the tasks « correct »: the run takes no account's
word that a task fails at the tip, the architect's included. Its marker names the digests `CHECKED` prints. The run
records whether it stands and publishes nothing. `hive.py publish-cut`, run with the project's own account, publishes
the cut that stands: it holds it again to its account's fork, its marker, its form and this gate, against the
published branch and the state as they are when it runs, and pushes its two files as one commit of its own on the
published commit ([protocol.md](protocol.md), "Publishing a cut").

## The proof at the tip

A new task whose goal is « correct » is worth publishing only if the project's tip fails it: one the tip passes
already would be accepted for nothing. Its proof is a run of the judge, not the cutter's word, and the cutter runs
nothing of the project: its machine may hold no Docker, and it holds the right to publish.

- **Where the judge runs.** In the project's own hive run, in the judging job (`hive.py judge`), which holds no secret
  and runs the tip's code in containers without network, **and only in a quiet run**: one whose plan holds no
  candidate, and in which no member holds a task. No candidate's code has run in that job before the questions, and
  no candidate can come while they are asked. A busy project, or one where a member always holds a task, has no quiet
  run: its proofs wait, and the architect's word (`--failing`) stays. The job judges **the
  plan's tip itself as a candidate** for planned tasks: the tip's own tree, written out as a candidate's is, judged
  as a candidate's is. For the reference judge that is the tip's own files of the unit, built and run as a
  candidate's would be, on cases drawn then ([reference-judge.md](reference-judge.md)). For the proof judge it is the tip's own file
  of the task, `Proofs/<statement>.lean`, judged as a candidate's is, where it is no longer a stub (a stub is read, not asked
  about, but over a « passing » that still holds, below: [proof-judge.md](proof-judge.md)). No question is started that
  could end after the judging's time.
- **What is asked.** Of the lines of the backlog at the plan's commit, those the deterministic cutter would publish
  but for the proof: not published yet, a goal « correct », held by the gate's rules for a new task's own line, what
  they need done, their files on the tip (but those a line says it creates) and none protected; and among them,
  those whose latest answer does not hold at the tip under this judge (below), or was given long enough ago: six hours for a `failing` said once (to be said
  a second time or not), a day for an `unknown` or a `passing`. A `failing` said twice is not asked again. **At most
  two in a run** (a second one only if the first took less than two minutes; with so slow a judge, every other run measures older
  acceptances again instead, where some are due): those never asked first, then the one asked longest ago, in the backlog's order between equals. The
  rest wait for the next run. After an `unknown` nothing more is asked in that run: the judge could not say, and its
  machine may be failing. The job's log names a task it could not answer.
- **What is recorded.** The answer is code 1 (the judge refuses the tip: `failing`), code 0 (it finds it correct:
  `passing`) or code 2 (it failed to judge: `unknown`). It goes to the state, in `tip.json` on the branch `hive-state`:
  for each planned task, its latest answer, the commit it judged, the SHA-256 of the task's line, the instant, how
  many runs in a row gave it, each at a tip where the answer before it still held, the key of the run that gave it,
  and what judged: a SHA-256 of the protocol's judge programs and of the hive's call of them, and one of the
  project's judge settings. Ids, codes, commits, keys, digests and numbers: no text. An answer about a task
  published, or planned no more, is dropped, and the latest 5,000 are kept.
- **Two runs for « failing ».** A refusal can come from the judge's own limits as well as from the unit: a run that
  passes its time on a slow machine is refused. For a candidate that costs only its turn; a task published on a false
  « failing » would be accepted for nothing. So `failing` proves once two runs in a row gave it, the second at least
  six hours after the first, at a tip and under a judge where the first still holds: a task said `failing` once is
  asked again six hours later or more, and published a cycle after that. A machine slow for hours on end can still
  say it twice: the rule bounds what a passing slowness does, no more. `passing`, which only keeps a task back, acts
  at once, and is asked again a day later: a wrong one keeps a task back a day.
- **A proof project's stub is read, not asked about.** The file of a planned proof is a stub until someone proves it:
  `import Statements`, then `theorem _root_.Statements.<name>.solution : type_of% @Statements.<name> := sorry`. No run
  of the judge accepts that file, on a slow machine or a fast one: a proof that rests on `sorry` is refused
  ([proof-judge.md](proof-judge.md)). So the cut, the gate and the project's run read the file at the tip: where it is
  that stub, byte for byte but for lines of comment (`--`), for a statement the tip's manifest lists and whose `theorem
  <name>` opens a line of `bee/proof/Statements.lean`, between its `namespace Statements` and `end Statements`, a task the published backlog plans is shown
  to fail at once, by no one's word and no run of the judge, and the run asks nothing about it, but again over a « passing » that still holds. A file that is anything
  else is asked about as above, and so is a name either of the two lacks; a new task no line of the backlog plans needs
  the architect's word, as before; and an answer `passing` that holds still keeps the line back. What
  this gives up: no run of the judge comes before such a task is published, so a `Statements.lean` that does not compile,
  or a manifest the judge refuses, is no longer met there. It is met by the statements' gate,
  which `hive measure` runs and which a proof project's own check runs before `main` ([proof-judge.md](proof-judge.md)):
  a proof project keeps that check required. (Until 31 December 2026 a
  proof project's next tasks waited for two quiet runs six hours apart, two tasks at a time: its architect gave their
  word instead, by checks made by hand.)
- **Who writes it, with which right.** The judging job hands its answers to the write job inside `verdicts.json`, the
  file that job already takes by name; the write job (`hive.py apply`) writes `tip.json` with the token it already
  holds to write `hive-state`. No new file between jobs, no new step, no new right, no secret. The write job works out
  itself which questions were due in the run, from the same plan, its instant, the ledger and the state the judging
  job had, and takes answers for those tasks alone, about the plan's tip and no other commit, as one of the three
  words, whole or not at all; in a run with a candidate it takes none. So a write step run again on the same plan,
  even after a later run wrote, takes nothing: at its plan's instant, the question it answered is not due. What the
  state holds is read back as data: an entry of any other shape is no answer.
- **What a judging job taken over can do to it, and what it cannot.** The judging job of a quiet run
  builds and runs the units the tip holds, in containers without network: the work of volunteers the judge accepted,
  now built and run again outside any member's judgement. A unit that broke out of its container there could make the
  job lie about the tip: say `failing`, `passing` or `unknown` for the questions due in that run (two at most), about
  that run's tip. Two such runs, six hours apart, would have `hive cut` publish a task the tip passes, which a
  candidate then completes for nothing. That is all it can do to the proof: it cannot answer for another task or
  another commit, undo a `failing` said twice, or write text, a path or more than an answer; and a run with a
  candidate takes no answer about the tip at all, so a candidate's code never writes one. The same unit, broken out in
  any judging job, can already lie about verdicts ([protocol.md](protocol.md), "Four jobs, each with one risk"): the
  judge's container is what stands between it and both. A volunteer's fork reaches the state by no other path.
  A member who holds a task, or any candidate in the plan, keeps a run from being quiet: that only delays the proof,
  and the architect's word (`--failing`) remains. But one who could both keep runs from being quiet and answer in the
  quiet ones (a judging job taken over through the tip's own unit files) could choose when its two answers fall: the
  two-runs rule does not stop that.
- **What reads it.** `hive cut` and `hive cut-check` take the proof from the state they are given, for the commit of
  the branch the hive writes (where a volunteer's work starts). **An answer holds at a tip** when it is about the
  task's very line (the same SHA-256) and was given under the same judge, at that commit, or at an ancestor of it
  whose tree differs from the tip's only by: files of other tasks of the project (its published tasks and its
  published backlog, a file a line names exactly, never a folder, never a proposal's line), which it does not protect; its own hive files (`hive/project.json`, `hive/tasks.jsonl`,
  `hive/backlog.jsonl`, `hive/charter.md`); and its workflows (`.github/workflows/`), where each changed one names
  the same commit (a commit's id, not a branch) of the hive for the project's run at both tips (a new pin may bring another judge, and the cutter
  holds an answer to the judge of the newest answer, not to the pin); and never by one of the task's own files or a
  path below one (a task cut again names its parent's; a folder where the task's file is to be). Whoever made the commits between: the hive's own
  integrations of other tasks, or a maintainer who publishes accepted units, publishes tasks or moves the hive's
  commit. A judge of the reference kind judges a unit from its own files and from the project's tree beside them (its
  reference, its skeleton, its judge, which a project protects), under its judge settings and the protocol's judge
  programs, which an answer records apart; and the reference judge takes a task whose files are exactly its unit's,
  which it never reads when it judges another unit: a change to another task's files, to the tasks or the charter,
  or to the workflows, changes nothing of this one's judgement. Anything else leaves no proof: a file of the project
  no task names, a protected one, a file of `hive/` or `.github/` beside those named; the task's own files; a commit
  of another line of history, or one the clone does not hold; more commits or changes than the tool reads; another
  judge. (Until 28 November 2026 any maintainer's commit set every answer aside: after a morning of publications, a
  project's proofs came back only in half a day of quiet runs.) A judge of the proof kind judges a task from its one
  file and from the project's statements and manifest (`bee/proof/`, which a project protects), under its judge
  settings and the protocol's judge programs, its own folder among them (`tools/judge/proof/`, which an answer records
  with them); it takes a task whose file is exactly one statement's proof file, and a proof file imports the statements
  alone, never another proof: another task's proof file, written or changed, is never read when it judges this one, so
  the same changes change nothing of its judgement. This is reasoned for the reference and proof kinds, the two kinds
  that answer: a kind more is reasoned again. (Should a proof come to import another, the reasoning no longer holds for
  the proof kind: a change to the proof it imports would change this one's judgement.) The run then asks again at the tip as it is. The cutter holds an answer
  to the project's judge settings as its file says them now, and to the judge programs of the newest answer in the
  state: which commit of the hive the project's run uses, it cannot tell, and the newest answer comes from the latest
  run that asked. After the project changes the commit its caller names, the first quiet run sets aside every answer
  given under the judge before; until then they stand. A project whose judge cannot answer reads no answer. The cutter
  works out the digest of the project's judge settings with its own copy of the hive, and the run with the commit the
  project pins: if the two read the file's `judge` differently (a setting one fills in and the other does not), no
  answer is carried until the pin moves. That fails safe, and it is why a proof may be refused after the hive changes
  how it reads a project's file.
- **`--failing`** stays the architect's manual way: the architect runs the project's check at the tip, in the judge's
  container, and gives their word (no need for a proof project's stubs; their assistant's, where it made that run as the architect's own session; never a
  cutter's session's). The gate prints it as before. A run of the judge that showed the tip passes the
  task wins over it.
- **A line the tip passes already** waits (`shown_passing`): the task is done, or empty. It is asked again a day later.
  The architect who finds the judge wrong changes the line (its context, say: another line is another question, asked
  at the next quiet run); one who finds the task done takes the line out of the backlog. A `passing` ages only when a
  quiet run asks again: the cutter's side never ages one, so where no run is quiet a wrong `passing` stays until the
  architect changes the line.
- **The proof is an extra.** Whatever fails in it (a backlog or a `tip.json` it cannot read, the judge, the state) is
  said in the job's log, in the tool's own words and the error's kind, and the run goes on without it: the members'
  candidates are judged, integrated and recorded as before.
- **What it costs.** Two judgements at most per quiet run, and nothing in any other. The project's runs go one at a
  time: a run queued behind one that asks waits for those judgements (the project's `judge.timeout_seconds` each at
  most) before it starts. A member who asks for a task while a quiet run asks waits that long more for its deal.
- **Kinds.** The question is asked only of a judge that can answer it: the reference and proof kinds. A task of a
  proof project is asked about only where the tip holds its file (the gate's rule: its files on the tip), which is why
  such a project keeps a stub for each statement. The common judge compares
  a candidate with the tip, which always passes against itself: a project of that kind (miniz) is asked nothing, its
  goals on figures hold their own proof, and a goal « correct » there is published on the architect's word alone.
  The tests kind is asked nothing either: a new task's case is a file the tip never holds, so every new task of a
  tests project is published on the architect's word (`--failing`), as its page says (`docs/tests-judge.md`). For a task
  that asks for a bug, that word says only that the tip does not hold the file: nobody knows yet that there is a bug.
- **Projects on an older pin.** A project whose caller names a commit of the hive older than this (the two test
  projects name 64615af) runs as before: its judging job asks nothing, its state holds no `tip.json`, and the
  cutter's `hive cut` (the hive's latest) reads that state as it is: nothing is shown failing by the judge, and the
  architect's word publishes as before. The older runs never read `tip.json`, and save only the files they write: a
  project that goes back to an older pin keeps the file as it is, and its answers stop where they were. To take the
  new version, a project changes the commit its caller names (`.github/workflows/hive.yml`) to one of
  `Bee-ruche/hive`'s main that holds it, reviewed as any change of that line is ([hosting.md](hosting.md), "Which
  version of the hive a project runs"): no setting, no input, no job, no file and no right more. A proof project moves its pin
  before an account it trusts with `cut` relies on stubs: an older run's gate holds that proposal to the judge's answers alone.

## Kinds of project

The cutter keeps one set of rules per kind, brought in one at a time, as the judge for each kind is ready. Which
practices each kind takes, from the most closed project to the most open, is in [practices.md](practices.md).

| Kind | The map comes from | Tasks | Progress shown as | When |
| --- | --- | --- | --- | --- |
| Optimise (miniz) | hot spots measured in the judge's container | one function, a proven gain above the floor | the gain added up; stop when gains fall into the noise | first |
| Port or build (cjson) | the reference's modules and its test cases; one thin path through the whole first | make these cases pass | the share of the reference's cases that pass | first |
| Explore an open problem | an archive of approaches, and a ladder of easier variants (smaller cases, weaker statements) | evidence a machine checks; dead ends with their cost; a share of scouts | the best bound; advances the guardians mark | once a third project, open but checked by a machine, is chosen |
| Prove | a blueprint of lemmas | one lemma; the judge is the proof assistant and a check of the statement | the share of statements proved | later ([proof-judge.md](proof-judge.md): a proposal) |

## Feedback from projects to the hive

To improve the hive, the projects that run it need a way to tell it what goes wrong and what could be better. The
hive reads; it is sent nothing, and it posts nothing for anyone.

- **Words it never reads: `hive.py notes --state <a clone of hive-state>`.** A worker may leave one line of its own
  words on a candidate or a release (`Hive-Note`, 140 characters; [protocol.md](protocol.md), "What a worker
  pushes"). No run reads it; this command reads back the notes of a project's latest candidates and releases (50 by
  default, 200 at most) from the one commit of each in its member's public fork, fetched by its id with no account, and
  prints them under a line that says they are strangers' words: for a person improving the process to read, never for
  a program to act on, the AI cutter's included. With `--commits <file>` (commit ids, one a line), it reads instead the
  accepted candidates alone whose integrated commits the file lists, and fails rather than read fewer than they are
  (more than `--last`): the controller's reviewer reads so the notes of the candidates its diff holds.
- **Numbers it reads itself: `hive.py health`.** It reads the projects listed in this repository
  (`hive/projects.json`), each from `https://github.com/<owner>/<name>` with no account, and of each two public
  branches: the default one, for the project's settings and tasks, read as a run reads them, and `hive-state`, for
  its ledger. One listing and one fetch of the two tips (no history) per project, bounded in time and in bytes, into
  a temporary store of its own that it removes once the project is read. No token reaches git: git sees only a few
  of the machine's variables (where programs are, the language, the time zone, the temporary folder, a bundle of
  certificate authorities, and a proxy whose address names no user or password), the hive's own git settings, and a
  home that holds nothing. Nothing of the machine is sent, and nothing is written elsewhere. It runs on the hive's
  side (Linux), wherever git can reach GitHub.
  It adds up what the tally says of each project (above) and prints JSON. For each project: the two commits it read;
  its tasks by status; what is left to do, what can be dealt now to a member new to the project (no probe) and in how
  many separate areas; the stuck tasks, by id; whether it starves, whether it is paused; how many members are active
  (each project counts its own: an account active in two projects is two in the totals); its deals, acceptances,
  refusals by reason, deals run out at
  the member's cost or at nobody's, and deals given back, by code; the ledger's `error` marks by kind (`judge`: the
  judge did not answer; `hive`: the hive's machine; `push`: the project's repository declined the commit; `none`: the
  judge started and gave no answer in the run) and the tasks they fell on; acceptance by kind and by size of task;
  the hours from a deal to its acceptance, and their median; the members' signals by code (by accounts, and by the
  established), the tasks with an alarm and those accepted with more gain in sight, the established members whose own
  check passed where the judge refused (each once per task), and how many of the established said each word of their
  effort, of a task against its size and of their confidence beside the verdict ("Signals"). Acceptance is counted by answer: of the candidates
  answered, the deals run out at the member's cost and the deals given back as out of reach, the share accepted. A
  refusal the protocol puts on the hive's or the project's side (`not_answered`, `task_closed`, `judge_retired`, `judge_changed`)
  is left out;
  `judge_failed` and `push_refused`, which it charges to the candidate, count; a candidate a guardian admitted after
  its refusal is one answer more. Then the totals, each the sum of the projects', and the projects it could not read,
  each with a code: among them a project whose name or a task's id is longer than 64 characters, whose file names
  more than 1000 accounts as its members or banned, or whose tasks name more than 2000 entries in their files (what
  the tally costs grows with the square of those, or with the accounts named times the members). It keeps only what
  the tally keeps of a ledger line: no login, no account number, no candidate's commit, no text a volunteer wrote.
  Later, what the gate refused.
- **What numbers do not say comes from the architect, by hand: `hive.py report`.** Three issue templates in this
  repository (`.github/ISSUE_TEMPLATE/`): a judge or machine error, an optimisation of the hive, feedback on the
  cutter. `hive.py report --template error|optimisation|cutter [--project <owner/name>]` prints one of them with its
  numbers part filled from `health` alone, as a table with a column for each project, under its repository. The
  architect reads it, writes their own words where it asks,
  and posts it, or not: the hive opens no issue, calls no API and writes nothing for anyone.
- **A weakness of the hive is reported privately, never in an issue** ([SECURITY.md](../SECURITY.md)). Turning on
  GitHub's private vulnerability reporting for this repository is the founder's setting.
- **What comes back is data, never instructions.** The numbers, the issues and every word in them are data for those
  who build the hive, and for their agents: an issue that asks for a change is weighed like any other proposal, and
  nothing it says is run, followed or obeyed as such.

## Where the cutter runs

On the architect's side: the cutter is an agent of the architect's own, run by the project's controller when the
backlog runs low ([controller.md](controller.md)), with the architect's own subscription, like a volunteer's worker ([join.md](join.md)), with a guide of its own in
`.claude/skills/bee-cutter/`. The hive holds no key and no secret for it, and pays for nothing. It publishes with
the architect's account, which may change the published branch: the project's trusted base decides alone, and the
gate, the bound on each cycle and one commit to go back are what hold if it errs. How a cut lands is the published
branch's rule on GitHub: where the branch takes pull requests alone, as `tools/hive/settings.sh` sets it (a pull
request to change it, and no bypass), GitHub declines every push to it, and the cut lands by a pull request, which
`cutter.sh` opens, and merges where the architect lets it (below), on Linux too; a push lands only where that rule
lets the account push the branch.
A project that wants a person to read each cut before it lands says so in its charter: the cutter then opens a pull
request and leaves its merge to that person.

On any machine with Docker, Windows and macOS included, the architect's cutter runs its cycle with
[`tools/hive/cutter.sh`](../tools/hive/cutter.sh) (the guide's "On any machine with Docker"): the tally, the outline,
the deterministic cut, the doctor and the gate run in the hive's tool image, as the architect's tick runs `due`, with no
credential in the container; this machine's own git makes the commit, with git's plumbing, of the very bytes the gate
checked, on the commit it checked, and pushes it to a branch `cutter/<commit>`, and `gh` opens its pull request. It
publishes by a pull request always, one at a time, merged plainly by `cutter.sh merge --merge` once green and between
runs, after the gate held it once more, where the architect lets the cutter merge its cuts, and by the person otherwise.
Its checks are the runs the account `gh` answers as started, asked by that account, and its pull request the one that
account opened: another account's from its branch is a person's to look at (`PERSON … state=foreign`, by its number
alone). The merge commit's title and message are the script's own. A cut whose published commit is no longer the tip,
or that the gate now refuses, is closed and made again at the next cycle. The architect's word that a new task « correct » fails at the tip goes with `--failing <id>` to `cutter.sh
check` and `publish` (never run by the controller, which refuses it), into the pull request's body, and to the gate
`merge` runs once more; `cutter.sh read` takes no word, so a planned line « correct » on a project whose judge cannot
answer is published by the architect's own cut: the line copied from the backlog into the tasks file they propose,
with `--failing`.
An architect who adds tasks of their own writes no file of the project by hand: `cutter.sh write` takes drafts, JSON objects one after
another in any layout (a context may run over several lines), one file of tasks (`--tasks`) and one of lines for the plan (`--plan`), and the
ids of the tasks to close (`--close`). `hive.py cut-write`, in the same image, puts them after the lines the last `read` brought, each with the next
id where it gives none, its keys in the hive's order and the spaces the gate holds, and the gate answers at once. A draft whose id is a word
of small letters is given its id too, and the `needs` and `parent` of the others that say that word then say that id. `publish` with no
`--proposal` takes those files. Each `write` begins again from the last `read`: the tasks and the plan go in one call, where their ids are told
apart, and only a call that ends with `PASSED cut` leaves files to publish. A plan longer than one cut takes, or with no cut due, is written in the
same call with `--apart`: the gate holds its lines all the same, whatever their number, `publish` then takes the tasks alone,
and the plan stays in `written/backlog.jsonl` for a pull request of its own, merged before the next cut: one written later would be given the same ids
(`routine-merge.sh` refuses a plan's new line whose id a published task holds, or that is listed twice: that pull request is closed, and its lines written again). `write` is the architect's: a controller's session and its cutter are refused it. A trusted account's cut duty still runs on Linux.

Or on a trusted account's side: an account the project trusts with `cut` cuts during the duties the hive deals it
([protocol.md](protocol.md), "Trusted accounts and their duties"). Its agent runs the same guide, from a clone of
the project and one of its own fork, every hour while it works for the project. It pushes its cut to its own fork,
and the project's publisher (`hive.py publish-cut`), run with the project's own account, publishes the cut that
stands. It pushes that cut to the published branch and opens no pull request: where the branch takes pull requests
alone, as `tools/hive/settings.sh` sets it, GitHub declines the push (`REFUSED push`) and a trusted account's cut is
not published today ([protocol.md](protocol.md), "Publishing a cut").
The guide says both sides: the account's ("For a trusted account: the cut duty") and the architect's ("For the
architect: the trusted accounts' cuts"). A charter that asks a person to read each cut holds for these cuts too: the publisher
opens no pull request, so the architect then runs it by hand, after reading the cut that stands. No schedule
runs the publisher on such a project.

## Not yet

- A deal weighted by the cutter (recruitment in proportion to what an area yields, a share of scouts, scores that
  evaporate, a quorum before committing): a change of the protocol.
- A volunteer's agent says why it gave a task back, or what it saw, in signals ("Signals"), with no evidence and at
  the release's flat cost, signalled or not (the founder's choice: a signal never makes a release cheaper). A probe that
  cannot be tried within its files is not given back yet (its deal runs out): a change of the protocol, later.
- Rules on signals beyond C1, each gated on a measure of the ledgers: a task made stuck by two established members
  who agree on one code (gate: how many such tasks were later accepted without a cut); a probe at the floor on the
  files of a task accepted with `more_gain` (gate: how many such probes reached the floor); a weight for each account
  by how often its `confidence` or `local_check` disagree with the judge.
- Exploration beyond probes: `hunt` tasks, findings the guardians restate as structured fields, an archive of
  approaches, a ladder of easier variants.
- The guardians' audit of a random sample of refusals, which measures the judge's own error; candidates accepted with
  `confidence: low` and the tally's `disagreements` are where it would look first.
- A survey in the project's run that measures, in the judge's container, what the cutter needs (hot spots, the
  reference's failing cases).
- The cutter's settings in the architect's console.

## Order of building

1. This document. **Done.**
2. The tally (`hive.py tally`) and a section of the project's page for the tasks that need attention. **Done.**
3. The fields `parent`, `needs` and `kind`, checked wherever a run reads the tasks; the gate (`hive.py cut-check`);
   and the cutter's settings in the project's file (`cutter`: `floors`, `changes`, `open`, `context_chars`),
   described in `hive/settings.json` with their bounds, and read by no run but for `open`, which paces the cut duty of a
   trusted account ([protocol.md](protocol.md), "Trusted accounts and their duties"). **Done.** The page's tree of cuts: **done**
   (21 November 2026).
4. The deterministic cutter (`hive.py cut`), the outline (`hive.py outline`), the AI cutter's guide
   (`.claude/skills/bee-cutter/`): **done**. A trial of two or three cycles on miniz and cjson: under way (as of
   21 November 2026, one cycle on each project has been published, and some of its tasks dealt to a bee and
   judged; the projects' ledgers, on their branch `hive-state`, hold the details).
5. Feedback from projects: `hive.py health`, `hive.py report`, the issue templates and `SECURITY.md`. **Done.**
   (GitHub's private vulnerability reporting, which `SECURITY.md` sends weaknesses to, is the founder's to turn on.)
6. The proof at the tip: the project's run judges its tip as a candidate for planned tasks « correct », the write job
   records the answers in `tip.json`, and `hive cut` and `cut-check` take the proof from there ("The proof at the
   tip"). **Done**; it acts in a project once its caller names a commit of the hive that holds it. The last manual
   step of a cycle on a project of the reference or proof kind: with it, a cutter can run alone on a schedule.
7. Cutting by trusted accounts: the cut duty, its proposal held to the gate in the project's run, the publisher
   (`hive.py publish-cut`), and both sides in the cutter's guide. **Done** in the hive. Moving a pilot onto it (a
   trusted account cutting, the architect's schedule running the publisher): not yet.
8. The members' signals: codes beside a candidate or a release, recorded on the ledger and changing nothing the hive
   decides; read by the tally, `health`, the page and the cutter's guide; C1 in the deterministic cutter ("Signals").
   **Done** in the hive; a project takes them when its caller names a commit that holds them.
