#!/usr/bin/env python3
"""Decompose the production ROM's worst frame -- a metatile row crossing.

Produces the absolute cycle table Assignment 008's preliminary architecture
response asks for (item 5): row preparation, attribute processing, queue
construction and the other contributors to the 21,950-cycle `stream_row`.

    python3 -I tools/profile_stream_row.py

WHY A PROFILER AND NOT THE INTERVAL TIMER. `tools/measure_entities.py` times
one routine at a time between its entry and its return, which gives INCLUSIVE
cost and cannot say where the time inside went. The figures here are EXCLUSIVE:
each instruction's cycles are charged to the innermost named routine on the
call stack, so the parts sum to the whole and the residual is visible as
`stream_row` itself. A decomposition whose parts do not sum to the total is not
a decomposition.

HOW THE CALL STACK IS TRACKED. A routine is entered when the program counter
reaches its first instruction, and left when the stack pointer rises back above
where it was on entry. That is exact for `jsr`/`rts` and for this codebase,
which uses no computed returns and no stack tricks. An NMI inside the measured
interval would charge the handler's cycles to whichever routine it interrupted,
so an invocation that takes one is DISCARDED and counted -- the figures are
from clean invocations only.

READ-ONLY. Nothing here writes emulator memory, patches the ROM or injects
state. Assignment 008's response item "do not modify the accepted production
streaming implementation" is respected absolutely: this tool measures the
shipped code and changes nothing.
"""
import argparse
import collections
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import maplib  # noqa: E402
from nesemu.nes import (BUTTON_A, BUTTON_DOWN, BUTTON_LEFT, BUTTON_RIGHT,  # noqa
                        BUTTON_UP, NES)

REPO = HERE.parent
FRAME_CYCLES = 29781

# The routines the row and column paths are built from. Every one is a real
# symbol in the production map; the profiler charges exclusive time to the
# innermost of them, so `stream_row` and `stream_column` end up holding only
# their own loop and arithmetic.
WATCH = [
    # the two line paths
    "stream_row", "stream_column",
    # staging: where a world tile comes from
    "world_tile_at", "world_palette_at", "column_metatile", "row_metatile",
    "cam_tile_col", "cam_tile_row", "cam_tiles", "vrow_reduce",
    "cam_cache_prime", "cam_cache_col", "cam_cache_row",
    # attribute processing
    "stream_row_attrs", "stream_attr_quadrants", "stream_attr_column",
    "stream_attr_switch", "attr_track_owner", "attr_set_owner",
    "attr_merge_field", "attr_queue_byte", "attr_index", "attr_shift",
    "stream_attr_apply",
    # queue construction
    "stream_tile_addr", "stream_queue_bytes", "stream_count_overflow",
    # sprite composition (008-B)
    "ms_init", "ms_begin", "ms_end", "ms_draw_16x16", "ms_draw_16x16_at",
    "player_screen_pos", "ent_screen_pos", "draw_player",
]

# How the parts group in the report. Assignment 008's response names four
# groups; the fifth catches anything that would otherwise be invisible.
GROUPS = [
    ("row preparation (world -> row buffer)",
     ["world_tile_at", "world_palette_at", "column_metatile", "row_metatile"]),
    ("coordinate arithmetic",
     ["cam_tile_col", "cam_tile_row", "cam_tiles", "vrow_reduce",
      "cam_cache_prime", "cam_cache_col", "cam_cache_row"]),
    ("attribute processing",
     ["stream_row_attrs", "stream_attr_quadrants", "stream_attr_column",
      "stream_attr_switch", "attr_track_owner", "attr_set_owner",
      "attr_merge_field", "attr_queue_byte", "attr_index", "attr_shift",
      "stream_attr_apply"]),
    ("queue construction",
     ["stream_tile_addr", "stream_queue_bytes", "stream_count_overflow"]),
    ("the line routine's own loop and control flow",
     ["stream_row", "stream_column"]),
    ("sprite composition",
     ["ms_init", "ms_begin", "ms_end", "ms_draw_16x16", "ms_draw_16x16_at",
      "player_screen_pos", "ent_screen_pos", "draw_player"]),
]


class Profiler:
    def __init__(self, rom, sym):
        self.sym = sym
        self.nes = NES(str(rom))
        self.nes.reset()
        self.nes.run_frames(10)
        # Only the symbols this ROM actually has. The optimized build adds
        # cam_cache_*; the baseline does not, and the same tool must profile
        # both so the comparison is of equivalent workloads and not of two
        # different measurement methods.
        self.entries = {sym[n]: n for n in WATCH if n in sym}
        self.absent = [n for n in WATCH if n not in sym]
        self.nmi = sym["nmi_handler"]

    def u8(self, name, offset=0):
        return self.nes.ram[(self.sym[name] & 0x07FF) + offset]

    def press(self, mask, settle=90):
        self.nes.set_buttons(0, mask)
        for _ in range(settle):
            self.nes.run_frames(1)
            if self.u8("pad1") == mask:
                break
        self.nes.run_frames(3)
        self.nes.set_buttons(0, 0)
        for _ in range(settle):
            self.nes.run_frames(1)
            if self.u8("pad1") == 0:
                break
        self.nes.run_frames(2)

    def select_large_map(self):
        for _ in range(4):
            self.press(maplib.world_map_select_mask())   # B held + A
        return self.u8("demo_map") == 4

    def profile(self, target, button, want=6, step_limit=4000000):
        """-> (list of {routine: exclusive cycles}, inclusive totals, dropped)

        One dict per clean invocation of `target`.
        """
        cpu = self.nes.cpu
        entry = self.sym[target]
        runs, totals, dropped = [], [], 0
        self.nes.set_buttons(0, button)
        while len(runs) < want and step_limit > 0:
            step_limit -= 1
            if cpu.pc != entry:
                self.nes.step_instruction()
                continue

            # ---- one invocation ----
            excl = collections.Counter()
            stack = [(target, cpu.sp)]
            start = cpu.cycles
            dirty = False
            while stack and step_limit > 0:
                step_limit -= 1
                pc, before = cpu.pc, cpu.cycles
                if pc == self.nmi:
                    dirty = True
                elif pc in self.entries and pc != stack[-1][0] \
                        and self.entries[pc] != stack[-1][0]:
                    stack.append((self.entries[pc], cpu.sp))
                self.nes.step_instruction()
                excl[stack[-1][0]] += cpu.cycles - before
                # Unwind every frame the stack pointer has passed.
                while len(stack) > 1 and cpu.sp >= stack[-1][1] + 2:
                    stack.pop()
                if len(stack) == 1 and cpu.sp >= stack[0][1] + 2:
                    stack.pop()
            if dirty:
                dropped += 1
            else:
                runs.append(excl)
                totals.append(cpu.cycles - start)
        self.nes.set_buttons(0, 0)
        self.nes.run_frames(2)
        return runs, totals, dropped


def report(label, runs, totals, dropped):
    if not runs:
        print(f"\n  {label}: no clean invocation observed "
              f"({dropped} discarded for an NMI)")
        return
    # The WORST invocation, not the mean: a budget is about the worst frame.
    worst = max(range(len(runs)), key=lambda i: totals[i])
    excl, total = runs[worst], totals[worst]
    print(f"\n{'=' * 78}")
    print(f"{label}   worst of {len(runs)} clean invocations: "
          f"{total:,} cycles  ({100.0 * total / FRAME_CYCLES:.1f}% of a frame)")
    if dropped:
        print(f"  ({dropped} invocations discarded: an NMI landed inside)")
    print("=" * 78)
    print(f"  {'group / routine':<48}{'cycles':>9}{'% of it':>9}")
    accounted = 0
    for gname, members in GROUPS:
        gtotal = sum(excl.get(m, 0) for m in members)
        if gtotal == 0:
            continue
        accounted += gtotal
        print(f"  {gname:<48}{gtotal:>9,}{100.0 * gtotal / total:>8.1f}%")
        for m in members:
            if excl.get(m):
                print(f"      {m:<44}{excl[m]:>9,}"
                      f"{100.0 * excl[m] / total:>8.1f}%")
    leftover = total - accounted
    if leftover:
        print(f"  {'unattributed (callers outside the watch list)':<48}"
              f"{leftover:>9,}{100.0 * leftover / total:>8.1f}%")
    print(f"  {'TOTAL':<48}{total:>9,}{100.0:>8.1f}%")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rom", default=str(REPO / "build" / "jrpg-engine-demo.nes"))
    ap.add_argument("--map", default=str(REPO / "build" / "jrpg-engine-demo.map"))
    ap.add_argument("--dbg", default=str(REPO / "build" / "jrpg-engine-demo.dbg"))
    ap.add_argument("--runs", type=int, default=6)
    args = ap.parse_args()

    sym = maplib.symbols(pathlib.Path(args.map), pathlib.Path(args.dbg))
    p = Profiler(pathlib.Path(args.rom), sym)
    if p.absent:
        print(f"note: not present in this ROM, so not profiled: "
              f"{', '.join(p.absent)}")
    if not p.select_large_map():
        print("!! could not select the large map", file=sys.stderr)
        return 1

    for target, button, label in (
            ("stream_row", BUTTON_DOWN, "stream_row, walking SOUTH"),
            ("stream_row", BUTTON_UP, "stream_row, walking NORTH"),
            ("stream_column", BUTTON_RIGHT, "stream_column, walking EAST"),
            ("stream_column", BUTTON_LEFT, "stream_column, walking WEST"),
    ):
        runs, totals, dropped = p.profile(target, button, want=args.runs)
        report(label, runs, totals, dropped)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
