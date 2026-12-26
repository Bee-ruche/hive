#!/bin/sh
# The tests kind's own commands, run in the judge's containers (docs/tests-judge.md, tools/judge/tests/tests.py). The
# registry's file, mounted read-only: never the project's, never a candidate's. The judge image holds gcc, gcov and a
# POSIX shell, and no full Python: this file builds and plays, and writes files of plain lines and gcov's own JSON;
# every decision is taken on the host, by tests.py, from what it reads back (bounded, through reading.read_output).
#
#   sh tests_play.sh build SRC PLAN KIND OUT STD STEPS JOBS [data | and-reported | bugs [REFERENCES]]
#   sh tests_play.sh play  SRC PLAN BIN CASES WORK RESULTS BOUND ANSWER_BYTES MEMORY_KB JOBS SANITIZE
#   (SANITIZE: 0, 1, or « bugs »: 1, a report asked of the build that reported, and the references where there are)
#   sh tests_play.sh bugs  PLAN BIN CASES WORK RESULTS BOUND ANSWER_BYTES TIMES MEMORY_KB
#
# (The bugs level: « and-reported » builds the reported library too, « bugs » that one and the runner, and nothing of the
# data level's; the command « bugs » plays bug files on it. REFERENCES: the two references' own files, each in a folder of
# its own, 0 and 1, read-only: their programs are then built too, and with « bugs » the library as the cases play it.)
#
# SRC: the tip's library, headers and driver, read-only. PLAN: the host's lists, read-only: `library`, `driver`,
# `include` (one path a line), `mutants` (« id file offset length replacement » a line), `play` (the mutants to play,
# one id a line), `cases` (the cases' numbers, one a line, in their order). KIND: the folder of this file and of
# tests_steps.c and tests_run.c. CASES: each case's input, c<number>.in. BIN: what the build left, read-only.
set -eu

flags() {
    # $1: SRC. The library's and the driver's flags: the manifest's standard, no optimisation (the measured lines and
    # branches are the source's), no warning (a mutant warns at will), the include folders under SRC.
    printf '%s' "-std=$STD -O0 -w"
    while IFS= read -r folder; do
        printf ' -I%s' "$1/$folder"
    done < "$PLAN/include"
}

others() {
    # The library's objects but the one numbered $1, in $2.
    n=0
    while IFS= read -r _; do
        [ "$n" = "$1" ] || printf ' %s' "$2/$n.o"
        n=$((n + 1))
    done < "$PLAN/library"
}

refused() {
    # refused STATUS WHAT SAID: a compiler that ended with STATUS on WHAT, having written SAID, refused it only where STATUS
    # is 1, a compiler's own status for an error in what it compiles; where nothing it wrote says that the machine failed
    # it (no space left for what it writes, one of its programs ended by a signal: gcc ends with 1 then too); and where
    # the built folder still has room for one more build (ROOM). Anything else is the machine's: the build fails, and
    # nothing is said stillborn, nor played without its sanitizers, for it.
    [ "$1" = 1 ] || { echo "$2: the compiler ended with status $1, which is no refusal of its own: the build fails" >&2; exit 3; }
    case $3 in
        *"No space left on device"* | *"signal terminated program"* | *"terminated with signal"*)
            echo "$2: the compiler says that the machine failed it (no space left, or a program of its own ended by a signal): the build fails" >&2
            exit 3 ;;
    esac
    [ "$(df -Pk "$OUT" | awk 'NR == 2 { print $4 }')" -ge "$ROOM" ] \
        || { echo "$2: the built folder has no room left for one more build (the manifest's output_mb): the build fails" >&2; exit 3; }
}

memory_ends() {
    # How many processes the container's memory bound has ended so far, where its count can be read (tests_run.c reads
    # the same): nothing where it cannot.
    [ ! -r /sys/fs/cgroup/memory.events ] || awk '$1 == "oom_kill" { print $2 }' /sys/fs/cgroup/memory.events
}

mutant() {
    # One mutant: its file rewritten at one place, compiled in a folder where it stands in the place of the library's
    # own file, beside links to what stands beside that file in the tip: a header there has, for the mutant, the path
    # it has for the library (a path a header says by __FILE__), and the mutant's own file the library's name. Its other
    # includes come from the tip's folder (-iquote, -I). Linked with the library's other objects. A mutant that
    # does not compile or link is stillborn: said by a file of its own, never played. Stillborn only where the compiler
    # refused it (refused).
    id=$1 k=$2 off=$3 len=$4 rep=$5
    file=$(sed -n "$((k + 1))p" "$PLAN/library")
    work="$OUT/w/$id"
    mkdir -p "$work/$(dirname "$file")"
    ln -s "$SRC/$(dirname "$file")"/* "$work/$(dirname "$file")/"
    rm "$work/$file"  # (the link to the library's own file: the mutant's is written in its place, never through it)
    { head -c "$off" "$SRC/$file"; printf '%s' "$rep"; tail -c +"$((off + len + 1))" "$SRC/$file"; } > "$work/$file"
    touch -r "$SRC/$file" "$work/$file"  # (the time of the library's own file, which the host fixed: __TIMESTAMP__ says it)
    # (what the compiler writes is kept for refused alone, and quotes no line of the source: -fno-diagnostics-show-caret)
    if said=$( { (cd "$work" && gcc $FLAGS -fno-diagnostics-show-caret -iquote "$SRC/$(dirname "$file")" -fsanitize-coverage=trace-pc -c "$file" -o "$work.o") \
        && gcc -s "$OUT"/d/*.o $(others "$k" "$OUT/l") "$work.o" "$OUT/steps.o" -o "$OUT/m/$id"; } 2>&1); then
        :
    else
        refused $? "the build of mutant $id" "$said"
        rm -f "$OUT/m/$id"
        : > "$OUT/m/$id.stillborn"
    fi
    rm -rf "$work" "$work.o"
}

sanitized() {
    # The library and the driver built with AddressSanitizer and UndefinedBehaviorSanitizer, for the candidate's case
    # alone: a case on which they report is refused. A library that cannot be built so is played without them (said by
    # sanitized.none), never refused for it. Its status is that of the compiler that failed (build reads it: refused).
    mkdir -p "$OUT/a" "$OUT/ad"
    SANITIZERS="-fsanitize=address,undefined -fno-sanitize-recover=all -fno-omit-frame-pointer"
    n=0
    while IFS= read -r file; do
        (cd "$SRC" && gcc $FLAGS $SANITIZERS -c "$file" -o "$OUT/ad/$n.o") || return $?
        n=$((n + 1))
    done < "$PLAN/driver"
    n=0
    while IFS= read -r file; do
        (cd "$SRC" && gcc $FLAGS $SANITIZERS -fsanitize-coverage=trace-pc -c "$file" -o "$OUT/a/$n.o") || return $?
        n=$((n + 1))
    done < "$PLAN/library"
    # (its own step budget, four times the library's: the sanitizers' checks may add blocks of their own)
    gcc -O0 -DBEE_STEPS="$((STEPS * 4))" -c "$KIND/tests_steps.c" -o "$OUT/steps4.o" || return $?
    gcc $SANITIZERS "$OUT"/ad/*.o "$OUT"/a/*.o "$OUT/steps4.o" -o "$OUT/sanitized" || return $?
}

reported() {
    # The bugs level's own build of the library and the driver: both sanitizers linked in (so that both write their
    # reports where log_path says), with the debug lines that give a report's frames their file and function. A file is
    # written there by its path in the sources, alone or after /src/, wherever SRC is (the tests' stand-in has it
    # elsewhere). Its step budget is the sanitized library's. A build that fails fails the whole build: set -e.
    # (-fstack-clash-protection, said here whatever the compiler's own default: a large frame touches each of its pages, so
    # that a recursion of such frames is said a stack overflow, never the fault of an address far past the stack.)
    mkdir -p "$OUT/r"
    REPORTED="-g -fdebug-prefix-map=$SRC=/src -fsanitize=address,undefined -fno-sanitize-recover=all -fno-omit-frame-pointer -fstack-clash-protection"
    n=0
    while IFS= read -r file; do
        (cd "$SRC" && gcc $FLAGS $REPORTED -c "$file" -o "$OUT/r/d$n.o")
        n=$((n + 1))
    done < "$PLAN/driver"
    n=0
    while IFS= read -r file; do
        (cd "$SRC" && gcc $FLAGS $REPORTED -fsanitize-coverage=trace-pc -c "$file" -o "$OUT/r/l$n.o")
        n=$((n + 1))
    done < "$PLAN/library"
    gcc -O0 -DBEE_STEPS="$((STEPS * 4))" -c "$KIND/tests_steps.c" -o "$OUT/r/steps.o"
    gcc $REPORTED -static-libasan -static-libubsan "$OUT"/r/*.o -o "$OUT/reported"
    rm -rf "$OUT/r"
}

references_built() {
    # The two references, each a whole program: its own files alone, its own include folders, the kind's step budget. Its
    # folder holds nothing of the library's, so that none is taken by mistake: a path written out to /src would still reach
    # it, and is the project's own doing.
    for k in 0 1; do
        theirs="-std=$STD -O0 -w" name=$(head -n 1 "$PLAN/reference$k")
        while IFS= read -r folder; do
            theirs="$theirs -I$REFERENCES/$k/$folder"
        done < "$PLAN/reference$k.include"
        mkdir -p "$OUT/f"
        n=0
        while IFS= read -r file; do
            (cd "$REFERENCES/$k" && gcc $theirs -fsanitize-coverage=trace-pc -c "$file" -o "$OUT/f/$n.o") || { echo "the reference $name cannot be built" >&2; exit 3; }
            n=$((n + 1))
        done < "$PLAN/reference$k"
        gcc -s "$OUT"/f/*.o "$OUT/steps.o" -o "$OUT/reference$k" || { echo "the reference $name cannot be built" >&2; exit 3; }
        rm -rf "$OUT/f"
    done
}

build() {
    SRC=$1 PLAN=$2 KIND=$3 OUT=$4 STD=$5 STEPS=$6 JOBS=$7 LEVEL=${8:-data} REFERENCES=${9:-}
    # Every compiler of this build is told the same date, the first second of 2000, whatever the day of the judgement:
    # __DATE__ and __TIME__ say it in the library, in its sanitizers' build, in the mutants and in the references alike.
    export SOURCE_DATE_EPOCH=946684800
    export LC_ALL=C  # (a compiler's words are read: refused)
    ENDS=$(memory_ends)
    FLAGS=$(flags "$SRC")
    mkdir -p "$OUT/d" "$OUT/l" "$OUT/p" "$OUT/m" "$OUT/w"
    gcc -O2 -Wall -o "$OUT/runner" "$KIND/tests_run.c"
    [ "$LEVEL" = data ] || reported
    if [ "$LEVEL" = bugs ] && [ -z "$REFERENCES" ]; then
        : > "$OUT/built"
        return 0
    fi
    gcc -O0 -DBEE_STEPS="$STEPS" -c "$KIND/tests_steps.c" -o "$OUT/steps.o"
    [ -z "$REFERENCES" ] || references_built
    n=0
    while IFS= read -r file; do
        (cd "$SRC" && gcc $FLAGS -c "$file" -o "$OUT/d/$n.o")
        n=$((n + 1))
    done < "$PLAN/driver"
    # The library twice: as the mutants link it (l), and as the library itself is played (p), with gcov's counters too,
    # which a run writes when it ends, under the folder its GCOV_PREFIX names: the play gives it its own.
    n=0
    while IFS= read -r file; do
        (cd "$SRC" && gcc $FLAGS -fsanitize-coverage=trace-pc -c "$file" -o "$OUT/l/$n.o")
        (cd "$SRC" && gcc $FLAGS --coverage -fsanitize-coverage=trace-pc -c "$file" -o "$OUT/p/$n.o")
        n=$((n + 1))
    done < "$PLAN/library"
    gcc -s --coverage "$OUT"/d/*.o "$OUT"/p/*.o "$OUT/steps.o" -o "$OUT/plain"
    echo "$OUT/p" | awk -F/ '{ print NF - 1 }' > "$OUT/p/strip"  # (GCOV_PREFIX_STRIP: the counters' own folder taken off their path)
    if [ "$LEVEL" = bugs ]; then
        : > "$OUT/built"
        return 0
    fi
    # The library once more, unmutated and linked as a mutant is (l): the control each shard of a play runs first.
    gcc -s "$OUT"/d/*.o "$OUT"/l/*.o "$OUT/steps.o" -o "$OUT/control"
    ROOM=$(($(wc -c < "$OUT/plain") / 512 + 64))  # kilobytes: twice what the library's own binary weighs, and a little
    if said=$(sanitized 2>&1); then
        :
    else
        refused $? "the library's build with its sanitizers" "$said"
        rm -f "$OUT/sanitized"
        : > "$OUT/sanitized.none"
    fi
    rm -rf "$OUT/a" "$OUT/ad"
    shard=0
    while [ "$shard" -lt "$JOBS" ]; do
        awk -v jobs="$JOBS" -v shard="$shard" '(NR - 1) % jobs == shard' "$PLAN/mutants" > "$OUT/w/shard$shard"
        (
            while read -r id k off len rep; do
                mutant "$id" "$k" "$off" "$len" "$rep"
            done < "$OUT/w/shard$shard"
            : > "$OUT/w/shard$shard.done"
        ) &
        shard=$((shard + 1))
    done
    wait
    shard=0
    while [ "$shard" -lt "$JOBS" ]; do
        [ -e "$OUT/w/shard$shard.done" ] || { echo "a shard of the mutants' build did not end" >&2; exit 3; }
        shard=$((shard + 1))
    done
    # A compiler the memory bound ended says nothing of what it was given: where the container's count of such ends grew
    # during this build, no mutant is believed stillborn and the sanitizers are not given up: the build fails.
    [ "$(memory_ends)" = "$ENDS" ] || { echo "the memory bound ended a process of the build: nothing it left is read" >&2; exit 3; }
    rm -rf "$OUT/w"
    : > "$OUT/built"
}

# Who runs what, in a play container (docs/tests-judge.md, "Who writes what"). The container starts as root with no
# capability but SETUID and SETGID; this shell, root, alone writes RESULTS and the folders of WORK it makes (0755,
# root's). Every built program runs through the runner (tests_run.c) under a user of its own, which can write none of
# them, nor signal this shell or another run: the library itself as PRISTINE, the mutants of shard k as MUTANTS + k,
# gcov and gcov-tool (which read what a run wrote) as TOOL. Out of a container, as any other user, everything runs as
# that user (the tests' own stand-in).
PRISTINE=61000
MUTANTS=61001
REFEREE=61100  # (the first reference, the second one above; as the bug files' runs, users drawn for the play: drawn)
TOOL=62000
COUNTERS_BYTES=67108864  # the most one file of the library's counters may weigh (gcov's .gcda), as root copies it
COVERAGE_BYTES=33554432  # the most gcov's JSON for one file of the library may weigh (tests.COVERAGE_BYTES)
REPORT_BYTES=262144  # the most a sanitizer's report may weigh (tests.REPORT_BYTES)
RUN_PROCESSES=32  # the most processes a run's user may have at once: the runner sets it, as root, where this is exported

run() {
    # run UID PROGRAM INPUT OUTPUT [NAME=VALUE ...]: the runner's word for one run (tests_run.c: exit:N, signal:N, long,
    # steps, clock, oom, killed, setup), its answer into OUTPUT, at most FILE_BYTES, its address space at most
    # MEMORY_BYTES, its TMPDIR and HOME the folder WORK/t<UID>, emptied after it. A runner that fails (it could not kill
    # what a run left, or found a process of UID alive before it) fails the play: set -e.
    uid=$1 program=$2 given=$3 output=$4
    shift 4
    "$BIN/runner" "$uid" "$BOUND" "$FILE_BYTES" "$MEMORY_BYTES" "$given" "$output" "$WORK/t$uid" "$program" "$@"
}

drawn() {
    # The first of three users in a row, drawn for one play: the kernel counts a user's processes over the whole machine,
    # not by container, and a run held to RUN_PROCESSES must not share them with a run of another judgement beside it.
    echo $((30000 + $(od -An -N4 -tu4 /dev/urandom) % 29998))
}

answered() {
    # answered UID PROGRAM INPUT [NAME=VALUE ...]: one run (run), in one line: the runner's word and its answer's SHA-256. No
    # answer is kept: the host compares the sums, with each other and with the answer a file expects.
    who=$1 what=$2 asked=$3
    shift 3
    word=$(run "$who" "$what" "$asked" "$RESULTS/answer" "$@")
    sum=$(sha256sum < "$RESULTS/answer")
    echo "$word ${sum%% *}"
}

references() {
    # references INPUT INTO: the two references on one input, twice each, each as a user of its own and with RUN_PROCESSES
    # processes at most: the first's two runs, then the second's, a line each (answered). A reference's TMPDIR is made
    # for its two runs and gone after them: no run of another user finds it, before them or after.
    (
        export RUN_PROCESSES
        for k in 0 1; do
            mkdir -m 777 "$WORK/t$((REFEREE + k))"
            answered "$((REFEREE + k))" "$BIN/reference$k" "$1"
            answered "$((REFEREE + k))" "$BIN/reference$k" "$1"
            rm -rf "$WORK/t$((REFEREE + k))"
        done
    ) > "$2"
    rm -f "$RESULTS/answer"
}

as_user() {
    # as_user UID BYTES OUTPUT PROGRAM ARGUMENT...: a tool of the kind's (gcov, gcov-tool, cat, sh), as UID, through the
    # runner as a built program runs: no process of UID alive before it, every one killed after it and none left (else
    # the runner fails, and the play with it), its standard output into OUTPUT, written by the runner (root's) and at most
    # BYTES, nothing given but its arguments, within the time of one run. True when it ended with status 0.
    user=$1 bytes=$2 output=$3 program=$4
    shift 4
    word=$("$BIN/runner" "$user" "$BOUND" "$bytes" 0 /dev/null "$output" "$WORK/t$user" "$program" -- "$@")
    [ "$word" = "exit:0" ]
}

empty() {
    # Everything the library's runs left in the folder of its counters, gone before the next run: no run reads what
    # another wrote. What PRISTINE made there, PRISTINE removes (root holds no right over another user's folders); then
    # nothing must be left.
    as_user "$PRISTINE" 65536 "$WORK/tool.out" /bin/sh -c 'chmod -R u+rwx "$1" 2> /dev/null; find "$1" -mindepth 1 -delete 2> /dev/null; exit 0' - "$1" \
        || fault "the folder of the counters could not be emptied"
    find "$1" -mindepth 1 -delete
}

fault() {
    [ -e "$RESULTS/coverage.fault" ] || echo "$1" > "$RESULTS/coverage.fault"
}

take() {
    # take UID FOLDER NAME INTO [BYTES]: the file NAME of FOLDER (a folder UID writes), copied into INTO, root's: only
    # where root sees there a plain file (no link, no pipe: `find -type f` follows none) within BYTES (COUNTERS_BYTES
    # where none is given), read by UID (whose
    # file it is: no right of root's reads it, and a link put there since would lead UID nowhere it could not go already),
    # the copy written by the runner. No process of UID is alive by then (the runner made sure of it). True when taken.
    found=$(find "$2" -maxdepth 1 -name "$3" -type f -size "-$((${5:-$COUNTERS_BYTES} / 512 + 1))" 2> /dev/null)
    [ -n "$found" ] && as_user "$1" "${5:-$COUNTERS_BYTES}" "$4" "$CAT" "$found"
}

counters() {
    # The counters the library's run of case $1 left in WORK/g, added to those of the cases before it (WORK/acc, root's):
    # the files the library's build names (0.gcda, 1.gcda...) taken (take) into WORK/c, added by gcov-tool as TOOL into
    # WORK/m, and taken from there into WORK/acc.
    rm -rf "$WORK/c" "$WORK/m"
    mkdir -m 755 "$WORK/c"
    n=0
    while IFS= read -r _; do
        if ! take "$PRISTINE" "$WORK/g" "$n.gcda" "$WORK/c/$n.gcda"; then
            fault "the counters of case $1 were not written, or are not a plain file within their bound"
            rm -rf "$WORK/c"
            return 0
        fi
        n=$((n + 1))
    done < "$PLAN/library"
    if ls "$WORK/acc"/*.gcda > /dev/null 2>&1; then
        mkdir -m 777 "$WORK/m"
        if ! as_user "$TOOL" 65536 "$WORK/tool.out" "$GCOV_TOOL" merge -o "$WORK/m" "$WORK/acc" "$WORK/c"; then
            fault "the counters of case $1 could not be added"
        fi
        rm -f "$WORK/acc"/*.gcda
        n=0
        while IFS= read -r _; do
            take "$TOOL" "$WORK/m" "$n.gcda" "$WORK/acc/$n.gcda" || fault "the counters added up for case $1 are missing"
            n=$((n + 1))
        done < "$PLAN/library"
    else
        cp "$WORK/c"/*.gcda "$WORK/acc/"
    fi
    rm -rf "$WORK/c" "$WORK/m"
}

failed() {
    # failed WHAT CASE: the runner failed on this run of a shard's, a mutant's or the control's (it could not end what the
    # run left, or keep its answer). Said with the mutant and the case, so that the case can be found and taken out of
    # the tip; the play fails.
    echo "the runner failed on $1, on the case numbered $2 (from 0, in the order of the cases' names)" >&2
    exit 3
}

play_shard() {
    # The mutants of the shard file $1, each on the cases in their order up to its first kill. A run that differs from
    # the library's is played twice more: the same answer three times is a kill; two answers make the mutant unstable. A
    # run the clock or the memory bound ends (or an end the runner cannot name) is no kill either. An unstable mutant,
    # or one so ended, is said as such, and the host leaves it out of every count. A run that could not be set up is the
    # machine's, said as such: the host fails the judgement.
    shard=$1
    uid=$((MUTANTS + shard))
    export RUN_PROCESSES
    out="$WORK/s$shard"  # (root's alone, made by play with this shard's list: no run sees what is written here)
    : > "$out/kills"
    # The control first: the library unmutated, linked as a mutant is, once on each case as this shard's user. Where it
    # does not answer as the library's own run did, another answer of a mutant's there would say nothing of its mutation:
    # said to the host (control<shard>: the case, the control's word), which refuses the case.
    : > "$out/control"
    for c in $LIST; do
        first=$(run "$uid" "$BIN/control" "$CASES/c$c.in" "$out/1") || failed "the control" "$c"
        read -r expected < "$RESULTS/p/c$c.st"
        [ "$first" = "$expected" ] && cmp -s "$out/1" "$RESULTS/p/c$c.out" || echo "$c $first" >> "$out/control"
    done
    while read -r id; do
        said="none $id"
        for c in $LIST; do
            first=$(run "$uid" "$BIN/m/$id" "$CASES/c$c.in" "$out/1") || failed "mutant $id" "$c"
            case "$first" in clock | oom | killed | setup) said="$first $id $c"; break ;; esac
            read -r expected < "$RESULTS/p/c$c.st"
            if [ "$first" = "$expected" ] && cmp -s "$out/1" "$RESULTS/p/c$c.out"; then
                continue
            fi
            said="kill $id $c $first"
            for again in 2 3; do
                word=$(run "$uid" "$BIN/m/$id" "$CASES/c$c.in" "$out/$again") || failed "mutant $id" "$c"
                case "$word" in
                    clock | oom | killed | setup) said="$word $id $c"; break ;;
                esac
                if [ "$word" != "$first" ] || ! cmp -s "$out/1" "$out/$again"; then
                    said="unstable $id $c"
                fi
            done
            break
        done
        echo "$said" >> "$out/kills"
    done < "$out/play"
    : > "$out/done"
}

play() {
    SRC=$1 PLAN=$2 BIN=$3 CASES=$4 WORK=$5 RESULTS=$6 BOUND=$7 ANSWER_BYTES=$8 MEMORY_KB=$9
    shift 9
    JOBS=$1 SANITIZE=$2
    chmod 755 "$WORK" "$RESULTS"
    FILE_BYTES=$((ANSWER_BYTES + 1024))
    MEMORY_BYTES=$((MEMORY_KB * 1024))
    STRIP=$(cat "$BIN/p/strip")
    LIST=$(cat "$PLAN/cases")
    [ -r /sys/fs/cgroup/memory.events ] || echo "no memory.events: a run the memory bound ends is said « killed »" > "$RESULTS/notes"
    # As root, a mutant's run has at most RUN_PROCESSES processes of its user (play_shard), as a bug file's run has: none
    # takes from the runner those it needs to end the run, and a mutant that takes all it may is left out at its clock,
    # the play going on. The kernel counts a user's processes over the whole machine, so the shards' users are no fixed
    # ones: a row of this library's own, drawn from its bytes, the same in every judgement of one library (what a run
    # shows of its user does not change from one judgement to the next) and another for another library's judgement
    # beside this one. The library's own runs keep their fixed user, and have no such bound: a case on which the library
    # takes every process is the tip's fault, or a failure to judge the candidate, as one that runs to its clock is. A
    # reference's runs have the bound, and users drawn for the play (references).
    if [ "$(id -u)" = 0 ]; then
        MUTANTS=$((30000 + $(while IFS= read -r file; do cat "$SRC/$file"; done < "$PLAN/library" | cksum | cut -d ' ' -f 1) % (30001 - JOBS)))
        [ "$SANITIZE" != bugs ] || [ ! -e "$BIN/reference0" ] || REFEREE=$(drawn)
    fi
    mkdir -p "$RESULTS/p" "$WORK/acc" "$WORK/final" "$WORK/s"
    mkdir -m 777 "$WORK/g" "$WORK/t$PRISTINE" "$WORK/t$TOOL"  # (where the library's runs write their counters; the TMPDIRs)
    CAT=$(command -v cat) GCOV=$(command -v gcov) GCOV_TOOL=$(command -v gcov-tool)
    # 1. The library on each case, twice: how each run ended (one word each), whether the two answers are the same, its
    #    counters (of the first run). With SANITIZE, once more built with its sanitizers, and whether its answer is the
    #    library's. All of it in p/c<case>.st (the first run's word), p/c<case>.out and p/c<case>.words. With SANITIZE
    #    « bugs » (the manifest has bugs), a build that reported runs once more, for its report (p/c<case>.report):
    #    it changes no verdict, and says to a refused case whether its bug is one the bugs level takes.
    for c in $LIST; do
        empty "$WORK/g"
        run "$PRISTINE" "$BIN/plain" "$CASES/c$c.in" "$RESULTS/p/c$c.out" "GCOV_PREFIX=$WORK/g" "GCOV_PREFIX_STRIP=$STRIP" > "$RESULTS/p/c$c.st"
        read -r first < "$RESULTS/p/c$c.st"
        counters "$c"
        empty "$WORK/g"
        again=$(run "$PRISTINE" "$BIN/plain" "$CASES/c$c.in" "$WORK/s/again" "GCOV_PREFIX=$WORK/g" "GCOV_PREFIX_STRIP=$STRIP")
        same=0
        cmp -s "$WORK/s/again" "$RESULTS/p/c$c.out" && same=1
        {
            echo "again $again"
            echo "same $same"
        } > "$RESULTS/p/c$c.words"
        if [ "$SANITIZE" != 0 ] && [ -e "$BIN/sanitized" ]; then
            # (no bound on its address space: the sanitizers reserve far more than they use; the container bounds its memory)
            sanitized=$("$BIN/runner" "$PRISTINE" "$BOUND" "$FILE_BYTES" 0 "$CASES/c$c.in" "$WORK/s/sanitized" "$WORK/t$PRISTINE" "$BIN/sanitized" \
                "ASAN_OPTIONS=detect_leaks=0:exitcode=86:abort_on_error=0:allocator_may_return_null=1" \
                "UBSAN_OPTIONS=halt_on_error=1:exitcode=86:print_stacktrace=0")
            same=0
            cmp -s "$WORK/s/sanitized" "$RESULTS/p/c$c.out" && same=1
            {
                echo "sanitized $sanitized"
                echo "sanitized_same $same"
            } >> "$RESULTS/p/c$c.words"
            if [ "$SANITIZE" = bugs ] && [ "$sanitized" = exit:86 ]; then
                empty "$WORK/g"
                "$BIN/runner" "$PRISTINE" "$BOUND" "$FILE_BYTES" 0 "$CASES/c$c.in" "$WORK/s/sanitized" "$WORK/t$PRISTINE" "$BIN/sanitized" \
                    "ASAN_OPTIONS=detect_leaks=0:exitcode=86:abort_on_error=0:allocator_may_return_null=1:log_path=$WORK/g/r" \
                    "UBSAN_OPTIONS=halt_on_error=1:exitcode=86:print_stacktrace=0" > "$WORK/s/word"
                one_report "$RESULTS/p/c$c.report"
            fi
        fi
        if [ "$SANITIZE" = bugs ] && [ -e "$BIN/reference0" ]; then
            references "$CASES/c$c.in" "$RESULTS/p/c$c.references"
        fi
    done
    empty "$WORK/g"
    rm -rf "$WORK/g" "$WORK/s"
    # 2. The library's coverage over all these cases together: gcov's JSON for each of its files, from the counters
    #    added up (WORK/acc) beside the build's notes, read by gcov as TOOL.
    cp "$BIN"/p/*.gcno "$WORK/final/"
    cp "$WORK"/acc/*.gcda "$WORK/final/" 2> /dev/null || true
    chmod 644 "$WORK"/final/*
    n=0
    while IFS= read -r file; do
        if [ ! -e "$RESULTS/coverage.fault" ]; then
            # (gcov, as TOOL, from the tip's sources' folder; its JSON written by the runner, root's, within COVERAGE_BYTES)
            as_user "$TOOL" "$COVERAGE_BYTES" "$RESULTS/coverage$n.json" /bin/sh -c 'cd "$1" && exec "$2" -b --json-format --stdout -o "$3" "$4"' \
                - "$SRC" "$GCOV" "$WORK/final/$n.o" "$file" || fault "gcov could not read the counters of $file"
        fi
        n=$((n + 1))
    done < "$PLAN/library"
    rm -rf "$WORK/acc" "$WORK/final"
    # 3. The mutants to play, each on the cases in their order, in shards side by side. What a run may see is made before
    #    the first of them and stays as it is to the last: every shard's two folders are there from the start, and what a
    #    shard writes (its answers, its outcomes) is in a folder root alone reads, copied for the host once the shards have
    #    all ended. So no run sees it appear or grow between a shard's control and its mutants, to answer by it.
    shard=0
    while [ "$shard" -lt "$JOBS" ]; do
        mkdir -p -m 700 "$WORK/s$shard"
        mkdir -m 777 "$WORK/t$((MUTANTS + shard))"
        awk -v jobs="$JOBS" -v shard="$shard" '(NR - 1) % jobs == shard' "$PLAN/play" > "$WORK/s$shard/play"
        shard=$((shard + 1))
    done
    shard=0
    while [ "$shard" -lt "$JOBS" ]; do
        play_shard "$shard" &
        shard=$((shard + 1))
    done
    wait
    shard=0
    while [ "$shard" -lt "$JOBS" ]; do
        [ -e "$WORK/s$shard/done" ] || { echo "a shard of the mutants' play did not end" >&2; exit 3; }
        cp "$WORK/s$shard/kills" "$RESULTS/kills$shard"
        cp "$WORK/s$shard/control" "$RESULTS/control$shard"
        : > "$RESULTS/kills$shard.done"
        shard=$((shard + 1))
    done
    : > "$RESULTS/played"
}

one_report() {
    # The report a run left in WORK/g, copied into $1: only where that folder holds one entry in all, of any type, which
    # is a plain file named as the runtime names it (r.<pid>), within REPORT_BYTES, its owner's to read. Anything else
    # leaves no $1: no report, and the host decides. A file that is all this and could not be copied is the machine's
    # failure, never « no report »: the play fails.
    [ "$(find "$WORK/g" -mindepth 1 -maxdepth 1 | wc -l)" = 1 ] || return 0
    if ! take "$PRISTINE" "$WORK/g" "r.[1-9]*" "$1" "$REPORT_BYTES"; then
        rm -f "$1"
        if [ -n "$found" ] && [ -n "$(find "$found" -maxdepth 0 -perm -400)" ]; then
            echo "a report could not be copied" >&2
            exit 3
        fi
    fi
}

bugs() {
    # The bug files' inputs on the reported library, each TIMES times: how each run ended (r/b<number>.<time>.st) and the
    # report it left, where it left one (r/b<number>.<time>.report). Nothing here reads a report. PLAN says which play what:
    # `cases` this; where there are references, `differences` the library as the cases play it, twice (r/b<number>.library),
    # and `referred` the references (r/b<number>.references).
    PLAN=$1 BIN=$2 CASES=$3 WORK=$4 RESULTS=$5 BOUND=$6 ANSWER_BYTES=$7 TIMES=$8 MEMORY_BYTES=$(($9 * 1024))
    chmod 755 "$WORK" "$RESULTS"
    FILE_BYTES=$((ANSWER_BYTES + 1024))
    CAT=$(command -v cat)
    [ -r /sys/fs/cgroup/memory.events ] || echo "no memory.events: a run the memory bound ends is said « killed »" > "$RESULTS/notes"
    # A run's user has at most RUN_PROCESSES processes, so that none takes them all from the runner that ends it: a tip's
    # bug file would then stop every play. The user is one drawn for this play (drawn). The runner sets the limit, on the
    # run alone; a stand-in, one user for all, has none.
    if [ "$(id -u)" = 0 ]; then
        export RUN_PROCESSES
        PRISTINE=$(drawn)
        REFEREE=$((PRISTINE + 1))
    fi
    mkdir "$RESULTS/r"
    mkdir -m 777 "$WORK/g" "$WORK/t$PRISTINE"  # (where the runs write their reports; their TMPDIR)
    : > "$WORK/tool.out"  # (made before any run: a run that fills WORK keeps the kind's tools from nothing)
    OPTIONS="exitcode=86:log_path=$WORK/g/r:halt_on_error=1:print_stacktrace=1"
    for c in $(cat "$PLAN/cases"); do
        time=1
        while [ "$time" -le "$TIMES" ]; do
            empty "$WORK/g"
            # (no bound on its address space, as the sanitized library; its answer into RESULTS, which no run can fill)
            "$BIN/runner" "$PRISTINE" "$BOUND" "$FILE_BYTES" 0 "$CASES/c$c.in" "$RESULTS/answer" "$WORK/t$PRISTINE" "$BIN/reported" \
                "ASAN_OPTIONS=detect_leaks=0:abort_on_error=0:allocator_may_return_null=1:handle_abort=0:$OPTIONS" \
                "UBSAN_OPTIONS=$OPTIONS" > "$RESULTS/r/b$c.$time.st"
            one_report "$RESULTS/r/b$c.$time.report"
            time=$((time + 1))
        done
    done
    if [ -e "$PLAN/differences" ]; then
        STRIP=$(cat "$BIN/p/strip")
        for c in $(cat "$PLAN/differences"); do
            for _ in 1 2; do
                empty "$WORK/g"
                answered "$PRISTINE" "$BIN/plain" "$CASES/c$c.in" "GCOV_PREFIX=$WORK/g" "GCOV_PREFIX_STRIP=$STRIP"
            done > "$RESULTS/r/b$c.library"
        done
        for c in $(cat "$PLAN/referred"); do
            references "$CASES/c$c.in" "$RESULTS/r/b$c.references"
        done
    fi
    empty "$WORK/g"
    rm -f "$RESULTS/answer"
    : > "$RESULTS/played"
}

case "$1" in
    build) shift; build "$@" ;;
    play) shift; play "$@" ;;
    bugs) shift; bugs "$@" ;;
    *) echo "tests_play.sh: build, play or bugs" >&2; exit 2 ;;
esac
