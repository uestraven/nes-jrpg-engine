#!/usr/bin/env python3
"""M2-F.2 planning: the initiative distribution and the tie-bias calculation.

PLANNING EVIDENCE. Nothing here is production code and nothing it computes is
an approved constant: §3.2 and §20 D1 reserve the formula and its constants to
Headquarters. What this establishes is what the PROPOSED formula actually
does, because §3.3 forbids claiming centring or boundary behaviour without
calculating it -- and the calculation turns out to contradict two things the
proposal carries forward from the earlier addendum.
"""
import itertools
from fractions import Fraction


def spread_of(agi):
    return max(4, min(48, agi // 2))


def dist(agi):
    """-> {initiative: probability} for one combatant at `agi`.

    `uniform_integer(0, spread)` is read as INCLUSIVE of both ends, which is
    spread + 1 equally likely values. That reading matters: it is what makes
    an odd spread asymmetric.
    """
    agi = max(1, min(255, agi))
    s = spread_of(agi)
    out = {}
    n = s + 1
    for roll in range(n):
        v = agi + roll - (s // 2)
        v = max(1, min(255, v))
        out[v] = out.get(v, Fraction(0)) + Fraction(1, n)
    return out


def mean(d):
    return sum(k * v for k, v in d.items())


def main():
    print("M2-F.2 PLANNING -- INITIATIVE DISTRIBUTION OF THE PROPOSED FORMULA")
    print("=" * 74)
    print()
    print("  effective_agi = clamp(1, 255, base)")
    print("  spread        = clamp(4, 48, floor(agi / 2))")
    print("  roll          = uniform_integer(0, spread)      # INCLUSIVE, spread+1 values")
    print("  initiative    = clamp(1, 255, agi + roll - floor(spread / 2))")
    print()

    # ---- 1. ODD SPREAD IS NOT CENTRED -----------------------------------
    print("1. ODD SPREADS ARE ASYMMETRIC BY EXACTLY +0.5, AND THE PROPOSAL")
    print("   ASKS WHETHER THEY ARE CENTRED. THEY ARE NOT.")
    print()
    print("   roll spans 0..spread, so the offset range is")
    print("   -floor(s/2) .. +ceil(s/2): one more value ABOVE than below when")
    print("   s is odd. No saturation is involved.")
    print()
    print("   %5s %7s %9s %9s %9s" % ("agi", "spread", "min", "max", "mean-agi"))
    for agi in (8, 10, 11, 12, 14, 15, 20, 21, 94, 95, 96, 97):
        s = spread_of(agi)
        d = dist(agi)
        print("   %5d %7d %9d %9d %+9s"
              % (agi, s, min(d), max(d), mean(d) - agi))
    print()
    odd = [a for a in range(1, 256) if spread_of(a) % 2 == 1]
    print("   agility values with an ODD spread: %d of 255" % len(odd))
    print("   they are %s" % ("contiguous runs of two: " +
                              ", ".join(f"{a}-{a+1}" for a in odd[::2][:8]) +
                              ", ..."))
    print()

    # ---- 2. SATURATION ---------------------------------------------------
    print("2. SATURATION, AT BOTH ENDS, AND WHAT IT COSTS")
    print()
    print("   %5s %7s %8s %10s %12s %10s" %
          ("agi", "spread", "distinct", "P(at cap)", "mean-agi", "effective"))
    for agi in (1, 2, 3, 4, 5, 6, 230, 231, 240, 250, 254, 255):
        s = spread_of(agi)
        d = dist(agi)
        cap = max(d) if agi > 128 else min(d)
        print("   %5d %7d %8d %10s %12s %10s"
              % (agi, s, len(d), f"{float(d[cap]):.3f}",
                 f"{float(mean(d) - agi):+.2f}", f"{len(d)} values"))
    print()
    print("   AT agi = 255 the proposed formula produces %d distinct values"
          % len(dist(255)))
    print("   and puts %.1f%% of its mass on 255 itself." %
          (100 * float(dist(255)[255])))
    print("   AT agi = 1 it produces %d distinct values with %.1f%% on 1."
          % (len(dist(1)), 100 * float(dist(1)[1])))
    print()

    # ---- 3. ORDER REVERSAL FOR CLOSE AGILITY -----------------------------
    print("3. P(SLOWER COMBATANT OUTROLLS FASTER), the §3.3 requirement that")
    print("   close agilities can reverse")
    print()
    print("   %7s %7s %12s %12s %12s" %
          ("agi A", "agi B", "P(A>B)", "P(B>A)", "P(tie)"))
    for a, b in ((10, 11), (10, 12), (10, 15), (20, 22), (20, 30),
                 (100, 110), (100, 124), (100, 150), (254, 255), (1, 2)):
        da, db = dist(a), dist(b)
        pa = sum(va * vb for ka, va in da.items()
                 for kb, vb in db.items() if ka > kb)
        pb = sum(va * vb for ka, va in da.items()
                 for kb, vb in db.items() if ka < kb)
        pt = 1 - pa - pb
        print("   %7d %7d %12s %12s %12s"
              % (a, b, f"{float(pa):.4f}", f"{float(pb):.4f}",
                 f"{float(pt):.4f}"))
    print()

    # ---- 4. THE TIE-BIAS FIGURE, AND WHY 0.08% DOES NOT GENERALISE -------
    print("4. RESIDUAL SLOT-INDEX BIAS. §4 FORBIDS CLAIMING THE 0.08% FIGURE")
    print("   UNIVERSALLY, AND THE CALCULATION SHOWS WHY IT MUST NOT BE.")
    print()
    print("   Order is (cb_init desc, cb_tie desc, slot asc). The slot index")
    print("   decides only when two combatants match on BOTH. cb_tie is a")
    print("   full byte, so for a given initiative collision the chance the")
    print("   tie bytes also collide is what matters.")
    print()

    def p_slot_decides(agis):
        """P(at least one adjacent pair is decided by slot index).

        Exact for the initiative part by enumeration over the per-combatant
        distributions when that is tractable; the tie part is the birthday
        probability over 256 values among the colliding group.
        """
        n = len(agis)
        # P(all 8 share one initiative value) dominates at saturation, so
        # compute the exact distribution of the MULTISET of initiative values
        # only for the identical-agility case, which is the worst case.
        d = dist(agis[0])
        if all(a == agis[0] for a in agis):
            total = Fraction(0)
            # For each initiative value v, the number of combatants landing on
            # v is binomial; a slot decision needs >= 2 on the same v AND a
            # tie-byte collision inside that group.
            for v, p in d.items():
                for k in range(2, n + 1):
                    from math import comb
                    pk = Fraction(comb(n, k)) * p**k * (1 - p)**(n - k)
                    # birthday collision among k draws from 256
                    nocol = Fraction(1)
                    for i in range(k):
                        nocol *= Fraction(256 - i, 256)
                    total += pk * (1 - nocol)
            return total
        return None

    print("   %-46s %14s" % ("eight combatants, all at this agility",
                             "P(slot decides)"))
    for agi in (255, 254, 250, 240, 231, 200, 100, 50, 20, 10, 4, 1):
        p = p_slot_decides([agi] * 8)
        print("   %-46s %13.4f%%" % (f"agi = {agi}", 100 * float(p)))
    print()
    print("   AT agi = 255 THE SLOT INDEX DECIDES SOME PAIR IN %.2f%% OF"
          % (100 * float(p_slot_decides([255] * 8))))
    print("   ROUNDS -- not 0.08%%. Saturation collapses the initiative")
    print("   distribution onto a single value, so cb_tie becomes the ONLY")
    print("   discriminator and the birthday bound over 256 values applies to")
    print("   all eight combatants at once.")
    print()
    print("   The earlier 0.08%% figure described a single PAIR drawing from")
    print("   256 with distinct initiatives already likely; it is a")
    print("   representative figure for mid-range agility and a floor, not a")
    print("   bound.")
    print()

    # ---- 5. RANGE MAPPING ------------------------------------------------
    print("5. UNBIASED RANGE MAPPING: REJECTION THRESHOLDS AND COST")
    print()
    print("   For roll in 0..spread there are spread+1 outcomes. Rejection")
    print("   sampling accepts a byte below floor(256/n)*n.")
    print()
    print("   %7s %5s %10s %12s %14s %18s" %
          ("spread", "n", "threshold", "P(accept)", "E[draws]", "P(>=4 rejects)"))
    worst = None
    for s in sorted({spread_of(a) for a in range(1, 256)}):
        n = s + 1
        thr = (256 // n) * n
        pa = Fraction(thr, 256)
        e = 1 / pa
        p4 = (1 - pa) ** 4
        if worst is None or pa < worst[1]:
            worst = (s, pa, e, p4)
        if s in (4, 5, 6, 7, 15, 16, 31, 32, 47, 48):
            print("   %7d %5d %10d %12s %14s %18s"
                  % (s, n, thr, f"{float(pa):.5f}", f"{float(e):.5f}",
                     f"{float(p4):.3e}"))
    print()
    print("   WORST CASE spread = %d: P(accept) = %.5f, E[draws] = %.5f,"
          % (worst[0], float(worst[1]), float(worst[2])))
    print("   P(>=4 consecutive rejections) = %.3e" % float(worst[3]))
    print()
    print("   Over SIXTEEN logical samples at the worst spread, the expected")
    print("   number of RAW draws is %.3f and" % (16 * float(worst[2])))
    print("   P(any sample needs >= 4 retries) <= %.3e"
          % (16 * float(worst[3])))
    print()
    print("   Lemire multiply-shift WITHOUT rejection would avoid the")
    print("   unbounded tail at a relative bias up to n/256 = %.3f%% for the"
          % (100 * (worst[0] + 1) / 256))
    print("   worst spread, which §6.4 would require quantified rather than")
    print("   undocumented. Both options are presented; neither is approved.")


if __name__ == "__main__":
    main()
