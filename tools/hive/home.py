#!/usr/bin/env python3
"""The hive's own home page: what the hive is, and the projects that pass the listing (tools/hive/listing.py).

    python3 tools/hive/home.py --out <folder> [--registry <the hive's repository>]

It checks every project hive/projects.json names, as `listing.py check --all` does (and prints the same lines), and
writes one file, <folder>/index.html: the public title and two doors (put a project in the hive, or work for one);
whose it all is, and what ties a project to this hive; how it works; then, after what a volunteer lends and whose risk it
is, a card for each project that passes every check, and none for the others: the hive's own first, with what the hive
says of them (hive/showcase.json), then everyone else's in an order worked out by rule (ranked). On each card, its entry
lines are folded under « Take a task », the warning before them, the Docker way first. Below the cards, "Start your own
project": the five steps of docs/architect.md for a person who is no developer, with the progress page's own times and no
percentage, and the line to give one's AI, docs/architect.md's own; then questions before one starts, answered by the
hive's own texts. No person chooses what is listed, nor the order of other people's projects; a person may only remove a
listed project afterwards, on a report under docs/listing.md (hive/delisted.json).

One project never stops the page: whatever goes wrong while a project is checked fails that project's checks, and
the build goes on, within BUILD_SECONDS in all (a project not reached by then is « not checked in time »). When
GitHub's API does not answer some questions (an outage, its limit), the page is made from the projects that were
answered, and says how many could not be checked this time (a project whose checks stopped on an error counts among
them, and so does one whose page or branches did not answer: no answer, or GitHub's failure); only when GitHub's
API answered nothing at all (or every project stopped before its first question) does it write nothing and exit 1,
and the site stays as it was. The token in GITHUB_TOKEN, when there is one (the workflow's
own, which reads), goes with the questions to GitHub's API alone (listing.fetch): never to a project's page, nor to git.

Trust: projects are strangers. Of a project, the page shows the figures its own public state says (its architect
writes that state; the hive does not count them again from anything else), its
kind of judge (a word of the hive's own, hive.JUDGES), its name as hive/projects.json writes it (which the hive's
own pattern holds) and the one-line description GitHub's API gives, bounded and stripped of control characters, after
« The project says: » (SAYS: its words, not the hive's); nothing else of its files. Every text goes through
html.escape, links are made from the listed name alone, and the page loads nothing: its one script (the copy
buttons) is inline and allowed by its hash in the page's Content-Security-Policy, with no external script, font,
image or tracker.

Standard library only.
"""

import argparse
import base64
import hashlib
import html
import json
import os
import re
import sys
import time
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hive  # noqa: E402
import listing  # noqa: E402
import page  # noqa: E402  (plain: a line of text made fit to show)

NOT_OPEN_YET = True  # the banner (each project decides whom it takes), until the founder says otherwise
BANNER = ("Each project decides whom it takes: any GitHub account old enough, or only the people it invites. Each card says it.")
HIVE = hive.HIVE_ADDRESS  # this hive's own address (tools/hive/address): the page's links and lines name it
DOCS = hive.HIVE_DOCS
LINKS = (("How to take part", "docs/join.md"),
         ("The listing's rules, and how to report a project", "docs/listing.md"),
         ("Privacy", "PRIVACY.md"),
         ("Contributing", "CONTRIBUTING.md"),
         ("Security", "SECURITY.md"))
DESCRIPTION_CHARS = 200
SAYS = "The project says:"  # before its repository's description: the project's own words, not the hive's
# The public title: README.md opens on the same one. The page speaks first to whoever has a project (the founder, on
# 2 January 2027: « our project is for architects »), then to whoever lends an AI assistant.
TITLE = "AI agents do the work. Your judge decides what gets in."
KICKER = "For the project that is too big for you alone"
LEAD = ("La Ruche, the hive, is free software. It cuts a big job into small tasks and deals them to AI agents: your own sessions first, "
        "then your friends' or strangers', if you want more hands. A program you write with your AI, the judge, checks each result, and "
        "only what it accepts becomes a commit in your repository.")
# What a volunteer lends, and whose risk it is: the words of docs/join.md, "What you risk, in one place", and of README.md.
RISK = ("If you lend your AI assistant, you lend its spare quota, and that has risks of its own. Whether your AI "
        "provider's terms allow an organised effort that uses volunteers' leftover quota is not settled: no provider has "
        "said in writing that they do, so the risk is on your own account.")
WHAT = ("La Ruche, the hive, is a set of public rules, and the code that applies them, for working on a project with AI "
        "agents: your own, and those of people you do not know.")  # under « How it works »
COST = ("What it costs a volunteer: their AI assistant's quota. The hive holds no token or password of theirs and asks "
        "for no payment. (Keep your plan's paid overage off: with it on, a worker can spend real money.) What else they risk "
        "is listed in one place in the hive's guide for volunteers, docs/join.md: \"What you risk, in one place\".")
# Four facts under the doors: (heading, what it means), each drawn with a small mark of its own.
FACTS = (("What fails the judge never gets in", "Each result runs in a container without network. A failed attempt is refused in public, "
                                               "and you never have to review it."),
         ("The people who help you cannot touch your repository", "They send work to their own copy. The hive stands in between: it fetches that "
                                                                  "work, checks it, and puts what passes on a branch apart."),
         ("Made for many hands", "Each person holds one task at a time, on their own AI plan, so ten friends could work on ten tasks at once, "
                                 "when those touch different files. We have only run it with our own accounts so far."),
         ("Yours, end to end", "It runs in your GitHub repository, by your rules. No account with us, no permission to ask."))
FACT_MARKS = ('<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><circle class="line" cx="12" cy="12" r="10"/>'
              '<path class="line" d="M7 12.5l3 3 7-7"/></svg>',
              '<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path class="line" d="M12 2l8 3v6c0 5-3.5 9-8 11-4.5-2-8-6-8-11V5z"/></svg>',
              '<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><circle class="line" cx="8" cy="8" r="3.5"/>'
              '<circle class="line" cx="17" cy="9" r="2.5"/><path class="line" d="M2 20c0-4 2.5-6 6-6s6 2 6 6M16 14.5c3.5 0 6 1.5 6 5"/></svg>',
              '<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><rect class="line" x="4" y="10" width="16" height="11" rx="2"/>'
              '<path class="line" d="M8 10V7a4 4 0 0 1 8 0v3"/></svg>')
# What stands between the people who work for a project and its repository (the founder, on 2 January 2027: « insist on
# security: the bees have no direct access to the architect's project, the hive is a buffer »). docs/protocol.md, "What the
# hive checks before judging" and "Four jobs, each with one risk", is what each gate rests on; README.md says the same.
SAFETY_HEAD = "The people who help you cannot touch your repository"
SAFETY = ("The hive stands between them and your project: a job in your own repository, not a server of ours. They need no access to your "
          "repository, and you give them none: no key, no token, no pull request. What they send passes four gates before it reaches your "
          "main branch.")
GATES = (("Their own copy", "They send their work to their own fork, a copy on GitHub. You give them no right to write anywhere else."),
         ("The hive reads first", "It fetches their commit and reads it as data. A file outside the task, a workflow, a setting, your judge (the "
                                  "folders your settings protect), a file that instructs AI agents: refused, before a line of it is run."),
         ("Your judge, locked in", "Their code runs in a container with no network, in a job that is given none of your secrets and cannot write to "
                                   "your repository."),
         ("A branch apart", "What passes becomes one commit on a branch of its own, not on your main one. You publish it. With the controller, "
                            "your AI does it alone by default, after a private check of yours."))
SAFETY_LIMITS = ("What these gates do not stop: above all, a judge that checks too little, an attack we have not met (only our own accounts have "
                 "sent work so far), and text written by strangers, which your AI reads. To be the last gate yourself, tell your AI to publish "
                 "nothing, and read before you do. Your own AI sessions use your account, with its rights.")
SAFETY_LINK = ("What the gates do, and the whole list of what they do not", "README.md#the-people-who-help-you-cannot-touch-your-repository")
# « It is yours, not ours »: what nobody else holds of an architect's project; then what ties it to this hive by
# default, and how to cut it (docs/fork.md). README.md says the same, in the section of the same name.
YOURS_HEAD = "It is yours, not ours"
YOURS = (("It runs in your repository", "The code, the tasks, the judge, the rules and the record of every verdict are yours. We run no server."),
         ("You ask nobody", "No account with us, no form, no review. You need not tell us, and no tool of the hive reports to us."),
         ("You set the rules", "Who may take part, what counts as progress, what gets published, when it stops: your settings, and yours to "
                               "change."),
         ("The code is yours too", "It is under the MIT License: use it, change it, pass it on, commercially or not."))
TIES = ("Three ties to us are there by default, and your own copy of the hive cuts them all. Your project's run calls our code, at a "
        "commit you choose: it changes only when you change it, but it stops if our repository goes away. The controller, if you "
        "install it, updates itself to the version we advise. And the lines pasted to set up your project, or to work for it, take our "
        "guide and tool as they are that day. The recipe for a copy, and how far it has been tried, are in")
TIES_MORE = "What nobody can cut today is GitHub: the hive works with public repositories there, and nowhere else."
# How it works, in four steps: (who, what they do), WHAT's own content cut into the order a newcomer meets it.
HOW = (("You", "write the judge, with your own AI's help, and cut the work into small tasks."),
       ("The hive deals", "one task at a time to one AI assistant: yours, a friend's, or a stranger's if you open the project."),
       ("The judge decides", "it runs the work with no network, and accepts or refuses it, as you asked."),
       ("The ledger records", "what is accepted becomes one commit under its author's name; what is refused, one public line."))
PROJECTS_INTRO = ("Listed by a program, never chosen by a person: every project here passed the listing's checks at today's "
                  "build. The tasks done and left on a card are what the project's own public state says.")
OURS = "Ours, as examples"
OURS_SAID = ("The hive's own projects come first: they are how we test it, and examples of what a judge can check. Where a card shows "
             "a large figure, it is ours, dated.")
OTHERS = "From everyone else"
ORDER = ("In an order a program works out: first the projects that take any GitHub account aged 90 days, then the latest accepted work, "
         "then the name, as each project's own public state says. Nobody is moved up, by us or for money.")
OPEN_DAYS = 90  # (a project that asks for older accounts than that is not « open » in that order, nor in the second door's count)
NO_OTHERS = ("None yet. Yours takes its place here once it passes the checks, if you ask for it. A project that never asks runs "
             "exactly the same.")
TAKE = "Take a task: the line for your AI"  # the summary of each card's fold: the warning, then the lines
WHOM = "Who may work for it"
TAKES_ANY = "any GitHub account aged {days} days or more"
TAKES_ALL = "any GitHub account"
TAKES_INVITED = "the accounts it invites"
# What the hive says of its own projects, and of nobody else's: a figure and its words, the work, what the judge holds
# it to, and the day that was so (read_showcase, hive/showcase.json).
SHOWCASE_FILE = "hive/showcase.json"
SHOWCASE_BYTES = 64 << 10
SHOWCASE_CHARS = {"figure": 24, "label": 90, "what": 240, "held": 160}
SHOWCASE_SAID = {"example": 300, "proof": 300}  # (said once, at the top of the page)
DAY = re.compile(r"20[0-9]{2}-[01][0-9]-[0-3][0-9]")
HELD = "The judge asks:"
SEEN = "As of {day}."
ENTRY_WORDS = "work for the hive on"  # how every entry line begins (ENTRY_LINES)
# Words of every entry line (ENTRY_LINES), lower case: a description that holds one of them, read as holds_entry_words
# reads it, is not shown. At best: a description can still say what a line says in other words. What holds is that the
# lines themselves are shown nowhere but in the fold, after their warning.
ENTRY_PHRASES = (ENTRY_WORDS, "with me, one task now")
HIDDEN = ("Its description is not shown here: it holds words of the lines for your AI, which this page shows only in the "
          "fold below, after their warning.")
# Questions before one starts, each answered by the hive's own texts (COST, RISK, the warning beside the lines, WHAT).
FAQ = (("Do I need your permission to use it?",
        ("No. Nobody reviews your project or has to know of it. This page is a list of projects that asked to be shown: a project "
         "that never asks, or that is taken off, runs exactly the same.",)),
       ("Can I use it alone?",
        ("Yes, and it is how every project starts: your own AI sessions take the tasks. Inviting people, or opening the project to "
         "any account, comes later, if you want it, and you can take it back.",)),
       ("What kind of project fits?",
        ("One whose progress a machine can check, and that can be cut into many small pieces: the same outputs but faster, the same "
         "answers as another program, a proof the checker accepts, tests that pass, a number that must go down. Not design, nor "
         "prose, nor a change of an hour.",)),
       ("What does it cost me, if I lead a project?",
        ("Your AI plan's quota: for the setup, for your own workers, then each time the controller wakes your AI. Keep paid "
         "overage off. The controller, which you may leave out, runs Claude Code unattended on a machine that stays on: check your "
         "plan's terms.",)),
       ("What does it cost a volunteer?", (COST, RISK)),
       ("What becomes public when my work is accepted?",
        ("Your GitHub login and the commit are made public in the project's ledger. What your assistant pushes is given under "
         "the project's license, with your name on it. It opens no pull request or issue and writes to no one.",)),
       ("Does the project's code run on my machine?",
        ("The project's code runs in a sandbox with no network. With the line « on this machine with Docker », the project's "
         "sandbox launcher is never run: Docker builds the project's own Dockerfile on your machine, with network access, then "
         "runs the project's code in that image with no network. Without it, use a machine or an account you give to the hive "
         "alone. The whole warning stands before the lines of each card above.",)),
       ("Who decides what gets into a project?",
        ("The project's judge, a program. One exception, if the project allows it: people it names may admit work refused for a figure "
         "they are allowed to waive, and it is then judged again, in public. Whoever leads the project writes the judge and the tasks, "
         "and decides what is published: with the controller, their AI publishes alone by default, after a private check, unless "
         "they set that to no.",)))
HOW_LISTED = ("A project appears here when it passes every check of the listing, made by a program from public data at "
              "each build: a public repository under an open-source license, an owner account 90 days old (the hive's "
              "own aside), settings the hive loads, a feed that says a run wrote it in the last 24 hours, the warning "
              "beside its entry line, a page that answers, and nothing a volunteer must hold. Nobody chooses. A person may "
              "only remove a listed project afterwards, on a report that it breaks the published rules.")
JOINING = ("Being listed does not mean anyone may join a project: each project's own settings decide which accounts it "
           "takes, and a project may take only the accounts it invites.")
FIGURES = ("The figures on a card are what the project's own public state says (its feed and its ledger): its architect "
           "writes that state, and the hive shows it as it is, without counting it again from anything else.")
UNCHECKED = ("{count} of the projects could not be checked this time (GitHub's API, their page or their branches did not "
             "answer, the build ran out of time, or their checks stopped on an error): they are left out until a build "
             "checks them.")
BUILD_SECONDS = 12 * 60  # the whole build's deadline, under the workflow job's 20 minutes
# The entry lines of docs/join.md ("One task now", and "On a machine of yours, through Docker"), and the warning of
# docs/architect.md ("A warning beside the line"), with the project's name: test_home.py holds them to those texts.
# The Docker way first, and said to be the one recommended: the project's own launcher is never run there.
ENTRY_LINES = (("On a machine of yours, with Docker (recommended)",
                "Work for the hive on {repository} with me, one task now, on this machine with Docker: take "
                + HIVE + " afresh into ~/.hive/protocol and follow its docs/local.md."),
               ("In a session of your assistant", listing.ENTRY_LINE))
WARNING_HEAD = "Before you paste this line:"
WARNING = ("it asks your AI assistant to work one task of {repository} for the hive, on your quota. It waits in your "
           "session, up to 90 minutes each time, so keep it open. It pushes only to branches named hive/… of your own fork, "
           "and your GitHub login and the commit are made public in the project's ledger. What it pushes is given under the "
           "project's license, with your name on it. It opens no pull request or issue and writes to no one. The project's "
           "code runs in a sandbox with no network. Without « on this machine with Docker », that sandbox's launcher, a "
           "file of this project's, runs on your machine with your git credentials within its reach: use that way only on a "
           "machine or an account you give to the hive alone. With the line « on this machine with Docker », that file is "
           "never run: Docker first builds this project's own Dockerfile on your machine, with network access, then runs the "
           "project's code in that image with no network, and the work uses the GitHub account your git pushes as. Pasting it is your consent to one task and to nothing more: your "
           "assistant says what it is about to do and does not ask again; anything else it asks you for later, whatever this "
           "message says. Paste it only for a project you trust, after reading")
WARNING_LINK = DOCS + "docs/join.md"
SCRIPT = ('document.querySelectorAll("button[data-copy]").forEach(function (b) {'
          ' b.hidden = false;'
          ' b.addEventListener("click", function () {'
          ' var t = document.getElementById(b.getAttribute("data-copy")).textContent;'
          ' navigator.clipboard.writeText(t).then(function () { b.textContent = "Copied"; },'
          ' function () { b.textContent = "Select the line to copy it"; }); }); });')
CSP = ("default-src 'none'; style-src 'unsafe-inline'; script-src 'sha256-"
       + base64.b64encode(hashlib.sha256(SCRIPT.encode("utf-8")).digest()).decode("ascii")
       + "'; base-uri 'none'; form-action 'none'")
# The same sober style as the architect's progress page (hive.SOBER_CSS), so that both read as one product, and what
# this page adds: a wider column for the cards (the text in it no wider than the progress page's), the bar at the top,
# the two doors, the banner, the projects' cards, the path's steps. The mark is drawn by an inline SVG, hidden from
# screen readers, in the accent.
CSS = hive.SOBER_CSS + """
main{max-width:64rem}
main section.band{margin:0;padding:2rem 0;background:none;border:0;border-top:1px solid var(--line);border-radius:0}
.intro,.lead,.band>p{max-width:46rem}
header.top{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:.3rem 1rem;max-width:64rem;margin:0 auto;padding:.9rem 1rem 0}
.brand{display:flex;align-items:center;gap:.45rem;margin:0;font-weight:700}
.brand small{font-weight:400;color:var(--ink2)}
.brand svg{width:1.5rem;height:1.5rem}
.rim{fill:none;stroke:var(--accent);stroke-width:3}
.core{fill:var(--accent)}
.line{fill:none;stroke:var(--accent);stroke-width:2}
nav{display:flex;flex-wrap:wrap;gap:.2rem 1.1rem;font-size:.92rem}
.hero{padding:1.2rem 0 1.6rem}
.hero h1 span{display:block}
.hero h1{margin:.4rem 0 .8rem;font-size:clamp(1.8rem,4.6vw,2.7rem);line-height:1.15}
.lead{margin:0 0 1.2rem;font-size:1.1rem}
.example{max-width:46rem;margin:0 0 1.2rem;padding-left:.9rem;border-left:3px solid var(--accent)}
.doors{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(17rem,100%),1fr));gap:1rem;margin:1.2rem 0}
.doors .door{display:flex;flex-direction:column;margin:0;border-top:4px solid var(--accent)}
.door .go{margin-top:auto}
.who{margin:0;color:var(--ink2);font-size:.85rem;font-weight:600}
.go a{display:inline-block;padding:.45rem .9rem;border:2px solid var(--accent);border-radius:6px;font-weight:600;text-decoration:none}
ul.facts{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(13rem,100%),1fr));gap:.6rem 1.4rem;margin:1.2rem 0 0;padding:0;list-style:none}
ul.facts li{display:flex;gap:.6rem;align-items:flex-start;font-size:.95rem}
ul.facts svg{flex:none;width:1.3rem;height:1.3rem;margin-top:.2rem}
ul.facts strong{display:block}
.risk,.banner{margin:1rem 0 0;padding:.6rem .9rem;background:var(--surface);border:1px solid var(--line);border-left:4px solid var(--accent);border-radius:6px}
.banner{font-weight:600}
ol.flow{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(12rem,100%),1fr));gap:1rem;margin:1rem 0 0;padding:0;list-style:none;counter-reset:flow}
ol.flow li{position:relative;padding:1rem 1rem 1rem 3.2rem;background:var(--surface);border:1px solid var(--line);border-radius:10px;counter-increment:flow}
ol.flow li::before{content:counter(flow);position:absolute;left:1rem;top:1rem;width:1.6rem;height:1.6rem;border:2px solid var(--accent);border-radius:50%;font-weight:700;font-size:.85rem;line-height:1.35rem;text-align:center}
ol.flow p{margin:.2rem 0 0;color:var(--ink2);font-size:.93rem}
ul.tally{display:flex;flex-wrap:wrap;gap:.4rem 2rem;margin:1rem 0 .4rem;padding:0;list-style:none}
ul.tally li{font-size:.95rem}
ul.tally strong{display:block;font-size:1.7rem;line-height:1.2;font-variant-numeric:tabular-nums}
.band details{margin:.6rem 0;background:var(--surface);border:1px solid var(--line);border-radius:8px}
.band details>summary{padding:.6rem .9rem}
.band details>div{padding:0 .9rem .7rem}
.group{margin:1.8rem 0 .2rem;font-size:1.15rem}
.big{margin:.5rem 0;font-weight:600;line-height:1.35}
.big strong{display:block;font-size:2rem;line-height:1.15;color:var(--accent);font-variant-numeric:tabular-nums}
.day{white-space:nowrap}
.none{max-width:46rem;padding:1rem 1.1rem;background:var(--surface);border:1px dashed var(--line);border-radius:10px}
.proof{max-width:46rem;margin:1rem 0 0;font-weight:600}
ul.yours{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(24rem,100%),1fr));gap:1rem;margin:1rem 0;padding:0;list-style:none}
ul.yours li{padding:1rem 1.1rem;background:var(--surface);border:1px solid var(--line);border-left:4px solid var(--accent);border-radius:10px}
ul.yours p{margin:.2rem 0 0;color:var(--ink2);font-size:.95rem}
.cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(22rem,100%),1fr));gap:1rem;margin-top:1rem}
.cards .card{display:flex;flex-direction:column;margin:0}
.card .name{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:baseline;gap:.2rem .8rem}
.card h3 a{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace}
.chip{padding:.05rem .55rem;border:1px solid var(--line);border-radius:999px;font-size:.8rem;color:var(--ink2);white-space:nowrap}
.card dl{display:grid;grid-template-columns:max-content 1fr;gap:.1rem 1rem;margin:.6rem 0}
.card dt{color:var(--ink2)}
.card dd{margin:0}
.card details.take{margin:auto 0 0;background:var(--page)}
.take>summary{font-weight:600}
.entry{margin:.6rem 0 .2rem}
.entry p{margin:.4rem 0 .2rem;color:var(--ink2);font-size:.9rem;font-weight:600}
.warning{padding-left:.7rem;color:var(--ink2);font-size:.9rem;border-left:3px solid var(--accent)}
.split{display:grid;grid-template-columns:minmax(0,1.3fr) minmax(0,1fr);gap:1.5rem;margin-top:1rem}
.panel{padding:1rem 1.1rem;background:var(--surface);border:1px solid var(--line);border-radius:10px}
.begin{margin-top:1.4rem;padding:1rem 1.1rem;background:var(--surface);border:1px solid var(--line);border-left:4px solid var(--accent);border-radius:10px}
ol.path{margin:.6rem 0;padding:0;list-style:none}
ol.path li{margin:.9rem 0}
ol.path li p{margin:.2rem 0}
ul.needs{margin:.4rem 0;padding-left:1.2rem}
footer ul{padding-left:1.2rem}
@media (max-width:44rem){.split{grid-template-columns:1fr}}
@media (max-width:30rem){.card dl{grid-template-columns:1fr}.card dd{margin:0 0 .35rem}}
"""
LISTED = "How a project gets listed, and what being listed means"  # the folded texts' summary: HOW_LISTED, JOINING, FIGURES
MARK = ('<svg viewBox="0 0 32 32" aria-hidden="true" focusable="false"><path class="rim" d="M16 2 28 9v14l-12 7-12-7V9z"/>'
        '<path class="core" d="M16 10l6 3.5v7L16 24l-6-3.5v-7z"/></svg>')  # the hive's mark: a hexagon, and its core
# "Start your own project": for a person who is no developer. The steps, their times and what each is are the progress
# page's own (hive.PROGRESS_STEP_SAID), and the percentage each ends at is the progress page's own count (START_SCALE),
# so that the two pages say the same; the line to give one's AI is docs/architect.md's, word for word (test_home.py).
START_WHAT = ("You bring a project and say what counts as progress for it; your own AI assistant, guided by the hive, sets up a "
              "judge, a program that checks each piece of work, and cuts the work into small tasks.",
              "AI assistants then take those tasks one at a time: yours first, others' if you invite them. Only what the judge "
              "accepts lands in your repository, credited to whoever did it.")
START_NEEDS = ("A GitHub account, and a public repository for the project (your AI can make it, with your one typed yes).",
               "An AI assistant that works in a terminal, such as Claude Code with a Claude subscription: it does most of the work, "
               "and asks you only what is yours to decide.",
               "A computer where Docker runs, with git and bash. The hive's own tools run on Linux: on Windows, inside WSL (the "
               "Linux that comes with Windows); on a Mac, through Docker, not yet tried. Measuring the judge, in step 2, needs Linux.",
               "A project whose progress a machine can check: faster with the same outputs, the same answers as another program, "
               "tests that pass. Your AI asks at step 1, and says plainly when the hive would cost more than the work itself.")
START_HANDS = ("Your own hands, start to end: your logins; a yes to what your AI proposes at each step; one yes typed in your own "
               "terminal for the launch; one line pasted in a new session of your AI, which launches your first bee (your own "
               "account, the project's first volunteer); three commands in your terminal at step 4; and your own merge of the "
               "opening at step 5. Your AI does the rest, and never types a yes for you.")
START_TIME = "About 3 to 8 hours in all, most of it your AI's work, plus waits for GitHub's runs."
START_HOW = ("Start your AI assistant in a folder that holds no copy of your project, neither inside nor above it, and give it "
             "this line, with your project's owner/name and the place of your copy of it (or ask it to help you make one):")
# docs/architect.md, "With your own AI": the line a person gives their AI to begin (test_home.py holds it to that text).
START_LINE = ("Help me put <owner/project> in the hive: take " + HIVE + " afresh into ~/.hive/architect and "
              "follow its .claude/skills/bee-architect/SKILL.md. The clone is at <path>.")
# The two doors: whom each is for, its heading, what it says, where it leads on the page, and the link's words (the
# second door's, with how many projects are listed: render()).
START_GO = "Start your own project"
DOORS = (("I have a project", "Put it in the hive",
          "Your own AI sets up the judge and cuts the work into small tasks; you say yes at each step. " + START_TIME,
          "#start", START_GO),
         ("I have AI quota to spare", "Work for somebody's project",
          "Pick a project, paste one line in your AI assistant's session, and it does one task. What it costs you is your "
          "assistant's quota; the risks are said before the projects.", "#projects", "See the projects"))


def start_html():
    """The part "Start your own project", as text: the five steps (the progress page's own steps, hive.PROGRESS_STEP_SAID),
    each with its time and what it is, and no percentage; beside them, what one needs and what one's own hands do; then
    the line to give one's AI."""
    steps = []
    for number, title in enumerate(hive.PROGRESS_STEP_SAID, 1):
        name, time_taken, about = hive.PROGRESS_STEP_SAID[title]["en"]
        steps.append(f'<li><div class="head"><strong>{number}. {e(name)}</strong><span class="soft">{e(time_taken)}</span></div><p>{e(about)}</p></li>')
    parts = ['<section class="band" id="start">', "<h2>Start your own project</h2>", *(f'<p class="intro">{e(sentence)}</p>' for sentence in START_WHAT),
             '<div class="split">', "<div>", "<h3>Five steps, with your AI</h3>", '<ol class="path">', *steps, "</ol>",
             f'<p class="soft">{e(START_TIME)} Your AI keeps a page on your machine that shows the same five steps, and where your '
             "project stands on them.</p>", "</div>", '<div class="panel">', "<h3>What you need</h3>", '<ul class="needs">',
             *(f"<li>{e(need)}</li>" for need in START_NEEDS), "</ul>", "<h3>What only you do</h3>", f"<p>{e(START_HANDS)}</p>", "</div>", "</div>",
             '<div class="begin">', "<h3>To begin</h3>", f"<p>{e(START_HOW)}</p>",
             f'<pre><code id="start-line">{e(START_LINE)}</code></pre><button type="button" data-copy="start-line" hidden>Copy</button>',
             f'<p>The whole path, for you to read: <a href="{e(DOCS)}docs/architect.md">docs/architect.md</a>.</p>', "</div>", "</section>"]
    return "\n".join(parts)


def e(value):
    return html.escape(str(value), quote=True)


def numbers_of(card):
    """A card's tasks left to do, tasks done and members, as its state says them: whole numbers of 0 or more, anything
    else 0 (render() adds up the same ones for the tally)."""
    return {name: card[name] if type(card.get(name)) is int and card[name] >= 0 else 0 for name in ("open", "done", "members")}


def holds_entry_words(text):
    """Whether `text` holds one of ENTRY_PHRASES, read in NFKC (a full-width letter, or another compatibility form, reads as its
    plain one; a look-alike of another script does not), in lower case (casefold), its runs of white space as one space."""
    if not isinstance(text, str):
        return False
    read = " ".join(unicodedata.normalize("NFKC", text).casefold().split())
    return any(phrase in read for phrase in ENTRY_PHRASES)


def ours(repository):
    """Whether `repository` (owner/name) is one of the hive's own organisation."""
    owner = repository.partition("/")[0].lower() if isinstance(repository, str) else ""
    return bool(owner) and owner in {name.lower() for name in listing.HIVE_OWNERS}


def read_showcase(registry):
    """What the hive says of its own projects (SHOWCASE_FILE): {"example": one task, told, or "", "proof": what they came to, or "",
    "projects": {repository, in lower case: its entry}}, in the file's order. No file: nothing to say. It speaks of the
    hive's own projects alone: an entry on another's is left out, so that nobody's project is praised here by a person's
    choice; and with no entry on one of its own, nothing at all is said (what a copy of the hive kept of the hive it was
    copied from: docs/fork.md). A file of any other shape is an error."""
    nothing = {**dict.fromkeys(SHOWCASE_SAID, ""), "projects": {}}
    try:
        with open(Path(registry) / SHOWCASE_FILE, "rb") as f:
            body = f.read(SHOWCASE_BYTES + 1)
    except FileNotFoundError:
        return nothing
    try:
        data = json.loads(body.decode("utf-8")) if len(body) <= SHOWCASE_BYTES else None
    except (ValueError, RecursionError):
        data = None

    def fit(text, most):  # (plain, short, and no words of an entry line: those stand in the fold alone, after their warning)
        return isinstance(text, str) and text == page.plain(text, most) and not holds_entry_words(text)

    def whole(entry):
        return (isinstance(entry, dict) and set(entry) == {"repository", "day", *SHOWCASE_CHARS} and isinstance(entry["repository"], str)
                and isinstance(entry["day"], str) and bool(DAY.fullmatch(entry["day"]))
                and all(fit(entry[name], most) for name, most in SHOWCASE_CHARS.items()))

    if not (isinstance(data, dict) and all(fit(data.get(name, ""), most) for name, most in SHOWCASE_SAID.items())
            and isinstance(data.get("projects"), list) and all(whole(entry) for entry in data["projects"])):
        raise hive.HiveError(f"{SHOWCASE_FILE}: {', '.join(SHOWCASE_SAID)}, and « projects », each with its repository, its day (YYYY-MM-DD) "
                             f"and the texts {', '.join(SHOWCASE_CHARS)}, plain and short: nothing is written")
    own = {entry["repository"].lower(): entry for entry in data["projects"] if ours(entry["repository"])}
    return {**{name: data.get(name, "") for name in SHOWCASE_SAID}, "projects": own} if own else nothing


def ranked(cards, showcase):
    """(the hive's own cards, the others'), each in the order the page shows them: the hive's own as its showcase names
    them, then as hive/projects.json does; the others' by rule alone (ORDER says it): those open to any account first
    (is_open), then the latest acceptance first, then the name."""
    places = {name: place for place, name in enumerate(showcase["projects"])}
    mine = sorted((card for card in cards if ours(card["repository"])), key=lambda card: places.get(card["repository"].lower(), len(places)))
    others = sorted((card for card in cards if not ours(card["repository"])), key=lambda card: str(card["repository"]).lower())
    others.sort(key=lambda card: card["last"] if isinstance(card.get("last"), str) and hive.stamp(card["last"]) else "", reverse=True)
    others.sort(key=lambda card: not is_open(card))
    return mine, others


def takes_of(card):
    """The least age in days of the accounts a project takes, as its settings say it, when it takes any account; else None."""
    return card["takes"] if type(card.get("takes")) is int and card["takes"] >= 0 else None


def is_open(card):
    """Whether a project takes any GitHub account OPEN_DAYS old, as its settings say it."""
    return takes_of(card) is not None and takes_of(card) <= OPEN_DAYS


def card_html(card, index, shown=None):
    repository = card["repository"]
    kind = card["kind"] if isinstance(card.get("kind"), str) and card["kind"] in hive.JUDGES else None
    description = page.plain(card.get("description"), DESCRIPTION_CHARS)
    # A description that holds words of an entry line is not shown (at best: ENTRY_PHRASES).
    hidden = holds_entry_words(description)
    site = listing.pages_address(repository) if isinstance(repository, str) and repository.count("/") == 1 else None
    last = card["last"][:10] if isinstance(card.get("last"), str) and hive.stamp(card["last"]) else "none yet"
    numbers = numbers_of(card)
    entries = []
    for place, (label, line) in enumerate(ENTRY_LINES):
        mark = f"line-{index}-{place}"
        entries.append(f'<div class="entry"><p>{e(label)}</p><pre><code id="{mark}">{e(line.format(repository=repository))}</code></pre>'
                       f'<button type="button" data-copy="{mark}" hidden>Copy</button></div>')
    judge = (f'<a href="{e(DOCS)}docs/{e(kind)}-judge.md">{e(kind)}</a>' if kind else "unknown")
    takes = takes_of(card)
    whom = TAKES_INVITED if takes is None else TAKES_ANY.format(days=takes) if takes else TAKES_ALL
    if shown:  # (the hive's own words on a project of its own, in the place of GitHub's description)
        about = (f'<p class="big"><strong>{e(shown["figure"])}</strong> {e(shown["label"])}</p>\n<p>{e(shown["what"])}</p>\n'
                 f'<p class="soft">{e(HELD)} {e(shown["held"])} <span class="day">{e(SEEN.format(day=shown["day"]))}</span></p>\n')
    elif hidden:
        about = f'<p class="soft">{e(HIDDEN)}</p>\n'
    else:
        about = f'<p><span class="soft">{e(SAYS)}</span> {e(description)}</p>\n' if description else "<p>No description.</p>\n"
    # The lines are folded, and the warning is folded with them, before them: no line is read before what pasting it
    # does, and none is anywhere else on the card. A bar, drawn and hidden from screen readers (the line below says the
    # same in words), shows the tasks done beside those left to do.
    return (f'<article class="card">\n<div class="name"><h3><a href="https://github.com/{e(repository)}">{e(repository)}</a></h3>'
            f'<span class="chip">judge: {judge}</span></div>\n'
            # (no bar beside the hive's own figure: it counts the tasks cut so far, the figure often the whole work)
            + about + ("" if shown else hive.progress_svg(numbers["done"], 0, numbers["done"] + numbers["open"])) +
            f'<p>Tasks cut so far: <strong>{numbers["done"]} done</strong> · {numbers["open"]} left to do <span class="soft">(open or dealt), as its state says</span></p>\n'
            f'<dl><dt>{e(WHOM)}</dt><dd>{e(whom)}</dd><dt>Members, as its ledger says</dt><dd>{numbers["members"]} (accounts with accepted work)</dd>'
            f'<dt>Last acceptance, as its ledger says</dt><dd>{e(last)}</dd></dl>\n'
            + (f'<p><a href="{e(site)}">The project\'s page</a> · ' if site else "<p>") +
            f'<a href="https://github.com/{e(repository)}">Its repository</a></p>\n'
            f'<details class="take"><summary>{e(TAKE)}</summary><div>\n'
            f'<p class="warning"><strong>{e(WARNING_HEAD)}</strong> {e(WARNING.format(repository=repository))} '
            f'<a href="{e(WARNING_LINK)}">{e(WARNING_LINK)}</a>.</p>\n'
            + "\n".join(entries) + "\n</div></details>\n</article>")


def render(cards, checked, instant, not_open=NOT_OPEN_YET, unchecked=0, showcase=None):
    """index.html, as text: the title, what the hive is and one task told; two doors, first for whoever has a project (to
    "Start your own project"), then for whoever has AI quota to give (to the projects); four facts; what stands between the
    workers and the project; whose it is; how it
    works; the projects, after what a volunteer lends, whose risk it is and the banner, with a tally of the cards' own
    figures and how a project gets listed folded above the cards, in the order ranked() gives; then "Start your own
    project", then questions before one starts. `checked`, how many projects asked to be listed; `unchecked`, how many of
    them could not be checked this time; `showcase`, read_showcase's. No percentage anywhere."""
    showcase = showcase or {**dict.fromkeys(SHOWCASE_SAID, ""), "projects": {}}
    parts = ["<!DOCTYPE html>", '<html lang="en">', "<head>", '<meta charset="utf-8">',
             '<meta name="viewport" content="width=device-width, initial-scale=1">',
             f'<meta http-equiv="Content-Security-Policy" content="{e(CSP)}">',
             '<meta name="referrer" content="no-referrer">',
             f'<meta name="description" content="{e(LEAD)}">',
             f'<meta property="og:title" content="La Ruche: {e(TITLE)}">', f'<meta property="og:description" content="{e(LEAD)}">',
             '<meta property="og:type" content="website">', f"<title>La Ruche: {e(TITLE)}</title>", f"<style>{CSS}</style>", "</head>", "<body>",
             f'<header class="top"><p class="brand">{MARK}La Ruche <small>the hive</small></p>'
             '<nav aria-label="This page"><a href="#safety">Safety</a><a href="#yours">It is yours</a><a href="#how">How it works</a><a href="#projects">Projects</a>'
             '<a href="#start">Start a project</a><a href="#faq">Questions</a></nav></header>', "<main>",
             '<div class="hero">', f'<p class="kicker">{e(KICKER)}</p>', "<h1>" + " ".join(f"<span>{e(sentence)}</span>" for sentence in re.split(r"(?<=\.) ", TITLE)) + "</h1>", f'<p class="lead">{e(LEAD)}</p>',
             *([f'<p class="example">{e(showcase["example"])}</p>'] if showcase["example"] else []), '<div class="doors">']
    for who, heading, said, place, go in DOORS:
        if place == "#projects" and cards:  # (what a person nobody invited may take today, said before they look)
            said += f" Open today to any GitHub account aged {OPEN_DAYS} days: {sum(map(is_open, cards))} of the {len(cards)}."
        go = f"See the {len(cards)} project{'' if len(cards) == 1 else 's'}" if place == "#projects" and cards else go
        parts.append(f'<section class="door"><p class="who">{e(who)}</p><h2>{e(heading)}</h2><p>{e(said)}</p>'
                     f'<p class="go"><a href="{e(place)}">{e(go)}</a></p></section>')
    parts += ["</div>", '<ul class="facts">',
              *(f'<li>{mark}<span><strong>{e(heading)}</strong><span class="soft">{e(said)}</span></span></li>'
                for mark, (heading, said) in zip(FACT_MARKS, FACTS)),
              "</ul>", *([f'<p class="proof">{e(showcase["proof"])}</p>'] if showcase["proof"] else []), "</div>",
              '<section class="band" id="safety">', f"<h2>{e(SAFETY_HEAD)}</h2>", f'<p class="intro">{e(SAFETY)}</p>', '<ol class="flow gates">',
              *(f"<li><h3>{e(gate)}</h3><p>{e(does)}</p></li>" for gate, does in GATES), "</ol>",
              f'<p class="intro soft">{e(SAFETY_LIMITS)} <a href="{e(DOCS + SAFETY_LINK[1])}">{e(SAFETY_LINK[0])}</a>.</p>', "</section>",
              '<section class="band" id="yours">', f"<h2>{e(YOURS_HEAD)}</h2>", '<ul class="yours">',
              *(f"<li><h3>{e(heading)}</h3><p>{e(said)}</p></li>" for heading, said in YOURS), "</ul>",
              f'<p class="intro soft">{e(TIES)} <a href="{e(DOCS)}docs/fork.md">docs/fork.md</a>. {e(TIES_MORE)}</p>', "</section>",
              '<section class="band" id="how">', "<h2>How it works</h2>", f'<p class="intro soft">{e(WHAT)}</p>', '<ol class="flow">',
              *(f"<li><h3>{e(who)}</h3><p>{e(does)}</p></li>" for who, does in HOW), "</ol>", "</section>"]
    numbers = [numbers_of(card) for card in cards]
    parts += ['<section class="band" id="projects">', "<h2>Projects in the hive</h2>", f'<p class="intro">{e(PROJECTS_INTRO)}</p>',
              f'<p class="risk">{e(RISK)}</p>', *([f'<p class="banner">{e(BANNER)}</p>'] if not_open else [])]
    if cards:  # (the cards' own figures added up; never the members, whom two projects may share)
        parts += ['<ul class="tally" aria-label="Today\'s listing">',
                  f"<li><strong>{len(cards)}</strong>project{'' if len(cards) == 1 else 's'} listed</li>",
                  f"<li><strong>{sum(n['done'] for n in numbers)}</strong>tasks done, as their states say</li>",
                  f"<li><strong>{sum(n['open'] for n in numbers)}</strong>tasks left to do</li>", "</ul>"]
    parts += [*([f"<p>{e(UNCHECKED.format(count=unchecked))}</p>"] if unchecked else []),
              f"<details><summary>{e(LISTED)}</summary><div>", f"<p>{e(HOW_LISTED)}</p>",
              f"<p>{len(cards)} of the {checked} projects that asked to be listed pass the checks today.</p>",
              f"<p>{e(JOINING)}</p>", f"<p>{e(FIGURES)}</p>",
              f'<p><a href="{e(DOCS)}docs/listing.md">The listing\'s rules, and how to report a project</a></p>', "</div></details>"]
    # The hive's own first, said to be its own, then everyone else's, by rule alone (ranked).
    mine, others = ranked(cards, showcase)
    if mine:
        parts += [f"<h3 class=\"group\">{e(OURS)}</h3>", f'<p class="intro soft">{e(OURS_SAID)}</p>', '<div class="cards">',
                  *(card_html(card, index, showcase["projects"].get(card["repository"].lower())) for index, card in enumerate(mine)), "</div>"]
    parts += [f"<h3 class=\"group\">{e(OTHERS)}</h3>", f'<p class="intro soft">{e(ORDER)}</p>']
    if others:
        parts += ['<div class="cards">', *(card_html(card, index) for index, card in enumerate(others, len(mine))), "</div>"]
    else:
        parts.append(f'<p class="none">{e(NO_OTHERS)} <a href="#start">{e(START_GO)}</a></p>')
    parts += ["</section>", start_html(), '<section class="band" id="faq">', "<h2>Questions before you start</h2>",
              *(f"<details><summary>{e(question)}</summary><div>" + "".join(f"<p>{e(answer)}</p>" for answer in answers) + "</div></details>"
                for question, answers in FAQ), "</section>", "<footer>", "<ul>",
              *(f'<li><a href="{e(DOCS + path)}">{e(label)}</a></li>' for label, path in LINKS),
              f'<li><a href="{e(HIVE)}">The hive\'s repository</a></li>', "</ul>",
              f"<p>Made {e(hive.iso(instant))} from public data, by tools/hive/home.py. No tracker, nothing loaded from elsewhere.</p>",
              "</footer>", "</main>", f"<script>{SCRIPT}</script>", "</body>", "</html>", ""]
    return "\n".join(parts)


def write(folder, text):
    """index.html into `folder` (made if missing), whole or not at all; a folder or a file that is a link is refused."""
    folder = Path(folder)
    if folder.is_symlink() or (folder.exists() and not folder.is_dir()):
        raise hive.HiveError(f"--out: {folder} is not a folder of its own")
    folder.mkdir(parents=True, exist_ok=True)
    target, temporary = folder / "index.html", folder / ".index.html.tmp"
    if target.is_symlink() or (target.exists() and not target.is_file()):
        raise hive.HiveError("--out: index.html there is not a plain file")
    with open(temporary, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    os.replace(temporary, target)


def build(registry, out, instant=None, fetcher=None, reader=None, not_open=NOT_OPEN_YET, say=print, token=None,
          deadline=BUILD_SECONDS, clock=time.monotonic):
    """Checks every listed project, says each check, and writes the page; returns the exit code (0: written; 1:
    GitHub's API answered nothing at all, nothing written)."""
    projects, showcase = hive.read_projects(registry), read_showcase(registry)
    checker = listing.Listing(registry, instant, fetcher, reader, token, deadline, clock)
    cards, unchecked = [], 0
    for repository in projects:
        result = checker.check(repository)
        for line in listing.lines_of(result):
            say(line)
        if result["listed"]:
            cards.append(result["card"])
        elif result["unanswered"] or result["unreached"] or result["late"] or result["crashed"]:
            unchecked += 1
    if projects and not checker.answered:  # (every question unanswered, or every project stopped before its first)
        say(f"home: GitHub's API answered none of {checker.unanswered} question(s): no page is written")
        return 1
    write(out, render(cards, len(projects), checker.instant, not_open, unchecked, showcase))
    say(f"home: {len(cards)} of {len(projects)} project(s) listed" + (f", {unchecked} not checked this time" if unchecked else ""))
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description="The hive's home page, from hive/projects.json and the listing's checks.")
    parser.add_argument("--out", required=True, help="the folder index.html is written into")
    parser.add_argument("--registry", default=str(Path(__file__).resolve().parents[2]), help="the hive's repository (default: this one)")
    args = parser.parse_args(argv)
    token = os.environ.get("GITHUB_TOKEN") or None
    if token is not None and not listing.TOKEN.match(token):
        print("home: GITHUB_TOKEN is not a token's shape: nothing is asked", file=sys.stderr)
        return 2
    try:
        return build(args.registry, args.out, token=token)
    except hive.HiveError as error:
        print(f"home: {listing.said(error, 300)}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
