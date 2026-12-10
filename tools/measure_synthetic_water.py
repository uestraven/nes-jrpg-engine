#!/usr/bin/env python3
"""The synthetic workloads requalified with animated water active.

    python3 -I tools/measure_synthetic_water.py

Assignment 014-B §4. It is explicit that a reservation must not be declared
unaffected merely because NPC behaviour has not changed -- animated water adds
work to every frame regardless of what the entities are doing, so each
synthetic workload is re-measured rather than argued about.

THREE WORKLOADS, THREE RESERVATIONS, and they are different contracts:

  * state 1, "+2 NPCs"                      -> 4,500 cycles
  * state 9, "8 active / 3 rendered, moving" -> 3,750 cycles, revised by the
    architect in assignment 011's final review when 750 cycles per frame were
    allocated to collision processing
  * state 0, "player only"                  -> 4,500 cycles

ORDINARY AND ANIMATION-UPDATE FRAMES ARE REPORTED SEPARATELY, as §4 requires,
and the animation phase is swept so the update is FORCED onto each workload's
frames rather than waited for. The sweep inserts idle frames before the
measured route: the phase is a pure function of `frame_count`, so k = 0..15
covers every alignment, and inserting idle frames injects nothing. The whole
tool is AUTHENTIC.

The benchmark populations and their characteristics are untouched -- the state
is selected through the ROM's own SELECT gesture, and `maplib.bench_labels()`
is the one definition of the labels.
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
from nesemu.nes import BUTTON_DOWN, BUTTON_RIGHT  # noqa: E402

MMC3_BANK_DATA = 0x8001

#: state -> reservation. Keep them apart; never quote one as another.
WORKLOADS = ((0, 4500), (1, 4500), (9, 3750))


def idle_of(f):
    return f.get("wait_frame", 0) if f else None


class Watcher:
    def __init__(self, nes):
        self.writes = 0
        orig = nes.cpu_write

        def hooked(addr, value):
            if addr == MMC3_BANK_DATA:
                self.writes += 1
            return orig(addr, value)

        nes.cpu_write = hooked
        nes.cpu.write = hooked

    def take(self):
        n, self.writes = self.writes, 0
        return n


def main() -> int:
    ap = argparse.ArgumentParser()
    b = REPO / "build"
    ap.add_argument("--rom", default=str(b / "jrpg-engine-demo.nes"))
    ap.add_argument("--map", default=str(b / "jrpg-engine-demo.map"))
    ap.add_argument("--dbg", default=str(b / "jrpg-engine-demo.dbg"))
    ap.add_argument("--on-map", type=int, default=4,
                    help="4 is the streaming fixture every published synthetic "
                         "figure used")
    ap.add_argument("--offsets", type=int, default=16)
    ap.add_argument("--frames", type=int, default=90)
    a = ap.parse_args()

    sym = maplib.symbols(pathlib.Path(a.map), pathlib.Path(a.dbg))
    labels = maplib.bench_labels()
    rc = 0

    print("SYNTHETIC WORKLOADS with animated water active")
    print(f"  map {a.on_map}; {a.offsets} authentic phase offsets; every cycle "
          f"charged including the NMI")
    print()

    for state, reservation in WORKLOADS:
        worst = {"ordinary": None, "animation": None}
        detail = {"ordinary": None, "animation": None}
        by_class = collections.defaultdict(list)
        counts = collections.Counter()
        overruns = 0
        qpeak = 0

        for off in range(a.offsets):
            fb = FB.FrameBudget(pathlib.Path(a.rom), sym)
            if not fb.select_large_map(a.on_map):
                raise SystemExit(f"could not select map {a.on_map}")
            if not fb.set_state(state):
                raise SystemExit(f"could not reach benchmark state {state}")
            w = Watcher(fb.nes)
            fb.nes.run_frames(off)          # THE PHASE OFFSET

            for button in (BUTTON_RIGHT, BUTTON_DOWN):
                fb.nes.set_buttons(0, button)
                for _ in range(a.frames):
                    before = (fb.u8("str_col"), fb.u8("str_row"))
                    w.take()
                    f = fb.measure_frame()
                    if f is None:
                        overruns += 1
                        continue
                    after = (fb.u8("str_col"), fb.u8("str_row"))
                    water = w.take() > 0
                    tags = []
                    if water:
                        tags.append("WATER")
                    if after[0] != before[0]:
                        tags.append("COLUMN")
                    if after[1] != before[1]:
                        tags.append("ROW")
                    if any((fb.u8("ent_flags", i) & 0x80)
                           and fb.u8("ent_step", i) for i in range(8)):
                        tags.append("npc")
                    key = "+".join(tags) or "plain"
                    idle = idle_of(f)
                    by_class[key].append(idle)
                    bucket = "animation" if water else "ordinary"
                    counts[bucket] += 1
                    if worst[bucket] is None or idle < worst[bucket]:
                        worst[bucket] = idle
                        detail[bucket] = {"offset": off, "class": key,
                                          "phase": (fb.u16("frame_count") >> 4)
                                          & 3}
                    qpeak = max(qpeak, fb.u8("str_qpeak"))
                fb.nes.set_buttons(0, 0)
                fb.nes.run_frames(2)

        print(f"-- state {state}: {labels[state]!r}, reservation "
              f"{reservation:,} cycles --")
        for bucket in ("ordinary", "animation"):
            v = worst[bucket]
            if v is None:
                print(f"   {bucket:<10} frames: none observed")
                continue
            print(f"   {bucket:<10} frames n={counts[bucket]:<5} "
                  f"WORST idle {v:,} ({v - reservation:+,})  "
                  f"{detail[bucket]}")
        binding = {k: x for k, x in by_class.items()
                   if "WATER" in k and ("ROW" in k or "COLUMN" in k)}
        if binding:
            wb = min(min(x) for x in binding.values())
            print(f"   animation + streaming       n="
                  f"{sum(len(x) for x in binding.values()):<5} "
                  f"WORST idle {wb:,} ({wb - reservation:+,})")
        else:
            print("   animation + streaming       *** none occurred ***")
        allworst = min(x for v in (worst["ordinary"], worst["animation"])
                       if v is not None for x in (v,))
        print(f"   WORST of any frame          {allworst:,} "
              f"({allworst - reservation:+,})")
        print(f"   peak queue {qpeak} of 84; overruns {overruns}; "
              f"missed deadlines {fb.u16('missed_count')}")
        if allworst < reservation or overruns:
            print(f"   *** RESERVATION BREACHED for state {state} ***")
            rc = 1
        print()

    return rc


if __name__ == "__main__":
    raise SystemExit(main())
