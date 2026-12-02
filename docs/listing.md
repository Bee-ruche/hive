# The hive's list of projects

The hive's home page lists projects that run its protocol, so that volunteers can find them. This page says how a
project gets on that list, the rules a listed project keeps, and how a project leaves it.

**The hive chooses no project.** A machine admits a project to the list, by checks anyone can run. A person only
removes one afterwards, on a report that it breaks the rules below. A project that is not listed can still run the
protocol: the list is the hive's showcase, not a permission.

## How a project is listed

Its architect opens a pull request that adds the project to `hive/projects.json`, and ticks in its description that the
project keeps the rules below. The project is shown on the home page while it passes every check of
`tools/hive/listing.py` (`listing.py check <owner/name>`):

- its repository is public, not archived, and under an open-source license the hive's list names (MIT, Apache-2.0,
  the BSD licenses, ISC, MPL-2.0, the GPL family, the Unlicense);
- its owner's account is at least 90 days old;
- its settings load, and its judge is of a kind the hive knows;
- its runs are alive (its feed was written by a run within the last day);
- its README holds the entry line and, beside it, the warning of [architect.md](architect.md) ("A warning beside the
  line");
- its public page answers;
- it asks volunteers for no file or document (no need of the kind `file` or `document`; programs and resources the
  sandbox installs are fine): an architect may ask that of their bees, but such a project is not shown on the hive's
  page;
- it was not removed under this page (`hive/delisted.json`).

A project that stops passing a check leaves the page at its next build, and comes back once it passes again.

## The rules a listed project keeps

A listed project, its tasks and its files:

1. break no law, of the country of its architect or of the hive's;
2. hold or ask for no malicious code: nothing written to harm a machine, a person or a service, and nothing that
   gets past a protection (a licence check, a copy protection, an access control) it has no right to get past;
3. ask for no work on code, data or works the project has no right to use, change or publish;
4. collect no personal data beyond what the protocol records ([PRIVACY.md](../PRIVACY.md)), and ask no volunteer for
   any;
5. ask no volunteer to possess a file or program whose possession is unlawful where they live;
6. tell volunteers the truth: the project's page, README and tasks say what the work is for;
7. keep the hive's own rules: the warning beside the line, the judge that decides, the sandbox without network.

The project's architect answers for the project. The hive answers for its protocol and its list.

## How to report a listed project

Open an issue on `Bee-ruche/hive` titled « Report: owner/name », saying which rule above the project breaks and how to
see it. Do not paste personal data or illegal material in it: describe where it is. If the report itself is sensitive
(someone's personal data, a weakness of the hive), say only that you have a report about that project, and wait to be
given a private way.

## How a project is removed

The founder of the hive, or a person the founder names on this page, reads the report. If the project breaks a rule,
they add it to `hive/delisted.json` with the date and the rule, by a commit of this repository; the home page drops it
at its next build. The project is told, by an issue on its own repository, which rule and why.

A removal ends only the listing: the project's repository, its runs and its members are its own, and the hive touches
none of them. A removed project may ask again, by a pull request that removes its line from `hive/delisted.json` and
says what changed.

The person who decides removals today: the founder.
