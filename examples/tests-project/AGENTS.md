<!-- ARCHITECT: a hive bee does not read this file: the hive's entry guide has it leave unread every file named like an
     agent's instructions (docs/enter.md of https://github.com/Bee-ruche/hive). So what a bee needs goes in each task's
     words (hive/tasks.jsonl) and at the head of bee/check.sh; this page serves a person, or an assistant outside the
     hive. Replace the library, the paths and the numbers with yours (they are those of bee/tests/project.json), and
     keep it short. -->
# Working on this project

A small C library that evaluates integer expressions (`lib/`) and a driver (`bee/tests/driver.c`) that reads an input
on its standard input and prints the library's answer. A task asks for one new case file, `cases/<name>.case`, under
the name the task gives. Change no other file.

## Trying an input

Run everything in the project's sandbox, at the root of the clone. Its `/tmp` is emptied after each command, so make
the input and use it in one command:

    bee/sandbox/sans-docker.sh sh -c 'printf %s "1+2" > /tmp/in && sh bee/check.sh try /tmp/in'
    bee/sandbox/sans-docker.sh sh -c 'printf %s "1+2" > /tmp/in && sh bee/check.sh case /tmp/in my-name'
    bee/sandbox/sans-docker.sh sh bee/check.sh

The first shows the answer of the plain build and of the sanitized one, the second writes `cases/my-name.case` (the
input and the library's answer), the third replays every case of the tree.

## What the judge takes

The case file has one form, each line ending with one line feed, `n` and `m` counting bytes:

    input <n>
    <the n bytes of the input>
    answer <status> <m>
    <the m bytes of the answer>

The file is 8192 bytes at most, the answer 1024. It is taken when the library answers it as it says, when in one
function it covers at least 2 lines, or 2 branches, that no case of the tree covers, and when it kills a mutant of the
library that no case of the tree kills. A passing `bee/check.sh` says nothing of the last two, and does not count
`steps` (`bee/tests/project.json`): an input over it passes there and is refused by the judge. The whole rule:
`docs/tests-judge.md` of https://github.com/Bee-ruche/hive.
