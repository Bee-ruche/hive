#!/bin/sh
# The tests kind's own commands, run in the judge's containers (docs/tests-judge.md, tools/judge/tests/tests.py). The
# registry's file, mounted read-only: never the project's, never a candidate's. The judge image holds gcc, gcov and a
# POSIX shell, and no full Python: this file builds and plays, and writes files of plain lines and gcov's own JSON;
# every decision is taken on the host, by tests.py, from what it reads back (bounded, through reading.read_output).
#
#   sh tests_play.sh build SRC PLAN KIND OUT STD STEPS JOBS
#   sh tests_play.sh play  SRC PLAN BIN CASES WORK RESULTS STD BOUND ANSWER_BYTES MEMORY_KB JOBS
#
# SRC: the tip's library, headers and driver, read-only. PLAN: the host's lists, read-only: `library`, `driver`,
# `include` (one path a line), `mutants` (« id file offset length replacement » a line), `play` (the mutants to play,
# one id a line), `cases` (the cases' numbers, one a line, in their order). KIND: the folder of this file and of
# tests_steps.c. CASES: each case's input, c<number>.in.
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

mutant() {
    # One mutant: its file rewritten at one place, compiled where the file's own folder holds nothing else (so that
    # its own includes come from the tip's folder, -iquote), linked with the library's other objects. A mutant that
    # does not compile or link is stillborn: said by a file of its own, never played.
    id=$1 k=$2 off=$3 len=$4 rep=$5
    file=$(sed -n "$((k + 1))p" "$PLAN/library")
    work="$OUT/w/$id"
    mkdir -p "$work/$(dirname "$file")"
    { head -c "$off" "$SRC/$file"; printf '%s' "$rep"; tail -c +"$((off + len + 1))" "$SRC/$file"; } > "$work/$file"
    if (cd "$work" && gcc $FLAGS -iquote "$SRC/$(dirname "$file")" -fsanitize-coverage=trace-pc -c "$file" -o "$work/m.o") > /dev/null 2>&1 \
        && gcc -s "$OUT"/d/*.o $(others "$k" "$OUT/l") "$work/m.o" "$OUT/steps.o" -o "$OUT/m/$id" > /dev/null 2>&1; then
        :
    else
        rm -f "$OUT/m/$id"
        : > "$OUT/m/$id.stillborn"
    fi
    rm -rf "$work"
}

build() {
    SRC=$1 PLAN=$2 KIND=$3 OUT=$4 STD=$5 STEPS=$6 JOBS=$7
    FLAGS=$(flags "$SRC")
    mkdir -p "$OUT/d" "$OUT/l" "$OUT/m" "$OUT/w"
    gcc -O0 -DBEE_STEPS="$STEPS" -c "$KIND/tests_steps.c" -o "$OUT/steps.o"
    n=0
    while IFS= read -r file; do
        (cd "$SRC" && gcc $FLAGS -c "$file" -o "$OUT/d/$n.o")
        n=$((n + 1))
    done < "$PLAN/driver"
    n=0
    while IFS= read -r file; do
        (cd "$SRC" && gcc $FLAGS -fsanitize-coverage=trace-pc -c "$file" -o "$OUT/l/$n.o")
        n=$((n + 1))
    done < "$PLAN/library"
    gcc -s "$OUT"/d/*.o "$OUT"/l/*.o "$OUT/steps.o" -o "$OUT/plain"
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
    rm -rf "$OUT/w"
    : > "$OUT/built"
}

run() {
    # One run: $1 on the input $2, its standard output into $3 (at most BLOCKS blocks of 512 bytes: a run that writes
    # more is stopped by SIGXFSZ), no environment, no argument, bounded in address space and in time (BOUND seconds). Its status in ST:
    # the driver's own (0 to 63), 99 past the step budget (tests_steps.c), 124 or 137 stopped at the time bound (timeout),
    # 128 + n ended by the signal n.
    if (ulimit -f "$BLOCKS"; ulimit -v "$MEMORY_KB"; exec env -i /usr/bin/timeout -k 2 "$BOUND" "$1" < "$2" > "$3" 2> /dev/null); then
        ST=0
    else
        ST=$?
    fi
    # (timeout says 124 for its own stop, 137 where the run outlived its TERM by 2 s and was killed: both a stop by the
    # clock, never a kill. No other KILL reaches a run: its address space is bounded, so it fails to allocate first.)
}

play_shard() {
    # The mutants of the shard file $1, each on the cases in their order up to its first kill. A run that differs from
    # the library's is played once more: the same answer twice is a kill, two answers an unstable mutant. A run
    # stopped at the time bound is said as such (« wall »): never a kill, and the host takes it for a failure to judge.
    shard=$1
    out="$WORK/s$shard"
    : > "$RESULTS/kills$shard"
    while read -r id; do
        said="none $id"
        for c in $LIST; do
            run "$BIN/m/$id" "$CASES/c$c.in" "$out.1"
            first=$ST
            if [ "$first" = 124 ] || [ "$first" = 137 ]; then
                said="wall $id $c"
                break
            fi
            read -r expected < "$RESULTS/p/c$c.st"
            if [ "$first" = "$expected" ] && cmp -s "$out.1" "$RESULTS/p/c$c.out"; then
                continue
            fi
            run "$BIN/m/$id" "$CASES/c$c.in" "$out.2"
            if [ "$ST" = "$first" ] && cmp -s "$out.1" "$out.2"; then
                said="kill $id $c $first"
            elif [ "$ST" = 124 ] || [ "$ST" = 137 ]; then
                said="wall $id $c"
            else
                said="unstable $id $c"
            fi
            break
        done
        echo "$said" >> "$RESULTS/kills$shard"
    done < "$WORK/play$shard"
    rm -f "$out.1" "$out.2"
    : > "$RESULTS/kills$shard.done"
}

play() {
    SRC=$1 PLAN=$2 BIN=$3 CASES=$4 WORK=$5 RESULTS=$6 STD=$7 BOUND=$8 ANSWER_BYTES=$9
    shift 9
    MEMORY_KB=$1 JOBS=$2
    BLOCKS=$((ANSWER_BYTES / 512 + 2))
    FLAGS=$(flags "$SRC")
    LIST=$(cat "$PLAN/cases")
    mkdir -p "$RESULTS/p" "$WORK/c"
    # 1. The library as the tip holds it, on each case, twice: its answer, and whether it gave the same twice.
    for c in $LIST; do
        run "$BIN/plain" "$CASES/c$c.in" "$RESULTS/p/c$c.out"
        echo "$ST" > "$RESULTS/p/c$c.st"
        first=$ST
        run "$BIN/plain" "$CASES/c$c.in" "$WORK/again"
        if [ "$ST" != "$first" ] || ! cmp -s "$WORK/again" "$RESULTS/p/c$c.out"; then
            : > "$RESULTS/p/c$c.unstable"
        fi
    done
    rm -f "$WORK/again"
    # 2. The library's coverage over all these cases together, gcov's JSON for each of its files (built here, so
    # that the counters' paths are this container's own).
    n=0
    while IFS= read -r file; do
        (cd "$SRC" && gcc $FLAGS --coverage -fsanitize-coverage=trace-pc -c "$file" -o "$WORK/c/$n.o")
        n=$((n + 1))
    done < "$PLAN/library"
    gcc --coverage "$BIN"/d/*.o "$WORK"/c/*.o "$BIN/steps.o" -o "$WORK/c/driver"
    # (its runs write no answer that counts, and their counters at their end: no file bound but the work folder's own size)
    answers=$BLOCKS
    BLOCKS=unlimited
    # A coverage run must end as the library's own run of the case did: its counters are written at its end. Where one
    # does not, or a file's counters are missing, the play says so (coverage.fault) and the host decides, once it has read
    # the library's answers.
    for c in $LIST; do
        run "$WORK/c/driver" "$CASES/c$c.in" /dev/null
        read -r expected < "$RESULTS/p/c$c.st"
        if [ "$ST" != "$expected" ] && [ ! -e "$RESULTS/coverage.fault" ]; then
            echo "the coverage's run of case $c ends with status $ST, the library's with $expected" > "$RESULTS/coverage.fault"
        fi
    done
    BLOCKS=$answers
    n=0
    while IFS= read -r file; do
        if [ -n "$LIST" ] && [ ! -s "$WORK/c/$n.gcda" ] && [ ! -e "$RESULTS/coverage.fault" ]; then
            echo "the coverage's counters of $file were not written" > "$RESULTS/coverage.fault"
        fi
        if [ ! -e "$RESULTS/coverage.fault" ]; then
            (cd "$SRC" && gcov -b --json-format --stdout -o "$WORK/c/$n.o" "$file" 2> /dev/null) > "$RESULTS/coverage$n.json"
        fi
        n=$((n + 1))
    done < "$PLAN/library"
    rm -rf "$WORK/c"
    # 3. The mutants to play, each on the cases in their order, in shards side by side.
    shard=0
    while [ "$shard" -lt "$JOBS" ]; do
        awk -v jobs="$JOBS" -v shard="$shard" '(NR - 1) % jobs == shard' "$PLAN/play" > "$WORK/play$shard"
        play_shard "$shard" &
        shard=$((shard + 1))
    done
    wait
    : > "$RESULTS/played"
}

case "$1" in
    build) shift; build "$@" ;;
    play) shift; play "$@" ;;
    *) echo "tests_play.sh: build or play" >&2; exit 2 ;;
esac
