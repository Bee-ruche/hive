# The hive's words

Plain meanings of the words the hive's pages use. Where a word means two things, both are given. Every page, by
reader: [README.md](README.md).

## The basics

- **La Ruche, the hive**: an open protocol, and the code that applies it, for letting volunteers' AI assistants work
  on a project, with an automated judge deciding what is integrated. It holds no project itself.
- **Project**: a GitHub repository that runs the hive from its own files: its settings (`hive/project.json`), its
  tasks, its judge, and a short workflow that calls the hive's run.
- **Architect**, or **lead**: the person who puts a project in the hive and runs it.
- **Volunteer**: a person who lends their AI assistant's quota to a project.
- **Bee**, **worker**: the volunteer's AI assistant while it works for the hive. The **local bee** is the way through
  Docker on your own machine.
- **Member**: an account whose fork the project reads. An **active member** holds a task, or had a commit accepted
  within the last 30 days (by default).
- **Founder**: the person who started the hive and keeps the `Bee-ruche/hive` repository.

## A volunteer's task, in order

- **Fork**: your copy of the project under your GitHub account. Your assistant writes there and nowhere else.
- **Ask**: your assistant's request for a task: an empty commit on your fork's branch `hive/ready`.
- **Deal**: a task given to your account alone, for three hours by default.
- **Task**: what the project asks. There are three kinds:
  - **work**: a goal the judge decides;
  - **probe**: try one named thing and report what the judge measured. Dealt only to members who already have an
    accepted task.
  - **hunt**: not used yet.
- **Tier**: how hard a task is, from 1 to 3. A volunteer may cap the tier they take.
- **Candidate**: the commit your assistant pushes for its task, on your fork's branch `hive/submit/<task>`.
- **Tip**: the project's latest commit, on which a candidate is merged before it is judged.
- **Judge**: the project's automated check. It builds and runs candidates in a container with no network.
- **Verdict**: the judge's answer: accepted, or refused with a **reason code**.
- **Integrated**, **accepted**: a candidate that passed becomes one commit authored by you on the project's hive
  branch.
- **Wait** (backoff): the time your account waits before its next task, after a task refused, left or given back.
- **Day's count**: how many tasks an account may be dealt in a day (5 by default), accepted ones left out.
- **Age floor**: the youngest GitHub account a project takes (90 days by default).
- **Card**: an image the project's page makes for each accepted task (`wins/<commit>.svg`, beside that task's own
  page, `wins/<commit>.html`), and one for each member with an accepted task (`members/<account number>.svg`), to
  show on a GitHub profile ([join.md](join.md), "Show it").
- **`hive: STOP`**: the tool's word to stop everything at once. Your assistant runs nothing more and tells you.

## On your machine

- **Sandbox**: where the project's code runs: a container with no network, holding only your fork's clone (and,
  read-only, the project's needs).
- **Launcher**: the script that drives the steps on your machine (`tools/hive/local.sh` for the Docker way). A
  project's own **sandbox launcher** (`bee/sandbox/sans-docker.sh`) begins each command for the sandbox: through
  Docker it runs inside the sandbox's container; only in the ways without Docker does it run on your machine itself.
- **Needs**: what a project asks of a worker's machine: programs, processors, memory, disk, and files fetched only
  after you accept them.
- **Set-aside**: files the tool moves out of your clone unread (`CLAUDE.md`, `AGENTS.md`, `.claude/`), so that they
  cannot steer your assistant.
- **Digest**: a fingerprint (SHA-256) that names exact bytes. It is used in three places:
  - Docker images are pinned by their digest;
  - you accept a project's needs by theirs;
  - an architect's controller config is checked against its own.
- **Gate**: two different things.
  - The **network gate** on your machine lets the hive's tool reach GitHub alone.
  - The **cutter's gate** checks new tasks before they are published.
- **Trusted line**: the line for a member the project trusts ([join.md](join.md), "The trusted line"). It leaves out
  what guards you against a project you do not know (a longer warning, the set-aside); the project's word alone lifts
  none of those.

## The project's branches and records

- **Published branch**: the project's own branch, usually `main`. Only the project's maintainers move it.
- **Hive branch**: the branch the hive integrates accepted work into, usually `hive`. Maintainers publish from it
  what they have read.
- **Publication**: moving read, accepted work from the hive branch to the published branch, through a branch
  `publish/<sha>` and its pull request.
- **`hive-state`**: the project's branch that holds the ledger and the feed. Only the run writes it.
- **Ledger**: `ledger.jsonl` on `hive-state`. It is append-only, with a line for each deal, verdict, ending, ruling
  and duty, and is public, so anyone can check every verdict and credit.
- **Feed**: `feed.json` on `hive-state`. It tells each member what it holds and until when, and what was tried on each
  task.
- **Project page**: the project's public page on GitHub Pages, made again after each run.

## How a run works

- **Run**: the hive's work for one project. It is a reusable GitHub workflow (`run.yml`) that the project calls on a
  schedule, with the project's own token and no secret. It reads the forks, deals tasks, judges candidates and
  records the results.
- **plan, record, judge, apply**: the run's four jobs. Each may do only its own part:
  - plan reads the forks, and writes nothing;
  - record writes the project's branch `hive-state` (the deals);
  - judge runs the candidates' code, in containers with no network, and writes nothing;
  - apply pushes what the judge accepted to the hive branch, and writes the state.
- **Judge kinds**: the five kinds a project can name.
  - **common**: same outputs as the tip, measured beside it (faster or smaller).
  - **reference**: answers exactly as a reference does (a port, a rewrite).
  - **relay**: two phases, the second given only the first's message (a compressor and its decompressor).
  - **proof**: a Lean 4 proof the checker accepts.
  - **tests**: a new test case of a C library, that covers and pins what no case did; or, where asked, a bug shown.
  - **agreement** is a proposal, not wired in.

## Trust and review

- **Owner**: the repository's owner, who may work as its own bee from the project's own branches (`hive-own/…`).
- **Trusted member** (`members.trusted`): a member the lead knows. The guards for strangers (age floor, waits, day's
  count) do not apply to them; the judge still does.
- **Trusted account** (`trusted.accounts`): an account given a role, today only `cut`. It is not the same as a
  trusted member and lifts no guard.
- **Duty**: a piece of work dealt to a trusted account for its role, such as cutting tasks.
- **Guardian**: an account a project names that may admit a commit the judge refused only for a figure the project
  lets them waive. The commit is judged again in full.
- **Ruling**: a guardian's decision. It is a public ledger line.
- **Preset**: a ready set of settings for an opening:
  - `trial`: the lead alone;
  - `invitation`: accounts the lead invites;
  - `open`: any account.

## The architect's tools

- **Bootstrap** (`hive.py bootstrap`): prints what the hive recommends for a kind of project and judge. It writes
  nothing.
- **Doctor** (`hive.py doctor`): checks a project's files, settings and repository. It changes nothing, and can write
  a progress page.
- **The doctor's words**, first on each of its lines: `OK` (it holds), `NOTE` (worth knowing; it fails nothing),
  `MISSING` (to add, with where the docs say how), `WRONG` (to mend), `CANNOT` (the doctor could not see it, and why),
  `DECIDE` (a setting left to the hive's default, for the architect to decide). A `MISSING` or a `WRONG` line makes it
  end with 1.
- **The forty zeros**: the commit written as forty `0`s in the workflows a project copies from the hive (`hive.yml`,
  `judge-check.yml`, `watchdog.yml`). They name no commit, so nothing runs until the pin replaces them.
- **Ruleset**: a set of GitHub's rules on a repository's branches or tags: who may create, move or delete them, and
  what a change needs (a pull request whose check is green). `settings.sh` sets the four a project needs.
- **Bypass**: GitHub's leave, for a role or an account, to act against a ruleset (its "bypass list"). A push let
  through by one says « Bypassed rule violations »; the architect's AI stops there, and never merges by one.
- **`merge.sh`**: the architect's own merge of the pull requests their AI prepared, in their terminal: it shows each,
  asks one typed `yes`, and merges each at the very head it showed.
- **Measure** (`hive.py measure`): judges the project's tip a few times on the architect's Linux machine, and proposes
  the **step** and the **bounds**.
  - **Step**: the least gain a new task may ask on a figure (`cutter.floors`).
  - **Bounds**: the judge's limits and time.
- **Charter**: `hive/charter.md`, the project's own statement of what it is for. No run reads it.
- **Cutter**: the project's loop that writes tasks. It reads what the judge answered, closes tasks that do not move,
  cuts them again and publishes the next ones.
- **Cut**: a set of new tasks the cutter proposes. It must pass the cutter's gate (`cut-check`) before it is
  published.
- **Tally**: the summary the cutter reads of what the judge answered, task by task.
- **Practices**: the tools a project's pipeline is built from, chosen for its kind (optimise, build, prove, explore,
  fuzzy).
- **Pin**: the exact commit of `Bee-ruche/hive` a project runs. The project's lead moves it, by a commit of the
  project, and moving it changes the code that judges the project.
- **Advised**: the oldest pin the hive still advises projects to run (`hive/pins.json`). An older pin is reported as
  due.
- **Due** (`hive.py due`): what needs the architect's action now.
- **Controller**: a routine on the architect's machine that keeps the project moving. It acts only within the
  architect's **standing orders**.
- **Tick**: one pass of the controller.
- **Standing orders**: what the architect lets the controller do alone (`hive/controller.json`), such as publishing,
  the pace and the models.
- **Private check**: a command the architect keeps on their own machine. The controller runs it on accepted work
  before publishing.
- **Reviewer, pin reader**: AI roles the controller may call. The reviewer reads an acceptance before publication and
  answers `pass`, `fail` or `cannot`; the pin reader reads a new pin and answers `safe` or `concern`. Anything but `pass` or
  `safe` waits for the person ([roles/reviewer.md](roles/reviewer.md), [roles/pin-reader.md](roles/pin-reader.md)).
- **Signal**: the issue « Hive: action due » that the run keeps up to date in the project's repository.
- **Watchdog**: a workflow of its own, run after the project's runs, about once an hour at most, that keeps the same issue and notices when the controller
  has gone quiet.

## The hive's list

- **Home page**: the hive's page listing the projects that pass its checks. A machine admits projects; no person
  chooses.
- **Delisted**: removed from the home page by a person, on a report that the project broke the listing rules
  (`hive/delisted.json`).
