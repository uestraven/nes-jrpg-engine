#!/usr/bin/env python3
"""The binding production workload with animation updates FORCED onto it.

    python3 -I tools/measure_forced_coincidence.py

Assignment 014-B §3. The previous binding figure -- 4,742 cycles of idle --
came from a workload whose worst frame did NOT happen to be an animation
frame, so it did not bound the case where the two coincide. §3 requires the
coincidence to be produced deliberately rather than waited for.

HOW THE PHASE IS FORCED, AND WHY THIS IS AUTHENTIC. The animation phase is a
pure function of `frame_count`:

    step  = frame_count >> WATER_PERIOD_SHIFT
    frame = step & WATER_FRAME_MASK

and a bank write happens on the frames where `frame_count & 15 == 0`. So the
phase of the animation RELATIVE to a workload is shifted by starting the
workload k frames later, for k = 0..15 -- which covers every possible
alignment. Inserting idle frames uses no instrumentation at all: nothing is
written to emulated memory, no state is injected, no save state is loaded. §3
asks for authentic and instrumented measurements to be distinguished, and
**this whole tool is authentic**; the only thing chosen is when to start.

WHAT THE ROUTE CONTAINS -- §3's list, and all of it with the direction HELD so
the camera and the streamer never settle:

  * horizontal column streaming and attribute ownership changes (east/west)
  * vertical row streaming (north/south)
  * camera-boundary arrival and reversal (the eastern clamp)
  * NPC movement decisions (the overworld's two pacers run throughout)
  * collision queries (`occ_*` counters confirm they ran)
  * buffered interaction dispatch (A pressed mid-step approaching `o3`)

EVERY FRAME is measured with complete-frame accounting -- every cycle charged,
the NMI included -- and classified by what the frame actually did AND by the
animation phase it ran at. No arithmetic projection is reported.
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
                        BUTTON_RIGHT, BUTTON_UP)

RESERVATION = 4500
MMC3_BANK_DATA = 0x8001
BUTTON = {"up": BUTTON_UP, "down": BUTTON_DOWN,
          "left": BUTTON_LEFT, "right": BUTTON_RIGHT}
STEP_DIR = {(0, -1): "up", (0, 1): "down", (-1, 0): "left", (1, 0): "right"}


def idle_of(f):
    return f.get("wait_frame", 0) if f else None


class Watcher:
    def __init__(self, nes):
        self.nes = nes
        self.writes = 0
        orig = nes.cpu_write

        def hooked(addr, value):
            if addr == MMC3_BANK_DATA:
                self.writes += 1
            return orig(addr, value)

        nes.cpu_write = hooked
        nes.cpu.write = hooked

    def take(self):
        n, self.writes = self.writes, 0
        return n


def main() -> int:
    ap = argparse.ArgumentParser()
    b = REPO / "build"
    ap.add_argument("--rom", default=str(b / "jrpg-engine-demo.nes"))
    ap.add_argument("--map", default=str(b / "jrpg-engine-demo.map"))
    ap.add_argument("--dbg", default=str(b / "jrpg-engine-demo.dbg"))
    ap.add_argument("--offsets", type=int, default=16)
    a = ap.parse_args()

    sym = maplib.symbols(pathlib.Path(a.map), pathlib.Path(a.dbg))
    defs = (REPO / "build" / "generated" / "world_defs.inc").read_text()
    period = frames = None
    for line in defs.splitlines():
        if line.startswith("WATER_PERIOD "):
            period = int(line.split("=")[1])
        if line.startswith("WATER_FRAMES "):
            frames = int(line.split("=")[1])
    print("BINDING PRODUCTION WORKLOAD with FORCED animation coincidence")
    print(f"  WATER_FRAMES = {frames}, WATER_PERIOD = {period}")
    print(f"  phase offsets swept: {a.offsets} (covers every alignment)")
    print(f"  AUTHENTIC: controller input and idle frames only -- nothing "
          f"injected")
    print()

    worst_overall = None
    worst_detail = None
    by_class = collections.defaultdict(list)
    totals = dict(frames=0, overruns=0, water=0, dispatch=0)
    qpeak = 0

    for off in range(a.offsets):
        fb = FB.FrameBudget(pathlib.Path(a.rom), sym)
        if not fb.select_large_map(1) or not fb.set_state(0):
            raise SystemExit("could not reach the overworld production state")
        w = Watcher(fb.nes)
        maps, _ts, walkable = WR.load()
        ow = maps["overworld"]
        avoid = WR.route_obstacles(ow)

        def goto(tile):
            for _ in range(60):
                cur = (fb.u8("player_mt_x"), fb.u8("player_mt_y"))
                if cur == tile:
                    return True
                path = WR.tile_path(ow, walkable, cur, tile, avoid)
                if not path:
                    return False
                for nxt in path:
                    c = (fb.u8("player_mt_x"), fb.u8("player_mt_y"))
                    d = STEP_DIR.get((nxt[0] - c[0], nxt[1] - c[1]))
                    if d is None:
                        break
                    fb.nes.set_buttons(0, BUTTON[d])
                    fb.nes.run_frames(1)
                    fb.nes.set_buttons(0, 0)
                    for _ in range(22):
                        fb.nes.run_frames(1)
                        if fb.u8("player_step") == 0:
                            break
                    if (fb.u8("player_mt_x"), fb.u8("player_mt_y")) != nxt:
                        break
            fb.nes.set_buttons(0, 0)
            return (fb.u8("player_mt_x"), fb.u8("player_mt_y")) == tile

        # Row 15 is the path row: open all the way across, and the only row
        # the river crossing is on.
        if not goto((11, 15)):
            raise SystemExit("could not reach the path row")

        # THE PHASE OFFSET: k idle frames before the measured route begins.
        fb.nes.run_frames(off)

        def measured(button, n, label, press_a=False):
            nonlocal worst_overall, worst_detail, qpeak
            # A IS PULSED, NOT HELD. `pad1_new` is edge-triggered, so holding A
            # produces exactly one press and then nothing -- a first version
            # held it for the whole leg and recorded ZERO dispatch frames
            # across 8,960 measured frames. Pulsing it every eighth frame
            # creates a new edge part way through most steps, which is what
            # buffered interaction is for.
            fb.nes.set_buttons(0, button)
            for i in range(n):
                if press_a:
                    fb.nes.set_buttons(
                        0, button | (BUTTON_A if (i % 8) < 2 else 0))
                before = (fb.u8("str_col"), fb.u8("str_row"),
                          fb.u16("cam_x"), fb.u16("cam_y"),
                          fb.u16("occ_queries"))
                w.take()
                f = fb.measure_frame()
                totals["frames"] += 1
                if f is None:
                    totals["overruns"] += 1
                    continue
                after = (fb.u8("str_col"), fb.u8("str_row"),
                         fb.u16("cam_x"), fb.u16("cam_y"),
                         fb.u16("occ_queries"))
                tags = []
                water = w.take() > 0
                if water:
                    tags.append("WATER")
                    totals["water"] += 1
                if after[2] != before[2] or after[3] != before[3]:
                    tags.append("camera")
                if after[0] != before[0]:
                    tags.append("COLUMN")
                if after[1] != before[1]:
                    tags.append("ROW")
                if after[4] != before[4]:
                    tags.append("coll")
                if any((fb.u8("ent_flags", i) & 0x80)
                       and fb.u8("ent_step", i) for i in range(8)):
                    tags.append("npc")
                if fb.u8("act_result") != 0:
                    tags.append("DISPATCH")
                    totals["dispatch"] += 1
                key = "+".join(tags) or "plain"
                idle = idle_of(f)
                by_class[key].append(idle)
                if worst_overall is None or idle < worst_overall:
                    worst_overall = idle
                    worst_detail = {
                        "offset": off, "label": label, "class": key,
                        "phase": (fb.u16("frame_count") >> 4) & 3,
                        "frame_count": fb.u16("frame_count"),
                        "at": (fb.u8("player_mt_x"), fb.u8("player_mt_y")),
                        "qpeak": fb.u8("str_qpeak"),
                    }
                qpeak = max(qpeak, fb.u8("str_qpeak"))
            fb.nes.set_buttons(0, 0)
            fb.nes.run_frames(2)

        # Held movement in both axes, across the crossing, into the clamp and
        # back -- with A held on the eastward legs so a buffered dispatch
        # resolves at an arrival boundary.
        measured(BUTTON_RIGHT, 150, "east over the crossing", press_a=True)
        measured(BUTTON_DOWN, 90, "south, streaming rows")
        measured(BUTTON_RIGHT, 120, "east into the clamp", press_a=True)
        measured(BUTTON_UP, 110, "north while clamped")
        measured(BUTTON_LEFT, 90, "west, leaving the clamp")
        print(f"  offset {off:2d}: worst so far {worst_overall:,} "
              f"({worst_overall - RESERVATION:+,})")

    print()
    print(f"  {'class':<40}{'n':>7}{'WORST idle':>12}{'margin':>9}")
    for key in sorted(by_class, key=lambda k: min(by_class[k])):
        xs = by_class[key]
        print(f"  {key:<40}{len(xs):>7}{min(xs):>12,}"
              f"{min(xs) - RESERVATION:>+9,}")

    water_classes = {k: v for k, v in by_class.items() if "WATER" in k}
    binding = {k: v for k, v in water_classes.items()
               if "ROW" in k or "COLUMN" in k}
    print()
    print(f"  frames measured                      {totals['frames']:,}")
    print(f"  animation-update frames              {totals['water']:,}")
    print(f"  dispatch frames                      {totals['dispatch']:,}")
    print(f"  animation + streaming frames         "
          f"{sum(len(v) for v in binding.values()):,}")
    if binding:
        wb = min(min(v) for v in binding.values())
        print(f"  WORST animation + streaming frame    {wb:,} "
              f"({wb - RESERVATION:+,})")
    else:
        print("  *** no animation + streaming coincidence occurred ***")
    print(f"  WORST FRAME OF ANY CLASS             {worst_overall:,} "
          f"({worst_overall - RESERVATION:+,})")
    print(f"    {worst_detail}")
    print(f"  peak VRAM queue occupancy            {qpeak} bytes of 84")
    print(f"  frames that overran                  {totals['overruns']}")
    bad = worst_overall < RESERVATION or totals["overruns"]
    if bad:
        print("\n*** A RESOURCE CONTRACT IS BREACHED -- stop ***")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
