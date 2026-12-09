#!/usr/bin/env python3
"""Expensive entity work made to coincide with streaming, and what it costs.

    python3 -I tools/measure_synchronized.py --state 9

Assignment 008-C.2 §13. The representative route puts a row crossing, three
rendered NPCs and some movement in the same frame often enough to measure, but
it does NOT put eight simultaneous movement decisions, or eight simultaneous
step completions, into a row-crossing frame -- the behaviour timers are phased
deliberately so that they do not. §13 allows a bounded instrumented fixture to
reach those, and requires the three kinds of evidence to be kept apart:

  REPRESENTATIVE   what the controller-reachable route actually produces.
                   Read-only. Citable as ordinary gameplay.
  SYNCHRONIZED     a route chosen so that expensive things coincide. Still
                   read-only, still ordinary gameplay, just rarer.
  INSTRUMENTED     a bound reached by WRITING entity RAM to force every slot
                   into the expensive case on a chosen frame. NOT gameplay,
                   and never to be cited as a frequency.

WHAT MAKES A FRAME EXPENSIVE, measured in 008-C.1 and unchanged by the cache:
a movement DECISION costs about 250 cycles -- `behaviour`, the cached class
read, `can_step` and `player_terrain_at` -- while ADVANCING a step in progress
costs 48. So the expensive synchronized case is eight entities deciding, not
eight entities moving.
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
from nesemu.nes import (BUTTON_DOWN, BUTTON_LEFT, BUTTON_RIGHT,  # noqa: E402
                        BUTTON_START, BUTTON_UP)

REPO = HERE.parent
RESERVATION = 4500

ROUTE = [(BUTTON_DOWN, 90), (BUTTON_UP, 90), (BUTTON_RIGHT, 90),
         (BUTTON_LEFT, 90), (BUTTON_DOWN, 50), (BUTTON_RIGHT, 50)]


class Sync(FB.FrameBudget):
    """Complete-frame accounting with the entity decision path instrumented."""

    def __init__(self, rom, sym):
        super().__init__(rom, sym)
        self.can_step = sym["can_step"]
        self.step_advance = sym["step_advance"]
        self.ms_begin = sym["ms_begin"]

    def reload_scene(self):
        """Put the player back at the map's spawn point.

        WHY EACH PASS NEEDS THIS. The passes below walk the player in one
        direction for 140 frames each, and they share one emulator. The first
        version did not reload, so by the third pass the player had walked
        south off the far end of its travel and the pass reported "NO
        CROSSING FRAME REACHED" -- not because the condition was
        unreachable, but because the camera had stopped moving. Cycling the
        map selection back to 4 runs `load_scene`, which respawns the player
        at map_init_mt_x/y and respawns every entity.
        """
        for _ in range(12):
            self.press(0x80)                    # A: next map
            if self.u8("demo_map") == 4:
                return True
        return self.u8("demo_map") == 4

    def poke(self, name, slot, value):
        self.nes.ram[(self.sym[name] & 0x07FF) + slot] = value

    def force(self, what, n):
        """Write entity RAM so that every active slot is in the expensive
        case. INSTRUMENTED: this is state injection and the caller must label
        it."""
        for i in range(n):
            if what == "decide":
                # `behaviour` decrements the timer and acts when it reaches
                # zero, so 1 makes this the deciding frame for every slot.
                self.poke("ent_timer", i, 1)
                self.poke("ent_step", i, 0)
            elif what == "complete":
                # One frame left in the step: every slot completes together.
                self.poke("ent_step", i, 1)
                self.poke("ent_timer", i, 64)
            elif what == "midstep":
                self.poke("ent_step", i, 8)
                self.poke("ent_timer", i, 64)

    def measure(self, step_limit=400000):
        """One frame, with the entity decision path counted inside it."""
        cpu = self.nes.cpu
        for _ in range(step_limit):
            if cpu.pc == self.nmi:
                break
            self.nes.step_instruction()
        else:
            return None

        buckets = collections.Counter()
        reached_wait = False
        missed0 = self.u16("missed_count")
        start = cpu.cycles
        stack = [("<main loop>", 0xFF)]
        first = True
        complete = False
        attempts = accepted = refused = advances = 0

        for _ in range(step_limit):
            pc = cpu.pc
            if pc == self.nmi and not first:
                complete = True
                break
            first = False
            if pc == self.wait:
                reached_wait = True
            if pc == self.step_advance:
                advances += 1
            if pc == self.can_step:
                attempts += 1
                sp0 = cpu.sp
                before = cpu.cycles
                while True:
                    self.nes.step_instruction()
                    if cpu.sp >= sp0 + 2:
                        break
                buckets[stack[-1][0]] += cpu.cycles - before
                if cpu.p & 0x01:
                    refused += 1
                else:
                    accepted += 1
                continue
            if pc in self.entries:
                name = self.entries[pc]
                if name != stack[-1][0]:
                    stack.append((name, cpu.sp))
            before = cpu.cycles
            self.nes.step_instruction()
            buckets[stack[-1][0]] += cpu.cycles - before
            while len(stack) > 1 and cpu.sp >= stack[-1][1] + 2:
                stack.pop()

        buckets["total"] = cpu.cycles - start
        buckets["reached_wait"] = reached_wait
        buckets["missed_delta"] = self.u16("missed_count") - missed0
        buckets["complete"] = complete
        buckets["attempts"] = attempts
        buckets["accepted"] = accepted
        buckets["refused"] = refused
        buckets["advances"] = advances
        return buckets


def classify(b, before, after, oam_before, oam_after, moving, rendered):
    r0, c0 = before
    r1, c1 = after
    return {
        "idle": FB.reclaimable(b.get("wait_frame", 0)),
        "kind": "row" if r1 != r0 else ("col" if c1 != c0 else "-"),
        "attempts": b["attempts"],
        "accepted": b["accepted"],
        "refused": b["refused"],
        "advances": b["advances"],
        "moving": moving,
        "rendered": rendered,
        "oam_delta": oam_after - oam_before,
    }


def report(label, rows, want_rendered):
    if not rows:
        print(f"  {label:<52} NO SAMPLE")
        return None
    w = min(rows, key=lambda r: r["idle"])
    print(f"  {label:<52}{w['idle']:>7}  "
          f"(margin {w['idle'] - RESERVATION:+6}, {len(rows):>4} frames)")
    return w


def main():
    ap = argparse.ArgumentParser()
    b = REPO / "build"
    ap.add_argument("--rom", default=str(b / "jrpg-engine-demo.nes"))
    ap.add_argument("--map", default=str(b / "jrpg-engine-demo.map"))
    ap.add_argument("--dbg", default=str(b / "jrpg-engine-demo.dbg"))
    ap.add_argument("--state", type=int, default=9)
    ap.add_argument("--rendered", type=int, default=3)
    ap.add_argument("--json", default="")
    args = ap.parse_args()

    sym = maplib.symbols(pathlib.Path(args.map), pathlib.Path(args.dbg))
    s = Sync(pathlib.Path(args.rom), sym)
    if not s.select_large_map():
        print("!! could not select the large map", file=sys.stderr)
        return 1
    if not s.set_state(args.state):
        print(f"!! could not reach state {args.state}", file=sys.stderr)
        return 1
    s.press(BUTTON_START)
    active = s.u8("ent_count")
    print(f"state {args.state}: {active} active, "
          f"{s.u8('ent_visible')} visible, {s.u8('ent_drawn')} rendered\n")

    # ================= REPRESENTATIVE, read-only =========================
    print("=" * 78)
    print("REPRESENTATIVE -- the controller-reachable route, nothing written")
    print("=" * 78)
    rows = []
    overruns = incomplete = 0
    for button, count in ROUTE:
        s.nes.set_buttons(0, button)
        for _ in range(count):
            before = (s.u16("str_rows"), s.u16("str_cols"))
            oam_before = s.u8("ms_prev")
            f = s.measure()
            if f is None or not f.get("complete"):
                incomplete += 1
                continue
            if not f["reached_wait"] or f["missed_delta"]:
                overruns += 1
                continue
            rows.append(classify(
                f, before, (s.u16("str_rows"), s.u16("str_cols")),
                oam_before, s.u8("ms_prev"),
                sum(1 for i in range(s.u8("ent_count"))
                    if s.u8("ent_step", i)),
                s.u8("ent_drawn")))
        s.nes.set_buttons(0, 0)
        s.nes.run_frames(2)

    print(f"valid frames {len(rows)}, overruns {overruns}, "
          f"incomplete {incomplete}\n")

    print("frequency of each expensive co-occurrence, over the route:")
    freq = collections.Counter()
    for r in rows:
        if r["attempts"]:
            freq[f"{r['attempts']} movement decisions"] += 1
        if r["accepted"] > 1:
            freq[f"{r['accepted']} accepted in one frame"] += 1
        if r["refused"] > 1:
            freq[f"{r['refused']} refused in one frame"] += 1
        if r["oam_delta"] < 0:
            freq["OAM occupancy fell (clipping or shrink)"] += 1
        if r["kind"] != "-" and r["attempts"]:
            freq[f"a {r['kind']} crossing WITH a movement decision"] += 1
    for k, v in sorted(freq.items(), key=lambda kv: -kv[1]):
        print(f"   {k:<48}{v:>5} frames")
    if not freq:
        print("   (none -- the route produced no co-occurrence at all)")

    print(f"\nworst reclaimable idle, by condition:")
    want = args.rendered
    report("any valid frame", rows, want)
    report(f"ROW crossing + {want} rendered", [
        r for r in rows if r["kind"] == "row" and r["rendered"] == want], want)
    report(f"COLUMN crossing + {want} rendered", [
        r for r in rows if r["kind"] == "col" and r["rendered"] == want], want)
    report("a movement decision in the frame", [
        r for r in rows if r["attempts"]], want)
    report("a movement decision AND a row crossing", [
        r for r in rows if r["attempts"] and r["kind"] == "row"], want)
    report("a movement decision AND a column crossing", [
        r for r in rows if r["attempts"] and r["kind"] == "col"], want)
    report("a step ADVANCING (mid-step) in the frame", [
        r for r in rows if r["advances"]], want)
    report("a step advancing AND a row crossing", [
        r for r in rows if r["advances"] and r["kind"] == "row"], want)
    report("a refused decision in the frame", [
        r for r in rows if r["refused"]], want)
    report("OAM occupancy fell in the frame", [
        r for r in rows if r["oam_delta"] < 0], want)
    violations = [r for r in rows if r["idle"] < RESERVATION]
    print(f"\nreservation violations: {len(violations)} of {len(rows)}")

    # ================= INSTRUMENTED BOUNDS ================================
    print()
    print("=" * 78)
    print("INSTRUMENTED BOUNDS -- entity RAM is WRITTEN to force every slot")
    print("into the expensive case. NOT a gameplay measurement, and no")
    print("frequency may be inferred from it.")
    print("=" * 78)

    bounds = {}
    for what, label in (("decide", f"all {active} entities DECIDE"),
                        ("complete", f"all {active} entities COMPLETE a step"),
                        ("midstep", f"all {active} entities MID-STEP")):
        for axis, button in (("row", BUTTON_DOWN), ("col", BUTTON_RIGHT)):
            if not s.reload_scene():
                print("!! could not reload the scene", file=sys.stderr)
                return 1
            if not s.set_state(args.state):
                print(f"!! lost state {args.state}", file=sys.stderr)
                return 1
            s.press(BUTTON_START)
            s.nes.set_buttons(0, button)
            s.nes.run_frames(8)
            worst = None
            seen = 0
            for _ in range(140):
                before = (s.u16("str_rows"), s.u16("str_cols"))
                s.force(what, active)
                f = s.measure()
                if f is None or not f.get("complete"):
                    continue
                after = (s.u16("str_rows"), s.u16("str_cols"))
                kind = ("row" if after[0] != before[0]
                        else ("col" if after[1] != before[1] else "-"))
                if kind != axis:
                    continue
                seen += 1
                if not f["reached_wait"] or f["missed_delta"]:
                    worst = {"idle": 0, "overrun": True,
                             "attempts": f["attempts"],
                             "advances": f["advances"]}
                    break
                rec = {"idle": FB.reclaimable(f.get("wait_frame", 0)),
                       "overrun": False, "attempts": f["attempts"],
                       "accepted": f["accepted"], "refused": f["refused"],
                       "advances": f["advances"]}
                if worst is None or rec["idle"] < worst["idle"]:
                    worst = rec
            s.nes.set_buttons(0, 0)
            key = f"{what}/{axis}"
            bounds[key] = worst
            if worst is None:
                print(f"  {label:<40} {axis:<4} NO CROSSING FRAME REACHED")
            elif worst["overrun"]:
                print(f"  {label:<40} {axis:<4} OVERRUN "
                      f"({worst['attempts']} decisions, "
                      f"{worst['advances']} advances, {seen} frames)")
            else:
                print(f"  {label:<40} {axis:<4} idle {worst['idle']:>6}  "
                      f"margin {worst['idle'] - RESERVATION:+6}  "
                      f"({worst['attempts']} decisions, "
                      f"{worst['advances']} advances, {seen} frames)")

    shortfalls = [k for k, v in bounds.items()
                  if v and (v["overrun"] or v["idle"] < RESERVATION)]
    print(f"\ninstrumented bounds below the {RESERVATION}-cycle reservation: "
          f"{shortfalls if shortfalls else 'none'}")
    print("These are upper bounds on cost, not reachable workloads. A "
          "shortfall here\nis a statement about the engine's worst case, not "
          "about the recommended one.")

    if args.json:
        pathlib.Path(args.json).write_text(json.dumps(
            {"representative": rows, "bounds": bounds}, indent=1))
        print(f"\nwritten to {args.json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
