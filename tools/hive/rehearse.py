#!/usr/bin/env python3
"""What tools/hive/launch.sh --rehearse reads in a project's clone, before any launch (docs/architect.md, "7. The first
run"): the project's file as the launch reads it, every workflow of the published branch as GitHub would parse it, the
judge check the launch waits for, and the project's sandbox recipe as the local bee's launcher reads it. Read only:
git cat-file and git ls-tree on the clone, nothing run, nothing written, no address asked.

    rehearse.py read --repo <clone> --project <owner/name> --published <branch> --published-commit <sha>
                     --branch <branch> --hive-commit <sha> --check <name> --pin <sha> --hive <owner/name>

Each line it prints is one of:
    OK <check>: <what was found>
    WRONG <check>: <what is wrong>: <how to mend it>
    CANNOT <check>: <why it cannot be read here>
    NOTE <check>: <what to know, no fault>
    FACT <key> <value>                (for launch.sh: kind, dockerfile, program)
It uses Python's standard library alone (no YAML module: the workflows are read by a reader of the YAML GitHub's
workflows are written in, below, which says where a file is not YAML GitHub would read). tools/hive/test_hive.py
(TestTheRehearsal) holds it."""

import json
import re
import subprocess
import sys

NO_COMMIT = "0" * 40
REPO_NAME = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?/[A-Za-z0-9._-]{1,100}\Z")  # --hive's shape (hive.py's own)
SHA = re.compile(r"[0-9a-f]{40}\Z")
PLAIN_COMMAND = re.compile(r"[ -~]{1,200}\Z")  # (hive.py's ONE_LINE: a check of another form, and no bee is given a task)
FILE_MOST = 1 << 20  # the most a workflow, the project's file or the sandbox's recipe may weigh to be read here
DEPTH_MOST = 64  # the deepest a workflow's nodes may nest here (GitHub's own workflows nest a few levels)
KNOWN_FAILURE = "bee/judge/known-failure"
# The reference judge check's first step reads hive.yml's two uses lines with this sed, strictly: one line each, written so,
# with nothing after the commit (no quote, no comment, no carriage return) (examples/project/.github/workflows/judge-check.yml).
# The hive is the one launch.sh read (--hive: its tools/hive/address, which hive_address reads beside it).
STRICT_USES = " *uses: {hive}/\\.github/workflows/{name}\\.yml@([0-9a-f]{{40}})"
# The launch lifts the pause by changing this one line of hive/project.json (launch.sh, step 5): it must be there once.
PAUSED_LINE = re.compile(r"[ \t]*\"paused\":[ \t]*true[ \t]*,?[ \t]*")
# The programs a task's files ask of the sandbox, by their suffix: any one of each group does.
BY_SUFFIX = {".c": "cc|gcc|clang|tcc", ".h": "cc|gcc|clang|tcc", ".cc": "c++|g++|clang++", ".cpp": "c++|g++|clang++",
             ".cxx": "c++|g++|clang++", ".hpp": "c++|g++|clang++", ".rs": "cargo|rustc", ".go": "go", ".py": "python3|python",
             ".js": "node", ".ts": "node", ".java": "javac", ".zig": "zig", ".hs": "ghc", ".ml": "ocaml|ocamlfind|dune"}
GUESSED = frozenset({".py", ".js", ".ts"})  # (a script's suffix suggests its interpreter, which the project may not run: a NOTE)
# The programs a check's script names that the sandbox must hold (a toolchain, a builder): words at a command's place.
TOOLCHAINS = frozenset("cc gcc clang c++ g++ clang++ make cmake ninja meson cargo rustc go python3 node npm lean lake "
                       "javac mvn gradle zig ghc cabal dune".split())
SHELL_WORDS = frozenset("then do else elif if while until exec time ! { } $".split())
PROGRAM = re.compile(r"[A-Za-z0-9][A-Za-z0-9._+-]{0,63}\Z")
PINNED = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/:-]*@sha256:[0-9a-f]{64}\Z")  # (local.sh's PINNED_RE)
SPACE = r"[ \t\n\r\x0b\x0c]"  # (bash's [[:space:]], in the C locale local.sh reads in)


def say(word, check, text):
    """One line: no character of control, and no mark that reorders what a terminal shows (a name the project wrote
    may hold either), each written ?."""
    print(re.sub(r"[\x00-\x1f\x7f-\x9f\u200e\u200f\u202a-\u202e\u2066-\u2069]", "?", f"{word} {check}: {text}"))


def shown(text, most=120):
    text = "".join(c if " " <= c <= "~" else "?" for c in str(text))
    return text if len(text) <= most else text[:most] + "..."


# ---- git, read only -----------------------------------------------------------------------------------------------------

def git(repo, *args):
    return subprocess.run(["git", "--no-pager", "-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false", "-C", repo, *args],
                          capture_output=True, timeout=120, stdin=subprocess.DEVNULL)


def blob(repo, commit, path):
    """The bytes of path at commit, or None where it is no plain file there (or weighs more than FILE_MOST)."""
    listed = git(repo, "ls-tree", "-z", "-l", commit, "--", path)
    if listed.returncode != 0 or not listed.stdout:
        return None
    meta = listed.stdout.split(b"\t", 1)[0].split()
    if len(meta) != 4 or meta[0] not in (b"100644", b"100755") or not meta[3].isdigit() or int(meta[3]) > FILE_MOST:
        return None
    read = git(repo, "cat-file", "blob", f"{commit}:{path}")
    return read.stdout if read.returncode == 0 else None


def entries(repo, commit, folder):
    """[(mode, path)] of every entry below folder at commit (recursively), or [] where there is none."""
    listed = git(repo, "ls-tree", "-r", "-z", commit, "--", folder)
    if listed.returncode != 0:
        return []
    found = []
    for item in listed.stdout.split(b"\0"):
        if b"\t" in item:
            meta, path = item.split(b"\t", 1)
            found.append((meta.split()[0].decode(), path.decode("utf-8", "replace")))
    return found


# ---- a reader of the YAML GitHub's workflows are written in ---------------------------------------------------------------

class YamlError(Exception):
    """Where a file is not YAML GitHub would read (unread False: GitHub refuses the whole workflow), or holds what this
    reader does not read (unread True: anchors, aliases, tags, complex keys; GitHub may read it, nothing is said)."""

    def __init__(self, line, message, unread=False):
        super().__init__(f"line {line}: {message}")
        self.line, self.message, self.unread = line, message, unread


class Reader:
    """Block mappings and sequences, block scalars (| and >), plain, single- and double-quoted scalars (on one line or
    several), flow sequences and mappings ([...], {...}); values are strings, lists, dicts or None. Errors as GitHub's
    YAML parser gives them: a tab in the indentation, a line indented otherwise than its neighbours, a key twice in a
    mapping, « : » followed by a space in a plain value, a quote never closed, a line that is neither a key nor an item."""

    def __init__(self, text):
        self.lines = text.split("\n")
        self.lines = [line[:-1] if line.endswith("\r") else line for line in self.lines]
        self.i = 0
        self.depth = 0  # (how deep the node being read is: DEPTH_MOST at most)

    def fail(self, message, line=None, unread=False):
        raise YamlError(self.i + 1 if line is None else line, message, unread)

    def significant(self, index):
        """(indent, content) of line index, or None for a blank or comment line."""
        line = self.lines[index]
        lead = len(line) - len(line.lstrip(" \t"))
        content = line[lead:].rstrip(" \t")
        if not content or content.startswith("#"):
            return None
        if "\t" in line[:lead]:
            raise YamlError(index + 1, "a tab in the indentation (YAML indents with spaces alone)")
        return lead, content

    def peek(self):
        while self.i < len(self.lines):
            found = self.significant(self.i)
            if found is not None:
                return found
            self.i += 1
        return None

    def document(self):
        first = self.peek()
        if first is None:
            self.fail("an empty file", line=1)
        if first[1] == "---" or first[1].startswith("--- "):
            if first[1] != "---":
                self.fail("content on the document's first line (---): not read", unread=True)
            self.i += 1
            first = self.peek()
            if first is None:
                self.fail("an empty document")
        if first[1].startswith("%"):
            self.fail("a directive (%): not read", unread=True)
        root = self.block(first[0])
        rest = self.peek()
        if rest is not None and rest == (0, "..."):  # (the document's end marker, and nothing after it)
            self.i += 1
            rest = self.peek()
        if rest is not None:
            if rest[1] in ("---", "..."):
                self.fail("more than one document in the file: GitHub reads a workflow as one")
            self.fail(f"a line out of place, indented {rest[0]} where nothing it can belong to is (its indentation)")
        if not isinstance(root, dict):
            self.fail("the file is not a mapping of keys (on:, jobs:, ...)", line=1)
        return root

    @staticmethod
    def is_item(content):
        return content == "-" or content.startswith("- ") or content.startswith("-\t")

    def block(self, indent):
        _, content = self.peek()
        self.deeper()
        try:
            return self.sequence(indent) if self.is_item(content) else self.mapping(indent)
        finally:
            self.depth -= 1

    def deeper(self, line=None):
        self.depth += 1
        if self.depth > DEPTH_MOST:
            self.fail(f"nested more than {DEPTH_MOST} levels deep: GitHub refuses a workflow nested so deep", line=line)

    def mapping(self, indent):
        found, lines = {}, {}
        while True:
            nxt = self.peek()
            if nxt is None or nxt[0] < indent:
                return found
            column, content = nxt
            if column == 0 and content in ("---", "..."):
                return found  # (the document ends: document() says what follows it)
            if column > indent:
                self.fail(f"indented {column} where the keys beside it are at {indent}")
            if self.is_item(content):
                if found:
                    self.fail("a « - » item among the keys of a mapping")
                self.fail("a « - » item where a key is expected")
            key, rest = self.key(content)
            if key in found:
                self.fail(f"the key {shown(key, 60)} is there twice in the same mapping (line {lines[key]} too): GitHub refuses the workflow")
            lines[key] = self.i + 1
            self.i += 1
            found[key] = self.value(rest, indent, in_mapping=True)

    def sequence(self, indent):
        items = []
        while True:
            nxt = self.peek()
            if nxt is None or nxt[0] < indent:
                return items
            column, content = nxt
            if column == 0 and content in ("---", "..."):
                return items
            if column > indent:
                self.fail(f"indented {column} where the items beside it are at {indent}")
            if not self.is_item(content):
                return items  # (a key at the same indentation: the mapping above this sequence goes on)
            after = content[1:].lstrip(" \t")
            if not after or after.startswith("#"):
                self.i += 1
                nested = self.peek()
                items.append(self.block(nested[0]) if nested is not None and nested[0] > indent else None)
                continue
            at = indent + len(content) - len(after)
            if self.is_item(after) or self.key(after, quiet=True) is not None:
                # (« - key: value » or « - - item »: a block that begins on the item's own line, at its column)
                self.lines[self.i] = " " * at + after
                items.append(self.block(at))
                continue
            self.i += 1
            items.append(self.value(after, indent))

    def key(self, content, quiet=False):
        """(key, the rest after « : ») of a mapping's line, or an error (None where quiet)."""
        if content.startswith("? ") or content == "?":
            if quiet:
                return None
            self.fail("a complex key (?): not read", unread=True)
        if content[0] in "\"'":
            try:
                value, end = self.quoted(content, 0)
            except YamlError:
                if quiet:
                    return None
                raise
            rest = content[end:].lstrip(" \t")
            if rest == ":" or rest.startswith(": ") or rest.startswith(":\t"):
                return value, rest[1:]
            if quiet:
                return None
            self.fail("a quoted text where a key is expected")
        if content[0] in "[{":
            if quiet:
                return None
            self.fail("a flow collection where a key is expected: not read", unread=True)
        cut = len(content)
        hashed = re.search(r"[ \t]#", content)
        if hashed:
            cut = hashed.start()
        head = content[:cut]
        found = re.search(r":(?=[ \t]|$)", head)
        if not found:
            if quiet:
                return None
            self.fail(f"a line that is neither « key: value » nor « - item »: {shown(content, 60)}")
        key = head[:found.start()].rstrip(" \t")
        if not key:
            if quiet:
                return None
            self.fail("an empty key")
        if key[0] in "&*!":
            if quiet:
                return None
            self.fail("an anchor, alias or tag on a key: not read", unread=True)
        return key, content[found.end():]

    def value(self, rest, indent, in_mapping=False):
        """The value after a key (rest) or an item's dash, the node's own indentation being indent; self.i is past its line."""
        line = self.i  # (the value's line, counted from 1)
        rest = rest.lstrip(" \t")
        if not rest or rest.startswith("#"):
            nxt = self.peek()
            if nxt is not None and (nxt[0] > indent or (in_mapping and nxt[0] == indent and self.is_item(nxt[1]))):
                return self.block(nxt[0])
            return None
        first = rest[0]
        if first in "|>":
            return self.scalar_block(rest, indent, line)
        if first in "&*!":
            self.fail("an anchor, an alias or a tag: not read", line=line, unread=True)
        if first in "@`":
            self.fail(f"a value that begins with {first}, which YAML keeps for itself: quote it", line=line)
        if first == "%":
            self.fail("a value that begins with %: quote it", line=line)
        if first in "[{":
            return self.flow(rest, line)
        if first in "\"'":
            return self.quoted_value(rest, indent, line)
        if self.is_item(rest):
            self.fail("a « - » item on a key's own line: put it on the next line, indented, or quote the text", line=line)
        text = self.plain(rest, line)
        # A plain value may go on over the lines indented further below it (folded, each joined with a space).
        while True:
            nxt = self.peek()
            if nxt is None or nxt[0] <= indent:
                return text
            column, content = nxt
            if self.is_item(content) or self.key(content, quiet=True) is not None:
                self.fail("a line indented under a plain value that reads as a key or an item (a value of one line is followed by "
                          "nothing indented; a script of several lines is written « run: | »)")
            self.i += 1
            text += " " + self.plain(content, self.i)

    def plain(self, text, line):
        hashed = re.search(r"[ \t]#", text)
        text = (text[:hashed.start()] if hashed else text).rstrip(" \t")
        if re.search(r":[ \t]", text) or text.endswith(":"):
            self.fail(f"« : » followed by a space in a plain value ({shown(text, 60)}): mapping values are not allowed there; quote "
                      "the value, or write it as a block (|)", line=line)
        return text

    def quoted(self, text, start):
        """(value, end) of the quoted scalar at text[start]: on one line only."""
        quote, i, out = text[start], start + 1, []
        while i < len(text):
            c = text[i]
            if quote == "'":
                if c == "'":
                    if text[i + 1:i + 2] == "'":
                        out.append("'")
                        i += 2
                        continue
                    return "".join(out), i + 1
            else:
                if c == "\\":
                    if i + 1 >= len(text):
                        break
                    nxt = text[i + 1]
                    out.append({"n": "\n", "t": "\t", "\"": "\"", "\\": "\\", "/": "/", "0": "\0", " ": " "}.get(nxt, nxt))
                    if nxt not in "nt\"\\/0 abefrvNLP_xuU":
                        raise YamlError(self.i + 1, f"an unknown escape \\{shown(nxt, 2)} in a double-quoted text")
                    i += 2
                    continue
                if c == "\"":
                    return "".join(out), i + 1
            out.append(c)
            i += 1
        raise YamlError(self.i + 1, "a quote not closed on its line")

    def quoted_value(self, rest, indent, line):
        text, joined = rest, 0
        while True:
            try:
                value, end = self.quoted(text, 0)
                break
            except YamlError as error:
                if "not closed" not in error.message:
                    raise YamlError(line, error.message)
                nxt = self.i < len(self.lines) and joined < 200
                if not nxt:
                    raise YamlError(line, "a quote never closed")
                text += " " + self.lines[self.i].strip(" \t")
                self.i += 1
                joined += 1
        after = text[end:].lstrip(" \t")
        if after and not after.startswith("#"):
            self.fail(f"text after a quoted value ({shown(after, 40)}): quote the whole value", line=line)
        return value

    def scalar_block(self, rest, indent, line):
        head = re.fullmatch(r"([|>])([+-]?)([1-9]?)([+-]?)[ \t]*(#.*)?", rest)
        if not head or (head.group(2) and head.group(4)):
            self.fail(f"a block's header {shown(rest, 20)} that is not « | » or « > » with its indicators", line=line)
        literal, explicit = head.group(1) == "|", head.group(3)
        body, width = [], int(explicit) + indent if explicit else None
        while self.i < len(self.lines):
            text = self.lines[self.i]
            if not text.strip(" "):
                body.append("")
                self.i += 1
                continue
            column = len(text) - len(text.lstrip(" "))
            if width is None:
                if column <= indent:
                    break
                width = column
            if column < width:
                if column > indent and text.strip(" ") and not text.strip(" ").startswith("#"):
                    self.fail(f"a line of the block indented {column}, less than the block's first line ({width}): the block ends there, and "
                              "this line belongs to nothing")
                break
            body.append(text[width:])
            self.i += 1
        while body and body[-1] == "":
            body.pop()
        return "\n".join(body) + "\n" if literal else " ".join(part for part in body if part) + "\n"

    def flow(self, rest, line):
        text, joined = rest, 0
        while True:
            depth, quote, i = 0, None, 0
            closed = None
            while i < len(text):
                c = text[i]
                if quote:
                    if c == quote:
                        if quote == "'" and text[i + 1:i + 2] == "'":
                            i += 1
                        else:
                            quote = None
                    elif quote == "\"" and c == "\\":
                        i += 1
                elif c in "\"'" and (i == 0 or text[i - 1] in " ,[{:"):
                    quote = c
                elif c in "[{":
                    depth += 1
                elif c in "]}":
                    depth -= 1
                    if depth == 0:
                        closed = i
                        break
                elif c == "#" and i > 0 and text[i - 1] in " \t":
                    break
                i += 1
            if closed is not None:
                break
            if self.i >= len(self.lines) or joined > 200:
                raise YamlError(line, "a flow collection ([...] or {...}) never closed")
            text = text[:i] if not quote and i < len(text) and text[i] == "#" else text
            text += " " + self.lines[self.i].strip(" \t")
            self.i += 1
            joined += 1
        after = text[closed + 1:].lstrip(" \t")
        if after and not after.startswith("#"):
            raise YamlError(line, f"text after a flow collection ({shown(after, 40)})")
        value, end = self.flow_node(text, 0, line)
        return value

    def flow_node(self, text, i, line):
        while i < len(text) and text[i] in " \t":
            i += 1
        if i >= len(text):
            raise YamlError(line, "a flow collection cut short")
        c = text[i]
        if c in "[{":
            self.deeper(line)
            try:
                return self.flow_collection(text, i, line, c)
            finally:
                self.depth -= 1
        return self.flow_scalar(text, i, line, c)

    def flow_collection(self, text, i, line, c):
        closing, items, pairs = "]" if c == "[" else "}", [], {}
        i += 1
        while True:
            while i < len(text) and text[i] in " \t":
                i += 1
            if i < len(text) and text[i] == closing:
                return (items if c == "[" else pairs), i + 1
            node, i = self.flow_node(text, i, line)
            while i < len(text) and text[i] in " \t":
                i += 1
            if c == "{":
                value = None
                if i < len(text) and text[i] == ":":
                    value, i = self.flow_node(text, i + 1, line) if text[i + 1:i + 2] not in (",", "}") else (None, i + 1)
                key = node if isinstance(node, str) else shown(node)
                if key in pairs:
                    raise YamlError(line, f"the key {shown(key, 60)} is there twice in the same mapping: GitHub refuses the workflow")
                pairs[key] = value
            else:
                items.append(node)
            while i < len(text) and text[i] in " \t":
                i += 1
            if i < len(text) and text[i] == ",":
                i += 1
                continue
            if i < len(text) and text[i] == closing:
                return (items if c == "[" else pairs), i + 1
            raise YamlError(line, f"a flow collection whose items are not separated by commas, near {shown(text[i:i + 20], 20)}")

    def flow_scalar(self, text, i, line, c):
        if c in "\"'":
            saved = self.i
            self.i = line - 1
            try:
                value, end = self.quoted(text, i)
            finally:
                self.i = saved
            return value, end
        if c in "&*!":
            raise YamlError(line, "an anchor, an alias or a tag: not read", unread=True)
        start = i
        while i < len(text) and text[i] not in ",[]{}" and not (text[i] == ":" and text[i + 1:i + 2] in (" ", ",", "]", "}", "")):
            i += 1
        word = text[start:i].strip(" \t")
        if not word:
            raise YamlError(line, f"an empty item in a flow collection, near {shown(text[start:start + 20], 20)}")
        return word, i


def read_yaml(text):
    """The workflow's mapping, read as GitHub's parser reads it (Reader), or YamlError."""
    return Reader(text).document()


# ---- what the workflows hold ----------------------------------------------------------------------------------------------

def glob_match(pattern, name):
    """GitHub's branch and path filters: * any run of characters but /, ** any, ? one character but /. Matched without
    a regular expression (whose backtracking a pattern of many stars makes endless): the positions of the name each
    token of the pattern may end at, a set, in time bounded by their two lengths' product. A run of stars is one token
    (** where it holds two or more)."""
    tokens, i = [], 0
    while i < len(pattern):
        if pattern[i] == "*":
            run = i
            while i < len(pattern) and pattern[i] == "*":
                i += 1
            tokens.append("**" if i - run >= 2 else "*")
        else:
            tokens.append(pattern[i])
            i += 1
    at = {0}
    for token in tokens:
        if token == "**":
            at = set(range(min(at), len(name) + 1))
        elif token == "*":
            reached = set()
            for start in sorted(at):
                end = start
                reached.add(end)
                while end < len(name) and name[end] != "/" and end + 1 not in reached:
                    end += 1
                    reached.add(end)
            at = reached
        elif token == "?":
            at = {position + 1 for position in at if position < len(name) and name[position] != "/"}
        else:
            at = {position + 1 for position in at if position < len(name) and name[position] == token}
        if not at:
            return False
    return len(name) in at


def filtered(patterns, name):
    """Whether name passes a list of GitHub's patterns (a pattern that begins with ! takes a match back), in order."""
    if isinstance(patterns, str):
        patterns = [patterns]
    if not isinstance(patterns, list):
        return None
    match = False
    for pattern in patterns:
        if not isinstance(pattern, str):
            return None
        if pattern.startswith("!"):
            if glob_match(pattern[1:], name):
                match = False
        elif glob_match(pattern, name):
            match = True
    return match


def triggers_of(workflow):
    on = workflow.get("on", workflow.get("true"))
    if isinstance(on, str):
        return {on: None}
    if isinstance(on, list):
        return {item: None for item in on if isinstance(item, str)}
    return on if isinstance(on, dict) else {}


def event_reaches(event, branch, path, branches_key):
    """(True or False, why) whether an event's filters (push: branches; pull_request: its base) let a change of path on
    branch start the workflow."""
    if event is None:
        return True, ""
    if not isinstance(event, dict):
        return False, "its filters do not read as a mapping"
    branches, ignored = event.get("branches"), event.get("branches-ignore")
    if branches is not None:
        passed = filtered(branches, branch)
        if not passed:
            return False, f"its branches filter leaves {branch} out"
    if ignored is not None and filtered(ignored, branch):
        return False, f"its branches-ignore filter takes {branch} out"
    if branches_key == "push" and branches is None and ignored is None and event.get("tags") is not None:
        return False, "it names tags alone: a push of a branch starts nothing"
    paths, unpaths = event.get("paths"), event.get("paths-ignore")
    if paths is not None and not filtered(paths, path):
        return False, f"its paths filter leaves {path} out"
    if unpaths is not None and filtered(unpaths, path):
        return False, f"its paths-ignore filter takes {path} out"
    types = event.get("types")
    if branches_key == "pull_request" and types is not None:
        listed = [types] if isinstance(types, str) else types if isinstance(types, list) else None
        if listed is None or not all(isinstance(item, str) for item in listed):
            return False, "its types are not a list of event types"
        if not {"opened", "synchronize"} <= set(listed):
            return False, "its types leave out opened or synchronize"
    return True, ""


def read_only(permissions):
    """None when the permissions given write nothing; else the words of what they write."""
    if permissions is None:
        return None
    if isinstance(permissions, str):
        return None if permissions in ("read-all", "") else permissions
    if isinstance(permissions, dict):
        writes = [f"{key}: {value}" for key, value in permissions.items() if value not in ("read", "none")]
        return ", ".join(writes) or None
    return "a value that does not read"


def steps_of(job):
    """The steps of a job, a list of mappings ([] where it holds none, or no list)."""
    steps = job.get("steps")
    return [step for step in steps if isinstance(step, dict)] if isinstance(steps, list) else []


def hive_checkouts(job, hive):
    """[ref] of each step of the job that checks out the hive (actions/checkout with repository: `hive`, in any case)."""
    refs = []
    for step in steps_of(job):
        if not isinstance(step, dict):
            continue
        uses, given = step.get("uses"), step.get("with") or {}
        if isinstance(uses, str) and uses.lower().startswith("actions/checkout@") and isinstance(given, dict) \
                and str(given.get("repository", "")).lower() == hive.lower():
            refs.append(str(given.get("ref") or ""))
    return refs


def check_workflows(files, published, check, pin, hive_yml, known_held, hive):
    """[(word, check, text)] of every workflow of the published branch (files: [(path, text)]) and of the judge check the
    launch waits for (the jobs named check): read as YAML, its triggers, its name, its pin, its permissions, the
    reference's reading of hive.yml, its known failure."""
    lines, read, unread = [], [], []
    for path, text in files:
        try:
            read.append((path, read_yaml(text), text))
        except RecursionError:
            lines.append(("WRONG", "workflow-yaml", f"{path}: nested too deep: GitHub refuses it; mend it in {published}"))
        except YamlError as error:
            if error.unread:
                unread.append(path)
                lines.append(("CANNOT", "workflow-yaml", f"{path} {error}: this reading cannot tell whether GitHub reads it"))
            else:
                lines.append(("WRONG", "workflow-yaml", f"{path} {error}. GitHub refuses the whole workflow: mend that line in {published}"))
    for path, workflow, _ in read:
        if not isinstance(workflow.get("jobs"), dict) or not workflow["jobs"]:
            lines.append(("WRONG", "workflow-yaml", f"{path} holds no jobs: mapping: GitHub refuses it; give it its jobs"))
        elif not triggers_of(workflow):
            lines.append(("WRONG", "workflow-yaml", f"{path} holds no on: (its events): GitHub refuses it; give it its events"))
    if not [line for line in lines if line[1] == "workflow-yaml"]:
        lines.append(("OK", "workflow-yaml", f"{len(read)} workflow(s) of {published} read as YAML GitHub reads: "
                      + ", ".join(path.rpartition("/")[2] for path, _, _ in read)))
    named, hives = [], []
    for path, workflow, text in read:
        jobs = workflow.get("jobs") if isinstance(workflow.get("jobs"), dict) else {}
        for key, job in jobs.items():
            if not isinstance(job, dict):
                continue
            name = job.get("name") if isinstance(job.get("name"), str) else key
            if hive_checkouts(job, hive):
                hives.append((path, key, name))
            if name == check or (isinstance(job.get("name"), str) and "${{" in job["name"] and key == check):
                named.append((path, workflow, text, key, job, name))
    if not named:
        found = "; ".join(f"{path}, job {key}, named {shown(name, 60)}" for path, key, name in hives) or "none"
        mend = (f"name that job {check} (its key, or name: {check}), or give the launch --check with the name it has"
                if hives else f"copy the reference judge check (examples/project/.github/workflows/judge-check.yml) to {published}")
        lines.append(("WRONG", "check-name", f"no job of a workflow of {published} is named {check}, the check the launch waits for (jobs that check out "
                      f"{hive}: {found}): the launch would wait 30 minutes for a check that never comes: {mend}"))
        return lines
    for path, workflow, text, key, job, name in named[:3]:
        where = f"{path}, job {key}"
        if "${{" in str(job.get("name", "")):
            lines.append(("CANNOT", "check-name", f"{where} is named by an expression ({shown(job['name'], 60)}): this reading cannot tell the check's name"))
        elif isinstance(job.get("strategy"), dict) and job["strategy"].get("matrix") is not None:
            lines.append(("WRONG", "check-name", f"{where} runs a matrix: GitHub names each of its checks {check} (and the matrix's values), never "
                          f"{check} alone: give the judge check no matrix"))
        else:
            lines.append(("OK", "check-name", f"{where} is named {check}, the check the launch waits for"))
        refs = hive_checkouts(job, hive)
        if not refs:
            lines.append(("WRONG", "check-pin", f"{where} does not check out {hive}: the check named {check} does not judge with the hive "
                          f"(the reference's second checkout: repository: {hive}, ref: the pin)"))
        else:
            ref = refs[0].strip()
            if ref == pin:
                lines.append(("OK", "check-pin", f"{where} checks out {hive} at {pin}, the pin of hive.yml"))
            elif ref == NO_COMMIT:
                lines.append(("WRONG", "check-pin", f"{where} checks out {hive} at the forty zeros: write the pin, {pin}, in their place"))
            else:
                lines.append(("WRONG", "check-pin", f"{where} checks out {hive} at {shown(ref or 'no ref', 60)}, and hive.yml runs {pin}: the "
                              f"three lines name the same commit; write {pin}"))
        triggers = triggers_of(workflow)
        for event, branch_of, what in (("push", published, f"the push of {published}, which the launch waits for"),
                                       ("pull_request", published, "the pause's pull request (it changes hive/project.json alone), which the launch waits for")):
            if event not in triggers:
                lines.append(("WRONG", "check-events", f"{path} does not run on {event}: no check would come on {what}, and the launch would wait "
                              f"30 minutes; give its on: {event}:" + (f" (branches: [{published}, ...] or none)" if event == "push" else "")))
                continue
            ok, why = event_reaches(triggers[event], branch_of, "hive/project.json", event)
            if not ok:
                lines.append(("WRONG", "check-events", f"{path} on {event}: {why}: no check would come on {what}; take that filter out, or let "
                              f"{published} and hive/project.json in"))
            else:
                lines.append(("OK", "check-events", f"{path} runs on {event} for {published}"))
        condition = job.get("if")
        if isinstance(condition, str) and re.fullmatch(r"\s*(false|\$\{\{\s*false\s*\}\})\s*", condition, re.I):
            lines.append(("WRONG", "check-events", f"{where} has « if: {shown(condition, 30)} »: GitHub skips it at every run, and a job skipped is no "
                          "green check: the launch would wait for it in vain; take that line out"))
        elif condition is not None:
            lines.append(("NOTE", "check-events", f"{where} has an if: ({shown(condition, 60)}): a job it skips is no green check for the launch"))
        top, own = workflow.get("permissions"), job.get("permissions")
        if top is None and own is None:
            lines.append(("WRONG", "check-permissions", f"{path} names no permissions: its token would get what the repository gives by default; "
                          "write at its top « permissions: » with « contents: read » alone"))
        else:
            writes = [w for w in (read_only(top), read_only(own)) if w]
            if writes:
                lines.append(("WRONG", "check-permissions", f"{where} is given {shown('; '.join(writes), 80)}: the judge check reads alone; give it "
                              "« contents: read » and nothing else"))
            else:
                lines.append(("OK", "check-permissions", f"{where} reads alone"))
        runs_on = str(job.get("runs-on", ""))
        if re.search(r"windows|macos", runs_on, re.I):
            lines.append(("WRONG", "check-runner", f"{where} runs on {shown(runs_on, 40)}: the judge runs on Linux alone (ubuntu-24.04, as the reference)"))
        scripts = "\n".join(str(step.get("run", "")) for step in steps_of(job))
        if "hive.yml" in scripts and "run\\.yml@" in scripts:
            # (the reference's first step: hive.yml's two uses lines read with a strict sed, one line each, nothing after)
            wrongs = []
            for name, pattern in ((name, re.compile(STRICT_USES.format(hive=re.escape(hive), name=name))) for name in ("run", "next")):
                found = [m.group(1) for m in (pattern.fullmatch(line) for line in hive_yml.split("\n")) if m]
                if found != [pin]:
                    wrongs.append(f"{name}.yml: " + (f"{len(found)} lines read" if len(found) != 1 else f"it reads {found[0]}"))
            if wrongs:
                lines.append(("WRONG", "check-pin", f"{where} reads hive.yml's uses lines as the reference does, strictly (one line each, "
                              f"« uses: {hive}/.github/workflows/run.yml@<forty hexadecimal digits> » with nothing after, no quote, no "
                              f"comment, no carriage return), and finds otherwise ({'; '.join(wrongs)}): write both lines so, at {pin}"))
            else:
                lines.append(("OK", "check-pin", f"{where} reads hive.yml's two uses lines at {pin}, as its first step will"))
        if KNOWN_FAILURE in scripts:
            if known_held:
                lines.append(("OK", "known-failure", f"{published} holds {KNOWN_FAILURE}/ and the words of {KNOWN_FAILURE}.reason, which {where} lays "
                              "over the tip"))
            else:
                lines.append(("WRONG", "known-failure", f"{where} lays {KNOWN_FAILURE}/ over the tip, and {published} holds no such folder, or no words in "
                              f"{KNOWN_FAILURE}.reason: the check would fail; write the known failure and its reason (docs/common-judge.md)"))
    return lines


# ---- the sandbox's recipe, as the local bee's launcher reads it (tools/hive/local.sh, dockerfile_held) ---------------------

def dockerfile_lines(data):
    """The refusals the local bee's launcher makes of the project's bee/sandbox/Dockerfile before it builds it
    (tools/hive/local.sh, dockerfile_held, ported line for line, so that none waits for the first bee): its bytes (no
    byte order mark, no byte of control but the tab, the line's end and a carriage return right before it, nothing
    beyond ASCII but in a comment line), no « # syntax= » or « # escape= » line, no JSON form, no cache mounted (read once
    quotes and backslashes are taken out: BuildKit takes them out of an option's word), no mount named through a
    variable, and every image it takes (FROM, --from= and a mount's from= on any instruction) scratch, an earlier stage
    or one pinned by its digest. Lines are joined as BuildKit joins them (a line ending in two backslashes is complete);
    a line of a heredoc's body is read as an instruction too, but names no stage; a heredoc's delimiter is a plain word;
    and every line whose first word is FROM is held on its own. [what], in the launcher's order."""
    found = []
    if data.startswith(b"\xef\xbb\xbf"):
        found.append("it begins with a byte order mark")
    if re.search(rb"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", data) or re.search(rb"\r[^\n]", data):
        found.append("it holds a byte of control (a vertical tab, a form feed, a carriage return within a line)")
    if any(re.search(rb"[\x80-\xff]", line) for line in data.split(b"\n") if not re.match(rb"[ \t\r\x0b\x0c]*#", line)):
        found.append("a character beyond ASCII outside a comment line")
    text = data.decode("latin-1")
    raw = text.split("\n")
    if raw and raw[-1] == "":
        raw.pop()  # (read -r takes a last line without its end, never an empty one after the last end)
    # (Each line read, with its kind: L an instruction, B one that begins in a heredoc's body, P a line whose first word
    # is FROM within another, held on its own.)
    lines, logical, going, bodies, began = [], "", False, [], False
    for line in raw:
        line = line[:-1] if line.endswith("\r") else line
        if re.match(SPACE + r"*(#|//)" + SPACE + r"*(syntax|escape)" + SPACE + r"*=", line, re.I):
            found.append("a « # syntax= » or « # escape= » line (a frontend of its own, or another escape character)")
        here = bool(bodies)
        if bodies and (line.lstrip("\t") if bodies[0][0] else line) == bodies[0][1]:
            bodies.pop(0)  # (the line that is the body's delimiter, tabs first dropped for « <<- », as BuildKit ends it)
        if going and re.match(r"[ \t]*from([ \t\\]|\Z)", line, re.I):
            lines.append(("P", line))
        if going and re.fullmatch(SPACE + r"*(#.*)?", line, re.S):
            continue
        if not going and re.match(SPACE + r"*#", line):
            continue
        if not going:
            began = here
        continued = re.fullmatch(r"(.*[^\\])\\[ \t]*", line, re.S)
        if continued or re.fullmatch(r"\\[ \t]*", line):
            logical, going = logical + (continued.group(1) if continued else ""), True
            continue
        logical += line
        lines.append(("B" if began else "L", logical))
        if not began:
            for word in re.split(r"[ \t\n]+", logical):
                opened = re.fullmatch(r"[0-9]*<<(-?)([^<]*)", word)
                if not opened or not opened.group(2):
                    continue
                name = opened.group(2)
                if len(name) >= 3 and name[0] == name[-1] and name[0] in "'\"":
                    name = name[1:-1]
                if re.fullmatch(r"[A-Za-z0-9_.-]+", name):
                    bodies.append((bool(opened.group(1)), name))
                else:
                    found.append(f"a heredoc whose delimiter ({shown(opened.group(2), 80)}) is not a plain word (letters, digits and . _ -, "
                                 "between quotes or not)")
        logical, going = "", False
    if going:
        lines.append(("B" if began else "L", logical))
    first = next((line for kind, line in lines if kind != "P" and not re.fullmatch(SPACE + "*", line)), "")
    if re.match(SPACE + r"*\{", first):
        found.append("it begins with « { » (a JSON form, which may name a frontend of its own)")
    stages = set()

    def held(image):
        return image.lower() == "scratch" or image.lower() in stages or PINNED.fullmatch(image) is not None
    for kind, line in lines:
        line = re.sub(r"[\"'\\]", "", line)
        if "type=cache" in line.lower() or re.search(r"--mount=[^ \t\n\r\x0b\x0c]*\$", line, re.I):
            found.append("a cache mounted (RUN --mount=type=cache, a cache shared by every project's build), or a mount named through a variable")
        words = [word for word in re.split(r"[ \t\n]+", line) if word]
        if not words:
            continue
        if words[0].lower() == "from":
            i = 1
            while i < len(words) and words[i].startswith("--"):
                i += 1
            image = words[i] if i < len(words) else ""
            if not held(image):
                found.append(f"FROM {shown(image, 80)}, neither scratch, nor an earlier stage, nor an image pinned by its digest "
                             "(name@sha256:<64 hexadecimal digits>)")
            if kind == "L" and i + 2 < len(words) and words[i + 1].lower() == "as" and words[i + 2]:
                stages.add(words[i + 2].lower())
            continue
        for word in words:
            if not word.startswith("--"):
                continue
            value = ""
            if word.lower().startswith("--from="):
                value = word.split("=", 1)[1]
            elif word.lower().startswith("--mount="):
                for item in word.split("=", 1)[1].split(","):
                    if item.lower().startswith("from="):
                        value = item.split("=", 1)[1]
            if value and not re.fullmatch(r"[0-9]+", value) and not held(value):
                found.append(f"{shown(words[0], 20)} from {shown(value, 80)}, neither an earlier stage nor an image pinned by its digest "
                             "(name@sha256:<64 hexadecimal digits>)")
    return found


def programs_of(repo, commit, config, tasks):
    """The groups of programs (any one of each: « cc|gcc|clang ») the sandbox must hold: those the project's needs name,
    the check's own command and the toolchains its script names, and those the tasks' files ask by their suffix (a
    suffix of GUESSED written with a « + » first: what it suggests, said as a NOTE where it is missing)."""
    groups = []

    def add(group):
        if group and group not in groups and group.lstrip("+") not in groups and all(PROGRAM.match(p) for p in group.lstrip("+").split("|")):
            groups.append(group)
    needs = config.get("needs")
    for need in needs if isinstance(needs, list) else []:
        if isinstance(need, dict) and need.get("kind") == "program" and isinstance(need.get("name"), str):
            add(need["name"])
    check = config.get("check") if isinstance(config.get("check"), str) else ""
    words = check.replace("{unit}", "unit").split()
    script = None
    if words:
        if words[0] in ("sh", "bash") and len(words) > 1:
            add(words[0])
            script = words[1]
        elif "/" in words[0]:
            script = words[0]
        else:
            add(words[0])
    if script:
        data = blob(repo, commit, re.sub(r"\A(?:\./+)+", "", script))  # (« ./ » alone taken off: ./.ci/x is .ci/x)
        if data is not None:
            first = data.split(b"\n", 1)[0].decode("utf-8", "replace")
            shebang = re.match(r"#!\s*(?:/usr/bin/env\s+)?(\S+)", first)
            if shebang:
                add(shebang.group(1).rpartition("/")[2])
            text = data.decode("utf-8", "replace")
            # (a toolchain the script probes for, command -v cc, which clang, is one it may do without: a guess)
            probed = set(re.findall(r"\b(?:command\s+-v|which|type|hash)\s+([A-Za-z0-9][A-Za-z0-9._+-]*)", text))
            for line in text.split("\n"):
                code = line.split("#", 1)[0]
                for segment in re.split(r"[;&|()`]", code):  # (each command of the line: its first word, past the keywords and assignments)
                    words = segment.split()
                    while words and (words[0] in SHELL_WORDS or re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*=\S*", words[0])):
                        words = words[1:]
                    if words and words[0] in TOOLCHAINS:
                        add(("+" if words[0] in probed else "") + words[0])
    for _, task in sorted(tasks.items()):
        if task.get("closed"):
            continue
        files = task.get("files")
        for path in files if isinstance(files, list) else []:
            if isinstance(path, str):
                suffix = "." + path.rpartition(".")[2].lower() if "." in path.rpartition("/")[2] else ""
                add(("+" if suffix in GUESSED and BY_SUFFIX[suffix] not in groups else "") + BY_SUFFIX[suffix] if suffix in BY_SUFFIX else "")
    return groups


def read_tasks(repo, commit, config):
    path = config.get("tasks") if isinstance(config.get("tasks"), str) else "hive/tasks.jsonl"
    data = blob(repo, commit, path)
    tasks = {}
    if data is None:
        return tasks
    for line in data.decode("utf-8", "replace").split("\n"):
        line = line.strip()
        if not line:
            continue
        try:
            task = json.loads(line)
        except ValueError:
            continue
        if isinstance(task, dict) and isinstance(task.get("id"), str):
            tasks[task["id"]] = task
    return tasks


# ---- the whole reading ---------------------------------------------------------------------------------------------------

def part(name, step, *given):
    """One part of the reading, step(*given), its value or None: a part that cannot go on (git not answering in its
    time, a file this reading does not survive) is said, as CANNOT or WRONG, and the others go on."""
    try:
        return step(*given)
    except subprocess.TimeoutExpired:
        say("CANNOT", name, "git did not answer in its time on the clone: this part is not read here")
    except RecursionError:
        say("WRONG", name, "a file of this part is nested too deep: GitHub refuses it; mend it")
    except Exception as error:  # (a file this reading did not foresee: said, never taken as read)
        say("WRONG", name, f"this reading stopped on it ({type(error).__name__}: {shown(error, 100)}): read the part's files, and mend what they hold "
            "otherwise than the hive's files say")
    return None


def read(args):
    config = part("project-file", read_project, args)
    part("workflow-yaml", read_workflows, args)
    part("sandbox", read_sandbox, args, config)


def read_project(args):
    repo = args.repo
    raw = blob(repo, args.published_commit, "hive/project.json")
    config = None
    if raw is None:
        say("WRONG", "project-file", f"{args.published} holds no hive/project.json as a plain file: your AI writes it")
    else:
        try:
            config = json.loads(raw.decode("utf-8"))
        except (ValueError, UnicodeDecodeError) as error:
            say("WRONG", "project-file", f"hive/project.json on {args.published} is not JSON ({type(error).__name__}: {shown(error, 80)}): mend it")
        if config is not None and not isinstance(config, dict):
            say("WRONG", "project-file", "hive/project.json is not a JSON object")
            config = None
    if config is not None:
        said = [(key, config.get(key), want) for key, want in (("repo", args.project), ("published", args.published), ("branch", args.branch))]
        wrong = [f"{key} {shown(value, 60)!r}, not {want!r}" for key, value, want in said
                 if not (isinstance(value, str) and (value.lower() == want.lower() if key == "repo" else value == want))
                 and not (key == "branch" and value is None and want == "main")]
        if wrong:
            say("WRONG", "project-file", f"hive/project.json on {args.published} says {'; '.join(wrong)}: the launch reads them back after its push and "
                "stops there; write them so, or launch with the names it says")
        else:
            say("OK", "project-file", f"hive/project.json names {args.project}, published {args.published}, branch {args.branch}")
        paused = [line for line in raw.decode("utf-8", "replace").replace("\r\n", "\n").split("\n") if PAUSED_LINE.fullmatch(line)]
        if config.get("paused") is not True or len(paused) != 1:
            say("WRONG", "paused", "hive/project.json does not hold one line « \"paused\": true » alone, which the launch changes to false by a pull "
                "request of its own (its step 5): write it so, on a line of its own")
        else:
            say("OK", "paused", "hive/project.json holds « \"paused\": true » on a line of its own, which the launch lifts")
    return config


def read_workflows(args):
    repo = args.repo
    listed = git(repo, "ls-tree", "-z", "--name-only", args.published_commit, ".github/workflows/")
    names = [n.decode("utf-8", "replace") for n in listed.stdout.split(b"\0") if n] if listed.returncode == 0 else []
    files, held = [], True
    for path in names:
        if not re.fullmatch(r"\.github/workflows/[A-Za-z0-9._-]{1,100}\.ya?ml", path):
            continue
        data = blob(repo, args.published_commit, path)
        if data is None:
            say("WRONG", "workflow-yaml", f"{shown(path)} is no plain file of 1 MB at most: the launch lists it, GitHub may not read it")
            continue
        try:
            files.append((path, data.decode("utf-8")))
        except UnicodeDecodeError:
            say("WRONG", "workflow-yaml", f"{shown(path)} is not UTF-8 text: GitHub refuses it")
    hive_yml = (blob(repo, args.published_commit, ".github/workflows/hive.yml") or b"").decode("utf-8", "replace")
    reason = blob(repo, args.published_commit, KNOWN_FAILURE + ".reason") or b""
    held = bool(reason.strip()) and any(mode.startswith("100") for mode, _ in entries(repo, args.published_commit, KNOWN_FAILURE))
    for word, check, text in check_workflows(files, args.published, args.check, args.pin, hive_yml, held, args.hive):
        say(word, check, text)


def read_sandbox(args, config):
    """The sandbox, from the hive's branch's tip, where a bee starts."""
    repo = args.repo
    tip_config = config
    tip_raw = blob(repo, args.hive_commit, "hive/project.json")
    if tip_raw is not None:
        try:
            tip_config = json.loads(tip_raw.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            pass
    tip_config = tip_config if isinstance(tip_config, dict) else {}
    judge = tip_config.get("judge") if isinstance(tip_config.get("judge"), dict) else {}
    kind = judge.get("kind", "common") if isinstance(judge.get("kind", "common"), str) else "common"
    print(f"FACT kind {kind if re.fullmatch(r'[a-z]{1,20}', kind) else 'unknown'}")
    sandbox = entries(repo, args.hive_commit, "bee/sandbox")
    has_file = any(path == "bee/sandbox/Dockerfile" for _, path in sandbox)
    proof = blob(repo, args.hive_commit, "bee/proof/project.json") is not None
    if not has_file:
        if proof:
            say("OK", "sandbox", f"{args.branch} holds no bee/sandbox/Dockerfile and its judge is of the proof kind: the bees use the hive's proof "
                "checker")
        else:
            say("WRONG", "sandbox", f"{args.branch} holds no bee/sandbox/Dockerfile: a bee on a machine with Docker has no sandbox's image to run "
                "the project's code in; write it, with what the tasks need (a compiler, a toolchain)")
        print("FACT dockerfile none")
        return
    odd = [path for mode, path in sandbox if mode not in ("100644", "100755")]
    data = blob(repo, args.hive_commit, "bee/sandbox/Dockerfile")
    found = ([f"bee/sandbox holds {shown(odd[0], 80)}, no plain file (a link or a submodule)"] if odd else []) \
        + (["bee/sandbox/Dockerfile weighs more than 1 MB"] if data is None else dockerfile_lines(data))
    if found:
        say("WRONG", "sandbox", f"the local bee's launcher would refuse bee/sandbox/Dockerfile on {args.branch}: {'; '.join(found[:3])}: mend it "
            "(docs/join.md, what the launcher refuses)")
        print("FACT dockerfile refused")
        return
    print("FACT dockerfile ok")
    tasks = read_tasks(repo, args.hive_commit, tip_config)
    for group in programs_of(repo, args.hive_commit, tip_config, tasks):
        print(f"FACT guess {group[1:]}" if group.startswith("+") else f"FACT program {group}")
    # The project's check, which every bee runs on its work before it submits, asked of the tip itself (rehearse.sh runs it).
    check, needs = tip_config.get("check"), tip_config.get("needs")
    if not isinstance(check, str) or not check.strip():
        return
    # (as the hive reads it: a task's unit in its place, the longest of the open tasks')
    units = [task["options"].get("unit") for task in tasks.values() if isinstance(task.get("options"), dict) and not task.get("closed")]
    unit = max((name for name in units if isinstance(name, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,39}", name)), key=len, default="")
    if not PLAIN_COMMAND.match(check.replace("{unit}", unit)):
        say("WRONG", "worker-check", f"hive/project.json's check{' with the unit of a task in it' if '{unit}' in check else ''} is not one line of "
            f"printable ASCII, 200 characters at most, so no bee would be given a task: {shown(check, 80)}")
    elif kind == "proof":
        say("NOTE", "worker-check", f"« {shown(check, 80)} » is not run here: the open statements have no proof yet, so it refuses them. Run it in the "
            "sandbox's image for a file whose statements are all proved")
    elif "{unit}" in check:
        say("NOTE", "worker-check", f"« {shown(check, 80)} » is not run here: the units still to be written would not pass it. Run it in the sandbox's "
            "image for each unit the tip already answers")
    elif any(isinstance(need, dict) and need.get("kind") in ("file", "document") for need in (needs if isinstance(needs, list) else [])):
        say("NOTE", "worker-check", f"« {shown(check, 80)} » is not run here: it may read the files of the project's needs, which the launcher fetches "
            "on a bee's machine")
    else:
        print(f"FACT check {check}")


WHOLE_SECONDS = 120  # the longest the whole reading may take (bound): it bounds itself, on every system


def bound(seconds):
    """Ends this process after `seconds`, whatever it is doing (a thread's timer, as Windows has no alarm signal): on
    stderr the reason, exit code 124, as timeout gives; git's own calls are bounded besides (git, timeout=120)."""
    import os
    import threading

    def end():
        sys.stderr.write(f"rehearse.py: not done within {seconds} seconds (a file it reads without end)\n")
        sys.stderr.flush()
        os._exit(124)
    timer = threading.Timer(seconds, end)
    timer.daemon = True
    timer.start()
    return timer


def main(argv):
    import argparse
    bound(WHOLE_SECONDS)
    parser = argparse.ArgumentParser(prog="rehearse.py")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("read")
    for name in ("repo", "project", "published", "published-commit", "branch", "hive-commit", "check", "pin", "hive"):
        p.add_argument("--" + name, required=True)
    args = parser.parse_args(argv)
    for name in ("published_commit", "hive_commit", "pin"):
        if not SHA.fullmatch(getattr(args, name)):
            parser.error(f"--{name.replace('_', '-')}: a commit's full id")
    if not REPO_NAME.fullmatch(args.hive) or set(args.hive.partition("/")[2]) <= {"."}:
        parser.error("--hive: the hive's repository, as owner/name")
    read(args)


if __name__ == "__main__":
    # (rehearse.sh reads these lines: a Windows Python would end each with CR LF, and « ok » would no longer be « ok »)
    sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    main(sys.argv[1:])
