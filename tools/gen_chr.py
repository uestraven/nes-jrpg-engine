#!/usr/bin/env python3
"""Generate the 256 KiB CHR ROM image for the M0 diagnostic ROM.

Deterministic: output depends only on config/rom.json, assets/diagnostics/font5x7.py
and this file. All tile data is original to this project.

CHR 1 KiB unit map (see docs/architecture/MEMORY_MAP.md):
    unit 0      background: ASCII 32..94 as tiles 0..62, tile 63 = signature
    unit 1      background: UI / box / solid / pattern tiles, tile 63 = signature
    units 2-3   background: graphics-test patterns, last tile of each = signature
    units 4-7   sprites: diagnostic sprite tiles, last tile of each = signature
    units 8-255 CHR bank-test units: tiles 0-2 render the unit's own decimal
                number, tiles 3-62 deterministic filler, tile 63 = signature
"""
import argparse
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "assets" / "diagnostics"))

import font5x7  # noqa: E402
import romsig  # noqa: E402

TILE = 16
TILES_PER_UNIT = 64
BLANK = bytes(TILE)


def tile_from_rows(rows, plane=0):
    """Build a tile from 8 row strings of 8 chars ('#' set, else clear) in one plane."""
    assert len(rows) == 8 and all(len(r) == 8 for r in rows)
    bits = bytearray(8)
    for y, row in enumerate(rows):
        v = 0
        for x, px in enumerate(row):
            if px == "#":
                v |= 0x80 >> x
        bits[y] = v
    if plane == 0:
        return bytes(bits) + bytes(8)
    return bytes(8) + bytes(bits)


def tile_two_plane(rows):
    """Build a 4-colour tile from 8 rows of 8 chars in '0'..'3'."""
    assert len(rows) == 8 and all(len(r) == 8 for r in rows)
    p0 = bytearray(8)
    p1 = bytearray(8)
    for y, row in enumerate(rows):
        for x, px in enumerate(row):
            c = int(px)
            if c & 1:
                p0[y] |= 0x80 >> x
            if c & 2:
                p1[y] |= 0x80 >> x
    return bytes(p0) + bytes(p1)


def solid(colour):
    return tile_two_plane([str(colour) * 8] * 8)


# ---------------------------------------------------------------- unit 0: font
def unit_font():
    tiles = []
    for code in range(font5x7.FIRST_CHAR, font5x7.LAST_CHAR + 1):
        tiles.append(font5x7.glyph_tile(chr(code)))
    assert len(tiles) == 63
    tiles.append(romsig.chr_sig_tile(0))
    return b"".join(tiles)


# ------------------------------------------------------------- unit 1: UI tiles
UI_NAMES = [
    "CURSOR", "SOLID1", "DITHER50", "BOX_TOP", "BOX_BOTTOM", "BOX_LEFT",
    "BOX_RIGHT", "BOX_TL", "BOX_TR", "BOX_BL", "BOX_BR", "SOLID2", "SOLID3",
    "MARK_PASS", "MARK_FAIL", "BAR_EMPTY", "BAR_FULL", "QUADRANT",
    "CHECKER", "STRIPE_V", "STRIPE_H", "DIAGONAL", "FRAME", "HALFTOP",
    "HALFBOTTOM", "DOTGRID",
]


def unit_ui():
    t = []
    t.append(tile_from_rows([  # CURSOR
        "        ",
        "  ##    ",
        "  ####  ",
        "  ######",
        "  ####  ",
        "  ##    ",
        "        ",
        "        "]))
    t.append(solid(1))                                     # SOLID1
    t.append(tile_from_rows(["# # # # ", " # # # #"] * 4))  # DITHER50
    t.append(tile_from_rows(["########", "########"] + ["        "] * 6))   # BOX_TOP
    t.append(tile_from_rows(["        "] * 6 + ["########", "########"]))   # BOX_BOTTOM
    t.append(tile_from_rows(["##      "] * 8))                             # BOX_LEFT
    t.append(tile_from_rows(["      ##"] * 8))                             # BOX_RIGHT
    t.append(tile_from_rows(["########", "########", "##      ", "##      ",
                             "##      ", "##      ", "##      ", "##      "]))  # BOX_TL
    t.append(tile_from_rows(["########", "########", "      ##", "      ##",
                             "      ##", "      ##", "      ##", "      ##"]))  # BOX_TR
    t.append(tile_from_rows(["##      ", "##      ", "##      ", "##      ",
                             "##      ", "##      ", "########", "########"]))  # BOX_BL
    t.append(tile_from_rows(["      ##", "      ##", "      ##", "      ##",
                             "      ##", "      ##", "########", "########"]))  # BOX_BR
    t.append(solid(2))                                     # SOLID2
    t.append(solid(3))                                     # SOLID3
    t.append(tile_from_rows([                              # MARK_PASS
        "        ",
        "      ##",
        "     ## ",
        "    ##  ",
        "##  ##  ",
        " ####   ",
        "  ##    ",
        "        "]))
    t.append(tile_from_rows([                              # MARK_FAIL
        "        ",
        "##    ##",
        " ##  ## ",
        "  ####  ",
        "  ####  ",
        " ##  ## ",
        "##    ##",
        "        "]))
    t.append(tile_from_rows([                              # BAR_EMPTY
        "        ",
        "########",
        "#      #",
        "#      #",
        "#      #",
        "#      #",
        "########",
        "        "]))
    t.append(tile_from_rows([                              # BAR_FULL
        "        ",
        "########",
        "########",
        "########",
        "########",
        "########",
        "########",
        "        "]))
    t.append(tile_two_plane(["00001111"] * 4 + ["22223333"] * 4))  # QUADRANT
    t.append(tile_from_rows(["##  ##  ", "##  ##  ", "  ##  ##", "  ##  ##"] * 2))  # CHECKER
    t.append(tile_from_rows(["# # # # "] * 8))             # STRIPE_V
    t.append(tile_from_rows(["########", "        "] * 4))  # STRIPE_H
    t.append(tile_from_rows([                              # DIAGONAL
        "#       ", " #      ", "  #     ", "   #    ",
        "    #   ", "     #  ", "      # ", "       #"]))
    t.append(tile_from_rows([                              # FRAME
        "########", "#      #", "#      #", "#      #",
        "#      #", "#      #", "#      #", "########"]))
    t.append(tile_from_rows(["########"] * 4 + ["        "] * 4))  # HALFTOP
    t.append(tile_from_rows(["        "] * 4 + ["########"] * 4))  # HALFBOTTOM
    t.append(tile_from_rows(["#   #   ", "        ", "        ", "        ",
                             "  #   # ", "        ", "        ", "        "]))  # DOTGRID
    assert len(t) == len(UI_NAMES), (len(t), len(UI_NAMES))
    # deterministic filler for the remaining UI tiles
    while len(t) < 63:
        t.append(romsig.chr_noise_tile(1, len(t)))
    t.append(romsig.chr_sig_tile(1))
    return b"".join(t)


# ------------------------------------------- units 2-3: graphics-test patterns
def unit_patterns(unit):
    """Gradient ramps, rulers and 4-colour demo tiles used by the graphics test."""
    t = []
    if unit == 2:
        # 0..3   : colour ramp left-to-right (4 colours across the tile)
        t.append(tile_two_plane(["00112233"] * 8))
        t.append(tile_two_plane(["33221100"] * 8))
        t.append(tile_two_plane(["0" * 8, "0" * 8, "1" * 8, "1" * 8,
                                 "2" * 8, "2" * 8, "3" * 8, "3" * 8]))
        t.append(tile_two_plane(["3" * 8, "3" * 8, "2" * 8, "2" * 8,
                                 "1" * 8, "1" * 8, "0" * 8, "0" * 8]))
        # 4..7   : concentric squares in each colour pair
        for c in (1, 2, 3):
            rows = []
            for y in range(8):
                row = ""
                for x in range(8):
                    d = min(x, y, 7 - x, 7 - y)
                    row += str(c if d % 2 == 0 else 0)
                rows.append(row)
            t.append(tile_two_plane(rows))
        t.append(tile_two_plane(["12300321"] * 8))
        # 8..15  : horizontal scroll ruler, one lit column per tile
        for col in range(8):
            rows = []
            for y in range(8):
                rows.append("".join("1" if x == col else "0" for x in range(8)))
            t.append(tile_two_plane(rows))
        # 16..23 : vertical scroll ruler, one lit row per tile
        for row_i in range(8):
            rows = ["1" * 8 if y == row_i else "0" * 8 for y in range(8)]
            t.append(tile_two_plane(rows))
    else:
        # unit 3: attribute-table demonstration blocks and dither ramp
        for c in (1, 2, 3):
            t.append(solid(c))
        for density in range(1, 9):
            rows = []
            for y in range(8):
                row = ""
                for x in range(8):
                    row += "1" if ((x * 3 + y * 5) % 8) < density else "0"
                rows.append(row)
            t.append(tile_two_plane(rows))
        for shift in range(8):
            rows = []
            for y in range(8):
                rows.append("".join("2" if ((x + y + shift) % 4) == 0 else "0"
                                    for x in range(8)))
            t.append(tile_two_plane(rows))
    while len(t) < 63:
        t.append(romsig.chr_noise_tile(unit, len(t)))
    t.append(romsig.chr_sig_tile(unit))
    return b"".join(t)


# ------------------------------------------------------- units 4-7: sprite data
SPRITE_NAMES = [
    "BLANK", "PROBE_TL", "PROBE_TR", "PROBE_BL", "PROBE_BR", "ARROW_UP",
    "BLOCK1", "BLOCK2", "BLOCK3", "OUTLINE",
    "DIGIT0", "DIGIT1", "DIGIT2", "DIGIT3", "DIGIT4",
    "DIGIT5", "DIGIT6", "DIGIT7", "DIGIT8", "DIGIT9",
    "FLIPMARK", "PIXEL_TL", "BAR_H", "BAR_V", "PRIORITY",
]


def unit_sprites(unit):
    t = []
    if unit == 4:
        t.append(BLANK)                                    # BLANK
        # 1..4: asymmetric 2x2 "probe" sprite, so H/V flips are unambiguous
        t.append(tile_two_plane([                           # PROBE_TL
            "00011111", "00111111", "01111111", "01112222",
            "11122222", "11122200", "11120000", "11120000"]))
        t.append(tile_two_plane([                           # PROBE_TR
            "11111000", "11111100", "11111110", "22211110",
            "22222110", "00022110", "00002110", "00002110"]))
        t.append(tile_two_plane([                           # PROBE_BL
            "11120000", "11120000", "11122200", "11122222",
            "01112222", "01111000", "00111000", "00011000"]))
        t.append(tile_two_plane([                           # PROBE_BR
            "00002110", "00002110", "00222110", "22222110",
            "22211110", "00011110", "00011100", "00011000"]))
        t.append(tile_from_rows([                            # ARROW_UP
            "   ##   ", "  ####  ", " ###### ", "########",
            "   ##   ", "   ##   ", "   ##   ", "        "]))
        t.append(solid(1))                                  # BLOCK1
        t.append(solid(2))                                  # BLOCK2
        t.append(solid(3))                                  # BLOCK3
        t.append(tile_from_rows([                            # OUTLINE
            "########", "#      #", "#      #", "#      #",
            "#      #", "#      #", "#      #", "########"]))
        for d in "0123456789":                              # DIGIT0..9
            t.append(font5x7.glyph_tile(d))
        t.append(tile_from_rows([                            # FLIPMARK ('F')
            "######  ", "##      ", "##      ", "#####   ",
            "##      ", "##      ", "##      ", "        "]))
        t.append(tile_from_rows(["#       "] + ["        "] * 7))        # PIXEL_TL
        t.append(tile_from_rows(["        "] * 3 + ["########"] * 2
                                + ["        "] * 3))                      # BAR_H
        t.append(tile_from_rows(["   ##   "] * 8))                        # BAR_V
        t.append(tile_two_plane(["11112222"] * 4 + ["22221111"] * 4))     # PRIORITY
        assert len(t) == len(SPRITE_NAMES), (len(t), len(SPRITE_NAMES))
    while len(t) < 63:
        t.append(romsig.chr_noise_tile(unit, len(t)))
    t.append(romsig.chr_sig_tile(unit))
    return b"".join(t)


# -------------------------------------------------- units 8-255: signature units
def unit_signature(unit):
    """Tiles 0..2 render the unit's own decimal digits; 3..62 filler; 63 signature."""
    text = f"{unit:03d}"
    t = [font5x7.glyph_tile(c) for c in text]
    while len(t) < 63:
        t.append(romsig.chr_noise_tile(unit, len(t)))
    t.append(romsig.chr_sig_tile(unit))
    return b"".join(t)


def build(cfg):
    units = []
    for u in range(cfg["chr_unit_count"]):
        if u == 0:
            data = unit_font()
        elif u == 1:
            data = unit_ui()
        elif u in (2, 3):
            data = unit_patterns(u)
        elif 4 <= u <= 7:
            data = unit_sprites(u)
        else:
            data = unit_signature(u)
        assert len(data) == cfg["chr_unit_size"], (u, len(data))
        units.append(data)
    blob = b"".join(units)
    assert len(blob) == cfg["chr_rom_bytes"], len(blob)
    return blob


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--symbols", help="optional ca65 include file for tile constants")
    a = ap.parse_args()
    font5x7.validate()
    cfg = json.loads(pathlib.Path(a.config).read_text())
    blob = build(cfg)
    outp = pathlib.Path(a.out)
    outp.parent.mkdir(parents=True, exist_ok=True)
    if not outp.exists() or outp.read_bytes() != blob:
        outp.write_bytes(blob)
    if a.symbols:
        lines = [
            "; GENERATED FILE -- do not edit. Produced by tools/gen_chr.py.",
            "; CHR tile index constants for the diagnostic ROM.",
            "",
        ]
        for i, name in enumerate(UI_NAMES):
            lines.append(f"TILE_{name} = {64 + i}")
        lines.append("")
        for i, name in enumerate(SPRITE_NAMES):
            lines.append(f"SPR_{name} = {i}")
        lines.append("")
        text = "\n".join(lines) + "\n"
        sp = pathlib.Path(a.symbols)
        sp.parent.mkdir(parents=True, exist_ok=True)
        if not sp.exists() or sp.read_text() != text:
            sp.write_text(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
