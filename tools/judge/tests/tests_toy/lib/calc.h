/* The tests kind's toy library: integer expressions (docs/tests-judge.md). */
#ifndef CALC_H
#define CALC_H

#include <stddef.h>

enum calc_status { CALC_OK = 0, CALC_SYNTAX = 1, CALC_DIVIDE = 2, CALC_OVERFLOW = 3, CALC_DEPTH = 4 };

/* Evaluates the expression text[0..size) (+ - * / %, parentheses, unary minus, decimal numbers, spaces) in 32-bit
   signed integers. Returns a calc_status; on CALC_OK, *value holds the result. */
int calc_eval(const char *text, size_t size, long *value);

/* The status's name, for the driver. */
const char *calc_name(int status);

#endif
