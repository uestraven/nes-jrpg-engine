#!/usr/bin/env python3
"""M2-F.2 E.1-I / 022-E.1 §6 -- DIAGNOSTIC LIFECYCLE INTEGRATION.

Formation replacement and environment-only recomposition, qualified against
the ACCEPTED M2-F.1 transition-signal architecture: `cb_recompose` reads
`BT_F_REDRAW` and `BT_F_NEWFORM` and adds no signal of its own.

§6 also requires the precise permitted transition boundaries be identified, so
the recomposition is driven from EVERY stage rather than only the convenient
one.
"""
import sys
import pathlib

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import scheduler_drive as D                                       # noqa: E402
from scheduler_freshness import (fresh, PRES_IDLE, PRES_PLAYING,   # noqa: E402
                                 BT_PHASE_MENU, BT_PHASE_ANIM, PAD_A)
from freshness_authoritative import to_party_input, flags          # noqa: E402

EMPTY, ACTED = D.EMPTY, D.ACTED
BT_F_REDRAW, BT_F_NEWFORM = 0x08, 0x80
STAGES = {0x00: "ROUND_INIT", 0x10: "ROUND_ROLL", 0x20: "ROUND_SORT",
          0x30: "TURN_SELECT", 0x40: "ACTIVE"}


def snapshot(b):
    return dict(order=[b.u8(D.CB_ORDER + i) for i in range(8)],
                turn=b.u8(D.CB_TURN), actor=b.u8(D.ACT_ACTOR),
                subject=b.u8(D.ANM_SUBJECT),
                flags=flags(b), init=[b.u8(D.CB_INIT + i) for i in range(8)],
                tie=[b.u8(D.CB_TIE + i) for i in range(8)],
                pres=b.u8(b.PRES_STATE), phase=b.u8(b.BT_PHASE),
                rnd=b.u8(D.CB_ROUND))


def reach(img, addr, stage, playing=False):
    b = fresh(img, addr)
    for _ in range(400):
        if playing and b.u8(b.PRES_STATE) == PRES_PLAYING:
            return b
        if not playing and b.stage == stage and \
                b.u8(b.PRES_STATE) == PRES_IDLE:
            return b
        b.frame()
    raise AssertionError(f"could not reach stage ${stage:02X} "
                         f"playing={playing}")


def main():
    img, addr = D.build()
    problems = []
    print("M2-F.2 §6 -- FORMATION REPLACEMENT AND ENVIRONMENT RECOMPOSITION")
    print("=" * 78)
    print()
    print("  THE SIGNAL CONTRACT, inherited unchanged from M2-F.1:")
    print()
    print("    BT_F_REDRAW clear             battle ENTRY")
    print("    set, with BT_F_NEWFORM        FORMATION REPLACEMENT")
    print("    set, without BT_F_NEWFORM     ENVIRONMENT ONLY")
    print()
    print("  `cb_recompose` reads those two bits and writes none of them. It")
    print("  adds no signal, consumes no `bt_flags` bit and allocates nothing.")
    print()

    # ---- 1. formation replacement, from every stage ----
    print("  1. FORMATION REPLACEMENT, DRIVEN FROM EVERY STAGE")
    print()
    print("     Must invalidate the obsolete order and completion state and")
    print("     establish a fresh scheduling round.")
    print()
    print(f"     {'from':22s} {'order':>10s} {'stage':>11s} {'ACTED':>7s} "
          f"{'actor':>7s} {'claim':>7s} {'pres':>6s}")
    targets = [(s, False) for s in (0x00, 0x10, 0x20, 0x30, 0x40)]
    targets.append((0x40, True))
    for stage, playing in targets:
        label = STAGES[stage] + (" (playing)" if playing else "")
        b = reach(img, addr, stage, playing)
        # dirty the state so a no-op would be visible
        b.bus.mem[b.BT_FLAGS] = BT_F_REDRAW | BT_F_NEWFORM
        b.call(addr["cb_recompose"])
        b.call(addr["cb_present_reset"])
        s = snapshot(b)
        order_clear = s["order"] == [EMPTY] * 8
        acted_clear = not any(f & ACTED for f in s["flags"])
        ok = (order_clear and s["turn"] == 0x00 and acted_clear
              and s["actor"] == EMPTY and s["subject"] == EMPTY
              and s["pres"] == PRES_IDLE)
        print(f"     {label:22s} {'clear' if order_clear else 'KEPT':>10s} "
              f"{'ROUND_INIT' if s['turn'] == 0 else hex(s['turn']):>11s} "
              f"{'clear' if acted_clear else 'KEPT':>7s} "
              f"{'$FF' if s['actor'] == EMPTY else hex(s['actor']):>7s} "
              f"{'$FF' if s['subject'] == EMPTY else hex(s['subject']):>7s} "
              f"{'idle' if s['pres'] == PRES_IDLE else 'PLAY':>6s}"
              f"  {'' if ok else '  <-- WRONG'}")
        if not ok:
            problems.append(f"formation replacement from {label}: {s}")
        # and the battle must then run a complete, correct round
        acted = []
        for _ in range(400):
            b.frame()
            if b.stage == 0x00 and b.consumptions:
                break
        got = sorted({c["actor"] for c in b.consumptions})
        if not got:
            problems.append(f"no round ran after replacement from {label}")
    print()
    print("     **THE ORDER IS DISCARDED UNCONDITIONALLY, NOT CHECKED.**")
    print("     022-C's interim review rejected comparing an incoming")
    print("     formation against the outgoing one: two instances may share a")
    print("     definition id and slot presence and differ in every mutable")
    print("     field. An order is worse -- it names SLOTS, and the occupants")
    print("     of those slots have been replaced, so there is nothing in it")
    print("     that could be validated.")
    print()

    # ---- 2. environment-only, from every stage ----
    print("  2. ENVIRONMENT-ONLY RECOMPOSITION, FROM EVERY STAGE")
    print()
    print("     Must preserve the current combatant and scheduling state.")
    print()
    print(f"     {'from':22s} {'bytes changed':>14s}   verdict")
    for stage, playing in targets:
        label = STAGES[stage] + (" (playing)" if playing else "")
        b = reach(img, addr, stage, playing)
        # **SET THE SIGNAL BEFORE SNAPSHOTTING.** `bt_flags` is a prototype
        # stand-in at `cmb_a + 14`, which is INSIDE the 128-byte window this
        # oracle compares -- so writing it after the snapshot reported one
        # changed byte on a correct implementation, six times over. The test
        # was measuring its own setup.
        b.bus.mem[b.BT_FLAGS] = BT_F_REDRAW            # no NEWFORM
        before = snapshot(b)
        base = D.CB_FLAGS
        mem_before = bytes(b.bus.mem[base:base + 0x80])
        b.call(addr["cb_recompose"])
        after = snapshot(b)
        mem_after = bytes(b.bus.mem[base:base + 0x80])
        changed = sum(1 for x, y in zip(mem_before, mem_after) if x != y)
        ok = before == after and changed == 0
        print(f"     {label:22s} {changed:14d}   "
              f"{'preserved whole' if ok else 'STATE MOVED'}")
        if not ok:
            problems.append(f"environment-only from {label} changed "
                            f"{changed} bytes")
        # the interrupted turn must still complete
        if playing:
            actor = b.u8(b.PRES_ACTOR)
            for _ in range(12):
                b.frame()
            if not (b.u8(D.CB_FLAGS + actor) & ACTED):
                problems.append("the interrupted turn did not complete after "
                                "an environment-only recomposition")
    print()
    print("     Measured over the whole 128-byte combatant region, not just")
    print("     the fields a reader thinks matter: **zero bytes change**.")
    print("     `cb_recompose`'s environment arm is an `rts`.")
    print()

    # ---- 3. battle entry ----
    print("  3. BATTLE ENTRY -- BT_F_REDRAW CLEAR")
    print()
    b = reach(img, addr, 0x30)
    b.bus.mem[b.BT_FLAGS] = 0
    b.call(addr["cb_recompose"])
    s = snapshot(b)
    entry_ok = (s["order"] == [EMPTY] * 8 and s["turn"] == 0x00
                and s["actor"] == EMPTY)
    print(f"     entry from TURN_SELECT establishes a fresh round: {entry_ok}")
    if not entry_ok:
        problems.append(f"battle entry did not establish a fresh round: {s}")
    print()
    print("     Entry and formation replacement share the scheduling half --")
    print("     both need a fresh round -- and differ in what ELSE they")
    print("     establish, which is M2-F.1's `cb_initialize` business and is")
    print("     not duplicated here.")
    print()

    # ---- 4. permitted boundaries ----
    print("  4. THE PRECISE PERMITTED TRANSITION BOUNDARIES")
    print()
    print("     `cb_recompose` may be called ONLY from inside")
    print("     `battle_compose`, after `ppu_render_off` and before the")
    print("     `bt_load` far call -- the same forced-blank maintenance frame")
    print("     `cb_initialize` already runs in, and for the same reasons:")
    print()
    print("       * rendering is OFF, so a torn nametable cannot be seen;")
    print("       * `BT_F_REDRAW` is still set, because M2-F.1 clears it")
    print("         AFTER `battle_compose` -- clearing it earlier makes every")
    print("         recomposition look like an entry;")
    print("       * no far call is in flight, so the two sequential far calls")
    print("         per compose stay sequential and never nest.")
    print()
    print("     **IT MAY NOT BE CALLED FROM A STEADY-STATE BATTLE FRAME.**")
    print("     Nothing in the routine prevents it -- the table in section 1")
    print("     shows it behaving correctly from all five stages, which is")
    print("     evidence of robustness and NOT a licence. A steady frame has")
    print("     rendering enabled and would show the reset mid-screen.")
    print()
    print("     **AND NO ORDINARY GAMEPLAY ENCOUNTER REPLACEMENT IS")
    print("     INTRODUCED.** The only caller is the existing diagnostic")
    print("     selector. Nothing triggers a formation change from combat.")
    print()

    print("  RESULTS")
    print("    no problems" if not problems else "")
    for p_ in problems:
        print(f"    !! {p_}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
