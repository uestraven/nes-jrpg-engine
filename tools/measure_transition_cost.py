#!/usr/bin/env python3
"""What the transition system costs on the frames where it actually runs.

    python3 -I tools/measure_transition_cost.py

Assignment 009's final approval §6: "Measure the transition system's
steady-state cost on applicable step-completion frames, not merely its
average cost across all frames."

WHY THE AVERAGE IS THE WRONG NUMBER. `trans_check` runs once per COMPLETED
METATILE STEP, never mid-step, so at one pixel per frame it runs on one frame
in sixteen. Dividing its cost by sixteen produces a per-frame figure of about
ten cycles, which is true on average and describes no actual frame: on the
fifteen frames where it does not run it costs zero, and on the sixteenth it
costs all of it. A frame budget is decided by the worst frame, not the mean
one, so the figure that matters is the cost ON a step-completion frame.

`trans_check` IS LEAF CODE -- no `jsr`, two `rts` -- so its inclusive cost is
exactly the cycles spent with the program counter inside it. That is measured
here instruction by instruction rather than derived from a cycle table.

THE SCAN IS LINEAR IN THE RECORD COUNT, so cost depends on which map the
player is standing in and on where in the list the matching record sits. Every
authored map is measured, and the worst case is reported as the worst case
rather than the average over maps.

READ-ONLY: buttons are pressed and memory is read; nothing is written to
emulated memory.
"""
import argparse
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import maplib  # noqa: E402
import world_routes as WR  # noqa: E402
from nesemu.nes import (BUTTON_DOWN, BUTTON_LEFT, BUTTON_RIGHT,  # noqa: E402
                        BUTTON_SELECT, BUTTON_UP, NES)

REPO = HERE.parent
BTN = {"up": BUTTON_UP, "down": BUTTON_DOWN,
       "left": BUTTON_LEFT, "right": BUTTON_RIGHT}
FRAME_CYCLES = 29781            # NTSC, docs/architecture/FRAME_TIMING.md
RESERVATION = 4500              # the M1-D.0 future-system CPU reservation


def proc_entry(sym, name):
    """The CPU address of a routine's first instruction."""
    if name not in sym:
        raise SystemExit(f"{name} is not in the build's symbols")
    return sym[name]

class Probe:
    def __init__(self, rom, sym, dbg, step_frames):
        self.sym = sym
        self.step_frames = step_frames
        self.nes = NES(str(rom))
        self.nes.reset()
        self.nes.run_frames(40)
        self.entry = proc_entry(sym, "trans_check")

    def u8(self, n):
        return self.nes.ram[self.sym[n] & 0x07FF]

    def select_state(self, want):
        for _ in range(16):
            if self.u8("ent_state") == want:
                return True
            self.nes.set_buttons(0, BUTTON_SELECT)
            self.nes.run_frames(6)
            self.nes.set_buttons(0, 0)
            self.nes.run_frames(6)
        return self.u8("ent_state") == want

    def settle(self, limit=300):
        """Wait out the forced blank AND the fade, so the next leg starts
        from a finished scene. Without this the next itinerary entry found
        the player mid-load, decided it was in the wrong map and skipped --
        which silently reduced the measurement to a single map."""
        for _ in range(limit):
            self.nes.run_frames(1)
            if (self.u8("demo_redraw") == 0 and self.u8("fade_level") == 0
                    and self.u8("player_step") == 0):
                return True
        return False

    def step_measured(self, direction):
        """One metatile step. -> (cycles in trans_check, map changed).

        INCLUSIVE COST BY STACK DEPTH, not by program-counter range. The
        first attempt took the routine's extent from the next symbol in the
        debug file and got 19 bytes -- a LOCAL LABEL inside trans_check, not
        its end -- so it measured the first few instructions and reported 20
        cycles for a routine that costs an order of magnitude more. Watching
        the stack pointer needs no extent: measurement starts when the
        program counter reaches the entry and ends when the `rts` has popped
        the return address, whichever of the two `rts` instructions runs.
        """
        m0 = self.u8("demo_map")
        spent = 0
        measuring = False
        entry_sp = None
        self.nes.set_buttons(0, BTN[direction])
        held = max(1, self.step_frames - 4)
        frames = 0
        released = False
        limit = (self.step_frames + 12) * FRAME_CYCLES
        used = 0
        while used < limit:
            pc = self.nes.cpu.pc
            sp = self.nes.cpu.sp
            before = self.nes.cpu.cycles
            self.nes.step_instruction()
            delta = self.nes.cpu.cycles - before
            used += delta
            if not measuring and pc == self.entry:
                measuring = True
                entry_sp = sp
                spent += delta
            elif measuring:
                spent += delta
                # The rts has returned once the stack is shallower than it
                # was at entry (the two pushed return bytes are gone).
                if self.nes.cpu.sp > entry_sp:
                    measuring = False
                    self.nes.set_buttons(0, 0)
                    return spent, self.u8("demo_map") != m0
            if self.nes.frame_cycle < delta:        # wrapped: a new frame
                frames += 1
                if frames >= held and not released:
                    self.nes.set_buttons(0, 0)
                    released = True
            if self.u8("demo_map") != m0:
                self.nes.set_buttons(0, 0)
                return spent, True
        self.nes.set_buttons(0, 0)
        return spent, False


def main():
    ap = argparse.ArgumentParser()
    b = REPO / "build"
    ap.add_argument("--rom", default=str(b / "jrpg-engine-demo.nes"))
    ap.add_argument("--map", default=str(b / "jrpg-engine-demo.map"))
    ap.add_argument("--dbg", default=str(b / "jrpg-engine-demo.dbg"))
    ap.add_argument("--json", default="")
    args = ap.parse_args()

    sym = maplib.symbols(pathlib.Path(args.map), pathlib.Path(args.dbg))
    maps, _ts, walkable = WR.load()
    step_frames = WR.engine_const("MOVE_STEP_FRAMES")
    id_to_name = {m["id"]: n for n, m in maps.items()}

    p = Probe(pathlib.Path(args.rom), sym, args.dbg, step_frames)
    print("THE TRANSITION SYSTEM'S COST ON STEP-COMPLETION FRAMES")
    print(f"trans_check entry is ${p.entry:04X}; cost is measured from "
          f"entry until its rts has returned,\nso it is inclusive whichever "
          f"exit the scan takes.")
    print(f"One metatile step is {step_frames} frames, so it runs on one "
          f"frame in {step_frames}.\n")
    p.select_state(1)

    # Every authored map, walked where it is reachable from the start.
    rows = []
    samples = []
    for src, dst in WR.ITINERARY:
        here = id_to_name[p.u8("demo_map")]
        if here != src:
            continue
        conn = next((c for c in WR.connections(maps)
                     if c["from"] == src and c["to"] == dst), None)
        legs = WR.route(maps[src], walkable,
                        (p.u8("player_mt_x"), p.u8("player_mt_y")),
                        conn["at"])
        if not legs:
            continue
        count = p.u8("map_trans_count")
        total = sum(n for _d, n in legs)
        taken = 0
        per_map = []
        for direction, n in legs:
            for _ in range(n):
                taken += 1
                spent, crossed = p.step_measured(direction)
                if spent:
                    per_map.append(spent)
                    samples.append(spent)
                if crossed:
                    p.settle()
                    break
            if taken >= total:
                break
        if per_map:
            rows.append((src, count, len(per_map), min(per_map),
                         max(per_map), sum(per_map) / len(per_map)))

    print(f"{'map':<12}{'records':>8}{'steps':>7}{'min':>7}{'WORST':>7}"
          f"{'mean':>7}   worst as % of a frame")
    for name, count, n, lo, hi, mean in rows:
        print(f"{name:<12}{count:>8}{n:>7}{lo:>7}{hi:>7}{mean:>7.0f}"
              f"      {100.0 * hi / FRAME_CYCLES:>5.2f}%")

    if not samples:
        print("\n!! no step-completion frame was measured", file=sys.stderr)
        return 1
    worst = max(samples)
    print(f"\n  WORST step-completion frame      {worst:>6} cycles")
    print(f"  as a share of the 29,781-cycle frame   "
          f"{100.0 * worst / FRAME_CYCLES:>5.2f}%")
    print(f"  as a share of the {RESERVATION}-cycle reservation  "
          f"{100.0 * worst / RESERVATION:>5.2f}%")
    print(f"  averaged over a {step_frames}-frame step       "
          f"{worst / step_frames:>6.1f} cycles/frame")
    print(f"\n  {len(samples)} step-completion frames measured; the average "
          f"figure is\n  reported last deliberately, because it is the one "
          f"that describes no\n  actual frame.")

    if args.json:
        pathlib.Path(args.json).write_text(json.dumps(
            {"worst": worst, "samples": len(samples),
             "per_map": [{"map": r[0], "records": r[1], "steps": r[2],
                          "min": r[3], "worst": r[4], "mean": r[5]}
                         for r in rows]}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
