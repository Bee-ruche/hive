#!/usr/bin/env python3
"""Whether a project may be listed on the hive's home page (tools/hive/home.py): checks a program makes, from public
data alone. No person chooses what is listed; a person may only remove a listed project afterwards, on a report that
it breaks the published rules (docs/listing.md), by naming it in hive/delisted.json.

    python3 tools/hive/listing.py check <owner/name> [--registry <the hive's repository>]
    python3 tools/hive/listing.py check --all [--registry <the hive's repository>]

--all checks every project hive/projects.json names. For each project, one line per check, « PASS » or « FAIL », the
project and the check's name, then what was found; then one line « LISTED » or « NOT-LISTED ». The exit code is 0
only if every check of every project passed, 1 otherwise, 2 when the checks cannot be made (an argument, the hive's
own files). The command uses no account.

The checks (CHECKS), each on what anyone can read. What they read is what GitHub and the project's own public state
say: the project's architect writes that state, and the checks believe it as far as the hive's own reading does.

  repository  GitHub's API says the repository is public and not archived, under the very name it is listed by (a
              repository renamed or moved answers with a redirection, which is not followed: its name is changed in
              hive/projects.json by a pull request).
  license     its license, as GitHub's API names it (license.spdx_id), is one of LICENSES (approved by the OSI): a
              license GitHub does not recognise fails, whatever its text.
  owner       the account or organisation that owns it was created OWNER_DAYS_LEAST days ago at least (GitHub's API):
              a speed bump against a project made for the day, not a proof of anyone's identity. The hive's own
              organisation (HIVE_OWNERS, the owner of this repository) is not held to it: its projects are listed
              whatever its age.
  settings    its public state, as the hive's own « health » reads it (hive.read_public_state, then hive.health): its
              settings load with the hive's own loader on its published branch, its judge is of a kind the hive holds
              (hive.JUDGES), and its ledger and tasks can be read.
  alive       its feed says a run wrote it less than ALIVE_HOURS hours ago (feed.json's « generated_at », on its
              branch hive-state), and no line of its ledger is dated more than FEED_BEHIND after it. The record job of
              every run writes the feed, whether anything was dealt or not; the ledger gains a line only when something
              happens. Within a run, the apply job saves the ledger's lines, dated when it starts, before it writes the
              feed again (and a run that stops on a moved tip saves them and leaves the record job's feed to the next
              run): until then the feed is the record job's, older than those lines by at most the run's span.
  cadence     its runs come by themselves, so that a volunteer who asks is dealt within the wait of « One task now »
              rather than when a person starts a run: on its published branch, a job of its caller asks for the next
              run after each run (the hive's next.yml, as hive.run_cadence reads it: the doctor's line next-run, OK), or
              a run wrote its feed less than SCHEDULED_HOURS hours ago (whatever starts its runs: GitHub's schedule,
              which starts few of the runs it is asked for, docs/hosting.md, "GitHub starts it when it can", or
              another). A project is never dropped for a form this reader does not know: past those, it fails only
              where every workflow file was read and none calls the hive's run (hive.run_cadence's « calls », this
              hive's run: hive.HIVE_REPOSITORY's); a workflow that calls it in another form, or workflows past the
              reader's bounds, pass with a note. And it fails, whatever its feed and its calls of this hive's run say,
              where a workflow calls the run, the next run or the signal of another hive (hive.run_elsewhere): a project
              of another hive is listed on that hive's own page, not here. Read from the published commit the state's
              read fetched, as text, never run.
  warning     its README (GitHub's API), once what no reader is shown is taken out (HTML comments, CDATA sections,
              processing instructions, declarations: HIDDEN, each to the end of the file when left open), holds the
              entry line (ENTRY_LINE, with the project's name) as a whole line of its own (between line ends LF, CR LF
              or CR alone, with spaces and tabs alone around it), and the sentence « Before you paste this line »
              within BESIDE_CHARS characters of it (docs/architect.md, "A warning beside the line"). How the README
              renders is not checked.
  page        its public page answers: https://<owner, lower-cased>.github.io/<name>/ gives HTTP 200 itself (a
              redirection is not followed). What the page holds is not checked.
  needs       its settings' « needs » ask a volunteer to hold no particular file: no need of the kind « file » or
              « document » (docs/protocol.md, "What a worker's machine needs"), only programs a sandbox installs from
              the system's archive and resources (NEEDS_ALLOWED). Only the settings are read for this, never its tasks.
  delisted    it is not named in hive/delisted.json.

The state is read only when the repository, its license and its owner passed: it is the costly read. One project
never stops the others: whatever goes wrong while it is checked fails its checks, with a short reason, and the next is
checked. With a deadline (home.py gives one), a project not reached in time fails every check, « not checked in
time »; so does one whose own checks take longer than PROJECT_SECONDS, stopped where they are (within: on Linux, where
the home page is built). A project whose page or branches did not answer (no answer, or GitHub's failure: a status of 500 or more;
its branches unreachable or not fetched, hive.Unread) fails that check, and check() says it was not reached
(« unreached »): an outage of GitHub's, which home.py counts as a project not checked this time, not as one that
broke a rule.

What crosses the network goes through two functions, each replaced in the tests: fetch() for GitHub's API, a README
and a page (https alone, a total deadline per request, a bounded read, no redirection followed, and a token, when the
caller gives one, sent to GitHub's API alone), and public_state() for the project's two public branches (the hive's own
read_public_state, with no account, as « health » reads them, and how its runs come, read from the same published
commit). Nothing is written anywhere but a temporary folder, removed. Every value read is printed only through
hive.safe_text.

Standard library only.
"""

import argparse
import contextlib
import datetime as dt
import json
import os
import re
import signal
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hive  # noqa: E402  (read_public_state, health, the loader, safe_text: the hive's own reading of a project)

LICENSES = ("MIT", "Apache-2.0", "BSD-2-Clause", "BSD-3-Clause", "ISC", "MPL-2.0", "GPL-2.0", "GPL-3.0", "LGPL-2.1",
            "LGPL-3.0", "AGPL-3.0", "Unlicense")  # as GitHub's API spells them (license.spdx_id)
# What a project is told whose license file GitHub reads and cannot name (30 December 2026: two projects written by AI architects had
# NOASSERTION since their first day, for one line or paragraph after the license's text, on what it does not cover).
UNNAMED = (f"NOASSERTION: GitHub cannot name the license. Use one of {', '.join(LICENSES)}, its text alone in its file: what it does not "
           "cover, or another author's notice, goes in the README")
OWNER_DAYS_LEAST = 90
# (the hive's own organisation, the owner of this repository: its projects are listed whatever its age, the speed bump
# being for projects of others; the founder's word of 19 December 2026)
HIVE_OWNERS = (hive.HIVE_REPOSITORY.partition("/")[0],)
ALIVE_HOURS = 24
# How old the feed of a project where no job asks for the next run (next.yml) may be for its runs to be seen to come:
# about the wait of « One task now » (90 minutes), and a run's quiet span.
SCHEDULED_HOURS = 2
AHEAD = dt.timedelta(minutes=10)  # a feed dated further ahead than this is not believed
# How far a ledger line may be dated after the feed: a run's longest span, every job of .github/workflows/run.yml at
# its timeout one after the other (test_home.py holds it to that file). Within a run, the record job writes the feed,
# and the apply job, after the judging, saves lines dated when it starts before it writes the feed again.
FEED_BEHIND = dt.timedelta(hours=7)
UNREACHED = ("unreachable", "unfetched")  # the codes of hive.Unread that say its branches did not answer: no rule broken
WARNING_SENTENCE = "Before you paste this line"
# The entry line of docs/join.md ("One task now"), with the project's name: test_home.py holds it to that text.
ENTRY_LINE = ("Work for the hive on {repository} with me, one task now: take " + hive.HIVE_ADDRESS + " afresh into "
              "~/.hive/protocol and follow its docs/enter.md.")  # (the hive it takes: this hive's own address, hive.HIVE_ADDRESS)
# What a reader of the README is never shown: an HTML comment, a CDATA section, a processing instruction and a
# declaration; one left open hides the rest of the file.
HIDDEN = re.compile(r"<!--.*?(?:-->|\Z)|<!\[CDATA\[.*?(?:\]\]>|\Z)|<\?.*?(?:\?>|\Z)|<![^>]*(?:>|\Z)", re.S)
LINE_END = re.compile(r"(\r\n|\r|\n)")  # the only line ends: no other character (U+2028, a form feed) parts two lines
BESIDE_CHARS = 4000  # the warning in docs/architect.md is some 1,400 characters long
NEEDS_ALLOWED = ("program", "resources")  # the kinds of need a listed project may name: never a file or a document
DELISTED_FILE = "hive/delisted.json"
DELISTED_MOST = 1000
DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}\Z")
API = "https://api.github.com"
HTTP_SECONDS = 30  # what one request may take in all, from its start to the last byte read
HTTP_BYTES = 1 << 20  # what is read of an answer at most: an answer larger than this is not read
USER_AGENT = "bee-ruche-hive-listing"
# (GitHub's installation tokens, the Actions token among them, are stateless since 2026: about 520 characters)
TOKEN = re.compile(r"[A-Za-z0-9_.-]{1,4096}\Z")
UNANSWERED = (403, 429)  # GitHub's API says it will not answer now (its limit)
CHECKS = ("repository", "license", "owner", "settings", "alive", "cadence", "warning", "page", "needs", "delisted")
CHEAP = ("repository", "license", "owner")  # what must pass before the costly read of the state
DESCRIPTION_MOST = 1000  # what is kept of the API's description before home.py bounds it again
LATE = "not checked in time"
# What all the checks of one project may take together, its state's reading and counting included (within): a minute, so
# that a few slow projects do not use the whole build's time (home.py's BUILD_SECONDS), which ends the checks of those after.
PROJECT_SECONDS = 60
AGAIN_SECONDS = 5  # past that time, how long after each alarm the next one rings, while the checks have not ended


class Late(BaseException):
    """The checks of one project took longer than they may (within). Not an Exception: no reading on the way takes it
    for a failure of its own and goes on."""


@contextlib.contextmanager
def within(seconds):
    """Runs its block for `seconds` at most, where the system has an alarm and this is the program's main thread (Linux,
    where the home page is built): past them the block ends on Late wherever it stands, in a wait or in a count of
    Python's own. The alarm rings again every AGAIN_SECONDS until the block has ended: one that lands where Python
    prints an error and goes on (a finalizer) is followed by another. Anywhere else the block runs as it is, with no
    bound of this kind."""
    if not hasattr(signal, "setitimer") or threading.current_thread() is not threading.main_thread():
        yield
        return

    def late(*_):
        raise Late()
    before = signal.signal(signal.SIGALRM, late)
    signal.setitimer(signal.ITIMER_REAL, seconds, AGAIN_SECONDS)
    try:
        yield
    finally:
        while True:  # (an alarm that rings while the block ends is taken here: none is left ringing after it)
            try:
                signal.setitimer(signal.ITIMER_REAL, 0)
                signal.signal(signal.SIGALRM, signal.SIG_DFL if before is None else before)
                break
            except Late:
                pass


class _NoRedirection(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):  # (urllib then raises HTTPError with the 3xx status)
        return None


_OPENER = urllib.request.build_opener(_NoRedirection)


def fetch(url, accept="application/vnd.github+json", token=None):
    """(HTTP status, body) of one GET of an https address, with a generic User-Agent; (None, b"") when it was not
    answered whole within HTTP_SECONDS in all (or could not be reached). A redirection is not followed: its status is
    the answer. The body is read up to HTTP_BYTES and one byte more, so that a caller can tell it was larger. A token
    is sent to GitHub's API alone (API), and to nothing else: no README host, no page, no git."""
    if not url.startswith("https://"):
        raise ValueError("listing: https alone")
    headers = {"Accept": accept, "User-Agent": USER_AGENT}
    if token is not None:
        if not (url.startswith(API + "/") and isinstance(token, str) and TOKEN.match(token)):
            raise ValueError("listing: a token goes to GitHub's API alone")
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(url, headers=headers)
    answer = [None, b""]

    def ask():  # (in a thread of its own: the socket's timeout bounds each wait, the join bounds the whole)
        try:
            with _OPENER.open(request, timeout=HTTP_SECONDS) as response:  # noqa: S310 (https alone, checked above)
                body = response.read(HTTP_BYTES + 1)
                answer[:] = [response.status, body]
        except urllib.error.HTTPError as error:
            error.close()
            answer[:] = [error.code, b""]
        except Exception:  # noqa: BLE001 (a timeout, a TLS failure, a malformed answer: no answer)
            answer[:] = [None, b""]

    asking = threading.Thread(target=ask, daemon=True)
    asking.start()
    asking.join(HTTP_SECONDS)
    return (None, b"") if asking.is_alive() else (answer[0], answer[1])


def public_state(repository):
    """What « health » reads of a project, read as it reads it (hive.read_public_state, in a temporary folder, with
    no account: hive.anonymous), the bytes of feed.json on the same commit of its branch hive-state (None when it
    holds none or it cannot be read), and how its runs come, from the workflow files of the published commit read
    there (hive.run_cadence; None when they cannot be read): (the tuple read_public_state gives, feed, cadence). Raises
    hive.Unread, or anything else that went wrong; this process's environment is put back as it was whatever happens."""
    saved = dict(os.environ)
    try:
        with tempfile.TemporaryDirectory(prefix="hive-listing-") as scratch:
            (Path(scratch) / "home").mkdir()
            hive.anonymous(Path(scratch) / "home")
            folder = Path(scratch) / "store"
            read = hive.read_public_state(repository, folder)
            try:
                feed = hive.blob_at(folder, read[4], "feed.json", most=hive.STATE_BYTES)
            except hive.HiveError:
                feed = None
            try:  # (in the store, which goes with the folder: read now)
                # Whether git lists the workflows' folder at all: where it cannot, workflow_files gives no file and none
                # unread, which is no workflow read, not every one read and none calling the run.
                listed = hive.git_raw(folder, "--literal-pathspecs", "ls-tree", "-z", hive.need_sha(read[3]), "--", hive.WORKFLOWS_FOLDER + "/")
                files, unread = hive.workflow_files(folder, read[3])
                cadence = hive.run_cadence(files, read[0]["published"])
                cadence = None if cadence is None else {**cadence, "whole": listed.returncode == 0 and not unread}  # (every file read, or not)
                elsewhere = hive.run_elsewhere(files)  # (the other hives whose run a workflow calls: named only when there are some)
                cadence = {**cadence, "elsewhere": elsewhere} if cadence is not None and elsewhere else cadence
            except hive.HiveError:
                cadence = None
    finally:
        os.environ.clear()
        os.environ.update(saved)
    return read, feed, cadence


def read_delisted(registry):
    """{owner/name in lower case: its entry} of hive/delisted.json, the projects a person removed from the listing on
    a report (docs/listing.md). The hive's own file: one that is not as it should be stops the checks (HiveError)."""
    path = Path(registry) / DELISTED_FILE
    try:
        with open(path, "rb") as f:
            data = json.loads(f.read(hive.SETTINGS_BYTES).decode("utf-8"))
    except (OSError, ValueError, RecursionError):
        raise hive.HiveError(f"{DELISTED_FILE}: cannot be read: no listing is decided") from None
    entries = data.get("projects") if isinstance(data, dict) else None
    if not (isinstance(entries, list) and len(entries) <= DELISTED_MOST
            and all(isinstance(e, dict) and set(e) == {"repository", "date", "rule"}
                    and isinstance(e["repository"], str) and hive.REPO_NAME.match(e["repository"])
                    and isinstance(e["date"], str) and DATE.match(e["date"])
                    and isinstance(e["rule"], str) and 0 < len(e["rule"]) <= 200 for e in entries)):
        raise hive.HiveError(f"{DELISTED_FILE}: « projects »: a list of {{repository: owner/name, date: YYYY-MM-DD, rule}}: "
                             "no listing is decided")
    return {e["repository"].lower(): e for e in entries}


def pages_address(repository):
    """The address GitHub Pages serves a project's site at: https://<owner, lower-cased>.github.io/<name>/ (the
    owner's own site, https://<owner>.github.io/, for a repository named <owner>.github.io)."""
    owner, name = repository.split("/")
    host = f"{owner.lower()}.github.io"
    return f"https://{host}/" if name.lower() == host else f"https://{host}/{name}/"


def json_of(body, most=HTTP_BYTES):
    if len(body) > most:
        return None
    try:
        return json.loads(body.decode("utf-8"))
    except (ValueError, RecursionError):
        return None


def instant_of(value):
    if not hive.stamp(value):
        return None
    try:
        return hive.parse_iso(value)
    except ValueError:
        return None


def written_of(feed):
    """The instant a project's feed (its bytes, as public_state gives them, or None) says a run wrote it, or None."""
    data = json_of(feed, hive.STATE_BYTES) if isinstance(feed, bytes) else None  # (the state's own bound: public_state)
    return instant_of(data.get("generated_at")) if isinstance(data, dict) else None


def said(value, limit=80):
    return hive.safe_text(value, limit)


class Listing:
    """The checks of one project at a time (check), at one instant. `fetcher` and `reader` replace the two ways out
    to the network (fetch, public_state). `token`, when given, goes with the questions to GitHub's API alone.
    `deadline`, in seconds from now by `clock`, after which a project not yet begun is not checked; one begun is
    stopped after PROJECT_SECONDS of its own (within), and reads as not checked in time too. `answered` and
    `unanswered` count the questions GitHub's API answered and did not (no answer, its limit, its failure), for
    home.py; `unreached`, the project's page and branches that did not answer (no answer, or GitHub's failure), apart
    from them: they are no question to GitHub's API."""

    def __init__(self, registry, instant=None, fetcher=None, reader=None, token=None, deadline=None, clock=time.monotonic):
        self.registry, self.instant = Path(registry), instant or hive.now()
        self.fetch, self.read_state, self.token, self.clock = fetcher or fetch, reader or public_state, token, clock
        self.deadline = None if deadline is None else clock() + deadline
        self.delisted = read_delisted(registry)
        self.answered = self.unanswered = self.unreached = 0

    def api(self, path, accept="application/vnd.github+json"):
        url = f"{API}/{path}"
        status, body = self.fetch(url, accept, token=self.token) if self.token is not None else self.fetch(url, accept)
        if status is None or status in UNANSWERED or status >= 500:
            self.unanswered += 1
        else:
            self.answered += 1
        return status, body

    def check(self, repository):
        """{"repository", "checks": [(name, passed, what was found)] in the order of CHECKS, "listed", "card",
        "unanswered" (the questions of this project GitHub's API did not answer), "unreached" (its page and branches
        that did not answer), "late", "crashed" (its checks stopped on an error)}: the card holds what home.py
        shows of a listed project (what its state says, its kind of judge, the API's description, its addresses),
        None for a project not listed. Nothing that goes wrong while a project is checked goes further than its own
        checks."""
        if self.deadline is not None and self.clock() > self.deadline:
            return {**failed_all(repository, LATE), "unanswered": 0, "unreached": 0, "late": True, "crashed": False}
        before, unreached, environment = self.unanswered, self.unreached, dict(os.environ)
        try:
            with within(PROJECT_SECONDS):
                result, crashed = self.checked(repository), False
        except Late:  # (stopped in the middle of a reading, which may have held the environment of a reader with no account)
            os.environ.clear()
            os.environ.update(environment)
            return {**failed_all(repository, LATE), "unanswered": self.unanswered - before, "unreached": self.unreached - unreached,
                    "late": True, "crashed": False}
        except Exception as error:  # noqa: BLE001 (one project never stops the others)
            result, crashed = failed_all(repository, f"the checks stopped on an error ({type(error).__name__})"), True
        return {**result, "unanswered": self.unanswered - before, "unreached": self.unreached - unreached, "late": False, "crashed": crashed}

    def checked(self, repository):
        results, card = {}, {"repository": repository, "page": pages_address(repository), "url": f"https://github.com/{repository}"}
        owner, _ = repository.split("/")

        status, body = self.api(f"repos/{repository}")
        data = json_of(body) if status == 200 else None
        if status == 200 and isinstance(data, dict):
            if not (isinstance(data.get("full_name"), str) and data["full_name"].lower() == repository.lower()):
                results["repository"] = (False, "GitHub's answer names another repository")
            elif data.get("private") is not False:
                results["repository"] = (False, "private")
            elif data.get("archived") is not False:
                results["repository"] = (False, "archived")
            else:
                results["repository"] = (True, "public, not archived")
            spdx = (data.get("license") or {}).get("spdx_id") if isinstance(data.get("license") or {}, dict) else None
            if isinstance(spdx, str) and spdx in LICENSES:
                results["license"] = (True, spdx)
            elif isinstance(spdx, str):
                results["license"] = (False, UNNAMED if spdx == "NOASSERTION" else f"{said(spdx, 40)}: not one of {', '.join(LICENSES)}")
            else:
                results["license"] = (False, "no license GitHub names")
            description = data.get("description")
            card["description"] = description[:DESCRIPTION_MOST] if isinstance(description, str) else ""
        else:
            why = ("moved or renamed (a redirection, not followed)" if status in (301, 302, 307, 308)
                   else "absent, or not public (404)" if status == 404
                   else "GitHub's API did not answer" if status is None else f"GitHub's API answered {status}")
            results["repository"] = results["license"] = (False, why)

        status, body = self.api(f"users/{owner}")
        data = json_of(body) if status == 200 else None
        created = instant_of(data.get("created_at")) if isinstance(data, dict) else None
        if owner.lower() in {name.lower() for name in HIVE_OWNERS}:
            results["owner"] = (True, f"the hive's own organisation ({owner}): listed whatever its age")
        elif created is None:
            results["owner"] = (False, "its creation date could not be read" + ("" if status == 200 else f" ({status or 'no answer'})"))
        else:
            days = (self.instant - created).days
            results["owner"] = (days >= OWNER_DAYS_LEAST, f"created {hive.iso(created)[:10]}, {days} days ago ({OWNER_DAYS_LEAST} at least)")

        if all(results[name][0] for name in CHEAP):
            state = self.state_of(repository, results, card)
        else:
            state = None
            results["settings"] = results["alive"] = results["cadence"] = (False, "not read: the repository, its license or its owner failed")

        status, body = self.api(f"repos/{repository}/readme", "application/vnd.github.raw")
        if status == 200 and len(body) <= HTTP_BYTES:
            results["warning"] = self.warning(repository, body.decode("utf-8", errors="replace"))
        else:
            results["warning"] = (False, "no README could be read" + (f" ({status or 'no answer'})" if status != 200 else " (too large)"))

        status, _ = self.fetch(card["page"], "text/html")
        results["page"] = (status == 200, f"{card['page']} answered {status or 'nothing'}")
        if status is None or status >= 500:  # (GitHub's pages did not answer: no rule of the project's is broken)
            self.unreached += 1

        if state is not None:
            kinds = [need["kind"] for need in state["config"].get("needs", ())]
            refused = sorted({kind for kind in kinds if kind not in NEEDS_ALLOWED})
            results["needs"] = ((False, f"names a need of the kind {', '.join(refused)}: a volunteer would have to hold a particular file")
                                if refused else (True, f"{len(kinds)} need(s), none a file or a document"))
        else:
            results["needs"] = (False, "its settings could not be read")

        removed = self.delisted.get(repository.lower())
        results["delisted"] = ((False, f"removed on {removed['date']} under {said(removed['rule'])}") if removed
                               else (True, f"not named in {DELISTED_FILE}"))

        checks = [(name, *results[name]) for name in CHECKS]
        listed = all(passed for _, passed, _ in checks)
        return {"repository": repository, "checks": checks, "listed": listed, "card": card if listed else None}

    def state_of(self, repository, results, card):
        """The checks « settings », « alive » and « cadence », from the project's public state; the card's figures, as
        that state says them. Returns {"config"} when the settings loaded, else None. Whatever goes wrong while the state
        is read fails these three checks, and while it is counted the first two. A reader that gives no cadence (two
        values, not three) reads as one cut short: how the runs come is not known, which « cadence » holds against no
        project."""
        try:
            read, feed, *more = self.read_state(repository)
        except hive.Unread as error:
            if error.because in UNREACHED:  # (its branches did not answer: git's or GitHub's outage, no rule broken)
                self.unreached += 1
            results["settings"] = (False, f"its public state could not be read ({error.because})")
            results["alive"] = results["cadence"] = (False, "its public state could not be read")
            return None
        except Exception as error:  # noqa: BLE001 (a git that failed, a folder that could not be made, anything)
            results["settings"] = results["alive"] = results["cadence"] = (False, f"its public state could not be read ({type(error).__name__})")
            return None
        results["cadence"] = self.cadence(more[0] if more else None, written_of(feed))
        try:
            return self.counted(repository, read, feed, results, card)
        except Exception as error:  # noqa: BLE001 (a state the hive's own counting could not take)
            results["settings"] = results["alive"] = (False, f"its public state could not be counted ({type(error).__name__})")
            for key in ("kind", "open", "done", "members", "last", "takes"):
                card.pop(key, None)
            return None

    def counted(self, repository, read, feed, results, card):
        config, ledger = read[0], read[2]
        kind = (config.get("judge") or {}).get("kind")
        health = hive.health([repository], lambda _: read, self.instant)
        if health["unread"]:
            results["settings"] = (False, f"the hive's health cannot read it ({health['unread'][0]['because']})")
        elif kind not in hive.JUDGES:
            results["settings"] = (False, "its judge is of no kind the hive holds")
        else:
            results["settings"] = (True, f"they load; its judge is of the kind {kind}")
            summary = health["projects"][0]
            accepted = [e for e in ledger.events if isinstance(e, dict) and e.get("type") == "verdict" and e.get("result") == "accepted"]
            instants = [i for i in (instant_of(e.get("at")) for e in accepted) if i is not None and i <= self.instant]
            # (« open »: the tasks left to do, open or dealt, as the project's page's « Left to do »; the home says so. « takes »:
            # the least age in days of the accounts it takes, when it takes any account; None when it takes those it names alone)
            members = config["members"]
            card.update(kind=kind, open=summary["tasks"]["open"] + summary["tasks"]["dealt"], done=summary["tasks"]["done"],
                        members=len({e.get("member_id") for e in accepted if type(e.get("member_id")) is int}),
                        last=hive.iso(max(instants)) if instants else None,
                        takes=members["min_account_age_days"] if members["only"] is None else None)
        written = written_of(feed)
        lines = [i for i in (instant_of(e.get("at")) for e in ledger.events if isinstance(e, dict)) if i is not None]
        newest = max(lines) if lines else None
        if written is None:
            results["alive"] = (False, "no feed with the instant of a run on its branch hive-state")
        elif written > self.instant + AHEAD:
            results["alive"] = (False, f"its feed is dated {hive.iso(written)}, ahead of now")
        elif newest is not None and newest > written + FEED_BEHIND:
            results["alive"] = (False, f"its feed ({hive.iso(written)}) is older than the newest line of its ledger ({hive.iso(newest)}) "
                                       f"by more than a run's span ({FEED_BEHIND.total_seconds() / 3600:g} hours)")
        else:
            hours = (self.instant - written).total_seconds() / 3600
            results["alive"] = (hours <= ALIVE_HOURS, f"its feed says a run wrote it at {hive.iso(written)}, {max(hours, 0):.1f} hours ago "
                                                      f"({ALIVE_HOURS} at most)")
        return {"config": config} if results["settings"][0] else None

    def cadence(self, cadence, written):
        """The check « cadence », from how the project's runs come (hive.run_cadence on its published commit, with
        « whole »: every workflow file read; or None where it was not read, or the reader's bounds cut it short) and the
        instant its feed says a run wrote it (or None): (passed, what was found). A project is never dropped for a form
        this reader does not know: it fails only where every workflow was read, none calls the hive's run, and no run
        wrote its feed within SCHEDULED_HOURS. And it fails, whatever its feed and its calls of this hive's run say, where
        a workflow calls the run, the next run or the signal of another hive, in a form this reader knows (« elsewhere »,
        hive.run_elsewhere): a project of another hive is listed on that hive's own page, and one that calls two hives
        on neither's."""
        if isinstance(cadence, dict) and cadence.get("elsewhere"):
            return False, (f"a workflow of its published branch calls a workflow of another hive ({', '.join(cadence['elsewhere'][:3])}), "
                           f"not this hive's ({hive.HIVE_REPOSITORY}) alone: a project is listed on the page of the one hive it runs on")
        aged = written is not None and written <= self.instant + AHEAD
        hours = max((self.instant - written).total_seconds() / 3600, 0) if aged else None
        fresh = aged and self.instant - written <= dt.timedelta(hours=SCHEDULED_HOURS)
        minutes = cadence.get("next_minutes") if isinstance(cadence, dict) else None
        if type(minutes) is int:
            return True, f"each run asks for the next one, every {minutes} minutes (next.yml)"
        if fresh:
            return True, (f"a run wrote its feed {hours:.1f} hours ago ({SCHEDULED_HOURS} at most)"
                          + ("; a schedule starts its run" if isinstance(cadence, dict) and cadence.get("schedule") else ""))
        age = f"its feed is {hours:.1f} hours old" if hours is not None else "its feed names no instant of a run to believe"
        if not isinstance(cadence, dict) or not cadence.get("whole", True):
            return True, f"its workflows could not be read whole, past this reader's bounds, and {age}: not held against it"
        if cadence.get("calls"):
            return True, (f"a workflow calls the hive's run, in no form this reader takes for runs that come by themselves (next.yml), "
                          f"and {age}: not held against it")
        return False, f"no workflow of its published branch calls the hive's run, and {age} ({SCHEDULED_HOURS} hours at most)"

    @staticmethod
    def warning(repository, text):
        """Whether a README, what no reader is shown taken out (HIDDEN), holds the entry line as a whole line (between
        two of LINE_END, with spaces and tabs alone around it) and the warning's sentence beside it: (passed, what was
        found)."""
        text, entry = HIDDEN.sub("", text), ENTRY_LINE.format(repository=repository)
        sentence = [m.start() for m in re.finditer(re.escape(WARNING_SENTENCE), text)]
        line, position = [], 0
        for each in LINE_END.split(text):  # (the line ends themselves come back as pieces of their own)
            if each.strip(" \t") == entry:
                line.append(position)
            position += len(each)
        if not sentence:
            return False, f"no « {WARNING_SENTENCE} » (HTML comments and the like left out)"
        if not line:
            return False, f"the entry line for {repository} is not a whole line of it (HTML comments and the like left out)"
        apart, j = None, 0  # (both lists in order: one walk, however many times a README repeats either)
        for a in sentence:
            while j + 1 < len(line) and line[j + 1] <= a:
                j += 1
            for b in line[j:j + 2]:
                apart = abs(a - b) if apart is None else min(apart, abs(a - b))
        return apart <= BESIDE_CHARS, f"the warning and the entry line, {apart} characters apart ({BESIDE_CHARS} at most)"


def failed_all(repository, why):
    return {"repository": repository, "checks": [(name, False, why) for name in CHECKS], "listed": False, "card": None}


def lines_of(result):
    """What `check` prints of one project: a line per check, then LISTED or NOT-LISTED."""
    repository = result["repository"]
    printed = [f"{'PASS' if passed else 'FAIL'} {repository} {name}: {said(found, 300)}" for name, passed, found in result["checks"]]
    failed = sum(1 for _, passed, _ in result["checks"] if not passed)
    printed.append(f"LISTED {repository}" if result["listed"] else f"NOT-LISTED {repository} ({failed} of {len(CHECKS)} checks failed)")
    return printed


def main(argv=None):
    parser = argparse.ArgumentParser(description="Whether projects may be listed on the hive's home page (from public data, no account).")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("check", help="check one project, or every project hive/projects.json names")
    p.add_argument("repository", nargs="?", help="owner/name")
    p.add_argument("--all", action="store_true", help="every project hive/projects.json names")
    p.add_argument("--registry", default=str(Path(__file__).resolve().parents[2]), help="the hive's repository (default: this one)")
    args = parser.parse_args(argv)
    if args.all == (args.repository is not None):
        parser.error("check: a repository (owner/name), or --all")
    try:
        if args.all:
            projects = hive.read_projects(args.registry)
        elif hive.REPO_NAME.match(args.repository):
            projects = [args.repository]
        else:
            parser.error("check: a repository as owner/name")
        listing = Listing(args.registry)
    except hive.HiveError as error:
        print(f"listing: {said(error, 300)}", file=sys.stderr)
        return 2
    every = True
    for repository in projects:
        result = listing.check(repository)
        every = every and result["listed"]
        print("\n".join(lines_of(result)), flush=True)
    return 0 if every else 1


if __name__ == "__main__":
    sys.exit(main())
