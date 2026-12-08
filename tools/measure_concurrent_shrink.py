#!/usr/bin/env python3
"""Align a large OAM occupancy decrease with an expensive streaming frame.

Assignment 008-C §13's outstanding measurement for selective parking: the
shrink cost model is known in isolation, but the question that matters for a
frame budget is what a large shrink costs ON a row- or column-crossing frame,
where the streamer is already consuming most of the main thread.

    python3 -I tools/measure_concurrent_shrink.py

Every frame is measured instruction-level and classified by crossing kind and
by whether the OAM occupancy fell. Controller-driven throughout -- the
population changes come from SELECT presses, not from writing ent_state -- so
these are reachable measurements and not instrumented bounds.
"""
import argparse
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import maplib  # noqa: E402
import frame_budget as FB  # noqa: E402
from nesemu.nes import (BUTTON_A, BUTTON_DOWN, BUTTON_SELECT,  # noqa
                        BUTTON_START, BUTTON_UP)

REPO = HERE.parent
RESERVATION = 4500


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rom", default=str(REPO / "build" / "jrpg-engine-demo.nes"))
    ap.add_argument("--map", default=str(REPO / "build" / "jrpg-engine-demo.map"))
    ap.add_argument("--dbg", default=str(REPO / "build" / "jrpg-engine-demo.dbg"))
    args = ap.parse_args()

    sym = maplib.symbols(pathlib.Path(args.map), pathlib.Path(args.dbg))
    b = FB.FrameBudget(pathlib.Path(args.rom), sym)
    if not b.select_large_map():
        print("!! could not select the large map", file=sys.stderr)
        return 1
    b.press(BUTTON_START)

    print("Walking VERTICALLY throughout, so a row crossing occurs every")
    print("eight frames, while SELECT cycles the population from its largest")
    print("to its smallest -- which is how a large shrink is made to land on")
    print("an expensive frame rather than waiting for one to coincide.\n")

    shrinks = []
    prev_rows, prev_cols = b.u16("str_rows"), b.u16("str_cols")
    prev_occ = b.u8("ms_prev")
    incomplete = overruns = 0
    frames = 0

    # OSCILLATE BETWEEN TWO DEADLINE-CLEAN STATES with a large occupancy gap,
    # many times, while holding a vertical direction.
    #
    # State 6 is eight crowded NPCs -- 32 OAM entries -- and state 1 is two --
    # 12 entries. A 20-entry shrink, and BOTH states are deadline-clean, which
    # matters: the first version of this route cycled through state 5 (twelve
    # NPCs), which overruns, and 50 of its frames were disqualified and its
    # missed-deadline count made the idle figures unusable.
    #
    # A row crossing happens every eight frames at 1 px/frame and a shrink
    # lands on whichever frame the SELECT press settles on, so roughly one
    # shrink in eight coincides with a crossing. Twenty oscillations give
    # enough coincidences to report rather than one or two.
    cycle = []
    for _ in range(10):
        cycle += [6, 1]
    for target in cycle:
        # Press SELECT until the state is reached, measuring every frame.
        for _ in range(14):
            if b.u8("ent_state") == target:
                break
            b.nes.set_buttons(0, BUTTON_SELECT)
            for _ in range(4):
                frames += 1
                f = b.measure_frame()
                if f is None or not f.get("complete"):
                    incomplete += 1
                    continue
                r, c = b.u16("str_rows"), b.u16("str_cols")
                occ = b.u8("ms_prev")
                kind = ("row" if r != prev_rows
                        else ("col" if c != prev_cols else "-"))
                if not f["reached_wait"] or f["missed_delta"]:
                    overruns += 1
                elif occ < prev_occ:
                    shrinks.append({
                        "idle": FB.reclaimable(f.get("wait_frame", 0)),
                        "kind": kind, "before": prev_occ, "after": occ,
                        "vacated": prev_occ - occ,
                        "missed": b.u16("missed_count"),
                        "overflow": b.u8("str_overflow"),
                        "refused": b.u8("ent_refused"),
                    })
                prev_rows, prev_cols, prev_occ = r, c, occ
            b.nes.set_buttons(0, 0)
            # Keep walking vertically between presses so crossings continue.
            b.nes.set_buttons(0, BUTTON_DOWN if target % 2 else BUTTON_UP)
            for _ in range(10):
                frames += 1
                f = b.measure_frame()
                if f is None or not f.get("complete"):
                    incomplete += 1
                    continue
                r, c = b.u16("str_rows"), b.u16("str_cols")
                occ = b.u8("ms_prev")
                kind = ("row" if r != prev_rows
                        else ("col" if c != prev_cols else "-"))
                if not f["reached_wait"] or f["missed_delta"]:
                    overruns += 1
                elif occ < prev_occ:
                    shrinks.append({
                        "idle": FB.reclaimable(f.get("wait_frame", 0)),
                        "kind": kind, "before": prev_occ, "after": occ,
                        "vacated": prev_occ - occ,
                        "missed": b.u16("missed_count"),
                        "overflow": b.u8("str_overflow"),
                        "refused": b.u8("ent_refused"),
                    })
                prev_rows, prev_cols, prev_occ = r, c, occ
            b.nes.set_buttons(0, 0)

    print(f"frames measured instruction-level : {frames}")
    print(f"incomplete / overruns             : {incomplete} / {overruns}")
    print(f"shrink frames captured            : {len(shrinks)}\n")
    if not shrinks:
        print("!! no shrink frames captured", file=sys.stderr)
        return 1

    shrinks.sort(key=lambda s: -s["vacated"])
    print(f"  {'vacated':>8}{'before':>7}{'after':>6}{'kind':>6}"
          f"{'idle':>8}{'margin':>8}   missed/refused")
    for s in shrinks[:10]:
        print(f"  {s['vacated']:>8}{s['before']:>7}{s['after']:>6}"
              f"{s['kind']:>6}{s['idle']:>8}{s['idle'] - RESERVATION:>+8}"
              f"   {s['missed']}/{s['overflow']}+{s['refused']}")

    big = max(shrinks, key=lambda s: s["vacated"])
    conc = [s for s in shrinks if s["kind"] in ("row", "col")]
    print(f"\nLARGEST shrink            : {big['vacated']} entries "
          f"({big['before']} -> {big['after']}), {big['kind']} frame, "
          f"idle {big['idle']}")
    if conc:
        w = min(conc, key=lambda s: s["idle"])
        print(f"WORST shrink ON a crossing: {w['vacated']} entries, "
              f"{w['kind']} frame, idle {w['idle']} "
              f"(margin {w['idle'] - RESERVATION:+})")
        print(f"                            {len(conc)} shrink frames "
              f"coincided with a crossing")
    else:
        print("no shrink coincided with a crossing in this route")
    print(f"\nmissed deadlines {b.u16('missed_count')}, "
          f"VRAM refusals {b.u8('str_overflow')}, "
          f"metasprites refused {b.u8('ent_refused')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
