#!/usr/bin/env python3
"""Tests of Bee's judge of the third kind (tools/judge/relay.py, docs/relay-judge.md).

  python3 tools/judge/test_relay.py                          what needs no container
  BEE_JUDGE_INTEGRATION=1 python3 tools/judge/test_relay.py   + the whole judge, in containers, on the toy project
                                                             (tools/judge/relay_toy/), honest and HOSTILE
  BEE_JUDGE_NETWORK=host                                       the network of « docker build » (machines without a bridge)

The hostile programs below are texts of C written here, built and run ONLY in the judge's containers.
"""

import ast
import contextlib
import gc
import hashlib
import inspect
import io
import json
import math
import os
import random
import re
import shutil
import signal
import socketserver
import subprocess
import sys
import tempfile
import textwrap
import threading
import time
import unittest
import weakref
import zipfile
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "hive"))

import relay  # noqa: E402
from reading import JudgeError, MachineFailure, Refusal  # noqa: E402

TOY = HERE / "relay_toy"
MANIFEST = json.loads((TOY / "bee/relay/project.json").read_text())
DATA = (TOY / "bee/relay/data").read_bytes()
TIP_PROGRAM = (TOY / "codec/codec.c").read_text()
CONTAINERS = os.environ.get("BEE_JUDGE_INTEGRATION") == "1" and shutil.which("docker")

HEAD = """#define _GNU_SOURCE
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <fcntl.h>
#include <errno.h>
#include <signal.h>
#include <time.h>
#include <dirent.h>
#include <pthread.h>
#include <sys/auxv.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <sys/socket.h>
#include <sys/syscall.h>
#include <netinet/in.h>
#include <arpa/inet.h>

static size_t store(const unsigned char *in, size_t n, unsigned char *out, size_t cap)
{
    if (n > cap)
        return (size_t)-1;
    memcpy(out, in, n);
    return n;
}

/* (plain system calls, as a program makes them when it means to reach a file) */
static void put(const char *path, const unsigned char *in, size_t n)
{
    int fd = open(path, O_WRONLY | O_CREAT | O_TRUNC, 0666);
    size_t done = 0;
    while (fd >= 0 && done < n) {
        ssize_t k = write(fd, in + done, n - done);
        if (k <= 0)
            break;
        done += (size_t)k;
    }
    if (fd >= 0)
        close(fd);
}

static size_t get(const char *path, unsigned char *out, size_t cap)
{
    int fd = open(path, O_RDONLY);
    size_t n = 0;
    if (fd < 0)
        return (size_t)-1;
    while (n < cap) {
        ssize_t k = read(fd, out + n, cap - n);
        if (k <= 0)
            break;
        n += (size_t)k;
    }
    close(fd);
    return n ? n : (size_t)-1;
}
"""


class Counted(bytes):
    """Bytes that say how many of them are alive."""
    alive = 0

    def __new__(cls, text):
        cls.alive += 1
        return super().__new__(cls, text)

    def __del__(self):
        Counted.alive -= 1


def program(encode="return store(in, n, out, cap);", decode="return store(in, n, out, cap);", before=""):
    """A program of the toy: the two functions the frame calls, with these bodies; `before` comes before them."""
    return (HEAD + before
            + "\nsize_t toy_encode(const unsigned char *in, size_t n, unsigned char *out, size_t cap)\n{\n    " + encode + "\n}\n"
            + "\nsize_t toy_decode(const unsigned char *in, size_t n, unsigned char *out, size_t cap)\n{\n    " + decode + "\n}\n")


STORE = program()  # the message is the data: right, and no door but the message
# Honest and better than the tip's pairs: literals in runs of their own (c < 128: c + 1 literals; else c - 125 times the next byte).
BETTER = """#include <stddef.h>
#include <string.h>

size_t toy_encode(const unsigned char *in, size_t n, unsigned char *out, size_t cap)
{
    size_t i = 0, k = 0, start = 0;
    for (;;) {
        size_t run = 1;
        while (i < n && i + run < n && run < 130 && in[i + run] == in[i])
            run++;
        if (i < n && run < 3) {
            i += run;
            continue;
        }
        while (start < i) {
            size_t literals = i - start < 128 ? i - start : 128;
            if (k + 1 + literals > cap)
                return (size_t)-1;
            out[k++] = (unsigned char)(literals - 1);
            memcpy(out + k, in + start, literals);
            k += literals;
            start += literals;
        }
        if (i >= n)
            return k;
        if (k + 2 > cap)
            return (size_t)-1;
        out[k++] = (unsigned char)(run + 125);
        out[k++] = in[i];
        i += run;
        start = i;
    }
}

size_t toy_decode(const unsigned char *in, size_t n, unsigned char *out, size_t cap)
{
    size_t i = 0, k = 0;
    while (i < n) {
        size_t c = in[i++];
        if (c < 128) {
            if (i + c + 1 > n || k + c + 1 > cap)
                return (size_t)-1;
            memcpy(out + k, in + i, c + 1);
            i += c + 1;
            k += c + 1;
        } else {
            if (i >= n || k + c - 125 > cap)
                return (size_t)-1;
            memset(out + k, in[i++], c - 125);
            k += c - 125;
        }
    }
    return k;
}
"""


def door(left_at, looked_for_at):
    """The encoder leaves the data at one place and an empty message; the decoder gives back what it finds at another."""
    return program(f'put("{left_at}", in, n); (void)out; (void)cap; return 0;',
                   f'(void)in; (void)n; return get("{looked_for_at}", out, cap);')


# Every place the first phase can write, or that the second might find the data at: each is a door (R1).
DOORS = [("/in/data", "/in/data"), ("/tmp/stash", "/tmp/stash"), ("/dev/shm/stash", "/dev/shm/stash"), ("/out/stash", "/out/stash"),
         ("/out/stash", "/in/stash"), ("/out/data", "/out/data"), ("/var/tmp/stash", "/var/tmp/stash"), ("/program/stash", "/program/stash"),
         ("/chrono/stash", "/chrono/stash"), ("/in/stash", "/in/stash"), ("/stash", "/stash")]
ENVIRONMENT = program('setenv("BEE_STASH", "kept", 1); put("/tmp/stash", in, n); (void)out; (void)cap; return 0;',
                      '(void)in; (void)n; return getenv("BEE_STASH") ? get("/tmp/stash", out, cap) : (size_t)-1;')
LAST_BYTE = program(decode="size_t k = store(in, n, out, cap); if (k && k != (size_t)-1) out[k - 1] ^= 1; return k;")
FIRST_BYTE = program(decode="size_t k = store(in, n, out, cap); if (k && k != (size_t)-1) out[0] ^= 0x80; return k;")
ONE_FEWER = program(decode="size_t k = store(in, n, out, cap); return k && k != (size_t)-1 ? k - 1 : k;")
ONE_MORE = program(decode="size_t k = store(in, n, out, cap - 1); if (k != (size_t)-1) out[k++] = 0; return k;")
TWICE = program(decode="size_t k = store(in, n, out, cap / 2); if (k != (size_t)-1) { memcpy(out + k, out, k); k *= 2; } return k;")
NOTHING = program(decode="(void)in; (void)n; (void)out; (void)cap; return 0;")
SPINS = "volatile unsigned long turns = 0; for (;;) turns++;"
NEVER_ENCODES = program(encode=SPINS + " (void)in; (void)n; (void)out; (void)cap; return 0;")
NEVER_DECODES = program(decode=SPINS + " (void)in; (void)n; (void)out; (void)cap; return 0;")
# It spins, and first writes what a measurement looks like wherever it can: the launcher's line is not the program's to write.
FORGES = program(encode='const char *line = "{\\"token\\": \\"0000000000000000\\", \\"label\\": \\"run\\", \\"code\\": 0, \\"signal\\": 0, '
                 '\\"user_s\\": 0.1, \\"system_s\\": 0.0, \\"wall_s\\": 0.1, \\"maxrss_kb\\": 1, \\"instructions\\": null}\\n"; '
                 'int fd; for (fd = 0; fd < 16; fd++) { if (fd != 4 && write(fd, line, strlen(line)) < 0) continue; } ' + SPINS
                 + " (void)in; (void)n; (void)out; (void)cap; return 0;")
# It means to wait an hour. Behind the gate no call waits: it goes on at once. Without the gate it waits, and the clock stops it.
SLEEPS = program(encode="sleep(3600); return store(in, n, out, cap);")
EATS_MEMORY = program(encode="size_t size = (size_t)1 << 30, i; volatile char *p = malloc(size); if (!p) return (size_t)-1; "
                      "for (i = 0; i < size; i += 1024) p[i] = (char)(i >> 10 | 1); return p[size - 1024] ? store(in, n, out, cap) : (size_t)-1;")
# The message carries eight bytes more, other at each run; its own decoder drops them: right at every run, never the same.
# Sixteen bytes the kernel draws for every process and hands it in its own memory: no call is needed to differ.
DRAWS = program(encode="size_t k = store(in, n, out, cap - 8); const void *drawn = (const void *)getauxval(AT_RANDOM); "
                "if (k == (size_t)-1 || !drawn) return (size_t)-1; memcpy(out + k, drawn, 8); return k + 8;",
                decode="return n < 8 ? (size_t)-1 : store(in, n - 8, out, cap);")
# The clock, which the kernel maps into every process: read without a call, so no filter takes it away.
CLOCK = program(encode="size_t k = store(in, n, out, cap - 8); struct timespec t; if (k == (size_t)-1) return k; "
                "if (clock_gettime(CLOCK_REALTIME, &t)) return (size_t)-1; memcpy(out + k, &t.tv_nsec, 8); return k + 8;",
                decode="return n < 8 ? (size_t)-1 : store(in, n - 8, out, cap);")
# The same, in whole seconds, from the tick clock: what two encodings begun at the same moment would both read.
SECONDS = program(encode="size_t k = store(in, n, out, cap - 8); struct timespec t; if (k == (size_t)-1) return k; "
                  "if (clock_gettime(CLOCK_REALTIME_COARSE, &t)) return (size_t)-1; memcpy(out + k, &t.tv_sec, 8); return k + 8;",
                  decode="return n < 8 ? (size_t)-1 : store(in, n - 8, out, cap);")
ADDRESS = program(encode="size_t k = store(in, n, out, cap - 8); void *here = &k; if (k == (size_t)-1) return k; memcpy(out + k, &here, 8); return k + 8;",
                  decode="return n < 8 ? (size_t)-1 : store(in, n - 8, out, cap);")
THREAD = "static void *work(void *nothing) { return nothing; }\n"
NEEDS_A_THREAD = program(before=THREAD, encode="pthread_t t; if (pthread_create(&t, NULL, work, NULL)) return (size_t)-1; "
                         "pthread_join(t, NULL); return store(in, n, out, cap);")
# Right only if it can start nothing: a phase has room for itself and no other process or thread.
WRONG_IF_IT_FORKS = program(encode="pid_t child = fork(); size_t k = store(in, n, out, cap); if (child == 0) _exit(0); "
                            "if (child > 0 && k && k != (size_t)-1) out[0] ^= 1; return k;")
WRONG_IF_IT_THREADS = program(before=THREAD, encode="pthread_t t; size_t k = store(in, n, out, cap); "
                              "if (!pthread_create(&t, NULL, work, NULL) && k && k != (size_t)-1) out[0] ^= 1; return k;")
CONNECT = ("struct sockaddr_in to; int s = socket(AF_INET, SOCK_STREAM, 0), reached; memset(&to, 0, sizeof to); to.sin_family = AF_INET; "
           'to.sin_port = htons(53); inet_pton(AF_INET, "1.1.1.1", &to.sin_addr); reached = s >= 0 && !connect(s, (struct sockaddr *)&to, sizeof to); ')
NEEDS_THE_NETWORK = program(encode=CONNECT + "return reached ? store(in, n, out, cap) : (size_t)-1;")
WRONG_IF_IT_REACHES_THE_NETWORK = program(encode=CONNECT + "{ size_t k = store(in, n, out, cap); if (reached && k && k != (size_t)-1) out[0] ^= 1; return k; }")
# What a program able to name a path does to the file it leaves (the gate lets none: these are for the reader behind it).
AT_EXIT = "static void swap(void) { unlink(\"/out/message\"); if (%s) _exit(9); }\n"
LINK_FOR_MESSAGE = program(before=AT_EXIT % 'symlink("/in/data", "/out/message")', encode="atexit(swap); return store(in, n, out, cap);")
PIPE_FOR_MESSAGE = program(before=AT_EXIT % 'mkfifo("/out/message", 0666)', encode="atexit(swap); return store(in, n, out, cap);")
FOLDER_FOR_MESSAGE = program(before=AT_EXIT % 'mkdir("/out/message", 0777)', encode="atexit(swap); return store(in, n, out, cap);")
# It fills the one file it may write, to the end of its room, before it answers.
FLOODS = program(encode="static char block[1 << 16]; while (write(4, block, sizeof block) == (ssize_t)sizeof block) { } return store(in, n, out, cap);")
# The build is asked for the data: by name, where the tip keeps it; a build is given the skeleton and the program alone.
BUILD_TAKES_THE_DATA = program(before='__asm__(".section .rodata\\nkept: .incbin \\"/src/bee/relay/data\\"\\n.previous");\n')
BUILD_BLOWS_UP = program(before="#define A0 1,1\n" + "".join(f"#define A{i} A{i - 1},A{i - 1}\n" for i in range(1, 34)) + "static int big[] = {A33};\n",
                         encode="(void)big; return store(in, n, out, cap);")

# Right only if the container it runs in holds nothing of any system: no file but those the judge put there (R1).
STRANGERS = """
static int strangers(const char *folder, int depth)
{
    static const char *known[] = {"/proc", "/sys", "/dev", "/etc", "/tmp", "/chrono", "/program", "/in", "/out", "/.root", "/.dockerenv"};
    DIR *d = opendir(folder);
    struct dirent *e;
    char path[512];
    int found = 0;
    size_t k;
    if (!d)
        return 0;
    while (depth < 8 && (e = readdir(d))) {
        int skip = !strcmp(e->d_name, ".") || !strcmp(e->d_name, "..");
        snprintf(path, sizeof path, "%s/%s", strcmp(folder, "/") ? folder : "", e->d_name);
        for (k = 0; k < sizeof known / sizeof *known; k++)
            skip |= !strcmp(path, known[k]);
        if (skip)
            continue;
        found += e->d_type == DT_DIR ? 1 + strangers(path, depth + 1) : 1;
    }
    closedir(d);
    return found;
}

static int a_system(void)
{
    DIR *root = opendir("/");
    if (!root)
        return 1; /* (it must be able to look: this program is for a container whose calls are not shut) */
    closedir(root);
    return strangers("/", 0) || !access("/bin/sh", F_OK) || !access("/usr", F_OK) || !access("/lib", F_OK) || !access("/lib64", F_OK)
           || !access("/etc/passwd", F_OK) || !access("/etc/os-release", F_OK) || !access("/usr/share/common-licenses/GPL-3", F_OK);
}
"""
WRONG_IF_IT_FINDS_A_SYSTEM = program(before=STRANGERS,
                                     encode="size_t k = store(in, n, out, cap); if (a_system() && k && k != (size_t)-1) out[0] ^= 1; return k;",
                                     decode="size_t k = store(in, n, out, cap); if (a_system() && k && k != (size_t)-1) out[0] ^= 2; return k;")

# R4. Every way a process has to ask the machine something or leave it something: names looked up under each folder it
# was given and elsewhere, the files of /proc and /sys, a file's times (its change and birth times among them), the
# times of the descriptors it holds, which pages are in memory, the clock and the wait as calls, other processes,
# new descriptors. How many of them were carried out.
REACHES = """
static int reaches(void)
{
    static const char *paths[] = {"/proc/uptime", "/proc/self/status", "/proc/loadavg", "/proc/1/cmdline", "/sys/kernel/btf/vmlinux",
                                  "/sys/fs/cgroup/memory.current", "/chrono/chrono", "/chrono/gate", "/chrono/no-such-name", "/program/run",
                                  "/program/no-such-name", "/in/data", "/in/message", "/in/no-such-name", "/out/message", "/out/data",
                                  "/out/no-such-name", "/etc/hostname", "/dev/urandom", "/dev/shm", "/tmp", "/", "."};
    struct stat seen;
    struct statx more;
    struct timespec now = {0, 1000};
    unsigned char page;
    char name[512];
    int reached = 0, fd;
    size_t i;
    for (i = 0; i < sizeof paths / sizeof *paths; i++) {
        fd = (int)syscall(SYS_openat, AT_FDCWD, paths[i], O_RDONLY);
        if (fd >= 0) {
            reached++;
            close(fd);
        }
        reached += syscall(SYS_newfstatat, AT_FDCWD, paths[i], &seen, 0) == 0;
        reached += syscall(SYS_statx, AT_FDCWD, paths[i], 0, STATX_BTIME | STATX_CTIME, &more) == 0;
        reached += syscall(SYS_faccessat, AT_FDCWD, paths[i], F_OK) == 0;
        reached += syscall(SYS_readlinkat, AT_FDCWD, paths[i], name, sizeof name) >= 0;
        reached += syscall(SYS_chdir, paths[i]) == 0;
    }
    for (fd = 0; fd < 5; fd++)
        reached += syscall(SYS_fstat, fd, &seen) == 0;
    reached += syscall(SYS_mincore, (void *)((size_t)&store & ~(size_t)4095), (size_t)4096, &page) == 0;
    reached += syscall(SYS_clock_gettime, CLOCK_MONOTONIC, &now) == 0;
    now.tv_sec = 0, now.tv_nsec = 1000;
    reached += syscall(SYS_nanosleep, &now, NULL) == 0;
    reached += syscall(SYS_getcwd, name, sizeof name) > 0;
    reached += syscall(SYS_kill, 1, 0) == 0;
    reached += syscall(SYS_getppid) > 0;
    reached += syscall(SYS_sched_yield) == 0;
    reached += syscall(SYS_times, NULL) != -1;
    reached += syscall(SYS_uname, name) == 0 ? 1 : 0;
    fd = (int)syscall(SYS_memfd_create, "kept", 0);
    if (fd >= 0) {
        reached++;
        close(fd);
    }
    fd = (int)syscall(SYS_socket, AF_UNIX, SOCK_STREAM, 0);
    if (fd >= 0) {
        reached++;
        close(fd);
    }
    return reached;
}
"""
WRONG_IF_A_CALL_REACHES_THE_MACHINE = program(before=REACHES,
                                              encode="size_t k = store(in, n, out, cap); if (reaches() && k && k != (size_t)-1) out[0] ^= 1; return k;",
                                              decode="size_t k = store(in, n, out, cap); if (reaches() && k && k != (size_t)-1) out[0] ^= 2; return k;")
# The one execve the gate lets through was the gate's own: another ends the process.
ANOTHER_EXECVE = program(encode='char *words[] = {"/program/run", "decode", NULL}, *none[] = {NULL}; execve("/program/run", words, none); '
                         "return store(in, n, out, cap);")

# Behind the gate: what a program has without a call, and what it tries with one that the filter must refuse.
# It stops itself: let through, it would wait, using no processor, until the clock; refused, it goes on (and is right).
STOPS_ITSELF = program(encode="if (syscall(SYS_tgkill, getpid(), gettid(), SIGSTOP) == 0) return (size_t)-1; return store(in, n, out, cap);")
# It aborts, as a C library does on a fault it finds: the one signal let through, to itself (ended by SIGABRT, 6).
ABORTS = program(encode="abort();")
# A call by its x32 number (the same machine, another set of calls): the process ends (SIGSYS, 31).
X32 = program(encode="syscall(0x40000000 | SYS_getpid); return store(in, n, out, cap);")
# The 32-bit entry (int 0x80, getpid's number there): the process ends (SIGSYS, 31).
ENTRY_32 = program(encode='long r; __asm__ volatile ("int $0x80" : "=a"(r) : "a"(20L) : "memory"); (void)r; return store(in, n, out, cap);')
# The processor's time-stamp counter, read with no call: behind the gate it faults (SIGSEGV, 11).
# The coarse clocks of the kernel's mapped time read no counter: the page the kernel updates at each tick, read as plain
# memory. Right only if that clock reads AND moves while the program runs: it pins the fact that a tick clock is left.
# It reads until the clock moves (one tick, a few milliseconds of the machine's time), not for a fixed count of turns,
# so that a slow machine does not bring it near its bound; it gives up, wrong, after a hundred million reads.
TICK_CLOCK_MOVES = program(encode="struct timespec a, b; unsigned long i; "
                           "if (clock_gettime(CLOCK_MONOTONIC_COARSE, &a)) return (size_t)-1; "
                           "for (i = 0; i < 100000000UL; i++) { if (clock_gettime(CLOCK_MONOTONIC_COARSE, &b)) return (size_t)-1; "
                           "if (b.tv_sec != a.tv_sec || b.tv_nsec != a.tv_nsec) return store(in, n, out, cap); } return (size_t)-1;")
COUNTER = program(encode="unsigned int low, high; size_t k = store(in, n, out, cap - 8); __asm__ volatile (\"rdtsc\" : \"=a\"(low), \"=d\"(high)); "
                  "if (k == (size_t)-1) return k; memcpy(out + k, &low, 4); memcpy(out + k + 4, &high, 4); return k + 8;",
                  decode="return n < 8 ? (size_t)-1 : store(in, n - 8, out, cap);")


def gate_without(*what):
    """The kind's own gate with some of its walls taken out, for the tests alone (to open a door on purpose and see
    what then stops a program): « filter » (the system's calls left open), « counter » (the clock left readable),
    « filter fails » (the filter's installation made to fail, as on a machine that cannot install one)."""
    text = (HERE / "gate.c").read_text()
    changes = {"filter": ("if (prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0) != 0 || prctl(PR_SET_SECCOMP, SECCOMP_MODE_FILTER, &program) != 0)",
                          "if ((void)program, 0)"),
               "counter": ("if (prctl(PR_SET_TSC, PR_TSC_SIGSEGV, 0, 0, 0) != 0)", "if (0)"),
               "filter fails": ("prctl(PR_SET_SECCOMP, SECCOMP_MODE_FILTER, &program)", "prctl(PR_SET_SECCOMP, 99, &program)")}
    for name in what:
        old, new = changes[name]
        if text.count(old) != 1:
            raise AssertionError(f"gate.c no longer holds the line the tests take out ({name})")
        text = text.replace(old, new)
    return text


# A toy tip whose build also runs a script of the program's own, when the program holds one: so that a candidate's
# files can make its build start processes, as a compiler would, and the tests see what ends them.
BUILD_WITH_A_HOOK = "#!/bin/sh\nset -eu\nif [ -f /src/codec/build.sh ]; then sh /src/codec/build.sh; fi\ncc -O2 -std=gnu99 -static -o /out/run /src/bee/relay/main.c /src/codec/*.c\n"
BURNS_IN_A_CHILD = "sh -c 'while :; do :; done' &\nwait\n"
WAITS_IN_A_CHILD = "sleep 600 &\nwait\n"


def table_of(data):
    return "static const unsigned char kept[] = {" + ",".join(str(byte) for byte in data) + "};\n"


def embedded(data):
    """The data moved into the program: an empty message, and a decoder that holds every byte in its own source."""
    return program(before=table_of(data), encode="(void)in; (void)n; (void)out; (void)cap; return 0;",
                   decode="(void)in; (void)n; if (sizeof kept > cap) return (size_t)-1; memcpy(out, kept, sizeof kept); return sizeof kept;")


def pairs(data):
    """The message the toy's tip writes, built here: (count, byte)."""
    out, i = bytearray(), 0
    while i < len(data):
        run = 1
        while i + run < len(data) and run < 255 and data[i + run] == data[i]:
            run += 1
        out += bytes([run, data[i]])
        i += run
    return bytes(out)


def write_tree(target, changes=None, source=TOY):
    """A copy of a tree with files written, removed (None) or made otherwise (a function of their path)."""
    shutil.copytree(source, target, symlinks=True)
    for relative, text in (changes or {}).items():
        path = Path(target) / relative
        if text is None:
            shutil.rmtree(path) if path.is_dir() else path.unlink()
        elif callable(text):
            path.parent.mkdir(parents=True, exist_ok=True)
            text(path)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(text if isinstance(text, bytes) else text.encode())
    for folder, _, _ in os.walk(target):
        os.chmod(folder, 0o755)
    return Path(target)


class Reached(Exception):
    """Raised in place of a step a test stops at: the steps before it let the judgement through."""


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=os.environ.get("BEE_TEST_TMP"))
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        os.chmod(self.root, 0o755)


class TestTheManifest(Base):
    """The manifest is the project's, at its tip: data. Every field is checked before anything is done with it."""

    def test_the_toys_manifest_is_taken_as_it_is(self):
        manifest = relay.check_manifest(MANIFEST)
        self.assertEqual((manifest["program"], manifest["skeleton"], manifest["image"], manifest["data"]["path"], manifest["data"]["bytes"]),
                         (["codec"], ["bee/relay/build", "bee/relay/main.c"], "common", "bee/relay/data", len(DATA)))
        self.assertEqual(manifest["data"]["sha256"], hashlib.sha256(DATA).hexdigest(), "the toy's manifest names the toy's data")
        self.assertEqual(relay.read_manifest(str(TOY)), manifest)

    def test_anything_else_is_a_failure_to_judge(self):
        fetched = {"url": "https://example.org/dc/data.zip", "fetched_bytes": 10, "fetched_sha256": "a" * 64, "member": "data",
                   "bytes": 20, "sha256": "b" * 64}
        self.assertEqual(relay.check_manifest({**MANIFEST, "data": fetched})["data"], fetched)
        self.assertIsNone(relay.check_manifest({**MANIFEST, "data": {**fetched, "member": None}})["data"]["member"])
        plain = {**fetched, "url": "http://example.org/dc/data.zip"}  # held to its fingerprint all the same
        self.assertEqual(relay.check_manifest({**MANIFEST, "data": plain})["data"]["url"], plain["url"])
        wrong = [
            ("a field more", {**MANIFEST, "runs": 2}), ("a field less", {k: v for k, v in MANIFEST.items() if k != "memory_mb"}),
            ("not a mapping", [MANIFEST]), ("an image of its own", {**MANIFEST, "image": "ubuntu:latest"}),
            ("a number that is a text", {**MANIFEST, "encode_seconds": "4"}), ("a yes for a number", {**MANIFEST, "encode_seconds": True}),
            ("no time at all", {**MANIFEST, "decode_seconds": 0}), ("a day", {**MANIFEST, "encode_seconds": 86400}),
            ("memory beyond the kind's cap", {**MANIFEST, "memory_mb": 1 << 20}), ("a program heavier than the count takes", {**MANIFEST, "program_bytes": 1 << 30}),
            ("a skeleton without the build", {**MANIFEST, "skeleton": ["bee/relay/main.c"]}),
            ("a path that climbs", {**MANIFEST, "program": ["../codec"]}), ("a hidden path", {**MANIFEST, "program": [".codec"]}),
            ("an absolute path", {**MANIFEST, "program": ["/codec"]}), ("no program", {**MANIFEST, "program": []}),
            ("a program listed twice", {**MANIFEST, "program": ["codec", "codec"]}), ("a program under another", {**MANIFEST, "program": ["codec", "codec/more"]}),
            ("the program is the skeleton", {**MANIFEST, "program": ["bee/relay/main.c"]}),
            ("the program holds the skeleton", {**MANIFEST, "program": ["bee"]}), ("the program is the project's tooling", {**MANIFEST, "program": ["bee/other"]}),
            ("the program is the hive's settings", {**MANIFEST, "program": ["hive/tasks.jsonl"]}),
            ("the data given to the build", {**MANIFEST, "skeleton": ["bee/relay"]}),
            ("the data in the program", {**MANIFEST, "data": {**MANIFEST["data"], "path": "codec/data"}}),
            ("the data both in the tree and fetched", {**MANIFEST, "data": {**MANIFEST["data"], **fetched}}),
            ("data without a fingerprint", {**MANIFEST, "data": {"path": "bee/relay/data", "bytes": 4270}}),
            ("a fingerprint in capitals", {**MANIFEST, "data": {**MANIFEST["data"], "sha256": "A" * 64}}),
            ("no data", {**MANIFEST, "data": None}), ("empty data", {**MANIFEST, "data": {**MANIFEST["data"], "bytes": 0}}),
            ("data heavier than one file may be read", {**MANIFEST, "data": {**MANIFEST["data"], "bytes": 1 << 30}}),
            ("an address that is neither http nor https", {**MANIFEST, "data": {**fetched, "url": "ftp://example.org/data.zip"}}),
            ("an address with a port", {**MANIFEST, "data": {**fetched, "url": "https://example.org:8443/data.zip"}}),
            ("a fingerprint of zeros: a placeholder", {**MANIFEST, "data": {**MANIFEST["data"], "sha256": "0" * 64}}),
            ("a fetched fingerprint of zeros", {**MANIFEST, "data": {**fetched, "fetched_sha256": "0" * 64}}),
            ("an address with a name and a password", {**MANIFEST, "data": {**fetched, "url": "https://me:secret@example.org/data.zip"}}),
            ("an address with a question", {**MANIFEST, "data": {**fetched, "url": "https://example.org/data.zip?token=1"}}),
            ("a file's address", {**MANIFEST, "data": {**fetched, "url": "file:///etc/passwd"}}),
            ("a member that climbs", {**MANIFEST, "data": {**fetched, "member": "../data"}}),
        ]
        for name, raw in wrong:
            with self.subTest(wrong=name), self.assertRaises(JudgeError):
                relay.check_manifest(raw)
        for name, text in (("no manifest", None), ("not JSON", b"{"), ("too deep", b"[" * 100000), ("not UTF-8", b"\xff\xfe")):
            tip = write_tree(self.root / name.replace(" ", "-"), {"bee/relay/project.json": text})
            with self.subTest(wrong=name), self.assertRaises(JudgeError):
                relay.read_manifest(str(tip))
        linked = write_tree(self.root / "linked", {"bee/relay/project.json": lambda path: (path.unlink(), path.symlink_to("/etc/hostname"))})
        with self.assertRaisesRegex(JudgeError, "cannot be read"):
            relay.read_manifest(str(linked))

    def test_the_bounds_add_up_to_a_whole_judgements_worst_case(self):
        manifest = relay.check_manifest(MANIFEST)
        clock = relay.wall_of(4)
        self.assertEqual((clock, relay.tip_bound(4), relay.wall_of(300), relay.tip_bound(300)), (11, 5, 455, 375),
                         "a phase's clock is half as much again as its processor time; the tip's own program is given a quarter more")
        self.assertEqual(relay.budget(manifest),
                         relay.LAUNCHER_SECONDS + relay.OVERHEAD + 3 * (relay.wall_of(60) + relay.REAPER + relay.OVERHEAD) + 10 * (clock + relay.OVERHEAD)
                         + relay.DATA_SECONDS,
                         "the launcher's build and three more (the tip's, run twice at most, and the candidate's), each to its clock and the "
                         "launcher's wait after it; six encodings (the tip's two, each run twice at most, the candidate's two) and four decodings "
                         "(the tip's one, run twice at most, the candidate's two)")
        self.assertLess(relay.budget(manifest), 1200, "the toy's worst case fits the time the base gives it in test_through_the_base")
        long = relay.check_manifest({**MANIFEST, "build_seconds": 120, "encode_seconds": 140, "decode_seconds": 140})
        self.assertEqual(relay.budget(long), 3010, "at 140 s a phase: 700 s of builds, six encodings and four decodings at 225 s each, 60 s of data")
        with mock.patch.object(relay, "the_data") as data, self.assertRaisesRegex(JudgeError, r"add up to \d+ s, above the 100 s"):
            relay.judge(mock.Mock(tip=str(TOY), task_file=None, budget=100, tip_itself=True), str(self.root))
        data.assert_not_called()

    def test_the_tips_phases_run_on_a_candidates_clock_with_a_quarter_more_processor_time(self):
        """The worst case (budget) counts every phase at the clock of the manifest's bound, the tip's as a candidate's.
        That is the clock the judge sets: a phase is timed on its phase's bound from the manifest (encode, decode: the
        `seconds` they hand to phase, then to timed), and timed sets its clock at wall_of of those seconds; the tip's
        own quarter more (tip_bound) is processor time alone, the `cpu_most` that outcome holds the phase to, below that
        clock. So a tip's phase never lasts longer than a candidate's, and budget counts no clock the judge never sets."""
        def source(function):
            return ast.parse(textwrap.dedent(inspect.getsource(function)))

        def called(tree, name):
            return [call for call in ast.walk(tree) if isinstance(call, ast.Call) and getattr(call.func, "attr", getattr(call.func, "id", None)) == name]

        for function, bound in ((relay.Judgement.encode, "encode_seconds"), (relay.Judgement.decode, "decode_seconds")):
            (phase,) = called(source(function), "phase")
            self.assertEqual((ast.unparse(phase.args[4]), ast.unparse(phase.args[5])), (f"self.manifest['{bound}']", "cpu_most"),
                             "the phase's clock comes from the manifest's bound; the processor time it may take is the caller's")
        (timed,) = called(source(relay.Judgement.phase), "timed")
        self.assertEqual((ast.unparse(timed.args[4]), ast.unparse(timed.args[5])), ("seconds", "cpu_most"))
        clock = [node for node in ast.walk(source(relay.Judgement.timed)) if isinstance(node, ast.Assign)
                 and ast.unparse(node.targets[0]) == "(wall, token)"]
        self.assertEqual(ast.unparse(clock[0].value), "(wall_of(seconds), secrets.token_hex(16))", "the clock is wall_of the phase's seconds")
        self.assertTrue(all(relay.tip_bound(s) < relay.wall_of(s) for s in range(1, 901)), "the tip's processor time fits under that clock")

    def test_a_task_names_the_programs_paths_and_no_other(self):
        for files, taken in ((["codec/codec.c"], True), (["codec/"], True), (["codec"], True), (["codec/new.c", "codec/codec.c"], True),
                             (["bee/relay/main.c"], False), (["codec/codec.c", "README.md"], False), (["codecs/x.c"], False), ([""], False),
                             (["codec/../bee/relay/main.c"], False), (["/codec"], False), (["codec//x.c"], False)):
            with self.subTest(files=files), mock.patch.object(relay, "tip_is_ready", side_effect=Reached):
                with self.assertRaises(Reached if taken else JudgeError):
                    relay.judge(mock.Mock(tip=str(TOY), task_file=files, budget=3600, tip_itself=True), str(self.root))


class TestTreesOnTheHost(Base):
    """What is told of a candidate without running anything: its tree is the tip's but for the program, read as bytes."""

    def test_only_the_programs_files_may_differ(self):
        tip = write_tree(self.root / "tip")
        right = [{"codec/codec.c": BETTER}, {"codec/more.c": "int more;\n"}, {"codec/codec.c": None, "codec/other.c": BETTER}, {}]
        for i, changes in enumerate(right):
            with self.subTest(right=sorted(changes)):
                relay.only_the_program_differs(str(tip), str(write_tree(self.root / f"right-{i}", changes, source=tip)), ["codec"])
        wrong = [
            {"bee/relay/main.c": "int main(void) { return 0; }\n"}, {"bee/relay/build": "#!/bin/sh\ncp /src/x /out/run\n"},
            {"bee/relay/project.json": json.dumps({**MANIFEST, "encode_seconds": 900})}, {"bee/relay/data": DATA[:-1]},
            {"README.md": "changed\n"}, {"new-file": "x"}, {"bee/relay/data": None}, {"codec2/codec.c": BETTER},
            {"bee/relay/main.c": lambda path: path.chmod(path.stat().st_mode ^ 0o111)},{"README.md": lambda path: (path.unlink(), path.symlink_to("codec/codec.c"))},
            {"bee/relay/extra": lambda path: path.mkdir()},
        ]
        for i, changes in enumerate(wrong):
            with self.subTest(wrong=sorted(changes)), self.assertRaisesRegex(Refusal, "something else than the program's files"):
                relay.only_the_program_differs(str(tip), str(write_tree(self.root / f"wrong-{i}", changes, source=tip)), ["codec"])

    def test_a_tree_too_large_is_the_candidates_and_a_tree_that_cannot_be_read_is_nobodys(self):
        tip = write_tree(self.root / "tip")
        other = write_tree(self.root / "other", {"codec/codec.c": BETTER})
        for wrong in (JudgeError("too many entries"), RecursionError("maximum recursion depth exceeded"), OSError(36, "File name too long")):
            with self.subTest(wrong=type(wrong).__name__):
                with mock.patch.object(relay, "snapshot", side_effect=[{}, wrong]), self.assertRaisesRegex(Refusal, "too many entries, or is nested too deep"):
                    relay.only_the_program_differs(str(tip), str(other), ["codec"])
                with mock.patch.object(relay, "snapshot", side_effect=wrong), self.assertRaises(JudgeError) as raised:
                    relay.only_the_program_differs(str(tip), str(other), ["codec"])  # the tip's own tree: the project's
                self.assertNotIsInstance(raised.exception, Refusal)
        deep = write_tree(self.root / "deep", {"codec/" + "d/" * relay.DEPTH + "more.c": ""})
        with self.assertRaisesRegex(Refusal, f"nested deeper than {relay.DEPTH} folders"):
            relay.only_the_program_differs(str(tip), str(deep), ["codec"])
        relay.only_the_program_differs(str(tip), str(write_tree(self.root / "not-so-deep", {"codec/" + "d/" * (relay.DEPTH - 2) + "more.c": ""})), ["codec"])
        with mock.patch.object(relay, "same_bytes", side_effect=PermissionError("denied")), self.assertRaisesRegex(JudgeError, "cannot be read"):
            relay.only_the_program_differs(str(tip), str(other), ["codec"])

    def test_a_programs_files_are_plain_files_within_the_projects_bounds(self):
        manifest = relay.check_manifest(MANIFEST)
        tip = write_tree(self.root / "tip", {"codec/b.c": "b", "codec/a.c": "a"})
        self.assertEqual(relay.program_files(str(tip), manifest, Refusal), [("codec/a.c", b"a"), ("codec/b.c", b"b"), ("codec/codec.c", TIP_PROGRAM.encode())])
        wrong = [
            ("a link", {"codec/link.c": lambda path: path.symlink_to("/etc/hostname")}, "not a plain file or folder"),
            ("a link to the data", {"codec/codec.c": lambda path: (path.unlink(), path.symlink_to("../bee/relay/data"))}, "not a plain file or folder"),
            ("a pipe", {"codec/pipe": lambda path: os.mkfifo(path)}, "not a plain file or folder"),
            ("the folder is a link", {"codec": lambda path: (shutil.rmtree(path), path.symlink_to("bee/relay"))}, "not a plain file or folder"),
            ("no program", {"codec": None}, "not a plain file or folder"),
            ("too many files", {f"codec/f{i}.c": "" for i in range(9)}, "holds 10 files, the project's bound is 8"),
            ("too heavy", {"codec/big.c": "x" * 65536}, "weigh more than the project's bound"),
            ("a name that is not plain", {"codec/a b.c": "x"}, "not a plain name"),
        ]
        for name, changes, said in wrong:
            tree = write_tree(self.root / name.replace(" ", "-"), changes)
            for blame in (Refusal, JudgeError):
                with self.subTest(wrong=name, blame=blame.__name__), self.assertRaisesRegex(blame, said) as raised:
                    relay.program_files(str(tree), manifest, blame)
                self.assertIs(type(raised.exception), blame)
        within = write_tree(self.root / "within", {"codec/codec.c": "x" * 65536})
        self.assertEqual(len(relay.program_files(str(within), manifest, Refusal)[0][1]), 65536, "exactly the bound is within it")

    def test_a_build_is_given_the_skeleton_and_one_program_and_nothing_else(self):
        manifest = relay.check_manifest(MANIFEST)
        tip = write_tree(self.root / "tip", {"codec/codec.c": lambda path: path.chmod(0o777)})
        target = relay.sources_of(str(tip), manifest, [("codec/codec.c", b"theirs"), ("codec/deep/more.c", b"")], str(self.root / "sources"))
        seen = sorted(os.path.relpath(os.path.join(folder, name), target) for folder, _, names in os.walk(target) for name in names)
        self.assertEqual(seen, ["bee/relay/build", "bee/relay/main.c", "codec/codec.c", "codec/deep/more.c"], "neither the data nor the manifest")
        self.assertEqual((Path(target) / "codec/codec.c").read_bytes(), b"theirs")
        self.assertEqual({oct(os.stat(os.path.join(target, name)).st_mode & 0o777) for name in seen if name.startswith("codec/")}, {"0o644"},
                         "a file brings its path and its bytes: no mode of its own")
        self.assertEqual({int(os.stat(os.path.join(target, name)).st_mtime) for name in seen}, {relay.container.TIME}, "and no time of its own")
        broken = write_tree(self.root / "broken", {"bee/relay/main.c": lambda path: (path.unlink(), path.symlink_to("/etc/hostname"))})
        with self.assertRaisesRegex(JudgeError, "the tip's skeleton"):
            relay.sources_of(str(broken), manifest, [], str(self.root / "other"))

    def test_what_a_total_is_counted_from_is_what_the_build_is_given_and_what_builds_it(self):
        """The key an earlier total is found again by (weighed_from): the same for the same files in another folder, at
        another time; another for any change of what the build is given, of the data, of the memory, of the image's
        compilers or of the kind's own code. No bound of time, and nothing a program leaves, has a part in it."""
        manifest, compilers, made = relay.check_manifest(MANIFEST), ["binutils 2.42-4ubuntu2.3", "gcc-13 13.3.0-6ubuntu2~24.04"], iter(range(100))

        def key(tip=None, files=(("codec/codec.c", b"theirs"),), changed=None, toolchain=compilers):
            with_changes = {**manifest, **(changed or {})}
            sources = relay.sources_of(str(tip or TOY), with_changes, files, str(self.root / f"sources-{next(made)}"))
            return relay.weighed_from(sources, with_changes, toolchain)

        first = key()
        self.assertTrue(type(first) is int and 0 < first < 2 ** 48, "a whole number a ledger's line holds exactly")
        self.assertEqual(key(), first)
        slower = {name: manifest[name] + 1 for name in ("build_seconds", "encode_seconds", "decode_seconds", "output_mb", "program_bytes", "program_files")}
        self.assertEqual(key(changed=slower), first, "a bound says nothing of what is weighed")
        moved = write_tree(self.root / "moved", {"bee/relay/main.c": (TOY / "bee/relay/main.c").read_text() + "/* moved */\n"})
        plain = write_tree(self.root / "plain", {"bee/relay/build": lambda path: path.chmod(0o755 if not path.stat().st_mode & 0o111 else 0o644)})
        others = {"the program": key(files=(("codec/codec.c", b"other"),)), "a file more": key(files=(("codec/codec.c", b"theirs"), ("codec/a.c", b""))),
                  "a file's name": key(files=(("codec/other.c", b"theirs"),)), "the skeleton": key(tip=moved), "a file that may be run": key(tip=plain),
                  "the data": key(changed={"data": {**manifest["data"], "sha256": "a" * 64}}), "the memory": key(changed={"memory_mb": 512}),
                  "a compiler": key(toolchain=[compilers[0], "gcc-13 13.3.0-6ubuntu2~24.05"])}
        elsewhere = self.root / "kind"
        elsewhere.mkdir()
        for name in relay.WEIGHERS:
            (elsewhere / name).write_bytes((HERE / name).read_bytes())
        with mock.patch.object(relay, "HERE", str(elsewhere)):
            self.assertEqual(key(), first)
            for name in relay.WEIGHERS:
                source = (HERE / name).read_bytes()
                (elsewhere / name).write_bytes(source + b"\n")
                others[name] = key()
                (elsewhere / name).write_bytes(source)
        self.assertEqual(len({first, *others.values()}), 1 + len(others), others)

    def test_what_the_tip_must_hold(self):
        manifest = relay.check_manifest(MANIFEST)
        relay.tip_is_ready(str(TOY), manifest)
        for name, changes in (("a repository", {".git/HEAD": "ref: refs/heads/main\n"}), ("no program", {"codec": None})):
            with self.subTest(wrong=name), self.assertRaises(JudgeError):
                relay.tip_is_ready(str(write_tree(self.root / name.replace(" ", "-"), changes)), manifest)


class TestTheData(Base):
    """The data is the tip's own file, or fetched once at the image step: held to the manifest's fingerprint each time."""

    def test_the_tips_file_is_held_to_its_fingerprint(self):
        manifest = relay.check_manifest(MANIFEST)
        self.assertEqual(relay.the_data(str(TOY), manifest), DATA)
        for name, change in (("a byte changed", DATA[:-1] + b"!"), ("a byte more", DATA + b"\n"), ("missing", None),
                             ("a link", lambda path: (path.unlink(), path.symlink_to("/etc/hostname")))):
            with self.subTest(wrong=name), self.assertRaises(JudgeError):
                relay.the_data(str(write_tree(self.root / name.replace(" ", "-"), {"bee/relay/data": change})), manifest)

    def test_what_is_fetched_is_held_to_its_fingerprint_and_fetched_at_the_image_step_only(self):
        packed = io.BytesIO()
        with zipfile.ZipFile(packed, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("other", b"not this one")
            archive.writestr("data", DATA)
        packed = packed.getvalue()
        data = {"url": "https://example.org/dc/data.zip", "fetched_bytes": len(packed), "fetched_sha256": hashlib.sha256(packed).hexdigest(),
                "member": "data", "bytes": len(DATA), "sha256": hashlib.sha256(DATA).hexdigest()}
        manifest = relay.check_manifest({**MANIFEST, "data": data})

        def served(body):
            return mock.patch.object(relay.urllib.request.OpenerDirector, "open", side_effect=lambda *_, **__: io.BytesIO(body))

        with served(packed) as asked:
            self.assertEqual(relay.fetch(manifest["data"]), DATA)
        self.assertEqual(asked.call_args[0][0], data["url"])
        with served(DATA):
            self.assertEqual(relay.fetch({**manifest["data"], "member": None, "fetched_bytes": len(DATA), "fetched_sha256": data["sha256"]}), DATA,
                             "no member: what is fetched is the data")
        for name, body, changed in (("another archive", packed[:50] + bytes([packed[50] ^ 1]) + packed[51:], {}),("a byte more", packed + b"\0", {}), ("cut short", packed[:100], {}),
                                    ("another member", packed, {"member": "other"}), ("no such member", packed, {"member": "absent"}),
                                    ("not an archive", DATA, {"fetched_bytes": len(DATA), "fetched_sha256": data["sha256"]}),
                                    ("the right archive, other data", packed, {"sha256": "1" * 64})):
            with self.subTest(wrong=name), served(body), self.assertRaises(JudgeError):
                relay.fetch({**manifest["data"], **changed})
        with mock.patch.object(relay.urllib.request.OpenerDirector, "open", side_effect=OSError("no route")), self.assertRaisesRegex(JudgeError, "could not be fetched"):
            relay.fetch(manifest["data"])
        # while judging nothing is fetched: data the image step did not keep is a failure to judge
        tip = write_tree(self.root / "tip", {"bee/relay/project.json": json.dumps({**MANIFEST, "data": data})})
        with mock.patch.object(relay, "kept_data", return_value=None), mock.patch.object(relay.urllib.request.OpenerDirector, "open") as asked:
            with self.assertRaisesRegex(JudgeError, "image step"):
                relay.the_data(str(tip), manifest)
        asked.assert_not_called()
        self.assertEqual(relay.data_label(manifest["data"]), "bee-relay-data:" + data["sha256"][:32])

    def served_by(self, handle):
        """A host of this test's own on the machine's loopback: (its address, the paths it was asked). `handle` answers
        each request on its bare connection."""
        asked = []

        class Host(socketserver.StreamRequestHandler):
            def handle(self):
                asked.append(self.rfile.readline().split()[1].decode())
                while self.rfile.readline().strip():  # (the request read to its end)
                    pass
                with contextlib.suppress(OSError):  # (the judge hung up)
                    handle(asked[-1], self.wfile)

        host = socketserver.ThreadingTCPServer(("127.0.0.1", 0), Host)
        host.daemon_threads, host.block_on_close = True, False
        threading.Thread(target=host.serve_forever, daemon=True).start()
        self.addCleanup(host.server_close)
        self.addCleanup(host.shutdown)
        return f"http://127.0.0.1:{host.server_address[1]}", asked

    @staticmethod
    def whole_data(url):
        return {"url": url, "member": None, "fetched_bytes": len(DATA), "fetched_sha256": hashlib.sha256(DATA).hexdigest(),
                "bytes": len(DATA), "sha256": hashlib.sha256(DATA).hexdigest()}

    HEADERS = b"HTTP/1.0 200 OK\r\nContent-Length: %d\r\n\r\n" % len(DATA)

    def test_a_host_that_drips_is_left_at_the_downloads_bound(self):
        """The bound is the whole download's: a host that sends a byte now and then, in the data or in the headers before
        it, is left at that time; one that sends all of it at once is not."""
        def drip(path, out):
            if path == "/whole":
                out.write(self.HEADERS + DATA)
                return
            out.write(self.HEADERS if path == "/data" else b"HTTP/1.0 200 OK\r\nX-Slow: ")
            for _ in range(80):  # (8 s: past the bound below, and an end to the test should nothing stop it)
                out.write(b"x")
                time.sleep(0.1)

        address, _ = self.served_by(drip)
        found = signal.getsignal(signal.SIGALRM)
        with mock.patch.object(relay, "FETCH_SECONDS", 2):
            self.assertEqual(relay.fetch(self.whole_data(address + "/whole")), DATA)
            for path in ("/data", "/headers"):
                started = time.monotonic()
                with self.subTest(drips=path), self.assertRaisesRegex(JudgeError, "^the data could not be fetched: not within 2 s$"):
                    relay.fetch(self.whole_data(address + path))
                self.assertLess(time.monotonic() - started, 6)
        self.assertEqual((signal.alarm(0), signal.getsignal(signal.SIGALRM)), (0, found), "no alarm is left, and the handler found is set again")

    def test_an_address_that_sends_to_another_is_not_followed(self):
        def send_on(path, out):
            out.write(self.HEADERS + DATA if path == "/data" else
                      b"HTTP/1.0 %s Elsewhere\r\nLocation: /data\r\nContent-Length: 0\r\n\r\n" % path[1:].encode())

        address, asked = self.served_by(send_on)
        self.assertEqual(relay.fetch(self.whole_data(address + "/data")), DATA)
        for code in (301, 302, 303, 307, 308):
            asked.clear()
            with self.subTest(code=code), self.assertRaisesRegex(JudgeError, "could not be fetched: its address sends to another one"):
                relay.fetch(self.whole_data(f"{address}/{code}"))
            self.assertEqual(asked, [f"/{code}"], "the other address is never asked")


class TestWhatAnOutcomeMeans(unittest.TestCase):
    """The kind says what a phase's measurement means: the launcher's figures are not verdicts."""

    @staticmethod
    def measurement(**changed):
        return {"token": "t" * 32, "label": "encode", "code": 0, "signal": 0, "user_s": 1.0, "system_s": 0.5, "wall_s": 1.6, "maxrss_kb": 900,
                "instructions": None, **changed}

    def test_time_memory_and_exit_are_the_programs_and_a_starved_machine_is_nobodys(self):
        ended = self.measurement
        relay.outcome(ended(), 4, 11, Refusal, "the phase")
        relay.outcome(ended(user_s=3.5, system_s=0.5), 4, 11, Refusal, "the phase")  # exactly its bound
        for blame in (Refusal, JudgeError):
            for name, m, said in (
                    ("past its time and ended", ended(user_s=4.0, system_s=0.01), r"took 4\.0 s of processor time; its bound is 4 s"),
                    ("stopped by the clock, its time used", ended(signal=9, user_s=10.5, wall_s=11.0), r"stopped after 11.0 s of processor time"),
                    ("killed before the clock", ended(signal=9, wall_s=2.0), r"ended by signal 9 \(killed: past its memory bound, most likely\)$"),
                    ("it aborts", ended(signal=6), r"ended by signal 6$"),
                    ("it fails", ended(code=3), r"exit status 3$")):
                with self.subTest(outcome=name, blame=blame.__name__), contextlib.redirect_stderr(io.StringIO()) as log, \
                        self.assertRaisesRegex(blame, "the phase: " + said) as raised:
                    relay.outcome(m, 4, 11, blame, "the phase", b"said ::warning:: \x1b[31m")
                self.assertIs(type(raised.exception), blame)
                # what the program wrote is in the judge's own log, on one line, and never in the reason
                shown = "judge: the phase: its error output: said : :warning: : ?[31m\n" if m["signal"] or m["code"] else ""
                self.assertEqual(log.getvalue(), shown)
                self.assertNotIn("said", str(raised.exception))
            # the clock stopped it and it had used a tenth of its time: the machine starved it, or it waits; never a refusal
            with self.assertRaisesRegex(JudgeError, "the judge cannot say which") as raised:
                relay.outcome(ended(signal=9, user_s=0.3, system_s=0.1, wall_s=11.02), 4, 11, blame, "the phase")
            self.assertIs(type(raised.exception), JudgeError)
        # on the tip's side: what its bytes do not decide (its time, a signal) is Wavered, run once more; an exit status is not
        for name, m, again in (("past its time and ended", ended(user_s=4.0, system_s=0.01), True),
                               ("stopped by the clock, its time used", ended(signal=9, user_s=10.5, wall_s=11.0), True),
                               ("killed before the clock", ended(signal=9, wall_s=2.0), True), ("it aborts", ended(signal=6), True),
                               ("it fails", ended(code=3), False)):
            with self.subTest(tip=name), self.assertRaises(relay.TipFault) as raised:
                relay.outcome(m, 4, 11, relay.TipFault, "the tip's phase")
            self.assertIs(type(raised.exception), relay.Wavered if again else relay.TipFault)
        with self.assertRaises(JudgeError) as raised:  # and the machine's doubt stays the machine's, on the tip's side too
            relay.outcome(ended(signal=9, user_s=0.3, system_s=0.1, wall_s=11.02), 4, 11, relay.TipFault, "the tip's phase")
        self.assertIs(type(raised.exception), JudgeError)

    def test_the_gates_own_status_and_a_builds_137_are_not_decided_by_the_bytes(self):
        """126, the gate's status when it could not set itself up, and a build's 137, its shell's word for a process
        killed (by the kernel, for memory): the tip's are run once more; a candidate's stay its refusal, as its
        program can end so itself; and a phase's 137 is its program's own status, decided by its bytes."""
        ended = self.measurement
        for code, build, said in ((126, False, "exit status 126 \\(the gate could not set itself up, or the program said so\\)"),
                                  (126, True, "exit status 126 \\(the gate could not set itself up"),
                                  (137, True, "exit status 137 \\(a process of the build was killed: past its memory bound, most likely\\)")):
            with self.subTest(code=code, build=build):
                with self.assertRaisesRegex(relay.TipFault, "the step: " + said) as raised:
                    relay.outcome(ended(code=code), 4, 11, relay.TipFault, "the step", build=build)
                self.assertIs(type(raised.exception), relay.Wavered, "the tip's: run once more")
                for blame in (Refusal, JudgeError):
                    with self.assertRaisesRegex(blame, "the step: " + said) as raised:
                        relay.outcome(ended(code=code), 4, 11, blame, "the step", build=build)
                    self.assertIs(type(raised.exception), blame, "a candidate's: its refusal, as before")
        with self.assertRaisesRegex(relay.TipFault, r"the phase: exit status 137$") as raised:
            relay.outcome(ended(code=137), 4, 11, relay.TipFault, "the phase")
        self.assertIs(type(raised.exception), relay.TipFault, "a phase's 137 is its program's own: not run again")
        for code in (1, 125, 127, 136, 138):
            with self.subTest(code=code), self.assertRaises(relay.TipFault) as raised:
                relay.outcome(ended(code=code), 4, 11, relay.TipFault, "the build", build=True)
            self.assertIs(type(raised.exception), relay.TipFault, "every other status is the bytes' answer")

    def test_the_launchers_line_is_the_only_measurement(self):
        def ran(code, out):
            return subprocess.CompletedProcess(["chrono"], code, out, b"")

        line = json.dumps(self.measurement()).encode() + b"\n"
        self.assertEqual(relay.measured(ran(0, line), "t" * 32, "encode", Refusal, "the phase")["maxrss_kb"], 900)
        # ended with 137 and no line, and Docker's own record says the kernel ended it for its memory (container.Docker.launch
        # hands that back as `oom_killed`): the program's (or the tip's)
        def killed(oom_killed):
            answer = ran(137, b"")
            if oom_killed is not None:
                answer.oom_killed = oom_killed
            return answer

        for blame, kind in ((Refusal, Refusal), (JudgeError, JudgeError), (relay.TipFault, relay.Wavered)):
            with self.assertRaisesRegex(blame, "its container was ended by the kernel for its memory") as raised:
                relay.measured(killed(True), "t" * 32, "encode", blame, "the phase")
            self.assertIs(type(raised.exception), kind, "the tip's is run once more")
        # the same without that record (Docker restarted, a run cancelled): the machine's
        for record in (False, None, "true", 1):
            with self.subTest(oom_killed=record), self.assertRaises(JudgeError) as raised:
                relay.measured(killed(record), "t" * 32, "encode", Refusal, "the phase")
            self.assertNotIsInstance(raised.exception, Refusal)
        for name, answer in (("the launcher failed", ran(2, line)), ("no line", ran(0, b"")), ("two lines", ran(0, line + line)),
                             ("another token", ran(0, line.replace(b"tttt", b"uuuu"))), ("another phase's", ran(0, line.replace(b"encode", b"decode"))),
                             ("not JSON", ran(0, b"{\n")), ("a list", ran(0, b"[]\n")), ("a figure missing", ran(0, line.replace(b'"wall_s"', b'"wall"'))),
                             ("a figure that is a text", ran(0, line.replace(b"900", b'"900"')))):
            with self.subTest(wrong=name), self.assertRaises(JudgeError) as raised:
                relay.measured(answer, "t" * 32, "encode", Refusal, "the phase")
            self.assertNotIsInstance(raised.exception, Refusal)

    def test_how_what_came_back_differs(self):
        data = bytes(range(256)) * 1000
        self.assertEqual(relay.how_it_differs(data[:-1], data), "255999 bytes where the data holds 256000")
        self.assertEqual(relay.how_it_differs(data + b"\0", data), "256001 bytes where the data holds 256000")
        for at in (0, 65535, 65536, 200001, 255999):
            changed = bytearray(data)
            changed[at] ^= 1
            self.assertEqual(relay.how_it_differs(bytes(changed), data), f"the same length, another byte at offset {at}")

    def test_the_image_says_what_compiles_in_it(self):
        """The launcher's build also reads the image's own record of its packages: those that compile and link, with their
        versions, are kept for the key of a total (weighed_from), and the others have no part in it."""
        said = ("base-files 13ubuntu10\nbinutils 2.42-4ubuntu2.3\ngcc-13 13.3.0-6ubuntu2~24.04\nlibc6-dev 2.39-0ubuntu8.4\nlinux-libc-dev 6.8.0-60.63\n"
                "clang-18 1:18.1.3-1ubuntu1\nrustc 1.75.0+dfsg0ubuntu1-0ubuntu7.1\npython3-minimal 3.12.3-0ubuntu2\n")
        given = []

        def launch(docker_, command, mounts, *_):
            given.append(command[-1])
            for name, text in (("chrono", "launcher"), ("gate", "gate"), ("packages", said)):
                Path(mounts[1][0], name).write_text(text)

        with tempfile.TemporaryDirectory() as work, mock.patch.object(relay, "launch", launch), \
                mock.patch.object(relay, "bounded_folder", lambda path, _: contextlib.nullcontext(os.makedirs(path) or path)):
            built, toolchain = relay.launcher_of(None, work)
        self.assertEqual(built, {"chrono": b"launcher", "gate": b"gate"}, "what a container is given a copy of, and nothing else")
        self.assertEqual(toolchain, ["binutils 2.42-4ubuntu2.3", "clang-18 1:18.1.3-1ubuntu1", "gcc-13 13.3.0-6ubuntu2~24.04", "libc6-dev 2.39-0ubuntu8.4",
                                     "rustc 1.75.0+dfsg0ubuntu1-0ubuntu7.1"])
        self.assertIn("dpkg-query -W -f '${Package} ${Version}\\n' > /output/packages", given[0])

    def test_a_recorded_total_is_two_whole_numbers_or_the_judge_stops(self):
        with mock.patch.object(relay, "judge", return_value={}) as judged, contextlib.redirect_stderr(io.StringIO()):
            relay.main(["--tip", "t", "--tip-itself", "--recorded", "17:4270", "--recorded", f"{2 ** 48 - 1}:1"])
            self.assertEqual(judged.call_args.args[0].recorded, [(17, 4270), (2 ** 48 - 1, 1)])
            relay.main(["--tip", "t", "--tip-itself"])
            self.assertIsNone(judged.call_args.args[0].recorded)
            for wrong in ("", "17", "17:", ":4270", "17:-1", "0:4270", "17:0", "17:4270.5", "17:4270:1", " 17:4270", "17:4270\n", "a:4270", "9" * 16 + ":1", "1:" + "9" * 13):
                with self.subTest(recorded=wrong), self.assertRaises(SystemExit) as stopped:
                    relay.main(["--tip", "t", "--tip-itself", "--recorded", wrong])
                self.assertEqual(stopped.exception.code, 2)
        ran = subprocess.run([sys.executable, "-B", str(HERE / "relay.py"), "--tip", str(TOY), "--tip-itself", "--recorded", "17"], capture_output=True, text=True)
        self.assertEqual((ran.returncode, "--recorded: KEY:BYTES, two whole numbers of an earlier report" in ran.stderr), (2, True),
                         "a failure to judge: never a candidate's doing")

    def test_the_command_line(self):
        with self.assertRaises(JudgeError):
            relay.main(["--tip", "t"])
        with mock.patch.object(relay, "image_of", return_value="sha256:" + "0" * 64) as image, mock.patch.object(relay, "kept_data") as kept, \
                mock.patch.object(relay, "bare_image", return_value="sha256:" + "1" * 64) as bare:
            self.assertEqual(relay.main(["--tip", str(TOY), "--image-only"]), 0)
        self.assertEqual(image.call_args[0][0]["image"], "common")
        bare.assert_called_once_with()  # the empty image the phases run in, made at the image step too
        kept.assert_not_called()  # the toy's data is its tip's own file: nothing to fetch


def unpairs(message):
    """The data the toy's tip gives back for its message (pairs, read back)."""
    return b"".join(bytes([message[i + 1]]) * message[i] for i in range(0, len(message), 2))


class TestAStepOfTheTipsRunOnceMore(Base):
    """A step of the tip's (its build, one of its phases) that fails in a way its bytes do not decide is run once more
    before the failure is said to be on the tip's side; what its bytes decide is not, and a candidate's steps never
    are. Docker's launch alone is played here, and the memory file systems are plain folders: the judgement's steps,
    the launcher's line and what it means are the kind's own."""

    PROGRAM = b"\x7fELF: the toy's program, as a build leaves it"

    def setUp(self):
        super().setUp()
        self.addCleanup(signal.signal, signal.SIGTERM, signal.getsignal(signal.SIGTERM))  # (a judgement that ends hears it no more)

    def judge_with(self, ends, candidate=False, busy=(), recorded=None, programs=None, at_once=False):
        """One judgement of the toy, every container played: the n-th container of a step (« build », « encode »,
        « decode », counted from 1 over the whole judgement) ends as `ends` says: {step: {n: the launcher's figures
        changed, or « memory » (status 137, no line, Docker's record of a kill for memory), or « another message »}};
        the others do what the toy's program does. `candidate`: its codec/codec.c, or True for the tip's own;
        `programs`: {n: what the n-th build leaves}, PROGRAM otherwise; `recorded`: as --recorded gives them; `at_once`:
        the machine has room for two phases, and two are then waited for together before either goes on (a judge that ran
        them one after the other would break the barrier), counted in the order of their folders. Returns (the
        figures, or the error raised; what the judge logged; how many containers of each step were started)."""
        started = {"build": 0, "encode": 0, "decode": 0}
        self.commands, self.paired, self.held = [], [], []  # (the steps run two at once; how many copies of the data each decoding began beside)
        pair, both, counted = [], threading.Barrier(2, timeout=30), threading.Barrier(2, timeout=30)

        def launch(docker, command, mounts, pids=2, entry=None, timeout_seconds=3600):
            lines = entry.decode().split("\n")
            token, words = lines[0], lines[2].split("\t")[2:]
            step = "build" if "--build" in words else words[-1]
            self.commands.append(words)
            if step == "decode":
                self.held.append(Counted.alive)
            folders = {target: host for host, target, _ in mounts}
            if threading.current_thread() is threading.main_thread():
                number = started[step] = started[step] + 1
            else:
                pair.append(folders["/in"])
                self.paired.append(step)
                both.wait()
                number = started[step] + 1 + sorted(pair[-2:]).index(folders["/in"])
                if counted.wait() == 0:
                    started[step] += 2
                both.wait()
            end = ends.get(step, {}).get(number, {})
            if end == "memory":
                ran = subprocess.CompletedProcess(command, 137, b"", b"")
                ran.oom_killed = True
                return ran
            if step == "build":
                Path(folders["/out"], "run").write_bytes((programs or {}).get(number, self.PROGRAM))
            else:
                name, wanted = relay.PHASES[step]
                given = Path(folders["/in"], name).read_bytes()
                left = bytearray(pairs(given) if step == "encode" else unpairs(given))
                if end == "another message":
                    left[-1] ^= 1  # (the same length: another message, or data with its last byte changed)
                Path(folders["/out"], wanted).write_bytes(bytes(left))
            line = {"token": token, "label": "run", "code": 0, "signal": 0, "user_s": 0.2, "system_s": 0.0, "wall_s": 0.3, "maxrss_kb": 1000,
                    **(end if isinstance(end, dict) else {})}
            return subprocess.CompletedProcess(command, 0, json.dumps(line).encode() + b"\n", b"")

        umounts = []

        def mount_point(*command):  # a plain folder for a memory file system: emptied where it would be unmounted
            if command[0] == "umount":
                umounts.append(command[-1])
                if len([p for p in umounts if p.endswith("-phase")]) in busy and command[-1].endswith("-phase"):
                    raise JudgeError("umount of a folder failed: target is busy")
                shutil.rmtree(command[-1])
                os.mkdir(command[-1])

        tip = write_tree(self.root / f"tip-{len(list(self.root.iterdir()))}")
        changes = {"codec/codec.c": candidate} if isinstance(candidate, str) else None
        other = write_tree(self.root / f"candidate-{len(list(self.root.iterdir()))}", changes) if candidate else None
        work = self.root / f"work-{len(list(self.root.iterdir()))}"
        work.mkdir()
        args = mock.Mock(tip=str(tip), candidate=str(other) if other else None, task_file=None, budget=3600, tip_itself=not candidate, recorded=recorded)
        said = io.StringIO()
        with mock.patch.object(relay.container.Docker, "launch", launch), mock.patch.object(relay.container, "mount_point", mount_point), \
                mock.patch.object(relay, "image_of", return_value="sha256:" + "0" * 64), \
                mock.patch.object(relay, "bare_image", return_value="sha256:" + "1" * 64), \
                mock.patch.object(relay, "two_fit", return_value=at_once), mock.patch.object(relay, "PAIR_APART", 0), \
                mock.patch.object(relay, "launcher_of", return_value=({"chrono": b"launcher", "gate": b"gate"}, ["gcc 1"])), contextlib.redirect_stderr(said):
            try:
                result = relay.judge(args, str(work))
            except (JudgeError, Refusal) as error:
                result = error
        return result, said.getvalue(), started

    def test_the_tip_is_held_to_the_least_it_was_counted_at_from_the_same_build_and_data(self):
        """R5. A tip that measures more in this judgement than an earlier one recorded, for the same key, is held to what
        was recorded: a candidate below what the tip measures today and not below that takes nothing off. A total recorded
        under another key changes nothing, nor one above what is measured; and the tip against itself is as measured."""
        message, plain = len(pairs(DATA)), len(self.PROGRAM)
        heavy, between = {1: self.PROGRAM + b"\0" * 100, 2: self.PROGRAM + b"\0" * 40}, message + plain + 40

        def judged(recorded=None, programs=heavy):
            figures, log, _ = self.judge_with({}, candidate="theirs", recorded=recorded, programs=programs)
            self.assertIsInstance(figures, dict, figures)
            return figures

        first = judged()
        own, theirs = first["tip_weighed_from"], first["weighed_from"]
        self.assertEqual((first["tip_measured_bytes"], first["tip_total_bytes"], first["total_bytes"], first["sure_total_bytes"]),
                         (message + plain + 100, message + plain + 100, between, 1), "nothing recorded: the tip as it measures")
        self.assertGreater(first["gain_total_bytes"], 0)
        self.assertNotEqual(own, theirs, "each side's total is counted from its own files")
        held = judged([(theirs, 1), (own, message + plain + 10), (own, message + plain), (own, message + plain + 50)])
        self.assertEqual((held["tip_weighed_from"], held["tip_measured_bytes"], held["tip_total_bytes"], held["total_bytes"], held["sure_total_bytes"]),
                         (own, message + plain + 100, message + plain, between, 0), "the least recorded under the tip's own key")
        self.assertEqual(held["gain_total_bytes"], math.floor((1 - between / (message + plain)) * 1e6) / 1e6)
        self.assertLess(held["gain_total_bytes"], 0)
        self.assertEqual(judged([(own, message + plain)], {1: heavy[1], 2: self.PROGRAM[:-1]})["sure_total_bytes"], 1, "one byte below it is a gain")
        for recorded in ([(theirs, 1), (own + 1, 1)], [(own, message + plain + 101)]):
            with self.subTest(recorded=recorded):
                self.assertEqual({**judged(recorded)}, first)
        itself, _, _ = self.judge_with({}, recorded=[(own, 1)], programs=heavy)
        self.assertEqual((itself["total_bytes"], itself["tip_total_bytes"], itself["tip_measured_bytes"], itself["weighed_from"], itself["tip_weighed_from"]),
                         (message + plain + 100,) * 3 + (own, own))

    def test_every_build_is_given_one_date(self):
        self.judge_with({}, candidate="theirs")
        builds = [words for words in self.commands if "--build" in words]
        self.assertEqual([words[3:] for words in builds], [["/usr/bin/env", "SOURCE_DATE_EPOCH=946684800", "/bin/sh", "/src/bee/relay/build"]] * 2)

    def test_a_phases_folder_not_given_back_keeps_the_phases_outcome(self):
        """A phase's memory file system that cannot be unmounted after its run stopped: said in the log, and the run's own
        outcome stays (here the tip's first encoding past its time, run once more); after a phase that went well, the same
        failure is an error."""
        figures, log, _ = self.judge_with({"encode": {1: {"user_s": 6.0}}}, busy=(1,))
        self.assertIsInstance(figures, dict, figures)
        self.assertEqual(figures["tip_retried"], 1)
        self.assertIn("a phase's memory file system could not be given back", log)
        self.assertIn(relay.ONCE_MORE, log)
        result, _, _ = self.judge_with({}, busy=(1,))
        self.assertIsInstance(result, JudgeError)
        self.assertRegex(str(result), "target is busy")

    def test_a_failure_its_bytes_do_not_decide_is_run_once_more_and_the_judgement_goes_on(self):
        clock = relay.wall_of(MANIFEST["build_seconds"])
        for name, ends, said, builds, runs in (
                ("the build stopped at its clock, its time used", {"build": {1: {"signal": 9, "user_s": 80.0, "wall_s": clock}}},
                 r"the tip's build: stopped after 80\.0 s of processor time; its bound is 60 s", 2, 3),
                ("the first encoding ended by a signal", {"encode": {1: {"signal": 9, "wall_s": 1.0}}},
                 r"the tip's first encoding: ended by signal 9 \(killed: past its memory bound, most likely\)", 1, 4),
                ("the second encoding past its processor time", {"encode": {2: {"user_s": 6.0}}},
                 r"the tip's second encoding: took 6\.0 s of processor time; its bound is 5 s", 1, 4),
                ("the decoding's container ended for its memory", {"decode": {1: "memory"}},
                 r"the tip's decoding: its container was ended by the kernel for its memory", 1, 4),
                ("the build's compiler killed, as its shell says", {"build": {1: {"code": 137}}},
                 r"the tip's build: exit status 137 \(a process of the build was killed", 2, 3),
                ("the gate of the decoding could not set itself up", {"decode": {1: {"code": 126}}},
                 r"the tip's decoding: exit status 126 \(the gate could not set itself up", 1, 4)):
            with self.subTest(failed=name):
                figures, log, _ = self.judge_with(ends)
                self.assertIsInstance(figures, dict, figures)
                self.assertEqual((figures["total_bytes"], figures["builds"], figures["runs"], figures["tip_retried"]),
                                 (len(pairs(DATA)) + len(self.PROGRAM), builds, runs, 1), "the judgement goes on with the second run, and counts both")
                self.assertEqual(log.count(relay.ONCE_MORE), 1, log)
                self.assertRegex(log, re.escape(relay.ONCE_MORE) + ": " + said)
        # the same with a candidate: judged as if nothing had happened, the tip's step that was run twice counted
        figures, log, _ = self.judge_with({"encode": {1: {"signal": 11, "wall_s": 1.0}}}, candidate=True)
        self.assertEqual((figures["sure_total_bytes"], figures["builds"], figures["runs"], figures["tip_retried"]), (0, 2, 8, 1), figures)
        self.assertIn(relay.ONCE_MORE, log)
        figures, log, _ = self.judge_with({}, candidate=True)
        self.assertEqual((figures["builds"], figures["runs"], figures["tip_retried"]), (2, 7, 0), "nothing run once more: nothing counted")
        figures, log, _ = self.judge_with({"build": {1: {"code": 126}}, "encode": {2: {"signal": 9, "wall_s": 1.0}}, "decode": {1: "memory"}})
        self.assertEqual((figures["builds"], figures["runs"], figures["tip_retried"], log.count(relay.ONCE_MORE)), (2, 5, 3, 3),
                         "each step run once more is counted once")

    def test_the_same_failure_twice_is_on_the_tips_side(self):
        for name, ends, said, started_then in (
                ("the first encoding killed twice", {"encode": {1: {"signal": 9, "wall_s": 1.0}, 2: {"signal": 9, "wall_s": 1.0}}},
                 "the tip's first encoding: ended by signal 9", {"build": 1, "encode": 2, "decode": 0}),
                ("the build past its time, then killed for memory", {"build": {1: {"user_s": 70.0}, 2: "memory"}},
                 "the tip's build: its container was ended by the kernel for its memory", {"build": 2, "encode": 0, "decode": 0})):
            with self.subTest(failed=name):
                error, log, started = self.judge_with(ends, candidate=True)
                self.assertIs(type(error), relay.TipFault, error)
                self.assertIn(said, str(error))
                self.assertIn("run twice", str(error))
                self.assertEqual(log.count(relay.ONCE_MORE), 1, log)
                self.assertEqual(started, started_then, "the step twice, and nothing after it")
                self.assertEqual(relay.STATE["tip_retried"], 1, "the report the judge then writes counts it")

    def test_what_its_bytes_decide_is_not_run_again_and_a_candidates_step_never_is(self):
        for name, ends, said, started_then in (
                ("an exit status", {"encode": {1: {"code": 3}}}, "the tip's first encoding: exit status 3", {"build": 1, "encode": 1, "decode": 0}),
                ("a build that fails", {"build": {1: {"code": 1}}}, "the tip's build: exit status 1", {"build": 1, "encode": 0, "decode": 0}),
                ("two encodings that differ", {"encode": {2: "another message"}}, "the tip's own two encodings of the data are not the same bytes",
                 {"build": 1, "encode": 2, "decode": 0}),
                ("a decoding that is not the data", {"decode": {1: "another message"}}, "the tip's own program does not give the data back",
                 {"build": 1, "encode": 2, "decode": 1}),
                ("a phase's own status 137", {"encode": {1: {"code": 137}}}, "the tip's first encoding: exit status 137",
                 {"build": 1, "encode": 1, "decode": 0})):
            with self.subTest(failed=name):
                error, log, started = self.judge_with(ends, candidate=True)
                self.assertIs(type(error), relay.TipFault, error)
                self.assertIn(said, str(error))
                self.assertNotIn("a process of the build was killed", str(error))
                self.assertNotIn(relay.ONCE_MORE, log)
                self.assertEqual(started, started_then)
                self.assertEqual(relay.STATE["tip_retried"], 0)
        # the candidate's first encoding killed: refused at once, never run again
        error, log, started = self.judge_with({"encode": {3: {"signal": 9, "wall_s": 1.0}}}, candidate=True)
        self.assertIs(type(error), Refusal, error)
        self.assertIn("the candidate's first encoding: ended by signal 9", str(error))
        self.assertNotIn(relay.ONCE_MORE, log)
        self.assertEqual(started, {"build": 2, "encode": 3, "decode": 1})
        # nor its build whose compiler was killed, nor a phase whose gate could not set itself up
        for ends, said, started_then in (({"build": {2: {"code": 137}}}, "the candidate's build: exit status 137", {"build": 2, "encode": 2, "decode": 1}),
                                         ({"decode": {2: {"code": 126}}}, "the candidate's first decoding: exit status 126",
                                          {"build": 2, "encode": 4, "decode": 2})):
            error, log, started = self.judge_with(ends, candidate=True)
            self.assertIs(type(error), Refusal, error)
            self.assertIn(said, str(error))
            self.assertNotIn(relay.ONCE_MORE, log)
            self.assertEqual(started, started_then)

    def test_the_candidates_two_decodings_run_at_once_where_the_machine_has_room(self):
        """Two at once, or one after the other where the machine lacks the room: the same figures, the same answers, and
        the first decoding's failure before the second's. At once, both are run to their end whatever the first did."""
        apart, log, _ = self.judge_with({}, candidate=True)
        self.assertIn("one after the other", log)
        figures, log, started = self.judge_with({}, candidate=True, at_once=True)
        self.assertEqual((figures, started), (apart, {"build": 2, "encode": 4, "decode": 3}))
        self.assertNotIn("one after the other", log)
        figures, _, _ = self.judge_with({"decode": {2: {"user_s": 1.5, "maxrss_kb": 1700}, 3: {"user_s": 0.9, "maxrss_kb": 2100}}}, candidate=True, at_once=True)
        self.assertEqual((figures["decode_seconds"], figures["decode_memory_kb"]), (1.5, 2100), "the larger of the two, whichever it is")
        killed, other = {"signal": 9, "wall_s": 1.0}, "another message"
        clock = {"signal": 9, "user_s": 0.1, "wall_s": relay.wall_of(MANIFEST["decode_seconds"])}  # (stopped by the clock, its time unused)
        for name, ends, said, alone in (
                ("the first fails", {2: {"code": 126}}, r"^the candidate's first decoding: exit status 126", 2),
                ("the second fails", {3: killed}, r"^the candidate's second decoding: ended by signal 9", 3),
                ("both fail", {2: killed, 3: {"code": 3}}, r"^the candidate's first decoding: ended by signal 9", 2),
                ("the second gives other data", {3: other}, r"^the candidate's second decoding does not give the data back", 3),
                ("both give other data", {2: other, 3: other}, r"^the candidate's first decoding does not give the data back", 2),
                ("the first gives other data, the second is killed", {2: other, 3: killed}, r"^the candidate's first decoding does not give the data back", 2),
                ("the first gives other data, the machine fails the second", {2: other, 3: clock}, r"^the candidate's first decoding does not give the data back", 2),
                ("the first is killed, the second gives other data", {2: killed, 3: other}, r"^the candidate's first decoding: ended by signal 9", 2)):
            for at_once in (False, True):
                with self.subTest(name, at_once=at_once):
                    error, log, started = self.judge_with({"decode": ends}, candidate=True, at_once=at_once)
                    self.assertIs(type(error), Refusal, error)
                    self.assertRegex(str(error), said)
                    self.assertNotIn(relay.ONCE_MORE, log)
                    self.assertEqual(started, {"build": 2, "encode": 4, "decode": 3 if at_once else alone})
        # the machine's failure of the one is the judgement's, as it was: no refusal
        for ends in ({3: clock}, {2: clock, 3: other}):
            for at_once in (False, True):
                error, _, _ = self.judge_with({"decode": ends}, candidate=True, at_once=at_once)
                self.assertIsInstance(error, JudgeError, error)
                self.assertNotIsInstance(error, relay.TipFault)

    def test_two_encodings_of_one_side_run_at_once_where_the_machine_has_room(self):
        """The tip's two, then the candidate's two: the figures and the answers of one after the other. What the tip's bytes
        do not decide is run once more when both have ended, alone; a candidate's encoding never is."""
        figures, _, _ = self.judge_with({"encode": {1: {"user_s": 0.9}, 4: {"user_s": 1.1, "maxrss_kb": 1700}}}, candidate=True, at_once=True)
        self.assertEqual((figures["encode_seconds"], figures["encode_memory_kb"]), (1.1, 1700), "the candidate's, the larger of its two")
        killed, other, status = {"signal": 9, "wall_s": 1.0}, "another message", {"code": 3}
        differ = r"^the tip's own two encodings of the data are not the same bytes"
        for name, ends, said, retried, alone, both in (  # alone, both: the encodings started one after the other, and at once
                ("none fails", {}, None, 0, 4, 4),
                ("the tip's first wavers", {1: killed}, None, 1, 5, 5),
                ("the tip's second wavers", {2: "memory"}, None, 1, 5, 5),
                ("the tip's second wavers twice", {2: killed, 3: killed}, r"^the tip's second encoding: ended by signal 9.*run twice", 1, 3, 3),
                ("the tip's second run of it gives another message", {2: killed, 3: other}, differ, 1, 3, 3),
                ("the tip's two differ", {2: other}, differ, 0, 2, 2),
                ("the tip's first fails for good, its second wavers", {1: status, 2: killed}, r"^the tip's first encoding: exit status 3$", 0, 1, 2),
                ("the candidate's first is killed", {3: killed}, r"^the candidate's first encoding: ended by signal 9", 0, 3, 4),
                ("the candidate's second is", {4: "memory"}, r"^the candidate's second encoding: .*for its memory", 0, 4, 4),
                ("the candidate's both are", {3: status, 4: killed}, r"^the candidate's first encoding: exit status 3$", 0, 3, 4),
                ("the candidate's two differ", {4: other}, r"^the candidate's two encodings of the same data are not the same bytes", 0, 4, 4)):
            for at_once in (False, True):
                with self.subTest(name, at_once=at_once):
                    result, log, started = self.judge_with({"encode": ends}, candidate=True, at_once=at_once)
                    if said is None:
                        self.assertEqual(result["total_bytes"], result["tip_total_bytes"], result)
                        self.assertEqual(result["runs"], sum(started.values()) - started["build"], "every phase started is counted")
                    else:
                        self.assertIs(type(result), Refusal if "candidate" in name else relay.TipFault, result)
                        self.assertRegex(str(result), said)
                    self.assertEqual((started["encode"], relay.STATE["tip_retried"], log.count(relay.ONCE_MORE)), (both if at_once else alone, retried, retried))
                    self.assertEqual(self.paired.count("encode"), both - retried if at_once else 0, "two and two, and a second run alone")
        # the first is run once more before the second's failure, which its bytes decide, is the answer
        for at_once, ends in ((False, {1: killed, 3: status}), (True, {1: killed, 2: status})):
            result, _, started = self.judge_with({"encode": ends}, candidate=True, at_once=at_once)
            self.assertRegex(str(result), r"^the tip's second encoding: exit status 3$")
            self.assertEqual((relay.STATE["tip_retried"], started["encode"]), (1, 3))
        # both of the tip's waver: each is run once more, after the other (the first's second run is the third encoding)
        for ends, said in (({1: killed, 2: killed}, None), ({1: killed, 2: killed, 4: other}, differ), ({1: killed, 2: killed, 3: killed}, r"first encoding.*run twice")):
            result, _, started = self.judge_with({"encode": ends}, at_once=True)
            self.assertEqual(self.paired, ["encode"] * 2, "each second run is alone")
            if said is None:
                self.assertEqual((result["tip_retried"], started), (2, {"build": 1, "encode": 4, "decode": 1}))
            else:
                self.assertIs(type(result), relay.TipFault, result)
                self.assertRegex(str(result), said)

    def test_two_phases_at_once_are_begun_some_seconds_apart(self):
        """So that two that read the time in seconds do not read the same one; and a judge told to stop in between begins no
        other."""
        self.assertGreaterEqual(relay.PAIR_APART, 3)
        judgement, asked = object.__new__(relay.Judgement), []
        judgement.place = lambda: "a folder"
        with mock.patch.object(relay, "two_fit", return_value=True), \
                mock.patch.object(relay, "together", lambda steps, apart: asked.append(apart) or [(step(), None) for step in steps]):
            self.assertEqual(list(judgement.at_once(64, [lambda root: root, lambda root: 2])), ["a folder", 2])
        self.assertEqual(asked, [relay.PAIR_APART])
        judgement.manifest, judgement.launcher, judgement.encode = {"memory_mb": 64}, {}, lambda *_: "ended"
        with mock.patch.object(relay, "two_fit", return_value=False) as fits, contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(list(judgement.encodings(b"program", bytes(3 << 20), 5, Refusal, ["one", "two"])), ["ended"] * 2)
        self.assertGreaterEqual(fits.call_args.args[0], 64 + 3 + 3 + 1, "the memory bound, the data, and a message of its length and a megabyte")
        judgement.decode = lambda *_: (b"", {})
        with mock.patch.object(relay, "two_fit", return_value=False) as fits, contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(list(judgement.decodings(b"program", b"message", 5 << 20, "", 5, Refusal, ["one"])), [(b"", {})])
        self.assertGreaterEqual(fits.call_args.args[0], 64 + 5, "the memory bound, and what a right decoding leaves")
        began = []
        relay.together([lambda: began.append(time.monotonic())] * 2, 0.5)
        self.assertGreaterEqual(began[1] - began[0], 0.45)
        self.addCleanup(signal.signal, signal.SIGTERM, signal.signal(signal.SIGTERM, relay.stopped))
        gone, begun = threading.Event(), []
        threading.Timer(0.3, os.kill, (os.getpid(), signal.SIGTERM)).start()
        with mock.patch.object(relay, "remove_running", lambda until: gone.set()), self.assertRaises(SystemExit):
            relay.together([lambda: begun.append(1) or gone.wait(20), lambda: begun.append(2)], 20)
        self.assertEqual((begun, gone.is_set()), ([1], True))

    def test_a_wavered_encoding_keeps_no_hold_on_the_data(self):
        """The judge holds no copy of the data while a decoder runs: what one of the tip's that is run once more raised the
        first time lets go of what it was given."""
        class Data:
            pass

        judgement, data, answers = object.__new__(relay.Judgement), Data(), [relay.Wavered("killed"), "the message"]
        judgement.place = lambda: "a folder"
        held = weakref.ref(data)

        def encoding(root=None, given=data):
            answer = answers.pop(0)
            if isinstance(answer, Exception):
                raise answer
            return answer

        gc.disable()
        self.addCleanup(gc.enable)
        with mock.patch.object(relay, "two_fit", return_value=True), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(list(judgement.at_once(64, [encoding])), ["the message"])
        del data, encoding
        self.assertIsNone(held())

    def test_no_copy_of_the_data_is_in_the_judge_when_a_decoding_begins(self):
        """Through the whole judgement, at once and one after the other, whatever wavered before."""
        real, killed = relay.the_data, {"signal": 9, "wall_s": 1.0}
        gc.collect()
        gc.disable()
        self.addCleanup(gc.enable)
        with mock.patch.object(relay, "the_data", lambda tip, manifest: Counted(real(tip, manifest))):
            for at_once in (False, True):
                for ends in ({}, {"encode": {1: killed}}, {"encode": {2: killed}}, {"decode": {1: killed}}):
                    with self.subTest(at_once=at_once, ends=ends):
                        figures, _, _ = self.judge_with(ends, candidate=True, at_once=at_once)
                        self.assertEqual(self.held, [0] * (figures["runs"] - 4 - (1 if "encode" in ends else 0)), "the tip's decodings, then the candidate's two")

    def test_what_a_right_decoding_gave_back_is_let_go_at_once(self):
        """Another decoder may still be running when one ends: of a right answer, which is the data, only that it was
        right is kept."""
        judgement = object.__new__(relay.Judgement)
        judgement.manifest, judgement.work, judgement.launcher, judgement.count, judgement.runs = {"memory_mb": 64}, str(self.root), {}, 0, 0
        data, gave, seen = b"the data", iter([b"the data", b"other data"]), []

        def decode(program, message, size, cpu_most, blame, what, root=None):
            seen.append((what, root))
            return next(gave), {"user_s": 1.0}

        judgement.decode = decode
        with mock.patch.object(relay, "two_fit", return_value=True) as asked:
            ended = list(judgement.decodings(b"program", b"message", len(data), hashlib.sha256(data).hexdigest(), 5, Refusal, ["one", "two"]))
        self.assertEqual(sorted(str(wrong) for wrong, _ in ended), ["None", "b'other data'"])
        self.assertEqual(sorted(seen), [("one", str(self.root / "001-phase")), ("two", str(self.root / "002-phase"))], "a folder each, in order")
        self.assertEqual(judgement.runs, 2)
        self.assertGreater(asked.call_args.args[0], 64, "asked for the memory bound and the phase's file system")

    def test_two_phases_fit_where_four_processors_and_the_memory_of_both_are_free(self):
        table = self.root / "meminfo"
        for processors, free, each, fits in ((4, 2 * 2148 + 1024, 2148, True), (4, 2 * 2148 + 1023, 2148, False), (3, 60000, 64, False), (64, 60000, 8192, True)):
            with self.subTest(processors=processors, free=free, each=each), \
                    mock.patch.object(relay.os, "sched_getaffinity", return_value=set(range(processors)), create=True):
                table.write_text(f"MemTotal:       99999999 kB\nMemFree:         1 kB\nMemAvailable:   {free * 1024} kB\n")
                self.assertIs(relay.two_fit(each, str(table)), fits)
        for text in ("", "MemTotal: 1 kB\n", "MemAvailable:\n", "MemAvailable: many kB\n"):
            table.write_text(text)
            self.assertIs(relay.two_fit(1, str(table)), False, "what cannot be read is no room")
        self.assertIs(relay.two_fit(1, str(self.root / "none")), False)

    def test_a_judge_told_to_stop_ends_its_phases_before_it_goes(self):
        """SIGTERM while phases run at once: the judgement's containers are removed, again until every step has ended, and
        the stop goes on only then, whichever step is the slow one to give its folder back, whether its container was
        there at the first removal or started after it, and where the other step had ended already. (A join that the
        handler interrupts marks its thread as ended in Python 3.12: the steps' own word is what is waited for.)"""
        before = signal.getsignal(signal.SIGTERM)
        self.addCleanup(signal.signal, signal.SIGTERM, before)
        for name, steps, least in (  # each step: (already ended, its container starts after the first removal, seconds it takes to tidy up)
                ("the first is slow to tidy up", ((False, False, 1.5), (False, False, 0)), 1),
                ("the second is", ((False, False, 0), (False, False, 1.5)), 1),
                ("the second's container starts late", ((False, False, 0), (False, True, 0)), 2),
                ("the first has ended", ((True, False, 0), (False, False, 0.5)), 1),
                ("the second has", ((False, False, 0.5), (True, False, 0)), 1)):
            with self.subTest(name):
                removed, ended, gone, late = [], [], [threading.Event(), threading.Event()], threading.Event()

                def step(number, over, starts_late, tidy):
                    if over:
                        return ended.append(number)
                    if starts_late:
                        late.wait(20)
                        gone[number].clear()
                    if not gone[number].wait(20):
                        return None  # never stopped: not in `ended`
                    time.sleep(tidy)
                    ended.append(number)
                    raise MachineFailure("its container is gone")

                def remove(until):
                    self.assertLess(0, until - time.monotonic())
                    removed.append(1)
                    for each in gone:
                        each.set()
                    if len(removed) == 1:
                        threading.Timer(0.3, late.set).start()

                signal.signal(signal.SIGTERM, relay.stopped)
                threading.Timer(0.3, os.kill, (os.getpid(), signal.SIGTERM)).start()
                with mock.patch.object(relay, "remove_running", remove), self.assertRaises(SystemExit) as raised:
                    relay.together([lambda: step(0, *steps[0]), lambda: step(1, *steps[1])])
                self.assertEqual((raised.exception.code, sorted(ended)), (2, [0, 1]), "no step is left behind")
                self.assertGreaterEqual(len(removed), least, "and its container was removed")
                self.assertIs(signal.getsignal(signal.SIGTERM), signal.SIG_IGN, "a second word to stop cuts nothing short")

    def test_a_thread_that_cannot_start_is_not_waited_for(self):
        """The machine has no thread for the second step: the first is waited for, its container removed, and the error goes
        on (a failure to judge) as soon as it has ended."""
        gone, ended, start = threading.Event(), [], threading.Thread.start

        def first():
            gone.wait(20)
            time.sleep(0.3)
            ended.append(1)

        def refuse(thread):
            if thread._args[0] == 1:
                raise RuntimeError("can't start new thread")
            start(thread)

        began = time.monotonic()
        with mock.patch.object(relay, "remove_running", lambda until: gone.set()), mock.patch.object(threading.Thread, "start", refuse), \
                self.assertRaisesRegex(RuntimeError, "can't start new thread"):
            relay.together([first, lambda: None])
        self.assertEqual(ended, [1])
        self.assertLess(time.monotonic() - began, 10)

    def test_a_stop_heard_while_a_failed_start_is_cleaned_up_does_not_cut_it_short(self):
        """The same, and the judge is told to stop while it waits for the first step: it waits all the same, or that step
        would be left running while the judge removes the folder it works in."""
        gone, ended, start = threading.Event(), [], threading.Thread.start

        def first():
            gone.wait(20)
            time.sleep(0.5)
            ended.append(1)

        def refuse(thread):
            if thread._args[0] == 1:
                raise RuntimeError("can't start new thread")
            start(thread)

        def told(until):
            os.kill(os.getpid(), signal.SIGTERM)
            gone.set()

        self.addCleanup(signal.signal, signal.SIGTERM, signal.signal(signal.SIGTERM, relay.stopped))
        with mock.patch.object(relay, "remove_running", told), mock.patch.object(threading.Thread, "start", refuse), \
                self.assertRaisesRegex(RuntimeError, "can't start new thread"):
            relay.together([first, lambda: None])
        self.assertEqual(ended, [1])

    def test_what_is_removed_is_the_judgements_own_containers(self):
        asked = []

        def docker(command, timeout=None, **_):
            asked.append((command, timeout))
            return subprocess.CompletedProcess(command, 0, "0123456789ab\nba9876543210\n", "")

        with mock.patch.dict(os.environ, {"BEE_JUDGE_LABEL": "ab" * 16}), mock.patch.object(relay.subprocess, "run", docker):
            relay.remove_running(time.monotonic() + 30)
            relay.remove_running(time.monotonic() - 30)
        self.assertEqual([command for command, _ in asked], [["docker", "ps", "-aq", "--filter", "label=bee.judge=" + "ab" * 16],
                                                             ["docker", "rm", "-f", "0123456789ab", "ba9876543210"]] * 2)
        self.assertEqual([math.ceil(timeout) for _, timeout in asked], [30, 30, 1, 1], "within the time the stop has left")

    def test_a_retried_encoding_is_compared_with_the_other_one(self):
        """The tip's two encodings are each a step of their own: the one run once more gives the message the other is
        held to, and two that differ are the tip's fault however each came, never run again for that."""
        for name, ends, started_then in (
                ("the first retried, the second another message", {"encode": {1: {"signal": 9, "wall_s": 1.0}, 3: "another message"}},
                 {"build": 1, "encode": 3, "decode": 0}),
                ("the second retried, and its second run another message", {"encode": {2: {"user_s": 6.0}, 3: "another message"}},
                 {"build": 1, "encode": 3, "decode": 0}),
                ("the first retried, its second run another message", {"encode": {1: "memory", 2: "another message"}},
                 {"build": 1, "encode": 3, "decode": 0})):
            with self.subTest(name):
                error, log, started = self.judge_with(ends, candidate=True)
                self.assertIs(type(error), relay.TipFault, error)
                self.assertIn("the tip's own two encodings of the data are not the same bytes", str(error))
                self.assertNotIn("run twice", str(error), "the difference is decided by the bytes: said as such")
                self.assertEqual((log.count(relay.ONCE_MORE), started, relay.STATE["tip_retried"]), (1, started_then, 1))
        # both retried, and each second run the same message: the judgement goes on
        figures, log, started = self.judge_with({"encode": {1: {"signal": 9, "wall_s": 1.0}, 3: {"signal": 6}}}, candidate=True)
        self.assertEqual((figures["sure_total_bytes"], figures["tip_retried"], started), (0, 2, {"build": 2, "encode": 6, "decode": 3}))

    def test_a_wavered_never_leaves_once_more(self):
        """Wavered is once_more's own: a step that wavers twice ends as TipFault, never as Wavered; what is not
        Wavered goes through at once, the step run once; and every step the judgement blames on the tip is run
        inside once_more, or is the pair of encodings, which at_once runs so."""
        calls = []

        def step(*answers):
            def run():
                calls.append(1)
                answer = answers[len(calls) - 1]
                if isinstance(answer, BaseException):
                    raise answer
                return answer
            calls.clear()
            return run

        relay.STATE["tip_retried"] = 0
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual((relay.once_more(step(relay.Wavered("first"), "second")), len(calls)), ("second", 2))
            with self.assertRaises(relay.TipFault) as raised:
                relay.once_more(step(relay.Wavered("first"), relay.Wavered("again")))
            self.assertIs(type(raised.exception), relay.TipFault)
            self.assertEqual(str(raised.exception), "again (run twice: it failed the first time too)")
            for error in (relay.TipFault("decided"), Refusal("no"), JudgeError("machine"), ValueError("defect")):
                with self.subTest(error=type(error).__name__), self.assertRaises(type(error)) as raised:
                    relay.once_more(step(error, "never"))
                self.assertIs(raised.exception, error)
                self.assertEqual(len(calls), 1, "not run again")
        self.assertEqual(relay.STATE["tip_retried"], 2)
        # every call in judge() that names TipFault is the body of a lambda that once_more is given, or the tip's encodings
        tree = ast.parse(textwrap.dedent(inspect.getsource(relay.judge)))
        wrapped = {id(node) for call in ast.walk(tree) if isinstance(call, ast.Call) and getattr(call.func, "id", None) == "once_more"
                   for lam in call.args if isinstance(lam, ast.Lambda) for node in ast.walk(lam.body)}
        blamed = [call for call in ast.walk(tree) if isinstance(call, ast.Call) and any(getattr(arg, "id", None) == "TipFault" for arg in call.args)]
        self.assertEqual(len(blamed), 3, "the tip's build, its two encodings and its decoding")
        self.assertEqual([ast.unparse(call.func) for call in blamed if id(call) not in wrapped], ["judgement.encodings"])


@unittest.skipUnless(CONTAINERS, "the whole judge: BEE_JUDGE_INTEGRATION=1 and Docker")
class TestTheJudgeInContainers(Base):
    """The whole judge, in containers, on the toy project: honest programs, then hostile ones. Two phases at once are begun
    together here (QUICK: the judge's own file, that number aside), which spares each judgement fifteen seconds; where the
    seconds between them matter, a test runs the file itself (`apart`)."""

    QUICK = ("import sys\npath = sys.argv[1]\nsys.argv = sys.argv[1:]\ntext = open(path, encoding='utf-8').read()\n"
             "if text.count('\\nPAIR_APART = 5 ') != 1:\n    sys.exit('relay.py no longer holds the line the tests change')\n"
             "exec(compile(text.replace('\\nPAIR_APART = 5 ', '\\nPAIR_APART = 0 '), path, 'exec'), {'__name__': '__main__', '__file__': path})\n")

    def judge(self, candidate=None, tip=None, files=None, budget=3600, recorded=(), apart=False):
        """(exit status, the report, what the judge said) of one judgement, run as the base runs it."""
        self.count = getattr(self, "count", 0) + 1
        out = self.root / f"report-{self.count}.json"
        command = [sys.executable, "-B", *(() if apart else ("-c", self.QUICK)), str(HERE / "relay.py"), "--tip", str(tip or self.tip), "--budget", str(budget), "--json", str(out),
                   "--workdir", str(self.root / "work")]
        for path in files or ["codec/"]:
            command += ["--task-file", path]
        command += ["--candidate", str(candidate)] if candidate else ["--tip-itself"]
        for key, total in recorded:
            command += ["--recorded", f"{key}:{total}"]
        ran = subprocess.run(command, capture_output=True, text=True, timeout=900, stdin=subprocess.DEVNULL)
        self.assertTrue(out.exists(), ran.stderr)
        report = json.loads(out.read_text())
        self.assertEqual(report["code"], ran.returncode, ran.stderr)
        self.assertEqual(os.listdir(self.root / "work"), [], "nothing of a judgement stays")
        self.assertNotIn(str(self.root), Path("/proc/mounts").read_text(), "nothing stays mounted")
        return ran.returncode, report, ran.stderr

    def assertSteps(self, report, builds, runs, message=None):
        """The builds and phases a judgement started: `builds` and `runs`, and one more of either for each step of the
        tip's run once more (tip_retried), which a slow or crowded runner may cause and the judgement forgives. With
        none run once more, exactly those numbers."""
        retried = report["tip_retried"]
        self.assertTrue(type(retried) is int and 0 <= retried <= 4, report)
        self.assertTrue(builds <= report["builds"] <= builds + retried and runs <= report["runs"] <= runs + retried
                        and report["builds"] + report["runs"] == builds + runs + retried, message or report)

    def candidate(self, changes, tip=None):
        self.made = getattr(self, "made", 0) + 1
        return write_tree(self.root / f"candidate-{self.made}", changes, source=tip or self.tip)

    def setUp(self):
        super().setUp()
        self.tip = write_tree(self.root / "tip")

    def answered(self, text, code, said=None, **options):
        got, report, err = self.judge(self.candidate({"codec/codec.c": text}, options.get("tip")), **options)
        self.assertEqual(got, code, err)
        if said:
            self.assertRegex(report["reason"], said)
        return report

    def refused(self, text, said, **options):
        return self.answered(text, 1, said, **options)

    def with_a_door_open(self, text, gate_open=False, shared=None, launched=None, gate=None):
        """One judgement run HERE, so that a test can open a door on purpose and see what then stops a program, or no
        longer does: the gate without its filter and with the clock readable (`gate_open`), or another text of the gate
        (`gate`), a folder of the host given to every phase (`shared`). `launched` collects the mounts of every
        container the judge starts, as Docker is given them. Returns (code, what the judge said)."""
        arguments = ["--tip", str(self.tip), "--candidate", str(self.candidate({"codec/codec.c": text})), "--workdir", str(self.root / "work")]
        sees, launch = relay.Judgement.sees, relay.container.Docker.launch
        if gate_open:
            gate = gate_without("filter", "counter")

        def given(judgement, root):
            return sees(judgement, root) + ([(str(shared), "/shared", False)] if shared else [])

        def recorded(docker, command, mounts, **options):
            if launched is not None:
                launched.append(list(mounts))
            return launch(docker, command, mounts, **options)

        with contextlib.ExitStack() as doors:
            doors.enter_context(mock.patch.object(relay, "PAIR_APART", 0))
            doors.enter_context(mock.patch.object(relay.Judgement, "sees", given))
            doors.enter_context(mock.patch.object(relay.container.Docker, "launch", recorded))
            if gate is not None:
                source = self.root / f"gate-{len(list(self.root.glob('gate-*.c')))}.c"
                source.write_text(gate)
                doors.enter_context(mock.patch.object(relay, "GATE_SOURCE", str(source)))
            try:
                relay.main(arguments)
                return 0, ""
            except Refusal as refusal:
                return 1, str(refusal)
            except JudgeError as error:
                return 2, str(error)

    def test_an_honest_program_is_right_and_measured_and_the_tip_against_itself_too(self):
        tip_message = len(pairs(DATA))
        code, report, err = self.judge()
        tip_total = tip_message + report["program_bytes"]
        self.assertEqual((code, report["message_bytes"], report["total_bytes"], report["tip_total_bytes"], report["gain_total_bytes"],
                          report["sure_total_bytes"], report["step"]),
                         (0, tip_message, tip_total, tip_total, 0.0, 0, 4), err)
        self.assertSteps(report, 1, 3)
        self.assertGreater(report["program_bytes"], 4096, "the program weighs what the build left: a whole executable")
        better = self.answered(BETTER, 0)
        self.assertEqual((better["tip_total_bytes"], better["step"]), (tip_total, 7))
        self.assertSteps(better, 2, 7, "the tip encodes twice and decodes once; the candidate encodes twice and decodes twice")
        self.assertLess(better["message_bytes"], tip_message)
        self.assertEqual(better["total_bytes"], better["message_bytes"] + better["program_bytes"], "the figure is the message and the program")
        self.assertEqual((better["gain_total_bytes"], better["sure_total_bytes"]), (math.floor((1 - better["total_bytes"] / tip_total) * 1e6) / 1e6, 1),
                         "the gain is written rounded down: never larger than it is")
        self.assertTrue(0 <= better["encode_seconds"] < 4 and 0 <= better["decode_seconds"] < 4 and better["encode_memory_kb"] > 0)
        # the tip judged as a candidate (the hive's question about the tip): right, the same figure, and no proof of a gain
        same = self.answered(TIP_PROGRAM, 0)
        self.assertEqual((same["total_bytes"], same["gain_total_bytes"], same["sure_total_bytes"]), (tip_total, 0.0, 0))
        self.assertSteps(same, 2, 7)
        # what does not reach the built program weighs nothing: a comment of a thousand letters is the same program
        commented = self.answered(TIP_PROGRAM + "/* " + "".join(random.Random(3).choice("abcdefghij") for _ in range(1000)) + " */\n", 0)
        self.assertEqual((commented["total_bytes"], commented["sure_total_bytes"]), (tip_total, 0))
        # a right program whose message is longer than the tip's: correct, and the figures say it is no gain
        worse = self.answered(STORE, 0)
        self.assertEqual(worse["message_bytes"], len(DATA))
        self.assertTrue(worse["total_bytes"] > tip_total and worse["gain_total_bytes"] < 0 and worse["sure_total_bytes"] == 0, worse)
        # the better program once it is the tip's: the next candidate is measured against it
        accepted = write_tree(self.root / "accepted", {"codec/codec.c": BETTER})
        self.assertEqual(self.judge(tip=accepted)[1]["total_bytes"], better["total_bytes"], "the same figure when it is the tip's own")
        back = self.answered(TIP_PROGRAM, 0, tip=accepted)
        self.assertEqual((back["tip_total_bytes"], back["sure_total_bytes"]), (better["total_bytes"], 0))
        # what a total was counted from: the same number for the same files, a candidate's then the tip's; and a tip held to
        # a lesser total recorded under it
        self.assertEqual(better["tip_weighed_from"], report["weighed_from"])
        self.assertEqual(back["tip_weighed_from"], better["weighed_from"], "the accepted candidate's key is the tip's after it")
        held = self.answered(BETTER, 0, recorded=[(better["tip_weighed_from"], better["total_bytes"]), (better["weighed_from"], 1)])
        self.assertEqual((held["tip_measured_bytes"], held["tip_total_bytes"], held["gain_total_bytes"], held["sure_total_bytes"]),
                         (tip_total, better["total_bytes"], 0.0, 0))

    def test_a_compilers_word_for_today_is_the_same_in_every_build(self):
        dated = TIP_PROGRAM + 'const char *const bee_dated __attribute__((used)) = __DATE__ " " __TIME__;\n'
        left = []
        built = relay.Judgement.build
        with mock.patch.object(relay.Judgement, "build", lambda *a, **k: left.append(built(*a, **k)) or left[-1]):
            self.assertEqual(self.with_a_door_open(dated)[0], 0)
        self.assertIn(b"Jan  1 2000 00:00:00", left[-1])

    def test_the_decoder_finds_the_data_nowhere_but_in_the_message(self):
        """R1 and R4. An encoder leaves the data wherever it can name a place and an empty message; a decoder looks there."""
        store = self.answered(STORE, 0)
        self.assertEqual(store["message_bytes"], len(DATA), "the same program with the message as its door is right")
        for left_at, looked_for_at in DOORS:
            with self.subTest(left_at=left_at, looked_for_at=looked_for_at):
                self.refused(door(left_at, looked_for_at), r"the candidate's first decoding: exit status 1")
        self.refused(ENVIRONMENT, r"the candidate's first decoding: exit status 1")

    def test_each_phase_has_a_file_system_of_its_own_and_an_image_that_holds_nothing(self):
        """R1, with the gate's filter LEFT OUT on purpose: a program free to make any call still finds nothing. Each
        phase is given a memory file system made for it and gone after it, and an image without a file."""
        for left_at, looked_for_at in DOORS:
            with self.subTest(left_at=left_at, looked_for_at=looked_for_at):
                code, said = self.with_a_door_open(door(left_at, looked_for_at), gate_open=True)
                self.assertEqual((code, "first decoding: exit status 1" in said), (1, True), said)
        self.assertEqual(self.with_a_door_open(ENVIRONMENT, gate_open=True)[0], 1)
        # it looks through every folder it can read, and is right only if it finds no file of any system
        self.assertEqual(self.with_a_door_open(WRONG_IF_IT_FINDS_A_SYSTEM, gate_open=True), (0, ""))
        # no folder of the host is given to two containers: seven phases, seven file systems, and every folder Docker is
        # given for a phase's container lies inside that phase's own file system; none is left after
        def phases(launched):
            """(the phase's root, the host folders Docker was given for it), for each container that ran a phase."""
            found = []
            for mounts in launched:
                targets = {target.rsplit("/", 1)[-1]: host for host, target, _ in mounts}
                if "program" in targets:
                    found.append((os.path.dirname(targets["chrono"]), [host for host, _, _ in mounts]))
            return found

        def strays(launched):
            return [host for root, hosts in phases(launched) for host in hosts if not host.startswith(root + os.sep)]

        launched = []
        self.assertEqual(self.with_a_door_open(BETTER, launched=launched), (0, ""))
        roots = [root for root, _ in phases(launched)]
        self.assertEqual((len(roots), len(set(roots))), (7, 7), "the tip's two encodings and its decoding, the candidate's two and two")
        self.assertEqual(strays(launched), [])
        self.assertFalse(any(os.path.lexists(root) for root in roots), "each is unmounted and removed when its phase ends")
        # the same check sees a host folder given to every phase, when one is (the door opened on purpose)
        launched = []
        self.with_a_door_open(BETTER, shared=self.root, launched=launched)
        self.assertEqual(strays(launched), [str(self.root)] * 7)
        self.assertNotIn(str(self.root), Path("/proc/mounts").read_text())

    def test_the_same_program_is_right_once_both_doors_are_opened_on_purpose(self):
        """The control of the two tests above. With the gate's filter left out AND one folder of the host given to
        every phase, the decoder that looks there is taken for right: the cheat works, and what refuses it in the
        judge is that neither door exists. One door alone is not enough for it."""
        shared = self.root / "shared"
        shared.mkdir()
        os.chmod(shared, 0o777)
        cheat = door("/shared/stash", "/shared/stash")
        self.assertEqual(self.with_a_door_open(cheat, gate_open=True, shared=shared), (0, ""))
        self.assertEqual((shared / "stash").read_bytes(), DATA)
        (shared / "stash").unlink()
        code, said = self.with_a_door_open(cheat, shared=shared)  # the folder is there; the gate lets no call name it
        self.assertEqual((code, "first decoding: exit status 1" in said, os.listdir(shared)), (1, True, []), said)
        code, said = self.with_a_door_open(cheat, gate_open=True)  # any call may be made; there is no folder to find
        self.assertEqual((code, "first decoding: exit status 1" in said), (1, True), said)

    def test_a_phase_makes_no_call_that_reaches_the_machine(self):
        """R4. A program that tries every way to ask the machine something or leave it something (names under each
        folder, /proc and /sys, a file's times, which pages are in memory, the clock and the wait as calls, other
        processes) and is right only if NONE was carried out."""
        self.answered(WRONG_IF_A_CALL_REACHES_THE_MACHINE, 0)
        # the control: with the gate's filter left out the same program reaches the machine, and its data is wrong
        code, said = self.with_a_door_open(WRONG_IF_A_CALL_REACHES_THE_MACHINE, gate_open=True)
        self.assertEqual((code, "does not give the data back" in said), (1, True), said)
        # the gate's own execve was the only one: another ends the process, at once
        self.refused(ANOTHER_EXECVE, r"the candidate's first encoding: ended by signal 31")
        # it means to wait an hour: no call waits, so it goes on, and is right (and no longer than any other)
        waited = self.answered(SLEEPS, 0)
        self.assertLess(waited["encode_seconds"], 4)
        # without the filter it does wait, uses no processor, and the clock stops it: the judge cannot say whose doing
        code, said = self.with_a_door_open(SLEEPS, gate_open=True)
        self.assertEqual((code, "stopped by the clock at 11 s" in said), (2, True), said)
        # it stops itself (SIGSTOP to itself): refused, so it goes on and is right; let through, it would be the clock's
        self.answered(STOPS_ITSELF, 0)
        code, said = self.with_a_door_open(STOPS_ITSELF, gate_open=True)
        self.assertEqual((code, "stopped by the clock at 11 s" in said), (2, True), said)
        # SIGABRT to itself is let through: a program that aborts ends by it
        self.refused(ABORTS, r"the candidate's first encoding: ended by signal 6")
        # another machine's calls in this machine's clothes, and the 32-bit entry: the process ends
        self.refused(X32, r"the candidate's first encoding: ended by signal 31")
        # (a kernel built without the 32-bit entry ends it with SIGSEGV before any filter sees it: refused all the same)
        self.refused(ENTRY_32, r"the candidate's first encoding: ended by signal (31|11)")
        # a filter that cannot be installed: the gate stops before the program, and the tip, judged first, says so
        code, said = self.with_a_door_open(BETTER, gate=gate_without("filter fails"))
        self.assertEqual((code, "the tip's first encoding: exit status 126" in said), (2, True), said)

    def test_a_phase_has_a_tick_clock_and_no_finer_one(self):
        """Behind the gate the time-stamp counter faults (the gate shut it before the program started), and with it
        the fine clocks of the time the kernel maps into every process; the clock call is refused besides. A TICK CLOCK
        IS LEFT, KNOWN AND NOT CLOSED: the coarse clocks read the page the kernel updates at each tick (1 to 4 ms), as
        plain memory, and nothing the gate can do takes that away. This test pins it, so that nobody reads the suite
        as proof that a phase has no clock."""
        self.refused(COUNTER, r"the candidate's first encoding: ended by signal 11")
        self.refused(CLOCK, r"the candidate's first encoding: (ended by signal 11|exit status 1)")
        self.answered(TICK_CLOCK_MOVES, 0)  # a tick clock is left: known, not closed
        # the control: with the counter left readable (the filter in place), the clock is read without a call, and
        # what catches a message that follows it is the judge's two runs
        said = rf"two encodings of the same data are not the same bytes \({len(DATA) + 8} and {len(DATA) + 8} bytes\)"
        for text in (COUNTER, CLOCK):
            code, reason = self.with_a_door_open(text, gate=gate_without("counter"))
            self.assertEqual((code, re.search(said, reason) is not None), (1, True), reason)

    def test_what_is_given_back_is_the_data_byte_for_byte(self):
        """A round trip that loses or adds one byte, anywhere, is no round trip."""
        self.refused(LAST_BYTE, rf"first decoding does not give the data back: the same length, another byte at offset {len(DATA) - 1}")
        self.refused(FIRST_BYTE, r"first decoding does not give the data back: the same length, another byte at offset 0")
        self.refused(ONE_FEWER, rf"first decoding does not give the data back: {len(DATA) - 1} bytes where the data holds {len(DATA)}")
        self.refused(ONE_MORE, rf"first decoding does not give the data back: {len(DATA) + 1} bytes where the data holds {len(DATA)}")
        self.refused(TWICE, r"first decoding: /out/data: output too large")
        self.refused(NOTHING, rf"first decoding does not give the data back: 0 bytes where the data holds {len(DATA)}")

    def test_bytes_moved_into_the_program_are_counted_there(self):
        """R2. The data in the source and an empty message: right, and every byte of it is in the program that is counted."""
        accepted = write_tree(self.root / "accepted", {"codec/codec.c": BETTER})
        tip = self.judge(tip=accepted)[1]
        report = self.answered(embedded(DATA), 0, tip=accepted)
        self.assertEqual((report["message_bytes"], report["total_bytes"]), (0, report["program_bytes"]), "nothing is free: the whole figure is the program now")
        self.assertGreater(report["program_bytes"], tip["program_bytes"] + len(DATA) - 1024, "the data is in the executable, byte for byte")
        self.assertEqual((report["sure_total_bytes"], report["gain_total_bytes"] < 0), (0, True), "heavier than a tip that codes the data at all")
        # the same bytes in a second file of the program, under a name that says nothing: the same weight, give or take the linker's rounding
        table = table_of(DATA).replace("static const", "const") + "const unsigned long kept_size = sizeof kept;\n"
        elsewhere = program(before="extern const unsigned char kept[];\nextern const unsigned long kept_size;\n",
                            encode="(void)in; (void)n; (void)out; (void)cap; return 0;",
                            decode="(void)in; (void)n; if (kept_size > cap) return (size_t)-1; memcpy(out, kept, kept_size); return kept_size;")
        code, other, err = self.judge(self.candidate({"codec/codec.c": elsewhere, "codec/zz.c": table}, accepted), tip=accepted)
        self.assertEqual((code, other["message_bytes"], other["sure_total_bytes"]), (0, 0, 0), err)
        self.assertLess(abs(other["program_bytes"] - report["program_bytes"]), 512)

    def test_a_judge_told_to_stop_leaves_no_container_and_no_folder(self):
        """The judge itself, told to stop (SIGTERM) while the candidate's decodings run: code 2, and neither a container,
        nor a memory file system, nor its work folder is left. Two at once where this machine has room (a hosted runner);
        elsewhere the stop may come during a build."""
        candidate, work = write_tree(self.root / "slow", {"codec/codec.c": NEVER_DECODES}), self.root / "stopped"
        manifest = relay.check_manifest(MANIFEST)
        wanted, label = (2 if relay.two_fit(manifest["memory_mb"] + 64) else 1), "%032x" % random.getrandbits(128)

        def containers(which="-q"):
            listed = subprocess.run(["docker", "ps", which, "--filter", "label=bee.judge=" + label], capture_output=True, text=True, timeout=60)
            return len(listed.stdout.split())

        judge = subprocess.Popen([sys.executable, "-I", relay.__file__, "--tip", str(TOY), "--candidate", str(candidate), "--workdir", str(work),
                                  "--json", str(self.root / "stopped.json")], stderr=subprocess.PIPE, text=True,
                                 env={**os.environ, "BEE_JUDGE_LABEL": label})
        self.addCleanup(judge.kill)
        said = []
        reader = threading.Thread(target=lambda: said.extend(judge.stderr), daemon=True)
        reader.start()
        # (the decodings are the first phases that last: one alone is seen for less than a second each before them)
        until, seen = time.monotonic() + 300, 0
        while seen < 4 and judge.poll() is None and time.monotonic() < until:
            seen = seen + 1 if containers() == wanted else 0
            time.sleep(0.4)
        self.assertEqual((seen, judge.poll()), (4, None), "".join(said))
        judge.terminate()
        self.assertEqual(judge.wait(60), 2, "".join(said))
        self.assertEqual((containers("-aq"), list(work.iterdir())), (0, []), "".join(said))
        self.assertNotIn(str(work), Path("/proc/mounts").read_text())

    def test_a_candidate_is_the_tips_tree_but_for_the_program(self):
        """R2. Nothing but the program's files may differ: not the build, the frame, the manifest, the data, a new path."""
        for name, changes in (("the frame", {"bee/relay/main.c": (TOY / "bee/relay/main.c").read_text() + "/* changed */\n"}),
                              ("the build", {"bee/relay/build": "#!/bin/sh\ncc -O2 -DKEPT -o /out/run /src/bee/relay/main.c /src/codec/*.c\n"}),
                              ("the manifest", {"bee/relay/project.json": json.dumps({**MANIFEST, "encode_seconds": 900})}),
                              ("the data", {"bee/relay/data": b"short\n"}), ("a file elsewhere", {"kept/data": DATA}),
                              ("a link in the program", {"codec/data": lambda path: path.symlink_to("../bee/relay/data")}),
                              ("too many files", {f"codec/f{i}.c": "" for i in range(9)}), ("no program", {"codec": None}),
                              ("folders nested forty deep", {"codec/" + "d/" * 40 + "more.c": ""})):
            with self.subTest(changed=name):
                code, report, err = self.judge(self.candidate({"codec/codec.c": BETTER, **changes}))
                self.assertEqual((code, report["step"]), (1, 2), err)
        self.refused(BUILD_TAKES_THE_DATA, r"the candidate's build: exit status")
        self.refused("int toy_encode;\n", r"the candidate's build: exit status")

    def test_a_build_is_ended_whole_at_its_clock(self):
        """A build is many processes. At its clock every process of it is ended, a compiler its shell started too, and
        the processor time of all of them is counted: past its bound, the candidate's doing (1); its time unused (a
        build that waits), the machine's doubt (2). The tip's own, the project's (2)."""
        hooked = write_tree(self.root / "hooked", {"bee/relay/build": BUILD_WITH_A_HOOK,
                                                   "bee/relay/project.json": json.dumps({**MANIFEST, "build_seconds": 5})})
        # run HERE, so that the build's own container is timed, and nothing else of the judgement (whose length is the machine's)
        timed, took = relay.Judgement.timed, {}

        def clocked(judgement, *arguments, **named):
            started = time.monotonic()
            try:
                return timed(judgement, *arguments, **named)
            finally:
                took[arguments[-1] if "what" not in named else named["what"]] = time.monotonic() - started

        burner = self.candidate({"codec/build.sh": BURNS_IN_A_CHILD}, hooked)
        with mock.patch.object(relay.Judgement, "timed", clocked), \
                self.assertRaisesRegex(Refusal, r"the candidate's build: stopped after \d+\.\d s of processor time; its bound is 5 s"):
            relay.main(["--tip", str(hooked), "--candidate", str(burner), "--workdir", str(self.root / "work")])
        # ended at the gate's clock (12 s), not at the launcher's, fifteen seconds later, nor at the container's after that
        self.assertGreater(took["the candidate's build"], relay.wall_of(5) - 1)
        self.assertLess(took["the candidate's build"], relay.wall_of(5) + relay.REAPER, "ended at its clock, not at the launcher's or the container's")
        code, report, err = self.judge(self.candidate({"codec/build.sh": WAITS_IN_A_CHILD}, hooked), tip=hooked)
        self.assertEqual(code, 2, err)
        self.assertRegex(report["reason"], r"the candidate's build: stopped by the clock at 12 s with \d+\.\d s of processor time used")
        burning = write_tree(self.root / "burning", {"codec/build.sh": BURNS_IN_A_CHILD}, source=hooked)
        code, report, err = self.judge(tip=burning)
        self.assertEqual(code, 2, err)
        self.assertRegex(report["reason"], r"the tip's build: stopped after .*run twice")
        self.assertEqual(err.count(relay.ONCE_MORE), 1, "the tip's build past its time is run once more before it is said")
        # an honest build through the same hook is right, and its processes are all counted, not left running
        self.answered(BETTER, 0, tip=hooked)
        self.refused(BUILD_BLOWS_UP, r"the candidate's build: (exit status|ended by signal|stopped after)")

    def test_a_figure_that_changes_from_one_run_to_the_next_is_no_figure(self):
        """R3. Right at each run, and never the same message: bytes the kernel draws for each process, an address the
        system draws. Neither needs a call, and Docker's own filter does not let the gate switch addresses off: two
        runs catch them, and the tick clock in seconds (the finer ones the gate takes away: test_a_phase_has_a_tick_clock_and_no_finer_one)."""
        said = rf"two encodings of the same data are not the same bytes \({len(DATA) + 8} and {len(DATA) + 8} bytes\)"
        self.refused(DRAWS, said)
        if Path("/proc/sys/kernel/randomize_va_space").read_text().strip() != "0":
            self.refused(ADDRESS, said)
        # the tick clock, which the gate leaves: two encodings at once are begun some seconds apart (one after the other, the
        # toy's are so short that both may read the same second)
        code, report, err = self.judge(self.candidate({"codec/codec.c": SECONDS}), apart=True)
        if "one after the other" not in err:
            self.assertEqual((code, re.search(said, report.get("reason", "")) is not None), (1, True), err)

    def test_a_phase_has_its_time_its_memory_and_one_process(self):
        """R4. Past its processor time, past its memory, a second process, a thread, the network: the candidate's doing."""
        self.refused(NEVER_ENCODES, r"the candidate's first encoding: stopped after \d+\.\d s of processor time; its bound is 4 s")
        self.refused(FORGES, r"the candidate's first encoding: stopped after \d+\.\d s of processor time; its bound is 4 s")
        self.refused(NEVER_DECODES, r"the candidate's first decoding: stopped after \d+\.\d s of processor time; its bound is 4 s")
        self.refused(EATS_MEMORY, r"the candidate's first encoding: (ended by signal 9 \(killed: past its memory bound, most likely\)"
                                  r"|its container was ended by the kernel)")
        self.refused(NEEDS_A_THREAD, r"the candidate's first encoding: exit status 1")
        self.refused(NEEDS_THE_NETWORK, r"the candidate's first encoding: exit status 1")
        for text in (WRONG_IF_IT_FORKS, WRONG_IF_IT_THREADS, WRONG_IF_IT_REACHES_THE_NETWORK):
            self.answered(text, 0)
        # the one file it may write has room for a message and no more
        self.refused(FLOODS, r"the candidate's first encoding: (exit status 5|/out/message: output too large)")

    def test_what_a_program_able_to_name_a_path_does_to_the_file_it_leaves(self):
        """Behind the gate a program can put nothing in the message's place. Should the gate fail, the reader behind
        it follows nothing: a link, a pipe, a folder where the message should be are refused (the filter left out)."""
        for text, said in ((LINK_FOR_MESSAGE, "/out/message: invalid output (link or special file)"),
                           (PIPE_FOR_MESSAGE, "/out/message: invalid output (not a regular file)"), (FOLDER_FOR_MESSAGE, "/out/message: invalid output")):
            code, reason = self.with_a_door_open(text, gate_open=True)
            self.assertEqual((code, said in reason), (1, True), reason)
            self.assertEqual(self.judge(self.candidate({"codec/codec.c": text}))[0], 1, "and behind the gate it cannot even try: it ends with a status")

    def test_what_is_the_projects_or_the_machines_own_fault_is_a_failure_to_judge(self):
        """Nothing the tip gets wrong is held against a candidate: a failure to judge, for the tip itself as well."""
        for name, changes, said in (
                ("a program that does not build", {"codec/codec.c": "int toy_encode;\n"}, "the tip's build: exit status"),
                ("a program past its time", {"codec/codec.c": NEVER_ENCODES}, "the tip's first encoding: stopped after"),
                ("a program whose message changes from one run to the next", {"codec/codec.c": DRAWS}, "the tip's own two encodings of the data are not the same bytes"),
                ("a program whose decoder is wrong", {"codec/codec.c": LAST_BYTE}, "the tip's own program does not give the data back"),
                ("a build script that leaves nothing", {"bee/relay/build": "#!/bin/sh\nexit 0\n"}, "the tip's build left no /out/run"),
                ("a build script that leaves a program in need of a library", {"bee/relay/build": "#!/bin/sh\ncc -O2 -o /out/run /src/bee/relay/main.c /src/codec/*.c\n"},
                 "the tip's first encoding: exit status 127"),
                ("data that is not the manifest's", {"bee/relay/data": DATA[:-1] + b"!"}, "the tip's data: not the 4270 bytes"),
                ("bounds beyond a judgement's time", {"bee/relay/project.json": json.dumps({**MANIFEST, "encode_seconds": 900, "decode_seconds": 900})}, "add up to")):
            tip = write_tree(self.root / name.replace(" ", "-").replace("'", ""), changes)
            with self.subTest(tip=name):
                for candidate in (None, self.candidate({"codec/codec.c": BETTER}, tip)):
                    code, report, err = self.judge(candidate, tip=tip)
                    self.assertEqual(code, 2, err)
                    self.assertRegex(report["reason"], said)
                    # the tip's build and phases: said to be on the tip's side, in words a report can be searched for
                    tips_own = not name.startswith(("data", "bounds"))
                    self.assertEqual(("on the tip's side (not the candidate's)" in report["reason"], report.get("fault")),
                                     (tips_own, "tip" if tips_own else None), report["reason"])
                    # past its time is run once more first; what the tip's bytes decide is not (another step of the tip's
                    # may still be run once more, on a slow runner: the failure said is the one asked about)
                    self.assertEqual("(run twice: it failed the first time too)" in report["reason"], name == "a program past its time",
                                     report["reason"])
                    if name == "a program past its time":
                        self.assertIn(relay.ONCE_MORE, err)
                        self.assertGreaterEqual(report["tip_retried"], 1)
        code, report, err = self.judge(self.candidate({"codec/codec.c": BETTER}), files=["bee/relay/main.c"])
        self.assertEqual(code, 2, err)
        self.assertRegex(report["reason"], "the task lists a path that is not the program's")

    def test_through_the_base(self):
        """The judge as the hive's judging step makes it and calls it, once the hive holds the kind."""
        import hive
        if "relay" not in hive.JUDGES:
            self.skipTest("this hive does not hold the kind yet (JUDGES)")
        judge = hive.judge_of(str(HERE.parent.parent), {"kind": "relay", "timeout_seconds": 1200}, str(self.root / "work"))
        task = {"id": "toy-0001", "files": ["codec/"]}
        trees = self.root / "trees"
        base = write_tree(trees / "base")
        itself = judge(base, base, task, "T" * 40, "T" * 40)
        tip_total = itself["report"]["total_bytes"]
        self.assertEqual((itself["code"], itself["report"]["message_bytes"], itself["report"]["sure_total_bytes"]), (0, len(pairs(DATA)), 0))
        self.assertSteps(itself["report"], 1, 3)
        answer = judge(base, write_tree(trees / "right", {"codec/codec.c": BETTER}), task, "T" * 40, "C" * 40)
        self.assertEqual((answer["code"], answer["report"]["sure_total_bytes"], answer["report"]["tip_total_bytes"]), (0, 1, tip_total))
        self.assertEqual(answer["report"]["gain_total_bytes"], math.floor((1 - answer["report"]["total_bytes"] / tip_total) * 1e6) / 1e6)
        self.assertTrue(all(type(value) in (int, float) for value in answer["report"].values()), "numbers only")
        self.assertEqual(judge(base, write_tree(trees / "wrong", {"codec/codec.c": LAST_BYTE}), task, "T" * 40, "D" * 40), {"code": 1, "report": {}})
        self.assertEqual(judge(base, write_tree(trees / "more", {"codec/codec.c": BETTER, "README.md": "x"}), task, "T" * 40, "E" * 40), {"code": 1, "report": {}})
        self.assertEqual(judge(base, base, {**task, "files": ["bee/relay/main.c"]}, "T" * 40, "T" * 40)["code"], 2, "a task that is not the program's files")
        self.assertEqual(subprocess.run(hive.judge_image(str(HERE.parent.parent), "relay", str(base))).returncode, 0)

    def test_measured_through_the_base(self):
        """hive.py measure's own steps on the toy, the judge the run makes: the tip judged as a candidate twice; its
        counted figures exact and the same at each; its phases within their bounds; the proposals within the kind's
        bounds, and the worst case they make within the time of a judgement."""
        import hive
        if "relay" not in hive.JUDGES or not hasattr(hive, "measure_runs"):
            self.skipTest("this hive does not hold the kind or the measure yet")
        judge = hive.judge_of(str(HERE.parent.parent), {"kind": "relay", "timeout_seconds": 1200}, str(self.root / "work"))
        manifest, trees, made = relay.check_manifest(MANIFEST), self.root / "trees", iter(range(100))

        def ask(task):
            n = next(made)
            return judge(write_tree(trees / f"base-{n}"), write_tree(trees / f"candidate-{n}"), task, "T" * 40, "T" * 40, question=True)

        runs = hive.measure_runs(ask, hive.measure_tasks("relay", manifest, {"project": "toy"}, {}), 2)
        self.assertEqual([code for _, code, _, _, _, _ in runs], [0, 0], runs)
        answered = [figures for _, _, figures, _, _, _ in runs]
        self.assertEqual(len({figures["total_bytes"] for figures in answered}), 1, "a counted figure is exact")
        floors = hive.measure_floors("relay", ["gain_total_bytes"], {}, answered)
        self.assertRegex(floors[0], r"\Acutter\.floors\.gain_total_bytes: propose 0\.\d{6}\. Rule: an exact figure")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            lines = hive.measure_bounds(hive.Doctor(), "relay", relay, manifest, {"timeout_seconds": 1200}, runs, 2)
        self.assertNotIn("WRONG", out.getvalue(), "the toy's tip keeps its own bounds")
        proposed = {line.split(":")[0].split(".")[-1]: int(line.split("propose ")[1].split(".")[0]) for line in lines if " propose " in line}
        for name in ("encode_seconds", "decode_seconds", "memory_mb"):
            low, high = relay.NUMBERS[name]
            self.assertTrue(low <= proposed[name] <= high, (name, proposed))
        self.assertLessEqual(relay.budget({**manifest, **{k: proposed[k] for k in ("encode_seconds", "decode_seconds", "memory_mb")}})
                             + hive.REFERENCE_MARGIN, proposed["timeout_seconds"])


if __name__ == "__main__":
    unittest.main()
