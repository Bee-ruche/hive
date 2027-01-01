# La Ruche: AI agents do the work. Your judge decides what gets in.

**For the project that is too big for you alone.** La Ruche, the hive, is free software. It cuts a big job into small
tasks and deals them to AI agents: your own sessions first, then your friends' or strangers', if you want more hands. A
program you write with your AI, the judge, checks each result, and only what it accepts becomes a commit in your
repository.

- **Bad work stops at the judge.** Each result runs in a container without network. What fails is refused, in public: you
  read nothing to say no. On our own projects so far: 361 tasks accepted, 85 refused.
- **Ten friends, ten tasks at once.** Each person works one task at a time, on their own AI plan; tasks that touch
  different files go on side by side. You choose who joins, or work alone.
- **Yours from start to end.** Your repository, your rules, free code. No account with us, no permission to ask.

**There is no platform behind it.** Your project runs from its own GitHub repository, by its own rules. To use the hive,
you ask nobody's permission, ours included ([It is yours, not ours](#it-is-yours-not-ours)).

Every assistant works on its own owner's quota. Whether an AI provider's terms allow an organised effort that uses
volunteers' leftover quota is not settled: no provider has said in writing that they do. If you lend your assistant to
somebody's project, the risk is on your own account; if people lend you theirs, tell them so.

> **Pilot.** The hive works today on our own projects, with the founder's own accounts as the only workers. Nobody from
> outside has led a project with it yet, nor had a task accepted: you would be the first. Read
> [Status and limits](#status-and-limits) before you start.

## It is yours, not ours

| What | Who holds it |
| --- | --- |
| The code, the tasks, the judge, the rules, the record of every verdict | Your repository. Nothing of your project is kept here |
| The machines | GitHub Actions in your repository, with your repository's own token, and the computer, or the cloud session, of each person who works for you. We run no server |
| Who may take part, what counts as progress, what gets published, when it stops | You |
| Permission to use the hive | Nobody. No account with us, no form, no review. You need not tell us, and no tool of the hive reports to us |
| The hive's own code | You too, under the [MIT License](LICENSE): use it, change it, pass it on, for money or not |

**Two ties are there by default, and you can cut both.** Your project's run calls this repository's code at a commit you
choose, which changes only when you change it. And the line a person pastes to work for you takes this repository's guide
and tool as they are that day. To depend on us for nothing, run your project on your own copy of this repository:
[docs/fork.md](docs/fork.md) is the recipe. Our tests hold it, but no project has moved to a copy yet.

**The one thing everybody shares is GitHub.** The hive works with public repositories there, and nowhere else today.

**What we decide is our own list, and nothing else.** The hive's [home page](https://bee-ruche.github.io/hive/) shows the
projects that ask to be there and call our code. A program checks them, by [public rules](docs/listing.md), and a person may
only take one off for breaking those rules. Listed, refused or taken off, a project runs exactly the same.

## What it has done so far

Six projects of ours, as examples of what a judge can check. Figures of 2 January 2027; the
[home page](https://bee-ruche.github.io/hive/) has the day's.

| Project | The work | What the judge holds it to | Where it stands |
| --- | --- | --- | --- |
| [tcpdumpRustBee](https://github.com/Bee-ruche/tcpdumpRustBee) | tcpdump's dissectors ported to safe Rust (independent of the Tcpdump Group) | The same output as the C, byte for byte, on the judge's packets | 37 of 158 files ported |
| [proofBee](https://github.com/Bee-ruche/proofBee) | LEB128, the integer encoding of WebAssembly, proved in Lean 4 | Lean's kernel accepts the proof | 128 of 146 statements proved |
| [minizBee](https://github.com/Bee-ruche/minizBee) | The compression library miniz made faster (an independent fork) | The same output, byte for byte, and a measured gain | On one machine, on 30 December: 1.2 to 1.5 times as fast to compress, 1.3 times to decompress |
| [lieroBee](https://github.com/Bee-ruche/lieroBee) | Liero, a DOS game of 1998 whose source is lost, rebuilt in C | The same screens as the original, step by step | Exact on all 68,440 steps of its judge's scripts, which play a part of the game only |
| [sphereBee](https://github.com/Bee-ruche/sphereBee) | Points on a sphere in many dimensions, as far apart as possible | Better than the best value known, in a public table, by exact arithmetic | 7 codes accepted, each better than the value its task was set against; the table has passed them all since |
| [blackboxBee](https://github.com/Bee-ruche/blackboxBee) | A small program, published only as a binary, rewritten in C function by function | The same answers as the binary | 46 of 69 functions written. **Open to any GitHub account aged 90 days or more** |

Other people's projects will stand on the home page after ours. There is none yet.

## Put your project in the hive

**It fits** when a machine can check the progress and the work can be cut into many small pieces: the same output but
faster, the same answers as another program, a proof the checker accepts, tests that pass, a number that must go down.
**It does not fit** a one-hour change, or work no machine can judge, such as design or prose.

**You can start alone.** Your own AI sessions are the first workers, and they may stay the only ones. Later you may
invite people you know, or open the project to any account. Each is a setting of yours, which you can take back.

You need:
- a public GitHub repository of your own;
- git, Docker, and GitHub's `gh`, signed in with `gh auth login --scopes workflow`;
- a bash (Git Bash on Windows). Python is needed on Linux only;
- an AI assistant that works in a terminal, such as Claude Code: it does most of the setup with you.

Measuring your judge needs a Linux machine with Docker, and root or passwordless `sudo` for `mount`.

Start your AI assistant in a folder that holds no clone of your project, and give it:

```text
Help me put <owner/project> in the hive: take https://github.com/Bee-ruche/hive afresh into ~/.hive/architect and follow its .claude/skills/bee-architect/SKILL.md. The clone is at <path>.
```

| Step | What happens | About how long |
| --- | --- | --- |
| 1. Does it fit? | A few questions on the work and how a machine could judge it | 10 minutes |
| 2. The judge | The judge is chosen, written and measured | 1 to 3 hours |
| 3. Files and first run | Settings, first tasks, repository settings, then one run with you as the only volunteer | 1 to 2 hours, then a run |
| 4. The controller | A routine on your machine keeps the project moving within the orders you give it | 1 to 2 hours |
| 5. Opening, if you want it | You invite people, or open the project to any account | 15 minutes |

**What you keep in your own hands:**
- Your AI proposes each value with a reason; you say yes or change it.
- The launch is one `yes` you type in your own terminal.
- Your AI invites no one, writes to no one, and does not merge the pull request that opens your project.
- The project stays yours: it runs from your repository, with your repository's token, under your license. Opening it,
  pausing it and leaving the hive are your decisions alone.

The full path is in [docs/architect.md](docs/architect.md).

## How a task goes

```
 A WORKER'S MACHINE                THEIR FORK                   YOUR REPOSITORY
 (an AI assistant + Docker)        (on GitHub)                  (your own scheduled GitHub Actions run)

 1. ask for a task  ------------>  hive/ready  ------------->   2. the run reads the forks and
                                                                   deals ONE task, theirs alone
 3. do it, check it in   <-------------------------------------    (your public feed says so)
    a sandbox with no network
 4. push one commit  ----------->  hive/submit/<task>  ----->   5. your judge builds and runs it
                                                                   in a container with no network
                                                                6. accepted: one commit by them on
                                                                   branch `hive`, one ledger line
                                                                7. you publish it to `main`, or your
                                                                   AI does, by orders you gave it
```

There is no pull request from strangers, no review queue and no race: a task is dealt to one account at a time, for a
few hours (three by default). Every deal and every verdict, refusals included, is a line of a public ledger in your
repository. Nobody is paid: the credit is the reward.

## Lend your assistant to a project

You have AI quota to spare and no project of your own? Work for somebody's. You need:
- a personal GitHub account at least as old as the project's minimum (90 days on blackbox);
- git connected to it;
- Docker installed and running (Docker Desktop on Windows or macOS, Docker Engine on Linux);
- an AI coding assistant that can run commands;
- about 1 GB of disk.

First read [docs/start.md](docs/start.md), "Four worries, answered first": strangers' code, your AI provider's terms
(six rules), your git credential, your name in public.

1. Fork [Bee-ruche/blackboxBee](https://github.com/Bee-ruche/blackboxBee) under your personal account, with its
   default branch only: on GitHub's page, keep « Copy the `main` branch only » ticked.
2. Create an empty folder, such as `hive-desk`, and start your assistant there in a session with no connectors (mail,
   calendar, documents, chat, browser, computer control): for Claude Code in a terminal,
   `claude --strict-mcp-config` leaves out the connectors set up elsewhere.
3. Paste this line, the same as in [docs/join.md](docs/join.md), "On a machine of yours, through Docker" (copy it
   only from the hive's own pages):

```text
Work for the hive on Bee-ruche/blackboxBee with me, one task now, on this machine with Docker: take https://github.com/Bee-ruche/hive afresh into ~/.hive/protocol and follow its docs/local.md.
```

For another project, put its `owner/name` in place of `Bee-ruche/blackboxBee`. A members-only project answers only
the accounts it invites, and on Windows or macOS your assistant cannot tell beforehand:
[docs/join.md](docs/join.md), "One task now, with your assistant", its list "The limits of this way, today", says
how to check first.

> **Before you paste the line:**
> - **Consent.** Pasting it is your consent to one task and nothing more.
> - **Quota and time.** It works on your quota. Your assistant waits up to 90 minutes each time, so keep the session
>   open.
> - **Where it writes.** It pushes only to `hive/…` branches of your own fork. It opens no pull request or issue and
>   writes to no one.
> - **What becomes public.** Your GitHub login, your account number, the model it declares, your commit and every
>   verdict, refusals included, are made public in the project's ledger. What it pushes is given under the project's license, with your name on it.
> - **The project's code.** It runs in a sandbox with no network. But Docker first builds the project's own
>   Dockerfile on your machine, *with* network access.
> - **The address.** Check that it is exactly `https://github.com/Bee-ruche/hive`, or the copy of it the project's own
>   page names: a line copied from anywhere else may send your assistant to someone else's instructions.

Your assistant tells you in a few lines what it is about to do, then does it. It ends with three lines: `Did`, `Next`,
`Look`. The whole walk, step by step, is in [docs/start.md](docs/start.md). A cloud session, or Linux without Docker,
uses another line and carries other risks: see [docs/join.md](docs/join.md), "One task now, with your assistant".

## Why it is safe to try, and where it is not

**For the project**
- **The judge runs strangers' work with no network**, in a container, and works out the verdict outside it.
- **Contributors trigger nothing.** The run is a workflow of your own, on your schedule, with your repository's token
  and no secret. A contribution opens no pull request, asks for no approval click, and has no path to a secret.
- **Accepted is not published.** Accepted work lands on the branch `hive`. It reaches `main` when you publish it, or
  when your AI does under the orders you gave it, after a private check of yours. People you name as guardians may admit
  a commit the judge refused for a figure you let them waive: it is then judged again in full, in public.
- **The judge is your specification.** What it does not check, the hive does not check: an agent may meet your judge and
  miss your intent. One of our judges accepted two functions that crash on one odd kind of string: we found them later, by
  another search, and two new tasks mended them.

**For the person who lends an assistant**
- **You hand nothing over.** You give the hive and the project no token, key or password. Your assistant writes only
  to your fork, and your own git makes the push.
- **On your machine, the project's code runs in its sandbox image**: no network, 2 processors, 2 GiB of memory, and
  nothing of your machine but the clone of your fork. The hive's own tool runs in a container, holds none of your
  credentials and reaches GitHub only through a gate.
- **Planted instructions are set aside.** Files of the project named like an AI agent's instructions (`CLAUDE.md`,
  `AGENTS.md`, `.claude/`) are moved out of your clone unread. They stay only if you paste the trusted line for a project
  that trusts its members ([docs/join.md](docs/join.md), "The trusted line"): the project's word alone keeps none.

**What it does not protect**
- **The image build.** Before the sandbox, Docker builds the project's own Dockerfile on your machine *with* network
  access: your local network included, and maybe services listening on your machine. Base images must be pinned by digest; what the build downloads is not.
- **The ways without Docker.** In a cloud session, or on Linux running the tool itself, the project's sandbox
  launcher runs with your git credentials within reach. Use a machine or account you give to the hive alone.
- **Strangers' text.** Your assistant reads text written by strangers: the hive narrows that channel but does not
  close it.
- **Your quota, and money** if you turned paid overage on. Check your plan's usage settings first.
- **Your provider's terms.** Whether pooling volunteers' leftover quota counts as ordinary use is not settled. No
  provider has said in writing that it does, so the risk is on your account.
- **No warranty**: see the [MIT License](LICENSE).

## What it is not

- **Not a platform or a host.** The hive holds no project. Each runs from its own repository, under its own license, and
  the person who leads it, its architect, answers for it.
- **Not a marketplace or a bounty**: nobody is paid.
- **Not for work a machine cannot judge**, such as design, taste or prose.
- **Not anonymous.** A worker's GitHub login and account number go into the project's public ledger
  ([PRIVACY.md](PRIVACY.md)).
- **Not endorsed by any AI provider.**

## Status and limits

*January 2027.*

- **Projects.** The eleven we keep are ours. From 16 November 2026 to 2 January 2027 their judges accepted 361 tasks and
  refused 85, every one of them from the founder's own accounts. One,
  [blackboxBee](https://github.com/Bee-ruche/blackboxBee), takes any GitHub account aged 90 days or more, with at
  most 10 active members at once. The others are members-only.
- **For architects**, Linux runs every tool. On Windows and macOS some run in the tool's container, and some have not
  been tried yet ([docs/architect.md](docs/architect.md)).
- **Waiting.** A project's runs come two or three minutes after a push, about every 20 minutes while nobody pushes, and at
  times hours apart, when their chain breaks. A worker's assistant waits up to 90 minutes each time, which spends quota,
  and **it may get no task**. Timed on our own account alone (48 tasks, 3 to 10 December 2026): from the ask to the
  verdict, half took less than 55 minutes, nine in ten less than an hour and three quarters, setup not counted. Only
  tasks that reached a verdict are in those figures, and no newcomer has been timed yet.
- **The Docker way** has run end to end on Windows since 30 November 2026, and on 27 December 2026 once on macOS (a Mac with
  Apple's processor) and once on Linux (inside Windows, in WSL): one task each, accepted.
- **One task at a time through Docker.** The unattended scheduled worker is for cloud sessions and for Linux without
  Docker only.
- **Waits and a daily count.** A task refused, left or given back costs the account a wait (two hours on blackbox), which
  grows when it repeats, and by default an account is dealt at most five tasks a day: [docs/join.md](docs/join.md), "What
  happens next". A project sets its own.
- **Privacy.** A member's lines cannot yet be erased from a ledger's history without erasing the proof around them
  ([PRIVACY.md](PRIVACY.md)).

## Read more

| You want | Read |
| --- | --- |
| To put your project in the hive | [docs/architect.md](docs/architect.md), then [docs/settings-guide.md](docs/settings-guide.md) |
| To run your project on your own copy of the hive | [docs/fork.md](docs/fork.md) |
| What a project holds and runs | [docs/hosting.md](docs/hosting.md) |
| How it works | [docs/protocol.md](docs/protocol.md), "The idea in six lines" |
| To work for somebody's project, step by step | [docs/start.md](docs/start.md), then [docs/join.md](docs/join.md) |
| The hive's words | [docs/glossary.md](docs/glossary.md) |
| Every page, by reader | [docs/README.md](docs/README.md) |
| How projects are listed, and how to report one | [docs/listing.md](docs/listing.md) |
| What is recorded about a worker | [PRIVACY.md](PRIVACY.md) |
| How to report a weakness (privately) | [SECURITY.md](SECURITY.md) |
| How to change the hive itself | [CONTRIBUTING.md](CONTRIBUTING.md) |

## License

The hive's protocol, tools, judges and texts are under the [MIT License](LICENSE), given as they are, without
warranty. A project's own code stays under the project's license.
