#!/usr/bin/env python3
"""Benchmark the entity table at each population, under each movement condition.

Produces the comparative table Assignment 008 section 13 asks for. Run with:

    python3 -I tools/benchmark_entities.py

WHAT IS MEASURED, and against what. Every cycle figure is CPU cycles counted by
the verification emulator, reported against the 29,780-cycle NTSC frame -- not
against the idle-slack spin count M1-C used, which section 6 forbids equating
with frame utilisation.

  main-thread worst    the worst single frame's total across the eight routines
                       of the steady loop. The quantity that must stay under
                       29,780 for the engine to keep its deadline.
  headroom             29,780 minus that. What is left for everything M1-D and
                       later still have to fit.
  entity worst         ent_update_all + ent_draw_all on their worst frames.
  vblank critical      NMI entry to the handler's last PPU register write, per
                       CLAUDE.md invariant 5. Must stay under 2,273.
  queue peak           the high-water mark of ppubuf_len against Q_BUDGET_WORLD.
  sprites/scanline     computed from the OAM shadow: for each scanline, how
                       many 8x8 sprites cover it. Over eight, the PPU drops the
                       lowest-priority ones -- which is correct hardware
                       behaviour and is why this is reported rather than fixed.

CONDITIONS. Section 10 asks that each population be benchmarked while standing
still, walking each way, crossing tile boundaries, reversing and near map
boundaries -- and that expensive entity processing be deliberately aligned with
expensive streaming frames. Walking continuously in one direction on the large
map does the alignment by itself: a column crossing happens every 8 frames at
1 px/frame and a row crossing every 8 frames vertically, and the entity work
runs on every frame including those. The reversal condition alternates
direction every 20 frames, which puts a crossing and a direction change in the
same frames.

AUTHENTIC vs INSTRUMENTED. This tool only reads emulator state; it never writes
memory, injects input beyond the controller, or patches the ROM. The population
is selected the way a player selects it, by pressing SELECT.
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
FRAME_CYCLES = 29781
VBLANK_CYCLES = 2273
Q_BUDGET_WORLD = 84

MAIN_LOOP = ["handle_input", "player_update", "ent_update_all",
             "camera_update", "stream_update", "camera_commit",
             "player_draw", "ent_draw_all"]

ENTITY_ROUTINES = ["ent_update_all", "ent_draw_all"]

BENCH_LABELS = ["player only", "+2 NPCs", "+4 NPCs", "+6 NPCs", "+8 NPCs",
                "+12 NPCs", "+8 crowded", "+12 crowded",
                "8 active / 3 rendered"]

# (label, [(button, frames), ...]) -- a condition is a script of held inputs.
CONDITIONS = [
    ("stationary", [(0, 120)]),
    ("walk east", [(BUTTON_RIGHT, 150)]),
    ("walk west", [(BUTTON_LEFT, 150)]),
    ("walk south", [(BUTTON_DOWN, 150)]),
    ("walk north", [(BUTTON_UP, 150)]),
    ("reversing", [(BUTTON_RIGHT, 20), (BUTTON_LEFT, 20)] * 4),
    ("diagonal mix", [(BUTTON_RIGHT, 30), (BUTTON_DOWN, 30),
                      (BUTTON_LEFT, 30), (BUTTON_UP, 30)]),
]


class Bench:
    def __init__(self, rom, sym):
        self.sym = sym
        self.nes = NES(str(rom))
        self.nes.reset()
        self.nes.run_frames(10)
        self.min_sp = 0xFF

    def addr(self, name):
        return self.sym[name]

    def u8(self, name, offset=0):
        return self.nes.ram[(self.sym[name] & 0x07FF) + offset]

    def u16(self, name):
        base = self.sym[name] & 0x07FF
        return self.nes.ram[base] | (self.nes.ram[base + 1] << 8)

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
        for _ in range(4):
            self.press(BUTTON_A)
        return self.u8("demo_map") == 4

    def set_state(self, want):
        """Press SELECT until ent_state is `want`. The player's own route."""
        for _ in range(16):
            if self.u8("ent_state") == want:
                return True
            self.press(BUTTON_SELECT)
        return self.u8("ent_state") == want

    # ---------------------------------------------------------------- sprites
    def sprite_stats(self):
        base = self.sym["oam_buffer"] & 0x07FF
        oam = bytes(self.nes.ram[base:base + 256])
        used, rows = 0, collections.Counter()
        for i in range(64):
            y = oam[i * 4]
            if y >= 0xEF:
                continue
            used += 1
            for line in range(y + 1, y + 9):
                if line < 240:
                    rows[line] += 1
        peak = max(rows.values()) if rows else 0
        over = sum(1 for v in rows.values() if v > 8)
        dropped = sum(v - 8 for v in rows.values() if v > 8)
        return used, peak, over, dropped

    # ----------------------------------------------------------------- the run
    def run_condition(self, script):
        """Step a scripted condition, measuring everything. -> dict."""
        cpu = self.nes.cpu
        entries = {self.addr(n): n for n in MAIN_LOOP}
        nmi = self.addr("nmi_handler")
        poll = self.addr("input_poll")       # first instruction after the last
                                             # PPU register write in the NMI
        qlen = self.addr("ppubuf_len") & 0x07FF
        worst = {n: 0 for n in MAIN_LOOP}
        frame_total, worst_frame = 0, 0
        worst_vblank, worst_queue = 0, 0
        peak_sprites, over_lines, dropped_total = 0, 0, 0
        oam_peak, vis_peak, drawn_peak = 0, 0, 0
        active = None
        in_nmi = False
        nmi_start, nmi_sp = 0, 0
        frames_timed = 0

        for button, frames in script:
            self.nes.set_buttons(0, button)
            seen = 0
            guard = frames * 60000
            while seen < frames and guard > 0:
                guard -= 1
                pc = cpu.pc

                # ---- the vertical-blank critical interval ----
                if not in_nmi and pc == nmi:
                    in_nmi, nmi_start, nmi_sp = True, cpu.cycles, cpu.sp
                    worst_queue = max(worst_queue, self.nes.ram[qlen])
                elif in_nmi and pc == poll:
                    worst_vblank = max(worst_vblank, cpu.cycles - nmi_start)
                    in_nmi = False

                # ---- the main-thread routines ----
                if active is None and pc in entries:
                    active = (entries[pc], cpu.cycles, cpu.sp, False)
                elif active is not None:
                    name, start, sp0, dirty = active
                    if pc == nmi:
                        active = (name, start, sp0, True)
                    elif cpu.sp >= sp0 + 2:
                        if not dirty:
                            cost = cpu.cycles - start
                            worst[name] = max(worst[name], cost)
                            frame_total += cost
                        if name == MAIN_LOOP[-1]:
                            if not dirty:
                                worst_frame = max(worst_frame, frame_total)
                                frames_timed += 1
                                # Sampled HERE, the instant ent_draw_all
                                # returns, and nowhere else. A sample taken at
                                # an arbitrary point can land between
                                # ms_begin's park and the first placement, and
                                # read an empty buffer; that is how the first
                                # version of this tool reported 0 OAM entries
                                # on a frame that plainly drew the player.
                                u, pk, ov, dr = self.sprite_stats()
                                oam_peak = max(oam_peak, u)
                                peak_sprites = max(peak_sprites, pk)
                                over_lines = max(over_lines, ov)
                                dropped_total = max(dropped_total, dr)
                                vis_peak = max(vis_peak, self.u8("ent_visible"))
                                drawn_peak = max(drawn_peak,
                                                 self.u8("ent_drawn"))
                            frame_total = 0
                            seen += 1
                        active = None

                if cpu.sp < self.min_sp:
                    self.min_sp = cpu.sp
                self.nes.step_instruction()
            self.nes.set_buttons(0, 0)
            self.nes.run_frames(2)

        return {
            "frames_timed": frames_timed,
            "worst": worst,
            "worst_frame": worst_frame,
            "worst_vblank": worst_vblank,
            "worst_queue": worst_queue,
            "oam_used": oam_peak,
            "peak_sprites": peak_sprites,
            "over_lines": over_lines,
            "sprites_dropped": dropped_total,
            "active": self.u8("ent_count"),
            "visible": vis_peak,
            "drawn": drawn_peak,
            "refused": self.u8("ent_refused"),
            "missed": self.u16("missed_count"),
            "errors": self.u16("demo_errors"),
            "overflow": self.u8("str_overflow"),
        }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rom", default=str(REPO / "build" / "jrpg-engine-demo.nes"))
    ap.add_argument("--map", default=str(REPO / "build" / "jrpg-engine-demo.map"))
    ap.add_argument("--dbg", default=str(REPO / "build" / "jrpg-engine-demo.dbg"))
    ap.add_argument("--states", default="",
                    help="comma-separated benchmark states; default all")
    ap.add_argument("--conditions", default="",
                    help="comma-separated condition indices; default all")
    ap.add_argument("--json", default="",
                    help="also write the raw results here")
    args = ap.parse_args()

    sym = maplib.symbols(pathlib.Path(args.map), pathlib.Path(args.dbg))
    states = ([int(x) for x in args.states.split(",")] if args.states
              else list(range(len(BENCH_LABELS))))
    conds = ([int(x) for x in args.conditions.split(",")] if args.conditions
             else list(range(len(CONDITIONS))))

    out = {}
    for st in states:
        b = Bench(pathlib.Path(args.rom), sym)
        if not b.select_large_map():
            print("!! could not select the large map", file=sys.stderr)
            return 1
        if not b.set_state(st):
            print(f"!! could not reach benchmark state {st}", file=sys.stderr)
            return 1
        print(f"\n{'=' * 78}")
        print(f"STATE {st}: {BENCH_LABELS[st]}   "
              f"({b.u8('ent_count')} entities active)")
        print("=" * 78)
        print(f"  {'condition':<14}{'worst frame':>12}{'headroom':>10}"
              f"{'ent upd':>9}{'ent draw':>9}{'vblank':>8}{'queue':>7}"
              f"{'OAM':>5}{'spr/line':>9}{'miss':>6}{'refus':>6}")
        for ci in conds:
            label, script = CONDITIONS[ci]
            # START zeroes missed_count, demo_errors, player_blocked and
            # ent_refused. Without it every condition inherits the previous
            # one's failures and the table reads as though the damage grew
            # with the population when it was simply never cleared. It is also
            # a player action, not a poke: section 12 asks that qualification
            # be read-only, and this stays inside that rule.
            b.press(BUTTON_START)
            r = b.run_condition(script)
            out[f"{st}:{label}"] = r
            wf = r["worst_frame"]
            flag = " !" if r["missed"] else "  "
            print(f"  {label:<14}{wf:>12}{FRAME_CYCLES - wf:>10}"
                  f"{r['worst']['ent_update_all']:>9}"
                  f"{r['worst']['ent_draw_all']:>9}"
                  f"{r['worst_vblank']:>8}{r['worst_queue']:>7}"
                  f"{r['oam_used']:>5}{r['peak_sprites']:>9}"
                  f"{r['missed']:>6}{r['refused']:>6}{flag}")
        print(f"  populations at the end: active {b.u8('ent_count')},"
              f" visible {b.u8('ent_visible')}, rendered {b.u8('ent_drawn')}")
        print(f"  stack: minimum SP $01{b.min_sp:02X}"
              f"  ({0xFF - b.min_sp} bytes deep, {b.min_sp} free)")
        out[f"{st}:_stack"] = b.min_sp

    if args.json:
        pathlib.Path(args.json).write_text(json.dumps(out, indent=1,
                                                      sort_keys=True))
        print(f"\nraw results written to {args.json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
