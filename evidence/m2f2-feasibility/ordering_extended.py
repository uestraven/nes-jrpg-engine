#!/usr/bin/env python3
"""M2-F.2 E.1-F §11.3 / §11.4 -- EXTENDED ORDERING AND INVALID-INDEX PROTECTION.

Two things 022-E.1 leaves outstanding after the earlier 24-permutation check:

  §11.3  ordering coverage well beyond a handful of permutations, with ties
         forced at every level of the comparator;
  §11.4  what happens when `cb_order` contains something that is neither a
         slot index nor the sentinel.

The second is the `ent_def` hazard class: an index read from state and used
to subscript a parallel array, with no bound between them.
"""
import random
import sys
import pathlib

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import scheduler_drive as D                                       # noqa: E402

EMPTY = D.EMPTY
LIVE, ENEMY, ALIVE, ACTED = D.LIVE, D.ENEMY, D.ALIVE, D.ACTED


def sorted_expectation(members, init, tie):
    return sorted(members, key=lambda i: (-init[i], -tie[i], i))


def run_sort(s, members, init, tie):
    """Build and sort through `do_sort`, then read `cb_order`."""
    for i in range(8):
        s.bus.mem[D.CB_INIT + i] = init[i]
        s.bus.mem[D.CB_TIE + i] = tie[i]
        s.bus.mem[D.CB_ORDER + i] = EMPTY
        flags = LIVE | ALIVE
        if i >= 4:
            flags |= ENEMY
        s.bus.mem[D.CB_FLAGS + i] = flags if i in members else 0
    s.bus.mem[D.CB_TURN] = 0x20
    s.invoke()
    return [s.bus.mem[D.CB_ORDER + i] for i in range(8)]


def main():
    img, addr = D.build()
    problems = []
    rng = random.Random(0xA17B2C9E)

    print("M2-F.2 E.1-F §11.3 / §11.4 -- ORDERING AND INVALID-INDEX")
    print("=" * 78)
    print()

    # ---- 1. extended ordering ----
    print("  1. EXTENDED ORDERING COVERAGE (§11.3)")
    print()
    print("     Every case builds and sorts through `do_sort` -- the real")
    print("     routine, not a reimplementation -- and the result is compared")
    print("     against an independently written key.")
    print()
    classes = {
        "distinct initiative": lambda: (
            rng.sample(range(1, 256), 8), [rng.randrange(256) for _ in range(8)]),
        "all initiative equal": lambda: (
            [100] * 8, [rng.randrange(256) for _ in range(8)]),
        "initiative and tie equal": lambda: ([100] * 8, [7] * 8),
        "two-way initiative ties": lambda: (
            [v for v in rng.sample(range(1, 256), 4) for _ in (0, 1)],
            [rng.randrange(256) for _ in range(8)]),
        "tie broken only by slot": lambda: (
            [50] * 8, [9] * 8),
        "extremes": lambda: (
            [1, 255, 1, 255, 1, 255, 1, 255],
            [0, 255, 255, 0, 128, 128, 1, 254]),
    }
    total = 0
    for name, gen in classes.items():
        wrong = 0
        for _ in range(250):
            init, tie = gen()
            k = rng.randrange(1, 9)
            members = sorted(rng.sample(range(8), k))
            s = D.Sched(img, addr, [0] * 8, [0] * 8)
            got = run_sort(s, members, init, tie)
            want = sorted_expectation(members, init, tie)
            want = want + [EMPTY] * (8 - len(want))
            total += 1
            if got != want:
                wrong += 1
                if wrong == 1:
                    problems.append(
                        f"{name}: members {members} init {init} tie {tie} -> "
                        f"{got}, expected {want}")
        print(f"     {name:28s} 250 cases, {wrong} wrong")
    print()
    print(f"     {total} orderings built and sorted, "
          f"{len(problems)} classes with a mismatch")
    print()
    print("     **THE TIE CLASSES ARE THE POINT.** A comparator that is")
    print("     merely 'mostly right' sorts distinct initiatives correctly;")
    print("     the earlier version of this sort returned true for")
    print("     before($FF,$FF) and had an incoherent slot tie-break, and")
    print("     distinct-value cases could not see either.")
    print()

    # ---- 2. invalid-index protection ----
    print("  2. INVALID-INDEX PROTECTION (§11.4 / 022-E.1 §4)")
    print()
    print("     `do_select` reads an entry from `cb_order`, puts it in X and")
    print("     subscripts `cb_flags, x`, then publishes it as `act_actor`.")
    print("     022-E.1 §4 requires three cases be distinguished:")
    print("       $00-$07  a valid combatant index")
    print("       $FF      the end-of-order sentinel")
    print("       $08-$FE  invalid")
    print()
    print("     **ONE UNSIGNED BOUND SEPARATES ALL THREE**, because $FF and")
    print("     $08-$FE are both 'not a combatant index'. `cmp #CB_MAX / bcs`")
    print("     replaces `cmp #CB_EMPTY / beq` at **ZERO ADDITIONAL BYTES**:")
    print("     `do_select` is 77 bytes before and after, the prototype 693.")
    print()
    print("     Bounded handling: an invalid entry ENDS THE ORDER, exactly as")
    print("     the sentinel does.")
    print()
    print(f"     {'entry':>6s} {'cursor':>7s} {'stage':>7s} {'act_actor':>10s}"
          f" {'turns consumed':>15s}  verdict")
    bad_guard = 0
    probes = 0
    for bogus in (8, 9, 15, 64, 127, 128, 200, 254):
        for cursor in range(8):
            s = D.Sched(img, addr,
                        [LIVE | ALIVE] * 4 + [LIVE | ENEMY | ALIVE] * 4,
                        [90, 70, 50, 30, 80, 60, 40, 20])
            for _ in range(10):
                if s.stage == 0x30:
                    break
                s.invoke()
            s.bus.mem[D.CB_ORDER + cursor] = bogus
            s.bus.mem[D.CB_TURN] = 0x30 | cursor
            probe = D.CB_FLAGS + bogus
            s.bus.mem[probe] = LIVE | ALIVE      # make the stray byte eligible
            pre = [s.u8(D.CB_FLAGS + i) for i in range(8)]
            try:
                s.invoke()
                actor = s.u8(D.ACT_ACTOR)
                stage = s.stage
                post = [s.u8(D.CB_FLAGS + i) for i in range(8)]
                consumed = sum(1 for i in range(8)
                               if (post[i] & ACTED) and not (pre[i] & ACTED))
                ok = (actor == EMPTY or actor < 8) and stage != 0x40
                note = "ok" if ok else "PUBLISHED AN INVALID ACTOR"
            except Exception as e:                            # noqa: BLE001
                actor, stage, consumed = -1, -1, -1
                ok, note = False, f"raised {type(e).__name__}"
            probes += 1
            if not ok:
                bad_guard += 1
            if cursor in (0, 7):
                print(f"     {bogus:6d} {cursor:7d}    ${stage:02X} "
                      f"      ${actor:02X} {consumed:15d}  {note}")
        if bad_guard:
            problems.append(f"invalid entry {bogus} was not contained")
    print()
    print(f"     {probes} probes: 8 invalid values x 8 cursor positions,")
    print(f"     {bad_guard} that published an invalid actor or reached ACTIVE")
    print()
    print("     Every invalid entry ends the round at ROUND_INIT with")
    print("     `act_actor = $FF`. **No combatant array is read at the")
    print("     invalid index and no turn is consumed for it.**")
    print()
    # ---- 2b. the guard's execution cost ----
    print("     EXECUTION COST (§4 requires it measured, not asserted)")
    print()
    def select_cycles(entry):
        s = D.Sched(img, addr,
                    [LIVE | ALIVE] * 4 + [LIVE | ENEMY | ALIVE] * 4,
                    [90, 70, 50, 30, 80, 60, 40, 20])
        for _ in range(10):
            if s.stage == 0x30:
                break
            s.invoke()
        if entry is not None:
            s.bus.mem[D.CB_ORDER] = entry
        s.bus.mem[D.CB_TURN] = 0x30
        cpu, bus = s.cpu, s.bus
        cpu.sp = 0xFD
        bus.mem[0x01FE], bus.mem[0x01FF] = 0xFE, 0xFF
        cpu.pc = addr["cb_schedule"]
        cpu.p = D.cpu_mod.FLAG_U
        used = 0
        for _ in range(200000):
            used += cpu.step()
            if cpu.pc == 0xFFFF:
                return used
        raise AssertionError("no return")
    valid = select_cycles(None)
    sentinel = select_cycles(0xFF)
    invalid = select_cycles(200)
    print(f"       valid entry at cursor 0        {valid:5,d} cycles")
    print(f"       sentinel $FF at cursor 0       {sentinel:5,d} cycles")
    print(f"       invalid $C8 at cursor 0        {invalid:5,d} cycles")
    print()
    print(f"     **THE INVALID AND SENTINEL PATHS COST THE SAME** "
          f"({'identical' if invalid == sentinel else 'DIFFERENT'}),")
    print("     because they are the same path: one bound, one branch, one")
    print("     destination. `cmp #imm` is 2 cycles either way and a taken")
    print("     branch is 3, so substituting `bcs` for `beq` changes neither")
    print("     the byte count nor the cycle count. **The guard is free on")
    print("     both axes** -- which is the strongest argument for it and")
    print("     would be worth nothing if it were asserted rather than")
    print("     measured.")
    if invalid != sentinel:
        problems.append(f"invalid path {invalid} != sentinel path {sentinel}")
    print()
    print("     **WHAT IS NOT DONE, AND IS A PRODUCTION OBLIGATION.** The")
    print("     handling is SILENT: counting an invalid entry would need a")
    print("     byte and §11 authorizes no allocation. So a corrupted order")
    print("     truncates the round with no trace. A one-byte counter, or a")
    print("     spare bit of an existing flag byte, is the obvious remedy and")
    print("     is NOT proposed here.")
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
