#!/usr/bin/env python3
"""Does `stream_row` ever stage an OFF-MAP row, and does it show?

    python3 -I tools/measure_row_clamp_hazard.py

ASSIGNMENT 015-A SECTIONS 3 AND 6. §3 says "Do not make speculative
vertical-streaming corrections", and this tool is what makes the restraint
evidence-based rather than an assumption.

THE BACKGROUND. `M1E_CLOSURE.md` §8.3 records `stream_row`'s out-of-map hazard
as "unaddressed by choice -- no consequence is reachable today, measured". The
column equivalent was a real, permanent, eight-pixel defect: at a clamped
camera `stream_column`'s window invariant `[c0+1, c0+32]` is false, the
crossing stages a column one past the end of the map, `column_metatile`'s
blank path clears `str_partpal` along with its own fields, and the VISIBLE
partner column loses its palette. M1-E-A added a guard to `stream_column`.
`stream_row` has none.

Until M1-F there was no map that scrolls vertically and clamps without also
scrolling horizontally, so the row case had never been observed in isolation.
This tool observes it on the axis fixture.

WHAT IT MEASURES, at instruction level and without modifying the ROM:

  1. every row `world_palette_at` and `row_metatile` are asked for, with the
     camera position at the time, so an OFF-MAP request is a fact rather than
     an inference;
  2. the whole 128-byte attribute shadow against the compiled map -- not only
     the displayed quadrants, which is what the emulated oracle checks -- so
     a corruption that is invisible is still recorded as a corruption;
  3. whether any corrupted quadrant is DISPLAYED, at the clamp and at every
     camera position on the way back.

THE DISTINCTION THAT MATTERS. "The streamer asked for a row off the map" and
"the player can see something wrong" are different claims, and the second does
not follow from the first. This tool reports both separately and the report is
the evidence for leaving `stream_row` alone.
"""

from __future__ import annotations

import argparse
import collections
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(REPO / "tests"))

import maplib  # noqa: E402

BUTTON_UP, BUTTON_DOWN = 0x08, 0x04
NT_ROWS = 30
# THE RING-TO-QUADRANT MAPPING HAS ONE DEFINITION, in maplib. A private copy
# of the field-shift expression lived here for about an hour and
# `HostPaletteOracleSingleSource` failed on it, which is what that test is
# for: the oracle decides whether a palette defect is seen at all, so a second
# copy is the one place a wrong answer would be invisible.
ATTR_BASE = maplib.ATTR_VRAM_BASE


def compiled_palettes(s, map_id):
    """{(col,row): palette} from the compiled map, read through the mapper."""
    table = s.addr("world_map_table") + map_id * 2
    header = s.prg(table) | (s.prg(table + 1) << 8)
    w, h = s.prg(header + 4), s.prg(header + 5)
    rows_ptr = s.prg(header + 12) | (s.prg(header + 13) << 8)
    flags = s.addr("mt_flags")
    grid = {}
    for row in range(h):
        entry = rows_ptr + row * 2
        addr = s.prg(entry) | (s.prg(entry + 1) << 8)
        for col in range(w):
            grid[(col, row)] = s.prg(flags + s.prg(addr + col)) & 0x03
    return grid, w, h


def displayed_mismatches(s, grid, w, h):
    """Displayed quadrant fields only, against the compiled map.

    ONLY DISPLAYED POSITIONS HAVE A CORRECT VALUE, and that is not a
    convenience. A ring position the streamer has not written yet holds
    whatever the previous scene left; comparing the WHOLE ring against the map
    reports 392 mismatches on this fixture IMMEDIATELY AFTER THE SCENE LOAD,
    before any clamp is involved, because `stream_prepare_scene` fills the
    viewport's thirty tile rows and the second physical nametable's attributes
    are not yet owned by anything. An earlier version of this tool used the
    whole ring and called that result a corruption; it is not one, and the
    mistake is recorded here because it would have reported a defect that does
    not exist.
    """
    cam_x, cam_y = s.u16("cam_shown_x"), s.u16("cam_shown_y")
    bad = []
    for sy in range(0, 240, 8):
        for sx in range(8, 256, 8):
            wtx, wty = (cam_x + sx) // 8, (cam_y + sy) // 8
            mtx, mty = wtx // 2, wty // 2
            if not (0 <= mtx < w and 0 <= mty < h):
                continue
            index, shift, _page = maplib.attr_quadrant(
                wtx % 32, wty % 60)
            base = ATTR_BASE[0 if (wty % 60) < 30 else 1]
            byte = s.nes.ppu.vram_read(base + (index & 63))
            got = (byte >> shift) & 3
            if got != grid[(mtx, mty)]:
                bad.append((sx, sy, wtx, wty, got, grid[(mtx, mty)]))
    return bad


def physical_row_state(s, grid, w, phys_row: int):
    """Is physical tile row `phys_row` correct, and is it on screen?

    This is the row the clamp's off-map lookup writes into, so it is the only
    row whose state the finding turns on. "Correct" here means: equal to the
    world row that currently maps to it, which on a map exactly the ring's
    size is unambiguous.
    """
    cam_y = s.u16("cam_shown_y")
    top = cam_y // 8
    # THIRTY ROWS, PLUS A PARTIAL ONE ONLY WHEN THE FINE SCROLL IS NON-ZERO.
    # `range(31)` unconditionally counted the row below the screen as
    # displayed, which at a clamp with fine scroll 0 reported the staged row
    # as ON SCREEN when it is not -- and made this tool contradict its own
    # displayed-quadrant oracle in the same run.
    rows = 30 + (1 if cam_y % 8 else 0)
    displayed = any((top + i) % 60 == phys_row for i in range(rows))
    wrong = 0
    for vcol in range(32):
        index, shift, _page = maplib.attr_quadrant(vcol, phys_row)
        base = ATTR_BASE[0 if phys_row < 30 else 1]
        got = (s.nes.ppu.vram_read(base + (index & 63)) >> shift) & 3
        if got != grid[(vcol // 2, phys_row // 2)]:
            wrong += 1
    return displayed, wrong


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--map-id", type=int, default=1,
                    help="the fixture map to drive; 1 is the vertical shaft")
    a = ap.parse_args()

    import support
    support.require_axis_build()
    s = support.AxisSession()
    for _ in range(a.map_id):
        s.cycle_map()
    if s.u8("demo_map") != a.map_id:
        raise SystemExit(f"could not select map {a.map_id}")

    # A convenience the session does not have: read an arbitrary RAM address.
    s.u8_at = lambda addr: s.nes.cpu_read(addr)

    grid, w, h = compiled_palettes(s, a.map_id)
    print("STREAM_ROW OUT-OF-MAP HAZARD, instruction level")
    print(f"  fixture map {a.map_id}: {w} x {h} metatiles "
          f"({h * 2} tile rows), cam_max "
          f"({s.u16('cam_max_x')}, {s.u16('cam_max_y')})")
    print(f"  valid world tile rows: 0..{h * 2 - 1}")
    print()

    targets = {s.sym["row_metatile"]: "row_metatile",
               s.sym["world_palette_at"]: "world_palette_at"}
    requests = collections.Counter()
    offmap = []

    def drive(frames, button, label):
        target = s.nes.frame + frames
        s.nes.set_buttons(0, button)
        while s.nes.frame < target:
            pc = s.nes.cpu.pc
            if pc in targets:
                row = s.u8("str_tmp1") | (s.u8("str_tmp3") << 8)
                col = s.u8("str_tmp0") | (s.u8("str_tmp2") << 8)
                requests[row] += 1
                if row >= h * 2:
                    offmap.append({
                        "routine": targets[pc], "row": row, "col": col,
                        "cam_y": s.u16("cam_shown_y"),
                        "cam_max_y": s.u16("cam_max_y"),
                        "frame": s.nes.frame, "leg": label,
                        "str_row_phys": s.u8("str_row_phys"),
                    })
            s.nes.step_instruction()
        s.nes.set_buttons(0, 0)

    drive(640, BUTTON_DOWN, "south to the clamp")
    at_clamp_y = s.u16("cam_shown_y")
    print(f"-- walked south: cam_y {at_clamp_y} of {s.u16('cam_max_y')}, "
          f"player row {s.u8('player_mt_y')}")
    drive(150, BUTTON_DOWN, "held south at the clamp")

    print(f"   off-map row requests so far        {len(offmap)}")
    for d in offmap[:4]:
        print(f"     {d['routine']} row {d['row']} (valid 0..{h * 2 - 1}), "
              f"quadrant col {d['col']}, str_row_phys {d['str_row_phys']}, "
              f"cam_y {d['cam_y']}, frame {d['frame']}, leg {d['leg']!r}")
    if len(offmap) > 4:
        print(f"     ... and {len(offmap) - 4} more, all on the same frame "
              f"if their frame numbers agree")
    frames = sorted({d["frame"] for d in offmap})
    print(f"   distinct frames on which it happened: {len(frames)} {frames}")

    # ---- what the DISPLAY shows at the clamp ----
    shown = displayed_mismatches(s, grid, w, h)
    print(f"   DISPLAYED palette fields wrong at the clamp:  {len(shown)}")
    for x in shown[:6]:
        print(f"     screen ({x[0]},{x[1]}) world tile ({x[2]},{x[3]}): "
              f"got {x[4]}, want {x[5]}")

    # ---- and the row the off-map lookup actually wrote into ----
    rows_written = sorted({d["str_row_phys"] for d in offmap})
    print(f"   physical rows the off-map lookup staged into: {rows_written}")
    for phys in rows_written:
        displayed, wrong = physical_row_state(s, grid, w, phys)
        print(f"     physical tile row {phys}: {wrong} of 32 quadrant fields "
              f"disagree with map row {phys // 2}, on screen now: "
              f"{displayed}")
    clamp_stale = sum(physical_row_state(s, grid, w, p)[1]
                      for p in rows_written)
    clamp_shown = any(physical_row_state(s, grid, w, p)[0]
                      for p in rows_written)
    clamp_top = s.u16("cam_shown_y") // 8
    print(f"   so at the clamp the staged row holds "
          f"{'NOT' if clamp_stale else ''} map row "
          f"{rows_written[0] // 2}'s palettes and is "
          f"{'ON SCREEN' if clamp_shown else 'OFF SCREEN'}")
    print("     DISAGREEING WITH map row N IS NOT THE SAME AS CORRUPT. At "
          "the clamp")
    print("     the off-map lookup has made this physical row serve a world "
          "row that")
    print("     DOES NOT EXIST, so no world row owns it and nothing has a "
          "claim on")
    print("     its contents. It becomes a defect only if a DISPLAYED "
          "quadrant is")
    print("     wrong, which is the line above and the sweep below.")

    # ---- and whether anything wrong is ever DISPLAYED on the way back ----
    print()
    print("-- walking back north, checking the DISPLAYED quadrants every "
          "frame")
    # ONE ORACLE, NOT A SECOND COPY OF IT. This sweep used to inline the
    # ring-to-quadrant arithmetic and `HostPaletteOracleSingleSource` failed
    # on it -- which is the whole point of that test.
    worst = 0
    s.nes.set_buttons(0, BUTTON_UP)
    for _ in range(720):
        s.nes.run_frames(1)
        worst = max(worst, len(displayed_mismatches(s, grid, w, h)))
        if s.u16("cam_shown_y") == 0:
            break
    s.nes.set_buttons(0, 0)
    print(f"   worst DISPLAYED palette mismatch count on the way back: "
          f"{worst}")
    print(f"   final cam_y {s.u16('cam_shown_y')}, player row "
          f"{s.u8('player_mt_y')}")
    print()
    print("=" * 70)
    if not offmap:
        print("FINDING: no off-map row was requested on this route. Either "
              "the hazard")
        print("         is unreachable here or the route did not reach the "
              "state --")
        print("         check above that the clamp was actually reached.")
        return 0
    print(f"FINDING: stream_row DOES request a row off the end of the map at "
          f"the")
    print(f"         vertical clamp: world tile row "
          f"{offmap[0]['row']} of a map whose last row")
    print(f"         is {h * 2 - 1}, on {len(frames)} frame(s) of the route, "
          f"for {len(offmap)} quadrant")
    print(f"         columns. THIS IS THE SAME HAZARD stream_column HAD and "
          f"now")
    print(f"         guards against -- M1-E-A -- and stream_row has no "
          f"equivalent guard.")
    print()
    if shown:
        print(f"*** AND {len(shown)} DISPLAYED palette field(s) ARE WRONG AT "
              f"THE CLAMP. That")
        print("*** is a DEFECT, not a latent hazard. STOP and report it for")
        print("*** architectural authorization: §3 forbids a speculative")
        print("*** correction, and this would no longer be speculative.")
        return 1
    if worst:
        print(f"*** AND {worst} DISPLAYED palette field(s) were wrong at "
              f"some camera")
        print("*** position on the way back. That is a DEFECT. STOP and "
              "report it.")
        return 1
    print(f"         THE CONSEQUENCE IS NOT REACHABLE. The staged row is "
          f"physical")
    print(f"         row {rows_written}, which "
          f"{'no longer holds' if clamp_stale else 'still holds'} its map "
          f"row's palettes and is NOT on screen at the clamp --")
    # THE CAMERA AT THE CLAMP, captured there. Reading it here would read the
    # camera after the northward sweep, which is cam_y 0 -- and printed "the
    # viewport shows tile rows 0..30", the one position where physical row 0
    # IS on screen. The sentence would have contradicted the finding.
    print(f"         the viewport there showed tile rows "
          f"{clamp_top}..{clamp_top + 29} -- and the northward traverse "
          f"rewrites it")
    print(f"         before it becomes visible: {worst} displayed mismatches "
          f"at every")
    print(f"         camera position on the way back, and "
          f"{len(displayed_mismatches(s, grid, w, h))} at the top.")
    print()
    print("         SO: REACHABLE HAZARD, NO OBSERVED CONSEQUENCE. Assignment")
    print("         015-A §3 forbids a speculative vertical-streaming "
          "correction")
    print("         and this is the evidence for obeying it rather than an")
    print("         assumption. SAMPLED, NOT EXHAUSTIVE: one fixture, one "
          "route.")
    print("         A map whose geometry put that physical row on screen at "
          "its")
    print("         own vertical clamp would need this re-measured.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
