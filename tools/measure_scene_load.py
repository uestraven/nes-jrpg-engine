#!/usr/bin/env python3
"""What a scene load costs, and how much of it the player actually sees.

    python3 -I tools/measure_scene_load.py

Assignment 009 §6 wants the existing scene-load duration as the baseline, and
the presentation amendment §1 wants two things measured SEPARATELY that are
easy to conflate:

  HARDWARE-REQUIRED LOADING TIME -- the cycles `load_scene` spends filling
  two nametables, both attribute tables, the palettes and the entity table.
  This is work; it cannot be removed, only moved.

  THE VISIBLE BLANK INTERVAL -- how many frames the PPU actually spends with
  rendering disabled, which is what the player sees as a black screen. It is
  NOT the same number: `load_scene` runs with rendering off, so its cycles
  and the blank frames measure the same wall-clock from two different ends,
  and a presentation candidate that adds deliberate black frames changes the
  second without touching the first.

Reported per map, because a 64x60 map and a 16x15 one do not cost the same.

READ-ONLY. Nothing is written to emulated memory; the map selection is driven
through the controller exactly as a player would.
"""
import argparse
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import maplib  # noqa: E402
from nesemu.nes import BUTTON_A, NES  # noqa: E402

REPO = HERE.parent
NOMINAL_FRAME = 29781

# PPUMASK bits 3 and 4 are background and sprite enable. Rendering is OFF --
# and the screen is therefore blank -- when neither is set. The project's own
# ppu_render_off/ppu_render_on pair is what moves them; this reads the value
# the ROM last wrote rather than inferring anything about the PPU internals.
PPUMASK_BG_ON = 0x08
PPUMASK_SPR_ON = 0x10
RENDER_BITS = PPUMASK_BG_ON | PPUMASK_SPR_ON


class Probe:
    def __init__(self, rom, sym):
        self.sym = sym
        self.nes = NES(str(rom))
        self.nes.reset()
        self.nes.run_frames(10)

    def u8(self, name, offset=0):
        return self.nes.ram[(self.sym[name] & 0x07FF) + offset]

    def u16(self, name):
        b = self.sym[name] & 0x07FF
        return self.nes.ram[b] | (self.nes.ram[b + 1] << 8)

    def rendering(self):
        """True while the ROM's PPUMASK shadow has either layer enabled."""
        return bool(self.u8("ppu_mask") & RENDER_BITS)

    def measure_load(self, limit=4_000_000):
        """Drive one map change and time it. -> dict.

        Pressing A cycles the map, which calls `load_scene`. Everything below
        is observed by stepping instructions and watching the program counter
        and the ROM's own PPUMASK shadow -- no injected state.
        """
        cpu = self.nes.cpu
        load = self.sym["load_scene"]
        nmi = self.sym["nmi_handler"]

        # Hold A until the ROM has observed it, the way Session.press does.
        self.nes.set_buttons(0, maplib.world_map_select_mask())

        entered = None
        start_cycles = None
        frames_before = 0
        blank_frames = 0
        was_rendering = self.rendering()
        render_off_at = None
        render_on_at = None
        load_cycles = None
        nmi_during_blank = 0
        queue_flushes_during_blank = 0
        flush = self.sym.get("queue_flush")
        released = False

        for _ in range(limit):
            pc = cpu.pc
            if pc == load and entered is None:
                entered = True
                start_cycles = cpu.cycles
                # RESET THE TRANSITION STATE AT ENTRY. The first version did
                # not, so a render-off/on pair that happened BEFORE
                # `load_scene` was entered satisfied the termination
                # condition on the very iteration that entered it, and the
                # tool reported a two-cycle scene load.
                render_off_at = render_on_at = None
                blank_frames = 0
                nmi_during_blank = 0
                queue_flushes_during_blank = 0
            now_rendering = self.rendering()
            if was_rendering and not now_rendering:
                render_off_at = cpu.cycles
            if (not was_rendering) and now_rendering:
                render_on_at = cpu.cycles
            was_rendering = now_rendering
            if pc == nmi:
                if not now_rendering:
                    blank_frames += 1
                    nmi_during_blank += 1
                if entered is None:
                    frames_before += 1
            if flush is not None and pc == flush and not now_rendering:
                queue_flushes_during_blank += 1

            self.nes.step_instruction()

            # `load_scene` ends when the stack unwinds past its entry; simpler
            # and more robust: it ends when rendering is re-enabled, which is
            # its last action.
            # Both transitions must have happened, in order, since entry.
            if (entered and load_cycles is None
                    and render_off_at is not None
                    and render_on_at is not None):
                load_cycles = cpu.cycles - start_cycles
                # Let the ROM observe the release so the next press works.
                self.nes.set_buttons(0, 0)
                released = True
                # Run on a little to count control-resumption frames.
                for _ in range(4):
                    self.nes.run_frames(1)
                break

        if not released:
            self.nes.set_buttons(0, 0)
        if load_cycles is None:
            return None
        blank_cycles = ((render_on_at - render_off_at)
                        if (render_off_at is not None
                            and render_on_at is not None) else None)
        return {
            "load_cycles": load_cycles,
            "blank_cycles": blank_cycles,
            "blank_frames_equivalent": (blank_cycles / NOMINAL_FRAME
                                        if blank_cycles else None),
            "nmi_during_blank": nmi_during_blank,
            "queue_flushes_during_blank": queue_flushes_during_blank,
        }


def main():
    ap = argparse.ArgumentParser()
    b = REPO / "build"
    ap.add_argument("--rom", default=str(b / "jrpg-engine-demo.nes"))
    ap.add_argument("--map", default=str(b / "jrpg-engine-demo.map"))
    ap.add_argument("--dbg", default=str(b / "jrpg-engine-demo.dbg"))
    ap.add_argument("--json", default="")
    args = ap.parse_args()

    sym = maplib.symbols(pathlib.Path(args.map), pathlib.Path(args.dbg))
    for need in ("load_scene", "ppu_mask", "demo_map", "nmi_handler"):
        if need not in sym:
            print(f"!! {need} is not in the symbol table", file=sys.stderr)
            return 1

    p = Probe(pathlib.Path(args.rom), sym)
    print("SCENE LOAD BASELINE -- Assignment 009 §6 and the presentation "
          "amendment §1")
    print(f"nominal frame {NOMINAL_FRAME:,} cycles\n")
    print("  TWO DIFFERENT NUMBERS, measured separately:")
    print("    load cycles   -- the work: nametables, attributes, palettes,")
    print("                     entities. Cannot be removed, only moved.")
    print("    blank cycles  -- what the PLAYER SEES as a black screen, from")
    print("                     the ROM's own PPUMASK shadow going dark to it")
    print("                     coming back.\n")

    print(f"  {'map':>4} {'load cycles':>13} {'blank cycles':>13} "
          f"{'blank frames':>13} {'NMIs':>6} {'flushes':>8}")
    rows = []
    for _ in range(6):
        before = p.u8("demo_map")
        rec = p.measure_load()
        if rec is None:
            print("  !! a scene load could not be measured")
            break
        after = p.u8("demo_map")
        rec["from_map"], rec["to_map"] = before, after
        rows.append(rec)
        bf = rec["blank_frames_equivalent"]
        print(f"  {before:>2}->{after:<2} {rec['load_cycles']:>13,} "
              f"{(rec['blank_cycles'] or 0):>13,} "
              f"{(f'{bf:.2f}' if bf else '-'):>13} "
              f"{rec['nmi_during_blank']:>6} "
              f"{rec['queue_flushes_during_blank']:>8}")

    if not rows:
        return 1
    worst = max(rows, key=lambda r: r["load_cycles"])
    print(f"\n  worst scene load            {worst['load_cycles']:>10,} "
          f"cycles  (map {worst['from_map']} -> {worst['to_map']})")
    print(f"  worst visible blank         "
          f"{(worst['blank_cycles'] or 0):>10,} cycles  "
          f"= {(worst['blank_cycles'] or 0) / NOMINAL_FRAME:.2f} frames")
    print(f"  NMIs serviced while blank   "
          f"{worst['nmi_during_blank']:>10}")
    print()
    print("  WHAT THIS MEANS FOR THE PRESENTATION CANDIDATES.")
    print("  The blank interval above is HARDWARE-REQUIRED: it is the scene")
    print("  load itself. Any fade adds frames on top of it, and those are")
    print("  DELIBERATE PRESENTATION TIME. The two must be reported")
    print("  separately -- amendment §1 -- because reducing the first is an")
    print("  optimization and reducing the second is an artistic choice.")

    if args.json:
        pathlib.Path(args.json).write_text(json.dumps(rows, indent=1))
        print(f"\nwritten to {args.json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
