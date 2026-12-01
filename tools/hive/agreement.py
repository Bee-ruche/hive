"""The judge by agreement's pure core (docs/agreement-judge.md), with no input or output of its own, and wired to
nothing yet: no project can use it. Each function takes data and returns data, so that the same lines give the same
record on every machine; weights and scores are exact fractions, so that the order of the lines changes nothing.

- check_answer: an answer's form against its unit (section 1), returned in its one canonical form: fields from a
  schema, each an identifier from a pinned table, a word from a list, a whole number within bounds, or exact quotes of
  the unit's text as byte ranges (touching ranges merged); NOTHING, « nothing here », is a value of every field.
- seal, opens: the seal a member pushes within its deal, and the opening that must match it (section 2).
- settle_field, settle_unit: a field settles when at least `agree` independent members of some weight opened the same
  value and its weight exceeds all the weight against it by `margin`; a tie between two values waits for a member dealt
  after an opening; a field that does not settle is disputed once `k_most` independent members opened or the unit
  closed (section 3).
- commitment, gold_hit, gold_score: a unit's commitment, and an account's balanced accuracy on revealed gold units,
  over both kinds of true answer (sections 5 and 6).
- chance_to_pass, least_gold_units: the chance that guessing passes the gold route on a mix of gold units, and the
  fewest gold units (half of each kind) from which every larger even number keeps that chance at most a bound.
"""

import hashlib
import json
import math
from fractions import Fraction

NOTHING = "nothing"  # « nothing here »: a value of every field, opened and settled as any other
SALT_BYTES = 32
FIELD_KINDS = ("table", "word", "number", "quotes")
QUOTES_MOST = 16  # the most byte ranges one field may quote
NUMBER_MOST = 2 ** 53  # the largest magnitude of a number field: whole numbers only, exact everywhere
KINDS = ("value", "nothing")  # the kinds of true answer a gold mix must hold both of


class FormError(ValueError):
    """An answer whose form its unit refuses (check_answer)."""


def canonical(answer):
    """An answer's canonical bytes: its fields in sorted order, compact JSON, every character outside ASCII escaped, no
    NaN or infinity, so that a seal and a commitment never fail on formatting alone. Answers are compared only once
    check_answer has given their canonical form (whole numbers, merged quotes)."""
    return json.dumps(answer, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False).encode("ascii")


def check_schema(schema, tables):
    """The schema, or ValueError: each field of a known kind, a table that exists, and no table, word list or bound
    that makes NOTHING ambiguous."""
    for field, rule in schema.items():
        kind = rule.get("kind")
        if kind not in FIELD_KINDS:
            raise ValueError(f"{field}: a field of no kind the judge knows")
        if kind == "table" and (rule.get("table") not in tables or NOTHING in tables[rule["table"]]):
            raise ValueError(f"{field}: a table that does not exist, or holds the word {NOTHING!r}")
        if kind == "word" and (not rule.get("words") or NOTHING in rule["words"]):
            raise ValueError(f"{field}: no words, or the word {NOTHING!r} among them")
    return schema


def check_answer(answer, schema, tables, text):
    """The answer in its canonical form if its form is one its unit takes, or FormError. `schema`: {field: {"kind": one of
    FIELD_KINDS, and "table" (a name of `tables`), "words" (a list), "least"/"most" (whole numbers) as the kind needs}};
    `tables`: {name: set of identifiers}, each pinned by its hash elsewhere; `text`: the unit's bytes. Every field of
    the schema is answered, and no other; a value is NOTHING or one of its kind's: a number is a whole number (2.0 is
    written 2, -0.0 is 0) within its bounds and ±2**53; quotes are byte ranges [start, end) of the text, in order, not
    overlapping, none empty, touching ones merged into one. A quote must exist in the text; that it supports the answer
    is what agreement judges. Two members quoting the same passage in other ranges give other values."""
    check_schema(schema, tables)
    if not isinstance(answer, dict) or set(answer) != set(schema):
        raise FormError("the answer's fields are not the unit's")
    out = {}
    for field, rule in schema.items():
        value = answer[field]
        if value == NOTHING and isinstance(value, str):
            out[field] = NOTHING
            continue
        kind = rule["kind"]
        if kind == "table":
            if not (isinstance(value, str) and value in tables[rule["table"]]):
                raise FormError(f"{field}: not an identifier of the table {rule['table']}")
            out[field] = value
        elif kind == "word":
            if not (isinstance(value, str) and value in rule["words"]):
                raise FormError(f"{field}: not one of the field's words")
            out[field] = value
        elif kind == "number":
            if type(value) is float and math.isfinite(value) and value.is_integer() and abs(value) <= NUMBER_MOST:
                value = int(value)
            if type(value) is not int or abs(value) > NUMBER_MOST \
                    or not rule.get("least", -NUMBER_MOST) <= value <= rule.get("most", NUMBER_MOST):
                raise FormError(f"{field}: not a whole number within the field's bounds")
            out[field] = value
        else:  # quotes
            if not (isinstance(value, list) and 0 < len(value) <= QUOTES_MOST):
                raise FormError(f"{field}: quotes are 1 to {QUOTES_MOST} byte ranges")
            merged, end_before = [], 0
            for span in value:
                if not (isinstance(span, list) and len(span) == 2 and all(type(n) is int for n in span)
                        and end_before <= span[0] < span[1] <= len(text)):
                    raise FormError(f"{field}: a quote that is no range of the text, in order and not empty")
                if merged and merged[-1][1] == span[0]:
                    merged[-1] = [merged[-1][0], span[1]]
                else:
                    merged.append(list(span))
                end_before = span[1]
            out[field] = merged
    return out


def _fixed(unit_hash, member_account, salt):
    if not (isinstance(unit_hash, bytes) and len(unit_hash) == 32):
        raise ValueError("a unit's hash is 32 bytes")
    if not (type(member_account) is int and 0 < member_account < 2 ** 63):
        raise ValueError("a member's account is a positive whole number")
    if not (isinstance(salt, bytes) and len(salt) == SALT_BYTES):
        raise ValueError(f"a salt is {SALT_BYTES} bytes")
    return unit_hash + member_account.to_bytes(8, "big") + salt


def seal(unit_hash, member_account, salt, answer):
    """The seal of an answer (section 2): sha256 of the tag b"seal\\0", the unit's hash, the member's account (8 bytes),
    the salt (32 bytes) and the answer's canonical bytes, in that fixed order, the only part of variable length last.
    Bound to its member and its unit: another account or unit gives another seal. The answer is form-checked first
    (check_answer), by the worker and by the hive."""
    return hashlib.sha256(b"seal\0" + _fixed(unit_hash, member_account, salt) + canonical(answer)).hexdigest()


def opens(sealed, unit_hash, member_account, salt, answer):
    """True if an opening (the salt and the answer, pushed after the closing) matches the seal its member pushed for that
    unit; the hive recomputes it from the opener's own account and the unit's hash, never from what the opening says."""
    try:
        return isinstance(sealed, str) and seal(unit_hash, member_account, salt, answer) == sealed
    except (ValueError, TypeError):
        return False


def _weight(weights, member):
    w = weights.get(member, 0)
    if isinstance(w, bool) or not isinstance(w, (int, float, Fraction)) or (isinstance(w, float) and not math.isfinite(w)) or w < 0:
        raise ValueError(f"a weight is a number of zero or more ({member!r})")
    return Fraction(w)


def settle_field(openings, weights, agree, margin, k_most, closed=False):
    """One field's outcome from its openings: [(member, value, independent)], each member once (the caller keeps a
    member's first opening read and drops any later one), values in check_answer's form; `weights` {member: weight of
    zero or more}: an account with none, or with zero (one not yet established), weighs nothing and counts toward no
    agreement. A value settles when at least `agree` independent members of some weight opened it and its weight
    exceeds all the weight against it, every other member's who opened another value, by more than `margin`. A tie
    between exactly two values, each of some weight and with `agree` such members, is broken by members dealt after an
    opening (not independent), when their weight for one exceeds theirs for the other by more than `margin`; they count
    toward nothing else. Returns ("settled", value); ("tied", None) while such a tie waits for a late member (the caller
    passes `closed` at the opening deadline, after which a tie no late member broke is disputed);
    ("disputed", None) once `k_most` independent members opened, or the unit `closed`, and none settled; ("open", None)."""
    members = [m for m, _, _ in openings]
    if len(members) != len(set(members)):
        raise ValueError("a member opened a field twice")
    if isinstance(margin, bool) or not isinstance(margin, (int, float, Fraction)) or (isinstance(margin, float) and not math.isfinite(margin)) or margin < 0:
        raise ValueError("a margin is a number of zero or more")
    tally = {}
    for member, value, independent in openings:
        weight = _weight(weights, member)
        entry = tally.setdefault(canonical(value), {"value": value, "votes": 0, "weight": Fraction(0), "late": Fraction(0)})
        if independent:
            entry["weight"] += weight
            entry["votes"] += weight > 0
        else:
            entry["late"] += weight
    total = sum((e["weight"] for e in tally.values()), Fraction(0))
    for key in sorted(tally):
        entry = tally[key]
        if entry["votes"] >= agree and entry["weight"] - (total - entry["weight"]) > margin:
            return "settled", entry["value"]
    leaders = sorted(tally.values(), key=lambda e: e["weight"], reverse=True)
    tie = len(leaders) >= 2 and leaders[0]["weight"] > 0 and leaders[0]["weight"] == leaders[1]["weight"] \
        and leaders[0]["weight"] + leaders[1]["weight"] == total and all(e["votes"] >= agree for e in leaders[:2])
    if tie:
        first, second = sorted(leaders[:2], key=lambda e: e["late"], reverse=True)
        if first["late"] - second["late"] > margin:
            return "settled", first["value"]
        if not closed:
            return "tied", None
    independents = sum(1 for _, _, independent in openings if independent)
    return ("disputed", None) if closed or independents >= k_most else ("open", None)


def settle_unit(openings, schema, weights, agree, margin, k_most, closed=False):
    """A unit's outcome, field by field over the schema's fields: `openings` [(member, answer, independent)], each answer
    in check_answer's form for that schema. {field: (outcome, value)}."""
    for _, answer, _ in openings:
        if not isinstance(answer, dict) or set(answer) != set(schema):
            raise ValueError("an opening whose fields are not the unit's")
    return {field: settle_field([(m, answer[field], ind) for m, answer, ind in openings], weights, agree, margin, k_most,
                                closed) for field in sorted(schema)}


def commitment(unit_hash, salt, answer):
    """A gold unit's commitment (section 5): sha256 of the tag b"gold\\0", the unit's hash, the architect's secret salt
    (32 bytes) and the answer's canonical bytes. A unit that is not gold carries a hash of random bytes instead, which
    nobody can tell apart before the reveal."""
    if not (isinstance(unit_hash, bytes) and len(unit_hash) == 32 and isinstance(salt, bytes) and len(salt) == SALT_BYTES):
        raise ValueError("a unit's hash and a salt are 32 bytes each")
    return hashlib.sha256(b"gold\0" + unit_hash + salt + canonical(answer)).hexdigest()


def gold_hit(answer, truth):
    """True if an opened answer is right on a gold unit: every field right. A seal left unopened (answer None), or any
    answer that is not a dict of the same fields, scores as wrong."""
    try:
        return isinstance(answer, dict) and set(answer) == set(truth) and all(canonical(answer[f]) == canonical(truth[f]) for f in truth)
    except (TypeError, ValueError):  # a value that has no canonical form (NaN, a set…) is no right answer
        return False


def answer_kind(truth):
    """The kind of a gold unit's true answer, for the balanced score: « nothing » when every field is NOTHING, « value »
    when at least one field holds a value. A truth with no field is an error."""
    if not isinstance(truth, dict) or not truth:
        raise ValueError("a gold unit's truth has its fields")
    return "nothing" if all(v == NOTHING for v in truth.values()) else "value"


def gold_score(results):
    """An account's balanced accuracy on revealed gold units, exact: `results` [(answer or None, truth)]. The mean over
    both kinds of true answer (KINDS) of the share of units of that kind it answered right; a kind the results do not
    hold counts as 0, so that a gold mix of one kind alone admits nobody, and neither always abstaining nor always
    giving a value passes. (score as a Fraction, units)."""
    by_kind = {kind: [0, 0] for kind in KINDS}
    for answer, truth in results:
        hits = by_kind[answer_kind(truth)]
        hits[0] += gold_hit(answer, truth)
        hits[1] += 1
    score = sum((Fraction(h, n) if n else Fraction(0) for h, n in by_kind.values()), Fraction(0)) / len(KINDS)
    return score, sum(n for _, n in by_kind.values())


def _tail(guess, units):
    """[P(hits == k)] for k in 0..units, each unit right with probability `guess`, exactly."""
    g = Fraction(guess)
    return [math.comb(units, k) * g ** k * (1 - g) ** (units - k) for k in range(units + 1)]


def chance_to_pass(guess, value_units, nothing_units, least):
    """The exact chance that an account right on each gold unit with probability `guess`, independently, reaches a
    balanced score (gold_score) of at least `least` on a mix of `value_units` and `nothing_units`: the two kinds'
    binomials taken together. A kind with no unit scores 0, as gold_score has it."""
    if not (0 <= Fraction(guess) <= 1 and 0 <= Fraction(least) <= 1 and value_units >= 0 and nothing_units >= 0):
        raise ValueError("a chance and a share are within 0 and 1, units zero or more")
    least = Fraction(least)
    rows = [_tail(guess, n) if n else [Fraction(1)] for n in (value_units, nothing_units)]
    chance = Fraction(0)
    for h1, p1 in enumerate(rows[0]):
        for h2, p2 in enumerate(rows[1]):
            s1 = Fraction(h1, value_units) if value_units else Fraction(0)
            s2 = Fraction(h2, nothing_units) if nothing_units else Fraction(0)
            if (s1 + s2) / 2 >= least:
                chance += p1 * p2
    return chance


def least_gold_units(guess, least, bound=Fraction(1, 1000), most=200):
    """The fewest gold units, half of each kind, from which every larger even number up to `most` keeps the chance that
    guessing passes (chance_to_pass) at most `bound`; None if `most` units do not. (The chance is not monotone in the
    number of units, so the first number that passes is not enough.)"""
    passing = None
    for units in range(most - most % 2, 0, -2):
        if chance_to_pass(guess, units // 2, units // 2, least) <= Fraction(bound):
            passing = units
        else:
            break
    return passing
