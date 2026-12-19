#!/usr/bin/env python3
"""The hive's own home page: what the hive is, and the projects that pass the listing (tools/hive/listing.py).

    python3 tools/hive/home.py --out <folder> [--registry <the hive's repository>]

It checks every project hive/projects.json names, as `listing.py check --all` does (and prints the same lines), and
writes one file, <folder>/index.html: what the hive is, two doors (work for a project, or start one), a card for each
project that passes every check, and none for the others. Below the cards, "Start your own project": the five steps
of docs/architect.md for a person who is no developer, with the progress page's own times (and its percentages,
folded), and the line to give one's AI, docs/architect.md's own. No person chooses what is listed; a person may only
remove a listed project afterwards, on a report under docs/listing.md (hive/delisted.json).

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
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hive  # noqa: E402
import listing  # noqa: E402
import page  # noqa: E402  (plain: a line of text made fit to show)

NOT_OPEN_YET = True  # the banner (each project decides whom it takes), until the founder says otherwise
BANNER = ("Each project decides whom it takes: some take any GitHub account aged 90 days or more, others only the people "
          "they invite.")
HIVE = "https://github.com/Bee-ruche/hive"
DOCS = f"{HIVE}/blob/main/"
LINKS = (("How to take part", "docs/join.md"),
         ("The listing's rules, and how to report a project", "docs/listing.md"),
         ("Privacy", "PRIVACY.md"),
         ("Contributing", "CONTRIBUTING.md"),
         ("Security", "SECURITY.md"))
DESCRIPTION_CHARS = 200
SAYS = "The project says:"  # before its repository's description: the project's own words, not the hive's
WHAT = ("La Ruche, the hive, is a set of public rules, and the code that applies them, for working on an open-source "
        "project with people and AI agents you do not know.",
        "Each project has its own architect, who sets its tasks and an automated judge; volunteers, the bees, point their "
        "own AI assistant at one task at a time, and the judge, which runs the work without network, decides what is "
        "integrated.",
        "Each accepted task is one commit credited to its volunteer in the project's public ledger.")
COST = ("What it costs a volunteer: their AI assistant's quota, and nothing else. The hive holds no token or password of "
        "theirs and asks for no payment. (Keep your plan's paid overage off: with it on, a worker can spend real money.)")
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
ENTRY_LINES = (("In a session of your assistant", listing.ENTRY_LINE),
               ("On a machine of yours, with Docker",
                "Work for the hive on {repository} with me, one task now, on this machine with Docker: take "
                "https://github.com/Bee-ruche/hive afresh into ~/.hive/protocol and follow its docs/local.md."))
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
WARNING_LINK = "https://github.com/Bee-ruche/hive/blob/main/docs/join.md"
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
main{max-width:62rem}
main>p,section>p,.door p{max-width:46rem}
header.top{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:.3rem 1rem;max-width:62rem;margin:0 auto;padding:.9rem 1rem 0}
.brand{display:flex;align-items:center;gap:.45rem;margin:0;font-weight:700}
.brand svg{width:1.5rem;height:1.5rem}
.rim{fill:none;stroke:var(--accent);stroke-width:3}
.core{fill:var(--accent)}
nav{display:flex;flex-wrap:wrap;gap:.2rem 1.1rem;font-size:.92rem}
.lead{font-size:1.1rem}
.doors{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(17rem,100%),1fr));gap:1rem;margin:1.2rem 0}
.doors .door{display:flex;flex-direction:column;margin:0;border-top:4px solid var(--accent)}
.door .go{margin-top:auto}
.who{margin:0;color:var(--ink2);font-size:.85rem;font-weight:600}
.go a{display:inline-block;padding:.45rem .9rem;border:2px solid var(--accent);border-radius:6px;font-weight:600;text-decoration:none}
.banner{padding:.6rem .9rem;font-weight:600;background:var(--surface);border:1px solid var(--line);border-left:4px solid var(--accent);border-radius:6px}
.plain{padding:0;background:none;border:0}
.plain details{margin:.6rem 0;padding:.6rem .9rem;background:var(--surface);border:1px solid var(--line);border-radius:8px}
.cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(26rem,100%),1fr));gap:1rem;margin-top:1rem}
.cards .card{margin:0}
.card h3 a{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace}
.card dl{display:grid;grid-template-columns:max-content 1fr;gap:.1rem 1rem;margin:.6rem 0}
.card dt{color:var(--ink2)}
.card dd{margin:0}
.entry{margin:.6rem 0 .2rem}
.entry p{margin:.4rem 0 .2rem;color:var(--ink2);font-size:.9rem}
.warning{padding-left:.7rem;color:var(--ink2);font-size:.9rem;border-left:3px solid var(--accent)}
.split{display:grid;grid-template-columns:minmax(0,1.3fr) minmax(0,1fr);gap:1.5rem;margin-top:1rem}
.panel{padding:1rem 1.1rem;background:var(--page);border:1px solid var(--line);border-radius:10px}
.begin{margin-top:1.2rem;padding-top:.8rem;border-top:1px solid var(--line)}
ol.path{margin:.6rem 0;padding:0;list-style:none}
ol.path li{margin:.9rem 0}
ol.path li p{margin:.2rem 0}
ul.needs{margin:.4rem 0;padding-left:1.2rem}
footer ul{padding-left:1.2rem}
@media (max-width:44rem){.split{grid-template-columns:1fr}}
"""
LISTED = "How a project gets listed, and what being listed means"  # the folded texts' summary: HOW_LISTED, JOINING, FIGURES
MARK = ('<svg viewBox="0 0 32 32" aria-hidden="true" focusable="false"><path class="rim" d="M16 2 28 9v14l-12 7-12-7V9z"/>'
        '<path class="core" d="M16 10l6 3.5v7L16 24l-6-3.5v-7z"/></svg>')  # the hive's mark: a hexagon, and its core
# "Start your own project": for a person who is no developer. The steps, their times and what each is are the progress
# page's own (hive.PROGRESS_STEP_SAID), and the percentage each ends at is the progress page's own count (START_SCALE),
# so that the two pages say the same; the line to give one's AI is docs/architect.md's, word for word (test_home.py).
START_WHAT = ("You bring a project and say what counts as progress for it; your own AI assistant, guided by the hive, sets up a "
              "judge, a program that checks each piece of work, and cuts the work into small tasks.",
              "Volunteers' AI assistants then take those tasks one at a time, and only what the judge accepts lands in your "
              "repository, credited to whoever did it.")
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
START_LINE = ("Help me put <owner/project> in the hive: take https://github.com/Bee-ruche/hive afresh into ~/.hive/architect and "
              "follow its .claude/skills/bee-architect/SKILL.md. The clone is at <path>.")
# The percentages of the progress page, step by step: folded under this summary (the founder decides whether they stay).
START_SHARES = "The percentage your progress page shows once each step is done"
# The two doors: whom each is for, its heading, what it says (this page's own sentences: COST, START_WHAT's first),
# where it leads on the page, and the link's words.
DOORS = (("I have AI quota to spare", "Work for a project", COST, "#projects", "See the projects"),
         ("I have a project", "Start a project", START_WHAT[0], "#start", "Start your own project"))


def start_scale():
    """[(the step's title, the percentage of the way the progress page shows once that step is done, 100)], from the
    progress page's own steps and its figure (hive.progress_way: each step a fifth), that step and those before it done
    and nothing after it."""
    steps, _, _ = hive.progress_steps(hive.Doctor(), hive.Seen(None, "a/b", None))
    scale = []
    for index, (title, _) in enumerate(steps):
        reached = [(name, [(label, "done" if number <= index else "todo", action) for label, _, action in subs])
                   for number, (name, subs) in enumerate(steps)]
        scale.append((title, hive.progress_way(reached), 100))
    return scale


def start_html():
    """The part "Start your own project", as text: the five steps, each with its time and what it is; the share of the
    way each ends at, as the progress page counts it, folded; beside them, what one needs and what one's own hands do;
    then the line to give one's AI."""
    steps, shares = [], []
    for number, (title, reached, total) in enumerate(start_scale(), 1):
        name, time_taken, about = hive.PROGRESS_STEP_SAID[title]["en"]
        percent = hive.progress_percent(reached, total)
        steps.append(f'<li><div class="head"><strong>{number}. {e(name)}</strong><span class="soft">{e(time_taken)}</span></div><p>{e(about)}</p></li>')
        shares.append(f'<li><div class="head"><strong>{number}. {e(name)}</strong><span class="pct">{percent} %</span></div>'
                      f'<progress class="sr" value="{reached}" max="{total}">{percent} %</progress>{hive.progress_svg(reached, 0, total)}'
                      f'<p class="soft">{percent} % of the way once this step and those before it are done</p></li>')
    parts = ['<section class="now" id="start">', "<h2>Start your own project</h2>", *(f"<p>{e(sentence)}</p>" for sentence in START_WHAT),
             '<div class="split">', "<div>", "<h3>Five steps, with your AI</h3>", '<ol class="path">', *steps, "</ol>",
             f'<p class="soft">{e(START_TIME)}</p>', f"<details><summary>{e(START_SHARES)}</summary>", '<ol class="path">', *shares, "</ol>",
             "</details>", "</div>", '<div class="panel">', "<h3>What you need</h3>", '<ul class="needs">',
             *(f"<li>{e(need)}</li>" for need in START_NEEDS), "</ul>", f"<p>{e(START_HANDS)}</p>", "</div>", "</div>",
             '<div class="begin">', "<h3>To begin</h3>", f"<p>{e(START_HOW)}</p>",
             f'<pre><code id="start-line">{e(START_LINE)}</code></pre><button type="button" data-copy="start-line" hidden>Copy</button>',
             f'<p>The whole path, for you to read: <a href="{e(DOCS)}docs/architect.md">docs/architect.md</a>. Your AI keeps a page '
             "on your machine that shows the same steps, with your project's percentage.</p>", "</div>", "</section>"]
    return "\n".join(parts)


def e(value):
    return html.escape(str(value), quote=True)


def card_html(card, index):
    repository = card["repository"]
    kind = card["kind"] if card.get("kind") in hive.JUDGES else None
    description = page.plain(card.get("description"), DESCRIPTION_CHARS)
    last = card["last"][:10] if isinstance(card.get("last"), str) and hive.stamp(card["last"]) else "none yet"
    numbers = {name: card[name] if type(card.get(name)) is int and card[name] >= 0 else 0 for name in ("open", "done", "members")}
    entries = []
    for place, (label, line) in enumerate(ENTRY_LINES):
        mark = f"line-{index}-{place}"
        entries.append(f'<div class="entry"><p>{e(label)}</p><pre><code id="{mark}">{e(line.format(repository=repository))}</code></pre>'
                       f'<button type="button" data-copy="{mark}" hidden>Copy</button></div>')
    judge = (f'<a href="{e(DOCS)}docs/{e(kind)}-judge.md">{e(kind)}</a>' if kind else "unknown")
    # The warning comes before the lines, always: no line is read before what pasting it does. A bar, drawn and hidden
    # from screen readers (the list below says the same in words), shows the tasks done beside those left to do.
    return (f'<article class="card">\n<h3><a href="https://github.com/{e(repository)}">{e(repository)}</a></h3>\n'
            + (f'<p><span class="soft">{e(SAYS)}</span> {e(description)}</p>\n' if description else "<p>No description.</p>\n")
            + hive.progress_svg(numbers["done"], 0, numbers["done"] + numbers["open"]) +
            f'<dl><dt>Judge</dt><dd>{judge}</dd>'
            f'<dt>Tasks, as its state says</dt><dd>{numbers["open"]} left to do (open or dealt), {numbers["done"]} done</dd>'
            f'<dt>Members, as its ledger says</dt><dd>{numbers["members"]} (accounts with accepted work)</dd>'
            f'<dt>Last acceptance, as its ledger says</dt><dd>{e(last)}</dd></dl>\n'
            f'<p><a href="{e(listing.pages_address(repository))}">The project\'s page</a> · '
            f'<a href="https://github.com/{e(repository)}">Its repository</a></p>\n'
            f'<p class="warning"><strong>{e(WARNING_HEAD)}</strong> {e(WARNING.format(repository=repository))} '
            f'<a href="{e(WARNING_LINK)}">{e(WARNING_LINK)}</a>.</p>\n'
            + "\n".join(entries) + "\n</article>")


def render(cards, checked, instant, not_open=NOT_OPEN_YET, unchecked=0):
    """index.html, as text: what the hive is; two doors, one for whoever has AI quota to give (to the projects) and
    one for whoever has a project (to "Start your own project"); the projects, the banner first, then the cards of
    those listed, in the order hive/projects.json names them, with how a project gets listed folded above them; then
    "Start your own project". `checked`, how many projects asked to be listed; `unchecked`, how many of them could not
    be checked this time."""
    parts = ["<!DOCTYPE html>", '<html lang="en">', "<head>", '<meta charset="utf-8">',
             '<meta name="viewport" content="width=device-width, initial-scale=1">',
             f'<meta http-equiv="Content-Security-Policy" content="{e(CSP)}">',
             '<meta name="referrer" content="no-referrer">',
             "<title>La Ruche: the hive</title>", f"<style>{CSS}</style>", "</head>", "<body>",
             f'<header class="top"><p class="brand">{MARK}La Ruche</p>'
             '<nav aria-label="This page"><a href="#projects">Projects</a><a href="#start">Start a project</a></nav></header>', "<main>",
             "<h1>La Ruche, the hive</h1>", f'<p class="lead">{e(WHAT[0])}</p>', *(f"<p>{e(sentence)}</p>" for sentence in WHAT[1:]),
             '<div class="doors">']
    for who, heading, said, place, go in DOORS:
        parts.append(f'<section class="door"><p class="who">{e(who)}</p><h2>{e(heading)}</h2><p>{e(said)}</p>'
                     f'<p class="go"><a href="{e(place)}">{e(go)}</a></p></section>')
    parts.append("</div>")
    # The banner heads the projects: whoever reaches them by a door or the bar reads first that being listed is not
    # being open to anyone.
    parts += ['<section class="plain" id="projects">', "<h2>Projects</h2>", *([f'<p class="banner">{e(BANNER)}</p>'] if not_open else []),
              f"<p>{len(cards)} of the {checked} projects that asked to be listed pass the checks today.</p>",
              *([f"<p>{e(UNCHECKED.format(count=unchecked))}</p>"] if unchecked else []),
              f"<details><summary>{e(LISTED)}</summary>", f"<p>{e(HOW_LISTED)}</p>", f"<p>{e(JOINING)}</p>", f"<p>{e(FIGURES)}</p>", "</details>"]
    if cards:
        parts += ['<div class="cards">', *(card_html(card, index) for index, card in enumerate(cards)), "</div>"]
    else:
        parts.append("<p>No project is listed yet.</p>")
    parts += ["</section>", start_html(), "<footer>", "<ul>",
              *(f'<li><a href="{e(DOCS + path)}">{e(label)}</a></li>' for label, path in LINKS),
              f'<li><a href="{e(HIVE)}">The hive\'s repository</a></li>', "</ul>",
              f"<p>Made {e(hive.iso(instant))} from public data, by tools/hive/home.py.</p>", "</footer>",
              "</main>", f"<script>{SCRIPT}</script>", "</body>", "</html>", ""]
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
    projects = hive.read_projects(registry)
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
    write(out, render(cards, len(projects), checker.instant, not_open, unchecked))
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
