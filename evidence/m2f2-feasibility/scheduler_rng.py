#!/usr/bin/env python3
"""M2-F.2 E.1-G / 022-E.1 interim disposition §4 -- RNG ACCOUNTING.

§4 requires three things the forced-exhaustion evidence does not supply:

  * reconcile the ZERO naturally observed exhaustions against the ACTUAL
    agility distribution, number of range samples and generator stream used;
  * complete scheduler-level LOGICAL and RAW accounting;
  * cover counter WRAP.

Zero observed exhaustions is not evidence of correct rejection handling. It is
only evidence about the sample size, and whether it agrees with the prediction
is an arithmetic question nobody had asked.
"""
import collections
import sys
import pathlib

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import scheduler_drive as D                                       # noqa: E402

RETRY = 4
DRIVE_AGIS = [90, 70, 50, 30, 80, 60, 40, 20]      # what §4(b) actually ran
# **AGILITY 84, NOT 86.** 86 >> 1 = 43 gives n = 44, whose rejection region is
# 36 of 256; the worst bound in the reachable range is n = 43 at 41 of 256, and
# that needs agility 84. The first version used 86 and called the result "the
# worst bound", which was simply untrue -- a 12% understatement of the very
# quantity the section exists to bound.
WORST_AGIS = [84] * 8                              # n = 43, the worst bound


def bound_of(agi):
    return min(max(agi >> 1, 4), 48) + 1


def reject_p(n):
    """P(a uniform byte is rejected) for bound n."""
    return 0.0 if (n & (n - 1)) == 0 else (256 % n) / 256.0


class Counted(D.Sched):
    """A scheduler that counts generator entries by purpose."""

    def round_counted(self, limit=160):
        """Drive one whole round. -> (raw draws, range draws, tie draws,
        attempted, completed, exhausted)."""
        gen = self.addr["xorshift32_c"]
        rej = self.addr["range_reject"]
        roll = self.addr["roll_one"]
        init = self.addr["init_one"]
        raw = rng_draws = tie = att = comp = exh = 0
        for _ in range(limit):
            if self.stage == 0x40:
                a = self.u8(D.ACT_ACTOR)
                if a >= 4:
                    self.bus.mem[D.CB_TURN] = 0x30 | self.cursor
                else:
                    self.present_complete()
                continue
            cpu, bus = self.cpu, self.bus
            cpu.sp = 0xFD
            bus.mem[0x01FE], bus.mem[0x01FF] = 0xFE, 0xFF
            cpu.pc = self.addr["cb_schedule"]
            cpu.p = D.cpu_mod.FLAG_U
            was = self.u8(D.CB_TURN)
            inside = False
            for _ in range(200000):
                pc = cpu.pc
                if pc == rej:
                    inside = True
                elif pc == roll:
                    att += 1
                elif pc == init:
                    comp += 1
                    # `init_one` runs after acceptance and BEFORE the tie
                    # draw, so the generator entry that follows it is the tie.
                    inside = False
                elif pc == gen:
                    raw += 1
                    if inside:
                        rng_draws += 1
                    else:
                        tie += 1
                cpu.step()
                if cpu.pc == 0xFFFF:
                    break
            if (was & 0xF0) == 0x10 and not (cpu.p & 1):
                exh += 1
            if self.stage == 0x00:
                break
        return raw, rng_draws, tie, att, comp, exh


def sweep(img, addr, agis, rounds, seed0=0x2C9EA17B):
    tot = collections.Counter()
    for k in range(rounds):
        s = Counted(img, addr,
                    [D.LIVE | D.ALIVE] * 4 + [D.LIVE | D.ENEMY | D.ALIVE] * 4,
                    agis, seed=((seed0 + k * 0x9E3779B9) & 0xFFFFFFFF) or 1)
        raw, rng, tie, att, comp, exh = s.round_counted()
        tot["raw"] += raw
        tot["range"] += rng
        tot["tie"] += tie
        tot["att"] += att
        tot["comp"] += comp
        tot["exh"] += exh
    return tot


def main():
    img, addr = D.build()
    problems = []
    print("M2-F.2 E.1-G -- SCHEDULER RNG ACCOUNTING (022-E.1 §4)")
    print("=" * 78)
    print()

    # ---- 1. reconcile the zero observation ----
    print("  1. THE ZERO EXHAUSTION OBSERVATION, RECONCILED")
    print()
    print("     §4(b) of the functional driver ran 200 rounds and observed 0")
    print("     exhaustions. That figure is about the AGILITIES IT USED, and")
    print("     those were never stated alongside it.")
    print()
    print(f"     {'slot':>4s} {'agi':>4s} {'n':>3s} {'reject':>8s} "
          f"{'P(exhaust)':>12s}")
    total_p = 0.0
    for i, a in enumerate(DRIVE_AGIS):
        n = bound_of(a)
        p = reject_p(n)
        pe = p ** RETRY
        total_p += pe
        note = "  <- power of two: NO retry is possible" if p == 0 else ""
        print(f"     {i:4d} {a:4d} {n:3d} {p:8.4f} {pe:12.3e}{note}")
    rounds = 200
    expected = rounds * total_p
    print()
    print(f"     expected exhaustions in {rounds} rounds "
          f"({rounds * 8} range samples): {expected:.4f}")
    print()
    print("     **SO ZERO WAS THE MOST LIKELY SINGLE OUTCOME AND SAYS ALMOST")
    print("     NOTHING.** One of the eight bounds is 16, a power of two,")
    print("     whose mask path cannot retry at all -- so that slot")
    print("     contributes exactly zero to the figure, by construction and")
    print("     not by luck. The measurement was consistent with a correct")
    print("     implementation AND with an implementation that could not")
    print("     exhaust.")
    print()

    # ---- 2. the worst reachable distribution, run long enough to see it ----
    print("  2. THE WORST REACHABLE DISTRIBUTION, SAMPLED TO SIGNIFICANCE")
    print()
    n = bound_of(WORST_AGIS[0])
    p = reject_p(n)
    big = 1500
    worst_n = max(range(5, 50), key=lambda m: reject_p(m))
    assert n == worst_n, (f"agility {WORST_AGIS[0]} gives n = {n}, but the "
                          f"worst reachable bound is n = {worst_n}")
    print(f"     Every slot at agility {WORST_AGIS[0]} -> n = {n}, the worst")
    print(f"     bound in the reachable range 5..49: 256 mod {n} = "
          f"{256 % n} of 256")
    print(f"     = {p:.4f} rejected, exhaustion {p ** RETRY:.3e} per sample.")
    print(f"     {big} rounds is {big * 8} samples, predicting "
          f"{big * 8 * p ** RETRY:.2f}.")
    print()
    tot = sweep(img, addr, WORST_AGIS, big)
    pred = big * 8 * p ** RETRY
    print(f"     attempted samples:   {tot['att']:,}")
    print(f"     completed samples:   {tot['comp']:,}")
    print(f"     exhausted slices:    {tot['exh']:,}   (predicted "
          f"{pred:.2f})")
    print(f"     raw generator draws: {tot['raw']:,}")
    seen = tot["exh"]
    if seen == 0:
        problems.append(f"no exhaustion observed in {big * 8} samples at the "
                        f"worst bound, where {pred:.2f} were predicted")
    lo, hi = max(0, pred - 4 * pred ** 0.5), pred + 4 * pred ** 0.5
    inside = lo <= seen <= hi
    print(f"     within four standard deviations ({lo:.1f}..{hi:.1f}): "
          f"{inside}")
    if not inside:
        problems.append(f"observed {seen} exhaustions against a prediction of "
                        f"{pred:.2f}, outside four sigma")
    print()
    print("     **THIS IS THE OBSERVATION THAT MAKES THE FORCED CONTROL")
    print("     MEAN SOMETHING.** The forced test proves the handling is")
    print("     correct when exhaustion happens; this proves exhaustion")
    print("     happens at the rate the arithmetic predicts, so the forced")
    print("     path is not a path the real generator can never enter.")
    print()

    # ---- 3. logical vs raw accounting ----
    print("  3. LOGICAL AND RAW ACCOUNTING")
    print()
    tot2 = sweep(img, addr, DRIVE_AGIS, 200)
    logical = tot2["comp"] * 2        # one accepted range draw + one tie each
    print(f"     over 200 rounds at the driver's agilities:")
    print(f"       attempted samples            {tot2['att']:>8,}")
    print(f"       completed samples            {tot2['comp']:>8,}")
    print(f"       exhausted slices             {tot2['exh']:>8,}")
    print(f"       LOGICAL draws (2 x completed){logical:>8,}")
    print(f"       raw draws inside range_reject{tot2['range']:>8,}")
    print(f"       raw tie draws                {tot2['tie']:>8,}")
    print(f"       RAW draws total              {tot2['raw']:>8,}")
    print(f"       retries (raw range - completed) "
          f"{tot2['range'] - tot2['comp']:>5,}")
    print()
    ok = (tot2["raw"] == tot2["range"] + tot2["tie"]
          and tot2["tie"] == tot2["comp"]
          and tot2["range"] >= tot2["comp"]
          and tot2["att"] == tot2["comp"] + tot2["exh"])
    print(f"     raw = range + tie:                   "
          f"{tot2['raw'] == tot2['range'] + tot2['tie']}")
    print(f"     one tie draw per completed sample:   "
          f"{tot2['tie'] == tot2['comp']}")
    print(f"     attempted = completed + exhausted:   "
          f"{tot2['att'] == tot2['comp'] + tot2['exh']}")
    print(f"     all four identities hold:            {ok}")
    if not ok:
        problems.append(f"accounting identities fail: {dict(tot2)}")
    print()
    print("     **THE LOGICAL AND RAW FIGURES DIFFER BY THE RETRIES AND BY")
    print("     NOTHING ELSE**, which is the only statement that makes the")
    print("     stream auditable. A sample consumes one tie draw and at least")
    print("     one range draw; the difference between the raw range count")
    print("     and the completed count IS the retry total.")
    print()

    # ---- 4. counter wrap ----
    print("  4. COUNTER WRAP")
    print()
    s = Counted(img, addr,
                [D.LIVE | D.ALIVE] * 4 + [D.LIVE | D.ENEMY | D.ALIVE] * 4,
                DRIVE_AGIS)
    s.bus.mem[D.CB_ROUND] = 0xFE
    orders, counters = [], []
    for _ in range(4):
        orders.append(D.run_round(s))
        counters.append(s.u8(D.CB_ROUND))
    print(f"     cb_round forced to $FE, then four rounds: {counters}")
    print(f"     wraps $FF -> $00:                        "
          f"{counters == [0xFF, 0x00, 0x01, 0x02]}")
    allgood = all(sorted(o) == list(range(8)) for o in orders)
    print(f"     every round still consumed all eight:    {allgood}")
    if counters != [0xFF, 0x00, 0x01, 0x02] or not allgood:
        problems.append(f"cb_round wrap misbehaved: {counters}, "
                        f"orders {orders}")
    print()
    print("     `cb_round` is one byte and WRAPS SILENTLY at 256. Nothing in")
    print("     the scheduler reads it, so the wrap is harmless HERE -- and")
    print("     that is exactly why it is worth recording: the moment")
    print("     anything derives a decision from the round number, or")
    print("     compares two round numbers for freshness, 255 -> 0 becomes a")
    print("     correctness boundary. **A ROUND NUMBER IS NOT A MONOTONIC")
    print("     CLOCK.** §3's freshness contract must not be built on one.")
    print()
    # the generator's own counter: the 32-bit state has no short cycle, but
    # the per-sample retry counter is a Y register and bounded by construction.
    print(f"     The generator's state is 32-bit with a verified full period")
    print(f"     of 2^32 - 1 (E.1-D), so it has no wrap a battle can reach:")
    print(f"     at the measured {tot2['raw'] // 200} draws per round it would")
    print(f"     take {(2 ** 32 - 1) // max(1, tot2['raw'] // 200):,} rounds.")
    print(f"     The retry counter lives in Y and is bounded at {RETRY} by")
    print(f"     `dey / bne`, which cannot wrap because it starts at {RETRY}")
    print(f"     and only decrements.")
    print()

    print("  RESULTS")
    if problems:
        for p_ in problems:
            print(f"    !! {p_}")
    else:
        print("    no problems")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
