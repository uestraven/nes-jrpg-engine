#!/usr/bin/env python3
"""What the eastern boundary guard costs. Assignment 014-A §7.

    python3 -I tools/measure_clamp_guard.py

§7 forbids relying on the investigation's projected 15-25 cycles, so nothing
here is projected. Four costs, each measured instruction by instruction and
bucketed by what the frame actually did:

  * ORDINARY, non-crossing frame -- `stream_update` finds both cursors equal
    and returns. The guard is not on this path at all, so this is the control
    for "did the correction make every frame more expensive".
  * IN-MAP horizontal crossing -- a real column stream. The guard adds one
    16-bit range test to it.
  * SKIPPED boundary crossing -- the new path: advance the cursor, clear
    `str_staged`, return. Queues nothing.
  * VERTICAL streaming while horizontally clamped -- §2 requires it preserved,
    so it is measured at the clamp rather than argued about.

Plus complete-frame accounting at the clamp and the queue occupancy the ROM
itself records in `str_qpeak`.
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
from nesemu.nes import (BUTTON_DOWN, BUTTON_LEFT, BUTTON_RIGHT,  # noqa: E402
                        BUTTON_UP)

RESERVATION = 4500
BUTTON = {"up": BUTTON_UP, "down": BUTTON_DOWN,
          "left": BUTTON_LEFT, "right": BUTTON_RIGHT}
STEP_DIR = {(0, -1): "up", (0, 1): "down", (-1, 0): "left", (1, 0): "right"}


def idle_of(f):
    return f.get("wait_frame", 0) if f else None


def main() -> int:
    ap = argparse.ArgumentParser()
    b = REPO / "build"
    ap.add_argument("--rom", default=str(b / "jrpg-engine-demo.nes"))
    ap.add_argument("--map", default=str(b / "jrpg-engine-demo.map"))
    ap.add_argument("--dbg", default=str(b / "jrpg-engine-demo.dbg"))
    a = ap.parse_args()

    sym = maplib.symbols(pathlib.Path(a.map), pathlib.Path(a.dbg))
    fb = FB.FrameBudget(pathlib.Path(a.rom), sym)
    if not fb.select_large_map(1) or not fb.set_state(0):
        raise SystemExit("could not reach the overworld production population")
    nes = fb.nes
    su, sc = sym["stream_update"], sym["stream_column"]

    maps, _ts, walkable = WR.load()
    ow = maps["overworld"]
    avoid = WR.route_obstacles(ow)

    print("EASTERN BOUNDARY GUARD -- measured costs")
    print(f"  cam_max_x = {fb.u16('cam_max_x')}, map_width = "
          f"{fb.u8('map_width')} metatiles")
    print()

    buckets = collections.defaultdict(list)

    def run_instrumented(button, frames):
        """Step `frames` frames with `button` held, timing stream_update."""
        nes.set_buttons(0, button)
        depth = start = None
        entered_col = False
        done = 0
        while done < frames:
            pc, sp = nes.cpu.pc, nes.cpu.sp
            if pc == su and depth is None:
                depth, start = sp, nes.cpu.cycles
                entered_col = False
                before = (fb.u16("str_col"), fb.u16("str_row"),
                          fb.u8("str_staged"), fb.u16("str_cols"),
                          fb.u16("str_rows"))
            if depth is not None and pc == sc:
                entered_col = True
            nes.step_instruction()
            if depth is not None and nes.cpu.sp > depth and nes.cpu.pc != su:
                cost = nes.cpu.cycles - start
                after = (fb.u16("str_col"), fb.u16("str_row"),
                         fb.u8("str_staged"), fb.u16("str_cols"),
                         fb.u16("str_rows"))
                if entered_col and after[3] == before[3]:
                    key = "SKIPPED boundary crossing"
                elif entered_col:
                    key = "IN-MAP horizontal crossing"
                elif after[4] != before[4]:
                    key = ("vertical row stream, clamped"
                           if fb.u16("cam_x") == fb.u16("cam_max_x")
                           else "vertical row stream")
                else:
                    key = "ordinary non-crossing frame"
                buckets[key].append(cost)
                depth = None
                done += 1
        nes.set_buttons(0, 0)
        nes.run_frames(2)

    # ---- GET ONTO THE PATH ROW FIRST ---------------------------------
    # `select_large_map` puts the player on the AUTHORED SPAWN (8,8), and row
    # 8 is blocked by the river -- a first version walked east from there,
    # stalled at cam_x 88 and produced no clamp buckets at all. The crossing
    # is on rows 14-15, so the walk has to route there.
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
                nes.set_buttons(0, BUTTON[d])
                nes.run_frames(1)
                nes.set_buttons(0, 0)
                for _ in range(22):
                    nes.run_frames(1)
                    if fb.u8("player_step") == 0:
                        break
                if (fb.u8("player_mt_x"), fb.u8("player_mt_y")) != nxt:
                    break
        nes.set_buttons(0, 0)
        return (fb.u8("player_mt_x"), fb.u8("player_mt_y")) == tile

    if not goto((9, 15)):
        raise SystemExit(f"could not reach the path row; the player is at "
                         f"{(fb.u8('player_mt_x'), fb.u8('player_mt_y'))}")

    # ---- in-map crossings and ordinary frames, walking east ----
    run_instrumented(BUTTON_RIGHT, 300)
    # ---- the clamp: skipped crossings and ordinary frames ----
    nes.set_buttons(0, BUTTON_RIGHT); nes.run_frames(200); nes.set_buttons(0, 0)
    nes.run_frames(4)
    print(f"  reached cam_x = {fb.u16('cam_x')} (clamp at "
          f"{fb.u16('cam_max_x')})")
    if fb.u16("cam_x") != fb.u16("cam_max_x"):
        raise SystemExit("the walk did not reach the eastern clamp, so the "
                         "skipped-crossing bucket would be empty")
    run_instrumented(BUTTON_RIGHT, 60)
    # ---- vertical streaming WHILE CLAMPED ----
    run_instrumented(BUTTON_UP, 200)
    run_instrumented(BUTTON_DOWN, 200)

    print(f"  {'bucket':<34}{'n':>6}{'min':>7}{'max':>7}{'mean':>8}")
    for key in sorted(buckets):
        xs = buckets[key]
        print(f"  {key:<34}{len(xs):>6}{min(xs):>7}{max(xs):>7}"
              f"{sum(xs)/len(xs):>8.1f}")
    print("  (cycles, stream_update entry to return, jsr excluded)")
    print()

    # ---- complete-frame accounting at the clamp ----
    fb2 = FB.FrameBudget(pathlib.Path(a.rom), sym)
    if not fb2.select_large_map(1) or not fb2.set_state(0):
        raise SystemExit("could not set up the budget pass")
    def goto2(tile):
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
                fb2.nes.run_frames(1)
                fb2.nes.set_buttons(0, 0)
                for _ in range(22):
                    fb2.nes.run_frames(1)
                    if fb2.u8("player_step") == 0:
                        break
                if (fb2.u8("player_mt_x"), fb2.u8("player_mt_y")) != nxt:
                    break
        fb2.nes.set_buttons(0, 0)
        return (fb2.u8("player_mt_x"), fb2.u8("player_mt_y")) == tile

    if not goto2((9, 15)):
        raise SystemExit("the budget pass could not reach the path row")

    worst, overruns, frames = None, 0, 0
    worst_where = None
    for button, n, label in ((BUTTON_RIGHT, 520, "east to the clamp"),
                             (BUTTON_RIGHT, 120, "east, clamped"),
                             (BUTTON_UP, 240, "north, clamped"),
                             (BUTTON_DOWN, 400, "south, clamped"),
                             (BUTTON_LEFT, 240, "west, leaving the clamp")):
        fb2.nes.set_buttons(0, button)
        for _ in range(n):
            f = fb2.measure_frame()
            frames += 1
            if f is None:
                overruns += 1
                continue
            idle = idle_of(f)
            if worst is None or idle < worst:
                worst, worst_where = idle, label
        fb2.nes.set_buttons(0, 0)
        fb2.nes.run_frames(2)

    print("-- complete-frame accounting, every cycle charged incl. the NMI --")
    print(f"  frames measured                 {frames:,}")
    print(f"  WORST complete-frame idle       {worst:,} "
          f"({worst - RESERVATION:+,} against {RESERVATION:,})  "
          f"[{worst_where}]")
    print(f"  frames that overran             {overruns}")
    print(f"  missed deadlines (ROM counter)  {fb2.u16('missed_count')}")
    print(f"  peak queue occupancy (str_qpeak){fb2.u8('str_qpeak'):>6} bytes "
          f"of the 84-byte budget")
    bad = worst < RESERVATION or overruns or fb2.u16("missed_count")
    if bad:
        print("\n*** A RESOURCE CONTRACT IS BREACHED -- stop ***")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
