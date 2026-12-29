# Examples

- `project/`: what a project holds in its own repository for the hive ([docs/hosting.md](../docs/hosting.md)):
  `hive/project.json` (its settings) and `hive/tasks.jsonl` (its tasks), on its default branch, taken from the
  first test project, `Bee-ruche/minizBee`; and `.github/workflows/hive.yml`, the workflow that asks for the hive's run
  three times an hour, and whose second job asks for the next run after each run (its forty zeros stand for the commit
  of `Bee-ruche/hive`'s main the project runs: nothing runs until a project writes one there). The hive's tests load
  the settings and the tasks (`TestProjectFiles`) and hold the workflow (`TestTheRunWorkflow`, `TestTheNextRunWorkflow`). These files never run here.
  Beside it, `.github/workflows/judge-check.yml`: the reference for a project's own check of its common judge on each
  pull request ([docs/common-judge.md](../docs/common-judge.md), "The project's judge check"), where every check fails
  the job; `TestTheJudgeCheckExample` holds it.
- `page/`: the same caller with one job more, which makes the project's public page again after each run and hands
  it to GitHub Pages ([docs/hosting.md](../docs/hosting.md), "The project's page, after each run"); a project copies
  it in place of the first once its Pages source is GitHub Actions. `TestThePageWorkflow` (tools/hive/test_page.py)
  holds it. It never runs here.
- `reference-project/`: the settings and tasks of the second test project, `Bee-ruche/cjsonRustBee`, whose judge is
  of the second kind ([docs/reference-judge.md](../docs/reference-judge.md)). Its caller would be the first
  project's, with its own default branch. Beside it, `.github/workflows/judge-check.yml`: the reference for such a
  project's own check of its judge ([docs/reference-judge.md](../docs/reference-judge.md), "The project's judge check");
  `TestTheReferenceJudgeCheckExample` holds it.
- `tests-project/`: what a project whose judge is of the fifth kind holds ([docs/tests-judge.md](../docs/tests-judge.md)),
  with a small expression library in C in place of yours: each task one new case file. `TestTheTestsJudgeCheckExample`
  (tools/hive/test_hive.py) and `TestTheExampleProject` (tools/judge/tests/test_tests.py) hold it. To start from it,
  copy the whole folder, hidden files included (`cp -Rn examples/tests-project/. <your clone>/`, where `-n` keeps every
  file you already have; then merge the example's `AGENTS.md` and `.gitattributes` into yours, the latter as
  `cases/*.case -text`), and `project/.github/workflows/hive.yml` beside its judge check. Then replace:
  - `lib/` with your library, and `bee/tests/driver.c` with your driver;
  - in `bee/tests/project.json`, their files, the C standard and the bounds; at the top of `bee/check.sh`, the same
    (its `RUN_SECONDS` is `run_seconds`); `case_bytes` is also `limits.file_bytes` of `hive/project.json`;
  - in `hive/project.json`, the project's name, its repository, your account's number (`members.only`) and the paths
    protected; the same paths in `guarded`, in `bee/sandbox/sans-docker.sh`; in `bee/sandbox/Dockerfile`, what your
    check needs more;
  - `cases/` with your first cases (`sh bee/check.sh case INPUT NAME`, each answer read by you), and `hive/tasks.jsonl`
    with your tasks;
  - `bee/judge/known-failure/` with one case of yours whose answer is wrong, on a new input that no case of the tip
    holds and that adds nothing to them (check: with the right answer, the judge refuses it because it covers nothing
    new); `known-failure.reason` stays;
  - `AGENTS.md` with your library's words (it serves a person: a bee of the hive's launcher never reads it); in
    `.github/workflows/judge-check.yml`, your two branches under `push` (its forty zeros stay until the pin).

  Write yourself what it does not hold: `hive/charter.md` and your `LICENSE`. Commit `bee/sandbox/sans-docker.sh`
  executable (`git update-index --chmod=+x`, on Windows).

Each example folder holds a hidden `.github/workflows/` folder (`ls -a` shows it): the caller `hive.yml` in `project/`
and `page/`, the judge check `judge-check.yml` in `project/`, `reference-project/` and `tests-project/`, the watchdog `watchdog.yml` in
`project/`. The callers' guards name `refs/heads/main`: write your own
published branch there if it is another (`hive.py doctor` checks the guard against it). The examples' settings come
from running projects, with the hive's default age floor of 90 days (`members.min_account_age_days` left out); a
new project's first commit takes the `trial` preset instead (one account, yours, no wait, no age floor, trusted), whose
values, each with where it comes from, `hive.py bootstrap` prints as `SETTING` lines:

```bash
python3 -I ~/.hive/architect/tools/hive/hive.py bootstrap --kind build --judge reference
```
