#!/usr/bin/env python3
"""022-E.1 §4 -- the one-scene-call requirement, per LOGICAL LOOP ITERATION.

**A VIDEO FRAME IS THE WRONG UNIT AND THIS TOOL EXISTS BECAUSE OF IT.** The
battle loop can complete more than one iteration per frame, and a scene call
beginning just before a boundary is counted in the next frame's walk -- so a
per-frame count reads 0 then 2 on consecutive playback frames while nothing is
wrong. The per-frame ceiling also cannot see a SECOND scene call inside one
iteration: nesting depth stays 1 and bank-5 entries stay 0, so both other
assertions pass.

An iteration is delimited by `wait_frame`, the loop's own top. Within one
iteration there must be exactly ONE far call to `bt_update`.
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
PTY_MAX, CB_EMPTY = 4, 0xFF


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rom", required=True)
    ap.add_argument("--map", required=True)
    ap.add_argument("--dbg", required=True)
    ap.add_argument("--frames", type=int, default=600)
    a = ap.parse_args()
    sym = maplib.symbols(a.map, a.dbg)
    nes = NES(str(a.rom))
    nes.reset()
    nes.run_frames(40)
    u = lambda n, o=0: nes.cpu_read(sym[n] + o)                  # noqa: E731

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

    print("M2-F.2 §4 -- SCENE CALLS PER LOGICAL BATTLE-LOOP ITERATION")
    print("=" * 78)
    print()
    press(BUTTON_SELECT | BUTTON_A)
    started = False
    for _ in range(900):
        nes.run_frames(1)
        if u("fade_level") == 0 and u("bt_phase") != OFF and u("cb_turn"):
            started = True
            break
    if not started:
        print("  !! the battle did not start")
        return 1

    wait_frame = sym["wait_frame"]
    bt_update = sym["bt_update"]
    cb_entry = sym.get("cb_entry")
    far_call = sym["far_call"]

    per_class = {}
    iterations = 0
    cur = None
    far_stack = []
    depth_peak = 0
    pressed = False
    frames_start = nes.frame

    while nes.frame - frames_start < a.frames:
        # keep the battle moving through authorized turns only
        interactive = (u("cb_turn") >= 0x40 and u("act_actor") < PTY_MAX
                       and u("bt_phase") in (MENU, SUBMENU, TARGET))
        nes.set_buttons(0, BUTTON_A if (interactive and not pressed) else 0)
        pressed = interactive and not pressed
        fi = nes.frame
        while nes.frame == fi:
            pc = nes.cpu.pc
            bank = nes.mapper.prg_bank_for(0x8000)
            if pc == wait_frame:
                if cur is not None:
                    per_class.setdefault(cur["class"], Counter())[
                        cur["scene"]] += 1
                    iterations += 1
                st = u("cb_turn") & 0xF0
                ph = u("bt_phase")
                act = u("act_actor")
                if ph == ANIM:
                    klass = "outstanding playback"
                elif st == 0x40 and act < PTY_MAX and ph in (MENU, SUBMENU,
                                                             TARGET):
                    klass = "ordinary interactive"
                elif st == 0x40:
                    klass = "enemy placeholder"
                else:
                    klass = "scheduler iteration"
                cur = dict(**{"class": klass}, scene=0, b5=0)
            if pc == bt_update and bank == 4 and cur is not None:
                cur["scene"] += 1
            if cb_entry and pc == cb_entry and bank == 5 and cur is not None:
                cur["b5"] += 1
            if pc == far_call:
                far_stack.append(nes.cpu.sp)
                depth_peak = max(depth_peak, len(far_stack))
            while far_stack and nes.cpu.sp > far_stack[-1]:
                far_stack.pop()
            nes.step_instruction()
    nes.set_buttons(0, 0)

    print(f"  {iterations:,} logical iterations over {a.frames} frames")
    print(f"  peak far-call nesting depth: {depth_peak}")
    print()
    print(f"  {'iteration class':24s} {'count':>7s}  scene calls per iteration")
    viol = []
    for klass in ("ordinary interactive", "outstanding playback",
                  "enemy placeholder", "scheduler iteration"):
        c = per_class.get(klass)
        if not c:
            print(f"  {klass:24s} {'0':>7s}  **NOT OBSERVED**")
            continue
        dist = ", ".join(f"{k}x{v}" for k, v in sorted(c.items()))
        print(f"  {klass:24s} {sum(c.values()):7d}  {dist}")
        bad = {k: v for k, v in c.items() if k != 1}
        if bad:
            viol.append((klass, bad))
    print()
    ok = not viol and per_class.get("ordinary interactive")
    print(f"  -> {'PASS' if ok else 'FAIL'}")
    if viol:
        for klass, bad in viol:
            print(f"    !! {klass}: {bad} scene calls in an iteration, "
                  f"expected exactly 1")
    print()
    print("  **EXACTLY ONE SCENE CALL PER ITERATION, WHATEVER THE CLASS.**")
    print("  The scene-level convention is one far call to `bt_update` per")
    print("  loop iteration; the scheduler's conditional dispatch is a")
    print("  SEPARATE call into bank 5 and is counted separately. A second")
    print("  scene call inside one iteration leaves nesting depth at 1 and")
    print("  adds no bank-5 entry, so neither the depth assertion nor the")
    print("  phase-sensitive bank-5 assertion can see it -- which is why this")
    print("  measurement is per ITERATION and not per video frame.")
    return 1 if not ok else 0


if __name__ == "__main__":
    sys.exit(main())
