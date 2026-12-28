#!/usr/bin/env python3
"""The public page of one hive project, made from its state folder (docs/protocol.md, "The ledger and the feed").

    python3 tools/hive/page.py --state <the project's state: a clone of its branch hive-state> --out <folder>
                               [--title "..."] [--repo-url https://github.com/owner/name]
                               [--tasks <the project's hive/tasks.jsonl>] [--project <its hive/project.json>]
                               [--backlog <its hive/backlog.jsonl>] [--heads <what git ls-remote --heads printed of it>]
                               [--join | --join-url https://github.com/...]
                               [--site-url https://owner.github.io/site/project] [--now 2026-11-13T00:00:00Z]

It reads ledger.jsonl, feed.json and stats.json and writes static files that a GitHub Pages site or a README can
show. The hive deals each open task to one member at a time; the page shows how the tasks stand, what the judge
accepted, and how many dealt candidates wait for the judge (from the feed's deals):

  index.html              one page: what this is; progress beside how to take part; the latest accepted
                          contribution; this week, the recent integrations, the members; then, folded for the curious
                          and for the architect, the tasks that need attention and the map of the tasks (with --tasks:
                          the hive's tally, the tree of cuts and what each task needs), the project's forecast (with
                          --tasks and --project: hive.forecast, as `hive.py forecast` prints it), what was refused (and,
                          for the candidates refused for a figure, what the judge measured), the models, the parts of
                          the project that asks preferred and what the hive did, three measures; how to take part again
  wins/<commit>.svg       a card for every integration, named by the integrated commit's 40-hex id: the task, the
                          member, the date and one figure beyond the judge's noise: the one the task asked for when
                          --tasks says which and the report holds it so, else the largest gain beyond the noise;
                          with --project, only a measure whose proof the project takes (judge.confirm) leads
  wins/<commit>.html      the permanent page of that integration, where its card leads: everything the judge
                          measured, how to check it without trusting the page, the card and how to show it
  members/<id>.svg        a card for each member with at least one integration, named by the account's numeric id
  members/<id>-badge.svg  the same member's badge
  badge.svg               the project's badge
  summary.json            the same figures, for other tools

The rules the page follows, each stated where it is applied:

  - Nobody is ranked. Every member with an accepted contribution is listed, by login, with the number of its
    accepted contributions. What was refused is counted for the project, and for a model once MODEL_MEMBERS_MIN
    accounts stand behind it; the page adds it up for no person, in any file (collect(), model_rows()). It hides
    nothing either: the ledger is public and names the member of every answer, and with a handful of members the
    project's totals say much of each. The page says so. What the judge measured of a candidate refused for a
    figure, and what the hive did with the part of the project an ask preferred, are listed line by line, with
    the task and the date and no member: the page has no history of a member's deals, and makes none. A line that
    would say, beside a task a member is named for, where that member stood before its last deal was accepted is
    counted and not listed (UNLISTED).
  - No direction is stated that the judge did not state: a figure and a noise flag that point opposite ways are
    printed without « better » or « worse » (direction()).
  - Each answer of the ledger is read once, and no line dated after the instant the page is made for (once(),
    collect()): the counts, the cards and the badges agree, and the latest contribution is never from the future.
  - What the hive's own side ended is not listed as a refusal of a candidate (HIVE_SIDE), and « judge runs » counts
    every run of the judge the ledger holds a line for (judge_runs()).
  - A login is set in a fixed-width face wherever it credits someone, and the page of a contribution gives the
    account's number beside it (render_win(), story(), member_cell()).
  - The page says what the ledger says, and no more. The ledger records that the hive integrated a commit, on the
    date of its line, for an account's number, under the login that account had then. The page does not ask GitHub
    who holds that login today, does not check again that the commit is still in the project's history, and gives
    the ledger's date: for a push that a later run recorded, that run's. The page of a contribution says so.

Trust: the ledger holds strings that strangers chose (logins, model identifiers), within patterns the hive checks.
This file trusts none of that. A file of the state is read only if it is a plain file under its own name: no link
is followed there, no pipe or device is waited on or read, and neither a line nor a file is read further than a
fixed size (plain_file, lines_of, read_json). Every value read is checked again against its pattern, and dropped or
replaced when it does not match. Everything placed in HTML or SVG goes through one builder that
escapes it; a link is built from a checked login, a 40-hex commit id or an address given on the command line and
checked, or leads to a file of the site by a name this tool gave it, and comes from nothing else; a file's name is
one of three constants, or an account's number or a 40-hex commit id under members/ or wins/. write() checks its
whole plan against the output folder before it writes anything, follows no link there, and gives no file its name
before every file is written whole. The page has no script, loads nothing, and names a member only for a line the
ledger records as accepted.

Standard library only. The figures come from the ledger; stats.json is only compared with them.
"""

import argparse
import contextlib
import datetime as dt
import html
import json
import math
import os
import re
import stat
import sys
import tempfile
import unicodedata
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hive  # noqa: E402  (REASONS, now, safe_text: the hive's own words and clock)

# The patterns, written again here on purpose: this file does not rely on what wrote the ledger.
LOGIN = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?\Z")
TASK_ID = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*-[0-9]{4}\Z")
MODEL = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,39}\Z")
MARK = re.compile(r"[0-9a-f]{16}\Z")  # a hash of a login, in the feed's deals; never shown
SHA = re.compile(r"[0-9a-f]{40}\Z")
RUN = re.compile(r"[0-9a-f]{32}\Z")  # a run's key, in the ledger's lines; never shown
ISO = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z\Z")
PROJECT = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*\Z")
REPO_URL = re.compile(r"https://github\.com/[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?/[A-Za-z0-9._-]{1,100}\Z")
JOIN_URL = re.compile(r"https://github\.com/[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?(?:/[A-Za-z0-9._-]{1,100}){1,12}\Z")
# The site's own address, for the one text that needs it whole (the Markdown that embeds a card elsewhere): https, a
# plain lower-case host, plain path segments; no user, port, query or fragment, and nothing Markdown or HTML reads as
# its own. It is shown as text and never made a link: the pages link to their own files by relative addresses.
SITE_URL = re.compile(r"https://[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?){1,8}(?:/[A-Za-z0-9._~-]{1,100}){0,8}\Z")
SITE_URL_MAX = 300
CARD_NAME = re.compile(r"members/[1-9][0-9]{0,18}\.svg\Z")
BADGE_NAME = re.compile(r"members/[1-9][0-9]{0,18}-badge\.svg\Z")
WIN_NAME = re.compile(r"wins/[0-9a-f]{40}\.svg\Z")
WIN_PAGE_NAME = re.compile(r"wins/[0-9a-f]{40}\.html\Z")
METRIC = re.compile(r"[A-Za-z0-9_]{1,60}\Z")  # the <name> of a report's gain_<name> and sure_<name>
FIXED_NAMES = ("index.html", "badge.svg", "summary.json")
NAMES = (CARD_NAME, BADGE_NAME, WIN_NAME, WIN_PAGE_NAME)  # with FIXED_NAMES, every name this tool writes a file under
DEFAULT_JOIN_URL = hive.HIVE_DOCS + "docs/join.md"  # in this hive's own texts (tools/hive/address)
ID_MAX = 2 ** 63 - 1  # an account's numeric id: a whole number in this range, never a string
TASK_ID_MAX, PROJECT_MAX, LINE_MAX = 64, hive.ID_CHARS, 1_000_000  # (a project's id: as long as the hive's health prints one)
STATUSES = ("done", "dealt", "open", "closed")  # the bar's order
STATUS_WORDS = {"done": "done", "dealt": "being worked on", "open": "open", "closed": "closed"}
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
WEEK = dt.timedelta(days=7)
YEARS = (2000, 2999)  # an instant outside these years is not one
MODELS_SHOWN, RECENT_SHOWN = 30, 30  # rows of two of index.html's tables; the members' list and the cards are not capped
RECENT_LISTED = 10  # of the recent integrations, those index.html lists unfolded; the others of RECENT_SHOWN are folded below them
# How many candidates of a model were judged, next to how many were accepted, says how many were refused. With few
# members behind a model, that is a figure about them: the page of an accepted contribution names its member and the
# model it declared. So a model's judged count and its rate are shown once this many accounts stand behind them.
MODEL_MEMBERS_MIN = 5
GAIN_MAX = 10  # a gain is a fraction: 10 is 1000 %, and nothing above is shown
MEASURES_MAX = 40  # rows of « what the judge measured » kept for one integration
COUNT_MAX = 10 ** 16 - 1  # a count in a report (outputs compared, files, lines): sixteen digits, as the hive reads them
# The kinds of an « error » line (hive.Ledger.marks()), and those that say the judge was started (judge_runs()).
ERROR_KINDS, JUDGE_RAN = ("judge", "push", "hive", "none"), ("judge", "push", "none")
# The answers that are the hive's or the project's doing, not the candidate's (hive.HIVE_SIDE_REASONS: « no cost at
# all »): the task was closed while the candidate waited, or the hive spent its runs without an answer. The ledger
# records them as refused verdicts; the page does not list them under what was refused of candidates.
HIVE_SIDE = hive.HIVE_SIDE_REASONS
# The refusals whose line keeps what the judge measured (hive.MEASURED_REASONS): the judge ran, the candidate is correct,
# a figure is short. Written again here, as the patterns are; a line written before that rule has no report.
MEASURED = ("goal_not_met", "requirement_not_met", "not_proven")
SHORT_SHOWN, SHORT_MEASURES = 30, 3  # the latest such candidates listed on index.html, and the measures given for each
GOAL_MORE = 8  # the further conditions of a task's goal that the page counts and names
# A deal whose preference was not kept for this reason is counted and never listed with its task: the task's latest deal
# is its integrator's, whom the page names beside the task, and the reason says where that member stood: no deal of
# theirs had come to an end yet, or the last one had not been accepted (the ledger has one word for both).
UNLISTED = "needs_an_accepted_deal"
# What a deal's line says of the part of the project its ask preferred (hive.plan): the part is one of the files the
# project's tasks name, as they write it; kept or not; and, when not, one of these reasons, in this file's
# own words. Checked again here: a path of printable ASCII, a yes or a no, a reason of this list.
PART = re.compile(r"[!-~](?:[ -~]{0,198}[!-~])?\Z")
PREFER_WORDS = {"not_offered": "the project does not offer preferences",
                "needs_an_accepted_deal": "the hive follows a preference once the member's last deal was accepted",
                "no_free_task": "no task of that part was free for the member at its turn",
                "one_free_task": "one task alone of that part was free, and a preference chooses no task"}
PREFERS_SHOWN = 30  # the latest deals whose ask named a part, listed on index.html
# The tasks that need attention (attention()): the rows each of its lists keeps, the rest counted; how many times a task
# left to do must have ended by its candidates' or its members' doing (a refusal, a deal run out) to be listed; and what
# each kind of the ledger's « error » marks says (hive.ERROR_KINDS; « unknown » for a kind the tally could not read).
ATTENTION_SHOWN, OFTEN = 30, 2
ERROR_WORDS = {"judge": "the judge failed on the candidate", "push": "the judge accepted it and the project's repository declined its commit",
               "hive": "the hive's machine could not make the candidate's commit", "none": "the judge was started and gave no answer in the run",
               "unknown": "a kind this page does not know"}
# The map of the tasks (task_map()): the rows it lists, the needs it names on one row, and how many steps in a row is set.
MAP_SHOWN, NEEDS_SHOWN, DEPTH_SHOWN = 60, 8, 6
NBSP, CUT_SIGN = "\N{NO-BREAK SPACE}", "\N{BOX DRAWINGS LIGHT UP AND RIGHT} "  # a step in, and the sign of a cut, in a row of the map


class PageError(Exception):
    """The page cannot be made (an argument, an unreadable ledger): nothing is written."""


# ---------------------------------------------------------------------------------------------------------------
# Checking what is read


def account_id(value):
    """An account's numeric id, or None. A whole number in range and nothing else: not a string of digits, not a
    float, not a boolean. It is the only thing a card's file name is ever made of."""
    return value if type(value) is int and 0 < value <= ID_MAX else None


def matching(value, pattern, longest=None):
    """The string, if it is one and matches its pattern whole; else None."""
    if isinstance(value, str) and (longest is None or len(value) <= longest) and pattern.match(value):
        return value
    return None


def instant_of(value):
    """The instant an event carries, or None. The pattern alone lets a thirteenth month through, and a year that
    no ledger will ever hold (the year 1, the year 9999) breaks the arithmetic on dates and how they are printed."""
    if not matching(value, ISO):
        return None
    try:
        instant = dt.datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc)
    except ValueError:
        return None
    return instant if YEARS[0] <= instant.year <= YEARS[1] else None


def iso(instant):
    return instant.strftime("%Y-%m-%dT%H:%M:%SZ")


def plain(value, limit):
    """A line of text from a trusted file or from the command line, made fit to print: no control, format, surrogate
    or unassigned character (some cannot be written at all, some reorder what is shown), one line, bounded."""
    if not isinstance(value, str):
        return ""
    kept = "".join(" " if c.isspace() else c for c in value if c.isspace() or unicodedata.category(c)[0] != "C")
    text = " ".join(kept.split())
    return text if len(text) <= limit else text[:limit - 1].rstrip() + "…"


def direction(gain, sure, worse):
    """The one place that decides whether the page may say « better » or « worse » of a figure: "better", "worse",
    "" (the figure is zero) or None (no direction is stated).

    The judge gives a figure (a gain: above zero is better, below zero is worse) and up to two flags from its noise
    test: sure_ (1: better, beyond the noise) and worse_ (1: worse, beyond the noise). The figure and the flags are
    not computed the same way (in the registry's judge, a ratio of medians and a sign test on paired runs), so they
    can disagree: most runs faster and a slower median. The page never states a direction the judge did not state,
    and never chooses between two things it stated. So there is no direction when the figure is above zero and
    worse_ is 1, when it is below zero and sure_ is 1, or when both flags are 1: the figure is then printed as the
    judge measured it, with its unit, and no « better », « worse » or « beyond the noise » beside it (reading()), and
    it never leads a card (headline(), read_report())."""
    if ODD in (sure, worse) or (sure == 1 and worse == 1) or (gain > 0 and worse == 1) or (gain < 0 and sure == 1):
        return None
    return "better" if gain > 0 else "worse" if gain < 0 else ""


def headline(report, proofs=None):
    """{"metric": name, "gain": fraction} from a verdict's report, or None. Among the keys gain_<name> whose value is
    a number (not a boolean, not a string) above zero and at most GAIN_MAX, whose sibling sure_<name> is the number
    1 and whose sibling worse_<name> is not (direction()), the largest gain wins (a tie goes to the first name in
    alphabetical order). A gain that would show as 0.0 % is no figure. Nothing is computed from a string; <name> must
    be an identifier. `proofs` (read_proofs): when the page was told which proofs the project takes, only a measure
    whose proof is one of them can be the headline; a sure_ flag the project keeps and does not take as a proof
    leads nothing."""
    if not isinstance(report, dict):
        return None
    best = None
    for key, value in report.items():
        if not isinstance(key, str) or not key.startswith("gain_") or not matching(key[5:], METRIC):
            continue
        if proofs is not None and key[5:] not in proofs:
            continue
        if type(value) not in (int, float) or flag(report, "sure_" + key[5:]) != 1:
            continue
        if type(value) is float and not math.isfinite(value):
            continue
        if not 0 < value <= GAIN_MAX or direction(value, 1, flag(report, "worse_" + key[5:])) != "better":
            continue
        gain = round(float(value), 6)
        if round(100 * gain, 1) <= 0:
            continue
        if best is None or gain > best[1] or (gain == best[1] and key[5:] < best[0]):
            best = (key[5:], gain)
    return None if best is None else {"metric": best[0], "gain": best[1]}


def shows(gain):
    """True for a gain that is one and would not print as 0.0 %: above zero, at most GAIN_MAX."""
    return 0 < gain <= GAIN_MAX and round(100 * gain, 1) > 0


def whole(value):
    """A count: a whole number from 0 to COUNT_MAX, never a boolean, a float or a string of digits; else None."""
    return value if type(value) is int and 0 <= value <= COUNT_MAX else None


ODD = "odd"  # a flag the report holds whose value is neither the number 0 nor the number 1 (a boolean, a string…)


def flag(report, key):
    """A report's yes or no: 1 or 0 when the value is that number, None when the report has no such key, and ODD when
    it has one whose value is anything else: the page then says nothing of that figure's direction (direction())."""
    if key not in report:
        return None
    value = report[key]
    return int(value) if type(value) in (int, float) and value in (0, 1) else ODD


def read_report(report, goal=None, proofs=None):
    """What the page keeps of an accepted verdict's report; every value is a number checked here, every name an
    identifier, and nothing else of the report goes further.

      headline   headline(report): the largest gain whose sure_ flag is 1
      measures   a row {"metric", "gain", "sure", "worse", "goal"} for each gain_<metric> that is a finite number
                 between -GAIN_MAX and GAIN_MAX; sure and worse are the report's sure_<metric> and worse_<metric>
                 (1, 0, or None when the report has no such number); goal marks the task's own figure. The goal's row
                 comes first, then the rows beyond the noise, then the others; at most MEASURES_MAX are kept
      figure     the figure a card leads with, {"metric", "gain", "goal"}: one whose sure_ flag is 1, and no other;
                 and, when the page was told which proofs the project takes (`proofs`), one of those measures only.
                 The task's own (`goal`, the <metric> its goal names) when the report holds it, it shows above
                 0.0 %, it is not marked worse and its sure_ flag is 1; otherwise the headline, with goal False;
                 None when there is neither. A measure for which the report keeps no sure_ flag (miniz keeps none
                 for its instruction counts) is a row of `measures`, and never the figure
      outputs    outputs_compared when it is a whole number above zero; suspects, when it is a whole number
    """
    report = report if isinstance(report, dict) else {}
    best, rows = headline(report, proofs), []
    for key, value in report.items():
        if not isinstance(key, str) or not key.startswith("gain_") or not matching(key[5:], METRIC):
            continue
        if type(value) not in (int, float) or (type(value) is float and not math.isfinite(value)) or not -GAIN_MAX <= value <= GAIN_MAX:
            continue
        rows.append({"metric": key[5:], "gain": round(float(value), 6), "sure": flag(report, "sure_" + key[5:]),
                     "worse": flag(report, "worse_" + key[5:]), "goal": goal is not None and key[5:] == goal})
    rows.sort(key=lambda row: (not row["goal"], row["sure"] != 1 and row["worse"] != 1, -row["gain"], row["metric"]))
    asked = rows[0] if rows and rows[0]["goal"] else None
    if asked is not None and shows(asked["gain"]) and direction(asked["gain"], asked["sure"], asked["worse"]) == "better" and asked["sure"] == 1 \
            and (proofs is None or asked["metric"] in proofs):
        figure = {"metric": asked["metric"], "gain": asked["gain"], "goal": True}
    else:
        figure = None if best is None else {**best, "goal": False}
    return {"headline": best, "figure": figure, "measures": rows[:MEASURES_MAX], "measures_left_out": max(0, len(rows) - MEASURES_MAX),
            "outputs": whole(report.get("outputs_compared")) or None, "suspects": whole(report.get("suspects"))}


def read_changed(figures):
    """{"files": n, "lines": n} from a verdict's figures (what the hive counted of the change), or None."""
    if not isinstance(figures, dict) or whole(figures.get("files")) is None or whole(figures.get("lines")) is None:
        return None
    return {"files": figures["files"], "lines": figures["lines"]}


def goal_metric(task):
    """The <metric> of the figure gain_<metric> that a task's goal asks for, or None: a goal of another kind (« correct »,
    the default), on a figure that is not a gain, or under a name that is not an identifier gives no figure to lead with."""
    goal = task.get("goal")
    name = goal.get("name") if isinstance(goal, dict) and isinstance(goal.get("kind"), str) and goal["kind"] == "metric" else None
    return matching(name[5:], METRIC) if isinstance(name, str) and name.startswith("gain_") else None


def goal_bounds(task):
    """{"min": fraction or None, "max": fraction or None, "more": n, "also": [metrics]} that a task's goal sets on its
    own gain (goal_metric), or None when the goal is on no gain or sets no bound this page can print: a bound is a
    finite number (never a boolean or a string) between -GAIN_MAX and GAIN_MAX. A goal may ask more than its own
    figure (« and »: miniz asks a gain in instructions and the stopwatch beyond the noise): `more` counts those
    further conditions (GOAL_MORE at most), and `also` names the figures they are on, each an identifier, without its
    gain_, sure_ or worse_: a candidate may reach the bound and miss one of them, and the page must not read as if the
    bound were all that was asked."""
    if goal_metric(task) is None:
        return None
    bounds = {}
    for key in ("min", "max"):
        value = task["goal"].get(key)
        usable = type(value) in (int, float) and (type(value) is int or math.isfinite(value)) and -GAIN_MAX <= value <= GAIN_MAX
        bounds[key] = round(float(value), 6) if usable else None
    if bounds["min"] is None and bounds["max"] is None:
        return None
    more = task["goal"].get("and")
    more = more[:GOAL_MORE] if isinstance(more, list) else []
    names = [condition.get("name") for condition in more if isinstance(condition, dict)]
    also = [matching(name.partition("_")[2] if name.startswith(("gain_", "sure_", "worse_")) else name, METRIC) for name in names if isinstance(name, str)]
    return {**bounds, "more": len(more), "also": sorted({name for name in also if name is not None})}


def read_tasks(path):
    """({task id: metric}, {task id: bounds}) from the project's task file (hive/tasks.jsonl, in its repository),
    for the tasks whose goal is a gain (goal_metric) and for those whose goal bounds it (goal_bounds). It is the hive's
    own file, trusted as the feed is, and read with the same care: a line that is not a task says nothing, a task
    listed twice is read once, and only an identifier and two numbers are kept of it. The feed does not carry a task's
    goal; without this file a card leads with headline()'s figure, and the page cannot say what a task asked. Raises
    PageError when the file cannot be read at all: it was named on the command line."""
    goals, asked, seen = {}, {}, set()
    try:
        with plain_file(path) as f:
            for line in lines_of(f):
                try:
                    task = json.loads(line) if line is not None and line.strip() else None
                except (ValueError, RecursionError):
                    task = None
                identifier = matching(task.get("id"), TASK_ID, TASK_ID_MAX) if isinstance(task, dict) else None
                if identifier is None or identifier in seen:
                    continue
                seen.add(identifier)
                metric, bounds = goal_metric(task), goal_bounds(task)
                if metric is not None:
                    goals[identifier] = metric
                if bounds is not None:
                    asked[identifier] = bounds
    except OSError:
        raise PageError("--tasks: the project's task file (hive/tasks.jsonl, in its repository)") from None
    return goals, asked


def listed_tasks(path):
    """The project's tasks as the hive reads them (hive.tasks_of, and the links of their map checked: hive.check_links),
    for its tally (attention, task_map), or None when the file is not one the hive would read: the page then says
    nothing of the tasks that need attention nor of their map, and shows the rest. None too when counting them would cost
    more than « health » spends on a project (hive.health): a task id longer than TASK_ID_MAX, or more than
    hive.HEALTH_FILES_MOST entries in the tasks' files, whose square the tally's cost grows with (hive.rivals_of)."""
    try:
        with plain_file(path) as f:  # (as every file the page reads: a plain file under that name, no larger than the hive reads)
            data = f.read(hive.SETTINGS_BYTES + 1)
        if len(data) > hive.SETTINGS_BYTES:
            return None
        tasks = hive.tasks_of(data.decode("utf-8").split("\n"), str(path))
        hive.check_links(tasks)
    except (hive.HiveError, OSError, ValueError, TypeError, RecursionError) as error:
        why = str(error) if isinstance(error, hive.HiveError) else type(error).__name__
        print(hive.safe_text(f"page: the task file is not one the hive would run ({why}): the tasks that need attention and their map "
                             "are left out", 400), file=sys.stderr)
        return None
    if any(len(task_id) > TASK_ID_MAX for task_id in tasks) or sum(len(task["files"]) for task in tasks.values()) > hive.HEALTH_FILES_MOST:
        print(hive.safe_text(f"page: the task file holds a task id longer than {TASK_ID_MAX} characters, or names more than "
                             f"{hive.HEALTH_FILES_MOST} files: the tasks that need attention and their map are left out"), file=sys.stderr)
        return None
    return tasks


def counted(listed, lines, now, config=None, exempt=()):
    """The hive's tally of the tasks as of `now` (hive.tally, docs/cutter.md), or None when the tasks hold a value it
    cannot count: the page then goes on without the tasks that need attention and their map. `config`: the project's
    settings (read_settings), by which the tally says whether the grace's tightening holds; None, and it says none.
    `exempt`: the project's owner working as its own bee, whom the tightening counts for nothing (hive.own_accounts)."""
    try:
        return hive.tally(listed, lines, now, config=config, exempt=exempt)
    except (ValueError, TypeError, KeyError, AttributeError, ArithmeticError):
        return None


def reasons(refused):
    """[{"reason", "count"}] from a task's refusals by reason, in the alphabetical order of the reasons."""
    return [{"reason": reason, "count": count} for reason, count in sorted(refused.items())]


def attention(tallied, titles):
    """What the page says of the tasks that need attention, from the hive's tally and what « health » adds up of it
    (hive.tally_sums): nothing is counted here again. Numbers, codes and task ids, with the feed's titles: no member is
    named.

      stuck        the tasks that are stuck, each with how many members accepted elsewhere failed on it, its refusals
                   by reason, the deals on it that ran out at their member's cost, and those its members gave back as
                   out of their reach (`released`; one given back because a machine cannot run the project's sandbox
                   says nothing of the task, and is not counted here)
      often        the other tasks left to do (open or dealt) whose candidates were refused, or whose deals ran out at
                   their member's cost or were given back as out of reach, OFTEN times or more in all (`times`), whoever
                   the members: their refusals by reason, those the hive's or the project's side caused (HIVE_SIDE) left
                   out, their deals run out, and those given back
      errors       the ledger's « error » marks by kind (a run spent on a candidate without an answer), in the order of
                   ERROR_WORDS, and the tasks they fell on (errors_on)
      left, open, dealable, areas, starving
                   how many tasks are left to do, open, dealable now (to a member new to the project: no probe), and in
                   how many separate areas; and whether the project starves (nothing left to do)
      grace_tightened
                   the tightening of the grace that holds now (the tally's, tightening()): since when and until when the
                   grace of every account with no acceptance is 0; None when none holds, or the page has no project's file

    Each list keeps ATTENTION_SHOWN rows, the first by its own order, and counts the rest (<list>_left_out)."""
    rows, sums = tallied["tasks"], hive.tally_sums(tallied)
    stuck = [{"task": task_id, "title": titles.get(task_id, ""), "failures": rows[task_id]["established_failures"],
              "refused": reasons(rows[task_id]["refused"]), "expired": rows[task_id]["expired"],
              "released": rows[task_id]["released_for"].get("out_of_reach", 0)} for task_id in tallied["stuck"]]
    often, stuck_ids = [], set(tallied["stuck"])
    for task_id, row in sorted(rows.items()):
        refused = {reason: count for reason, count in row["refused"].items() if reason not in HIVE_SIDE}
        released = row["released_for"].get("out_of_reach", 0)
        times = sum(refused.values()) + row["expired"] + released
        if row["status"] in ("open", "dealt") and task_id not in stuck_ids and times >= OFTEN:
            often.append({"task": task_id, "title": titles.get(task_id, ""), "times": times, "refused": reasons(refused), "expired": row["expired"],
                          "released": released})
    often.sort(key=lambda item: -item["times"])  # (a stable sort: then by id)
    # What members reported of the tasks left to do (the tally's « signals »): each code with how many established
    # members said it, and how many other accounts said any; the most reported first. And the alarms: tasks on which two
    # established members at least saw the project ask for something other than the task (the tally's, ALARM_MEMBERS).
    reported = []
    for task_id, row in sorted(rows.items()):
        heard = {code: counts["by_established"] for code, counts in row.get("signals", {}).items() if counts["by_established"]}
        if row["status"] in ("open", "dealt") and heard:
            reported.append({"task": task_id, "title": titles.get(task_id, ""), "signals": [{"code": c, "count": n} for c, n in sorted(heard.items())],
                             "others": sum(counts["by"] - counts["by_established"] for counts in row["signals"].values())})
    reported.sort(key=lambda item: -sum(s["count"] for s in item["signals"]))
    alarms = [{"task": task_id, "title": titles.get(task_id, "")} for task_id in tallied.get("alarms", ())]
    # The tasks left to the AI cutter for what members signalled (the tally's « signalled »: closed by C1, or left open as
    # « unjudged »), that nobody has cut again yet.
    signalled = [{"task": task_id, "title": titles.get(task_id, "")} for task_id in tallied.get("signalled", ())]
    return {"alarms": alarms[:ATTENTION_SHOWN], "alarms_left_out": max(0, len(alarms) - ATTENTION_SHOWN),
            "signalled": signalled[:ATTENTION_SHOWN], "signalled_left_out": max(0, len(signalled) - ATTENTION_SHOWN),
            "reported": reported[:ATTENTION_SHOWN], "reported_left_out": max(0, len(reported) - ATTENTION_SHOWN),
            "stuck": stuck[:ATTENTION_SHOWN], "stuck_left_out": max(0, len(stuck) - ATTENTION_SHOWN), "stuck_members": tallied["stuck_members"],
            "often": often[:ATTENTION_SHOWN], "often_left_out": max(0, len(often) - ATTENTION_SHOWN), "often_least": OFTEN,
            "errors": [{"kind": kind, "count": sums["errors"][kind]} for kind in ERROR_WORDS if kind in sums["errors"]],
            "errors_on": sums["errors_on"][:ATTENTION_SHOWN], "errors_on_left_out": max(0, len(sums["errors_on"]) - ATTENTION_SHOWN),
            "left": tallied["left"], "open": tallied["open"], "dealable": tallied["dealable"], "areas": tallied["areas"],
            "starving": tallied["starving"], "grace_tightened": tightening(tallied.get("grace_tightened"))}


def tightening(held):
    """The tally's tightening of the grace (hive.grace_tightened) as the page keeps it: {"since", "until"}, two instants
    checked again, or None (none holds, the page was not given the project's file, or a value of another shape)."""
    if not isinstance(held, dict):
        return None
    since, until = instant_of(held.get("since")), instant_of(held.get("until"))
    return {"since": iso(since), "until": iso(until)} if since is not None and until is not None else None


def task_map(listed, tallied, titles):
    """The map of the project's tasks (docs/cutter.md, "The map: links between tasks"), from the links its task file
    gives them (`parent`: the task one was cut from; `needs`: the tasks to be done before it) and the status the tally
    gives each (open, dealt, done, closed). Task ids, statuses, kinds and numbers, with the feed's titles.

      tasks, done, dealt, open, closed   how many tasks, and how many of each status
      ready, waiting, on_closed          the open tasks every task of whose needs is done, the others, and of those the
                                         ones that need a closed task (which will not be done: the cutter's to mend).
                                         The deal does not read `needs` yet: a waiting task may still be dealt
      cut, lineages, deepest             the tasks cut from another; the lineages they are in (the tasks cut from none
                                         that were cut again); and the most cuts between a lineage's first task and one
                                         of its own
      linked                             whether any task names a parent or needs another
      rows                               the tasks in the order of the tree: each task cut from none first, followed by
                                         the tasks cut from it, by id, and so on; the lineages that hold a task left to
                                         do (open or dealt) first, by id, then the others. A branch whose tasks are all
                                         done or closed is one row, its first task's, which counts the others
                                         (`folded`). A row: the task, its title, status, depth (its cuts below the
                                         lineage's first task), parent, kind, the first NEEDS_SHOWN of its needs with
                                         their status (the rest counted), and how many tasks just before it in the
                                         tree's order are not listed (`after`). MAP_SHOWN rows at most: when the tree
                                         has more, the rows that lead to the frontier (a task left to do, the task it
                                         was cut from, the first task of a lineage that holds one) are listed first, and
                                         the others after them, in the tree's order, as long as there is room
      rows_left_out                      the tasks neither listed nor counted in a listed row

    A project whose tasks name no parent and need nothing gets the same rows, flat: one task a row, those left to do
    first. The work follows the number of tasks and of their links, which listed_tasks() bounds; the tree is walked
    without recursion (hive.check_links has shown it has no cycle)."""
    rows = tallied["tasks"]
    status = {task_id: rows[task_id]["status"] for task_id in listed}
    children = {task_id: [] for task_id in listed}
    for task_id in sorted(listed):
        if listed[task_id].get("parent") is not None:
            children[listed[task_id]["parent"]].append(task_id)
    roots = [task_id for task_id in sorted(listed) if listed[task_id].get("parent") is None]
    order, stack = [], list(reversed(roots))  # every task, each lineage from its first one: a parent before what was cut from it
    while stack:
        order.append(stack.pop())
        stack.extend(reversed(children[order[-1]]))
    below, finished, depth = {}, {}, {}
    for task_id in reversed(order):  # (what was cut from a task, before it)
        below[task_id] = sum(1 + below[child] for child in children[task_id])
        finished[task_id] = status[task_id] in ("done", "closed") and all(finished[child] for child in children[task_id])
    for task_id in order:
        parent = listed[task_id].get("parent")
        depth[task_id] = 0 if parent is None else depth[parent] + 1

    tree = []  # (task, how many tasks its row counts below it): every row of the tree, in its order
    for root in sorted(roots, key=lambda root: finished[root]):  # (a stable sort: by id within each)
        stack = [root]
        while stack:
            task_id = stack.pop()
            folded = below[task_id] if finished[task_id] else 0
            tree.append((task_id, folded))
            if not folded:
                stack.extend(reversed(children[task_id]))
    # More rows than the map lists: first those that lead to the frontier (a task left to do, the task it was cut from,
    # the first task of its lineage), then the others in the tree's order, as many as there is room for; all in the
    # tree's order, a row saying how many tasks before it are not listed.
    kept = range(len(tree))
    if len(tree) > MAP_SHOWN:
        left = {task_id for task_id in listed if status[task_id] in ("open", "dealt")}
        frontier = {task_id for task_id, _ in tree if task_id in left or any(child in left for child in children[task_id])
                    or (listed[task_id].get("parent") is None and not finished[task_id])}
        first = [n for n, (task_id, _) in enumerate(tree) if task_id in frontier][:MAP_SHOWN]
        kept = sorted(first + [n for n, (task_id, _) in enumerate(tree) if task_id not in frontier][:MAP_SHOWN - len(first)])
    shown, previous = [], -1
    for n in kept:
        task_id, folded = tree[n]
        needs = listed[task_id].get("needs") or []
        shown.append({"task": task_id, "title": titles.get(task_id, ""), "status": status[task_id], "depth": depth[task_id],
                      "parent": listed[task_id].get("parent"), "kind": rows[task_id]["kind"],
                      "needs": [{"task": other, "status": status[other]} for other in needs[:NEEDS_SHOWN]],
                      "needs_left_out": max(0, len(needs) - NEEDS_SHOWN), "folded": folded,
                      "after": sum(1 + count for _, count in tree[previous + 1:n])})
        previous = n
    opened = [task_id for task_id in listed if status[task_id] == "open"]
    ready = [task_id for task_id in opened if all(status[other] == "done" for other in listed[task_id].get("needs") or [])]
    return {"tasks": len(listed), **{name: sum(1 for task_id in listed if status[task_id] == name) for name in STATUSES},
            "ready": len(ready), "waiting": len(opened) - len(ready),
            "on_closed": sum(1 for task_id in opened if any(status[other] == "closed" for other in listed[task_id].get("needs") or [])),
            "cut": len(listed) - len(roots), "lineages": sum(1 for root in roots if children[root]), "deepest": max(depth.values(), default=0),
            "linked": any(task.get("parent") is not None or task.get("needs") for task in listed.values()),
            "rows": shown, "rows_left_out": len(listed) - sum(1 + item["folded"] for item in shown)}


PROJECT_BYTES = 1 << 20  # what the page reads of a project's file, at most


def read_proofs(path):
    """{<measure>} for each proof the project takes (the sure_<measure> of its judge.confirm), from the project's file
    of settings (hive/project.json, in its repository). It is the hive's own file, trusted as the task file is, and read
    with the same care: a plain file under that very name, no more than PROJECT_BYTES of it, and of it only
    identifiers are kept. A project that takes no proof gives an empty set: no figure then leads anything. Raises
    PageError when the file cannot be read or is not a project's file: it was named on the command line."""
    try:
        with plain_file(path) as f:
            raw = f.read(PROJECT_BYTES + 1)
        data = json.loads(raw) if len(raw) <= PROJECT_BYTES else None
        judge = data.get("judge", {}) if isinstance(data, dict) else None
        confirm = judge.get("confirm", []) if isinstance(judge, dict) else None
        if not isinstance(confirm, list):
            raise ValueError("not a project's file")
    except (OSError, ValueError, RecursionError):
        raise PageError("--project: the project's file of settings (hive/project.json, in its repository)") from None
    names = (matching(name[5:], METRIC) for name in confirm if isinstance(name, str) and name.startswith("sure_"))
    return {name for name in names if name is not None}


def read_project_id(path):
    """The project's id its file of settings names (« project »), read as read_proofs reads that file, when it is an
    identifier (PROJECT, PROJECT_MAX); else None, whatever went wrong: the page is then named otherwise (collect)."""
    try:
        with plain_file(path) as f:
            raw = f.read(PROJECT_BYTES + 1)
        data = json.loads(raw) if len(raw) <= PROJECT_BYTES else None
    except (OSError, ValueError, RecursionError):
        return None
    return matching(data.get("project"), PROJECT, PROJECT_MAX) if isinstance(data, dict) else None


def read_settings(path, repository=None):
    """The project's settings as the hive loads its file (hive.config_of), read as read_project_id reads that file, about
    `repository` (owner/name, from --repo-url) when it is given: the tally reads of them whether the tightening of the
    grace is on and the accounts the file trusts (hive.tally's `config`, hive.grace_spans). None whatever went wrong:
    the page then says nothing of the tightening."""
    try:
        with plain_file(path) as f:
            raw = f.read(PROJECT_BYTES + 1)
        return hive.config_of(json.loads(raw.decode("utf-8")), hive.PROJECT_FILE, repository) if len(raw) <= PROJECT_BYTES else None
    except FORECAST_FAILURES:
        return None


def read_goals(path):
    """{task id: metric}: the first half of read_tasks()."""
    return read_tasks(path)[0]


def read_prefer(prefer):
    """{"file", "kept", "because"} from what a deal's line says of the part its ask preferred, or None. The hive writes
    the project's own string there, never a fork's; this file checks it all the same: the part is a path of printable
    ASCII (PART), kept is the value true or the value false, and a preference that was not kept gives one of the reasons
    of PREFER_WORDS (kept: no reason at all). Anything else says nothing."""
    if not isinstance(prefer, dict) or matching(prefer.get("file"), PART) is None or type(prefer.get("kept")) is not bool:
        return None
    because = prefer.get("because")
    if prefer["kept"]:
        return {"file": prefer["file"], "kept": True, "because": None} if "because" not in prefer else None
    return {"file": prefer["file"], "kept": False, "because": because} if isinstance(because, str) and because in PREFER_WORDS else None


def plain_file(path):
    """A file opened to be read as bytes, if a plain file stands under that very name. A link there is not followed:
    it could lead to any file of the machine, whose content the page would then show as this project's. A pipe or a
    device is neither waited on nor read: the one may never begin, the other never ends. Raises OSError otherwise,
    and FileNotFoundError when nothing stands there."""
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        if not stat.S_ISREG(os.fstat(descriptor).st_mode):
            raise OSError("not a plain file")
        return open(descriptor, "rb")
    except BaseException:
        os.close(descriptor)
        raise


def lines_of(f):
    """The lines of a file opened as bytes, one at a time, as text; None stands for a line longer than LINE_MAX,
    of which no more than that many bytes are ever held at once. A line ends at a line feed and at nothing else, and
    its length is counted in bytes, the line feed included: so the hive writes its ledger."""
    while True:
        raw = f.readline(LINE_MAX + 1)
        if not raw:
            return
        if len(raw) > LINE_MAX:
            while raw and not raw.endswith(b"\n"):  # (the rest of that line is passed over, a piece at a time)
                raw = f.readline(LINE_MAX + 1)
            yield None
        else:
            yield raw.decode("utf-8", errors="replace")


def read_json(folder, name):
    """A state file's content, or None when it is absent or unreadable: the page says less, and is still made. It is
    read only if it is a plain file under its own name (plain_file), and no further than the hive itself reads a file
    of its state (hive.STATE_BYTES, its feed: hive.LEDGER_BYTES): a larger one is unreadable."""
    most = hive.LEDGER_BYTES if name == "feed.json" else hive.STATE_BYTES
    try:
        with plain_file(Path(folder) / name) as f:
            raw = f.read(most + 1)
        if len(raw) > most:
            raise ValueError("larger than a file of the hive's state")
        return json.loads(raw.decode("utf-8", errors="replace"))
    except FileNotFoundError:
        return None
    except (OSError, ValueError, RecursionError):
        print(hive.safe_text(f"page: {name} is unreadable and is left out"), file=sys.stderr)
        return None


def read_ledger(folder, goals=None, proofs=None, tally=False):
    """(the ledger's lines as the page uses them, in order (clean_event); how many lines the ledger holds; how many
    of them are not JSON objects). With `tally`, each line the page uses also carries what the hive's tally reads of it
    (hive.tally_line, under « tally »), from the same reading: the tally then counts the lines the page counts, each answer
    once (once()) and none from the future. Unlike the hive, the page goes on when a line is broken: it shows what it can read, and says
    how many lines it could not. Each line is cleaned as it is read, and only what the page uses of it
    is kept: what the reading costs follows the number of lines, not what a line was filled with. The ledger is read
    only if it is a plain file under its own name (plain_file). `goals`, `proofs`: see clean_event."""
    events, lines, skipped = [], 0, 0
    try:
        with plain_file(Path(folder) / "ledger.jsonl") as f:
            for line in lines_of(f):
                if line is not None and not line.strip():
                    continue
                lines += 1
                try:
                    value = json.loads(line) if line is not None else None
                except (ValueError, RecursionError):
                    value = None
                if not isinstance(value, dict):
                    skipped += 1
                    continue
                event = clean_event(value, goals, proofs)
                if event is not None:
                    events.append({**event, "tally": hive.tally_line(value)} if tally else event)
    except FileNotFoundError:
        return [], 0, 0
    except OSError:
        raise PageError("the ledger cannot be read") from None
    return events, lines, skipped


def clean_event(raw, goals=None, proofs=None):
    """One ledger line as the page uses it, every field checked again, or None if the line says nothing usable.
    A field that does not match its pattern becomes None (shown as « unknown », never linked). `goals` is
    read_goals()'s: the figure each task asked for, when the page was told. `proofs` is read_proofs()'s: the
    measures whose proof the project takes, when the page was told; only one of them leads a card (read_report)."""
    kind, at = raw.get("type"), instant_of(raw.get("at"))
    if not isinstance(kind, str) or at is None:
        return None
    # « marks »: what makes this line the same line as another (once()); the candidate is the ledger's « sha ».
    event = {"type": kind, "at": at, "member_id": account_id(raw.get("member_id")), "login": matching(raw.get("member"), LOGIN), "marks": []}
    candidate, run = matching(raw.get("sha"), SHA), matching(raw.get("run"), RUN)
    if kind in ("error", "unused"):
        failed = raw.get("kind", "judge") if kind == "error" else None  # as the hive reads it: no kind means the judge failed
        failed = failed if isinstance(failed, str) and failed in ERROR_KINDS else None
        event.update(judge=failed == "judge", ran=kind == "unused" or failed in JUDGE_RAN)  # « ran »: a run of the judge (judge_runs())
        if candidate is not None and run is not None and (kind == "unused" or failed is not None):
            event["marks"] = [(kind, candidate, run, failed)]
    elif kind == "deal":
        # A deal says which part of the project its ask preferred, when it named one, and what the hive did (read_prefer).
        event.update(task=matching(raw.get("task"), TASK_ID, TASK_ID_MAX), prefer=read_prefer(raw.get("prefer")))
        if event["task"] is not None and run is not None:
            event["marks"] = [("deal", event["task"], run)]
    elif kind == "verdict":
        result = raw.get("result")
        if not isinstance(result, str) or result not in ("accepted", "refused"):
            return None
        reason, task = raw.get("reason"), matching(raw.get("task"), TASK_ID, TASK_ID_MAX)
        event.update(accepted=result == "accepted", judged=raw.get("judged") is True, task=task, model=matching(raw.get("model"), MODEL),
                     commit=matching(raw.get("commit"), SHA), headline=None, measured=None,
                     reason=reason if isinstance(reason, str) and reason in hive.REASONS else None,
                     answer=hive.probe_answer(raw) is not None)  # a probe's answer: measured, not refused (hive.probe_answer)
        # A candidate refused for a figure keeps what the judge measured: the line's report is read as an accepted
        # line's is. A line written before that rule has none, and so has any other refusal: nothing is read of them.
        if result == "refused" and event["reason"] in MEASURED and isinstance(raw.get("report"), dict):
            event["measured"] = read_report(raw["report"], (goals or {}).get(task), proofs)
        # A verdict on a commit a guardian admitted names its ruling, and is that ruling's answer: the commit already
        # has a verdict, the refusal the ruling is about, and the two are two lines (hive.Ledger.mark).
        ruling = matching(raw.get("ruling"), SHA)
        if ruling is not None:
            event["marks"].append(("ruling", ruling))
        elif candidate is not None:
            event["marks"].append(("candidate", candidate))
        if result == "accepted":
            # (The hive accepts only what the judge judged, and records the commit it integrated. A line it never
            # writes, accepted without « judged » or without a whole commit id, is still read field by field, as
            # every line is: an integration of its member, not in what the judge judged; without a commit id it has
            # no card and no page, since nothing is linked or named on a guess.)
            event.update(read_report(raw.get("report"), (goals or {}).get(task), proofs), changed=read_changed(raw.get("figures")))
            if event["commit"] is not None:
                event["marks"].append(("commit", event["commit"]))
    elif kind == "ruling":
        # A guardian's ruling that did not end in an integration (hive.ruling_event): no verdict, and nobody's. The
        # page counts one thing of it: whether the judge ran on the commit it admitted (judge_runs()).
        ruling = matching(raw.get("ruling"), SHA)
        event.update(judged=raw.get("judged") is True)
        if ruling is not None:
            event["marks"] = [("ruling", ruling)]
    return event


def judge_runs(events):
    """How many times the judge was started on a candidate, as the ledger's lines say (hive.events_of(), hive.apply()).
    A run of the judge leaves one of these lines, and each is counted once:

      verdict, judged true     the judge examined the candidate, and the hive accepted or refused it on its answer
      error, kind « judge »    the judge failed on it (a line without a kind is read so, as the hive reads it)
      error, kind « none »     the judging step had started the judge on it and gave no answer (its machine down included)
      error, kind « push »     the judge accepted it, and the project's repository declined its commit
      unused                   the judge ran on it, and the hive could not use the answer: an earlier push of the
                               same run did not land. It is judged again at a later run, which is another run
      ruling, judged true      the judge examined, again, a commit a guardian admitted, and the hive refused it on
                               its answer (one it accepted is a verdict, counted as such)

    Not a run of the judge: an error of kind « hive » (the hive could not derive the candidate: the judge never saw
    it), a verdict whose judged is not true (refused before the judge), an intent and a void (a promised push and its
    closing: the run that made the promise is counted by its verdict, its error or its unused line).

    What the ledger does not tell apart. An unused line carries no kind: the hive also writes one for a candidate it
    could not derive after a push that did not land, and it is counted here as a run. A promise whose push the hive
    could not tell the fate of, and that a later run closes with a void, leaves no line of the six above: that run is
    not counted. Both are rare, and neither can be read from the ledger with certainty."""
    return sum(1 for event in events if (event["type"] in ("verdict", "ruling") and event["judged"]) or (event["type"] in ("error", "unused") and event["ran"]))


def once(events):
    """(the lines that count, in order; how many were left out as repeats). The hive records an answer once
    (hive.Ledger.mark): one verdict for a candidate; one error for a candidate, a run and a kind; one unused line for
    a candidate and a run; one deal for a task and a run; one answer for a guardian's ruling, which is a verdict on
    the commit it admitted or a line of the ruling's own. A ledger that holds a line twice (merged twice, a line
    replayed) is read here as the hive reads its own: the first line stands and the others count for nothing, in any
    figure, card or badge. An accepted verdict whose integrated commit an earlier accepted verdict already holds is a
    repeat too: one commit is one integration, one card, one page. Only whole ids are compared (a 40-hex candidate or
    commit, a run's key, a task's identifier): a line without them counts for itself."""
    kept, known = [], set()
    for event in events:
        if any(mark in known for mark in event["marks"]):
            continue
        known.update(event["marks"])
        kept.append(event)
    return kept, len(events) - len(kept)


def read_feed(folder):
    """(project id or None, {status: number of tasks} or None, {task id: title}) from feed.json. The titles come
    from the project's own task file (trusted); they are still cleaned here and escaped where they are shown."""
    feed = read_json(folder, "feed.json")
    if not isinstance(feed, dict):
        return None, None, {}
    project = matching(feed.get("project"), PROJECT, PROJECT_MAX)
    if not isinstance(feed.get("tasks"), list):
        return project, None, {}
    counts, titles = dict.fromkeys(STATUSES, 0), {}
    for task in feed["tasks"]:
        if not isinstance(task, dict):
            continue
        identifier, status = matching(task.get("id"), TASK_ID, TASK_ID_MAX), task.get("status")
        if identifier is None or identifier in titles or not isinstance(status, str) or status not in STATUSES:
            continue
        counts[status] += 1
        titles[identifier] = plain(task.get("title"), 100)
    return project, counts, titles


def read_waiting(folder, now):
    """{count, oldest_seconds} for the dealt candidates the judge has not answered yet (the feed's deals whose
    candidate is true; the age is measured from the deal's `at`), or None when there is none. A deal dated after
    the instant the page is made for is not counted, as a ledger line dated after it is not. (How the tasks stand
    is the feed's own count: the feed is the hive's latest, and says nothing of an earlier instant.) And « no_room »,
    where the feed says it: how many the last run never began to judge, for lack of time or of judgements (hive.no_room_of;
    nothing for a run that left none and answered late)."""
    feed = read_json(folder, "feed.json")
    deals = feed.get("deals") if isinstance(feed, dict) else None
    if not isinstance(deals, dict):
        return None
    ages = []
    for mark, deal in deals.items():
        if not matching(mark, MARK) or not isinstance(deal, dict) or deal.get("candidate") is not True:
            continue
        since = instant_of(deal.get("at"))
        if since is not None and since <= now and matching(deal.get("task"), TASK_ID, TASK_ID_MAX) and instant_of(deal.get("until")) is not None:
            ages.append(int((now - since).total_seconds()))
    if not ages:
        return None
    room = hive.no_room_of(feed, now)
    return {"count": len(ages), "oldest_seconds": max(ages), **({"no_room": room["left"]} if room and "left" in room else {})}


def read_base(folder):
    """{active, active_days, cover, takes_new} from the feed's « members », for a project that bounds its active members
    (per guardian, or at most: docs/protocol.md, "How tasks are dealt"): how many members are active, for how
    many days an accepted contribution keeps one so, how many the project takes at most, and whether a new member is dealt a task now. None
    when the feed has none of it, when the project sets no such bound (no cover), or when a value is not the whole
    number or the yes-or-no the hive writes: the page then says nothing of it. (The feed is the hive's latest: these
    are its figures as of the feed, like the tasks' states.)"""
    feed = read_json(folder, "feed.json")
    base = feed.get("members") if isinstance(feed, dict) else None
    if not isinstance(base, dict) or type(base.get("takes_new")) is not bool:
        return None
    figures = {key: base.get(key) for key in ("active", "active_days", "cover")}
    if not all(type(value) is int and 0 <= value <= 10 ** 9 for value in figures.values()) or figures["cover"] < 1 or figures["active_days"] < 1:
        return None
    return {**figures, "takes_new": base["takes_new"]}


HEADS_BYTES = 1 << 20  # what the page reads of the listing of the project's branches (--heads), at most: the workflow writes no more
FORECAST_FAILURES = (hive.HiveError, OSError, ValueError, TypeError, LookupError, AttributeError, ArithmeticError, RecursionError)


def bounded(path, most):
    """A file's bytes, read once, if a plain file stands under that very name (plain_file); None when it holds more than
    `most` bytes, of which no more than one byte beyond is read. Raises OSError as plain_file does."""
    with plain_file(path) as f:
        raw = f.read(most + 1)
    return raw if len(raw) <= most else None


def read_heads(path, branch):
    """The commit of the branch the hive writes (`branch`, the project file's « branch »), from the listing of the
    project's branches (--heads: what `git ls-remote --heads` printed), or None: the one line « <commit> TAB
    refs/heads/<branch> » whose commit is 40 hex, the reference's name said whole (refs/heads/hive is not
    refs/heads/hive-state), as « health » reads it (hive.read_public_state). A line the listing does not end is not
    read: a listing cut at its size may end in the first part of another branch's name. None too for a listing larger
    than HEADS_BYTES, and for one that cannot be read (said on the standard error). The commit is given to the
    forecast, and shown nowhere."""
    try:
        raw = bounded(path, HEADS_BYTES)
    except OSError as error:
        print(f"page: the listing of the project's branches cannot be read ({type(error).__name__}): the forecast goes without "
              "the branch the hive writes", file=sys.stderr)
        return None
    if raw is None:
        return None
    found = [commit for commit, _, reference in (line.partition("\t") for line in raw.decode("utf-8", errors="replace").split("\n")[:-1])
             if reference == f"refs/heads/{branch}" and hive.is_sha(commit)]
    return found[0] if len(found) == 1 else None


def read_backlog(path, config, listed):
    """The backlog's lines not published yet ({id: task}), from the project's hive/backlog.jsonl (--backlog), read as the
    hive reads it (hive.backlog_at): a task file (hive.tasks_of) no larger than the hive reads one, its goals checked
    against the project's judge and its links checked with the published tasks (`listed`); a line whose id is
    published is dropped. None when it cannot be read: the forecast then says the backlog could not be read."""
    try:
        raw = bounded(path, hive.SETTINGS_BYTES)
        if raw is None:
            raise hive.HiveError(f"larger than {hive.SETTINGS_BYTES} bytes")
        backlog = hive.tasks_of(raw.decode("utf-8").split("\n"), hive.BACKLOG_FILE)
        hive.check_goals(config, backlog)
        hive.check_links({**backlog, **listed})
    except FORECAST_FAILURES as error:
        why = str(error) if isinstance(error, hive.HiveError) else type(error).__name__
        print(hive.safe_text(f"page: the backlog is not one the hive would read ({why}): the forecast goes without it", 400), file=sys.stderr)
        return None
    return {task_id: task for task_id, task in backlog.items() if task_id not in listed}


def read_forecast(state, now, listed, project, repository=None, backlog=None, heads=None):
    """(the project's forecast, its lines), as `hive.py forecast` gives them (hive.forecast, hive.forecast_lines;
    docs/cutter.md, "The forecast"), or None. Read as « health » reads a project (hive.health, hive.read_public_state),
    so that the page and the command say the same:

      the project's file (`project`), as the hive loads one (hive.config_of), about `repository` (owner/name, from
      --repo-url: the file must name it) when it is given; no larger than PROJECT_BYTES, and none that names more
      accounts than « health » counts (hive.HEALTH_ACCOUNTS_MOST) or a name longer than hive.ID_CHARS;
      the state's ledger.jsonl and tip.json, each read once (bounded, no larger than the hive reads them) and copied
      into a folder of this run's own, where the hive's own readers read them (hive.Ledger, hive.read_tip_answers):
      the tally of the published tasks (`listed`), with the active members and the accounts the file still takes, the
      tally's lines and the deals;
      the backlog's lines not published (read_backlog; None when --backlog is not given or cannot be read), and the
      commit of the branch the hive writes (read_heads; None when --heads is not given or does not say it).

    A value the hive cannot read, a ledger it would refuse, or anything that fails leaves the forecast out, in one line
    on the standard error: the page is still made. Numbers, codes, dates and the project's repository, in the hive's
    own sentences: nothing a member wrote."""
    try:
        raw = bounded(project, PROJECT_BYTES)
        if raw is None:
            raise hive.HiveError(f"the project's file is larger than {PROJECT_BYTES} bytes")
        config = hive.config_of(json.loads(raw.decode("utf-8")), hive.PROJECT_FILE, repository)
        members = config.get("members") or {}
        if len(config["project"]) > hive.ID_CHARS or len(members.get("only") or ()) + len(members.get("banned") or ()) > hive.HEALTH_ACCOUNTS_MOST:
            raise hive.HiveError("the project's file names more than « health » reads")
        with tempfile.TemporaryDirectory(prefix="page-forecast-") as folder:
            try:
                data = bounded(Path(state) / hive.LEDGER_FILE, hive.LEDGER_BYTES)
            except FileNotFoundError:  # (no ledger yet: a project before its first run)
                data = b""
            if data is None:
                raise hive.HiveError(f"the ledger is larger than {hive.LEDGER_BYTES} bytes")
            (Path(folder) / hive.LEDGER_FILE).write_bytes(data)
            ledger = hive.Ledger(folder)
            try:
                answers = bounded(Path(state) / hive.TIP_FILE, hive.TIP_FILE_BYTES)
            except FileNotFoundError:  # (no answer about the tip: none is proven)
                answers = b"{}"
            except OSError:  # (a link, a pipe: the judge's answers are unknown, and the forecast tells no line proven)
                answers = None
            if answers is not None:
                (Path(folder) / hive.TIP_FILE).write_bytes(answers)
            proofs = hive.read_tip_answers(folder) if answers is not None else None
        lines = [line for line in map(hive.tally_line, ledger.events) if line is not None]
        tallied = hive.tally(listed, lines, now, members=hive.active_members(ledger, now, config), taken=hive.taken_accounts(ledger, config))
        planned = read_backlog(backlog, config, listed) if backlog is not None else None
        tip = read_heads(heads, config["branch"]) if heads is not None else None
        said = hive.forecast(config, tallied, lines, ledger.deals(), now, planned, proofs, tip)
        if said["level"] not in hive.FORECAST_LEVELS or any(item["code"] not in hive.SUGGESTIONS for item in said["suggestions"]):
            raise hive.HiveError("a level or a suggestion the hive does not list")
        json.dumps(said, allow_nan=False)  # (summary.json holds it: a value JSON cannot hold leaves it out here)
        shown = [hive.safe_text(line, hive.LINE_MOST) for line in hive.forecast_lines(repository or config["repo"], said, iso(now))]
    except FORECAST_FAILURES as error:
        why = str(error) if isinstance(error, hive.HiveError) else type(error).__name__
        print(hive.safe_text(f"page: the forecast is left out ({why})", 400), file=sys.stderr)
        return None
    return said, shown


# ---------------------------------------------------------------------------------------------------------------
# The figures


def rate(part, whole):
    return round(part / whole, 4) if whole else None


def collect(state, now, tasks=None, project=None, repository=None, backlog=None, heads=None):
    """Everything the page shows, as plain data (it is also summary.json). Members are counted by account id and
    named by the login of their latest event; only members with an integration are named at all. `tasks` is the path
    of the project's task file, or None: it says which figure each task asked for (read_goals), and the hive's tally
    of its tasks gives the tasks that need attention (attention) and their map (task_map).
    `project` is the path of the project's file of settings, or None: it says which proofs the project takes, and
    a card then leads with one of those measures only (read_proofs). With both, the project's forecast
    (read_forecast: `repository` the owner/name of --repo-url, `backlog` and `heads` the paths --backlog and --heads
    give, each None when not given).

    Nobody is ranked. The members are every account with an accepted contribution, in the alphabetical order of their
    logins (case ignored; then the accounts without a login, by number), each with the number of its accepted
    contributions and nothing else: what was refused is counted for the project and for a model (model_rows), and
    added up for no person, here or in any file (the public ledger still names the member of every answer)."""
    goals, asked = read_tasks(tasks) if tasks is not None else ({}, {})
    listed = listed_tasks(tasks) if tasks is not None else None
    # The forecast, read as « hive.py forecast » reads it, before the names `tasks` and `project` are given to the feed's.
    foreseen = read_forecast(state, now, listed, project, repository, backlog, heads) if listed is not None and project is not None else None
    usable, lines, skipped = read_ledger(state, goals, read_proofs(project) if project is not None else None, tally=listed is not None)
    # A line dated after `now` says nothing yet: the page is made for that instant, and its latest contribution is never
    # one from the future. Then each answer is read once (once()). Both are said on the standard error and in the files.
    dated = [event for event in usable if event["at"] <= now]
    events, repeated = once(dated)
    after = len(usable) - len(dated)
    for count, what in ((after, f"dated after {iso(now)}, the instant the page is made for"), (repeated, "that repeat an answer the ledger already holds")):
        if count:
            print(hive.safe_text(f"page: {count} ledger line(s) {what}: left out"), file=sys.stderr)
    verdicts = [event for event in events if event["type"] == "verdict"]
    # The project's id: the feed's; else its file of settings' (--project), when given; else the state folder's name.
    named = read_project_id(project) if project is not None else None
    settings = read_settings(project, repository) if project is not None and listed is not None else None  # (the tally's: the grace)
    # (and index.html's, read without the task file too: the kind of judge and whom the project takes)
    told = settings if settings is not None else read_settings(project, repository) if project is not None else None
    project, tasks, titles = read_feed(state)
    project = project or named or matching(Path(state).resolve().name, PROJECT, PROJECT_MAX)

    # Who is who: the login of an account's latest event; a login that a later event gives to another account is no
    # longer this one's (GitHub lets a freed login be taken), so it is not shown for it.
    latest, holder = {}, {}
    for position, event in enumerate(events):
        if event["member_id"] is not None and event["login"] is not None:
            latest[event["member_id"]] = event["login"]
            holder[event["login"].lower()] = (position, event["member_id"])

    def login_of(member_id):
        login = latest.get(member_id)
        return login if login is not None and holder[login.lower()][1] == member_id else None

    since = now - WEEK
    members, models, refusals, ended, recent, firsts, short, answers = {}, {}, {}, {}, [], {}, [], []
    totals = dict.fromkeys(("verdicts", "judged", "accepted", "integrations", "refused", "answered", "ended_by_hive", "judge_failures",
                            "judge_runs", "judge_answers"), 0)
    week = {"integrations": 0, "judged": 0, "accepted": 0, "ids": set()}
    for position, event in enumerate(verdicts):
        accepted, judged, member_id = event["accepted"], event["judged"], event["member_id"]
        in_week = since < event["at"]  # and no line is dated after `now`: see above
        totals["verdicts"] += 1
        totals["judge_answers"] += judged  # (a run of the judge that ended in its answer, a probe's answer among them: judge_runs())
        # A probe's answer is judged and counted apart (« answered »): « judged » counts what was judged to be
        # accepted, so that an acceptance rate is the share it says. stats.json counts the same (hive.build_stats).
        judged = judged and not event.get("answer")
        totals["judged"] += judged
        totals["accepted"] += accepted and judged
        totals["integrations"] += accepted
        if not accepted and event.get("answer"):
            # A probe's answer: the judge found the candidate correct and measured it, and that is what the probe asked.
            # No refusal: counted apart, and listed with what the judge measured.
            totals["answered"] += 1
            if event["measured"] is not None and event["measured"]["measures"]:
                answers.append((event["at"], position, event))
        elif not accepted:
            # An answer the hive's own side caused (HIVE_SIDE) is no refusal of the candidate: it is counted apart.
            mine = event["reason"] in HIVE_SIDE
            totals["ended_by_hive" if mine else "refused"] += 1
            (ended if mine else refusals)[event["reason"]] = (ended if mine else refusals).get(event["reason"], 0) + 1
            if event["measured"] is not None and event["measured"]["measures"]:
                short.append((event["at"], position, event))  # refused for a figure, and the ledger keeps what the judge measured
        if judged or event.get("answer"):
            row = models.setdefault(event["model"], {"judged": 0, "accepted": 0, "answered": 0, "ids": set()})
            row["judged"] += judged
            row["answered"] += bool(event.get("answer"))
            row["accepted"] += accepted
            if member_id is not None:
                row["ids"].add(member_id)
        if in_week:
            week["judged"] += judged
            week["accepted"] += accepted and judged
            week["integrations"] += accepted
            if accepted and member_id is not None:
                week["ids"].add(member_id)
        if member_id is not None:
            row = members.setdefault(member_id, {"integrations": 0, "first": None, "last": None})
            if accepted:
                row["integrations"] += 1
                row["first"] = min(row["first"] or event["at"], event["at"])
                row["last"] = max(row["last"] or event["at"], event["at"])
        if accepted:
            recent.append((event["at"], position, event))
            if member_id is not None and (member_id not in firsts or event["at"] < firsts[member_id]["at"]):
                firsts[member_id] = event  # the account's first integration: the earliest instant, then the ledger's order
    totals["judge_failures"] = sum(1 for event in events if event["type"] == "error" and event["judge"])
    totals["judge_runs"] = judge_runs(events)

    # An order that is no score: the login, as a dictionary lists it; an account without a login comes after, by number.
    named = sorted(((member_id, row) for member_id, row in members.items() if row["integrations"]),
                   key=lambda item: (login_of(item[0]) is None, (login_of(item[0]) or "").lower(), item[0]))
    recent.sort(key=lambda item: (item[0], item[1]), reverse=True)
    short.sort(key=lambda item: (item[0], item[1]), reverse=True)
    answers.sort(key=lambda item: (item[0], item[1]), reverse=True)
    integrations = totals["integrations"]
    # The deals whose ask named a part of the project, the latest first: what each line says, and no member.
    named_parts = sorted(((event["at"], position, event) for position, event in enumerate(events)
                          if event["type"] == "deal" and event["prefer"] is not None), key=lambda item: (item[0], item[1]), reverse=True)
    not_kept = {}
    for _, _, event in named_parts:
        if not event["prefer"]["kept"]:
            not_kept[event["prefer"]["because"]] = not_kept.get(event["prefer"]["because"], 0) + 1

    def first(event):
        """True for the first integration of its account in this project, over the whole ledger (never for an
        account the ledger does not number)."""
        return firsts.get(event["member_id"]) is event

    wins = []
    for at, _, event in recent:  # every integration, the latest first; a commit has one line (once()), so one card
        if win_name(event["commit"]) is None:
            continue
        wins.append({"commit": event["commit"], "at": iso(at), "task": event["task"], "title": titles.get(event["task"], ""),
                     "member_id": event["member_id"], "login": login_of(event["member_id"]), "model": event["model"],
                     "first": first(event), "judged": event["judged"], "changed": event["changed"],
                     **{key: event[key] for key in ("headline", "figure", "measures", "measures_left_out", "outputs", "suspects")}})
    data = {
        "protocol": hive.PROTOCOL,
        "project": project,
        "generated_at": iso(now),
        "tasks": None if tasks is None else {**tasks, "total": sum(tasks.values())},
        "totals": totals,
        "week": {"since": iso(since), "integrations": week["integrations"], "members": len(week["ids"]),
                 "judged": week["judged"], "accepted": week["accepted"], "acceptance_rate": rate(week["accepted"], week["judged"])},
        "members": [{"id": member_id, "login": login_of(member_id), "integrations": row["integrations"],
                     "first_integration": iso(row["first"]), "last_integration": iso(row["last"]),
                     "card": card_name(member_id), "badge": badge_name(member_id)} for member_id, row in named],
        "members_without_integration": len(members) - len(named),
        "models": model_rows(models),
        "recent": [{"at": iso(at), "task": event["task"], "title": titles.get(event["task"], ""), "member_id": event["member_id"],
                    "login": login_of(event["member_id"]), "commit": event["commit"], "headline": event["headline"],
                    "figure": event["figure"], "first": first(event),
                    "card": win_name(event["commit"]), "page": win_page_name(event["commit"])} for at, _, event in recent[:RECENT_SHOWN]],
        "refusals": [{"reason": reason, "count": count}
                     for reason, count in sorted(refusals.items(), key=lambda item: (-item[1], item[0] or "~"))],
        "ended_by_hive": [{"reason": reason, "count": count} for reason, count in sorted(ended.items())],
        # Line by line and without a member: the candidates refused for a figure whose line keeps what the judge
        # measured, and the deals whose ask named a part of the project.
        "short_of_a_figure": [{"at": iso(at), "task": event["task"], "title": titles.get(event["task"], ""), "reason": event["reason"],
                               "asked": {"metric": goals[event["task"]], **asked[event["task"]]}
                               if event["reason"] == "goal_not_met" and event["task"] in asked else None,
                               "measures": event["measured"]["measures"], "measures_left_out": event["measured"]["measures_left_out"]}
                              for at, _, event in short[:SHORT_SHOWN]],
        "short_of_a_figure_left_out": max(0, len(short) - SHORT_SHOWN),
        # The probes' answers, line by line and without a member: what the judge measured of a correct candidate for a
        # task that asked one thing to be tried (hive.probe_answer).
        "probe_answers": [{"at": iso(at), "task": event["task"], "title": titles.get(event["task"], ""), "reason": event["reason"],
                           "asked": {"metric": goals[event["task"]], **asked[event["task"]]} if event["task"] in asked else None,
                           "measures": event["measured"]["measures"], "measures_left_out": event["measured"]["measures_left_out"]}
                          for at, _, event in answers[:SHORT_SHOWN]],
        "probe_answers_left_out": max(0, len(answers) - SHORT_SHOWN),
        "preferences": {"named": len(named_parts), "kept": sum(1 for _, _, event in named_parts if event["prefer"]["kept"]),
                        "not_kept": [{"because": because, "count": not_kept[because]} for because in PREFER_WORDS if because in not_kept],
                        "recent": [{"at": iso(at), "task": event["task"], "title": titles.get(event["task"], ""), **event["prefer"]}
                                   for at, _, event in [item for item in named_parts if item[2]["prefer"]["because"] != UNLISTED][:PREFERS_SHOWN]]},
        "measures": {
            "yield": rate(totals["accepted"], totals["judged"]),
            "time_to_answer_seconds": None,  # the ledger says when a candidate was answered, not when it was pushed
            "judge_runs_per_integration": round(totals["judge_runs"] / integrations, 2) if integrations else None,  # judge_runs()
            "waiting": read_waiting(state, now),
        },
        "ledger": {"lines": lines, "unreadable_lines": skipped, "events_left_out": lines - skipped - len(usable),
                   "lines_after_now": after, "repeated_lines": repeated},
    }
    data["trusted_base"] = read_base(state)
    # The hive's tally, once, for the two sections it gives, of the lines the page counts: each answer once, none from the future.
    exempt = hive.own_accounts(events, settings) if settings is not None else ()  # (the owner as its own bee, by its deals' login)
    counts = counted(listed, [event["tally"] for event in events if event.get("tally") is not None], now, settings, exempt) if listed is not None else None
    data["attention"] = attention(counts, titles) if counts is not None else None
    data["map"] = task_map(listed, counts, titles) if counts is not None else None
    # The forecast in numbers and codes (summary.json), and its lines in the hive's own sentences (index.html alone).
    data["forecast"] = foreseen[0] if foreseen is not None else None
    data["_forecast_lines"] = foreseen[1] if foreseen is not None else None
    data["stats_json"] = compare_stats(read_json(state, "stats.json"), models)
    data["_wins"] = wins  # for the cards; not part of summary.json
    # What the project's file of settings says (--project), for index.html alone: its kind of judge, a word of the hive's
    # own, and whom it takes. Nothing is shown of a file that does not load.
    judge = told.get("judge") if told is not None else None
    data["_judge"] = judge["kind"] if isinstance(judge, dict) and judge.get("kind") in hive.JUDGES else None
    data["_takes"] = takes_of(told) if told is not None else None
    return data


def takes_of(config):
    """Whose account may be dealt a task, in one sentence of this file's, from the project's settings as the hive loads
    them: only the accounts it names (members.only), or accounts of the age it asks (members.min_account_age_days).
    « May »: the settings say who can be, not who will be (a barred account, a full roll or a wait still decides)."""
    members = config.get("members") if isinstance(config.get("members"), dict) else {}
    age = members.get("min_account_age_days")
    if isinstance(members.get("only"), list):
        return "Only the accounts this project invites may be dealt a task."
    if type(age) is int and age > 0:
        return f"GitHub accounts aged {age:,} days or more may be dealt a task."
    return "Any GitHub account may be dealt a task." if age == 0 else None


def win_name(commit):
    """wins/<commit>.svg for a 40-hex commit id, else None: a card exists only under a name made of nothing else."""
    name = f"wins/{commit}.svg" if isinstance(commit, str) else None
    return name if name is not None and WIN_NAME.match(name) else None


def model_rows(models):
    """The models' table, from {model: {"judged", "accepted", "ids": the accounts behind them}}: a row {"model",
    "judged", "accepted", "acceptance_rate", "too_few_members"} for each model (None: no model declared).

    A row says how many candidates were judged, and its rate, only when at least MODEL_MEMBERS_MIN accounts stand
    behind it. The others say « too few members to show » (too_few_members, with judged and the rate None) and keep
    the number accepted, which the pages of the accepted contributions say anyway. The page also prints the project's
    totals, so what the rows keep back can be had from the totals and the rows shown: more rows are kept back, the
    one with the fewest accounts first, until those kept back have MODEL_MEMBERS_MIN accounts between them, or all
    are. The rows shown come first, the most judged first; the rows kept back follow in the alphabetical order of
    their names, an order that says nothing of their figures."""
    rows = sorted(models.items(), key=lambda item: (len(item[1]["ids"]), item[0] or ""))
    kept_back = [item for item in rows if len(item[1]["ids"]) < MODEL_MEMBERS_MIN]
    shown = rows[len(kept_back):]
    while kept_back and shown and len(set().union(*(row["ids"] for _, row in kept_back))) < MODEL_MEMBERS_MIN:
        kept_back.append(shown.pop(0))
    shown.sort(key=lambda item: (-item[1]["judged"], -item[1]["accepted"], item[0] or ""))
    kept_back.sort(key=lambda item: item[0] or "")
    return [{"model": model, "judged": row["judged"], "accepted": row["accepted"],
             "acceptance_rate": rate(row["accepted"], row["judged"]), "too_few_members": False} for model, row in shown] \
        + [{"model": model, "judged": None, "accepted": row["accepted"], "acceptance_rate": None, "too_few_members": True}
           for model, row in kept_back]


def compare_stats(stats, models):
    """« agrees », « differs » or « absent »: whether stats.json, which the hive writes from the same ledger, gives
    the models' figures this page counted. The page shows its own count either way; a difference is a stale file."""
    if not isinstance(stats, dict) or not isinstance(stats.get("models"), dict):
        return "absent"
    counted = {model or "undeclared": {"judged": row["judged"], "accepted": row["accepted"],
                                       **({"answered": row["answered"]} if row.get("answered") else {})} for model, row in models.items()}
    return "agrees" if stats["models"] == counted else "differs"


# ---------------------------------------------------------------------------------------------------------------
# One builder for HTML and SVG: whatever it is given is escaped, unless the builder made it itself


class Markup(str):
    """Text that is already safe in HTML and in SVG. Only el() and the constants of this file make one."""


class Link(str):
    """An address this file built itself: el() accepts no other value for href."""


TAGS = frozenset("html head meta title style body header main footer section nav div span p a h1 h2 h3 table thead tbody tr th td "
                 "ul li details summary code strong b svg rect path text".split())
VOID = frozenset(("meta",))
ATTRIBUTE = re.compile(r"[A-Za-z][A-Za-z0-9-]*\Z")
FORBIDDEN_ATTRIBUTES = frozenset(("style", "src", "srcdoc", "srcset", "action", "formaction", "data", "poster", "ping", "background"))


def escaped(value):
    """Any value as text that is safe between tags and inside a quoted attribute, in HTML and in XML: the five
    characters escaped, and no character that XML cannot hold or that cannot be written (controls, surrogates)."""
    return html.escape("".join(c for c in str(value) if c in "\n\t" or unicodedata.category(c)[0] != "C"), quote=True)


def el(name, /, *children, **attributes):
    """One element. Children that are not Markup are escaped; attribute values always are. No element that runs or
    loads anything can be made: the names are listed, « on… » attributes are refused, href takes a Link only, and a
    style holds one of this file's two constants (the pages' CSS, the cards' CARD_CSS) and nothing else."""
    if name not in TAGS:
        raise ValueError(f"element not allowed: {name}")
    if name == "style" and not (len(children) == 1 and not attributes and (children[0] is CSS or children[0] is CARD_CSS)):
        raise ValueError("a style is one of this file's two constants")
    written = []
    for key, value in attributes.items():
        if value is None:
            continue
        key = key.rstrip("_").replace("_", "-")
        if not ATTRIBUTE.match(key) or key.lower().startswith("on") or key.lower() in FORBIDDEN_ATTRIBUTES:
            raise ValueError(f"attribute not allowed: {key}")
        if key.lower() == "href" and not isinstance(value, Link):
            raise ValueError("href takes an address this file built")
        written.append(f' {key}="{escaped(value)}"')
    if name in VOID:
        return Markup(f"<{name}{''.join(written)} />")
    return Markup(f"<{name}{''.join(written)}>{inner(children)}</{name}>")


def inner(children):
    parts = []
    for child in children:
        if isinstance(child, (list, tuple)):
            parts.append(inner(child))
        elif child is not None:
            parts.append(child if isinstance(child, Markup) else escaped(child))
    return "".join(parts)


def member_link(login):
    """https://github.com/<login>, for a login that matches GitHub's pattern; None for anything else."""
    return Link("https://github.com/" + urllib.parse.quote(login, safe="", errors="replace")) if matching(login, LOGIN) else None


def commit_link(repo_url, commit):
    """<repository>/commit/<40 hex>, when the repository's address was given and checked; else None."""
    if matching(repo_url, REPO_URL) and matching(commit, SHA):
        return Link(f"{repo_url}/commit/{urllib.parse.quote(commit, safe='', errors='replace')}")
    return None


# ---------------------------------------------------------------------------------------------------------------
# The page

# One style for index.html and for the page of each integration (body class « one »: a narrower column).
# Colours: the four parts of the bar are four hues in a fixed order, checked for both surfaces (light #fcfcfb, dark
# #1a1a19) for colour-blind and normal vision; two of them are faint on the light surface, which is why each part's
# number is written beside its swatch. Text never wears a data colour: it is --ink or --ink2, which stand at 19:1 and
# 7.4:1 on the light page and surface, 16:1 and 9.6:1 on the dark ones (TestColours, in test_page.py, computes them, and
# those on --tint, from this style).
# Narrow screens (40rem and less): a « stack » table shows each row as a block, see table(); the two boxes of the first
# screen stand one above the other.
# What a stranger reads first is unfolded; what the architect reads most is folded (« details »), with its heading in
# its « summary », so that a folded block keeps its title (render_html()). --tint, behind the latest contribution,
# holds --ink and --ink2 at 7:1 or more, light and dark.
CSS = Markup("""
:root{color-scheme:light dark;--page:#f9f9f7;--surface:#fcfcfb;--ink:#0b0b0b;--ink2:#52514e;--line:#e1e0d9;--honey:#a86d00;--tint:#fbf3e1;
--s1:#2a78d6;--s2:#eb6834;--s3:#1baf7a;--s4:#eda100}
@media (prefers-color-scheme:dark){:root{--page:#0d0d0d;--surface:#1a1a19;--ink:#f0efec;--ink2:#c3c2b7;--line:#2c2c2a;
--honey:#e9ab22;--tint:#262017;--s1:#3987e5;--s2:#d95926;--s3:#199e70;--s4:#c98500}}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--page);color:var(--ink);font:16px/1.55 system-ui,-apple-system,"Segoe UI",sans-serif;overflow-wrap:break-word}
main,header,footer{max-width:60rem;margin:0 auto;padding:0 1rem}
.one main,.one header,.one footer{max-width:40rem}
header{padding-top:1.5rem}
footer{padding:1.5rem 1rem 3rem;color:var(--ink2);font-size:.85rem}
.hive,.kicker{margin:0;color:var(--ink2);font-size:.85rem;letter-spacing:.08em;text-transform:uppercase}
.top{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:baseline;gap:.2rem 1rem;margin-bottom:.6rem}
nav{display:flex;flex-wrap:wrap;gap:.2rem 1.1rem;font-size:.92rem}
h1{margin:.1rem 0 .3rem;font-size:2rem;line-height:1.2;overflow-wrap:anywhere}
h2{margin:0 0 .8rem;font-size:1.15rem}
h2.kicker{margin:0 0 .2rem}
h3{margin:0;font-size:1.05rem}
p{margin:.4rem 0}
.lead{margin:0;font-size:1.05rem;overflow-wrap:anywhere}
.what{margin:.3rem 0 0;color:var(--ink2);overflow-wrap:anywhere}
.none,.latest{margin:1rem 0 0;padding:.7rem 1rem;border:1px solid var(--line);border-left:4px solid var(--honey);border-radius:6px;background:var(--surface)}
.latest{background:var(--tint)}
.latest p{margin:.2rem 0;overflow-wrap:anywhere}
.figure{margin:.1rem 0 .2rem;font-size:2.3rem;font-weight:700;line-height:1.1;overflow-wrap:anywhere}
.figure span{display:block;margin-top:.2rem;font-size:1.1rem;line-height:1.3}
h1.figure{margin:.3rem 0 .6rem;font-size:3.4rem;line-height:1.05}
h1.figure span{margin-top:.3rem;font-size:1.25rem}
.story{overflow-wrap:anywhere}
section{margin:1.5rem 0;padding:1.1rem 1.1rem 1.2rem;background:var(--surface);border:1px solid var(--line);border-radius:10px}
.hero{display:grid;grid-template-columns:minmax(0,1.5fr) minmax(0,1fr);gap:1rem;margin:1.5rem 0 0}
.hero>section{margin:0}
.hero>.join{border-left:1px solid var(--line);border-top:4px solid var(--honey)}
.big{margin:.3rem 0 0;font-size:2.4rem;font-weight:700;line-height:1.1;font-variant-numeric:tabular-nums}
.big span{font-size:1.1rem;font-weight:400;color:var(--ink2)}
ul.legend{display:flex;flex-wrap:wrap;gap:.2rem 1.2rem;margin:.3rem 0;padding:0;list-style:none;font-size:.92rem}
ul.members{display:flex;flex-wrap:wrap;gap:.5rem;margin:0 0 .6rem;padding:0;list-style:none}
ul.members li{padding:.25rem .8rem;border:1px solid var(--line);border-radius:999px;background:var(--page);font-size:.92rem}
h2.more{margin:2.2rem 0 .4rem}
details{margin:.8rem 0;background:var(--surface);border:1px solid var(--line);border-radius:10px}
summary{cursor:pointer;padding:.8rem 1.1rem}
summary h3{display:inline}
details[open]>summary{border-bottom:1px solid var(--line)}
details>.in{padding:.4rem 1.1rem 1.1rem}
section details,details details{background:var(--page)}
section details>summary,details details>summary{padding:.55rem .9rem}
.lines p{margin:.2rem 0;font:.84rem/1.5 ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;overflow-wrap:anywhere}
a{color:inherit;text-decoration:underline;text-decoration-color:var(--honey);text-decoration-thickness:2px;text-underline-offset:3px}
a:hover{text-decoration-color:var(--ink)}
a:focus-visible,summary:focus-visible{outline:3px solid var(--honey);outline-offset:2px;border-radius:4px}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(8rem,1fr));gap:.9rem 1.2rem}
.label{color:var(--ink2);font-size:.85rem}
.value{font-size:1.7rem;font-weight:600;line-height:1.25}
.note{color:var(--ink2);font-size:.8rem;overflow-wrap:anywhere}
.sw{display:inline-block;width:.65rem;height:.65rem;margin-right:.4rem;border-radius:2px}
.s1{fill:var(--s1);background:var(--s1)}.s2{fill:var(--s2);background:var(--s2)}
.s3{fill:var(--s3);background:var(--s3)}.s4{fill:var(--s4);background:var(--s4)}
.bar{display:block;width:100%;height:8px;margin:1rem 0 .2rem;border-radius:4px;overflow:hidden;background:var(--line)}
.gap{fill:var(--surface)}
.scroll{overflow-x:auto}
table{width:100%;border-collapse:collapse;font-size:.92rem}
th,td{padding:.4rem .7rem .4rem 0;text-align:left;vertical-align:top;border-bottom:1px solid var(--line)}
thead th{color:var(--ink2);font-size:.8rem;font-weight:600;white-space:nowrap}
tbody tr:last-child th,tbody tr:last-child td{border-bottom:0}
tbody th{font-weight:600}
.n{text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums}
.soft{color:var(--ink2);font-weight:400}
.nw{white-space:nowrap}
.plain tbody th{font-weight:400;overflow-wrap:anywhere}
.plain tr.asked th,.plain tr.asked td{font-weight:600}
code{font:.88em ui-monospace,SFMono-Regular,Consolas,monospace}
.login{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace}
.copy{display:block;margin:.5rem 0;padding:.6rem .7rem;border:1px solid var(--line);border-radius:6px;white-space:pre-wrap;
overflow-wrap:anywhere;user-select:all}
.card>svg{display:block;max-width:100%;height:auto;margin:.2rem 0 1rem}
.join{border-left:4px solid var(--honey)}
.go{display:inline-block;margin:.5rem .8rem 0 0;padding:.45rem .9rem;border:2px solid var(--honey);border-radius:6px;font-weight:600;text-decoration:none}
.go:hover{border-color:var(--ink)}
@media (min-width:40.01rem){.stack th,.stack td a,.stack td code{white-space:nowrap}.stack td{overflow-wrap:anywhere}.stack table{min-width:27rem}}
@media (max-width:40rem){
.hero{grid-template-columns:1fr}
.stack table,.stack tbody,.stack tr,.stack th,.stack td{display:block}
.stack thead{display:none}
.stack tr{padding:.55rem 0;border-bottom:1px solid var(--line)}
.stack tbody tr:last-child{border-bottom:0}
.stack th,.stack td{padding:.1rem 0;border:0;text-align:left;white-space:normal;overflow-wrap:anywhere}
.stack td{position:relative;min-height:1.5rem;padding-left:6.5rem}
.stack td::before{content:attr(data-label);position:absolute;left:0;top:.2rem;width:6.2rem;color:var(--ink2);font-size:.8rem}
.stack td.n{display:inline-block;min-height:0;padding:.1rem 1.1rem .1rem 0}
.stack td.n::before{position:static;margin-right:.4rem}
}
""")
CSP = "default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'"


def percent(value):
    """A share in whole percent, never « 100 % » where it is short of all, nor « 0 % » where it is more than none."""
    if value is None:
        return "n/a"
    return f"{min(99, max(1, round(100 * value))) if 0 < value < 1 else 100 * value:.0f} %"


def day(stamp):
    return stamp[:10]


def duration(seconds):
    hours = seconds // 3600
    return "under an hour" if hours < 1 else f"{hours} h" if hours < 48 else f"{hours // 24} d"


def tile(label, value, note=None, swatch=None):
    return el("div", el("div", swatch and el("span", class_=f"sw {swatch}"), label, class_="label"),
              el("div", value, class_="value"), note and el("div", note, class_="note"), class_="tile")


def table(head, rows, stack=True, ids=None, looks=None):
    """A table; `head` is [(title, is a number)], and a row's first cell is its header. With `stack`, a narrow screen
    shows each row as a block of « title  value » lines (each cell carries its column's title in data-label, which the
    style prints before it): no table is wider than a phone. `ids` and `looks` give each row an anchor and a class."""
    def cell(position, content):
        css = "n" if head[position][1] else None
        return el("th", content, scope="row", class_=css) if position == 0 else el("td", content, class_=css, data_label=head[position][0])
    body = [el("tr", [cell(i, c) for i, c in enumerate(row)], id=ids[n] if ids else None, class_=looks[n] if looks else None)
            for n, row in enumerate(rows)]
    return el("div", el("table", el("thead", el("tr", [el("th", title, scope="col", class_="n" if number else None) for title, number in head])),
                        el("tbody", body)), class_="scroll stack" if stack else "scroll plain")


def member_cell(login, member_id):
    """A member, linked to their GitHub profile when the login is a checked one; the account's number when the
    login is not known (or no longer theirs); « unknown » when the account itself is not. A login is set in a
    fixed-width face (the class « login »), where letters that look alike elsewhere differ."""
    link = member_link(login) if login is not None else None
    if link is not None:
        return el("a", login, href=link, rel="nofollow noopener", class_="login")
    return el("span", "unknown" if member_id is None else f"account {member_id}", class_="soft")


def task_cell(item):
    """A task in a table: its identifier and its title from the feed; « unknown » when the line names none."""
    return [el("code", item["task"]), " ", el("span", item["title"], class_="soft")] if item["task"] else el("span", "unknown", class_="soft")


def asked_words(item):
    """What a candidate refused for a figure was asked, as far as this page knows it. For the goal of a task whose
    figure is a gain and whose bound the task file gave: « at least 2.0 % · instructions n6 », and, when the goal asks
    more than that bound, how many further conditions and on which figures: the bound may be met and the candidate
    refused for one of them. For a goal this page was not told, the words say so; for a figure the project requires
    of every contribution, the hive's own words for that refusal: the project's file, which sets those figures, is
    not given to this page."""
    asked = item["asked"]
    if asked is None:
        return "the task's goal (its figure is not known to this page)" if item["reason"] == "goal_not_met" else hive.REASONS[item["reason"]]
    bound = " and ".join(filter(None, [f"at least {gain_text(asked['min'])}" if asked["min"] is not None else None,
                                       f"at most {gain_text(asked['max'])}" if asked["max"] is not None else None]))
    more = f", and {asked['more']} more condition{'' if asked['more'] == 1 else 's'} of the task's goal" if asked["more"] else ""
    on = f" (on {', '.join(name.replace('_', ' ') for name in asked['also'])})" if more and asked["also"] else ""
    return f"{bound} · {asked['metric'].replace('_', ' ')}{more}{on}"


def measured_words(item):
    """What the judge measured of a candidate refused for a figure: SHORT_MEASURES of its measures, each with the
    reading its own flags give (reading()), and how many more the ledger keeps. The task's own figure comes first when
    the page was told which, then the figures the goal's further conditions are on (what was missed is then among
    those shown), then the others in read_report()'s order."""
    also = item["asked"]["also"] if item["asked"] else ()
    shown = sorted(item["measures"], key=lambda row: (not row["goal"], row["metric"] not in also))[:SHORT_MEASURES]  # (a stable sort)
    more = len(item["measures"]) - len(shown) + item["measures_left_out"]
    return "; ".join(f"{gain_text(row['gain'])} · {row['metric'].replace('_', ' ')}: {reading(row)}" for row in shown) \
        + (f"; and {more:,} more in the ledger" if more else "")


def prefer_words(prefer):
    """One sentence for what a deal's line says of the part its ask preferred, as the children of a cell: this file's
    words around the part's name, which the ledger holds as the project's tasks write it (read_prefer)."""
    if prefer["kept"]:
        return ["The ask named ", el("code", prefer["file"]), ", and the hive kept it: the task dealt is one of that part."]
    return ["The ask named ", el("code", prefer["file"]), "; the hive did not keep it: ", PREFER_WORDS[prefer["because"]], "."]


def progress_bar(tasks):
    """One thin bar, split into the four states, with the same surface gap between touching parts."""
    total, parts, offset = tasks["total"], [], 0
    for position, status in enumerate(STATUSES, 1):
        count = tasks[status]
        if not count:
            continue
        parts.append(el("rect", el("title", f"{count} {STATUS_WORDS[status]}"), class_=f"s{position}",
                        x=f"{100 * offset / total:.3f}%", y="0", width=f"{100 * count / total:.3f}%", height="8"))
        if offset:  # drawn after the part, so that it shows: two pixels of surface between touching parts
            parts.append(el("rect", class_="gap", x=f"{100 * offset / total:.3f}%", y="0", width="2", height="8"))
        offset += count
    label = ", ".join(f"{tasks[status]} {STATUS_WORDS[status]}" for status in STATUSES)
    return el("svg", parts, class_="bar", role="img", aria_label=f"Tasks: {label}")


WHAT = ("A project of La Ruche: volunteers' AI coding assistants do its tasks one at a time, "
        "and a judge in a sandbox decides what is integrated.")  # what a stranger is told first, in one sentence
# The hive's own home page (tools/hive/home.py), where its GitHub Pages serve it: the brand at the top and the footer
# lead there. Made from the hive's own address (tools/hive/address), never from a project's.
HIVE_HOME = Link("https://" + hive.HIVE_REPOSITORY.partition("/")[0].lower() + ".github.io/" + hive.HIVE_REPOSITORY.partition("/")[2] + "/")
# The forecast's level as « Work ahead » says it in « This week » (LEVEL_WORDS says what each means, under it).
WORK_AHEAD = {"ok": "Enough", "soon": "Running low", "urgent": "Running out", "starving": "None left", "unknown": "Too early to tell",
              "paused": "Paused"}
ENDED_BY_HIVE = "Ended by the hive, at no cost to the member"  # the name of what HIVE_SIDE counts
TOO_FEW = "too few members to show"  # in place of a model's judged count and rate (model_rows)
MODELS_NOTE = (f"How many candidates of a model were judged, and its rate, are shown once at least {MODEL_MEMBERS_MIN} members stand "
               "behind them: with fewer, they would be figures about those members. A probe's answers are not counted here: a model "
               "whose candidates were all answers shows 0 judged.")


def reasons_cell(refused):
    """A task's refusals by reason, as the children of a cell: « judge_refused (3), goal_not_met (1) », or « none »."""
    return [[el("code", r["reason"]), f" ({r['count']:,})", "" if r is refused[-1] else ", "] for r in refused] or "none"


def codes(ids):
    """Task ids, each in the fixed-width face, between commas."""
    return [[el("code", task_id), "" if position == len(ids) - 1 else ", "] for position, task_id in enumerate(ids)]


def left_out(count, what):
    return f" {what}, not listed: {count:,}." if count else ""


def attention_block(attention):
    """The section on the tasks that need attention (attention()): the starving alarm first, then four counters, then
    the stuck tasks and the rule that makes a task stuck, the other tasks refused or run out often, and the runs spent
    without an answer, by kind."""
    block = []
    if attention.get("grace_tightened"):  # (one fixed sentence, and its end: no account is named)
        block.append(el("p", [el("strong", "Grace withdrawn from newcomers: "),
                              f"within {hive.TIGHTEN_HOURS} hours, {hive.TIGHTEN_ACCOUNTS} accounts or more with no contribution accepted on the "
                              f"project each ended {hive.TIGHTEN_ENDINGS} deals without one (given back, left to run out or refused before the "
                              "judge), so until " + attention["grace_tightened"]["until"] + " the wait of every account with no accepted "
                              "contribution doubles with each such deal after its first; accounts with one keep the project's grace."]))
    if attention.get("alarms"):
        block.append(el("p", [el("strong", "Asked for something other than the task: "), codes([a["task"] for a in attention["alarms"]]),
                              ". Two members at least, each with a contribution accepted on the project, gave the task back because "
                              "something in the project (its text, a file) asked for something else. Read the task and its files."
                              + left_out(attention["alarms_left_out"], "Other tasks")]))
    if attention.get("signalled"):
        block.append(el("p", [el("strong", "To be cut again by the cutter: "), codes([s["task"] for s in attention["signalled"]]),
                              ". These tasks are stuck, and most members who failed on them said the task, not its goal, stood in the "
                              "way (unclear, too large, another's, needing something first): no rule cuts them again, whether the "
                              "rule closed them or left them open; the project's cutter, or its architect, does."
                              + left_out(attention["signalled_left_out"], "Other tasks")]))
    if attention["starving"]:
        block.append(el("p", el("strong", "Nothing is left to do: every task is done or closed. Volunteers who ask are dealt nothing "
                                          "until the project publishes new tasks.")))
    block.append(el("div", [tile("Left to do", attention["left"], "open or dealt"),
                            tile("Open", attention["open"]),
                            tile("Dealable now", attention["dealable"], "to a newcomer: no probe, no task sharing a file with a dealt one"),
                            tile("Separate areas", attention["areas"], "at least this many tasks can be held at once")], class_="tiles"))
    if attention["stuck"]:
        rows = [[task_cell(item), item["failures"], reasons_cell(item["refused"]), item["expired"], item["released"]] for item in attention["stuck"]]
        block.append(table([("Task", False), ("Members who failed", True), ("Refusals by reason", False), ("Deals that ran out", True),
                            ("Given back as out of reach", True)], rows))
    else:
        block.append(el("p", "No task is stuck.", class_="soft"))
    block.append(el("p", f"A task is stuck when {attention['stuck_members']} different members, each with a contribution accepted on "
                         "the project, failed on it: the judge examined their candidate and refused it, their deal ran out, or "
                         "they gave it back as out of their reach. "
                         "Such a task is to be cut again into smaller ones. No member is named."
                         + left_out(attention["stuck_left_out"], "Stuck tasks"), class_="note"))
    least = attention["often_least"]
    block.append(el("p", el("strong", f"Refused or run out {least} times or more")))
    if attention["often"]:
        rows = [[task_cell(item), item["times"], reasons_cell(item["refused"]), item["expired"], item["released"]] for item in attention["often"]]
        block.append(table([("Task", False), ("Times", True), ("Refusals by reason", False), ("Deals that ran out", True),
                            ("Given back as out of reach", True)], rows))
    else:
        block.append(el("p", "No other task left to do was refused or ran out that often.", class_="soft"))
    block.append(el("p", f"The tasks left to do, stuck ones aside, whose candidates were refused, or whose deals ran out at their member's "
                         f"cost or were given back as out of reach, {least} times or more in all, whoever the members, the most first. "
                         "What the hive or the project ended at no cost to the member is not counted. No member is named."
                         + left_out(attention["often_left_out"], "Tasks"), class_="note"))
    if attention.get("reported") is not None:
        block.append(el("p", el("strong", "Reported by members")))
        if attention["reported"]:
            rows = [[task_cell(item), [[el("code", s["code"]), f" ({s['count']:,})", "" if s is item["signals"][-1] else ", "] for s in item["signals"]],
                     item["others"]] for item in attention["reported"]]
            block.append(table([("Task", False), ("Codes, by members with an accepted contribution", False), ("Codes said by others", True)], rows))
        else:
            block.append(el("p", "No member with an accepted contribution reported anything of the tasks left to do.", class_="soft"))
        block.append(el("p", "What members said of a task beside a candidate or a deal given back, as codes of the hive's own (the protocol "
                             "lists them): a code counts each member once, and only those with a contribution accepted on the project "
                             "before they said it are counted; the last column counts the codes others said. A code changes nothing "
                             "the hive decides. No member is named."
                             + left_out(attention["reported_left_out"], "Tasks"), class_="note"))
    block.append(el("p", el("strong", "Runs spent without an answer")))
    if attention["errors"]:
        last = attention["errors"][-1]
        block.append(el("p", [[el("code", e["kind"]), f" ({e['count']:,}): {ERROR_WORDS[e['kind']]}", "." if e is last else "; "]
                              for e in attention["errors"]]))
        block.append(el("p", "On the tasks ", codes(attention["errors_on"]), "." + left_out(attention["errors_on_left_out"], "Other tasks"),
                        class_="note"))
    else:
        block.append(el("p", "None: every run that took a candidate gave it an answer.", class_="soft"))
    return block


LEVEL_WORDS = {  # what each level of the forecast means (hive.forecast; docs/cutter.md, "The forecast"), under the level
    "paused": "the project's file pauses it",
    "starving": "nothing is left to do",
    "unknown": f"fewer than {hive.FORECAST_LEAST} acceptances in the last {hive.PACE_HOURS} hours: too few to tell",
    "urgent": f"at the fastest, the tasks left run out before the next cut (within {hive.URGENT_DAYS} days where nobody is dealt cuts), "
              f"or with the backlog within {hive.URGENT_DAYS} days",
    "soon": f"at the fastest, the tasks left and the backlog run out within {hive.SOON_DAYS} days",
    "ok": f"at the fastest, the tasks left and the backlog last {hive.SOON_DAYS} days or more",
}


def forecast_block(said, lines):
    """The block on the project's forecast (read_forecast): its level first, with what it means (render_html() says the
    level in the block's summary too); then the suggestions apart, in a box of their own, each with the setting or the
    file it names; then the forecast's own lines (hive.forecast_lines), as `hive.py forecast` prints them, folded. Numbers,
    codes, dates, the project's repository and the hive's fixed sentences: nothing else is in them."""
    told = [line for line in lines if not line.startswith("SUGGEST ")]
    asked = [line.partition(": ") for line in lines if line.startswith("SUGGEST ")]
    block = [el("div", tile("Level", said["level"], LEVEL_WORDS[said["level"]]), class_="tiles")]
    if asked:
        block.append(el("div", el("p", el("strong", "Suggested")), [el("p", el("code", head[len("SUGGEST "):]), ": ", rest) for head, _, rest in asked],
                        class_="none"))
    elif said["level"] != "paused":
        block.append(el("p", "Nothing is suggested.", class_="soft"))
    block.append(el("details", el("summary", "The forecast's lines, as « hive.py forecast » prints them"),
                    el("div", [el("p", line) for line in told], class_="in lines")))
    block.append(el("p", "Read after each run from the ledger, the tasks and the backlog of the published branch, as the hive's "
                         "« hive.py forecast » prints it: it decides nothing. « At the fastest » is the quick end of the probable range "
                         "of the pace. No member is named.", class_="note"))
    return block


def task_status(status):
    """A task's status in words, after the swatch of its part of the progress bar, on one line."""
    return el("span", el("span", class_=f"sw s{STATUSES.index(status) + 1}"), STATUS_WORDS[status], class_="nw")


def map_block(found):
    """The section on the map of the tasks (task_map()): how many there are of each status; when the tasks are linked,
    how many were cut again and how many wait for a task they need; then the tasks in the order of the tree, a step in
    for each cut (a sign the page draws, which a screen reader skips: the « Cut from » column says it in words), and
    what the order is. Flat when no task names a parent or needs another: the task and its status alone."""
    statuses = ", ".join(f"{found[status]:,} {STATUS_WORDS[status]}" for status in STATUSES)
    block = [el("p", f"Tasks: {found['tasks']:,} ({statuses}).")]
    if found["linked"]:
        block.append(el("p", (f"Cut again from another task: {found['cut']:,}, in {found['lineages']:,} lineage(s); the deepest is "
                              f"{found['deepest']:,} cut(s) below its lineage's first task." if found["cut"] else "No task was cut again from another.")
                             + f" Open, with every task it needs done: "
                             f"{found['ready']:,}; open, and waiting for a task it needs: {found['waiting']:,}"
                             + (f", of which {found['on_closed']:,} need a closed task, which will not be done" if found["on_closed"] else "")
                             + ". (The deal does not read what a task needs yet: a task that waits may still be dealt.)"))
    rows = []
    for item in found["rows"]:
        step = el("span", NBSP * 2 * (min(item["depth"], DEPTH_SHOWN) - 1) + CUT_SIGN, aria_hidden="true") if item["depth"] else None
        task = [step, el("code", item["task"]), " ", el("span", item["title"], class_="soft"),
                f" ({item['kind']})" if item["kind"] not in ("work", None) else None,
                el("span", f" · and {item['folded']:,} below it, all done or closed", class_="soft") if item["folded"] else None,
                el("span", f" · {item['after']:,} task(s) before it not listed", class_="soft") if item["after"] else None]
        if not found["linked"]:
            rows.append([task, task_status(item["status"])])
            continue
        needs = [[el("span", el("code", need["task"]), f" {STATUS_WORDS[need['status']]}", class_="nw"),
                  ", " if need is not item["needs"][-1] or item["needs_left_out"] else ""]
                 for need in item["needs"]] + ([f"and {item['needs_left_out']:,} more"] if item["needs_left_out"] else [])
        rows.append([task, task_status(item["status"]), el("code", item["parent"]) if item["parent"] else el("span", "none", class_="soft"),
                     needs or el("span", "none", class_="soft")])
    head = [("Task", False), ("Status", False)] + ([("Cut from", False), ("Waits for", False)] if found["linked"] else [])
    block.append(table(head, rows) if rows else el("p", "The task file holds no task.", class_="soft"))
    if found["linked"]:
        note = ("A task cut again from another is listed under it, a step in. The lineages that hold a task left to do come first; a "
                "branch whose tasks are all done or closed is one row, which counts the tasks below it. When there are more rows than "
                f"{MAP_SHOWN}, those that lead to a task left to do are listed first. « Waits for » names the tasks it needs, and how "
                "they stand: the project's cutter publishes a task once what it needs is done.")
    else:
        note = "No task names a task it was cut from, nor tasks it needs: the tasks are one flat list, those left to do first."
    block.append(el("p", note + left_out(found["rows_left_out"], "Tasks"), class_="note"))
    return block


def fold(anchor, heading, hint, *content):
    """A block for the curious and for the architect (render_html()): folded, its heading in its summary, so that the
    folded block keeps its title, and after it a few words of this file's that say what the block holds."""
    return el("details", el("summary", el("h3", heading), el("span", f" · {hint}", class_="soft")), el("div", content, class_="in"), id=anchor)


def plural(count, word):
    return f"{count:,} {word}{'' if count == 1 else 's'}"


def attention_hint(attention):
    """The words after the heading of the folded block on the tasks that need attention (attention_block()): each of its
    lists that holds something, counted with the rows it leaves out, in the block's order, so that the folded line says
    there is something to read whatever it is; « nothing left to do » first when nothing is."""
    def count(key):
        return len(attention.get(key) or ()) + attention.get(f"{key}_left_out", 0)
    runs = sum(error["count"] for error in attention["errors"])
    said = ["nothing left to do"] if attention["starving"] else []
    said += ["grace withdrawn from newcomers"] if attention.get("grace_tightened") else []
    said += [words for number, words in ((count("alarms"), plural(count("alarms"), "off-task request")),
                                         (count("signalled"), f"{count('signalled'):,} to cut again"),
                                         (count("stuck"), plural(count("stuck"), "stuck task")),
                                         (count("often"), f"{count('often'):,} often refused or run out"),
                                         (count("reported"), f"{count('reported'):,} reported"),
                                         (runs, plural(runs, "run") + " without an answer")) if number]
    return ", ".join(said) or "no task needs attention"


def render_html(data, title, repo_url, join):
    """index.html. The first screen, on a phone too: what this is, in one sentence; how far the project is, beside how
    to take part (the block whose link leads to the join page is at the end of the page); the latest contribution the
    judge accepted, with the figure it measured and who it is credited to. Then this week, the recent integrations and
    the members. Then, folded for the curious and for the architect, each block under its heading: the tasks that need
    attention, the forecast, the map of the tasks, what was refused, the models, the parts of the project that asks
    preferred, three measures. How to take part closes the page."""
    project = data["project"] or "A hive project"
    totals, week, measures, tasks = data["totals"], data["week"], data["measures"], data["tasks"]
    integrations = totals["integrations"]

    if tasks is None:
        progress = el("p", "The project's task list is not published yet.", class_="soft")
    else:
        progress = [el("p", f"{tasks['done']:,}", el("span", f" of {tasks['total']:,} tasks done"), class_="big"),
                    progress_bar(tasks) if tasks["total"] else None,
                    el("ul", [el("li", el("span", class_=f"sw s{position}"), f"{tasks[status]:,} {STATUS_WORDS[status]}")
                              for position, status in enumerate(STATUSES, 1)], class_="legend"),
                    el("p", "A task is done when the judge accepted a candidate for it.",
                       [" Its judge: ", el("a", data["_judge"], href=Link(f"{hive.HIVE_DOCS}docs/{data['_judge']}-judge.md")), "."]
                       if data.get("_judge") else None, class_="note")]
    base = data["trusted_base"]
    takes = None if base is None else el(  # (the project bounds its active members: read_base())
        "p", f"Members: {base['active']:,} active (holding a task, or with a contribution accepted in the last {base['active_days']:,} days); "
             f"the project takes {base['cover']:,} at most. "
             + ("A new member is dealt a task now." if base["takes_new"] else "A new member is dealt a task once there is room."), class_="note")
    if data.get("_takes"):  # (whom its settings take: takes_of())
        takes = [el("p", data["_takes"], class_="note"), takes]
    hero = el("div", el("section", el("h2", "Progress", class_="kicker"), progress, id="progress"), join_block(None, takes, top=True),
              class_="hero")

    if data["recent"]:
        item = data["recent"][0]
        own = win_page_link(item["commit"])
        opening = el("div", el("p", "Latest accepted contribution", class_="label"),
                     el("p", gain_text(item["figure"]["gain"]), el("span", better(item["figure"]["metric"])), class_="figure") if item["figure"]
                     else el("p", "Accepted by the judge", class_="figure"),
                     el("p", el("code", item["task"]), " ", el("span", item["title"], class_="soft")) if item["task"] else None,
                     el("p", "by ", member_cell(item["login"], item["member_id"]), f" · {date(item['at'])}",
                        [" · ", el("a", "what the judge measured", href=own)] if own is not None else None), class_="latest")
    else:
        opening = el("p", "Nothing has been integrated yet. The first contribution the judge accepts will appear here.", class_="none")

    this_week = el("section", el("h2", "This week"), el("div", [
        tile("Integrations", week["integrations"], "in the last 7 days"),
        tile("Members with an integration", week["members"]),
        tile("Candidates judged", week["judged"]),
        tile("Acceptance rate", percent(week["acceptance_rate"]), f"{week['accepted']} accepted of {week['judged']} judged"),
        tile("Work ahead", WORK_AHEAD[data["forecast"]["level"]], LEVEL_WORDS[data["forecast"]["level"]])
        if data.get("forecast") is not None and data["forecast"].get("level") in WORK_AHEAD else None,
    ], class_="tiles"), id="week")

    if data["recent"]:
        rows = []
        for item in data["recent"]:
            task = [el("code", item["task"]), " ", el("span", item["title"], class_="soft")] if item["task"] else el("span", "unknown", class_="soft")
            link = commit_link(repo_url, item["commit"])
            short = el("code", item["commit"][:10]) if item["commit"] else el("span", "n/a", class_="soft")
            own = win_page_link(item["commit"])
            when = el("a", day(item["at"]), href=own) if own is not None else day(item["at"])
            rows.append([when, task, figure_words(item["figure"]) if item["figure"] else el("span", "no figure", class_="soft"),
                         member_cell(item["login"], item["member_id"]), el("a", short, href=link, rel="nofollow noopener") if link is not None else short])
        head = [("Date", False), ("Task", False), ("Measured", False), ("Member", False), ("Commit", False)]
        earlier = rows[RECENT_LISTED:]  # (the latest first, a few of them; those before them folded)
        recent = [table(head, rows[:RECENT_LISTED]),
                  el("details", el("summary", plural(len(earlier), "earlier integration")), el("div", table(head, earlier), class_="in")) if earlier else None,
                  el("p", "A date links to the contribution's own page, wins/<commit>.html: everything the judge measured, how to check it, and its "
                          "card, wins/<commit>.svg. « Measured » is the figure the task asked for when this page was told which, else the largest "
                          "gain beyond the noise.", class_="note")]
    else:
        recent = el("p", "Nothing has been integrated yet.", class_="soft")

    if data["members"]:
        count = len(data["members"])
        listed = [el("li", member_cell(m["login"], m["id"]), " ", el("b", f"{m['integrations']:,}"), " accepted ",
                     el("span", "· ", el("a", "card", href=Link(card_name(m["id"]))), " · ", el("a", "badge", href=Link(badge_name(m["id"]))),
                        class_="soft"), id=f"member-{m['id']}") for m in data["members"]]
        members = [el("ul", listed, class_="members"),
                   el("p", f"{count} member{' has' if count == 1 else 's have'} a contribution the judge accepted. They are listed in the "
                           "alphabetical order of their logins: nobody is ranked, and this page adds up what was refused for the project, "
                           "not for a member. It hides nothing: the hive's ledger is public and records every answer, refused ones included, "
                           "under its member's login. A member is a GitHub account, counted by its numeric id and shown under its latest "
                           "login; a name appears here only with work the judge accepted.", class_="note"),
                   el("p", "Each has a card at members/<account id>.svg and a badge at members/<account id>-badge.svg. They name no login, so "
                           "they stay right when an account is renamed.", class_="note")]
    else:
        members = el("p", "No member has an integration yet.", class_="soft")

    # For the curious and for the architect: folded, each under its heading, with a few words that say what it holds.
    folds = []
    attention = data.get("attention")
    if attention is not None:
        folds.append(fold("attention", "Tasks that need attention", attention_hint(attention), attention_block(attention)))
    if data.get("forecast") is not None and data.get("_forecast_lines"):
        folds.append(fold("forecast", "Forecast", f"level {data['forecast']['level']}", forecast_block(data["forecast"], data["_forecast_lines"])))
    if data.get("map") is not None:
        found = data["map"]
        folds.append(fold("map", "The map of the tasks", plural(found["tasks"], "task") + (f", {found['cut']:,} cut again" if found["cut"] else ""),
                          map_block(found)))

    if data["refusals"]:
        rows = [[el("code", r["reason"]) if r["reason"] else el("span", "unknown", class_="soft"), r["count"],
                 hive.REASONS[r["reason"]] if r["reason"] else "a reason this page does not know"] for r in data["refusals"]]
        refusals = [table([("Reason", False), ("Candidates", True), ("What it means", False)], rows),
                    el("p", "Every refused candidate has its reason code in the ledger. A refusal says something about the candidate, "
                            "not about its member.", class_="note")]
    else:
        refusals = el("p", "No candidate has been refused yet.", class_="soft")
    if data["ended_by_hive"]:  # not refusals: a line of their own, under a name that says whose doing they are
        last = data["ended_by_hive"][-1]
        refusals = [refusals, el("p", el("strong", f"{ENDED_BY_HIVE}: {totals['ended_by_hive']}."), " These candidates were not refused: ",
                                 [[el("code", r["reason"]), f" ({r['count']}), {hive.REASONS[r['reason']]}", "." if r is last else "; "]
                                  for r in data["ended_by_hive"]])]
    if data["short_of_a_figure"]:  # refused for a figure, with what the judge measured: line by line, and no member
        rows = [[day(item["at"]), task_cell(item), el("code", item["reason"]), asked_words(item), measured_words(item)]
                for item in data["short_of_a_figure"]]
        left = data["short_of_a_figure_left_out"]
        refusals = [refusals, el("p", el("strong", "Correct, and short of a figure: what the judge measured.")),
                    table([("Date", False), ("Task", False), ("Refused for", False), ("Asked", False), ("Measured", False)], rows),
                    el("p", "These candidates passed the judge's tests and fell short of a figure: the goal of their task, or one the project "
                            "requires of every contribution. « Measured » gives figures the ledger keeps for them, the task's own first when this "
                            "page was told which; « beyond the noise » and « within the noise » are the judge's own flags. A refusal the ledger "
                            "keeps no figure for is counted above and not listed here. No member is named."
                            + (f" Earlier ones, not listed: {left:,}." if left else ""), class_="note")]
    if data["probe_answers"]:  # a probe's answers: measured, not refused; line by line, and no member
        rows = [[day(item["at"]), task_cell(item), el("code", item["reason"]), asked_words(item), measured_words(item)]
                for item in data["probe_answers"]]
        left = data["probe_answers_left_out"]
        refusals = [refusals, el("p", el("strong", f"Probes answered: {totals['answered']}. What the judge measured.")),
                    table([("Date", False), ("Probe", False), ("Short by", False), ("Asked", False), ("Measured", False)], rows),
                    el("p", "A probe asks one named thing to be tried, without knowing whether it helps. A candidate the judge finds correct "
                            "is its answer, whatever it measured: these were short of the probe's goal, and were neither refused nor "
                            "integrated. One answer from one member is weak evidence. No member is named."
                            + (f" Earlier ones, not listed: {left:,}." if left else ""), class_="note")]
    folds.append(fold("refused", "What was refused, and why", f"{totals['refused']:,} refused" if totals["refused"] else "none refused", refusals))

    if data["models"]:
        def named(row):
            return el("code", row["model"]) if row["model"] is not None else el("span", "undeclared", class_="soft")
        told = [m for m in data["models"] if not m["too_few_members"]]
        shown, rest = told[:MODELS_SHOWN], told[MODELS_SHOWN:]
        rows = [[named(m), m["judged"], m["accepted"], percent(m["acceptance_rate"])] for m in shown]
        if rest:
            judged, accepted = sum(m["judged"] for m in rest), sum(m["accepted"] for m in rest)
            rows.append([el("span", f"{len(rest)} others", class_="soft"), judged, accepted, percent(rate(accepted, judged))])
        kept = [m for m in data["models"] if m["too_few_members"]]
        if len(kept) > MODELS_SHOWN:  # (a name is what a worker declared, any word: those with an acceptance first, and no endless list)
            kept.sort(key=lambda m: not m["accepted"])
        rows += [[named(m), TOO_FEW, m["accepted"], TOO_FEW] for m in kept[:MODELS_SHOWN]]
        if kept[MODELS_SHOWN:]:
            rows.append([el("span", f"{len(kept) - MODELS_SHOWN} more", class_="soft"), TOO_FEW, sum(m["accepted"] for m in kept[MODELS_SHOWN:]), TOO_FEW])
        models = table([("Model", False), ("Judged", True), ("Accepted", True), ("Rate", True)], rows)
    else:
        models = el("p", "No candidate has been judged yet.", class_="soft")
    folds.append(fold("models", "Models", "declared by each worker", models,
                      el("p", "Declared by each worker: a statistic, not a proof. " + MODELS_NOTE, class_="note")))

    preferences = data["preferences"]
    if preferences["named"]:  # what the hive did with the part of the project an ask preferred: line by line, and no member
        rows = [[day(item["at"]), task_cell(item), prefer_words(item)] for item in preferences["recent"]] \
            or [[el("span", "none to list", class_="soft"), "", ""]]
        why = "; ".join(f"{PREFER_WORDS[r['because']]} ({r['count']:,})" for r in preferences["not_kept"])
        folds.append(fold("preferred", "Parts of the project that asks preferred", f"named in {plural(preferences['named'], 'deal')}",
                          el("p", f"Deals whose ask named a part of the project: {preferences['named']:,}. Kept: {preferences['kept']:,}."
                                  + (f" Not kept: {why}." if why else "")),
                          table([("Date", False), ("Task dealt", False), ("What the ask preferred, and what the hive did", False)], rows),
                          el("p", "A member may say which part of the project it prefers: one of the files the project's tasks name. The hive "
                                  "follows it only when its own rules lose nothing by it: the member's last deal was accepted, and at least "
                                  "two tasks of that part were among those it could be dealt anyway. A preference never changes who is "
                                  "served first, and chooses no task. The "
                                  f"latest {PREFERS_SHOWN} are listed, and no member is named. A deal whose preference waits for its "
                                  "member's first accepted deal, or for the next one, is counted above and not listed: the task of a row "
                                  "may be one a member is named for elsewhere on this page, which says nothing refused of a person.",
                             class_="note")))

    waiting = measures["waiting"]
    runs = measures["judge_runs_per_integration"]
    folds.append(fold("measures", "Three measures", f"yield {percent(measures['yield'])}", el("div", [
        tile("Yield", percent(measures["yield"]), f"{totals['accepted']} accepted of {totals['judged']} judged"),
        tile("Time to an answer", "n/a", "the ledger records when a candidate was answered, not when it was pushed"
             + (f"; {waiting['count']} waiting now, the oldest on a task given out {duration(waiting['oldest_seconds'])} ago" if waiting else "")
             + (f"; the last run had no room to judge {waiting['no_room']:,}" if waiting and "no_room" in waiting else "")),
        tile("Judge runs per integration", "n/a" if runs is None else f"{runs:.1f}",
             f"runs of the judge: {totals['judge_runs']}; {totals['judge_answers']} ended in a candidate's answer, "
             f"{totals['judge_runs'] - totals['judge_answers']} did not; integrations: {integrations}"),
    ], class_="tiles")))

    left_out = data["ledger"]["unreadable_lines"] + data["ledger"]["events_left_out"]
    odd = "".join(f" {words}: {data['ledger'][key]}." for key, words in (
        ("lines_after_now", "Ledger lines dated after that instant, left out until then"),
        ("repeated_lines", "Ledger lines that repeat an answer already recorded, counted once")) if data["ledger"][key])
    head = el("head", el("meta", charset="utf-8"), el("meta", name="viewport", content="width=device-width, initial-scale=1"),
              el("meta", http_equiv="Content-Security-Policy", content=CSP), el("meta", name="referrer", content="no-referrer"),
              el("title", f"{project} · La Ruche"), el("style", CSS))
    nav = el("nav", el("a", "Integrations", href=Link("#recent")), el("a", "Members", href=Link("#members")), el("a", "Take part", href=Link("#join")),
             aria_label="This page")
    body = el("body",
              el("header", el("div", el("p", el("a", "La Ruche", href=HIVE_HOME), class_="hive"), nav, class_="top"), el("h1", project),
                 el("p", title, class_="lead") if title else None, el("p", WHAT, class_="what")),
              el("main", hero, opening, this_week, el("section", el("h2", "Recent integrations"), recent, id="recent"),
                 el("section", el("h2", "Members"), members, id="members"),
                 el("h2", "For the curious, and for the architect", class_="kicker more"), folds, join_block(join)),
              el("footer", el("p", f"Made from the project's public ledger, as of {data['generated_at']}. No script, no tracker, nothing loaded from elsewhere."
                              + (f" Ledger lines that could not be read and are left out: {left_out}." if left_out else "") + odd, " ", el("a", "La Ruche", href=HIVE_HOME), ".")))
    return "<!DOCTYPE html>\n" + el("html", head, body, lang="en") + "\n"


# ---------------------------------------------------------------------------------------------------------------
# The cards and the badges (SVG, fixed width, nothing loaded, no script)

SVG_NS = "http://www.w3.org/2000/svg"
SANS = "Verdana,Geneva,DejaVu Sans,sans-serif"  # the badges' font: one every reader has, so a forced length is safe there
TAGLINE = "Work by a volunteer's AI assistant, judged in a sandbox."  # what a stranger who meets a card must be told
CELLS = 18  # hexagons drawn on a member's card, one per integration; beyond, the number says the rest
WIDE, NARROW = frozenset("MWmw@%"), frozenset("iljtfrI1.,:;·'|() -")

# The one style of every card, and the only <style> an SVG of this tool holds (el() refuses any other): the page's own
# tokens, light then dark, so that ONE file reads on a light and on a dark page. The surface is opaque in both: a card
# stays readable when the host page's theme is not the reader's system theme. Contrast of the text on the surface:
# .i 19:1 and .j 7.8:1 in light, 15:1 and 9.6:1 in dark. It holds no address, no import and none of the characters
# that HTML and XML write differently: the same bytes stand in a card's file and in the page that shows the card. Its
# class names are single letters and the pages' are longer: neither restyles the other. « m » is the fixed-width face
# of what must be read letter by letter (a task's id, a commit's id, a login): fonts the reader has, ending with the
# generic one, and none that is fetched.
CARD_CSS = Markup(
    ".s{fill:#fcfcfb;stroke:#d9b56a}.i{fill:#0b0b0b}.j{fill:#52514e}.h{fill:#eda100}.e{fill:#b87900}.c{fill:#fcfcfb}"
    ".l{stroke:#bdb9a6;fill:none}.k{stroke:#a86d00;fill:none;stroke-width:2;stroke-linecap:round;stroke-linejoin:round}"
    ".b{font-weight:600}text{font-family:system-ui,-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif}"
    ".m{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace}"
    "@media (prefers-color-scheme:dark){.s{fill:#1a1a19;stroke:#6b5a2c}.i{fill:#f0efec}.j{fill:#c3c2b7}.h{fill:#e9ab22}"
    ".e{fill:#e9ab22}.c{fill:#1a1a19}.l{stroke:#55524a}.k{stroke:#e9ab22}}")


def width(text, size, bold=False, mono=False):
    """A cautious estimate of a line's width in pixels: the font is the reader's."""
    if mono:
        return len(text) * size * 0.62
    units = sum(1.05 if unicodedata.east_asian_width(c) in "WF" else 0.95 if c in WIDE else 0.36 if c in NARROW
                else 0.72 if c.isupper() else 0.62 for c in text)
    return units * size * (1.07 if bold else 1.0)


def wrap(text, size, room, lines, bold=False):
    """The text on at most `lines` lines of `room` pixels, cut between words where it can (a word wider than the room
    is broken where the room ends), and ended by « … » when there is more of it than the lines hold."""
    out, words = [], text.split()
    while words and len(out) < lines:
        current = words.pop(0)
        while words and width(f"{current} {words[0]}", size, bold) <= room:
            current += " " + words.pop(0)
        if len(current) > 1 and width(current, size, bold) > room:
            fit = len(current) - 1
            while fit > 1 and width(current[:fit], size, bold) > room:
                fit -= 1
            words.insert(0, current[fit:])
            current = current[:fit]
        out.append(current)
    if words:
        last = out[-1].rstrip("….,;: ")
        while last and width(last + "…", size, bold) > room:
            last = last[:-1]
        out[-1] = last + "…"
    return out


def line(content, x, y, size, look="i", room=None, bold=False, mono=False, end=False, floor=0.78, whole=False):
    """One line of a card. Too wide for its room by the estimate: a smaller size first (never under `floor` of the
    size asked), then cut and ended by « … », unless `whole` (a login is never cut: a cut one could be another
    account's). No forced length: textLength stretches a line as readily as it squeezes one, and both show."""
    if room is not None and width(content, size, bold, mono) > room:
        size = max(int(10 * size * floor) / 10, int(10 * size * room / width(content, size, bold, mono)) / 10)
        while not whole and len(content) > 1 and width(content, size, bold, mono) > room:
            content = content[:-2].rstrip() + "…"
    return el("text", content, class_=look + (" b" if bold else "") + (" m" if mono else ""), x=f"{x:g}", y=f"{y:g}",
              font_size=f"{size:g}", text_anchor="end" if end else None)


def hexagon(x, y, r, look="h", hollow=True):
    """The hive's mark: a hexagon of radius r centred on (x, y), with its hollow."""
    def ring(radius):
        dx = radius * 0.866
        return (f"M{x:g} {y - radius:g}L{x + dx:.1f} {y - radius / 2:g}V{y + radius / 2:g}L{x:g} {y + radius:g}"
                f"L{x - dx:.1f} {y + radius / 2:g}V{y - radius / 2:g}Z")
    return [el("path", class_=look, d=ring(r)), el("path", class_="c", d=ring(r * 0.55)) if hollow else None]


def card(wide, high, label, body, pad):
    """A card's frame. The content sits in a nested svg that ends at the right padding: whatever font the reader has,
    a line that the estimate got wrong is clipped there and never leaves the card. The label says, in whole words,
    everything the lines show (a line may be cut; the label is not)."""
    return el("svg", el("title", label), el("style", CARD_CSS),
              el("rect", class_="s", x="0.5", y="0.5", width=f"{wide - 1}", height=f"{high - 1}", rx="10"),
              el("svg", body, width=f"{wide - pad}", height=f"{high}"),
              xmlns=SVG_NS, width=f"{wide}", height=f"{high}", viewBox=f"0 0 {wide} {high}", role="img", aria_label=label)


def date(stamp):
    """« 21 Oct 2026 » for 2026-10-21T19:12:00Z (a stamp this file wrote itself: iso())."""
    return f"{int(stamp[8:10])} {MONTHS[int(stamp[5:7]) - 1]} {stamp[:4]}"


def gain_text(gain):
    """A fraction as a percentage with one decimal. A loss wears a real minus sign; what rounds to nothing is 0.0 %."""
    return f"{round(100 * gain, 1) or 0.0:.1f} %".replace("-", "−")


def better(metric):
    """What follows a lead figure: a gain is above zero when the judge found the candidate better, and nothing more
    is said than the figure's own name (an identifier of the project's judge)."""
    return "better · " + metric.replace("_", " ")


def head_of(project):
    return "La Ruche" + (f" · {plain(project, 24)}" if project else "")


def repo_name(repo_url):
    """owner/name out of a checked repository address; None for anything else."""
    return repo_url[len("https://github.com/"):] if matching(repo_url, REPO_URL) else None


def render_win(project, win, repo_url=None):
    """The card of one integration (wins/<commit>.svg): a figure beyond the judge's noise (read_report()'s lead figure),
    what was compared, the task, who, when, the commit, and one line that says what La Ruche is. Every value is a
    checked field or a constant of this file; the title is the task's, from the hive's feed."""
    wide, pad = 440, 24
    room, figure, tag, name = wide - 2 * pad, win["figure"], "accepted by the judge", plain(project, 24) if project else ""
    head = head_of(project)
    said = [head, tag]
    parts = [hexagon(pad + 10, 32, 11), line(head, pad + 28, 37, 14, room=room - 28 - width(tag, 12) - 32, bold=True),
             line(tag, wide - pad - 18, 37, 12, "j", end=True), el("path", class_="k", d=f"M{wide - pad - 13} 33l3.5 3.5 7.5-8.5")]
    if figure:
        what, y = better(figure["metric"]), 128
        parts += [line(gain_text(figure["gain"]), pad - 2, 102, 58, room=room, bold=True), line(what, pad, y, 15.5, room=room, bold=True)]
        said.append(f"measured {gain_text(figure['gain'])} {what}")
    else:
        y = 84
        parts.append(line("Accepted by the judge", pad, y, 26, room=room, bold=True))
    where = " · ".join(filter(None, [f"in {name}" if name else "", f"{win['outputs']:,} outputs identical to the base" if win["outputs"] else ""]))
    if where:
        y += 21
        parts.append(line(where, pad, y, 13, "j", room=room))
        said.append(where)
    if win["task"]:
        y += 29
        parts.append(line(win["task"], pad, y, 12, "j", room=room, mono=True))
        title = plain(win["title"], 100)
        for text in wrap(title, 13.5, room, 2):
            y += 19
            parts.append(line(text, pad, y, 13.5, room=room))
        said.append(f"{win['task']} · {title}" if title else win["task"])
    y += 18
    parts.append(el("path", class_="l", stroke_dasharray="2 4", d=f"M{pad} {y}H{wide - pad}"))
    when = ("first integration · " if win["first"] else "integrated ") + date(win["at"])
    y += 26
    # Who: the login, whole (it shrinks, and takes the line for itself when it is long), in the cards' fixed-width
    # face: two logins that differ by a letter another letter looks like (« I » and « l », « 0 » and « O », « rn » and
    # « m ») must not read the same on a card. When the login is no longer this account's, the account's number, which
    # is what the ledger is sure of.
    who, mono = ("@" + win["login"], True) if win["login"] else (f"GitHub account {win['member_id']}" if win["member_id"] else "", False)
    if who:
        alone = width(who, 15, True, mono) > room - width(when, 12) - 16
        parts.append(line(who, pad, y, 15, room=room, bold=True, mono=mono, floor=0.55, whole=True))
        y += 19 if alone else 0
        parts.append(line(when, pad, y, 12, "j") if alone else line(when, wide - pad, y, 12, "j", end=True))
        said.append(who)
    else:
        parts.append(line(when, pad, y, 12, "j"))
    said.append(when)
    more = [(f"declared model: {win['model']}", False)] if win["model"] else []
    repo = repo_name(repo_url)  # the commit first: if the line must be cut, the repository's name is, not the commit's id
    more += [(f"commit {win['commit'][:10]}" + (f" · {repo}" if repo else ""), True), (TAGLINE, False)]
    for text, mono in more:
        y += 19
        parts.append(line(text, pad, y, 12, "j", room=room, mono=mono))
        said.append(text)
    return card(wide, y + 19, " · ".join(said), parts, pad)


def accepted_words(count):
    return ("contribution" if count == 1 else "contributions") + " accepted by the judge"


def render_card(project, member):
    """A member's card (members/<id>.svg): the number of contributions the judge accepted, the month of the first and
    the day of the latest, one hexagon per integration (CELLS at most are drawn; the number says the rest), and the
    account's number. It carries no login: the file is named by the account's id and stays right when the account is
    renamed. No rank, no streak, no rate."""
    wide, pad, count = 400, 22, member["integrations"]
    head, first = head_of(project), instant_of(member["first_integration"])
    since = f"first {MONTHS[first.month - 1]} {first.year} · latest {date(member['last_integration'])}"
    number, account = f"{count:,}", f"GitHub account {member['id']}"
    size = 44 if len(number) < 4 else 34 if len(number) < 6 else 26
    x = pad + width(number, size, True) + 12
    parts = [hexagon(pad + 10, 30, 11), line(head, pad + 28, 35, 14, room=wide - 2 * pad - 28 - width(account, 11.5) - 14, bold=True),
             line(account, wide - pad, 35, 11.5, "j", end=True),
             line(number, pad - 1, 86, size, bold=True), line(accepted_words(count), x, 68, 14, room=wide - pad - x, bold=True),
             line(since, x, 87, 12.5, "j", room=wide - pad - x)]
    shown = min(count, CELLS)
    parts += [hexagon(pad + 8 + i * 17, 112, 8, "e", hollow=False) for i in range(shown)]
    if count > shown:
        parts.append(line(f"+{count - shown:,}", pad + 8 + shown * 17, 116, 11.5, "j"))
    return card(wide, 132, f"{head} · {number} {accepted_words(count)} · {since} · {account}", parts, pad)


def badge(left, right):
    """A badge the size of a README's other badges, with the hive's mark. The badges' own way: fixed colours that read
    on any page (white on #33322f is 12.6:1, on #855600 6.3:1) and a forced length, in a font every reader has."""
    left_width, right_width = round(len(left) * 6.6) + 30, round(len(right) * 6.6) + 14
    total = left_width + right_width

    def part(text, start, room):
        return el("text", text, x=f"{start}", y="14", fill="#ffffff", font_family=SANS, font_size="11",
                  textLength=f"{room}", lengthAdjust="spacingAndGlyphs")
    return el("svg", el("title", f"{left}: {right}"),
              el("rect", width=f"{total}", height="20", rx="3", fill="#33322f"),
              el("path", d=f"M{left_width} 0H{total - 3}A3 3 0 0 1 {total} 3V17A3 3 0 0 1 {total - 3} 20H{left_width}Z", fill="#855600"),
              el("path", d="M12 4L17.2 7V13L12 16L6.8 13V7Z", fill="#eda100"),
              el("path", d="M12 7L14.6 8.5V11.5L12 13L9.4 11.5V8.5Z", fill="#33322f"),
              part(left, 23, left_width - 30), part(right, left_width + 7, right_width - 14),
              xmlns=SVG_NS, width=f"{total}", height="20", viewBox=f"0 0 {total} 20", role="img", aria_label=f"{left}: {right}")


def contributions(count):
    return f"{count} verified contribution" + ("" if count == 1 else "s")


def render_badge(count):
    """The project's badge (badge.svg)."""
    return badge("La Ruche", contributions(count))


def render_member_badge(project, member):
    """A member's badge (members/<id>-badge.svg): the member card's first fact, the size of the other badges. No login."""
    return badge(head_of(project), f"{member['integrations']:,} accepted by the judge")


# ---------------------------------------------------------------------------------------------------------------
# The page of one integration (wins/<commit>.html): where its card leads, and what a stranger needs to check it

JOIN_WORDS = ("Point your own AI coding assistant at your own fork of this project. The hive deals it one task at a time; "
              "it pushes the result to your fork and the judge decides. What it accepts is integrated as a commit credited to your account.")
LOCAL_JOIN = Link("join.html")  # --join: the join page is beside index.html, so one folder up from a page under wins/
UP = Link("../index.html")  # the project's page, from a page under wins/


def join_block(join, more=None, top=False):
    """How to take part, in the same words on every page: what happens, and one link. No counter, no deadline.

    At the end of every page, the block whose link leads to the join page, `more` after it (on the page of an
    integration, the way back to the project's). The project's page shows it at its top too (`top`), beside its
    progress: under a heading of its own, with `more` (what the project says of new members, when it bounds them) and a
    link down to the block at the end; no anchor, and no second link to the join page."""
    if top:
        return el("section", el("h2", "Take part with your AI"), el("p", JOIN_WORDS), more,
                  el("p", el("a", "How to take part", href=Link("#join"), class_="go")), class_="join")
    return el("section", el("h2", "How to take part"), el("p", JOIN_WORDS), el("p", el("a", "How to join", href=join, class_="go")),
              el("p", more) if more is not None else None, class_="join", id="join")


def win_page_name(commit):
    """wins/<commit>.html for a 40-hex commit id, else None: beside the card, under a name made of nothing else."""
    name = f"wins/{commit}.html" if isinstance(commit, str) else None
    return name if name is not None and WIN_PAGE_NAME.match(name) else None


def win_page_link(commit):
    """The page of an integration as index.html links it; None for anything but a 40-hex commit id."""
    name = win_page_name(commit)
    return None if name is None else Link(name)


def beside(commit):
    """<commit>.svg: the card, as the page in the same folder links it; None for anything but a 40-hex commit id."""
    return Link(f"{commit}.svg") if matching(commit, SHA) else None


def repo_link(repo_url):
    """The repository's address as a link, when it was given and checked; else None."""
    return Link(repo_url) if matching(repo_url, REPO_URL) else None


def site_address(value):
    """The site's address, if it is one this tool accepts (SITE_URL, bounded, no « . » or « .. » segment); else None."""
    return value if matching(value, SITE_URL, SITE_URL_MAX) and not {".", ".."} & set(value.split("/")[3:]) else None


def embed_markdown(site_url, project, win):
    """The Markdown that shows a card elsewhere and links it back to its page; None without the site's address. Every
    part is a checked value: the address (site_address), the project's identifier, a task id, a 40-hex commit id."""
    if site_address(site_url) is None or win_name(win["commit"]) is None:
        return None
    alt = " · ".join(filter(None, ["La Ruche", project, win["task"], "accepted by the judge"]))
    return f"[![{alt}]({site_url}/wins/{win['commit']}.svg)]({site_url}/wins/{win['commit']}.html)"


def figure_words(figure):
    """« 4.3 % better · instructions n6 », or « Accepted by the judge » when no figure leads."""
    return f"{gain_text(figure['gain'])} {better(figure['metric'])}" if figure else "Accepted by the judge"


NO_READING = "no reading: the figure and its noise flag point opposite ways"
ODD_READING = "no reading: the noise flag the ledger holds for this figure is neither a yes nor a no"


def reading(row):
    """What one row of the judge's measures says, from its figure and its flags, when they agree (direction()); when
    they do not, NO_READING: the figure stands alone in its column, as the judge measured it, and the page says
    neither « better » nor « worse » of it. « Worse » comes first otherwise: a project may accept a small loss on
    one figure (miniz allows 1 % on an instruction count), and the page must not print it as a gain."""
    lost = round(100 * row["gain"], 1) < 0
    if ODD in (row["sure"], row["worse"]):
        noise = ODD_READING
    elif direction(row["gain"], row["sure"], row["worse"]) is None:
        noise = NO_READING
    elif row["worse"] == 1:
        noise = "worse, beyond the noise"
    else:
        noise = ("worse, " if lost else "") + {1: "beyond the noise", 0: "within the noise"}.get(row["sure"], "no noise flag in the ledger")
    if not row["goal"]:
        return noise
    return "the figure the task asked for" + ("" if row["sure"] is None and row["worse"] != 1 and not lost else f" · {noise}")


def story(win):
    """One sentence that tells an integration, as the children of a paragraph: this file's words around checked fields
    (a task id and its title from the feed, a login and its account's number, a model identifier, a date, a commit
    id). The login is in a fixed-width face, and the account's number stands beside it as text: a login can look like
    another's, or pass to another account; the number is one account's for ever."""
    title = plain(win["title"], 100)
    task = ["Task ", el("code", win["task"]), f": {title}" + ("" if title.endswith((".", "!", "?", "…")) else ".") if title else ".", " "]
    profile = member_link(win["login"]) if win["login"] else None
    if profile is not None:
        who = ["the AI coding assistant of ", el("strong", el("a", "@" + win["login"], href=profile, rel="nofollow noopener", class_="login")),
               f", GitHub account {win['member_id']}" if win["member_id"] else None]
    else:
        who = f"the AI coding assistant of GitHub account {win['member_id']}" if win["member_id"] else "a member's AI coding assistant"
    # The last clause says what the ledger says: the hive recorded an integration, on the date of its line. Whether
    # the commit is in the project's history today, the page does not know (render_win_page() says so).
    return [task if win["task"] else None, "Written by ", who,
            [" (declared model: ", el("code", win["model"]), ")"] if win["model"] else None,
            ", measured and accepted by the project's judge in a sandbox" if win["judged"] else ", accepted",
            f"; the hive's ledger records its integration on {date(win['at'])} as commit ", el("code", win["commit"][:10]),
            ", credited to that account." if win["member_id"] else "."]


def render_win_page(project, win, repo_url=None, join=None, site_url=None):
    """The permanent page of one integration: the figure, one sentence of story, everything the judge measured, how to
    check it without trusting this page, the card and how to show it, how to take part. It is the address a card
    links to. It carries no date of making: its bytes change only when what it says does."""
    figure, name, words = win["figure"], project or "this project", figure_words(win["figure"])
    described = f"{words} in {name}. " + (f"Task {win['task']}, accepted" if win["task"] else "Accepted") \
        + f" by the judge; integration recorded on {date(win['at'])}."
    address = f"{site_url}/wins/{win['commit']}.html" if site_address(site_url) else None
    head = el("head", el("meta", charset="utf-8"), el("meta", name="viewport", content="width=device-width, initial-scale=1"),
              el("meta", http_equiv="Content-Security-Policy", content=CSP), el("meta", name="referrer", content="no-referrer"),
              el("meta", name="description", content=described),
              el("meta", property="og:title", content=" · ".join(filter(None, [words, project, "La Ruche"]))),
              el("meta", property="og:description", content=described),
              el("meta", property="og:url", content=address) if address else None,
              el("title", " · ".join(filter(None, [words, win["task"], "La Ruche"]))), el("style", CSS))
    header = el("header",
                el("p", "La Ruche · ", el("a", project or "a hive project", href=UP), " · accepted by the judge", class_="hive"),
                el("h1", gain_text(figure["gain"]) if figure else "Accepted", el("span", better(figure["metric"]) if figure else "by the judge"),
                   class_="figure"),
                el("p", story(win), class_="story"),
                el("p", f"This is the first integration of this account in {name}.", class_="none") if win["first"] else None)

    if win["measures"]:
        rows = [[row["metric"].replace("_", " "), gain_text(row["gain"]), reading(row)] for row in win["measures"]]
        looks = ["asked" if row["goal"] else None if row["sure"] == 1 or row["worse"] == 1 else "soft" for row in win["measures"]]
        unread = any(direction(row["gain"], row["sure"], row["worse"]) is None for row in win["measures"])
        measured = [table([("Measure", False), ("Gain", True), ("Reading", False)], rows, stack=False, looks=looks),
                    el("p", "« Beyond the noise »: the judge repeats its runs, and the difference is larger than what they vary by. "
                            "« No noise flag in the ledger »: the project keeps no such mark for that figure."
                            + (" « No reading »: the judge's figure and its noise flag do not say the same; this page prints the figure "
                               "and calls it neither better nor worse." if unread else ""), class_="note")]
    else:
        measured = el("p", "The ledger keeps no measured gain for this contribution.", class_="soft")
    changed = win["changed"]
    facts = " ".join(filter(None, [
        f"{win['outputs']:,} outputs compared with the base: identical." if win["outputs"] else None,
        f"Suspect constructs: {win['suspects']:,}." if win["suspects"] is not None else None,
        f"Changed: {changed['files']:,} file{'' if changed['files'] == 1 else 's'}, {changed['lines']:,} line{'' if changed['lines'] == 1 else 's'}."
        if changed else None,
        f"{win['measures_left_out']:,} more measures are in the ledger." if win["measures_left_out"] else None,
        "A gain is measured on the judge's own inputs and machine; it is not a promise for another workload." if win["measures"] else None]))

    repo, title = repo_name(repo_url), plain(win["title"], 100)
    on_github = commit_link(repo_url, win["commit"])
    check = [el("p", "A picture proves nothing; the commit and the project's public ledger do."),
             el("p", "The integrated commit", [", in ", el("a", repo, href=repo_link(repo_url), rel="nofollow noopener")] if repo else None, ":"),
             el("code", win["commit"], class_="copy"),
             el("p", el("a", "This commit on GitHub", href=on_github, rel="nofollow noopener")) if on_github else None,
             el("p", "The task: ", el("code", win["task"]), f" ({title})" if title else None, ".") if win["task"] else None,
             el("p", "In the project's ledger, this contribution is the « verdict » line whose commit is this id; every figure on this page "
                     "is read from that line.", class_="note"),
             # What the page cannot know, said in the ledger's terms: the date is the line's, the history is not read
             # again, and a login is the last one the ledger saw for the account's number.
             el("p", "This page says what the ledger recorded, on the date of that line, and no more: it does not check again that the commit "
                     "is still in the project's history.",
                     f" The login is the one the ledger last recorded for GitHub account {win['member_id']}; an account can be renamed, its "
                     "number stays." if win["login"] and win["member_id"] else None, class_="note"),
             el("p", "The model is what the worker declared: a statistic, not a proof.", class_="note") if win["model"] else None]

    markdown = embed_markdown(site_url, project, win)
    show = [el("div", render_win(project, win, repo_url), class_="card"),
            el("p", "The card is the file ", el("a", el("code", f"{win['commit'][:10]}….svg"), href=beside(win["commit"])), " beside this page."),
            [el("p", "Markdown for a README or a profile; the image links back to this page:"), el("code", markdown, class_="copy")]
            if markdown else None,
            el("p", "Showing it earns nothing in the hive: no points, no rank, no counter.", class_="note")]

    up = Link("../" + LOCAL_JOIN) if join == LOCAL_JOIN else join or Link(DEFAULT_JOIN_URL)
    sections = [el("section", el("h2", "What the judge measured"), measured, el("p", facts, class_="note") if facts else None),
                el("section", el("h2", "Check it yourself"), check, id="verify"),
                el("section", el("h2", "Show it"), show, id="show"),
                join_block(up, el("a", f"All of {project}'s integrations" if project else "All the integrations", href=UP))]
    body = el("body", header, el("main", sections),
              el("footer", el("p", "Made from the project's public ledger. No script, no tracker, nothing loaded from elsewhere.")), class_="one")
    return "<!DOCTYPE html>\n" + el("html", head, body, lang="en") + "\n"


# ---------------------------------------------------------------------------------------------------------------
# Files


def card_name(member_id):
    """members/<id>.svg. With badge_name(), the only file names that depend on a member: made from a whole number,
    never from a string."""
    if account_id(member_id) is None:
        raise ValueError("a card is named by an account's numeric id")
    return f"members/{member_id:d}.svg"


def badge_name(member_id):
    """members/<id>-badge.svg, from the same whole number as the card's name."""
    if account_id(member_id) is None:
        raise ValueError("a badge is named by an account's numeric id")
    return f"members/{member_id:d}-badge.svg"


def summary_json(data):
    """summary.json: plain ASCII, and no « < », « > » or « & » even inside a string, so that it stays harmless if a
    tool pastes it into a page."""
    data = {key: value for key, value in data.items() if not key.startswith("_")}  # (_wins, _forecast_lines: for the pages alone)
    text = json.dumps(data, indent=1, sort_keys=True, ensure_ascii=True, allow_nan=False)
    return text.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026") + "\n"


def render(data, title="", repo_url=None, join=None, site_url=None):
    """{file name: text} for one project's page. The same data gives the same bytes.

    Every integration has its card and its page, and every member with an integration has a card and a badge, at
    every run: what someone embedded or linked once is still there later, whatever came after it. Nothing is capped
    and nothing relies on what an earlier run left in the folder (a site is often built in an empty one): each file is
    derived again from the whole ledger, so a card also follows what changed since (a login that passed to another
    account is no longer shown; a task's title is the feed's, its goal the task file's). The cost is linear in the
    ledger: two files for each integration and two for each member, all written again at every run."""
    join = join or Link(DEFAULT_JOIN_URL)
    files = {"index.html": render_html(data, title, repo_url, join),
             "badge.svg": render_badge(data["totals"]["integrations"]) + "\n", "summary.json": summary_json(data)}
    for member in data["members"]:
        files[card_name(member["id"])] = render_card(data["project"], member) + "\n"
        files[badge_name(member["id"])] = render_member_badge(data["project"], member) + "\n"
    for win in data["_wins"]:
        name, own = win_name(win["commit"]), win_page_name(win["commit"])
        if name is not None and own is not None:
            files[name] = render_win(data["project"], win, repo_url) + "\n"
            files[own] = render_win_page(data["project"], win, repo_url, join, site_url)
    return files


def found_at(path):
    """What stands at a path, the path itself and not what a link there leads to: None (nothing), "a link",
    "a folder", "a file" or "neither a file nor a folder" (a pipe, a device)."""
    try:
        mode = os.lstat(path).st_mode
    except (FileNotFoundError, NotADirectoryError):  # nothing there, or nothing can be there: write() will say why
        return None
    return "a link" if stat.S_ISLNK(mode) else "a folder" if stat.S_ISDIR(mode) else "a file" if stat.S_ISREG(mode) else "neither a file nor a folder"


def temporary_name(leaf):
    """The name a file is written under before it takes its own, in the same folder."""
    return f".{leaf}.tmp"


def check_plan(out, names):
    """The whole plan against the folder as it stands, before anything is written or created: raises PageError, in one
    line that names the place, unless `out` and each folder the names need under it are real folders or absent, and
    each file's name and temporary name are plain files or absent. A link is refused wherever it stands (it could
    lead out of `out`), and so is a folder where a file goes: the run stops before the site is half rewritten."""
    out = Path(out)

    def need(path, shown, wanted):
        try:
            found = found_at(path)
        except OSError as error:
            raise PageError(f"--out: {shown} cannot be looked at ({error.strerror or type(error).__name__}): nothing is written") from None
        if found not in (None, wanted):
            raise PageError(f"--out: {shown} is {found}, where this tool writes {wanted}: nothing is written")
    need(out, "the folder itself", "a folder")
    for folder in sorted({name.rpartition("/")[0] for name in names} - {""}):
        need(out / folder, folder, "a folder")
    for name in sorted(names):
        folder, _, leaf = name.rpartition("/")
        need(out / name, name, "a file")
        need(out / folder / temporary_name(leaf), f"{folder}/{temporary_name(leaf)}".lstrip("/"), "a file")


def write(out, files):
    """Writes each file whole or not at all, under `out` and nowhere else: a name is one of the three constants,
    members/<digits>.svg, members/<digits>-badge.svg, wins/<40 hex>.svg or wins/<40 hex>.html, whatever asked for
    it. Nothing is ever deleted: a file of an earlier run that this run does not write stays as it was.

    Nothing is written or created, `out` included, before the names and then the whole plan are checked
    (check_plan): a link or a folder in the way stops the run with one line, and the site as it was. Then no link is
    followed while writing either, should one appear in between: `out` and each folder under it are opened as
    folders without following a link (O_NOFOLLOW), each file is written through its folder's descriptor under a
    temporary name opened the same way, and moved over its own name, which replaces what stands there and follows
    nothing.

    Every file is written whole under its temporary name before any takes its own: a folder that cannot be written
    into stops the run there, with the site as it was. Then each takes its name, the cards and the pages of the
    integrations first and index.html, which leads to them, last. A run that stops removes what it wrote aside."""
    if any(name not in FIXED_NAMES and not any(pattern.match(name) for pattern in NAMES) for name in files):
        raise PageError("a file name this tool does not write")
    check_plan(out, files)
    folders, place, written, named = {}, "the folder itself", [], 0
    try:
        os.makedirs(out, exist_ok=True)
        folders[""] = os.open(out, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        for name in sorted(files):
            place = name
            folder, _, leaf = name.rpartition("/")
            if folder not in folders:
                with contextlib.suppress(FileExistsError):
                    os.mkdir(folder, dir_fd=folders[""])
                folders[folder] = os.open(folder, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=folders[""])
            # Whatever stands at the temporary name is removed, not opened: a file with another name elsewhere would
            # be emptied through this one, and a pipe would make the run wait. The file written is always a new one.
            with contextlib.suppress(FileNotFoundError):
                os.unlink(temporary_name(leaf), dir_fd=folders[folder])
            descriptor = os.open(temporary_name(leaf), os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o666, dir_fd=folders[folder])
            written.append((folder, leaf))
            with open(descriptor, "w", encoding="utf-8", newline="\n") as f:
                f.write(files[name])
        for name in sorted(files, key=lambda name: (name == "index.html", "/" not in name, name)):
            place = name
            folder, _, leaf = name.rpartition("/")
            os.replace(temporary_name(leaf), leaf, src_dir_fd=folders[folder], dst_dir_fd=folders[folder])
            named += 1
    except OSError as error:
        for folder, leaf in written:  # (what was written aside and took no name is removed)
            with contextlib.suppress(OSError):
                os.unlink(temporary_name(leaf), dir_fd=folders[folder])
        raise PageError(f"--out: {place} could not be written ({error.strerror or type(error).__name__}): "
                        f"{'the site is not whole' if named else 'the site is as it was'}") from None
    finally:
        for descriptor in folders.values():
            os.close(descriptor)


def main(argv=None):
    parser = argparse.ArgumentParser(description="The public page of one hive project, from its state folder.")
    parser.add_argument("--state", required=True, help="the project's state: a clone of its branch hive-state (ledger.jsonl, feed.json, stats.json)")
    parser.add_argument("--out", required=True, help="where index.html, badge.svg, summary.json, members/ and wins/ are written")
    parser.add_argument("--title", default="", help="one line saying what the project is, shown under its name")
    parser.add_argument("--repo-url", help="https://github.com/owner/name: integrations then link to their commit")
    parser.add_argument("--tasks", help="the project's task file (hive/tasks.jsonl, in its repository): a card then leads with "
                                        "the figure its task asked for, when the judge saw it beyond its noise")
    parser.add_argument("--project", help="the project's file of settings (hive/project.json, in its repository): a card then leads only "
                                          "with a measure whose proof the project takes (judge.confirm)")
    parser.add_argument("--backlog", help="the project's hive/backlog.jsonl, from its published branch: with --tasks and --project, the "
                                          "forecast counts its lines not published yet")
    parser.add_argument("--heads", help="what `git ls-remote --heads` printed of the project: with --tasks and --project, the forecast "
                                        "reads there the commit of the branch the hive writes")
    where = parser.add_mutually_exclusive_group()
    where.add_argument("--join", action="store_true", help="the join page is join.html, beside index.html")
    where.add_argument("--join-url", help=f"the join page's address on github.com (default: {DEFAULT_JOIN_URL})")
    parser.add_argument("--site-url", help="the address --out is published at, as https://owner.github.io/site/project (no final slash): "
                                           "the page of an integration then gives the Markdown that embeds its card")
    parser.add_argument("--now", help="the instant the page is made for, as 2026-11-13T00:00:00Z (default: HIVE_NOW, or the clock)")
    args = parser.parse_args(argv)
    try:
        if args.repo_url is not None and (not REPO_URL.match(args.repo_url) or args.repo_url.rsplit("/", 1)[1] in (".", "..")):
            raise PageError("--repo-url: https://github.com/owner/name")
        if args.site_url is not None and site_address(args.site_url) is None:
            raise PageError("--site-url: https://host/path, lower-case host, plain path segments, no final slash, query or fragment")
        if args.join_url is not None and (not JOIN_URL.match(args.join_url) or {".", ".."} & set(args.join_url.split("/"))):
            raise PageError("--join-url: an address under https://github.com/")
        try:
            now = instant_of(args.now) if args.now is not None else instant_of(iso(hive.now()))
        except ValueError:
            now = None
        if now is None:
            raise PageError("--now, or HIVE_NOW: an instant like 2026-11-13T00:00:00Z")
        if not Path(args.state).is_dir():
            raise PageError("--state: the folder of one project's state")
        join = LOCAL_JOIN if args.join else Link(args.join_url or DEFAULT_JOIN_URL)
        files = render(collect(args.state, now, args.tasks, args.project, repo_name(args.repo_url), args.backlog, args.heads), plain(args.title, 160), args.repo_url, join, args.site_url)
        write(args.out, files)
    except PageError as error:
        print(f"page: {hive.safe_text(error, 400)}", file=sys.stderr)
        sys.exit(2)
    print(f"{len(files)} file(s) written")


if __name__ == "__main__":
    main()
