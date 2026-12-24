<!-- ARCHITECT: every volunteer's assistant reads this file. Replace the library, the paths and the numbers with yours
     (they are those of bee/tests/project.json), and keep it short. -->
# Working on this project

A small C library that evaluates integer expressions (`lib/`) and a driver (`bee/tests/driver.c`) that reads an input
on its standard input and prints the library's answer. A task asks for one new case file, `cases/<name>.case`, under
the name the task gives. Change no other file.

## Trying an input

Work in the project's sandbox (`bee/sandbox/Dockerfile`), at the root of the clone. Make the input under `/tmp`, byte
for byte (`printf '1+2' > /tmp/in`), then:

    sh bee/check.sh try /tmp/in             the answer, from the plain build and the sanitized one
    sh bee/check.sh case /tmp/in my-name    writes cases/my-name.case: the input and the library's answer
    sh bee/check.sh                         replays every case of the tree

## What the judge takes

The case file has one form, each line ending with one line feed, `n` and `m` counting bytes:

    input <n>
    <the n bytes of the input>
    answer <status> <m>
    <the m bytes of the answer>

The file is 8192 bytes at most, the answer 1024. It is taken when the library answers it as it says, when in one
function it covers at least 2 lines, or 2 branches, that no case of the tree covers, and when it kills a mutant of the
library that no case of the tree kills. A passing `bee/check.sh` says only the first. The whole rule:
`docs/tests-judge.md` of https://github.com/Bee-ruche/hive.
