#!/usr/bin/env python3
"""Measure the production ROM's per-frame resource use, routine by routine.

Produces the baseline tables for Assignment 008 section 6 -- M1-D.0 entity
resource qualification. Run with:

    python3 -I tools/measure_entities.py

WHY THIS EXISTS RATHER THAN READING THE SPARE COUNTER. `wait_frame` latches the
number of 14-cycle spin iterations the main thread did not need, and M1-C
reported frame cost as a percentage of that idle slack. Assignment 008 section 6
forbids equating the two: a spare-loop percentage is a fraction of the time
left over, not of the frame. This tool instead counts CPU cycles between the
entry and the return of each routine, so costs are reported against the
29,780-cycle NTSC frame directly.

WHAT IS CHARGED TO WHAT. A routine's cost is the cycles from the instruction at
its entry point to the one after its `rts`, detected by the stack pointer
returning to where it started. If the NMI fires inside that interval its cycles
would be charged to the routine, so such samples are DISCARDED and counted; the
figure reported is the worst clean sample.

STACK. The 6502 stack lives at $0100-$01FF and the hardware wraps silently on
overflow, so the only way to know the margin is to watch the stack pointer. The
minimum observed SP is reported, taken across every instruction including inside
the NMI handler and a scene load, which is where the deepest nesting is.

SPRITES PER SCANLINE is computed from the OAM shadow page rather than from the
emulator's renderer: for each of the 240 scanlines, the number of 8x8 sprites
whose 8 rows cover it. That is the quantity the PPU's eight-sprite limit applies
to.
"""
import argparse
import collections
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import maplib  # noqa: E402
from nesemu.nes import (BUTTON_A, BUTTON_DOWN, BUTTON_LEFT, BUTTON_RIGHT,  # noqa
                        BUTTON_UP, NES)

REPO = HERE.parent
FRAME_CYCLES = 29781
VBLANK_CYCLES = 2273
WAIT_LOOP_CYCLES = 14

# The steady-state main loop of src/world/demo.s, in call order. wait_frame is
# excluded: it is the idle spin, not work.
MAIN_LOOP = [
    "handle_input",
    "player_update",
    "ent_update_all",
    "camera_update",
    "stream_update",
    "camera_commit",
    "player_draw",
    "ent_draw_all",
]

# The benchmark populations SELECT cycles through, in order. Labels only; the
# ROM owns the counts (ent_bench_counts in entity.s).
# Counted from the source, not hardcoded -- see maplib.bench_labels. This
# copy was TWO populations short, so the last two were simply never measured.
BENCH_LABELS = maplib.bench_labels()

DIRECTIONS = [("right", BUTTON_RIGHT), ("down", BUTTON_DOWN),
              ("left", BUTTON_LEFT), ("up", BUTTON_UP)]

# Inside player_draw, so their costs are a breakdown of its 1,903 and not an
# addition to it. ms_begin is the FIXED part -- it parks all 64 OAM entries
# whatever the entity count -- and the other two are the per-entity part.
DRAW_PARTS = ["ms_begin", "player_screen_pos", "ms_draw_16x16"]

# Inside stream_update, for the same reason: to say which part of the worst
# frame is actually expensive, and therefore what an entity system would be
# competing with.
STREAM_PARTS = ["stream_column", "stream_row", "stream_attr_quadrants",
                "stream_row_attrs", "stream_attr_switch"]


class Probe:
    """A world-ROM session that can time routines and watch the stack."""

    def __init__(self, rom, sym):
        self.sym = sym
        self.nes = NES(rom)
        self.nes.reset()
        self.nes.run_frames(10)
        self.min_sp = 0xFF

    # ------------------------------------------------------------- accessors
    def addr(self, name):
        return self.sym[name]

    def u8(self, name, offset=0):
        return self.nes.ram[(self.sym[name] & 0x07FF) + offset]

    def u16(self, name):
        base = self.sym[name] & 0x07FF
        return self.nes.ram[base] | (self.nes.ram[base + 1] << 8)

    def press(self, mask, settle=60):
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
            self.press(maplib.world_map_select_mask())   # B held + A
        return self.u8("demo_map") == 4

    # --------------------------------------------------------------- timing
    def time_routines(self, names, frames, button=0, step_limit=400000,
                      outer=None):
        """-> ({name: [clean samples]}, discarded, frames_seen)

        Steps instruction by instruction, charging each named routine the
        cycles between its entry and its return.
        """
        cpu = self.nes.cpu
        entries = {self.addr(n): n for n in names}
        nmi = self.addr("nmi_handler")
        # Frames are counted by the last named routine's return, unless an
        # `outer` is given -- used when the named routines are callees of one
        # routine and none of them is the loop's tail.
        tail = self.addr(outer) if outer else None
        samples = {n: [] for n in names}
        discarded = collections.Counter()
        seen = 0
        self.nes.set_buttons(0, button)
        active = None
        while seen < frames and step_limit > 0:
            step_limit -= 1
            pc = cpu.pc
            if active is None and pc in entries:
                active = (entries[pc], cpu.cycles, cpu.sp, False)
            elif active is not None:
                name, start, sp0, dirty = active
                if pc == nmi:
                    active = (name, start, sp0, True)
                elif cpu.sp >= sp0 + 2:
                    if dirty:
                        discarded[name] += 1
                    else:
                        samples[name].append(cpu.cycles - start)
                    if tail is None and name == names[-1]:
                        seen += 1
                    active = None
            if tail is not None and pc == tail:
                seen += 1
            if cpu.sp < self.min_sp:
                self.min_sp = cpu.sp
            self.nes.step_instruction()
        self.nes.set_buttons(0, 0)
        return samples, discarded, seen

    # ---------------------------------------------------------------- sprites
    def oam(self):
        base = self.sym["oam_buffer"] & 0x07FF
        return bytes(self.nes.ram[base:base + 256])

    def sprite_stats(self):
        """-> (entries_used, peak_per_scanline, scanlines_over_8)"""
        oam = self.oam()
        used = 0
        rows = collections.Counter()
        for i in range(64):
            y, tile, attr, x = oam[i * 4:i * 4 + 4]
            if y >= 0xEF:               # hidden; see metasprite.s
                continue
            used += 1
            # OAM Y is true Y minus one, so the sprite covers true scanlines
            # y+1 .. y+8.
            for line in range(y + 1, y + 9):
                if line < 240:
                    rows[line] += 1
        peak = max(rows.values()) if rows else 0
        over = sum(1 for v in rows.values() if v > 8)
        return used, peak, over


def summarise(samples):
    out = {}
    for name, xs in samples.items():
        if xs:
            out[name] = (min(xs), max(xs), sum(xs) // len(xs), len(xs))
        else:
            out[name] = (0, 0, 0, 0)
    return out


def segment_sizes(map_path):
    """-> {segment: (start, end, size)} from an ld65 map file."""
    out = {}
    lines = map_path.read_text().splitlines()
    try:
        i = lines.index("Segment list:")
    except ValueError:
        return out
    for line in lines[i + 4:]:
        parts = line.split()
        if len(parts) != 5:
            break
        name, start, end, size, _align = parts
        out[name] = (int(start, 16), int(end, 16), int(size, 16))
    return out


def scene_load_stack(rom, sym, limit=20000000):
    """-> (minimum SP, scene loads seen) from reset through the first scene.

    Stepped from RESET rather than from a booted session, because the boot
    scene load is the deepest nesting in the program and running frames to get
    a session past it is exactly what hides it.
    """
    nes = NES(str(rom))
    nes.reset()
    cpu = nes.cpu
    redraw = sym["demo_redraw"] & 0x07FF
    load_addr = sym["load_scene"]
    deep, seen = 0xFF, 0
    for _ in range(limit):
        if cpu.pc == load_addr:
            seen += 1
        if cpu.sp < deep:
            deep = cpu.sp
        if seen and nes.ram[redraw] == 0 and cpu.pc == sym["wait_frame"]:
            break
        nes.step_instruction()
    return deep, seen


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rom", default=str(REPO / "build" / "jrpg-engine-demo.nes"))
    ap.add_argument("--map", default=str(REPO / "build" / "jrpg-engine-demo.map"))
    ap.add_argument("--dbg", default=str(REPO / "build" / "jrpg-engine-demo.dbg"))
    ap.add_argument("--frames", type=int, default=150,
                    help="frames to time per direction")
    args = ap.parse_args()

    rom = pathlib.Path(args.rom)
    sym = maplib.symbols(pathlib.Path(args.map), pathlib.Path(args.dbg))

    # --------------------------------------------------------- static memory
    segs = segment_sizes(pathlib.Path(args.map))
    print("=" * 72)
    print("STATIC RAM ALLOCATION  (internal CPU RAM is 2,048 bytes)")
    print("=" * 72)
    total = 0
    for name in ("ZEROPAGE", "OAM", "PPUQUEUE", "BSS"):
        if name in segs:
            start, end, size = segs[name]
            total += size
            print(f"  {name:<10} ${start:04X}-${end:04X}  {size:4d} bytes")
    print(f"  {'STACK':<10} $0100-$01FF   256 bytes  (hardware, not a segment)")
    print(f"  {'':<10} {'':<12} {'----':>4}")
    print(f"  {'declared':<10} {'':<12} {total:4d} bytes of 2,048"
          f"  ({100.0 * total / 2048:.1f}%)")
    print(f"  {'+ stack':<10} {'':<12} {total + 256:4d} bytes of 2,048"
          f"  ({100.0 * (total + 256) / 2048:.1f}%)")
    print(f"  {'free':<10} {'':<12} {2048 - total - 256:4d} bytes")

    # ------------------------------------------------------- per-routine cost
    p = Probe(rom, sym)
    if not p.select_large_map():
        print("\n!! could not select the large map; aborting", file=sys.stderr)
        return 1

    print()
    print("=" * 72)
    print(f"MAIN-THREAD COST PER FRAME  (NTSC frame = {FRAME_CYCLES} cycles)")
    print("=" * 72)
    grand_worst = {}
    for label, button in [("stationary", 0)] + DIRECTIONS:
        samples, discarded, seen = p.time_routines(
            MAIN_LOOP, args.frames, button=button)
        stats = summarise(samples)
        print(f"\n  -- {label} ({seen} frames timed) --")
        print(f"     {'routine':<16}{'min':>8}{'max':>8}{'mean':>8}"
              f"{'n':>6}{'dropped':>9}")
        worst_sum = 0
        for name in MAIN_LOOP:
            lo, hi, mean, n = stats[name]
            worst_sum += hi
            grand_worst[name] = max(grand_worst.get(name, 0), hi)
            print(f"     {name:<16}{lo:>8}{hi:>8}{mean:>8}{n:>6}"
                  f"{discarded[name]:>9}")
        print(f"     {'SUM OF WORSTS':<16}{'':>8}{worst_sum:>8}"
              f"   {100.0 * worst_sum / FRAME_CYCLES:.1f}% of the frame")

    print()
    print("  worst observed per routine, across every condition above:")
    total_worst = 0
    for name in MAIN_LOOP:
        hi = grand_worst[name]
        total_worst += hi
        print(f"     {name:<16}{hi:>8}  {100.0 * hi / FRAME_CYCLES:5.2f}%")
    print(f"     {'TOTAL':<16}{total_worst:>8}"
          f"  {100.0 * total_worst / FRAME_CYCLES:5.2f}% of the frame")
    print(f"     {'frame left':<16}{FRAME_CYCLES - total_worst:>8}"
          f"  {100.0 * (FRAME_CYCLES - total_worst) / FRAME_CYCLES:5.2f}%")

    # ------------------------------------ the draw path, broken into its parts
    print()
    print("=" * 72)
    print("INSIDE player_draw  (a breakdown of its cost, not an addition)")
    print("=" * 72)
    # Measured WITHOUT player_draw in the list: the prober charges one
    # interval at a time, so naming an outer routine alongside its callees
    # would swallow them. player_draw's own figure comes from the table above.
    parts, dropped, _ = p.time_routines(
        DRAW_PARTS, args.frames, button=BUTTON_RIGHT, outer="player_draw")
    pstats = summarise(parts)
    fixed = pstats["ms_begin"][1]
    per_entity = pstats["player_screen_pos"][1] + pstats["ms_draw_16x16"][1]
    print(f"     {'part':<20}{'min':>8}{'max':>8}{'n':>6}   class")
    for name in DRAW_PARTS:
        lo, hi, _mean, n = pstats[name]
        kind = "FIXED per frame" if name == "ms_begin" else "PER ENTITY"
        print(f"     {name:<20}{lo:>8}{hi:>8}{n:>6}   {kind}")
    hi = grand_worst["player_draw"]
    print(f"     {'player_draw (whole)':<20}{'':>8}{hi:>8}{'':>6}"
          f"   from the table above")
    print()
    print(f"  fixed cost of composing a frame      {fixed:>6} cycles"
          f"  ({100.0 * fixed / FRAME_CYCLES:.2f}% of the frame)")
    print(f"  cost of the one entity drawn         {per_entity:>6} cycles"
          f"  ({100.0 * per_entity / FRAME_CYCLES:.2f}%)")
    print(f"  unaccounted inside player_draw       "
          f"{hi - fixed - per_entity:>6} cycles  (call overhead, frame-index"
          f" lookup)")
    headroom = FRAME_CYCLES - total_worst
    if per_entity:
        print(f"  -> entities of this cost that fit in the worst frame's"
              f" {headroom} spare cycles: {headroom // per_entity}")

    # ------------------------------ what the expensive frames are spending on
    print()
    print("=" * 72)
    print("INSIDE stream_update  (a breakdown, over all four directions)")
    print("=" * 72)
    sworst = {}
    scount = collections.Counter()
    for _label, button in DIRECTIONS:
        sp, _dropped, _ = p.time_routines(
            STREAM_PARTS, args.frames, button=button, outer="stream_update")
        for name, xs in sp.items():
            if xs:
                sworst[name] = max(sworst.get(name, 0), max(xs))
                scount[name] += len(xs)
    print(f"     {'part':<24}{'worst':>8}{'calls':>8}   % of frame")
    for name in STREAM_PARTS:
        hi = sworst.get(name, 0)
        print(f"     {name:<24}{hi:>8}{scount[name]:>8}"
              f"   {100.0 * hi / FRAME_CYCLES:5.2f}%")

    # ------------------------------------------------------------ the stack
    print()
    print("=" * 72)
    print("STACK")
    print("=" * 72)
    # A scene load is the deepest call nesting in the program and it happens
    # in forced blank at boot and on every map change, so the walking probe
    # above never reaches it. Measured separately, from reset.
    deep, seen_load = scene_load_stack(rom, sym)
    print(f"  scene loads observed             {seen_load:3d}")
    print(f"  minimum SP during a scene load   $01{deep:02X}"
          f"   ({0xFF - deep} bytes deep)")
    p.min_sp = min(p.min_sp, deep)
    print(f"  minimum stack pointer observed   $01{p.min_sp:02X}")
    print(f"  deepest use                      {0xFF - p.min_sp:3d} bytes"
          f" of 256")
    print(f"  margin                           {p.min_sp:3d} bytes")

    # ----------------------------------------------------------- the sprites
    used, peak, over = p.sprite_stats()
    print()
    print("=" * 72)
    print("OAM  (one 16x16 metasprite = 4 entries, 2 per occupied scanline)")
    print("=" * 72)
    print(f"  shadow buffer                    256 bytes at"
          f" ${sym['oam_buffer']:04X}")
    print(f"  entries in use                   {used:3d} of 64")
    print(f"  peak sprites on one scanline     {peak:3d} of 8")
    print(f"  scanlines over the limit         {over:3d}")
    print(f"  entries free                     {64 - used:3d}")
    print(f"  -> 16x16 metasprites addable     {(64 - used) // 4:3d}"
          f" by OAM alone")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
