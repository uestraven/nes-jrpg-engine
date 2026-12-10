#!/usr/bin/env python3
"""The deepest the 6502 stack actually goes, instruction by instruction.

    python3 -I tools/measure_stack_depth.py

ASSIGNMENT 016 §4 asks for the stack requirements of each memory approach.
That is answerable by measurement rather than by estimate, so this measures
it: the hardware stack is one page, `$0100-$01FF`, and every byte of it that
the engine does not use is a byte a future system could have — **if the
measurement is trustworthy, and only a worst-observed figure is.**

WHAT IT RECORDS

  * the MINIMUM stack pointer over the whole run, which is the deepest
    nesting reached, and the PC at that moment so the deepest call chain can
    be identified;
  * the minimum reached **inside the NMI handler** separately. The NMI's
    frame is pushed on top of whatever the main thread was doing, so the two
    are not independent: the true worst case is the deepest main-thread
    nesting that can be interrupted, plus the handler's own frame. Measuring
    them separately and adding is **conservative**; measuring only the global
    minimum would already include whatever coincidence the run happened to
    produce, which is not the same thing;
  * a histogram of depth, so a reader can see whether the deepest point is an
    outlier or routine.

WHAT THIS IS NOT. It is **not** an exhaustive worst case. M1-D.0's fourth
acceptance condition applies: these are the sampled workloads, and a call
chain no workload reaches is not measured. A figure from this tool bounds
observed use from below, which is the useful direction for "how much is
left": the free space is at most `sp_min - 1` bytes and may be less.

SP SEMANTICS, because getting them wrong by one is easy. The 6502 stack
pointer addresses `$0100 + sp` and **points at the next free byte**, growing
downward. After reset the engine sets it to `$FF`, so the stack is empty at
`sp = $FF` and `255 - sp` bytes are in use.

AUTHENTIC: controller input and idle frames only. Nothing is injected.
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

STACK_PAGE = 0x0100
STACK_BYTES = 256
BUTTON = {"up": BUTTON_UP, "down": BUTTON_DOWN,
          "left": BUTTON_LEFT, "right": BUTTON_RIGHT}
STEP_DIR = {(0, -1): "up", (0, 1): "down", (-1, 0): "left", (1, 0): "right"}


class StackTrace:
    """Minimum SP overall and inside the NMI, plus a depth histogram."""

    def __init__(self, fb, nmi_entry: int):
        self.fb = fb
        self.nes = fb.nes
        self.nmi_entry = nmi_entry
        self.sp_min = 0xFF
        self.sp_min_pc = None
        self.sp_min_leg = None
        self.nmi_sp_min = 0xFF
        self.nmi_sp_min_pc = None
        self.main_sp_min = 0xFF      # outside the NMI
        self.main_sp_min_pc = None
        self.depth = collections.Counter()
        self.leg = "?"
        self._in_nmi = False
        self._nmi_depth = None

    def step(self):
        nes = self.nes
        if nes.cpu.pc == self.nmi_entry and not self._in_nmi:
            self._in_nmi = True
            # The frame the interrupt itself pushed: PCH, PCL, P.
            self._nmi_depth = nes.cpu.sp
        sp = nes.cpu.sp
        self.depth[255 - sp] += 1
        if sp < self.sp_min:
            self.sp_min, self.sp_min_pc = sp, nes.cpu.pc
            self.sp_min_leg = self.leg
        if self._in_nmi:
            if sp < self.nmi_sp_min:
                self.nmi_sp_min, self.nmi_sp_min_pc = sp, nes.cpu.pc
        else:
            if sp < self.main_sp_min:
                self.main_sp_min, self.main_sp_min_pc = sp, nes.cpu.pc
        nes.step_instruction()
        if self._in_nmi and self._nmi_depth is not None \
                and nes.cpu.sp > self._nmi_depth:
            self._in_nmi = False
            self._nmi_depth = None

    def run(self, frames: int):
        target = self.nes.frame + frames
        while self.nes.frame < target:
            self.step()


def name_at(sym_by_addr, pc):
    """The nearest symbol at or below `pc`, so a PC can be attributed."""
    best = None
    for addr, names in sym_by_addr.items():
        if addr <= pc and (best is None or addr > best[0]):
            best = (addr, names)
    if best is None:
        return f"${pc:04X}"
    return f"{sorted(best[1])[0]}+{pc - best[0]} (${pc:04X})"


def report(name, t, sym_by_addr):
    used = 255 - t.sp_min
    print(f"-- {name} --")
    print(f"   instructions sampled              {sum(t.depth.values())}")
    print(f"   MINIMUM stack pointer             ${t.sp_min:02X} "
          f"-> {used} byte(s) in use at the deepest point")
    print(f"     at {name_at(sym_by_addr, t.sp_min_pc)}, leg "
          f"{t.sp_min_leg!r}")
    print(f"   deepest OUTSIDE the NMI           ${t.main_sp_min:02X} "
          f"-> {255 - t.main_sp_min} byte(s)")
    print(f"     at {name_at(sym_by_addr, t.main_sp_min_pc)}")
    if t.nmi_sp_min < 0xFF:
        print(f"   deepest INSIDE the NMI            ${t.nmi_sp_min:02X} "
              f"-> {255 - t.nmi_sp_min} byte(s)")
        print(f"     at {name_at(sym_by_addr, t.nmi_sp_min_pc)}")
        print(f"   conservative sum (main + NMI)     "
              f"{255 - t.main_sp_min} + "
              f"{t.main_sp_min - t.nmi_sp_min if t.nmi_sp_min < t.main_sp_min else 255 - t.nmi_sp_min}"
              f" = see the note below")
    total = sum(t.depth.values())
    print("   depth distribution (bytes in use):")
    for lo in range(0, 64, 8):
        n = sum(v for k, v in t.depth.items() if lo <= k < lo + 8)
        if n:
            bar = "#" * int(round(40.0 * n / total))
            print(f"     {lo:2d}-{lo + 7:2d}  {n:9d}  "
                  f"{100.0 * n / total:5.1f}%  {bar}")
    deep = sum(v for k, v in t.depth.items() if k >= 64)
    if deep:
        print(f"     64+    {deep:9d}  {100.0 * deep / total:5.1f}%")
    print()
    return used


def main() -> int:
    ap = argparse.ArgumentParser()
    b = REPO / "build"
    ap.add_argument("--rom", default=str(b / "jrpg-engine-demo.nes"))
    ap.add_argument("--map", default=str(b / "jrpg-engine-demo.map"))
    ap.add_argument("--dbg", default=str(b / "jrpg-engine-demo.dbg"))
    a = ap.parse_args()

    rom = pathlib.Path(a.rom)
    sym = maplib.symbols(pathlib.Path(a.map), pathlib.Path(a.dbg))
    # Code symbols only: a zero-page variable at $0012 would otherwise be
    # "nearest" to every PC below $8000, which none of these are.
    sym_by_addr = {}
    for n, addr in sym.items():
        if addr >= 0x8000:
            sym_by_addr.setdefault(addr, set()).add(n)

    prg = rom.with_suffix(".prg")
    if not prg.exists():
        raise SystemExit(f"{prg} is missing; it carries the vectors")
    img = prg.read_bytes()
    nmi_entry = img[-6] | (img[-5] << 8)

    print("6502 HARDWARE STACK DEPTH, instruction level")
    print(f"  the stack is one page: ${STACK_PAGE:04X}-"
          f"${STACK_PAGE + STACK_BYTES - 1:04X}, {STACK_BYTES} bytes")
    print("  SP points at the NEXT FREE byte and grows down, so with SP = $FF")
    print("  the stack is empty and 255 - SP bytes are in use.")
    print(f"  NMI handler at ${nmi_entry:04X}, from the vector")
    print("  SAMPLED, NOT EXHAUSTIVE: a call chain no workload reaches is")
    print("  not measured. The figures bound OBSERVED use.")
    print()

    worst = 0
    labels = maplib.bench_labels()

    # ------------------------------------------------- production workload
    fb = FB.FrameBudget(rom, sym)
    if not fb.select_large_map(1) or not fb.set_state(0):
        raise SystemExit("could not reach the overworld production state")
    t = StackTrace(fb, nmi_entry)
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
    for button, n, leg in ((BUTTON_RIGHT, 140, "east, column crossings"),
                           (BUTTON_DOWN, 90, "south, row streaming"),
                           (BUTTON_RIGHT, 110, "east into the clamp"),
                           (BUTTON_UP, 100, "north while clamped"),
                           (BUTTON_LEFT, 90, "west, leaving the clamp"),
                           (None, 60, "standing still")):
        t.leg = leg
        for i in range(n):
            held = 0 if button is None else button
            fb.nes.set_buttons(0, held | (BUTTON_A if (i % 8) < 2 else 0))
            t.run(1)
        fb.nes.set_buttons(0, 0)
        t.run(2)
    worst = max(worst, report(
        "PRODUCTION: overworld, crossings, clamp, interaction", t,
        sym_by_addr))
    prod = t

    # ------------------------------------------------- synthetic workloads
    syn = {}
    for state in (0, 1, 9):
        fb = FB.FrameBudget(rom, sym)
        if not fb.select_large_map(4) or not fb.set_state(state):
            raise SystemExit(f"could not reach benchmark state {state}")
        t = StackTrace(fb, nmi_entry)
        for button, n, leg in ((BUTTON_RIGHT, 120, f"state {state} east"),
                               (BUTTON_DOWN, 120, f"state {state} south"),
                               (None, 40, f"state {state} idle")):
            t.leg = leg
            fb.nes.set_buttons(0, 0 if button is None else button)
            t.run(n)
            fb.nes.set_buttons(0, 0)
            t.run(2)
        worst = max(worst, report(
            f"SYNTHETIC state {state}: {labels[state]!r}", t, sym_by_addr))
        syn[state] = t

    # ---------------------------------------------- a scene load, which is
    # the deepest thing the engine does outside the main loop
    fb = FB.FrameBudget(rom, sym)
    t = StackTrace(fb, nmi_entry)
    t.leg = "boot and scene load"
    t.run(40)
    worst = max(worst, report("BOOT AND THE FIRST SCENE LOAD", t,
                              sym_by_addr))

    main_deepest = min([prod.main_sp_min] + [x.main_sp_min
                                             for x in syn.values()])
    nmi_deepest = min([prod.nmi_sp_min] + [x.nmi_sp_min
                                           for x in syn.values()])
    print("=" * 70)
    print(f"  deepest observed, any workload      {worst} bytes")
    print(f"  deepest MAIN-THREAD nesting         {255 - main_deepest} bytes")
    print(f"  deepest NMI frame observed          "
          f"{255 - nmi_deepest} bytes total depth while in the handler")
    print()
    print("  THE TWO ARE NOT INDEPENDENT. The NMI's frame is pushed on top of")
    print("  whatever the main thread was doing, so a conservative worst case")
    print("  is the deepest main-thread nesting PLUS the handler's own frame")
    print("  -- not the larger of the two. The handler's own frame is the")
    print("  interrupt's 3 bytes plus its 3 pushes plus its deepest internal")
    print("  call, which is queue_flush.")
    print()
    print(f"  stack page                          {STACK_BYTES} bytes")
    print(f"  observed headroom                   "
          f"at most {STACK_BYTES - 1 - worst} bytes")
    print()
    print("  SAMPLED, NOT EXHAUSTIVE. This bounds observed use; a deeper call")
    print("  chain that no workload reached is not measured, and any future")
    print("  system's own nesting adds to these figures rather than fitting")
    print("  inside them.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
