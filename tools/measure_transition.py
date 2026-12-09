#!/usr/bin/env python3
"""The five intervals of a map transition, measured separately.

    python3 -I tools/measure_transition.py

Assignment 009's pre-artistic-review correction §4 asks for five durations
that are easy to conflate into one "transition took N frames":

  1. FINAL MOVEMENT STEP      the step that lands on the trigger. Ordinary
                              movement, not transition cost at all.
  2. ACTIVATION TO FIRST       trigger fires -> the first frame of the
     VISIBLE DESTINATION       destination the player can actually see.
  3. FULLY BLACK INTERVAL      frames with rendering disabled. The loader.
  4. FADE COMPLETION           for Candidate B, when the palettes are back to
                              the authored values.
  5. CONTROL RESUMPTION        when the player's input moves them again.

They are different numbers with different causes, and only (3) is the loader.

ALSO REPORTS LINKED RAM, read from the build's own ld65 map rather than summed
by hand -- §4 asks for that specifically, because a hand-summed figure is how
the review document ended up describing a seven-byte allocation as nineteen.

READ-ONLY. Positions are read and buttons pressed; nothing is written to
emulated memory.
"""
import argparse
import json
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import maplib  # noqa: E402
import world_routes as WR  # noqa: E402
from nesemu.nes import (BUTTON_B, BUTTON_DOWN, BUTTON_LEFT,  # noqa: E402
                        BUTTON_RIGHT, BUTTON_START, BUTTON_UP, NES)

REPO = HERE.parent
BTN = {"up": BUTTON_UP, "down": BUTTON_DOWN,
       "left": BUTTON_LEFT, "right": BUTTON_RIGHT}
FPS = 60.0988
RENDER_BITS = 0x18


def linked_ram(map_path):
    """RAM committed, from the linker map. Not summed by hand."""
    segs = maplib.parse_segments(map_path)
    parts = {n: segs[n]["size"] for n in ("ZEROPAGE", "OAM", "PPUQUEUE", "BSS")
             if n in segs}
    total = sum(parts.values()) + 256        # the stack page
    return parts, total, 2048 - total


class Probe:
    def __init__(self, rom, sym, step_frames):
        self.sym = sym
        self.step_frames = step_frames
        self.nes = NES(str(rom))
        self.nes.reset()
        self.nes.run_frames(40)

    def u8(self, n):
        return self.nes.ram[self.sym[n] & 0x07FF]

    def pos(self):
        return (self.u8("demo_map"), self.u8("player_mt_x"),
                self.u8("player_mt_y"))

    def rendering(self):
        return bool(self.u8("ppu_mask") & RENDER_BITS)

    def select_style(self, want):
        """Cycle START+B until `want` is selected. Returns the gesture count.

        The toggle now CYCLES three candidates rather than flipping two, so
        reaching B2 takes two gestures and reaching A from B2 takes one. A
        bounded loop that returns the count is also the toggle's own test:
        if the cycle did not advance, this never reaches `want`.
        """
        for n in range(8):
            if self.u8("trans_style") == want:
                return n
            for btn, f in ((BUTTON_START, 5), (BUTTON_START | BUTTON_B, 5),
                           (BUTTON_START, 5), (0, 5)):
                self.nes.set_buttons(0, btn)
                self.nes.run_frames(f)
        return None

    def step(self, direction):
        """One metatile step, releasing before it completes."""
        tile = self.pos()[1:]
        m = self.u8("demo_map")
        self.nes.set_buttons(0, BTN[direction])
        for _ in range(max(1, self.step_frames - 4)):
            self.nes.run_frames(1)
            if self.u8("demo_map") != m:
                return True
        self.nes.set_buttons(0, 0)
        for _ in range(self.step_frames + 8):
            self.nes.run_frames(1)
            if self.u8("demo_map") != m:
                return True
            if self.u8("player_step") == 0:
                break
        self.nes.run_frames(3)
        return False

    def measure(self, route, authored_bg):
        """Walk `route` and time the five intervals of its last step."""
        for i, (direction, n) in enumerate(route["legs"]):
            last = i == len(route["legs"]) - 1
            for s in range(n):
                if last and s == n - 1:
                    break
                if self.step(direction):
                    return None

        direction = route["legs"][-1][0]
        m0 = self.u8("demo_map")
        t = {"final_step": None, "activation_to_visible": None,
             "black": 0, "fade_done": None, "control": None}
        frame = 0
        activation = None
        first_visible = None
        sawBlank = False
        bright_at = None
        self.nes.set_buttons(0, BTN[direction])
        released = False
        for frame in range(1, 260):
            self.nes.run_frames(1)
            rendering = self.rendering()
            if not rendering:
                sawBlank = True
                t["black"] += 1
            if activation is None and self.u8("demo_map") != m0:
                # THE TRIGGER FIRED. The final movement step ends here: the
                # step that landed on the trigger is ordinary movement.
                activation = frame
                t["final_step"] = frame
                self.nes.set_buttons(0, 0)
                released = True
            if (activation is not None and sawBlank and rendering
                    and first_visible is None):
                first_visible = frame
                t["activation_to_visible"] = frame - activation
            if (first_visible is not None and t["fade_done"] is None
                    and self.u8("fade_level") == 0):
                t["fade_done"] = frame - activation
            if first_visible is not None and t["fade_done"] is not None:
                break
        if not released:
            self.nes.set_buttons(0, 0)
        if first_visible is None:
            return None

        # CONTROL RESUMPTION: how long after the first visible frame before a
        # fresh press actually moves the player a metatile.
        before = self.pos()[1:]
        self.nes.set_buttons(0, BTN[direction])
        for n in range(1, self.step_frames * 3):
            self.nes.run_frames(1)
            if self.pos()[1:] != before:
                t["control"] = n
                break
        self.nes.set_buttons(0, 0)
        self.nes.run_frames(self.step_frames)
        return t


def main():
    ap = argparse.ArgumentParser()
    b = REPO / "build"
    ap.add_argument("--rom", default=str(b / "jrpg-engine-demo.nes"))
    ap.add_argument("--map", default=str(b / "jrpg-engine-demo.map"))
    ap.add_argument("--dbg", default=str(b / "jrpg-engine-demo.dbg"))
    ap.add_argument("--json", default="")
    args = ap.parse_args()

    sym = maplib.symbols(pathlib.Path(args.map), pathlib.Path(args.dbg))
    maps, ts, walkable = WR.load()
    step_frames = WR.engine_const("MOVE_STEP_FRAMES")
    authored_bg = [int(c, 16) for pal in ts["palettes"]
                   for c in pal["colours"]]

    print("TRANSITION TIMING -- the five intervals of §4, measured apart")
    print(f"one metatile step = {step_frames} frames; "
          f"{FPS:.4f} frames per second\n")

    # The village's exit is the longest walk and the most representative.
    route = {"legs": [("down", 6)]}
    out = {}
    for style, name in ((0, "A, abrupt"), (1, "B, fade"),
                        (2, "B2, slow fade (diagnostic)")):
        p = Probe(pathlib.Path(args.rom), sym, step_frames)
        gestures = p.select_style(style)
        if gestures is None:
            print(f"!! could not select style {style}", file=sys.stderr)
            return 1
        print(f"  [selected style {style} after {gestures} START+B "
              f"gesture(s)]")
        t = p.measure(route, authored_bg)
        if t is None:
            print(f"!! {name}: the transition did not complete",
                  file=sys.stderr)
            return 1
        out[name] = t
        print(f"  Candidate {name}")
        rows = [
            ("final movement step, press to activation", t["final_step"]),
            ("activation -> first visible destination", t["activation_to_visible"]),
            ("fully black interval (rendering off)", t["black"]),
            ("activation -> palettes fully restored", t["fade_done"]),
            ("first visible -> control moves the player", t["control"]),
        ]
        for label, frames in rows:
            if frames is None:
                print(f"    {label:<44} -")
            else:
                print(f"    {label:<44}{frames:>4} frames "
                      f"({1000.0 * frames / FPS:6.1f} ms)")
        print()

    parts, total, free = linked_ram(pathlib.Path(args.map))
    print("LINKED RAM, from the build's own ld65 map -- not summed by hand")
    for n, v in parts.items():
        print(f"  {n:<12}{v:>6}")
    print(f"  {'stack page':<12}{256:>6}")
    print(f"  {'committed':<12}{total:>6} of 2,048")
    print(f"  {'unallocated':<12}{free:>6}")

    if args.json:
        pathlib.Path(args.json).write_text(json.dumps(
            {"intervals": out, "ram": {"parts": parts, "committed": total,
                                       "free": free}}, indent=1))
        print(f"\nwritten to {args.json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
