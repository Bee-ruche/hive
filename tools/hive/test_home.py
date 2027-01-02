#!/usr/bin/env python3
"""Tests of the listing (tools/hive/listing.py) and of the hive's home page (tools/hive/home.py), offline: GitHub's
answers are the tests' own (a stub of listing.fetch), and a project's public state is made here (a stub of
listing.public_state), but for one case that reads a project's two branches with the hive's own read_public_state, from
a repository on this machine. Standard library only.

    python3 tools/hive/test_home.py
"""

import contextlib
import copy
import datetime as dt
import html
import io
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from html.parser import HTMLParser
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hive  # noqa: E402
import home  # noqa: E402
import listing  # noqa: E402
import test_hive  # noqa: E402  (CONFIG, TASKS: a project the hive loads; Base, World: one read from git)

ROOT = Path(__file__).resolve().parents[2]
NOW = dt.datetime(2026, 12, 2, 12, 0, 0, tzinfo=dt.timezone.utc)
REPO = "Bee-ruche/toy"
API = listing.API
ENTRY = listing.ENTRY_LINE.format(repository=REPO)
WARNED = ("# toy\n\n> **Before you paste this line:** it asks your AI assistant to work one task of `Bee-ruche/toy`...\n\n"
          f"```text\n{ENTRY}\n```\n")


def at(day, clock):
    return f"2026-12-{day:02d}T{clock}Z"


def ledger_lines():
    """Two acceptances by two members, a refusal: two tasks done (toy-0001, toy-0002), two open (toy-0004, toy-0005)."""
    lines = []
    for member, task, day in ((7000001, "toy-0001", 1), (7000002, "toy-0002", 1), (7000003, "toy-0004", 1)):
        lines.append({"type": "deal", "member_id": member, "member": f"m{member}", "repo_id": member + 1000, "task": task,
                      "at": at(day, "03:00:00"), "until": at(day, "06:00:00"), "run": "r" * 32})
        verdict = {"type": "verdict", "member_id": member, "task": task, "deal": at(day, "03:00:00"), "at": at(day, "04:00:00"),
                   "judged": True, "sha": f"{member}".ljust(40, "a"), "run": "r" * 32}
        lines.append({**verdict, "result": "refused", "reason": "judge_refused"} if task == "toy-0004"
                     else {**verdict, "result": "accepted", "member": f"m{member}", "commit": f"{member}".ljust(40, "c")})
    return lines


class Project:
    """A project's public state and GitHub's answers about it, all as a listed project's are, each changed by a test."""

    def __init__(self, folder, repository=REPO):
        self.folder, self.repository = Path(folder), repository
        self.raw = {**copy.deepcopy(test_hive.CONFIG), "repo": repository}
        self.lines = ledger_lines()
        self.feed = {"generated_at": "2026-12-02T11:00:00Z"}
        self.cadence = {"next_minutes": 20, "schedule": True, "calls": True, "whole": True}  # (the example caller's: hive.run_cadence)
        self.unread = None
        self.kind = None
        self.answers = {
            f"{API}/repos/{repository}": (200, {"full_name": repository, "private": False, "archived": False,
                                                "license": {"spdx_id": "MIT"}, "description": "A toy project"}),
            f"{API}/users/{repository.split('/')[0]}": (200, {"created_at": "2025-06-01T00:00:00Z"}),
            f"{API}/repos/{repository}/readme": (200, WARNED.replace(REPO, repository)),
            listing.pages_address(repository): (200, "<html></html>"),
        }

    def read(self, repository):
        assert repository == self.repository, repository
        if self.unread:
            raise hive.Unread(self.unread)
        config = hive.config_of(copy.deepcopy(self.raw), "hive/project.json", repository)
        if self.kind:
            config["judge"]["kind"] = self.kind
        tasks = hive.tasks_of([json.dumps(task) for task in test_hive.TASKS], "hive/tasks.jsonl")
        state = self.folder / repository.replace("/", "_")
        shutil.rmtree(state, ignore_errors=True)
        state.mkdir(parents=True)
        (state / "ledger.jsonl").write_text("".join(json.dumps(line) + "\n" for line in self.lines))
        feed = None if self.feed is None else json.dumps(self.feed).encode()
        return (config, tasks, hive.Ledger(state), "a" * 40, "b" * 40, None, None, None), feed, self.cadence

    def fetch(self, url, accept="application/vnd.github+json", token=None):
        self.asked = getattr(self, "asked", []) + [(url, accept)]
        self.tokens = getattr(self, "tokens", []) + [(url, token)]
        status, body = self.answers.get(url, (404, b""))
        if isinstance(body, (dict, list)):
            body = json.dumps(body)
        return status, body.encode() if isinstance(body, str) else body


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.registry = Path(self.tmp.name) / "registry"
        (self.registry / "hive").mkdir(parents=True)
        self.projects([REPO])
        self.delisted([])
        self.p = Project(Path(self.tmp.name) / "states")
        # (the sample project is Bee-ruche's, the hive's own organisation: the checks are held here as for anyone else's,
        # and test_the_hives_own_organisation_is_listed_whatever_its_age takes the exemption back)
        self.hive_owners, listing.HIVE_OWNERS = listing.HIVE_OWNERS, ()
        self.addCleanup(setattr, listing, "HIVE_OWNERS", self.hive_owners)

    def projects(self, names):
        (self.registry / hive.PROJECTS_FILE).write_text(json.dumps({"projects": names}))

    def delisted(self, entries):
        (self.registry / listing.DELISTED_FILE).write_text(json.dumps({"about": "x", "projects": entries}))

    def check(self, project=None):
        project = project or self.p
        return listing.Listing(self.registry, NOW, project.fetch, project.read).check(project.repository)

    def failed(self, result):
        return [name for name, passed, _ in result["checks"] if not passed]


class TestTheChecks(Case):
    def test_a_project_that_meets_every_rule_passes_every_check(self):
        result = self.check()
        self.assertEqual(self.failed(result), [], result["checks"])
        self.assertEqual([name for name, _, _ in result["checks"]], list(listing.CHECKS))
        self.assertTrue(result["listed"])
        self.assertEqual({key: result["card"][key] for key in ("kind", "open", "done", "members", "last", "description", "page", "url")},
                         {"kind": "common", "open": 2, "done": 2, "members": 2, "last": "2026-12-01T04:00:00Z", "description": "A toy project",
                          "page": "https://bee-ruche.github.io/toy/", "url": "https://github.com/Bee-ruche/toy"})
        printed = listing.lines_of(result)
        self.assertEqual(printed[-1], "LISTED Bee-ruche/toy")
        self.assertTrue(all(line.startswith("PASS Bee-ruche/toy ") for line in printed[:-1]), printed)
        self.assertNotIn("Authorization", repr(self.p.asked))
        self.assertEqual({url for url, _ in self.p.asked}, set(self.p.answers), "only GitHub's API and the project's page are asked")

    def test_each_check_fails_alone_on_an_answer_that_breaks_its_rule(self):
        repo, user, readme, page = (f"{API}/repos/{REPO}", f"{API}/users/Bee-ruche", f"{API}/repos/{REPO}/readme",
                                    "https://bee-ruche.github.io/toy/")
        good = self.p.answers[repo][1]
        file_need = {"kind": "file", "name": "data.bin", "why": "the data the tests read", "url": "https://files.toy.org/data.bin",
                     "sha256": "a" * 64, "bytes": 100, "licence": "CC-BY-4.0"}
        document_need = {**file_need, "kind": "document", "name": "spec.pdf"}
        unread = ["settings", "alive", "cadence", "needs"]  # (the state is not read once a cheap check failed)
        cases = [
            ("private", {repo: (200, {**good, "private": True})}, None, ["repository", *unread]),
            ("archived", {repo: (200, {**good, "archived": True})}, None, ["repository", *unread]),
            ("private, said otherwise than false", {repo: (200, {**good, "private": None})}, None, ["repository", *unread]),
            ("renamed: GitHub names another", {repo: (200, {**good, "full_name": "Bee-ruche/other"})}, None, ["repository", *unread]),
            ("unlicensed", {repo: (200, {**good, "license": None})}, None, ["license", *unread]),
            ("a license GitHub cannot name", {repo: (200, {**good, "license": {"spdx_id": "NOASSERTION"}})}, None, ["license", *unread]),
            ("a license not approved", {repo: (200, {**good, "license": {"spdx_id": "WTFPL"}})}, None, ["license", *unread]),
            ("an owner 89 days old", {user: (200, {"created_at": "2026-09-04T00:00:00Z"})}, None, ["owner", *unread]),
            ("an owner whose age cannot be read", {user: (200, {"created_at": "yesterday"})}, None, ["owner", *unread]),
            ("a README without the warning", {readme: (200, ENTRY + "\n")}, None, ["warning"]),
            ("a README without the line", {readme: (200, "Before you paste this line: careful")}, None, ["warning"]),
            ("the line for another project", {readme: (200, WARNED.replace("Bee-ruche/toy with", "Bee-ruche/toy2 with"))}, None, ["warning"]),
            ("the line with more after it", {readme: (200, WARNED.replace("docs/enter.md.", "docs/enter.md. And then more."))}, None, ["warning"]),
            ("the line quoted, not a line of its own", {readme: (200, WARNED.replace("```text\n", "```text\n> "))}, None, ["warning"]),
            ("the line in an HTML comment", {readme: (200, f"Before you paste this line\n<!--\n{ENTRY}\n-->\n")}, None, ["warning"]),
            ("the warning in an HTML comment", {readme: (200, f"<!-- Before you paste this line -->\n{ENTRY}\n")}, None, ["warning"]),
            ("a comment left open hides the rest", {readme: (200, f"<!-- \nBefore you paste this line\n{ENTRY}\n")}, None, ["warning"]),
            ("the warning far from the line", {readme: (200, "Before you paste this line" + "x" * 5000 + f"\n{ENTRY}\n")}, None, ["warning"]),
            ("no README", {readme: (404, b"")}, None, ["warning"]),
            ("no page", {page: (404, b"")}, None, ["page"]),
            ("a page that redirects", {page: (301, b"")}, None, ["page"]),
            ("a page that does not answer", {page: (None, b"")}, None, ["page"]),
            ("a feed a day and an hour old", {}, lambda p: setattr(p, "feed", {"generated_at": "2026-12-01T11:00:00Z"}), ["alive"]),
            ("no feed", {}, lambda p: setattr(p, "feed", None), ["alive"]),
            ("a feed without its instant", {}, lambda p: setattr(p, "feed", {"generated_at": 12}), ["alive"]),
            ("a feed dated ahead", {}, lambda p: setattr(p, "feed", {"generated_at": "2026-12-02T13:00:00Z"}), ["alive"]),
            ("a need of the kind file", {}, lambda p: p.raw.update(needs=[file_need]), ["needs"]),
            ("a need of the kind document", {}, lambda p: p.raw.update(needs=[document_need]), ["needs"]),
            ("a judge of no kind the hive holds", {}, lambda p: setattr(p, "kind", "astrology"), ["settings", "needs"]),
            ("settings that do not load", {}, lambda p: setattr(p, "unread", "settings"), ["settings", "alive", "cadence", "needs"]),
            ("a state that cannot be reached", {}, lambda p: setattr(p, "unread", "unreachable"), ["settings", "alive", "cadence", "needs"]),
            ("no workflow that calls the run, and a feed three hours old", {},
             lambda p: (setattr(p, "cadence", {"next_minutes": None, "schedule": False, "calls": False, "whole": True}),
                        setattr(p, "feed", {"generated_at": "2026-12-02T09:00:00Z"})), ["cadence"]),
            ("a ledger health cannot read", {}, lambda p: p.lines.append({"type": "deal", "task": "toy-0001"}), ["settings", "needs"]),
            ("absent or private", {repo: (404, b"")}, None, ["repository", "license", *unread]),
            ("moved", {repo: (301, b"")}, None, ["repository", "license", *unread]),
        ]
        for why, answers, change, failing in cases:
            with self.subTest(why):
                project = Project(Path(self.tmp.name) / "states")
                project.answers.update(answers)
                if change:
                    change(project)
                result = self.check(project)
                self.assertEqual(self.failed(result), failing, result["checks"])
                self.assertFalse(result["listed"])
                self.assertIsNone(result["card"])
                # (a license file GitHub cannot name is told how to be named; one it names, not approved, is not)
                self.assertEqual(listing.UNNAMED in " ".join(listing.lines_of(result)), "cannot name" in why)
                if why.startswith("a license "):  # (named or not, the line says those the page takes)
                    self.assertIn(", ".join(listing.LICENSES), " ".join(listing.lines_of(result)))
                self.assertEqual(listing.lines_of(result)[-1], f"NOT-LISTED Bee-ruche/toy ({len(failing)} of {len(listing.CHECKS)} checks failed)")

    def test_a_ledger_line_after_the_feed_within_a_runs_span_passes(self):
        """Within a run, the apply job saves its ledger lines, dated when it starts, before it writes the feed again: until
        then the feed is the record job's, older than those lines by at most a run's span (FEED_BEHIND). Beyond it, the
        feed lags its ledger."""
        instant = hive.parse_iso("2026-12-01T05:00:00Z")  # (the ledger's newest line: 2026-12-01T04:00:00Z)
        for written, passed in (("2026-12-01T03:30:00Z", True), ("2026-11-30T21:00:00Z", True), ("2026-11-30T20:59:59Z", False)):
            with self.subTest(feed=written):
                project = Project(Path(self.tmp.name) / "states")
                project.feed = {"generated_at": written}
                result = listing.Listing(self.registry, instant, project.fetch, project.read).check(REPO)
                alive = {name: (ok, found) for name, ok, found in result["checks"]}["alive"]
                self.assertEqual(self.failed(result), [] if passed else ["alive"], alive)
                if not passed:
                    self.assertEqual(alive[1], "its feed (2026-11-30T20:59:59Z) is older than the newest line of its ledger "
                                               "(2026-12-01T04:00:00Z) by more than a run's span (7 hours)")

    def test_only_a_project_whose_runs_come_by_themselves_is_listed(self):
        """A volunteer who asks is dealt at a run: a project is listed while its runs come by themselves. A job of its
        caller that asks for the next run after each run (next.yml) is enough, and so is a run seen lately (its feed
        SCHEDULED_HOURS old at most), whatever started it. A project is never dropped for a form the reader does not
        know: it fails only where every workflow was read, none calls the hive's run, and its feed is older than that."""
        def found(change, reader=None):
            project = Project(Path(self.tmp.name) / "states")
            change(project)
            result = listing.Listing(self.registry, NOW, project.fetch, reader or project.read).check(REPO)
            self.assertEqual(result["listed"], not self.failed(result))
            return self.failed(result), {name: said for name, _, said in result["checks"]}["cadence"]

        def stale(cadence, written="2026-12-02T09:59:59Z"):  # (a feed past SCHEDULED_HOURS, by a second)
            return lambda p: (setattr(p, "cadence", cadence), setattr(p, "feed", {"generated_at": written}))

        none = {"next_minutes": None, "schedule": False, "calls": False, "whole": True}
        self.assertEqual(found(lambda p: None), ([], "each run asks for the next one, every 20 minutes (next.yml)"))
        self.assertEqual(found(stale({**none, "next_minutes": 180, "calls": True})),
                         ([], "each run asks for the next one, every 180 minutes (next.yml)"), "the chain alone, whatever its pace and its feed")
        self.assertEqual(found(lambda p: setattr(p, "cadence", {**none, "schedule": True, "calls": True})),
                         ([], "a run wrote its feed 1.0 hours ago (2 at most); a schedule starts its run"))
        self.assertEqual(found(lambda p: setattr(p, "cadence", none)), ([], "a run wrote its feed 1.0 hours ago (2 at most)"),
                         "runs seen lately, whatever starts them")
        # A project whose workflows call another hive's run, next run or signal is not listed here, beside a call of this
        # hive's or not, whatever its feed or its chain of runs says: it is listed on the page of the one hive it runs on.
        elsewhere = (f"a workflow of its published branch calls a workflow of another hive (copy-owner/hive-copy), not this hive's "
                     f"({hive.HIVE_REPOSITORY}) alone: a project is listed on the page of the one hive it runs on")
        for cadence in ({**none, "elsewhere": ["copy-owner/hive-copy"]}, {**none, "next_minutes": 20, "elsewhere": ["copy-owner/hive-copy"]},
                        {**none, "next_minutes": 20, "calls": True, "elsewhere": ["copy-owner/hive-copy"]},
                        {**none, "schedule": True, "calls": True, "elsewhere": ["copy-owner/hive-copy"]}):
            with self.subTest(cadence=cadence):
                self.assertEqual(found(lambda p: setattr(p, "cadence", cadence)), (["cadence"], elsewhere), "beside a call of this hive's or not")
        self.assertEqual(found(lambda p: setattr(p, "cadence", {**none, "next_minutes": 20, "calls": True, "elsewhere": []})),
                         ([], "each run asks for the next one, every 20 minutes (next.yml)"), "none elsewhere")
        self.assertEqual(found(stale(none, "2026-12-02T10:00:00Z"))[0], [], "two hours to the second")
        self.assertEqual(found(stale(none)), (["cadence"], "no workflow of its published branch calls the hive's run, and its feed is 2.0 hours "
                                                           "old (2 hours at most)"))
        self.assertEqual(found(lambda p: (setattr(p, "cadence", none), setattr(p, "feed", None))),
                         (["alive", "cadence"], "no workflow of its published branch calls the hive's run, and its feed names no instant of a "
                                                "run to believe (2 hours at most)"))
        # Never dropped for a form the reader does not know: a workflow that calls the run in another form (a schedule the
        # reader does not see, a dispatcher of the project's own), workflows not read whole, or past the reader's bounds.
        for why, cadence, said in (
                ("a call in a form the reader does not take apart", {**none, "calls": True},
                 "a workflow calls the hive's run, in no form this reader takes for runs that come by themselves (next.yml), and its feed is 2.0 "
                 "hours old: not held against it"),
                ("a schedule, with runs not seen lately", {**none, "schedule": True, "calls": True},
                 "a workflow calls the hive's run, in no form this reader takes for runs that come by themselves (next.yml), and its feed is 2.0 "
                 "hours old: not held against it"),
                ("workflow files not read", {**none, "whole": False},
                 "its workflows could not be read whole, past this reader's bounds, and its feed is 2.0 hours old: not held against it"),
                ("a reading cut short by its bounds", None,
                 "its workflows could not be read whole, past this reader's bounds, and its feed is 2.0 hours old: not held against it")):
            with self.subTest(why):
                self.assertEqual(found(stale(cadence)), ([], said))
        two = Project(Path(self.tmp.name) / "states")
        two.feed = {"generated_at": "2026-12-02T09:59:59Z"}
        self.assertEqual(found(lambda p: None, lambda repository: two.read(repository)[:2]),
                         ([], "its workflows could not be read whole, past this reader's bounds, and its feed is 2.0 hours old: not held against it"),
                         "a reader that gives no cadence (two values): not known, not held against it")

    def test_a_runs_span_covers_every_job_of_the_run(self):
        run = (ROOT / ".github/workflows/run.yml").read_text(encoding="utf-8")
        minutes = [int(m) for m in re.findall(r"(?m)^    timeout-minutes: ([0-9]+)$", run)]
        self.assertEqual(len(minutes), 4, "plan, record, judge, apply")
        self.assertLessEqual(sum(minutes) * 60, listing.FEED_BEHIND.total_seconds(), "every job at its timeout, one after the other")

    def test_programs_and_resources_a_sandbox_provides_pass(self):
        self.p.raw["needs"] = [{"kind": "program", "name": "gcc", "package": "gcc"},
                               {"kind": "resources", "processors": 2, "memory_mb": 2048, "disk_mb": 1024, "architectures": ["x86_64"]}]
        result = self.check()
        self.assertEqual(self.failed(result), [])
        self.assertIn("2 need(s), none a file or a document", dict((n, f) for n, _, f in result["checks"])["needs"])

    def test_a_feed_larger_than_an_api_answer_is_read_under_the_states_own_bound(self):
        self.p.feed = {"generated_at": "2026-12-02T11:00:00Z", "tasks": ["x" * 1000] * 2000}
        feed = json.dumps(self.p.feed).encode()
        self.assertGreater(len(feed), listing.HTTP_BYTES)
        self.assertEqual(self.failed(self.check()), [])
        for bound, read in ((len(feed), True), (len(feed) - 1, False)):
            with self.subTest(bound=bound - len(feed)), mock.patch.object(hive, "STATE_BYTES", bound):
                self.assertEqual(listing.written_of(feed) is not None, read, "past the state's bound it says no instant")

    def test_the_warning_beside_the_line_in_one_walk_and_the_nearest_pair(self):
        repeated = ("Before you paste this line" + "y" * 100 + "\n") * 20000 + "z" * 3000 + f"\n{ENTRY}\n"
        started = dt.datetime.now()
        self.assertEqual(listing.Listing.warning(REPO, repeated), (True, "the warning and the entry line, 3128 characters apart (4000 at most)"))
        self.assertLess((dt.datetime.now() - started).total_seconds(), 5, "a README that repeats both takes no square of their counts")
        lines = f"{ENTRY}\n" * 20000
        self.assertEqual(listing.Listing.warning(REPO, lines + "Before you paste this line\n" + lines)[1],
                         "the warning and the entry line, 27 characters apart (4000 at most)")
        self.assertTrue(listing.Listing.warning(REPO, f"Before you paste this line\r\n```\r\n  {ENTRY}  \r\n```\r\n")[0],
                        "a line of its own, whatever spaces and line ends surround it")

    def test_only_line_feeds_and_carriage_returns_end_a_line(self):
        warned = "Before you paste this line\n"
        self.assertTrue(listing.Listing.warning(REPO, f"{warned}\t {ENTRY} \t\r\n")[0])
        self.assertTrue(listing.Listing.warning(REPO, f"{warned}x\r{ENTRY}\ry")[0], "a carriage return alone ends a line")
        for glue in (" ", " ", "\x0c", "\x0b", "\x1c", "\x85", " "):
            with self.subTest(glue=repr(glue)):
                self.assertFalse(listing.Listing.warning(REPO, f"{warned}shown before{glue}{ENTRY}\n")[0], "glued to the line before")
                self.assertFalse(listing.Listing.warning(REPO, f"{warned}{glue}{ENTRY}{glue}\n")[0], "only spaces and tabs around it")

    def test_what_no_reader_is_shown_is_left_out_closed_or_left_open(self):
        warned = "Before you paste this line\n"
        for hidden in (f"<!--\n{ENTRY}\n-->", f"<![CDATA[\n{ENTRY}\n]]>", f"<?php\n{ENTRY}\n?>", f"<!DOCTYPE x\n{ENTRY}\n>",
                       f"<!--\n{ENTRY}\n", f"<![CDATA[\n{ENTRY}\n", f"<?\n{ENTRY}\n", f"<!x\n{ENTRY}\n"):
            with self.subTest(hidden=hidden[:10]):
                self.assertFalse(listing.Listing.warning(REPO, f"{warned}{hidden}\n")[0])
                self.assertFalse(listing.Listing.warning(REPO, f"{hidden.replace(ENTRY, warned)}\n{ENTRY}\n")[0], "nor the warning")
        self.assertTrue(listing.Listing.warning(REPO, f"<!DOCTYPE html>\n<!-- a note -->\n<?x y?>\n{warned}<![CDATA[x]]>\n{ENTRY}\n")[0],
                        "what is closed hides only itself")

    def test_the_state_is_not_read_once_a_cheap_check_failed(self):
        self.p.answers[f"{API}/users/Bee-ruche"] = (200, {"created_at": "2026-11-30T00:00:00Z"})
        with mock.patch.object(self.p, "read", side_effect=AssertionError("read")) as read:
            result = self.check()
        read.assert_not_called()
        self.assertEqual(dict((n, f) for n, _, f in result["checks"])["settings"], "not read: the repository, its license or its owner failed")

    def test_whatever_goes_wrong_fails_that_project_alone(self):
        for where, change, why in (
                ("reader", lambda p: setattr(p, "read", mock.Mock(side_effect=RuntimeError("boom"))), "its public state could not be read (RuntimeError)"),
                ("a ledger line that is no object", lambda p: p.lines.append([1]), None),
                ("fetch", lambda p: setattr(p, "fetch", mock.Mock(side_effect=RuntimeError("boom"))),
                 "the checks stopped on an error (RuntimeError)")):
            with self.subTest(where):
                project = Project(Path(self.tmp.name) / "states")
                change(project)
                result = self.check(project)
                self.assertFalse(result["listed"])
                self.assertIsNone(result["card"])
                if why:
                    self.assertIn(why, [found for _, _, found in result["checks"]])
        with mock.patch.object(hive, "health", side_effect=ZeroDivisionError):
            result = self.check()
        self.assertEqual(dict((n, f) for n, _, f in result["checks"])["settings"], "its public state could not be counted (ZeroDivisionError)")

    def test_public_state_puts_the_environment_back_whatever_happens(self):
        before = dict(os.environ)
        with mock.patch.dict(os.environ, {"GITHUB_TOKEN": "t0ken"}), \
                mock.patch.object(hive, "read_public_state", side_effect=RuntimeError("boom")):
            self.assertRaises(RuntimeError, listing.public_state, REPO)
            self.assertEqual(os.environ.get("GITHUB_TOKEN"), "t0ken")
        with mock.patch.object(hive, "anonymous", side_effect=OSError("half way")):
            self.assertRaises(OSError, listing.public_state, REPO)
        self.assertEqual(dict(os.environ), before)

        def sees(repository, folder):
            seen.append(dict(os.environ))
            raise hive.Unread("unreachable")
        seen = []
        with mock.patch.dict(os.environ, {"GITHUB_TOKEN": "t0ken"}), mock.patch.object(hive, "read_public_state", side_effect=sees):
            self.assertRaises(hive.Unread, listing.public_state, REPO)
        self.assertNotIn("GITHUB_TOKEN", seen[0], "git never sees the token")

    def test_a_deadline_leaves_the_projects_not_reached_unchecked(self):
        ticks = iter([0, 5, 20, 30])
        checker = listing.Listing(self.registry, NOW, self.p.fetch, self.p.read, deadline=10, clock=lambda: next(ticks))
        self.assertTrue(checker.check(REPO)["listed"])
        late = checker.check(REPO)
        self.assertEqual((late["listed"], late["late"], {found for _, _, found in late["checks"]}), (False, True, {listing.LATE}))

    @unittest.skipUnless(hasattr(signal, "setitimer"), "a system with no alarm: a project's own checks are not stopped there")
    def test_a_project_whose_own_checks_take_too_long_is_stopped_and_the_next_is_checked(self):
        """PROJECT_SECONDS: a project whose state is slow to read (a wait), or slow to count (a loop of Python's own), is
        stopped where it stands and reads as not checked in time; the environment a reading held is put back, and the
        project after it is checked as any other. An alarm that is lost (it lands where Python ignores an error) is
        followed by another, AGAIN_SECONDS later."""
        def waits(repository):
            time.sleep(8)
            return self.p.read(repository)

        def counts(repository):
            os.environ["HOME"] = "/a/reader/with/no/account"  # (as a reading of the state holds it: hive.anonymous)
            until = time.monotonic() + 8
            while time.monotonic() < until:
                pass
            return self.p.read(repository)

        def ignores(repository):
            try:
                time.sleep(8)
            except listing.Late:  # (as a finalizer would, where Python prints an error and goes on: the first alarm is lost)
                pass
            time.sleep(8)
            return self.p.read(repository)
        before = dict(os.environ)
        for slow in (waits, counts, ignores):
            with self.subTest(slow=slow.__name__):
                checker, began = listing.Listing(self.registry, NOW, self.p.fetch, slow), time.monotonic()
                with mock.patch.object(listing, "PROJECT_SECONDS", 0.3), mock.patch.object(listing, "AGAIN_SECONDS", 0.3):
                    late = checker.check(REPO)
                self.assertEqual((late["listed"], late["late"], late["crashed"], {found for _, _, found in late["checks"]}),
                                 (False, True, False, {listing.LATE}))
                self.assertLess(time.monotonic() - began, 4, "stopped at its time, not once the reading ended")
                self.assertEqual(dict(os.environ), before)
                checker.read_state = self.p.read
                self.assertTrue(checker.check(REPO)["listed"], "the next project is checked as any other")
        self.assertEqual(signal.getsignal(signal.SIGALRM), signal.SIG_DFL, "the alarm is left as it was found")
        self.assertEqual(signal.getitimer(signal.ITIMER_REAL), (0.0, 0.0), "and none is left ringing")
        self.assertLessEqual(12 * listing.PROJECT_SECONDS, home.BUILD_SECONDS, "a dozen slow projects fit in one build's time")

    def test_an_owner_ninety_days_old_passes(self):
        self.p.answers[f"{API}/users/Bee-ruche"] = (200, {"created_at": "2026-09-03T12:00:00Z"})
        self.assertEqual(self.failed(self.check()), [])

    def test_the_hives_own_organisation_is_listed_whatever_its_age(self):
        """The owner of the hive's own repository (hive.HIVE_ADDRESS) is not held to the age rule, whatever the case of its
        name; any other owner is."""
        self.assertEqual(listing.HIVE_OWNERS, (), "held as anyone's in these tests")
        listing.HIVE_OWNERS = ("bee-RUCHE",)
        for answer in ((200, {"created_at": "2026-12-01T00:00:00Z"}), (200, {"created_at": "yesterday"}), (None, None)):
            with self.subTest(answer=answer):
                self.p.answers[f"{API}/users/Bee-ruche"] = answer
                result = self.check()
                self.assertEqual(self.failed(result), [], result["checks"])
                self.assertIn("the hive's own organisation (Bee-ruche)", dict((name, said) for name, _, said in result["checks"])["owner"])
        listing.HIVE_OWNERS = ("someone-else",)
        self.p.answers[f"{API}/users/Bee-ruche"] = (200, {"created_at": "2026-12-01T00:00:00Z"})
        self.assertEqual(self.failed(self.check()), ["owner", "settings", "alive", "cadence", "needs"])

    def test_the_hives_own_organisation_is_the_owner_of_its_address(self):
        """The owner of the repository tools/hive/address names (Bee-ruche, of Bee-ruche/hive; a copy's own owner)."""
        self.assertEqual(self.hive_owners, (hive.HIVE_REPOSITORY.partition("/")[0],))

    def test_a_project_named_in_delisted_fails_and_the_file_must_be_the_hives(self):
        self.delisted([{"repository": "bee-ruche/TOY", "date": "2026-12-01", "rule": "rule 3, a volunteer's file"}])
        result = self.check()
        self.assertEqual(self.failed(result), ["delisted"])
        self.assertIn("removed on 2026-12-01 under rule 3", listing.lines_of(result)[-2])
        for broken in ({"projects": [{"repository": "x", "date": "2026-12-01", "rule": "r"}]},
                       {"projects": [{"repository": "a/b", "date": "1 Dec", "rule": "r"}]},
                       {"projects": [{"repository": "a/b", "date": "2026-12-01", "rule": "r", "by": "me"}]},
                       {"projects": {}}, []):
            with self.subTest(broken=broken):
                (self.registry / listing.DELISTED_FILE).write_text(json.dumps(broken))
                self.assertRaises(hive.HiveError, listing.Listing, self.registry, NOW, self.p.fetch, self.p.read)
        (self.registry / listing.DELISTED_FILE).unlink()
        self.assertRaises(hive.HiveError, listing.Listing, self.registry, NOW, self.p.fetch, self.p.read)

    def test_the_repositorys_own_delisted_file_starts_empty_and_reads(self):
        self.assertEqual(listing.read_delisted(ROOT), {})

    def test_what_a_project_or_github_says_is_printed_harmless(self):
        self.p.answers[f"{API}/repos/{REPO}"] = (200, {**self.p.answers[f"{API}/repos/{REPO}"][1],
                                                       "license": {"spdx_id": "X\n::error::pwned‮"}})
        printed = listing.lines_of(self.check())
        self.assertTrue(all(re.fullmatch(r"[ -~]*", line) for line in printed), printed)
        self.assertFalse(any("::error::" in line for line in printed))
        self.assertEqual(len(printed), len(listing.CHECKS) + 1)

    def test_github_unanswered_is_counted(self):
        for status in (None, 403, 429, 502):
            with self.subTest(status=status):
                project = Project(Path(self.tmp.name) / "states")
                project.answers[f"{API}/users/Bee-ruche"] = (status, b"")
                checker = listing.Listing(self.registry, NOW, project.fetch, project.read)
                checker.check(REPO)
                self.assertEqual(checker.unanswered, 1)
        checker = listing.Listing(self.registry, NOW, self.p.fetch, self.p.read)
        self.p.answers[listing.pages_address(REPO)] = (None, b"")
        result = checker.check(REPO)
        self.assertEqual(checker.unanswered, 0, "the project's page is the project's: not GitHub's API")
        # (Changed on purpose: a page that does not answer was a project that broke a rule. It still fails the check « page »,
        # and the project is said not reached, which home.py counts as not checked this time.)
        self.assertEqual((self.failed(result), result["unreached"], checker.unreached), (["page"], 1, 1))

    def test_a_page_or_branches_that_do_not_answer_are_not_reached_and_a_broken_rule_is(self):
        """GitHub's pages or git out (no answer, a status of 500 or more, the branches unreachable or not fetched): the
        project is not reached. A page that answers 404, or branches whose settings do not load, broke a rule."""
        page = listing.pages_address(REPO)
        for why, change, failing, unreached in (
                ("a page that does not answer", lambda p: p.answers.update({page: (None, b"")}), ["page"], 1),
                ("a page that fails on GitHub's side", lambda p: p.answers.update({page: (503, b"")}), ["page"], 1),
                ("branches unreachable", lambda p: setattr(p, "unread", "unreachable"), ["settings", "alive", "cadence", "needs"], 1),
                ("branches not fetched", lambda p: setattr(p, "unread", "unfetched"), ["settings", "alive", "cadence", "needs"], 1),
                ("both", lambda p: (p.answers.update({page: (502, b"")}), setattr(p, "unread", "unreachable")),
                 ["settings", "alive", "cadence", "page", "needs"], 2),
                ("no page", lambda p: p.answers.update({page: (404, b"")}), ["page"], 0),
                ("settings that do not load", lambda p: setattr(p, "unread", "settings"), ["settings", "alive", "cadence", "needs"], 0),
                ("no branch hive-state", lambda p: setattr(p, "unread", "no_state"), ["settings", "alive", "cadence", "needs"], 0),
                ("branches too heavy", lambda p: setattr(p, "unread", "heavy"), ["settings", "alive", "cadence", "needs"], 0)):
            with self.subTest(why):
                project = Project(Path(self.tmp.name) / "states")
                change(project)
                result = self.check(project)
                self.assertEqual((self.failed(result), result["unreached"], result["unanswered"]), (failing, unreached, 0))
                self.assertFalse(result["listed"])

    def test_the_pages_address(self):
        self.assertEqual(listing.pages_address("Bee-ruche/minizBee"), "https://bee-ruche.github.io/minizBee/")
        self.assertEqual(listing.pages_address("Some-One/some-one.github.io"), "https://some-one.github.io/")

    def test_fetch_refuses_anything_but_https_and_follows_no_redirection(self):
        self.assertRaises(ValueError, listing.fetch, "http://api.github.com/")
        self.assertRaises(ValueError, listing.fetch, "file:///etc/passwd")
        self.assertIsNone(listing._NoRedirection().redirect_request(None, None, 301, "Moved", {}, "https://elsewhere.org/"))
        with mock.patch.object(listing._OPENER, "open", side_effect=TimeoutError("slow")) as opened:
            self.assertEqual(listing.fetch("https://api.github.com/x"), (None, b""))
        request = opened.call_args.args[0]
        self.assertEqual(opened.call_args.kwargs, {"timeout": listing.HTTP_SECONDS})
        self.assertEqual({k.lower() for k in request.headers}, {"accept", "user-agent"}, "no account, nothing of the user's")

    def test_a_token_goes_to_githubs_api_alone(self):
        for url in ("https://bee-ruche.github.io/toy/", "https://raw.githubusercontent.com/Bee-ruche/toy/main/README.md",
                    "https://github.com/Bee-ruche/toy.git", "https://api.github.com.evil.org/x"):
            with self.subTest(url=url):
                self.assertRaises(ValueError, listing.fetch, url, token="t0ken")
        self.assertRaises(ValueError, listing.fetch, "https://api.github.com/x", token="two words")
        with mock.patch.object(listing._OPENER, "open", side_effect=TimeoutError("slow")) as opened:
            listing.fetch("https://api.github.com/x", token="t0ken")
        self.assertEqual(opened.call_args.args[0].get_header("Authorization"), "Bearer t0ken")
        checker = listing.Listing(self.registry, NOW, self.p.fetch, self.p.read, token="t0ken")
        checker.check(REPO)
        self.assertEqual({url: token for url, token in self.p.tokens},
                         {**{url: "t0ken" for url in self.p.answers if url.startswith(API + "/")}, listing.pages_address(REPO): None})

    def test_a_request_has_a_deadline_in_all(self):
        def slow(request, timeout):
            time.sleep(3)

        started = time.monotonic()
        with mock.patch.object(listing, "HTTP_SECONDS", 0.2), mock.patch.object(listing._OPENER, "open", side_effect=slow):
            self.assertEqual(listing.fetch("https://api.github.com/x"), (None, b""))
        self.assertLess(time.monotonic() - started, 2)

    def test_the_command_line(self):
        out = io.StringIO()
        with mock.patch.object(listing, "fetch", side_effect=self.p.fetch), mock.patch.object(listing, "public_state", side_effect=self.p.read), \
                contextlib.redirect_stdout(out), mock.patch.object(hive, "now", return_value=NOW):
            self.assertEqual(listing.main(["check", "--all", "--registry", str(self.registry)]), 0)
            self.assertEqual(listing.main(["check", REPO, "--registry", str(self.registry)]), 0)
            self.p.answers[f"{API}/repos/{REPO}/readme"] = (404, b"")
            self.assertEqual(listing.main(["check", REPO, "--registry", str(self.registry)]), 1)
        self.assertIn("FAIL Bee-ruche/toy warning: no README could be read (404)\n", out.getvalue())
        with contextlib.redirect_stderr(io.StringIO()):
            for argv in (["check"], ["check", "--all", REPO], ["check", "not a repository"]):
                with self.subTest(argv=argv), self.assertRaises(SystemExit) as stopped:
                    listing.main([*argv, "--registry", str(self.registry)])
                self.assertEqual(stopped.exception.code, 2)
            (self.registry / listing.DELISTED_FILE).write_text("{")
            self.assertEqual(listing.main(["check", "--all", "--registry", str(self.registry)]), 2)


class TheLinks(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links, self.sources, self.scripts, self.tags = [], [], 0, []

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        attributes = dict(attrs)
        if tag == "a":
            self.links.append(attributes.get("href"))
        if tag == "script":
            self.scripts += 1
        for name in ("src", "srcset", "data", "action", "style"):
            if name in attributes:
                self.sources.append((tag, name))
        self.links += [value for name, value in attrs if name.startswith("on")]  # (no handler attribute: counted as a link to fail)


class TestThePage(Case):
    def build(self, project=None, not_open=True):
        project = project or self.p
        out, said = Path(self.tmp.name) / "site", []
        code = home.build(self.registry, out, NOW, project.fetch, project.read, not_open, said.append)
        text = (out / "index.html").read_text(encoding="utf-8") if (out / "index.html").exists() else None
        return code, text, said

    def test_a_listed_project_has_its_card(self):
        code, text, said = self.build()
        self.assertEqual(code, 0)
        self.assertIn("LISTED Bee-ruche/toy", said)
        self.assertEqual(said[-1], "home: 1 of 1 project(s) listed")
        self.assertIn('<a href="https://github.com/Bee-ruche/toy">Bee-ruche/toy</a>', text)
        self.assertIn('<p><span class="soft">The project says:</span> A toy project</p>', text, "its own words, said to be the project's")
        self.assertIn('<p>Tasks cut so far: <strong>2 done</strong> · 2 left to do <span class="soft">(open or dealt), as its state says</span></p>', text)
        self.assertIn('<dt>Members, as its ledger says</dt><dd>2 (accounts with accepted work)</dd>', text)
        self.assertIn('<dt>Last acceptance, as its ledger says</dt><dd>2026-12-01</dd>', text)
        self.assertIn(f"<p>{html.escape(home.JOINING)}</p>", text)
        self.assertIn(f"<p>{html.escape(home.FIGURES)}</p>", text)
        self.assertNotIn("could not be checked", text)
        self.assertNotRegex(text.lower(), r"the hive count|hive counted|anyone can join")
        self.assertIn('<span class="chip">judge: <a href="https://github.com/Bee-ruche/hive/blob/main/docs/common-judge.md">common</a></span>', text)
        self.assertIn('<a href="https://bee-ruche.github.io/toy/">The project\x27s page</a>', text)
        for _, line in home.ENTRY_LINES:
            self.assertIn(f'>{line.format(repository=REPO)}</code></pre><button type="button" data-copy=', text)
        self.assertIn("<strong>Before you paste this line:</strong> it asks your AI assistant to work one task of Bee-ruche/toy for", text)
        card = text.split('<article class="card">', 1)[1].split("</article>", 1)[0]
        self.assertLess(card.index("Before you paste this line:"), min(card.index(line.format(repository=REPO)) for _, line in home.ENTRY_LINES),
                        "the warning before the lines, always")
        # The lines are folded under « Take a task », the warning folded with them and before them: no line anywhere
        # else on the card or the page, and the warning never in another fold than its lines.
        folded = re.findall(r'<details class="take"><summary>([^<]+)</summary><div>\n(.*?)\n</div></details>', card, re.S)
        self.assertEqual([summary for summary, _ in folded], [home.TAKE])
        inside = folded[0][1]
        self.assertTrue(inside.startswith('<p class="warning"><strong>Before you paste this line:</strong> '), inside[:80])
        for _, line in home.ENTRY_LINES:
            self.assertEqual(text.count(line.format(repository=REPO)), 1, "each line once on the page, inside the fold")
            self.assertIn(line.format(repository=REPO), inside)
        self.assertEqual(card.count("<details"), 1)
        self.assertEqual([label for label, _ in home.ENTRY_LINES], ["On a machine of yours, with Docker (recommended)", "In a session of your assistant"],
                         "the Docker way first, said to be the one recommended")
        self.assertLess(inside.index("with Docker (recommended)"), inside.index("In a session of your assistant"))
        self.assertIn(hive.progress_svg(2, 0, 4), card, "the tasks done beside those left to do, drawn (the list says them in words)")
        for _, path in home.LINKS:
            self.assertIn(f'href="https://github.com/Bee-ruche/hive/blob/main/{path}"', text)
        self.assertIn("1 of the 1 projects that asked to be listed pass the checks today.", text)

    def test_the_title_two_doors_then_whose_it_is_how_it_works_the_projects_and_how_to_start_one(self):
        """The public title, what the hive does, then two doors: first whoever has a project, to « Start your own project »,
        then whoever has AI quota to give, to the projects. Then whose it is, how it works; the projects, after what a
        volunteer lends, whose risk it is, and the banner, how a project gets listed folded above their cards; then how to
        start one, then the questions."""
        text = self.build()[1]
        self.assertIn(f"<title>La Ruche: {html.escape(home.TITLE)}</title>", text)
        self.assertIn(f'<meta property="og:title" content="La Ruche: {html.escape(home.TITLE)}">', text, "what a link to the page shows elsewhere")
        self.assertIn(f'<meta property="og:description" content="{html.escape(home.LEAD)}">', text)
        self.assertEqual([re.sub("</?span>", "", title) for title in re.findall(r"<h1>(.*?)</h1>", text)], [html.escape(home.TITLE)])
        self.assertIn(f'<p class="lead">{html.escape(home.LEAD)}</p>', text)
        doors = re.findall(r'<section class="door"><p class="who">([^<]+)</p><h2>([^<]+)</h2><p>([^<]+)</p><p class="go"><a href="([^"]+)">([^<]+)</a></p></section>',
                           text)
        any_account = int("<dd>any GitHub account" in text)
        self.assertEqual(doors, [("I have a project", "Put it in the hive", html.escape(home.DOORS[0][2]), "#start", "Start your own project"),
                                 ("I have AI quota to spare", "Work for somebody&#x27;s project", html.escape(home.DOORS[1][2]) + f" Open today to any GitHub account aged 90 days: {any_account} of the 1.", "#projects", "See the 1 project")])
        self.assertIn("the risks are said before the projects", home.DOORS[1][2])
        # What stands between whoever works for a project and its repository: four gates, and what they do not stop.
        safety = text.split('<section class="band" id="safety">', 1)[1].split("</section>", 1)[0]
        self.assertEqual(re.findall(r"<li><h3>([^<]+)</h3><p>([^<]+)</p></li>", safety), [(html.escape(a), html.escape(b)) for a, b in home.GATES])
        self.assertEqual(len(home.GATES), 4)
        self.assertIn(html.escape(home.SAFETY), safety)
        self.assertIn(html.escape(home.SAFETY_LIMITS), safety, "never the gates without what they do not stop")
        self.assertIn(f'<a href="{home.DOCS}{home.SAFETY_LINK[1]}">{home.SAFETY_LINK[0]}</a>', safety)
        self.assertEqual(home.SAFETY_LINK[1], "README.md#" + home.SAFETY_HEAD.lower().replace(" ", "-"), "GitHub's own anchor of that heading")
        # Whose it is: what nobody else holds, and the three ties that are there by default, with how to cut them.
        yours = text.split('<section class="band" id="yours">', 1)[1].split("</section>", 1)[0]
        self.assertEqual(re.findall(r"<li><h3>([^<]+)</h3><p>([^<]+)</p></li>", yours), [(html.escape(a), html.escape(b)) for a, b in home.YOURS])
        self.assertIn(html.escape(home.TIES), yours)
        self.assertIn(f'<a href="{home.DOCS}docs/fork.md">docs/fork.md</a>', yours)
        # What a volunteer lends, and that the risk is on their own account: docs/join.md's own words.
        join = " ".join((ROOT / "docs/join.md").read_text(encoding="utf-8").replace("\n>  ", " ").split())
        self.assertIn("No provider has said in writing that it does, so the risk is on your account", join)
        self.assertIn(f'<p class="risk">{html.escape(home.RISK)}</p>', text)
        self.assertIn("the risk is on your own account", home.RISK)
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertTrue(readme.startswith(f"# La Ruche: {home.TITLE}\n"), "the README opens on the same title")
        lenders = readme.split("\n## You have AI quota to spare, and no project?\n", 1)[1].split("\n## ", 1)[0]
        self.assertIn("the risk is on your own account", " ".join(lenders.split()), "and says whose risk it is, where it speaks to whoever lends")
        self.assertNotIn(home.ENTRY_WORDS, readme.lower(), "no line to paste for a volunteer without the whole warning beside it")
        self.assertIn(f"\n## {home.YOURS_HEAD}\n", readme)
        gates = readme.split(f"\n## {home.SAFETY_HEAD}\n", 1)[1].split("\n## ", 1)[0]
        self.assertEqual(re.findall(r"^\| ([1-9])\. ", gates, re.M), ["1", "2", "3", "4"], "the README's table has the same four gates")
        self.assertIn("**What these gates do not stop**", gates)
        self.assertLess(text.index('id="projects"'), text.index('<p class="risk">'))
        self.assertLess(text.index('<p class="risk">'), text.index(f'<p class="banner">{html.escape(home.BANNER)}</p>'))
        self.assertLess(text.index('<p class="banner">'), text.index('<article class="card">'), "both before the first card")
        order = [text.index(mark) for mark in ('<div class="doors">', 'id="safety"', 'id="yours"', 'id="how"', 'id="projects"', 'id="start"', 'id="faq"', "<footer>")]
        self.assertEqual(order, sorted(order), "doors, what stands between the workers and the project, whose it is, how it works, the projects, how to start one, the questions")
        self.assertEqual(re.findall(r'<ol class="flow">(.*?)</ol>', text, re.S)[0].count("<li>"), 4)
        projects = text.split('<section class="band" id="projects">', 1)[1].split("</section>", 1)[0]
        listed = projects.split('<div class="cards">', 1)[0]
        self.assertIn(f"<details><summary>{html.escape(home.LISTED)}</summary><div>\n<p>{html.escape(home.HOW_LISTED)}</p>\n"
                      "<p>1 of the 1 projects that asked to be listed pass the checks today.</p>\n"
                      f"<p>{html.escape(home.JOINING)}</p>\n<p>{html.escape(home.FIGURES)}</p>\n", listed, "folded above the cards")
        self.assertIn("<ul class=\"tally\" aria-label=\"Today's listing\">", listed)
        self.assertEqual(re.findall(r"<li><strong>([0-9]+)</strong>([^<]+)</li>", listed),
                         [("1", "project listed"), ("2", "tasks done, as their states say"), ("2", "tasks left to do")],
                         "the cards' own figures added up, the members never")
        # Questions before one starts: the hive's own texts, folded; none holds an entry line.
        faq = text.split('<section class="band" id="faq">', 1)[1].split("</section>", 1)[0]
        self.assertEqual(re.findall(r"<details><summary>([^<]+)</summary>", faq), [html.escape(question, quote=True) for question, _ in home.FAQ])
        self.assertIn(f"<p>{html.escape(home.COST, quote=True)}</p>", faq)
        self.assertNotIn("Work for the hive on", faq)
        self.assertNotRegex(faq.lower(), r"written by an ai|by an ai\b")
        # No percentage anywhere on the page (its style aside), nor a bar of the progress page's.
        shown = text.split("</style>", 1)[1]
        self.assertNotRegex(shown, r"[0-9] ?%|<progress", "no percentage on the home page")

    def test_the_hives_own_projects_first_then_the_others_by_rule_alone(self):
        """The hive's own in the showcase's order, with its words and a day; then everyone else's: those that take any
        account first, then the latest acceptance, then the name, and nothing the showcase says of them is shown."""
        listing.HIVE_OWNERS = ("bee-RUCHE",)
        cards = [{"repository": "z/last", "kind": "common", "takes": None, "last": "2026-12-20T00:00:00Z"},
                 {"repository": "Bee-ruche/plain", "kind": "common", "description": "Its own words"},
                 {"repository": "b/open", "kind": "common", "takes": 30, "last": "2026-12-01T00:00:00Z"},
                 {"repository": "Bee-ruche/second", "kind": "common", "description": "not shown", "takes": None},
                 {"repository": "a/invited", "kind": "common", "takes": None, "last": "2026-12-20T00:00:00Z"},
                 {"repository": "c/fresh", "kind": "common", "takes": 0, "last": "2026-12-09T00:00:00Z"},
                 {"repository": "d/never", "kind": "common", "takes": True, "last": "not a day"},
                 {"repository": "e/old", "kind": "common", "takes": 3650, "last": "2026-12-15T00:00:00Z"},
                 {"repository": "bee-ruche/First", "kind": "common", "takes": 90}]
        said = {"figure": "3 of <4>", "label": "things done", "what": "The work.", "held": "the same bytes.", "day": "2026-12-02"}
        self.showcase({"about": "a", "example": "One <task>.", "proof": "One & all.", "projects": [{**said, "repository": "Bee-ruche/first"}, {**said, "repository": "Bee-ruche/second"},
                                                                       {**said, "repository": "b/open", "label": "praise"}]})
        showcase = home.read_showcase(self.registry)
        self.assertEqual(list(showcase["projects"]), ["bee-ruche/first", "bee-ruche/second"], "of the hive's own projects alone")
        text = home.render(cards, 9, NOW, showcase=showcase)
        names = re.findall(r'<h3><a href="https://github.com/([^"]+)">', text)
        self.assertEqual(names, ["bee-ruche/First", "Bee-ruche/second", "Bee-ruche/plain", "c/fresh", "b/open", "a/invited", "z/last", "e/old", "d/never"],
                         "a project that asks for accounts ten years old is not open to any")
        self.assertIn("aged 90 days: 3 of the 9.", text)
        self.assertLess(text.index(html.escape(home.OURS)), text.index("bee-ruche/First</a>"))
        self.assertLess(text.index("Bee-ruche/plain</a>"), text.index(html.escape(home.ORDER)))
        self.assertLess(text.index(html.escape(home.ORDER)), text.index("c/fresh</a>"), "the order is said before the cards it orders")
        self.assertNotIn(html.escape(home.NO_OTHERS), text)
        self.assertEqual(text.count('<p class="big"><strong>3 of &lt;4&gt;</strong> things done</p>'), 2)
        self.assertEqual(text.count("As of 2026-12-02."), 2, "each figure with its day")
        self.assertNotIn("praise", text)
        self.assertNotIn("not shown", text)
        self.assertIn("Its own words", text)
        self.assertIn('<p class="proof">One &amp; all.</p>', text)
        self.assertIn('<p class="example">One &lt;task&gt;.</p>', text)
        whom = re.findall(rf"<dt>{home.WHOM}</dt><dd>([^<]+)</dd>", text)
        self.assertEqual(whom, ["any GitHub account aged 90 days or more", home.TAKES_INVITED, home.TAKES_INVITED, home.TAKES_ALL,
                                "any GitHub account aged 30 days or more"] + [home.TAKES_INVITED] * 2
                         + ["any GitHub account aged 3650 days or more", home.TAKES_INVITED])
        # With no one else's project, the page says so, and how to be the first.
        alone = home.render([cards[1]], 1, NOW)
        self.assertIn(f'<p class="none">{html.escape(home.NO_OTHERS)} <a href="#start">{home.START_GO}</a></p>', alone)
        self.assertNotRegex(alone.split("</style>", 1)[1], 'class="(proof|example)"')
        # In a copy of the hive, whose owner is another, nothing of what this hive says of its own is shown.
        listing.HIVE_OWNERS = ("alice",)
        self.assertEqual(home.read_showcase(self.registry), {"example": "", "proof": "", "projects": {}})

    def showcase(self, data):
        (self.registry / home.SHOWCASE_FILE).write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")

    def test_a_showcase_of_any_other_shape_writes_no_page(self):
        listing.HIVE_OWNERS = ("Bee-ruche",)
        good = {"repository": REPO, "figure": "1", "label": "l", "what": "w", "held": "h", "day": "2026-12-02"}
        self.assertEqual(home.read_showcase(self.registry), {"example": "", "proof": "", "projects": {}}, "no file: nothing to say")
        self.showcase({"projects": [good]})
        self.assertEqual(home.read_showcase(self.registry), {"example": "", "proof": "", "projects": {REPO.lower(): good}})
        entries = [{**good, "day": "today"}, {**good, "day": None}, {**good, "extra": "x"}, {k: v for k, v in good.items() if k != "held"}, {**good, "figure": 3},
                   {**good, "what": "w" * 241}, {**good, "what": "two\nlines"}, {**good, "held": "\u202e"}, {**good, "what": "Work for the hive on a/b"}, "x",
                   {**good, "repository": ["a"]}]
        wrong = [{"projects": [entry]} for entry in entries] + [{}, [], {"projects": {}}, {"projects": [], "proof": 3}, {"projects": [], "proof": "p" * 301},
                                                                {"projects": [], "example": "Work for the hive on a/b"},
                                                                "{", '{"projects": [], "about": "' + "a" * (home.SHOWCASE_BYTES) + '"}']
        for data in wrong:
            with self.subTest(data=str(data)[:80]):
                self.showcase(data)
                with self.assertRaisesRegex(hive.HiveError, "showcase.json"):
                    home.read_showcase(self.registry)
        with self.assertRaises(hive.HiveError):
            self.build()
        self.assertFalse((Path(self.tmp.name) / "site" / "index.html").exists())

    def test_what_the_page_and_the_readme_say_of_the_hives_own_projects_is_the_same(self):
        listing.HIVE_OWNERS = self.hive_owners
        written = json.loads((ROOT / home.SHOWCASE_FILE).read_text(encoding="utf-8"))
        listed = {name.lower() for name in hive.read_projects(ROOT)}
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        kept = home.read_showcase(ROOT)["projects"]
        own = [entry for entry in written["projects"] if entry["repository"].partition("/")[0].lower() in {name.lower() for name in self.hive_owners}]
        self.assertEqual(list(kept.values()), own, "a copy of the hive keeps the file, and its page leaves our projects out")
        for entry in own:
            with self.subTest(repository=entry["repository"]):
                self.assertIn(entry["repository"].lower(), listed, "named in hive/projects.json too")
                row = re.search(rf"^\| \[[^\]]+\]\(https://github\.com/{re.escape(entry['repository'])}\) \|.*$", readme, re.M)
                self.assertIsNotNone(row, "a row of the README's table")
                self.assertIn(entry["figure"], row.group(0))

    def test_start_your_own_project_says_the_path_in_plain_words(self):
        """For a person who is no developer: what the hive does for them, the five steps with their times (the progress
        page's own steps and times), and no percentage; what they need, what their own hands do, and docs/architect.md's
        line to give their AI, with a Copy button; below the projects."""
        text = self.build()[1]
        start = text.split('<section class="band" id="start">', 1)[1].split("</section>", 1)[0]
        self.assertIn("<h2>Start your own project</h2>", start)
        before, after = start.split('<div class="panel">', 1)
        for number, title in enumerate(hive.PROGRESS_STEP_SAID, 1):
            name, time_taken, about = hive.PROGRESS_STEP_SAID[title]["en"]
            self.assertIn(f'<li><div class="head"><strong>{number}. {html.escape(name)}</strong><span class="soft">{html.escape(time_taken)}</span></div>'
                          f"<p>{html.escape(about, quote=True)}</p></li>", before)
        self.assertEqual(number, 5)
        self.assertNotRegex(start, r"[0-9] ?%|<progress|<svg|<details", "no percentage, no bar, nothing folded")
        for need in home.START_NEEDS:
            self.assertIn(f"<li>{html.escape(need, quote=True)}</li>", after)
        self.assertIn(f'<pre><code id="start-line">{html.escape(home.START_LINE)}</code></pre><button type="button" data-copy="start-line" hidden>Copy</button>', after)
        self.assertIn('<a href="https://github.com/Bee-ruche/hive/blob/main/docs/architect.md">docs/architect.md</a>', after)
        self.assertGreater(text.index('id="start"'), text.index("<h2>Projects in the hive</h2>"), "below the projects")
        self.assertIn("never types a yes for you", home.START_HANDS)
        self.assertNotRegex(start.lower(), r"\b(deal|deals|ruleset|rulesets|tick|digest|preset|bees?-line)\b", "none of the hive's own words")
        self.assertNotIn("founder", start)
        self.assertEqual(start.count("<button"), 1)

    def test_the_banner_while_not_open(self):
        self.assertTrue(home.NOT_OPEN_YET, "on until the hive is open beyond its one open pilot")
        self.assertIn(f'<p class="banner">{home.BANNER}</p>', self.build()[1])
        self.assertNotIn("banner", self.build(not_open=False)[1].split("</style>")[1])
        self.assertEqual(home.BANNER, "Each project decides whom it takes: any GitHub account old enough, or only the people it invites. Each card says it.")

    def test_a_project_that_fails_a_check_is_absent_and_one_delisted_too(self):
        other = "Bee-ruche/port"
        self.projects([REPO, other])
        port = Project(Path(self.tmp.name) / "states", other)
        port.answers[listing.pages_address(other)] = (404, b"")

        def fetch(url, accept="application/vnd.github+json"):
            return (port if "/port" in url or "port/" in url else self.p).fetch(url, accept)

        def read(repository):
            return (port if repository == other else self.p).read(repository)

        out, said = Path(self.tmp.name) / "site", []
        self.assertEqual(home.build(self.registry, out, NOW, fetch, read, True, said.append), 0)
        text = (out / "index.html").read_text(encoding="utf-8")
        self.assertIn("Bee-ruche/toy</a>", text)
        self.assertNotIn("Bee-ruche/port", text)
        self.assertIn("1 of the 2 projects", text)
        self.assertIn("FAIL Bee-ruche/port page: https://bee-ruche.github.io/port/ answered 404", said)
        self.delisted([{"repository": REPO, "date": "2026-12-01", "rule": "rule 2"}])
        self.assertEqual(home.build(self.registry, out, NOW, fetch, read, True, said.append), 0)
        text = (out / "index.html").read_text(encoding="utf-8")
        self.assertNotIn("Bee-ruche/toy</a>", text)
        self.assertNotIn('class="card"', text)
        self.assertIn(html.escape(home.NO_OTHERS), text)
        self.assertIn("0 of the 2 projects", text)

    def test_hostile_descriptions_and_names_are_escaped(self):
        hostile = '</p><script>alert(1)</script><a href="javascript:x" onclick="y">‮gnp.exe\n\x07next line & "quotes" \'too\''
        self.p.answers[f"{API}/repos/{REPO}"][1]["description"] = hostile
        text = self.build()[1]
        self.assertNotIn("<script>alert", text)
        self.assertNotIn("javascript:", text.replace("&quot;javascript:x&quot;", ""))
        self.assertNotIn("‮", text)
        self.assertNotIn("\x07", text)
        self.assertIn("&lt;/p&gt;&lt;script&gt;alert(1)&lt;/script&gt;&lt;a href=&quot;javascript:x&quot; onclick=&quot;y&quot;&gt;gnp.exe next line "
                      "&amp; &quot;quotes&quot; &#x27;too&#x27;</p>", text)
        self.p.answers[f"{API}/repos/{REPO}"][1]["description"] = "x" * 5000
        self.assertIn('<p><span class="soft">The project says:</span> ' + "x" * (home.DESCRIPTION_CHARS - 1) + "…</p>", self.build()[1])
        self.p.answers[f"{API}/repos/{REPO}"][1]["description"] = None
        self.assertIn("<p>No description.</p>", self.build()[1])
        # A name the hive's own pattern would never let through, given to the page itself: escaped all the same.
        card = {"repository": 'a"><img onerror=x>/b<script>', "kind": "<i>", "open": "<b>", "done": -1, "members": 3, "last": "<u>",
                "description": "d"}
        text = home.render([card], 1, NOW)
        self.assertNotIn("<img", text)
        self.assertNotIn("b<script>", text)
        self.assertNotIn("<i>", text)
        self.assertNotIn("<b>", text)
        self.assertNotIn("<u>", text)
        self.assertIn('<span class="chip">judge: unknown</span>', text)
        self.assertIn("<p>Tasks cut so far: <strong>0 done</strong> · 0 left to do", text)
        self.assertIn("<li><strong>0</strong>tasks done, as their states say</li>", text, "the tally adds up the same whole numbers")
        self.assertIn("<dd>none yet</dd>", text)

    def test_on_every_card_the_lines_are_read_only_after_their_warning(self):
        """Several cards, some with hostile data given straight to the page: on each, every entry line sits in the one
        fold « Take a task », after the warning; no line is anywhere else, a description that holds an entry line's
        words included (it is not shown); a kind of no hashable shape, or a name of no owner/name shape, breaks nothing."""
        self.assertTrue(all(line.lower().startswith(home.ENTRY_WORDS) for _, line in home.ENTRY_LINES))
        copied = home.ENTRY_LINES[1][1].format(repository="o/p")
        cards = [{"repository": "o/p", "kind": "common", "open": 1, "done": 1, "members": 1, "last": "2026-12-01T00:00:00Z",
                  "description": copied.upper()},
                 {"repository": "q/r", "kind": [], "open": 0, "done": 0, "members": 0, "description": "Work  for\tthe hive ON x/y"},
                 {"repository": "no-slash", "kind": {}, "description": "A fine project"}]
        text = home.render(cards, 3, NOW)
        articles = re.findall(r'<article class="card">(.*?)</article>', text, re.S)
        self.assertEqual(len(articles), 3)
        articles.sort(key=lambda article: next(i for i, card in enumerate(cards) if f">{card['repository']}</a>" in article))  # (the page's order aside)
        for card, article in zip(cards, articles):
            with self.subTest(repository=card["repository"]):
                inside = re.fullmatch(r'(.*)<details class="take"><summary>[^<]+</summary><div>\n(.*?)\n</div></details>\n', article, re.S)
                self.assertIsNotNone(inside, article[-300:])
                before, folded = inside.groups()
                self.assertTrue(folded.startswith('<p class="warning"><strong>Before you paste this line:</strong> '))
                for _, line in home.ENTRY_LINES:
                    shown = html.escape(line.format(repository=card["repository"]))
                    self.assertEqual(text.count(shown), 1, "once on the page")
                    self.assertGreater(folded.index(shown), folded.index("</p>"), "after the warning")
                self.assertNotIn(home.ENTRY_WORDS, before.lower(), "nothing of a line before the fold")
        self.assertEqual(text.count(f'<p class="soft">{html.escape(home.HIDDEN)}</p>'), 2, "the descriptions that hold a line's words")
        self.assertIn("<p><span class=\"soft\">The project says:</span> A fine project</p>", articles[2])
        self.assertNotIn(copied.upper(), text)
        self.assertNotIn("The project&#x27;s page", articles[2], "no page address made from a name of no owner/name shape")
        self.assertEqual(text.count('<span class="chip">judge: unknown</span>'), 2)
        # The filter, at best: a line's words in full-width letters, or its other words alone, are read as the line's; a
        # description with none of them is shown.
        wide = "".join(chr(ord(c) + 0xFEE0) if "!" <= c <= "~" else c for c in "Work for the HIVE on x/y")
        self.assertNotEqual(wide.lower(), "work for the hive on x/y")
        for description in (wide, "Run it with me,  one TASK now", "\u3000work\u3000for the hive\u00a0on"):
            with self.subTest(description=description):
                self.assertTrue(home.holds_entry_words(description))
                shown = home.render([{"repository": "o/p", "kind": "common", "description": description}], 1, NOW)
                self.assertIn(f'<p class="soft">{html.escape(home.HIDDEN)}</p>', shown)
                self.assertNotIn("The project says:", shown)
        for description in ("Work for the hivemind", "One task at a time, for the hive", None, 7):
            with self.subTest(description=description):
                self.assertFalse(home.holds_entry_words(description))
        kept = home.render([{"repository": "o/p", "kind": "common", "description": "One task at a time, for the hive"}], 1, NOW)
        self.assertIn('<p><span class="soft">The project says:</span> One task at a time, for the hive</p>', kept)
        self.assertNotIn(html.escape(home.HIDDEN), kept)

    def test_the_page_loads_nothing_and_its_one_script_is_allowed_by_its_hash(self):
        text = self.build()[1]
        found = TheLinks()
        found.feed(text)
        self.assertEqual(found.sources, [], "no source, no inline style attribute")
        self.assertEqual(found.scripts, 1)
        anchors = [link for link in found.links if link.startswith("#")]  # (the page's own parts: an id of the page each)
        self.assertEqual(sorted(set(anchors)), ["#faq", "#how", "#projects", "#safety", "#start", "#yours"])
        self.assertTrue(all(f' id="{anchor[1:]}"' in text for anchor in anchors), anchors)
        others = [link for link in found.links if not link.startswith("#")]
        self.assertTrue(all(link.startswith("https://") for link in others), others)
        self.assertEqual({link.split("/")[2] for link in others}, {"github.com", "bee-ruche.github.io"})
        script = re.search(r"<script>(.*?)</script>", text, re.S).group(1)
        self.assertEqual(script, home.SCRIPT)
        import base64
        import hashlib
        digest = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
        self.assertIn(f"script-src 'sha256-{digest}'", html.unescape(text))
        self.assertIn("default-src 'none'", html.unescape(text))
        self.assertNotRegex(text, r"(?i)@import|url\(|<link|<iframe|<img|fonts\.g")

    def two(self):
        """Two listed projects, toy and port, each with its own answers: (fetch, read, port)."""
        other = "Bee-ruche/port"
        self.projects([REPO, other])
        port = Project(Path(self.tmp.name) / "states", other)

        def fetch(url, accept="application/vnd.github+json", **more):
            return (port if "/port" in url else self.p).fetch(url, accept, **more)

        def read(repository):
            return (port if repository == other else self.p).read(repository)
        return fetch, read, port

    def test_no_page_when_github_answers_nothing_at_all(self):
        for url in list(self.p.answers):
            if url.startswith(API + "/"):
                self.p.answers[url] = (403, b"")
        code, text, said = self.build()
        self.assertEqual((code, text), (1, None))
        self.assertEqual(said[-1], "home: GitHub's API answered none of 3 question(s): no page is written")

    def test_an_outage_leaves_out_the_projects_not_answered_and_the_page_says_so(self):
        fetch, read, port = self.two()
        port.answers[f"{API}/repos/Bee-ruche/port"] = (502, b"")
        out, said = Path(self.tmp.name) / "site", []
        self.assertEqual(home.build(self.registry, out, NOW, fetch, read, True, said.append), 0)
        text = (out / "index.html").read_text(encoding="utf-8")
        self.assertIn("Bee-ruche/toy</a>", text)
        self.assertNotIn("Bee-ruche/port", text)
        self.assertIn(f"<p>{html.escape(home.UNCHECKED.format(count=1))}</p>", text)
        self.assertEqual(said[-1], "home: 1 of 2 project(s) listed, 1 not checked this time")

    def test_a_page_or_branches_that_do_not_answer_count_as_not_checked_and_a_broken_rule_does_not(self):
        for why, change, unchecked in (
                ("its page does not answer", lambda port: port.answers.update({listing.pages_address("Bee-ruche/port"): (None, b"")}), 1),
                ("its page fails on GitHub's side", lambda port: port.answers.update({listing.pages_address("Bee-ruche/port"): (503, b"")}), 1),
                ("its branches are unreachable", lambda port: setattr(port, "unread", "unreachable"), 1),
                ("its branches are not fetched", lambda port: setattr(port, "unread", "unfetched"), 1),
                ("its page is absent", lambda port: port.answers.update({listing.pages_address("Bee-ruche/port"): (404, b"")}), 0),
                ("its settings do not load", lambda port: setattr(port, "unread", "settings"), 0)):
            with self.subTest(why):
                fetch, read, port = self.two()
                change(port)
                out, said = Path(self.tmp.name) / "site", []
                self.assertEqual(home.build(self.registry, out, NOW, fetch, read, True, said.append), 0)
                text = (out / "index.html").read_text(encoding="utf-8")
                self.assertIn("Bee-ruche/toy</a>", text)
                self.assertNotIn("Bee-ruche/port", text)
                self.assertEqual(f"<p>{html.escape(home.UNCHECKED.format(count=1))}</p>" in text, bool(unchecked))
                self.assertEqual(said[-1], "home: 1 of 2 project(s) listed" + (", 1 not checked this time" if unchecked else ""))

    def test_a_project_whose_checks_stop_on_an_error_counts_as_not_checked(self):
        fetch, read, port = self.two()

        def breaks(url, accept="application/vnd.github+json", **more):
            if "Bee-ruche/toy" in url:
                raise RuntimeError("boom")
            return fetch(url, accept, **more)

        out, said = Path(self.tmp.name) / "site", []
        self.assertEqual(home.build(self.registry, out, NOW, breaks, read, True, said.append), 0)
        self.assertIn("FAIL Bee-ruche/toy repository: the checks stopped on an error (RuntimeError)", said)
        text = (out / "index.html").read_text(encoding="utf-8")
        self.assertIn("Bee-ruche/port</a>", text)
        self.assertIn(f"<p>{html.escape(home.UNCHECKED.format(count=1))}</p>", text)
        self.assertEqual(said[-1], "home: 1 of 2 project(s) listed, 1 not checked this time")

    def test_no_page_when_every_project_stops_before_its_first_question(self):
        self.two()
        out, said = Path(self.tmp.name) / "site", []
        broken = mock.Mock(side_effect=RuntimeError("boom"))
        self.assertEqual(home.build(self.registry, out, NOW, broken, self.p.read, True, said.append), 1)
        self.assertFalse(out.exists())
        self.assertEqual(said[-1], "home: GitHub's API answered none of 0 question(s): no page is written")

    def test_one_project_that_breaks_the_checks_stops_nothing_and_the_deadline_holds(self):
        fetch, read, port = self.two()
        self.projects(["Bee-ruche/toy", "Bee-ruche/port"])
        self.p.read = mock.Mock(side_effect=RuntimeError("boom"))
        out, said = Path(self.tmp.name) / "site", []
        self.assertEqual(home.build(self.registry, out, NOW, fetch, read, True, said.append), 0)
        self.assertIn("FAIL Bee-ruche/toy settings: its public state could not be read (RuntimeError)", said)
        self.assertIn("LISTED Bee-ruche/port", said)
        self.assertIn("Bee-ruche/port</a>", (out / "index.html").read_text(encoding="utf-8"))
        ticks, said = iter([0, 1, 800]), []
        self.assertEqual(home.build(self.registry, out, NOW, fetch, read, True, said.append, clock=lambda: next(ticks)), 0)
        self.assertIn(f"FAIL Bee-ruche/port repository: {listing.LATE}", said)
        self.assertIn(f"<p>{html.escape(home.UNCHECKED.format(count=1))}</p>", (out / "index.html").read_text(encoding="utf-8"))
        self.assertEqual(home.BUILD_SECONDS, 720, "under the workflow job's 20 minutes")

    def test_the_workflows_token_reaches_githubs_api_alone(self):
        out = Path(self.tmp.name) / "out"
        with mock.patch.object(listing, "fetch", side_effect=self.p.fetch), mock.patch.object(listing, "public_state", side_effect=self.p.read), \
                contextlib.redirect_stdout(io.StringIO()), mock.patch.object(hive, "now", return_value=NOW), \
                mock.patch.dict(os.environ, {"GITHUB_TOKEN": "ghs_t0ken"}):
            self.assertEqual(home.main(["--out", str(out), "--registry", str(self.registry)]), 0)
        self.assertEqual({url: token for url, token in self.p.tokens},
                         {**{url: "ghs_t0ken" for url in self.p.answers if url.startswith(API + "/")}, listing.pages_address(REPO): None})
        self.assertNotIn("ghs_t0ken", (out / "index.html").read_text(encoding="utf-8"))
        with mock.patch.dict(os.environ, {"GITHUB_TOKEN": "bad value\n"}), contextlib.redirect_stderr(io.StringIO()) as said:
            self.assertEqual(home.main(["--out", str(out), "--registry", str(self.registry)]), 2)
        self.assertNotIn("bad value", said.getvalue())
        long = "ghs_" + "a1B2-c3D4_e5.F6" * 34  # (a stateless installation token, as the Actions token is since 2026: about 520 characters)
        self.assertTrue(listing.TOKEN.match(long), "the Actions token of 2026 is a token's shape")
        self.assertFalse(listing.TOKEN.match("x" * 4097))

    def test_the_command_line_writes_one_file(self):
        out = Path(self.tmp.name) / "out"
        with mock.patch.object(listing, "fetch", side_effect=self.p.fetch), mock.patch.object(listing, "public_state", side_effect=self.p.read), \
                contextlib.redirect_stdout(io.StringIO()), mock.patch.object(hive, "now", return_value=NOW):
            self.assertEqual(home.main(["--out", str(out), "--registry", str(self.registry)]), 0)
            self.assertEqual(sorted(os.listdir(out)), ["index.html"])
            (out / "index.html").unlink()
            (out / "index.html").mkdir()
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(home.main(["--out", str(out), "--registry", str(self.registry)]), 2)

    def test_the_texts_beside_the_line_are_the_docs_own(self):
        """The entry lines are join.md's, and the warning architect.md's, with the project's name."""
        join = (ROOT / "docs/join.md").read_text(encoding="utf-8")
        for _, line in home.ENTRY_LINES:
            self.assertIn("\n" + line.format(repository="<owner/project>") + "\n", join)
        architect = (ROOT / "docs/architect.md").read_text(encoding="utf-8")
        quoted = re.search(r"\n(> \*\*Before you paste this line:\*\*.*?)\n\n", architect, re.S).group(1)
        flat = " ".join(line[2:] for line in quoted.splitlines()).replace("**", "").replace("`", "")
        self.assertEqual(flat, f"{home.WARNING_HEAD} {home.WARNING.format(repository='<owner/project>')} {home.WARNING_LINK}.")
        self.assertIn(listing.WARNING_SENTENCE, home.WARNING_HEAD)
        begin = re.search(r"give it one line:\n\n(> Help me put .*?)\n\n", architect, re.S).group(1)
        self.assertEqual(" ".join(line[2:] for line in begin.splitlines()), home.START_LINE, "the line to give one's AI is architect.md's own")
        self.assertIs(home.ENTRY_LINES[1][1], listing.ENTRY_LINE, "the line the listing looks for is the line the page shows")


class TestTheHomeWorkflow(unittest.TestCase):
    """.github/workflows/home.yml: builds the page once a day and by hand, in the hive's own repository alone, with
    the job's reading token for GitHub's API alone; only its deploy job may deploy to GitHub Pages, on the schedule
    only while the repository's variable HOME_PAGES says so, with the official actions pinned by commit."""

    def test_least_privilege_and_pinned_actions(self):
        text = (ROOT / ".github/workflows/home.yml").read_text(encoding="utf-8")
        body = re.sub(r"(?m)^\s*#.*$\n?", "", text)
        self.assertIn("\npermissions: {}\n", body)
        on = re.search(r"(?ms)^on:\n(.*?)^\S", body).group(1)
        self.assertEqual(re.findall(r"(?m)^  (\S+):", on), ["schedule", "workflow_dispatch"], "exactly a schedule and a start by hand")
        self.assertRegex(on, r'\A  schedule:\n    - cron: "[0-9]{1,2} [0-9]{1,2} \* \* \*"\n  workflow_dispatch:\n\n?\Z', "once a day")
        build, deploy = body.split("\n  deploy:\n")
        self.assertIn("    permissions:\n      contents: read\n    steps:", build)
        self.assertIn("    permissions:\n      pages: write\n      id-token: write\n", deploy)
        self.assertNotIn("pages:", build.split("jobs:")[1])
        self.assertNotIn("id-token", build)
        # Built and deployed from the hive's main branch alone, on the schedule (which runs there) and by hand: a start
        # by hand on another branch builds nothing and deploys nothing. And in the hive's own repository alone, the one
        # its tools/hive/address names: a copy that names another there (the hive it was copied from) makes no page and
        # deploys nothing; no hive is named in the file itself.
        self.assertIn("    if: github.ref == 'refs/heads/main'\n", build)
        self.assertIn("    if: needs.build.outputs.home == 'yes' && github.ref == 'refs/heads/main' && (github.event_name == 'workflow_dispatch' "
                      "|| vars.HOME_PAGES == 'true')\n", deploy)
        self.assertNotIn("bee-ruche", body.lower())
        self.assertIn("    outputs:\n      home: ${{ steps.address.outputs.home }}\n    permissions:\n", build)
        steps = build.split("    steps:\n")[1].split("      - ")[1:]
        self.assertTrue(steps[0].startswith("uses: actions/checkout@"), steps[0])
        self.assertTrue(steps[1].startswith("name: This repository is the hive its tools/hive/address names (another makes no page)\n"
                                            "        id: address\n        env:\n          REPOSITORY: ${{ github.repository }}\n          EVENT: "
                                            "${{ github.event_name }}\n          HOME_PAGES: ${{ vars.HOME_PAGES }}\n        run: |\n"), steps[1])
        self.assertEqual([step.split("\n")[1] for step in steps[2:]], ["        if: steps.address.outputs.home == 'yes'"] * 2,
                         "the page and its upload, only there")
        run = steps[1].split("        run: |\n")[1]
        for repository, written, made in (("Bee-ruche/hive", b"Bee-ruche/hive\n", True), ("bee-ruche/HIVE", b"Bee-ruche/hive\n", True),
                                          ("someone/hive", b"someone/hive\n", True), ("someone/hive", b"Bee-ruche/hive\n", False),
                                          ("Bee-ruche/hive", b"someone/hive\n", False), ("someone/hive", b"", False), ("someone/hive", None, False)):
            with self.subTest(repository=repository, written=written), tempfile.TemporaryDirectory() as folder:
                (Path(folder) / "tools/hive").mkdir(parents=True)
                if written is not None:
                    (Path(folder) / "tools/hive/address").write_bytes(written)
                (Path(folder) / "out").write_text("")
                ran = subprocess.run(["bash", "-e", "-c", run], cwd=folder, capture_output=True, text=True, timeout=60,
                                     env={"PATH": os.environ["PATH"], "REPOSITORY": repository, "GITHUB_OUTPUT": str(Path(folder) / "out")})
                self.assertEqual((ran.returncode, (Path(folder) / "out").read_text()), (0, "home=yes\n" if made else ""), ran.stdout + ran.stderr)
                self.assertNotIn("::warning", ran.stdout, "no event said: no daily run")
        # (a daily run that makes the page and deploys nothing says so: the hive's own site stayed eleven days old, every run green)
        for event, variable, named, warned in (("schedule", "", True, True), ("schedule", "false", True, True), ("schedule", "true", True, False),
                                               ("schedule", "True", True, False), ("workflow_dispatch", "", True, False), ("schedule", "", False, False)):
            with self.subTest(event=event, variable=variable, named=named), tempfile.TemporaryDirectory() as folder:
                (Path(folder) / "tools/hive").mkdir(parents=True)
                (Path(folder) / "tools/hive/address").write_bytes(b"Bee-ruche/hive\n")
                ran = subprocess.run(["bash", "-e", "-c", run], cwd=folder, capture_output=True, text=True, timeout=60,
                                     env={"PATH": os.environ["PATH"], "REPOSITORY": "Bee-ruche/hive" if named else "someone/hive", "EVENT": event,
                                          "HOME_PAGES": variable, "GITHUB_OUTPUT": str(Path(folder) / "out")})
                self.assertEqual((ran.returncode, "::warning title=The home page is made and not published::" in ran.stdout), (0, warned), ran.stdout)
        self.assertEqual(body.count("github.ref == 'refs/heads/main'"), 2, "both jobs")
        for use in re.findall(r"uses: (\S+)", body):
            self.assertRegex(use, r"\Aactions/(checkout|upload-pages-artifact|deploy-pages)@[0-9a-f]{40}\Z")
        self.assertIn("actions/upload-pages-artifact@fc324d3547104276b827a68afc52ff2a11cc49c9 # v5.0.0\n", build)
        self.assertIn("actions/deploy-pages@368f82528645a54fb793d4d04e342629a3f51346 # v5.0.1\n", deploy)
        self.assertNotIn("secrets", body)
        self.assertEqual(re.findall(r"(?i).*token.*", body.replace("id-token: write", "")),
                         ["      - name: The page, from hive/projects.json and the listing's checks (the job's token for GitHub's API alone), held to "
                          "plain files", "          GITHUB_TOKEN: ${{ github.token }}"],
                         "the job's reading token, given to home.py alone, which sends it to GitHub's API alone")
        self.assertIn("persist-credentials: false", build)
        self.assertIn("        env:\n          GITHUB_TOKEN: ${{ github.token }}\n        run: |\n          python3 tools/hive/home.py --out site\n", build)


class TestTheStateReadFromGit(test_hive.Base):
    """listing.public_state reads a project's two public branches as « health » does (hive.read_public_state, no
    account), its feed from the same commit of hive-state, and how its runs come from the workflows of the published
    commit (hive.run_cadence): here from a repository of this machine."""

    publish_state = test_hive.TestTheHealthCommand.publish_state

    def test_the_settings_the_ledger_and_the_feed(self):
        self.alice.submit("toy-0002", path="src/b.c", content="int b;\n", model="claude-fable-5-2")
        self.assertEqual(self.one(self.w.run())["result"], "accepted")
        self.publish_state(self.w)
        with mock.patch.object(hive, "public_address", return_value=str(self.w.upstream)), \
                mock.patch.object(hive, "transport", return_value={"GIT_ALLOW_PROTOCOL": "file"}):
            self.assertEqual(listing.public_state("Bee-ruche/toy")[2], {"next_minutes": None, "schedule": False, "calls": False, "whole": True},
                             "no caller yet")
            # The example caller, as a project copies it onto its published branch: pinned, guarded on that branch.
            example = (ROOT / "examples/project/.github/workflows/hive.yml").read_text(encoding="utf-8")
            caller = self.w.published / ".github/workflows/hive.yml"
            caller.parent.mkdir(parents=True, exist_ok=True)
            caller.write_text(example.replace("0" * 40, "a" * 40).replace("refs/heads/main", f"refs/heads/{self.w.published_branch}"))
            for command in (("add", "-A"), ("commit", "--quiet", "-m", "the caller"),
                            ("push", "--quiet", "origin", f"HEAD:refs/heads/{self.w.published_branch}")):
                test_hive.leads_git(*command, cwd=self.w.published)
            read, feed, cadence = listing.public_state("Bee-ruche/toy")
            with mock.patch.object(hive, "STATE_BYTES", len(feed) - 1):
                self.assertIsNone(listing.public_state("Bee-ruche/toy")[1], "a feed past the state's bound is not read")
            # git that cannot list the workflows' folder: no workflow read, never « every one read and none calling ».
            real = hive.git_raw

            def unlisted(repo, *args, **options):
                if "ls-tree" in args and args[-1] == hive.WORKFLOWS_FOLDER + "/":
                    return mock.Mock(returncode=128, stdout=b"", stderr=b"fatal: not a tree object")
                return real(repo, *args, **options)
            with mock.patch.object(hive, "git_raw", side_effect=unlisted):
                self.assertEqual(listing.public_state("Bee-ruche/toy")[2], {"next_minutes": None, "schedule": False, "calls": False, "whole": False})
        self.assertEqual(cadence, {"next_minutes": 20, "schedule": True, "calls": True, "whole": True}, "read from the published commit, as its settings are")
        config, tasks, ledger = read[:3]
        self.assertEqual((config["repo"], config["judge"]["kind"], sorted(tasks)[:2]), ("Bee-ruche/toy", "common", ["toy-0001", "toy-0002"]))
        self.assertEqual([e["result"] for e in ledger.events if e.get("type") == "verdict"], ["accepted"])
        self.assertEqual(json.loads(feed)["generated_at"], test_hive.NOW)
        self.assertFalse(list(Path(tempfile.gettempdir()).glob("hive-listing-*")), "its store is removed")
        # And the checks read it so: the feed of the run, the project's numbers.
        project = Project(Path(self.tmp.name) / "unused")
        registry = Path(self.tmp.name) / "registry"
        (registry / "hive").mkdir(parents=True)
        (registry / listing.DELISTED_FILE).write_text('{"projects": []}')
        checker = listing.Listing(registry, hive.parse_iso(test_hive.NOW), project.fetch, lambda _: (read, feed, cadence))
        result = checker.check("Bee-ruche/toy")
        self.assertEqual(result["checks"][listing.CHECKS.index("alive")][1:], (True, "its feed says a run wrote it at 2026-11-12T12:00:00Z, "
                                                                                   "0.0 hours ago (24 at most)"))
        self.assertEqual(self.failed_names(result), [])

    @staticmethod
    def failed_names(result):
        return [name for name, passed, _ in result["checks"] if not passed]


if __name__ == "__main__":
    unittest.main()
