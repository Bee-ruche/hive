/* Launcher and stopwatch of Bee's common judge (docs/common-judge.md; first written for minizBee's isolated judge).

   A program of the BASE, compiled without a line of the PR. It runs as process 1 of a container without
   network and launches, one by one, the commands of a plan the host wrote. Each command (the harness
   linked to the miniz being judged) is a child process: its processor time and its maximum memory are read
   by wait4, that is, measured by the kernel, not declared by the measured code.

   What the child cannot do:
   - write on the container's standard output, which carries the measurements: its descriptor 1 is /dev/null,
     2 a pipe read by chrono (its end goes to the container's error output); this process declares itself not
     « dumpable » (prctl), so that /proc/1/fd and /proc/1/mem are closed to it;
   - launch other processes: the container is limited to two processes (--pids-limit 2);
   - forge a measurement line: each line carries a token read on standard input before the first
     fork, which the child never sees;
   - know in which mode it runs (ruche-0037): whatever the mode, the same arguments, a fixed environment,
     current folder « / », 0 = a pipe carrying its parameters (fixed size); chrono has neither argument nor file.

   Instruction count (valgrind at 1): the command is valgrind --tool=cachegrind, whose summary
   (« ==PID== I refs: N ») is the last line Valgrind writes on its own log. That log is NOT the child's error
   output, which the measured code shares and controls: chrono gives Valgrind a channel of its own, the writing
   end of a pipe of mode 0, on the highest descriptor the child may hold (its RLIMIT_NOFILE less one, never
   above /proc/sys/fs/nr_open), and inserts --log-fd=<that descriptor> and --trace-children=yes after the
   program's name. That descriptor lies in the range Valgrind reserves for itself at the top of the limit: the
   measured code cannot write on it, close it or put another file in its place (Valgrind refuses those calls).
   It can still reach the pipe, by a copy of the descriptor (dup, fcntl) or by opening it again through
   /proc/self/fd once it has given it back its permissions (chmod): calls the judge refuses by name
   (analysis.NEVER_ALLOWED), and what it writes there comes BEFORE the summary, which Valgrind writes last, once
   the program has ended (a pipe has no shutdown that would silence Valgrind's own copy, as a socket's would).
   What protects the count is that order, and this: a program the measured code executes in its own place (it
   would inherit the descriptor, and could write last) runs under Valgrind too (--trace-children=yes), which
   announces it on the log (« ==PID== Command: »); chrono counts those announcements over the whole log, not
   only the end it keeps, and takes a count only from a log that holds exactly one. It reads that channel apart
   from the error output and takes its last non-empty line, accepted only in Valgrind's exact form for the
   child's own process id (Valgrind runs in the forked process itself); if the code kills the process to prevent
   the summary, the signal is recorded and the host refuses the measurement. In mode 0 no such channel is opened.
   The file cachegrind.out is not read: the measured code could forge it.

   chrono's own setup of a command (its descriptors, the execve) that fails is said in the measurement
   (« setup »: the errno), on a pipe the execve closes, never by an exit status, which the command itself can
   give. chrono's own failure is its exit code 2 before any command has started, the judge's failure, never a
   refusal; once one has, it is 3, and the host takes it, as a later « setup », for the side measured (B: a
   refusal): a command runs as chrono's own user, and what it leaves changed in this process is its own doing.
   No errno is set apart as the machine's: chrono works under the container's limits, and what a command leaves
   (memory still charged to the container, a changed limit of this process) counts against them, so that ENOMEM,
   ENFILE and EAGAIN may each come from it.

   Usage: chrono; standard input gives the token (a line of 16 to 64 hexadecimal characters), a line
     « <timeout in seconds> <valgrind: 0 or 1> », then the plan: one command per line, fields separated by
     tabs: label (letters, digits, « _ » and « - »), parameters, program, arguments.
   Output: one JSON line per command, in the plan's order:
     {"token": "...", "label": "...", "code": 0, "signal": 0, "user_s": 0.0, "system_s": 0.0,
      "wall_s": 0.0, "maxrss_kb": 0, "setup": 0, "instructions": null}
   Exit code: 0 if the plan was read and all the commands launched (whatever their code); otherwise 2 before any
   command has started, 3 after. */

#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <sys/stat.h>
#include <sys/time.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

#define FIELDS_MAX 32
#define LINE_MAX_BYTES 4096
#define TAIL_MAX 65536
#define PARAMETERS 256 /* the child's parameters: a record of fixed size, whatever the mode */

static char *const ENVIRONMENT[] = {"HOME=/tmp", "LC_ALL=C", "PATH=/usr/bin:/bin", NULL}; /* the same for each child */
static volatile pid_t current_child = 0;
static int started = 0; /* a command has run: chrono's failure is then exit code 3 */

static void on_alarm(int received_signal)
{
    (void)received_signal;
    if (current_child > 0)
        kill(current_child, SIGKILL);
}

static void die(const char *message)
{
    fprintf(stderr, "chrono: %s\n", message);
    exit(started ? 3 : 2);
}

static double seconds(struct timeval t)
{
    return (double)t.tv_sec + (double)t.tv_usec * 1e-6;
}

static double now(void)
{
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return (double)t.tv_sec + (double)t.tv_nsec * 1e-9;
}

/* Last non-empty line of Valgrind's own log: exactly « ==PID== I refs: 1,234,567 » (Cachegrind's summary), PID the
   child's, one or more spaces where Valgrind puts them, the number in groups of three digits separated by commas
   (or none at all), nothing after it. Returns the number, or -1 if the last line is not that summary. */
static long long instructions_read(const char *text, size_t n, pid_t pid)
{
    size_t end = n, start;
    const char *p, *stop;
    char prefix[32];
    long long total = 0;
    int digits = 0, group = 0, commas = 0;
    while (end > 0 && (text[end - 1] == '\n' || text[end - 1] == '\r' || text[end - 1] == ' '))
        end--;
    start = end;
    while (start > 0 && text[start - 1] != '\n')
        start--;
    p = text + start, stop = text + end;
    snprintf(prefix, sizeof(prefix), "==%d== I", (int)pid);
    if ((size_t)(stop - p) < strlen(prefix) || strncmp(p, prefix, strlen(prefix)) != 0)
        return -1;
    p += strlen(prefix);
    if (p >= stop || *p != ' ')
        return -1;
    while (p < stop && *p == ' ')
        p++;
    if ((size_t)(stop - p) < 5 || strncmp(p, "refs:", 5) != 0)
        return -1;
    p += 5;
    if (p >= stop || *p != ' ')
        return -1;
    while (p < stop && *p == ' ')
        p++;
    for (; p < stop; p++)
    {
        if (*p == ',')
        {
            if (!digits || (commas ? group != 3 : group > 3))
                return -1;
            commas++, group = 0;
            continue;
        }
        if (*p < '0' || *p > '9' || total > 100000000000000000LL)
            return -1;
        total = total * 10 + (*p - '0');
        digits++, group++;
    }
    if (!digits || (commas && group != 3))
        return -1;
    return total;
}

/* Appends what was read to a tail that keeps the last TAIL_MAX bytes. */
static void keep_tail(char *tail, size_t *filled, const char *chunk, size_t got)
{
    if (got >= TAIL_MAX)
    {
        memcpy(tail, chunk + got - TAIL_MAX, TAIL_MAX);
        *filled = TAIL_MAX;
        return;
    }
    if (*filled + got > TAIL_MAX)
    {
        size_t keep = TAIL_MAX - got;
        memmove(tail, tail + *filled - keep, keep);
        *filled = keep;
    }
    memcpy(tail + *filled, chunk, got);
    *filled += got;
}

/* The descriptor Valgrind's own log is given in the child: the highest it may hold, in the range Valgrind keeps for
   itself at the top of the limit on open files (-1 where that limit is not one a descriptor can reach). */
static int log_descriptor(void)
{
    struct rlimit r;
    if (getrlimit(RLIMIT_NOFILE, &r) != 0 || r.rlim_cur == RLIM_INFINITY || r.rlim_cur < 64 || r.rlim_cur > (1u << 30))
        return -1;
    return (int)r.rlim_cur - 1;
}

/* The limit on open files, never above what the kernel lets a descriptor reach (/proc/sys/fs/nr_open): a daemon that gives
   containers more (LimitNOFILE=infinity) would leave the highest descriptor out of reach. Lowered here, for chrono and
   every child alike, whatever the mode (the container is normally given a fixed limit: container.py). */
static void fit_open_files(void)
{
    struct rlimit r;
    unsigned long most = 0;
    FILE *f = fopen("/proc/sys/fs/nr_open", "r");
    if (f)
    {
        if (fscanf(f, "%lu", &most) != 1)
            most = 0;
        fclose(f);
    }
    if (most > 0 && getrlimit(RLIMIT_NOFILE, &r) == 0 && (r.rlim_cur == RLIM_INFINITY || r.rlim_cur > most))
    {
        r.rlim_cur = most;
        if (r.rlim_max != RLIM_INFINITY && r.rlim_max < r.rlim_cur)
            r.rlim_cur = r.rlim_max;
        if (setrlimit(RLIMIT_NOFILE, &r) != 0)
            die("setrlimit(RLIMIT_NOFILE) failed");
    }
}

/* Counts, across the reads of a stream, the lines that begin with a prefix (Valgrind's « ==PID== Command: »). */
struct starts
{
    char prefix[48];
    size_t length, matched;
    int live;
    long count;
};

static void count_starts(struct starts *s, const char *p, size_t n)
{
    size_t i;
    for (i = 0; i < n; i++)
    {
        if (p[i] == '\n')
        {
            s->matched = 0, s->live = 1;
            continue;
        }
        if (!s->live)
            continue;
        if (p[i] != s->prefix[s->matched])
            s->live = 0;
        else if (++s->matched == s->length)
            s->count++, s->live = 0;
    }
}

static int valid_label(const char *e)
{
    if (!*e || strlen(e) > 64)
        return 0;
    for (; *e; e++)
        if (!((*e >= 'a' && *e <= 'z') || (*e >= 'A' && *e <= 'Z') || (*e >= '0' && *e <= '9') || *e == '_' || *e == '-'))
            return 0;
    return 1;
}

int main(int argc, char **argv)
{
    char token[80], line[LINE_MAX_BYTES];
    unsigned timeout = 0;
    int valgrind = 0;
    static char tail[TAIL_MAX + 1], log_tail[TAIL_MAX + 1];
    char (*lines)[LINE_MAX_BYTES] = NULL, log_option[32], trace_option[] = "--trace-children=yes";
    size_t count = 0, capacity = 0, i, n;
    int null_fd, log_fd = -1;
    struct sigaction action;

    umask(0); /* inherited by the child: the host must be able to erase what it writes (another user) */
    /* First: nobody (same uid) opens /proc/<this process>/fd or /mem any more. */
    if (prctl(PR_SET_DUMPABLE, 0, 0, 0, 0) != 0)
        die("prctl(PR_SET_DUMPABLE) failed");

    (void)argv;
    if (argc != 1 || chdir("/") != 0)
        die("usage: chrono, without argument (token, options and plan on standard input)");

    if (!fgets(token, sizeof(token), stdin))
        die("token missing on standard input");
    token[strcspn(token, "\r\n")] = 0;
    n = strlen(token);
    if (n < 16 || n > 64 || strspn(token, "0123456789abcdef") != n)
        die("invalid token");
    if (!fgets(line, sizeof(line), stdin) || sscanf(line, "%u %d", &timeout, &valgrind) != 2)
        die("options missing (timeout, valgrind)");
    fit_open_files();
    if (valgrind)
    {
        log_fd = log_descriptor();
        if (log_fd < 0)
            die("no descriptor for Valgrind's own log (limit on open files)");
        snprintf(log_option, sizeof(log_option), "--log-fd=%d", log_fd);
    }

    while (fgets(line, sizeof(line), stdin))
    {
        line[strcspn(line, "\r\n")] = 0;
        if (!line[0])
            continue;
        if (count == capacity)
        {
            capacity = capacity ? 2 * capacity : 16;
            lines = realloc(lines, capacity * sizeof(*lines));
            if (!lines)
                die("out of memory");
        }
        memcpy(lines[count++], line, LINE_MAX_BYTES);
    }

    null_fd = open("/dev/null", O_RDWR | O_CLOEXEC);
    if (null_fd < 0)
        die("/dev/null not found");
    /* Standard input (the pipe that carried the token) closes here: the child does not inherit it. */
    if (dup2(null_fd, 0) < 0)
        die("dup2 failed");

    memset(&action, 0, sizeof(action));
    action.sa_handler = on_alarm;
    sigaction(SIGALRM, &action, NULL);

    for (i = 0; i < count; i++)
    {
        char *fields[FIELDS_MAX + 1], *arguments[FIELDS_MAX + 3], *saved = NULL, *piece, parameters[PARAMETERS];
        int nfields = 0, wait_status = 0, err_pipe[2] = {-1, -1}, in_pipe[2] = {-1, -1}, log_pair[2] = {-1, -1}, setup_pipe[2] = {-1, -1},
            setup = 0, k, a;
        struct starts commands;
        size_t filled = 0, log_filled = 0;
        long long instructions = -1;
        struct rusage ru;
        double start, end;
        pid_t pid;

        for (piece = strtok_r(lines[i], "\t", &saved); piece && nfields < FIELDS_MAX;
             piece = strtok_r(NULL, "\t", &saved))
            fields[nfields++] = piece;
        fields[nfields] = NULL;
        if (nfields < 3 || !valid_label(fields[0]))
            die("invalid plan line");
        /* The child's arguments: the program and its own; under Valgrind, right after its name, its log's descriptor and the
           tracing of any program the measured code would execute in its place (each then announces itself on that log). */
        for (k = 2, a = 0; k < nfields; k++)
        {
            arguments[a++] = fields[k];
            if (k == 2 && valgrind)
                arguments[a++] = log_option, arguments[a++] = trace_option;
        }
        arguments[a] = NULL;

        /* The parameters (the mode included): PARAMETERS bytes, the line padded with spaces and ended by a line
           feed, in a pipe the child reads, then closes. */
        n = strlen(fields[1]);
        if (n >= PARAMETERS)
            die("parameters too long");
        memset(parameters, ' ', PARAMETERS - 1);
        memcpy(parameters, fields[1], n);
        parameters[PARAMETERS - 1] = '\n';
        if (pipe2(err_pipe, O_CLOEXEC) != 0 || pipe2(in_pipe, O_CLOEXEC) != 0 || write(in_pipe[1], parameters, PARAMETERS) != PARAMETERS
            || close(in_pipe[1]) != 0 || pipe2(setup_pipe, O_CLOEXEC) != 0 || (valgrind && (pipe2(log_pair, O_CLOEXEC) != 0 || fchmod(log_pair[1], 0) != 0)))
            die("pipes failed");
        fflush(stdout);
        start = now();
        pid = fork();
        if (pid < 0)
            die("fork failed");
        if (pid == 0)
        {
            /* Its own setup, before the command runs: a failure is said on setup_pipe (closed by a successful execve), never
               by an exit status, which the command itself could give. */
            int failure;
            if (dup2(in_pipe[0], 0) < 0 || dup2(null_fd, 1) < 0 || dup2(err_pipe[1], 2) < 0
                || (valgrind && dup2(log_pair[1], log_fd) < 0)) /* (dup2's copy keeps no close-on-exec flag) */
            {
                failure = errno ? errno : 1;
                if (write(setup_pipe[1], &failure, sizeof(failure)) < 0)
                    _exit(126);
                _exit(126);
            }
            execve(arguments[0], arguments, ENVIRONMENT);
            failure = errno ? errno : 1;
            if (write(setup_pipe[1], &failure, sizeof(failure)) < 0)
                _exit(127);
            _exit(127);
        }
        current_child = pid;
        close(in_pipe[0]);
        close(setup_pipe[1]);
        for (;;)
        {
            ssize_t got = read(setup_pipe[0], &setup, sizeof(setup));
            if (got < 0 && errno == EINTR)
                continue;
            if (got != (ssize_t)sizeof(setup))
                setup = 0; /* (end of file: the command is running) */
            break;
        }
        if (!setup)
            started = 1;
        close(setup_pipe[0]);
        memset(&commands, 0, sizeof(commands));
        snprintf(commands.prefix, sizeof(commands.prefix), "==%d== Command: ", (int)pid);
        commands.length = strlen(commands.prefix), commands.live = 1;
        if (timeout)
            alarm(timeout);
        {
            /* Reads everything the child writes on its error output and, under Valgrind, on Valgrind's own log, to the
               end of both; keeps only the end of each. */
            char chunk[8192];
            struct pollfd watched[2];
            int open_ones = valgrind ? 2 : 1;
            close(err_pipe[1]);
            if (valgrind)
                close(log_pair[1]);
            watched[0].fd = err_pipe[0], watched[0].events = POLLIN;
            watched[1].fd = valgrind ? log_pair[0] : -1, watched[1].events = POLLIN;
            while (open_ones > 0)
            {
                if (poll(watched, 2, -1) < 0)
                {
                    if (errno == EINTR)
                        continue;
                    die("poll failed");
                }
                for (k = 0; k < 2; k++)
                {
                    ssize_t got;
                    if (watched[k].fd < 0 || !(watched[k].revents & (POLLIN | POLLHUP | POLLERR)))
                        continue;
                    got = read(watched[k].fd, chunk, sizeof(chunk));
                    if (got < 0 && errno == EINTR)
                        continue;
                    if (got <= 0)
                    {
                        close(watched[k].fd);
                        watched[k].fd = -1;
                        open_ones--;
                        continue;
                    }
                    if (k == 0)
                        keep_tail(tail, &filled, chunk, (size_t)got);
                    else
                    {
                        keep_tail(log_tail, &log_filled, chunk, (size_t)got);
                        count_starts(&commands, chunk, (size_t)got);
                    }
                }
            }
            tail[filled] = 0;
            log_tail[log_filled] = 0;
            if (valgrind && commands.count == 1) /* (one program alone, counted: none executed in its place) */
                instructions = instructions_read(log_tail, log_filled, pid);
            fwrite(tail, 1, filled, stderr); /* the child's log, for the host */
            fwrite(log_tail, 1, log_filled, stderr); /* then Valgrind's */
        }
        while (wait4(pid, &wait_status, 0, &ru) < 0)
            if (errno != EINTR)
                die("wait4 failed");
        alarm(0);
        current_child = 0;
        end = now();

        printf("{\"token\": \"%s\", \"label\": \"%s\", \"code\": %d, \"signal\": %d, \"user_s\": %.6f, "
               "\"system_s\": %.6f, \"wall_s\": %.6f, \"maxrss_kb\": %ld, \"setup\": %d, \"instructions\": ",
               token, fields[0], WIFEXITED(wait_status) ? WEXITSTATUS(wait_status) : -1,
               WIFSIGNALED(wait_status) ? WTERMSIG(wait_status) : 0, seconds(ru.ru_utime), seconds(ru.ru_stime),
               end - start, ru.ru_maxrss, setup);
        if (instructions >= 0)
            printf("%lld}\n", instructions);
        else
            printf("null}\n");
        fflush(stdout);
    }
    free(lines);
    return 0;
}
