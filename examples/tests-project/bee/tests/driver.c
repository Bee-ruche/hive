/* The project's protected driver (docs/tests-judge.md): a case's input on standard input, the library's answer on
   standard output, a status from 0 to 63. REPLACE the call to calc_eval and the printing with your library's: an
   answer must depend on the input alone (no time, address or random number). */
#include <stdio.h>
#include <stdlib.h>
#include "calc.h"

int main(void)
{
    static char text[4096];
    size_t size = fread(text, 1, sizeof text, stdin);
    long value = 0;
    int status;
    if (!feof(stdin)) {
        printf("input too long\n");
        return 0;
    }
    status = calc_eval(text, size, &value);
    if (status == CALC_OK)
        printf("%ld\n", value);
    else
        printf("error: %s\n", calc_name(status));
    return 0;
}
