#!/usr/bin/env python3
"""The per-frame VRAM queue occupancy DISTRIBUTION, host-side.

    python3 -I tools/measure_queue_distribution.py

ASSIGNMENT 015-A SECTION 8, closing M1-F gap G6. `M1F_ASSESSMENT.md` §2
recorded the gap plainly: **`str_qpeak` is a peak, not a distribution.** One
byte of RAM holds the highest occupancy the main thread ever built, and from
it nothing can be said about how often the queue runs near its budget, how
much margin a typical frame has, or whether the worst frame is an outlier or
the common case. A reservation argued from a single maximum is argued from one
frame out of tens of thousands.

NO PRODUCTION RAM IS ADDED, which §8 requires. The distribution is recorded
HOST-SIDE: the emulator is stepped instruction by instruction, the NMI handler
is bracketed by its entry address and its stack depth, and `ppubuf_len` is
sampled at NMI ENTRY -- the moment the main thread has finished building the
frame's queue and the handler is about to drain it. That is the same quantity
`str_qpeak` maximises, so the two can be reconciled, and this tool does
reconcile them.

WHY NMI ENTRY AND NOT A FRAME BOUNDARY. `src/world/ram_world.s` says it
directly: sampling `ppubuf_len` at a frame boundary always reads zero, because
the flush has already happened. A frame-boundary histogram would be a
histogram of zeroes.

WHAT IT RECORDS PER FRAME:

  * `asked` -- `ppubuf_len` at NMI entry: the bytes the handler was asked to
    drain, which is that frame's occupancy and that frame's peak, since the
    queue only grows during a frame and the handler zeroes it;
  * `residual` -- `ppubuf_len` when the handler returns. ANY non-zero value is
    a defect: a partially drained queue leaves VRAM holding stale content that
    the next crossing in the same direction will not repair;
  * the workload leg, so a demanding frame can be attributed.

IT FAILS, not warns, on:

  * any frame over `Q_BUDGET_WORLD` (84);
  * any partial drain;
  * a workload in which NO frame ever queued a byte. Per workload, not in
    aggregate: assignment 015 §9 found exactly that gap in the water timing
    tool, where one silent workload could hide behind the others. A sweep that
    never queued anything would otherwise report "no overruns" while proving
    nothing;
  * a measured maximum that disagrees with the ROM's own `str_qpeak`, which is
    an independent cross-check of the sampling point.

WHAT THIS IS NOT. It is not an exhaustive worst case. M1-D.0's fourth
acceptance condition applies: these are sampled workloads, and the figures
describe the frames measured. It is also not a vertical-blank timing
measurement -- `tools/measure_water_vblank.py` is that, and the two must not
be conflated: occupancy says how many bytes the handler had to move, not where
in the frame it finished moving them.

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

#: The production ROM's per-frame VRAM byte budget. NOT the queue's 256-byte
#: size, which is more than three times what a vertical blank can drain, and
#: not the diagnostic ROM's 96 -- that was derived against a vertical blank
#: with nothing in it. See PRODUCTION_FRAME_TIMING.md §4.
Q_BUDGET_WORLD = 84

BUTTON = {"up": BUTTON_UP, "down": BUTTON_DOWN,
          "left": BUTTON_LEFT, "right": BUTTON_RIGHT}
STEP_DIR = {(0, -1): "up", (0, 1): "down", (-1, 0): "left", (1, 0): "right"}


class QueueTrace:
    """Samples the queue at every NMI entry and return.

    The handler is identified by its entry address, from the NMI vector, and
    its return by the stack pointer rising above the depth it had on entry --
    the same bracketing `measure_water_vblank.py` uses, so the two tools agree
    about what "the preceding NMI" means.
    """

    def __init__(self, fb, nmi_entry: int):
        self.fb = fb
        self.nes = fb.nes
        self.nmi_entry = nmi_entry
        self.samples = []           # (leg, asked, residual)
        self.detail = []            # one dict per frame, everything else
        self.leg = "?"
        self._depth = None
        self._asked = None
        self._cycle = None
        self._cols = fb.u16("str_cols")
        self._rows = fb.u16("str_rows")

    def step(self):
        if self.nes.cpu.pc == self.nmi_entry and self._depth is None:
            self._depth = self.nes.cpu.sp
            self._asked = self.fb.u8("ppubuf_len")
            self._cycle = self.nes.cpu.cycles
            # THE STREAMING CLASS OF THE FRAME JUST ENDED, from the
            # streamer's own counters. §8 asks for the maximum queue workload
            # BY STREAMING CLASS, and the class is not something a byte count
            # reveals: 48 bytes can be a row crossing or two column
            # crossings. The counters are saturating 16-bit totals, so a
            # per-frame delta names what happened.
            cols, rows = self.fb.u16("str_cols"), self.fb.u16("str_rows")
            self._dcols, self._drows = cols - self._cols, rows - self._rows
            self._cols, self._rows = cols, rows
        self.nes.step_instruction()
        if self._depth is not None and self.nes.cpu.sp > self._depth:
            residual = self.fb.u8("ppubuf_len")
            self.samples.append((self.leg, self._asked, residual))
            if self._dcols and self._drows:
                cls = "column + row crossing"
            elif self._drows:
                cls = "row crossing"
            elif self._dcols:
                cls = "column crossing"
            else:
                cls = "no crossing"
            self.detail.append({
                "leg": self.leg, "asked": self._asked, "residual": residual,
                "nmi_cycles": self.nes.cpu.cycles - self._cycle,
                "class": cls, "cols": self._dcols, "rows": self._drows,
            })
            self._depth = None
            self._asked = None

    def run(self, frames: int):
        target = self.nes.frame + frames
        while self.nes.frame < target:
            self.step()


def percentile(values, q):
    """The q-th percentile by nearest rank. No interpolation: these are byte
    counts, and an interpolated 83.5 would not be a queue state."""
    if not values:
        return None
    s = sorted(values)
    k = max(0, min(len(s) - 1, int(round((q / 100.0) * (len(s) - 1)))))
    return s[k]


def report(name, trace, qpeak, failures, refused=0):
    asked = [a for _l, a, _r in trace.samples]
    residual = [(l, a, r) for l, a, r in trace.samples if r]
    print(f"-- {name} --")
    print(f"   frames sampled at NMI entry        {len(asked)}")
    if not asked:
        failures.append(f"{name}: no NMI was observed at all")
        print()
        return
    print(f"   min / median / max                 "
          f"{min(asked)} / {percentile(asked, 50)} / {max(asked)} bytes "
          f"of the {Q_BUDGET_WORLD}-byte budget")
    print(f"   p90 / p99                          "
          f"{percentile(asked, 90)} / {percentile(asked, 99)}")
    print(f"   mean                               "
          f"{sum(asked) / len(asked):.1f}")

    # THE DISTRIBUTION, which is the whole point. Buckets of 12 bytes: seven
    # of them span the budget exactly, so the last bucket is the one that
    # matters and no bucket straddles the limit.
    hist = collections.Counter(min(a // 12, 7) for a in asked)
    print("   distribution of per-frame occupancy:")
    for b in range(8):
        lo, hi = b * 12, b * 12 + 11
        n = hist.get(b, 0)
        bar = "#" * int(round(40.0 * n / len(asked))) if n else ""
        label = f"{lo:3d}-{hi:3d}" if b < 7 else f"{lo:3d}+   "
        print(f"     {label}  {n:6d}  {100.0 * n / len(asked):5.1f}%  {bar}")

    idle = sum(1 for a in asked if a == 0)
    near = sum(1 for a in asked if a >= 0.8 * Q_BUDGET_WORLD)
    print(f"   frames that queued NOTHING         {idle} "
          f"({100.0 * idle / len(asked):.1f}%)")
    print(f"   frames at >= 80% of the budget     {near} "
          f"({100.0 * near / len(asked):.1f}%)")
    busiest = collections.Counter()
    for leg, a, _r in trace.samples:
        busiest[leg] = max(busiest[leg], a)
    print("   worst frame per leg:")
    for leg, a in sorted(busiest.items(), key=lambda kv: -kv[1]):
        print(f"     {a:3d}  {leg}")

    # ---- by STREAMING CLASS, which a byte count does not reveal ----
    by_class = {}
    for d in trace.detail:
        e = by_class.setdefault(d["class"], {"n": 0, "max": 0, "sum": 0,
                                             "nmi": 0})
        e["n"] += 1
        e["max"] = max(e["max"], d["asked"])
        e["sum"] += d["asked"]
        e["nmi"] = max(e["nmi"], d["nmi_cycles"])
    print("   maximum queue workload BY STREAMING CLASS:")
    for cls, e in sorted(by_class.items(), key=lambda kv: -kv[1]["max"]):
        print(f"     {e['max']:3d} max, {e['sum'] / e['n']:5.1f} mean, over "
              f"{e['n']:6d} frame(s), longest NMI {e['nmi']:5d} cycles"
              f"  -- {cls}")

    # ---- the ASSOCIATED NMI DURATION, §8's last reporting item ----
    nmi = [d["nmi_cycles"] for d in trace.detail]
    print(f"   NMI duration: min {min(nmi)}, median {percentile(nmi, 50)}, "
          f"p99 {percentile(nmi, 99)}, max {max(nmi)} cycles")
    worst = max(trace.detail, key=lambda d: d["nmi_cycles"])
    print(f"     longest at {worst['asked']} queued bytes, class "
          f"{worst['class']!r}, leg {worst['leg']!r}")
    print("     THE WHOLE HANDLER, NOT THE PPU-WRITE WINDOW. Invariant 5 of")
    print("     CLAUDE.md: input_poll, apu_tick and the frame counters run")
    print("     after the last PPU register write and may legitimately")
    print("     continue once rendering has resumed, so this figure")
    print("     OVERSTATES the vertical-blank cost by about 610 cycles.")
    print("     tools/measure_water_vblank.py measures the window.")

    # ---- the verdict's three failure conditions, per workload ----
    over = [(l, a) for l, a, _r in trace.samples if a > Q_BUDGET_WORLD]
    if over:
        failures.append(f"{name}: {len(over)} frame(s) over the "
                        f"{Q_BUDGET_WORLD}-byte budget, worst "
                        f"{max(a for _l, a in over)} on leg "
                        f"{max(over, key=lambda x: x[1])[0]!r}")
        print(f"   *** {len(over)} FRAME(S) OVER THE BUDGET ***")
    if residual:
        failures.append(f"{name}: {len(residual)} partial drain(s); the "
                        f"handler left bytes in the queue")
        print(f"   *** {len(residual)} PARTIAL DRAIN(S): {residual[:3]} ***")
    if max(asked) == 0:
        failures.append(f"{name}: no frame queued a single byte, so this "
                        f"workload verifies nothing")
        print("   *** NO QUEUE TRAFFIC AT ALL -- this workload is vacuous ***")
    # ---- and the reconciliation against the ROM's own counter ----
    print(f"   ROM's str_qpeak at the end         {qpeak}")
    print(f"   refused required operations         {refused}"
          f"   (str_overflow; any non-zero value is a defect)")
    if refused:
        failures.append(f"{name}: str_overflow is {refused}; the queue "
                        f"refused a required VRAM operation, which leaves "
                        f"stale content the next crossing will not repair")
    if qpeak != max(asked):
        failures.append(
            f"{name}: the measured maximum is {max(asked)} and the ROM's "
            f"str_qpeak is {qpeak}. One of them is sampling the wrong moment; "
            f"str_qpeak is recorded by the main thread as it queues, and the "
            f"NMI-entry length should be the same quantity")
        print("   *** MEASURED MAXIMUM DISAGREES WITH str_qpeak ***")
    print()


def production_workload(rom, sym, nmi_entry):
    fb = FB.FrameBudget(rom, sym)
    if not fb.select_large_map(1) or not fb.set_state(0):
        raise SystemExit("could not reach the overworld production state")
    t = QueueTrace(fb, nmi_entry)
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
    # (11,15) IS ON THE PATH ROW. `select_large_map` puts the player on the
    # authored spawn, which on the overworld is (8,8) -- where row 8 is
    # blocked by the river, so a walk east from there stalls at cam_x = 88 and
    # never reaches the clamp.
    if not goto((11, 15)):
        raise SystemExit("could not reach the path row")
    for button, n, leg in ((BUTTON_RIGHT, 150, "east, column crossings"),
                           (BUTTON_DOWN, 90, "south, row streaming"),
                           (BUTTON_RIGHT, 120, "east into the clamp"),
                           (BUTTON_UP, 110, "north while clamped"),
                           (BUTTON_LEFT, 90, "west, leaving the clamp"),
                           (None, 60, "standing still")):
        t.leg = leg
        for i in range(n):
            held = 0 if button is None else button
            # A is PULSED: pad1_new is edge-triggered, so a held button is one
            # press and then nothing.
            fb.nes.set_buttons(0, held | (BUTTON_A if (i % 8) < 2 else 0))
            t.run(1)
        fb.nes.set_buttons(0, 0)
        t.run(2)
    return t, fb.u8("str_qpeak"), fb.u16("str_overflow")


def synthetic_workload(rom, sym, nmi_entry, state):
    fb = FB.FrameBudget(rom, sym)
    if not fb.select_large_map(4) or not fb.set_state(state):
        raise SystemExit(f"could not reach benchmark state {state}")
    t = QueueTrace(fb, nmi_entry)
    for button, n, leg in ((BUTTON_RIGHT, 140, f"state {state} east"),
                           (BUTTON_DOWN, 140, f"state {state} south"),
                           (None, 60, f"state {state} idle")):
        t.leg = leg
        fb.nes.set_buttons(0, 0 if button is None else button)
        t.run(n)
        fb.nes.set_buttons(0, 0)
        t.run(2)
    return t, fb.u8("str_qpeak"), fb.u16("str_overflow")


def main() -> int:
    ap = argparse.ArgumentParser()
    b = REPO / "build"
    ap.add_argument("--rom", default=str(b / "jrpg-engine-demo.nes"))
    ap.add_argument("--map", default=str(b / "jrpg-engine-demo.map"))
    ap.add_argument("--dbg", default=str(b / "jrpg-engine-demo.dbg"))
    a = ap.parse_args()

    rom = pathlib.Path(a.rom)
    sym = maplib.symbols(pathlib.Path(a.map), pathlib.Path(a.dbg))
    for n in ("ppubuf_len", "str_qpeak", "str_overflow",
              "str_cols", "str_rows"):
        if n not in sym:
            raise SystemExit(f"{n} is not in this build")

    # The NMI vector, from the PRG IMAGE. Not from the .nes file: that is
    # header + PRG + CHR, so its last six bytes are CHR data and reading them
    # as the vectors gives $0000.
    prg = rom.with_suffix(".prg")
    if not prg.exists():
        raise SystemExit(f"{prg} is missing; it carries the vectors")
    img = prg.read_bytes()
    nmi_entry = img[-6] | (img[-5] << 8)
    if not 0x8000 <= nmi_entry <= 0xFFFF:
        raise SystemExit(f"the NMI vector reads ${nmi_entry:04X}, which is "
                         f"not a ROM address")

    print("PER-FRAME VRAM QUEUE OCCUPANCY, instruction level")
    print(f"  sampled at NMI ENTRY (${nmi_entry:04X}), which is the moment "
          f"the")
    print("  main thread has finished building the frame's queue. A frame")
    print("  boundary always reads zero, because the flush has happened.")
    print(f"  budget: Q_BUDGET_WORLD = {Q_BUDGET_WORLD} bytes per frame")
    print("  NO PRODUCTION RAM IS ADDED: this is host-side instrumentation.")
    print()

    failures = []
    labels = maplib.bench_labels()

    name = "PRODUCTION: overworld, crossings, row streaming, clamp, idle"
    t, qpeak, refused = production_workload(rom, sym, nmi_entry)
    report(name, t, qpeak, failures, refused)
    everything = list(t.samples)

    for state in (0, 1, 9):
        t, qpeak, refused = synthetic_workload(rom, sym, nmi_entry, state)
        report(f"SYNTHETIC state {state}: {labels[state]!r}", t, qpeak,
               failures, refused)
        everything += t.samples

    asked = [x for _l, x, _r in everything]
    print("=" * 70)
    print(f"  frames sampled, all workloads      {len(asked)}")
    print(f"  overall maximum                    {max(asked)} of "
          f"{Q_BUDGET_WORLD}")
    print(f"  overall median                     {percentile(asked, 50)}")
    print(f"  frames over the budget             "
          f"{sum(1 for x in asked if x > Q_BUDGET_WORLD)}")
    print()
    if failures:
        print("VERDICT: FAIL")
        for f in failures:
            print(f"  * {f}")
        return 1
    print("VERDICT: every sampled frame's queue occupancy was inside "
          f"Q_BUDGET_WORLD,")
    print("         every vertical blank drained the queue completely, every")
    print("         workload queued traffic, and the measured maximum agrees")
    print("         with the ROM's own str_qpeak.")
    print("         SAMPLED, NOT EXHAUSTIVE: these are the frames measured.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
