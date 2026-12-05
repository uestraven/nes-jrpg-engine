#!/usr/bin/env python3
"""Measure the diagnostic ROM's frame timing under the verification emulator.

Produces the evidence table in docs/architecture/FRAME_TIMING.md. Run with:

    python3 -I tools/measure_timing.py --rom build/m0-diagnostics.nes \\
        --map build/m0-diagnostics.map --dbg build/m0-diagnostics.dbg

Two figures are reported per workload:

  NMI TOTAL     cycles from the NMI entry sequence to the closing rti. This is
                frame time, not a deadline: work after the last PPU access runs
                harmlessly into the visible frame.
  NMI CRITICAL  cycles from NMI entry to the handler's last PPU access. THIS is
                the figure that must fit inside vertical blank (2273 CPU cycles),
                because a PPU write after vblank ends corrupts the picture.

The idle count is the number of iterations the main thread spent in wait_frame's
spin loop. That loop costs a fixed 14 CPU cycles per iteration (inc zp 5, bne
taken 3, cmp zp 3, beq taken 3), so spare CPU time is the count times 14.
"""
import argparse
import pathlib
import statistics
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import maplib  # noqa: E402
from nesemu.nes import (BUTTON_A, BUTTON_DOWN, BUTTON_RIGHT, BUTTON_UP,  # noqa
                        NES)

VBLANK_CYCLES = 2273
WAIT_LOOP_CYCLES = 14
FRAME_CYCLES = 29781

MENU_ITEMS = [
    ("MENU (idle)", None, []),
    ("SYSTEM STATUS", 0, []),
    ("GRAPHICS p1 tiles", 1, []),
    ("GRAPHICS p4 OAM anim", 1, [BUTTON_RIGHT] * 3),
    ("GRAPHICS p5 scroll", 1, [BUTTON_RIGHT] * 4),
    ("GRAPHICS p6 sprite limit", 1, [BUTTON_RIGHT] * 5),
    ("CONTROLLER", 2, []),
    ("AUDIO all channels", 3, [BUTTON_DOWN] * 5 + [BUTTON_A]),
    ("PRG BANK sweep", 4, [BUTTON_A]),
    ("MIRRORING", 6, []),
    ("SAVE MEMORY", 7, []),
    ("FRAME TIMING default", 8, []),
    ("FRAME TIMING max load", 8, [BUTTON_RIGHT] * 8 + [BUTTON_UP] * 24),
    ("STRESS", 9, []),
    # Worst realistic frame: the stress test's VRAM and OAM DMA load with the
    # DMC also fetching at its fastest NTSC rate. The ROM never combines them,
    # but a production frame could, so the budget has to survive it.
    ("STRESS + DMC forced on", 9, ["@dmc"]),
]


class Driver:
    def __init__(self, rom, sym, model_dmc_dma=False):
        self.sym = sym
        self.nes = NES(rom, model_dmc_dma=model_dmc_dma)
        self.nes.reset()
        self.nes.run_frames(8)

    def u8(self, name):
        return self.nes.ram[self.sym[name] & 0x07FF]

    def u16(self, name):
        base = self.sym[name] & 0x07FF
        return self.nes.ram[base] | (self.nes.ram[base + 1] << 8)

    def press(self, mask, settle=60):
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


def measure(rom, sym, label, item, extra, frames=60, dmc=False):
    force_dmc = "@dmc" in extra
    extra = [e for e in extra if e != "@dmc"]
    d = Driver(rom, sym, model_dmc_dma=dmc or force_dmc)
    if item is not None:
        for _ in range(item):
            d.press(BUTTON_DOWN)
        d.press(BUTTON_A)
        d.nes.run_frames(4)
    for mask in extra:
        d.press(mask)
    if force_dmc:
        d.nes.apu_regs[0x10] = 0x0F       # fastest NTSC DMC rate
        d.nes.apu_regs[0x13] = 4          # non-zero sample length
        d.nes.apu_regs[0x15] |= 0x10      # DMC enabled
        d.nes._dmc_next_fetch = None
    d.nes.nmi_cycle_samples.clear()
    d.nes.nmi_critical_samples.clear()
    d.nes.run_frames(frames)
    total = d.nes.nmi_cycle_samples
    crit = d.nes.nmi_critical_samples or [0]
    return {
        "label": label,
        "frames": frames,
        "total_min": min(total),
        "total_max": max(total),
        "total_mean": round(statistics.mean(total)),
        "crit_min": min(crit),
        "crit_max": max(crit),
        "crit_mean": round(statistics.mean(crit)),
        "idle": d.u16("spare_lo"),
        "idle_min": d.u16("idle_min") if "idle_min" in sym else None,
        "missed": d.u16("missed_count"),
        "dmc_fetches": d.nes.dmc_fetches,
        "dmc_stolen": d.nes.dmc_stolen_cycles,
        "fits": max(crit) < VBLANK_CYCLES,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rom", required=True)
    ap.add_argument("--map", required=True)
    ap.add_argument("--dbg", required=True)
    ap.add_argument("--frames", type=int, default=60)
    ap.add_argument("--dmc", action="store_true",
                    help="model DMC DMA cycle stealing on every workload")
    a = ap.parse_args()
    sym = maplib.symbols(a.map, a.dbg)

    rows = [measure(a.rom, sym, label, item, extra, a.frames, a.dmc)
            for label, item, extra in MENU_ITEMS]

    w = max(len(r["label"]) for r in rows)
    print(f"NTSC frame = {FRAME_CYCLES} CPU cycles, "
          f"vertical blank = {VBLANK_CYCLES} CPU cycles")
    print(f"wait_frame spin loop = {WAIT_LOOP_CYCLES} cycles per iteration\n")
    head = (f"{'workload':<{w}}  {'NMI total':>21}  {'NMI vblank-critical':>21}"
            f"  {'idle':>6} {'spare cyc':>9} {'missed':>6} {'dmcSteal':>8}  budget")
    print(head)
    print("-" * len(head))
    print(f"{'':<{w}}  {'min    mean     max':>21}  {'min    mean     max':>21}")
    for r in rows:
        spare = r["idle"] * WAIT_LOOP_CYCLES
        verdict = "OK" if r["fits"] else "OVERRUN"
        print(f"{r['label']:<{w}}  "
              f"{r['total_min']:>5} {r['total_mean']:>7} {r['total_max']:>7}  "
              f"{r['crit_min']:>5} {r['crit_mean']:>7} {r['crit_max']:>7}  "
              f"{r['idle']:>6} {spare:>9} {r['missed']:>6} "
              f"{r['dmc_stolen']:>8}  {verdict}")
    worst = max(r["crit_max"] for r in rows if "max load" not in r["label"])
    print(f"\nworst vblank-critical cost outside the deliberate overload test: "
          f"{worst} cycles "
          f"({100.0 * worst / VBLANK_CYCLES:.0f}% of the {VBLANK_CYCLES}-cycle budget)")
    overruns = [r["label"] for r in rows if not r["fits"]]
    print(f"workloads exceeding the vblank budget: "
          f"{', '.join(overruns) if overruns else 'none'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
