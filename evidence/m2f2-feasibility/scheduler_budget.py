#!/usr/bin/env python3
"""M2-F.2 E.1-G / 022-E.1 interim disposition §2 -- THE INVOCATION BUDGET,
qualified INDEPENDENTLY OF FUNCTIONAL CORRECTNESS.

§2 retains two combatants per roll invocation and requires the bound be
qualified in its own right: maximum permitted retries, exhaustion on the FIRST
and on the SECOND combatant, sparse populations, terminal cursor conditions,
and **attempted and completed samples recorded separately**.

It also forbids treating the sampled 2,853-cycle maximum as a proven upper
bound. So this script does two different things and keeps them apart:

  * it DRIVES the engineered worst case, rather than hoping to sample it; and
  * it CALCULATES a bound from the component costs and compares the two.

THE DRAW STREAM IS PROGRAMMED, NOT SAMPLED. `xorshift32_c` is replaced by a
ten-byte stub that serves bytes from a driver-written ring, so a given number
of rejections is ARRANGED rather than waited for. The stub clobbers X and
**preserves Y**, which is load bearing: `range_reject` keeps its retry counter
in Y, and a stub using Y would silently reset the budget -- the same class of
defect as the `tmp2` invocation budget this very assignment is a control for.
"""
import sys
import pathlib

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import scheduler_drive as D                                       # noqa: E402

SEQ_IDX, SEQ_BUF = 0x0B00, 0x0B01
RNG_RETRY_BUDGET = 4
# agility -> bound: spread = clamp(agi >> 1, 4, 48), n = spread + 1
AGIS = [90, 70, 50, 30, 80, 60, 40, 20]


def bound_of(agi):
    spread = min(max(agi >> 1, 4), 48)
    return spread + 1


def threshold_of(n):
    """256 - (256 mod n); n dividing 256 accepts unconditionally."""
    return 256 if (n & (n - 1)) == 0 else 256 - (256 % n)


STUB = bytes([
    0xAE, SEQ_IDX & 0xFF, SEQ_IDX >> 8,          # ldx seq_idx
    0xBD, SEQ_BUF & 0xFF, SEQ_BUF >> 8,          # lda seq_buf, x
    0xEE, SEQ_IDX & 0xFF, SEQ_IDX >> 8,          # inc seq_idx
    0x60,                                        # rts
])


class Budget(D.Sched):
    """A scheduler whose generator serves a programmed byte sequence."""

    def program(self, seq):
        gen = self.addr["xorshift32_c"]
        self.bus.mem[gen:gen + len(STUB)] = STUB
        self.bus.mem[SEQ_IDX] = 0
        # Pad generously: a draw past the end of the program is a test defect,
        # and $00 is accepted by every threshold, so padding with $00 would
        # hide it as a plausible roll. $FF is rejected by every non-power-of-
        # two threshold, so an over-draw shows up as an unexpected rejection.
        self.bus.mem[SEQ_BUF:SEQ_BUF + 256] = bytes([0xFF]) * 256
        self.bus.mem[SEQ_BUF:SEQ_BUF + len(seq)] = bytes(seq)
        self.programmed = len(seq)

    def drawn(self):
        return self.bus.mem[SEQ_IDX]

    def invoke_counted(self):
        """One crossing, counting attempted and completed samples apart.

        ATTEMPTED  = entries to `roll_one`  -- a combatant the invocation
                     began sampling, whether or not a value was accepted.
        COMPLETED  = entries to `init_one`  -- reached only after acceptance,
                     so it counts samples that produced an initiative.

        Counting only one of the two is how an exhausted slice looks like a
        slice that never started.
        """
        if self.u8(D.CB_TURN) >= 0x40:
            return False, 0, 0, 0
        cpu, bus = self.cpu, self.bus
        cpu.sp = 0xFD
        bus.mem[0x01FE], bus.mem[0x01FF] = 0xFE, 0xFF
        cpu.pc = self.addr["cb_schedule"]
        cpu.p = D.cpu_mod.FLAG_U
        cpu.a = cpu.x = cpu.y = 0x5A
        a_pc, c_pc = self.addr["roll_one"], self.addr["init_one"]
        att = comp = cyc = 0
        for _ in range(200000):
            if cpu.pc == a_pc:
                att += 1
            elif cpu.pc == c_pc:
                comp += 1
            cyc += cpu.step()
            if cpu.pc == 0xFFFF:
                return bool(cpu.p & 1), att, comp, cyc
        raise AssertionError("cb_schedule did not return")


def fresh(img, addr, flags=None, seq=None, turn=0x10):
    flags = flags or ([D.LIVE | D.ALIVE] * 4 + [D.LIVE | D.ENEMY | D.ALIVE] * 4)
    s = Budget(img, addr, flags, AGIS)
    s.program(seq or [])
    s.bus.mem[D.CB_TURN] = turn
    return s


def measure_routine(img, addr, pc, stub_from=None):
    """Cycles from `pc` to its `rts`, inclusive. Nothing else runs.

    `stub_from` measures the same span on an image whose generator has
    already been replaced, so the two figures are taken the same way.
    """
    s = stub_from or Budget(img, addr, [0] * 8, AGIS)
    cpu, bus = s.cpu, s.bus
    cpu.sp = 0xFD
    bus.mem[0x01FE], bus.mem[0x01FF] = 0xFE, 0xFF
    cpu.pc = pc
    cpu.p = D.cpu_mod.FLAG_U
    used = 0
    for _ in range(20000):
        used += cpu.step()
        if cpu.pc == 0xFFFF:
            return used
    raise AssertionError("routine did not return")


def main():
    img, addr = D.build()
    problems = []
    print("M2-F.2 E.1-G -- THE TWO-COMBATANT INVOCATION BUDGET, QUALIFIED")
    print("=" * 78)
    print()
    print("  Bounds in play (n = clamp(agi >> 1, 4, 48) + 1):")
    for i, a in enumerate(AGIS):
        n = bound_of(a)
        print(f"    slot {i}  agility {a:3d}  n = {n:2d}  threshold "
              f"{threshold_of(n):3d}  rejects bytes >= {threshold_of(n)}")
    print()
    n0, n1 = bound_of(AGIS[0]), bound_of(AGIS[1])
    t0, t1 = threshold_of(n0), threshold_of(n1)
    REJ, ACC = 0xFF, 0x00          # 0xFF rejected by both, 0x00 accepted
    assert REJ >= t0 and REJ >= t1 and ACC < t0 and ACC < t1

    # ---- 1. maximum permitted retries ----
    print("  1. MAXIMUM PERMITTED RETRIES, both combatants")
    print()
    print(f"     The budget is {RNG_RETRY_BUDGET} draws per sample. Each")
    print(f"     combatant is given {RNG_RETRY_BUDGET - 1} rejections and then")
    print("     an acceptance -- the most retries that may still succeed --")
    print("     followed by its tie byte.")
    print()
    seq = ([REJ] * (RNG_RETRY_BUDGET - 1) + [ACC] + [0x3C]) * 2
    s = fresh(img, addr, seq=seq)
    did, att, comp, cyc = s.invoke_counted()
    exp_draws = 2 * (RNG_RETRY_BUDGET + 1)
    print(f"     C set (work done):          {did}")
    print(f"     attempted samples:          {att}")
    print(f"     completed samples:          {comp}")
    print(f"     generator draws:            {s.drawn()} (expected "
          f"{exp_draws})")
    print(f"     cb_turn:                    ${s.u8(D.CB_TURN):02X} "
          f"(expected $12)")
    print(f"     cycles:                     {cyc:,}")
    worst_measured = cyc
    ok = (did and att == 2 and comp == 2 and s.drawn() == exp_draws
          and s.u8(D.CB_TURN) == 0x12)
    print(f"     correct:                    {ok}")
    if not ok:
        problems.append("maximum-retry invocation did not complete two "
                        f"samples (att={att}, comp={comp}, "
                        f"draws={s.drawn()}, turn=${s.u8(D.CB_TURN):02X})")
    print()
    print("     **THIS IS THE ENGINEERED WORST CASE FOR THE BOUND, AND IT IS")
    print("     NOT WHAT THE SAMPLED SWEEP FOUND.** The functional driver's")
    print(f"     2,853-cycle maximum came from whatever retries the real")
    print("     generator happened to produce; this invocation pays the most")
    print("     retries the budget permits, on both combatants, by")
    print("     construction.")
    print()

    # ---- 2. exhaustion on the first combatant ----
    print("  2. EXHAUSTION ON THE FIRST COMBATANT")
    s = fresh(img, addr, seq=[REJ] * RNG_RETRY_BUDGET)
    before = (s.u8(D.CB_TURN), [s.u8(D.CB_INIT + i) for i in range(8)],
              [s.u8(D.CB_TIE + i) for i in range(8)])
    did, att, comp, cyc = s.invoke_counted()
    after = (s.u8(D.CB_TURN), [s.u8(D.CB_INIT + i) for i in range(8)],
             [s.u8(D.CB_TIE + i) for i in range(8)])
    print(f"     C clear (no work):          {not did}")
    print(f"     attempted / completed:      {att} / {comp}")
    print(f"     generator draws:            {s.drawn()} "
          f"(= the budget, no tie byte)")
    print(f"     state unchanged:            {before == after}")
    print(f"     cycles:                     {cyc:,}")
    ok = not did and att == 1 and comp == 0 and before == after \
        and s.drawn() == RNG_RETRY_BUDGET
    print(f"     correct:                    {ok}")
    if not ok:
        problems.append(f"first-combatant exhaustion wrong (did={did}, "
                        f"att={att}, comp={comp}, draws={s.drawn()})")
    print()

    # ---- 3. exhaustion on the second combatant ----
    print("  3. EXHAUSTION ON THE SECOND COMBATANT")
    print()
    print("     The first combatant accepts and is committed; the second")
    print("     exhausts. The invocation must keep the first's work and")
    print("     leave the cursor ON the second.")
    print()
    s = fresh(img, addr, seq=[ACC, 0x55] + [REJ] * RNG_RETRY_BUDGET)
    did, att, comp, cyc = s.invoke_counted()
    init = [s.u8(D.CB_INIT + i) for i in range(8)]
    tie = [s.u8(D.CB_TIE + i) for i in range(8)]
    print(f"     C clear (no further work):  {not did}")
    print(f"     attempted / completed:      {att} / {comp}")
    print(f"     cb_turn:                    ${s.u8(D.CB_TURN):02X} "
          f"(expected $11 -- cursor ON the unsampled slot)")
    print(f"     slot 0 initiative kept:     {init[0] != 0} ({init[0]})")
    print(f"     slot 1 initiative absent:   {init[1] == 0}")
    print(f"     slot 1 tie absent:          {tie[1] == 0}")
    print(f"     cycles:                     {cyc:,}")
    ok = (not did and att == 2 and comp == 1 and s.u8(D.CB_TURN) == 0x11
          and init[0] != 0 and init[1] == 0 and tie[1] == 0)
    print(f"     correct:                    {ok}")
    if not ok:
        problems.append(f"second-combatant exhaustion wrong (did={did}, "
                        f"att={att}, comp={comp}, "
                        f"turn=${s.u8(D.CB_TURN):02X}, init={init[:2]})")
    print()
    print("     **ATTEMPTED 2, COMPLETED 1 IS THE WHOLE POINT OF RECORDING")
    print("     THEM SEPARATELY.** A single 'samples this invocation' counter")
    print("     reading 1 cannot distinguish this from an invocation that")
    print("     sampled one combatant and stopped at the budget -- which")
    print("     leaves the cursor one further on and a slot silently")
    print("     unmeasured.")
    print()

    # ---- 4. sparse populations ----
    print("  4. SPARSE POPULATIONS")
    print()
    print("     A non-participant costs no draw and no sample. The budget")
    print("     counts COMBATANTS SAMPLED, not slots visited, so an")
    print("     invocation may walk the whole table and still sample two.")
    print()
    sparse = [
        ("alternating holes", [D.LIVE | D.ALIVE, 0, D.LIVE | D.ALIVE, 0,
                               D.LIVE | D.ENEMY | D.ALIVE, 0,
                               D.LIVE | D.ENEMY | D.ALIVE, 0]),
        ("participants last", [0, 0, 0, D.LIVE | D.ALIVE,
                               0, 0, 0, D.LIVE | D.ENEMY | D.ALIVE]),
        ("one each end", [D.LIVE | D.ALIVE, 0, 0, 0,
                          0, 0, 0, D.LIVE | D.ENEMY | D.ALIVE]),
    ]
    for name, flags in sparse:
        s = fresh(img, addr, flags=flags, seq=[ACC, 0x11] * 8)
        tot_a = tot_c = 0
        calls = 0
        while s.stage == 0x10 and calls < 12:
            _d, a, c, _cy = s.invoke_counted()
            tot_a += a
            tot_c += c
            calls += 1
            if a > 2:
                problems.append(f"{name}: {a} samples attempted in one "
                                f"invocation, budget is 2")
        want = sum(1 for f in flags if (f & D.LIVE) and (f & D.ALIVE))
        ok = tot_c == want and s.stage == 0x20
        print(f"     {name:20s} participants {want}  invocations {calls}  "
              f"attempted {tot_a}  completed {tot_c}  {'ok' if ok else 'WRONG'}")
        if not ok:
            problems.append(f"{name}: completed {tot_c} of {want}")
    print()

    # ---- 5. terminal cursor conditions ----
    print("  5. TERMINAL CURSOR CONDITIONS")
    print()
    for turn, label in ((0x17, "cursor 7, the last slot"),
                        (0x18, "cursor 8, one past the last slot")):
        s = fresh(img, addr, seq=[ACC, 0x22] * 2, turn=turn)
        did, att, comp, cyc = s.invoke_counted()
        print(f"     ${turn:02X} {label:32s} -> ${s.u8(D.CB_TURN):02X}  "
              f"attempted {att}  completed {comp}  {cyc:,} cycles")
        if turn == 0x17:
            ok = s.u8(D.CB_TURN) == 0x20 and att == 1 and comp == 1
            if not ok:
                problems.append(f"terminal cursor 7 wrong: "
                                f"${s.u8(D.CB_TURN):02X} att={att}")
        else:
            ok = s.u8(D.CB_TURN) == 0x20 and att == 0 and comp == 0
            if not ok:
                problems.append(f"terminal cursor 8 wrong: "
                                f"${s.u8(D.CB_TURN):02X} att={att}")
    print()
    print("     Cursor 7 samples ONE combatant and stops at the end of the")
    print("     table rather than spending its second allowance, so the")
    print("     budget is an upper bound and not a quota. Cursor 8 samples")
    print("     nothing and hands straight to SORT -- 0 attempted, which is")
    print("     the one case where 0 completed is correct.")
    print()

    # ---- 6. a CALCULATED bound ----
    print("  6. A CALCULATED BOUND, not a sampled one (§2)")
    print()
    print("     **A STUBBED CYCLE COUNT IS NOT A CYCLE COUNT, AND THE FIRST")
    print("     VERSION OF THIS SECTION REPORTED ONE AS IF IT WERE.** The")
    print("     programmable stub is ten bytes; the real generator is a")
    print("     32-bit xorshift. So the engineered maximum-retry invocation")
    print("     measured 1,382 cycles against the functional sweep's sampled")
    print("     2,853 -- an 'upper bound' BELOW the thing it was meant to")
    print("     bound. The guard that caught it is retained below.")
    print()
    gen_cost = measure_routine(img, addr, addr["xorshift32_c"])
    s = fresh(img, addr, seq=[ACC])
    stub_cost = measure_routine(img, addr, addr["xorshift32_c"],
                                stub_from=s)
    per_draw = gen_cost - stub_cost
    print(f"     real generator, entry to rts:   {gen_cost:3d} cycles")
    print(f"     programmable stub, same span:   {stub_cost:3d} cycles")
    print(f"     correction per draw:            {per_draw:3d} cycles")
    print()
    print("     The stub and the generator differ in COST ONLY -- same entry,")
    print("     same return, A carries the byte, Y preserved -- and the number")
    print("     of draws is known exactly, because the stub counts them. So a")
    print("     stubbed invocation converts to a real one EXACTLY:")
    print("       real = stubbed + draws x (generator - stub)")
    print("     This is a composition and is labelled as one. It is not a")
    print("     measurement of a real maximum-retry invocation, because the")
    print("     real generator cannot be made to reject on demand: arranging")
    print("     the ten specific draws this case needs has probability about")
    print("     4e-9 per seed.")
    print()
    cal = []
    for base_turn in (0x10, 0x11, 0x12, 0x13, 0x14, 0x15, 0x16):
        s = fresh(img, addr, seq=seq, turn=base_turn)
        _d, _a, _c, cyc = s.invoke_counted()
        cal.append((base_turn, cyc, s.drawn(),
                    cyc + s.drawn() * per_draw))
    hi_turn, hi_stub, hi_draws, hi = max(cal, key=lambda t: t[3])
    print(f"     {'cursor':>8s} {'stubbed':>9s} {'draws':>7s} {'corrected':>11s}")
    for t, c, d, r in cal:
        print(f"     {t & 0x0F:8d} {c:9,d} {d:7d} {r:11,d}")
    print()
    print(f"     CALCULATED WORST ROLL INVOCATION: {hi:,} cycles at cursor "
          f"{hi_turn & 0x0F}")
    print(f"     ({hi_stub:,} stubbed + {hi_draws} draws x {per_draw}), against")
    print(f"     the functional sweep's sampled 2,853.")
    print(f"     With the 149-cycle far call: {hi + 149:,}.")
    print()
    if hi < 2853:
        problems.append(f"the calculated maximum {hi} is BELOW the sampled "
                        f"2,853 -- the engineering does not cover the sample")
    print("     **THE BOUND IS STILL NOT PROVEN AND IS NOT CLAIMED AS SUCH.**")
    print("     It is exhaustive over retries, cursor position and the")
    print("     populations above, on a RAM-linked image, and composed across")
    print("     the generator substitution. It is NOT exhaustive over bound")
    print("     values, and the production layout moves code across page")
    print("     boundaries, which costs a cycle per carried index. F25 remains")
    print("     BLOCKED and this figure may not be composed with the")
    print("     4,500-cycle reservation.")
    print()

    print("  RESULTS")
    if problems:
        for p in problems:
            print(f"    !! {p}")
    else:
        print("    no problems")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
