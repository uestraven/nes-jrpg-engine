#!/usr/bin/env python3
"""Compile authored world resources into native NES binaries and ca65 sources.

    python3 -I tools/gen_world_assets.py --config config/engine-demo.json \
        --resource-root assets/world --out build/generated

Inputs, all human-readable and all original work:

    <root>/tiles/<sheet>.tiles      8x8 indexed pixel artwork, one char per pixel
    <root>/tilesets/<name>.json     palettes, tile order, metatile definitions
    <root>/maps/<name>.json         ASCII map art with a legend

Outputs, all deterministic:

    world_chr.bin       the CHR ROM image (background pattern table in units 0-3)
    world_tileset.inc   RESTILE segment: tileset header, palettes, metatile tables
    world_maps.inc      RESMAP segment: map table, headers, row tables, row data
    world_defs.inc      assembly-time constants the engine needs

--resource-root is a PARAMETER, not a fixed path. Decision record 0002 requires
resource loading to be able to consume content from an external game
repository; this is the seam where that happens, and the engine source names no
map, tileset or tile.

Determinism: output depends only on the input files. Tiles, metatiles and maps
are emitted in the order the authored files declare, never in dictionary or
filesystem order, and nothing carries a timestamp, path or hostname.

VALIDATION is the point of this tool as much as conversion. A malformed
resource must fail the build loudly rather than produce a ROM that renders
noise, because noise on a 256x240 screen is hard to attribute. Every check is
listed in validate_* below and each raises AssetError with the authored
location.
"""
import argparse
import json
import pathlib
import sys

TILE_BYTES = 16          # 8x8 pixels, 2 bitplanes
TILE_PIXELS = 8
PALETTE_COUNT = 4
PALETTE_SIZE = 4
CHR_UNIT_BYTES = 1024
BACKGROUND_UNITS = 4     # CHR units 0-3 are the background pattern table
MAX_TILES = 256
MAX_METATILES = 256

# Terrain classes, 3 bits. Engine-owned vocabulary: these name what the
# renderer and (in M1-B) collision need to distinguish, not story concepts.
TERRAIN = {
    "void": 0, "grass": 1, "path": 2, "forest": 3,
    "water": 4, "structure": 5, "doorway": 6, "floor": 7,
}
# `stone` is a floor variant as far as the engine is concerned.
TERRAIN_ALIASES = {"stone": "floor", "boundary": "structure"}

# Collision classes, 2 bits in the flags byte. Recorded for M1-B; collision
# BEHAVIOUR is out of scope for M1-A.
COLLISION = {"open": 0, "solid": 1, "water": 2}

# NES background palette entries are 6-bit colour indices $00-$3F.
MAX_NES_COLOUR = 0x3F

PIXEL_CHARS = {".": 0, "0": 0, "1": 1, "2": 2, "3": 3}


class AssetError(Exception):
    """A malformed authored resource. Always names where the problem is."""


# ----------------------------------------------------------------- tile sheet
def parse_tile_sheet(path: pathlib.Path) -> dict:
    """Parse a .tiles sheet into {name: [8 rows of 8 ints]}, declaration order."""
    if not path.exists():
        raise AssetError(f"{path}: tile sheet not found")
    tiles, name, rows = {}, None, []
    for lineno, raw in enumerate(path.read_text().splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("tile "):
            if name is not None and len(rows) != TILE_PIXELS:
                raise AssetError(
                    f"{path}:{lineno}: tile {name!r} has {len(rows)} rows, "
                    f"expected {TILE_PIXELS}")
            name = line[5:].strip()
            if not name:
                raise AssetError(f"{path}:{lineno}: `tile` with no name")
            if name in tiles:
                raise AssetError(f"{path}:{lineno}: duplicate tile {name!r}")
            tiles[name] = None
            rows = []
            continue
        if name is None:
            raise AssetError(f"{path}:{lineno}: pixel data before any `tile`")
        if len(line) != TILE_PIXELS:
            raise AssetError(
                f"{path}:{lineno}: tile {name!r} row is {len(line)} characters, "
                f"expected {TILE_PIXELS}")
        try:
            rows.append([PIXEL_CHARS[c] for c in line])
        except KeyError as exc:
            raise AssetError(
                f"{path}:{lineno}: tile {name!r} uses {exc.args[0]!r}; only "
                f"{''.join(sorted(PIXEL_CHARS))} are colour indices") from None
        if len(rows) == TILE_PIXELS:
            tiles[name] = rows
    if name is not None and tiles.get(name) is None:
        raise AssetError(f"{path}: tile {name!r} ends with {len(rows)} rows, "
                         f"expected {TILE_PIXELS}")
    if not tiles:
        raise AssetError(f"{path}: no tiles defined")
    return tiles


def encode_tile(rows: list) -> bytes:
    """8x8 colour indices -> 16 bytes of NES 2-bitplane pattern data.

    Plane 0 holds bit 0 of each pixel for all eight rows, then plane 1 holds
    bit 1. That is the hardware layout, not a convention of this project:
    https://www.nesdev.org/wiki/PPU_pattern_tables (read 2026-12-06).
    """
    plane0, plane1 = bytearray(8), bytearray(8)
    for y, row in enumerate(rows):
        b0 = b1 = 0
        for x, value in enumerate(row):
            bit = 7 - x
            b0 |= (value & 1) << bit
            b1 |= ((value >> 1) & 1) << bit
        plane0[y], plane1[y] = b0, b1
    return bytes(plane0 + plane1)


# -------------------------------------------------------------------- tileset
def load_tileset(root: pathlib.Path, name: str) -> dict:
    path = root / "tilesets" / f"{name}.json"
    if not path.exists():
        raise AssetError(f"{path}: tileset not found")
    ts = json.loads(path.read_text())
    ts["_path"] = str(path)
    ts["_name"] = name
    return ts


def validate_tileset(ts: dict, tiles: dict) -> None:
    where = ts["_path"]

    if ts.get("version") != 1:
        raise AssetError(f"{where}: tileset version {ts.get('version')!r}, "
                         f"this engine revision implements version 1")

    palettes = ts.get("palettes") or []
    if len(palettes) != PALETTE_COUNT:
        raise AssetError(f"{where}: {len(palettes)} palettes, expected "
                         f"exactly {PALETTE_COUNT}")
    backdrop = None
    for i, pal in enumerate(palettes):
        colours = pal.get("colours") or []
        if len(colours) != PALETTE_SIZE:
            raise AssetError(f"{where}: palette {i} has {len(colours)} "
                             f"colours, expected {PALETTE_SIZE}")
        for j, c in enumerate(colours):
            try:
                value = int(str(c), 16)
            except ValueError:
                raise AssetError(f"{where}: palette {i} colour {j} is {c!r}, "
                                 f"expected a hex NES colour index") from None
            if not 0 <= value <= MAX_NES_COLOUR:
                raise AssetError(
                    f"{where}: palette {i} colour {j} is ${value:02X}; the NES "
                    f"background palette only has $00-${MAX_NES_COLOUR:02X}")
        # Real hardware has ONE backdrop colour shared by every background
        # palette. Authoring four different ones would silently render as four
        # copies of whichever was written last.
        if backdrop is None:
            backdrop = colours[0]
        elif str(colours[0]).upper() != str(backdrop).upper():
            raise AssetError(
                f"{where}: palette {i} entry 0 is {colours[0]!r} but palette 0 "
                f"entry 0 is {backdrop!r}. Entry 0 is the shared backdrop and "
                f"must be identical in all four palettes.")

    tile_names = ts.get("tiles") or []
    if not tile_names:
        raise AssetError(f"{where}: no tiles listed")
    if len(tile_names) > MAX_TILES:
        raise AssetError(f"{where}: {len(tile_names)} tiles, the pattern table "
                         f"holds at most {MAX_TILES}")
    if len(set(tile_names)) != len(tile_names):
        dupes = sorted({n for n in tile_names if tile_names.count(n) > 1})
        raise AssetError(f"{where}: tile listed more than once: "
                         f"{', '.join(dupes)}")
    for n in tile_names:
        if n not in tiles:
            raise AssetError(f"{where}: tile {n!r} is listed but not defined "
                             f"in {ts.get('tile_sheet')!r}")
    unused = [n for n in tiles if n not in tile_names]
    if unused:
        # Not fatal: a sheet may hold work in progress. But say so, because an
        # artist who draws a tile and forgets to list it sees nothing on screen.
        print(f"note: {where}: {len(unused)} tile(s) drawn but not listed, so "
              f"not in the ROM: {', '.join(sorted(unused))}", file=sys.stderr)

    metatiles = ts.get("metatiles") or []
    if not metatiles:
        raise AssetError(f"{where}: no metatiles defined")
    if len(metatiles) > MAX_METATILES:
        raise AssetError(f"{where}: {len(metatiles)} metatiles, the map format "
                         f"indexes at most {MAX_METATILES}")
    seen = set()
    for i, mt in enumerate(metatiles):
        name = mt.get("name")
        if not name:
            raise AssetError(f"{where}: metatile {i} has no name")
        if name in seen:
            raise AssetError(f"{where}: duplicate metatile {name!r}")
        seen.add(name)
        quad = mt.get("tiles") or []
        if len(quad) != 4:
            raise AssetError(f"{where}: metatile {name!r} lists {len(quad)} "
                             f"tiles, expected 4 (tl, tr, bl, br)")
        for t in quad:
            if t not in tile_names:
                raise AssetError(f"{where}: metatile {name!r} references tile "
                                 f"{t!r}, which the tileset does not list")
        pal = mt.get("palette")
        if not isinstance(pal, int) or not 0 <= pal < PALETTE_COUNT:
            raise AssetError(f"{where}: metatile {name!r} palette is {pal!r}, "
                             f"expected 0-{PALETTE_COUNT - 1}")
        terrain = TERRAIN_ALIASES.get(mt.get("terrain"), mt.get("terrain"))
        if terrain not in TERRAIN:
            raise AssetError(f"{where}: metatile {name!r} terrain is "
                             f"{mt.get('terrain')!r}; known: "
                             f"{', '.join(sorted(set(TERRAIN) | set(TERRAIN_ALIASES)))}")
        if mt.get("collision") not in COLLISION:
            raise AssetError(f"{where}: metatile {name!r} collision is "
                             f"{mt.get('collision')!r}; known: "
                             f"{', '.join(sorted(COLLISION))}")


def encode_metatile_flags(mt: dict) -> int:
    terrain = TERRAIN_ALIASES.get(mt["terrain"], mt["terrain"])
    return ((mt["palette"] & 0x03)
            | ((TERRAIN[terrain] & 0x07) << 2)
            | ((COLLISION[mt["collision"]] & 0x03) << 5))
    # bit 7 stays 0: reserved for an animated-tile flag, which M1-A does not
    # implement. Reserving one bit costs nothing; reserving a whole byte for
    # properties nothing reads would be the speculative abstraction the
    # project's own rules forbid.


# ----------------------------------------------------------------------- maps
def load_map(root: pathlib.Path, name: str) -> dict:
    path = root / "maps" / f"{name}.json"
    if not path.exists():
        raise AssetError(f"{path}: map not found")
    m = json.loads(path.read_text())
    m["_path"] = str(path)
    m["_name"] = name
    return m


def validate_map(m: dict, ts: dict, limits: dict) -> list:
    """Validate and return the decoded metatile index grid, row-major."""
    where = m["_path"]
    mt_names = [mt["name"] for mt in ts["metatiles"]]
    mt_index = {n: i for i, n in enumerate(mt_names)}
    mt_palette = {n: ts["metatiles"][i]["palette"] for n, i in mt_index.items()}

    width, height = m.get("width"), m.get("height")
    for label, value, cap in (("width", width, limits["max_map_width_metatiles"]),
                              ("height", height, limits["max_map_height_metatiles"])):
        if not isinstance(value, int) or value < 1:
            raise AssetError(f"{where}: {label} is {value!r}, expected a "
                             f"positive integer")
        if value > cap:
            raise AssetError(f"{where}: {label} is {value}, the map format "
                             f"supports at most {cap}")

    rows = m.get("rows") or []
    if len(rows) != height:
        raise AssetError(f"{where}: {len(rows)} rows declared but height is "
                         f"{height}")
    legend = m.get("legend") or {}
    if not legend:
        raise AssetError(f"{where}: no legend")
    for ch, mtname in sorted(legend.items()):
        if len(ch) != 1:
            raise AssetError(f"{where}: legend key {ch!r} is not one character")
        if mtname not in mt_index:
            raise AssetError(f"{where}: legend maps {ch!r} to metatile "
                             f"{mtname!r}, which tileset {ts['_name']!r} does "
                             f"not define")

    grid = []
    for y, row in enumerate(rows):
        if len(row) != width:
            raise AssetError(f"{where}: row {y} is {len(row)} characters but "
                             f"width is {width}")
        out = []
        for x, ch in enumerate(row):
            if ch not in legend:
                raise AssetError(f"{where}: row {y} column {x} is {ch!r}, "
                                 f"which the legend does not define")
            out.append(mt_index[legend[ch]])
        grid.append(out)

    # ---- the 2x2 palette rule -------------------------------------------
    # One NES attribute byte selects the background palette for a 32x32 pixel
    # area, which is 2x2 metatiles. Four metatiles sharing an attribute cell
    # must therefore agree on their palette, or one of them renders with
    # another's colours. The renderer resolves a conflict by taking the
    # top-left metatile's palette, but a map that RELIES on that is a map whose
    # colours are an accident, so it is rejected here instead.
    conflicts = []
    for by in range(0, height, 2):
        for bx in range(0, width, 2):
            cell = []
            for dy in (0, 1):
                for dx in (0, 1):
                    y, x = by + dy, bx + dx
                    if y < height and x < width:
                        cell.append((x, y, mt_names[grid[y][x]]))
            pals = {mt_palette[n] for _, _, n in cell}
            if len(pals) > 1:
                detail = ", ".join(f"({x},{y}) {n} -> palette {mt_palette[n]}"
                                   for x, y, n in cell)
                conflicts.append(
                    f"  attribute cell at metatile ({bx},{by}): {detail}")
    if conflicts:
        raise AssetError(
            f"{where}: {len(conflicts)} attribute cell(s) contain more than one "
            f"palette. An NES attribute byte covers 2x2 metatiles, so all four "
            f"must share a palette. Align the terrain change to an even "
            f"metatile boundary, or give the metatiles a common palette.\n"
            + "\n".join(conflicts[:12])
            + ("\n  ..." if len(conflicts) > 12 else ""))

    if m.get("tileset") != ts["_name"]:
        raise AssetError(f"{where}: declares tileset {m.get('tileset')!r} but "
                         f"was compiled against {ts['_name']!r}")
    pal = m.get("palette")
    if not isinstance(pal, int) or not 0 <= pal < PALETTE_COUNT:
        raise AssetError(f"{where}: palette is {pal!r}, expected "
                         f"0-{PALETTE_COUNT - 1}")

    view = m.get("init_view") or [0, 0]
    if len(view) != 2 or not all(isinstance(v, int) for v in view):
        raise AssetError(f"{where}: init_view is {view!r}, expected [x, y]")
    vx, vy = view
    vw, vh = limits["viewport_metatiles_x"], limits["viewport_metatiles_y"]
    if not 0 <= vx <= max(0, width - vw) or not 0 <= vy <= max(0, height - vh):
        raise AssetError(
            f"{where}: init_view {view} would show metatiles outside the map. "
            f"A {width}x{height} map with a {vw}x{vh} viewport allows "
            f"x 0-{max(0, width - vw)}, y 0-{max(0, height - vh)}.")
    # The attribute grid is anchored to the nametable, so a view origin on an
    # odd metatile would shift every attribute cell by half a cell and break
    # the palette guarantee the 2x2 rule just established.
    if vx % 2 or vy % 2:
        raise AssetError(f"{where}: init_view {view} must be on an even "
                         f"metatile boundary; see WORLD_RENDERER.md on "
                         f"attribute alignment")

    encoded = width * height + 2 * height + 16
    if encoded > limits["max_map_encoded_bytes"]:
        raise AssetError(
            f"{where}: encodes to {encoded} bytes (header 16 + row table "
            f"{2 * height} + data {width * height}), over the "
            f"{limits['max_map_encoded_bytes']}-byte budget for one PRG bank")
    return grid


# ------------------------------------------------------------------- emission
def asm_bytes(values, per_line=16) -> list:
    out = []
    for i in range(0, len(values), per_line):
        chunk = ", ".join(f"${v:02X}" for v in values[i:i + per_line])
        out.append(f"        .byte {chunk}")
    return out


def emit_tileset_inc(ts: dict, tile_names: list) -> str:
    metatiles = ts["metatiles"]
    n = len(metatiles)
    lines = [
        "; GENERATED FILE -- do not edit.",
        "; Produced by tools/gen_world_assets.py from "
        f"{ts['_path']}.",
        ";",
        "; Linked into PRG bank 0 at $8000. The engine maps bank 0 into window A",
        "; and reads these tables directly, so every label below is a real",
        "; $8000-range address and a metatile lookup is one indexed load.",
        ";",
        "; Structure of arrays, not array of structures: `lda mt_tile_tl,x` needs",
        "; no multiply, where a 5-byte record would need one on a CPU that has no",
        "; multiply instruction.",
        "",
        '.include "world.inc"',
        "",
        '.segment "RESTILE"',
        "",
        ".export world_tileset_header, world_palettes",
        ".export mt_tile_tl, mt_tile_tr, mt_tile_bl, mt_tile_br, mt_flags",
        "",
        "world_tileset_header:",
        "        .byte $54, $53              ; 'T','S'",
        f"        .byte {ts['version']}                      ; format version",
        f"        .byte {n}                     ; metatile count",
        f"        .byte {len(tile_names)}                     ; tile count",
        "        .byte $00, $00, $00         ; reserved -> 8-byte header",
        "",
        "; Four background palettes, four entries each. Entry 0 is the shared",
        "; backdrop and is identical in all four, as the hardware requires.",
        "world_palettes:",
    ]
    for pal in ts["palettes"]:
        vals = [int(str(c), 16) for c in pal["colours"]]
        lines.append(f"        .byte {', '.join(f'${v:02X}' for v in vals)}"
                     f"   ; {pal.get('name', '')}")
    lines.append("")

    index_of = {name: i for i, name in enumerate(tile_names)}
    for label, slot in (("mt_tile_tl", 0), ("mt_tile_tr", 1),
                        ("mt_tile_bl", 2), ("mt_tile_br", 3)):
        lines.append(f"{label}:")
        lines += asm_bytes([index_of[mt["tiles"][slot]] for mt in metatiles])
        lines.append("")
    lines.append("; bits 0-1 palette, 2-4 terrain class, 5-6 collision, 7 reserved")
    lines.append("mt_flags:")
    lines += asm_bytes([encode_metatile_flags(mt) for mt in metatiles])
    lines.append("")
    return "\n".join(lines) + "\n"


def emit_maps_inc(maps: list) -> str:
    lines = [
        "; GENERATED FILE -- do not edit.",
        "; Produced by tools/gen_world_assets.py.",
        ";",
        "; Linked into PRG bank 1 at $A000. The engine maps bank 1 into window B,",
        "; so these labels are real $A000-range addresses.",
        ";",
        "; Each map is a 16-byte header, a row pointer table, then one byte per",
        "; metatile row by row. Random access to metatile (x, y) is:",
        ";     ptr = row_table[y]  (two indexed loads)",
        ";     index = ptr[x]      (one indexed load)",
        "; No multiply, and no part of the map is ever copied into RAM. The row",
        "; table is also the seam where row compression can be introduced later",
        "; without the renderer changing: it only ever asks for a row.",
        "",
        '.include "world.inc"',
        "",
        '.segment "RESMAP"',
        "",
        ".export world_map_table, world_map_count",
        "",
        "; One pointer per map, indexed by map id.",
        "world_map_table:",
    ]
    for m in maps:
        lines.append(f"        .addr map_{m['_name']}")
    lines.append("")
    lines.append(f"world_map_count = {len(maps)}")
    lines.append("")

    for m in maps:
        name, grid = m["_name"], m["_grid"]
        w, h = m["width"], m["height"]
        vx, vy = m.get("init_view", [0, 0])
        lines += [
            f"; ---- {name}: {w}x{h} metatiles, "
            f"{w * 16}x{h * 16} pixels, {w * h} bytes of data ----",
            f"map_{name}:",
            "        .byte $4D, $50              ; 'M','P'",
            f"        .byte {m.get('version', 1)}                      ; format version",
            f"        .byte {m['id']}                      ; map id",
            f"        .byte {w}                     ; width in metatiles",
            f"        .byte {h}                     ; height in metatiles",
            "        .byte 0                      ; tileset id",
            f"        .byte {m['palette']}                      ; palette id",
            f"        .byte {vx}                      ; initial view x",
            f"        .byte {vy}                      ; initial view y",
            "        .byte 0                      ; flags",
            "        .byte 0                      ; reserved",
            f"        .addr map_{name}_rows        ; row pointer table",
            "        .byte 0, 0                   ; reserved -> 16-byte header",
            "",
            f"map_{name}_rows:",
        ]
        for y in range(h):
            lines.append(f"        .addr map_{name}_r{y}")
        lines.append("")
        for y in range(h):
            lines.append(f"map_{name}_r{y}:")
            lines += asm_bytes(grid[y])
        lines.append("")
    return "\n".join(lines) + "\n"


def emit_defs_inc(ts: dict, maps: list, limits: dict) -> str:
    mt_names = [mt["name"] for mt in ts["metatiles"]]
    lines = [
        "; GENERATED FILE -- do not edit.",
        "; Produced by tools/gen_world_assets.py.",
        ";",
        "; Assembly-time constants describing the compiled resource set. The",
        "; engine includes this instead of hardcoding counts, so a different",
        "; resource set needs no engine change.",
        "",
        f"WORLD_MAP_COUNT       = {len(maps)}",
        f"WORLD_METATILE_COUNT  = {len(ts['metatiles'])}",
        f"WORLD_TILE_COUNT      = {len(ts['tiles'])}",
        f"WORLD_TILESET_VERSION = {ts['version']}",
        f"WORLD_MAP_VERSION     = {limits['map_format_version']}",
        f"VIEW_MT_W             = {limits['viewport_metatiles_x']}",
        f"VIEW_MT_H             = {limits['viewport_metatiles_y']}",
        "",
        "; Map ids, for the demonstration selector. These are the only place a",
        "; map NAME appears in anything the ROM consumes, and they are generated",
        "; from the authored resource set rather than written into engine source.",
    ]
    for m in maps:
        lines.append(f"MAP_ID_{m['_name'].upper():<14}= {m['id']}")
    lines.append("")
    lines.append("; Metatile indices, for reference when reading map data.")
    for i, n in enumerate(mt_names):
        lines.append(f"; {i:3d}  {n}")
    lines.append("")
    return "\n".join(lines) + "\n"


def build_chr(ts: dict, tiles: dict, chr_bytes: int) -> bytes:
    data = bytearray()
    for name in ts["tiles"]:
        data += encode_tile(tiles[name])
    background = BACKGROUND_UNITS * CHR_UNIT_BYTES
    if len(data) > background:
        raise AssetError(
            f"{ts['_path']}: {len(ts['tiles'])} tiles encode to {len(data)} "
            f"bytes, over the {background}-byte background pattern table "
            f"(CHR units 0-{BACKGROUND_UNITS - 1})")
    data += bytes(background - len(data))
    data += bytes(chr_bytes - len(data))
    return bytes(data)


def write_if_changed(path: pathlib.Path, data) -> None:
    """Write only on change, so make does not relink a ROM that cannot differ."""
    path.parent.mkdir(parents=True, exist_ok=True)
    binary = isinstance(data, (bytes, bytearray))
    if path.exists():
        old = path.read_bytes() if binary else path.read_text()
        if old == data:
            return
    path.write_bytes(data) if binary else path.write_text(data)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--resource-root", default=None,
                    help="overrides the config's world.resource_root; this is "
                         "the seam for an external game repository")
    ap.add_argument("--out", required=True)
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args()

    cfg = json.loads(pathlib.Path(a.config).read_text())
    limits = cfg["world"]
    root = pathlib.Path(a.resource_root or limits["resource_root"])
    out = pathlib.Path(a.out)

    if not root.is_dir():
        print(f"error: resource root {root} does not exist", file=sys.stderr)
        return 1

    try:
        tileset_names = sorted(p.stem for p in (root / "tilesets").glob("*.json"))
        if len(tileset_names) != 1:
            raise AssetError(
                f"{root}/tilesets: found {len(tileset_names)} tilesets "
                f"({', '.join(tileset_names) or 'none'}); M1-A compiles exactly "
                f"one active tileset")
        ts = load_tileset(root, tileset_names[0])
        tiles = parse_tile_sheet(root / ts["tile_sheet"])
        validate_tileset(ts, tiles)

        map_names = sorted(p.stem for p in (root / "maps").glob("*.json"))
        if not map_names:
            raise AssetError(f"{root}/maps: no maps found")
        maps = [load_map(root, n) for n in map_names]
        # Map id defines the runtime order, and must be dense from 0 so the
        # table can be indexed directly.
        maps.sort(key=lambda m: m["id"])
        for expected, m in enumerate(maps):
            if m["id"] != expected:
                raise AssetError(
                    f"{m['_path']}: map ids must be dense from 0 so the map "
                    f"table can be indexed by id; expected {expected}, found "
                    f"{m['id']}")
        for m in maps:
            m["_grid"] = validate_map(m, ts, limits)

        chr_data = build_chr(ts, tiles, cfg["chr_rom_bytes"])
    except AssetError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    write_if_changed(out / "world_chr.bin", chr_data)
    write_if_changed(out / "world_tileset.inc", emit_tileset_inc(ts, ts["tiles"]))
    write_if_changed(out / "world_maps.inc", emit_maps_inc(maps))
    write_if_changed(out / "world_defs.inc", emit_defs_inc(ts, maps, limits))

    if not a.quiet:
        tile_bytes = len(ts["tiles"]) * TILE_BYTES
        print(f"world resources from {root}")
        print(f"  tileset {ts['_name']}: {len(ts['tiles'])} tiles "
              f"({tile_bytes} bytes of CHR), "
              f"{len(ts['metatiles'])} metatiles "
              f"({len(ts['metatiles']) * 5} bytes of tables)")
        for m in maps:
            encoded = m["width"] * m["height"] + 2 * m["height"] + 16
            screens = (m["width"] / limits["viewport_metatiles_x"]) * \
                      (m["height"] / limits["viewport_metatiles_y"])
            print(f"  map {m['id']} {m['_name']}: "
                  f"{m['width']}x{m['height']} metatiles, "
                  f"{m['width'] * 16}x{m['height'] * 16} px, "
                  f"{encoded} bytes, {screens:.2f} screens")
    return 0


if __name__ == "__main__":
    sys.exit(main())
