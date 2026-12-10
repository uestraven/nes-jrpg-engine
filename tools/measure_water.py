#!/usr/bin/env python3
"""What animated water actually costs.

    python3 -I tools/measure_water.py

Assignment 014 §5, §6 and §7. **Every number here is measured.** §5 is
explicit that the 9-cycle and 85-cycle projections from the feasibility
investigation must not be reported as measured results, so they appear nowhere
in this tool's output.

FOUR MEASUREMENTS, and they answer four different questions:

  1. **`water_tick` cost**, instruction by instruction, bucketed by whether
     the frame actually wrote a mapper register. Includes `jsr`/`rts`, the
     change test, the bank-sequence lookup and the register write -- §5 lists
     all of them.

  2. **`water_init` cost**, the scene-initialization path, measured during a
     real scene load.

  3. **WHERE THE BANK-DATA WRITE LANDS RELATIVE TO THE END OF VERTICAL
     BLANK.** A main-thread CHR update is safe only while the complete
     applicable NMI workload leaves enough vblank. This records the margin on
     every animation frame of a controller-driven walk, so the worst case is
     observed rather than argued.

     **THIS TOOL'S MARGIN IS NOT THE MINIMUM. USE
     `tools/measure_water_vblank.py` FOR THAT.** This walk never produces a
     write following a row-streaming vertical blank, so its 883-cycle figure
     is specific to a light NMI. The swept tool measures 111 cycles as the
     minimum across the production and synthetic workloads, every one of them
     after a 48-byte queue drain. Assignment 014-C §3.

     **THE MARGIN IS MEASURED AFTER THE WRITE, AND M1-E's REPORT MISREAD IT.**
     The recorded `frame_cycle` is the write's own position, so the margin is
     the vblank that remains ONCE THE WRITE HAS ALREADY HAPPENED. It is
     therefore the headroom for FUTURE NMI GROWTH directly -- how much longer
     the handler may become before the write is pushed past the end of vblank
     -- and the animation routine's own cost must NOT be subtracted from it a
     second time, because that cost is already spent by the time the margin is
     taken. Assignment 014-B §5.

  4. **COMPLETE-FRAME ACCOUNTING with the animation update forced onto the
     binding workloads**, from `tools/frame_budget.py`'s accounting: every
     cycle charged, NMI included. §7 forbids subtracting an estimate from a
     historical minimum, so the workload is reproduced and re-measured.

The animation phase is a function of `frame_count`, which the NMI maintains,
so the tool cannot choose which frames animate -- it walks long enough for the
coincidences to occur and then asserts they did. That is the honest version of
"force animation updates onto the binding streaming workloads": the forcing is
by coverage, and a run that never produced the coincidence reports so rather
than reporting a margin it did not measure.
"""

from __future__ import annotations

import argparse
import collections
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(HERE))

import frame_budget as FB  # noqa: E402
import maplib  # noqa: E402
import world_routes as WR  # noqa: E402
from nesemu.nes import (BUTTON_A, BUTTON_DOWN, BUTTON_LEFT,  # noqa: E402
                        BUTTON_RIGHT, BUTTON_UP,
                        VBLANK_END_CYCLE, VBLANK_START_CYCLE)

BUTTON = {"up": BUTTON_UP, "down": BUTTON_DOWN,
          "left": BUTTON_LEFT, "right": BUTTON_RIGHT}
STEP_DIR = {(0, -1): "up", (0, 1): "down", (-1, 0): "left", (1, 0): "right"}

MMC3_BANK_SELECT = 0x8000
MMC3_BANK_DATA = 0x8001

#: The production contract. Not the 3,750 synthetic one: authored content on a
#: production map.
RESERVATION = 4500

#: A route that crosses row and column boundaries in both axes, over the
#: river so water is on screen for much of it.
#: Every waypoint is checked walkable: row 20 still has the river at
#: columns 14-17, so a crossing must use rows 14-15.
ROUTE = [(19, 15), (19, 3), (26, 3), (26, 20), (19, 20), (19, 15),
         (8, 15), (19, 15)]


def idle_of(f):
    return f.get("wait_frame", 0) if f else None


class Watcher:
    """Wraps a FrameBudget's emulator to record MMC3 bank-data writes."""

    def __init__(self, nes):
        self.nes = nes
        self.writes = []
        self._orig = nes.cpu_write

        def hooked(addr, value):
            if addr == MMC3_BANK_DATA:
                self.writes.append((nes.frame, nes.frame_cycle, value))
            return self._orig(addr, value)

        nes.cpu_write = hooked
        nes.cpu.write = hooked

    def take(self):
        out, self.writes = self.writes, []
        return out


def main() -> int:
    ap = argparse.ArgumentParser()
    b = REPO / "build"
    ap.add_argument("--rom", default=str(b / "jrpg-engine-demo.nes"))
    ap.add_argument("--map", default=str(b / "jrpg-engine-demo.map"))
    ap.add_argument("--dbg", default=str(b / "jrpg-engine-demo.dbg"))
    ap.add_argument("--tick-frames", type=int, default=400)
    ap.add_argument("--skip-budget", action="store_true",
                    help="tick cost and vblank timing only; skips the "
                         "complete-frame accounting walk")
    a = ap.parse_args()

    sym = maplib.symbols(pathlib.Path(a.map), pathlib.Path(a.dbg))
    for n in ("water_tick", "water_init"):
        if n not in sym:
            print(f"this ROM has no {n}: it is the STATIC build, so animated "
                  f"water costs nothing and there is nothing to measure.")
            return 0

    fb = FB.FrameBudget(pathlib.Path(a.rom), sym)
    if not fb.select_large_map(1):
        raise SystemExit("could not select the overworld")
    if not fb.set_state(0):
        raise SystemExit("could not reach the production population")

    nes = fb.nes
    period = None
    frames = None
    # The cadence is a build-time constant; read it from the generated header
    # rather than assuming, so a candidate build measures its own cadence.
    defs = (REPO / "build" / "generated" / "world_defs.inc").read_text()
    for line in defs.splitlines():
        if line.startswith("WATER_PERIOD "):
            period = int(line.split("=")[1])
        if line.startswith("WATER_FRAMES "):
            frames = int(line.split("=")[1])
    print("ANIMATED WATER -- measured costs")
    print(f"  build: WATER_FRAMES = {frames}, WATER_PERIOD = {period}")
    print()

    # ---------------------------------------------------------------- (1)
    tick = sym["water_tick"]
    watcher = Watcher(nes)
    ordinary, animating = [], []
    vblank_margin = []
    depth = None
    start = None
    before_writes = 0
    nes.set_buttons(0, BUTTON_RIGHT)
    seen = 0
    for _ in range(8_000_000):
        pc, sp = nes.cpu.pc, nes.cpu.sp
        if pc == tick and depth is None:
            depth, start = sp, nes.cpu.cycles
            before_writes = len(watcher.writes)
        nes.step_instruction()
        if depth is not None and nes.cpu.sp > depth and nes.cpu.pc != tick:
            cost = nes.cpu.cycles - start
            wrote = watcher.writes[before_writes:]
            if wrote:
                animating.append(cost)
                for _f, cyc, _v in wrote:
                    vblank_margin.append(VBLANK_END_CYCLE - cyc)
            else:
                ordinary.append(cost)
            depth = None
            seen += 1
            if seen >= a.tick_frames:
                break
    nes.set_buttons(0, 0)

    print("-- 1. water_tick, measured entry to return (jsr and rts included) --")
    # THE CALLER'S `jsr` IS 6 CYCLES AND IS NOT IN THESE NUMBERS, because the
    # instrumentation starts at water_tick's first instruction. §5 asks for
    # subroutine entry and return to be included, so both are reported.
    print(f"   ORDINARY frames      n={len(ordinary):4d}  "
          f"entry-to-return {min(ordinary)}..{max(ordinary)}  "
          f"WITH the caller's jsr {min(ordinary) + 6}..{max(ordinary) + 6} cycles")
    print(f"   ANIMATION frames     n={len(animating):4d}  "
          f"entry-to-return {min(animating)}..{max(animating)}  "
          f"WITH the caller's jsr {min(animating) + 6}..{max(animating) + 6} cycles")
    seenp = len(ordinary) + len(animating)
    print(f"   animation frames are {len(animating)}/{seenp} = "
          f"1 in {seenp / max(1, len(animating)):.1f}, expected 1 in {period}")
    print(f"   amortised per frame  "
          f"{(sum(ordinary) + sum(animating)) / seenp:.1f} cycles")
    print()

    # ---------------------------------------------------------------- (3)
    print("-- 3. bank-data write relative to the END of vertical blank --")
    print("   the margin is taken AT the write, so it is the vblank REMAINING")
    print("   afterwards -- i.e. the headroom for future NMI growth. Do not")
    print("   subtract the animation routine's own cost from it.")
    print(f"   vblank is cycles {VBLANK_START_CYCLE}..{VBLANK_END_CYCLE} "
          f"({VBLANK_END_CYCLE - VBLANK_START_CYCLE} cycles)")
    # INSIDE VBLANK means the write's frame_cycle is within the window, not
    # merely that the subtraction is positive -- the first version of this
    # check tested `m > 0`, which is also true for the whole visible region
    # and reported 25 of 25 inside vblank while every write was in fact
    # mid-frame.
    inside = [m for m in vblank_margin
              if 0 < m <= VBLANK_END_CYCLE - VBLANK_START_CYCLE]
    print(f"   writes observed      {len(vblank_margin)}")
    print(f"   INSIDE vblank        {len(inside)} of {len(vblank_margin)}")
    if vblank_margin:
        print(f"   margin to vblank end min {min(vblank_margin)}  "
              f"max {max(vblank_margin)}  median "
              f"{sorted(vblank_margin)[len(vblank_margin) // 2]} cycles")
    late = [m for m in vblank_margin
            if not (0 < m <= VBLANK_END_CYCLE - VBLANK_START_CYCLE)]
    if late:
        print(f"   *** {len(late)} write(s) LANDED OUTSIDE VBLANK -- a tear "
              f"is possible. Margins: {sorted(late)[:4]} ... ***")
    print()

    # ---------------------------------------------------------------- (2)
    # MEASURED FROM A FRESH RESET, not from a map selection. `water_init`
    # runs inside `world_configure_banks`, which runs at boot AND at every
    # scene load -- it is the same code either way, and catching it at boot
    # needs no button press to have been observed first. A first version
    # pressed the map selector and reported "not reached", which was a defect
    # in the probe rather than in the ROM.
    # A RAW NES FROM RESET, not a FrameBudget. FrameBudget's constructor
    # boots the ROM before handing back control, so water_init's boot call has
    # already happened by then -- a first version used one and reported "not
    # reached", which was a defect in the probe and not in the ROM.
    init = sym["water_init"]
    from nesemu.nes import NES
    n3 = NES(a.rom)
    n3.reset()
    costs = []
    depth = None
    for _ in range(6_000_000):
        pc, sp = n3.cpu.pc, n3.cpu.sp
        if pc == init and depth is None:
            depth, istart = sp, n3.cpu.cycles
        n3.step_instruction()
        if depth is not None and n3.cpu.sp > depth and n3.cpu.pc != init:
            costs.append(n3.cpu.cycles - istart)
            depth = None
            if len(costs) >= 3:
                break
    print("-- 2. water_init, the scene-initialization path --")
    if costs:
        print(f"   measured {sorted(set(costs))} cycles over {len(costs)} "
              f"call(s), inside forced blank with the NMI disabled")
        print(f"   it runs once per scene load, so it is not a per-frame cost")
    else:
        print("   *** water_init was not reached during a scene load ***")
    print()

    # ---------------------------------------------------------------- (4)
    if a.skip_budget:
        print("-- 4. complete-frame accounting SKIPPED (--skip-budget) --")
        return 0
    fb2 = FB.FrameBudget(pathlib.Path(a.rom), sym)
    if not fb2.select_large_map(1) or not fb2.set_state(0):
        raise SystemExit("could not set up the budget pass")
    w2 = Watcher(fb2.nes)
    maps, _ts, walkable = WR.load()
    ow = maps["overworld"]
    avoid = WR.route_obstacles(ow)

    print("-- 4. complete-frame accounting, animation forced onto the "
          "binding workloads --")
    print(f"   reservation {RESERVATION:,} cycles; every cycle charged "
          f"including the NMI")

    by_class = collections.defaultdict(list)
    overruns = 0
    measured = 0

    def walk_to(tile):
        nonlocal overruns, measured
        for _ in range(60):
            cur = (fb2.u8("player_mt_x"), fb2.u8("player_mt_y"))
            if cur == tile:
                return True
            path = WR.tile_path(ow, walkable, cur, tile, avoid)
            if not path:
                return False
            for nxt in path:
                c = (fb2.u8("player_mt_x"), fb2.u8("player_mt_y"))
                d = STEP_DIR.get((nxt[0] - c[0], nxt[1] - c[1]))
                if d is None:
                    break
                fb2.nes.set_buttons(0, BUTTON[d])
                for _ in range(20):
                    before = (fb2.u8("str_col"), fb2.u8("str_row"),
                              fb2.u16("cam_x"), fb2.u16("cam_y"))
                    w2.take()
                    f = fb2.measure_frame()
                    measured += 1
                    if f is None:
                        overruns += 1
                        continue
                    after = (fb2.u8("str_col"), fb2.u8("str_row"),
                             fb2.u16("cam_x"), fb2.u16("cam_y"))
                    tags = []
                    if w2.writes:
                        tags.append("WATER")
                    if after[2] != before[2] or after[3] != before[3]:
                        tags.append("camera")
                    if after[0] != before[0]:
                        tags.append("COLUMN")
                    if after[1] != before[1]:
                        tags.append("ROW")
                    if any((fb2.u8("ent_flags", i) & 0x80)
                           and fb2.u8("ent_step", i) for i in range(8)):
                        tags.append("npc")
                    by_class["+".join(tags) or "plain"].append(idle_of(f))
                    if (fb2.u8("player_mt_x"), fb2.u8("player_mt_y")) == nxt:
                        break
                if (fb2.u8("player_mt_x"), fb2.u8("player_mt_y")) != nxt:
                    break
        fb2.nes.set_buttons(0, 0)
        return (fb2.u8("player_mt_x"), fb2.u8("player_mt_y")) == tile

    for w in ROUTE:
        if not walk_to(tuple(w)):
            raise SystemExit(f"the route to {w} is not walkable; the player "
                             f"is at {(fb2.u8('player_mt_x'), fb2.u8('player_mt_y'))}")
    fb2.nes.set_buttons(0, 0)

    print(f"   {'class':<34}{'n':>6}{'WORST idle':>12}{'margin':>9}")
    for key in sorted(by_class, key=lambda k: min(by_class[k])):
        xs = by_class[key]
        print(f"   {key:<34}{len(xs):>6}{min(xs):>12,}"
              f"{min(xs) - RESERVATION:>+9,}")

    water_classes = {k: v for k, v in by_class.items() if "WATER" in k}
    binding = {k: v for k, v in water_classes.items() if "ROW" in k}
    worst = min(min(v) for v in by_class.values())
    print()
    print(f"   frames measured                 {measured:,}")
    print(f"   water-update frames             "
          f"{sum(len(v) for v in water_classes.values()):,}")
    print(f"   water + ROW streaming frames    "
          f"{sum(len(v) for v in binding.values()):,}")
    if not binding:
        print("   *** THE BINDING COINCIDENCE DID NOT OCCUR in this run, so "
              "no margin is reported for it ***")
    else:
        wb = min(min(v) for v in binding.values())
        print(f"   WORST water + ROW frame         {wb:,} "
              f"({wb - RESERVATION:+,})")
    print(f"   WORST FRAME OF ANY CLASS        {worst:,} "
          f"({worst - RESERVATION:+,})")
    print(f"   frames that overran             {overruns}")
    print(f"   missed deadlines (ROM counter)  {fb2.u16('missed_count')}")

    bad = worst < RESERVATION or overruns or fb2.u16("missed_count")
    if bad:
        print("\n*** A RESOURCE CONTRACT IS BREACHED -- stop for "
              "architectural review ***")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
