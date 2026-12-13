#!/usr/bin/env python3
"""M2-F.2 planning §4: corrected initiative mathematics.

SUPERSEDES `initiative_math.py` in three ways, each a correction rather than
a refinement:

1. THE TIE FIGURE WAS A SUM OF PER-SCORE-GROUP COLLISION PROBABILITIES, which
   is a union BOUND and not the probability of the event. The exact figure is
   computed here by an exponential-generating-function product.
2. THE RAW-DRAW ACCOUNTING APPLIED THE REJECTION FACTOR TO ALL SIXTEEN
   SAMPLES. Only the eight initiative-range samples can reject; the eight tie
   samples are unrestricted bytes.
3. CANDIDATE B -- even spread, symmetric inclusive range -- is computed
   alongside candidate A so the Milestone Manager's recommendation can be
   compared rather than taken.

Nothing here is an approved constant: D1 reserves the formula.
"""
from fractions import Fraction
from math import comb


def spread_a(agi):
    """Candidate A: clamp(4, 48, floor(agi/2)), as proposed."""
    return max(4, min(48, agi // 2))


def spread_b(agi):
    """Candidate B: the same, forced EVEN, so the inclusive range is
    symmetric about the agility and no odd-spread bias exists."""
    return max(4, min(48, agi // 2)) & ~1


def dist(agi, spread_fn):
    agi = max(1, min(255, agi))
    s = spread_fn(agi)
    n = s + 1
    out = {}
    for roll in range(n):
        v = max(1, min(255, agi + roll - (s // 2)))
        out[v] = out.get(v, Fraction(0)) + Fraction(1, n)
    return out


def mean(d):
    return sum(k * v for k, v in d.items())


def p_no_tie_collision(d, n_comb=8, tie_space=256):
    """EXACT P(no two of n_comb combatants share both initiative and tie).

    The initiative values are i.i.d. from `d`. Conditional on the multiset of
    counts per value, the probability that no group has a tie collision is
    the product over groups of the falling factorial (256)_k / 256^k. Taking
    the expectation over the multinomial counts is a coefficient extraction
    from a product of exponential generating functions:

        E = n! * [x^n] prod_v ( sum_k p_v^k (256)_k / (256^k k!) x^k )

    which is exact and cheap -- at most 49 polynomials of degree 8.
    """
    poly = [Fraction(0)] * (n_comb + 1)
    poly[0] = Fraction(1)
    for p in d.values():
        a = [Fraction(0)] * (n_comb + 1)
        fall = Fraction(1)
        fact = 1
        for k in range(n_comb + 1):
            if k:
                fall *= Fraction(tie_space - (k - 1), tie_space)
                fact *= k
            a[k] = (p ** k) * fall / fact
        out = [Fraction(0)] * (n_comb + 1)
        for i, pi in enumerate(poly):
            if pi == 0:
                continue
            for j, aj in enumerate(a):
                if i + j <= n_comb and aj:
                    out[i + j] += pi * aj
        poly = out
    f = 1
    for k in range(2, n_comb + 1):
        f *= k
    return poly[n_comb] * f


def main():
    print("M2-F.2 PLANNING §4 -- CORRECTED INITIATIVE MATHEMATICS")
    print("=" * 78)
    print()

    # ---- 1. the exact collision probability ------------------------------
    print("1. EXACT P(AT LEAST ONE INITIATIVE-AND-TIE COLLISION), EIGHT")
    print("   COMBATANTS AT IDENTICAL AGILITY")
    print()
    print("   The earlier figure SUMMED per-score-group collision")
    print("   probabilities, which is a union bound. Both are shown so the")
    print("   size of the error is visible.")
    print()
    print("   %5s %16s %16s %12s" %
          ("agi", "exact", "old (union sum)", "over by"))
    print("   " + "-" * 56)
    for agi in (1, 4, 10, 20, 50, 100, 231, 240, 250, 254, 255):
        d = dist(agi, spread_a)
        exact = 1 - p_no_tie_collision(d)
        # the old calculation, reproduced
        old = Fraction(0)
        for v, p in d.items():
            for k in range(2, 9):
                pk = Fraction(comb(8, k)) * p ** k * (1 - p) ** (8 - k)
                nocol = Fraction(1)
                for i in range(k):
                    nocol *= Fraction(256 - i, 256)
                old += pk * (1 - nocol)
        print("   %5d %15.4f%% %15.4f%% %11.4f%%"
              % (agi, 100 * float(exact), 100 * float(old),
                 100 * float(old - exact)))
    print()
    print("   THE UNION SUM OVERSTATES, BUT ONLY SLIGHTLY: the groups rarely")
    print("   collide simultaneously. The CONCLUSION is unchanged and the")
    print("   figures are now the event's probability rather than a bound.")
    print()

    # ---- 2. raw-draw accounting ------------------------------------------
    print("2. RAW-DRAW ACCOUNTING, CORRECTED")
    print()
    print("   Per round: EIGHT initiative-range samples, which can reject,")
    print("   and EIGHT unrestricted tie bytes, which cannot.")
    print()
    worst_n, worst_p = None, None
    for s in sorted({spread_a(a) for a in range(1, 256)}):
        n = s + 1
        pa = Fraction((256 // n) * n if 256 % n else 256, 256)
        if 256 % n == 0:
            pa = Fraction(1)
        if worst_p is None or pa < worst_p:
            worst_n, worst_p = n, pa
    e_init = 8 / float(worst_p)
    print("   worst bound n = %d, P(accept) = %.5f" % (worst_n, float(worst_p)))
    print("   expected raw draws = 8 / %.5f + 8 = %.4f"
          % (float(worst_p), e_init + 8))
    print()
    print("   The earlier figure of 19.051 applied the rejection factor to")
    print("   all sixteen samples. The correct expectation is %.4f."
          % (e_init + 8))
    print()

    # ---- 3. candidate A against candidate B ------------------------------
    print("3. CANDIDATE A AGAINST CANDIDATE B")
    print()
    print("   A: spread = clamp(4, 48, floor(agi/2)), offset floor(spread/2)")
    print("   B: the same spread forced EVEN, symmetric inclusive range")
    print()
    print("   %5s %7s %7s %10s %10s %12s %12s" %
          ("agi", "sA", "sB", "meanA-agi", "meanB-agi", "tieA", "tieB"))
    print("   " + "-" * 72)
    for agi in (1, 10, 11, 50, 94, 95, 100, 231, 250, 255):
        da, db = dist(agi, spread_a), dist(agi, spread_b)
        ta = 1 - p_no_tie_collision(da)
        tb = 1 - p_no_tie_collision(db)
        print("   %5d %7d %7d %10s %10s %11.4f%% %11.4f%%"
              % (agi, spread_a(agi), spread_b(agi),
                 f"{float(mean(da) - agi):+.2f}",
                 f"{float(mean(db) - agi):+.2f}",
                 100 * float(ta), 100 * float(tb)))
    print()
    print("   B REMOVES THE +0.5 BIAS BY CONSTRUCTION -- its range is")
    print("   symmetric, so the mean is the agility exactly wherever")
    print("   saturation does not apply.")
    print()
    print("   **AND B LOSES EVERY FREE RANGE BOUND, WHICH IS THE COST NOBODY")
    print("   HAS COSTED.** An even spread means n = spread + 1 is ODD, so n")
    print("   is NEVER a power of two:")
    print()
    bounds_a = sorted({spread_a(a) + 1 for a in range(1, 256)})
    bounds_b = sorted({spread_b(a) + 1 for a in range(1, 256)})
    pa2 = [n for n in bounds_a if (n & (n - 1)) == 0]
    pb2 = [n for n in bounds_b if (n & (n - 1)) == 0]
    print("     candidate A bounds: %s" % bounds_a)
    print("     of which powers of two (no rejection, mask reduction): %s"
          % pa2)
    print("     candidate B bounds: %s" % bounds_b)
    print("     of which powers of two: %s" % (pb2 or "NONE"))
    print()
    print("   So B makes EVERY initiative draw a rejection candidate, where A")
    print("   gets three bounds free. The worst-case bound is what matters")
    print("   for the slice budget, and both candidates share it:")
    for label, fn in (("A", spread_a), ("B", spread_b)):
        worst = None
        for s in sorted({fn(a) for a in range(1, 256)}):
            n = s + 1
            pa = Fraction(1) if 256 % n == 0 else Fraction((256 // n) * n, 256)
            if worst is None or pa < worst[1]:
                worst = (n, pa)
        print("     candidate %s worst bound n = %d, P(accept) = %.5f"
              % (label, worst[0], float(worst[1])))
    print()

    # ---- 4. order reversal, both candidates ------------------------------
    print("4. ORDER REVERSAL, BOTH CANDIDATES")
    print()
    print("   %7s %7s %14s %14s" %
          ("agi A", "agi B", "P(slower wins) A", "B"))
    print("   " + "-" * 48)
    for a, b in ((10, 11), (20, 22), (100, 110), (100, 124), (254, 255)):
        row = []
        for fn in (spread_a, spread_b):
            da, db = dist(a, fn), dist(b, fn)
            pa = sum(va * vb for ka, va in da.items()
                     for kb, vb in db.items() if ka > kb)
            row.append(float(pa))
        print("   %7d %7d %13.4f %14.4f" % (a, b, row[0], row[1]))
    print()
    print("   The two are close; B is marginally tighter because its range is")
    print("   one value narrower wherever A's spread was odd.")
    print()
    print("5. ON CEILING-OFFSET ROUNDING")
    print()
    print("   Using ceil(spread/2) as the offset does NOT eliminate the")
    print("   odd-spread asymmetry -- it REVERSES its sign, to -0.5. The")
    print("   asymmetry is inherent in an inclusive range of even LENGTH")
    print("   (spread + 1 values with spread odd), and only forcing the")
    print("   spread even removes it. An earlier draft implied otherwise.")


if __name__ == "__main__":
    main()
