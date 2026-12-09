#!/usr/bin/env python3
"""Frame-aligned entity-state equivalence between two ROMs.

    python3 -I tools/compare_entities.py \
        --baseline-rom /tmp/base/build/jrpg-engine-demo.nes \
        --baseline-map /tmp/base/build/jrpg-engine-demo.map \
        --baseline-dbg /tmp/base/build/jrpg-engine-demo.dbg \
        --state 9

WHY THIS EXISTS AND `compare_streams.py` IS NOT ENOUGH. That tool compares
what reaches the screen -- all 256 OAM bytes, both nametables, both attribute
tables, palette RAM, the camera, the scroll shadows and a short list of
scalars. Assignment 008-C.2 §7 asks for something different and stricter: the
ENTITY STATE itself, field by field, across equivalent completed frames. Two
builds can agree pixel for pixel while one of them has an entity whose
behaviour timer is a frame out, and the whole claim of Lever 4 is that no
entity state changes at all.

THE FIELDS COMPARED, which are §7's list:

  ent_def      the definition identity
  behaviour    the classification -- from `ent_beh` where the ROM has it, and
               from the ROM DEFINITION RECORD where it does not. The baseline
               has no cache, so its classification has to be derived the way
               the baseline itself derives it: index * 6 into the layout's
               table, behaviour field. That is the whole point: the candidate
               must agree with what the baseline COMPUTED
  ent_mt_x/y   logical metatile coordinates
  ent_off_x/y  signed sub-metatile offsets
  world px/py  mt * 16 + signed offset, the actual world-pixel position
  ent_dir      direction
  ent_step     remaining movement frames
  ent_timer    behaviour timer
  ent_walk     animation timer
  ent_pose     animation pose
  ent_flags    active, visible and rendered
  attempts     can_step calls, and how many were accepted or refused

WHERE THE SAMPLE IS TAKEN. At `ms_begin`, once per main-loop iteration, after
every entity has been updated and before anything is drawn. Sampling at NMI
entry tears the state across `ent_update_all` -- that error produced two
spurious three-pixel jumps during 008-C.1 and is not repeated here.

ALIGNMENT. The Nth sample of one run is compared with the Nth sample of the
other. On a deadline-clean workload one main-loop iteration is one frame on
both builds, so that is frame alignment. Where a workload overruns, iterations
and frames diverge and the run says so rather than quietly comparing a
candidate frame against a different baseline frame.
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
ENT_DEF_BYTES = 6
ENT_DEF_BEH = 2
BEH = {0: "STILL", 1: "ANIM", 2: "PACE_H", 3: "PACE_V"}
LAYOUT_TABLES = {0: "ent_def_table", 1: "ent_def_crowd",
                 2: "ent_def_sparse", 3: "ent_def_sparse_move"}
ENT_FREE = 0xFF

ROUTES = {
    # Both axes. Row crossings are the engine's most expensive frame, which
    # is why this is the default -- and why the baseline overruns on it at
    # the larger populations.
    "mixed": [(BUTTON_DOWN, 90), (BUTTON_UP, 90), (BUTTON_RIGHT, 90),
              (BUTTON_LEFT, 90), (BUTTON_DOWN, 50), (BUTTON_RIGHT, 50)],
    # COLUMN crossings only. A column crossing is cheaper than a row
    # crossing, so this keeps the BASELINE deadline-clean at populations
    # where the mixed route does not -- which is how the overloaded
    # comparisons get a deadline-clean counterpart instead of an argument.
    "horizontal": [(BUTTON_RIGHT, 110), (BUTTON_LEFT, 110),
                   (BUTTON_RIGHT, 110), (BUTTON_LEFT, 110)],
}
ROUTE = ROUTES["mixed"]

FIELDS = ("def", "beh", "mt_x", "mt_y", "off_x", "off_y", "px", "py",
          "dir", "step", "timer", "walk", "pose", "flags")


class Run:
    def __init__(self, rom, sym, name):
        self.name = name
        self.sym = sym
        self.nes = NES(str(rom))
        self.nes.reset()
        self.nes.run_frames(10)
        self.has_cache = "ent_beh" in sym
        self.ms_begin = sym["ms_begin"]
        self.nmi = sym["nmi_handler"]
        self.can_step = sym["can_step"]
        self.ent_max = 12
        self.samples = []
        self.frames = 0
        self.iterations = 0
        self.attempts = 0
        self.accepted = 0
        self.refused = 0

    def u8(self, name, offset=0):
        return self.nes.ram[(self.sym[name] & 0x07FF) + offset]

    def u16(self, name):
        b = self.sym[name] & 0x07FF
        return self.nes.ram[b] | (self.nes.ram[b + 1] << 8)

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

    def reachable_states(self):
        """How many populations SELECT cycles through on THIS build.

        §10: "Validate that the requested population and initial conditions
        exist on both builds." A comparison that silently left one build in a
        different population reported 1,337 differing frames during 008-B and
        none of them were real.
        """
        self.set_state(0)
        n = 0
        for _ in range(24):
            self.press(BUTTON_SELECT)
            n += 1
            if self.u8("ent_state") == 0:
                return n
        return n

    # ---- the behaviour classification, from whichever source this build has
    def behaviour_of(self, slot):
        if self.has_cache:
            return self.u8("ent_beh", slot)
        # The baseline computes it: ent_def indexes the layout's record table.
        d = self.u8("ent_def", slot)
        if d == ENT_FREE:
            return 0                            # def_byte_beh's free-slot answer
        layout = self.rom8(self.sym["ent_bench_layout"] + self.u8("ent_state"))
        base = self.sym[LAYOUT_TABLES[layout]]
        return self.rom8(base + d * ENT_DEF_BYTES + ENT_DEF_BEH)

    @staticmethod
    def _signed(v):
        return v - 256 if v >= 128 else v

    def sample(self):
        # TAGGED WITH THE ROM'S OWN FRAME COUNTER, so samples are paired by
        # the frame they describe rather than by their position in a list.
        # Comparing by list position drifts: the candidate is faster, so an
        # ms_begin can fall on the other side of a measurement window's edge
        # and the whole tail of the list shifts by one. That produced six
        # "differing" samples at state 1, every one of them slot 0's VISIBLE
        # and DRAWN bits at the moment an NPC crossed the viewport edge --
        # two runs looking at different frames, not two different behaviours.
        out = []
        for i in range(self.u8("ent_count")):
            mx, my = self.u8("ent_mt_x", i), self.u8("ent_mt_y", i)
            ox, oy = self.u8("ent_off_x", i), self.u8("ent_off_y", i)
            out.append({
                "def": self.u8("ent_def", i),
                "beh": self.behaviour_of(i),
                "mt_x": mx, "mt_y": my,
                "off_x": ox, "off_y": oy,
                "px": mx * 16 + self._signed(ox),
                "py": my * 16 + self._signed(oy),
                "dir": self.u8("ent_dir", i),
                "step": self.u8("ent_step", i),
                "timer": self.u8("ent_timer", i),
                "walk": self.u8("ent_walk", i),
                "pose": self.u8("ent_pose", i),
                "flags": self.u8("ent_flags", i),
            })
        return out

    def run_route(self, route):
        cpu = self.nes.cpu
        for button, count in route:
            self.nes.set_buttons(0, button)
            # LEGS ARE MEASURED IN FRAMES, NOT ITERATIONS, and that is the
            # difference between a real comparison and a phase artifact. The
            # first version ended each leg after `count` main-loop
            # iterations. The candidate is faster, so it reached that count
            # at a different point within a frame, the inter-leg
            # `run_frames(2)` then left the two builds a frame or two out of
            # phase, and state 1 reported one differing sample: slot 0's
            # VISIBLE and DRAWN bits at the moment an NPC crossed the
            # viewport edge. Nothing about the entity had changed -- the two
            # runs were simply looking at different frames. The ROM responds
            # to input per FRAME, so the controller script has to be
            # identical in frames.
            taken = 0
            while taken < count:
                pc = cpu.pc
                if pc == self.nmi:
                    self.frames += 1
                    taken += 1
                if pc == self.ms_begin:
                    self.iterations += 1
                    self.samples.append((self.u16("frame_count"),
                                         self.sample()))
                if pc == self.can_step:
                    self.attempts += 1
                    sp0 = cpu.sp
                    while True:
                        self.nes.step_instruction()
                        if cpu.sp >= sp0 + 2:
                            break
                    if cpu.p & 0x01:
                        self.refused += 1
                    else:
                        self.accepted += 1
                    continue
                self.nes.step_instruction()
            self.nes.set_buttons(0, 0)
            self.nes.run_frames(2)


def main():
    ap = argparse.ArgumentParser()
    b = REPO / "build"
    ap.add_argument("--rom", default=str(b / "jrpg-engine-demo.nes"))
    ap.add_argument("--map", default=str(b / "jrpg-engine-demo.map"))
    ap.add_argument("--dbg", default=str(b / "jrpg-engine-demo.dbg"))
    ap.add_argument("--baseline-rom", required=True)
    ap.add_argument("--baseline-map", required=True)
    ap.add_argument("--baseline-dbg", required=True)
    ap.add_argument("--state", type=int, default=9)
    ap.add_argument("--route", choices=sorted(ROUTES), default="mixed")
    ap.add_argument("--json", default="")
    args = ap.parse_args()
    route = ROUTES[args.route]

    cand = Run(pathlib.Path(args.rom),
               maplib.symbols(pathlib.Path(args.map), pathlib.Path(args.dbg)),
               "candidate")
    base = Run(pathlib.Path(args.baseline_rom),
               maplib.symbols(pathlib.Path(args.baseline_map),
                              pathlib.Path(args.baseline_dbg)),
               "baseline")

    print(f"candidate cache: {'ent_beh present' if cand.has_cache else 'ABSENT'}")
    print(f"baseline  cache: {'ent_beh present' if base.has_cache else 'absent -- classification derived from the ROM records, as the baseline derives it'}")

    for r in (cand, base):
        if not r.select_large_map():
            print(f"!! {r.name}: could not select the large map",
                  file=sys.stderr)
            return 1

    # §10: the population must exist on BOTH builds.
    nb, nc = base.reachable_states(), cand.reachable_states()
    print(f"populations: baseline {nb}, candidate {nc}")
    if args.state >= min(nb, nc):
        print(f"!! state {args.state} is not reachable on both builds "
              f"(baseline has {nb}, candidate has {nc}). REFUSING to compare "
              f"-- this is the check that caught a 1,337-frame false "
              f"difference in 008-B.", file=sys.stderr)
        return 2

    for r in (cand, base):
        if not r.set_state(args.state):
            print(f"!! {r.name}: could not reach state {args.state}",
                  file=sys.stderr)
            return 1
        r.press(BUTTON_START)

    if base.u8("ent_count") != cand.u8("ent_count"):
        print(f"!! active population differs before the route: baseline "
              f"{base.u8('ent_count')}, candidate {cand.u8('ent_count')}",
              file=sys.stderr)
        return 2

    print(f"state {args.state}: {cand.u8('ent_count')} active on both builds")
    print(f"route '{args.route}': {sum(n for _x, n in route)} frames, "
          f"instruction-level, sampled at ms_begin\n")

    for r in (base, cand):
        r.run_route(route)

    # PAIRED BY THE ROM'S FRAME COUNTER. Only frames BOTH runs sampled are
    # compared, and how many that is gets reported, so a shrinking overlap
    # cannot hide behind a passing verdict.
    bmap = dict(base.samples)
    cmap = dict(cand.samples)
    shared = sorted(set(bmap) & set(cmap))
    n = len(shared)
    print(f"baseline: {base.iterations} iterations, {base.frames} frames, "
          f"{len(bmap)} distinct frames sampled")
    print(f"candidate: {cand.iterations} iterations, {cand.frames} frames, "
          f"{len(cmap)} distinct frames sampled")
    # ONE LEG BOUNDARY CAN CLIP ONE FRAME OR ONE ITERATION, because a leg
    # ends when its iteration count is reached and that may be before or
    # after the NMI that bounds the frame. A discrepancy up to the number of
    # legs is that; more than that would mean the main loop is not running
    # once per frame, which is a real finding.
    legs = len(route)
    for r in (base, cand):
        slack = abs(r.frames - r.iterations)
        if slack > legs:
            print(f"   !! {r.name}: {r.frames} frames against "
                  f"{r.iterations} iterations across {legs} legs -- more "
                  f"than one discrepancy per leg boundary, so this workload "
                  f"is not running one update per frame. The comparison "
                  f"below is ITERATION-aligned and must not be described as "
                  f"frame-aligned.")
        elif slack:
            print(f"   {r.name}: {r.frames} frames, {r.iterations} "
                  f"iterations -- {slack} of {legs} leg boundaries clipped a "
                  f"frame, which is the expected boundary effect")
    print(f"comparing {n} frames present in BOTH runs "
          f"(baseline-only {len(set(bmap) - set(cmap))}, candidate-only "
          f"{len(set(cmap) - set(bmap))})\n")
    if n < 0.9 * max(len(bmap), len(cmap)):
        print(f"   !! only {n} frames overlap; the comparison covers less "
              f"than 90% of either run and should not be cited as full "
              f"coverage")

    diffs = collections.Counter()
    first = []
    equal_frames = 0
    for k in shared:
        bs, cs = bmap[k], cmap[k]
        if len(bs) != len(cs):
            diffs["population"] += 1
            if len(first) < 5:
                first.append((k, "population", len(bs), len(cs)))
            continue
        same = True
        for slot, (bb, cc) in enumerate(zip(bs, cs)):
            for f in FIELDS:
                if bb[f] != cc[f]:
                    diffs[f] += 1
                    same = False
                    if len(first) < 5:
                        first.append((k, f"slot {slot} {f}", bb[f], cc[f]))
        if same:
            equal_frames += 1

    print(f"  {'field':<12}{'differing samples':>20}")
    for f in ("population",) + FIELDS:
        print(f"  {f:<12}{diffs[f]:>20}")
    print(f"\nidentical samples: {equal_frames} of {n}")

    # §10: "Use deadline-clean workloads as primary equivalence evidence.
    # Report overloaded comparisons separately." Whether each side was
    # deadline-clean is therefore part of the result, not a footnote: a
    # missed deadline means that build skipped a main-loop body, so its
    # entities fall a frame behind and every animation timer diverges. That
    # is a real difference and it is NOT caused by the optimization.
    print(f"\ndeadline health over the route:")
    print(f"  {'':<12}{'missed':>8}{'refused VRAM':>14}"
          f"{'refused sprites':>17}")
    for r in (base, cand):
        print(f"  {r.name:<12}{r.u16('missed_count'):>8}"
              f"{r.u8('str_overflow'):>14}{r.u8('ent_refused'):>17}")
    base_clean = base.u16("missed_count") == 0
    cand_clean = cand.u16("missed_count") == 0
    if not (base_clean and cand_clean):
        print(f"  !! OVERLOADED COMPARISON -- "
              f"{'baseline' if not base_clean else ''}"
              f"{' and ' if not base_clean and not cand_clean else ''}"
              f"{'candidate' if not cand_clean else ''} missed deadlines. A "
              f"build that misses a deadline skips a main-loop body, so its "
              f"entities fall a frame behind and every animation and "
              f"behaviour timer diverges from the other build's. This "
              f"comparison is reported SEPARATELY and is not primary "
              f"equivalence evidence.")

    print(f"\nmovement attempts and outcomes:")
    print(f"  {'':<12}{'attempts':>10}{'accepted':>10}{'refused':>10}")
    for r in (base, cand):
        print(f"  {r.name:<12}{r.attempts:>10}{r.accepted:>10}{r.refused:>10}")
    attempts_match = (base.attempts, base.accepted, base.refused) == \
                     (cand.attempts, cand.accepted, cand.refused)

    if first:
        print(f"\nfirst differences:")
        for k, what, bv, cv in first:
            print(f"  sample {k}: {what}: baseline {bv}, candidate {cv}")

    ok = equal_frames == n and attempts_match
    kind = "deadline-clean" if (base_clean and cand_clean) else "OVERLOADED"
    print(f"\nVERDICT ({kind}): "
          f"{'EQUIVALENT' if ok else 'NOT EQUIVALENT'}")
    if not attempts_match:
        print("  the movement attempt counts differ, which is a behaviour "
              "difference even if every sampled field agreed")

    if args.json:
        pathlib.Path(args.json).write_text(json.dumps({
            "state": args.state, "samples": n, "identical": equal_frames,
            "diffs": dict(diffs),
            "baseline": {"attempts": base.attempts, "accepted": base.accepted,
                         "refused": base.refused, "frames": base.frames,
                         "iterations": base.iterations},
            "candidate": {"attempts": cand.attempts, "accepted": cand.accepted,
                          "refused": cand.refused, "frames": cand.frames,
                          "iterations": cand.iterations},
        }, indent=1))
        print(f"\nwritten to {args.json}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
