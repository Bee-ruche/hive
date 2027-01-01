# The hive's list of projects

The hive's home page lists projects that run its protocol, so that volunteers can find them. This page says how a
project gets on that list, the rules a listed project keeps, and how a project leaves it.

**The hive chooses no project.** A machine admits a project to the list, by checks anyone can run. A person only
removes one afterwards, on a report that it breaks the rules below. A project that is not listed can still run the
protocol: the list is the hive's showcase, not a permission.

## How a project is listed

Its architect opens a pull request that adds the project to `hive/projects.json`, and ticks in its description (the
box of the pull request's template, [.github/pull_request_template.md](../.github/pull_request_template.md)) that the
project keeps the rules below. The project is shown on the home page while it passes every check of
`tools/hive/listing.py` (`listing.py check <owner/name>`):

- its repository is public, not archived, and under an open-source license the hive's list names (MIT, Apache-2.0,
  the BSD licenses, ISC, MPL-2.0, the GPL family, the Unlicense), as GitHub recognises it: a `LICENSE` file that holds
  the license's text and nothing else (what it does not cover, other authors' notices: in the README);
- its owner's account is at least 90 days old, the hive's own organisation aside (its projects are the hive's own
  showcase);
- its settings load, and its judge is of a kind the hive knows;
- its runs are alive, as its feed says: the feed says a run wrote it within the last day, and no line of its ledger
  is dated more than seven hours after it (a run's longest span: within a run, the ledger's lines are saved before the
  feed is written again);
- its README holds the entry line, as a whole line of its own, and beside it the warning of
  [architect.md](architect.md) ("A warning beside the line"), with what no reader is shown (HTML comments, CDATA,
  processing instructions, declarations) left out;
- its public page answers;
- it asks volunteers for no file or document (no need of the kind `file` or `document`; programs and resources the
  sandbox installs are fine): an architect may ask that of their bees, but such a project is not shown on the hive's
  page;
- it was not removed under this page (`hive/delisted.json`).

A project that stops passing a check leaves the page at its next build, and comes back once it passes again. A
project that cannot be checked at a build (GitHub, its page or its branches do not answer, the build runs out of
time, its checks stop on an error) is left out of that build's page, which says so. A removal, like a check a project
stops passing, takes effect at the next build that GitHub answers: a build GitHub answers nothing writes no page, and
the page stays as it was.

## What the checks do not do

The checks are a machine's, and they check less than a person reading the project would:

- **What a card shows is what the project's own state says.** Its runs being alive, its tasks open and done, its
  members and its last acceptance come from its feed and its ledger, which its architect's runs write on its own
  repository. The hive reads them as its own tools read them, and does not count them again from anything else.
- **Only the settings' `needs` are read** for what a volunteer must hold: not the tasks, nor the project's code.
- **The owner's age is a speed bump**, against a project made for the day, not a proof of anyone's identity.
- **The page check is that the address answers HTTP 200**, not what the page says.
- **The README check reads its text, not how it renders**: whether the warning shows beside the line on GitHub is not
  verified.
- **A license GitHub does not recognise fails**, whatever its text says: GitHub's name for it is what is read.
- **None of it checks the rules below.** A project that passes every check may still break one; the report and the
  removal are for that.

## The rules a listed project keeps

A listed project, its tasks and its files:

1. break no law, of the country of its architect or of the hive's;
2. hold or ask for no malicious code: nothing written to harm a machine, a person or a service, and nothing that
   gets past a protection (a licence check, a copy protection, an access control) it has no right to get past;
3. ask for no work on code, data or works the project has no right to use, change or publish;
4. collect no personal data beyond what the protocol records ([PRIVACY.md](../PRIVACY.md)), and ask no volunteer for
   any;
5. ask no volunteer to possess a file or program whose possession is unlawful where they live;
6. tell volunteers the truth: the project's page, README and tasks say what the work is for;
7. keep the hive's own rules: the warning beside the line, the judge that decides, the sandbox without network.

The project's architect answers for the project. The hive answers for its protocol and its list.

## How to report a listed project

Open an issue on `Bee-ruche/hive` titled « Report: owner/name », saying which rule above the project breaks and how to
see it. Do not paste personal data or illegal material in it: describe where it is. If the report itself is sensitive
(someone's personal data, a weakness of the hive), say only that you have a report about that project, and wait to be
given a private way.

## How a project is removed

The founder of the hive, or a person the founder names on this page, reads the report. If the project breaks a rule,
they add it to `hive/delisted.json` with the date and the rule, by a commit of this repository; the home page drops it
at its next build. The project is told, by an issue on its own repository, which rule and why.

A removal ends only the listing: the project's repository, its runs and its members are its own, and the hive touches
none of them. A removed project may ask again, by a pull request that removes its line from `hive/delisted.json` and
says what changed.

The person who decides removals today: the founder.

## The hive's home page

The hive lists the projects that run it on a home page of its own (`tools/hive/home.py`, deployed by
`.github/workflows/home.yml` to this repository's GitHub Pages, which only a maintainer can enable). A project asks to
be listed by a pull request that adds its repository to `hive/projects.json`. **Admission is mechanical: no person
chooses.** At each build, `tools/hive/listing.py` reads public data alone, and the page shows a card for each project
that passes every check: its name, whom it takes as its settings say it, GitHub's description of it (not shown when it holds words of an entry line, as far as a
filter of words can tell), its kind of judge, its entry lines folded under « Take a task » with the
warning before them (the Docker way first), and its tasks open and done, its members and its last acceptance **as its own state says them** (its feed
and its ledger, which its architect writes; the hive does not count them again from anything else). Above the cards, a tally of
those same figures (the projects listed, their tasks done and left to do; never their members, whom two projects may
share). Below the cards, a part for a person who wants to start a project of their own, developer or not: what the hive
does for them, the five steps of [architect.md](architect.md) with their times (the same steps as the architect's
progress page, `hive.py doctor --page`; the home page shows no percentage), what they need, and the line to give their
AI, architect.md's own. The checks:

- its repository is public, not archived, under one of the licenses approved by the OSI that the listing names (MIT,
  Apache-2.0, BSD-2-Clause, BSD-3-Clause, ISC, MPL-2.0, GPL-2.0, GPL-3.0, LGPL-2.1, LGPL-3.0, AGPL-3.0, Unlicense), as
  GitHub recognises it;
- the account or organisation that owns it is 90 days old at least (a speed bump, not a proof of identity), but for the
  hive's own organisation, which owns the hive's repository: its projects are listed whatever its age;
- its settings load with the hive's own loader, and its judge is of a kind the hive holds;
- its feed (`feed.json` on its branch `hive-state`) says a run wrote it less than 24 hours ago, and no line of its
  ledger is dated more than seven hours after it (a run's longest span);
- its workflows call this hive's workflows alone: a project whose workflows call the run, the next run or the signal
  of another hive, a copy of this one ([fork.md](fork.md)), is listed on that hive's own page, not here;
- its README, what no reader is shown (HTML comments and the like) left out, holds its entry line as a whole line
  and the hive's warning beside it ([architect.md](architect.md), "A warning beside the line"); how it
  renders is not checked;
- its public page answers HTTP 200, at `https://<owner>.github.io/<name>/` (its content is not checked);
- its settings' `needs` ask a volunteer to hold no particular file: no need of the kind `file` or `document`;
- it is not named in `hive/delisted.json`.

**The order of the cards is a program's too.** The projects of the hive's own organisation come first, under a heading
that says they are ours: they are its examples. What the page says of them (a figure, its day, the work, what the judge
asks) is ours, in `hive/showcase.json`, which speaks of our own projects and of nobody else's: an entry on another's
project is left out. Then come everyone else's, in an order worked out by rule from what each project's own public state
says: first the projects that take any GitHub account aged 90 days, then those with the latest accepted work, then by
name. Nobody is moved up, by a person's choice or for money.

`python3 tools/hive/listing.py check <owner/name>` (or `check --all`) prints the same checks, one line each, with no
account. The workflow gives `home.py` its own reading token for GitHub's API alone (a project's page and branches are
read with none). A project that cannot be checked at a build (GitHub's API, its page or its branches do not
answer, the build's twelve minutes run out) is left out of that build's page, which says so. The page is built once a
day and when a maintainer starts it by hand; the daily build deploys only while the repository's variable
`HOME_PAGES` is `true`. A person (the founder by default) may only remove a listed project afterwards, on a report
that it breaks the published rules
(above), by naming it in `hive/delisted.json` with the date and the rule. Being listed
does not open a project to everyone: its own settings decide which accounts it takes. The page holds nothing of a
project's files but what its state says, its name and GitHub's description, escaped, and loads nothing.
