"""The judge by agreement's pure core (docs/agreement-judge.md), with no input or output of its own, and wired to
nothing yet: no project can use it. Each function takes data and returns data, so that the same lines give the same
record on every machine.

- check_answer: an answer's form against its unit (section 1): fields from a schema, each an identifier from a pinned
  table, a word from a list, a number within bounds, or exact quotes of the unit's text as byte ranges; NOTHING, « nothing
  here », is a value of every field.
- seal, opens: the seal a member pushes within its deal, and the opening that must match it (section 2).
- settle_field, settle_unit: a field settles when at least `agree` independent members opened the same value and its
  weight exceeds all the weight against it by `margin`; a field that does not settle among `k_most` members is
  disputed (section 3).
- commitment, gold_hit, gold_score: a unit's commitment, and an account's balanced accuracy on revealed gold units
  (sections 5 and 6).
- chance_to_pass, least_gold_units: the chance that guessing passes the gold route, and the fewest gold units that keep
  it at most a bound (section 6).
"""

import hashlib
import json
import math

NOTHING = "nothing"  # « nothing here »: a value of every field, opened and settled as any other
SALT_BYTES = 32
FIELD_KINDS = ("table", "word", "number", "quotes")
QUOTES_MOST = 16  # the most byte ranges one field may quote


class FormError(ValueError):
    """An answer whose form its unit refuses (check_answer)."""


def canonical(answer):
    """An answer's canonical bytes: its fields in sorted order, compact JSON, every character outside ASCII escaped, so
    that a seal and a commitment never fail on formatting alone."""
    return json.dumps(answer, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")


def check_answer(answer, schema, tables, text):
    """The answer if its form is one its unit takes, or FormError. `schema`: {field: {"kind": one of FIELD_KINDS, and
    "table" (a name of `tables`), "words" (a list), "least"/"most" (numbers) as the kind needs}}; `tables`: {name: set
    of identifiers}, each pinned by its hash elsewhere; `text`: the unit's bytes. Every field of the schema is answered,
    and no other; a value is NOTHING or one of its kind's; quotes are byte ranges [start, end) of the text, in order,
    not overlapping, none empty. A quote must exist in the text; that it supports the answer is what agreement judges."""
    if not isinstance(answer, dict) or set(answer) != set(schema):
        raise FormError("the answer's fields are not the unit's")
    for field, rule in schema.items():
        value = answer[field]
        if value == NOTHING:
            continue
        kind = rule.get("kind")
        if kind == "table":
            if not (isinstance(value, str) and value in tables.get(rule.get("table"), ())):
                raise FormError(f"{field}: not an identifier of the table {rule.get('table')}")
        elif kind == "word":
            if not (isinstance(value, str) and value in rule.get("words", ())):
                raise FormError(f"{field}: not one of the field's words")
        elif kind == "number":
            if type(value) not in (int, float) or not math.isfinite(value) or not rule.get("least", -math.inf) <= value <= rule.get("most", math.inf):
                raise FormError(f"{field}: not a number within the field's bounds")
        elif kind == "quotes":
            if not (isinstance(value, list) and 0 < len(value) <= QUOTES_MOST):
                raise FormError(f"{field}: quotes are 1 to {QUOTES_MOST} byte ranges")
            end_before = 0
            for span in value:
                if not (isinstance(span, list) and len(span) == 2 and all(type(n) is int for n in span)
                        and end_before <= span[0] < span[1] <= len(text)):
                    raise FormError(f"{field}: a quote that is no range of the text, in order and not empty")
                end_before = span[1]
        else:
            raise FormError(f"{field}: a field of no kind the judge knows")
    return answer


def _fixed(unit_hash, member_account, salt):
    if not (isinstance(unit_hash, bytes) and len(unit_hash) == 32):
        raise ValueError("a unit's hash is 32 bytes")
    if not (type(member_account) is int and 0 < member_account < 2 ** 63):
        raise ValueError("a member's account is a positive whole number")
    if not (isinstance(salt, bytes) and len(salt) == SALT_BYTES):
        raise ValueError(f"a salt is {SALT_BYTES} bytes")
    return unit_hash + member_account.to_bytes(8, "big") + salt


def seal(unit_hash, member_account, salt, answer):
    """The seal of an answer (section 2): sha256 of the unit's hash, the member's account (8 bytes), the salt (32 bytes)
    and the answer's canonical bytes, in that fixed order, the only part of variable length last. Bound to its member
    and its unit: another account or unit gives another seal."""
    return hashlib.sha256(_fixed(unit_hash, member_account, salt) + canonical(answer)).hexdigest()


def opens(sealed, unit_hash, member_account, salt, answer):
    """True if an opening (the salt and the answer, pushed after the closing) matches the seal its member pushed for that
    unit; the hive recomputes it from the opener's own account and the unit's hash, never from what the opening says."""
    try:
        return isinstance(sealed, str) and seal(unit_hash, member_account, salt, answer) == sealed
    except (ValueError, TypeError):
        return False


def settle_field(openings, weights, agree, margin, k_most):
    """One field's outcome from its openings: [(member, value, independent)], each member once, `weights` {member:
    weight} (an account with none weighs nothing). A value settles when at least `agree` independent members opened it
    and its weight, the independent members' who opened it, exceeds all the weight against it, every other member's who
    opened another value, by more than `margin`. A member dealt the unit after an opening (not independent) counts only
    to break a tie between two values, never toward `agree`, and never makes an agreement by itself. Returns ("settled",
    value), ("disputed", None) once `k_most` members opened and none settled, or ("open", None)."""
    members = [m for m, _, _ in openings]
    if len(members) != len(set(members)):
        raise ValueError("a member opened a field twice")
    tally = {}
    for member, value, independent in openings:
        key = canonical(value)
        entry = tally.setdefault(key, {"value": value, "votes": 0, "weight": 0.0, "late": 0.0})
        if independent:
            entry["votes"] += 1
            entry["weight"] += weights.get(member, 0.0)
        else:
            entry["late"] += weights.get(member, 0.0)
    total = sum(e["weight"] for e in tally.values())
    ranked = sorted(tally.values(), key=lambda e: (-e["weight"], canonical(e["value"])))
    for entry in ranked:
        against = total - entry["weight"]
        if entry["votes"] >= agree and entry["weight"] - against > margin:
            return "settled", entry["value"]
    tied = [e for e in ranked if e["weight"] == ranked[0]["weight"]]
    if len(tied) == 2 and all(e["votes"] >= agree for e in tied) and ranked[0]["weight"] * 2 == total:
        first, second = sorted(tied, key=lambda e: -e["late"])
        if first["late"] - second["late"] > margin:
            return "settled", first["value"]  # a tie between two values alone, broken by members dealt after an opening
    return ("disputed", None) if len(openings) >= k_most else ("open", None)


def settle_unit(openings, weights, agree, margin, k_most):
    """A unit's outcome, field by field: `openings` [(member, answer, independent)], each answer a dict of the unit's
    fields (check_answer). {field: (outcome, value)}; the unit is disputed where any field is."""
    fields = set().union(*(set(answer) for _, answer, _ in openings)) if openings else set()
    return {field: settle_field([(m, answer[field], ind) for m, answer, ind in openings if field in answer], weights, agree,
                                margin, k_most) for field in sorted(fields)}


def commitment(unit_hash, salt, answer):
    """A gold unit's commitment (section 5): sha256 of the unit's hash, the architect's secret salt (32 bytes) and the
    answer's canonical bytes. A unit that is not gold carries a hash of random bytes instead, which nobody can tell
    apart before the reveal."""
    if not (isinstance(unit_hash, bytes) and len(unit_hash) == 32 and isinstance(salt, bytes) and len(salt) == SALT_BYTES):
        raise ValueError("a unit's hash and a salt are 32 bytes each")
    return hashlib.sha256(unit_hash + salt + canonical(answer)).hexdigest()


def gold_hit(answer, truth):
    """True if an opened answer is right on a gold unit: every field right. A seal left unopened (answer None) scores as
    wrong."""
    return answer is not None and set(answer) == set(truth) and all(canonical(answer[f]) == canonical(truth[f]) for f in truth)


def answer_kind(truth):
    """The kind of a gold unit's true answer, for the balanced score: « nothing » when every field is NOTHING, « value »
    otherwise."""
    return "nothing" if all(v == NOTHING for v in truth.values()) else "value"


def gold_score(results):
    """An account's balanced accuracy on revealed gold units: `results` [(answer or None, truth)]. The mean, over the
    kinds of true answer the units hold (answer_kind), of the share of units of that kind it answered right; so an
    account that always abstains, or always gives a value, scores badly where the gold mix holds both. (score, units)."""
    by_kind = {}
    for answer, truth in results:
        hits = by_kind.setdefault(answer_kind(truth), [0, 0])
        hits[0] += gold_hit(answer, truth)
        hits[1] += 1
    if not by_kind:
        return 0.0, 0
    return sum(h / n for h, n in by_kind.values()) / len(by_kind), sum(n for _, n in by_kind.values())


def chance_to_pass(guess, units, least):
    """The chance that an account right on each gold unit with probability `guess`, independently, scores at least
    `least` over `units` of them: the binomial tail from ceil(least * units)."""
    if not (0 <= guess <= 1 and units >= 1 and 0 <= least <= 1):
        raise ValueError("a chance and a share are within 0 and 1, units at least 1")
    need = math.ceil(least * units - 1e-12)
    return sum(math.comb(units, k) * guess ** k * (1 - guess) ** (units - k) for k in range(need, units + 1))


def least_gold_units(guess, least, bound=1 / 1000, most=1000):
    """The fewest gold units for which guessing (right with probability `guess` on each) passes `least` with a chance of
    at most `bound`, so that the gold route is no lottery; None if even `most` units do not."""
    for units in range(1, most + 1):
        if chance_to_pass(guess, units, least) <= bound:
            return units
    return None
