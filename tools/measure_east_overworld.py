#!/usr/bin/env python3
"""The eastern overworld: sustained traversal, and held input against a solid NPC.

    python3 -I tools/measure_east_overworld.py

Assignment 013 §5's two remaining conditions, with COMPLETE-FRAME accounting
borrowed from tools/frame_budget.py -- every cycle charged, NMI included,
which is the only authority for a headroom claim here.

WHY THIS TERRAIN NEEDS MEASURING SEPARATELY. Until M1-D.5 the overworld's
river ran `W~~W` down columns 14-17 on all thirty rows with no crossing, so the
map was two connected components and **every production CPU figure ever
published for it came from the western half.** The eastern 343 metatiles had
never been streamed by anything. Its collision classes are the same and its
layout is a mirror, so nothing *predicts* a difference -- but §5 asks for the
sustained traversal to be measured rather than extrapolated, and 008's fourth
acceptance condition means an unmeasured region is an unmeasured region.

TWO CONDITIONS:

  * SUSTAINED EASTERN TRAVERSAL -- a long route confined to the eastern half
    and the crossing, walked with a HELD direction so the camera and the
    streamer never settle, with every frame's complete accounting taken and
    the worst reported.

  * HELD INPUT AGAINST A SOLID NPC -- the direction held into `o3`, the still
    solid NPC at (29,14), for long enough that `player_try_step` is refused
    repeatedly. A refusal costs the collision query and no step, so this is
    the condition where interaction, collision and a stationary camera meet.

Both are ordinary gameplay input. Nothing is written to emulated memory, no
state is injected and the production movement contract is untouched.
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

BUTTON = {"up": BUTTON_UP, "down": BUTTON_DOWN,
          "left": BUTTON_LEFT, "right": BUTTON_RIGHT}
STEP_DIR = {(0, -1): "up", (0, 1): "down", (-1, 0): "left", (1, 0): "right"}

#: The production reservation. NOT the 3,750 synthetic one: this is authored
#: content on a production map, so the 4,500-cycle contract applies.
RESERVATION = 4500

#: A route that stays EAST of the river plus the crossing itself. Chosen to
#: cross row and column streaming boundaries in both axes rather than to be
#: long: a straight line along one row streams columns only.
EAST_WAYPOINTS = [(19, 15), (19, 3), (26, 3), (26, 26), (19, 26), (19, 15),
                  (14, 15), (19, 15)]


def idle_of(f):
    return f.get("wait_frame", 0) if f else None


def main() -> int:
    ap = argparse.ArgumentParser()
    b = REPO / "build"
    ap.add_argument("--rom", default=str(b / "jrpg-engine-demo.nes"))
    ap.add_argument("--map", default=str(b / "jrpg-engine-demo.map"))
    ap.add_argument("--dbg", default=str(b / "jrpg-engine-demo.dbg"))
    ap.add_argument("--laps", type=int, default=1)
    ap.add_argument("--block-frames", type=int, default=240)
    a = ap.parse_args()

    sym = maplib.symbols(pathlib.Path(a.map), pathlib.Path(a.dbg))
    fb = FB.FrameBudget(pathlib.Path(a.rom), sym)
    if not fb.select_large_map(1):
        raise SystemExit("could not select the overworld")
    if not fb.set_state(0):
        raise SystemExit("could not reach the production population")

    maps, _ts, walkable = WR.load()
    ow = maps["overworld"]
    # EVERY TRIGGER IS AN OBSTACLE. The village trigger sits at (8,14), ON the
    # path row the crossing uses; a route that avoided only parked NPCs
    # stepped onto it and left the map mid-measurement.
    avoid = WR.route_obstacles(ow)

    print("EASTERN OVERWORLD, complete-frame accounting")
    print(f"  map {fb.u8('demo_map')}, {fb.u8('ent_count')} active entities")
    print(f"  reservation {RESERVATION:,} cycles (production contract)")
    print("  every cycle charged including the NMI; idle is the wait_frame "
          "bucket")
    print()

    worst = None
    worst_where = None
    overruns = incomplete = 0
    frames = 0
    by_class = collections.defaultdict(list)

    def goto(tile, label):
        """Walk to `tile` with the direction HELD, measuring every frame.

        HELD, NOT TAPPED. A tapped walk spends fifteen of every sixteen
        frames with no input and the camera settled, which measures the wrong
        thing: §5 wants sustained traversal. A held direction keeps the next
        step starting on the frame the current one completes, which is what
        makes streaming continuous.
        """
        nonlocal worst, worst_where, overruns, incomplete, frames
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
                for _ in range(20):
                    before = (fb.u8("str_col"), fb.u8("str_row"),
                              fb.u16("cam_x"), fb.u16("cam_y"))
                    f = fb.measure_frame()
                    frames += 1
                    if f is None:
                        overruns += 1
                        continue
                    after = (fb.u8("str_col"), fb.u8("str_row"),
                             fb.u16("cam_x"), fb.u16("cam_y"))
                    tags = []
                    if after[2] != before[2] or after[3] != before[3]:
                        tags.append("camera")
                    if after[0] != before[0]:
                        tags.append("COLUMN-stream")
                    if after[1] != before[1]:
                        tags.append("ROW-stream")
                    if any((fb.u8("ent_flags", i) & 0x80)
                           and fb.u8("ent_step", i) for i in range(8)):
                        tags.append("npc-moving")
                    key = "+".join(tags) or "plain"
                    idle = idle_of(f)
                    by_class[key].append(idle)
                    if worst is None or idle < worst:
                        worst = idle
                        worst_where = (label, key,
                                       (fb.u8("player_mt_x"),
                                        fb.u8("player_mt_y")))
                    if (fb.u8("player_mt_x"), fb.u8("player_mt_y")) == nxt:
                        break
                if (fb.u8("player_mt_x"), fb.u8("player_mt_y")) != nxt:
                    break
        fb.nes.set_buttons(0, 0)
        return (fb.u8("player_mt_x"), fb.u8("player_mt_y")) == tile

    print("-- 1. sustained traversal of the eastern half, direction HELD --")
    for lap in range(a.laps):
        for w in EAST_WAYPOINTS:
            ok = goto(tuple(w), f"lap{lap}->{w}")
            print(f"   lap {lap} -> {str(tuple(w)):9s} "
                  f"{'reached' if ok else '*** NOT REACHED ***'}  "
                  f"worst idle so far {worst:,}")
            if not ok:
                raise SystemExit(f"the eastern route to {w} is not walkable; "
                                 f"the player is at "
                                 f"{(fb.u8('player_mt_x'), fb.u8('player_mt_y'))}")
    fb.nes.set_buttons(0, 0)
    fb.nes.run_frames(4)

    print()
    print("-- 2. held input against o3, the still solid NPC at (29,14) --")
    # Stand north of it and hold DOWN. The step is refused every frame, so
    # `player_try_step` pays the collision query and nothing moves.
    if not goto((29, 13), "approach o3"):
        raise SystemExit("could not reach (29,13)")
    before_blocked = fb.u16("player_blocked")
    before_occ = fb.u8("occ_player_blk") if "occ_player_blk" in sym else 0
    held_worst = None
    held_class = collections.defaultdict(list)
    fb.nes.set_buttons(0, BUTTON_DOWN)
    for _ in range(a.block_frames):
        f = fb.measure_frame()
        frames += 1
        if f is None:
            overruns += 1
            continue
        idle = idle_of(f)
        held_class["held-into-solid"].append(idle)
        if held_worst is None or idle < held_worst:
            held_worst = idle
    fb.nes.set_buttons(0, 0)
    fb.nes.run_frames(4)
    blocked = fb.u16("player_blocked") - before_blocked
    occ = (fb.u8("occ_player_blk") if "occ_player_blk" in sym else 0) - before_occ
    print(f"   {a.block_frames} frames held into o3: "
          f"player_blocked +{blocked}, occ_player_blk +{occ}")
    print(f"   worst complete-frame idle {held_worst:,} "
          f"({held_worst - RESERVATION:+,} against {RESERVATION:,})")
    if blocked == 0:
        raise SystemExit("holding into a solid NPC refused no step at all; "
                         "the player is not where this tool thinks it is")

    print()
    print(f"  {'class':<40}{'n':>5}{'WORST idle':>12}{'margin':>9}")
    for key in sorted(by_class, key=lambda k: min(by_class[k])):
        xs = by_class[key]
        print(f"  {key:<40}{len(xs):>5}{min(xs):>12,}"
              f"{min(xs) - RESERVATION:>+9,}")
    for key, xs in held_class.items():
        print(f"  {key:<40}{len(xs):>5}{min(xs):>12,}"
              f"{min(xs) - RESERVATION:>+9,}")

    all_worst = min(worst, held_worst)
    print()
    print(f"WORST COMPLETE-FRAME IDLE: {all_worst:,} cycles, margin "
          f"{all_worst - RESERVATION:+,} against the {RESERVATION:,}-cycle "
          f"production reservation")
    print(f"  worst traversal frame: {worst:,} at {worst_where}")
    print(f"  frames measured: {frames:,}")
    print(f"  frames that overran or could not be measured: {overruns}")
    print(f"  missed deadlines reported by the ROM: {fb.u16('missed_count')}")
    if all_worst < RESERVATION:
        print("\n*** THE PRODUCTION RESERVATION IS BREACHED -- "
              "stop for architectural review ***")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
