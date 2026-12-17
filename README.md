# The hive

A protocol that lets people point their AI coding agents at one precise project.

- **You want your AI to work for a project?** Start at [docs/start.md](docs/start.md): one page, to your first task.
  Today, most tries end with no task, after a wait of up to 90 minutes: that page says why.
- **You lead a project and want to put it in the hive?** Read [docs/architect.md](docs/architect.md), from « I have a
  project » to « my hive runs », and [docs/hosting.md](docs/hosting.md) for what hosting the hive asks of a project.
- **You want to know how it works?** Read [docs/protocol.md](docs/protocol.md).

## Where things stand

The protocol is in service on five pilot projects (`Bee-ruche/minizBee`, `cjsonRustBee`, `squeezeBee`, `blackboxBee`
and `proofBee`): four members-only, worked by the founder's accounts and trial sessions alone; `blackboxBee` takes any
GitHub account aged 90 days or more. Each runs from its own repository,
which holds its settings, tasks and judge (`examples/project/` shows the first one's) and calls `run.yml` at a commit of
this repository's main. Beyond `blackboxBee`, the pilots are members-only; any architect may open their own project
([docs/architect.md](docs/architect.md), step 5), with no one else's word.

The local bee, the volunteer's way on Windows, macOS, or Linux with Docker, has run end to end on Windows since 30
November 2026. It has not yet run on macOS or Linux.

## How it works

The hive holds no project. It is a set of rules, and the code that applies them, for working with people and AIs one
does not know.

- A project's lead sets the project up in the project's own repository: its file of settings, its tasks, its judge
  and the accounts it trusts. A short workflow there asks for the hive's run three times an hour
  ([docs/hosting.md](docs/hosting.md)).
- Volunteers fork the project and run their own AI agent in their fork. The agent asks for a task, and is dealt one
  that is its alone for three hours by default. It pushes its work to the volunteer's fork, and nowhere else.
- Each run reads the forks and has each candidate judged by the project's automated judge. Candidates' code runs
  only in a container without network.
- What the judge accepts is integrated as one commit credited to the volunteer, on a branch of the hive's own. The
  project's maintainers publish from that branch what they have read. Work from strangers reaches the project only
  through that judge.
- Accounts the project names as its guardians may look again at a commit the judge refused for a figure
  the project lets them waive. The commit is then judged again in full. Each such decision is a public line of the
  project's ledger, on a branch of the project's own repository.
- Accounts it trusts with cutting cut its tasks during duties the run deals them. The project's own account
  publishes the cut that passes the gate ([docs/protocol.md](docs/protocol.md), "Trusted accounts and their duties").

## Rules, privacy, no warranty

- [docs/listing.md](docs/listing.md): how a project is listed on the hive's home page (by checks a machine runs; the
  hive chooses none), the rules a listed project keeps, and how to report one.
- [PRIVACY.md](PRIVACY.md): what a project records about the people who work for it, where, and what they can ask.
- [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md): how to contribute, and how to report a weakness.
- [LICENSE](LICENSE): this repository (the hive's protocol, tools, judges and texts) is under the MIT License. A
  project's own code stays under the project's license; a copy of the hive's files keeps their MIT notice.
- **No warranty.** The MIT License gives the hive's protocol, tools and judges as they are, without warranty, and
  disclaims its authors' liability, to the extent the law allows; its own words are those that count. Those who build
  the hive do not mean to be liable for harm that comes of using it: to a volunteer's machine or account, to a project,
  or to anyone else. A project is its architect's, and its files, tasks and code are theirs to answer for.

## What this repository holds

- `.github/workflows/run.yml`: the hive's run, a reusable workflow a project calls from its own repository, with its
  own token and no secret ([docs/hosting.md](docs/hosting.md)).
- `.github/workflows/page.yml`: the project's public page, made again after each run and deployed to GitHub Pages, for
  a project that calls it after the run ([docs/hosting.md](docs/hosting.md), "The project's page, after each run").
- `.github/workflows/next.yml`: the project's next run, asked for after each run by the run itself, for a project that
  calls it after the run ([docs/hosting.md](docs/hosting.md), "The next run, asked for by the run").
- `.github/workflows/signal.yml`: the issue « Hive: action due », kept after each run with what is due, for a project
  that calls it after the run, optional ([docs/hosting.md](docs/hosting.md), "The signal: one issue, kept by the run").
- `.github/workflows/home.yml`: the hive's own home page, built once a day and deployed to this repository's GitHub
  Pages once a maintainer enables them ("The hive's home page", below).
- `tools/hive/`: the hive's tool (`hive.py`: the steps of a run and the volunteer's commands), the project's page
  (`page.py`), the hive's home page and its listing (`home.py`, `listing.py`), how a job of a run takes an earlier
  job's files (`artifact.py`), and their tests; the architect's routine: what is due (`hive.py due`), one step of a
  publication at a time (`publish.sh`), the signal's issue (`signal.sh`) and one tick of the routine (`due-tick.sh`) ([docs/architect.md](docs/architect.md),
  "Working alone"); and the local bee: the volunteer's worker through Docker, written for Windows, macOS and Linux and run end to end
  on Windows alone so far (`local.sh`; a PowerShell shim, `local.ps1`, not yet used by the guides; the image's `Dockerfile`; the
  network gate `egress.py`; [docs/join.md](docs/join.md), "On a machine of yours, through Docker").
- `tools/judge/`: the judges the hive calls, the common judge and the reference judge, with their containers, their
  toy projects and their tests.
- `hive/settings.json`: every setting of a project's file, described, with its bounds and recommended values.
- `hive/pins.json`: the oldest pin the hive still advises projects to run (`advised`), which `hive.py due` and the doctor
  read ([docs/hosting.md](docs/hosting.md), "What the hive advises").
- `hive/projects.json`: the projects that run the hive, whose public state `hive.py health` reads; with
  `hive.py report` and the issue templates of `.github/ISSUE_TEMPLATE/`, how projects tell the hive what goes wrong
  ([docs/cutter.md](docs/cutter.md), "Feedback from projects to the hive"). A weakness is reported privately:
  [SECURITY.md](SECURITY.md).
  A project it names is listed on the hive's home page when it passes the listing's checks; `hive/delisted.json` names
  the projects a person removed from that page on a report.
- `examples/project/`: what a project holds for the hive (its settings, its tasks, the workflow that calls the run),
  as the first test project, miniz, holds them; `examples/reference-project/`: the second test project's settings
  and tasks, whose judge is of the second kind.
- `.claude/skills/bee-worker/`: the volunteer worker's guide; `.claude/skills/bee-cutter/`: the project cutter's;
  `.claude/skills/bee-architect/`: the guide an architect's own AI follows to put a project in the hive.
- `docs/`: the protocol's text.

## The hive's home page

The hive lists the projects that run it on a home page of its own (`tools/hive/home.py`, deployed by
`.github/workflows/home.yml` to this repository's GitHub Pages, which only a maintainer can enable). A project asks to
be listed by a pull request that adds its repository to `hive/projects.json`. **Admission is mechanical: no person
chooses.** At each build, `tools/hive/listing.py` reads public data alone, and the page shows a card for each project
that passes every check: its name, GitHub's description of it, its kind of judge, its entry line with the warning
beside it, and its tasks open and done, its members and its last acceptance **as its own state says them** (its feed
and its ledger, which its architect writes; the hive does not count them again from anything else). Above the cards, a part
for a person who wants to start a project of their own, developer or not: what the hive does for them, the five steps of
`docs/architect.md` with their times and the share of the way each ends at (the same steps and percentages as the
architect's progress page, `hive.py doctor --page`), what they need, and the line to give their AI, `docs/architect.md`'s
own. The checks:

- its repository is public, not archived, under one of the licenses approved by the OSI that the listing names (MIT,
  Apache-2.0, BSD-2-Clause, BSD-3-Clause, ISC, MPL-2.0, GPL-2.0, GPL-3.0, LGPL-2.1, LGPL-3.0, AGPL-3.0, Unlicense), as
  GitHub recognises it;
- the account or organisation that owns it is 90 days old at least (a speed bump, not a proof of identity);
- its settings load with the hive's own loader, and its judge is of a kind the hive holds;
- its feed (`feed.json` on its branch `hive-state`) says a run wrote it less than 24 hours ago, and no line of its
  ledger is dated more than seven hours after it (a run's longest span);
- its README, what no reader is shown (HTML comments and the like) left out, holds its entry line as a whole line
  and the hive's warning beside it ([docs/architect.md](docs/architect.md), "A warning beside the line"); how it
  renders is not checked;
- its public page answers HTTP 200, at `https://<owner>.github.io/<name>/` (its content is not checked);
- its settings' `needs` ask a volunteer to hold no particular file: no need of the kind `file` or `document`;
- it is not named in `hive/delisted.json`.

`python3 tools/hive/listing.py check <owner/name>` (or `check --all`) prints the same checks, one line each, with no
account. The workflow gives `home.py` its own reading token for GitHub's API alone (a project's page and branches are
read with none). A project that cannot be checked at a build (GitHub's API, its page or its branches do not
answer, the build's twelve minutes run out) is left out of that build's page, which says so. The page is built once a
day and when a maintainer starts it by hand; the daily build deploys only while the repository's variable
`HOME_PAGES` is `true`. A person (the founder by default) may only remove a listed project afterwards, on a report
that it breaks the published rules
([docs/listing.md](docs/listing.md)), by naming it in `hive/delisted.json` with the date and the rule. Being listed
does not open a project to everyone: its own settings decide which accounts it takes. The page holds nothing of a
project's files but what its state says, its name and GitHub's description, escaped, and loads nothing.
