#!/usr/bin/env python3
"""Complete-frame accounting for the BATTLE frame -- assignment 022-A section 6.

WHY THIS EXISTS. `frame_budget.py` measures the EXPLORATION frame and has no
battle condition: its MAIN_SIDE list is the exploration main loop, and during a
battle none of those routines runs at all. So the published idle figures
describe a frame M2-F will never execute. M2-F's whole question is how many
cycles a battle frame has left for combat computation, and nothing measured it.

WHAT THIS IS. The same method as `frame_budget.py` -- step instruction by
instruction from one NMI entry to the next, charge every cycle to the innermost
watched routine, and treat `wait_frame`'s spin as the idle remainder -- with the
BATTLE side of the call graph as the watch list. It reuses that tool's
FrameBudget class rather than copying it, so there is one definition of the
accounting.

  * `far_call` is watched, because its 149 cycles are the price of the
    architecture and must appear as a line item rather than hide inside
    the callee.
  * `battle_frame` is the per-frame far-call target. Everything it reaches in
    bank 4 is charged to it unless separately watched.
  * the queue-heavy redraws (`bt_menu_draw`, `bt_names_draw`,
    `bt_message_write`, `bt_compose`) are watched separately, because the
    worst battle frame is a redraw frame and a figure averaged over quiet
    frames would overstate the capacity.

NON-PRODUCTION. This tool reads the accepted ROM and changes nothing. It is
assessment evidence, not a qualification oracle.

THE IDLE FIGURE IS NOT CAPACITY WHERE A FRAME OVERRAN. A frame that never
reached `wait_frame`, or that advanced `missed_count`, is reported as an
overrun and its idle is suppressed -- the same rule `frame_budget.py` applies.
"""

import argparse
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import maplib                                                   # noqa: E402
import frame_budget as fb                                       # noqa: E402
from nesemu.nes import (BUTTON_A, BUTTON_B, BUTTON_DOWN, BUTTON_LEFT,  # noqa
                        BUTTON_RIGHT, BUTTON_SELECT, BUTTON_START,
                        BUTTON_UP, NES)

REPO = HERE.parent

# The battle side of the call graph. `wait_frame` stays the idle bucket.
BT_NMI = ["nmi_handler", "queue_flush", "input_poll", "apu_tick"]
BT_MAIN = ["handle_input", "far_call", "battle_frame", "bt_update", "bt_input",
           "bt_menu_draw", "bt_names_draw", "bt_message_write", "bt_compose",
           "bt_anim_tick", "bt_draw_indicators", "bt_status_all",
           "ms_begin", "ms_end", "water_tick"]
BT_IDLE = ["wait_frame"]
BT_WATCH = BT_NMI + BT_MAIN + BT_IDLE

PHASE = {0: "OFF", 1: "ENTER", 2: "MENU", 3: "SUBMENU",
         4: "TARGET", 5: "ANIM", 6: "EXIT"}


class BattleFrame(fb.FrameBudget):
    """FrameBudget with the battle call graph as the watch list."""

    def __init__(self, rom, sym):
        # Swap the watch list before the base class builds its entry map.
        self._saved = (fb.NMI_SIDE, fb.MAIN_SIDE, fb.IDLE, fb.WATCH)
        fb.NMI_SIDE, fb.MAIN_SIDE, fb.IDLE, fb.WATCH = (
            BT_NMI, BT_MAIN, BT_IDLE, BT_WATCH)
        super().__init__(rom, sym)

    def press_mask(self, mask, settle=120):
        """Press a button combination on ONE frame.

        `H.selectMap`'s lesson applies here too: the battle entry gesture is
        SELECT and A on the SAME frame, and `pad1` must be seen to clear
        before returning or the next press mistakes a stale value for its own.
        """
        self.nes.set_buttons(0, mask)
        for _ in range(settle):
            self.nes.run_frames(1)
            if self.u8("pad1") == mask:
                break
        self.nes.run_frames(3)
        self.nes.set_buttons(0, 0)
        for _ in range(settle):
            self.nes.run_frames(1)
            if self.u8("pad1") == 0:
                break
        self.nes.run_frames(2)

    def phase(self):
        return self.u8("bt_phase")

    def enter_battle(self, settle=400):
        """-> True once the scene is composed AND faded in.

        `in_battle` becomes true before `battle_fade_in` finishes, so a probe
        that stops there measures frames inside the fade. Waits for a phase
        past ENTER and for `fade_level` to reach 0.
        """
        self.press_mask(BUTTON_SELECT | BUTTON_A)
        for _ in range(settle):
            self.nes.run_frames(1)
            if self.phase() not in (0, 1):
                break
        else:
            return False
        for _ in range(settle):
            self.nes.run_frames(1)
            if self.u8("fade_level") == 0:
                return True
        return False

    def worst(self, script, label):
        """-> (worst frame, overruns, incomplete, frames, phases seen)

        Keeps the frame with the LEAST idle, and records which battle phases
        the script actually reached -- a figure from a script that never left
        MENU is not a figure about the battle.
        """
        best = None
        overruns = incomplete = frames = 0
        seen = set()
        for button, count in script:
            self.nes.set_buttons(0, button)
            for _ in range(count):
                seen.add(self.phase())
                f = self.measure_frame()
                if f is None or not f.get("complete"):
                    incomplete += 1
                    continue
                frames += 1
                if not f["reached_wait"] or f["missed_delta"]:
                    overruns += 1
                    continue
                if best is None or f.get("wait_frame", 0) < best.get("wait_frame", 0):
                    best = f
                    best["at_phase"] = self.phase()
            self.nes.set_buttons(0, 0)
            self.nes.run_frames(2)
        return best, overruns, incomplete, frames, seen


def report(label, f, overruns, incomplete, frames, seen):
    if f is None:
        print(f"  {label:<22} NO COMPLETE FRAME  "
              f"(incomplete {incomplete}, overruns {overruns})")
        return None
    idle = f.get("wait_frame", 0)
    nmi = sum(f.get(n, 0) for n in BT_NMI)
    main = sum(f.get(n, 0) for n in BT_MAIN)
    total = f["total"]
    other = total - nmi - main - idle
    phases = "/".join(PHASE.get(p, str(p)) for p in sorted(seen))
    flag = "   <-- OVERRUNS: idle is NOT capacity" if overruns else ""
    print(f"  {label:<22}{total:>8,}{nmi:>9,}{main:>10,}{other:>8,}"
          f"{idle:>9,}{100.0 * idle / total:>7.1f}%  {phases}{flag}")
    return idle


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rom", default=str(REPO / "build/jrpg-engine-demo.nes"))
    ap.add_argument("--map", default=str(REPO / "build/jrpg-engine-demo.map"))
    ap.add_argument("--dbg", default=str(REPO / "build/jrpg-engine-demo.dbg"))
    a = ap.parse_args()

    sym = maplib.symbols(pathlib.Path(a.map), pathlib.Path(a.dbg))
    probe = BattleFrame(pathlib.Path(a.rom), sym)
    if probe.absent:
        print("symbols absent from the build (not watched): "
              + ", ".join(probe.absent))

    print()
    print("BATTLE FRAME, complete-frame accounting, NMI entry to NMI entry.")
    print("Nominal NTSC frame = %d cycles. 'idle' is wait_frame's spin."
          % fb.NOMINAL_FRAME)
    print()
    if not probe.enter_battle():
        print("FAILED to reach a composed, faded-in battle scene -- no figures.")
        return 1
    print(f"entered the battle scene: bt_phase = {probe.phase()} "
          f"({PHASE.get(probe.phase())}), fade_level = {probe.u8('fade_level')}")
    print()
    hdr = (f"  {'condition':<22}{'frame':>8}{'NMI side':>9}{'main side':>10}"
           f"{'other':>8}{'idle':>9}{'idle%':>7}  phases")
    print(hdr)
    print("  " + "-" * (len(hdr) - 2))

    # Conditions chosen to reach every phase AND every queue-heavy redraw.
    conditions = [
        ("steady menu",        [(0, 40)]),
        ("cursor moves",       [(BUTTON_DOWN, 6), (BUTTON_UP, 6)] * 4),
        ("actor change",       [(BUTTON_A, 8), (BUTTON_B, 8)] * 3),
        ("into ability list",  [(BUTTON_A, 10), (0, 10), (BUTTON_B, 10)] * 2),
        ("targeting",          [(BUTTON_A, 10), (BUTTON_A, 10), (0, 8),
                                (BUTTON_LEFT, 6), (BUTTON_RIGHT, 6)]),
        ("all-target toggle",  [(BUTTON_SELECT, 8), (0, 8)] * 3),
        ("action playback",    [(BUTTON_A, 12), (0, 40)]),
        ("recompose (SELECT)", [(BUTTON_SELECT, 12), (0, 30)]),
    ]
    idles = []
    for label, script in conditions:
        got = report(label, *probe.worst(script, label))
        if got is not None:
            idles.append((label, got))

    print()
    if idles:
        worst_label, worst_idle = min(idles, key=lambda x: x[1])
        print("WORST MEASURED BATTLE FRAME")
        print(f"  condition           {worst_label}")
        print(f"  idle                {worst_idle:,} cycles "
              f"({100.0 * worst_idle / fb.NOMINAL_FRAME:.1f}% of a frame)")
        print(f"  reclaimable         {fb.reclaimable(worst_idle):,} cycles "
              "(idle less wait_frame's own fixed entry/exit)")
        print()
        print("  For comparison, from the accepted record: the worst")
        print("  EXPLORATION condition of 70 leaves 1,328 cycles idle.")
        print("  These are different frames -- a battle frame runs no")
        print("  streamer, no entity update and no camera.")
    print()
    print(f"  deepest stack reached during the measurement: "
          f"${probe.min_sp:02X} -> {0xFF - probe.min_sp} bytes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
