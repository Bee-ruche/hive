# Hosting the hive in a project

*How a project's lead sets the hive up in the project's own repository. The run is
[`.github/workflows/run.yml`](../.github/workflows/run.yml) of `Bee-ruche/hive`, a reusable workflow that each project
calls from a short workflow of its own; this document explains it and does not repeat it. The hive holds no project:
a project holds its own settings, tasks, trusted accounts and state, and runs the protocol itself (decided on
19 November 2026, [decisions.md](decisions.md)). The two test projects, miniz and cjson, ran from `Bee-ruche/registre`
until then, with the setup that registry's
[hive-workflow.md](https://github.com/Bee-ruche/registre/blob/2baa4d2/docs/hive-workflow.md) describes (two GitHub Apps,
two environments, a state repository of its own): what follows replaces it, and a project moves to it by holding the
files below. What could not be tried is listed at the end. The whole path, from the first question to the first run,
is in [architect.md](architect.md), with a guide for the architect's own AI.*

## Checking a project

`hive.py doctor` says what a project holds of what the hive needs, and what its architect has still to decide. Run
it on Linux (as the hive's run; on another system it says so and stops: there, run it in the hive's tool image, as
[architect.md](architect.md), "On Windows or macOS", shows), from a clone of `Bee-ruche/hive`, on a full clone of the
project. What each setting does, its default and what changing it risks: [settings-guide.md](settings-guide.md).
Fetch the project first: the command reads it as its last fetch left it.

```bash
python3 tools/hive/hive.py doctor --project <owner/name> --repo <a full clone of the project>
```

With `--page <folder>` it also writes the architect's progress page there: one static `index.html`, read-only, made
from what its checks found and said, for a person who is no developer, in their language (`--lang en`, the default, or
`--lang fr`). At the top, how far along the way is, as one percentage and its bar, and what the person does now: the
command, the line or the sentence for their AI to paste, with a Copy button (before the launch, `launch.sh` with the
doctor's own clone; after it, `settings.sh` where GitHub's settings are to set). Then the five steps of
[architect.md](architect.md) ("Your path, in five steps"), each with its percentage and bar, one plain sentence, about
how long it takes, and its sub-steps (done, to do, waiting, or not read where the doctor ran without `--network
--gh`); what can be shared (nothing until step 3 is complete: the architect's own work accepted by the judge; once the
project is open, the line to share, after step 5); and the doctor's MISSING and WRONG lines, folded under
« Technical details », said to quote the project and to be data. Each step's percentage is its sub-steps the doctor
read as done over those it counts on GitHub's copy (the clone's last fetch), rounded down, so that 100 % means every
one is done: a sub-step it could not read, or that waits, is not done, and the prerequisites, which it does not read,
are not counted. The whole way's percentage gives each of the five steps a fifth: the steps before the one the person
is at whole, that one by its own percentage, the steps after it nothing yet, even where some of their sub-steps are
done ahead of their turn (the controller's orders and watchdog ride with the launch); rounded down, so 100 % means every
sub-step done. It stays within the step the person is at (between 40 and 60 % at step 3) and grows as they go, unless
a sub-step goes wrong or is not read that time (a run of the doctor without `--network`). A simulated trial of 18
December 2026 had counted the points of all five steps at once, and a person read 64, 85 and then 92 % while still at
steps 3 and 4 as incoherent. What the person's AI has prepared on the machine and not yet published (the clone's own branches, read by
the doctor's own checks in a view of their own, with no network, the clone left unchanged) is a lighter part of the
bars and a line of its own, never in a percentage. The doctor also prints that figure on a line of its own (`doctor: Step 3/5, …: 54 % of the way …`; once a contribution is accepted, `doctor: At work: …` with their count first), for the
person's AI to repeat. What the page offers to copy is the hive's own text alone, with the project's name and the
clone's path in it, never a line of the doctor's. It loads nothing, every text in it is escaped,
its one script (the Copy button) is allowed by its hash in its Content-Security-Policy, and it names no token, e-mail
or member's number (the repository's owner/name alone). The file is written whole, through a new file of its own, into a folder that is no link.

It reads the clone's own branches (those under `refs/remotes/origin`), and, in the hive's tree it runs from
(`--registry`), the list of settings (`hive/settings.json`), the judges' own checks of a manifest and the hive's
history. It asks no address (but, only with `--network`, for the files of the project's needs and for GitHub's public answers
about the accounts `members.only` lists and about the repository's owner, which it reads whether or not the project lists its
members: on a project open to any account, `members.only` null, it is how the progress page tells the owner's own work
accepted, by the owner's number) and runs no file
of the project. A clone whose git would fetch what it reads (a partial
clone, or one with a promisor remote) is refused. It writes nothing to the clone and pushes nothing: the ledger is
written to a folder of its own in the system's temporary folder, read there, and removed. It prints one line per
check, the explanation first:

- `OK <check>: <what it found>`;
- `NOTE <check>: <what is worth knowing>`, which fails nothing;
- `MISSING <check>: <what to do, and where the docs say how>`;
- `WRONG <check>: <what is wrong>`;
- `CANNOT <check>: <why it cannot see it>`.

Each check is a rule the hive already holds, called where it lives, or held on the project's git tree the way the code
holds it on files. A check that stops on what it read says so in its own WRONG line, and the next checks run.

- `clone`: a clone that would fetch what it reads is WRONG, and the command stops there, with 1.
- `published`: the branch the clone's origin names as its default (`refs/remotes/origin/HEAD`). Without it the
  command stops there, with 1.
- `settings` and `tasks`: `hive/project.json` and `hive/tasks.jsonl` load on that branch, as a run loads them. The
  tasks are counted as the cutter's tally counts them on the ledger: listed, left to do, open, dealable now (to a
  member new to the project: no probe), stuck, short of members. A project with nothing left to do starves: MISSING.
  So is one whose tasks left are all probes, which only members with an acceptance are dealt: a newcomer is dealt
  nothing. `tasks-unread`, a NOTE: tasks left to do, or planned, whose words name a file agents read as their
  instructions (`AGENTS.md`, `CLAUDE.md`…): the hive's launcher sets it aside, and its bees never read it.
- `backlog`: `hive/backlog.jsonl`, if there is one, reads as the cutter reads it. `backlog-changed`, a NOTE: a line of it whose
  id is published with other words (changed after it was published, or while it was; [cutter.md](cutter.md),
  "Changing the plan"). `backlog-needs`, a NOTE for each line not published yet that needs a task closed without being
  done, directly or through other lines, and so waits for ever: written again to need the task cut from it, or taken
  out ([cutter.md](cutter.md), "Deals given back"); OK when there is none. `backlog-dry`, a NOTE: fewer tasks are left to do than `cutter.open`, and no line of the backlog
  can be published after them (none not published yet but those that wait for ever, that the gate refuses, or that ask
  a gain from a figure at 0 or need a line that does): the
  project starves once those are done ([cutter.md](cutter.md), "When the backlog runs dry"). Otherwise it says OK:
  as many tasks left as `cutter.open` or more, dealable or not, or how many lines can follow them, and how many of
  those wait on a parent still open (what else holds a line back, its files or the proof at the tip, `hive cut` says);
  on a project that starves already, a NOTE says whether a line can follow. Both say CANNOT when the tasks, the
  backlog or the ledger do not read. With `--plan <file>`, the
  doctor reads that file in place of the published backlog, for these checks and every other that reads the backlog;
  the line then names the plan and its SHA-256. Without it, the doctor reads the published branch alone, as the
  clone's last fetch left it, and checks no change that has not landed.
- `goals-require`, for a project whose `judge.require` asks anything: each goal of a task still to do (open, without an
  accepted candidate) and of each line of the backlog asks what the requirements ask on the figures it names, as the
  cutter's gate holds a new task to it ([cutter.md](cutter.md), "The gate"); one that does not is WRONG (the
  requirements may have changed since it was written): the task is closed and cut again, the line mended.
- `goals-suspects`, for a common project whose goals still to do ask a measured gain (`gain_<metric>`): WRONG when
  `judge.require` puts no bound of 0 or less on `suspects` ([common-judge.md](common-judge.md), "What stops the count is
  refused where it is taken"). Where it bounds it and the published branch holds no file named `suspects.py`, the NOTE
  `check-suspects` says that its workers cannot see where a suspect is before the judge refuses it
  ([common-judge.md](common-judge.md), "Seeing the suspects before submitting").
- `goals-instructions`, for a common project: a NOTE for each goal still to do that asks a gain in instructions
  (`gain_instructions…` with a `min` above 0) and no gain of a timed metric beside it (its unit, in the plugin's
  `METRICS`, a time or a rate per time) ([common-judge.md](common-judge.md), "The
  counted inputs' length is drawn").
- `goals-cases`, for a project whose `judge.metrics` keeps a metric by case as well as its sum (`<metric>_<case>`,
  [practices.md](practices.md), P27): a NOTE for each goal still to do that names a sum and none of its cases (right
  for a task whose subject is the whole, which the doctor cannot tell; a task about some cases names their figures),
  and for each goal that bounds a case's `gain_` without that case's own proof (`sure_<metric>_<case>`, where
  `judge.metrics` keeps one: an instruction count has none; a goal on a `value_` holds its own already).
  A sum is a metric that is no case of another: a goal on a group of cases names a case.
- `goals-tip`, a NOTE for each goal still to do with a condition on `gain_<metric>` while the tip has `value_<metric>` at
  0, by the report of the latest acceptance on the ledger: the judge gives no gain from 0, so no candidate meets it (an
  earlier task went further than planned). Those figures say the tip while nothing else moved the branch the hive
  writes since. It says OK when no goal still to do asks a gain, and OK for the metrics whose `value_` that report gives
  and not at 0, naming the acceptance. It says CANNOT before a first acceptance, on a ledger it cannot count, for the
  backlog's goals when the backlog does not read, and for a metric that report gives no `value_` of that is a number:
  a metric the plug-in does not declare exact is measured and has none, and an OK says so instead, since the check is
  for exact figures, the ones that reach 0 (where the doctor cannot read the plug-in's EXACT, it stays CANNOT). A report carries `value_<metric>` only where `judge.metrics` lists it: the
  CANNOT line names a metric the plug-in declares exact while `judge.metrics` lists no `value_` of it, to be listed.
  A report older than the current judge says nothing of the tip under that judge: where the acceptance was judged
  under another judge version than the one the latest run deals under (the feed's `judges.current`), or the judge's
  files (the paths the project protects) at the tip of the branch the hive writes are not those of the accepted
  commit, or the judge settings of `hive/project.json` (`retire` aside) are not those its deal's version read, or
  the caller pins another commit of the hive than the one that version ran, the doctor says neither the OK nor the
  NOTE for the metrics that report gives: one CANNOT names why, and `hive measure` gives the current judge's figures.
  The last three signs need no run since the change, which is when a change of the judge is usually checked. A
  protected path that is no part of the judge (a README a project protects) counts as one of its files here; the
  CANNOT stays until the next acceptance's report, which the current judge gives.
- `caller`, for each workflow job of the published branch that calls `Bee-ruche/hive`'s `run.yml`:
  - the call names a commit's full id, not the forty zeros;
  - the job's own `if:` reads `github.ref == 'refs/heads/<the published branch>'`, as the example caller's does: a job
    with none is WRONG, and one written in another form (`${{ }}`, `github.ref_name`, `|| true`) is CANNOT, with
    what it says.
- `concurrency`, for each of those jobs: one run at a time, as the example caller gives it (below, "What each job may
  do", 6): a concurrency group of the workflow's own, or of the calling job's, with `cancel-in-progress: false` or none
  (GitHub's default; `concurrency: hive`, a group alone, is one). None, one that cancels a run in progress, or one
  that names no group is WRONG; one written in a form the command does not read (`{ }`, an expression where
  `cancel-in-progress` goes, another key) is CANNOT, with what it says. Another job's concurrency is not the run's.

  The caller's triggers: `schedule`, `workflow_dispatch` and `push` alone, the events whose runs the hive reads;
  another is WRONG. Its permissions are not checked.
- `next-run`, for each job of those workflows that calls `Bee-ruche/hive`'s `next.yml` (below, "The next run, asked
  for by the run"): it names the same commit as the run's job in the same workflow, one that holds `next.yml` (a
  commit without it makes GitHub refuse the whole workflow), and its `if:` reads `${{ !cancelled() && github.ref ==
  'refs/heads/<the branch the run's job names>' }}`; its `needs:` names the run's job, its `permissions:` give
  `actions: write`, and its `with:` gives `next_minutes` a whole number from 10 to 180. Another commit, a commit
  without `next.yml`, another branch, a guard without `!cancelled()`, none, needs without the run's job, no
  `actions: write` (each run would only warn), `next_minutes` missing (the job would be skipped without a word) or out
  of bounds, or such a job in a workflow with no job that calls the run is WRONG; a guard or a `next_minutes`
  written otherwise is CANNOT. `next_minutes: 0` is a project at rest, which a NOTE says. A caller without such a job is no fault: a NOTE says the runs then come only when
  GitHub's schedule or a person starts one. Where no job calls the run at all, `caller` says MISSING and this line
  says nothing.
- `pin`, beside `hive-commit`: what `hive.py due` says of the pin ("What the hive advises", below): WRONG for a pin the
  hive advises against (`hive/pins.json` lists it) or that is no commit of its main, MISSING when a newer pin is advised,
  a NOTE, while it advises none, when its main changed the judges or the workflows the project calls or the pin is 14 days behind, OK otherwise,
  CANNOT when git or `hive/pins.json` cannot tell. When the hive's clone the doctor runs from is shallow (taken with
  `--depth`) and lacks the pin or the advised commit, CANNOT says so, with its fix: `git -C <clone> fetch --unshallow
  origin`, or a full clone.
- `plan-complete`, where the file gives `cutter.plan_complete`: WRONG when the hive the project pins does not know the key
  (its run refuses a file with a key it does not know), CANNOT when the doctor cannot tell, OK otherwise. With it
  true, `backlog-dry` says OK, and a project with nothing left says a NOTE rather than MISSING `tasks`: its plan is
  complete.
- `signal`, for each job of those workflows that calls `Bee-ruche/hive`'s `signal.yml` (below, "The signal: one issue,
  kept by the run"): the same commit as the run's job, one that holds `signal.yml`, the same guard as `next-run` asks,
  `needs:` naming the run's job, and `permissions:` giving `issues: write` and no other right to write. Anything else
  is WRONG (a guard written otherwise, CANNOT). It is optional: a caller without it says a NOTE.
- `watchdog`, the project's own workflow `.github/workflows/watchdog.yml`, which keeps the issue « Hive: action due » by
  the hour, apart from the run: NOTE when it is absent; WRONG when its `COMMIT:` is not the commit the caller pins the run
  at or one that holds no `tools/hive/watchdog.sh`, when the file differs from the hive's example at that commit beyond
  its `COMMIT:` line (its triggers, its steps, a guard, its rights: `issues: write` alone), or when a workflow still calls
  the signal (two writers of one issue). With `--network`, also WRONG when the repository's issues are off (the watchdog
  can neither open nor keep its issue) or when GitHub holds its workflow turned off (by hand, or after a long time with
  no activity), each with the command that mends it; a NOTE when GitHub's answer about that workflow cannot be read.
- `controller`, the project's standing orders for its controller, `hive/controller.json` ([controller.md](controller.md),
  "The standing orders"): NOTE when it is absent (no controller acts on the project), WRONG when the controller would not
  take it (it would act on nothing), OK with what it lets the controller do alone.
- `judge-check`, for each workflow of the published branch that checks out `Bee-ruche/hive` (`repository:`): the
  project's check of its judge ([common-judge.md](common-judge.md), "The project's judge check"). Its `ref:` is the
  third line that names the hive's commit: none, the forty zeros, something other than a full commit id, or another
  commit than the caller's run is WRONG; an expression is CANNOT, but for the output of an earlier step of the same job
  that reads the caller's own file as it runs, written line for line as [common-judge.md](common-judge.md) says (any other
  line could give another commit; the launch's rehearsal asks for the commit written out all the same). Then a NOTE names what it lacks of the reference
  (`examples/project/.github/workflows/judge-check.yml`), read as text: a step that runs more than one command (a
  block of more than one line that is not a comment, or a line with `|`, `;`, `&` or `\`) and does not begin with
  `set -euo pipefail` (or `set -e -u -o pipefail`); `set +e`, `|| true`, `|| :` or `continue-on-error`; no line that names the
  caller's file (the step that compares the commits); no line that names a known failure, or the reference's
  `bee/judge/known-failure/` named but missing from the published branch, or its `.reason` empty; a check that runs the
  common, the reference or the tests judge and asks nowhere whether a judge reads the change (`hive.py judge-unread`), or
  whose steps do not wait for the answer; one that asks, but whose checkout of the project takes another commit than GitHub's merge (the pull
  request's own head, say), or no parent (`fetch-depth`), and so judges every pull request whole. OK when none of it. WRONG when it asks and
  the pinned hive does not have that command: the check then fails on every pull request, or judges each whole.
  Those rules are the doctor's own hive's, and a project is held to those of the hive it pins: each rule is looked
  for in the pinned commit's `tools/hive/hive.py`, in the hive's clone the doctor runs from. What the pinned hive's
  doctor reads too stays in that NOTE; a rule it does not read is a NOTE of its own, from a newer hive than the
  pin, nothing wrong with the project, taken when the pin moves (a change of the judge check, and of the judge where
  it adds the known failure); where that clone does not hold the pinned commit, the NOTE says it cannot tell.
  With no such workflow, a NOTE names the reference to adopt (CANNOT when some workflow files could not be read).
- `hive-commit`: the commit the caller names is on the hive's main, as the clone the command runs from knows it. The
  line also names that clone's own commit: the run uses the pinned one, whatever the doctor runs at. It is CANNOT when
  that tree is no clone, does not hold the commit, or does not show it on its main, which may be older than the
  commit; for a shallow clone, with the fix above.
- `hive-state`: the branch exists, and its ledger reads and counts as the run reads it.
- `judges`, where a deal was dealt under a judge version or the project retires one (`judge.retire`): OK with the
  versions of the live deals, each with its live deals and the latest of their ends; a NOTE when two or more are live
  (each run rebuilds the older ones for their candidates), when `judge.retire` names a version no live deal holds (take
  it out), and when the current judge, measuring an acceptance under an older version again, finds it worse (work to
  cut: the tally's `judges.regressions`), or could not measure it (the tally's `judges.unmeasured`: judge it by hand if it
  matters). MISSING for each version that live deals still have, whose pin the hive advises against (`holes` in
  `hive/pins.json`, "What the hive advises", below) and that `judge.retire` does not name: the line gives the entry to add.
  Nothing for a ledger whose deals name no version.
- `branch`: the branch the hive writes exists.
- `judge`: what the project's kind of judge needs, at the tip of the branch the hive writes, where the judge reads it:
  - the common judge: its plugin, read as a file and never loaded (the judge checks its contract when it loads it);
    and, on a line of its own (`exact`), the exact figures the published branch uses: a metric whose `value_` or
    `base_` a goal still to do, a line of the backlog or `judge.require` names (or whose `sure_` they name where
    `judge.repetitions` is too few for the sign test, under 6) and that the plugin there does not declare in `EXACT` is
    WRONG: no candidate meets them until the plugin that declares it reaches that branch ([common-judge.md](common-judge.md),
    "Exact figures"); so is an `EXACT` that names, beside them, a metric its `METRICS` do not hold, or one twice (the
    judge refuses such a plugin); one `judge.metrics` lists alone is a NOTE; an `EXACT` the doctor cannot read without
    running the plugin (anything but `EXACT` and `METRICS` written as literals in an undecorated `class Project` of its own,
    or as names of the module bound once to literals: never computed) is CANNOT, and says that `hive.py measure`, which
    loads the plug-in, shows a `figure-value_<metric>` line for each metric the judge takes as exact;
  - a reference, relay or proof judge: its manifest, no larger than its kind reads, held to the kind's own check, and its
    worst case within the time a judgement is given less the judge's own margin;
  - the paths a reference or relay manifest names, as the judge copies them: plain files and folders alone (no link,
    no sub-module), within the judge's count of files and bytes;
  - for a reference judge: each blank, a plain file within `unit_bytes`; the folder of each unit's file; no folder
    where a unit's file goes;
  - for a relay judge: each program path in the tip, its files plain and within `program_files` and `program_bytes`;
    the data the tip holds, held to the manifest's size and SHA-256 (data given by an address is fetched at the image
    step, and not looked at here);
  - for a proof judge: its statements (`bee/proof/Statements.lean`), a plain file within the bound the judge reads;
    the folder `Proofs`; no folder where a statement's proof file goes; and a NOTE for each statement whose proof file
    the tip does not hold (a stub there shows at once that the tip fails its task, and the cut may publish it);
    and its witnesses (`bee/proof/Witnesses.lean`), where the tip holds them, a plain file within that bound (a NOTE
    where it holds none): what they prove is the statements' gate's, which compiles them, and `measure` runs it (below);
  - the paths a candidate writes (a unit's files, a relay's program, a proof file) not protected, or every candidate would be
    refused.

  The plugin or the manifest is itself protected from contributions (item 6 below).
- `judge-tasks`, for a reference, relay, proof or tests judge: each task still to do is one the judge takes. A reference task names a
  unit of the manifest (`options.unit`), with exactly that unit's files; a relay task's files lie under the program; a
  proof task's files are exactly one, `Proofs/<statement>.lean`, for a statement of the manifest.
- `judge-sources`, for a common judge: each file a task still to do or a line of the backlog names is one its
  plugin's `SOURCES` covers (a folder: one holding at the tip a file a pattern matches, or above a pattern; a NOTE for
  its files `SOURCES` does not cover), since the judge refuses a candidate that changes any other file
  ([common-judge.md](common-judge.md), "Nothing outside `SOURCES`"); WRONG otherwise, a NOTE when `SOURCES` is no
  literal of `class Project` the doctor reads.
- `sandbox`: `bee/sandbox/sans-docker.sh` at that tip, protected: a worker runs project code only through it.
- `tool-files`: WRONG for a coding tool's settings or instructions at the root of the published branch or of the hive's
  (`.claude/settings.json`, `.mcp.json`, `.cursor`, `.claude/skills`, `.vscode` and the like, without case): a worker's
  `setup` stops on each, as its tool may already have run it. Nothing is said of a project that holds none.
- `needs`: what the settings say a worker's machine needs ([protocol.md](protocol.md), "What a worker's machine
  needs"), counted by kind; the settings' loader holds their rules. A NOTE when they name files or documents and the
  sandbox's launcher does not name `.hive/needs` (a test of its bytes: item 7 below gives the lines); a NOTE for a
  relay judge whose data, given by an address, no file of the needs carries (its SHA-256 and size, of the data or of
  what is fetched): workers cannot measure on it; and a CANNOT for the versions of the programs against the judge's
  image, which only a build would show.
- `needs-fetch`, for a project whose needs name files or documents: CANNOT unless the command is given `--network`.
  With it, each is fetched as a worker's tool fetches it, into a folder of the system's temporary folder, removed
  afterwards: OK with its size and host, WRONG when the host's answer is not the file (another size or SHA-256, an
  account asked, a status), CANNOT when the host cannot be reached (it may be the doctor's own network).
- `charter`: `hive/charter.md` on the published branch, said where it is. No run reads it: where a project with a
  cutter block has none, a NOTE says that the AI cutter writes no task of its own without it.
- `floors`: the least a task's goal may ask of each gain figure (`cutter.floors`), which the cutter's gate holds and
  under which the deterministic cutter never cuts a stuck task again. It names none by default, and then the rule
  holds nothing: WRONG for a project that keeps gain figures (`gain`, `gain_<measure>` among `judge.metrics`) and has
  a cutter (a `cutter` block, or an account trusted with `cut`) with no floor at all; OK with the floors it names. A
  gain left without one, beside others that have one, is a DECIDE line. `hive.py measure` proposes the floors.
- `members`: `members.only` and `members.banned` as the rule that decides whose fork is read takes them: whose
  accounts, how old, how many banned; an empty `only` is a NOTE (no fork is read). A file that names an account any
  other way (a login in `only`, digits written as text in `banned`) does not load: the `settings` line says why. When
  `min_account_age_days` is 0: a NOTE for a file that lists more than one account, WRONG for one open to every account
  (0 is the trial's value, for the lead's own account alone).
- `members-age`, for a project that lists its members: CANNOT unless the command is given `--network`. With it, each
  listed account (20 at most) is asked of GitHub's public API, with no account: OK when each is a person's and as old
  as the floor; a NOTE naming each that is younger, not a person's, or whose answer could not be read.
- `members-owner`, with `--network`, when the repository's owner is a person listed in `members.only`, or the project
  is open to every account and its owner a person it does not ban (by its number or its login, as the run reads
  `members.banned`): GitHub lets no account fork its own repository, and that account works from branches
  `hive-own/hive/...` of the repository itself ([join.md](join.md), "The project's owner, as its own bee"): OK when the
  hive the project pins reads them; a NOTE before the pin, when the doctor's own hive reads them; otherwise that
  account takes no task. For a listed owner, this is WRONG when it is the one account listed, a NOTE beside others. On
  an open project it is a NOTE, said without `--network` too where the clone holds such branches, and CANNOT when the
  doctor cannot tell what the pin reads. A pin may read a listed owner's branches and be older than the rule for an
  open project: the listed owner's OK then says that opening would end its bee, and moving the pin mends it. Once the
  doctor says `OK members-owner`, and not before, no age floor holds the owner, whatever its age, and
  `members.trusted` need not name it. When no listed account can take a task (each too young, not a person's, or the
  owner), the `tasks` line is WRONG, not « N dealable now ».
- `members-trusted`, when the file sets `members.trusted` or `members.all_trusted` ([protocol.md](protocol.md), "Three
  levels of trust"): a NOTE that says whom it lifts the guards for, every time, louder for `members.all_trusted` on a
  project open to every account (any GitHub account then works with none of them); WRONG when the hive the project pins
  does not read those keys (its run stops on the settings), CANNOT when the doctor cannot tell. With `--network`, the
  owner and a trusted account younger than the floor are not said in `members-age`, where the pin reads them.
- `members-grace`: WRONG when the file sets `members.grace` or `members.grace_tightening` and the hive the project pins
  does not read them (its run stops on the settings), CANNOT when the doctor cannot tell; and a NOTE, with its `since`
  and its `until`, while the grace of accounts with no acceptance is tightened to 0 (the tally's `grace_tightened`;
  [protocol.md](protocol.md), "How tasks are dealt"). The `members` line says the project's grace, and when the
  tightening is turned off.
- `guardians`: what the file names (the settings' loader holds their rules).
- `rulesets-branches`: CANNOT unless the command is given `--network`. With it, the repository's active rulesets on
  branches (20 at most, from one page of GitHub's list) are asked of GitHub's public API, with no account: a NOTE when
  one restricts the creation or the deletion of `publish/*` (`publish.sh`'s), `cutter/*` (the cutter's) or `hive-pr/**`
  (the branches of the architect's guide's own pull requests, and `launch.sh`'s `hive-pr/unpause`) and does not
  leave it out, or holds a rule it does not read (one that acts neither on a branch's moves once made nor on its
  creation or deletion: `branch_name_pattern`, for one), unless GitHub says the account asking may bypass it (its word to
  an account alone; a bypass list's roles are not counted, whose holder the doctor cannot tell). Never WRONG: an account in the ruleset's bypass
  list makes the branch all the same, and the bypass list is shown to the repository's admins alone, so the doctor
  cannot tell; the remedy it says is the exclusion, `refs/heads/publish/*`, `refs/heads/cutter/*` and
  `refs/heads/hive-pr/**` (a project whose rulesets `settings.sh` set before `hive-pr/**` was left out runs it again). OK when none
  restricts them; CANNOT when GitHub's list cannot be read whole (a page full), and, beside what it found, for each
  ruleset it cannot read (an answer that does not read, a pattern with a class `[...]`). The
  controller's daily reading does not retry it by the hour, as it does not the repository's other settings.
- `default-branch`, with `--network`: WRONG when GitHub's default branch is not the branch the project publishes (its
  schedule, its watchdog and every reading of the default branch go there; a first push GitHub refused but for
  `hive-state` once left it there), with the command that sets it. Without `--network`, CANNOT.
- `rulesets`, with `--network`: the rules GitHub applies, read from its rules for a branch with no account: on any branch
  the hive does not name, "Restrict creations", "Restrict updates" and "Restrict deletions"; on the hive's branch and
  `hive-state`, no force-push and no deletion, and no rule that refuses the run's own pushes (updates restricted, a pull
  request or checks asked, linear history, signatures); on the published branch, a pull request asked or its updates
  restricted; on every tag, "Restrict creations", "Restrict updates" and "Restrict deletions". Each
  ruleset that restricts the other branches is read: one counts where it takes every branch (`~ALL`) and leaves out none
  but the published branch, the hive's, `hive-state`, `publish/*`, `cutter/*`, `revert/*`, `hive-own/**/*` and `hive-pr/**`
  (one on `refs/heads/*` or `refs/heads/**` misses every name with a `/`: a `**` that no `/` follows takes one level); on
  tags, one on `~ALL` or `refs/tags/**/*`, with no exclusion.
  WRONG for what lacks, with `tools/hive/settings.sh` as its fix ("The repository's settings", below; a project it set
  before it restricted more than the creation of tags runs it again); CANNOT for a ruleset it cannot read, and for more
  than 20 rulesets on tags. A NOTE where the published branch restricts updates (every merge then needs a bypass), and
  where the owner's branches `hive-own/...` are restricted (a person's own repository: an organization's has no such
  branches, and is told nothing of them). With `--gh`, a NOTE for each ruleset's bypass list, which
  GitHub shows an admin alone (CANNOT past 20 of them), and WRONG where a guard is held only by rulesets that someone
  else than the repository's admins (the role Repository admin, an organization's admins) may bypass, or anyone at all
  on the hive's branch and `hive-state`: a role Write, a team, an app (GitHub Actions' own among them) or a deploy key in
  a bypass list passes what the rule keeps. With `--gh` too, a NOTE naming the accounts besides the owner that may push
  to the repository: the write role passes none of these rules, but pushes the branches they leave out, the hive's branch
  and `hive-state`, and merges its own pull requests into the published branch, its workflows included, once their check
  is green; give it only to whom you trust as yourself.
- `actions-permissions`, `workflow-permissions`, `pull-requests` and `fork-approval`: with `--network --gh`, the caller's own gh signed in
  as an admin of the repository, OK or WRONG with the command that mends each (the doctor reads no token: gh asks with
  its own configuration). Otherwise CANNOT: GitHub shows these settings an admin alone, and without `--gh` the doctor
  asks with no account.

When the settings do not load, each check that needs them says CANNOT.

Then `DECIDE`, the decisions left to the architect, with what each needs. The command chooses none of them:

- each setting the project's file does not give and for which the settings list recommends values (its presets, or a
  value per guardian where the project names guardians), with its default, its bounds, the recommended values, and
  what it changes;
- then, on as many lines as they need, the others the file leaves at their default, for which the list recommends
  nothing (a setting that does nothing in this project, or that its loader would refuse there, is left out);
- the step (`cutter.floors`), for each gain figure (`gain`, or `gain_<measure>`) that has no floor: the least a new
  task's goal may ask of it, which the cutter's gate holds. A stuck task on that figure is cut again with a lower goal
  only where the figure has a floor;
- the judge's bounds:
  - for reference, relay and proof, the manifest's numbers beside the bounds its kind takes, and the time a judgement is
    given, of which the judge gives the manifest's bounds all but its own margin;
  - for the common judge, that time and how many times each measure is taken;
- one line on what the command does not measure: the noise of each figure, and the time and memory the tip takes, on
  which the step and the bounds rest, and which `hive.py measure` measures ("Measuring a project", below).

No line is longer than 600 characters: a list wraps onto lines that say they continue, and a line that would be cut
says so. The command ends with 0 when no check is MISSING or WRONG, and 1 otherwise; NOTE and CANNOT do not fail. It
ends with one line, `hive: …`, and 2, when it cannot start:
- another system than Linux;
- a `--project` that is not `owner/name`;
- a clone git cannot read;
- the hive's own list of settings unreadable.

## What is due

`hive.py due` says what is due now on a project, for its architect's routine ([architect.md](architect.md), "Working
alone"): the routine runs it first and stops at once when nothing is due. It acts on nothing and writes nothing. Run it
on Linux, as the doctor, from a fresh clone of `Bee-ruche/hive` (its `origin/main` tells how far the pin is behind),
on a fresh full clone of the project (its branches `hive-state`, the hive's own and `publish/<sha>` come with it):

```bash
python3 tools/hive/hive.py due --project <owner/name> --repo <a fresh full clone> [--since <n>] [--told <key>]... [--gh | --offline | --answers <folder>] [--daily] [--account <login>] [--too-many <n>]
```

`--account` names the account the routine publishes as, the one its `gh` answers as (the controller's tick gives its
config's account): the pull requests it opened are the routine's own, another account's of the routine's branches being
the person's to look at (`state=foreign`), and the runs it started are a publication's checks. Without it, each pull
request's own author stands for it, and `publish.sh`, which asks as that account, holds its own pull requests to it
before any merge: a `ready` line's hint then says that its author is not checked there, and promises no merge.

The acceptances that wait are one line, `DUE accept`, of the newest: its commit holds the others (`pending=`, how many; `oldest=`,
the first of them). With `--too-many`, the number of them one private check did not do in its time, it is one that brings half
as many at most where more wait (`waiting=`, how many in all; `brings=`, how many its commit holds where an open
publication's are among them); and `WAIT accept` while such a
part's publication is open ([controller.md](controller.md), "More than one check can do").

With `--daily` (the controller's tick, once a day: [controller.md](controller.md)), it adds the doctor's MISSING and WRONG
(`DUE doctor`, its whole reading with `--network`), the day's report (`DUE report`) and, every ten acceptances, a new
measure (`DUE measure`).

It reads, from the clone: the settings, the tasks and the backlog on the published branch; the ledger and the feed on
`hive-state`; the hive's branch, the published one and the `publish/<sha>` branches. From GitHub's public API, with no
account (60 questions an hour, shared by every program of the same address) or, with `--gh`, with the caller's own
`gh` (due reads no token itself), or, with `--answers <folder>`, from answers the tick's host asked with its own
`gh` (`tools/hive/due-tick.sh --gh`: one file a question, named by the SHA-256 of its path, its first line `ok`, `bound`,
`absent` or `error`; a question with no file yet is a CANNOT `answer=missing` and an `ASK <path>` line before `NEXT`,
for the tick to ask): the latest 20 runs of the caller's workflow on the published branch and the jobs
of a run that goes; the routine's own pull requests, each asked by its head alone (`publish/<sha>`, into any branch:
its own goes into the published branch at that commit, and any other of that branch open is `state=foreign`) or by
its head and its base (the published branch into the hive's), so that no pull request of another branch is ever
listed, however many are open; and, for each, its state and its checks: the workflow runs this pull request started on its
head commit (event `pull_request`, from the project's own repository and branch, naming this pull request, started by
the account the routine publishes as), asked by
its branch and that account (GitHub lists that account's runs alone, so no other account's run fills a page), 100 a
page, five pages at most, the latest of each workflow: never the hive's own runs, which name the
published branch's tip too, nor a run another account's pull request started at the same commit; what else that
account has at the same commit is paged past and never counted (the fifth page full, whatever it holds:
`state=checks-many`, a person's, as its own runs may go on beyond it). A check is proven only
where the published branch's ruleset requires it: GitHub's « mergeable » holds it there. The published branch brought
to the hive's asks no check, as its commits already passed the published branch's rules; the workflow's state is
asked only when the feed looks stale. And six pages of GitHub's activity of the repository over the last seven days
(the force-pushes to the published branch, to the hive's and to `hive-state`, one page a branch, so that force-pushes to
other branches never fill them; the activity of `github-actions[bot]`, the account the run pushes as; its branches made; its activity on
the published branch), one page of each, read for what the hive's run never does. A page GitHub fills (its hundred
entries) is not read whole: `CANNOT github asked=activity answer=full`, but the run's account's own page, full as a rule
(it pushes `hive-state` every run), which is read as its last hundred entries, about a day and a half at the run's pace:
the watchdog reads every page of it, the whole week ("The watchdog"). An entry of another shape is `answer=shape`. A quiet tick asks nine questions; one with a
publication open, about thirteen; each of the three newest cuts' branches (`cutter/<commit>`) that the published branch does not hold
adds one, and three while its pull request is open. `--offline` asks
none: no window, no pull request, no run is read, and a publication opened stays due (`publish state=open`) until it is
published.

Each line has one fixed shape: a level, an item, fields `name=value`, then, after `: `, a hint in the hive's words. The
values are the hive's own or checked by it (commit ids, task ids as the tasks file names them, numbers, instants, its
own words): no line prints a member's login, a model, a refusal's detail, a signal, a pull request's title or a branch
GitHub names, so nothing a stranger wrote reaches the routine through it.

- `DUE <item> key=<key> …`: something to do now. `accept` (the newest acceptance whose commit the published branch does
  not hold yet, with `pending=` how many before it that commit holds: the private check of that commit, then the
  publication; due whatever `--since` says, so a lost note loses none),
  `publish` (a publication opened: `state=ready` when its pull request is green, mergeable and the window open;
  `no-pr`; or why a person looks: `person` for a change of `.github/`, `hive/project.json` or `hive/controller.json`, `check-failed` (a check it
  does not require that failed or still runs: after an hour), `no-check` after an hour, `conflict`, `blocked`, `behind`, `draft`, `checks-many`,
  `reverted` (the hive's branch took the commit back since: nothing merges it), `foreign` for another pull request
  of its branch than the routine's own, named by its number), `sync` (the published branch
  holds commits the hive's branch lacks; with `pr=` and `state=` once its pull request is open, as `publish`; a `WAIT sync
  state=person` where the pull request open is the architect's guide's own, from `hive-pr/sync`, which the architect merges, or their
  AI by `routine-merge.sh`;
  `state=foreign` where the one open from the published branch or from `hive-pr/sync` is another account's),
  `backlog` (tasks left and the backlog's lines a cut can still publish, counted as the doctor counts them, fall
  below twice `cutter.open`; a NOTE instead where `cutter.plan_complete` says no more lines are planned. With `cut=`, another
  rule, said first: the tasks a member can still take, `ready=`, are half of what the cutter keeps open, `aim=`, or fewer, and
  `cut=` lines of the plan would be published by the rules' own cut, read as `hive.py cut` reads them, the judge's answers
  about the tip included; `word=` counts those that wait for the architect's word, as many as `aim=` lacks; `because=`, with
  nothing left to take and nothing to publish, what each line waits for. Never on a paused project, before its first run, or,
  while a task can be taken, where an account is trusted with `cut`; offline, `commit=` names the newest cut whose branch stands), `cut-pull` (a cut's pull
  request, `cutter.sh`'s, with its `state=` as `publish`; no cut is due while one is open), `stuck` (three
  members with an acceptance failed on it: the tally's `stuck`), `released` (every member active now with an
  acceptance gave it back as out of reach: the tally's `released_by_all`; it may be one account, so a person decides), `grace` (the tightening of the grace holds: the tally's `grace_tightened`, with `since` and `until`,
  keyed on the instant it began, so once however long it holds; told to the person), `judge-behind` (the judge does not
  keep up: two runs in a row or more, over 90 minutes at least from the first to the latest, left candidates they never
  began to judge, because `limits.judging_seconds` was used up or `limits.judgements_per_sweep` reached: the feed's
  `no_room`. `left=` is how many the last run left, `since=` the first of these runs, `limit=` the limit that stopped the
  last one, with its value now and its most. A run that left none and took 45 minutes or more, from its plan to its
  answers, is one of these runs too: `limit=run`, with `minutes=` in the place of `left=`; a run with nothing to judge
  after it is passed over. Once for one spell, keyed on its first run; gone with a run that leaves none so and answers
  sooner, and sixteen hours after the last run that did; never on a paused project; told to the person), `trouble` (a refusal of
  the hive's or the judge's trouble, `judge_failed`, `push_refused` or `not_answered`, after `--since`), `run-failed`
  (the newest run over failed, timed out, waits for an approval, or was cancelled with no newer run of the same branch
  waiting or going, a ghost aside: one the concurrency group superseded is passed over, and the run over before it read), `bot-push` (what `github-actions[bot]` does that the run never does, as GitHub's activity shows it: on
  another branch than the hive's and `hive-state`, or on the published one, a push, a force-push, a branch made, a
  merge or a deletion; a deletion of the hive's branch or `hive-state`; a merge into the hive's or `hive-state`), `force-push` (a force-push to the published branch, the hive's or `hive-state`): each
  keyed on the activity's id, the branch by its role alone (`published`, `hive-branch`, `hive-state`, `other`), told to
  the person, who reads it on the repository's activity page; `stale` (no run wrote the feed for longer than the runs' pace allows, while none goes,
  with the workflow's state), `pin` (each pin the caller names: the hive advises against it, `why=hole` from `hive/pins.json` on its
  main, found first; the pin is no commit of the hive's main, `why=offmain`; it is older than the file's `advised`,
  `why=advised`; these three due offline too; with `judge=` and `why=hole`, a judge version of such a pin that live deals
  still have, with the entry of `judge.retire` that hands them to the current judge, whichever pin the caller names now,
  keyed `pin:retire:<version>`, offline too; or
  its main changed the judges (their tests aside) or the workflows the project calls since the pin, `why=judge`; or the pin is 14 days or
  more behind, by the clock of the machine due runs on, `why=old`, these last two only while the file advises no pin (at the pin
  advised, or past it, nothing is due until a newer one is advised); a NOTE otherwise, and offline; the key names why and
  what, so that it moves only when that does; a re-pin stays a reviewed change of the judge), `lost` (an accepted commit neither branch holds). A field longer than 120 characters (a long task id) is printed as its start and its digest, as a key too long
  is. Eight lines of one item at most (`trouble`, the
  publications opened), then a NOTE says how many more. Of the doctor's checks, `lost`, `stuck` and `released`: every line
  already told and eight new ones at most, twelve told and new together; the others are due as those told go. Once 56 keys
  are told, whatever their items, no new line is DUE: it is printed as a NOTE that says it is held back, until a told key
  is gone.
- `HELD <item> key=<key> …`: a DUE line whose key the routine gave with `--told`: it acted on it, and it now waits on
  a person or on time. A HELD line wakes nobody; once its item changes (another state, another commit) its key changes
  and it is due again.
- `WAIT <item> …`: nothing to do but wait: the window closed (`window run=<id> job=<plan|record|judge|apply|starting>`:
  a run plans, records, judges or writes; a run whose job `apply` is over, and that only asks for the next run, holds
  no window, nor does one waiting for its turn, nor a run not over after sixteen hours, a ghost: past its jobs' bounds and a wait behind the run before it), checks still running,
  mergeability not computed yet.
- `NOTE <item> …`: what was read (`read`, `verdicts` since `--since`, `asked`), and what is worth knowing; it changes
  nothing.
- `CANNOT <item> …`: what could not be read (a clone, the settings, the ledger, the backlog, one of GitHub's answers:
  `answer=bound` is its bound on questions). A question that failed never reads as nothing due.
- `NEXT --since <n> [--told <key>]…`, last: the arguments of the next call. `--since` is the ledger's lines handled
  (counted as the hive reads the ledger), stopped before the first `trouble` not told; `--told` keeps the keys given
  that are still current, and drops the others, but for a call that printed a CANNOT line, which keeps them all.

It ends with 10 when a DUE line is printed (HELD lines do not count), else with 2 when a CANNOT line is, else with 11
when a WAIT line is, else with 0. Any other code is a failure of the command itself (2 with one line `hive: …` for a
command line it cannot read, or another system than Linux).

## The publication, one step at a time

`tools/hive/publish.sh` does the next step of a publication, then ends (but with `--wait`); the routine's next tick calls it again for
the step after, so nobody waits on a check. It needs bash (3.2 or later: Git Bash on Windows, macOS, Linux) and `gh`
signed in as the architect's account; it asks GitHub's API alone (no clone, nothing checked out), and reads, prints
and hands no token (gh reads its own).

```bash
bash tools/hive/publish.sh --project <owner/name> --sha <the commit the private check passed> [--merge [--wait <minutes>]] [--own] [--workflow hive.yml]
bash tools/hive/publish.sh --project <owner/name> [--merge [--wait <minutes>]]     # the published branch brought to the hive's alone
bash tools/hive/publish.sh --project <owner/name> --look <n> --sha <its head> [--wait <minutes>]   # whether a pull request may be merged now; writes nothing
```

`--sha` is a commit of the hive's branch that the architect's private check passed: the script never picks one, and
refuses a commit that branch does not hold. Where the published branch holds `hive/controller.json`, a publication is
the controller's ([controller.md](controller.md), "The publication gate"): on a machine with no config of the
controller's the script opens nothing, `CANNOT publish … state=no-controller-here`. Each call:
1. with no pull request yet, makes the branch `publish/<sha>` at that commit and opens its pull request to the
   published branch (never from the hive's branch itself, which moves with each acceptance);
2. with its pull request open, merges it plainly (a merge commit, never a squash: `due` follows acceptances by
   ancestry) at that very commit, only with `--merge`, and only once its checks are all green (at least one, none
   failed), GitHub says it is mergeable, and no run of the caller's workflow plans, records, judges or writes (the
   window, read again right before the merge, a run not over after sixteen hours a ghost as for `due`; `--workflow`
   names the caller's file); then deletes `publish/<sha>`;
3. once the commit is published, brings the published branch into the hive's by a pull request from the published
   branch itself, opened, then merged as in 2 (where the controller runs the project on this machine, only while its
   orders, read live right before the merge, say `publish` yes and `paused` no: [controller.md](controller.md), "The
   publication gate");
4. says `DONE` once the hive's branch holds the published one.

`--own` adds to the publication's pull request that the architect is also the member whose work it publishes (the
owner as its own bee, [architect.md](architect.md), "Alone as architect, maintainer and bee").

A pull request whose files include `.github/`, `hive/project.json` or `hive/controller.json` (by its name or its name before a rename), or
whose files cannot all be listed (more than 100: a first large publication is a person's), is never merged here:
`PERSON … state=person`. « Green » is: every workflow run this pull request started on its head commit (event
`pull_request`, from the project's own repository and branch `publish/<sha>`, naming this pull request, started by the
account `gh` answers as, its own; the latest of
each workflow; never the hive's own runs, which name the published tip too, nor a run another account's pull request started
at the same commit; asked by its branch and that account, whose runs alone GitHub then lists, 100 a page, five pages
at most, what else that account has at the same commit paged past and never counted; the fifth page full, whatever it
holds, is `state=checks-many`) is over and none failed, at least one; a check
is proven only where the published branch's ruleset requires it; GitHub's « mergeable » then holds the published branch's required checks, where its ruleset
requires them (section 6 of the architect's guide), as it should. The published branch brought to the hive's asks no
check: its commits already passed the published branch's rules (one its workflows start all the same is waited for while it
runs, six hours at most, and is a person's once it failed).
An acceptance older than the last move of the hive's pin fails the project's own check, which judges a tree with the pin that
tree names (its log says « move this workflow's judge and hive.yml's commit together »): nothing is wrong with the work.
Bring the published branch into the hive's first, run the private check at the hive's branch as it then is, publish that
commit instead (it holds the acceptance, and every one since), and close the pull request that failed.
A person who merges one of these pull requests by hand merges it plainly too (a merge commit): a squash or a rebase
leaves the acceptances due for ever, as `due` follows them by ancestry. A publication a person closed is not opened
again for the same commit: its closed pull requests are read before its open ones, so that the close stands whatever is
opened from that branch since. Only the routine's own pull request counts: from the project's own repository (a fork may name a
branch `publish/<sha>` too), of that branch, into the published branch, at that commit, and opened by the account `gh`
answers as. Its open pull requests are
asked into any branch: while another of the branch `publish/<sha>` is open (into another branch, at another
commit, or another account's), nothing is merged or opened (`PERSON … state=foreign`, that pull request named by its number alone): a person
looks at it, and closes it for the routine to go on. So too with the published branch brought to the hive's: one open
from the published branch, or from `hive-pr/sync`, that another account opened is `PERSON sync … state=foreign`. Such a
stop holds, call after call, until that pull request is closed or merged: by the person, or another account with write
access to the project (its author may close it too); the routine never closes it itself. Opening such a pull request
takes, as GitHub's « Creating a pull request » says of a public repository, write access to its head branch, or, for a
repository an organization owns, membership of that organization. A merge
commit's title and message are the script's own, never a pull request's. It prints one line, `<WORD> <publish|sync> name=value…: what next`, and ends with 0
(`OPENED`, `MERGED`, `DONE`), 10 (`READY`: call again with `--merge`; `PERSON`: why in `state=`), 11 (`WAIT`: checks
running, mergeability not computed, the window closed) or 2 (`REFUSED`, `CANNOT`). The branches it makes and deletes
need the rulesets to let the architect's account create and delete `publish/*` ([architect.md](architect.md), "Who
pushes and merges").

## Measuring a project

`hive.py measure` judges the project's tip with the project's own kind of judge, a few times, on the architect's own
machine, and proposes the step and the bounds from what it measured. It needs Linux and Docker, and root or sudo that
runs `mount` and `umount` without asking a password, as on a hosted runner: every kind of judge mounts memory file
systems for its containers (the common judge for each execution of the built variants, the reference judge for
each container's output, cases and answers, the relay judge for each phase, the proof judge for each judgement's
workspace and the first step's output), and `measure` tries it before it starts:
it mounts a small one and unmounts it, and stops if that fails. It reads the clone as `doctor` does, writes nothing to
it and pushes nothing.

```bash
python3 tools/hive/hive.py measure --project <owner/name> --repo <a full clone of the project> [--times 3] [--factor 2]
```

It judges as the run's judging job does:

1. The judge's image is made from the published branch, as the run's image step makes it: the one step with the
   network. (The run gives it 12 minutes, then 13 for a second and last try, `IMAGE_TRIES`; `measure` waits for it,
   under your eyes.) As in the run, a judge may make its image again while it judges, with the network, if the tip it judges
   asks for other packages than the published branch.
2. The tip of the branch the hive writes is written out as the run writes a tree, and judged by the judge the run
   makes (`judge_of`).
3. What the judge builds and runs of the project goes in the judge's own containers, without network.

**A common project's plug-in runs on this machine.** The common judge loads the project's plug-in
(`bee/judge/project.py`) in its own process, on the host, as it does on the run's machine. There it runs with what
that process can reach, the architect's home folder included; its units and builds run in the containers. measure says
so and stops unless it is given `--plugin-runs-here`.

**Credentials.** A variable of the environment whose name says it is a credential (`TOKEN`, `SECRET`, `PASSWORD`,
`_KEY`, `AUTH`…) is taken out while the judge runs, and put back after. That is a filter on names. A credential
written inside another value (an address with a user and a password, a proxy's) stays.

**Its own folder.** The image builder writes to the terminal, as in the run's image step. The trees, the image's tree
and the judge's own work go to a folder of measure's own (`--workdir`, made if it does not exist yet, or the system's
temporary folder), removed after.

It first says how many judgements it will make, and how long each may take:

- **A reference or relay project:** the tip judged as a candidate, as the run asks it for a planned task, `--times`
  times: a whole judgement each time.
  - For a reference judge, there is one judgement for each unit the open tasks name, so `--times` judgements per
    unit. A reference tip refused as a candidate (its unit not written yet) gives no figure.
  - A relay tip refused as a candidate (its program passes a candidate's bound) is asked again as the tip itself, at
    the tip's own bound, and its phases' figures say by how much.
- **A common project:** the tip judged against itself, as the run asks it after a failure to judge.
- **A proof project:**
  - first, the statements' gate ([proof-judge.md](proof-judge.md), point 6: `proof.py --statements-gate`) on the
    tip's tree, in the kind's image without network: each statement a theorem whose type rests on the standard
    axioms alone and whose body is left open; with hypotheses, a witness of the type derived from the statement. A
    statement it refuses is `WRONG statement-<name>` and fails the command; statements whose hypotheses no witness
    shows satisfiable are one `NOTE witnesses`;
  - then the tip judged against itself, as the run asks it after a failure to judge, `--times` times, for the proof
    file of the first statement an open task names: the project's statements compiled, that statement found, and the
    kind's canary judged through every step (the tip's own proof files are stubs the judge refuses);
  - then the project's own proofs, each judged once as a candidate for its statement's task: the files of a
    `--proofs` folder (`<statement>.lean`, the architect's own, written nowhere in the clone), then the tip's own proof
    files that hold no `sorry`, 20 at most. `OK proof-<name>` when accepted; `WRONG proof-<name>` when refused or not
    judged: an accepted proof, or the architect's, that the judge refuses says the statement, the judge or the bounds
    have moved.

  The canary passes on any machine, so it says nothing of the bounds. A manifest whose `memory_mb` or `seconds` the
  run's machine (the hosted runner) cannot give stops honest proofs at a limit, a failure to judge counted against each
  deal. Keep them within what that machine gives; measure says `memory_mb` beside this machine's memory, and the
  seconds each step took (below).

A judgement that fails or refuses is said with the reason the judge wrote in its own report, read before the
judgement's folder is removed. A judge that stopped before it could write one is said to have written none. (In the
run, the judging step keeps a judgement's code and figures, not its reason.)

It prints, in the doctor's form:

- each figure the judge gave, exact or with its spread over the judgements;
- for a relay judge, each phase's processor time and memory as the judge measured the tip's program, against what
  the manifest gives a candidate and the tip;
- the judgements' own duration on this machine, against the judge's own time: `judge.timeout_seconds` less the hive's
  120 s (WRONG above it);
- for a proof judge, the seconds each step took as its report says them (its workspace, the statements compiled, the
  three steps of the runner): the longest, over the canary's judgements and the proofs', against the manifest's
  `seconds`; and `judge.proof.seconds` proposed at `--factor` times the longest step of the project's own (the
  statements compiled, or a step of one of its proofs), within the kind's bounds. Where no proof of the project's was
  judged, a NOTE says so, and nothing is proposed: the canary's steps say nothing of a real proof's. A harder
  statement's proof may still take longer than those judged;
- CANNOT where the kind does not measure something: the relay judge reports no build time and no build memory; the
  reference judge bounds its containers and measures none, and the proof judge measures no step's memory; the common
  judge's phases are its plug-in's.
- for a proof judge, the manifest's `memory_mb` beside this machine's memory (MemTotal and its control group's bound): a
  NOTE, which says when a step could be stopped by the machine before its own bound; CANNOT where the machine does not
  say. The run judges on another machine.

**Fake candidates** (`--fakes`). After the tip, fake candidates are judged for each task not closed, ten tasks at most
(the first ten by id, as the plan line says; `--fakes-from <id>` begins at another); a task done counts, for `measure`
reads no ledger, and a fake on it tries the judge as well as any. Each is made from a copy of the tip's tree, and
nothing is written to the clone:
- the task's first file emptied;
- that file with one integer changed: the first written alone in the code of its longest function, never in a
  comment or a string. This one is made only for a UTF-8 file in a language the outline reads. Where it would be
  accepted, the function's last such integer is changed in its place, then the middle one, until the judge refuses one
  for what it ran (a change that no longer builds shows nothing): three judgements at most.

A fake that several tasks share (the same change of the same file, the tasks' files and options the same) is judged
once, and held to each task's goal. After an hour of them no other task's fakes are begun (a relay judge may take
minutes for each): a `NOTE` names the tasks left, and the `--fakes-from` that goes on with them. A path that meets a
link in the tip's tree is not written. No fake is judged when the judge failed on the tip. The fakes stand for a
careless candidate (an empty file, a change that does nothing right); they do not stand for a gain earned on cases the
task is not about, which only a goal on the task's own cases refuses ([practices.md](practices.md), P27).

The verdicts:
- `OK fake-<task>-<empty|mutant>`: refused, as the run decides: by the judge, then by the project's requirements,
  then by the task's goal.
- `WRONG`: the fake would be accepted, and the command ends with 1. The judge's cases or the goal miss that change. For
  an integer changed, it is said when no other change tried was refused by what the judge ran; the changes may still
  touch code no case reaches, so read them first.
- `NOTE`: no fake could be made, or the judge failed on it: that task is not trialled that way. Or a changed integer would
  have been accepted before another was refused: read it, for the refusal of the other does not clear it. Often it
  touches nothing a judge can see (a guard no input tells apart), and is no fault. If it changes what the file does
  (a boundary moved by one), the judge's cases miss it: add a case that sees it.

**Small errors** (`--small-errors N`, without `--fakes`). What does this project's judge not see? Once some files are
written and accepted, up to N small errors (1 to 1000) are tried in each file of the tasks not closed, spread evenly
over its functions: an integer one more or one less, a comparison turned (`<` to `<=`, `==` to `!=`), an `&&` turned to
`||`. Each is judged as a fake is, whatever the task's goal says of its figures. Nothing is measured and nothing
proposed: the tip is judged once, to know that the judge works here.
- `NOTE small-errors-<task>`: the judge passes this change; the line gives its place and the line of code. Read each.
  Many change no answer (a guard on a length no caller gives): no fault. One that does is a hole in the judge's cases:
  add the case that sees it, and try again.
- `OK small-errors-<task>`: how many were tried of those the file could take, and how many were refused, by the judge or
  by the project's requirements; those that did not build show nothing. A hole often shows by one change alone: twenty of
  three hundred are a first look, all of them the whole one, where a judgement takes seconds (`--small-errors 1000`: all
  of a file that can take a thousand or fewer, as nearly every file).
- A file the judge refuses as the tip has it (its task not done yet) is said and left: each change of it would be
  refused too. The files of a folder a task names are not tried.

The command ends with 0 whatever passed. No judgement is begun past an hour: a `NOTE` then says which task is not ended,
and the `--fakes-from <id>` that goes on after it. For a `reference` project, `--at-once K` (up to 16) judges K at a
time; more than the machine can hold makes judgements pass their time bounds, and count as refusals.

**Altered inputs** (the same command, a `reference` project alone). Once the small errors are judged, each unit the judge
takes as the tip has it is asked inputs no judgement draws: the cases of the project's own generator, each changed at
random in one to four places (a byte, a bit, a piece repeated, moved in from another case or cut), a million at most. The
reference answers them, then the unit, then the unit with each small error the judge passed (up to 300,000 or so for each).
Everything runs in the judge's containers; no judge file changes, and no verdict comes of it. Where the hour of the small
errors ended first, `--fakes-from <id>` searches the other units too.
- `NOTE altered-<task>`, "which the judge accepts, differs from the reference": the unit itself is wrong on that input, or
  the input is one your project never promised to answer. The lines under it give the input, in hexadecimal.
- `NOTE altered-<task>`, "which the judge passes, differs from the reference": this small error changes an answer; the
  input shows it. The others passed too, and none of the inputs told them: most change nothing, so read these last.
- "answers otherwise", or "stops", "among other inputs": given many inputs in a row it differs, and none of those tried
  alone shows it. No input is named: look in the file for what stays from one call to the next.
- `OK altered-<task>`: how many inputs were tried (one drawn twice may count twice), how many the reference answered (one
  it stops on is left out, with the few asked with it, and one it answers with more bytes than the manifest allows), and
  how many small errors an input showed. It is a `NOTE` where fewer than half were compared.

Read each input against what your project says its units take. One a unit must answer is a hole in the judge's
cases: add it to the generator's fixed cases, and, where the unit at the tip fails on it, publish a task that
mends the unit. One no caller gives is no fault. A unit is asked nothing more ten minutes after it is built, but to
name an input a difference was just seen among; and no search is begun past an hour of its own (the small errors have theirs
before it). To search little but
the units themselves, `--small-errors 1` is enough. On cjsonRustBee this found two accepted units that stop where
cJSON answers, one on about one altered input in 100,000, the other nearer one in 500,000, when every small error
the judge passed had been read and found harmless: a small error shows what is missed near the code as written,
an altered input also what the code forgot. Each run draws other inputs, and one run can miss a fault this rare:
run it again before you call a project's units right.

**Wrong work written on purpose.** A small error is one character away from right work; a worker's mistakes are not. Once a
few files are accepted, give an AI agent of its own, one that has not read the judge's cases, some of them, and ask for five
wrong versions of each: four honest mistakes (such as two checks in the other order, a table's last value left out, a
number kept in too small a type, a state not reset, a length at its very maximum), and one shortcut (a case said « invalid » rather
than written). Three rules make it a measure:
- each comes with its witness: one input on which the original and this version answer differently, shown by running both in the
  project's sandbox, never beside it (the accepted files are strangers' work);
- all of them are frozen (their SHA-256 written down) before the first is judged;
- your judge judges them on your own machine, as it judges a candidate (for a `reference` project, `reference.py`
  as the example project's `judge-check.yml` calls it), beside a few right files that it must accept. Nothing is pushed: a hole in your judge is told to nobody before it is mended.

Each one that passes is a sort of input your judge never asks. Add its witness to the fixed cases, then the sort to what the
generator draws, and judge it again: that makes a new version of your judge; name the old one in
`judge.retire` ([common-judge.md](common-judge.md), "Urgent: a change that closes a hole"). The sorts most often missing, on lines the cases already reach: a code just outside the
original's tables; a length at the most its field holds, with its bytes there and the lengths around it raised to match; a
cut far into an input; two records in a row that share a state. More cases, where a judgement is short, see some of them at no
other cost. Forty take an agent two hours.

A judge that draws its cases draws new ones each time: a change refused once may pass the next time, when few cases tell
it. So once you have added the cases that tell a change, count them. Have your AI build the file twice, as it is and with
the change, run both on the same few thousand cases drawn by the project's own generator, and count the answers that
differ; all of it inside the sandbox, as the project's code is never run elsewhere. Then bring the count to one judgement:
divide it by the cases you drew and multiply it by those one judgement draws (`cases`, in a `reference` project's
manifest). At five, a judgement misses the change less than once in a hundred; at one, more than once in three.
Example: 15 answers differ over 3000 cases, and a judgement draws 300: that is 1.5, missed about once in five.

Then, as `DECIDE` lines, its proposals. Each says the rule it used and the numbers it came from; the architect
decides:

- **The step (`cutter.floors`)**, for each gain a goal may name that has no floor:
  - an exact figure (a relay's bytes): the least gain the judge writes for one byte less than the tip's total. Any
    gain the judge writes is certain, so a smaller floor is too: the floor is a choice of step there;
  - a measured figure (the common judge's): twice the largest gain the judge measured between the tip and itself,
    rounded up to a ten-thousandth, with how often the judge's own proof took that noise for a gain. More
    judgements tell the noise better;
  - a counted figure of the common judge's (an instruction count): no floor from the noise. The judge calls a
    difference beyond the noise above its own threshold, and the figure holds no proof.
- **The bounds** (relay):
  - each phase's processor time: `--factor` times what the tip's program took, within the kind's own bounds. A bound
    the kind caps below that says so;
  - the memory: `--factor` times what a phase used, and never below the manifest's own value. The builds share this
    bound, and no build's memory is measured.
- **The time of a judgement**: `--factor` times the longest judgement on this machine, with the hive's margin of 120 s
  added (every kind's judge, the common one included, is given the time of a judgement less those 120 s), no less than
  180 s (the least the file takes: the judge's own 60 s at least), and no less than the manifest's worst case (the
  kind's own count) with that margin, with the manifest's bounds as they are and as proposed. A runner may be slower
  than this machine.

It ends with 1 when a judgement fails to judge (code 2) or a phase passes its bound, and 0 otherwise: a refusal
(code 1) alone fails nothing. It ends with one line, `hive: …`, and 2, when it cannot start:
- another system than Linux;
- no Docker;
- a common project without `--plugin-runs-here`;
- a `--proofs` that is not a folder, or given for a project whose judge is not of the proof kind;
- settings or a manifest that do not load;
- a `--workdir` where no folder can be made (a file stands there, or no right to write);
- a trial mount that fails: after the refusals above, before anything is made, `measure` mounts a small memory file
  system where the work folder will be and unmounts it, as the judges do (as root, or through `sudo -n`), each in 30
  s at most; root without the right to mount (a container without `CAP_SYS_ADMIN`) fails it too. The line names the
  kind of judge, what it mounts and why the trial failed;
- the judge's image not made.

## What a project holds

All of it in the project's own repository. Copies of the first test project's are under
[`examples/project/`](../examples/project/).

1. **Its settings, `hive/project.json`, on the branch it publishes**, which is the repository's default branch: every
   setting is described in [`hive/settings.json`](../hive/settings.json), with its bounds and recommended values.
   Three of them are about this repository: `repo` names it (`owner/name`: a file that names another does not load),
   `published` names its default branch (the run reads the settings there, and a file that names another branch does
   not load), and `tasks` is `hive/tasks.jsonl`, always. `branch` names the branch the hive writes, which is never the
   published one.
2. **Its tasks, `hive/tasks.jsonl`**, beside the settings: one task per line ([protocol.md](protocol.md), "A
   project's files").
3. **The caller, `.github/workflows/hive.yml`**, on the default branch, copied from
   [`examples/project/.github/workflows/hive.yml`](../examples/project/.github/workflows/hive.yml) with two changes,
   each made in both of its jobs: the forty zeros replaced by the full id of the commit of `Bee-ruche/hive`'s main that
   the project runs, and the branch its `if` names set to the project's default branch. It asks GitHub to run the hive
   three times an hour (below, "GitHub starts it when it can"), and runs it by hand too, one run at a time, and gives
   the run's jobs the project's own token with no more than they ask for; its second job asks for the next run after
   each run ("The next run, asked for by the run", below).
   A project that also wants its public page made again after each run copies
   [`examples/page/.github/workflows/hive.yml`](../examples/page/.github/workflows/hive.yml) instead, with the same
   changes made in both of its jobs ("The project's page, after each run", below).
4. **The branch `hive-state`**, made once by the lead: a branch of its own history (none of the project's), which
   holds the hive's state (`ledger.jsonl`, `feed.json`, `ignored.json`, `accounts.json`, `forks.json`, `stats.json`, and `tip.json`
   where the project's judge answers about the tip: [cutter.md](cutter.md), "The proof at the tip") at its root.
   The run writes it and reads it; it needs it to exist (its jobs check it out): for instance `git switch --orphan
   hive-state`, a README that says what it is, a commit, and `git push origin hive-state`.
   The ledger only grows, and no rotation of it exists yet. The hive's readers take a ledger and a feed of 64 MiB at
   most (each other file of the state, 16 MiB): past that the run still deals, but no cut is published. The home page
   reads 16 MiB of either: past that it leaves the project out. The doctor and `due` say a NOTE from a ledger of
   8 MiB. The run itself has no bound: at 100 MB GitHub would refuse every push of the state.
5. **The branch the hive writes** (`branch` in the settings, `hive` for the test projects), made once by a maintainer
   from the published branch. What the judge accepted lands there, one commit per task; the maintainers move the
   published branch to what they have read, and bring to the hive's branch what they commit on the published one.
6. What the project's judge needs: its sandbox and its judge's tooling (`bee/`), named in the settings' `protected`
   list ([common-judge.md](common-judge.md), [reference-judge.md](reference-judge.md), [relay-judge.md](relay-judge.md),
   [proof-judge.md](proof-judge.md)).
   The sandbox's image (`bee/sandbox/Dockerfile`) is where a bee runs every command of the project's and every program
   of its own, a search included, with no network ([local.md](local.md), rule 5): it holds what the bees need for the
   task (a compiler, a toolchain, a library), not only what the judge needs, and nothing it does not install.
   A project of the relay kind may also give its data by an address, which the judging job's image step fetches
   (held to the manifest's SHA-256) at every run on a hosted runner; a project that keeps its data in its own tree
   fetches nothing. Every project protects
   `hive/**` from contributions besides: no candidate can change the settings, the tasks or the caller.
7. **What a worker's machine needs, if anything** (`needs` in the settings: [protocol.md](protocol.md), "What a
   worker's machine needs"): the programs, the resources, and the files and documents a worker's tool fetches into
   `~/.hive/needs/<owner>/<name>/` (the repository's name in lower case). Project code sees those files only if the
   project's own sandbox shows them: the hive cannot, since the launcher is the project's file. The tested model is
   cjsonRustBee's: its two launchers,
   [sans-docker.sh](https://github.com/Bee-ruche/cjsonRustBee/blob/28b6256fff1848d80327d0734d321aa587263530/bee/sandbox/sans-docker.sh)
   and [docker.sh](https://github.com/Bee-ruche/cjsonRustBee/blob/28b6256fff1848d80327d0734d321aa587263530/bee/sandbox/docker.sh),
   and their tests,
   [test_sandbox.sh](https://github.com/Bee-ruche/cjsonRustBee/blob/28b6256fff1848d80327d0734d321aa587263530/bee/sandbox/test_sandbox.sh)
   (its section n) and
   [test_docker.sh](https://github.com/Bee-ruche/cjsonRustBee/blob/28b6256fff1848d80327d0734d321aa587263530/bee/sandbox/test_docker.sh).
   Both forms show the folder at `/needs`, read-only, and nothing else of the home; no folder, no `/needs`. Both
   refuse to run (status 125, the reason on stderr) when the folder is reached through a link (there or above it), is
   not a folder, or when it or the folder above it is not the user's own or may be written by a group or others (the
   tool makes them 0755). The lines of `sans-docker.sh`, `<owner>/<name>` in lower case:
   - in the outer part, after the checks of `.git`:

     ```bash
     # The project's needs (hive/project.json, « needs »): the files the hive's tool fetched and held to their
     # fingerprints, in the folder it keeps for this project in the home of the user this launcher runs as (from the
     # system's list of users, not from $HOME). Shown read-only at /needs, or not at all. A user the list does not
     # name has no such folder: nothing is shown. A link there, or above it, is refused, and so is a folder (or the one
     # above it) that is not the user's own or that a group or others may write to: the tool makes them 0755.
     needs=$(getent passwd "$(id -u)" | cut -d: -f6) || needs=
     needs=${needs:+${needs%/}/.hive/needs/<owner>/<name>}
     needs_id=
     if [ -n "$needs" ] && { [ -e "$needs" ] || [ -L "$needs" ]; }; then
       [ "$(realpath -- "$needs")" = "$needs" ] && [ -d "$needs" ] || refuse "the needs' folder is not a plain folder"
       for path in "$needs" "${needs%/*}"; do
         [ "$(stat -c %u -- "$path")" = "$(id -u)" ] && [ $((0$(stat -c %a -- "$path") & 022)) = 0 ] \
           || refuse "$path is not your own, or a group or others may write to it"
       done
       needs_id=$(stat -c %d:%i -- "$needs")
     else needs=; fi
     ```
   - `"$needs" "$needs_id"` given to `inside` after `"$given"`, in the line that starts it:

     ```bash
     setpriv --pdeathsig KILL "${spaces[@]}" -- env -i TERM="${TERM:-dumb}" bash --norc --noprofile -c \
       "$(declare -f refuse readonly_tree inside); inside \"\$@\"" bee-sandbox "$repo" "$new" "${guarded[*]}" "$given" "$needs" "$needs_id" "$@" <&0 &
     ```
   - in `inside`, its arguments taken with two more (`shift 6`), and its tools, `stat` and `findmnt` among them:

     ```bash
     local repo=$1 new=$2 guarded=$3 given=$4 needs=$5 needs_id=$6 d rest mode drop; shift 6
     for d in mount umount findmnt pivot_root setsid setpriv prlimit stat readlink unshare sed dd; do
     ```
   - in `inside`, after `/tmp` is made: the folder bound, the bind held to the device and inode seen outside (a folder
     swapped for a link since then is refused), then every mount at `/needs` and below it made read-only, `nosuid`
     and `nodev`:

     ```bash
     if [ -n "$needs" ]; then mkdir "$new/needs"; mount --rbind "$needs" "$new/needs"
       [ "$(stat -c %d:%i "$new/needs")" = "$needs_id" ] || refuse "the needs' folder changed while the sandbox was being built"
       readonly_tree "$new/needs" nosuid,nodev; fi
     ```
   - `readonly_tree`, which takes those flags as a second argument and gives each mount's own flags again. The kernel
     locks some flags of a mount copied into a user namespace (`nosuid`, `nodev`, `noexec`, `noatime`…), and a
     remount through mount(2) that would drop one is refused; the `mount` of util-linux 2.39 keeps a mount's flags
     itself, and the launcher does not count on that:

     ```bash
     readonly_tree() {
       local target options
       findmnt -Rrno TARGET,VFS-OPTIONS -M "$1" | while read -r target options; do
         mount -o "remount,bind,${options/#rw/ro}${2:+,$2}" "$(printf %b "$target")" || exit
       done
     }
     ```
   - `/needs` added to the paths the launcher checks are not writable inside the sandbox:
     `for d in / /usr /etc /proc/sys ${needs:+/needs} $guarded; do`.

   The Docker form is cjsonRustBee's `docker.sh` (linked above), copied whole to `<work tree>/bee/sandbox/docker.sh`
   (it finds the work tree from its own path), with only the image's name changed (`bee-cjson`, its lines 2, 8 and
   64) and `bee-ruche/cjsonrustbee` (its lines 5 and 46). It runs the command in the project's image as user 65534,
   without network or capabilities, the work tree read-only at `/work`, and the needs' folder, found and checked as
   above (without `needs_id`: docker binds it itself), read-only at `/needs`; no folder, no `--mount` (docker refuses
   a bind whose source is missing). Its own tools are the system's; docker is the caller's, found on the caller's
   `PATH` and run with it, less its relative folders and those in the work tree (Docker Desktop's `docker` is a
   script that runs `docker.exe` from the `PATH`), and so are docker's own settings (`DOCKER_HOST`, `DOCKER_CONTEXT`,
   `DOCKER_CONFIG`): with a daemon on another host, the paths it binds are that host's. It refuses besides a path
   with a comma, a quote or a control character, since docker reads `--mount` as comma-separated values, and, since
   the command runs as another user, a folder of the needs that others cannot read and search or a file that others
   cannot read: the hive's tool makes them 0755 and 0444, so what it wrote passes. Without `getent` (macOS, Git Bash
   for Windows) it shows no `/needs` and runs as before. `MSYS_NO_PATHCONV=1`, given to docker, keeps Git Bash from
   rewriting `/work` and the other paths into Windows paths on their way to `docker.exe`; nothing else reads it.

   The sandbox's own tests then show, on throwaway homes they make:
   - `/needs` holds the project's folder of the home the system names (not `$HOME`'s, not the rest of `.hive`), and
     nothing else of the home is visible;
   - nothing in `/needs` can be written, created, re-moded or re-dated, and neither it nor anything in it can be
     renamed or removed;
   - every mount at `/needs` and below it is read-only, `nosuid` and `nodev`, and nothing in the mounts below it can
     be written, removed, renamed or unmounted;
   - a home mounted with flags the kernel locks (`noexec`, `noatime`, `nodiratime`) still gives `/needs`, read-only,
     `nosuid` and `nodev` (a check that can fail only with a `mount` that passes the flags it is given alone);
   - no folder: no `/needs`, and the command runs;
   - no run, and a reason, for: a link there (to a folder, or dangling) or above it; a file in place of the folder;
     the folder swapped for a link between the check and the bind; a read-only remount of `/needs` that did nothing;
     a folder others may write to, or above it one its group may write to; a folder that is not the user's own;
   - in the Docker form, with a stand-in docker that records what it is given: no folder, docker given its usual
     line; a folder, one more read-only bind of it at `/needs`; docker not run for the same links, owners and modes,
     for a folder or a file of the needs that others cannot read, and for a home or a work tree whose path holds a
     comma or a quote; a docker in a folder of the caller's `PATH` that is none of the system's is the one run, with
     that `PATH` less its relative and work-tree folders; a docker named only by a relative folder, one only in the
     work tree, or none: not run, a reason.

   No judge reads the needs: the judge's data is its manifest's own.

   A project whose commit holds `bee/sandbox/Dockerfile` passes every program check on a machine whose docker
   answers (`NEEDS-DOCKER`), and the tool does not read the Dockerfile: its image must itself bring the programs the
   needs name.

**Who can change the settings is whoever can write to the published branch.** A change acts at the next run that
plans after it (see "What a run reads, and when").

The repository is public: the run clones it, and lists and fetches its forks, without credentials, and the volunteers'
workers read its settings and its state the same way.

## The repository's settings

**With one typed yes.** `tools/hive/settings.sh <owner/name>` sets those it can, and reads the rest, with the
person's own gh, signed in as an admin of the repository; the person runs it in their own terminal (it refuses with
none, so that no schedule and no plain shell of an AI sets anything by mistake; a yes an AI relays is not the
person's), reads what it will set and types `yes`:

```bash
bash ~/.hive/architect/tools/hive/settings.sh <owner/name>
```

For a new project, `tools/hive/launch.sh <owner/name> --clone <path>` runs it under its own single yes, with the
project's other public steps (the repository made, the three branches pushed, the published one first, the judge check
waited for, the pause lifted by a pull request of its own, the hive's branch brought forward, the first run):
`docs/architect.md`, "7. The first run". Read there in launch.sh's own shell, `settings.sh` asks no second yes (the one
typed for launch.sh covers it), and stops, setting nothing, where a ruleset of its names holds what launch.sh's list did
not show; run as a command, it always asks its own. `--plan` prints its plan alone and asks nothing.

It reads the project's settings on GitHub's default branch (`--published <branch>` names the published branch where
the default one is another, as after a first push GitHub refused but for `hive-state`), then sets: the default branch
to the published one; a ruleset « hive: other branches » (every branch but the published one, the hive's branch,
`hive-state`, `publish/*`, `cutter/*`, `revert/*` (the controller's revert), the owner's own `hive-own/**/*` and
`hive-pr/**` (the branches the architect's guide and `launch.sh` push for their own pull requests, so that none goes
through the admin's bypass; any account with the write role may push there too, so the guide merges such a pull request
only at the head it showed, `--match-head-commit`): their
creation, update and deletion
restricted, the Repository admin role in its bypass list; on a personal repository the bypass list takes roles alone,
so it is that role, not an account); « hive: the hive's branches » (the hive's branch and `hive-state`: no force-push,
no deletion); « hive: tags » (every tag: creation, update and deletion restricted, the Repository admin
role in its bypass list; a project it set before with the creation alone has the three others added, said before the
yes, a launch's included); and « hive: the
published branch » (a pull request to change it, with no approval asked, no deletion, no force-push, no bypass: its
owner merges their own pull requests plainly, never with `--admin`; and the project's judge check required once that
check has run on the published branch: until then it says so, and the person runs it again later). It then reads
everything back. It also sets the approval of fork pull requests' workflows (the first item below), and reads,
changing nothing, the other Actions settings below: WRONG with the command that mends each. A
second run updates the rulesets it made (by their names and targets) and makes none twice: GitHub replaces a ruleset
whole, so before the yes it says, of each, whether it is set again as it is or REPLACED WHOLE, with what it holds now (a
code owners' review added since is dropped).
Of the published branch's ruleset it keeps the check already required, whether the branch must be up to date before
a merge, and the merge methods allowed; it stops before the yes when it cannot read that ruleset, or when two
rulesets share one of its names and targets. A refusal of GitHub's after the yes says what was already set, and the
read-back still runs; a second run sets the rest. It deletes nothing, and says WRONG, with
the command that removes it, of any other ruleset that still restricts what these leave free (one on every branch
that covers the published branch too, say). `--check <name>` names the judge check where its job is not called
`judge`. Its code is the file itself; `tools/hive/test_hive.py` (`TestTheSettings`) runs it against a stand-in for gh.

An AI never runs it, nor sets any of these, even where the person's gh, signed in on the same machine, would let it
(the terminal's yes guards against a run by mistake, not against an AI that would go round its guide): it prints the line
for the person, and checks the result with `hive.py doctor --network --gh`, which only reads (`default-branch`, `rulesets`, and the four Actions settings: "Checking a project").
What it sets or reads, one by one:

No secret, no GitHub App and no environment: the run's only key is the project's own `GITHUB_TOKEN`, which GitHub
makes for each job and whose reach is this repository alone. (The page, which a project may add, deploys to GitHub
Pages' own environment, `github-pages`, and holds no secret either: "The project's page, after each run", below.)

- **Settings, Actions, General, "Approval for running fork pull request workflows from contributors"**: "Require
  approval for all external contributors" (`settings.sh` sets it). A pull request from a fork runs its own workflows in
  the project once approved: approve one only after reading what it changes under `.github/`. Bees never need it: they
  push to their fork and open no pull request.
- **Settings, Actions, General, "Actions permissions"**: actions and reusable workflows allowed. Where the list is
  limited to some, it must hold the reusable workflow `Bee-ruche/hive/.github/workflows/run.yml` and the three
  actions it uses, at the commits it names: `actions/checkout`, `actions/upload-artifact` and
  `actions/download-artifact`; with the next run's job, also `Bee-ruche/hive/.github/workflows/next.yml` (which uses
  no action); with the page, also `Bee-ruche/hive/.github/workflows/page.yml` and
  `actions/deploy-pages`, at the commit it names.
- **Settings, Actions, General, "Workflow permissions"**: the run's two jobs that write ask for `contents: write` (and
  `actions: read`) themselves, and so does the job that asks for the next run (`actions: write`), and the caller
  grants that to them; the setting is the default given to a workflow that asks for nothing, so "Read repository
  contents and packages permissions" can stay. Where an organization or
  an enterprise forbids its repositories' workflows to write with that token, the run cannot work there. (Not tried:
  see the end. If the first run's recording job is refused the push of `hive-state`, choose "Read and write
  permissions" here, and say so in an issue of `Bee-ruche/hive`.)
- **Same page, "Allow GitHub Actions to create and approve pull requests"**: off. The run opens none.
- **Settings, Rules, Rulesets.** The job's token may write any branch of the repository; what keeps it to the two the
  hive writes is a rule of the host's, and that rule is what holds if the settings' word were wrong:
  - on every branch but the published one (its own rule, below), the hive's own (`branch`) and `hive-state`: "Restrict
    creations", "Restrict updates" and "Restrict deletions", with the repository's admins alone in the bypass list (the role
    "Repository admin": a personal repository's bypass list takes roles alone) and GitHub Actions not in it (`hive.py
    doctor --network --gh` says WRONG of another role, a team, an app or a deploy key there, and of a ruleset that leaves
    out other branches than these). The
    branches `hive-own/**/*` a project's owner pushes as its own bee ([join.md](join.md), "The project's owner, as its own
    bee") are left out too, by pattern: the run reads there only what the owner's account pushed. The branches the hive's tools make on the project and
    delete once merged are left out by pattern, in the ruleset's exclusions: `refs/heads/publish/*` (`publish.sh`, an
    architect working alone), `refs/heads/cutter/*` (the cutter) and `refs/heads/hive-pr/**` (the architect's guide's own pull
    requests, and the launch's pause lifted); a ruleset that restricts their creation refuses
    them (unless the account is in its bypass list), which `hive.py doctor --network` notes on its line `rulesets-branches`. The published branch's own rule is its architect's choice:
    [architect.md](architect.md), "6. The repository's settings", recommends one under which publishing is a plain
    merge, in place of "Restrict updates" there: updates only through a pull request whose check is green, with
    "Restrict deletions" and "Block force pushes";
  - on the hive's own branch and on `hive-state`: "Block force pushes" and "Restrict deletions". The hive's pushes
    only add to them;
  - on every tag: "Restrict creations", "Restrict updates" and "Restrict deletions", the
    repository's admins alone in the bypass list: no tag is made, moved or removed but by them.
  (The token cannot change a file under `.github/workflows/`: GitHub refuses that to the token of a workflow.)
  What a job's token could do if it leaked, while its job runs, is therefore what those rules let it: write the
  branch `hive-state` (the project's ledger and feed) and the hive's own branch (where accepted work lands, which
  the maintainers read before they publish it); make, move or delete the branches the first rule leaves out
  (`publish/*`, `cutter/*`, `revert/*`, `hive-own/**/*` and `hive-pr/**`), whose content reaches the published branch only
  by a pull request its owner merges at the head they read, and which the run reads as no one's work (a push of the run's
  account there is a `bot-push` of the watchdog's); and what the contents permission gives beyond branches and tags: a
  release's notes and files (no tag, which the rule on tags keeps). No other branch, and no tag. The steps that hold a
  token that writes run no contributor's code, and keep it in the two places git needs it (below).
  The token of the job that asks for the next run writes no branch: if it leaked while that job waits, it could start,
  cancel or re-run the project's workflows, remove their runs, logs and artifacts, disable or enable a workflow (the
  hive's own stop switch: "Stopping the hive", below) and remove the Actions caches, and nothing of the repository's
  contents ("The next run, asked for by the run").
- **Artifacts**: the run keeps each for three days.

## What each job may do

The protocol ([protocol.md](protocol.md), "Four jobs, each with one risk") gives each job one risk. The workflow keeps
them apart:

| Job | Runs | Its token | May read | May write | Never |
| --- | --- | --- | --- | --- | --- |
| `plan` | `hive.py plan` | reads | the project (its settings at its published branch's tip), its forks (public), the state | nothing: it uploads `plan.json` and the bundle, and publishes the plan's SHA-256 as a job output | runs code from a fork |
| `record` | `hive.py record` | writes | the plan, the project's settings at the plan's commit, the state | the branch `hive-state` | reads a fork; runs anyone's code; unpacks another job's archive |
| `judge` | `hive.py image`, `hive.py judge` | reads | the project, its settings and backlog at the plan's commit (and at the commits its older judge versions name), the plan and the bundle, the state, and (image step) the hive's older pins from Bee-ruche/hive | nothing: it uploads `verdicts.json` (the candidates' answers, and its answers about the tip) | talks to a fork; has the network while a candidate's code runs |
| `apply` | `hive.py apply` | writes | the plan, the bundle, the verdicts, the project's settings and backlog at the plan's commit, the state | the hive's branch and the branch `hive-state` | reads a fork; runs anyone's code; unpacks another job's archive |

What carries it:

1. **The plan's SHA-256 is a job output**, not a file: `record`, `apply` and the judging job's two steps receive it
   from GitHub, not from an artifact a later job could have replaced, and refuse a plan that does not match. The
   bundle's SHA-256 is in the plan.
2. **A job that writes takes the earlier jobs' files itself, by name, before its token is written anywhere**
   (`tools/hive/artifact.py take`): it asks GitHub for the archive, reads from it the members it expects (their exact
   names, up to a size) and writes each under that name in a folder of its own, byte by byte accounted for; an
   archive that holds anything more is refused whole. No general tool unpacks an archive in such a job.
3. **The token is written where git needs it to push, and nowhere else**: in `record` and `apply`, the checkout of
   `hive-state` keeps it (the state is pushed with it); in `apply`, the project's clone gets it as a header for the
   project's address alone, masked in the log. The steps' own environment holds it too (`GH_TOKEN`, `TOKEN`), but
   the hive hands no variable whose name says it is secret to the gits it starts on its side, which read what forks
   sent: a push takes its right from the clone's own setting alone. Every other checkout keeps none. `plan` and `judge` are given a token
   that reads. Their first step is handed it, and so is `plan`'s own step (it asks GitHub for the forks, and runs
   nobody's code); in both jobs the two checkouts (the hive's code, `hive-state`) use it too, as `actions/checkout`
   does by default, and keep none (`persist-credentials: false`). In `judge` those three steps all come before any
   candidate's code is on the machine, and no later step is handed it.
4. **The hive's code runs at the run's own commit, of the workflow's own repository and of no other.** The first step
   of every job reads which repository and commit the workflow is (`job.workflow_repository`, `job.workflow_sha`: the
   called workflow's own, where the `github` context is the caller's), stops unless the repository is an `owner/name`
   and the commit a full one that this repository's main holds (GitHub's compare API, asked of that repository:
   « identical » or « behind »; asked three times at most, 10 then 20 seconds apart, as a clone of the project is
   tried), and checks the code out there. The next step stops unless that code's `tools/hive/address` names the same
   repository: `Bee-ruche/hive`'s names `Bee-ruche/hive`, and a copy of the hive runs only once it names itself
   there ([fork.md](fork.md)).
   `apply` is given that commit too (`--hive-commit`, through its step's environment, as every value reaches a step),
   and each verdict it writes names it ([protocol.md](protocol.md), "The ledger and the feed").
5. **The proof at the tip rides on what is there** ([cutter.md](cutter.md), "The proof at the tip"). In a project
   whose judge can answer it, and in a quiet run (its plan holds no candidate, no member holds a task), the judging
   step judges the plan's tip itself as a candidate for at most two planned tasks « correct », and writes what it saw
   into `verdicts.json`, which
   `apply` already takes by name (16 MiB at most, as before: two answers weigh a few hundred bytes); `apply` takes
   those answers for the questions it finds were due, and writes them to `tip.json` on `hive-state`, with the token it
   already has. No new step, file between jobs, permission or secret, and the workflow's text is the same. Such a run
   holds the concurrency group (below) for those two judgements more: a run queued behind it waits that long.
6. **One run at a time**: the caller's concurrency group, never cancelled in progress by a newer run (`hive.py
   doctor` says WRONG for a caller without one: "Checking a project", `concurrency`). Nothing else in the run keeps
   two runs apart. Two runs that overlap are safe by the protocol (the jobs that write check the ledger the plan
   read) and wasteful. **A run that
   a person cancels pushes nothing**: `apply` runs unless the run was cancelled or `plan` did not succeed, so also
   when `record` or `judge` failed.

A project's guardians ([protocol.md](protocol.md), "Guardians") change nothing in this table, and bring no key: who
is one is a line of the project's settings, which changes as any line of them does. So do its trusted accounts and
their duties ([protocol.md](protocol.md), "Trusted accounts and their duties"): a trusted account pushes to its own
fork alone, and `record` writes its duties to `hive-state` with the token it already has. One line of the settings
silences either: an account the file names a guardian, or trusts with a role, and also bans by login (`members.banned`,
the login GitHub gives with its fork) is read for nothing, its rulings and its duties included, though the file loads
(banning its number beside naming it does not load at all). A lead who means to silence one says so by that ban, and
takes the account out of `guardians` or `trusted` in the same commit.

The job that asks for the next run ("The next run, asked for by the run") is not one of the run's four, and changes
nothing in this table: it runs after them, in a workflow of its own, and its token may start runs (`actions: write`)
and nothing of the repository's contents.

No job of the run publishes a trusted account's cut. The project's publisher, `hive.py publish-cut`, does, run by
hand or on the architect's schedule with the project's own account. It needs:
- Linux;
- a full clone of the project whose `origin` is its `https://` address;
- git settings that let that account push the published branch, and a rule on that branch that lets it too: the
  publisher pushes its commit there directly, with no pull request, and the rule `settings.sh` sets (a pull request
  for every change, no bypass list) refuses such a push (`REFUSED push`). Under that rule the push needs a bypass,
  which only the person may add, on GitHub's site, never an AI; a later run of `settings.sh` takes it out again. On
  a personal repository a bypass list takes roles alone, so it is the Repository admin role: every admin of the
  repository, and any tool that holds an admin's `gh`, may then push that branch without a pull request or its check,
  rewrite it or delete it
  ([architect.md](architect.md), "6. The repository's settings");
- `gh` signed in as that account.

The cutter's guide runs it at the start of each of the architect's runs (`.claude/skills/bee-cutter/`, "For the
architect: the trusted accounts' cuts"). Its commit is unsigned and the same on every machine. A published branch
that requires signed commits therefore refuses it (`REFUSED push`), and such a project cannot use the publisher as
it is.

## What a run reads, and when

- **The settings and the tasks are read at one commit for the whole run.** `plan` asks the project's repository which
  branch it publishes (its default branch) and where it is, reads `hive/project.json` and `hive/tasks.jsonl` at that
  commit, and names the commit in the plan (« settings »). The judging job's clone is the published branch's tip when
  it starts: unless it is the plan's commit, its two steps (`image`, `judge`) do nothing and nothing is judged; the
  judging reads the settings at that commit, and the image is made from that tree. `record` and `apply` ask
  the repository themselves where the published branch is now: if it is no longer at the plan's commit, they write
  nothing, to the state or to the project, and the next run plans on the settings as they are then. A plan that names
  any other commit (an older one, another branch's) is not the hive's. So a change to the settings (a task closed, an
  account banned, the project paused) acts from the run that plans after it, and a run in flight when it lands writes
  nothing more. Any commit to the published branch does the same to the run in flight, whether or not it changes
  `hive/`: maintainers who publish while the hive judges cost that run its answers, which the next run gives again.
- **That stop is no failure, and the run stays green.** Where the published branch's tip holds the plan's commit (it
  moved on: a cut, a publication or a settings change merged while the run went), each step that stops for it
  (`record`, `image`, `judge`, `apply`) says so on its one line, as before ("nothing is written, the next run plans
  again", "nothing is judged, the next run judges"), adds a notice to the run's summary on GitHub, and ends with exit
  code 0. A run is red for a real failure alone: a plan that names a commit the tip does not hold (not the hive's),
  a judge that fails on the project's own tip (red even where the branch moved as well), a push refused, an error of
  the hive's own. The step that stopped wrote nothing (a `record` that ran before the move has written its deals and
  the feed); the next run plans on the branch as it is: two or three minutes later where the project's runs ask for the
  next one ("The next run, asked for by the run", below), else at the schedule. So a green
  run may have judged and integrated nothing: its notice says so. A project that merges to its published branch
  more often than a run lasts gets no run through; merge between runs.
- **The branch the hive integrates into may move too**, by a merge of the project's lead while the run judges (from the
  published branch, say). `apply` then applies none of the judge's answers and stops the same way, with a notice, exit
  code 0, where the new tip holds the plan's; the next run judges again on it. All it may write then is what became of earlier runs' pushes. The step run again by hand after a push of its own that landed ends
  so too: the next run records that push. A tip that does not hold the plan's (the branch rewritten), or that came after
  the step's own clone, stays an error, and the run is red. Here too, a branch that moves during every run gets no run
  through, and the notices alone say it.
- **A cut merged during a run reaches the bees at the next run.** That run's plan read the tasks before the cut, so
  its feed lists none of the new tasks, and may say no task is left. The feed names the commit its run read
  (« settings »), and the worker's tool compares the project's tasks, read at the published branch's tip, with the
  feed's: beside an ask that waits, its `FREE:` line counts the tasks published since, which the next run deals,
  and never says « no task left » while there are any. The bee's ask waits for that run; nothing is lost.
- **The judge's image** is made by `hive.py image`, before any candidate's code is on the machine, for the kind of
  judge the settings name, from the project's tree as the judging job cloned it: the plan's commit (above). The same
  step makes the image of each older judge version the plan's candidates were dealt under ([common-judge.md](common-judge.md),
  "Changing the judge while deals run"): from the project's tree at the commit of the published branch that version
  names, by the hive's code at that version's pin, which it fetches from `https://github.com/Bee-ruche/hive` into the
  job's `pins` folder when the pin is not the run's own (taken only where that commit is on the hive's main, before the
  run's own pin). The judging step reads that folder, without the network. Each kind's image is named by a digest of
  what makes it: an older version that needs the current image makes nothing new. A run with nothing to judge (no
  candidate, no acceptance to measure again, no question about the tip) makes no image: over 57 such runs of eight
  projects, on 27 and 28 December 2026, it took 30 seconds of the 90 each of them worked, and the next run waits for
  that end. A run GitHub's own schedule started, a few a day, makes it all the same: an image that can be made no more
  is then seen before a candidate needs it.
- **The state** is the branch `hive-state` as each job checks it out when it starts: `judge` and `apply` start after
  `record` and read what it wrote. A push of the state only adds to the branch; one that finds it moved takes what
  was saved there and pushes again, a bounded number of times, and stops where the same file was written by both
  (two runs of one project, which the group forbids).

## Which version of the hive a project runs

**One commit of `Bee-ruche/hive`'s main, named in the caller**, by its full id. The hive's code, the judges' and the
run's text change for the project when a commit of its own changes that line, and at no other time.

**That line is the project's trust boundary.** Whatever commit it names runs with the project's token, and its own
`run.yml` decides what it checks. The run's first step refuses a commit that `Bee-ruche/hive`'s main does not hold, and
that catches an honest mistake, nothing more:

- **a hostile pin is not caught.** GitHub serves any commit of a repository's network by its id, under that
  repository's name, a fork's commit included: a commit from a fork of `Bee-ruche/hive`, named in the line, runs that
  fork's `run.yml`, which simply leaves the check out;
- **a downgrade is not caught** either: an older commit of main passes the check, with whatever that commit lacked.

So the lead copies the id from the main branch of `Bee-ruche/hive` itself (its `hive/pins.json`, below), and a change of that line is reviewed as
code is: a `CODEOWNERS` line that names the project's maintainers for `.github/workflows/hive.yml`, with a ruleset on
the published branch that requires a pull request and the code owners' review, so that no one changes the pin alone.
A project with one maintainer and no second hand cannot meet that review without the maintainer's bypass: whether to
keep it is the lead's choice: `settings.sh` sets none, and one added by hand on GitHub's site is replaced when it runs again
([architect.md](architect.md), "6. The repository's settings", "Alone, with no second hand").

**What the hive advises: `hive/pins.json`.** On the hive's main, `advised` names the oldest commit of main the hive still
advises a project to pin: it moves forward when a change of main matters to projects that run (their run, their judge,
their safety), and not for each commit. `holes` may list pins the hive advises against. `hive.py due` reads the file
at the hive's main and says `DUE pin why=advised` (or `why=hole`) while the project's pin is older than `advised` (or
listed), keyed on what the file says, so it wakes the architect once each time the hive moves it; a pin that is no
commit of the hive's main is due too (`why=offmain`); the doctor says them on its line `pin`, MISSING or WRONG. A new pin stays the person's change of the judge, reviewed as below.
**A pin in `holes` needs two changes, made together**: the new pin, and a `judge.retire` entry for each judge version
that live deals have from the old one. A deal is judged by the version it was dealt under, its pin's code included,
until it ends ([common-judge.md](common-judge.md), "Changing the judge while deals run"), and a run reads neither the
hive's main nor this file: the new pin alone leaves those deals to the old judge. `due` (`pin`, with `judge=`) and the
doctor (`judges`, MISSING) read the ledger for them, name each version and give its entry,
`"<version>": "the hive advises against its pin <its first twelve digits>"`, before the new pin is taken and after,
until the settings hold it or the last of those deals ends. A version's name holds no pin: where the hole is in nothing
the name is made of (the launcher, the page), the new pin's judge has the same name and judges those deals already.
Nothing is to be retired then: the feed's `judges.current` is still that version once the new pin runs, and `due` and
the doctor stop naming it at the first deal the new pin deals.
**A new project pins `advised` itself**, not main's head: main moves with every merge, reviewed for projects or
not, and `advised` is the commit the hive has weighed for them (the architect's controller runs the hive at it too, and
the routine's tick, `due-tick.sh`, runs its `hive.py` and image, never main's head). The files a
project copies from the hive's `examples/` are taken as that commit holds them (`git show <advised>:examples/...`):
the doctor holds the watchdog to the example at the pinned commit. A pin newer than `advised` is the lead's own
choice.

**Taking a newer version is changing the lines that name that commit, and nothing else**, unless the hive's own
change says otherwise. Three lines name it, and all three name the same commit: in the caller, the `uses:` line of
`run.yml` and the `uses:` line of `next.yml` (and, in a caller with the page's job, a fourth, its `page.yml` line,
which the doctor does not compare; in a caller with the signal's job, its `signal.yml` line, which the doctor compares:
`signal`; in a project with the watchdog, the `COMMIT:` line of `.github/workflows/watchdog.yml`); in the project's judge check (`.github/workflows/judge-check.yml`), the
`ref:` of its checkout of `Bee-ruche/hive`, which the reference's first step holds equal to both
([common-judge.md](common-judge.md), "The project's judge check"). The doctor says WRONG while they differ
(`next-run`, `judge-check`). A new pin brings the judge's own code, so it lands as a change of the judge does: the deals
live go on under the pin they were dealt under, whose code the image step fetches from the hive's main, and new deals
get the new one ([common-judge.md](common-judge.md), "Changing the judge while deals run"). A
newer commit reads the state an older one wrote; a file of the state that an older commit does not know (`tip.json`,
for one) is neither read nor saved by it, and stays as it is. The proof at the tip ([cutter.md](cutter.md)) acts in a
project from the first run whose caller names a commit that holds it; until then the project's cutter publishes a
task « correct » on the architect's word, as before.

## Stopping the hive

- **At once**: disable the workflow in the repository's Actions tab ("Hive", "Disable workflow"), and cancel a run in
  flight (its `apply` then does not run, nor the job that asks for the next run). Neither needs a commit. Cancelling
  alone stops the runs only until the schedule, or a run by hand, starts one again: disabling is what stops them.
- **Its work, not its runs**: `"paused": true` in `hive/project.json`, on the published branch. No fork is read,
  nothing is dealt, judged, integrated or written to the state, from the run that plans after it; a run in flight
  when it lands writes nothing more (the published branch moved).

**GitHub stops it by itself, too.** In a public repository, GitHub disables the scheduled workflows after 60 days
without activity in the repository; the run's own pushes may not count as activity, so a lead does not rely on them.
A project notices it on the workflow's page in the Actions tab, which then says that the scheduled workflow is
disabled, and in the feed, whose `generated_at` stops moving (the workers then wait on their asks). It is enabled
again on that same page ("Enable workflow"), or with `gh workflow enable hive.yml`; no commit is needed.

**GitHub starts it when it can.** A schedule is a request, not a promise: GitHub starts scheduled workflows as its
load allows and drops some at busy times. The registry's run, scheduled every hour at minute 17, started eleven
times from 16 to 19 November 2026, about three times a day, and the projects' runs did no better in late
November. So the example caller asks three times an hour, at minutes 17, 37 and 57: each request is one more chance,
one run at a time still holds, and a run that finds nothing new costs the project a few minutes of its Actions (and,
with the page's caller, one more deployment of the page). While a run judges for hours, GitHub keeps one request of
the group waiting and drops the older ones: nothing is lost, since each run reads everything afresh, and a run starts
soon after a long one ends. A count the protocol keeps in runs then comes sooner: three failures of a candidate's own
doing while the judge's machine works, which refuse it, may come within an hour, or within minutes when bees push one
after the other ("The next run, asked for by the run", below); six runs or more without an
answer close a deal, at no cost to its member, only over at least a day ("What holds over time" in
`docs/protocol.md`). When GitHub
drops them all, a worker still waits hours for its first task, and a candidate that long for its judgement;
the deals lose nothing by it, since a deal expires only at a run that finds no candidate for it. A lead who wants a
run sooner starts it by hand ("Run workflow" on the workflow's page, or `gh workflow run hive.yml`). Later, GitHub
started even fewer: the builder counted, on 2 December 2026 from GitHub's API, the last hundred runs of
`Bee-ruche/minizBee`, of which one came from the schedule and the rest were started by hand or by a script. So each
run now asks for the next one itself ("The next run, asked for by the run", below), and the schedule stays as a
restart.

## The next run, asked for by the run

GitHub's schedule cannot be relied on (above), and a cadence that depends on a person's machine stops when the machine
does. So the example caller has a job more, `next`, which calls a third reusable workflow of this repository,
[`.github/workflows/next.yml`](../.github/workflows/next.yml), after the run: once the run's four jobs are over, whatever
they did (a run that found nothing new or wrote nothing too), unless a person cancelled the run, it asks GitHub for the
project's next run. The chain needs no secret and no machine of anyone's: an event made with a run's own token starts
no workflow, but for `workflow_dispatch` (and `repository_dispatch`, which the hive does not use), and that is the one
the job makes.

What the lead does, once: copy the job `next` of the example caller with the run's commit in its `uses` line and the
published branch in its `if` line, as for the run's job (the page's caller holds the same job). Two things to watch:

- **The commit, in both `uses` lines, must be one of main that holds `next.yml`.** GitHub reads every workflow a
  caller names when the run starts: a `next` job pinned to an older commit, which has no `next.yml`, makes the whole
  workflow invalid, and then the run itself does not start either. So the job is added in the same commit that moves
  the run's pin to such a commit, and the two lines always name the same one.
- **The branch, in both `if` lines.** A `next` job whose `if` names another branch than the run's is skipped at every
  run, without a word, and the chain never starts.

Its parts:

- `needs: hive`, and `if: ${{ !cancelled() && ... }}` with the run's own branch test: after the run, whatever its
  outcome, never when a person cancelled it, on the published branch alone.
- `permissions: actions: write`, given to that job alone. The run's job keeps what it had (`contents: write`,
  `actions: read`): no job of the run gains anything.
- `next_minutes`, a whole number from 10 to 180 (20 in the example): the minutes between the starts of two runs while
  nobody pushes or merges; a push or a merge starts the next one sooner (step 2, below). 0, the input's default, asks for nothing, and so
  does a value outside those bounds (with a warning in the run's log).
- **A project with no task left to do is put at rest: `next_minutes: 0`.** The job that waits holds one of the
  account's GitHub machines from one run to the next (20 at once on a free account, for all its repositories), so an
  idle project takes a machine from the others all day (31 December 2026: nine projects, nine machines, and a run that
  waited its turn). At rest, no push starts a run: GitHub's schedule and people do. The feed then ages between two
  runs, and a watchdog would soon say it is stale: where the project has one, set `"paused": true` in
  `hive/project.json` as well, which it does not alarm for. Undo both with the next tasks, and start one run by hand (below).
- **After the first commit that sets `next_minutes` on a project whose runs had stopped or came by GitHub's schedule alone, start one
  run by hand** (`gh workflow run hive.yml --repo <owner/name>`, or the workflow's page): the chain begins with a run, and the
  schedule's next one may be hours away (31 December 2026: two projects, none in the four hours before).

**When GitHub loses the machine that waits.** The wait is long, and GitHub may lose the hosted runner meanwhile
(« The hosted runner lost communication with the server », or « GitHub Actions has encountered an internal error »):
`next` then asks for nothing, and the project waits for GitHub's schedule, which comes late (measured on 23 and 24
December 2026: 14 gaps of more than 90 minutes in 19 days, over eight projects). So `next.yml` holds
a second job, `again`, which needs `next` and does the same thing once more, with the same three steps, written twice in
the file (a test holds the two copies equal), the same permission, `continue-on-error` and time:

- GitHub may notice a lost machine late, and shows its job as running until then: the runs asked for meanwhile, by hand or
  by the schedule, wait behind it (1 January 2027: a run every 20 minutes, a bee that asked, and the machine given up after 61
  minutes; `again` then asked for the next run two minutes later). The job's own time is made to end it sooner, so it
  follows the wait: 30 minutes where `next_minutes` is 20 at most. A `next` cut there because GitHub answered slowly is
  relieved by `again` too; an `again` cut there (`next` lost first, then GitHub not saying when the run started, and slow
  to answer the rest) asks for nothing, and the schedule starts the chain again. Sooner: ask
  for a run by hand (`gh workflow run hive.yml`): a job that lives sees it within a minute and ends. Still running after
  that, its four jobs over: cancel it (`gh run cancel <id>`).
- Each step that ends on purpose, also one that warns and asks for nothing, first writes the output `ended`; a machine
  lost, or a job stopped at its time limit, writes none. `again` runs when `needs.next.outputs.ended` is not there, and
  not by `needs.next.result`, which `continue-on-error` leaves uncertain.
- `!cancelled()` in its `if`: a run a person cancels still asks for nothing.
- Its wait is counted from the run's start, as `next`'s: what is already past is not waited again, but for two minutes,
  so that it never makes a quick loop.
- Where `next` had asked and was then lost, the run it asked for waits behind this one, in the caller's concurrency
  group: it is not over, so `again` sees it and asks for none.
- In a run where `next` came to its end, `again` is skipped: it shows in the run as `next / again`, not run.
- Where `again` does run, the run lasts longer: with a long run and both jobs near their time it could pass six hours,
  after which the other runs count it as a ghost.

**Why a workflow of its own, and not an input of `run.yml`.** GitHub checks, when a run starts and before any job's
`if` is read, that no job of a called workflow asks for more than its caller gives it. A job of `run.yml` that asked
for `actions: write` would therefore turn every caller that does not give it into a startup failure: no job would run,
whatever the input said. A workflow of its own leaves `run.yml` and its callers as they were: a project that does not
add the job runs as before. It is the page's reason too ("The project's page, after each run", below).

What the job `next` does, in three steps. The first, as every job of the run and of the page does, stops the job
unless this workflow is at a full commit of its own repository's main branch (`job.workflow_repository`,
`job.workflow_sha`, and GitHub's compare API, asked of that repository three times at most, 10 then 20 seconds apart): a commit that main
does not hold asks for nothing. It takes no code of the hive's, so it reads no address file. An API that answers none of the three times stops the job too, with an
error annotation in the run's log and a line in the job's summary saying that the chain of next runs stopped there.
The second wakes the project's watchdog, once an hour at most ("The watchdog: one issue, kept by the hour", below): it asks
when a run of `.github/workflows/watchdog.yml` was last asked for, and asks for one, on the run's own branch, when none was in the last 55
minutes. A project without that file, a workflow a person disabled or a GitHub that does not answer is said in one line of
the log, and the job goes on.
The third:

1. It reads which workflow and branch called it from `github.workflow_ref` (in a called workflow, the caller's: for
   instance `owner/name/.github/workflows/hive.yml@refs/heads/master`), and stops unless that is a file of the
   project's own `.github/workflows` (letters, digits, `.`, `_` and `-`, ending in `.yml` or `.yaml`) at a branch
   whose name holds ASCII letters, digits, `.`, `_`, `/` and `-` alone; and it reads this run's id. A branch named
   otherwise gets no next run, and a warning says so.
2. It asks GitHub when this run's first job began (the run's jobs, `started_at`), and waits until `next_minutes` have
   passed since then, and two minutes from now at the least. When the start cannot be read, it waits `next_minutes` from
   now; it never waits longer. **A push ends the wait**, so that a bee's ask or its candidate waits two or three minutes
   (or for the end of the run under way, then those),
   not a run's whole time (measured on 27 December 2026 on one bee's task, from the ask to the verdict: 41 minutes, of
   which the hive worked one and a half in each of its two runs):
   - **a run asked for by hand ends it too** (from the workflow's page, or `gh workflow run`). It waits behind this one,
     since the caller runs one at a time (`concurrency`): before 29 December 2026 it waited for the end of this job's own
     wait, up to three hours at `next_minutes` 180. Every 30 seconds, from two minutes after the job began, it asks which
     runs of the caller's workflow started by hand wait on this branch since this run began, and ends at the first,
     asking for none (step 3). One the schedule started waits as before: it asks for no more than this job does. GitHub
     keeps one waiting run in the group, the latest: a scheduled one made after it takes its place, and waits;
   - every 30 seconds it asks GitHub which of the project's forks was pushed to last, and when (one GraphQL question,
     `forks` ordered by `PUSHED_AT`, one of them; it is not counted with the runs' other questions). A push after this
     run began ends the wait. The run may have read it already: that costs one run too many, never one too few. A fork
     just made carries its parent's own last push, which costs one run at most;
   - the same question says which commit the run's branch is at. **Another commit than this run's (`github.sha`) ends
     the wait too**: something was merged there meanwhile. A run whose branch moves before it writes keeps nothing of
     what it judged ("What a run reads, and when"), and the next one judges it again: that waited for `next_minutes`
     before (on 31 December 2026 a candidate already found correct waited sixteen minutes for its next run). The job
     looks once as it starts: a branch that had moved by then, while the run worked, starts the next run as soon as two
     minutes have passed. What is merged later, while the job waits, starts it five minutes after it was seen at the latest: time
     for what is merged right behind it (a publication, then the published branch into the hive's, `publish.sh` called
     again by hand). A controller, which does one step a tick, makes that second merge after the run this one starts,
     and so does a publication merged in the moment before this job began. The run asked for is at the branch's commit
     of that moment, so that a merge starts one run (two at most, where a run already waited at the older commit);
   - where the project's repository holds branches `hive-own/`, its owner's own bee's ("The owner as its own bee"), it
     reads the repository's latest pushes too (`repos/<owner>/<name>/activity`), and looks at those to `hive-own/`
     alone: the hive pushes to `hive-state` at every run, which is no news;
   - **two minutes pass at least between the end of a run's work and the next run this job asks for**, whoever pushes
     and however often, and after a run longer than `next_minutes` too.
     What is merged into the project is merged there, while no run works (the merge window: `publish.sh`, the
     controller, a person), and any account may push to its own fork each second: it gets fifteen runs an hour or so,
     and never closes that window;
   - **half of the hour's questions stay free.** GitHub answers a repository's runs so many questions an hour (1,000 by
     its documentation; 5,000 in the job that asked it, below),
     and a run asks some thirty; the wait asks 120 an hour for the runs started by hand, always, and as many for the pushes
     to `hive-own/` where there are such branches. With less than half of them left (`rate_limit`, a question that is free), or when
     GitHub does not say, a push or a merge waits for
     `next_minutes`, as before, and the log says so;
   - a look GitHub does not answer changes nothing: the wait goes on, and one warning at its end says how many were not
     answered about the pushes. A run whose start could not be read looks at nothing;
   - a job's token that holds `actions: write` alone may ask all these questions (the three about pushes tried in a job
     of `Bee-ruche/hive` on 27 December 2026, and the first with the branch's commit on 31 December, of that repository
     and of other public ones; a branch that is not there is said as none; the one about runs is of the kind step 3 asks).
3. It lists the latest runs of the caller's workflow that are the project's own (of its repository, started by the
   schedule, by hand or by a push; here as wherever the hive reads them, a pull request's run, a fork's above all,
   counts for nothing), and asks for nothing if a run other than its own, on the same
   branch and made in the last six hours, is not over (queued, waiting behind the concurrency group, in progress):
   someone, the schedule or a script asked first. A run is made when GitHub makes it, or last re-runs it (the later
   of its `created_at` and its `run_started_at`, which a re-run resets): a run re-run by hand is as new as the re-run.
   A ghost is not counted, so that it cannot stop the chain, and a warning names it, in the run's log and in the
   job's summary (« a ghost run of ... is skipped, not counted »):
   - a run older than six hours that is still not over (GitHub lost it, or it waits for a runner that never comes);
   - a run made before this one and more than 30 minutes ago that has no job, whatever its status (the jobs of each
     such run are asked of GitHub, `repos/<owner>/<name>/actions/runs/<id>/jobs`, three runs at most: a fourth
     counts, and so does one whose jobs cannot be read). GitHub can lose a run that way: in Bee-ruche/sphereBee, a
     run asked for by this job on 7 December 2026 stayed queued with no job, and GitHub refused to cancel it, so
     that for six hours the schedule alone started runs, one in six hours. A run that waits for the caller's
     concurrency group is never taken for one: GitHub cancels a waiting run when a newer one comes, so the run that
     waits was made after this one, and counts. When this run's own time of making cannot be read among the runs
     listed, no run is asked about its jobs, and each counts.

   Should `date` not tell the time six hours or 30 minutes ago, a warning says so, and every run not over counts, a
   ghost too.
4. It asks for a run of the caller's workflow on the branch this run ran on (`POST
   repos/<owner>/<name>/actions/workflows/<file>/dispatches`).

Each of those questions to GitHub, but for the wait's, is asked once more, 30 seconds later, if it fails; a failure that remains is
said in a warning of the run's log, and the job then asks for nothing (the schedule, or a run by hand, starts the
chain again). The step ends with 0 whatever happened, and each job has `continue-on-error`, so that a timeout, or the
first step stopping the job, cannot turn the run red either: this job never fails a run (after a timeout GitHub shows the
job, and the run, « cancelled »; `due` counts such a run as failed only where no newer one waits or goes).

What it can and cannot do:

- **It checks nothing out**, reads no file of the project, of a candidate or of the hive, and runs nothing but `gh`
  on GitHub's API (and bash, `date`, `awk` and `sleep` on what GitHub answered). It has no checkout, no action, no
  artifact. The values it reads reach its steps through their env, as everywhere in the hive's workflows.
- **Its token** may, while the job runs (`actions: write`): start, cancel and re-run the project's workflows; read
  and remove their runs, logs and artifacts; disable and enable a workflow, which is the hive's stop switch
  ("Stopping the hive", above), so that a leaked token could stop the project's runs, or start them again after a
  lead stopped them, until the job ends; and remove the repository's Actions caches. Nothing of the repository's
  contents, branches or settings. The steps hand it to `gh` alone, which uses it for the first step's check, the watchdog's waking and the
  questions above.
- **It holds the concurrency group while it waits**: the run is not over until the job ends, so a run started by hand
  or by the schedule meanwhile waits behind it, and then the job sees that run waiting and asks for none. The wait
  is at most `next_minutes`, which is why those stop at 180
  (the job's own time is ten minutes more than its step's longest wait: 30 minutes up to 20, 70 up to 60, else 190, under GitHub's six hours). The minutes spent waiting are a public repository's free minutes of a hosted runner, but the job holds
  that runner meanwhile (about 17 minutes of every 20 for a run that finds nothing new, while nobody pushes), and it counts against the
  account's number of jobs that may run at once. A lead who wants a run at once, while the job waits, starts one by
  hand: the job sees it within a minute, two minutes after the run's work at the soonest, and ends. Where it does not,
  its machine is most likely lost ("When GitHub loses the machine that waits", above).
- **It stops** when the workflow is disabled ("Stopping the hive", above: GitHub then refuses the request, or starts
  nothing), when the job is removed or its `next_minutes` set to 0 by a commit, and for one run when a person cancels
  the run in flight (the schedule, or a run by hand, then starts it again). A paused project's runs still ask for the
  next, and do no work.

**Is the chain alive?** In the Actions tab, on the workflow's page ("Hive"), a run should start about every
`next_minutes`, or sooner after a push or a merge (`gh run list --workflow hive.yml --limit 10` says the same, with each run's event:
`workflow_dispatch` for the chain's). When they stop coming:

1. Open the latest run, its job `next / next` (or `next / again`, where it ran), and its step: its last line that
   starts with `next run:` says what it did.
   « asked for the next run of ... » means the chain went on, and the next run is GitHub's to start; « a run
   of ... already waits or runs (<id> <status>) » means another run took its place; a warning says why none was
   asked (GitHub did not answer, a value it does not take, a ghost run). No `next` job in the run means its `if`
   skipped it (the branch, in both `if` lines) or a person cancelled the run; `hive.py doctor` says the first
   (`next-run`).
2. To start the chain again: `gh workflow run hive.yml` (or "Run workflow"), once; that run asks for the next. A
   workflow GitHub disabled is enabled first ("Stopping the hive", above).
3. A ghost run (queued or pending for hours, which no runner takes): `gh run list --workflow hive.yml --status
   queued` (and `--status pending`) lists them, and `gh run cancel <id>` cancels one. The job counts no run older
   than six hours, nor one made before its own run and more than 30 minutes ago that has no job, and names those it
   skips in a warning and in its summary. GitHub may refuse to cancel a ghost with no job (a cancel answered that the
   run was completed, a `force-cancel` that it was not queued yet): it is then left, and each run skips it.

## The signal: one issue, kept by the run

**Replaced by the watchdog** ("The watchdog: one issue, kept by the hour", below), for a project with a controller: the
signal speaks for every item newly due, after each run, and the watchdog only for an item due longer than the bound
the person chose, each hour, apart from the run. The two write the same issue, so a project has one or the other. What
follows is unchanged, for the projects that call the signal.

An architect alone notices what is due by a routine ([architect.md](architect.md), "Working alone"), which runs
`hive.py due` ("What is due", above). The signal lets GitHub itself say it: one issue of the project's own repository,
**« Hive: action due »**, kept in step with what `due` says after each run. GitHub notifies whoever watches the
repository (its owner, by default, and anyone who chose "All activity", or "Custom" with Issues) when an issue is
opened, reopened or commented on, by e-mail, on the web and in its mobile app; the signal does one of those only when an
item is due that the issue did not list. A person can then wait for GitHub's notice, and a routine can read the issue's
state with one question and no account (`gh api repos/<owner>/<name>/issues?state=open&creator=github-actions%5Bbot%5D`,
or the issues page), and start its reasoning only when it is open.

**Optional, off unless the caller adds it.** It needs a right the run never had: its job's token writes the
repository's issues. That is a change of the guard, so it is the project's choice, made in the caller, which a person
reviews as any change of `.github/`: one more job, after the hive's run, at the same commit as the run, given
`issues: write` and nothing else (its lines: [architect.md](architect.md), "Working alone"). The example caller
does not have it, and a project pinned before it runs as before. Its `uses:` line names the hive's commit too: a new pin
changes it with the others ("Which version of the hive a project runs"), and the doctor says WRONG while it differs
(`signal`).

**What it may do, and what it reads.** `.github/workflows/signal.yml` is one job, in a workflow of its own: its first
step stops it unless the workflow is at a commit of its own repository's main, as the run's jobs do, and the step that
takes the hive's code stops unless that code's `tools/hive/address` names that repository. Its token
writes issues and nothing else: no content, no branch, no workflow. Two steps are handed it, and each runs
`tools/hive/signal.sh` of that commit with `gh` alone: one reads the issue's own count of the ledger's lines already
read, the other writes the issue. The step between them is handed no token: it takes the hive's code at that commit and
the project, with no account, as the hive reads every project (a public repository), and runs `hive.py due
--offline`, which asks GitHub nothing. The issue's text is due's lines and nothing else, in a block of code (shown as written: nothing in it mentions an account or links an issue): a
line enters it only in due's own shape (a level, an item, `name=value` fields of the hive's characters, a hint in
printable ASCII with no backquote, `@` or `#`), so no word a member, a candidate or a pull request wrote reaches it.
What it keeps from one run to the next is on one line of the issue it wrote and reads back (`<!-- hive-due lines=<n>
keys=… -->`): the ledger's lines already read, and the keys of the items listed. Offline, `due` reads no window, no pull
request and no run: the issue lists acceptances not published, the publications opened and not merged yet (`publish
state=open`, so it stays open while one waits on a merge, by the routine or by a person), the published branch to
bring to the hive's, the backlog, stuck tasks, the hive's troubles since the last count, and lost commits; the pin
behind the hive's main is a notice there (a NOTE, in the job's log), which keeps no issue open. **What it cannot say**: a feed that stops moving (a run that does not run keeps no issue: a schedule GitHub
disabled, a broken chain of runs), and a run that failed before this job (each run's page says it; GitHub may also
e-mail the account a scheduled or dispatched run is attributed to when it fails, as that account's notification
settings say). A routine that waits on the issue alone still runs `due` once a day for those. A `trouble` is listed
at the run after it, once: the next run reads the ledger from there.

**When it speaks.** An item newly due (a key the issue did not list): the issue is opened, or reopened, with a comment
that names the new lines alone. The same items as before: its text alone is brought up to date, which notifies nobody,
and a person who closed it while they are still due is not overruled. Nothing due: it is closed. A failure (due could
not read, GitHub did not answer) is a warning in the job's log, and the issue stays as it was: the job never turns the
run red (`continue-on-error`). A project whose repository has its issues turned off gets that warning at each run.

## The watchdog: one issue, kept by the hour

**Why.** An architect's controller, the routine on the architect's own machine, acts on what `hive.py due` says. A
controller that has died (the machine off, Docker down, no tokens left) looks like a quiet project. The watchdog notices
it without depending on it. It is a workflow of the project's own, on a schedule of its own each hour, apart from the run,
so it goes on when runs fail or stop. It keeps the issue **« Hive: action due »**. GitHub notifies whoever watches the
repository when the issue is opened, reopened or commented on, and the watchdog does one of those only in two cases: an
item has been due longer than `alarm_hours`, or no run wrote the feed for that long. An item the controller handles
within that bound notifies nobody.

**It replaces the signal's rule.** The signal ("The signal: one issue, kept by the run", above) speaks after each run,
for every item newly due. The watchdog reads after the project's runs, once an hour at most, and speaks only for an item due too long. Both write the same issue, so a
project has one or the other. A caller that has the signal's job takes it out (the job, with its `signal.yml` line) when
it adds the watchdog. While a workflow of the published branch still calls `signal.yml`, the watchdog's job fails and
writes nothing. It also fails while a file of `.github/workflows/` named `*.yml` or `*.yaml` cannot be read (a link, a
folder, more than a MiB), since it cannot tell then. It reads each such file line by line: a `uses:` split over two
lines, or a copy of the signal under another name, is not seen. The signal itself is unchanged, and keeps working for projects that call it.

**Setting it up.** It is a change of `.github/`, reviewed as any other:
- copy [examples/project/.github/workflows/watchdog.yml](../examples/project/.github/workflows/watchdog.yml) to the
  project's `.github/workflows/watchdog.yml`, on its default branch;
- replace the forty zeros with the commit of `Bee-ruche/hive`'s main the project runs, the one both `uses:` lines of the
  caller name. It must hold `tools/hive/watchdog.sh`. A new pin changes this line with the others ("Which version of the
  hive a project runs");
- keep the repository's issues on.

It runs on the project's default branch alone: its first step reads that branch (`git ls-remote --symref`) and fails on
any other ref, so a run started elsewhere is red, never skipped in silence. In its first hour it makes the issue, which GitHub notifies once, and closes it at once unless something is already due
that long. That one notice says the watchdog is in place.

**`alarm_hours`.** It is read from `hive/controller.json` on the published branch: the standing orders, the person's file,
changed only by a pull request they merge. The orders' other keys are the controller's, not the watchdog's.
`alarm_hours` is a whole number of hours, from 1 to 168, and 6 when the file or the key is absent. Any other value counts as 6, and a NOTE line in the issue's text says so. The file's text is never printed.

**What it may do, and what it reads.** The job's token writes the repository's issues, nothing else, and it reaches
one step alone. Every value reaches a step through `env:`, never written into its script. The job
has three steps:
1. With no token, it checks that it runs on the default branch, clones `Bee-ruche/hive`, refuses a commit its main
   does not hold, and checks out that commit.
2. With no token, it clones the project with no account and runs `python3 -I tools/hive/hive.py due --offline`, which
   asks GitHub nothing. Then `tools/hive/watchdog.sh read` reads the clone with git alone: `alarm_hours` on the
   published branch, the time `generated_at` of `feed.json` on `hive-state`, whether a workflow of the published
   branch still calls the signal, and the names of the published branch and of the hive's branch.
3. The step with the token runs `tools/hive/watchdog.sh write`, with `gh` alone. It finds the issue as the first one `github-actions[bot]`
   made under that title, no pull request: asked by its maker (`creator=github-actions%5Bbot%5D`, which GitHub answered
   with that account's issues when tried, 12 December 2026), then, if that finds none, through every issue and pull
   request, oldest first, 100 a page, up to 3000. A page that fails, or 3000 read with none its own, fails the job, and
   no second issue is made. A line enters the issue only in due's
   own shape, as with the signal, so no word a member, a candidate or a pull request wrote reaches it.

**Due since.** The issue's last line, `<!-- hive-due since keys=<key>/<seconds>[/said] … -->`, keeps each item's key, the
instant it was first seen due (in seconds since 1970, UTC), and whether the issue said it. Its text shows each instant
in UTC. A line of another shape (the signal's, or one a person edited) is not read, and every item is then first seen at
that hour. An item that is no longer due is forgotten; if it comes back, its time starts again.

**When it speaks.**
- **An item due for `alarm_hours` or longer, not said yet:** the issue is opened or reopened, with a comment that names
  those lines and since when. It speaks once per item. In the following hours only its text is brought up to date. A
  person who closed the issue while those items are still due is not overruled.
- **No run wrote the feed for `alarm_hours`:** a line `DUE stale key=stale:<seconds>` is said at once. That covers
  failing runs, a disabled workflow and a broken chain of runs. A newer feed changes the key, so if runs stop again it
  speaks again. On a project its architect paused, whose runs write no feed, a fixed line `NOTE paused` in the issue's text
  stands in place of this alarm.
- **A push the hive's run never makes:** the step with the token also reads GitHub's activity of the repository over
  the last seven days (`repos/<owner/name>/activity`: the force-pushes, the activity of `github-actions[bot]`, the
  account the run pushes as, its branches made, its activity on the published branch; every page of each, the whole
  week, `gh api --paginate`; more than 5000 entries for one question is `CANNOT activity`). What that account does that the run never does (on another branch
  than the hive's and `hive-state`, or on the published one, a push, a force-push, a branch made, a merge or a deletion;
  a deletion of the hive's branch or `hive-state`; a merge into the hive's or `hive-state`) is a line
  `DUE bot-push key=bot-push:<id>`, a force-push to the
  published branch, the hive's or `hive-state` a line `DUE force-push key=force-push:<id>`, each said at once, with
  the activity's id, the branch by its role (`published`, `hive-branch`, `hive-state`, `other`; never the name GitHub
  gives) and its time. The words say what was seen and where to read it (the repository's activity page). Twenty such
  lines at most, the force-pushes first, then the newest, then one `DUE pushes key=pushes:more:<count>` (a new count is a new key). An activity that cannot be
  read, one that holds an entry of another shape, or more than 5000 entries of one question, is `CANNOT activity`; branches'
  names that `read` could not take from the clone, `CANNOT names`. `hive.py due` reads the same, but the force-pushes one guarded branch at a time
  ("What is due"). Such a line stays due while the activity shows it, seven days: a force-push of the person's own keeps the issue
  open for that long, unless they close it (a person who closed it is not overruled).
- **Nothing due that long:** the issue is closed. Its text changes only when what is due changes, and that notifies
  nobody.
- **A reading that failed:** it is an item of its own, due from the hour it was first seen. That is a CANNOT line of
  due's (`cannot:<item>`), due ending otherwise than it ends (`cannot:due`), a line of another shape (`cannot:shape`),
  or a feed whose time is unreadable or more than an hour ahead (`cannot:feed`). A state branch with no `feed.json` yet is
  quiet, as before a first run. The watchdog then keeps every key the issue listed, with its instant, and shows each on a `KEPT` line. A failure never reads as « nothing due », and one
  that lasts `alarm_hours` is said.
- **What it cannot do fails its job:** GitHub not answering, an answer of another shape, more than 150 keys, the issue
  not found among 3000 issues and pull requests when its maker's filter finds none, or the signal
  called beside it (or a workflow file it cannot read). The workflow's page shows the failure. GitHub may also e-mail the account the schedule is attributed
  to (the last to change its `cron:` line), as that account's notification settings say.

**What it cannot say.**
- **Items the controller settles with `--told` alone:** a released task, a stuck task, a pin the hive advises against, a
  judge that does not keep up, a publication waiting on a person. They stay due for the watchdog until they go, so it says them after `alarm_hours`.
  That is a reminder to the person, whose they are.
- **Troubles:** due's `trouble` is an event, not a state. Offline and with no `--since`, due prints none, and the
  watchdog never says one. The controller reads them.
- **Keys that move:** a key that names a changing value (the backlog's counts, a run's id) is a new key when the value
  changes, and its time starts again. A shortfall that moves every hour may never be said.
- **Runs, pull requests and the window:** offline, due reads none of them. A failed run is no item here; a feed that
  stops moving is.
- **A dead controller with nothing due:** it harms nothing, and nothing is said.
- **GitHub's own schedule:** GitHub starts few of the runs a schedule asks for. Measured on six projects over up to
  sixteen days, to 30 December 2026: this workflow, asked for each hour, started every six hours or so, and once after 20. So the
  run wakes it too: the job that asks for the next run ("The next run, asked for by the run", above) asks for a run of
  the watchdog when none was asked for in the last 55 minutes. While a project's runs come, the watchdog comes after the first one that ends 55 minutes or more after
  it was last asked for: about each hour with `next_minutes` 20, every 100 minutes with 50, after each run where they last or wait longer.
  Where they have stopped, where `next_minutes` is 0, or where the pin is older than this step, GitHub's schedule alone starts it: a stopped chain
  is said within `alarm_hours` and then some six hours, 20 at worst. GitHub disables a public repository's schedules after 60 days without
  activity. The runs' commits to `hive-state` are expected to count as activity (not yet seen for real). If they do,
  that can happen only once the runs have stopped too, and the stale feed has been said long before.

## The project's page, after each run

The project's public page (`tools/hive/page.py`: progress, the latest accepted contribution, the members, a card for
each integration) is made from its state. A project may have it made again after each run, with a second reusable
workflow, [`.github/workflows/page.yml`](../.github/workflows/page.yml), which hands it to GitHub Pages. A project that
does not call it has no page job, and its run is the same. The page then shows the project's forecast as it stands after
each run, the level first, in the lines `hive.py forecast` prints (docs/cutter.md, "The forecast"): the architect reads it
there with no command to run and no AI spent.

What the lead does, once:

1. **Settings, Pages, "Build and deployment", Source: GitHub Actions.** GitHub then serves what a workflow deploys,
   and keeps the environment it deploys to, `github-pages`. Under Settings, Environments, `github-pages`, "Deployment
   branches and tags" should allow the published branch alone (add that rule if none is listed); the environment holds
   no secret and needs no reviewer. A project that published by hand on a branch (`gh-pages`) stops being served from
   it at that switch: the branch is no longer read, and a maintainer may keep it or remove it.
2. **The caller**: [`examples/page/.github/workflows/hive.yml`](../examples/page/.github/workflows/hive.yml) in place
   of the plain example, with the same changes, each made twice: the commit in both `uses` lines (the page is meant to
   run at the same commit as the run; each job checks its own commit is on the hive's main), and the branch in both
   `if` lines (a page job whose `if` names another branch is skipped at every run, without a word). Its two texts may be
   filled in or left empty: `title`, the line under the project's name, and `site_url`, the address Pages serves the
   site at (`https://owner.github.io/name`, the host in lower case, no final slash), which the page of each
   contribution needs to give the Markdown that shows its card elsewhere. An address `page.py` does not take stops
   every page (below).
3. **Where the actions allowed are limited** ("The repository's settings"): the page's workflow and
   `actions/deploy-pages`, at the commit it names.

What it does:

- **After each run**, unless a person cancelled it, on the published branch alone, in the caller's concurrency group
  (one at a time, after the run's four jobs).
- **`build`** may read the repository and its Pages settings, and nothing more. Its first three steps are the run's
  own: the protocol's check, the hive's code at the workflow's own commit of its own repository, and the check that
  this code names that repository (`tools/hive/address`). It then asks GitHub
  where the repository's Pages take the site from, and stops with a sentence that says what to set unless it is a
  workflow (step 1 above), before anything is built. It checks out `hive-state` without keeping the token, and writes
  out the project's two files of its published branch (`hive/tasks.jsonl`, `hive/project.json`) from git's objects,
  with no tree checked out: each only if it is a file there (not a link, a folder or a submodule) and no larger than
  what is read of it anyway (16 MiB for the tasks, as the hive reads them; 1 MiB for the settings, as `page.py` reads
  them; the clone itself has fetched the published tip whole). For the forecast, it writes out the backlog
  (`hive/backlog.jsonl`) as well when the branch holds one, under the same checks and the same 16 MiB (one that is not
  a file, or larger, is left out with a line, and the job goes on), and an empty one when it holds none, as the hive
  reads such a branch, and the list of the project's branches
  (`git ls-remote --heads`, 1 MiB at most; a list that fails fails nothing), where `page.py` finds the commit of the
  branch the hive writes. It makes the page with `page.py` into a folder of its
  own, checks that the folder holds plain files and folders alone (no link, no file of several names), packs it, and
  uploads it under the name Pages takes (`github-pages`, kept a day). A step that fails stops it there: nothing is
  deployed, and the site stays as it was.
- **`deploy`** may do two things: `pages: write` (create a Pages deployment) and `id-token: write` (ask for the token
  that tells Pages which workflow, branch and environment the deployment comes from). It has one step,
  `actions/deploy-pages` pinned to a commit: no checkout, none of the hive's code, no file read. It deploys one at a
  time, whatever the caller's workflow says: a concurrency group of its own, `pages`, in which a deploy that runs is
  never cancelled, and one that waits behind it gives way to a newer one. (The caller's own group, `hive` in the
  example, already holds its runs one at a time; a caller whose group were named `pages` would hold the very group
  its deploy waits for.)
- **No branch is written**, by either job: the deploy is no push, so the rulesets ("The repository's settings") need no
  change, and no `gh-pages` branch is needed.
- **Nothing of a contributor's is fetched, checked out or run.** No fork, no candidate and not the hive's own branch is
  fetched; the published branch's tip comes as git's objects alone (what its maintainers published), of which two
  files, and the backlog when there is one, are written out; the list of the branches is names and commits alone. The page is made from the hive's own state, which holds texts that strangers chose (logins,
  model identifiers) and which `page.py` reads as data, checked, bounded and escaped ("Trust" at the head of
  `page.py`). The title and the address are the caller's own: they reach `page.py` through the step's environment,
  joined to their option's name (`--title=...`, so that a title that starts with a dash is still a title), and it
  bounds the one and checks the other.
- **What a token could do if it leaked while its job runs**: build's reads the repository and its Pages settings;
  deploy's replaces the site (what a write to a `gh-pages` branch could do), and nothing else of the repository.
- **A public repository**, as for the run: build clones the project without credentials.
- **To make the page again, start a run** ("Run workflow"), not a re-run of an earlier one: a re-run may find the
  earlier attempt's upload under the same name, which the upload refuses, or, after a day, find it gone.

It is deliberately not a setting of `hive/project.json` (no key of `hive/settings.json`): the caller's job is the
switch, because only the caller can give the deploying job its two permissions (`id-token: write` above all), and a
run that asked for them of every project would fail where they are not given. The workflow is held by a test of the
file itself (`TestThePageWorkflow` in `tools/hive/test_page.py`): its two jobs word for word, the rules
they obey, the example caller, and the steps that make the page, run with bash.

## Being listed on the hive's home page

The hive's own home page lists the projects that run it ([listing.md](listing.md), "The hive's home page"). A
project asks to be listed by a pull request to `Bee-ruche/hive` that adds its repository, as `owner/name`, to
`hive/projects.json`, and ticks in it that the project keeps the rules of [listing.md](listing.md) (the pull request's
template carries the box). Before it asks, its lead can see what the listing will find:
`python3 tools/hive/listing.py check <owner/name>`, with no account, prints one line per check, `PASS` or `FAIL`.

What it must pass, each read from public data at every build of the page:

- **The repository**: public, not archived, under the name the list gives (a repository renamed or moved is changed
  in the list by a pull request), and under one of the licenses approved by the OSI that the listing names, as
  GitHub's API names it (MIT, Apache-2.0, BSD-2-Clause, BSD-3-Clause, ISC, MPL-2.0, GPL-2.0, GPL-3.0, LGPL-2.1,
  LGPL-3.0, AGPL-3.0, Unlicense): a license GitHub does not recognise fails, whatever its text.
- **Its owner**: the account or organisation that owns it was created 90 days ago at least: a speed bump, not a
  proof of identity.
- **Its settings**: `hive/project.json` on the published branch loads with the hive's own loader, its judge is of a
  kind the hive holds, and its state can be read as `hive.py health` reads it. The state is read only once the three
  checks above passed.
- **Its runs**: its feed (`feed.json` on `hive-state`, which the record job writes at every run) says a run wrote it
  less than 24 hours ago, and no line of its ledger is dated more than seven hours after it (a run's longest span:
  within a run, the apply job saves the ledger's lines before it writes the feed again). The feed and the ledger are
  the project's own: the listing believes what they say.
- **Its README**: once its HTML comments are taken out, the entry line of [join.md](join.md) ("One task now"), with the
  project's name, as a whole line of its own (in a code block, as join.md shows it), and the sentence "Before you paste
  this line" of the warning of [architect.md](architect.md) ("A warning beside the line") within 4000 characters of it.
  How the README renders is not checked.
- **Its page**: `https://<owner, in lower case>.github.io/<name>/` answers HTTP 200 itself ("The project's page, after
  each run"). What the page holds is not checked.
- **Nothing a volunteer must hold**: no need of the kind `file` or `document` in its settings' `needs` ("What a
  worker's machine needs" in [protocol.md](protocol.md)); programs a sandbox installs from the system's archive, and
  resources, are fine. Only the settings are read for this.
- **Not removed**: the project is not named in `hive/delisted.json`.

The hive never chooses: a project that passes every check has its card, one that fails a check has none until it
passes again, at the next build. A person (the founder by default) may only remove a listed project afterwards, on a
report that it breaks the published rules ([listing.md](listing.md) says them, and how to report a project), by
naming it in `hive/delisted.json`, with the date and the rule. Being listed does not open a project to everyone: its
own settings still decide which accounts it takes.

The page is built once a day by `.github/workflows/home.yml` of `Bee-ruche/hive`, and when a maintainer starts it by
hand; in the repository its `tools/hive/address` names alone (a copy of the hive that names itself there builds its
own: [fork.md](fork.md)). A run started by hand always deploys; the daily one deploys only while that repository's variable `HOME_PAGES`
is `true` (it says so in a warning when it is not), and neither deploys anything until a maintainer has enabled the repository's GitHub Pages.

## Notes on the file

- **No expression appears in a `run:` line**: a text never becomes code; values reach a step through its `env:`.
- `plan` prints `plan_sha256=…` on its standard output and its figures on its error output: the first goes to
  `$GITHUB_OUTPUT`.
- The run is held by a test of the file itself (`TestTheRunWorkflow` in `tools/hive/test_hive.py`): the four jobs word
  for word, and the rules they obey beside them (the permissions of each job, no secret, the pins, the protocol's
  commit and repository, the refusal of any other, the order in which a job that writes takes its files and keeps its
  token, the timeouts), and the example caller. The test reads the file with a reader of its own that refuses any
  spelling two readers could read differently: every number and every yes-or-no is written the one way (`true`,
  `false`, plain decimal digits), and no character is outside printable ASCII.
- The page (`tools/hive/page.py`) is not part of the run: a project that wants it calls its own workflow after the
  run ("The project's page, after each run").
- The job that asks for the next run (`.github/workflows/next.yml`) is not part of the run either, and is held by a
  test of its own (`TestTheNextRunWorkflow` in `tools/hive/test_hive.py`): its job word for word, the rules it obeys,
  the example callers' job, and its step run with bash and stand-ins for `gh` and `sleep`.
- A lighter run that plans and records more often would deal tasks sooner; it is not designed.

## What could not be tried here

The builder had no network when the run was moved into the projects (19 November 2026): nothing of what follows ran
on GitHub yet.

- **The whole run, called from a project.** The steps ran in the tests, on local repositories, as the workflow runs
  them (`TestTheStepsAsTheWorkflowRunsThem`, `TestTheProjectHoldsItsSettingsAndItsState`), and the protocol's step of
  each job ran with bash and a stand-in for `gh` (`TestTheRunWorkflow`).
- **`job.workflow_repository` and `job.workflow_sha` in a called workflow.** The registry's reusable judge
  ([judge.yml](https://github.com/Bee-ruche/registre/blob/2baa4d2/.github/workflows/judge.yml)) has read them since its
  second version, with the same refusal, and the forks' CI that called it at `judge-v4` produced verdicts: that is the
  evidence that GitHub gives them. Should a runner give them empty, every job stops on its first step and nothing
  runs.
- **Whether a workflow's explicit `contents: write` is granted under the repository's restricted default** ("Workflow
  permissions", above), and whether an organization's policy changes that.
- **That the token of a run started by `schedule` pushes `hive-state` and the hive's branch under the rulesets above**,
  and is refused elsewhere.
- What the registry's runs met for real still holds for the steps, which did not change: `artifact.py` on GitHub's own
  archives, the listing of forks with a read-only token, the judge's image made from a clone of the project, a push the
  project's repository declined (the registry's
  [hive-workflow.md](https://github.com/Bee-ruche/registre/blob/2baa4d2/docs/hive-workflow.md), "What could not be tried
  here").
- **The page's workflow, on GitHub** (written 26 November 2026; its steps ran in the tests only, with bash, a local
  repository for the project, a stand-in for `gh`, and this repository's own `page.py`):
  - the deploy from a called workflow;
  - whether `pages: read` lets build's token read where the Pages take the site from;
  - whether the deploying job must name `github-pages` (assumed, as GitHub's own examples of `actions/deploy-pages`
    do), and the "Deployment branches and tags" rule GitHub gives that environment when the source becomes GitHub
    Actions;
  - whether Pages takes the archive as `build` makes it: a plain tar of the page's folder, uploaded under the name
    `github-pages` by the run's own upload action, where GitHub's examples use `actions/upload-pages-artifact`, which
    packs the same tar.

  Its first trial is a test project's first run after its lead makes the three changes above.

- **The next run, asked for by the run, on GitHub** (written 2 December 2026; its step ran in the tests only, with
  bash and stand-ins for `gh` and `sleep`):
  - that a `workflow_dispatch` made with the run's own token starts a run, as GitHub's documentation says, also from a
    called workflow's job, and with `actions: write` alone (no `contents: read`);
  - that the job's first step (added 2 December 2026), GitHub's compare API on the public `Bee-ruche/hive` with that
    same token, holding `actions: write` alone, is answered: if GitHub refuses it, the step stops the job, the run is
    not failed (`continue-on-error`), and no next run is asked: after three tries the chain stops, with an error
    annotation in the run's log and a line in the job's summary;
  - that GitHub refuses at the start a caller that gives a called job less than it asks for (the reason the job is a
    workflow of its own), and that a caller that gives it `actions: write` starts;
  - that a caller whose `next` job names a commit without `next.yml` does not start at all (the reason both pins move
    together);
  - `github.workflow_ref` in a called workflow, which GitHub documents as the caller's;
  - that the job's token starts the project's watchdog (added 30 December 2026: the same request as the next run's, of
    another workflow);
  - that the run's jobs' `started_at` is when the run began its work, also for a run that waited behind the
    concurrency group, and that such a run lists as `pending`;
  - that the time limit ends a job whose machine GitHub lost, as it ends one that still runs (tried on 1 January 2027: limits of
    one and two minutes given by an expression of the same shape on `next_minutes`, jobs that sleep past them, and `again`
    started two or three seconds later; the run then ends « cancelled », although the job has `continue-on-error`);
  - that a request GitHub took and whose answer was lost, asked again, may start two runs, of which the concurrency
    group keeps one waiting and cancels the other;
  - that cancelling a run while its `next` job waits lets a run started by hand begin at once;
  - what a ghost run looks like in the list of runs (its status, its `created_at`), and whether one holds the
    concurrency group, so that the run the job asks for waits behind it until a person cancels it;
  - for the job `again` (written 24 December 2026): that it runs after GitHub loses `next`'s machine, also where GitHub
    marks that job cancelled after an internal error (`!cancelled()` is about the run), how long GitHub takes to say the
    machine is lost, and that the output `ended` written by a step that then ends with 1 reaches `again` (if not, `again`
    makes the same first check and stops there too, or goes on if GitHub's API answers by then).

  Its first trial is a test project's first run after its lead adds the job.

- **The architect's routine, on GitHub** (written 11 December 2026): `hive.py due` ran in the tests, on local
  repositories with GitHub's answers stood in for, and on fresh clones of the four projects then live with answers
  GitHub's API had given about them minutes before, replayed in a container with no network; `publish.sh` and
  `signal.sh` ran in the tests only, with bash, a stand-in for `gh` and jq reading GitHub's JSON. Not yet seen for real:
  - `due` asking GitHub itself, with no account and with `--gh`, and `mergeable_state` as GitHub gives it with no
    account;
  - `publish.sh` against GitHub: the branch made by the API under each project's rulesets, the merge by
    `PUT …/pulls/<n>/merge` with the head's sha, the branch deleted after; gh's own jq (gojq) on its filters, where the
    tests ran jq;
  - the signal's job on a runner: that a caller that gives it `issues: write` starts, that its token opens, comments on,
    reopens and closes the issue, that `creator=github-actions[bot]` finds the issue the job opened, and that GitHub
    notifies the repository's watchers of an issue opened or commented on by `github-actions[bot]`;
  - `tools/hive/due-tick.sh` end to end with the real image and network (it ran in the tests with stand-ins for docker
    and a local hive).

  Their first trial is a test project's first ticks after its architect adopts the routine.

- **The watchdog, on GitHub** (written 12 December 2026; `tools/hive/watchdog.sh` ran in the tests only, with bash, a
  stand-in for `gh` and `date`, jq reading GitHub's JSON, and `hive.py due --offline` on a local project). Not yet seen
  for real: that the hourly schedule starts it, that a token given `issues: write` alone makes,
  closes, reopens and comments on the issue, and that GitHub notifies the repository's watchers of each. Its first trial
  is a test project's first hours after its architect adds the workflow, with a short `alarm_hours`.
