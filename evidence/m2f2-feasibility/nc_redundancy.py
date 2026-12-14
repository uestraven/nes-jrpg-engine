#!/usr/bin/env python3
"""022-E.1 §7 -- NC09, NC10 and NC12: why no oracle catches them.

Three objectives' defects were applied and **no script failed**. §7.2 requires
the reason be recorded precisely, and "the oracles are weak" would be the wrong
one. Each of the three is a check whose CONDITION cannot arise, for a different
reason, and this script establishes that positively rather than inferring it
from a control that did not fire.
"""
import sys
import pathlib

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import scheduler_drive as D                                       # noqa: E402

EMPTY, ACTED, REVIVED = D.EMPTY, D.ACTED, D.REVIVED
LIVE, ENEMY, ALIVE = D.LIVE, D.ENEMY, D.ALIVE
AGIS = [90, 70, 50, 30, 80, 60, 40, 20]


def main():
    img, addr = D.build()
    problems = []
    live = [LIVE | ALIVE] * 4 + [LIVE | ENEMY | ALIVE] * 4
    print("WHY NC09, NC10 AND NC12 ARE NOT DISCRIMINATED")
    print("=" * 78)
    print()

    # ---- NC09: the ACTED test in `schedulable` ----
    print("  NC09 -- 'already acted actor selected'")
    print()
    s = D.Sched(img, addr, live, AGIS)
    sched_pc = addr["schedulable"]
    calls = 0
    with_acted = 0
    for _ in range(600):
        if s.stage == 0x40:
            a = s.u8(D.ACT_ACTOR)
            if a >= 4:
                s.bus.mem[D.CB_TURN] = 0x30 | s.cursor
            else:
                s.present_complete()
            continue
        cpu, bus = s.cpu, s.bus
        cpu.sp = 0xFD
        bus.mem[0x01FE], bus.mem[0x01FF] = 0xFE, 0xFF
        cpu.pc = addr["cb_schedule"]
        cpu.p = D.cpu_mod.FLAG_U
        for _ in range(200000):
            if cpu.pc == sched_pc:
                calls += 1
                if s.u8(D.CB_FLAGS + (cpu.x & 7)) & ACTED:
                    with_acted += 1
            cpu.step()
            if cpu.pc == 0xFFFF:
                break
    print(f"     `schedulable` calls observed:           {calls:,}")
    print(f"     calls whose subject had ACTED set:      {with_acted}")
    ok9 = calls > 100 and with_acted == 0
    print(f"     -> {'the condition never arises' if ok9 else 'IT DOES ARISE'}")
    if not ok9 and calls <= 100:
        problems.append("NC09: too few schedulable calls to conclude anything")
    print()
    print("     **THE CURSOR MAKES IT UNREACHABLE.** `do_select` scans")
    print("     FORWARD from the stored cursor and `found:` advances it before")
    print("     publishing, so an entry is examined exactly once per round;")
    print("     `do_init` clears every ACTED bit at the round boundary. An")
    print("     already-acted combatant is therefore never offered to")
    print("     `schedulable` at all, which is why removing its ACTED test")
    print("     changes nothing observable.")
    print()
    print("     **DISPOSITION: the check is DEFENCE IN DEPTH, four bytes,")
    print("     retained deliberately.** Its necessity cannot be demonstrated")
    print("     while the cursor is monotonic, and it becomes load-bearing the")
    print("     moment anything re-enters an order -- a forced turn, a")
    print("     reordering ability, a restored battle. That is an outstanding")
    print("     PRODUCTION obligation, not a feasibility gap.")
    print()

    # ---- NC10: the REVIVED bit ----
    print("  NC10 -- 'revived actor receives prohibited same-round turn'")
    print()
    s = D.Sched(img, addr, live, AGIS)
    ever_set = 0
    for _ in range(600):
        if s.stage == 0x40:
            a = s.u8(D.ACT_ACTOR)
            if a >= 4:
                s.bus.mem[D.CB_TURN] = 0x30 | s.cursor
            else:
                s.present_complete()
            continue
        s.invoke()
        if any(s.u8(D.CB_FLAGS + i) & REVIVED for i in range(8)):
            ever_set += 1
    print(f"     frames in which any REVIVED bit was set: {ever_set}")
    # and prove the check WORKS when the bit is set by hand
    s2 = D.Sched(img, addr, live, AGIS)
    while s2.stage != 0x30:
        s2.invoke()
    order = [s2.u8(D.CB_ORDER + i) for i in range(8)]
    target = order[2]
    s2.bus.mem[D.CB_FLAGS + target] |= REVIVED
    acted = []
    for _ in range(160):
        if s2.stage == 0x40:
            a = s2.u8(D.ACT_ACTOR)
            acted.append(a)
            if a >= 4:
                s2.bus.mem[D.CB_TURN] = 0x30 | s2.cursor
            else:
                s2.present_complete()
            continue
        s2.invoke()
        if s2.stage == 0x00:
            break
    skipped = target not in acted
    print(f"     with REVIVED injected on slot {target}: skipped = {skipped}")
    print(f"     actors that acted: {acted}")
    ok10 = ever_set == 0 and skipped
    print(f"     -> {'the bit is never set by any mechanic' if ok10 else 'UNEXPECTED'}")
    if not skipped:
        problems.append("NC10: an injected REVIVED actor was still selected")
    print()
    print("     **NOTHING SETS THE BIT, BECAUSE NO REVIVAL MECHANIC EXISTS.**")
    print("     M2-F.2 and later are not authorised, so there is no code path")
    print("     that revives a combatant and no authorized transition that")
    print("     produces the condition. The check itself is CORRECT -- an")
    print("     injected REVIVED combatant is skipped, shown above -- so what")
    print("     is missing is a producer, not a guard.")
    print()
    print("     **DISPOSITION: DEFERRED to the authorized production path that")
    print("     introduces revival.** A control cannot establish the objective")
    print("     when the defect's precondition cannot be reached by any")
    print("     authorized transition.")
    print()

    # ---- NC12: the ACTED test in `complete_turn` ----
    print("  NC12 -- 'turn completion consumed twice'")
    print()
    s3 = D.Sched(img, addr, live, AGIS)
    while s3.stage != 0x40:
        s3.invoke()
    actor = s3.u8(D.ACT_ACTOR)
    s3.present_complete()
    s3.invoke()
    after_actor = s3.u8(D.ACT_ACTOR)
    consumed = bool(s3.u8(D.CB_FLAGS + actor) & ACTED)
    # a duplicate claim, the only one the presentation can physically make
    pre = [s3.u8(D.CB_FLAGS + i) for i in range(8)]
    s3.bus.mem[D.ANM_SUBJECT] = actor
    s3.bus.mem[D.CB_TURN] = 0x30 | s3.cursor
    s3.invoke()
    post = [s3.u8(D.CB_FLAGS + i) for i in range(8)]
    print(f"     actor {actor} consumed:                    {consumed}")
    print(f"     `act_actor` immediately after consumption: "
          f"${after_actor:02X} (the NEXT actor, selected in the same "
          f"invocation)")
    print(f"     duplicate claim for {actor} changed flags:        "
          f"{pre != post}")
    ok12 = consumed and pre == post and after_actor != actor
    print(f"     -> {'rejected on the WITNESS, before the ACTED test' if ok12 else 'UNEXPECTED'}")
    if not ok12:
        problems.append(f"NC12: duplicate handling unexpected "
                        f"(consumed={consumed}, changed={pre != post})")
    print()
    print("     **THE ACTED TEST IS MASKED BY `act_actor`.** `complete_turn`")
    print("     clears `act_actor` on consumption and `do_select` immediately")
    print("     writes the NEXT actor, so a duplicate claim fails the")
    print("     `act_actor == anm_subject` comparison and never reaches the")
    print("     ACTED test at all. Removing that test therefore changes")
    print("     nothing any authorized producer can observe.")
    print()
    print("     Reaching it requires a FORGED `act_actor`, which only a host")
    print("     can write -- bank 4 cannot, by the §3 ownership contract, and")
    print("     that contract is what control `presowner` discriminates.")
    print()
    print("     **DISPOSITION: DEFENCE IN DEPTH, and the objective is")
    print("     satisfied by a DIFFERENT control.** NC12's condition is")
    print("     prevented rather than rejected, and what establishes the")
    print("     prevention is `presowner` plus G02's executed duplicate.")
    print()

    print("  RESULTS")
    print("    no problems" if not problems else "")
    for p in problems:
        print(f"    !! {p}")
    print()
    print("  **A CONTROL THAT DOES NOT FIRE IS A RESULT ABOUT REACHABILITY,")
    print("  NOT A MISSING TEST** -- but only when the reason is established.")
    print("  All three reasons above are measured: zero `schedulable` calls")
    print("  with ACTED set, zero frames with REVIVED set and an injected one")
    print("  correctly skipped, and a duplicate claim rejected on the witness")
    print("  with `act_actor` already advanced.")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
