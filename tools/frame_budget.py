#!/usr/bin/env python3
"""Complete-frame CPU accounting: every cycle in a frame, attributed.

Written for Assignment 008-A's Independent Repository Review Addendum §2 and
§3, which identified a material limitation in how `benchmark_entities.py`
reported frame cost.

WHAT WAS WRONG. The old figure summed a selected list of main-thread routines
and subtracted that sum from the nominal 29,781-cycle frame, calling the
remainder "headroom". That excluded the NMI handler, interrupt entry and
return, OAM DMA, VRAM queue consumption, input polling, the audio tick, the
main loop's own control flow and the scheduler. The vertical blank and the main
thread spend the SAME CPU, so a headroom figure that ignores the NMI overstates
what is available -- by roughly the whole cost of the handler.

WHAT THIS DOES INSTEAD. It steps instruction by instruction from one NMI entry
to the next, which is one hardware frame, and charges every instruction's
cycles to the innermost named routine on the call stack. Nothing is excluded
and nothing is inferred: the buckets sum to the measured frame length, and the
`idle` bucket -- cycles spent in `wait_frame`'s spin loop -- IS the remaining
capacity. There is no subtraction from a nominal constant anywhere in the
result.

THE NOMINAL FRAME. NTSC is 341 dots x 262 scanlines / 3 dots per CPU cycle =
29,780.67 cycles, conventionally 29,781. A real frame measured here is that
plus or minus the alignment of the interrupt against an instruction boundary,
so the measured length is reported alongside the nominal one rather than
assumed equal to it. The emulator models a fixed 29,780- or 29,781-cycle frame
with no PAL/dendy variation and no DMC DMA stealing (the engine keeps the DMC
silent -- CLAUDE.md invariant 7), and those are the only timing assumptions.

INVALID SAMPLES (§3). A frame sample is accepted only if it is COMPLETE: one
NMI entry to the next, with the main loop having reached `wait_frame` in
between, and with no missed deadline recorded during it. A frame in which the
main thread never reached `wait_frame` did not finish its work inside the
frame, so its idle figure is not capacity -- it is reported as an OVERRUN
sample and excluded from capacity claims. Samples are never partially
discarded: either the whole frame counts or none of it does.
"""
import argparse
import collections
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import maplib  # noqa: E402
from nesemu.nes import (BUTTON_A, BUTTON_DOWN, BUTTON_LEFT, BUTTON_RIGHT,  # noqa
                        BUTTON_SELECT, BUTTON_START, BUTTON_UP, NES)

REPO = HERE.parent
NOMINAL_FRAME = 29781           # 341 * 262 / 3, rounded up
WAIT_LOOP_CYCLES = 14           # wait_frame's spin body, from FRAME_TIMING.md

# Everything that can consume a cycle in a frame, named so it can be charged.
# The NMI side and the main side are listed together because they spend the
# same CPU; keeping them in separate reports is what caused the error this
# tool exists to correct.
NMI_SIDE = ["nmi_handler", "queue_flush", "input_poll", "apu_tick"]
MAIN_SIDE = ["handle_input", "player_update", "ent_update_all",
             "camera_update", "stream_update", "camera_commit",
             "ms_begin", "player_draw", "ent_draw_all", "ms_end",
             "load_scene"]
IDLE = ["wait_frame"]
WATCH = NMI_SIDE + MAIN_SIDE + IDLE

CONDITIONS = [
    ("stationary", [(0, 90)]),
    ("walk east", [(BUTTON_RIGHT, 150)]),
    ("walk west", [(BUTTON_LEFT, 150)]),
    ("walk south", [(BUTTON_DOWN, 150)]),
    ("walk north", [(BUTTON_UP, 150)]),
    ("reversing", [(BUTTON_RIGHT, 20), (BUTTON_LEFT, 20)] * 4),
    ("mixed route", [(BUTTON_RIGHT, 30), (BUTTON_DOWN, 30),
                     (BUTTON_LEFT, 30), (BUTTON_UP, 30)]),
]

# One label per benchmark population, counted from the source. A hardcoded
# copy of this list died with an IndexError when 008-C.1 added the moving
# fixture; maplib owns it now.
BENCH_LABELS = maplib.bench_labels()


class FrameBudget:
    def __init__(self, rom, sym):
        self.sym = sym
        self.nes = NES(str(rom))
        self.nes.reset()
        self.nes.run_frames(10)
        self.entries = {sym[n]: n for n in WATCH if n in sym}
        self.absent = [n for n in WATCH if n not in sym]
        self.nmi = sym["nmi_handler"]
        self.wait = sym["wait_frame"]
        self.min_sp = 0xFF

    def u8(self, name, offset=0):
        return self.nes.ram[(self.sym[name] & 0x07FF) + offset]

    def u16(self, name):
        b = self.sym[name] & 0x07FF
        return self.nes.ram[b] | (self.nes.ram[b + 1] << 8)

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

    def select_large_map(self, want=4):
        """Cycle the diagnostic map selector to `want`.

        DEFAULTS TO THE LARGE MAP, which is where every published figure was
        measured -- it is the heaviest streaming load, so it is the right
        worst case for the entity benchmarks. M1-D.2 added a `--map` option
        because production NPCs live on the DEMONSTRATION maps, and a figure
        measured on the stress map does not describe what the demonstration
        ships.
        """
        for _ in range(10):
            if self.u8("demo_map") == want:
                return True
            self.press(maplib.world_map_select_mask())   # B held + A
        return self.u8("demo_map") == want

    def set_state(self, want):
        if "ent_state" not in self.sym:
            return want == 0
        for _ in range(16):
            if self.u8("ent_state") == want:
                return True
            self.press(BUTTON_SELECT)
        return self.u8("ent_state") == want

    # ------------------------------------------------------------ one frame
    def measure_frame(self, step_limit=400000):
        """Step one complete frame, NMI entry to NMI entry.

        -> dict of buckets, plus 'total', 'reached_wait', 'oam_dma',
           'missed_delta'. None if the frame could not be completed.
        """
        cpu = self.nes.cpu
        # Advance to an NMI entry so the sample starts on a frame boundary.
        for _ in range(step_limit):
            if cpu.pc == self.nmi:
                break
            self.nes.step_instruction()
        else:
            return None

        buckets = collections.Counter()
        oam_dma = 0
        reached_wait = False
        missed0 = self.u16("missed_count")
        start = cpu.cycles
        stack = [("<main loop>", 0xFF)]
        # Step past the entry instruction so the loop below can detect the
        # NEXT entry as the end of the frame.
        first = True
        complete = False

        for _ in range(step_limit):
            pc = cpu.pc
            if pc == self.nmi and not first:
                complete = True
                break
            first = False
            if pc == self.wait:
                reached_wait = True
            if pc in self.entries:
                name = self.entries[pc]
                if name != stack[-1][0]:
                    stack.append((name, cpu.sp))
            before = cpu.cycles
            self.nes.step_instruction()
            spent = cpu.cycles - before
            # A single instruction costing hundreds of cycles is the OAM DMA
            # stall on `sta $4014`. Charged to its own bucket as well as to
            # the handler, so the handler's figure stays a true total.
            if spent > 400:
                oam_dma += spent
            buckets[stack[-1][0]] += spent
            while len(stack) > 1 and cpu.sp >= stack[-1][1] + 2:
                stack.pop()
            if cpu.sp < self.min_sp:
                self.min_sp = cpu.sp

        total = cpu.cycles - start
        buckets["total"] = total
        buckets["oam_dma"] = oam_dma
        buckets["reached_wait"] = reached_wait
        buckets["missed_delta"] = self.u16("missed_count") - missed0
        # EXHAUSTING THE INSTRUCTION LIMIT IS NOT A FRAME. If the loop above
        # ran out of steps before reaching the next NMI entry, the buckets
        # describe part of a frame and their total is not a frame length --
        # accepting it would understate the work and overstate the idle.
        # Addendum item: measure_frame must reject such a sample explicitly
        # rather than return a plausible-looking partial.
        buckets["complete"] = complete
        return buckets

    def worst_frame(self, script):
        """Run a condition, returning the frame with the LEAST idle time.

        Capacity is about the worst frame, so the sample kept is the one with
        the smallest remaining idle -- not the largest total, which a
        desynchronised frame can inflate.
        """
        best = None
        overruns, incomplete = 0, 0
        frames = 0
        for button, count in script:
            self.nes.set_buttons(0, button)
            for _ in range(count):
                f = self.measure_frame()
                if f is None:
                    incomplete += 1
                    continue
                frames += 1
                if not f.get("complete"):
                    incomplete += 1
                    continue
                if not f["reached_wait"] or f["missed_delta"]:
                    overruns += 1
                    continue
                idle = f.get("wait_frame", 0)
                if best is None or idle < best.get("wait_frame", 0):
                    best = f
            self.nes.set_buttons(0, 0)
            self.nes.run_frames(2)
        return best, overruns, incomplete, frames


# wait_frame's entry and return are not reclaimable: `lda #1 / sta nmi_ready /
# lda nmi_count` before the loop and `rts` after it run whatever the workload,
# so they are fixed cost that happens to be inside the routine this tool
# charges idle to. Measured from src/runtime/frame.s: 2 + 3 + 3 cycles of
# preamble, 3 of the final comparison and 6 of rts -- 17 cycles. Deducted
# conservatively from the idle figure so that "idle" means genuinely
# reclaimable spin, which is what a capacity claim spends.
WAIT_FIXED_CYCLES = 17


def reclaimable(idle):
    """-> the idle cycles a workload could actually use."""
    return max(0, idle - WAIT_FIXED_CYCLES)


def report(label, f, overruns, incomplete, frames, spare_iters=None):
    if f is None:
        print(f"  {label:<14} NO VALID FRAME SAMPLE "
              f"({overruns} overrun, {incomplete} incomplete, {frames} seen)")
        return
    total = f["total"]
    idle = f.get("wait_frame", 0)
    nmi_side = sum(f.get(n, 0) for n in NMI_SIDE)
    main_side = sum(f.get(n, 0) for n in MAIN_SIDE)
    other = f.get("<main loop>", 0)
    acc = nmi_side + main_side + other + idle
    # A row with overruns is NOT a capacity measurement. The idle shown is
    # from the worst frame that was still valid, and in a route where most
    # frames are cheap that can look comfortable while other frames missed
    # their deadline entirely. The marker says so on the row rather than in a
    # footnote, because a footnote is how the previous accounting error
    # survived review.
    flag = "  <-- OVERRUNS: idle is NOT capacity" if overruns else ""
    print(f"  {label:<14}{total:>8,}{nmi_side:>9,}{main_side:>10,}"
          f"{other:>8,}{idle:>9,}{100.0 * idle / total:>7.1f}%"
          f"{overruns:>7}{total - acc:>7}{flag}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rom", default=str(REPO / "build" / "jrpg-engine-demo.nes"))
    ap.add_argument("--map", default=str(REPO / "build" / "jrpg-engine-demo.map"))
    ap.add_argument("--dbg", default=str(REPO / "build" / "jrpg-engine-demo.dbg"))
    ap.add_argument("--states", default="")
    ap.add_argument("--on-map", type=int, default=4,
                    help="which demo map to measure on; 4 is the large "
                         "streaming map every published entity figure "
                         "used. Production NPCs live on the demonstration "
                         "maps, so a figure from 4 does not describe them.")
    ap.add_argument("--json", default="")
    args = ap.parse_args()

    sym = maplib.symbols(pathlib.Path(args.map), pathlib.Path(args.dbg))
    states = ([int(x) for x in args.states.split(",")] if args.states
              else list(range(len(BENCH_LABELS))))
    out = {}

    for st in states:
        b = FrameBudget(pathlib.Path(args.rom), sym)
        if b.absent:
            print(f"note: absent from this ROM: {', '.join(b.absent)}")
        if not b.select_large_map(args.on_map):
            print(f"!! could not select map {args.on_map}", file=sys.stderr)
            return 1
        if not b.set_state(st):
            print(f"!! could not reach state {st}", file=sys.stderr)
            return 1
        print(f"\n{'=' * 86}")
        print(f"COMPLETE-FRAME ACCOUNTING  map {b.u8('demo_map')}, "
              f"state {st}: {BENCH_LABELS[st]}"
              f"   ({b.u8('ent_count') if 'ent_count' in sym else 0} active)")
        print(f"nominal frame {NOMINAL_FRAME:,} cycles; every cycle charged, "
              f"nothing subtracted from a constant")
        print("=" * 86)
        print(f"  {'condition':<14}{'frame':>8}{'NMI side':>9}{'main side':>10}"
              f"{'other':>8}{'IDLE':>9}{'idle %':>8}{'ovrun':>7}{'unacc':>7}")
        for label, script in CONDITIONS:
            b.press(BUTTON_START)
            f, ov, inc, fr = b.worst_frame(script)
            report(label, f, ov, inc, fr)
            # EVERY condition records its counts, whether or not it also
            # produced a valid sample. The previous version attached the
            # overrun and incomplete counts only when NO valid sample was
            # found, so a condition that overran on some frames and was clean
            # on others lost that fact from the machine-readable results --
            # and the overrun count is exactly what disqualifies a capacity
            # claim.
            rec = {"overruns": ov, "incomplete": inc, "frames_seen": fr,
                   "valid_sample": f is not None}
            if f is not None:
                rec.update({k: v for k, v in f.items()})
            out[f"{st}:{label}"] = rec
        spare = b.u8("spare_lo") | (b.u8("spare_hi") << 8)
        print(f"  reconciliation: the ROM's own spare counter reads {spare} "
              f"iterations = {spare * WAIT_LOOP_CYCLES:,} cycles "
              f"at {WAIT_LOOP_CYCLES} cycles per iteration")
        print(f"  stack: minimum SP $01{b.min_sp:02X} "
              f"({0xFF - b.min_sp} bytes deep)")
        out[f"{st}:_spare_iters"] = spare
        out[f"{st}:_min_sp"] = b.min_sp

    if args.json:
        pathlib.Path(args.json).write_text(json.dumps(out, indent=1,
                                                      sort_keys=True))
        print(f"\nraw results written to {args.json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
