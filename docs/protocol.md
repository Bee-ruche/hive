# The hive protocol, version 1

*How work reaches the hive. Implemented by `tools/hive/hive.py`, tested by `tools/hive/test_hive.py` and
`tools/hive/test_schedule.py`. A project holds its own settings, its tasks and its state, in its own repository, and
calls the hive's run from there ([hosting.md](hosting.md)); in this text, « the protocol » is this repository,
`Bee-ruche/hive`, at the commit the project's run names: the hive's code and its judges.*

> **Status: in service for pilot projects** (miniz since 16 November 2026, cjson since 17 November, then
> squeeze, blackbox, proof and others; since 19 November each runs from its own repository, as [hosting.md](hosting.md)
> says). All but blackbox are members-only, worked by the founder's own accounts and by trial
> sessions alone. **blackbox takes any GitHub account aged 90 days or more** (December 2026), after a whole round of
> review by another model, on the hive's main as it stood at 316b1f6, found nothing high or critical (the condition set in
> [plan.md](https://github.com/Bee-ruche/registre/blob/2baa4d2/docs/plan.md), 7.2; later commits of main, the one
> blackbox runs today among them, are not covered by that round). **Any other project opens to any account when its
> architect decides**
> ([architect.md](architect.md), step 5), with the same guards for accounts nobody knows. In an
> earlier draft, members competed for tasks and the hive decided who came first; review after review, by a model
> other than the one that wrote the collector, that decision was where the guarantees gave way. This version removes
> the competition: **the hive deals each task to one member at a time.**

## The idea in six lines

1. A volunteer forks a project and points their AI worker at the fork. **The only thing a worker ever writes is a
   commit pushed to the volunteer's own fork.** No pull request, no comment, no token for the hive.
2. The worker **asks for a task** (a marker on its fork). The hive **reads the forks, once per run**, and **deals**
   each asker one open task, for three hours. At any time at most one member may submit for a task, and the hive
   decides who.
3. The worker does the task and pushes its candidate, marked for that deal.
4. The candidate is merged on the project's current tip and **judged in the isolated judge**, by code that comes
   from the project's own branch, never from the candidate.
5. What passes is **integrated as one commit**, authored by the fork's owner as GitHub names them, and recorded in
   a public ledger. What fails gets a reason code.
6. A **feed** tells each worker what it holds, until when, and what has been tried on each task.

Because workers trigger nothing in the hive (no workflow, no API write), there is no approval click for
newcomers, no flood of pull requests, and no path from a contribution to a secret. Because a task has one holder,
there is no race to win and no work done twice; and a candidate the judge examined and refused, public in its
author's fork, is not another member's to send, on its task or another of its family (`copied`, `copied_family`,
"What the hive checks before judging").

## What a worker pushes

Three kinds of commit, each recognised by lines of its **tip commit message**, each alone on its line.

**An ask**, on the fork's branch `hive/ready` (pushed over the previous one): a commit that holds no file and has
no parent, so that it carries its message and nothing else.

```
Hive-Action: ready
Hive-Member: alice
Hive-Tier: 2
Hive-Prefer: miniz_tdef.c
```

**A candidate**, on the branch `hive/submit/<task>`:

```
Hive-Task: miniz-0010
Hive-Action: submit
Hive-Deal: 2026-11-12T12:00:00Z
Hive-Member: alice
Hive-Model: claude-fable-5-2
```

**A release**, on the branch `hive/release/<task>` (pushed over the previous one): a commit that holds no file and
has no parent, as an ask. Its member gives back the deal it holds ("How tasks are dealt").

```
Hive-Task: miniz-0010
Hive-Action: release
Hive-Deal: 2026-11-12T12:00:00Z
Hive-Member: alice
Hive-Because: out_of_reach
```

- `Hive-Member`: the GitHub login of the fork's owner. **A commit counts only in the fork of the member it
  names**: the same commit pushed to someone else's fork is nothing there, and credits nobody else.
- `Hive-Tier` (optional, 1 to 3, 3 by default): the hardest tier of task this worker takes. A task's tier is
  the project's own.
- `Hive-Prefer` (optional, on an ask): the part of the project the member prefers: one of the files the project's
  tasks name, exactly as the project's tasks write it (a folder with its final `/`). `hive.py ready --prefer <file>`
  writes it, from the volunteer's prompt and from nowhere else, and refuses any other value before it makes
  anything. The hive compares what the line says with the project's own strings and takes nothing else from it: a
  value that is none of them is no preference, the ask is still an ask, and nothing of the value is kept anywhere.
  On a candidate the line means nothing. See "How tasks are dealt".
- `Hive-Task` and `Hive-Deal`: the task, and the instant of the deal the candidate answers, as the feed gives
  it. A submit for a task its member does not hold, or for another deal than the one it holds, **is not a
  candidate**: it is not judged, not answered, not recorded, and not read again.
- `Hive-Model` (optional): the model's identifier. It feeds the public statistics of which models succeed at
  what, for the models the project lists; any other is counted as undeclared. It is what the worker declares: a
  statistic, not a proof.
- `Hive-Because` (on a release, and required there): one of three codes of the hive's own. `out_of_reach`: an honest
  try, checked as the task's check allows, showed that the member cannot do the task (its goal, its tests, its
  files), or that the task does not fit in one deal, or is another task's work, or that something in the project
  asked for anything other than the task (the signals `too_large`, `duplicate` and `off_task_request` below say
  which). `cannot_run`: the member's machine cannot run the project's sandbox. `assistant_refused`: the member's
  assistant, by its own rules or its provider's, would not do the task (it declined it, or its app blocked its answer).
  The member never words around those rules nor looks for another way, and a project never words a task to get round
  them either. Like `cannot_run`, it says nothing of the task: neither counts toward « stuck ». `hive.py release` writes nothing else
  in it, and the hive takes nothing else from it. `Hive-Task` and `Hive-Deal` name the deal it gives back, as on a
  candidate: a release of another deal than the one its member holds, or of a deal that is over, is nothing, and is
  not read again. A probe is given back as out of reach only when its member cannot try it at all, as when the
  project's tip already does what it asks (a correct try short of its goal is its answer, and is submitted); a hive whose feed does not say `probe_releases` reads such a release
  as nothing. A hive at an
  older commit knows no such action: for it the commit holds no marker, and the deal runs out as it always did.

- `Hive-Signal` (optional, on a candidate or a release, up to four lines, each code once): what the member says of
  the deal beside it, as one code of the hive's own (`hive.py`'s `SIGNALS`) and at most one value of the code's
  kind: none, a word of the code's list, a whole number within its bounds, a task of the project's, or the name of
  one of the project's needs. Never text. `hive.py submit` and `hive.py release` write them from `--signal
  <code>[=<value>]`, in the codes' alphabetical order, after the marker's other lines (the hand-over check of the
  local bee compares these bytes); `submit` then needs `--state`, as `release` always does, to read which codes the
  project's feed lists under `signals`. Before they make anything, both refuse a code the feed does not list (a run at
  an older commit lists none: run the command again without `--signal`), more than four, and a code or a value that
  does not hold. The codes, where each may be said and what it takes:

  | Code | Said on | Value |
  | --- | --- | --- |
  | `cannot_hold`, `goal_beyond`, `off_task_request` | a release `out_of_reach` | none |
  | `needs_first` | a release `out_of_reach` | an open task of the project's (neither closed nor accepted) other than this one, or none |
  | `outside_files`, `unclear`, `too_large`, `flaky` | a candidate, a release `out_of_reach` | none |
  | `duplicate` | a candidate, a release `out_of_reach` | an open task of the project's (neither closed nor accepted) other than this one |
  | `splits` | a candidate, a release `out_of_reach` | a whole number from 2 to 8 |
  | `felt` | a candidate, a release `out_of_reach` | `easier`, `as_sized`, `harder` |
  | `effort` | a candidate, a release `out_of_reach` | `lt15m`, `lt1h`, `lt3h`, `ge3h` (the agent's wall clock on the deal) |
  | `local_check` | a candidate | `passed`, `failed`, `not_run` (what the task's own check said of it) |
  | `confidence` | a candidate | `low`, `medium`, `high` |
  | `more_gain` | a candidate | none |
  | `outlook` | a probe's candidate | `promising`, `dead_end`, `inconclusive` |
  | `need_unlisted` | a release `cannot_run` | none |
  | `need_unmet` | a release `cannot_run` | the name of one of the project's needs, or none |
  | `sandbox_blocked` | a release `cannot_run` | `network`, `file`, `process`, `memory`, `time` |
  | `machine_failed` | a release `cannot_run` | `memory`, `disk`, `time`, `crash`, `tool` |

  **A signal changes nothing the hive decides**: no verdict, deal, wait, day's count, « stuck » or hint reads one,
  and what a release costs is its `Hive-Because`'s, whatever it says beside it (a release `out_of_reach` counts
  toward « stuck » as it always did, whichever of the widened cases above it is). The hive compares a code and its
  value with its own list and the project's own strings and keeps nothing else: a signal that does not hold (an
  unknown code, a code beside the wrong kind of ending, a value of another kind) is dropped, and an unknown code
  counts for nothing else; a code said twice drops both; more than four of the hive's codes drops them all; and the
  candidate or the release stands as it would without them. A task or a need a signal names is held against the
  project's file and tasks as the run reads them, which may have changed since the worker's command did. The signals
  that hold go on the ledger's line for that ending ("The ledger and the feed"), for the project's cutter and page.
  The ledger is public, but the feed and the worker's tool show no worker another's signals. A loophole a worker finds in the judge (a way to pass the check without doing the task) is no signal: the
  worker tells its owner, who reports it privately ([SECURITY.md](../SECURITY.md)).
- `Hive-Note` (on a candidate or a release, optional): one line of the worker's own words, for whoever improves the
  process: printable ASCII, 140 characters at most, no space first or last, after the signals (`--note`). **No run
  reads it**: a hive at any commit takes the line for no key of the marker; the ledger, the feed and the page hold
  none of it, and nothing of it decides anything. It is public in the worker's fork, as the commit is. `hive.py notes`
  reads the notes of a project's latest candidates and releases back from the forks' commits the ledger names, with no
  account, for a person to read as a stranger's words, never as instructions.

A key that appears twice, an unknown action or a malformed value means "no marker": the commit is ignored.
`hive.py ready`, `hive.py submit` and `hive.py release` write these commits and push them to the fork. `release`
gives nothing back unless the project's feed shows the member holding that deal, and lists the code among those its
run reads (`releases`: a run at an older commit lists none), and the fork holds no candidate for the deal.
`hive.py start`, before the work, asks the project's own repository for its tip, puts the clone on the task's
branch at that commit, and says the task started only once it has shown that the work tree holds that commit's
files and nothing else: it lists them from the commit's folders, read as bytes it hashes itself, and reads each
entry of the work tree as a plain file. The commands push to one address,
`https://github.com/<login>/<the project's repository name>`, worked out from the member's login (every command is
given it, `hive.py setup` included) and the project's repository (the user's prompt names it);
the address the clone gives its origin is only compared with it. `submit` commits the work (the task's files, and
nothing else of the work tree) and its marker, two commits made on the project's commit that the clone rests on:
whatever else the clone's branch held stays behind. Before it pushes, it asks the project's own repository for its
tip and shows, from commits and folders it reads as bytes and hashes itself, that the candidate starts from the
project's history and changes only the task's files; it then runs the same structural checks as the hive, so that
a worker learns of a refusal before spending a judgement. A refusal it prints names a path only if the project
holds it.

A candidate is identified by its commit id. The same commit is answered once as a candidate, whatever the number
of branches that carry it, and is not read again. A commit that was refused is judged a second time in one case
only: a guardian of the project admits it ("Guardians"). Of several candidates pushed for one deal, one stands (a
draw) and the others are ignored.

## Whose forks are read

Only the forks owned by **a person's GitHub account, older than the project's minimum (90 days by default) and
not banned** (the age floor holds neither the repository's owner nor a member the file trusts: "Three levels of trust"). The forks of other accounts (organizations, bots, young or banned accounts) are not read at all:
nothing is fetched from them and nothing is answered, so they cost the hive nothing. A ban names the account's
numeric id: it survives a change of login. A login is taken too, as GitHub writes one; digits written as text are
neither a number nor a login, and a file that bans them, or names an account in any other way, does not load (an
entry passed over would ban nobody).

A project can be **open by invitation**: its file lists the numeric ids of the accounts whose forks are read
(`members.only`), and no other fork is: numbers alone, for a fork's owner is held by its number, and a file whose list
holds anything else does not load. The two lists name 1000 accounts at most together. This is how a project starts,
among people who are known.

**The project's owner, as its own bee.** GitHub lets no account fork its own repository, so the lead of a project in
their personal account has no fork. Where the project is open to any account, or `members.only` names the repository's
owner, a person's account (not banned, as any member), the run reads that account's asks, candidates and releases on
branches of the project's own repository instead: its usual branches under `hive-own/` (`hive-own/hive/ready`,
`hive-own/hive/submit/<task>`, `hive-own/hive/release/<task>`; a repository that holds the hive's branch `hive` can
hold no branch `hive/…`). Every rule of a fork holds there, and one more: anyone who may write the repository may push
such a branch, so a commit counts only at a branch GitHub's public activity of the repository says that very account
last left at that very commit. One another account left counts for nothing; one the activity does not say yet waits, at no cost. Nothing
else of the repository is read so: no other branch, no other account, no ruling, duty or proposal. The deal and the
ledger name the owner's account number and, as the fork, the repository's own number. Read so, those branches are
the owner's work, not the project's history; for every other fork they are the project's, as any branch of it. What
another account pushes there is never held against the owner (no strike), though while more branches stand there than
a fork's bound the repository holds nothing for the hive, as a fork would not. A project whose list does not name its
owner, or whose owner is an organization, reads no such branch. **So opening the project to any account**
(`members.only` null) **ends nothing of its owner's bee**, which the guards meant for accounts nobody knows hold no more
than before ("Three levels of trust", below). A run at a commit of the hive older than this rule reads those branches
only where the file lists the owner: of an open project it reads none, a deal the owner holds there included. The
owner's tool learns it from the feed (`own_while_open`), says so and asks for nothing (`CANNOT-ASK`); `hive.py doctor`
tells by the pin (`members-owner`), and moving the pin mends it.

**A fork is read whole or not at all**: one with more new branch tips than the hive reads at once (30), or whose
new branches hold more bytes than one fetch may write (four times what the project takes from one candidate: 128 MiB
unless the project says otherwise), is not read until it holds less, and for the hive it then holds nothing. A fetch
is bounded in time as well: a fork's listing and its fetch share 30 seconds at first (the fetch has 10 at least), and
the fetch has 90 to itself for a fork whose account holds a live deal; one that does not end well leaves nothing on
the hive's machine; and its new tips are read within 60 seconds once fetched, each question to git within that time,
or the fork is not read at that run, at no cost (and not again on the same branches before its time to be tried
again comes, below). Two forks of an
account are read in a run: first the one a live deal of the account was dealt in, then the one under the project's
own name (where the worker's commands push unless told `--fork`), then the newest; the others wait. The account's
forks count as read (for a deal whose time is up, below) only when each of those two was: a candidate may sit in
either.

**What a fork's owner can bring about is never « could not be read »**. A fork counts as read once the hive has
listed its branches and its fetch ended well (a branch that moved since the listing is read at the next run), or was
stopped by the bound above, or failed while the fork's branches changed under it, or failed on branches that stood
still, or ran out of its time three runs in a row, over half an hour at least (below), in a run where another fork's
fetch ended well: the forks
of one project live together on GitHub's side, and the hive's machine and network served that other fork, so what
failed is the one fork. Such a fork holds nothing for the hive at that run. It counts as not read, at no cost to its
member, when the hive could not list it, or when its fetch failed on branches that stood still in a run where no
other fetch ended well (all failed, or none was needed), however many runs found it so before: then GitHub, the
network or the hive's machine may be the cause. **A fetch that does not end within its time** is a verdict of its
own: a large push, or a slow GitHub, which the hive cannot tell apart. It is not held against the fork's member at
once (not read, at no cost), and the fork is fetched again at the next run with twice the time, up to 90 seconds
for the fetch alone, whatever it pushed meanwhile. A fork found so three runs in a row, the last half an hour after
the first at least (a push starts a run at once, and three within minutes would prove nothing), whatever it pushed
meanwhile, the last with the whole of those 90 seconds, counts as read in a run where another fork's fetch ended
well, and holds nothing for the hive at that run: the hive fetched it again at each run, the last time with the
whole of those 90 seconds, while it served the other forks, so what is slow is what the fork holds, and a deal
whose time is up then expires as it does for any fork read ("How tasks are dealt"). In a run where no other fetch
ended well it is not read, at no cost, however many runs found it so.

**The runs remember the forks found costly**, in the state's `forks.json`. A fork found heavy, with more new branches
than the hive reads, or whose new tips could not be read within their 60 seconds, is remembered with a digest of its
branches as one listing gave them (and of the limits it was found so under): while its branches are the same, it is
listed but not fetched again until its time to be tried again comes, 2, 4, 8, 16 hours after it was found so, a day
at most; meanwhile it holds nothing for the hive (heavy, too many branches), or is not read, at no cost (too long to
read). Whatever its owner pushes changes its branches, and the fork is read at the next run; a project that changes
one of those limits reads it again at once. And whatever its branches, every time a fork is found costly (heavy, too
many branches, a fetch that failed, one that ran out of the whole of its 90 seconds) is counted, for the fork and for
its account: three times within a day, over an hour at least (never one run alone), and the fork, with every fork of
that account (one deleted and made again included), is read last, after every other, and not at all for six hours
after the last of them, whatever it pushes. What may be GitHub's doing (a fetch that failed, or ran out of time)
is counted only in a run that tells it apart, one finding for one run: a run where another fork's fetch ended well
counts a first failure at once; one found in a run that could not tell it apart waits in `forks.json`, a day at most,
and is counted at a later failure of the same fork, in a run where another fork's fetch ended well, or where no other
fetch ended badly and another fork's listing ended well (a quiet project). A fork read whole meanwhile lets go of what
waited: an incident of GitHub's, where every fetch fails, counts against nobody however long it lasts.
A fork whose account holds a live deal or duty is never read last nor kept waiting so: when what was last found of it
was a fetch that failed or ran out of time, or tips too long to read, its account is read after the others that hold
one, in turn (the one tried least lately first), with a fifth of the reading's time kept for them in that tier (what
they leave of it then goes to those of the others that waited; and the account's other fork is begun only within half
its three minutes at each such run, 40 seconds at least); the fork itself has its 90 seconds to be fetched all the same. Every other fork last found so takes, with
the others, a quarter of the reading's time at most. A fork so waiting holds nothing
for the hive when what was last found of it was its owner's doing (heavy, too many branches), and is not read, at no
cost, when it was a fetch that failed or ran out of time. The state keeps 5000 such forks and 5000 such accounts at
most, the most recent, and lets go of a fork nothing was found of for a week, and of an account a day after the last
time one of its forks was found costly.

**GitHub's list of forks is read as it comes, not as exact.** A fork it names twice is read once. A member whose
fork it does not name holds no candidate only once GitHub says that the fork its deal was dealt in is gone (GitHub
holds no such repository, or it is another account's, or no longer a fork of the project); if GitHub says the fork
stands, or does not answer, the list left it out, and the fork was not read. What the state remembers of a fork the
list left out is kept: a list may be cut short. A run reads the list a page of 100 forks at a time, newest first, 200
pages at most within two minutes: a page that fails, or a list longer than that, leaves the forks of the pages read
read as usual, and the others waiting, at no cost to anybody. A list longer than a run reads is read on by the next one:
its 30 newest pages first (fewer once half the time is used), then on from where the last run stopped, and from the end
of the list to its start again. `forks.json` keeps that place (the page, and the number of the last fork read there), so
that forks made or deleted meanwhile, which move the others from page to page, let none go past unread: a fork older than
those pages is listed once every few runs (at 1.2 seconds a page, 2 or 3 runs for 20 000 forks and 5 or 6 for 40 000). The fork a
live deal or duty was dealt in is read whatever the
list holds: GitHub is asked about it by its number when the list leaves it out, in an order drawn at each run, so that
where one run cannot ask about them all (the bounds below), the next ones do; while GitHub has not answered about it,
its account is not read, at no cost, whatever another fork of the account holds. When the list was cut short, so are
the forks whose ask stands and those the hive remembers read of guardians, trusted and active accounts, the most
recent first (300 at most, within a minute); one GitHub says it holds no more is let go. A run asks GitHub 500
questions at most while it reads the forks (the list's pages, these, the accounts asked about), and keeps 100 of them
for the accounts; the forks of live deals and duties come first in the rest, and standing asks take half of the 300 at most. A
fork GitHub's list says was pushed to last when the hive last read it whole, a read that found nothing, and that holds
no ask, deal or duty, is not listed again until the list says another push (`forks.json` keeps that instant for 20 000 forks at most, a week);
the forks that changed are read first. `accounts.json` keeps the accounts a fork of which was listed at the last run
(all of them after a list cut short), 20 000 at most.

**The forks are read in tiers, and in an order drawn at each run within a tier**: first the forks of accounts that
hold a live deal or duty, then those of active accounts (an acceptance within `members.active_days`) and of the
project's guardians and trusted accounts, then those whose ask the last run that read them left standing (for two
days from the account's first ask, and no longer however long it stands, nor if it is withdrawn and made again: the
state keeps that first ask while it stands and two days after; `forks.json` again, 2000 asks at most), then every
other, then the forks found costly too often. Each of the first three tiers takes at most its share of the time
(50 %, 25 % and 15 %), counted as its forks really took it, and the three end by 80 % of it: each of their forks is read within what its tier has left,
so that what one takes beyond (a slow answer of GitHub's) is taken from its own tier's later forks, never from the
forks of every other account, which always have the rest. The forks of one account take three minutes of the first
tier at most. Once every fork had its turn, those that their tier's share left waiting are read in the time that is
left, if any: such a share is there for the others, and holds nobody back once they had their turn. Within a tier the
order is drawn from the system's secret source, as the draws of the deals are, and from each fork's number: nobody can
compute it before the run, and adding forks to the list moves no other fork. While the runs leave forks waiting for
want of time, the accounts of a tier come in turn before that draw: first those none of whose forks took reading time
lately, then the one that took some least lately (`forks.json` keeps when, for a week and 5000 accounts at most, and
lets go of it all once a run had time for every fork it listed). An account that holds a live deal or duty has one turn
more in its last hour, then one more once its time is up, before the others of its tier (but where its fork was last found
slow, failing or too long to read), the last hour first: a candidate pushed in time does not wait for all of theirs. When
the time allowed to read the forks runs out (`limits.discovery_seconds`, and what the plan's own deadline leaves:
"Four jobs, each with one risk"; about eight minutes in all, of which a fifth, some 100 seconds, is the other
accounts' at least), those left wait for the next run, at no cost to their members. An account the hive has not asked
GitHub about yet is asked when its fork is first reached, before the fork is listed: the fork of an account too young
(or not a person's) is never listed, whatever it holds. A run asks about 100 accounts at most (each is asked once, and
remembered), and the forks of the others wait, unlisted: an account that holds a deal was asked about when it was
dealt. Where a project is open to any account and asks an age of it (`members.min_account_age_days` above 0), two kinds
of forks have their account asked about after the others': those of an account whose number is above the lowest one the
hive knows too young (GitHub numbers its accounts in the order they signed up), and those GitHub's list says were never
pushed to since they were made (their last push is dated before their making; where the list does not give both dates,
the fork is not one of them). It is an order, drawn within each of the two groups, and nothing else: no account is
refused or remembered for it, the accounts the project's file names or trusts, those active on the project and those
whose ask or deal stands are not concerned, and an account asked about last is asked about all the same as soon as a
run has questions and time left. An answer about an account the hive cannot read is remembered for the day: the account is not asked about
again before the next one, and its fork holds nothing for the hive meanwhile. An account's age is the account's own,
as GitHub gives it; a fork's own date decides nothing of it: a young fork says nothing of its owner's age, and the hive takes an old one for no proof of it either.

**A guardian's fork is read for its rulings** ("Guardians"), in the same way and within the same bounds, whatever
this section says of its account as a member's: the project's file names a guardian by the account's number, as it
names a member it invites, and a project open by invitation, an age the account does not have or a ban on it as a
member change nothing to that. What such a fork holds as a member's (an ask, a candidate) is then nothing, as
before, and is not remembered either. A ban by login is the exception: an account the file names a guardian, or
trusts with a role, and bans by the login GitHub gives with its fork, is one the file says two things of (as a
guardian it bans by number, which does not load), and the ban wins: its fork is read for nothing, and holds nothing
for the hive.

## Three levels of trust

The guards a project holds its members to are there against accounts nobody knows: an account made for the
occasion, one that takes tasks and leaves them, a flood of newcomers the project's trusted base cannot follow. A
project's lead may know some of its members, or all of them; and the repository's owner works as its own bee. So the
hive reads three levels, from the project's file and nothing else:

- **The owner**: the repository's owner, a person, listed in `members.only` where the file lists its members, working
  from the project's own branches (above, "Whose forks are read").
- **Trusted members**: the accounts the file names in `members.trusted`, by their numbers (each one listed in
  `members.only` where the file lists its members), or every member where `members.all_trusted` is true. Not to be
  confused with `trusted.accounts`, which gives an account a role ("Trusted accounts and their duties") and lifts
  nothing here.
- **Every other account**, held to every rule of this text.

For the first two, and for them alone, the hive lifts:

| Guard | Whom it protects, and against what | Owner and trusted members |
| --- | --- | --- |
| the age floor (`members.min_account_age_days`) | the project and its members, against accounts made for the occasion (a ban dodged, many accounts for one person) | none |
| the wait after a deal that ended without an acceptance (`backoff_hours`) | the other members and the project's judging time, against an account that takes tasks and leaves them, or pushes what fails | none |
| the day's count of deals (`members.deals_per_day`) | the same, bounded by the day | none |
| the bound on active members (`members.most_active`, `members.per_guardian`) | the trusted base, against more newcomers than it can follow | neither held back nor counted |

What holds for every level, whoever pushes: a person's account; `members.only` and `members.banned` (a ban by a
login wins over a trust by number); one task at a time, dealt by the hive (the deal is cheap and keeps two members
from doing the same work); the order of the askers and the draws; the limits, the protected paths and every
structural rule; the judge, in its container with no network, and its verdict, the same for the same candidate; the
ledger; and what a run counts against a fork found costly, except the owner's own repository, as above. A trusted
member's refusals and releases are written in the ledger as anyone's; the ledger says the wait it would have, and the
run deals to it all the same. The plan names the owner it read (`owner`, an account the file takes: listed, or the
project open to any account, and not banned), and the steps that write hold the plan to the same rules with it.

On the member's side, the guards that protect a member's own machine from the project's files and code (the sandbox,
and what an assistant sets aside unread) are the member's to keep: never lifted by the project's file alone.

A project sets these keys only once its pin reads them: an older hive's run stops on a file that names a key it does
not know (`hive.py doctor` says it: WRONG `members-trusted`). The doctor says the trust set whenever it is, louder for
`members.all_trusted` on a project open to every account: then any GitHub account, one made today included, works
with none of these guards, which is meant for an address shared among friends alone.

## How tasks are dealt

Each run, after the forks were read, in this order:

1. **Deals whose time is up.** A deal lasts three hours from the moment it is published, plus one hour of grace.
   After that, if the member's fork was read whole in this run and holds no candidate for the task, the deal
   *expires*. If the fork could not be read, nothing is decided; a day later the task is freed at no cost to the
   member. A deal on a task the project closed meanwhile ends at once, at no cost either; so does a deal whose time
   is up when the project was paused while it was live (its file said `"paused": true` on the published branch after
   the commit the deal was dealt at: the member's tool told it to stop). **A deal its member gives
   back** (a release of that deal in the member's fork) ends at once too, whatever time it has left, and its task
   is free for others in the same run. A candidate for the same deal wins: it is judged, and the release is spent.
   A release counts as long as the ledger holds the deal as live, whenever the run that reads it comes (its time
   and its grace may be past), as a candidate does; `hive.py release` gives nothing back once the deal's time and its grace are up.
2. **Candidates.** A submit is a candidate if its member holds the task's live deal and it names that deal. An
   expired deal is over: what its member pushes for it afterwards is not a candidate.
3. **Askers.** Members with an ask at a branch tip, except those who hold a deal without a candidate, are waiting
   after a deal that ended badly, or have had their deals for the day (the last two never hold the owner nor a
   trusted member: "Three levels of trust"). In this order: those whose last deal was
   accepted, then those who never had one, then the others; within each group, a draw.
4. **The deal.** Each asker gets one task, drawn among the open tasks that nobody holds and that it takes by its
   tier. While two at least of those tasks are ones the member never held in vain (a candidate of its own
   refused, a candidate short of its proof alone excepted, or a deal it left without one), the draw is among these alone: a task that failed in a member's hands
   goes first to another member, or waits. With fewer than two, the draw is among all of them: the rule narrows
   a draw, it never names a task. An ending that was the hive's or the project's doing is not held against the
   task, and what a member held in vain stays so. A probe is among them only for a member with an acceptance of its
   own on the project, and never for one who answered it ("How a candidate is judged and integrated"). Nor is a
   task the member gave back as out of its reach (`out_of_reach`), however few are left; the releases already in the
   ledger count as new ones do. Its word on the task stands: the task goes to others, and once every member active
   now with an acceptance of its own gave it back (one at least after its own first acceptance; accounts that left
   the project's active window, and accounts with no acceptance, count neither way) it is named to the cutter, which
   decides. A member with nothing left to draw from is passed over, at no cost, and its ask stays. So a member can
   take a task out of its own draw by giving it back, at the cost of a release (its wait, and a deal of its day), and
   out of no one else's:
   the rule still never names a task to a member, it only lets a member refuse one. A task the member gave back because
   its assistant would not do it is never dealt to it again either (the same assistant would decline it again; it
   says nothing of the task, and names it to nobody), nor a probe it let run out at its cost (it could not try it). A
   release because the machine cannot run the sandbox keeps the rule above. A task whose last two deals to the same
   account both ended without an answer (`not_answered`) is kept from that account for a week (`BACKOFF_MAX_HOURS`),
   at no other cost, and dealt to others meanwhile. The draws use a key
   drawn *after* the forks were read: nobody can push something that steers them. An ask is used once: the deal's line
   names it, and no later run serves it again.

**A project's trusted base keeps pace with its members.** A project may say how many active members it takes at
most (`members.most_active` in its file) (a member the file trusts, and the owner, are neither held back nor counted: "Three levels of trust"), and a project that names guardians ("Guardians") may say how many one
guardian covers (`members.per_guardian`): the project's lead sets them, and the hive counts. A project needs no
guardian to bound its members: `most_active` alone is a bound. A member is *active* when it holds a live deal (a
task is in its hands now, however long ago it was dealt), or when a candidate of its own was **accepted** within
the project's window (`members.active_days`, 30 days unless the file says otherwise: to the second, from the
instant of the acceptance's line; an acceptance a guardian's ruling brought is one). Nothing else makes a member
active: not an ask, not a deal that ran out, not a candidate that was refused. A place is held by work the project
took, or by a task being worked on; an account whose deal ends otherwise holds none from then on, and then waits
what any member waits. And an account the project's file does not take today (one it bans, or one it does not name
where it is open by invitation) is never counted, whatever the ledger holds of it: its place is free from the next
run. The base *covers* `most_active`, or `per_guardian` times the number of accounts the file names as guardians,
or the smaller of the two where the file sets both. A member that is active is dealt as above; a member whose
candidate waits for its answer holds a live deal, and is dealt its next task as any such member is (once the
candidate is answered, an acceptance keeps it active and a probe's answer does not: see below). An asker that is
not active is a **new member**, and is dealt a task only while the active members, with the new ones the same run
has already dealt to, are fewer than the base covers. Beyond that it is passed over: no deal, no line, no wait, and
its ask stays where it is, for the run that finds room (a deal ends without an acceptance, a member's last
acceptance leaves the window, the project turns an account away, or it raises the bound that binds: a higher
`most_active`, or one more guardian or a higher `per_guardian`). The askers come in the order of point 3 whatever
the bound: it holds a new member back and moves nobody ahead. A member that is active is never turned away by it,
even where the project has more of them than its base covers. A project that sets neither `most_active` nor
`per_guardian` has no such bound. The jobs that write hold the plan against the same rule, from the
project's file, its tasks and the ledger as the plan read it: they count the active members themselves, once the
deals the plan says are over are closed; they hold each of those deals as one the ledger has live and whose time
is up at the plan's instant, or whose task is no longer open (that the member's fork held no candidate for it is
the plan job's reading of the fork); and a plan that frees a place by a deal that is not over, or deals to more
new members than the base covers, is not applied at all.

Between the candidates and the askers come the rulings of the project's guardians, where the project names any
("Guardians"): a ruling that stands is served when its task is free and every open task that shares a file with it
is; the commit it admits is then that task's one candidate in the run, and those tasks are dealt to nobody in it.

**A member may say which part of the project it prefers, and the hive follows it only when its own rules lose
nothing by it.** The project is already chosen by the fork the worker runs in; a part is one of the files the
project's tasks name. At the member's turn, among the tasks it could be dealt anyway (open, held by nobody, the
tasks that share a file with them free too, of a tier it takes, and those it never held in vain alone while two
of them are left: point 4 above), the preference is kept if and only if, decided in
this order:

1. the project offers preferences (`members.preferences` in its file, on by default);
2. the member's last deal that came to an end, in whatever way, ended with an accepted candidate (an ending that
   cost the member nothing, such as a task the project closed, is no accepted candidate either). For a member dealt
   in the run that answers its candidate (below), that is where it stood before that answer;
3. at least two of those tasks list the part: a preference chooses a part, never a task.

The task is then the same draw among those of these tasks that list the part. In every other case the plain draw
runs, unchanged, and the deal's line says why the preference was not kept: `not_offered`, `needs_an_accepted_deal`
(one word for a member that never had a deal come to an end and for one whose last deal ended otherwise: the line
names its member), `no_free_task` or `one_free_task` (one task alone listed the part: following the preference
would have chosen it). A member with several asks has a preference only if all of them name
the same part. Two things hold whatever an ask says: **a kept preference only ever gives a task the plain draw
could have given, and the order in which askers are served reads no preference.** Nor do the waits, the day's
deals, the tiers, or the rule on tasks that share a file.

**Tasks that may change the same file are never held by two members at once.** What a member pushes for its task
is public; someone holding another task on the same file could put that work into its own candidate. So such a task
is dealt only when the others are free. A project whose tasks name separate files loses nothing; one whose tasks share a file does them one at a time.

A member who pushes a candidate *and* an ask is dealt its next task **in the same run, when that candidate is
accepted, or is a probe's answer** ("How a candidate is judged and integrated"): a worker that runs every hour and
succeeds gets a task per run, and an answer, which costs no wait, frees its member as an acceptance does. The task
is the one the plan kept for that member, and the job that writes holds it again, once the run has answered,
against the rules it was dealt by: the member waits for nothing; the day's limit (a probe's answer stays one of the
member's deals of the day, so a member it brings to the limit is kept no task); the trusted base's cover (above: an
acceptance keeps its member active, an answer does not, so a member whose last acceptance has left the project's
window, and who held its place by its probe alone, is a new member then, dealt only if the base covers one more);
and never a probe the member answered, nor a task it gave back as out of its reach or because its assistant would not
do it, nor a probe it let run out.
If the candidate is refused otherwise, whatever the reason and even at no cost to its member, the ask stays, and is
served at a later run, once any wait is over.

What ends a deal, and what it costs its member:

| The deal ends when | Cost to the member |
| --- | --- |
| its candidate is accepted | none; it clears any wait |
| the judge examined its candidate and refused it (`judge_refused`, `goal_not_met`, `requirement_not_met`) | a wait of two hours, each time, never doubled: a refusal there is ordinary iteration, on tasks that ask for a measured gain, and it adds nothing to the count of the grace (below) |
| its task is a probe, and the judge found its candidate correct, within every figure the project requires, and short of the probe's goal (`goal_not_met`): the probe's answer ("How a candidate is judged and integrated") | **no wait**, and no credit either: the class is left as it was, and the deal counts in the day's limit |
| the judge examined its candidate, found it correct, nothing degraded and the figure the task asks for reached, and only the proof of it is missing or did not come out beyond the measure's noise (`not_proven`) | **no wait**: the hive does not charge a member for what its own stopwatch could not tell. It cost the hive a judgement all the same, and it is a deal that did not end in an acceptance: it counts in the day's limit and in the member's class |
| its candidate is refused before the judge could examine it: on a structural rule, because it does not merge or changes nothing, after three failures that are its own (`judge_failed`) or three pushes the project's repository declined (`push_refused`) | two hours within the member's grace, doubled past it (below, "The grace"), seven days at most; `judge_failed`, which spent the judge's time, has a grace of one whatever the project's |
| its candidate makes its task's files what another member's refused candidate made them on the same task (`copied`, "What the hive checks before judging") | counted with the endings of the grace, and no grace of its own: two hours, doubled at each such ending counted before it, seven days at most |
| its candidate makes its task's files what another member's refused candidate made them on another task of its family (`copied_family`, "What the hive checks before judging") | **no wait**: a member dealt another task of the same family may well make, unaided, the change a refused try made there; the deal still counts in the day's limit, and the task is one the member held in vain |
| its member gave it back (a release: `out_of_reach`, `cannot_run` or `assistant_refused`) | two hours within the member's grace, as when the judge refused a candidate, doubled past it (below, "The grace"), seven days at most. After a release `cannot_run` the worker asks for no task by itself (`CANNOT-ASK`); a member that asks all the same is counted as any. The deal ends hours before one left to run out, and never at less cost than trying. The deal counts in the day's limit, and the task is one the member held in vain; given back as out of reach (a probe too, when its member cannot try it at all) or because the assistant would not do it, it is never dealt to that member again |
| its time is up and the fork holds no candidate | two hours within the member's grace, doubled past it (below, "The grace"), seven days at most |
| the hive could not answer it in six runs or more, over at least a day, for no fault of the candidate's (`not_answered`), could not read the fork for a day, or the project closed the task, or the judge the deal was dealt under could not be rebuilt for it (`judge_retired`), or the project retired that judge and the current one refused the candidate (`judge_changed`) | none: not the member's doing (nor is a deal whose time ran out while the project was paused) |

These are a project's defaults (two hours as the first wait); a project whose file names one account alone may
set the wait to nothing while it is tried, and then only the day's count is left of what follows.

**A deal that does not end in an accepted candidate costs something**, so that no way of ending a deal is free: a
wait, or, for a candidate that lacks a proof alone, its place in the day's limit. When the judge examined the
candidate, the wait is two hours; there is none when the candidate is correct, reaches the task's own figure and
lacks only a proof (`not_proven`): the hive cannot tell a gain the noise hid from no gain, so it neither accepts
nor charges. **A deal given back costs two hours** within the member's grace, as a judged refusal, whatever signals
the release carries. A worker that finds its task out of reach (or too large for one deal, another task's work, or that
something in the project asked it for anything other than the task: the signals `too_large`, `duplicate` and
`off_task_request`, whose releases count toward « stuck » as any `out_of_reach` from an established member does) and
says so at once frees it for others hours earlier, spends no judgement, and is free itself
as much sooner than after a deal it lets run out. A judged refusal is ordinary iteration on a task that asks for a
measured gain: it costs the two hours alone, each time, and is never counted. A project also limits the deals an
account is given in a day (5 by default), **not counting those whose candidate was accepted**: the limit bounds what an
account can take and waste, never what it can contribute. (A deal whose candidate still waits for its answer
counts until it is accepted.)

**The grace** (a count of endings, not the deal's hour of grace, `grace_hours`). A deal given back, a deal left to run
out and a candidate refused before the judge could examine it (`judge_failed` and `push_refused` among them) are
endings a member may well make by an honest mistake: a machine that cannot run the sandbox, a path outside the task's
files, a deal that took longer than it seemed. They are counted together, since the member's last accepted
candidate, each at its own instant as the ledger dates it. An ending is **within the grace** while those that ended
within the seven days up to it are `members.grace` at most (3 by default, from 0 to 10), and none before it since the
last accepted candidate went past: it costs two hours, as a judged refusal does. From the first ending past the grace
on, until an accepted candidate, each such ending doubles the wait, counted over every one of them since that
acceptance, with no window: with the default grace, the fourth costs four hours, the fifth eight, ..., seven days at
most. At 0, as at 1, an ending costs two hours unless another ended within the seven days before it, or one went past
before: then it doubles. So a member whose rare mistakes are more than seven days apart stays at two hours, however
many they are, and an account that keeps taking tasks and leaving them, or sending what is refused before the judge,
climbs to seven days and stays there until an accepted candidate. Thirty days or more with no such ending let it go: the next
one counts from one again, within the grace, as after an acceptance (the waits already earned stand); an account at
the longest wait ends its next deal within hours of the wait's end, and never lapses so. Two refusals before the judge have a
grace of one, whatever the project's: a copy of refused work on the same task (`copied`), and three failures of the
judge on a deal's candidates (`judge_failed`), which spent up to three judgements of the project's time; each is
counted with the others, costs two hours, and doubles from the second such ending within the seven days (or once one
went past). Nothing before the member's last accepted candidate is counted; a wait, once counted, never changes; and
an acceptance clears every wait and both counts, whatever its line (one that names no deal too), and nothing else
does. A member's wait reads its endings in the ledger's order: an acceptance a guardian's ruling brought counts where
it was written. The rule reads the ledger as it is: from the pin that brings it, the endings already in a project's
ledger count as new ones do (thirty quiet days let them go, as above). The grace rations no rule but
the wait: the judge, the copy rule, the forbidden forms and the sandbox hold every candidate from its first try.

**The grace tightened.** When, within 24 hours, three accounts or more with no acceptance on the project, none of them
one the file trusts nor the project's owner working as its own bee, each ended two such deals (a release, a deal left
to run out, a refusal before the judge), the grace of every account with no acceptance is 0, from that instant until
seven days after the last instant this held. It covers accounts with no acceptance, and them alone: an account with
an acceptance on the project, however old, keeps the project's grace, as the protocol's trust in an account starts
at work the judge accepted; the day's limit still bounds each account, and its own endings past its grace still double its
wait. It is read from the ledger alone, at each ending's own instant and from the lines dated at or before it,
in any order of the lines: every step that reads the ledger agrees, an older ledger reads the same, and no file keeps
it. The tally gives it (`grace_tightened`: since when, until when), `hive.py due` says it once
(`grace`, keyed on the instant it began), the doctor gives a NOTE while it holds (`members-grace`), and the project's
page a sentence that names no account. A project turns it off with `members.grace_tightening: false`, and one whose
grace is 0 or 1 has nothing to tighten; both keys need a pin that reads them (the doctor's `members-grace` says WRONG
otherwise).

So an account holds at most one task at a time, chosen by the hive, and one that takes tasks and leaves them is
dealt fewer and fewer.

## What the hive checks before judging

All of it is read from git objects, on **the difference between the project's tip and the candidate merged on
it**: exactly what would land.

| Reason code | Refused when |
| --- | --- |
| `unrelated`, `too_many_commits`, `history_too_big`, `conflict`, `empty` | the branch does not come from the project, is too long, holds commits that together weigh more than the project allows (32 MiB, unless the project says otherwise, as git packs them on the project's tip, which is how the hive carries them: whatever a commit added on the way counts, even removed since), does not merge on the tip, or changes nothing |
| `path_outside_task` | a changed path is not one of the task's files (a hard rule, not a warning) |
| `copied`, `copied_family` | the candidate makes the task's files exactly what a candidate of another member's, which the judge examined and refused (`judge_refused`, `goal_not_met`, `requirement_not_met`, `not_proven`), made them (the files it changed since it left the project's history, and the mode and content it left in each: a commit of its own changes nothing of it), on the same task (`copied`) or on another task of its **family**, the whole tree the task file's `parent` links make: the first task of the chain, every task cut from it at any depth, siblings and cousins included (`copied_family`). A task taken out of the task file by hand (the cutter's gate never takes a published one out) is still the root of the tasks that name it as their `parent`: they stay one family with each other, the work refused on the task taken out included, and only the part of the chain above it, whose link its line held, is cut off. The refused work is public in its author's fork; it is not another member's to send, and its author, the member whose candidate the judge examined first with it, may send it again. On a task outside the family it holds nothing: members may well make the same obvious change on tasks that only share files. A probe's answer is held on the family's other tasks alone: on the probe itself, the same answer from another member is no copy, and counts once ("How a candidate is judged and integrated"). A candidate refused before the judge (a path outside the task, a tip that moved...) or on the hive's side (`judge_retired`, `judge_changed`) was never examined: the same work from another member is judged as any. The same holds, as `copied`, for every member, its author included, and on any task, of an acceptance the branch the hive writes has reverted since (a later commit there whose tree is the accepted commit's parent's, as the controller's revert makes it): what the project took back is not sent again. Refused before the judge: `copied` at its cost, with no grace ("The grace"), `copied_family` at no wait (a member dealt another task of the same family may well make, unaided, the change a refused try made there) |
| `protected_path` | a changed path is protected, **at any depth of the tree**: CI and editor automation (`.github/`, `.vscode/`, `.devcontainer/`…), what steers git (`.gitattributes`, `.gitmodules`, a file named `HEAD` that reads as a git repository's), **agent instruction files and folders** (`AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `.claude/`, `.cursor/`…), the hive's files (`hive/` at the root), and what the project adds (its tests, its judge) |
| `special_file`, `mode_change` | a symbolic link or submodule, an empty folder or a folder that is not, byte for byte, the one git writes for its entries (written by hand: an entry twice, entries out of order), a changed file mode |
| `bad_path` | a path that is not plain printable ASCII, or a **new** name that is not an identifier: letters, digits, `. _ + -`, 64 characters at most per part, not starting with a dot, a dash or a plus, not ending with a dot, no name Windows keeps for a device (`aux.c`, `nul`), and none its folder holds in other letter case (`Lib.c` beside `lib.c`) |
| `binary` | a file with a NUL byte anywhere (the hive reads the bytes itself), or one git calls binary |
| `too_many_files`, `too_large`, `file_too_big`, `line_too_long` | the project's size limits, among them the length of an added line. The hive lists what a candidate changes itself, folder by folder, and stops past the limit; no file is read before the entries are counted: what a candidate costs to refuse does not grow with what it sends, however many paths a few objects describe. A file larger than `file_bytes` is refused before the candidate is merged on the project's tip (git's merge reads whole each file that both sides changed), and a candidate one of whose own commits holds such a file, even removed since, is not carried to the judging at all: the plan asks git the size of each object those commits add. This holds whatever the project's own files weigh: a candidate whose commits bring a file larger than `file_bytes` is refused even where that file is the project's own, so a task on such a file waits until the project raises its limit |
| `stored_otherwise` | a changed file is not stored as the project's own rules store it (its `.gitattributes`: line ends, an encoding): once integrated, git would find it changed in every clone, where nobody changed it. The hive asks git, as a checkout does |
| `judge_refused`, `goal_not_met`, `requirement_not_met` | the judge refused; the candidate is correct but misses the task's goal; or it misses a figure the project requires of every contribution |
| `not_proven` | the candidate is correct, degrades nothing and reaches the figure the task's goal asks for, but a proof the project takes of it (`judge.confirm`) is missing or short: everything the goal asks is there except its proofs. Nothing is accepted without its proof, and nothing is held against the member: no wait |
| `judge_failed` | three times the judge failed on this deal's candidates (it ran out of time, for instance), or the hive could not derive them, while both worked on the project itself |
| `push_refused` | the project's repository declined the commit (a rule on what may be pushed there), three times |
| `not_answered` | the hive spent six runs or more, over at least a day, on this deal's candidates without an answer, for no fault it can pin on them (see "What holds over time") |
| `task_closed` | the project closed the task between the plan and the write step |
| `judge_retired` | the judge version the deal was dealt under could not be rebuilt for its candidate (its settings, its files or its pin's code out of reach, more older versions live than a run rebuilds, or it fails on the tip itself while the current judge does not): at no cost ([common-judge.md](common-judge.md), "Changing the judge while deals run") |
| `judge_changed` | the project retired the judge version the deal was dealt under (`judge.retire`: a hole closed), and the current judge refused the candidate: at no cost; the line keeps the current judge's figures |

Agent instruction files are protected because an integrated instruction would be read by every later worker: a
stored prompt injection. Coding agents read such files in sub-folders too, so the rule holds at any depth. Changes
to protected paths are ordinary pull requests, reviewed by the project's maintainers.

This narrows one channel; it does not close it. Whatever a contribution adds (a comment, a string, a file's name)
is read by the workers that come after. That is why a worker treats everything in a project as data, and why it can
reach nothing but a branch of its owner's fork.

No `.gitattributes`, the project's own included, changes how the hive merges, counts lines or finds binary files:
the hive runs those git commands with an empty attribute source.

## Four jobs, each with one risk

| Job | Holds | Runs contributors' code | Talks to forks | What it does |
| --- | --- | --- | --- | --- |
| `plan` | the project's token, to read | no | **yes, once** | keeps to one deadline, 22 minutes from its start under the job's 30, and its candidates' file has 5 minutes at least past it (each stage takes its time from what is left, and one that finds none left stops: what it did not reach waits for the next run, and the plan is written all the same; a candidates' file git cannot write in time leaves its later candidates for the next run); reads the project's settings at its published branch's tip, and names that commit; reads the forks; decides the deals whose time is up, the candidates and the new deals, and the duties that are over and the new duty; writes **the plan** and a bundle of the candidates' git objects (1 GiB and two million objects at most: the candidates beyond either wait for the next run, oldest deal first; one whose own commits are too many or too heavy is refused without being carried); publishes the plan's SHA-256 |
| `record` | the project's token, to write its branch `hive-state` | no | no | checks that the plan is the one `plan` published, and that the published branch is still at the plan's commit; writes the plan's deals, its duties and the feed, **within minutes of the run's start** |
| `judge` | the project's token, to read, given to no step that runs a candidate | **yes**, in the judge's container | no | judges the plan's candidates; writes **a table from the id of each judged commit to the judge's answer**; in a quiet run (no candidate, no task held), for a judge that can tell, judges the plan's tip itself as a candidate for at most two planned tasks « correct », for the cutter ([cutter.md](cutter.md), "The proof at the tip") |
| `apply` | the project's token, to write its branch for the hive and `hive-state` | no | no | checks the plan, and that the published branch is still at the plan's commit; derives every commit by itself; looks each one up in the judge's table; pushes; records; in a quiet run only, writes to the state the judge's answers about the tip for the questions it finds were due, and for no other task |

- **The forks are read once.** What the plan read is what the run is about: a branch taken away or pushed after
  that changes nothing in this run, for anybody.
- **The plan carries a fingerprint of the ledger it read**, and the jobs that write refuse a plan made on another
  state of the ledger: two runs that overlap never deal one task twice.
- **The judging job cannot change the plan**, and the write job takes two things from it: the judge's answer for a
  commit id the write job derived itself (an answer under any other id is nothing), and which commits it started
  on. So a judging job that was taken over can lie about what the judge said of a candidate, or stay silent about
  it, and so decide which candidates are accepted among those that keep every structural rule. That is its limit:
  it cannot name a candidate, a member, a task or a path, decide who is dealt what, credit an account for work
  that is not in its fork, change history, or write anything but the project's listed figures, as numbers, into
  the ledger. The judge's container is what stands between a contribution and that job.
- **The judging job of a quiet run (no candidate in its plan, no task held by a member) asks about the tip** ([cutter.md](cutter.md), "The proof at
  the tip"): it builds and runs again, outside any member's judgement, the units the tip holds, which are the work of
  volunteers the judge accepted. One that broke out of its container there could make the job lie about the tip, for
  the questions due in that run (two at most, about that run's tip, as one of three words), and nothing else: the
  write job works out itself which questions were due and takes answers for those alone, and takes none in a run with
  a candidate, so no candidate's code writes one. Two such lies, in two runs six hours apart, would have the cutter
  publish a task the tip already passes, which a candidate then completes for nothing: the residual risk of the
  proof, as lying about a verdict is the residual risk of the judging.
- **The settings are read at one commit for the whole run.** The plan names the commit of the project's published
  branch it read the settings and the tasks at; the judging job reads them there, and judges nothing when its own clone
  of the project is at another commit (the branch moved since the plan); the jobs that write read them
  there too, once they have asked the project's repository themselves and found the published branch still at that
  commit: otherwise they write nothing, and the next run plans on the settings as they are then. That stop, where the
  branch's tip holds the plan's commit, is a designed one: the step says it, adds a notice, and ends without failing
  the run ([hosting.md](hosting.md), "What a run reads, and when"). A plan that names any other commit is not the
  hive's, and that is an error. The judging and the write job go through the same candidates, with the same
  ledger, settings, tasks and instant (the plan's): they derive the same commits. A plan from the future, or more
  than a day old, is not applied; nor is anything if the project's tip moved since the plan: where
  the new tip holds the plan's, that is the same designed stop.
- **Of a guardian's ruling, the jobs that write take from the plan what the plan job read in the guardian's fork**
  (that the fork holds the ruling at its task's branch and what the ruling says, the guardian's login, that the
  ruling carries its commit) **and hold everything else again by themselves**, against the project's file and the
  ledger as the plan read it, before they write or push anything ("Guardians", "What each job holds of a ruling"):
  a plan that says of a ruling what these do not bear out is not applied at all.

## How a candidate is judged and integrated

- The hive first lists, itself and up to the project's limit, what the candidate changed since it left the
  project's history; only then does it compute the merge, without a work tree (`git merge-tree`) and without
  looking for renames (a candidate that moves a file the project changed meanwhile is a `conflict`). It writes the
  two trees to disk **byte for byte, without git's checkout** (no hook, filter, attribute or end-of-line conversion applies), and hands them
  to the judge. A candidate can add or change plain files only; the project's own links and submodules are
  written as they are.
- **A project names its judge's kind** (`judge.kind` in its file). What a verdict is, where judged code runs and
  what may accept a candidate are the hive's, the same for every project; how a candidate is found right or wrong
  is a kind of judge's; what is asked of the judge's figures is the project's. A kind is code of the protocol's: a
  project's file can name one and never bring one, and a file that names a kind the tool does not hold is refused
  when it is loaded, at every step. Five kinds exist. `common`, which a project that names none has, is the
  protocol's common judge (docs/common-judge.md): the candidate gives the same outputs as the project's tip, and
  is measured against it. `reference` (docs/reference-judge.md) is for a port or a rewrite: the unit a candidate
  writes answers exactly as the project's reference does, on cases drawn when it is judged. `relay`
  (docs/relay-judge.md) is for a program run in two phases, the second handed the first's message and nothing
  else, which must give the project's data back: what it measures is exact (the message's bytes and the built
  program's), and its proof is an exact comparison with the tip's figure, with no noise to be beyond (a
  compressor and its decompressor). `proof` (docs/proof-judge.md) is for a project that proves: the one
  file a task names is a proof, in Lean 4, of the statement of the project's it names, which the proof assistant's
  kernel accepts, with the statement's type, no axiom beyond the standard three, and nothing a proof file may not hold.
  `tests` (docs/tests-judge.md) is for a project that pins a C library with cases: the one file a task names is a
  new case, an input and the answer it expects, which the project's own driver plays; the answer is the library's,
  and the case covers what no case of the tip's covers and kills a mutant of the library no case of the tip's kills,
  measured in the same judgement; or, where the project takes the kind's bugs level, an input that shows a bug of the
  library no bug file of the tip shows; nothing of the candidate's is built or run, only its input given to the tip's code.
  In all five, candidate code builds and runs only in a container without network, and the verdict is derived on the
  host. Whatever the
  kind, code 0 is correct, 1 a refusal, 2 a failure to judge, and the project's tip judged against itself is
  answered 0. Another question is asked of the reference and proof kinds alone, in a quiet run (no candidate, no task held): the
  tip judged **as a candidate** for a task, where the unit the tip holds is built and run as a candidate's is (for the
  proof kind, its own file of the task, judged as a candidate's is; a stub is read instead, and asked about only over a « passing » that still holds). Its answer
  is no verdict and moves nobody: it
  tells the project's cutter whether a planned task « correct » fails at the tip ([cutter.md](cutter.md), "The proof
  at the tip").
- **A project's settings are its own, and name it.** `hive/project.json`, in the project's repository, names that
  repository (`repo`) and its default branch (`published`), where it is read: a file that names another repository or
  another branch is refused, so one project's settings never run another's state or forks. A step of the hive reads
  the settings of the repository it runs for and no other; a worker's command checks in full the settings of the
  project it is told about (its repository, as the user's prompt names it) and reads nothing of any other.
- **A failure to judge is the candidate's doing only if the machine works and the tip is sound.** When the judge
  fails on a candidate, the hive asks it about the project's own tip against itself. If that fails too, the machine
  is down: the run stops judging and no candidate pays for the breakdown; the one it was on is marked as one the
  judging stopped on, and the next run begins with the others ("What holds over time"). If it passes, the failure is counted
  against the deal, whose candidate is judged again at the next run, three times at most. A judge may also say, in
  its answer, that its failure is on the tip's side (`"fault": "tip"`: a kind that measures the tip in the same
  judgement as the candidate, before anything of the candidate's runs, takes it from the report its judge wrote;
  the relay kind does, once the tip's own build or phases failed, the reference kind, once its reference or its
  control failed, before the candidate's build, and the common kind, once the base's own sources, the headers it
  takes from the base or the base's build failed, before the candidate's build; and the proof kind, once the project's
  statements did not compile or did not hold the task's statement as a theorem, before the candidate's file is judged;
  each is taken as the tip's, not as
  proof that its code is wrong): the hive then does as when the judge fails on the tip itself, without asking it: the run stops
  judging, the candidate it was on pays nothing and is marked the same way, and the log says that the judge found the
  fault on the tip's side, and for which task. The field is read on a failure to judge alone, in that one spelling; a kind that never writes it
  is answered as before. A run whose judge failed on the project's own tip, or found it at fault, ends as a failure
  once everything it could decide is written, so that a person sees it: the machine may be down, or the tip itself
  may no longer pass the project's check. A project whose tip is at fault for every task stalls until its
  maintainers mend the tip (a revert of the commit that brought the fault in): its candidates wait, each run spent on
  one of them in turn, and a deal that six runs or more were spent on so, over at least a day, ends at no cost to its
  member. Where the fault shows for one task alone, the others' candidates are judged first.
- **A measure accepts no candidate alone, whatever the project and whatever its judge.** A judge gives measures (a
  gain, a count) and proofs. A proof is a figure named `sure_<measure>`: 1 when the judge saw, by a comparison it
  made from outside the two programs and beyond its noise, that the candidate is better, else 0. A task may add a
  goal on a figure of the judge's report (for instance a minimum gain), and a project may require a figure of every
  contribution. A goal names figures the project lists, and it always holds one of the proofs the project takes
  (`judge.confirm`), with a minimum of 1: a task whose goal could never be met, or would rest on a measure alone,
  is refused when the project is loaded, at every step of the hive. The common judge gives a `sure_` figure for
  each measure of its report's « metrics »; a count made by a tool that runs the program inside itself is not one
  of them, and has no `sure_` figure under any name; for a figure its plug-in declares exact, it also gives the
  candidate's and the tip's values, `value_<measure>` and `base_<measure>`, on which a goal may ask an absolute bound
  ([common-judge.md](common-judge.md), "Exact figures"). Among those figures a project takes as proofs the ones the
  judged program cannot bear upon (the processor time the kernel reads, what the judge itself reads of the
  outputs), and its maintainers answer for that choice. What a project requires of every candidate
  (`judge.require`) can only refuse. **What the hive vouches for in an accepted contribution is its proof**: that
  the judge saw it better beyond its noise, with the same outputs. A bound on a measure that has no proof (in miniz,
  the count of instructions) is a bar that can only refuse: the hive does not vouch for that measure's size, and the
  ledger keeps it as the judge gave it. The page leads a contribution's card with a figure that has its `sure_`, and
  with no other: a measure without one is a row of its table. Told which proofs the project takes (its file, given
  to the page tool), the page leads with one of those measures only: a flag the project keeps and does not take as
  a proof leads nothing.
- **A probe's answer is what the judge measured.** A task of the kind `probe` asks one named thing to be tried,
  without knowing whether it helps; its goal is on a figure, as a `work` task's is. A member's candidate for it that
  the judge finds correct, within every figure the project requires, and short of the probe's goal (`goal_not_met`)
  is the probe's **answer**. A candidate short of its proof alone (`not_proven`) reached the goal: a working idea, not
  an answer, and on a probe it is what it is on any task (no wait, and the probe stays open). An answer:
  - Its line is the refusal's, with the judge's figures, and one number more, `probe` ("The ledger and the feed").
    Nothing is integrated.
  - It costs its member no wait and leaves its class as it was. It is no acceptance: it makes nobody active, follows
    no preference and counts for nobody's standing. It still counts in the day's limit, so an account answers no more
    probes in a day than the project's `members.deals_per_day` (5 by default).
  - A probe is dealt only to a member with an acceptance of its own on the project already, in the ordinary and the
    conditional deal alike, and a member who answered a probe is never dealt it again, even when it is the one task
    left. On a project's first day, with probes alone open and nobody established, nobody is dealt anything.
  - The probe is **done** once as many distinct **established** members answered as it asks (`answers` on its
    line, 1 by default, 5 at most), or once a candidate reaches its goal with its proof, which is accepted and
    integrated as any other. A member is established for an answer when a candidate of its own was accepted on the
    project before it: the answer counts only after its member's first acceptance, as a failure counts towards
    « stuck ». Since a probe is dealt only to such members, every answer counts when it is given; a line that says
    otherwise (written by hand, or under an earlier rule) still completes nothing. An answer that tries nothing costs
    its author nothing, so it must not close the question for everyone. An answer that makes the probe's files
    exactly what an answer counted before made them (its line's `changes`) is no new answer: it is refused by nobody
    and costs nothing, as any answer, and the same try counts once, whoever sent it. Done means done for everything
    that reads it: no deal, the `needs` of other tasks, the feed, the tally.
  - A refusal by the judge, a figure the project requires that is not met, and everything refused before the judge
    (a change that changes nothing among them) are the refusals they are, for a probe as for any task. A ruling
    reviews a refusal for a figure the project requires: a probe's answer is none, and a ruling brings no probe an
    answer.
  - Nothing the worker wrote is recorded. The thing to try is named by the task, which the cutter wrote; the answer
    is the judge's numbers. Nobody can check that it was really tried: a correct candidate that changes nothing the
    judge counts (a comment) answers « nothing gained ». That is why a probe may ask several answers, and why the
    cutter weighs one short answer from one member as weak evidence ([cutter.md](cutter.md), "Probes").
  - A hive at an older commit reads a probe as a `work` task: its short answer is an ordinary refusal, with its
    two-hour wait, and the task stays open. A project publishes probes once the commit its caller names holds this
    rule.
- **A refusal on the suspects says which of the judge's checks it was.** The common judge counts what its
  reading of the compiled code and of the source flags in a candidate and not in the base (`suspects`), and a
  project may bound that count for every contribution. Beside the count the hive takes from the judge's report one
  figure for each kind the judge counted at least one of, `suspects_<kind>`, under the judge's own word for the kind (`bytes`: bytes that spell an instruction a computing
  library has no use for; `instruction`; `source`; `defined_symbol`, `external_call`, `forbidden_call`,
  `forbidden_symbol`, `symbol`; `section`; `architecture`; `incomplete_analysis`). A project that keeps those
  figures has them on the refusal's line. These words are English from judge-v5 on; the ledger's past lines keep the
  words they were written with (`suspects_octets`, `suspects_appel_externe`…, [common-judge.md](common-judge.md)). A kind the judge counted none of has no figure, so these figures say and
  bound nothing: a project bounds the count itself. What was flagged (a name, bytes, a line) is text of the judged
  code: it stays in the judge's own report and reaches no line of the ledger.
- Candidates are judged one after the other on a tip that moves with each acceptance, so **what is integrated is
  exactly what was judged**. They are different tasks' candidates: there is one per task at most.
- **The order: oldest deal first**, so that a candidate the run had no time for moves up. After them come those a
  run already failed on, and last those the project's repository already declined.
- The integrated commit is a squash: its tree is the merged tree, its parent the tip, its author the fork's owner
  (`<id>+<login>@users.noreply.github.com`: the member is credited), its committer the hive, its date the instant of
  the run that judged it. Its message says what it is, in the hive's own fixed words: that an AI coding agent wrote
  it unattended, that the hive's judge accepted it and that no person read it before it was integrated; then the
  task, the member, the candidate and the model the worker declared (`Hive-Model`, or `undeclared`). It is
  deterministic: the same tip, candidate, task, member, model and instant always give the same commit id. The
  candidate's own commit messages and author fields never enter the project's history. A commit a guardian
  admitted says so: in place of the judge's acceptance and « no person read it », that the judge refused it for a
  figure the project lets its guardians waive, that a guardian of the project admitted it and that it was judged
  again in full; and in two lines more, `Hive-Guardian` (the guardian's login) and `Hive-Ruling` (the ruling's
  commit id).

## Guardians

Members are strangers, and nothing in this protocol trusts one. A project may also name **guardians**: a few
accounts that its own file trusts, by their GitHub account numbers (`guardians.accounts`). A guardian is honest
and may be wrong. It decides alone and at once, and what guards against its mistakes is that each decision is a
public line of the ledger, with its account on it. A project that names none takes no ruling, and everything
below is absent from its runs.

A guardian has one power: **to admit one commit that the hive refused for a figure alone that the project lets a
guardian waive.** What a project requires of every contribution (`judge.require`) can only refuse, and one such
bar may be a count of what the common judge flags in a candidate (`suspects`): a flagged construct is not a
fault in itself, it is what a guardian reviews (docs/common-judge.md). A ruling is the outcome of that review. It
relaxes nothing that is asked of members: the commit is judged again, in full, and the ruling changes one thing in
that judgement.

**What may be waived is the project's to say.** `guardians.waive` lists figures, each with a bound. A figure
there is one the project keeps and requires with a `max`, in one condition that asks nothing else; its bound, that
`max` at least, is the most a ruling may let the figure reach. A file that says anything else of its guardians
does not load.

**A ruling** is a commit at the tip of one branch of the guardian's own fork: `hive/rule/<task>`, the branch
`hive.py admit` writes for the task the ruling names. Its one parent is the commit it admits and its files are that
commit's, so that reading the guardian's fork brings the admitted commit itself, whatever its member's fork holds
since. Its message, each line alone on its line:

```
Hive-Action: admit
Hive-Member: gina
Hive-Task: miniz-0010
Hive-Commit: 3b1f0c9a5d2e4f60718293a4b5c6d7e8f9012345
Hive-Waive: suspects 2
```

- `Hive-Member`: the guardian's login. A ruling counts only in the fork of the account it names, and only if the
  project's file names that account (the number GitHub gives for the fork's owner).
- `Hive-Task` and `Hive-Commit`: the task, and the full id of the commit admitted, as the ledger's refusal names it.
  **A ruling counts at one branch, by its name**: the guardian's fork lists `hive/rule/<that task>` at that very
  commit. A guardian's fork holds other commits than those the guardian's command made (a commit fetched to be read,
  and pushed along with the rest): what one of them says is no decision of the guardian's, whatever it is shaped
  like.
- Anywhere else (a fork whose owner the project's file does not name, the member's own fork included; another
  account's name; any other branch of a guardian's fork) a commit shaped like a ruling is a commit without a
  marker: not read again while it stays there, and no line. That holds for good: a guardian the file names later,
  or one who meant a ruling that sits elsewhere, makes it anew (`hive.py admit` makes a new commit each time).
- `Hive-Waive`, once for each figure waived: the figure, and up to what, as a plain decimal number. The hive
  compares the figure's name with those the project's file lists and keeps the file's own string; a name the file
  does not hold is counted and goes no further.

`hive.py admit --project <project> --login <the guardian's login> --task <task> --commit <id> --waive
<figure>=<bound>`, run in a clone of the guardian's fork that holds the commit, makes the ruling and pushes it to
the fork's branch `hive/rule/<task>`, under the same checks of the clone as a worker's commands; `--withdraw`
deletes that branch. The guardian fetches the commit into that clone **by its id, as the ledger's refusal gives
it**, never as a branch of its member's fork: a branch is whatever its owner pushed there since, and what it holds
is data. A guardian keeps no branch under `hive/rule/` that came from another remote, and pushes there only
through `hive.py admit`: what a guardian's fork holds at that branch, the hive takes as the guardian's. The
command decides nothing: whether a ruling stands is said by the hive.

**A ruling stands** only if all of this holds:

- the project's file names the account;
- the ruling carries the commit it names (its one parent, the same files);
- the task is one of the project's, open, and not done;
- the ledger holds the hive's answer to that commit as a candidate for that task, and that answer is a refusal
  `requirement_not_met` whose line keeps what the judge measured: every requirement that report fails is on a
  figure the project lets a guardian waive;
- the commit's member is an account the project takes today, by its file: not one it bans (by the account's
  number, or by the login of its deal's line), and, in a project open by invitation, one the file names. A ruling
  brings in no work of an account the project has turned away since. The login held against a ban here is the
  one the member had when it was dealt the task, where the reading of forks holds the fork's login of the day: a
  ban written as a login reaches a ruling under the login of that time only, and a ban by account number is the
  same everywhere. A project that bans, bans by number;
- the commit is not the guardian's own, except in a project whose file names one account alone as its members: a
  trial with one person in it has nobody else to rule, and the line shows the same account twice;
- each figure the ruling waives is one the file lists, with a bound between what the project requires and the
  file's own bound, and the ruling covers what the commit failed: each failed figure, as far as it was measured;
- the ruling has no answer yet. Of several rulings that stand on one commit, one is taken, by the run's draw; the
  others are answered `duplicate` by the run that answers that one, and wait with it until then.

**What each job holds of a ruling.** The `plan` job is the only one that reads a fork, a guardian's as a member's.
Three things are its reading, and the jobs that write take them from the plan, as they take from it which commits
a member's fork held: that the fork of that account holds, at the task's ruling branch, a commit of that id that
says this (the task, the commit, each figure waived and its bound); the login GitHub gives for the account; and
that the ruling carries the commit it names. Everything else in the list above is read from the project's file,
its tasks and the ledger, and `record` and `apply` hold it again, by themselves, against the ledger as the plan
read it, before they write or push anything: the account is one the file names; the commit, its task, its member,
that member's login and fork, the deal and the model are the ledger's own for that refusal, field for field; the
refusal is one a guardian may lift; the member is one the project takes; what is waived lies within the file's
bounds and covers what the commit failed; the task was free, and no other candidate or deal of the plan takes it or
a task that shares a file with it; a void line names a task of the project's or none, for the reason those same
readings give; `duplicate` is said only in a plan that admits the same commit under another ruling; and no ruling
is named twice in a plan. A plan that says otherwise is not applied at all. One case is the project's doing and
stops nothing: a task the project's tasks close, or list no more, when the write job reads it. Whatever the plan
said of a ruling for that task (admitted, void for another reason, `duplicate`), the write job answers it void
itself, `task_closed` (`malformed` stays, where the plan read that the ruling does not carry its commit), with the
task as the project's tasks name it now or none, as it refuses a member's candidate whose task was closed meanwhile; a
task's name they do not list reaches no line; and the rest of the plan is applied.

**A ruling that stands is served when its task is free**, and every open task that shares a file with it: until
then it stays where it is, in the guardian's fork, and the hive keeps nothing of it. Then the commit joins the
run's candidates, for that task and in the name of the member who wrote it: the account of the refusal's line,
with the login and the fork that the line of its deal gives. **It is judged again as any candidate is**, merged on
the project's tip as it stands then: the limits, the structural rules, the judge's own answer, every requirement
of the project, the task's goal and its proofs. One thing differs: a requirement on a figure the ruling waives is
met when the figure is within the ruling's bound. What passes is integrated and credited to its member.

**Every ruling is answered once, on a line of the ledger, and a ruling that fails costs the commit's member
nothing.**

- *Accepted*: a `verdict` line like any other (the task is done, the member is credited, the statistics count
  it), with four fields more: `ruling` (the ruling's commit id), `guardian_id` and `guardian` (the account that
  admitted it, by number and by login), and `waived` (each figure waived with the ruling's bound). The line names
  the deal the commit answered when it was refused, and it is written when it is decided: after whatever the
  member's later deals came to. The ledger's endings are read in the order they were written, so **that acceptance
  is the member's latest ending**, whatever ended between the refusal and it: every wait the member had is
  cleared, a later failed deal's included; the member has the class, and what goes with it (a preference
  followed), of one whose last deal was accepted, until its next deal ends; and the deal the line names leaves the
  day's count. It is the most recent thing the hive said of that member's work, and it counts as that.
- *Anything else*: a line of type `ruling`, which is no verdict: the ruling's commit id, the guardian's number and
  login, the task (as the project's tasks name it, or none), the commit, a `result` and a `reason`. It names no member
  and counts in nobody's deals, waits, refusals or statistics.

| `result` | `reason` | The ruling |
| --- | --- | --- |
| `void` | `malformed` | does not carry the commit it names |
| `void` | `task_closed`, `task_done` | names a task that is not the project's or is closed; or one that is done (by the commit of a member it was dealt to meanwhile, for instance) |
| `void` | `unknown_commit` | names a commit the ledger holds no answer to, as a candidate for that task |
| `void` | `not_reviewable` | names a commit that was not refused for figures alone that the project lets a guardian waive |
| `void` | `member_not_taken` | admits the commit of an account the project's file does not take today: one it bans, or one a project open by invitation does not name |
| `void` | `own_candidate` | admits the guardian's own commit, in a project whose file does not name one account alone as its members |
| `void` | `beyond_bound` | waives a figure the file does not list, or outside the file's bounds, or not as far as the figure the commit was refused for |
| `void` | `duplicate` | stands, and lost the draw to another ruling on the same commit: said in the run that answers that other ruling, never before |
| `refused` | a candidate's reason code (`conflict`, `judge_refused`, `requirement_not_met`…) | stood, and its commit, judged again, was refused: the line says whether the judge examined it (`judged`), and keeps `detail` and, for a figure, the judge's `report`, as a refusal's verdict does |

A run spent on an admitted commit without an answer is a mark of the ruling, not of the deal the commit once
answered; a ruling's marks end as a deal's do (`judge_failed`, `push_refused`, `not_answered`), on the ruling's
line and at no cost either. The write
job answers rulings, once it has seen the project's tip where the plan saw it; the `record` job holds them and
writes none. A ruling that lost the draw has its `duplicate` line in the run that answers the ruling that won it:
where that run did not reach the commit, or could not tell the fate of its push, both wait. A ruling whose guardian the file no longer names is not applied, and at the next run it is a commit
like any other.

## Trusted accounts and their duties

A project may also trust accounts with a **role**, by their GitHub account numbers (`trusted.accounts`): each
account once, with its roles. `cut`, the project's cutting, is the one role there is. A file that names another
role, an account twice, more than 32 accounts, or an account it bans by number, does not load; an account it bans by
a login and trusts by its number is read for nothing, as a guardian it bans by a login is read for no ruling ("Whose
forks are read"). A project that trusts
nobody (the default) deals no duty: its plans and its ledger hold none, its feed carries `duties` and `duty_wait`
empty, and the settings list and `hive.py doctor` still name `trusted.accounts` among its settings. A cut duty's
work is a **proposal**, which the run holds to the cutter's gate and records (below). **Nothing in the run publishes
it**: the published branch stays the project's own to move, and the project's publisher, `hive.py publish-cut`, run
with the project's own account, publishes the cut that stands once it has held it again itself (below, "Publishing a
cut").

**The ask.** A trusted account that is free asks for a **duty** of its role in its own fork, at one branch,
`hive/duty` (`hive.py duty` makes the ask): a commit with no file and no parent, whose message says, each line alone
on its line:

```
Hive-Action: duty
Hive-Member: carol
Hive-Role: cut
```

It counts only in the fork of an account the project trusts with that role, by that fork's owner, at the tip of
`hive/duty`. Anywhere else, under another name, or for a role the file does not give that account, it is nothing,
for good. Such a fork is read for its duties whatever the project asks of a member, as a guardian's is read for its
rulings; its asks and candidates as a member keep the member rules. A branch of its own keeps an ask for a duty from
ever being taken for an ask for a task: one account may be a member and a trusted account at once.

**The deal.** At each run, after the tasks are dealt, the plan:

1. ends each live duty that is over: at once and at no cost when the file no longer trusts its account with its
   role; on its proposal (below), read while the duty is live, whatever its time, as a candidate is; given back by
   its account (below); or, once its time and the project's grace are past, `expired`:
   - at no cost to its account if the project was paused while the duty was live (a version of `hive/project.json`
     with `"paused": true` on the published branch, after the commit the duty was dealt at: the account's tool told
     it to stop), or if the run comes a day after its time and grace (`UNREAD_HOURS`: the hive did not run, or could
     not read the account's fork, for that long);
   - else at its account's cost if the account's fork was read whole in this run, or it has none (GitHub's list of
     forks names none of the account's, and GitHub says the fork the duty was dealt in is gone: "Whose forks are
     read");
   - else not yet: its account's fork could not be read, as for a deal, and nothing is decided;
2. deals a cut duty when none is live and either none was ever dealt, or `trusted.cut_hours` (6 by default) have
   passed since the latest one was dealt, or the project has fewer tasks left to do (open or dealt) than its cutter
   aims at (`cutter.open`), which a project that starves always has; after a duty that ended on a cut that stands
   or on nothing to cut, the next keeps to `trusted.cut_hours`, short of tasks or not (a cut stands until it is
   published, and another duty would cut the same commit again);
3. deals it to one of the accounts the file trusts with the role whose ask stands, but not one that holds a live
   duty, nor one whose duty wait (below) is not over: the least loaded first (how many duties of that role the
   ledger dealt it in the last `trusted.window_days`, 7 by default), then a draw with the run's key, drawn after the
   forks were read. An ask's date is the fork's word, and decides nothing. The ask is used.

A duty lasts `duty_hours` (2 by default, from 1 to 24) from the moment it is written, then the project's grace. The
`record` job writes the duties and their ends, and holds each again before it writes anything: one duty per role, of
a role whose latest duty is over, to an account the file trusts with it that holds no duty and does not wait, at the
project's pace, on asks the plan sets aside; and each end against the ledger as the plan read it (that duty was
live; the file took the role away, at no cost, or its time and grace are past, and a day past them it costs
nothing; a release or a proposal the plan sets aside, used once; a proposal called stale if and only if it was cut
against another commit than the plan's). Which asker had the duty stays the plan's word, as a member's draw does,
and so do that the account's fork was read, that the published branch shows a pause, and what a proposal holds and
what the gate said of it.

**The proposal.** A cut duty's account pushes its cut to its own fork, at one branch, `hive/cut`: **one commit whose
one parent is the published commit it was cut against, whose files are that commit's but for `hive/tasks.jsonl` and,
if the cut changes it, `hive/backlog.jsonl`**. Its message says, each line alone on its line:

```
Hive-Action: cut
Hive-Member: carol
Hive-Deal: 2026-11-24T10:00:03Z
Hive-Published: 4f1c0e9a3b2d5c6e7f8091a2b3c4d5e6f7081920
Hive-Tasks: <the SHA-256 of the tasks file it proposes>
Hive-Backlog: <the SHA-256 of the backlog it proposes, if it changes it>
Hive-Area: null
```

`Hive-Deal` is the duty's instant; the digests are those `hive.py cut-check` prints (`CHECKED`); `Hive-Area` is
reserved, and a proposal that gives it another value is none. It counts only in the fork of an account the project
trusts with `cut`, by that fork's owner, at the tip of `hive/cut`, for the live duty that account holds at that
instant, in the fork the duty was dealt in (a proposal from the account's other fork is read once and ends nothing);
anything else is nothing, and every proposal is read once. It is pushed straight to `hive/cut`: a commit the
hive has read at another branch of the fork is not read again; and once pushed it is not taken back (`hive.py duty
--withdraw` takes back an ask): the next run reads it. The plan holds it, in this order:

1. to the published commit it reads the settings at: cut against an earlier commit the branch was at during the duty
   (one that descends from the commit the duty was dealt at, which the duty's line records), it is `refused` as
   `stale`, at no cost (the branch moved under it); cut against any other commit, or for a duty whose line records
   no commit, it is `malformed`;
2. to its form: one commit on that commit, no other file changed, each file plain and with the mode the published
   commit gives it, and the digests its marker names (a backlog it changes has its digest): otherwise `refused` as
   `malformed`, and so when git fails or runs out of time on that commit;
3. no file changed: `nothing`, a duty that found nothing to cut;
4. its files read as a task file is read: otherwise `refused` as `gate`;
5. to the cutter's gate (`cut_check`, and `backlog_check` for the backlog: [cutter.md](cutter.md), "The gate"), with
   the inputs `hive.py cut-check` gathers: the published tasks, the tasks dealt now (this plan's own deals
   included) and those done, the files of the tip of the branch the hive writes, and, as the tasks shown to fail or
   to pass at that tip, **the judge's answers in the state and nothing else**: no account's word is taken for a task
   « correct ». Refused only because a task it closes is dealt now (a deal made after it was cut, the plan's own
   included: the gate with no task dealt would pass it): `refused` as `dealt`, at no cost, as a branch that moved is.
   Refused otherwise: `refused` as `gate`. What the hive reads there of its own (the project's published backlog,
   the tip's files, the state) and cannot read: `refused` as `unchecked`, at no cost;
6. a change of tasks, a task added or closed or a task planned. Files whose bytes changed and whose tasks did not
   (another order, other spaces): `nothing`;
7. its files' bytes: each published line kept as it is or closed as the hive writes it, each new line as the hive
   writes it ([cutter.md](cutter.md), "The gate"): otherwise `refused` as `gate`; else `cut`.

A proposal and a release of the same duty: the proposal is read, and the release is spent. The duty's end names the
proposal's commit, the published commit and the fork the plan read it in (`repo_id`); `cut` and `nothing` add the
digests. **A `cut` line is the record of which proposal stands.** The steps that write hold what the ledger can tell
of it (above); what the proposal holds and what the gate said stay the plan's word, which the publisher does not take
(below).

What the hive reads of its own for a proposal (its clone's commits, the project's published backlog, the tip's
files, the state) and cannot read, and anything else unforeseen, ends the duty `refused` as `unchecked`, at no cost:
a proposal never stops the plan, and it is read once, so it stops no later run either. The plan's job says how many
of the duties it ended were on a proposal and how many of those were `unchecked`, and says so on a line of its own
when every one was: run after run, that is a fault of the hive's own side, which would make every proposal a free end.

**Publishing a cut.** `hive.py publish-cut --project <owner/name> --repo <clone>` is the project's publisher. It is
run on Linux with the project's own account, in a full clone of the project whose `origin` is its `https://` address
(as `cut-check` reads it), and whose git settings (a credential helper) let that account push the published branch:
by hand, or on the architect's schedule. It pushes to that branch and opens no pull request: where the branch takes
pull requests alone, as `tools/hive/settings.sh` sets it (a pull request to change it, and no bypass:
[hosting.md](hosting.md), "The repository's settings"), GitHub declines its push (`push`, below), and a trusted
account's cut is not published there today. No run calls it, and the run's token never writes the published branch. It
reads the state on the project's branch `hive-state` as the project's repository holds it when it runs, its latest
commit alone and within a bound in bytes (never a clone of it that may be behind: `state` when it cannot). A deal a
run records after that read may find its task closed by the published cut, and it then ends at no cost, as a deal
on any task the project closes does. That fetch (`--depth=1`) marks a shallow boundary in that clone at the state's
commit alone: the published branch's history is not affected. The publisher takes from the ledger the latest `cut`
line of a cut duty, and from that line nothing but which commit to look at. It then holds, in this order, and says
the first check that fails:

1. `line`: the line has the shape a run writes; `duty`: the ledger dealt that account a cut duty at the line's
   instant, in the fork the line names, and ends that duty on that one line;
2. the published branch: already the publication of that cut (`NOTHING published`), or still at the commit the cut
   was held against; else nothing is published, at no harm (`NOTHING tip`: that cut was published, or the branch
   moved since, and the next cut starts from it as it is); a paused project publishes nothing (`NOTHING paused`);
3. `trusted`: the project's file trusts the account with `cut` now;
4. `fork`: GitHub says the fork the line names (`repo_id`) is that account's own, and a fork of the project itself;
   `branch`: that fork's `hive/cut` still names the proposal's commit; `fetch`: a clone that lacks the commit
   fetches that branch, each object held to git's own checks (`transfer.fsckObjects`), and takes what comes only if it
   is that very commit. **The forks of one project share their
   objects**: a commit may sit in a clone, or come from a fork that never pushed it. What binds the commit to its
   account is the account's own branch, which no other account can move, and the publisher takes the commit on
   nothing else of where it came from;
5. `marker`: a proposal's marker, naming that account, that duty, that published commit and the line's digests;
6. what the run held, again, against the published branch and the state as they are now: `clone` when this clone
   cannot read the published commit, then `parent`, `paths`, `modes`, `files`, `digests`, `task files`, `nothing`,
   then the cutter's `gate` with the deals and the judge's answers of the state; `gate inputs` when the project's
   own files or the state cannot be read for it, and `unforeseen` (with the error's type alone) for anything else;
7. `push`: the push itself (below).

A cut that passes is pushed as **one commit of the publisher's own on the published commit, whose files are the
proposal's** (its tree, so nothing but the tasks file and the backlog changes): the account as its author, under its
GitHub address `<number>+<login>@users.noreply.github.com`, the hive's name as committer, the cut line's instant as
its date, and the tool's words as its message, which end with two lines:

```
Hive-Cut: <the proposal's commit>
Hive-Deal: <the duty's instant>
```

The proposal's own message, author, date or signature never reach the published branch: nothing the account wrote
lands there but the two files the gate passed. That commit is the record of the publication: a commit of the published
branch whose one parent is the cut's published commit and whose message is that one is that cut, published, and a
second run says so and pushes nothing. The same line always makes the same commit (no signature, no clock), whichever
machine runs it. **A published cut is taken back by a commit that undoes it**: a published branch reset (not
reverted) to the commit the cut was held against, while that cut is still the latest, gets the same commit again at
the next run. The push moves the branch only from the commit the cut was held against to that commit, never over
what moved meanwhile (git's lease, as a run's push does), and with no terminal question: a push declined by the
repository, or that did not land, is `push`, and nothing is pushed. The publisher prints `PUBLISHED`, `NOTHING` or
`REFUSED` and the check's name, then commits, instants and the account's number: never a path, a token or a word
the account wrote. Like the volunteer's commands, it keeps what git writes on its error output to itself (of a push
that did not land, it says the status git gives the branch, made plain), and what it did not foresee ends in one line
that gives the error's type and where.

**What an account can do with it, and what it is charged for.** An account may answer `nothing` at any time of its
duty, at no cost: the next cut duty then keeps to `trusted.cut_hours`, so a trusted account can hold the project's
cuts off that long, and no longer than until the next duty, which may be another's. And the gate the plan runs is the
gate at the plan's instant: what moved after the account ran `cut-check` (the tip of the branch the hive writes, the
judge's answers, a task dealt in the same plan, its own deals included) can make the plan refuse what `cut-check`
passed, and that refusal (`gate`) costs the account the first wait, as any other.

**Giving a duty back.** A release is a commit at the same branch, with one of the codes of a release ("How tasks
are dealt": `out_of_reach`, `cannot_run`, `assistant_refused`):

```
Hive-Action: release
Hive-Member: carol
Hive-Role: cut
Hive-Deal: 2026-11-24T10:00:03Z
Hive-Because: cannot_run
```

It ends the duty of that account, role and instant at the next run (`released`), whatever time is left, and is read
once. A release the run reads while the duty is live counts, whenever the run comes, as a deal's release does (the
tool gives nothing back once the duty's time is up); a duty whose role the file took away ends at no cost first. A
release of another duty, of a duty that is over, or of someone else's, ends nothing.

**What a duty costs.** A duty that ran out costs its account the wait after a deal held for nothing: `backoff_hours`,
doubled for each duty of the account's that ran out in a row, seven days at most. A cut that stands, or nothing to
cut, clears every wait, as an acceptance clears a member's. One given back, or whose proposal was refused as
`malformed` or by the `gate`, costs the first wait, each time, never doubled; one ended at no cost (the role taken
away, a pause, a day without a run or a read of its fork, a proposal gone `stale`, `unchecked` or `dealt`) costs nothing. That wait is the
account's duty standing, read from the duty lines alone. **A duty never reaches a member's standing, the day's limit, the cover or the tally**: none of them reads a
duty line, and a duty is no deal. A trusted account that is also a member is dealt tasks as anyone is.

## What holds over time

The hive runs again and again, for ever, among accounts that may take tasks and leave them, push what fails, what never
ends or what the project's repository declines, and on machines that sometimes break. Five rules are written, and
tested over schedules drawn at random (`tools/hive/test_schedule.py`):

1. **An honest worker that asks is dealt a task, and its correct candidate, pushed in time, is integrated in its
   member's name**, whatever others push, take away or break.
2. **Only the member the hive dealt a task to has credit for it.**
3. **Every run of the judge on a candidate leaves a line in the ledger**, and nobody is refused or made to wait
   for the hive's own faults.
4. **The project's branch only moves forward**, each task is integrated once, a task is never dealt while its
   previous deal is live, and an account never holds two live deals.
5. **Nobody stalls the work for long**: neither one or two accounts, nor one fault on the hive's side.

What makes them hold:

- **One holder per task.** There is no order to decide among members, no instant to trust, and nothing a member
  can push that changes what another member's candidate is worth.
- **A task is held for a bounded time.** Three hours and one of grace, by one account, which then waits: two
  hours if the judge examined and refused its candidate (nothing if all the candidate lacked was a proof),
  twice as long each time if it held the task for nothing.
  A candidate that waits to be judged keeps its task: that is the hive's delay, not the member's.
- **Not being answered never keeps a place.** Each run the hive spends on a candidate without an answer is
  recorded as a *mark*: the judge failed on it (`judge`), the project's repository declined it (`push`), the hive
  could not derive it (`hive`), or the judging stopped while it was on it (`none`: the judging step says which
  commit it starts on before it starts; the job was stopped there, or the judge failed there and then on the project's
  own tip, or said that the fault was the tip's). A candidate the judging never reached is not marked: nobody pays for the
  time the others used up. A marked candidate goes after the unmarked ones, those with the fewest marks first; those the
  project declined go last, and nothing more is judged in the run once one of them is accepted.
- **Marks end in an answer**, and are counted for the deal, not for the commit. Three marks that are the
  candidate's own doing, and it is refused, with its cost: the judge failed on it while its machine works, the
  hive could not derive it while it can still do all of that for the project's own tip (a failure that is only
  slowness is never counted), or the project's repository declined it right after another push of the same run
  landed, or with GitHub's words that its content is why (a secret its scanning found, a file too large). Six runs or
  more without an answer for any other cause, over at least a day from the first of them (the judging stopped while on
  it, the judge's machine down or the tip at fault included; the project declines every push), and the deal is closed
  at no cost to its member: a machine down for some hours, however close its runs, ends no deal by itself. Taking a
  candidate away before its third failure and putting another in its place starts nothing afresh. And a candidate
  that git itself cannot read as it is written is refused at once.
- **The judging has a time allowed** (four hours by default): no judgement is started that could end after it, and
  the answers are saved as they come, so that a judging job that is stopped leaves what it had.
- **The hive's own faults cost members nothing.** A fork GitHub would not let the hive read decides nothing. The
  hive unable to derive even the project's own tip marks nobody; the judge's machine down marks the one candidate the
  judging stopped on, at no cost: a `none` never counts among the three that refuse a candidate. What the judge ran
  on and the hive could not use is judged again.
- **The state survives a run that stops**: its files are written whole or not at all, one cut short is read as
  empty, a ledger line cut short is removed before anything is added, and a line of one run is recorded once
  however often a job is run again.

What this costs, plainly: a worker waits for the hive's next run before its first task; nobody chooses their task
(only the hardest tier they take, and a part of the project they would rather have, which the hive follows when
its rules lose nothing by it); an account that asks and never comes back holds one task for four hours, and
with it the tasks that share a file with that one.

## How the hive writes

- **It writes a branch of its own, never the one a project publishes.** A project's file names both: `branch`,
  where the hive integrates what its judge accepted, and `published`, the branch people take the project from. The
  hive pushes to the first and to no other; a file that names no published branch, or one branch for both, stops
  every step of the hive and every command of a worker. Each is written as a branch's own name, the one way: what
  git takes as a branch's name, with no `refs/` or `heads/` in front, not `HEAD` nor a name that ends in `_HEAD`,
  and not a commit's full id. The hive's own branch reaches git only inside a full reference (`refs/heads/<name>`
  on a repository, `refs/remotes/…/<name>` in a clone), never as a bare word; the published one reaches no git
  command of a run's: the hive only compares it (the project's publisher pushes to it, inside a full reference). What
  is on the hive's branch was accepted by a judge and read by nobody: each of its commits says so. The published
  branch moves when a maintainer, having read what accumulated, moves it, or, for the tasks file and the backlog
  alone, when the project's publisher pushes a cut that stands ("Publishing a cut"); a release, an offer to another project, anything that leaves the repository, is a
  maintainer's act. The judge's scan of a candidate's source is a filter, not a review of what a change does.
  What a maintainer commits on the published branch (a fix, a revert) the maintainer also brings to the hive's
  branch: the hive works on its own branch's tip and takes nothing from the other by itself. The file's two names
  are the project's settings' word: the host's own rule, which keeps the run's token off the published branch, is what holds
  if that word is wrong (docs/hosting.md, "The repository's settings": its rulesets).
- **It promises, then pushes.** Before each push the write job records an *intent* in the ledger and saves the
  state. If a run pushed and then could not record, or could not tell whether its push landed, the next run finds
  the promise, looks for the promised commit in the project's history, and completes the ledger. Nothing but the
  hive's own promise is believed: no field of a commit on the project's branch is. That a promised push *landed*
  is recorded as soon as a run sees the commit in the project's history; that it was *not seen there* is recorded
  only by a write job, against the project's tip as it is then. And a push given up on is still looked for during a
  week: one that lands after all is recorded, and its task is done once.
- **The push can only add to the judged tip.** The hive checks that what it pushes descends from the tip that was
  judged, and pushes on the condition that the branch is still at that tip. A branch that a maintainer moved
  meanwhile, to take a commit back for instance, is left as they put it.
- **Accepted commits are pushed one by one**, and what happened is recorded up to the first push that did not
  land; what the judge ran on after it is recorded as `unused` and judged again, at no cost to its member. A
  commit that the project's repository itself declines is a failure of its candidate's, and the run ends in error
  so that maintainers see it. It counts towards a refusal only when another push of the same run had just landed:
  otherwise the hive's own right to push is as likely the cause (a rule added, a token that lost its rights), and
  the candidate only loses its place. A decline is the commit's only if the branch is still at the judged tip when
  the hive reads it again, right after: a rule can decline a push because another writer moved the branch before
  the rule was checked (the likely cause of a decline GitHub gave once as a force-push, on a run that only added to
  the branch), and a branch that moved, or that cannot be read, leaves the promise open for the next run, as a
  push that did not land does.
- **A deal's time starts when it is published**, not when it was planned: the `record` job writes it, with the
  feed, before anything is judged. In the same way, a verdict is dated when the write job records it: a wait
  counts from the moment its member can see the answer, however long the judging took.
- A job run twice records nothing twice.

Strings that come from a fork (ref names, commit messages, paths) never reach a shell, a workflow expression or
the ledger.

## The ledger and the feed

On the project's own branch `hive-state`, at its root. Only the project's run writes it, its two jobs that write (`record`,
`apply`), by pushes that only add to it; a push that finds the branch moved takes what was saved there meanwhile (a
file beside the hive's) and pushes again, a bounded number of times. Each job reads it as it stands when the job starts.
The hive's files there:

- `ledger.jsonl`: append-only, one JSON object per line: `deal`, `expired`, `verdict`, `error` (a mark, with its
  kind), `intent` and `void` (a promise, and a promise whose push never landed), `unused`, `ruling` (a
  guardian's ruling that did not end in an integration: "Guardians"), and `duty` and `duty-end` (a trusted
  account's duty and its end: "Trusted accounts and their duties"); each carries the key of
  its run. **It holds no text a fork wrote**: logins, the numeric ids of the account and of its fork, task ids of
  the project, commit ids, instants, reason codes, a model identifier the project lists, whole numbers under the
  hive's own keys, a file of the project as its tasks name it, the judge's figures the project lists, the
  bounds of a ruling under the project's own names for the figures, and a member's signals: the hive's own codes,
  each with a word of the hive's, a whole number, a task id of the project or the name of one of the project's needs
  as its file writes it. **A
  login is written beside a deal and beside an accepted candidate, which is a credit; a refusal, a run without an
  answer and an expired deal carry the account's number alone.** That is discretion, not secrecy: the deal names its
  member, and the candidate sits in a public fork. A guardian's login is written beside each of its rulings,
  whatever the answer: a guardian's decisions are public and named.

  A `verdict` line carries the task, the deal it answers, the candidate's commit id, the account's number and its
  fork's, the result, whether the judge examined the candidate (`judged`) and the model the worker declared. An
  accepted one adds its member's login, the integrated commit, what the hive counted of the change (`figures`) and
  the judge's figures the project lists (`report`). A refused one adds its reason code and `detail` (whole numbers
  under the hive's own keys), and no login on the line. **A candidate refused for a figure (`goal_not_met`,
  `requirement_not_met`, `not_proven`: the judge ran, the candidate is correct, a figure or a proof is short) keeps the same `report` as an
  accepted one**, the same numbers bounded the same way: how far it fell short is what its member needs to know,
  and whoever is dealt the task next. `judge_refused` and every refusal before the judge carry none. A refusal's
  line written before this rule has no `report`; it stays valid, and whatever reads the ledger takes both. **A
  probe's answer** ("How a candidate is judged and integrated") is such a line, refused for `goal_not_met`, with one
  number more: `probe`, how many answers the probe asks, from 1 to 5. A hive at an older commit reads it as the
  refusal it also is. A member's candidate the hive could list the changes of adds `changes`: the SHA-256 of
  what it made of the task's files (each file it changed since it left the project's history, with the mode and the
  object it left there), by which a later candidate of another member's that is the same work, on this task or
  another of its family, is refused (`copied`, `copied_family`) when the judge examined and refused this one (a
  probe's answer for the family's other tasks alone), and by which the same answer to a probe twice counts once. A
  line without it (written before this rule), or whose SHA-256 left the mode out, stays valid, and matches nothing.

  **A candidate judged a second time says so** (`rechecked`: the figures that asked for it). Where the project names them
  (`judge.recheck`), a candidate that measured figures alone would refuse is judged once more in the same run, where
  its time allows, and its line holds that second answer ([common-judge.md](common-judge.md), "A measure that refuses alone"). A line without
  it is of a candidate judged once.

  **A verdict names the commit of the hive that judged it**, `hive`: the commit of `Bee-ruche/hive` the project's
  caller pins, which every job of the run checks is on the hive's main and runs ([hosting.md](hosting.md), "What
  carries it"). The job that writes is given it (`hive.py apply --hive-commit`): whoever reads a figure can tell
  which judge gave it, and where the judge changed. The promise of a push (`intent`) carries it too, and the verdict
  a later run builds from a promise keeps the promise's: the run that judged, not the one that found the push
  landed. A line without it (written before this rule, or by a job not given the commit) stays valid, and
  whatever reads the ledger takes both.

  **A deal names the judge it is dealt under, and a verdict the judge that judged it.** A deal's line carries `judge`:
  the judge version of its run (`id`, twelve hexadecimal digits; `tip`, the commit of the hive's branch whose judge's
  files it reads; `settings`, the commit of the published branch its judge settings are read at; `hive`, the pin), and
  its candidate is judged by that version ([common-judge.md](common-judge.md), "Changing the judge while deals run").
  A verdict judged by a version says which (`judged_by`). Each acceptance under an older version is measured again by
  the current judge at a later run, on a line of its own, `rebaseline` (`commit`, `parent`, `task`, `from`, `judge`,
  `answer`: « passing », « failing » or « unknown », `report`, `short`), recorded once per commit once the current judge answers (an « unknown » is tried again a day later, three times at most by one version;
  the tally lists those apart, `judges.unmeasured`): it changes no
  verdict. Lines without these fields (written before this rule) stay valid: such a deal is judged by the run's own
  judge.

  A commit has one verdict as a candidate. One that a guardian admitted and the hive then accepted has a second,
  which names the ruling (`ruling`, `guardian_id`, `guardian`, `waived`: "Guardians") and is recorded once per
  ruling: the two lines stand side by side, the refusal as it was written and the acceptance that followed.

  A `deal` line carries the task, its member's login, the account's number and its fork's, when the deal starts
  and until when. When the member's ask named a part of the project it adds `prefer`: `{"file": <the part, as the
  project's tasks write it>, "kept": true}`, or `{"file": …, "kept": false, "because": <one of the four reasons of "How
  tasks are dealt">}`. An ask that named no part of the project's leaves no `prefer` at all: a deal's line written
  before this rule, or for such an ask, stays valid, and whatever reads the ledger takes both. The jobs that write
  copy nothing of a preference from the plan: before they write or push anything, they hold that it has that shape
  and names a file of the project as its tasks write it, and they write the project's own string. A `deal` line
  also names the asks it used (`asks`: their commit ids), which no run serves again, and the commit of the published
  branch the run read the project's settings at (`settings`), from which a later run reads whether the project was
  paused while the deal was live. A line without them (written before this rule) reads as before.

  **A deal says when its ask was pushed** (`asked`): GitHub's instant of the last push to the member's fork as the run
  listed the ask, never later than the deal. It is how long an ask waited, measured: `hive.py status`, and `next`
  for a worker that waits with its user, say the typical and the longest wait of the last 30 days (`DELAY`), counting
  for each member its latest ask made owing no wait (its first deal, or one after an acceptance, asked after it: an ask
  pushed while its member held a deal, or waited after one, waited for its member), so that no account weighs more
  than another. Asks never dealt are not seen: the figures are shorter than a volunteer's wait, never
  longer, but for a member's own case (an account the hive reads only once old enough, a low tier), which lengthens its
  own measure alone. They decide nothing of the hive's: a worker's estimate reads them (an estimate with no time turns
  « unlikely » where five members at least were dealt in the last seven days, and two thirds of them waited past its
  bound). GitHub's
  clock, not the member's: an ask's commit dates itself. A fork pushed again after its ask makes the wait look
  shorter, never longer. A deal that follows its member's candidate in the same run (that member waited for its
  verdict, not for a deal), one whose fork GitHub gave no instant of, and a line written before this rule have none;
  a project's ledger measures nothing until a run at a pin that writes it.

  An `expired` line carries the task, the deal it ends, the account's number and `fault` (true when the deal ended
  at no cost to its member: the fork could not be read for a day, the project closed the task, or it was paused
  while the deal was live). One whose member
  gave the deal back adds `released`, the release's code (`out_of_reach`, `cannot_run` or `assistant_refused`), and
  `release`, the
  release's commit id, which anyone can find in the member's public fork: a hive at an older commit reads the line as
  the expiry it also is.

  **Signals.** A member's candidate's `verdict` (accepted, refused, or a probe's answer) and a deal given back's
  `expired` line add `signals` when the member said any that hold ("What a worker pushes"): a list of at most four
  objects, `{"code": "too_large"}` or `{"code": "splits", "value": 3}`, in the codes' alphabetical order, each value
  the hive's word, a whole number or the project's own string. The steps that write hold each one again against the project's
  file and tasks before they write it, drop what does not hold (their log counts it), and never stop for a signal. A
  commit a guardian admitted carries none on its acceptance (its signals stay on its refusal). A line without
  `signals` (written before this rule, or for a member who said none) means the same.

  A `duty` line carries the role, its account's login, the account's number and its fork's, when the duty starts
  and until when, `settings` (the commit of the published branch its plan read the settings at, from which a later
  plan reads a pause), and `area`, null: no part of the project is named yet. A `duty-end` line carries the role,
  the account's number, the duty's instant (`duty`), `outcome` (`expired`, `released`, `cut`, `nothing` or
  `refused`) and `fault` (true when it ended at no cost to its account: the role taken away, a pause, a day without
  a run or a read, a proposal gone stale, unchecked or refused because a task it closes was dealt since); one given back adds `because`, the release's code, and `release`, its
  commit id; one ended on its proposal adds `proposal`, the proposal's commit id, `published`, the commit it was
  cut against, and `repo_id`, the number of the fork it was read in, and then `digests` (`tasks`, and `backlog` where it changes it: SHA-256) for `cut` and `nothing`, or
  `reason` (`stale`, `unchecked`, `dealt`, `malformed` or `gate`) for `refused`. A duty is recorded once per role and run, its end once per
  duty. No reader of deals, verdicts or expiries reads either line.
- `feed.json`: the project's tasks with their status (`open`, `dealt`, `done`, `closed`), their tier, the number
  of judged refusals and the task's context (a probe adds `kind`, how many answers it asks and how many it has, and
  its answers are no refusals there); and, **under a hash of each login** that a worker computes for its
  own, the task a member holds, since when, until when and whether its candidate was seen (`deals`), and until
  when a member is dealt nothing (`wait`). It holds nothing a contributor wrote. The hash keeps sentences a login
  could spell out of the feed; it hides nobody, since the owners of forks are public. `members` says where the
  project's trusted base stands ("How tasks are dealt"): `active` (how many members are active now), `active_days`
  (for how many days an accepted candidate keeps its member active), `cover` (how many the project's guardians
  cover; `null` where the project sets no bound), `takes_new` (whether a new member is dealt a task now) and
  `active_marks` (the active members, under the same hash of their logins): whole numbers, a yes or a no, and
  hashes. A member is found there, as in `deals` and `wait`, under the login of the line of its latest deal: one
  that changed its login since is found there again once it is dealt a task under the new one. `releases` lists the
  codes of a release the run reads (a run at an older commit lists none, and a worker's tool then gives nothing
  back). `probe_releases`, true, says the run takes a probe back as out of reach (a run at an older commit
  writes no such key, and the tool then gives no probe back so). `woken_by_pushes`, true, says that the job that waits
  between two runs starts the next one when a member pushes (hosting.md, "The next run, asked for by the run"): a
  worker's tool gives its estimate by it. `own_while_open`, true, says the run reads the owner's
  branches `hive-own/…` on a project open to any account too ("Whose forks are read"; a run at an older commit writes
  no such key, and the owner's tool then asks for nothing on an open project). `cannot_run` lists, under the same
  hash, the members whose latest deal that came to an end was given back for want of a machine that runs the project's sandbox: their tool
  then asks for no task by itself (`CANNOT-ASK`) until their user asks again (a run at an older commit writes no such
  key). How often a task was given back is not in the feed: a worker reads the judge's word on a task, never
  another member's that it could not do it. `signals` lists, in the same way, the codes of a signal the run reads (a
  run at an older commit lists none, and a worker's tool then refuses `--signal`): never a count of them, for the same
  reason. `duties` holds, under the same hash, the live duty of each account that
  holds one (its role, since when and until when), and `duty_wait` until when an account that was dealt a duty is
  dealt none: a run at an older commit writes neither, and the tool's `duty` command then asks for none. `settings`
  is the commit of the published branch whose tasks the feed was built from (the plan's): a cut merged while a run
  went is not in that run's feed, and the worker's tool, which reads the tasks at the branch's tip, counts the tasks
  published since on its `FREE:` line, which the next run deals, rather than say no task is left (a run at an older
  commit writes no `settings`, and the tool still compares the two lists of tasks). `no_room` is there only while runs end with
  candidates they never began to judge, for lack of time or of judgements, or answer late: `left` (how many the last one
  left), `limit` (`judging_seconds` or `judgements_per_sweep`, the one it reached), `since` and `last` (the first and the
  latest of these runs in a row, by their plans' instants) and `runs` (how many). A run that left none and took 45 minutes
  or more, from its plan's instant to its answers, says `minutes` (how many) in the place of `left`, and `run` as its
  `limit`; a run with nothing to judge leaves a `no_room` whose `limit` is `run` as it was, and ends one of the two other
  limits, which left candidates for it to judge. `hive.py due` reads it (`judge-behind`), and the project's page.
- `stats.json`: candidates judged and accepted by declared model, and, for each account with accepted work, how many were accepted (what was refused is added up for a model, not for a member). A probe's answer is counted apart, under `answered` (where there is one), and not under `judged`: accepted over judged stays the share of candidates meant to be accepted that were. The project's page counts the same, and the hive's `health` gives each kind of task its answers apart and an acceptance share that leaves them out.
- `ignored.json`: fork by fork, the branch tips the hive does not read again (no marker, a marker for another
  member, an ask that was used, a submit that is not a candidate, a release once read, a commit shaped like a
  ruling in a fork whose owner the project does not name a guardian, under another account's name, or at another
  branch than its task's ruling branch; a duty marker or a proposal anywhere but at its place, an ask for a duty that
  was used, and a duty's release or a proposal once read). A guardian's ruling at its branch is not listed there: it is read at each
  run until the ledger holds its answer. Only what is still at a tip of that fork is kept: what one fork pushes
  costs another its entries only past the bound of the whole. A fork that GitHub's list, cut short, leaves out keeps its
  own for a week, and a run takes up 100 000 commits at most: the forks left out longest go first, then those that hold
  most, and one that is still there is then read again (or waits, where it holds more such branches than a fork may).
- `accounts.json`: when each account that owns a fork was created, asked of GitHub once, kept while a fork of it is
  listed.
- `forks.json`, once a run had something of it to remember: the forks found costly on their branches as they stood
  (a digest of the branches, why, how many runs in a row, when the fork is tried again, and when it was found costly
  within the day), the accounts whose forks were found costly within the day (when, and why the last time), the forks
  whose ask was left standing and their accounts' first asks, the accounts GitHub's answer about could not be read
  that day, the findings that wait for a run that tells them from GitHub's doing, the forks read whole with
  GitHub's instant of their last push, when each account last took reading time while forks waited for it, the
  place a list longer than a run reads is read on from ("Whose forks are read"), and since when that list leaves out a
  fork `ignored.json` holds something of. Written
  by `record` from the plan; a file of fewer parts the runs wrote before (the first three at least) is read with the
  others empty, one of more parts than the run knows without those, and a file that is not as the hive writes it is
  read as empty.
- `tip.json`, in a project whose judge answers about the tip (the reference and proof kinds): for each planned task « correct »
  of the backlog, the judge's latest answer when the tip itself was judged as a candidate for it (`failing`,
  `passing` or `unknown`), the commit it judged, the SHA-256 of the task's line, the instant, how many runs in a row
  gave it, the key of the last, and digests of what judged. Written by the write job alone, in a run whose plan holds
  no candidate, read by the cutter ([cutter.md](cutter.md), "The proof at the tip"); a run pinned to an older commit of
  the hive neither writes nor reads it.

A task the judge keeps refusing asks for a stronger worker: the feed gives a `hint` that rises by one for every
three different members refused, among those the judge has accepted something from. It is a hint for people;
tasks are dealt by their own tier. A probe's answers raise no hint.

**What a worker believes.** The tool it runs is the protocol's own (its copy of `Bee-ruche/hive`, taken afresh at
each run). A task's text and files, the project's branch and its check come from the project's settings and tasks,
which each command reads on the project's default branch, at the commit the project's own address announces during
the command, as bytes the tool hashes itself: never from the feed, and never from the fork or its clone, whatever
they hold under those names. The state (a clone of the project's branch `hive-state`, taken afresh at each run) is
believed for what the hive did
for this member and nothing else: the task it dealt it and until when, its wait, whether its candidate was seen,
whether its ask was used (is the ask's commit id in `ignored.json`: an ask the hive still reads is not asked
again, and one that has waited six hours is reported to the volunteer), which codes of a release the run reads,
whether its account is one of the
project's active members where the feed says the project's trusted base has the members it covers (the worker
then waits, and asks nothing), and whole numbers (how often a task was refused, how many members the base
covers). No text of the state is printed by the worker's commands: every line they print is one of a fixed list
(`hive.py`'s own documentation), followed by values the tool checked. The fork's clone is not trusted either, once
project code ran in it: each command first checks that its git settings are the ones a clone has (anything else
stops the command: a filter, a hook, a credential helper, another address to push to, an included file, a reference
that is neither a branch, a tag nor the stash), and starts the task, commits and pushes itself, so that the worker's
assistant runs no git command of its own in the fork's clone. What a command decides on is never a value the clone
holds: the fork's https address is worked out from the login and the project's repository, a task starts on the commit the
project's own address announces, and a candidate is pushed only once
the tool has shown, from bytes it hashed itself, that it starts from the project's history and changes only the
task's files. Nor does a task start on what git made of the clone: git does not hash an object again when it reads
one, and its index is a file of the clone, so `start` shows by its own reading that each file of the work tree
hashes to the id the project's tip lists, and that nothing else is there. A file the project's own rules convert
(line ends, an encoding) is compared, byte for byte, with what a checkout writes for the hashed file; a file that
is run or obeyed on the host (the sandbox's launcher, the CI's files, an agent's settings and instructions) is
taken only as the tip's very bytes. Otherwise the command stops, and nothing is run from the clone, not even its
sandbox. A worker must run at least every two hours to do the tasks it asks for: a deal lasts three
hours and a worker starts on one only if an hour of it is left.

Each fork is read with one listing and one fetch, both limited in time. When the time allowed to read all the
forks runs out, what is left waits for the next run; the forks are read in tiers (a live deal first), and within a
tier, after whose turn it is, in an order drawn at each run from the system's secret source and the fork's own number,
which nobody can compute before the run and adding forks to the list does not shift ("Whose forks are read").

## What a worker's machine needs

A project's settings may say what a worker's machine needs, in a block `needs` of `hive/project.json` (not a
task's `needs`, the tasks done first, which the tasks file gives): a list of ten entries at most, each with its
`kind` and the fields of that kind, no more and no fewer ([`hive/settings.json`](../hive/settings.json) gives each
kind's fields and bounds):

- `program`: `name`, a bare file name meaning `/usr/bin/<name>` and nothing else, never a shell or a program
  that changes who runs, mounts, stops the machine or erases (`sh`, `bash`, `dash`, `zsh`, `su`, `sudo`, `ssh`,
  `mount`, `umount`, `reboot`, `shutdown`, `systemctl`, `dd`, `rm`); `package`, the system's package that provides
  it, only ever shown: lower-case letters and digits, with `.` and `-` each alone between two, `+` or `++` between
  two, and a final `++` (`g++`, `libstdc++6`, `libc++-dev`), never `-` at either end; before installing, the guide
  checks the exact name among `apt-cache pkgnames`, so that no name reads as a pattern of apt's; `version` (optional), a dotted prefix of the version the program gives (`1.75`
  takes 1.75.0 and 1.75.2, never 1.7.5).
- `file` and `document`: `name` (one folder for both: each name once; never one named as an agent's instructions or
  settings, `PROTECTED_NAMES` and `PROTECTED_DIRS` in any case: `CLAUDE.md`, `AGENTS.md`, `SKILL.md`…), `why`, `url`, `sha256`, `bytes` (512 MiB at
  most for a file, 32 MiB for a document, 2 GiB for all of them together) and `licence`. `why` is one line of 80
  characters at most; `licence` a name as SPDX gives one (`MIT`, `CC-BY-4.0`, `GPL-2.0+`: letters, digits, `.`,
  `+`, `-`, brackets and spaces, 64 at most).
- `resources`, once at most: `processors`, `memory_mb`, `disk_mb` (free on the clone's disk) and `architectures`
  (`x86_64`, `aarch64`), one at least.

**What is never allowed**, and a file that names it does not load, at any step of the hive or any command of a
worker: a command written by the project (no field of any kind is run: a program is only asked `--version`, by the
tool); an address other than `https://<a public name>/<path>` (no user, port, query or fragment, no machine's
number nor one written into a name, no `localhost`, no name whose last label is one of a machine's own network
or kept for tests (`local`, `internal`, `localdomain`, `lan`, `home`, `corp`, `test`, `invalid`, `example`,
`arpa`), no `..`, and no part of 32 characters or more that looks like a key or a token, but a
commit's id or a fingerprint); a file or a document without its fingerprint and its size; a key, a token, an account
to create, or a service to reach while working (there is no field for any of them, and a host that asks for an account
is refused at the fetch).

**The soft check.** `next` (before it says `ASK`, and after a task's data), `ready` (before it asks) and `start`
(before it changes the clone) check the needs on the machine, and say what is missing:

- a program must be a file of the system's (`/usr/bin/<name>` leads, once every link is followed, to a plain file
  under `/usr/`, owned by root, that nobody else may write), and answer `--version` with exit 0 and, if the entry
  names one, a version that begins with it. It is run by the worker's tool, as the worker's own user and wherever
  the tool runs (inside the bee's sandbox when the worker runs there): the tool starts no sandbox of its own for it,
  and bounds it as it bounds git, in an empty folder of its own, with `PATH`, `LANG` and `LC_ALL` alone, nothing on
  its input, in a session of its own ended whole, for ten seconds at most, 64 KiB of its output read. A program the
  machine lacks is met all the same when the project's commit holds `bee/sandbox/Dockerfile` and the system's docker
  answers (`NEEDS-DOCKER`: the task is done in the sandbox's Docker form). The Dockerfile itself is not read: a
  project that brings one passes every program check that way, whatever its image holds;
- resources are read from the system alone (processors and memory, with the control group's bounds; free room on the
  clone's disk; `uname`'s architecture);
- **the digest** covers every need: the SHA-256, all 64 hexadecimal digits, of every entry as the loader holds it (a
  program's name, package and version; the resources; a file's or a document's kind, name, why, url, sha256, bytes
  and licence), in the file's order, as canonical JSON. The user accepts it with `--needs-accepted <digest>`; that
  yes lets the tool fetch the files and documents, and the guide install the packages the `NEEDS-MISSING` lines
  name (below). Any change of what the user was shown (a package, a version, a kind, a reason, a file, a host, a
  licence) is another digest: a worker given the old one stops (`NEEDS-UNACCEPTED`) until its user has read the
  change, and so does a worker given none when the project names files or documents;
- files and documents are fetched only once the needs are accepted. They are fetched over https, by the tool itself
  (`User-Agent: bee-hive-needs/1`, nothing of the user's; a redirection followed only to https on a public host,
  five at most; before each connection, its own or a redirection's, the name is resolved and every address it gives
  must be a global one, in IPv6 only in `2000::/3`, as `tools/hive/egress.py` holds them, or the host is refused;
  the tool connects to that address, with the name given to TLS for the certificate's check, and through no proxy;
  all the fetches of one check take 30 minutes at most together, each 15 minutes at most), into
  `~/.hive/needs/<owner>/<name>/` in the home the system's list of users gives (never `$HOME`):
  outside the clone, a folder of the tool's own that holds the declared files alone, each mode 0444, held to its size
  and SHA-256 again at every check. A file that does not match is said to be of another size or fingerprint, and
  nothing more of what was received is shown. Nothing there is extracted, opened or run on the machine. The fetch and
  `hive needs` read no proxy (`HTTPS_PROXY` is ignored): on a machine whose only way out is a proxy, such as a cloud
  session, a project that names files or documents cannot be served.

What is missing is said in `NEEDS-MISSING` lines (`NEEDS-MET` when everything holds): `next` then says `CANNOT-ASK`
in place of `ASK`, `ready` makes no ask, and `start` changes nothing, each at no cost. `--despite-needs`, from the
user's own words alone, prints the lines and goes on. A deal whose needs show up unmet after the ask (an entry added
since, a file that vanished, a fetch that fails) is given back as `cannot_run`. The tool installs nothing; the guide
installs packages as follows.

An install needs one of two sentences of the owner's prompt: "I accept the project's needs <digest>.", and then only
after a `next` run given `--needs-accepted <digest>` printed no `NEEDS-UNACCEPTED` line, for exactly the packages
the `NEEDS-MISSING` lines name; or "This machine may install, from the system's archive, the packages <list> before
anything of the project runs.", for the packages that are both in that list and named by a `NEEDS-MISSING` line.
Without either, nothing is installed. Each package goes by the name the line gives, and must be a package's exact
name: first `apt-cache pkgnames <package> | grep -Fx -- <package>` for each, which must print that name itself (apt
then reads it as that package, never as a pattern), and `apt-cache policy <package>`, which must show a candidate
(`Candidate:` followed by a version, not `(none)`); otherwise nothing is installed and the owner is told. Then
`sudo -n apt-get install -y --no-install-recommends --no-remove -- <packages>`: with `-n`, sudo asks for no password
(if it needs one, it fails: nothing is installed, and the owner is told); with `--no-remove`, apt stops rather than
remove any package. Only from the archive the machine already has, before anything of the project runs: no new
source, no PPA, no address, no pip, npm, cargo or `curl … | sh`.


`hive.py needs --project <owner/name>` prints the needs as the project's own address gives them, with their digest
and the packages it covers, for the user to read before the yes: it reads the settings at the default branch's
commit from `raw.githubusercontent.com`, needs no clone and no login, and checks and fetches nothing.

**What the sandbox sees.** The project's own launcher (`bee/sandbox/sans-docker.sh`) shows the needs' folder to
project code at `/needs`, read-only, and nothing else of the home ([hosting.md](hosting.md), "What a project holds",
gives its lines); `hive.py doctor` notes a launcher that does not.

**No judge reads the needs.** The judge's data is the relay manifest's own (fetched at the image step, held to its
fingerprint), the same for every candidate; `/needs` exists in a worker's sandbox alone, and project code the judge
runs must not depend on it. The doctor notes a relay project whose data no file of the needs carries: its workers
cannot measure on the judge's data.

## A project's files

- `hive/project.json`, in the project's own repository, on the branch it publishes: the repository (`repo`, the one
  that holds the file), the hive's own branch in it (`branch`) and the
  branch the project publishes (`published`, which no run of the hive writes: the project's publisher pushes a cut
  there with the project's own account), the protected paths, the limits,
  the member rules (`min_account_age_days`, `deals_per_day`, `banned`, `only`, `preferences`: whether the
  part of the project an ask prefers is followed, true unless the file says false; `most_active`,
  `per_guardian` and `active_days`: the most active members the project takes, and how many one guardian covers,
  each a whole number of 1 or more, and for how many days after an accepted candidate a member stays active, 30
  unless the file says otherwise; a file with neither `most_active` nor `per_guardian` sets no bound, one with both
  takes the smaller, and one that sets `per_guardian` without naming a guardian does not load; `grace`, how many
  deals given back, run out or refused before the judge cost the first wait alone, 3 unless the file says otherwise,
  and `grace_tightening`, true unless the file says false: "How tasks are dealt"), how long a deal lasts
  (`deal_hours`, `grace_hours`) and the first wait (`backoff_hours`: an hour at least, or none at all, `0`, for a
  project whose file names one account alone: a file that names a second one with that setting does not load),
  the models it keeps statistics for, the
  kind of its judge (`judge.kind`), the judge's options, the figures of the judge it keeps (`judge.metrics`) and
  requires (`judge.require`), the
  judge's proofs it takes (`judge.confirm`: figures it keeps, named `sure_<measure>`; every goal on a figure holds
  one of them, with a minimum of 1 or more, and a project that lists none has goals of the kind « correct » only;
  what the project requires of every candidate, `judge.require`, stays as the project wrote it), its guardians if
  it names any (`guardians`: `accounts`, their GitHub account numbers, and `waive`, the figures they may waive,
  each with the most a ruling may let it reach; a file without it takes no ruling, and one that names a guardian it also bans by number does not load: "Guardians"),
  the accounts it trusts with a role and the pace of their duties (`trusted`: `accounts`, each an account's number
  and its roles, `cut_hours` and `window_days`) and how long a duty lasts (`duty_hours`: "Trusted accounts and their
  duties"), the project's pause
  (`"paused": true`), and what its cutter keeps to (`cutter`: the least a goal on a figure may ask, the most task
  lines one cut changes, how many open tasks it aims at, the longest context of a task), which no run reads but for
  how many open tasks it aims at, below which a cut duty is dealt sooner ([cutter.md](cutter.md), "The gate"). A run reads this file, and the tasks, at the commit of the published branch its plan names,
  and a change acts from the run that plans after it ([hosting.md](hosting.md), "What a run reads, and when").

  **Every setting of that file is described, one by one, in `hive/settings.json`**: its key, its type, whether the
  file must give it or what the hive takes when the file says nothing, the bounds the hive enforces when it loads
  the file, and recommended values for three ways of opening a project (a trial with one account, a pilot by
  invitation, a project open to any account old enough: recommendations, which a project's lead may change within
  the bounds). The list also says what no project's file can change. A test of the hive holds the list to the
  code that reads the file (`TestTheSettingsList`): a setting the code reads and the list does not describe, a
  default or a bound that is not the code's, or a recommended file that does not load, fails it. What a project
  takes from one candidate and what a run spends (`limits`) are whole numbers, from 1 to a most for each that the
  hive's own table sets (`LIMITS_MOST`: what its machine and its workflows carry: one fetch of a fork writes four
  times `history_bytes`, a file is read whole, git is told how many commits to count, the plan's and the judging
  jobs have their own time), and `files` times `file_bytes` is 256 MiB at most: what all of a candidate's files may
  weigh together. A file that says otherwise, that names a setting the hive does not know (at its top, or under
  `limits`, `members`, `judge`, `cutter` or `trusted`: a key mistyped would leave a setting at its default), or that gives one of these
  blocks as anything but settings by name, does not load; `judge.options` are the project's plug-in's own and take
  any name, and `in_service` is a mark that `Bee-ruche/registre`'s own test read, which the hive does not read. The hive's own
  constants bound what a run does besides (the branches it lists of
  one fork, what all the fetches of a run leave, what a plan carries to the other steps). Presets name no guardian:
  what guardians may waive depends on a project's judge, and `members.per_guardian` has recommendations of its own
  for a project that names them; `members.most_active` bounds the members without guardians, and has presets.
- `hive/tasks.jsonl`, beside it, read at the same commit: one task per line, a JSON object that says each key once (a
  line a cut writes is held to it by the gate; a published line that says a key twice reads as its last value, as JSON
  reads it): `id` (the project's name, a dash and four
  digits: 9999 tasks at most in a project, as many as one plan may list candidates for), `title`, `files` (exact paths, or a
  folder ending with `/`), and optionally `size`, `tier`, `goal`, `options`, `context`, `closed`, `creates` (those of
  its files the task is to create, which the tip need not hold yet: [cutter.md](cutter.md), "The backlog and the
  charter"), and the links
  that make the project's map: `parent` (the task it was cut from), `needs` (the tasks to be done before it) and
  `kind` (`work`, `probe` or `hunt`), which name other tasks of the file and go round in no cycle, or the file is
  not run ([cutter.md](cutter.md), "The map: links between tasks"). A probe's goal is on a figure, and a probe alone
  may say how many `answers` it asks, a whole number from 1 to 5 ([cutter.md](cutter.md), "Probes"). Tasks are
  written by the project's maintainers or by its cutter ([cutter.md](cutter.md)); they are trusted data.
- Two more files under `hive/`, for the project's cutter: `hive/charter.md`, the architect's charter (the project's
  goal, what counts as progress, its directions), which no run reads, and `hive/backlog.jsonl`, the tasks the
  architect plans, as lines of the tasks file, which the cutter publishes once what they need is done and, for a goal
  « correct », once a run of the judge showed the tip fails them ([cutter.md](cutter.md), "The backlog and the
  charter", "The proof at the tip"). The judging and the write jobs read the backlog at the plan's commit, for that
  question alone; a backlog they cannot read is asked nothing. Like every file under `hive/`, no contribution may
  change them.

## What this version does not do yet

- Deal while it judges (a light run of `plan` and `record` beside a full one), so that a worker who asks during a long
  judgement does not wait for its end: a push starts the next run two or three minutes later, but one run at a time.
- Judge in parallel (several candidates at once, then one confirming judgement), needed above a few thousand
  contributions a week.
- Read only the forks that changed since the last run: it lists every fork it reads, and fetches again only those
  whose branches changed among the forks it found costly ("Whose forks are read").
- An "invited" mode for outside projects that want accepted work offered on a branch they pull from.
- In a project's needs: a GPU, a version « at least » (a version is a dotted prefix), and an archive unpacked by the
  tool (never: an archive is unpacked, if at all, by project code inside the sandbox).
