/* The tests kind's runner (docs/tests-judge.md, "Exactness"): one run of one built program on one input, and the
   word that says how it ended, on the runner's own standard output, one line:

     exit:N      the program ended with status N
     signal:N    the program was ended by the signal N
     long        the program wrote more than FILE_BYTES of its answer (the runner ended it)
     steps       the program passed the step budget (tests_steps.c wrote its mark on descriptor 3)
     clock       the runner stopped it at its time bound
     oom         the container's memory bound ended it (the control group's own count of such ends grew)

   The runner says "clock" and "oom" from what it saw itself, never from an exit status: no status a program can
   choose reads as one of them. The registry's file, built by the kind's build container and mounted read-only.

     tests_run UID SECONDS FILE_BYTES MEMORY_BYTES INPUT OUTPUT PROGRAM [NAME=VALUE ...]

   Run as root (the play containers, which hold no capability but SETUID and SETGID), the program runs as UID, with no
   group, no capability and no environment but the NAME=VALUE given: it cannot write what the shell that called the
   runner writes (root's files), nor signal it, nor reach another run of another UID. Its standard input is INPUT, its
   standard output a pipe the runner reads into OUTPUT (FILE_BYTES of it kept: past them the run is ended), its
   standard error nothing, what it writes into files at most 1 GiB each, its address space at
   most MEMORY_BYTES (0: no bound, for the sanitizers' build). When it ends, or at its time bound, every process of UID
   is killed: nothing it started outlives it. Run as any other user (the tests' own stand-in, without a container), the
   program runs as that user, in a process group of its own, which is what is killed. */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <grp.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/resource.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <unistd.h>

static volatile sig_atomic_t rang;

static void ring(int signal_number)
{
    (void)signal_number;
    rang = 1;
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

static void sweep(uid_t uid, pid_t group)
{
    /* Every process of UID killed, by a process of UID: root here holds no capability to signal another user. */
    if (getuid() == 0) {
        pid_t killer = fork();
        if (killer == 0) {
            if (setgroups(0, NULL) != 0 || setgid(uid) != 0 || setuid(uid) != 0)
                _exit(1);
            kill(-1, SIGKILL);
            _exit(0);
        }
        if (killer > 0)
            while (waitpid(killer, NULL, 0) < 0 && errno == EINTR)
                ;
    } else {
        kill(-group, SIGKILL);
    }
}

static unsigned long long number(const char *text)
{
    char *end;
    unsigned long long value;
    errno = 0;
    value = strtoull(text, &end, 10);
    if (errno != 0 || end == text || *end != '\0') {
        fprintf(stderr, "tests_run: not a number: %s\n", text);
        exit(2);
    }
    return value;
}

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

static int above(int descriptor)
{
    /* The descriptor moved to 16 or above, out of the way of 0 to 3. */
    int moved = fcntl(descriptor, F_DUPFD, 16);
    if (moved < 0)
        _exit(126);
    close(descriptor);
    return moved;
}

int main(int argc, char **argv)
{
    uid_t uid;
    unsigned long long seconds, file_bytes, memory_bytes, total = 0;
    int marker[2], answer[2], status = 0, clocked = 0, long_ = 0, stepped, output;
    long before, after;
    char mark, block[65536];
    ssize_t got;
    pid_t child;
    struct sigaction alarm_action;

    if (argc < 8) {
        fprintf(stderr, "tests_run UID SECONDS FILE_BYTES MEMORY_BYTES INPUT OUTPUT PROGRAM [NAME=VALUE ...]\n");
        return 2;
    }
    uid = (uid_t)number(argv[1]);
    seconds = number(argv[2]);
    file_bytes = number(argv[3]);
    memory_bytes = number(argv[4]);
    if (uid == 0 || seconds == 0 || pipe(marker) != 0 || pipe(answer) != 0) {
        fprintf(stderr, "tests_run: a run is never root's, and has a time bound\n");
        return 2;
    }
    output = open(argv[6], O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0644);  /* (the runner's, never the program's) */
    if (output < 0) {
        perror("tests_run: the output");
        return 2;
    }
    before = oom_kills();
    child = fork();
    if (child < 0) {
        perror("tests_run: fork");
        return 2;
    }
    if (child == 0) {
        /* Its files: the bound of what it writes itself (gcov's counters, for one) is far above an answer's, and at most
           the container's own; its answer goes through the runner, which keeps FILE_BYTES of it. */
        int given = above(open(argv[5], O_RDONLY)), nothing = above(open("/dev/null", O_WRONLY)), descriptor;
        int answer_end = above(answer[1]), marker_end = above(marker[1]);
        setpgid(0, 0);
        if (dup2(given, 0) < 0 || dup2(answer_end, 1) < 0 || dup2(nothing, 2) < 0 || dup2(marker_end, 3) < 0)
            _exit(126);
        for (descriptor = 4; descriptor < 1024; descriptor++)
            close(descriptor);
        if (bound(RLIMIT_FSIZE, 1ULL << 30) != 0 || bound(RLIMIT_CORE, 0) != 0 || (memory_bytes != 0 && bound(RLIMIT_AS, memory_bytes) != 0))
            _exit(126);
        if (getuid() == 0 && (setgroups(0, NULL) != 0 || setgid(uid) != 0 || setuid(uid) != 0 || getuid() != uid
                              || geteuid() != uid))
            _exit(126);
        {
            char *arguments[] = {argv[7], NULL};
            execve(argv[7], arguments, argv + 8);
        }
        _exit(127);
    }
    close(marker[1]);
    close(answer[1]);
    memset(&alarm_action, 0, sizeof alarm_action);
    alarm_action.sa_handler = ring;
    sigaction(SIGALRM, &alarm_action, NULL);  /* (no SA_RESTART: a read or a wait below ends at the alarm) */
    alarm((unsigned)seconds);
    /* Its answer, to its end (every holder of the pipe gone): FILE_BYTES of it kept; past them, the run is ended. */
    for (;;) {
        got = read(answer[0], block, sizeof block);
        if (got > 0) {
            if (!long_) {
                unsigned long long room = file_bytes - total, kept = (unsigned long long)got < room ? (unsigned long long)got : room;
                if (kept > 0 && write(output, block, kept) != (ssize_t)kept) {
                    perror("tests_run: the output");
                    return 2;
                }
                total += (unsigned long long)got;
                if (total > file_bytes) {
                    long_ = 1;
                    sweep(uid, child);
                }
            }
            continue;
        }
        if (got == 0)
            break;
        if (errno != EINTR) {
            perror("tests_run: read");
            return 2;
        }
        if (rang && !clocked) {
            clocked = 1;
            sweep(uid, child);
        }
    }
    while (waitpid(child, &status, 0) < 0) {
        if (errno != EINTR) {
            perror("tests_run: waitpid");
            return 2;
        }
        if (rang && !clocked) {
            clocked = 1;
            sweep(uid, child);
        }
    }
    alarm(0);
    sweep(uid, child);  /* (what the program started, gone with it) */
    close(output);
    fcntl(marker[0], F_SETFL, O_NONBLOCK);
    stepped = read(marker[0], &mark, 1) == 1;
    after = oom_kills();
    if (clocked)
        printf("clock\n");
    else if (long_)
        printf("long\n");
    else if (WIFSIGNALED(status) && WTERMSIG(status) == SIGKILL && before >= 0 && after > before)
        printf("oom\n");
    else if (stepped)
        printf("steps\n");
    else if (WIFSIGNALED(status))
        printf("signal:%d\n", WTERMSIG(status));
    else if (WIFEXITED(status))
        printf("exit:%d\n", WEXITSTATUS(status));  /* (126 and 127: the run could not be set up; above a driver's 63) */
    else
        return 2;
    return 0;
}
