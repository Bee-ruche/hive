/* The example's library, integer expressions: REPLACE lib/ with yours (and name its files in bee/tests/project.json,
   bee/check.sh and hive/tasks.jsonl). A recursive descent over
   expr := term (('+' | '-') term)*, term := factor (('*' | '/' | '%') factor)*, factor := '-' factor | '(' expr ')' | number. */
#include "calc.h"

#define CALC_MAX 2147483647L
#define CALC_MIN (-2147483647L - 1)
#define CALC_DEPTH_MOST 32

struct reader {
    const char *text;
    size_t size, at;
    int depth;
};

static void skip_spaces(struct reader *r)
{
    while (r->at < r->size && (r->text[r->at] == ' ' || r->text[r->at] == '\t'))
        r->at++;
}

static int peek(struct reader *r)
{
    skip_spaces(r);
    if (r->at >= r->size)
        return -1;
    return (unsigned char)r->text[r->at];
}

static int fits(long value)
{
    return value >= CALC_MIN && value <= CALC_MAX;
}

static int number(struct reader *r, long *value)
{
    long n = 0;
    size_t start = r->at;
    while (r->at < r->size && r->text[r->at] >= '0' && r->text[r->at] <= '9') {
        n = n * 10 + (r->text[r->at] - '0');
        if (n > CALC_MAX + 1L)
            return CALC_OVERFLOW;
        r->at++;
    }
    if (r->at == start)
        return CALC_SYNTAX;
    *value = n;
    return CALC_OK;
}

static int expr(struct reader *r, long *value);

static int factor(struct reader *r, long *value)
{
    int c = peek(r), status;
    if (c == '-') {
        r->at++;
        if (++r->depth > CALC_DEPTH_MOST)
            return CALC_DEPTH;
        status = factor(r, value);
        r->depth--;
        if (status != CALC_OK)
            return status;
        *value = -*value;
        return fits(*value) ? CALC_OK : CALC_OVERFLOW;
    }
    if (c == '(') {
        r->at++;
        if (++r->depth > CALC_DEPTH_MOST)
            return CALC_DEPTH;
        status = expr(r, value);
        r->depth--;
        if (status != CALC_OK)
            return status;
        if (peek(r) != ')')
            return CALC_SYNTAX;
        r->at++;
        return CALC_OK;
    }
    if (c >= '0' && c <= '9') {
        status = number(r, value);
        if (status == CALC_OK && *value > CALC_MAX)
            return CALC_OVERFLOW;
        return status;
    }
    return CALC_SYNTAX;
}

static int term(struct reader *r, long *value)
{
    long right;
    int status = factor(r, value), c;
    while (status == CALC_OK && ((c = peek(r)) == '*' || c == '/' || c == '%')) {
        r->at++;
        status = factor(r, &right);
        if (status != CALC_OK)
            break;
        if (c == '*') {
            *value = *value * right;
        } else if (right == 0) {
            return CALC_DIVIDE;
        } else if (c == '/') {
            if (*value == CALC_MIN && right == -1)
                return CALC_OVERFLOW;
            *value = *value / right;
        } else {
            *value = *value % right;
        }
        if (!fits(*value))
            return CALC_OVERFLOW;
    }
    return status;
}

static int expr(struct reader *r, long *value)
{
    long right;
    int status = term(r, value), c;
    while (status == CALC_OK && ((c = peek(r)) == '+' || c == '-')) {
        r->at++;
        status = term(r, &right);
        if (status != CALC_OK)
            break;
        *value = c == '+' ? *value + right : *value - right;
        if (!fits(*value))
            return CALC_OVERFLOW;
    }
    return status;
}

int calc_eval(const char *text, size_t size, long *value)
{
    struct reader r;
    int status;
    r.text = text;
    r.size = size;
    r.at = 0;
    r.depth = 0;
    status = expr(&r, value);
    if (status == CALC_OK && peek(&r) != -1)
        return CALC_SYNTAX;
    return status;
}

const char *calc_name(int status)
{
    switch (status) {
    case CALC_OK:
        return "ok";
    case CALC_SYNTAX:
        return "syntax";
    case CALC_DIVIDE:
        return "division by zero";
    case CALC_OVERFLOW:
        return "overflow";
    case CALC_DEPTH:
        return "too deep";
    }
    return "unknown";
}
