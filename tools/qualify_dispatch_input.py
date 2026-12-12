#!/usr/bin/env python3
"""Controller-edge qualification for the 022-B.3 dispatchers.

THE PRIMARY ACCEPTANCE CONCERN, and the reason it needs its own oracle:
`input_poll` runs in the NMI and rewrites `pad1_new` every frame, so a
controller edge survives exactly ONE frame. A dispatcher that sends a frame to
bank 5 does not run `bt_input` on that frame -- so an edge made there is gone
before the presentation can read it, unless something latches it.

WHAT IS MEASURED, per build, with IDENTICAL deterministic sequences:

  lost        a single-frame press that produced NO response within the bound
  duplicated  a single press that moved the cursor TWO positions
  deferred    a press during non-interactive playback that fired LATER
              (distinguished from intentional rejection, which fires never)
  latency     frames from the press frame to the observed response

THE RESPONSE ORACLE IS THE CURSOR, NOT A FLAG. `bt_cmd` is what a directional
press is *for*, it advances by exactly one per edge and wraps at
BT_CMD_COUNT -- so "moved by 2" is a duplicate and "moved by 0" is a loss,
both unambiguous. A flag-reading oracle would miss both: this project has
already shipped a cursor that navigated correctly and drew nothing.

SINGLE-FRAME PRESSES ARE EXACTLY ONE FRAME. set_buttons, run one frame, clear
-- so `input_poll` sees one press and one release and produces exactly one
edge. A multi-frame hold would make a lost edge indistinguishable from a slow
one.

PRESSES ARE ALIGNED TO THE DISPATCH PHASE where the build has one. Candidate A
alternates on bt_flags bit 7, so each trial is run twice: once on a frame the
presentation will run, once on a frame it will not. That alignment is the whole
experiment -- an unaligned average would hide a 50% loss rate behind a 50% pass
rate.

Production-authentic: the ROMs are unmodified, no state is injected, no
emulated memory is written. Input only.
"""
import argparse
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import maplib                                                   # noqa: E402
import measure_battle_frame as mbf                              # noqa: E402
from nesemu.nes import (BUTTON_A, BUTTON_B, BUTTON_DOWN, BUTTON_LEFT,  # noqa
                        BUTTON_RIGHT, BUTTON_SELECT, BUTTON_START,
                        BUTTON_UP)

REPO = HERE.parent
BT_CMD_COUNT = 6
PHASE_MENU, PHASE_SUBMENU, PHASE_TARGET, PHASE_ANIM = 2, 3, 4, 5
RESPONSE_BOUND = 8      # frames. Generous: the worst candidate costs 1.


class Probe(mbf.BattleFrame):
    def settle_to_menu(self, limit=12):
        """-> True once bt_phase is MENU.

        `bt_input` handles START only in the MENU branch, and several trials
        need a known phase. B cancels back one level.
        """
        for _ in range(limit):
            if self.phase() == PHASE_MENU:
                return True
            self.press_mask(BUTTON_B)
            for _ in range(30):
                self.nes.run_frames(1)
                if self.phase() == PHASE_MENU:
                    return True
        return self.phase() == PHASE_MENU

    def reach_battle(self, tap_during_fade=False):
        self.press_mask(BUTTON_SELECT | BUTTON_A)
        if tap_during_fade:
            # INPUT AT AN ENTRY/FADE BOUNDARY. `input_poll` does not run
            # during the forced-blank composition, so `pad1` keeps a stale
            # value across it -- the trap H.selectMap records. A tap here must
            # not arrive as a cursor move once the scene is live.
            for _ in range(6):
                self.tap(BUTTON_DOWN)
                self.nes.run_frames(2)
        for _ in range(400):
            self.nes.run_frames(1)
            if self.phase() not in (0, 1) and self.u8("fade_level") == 0:
                break
        else:
            return False
        # let any entry message expire so a trial is not racing it
        for _ in range(240):
            self.nes.run_frames(1)
            if self.u8("bt_timer") == 0:
                break
        return self.settle_to_menu()

    def dispatch_bit(self):
        """-> bit 7 of bt_flags, Candidate A's alternation state, else None."""
        return (self.u8("bt_flags") >> 7) & 1

    def tap(self, mask):
        """Press for EXACTLY one frame. -> the frame's dispatch bit."""
        bit = self.dispatch_bit()
        self.nes.set_buttons(0, mask)
        self.nes.run_frames(1)
        self.nes.set_buttons(0, 0)
        return bit

    def wait_cmd_change(self, before, bound=RESPONSE_BOUND):
        """-> (frames, after) for the first observed cursor change, or (None, after)."""
        for i in range(1, bound + 1):
            self.nes.run_frames(1)
            now = self.u8("bt_cmd")
            if now != before:
                return i, now
        return None, self.u8("bt_cmd")


def delta(before, after):
    return (after - before) % BT_CMD_COUNT


def trial_single_taps(p, mask, trials, align=None):
    """Single-frame taps, optionally only on frames with a given dispatch bit."""
    lost = dup = 0
    lat = []
    done = 0
    guard = 0
    while done < trials and guard < trials * 20:
        guard += 1
        if align is not None and p.dispatch_bit() != align:
            p.nes.run_frames(1)
            continue
        before = p.u8("bt_cmd")
        p.tap(mask)
        frames, after = p.wait_cmd_change(before)
        d = delta(before, after)
        if frames is None or d == 0:
            lost += 1
        elif d >= 2:
            dup += 1
        else:
            lat.append(frames)
        done += 1
        p.nes.run_frames(2)
    return lost, dup, lat, done


def trial_rapid(p, mask, n=10):
    """n single-frame taps back to back, one idle frame between.

    The cursor must advance by EXACTLY n (mod 6). Counting net displacement
    rather than per-tap response is what catches a coalescing latch: a latch
    that folds two presses of the SAME button into one edge loses a step, and
    no single-tap test can see it.
    """
    before = p.u8("bt_cmd")
    for _ in range(n):
        p.tap(mask)
        p.nes.run_frames(1)
    p.nes.run_frames(RESPONSE_BOUND)
    after = p.u8("bt_cmd")
    want = n % BT_CMD_COUNT
    got = delta(before, after)
    # n MUST NOT BE A MULTIPLE OF BT_CMD_COUNT. The first version used 12,
    # and 12 mod 6 is 0 -- so "moved 0, want 0" passed identically whether
    # twelve edges were delivered or NONE were. Vacuous, and exactly the shape
    # this project keeps finding. 10 mod 6 = 4, which no amount of loss
    # produces by accident.
    assert n % BT_CMD_COUNT != 0, "rapid-tap count must not be a multiple of 6"
    return got, want


def trial_held(p, mask, frames=40):
    """A held direction. The baseline repeats or does not; both candidates
    must behave the SAME as the baseline, which is what is reported."""
    before = p.u8("bt_cmd")
    p.nes.set_buttons(0, mask)
    for _ in range(frames):
        p.nes.run_frames(1)
    p.nes.set_buttons(0, 0)
    p.nes.run_frames(RESPONSE_BOUND)
    return delta(before, p.u8("bt_cmd"))


def trial_playback_input(p):
    """Press during non-interactive playback.

    DISTINGUISHES INTENTIONAL REJECTION FROM INCORRECT DEFERRAL. Rejected
    input fires NEVER; deferred input fires LATE. Both look like "no response
    this frame", which is why the trial watches for a change long after the
    press.
    """
    # drive into ANIM: choose ATTACK and confirm a target
    for _ in range(6):
        if p.phase() == PHASE_ANIM:
            break
        p.tap(BUTTON_A)
        p.nes.run_frames(6)
    if p.phase() != PHASE_ANIM:
        return None
    before = p.u8("bt_cmd")
    p.tap(BUTTON_DOWN)
    # watch well past the animation
    fired_at = None
    for i in range(1, 200):
        p.nes.run_frames(1)
        if p.u8("bt_cmd") != before:
            fired_at = i
            break
    return fired_at


def run_build(rom, label):
    sym = maplib.symbols(REPO / "build/jrpg-engine-demo.map",
                         REPO / "build/jrpg-engine-demo.dbg")
    # ---- boundary trial first, on its own session ----
    pb = Probe(rom, sym)
    boundary = None
    if pb.reach_battle(tap_during_fade=True):
        pb.settle_to_menu()
        c0 = pb.u8("bt_cmd")
        for _ in range(12):
            pb.nes.run_frames(1)
        boundary = (c0 == pb.u8("bt_cmd"))

    p = Probe(rom, sym)
    if not p.reach_battle():
        print(f"  {label}: FAILED to reach the battle MENU -- no figures")
        return None
    out = {"label": label}

    # --- single-frame taps, unaligned -------------------------------------
    lost, dup, lat, n = trial_single_taps(p, BUTTON_DOWN, 24)
    out["taps"] = (n, lost, dup, lat)

    # --- the same, aligned to each dispatch phase -------------------------
    aligned = {}
    for bit in (0, 1):
        p.settle_to_menu()
        l2, d2, la2, n2 = trial_single_taps(p, BUTTON_DOWN, 12, align=bit)
        aligned[bit] = (n2, l2, d2, la2)
    out["aligned"] = aligned

    # --- A and B single frame --------------------------------------------
    p.settle_to_menu()
    ph = p.phase()
    p.tap(BUTTON_A)
    p.nes.run_frames(RESPONSE_BOUND)
    out["a_press"] = (ph, p.phase())
    p.settle_to_menu()

    # --- rapid successive, release/repress, reversal ----------------------
    p.settle_to_menu()
    out["rapid"] = trial_rapid(p, BUTTON_DOWN, 10)
    p.settle_to_menu()
    out["held"] = trial_held(p, BUTTON_DOWN)
    p.settle_to_menu()
    before = p.u8("bt_cmd")
    p.tap(BUTTON_DOWN); p.nes.run_frames(3)
    p.tap(BUTTON_UP); p.nes.run_frames(RESPONSE_BOUND)
    out["reversal"] = delta(before, p.u8("bt_cmd"))      # down then up -> 0
    p.settle_to_menu()
    before = p.u8("bt_cmd")
    p.tap(BUTTON_DOWN | BUTTON_A); p.nes.run_frames(RESPONSE_BOUND)
    out["simultaneous"] = (delta(before, p.u8("bt_cmd")), p.phase())
    p.settle_to_menu()

    # --- input during playback -------------------------------------------
    out["playback"] = trial_playback_input(p)
    # DID PLAYBACK ACTUALLY FINISH? Candidate B's first draft hung in ANIM
    # with bt_timer frozen, and every later figure in this report was a
    # measurement of a scene that had stopped. Assert the phase left ANIM.
    left = False
    for _ in range(300):
        p.nes.run_frames(1)
        if p.phase() != PHASE_ANIM:
            left = True
            break
    out["anim_completed"] = left
    p.settle_to_menu()

    # --- exit, and input across the exit boundary ------------------------
    p.nes.set_buttons(0, BUTTON_START)
    for _ in range(180):
        p.nes.run_frames(1)
        if p.u8("pad1") != 0:
            break
    p.nes.run_frames(3)
    p.nes.set_buttons(0, 0)
    exited = False
    for _ in range(600):
        p.nes.run_frames(1)
        if p.phase() == 0:
            exited = True
            break
    out["boundary"] = boundary
    out["exited"] = exited
    # --- BOUNDARY INPUT: a press during the exit must not leak into
    # --- exploration as an interaction. `battle_restore` clears
    # --- `act_pending`, and this is the oracle for that still holding under a
    # --- dispatcher that skipped presentation on the frame of the press.
    out["act_leak"] = p.u8("act_pending") if exited else None
    return out


def report(r):
    if r is None:
        return 1
    bad = 0
    n, lost, dup, lat = r["taps"]
    print(f"  single-frame taps, unaligned      {n} trials, "
          f"lost {lost}, duplicated {dup}, "
          f"latency {min(lat) if lat else '-'}-{max(lat) if lat else '-'} frames")
    bad += lost + dup
    for bit, (n2, l2, d2, la2) in sorted(r["aligned"].items()):
        if n2 == 0:
            # NOT A PASS. A build with no alternation never presents a frame
            # with this dispatch bit set, so the trial has nothing to run.
            # Reporting it as 0 lost would be the "selected no tests" shape.
            print(f"    aligned to dispatch bit {bit}       "
                  f"N/A -- this build does not alternate")
            continue
        print(f"    aligned to dispatch bit {bit}       {n2} trials, "
              f"lost {l2}, duplicated {d2}, "
              f"latency {min(la2) if la2 else '-'}-{max(la2) if la2 else '-'}")
        bad += l2 + d2
    print(f"  single A press                    phase {r['a_press'][0]} -> "
          f"{r['a_press'][1]}"
          f"{'' if r['a_press'][0] != r['a_press'][1] else '   <-- NO RESPONSE'}")
    if r["a_press"][0] == r["a_press"][1]:
        bad += 1
    got, want = r["rapid"]
    print(f"  10 rapid taps                     cursor moved {got}, want {want}"
          f"{'' if got == want else '   <-- MISMATCH'}")
    if got != want:
        bad += 1
    print(f"  held direction, 40 frames         cursor moved {r['held']}")
    print(f"  down then up                      net {r['reversal']}, want 0"
          f"{'' if r['reversal'] == 0 else '   <-- MISMATCH'}")
    if r["reversal"] != 0:
        bad += 1
    print(f"  simultaneous DOWN+A               cursor {r['simultaneous'][0]}, "
          f"phase {r['simultaneous'][1]}")
    pb = r["playback"]
    print(f"  press during playback             "
          + ("REJECTED (never fired) -- correct" if pb is None
             else f"fired {pb} frames later   <-- DEFERRED"))
    if pb is not None:
        bad += 1
    b = r.get("boundary")
    print(f"  taps during the entry fade        "
          + ("no stale edge arrived -- correct" if b
             else ("a stale edge moved the cursor   <-- LEAKED" if b is False
                   else "N/A -- battle not reached")))
    if b is False:
        bad += 1
    ok = r.get("anim_completed")
    print(f"  playback completed (left ANIM)    {ok}"
          f"{'' if ok else '   <-- HUNG: later figures are meaningless'}")
    if not ok:
        bad += 1
    print(f"  battle exited cleanly             {r['exited']}"
          f"{'' if r['exited'] else '   <-- FAILED'}")
    if not r["exited"]:
        bad += 1
    leak = r.get("act_leak")
    print(f"  act_pending after the return      {leak}, want 0"
          f"{'' if leak in (0, None) else '   <-- INPUT LEAKED INTO EXPLORATION'}")
    if leak not in (0, None):
        bad += 1
    print(f"  --> {'PASS' if bad == 0 else f'{bad} PROBLEM(S)'}")
    return bad


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--roms", nargs="+", default=[
        "build/jrpg-engine-demo.nes",
        "build/jrpg-candidate-a.nes",
        "build/jrpg-candidate-b.nes"])
    a = ap.parse_args()
    print("CONTROLLER-EDGE QUALIFICATION -- identical deterministic sequences")
    print("Response oracle: bt_cmd, which advances by exactly one per edge.")
    print()
    total = 0
    for rom in a.roms:
        label = pathlib.Path(rom).stem
        print(f"=== {label}")
        total += report(run_build(REPO / rom, label)) or 0
        print()
    print("TOTAL PROBLEMS:", total)
    return 1 if total else 0


if __name__ == "__main__":
    sys.exit(main())
