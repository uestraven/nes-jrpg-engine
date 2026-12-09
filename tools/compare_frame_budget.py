#!/usr/bin/env python3
"""Frame-aligned complete-frame comparison of two ROMs on one route.

    python3 -I tools/compare_frame_budget.py --state 9 \
        --baseline-rom /tmp/c2-baseline/build/jrpg-engine-demo.nes \
        --baseline-map /tmp/c2-baseline/build/jrpg-engine-demo.map \
        --baseline-dbg /tmp/c2-baseline/build/jrpg-engine-demo.dbg

WHY THIS IS NOT THE SAME AS THE IMPROVEMENT IN THE WORKLOAD MINIMUM.
Assignment 008-C.2's preliminary performance acceptance §1 requires the two to
be kept apart, and they genuinely differ:

  IMPROVEMENT IN THE WORKLOAD MINIMUM is (candidate's worst frame) minus
  (baseline's worst frame). Those are DIFFERENT FRAMES -- the binding frame
  moved when the cache landed -- so the difference is a property of the
  workload, not of any one frame. It is the right number for a capacity
  claim and the wrong one for "what did the optimization save".

  FRAME-ALIGNED NET SAVING is measured per frame: the same frame of the same
  route on both builds, paired by the ROM's own frame counter, candidate idle
  minus baseline idle. It has a distribution -- a minimum, a median and a
  maximum -- because a frame with no entity doing anything expensive saves
  almost nothing and a frame where eight entities all evaluate saves a lot.

Both are reported here, and the binding frame of EACH build is identified so
the two identities are on the record rather than implied.

ALIGNMENT. Legs are measured in FRAMES, not main-loop iterations: the
candidate is faster, so an iteration count is reached at a different point
within a frame and the inter-leg pause then leaves the two builds out of
phase. Samples are paired by the ROM's `frame_count`, and the non-overlapping
counts are reported.
"""
import argparse
import json
import pathlib
import statistics
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import maplib  # noqa: E402
import frame_budget as FB  # noqa: E402
from nesemu.nes import (BUTTON_DOWN, BUTTON_LEFT, BUTTON_RIGHT,  # noqa: E402
                        BUTTON_START, BUTTON_UP)

REPO = HERE.parent
RESERVATION = 4500

ROUTE = [(BUTTON_DOWN, 70), (BUTTON_UP, 70), (BUTTON_RIGHT, 70),
         (BUTTON_LEFT, 70)]


class Side(FB.FrameBudget):
    def __init__(self, rom, sym, name):
        super().__init__(rom, sym)
        self.name = name
        self.frames = {}        # frame_count -> record

    def run_route(self, route, rendered_want):
        for button, count in route:
            self.nes.set_buttons(0, button)
            prev = (self.u16("str_rows"), self.u16("str_cols"))
            for _ in range(count):
                before = (self.u16("str_rows"), self.u16("str_cols"))
                tag = self.u16("frame_count")
                f = self.measure_frame()
                if f is None or not f.get("complete"):
                    continue
                after = (self.u16("str_rows"), self.u16("str_cols"))
                kind = ("row" if after[0] != before[0]
                        else ("col" if after[1] != before[1] else "-"))
                n = self.u8("ent_count")
                self.frames[tag] = {
                    "idle": FB.reclaimable(f.get("wait_frame", 0)),
                    "valid": bool(f["reached_wait"]) and not f["missed_delta"],
                    "kind": kind,
                    "rendered": self.u8("ent_drawn"),
                    "moving": sum(1 for i in range(n)
                                  if self.u8("ent_step", i)),
                    "update": f.get("ent_update_all", 0),
                    "draw": f.get("ent_draw_all", 0),
                }
            self.nes.set_buttons(0, 0)
            self.nes.run_frames(2)
            prev = prev


def describe(label, side, want):
    """The worst valid frame of a build, and what made it the worst."""
    xs = [(k, r) for k, r in side.frames.items() if r["valid"]]
    if not xs:
        return None
    k, w = min(xs, key=lambda kv: kv[1]["idle"])
    print(f"  {label}")
    print(f"    worst valid frame            frame_count {k}")
    print(f"    reclaimable idle             {w['idle']:>7}  "
          f"(margin {w['idle'] - RESERVATION:+})")
    print(f"    crossing / rendered / moving {w['kind']} / "
          f"{w['rendered']} / {w['moving']}")
    print(f"    ent_update_all / ent_draw_all{w['update']:>7} / {w['draw']}")
    return k, w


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
    ap.add_argument("--rendered", type=int, default=3)
    ap.add_argument("--json", default="")
    args = ap.parse_args()

    cand = Side(pathlib.Path(args.rom),
                maplib.symbols(pathlib.Path(args.map),
                               pathlib.Path(args.dbg)), "candidate")
    base = Side(pathlib.Path(args.baseline_rom),
                maplib.symbols(pathlib.Path(args.baseline_map),
                               pathlib.Path(args.baseline_dbg)), "baseline")

    for s in (base, cand):
        if not s.select_large_map():
            print(f"!! {s.name}: no large map", file=sys.stderr)
            return 1
        if not s.set_state(args.state):
            print(f"!! {s.name}: cannot reach state {args.state}",
                  file=sys.stderr)
            return 1
        s.press(BUTTON_START)
    if base.u8("ent_count") != cand.u8("ent_count"):
        print(f"!! population differs: baseline {base.u8('ent_count')}, "
              f"candidate {cand.u8('ent_count')}", file=sys.stderr)
        return 2

    print(f"state {args.state}: {cand.u8('ent_count')} active on both builds")
    print(f"route {sum(n for _x, n in ROUTE)} frames, every frame measured "
          f"instruction-level on BOTH builds\n")
    for s in (base, cand):
        s.run_route(ROUTE, args.rendered)

    shared = sorted(set(base.frames) & set(cand.frames))
    pairs = [(k, base.frames[k], cand.frames[k]) for k in shared
             if base.frames[k]["valid"] and cand.frames[k]["valid"]]
    print(f"frames sampled: baseline {len(base.frames)}, candidate "
          f"{len(cand.frames)}; shared {len(shared)}; "
          f"valid on both {len(pairs)}")
    inval_b = sum(1 for r in base.frames.values() if not r["valid"])
    inval_c = sum(1 for r in cand.frames.values() if not r["valid"])
    print(f"overrun or incomplete: baseline {inval_b}, candidate {inval_c}")
    if not pairs:
        print("!! no frame was valid on both builds", file=sys.stderr)
        return 1

    print("\n--- THE BINDING FRAME OF EACH BUILD (not the same frame) ---")
    bb = describe("baseline", base, args.rendered)
    bc = describe("candidate", cand, args.rendered)
    if bb and bc:
        print(f"\n  improvement in the WORKLOAD MINIMUM: "
              f"{bc[1]['idle'] - bb[1]['idle']:+} cycles")
        print(f"  (frame_count {bb[0]} against {bc[0]} -- DIFFERENT FRAMES, "
              f"so this is a property of the workload, not a per-frame "
              f"saving)")
        if bb[0] != bc[0]:
            print(f"  THE BINDING FRAME MOVED.")
            same = cand.frames.get(bb[0])
            if same and same["valid"]:
                print(f"  the baseline's binding frame, on the candidate: "
                      f"{same['idle']} idle "
                      f"({same['idle'] - bb[1]['idle']:+})")
            other = base.frames.get(bc[0])
            if other and other["valid"]:
                print(f"  the candidate's binding frame, on the baseline: "
                      f"{other['idle']} idle "
                      f"({bc[1]['idle'] - other['idle']:+})")

    deltas = [(c["idle"] - b["idle"], k, b, c) for k, b, c in pairs]
    vals = sorted(d[0] for d in deltas)
    print("\n--- FRAME-ALIGNED NET SAVING, same frame on both builds ---")
    print(f"  frames compared              {len(vals)}")
    print(f"  minimum                      {vals[0]:>+7}")
    print(f"  median (typical)             {int(statistics.median(vals)):>+7}")
    print(f"  mean                         {statistics.mean(vals):>+7.0f}")
    print(f"  maximum                      {vals[-1]:>+7}")
    worst = min(deltas, key=lambda d: d[0])
    best = max(deltas, key=lambda d: d[0])
    for tag, d in (("least", worst), ("most", best)):
        _, k, b, c = d
        print(f"  the frame that saved the {tag:<5} frame_count {k}: "
              f"{b['idle']} -> {c['idle']} ({d[0]:+}), {b['kind']} crossing, "
              f"{b['rendered']} rendered, {b['moving']} moving")

    def band(label, pred):
        xs = [d[0] for d in deltas if pred(d[2], d[3])]
        if not xs:
            print(f"  {label:<40} NO SAMPLE")
            return
        print(f"  {label:<40}min {min(xs):+6}  median "
              f"{int(statistics.median(xs)):+6}  max {max(xs):+6}  "
              f"({len(xs)} frames)")

    print("\n--- NET SAVING BY CONDITION ---")
    band("row crossing", lambda b, c: b["kind"] == "row")
    band("column crossing", lambda b, c: b["kind"] == "col")
    band("no crossing", lambda b, c: b["kind"] == "-")
    band(f"{args.rendered} rendered",
         lambda b, c: b["rendered"] == args.rendered)
    band("no entity moving", lambda b, c: b["moving"] == 0)
    band("at least one moving", lambda b, c: b["moving"] > 0)

    print("\n--- ENTITY PATH COST, same frames ---")
    for key in ("update", "draw"):
        bs = [b[key] for _k, b, _c in pairs]
        cs = [c[key] for _k, _b, c in pairs]
        name = "ent_update_all" if key == "update" else "ent_draw_all"
        print(f"  {name:<16} baseline max {max(bs):>6}  candidate max "
              f"{max(cs):>6}  delta {max(cs) - max(bs):+}")
        print(f"  {'':<16} baseline mean {statistics.mean(bs):>5.0f}  "
              f"candidate mean {statistics.mean(cs):>5.0f}  "
              f"delta {statistics.mean(cs) - statistics.mean(bs):+.0f}")

    if args.json:
        pathlib.Path(args.json).write_text(json.dumps({
            "pairs": [{"frame": k, "baseline": b, "candidate": c}
                      for k, b, c in pairs],
            "binding": {"baseline": bb[0] if bb else None,
                        "candidate": bc[0] if bc else None},
        }, indent=1))
        print(f"\nwritten to {args.json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
