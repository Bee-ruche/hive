# The settings, one by one

Every setting a project's architect chooses, one by one: what it does, its default, how the bootstrap chooses it, when
to change it and what changing it risks. The bootstrap proposes a value for each choice of a step, with one line on why
(`hive.py bootstrap`'s `SETTING` lines, and the doctor's `DECIDE` lines for the rest), and the architect answers « oui »
or names the one to change; this page is the « options avancées » for whoever wants every one. The project's settings
(`hive/project.json`) and its controller's orders (`hive/controller.json`) are changed by a pull request a person
merges; the controller's config is on the architect's machine, changed with `controller.sh set`.

## The project

### `protocol`
- **What it does:** The version of the hive's protocol the file is written for. A file that names another does not load.
- **Default:** none: the file must give it. Its one value is `1`.
- **How the bootstrap chooses it:** no rule: the value is fixed.
- **When to change it:** Never by hand: a new protocol comes with the hive's own change, which says what to write.
- **What changing it risks:** Any other value stops the file from loading, at every step of the run.
- **Where it is explained:** [protocol.md](protocol.md), "A project's files"; [`hive/settings.json`](../hive/settings.json).

### `project`
- **What it does:** The project's name in the hive, in lower-case letters, digits and hyphens. It names the project in its plan, its feed, its page and the commits of its state.
- **Default:** none: the file must give it.
- **How the bootstrap chooses it:** no rule: the architect's choice.
- **When to change it:** Rarely: the name shows on the project's page and in its state's commits; choose it once.
- **What changing it risks:** The page and the feed take the new name; the ledger and the state keep the old one in their past lines.
- **Where it is explained:** [protocol.md](protocol.md), "A project's files"; [`hive/settings.json`](../hive/settings.json).

### `repo`
- **What it does:** The GitHub repository the hive reads and writes for this project, as `owner/name`. It must be the repository that holds the file.
- **Default:** none: the file must give it.
- **How the bootstrap chooses it:** no rule: it is the project's repository (`.claude/skills/bee-architect/`, "4. Writing the files").
- **When to change it:** When the repository moves; a move is GitHub's transfer, which the architect makes on its site.
- **What changing it risks:** A file that names another repository does not load, at any step of the hive or any command of a worker.
- **Where it is explained:** [hosting.md](hosting.md), "What a project holds"; `.claude/skills/bee-architect/`, "4. Writing the files".

### `branch`
- **What it does:** The branch the hive writes: what its judge accepted, one commit per task. It is never the published branch, nor `hive-state`.
- **Default:** `main`. Every preset gives `hive` (trial, invitation and open).
- **How the bootstrap chooses it:** The trial preset: `hive`.
- **When to change it:** Once, before the first run: the hive's branch is the place its work lands; renaming it later means a new branch the run starts afresh. A launch of a project whose branch is not `hive` names it: `launch.sh … --branch <that name>`.
- **What changing it risks:** A file that names the published branch or `hive-state` here does not load; the default `main` does not load beside a published branch named `main`.
- **Where it is explained:** [hosting.md](hosting.md), "What a project holds", items 1 and 5.

### `published`
- **What it does:** The branch people take the project from: the repository's default branch, where the settings and the tasks are read. The hive never writes it.
- **Default:** none: the file must give it.
- **How the bootstrap chooses it:** no rule: it is the repository's default branch (`.claude/skills/bee-architect/`, "4. Writing the files").
- **When to change it:** Only when the repository's default branch changes on GitHub: the two always name the same branch.
- **What changing it risks:** A file that names another branch than the default branch, or `hive-state`, does not load.
- **Where it is explained:** [hosting.md](hosting.md), "What a project holds", item 1.

### `tasks`
- **What it does:** Where the project's tasks are listed: one place, beside the settings, read at the same commit.
- **Default:** none: the file must give it. Its one value is `hive/tasks.jsonl`.
- **How the bootstrap chooses it:** no rule: the value is fixed.
- **When to change it:** Never: no other value loads.
- **What changing it risks:** Any other value stops the file from loading.
- **Where it is explained:** [hosting.md](hosting.md), "What a project holds", item 1; [protocol.md](protocol.md), "A project's files".

### `check`
- **What it does:** The project's own quick check: one command line a worker runs in the project's sandbox before it submits. Where it names `{unit}`, the task's unit is written in its place. The project's tip must pass it: a check that refuses the tip refuses every worker (the launch's rehearsal runs it, or says why it does not).
- **Default:** `""`: the project has no check. No preset sets it.
- **How the bootstrap chooses it:** no rule; the architect's guide writes one command for the sandbox, and a reference project's names the unit (`sh bee/check.sh {unit}`).
- **When to change it:** When the project's judge counts `suspects` against a bound (a value of the judge's settings): the check then runs the judge's reading of the compiled code (`tools/judge/suspects.py` with `analysis.py` of the pin).
- **What changing it risks:** A check left empty gives the bees no CHECK line; with `{unit}`, a task that names no unit has no check.
- **Where it is explained:** `.claude/skills/bee-architect/`, "4. Writing the files", items 1 and 6; [architect.md](architect.md), "2. A judge".

### `paused`
- **What it does:** `true` stops the hive's work for this project: no fork is read, nothing is dealt, judged, integrated or written to the state. The runs still start.
- **Default:** `false`. No preset sets it.
- **How the bootstrap chooses it:** `true` for the first commit, until the first run (`SETTING paused true`).
- **When to change it:** Take it out once the pin is written and the doctor reads `hive-commit` OK. Set it to stop the hive's work, or for a project that is done.
- **What changing it risks:** A commit to the published branch while a run is in flight costs that run its answers, which the next run gives again.
- **Where it is explained:** [hosting.md](hosting.md), "Stopping the hive"; `.claude/skills/bee-architect/`, "7. The first run", step 3.

### `in_service`
- **What it does:** A mark the hive itself does not read. The registry's own test holds that a project whose file does not say it is in service is paused, or open by invitation.
- **Default:** `false`. No preset sets it.
- **How the bootstrap chooses it:** no rule: the bootstrap does not propose it.
- **When to change it:** Leave it: the hive itself does not read it.
- **What changing it risks:** A value other than `true` or `false` stops the file from loading.
- **Where it is explained:** [protocol.md](protocol.md), "A project's files".

### `protected`
- **What it does:** Paths, or path patterns (`dir/**`), that no candidate may change. The hive adds to them `hive/**` at the root and, at any depth, the names and folders that steer git, CI and editors and that coding agents read as instructions.
- **Default:** `[]`, with the hive's own protected paths always added. No preset sets it.
- **How the bootstrap chooses it:** no rule; the architect's guide lists `hive/**`, the judge's and the sandbox's `bee/**`, the tests, and anything a candidate must not change.
- **When to change it:** When the project adds a file of its judge, its sandbox or its tests.
- **What changing it risks:** Every protected path counts in the judge's version, so an edit of a protected file the judge does not read is a new version all the same.
- **Where it is explained:** [protocol.md](protocol.md), "What the hive checks before judging"; [common-judge.md](common-judge.md), "Changing the judge while deals run".

## Members

### `members.only`
- **What it does:** `null`: any account that meets the other rules may work. A list: only these accounts, by GitHub account number (one account alone is a trial).
- **Default:** `null`. Trial: one account, the lead's own. Invitation: the accounts the lead invites. Open: `null`.
- **How the bootstrap chooses it:** The trial preset: the architect's own account number alone, from the first commit; `LATER` lines give the invited accounts, and `null` (open to any account) is the architect's own decision, at step 5.
- **When to change it:** At step 5, on the architect's own decision, once their own work is accepted and the controller runs.
- **What changing it risks:** Without a list the project is open to any account old enough; a login, or a number written as text, stops the file from loading.
- **Where it is explained:** [protocol.md](protocol.md), "Whose forks are read"; [architect.md](architect.md), "4. The files" and "8. Inviting".

### `members.min_account_age_days`
- **What it does:** How old, in days, a GitHub account must be for the hive to read its fork as a member's. It holds neither the repository's owner nor a member the file trusts.
- **Default:** `90`, from 0 to 3650. Trial: `0`. Invitation: `90`. Open: `90`.
- **How the bootstrap chooses it:** The trial preset, `0`: the one account listed is the architect's own, which a floor would shut out while it is younger; `LATER` lines give `90` for invitation and open.
- **When to change it:** With `members.only`, the architect may set it as low as the youngest invited account; `hive.py doctor --network` names each listed account younger than the floor.
- **What changing it risks:** A lower floor lets in accounts made for the occasion (a ban dodged, many accounts for one person), and at `0` the doctor says WRONG for a project open to every account.
- **Where it is explained:** [protocol.md](protocol.md), "Whose forks are read" and "Three levels of trust"; [hosting.md](hosting.md), "Checking a project" (`members`, `members-age`); `.claude/skills/bee-architect/`, "7. The first run", step 1.

### `members.banned`
- **What it does:** Accounts whose forks the hive does not read, and whose work no guardian's ruling brings in. Entries are account numbers or logins.
- **Default:** `[]`. No preset sets it.
- **How the bootstrap chooses it:** no rule: the architect's choice.
- **When to change it:** When an account is to be kept out of the project.
- **What changing it risks:** A login can change hands while a number cannot; an account banned by number and named guardian or trusted stops the file from loading.
- **Where it is explained:** [protocol.md](protocol.md), "Whose forks are read".

### `members.trusted`
- **What it does:** Members the lead knows, by account number. The age floor, the wait after a deal that ended without an acceptance, the day's count of deals and the bound on active members do not hold them.
- **Default:** `[]`. No preset sets it.
- **How the bootstrap chooses it:** no rule; the architect's guide names the known accounts here where some invited accounts are not known to the architect, with `members.all_trusted` false.
- **When to change it:** When the architect knows some members and not others. Pin a hive that reads the key first.
- **What changing it risks:** An older pin's run stops on the key (the doctor's `members-trusted` is WRONG); an account not in `members.only`, where the file lists members, stops the file from loading.
- **Where it is explained:** [protocol.md](protocol.md), "Three levels of trust"; [architect.md](architect.md), "Three levels of trust".

### `members.all_trusted`
- **What it does:** `true` trusts every member as `members.trusted` does. On a project open to every account, that is any GitHub account, one made today included.
- **Default:** `false`. Trial: `true`. Invitation: `true`. Open: `false`.
- **How the bootstrap chooses it:** The trial preset, `true`; a `LATER` line gives `false` for an open project.
- **When to change it:** Set it to `false` where some invited accounts are not known to the architect. A project open to any account sets it only for an address shared among friends alone.
- **What changing it risks:** On a project open to every account, any account works with none of the guards meant for unknown accounts; the doctor says so at each check.
- **Where it is explained:** [protocol.md](protocol.md), "Three levels of trust"; [architect.md](architect.md), "Three levels of trust"; `.claude/skills/bee-architect/`, "8. Inviting, or opening to any account".

### `members.preferences`
- **What it does:** Whether the hive follows the part of the project a member's ask prefers, when its own rules lose nothing by it.
- **Default:** `true`. No preset sets it.
- **How the bootstrap chooses it:** no rule: the architect's choice.
- **When to change it:** Keep `true`: set `false` only to make every deal the plain draw, when preferences keep tasks waiting.
- **What changing it risks:** At `false` no preference is kept: every deal is the plain draw, and a deal whose ask named a part says `not_offered`.
- **Where it is explained:** [protocol.md](protocol.md), "How tasks are dealt".

### `members.deals_per_day`
- **What it does:** How many tasks an account may be dealt in a day, those whose candidate was accepted left out. It does not hold the owner or a trusted member.
- **Default:** `5`, 1 at least. Trial: `50`. Invitation: `5`. Open: `5`.
- **How the bootstrap chooses it:** The trial preset, `50`; `LATER` lines give `5` for invitation and open.
- **When to change it:** Lower it when an account takes tasks and gives them back often; raise it for a project of a few known members not named in `members.trusted` (a trusted member is not held by it).
- **What changing it risks:** Raised, it lets an account that takes tasks and leaves them take and waste more of the project's tasks and judging time.
- **Where it is explained:** [protocol.md](protocol.md), "How tasks are dealt" and "Three levels of trust".

### `members.most_active`
- **What it does:** The most active members the project takes, guardians or not. Beyond it the hive deals no task to a new member; active members go on.
- **Default:** `null`: no bound, 1 at least when set. Trial: `null`. Invitation: `10`. Open: `20`.
- **How the bootstrap chooses it:** The trial preset, `null`; `LATER` lines give `10` for invitation and `20` for open.
- **When to change it:** When the forecast suggests `raise_most_active`: the active members reach four fifths of it. With guardians, set it above what they cover, or `null`.
- **What changing it risks:** Set too low, a new member's ask waits, with no deal and no line, until a place is free.
- **Where it is explained:** [protocol.md](protocol.md), "How tasks are dealt"; [architect.md](architect.md), "8. Inviting"; [cutter.md](cutter.md), "The forecast".

### `members.per_guardian`
- **What it does:** How many active members one guardian covers. Beyond guardians times this number, the hive deals no task to a new member.
- **Default:** `null`: no bound, 1 at least when set. No preset sets it; the settings list recommends `10` (invitation) and `20` (open) for a project that names guardians.
- **How the bootstrap chooses it:** The doctor's `DECIDE` lines give those recommendations, and only where the project names guardians.
- **When to change it:** When the forecast suggests `more_guardians`: the active members reach four fifths of what the guardians cover.
- **What changing it risks:** Set without a guardian named, the file does not load; with `members.most_active` too, the smaller bound holds.
- **Where it is explained:** [guardians.md](guardians.md); [protocol.md](protocol.md), "How tasks are dealt".

### `members.active_days`
- **What it does:** A member is active while it holds a task, and for this many days after each accepted candidate of its own. The active members are what `members.most_active` and `members.per_guardian` count.
- **Default:** `30`, from 1 to 3650. No preset sets it.
- **How the bootstrap chooses it:** no rule: the architect's choice.
- **When to change it:** Longer when members come back after weeks; shorter to free places sooner under a bound on active members.
- **What changing it risks:** Longer, a member who has left holds a place under `members.most_active` for that long; shorter, a member who pauses may find no place on coming back.
- **Where it is explained:** [protocol.md](protocol.md), "How tasks are dealt" and "A project's files".

### `members.grace`
- **What it does:** How many of a member's endings that may well be honest mistakes cost the first wait (`backoff_hours`) alone: a deal given back, a deal left to run out, a candidate refused before the judge could examine it (a structural rule, no merge, no change, `judge_failed`, `push_refused`). They are counted together, since the member's last acceptance: an ending costs the first wait while those of the seven days up to it are the grace at most and none went past before; from the first past it on, until an acceptance, each doubles the wait, counted over all of them since that acceptance with no window, up to seven days. So rare mistakes more than seven days apart stay at the first wait, and an account that keeps leaving its deals climbs to seven days and stays there; thirty days with no such ending start both counts again. With the default wait and the default grace, endings within a few days: two hours for the first three, then four, eight, sixteen. At `0` or `1` (the two values cost the same): two hours, unless another such ending came within the seven days before or one went past before, and then four, eight, sixteen. A copy of refused work on the same task (`copied`) and three failures of the judge on a deal's candidates (`judge_failed`) are counted with them and have a grace of one, whatever this setting; a candidate the judge examined and refused costs two hours each time, whatever the grace. Not to be confused with `grace_hours`, the time after a deal before it runs out.
- **Default:** `3`, from 0 to 10. No preset sets it.
- **How the bootstrap chooses it:** no rule: the architect's choice.
- **When to change it:** Lower it, to `0`, when accounts with no acceptance keep leaving tasks or sending what is refused before the judge, and the project's capacity goes to them; raise it for a project whose honest newcomers often stumble on its first deals (a sandbox that is hard to set up, tasks whose files are easy to step outside of).
- **What changing it risks:** Lower, a newcomer who makes the same honest mistake twice waits four hours, then eight; higher, an account that leaves tasks holds more of them in a week at the first wait. Neither changes what the judge, the forbidden forms and the sandbox refuse, from the first try. An older pin's run stops on the key: pin a hive that reads it first (the doctor's `members-grace` says WRONG otherwise).
- **Where it is explained:** [protocol.md](protocol.md), "How tasks are dealt" (what ends a deal, and what it costs its member).

### `members.grace_tightening`
- **What it does:** `true`: once, within 24 hours, three accounts with no acceptance on the project (none the file trusts) each ended two deals in one of the ways `members.grace` counts, the grace of every account with no acceptance is `0` for seven days from the last instant that held; accounts with an acceptance keep the project's grace. It is read from the ledger alone, at each ending's own instant: `hive.py due` says it once (`grace`), the doctor gives a NOTE (`members-grace`) and the project's page a sentence while it holds. A project whose `members.grace` is 0 or 1 has nothing to tighten.
- **Default:** `true`. No preset sets it.
- **How the bootstrap chooses it:** no rule: the architect's choice.
- **When to change it:** Set it to `false` for a project whose newcomers arrive in groups that stumble together (a class, a workshop), where the architect watches them; keep `true` on a project open to any account.
- **What changing it risks:** At `false`, every newcomer keeps the full grace however many of them end deals so at once. An older pin's run stops on the key: pin a hive that reads it first.
- **Where it is explained:** [protocol.md](protocol.md), "How tasks are dealt" (what ends a deal, and what it costs its member).

## Limits

What a project takes from one candidate, and what a run spends. Each is a whole number from 1 to a most the hive
sets (`LIMITS_MOST` in `tools/hive/hive.py`). The first six bound one candidate: a candidate refused on one of them
is refused before the judge could examine it, which costs its member the first wait within its grace and a wait that
doubles past it (`members.grace`; [protocol.md](protocol.md), "How tasks are dealt"). The last five bound what a run spends.

### `limits.changed_lines`
- **What it does:** The most lines a candidate may change. A candidate past it is refused (`too_large`).
- **Default:** `400`, from 1 to 100000. No preset sets it.
- **How the bootstrap chooses it:** no rule: the architect's choice.
- **When to change it:** Raise it for tasks whose honest change is larger (a whole file ported at once); lower it to keep each candidate small enough to read.
- **What changing it risks:** Higher, larger candidates for you to read before you publish; lower, honest work refused as `too_large`.
- **Where it is explained:** [protocol.md](protocol.md), "What the hive checks before judging".

### `limits.files`
- **What it does:** The most files a candidate may change. A candidate past it is refused (`too_many_files`).
- **Default:** `20`, from 1 to 1000; `limits.files` times `limits.file_bytes` is 256 MiB at most. No preset sets it.
- **How the bootstrap chooses it:** `1` for a project of kind build, as cjsonRustBee and blackboxBee hold it (one unit, in one file, per task); a start, not a rule.
- **When to change it:** Raise it when a task's change spans more files than this; lower it (to 1 for one unit a task) to keep candidates on their task's files.
- **What changing it risks:** A product with `limits.file_bytes` above 256 MiB stops the file from loading.
- **Where it is explained:** [protocol.md](protocol.md), "What the hive checks before judging" and "A project's files"; [architect.md](architect.md), "The bootstrap".

### `limits.file_bytes`
- **What it does:** The largest file a candidate may leave changed, or bring in any of its own commits. A candidate past it is refused (`file_too_big`).
- **Default:** `1000000`, from 1 to 16777216. No preset sets it.
- **How the bootstrap chooses it:** `65536` for a project of kind build, as cjsonRustBee and blackboxBee hold it (a unit is a small file); a start, not a rule.
- **When to change it:** When a task's file is larger than the limit: such a task waits until the project raises it.
- **What changing it risks:** A product with `limits.files` above 256 MiB stops the file from loading.
- **Where it is explained:** [protocol.md](protocol.md), "What the hive checks before judging".

### `limits.line_bytes`
- **What it does:** The longest line a candidate may add. A candidate past it is refused (`line_too_long`).
- **Default:** `400`, from 1 to 1048576. No preset sets it.
- **How the bootstrap chooses it:** no rule: the architect's choice.
- **When to change it:** Raise it for files with long lines by nature (data tables, generated code).
- **What changing it risks:** Higher, long lines that hide what a change does; lower, honest lines refused as `line_too_long`.
- **Where it is explained:** [protocol.md](protocol.md), "What the hive checks before judging".

### `limits.commits`
- **What it does:** The most commits a candidate may add to the project's history. A candidate past it is refused (`too_many_commits`).
- **Default:** `50`, from 1 to 10000. No preset sets it.
- **How the bootstrap chooses it:** no rule: the architect's choice.
- **When to change it:** Rarely: raise it when members' honest work needs more commits than this.
- **What changing it risks:** Higher, more history to fetch and read for each candidate; lower, honest work refused as `too_many_commits`.
- **Where it is explained:** [protocol.md](protocol.md), "What the hive checks before judging".

### `limits.history_bytes`
- **What it does:** What a candidate's own commits may weigh together, as git packs them on the project's tip. A candidate past it is refused (`history_too_big`).
- **Default:** `33554432` (32 MiB), from 1 to 268435456. No preset sets it.
- **How the bootstrap chooses it:** no rule: the architect's choice.
- **When to change it:** Raise it when tasks bring large files of their own (a corpus, a dataset) within `limits.file_bytes`.
- **What changing it risks:** One fetch of a fork writes four times this at most, and a fork whose new branches weigh more is not read.
- **Where it is explained:** [protocol.md](protocol.md), "What the hive checks before judging" and "Whose forks are read".

### `limits.heads_per_fork`
- **What it does:** How many new branch tips of one fork the hive reads in a run. A fork with more is not read until it has fewer.
- **Default:** `30`, from 1 to 2000. No preset sets it.
- **How the bootstrap chooses it:** no rule: the architect's choice.
- **When to change it:** Rarely: raise it if members' forks hold many branches and some are not read.
- **What changing it risks:** A change of this limit makes the runs read again at once the forks they remember as costly.
- **Where it is explained:** [protocol.md](protocol.md), "Whose forks are read".

### `limits.judgements_per_sweep`
- **What it does:** How many candidates one run judges. The others wait for the next run, oldest deal first.
- **Default:** `20`, from 1 to 1000. No preset sets it.
- **How the bootstrap chooses it:** no rule: the architect's choice.
- **When to change it:** Raise it when candidates wait for a later run while the judging time is not used up (`hive.py due` says `judge-behind` with this limit); lower it to keep each run short, as when `judge-behind` says `limit=run`: verdicts come sooner in smaller runs.
- **What changing it risks:** Higher, longer runs (bounded by `limits.judging_seconds`); lower, candidates wait for a later run.
- **Where it is explained:** No doc section names it; [`hive/settings.json`](../hive/settings.json) describes it.

### `limits.discovery_seconds`
- **What it does:** How long a run spends beginning to read forks. Those it has not reached wait for the next run, at no cost to their members.
- **Default:** `900`, from 1 to 900. No preset sets it.
- **How the bootstrap chooses it:** no rule: the architect's choice.
- **When to change it:** Lower it only to shorten runs on a project with few forks; the most is the default.
- **What changing it risks:** Lower, forks not reached in a run wait for the next one.
- **Where it is explained:** [protocol.md](protocol.md), "Whose forks are read" and "Four jobs, each with one risk".

### `limits.judging_seconds`
- **What it does:** How long a run spends judging. No judgement is started that could end after it.
- **Default:** `14400`, from 240 to 14400, and `judge.timeout_seconds` (3600 when the file gives none) plus 60 at least: a time that cannot hold one judgement and what comes before it would judge nothing, so such a file does not load (the doctor's `settings` says so). No preset sets it.
- **How the bootstrap chooses it:** no rule: the architect's choice.
- **When to change it:** Lower it to keep runs short on a quick judge; the most is the default. Raise it again when `hive.py due` says `judge-behind` with this limit; at its most, make each judgement shorter instead (the judge's cases, `judge.timeout_seconds`).
- **What changing it risks:** Lower, judgements not started wait for the next run, which costs no member anything but time.
- **Where it is explained:** No doc section names it; [`hive/settings.json`](../hive/settings.json) describes it.

### `limits.queue`
- **What it does:** How many candidates a plan lists at most. A plan lists one candidate for a task at most.
- **Default:** `500`, from 1 to 10000. No preset sets it.
- **How the bootstrap chooses it:** no rule: the architect's choice.
- **When to change it:** Rarely: only a project with hundreds of candidates at once needs more.
- **What changing it risks:** Higher, larger plans to carry from job to job; lower, candidates beyond it wait for a later run.
- **Where it is explained:** No doc section names it; [`hive/settings.json`](../hive/settings.json) describes it.

## Deals

### `deal_hours`
- **What it does:** How long a member has to push its candidate once a task is dealt to it.
- **Default:** `3`, from 2 to 168 (a worker starts on a deal only with an hour left). Trial, invitation and open: `3`.
- **How the bootstrap chooses it:** The trial preset, `3`. After a trial with real bees, `bootstrap --state` proposes more (`PROPOSE deal_hours`) when the longest wait from a deal to its acceptance passed three quarters of it, or when, after five deals at least, more than a fifth ran out at their member's cost.
- **When to change it:** When deals ran close to their time, or many ran out. A deal that ran out may be a member who gave up, which more hours would not mend.
- **What changing it risks:** An older judge version retires once its last deal ends (`deal_hours`, then `grace_hours`), so longer deals keep older judges live longer.
- **Where it is explained:** [protocol.md](protocol.md), "How tasks are dealt"; [architect.md](architect.md), "The bootstrap"; [common-judge.md](common-judge.md), "Changing the judge while deals run".

### `grace_hours`
- **What it does:** How long after a deal's time the hive still waits before the deal runs out. The same grace follows a duty's time.
- **Default:** `1`, from 0 to 168. No preset sets it.
- **How the bootstrap chooses it:** no rule: the architect's choice.
- **When to change it:** Raise it where members' machines often run a little past the deal's time; keep it short otherwise.
- **What changing it risks:** It adds to the time an older judge version stays live after its last deal.
- **Where it is explained:** [protocol.md](protocol.md), "How tasks are dealt" and "Trusted accounts and their duties".

### `backoff_hours`
- **What it does:** The wait after a deal that ended without an accepted candidate. After a deal given back, left to run out or refused before the judge, it doubles at each one past the grace (`members.grace`), up to seven days; an acceptance clears it.
- **Default:** `2`, from 1 to 168, or `0` while the file names one account alone. Trial: `0`. Invitation: `2`. Open: `2`.
- **How the bootstrap chooses it:** The trial preset, `0`; `LATER` lines give `2` for invitation and open.
- **When to change it:** Set it back to an hour or more before a second account is named in `members.only`.
- **What changing it risks:** A file that names a second account with `0` does not load.
- **Where it is explained:** [protocol.md](protocol.md), "How tasks are dealt" and "A project's files".

### `duty_hours`
- **What it does:** How long a trusted account has to do a duty once it is dealt; the project's grace follows.
- **Default:** `2`, from 1 to 24. No preset sets it.
- **How the bootstrap chooses it:** no rule; the doctor leaves it out of its `DECIDE` lines while the project trusts no account.
- **When to change it:** Raise it when trusted accounts' cuts often run out; lower it to deal the next duty sooner.
- **What changing it risks:** A duty whose time and grace pass, its account's fork read whole, ends `expired` at its account's cost.
- **Where it is explained:** [protocol.md](protocol.md), "Trusted accounts and their duties".

## The judge

Every kind of judge reads `judge.kind`, `judge.metrics`, `judge.confirm`, `judge.require`, `judge.timeout_seconds`
and `judge.retire`. The settings list gives `judge.repetitions`, `judge.options`, `judge.options_task` and
`judge.recheck` as the common judge's, and a reference project names no `judge.history`. The `judge` block, `judge.retire` aside, is
part of the judge's version: a change of it lands for new deals, and live deals keep the version they were dealt
under ([common-judge.md](common-judge.md), "Changing the judge while deals run").

### `judge.kind`
- **What it does:** How a candidate is found right: `common`, `reference`, `relay` or `proof`.
- **Default:** `common`. No preset sets it.
- **How the bootstrap chooses it:** The judge chosen (`--judge`), among those the kind of project takes (`SETTING judge.kind`).
- **When to change it:** Only with a change of the judge itself, reviewed as one (a new kind means new files and a new image).
- **What changing it risks:** A kind the hive does not hold stops the file from loading.
- **Where it is explained:** [architect.md](architect.md), "2. A judge"; `.claude/skills/bee-architect/`, "2. Choosing a judge".

### `judge.metrics`
- **What it does:** The judge's figures the hive keeps on a verdict's line. A goal, a requirement, a proof or a waiver can only name one of these.
- **Default:** `[]`. No preset sets it.
- **How the bootstrap chooses it:** no rule; the architect's guide writes the figures the project keeps.
- **When to change it:** When the plug-in gives a new figure the project wants to keep: bring the plug-in to the hive's branch first.
- **What changing it risks:** Settings that name a figure the plug-in at the hive's tip does not make yet have deals refused for a figure the judge never gives. Of a relay project the hive also keeps, listed or not, the four figures its next judgements are given back ([relay-judge.md](relay-judge.md), "The tip's recorded total").
- **Where it is explained:** [common-judge.md](common-judge.md), "Exact figures" and "Changing the judge while deals run"; [reference-judge.md](reference-judge.md), "For the base".

### `judge.confirm`
- **What it does:** The judge's proofs the project takes: kept figures named `sure_<measure>`. Every goal on a figure must hold one of them.
- **Default:** `[]`: the project's goals are of the kind « correct » only. No preset sets it.
- **How the bootstrap chooses it:** no rule; the architect's guide writes the proofs a goal holds.
- **When to change it:** When a goal on a new figure needs its proof named here, with the judge that keeps it.
- **What changing it risks:** A candidate whose proof is missing or short is refused `not_proven`, at no wait.
- **Where it is explained:** [protocol.md](protocol.md), "A project's files" and "What the hive checks before judging".

### `judge.require`
- **What it does:** What the project requires of every contribution, whatever its task: conditions on kept figures. They can only refuse.
- **Default:** `[]`. No preset sets it.
- **How the bootstrap chooses it:** no rule; the architect's guide writes what every candidate must meet.
- **When to change it:** When a case is done: a requirement (its `worse_` at `max` 0) keeps it from going back.
- **What changing it risks:** The gate then holds each new task's goal to it, and the doctor's `goals-require` names published tasks that no longer meet it.
- **Where it is explained:** [cutter.md](cutter.md), "The gate" and "The backlog and the charter"; [protocol.md](protocol.md), "Guardians".

### `judge.recheck`
- **What it does:** For the common judge: the `worse_` figures for which a candidate is judged once more before it is refused. When they alone would refuse it, its goal and proof met, it is judged a second time, whole, and that answer stands.
- **Default:** `[]`, by leaving the key out: every candidate is judged once. Writing it, even as `[]`, makes a new judge version for nothing. No preset sets it.
- **How the bootstrap chooses it:** no rule: the architect's choice.
- **When to change it:** When the project holds candidates to a figure measured against a clock (a speed, a memory peak), and refusals name that figure alone. Name it here as `judge.require` does. It answers chance alone: of no use for an exact figure, which comes out the same, nor against a slowdown that comes from the machine's processor.
- **What changing it risks:** A small slowdown that is real passes a little more often, such a candidate takes the time of two judgements, and a run begins its last candidates earlier (it keeps the time of two). The file loads only where `limits.judging_seconds` holds two (twice `judge.timeout_seconds`, and 60), and only under a hive that knows the key: move the pin first.
- **Where it is explained:** [common-judge.md](common-judge.md), "A measure that refuses alone".

### `judge.timeout_seconds`
- **What it does:** The longest one judgement may take. Every kind of judge, the common one included, is given it less the 120 s the hive keeps for its own copies and checks (`--budget`): 600 gives the judge 480 s of its own, 120 would give it none.
- **Default:** `3600`, from 180 to 3600 (the judge's 60 s at least, beside the hive's 120), and 60 s under `limits.judging_seconds` at most. No preset sets it.
- **How the bootstrap chooses it:** `hive.py measure` proposes twice (`--factor`) the longest judgement on the architect's machine, with the hive's 120 s added, for every kind; for a reference, relay or proof judge, no less than the manifest's worst case with that margin. A value well above what it proposes is no fault; one below is.
- **When to change it:** After `hive.py measure`, and again when the tip has moved far or refusals show a judgement near its time.
- **What changing it risks:** A judgement that runs out of time fails; three such failures on a deal's candidates refuse it (`judge_failed`), a refusal before the judge with a grace of one, whatever `members.grace`: two hours, then doubled from the second within seven days. When the judge runs out of time on the tip against itself too, the run says « the judge fails on the project's own tip » and judges nothing until the time is raised.
- **Where it is explained:** [hosting.md](hosting.md), "Measuring a project"; `.claude/skills/bee-architect/`, "5. Measuring: the step and the bounds"; [reference-judge.md](reference-judge.md), "One judgement".

### `judge.retire`
- **What it does:** The judge versions the project retires because they let wrong work through. A live deal under one of them is judged by the current judge, and a refusal costs its member nothing (`judge_changed`).
- **Default:** `{}`, sixteen versions at most. No preset sets it.
- **How the bootstrap chooses it:** no rule: the architect's choice.
- **When to change it:** When an older judge lets wrong work through (a hole closed), or a newer pin fixes the hive's sandbox. When the hive advises against the pin you leave, `hive.py due` and the doctor write the entry out: it goes in with the new pin, in the same change. Take the entry out once the version has no live deal.
- **What changing it risks:** It changes the rule a member worked under: keep it rare and explicit.
- **Where it is explained:** [common-judge.md](common-judge.md), "Changing the judge while deals run"; [architect.md](architect.md), "9. Your regular work".

### `judge.repetitions`
- **What it does:** For the common judge: how many times each measure is taken.
- **Default:** `10`, from 1 to 1000. No preset sets it.
- **How the bootstrap chooses it:** no rule; the doctor's `DECIDE` lines say it for a common judge.
- **When to change it:** A project whose only proofs are exact figures may set `1`.
- **What changing it risks:** Below 6, the timed figures never pass the sign test, so their `sure_` never reaches 1.
- **Where it is explained:** [common-judge.md](common-judge.md), "Exact figures"; [hosting.md](hosting.md), "Checking a project".

### `judge.options`
- **What it does:** For the common judge: options handed to the project's own plug-in. A task may add its own.
- **Default:** `{}`. No preset sets it.
- **How the bootstrap chooses it:** no rule: the architect's choice.
- **When to change it:** When the plug-in's options change for every task; a task's own options go on the task.
- **What changing it risks:** The judge's image is made once, for these options: a plug-in's `PACKAGES` must not depend on a task's options.
- **Where it is explained:** [common-judge.md](common-judge.md), "Exact figures" ("The plugin's options when no task is judged").

### `judge.options_task`
- **What it does:** For the common judge: the task whose options the plug-in is given when the hive judges no task's candidate (the judge's image, `hive.py measure`).
- **Default:** `null`: the tasks file's first task not closed, or its first task when all are closed. No preset sets it.
- **How the bootstrap chooses it:** no rule: the architect's choice.
- **When to change it:** When the first open task's options are not the ones the image or `hive.py measure` should be made for.
- **What changing it risks:** A value that names no task of the tasks file stops the file from loading.
- **Where it is explained:** [common-judge.md](common-judge.md), "Exact figures" ("The plugin's options when no task is judged").

### `judge.history`
- **What it does:** Commits of the project's own history its judge reads by id, such as a corpus as the project had it. The hive puts them in the base's repository before the judge runs.
- **Default:** `[]`, sixteen full commit ids at most. No preset sets it.
- **How the bootstrap chooses it:** no rule: the architect's choice.
- **When to change it:** When the judge reads a commit of the project's past (a corpus as it stood) and that commit must be in the base's repository.
- **What changing it risks:** A commit listed that the repository no longer holds stops the judging; each listed commit is fetched for every judgement. A `reference`, `relay` or `tests` project names none: its judge judges nothing then, and says so.
- **Where it is explained:** [common-judge.md](common-judge.md), "A project's plugin" ("Declared history"); [reference-judge.md](reference-judge.md), "One judgement".

## The cutter

What the project's cutter keeps to. The cutter's gate (`hive.py cut-check`) holds them; no run reads them but
`cutter.open`.

### `cutter.floors`
- **What it does:** The least a task's goal may ask of a figure, for the figures the project names. The gate refuses a new task that asks less, and the deterministic cutter never cuts a stuck task again under it.
- **Default:** `{}`: no floor. No preset sets it.
- **How the bootstrap chooses it:** `hive.py measure` proposes one for each gain without a floor: twice the largest gain the judge measured between the tip and itself, rounded up to a ten-thousandth, for a measured figure; the least gain for one byte less than the tip's total, for an exact figure; none for a counted figure.
- **When to change it:** Once probes have measured what ideas give, or when the tip has moved far.
- **What changing it risks:** Too low, tasks ask gains within the noise; too high, the work runs out.
- **Where it is explained:** [architect.md](architect.md), "3. An open goal"; `.claude/skills/bee-architect/`, "5. Measuring: the step and the bounds"; [cutter.md](cutter.md), "The gate".

### `cutter.changes`
- **What it does:** The most task lines one cut adds or closes. The gate refuses a larger cut.
- **Default:** `10`, from 1 to 500. No preset sets it.
- **How the bootstrap chooses it:** no rule: the architect's choice.
- **When to change it:** Raise it to let one cut add many tasks at once (the first plan of a large port); lower it to review cuts in smaller pieces.
- **What changing it risks:** Higher, larger cuts to read and more tasks published at once; lower, a backlog refilled over more cycles.
- **Where it is explained:** [cutter.md](cutter.md), "The gate" and "How many tasks".

### `cutter.open`
- **What it does:** How many open tasks the project's cutter aims at. A run reads it: with fewer tasks left than this, a cut duty is dealt as soon as none is live.
- **Default:** `10`, from 1 to 1000. No preset sets it.
- **How the bootstrap chooses it:** `6` for a project of kind optimise (squeezeBee) or build (blackboxBee); a start, not a rule.
- **When to change it:** Raise it when members wait for tasks; lower it when tasks wait for members, so that the plan's later lines are cut with what the first ones taught. A pace that changes is met by `cutter.open_more`, since a fixed number fits one pace only.
- **What changing it risks:** Set higher, the doctor's `backlog-dry` and a run's early cut duty come sooner, since both compare the tasks left with it.
- **Where it is explained:** [cutter.md](cutter.md), "How many tasks"; [protocol.md](protocol.md), "Trusted accounts and their duties".

### `cutter.open_more`
- **What it does:** How many more open tasks than `cutter.open` the cutter may aim at, as the project's pace asks. The aim runs from `cutter.open` to `cutter.open` plus this.
- **Default:** `0`: the aim is `cutter.open`. From 0 to 1000. No preset sets it.
- **How the bootstrap chooses it:** no rule: the architect's choice.
- **When to change it:** When the forecast suggests `raise_open_more`: the pace asks for more open tasks than `cutter.open` plus `cutter.open_more`.
- **What changing it risks:** It is a hard ceiling, so a pace read wrong cannot flood the project; with few members the pace is noisy.
- **Where it is explained:** [cutter.md](cutter.md), "How many tasks" and "The forecast".

### `cutter.context_chars`
- **What it does:** The longest context a new task may carry. The gate refuses a longer one.
- **Default:** `2000`, from 100 to 20000. No preset sets it.
- **How the bootstrap chooses it:** no rule: the architect's choice.
- **When to change it:** Raise it when tasks need longer explanations than this; most do not.
- **What changing it risks:** Higher, longer contexts for workers to read and the cutter to write; lower, a context cut short refused by the gate.
- **Where it is explained:** [cutter.md](cutter.md), "The gate".

### `cutter.plan_complete`
- **What it does:** The architect's word that the backlog holds every line still planned. `hive.py due` and the doctor then say a backlog running low as a NOTE, and a project with nothing left as complete; a cut that its last lines can still fill stays due.
- **Default:** `false`. No preset sets it.
- **How the bootstrap chooses it:** no rule: the architect's choice.
- **When to change it:** For a small project, or one nearly finished, whose last lines are written, once its work was measured on its real use ([practices.md](practices.md), "Before a project is called finished"); `false` again to plan more.
- **What changing it risks:** A run at a pin from before this key refuses the whole file: pin a hive that knows it first.
- **Where it is explained:** [cutter.md](cutter.md), "The backlog and the charter"; [hosting.md](hosting.md), "Checking a project" (`plan-complete`).

## Trust

### `trusted.accounts`
- **What it does:** The accounts the project trusts with a role, by account number, each with its roles. `cut`, the project's cutting, is the one role there is.
- **Default:** `[]`: no duty is dealt. 32 accounts at most. No preset sets it.
- **How the bootstrap chooses it:** no rule: the architect's choice.
- **When to change it:** When the forecast suggests `no_cut_duty`: no account is dealt cut duties, so the backlog is published only by hand.
- **What changing it risks:** An account it also bans by number stops the file from loading; one banned by a login is read for nothing.
- **Where it is explained:** [protocol.md](protocol.md), "Trusted accounts and their duties"; [cutter.md](cutter.md), "Where the cutter runs".

### `trusted.cut_hours`
- **What it does:** The least time between two cut duties while the project has the open tasks its cutter aims at. With `cutter.open_more`, it is also the horizon the cutter's aim is measured over.
- **Default:** `6`, from 1 to 168. No preset sets it.
- **How the bootstrap chooses it:** no rule; the doctor leaves it out of its `DECIDE` lines while the project trusts no account and has no `cutter.open_more`.
- **When to change it:** A project that trusts no account and cuts by hand sets it to its own pace of cutting.
- **What changing it risks:** A trusted account that answers `nothing` can hold the project's cuts off this long, so a longer time lets it hold them off longer.
- **Where it is explained:** [protocol.md](protocol.md), "Trusted accounts and their duties"; [cutter.md](cutter.md), "How many tasks".

### `trusted.window_days`
- **What it does:** Over how many days the duties an account was dealt are counted. The least loaded account that asks is dealt first, then a draw decides.
- **Default:** `7`, from 1 to 365. No preset sets it.
- **How the bootstrap chooses it:** no rule; the doctor leaves it out of its `DECIDE` lines while the project trusts no account.
- **When to change it:** Rarely: lengthen it to spread duties evenly among several trusted accounts over a longer time.
- **What changing it risks:** Longer, an account's past duties weigh longer; shorter, the load is measured over a shorter time.
- **Where it is explained:** [protocol.md](protocol.md), "Trusted accounts and their duties".

### `guardians.accounts`
- **What it does:** The accounts the project trusts to admit a commit the judge refused for a figure the project lets them waive. A guardian decides alone and at once, in public, on one named commit.
- **Default:** `null`: the project takes no ruling. No preset names guardians.
- **How the bootstrap chooses it:** no rule; the architect's guide names guardians where the judge gives a figure they may waive.
- **When to change it:** When the project opens by invitation and its judge gives such a figure (`suspects`, for one).
- **What changing it risks:** A guardian is honest and may be wrong; an account it also bans by number stops the file from loading.
- **Where it is explained:** [guardians.md](guardians.md); [protocol.md](protocol.md), "Guardians".

### `guardians.waive`
- **What it does:** The figures a guardian may waive for one commit, and how far. Each is a figure the project keeps and requires with a single `max`, and its bound is that `max` at least.
- **Default:** `null`: given together with `guardians.accounts`, or not at all. No preset sets it.
- **How the bootstrap chooses it:** no rule: the architect's choice.
- **When to change it:** When a guardian must be able to admit work that misses a bound for a reason the judge cannot see (a measure's noise on one machine).
- **What changing it risks:** A figure not required by a single `max`, or a bound below that `max`, stops the file from loading.
- **Where it is explained:** [protocol.md](protocol.md), "Guardians".

## Models

### `models`
- **What it does:** The model identifiers the project keeps statistics for. The feed carries the list; a bee that declares another is counted as undeclared.
- **Default:** `[]`, 64 identifiers at most. No preset sets it.
- **How the bootstrap chooses it:** no rule: the architect's choice.
- **When to change it:** When the architect invites bees: add their models, each named as its maker does, in lower case, dots kept.
- **What changing it risks:** A model the list does not hold is counted as undeclared.
- **Where it is explained:** [architect.md](architect.md), "Three levels of trust" ("The models your bees declare"); `.claude/skills/bee-architect/`, "8. Inviting, or opening to any account".

## Needs

### `needs`
- **What it does:** What a worker's machine needs for the project: programs of the system, files and documents held to their fingerprints, resources. A worker's tool checks them before it asks for a task and before it starts one.
- **Default:** `[]`: a worker's machine is not checked before an ask. Ten entries at most. No preset sets it.
- **How the bootstrap chooses it:** no rule: the architect's choice.
- **When to change it:** When the project's work needs a program, a file or a resource a worker's machine may lack.
- **What changing it risks:** Any change gives another digest: a worker given the old one stops (`NEEDS-UNACCEPTED`) until its user has read the change.
- **Where it is explained:** [protocol.md](protocol.md), "What a worker's machine needs"; [hosting.md](hosting.md), "What a project holds", item 7.

## The controller's orders: `hive/controller.json`

The project's standing orders for its controller ([controller.md](controller.md), "The standing orders"), on the
published branch, changed by a pull request the person merges. A key the file does not name takes its default; a file
the controller does not take stops it (`CANNOT orders`), and the doctor says so (`controller`).

### `publish`
- **What it does:** lets the controller publish an accepted commit whose private check passed, and merge its pull request between runs.
- **Default:** `yes`.
- **How the bootstrap chooses it:** `yes` when it first writes the orders, said back to the person as what the controller will do alone (the architect's guide, section 11, step 3; the founder's decision of 20 December 2026); `no` where the person asks to read each publication first. Nothing is published before the private check's self-test held: the tick runs no check it has not proven. The bootstrap always names the key.
- **When to change it:** `no`, by a pull request you merge, to stop publications while you look at something, or to read each one yourself; `yes` again the same way. Publishing alone is one of the three acts that stay yours.
- **What changing it risks:** with `no`, the tick runs no private check and nothing is published: accepted work waits (due's `accept` item and `publish.sh` say so, naming the pull request that sets `yes`), and the backlog may run dry while it waits. `controller.sh release` is no way round it: it is for a commit a check failed or the reviewer held, which you read. With `yes`, work its check and its reviewer passed reaches the published branch with no person reading it first. Once a change of this key is merged, the next tick wakes the acceptances it held by itself.
- **Where it is explained:** [controller.md](controller.md), "What the session does for each item" (`accept`, `publish`, `sync`).

### `revert`
- **What it does:** when the private check fails on the one acceptance pending, lets the controller open its revert, which you merge.
- **Default:** `yes`.
- **How the bootstrap chooses it:** `yes`; the revert is a pull request you merge, so nothing lands without you.
- **When to change it:** `no` to be told of a failed check and to revert by hand.
- **What changing it risks:** little: with `yes` a revert pull request may wait for you; with `no` the failure is only told.
- **Where it is explained:** [controller.md](controller.md), "The revert".

### `cut`
- **What it does:** lets the controller run the cutter when the backlog runs low or a task is stuck, and merge the cut's pull request after the gate.
- **Default:** `yes`.
- **How the bootstrap chooses it:** `yes` once the charter is written; `no` where the charter asks a person to read each cut.
- **When to change it:** `no` to write and publish every task yourself.
- **What changing it risks:** with `no`, the project stops when its tasks run out, until you cut.
- **Where it is explained:** [cutter.md](cutter.md), "Where the cutter runs".

### `recut_released`
- **What it does:** a task every member gave back: `ask`, you decide; `yes`, the cutter decides by its guide (one account's give-backs it only reports).
- **Default:** `ask`.
- **How the bootstrap chooses it:** `ask` while the project has few members; `yes` once several accounts work on it.
- **When to change it:** `yes` when such tasks come often and the cutter's reading of them has proved right.
- **What changing it risks:** a task cut again on weak evidence.
- **Where it is explained:** [cutter.md](cutter.md), "Deals given back".

### `records_cross`
- **What it does:** at each cut, the tasks the charter's rule gives for the cases an accepted result beats.
- **Default:** `yes`.
- **How the bootstrap chooses it:** `yes` for a records judge whose charter states such a rule; `no` otherwise.
- **When to change it:** `no` when you cut those tasks yourself.
- **What changing it risks:** with `no`, results that beat other cases stay unused until you cut.
- **Where it is explained:** [cutter.md](cutter.md), "A result that beats other cases".

### `regressions`
- **What it does:** at each cut, a task for each acceptance an older judge let through that the current one finds worse.
- **Default:** `yes`.
- **How the bootstrap chooses it:** `yes`.
- **When to change it:** `no` when you handle a change of judge by hand.
- **What changing it risks:** with `no`, such acceptances stay as they are until you act.
- **Where it is explained:** [architect.md](architect.md), section 9 (changing the judge).

### `pin`
- **What it does:** a newer hive: `ask`, the pin reader's reading is told to you; `yes`, a safe advised pin is also told as ready to take, with the lines its pull request moves: you open and merge it.
- **Default:** `ask`.
- **How the bootstrap chooses it:** `ask`: a new pin is a change of the judge.
- **When to change it:** `yes` to be told when an advised pin is safe to take, with its lines.
- **What changing it risks:** none by itself: the pull request and its merge stay yours.
- **Where it is explained:** [controller.md](controller.md), "The roles" (the pin reader).

### `measure`
- **What it does:** `ask`, the controller proposes a new measure of the tip every ten acceptances; `no`, it says nothing.
- **Default:** `ask`.
- **How the bootstrap chooses it:** `ask`.
- **When to change it:** `no` for a project whose step and bounds no longer move.
- **What changing it risks:** with `no`, goals may ask gains the tip has outgrown or not reached.
- **Where it is explained:** [architect.md](architect.md), "5. The step and the bounds".

### `alarm_hours`
- **What it does:** the watchdog's bound, on GitHub: an item due longer opens the issue « Hive: action due ».
- **Default:** `6`, from 1 to 168.
- **How the bootstrap chooses it:** `6`, how long an item may wait unseen for most projects: what waited the night is told in the morning, and a pace of 5 minutes has some seventy ticks to handle it first.
- **When to change it:** lower to hear sooner of a stopped controller; higher to be told less often.
- **What changing it risks:** too low, notices for items the controller was about to handle; too high, a stopped controller noticed late.
- **Where it is explained:** [hosting.md](hosting.md), "The watchdog: one issue, kept by the hour".

### `report`
- **What it does:** `daily`, one short report a day; `off`, none. What is yours is told at once either way.
- **Default:** `daily`.
- **How the bootstrap chooses it:** `daily`.
- **When to change it:** `off` once you follow the project another way.
- **What changing it risks:** with `off`, you see less of what the controller did.
- **Where it is explained:** [controller.md](controller.md), "What the session does for each item" (`report`).

### `paused`
- **What it does:** `yes`: the tick reads nothing more and wakes no one.
- **Default:** `no`.
- **How the bootstrap chooses it:** `no`.
- **When to change it:** `yes` while you mend something, or stop for a while.
- **What changing it risks:** nothing is published or cut while it holds; the watchdog still says what stays due.
- **Where it is explained:** [controller.md](controller.md), "The standing orders".

## The machine's config: `~/.hive/controller/<owner>__<name>.conf`

On the architect's machine, outside the repository, changed with `controller.sh install <owner/name> <key>=<value>`
under cron (one yes: the change and the scheduler's entry that carries it), or `controller.sh set <owner/name>
<key>=<value>` (which prints the scheduler's new line for you to install: until then the scheduled tick refuses). Under
cron, `controller.sh install` writes the first one on your yes, of values the bootstrap has checked on the machine;
off cron no command writes a first config yet ([controller.md](controller.md), "The machine's config").

| Key | What it does | Default, and how the bootstrap chooses it | When to change it, and what it risks |
| --- | --- | --- | --- |
| `project` | The project, `owner/name` | The project; never changed | — |
| `account` | The GitHub login that publishes | The account `gh` answers as | Another publisher: the tick refuses until gh answers as it |
| `gh` | The whole path of `gh` | `command -v gh` | gh moved or reinstalled |
| `gh_config_dir` | gh's config folder for a second account | None; set where the publisher is not gh's default account | A wrong folder: the tick refuses (`CANNOT account`) |
| `git_home` | A HOME holding that account's git credentials | None | Where pushes must use that account's credentials |
| `docker_cpus`, `docker_memory` | The container's bounds | Asked: 2 and 2g proposed; 1500m at least | Lower on a busy machine: slower ticks; too low, out of memory |
| `docker_max_containers` | The most containers the machine runs | Asked: 3 proposed | Too low: ticks wait (`WAIT docker`); too high: a slow machine |
| `pace_minutes` | How often the tick runs | 5 (20 or more with `mode=ai-scheduler`, where each tick is an AI session) | Faster: more questions and wakes; slower: items wait longer |
| `mode` | `os-scheduler` or `ai-scheduler` | The cheapest the machine offers (a headless AI: the first) | — |
| `session` | Who takes the session's items: `ai`, the headless AI, or `code`, the hive's script, with no model called (docs/controller.md, "The session in plain code"; `os-scheduler` alone) | `ai`, where the config names none | `code` calls the `ai` for the roles alone; tried on fixtures only, on no real project yet |
| `ai` | The headless AI's command: Claude Code's, whatever AI the architect works with (`controller.sh set` refuses one that does not run as `claude -p`; Codex's with `ai_kind=codex`, not offered yet) | `claude`, where the config names none (a first config names none); where `ai=<name>` is given to `controller.sh install` or `set`, they keep the whole path they find | Another AI's command line; nothing on a command line chooses another |
| `ai_kind` | Which AI's command line the roles run with: `claude`, or `codex` (docs/controller.md, "The roles under Codex") | `claude`, where the config names none | `codex` is not offered yet: the tick refuses it; it needs `ai`, Codex's command, and `session=code` |
| `model_routine`, `model_cutter`, `model_reviewer` | The session's and the roles' models | Proposed from the work: a strong model for the reviewer and the pin reader; for the cutter, one that writes a task a stranger's AI can do | A weaker model costs less, reads less well and cuts less well |
| `hive_clone` | No longer read: a config that names it is refused (the clone is `~/.hive/controller/hive`, the one the session's rules name) | — | Never: take the line out, then `controller.sh digest` |
| `tick_timeout` | The tick's time, 10 to 3600 seconds | 900 | Longer for a large project; a tick past it is killed |
| `private_check` | The private check's command | Written and tested in section 11, step 4 | Without it, every acceptance is told to you |
| `machine_id` | This machine's id | Drawn once; never changed | — |
| `daily_hour` | The local hour of the day's items | 6 | Any hour you like the report |

## A second account for the controller (advanced)

Not a default, and the bootstrap never asks for it. The controller is the architect's own: it runs with their account,
which may merge anything GitHub lets it. Against text that steers the controller's AI (a candidate, a note, a pull
request read as an instruction), the barrier is the hive's own: its merging scripts refuse every pull request that
changes `.github/`, `hive/project.json` or `hive/controller.json`, and the controller's session may run those scripts and
nothing of the kind of its own ([controller.md](controller.md), "Who merges what"). An architect who wants GitHub itself
to hold that line as well may add one of these:

- **A second account for the controller**: a collaborator of the repository with write rights alone, signed in to
  `gh` in a folder of its own (the config's `gh_config_dir` and `account`; its git credentials in `git_home`). With a
  ruleset that lets no one but the architect merge the paths above, the controller then cannot merge them, whatever it
  is told. What it costs: a second GitHub account to keep, and its sign-in on the machine.
- **A ruleset that asks another login's review** of the pull requests that change those paths, on the published branch
  and on the hive's: a merge of them then waits for a person other than the controller's account. What it costs: the
  architect reviews each such pull request themselves, which they do anyway.
