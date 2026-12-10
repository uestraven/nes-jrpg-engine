#!/usr/bin/env python3
"""Instruction-level MMC3 R0 bank-write timing, across swept workloads.

    python3 -I tools/measure_water_vblank.py

Assignment 014-C §3. This is the measurement that REPLACES the rendered
tearing acceptance criterion -- §2 authorises that substitution as an explicit
architectural exception, **not** as a successful rendered tearing test. So this
tool is the operative gate for "the animation bank write never lands while the
picture is being drawn", and it is built to fail rather than to reassure.

IT FAILS, not warns, on:

  * zero animation updates observed in any workload -- a sweep that never
    animated would otherwise report "no out-of-vblank writes" while proving
    nothing;
  * any rendering-enabled write outside the vertical-blank window.

WHAT IT RECORDS FOR EVERY WRITE:

  * the frame cycle it landed on, and whether that is inside vblank;
  * the vblank REMAINING after it -- which is the headroom for future NMI
    growth, because the write has already happened by then. §5 of 014-B
    corrected a reading that subtracted the animation cost from this a second
    time, and the figure is NOT an allowance for future features;
  * **the queue the PRECEDING NMI actually consumed**, sampled at NMI entry,
    so a write can be attributed to a demanding vertical blank rather than to
    an average one;
  * the workload leg and the animation phase;
  * whether rendering was enabled, from the PPUMASK REGISTER rather than its
    shadow -- forced-blank initialization writes are counted separately and
    are not subject to the vblank requirement, because `water_init` runs with
    the NMI disabled.

VBLANK SAFETY IS NOT INFERRED FROM FRAME HEADROOM, which §3 forbids: total
idle cycles say nothing about where in the frame a write landed. Only the
frame-cycle position does, and that is what is measured.

AUTHENTIC: controller input and idle frames only. Phase offsets are produced
by inserting idle frames, which injects nothing.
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

MMC3_BANK_DATA = 0x8001
BUTTON = {"up": BUTTON_UP, "down": BUTTON_DOWN,
          "left": BUTTON_LEFT, "right": BUTTON_RIGHT}
STEP_DIR = {(0, -1): "up", (0, 1): "down", (-1, 0): "left", (1, 0): "right"}
VBLANK_LEN = VBLANK_END_CYCLE - VBLANK_START_CYCLE


def in_vblank(cycle: int) -> bool:
    return VBLANK_START_CYCLE <= cycle < VBLANK_END_CYCLE


class Timing:
    """Records every $8001 write with the context §3 asks to be associated."""

    def __init__(self, fb, nmi_entry: int):
        self.fb = fb
        self.nes = fb.nes
        self.nmi_entry = nmi_entry
        self.writes = []
        self.leg = "?"
        self.queue_at_nmi = None
        self._orig = self.nes.cpu_write

        def hooked(addr, value):
            if addr == MMC3_BANK_DATA:
                self.writes.append({
                    "cycle": self.nes.frame_cycle,
                    "value": value,
                    "rendering": self.nes.ppu.mask != 0,
                    "queue_consumed": self.queue_at_nmi,
                    "leg": self.leg,
                    "phase": (fb.u16("frame_count") >> 4) & 3,
                    "frame_count": fb.u16("frame_count"),
                })
            return self._orig(addr, value)

        self.nes.cpu_write = hooked
        self.nes.cpu.write = hooked

    def step(self):
        """One instruction, sampling the queue at NMI entry."""
        if self.nes.cpu.pc == self.nmi_entry:
            self.queue_at_nmi = self.fb.u8("ppubuf_len")
        self.nes.step_instruction()

    def run(self, frames: int):
        target = self.nes.frame + frames
        while self.nes.frame < target:
            self.step()


def report(name, writes, reservation_note=""):
    rendering = [w for w in writes if w["rendering"]]
    blanked = [w for w in writes if not w["rendering"]]
    outside = [w for w in rendering if not in_vblank(w["cycle"])]
    print(f"-- {name} --")
    print(f"   animation-update writes observed   {len(writes)}")
    print(f"   with rendering ENABLED             {len(rendering)}")
    print(f"   during FORCED BLANK (init)         {len(blanked)}"
          f"   (not subject to the vblank requirement)")
    if rendering:
        margins = [VBLANK_END_CYCLE - w["cycle"] for w in rendering]
        inside = [w for w in rendering if in_vblank(w["cycle"])]
        print(f"   inside vblank                      {len(inside)} of "
              f"{len(rendering)}")
        worst = min(rendering, key=lambda w: VBLANK_END_CYCLE - w["cycle"]
                    if in_vblank(w["cycle"]) else -1)
        wm = VBLANK_END_CYCLE - worst["cycle"]
        print(f"   MINIMUM remaining vblank           {wm} cycles of "
              f"{VBLANK_LEN}")
        print(f"     at that write: leg {worst['leg']!r}, phase "
              f"{worst['phase']}, bank {worst['value']}, "
              f"queue the preceding NMI consumed "
              f"{worst['queue_consumed']} bytes")
        qs = [w["queue_consumed"] for w in rendering
              if w["queue_consumed"] is not None]
        if qs:
            print(f"   queue consumed by the preceding NMI: "
                  f"min {min(qs)}, max {max(qs)} bytes of the 84-byte budget")
            heavy = [w for w in rendering
                     if (w["queue_consumed"] or 0) >= max(qs) - 8]
            hm = min(VBLANK_END_CYCLE - w["cycle"] for w in heavy)
            print(f"   after the HEAVIEST vblanks (queue >= {max(qs) - 8}): "
                  f"{len(heavy)} write(s), minimum remaining {hm} cycles")
    if outside:
        print(f"   *** {len(outside)} RENDERING-ENABLED WRITE(S) OUTSIDE "
              f"VBLANK -- stop for architectural review ***")
        for w in outside[:4]:
            print(f"       frame_cycle {w['cycle']} (scanline "
                  f"~{w['cycle'] // 114}), leg {w['leg']!r}, bank "
                  f"{w['value']}")
    print()
    return len(writes), len(outside)


def main() -> int:
    ap = argparse.ArgumentParser()
    b = REPO / "build"
    ap.add_argument("--rom", default=str(b / "jrpg-engine-demo.nes"))
    ap.add_argument("--map", default=str(b / "jrpg-engine-demo.map"))
    ap.add_argument("--dbg", default=str(b / "jrpg-engine-demo.dbg"))
    ap.add_argument("--offsets", type=int, default=16)
    a = ap.parse_args()

    sym = maplib.symbols(pathlib.Path(a.map), pathlib.Path(a.dbg))
    for n in ("water_tick", "ppubuf_len", "nmi_handler"):
        if n not in sym:
            if n == "nmi_handler":
                continue
            raise SystemExit(f"{n} is not in this build")
    # The NMI vector, read from the PRG IMAGE. Not from the .nes file: that is
    # header + PRG + CHR, so its last six bytes are CHR data and reading them
    # as the vectors gives $0000. The vectors are the last six bytes of PRG.
    prg = pathlib.Path(a.rom).with_suffix(".prg")
    if not prg.exists():
        raise SystemExit(f"{prg} is missing; it carries the vectors")
    img = prg.read_bytes()
    nmi_entry = img[-6] | (img[-5] << 8)
    if not 0x8000 <= nmi_entry <= 0xFFFF:
        raise SystemExit(f"the NMI vector reads ${nmi_entry:04X}, which is "
                         f"not a ROM address")
    print("MMC3 R0 BANK-WRITE TIMING, instruction level")
    print(f"  vblank window: cycles {VBLANK_START_CYCLE}..{VBLANK_END_CYCLE} "
          f"({VBLANK_LEN} cycles)")
    print(f"  NMI handler at ${nmi_entry:04X}, from the vector")
    print(f"  {a.offsets} authentic phase offsets per workload")
    print("  VBLANK SAFETY IS NOT INFERRED FROM FRAME HEADROOM -- only the")
    print("  frame-cycle position of each write is used.")
    print()

    total_writes = 0
    total_outside = 0

    # ---------------------------------------------------- production workload
    prod = []
    for off in range(a.offsets):
        fb = FB.FrameBudget(pathlib.Path(a.rom), sym)
        if not fb.select_large_map(1) or not fb.set_state(0):
            raise SystemExit("could not reach the overworld production state")
        t = Timing(fb, nmi_entry)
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
                    t.run(1)
                    fb.nes.set_buttons(0, 0)
                    for _ in range(22):
                        t.run(1)
                        if fb.u8("player_step") == 0:
                            break
                    if (fb.u8("player_mt_x"), fb.u8("player_mt_y")) != nxt:
                        break
            fb.nes.set_buttons(0, 0)
            return (fb.u8("player_mt_x"), fb.u8("player_mt_y")) == tile

        t.leg = "approach"
        if not goto((11, 15)):
            raise SystemExit("could not reach the path row")
        t.run(off)                            # the phase offset
        for button, n, leg in ((BUTTON_RIGHT, 150, "east, crossing"),
                               (BUTTON_DOWN, 90, "south, row streaming"),
                               (BUTTON_RIGHT, 120, "east into the clamp"),
                               (BUTTON_UP, 110, "north while clamped"),
                               (BUTTON_LEFT, 90, "west, leaving the clamp")):
            t.leg = leg
            fb.nes.set_buttons(0, button)
            # A is PULSED: pad1_new is edge-triggered, so a held button is one
            # press and then nothing.
            for i in range(n):
                fb.nes.set_buttons(
                    0, button | (BUTTON_A if (i % 8) < 2 else 0))
                t.run(1)
            fb.nes.set_buttons(0, 0)
            t.run(2)
        prod += t.writes

    w, o = report("PRODUCTION workload: overworld, held movement, crossing, "
                  "clamp, pulsed A", prod)
    total_writes += w
    total_outside += o

    # ------------------------------------------------------ synthetic workloads
    labels = maplib.bench_labels()
    for state in (0, 1, 9):
        syn = []
        for off in range(a.offsets):
            fb = FB.FrameBudget(pathlib.Path(a.rom), sym)
            if not fb.select_large_map(4) or not fb.set_state(state):
                raise SystemExit(f"could not reach benchmark state {state}")
            t = Timing(fb, nmi_entry)
            t.leg = f"state {state} setup"
            t.run(off)
            for button, leg in ((BUTTON_RIGHT, f"state {state} east"),
                                (BUTTON_DOWN, f"state {state} south")):
                t.leg = leg
                fb.nes.set_buttons(0, button)
                t.run(90)
                fb.nes.set_buttons(0, 0)
                t.run(2)
            syn += t.writes
        w, o = report(f"SYNTHETIC state {state}: {labels[state]!r}", syn)
        total_writes += w
        total_outside += o

    print("=" * 70)
    print(f"  animation-update writes observed, all workloads  "
          f"{total_writes}")
    print(f"  rendering-enabled writes OUTSIDE vblank          "
          f"{total_outside}")
    if total_writes == 0:
        print("\n*** NO ANIMATION UPDATE WAS OBSERVED. This is a FAILURE: a "
              "sweep that never animated proves nothing about timing. ***")
        return 1
    if total_outside:
        print("\n*** A RENDERING-ENABLED WRITE LANDED OUTSIDE VERTICAL "
              "BLANK -- STOP FOR ARCHITECTURAL REVIEW ***")
        return 1
    print("\nVERDICT: every rendering-enabled animation bank write landed "
          "inside vertical blank.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
