#!/usr/bin/env python3
"""Check a ROM's cached behaviour classifications against its own ROM records.

    python3 -I tools/check_cache.py
    python3 -I tools/check_cache.py --rom /tmp/broken/build/jrpg-engine-demo.nes \
                                    --map /tmp/broken/build/jrpg-engine-demo.map \
                                    --dbg /tmp/broken/build/jrpg-engine-demo.dbg

WHY A TOOL AS WELL AS A TEST. `EmulatedBehaviourCache` checks the repository's
own ROM. The negative controls of Assignment 008-C.2 §9 are built in throwaway
worktrees and must be checked WITHOUT pointing the test suite at a foreign
artifact, so the oracle lives here too and takes a ROM path.

TWO INDEPENDENT DETECTORS, because §9 asks for both:

  * DIRECT -- the cached byte against the behaviour field of the ROM
    definition record the slot was spawned from, read through the CPU bus.
    The oracle knows nothing about ent_set_state; it reads the records.
  * OBSERVABLE -- what the entities actually do. A wrong classification makes
    a pacing population stand still or a stationary one walk, and that is
    visible in the metatile coordinates without reading the cache at all.

The second matters because the first would also fire on a cache that was
wrong in a way nothing consumed. §9 forbids accepting a negative control that
leaves the effective behaviour unchanged, so both are reported.
"""
import argparse
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import maplib  # noqa: E402
from nesemu.nes import (BUTTON_A, BUTTON_DOWN, BUTTON_LEFT, BUTTON_RIGHT,  # noqa
                        BUTTON_SELECT, BUTTON_START, BUTTON_UP, NES)

REPO = HERE.parent
ENT_DEF_BYTES = 6
ENT_DEF_BEH = 2
BEH = {0: "STILL", 1: "ANIM", 2: "PACE_H", 3: "PACE_V"}
LAYOUT_TABLES = {0: "ent_def_table", 1: "ent_def_crowd",
                 2: "ent_def_sparse", 3: "ent_def_sparse_move"}


class Probe:
    def __init__(self, rom, sym):
        self.sym = sym
        self.nes = NES(str(rom))
        self.nes.reset()
        self.nes.run_frames(10)

    def u8(self, name, offset=0):
        return self.nes.ram[(self.sym[name] & 0x07FF) + offset]

    def rom8(self, addr):
        return self.nes.mapper.prg_read(addr)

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
        for _ in range(6):
            if self.u8("demo_map") == 4:
                return True
            self.press(maplib.world_map_select_mask())   # B held + A
        return self.u8("demo_map") == 4

    def set_state(self, want):
        for _ in range(24):
            if self.u8("ent_state") == want:
                return True
            self.press(BUTTON_SELECT)
        return self.u8("ent_state") == want

    # ---- detector 1: the cache against the ROM records ------------------
    def expected(self, state):
        n = self.rom8(self.sym["ent_bench_counts"] + state)
        if n == 0:
            return {}
        layout = self.rom8(self.sym["ent_bench_layout"] + state)
        base = self.sym[LAYOUT_TABLES[layout]]
        return {i: self.rom8(base + i * ENT_DEF_BYTES + ENT_DEF_BEH)
                for i in range(n)}

    def cached(self):
        return {i: self.u8("ent_beh", i)
                for i in range(self.u8("ent_count"))}

    # ---- detector 2: what the entities actually do ----------------------
    def observe(self, frames=90):
        """-> (entities that changed metatile, frames with a step running)."""
        n = self.u8("ent_count")
        was = {i: (self.u8("ent_mt_x", i), self.u8("ent_mt_y", i))
               for i in range(n)}
        moved, stepping, posed = set(), 0, set()
        for button in (BUTTON_DOWN, BUTTON_UP, BUTTON_RIGHT, BUTTON_LEFT):
            self.nes.set_buttons(0, button)
            for _ in range(frames):
                self.nes.run_frames(1)
                for i in range(n):
                    if self.u8("ent_step", i):
                        stepping += 1
                    now = (self.u8("ent_mt_x", i), self.u8("ent_mt_y", i))
                    if now != was[i]:
                        moved.add(i)
                        was[i] = now
                    if self.u8("ent_pose", i) != 0:
                        posed.add(i)
            self.nes.set_buttons(0, 0)
            self.nes.run_frames(2)
        return moved, stepping, posed


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rom", default=str(REPO / "build" / "jrpg-engine-demo.nes"))
    ap.add_argument("--map", default=str(REPO / "build" / "jrpg-engine-demo.map"))
    ap.add_argument("--dbg", default=str(REPO / "build" / "jrpg-engine-demo.dbg"))
    ap.add_argument("--observe-state", type=int, default=9,
                    help="the population to watch for observable consequences")
    ap.add_argument("--observe-frames", type=int, default=90)
    ap.add_argument("--label", default="")
    args = ap.parse_args()

    sym = maplib.symbols(pathlib.Path(args.map), pathlib.Path(args.dbg))
    if "ent_beh" not in sym:
        print("!! this ROM has no ent_beh symbol -- it predates the cache",
              file=sys.stderr)
        return 2

    p = Probe(pathlib.Path(args.rom), sym)
    if not p.select_large_map():
        print("!! could not select the large map", file=sys.stderr)
        return 1

    label = args.label or pathlib.Path(args.rom).parent.parent.name
    print(f"ROM   : {args.rom}")
    print(f"label : {label}")
    print(f"ent_beh at ${sym['ent_beh']:04X}\n")

    # Discover the population count the way the Mesen script does -- by
    # cycling SELECT until the state wraps. A literal here is the fifth
    # duplicated-constant defect this project has had.
    p.set_state(0)
    count = 0
    for _ in range(24):
        p.press(BUTTON_SELECT)
        count += 1
        if p.u8("ent_state") == 0:
            break
    print(f"populations (discovered by cycling SELECT): {count}\n")

    total = bad_slots = 0
    disagree_states = []
    print(f"  {'state':>5}  {'slots':>5}  cache versus ROM records")
    for state in range(count):
        if not p.set_state(state):
            print(f"  {state:>5}  !! could not be reached")
            continue
        want, got = p.expected(state), p.cached()
        bad = {k: (got.get(k), v) for k, v in want.items()
               if got.get(k) != v}
        total += len(want)
        bad_slots += len(bad)
        if bad:
            disagree_states.append(state)
            detail = ", ".join(
                f"slot {k}: cache {BEH.get(v[0], v[0])} vs ROM {BEH.get(v[1], v[1])}"
                for k, v in sorted(bad.items()))
            print(f"  {state:>5}  {len(want):>5}  DISAGREES on {len(bad)}: "
                  f"{detail}")
        else:
            print(f"  {state:>5}  {len(want):>5}  ok")

    print(f"\nDIRECT DETECTOR: {bad_slots} of {total} cached classifications "
          f"disagree with the ROM records")
    if bad_slots:
        print(f"  states affected: {disagree_states}")

    st = args.observe_state
    if st < count and p.set_state(st):
        p.press(BUTTON_START)
        want = p.expected(st)
        pacing = sum(1 for v in want.values() if v in (2, 3))
        animating = sum(1 for v in want.values() if v == 1)
        moved, stepping, posed = p.observe(args.observe_frames)
        print(f"\nOBSERVABLE DETECTOR, state {st} "
              f"({len(want)} active, {pacing} should pace, "
              f"{animating} should animate):")
        print(f"  entities that changed metatile   {len(moved):>3}  "
              f"{sorted(moved)}")
        print(f"  frames with a step in progress   {stepping:>3}")
        print(f"  entities that left the stand pose{len(posed):>3}  "
              f"{sorted(posed)}")
        if pacing and not stepping:
            print(f"  !! {pacing} entities should pace and NONE took a step")
        if animating and not posed:
            print(f"  !! {animating} entities should animate and NONE did")
    else:
        print(f"\nOBSERVABLE DETECTOR: state {st} is not reachable on this "
              f"ROM; skipped")

    print(f"\nVERDICT: "
          f"{'CACHE DISAGREES WITH ROM' if bad_slots else 'CACHE MATCHES ROM'}")
    return 1 if bad_slots else 0


if __name__ == "__main__":
    raise SystemExit(main())
