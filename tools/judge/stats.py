"""Bee's common judge: A/B statistics, taken as they are from minizBee's bee/bench/ab.py.

Sign test on the interleaved pairs (A, B), medians, relative gain, description of the machine and
a readable table. The definitions are identical to ab.py's, so that a report of the common judge
reads like a report of ab.py (test: test_judge.TestStatistics compares the two).
"""

import math
import os
import platform
import statistics
import subprocess
import sys

SIGN_TEST_THRESHOLD = 0.02
EXACT_MOST = 1e15  # the largest exact figure the judge takes (the hive's own bound on a figure: hive.number)


def sign_threshold(n, alpha=SIGN_TEST_THRESHOLD):
    """Smallest k such that P(X >= k | n, 1/2) <= alpha; None if there is none (n too small)."""
    for k in range(n + 1):
        if sum(math.comb(n, j) for j in range(k, n + 1)) / 2 ** n <= alpha:
            return k
    return None


def one_sided_p(n, k):
    return sum(math.comb(n, j) for j in range(k, n + 1)) / 2 ** n


def sign_test(values_a, values_b, direction):
    """Standard sign test on the pairs (A_i, B_i); direction: « higher » or « lower » (which is better).

    Ties are set aside; the threshold k and the p-values are computed on the N' remaining pairs.
    If every pair is a tie (N' = 0), there is neither gain nor degradation."""
    pairs = [(a, b) for a, b in zip(values_a, values_b) if a is not None and b is not None]
    best_one = (lambda a, b: b > a) if direction == "higher" else (lambda a, b: b < a)
    b_wins = sum(1 for a, b in pairs if best_one(a, b))
    a_wins = sum(1 for a, b in pairs if best_one(b, a))
    n_useful = a_wins + b_wins
    k = sign_threshold(n_useful) if n_useful else None
    return {  # English keys (ruche-0148), as bee record-measurement reads an ab.py report
        "pairs": len(pairs), "useful_pairs": n_useful,
        "b_wins": b_wins, "a_wins": a_wins, "ties": len(pairs) - n_useful,
        "threshold_k": k,
        "p_improvement": one_sided_p(n_useful, b_wins) if n_useful else None,
        "p_degradation": one_sided_p(n_useful, a_wins) if n_useful else None,
        "beyond_noise": k is not None and b_wins >= k,
        "degradation_beyond_noise": k is not None and a_wins >= k,
    }


def exact_number(value):
    """True for a figure an exact test reads: a whole or decimal number, never a boolean or None, at most EXACT_MOST in size
    (the most the hive keeps of a figure: a larger one would reach it as no figure at all)."""
    return isinstance(value, (int, float)) and not isinstance(value, bool) and abs(value) <= EXACT_MOST  # (NaN and infinities fail it too)


class NotExact(ValueError):
    """An exact figure that is not exact (exact_test); `side`: the variant that did not give one and the same number, A
    checked first."""

    def __init__(self, side, message):
        super().__init__(message)
        self.side = side


def exact_test(values_a, values_b, direction, repetitions):
    """The verdict on an EXACT figure (a plugin's EXACT: deterministic, the same at every run), with no statistical test.

    Each variant must give a number at each of the `repetitions` measured repetitions, and the same number every time: a
    figure missing, not a number, or that differs from one repetition to the next is not exact, and NotExact says so and
    for which variant, A checked first (never the candidate's acceptance: the judge tells A's, the plugin's or the judge's
    error, from B's own doing once A gave its one number). B is better beyond doubt when its one value is better than A's
    one value in the figure's direction, worse when A's is better; equal values are neither."""
    if direction not in ("higher", "lower"):
        raise ValueError(f"direction {direction!r}: higher or lower")
    for label, values in (("A", values_a), ("B", values_b)):
        if len(values) != repetitions or not all(exact_number(v) for v in values):
            raise NotExact(label, f"{label} did not give a number at each of the {repetitions} repetitions")
        if len(set(values)) != 1:
            raise NotExact(label, f"{label} gave {len(set(values))} different values over the repetitions (an exact figure gives one)")
    a, b = values_a[0], values_b[0]
    better = (b > a) if direction == "higher" else (b < a)
    worse = (b < a) if direction == "higher" else (b > a)
    return {"repetitions": repetitions, "value_a": a, "value_b": b, "beyond_noise": better, "degradation_beyond_noise": worse}


def summary(values_of):
    values_of = [v for v in values_of if v is not None]
    if not values_of:
        return {"median": None, "min": None, "max": None, "values": []}
    return {"median": statistics.median(values_of), "min": min(values_of), "max": max(values_of), "values": values_of}


def relative_gain(a, b, direction):
    if a in (None, 0) or b is None:
        return None
    gain = (b / a - 1.0) if direction == "higher" else (1.0 - b / a)
    return gain if a > 0 else 0.0 - gain  # (a base below zero: relative to its size, so that better is always above zero)


def description_machine():
    model = platform.processor() or platform.machine()
    try:
        with open("/proc/cpuinfo", encoding="utf-8") as f:
            for line_text in f:
                if line_text.lower().startswith(("model name", "cpu model")):
                    model = line_text.split(":", 1)[1].strip()
                    break
    except OSError:
        pass
    compiler = os.environ.get("CC", "cc")
    try:
        version = subprocess.run([compiler, "--version"], capture_output=True, text=True).stdout.splitlines()[0]
    except (OSError, IndexError):
        version = compiler
    return {"processor": model, "architecture": platform.machine(), "cores": os.cpu_count(),
            "system": platform.platform(), "compiler": version}


def show_table(report):
    lines = [f"{'metric':26s} {'median A':>12s} {'median B':>12s} {'gain':>8s}  {'B wins':>8s}  verdict"]
    for name, m in report["metrics"].items():
        a, b = m["A"], m["B"]
        if a["median"] is None:
            continue
        s = m["sign_test"]
        gain = "-" if m["gain"] is None else f"{100 * m['gain']:+.2f}%"
        if m.get("exact"):
            verdict = "exact: better" if m["beyond_noise"] else "exact: WORSE" if m["degradation_beyond_noise"] else "exact: the same"
        elif m["beyond_noise"]:
            verdict = "improvement beyond the noise"
        elif m["degradation_beyond_noise"]:
            verdict = "DEGRADATION beyond the noise"
        else:
            verdict = "within the noise"
        median_b = "-" if b["median"] is None else f"{b['median']:.3f}"  # (B may give no value where A gives one)
        lines.append(f"{name:26s} {a['median']:12.3f} {median_b:>12s} {gain:>8s}  "
                      f"{s['b_wins']:>3d}/{s['useful_pairs']:<4d}  {verdict}"
                      + (f" ({s['ties']} ties set aside)" if s["ties"] else ""))
    for name, m in (report.get("instructions") or {}).items():
        gain = "-" if m["gain"] is None else f"{100 * m['gain']:+.3f}%"
        if not m["beyond_noise"]:
            verdict = "within the noise"
        else:
            verdict = "fewer instructions" if m["gain"] > 0 else "MORE instructions"
        lines.append(f"{name:26s} {m['A']:12d} {m['B']:12d} {gain:>8s}  {'':>8s}  {verdict}")
    print("\n".join(lines), file=sys.stderr)
