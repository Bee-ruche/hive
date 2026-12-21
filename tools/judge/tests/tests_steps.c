/* The tests kind's step budget (docs/tests-judge.md, "Exactness"): the library's objects are compiled with
   -fsanitize-coverage=trace-pc, so that the compiler calls this function at the start of every basic block of the
   library's code. A run that passes BEE_STEPS blocks writes its mark on descriptor 3, which the kind's runner
   (tests_run.c) holds, and ends at once: the runner then says "steps", whatever the exit status. The same binary on
   the same input passes the budget, or not, on any machine and at any load. The registry's file, linked into every
   binary the kind builds; never the project's, never a candidate's. */
#include <unistd.h>

#ifndef BEE_STEPS
#error "BEE_STEPS: the step budget, given by the judge"
#endif

static unsigned long long bee_steps;

void __sanitizer_cov_trace_pc(void)
{
    if (++bee_steps > (unsigned long long)BEE_STEPS) {
        static const char mark = 'S';
        (void)!write(3, &mark, 1);
        _exit(99);
    }
}
