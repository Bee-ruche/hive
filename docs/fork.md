# Running a project on your own copy of the hive

*For an architect who wants their project to depend on no one: a copy of this repository, under their own account,
runs the project's run, its judge and its volunteers' tools, and nothing of `Bee-ruche/hive` is needed any more. A
project that runs on `Bee-ruche/hive` changes nothing by this page.*

**How far this has been tried.** The hive's tests hold a copy to this page. No project has moved to one yet: the first
to do so should expect to mend something, and to tell us of it if they wish.

## What a copy is

A copy is a repository of yours that holds this repository's history: a fork on GitHub (`you/hive`), or a clone
pushed under any name. The hive's code names its own address in one file, **`tools/hive/address`**: one line,
`owner/name`. Bee-ruche's holds `Bee-ruche/hive`. Every tool reads that file, through one function (`hive_address`
in `tools/hive/hive.py`, and its copy in bash in each script): the doctor and the run, the lines a volunteer pastes,
the clones and the fetches of the hive. The file sits beside the tools, so it goes wherever they go, the local bee's
containers among them.

The workflows name no hive at all. Each job of `run.yml` (and of `next.yml`, `signal.yml`, `page.yml`) asks GitHub
whether its commit is on the main of **its own repository** (`job.workflow_repository`), takes the hive's code from
that repository, and stops unless that code's `tools/hive/address` names the same repository. So a commit that is
not on your main runs nothing, and neither does a copy whose file still names the hive it was copied from.

## What to change

1. **The address, and the texts that name it.** On your copy's main, one command writes your `owner/name` in
   `tools/hive/address` and in every text that names the hive (the docs, the guides your AI follows, the examples your
   project copies, the tests), with GNU sed (Linux, WSL, Git Bash):

   ```bash
   git grep -l -z -i 'bee-ruche/hive' -- ':!docs/fork.md' | xargs -0 sed -i 's#bee-ruche/hive#you/hive#gI'
   ```

   Read the diff, run the tests (`.github/workflows/tests.yml` runs them on your copy too), and commit. The tools
   read the file alone; the texts are changed so that what your people read says what your tools do. One test holds
   the file to the hive's name written as a literal (`test_this_hives_file_names_bee_ruche_hive`): the command
   rewrites that literal with the rest, so your copy's tests hold your file to your name, and a change of the file
   alone fails them.
2. **`hive/pins.json`, your copy's own.** Its `advised` is the commit your projects pin and your controllers and ticks run;
   its `holes`, the commits you advise against. Write a commit of your main made after step 1. Your projects'
   doctors, `hive.py due` and the controllers read this file on your copy's main, and no other: a clone of the hive
   whose origin is another hive's repository gives them no main to read.
3. **Your projects' pins.** Each workflow of a project that calls the hive names your copy and a commit of its main:
   `uses: you/hive/.github/workflows/run.yml@<commit>` (and `next.yml`, `signal.yml`, `page.yml` the same), the judge
   check's `repository: you/hive` at that commit, the watchdog's `COMMIT:`. The commit must come after step 1: an
   older one names `Bee-ruche/hive` in its address, or in its workflows' check, and refuses to run from your copy.
   The doctor of your copy holds a project to your copy: a call of another hive's run, next run or signal is WRONG
   there, both named, beside a call of your copy's or not.
4. **Your home page, if you want one** (optional): `hive/projects.json` and `hive/delisted.json` are your copy's: name
   your own projects there (Bee-ruche's, which call Bee-ruche's run, are not listed on your page). `hive/showcase.json`
   is what the page says of its owner's own projects: yours leaves out what ours says of ours, until you write your own. `home.yml` makes the
   page only in the repository `tools/hive/address` names, so your copy makes its own.

## What stays

- **The MIT notice.** `LICENSE` stays as it is, its copyright line with it; the command above does not touch it. Your
  own changes may carry your name beside it.
- **The protocol.** Your copy speaks the protocol of the commit it was copied at. Volunteers take your copy's tool,
  from the address your line names, and it matches your judge.
- **Your project's own files.** Its settings, tasks, judge and state are the project's, as before: only the hive that
  reads them changes.

## What you give up

- **The advised pins.** Bee-ruche's `hive/pins.json` advises commits of Bee-ruche's main; your projects read yours,
  and moving them is yours to do.
- **Our fixes, unless you merge them in.** Bee-ruche's main moves on; your copy holds what you merge of it
  (`git fetch https://github.com/Bee-ruche/hive main`, then a merge). A merge brings texts that name `Bee-ruche/hive`:
  run the command of step 1 again before you commit it, and keep your own address.
- **The reviews.** A round of review of Bee-ruche's main covers Bee-ruche's commits, never your copy's own changes.
- **The listing on Bee-ruche's page.** The hive's home page lists only projects whose workflows call its own
  workflows alone: a project of your copy is not listed there, and the listing says so. Your copy may list it on its
  own page.

## Who is responsible

Your copy's code is what runs when a volunteer pastes your line: the launcher and the tool on their machine, the
sandbox their machine runs your project's code in, and the judge that decides what is integrated, in your project's
own run. **You answer for that code, as Bee-ruche answers for its own.** A weakness of your copy is reported to you:
your copy's `SECURITY.md` names your own repository once the command above has run. Your volunteers see whose code
they run: the line names your copy's address, and [join.md](join.md) asks them to check that address before they
paste it.

Nothing ties your copy to Bee-ruche: no account, no token, no workflow of Bee-ruche's runs for your projects, and
Bee-ruche reads nothing of yours.
