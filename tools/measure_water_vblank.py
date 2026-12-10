#!/usr/bin/env python3
"""Instruction-level MMC3 R0 bank-write timing, across swept workloads.

    python3 -I tools/measure_water_vblank.py

Assignment 014-C §3. This is the measurement that REPLACES the rendered
tearing acceptance criterion -- §2 authorises that substitution as an explicit
architectural exception, **not** as a successful rendered tearing test. So this
tool is the operative gate for "the animation bank write never lands while the
picture is being drawn", and it is built to fail rather than to reassure.

IT FAILS, not warns, on:

  * zero R0 animation updates observed in **any one** of the required
    workloads, checked per workload and not merely in aggregate -- a sweep
    that never animated would otherwise report "no out-of-vblank writes"
    while proving nothing, and an aggregate count lets one silent workload
    hide behind the others. Assignment 015 §9 found exactly that gap between
    this tool's documentation and its verdict;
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

MMC3_BANK_SELECT = 0x8000
MMC3_BANK_DATA = 0x8001
BUTTON = {"up": BUTTON_UP, "down": BUTTON_DOWN,
          "left": BUTTON_LEFT, "right": BUTTON_RIGHT}
STEP_DIR = {(0, -1): "up", (0, 1): "down", (-1, 0): "left", (1, 0): "right"}
VBLANK_LEN = VBLANK_END_CYCLE - VBLANK_START_CYCLE


#: PPUMASK bit 3 enables the background and bit 4 enables sprites. NOTHING
#: ELSE IN THE REGISTER TURNS RENDERING ON: bits 0-2 are greyscale and the two
#: left-column masks, bits 5-7 are colour emphasis. Assignment 015-A §9
#: requires the actual enable bits be used, and this tool previously tested
#: `mask != 0` -- which calls a frame with only colour emphasis set
#: "rendering", and which M1-D.4's interaction feedback writes.
PPUMASK_RENDER_BITS = 0x18


def rendering_enabled(mask: int) -> bool:
    return bool(mask & PPUMASK_RENDER_BITS)


def in_vblank(cycle: int) -> bool:
    return VBLANK_START_CYCLE <= cycle < VBLANK_END_CYCLE


class Timing:
    """Records every MMC3 **R0** bank-data write with its context.

    R0 IS DISTINGUISHED FROM EVERY OTHER BANK-DATA WRITE, which assignment 015
    §9 requires. `mmc3_set_bank` writes the register INDEX to $8000 and the
    value to $8001, so a hook on $8001 alone cannot tell an animation update
    from a PRG or sprite bank change -- and `world_configure_banks` performs
    six of the latter on every scene load. The bank-select shadow is tracked
    here and only index 0 counts as an animation write.

    THE QUEUE FIGURES ARE TWO DIFFERENT THINGS, also §9. The length at NMI
    entry is what the handler was ASKED to drain; confirmed consumption is
    entry minus the length when the handler returns. They are equal whenever
    the handler drains the queue completely, which is the normal case -- but
    they are recorded separately so that a partial drain is visible instead of
    being reported as consumption.
    """

    def __init__(self, fb, nmi_entry: int):
        self.fb = fb
        self.nes = fb.nes
        self.nmi_entry = nmi_entry
        self.writes = []
        self.other_bank_writes = 0
        self.leg = "?"
        self.select = None          # last index written to $8000
        self.queue_at_entry = None
        self.queue_consumed = None
        self._nmi_depth = None
        self._orig = self.nes.cpu_write

        def hooked(addr, value):
            if addr == MMC3_BANK_SELECT:
                # The low three bits are the register index; the high bits are
                # the CHR/PRG inversion mode and are not part of it.
                self.select = value & 0x07
            elif addr == MMC3_BANK_DATA:
                if self.select == 0:
                    self.writes.append({
                        "cycle": self.nes.frame_cycle,
                        "value": value,
                        "rendering": rendering_enabled(self.nes.ppu.mask),
                        "queue_at_entry": self.queue_at_entry,
                        "queue_consumed": self.queue_consumed,
                        "leg": self.leg,
                        "phase": (fb.u16("frame_count") >> 4) & 3,
                        "frame_count": fb.u16("frame_count"),
                    })
                else:
                    self.other_bank_writes += 1
            return self._orig(addr, value)

        self.nes.cpu_write = hooked
        self.nes.cpu.write = hooked

    def step(self):
        """One instruction, bracketing the NMI to measure the queue."""
        if self.nes.cpu.pc == self.nmi_entry and self._nmi_depth is None:
            self._nmi_depth = self.nes.cpu.sp
            self.queue_at_entry = self.fb.u8("ppubuf_len")
        self.nes.step_instruction()
        if self._nmi_depth is not None and self.nes.cpu.sp > self._nmi_depth:
            # The handler has returned: RTI has popped its three bytes.
            self.queue_consumed = (self.queue_at_entry
                                   - self.fb.u8("ppubuf_len"))
            self._nmi_depth = None

    def run(self, frames: int):
        target = self.nes.frame + frames
        while self.nes.frame < target:
            self.step()


def report(name, writes, other=0):
    rendering = [w for w in writes if w["rendering"]]
    blanked = [w for w in writes if not w["rendering"]]
    outside = [w for w in rendering if not in_vblank(w["cycle"])]
    print(f"-- {name} --")
    print(f"   R0 animation-update writes         {len(writes)}")
    print(f"   other bank-data writes (not R0)    {other}"
          f"   (PRG and sprite banks; excluded)")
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
              f"queue at NMI entry {worst['queue_at_entry']}, "
              f"confirmed consumed {worst['queue_consumed']}")
        ent = [w["queue_at_entry"] for w in rendering
               if w["queue_at_entry"] is not None]
        con = [w["queue_consumed"] for w in rendering
               if w["queue_consumed"] is not None]
        if ent:
            print(f"   queue LENGTH AT NMI ENTRY (asked to drain): "
                  f"min {min(ent)}, max {max(ent)} of the 84-byte budget")
        if con:
            print(f"   queue CONFIRMED CONSUMED (entry - length at return): "
                  f"min {min(con)}, max {max(con)}")
            partial = [w for w in rendering
                       if w["queue_at_entry"] is not None
                       and w["queue_consumed"] is not None
                       and w["queue_consumed"] != w["queue_at_entry"]]
            print(f"   writes whose preceding NMI drained PARTIALLY: "
                  f"{len(partial)}")
            heavy = [w for w in rendering
                     if (w["queue_consumed"] or 0) >= max(con) - 8]
            hm = min(VBLANK_END_CYCLE - w["cycle"] for w in heavy)
            print(f"   after the HEAVIEST vblanks (consumed >= {max(con) - 8}):"
                  f" {len(heavy)} write(s), minimum remaining {hm} cycles")
    if outside:
        print(f"   *** {len(outside)} RENDERING-ENABLED WRITE(S) OUTSIDE "
              f"VBLANK -- stop for architectural review ***")
        for w in outside[:4]:
            print(f"       frame_cycle {w['cycle']} (scanline "
                  f"~{w['cycle'] // 114}), leg {w['leg']!r}, bank "
                  f"{w['value']}")
    print()
    # THE FIRST FIGURE IS THE RENDERING-ENABLED COUNT, NOT THE TOTAL.
    # Assignment 015-A §9: a forced-blank initialization write must not
    # satisfy the per-workload nonzero requirement. `water_init` runs once per
    # scene load with the NMI disabled, so every workload sees at least one
    # of those -- and counting it would let a workload that never animated
    # while the picture was being drawn pass the very check that exists to
    # catch it.
    return len(rendering), len(outside)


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
    #: workload name -> R0 animation writes observed. The verdict requires
    #: EVERY required workload to be non-empty, which 015 §9 found the
    #: aggregate check did not enforce: one workload observing nothing would
    #: have been masked by the others.
    per_workload = {}

    # ---------------------------------------------------- production workload
    prod = []
    prod_other = 0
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
        prod_other += t.other_bank_writes

    name = "PRODUCTION: overworld, held movement, crossing, clamp, pulsed A"
    w, o = report(name, prod, prod_other)
    per_workload[name] = w
    total_writes += w
    total_outside += o

    # ------------------------------------------------------ synthetic workloads
    labels = maplib.bench_labels()
    for state in (0, 1, 9):
        syn = []
        syn_other = 0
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
            syn_other += t.other_bank_writes
        name = f"SYNTHETIC state {state}: {labels[state]!r}"
        w, o = report(name, syn, syn_other)
        per_workload[name] = w
        total_writes += w
        total_outside += o

    print("=" * 70)
    print(f"  rendering-enabled R0 animation writes, all       "
          f"{total_writes}")
    print(f"  rendering-enabled writes OUTSIDE vblank          "
          f"{total_outside}")
    print("  per-workload RENDERING-ENABLED R0 write counts (every one must")
    print("  be non-zero; a forced-blank init write does NOT count):")
    empty = []
    for name, n in per_workload.items():
        print(f"    {n:>6}  {name}")
        if n == 0:
            empty.append(name)
    if empty:
        print("\n*** NO RENDERING-ENABLED R0 ANIMATION UPDATE WAS OBSERVED "
              "IN: " + "; ".join(empty) + ". This is a FAILURE. A workload "
              "that never animated WHILE THE PICTURE WAS BEING DRAWN proves "
              "nothing about its timing. An aggregate count would have "
              "hidden it -- assignment 015 §9 -- and so would counting the "
              "forced-blank water_init write every scene load performs, "
              "which is 015-A §9. ***")
        return 1
    if total_writes == 0:
        print("\n*** NO ANIMATION UPDATE WAS OBSERVED ANYWHERE. FAILURE. ***")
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
