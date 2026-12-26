/* The tests kind's runner (docs/tests-judge.md, "Exactness", "Who writes what"): one run of one built program on one
   input, and the word that says how it ended, on the runner's own standard output, one line:

     exit:N      the program ended with status N
     signal:N    the program was ended by the signal N (not SIGKILL)
     long        the program wrote more than FILE_BYTES of its answer (the runner ended it)
     steps       the program wrote the step budget's mark on descriptor 3 (tests_steps.c): past its budget
     clock       the runner stopped it at its time bound
     oom         the container's memory bound ended it (the control group's own count of such ends grew)
     killed      a SIGKILL the runner did not send and cannot name (the memory bound where the count cannot be read)
     setup       the run could not be set up: its files, its bounds, its user, its program (never the program's doing)

   The runner says "clock", "oom", "killed" and "setup" from what it saw itself, never from an exit status: no status a
   program can choose reads as one of them. "steps" is a mark the program writes: a program could write it itself, which
   is then its own way of ending, as any other. The registry's file, built by the kind's build container and mounted
   read-only.

     tests_run UID SECONDS FILE_BYTES MEMORY_BYTES INPUT OUTPUT SCRATCH PROGRAM [NAME=VALUE ...] [-- ARGUMENT ...]

   (ARGUMENTs, after « -- »: the program's own, for the kind's tools that the play runs as a user of their own, as it
   runs a built program: gcov, gcov-tool, cat. A built program is given none, and is named « run », not by its path.)

   Run as root (the play containers, which hold no capability but SETUID and SETGID), the program runs as UID, with no
   group, no capability, the umask 077, and no environment but the NAME=VALUE given and TMPDIR and HOME at SCRATCH (a
   folder of its own, emptied after it). It cannot write what the shell that called the runner writes (root's files),
   nor signal it, nor reach another run of another UID. Its standard input is INPUT; its standard output a pipe the runner
   reads into OUTPUT (FILE_BYTES of it kept: past them the run is ended); its standard error nothing; what it writes into
   files at most 1 GiB each (and never above the container's own bound); its address space at most MEMORY_BYTES (0: no
   bound, for the sanitizers' build); its user has at most RUN_PROCESSES processes at once, where the runner's own
   environment holds that number. Before it, no process of UID may be alive (else the runner fails: exit status 3).
   When it ends, or at its time bound, every process of UID is killed and reaped (the runner is their subreaper), what
   UID owns at the top of /tmp and /dev/shm and in SCRATCH is removed, and no process of UID may be left: else the runner
   fails (exit status 3), and the play with it. Run as any other user (the tests' own stand-in, without a container), the
   program runs as that user, in a process group of its own, which is what is killed. */
#define _GNU_SOURCE
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <ftw.h>
#include <grp.h>
#include <poll.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

static uid_t run_uid;
static pid_t the_run;          /* the program's own process: its end kept wherever it is reaped */
static int the_run_status, the_run_reaped;

static void reap_all(void)
{
    /* Every child the runner has that has ended, reaped; the program's own end kept. */
    int status;
    pid_t done;
    while ((done = waitpid(-1, &status, WNOHANG)) > 0)
        if (done == the_run) {
            the_run_status = status;
            the_run_reaped = 1;
        }
}

static long oom_kills(void)
{
    char key[64];
    long value, found = -1;
    FILE *events = fopen("/sys/fs/cgroup/memory.events", "r");
    if (events == NULL)
        return -1;
    while (fscanf(events, "%63s %ld", key, &value) == 2)
        if (strcmp(key, "oom_kill") == 0)
            found = value;
    fclose(events);
    return found;
}

static long long now_ms(void)
{
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return (long long)t.tv_sec * 1000 + t.tv_nsec / 1000000;
}

static void pause_ms(long ms)
{
    struct timespec t = {ms / 1000, (ms % 1000) * 1000000L};
    while (nanosleep(&t, &t) != 0 && errno == EINTR)
        ;
}

static int alive_of(uid_t uid, pid_t except, int count_zombies)
{
    /* How many processes of UID (by their real user) are alive (zombies too, with count_zombies), but `except`. */
    DIR *proc = opendir("/proc");
    struct dirent *entry;
    int found = 0;
    if (proc == NULL)
        return -1;
    while ((entry = readdir(proc)) != NULL) {
        char path[64], line[256];
        unsigned long real = 0;
        int is_uid = 0, zombie = 0;
        FILE *status;
        pid_t pid = (pid_t)strtol(entry->d_name, NULL, 10);
        if (pid <= 0 || pid == except)
            continue;
        snprintf(path, sizeof path, "/proc/%d/status", (int)pid);
        if ((status = fopen(path, "r")) == NULL)
            continue;
        while (fgets(line, sizeof line, status) != NULL) {
            if (strncmp(line, "State:", 6) == 0 && strchr(line, 'Z') != NULL)
                zombie = 1;
            if (sscanf(line, "Uid: %lu", &real) == 1) {
                is_uid = real == (unsigned long)uid;
                break;
            }
        }
        fclose(status);
        if (is_uid && (count_zombies || !zombie))
            found++;
    }
    closedir(proc);
    return found;
}

static int remove_owned(const char *path, const struct stat *seen, int kind, struct FTW *where)
{
    /* nftw's step: what UID owns under a folder of its own, removed (the folder itself kept). */
    (void)kind;
    if (where->level > 0 && seen->st_uid == run_uid)
        remove(path);
    return 0;
}

static int opened;             /* the closed folders open_owned opened in one walk */

static int open_owned(const char *path, const struct stat *seen, int kind, struct FTW *where)
{
    /* nftw's step, before a folder's content is read: a folder UID owns opened to UID, so that what it holds can go. One
       that nftw could not read (closed to its own user: FTW_DNR) is opened for the next walk, and counted. */
    (void)where;
    if ((kind == FTW_D || kind == FTW_DNR) && seen->st_uid == run_uid && chmod(path, 0700) == 0 && kind == FTW_DNR)
        opened++;
    return 0;
}

static void remove_tree(const char *path)
{
    /* (a walk opens the closed folders it meets, and the next one reads them: as many walks as such folders are deep) */
    int walks = 0;
    do {
        opened = 0;
        nftw(path, open_owned, 16, FTW_PHYS);
    } while (opened > 0 && ++walks < 4096);
    nftw(path, remove_owned, 16, FTW_DEPTH | FTW_PHYS);
}

static void clean_top(const char *folder)
{
    /* What UID owns at the top of a folder every user writes (/tmp, /dev/shm), removed with all it holds. */
    DIR *listing = opendir(folder);
    struct dirent *entry;
    if (listing == NULL)
        return;
    while ((entry = readdir(listing)) != NULL) {
        char path[4096];
        struct stat seen;
        if (strcmp(entry->d_name, ".") == 0 || strcmp(entry->d_name, "..") == 0)
            continue;
        snprintf(path, sizeof path, "%s/%s", folder, entry->d_name);
        if (lstat(path, &seen) == 0 && seen.st_uid == run_uid) {
            if (S_ISDIR(seen.st_mode))
                remove_tree(path);
            remove(path);
        }
    }
    closedir(listing);
}

/* The killers' own users (sweep): the 3,000 from KILLERS up, above every user a run is given (tests_play.sh: 30000 to
   62000), so that no run is one of them. KILLER_SECONDS: the most a killer is waited for. */
#define KILLERS 62001
#define KILLER_SECONDS 60

static int sweep(uid_t uid, pid_t group, const char *scratch)
{
    /* Every process of UID killed, by a process whose effective user is UID (root here holds no capability to signal
       another user), until none is left alive; what UID left in its scratch folder, /tmp and /dev/shm, removed by that
       process; then every child of the runner (the run's descendants are, the runner being their subreaper) reaped,
       and no process of UID left, not even a zombie. 0 when so; -1 when not, which fails the runner. */
    int tries;
    if (getuid() != 0) {
        kill(-group, SIGKILL);
        reap_all();
        return 0;
    }
    for (tries = 0; tries < 5; tries++) {
        pid_t killer = fork();
        int status = 1;
        if (killer == 0) {
            int round, descriptor, nothing = open("/dev/null", O_RDWR);
            /* Its real and saved users are a killer's own, one for each run's user (the shards' users, whose runs are
               swept side by side, are in a row: no two killers share one, and none ends another). So no process of UID
               may signal it, to stop it or to end it; UID as its effective user is what lets it signal them and remove
               their files. */
            uid_t own = KILLERS + uid % 3000;
            /* Nothing of the runner's in its hands: a process of UID could otherwise write into the runner's own word
               through /proc/<killer>/fd before it is killed. */
            if (nothing < 0 || dup2(nothing, 0) < 0 || dup2(nothing, 1) < 0 || dup2(nothing, 2) < 0)
                _exit(2);
            for (descriptor = 3; descriptor < 1024; descriptor++)
                close(descriptor);
            if (setgroups(0, NULL) != 0 || setgid(uid) != 0 || setresuid(own, uid, own) != 0 || getuid() != own
                || geteuid() != uid)
                _exit(2);
            for (round = 0; round < 100; round++) {
                kill(-1, SIGKILL);
                if (alive_of(uid, getpid(), 0) == 0)
                    break;
                pause_ms(10);
            }
            if (alive_of(uid, getpid(), 0) != 0)
                _exit(1);
            run_uid = uid;
            remove_tree(scratch);  /* (the folder itself is root's, and stays) */
            clean_top("/tmp");
            clean_top("/dev/shm");
            _exit(0);
        }
        if (killer < 0) {
            pause_ms(50);
            continue;
        }
        /* The killer's end, or its stop, waited for no longer than KILLER_SECONDS: at that, the alarm ends the runner
           itself (SIGALRM, as the system handles it: no word is said, and the play fails). A killer that was stopped
           has not done its work, and root here cannot end it: the runner fails. */
        signal(SIGALRM, SIG_DFL);
        alarm(KILLER_SECONDS);
        while (waitpid(killer, &status, WUNTRACED) < 0 && errno == EINTR)
            ;
        alarm(0);
        if (WIFSTOPPED(status))
            return -1;
        if (WIFEXITED(status) && WEXITSTATUS(status) == 0)
            break;
        pause_ms(50);
    }
    if (tries == 5)
        return -1;
    for (tries = 0; tries < 200; tries++) {
        reap_all();
        if (alive_of(uid, 0, 1) == 0)
            return 0;
        pause_ms(5);
    }
    return -1;
}

static unsigned long long number(const char *text)
{
    char *end;
    unsigned long long value;
    errno = 0;
    value = strtoull(text, &end, 10);
    if (errno != 0 || end == text || *end != '\0') {
        fprintf(stderr, "tests_run: not a number: %s\n", text);
        exit(3);
    }
    return value;
}

#define STACK_BYTES (8ULL << 20) /* a run's stack */

static int bound(int resource, unsigned long long wanted)
{
    /* A limit lowered to `wanted`, never raised above what the container gives (its own hard limits: no capability
       here raises one). */
    struct rlimit now;
    if (getrlimit(resource, &now) != 0)
        return -1;
    if (now.rlim_max != RLIM_INFINITY && (unsigned long long)now.rlim_max < wanted)
        wanted = now.rlim_max;
    now.rlim_cur = now.rlim_max = (rlim_t)wanted;
    return setrlimit(resource, &now);
}

static int stack(void)
{
    /* The stack is STACK_BYTES or the run is not set up: with less, a recursion would end elsewhere, and the verdict with it. */
    struct rlimit now;
    if (bound(RLIMIT_STACK, STACK_BYTES) != 0 || getrlimit(RLIMIT_STACK, &now) != 0)
        return -1;
    return now.rlim_cur == STACK_BYTES ? 0 : -1;
}

static int above(int descriptor)
{
    /* The descriptor moved to 16 or above, out of the way of 0 to 3; -1 where it is not one. */
    int moved = descriptor < 0 ? -1 : fcntl(descriptor, F_DUPFD, 16);
    if (descriptor >= 0)
        close(descriptor);
    return moved;
}

static void failed_setup(int report)
{
    /* The run could not be set up: said to the runner on the setup pipe, never by an exit status. */
    static const char mark = 'X';
    (void)!write(report, &mark, 1);
    _exit(127);
}

int main(int argc, char **argv)
{
    uid_t uid;
    unsigned long long seconds, file_bytes, memory_bytes, processes = 0, total = 0;
    int marker[2], answer[2], setup[2], status = 0, clocked = 0, long_ = 0, stepped, failed, output, ended = 0;
    long before, after;
    long long deadline;
    char mark, block[65536];
    ssize_t got;
    pid_t child;

    if (argc < 9) {
        fprintf(stderr, "tests_run UID SECONDS FILE_BYTES MEMORY_BYTES INPUT OUTPUT SCRATCH PROGRAM [NAME=VALUE ...] [-- ARGUMENT ...]\n");
        return 3;
    }
    uid = (uid_t)number(argv[1]);
    seconds = number(argv[2]);
    file_bytes = number(argv[3]);
    memory_bytes = number(argv[4]);
    if (getenv("RUN_PROCESSES") != NULL)  /* (the runner's own environment, never the program's) */
        processes = number(getenv("RUN_PROCESSES"));
    if (uid == 0 || uid >= KILLERS || seconds == 0 || pipe(marker) != 0 || pipe(answer) != 0 || pipe2(setup, O_CLOEXEC) != 0) {
        fprintf(stderr, "tests_run: a run is never root's, nor a user from %d up (the killers' own), and has a time bound\n", KILLERS);
        return 3;
    }
    if (getuid() == 0) {
        int alive = alive_of(uid, 0, 1);
        if (alive != 0) {
            fprintf(stderr, "tests_run: %d process(es) of user %d alive before the run\n", alive, (int)uid);
            return 3;
        }
        prctl(PR_SET_CHILD_SUBREAPER, 1);  /* (what the run starts and leaves comes back to the runner, to be reaped) */
    }
    output = open(argv[6], O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0644);  /* (the runner's, never the program's) */
    if (output < 0) {
        perror("tests_run: the output");
        return 3;
    }
    before = oom_kills();
    child = fork();
    if (child < 0) {
        printf("setup\n");
        return 0;
    }
    the_run = child;
    if (child == 0) {
        /* Its files: the bound of what it writes itself (gcov's counters, for one) is far above an answer's, and at most
           the container's own; its answer goes through the runner, which keeps FILE_BYTES of it. */
        int given = above(open(argv[5], O_RDONLY)), nothing = above(open("/dev/null", O_WRONLY)), descriptor;
        int answer_end = above(answer[1]), marker_end = above(marker[1]), report = above(setup[1]);
        static char tmpdir[4200], home[4200];
        char *environment[256];
        int count = 0, at;
        if (report < 0)
            _exit(127);
        fcntl(report, F_SETFD, FD_CLOEXEC);
        setpgid(0, 0);
        if (given < 0 || nothing < 0 || answer_end < 0 || marker_end < 0 || dup2(given, 0) < 0 || dup2(answer_end, 1) < 0
            || dup2(nothing, 2) < 0 || dup2(marker_end, 3) < 0)
            failed_setup(report);
        for (descriptor = 4; descriptor < 1024; descriptor++)
            if (descriptor != report)
                close(descriptor);
        /* No core: 1 byte, not 0. Where the machine pipes its cores to a program (Ubuntu's, GitHub's runners), the kernel
           starts it at 0 too, for each crash, on the machine itself even from a container; 1 is the one value that does not
           (core(5) and the kernel's coredump.c). Mutants crash by the hundred: they would hold the machine, and the clock
           would end honest runs. */
        /* (its stack too: a recursion ends where it ends here, whatever stack the machine gives its own programs) */
        if (bound(RLIMIT_FSIZE, 1ULL << 30) != 0 || bound(RLIMIT_CORE, 1) != 0 || stack() != 0
            || (memory_bytes != 0 && bound(RLIMIT_AS, memory_bytes) != 0))
            failed_setup(report);
        /* (as root, where the play asks for it: the most processes the run's user may have at once, set here, in the run's
           own process and before it takes that user, so that it holds neither the play's shell nor the runner) */
        if (getuid() == 0 && processes != 0 && bound(RLIMIT_NPROC, processes) != 0)
            failed_setup(report);
        if (getuid() == 0 && (setgroups(0, NULL) != 0 || setgid(uid) != 0 || setuid(uid) != 0 || getuid() != uid
                              || geteuid() != uid))
            failed_setup(report);
        umask(077);
        snprintf(tmpdir, sizeof tmpdir, "TMPDIR=%s", argv[7]);
        snprintf(home, sizeof home, "HOME=%s", argv[7]);
        environment[count++] = tmpdir;
        environment[count++] = home;
        for (at = 9; at < argc && count < 254 && strcmp(argv[at], "--") != 0; at++)
            environment[count++] = argv[at];
        environment[count] = NULL;
        {
            /* A built program is named « run », whatever its file (the library's, a mutant's, the sanitizers' build's):
               an answer that shows its name is the same from each. A tool of the kind's keeps its own path. */
            static char name[] = "run";
            char *arguments[256];
            int given_count = 0, tool = at < argc && strcmp(argv[at], "--") == 0;
            arguments[given_count++] = tool ? argv[8] : name;
            if (tool)
                for (at++; at < argc && given_count < 255; at++)
                    arguments[given_count++] = argv[at];
            arguments[given_count] = NULL;
            execve(argv[8], arguments, environment);
        }
        failed_setup(report);
    }
    close(marker[1]);
    close(answer[1]);
    close(setup[1]);
    deadline = now_ms() + (long long)seconds * 1000;
    /* Its answer, to its end (every holder of the pipe gone) or to the deadline: FILE_BYTES of it kept; past them, or at
       the deadline, the run is ended. */
    for (;;) {
        struct pollfd wanted = {answer[0], POLLIN, 0};
        long long left = deadline - now_ms();
        int ready;
        if (left <= 0) {
            if (!clocked && !long_) {
                clocked = 1;
                if (sweep(uid, child, argv[7]) != 0)
                    return 3;
            }
            left = 1000;  /* (after the sweep, every holder of the pipe is gone: its end comes) */
        }
        ready = poll(&wanted, 1, left > 1000 ? 1000 : (int)left);
        if (ready < 0 && errno != EINTR) {
            perror("tests_run: poll");
            return 3;
        }
        if (ready <= 0)
            continue;
        got = read(answer[0], block, sizeof block);
        if (got > 0) {
            if (!long_ && !clocked) {
                unsigned long long room = file_bytes - total, kept = (unsigned long long)got < room ? (unsigned long long)got : room;
                if (kept > 0 && write(output, block, kept) != (ssize_t)kept) {
                    perror("tests_run: the output");
                    return 3;
                }
                total += (unsigned long long)got;
                if (total > file_bytes) {
                    long_ = 1;
                    if (sweep(uid, child, argv[7]) != 0)
                        return 3;
                }
            }
            continue;
        }
        if (got == 0)
            break;
        if (errno != EINTR && errno != EAGAIN) {
            perror("tests_run: read");
            return 3;
        }
    }
    /* Its end: waited for to the deadline, then ended. */
    for (;;) {
        reap_all();
        if (the_run_reaped) {
            status = the_run_status;
            ended = 1;
            break;
        }
        if (now_ms() >= deadline && !clocked && !long_) {
            clocked = 1;
            if (sweep(uid, child, argv[7]) != 0)
                return 3;
            continue;
        }
        pause_ms(1);
    }
    (void)ended;
    if (sweep(uid, child, argv[7]) != 0)  /* (what the program started, gone with it; its scratch emptied) */
        return 3;
    close(output);
    fcntl(setup[0], F_SETFL, O_NONBLOCK);
    failed = read(setup[0], &mark, 1) == 1;
    fcntl(marker[0], F_SETFL, O_NONBLOCK);
    stepped = read(marker[0], &mark, 1) == 1;
    after = oom_kills();
    if (failed)
        printf("setup\n");
    else if (clocked)
        printf("clock\n");
    else if (long_)
        printf("long\n");
    else if (WIFSIGNALED(status) && WTERMSIG(status) == SIGKILL)
        printf(before >= 0 && after > before ? "oom\n" : "killed\n");
    else if (stepped)
        printf("steps\n");
    else if (WIFSIGNALED(status))
        printf("signal:%d\n", WTERMSIG(status));
    else if (WIFEXITED(status))
        printf("exit:%d\n", WEXITSTATUS(status));
    else
        return 3;
    return 0;
}
