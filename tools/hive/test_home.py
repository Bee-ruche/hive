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
import sys
import tempfile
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
WARNED = ("# toy\n\n> **Before you paste this line:** it asks your AI assistant to work one task of `Bee-ruche/toy`...\n\n"
          "```text\nWork for the hive on Bee-ruche/toy with me, one task now: take https://github.com/Bee-ruche/hive afresh\n```\n")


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
        return (config, tasks, hive.Ledger(state), "a" * 40, "b" * 40, None, None, None), feed

    def fetch(self, url, accept="application/vnd.github+json"):
        self.asked = getattr(self, "asked", []) + [(url, accept)]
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
        cases = [
            ("private", {repo: (200, {**good, "private": True})}, None, ["repository"]),
            ("archived", {repo: (200, {**good, "archived": True})}, None, ["repository"]),
            ("private, said otherwise than false", {repo: (200, {**good, "private": None})}, None, ["repository"]),
            ("renamed: GitHub names another", {repo: (200, {**good, "full_name": "Bee-ruche/other"})}, None, ["repository"]),
            ("unlicensed", {repo: (200, {**good, "license": None})}, None, ["license"]),
            ("a license GitHub cannot name", {repo: (200, {**good, "license": {"spdx_id": "NOASSERTION"}})}, None, ["license"]),
            ("a license not approved", {repo: (200, {**good, "license": {"spdx_id": "WTFPL"}})}, None, ["license"]),
            ("an owner 89 days old", {user: (200, {"created_at": "2026-09-04T00:00:00Z"})}, None, ["owner"]),
            ("an owner whose age cannot be read", {user: (200, {"created_at": "yesterday"})}, None, ["owner"]),
            ("a README without the warning", {readme: (200, "Work for the hive on Bee-ruche/toy with me")}, None, ["warning"]),
            ("a README without the line", {readme: (200, "Before you paste this line: careful")}, None, ["warning"]),
            ("the line for another project", {readme: (200, WARNED.replace("Bee-ruche/toy with", "Bee-ruche/toy2 with"))}, None, ["warning"]),
            ("the warning far from the line", {readme: (200, "Before you paste this line" + "x" * 5000 + "Work for the hive on Bee-ruche/toy ")},
             None, ["warning"]),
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
            ("settings that do not load", {}, lambda p: setattr(p, "unread", "settings"), ["settings", "alive", "needs"]),
            ("a state that cannot be reached", {}, lambda p: setattr(p, "unread", "unreachable"), ["settings", "alive", "needs"]),
            ("a ledger health cannot read", {}, lambda p: p.lines.append({"type": "deal", "task": "toy-0001"}), ["settings", "needs"]),
            ("absent or private", {repo: (404, b"")}, None, ["repository", "license"]),
            ("moved", {repo: (301, b"")}, None, ["repository", "license"]),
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
                self.assertEqual(listing.lines_of(result)[-1], f"NOT-LISTED Bee-ruche/toy ({len(failing)} of {len(listing.CHECKS)} checks failed)")

    def test_programs_and_resources_a_sandbox_provides_pass(self):
        self.p.raw["needs"] = [{"kind": "program", "name": "gcc", "package": "gcc"},
                               {"kind": "resources", "processors": 2, "memory_mb": 2048, "disk_mb": 1024, "architectures": ["x86_64"]}]
        result = self.check()
        self.assertEqual(self.failed(result), [])
        self.assertIn("2 need(s), none a file or a document", dict((n, f) for n, _, f in result["checks"])["needs"])

    def test_a_feed_larger_than_an_api_answer_is_read_under_the_states_own_bound(self):
        self.p.feed = {"generated_at": "2026-12-02T11:00:00Z", "tasks": ["x" * 1000] * 2000}
        self.assertGreater(len(json.dumps(self.p.feed)), listing.HTTP_BYTES)
        self.assertEqual(self.failed(self.check()), [])

    def test_the_warning_beside_the_line_in_one_walk_and_the_nearest_pair(self):
        repeated = ("Before you paste this line" + "y" * 100 + "\n") * 20000 + "z" * 3000 + "Work for the hive on Bee-ruche/toy x\n"
        started = dt.datetime.now()
        self.assertEqual(listing.Listing.warning(REPO, repeated), (True, "the warning and the entry line, 3127 characters apart (4000 at most)"))
        self.assertLess((dt.datetime.now() - started).total_seconds(), 5, "a README that repeats both takes no square of their counts")
        lines = "Work for the hive on Bee-ruche/toy a\n" * 20000
        self.assertEqual(listing.Listing.warning(REPO, lines + "Before you paste this line" + lines)[1],
                         "the warning and the entry line, 26 characters apart (4000 at most)")
        for text, apart in (("Work for the hive on Bee-ruche/toy" + "x" * 10 + "Before you paste this line" + "x" * 3 + "Work for the hive on Bee-ruche/toy", 29),
                            ("Before you paste this line" + "Work for the hive on Bee-ruche/toy " * 3, 26)):
            self.assertEqual(listing.Listing.warning(REPO, text)[1], f"the warning and the entry line, {apart} characters apart (4000 at most)")

    def test_an_owner_ninety_days_old_passes(self):
        self.p.answers[f"{API}/users/Bee-ruche"] = (200, {"created_at": "2026-09-03T12:00:00Z"})
        self.assertEqual(self.failed(self.check()), [])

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
        checker.check(REPO)
        self.assertEqual(checker.unanswered, 0, "the project's page is the project's: not GitHub's API")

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
        self.assertIn("<p>A toy project</p>", text)
        self.assertIn('<dt>Tasks</dt><dd>2 open, 2 done</dd>', text)
        self.assertIn('<dt>Members</dt><dd>2 (accounts with accepted work)</dd>', text)
        self.assertIn('<dt>Last acceptance</dt><dd>2026-12-01</dd>', text)
        self.assertIn('<a href="https://github.com/Bee-ruche/hive/blob/main/docs/common-judge.md">common</a>', text)
        self.assertIn('<a href="https://bee-ruche.github.io/toy/">The project\x27s page</a>', text)
        for _, line in home.ENTRY_LINES:
            self.assertIn(f'>{line.format(repository=REPO)}</code></pre><button type="button" data-copy=', text)
        self.assertIn("<strong>Before you paste this line:</strong> it asks your AI assistant to work one task of Bee-ruche/toy for", text)
        for _, path in home.LINKS:
            self.assertIn(f'href="https://github.com/Bee-ruche/hive/blob/main/{path}"', text)
        self.assertIn("1 of the 1 projects that asked to be listed pass the checks today.", text)

    def test_the_banner_while_not_open(self):
        self.assertTrue(home.NOT_OPEN_YET, "on until the first opening")
        self.assertIn(f'<p class="banner">{home.BANNER}</p>', self.build()[1])
        self.assertNotIn("banner", self.build(not_open=False)[1].split("</style>")[1])
        self.assertEqual(home.BANNER, "Not open yet: the first opening will be by invitation.")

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
        self.assertIn("<p>No project is listed yet.</p>", text)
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
        self.assertIn("<p>" + "x" * (home.DESCRIPTION_CHARS - 1) + "…</p>", self.build()[1])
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
        self.assertIn("<dd>unknown</dd>", text)
        self.assertIn("<dd>0 open, 0 done</dd>", text)
        self.assertIn("<dd>none yet</dd>", text)

    def test_the_page_loads_nothing_and_its_one_script_is_allowed_by_its_hash(self):
        text = self.build()[1]
        found = TheLinks()
        found.feed(text)
        self.assertEqual(found.sources, [], "no source, no inline style attribute")
        self.assertEqual(found.scripts, 1)
        self.assertTrue(all(link.startswith("https://") for link in found.links), found.links)
        self.assertEqual({link.split("/")[2] for link in found.links}, {"github.com", "bee-ruche.github.io"})
        script = re.search(r"<script>(.*?)</script>", text, re.S).group(1)
        self.assertEqual(script, home.SCRIPT)
        import base64
        import hashlib
        digest = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
        self.assertIn(f"script-src 'sha256-{digest}'", html.unescape(text))
        self.assertIn("default-src 'none'", html.unescape(text))
        self.assertNotRegex(text, r"(?i)@import|url\(|<link|<iframe|<img|fonts\.g")

    def test_no_page_when_github_does_not_answer(self):
        self.p.answers[f"{API}/repos/{REPO}"] = (403, b"")
        code, text, said = self.build()
        self.assertEqual((code, text), (1, None))
        self.assertEqual(said[-1], "home: GitHub's API did not answer 1 question(s): no page is written")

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
        self.assertTrue(home.ENTRY_LINES[0][1].startswith(listing.LINE_START + "{repository} "))


class TestTheHomeWorkflow(unittest.TestCase):
    """.github/workflows/home.yml: builds the page with no token on a schedule and by hand, in the hive's own
    repository alone; only its deploy job may deploy to GitHub Pages, with the official actions pinned by commit."""

    def test_least_privilege_and_pinned_actions(self):
        text = (ROOT / ".github/workflows/home.yml").read_text(encoding="utf-8")
        body = re.sub(r"(?m)^\s*#.*$\n?", "", text)
        self.assertIn("\npermissions: {}\n", body)
        self.assertIn("  schedule:\n", body)
        self.assertIn("  workflow_dispatch:\n", body)
        build, deploy = body.split("\n  deploy:\n")
        self.assertIn("    permissions:\n      contents: read\n    steps:", build)
        self.assertIn("    permissions:\n      pages: write\n      id-token: write\n", deploy)
        self.assertNotIn("pages:", build.split("jobs:")[1])
        self.assertNotIn("id-token", build)
        self.assertEqual(body.count("github.repository == 'Bee-ruche/hive'"), 2)
        for use in re.findall(r"uses: (\S+)", body):
            self.assertRegex(use, r"\Aactions/(checkout|upload-pages-artifact|deploy-pages)@[0-9a-f]{40}\Z")
        self.assertIn("actions/upload-pages-artifact@", build)
        self.assertIn("actions/deploy-pages@", deploy)
        self.assertNotIn("secrets", body)
        self.assertNotIn("token", body.lower().replace("id-token", ""))
        self.assertIn("persist-credentials: false", build)
        self.assertIn("python3 tools/hive/home.py --out site", build)


class TestTheStateReadFromGit(test_hive.Base):
    """listing.public_state reads a project's two public branches as « health » does (hive.read_public_state, no
    account), and its feed from the same commit of hive-state: here from a repository of this machine."""

    publish_state = test_hive.TestTheHealthCommand.publish_state

    def test_the_settings_the_ledger_and_the_feed(self):
        self.alice.submit("toy-0002", path="src/b.c", content="int b;\n", model="claude-fable-5-2")
        self.assertEqual(self.one(self.w.run())["result"], "accepted")
        self.publish_state(self.w)
        with mock.patch.object(hive, "public_address", return_value=str(self.w.upstream)), \
                mock.patch.object(hive, "transport", return_value={"GIT_ALLOW_PROTOCOL": "file"}):
            read, feed = listing.public_state("Bee-ruche/toy")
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
        checker = listing.Listing(registry, hive.parse_iso(test_hive.NOW), project.fetch, lambda _: (read, feed))
        result = checker.check("Bee-ruche/toy")
        self.assertEqual(result["checks"][listing.CHECKS.index("alive")][1:], (True, "a run wrote its feed at 2026-11-12T12:00:00Z, 0.0 hours ago "
                                                                                   "(24 at most)"))
        self.assertEqual(self.failed_names(result), [])

    @staticmethod
    def failed_names(result):
        return [name for name, passed, _ in result["checks"] if not passed]


if __name__ == "__main__":
    unittest.main()
