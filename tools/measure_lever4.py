#!/usr/bin/env python3
"""What a behaviour-definition cache would recover, measured on the frame that
binds -- in the SAME interval as the capacity figure it would be applied to.

    python3 -I tools/measure_lever4.py --state 9

WHY THIS TOOL EXISTS. Assignment 008-C.1's reprioritization response §6
forbids pairing the largest lookup cost seen anywhere with the smallest idle
figure seen anywhere: two independent maxima from two different frames do not
describe a frame. So this measures, for every frame of the route and in that
frame's own interval:

  * the reclaimable idle, by the same complete-frame accounting
    `frame_budget.py` uses -- every cycle charged, nothing subtracted from a
    nominal constant;
  * the total cycles spent inside `def_byte_beh`, the routine a cache would
    replace, and the number of calls;
  * which caller each call came from, by reading the return address off the
    stack at entry;
  * the crossing kind and the rendered count, so the binding class -- a row
    crossing with exactly three NPCs rendered -- can be isolated.

NOTHING IS CACHED AND NOTHING IS PATCHED. The replacement cost is left to the
report to calculate from the instruction that would replace the call; this
tool measures only what is there now. A projection assembled from a measured
gross and a calculated replacement is labelled as a projection.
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

# Short legs in both axes, so the NPCs stay in view while boundaries are
# crossed. §16 forbids qualifying a workload on a route where the NPCs drift
# out of the viewport.
ROUTE = [(BUTTON_DOWN, 70), (BUTTON_UP, 70), (BUTTON_RIGHT, 70),
         (BUTTON_LEFT, 70)]

# The instruction that would replace a call, for the report's arithmetic. Not
# used to adjust any measured figure here.
LDA_ABS_X_CYCLES = 4


class Lever4(FB.FrameBudget):
    """A complete-frame measurement with one extra routine instrumented."""

    def __init__(self, rom, sym):
        super().__init__(rom, sym)
        self.target = sym["def_byte_beh"]
        self.callers = {}
        for name in ("behaviour", "anim_advance", "ent_update_all",
                     "ent_draw_all"):
            if name in sym:
                self.callers[name] = sym[name]

    def _caller_of(self, cpu):
        """The return address of the call now being entered.

        At `jsr`-entry the stack holds the return address minus one, low byte
        first at $0100 + sp + 1. Read, not inferred: the two callers sit in
        the same routine tree and a stack-depth heuristic could not tell them
        apart.
        """
        sp = cpu.sp
        lo = self.nes.ram[0x0100 + ((sp + 1) & 0xFF)]
        hi = self.nes.ram[0x0100 + ((sp + 2) & 0xFF)]
        return ((hi << 8) | lo) + 1

    def measure_frame_with_target(self, step_limit=400000):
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

        target_cycles = 0
        target_calls = 0
        target_by_caller = collections.Counter()
        in_target = None        # (sp_at_entry, cycles_at_entry, return_addr)

        for _ in range(step_limit):
            pc = cpu.pc
            if pc == self.nmi and not first:
                complete = True
                break
            first = False
            if pc == self.wait:
                reached_wait = True
            if pc == self.target and in_target is None:
                in_target = (cpu.sp, cpu.cycles, self._caller_of(cpu))
                target_calls += 1
            if pc in self.entries:
                name = self.entries[pc]
                if name != stack[-1][0]:
                    stack.append((name, cpu.sp))
            before = cpu.cycles
            self.nes.step_instruction()
            buckets[stack[-1][0]] += cpu.cycles - before
            if in_target is not None and cpu.sp > in_target[0]:
                spent = cpu.cycles - in_target[1]
                target_cycles += spent
                target_by_caller[in_target[2]] += spent
                in_target = None
            while len(stack) > 1 and cpu.sp >= stack[-1][1] + 2:
                stack.pop()

        buckets["total"] = cpu.cycles - start
        buckets["reached_wait"] = reached_wait
        buckets["missed_delta"] = self.u16("missed_count") - missed0
        buckets["complete"] = complete
        # A call still in flight when the frame boundary arrived is DISCARDED,
        # not truncated: charging a partial call would understate the cost of
        # the very thing being measured.
        buckets["target_cycles"] = target_cycles
        buckets["target_calls"] = target_calls - (1 if in_target else 0)
        buckets["target_inflight"] = 1 if in_target else 0
        buckets["target_by_caller"] = dict(target_by_caller)
        return buckets


def name_for(addr, callers):
    """The nearest preceding instrumented routine, for a return address."""
    best, best_addr = None, -1
    for name, at in callers.items():
        if at <= addr and at > best_addr:
            best, best_addr = name, at
    return f"{best}+{addr - best_addr}" if best else f"${addr:04X}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rom", default=str(REPO / "build" / "jrpg-engine-demo.nes"))
    ap.add_argument("--map", default=str(REPO / "build" / "jrpg-engine-demo.map"))
    ap.add_argument("--dbg", default=str(REPO / "build" / "jrpg-engine-demo.dbg"))
    ap.add_argument("--state", type=int, default=9)
    ap.add_argument("--rendered", type=int, default=3)
    ap.add_argument("--json", default="")
    args = ap.parse_args()

    sym = maplib.symbols(pathlib.Path(args.map), pathlib.Path(args.dbg))
    for need in ("def_byte_beh", "behaviour", "anim_advance"):
        if need not in sym:
            print(f"!! {need} is not in the symbol table", file=sys.stderr)
            return 1

    b = Lever4(pathlib.Path(args.rom), sym)
    if not b.select_large_map():
        print("!! could not select the large map", file=sys.stderr)
        return 1
    if not b.set_state(args.state):
        print(f"!! could not reach state {args.state}", file=sys.stderr)
        return 1
    b.press(BUTTON_START)

    print(f"state {args.state}: active {b.u8('ent_count')}, "
          f"visible {b.u8('ent_visible')}, rendered {b.u8('ent_drawn')}")
    print(f"route {sum(n for _x, n in ROUTE)} frames, every one measured "
          f"instruction-level\n")

    rows = []
    overruns = incomplete = inflight = 0
    callers = collections.Counter()

    for button, count in ROUTE:
        b.nes.set_buttons(0, button)
        for _ in range(count):
            before_rows, before_cols = b.u16("str_rows"), b.u16("str_cols")
            f = b.measure_frame_with_target()
            if f is None or not f.get("complete"):
                incomplete += 1
                continue
            if not f["reached_wait"] or f["missed_delta"]:
                overruns += 1
                continue
            inflight += f["target_inflight"]
            r, c = b.u16("str_rows"), b.u16("str_cols")
            kind = ("row" if r != before_rows
                    else ("col" if c != before_cols else "-"))
            for addr, cycles in f["target_by_caller"].items():
                callers[name_for(addr, b.callers)] += cycles
            rows.append({
                "idle": FB.reclaimable(f.get("wait_frame", 0)),
                "kind": kind,
                "active": b.u8("ent_count"),
                "rendered": b.u8("ent_drawn"),
                "moving": sum(1 for i in range(b.u8("ent_count"))
                              if b.u8("ent_step", i)),
                "lookup": f["target_cycles"],
                "calls": f["target_calls"],
                "update_all": f.get("ent_update_all", 0),
            })
        b.nes.set_buttons(0, 0)
        b.nes.run_frames(2)

    if not rows:
        print("!! no valid frame samples", file=sys.stderr)
        return 1

    print(f"valid frames {len(rows)}   overruns {overruns}   "
          f"incomplete {incomplete}   calls discarded in flight {inflight}")
    if overruns or incomplete:
        print("   !! NOT DEADLINE-CLEAN -- the figures below describe only "
              "the frames that survived")

    want = args.rendered
    binding = [r for r in rows
               if r["kind"] == "row" and r["rendered"] == want]
    print(f"\ncaller attribution over the whole route (cycles inside "
          f"def_byte_beh):")
    for name, cycles in callers.most_common():
        print(f"   {name:<28}{cycles:>8}")

    def band(label, xs):
        if not xs:
            print(f"   {label:<42} NO SAMPLE")
            return
        print(f"   {label:<42}"
              f"idle {min(r['idle'] for r in xs):>6}-"
              f"{max(r['idle'] for r in xs):<6} "
              f"lookup {min(r['lookup'] for r in xs):>5}-"
              f"{max(r['lookup'] for r in xs):<5} "
              f"calls {min(r['calls'] for r in xs)}-"
              f"{max(r['calls'] for r in xs)}  "
              f"({len(xs)} frames)")

    print(f"\nbands, each frame's idle and lookup from the SAME interval:")
    band("any valid frame", rows)
    band(f"exactly {want} rendered", [r for r in rows
                                      if r["rendered"] == want])
    band(f"ROW crossing + exactly {want} rendered", binding)

    if not binding:
        print("\n!! no binding frame in this route", file=sys.stderr)
        return 1

    worst = min(binding, key=lambda r: r["idle"])
    replacement = worst["calls"] * LDA_ABS_X_CYCLES
    net = worst["lookup"] - replacement
    print(f"\nTHE BINDING FRAME (row crossing, {want} rendered, least idle):")
    print(f"   reclaimable idle                 {worst['idle']:>7}   MEASURED")
    print(f"   ent_update_all                   {worst['update_all']:>7}   MEASURED")
    print(f"   def_byte_beh, {worst['calls']} calls"
          f"{'':<13}{worst['lookup']:>7}   MEASURED")
    print(f"   replacement, {worst['calls']} x lda abs,x"
          f"{'':<8}{replacement:>7}   CALCULATED")
    print(f"   projected net recovery           {net:>7}   PROJECTION")
    print(f"   projected idle                   "
          f"{worst['idle'] + net:>7}   PROJECTION")
    print(f"   reservation                      {RESERVATION:>7}")
    print(f"   projected margin                 "
          f"{worst['idle'] + net - RESERVATION:>+7}   PROJECTION")
    print(f"\nThe replacement figure is CALCULATED from the instruction that "
          f"would\nreplace the call. Nothing here is a measurement of a "
          f"cache, because no\ncache exists. The jsr/rts pair would also go, "
          f"so the real recovery is\nlikely slightly larger -- not claimed.")

    if args.json:
        pathlib.Path(args.json).write_text(json.dumps(
            {"rows": rows, "callers": dict(callers)}, indent=1))
        print(f"\nper-frame records written to {args.json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
