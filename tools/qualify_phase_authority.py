#!/usr/bin/env python3
"""022-E.1 corrective supplement -- F16 ownership, F18 reachable transitions,
F27/NC19 phase-sensitive far-call assertions.

Three things the universal checks cannot establish:

  * that bank 4 cannot FORGE a selection -- `act_actor` write authority,
    instrumented per write by the bank executing in window A;
  * which (bt_phase, scheduler stage) pairs are actually REACHABLE after the
    controllers were reconciled, and that none is contradictory;
  * that an ORDINARY INTERACTIVE frame makes ONE far call. A universal
    two-call ceiling cannot establish that: a frame that made two would pass
    it while violating the scene-level convention.
"""
import argparse
import pathlib
import sys
from collections import Counter

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import maplib                                                   # noqa: E402
from nesemu.nes import BUTTON_A, BUTTON_SELECT, NES             # noqa: E402

OFF, ENTER, MENU, SUBMENU, TARGET, ANIM, EXIT = range(7)
PHASE = {OFF: "OFF", ENTER: "ENTER", MENU: "MENU", SUBMENU: "SUBMENU",
         TARGET: "TARGET", ANIM: "ANIM", EXIT: "EXIT"}
STAGE = {0x00: "ROUND_INIT", 0x10: "ROUND_ROLL", 0x20: "ROUND_SORT",
         0x30: "TURN_SELECT", 0x40: "ACTIVE"}
PTY_MAX, CB_MAX, ACTED = 4, 8, 0x10


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rom", required=True)
    ap.add_argument("--map", required=True)
    ap.add_argument("--dbg", required=True)
    ap.add_argument("--frames", type=int, default=900)
    a = ap.parse_args()
    sym = maplib.symbols(a.map, a.dbg)
    problems, checks = [], []

    def check(n, title, ok, detail):
        checks.append((n, title, ok))
        print(f"  A{n:02d}. {title}")
        print(f"       {detail}")
        print(f"       -> {'PASS' if ok else 'FAIL'}")
        print()
        if not ok:
            problems.append(f"A{n:02d} {title}: {detail}")

    print("M2-F.2 -- OWNERSHIP, REACHABLE PHASES, PHASE-SENSITIVE FAR CALLS")
    print("=" * 78)
    print()

    nes = NES(str(a.rom))
    nes.reset()
    nes.run_frames(40)
    u = lambda n, o=0: nes.cpu_read(sym[n] + o)       # noqa: E731

    def press(mask, s=200):
        nes.set_buttons(0, mask)
        for _ in range(s):
            nes.run_frames(1)
            if u("pad1") == mask:
                break
        nes.run_frames(3)
        nes.set_buttons(0, 0)
        for _ in range(s):
            nes.run_frames(1)
            if u("pad1") == 0:
                break
        nes.run_frames(2)

    press(BUTTON_SELECT | BUTTON_A)
    ok = False
    for _ in range(900):
        nes.run_frames(1)
        if u("fade_level") == 0 and u("bt_phase") != OFF and u("cb_turn"):
            ok = True
            break
    if not ok:
        print("  !! the battle did not start")
        return 1

    # instrument writes to act_actor and anm_subject, by bank
    act_addr, sub_addr = sym["act_actor"], sym["anm_subject"]
    far_call, cb_entry = sym["far_call"], sym["cb_entry"]
    w_act, w_sub = Counter(), Counter()
    orig = nes.cpu_write

    def traced(addr, val):
        if addr in (act_addr, sub_addr):
            pc = nes.cpu.pc
            if 0x8000 <= pc < 0xA000:
                who = nes.mapper.prg_bank_for(0x8000)
            elif pc >= 0xC000:
                who = "fixed"
            else:
                who = "other"
            (w_act if addr == act_addr else w_sub)[who] += 1
        return orig(addr, val)

    nes.cpu_write = traced

    pairs = Counter()
    farcalls = Counter()           # phase-class -> Counter(far calls)
    bank5 = {}                     # phase-class -> Counter(bank-5 entries)
    frames = 0
    pressed_last = False
    while frames < a.frames:
        stage = u("cb_turn") & 0xF0
        ph = u("bt_phase")
        actor = u("act_actor")
        pairs[(ph, stage)] += 1
        if stage == 0x40 and actor < PTY_MAX and ph in (MENU, SUBMENU, TARGET):
            klass = "ordinary interactive"
        elif ph == ANIM:
            klass = "outstanding playback"
        elif stage < 0x40:
            klass = "scheduler frame"
        else:
            klass = "enemy placeholder"
        # **A RELEASE FRAME IS MANDATORY BETWEEN CONFIRMATIONS.** The first
        # version set A whenever a selection phase was up and cleared it only
        # after the frame walk -- so the next iteration set it again and the
        # button was held CONTINUOUSLY, producing exactly one edge. The run
        # then sat in TARGET for 692 of 700 frames: ANIM never occurred, two
        # of the four phase classes were never observed, and the far-call
        # invariant passed on almost no evidence. This project's own input
        # analysis says a held button yields one edge; the harness has to
        # obey it too.
        want_press = (stage == 0x40 and actor < PTY_MAX
                      and ph in (MENU, SUBMENU, TARGET) and not pressed_last)
        nes.set_buttons(0, BUTTON_A if want_press else 0)
        pressed_last = want_press
        fi = nes.frame
        calls = 0
        entries5 = 0
        while nes.frame == fi:
            pc = nes.cpu.pc
            if pc == far_call:
                calls += 1
            if pc == cb_entry and nes.mapper.prg_bank_for(0x8000) == 5:
                entries5 += 1
            nes.step_instruction()
        # **CLASSIFY BY WHAT THE FRAME DID, AND EXEMPT TRANSITIONS.** If the
        # stage changed during the frame the publication landed inside it, so
        # the conditional dispatch legitimately ran afterwards. The project's
        # established pattern -- `measure_combat_lifecycle.py` -- puts a frame
        # that changed mid-frame in its own class and counts it as neither.
        if (u("cb_turn") & 0xF0) != stage:
            klass = "stage transition"
        farcalls.setdefault(klass, Counter())[calls] += 1
        bank5.setdefault(klass, Counter())[entries5] += 1
        frames += 1
    nes.cpu_write = orig

    # ---- A01 act_actor authority ----
    from_b4 = w_act.get(4, 0)
    check(1, "F16 -- bank 4 cannot forge a selection",
          sum(w_act.values()) > 0 and from_b4 == 0,
          f"writes to `act_actor` by the bank executing in window A: "
          f"{dict(w_act)}. **Writes from bank 4: {from_b4}.** Writes to "
          f"`anm_subject`: {dict(w_sub)} -- bank 4 writes the CLAIM and only "
          f"the claim. That split is what prevents stale publication: the "
          f"presentation can assert whom it finished, never who is current, "
          f"so a claim that no longer matches is refused on the witness")

    # ---- A02 reachable (phase, stage) pairs ----
    print("  A02. F18 -- the reachable (bt_phase, scheduler stage) pairs")
    print()
    print(f"       {'bt_phase':10s} {'stage':12s} {'frames':>7s}")
    bad = []
    for (ph, st), n in sorted(pairs.items(), key=lambda kv: -kv[1]):
        note = ""
        # a contradiction: the presentation animating while the scheduler
        # believes no actor is published
        if ph == ANIM and st < 0x40:
            note = "  <-- CONTRADICTORY"
            bad.append((ph, st, n))
        print(f"       {PHASE.get(ph, ph):10s} {STAGE.get(st, hex(st)):12s} "
              f"{n:7d}{note}")
    print()
    saw_anim = any(ph == ANIM for ph, _st in pairs)
    checks.append((2, "F18 reachable phases", not bad and saw_anim))
    if not saw_anim:
        problems.append("A02 the ANIM phase never occurred, so the "
                        "'ANIM only with ACTIVE' claim is vacuous")
    print(f"       {len(pairs)} distinct pairs observed over {frames} frames; "
          f"contradictory pairs **{len(bad)}**; ANIM observed "
          f"**{saw_anim}**")
    print(f"       -> {'PASS' if (not bad and saw_anim) else 'FAIL'}")
    print()
    if bad:
        problems.append(f"A02 contradictory (phase, stage) pairs: {bad}")
    print("       ANIM can only coexist with ACTIVE: the publication that")
    print("       ends an animation is the same write that leaves stage 4, so")
    print("       a playback running while the scheduler thinks nothing is")
    print("       published would mean two authorities again.")
    print()

    # ---- A03 phase-sensitive far-call counts ----
    print("  A03. F27/NC19 -- BANK-5 ENTRIES PER FRAME, BY PHASE CLASS")
    print()
    print("       **TOTAL FAR CALLS PER FRAME CANNOT EXPRESS THE INVARIANT,")
    print("       AND THE FIRST VERSION TRIED.** A scene call that begins just")
    print("       before a frame boundary is counted in the next frame's walk,")
    print("       so consecutive playback frames read 0 then 2 while the stage")
    print("       never changed -- the pair totals two and averages one. And a")
    print("       frame in which the publication lands mid-frame legitimately")
    print("       dispatches the scheduler afterwards.")
    print()
    print("       What §4 actually asks is that the scheduler is NOT")
    print("       dispatched while the presentation owns the frame. BANK-5")
    print("       ENTRIES answer that exactly and are immune to the scene")
    print("       call's boundary drift.")
    print()
    print(f"       {'class':20s} {'frames':>7s}  bank-5 entries  far calls")
    viol = []
    unobserved = []
    for klass in ("ordinary interactive", "outstanding playback",
                  "scheduler frame", "enemy placeholder",
                  "stage transition"):
        c5 = bank5.get(klass)
        cf = farcalls.get(klass)
        if not c5:
            print(f"       {klass:20s} {'0':>7s}  **NOT OBSERVED**")
            unobserved.append(klass)
            continue
        tot = sum(c5.values())
        d5 = ", ".join(f"{k}x{v}" for k, v in sorted(c5.items()))
        df = ", ".join(f"{k}x{v}" for k, v in sorted(cf.items()))
        print(f"       {klass:20s} {tot:7d}  {d5:14s}  {df}")
        if klass in ("ordinary interactive", "outstanding playback"):
            bad5 = {k: v for k, v in c5.items() if k != 0}
            if bad5:
                viol.append((klass, bad5))
        if klass == "scheduler frame":
            none5 = {k: v for k, v in c5.items() if k == 0}
            if none5:
                viol.append((klass, "no bank-5 entry on a scheduler frame"))
    print()
    required = {"ordinary interactive", "outstanding playback",
                "scheduler frame"}
    missing_classes = sorted(required & set(unobserved))
    ok3 = not viol and not missing_classes
    checks.append((3, "F27 phase-sensitive bank-5 dispatch", bool(ok3)))
    print(f"       -> {'PASS' if ok3 else 'FAIL'}")
    if viol:
        problems.append(f"A03 phase-sensitive dispatch violated: {viol}")
    if missing_classes:
        problems.append(f"A03 phase classes never observed, so the invariant "
                        f"is unestablished for them: {missing_classes}")
    print()
    print("       **A UNIVERSAL CEILING STILL CANNOT ESTABLISH THIS.** An")
    print("       ordinary interactive frame and an outstanding-playback frame")
    print("       must make ZERO bank-5 entries; a scheduler frame must make")
    print("       at least one. A universal 'at most two far calls' is")
    print("       satisfied by a frame that dispatches the scheduler while a")
    print("       playback is outstanding, which is the defect.")
    print()

    print("  RESULTS")
    passed = sum(1 for _n, _t, ok in checks if ok)
    print(f"    {passed} of {len(checks)} checks pass")
    for p_ in problems:
        print(f"    !! {p_}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
