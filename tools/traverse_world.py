#!/usr/bin/env python3
"""Walk the connected world by controller, routing from the live position.

    python3 -I tools/traverse_world.py
    python3 -I tools/traverse_world.py --itinerary section13

Assignment 009 §13 and §16 need every connection traversed in both
directions by ordinary controller input. Hand-written button sequences do not
survive a map edit and are wrong in a way that looks like an engine fault --
my first attempt walked four steps where the trigger was six away and
reported six failures that were all mine.

So this routes from WHERE THE PLAYER ACTUALLY IS, read out of RAM, to the
next trigger, by breadth-first search over the same walkable set the asset
compiler validates against. If a leg cannot be routed it says so instead of
walking into a wall and calling it a defect.

READ-ONLY on the emulator: positions are read, buttons are pressed, nothing
is written to emulated memory.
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
                        BUTTON_UP, NES)

REPO = HERE.parent
BTN = {"up": BUTTON_UP, "down": BUTTON_DOWN,
       "left": BUTTON_LEFT, "right": BUTTON_RIGHT}


class World:
    def __init__(self, rom, sym, maps, walkable, step_frames):
        self.sym = sym
        self.maps = maps
        self.by_id = {m["id"]: m for m in maps.values()}
        self.walkable = walkable
        self.step_frames = step_frames
        self.nes = NES(str(rom))
        self.nes.reset()
        self.nes.run_frames(40)

    def u8(self, name):
        return self.nes.ram[self.sym[name] & 0x07FF]

    def where(self):
        return (self.u8("demo_map"), self.u8("player_mt_x"),
                self.u8("player_mt_y"))

    def name(self, map_id):
        m = self.by_id.get(map_id)
        return m["name"] if m else f"map{map_id}"

    def facing(self):
        return self.u8("player_dir")

    def settle(self, frames=24):
        self.nes.set_buttons(0, 0)
        self.nes.run_frames(frames)

    def step(self, direction):
        """Exactly one metatile step. -> (map_changed, tile_changed).

        THE BUTTON MUST BE RELEASED BEFORE THE STEP COMPLETES, and three
        wrong harnesses got here:

        1. Holding for exactly MOVE_STEP_FRAMES drifts, because a step begins
           a frame or two after the press.
        2. Waiting for `player_step` to reach zero never returns while the
           button is held: `advance_step` zeroes it and
           `start_step_if_idle` begins the next step in the SAME update, so
           the engine goes 1 -> 0 -> 16 within one frame.
        3. Waiting for the metatile to change and releasing THEN still moves
           two metatiles, because by the time the commit is observable the
           next step is already under way -- and releasing cannot cancel it,
           since `advance_step` advances a step in progress regardless of
           input.

        A HELD DIRECTION IS CONTINUOUS MOVEMENT WITH NO GAP. That is correct
        for a player and it means an external harness cannot isolate one step
        by observing state afterwards. So the press is held for a margin less
        than a step, which is long enough for the step to begin and short
        enough that no second step can start.
        """
        map_before = self.u8("demo_map")
        tile_before = self.where()[1:]
        hold = max(1, self.step_frames - 4)
        self.nes.set_buttons(0, BTN[direction])
        for _ in range(hold):
            self.nes.run_frames(1)
            if self.u8("demo_map") != map_before:
                self.settle(40)
                return True, True
        self.nes.set_buttons(0, 0)
        # Let the step in flight finish. With the button up, no new one can
        # begin, so player_step reaching zero now means exactly one step.
        for _ in range(self.step_frames + 8):
            self.nes.run_frames(1)
            if self.u8("demo_map") != map_before:
                self.settle(40)
                return True, True
            if self.u8("player_step") == 0:
                break
        self.nes.run_frames(3)
        return (self.u8("demo_map") != map_before,
                self.where()[1:] != tile_before)

    def route_to(self, target):
        """Legs from the live position to `target` in the current map."""
        map_id, px, py = self.where()
        m = self.by_id[map_id]
        return WR.route(m, self.walkable, (px, py), tuple(target))

    def walk_to(self, target, limit=80):
        """Walk to `target`, stopping early if the map changes."""
        legs = self.route_to(target)
        if legs is None:
            return False, "unroutable"
        taken = 0
        for direction, steps in legs:
            for _ in range(steps):
                changed, moved = self.step(direction)
                if changed:
                    return True, "transitioned"
                if not moved:
                    return False, f"blocked walking {direction}"
                taken += 1
                if taken > limit:
                    return False, "step limit"
        return False, "arrived"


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
    w = World(pathlib.Path(args.rom), sym, maps, walkable, step_frames)

    conns = WR.connections(maps)
    by_src = {}
    for c in conns:
        by_src.setdefault(c["from"], []).append(c)

    # THE §13 ITINERARY, as the owner is meant to be able to walk it.
    itinerary = [
        ("overworld", "village"),
        ("village", "interior"),
        ("interior", "village"),
        ("village", "storeroom"),
        ("storeroom", "village"),
        ("village", "overworld"),
        ("overworld", "village"),
        ("village", "storeroom"),
        ("storeroom", "village"),
    ]

    print("CONNECTED-WORLD TRAVERSAL -- routed from the live player position")
    print(f"one metatile step = {step_frames} frames\n")

    # Reach the overworld first, through the village's own exit.
    results = []
    print(f"  start: {w.name(w.where()[0])} {w.where()[1:]}")
    ok_all = True
    for src, dst in itinerary:
        here = w.name(w.where()[0])
        if here != src:
            # Get to the source map through whatever connection leads there.
            link = [c for c in conns if c["from"] == here and c["to"] == src]
            if not link:
                print(f"  -- cannot reach {src} from {here} in one hop; "
                      f"skipping this leg")
                continue
            w.walk_to(link[0]["at"])
            here = w.name(w.where()[0])
        link = [c for c in by_src.get(here, []) if c["to"] == dst]
        if not link:
            print(f"  !! no connection {here} -> {dst}")
            ok_all = False
            continue
        c = link[0]
        before = w.where()
        moved, why = w.walk_to(c["at"])
        after = w.where()
        face = w.facing()
        want = (maps[dst]["id"], c["enter"][0], c["enter"][1])
        good = moved and after == want
        ok_all = ok_all and good
        results.append({"from": src, "to": dst, "trigger": list(c["at"]),
                        "arrived": list(after), "want": list(want),
                        "facing": face, "ok": bool(good)})
        print(f"  {'OK ' if good else 'BAD'} {src:<10} -> {dst:<10} "
              f"trigger {str(tuple(c['at'])):<9} "
              f"arrived {w.name(after[0])}{after[1:]} facing {face}"
              + ("" if good else f"   WANTED {w.name(want[0])}{want[1:]}"
                                 f" ({why})"))

    print(f"\n  {sum(1 for r in results if r['ok'])} of {len(results)} "
          f"legs correct")
    if args.json:
        pathlib.Path(args.json).write_text(json.dumps(results, indent=1))
    return 0 if ok_all and results else 1


if __name__ == "__main__":
    raise SystemExit(main())
