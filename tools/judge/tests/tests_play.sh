#!/bin/sh
# The tests kind's own commands, run in the judge's containers (docs/tests-judge.md, tools/judge/tests/tests.py). The
# registry's file, mounted read-only: never the project's, never a candidate's. The judge image holds gcc, gcov and a
# POSIX shell, and no full Python: this file builds and plays, and writes files of plain lines and gcov's own JSON;
# every decision is taken on the host, by tests.py, from what it reads back (bounded, through reading.read_output).
#
#   sh tests_play.sh build SRC PLAN KIND OUT STD STEPS JOBS
#   sh tests_play.sh play  SRC PLAN BIN CASES WORK RESULTS BOUND ANSWER_BYTES MEMORY_KB JOBS SANITIZE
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

sanitized() {
    # The library and the driver built with AddressSanitizer and UndefinedBehaviorSanitizer, for the candidate's case
    # alone: a case on which they report is refused. A library that cannot be built so is played without them (said by
    # sanitized.none), never refused for it.
    mkdir -p "$OUT/a" "$OUT/ad"
    SANITIZERS="-fsanitize=address,undefined -fno-sanitize-recover=all -fno-omit-frame-pointer"
    n=0
    while IFS= read -r file; do
        (cd "$SRC" && gcc $FLAGS $SANITIZERS -c "$file" -o "$OUT/ad/$n.o") || return 1
        n=$((n + 1))
    done < "$PLAN/driver"
    n=0
    while IFS= read -r file; do
        (cd "$SRC" && gcc $FLAGS $SANITIZERS -fsanitize-coverage=trace-pc -c "$file" -o "$OUT/a/$n.o") || return 1
        n=$((n + 1))
    done < "$PLAN/library"
    # (its own step budget, four times the library's: the sanitizers' checks may add blocks of their own)
    gcc -O0 -DBEE_STEPS="$((STEPS * 4))" -c "$KIND/tests_steps.c" -o "$OUT/steps4.o" || return 1
    gcc $SANITIZERS "$OUT"/ad/*.o "$OUT"/a/*.o "$OUT/steps4.o" -o "$OUT/sanitized" || return 1
}

build() {
    SRC=$1 PLAN=$2 KIND=$3 OUT=$4 STD=$5 STEPS=$6 JOBS=$7
    FLAGS=$(flags "$SRC")
    mkdir -p "$OUT/d" "$OUT/l" "$OUT/p" "$OUT/m" "$OUT/w"
    gcc -O2 -Wall -o "$OUT/runner" "$KIND/tests_run.c"
    gcc -O0 -DBEE_STEPS="$STEPS" -c "$KIND/tests_steps.c" -o "$OUT/steps.o"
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
    if ! sanitized > /dev/null 2>&1; then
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
TOOL=62000
COUNTERS_BYTES=67108864  # the most one file of the library's counters may weigh (gcov's .gcda), as root copies it

run() {
    # run UID PROGRAM INPUT OUTPUT [NAME=VALUE ...]: the runner's word for one run (tests_run.c: exit:N, signal:N, long,
    # steps, clock, oom, killed, setup), its answer into OUTPUT, at most FILE_BYTES, its address space at most
    # MEMORY_BYTES, its TMPDIR and HOME the folder WORK/t<UID>, emptied after it. A runner that fails (it could not kill
    # what a run left, or found a process of UID alive before it) fails the play: set -e.
    uid=$1 program=$2 given=$3 output=$4
    shift 4
    "$BIN/runner" "$uid" "$BOUND" "$FILE_BYTES" "$MEMORY_BYTES" "$given" "$output" "$WORK/t$uid" "$program" "$@"
}

as_user() {
    # as_user UID COMMAND...: the command as UID (as root; as anyone else, as that one), within the time of one run, and
    # nothing of UID's left after it.
    user=$1
    shift
    if [ "$(id -u)" = 0 ]; then
        status=0
        setpriv --reuid="$user" --regid="$user" --clear-groups -- timeout -s KILL "$BOUND" "$@" || status=$?
        setpriv --reuid="$user" --regid="$user" --clear-groups -- /bin/sh -c 'kill -KILL -1' > /dev/null 2>&1 || true  # (itself too)
        return "$status"
    fi
    timeout -s KILL "$BOUND" "$@"
}

tool() {
    # A tool that reads what root copied of a run's (gcov, gcov-tool), as TOOL.
    as_user "$TOOL" "$@"
}

empty() {
    # Everything the library's runs left in the folder of its counters, gone before the next run: no run reads what
    # another wrote. What PRISTINE made there, PRISTINE removes (root holds no right over another user's folders); then
    # nothing must be left.
    as_user "$PRISTINE" /bin/sh -c 'chmod -R u+rwx "$1" 2> /dev/null; find "$1" -mindepth 1 -delete 2> /dev/null' - "$1" || true
    find "$1" -mindepth 1 -delete
}

fault() {
    [ -e "$RESULTS/coverage.fault" ] || echo "$1" > "$RESULTS/coverage.fault"
}

counters() {
    # The counters the library's run of case $1 left in WORK/g, added to those of the cases before it (WORK/acc, root's).
    # Root takes from WORK/g only the files the library's build names (0.gcda, 1.gcda...), each a plain file (no link, no
    # pipe: `find -type f` follows none) within COUNTERS_BYTES, copied into a folder of root's (PRISTINE reading them, as
    # they are its own): the run that wrote them is gone by then (the runner killed every process of its user), so
    # nothing changes them meanwhile. gcov-tool, as TOOL, reads those copies.
    rm -rf "$WORK/c" "$WORK/m"
    mkdir -m 755 "$WORK/c"
    n=0
    while IFS= read -r _; do
        found=$(find "$WORK/g" -maxdepth 1 -name "$n.gcda" -type f -size "-$((COUNTERS_BYTES / 512 + 1))" 2> /dev/null)
        if [ -z "$found" ]; then
            fault "the counters of case $1 were not written, or are not a plain file within their bound"
            rm -rf "$WORK/c"
            return 0
        fi
        # (read by PRISTINE, whose file it is, 0600 under the runs' umask; root writes the copy)
        as_user "$PRISTINE" cat "$found" > "$WORK/c/$n.gcda"
        chmod 644 "$WORK/c/$n.gcda"
        n=$((n + 1))
    done < "$PLAN/library"
    if ls "$WORK/acc"/*.gcda > /dev/null 2>&1; then
        mkdir -m 777 "$WORK/m"
        if ! tool gcov-tool merge -o "$WORK/m" "$WORK/acc" "$WORK/c" > /dev/null 2>&1; then
            fault "the counters of case $1 could not be added"
        fi
        rm -f "$WORK/acc"/*.gcda
        n=0
        while IFS= read -r _; do
            found=$(find "$WORK/m" -maxdepth 1 -name "$n.gcda" -type f -size "-$((COUNTERS_BYTES / 512 + 1))" 2> /dev/null)
            if [ -n "$found" ]; then cp "$found" "$WORK/acc/$n.gcda"; else fault "the counters added up for case $1 are missing"; fi
            n=$((n + 1))
        done < "$PLAN/library"
    else
        cp "$WORK/c"/*.gcda "$WORK/acc/"
    fi
    rm -rf "$WORK/c" "$WORK/m"
}

play_shard() {
    # The mutants of the shard file $1, each on the cases in their order up to its first kill. A run that differs from
    # the library's is played twice more: the same answer three times is a kill; two answers make the mutant unstable. A
    # run the clock or the memory bound ends (or an end the runner cannot name) is no kill either. An unstable mutant,
    # or one so ended, is said as such, and the host leaves it out of every count. A run that could not be set up is the
    # machine's, said as such: the host fails the judgement.
    shard=$1
    uid=$((MUTANTS + shard))
    out="$WORK/s$shard"
    mkdir -p "$out"
    mkdir -m 777 "$WORK/t$uid"
    : > "$RESULTS/kills$shard"
    while read -r id; do
        said="none $id"
        for c in $LIST; do
            first=$(run "$uid" "$BIN/m/$id" "$CASES/c$c.in" "$out/1")
            case "$first" in clock | oom | killed | setup) said="$first $id $c"; break ;; esac
            read -r expected < "$RESULTS/p/c$c.st"
            if [ "$first" = "$expected" ] && cmp -s "$out/1" "$RESULTS/p/c$c.out"; then
                continue
            fi
            said="kill $id $c $first"
            for again in 2 3; do
                word=$(run "$uid" "$BIN/m/$id" "$CASES/c$c.in" "$out/$again")
                case "$word" in
                    clock | oom | killed | setup) said="$word $id $c"; break ;;
                esac
                if [ "$word" != "$first" ] || ! cmp -s "$out/1" "$out/$again"; then
                    said="unstable $id $c"
                fi
            done
            break
        done
        echo "$said" >> "$RESULTS/kills$shard"
    done < "$WORK/play$shard"
    rm -rf "$out"
    : > "$RESULTS/kills$shard.done"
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
    mkdir -p "$RESULTS/p" "$WORK/acc" "$WORK/final" "$WORK/s"
    mkdir -m 777 "$WORK/g" "$WORK/t$PRISTINE"  # (where the library's runs write their counters, and their TMPDIR)
    # 1. The library on each case, twice: how each run ended (one word each), whether the two answers are the same, its
    #    counters (of the first run). With SANITIZE, once more built with its sanitizers, and whether its answer is the
    #    library's. All of it in p/c<case>.st (the first run's word), p/c<case>.out and p/c<case>.words.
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
        if [ "$SANITIZE" = 1 ] && [ -e "$BIN/sanitized" ]; then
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
            (cd "$SRC" && tool gcov -b --json-format --stdout -o "$WORK/final/$n.o" "$file" 2> /dev/null) > "$RESULTS/coverage$n.json"
        fi
        n=$((n + 1))
    done < "$PLAN/library"
    rm -rf "$WORK/acc" "$WORK/final"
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
