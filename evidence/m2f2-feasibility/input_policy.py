#!/usr/bin/env python3
"""M2-F.2 E.1-B Q3 / 022-E.1 §5 -- THE INPUT POLICY, IMPLEMENTED AND MEASURED.

`cb_input` in `scheduler_e1g.s`. Seven requirements, each exercised through
the real frame order -- input, presentation, scheduler -- rather than by
calling the routine in isolation.
"""
import sys
import pathlib

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import scheduler_drive as D                                       # noqa: E402
from scheduler_freshness import (Battle, fresh, PRES_IDLE,         # noqa: E402
                                 PRES_PLAYING, BT_PHASE_MENU,
                                 BT_PHASE_ANIM, PAD_A, PAD_B,
                                 PAD_SELECT, PAD_START)
from freshness_authoritative import to_party_input, flags          # noqa: E402

EMPTY = D.EMPTY
ACTED = D.ACTED
BT_F_EXIT = 0x04
PAD_UP, PAD_DOWN, PAD_LEFT, PAD_RIGHT = 0x08, 0x04, 0x02, 0x01
DIRS = PAD_UP | PAD_DOWN | PAD_LEFT | PAD_RIGHT


def main():
    img, addr = D.build()
    problems, results = [], []

    def check(n, title, ok, detail):
        results.append((n, title, ok))
        print(f"  I{n:02d}. {title}")
        print(f"       {detail}")
        print(f"       -> {'PASS' if ok else 'FAIL'}")
        print()
        if not ok:
            problems.append(f"I{n:02d} {title}: {detail}")

    print("M2-F.2 Q3 / §5 -- INPUT POLICY")
    print("=" * 78)
    print()

    # ---- I01 ordinary interactive responsiveness ----
    b = fresh(img, addr)
    actor = to_party_input(b)
    acc0 = b.u8(b.IN_ACCEPT)
    b.frame(pad=PAD_A)
    responsive = (b.u8(b.BT_PHASE) == BT_PHASE_ANIM
                  and b.u8(b.IN_ACCEPT) == acc0 + 1)
    check(1, "ordinary interactive input responsiveness",
          responsive,
          f"an A edge in PARTY_INPUT for actor {actor} moved the phase to "
          f"ANIM in the SAME frame and counted one accepted edge "
          f"({b.u8(b.IN_ACCEPT)} total)")

    # ---- I02 discarded noninteractive edges ----
    cases = []
    for label, reach in (
            ("ROUND_ROLL", lambda s: s.stage == 0x10),
            ("ROUND_SORT", lambda s: s.stage == 0x20),
            ("TURN_SELECT", lambda s: s.stage == 0x30),
            ("enemy placeholder",
             lambda s: s.stage == 0x40 and s.u8(D.ACT_ACTOR) >= 4)):
        b = fresh(img, addr)
        for _ in range(200):
            if reach(b):
                break
            b.frame(pad=0)
        else:
            problems.append(f"could not reach {label}")
            continue
        pre_phase = b.u8(b.BT_PHASE)
        pre_flags = flags(b)
        d0 = b.u8(b.IN_DISCARD)
        a0 = b.u8(b.IN_ACCEPT)
        b.bus.mem[b.PAD_CUR] = PAD_A | DIRS
        b.call(addr["cb_input"])
        cases.append((label,
                      b.u8(b.IN_DISCARD) - d0,
                      b.u8(b.IN_ACCEPT) - a0,
                      b.u8(b.BT_PHASE) == pre_phase,
                      pre_flags == flags(b)))
    ok = all(d == 1 and a == 0 and ph and fl for _l, d, a, ph, fl in cases)
    detail = "; ".join(f"{l}: discarded {d}, accepted {a}"
                       for l, d, a, _p, _f in cases)
    check(2, "discarded noninteractive directional and confirmation edges",
          ok and len(cases) == 4,
          f"A plus all four directions pressed in each noninteractive phase. "
          f"{detail}. No phase changed and no flag byte moved")

    # ---- I03 held button across a phase boundary ----
    b = fresh(img, addr)
    for _ in range(200):
        if b.stage == 0x10:
            break
        b.frame(pad=0)
    a0 = b.u8(b.IN_ACCEPT)
    held = 0
    reached = None
    for _ in range(200):
        # A is held DOWN continuously from a noninteractive phase onward
        b.frame(pad=PAD_A)
        held += 1
        if (b.stage == 0x40 and b.u8(D.ACT_ACTOR) < 4):
            # **ONE MORE FRAME, AND THE FIRST VERSION DID NOT TAKE IT.**
            # `cb_input` runs BEFORE the scheduler in a frame, so on the frame
            # the scheduler reaches ACTIVE the input was polled while the
            # stage was still TURN_SELECT -- noninteractive. The first
            # genuinely interactive poll is the NEXT frame, and that is where
            # a replayed edge would fire. Checking at arrival reported the
            # `inputreplay` control as NOT PROVEN while the defect was
            # present and working exactly as described.
            b.frame(pad=PAD_A)
            held += 1
            reached = b.u8(b.BT_PHASE)
            break
    confirmed = reached == BT_PHASE_ANIM
    check(3, "held-button behaviour across phase boundaries",
          reached is not None and not confirmed
          and b.u8(b.IN_ACCEPT) == a0,
          f"A held down for {held} frames spanning ROLL -> SORT -> SELECT -> "
          f"PARTY_INPUT: on arrival the phase is "
          f"{'ANIM -- CONFIRMED' if confirmed else 'still MENU'} and "
          f"{b.u8(b.IN_ACCEPT) - a0} edges were accepted. **THE EDGE WAS "
          f"CONSUMED BY THE DISCARD**, which is why holding a button through "
          f"a transition does not act on arrival")

    # ---- I04 no stale confirmation replay ----
    b = fresh(img, addr)
    actor = to_party_input(b)
    b.frame(pad=PAD_A)                      # confirm -> ANIM
    a1 = b.u8(b.IN_ACCEPT)
    extra = 0
    for _ in range(12):                     # hold A through the whole playback
        b.frame(pad=PAD_A)
    next_actor = b.u8(D.ACT_ACTOR)
    replayed = b.u8(b.IN_ACCEPT) - a1
    phase_now = b.u8(b.BT_PHASE)
    check(4, "no stale confirmation replay",
          replayed == 0,
          f"A held continuously across the playback and into the next actor "
          f"({next_actor}): {replayed} further edges accepted, phase "
          f"{'ANIM' if phase_now == BT_PHASE_ANIM else 'MENU'}. A release is "
          f"required before another confirmation can be made")

    # ---- I05 inert former actor-selection input ----
    b = fresh(img, addr)
    actor = to_party_input(b)
    snapshot = (b.u8(D.ACT_ACTOR), b.u8(b.BT_PHASE), b.u8(D.CB_TURN),
                b.u8(b.IN_ACCEPT), b.u8(b.IN_DISCARD), flags(b))
    for _ in range(6):
        b.bus.mem[b.PAD_CUR] = PAD_SELECT
        b.call(addr["cb_input"])
        b.bus.mem[b.PAD_CUR] = 0
        b.call(addr["cb_input"])
    after = (b.u8(D.ACT_ACTOR), b.u8(b.BT_PHASE), b.u8(D.CB_TURN),
             b.u8(b.IN_ACCEPT), b.u8(b.IN_DISCARD), flags(b))
    check(5, "inert former actor-selection input",
          snapshot == after,
          f"SELECT pressed and released six times in PARTY_INPUT changed "
          f"nothing at all -- not the actor, the phase, the cursor, or even "
          f"the accepted/discarded counters. **IT IS INERT, NOT DISCARDED**: "
          f"under a scheduler the actor is chosen by initiative, so the M2-D "
          f"member-cycling input must do nothing rather than something "
          f"harmless-looking")

    # ---- I06 diagnostic START exit from every phase ----
    phases = []
    for label, reach in (
            ("ROUND_INIT", lambda s: s.stage == 0x00),
            ("ROUND_ROLL", lambda s: s.stage == 0x10),
            ("ROUND_SORT", lambda s: s.stage == 0x20),
            ("TURN_SELECT", lambda s: s.stage == 0x30),
            ("PARTY_INPUT", lambda s: s.stage == 0x40
             and s.u8(D.ACT_ACTOR) < 4
             and s.u8(s.BT_PHASE) != BT_PHASE_ANIM),
            ("PLAYBACK", lambda s: s.u8(s.PRES_STATE) == PRES_PLAYING),
            ("enemy placeholder", lambda s: s.stage == 0x40
             and s.u8(D.ACT_ACTOR) >= 4)):
        b = fresh(img, addr)
        for _ in range(300):
            if reach(b):
                break
            b.frame()
        else:
            phases.append((label, None))
            continue
        b.bus.mem[b.BT_FLAGS] = 0
        b.bus.mem[b.PAD_CUR] = PAD_START
        b.call(addr["cb_input"])
        phases.append((label, bool(b.u8(b.BT_FLAGS) & BT_F_EXIT)))
    ok = all(v is True for _l, v in phases)
    check(6, "diagnostic START exit, from every phase",
          ok and len(phases) == 7,
          "; ".join(f"{l}: {'set' if v else 'NOT SET' if v is not None else 'unreachable'}"
                    for l, v in phases)
          + ". START is tested FIRST and unconditionally, so a prototype "
            "cannot be wedged in a phase that refuses to release it")

    # ---- I07 playback input isolation ----
    b = fresh(img, addr)
    actor = to_party_input(b)
    b.frame(pad=PAD_A)
    b.frame(pad=0)
    assert b.u8(b.PRES_STATE) == PRES_PLAYING
    pre = (b.u8(b.BT_PHASE), b.u8(b.PRES_LEFT), b.u8(D.ACT_ACTOR), flags(b))
    a0, d0 = b.u8(b.IN_ACCEPT), b.u8(b.IN_DISCARD)
    b.bus.mem[b.PAD_CUR] = PAD_A | PAD_B | DIRS
    b.call(addr["cb_input"])
    post = (b.u8(b.BT_PHASE), b.u8(b.PRES_LEFT), b.u8(D.ACT_ACTOR), flags(b))
    check(7, "playback input isolation",
          pre == post and b.u8(b.IN_ACCEPT) == a0
          and b.u8(b.IN_DISCARD) == d0 + 1,
          f"A, B and all four directions pressed during playback: the phase, "
          f"the frames remaining, the actor and every flag byte are "
          f"unchanged, 0 edges accepted and 1 discarded. **B IS NOT A "
          f"CANCEL HERE** -- once playback has begun there is nothing left to "
          f"cancel, and accepting it would create a completion with no "
          f"episode")

    # ---- complete-frame behaviour ----
    print("=" * 78)
    print("  COMPLETE-FRAME BEHAVIOUR (§5 requires it recorded)")
    print()
    print("     Every frame charged whole: `cb_input` + `cb_present` +")
    print("     `cb_schedule`, plus TWO far calls at 149 cycles each, because")
    print("     the scene and the scheduler are in different banks.")
    print()
    worst = {}
    b = fresh(img, addr)
    for n in range(1200):
        stage = b.stage
        phase = ("PLAYBACK" if b.u8(b.PRES_STATE) == PRES_PLAYING
                 else {0x00: "ROUND_INIT", 0x10: "ROUND_ROLL",
                       0x20: "ROUND_SORT", 0x30: "TURN_SELECT"}.get(
                           stage, "PARTY_INPUT" if b.u8(D.ACT_ACTOR) < 4
                           else "ENEMY_PLACEHOLDER"))
        c = 0
        interactive = (stage == 0x40 and b.u8(D.ACT_ACTOR) < 4
                       and b.u8(b.BT_PHASE) != BT_PHASE_ANIM)
        pad = PAD_A if (interactive and b.u8(b.PAD_PREV) == 0) else 0
        b.bus.mem[b.PAD_CUR] = pad
        for routine in ("cb_input", "cb_present"):
            cpu, bus = b.cpu, b.bus
            cpu.sp = 0xFD
            bus.mem[0x01FE], bus.mem[0x01FF] = 0xFE, 0xFF
            cpu.pc = addr[routine]
            cpu.p = D.cpu_mod.FLAG_U
            for _ in range(200000):
                c += cpu.step()
                if cpu.pc == 0xFFFF:
                    break
        if b.u8(D.CB_TURN) < 0x40:
            cpu, bus = b.cpu, b.bus
            cpu.sp = 0xFD
            bus.mem[0x01FE], bus.mem[0x01FF] = 0xFE, 0xFF
            cpu.pc = addr["cb_schedule"]
            cpu.p = D.cpu_mod.FLAG_U
            for _ in range(200000):
                c += cpu.step()
                if cpu.pc == 0xFFFF:
                    break
        b.observe_order()
        if c > worst.get(phase, (0,))[0]:
            worst[phase] = (c, n)
    print(f"     {'phase':20s} {'worst frame':>12s} {'+2 far calls':>14s}")
    overall = 0
    for ph, (c, _n) in sorted(worst.items(), key=lambda kv: -kv[1][0]):
        overall = max(overall, c)
        print(f"     {ph:20s} {c:12,d} {c + 298:14,d}")
    print()
    print(f"     WORST COMPLETE FRAME OF THE SCHEDULED WORK: {overall:,} "
          f"cycles,")
    print(f"     {overall + 298:,} with both far calls.")
    print()
    print("     **THIS IS THE SCHEDULED WORK ONLY AND IS NOT A FRAME BUDGET.**")
    print("     It excludes the NMI, the presentation's actual drawing, the")
    print("     queue drain, OAM and everything exploration does. §8 forbids")
    print("     combining it with historical sampled idle measurements as")
    print("     though those were allowances, and F29 stays BLOCKED until an")
    print("     integrated build measures a real frame.")
    print()

    print("  RESULTS")
    passed = sum(1 for _n, _t, ok in results if ok)
    print(f"    {passed} of {len(results)} input-policy requirements pass")
    for p_ in problems:
        print(f"    !! {p_}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
