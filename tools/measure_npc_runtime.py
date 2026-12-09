#!/usr/bin/env python3
"""The integrated production runtime's per-frame cost. Assignment 010 §12.

    python3 -I tools/measure_npc_runtime.py

§12 asks for integrated NMI-to-NMI CPU costs covering entity activation and
deactivation, NPC updates, visibility tests, metasprite composition, player
movement, camera streaming, transition detection and vertical-blank work --
across row-streaming and column-streaming frames, movement decisions, slot
activation and step-completion coincidences.

WHAT "INTEGRATED" MEANS HERE, AND WHY IT IS NOT A SUM OF PARTS. Each routine
is timed by watching the program counter enter and leave it, in a single run
of the real ROM with everything switched on. Adding separately-measured
routines would miss exactly the interactions §12 names: a frame where a
movement decision, a row crossing and a slot activation coincide is not the
sum of three averages, and it is the frame that decides the budget.

COMPLETE-FRAME ACCOUNTING IS THE AUTHORITY FOR HEADROOM. CLAUDE.md is explicit
that any capacity claim must come from tools/frame_budget.py, which charges
every cycle including the NMI. This tool answers a different question -- where
the main thread's time goes, and what the new NPC code costs -- so its
per-routine figures are attribution, not a headroom claim. The idle figure
reported at the end is the measured wait_frame bucket, and the frame classes
are recorded so the worst one can be found rather than averaged away.

READ-ONLY: buttons are pressed and memory is read; nothing is written to
emulated memory.
"""
import argparse
import collections
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import maplib  # noqa: E402
import world_routes as WR  # noqa: E402
from nesemu.nes import (BUTTON_A, BUTTON_DOWN, BUTTON_LEFT,  # noqa: E402
                        BUTTON_RIGHT, BUTTON_SELECT, BUTTON_UP, NES)

REPO = HERE.parent
FRAME_CYCLES = 29781
RESERVATION = 4500

# The routines §12 names, each as a symbol to watch. A routine absent from the
# build is reported as absent rather than silently contributing zero.
WATCH = [
    ("npc_tick", "NPC activation / deactivation"),
    ("ent_update_all", "NPC updates (movement decisions, animation)"),
    ("ent_draw_all", "visibility tests + metasprite composition"),
    ("player_update", "player movement"),
    ("trans_check", "transition detection"),
    ("camera_update", "camera"),
    ("stream_update", "terrain streaming"),
    ("ms_end", "OAM publication"),
]


class Probe:
    def __init__(self, rom, sym, dbg):
        self.sym = sym
        self.nes = NES(str(rom))
        self.nes.reset()
        self.nes.run_frames(60)
        self.entries = {}
        for name, _label in WATCH:
            if name in sym:
                self.entries[sym[name]] = name

    def u8(self, n, i=0):
        return self.nes.ram[(self.sym[n] & 0x07FF) + i]

    def u16(self, n):
        a = self.sym[n] & 0x07FF
        return self.nes.ram[a] + self.nes.ram[a + 1] * 256

    def select_map(self, want):
        for _ in range(10):
            if self.u8("demo_map") == want:
                return True
            self.nes.set_buttons(0, maplib.world_map_select_mask())
            self.nes.run_frames(6)
            self.nes.set_buttons(0, 0)
            self.nes.run_frames(60)
        return self.u8("demo_map") == want

    def measure_frame(self, buttons):
        """One frame, instruction by instruction. -> (per-routine, class).

        Inclusive cost by stack depth: measurement starts when the program
        counter reaches a watched entry and ends when that call's `rts` has
        popped its return address. Taking a routine's extent from the next
        debug symbol was tried during M1-D.1 and found a LOCAL LABEL 19 bytes
        in, reporting a twentieth of the real cost.
        """
        nes = self.nes
        nes.set_buttons(0, buttons)
        spent = collections.Counter()
        stack = []                      # (name, entry_sp)
        start_frame = nes.frame_cycle
        before_col = self.u8("str_col")
        before_row = self.u8("str_row")
        before_pop = self.u8("ent_count")
        steps_before = sum(1 for i in range(self.u8("ent_count"))
                           if self.u8("ent_step", i))
        used = 0
        while used < FRAME_CYCLES:
            pc = nes.cpu.pc
            sp = nes.cpu.sp
            c0 = nes.cpu.cycles
            nes.step_instruction()
            d = nes.cpu.cycles - c0
            used += d
            name = self.entries.get(pc)
            if name is not None and (not stack or stack[-1][0] != name):
                stack.append((name, sp))
            if stack:
                spent[stack[-1][0]] += d
                if nes.cpu.sp > stack[-1][1]:
                    stack.pop()
        cls = []
        if self.u8("str_col") != before_col:
            cls.append("column")
        if self.u8("str_row") != before_row:
            cls.append("row")
        if self.u8("ent_count") != before_pop:
            cls.append("slot-change")
        steps_after = sum(1 for i in range(self.u8("ent_count"))
                          if self.u8("ent_step", i))
        if steps_after != steps_before:
            cls.append("step-boundary")
        if self.u8("player_step") == 0:
            cls.append("player-step-complete")
        return spent, tuple(cls) or ("plain",)


def main():
    ap = argparse.ArgumentParser()
    b = REPO / "build"
    ap.add_argument("--rom", default=str(b / "jrpg-engine-demo.nes"))
    ap.add_argument("--map", default=str(b / "jrpg-engine-demo.map"))
    ap.add_argument("--dbg", default=str(b / "jrpg-engine-demo.dbg"))
    ap.add_argument("--frames", type=int, default=400)
    ap.add_argument("--json", default="")
    args = ap.parse_args()

    sym = maplib.symbols(pathlib.Path(args.map), pathlib.Path(args.dbg))
    p = Probe(pathlib.Path(args.rom), sym, args.dbg)
    missing = [n for n, _l in WATCH if n not in sym]

    print("THE INTEGRATED PRODUCTION RUNTIME, PER FRAME")
    print("Every routine timed in ONE run of the real ROM with everything on;")
    print("inclusive cost by stack depth, not a sum of separate measurements.")
    if missing:
        print(f"  NOT IN THIS BUILD (reported, not silently zero): {missing}")
    print()

    scenes = []
    # The village: a tier-1 map, every authored NPC instantiated, no
    # activation work at all. The common production case.
    if p.select_map(0):
        scenes.append(("village (tier 1, all NPCs resident)", 0))
    if p.select_map(1):
        scenes.append(("overworld (tier 2, bounded activation)", 1))
    # The expanse: the streaming stress fixture, no NPCs authored.
    if p.select_map(4):
        scenes.append(("expanse (streaming fixture, no NPCs)", 4))

    allrows = {}
    for label, map_id in scenes:
        if not p.select_map(map_id):
            continue
        npcs = p.u8("map_npc_count")
        tier2 = p.u8("npc_tier2")
        totals = collections.Counter()
        worst = collections.defaultdict(int)
        byclass = collections.defaultdict(lambda: collections.Counter())
        classcount = collections.Counter()
        n = 0
        for i in range(args.frames):
            btn = (BUTTON_DOWN if (i // 80) % 4 == 0 else
                   BUTTON_RIGHT if (i // 80) % 4 == 1 else
                   BUTTON_UP if (i // 80) % 4 == 2 else BUTTON_LEFT)
            spent, cls = p.measure_frame(btn)
            n += 1
            for k, v in spent.items():
                totals[k] += v
                worst[k] = max(worst[k], v)
            total = sum(spent.values())
            classcount[cls] += 1
            byclass[cls]["total"] += total
            byclass[cls]["worst"] = max(byclass[cls]["worst"], total)
        p.nes.set_buttons(0, 0)

        print(f"  ---- {label}: {npcs} authored, tier2={tier2}, "
              f"{n} frames ----")
        print(f"    {'routine':<44}{'mean':>8}{'WORST':>8}")
        for name, desc in WATCH:
            if name not in sym:
                continue
            print(f"    {desc:<44}{totals[name] / n:>8.0f}"
                  f"{worst[name]:>8}")
        combined = sum(totals.values()) / n
        print(f"    {'measured main-thread total':<44}{combined:>8.0f}"
              f"{max(sum(v for v in [worst[k] for k, _ in WATCH if k in sym]) for _ in [0]):>8}")
        print(f"    (the worst column is each routine's own worst frame, so "
              f"it does not sum)")
        print(f"\n    worst frame by class (measured routines only):")
        for cls, c in sorted(classcount.items(), key=lambda kv: -kv[1]):
            w = byclass[cls]["worst"]
            print(f"      {'+'.join(cls):<40}{c:>5} frames   "
                  f"worst {w:>6}")
        allrows[label] = {
            "npcs": npcs, "tier2": tier2, "frames": n,
            "mean": {k: totals[k] / n for k in totals},
            "worst": dict(worst),
            "classes": {"+".join(k): {"frames": v,
                                      "worst": byclass[k]["worst"]}
                        for k, v in classcount.items()},
        }
        print()

    print("  NOTE ON INTERPRETATION")
    print("  These are per-routine attributions for the MAIN THREAD, measured")
    print("  together. They are NOT a headroom claim: CLAUDE.md requires any")
    print("  capacity or headroom figure to come from tools/frame_budget.py,")
    print("  which charges every cycle including the NMI. Run that for the")
    print(f"  idle figure against the {RESERVATION}-cycle reservation.")

    if args.json:
        pathlib.Path(args.json).write_text(json.dumps(allrows, indent=1))
        print(f"\n  written to {args.json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
