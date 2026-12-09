#!/usr/bin/env python3
"""Classify complete-frame samples by the EXACT populations that produced them.

Assignment 008-C §13 asks that the mixed-population capacity evidence record
the actual active, updated, visible and rendered counts of every sample, and
report the row- and column-crossing classes separately for the case where
exactly three NPCs were rendered.

    python3 -I tools/measure_mixed_capacity.py --state 8

WHY THIS IS NOT ALREADY IN frame_budget.py. That tool reports the worst valid
frame per condition, which is the right thing for a capacity figure and the
wrong thing for establishing WHICH workload produced it. A worst frame at
"state 8" could be a frame where only one NPC happened to be visible, and the
capacity claim would then describe a lighter workload than the one being
recommended. §16 says a route that qualifies only because several NPCs stop
being visible is insufficient; this is the measurement that can tell.

EVERY FRAME IS MEASURED INSTRUCTION-LEVEL, and classified by:
  * the crossing kind     -- row, column or neither, from str_rows / str_cols
  * the rendered count    -- ent_drawn at the DMA that presented the frame
  * the visible count     -- ent_visible
  * the active count      -- ent_count, which equals UPDATED: ent_update_all
                             walks every occupied slot every frame
and only complete frames are kept, per the frame_budget contract.
"""
import argparse
import collections
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import maplib  # noqa: E402
import frame_budget as FB  # noqa: E402
from nesemu.nes import (BUTTON_A, BUTTON_DOWN, BUTTON_LEFT, BUTTON_RIGHT,  # noqa
                        BUTTON_SELECT, BUTTON_START, BUTTON_UP)

REPO = HERE.parent
RESERVATION = 4500

# A route that keeps the near NPCs on screen while crossing boundaries in both
# axes. Deliberately short legs: §16 forbids qualifying a workload on a route
# where the NPCs drift out of view.
ROUTE = [(BUTTON_DOWN, 70), (BUTTON_UP, 70), (BUTTON_RIGHT, 70),
         (BUTTON_LEFT, 70), (BUTTON_DOWN, 40), (BUTTON_RIGHT, 40),
         (BUTTON_UP, 40), (BUTTON_LEFT, 40)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rom", default=str(REPO / "build" / "jrpg-engine-demo.nes"))
    ap.add_argument("--map", default=str(REPO / "build" / "jrpg-engine-demo.map"))
    ap.add_argument("--dbg", default=str(REPO / "build" / "jrpg-engine-demo.dbg"))
    ap.add_argument("--state", type=int, default=8)
    ap.add_argument("--rendered", type=int, default=3,
                    help="the rendered count the capacity claim is about")
    ap.add_argument("--json", default="")
    args = ap.parse_args()

    sym = maplib.symbols(pathlib.Path(args.map), pathlib.Path(args.dbg))
    b = FB.FrameBudget(pathlib.Path(args.rom), sym)
    if not b.select_large_map():
        print("!! could not select the large map", file=sys.stderr)
        return 1
    if not b.set_state(args.state):
        print(f"!! could not reach state {args.state}", file=sys.stderr)
        return 1
    b.press(BUTTON_START)

    print(f"state {args.state}: active {b.u8('ent_count')}, "
          f"visible {b.u8('ent_visible')}, rendered {b.u8('ent_drawn')}")
    print(f"route: {sum(n for _x, n in ROUTE)} frames, every one measured "
          f"instruction-level")

    rows = []
    incomplete = overruns = 0
    unmeasured_intervals = 0

    for button, count in ROUTE:
        b.nes.set_buttons(0, button)
        # RE-BASELINE AFTER EVERY UNMEASURED INTERVAL. §7.1: the previous
        # version carried prev_rows/prev_cols across the `run_frames(2)`
        # between legs, so a crossing that happened during an UNMEASURED
        # frame was attributed to the next MEASURED one. The counters are
        # re-read here, after the gap and before the first measured frame of
        # the leg, so every classified crossing belongs to the frame it is
        # recorded against.
        prev_rows, prev_cols = b.u16("str_rows"), b.u16("str_cols")
        for _ in range(count):
            # Counters captured BEFORE and AFTER the measured interval, so the
            # classification describes that interval and nothing outside it.
            before_rows, before_cols = b.u16("str_rows"), b.u16("str_cols")
            before_oam = b.u8("ms_prev") if "ms_prev" in sym else -1
            f = b.measure_frame()
            if f is None or not f.get("complete"):
                incomplete += 1
                prev_rows, prev_cols = b.u16("str_rows"), b.u16("str_cols")
                continue
            if not f["reached_wait"] or f["missed_delta"]:
                overruns += 1
                prev_rows, prev_cols = b.u16("str_rows"), b.u16("str_cols")
                continue
            r, c = b.u16("str_rows"), b.u16("str_cols")
            kind = "row" if r != before_rows else ("col" if c != before_cols
                                                   else "-")
            prev_rows, prev_cols = r, c
            moving = sum(1 for i in range(b.u8("ent_count"))
                         if b.u8("ent_step", i))
            oam = b.u8("ms_prev") if "ms_prev" in sym else -1
            rows.append({
                "idle": FB.reclaimable(f.get("wait_frame", 0)),
                "kind": kind,
                "active": b.u8("ent_count"),
                "visible": b.u8("ent_visible"),
                "rendered": b.u8("ent_drawn"),
                "moving": moving,
                "oam": oam,
                # §7.2: how the OAM occupancy changed across this interval,
                # which is what says whether a park happened in it.
                "oam_before": before_oam,
                "parked": max(0, before_oam - oam) if oam >= 0 else -1,
            })
        b.nes.set_buttons(0, 0)
        b.nes.run_frames(2)

    if not rows:
        print("!! no valid frame samples", file=sys.stderr)
        return 1

    want = args.rendered
    print(f"\nvalid frames {len(rows)}   incomplete {incomplete}   "
          f"overruns {overruns}")
    if overruns or incomplete:
        print(f"   !! NOT DEADLINE-CLEAN: {overruns} overrun and "
              f"{incomplete} incomplete samples. §7.3 -- a workload with "
              f"overruns cannot be called deadline-clean on the strength of "
              f"its surviving frames, and every capacity figure below "
              f"describes only the frames that survived.")
    else:
        print(f"   deadline-clean: every frame of the route was complete and "
              f"met its deadline")
    print(f"   unmeasured inter-leg intervals: {len(ROUTE)} "
          f"(counters re-baselined after each; §7.1)")

    # ---- the population composition of the whole sample -------------------
    comp = collections.Counter((r["active"], r["visible"], r["rendered"])
                               for r in rows)
    print(f"\npopulation composition of the samples "
          f"(active, visible, rendered):")
    for key, n in sorted(comp.items(), key=lambda kv: -kv[1]):
        flag = "  <-- the claimed workload" if key[2] == want else ""
        print(f"   {str(key):<16}{n:>6} frames{flag}")

    # ---- the classes the capacity claim rests on --------------------------
    def worst(pred, label):
        xs = [r for r in rows if pred(r)]
        if not xs:
            print(f"   {label:<46} NO SAMPLE")
            return None
        w = min(xs, key=lambda r: r["idle"])
        print(f"   {label:<46}{w['idle']:>7}  "
              f"(margin {w['idle'] - RESERVATION:+}, {len(xs)} frames)")
        return w

    mv = collections.Counter(r["moving"] for r in rows)
    print(f"\nsimultaneously-moving entities across the samples:")
    for k in sorted(mv):
        print(f"   {k} moving: {mv[k]:>5} frames")

    print(f"\nminimum reclaimable idle, by class:")
    worst(lambda r: True, "any valid frame")
    worst(lambda r: r["rendered"] == want,
          f"exactly {want} rendered")
    worst(lambda r: r["rendered"] == want and r["kind"] == "row",
          f"ROW crossing + exactly {want} rendered")
    worst(lambda r: r["rendered"] == want and r["kind"] == "col",
          f"COLUMN crossing + exactly {want} rendered")
    worst(lambda r: r["rendered"] > want, f"MORE than {want} rendered")
    worst(lambda r: r["rendered"] < want, f"FEWER than {want} rendered")
    worst(lambda r: r["moving"] == 0, "no entity moving")
    worst(lambda r: r["moving"] > 0, "at least one entity moving")
    worst(lambda r: r["rendered"] == want and r["moving"] > 0,
          f"exactly {want} rendered AND moving")
    worst(lambda r: r["rendered"] == want and r["kind"] == "row"
          and r["moving"] > 0,
          f"ROW crossing + {want} rendered + moving")
    worst(lambda r: r["rendered"] == want and r["kind"] == "col"
          and r["moving"] > 0,
          f"COLUMN crossing + {want} rendered + moving")

    n_row = sum(1 for r in rows if r["kind"] == "row")
    n_col = sum(1 for r in rows if r["kind"] == "col")
    n_row_w = sum(1 for r in rows
                  if r["kind"] == "row" and r["rendered"] == want)
    n_col_w = sum(1 for r in rows
                  if r["kind"] == "col" and r["rendered"] == want)
    print(f"\ncrossings: {n_row} row ({n_row_w} with exactly {want} "
          f"rendered), {n_col} column ({n_col_w} with exactly {want})")

    viol = [r for r in rows if r["idle"] < RESERVATION]
    print(f"frames below the {RESERVATION}-cycle reservation: "
          f"{len(viol)} of {len(rows)}")
    if viol:
        w = min(viol, key=lambda r: r["idle"])
        print(f"   worst: {w['idle']} cycles, {w['kind']}, "
              f"active {w['active']} visible {w['visible']} "
              f"rendered {w['rendered']}")

    if args.json:
        pathlib.Path(args.json).write_text(json.dumps(rows, indent=1))
        print(f"\nper-frame records written to {args.json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
