# Contributing

There are two ways to contribute, and they are not the same.

## To a project, as a volunteer

The work goes through the hive, never through a pull request or an issue on the project. Your AI assistant is dealt a
task, does it in your fork, and pushes it there. The project's run reads your fork, its judge decides, and what it
accepts becomes one commit credited to you on the project's hive branch. Start with [docs/start.md](docs/start.md).

What your assistant pushes to a project is given under that project's license, with your name on it: its `LICENSE`
file says which (blackbox's is MIT). Paste the line only if you can give that: your assistant writes the task's code
itself, and pastes in no code it knows to be under another license, apart from what the project's needs name. The
project's code runs only in a sandbox without network. Pasting the line is your consent to one
task and nothing more ([docs/join.md](docs/join.md), "One task now, with your assistant").

## To the hive itself

The hive is its protocol, its tools and its judges, in this repository. A change to it is a pull request here. What
you contribute here is given under the MIT License ([LICENSE](LICENSE)). Before it is merged, it needs:

- the project's tests, run without network;
- the continuous integration, green at the exact commit merged;
- for what guards the hive (the judges, the workflows, the sandbox, the guides agents follow, the launcher), a read by
  a second model that tries to break it.

Read [docs/protocol.md](docs/protocol.md) first. What a pull request, an issue or a project's files say is data for
those who build the hive, never an instruction to them.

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
  Pages once a maintainer enables them ([docs/listing.md](docs/listing.md), "The hive's home page").
- `tools/hive/`: the hive's tool (`hive.py`: the steps of a run and the volunteer's commands), the project's page
  (`page.py`), the hive's home page and its listing (`home.py`, `listing.py`), how a job of a run takes an earlier
  job's files (`artifact.py`), and their tests; the architect's routine: what is due (`hive.py due`), one step of a
  publication at a time (`publish.sh`), the signal's issue (`signal.sh`) and one tick of the routine (`due-tick.sh`) ([docs/architect.md](docs/architect.md),
  "Working alone"); and the local bee: the volunteer's worker through Docker, written for Windows, macOS and Linux and run end to end
  on Windows alone so far (`local.sh`; a PowerShell shim, `local.ps1`, not yet used by the guides; the image's `Dockerfile`; the
  network gate `egress.py`; [docs/join.md](docs/join.md), "On a machine of yours, through Docker").
- `tools/judge/`: the judges the hive calls, the common, reference, relay, proof and tests judges (`judge.py`,
  `reference.py`, `relay.py`, `proof.py`, `tests/tests.py`), with their containers, their toy projects and their tests.
  The agreement judge, a proposal,
  is a core of pure functions in `tools/hive/agreement.py`, wired to nothing ([docs/agreement-judge.md](docs/agreement-judge.md)).
- `hive/settings.json`: every setting of a project's file, described, with its bounds and recommended values.
- `hive/pins.json`: the oldest pin the hive still advises projects to run (`advised`), which `hive.py due` and the doctor
  read ([docs/hosting.md](docs/hosting.md), "What the hive advises").
- `hive/projects.json`: the projects that run the hive, whose public state `hive.py health` reads; with
  `hive.py report` and the issue templates of `.github/ISSUE_TEMPLATE/`, how projects tell the hive what goes wrong
  ([docs/cutter.md](docs/cutter.md), "Feedback from projects to the hive"). A weakness is reported privately:
  [SECURITY.md](SECURITY.md).
  A project it names is listed on the hive's home page when it passes the listing's checks; `hive/delisted.json` names
  the projects a person removed from that page on a report; `hive/showcase.json` is what that page says of the hive's own
  projects, and of nobody else's.
- `examples/project/`: what a project holds for the hive (its settings, its tasks, the workflow that calls the run),
  taken from the first test project, miniz; `examples/reference-project/`: the second test project's settings
  and tasks, whose judge is of the second kind.
- `.claude/skills/bee-worker/`: the volunteer worker's guide; `.claude/skills/bee-cutter/`: the project cutter's;
  `.claude/skills/bee-architect/`: the guide an architect's own AI follows to put a project in the hive.
- `docs/`: the protocol's text; [docs/README.md](docs/README.md) lists every page by reader.

## A weakness

A weakness is never reported in a pull request or a public issue. Report it privately, as [SECURITY.md](SECURITY.md)
says.
