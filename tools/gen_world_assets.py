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
import collections
import json
import pathlib
import sys

TILE_BYTES = 16          # 8x8 pixels, 2 bitplanes
TILE_PIXELS = 8
PALETTE_COUNT = 4
PALETTE_SIZE = 4
CHR_UNIT_BYTES = 1024
BACKGROUND_UNITS = 4     # CHR units 0-3 are the background pattern table

# ---------------------------------------------------------------------------
# M2-B PRODUCTION TEXT. Assignment 018 §3 approves this allocation.
#
# The font goes at background tile index 128, which is byte 2048 of the
# background pattern table -- the FIRST BYTE OF CHR UNIT 2, and therefore the
# first byte of MMC3 R1's window at PPU $0800-$0FFF.
#
# THAT PLACEMENT IS NOT ARBITRARY AND IT IS WHY THE FONT IS STABLE ACROSS THE
# WATER ANIMATION. `build_chr` copies only the 2 KiB R0 window -- units 0-1 --
# into each animation bank, and R1 never changes. Font bytes in units 2-3 are
# therefore not part of any animation bank, and stability across banks 0, 8,
# 10 and 12 follows by construction rather than by inspection.
#
# The artwork is the DIAGNOSTIC FONT, reused unchanged: §3 asks for that where
# practical, and it is entirely practical -- the glyphs are already authored,
# already validated and already proven by the whole M0 suite.
FONT_TILE_BASE = 128            # background tile index of the first glyph
#: 020-E.1 §2's HIGHLIGHT font: the same glyphs in colour 2 instead of colour
#: 1, so the active party member's name can be a different colour without any
#: attribute byte changing. 63 glyphs at 191..253 of R1's window, which has 65
#: tiles free after the normal font -- two spare.
FONT_TILE_ALT_BASE = 191
FONT_FIRST_CHAR = 32            # ASCII of the first glyph
FONT_LAST_CHAR = 94             # ASCII of the last
#: ASCII 95 ('_') has no glyph in the diagnostic font and gains none here.
FONT_UNSUPPORTED_SUBSTITUTE = 32    # unsupported characters render as space


def load_font():
    """The diagnostic 5x7 font, as {ascii: 16-byte tile}.

    IMPORTED FROM assets/diagnostics/font5x7.py, which is the diagnostic
    ROM's own source of truth. §3 requires the diagnostic ROM's original font
    ENCODING be preserved, and reading the same module rather than copying the
    artwork is what guarantees that: there is one set of glyphs and both ROMs
    draw the same shapes.

    What differs between the two ROMs is only the TILE INDEX a character maps
    to -- 0-based in the diagnostic ROM, FONT_TILE_BASE-based here.
    """
    import importlib.util
    path = pathlib.Path(__file__).resolve().parent.parent \
        / "assets" / "diagnostics" / "font5x7.py"
    spec = importlib.util.spec_from_file_location("font5x7", path)
    font = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(font)
    font.validate()
    if (font.FIRST_CHAR, font.LAST_CHAR) != (FONT_FIRST_CHAR, FONT_LAST_CHAR):
        raise AssetError(
            f"{path}: the diagnostic font covers ASCII {font.FIRST_CHAR}.."
            f"{font.LAST_CHAR} and the production renderer is built for "
            f"{FONT_FIRST_CHAR}..{FONT_LAST_CHAR}. Changing the repertoire "
            f"needs world_text.inc and wtext.s updated together.")
    glyphs = {c: font.glyph_tile(chr(c))
              for c in range(font.FIRST_CHAR, font.LAST_CHAR + 1)}
    span = FONT_TILE_BASE + len(glyphs)
    if span > 256:
        raise AssetError(
            f"the font needs tiles {FONT_TILE_BASE}..{span - 1}, past 255")
    return glyphs


# ---------------------------------------------------------------------------
# M1-E animated terrain. Assignment 014 §3 approves this allocation and the
# non-contiguous sequence it implies.
#
# MMC3 CHR mode 0 gives the background pattern table TWO 2 KiB windows: R0 at
# PPU $0000-$07FF and R1 at $0800-$0FFF. Every authored background tile lives
# inside R0's window -- 39 tiles, 624 of 2,048 bytes -- so one animation frame
# is one 2 KiB bank and animating is one write to R0.
#
# R0 AND R1 IGNORE BIT 0 OF THEIR VALUE, so a bank value must be an EVEN unit
# number. Units 2-3 are R1's window and units 4-7 are the sprite set and its
# reservation, so the sequence SKIPS them: 0, 8, 10, 12. It is not an
# arithmetic progression and the runtime must not treat it as one.
WATER_BANKS = (0, 8, 10, 12)
#: Units a water bank may never select: R1's window and the sprite region.
WATER_RESERVED_UNITS = frozenset(range(2, 8))
#: Cadences the runtime's single-AND change test can express.
WATER_PERIODS = (8, 16, 32, 64)
MAX_WATER_FRAMES = len(WATER_BANKS)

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

# ---- sprites (M1-B) ---------------------------------------------------------
# A metasprite is 16x16 pixels: four native 8x8 sprites. The PPU can draw 8x16
# sprites instead, which would halve the OAM entries, but it is a GLOBAL mode
# bit -- every sprite on screen becomes 8x16 -- so choosing it for the player
# would constrain every later sprite in the game. Four 8x8 sprites per
# character is the conventional answer and it keeps the mode bit free.
SPRITE_PIXELS = 16
SPRITE_TILES = 4         # tiles per 16x16 frame: TL, TR, BL, BR
SPRITE_FACINGS = 4       # down, up, left, right -- the order the engine indexes
SPRITE_POSES = 3         # stand, step_a, step_b
SPRITE_FRAMES = SPRITE_FACINGS * SPRITE_POSES
# CHR units 0-3 are the background pattern table at PPU $0000-$0FFF; the sprite
# pattern table is $1000-$1FFF, which the MMC3 fills from units 4-7 through
# registers R2-R5. The player set goes in unit 4, reached through R2.
SPRITE_FIRST_UNIT = 4
SPRITE_UNITS = 4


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


# -------------------------------------------------------------- sprite sheet
def parse_sprite_sheet(path: pathlib.Path) -> dict:
    """Parse a .sprites sheet into {name: [16 rows of 16 ints]}, in order.

    Authored as whole 16x16 frames rather than as four 8x8 tiles, because a
    character drawn in quarters is a character nobody can see while drawing it.
    The split into native tiles happens in encode_sprite_frame.
    """
    if not path.exists():
        raise AssetError(f"{path}: sprite sheet not found")
    frames, name, rows = {}, None, []
    for lineno, raw in enumerate(path.read_text().splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("frame "):
            if name is not None and len(rows) != SPRITE_PIXELS:
                raise AssetError(
                    f"{path}:{lineno}: frame {name!r} has {len(rows)} rows, "
                    f"expected {SPRITE_PIXELS}")
            name = line[6:].strip()
            if not name:
                raise AssetError(f"{path}:{lineno}: `frame` with no name")
            if name in frames:
                raise AssetError(f"{path}:{lineno}: duplicate frame {name!r}")
            frames[name] = None
            rows = []
            continue
        if name is None:
            raise AssetError(f"{path}:{lineno}: pixel data before any `frame`")
        if len(line) != SPRITE_PIXELS:
            raise AssetError(
                f"{path}:{lineno}: frame {name!r} row is {len(line)} "
                f"characters, expected {SPRITE_PIXELS}")
        try:
            rows.append([PIXEL_CHARS[c] for c in line])
        except KeyError as exc:
            raise AssetError(
                f"{path}:{lineno}: frame {name!r} uses {exc.args[0]!r}; only "
                f"{''.join(sorted(PIXEL_CHARS))} are colour indices") from None
        if len(rows) == SPRITE_PIXELS:
            frames[name] = rows
    if name is not None and frames.get(name) is None:
        raise AssetError(f"{path}: frame {name!r} ends with {len(rows)} rows, "
                         f"expected {SPRITE_PIXELS}")
    if not frames:
        raise AssetError(f"{path}: no frames defined")
    return frames


def encode_sprite_frame(rows: list) -> bytes:
    """One 16x16 frame -> 64 bytes: four 8x8 tiles, TL, TR, BL, BR.

    That order is the engine's contract, not a convention of this file: the
    metasprite renderer adds 0, 1, 2 and 3 to the frame's first tile index and
    places the results at pixel offsets (0,0), (8,0), (0,8) and (8,8).
    """
    out = bytearray()
    for quadrant in range(SPRITE_TILES):
        top = (quadrant // 2) * TILE_PIXELS
        left = (quadrant % 2) * TILE_PIXELS
        tile = [row[left:left + TILE_PIXELS]
                for row in rows[top:top + TILE_PIXELS]]
        out += encode_tile(tile)
    return bytes(out)


def load_sprite_set(root: pathlib.Path, name: str) -> dict:
    path = root / "sprites" / f"{name}.json"
    if not path.exists():
        raise AssetError(f"{path}: sprite set not found")
    ss = json.loads(path.read_text())
    ss["_path"] = str(path)
    ss["_name"] = name
    return ss


def sprite_frame_order(ss: dict) -> list:
    """The twelve frame names in the order the engine indexes them.

    frame = facing * SPRITE_POSES + pose. Derived from the declared facings and
    poses rather than from the sheet's declaration order, so reordering the
    sheet cannot silently reassign which artwork a direction uses.
    """
    return [f"{facing}_{pose}"
            for facing in ss["facings"] for pose in ss["poses"]]


def validate_sprite_set(ss: dict, frames: dict) -> list:
    """Check a sprite set and return its frame names in engine index order."""
    where = ss["_path"]

    facings = ss.get("facings") or []
    poses = ss.get("poses") or []
    if facings != ["down", "up", "left", "right"]:
        raise AssetError(
            f"{where}: facings are {facings!r}. The engine computes a frame "
            f"index as facing * {SPRITE_POSES} + pose and its direction "
            f"constants are DIR_DOWN 0, DIR_UP 1, DIR_LEFT 2, DIR_RIGHT 3, so "
            f"this list must be exactly ['down', 'up', 'left', 'right']")
    if len(poses) != SPRITE_POSES:
        raise AssetError(f"{where}: {len(poses)} poses, expected "
                         f"{SPRITE_POSES} (a standing frame and two walk "
                         f"frames)")
    if poses[0] != "stand":
        raise AssetError(f"{where}: pose 0 is {poses[0]!r}; it must be "
                         f"'stand', because the animation controller selects "
                         f"pose 0 whenever the player is not moving")

    palette = ss.get("palette") or []
    if len(palette) != PALETTE_SIZE:
        raise AssetError(f"{where}: sprite palette has {len(palette)} "
                         f"colours, expected {PALETTE_SIZE}")
    for i, c in enumerate(palette):
        try:
            value = int(str(c), 16)
        except ValueError:
            raise AssetError(f"{where}: palette colour {i} is {c!r}, expected "
                             f"a hex NES colour index") from None
        if not 0 <= value <= MAX_NES_COLOUR:
            raise AssetError(
                f"{where}: palette colour {i} is ${value:02X}; the NES palette "
                f"only has $00-${MAX_NES_COLOUR:02X}")

    unit = ss.get("chr_unit")
    if not isinstance(unit, int) or \
            not SPRITE_FIRST_UNIT <= unit < SPRITE_FIRST_UNIT + SPRITE_UNITS:
        raise AssetError(
            f"{where}: chr_unit is {unit!r}. Sprite patterns live at PPU "
            f"$1000-$1FFF, which the MMC3 fills from CHR units "
            f"{SPRITE_FIRST_UNIT}-{SPRITE_FIRST_UNIT + SPRITE_UNITS - 1}; a "
            f"lower unit would put the player in the BACKGROUND pattern table "
            f"and overwrite the tileset")

    order = sprite_frame_order(ss)
    missing = [n for n in order if n not in frames]
    if missing:
        raise AssetError(
            f"{where}: the sheet {ss.get('sheet')!r} does not define "
            f"{', '.join(missing)}. Four facings x {SPRITE_POSES} poses means "
            f"{SPRITE_FRAMES} frames and the engine indexes all of them, so a "
            f"missing one is a direction that would draw whatever follows it "
            f"in CHR")
    extra = [n for n in frames if n not in order]
    if extra:
        print(f"warning: {ss.get('sheet')}: {len(extra)} frame(s) not used by "
              f"any facing and pose: {', '.join(sorted(extra))}",
              file=sys.stderr)

    encoded = len(order) * SPRITE_TILES * TILE_BYTES
    if encoded > CHR_UNIT_BYTES:
        raise AssetError(
            f"{where}: {len(order)} frames encode to {encoded} bytes, over the "
            f"{CHR_UNIT_BYTES}-byte CHR unit {unit}")
    return order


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
    # Animation replacements are DELIBERATELY unlisted -- listing one would
    # consume a background tile index and shift every index above it. They are
    # not "drawn and forgotten", so they must not be reported as such.
    anim_names = set()
    for frame in ((ts.get("animation") or {}).get("frames") or []):
        if isinstance(frame, dict):
            anim_names.update(v for k, v in frame.items()
                              if not k.startswith("$"))
    unused = [n for n in tiles
              if n not in tile_names and n not in anim_names]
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


def load_water_animation(ts: dict, tiles: dict) -> dict:
    """Validate the optional water animation and resolve it to byte patches.

    Assignment 014 §4. Returns `None` when the tileset declares no animation,
    which is the STATIC BUILD -- §4 requires it preserved as a comparison and
    rollback baseline, and removing the `animation` block restores the CHR
    image byte for byte.

    -> {"period": int, "frames": [ {tile_index: encoded_bytes} ], "banks": []}
    """
    where = ts["_path"]
    anim = ts.get("animation")
    if anim is None:
        return None

    frames = anim.get("frames")
    if not isinstance(frames, list) or len(frames) < 2:
        raise AssetError(f"{where}: animation needs a list of at least two "
                         f"frames; got {frames!r}")
    # THE ALLOCATION CHECK COMES FIRST, deliberately. Exceeding the approved
    # CHR banks is an ARCHITECTURAL limit; not being a power of two is a
    # runtime one. Reporting the wrong one of those sends the author to the
    # wrong conversation.
    if len(frames) > MAX_WATER_FRAMES:
        raise AssetError(
            f"{where}: {len(frames)} animation frames, but only "
            f"{MAX_WATER_FRAMES} CHR banks are allocated "
            f"({', '.join(str(b) for b in WATER_BANKS)}). Adding a frame means "
            f"allocating another 2 KiB-aligned bank pair, which is an "
            f"architectural decision rather than an authoring one.")
    if len(frames) not in (2, 4):
        raise AssetError(
            f"{where}: {len(frames)} animation frames; the runtime selects "
            f"the frame with a single AND over a shifted frame counter, so "
            f"the count must be 2 or 4")

    period = anim.get("period")
    if period not in WATER_PERIODS:
        raise AssetError(
            f"{where}: animation period {period!r}; the runtime's change test "
            f"is a single AND, so the period must be one of "
            f"{', '.join(str(x) for x in WATER_PERIODS)}")

    if frames[0]:
        raise AssetError(
            f"{where}: animation frame 0 substitutes {sorted(frames[0])}; it "
            f"must be EMPTY. Frame 0 is the tiles exactly as listed, which is "
            f"what makes removing the animation block a byte-identical "
            f"rollback.")

    tile_names = list(ts["tiles"])
    index_of = {n: i for i, n in enumerate(tile_names)}

    # CONSISTENT FRAME COUNTS: every frame after 0 must substitute the SAME
    # set of tiles. A frame that forgot one would animate two tiles out of
    # three and read as a glitch rather than as motion.
    animated = None
    for i, frame in enumerate(frames[1:], 1):
        if not isinstance(frame, dict) or not frame:
            raise AssetError(f"{where}: animation frame {i} is {frame!r}, "
                             f"expected a non-empty substitution map")
        keys = frozenset(k for k in frame if not k.startswith("$"))
        if animated is None:
            animated = keys
        elif keys != animated:
            raise AssetError(
                f"{where}: animation frame {i} substitutes {sorted(keys)} but "
                f"frame 1 substitutes {sorted(animated)}; every frame must "
                f"substitute the same tiles")

    for name in sorted(animated):
        if name not in index_of:
            raise AssetError(f"{where}: animation substitutes {name!r}, which "
                             f"is not a listed tile")

    patches = [{}]
    for i, frame in enumerate(frames[1:], 1):
        patch = {}
        for name in sorted(animated):
            repl = frame[name]
            if repl not in tiles:
                raise AssetError(
                    f"{where}: animation frame {i} maps {name!r} to "
                    f"{repl!r}, which is not drawn in "
                    f"{ts.get('tile_sheet')!r}")
            # STABLE TILE INDICES: a replacement must NOT be a listed tile.
            # Listing it would consume an index and shift every index above
            # it, which §3 forbids.
            if repl in index_of:
                raise AssetError(
                    f"{where}: animation replacement {repl!r} is also in the "
                    f"`tiles` list. A replacement must exist only in the tile "
                    f"sheet, or it consumes a background tile index and "
                    f"shifts every index above it.")
            patch[index_of[name]] = encode_tile(tiles[repl])
        patches.append(patch)

    banks = list(WATER_BANKS[:len(frames)])
    for b in banks:
        if b % 2:
            raise AssetError(
                f"{where}: animation bank {b} is odd; R0 ignores bit 0 of its "
                f"value, so a 2 KiB bank must start on an even unit")
        if b in WATER_RESERVED_UNITS or (b + 1) in WATER_RESERVED_UNITS:
            raise AssetError(
                f"{where}: animation bank {b} covers units {b}-{b + 1}, which "
                f"overlaps the reserved units "
                f"{sorted(WATER_RESERVED_UNITS)} -- R1's window and the "
                f"sprite set")

    return {"period": period, "frames": patches, "banks": banks,
            "animated": sorted(animated),
            "indices": sorted(index_of[n] for n in animated)}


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
# ---------------------------------------------------------- map format 3
#
# THE HEADER IS 20 BYTES AND IS DECLARED HERE RATHER THAN COUNTED BY HAND.
# Format 2 emitted 18 bytes while its validator and its own comment said 16;
# the two trailing padding bytes existed and nothing knew about them.
# Format 3 uses them, declares the size, and the engine's MAP_OFF_* constants
# are asserted against these in tests/test_host_world.py.
#
#   0,1  magic 'M','P'        10    flags
#   2    format version       11    reserved
#   3    map id               12,13 row table pointer
#   4    width                14    spawn metatile x
#   5    height               15    spawn metatile y
#   6    tileset id           16,17 TRANSITION LIST POINTER  (format 3)
#   7    palette id           18    TRANSITION COUNT         (format 3)
#   8    initial view x       19    reserved
#   9    initial view y       20,21 NPC LIST POINTER         (format 4)
#                             22    NPC COUNT                (format 4)
#
# FORMAT 4 ADDS THREE BYTES AND THE HEADER IS TWENTY-THREE. Format 3 had no
# spare left -- byte 19 is the last of the two bytes format 2 emitted without
# accounting for them, and the transition list already claimed 16-18. There is
# one authoritative definition of this size, here, and world_defs.inc is
# emitted from it; `world.inc` deliberately does NOT declare it, because that
# was the sixth duplicated-constant defect in this project.
MAP_HEADER_BYTES = 23

# A TRANSITION IS SIX BYTES, ONE FIELD EACH, NO BIT PACKING. §5 forbids
# packing merely to preserve a previous size, and a packed facing would save
# one byte per connection against a handful of connections per map.
#
#   0 trigger metatile x      3 destination metatile x
#   1 trigger metatile y      4 destination metatile y
#   2 destination map id      5 destination facing (DIR_*)
TRANSITION_BYTES = 6

# THE LENGTH CONTRACT IS A COUNT, NOT A TERMINATOR. §5 requires it be
# explicit and validated. A count is checked once before the scan rather than
# on every record, and a corrupt count is bounded by this maximum instead of
# running off the end of the bank. A terminator sentinel would have to be a
# coordinate value no trigger could use, and every coordinate is usable.
MAX_TRANSITIONS_PER_MAP = 16

# ---- map format 4: map-authored production NPCs ----
#
# A SEVEN-BYTE RECORD, ONE FIELD EACH, NO BIT PACKING. Assignment 010's
# architecture approval §2 approves this width and forbids unnecessary
# packing; the free low bits of the flags byte would have saved one byte per
# NPC against a few dozen in the whole demonstration, and ROM is at about
# 14.6 KiB of 512.
#
#   0 metatile x (ABSOLUTE)   4 behaviour classification (ENT_BEH_*)
#   1 metatile y (ABSOLUTE)   5 persistent entity flags (ENT_F_*)
#   2 initial facing (DIR_*)  6 interaction id, RESERVED and unused
#   3 appearance / frame set
#
# ABSOLUTE, NOT SPAWN-RELATIVE, and that is the point of a separate record
# type. The benchmark's ENT_DEF_* record stores a SIGNED OFFSET FROM THE MAP'S
# SPAWN so that one synthetic population can follow the selector onto any map.
# Production NPCs belong to one map at one place. Making one field mean
# "absolute" to one consumer and "offset" to another would be worse than
# having two record types, so the two formats stay distinct and each has one
# authoritative definition.
NPC_BYTES = 7

# Two bytes per map in `world_map_table`, which lives in the same bank as the
# maps themselves and is therefore part of the bank's budget. It was missing
# from every size figure this tool produced before M1-F.
MAP_TABLE_ENTRY_BYTES = 2


def map_encoded_bytes(m: dict) -> dict:
    """What one compiled map occupies in the RESMAP bank, part by part.

    THE ONE DEFINITION. Assignment 015-A §6 asks for the encoded-size
    accounting to be reconciled against what the emitter actually writes, and
    there were THREE disagreeing arithmetics before this function existed:

      * `validate_map`'s budget check counted header + row table + tile data
        + transitions, and NOT NPC records -- so a map could pass the budget
        check and then overflow the bank by seven bytes per authored NPC;
      * the console report in `main` used a literal 16 for the header, which
        has been 23 since map format 4. Every reported figure was seven bytes
        low, and the village's was 42 low once its six NPC records are
        counted;
      * `emit_maps_inc`'s header comment said "a 16-byte header" for the same
        stale reason.

    Nothing was BROKEN by that: the engine reaches the row table through the
    pointer at offset 12 rather than by header size, and the real bank
    occupancy is whatever `ld65` lays out. What was broken was the REPORTING,
    and a budget check that understates a size is a check that can pass a map
    the bank cannot hold.

    `_npcs` is the validated list and is absent until `validate_npcs` has run,
    so the authored `npcs` key is the fallback -- the count is the same.
    """
    w, h = m["width"], m["height"]
    npcs = m.get("_npcs")
    if npcs is None:
        npcs = m.get("npcs") or []
    parts = {
        "header": MAP_HEADER_BYTES,
        "row_table": 2 * h,
        "tile_data": w * h,
        "transitions": len(m.get("transitions") or []) * TRANSITION_BYTES,
        "npcs": len(npcs) * NPC_BYTES,
    }
    parts["total"] = sum(parts.values())
    return parts


def encoded_breakdown(parts: dict) -> str:
    """The breakdown as one line, for an error message or a report."""
    return (f"header {parts['header']} + row table {parts['row_table']} + "
            f"tile data {parts['tile_data']} + transitions "
            f"{parts['transitions']} + NPC records {parts['npcs']}")

# THE SUPPORTED PRODUCTION CAPACITY: how many NPCs one map may author.
# ENT_MAX in world.inc must equal this, and a host test asserts it rather
# than trusting the comment.
#
# This is a POLICY limit, not a format limit, and the two are deliberately
# different numbers -- see MAX_NPCS_PER_MAP below. The supported production
# activation policy is instantiate-all: every authored NPC is resident for
# the life of the scene. A map authoring more than the table holds would need
# the BOUNDED ACTIVATION TIER, which is implemented but NOT production
# qualified -- it misses frame deadlines during row streaming
# (M1D2_REPORT.md §6) -- so the compiler refuses such a map outright.
NPC_MAX_ACTIVE = 8

# THE FORMAT'S REPRESENTATIONAL CAPACITY: how many records the resource can
# express and the runtime can safely bound a scan over. DISTINCT FROM THE
# SUPPORTED PRODUCTION CAPACITY above, and kept distinct on purpose.
#
# Nothing authorable reaches this today -- the production safeguard refuses
# anything over NPC_MAX_ACTIVE first -- but the format keeps the headroom so
# that qualifying bounded activation later needs no format change, and so the
# runtime's count guard in npc_read_header has a meaningful bound to clamp a
# corrupt count against.
MAX_NPCS_PER_MAP = 32

# THE VERIFIED PACING ENVELOPE, in metatiles, measured rather than reasoned.
#
# A first estimate read the pacing timer as continuous movement: the timer is
# MOVE_STEP_FRAMES * 4 = 64 frames, which at one pixel per frame looked like
# four metatiles. THAT WAS WRONG, and the architect caught it. `behaviour`
# runs only for an IDLE entity, so the timer is an idle WAIT between single
# steps: when it expires the entity reverses and starts ONE
# MOVE_STEP_FRAMES step. Direction strictly alternates on every expiry -- the
# code flips bit 0 of the facing, or picks LEFT/UP from a perpendicular facing
# -- so a pacer oscillates locally instead of traversing.
#
# Measured excursion is recorded in M1D2_INVESTIGATION.md §12 and this
# constant is set conservatively above it. A blocked step still resets the
# timer, which is how an entity beside an obstacle can drift slightly further
# than a single tile.
PACE_ENVELOPE_METATILES = 3

# How many NPC metasprite bands may overlap ONE scanline. The NES draws
# eight sprites per scanline; a 16x16 metasprite contributes two to each
# of its sixteen lines, so four metasprites reach the limit and THE PLAYER
# IS ONE OF THEM. This is a constraint on scanline COVERAGE, not a cap on
# the total rendered population: the hardware renders more than three NPCs
# happily when their bands do not overlap.
NPC_SCANLINE_NPCS = 3

# THE ACTIVATION WINDOW, in metatiles beyond the viewport. These must match
# NPC_ACTIVATE_MARGIN and NPC_RETAIN_MARGIN in world.inc, which the runtime
# asserts against the generated copies rather than trusting this comment.
#
# THE CAPACITY CHECK USES THE RETENTION MARGIN, NOT THE ACTIVATION MARGIN: a
# retained NPC keeps its slot out to the wider boundary, so counting only what
# is newly eligible would under-count exactly the case that overflows.
NPC_ACTIVATE_MARGIN = 2
NPC_RETAIN_MARGIN = 4

# Behaviour names, as authored, and their ENT_BEH_* values. ONLY THE
# CLASSIFICATIONS THE RUNTIME ALREADY IMPLEMENTS: assignment 010 §16 excludes
# advanced behaviour, so an authored map cannot ask for one that does not
# exist. A host test asserts these against world.inc.
BEHAVIOURS = {"still": 0, "anim": 1, "pace_h": 2, "pace_v": 3}

# Which behaviours move, and along which axis. The compiler needs this to
# expand an NPC's authored tile into the envelope its metasprite can occupy.
BEHAVIOUR_MOVES = {"still": None, "anim": None, "pace_h": "x", "pace_v": "y"}

# Authored entity flags and their ENT_F_* bits. ACTIVE, VISIBLE and DRAWN are
# RUNTIME bits the engine owns per frame and are deliberately NOT authorable:
# authoring ENT_F_ACTIVE would let a map claim a slot the activation policy
# is responsible for.
NPC_FLAGS = {"solid": 0x40}

# Facing names, as authored. These must agree with DIR_* in world.inc, which
# a host test asserts rather than trusting this comment.
FACINGS = {"down": 0, "up": 1, "left": 2, "right": 3}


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

    width, height = m.get("width"), m.get("height")
    vw = limits["viewport_metatiles_x"]
    vh = limits["viewport_metatiles_y"]
    for label, value, cap, floor in (
            ("width", width, limits["max_map_width_metatiles"], vw),
            ("height", height, limits["max_map_height_metatiles"], vh)):
        if not isinstance(value, int) or value < 1:
            raise AssetError(f"{where}: {label} is {value!r}, expected a "
                             f"positive integer")
        # ---- THE MINIMUM IS THE VIEWPORT. Assignment 015-A §5. -----------
        # A map smaller than the screen is not supported: `camera_limits`
        # floors cam_max at zero, so the viewport would extend past the map
        # and the renderer would fill the remainder from `column_metatile`'s
        # blank path -- which is also how the M1-E-A boundary defect got its
        # palette. The engine does no padding, centering or special
        # sub-viewport rendering and none is authorised, so the compiler
        # refuses the map instead of letting it render undefined.
        if value < floor:
            raise AssetError(
                f"{where}: {label} is {value} metatiles, below the viewport's "
                f"{floor}. THE MINIMUM SUPPORTED MAP IS {vw} x {vh} "
                f"METATILES -- exactly one screen. A smaller map would leave "
                f"the viewport extending past the map edge, which the engine "
                f"does not pad, center or otherwise handle. Author the map at "
                f"least {vw} x {vh}.")
        if value > cap:
            raise AssetError(
                f"{where}: {label} is {value}, the engine supports at most "
                f"{cap}."
                + (" Every map-row lookup indexes the row-pointer table with "
                   "`asl a` on the 8-bit accumulator and reads `(ptr), y`, so "
                   "only 128 two-byte entries are reachable: row 128 would "
                   "alias row 0. The bounds check against map_height does not "
                   "prevent that -- it only rejects rows past the end of the "
                   "map. See config/engine-demo.json's "
                   "$max_map_height_note."
                   if label == "height" else ""))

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

    # NO PALETTE RESTRICTION IS CHECKED HERE, AND THERE MUST NOT BE ONE.
    #
    # M1-A rejected any map whose aligned 2x2 block of metatiles contained more
    # than one palette, on the stated grounds that "an NES attribute byte
    # covers 2x2 metatiles, so all four must share a palette". That is false.
    # An attribute byte is divided into four independent 2-bit fields, one per
    # 16x16 metatile:
    #
    #   value = (BR << 6) | (BL << 4) | (TR << 2) | TL
    #
    # https://www.nesdev.org/wiki/PPU_attribute_tables (read 2026-12-06)
    #
    # So every metatile may use any of the four background palettes, and the
    # renderer writes each metatile's own field. The check was an engine
    # simplification imposed on map authors as if it were a hardware law; see
    # docs/milestones/M1A_ERRATUM.md. Re-adding it would silently take the
    # capability away again, which is why this comment is here rather than a
    # blank line.

    if m.get("tileset") != ts["_name"]:
        raise AssetError(f"{where}: declares tileset {m.get('tileset')!r} but "
                         f"was compiled against {ts['_name']!r}")
    pal = m.get("palette")
    if not isinstance(pal, int) or not 0 <= pal < PALETTE_COUNT:
        raise AssetError(f"{where}: palette is {pal!r}, expected "
                         f"0-{PALETTE_COUNT - 1}")

    # ---- the spawn (map format 2) --------------------------------------
    # M1-B placed the player at the centre of the fixed viewport. With a
    # camera there is no viewport to centre on, so the map declares where the
    # player starts -- and the pipeline checks that the player can actually
    # STAND there. The first M1-C build reused init_view as a spawn and put
    # the player inside a tree in the corner of every map, unable to move in
    # any direction. A validated spawn makes that a build failure rather than
    # a demonstration nobody can play.
    spawn = m.get("spawn")
    if spawn is None:
        raise AssetError(
            f"{where}: no spawn. A map must declare where the player starts, "
            f"as \"spawn\": [x, y] in metatiles")
    if len(spawn) != 2 or not all(isinstance(v, int) for v in spawn):
        raise AssetError(f"{where}: spawn is {spawn!r}, expected [x, y]")
    sx, sy = spawn
    if not 0 <= sx < width or not 0 <= sy < height:
        raise AssetError(
            f"{where}: spawn {spawn} is outside the {width}x{height} map")
    spawn_name = mt_names[grid[sy][sx]]
    spawn_mt = ts["metatiles"][grid[sy][sx]]
    collision = COLLISION[TERRAIN_ALIASES.get(spawn_mt["collision"],
                                              spawn_mt["collision"])] \
        if spawn_mt["collision"] in TERRAIN_ALIASES else \
        COLLISION[spawn_mt["collision"]]
    if collision != COLLISION["open"]:
        raise AssetError(
            f"{where}: spawn {spawn} is metatile {spawn_name!r}, whose "
            f"collision class is {spawn_mt['collision']!r}. The player would "
            f"start inside it and be unable to move")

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

    # THROUGH `map_encoded_bytes`, which is the one definition and is the
    # only arithmetic that counts NPC records. Two earlier versions of this
    # check were wrong: the first used a literal 16 for a header the emitter
    # wrote 18 bytes of, and the second counted a 23-byte header but no NPC
    # records at all -- so a map could pass here and overflow the bank by
    # seven bytes per authored NPC.
    parts = map_encoded_bytes(m)
    if parts["total"] > limits["max_map_encoded_bytes"]:
        raise AssetError(
            f"{where}: encodes to {parts['total']} bytes "
            f"({encoded_breakdown(parts)}), over the "
            f"{limits['max_map_encoded_bytes']}-byte budget for ONE map. "
            f"THIS IS THE PER-MAP LIMIT, not the bank's: the whole map set "
            f"plus the map table must also fit one "
            f"PRG bank, which is checked separately once every map is "
            f"validated. Reduce the map's dimensions, or split it into "
            f"connected maps joined by transitions.")
    return grid




def _collision_of(ts: dict, grid, x: int, y: int) -> int:
    """The collision class of the metatile at (x, y) in `grid`."""
    mt = ts["metatiles"][grid[y][x]]
    name = TERRAIN_ALIASES.get(mt["collision"], mt["collision"])
    return COLLISION[name]


def _npc_envelope(npc: dict, m: dict = None, ts: dict = None) -> tuple:
    """The metatile rectangle an NPC's body can occupy, inclusive.

    DERIVED FROM TERRAIN, NOT FROM A SAMPLED RADIUS. Assignment 011's final
    review §4: "The measured three-metatile pacing radius must not be relied
    upon as a guaranteed displacement bound... Use static terrain boundaries
    rather than sampled excursion to establish a safe displacement envelope."

    WHY THE OLD RADIUS WAS UNSOUND. `behaviour` commits the reversed facing
    before calling `can_step`, so the attempted direction alternates whether
    or not the step succeeds. A refused step leaves the position unchanged
    while the direction still flips, so the pair of attempts that would have
    cancelled out instead nets one metatile: a refusal SHIFTS the oscillation
    window. PACE_ENVELOPE_METATILES is the measured excursion of an
    unobstructed pacer -- M1-D.3 measured it going from 1 to 2 under
    sustained blocking -- and it bounds nothing once steps can be refused.

    WHAT DOES BOUND IT, soundly and statically: `can_step` tests terrain
    before anything else, so a pacer can NEVER enter a metatile whose
    collision class is not open. Its reachable set along its movement axis is
    therefore the maximal contiguous run of open metatiles containing its
    authored tile. Other solid entities only ever reduce that set, so
    ignoring them is conservative in the safe direction.

    With `m` and `ts` omitted this falls back to the authored tile alone,
    which is correct for `still` and `anim` and deliberately refuses to guess
    for a pacer.
    """
    x, y = npc["at"]
    axis = BEHAVIOUR_MOVES[npc["behaviour"]]
    if axis is None:
        return (x, y, x, y)
    if m is None or ts is None:
        raise AssetError(
            f"_npc_envelope was asked for a {npc['behaviour']} NPC's "
            f"envelope without the map and tileset needed to derive it from "
            f"terrain. A radius-based guess is not a bound; see §4 of "
            f"assignment 011's final review")

    grid = m["_grid"]

    def open_at(px, py):
        if not (0 <= px < m["width"] and 0 <= py < m["height"]):
            return False
        return _collision_of(ts, grid, px, py) == COLLISION["open"]

    if axis == "x":
        lo = hi = x
        while open_at(lo - 1, y):
            lo -= 1
        while open_at(hi + 1, y):
            hi += 1
        return (lo, y, hi, y)

    lo = hi = y
    while open_at(x, lo - 1):
        lo -= 1
    while open_at(x, hi + 1):
        hi += 1
    return (x, lo, x, hi)


def _npc_scanlines(npc: dict, m: dict = None, ts: dict = None) -> tuple:
    """(first, last) screen scanline an NPC's metasprite can cover.

    A metasprite is 16 pixels tall, so an NPC on metatile row y covers
    y*16 .. y*16+15, widened by the TERRAIN-REACHABLE SEGMENT when it paces
    vertically -- §4 requires that a drifting vertical pacer not invalidate
    the scanline estimate, and the old radius could be exceeded.

    Map-relative, which is what matters: two NPCs can only contend for a
    scanline if their map-relative bands overlap, whatever the camera does.
    """
    _x0, y0, _x1, y1 = _npc_envelope(npc, m, ts)
    return (y0 * 16, y1 * 16 + 15)


def validate_npcs(maps: list, ts: dict, limits: dict,
                  sprite_names: list, allow_bounded: bool = False) -> None:
    """Every §6 check for map-authored NPC definitions.

    A malformed NPC is a BUILD FAILURE. The runtime has no way to recover
    from an NPC inside a wall or a behaviour classification that does not
    exist, and §6 forbids silently truncating an authored population.
    """
    mt_names = [mt["name"] for mt in ts["metatiles"]]
    known_fields = {"at", "facing", "appearance", "behaviour", "flags",
                    "interact", "name", "note", "$comment"}

    for m in maps:
        where = m["_path"]
        npcs = m.get("npcs")
        if npcs is None:
            m["_npcs"] = []
            continue
        if not isinstance(npcs, list):
            raise AssetError(f"{where}: npcs is {npcs!r}, expected a list")
        if len(npcs) > MAX_NPCS_PER_MAP:
            raise AssetError(
                f"{where}: {len(npcs)} NPC definitions, over the "
                f"{MAX_NPCS_PER_MAP} this format supports. The population is "
                f"NOT truncated: that would ship a map missing NPCs its "
                f"author wrote down")

        # ---- THE PRODUCTION SAFEGUARD ----
        # The supported production activation policy is INSTANTIATE-ALL: every
        # authored NPC is resident for the life of the scene, which is why a
        # map may not author more than the slot table holds.
        #
        # A larger population would need the bounded activation tier. That
        # tier is implemented and NOT PRODUCTION QUALIFIED: it misses frame
        # deadlines during row streaming. Refusing the map here is what keeps
        # an author from reaching it by accident, and it is a refusal rather
        # than a truncation because shipping a map missing NPCs its author
        # wrote down would be worse.
        if len(npcs) > NPC_MAX_ACTIVE and not allow_bounded:
            raise AssetError(
                f"{where}: {len(npcs)} authored NPCs, over the "
                f"{NPC_MAX_ACTIVE} this engine supports per map.\n"
                f"\n"
                f"  The supported production policy instantiates every "
                f"authored NPC for the life of the scene, so a map may author "
                f"at most {NPC_MAX_ACTIVE}.\n"
                f"\n"
                f"  A larger population would need BOUNDED ACTIVATION, which "
                f"this engine implements but has NOT QUALIFIED: it misses "
                f"frame deadlines during row streaming. See "
                f"docs/milestones/M1D2_REPORT.md section 6.\n"
                f"\n"
                f"  Remove {len(npcs) - NPC_MAX_ACTIVE} NPC(s) from this map, "
                f"or move some to a connected map. The population is NOT "
                f"truncated automatically: a map silently missing NPCs you "
                f"wrote down would be worse than this error.\n"
                f"\n"
                f"  (The resource FORMAT can represent up to "
                f"{MAX_NPCS_PER_MAP} records per map; that is a different "
                f"limit, kept so qualifying bounded activation later needs no "
                f"format change.)")

        seen_names, seen_tiles, out = {}, {}, []
        for n, npc in enumerate(npcs):
            at = f"{where}: npcs[{n}]"
            if not isinstance(npc, dict):
                raise AssetError(f"{at}: expected an object, found {npc!r}")
            unknown = set(npc) - known_fields
            if unknown:
                raise AssetError(
                    f"{at}: unknown field(s) {sorted(unknown)}. A misspelled "
                    f"field would be silently ignored and the NPC would not "
                    f"be what it says")

            # ---- position ----
            pos = npc.get("at")
            if (not isinstance(pos, list) or len(pos) != 2
                    or not all(isinstance(v, int) for v in pos)):
                raise AssetError(f"{at}: \"at\" is {pos!r}, expected "
                                 f"[x, y] in metatiles")
            px, py = pos
            if not 0 <= px < m["width"] or not 0 <= py < m["height"]:
                raise AssetError(
                    f"{at}: position {pos} is outside the "
                    f"{m['width']}x{m['height']} map {m['_name']!r}")
            if _collision_of(ts, m["_grid"], px, py) != COLLISION["open"]:
                raise AssetError(
                    f"{at}: position {pos} is metatile "
                    f"{mt_names[m['_grid'][py][px]]!r}, whose collision class "
                    f"is not open. The NPC would stand inside terrain it "
                    f"cannot leave -- the same failure a bad spawn causes")
            if tuple(pos) in seen_tiles:
                raise AssetError(
                    f"{at}: position {pos} is already used by "
                    f"npcs[{seen_tiles[tuple(pos)]}]. Two NPCs on one "
                    f"metatile overlap exactly and one is invisible")
            seen_tiles[tuple(pos)] = n

            # ---- symbolic identity, if authored ----
            # §3: resolved at build time; the COMPILED identity is the index.
            label = npc.get("name")
            if label is not None:
                if not isinstance(label, str) or not label:
                    raise AssetError(f"{at}: \"name\" is {label!r}, "
                                     f"expected a non-empty string")
                if label in seen_names:
                    raise AssetError(
                        f"{at}: name {label!r} is already used by "
                        f"npcs[{seen_names[label]}] in this map. An authored "
                        f"identity must be unique within its map")
                seen_names[label] = n

            # ---- facing ----
            face = npc.get("facing", "down")
            if face not in FACINGS:
                raise AssetError(f"{at}: facing {face!r} is not one of "
                                 f"{sorted(FACINGS)}")

            # ---- appearance, resolved to a frame-set index ----
            look = npc.get("appearance", sprite_names[0])
            if look not in sprite_names:
                raise AssetError(
                    f"{at}: appearance {look!r} is not a compiled sprite "
                    f"set. Known: {sorted(sprite_names)}")

            # ---- behaviour ----
            beh = npc.get("behaviour", "still")
            if beh not in BEHAVIOURS:
                raise AssetError(
                    f"{at}: behaviour {beh!r} is not one the runtime "
                    f"implements. Supported: {sorted(BEHAVIOURS)}")

            # ---- flags ----
            flags = npc.get("flags") or []
            if not isinstance(flags, list):
                raise AssetError(f"{at}: flags is {flags!r}, expected a list")
            bits = 0
            for f in flags:
                if f not in NPC_FLAGS:
                    raise AssetError(
                        f"{at}: flag {f!r} is not authorable. Supported: "
                        f"{sorted(NPC_FLAGS)}. ACTIVE, VISIBLE and DRAWN are "
                        f"runtime bits the engine owns per frame")
                bits |= NPC_FLAGS[f]

            # ---- reserved interaction id ----
            inter = npc.get("interact", 0)
            if not isinstance(inter, int) or not 0 <= inter <= 255:
                raise AssetError(
                    f"{at}: interact is {inter!r}, expected 0..255. It is "
                    f"reserved and carried but unused this milestone")

            out.append({
                "index": n, "name": label, "at": [px, py],
                "facing": face, "appearance": look,
                "appearance_id": sprite_names.index(look),
                "behaviour": beh, "flag_bits": bits, "interact": inter,
                "note": npc.get("note", ""),
            })
        m["_npcs"] = out

    _validate_npc_capacity(maps, limits, ts)
    # The retention-window sweep above is the EXPERIMENTAL tier's check.
    # It stays reachable so an isolated development test can exercise it,
    # and in production it can no longer be the binding constraint: the
    # safeguard refuses anything over NPC_MAX_ACTIVE before it runs.
    _validate_npc_placement(maps, ts)


def _protected_tiles(m: dict, maps: list) -> dict:
    """The tiles on `m` that movement must never be permanently denied.

    -> {(x, y): "what it is"}. Assignment 011's approval §7 names them: the
    player's spawn tile, every transition trigger on this map, and every
    DESTINATION ENTRY tile -- which belongs to this map but is authored in
    whichever map points here, so it has to be gathered across all maps
    rather than read off this one.
    """
    out = {tuple(m["spawn"]): "the player's spawn tile"}
    for tr in m.get("_transitions") or []:
        out.setdefault(tuple(tr["at"]), f"a transition trigger to "
                                        f"{tr['to_name']!r}")
    for other in maps:
        for tr in other.get("_transitions") or []:
            if tr["to_id"] == m["id"]:
                out.setdefault(tuple(tr["enter"]),
                               f"the entry tile arrived at from "
                               f"{other['_name']!r}")
    return out


def _npc_is_solid(npc: dict) -> bool:
    return bool(npc["flag_bits"] & NPC_FLAGS["solid"])


def _npc_moves(npc: dict) -> bool:
    return BEHAVIOUR_MOVES[npc["behaviour"]] is not None


def _validate_npc_placement(maps: list, ts: dict) -> None:
    """Refuse an authored population that could obstruct an essential tile
    or disconnect an essential route. Approval §7, revised by the final
    review's §4.

    TWO KINDS OF SOLID OBSTACLE, and the difference is WHERE rather than
    WHETHER:

      A `still` or `anim` NPC never moves, so it occupies exactly its
        authored tile, for the whole life of the scene.

      A PACER OCCUPIES ONE TILE OF ITS TERRAIN-REACHABLE SEGMENT, and which
        one is not predictable. `behaviour` commits the reversed facing
        before testing can_step, so a refused step shifts its oscillation
        window instead of cancelling out; and a pacer pinned between the
        player and a wall has no legal step either way and stands still
        until the player moves. M1-D.3 measured both effects.

    SO A PACER IS NOT ASSUMED TO VACATE ANYTHING -- the final review's §4 is
    explicit about that, and an earlier version of this validator said the
    opposite. Every tile of a solid pacer's segment is treated as possibly
    occupied, for essential-tile protection and for route connectivity
    alike.

    THE SEGMENT COMES FROM TERRAIN, NOT FROM A RADIUS. `can_step` tests
    terrain first, so a pacer can never cross a metatile whose collision
    class is not open: its reachable set along its axis is the maximal
    contiguous open run containing its authored tile. That is a static,
    sound bound. `PACE_ENVELOPE_METATILES` is a measured excursion and is
    deliberately no longer consulted here.

    NON-SOLID NPCs ARE NOT OBSTACLES. §7 and §4 both say so. They are still
    refused if authored exactly ON a protected tile, because a figure
    standing in a doorway the player walks straight through is a
    presentation defect -- a separate rejection, with a separate message,
    for a separate reason.
    """
    for m in maps:
        npcs = m.get("_npcs") or []
        if not npcs:
            continue
        where, name = m["_path"], m["_name"]
        protected = _protected_tiles(m, maps)

        # ---- 1. obstruction of a protected tile ----
        for npc in npcs:
            x0, y0, x1, y1 = _npc_envelope(npc, m, ts)
            label = (f"npcs[{npc['index']}]"
                     f"{' ' + repr(npc['name']) if npc['name'] else ''}")
            if not _npc_is_solid(npc):
                hit = protected.get(tuple(npc["at"]))
                if hit:
                    raise AssetError(
                        f"{where}: {label} is non-solid but is authored on "
                        f"{npc['at']}, which is {hit}. It would NOT block "
                        f"movement -- a non-solid NPC obstructs nothing -- "
                        f"but the player would walk through a figure "
                        f"standing in the doorway. Move it one metatile; "
                        f"this is a presentation rejection, not a collision "
                        f"one")
                continue
            for tile, what in sorted(protected.items()):
                tx, ty = tile
                if not (x0 <= tx <= x1 and y0 <= ty <= y1):
                    continue
                if not _npc_moves(npc):
                    raise AssetError(
                        f"{where}: {label} is a SOLID {npc['behaviour']} NPC "
                        f"on {npc['at']}, which is {what}. It never moves, "
                        f"so it would block that tile for the whole life of "
                        f"the scene -- the player could not spawn there, or "
                        f"could not reach the door, or would arrive on top "
                        f"of it. Move the NPC or move the tile")
                raise AssetError(
                    f"{where}: {label} is a SOLID {npc['behaviour']} NPC "
                    f"whose TERRAIN-REACHABLE SEGMENT "
                    f"({x0},{y0})..({x1},{y1}) covers {tile}, which is "
                    f"{what}.\n"
                    f"\n"
                    f"  A PACER CANNOT BE ASSUMED TO VACATE. `behaviour` "
                    f"commits the reversed facing before testing can_step, "
                    f"so a refused step shifts its oscillation window "
                    f"instead of cancelling out -- and a pacer pinned "
                    f"between the player and a wall has no legal step in "
                    f"either direction and stays put. It could therefore be "
                    f"standing on that tile when the player needs it.\n"
                    f"\n"
                    f"  THE SEGMENT IS BOUNDED BY TERRAIN, NOT BY "
                    f"PACE_ENVELOPE_METATILES ({PACE_ENVELOPE_METATILES}), "
                    f"which is a measured excursion and bounds nothing once "
                    f"steps can be refused. Move this NPC to a row or "
                    f"column where terrain confines it clear of every spawn "
                    f"tile, transition trigger and destination entry tile.")

        # ---- 2. essential-route connectivity ----
        #
        # A PACER CANNOT BE ASSUMED TO VACATE. §4 of assignment 011's final
        # review is explicit: "Moving NPCs cannot be assumed to vacate a tile
        # merely because their behavior classification is PACE or PACE_V."
        # M1-D.3 measured why -- a pacer pushed against the map edge with the
        # player on the other side has no legal step in either direction and
        # stands there until the player moves. A pinned pacer is a permanent
        # obstacle wherever in its segment it happens to be.
        #
        # So the obstacle set is the union of:
        #   * every solid still/anim NPC's tile, which never moves; and
        #   * every solid pacer's whole TERRAIN-REACHABLE SEGMENT.
        #
        # Removing the whole segment rather than one tile at a time is both
        # simpler AND sounder: a single pacer in a one-wide corridor blocks it
        # wherever it sits, so the answers agree there, and the union also
        # covers two pacers pinned at once, which a one-at-a-time check would
        # miss. §4 says a conservative restriction is acceptable.
        blocked = set()
        for npc in npcs:
            if not _npc_is_solid(npc):
                continue
            x0, y0, x1, y1 = _npc_envelope(npc, m, ts)
            for bx in range(x0, x1 + 1):
                for by in range(y0, y1 + 1):
                    blocked.add((bx, by))
        if not blocked:
            continue
        grid = m["_grid"]
        open_tiles = {
            (x, y)
            for y in range(m["height"]) for x in range(m["width"])
            if _collision_of(ts, grid, x, y) == COLLISION["open"]
        }
        origin = tuple(m["spawn"])
        before = _flood(open_tiles, origin)
        after = _flood(open_tiles - blocked, origin)
        for tile, what in sorted(protected.items()):
            if tile in after or tile not in open_tiles:
                continue
            if tile not in before:
                continue        # the MAP disconnects it, not the NPCs
            culprits = []
            for npc in npcs:
                if not _npc_is_solid(npc):
                    continue
                x0, y0, x1, y1 = _npc_envelope(npc, m, ts)
                seg = {(bx, by)
                       for bx in range(x0, x1 + 1)
                       for by in range(y0, y1 + 1)}
                if tile in _flood(open_tiles - (blocked - seg), origin):
                    culprits.append(
                        f"npcs[{npc['index']}] at {npc['at']} "
                        f"({npc['behaviour']}, reachable "
                        f"({x0},{y0})..({x1},{y1}))")
            raise AssetError(
                f"{where}: {what} at {tile} is reachable on {name!r}'s "
                f"terrain but NOT once the solid NPCs are placed. An "
                f"essential route must stay open -- a player who cannot "
                f"reach a door cannot finish the map.\n"
                f"\n"
                f"  A PACER COUNTS AS A PERMANENT OBSTACLE ANYWHERE IN ITS "
                f"TERRAIN-REACHABLE SEGMENT, because a pacer pinned between "
                f"the player and a wall has no legal step and stays put. "
                f"The segment is bounded by terrain, not by "
                f"PACE_ENVELOPE_METATILES, which bounds nothing once steps "
                f"can be refused.\n"
                f"\n"
                f"  Removing any one of these would reopen the route: "
                f"{', '.join(culprits) or 'see the solid NPCs on this map'}")

        if origin in blocked:
            offenders = [f"npcs[{n['index']}] at {n['at']} ({n['behaviour']})"
                         for n in npcs if _npc_is_solid(n)
                         and origin in _segment_of(n, m, ts)]
            raise AssetError(
                f"{where}: the spawn tile {origin} is inside the "
                f"terrain-reachable segment of a solid NPC, so a drifting "
                f"pacer could be standing on it when the scene loads. "
                f"Offender(s): {', '.join(offenders)}")


def _segment_of(npc: dict, m: dict, ts: dict) -> set:
    """Every metatile a solid NPC could occupy, from terrain alone."""
    x0, y0, x1, y1 = _npc_envelope(npc, m, ts)
    return {(x, y)
            for x in range(x0, x1 + 1)
            for y in range(y0, y1 + 1)}


def _flood(free: set, origin: tuple) -> set:
    """Tiles reachable from `origin` within `free`."""
    if origin not in free:
        return set()
    seen = {origin}
    stack = [origin]
    while stack:
        cx, cy = stack.pop()
        for dx, dy in ((0, -1), (0, 1), (-1, 0), (1, 0)):
            n = (cx + dx, cy + dy)
            if n in free and n not in seen:
                seen.add(n)
                stack.append(n)
    return seen


def _cut_tiles(open_tiles: set, origin: tuple, goal: tuple) -> set:
    """Tiles whose individual removal disconnects `goal` from `origin`.

    Used only to name the culprit in an error message, so a quadratic sweep
    over a map of at most 32x30 is the right trade: the author gets told
    which NPC to move instead of being handed a list of every solid one.
    """
    out = set()
    for t in sorted(open_tiles):
        if t in (origin, goal):
            continue
        if goal not in _flood(open_tiles - {t}, origin):
            out.add(t)
    return out


def _validate_npc_capacity(maps: list, limits: dict, ts: dict) -> None:
    """Refuse a map whose activation window could overflow, or whose NPCs
    could contend for one scanline.

    §4 and §6: the activation policy must never have to refuse an ordinary
    authored NPC, and the author must not be able to create a scene the
    hardware cannot draw. Both are checked here, at build time, so
    `npc_refused` stays a diagnostic backstop rather than a normal outcome.
    """
    vw = limits["viewport_metatiles_x"]
    vh = limits["viewport_metatiles_y"]

    for m in maps:
        npcs = m["_npcs"]
        if not npcs:
            continue
        where, name = m["_path"], m["_name"]

        # ---- 1. the activation window, swept over every camera position ----
        # THE RETENTION MARGIN, NOT THE ACTIVATION MARGIN. A retained NPC
        # keeps its slot out to the wider boundary, so counting only what is
        # newly eligible would under-count exactly the case that overflows.
        r = NPC_RETAIN_MARGIN
        worst, worst_at = 0, None
        for cy in range(0, max(1, m["height"] - vh + 1)):
            for cx in range(0, max(1, m["width"] - vw + 1)):
                lo_x, hi_x = cx - r, cx + vw - 1 + r
                lo_y, hi_y = cy - r, cy + vh - 1 + r
                n = 0
                for npc in npcs:
                    x0, y0, x1, y1 = _npc_envelope(npc, m, ts)
                    if x1 >= lo_x and x0 <= hi_x and y1 >= lo_y and y0 <= hi_y:
                        n += 1
                if n > worst:
                    worst, worst_at = n, (cx, cy)
        if worst > NPC_MAX_ACTIVE:
            raise AssetError(
                f"{where}: with the camera at metatile {worst_at}, {worst} "
                f"NPC definitions are inside the retention window "
                f"(viewport + {r} metatiles) but only {NPC_MAX_ACTIVE} slots "
                f"exist. The activation policy would have to refuse an "
                f"ordinary NPC, which §4 does not permit as a gameplay "
                f"outcome. Spread them out or remove one")
        m["_npc_worst_window"] = worst

        # ---- 2. scanline contention ----
        # A 16x16 metasprite puts TWO sprites on each of its sixteen
        # scanlines, so four metasprites reach the hardware's eight-per-line
        # limit -- and the player is one of them. Three NPC bands may overlap
        # a line; a fourth could drop out.
        spans = [(_npc_scanlines(npc, m, ts), npc) for npc in npcs]
        edges = sorted({e for (lo, hi), _ in spans for e in (lo, hi + 1)})
        worst_line, worst_set = 0, []
        for e in edges:
            here = [npc for (lo, hi), npc in spans if lo <= e <= hi]
            if len(here) > worst_line:
                worst_line, worst_set = len(here), here
        if worst_line > NPC_SCANLINE_NPCS:
            who = ", ".join(
                f"npcs[{n['index']}]{' ' + repr(n['name']) if n['name'] else ''}"
                f" at {n['at']} ({n['behaviour']})" for n in worst_set)
            raise AssetError(
                f"{where}: {worst_line} NPCs in {name!r} can cover one "
                f"scanline, over the {NPC_SCANLINE_NPCS} the hardware leaves "
                f"once the player is counted -- a 16x16 metasprite puts two "
                f"sprites on each of its sixteen scanlines and the limit is "
                f"eight per line. Sprites would drop out. The NPCs are: "
                f"{who}.\n"
                f"\n"
                f"  A VERTICALLY PACING NPC COVERS ITS WHOLE "
                f"TERRAIN-REACHABLE COLUMN RUN, not a fixed radius -- "
                f"PACE_ENVELOPE_METATILES is a measured excursion and bounds "
                f"nothing once steps can be refused. A horizontally pacing "
                f"NPC stays on one row, so its band is always 16 scanlines.\n"
                f"\n"
                f"  EVERY RENDERED NPC COUNTS HERE, non-solid ones included: "
                f"a non-solid NPC obstructs nothing but is drawn exactly "
                f"like a solid one.")
        m["_npc_worst_scanline"] = worst_line


def validate_map_bank(maps: list, limits: dict, bank_bytes: int) -> None:
    """THE AGGREGATE LIMIT: every map plus the map table in ONE PRG bank.

    Assignment 015-A §6 asks for rejection diagnostics for individual-map AND
    aggregate-bank overflow. Only the per-map limit existed. A set of maps
    each comfortably inside the 8,000-byte per-map budget could still overflow
    the 8,192-byte bank between them, and the failure would be an `ld65`
    segment-overflow message naming a segment -- which says nothing about
    which map to shrink.

    `world_map_table` lives in RESMAP with the maps, so its two bytes per map
    are part of the budget. They were in no size figure this tool produced
    before M1-F.

    THIS IS THE AUTHORED-DATA CHECK, NOT THE LINK. `ld65` remains the
    authority on what fits, and its layout includes alignment and any other
    RESMAP contributor. This check exists to fail with an author-facing
    message BEFORE the link does, and to be conservative rather than exact:
    it never claims a set fits that the linker would refuse.
    """
    table = len(maps) * MAP_TABLE_ENTRY_BYTES
    rows = [(m["_name"], map_encoded_bytes(m)) for m in maps]
    total = table + sum(p["total"] for _n, p in rows)
    if total <= bank_bytes:
        return
    worst = max(rows, key=lambda r: r[1]["total"])
    detail = ", ".join(f"{n} {p['total']}" for n, p in
                       sorted(rows, key=lambda r: -r[1]["total"]))
    raise AssetError(
        f"the compiled map set needs {total} bytes and one PRG bank holds "
        f"{bank_bytes}. Map table {table} ({MAP_TABLE_ENTRY_BYTES} bytes x "
        f"{len(maps)} maps); per map, largest first: {detail}. The largest is "
        f"{worst[0]} at {worst[1]['total']} ({encoded_breakdown(worst[1])}). "
        f"Every individual map is inside the "
        f"{limits['max_map_encoded_bytes']}-byte per-map budget -- it is the "
        f"TOTAL that does not fit. Remove a map, shrink one, or introduce a "
        f"second resource bank (which needs a runtime change: "
        f"world_map_table carries no bank number).")


def validate_transitions(maps: list, ts: dict, limits: dict) -> None:
    """Every §11 check, across the whole map set.

    A transition that is wrong in any of these ways is a BUILD FAILURE, not a
    runtime surprise: the engine cannot recover sensibly from a destination
    that does not exist or that puts the player inside a wall, and the whole
    point of a compiled resource is that the check happens once, here.
    """
    by_id = {m["id"]: m for m in maps}
    mt_names = [mt["name"] for mt in ts["metatiles"]]

    for m in maps:
        where = m["_path"]
        trans = m.get("transitions")
        if trans is None:
            m["_transitions"] = []
            continue
        if not isinstance(trans, list):
            raise AssetError(f"{where}: transitions is {trans!r}, expected a "
                             f"list")
        if len(trans) > MAX_TRANSITIONS_PER_MAP:
            raise AssetError(
                f"{where}: {len(trans)} transitions, over the "
                f"{MAX_TRANSITIONS_PER_MAP} the runtime count byte and its "
                f"bound allow")

        seen_triggers = {}
        out = []
        for n, tr in enumerate(trans):
            at = f"{where}: transitions[{n}]"
            if not isinstance(tr, dict):
                raise AssetError(f"{at}: expected an object, found {tr!r}")
            unknown = set(tr) - {"at", "to", "enter", "facing", "note",
                                 "$comment"}
            if unknown:
                raise AssetError(
                    f"{at}: unknown field(s) {sorted(unknown)}. A misspelled "
                    f"field would otherwise be silently ignored and the "
                    f"transition would not do what it says")

            # ---- the trigger, in THIS map ----
            trig = tr.get("at")
            if (not isinstance(trig, list) or len(trig) != 2
                    or not all(isinstance(v, int) for v in trig)):
                raise AssetError(f"{at}: \"at\" is {trig!r}, expected "
                                 f"[x, y] in metatiles")
            tx, ty = trig
            if not 0 <= tx < m["width"] or not 0 <= ty < m["height"]:
                raise AssetError(
                    f"{at}: trigger {trig} is outside the "
                    f"{m['width']}x{m['height']} map {m['_name']!r}")
            if _collision_of(ts, m["_grid"], tx, ty) != COLLISION["open"]:
                raise AssetError(
                    f"{at}: trigger {trig} is metatile "
                    f"{mt_names[m['_grid'][ty][tx]]!r}, which the player "
                    f"cannot walk onto -- so the transition could never fire")
            if tuple(trig) in seen_triggers:
                raise AssetError(
                    f"{at}: trigger {trig} is already used by "
                    f"transitions[{seen_triggers[tuple(trig)]}]. Two "
                    f"transitions on one metatile are ambiguous: the runtime "
                    f"scan would always take the first and the second would "
                    f"be dead")
            seen_triggers[tuple(trig)] = n

            # ---- the destination map ----
            to = tr.get("to")
            if isinstance(to, str):
                match = [mm for mm in maps if mm["_name"] == to]
                if not match:
                    raise AssetError(
                        f"{at}: destination map {to!r} does not exist. "
                        f"Known: {sorted(mm['_name'] for mm in maps)}")
                dest = match[0]
            elif isinstance(to, int):
                if to not in by_id:
                    raise AssetError(
                        f"{at}: destination map id {to} does not exist. "
                        f"Known ids: {sorted(by_id)}")
                dest = by_id[to]
            else:
                raise AssetError(f"{at}: \"to\" is {to!r}, expected a map "
                                 f"name or id")

            # ---- the destination coordinate, in THAT map ----
            ent = tr.get("enter")
            if (not isinstance(ent, list) or len(ent) != 2
                    or not all(isinstance(v, int) for v in ent)):
                raise AssetError(f"{at}: \"enter\" is {ent!r}, expected "
                                 f"[x, y] in metatiles")
            ex, ey = ent
            if not 0 <= ex < dest["width"] or not 0 <= ey < dest["height"]:
                raise AssetError(
                    f"{at}: entry {ent} is outside the destination map "
                    f"{dest['_name']!r}, which is "
                    f"{dest['width']}x{dest['height']}")
            if _collision_of(ts, dest["_grid"], ex, ey) != COLLISION["open"]:
                raise AssetError(
                    f"{at}: entry {ent} in {dest['_name']!r} is metatile "
                    f"{mt_names[dest['_grid'][ey][ex]]!r}, whose collision "
                    f"class is not open. The player would arrive inside it "
                    f"and be unable to move -- the same failure a bad spawn "
                    f"causes, and the reason spawns are validated too")

            # ---- the facing ----
            face = tr.get("facing", "down")
            if face not in FACINGS:
                raise AssetError(
                    f"{at}: facing {face!r} is not one of "
                    f"{sorted(FACINGS)}")

            out.append({"at": [tx, ty], "to_id": dest["id"],
                        "to_name": dest["_name"], "enter": [ex, ey],
                        "facing": face, "note": tr.get("note", "")})
        m["_transitions"] = out

    # A connection the author believes is two-way but is not is the single
    # most likely authoring mistake, so it is REPORTED rather than enforced:
    # one-way connections are legitimate (a cliff edge, a trapdoor) and the
    # pipeline must not refuse them.
    oneway = []
    for m in maps:
        for tr in m["_transitions"]:
            dest = by_id[tr["to_id"]]
            back = [b for b in dest["_transitions"]
                    if b["to_id"] == m["id"]]
            if not back:
                oneway.append(f"{m['_name']} {tr['at']} -> "
                              f"{tr['to_name']} {tr['enter']}")
    if oneway:
        print(f"note: {len(oneway)} one-way transition(s), which is legal "
              f"but worth checking:", file=sys.stderr)
        for line in oneway:
            print(f"  {line}", file=sys.stderr)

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


def emit_maps_inc(maps: list, limits: dict) -> str:
    lines = [
        "; GENERATED FILE -- do not edit.",
        "; Produced by tools/gen_world_assets.py.",
        ";",
        "; Linked into PRG bank 1 at $A000. The engine maps bank 1 into window B,",
        "; so these labels are real $A000-range addresses.",
        ";",
        f"; Each map is a {MAP_HEADER_BYTES}-byte header (map format "
        f"{limits['map_format_version']}), a row pointer table, then one byte",
        "; per metatile row by row. THE HEADER SIZE IS NOT 16: it was under",
        "; format 1 and this comment still said so three formats later, which",
        "; is the same stale literal that made every reported encoded size",
        "; seven bytes low. tools/gen_world_assets.py's map_encoded_bytes is",
        "; the one definition of what a compiled map occupies.",
        "; Random access to metatile (x, y) is:",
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
            f"        .byte {limits['map_format_version']}"
            f"                      ; format version",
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
            f"        .byte {m['spawn'][0]}                      ; spawn metatile x",
            f"        .byte {m['spawn'][1]}                      ; spawn metatile y",
        ]
        trans = m.get("_transitions") or []
        if trans:
            lines.append(f"        .addr map_{name}_trans       "
                         f"; transition list")
        else:
            lines.append("        .addr 0                      "
                         "; no transitions")
        npcs = m.get("_npcs") or []
        lines += [
            f"        .byte {len(trans)}                      "
            f"; transition count",
            "        .byte 0                      "
            "; reserved",
        ]
        if npcs:
            lines.append(f"        .addr map_{name}_npcs        "
                         f"; NPC list (format 4)")
        else:
            lines.append("        .addr 0                      "
                         "; no NPCs")
        lines += [
            f"        .byte {len(npcs)}                      "
            f"; NPC count -> 23-byte header",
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
        if trans:
            lines += [
                f"; ---- {name}: {len(trans)} transition(s), "
                f"{TRANSITION_BYTES} bytes each ----",
                "; trigger x, trigger y, destination map, destination x,",
                "; destination y, destination facing. The count is in the",
                "; header at offset 18; there is no terminator.",
                f"map_{name}_trans:",
            ]
            for tr in trans:
                note = f"  ; {tr['note']}" if tr["note"] else ""
                lines.append(
                    f"        .byte {tr['at'][0]}, {tr['at'][1]}, "
                    f"{tr['to_id']}, {tr['enter'][0]}, {tr['enter'][1]}, "
                    f"{FACINGS[tr['facing']]}"
                    f"   ; -> {tr['to_name']} {tr['enter']} "
                    f"facing {tr['facing']}{note}")
            lines.append("")
        if npcs:
            lines += [
                f"; ---- {name}: {len(npcs)} NPC(s), {NPC_BYTES} bytes each "
                f"----",
                "; x, y, facing, appearance, behaviour, flags, interaction.",
                "; X AND Y ARE ABSOLUTE map-local metatiles -- unlike the",
                "; benchmark's ENT_DEF_* records, whose coordinates are signed",
                "; offsets from the map's spawn. The count is in the header at",
                "; offset 22; there is no terminator.",
                ";",
                "; THE RECORD'S INDEX IS THE NPC'S IDENTITY: stable within",
                "; this compiled map and across activation, deactivation and",
                "; slot reuse. Reordering this list renumbers them.",
                f"map_{name}_npcs:",
            ]
            for npc in npcs:
                label = f" {npc['name']!r}" if npc["name"] else ""
                note = f"  ; {npc['note']}" if npc["note"] else ""
                lines.append(
                    f"        .byte {npc['at'][0]}, {npc['at'][1]}, "
                    f"{FACINGS[npc['facing']]}, {npc['appearance_id']}, "
                    f"{BEHAVIOURS[npc['behaviour']]}, "
                    f"${npc['flag_bits']:02X}, {npc['interact']}"
                    f"   ; [{npc['index']}]{label} at {npc['at']} "
                    f"{npc['behaviour']} facing {npc['facing']}{note}")
            lines.append("")
    return "\n".join(lines) + "\n"


def emit_defs_inc(ts: dict, maps: list, limits: dict,
                  ss: dict = None, sprite_order: list = None,
                  anim: dict = None) -> str:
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
        f"MAP_HEADER_BYTES      = {MAP_HEADER_BYTES}",
        f"NPC_BYTES_GEN         = {NPC_BYTES}",
        f"NPC_MAX_ACTIVE_GEN    = {NPC_MAX_ACTIVE}",
        f"MAX_NPCS_PER_MAP      = {MAX_NPCS_PER_MAP}",
        # A RECORDED MEASUREMENT, NOT A BOUND, and nothing in the runtime
        # or the authoring checks consults it any more: a pacer's reachable
        # set is derived from terrain (_npc_envelope). Emitted so the figure
        # stays visible next to the data it was measured against.
        f"NPC_PACE_ENVELOPE     = {PACE_ENVELOPE_METATILES}"
        f"   ; measured excursion, NOT a displacement bound",
        f"NPC_SCANLINE_NPCS_GEN = {NPC_SCANLINE_NPCS}",
        f"NPC_ACT_MARGIN_GEN    = {NPC_ACTIVATE_MARGIN}",
        f"NPC_RET_MARGIN_GEN    = {NPC_RETAIN_MARGIN}",
        f"TRANSITION_BYTES      = {TRANSITION_BYTES}",
        f"MAX_TRANSITIONS       = {MAX_TRANSITIONS_PER_MAP}",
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
    if ss is not None:
        lines += [
            "; Sprite resource set. The counts are generated so the engine's",
            "; animation and metasprite code never hardcodes how much artwork",
            "; exists.",
            f"SPR_FRAME_COUNT       = {len(sprite_order)}",
            f"SPR_POSE_COUNT        = {SPRITE_POSES}",
            f"SPR_FACING_COUNT      = {SPRITE_FACINGS}",
            f"SPR_TILES_PER_FRAME   = {SPRITE_TILES}",
            f"SPR_CHR_UNIT          = {ss['chr_unit']}",
            "",
        ]
    if anim is not None:
        lines += [
            "; ---- M1-E animated water. Assignment 014 §3. ----",
            "; THE BANK SEQUENCE IS NOT AN ARITHMETIC PROGRESSION. R1's window",
            "; is units 2-3 and the sprite set owns 4-7, so the sequence skips",
            "; them and the runtime MUST index this table rather than add to",
            "; the previous value. Incrementing by two would select unit 2 and",
            "; swap R1's window into the background.",
            f"WATER_FRAMES          = {len(anim['banks'])}",
            f"WATER_PERIOD          = {anim['period']}",
            f"WATER_PERIOD_MASK     = {anim['period'] - 1}",
            f"WATER_PERIOD_SHIFT    = {anim['period'].bit_length() - 1}",
            f"WATER_FRAME_MASK      = {len(anim['banks']) - 1}",
            "",
        ]
        lines += [
            "; THE BANK VALUES ARE CONSTANTS, NOT A TABLE. world_defs.inc is",
            "; included by every module through world.inc, so a label here",
            "; would emit the table into every object file. src/world/water.s",
            "; assembles these into one table in its own fixed-bank",
            "; read-only segment, which also keeps the lookup free of any",
            "; dependency on which resource bank is currently mapped.",
        ]
        for i, bank in enumerate(anim["banks"]):
            lines.append(f"WATER_BANK{i}            = {bank}")
        lines += [
            "",
            f"; animated tiles: "
            + ", ".join(f"{n} (index {i})"
                        for n, i in zip(anim["animated"], anim["indices"])),
            "",
        ]
    else:
        lines += [
            "; No water animation in this build -- the static baseline.",
            "WATER_FRAMES          = 0",
            "",
        ]
    lines.append("; Metatile indices, for reference when reading map data.")
    for i, n in enumerate(mt_names):
        lines.append(f"; {i:3d}  {n}")
    lines.append("")
    return "\n".join(lines) + "\n"


def emit_text_inc(font: dict) -> str:
    """The production text renderer's font contract, as assembly constants.

    A SEPARATE FILE, not part of world_defs.inc, for the reason M1-E recorded:
    `world.inc` includes `world_defs.inc` everywhere, so a TABLE there is
    emitted into every object. This file holds constants only, but keeping the
    text contract separate means `wtext.s` can include it alone.
    """
    span = len(font)
    return "\n".join([
        "; GENERATED FILE -- do not edit.",
        "; Produced by tools/gen_world_assets.py.",
        ";",
        "; M2-B PRODUCTION TEXT, assignment 018 §3.",
        ";",
        "; The font occupies background tile indices "
        f"{FONT_TILE_BASE}..{FONT_TILE_BASE + span - 1}, which is CHR units",
        "; 2-3 -- MMC3 R1's window at PPU $0800-$0FFF. R1 never changes, so",
        "; the glyphs are identical under every water animation bank BY",
        "; CONSTRUCTION: build_chr copies only units 0-1 into an animation",
        "; bank.",
        ";",
        "; THE TILE INDEX OF A CHARACTER IS "
        f"{FONT_TILE_BASE} + (ascii - {FONT_FIRST_CHAR}).",
        ";",
        "; AND THERE IS A SECOND, HIGHLIGHT SET at "
        f"{FONT_TILE_ALT_BASE}..{FONT_TILE_ALT_BASE + span - 1}: the same",
        "; glyphs drawn in colour 2 rather than colour 1, for 020-E.1 §2's",
        "; active-character name highlight. Same palette, same attribute",
        "; bytes, different tile index -- which is why highlighting one name",
        "; cannot recolour the one below it.",
        "; The diagnostic ROM's own renderer uses (ascii - 32) with no base,",
        "; and that encoding is unchanged -- §3 requires it preserved. The",
        "; two ROMs draw the same glyphs at different tile indices.",
        ";",
        f"; REPERTOIRE: ASCII {FONT_FIRST_CHAR}..{FONT_LAST_CHAR} inclusive,",
        f"; {span} glyphs -- space, digits, upper case and the punctuation in",
        "; between. ASCII 95 ('_') has NO GLYPH, in this font or the",
        "; diagnostic one. Lower case has no glyph either.",
        ";",
        "; AN UNSUPPORTED CHARACTER RENDERS AS A SPACE and is counted. It is",
        "; NOT silently dropped -- a dropped character would shift everything",
        "; after it and the caller would see a shorter string than it asked",
        "; for.",
        "",
        f"WTEXT_TILE_BASE       = {FONT_TILE_BASE}",
        f"WTEXT_TILE_ALT_BASE   = {FONT_TILE_ALT_BASE}",
        f"WTEXT_FIRST_CHAR      = {FONT_FIRST_CHAR}",
        f"WTEXT_LAST_CHAR       = {FONT_LAST_CHAR}",
        f"WTEXT_GLYPHS          = {span}",
        f"WTEXT_SUBSTITUTE      = {FONT_UNSUPPORTED_SUBSTITUTE}"
        f"   ; ASCII of the glyph an unsupported character renders as",
        f"WTEXT_TILE_SPACE      = {FONT_TILE_BASE}"
        f"   ; the blank glyph, used to clear a region",
        "",
    ]) + "\n"


#: M2-C party state. PTY_MAX is the engine's, from src/world/world.inc, and is
#: duplicated here only to REJECT a roster that exceeds it -- the generator
#: must fail the build rather than emit a starting party the runtime cannot
#: hold. A host test asserts the two agree.
PTY_MAX = 4
#: A character id is one byte and PTY_EMPTY ($FF) means an empty slot, so an
#: id of 255 could never be distinguished from one.
PTY_CHAR_MAX = 255
#: Fixed stride, so the name table can be indexed as id * NAME_MAX. Padded
#: with spaces by the generator; nothing pads at runtime.
#: NINE SINCE BPI-001-D, which asks for CELESTINA in full and
#: forbids truncation. The stride is consumed by a repeated-addition
#: loop keyed on PTY_NAME_STRIDE_Z, so widening it needs no change to
#: the index arithmetic; it costs one ROM byte per character.
PTY_NAME_MAX = 9
#: 16-bit fields. 999 is the conventional JRPG ceiling and the authored roster
#: reaches it, so the width is exercised by content rather than only by tests.
PTY_VALUE_MAX = 65535
#: One-byte fields.
PTY_BYTE_MAX = 255

#: M2-F.1 (022-C §8.3) appends "resistance" and "luck". They are validated by
#: the SAME loop and the same bounds as the original four, so a new attribute
#: cannot acquire a weaker check by being newer.
PTY_STAT_FIELDS = ("attack", "defense", "agility", "magic",
                   "resistance", "luck")
PTY_EQUIP_SLOTS = ("weapon", "armor", "accessory")


def load_characters(root: pathlib.Path) -> dict:
    """The character-definition resource. Exactly one, like the tileset.

    CONTENT, NOT ENGINE. Decision record 0002: a different game supplies its
    own roster under its own resource root and the engine compiles it
    unchanged. That is why this lives in `root/characters` and not in
    `src/`.
    """
    names = sorted(p.stem for p in (root / "characters").glob("*.json"))
    if len(names) != 1:
        raise AssetError(
            f"{root}/characters: found {len(names)} rosters "
            f"({', '.join(names) or 'none'}); M2-C compiles exactly one")
    path = root / "characters" / f"{names[0]}.json"
    d = json.loads(path.read_text())
    d["_path"] = str(path)
    d["_name"] = names[0]
    return d


def validate_characters(roster: dict) -> list:
    """-> the character list, in id order. Raises AssetError on bad content.

    EVERY CHECK HERE IS ONE THE RUNTIME CANNOT MAKE. party_add bounds-checks
    the character id it is given, but it cannot know whether an authored HP
    exceeds the field, whether a name contains a glyph the font lacks, or
    whether the starting party names a character that does not exist -- those
    are build-time facts and an author wants them as build errors.
    """
    where = roster["_path"]
    chars = roster.get("characters")
    if not isinstance(chars, list) or not chars:
        raise AssetError(f"{where}: 'characters' must be a non-empty list")
    if len(chars) > PTY_CHAR_MAX:
        raise AssetError(
            f"{where}: {len(chars)} characters; a character id is one byte "
            f"and {PTY_CHAR_MAX} is the most that can be distinguished from "
            f"PTY_EMPTY")

    seen = {}
    for i, c in enumerate(chars):
        name = c.get("name")
        if not isinstance(name, str) or not name:
            raise AssetError(f"{where}: character {i} has no name")
        if len(name) > PTY_NAME_MAX:
            raise AssetError(
                f"{where}: character name {name!r} is {len(name)} characters; "
                f"the ROM name field is {PTY_NAME_MAX} and nothing truncates "
                f"at runtime")
        for ch in name:
            if not FONT_FIRST_CHAR <= ord(ch) <= FONT_LAST_CHAR:
                raise AssetError(
                    f"{where}: character name {name!r} contains {ch!r}, which "
                    f"the production font has no glyph for (ASCII "
                    f"{FONT_FIRST_CHAR}..{FONT_LAST_CHAR}); it would render "
                    f"as a space")
        if name in seen:
            raise AssetError(
                f"{where}: two characters are named {name!r} (ids {seen[name]} "
                f"and {i}); the starting party names characters by name, so "
                f"they must be unique")
        seen[name] = i

        for field, cap in (("level", PTY_BYTE_MAX),
                           ("hp_max", PTY_VALUE_MAX),
                           ("mp_max", PTY_VALUE_MAX)):
            v = c.get(field)
            if not isinstance(v, int) or isinstance(v, bool):
                raise AssetError(f"{where}: {name}.{field} is not an integer")
            if not 0 <= v <= cap:
                raise AssetError(
                    f"{where}: {name}.{field} is {v}; the field holds "
                    f"0..{cap}")
        if c["level"] < 1:
            raise AssetError(
                f"{where}: {name}.level is {c['level']}; a defined character "
                f"starts at level 1 or above")
        if c["hp_max"] < 1:
            raise AssetError(
                f"{where}: {name}.hp_max is {c['hp_max']}; a member whose "
                f"maximum HP is zero could never be alive")
        # ---- 020-C §6: THE BATTLE STATUS PANEL'S FIELD WIDTHS ----
        # The panel's interior is sixteen columns and must carry a name, HP
        # AND MP. Six characters and two four-digit figures is exactly
        # sixteen, so a wider name or a figure needing five digits would be
        # drawn OVER its neighbour -- `wtext_dec` renders a value too wide for
        # its field WRONG rather than clipping it. Refusing here is what lets
        # the panel show the approved interface without a runtime clamp.
        if len(name) > BT_PANEL_NAME_MAX:
            raise AssetError(
                f"{where}: character name {name!r} is {len(name)} characters "
                f"and the battle status panel's name field is "
                f"{BT_PANEL_NAME_MAX}. Its interior is seventeen columns "
                f"and carries a name plus a four-digit HP and MP; a longer "
                f"name would be drawn over the HP figure.")
        for field in ("hp_max", "mp_max"):
            if c[field] > BT_PANEL_VALUE_MAX:
                raise AssetError(
                    f"{where}: {name}.{field} is {c[field]}, over "
                    f"{BT_PANEL_VALUE_MAX}. The battle status panel's figures "
                    f"are {BT_PANEL_DIGITS} digits wide -- five would not fit "
                    f"twice beside a name -- and a value needing more digits "
                    f"renders wrong rather than clipping.")

        for field in PTY_STAT_FIELDS:
            v = c.get(field)
            if not isinstance(v, int) or isinstance(v, bool) \
                    or not 0 <= v <= PTY_BYTE_MAX:
                raise AssetError(
                    f"{where}: {name}.{field} must be an integer "
                    f"0..{PTY_BYTE_MAX}")
        eq = c.get("equipment")
        if not isinstance(eq, dict):
            raise AssetError(f"{where}: {name} has no equipment block")
        for slot in PTY_EQUIP_SLOTS:
            v = eq.get(slot)
            if not isinstance(v, int) or isinstance(v, bool) \
                    or not 0 <= v <= PTY_BYTE_MAX:
                raise AssetError(
                    f"{where}: {name}.equipment.{slot} must be an integer "
                    f"0..{PTY_BYTE_MAX}; it is an IDENTIFIER, and 0 means "
                    f"nothing equipped")
        unknown = set(eq) - set(PTY_EQUIP_SLOTS)
        unknown = {k for k in unknown if not k.startswith("$")}
        if unknown:
            raise AssetError(
                f"{where}: {name}.equipment has unknown slot(s) "
                f"{sorted(unknown)}; M2-C defines exactly "
                f"{list(PTY_EQUIP_SLOTS)}")
        spr = c.get("sprite")
        if not isinstance(spr, int) or isinstance(spr, bool) \
                or not 0 <= spr <= PTY_BYTE_MAX:
            raise AssetError(f"{where}: {name}.sprite must be an integer "
                             f"0..{PTY_BYTE_MAX}")

    start = roster.get("starting_party")
    if not isinstance(start, list):
        raise AssetError(f"{where}: 'starting_party' must be a list of names")
    if len(start) > PTY_MAX:
        raise AssetError(
            f"{where}: the starting party names {len(start)} members; the "
            f"party table holds {PTY_MAX}")
    for n in start:
        if n not in seen:
            raise AssetError(
                f"{where}: the starting party names {n!r}, which is not a "
                f"defined character")
    if len(set(start)) != len(start):
        raise AssetError(
            f"{where}: the starting party names a character twice; two slots "
            f"holding one identity is not a party of that size")
    roster["_start_ids"] = [seen[n] for n in start]
    return chars


def emit_party_inc(roster: dict, chars: list) -> str:
    """The ROM-backed character definitions, as fixed-bank tables.

    STRUCT OF ARRAYS, matching the RAM layout, so `party_add` reads
    `lda chardef_hpmax_lo, y` with the character id in Y and writes
    `sta pty_hpmax_lo, x` with the slot in X -- no stride arithmetic on
    either side.

    A SEPARATE FILE for the reason world_text.inc is one: `world.inc`
    includes `world_defs.inc` everywhere, so a TABLE there would be emitted
    into every object. Only party.s includes this.
    """
    n = len(chars)
    start = roster["_start_ids"]

    def col(expr):
        return ", ".join(str(expr(c)) for c in chars)

    lines = [
        "; GENERATED FILE -- do not edit.",
        f"; Produced by tools/gen_world_assets.py from {roster['_path']}.",
        ";",
        "; M2-C PERSISTENT PARTY STATE, assignment 019 §4.",
        ";",
        "; THE IMMUTABLE HALF of the party architecture. A definition is a",
        "; character's STARTING state; the mutable copy lives in the RAM",
        "; arrays in ram_world.s and diverges from this the moment anything",
        "; changes it. PARTY_STATE.md §3 is the distinction.",
        ";",
        "; THERE IS NO GROWTH CURVE, EQUIPMENT EFFECT OR STATUS DURATION",
        "; HERE, deliberately: §4 forbids finalizing them, so a definition",
        "; carries starting values and nothing a formula would need.",
        ";",
        f"; {n} character(s); the starting party is "
        f"{', '.join(repr(c['name']) for c in chars if chars.index(c) in start) or 'empty'}"
        f" in slot order.",
        "",
        f"PTY_CHAR_COUNT        = {n}",
        f"PTY_NAME_MAX          = {PTY_NAME_MAX}",
        f"PTY_NAME_STRIDE_Z     = {PTY_NAME_MAX + 1}"
        f"   ; the name field and a terminator",
        f"PTY_START_COUNT       = {len(start)}",
        "",
        "BT_SPLIT_MARKER",
        "; ---- THE TABLES GO IN WORLDRO2, AND THE SEGMENT IS PUSHED ----",
        "; This file is included at the TOP of party.s, before its first",
        "; .segment, so without this the .byte data would land in whatever",
        "; segment happened to be current -- which is CODE, the FIXED code",
        "; segment. Measured: 86 bytes of character definitions in CODE",
        "; before this was added.",
        ";",
        "; The constants above are deliberately OUTSIDE the push: ca65 is",
        "; one-pass for immediate operands, so PTY_CHAR_COUNT has to be",
        "; defined before party_add's `cmp #PTY_CHAR_COUNT` is assembled",
        "; (CLAUDE.md §4).",
        ".pushseg",
        '.segment "WORLDRO2"',
        "",
        "; The starting roster, in SLOT order: slot i gets character",
        "; chardef_start_id[i]. Fewer than PTY_MAX is legal and leaves the",
        "; remaining slots PTY_EMPTY.",
        "chardef_start_id:",
        f"        .byte {', '.join(str(i) for i in start) or '$FF'}",
        "",
        "chardef_level:",
        f"        .byte {col(lambda c: c['level'])}",
        "chardef_hpmax_lo:",
        f"        .byte {col(lambda c: c['hp_max'] & 0xFF)}",
        "chardef_hpmax_hi:",
        f"        .byte {col(lambda c: c['hp_max'] >> 8)}",
        "chardef_mpmax_lo:",
        f"        .byte {col(lambda c: c['mp_max'] & 0xFF)}",
        "chardef_mpmax_hi:",
        f"        .byte {col(lambda c: c['mp_max'] >> 8)}",
        "chardef_atk:",
        f"        .byte {col(lambda c: c['attack'])}",
        "chardef_def:",
        f"        .byte {col(lambda c: c['defense'])}",
        "chardef_agi:",
        f"        .byte {col(lambda c: c['agility'])}",
        "chardef_mag:",
        f"        .byte {col(lambda c: c['magic'])}",
        # ---- M2-F.1: the two attributes M2-C left unallocated ----
        "chardef_res:",
        f"        .byte {col(lambda c: c['resistance'])}",
        "chardef_lck:",
        f"        .byte {col(lambda c: c['luck'])}",
        "chardef_eq_wep:",
        f"        .byte {col(lambda c: c['equipment']['weapon'])}",
        "chardef_eq_arm:",
        f"        .byte {col(lambda c: c['equipment']['armor'])}",
        "chardef_eq_acc:",
        f"        .byte {col(lambda c: c['equipment']['accessory'])}",
        "chardef_sprite:",
        f"        .byte {col(lambda c: c['sprite'])}",
        "",
        "; **THE SPACE-PADDED `chardef_name` TABLE IS GONE, AND BPI-001-D IS",
        "; WHY.** It was emitted beside the terminated one from M2-C onward",
        "; and READ BY NOTHING: only a comment in party.s, a `.global` and a",
        "; line of PARTY_STATE.md ever named it. Widening the name field to",
        "; nine characters would have grown BOTH tables -- eight bytes of",
        "; bank 63, a FIXED bank that is ratified at 83/83 with zero",
        "; authorised capacity remaining, which BPI-001 §7 forbids.",
        ";",
        "; Dropping the unread table pays for the widening several times",
        "; over: bank 63 falls by about thirty bytes rather than rising by",
        "; eight, so the feature lands with capacity RETURNED instead of",
        "; requested. If Headquarters considers `chardef_name` a reserved",
        "; interface rather than dead data, restoring it costs that capacity",
        "; back and needs the authorisation this avoided.",
        "",
        "; The names, NUL TERMINATED, because that is what wtext_write takes",
        "; and `bt_member_name` hands it this pointer directly rather than",
        "; copying through a buffer it does not own. Stride is the name field",
        "; plus a terminator. Drawn with the M2-B renderer, whose repertoire",
        "; the validator already enforced, so no name here can contain a",
        "; character the font lacks.",
        "chardef_name_z:",
    ] + [f'        .byte "{c["name"].ljust(PTY_NAME_MAX)}", 0'
         f'   ; {i}' for i, c in enumerate(chars)] + ["", ".popseg", ""]
    return "\n".join(lines) + "\n"


def emit_sprites_inc(ss: dict, order: list) -> str:
    """The sprite resource: palette, counts and the frame tile indices."""
    lines = [
        "; GENERATED FILE -- do not edit.",
        "; Produced by tools/gen_world_assets.py from "
        f"{ss['_path']}",
        ";",
        "; Linked into PRG bank 0 alongside the tileset, in segment RESSPR.",
        "; Read through window A at its link address with no fixup.",
        "",
        '.segment "RESSPR"',
        "",
        ".export player_sprite_palette, player_frame_tile",
        "",
        "; The four sprite palette entries, written to PPU $3F10-$3F13.",
        "; Entry 0 is never DRAWN -- sprite colour 0 is transparency -- but the",
        "; PPU still reads it, and $3F10 mirrors the backdrop at $3F00 on real",
        "; hardware, so it matches the background backdrop deliberately.",
        "player_sprite_palette:",
        "        .byte " + ", ".join(f"${int(str(c), 16):02X}"
                                     for c in ss["palette"]),
        "",
        "; First native tile index of each 16x16 frame, in engine index order:",
        ";   frame = facing * 3 + pose",
        "; Each frame's four quadrant tiles are CONSECUTIVE, so the renderer",
        "; adds 0, 1, 2, 3 to the value here. The table is emitted even though",
        "; the value is always 4 * index: the engine reads the table rather",
        "; than computing it, so that a later resource set can pack frames",
        "; differently without an engine change.",
        "player_frame_tile:",
    ]
    for index, name in enumerate(order):
        facing = index // SPRITE_POSES
        pose = index % SPRITE_POSES
        lines.append(f"        .byte {index * SPRITE_TILES:3d}"
                     f"            ; {index:2d}  facing {facing} pose {pose}"
                     f"  {name}")
    lines.append("")
    return "\n".join(lines) + "\n"


# ======================================================= M2-D battle scene ==
#: The battle background tiles occupy a 2 KiB bank the battle scene maps into
#: MMC3 R0. Units 14-15: units 0-1 are the tileset's R0 window, 2-3 are the
#: FONT's R1 window and must not move (020 §4 requires the R1 contract
#: preserved), 4-7 are the sprite set and its reservation, and 8-13 are the
#: water animation banks.
#: Must agree with world.inc's BATTLE_BANK; a host test asserts it.
BATTLE_BANK_PY = 4
#: The status-panel field widths. **SEVENTEEN INTERIOR COLUMNS SINCE
#: BPI-001-D, NINE OF THEM NAME.** 020-D §2 had sixteen -- eight for a name
#: and four for each figure, with no separator columns, right-aligned figures
#: putting the whitespace inside the number. §6 asked for a nine-character
#: name with the figures' capacities preserved, which sixteen cannot hold, so
#: the COMMAND panel gave up one of the five interior columns its six-character
#: labels did not need and the border moved from 14 to 13. The figures are
#: unchanged at four digits in columns 23..26 and 27..30.
#:
#: MUST AGREE WITH world.inc's BT_PANEL_NAME_MAX, which HostBattlePanelMirror
#: asserts -- these two drifted once already inside one assignment and a
#: numeric test then read one column left of the field.
BT_PANEL_NAME_MAX = 9
BT_PANEL_DIGITS = 4
BT_PANEL_VALUE_MAX = 10 ** BT_PANEL_DIGITS - 1
#: ---- BPI-002: the presentation families -------------------------------
#: One row per family, and the ORDER is the contract the runtime indexes with.
BT_FX_PHYSICAL, BT_FX_SKILL, BT_FX_MAGIC, BT_FX_MAGIC_GROUP = 0, 1, 2, 3
BT_FX_HEAL, BT_FX_STATUS, BT_FX_REVIVE, BT_FX_DEFEND = 4, 5, 6, 7
BT_FX_ITEM, BT_FX_REACTION = 8, 9
BT_FX_FAMILIES = 10
#: Four 8x8 cells a frame is what the sprite budget affords beside the party's
#: 24 and the Resonance marks' peak -- work package A measured 40 free and 6
#: of 8 per scanline.
BT_FX_CELLS_MAX = 4
#: (shape, frames, cells a frame, cell offsets from the target anchor).
#: The offsets are what give each family its SHAPE: a slash crosses the
#: creature, a burst blooms from its centre, a restorative rises from beneath.
#:
#: **THREE SHARED SHAPES, AND THE FAMILIES DIFFER BY LAYOUT RATHER THAN BY
#: ARTWORK.** The sprite pattern table has ELEVEN spare tile indices -- forty
#: poses at six tiles each is 240, plus two indicators and three Resonance
#: sigils is 245 of 256 -- and there is no fifth 1 KiB window to map, because
#: MMC3's R2-R5 are exactly the 4 KiB table. Work package A's assessment said
#: nineteen and the budget check corrected it in one build. A first draft
#: before that gave each family its own frames and wanted 102 tiles.
#:
#: What makes a family recognisable is mostly FREE:
#:
#:   * the cell LAYOUT is table data in bank 6, not pixels;
#:   * the FLIP is an OAM attribute bit DERIVED FROM THE CELL INDEX -- none,
#:     horizontal, vertical, both -- so one quadrant tile draws a complete
#:     radial burst and the layout costs no third byte per cell;
#:   * the PALETTE is a per-sprite attribute, which is what carries the
#:     element.
#:
#: **ALL THE CELLS OF A FRAME SHARE ONE TILE.** An earlier draft gave each cell
#: its own tile, so the stride was `frame * cells` -- and a family drawing more
#: cells than its shape's artwork provided read straight past the end of the
#: shape into the next one. Sharing the tile makes the stride `frame` alone,
#: which is both unrepresentable-wrong and cheaper in the runtime: three
#: shapes of three frames is NINE tiles, two short of the eleven spare.
#:
#: Three frames is also better PACING than four rather than a compromise.
#: `bt_timer` runs 48 frames, so three steps are sixteen frames each and the
#: effect spans the whole action, where four eight-frame steps ended two
#: thirds of the way through.
FX_SHAPES = ("sweep", "bloom", "spark")
FX_SHAPE_FRAMES = 3
#: ---- THE ANCHOR IS THE RESONANCE SIGIL'S, AND IT IS NOT THE SUBJECT -------
#: The effect player calls `bt_mark_pos_any`, which is deliberately reused
#: rather than copied -- a second copy of the position arithmetic is the shape
#: this project has paid for six times. But that anchor is where a SIGIL goes:
#: for an enemy it is eight pixels above the selection cursor, which sits OFF
#: the creature's right edge, and for a party member it is up and to the left
#: of the artwork. An effect drawn at the raw anchor therefore sits beside the
#: subject rather than on it -- measured on the rendered frame, where the
#: attack chevron appeared above and to the right of the GRUB it struck.
#:
#: **THE CORRECTION IS DATA, WHICH IS WHY IT COST NOTHING.** The layouts are
#: bank 6 bytes, so a per-family bias toward the subject is free, and the
#: authored offsets below stay readable as "the shape, relative to the
#: subject" with the anchor's quirk accounted for once.
#:
#: Derived rather than guessed. The compiler places an enemy's cursor at
#: `col*8 + w*8` (the right edge) and `row*8 + h*4 - 4` (four above the
#: vertical centre), and the sigil eight above that -- so the VERTICAL bias is
#: `+8` for every creature size, exactly, because the anchor tracks the centre.
#: The horizontal bias cannot be: it would need `-w*4 - 4`, which is -20 for a
#: 32-pixel creature and -44 for an 80-pixel one. -24 centres the 32s, sits
#: left of centre on the 48s and inside the left third of the 80s, which is
#: the best a size-independent offset can do and is why the figure is -24
#: rather than -20.
#:
#: A party member is 16x24 at `(x, y)` with its anchor at `(x-8, y-8)`, so the
#: ally bias is `(+8, +16)`: a two-cell effect then spans the member's width
#: exactly and sits across its middle.
FX_FOE_BIAS = (-24, 8)
FX_ALLY_BIAS = (8, 16)
#: Which side each family's subject is on. A reaction follows the action that
#: triggered it, and every mark-applying ability in playable content strikes a
#: foe, so it is biased as one.
FX_SIDE = {
    BT_FX_PHYSICAL: FX_FOE_BIAS, BT_FX_SKILL: FX_FOE_BIAS,
    BT_FX_MAGIC: FX_FOE_BIAS, BT_FX_MAGIC_GROUP: FX_FOE_BIAS,
    BT_FX_HEAL: FX_ALLY_BIAS, BT_FX_STATUS: FX_ALLY_BIAS,
    BT_FX_REVIVE: FX_ALLY_BIAS, BT_FX_DEFEND: FX_ALLY_BIAS,
    BT_FX_ITEM: FX_ALLY_BIAS, BT_FX_REACTION: FX_FOE_BIAS,
}
BT_FX_TABLE = {
    BT_FX_PHYSICAL:    ("sweep", 3, 2, [(0, -4), (8, -4)]),
    BT_FX_SKILL:       ("sweep", 3, 3, [(-4, -8), (4, 0), (12, 8)]),
    BT_FX_MAGIC:       ("bloom", 3, 4, [(0, -8), (8, -8), (0, 0), (8, 0)]),
    BT_FX_MAGIC_GROUP: ("bloom", 3, 4, [(-8, -8), (8, -8), (-8, 8), (8, 8)]),
    BT_FX_HEAL:        ("bloom", 3, 2, [(0, 0), (8, 0)]),
    BT_FX_STATUS:      ("bloom", 3, 2, [(0, -8), (8, 0)]),
    BT_FX_REVIVE:      ("bloom", 3, 3, [(0, -8), (8, -8), (4, 0)]),
    BT_FX_DEFEND:      ("sweep", 2, 2, [(0, 0), (8, 0)]),
    BT_FX_ITEM:        ("bloom", 2, 1, [(0, -8)]),
    # **THE REACTION SHARES BT_FX_MAGIC'S LAYOUT, AND THAT IS WHAT MAKES
    # THE CHEVRONS MEET.** They were at the corners of a 24x24 box first,
    # which is where a converging effect reads as four scratches
    # converging on NOTHING -- the third frame's flash appeared twice,
    # eight pixels apart. Four quadrant cells of a 16x16 box have their
    # inner corners adjacent, so the convergence point is the target.
    # What distinguishes it from BT_FX_MAGIC is the SHAPE, which is the
    # distinction work package D asks for.
    BT_FX_REACTION:    ("spark", 3, 4, [(0, -8), (8, -8), (0, 0), (8, 0)]),
}
#: The sheet the three shapes need, in tiles.
BT_FX_SHEET_TILES = len(FX_SHAPES) * FX_SHAPE_FRAMES
#: The family names, derived from the module's own constants so the emitted
#: `BT_FX_*` list cannot drift from the table it describes.
_FX_FAMILY_NAMES = {
    "BT_FX_PHYSICAL": BT_FX_PHYSICAL, "BT_FX_SKILL": BT_FX_SKILL,
    "BT_FX_MAGIC": BT_FX_MAGIC, "BT_FX_MAGIC_GROUP": BT_FX_MAGIC_GROUP,
    "BT_FX_HEAL": BT_FX_HEAL, "BT_FX_STATUS": BT_FX_STATUS,
    "BT_FX_REVIVE": BT_FX_REVIVE, "BT_FX_DEFEND": BT_FX_DEFEND,
    "BT_FX_ITEM": BT_FX_ITEM, "BT_FX_REACTION": BT_FX_REACTION,
}
assert sorted(_FX_FAMILY_NAMES.values()) == list(range(BT_FX_FAMILIES))
#: ---- BPI05: the element an effect is drawn in, as a SPRITE PALETTE --------
#: Every sprite palette is `0F <body> 27 0F`, so colour 1 is the only entry
#: that differs between them: $11 blue, $15 red, $1A green, $18 olive. A shape
#: whose mass is colour 1 is therefore recoloured by its palette at no artwork
#: cost, which is the whole of BPI05's elemental distinction -- fire red, ice
#: blue, dark olive, and everything without an element the neutral green that
#: also reads as restorative.
#:
#: **THIS IS A SELECTION AMONG THE FOUR PALETTES THAT ALREADY EXIST AND NOT A
#: PALETTE ALLOCATION.** Each one belongs to a character sheet and none of them
#: moves; what changes is which of the four an effect sprite indexes.
#: Indexed by the authored element, so it is eight bytes whatever the content
#: authors, and `none` at index 0 is what an ability-less ATTACK resolves to.
FX_ELEM_PALETTE = {
    "none": 2, "fire": 1, "ice": 0, "bolt": 3,
    "wind": 2, "earth": 3, "light": 2, "dark": 3,
}

BT_CHR_BG_UNIT = 14
#: Background banks beyond the first, AFTER the sprite region at units 16-19.
#: 020-C §4's 80x80 major boss is what needs a second window; CHR units 20-255
#: were unallocated.
BT_CHR_BG_EXTRA_UNIT = 20
#: Tiles a packed bank leaves spare. First-fit packing will fill a window to
#: exactly 128 if it can, and a bank at 100% means the next tuft of grass
#: authored under an enemy fails the build. CHR ROM is cheap -- 2 KiB per bank
#: against 234 unallocated units -- so a few tiles of slack per bank buys
#: authoring headroom at no real cost. A SINGLE SCENE may still use the whole
#: window: the reserve applies to packing a second scene into a bank, not to
#: whether one fits at all.
BT_BANK_RESERVE = 6
#: The battle sprite tiles occupy ONE 1 KiB unit the scene maps into R2.
BT_CHR_SPR_UNIT = 16
#: Four 1 KiB units, mapped through MMC3 R2-R5, for four
#: distinct character designs.
BT_CHR_SPR_UNITS = 4
#: 16 x 24, six native tiles per frame, in reading order.
BT_SPRITE_W, BT_SPRITE_H = 16, 24
BT_SPRITE_TILES = 6
#: The battlefield region, in tiles. BATTLE_SCENE.md §4 is the contract.
BT_COLS, BT_FIELD_ROWS = 32, 18
#: 024-E-R2 §B repaints one enemy a horizontal RUN at a time and stages the
#: run's composited tiles through `fade_buf`, which is PALETTE_ENTRIES bytes.
#: So no enemy may be wider than this, and the check belongs at compile time
#: rather than as a runtime clamp that would silently truncate a creature.
BT_RUN_STAGE_BYTES = 32
#: Palette bands, as tile-row boundaries. Every one is EVEN, so no attribute
#: quadrant is ever shared between two bands -- a quadrant is 2x2 tiles.
#: 020-C §4's ARTISTIC SIZE HIERARCHY, in pixels, inclusive. An enemy must
#: fall in exactly one class, so the ranges may not overlap -- a size in no
#: class is an authoring error rather than something to round into the nearest
#: one. "major" is `subject to qualification` in §4, so it is accepted by the
#: compiler and reported separately rather than assumed supported.
BT_SIZE_CLASSES = (
    ("small", 16, 32),
    ("medium", 33, 48),         # medium monsters and HUMANOID bosses
    ("large", 49, 64),          # large monsters and bosses
    ("major", 65, 80),          # major bosses -- SUBJECT TO QUALIFICATION
)


def bt_size_class(w_px: int, h_px: int):
    """-> the class name, or None if the size is outside the hierarchy."""
    side = max(w_px, h_px)
    for name, lo, hi in BT_SIZE_CLASSES:
        if lo <= side <= hi:
            return name
    return None


def bt_ink_bounds(grid, tiles) -> dict:
    """The bounding box of an enemy's ACTUAL ARTWORK, in pixels.

    §7 asks for enemy dimensions AND actual occupied artwork bounds to be
    validated, and the two are different numbers: a 64x64 declaration whose
    creature only inks a 30x28 box in the middle is a 64x64 enemy that LOOKS
    small, which is exactly the trap item 6 of the playtest fell into. So the
    ink is measured and reported next to the declaration.
    """
    px = []
    for ty, trow in enumerate(grid):
        for tx, name in enumerate(trow):
            rows = tiles[name]
            for y in range(8):
                for x, v in enumerate(rows[y]):
                    if v != BT_TRANSPARENT:
                        px.append((tx * 8 + x, ty * 8 + y))
    if not px:
        return {"x": 0, "y": 0, "w": 0, "h": 0, "fill": 0.0}
    xs = [a for a, _ in px]
    ys = [b for _, b in px]
    w = max(xs) - min(xs) + 1
    h = max(ys) - min(ys) + 1
    cells = len(grid) * len(grid[0]) * 64
    return {"x": min(xs), "y": min(ys), "w": w, "h": h,
            "fill": 100.0 * len(px) / cells}


# **THE TWO FIXED BANDS ARE GONE.** 020-C §5. A battlefield's palette layout
# now comes from its authored grid, quadrant by quadrant -- see
# `bt_palette_at`. The old `BT_BAND_*` constants said the palette changed only
# at tile row 12, which is stricter than the hardware and is what forced the
# horizon down there.
BT_UI_PALETTE = 3                # rows 18..29 -> palette 3
BT_NAME_MAX = 10

# ===========================================================================
# M2-F.1 §10: THE ENEMY COMBAT DEFINITION
#
# **THE SIX STATISTICS ARE THE PARTY'S SIX, AND THAT IS NOT A COINCIDENCE.**
# `cb_eatk`..`cb_elck` are one set of arrays serving both sides of the battle,
# so an enemy that carried a different vocabulary would need either a second
# set of arrays -- 48 more overlay bytes -- or a translation at initialization.
# The roster's RES and LCK were authorised in 022-C §8.1 for exactly this.
#
# HP IS SIXTEEN BITS AND THE REST ARE EIGHT, which is what the model declares:
# `cb_hp_lo`/`cb_hp_hi` are a pair and the six statistics are single bytes.
# The ranges below are those storage widths, not balance judgements.
BT_ENEMY_STATS = ("hp", "attack", "defense", "agility", "magic",
                  "resistance", "luck", "experience")
BT_ENEMY_STAT_RANGE = {
    "hp":         (1, 9999),     # 16-bit, and 9999 is the panel's four digits
    "attack":     (0, 255),
    "defense":    (0, 255),
    "agility":    (1, 255),      # 1, not 0: initiative divides by nothing but
                                 # an agility of zero would clamp every enemy
                                 # to CB_INIT_MIN and make order index-decided
    "magic":      (0, 255),
    "resistance": (0, 255),
    "luck":       (0, 255),
    # 027-D: the authored victory reward. ONE BYTE, because four of the
    # largest must still fit the 16-bit total `cb_reward_lo/hi` publishes --
    # 4 x 255 is 1020, comfortably inside it. Provisional like every other
    # figure here: 027 authorises the FIELD, not the numbers.
    "experience": (0, 255),
}

#: The AI classes, in the order the generated constants number them.
#: **M2-F.1 IMPLEMENTS NONE OF THEM.** The class is recorded so that adding
#: behaviour in M2-F.4 is a code change and not a resource change; a test
#: asserts nothing dispatches on it yet.
BT_ENEMY_AI = ("passive", "aggressive", "caster", "support")

#: `cb_id` holds an enemy DEFINITION index for an enemy slot, and CB_EMPTY is
#: $FF, so 255 definitions are representable and the 256th would read as an
#: empty slot.
BT_ENEMY_DEF_MAX = 255

#: Four enemy slots, which is CB_ENEMY_MAX in `world.inc`. The formation
#: validator already refuses a fifth member; this is the same number named
#: where the roster tables are sized.
BT_FORM_MEMBERS_MAX = 4


#: An enemy pixel that is SEE-THROUGH. 020-C matched an enemy's filler colour
#: to a flat ground colour, which the Executive confirmed is insufficient: it
#: hides the rectangle only where the ground happens to be that one flat
#: colour, and it ERASES terrain texture, scenery and the horizon wherever the
#: enemy's box overlaps them. 020-D §3 requires real compositing, so an
#: enemy's artwork now carries an explicit transparency mask: `.` in a
#: `.battletiles` row means "whatever the battlefield has here".
#:
#: Terrain and interface tiles may NOT use it -- there is nothing behind them.
BT_TRANSPARENT = -1


def parse_battle_tiles(path: pathlib.Path) -> dict:
    """Parse a .battletiles sheet into {name: 8 rows of 8 ints}, in order.

    A pixel is 0-3, or `.` for BT_TRANSPARENT. Validation of WHICH tiles may
    be transparent belongs to `validate_battle`, which knows which are
    enemies.
    """
    if not path.exists():
        raise AssetError(f"{path}: battle tile sheet not found")
    tiles, name, rows = {}, None, []
    for lineno, raw in enumerate(path.read_text().splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("tile "):
            if name is not None and len(rows) != 8:
                raise AssetError(f"{path}:{lineno}: tile {name!r} has "
                                 f"{len(rows)} rows, expected 8")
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
        if len(line) != 8:
            raise AssetError(f"{path}:{lineno}: tile {name!r} row is "
                             f"{len(line)} characters, expected 8")
        if any(c not in "0123." for c in line):
            raise AssetError(f"{path}:{lineno}: tile {name!r} row {line!r} "
                             f"has a character outside 0-3 and `.`")
        rows.append([BT_TRANSPARENT if c == "." else int(c) for c in line])
        tiles[name] = rows
    if name is not None and len(rows) != 8:
        raise AssetError(f"{path}: tile {name!r} has {len(rows)} rows, "
                         f"expected 8")
    if not tiles:
        raise AssetError(f"{path}: no tiles")
    return tiles


def parse_pose_sheet(path: pathlib.Path) -> dict:
    """One character's pose sheet: {name: 24 rows of 16}, in order."""
    frames, icons = parse_battle_sprites(path)
    if icons:
        raise AssetError(f"{path}: a character sheet must contain only "
                         f"`frame` entries; found icon(s) "
                         f"{sorted(icons)}")
    return frames


def parse_icon_sheet(path: pathlib.Path) -> dict:
    """The indicator sheet: {name: 8 rows of 8}, in order."""
    frames, icons = parse_battle_sprites(path)
    if frames:
        raise AssetError(f"{path}: the icon sheet must contain only `icon` "
                         f"entries; found frame(s) {sorted(frames)}")
    if not icons:
        raise AssetError(f"{path}: no icons")
    return icons


def parse_battle_sprites(path: pathlib.Path) -> tuple:
    """-> (frames, icons). A frame is 24 rows of 16; an icon 8 rows of 8.

    TWO SIZES IN ONE SHEET, deliberately. The three indicators are single
    8x8 sprites and the characters are 16x24; keeping them in one file keeps
    one authored source for everything that reaches the sprite pattern table
    during a battle, and the `frame`/`icon` keyword says which is which.
    """
    if not path.exists():
        raise AssetError(f"{path}: battle sprite sheet not found")
    frames, icons = {}, {}
    kind, name, rows = None, None, []

    def close(lineno):
        if name is None:
            return
        want = BT_SPRITE_H if kind == "frame" else 8
        if len(rows) != want:
            raise AssetError(f"{path}:{lineno}: {kind} {name!r} has "
                             f"{len(rows)} rows, expected {want}")

    for lineno, raw in enumerate(path.read_text().splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("frame ") or line.startswith("icon "):
            close(lineno)
            kind = "frame" if line.startswith("frame ") else "icon"
            name = line.split(None, 1)[1].strip()
            if not name:
                raise AssetError(f"{path}:{lineno}: `{kind}` with no name")
            if name in frames or name in icons:
                raise AssetError(f"{path}:{lineno}: duplicate name {name!r}")
            (frames if kind == "frame" else icons)[name] = None
            rows = []
            continue
        if name is None:
            raise AssetError(f"{path}:{lineno}: pixel data before any frame")
        want = BT_SPRITE_W if kind == "frame" else 8
        if len(line) != want:
            raise AssetError(f"{path}:{lineno}: {kind} {name!r} row is "
                             f"{len(line)} characters, expected {want}")
        if any(c not in ".0123" for c in line):
            raise AssetError(f"{path}:{lineno}: {kind} {name!r} row {line!r} "
                             f"has a character outside '.0123'")
        rows.append([0 if c == "." else int(c) for c in line])
        (frames if kind == "frame" else icons)[name] = rows
    close(len(path.read_text().splitlines()))
    if not frames and not icons:
        raise AssetError(f"{path}: no frames and no icons")
    return frames, icons


def encode_battle_frame(rows: list) -> bytes:
    """A 16x24 frame as SIX native tiles in reading order.

    tile+0 tile+1 / tile+2 tile+3 / tile+4 tile+5, which is exactly the order
    ms_draw_16x24_at places them -- the top 16x16 through the qualified
    ms_draw_16x16_at (cells 0-3) and the bottom 16x8 itself (cells 4-5).
    """
    out = bytearray()
    for band in range(3):
        for half in range(2):
            tile = [row[half * 8:half * 8 + 8]
                    for row in rows[band * 8:band * 8 + 8]]
            out += encode_tile(tile)
    assert len(out) == BT_SPRITE_TILES * TILE_BYTES
    return bytes(out)


def parse_battlefield(path: pathlib.Path) -> list:
    """-> BT_FIELD_ROWS rows of BT_COLS single-character codes."""
    if not path.exists():
        raise AssetError(f"{path}: battlefield grid not found")
    rows = []
    for lineno, raw in enumerate(path.read_text().splitlines(), 1):
        line = raw.rstrip("\n")
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if len(line) != BT_COLS:
            raise AssetError(f"{path}:{lineno}: row is {len(line)} characters, "
                             f"expected {BT_COLS}")
        rows.append(line)
    if len(rows) != BT_FIELD_ROWS:
        raise AssetError(f"{path}: {len(rows)} rows, expected "
                         f"{BT_FIELD_ROWS}")
    return rows


def bt_composite(enemy_rows, env_rows):
    """One 8x8 cell of enemy artwork composited over one battlefield tile.

    **THIS IS 020-D §3's WHOLE POINT.** Where the enemy's mask is transparent
    the battlefield's own pixel survives -- its grass texture, its floor
    cracks, its horizon rim, its scenery. 020-C matched the enemy's filler to
    a flat ground colour instead, which hides the rectangle only where the
    ground is uniformly that colour and erases everything else inside the box.

    **NO PALETTE CONFLICT IS POSSIBLE HERE, AND IT IS NOT LUCK.** Both sides
    are colour INDICES into the same four-entry palette: `validate_battle`
    already refuses an enemy unless every 2x2-tile quadrant it covers is
    already its own palette, in every environment. So a composite mixes two
    sets of indices drawn from one palette and cannot need a fifth colour.
    That is the answer to §3's "if exact compositing cannot preserve both the
    artwork and the underlying palette": it can, because an enemy may not
    cross a palette boundary, and crossing one is a BUILD ERROR.
    """
    return [[env_rows[y][x] if enemy_rows[y][x] == BT_TRANSPARENT
             else enemy_rows[y][x]
             for x in range(8)]
            for y in range(8)]


def bt_cell_kind(enemy_rows):
    """-> "clear", "opaque" or "partial" for one cell of enemy artwork.

    A CLEAR cell needs no tile and no VRAM write at all: the battlefield
    already holds the right tile. That is what makes compositing affordable --
    the corners of a large creature's bounding box cost nothing.

    An OPAQUE cell is the enemy's own tile whatever is behind it, so one
    pattern serves every environment.
    """
    flat = [v for row in enemy_rows for v in row]
    if all(v == BT_TRANSPARENT for v in flat):
        return "clear"
    if any(v == BT_TRANSPARENT for v in flat):
        return "partial"
    return "opaque"


def bt_palette_at(env: dict, codes: dict, row: int, col: int) -> int:
    """The palette of one battlefield tile, FROM THE AUTHORED GRID.

    **THIS REPLACES THE TWO FIXED BANDS, AND THE HARDWARE IS WHY.** An
    attribute BYTE covers a 32 x 32 pixel region -- 4 x 4 tiles -- and holds
    FOUR independently selectable palettes, one per 16 x 16 pixel (2 x 2 tile)
    quadrant. The old `band_palette` collapsed that to "palette is a function
    of the tile row, changing only at row 12", which is a stricter rule than
    the hardware imposes and is what forced the battlefield's horizon down to
    tile row 12. 020-C §5 needs it higher, so the real rule is enforced
    instead: **each 2 x 2 tile quadrant must hold one palette, and any even
    tile row may be a boundary.**

    Outside the battlefield the interface owns the palette.
    """
    if row < BT_FIELD_ROWS:
        return codes[env["_grid"][row][min(col, BT_COLS - 1)]]["palette"]
    return BT_UI_PALETTE


def bt_quadrants():
    """Every attribute quadrant of the screen, as (arow, acol, q, tr, tc).

    One definition, used by the validator AND the emitter, so a quadrant the
    validator approved cannot be a different quadrant in the table.
    """
    for arow in range(8):
        for acol in range(8):
            for q in range(4):
                tr = arow * 4 + (q // 2) * 2
                tc = acol * 4 + (q % 2) * 2
                yield arow, acol, q, tr, tc


def bt_quadrant_palette(env: dict, codes: dict, tr: int, tc: int):
    """-> (palette, None) if the quadrant is uniform, else (None, disagreement).

    The four tiles of a 2 x 2 quadrant must agree. Tile rows past 29 do not
    exist; they are clamped onto row 29, which is inside the interface and
    uniform, so the clamp cannot invent a disagreement.
    """
    seen = {}
    for dr in range(2):
        for dc in range(2):
            r, c = min(tr + dr, 29), min(tc + dc, BT_COLS - 1)
            seen.setdefault(bt_palette_at(env, codes, r, c), []).append((c, r))
    if len(seen) == 1:
        return next(iter(seen)), None
    return None, seen


def load_battle(root: pathlib.Path) -> dict:
    """The battle resource set. Exactly one, like the tileset and sprites.

    `battle/resonance.marks` is REQUIRED as of 026-C: Resonance is production,
    and a tree without it would compile a game whose marked combatants have no
    sigils. The fixture trees get it for free because they symlink the whole
    `battle` directory; a tree that owns its own battle set needs its own file
    or a symlink -- the hazard that broke `make axis-fixture` the day
    `characters/` was added.
    """
    d = root / "battle"
    if not d.is_dir():
        raise AssetError(f"{root}/battle: the battle resource directory is "
                         f"missing")
    names = sorted(p.stem for p in d.glob("*.json"))
    if len(names) != 1:
        raise AssetError(f"{d}: found {len(names)} battle sets "
                         f"({', '.join(names) or 'none'}); M2-D compiles "
                         f"exactly one")
    path = d / f"{names[0]}.json"
    b = json.loads(path.read_text())
    b["_path"] = str(path)
    b["_name"] = names[0]
    b["_reso"] = parse_resonance(d / "resonance.marks")
    return b



# ======================= M2-F.5: FUNCTIONAL ABILITIES ========================
#: The closed set of eight statuses. **CLOSED**: 025 §8 forbids expanding it,
#: and the packing in `cb_st_*` has room for these and nothing else.
AB_STATUSES = ("none", "sleep", "paralysis", "confusion",
               "haste", "slow", "poison", "silence", "blind")
AB_KINDS = ("physical", "magical", "heal", "cleanse", "revive")
#: **F6-UI-001: THE COMMAND AN ABILITY APPEARS UNDER, AND IT IS RESOURCE
#: DEFINED.** MAGIC and SKILL displayed the same four-slot list because no
#: category existed anywhere -- `bt_sub_ability` resolved a row straight out of
#: `bt_char_abil` with no reference to `bt_cmd`, so every character's whole
#: list appeared under both commands and the two menus were indistinguishable.
#:
#: The default is DERIVED FROM THE AUTHORED `kind`, which is what makes the
#: classification the resource's rather than the runtime's: a `physical`
#: ability is a SKILL and everything else is MAGIC. On the shipped content that
#: is exactly the natural split -- LUNGE, FLURRY and GUARD are skills; the
#: spells, heals, the cleanse and the revival are magic -- so NO ability record
#: needed editing and no provisional assignment or balance parameter moved,
#: which 026-F-R2 §2 forbids doing merely to achieve menu separation.
#:
#: An explicit `category` key OVERRIDES the derivation, so future content can
#: classify freely without the engine learning a second rule.
AB_CATEGORIES = ("magic", "skill")


def ability_category(a: dict) -> int:
    """-> the index into AB_CATEGORIES this ability appears under."""
    explicit = a.get("category")
    if explicit is not None:
        return AB_CATEGORIES.index(explicit)
    return AB_CATEGORIES.index("skill" if a["kind"] == "physical" else "magic")
AB_COSTS = ("free", "mp", "hp", "limited")

#: The font's encoding, and the ONE definition of it on this side.
#: tile = WTEXT_TILE_BASE + (ascii - WTEXT_FIRST_CHAR). `support.wtext_tile`
#: computes the same thing from the documented contract rather than from
#: here, so the two cannot agree by construction.
WTEXT_TILE_BASE, WTEXT_FIRST_CHAR = 128, 32


def _tile(ch):
    return WTEXT_TILE_BASE + (ord(ch) - WTEXT_FIRST_CHAR)


def cost_suffix_text(a):
    """-> the THREE characters an ability's menu row shows for its cost.

    **025-G: TWO DIGITS FIT BY COLLAPSING THE UNIT, NOT BY WIDENING THE
    FIELD.** The menu column is already `6 * (10 + Q_CMD_HEADER) = 84`,
    exactly `Q_BUDGET_WORLD`, and a queued command is refused WHOLE -- so an
    eleventh character would mean a row that does not appear. Three
    characters hold either a one-digit amount with a two-letter unit or a
    two-digit amount with a one-letter unit, and that is the whole rule:

        free         '   '
        mp,  4       ' 4MP'[1:]  ->  '4MP'
        mp,  12      '12M'
        hp,  5       '5HP'
        hp,  10      '10H'
        limited      'X' + the LIVE count, filled in at run time

    Every amount the shipped content authors is a single digit, so this
    renders today's rows exactly as F5-UI-001 did -- the restriction is gone
    and the screen is unchanged.
    """
    ck = a.get("cost", "free")
    n = a.get("amount", 0)
    if ck == "free":
        return "   "
    if ck == "limited":
        # **UPPERCASE `X`, BECAUSE THE FONT HAS NO LOWERCASE.** The
        # repertoire is ASCII 32-94, so `wtext_tile('x')` falls outside it
        # and renders as a SPACE -- the suffix would have read `  3`.
        return "X??"            # the two digits come from `bt_charge_digits`
    unit = "MP" if ck == "mp" else "HP"
    return f"{n}{unit}" if n < 10 else f"{n}{unit[0]}"


def cost_suffix(a):
    """-> the three tile indices, as a ca65 byte list."""
    txt = cost_suffix_text(a)
    if txt == "X??":
        # The `x` is all that is known at build time; the runtime overwrites
        # the two question marks. They are emitted rather than left blank so
        # that a build whose charge lookup never runs shows `x??` -- visibly
        # wrong -- instead of a plausible `x  `.
        return f"{_tile('X')}, {_tile('?')}, {_tile('?')}"
    return ", ".join(str(_tile(c)) for c in txt)
AB_TARGETS = ("one_foe", "one_ally", "self", "all_foes", "all_allies",
              "random", "ko_ally")
#: Two reserved names the behaviour lists may use without an ability record:
#: the ordinary attack and the guard the existing resolver already implements.
AB_BUILTIN = ("ATTACK", "DEFEND")
#: The ids the two built-in commands take, from the top of the range so an
#: authored ability can never collide with one. Mirrored into the generated
#: include as `AB_BUILTIN_ATTACK` / `AB_BUILTIN_DEFEND`; a host test pins the
#: two against each other so a change here cannot leave the ROM behind.
AB_BUILTIN_IDS = {"ATTACK": 254, "DEFEND": 253}
#: 025-A D2's bound. `range_reject` takes an EIGHT-BIT modulus and the runtime
#: draws one sample over `sum(weight) * eligible_targets`, so the product must
#: fit a byte with four combatants a side. Refused at BUILD time, which makes
#: a biased modulus unrepresentable rather than runtime-checked.
AB_MAX_TARGETS = 4
#: How many abilities a character may carry. The battle submenu IS the
#: command column -- six rows, the last two reserved -- so four is what the
#: presentation affords, not an arbitrary cap.
AB_PER_CHARACTER = 4
#: The label stride: six characters, padded, plus a NUL terminator. Fixed so
#: the submenu can index it arithmetically instead of carrying a pointer
#: table, and mirrored into the ROM as `BT_ABIL_NAME_STRIDE`.
AB_NAME_STRIDE = 7
#: The empty-slot sentinel. $FF, for the reason `CB_EMPTY`, `ENT_FREE` and
#: `BT_NO_MARK` are: zero is ability 0 and ability 0 is a real spell.
AB_EMPTY = 0xFF

#: 026-G-R1: the battle command identities, MIRRORED from `world.inc`. The
#: compiler now emits a per-character command list, so it has to agree with the
#: runtime about which number is MAGIC -- `HostCommandVisibility` asserts the
#: mirror rather than trusting it, the way `HostBattlePanelMirror` already does
#: for the panel columns.
BT_CMD_ATTACK = 0
BT_CMD_MAGIC = 1
BT_CMD_COUNT = 6
#: The absent-command sentinel, $FF for the reason `AB_EMPTY` is.
BT_CMD_NONE = 0xFF


def command_blocks(cat_counts: list) -> tuple:
    """026-G-R1 -> one character's four command blocks from its category counts.

    `cat_counts[cat]` is how many abilities of that category the character has
    -- the figures already emitted as `bt_char_cat_count`, so nothing new is
    authored. -> `(cmds, row, next, prev)`, each `BT_CMD_COUNT + 2` bytes:

        cmds  row -> command, BT_CMD_NONE padded, and [BT_CMD_COUNT] = how many
        row   command -> the row it occupies, BT_CMD_NONE when it is omitted
        next  command -> the selectable command below it, wrapping
        prev  command -> the selectable command above it, wrapping

    **A FUNCTION RATHER THAN A LOOP BODY, BECAUSE CV04 IS UNREACHABLE IN
    CONTENT.** No shipped character lacks BOTH categories, so the only way to
    qualify the both-empty case is to drive the derivation directly -- the same
    reason `cost_suffix_text` is callable and `HostAbilityCostSuffix` drives
    amounts the content does not author.
    """
    shown = []
    for cmd in range(BT_CMD_COUNT):
        cat = cmd - BT_CMD_MAGIC
        if 0 <= cat < len(cat_counts) and cat_counts[cat] == 0:
            continue                    # the category is empty: omit it
        shown.append(cmd)
    # **ATTACK IS ALWAYS SELECTABLE AND THE CLAMP DEPENDS ON IT.** A character
    # with no selectable command at all would leave the cursor nowhere to go
    # and `cb_sync_actor`'s clamp nothing to clamp to; ATTACK carries no
    # category, so the list can never be empty -- asserted, not assumed.
    assert shown and shown[0] == BT_CMD_ATTACK, \
        f"a command list derived from {cat_counts} does not begin with ATTACK"
    cmds = shown + [BT_CMD_NONE] * (BT_CMD_COUNT - len(shown)) \
        + [len(shown), 0]
    row = [shown.index(c) if c in shown else BT_CMD_NONE
           for c in range(BT_CMD_COUNT)] + [0, 0]
    nxt, prv = [], []
    for c in range(BT_CMD_COUNT):
        below = [s for s in shown if s < c]
        above = [s for s in shown if s > c]
        if c in shown:
            i = shown.index(c)
            nxt.append(shown[(i + 1) % len(shown)])
            prv.append(shown[(i - 1) % len(shown)])
        else:
            # **A HIDDEN COMMAND STILL NEEDS AN ANSWER**, because the cursor
            # can be standing on one when the actor changes and a key pressed
            # before the clamp is seen. The nearest selectable in that
            # direction is what a player would expect, which is NOT the same as
            # stepping from where the hidden command would have sat -- a first
            # draft did that and DOWN from a hidden SKILL skipped DEFEND.
            nxt.append(above[0] if above else shown[0])
            prv.append(below[-1] if below else shown[-1])
    return cmds, row, nxt + [0, 0], prv + [0, 0]


#: 026-B: the Resonance authoring, read ONLY under `--resonance`.
#:
#: **IT IS NOT A `.json` AND THAT IS NOT A STYLE CHOICE.** `load_battle` globs
#: `battle/*.json` and refuses anything but exactly one match, so a second JSON
#: file there would break the production build on sight. A text asset also
#: suits the content: the sigils are pixel rows, exactly like
#: `.battlesprites`, and they use the same `.0123` alphabet.
RESO_BASE_MIN, RESO_BASE_MAX = 1, 85
RESO_BONUS_MIN, RESO_BONUS_MAX = 1, 15


def parse_resonance(path: pathlib.Path) -> dict:
    """-> {"apply": {ability: base}, "react": {ability: (element, n)},
           "marks": {element: 8 rows of 8}}

    Names are resolved against the authored abilities and elements by
    `validate_abilities`, not here: this function knows the FORMAT and the
    validator knows the CONTENT, which is the split every other asset in this
    tree uses.
    """
    if not path.exists():
        raise AssetError(f"{path}: the Resonance authoring is missing. Every "
                         f"resource tree needs it as of 026-C; a tree that "
                         f"symlinks the whole battle directory inherits it")
    out = {"apply": {}, "react": {}, "marks": {}}
    elem, rows = None, []

    def close(lineno):
        if elem is None:
            return
        if len(rows) != 8:
            raise AssetError(f"{path}:{lineno}: mark {elem!r} has "
                             f"{len(rows)} rows, expected 8")
        out["marks"][elem] = list(rows)

    for lineno, raw in enumerate(path.read_text().splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        head = line.split()
        if head[0] == "apply":
            close(lineno)
            elem, rows = None, []
            if len(head) != 3:
                raise AssetError(f"{path}:{lineno}: `apply <ABILITY> <base>`")
            try:
                base = int(head[2])
            except ValueError:
                raise AssetError(f"{path}:{lineno}: base {head[2]!r} is not "
                                 f"a number")
            if head[1] in out["apply"]:
                raise AssetError(f"{path}:{lineno}: {head[1]} applies twice")
            out["apply"][head[1]] = base
            continue
        if head[0] == "react":
            close(lineno)
            elem, rows = None, []
            if len(head) != 4:
                raise AssetError(f"{path}:{lineno}: "
                                 f"`react <ABILITY> <element> <sixteenths>`")
            try:
                bonus = int(head[3])
            except ValueError:
                raise AssetError(f"{path}:{lineno}: bonus {head[3]!r} is not "
                                 f"a number")
            if head[1] in out["react"]:
                raise AssetError(f"{path}:{lineno}: {head[1]} reacts twice")
            out["react"][head[1]] = (head[2], bonus)
            continue
        if head[0] == "mark":
            close(lineno)
            if len(head) != 2:
                raise AssetError(f"{path}:{lineno}: `mark <element>`")
            if head[1] in out["marks"]:
                raise AssetError(f"{path}:{lineno}: duplicate mark "
                                 f"{head[1]!r}")
            elem, rows = head[1], []
            continue
        if elem is None:
            raise AssetError(f"{path}:{lineno}: {line!r} is not a record and "
                             f"no `mark` is open")
        if len(line) != 8:
            raise AssetError(f"{path}:{lineno}: mark {elem!r} row is "
                             f"{len(line)} characters, expected 8")
        if any(c not in ".0123" for c in line):
            raise AssetError(f"{path}:{lineno}: mark {elem!r} row {line!r} "
                             f"has a character outside '.0123'")
        rows.append([0 if c == "." else int(c) for c in line])
    close(len(path.read_text().splitlines()))
    if not out["apply"]:
        raise AssetError(f"{path}: no ability applies a mark, so nothing can "
                         f"resonate")
    if not out["react"]:
        raise AssetError(f"{path}: no ability reacts to a mark, so no "
                         f"reaction is reachable")
    return out


def validate_abilities(b: dict, chars: list) -> dict:
    """FA09 and EA05: the ability and behaviour definitions, checked.

    **EVERY REJECTION NAMES THE ABILITY**, because a build error that says
    only "invalid ability" sends an author hunting through a list.
    """
    where = b["_path"]
    abil = b.get("abilities") or []
    if not abil:
        return b
    names = {}
    for i, a in enumerate(abil):
        n = a.get("name", "")
        tag = f"{where}: ability {i} ({n or 'unnamed'})"
        if not n or len(n) > 6:
            raise AssetError(f"{tag}: the name must be 1-6 characters -- the "
                             f"menu column's label width")
        if any(not (32 <= ord(c) <= 94) for c in n):
            raise AssetError(f"{tag}: the name leaves the font's ASCII 32-94 "
                             f"repertoire")
        if n in names:
            raise AssetError(f"{tag}: duplicate of ability {names[n]}")
        if n in AB_BUILTIN:
            raise AssetError(f"{tag}: {n} is a built-in command and may not "
                             f"also be an ability record")
        names[n] = i
        kind = a.get("kind")
        if kind not in AB_KINDS:
            raise AssetError(f"{tag}: kind {kind!r} is not one of {AB_KINDS}")
        tmode = a.get("target")
        if tmode not in AB_TARGETS:
            raise AssetError(f"{tag}: target {tmode!r} is not one of "
                             f"{AB_TARGETS}")
        ck = a.get("cost", "free")
        if ck not in AB_COSTS:
            raise AssetError(f"{tag}: cost {ck!r} is not one of {AB_COSTS}")
        amount = a.get("amount", 0)
        if ck == "free":
            if amount:
                raise AssetError(f"{tag}: a free ability may not carry an "
                                 f"amount ({amount})")
        elif not 1 <= amount <= 99:
            # **025-G LIFTED THIS FROM 1-9 BY RENDERING THE SUFFIX HERE.**
            # F5-UI-001 shipped a runtime emitter that added the amount to
            # the `'0'` glyph, so 10 became the glyph after `'9'` -- wrong
            # rather than clipped -- and the bound existed to make that
            # unreachable. The suffix is now rendered at BUILD TIME, to tile
            # indices, by `cost_suffix` below: two digits fit the same three
            # characters by collapsing `MP` to `M`, so no field widened and
            # no queue byte moved. 99 is the real bound: three characters
            # cannot hold a third digit and a unit together.
            raise AssetError(f"{tag}: cost kind {ck} needs an amount of "
                             f"1-99; {amount} does not fit the menu row's "
                             f"three-character cost suffix")
        if ck == "limited":
            if a.get("slot") not in (0, 1):
                raise AssetError(f"{tag}: a limited-use ability needs slot 0 "
                                 f"or 1 -- `cb_limit` holds two nibbles")
            if not 1 <= amount <= 15:
                # The nibble's own bound. It is LOOSER than the 1-9 check
                # above, which the menu's one-digit suffix imposes on every
                # cost kind -- both are kept because they fail for different
                # reasons: 16 charges cannot be STORED, and 10 cannot be
                # DISPLAYED. Relaxing the display bound must not quietly
                # relax the storage one.
                raise AssetError(f"{tag}: limited-use charges are a NIBBLE, "
                                 f"so 1-15; {amount} is unrepresentable")
        elif "slot" in a:
            raise AssetError(f"{tag}: slot is meaningful only for a "
                             f"limited-use cost")
        for f, lo, hi in (("power", 0, 255), ("flat", 0, 255),
                          ("accuracy", 5, 100), ("hits", 1, 8),
                          ("status_chance", 0, 100), ("status_dur", 0, 15)):
            v = a.get(f)
            if v is not None and not lo <= v <= hi:
                raise AssetError(f"{tag}: {f} is {v}, outside {lo}-{hi}")
        st = a.get("status", "none")
        if st not in AB_STATUSES:
            raise AssetError(f"{tag}: status {st!r} is not one of the closed "
                             f"set {AB_STATUSES}")
        if st != "none" and kind != "cleanse":
            if not a.get("status_chance"):
                raise AssetError(f"{tag}: applies {st} with no status_chance, "
                                 f"so it could never land")
            if not a.get("status_dur"):
                raise AssetError(f"{tag}: applies {st} with no status_dur")
        # ---- the kind/target agreements that would otherwise be silent ----
        if kind == "revive" and tmode != "ko_ally":
            raise AssetError(f"{tag}: a revival must target ko_ally")
        if kind != "revive" and tmode == "ko_ally":
            raise AssetError(f"{tag}: only a revival may target ko_ally -- "
                             f"§5.3 forbids healing-induced revival, and this "
                             f"is where that is made unrepresentable")
        if kind == "cleanse" and st == "none":
            raise AssetError(f"{tag}: a cleanse must name the status it "
                             f"removes")
        if kind == "heal" and tmode in ("one_foe", "all_foes", "random"):
            raise AssetError(f"{tag}: a heal targets allies or self, not "
                             f"{tmode}")
        # ---- Resonance is authored in `resonance.marks`, never here ----
        # **THE OLD MESSAGE WAS INACCURATE AND 026-A RECORDS IT.** It said the
        # record's mark fields "are emitted inert"; nothing was emitted at
        # all, in any form, which is why 026-D is "add the fields" rather
        # than "activate them". The refusal itself is RETAINED and is now
        # permanent rather than milestone-scoped: a mark belongs to an
        # ability's ELEMENT and to `resonance.marks`, so a per-ability `mark`
        # key would be a second place for the same fact to live.
        if a.get("mark") or a.get("mark_base"):
            raise AssetError(f"{tag}: a mark is not authored on the ability "
                             f"record. Its TYPE is the ability's own "
                             f"`element` and its probability is an `apply` "
                             f"record in battle/resonance.marks")
        cat = a.get("category")
        if cat is not None and cat not in AB_CATEGORIES:
            raise AssetError(
                f"{tag}: category {cat!r} is not one of "
                f"{', '.join(AB_CATEGORIES)}. The default is derived from the "
                f"authored `kind` -- physical is a SKILL and everything else "
                f"is MAGIC -- so the key is only needed to override that")
        el = a.get("element", "none")
        if el not in b.get("elements", ["none"]):
            raise AssetError(f"{tag}: element {el!r} is not one of the "
                             f"authored elements")
    b["_abil_index"] = names

    # ---- 026-C: resolve the Resonance authoring against the abilities ----
    if True:
        reso = b["_reso"]
        where = "battle/resonance.marks"
        by_name = {a["name"]: a for a in abil}
        for who in sorted(set(reso["apply"]) | set(reso["react"])):
            if who not in by_name:
                raise AssetError(f"{where}: {who} is not an authored ability")
        for who, base in sorted(reso["apply"].items()):
            a = by_name[who]
            if not RESO_BASE_MIN <= base <= RESO_BASE_MAX:
                raise AssetError(
                    f"{where}: {who}'s mark base is {base}; the authorized "
                    f"range is {RESO_BASE_MIN}..{RESO_BASE_MAX}. Zero would "
                    f"be indistinguishable from applying no mark, and the "
                    f"runtime caps the total at {RESO_BASE_MAX} anyway, so a "
                    f"larger base is an authored figure the game cannot show")
            if a.get("element", "none") == b["elements"][0]:
                raise AssetError(
                    f"{where}: {who} applies a mark and its element is "
                    f"{b['elements'][0]!r}. **A MARK'S TYPE IS THE ABILITY'S "
                    f"ELEMENT**, and element 0 is the value that means NO "
                    f"MARK, so the application could never be observed")
            if a["kind"] not in ("physical", "magical"):
                raise AssetError(
                    f"{where}: {who} is a {a['kind']} and may not apply a "
                    f"mark. `reso_mark` is reached from the DAMAGE arm's "
                    f"claim, so a restorative ability's mark would never be "
                    f"applied -- refused here rather than left to look like "
                    f"a runtime defect")
        for who, (el, bonus) in sorted(reso["react"].items()):
            a = by_name[who]
            if not RESO_BONUS_MIN <= bonus <= RESO_BONUS_MAX:
                raise AssetError(
                    f"{where}: {who}'s reaction bonus is {bonus}; the range "
                    f"is {RESO_BONUS_MIN}..{RESO_BONUS_MAX} SIXTEENTHS -- 4 "
                    f"is +25% and 8 is +50%, which is 026 §9's provisional "
                    f"range. The runtime masks to four bits")
            if a["kind"] not in ("physical", "magical"):
                raise AssetError(
                    f"{where}: {who} is a {a['kind']} and may not react. A "
                    f"reaction scales the magnitude `damage` produced, and a "
                    f"restorative ability has none to scale")

    # ---- behaviours ---------------------------------------------------
    behav = b.get("behaviours") or {}
    classes = ("aggressive", "passive", "caster", "support")
    for cls in classes:
        rules = behav.get(cls)
        if not rules:
            raise AssetError(f"{where}: behaviour class {cls!r} has no rules; "
                             f"every class an enemy definition can name needs "
                             f"a bounded fallback")
        if len(rules) > 8:
            raise AssetError(f"{where}: behaviour {cls!r} has {len(rules)} "
                             f"rules and the list holds 8")
        total = 0
        for j, r in enumerate(rules):
            an = r.get("ability")
            w = r.get("weight", 0)
            tag = f"{where}: behaviour {cls!r} rule {j} ({an})"
            if not 1 <= w <= 63:
                raise AssetError(f"{tag}: weight {w} is outside 1-63")
            total += w
            if an in AB_BUILTIN:
                continue
            if an not in names:
                raise AssetError(f"{tag}: names no such ability")
            a = abil[names[an]]
            # **A GROUP-TARGET ABILITY IN A BEHAVIOUR LIST IS A BUILD ERROR,
            # FOR THE SAME REASON AN MP COST IS.** `tseq_build` reads
            # `BT_F_ALL` to decide whether a group-capable ability strikes one
            # combatant or every one, and that flag is the PLAYER's choice --
            # `bt_sub_publish` clears it and SELECT toggles it. An enemy never
            # writes it, so an enemy casting a group ability would follow
            # whatever the player last chose. Unrepresentable beats
            # runtime-checked: there is no spare bank-5 byte for an
            # actor-side test, and a latent dependency on scene state is worse
            # than a refused build.
            if a.get("target") in ("all_foes", "all_allies"):
                raise AssetError(
                    f"{tag}: ability {an} targets {a['target']} and a "
                    f"BEHAVIOUR LIST may not carry a group-target ability -- "
                    f"whether it strikes one or all is the PLAYER's BT_F_ALL "
                    f"choice, which no enemy writes. Give the enemy a "
                    f"single-target or random-target ability")
            # **EA05: ENEMIES HAVE NO MP, SO AN MP COST IS A BUILD ERROR.**
            if a.get("cost") == "mp":
                raise AssetError(
                    f"{tag}: ability {an} has an MP cost and ENEMIES HAVE NO "
                    f"MP -- enemy costs must be free, HP or limited-use. "
                    f"Unrepresentable rather than runtime-checked")
        if total * AB_MAX_TARGETS > 255:
            raise AssetError(
                f"{where}: behaviour {cls!r} weights total {total}, and the "
                f"runtime draws ONE sample over weight x targets -- "
                f"{total} x {AB_MAX_TARGETS} = {total * AB_MAX_TARGETS} "
                f"exceeds the 8-bit modulus `range_reject` takes. Reduce the "
                f"weights; the DISTRIBUTION is what matters, not the scale")

    # ---- which abilities each CHARACTER may choose, FA08 ----------------
    # **BY NAME, AND BOTH SIDES OF THE NAME ARE CHECKED.** The list is keyed
    # by character name rather than by roster index, so reordering the roster
    # cannot hand one character another's spell list; and an unknown character
    # or an unknown ability is a BUILD error rather than a menu row that
    # selects nothing. `AB_EMPTY` pads, because the submenu walks a constant
    # four slots -- a count would be a population figure and nothing may
    # iterate on one.
    roster_names = [c["name"] for c in chars]
    pa = b.get("party_abilities") or {}
    for cname in pa:
        if cname not in roster_names:
            raise AssetError(
                f"{where}: party_abilities names {cname!r}, which is not in "
                f"the roster ({', '.join(roster_names)})")
    flat = []
    for cname in roster_names:
        got = pa.get(cname) or []
        if len(got) > AB_PER_CHARACTER:
            raise AssetError(
                f"{where}: {cname} has {len(got)} abilities and the battle "
                f"submenu holds {AB_PER_CHARACTER} -- the command column is "
                f"six rows and the last two are reserved")
        for an in got:
            if an in AB_BUILTIN:
                raise AssetError(
                    f"{where}: {cname} lists {an}, which is a BUILT-IN "
                    f"command and already has its own menu row")
            if an not in names:
                raise AssetError(
                    f"{where}: {cname} lists ability {an!r}, which is not "
                    f"defined")
            # **A RANDOM-TARGET ABILITY OFFERS THE PLAYER NO CHOICE**, so it
            # cannot sit in a character's menu: the submenu would enter target
            # selection with a cursor the resolution ignores. Refused here
            # rather than guarded in bank 4, because a guard on an
            # unrepresentable state is dead code pretending to be a safeguard.
            if abil[names[an]].get("target") == "random":
                raise AssetError(
                    f"{where}: {cname} lists {an}, whose target mode is "
                    f"RANDOM -- the player chooses nothing, so it cannot be "
                    f"a menu entry. Random targeting is for enemy behaviour")
        flat += [names[an] for an in got]
        flat += [AB_EMPTY] * (AB_PER_CHARACTER - len(got))
    b["_char_abil"] = flat
    return b


def _validate_mark_placement(b: dict, root: pathlib.Path) -> dict:
    """026-E: prove every Resonance sigil's placement AT COMPILE TIME.

    **THE GEOMETRY IS FULLY DETERMINED HERE, SO THIS IS A PROOF RATHER THAN AN
    OBSERVATION.** A party sigil sits at `(party_x - 8, party_y - 8)` and an
    enemy's at the formation's own cursor position less 8 in y; both tables are
    emitted from this file. A runtime check can only report the states it
    happened to reach, which for eight simultaneous marks is a state no
    authored content produces -- 026-B had to inject it. So the bound is
    computed over EVERY combination the content can ever show, and the runtime
    qualification confirms the computed figure rather than standing in for it.

    Three things are refused:

      * a sigil not wholly on screen. The NES does not display a sprite whose
        y reaches 239, so the last usable row is 231.
      * a sigil sharing an 8x8 box with its own combatant's selection cursor.
        A marked combatant that is also the current target must show two
        distinguishable indicators, not one over the other -- 020-E §4.3's
        rule about an indicator sitting on the artwork, applied to indicators
        sitting on each other.
      * a per-scanline sprite count above the hardware's EIGHT, with every
        combatant marked at once. The party contributes two sprites per
        scanline by construction -- `validate_battle` already enforces the
        28-pixel stagger against a 24-pixel sprite -- and each sigil
        contributes one over its own eight scanlines.

    -> {"peak": the worst per-scanline count, "at": the scanline}
    """
    where = root / "battle" / "resonance.marks"
    SCREEN_W, LAST_ROW = 256, 231

    # ---- every sigil the content can ever draw --------------------------
    sig = []                                   # (label, x, y)
    for slot, y in enumerate(b["party_y"]):
        back = slot in b.get("party_back_row", [])
        x = b["party_back_x"] if back else b["party_front_x"]
        sig.append((f"party slot {slot}", x - 8, y - 8))
    per_form = []
    for f in b["formations"]:
        this = []
        for n, m in enumerate(f["members"]):
            e = m["_enemy"]
            cx = m["col"] * 8 + e["_w"] * 8
            cy = m["row"] * 8 + e["_h"] * 4 - 4
            this.append((f"{f['name']} enemy {n}", cx, cy - 8, cy))
        per_form.append(this)
        sig += [(lab, x, y) for lab, x, y, _c in this]

    for lab, x, y in sig:
        if not 0 <= x <= SCREEN_W - 8:
            raise AssetError(
                f"{where}: the Resonance sigil for {lab} would be drawn at "
                f"x={x}, which is not wholly on screen")
        if y < 0:
            raise AssetError(
                f"{where}: the Resonance sigil for {lab} would be drawn at "
                f"y={y}, above the top of the screen. A sigil sits EIGHT "
                f"PIXELS ABOVE its combatant, so this is the party arm's "
                f"reachable bound -- a member too high, not too low")
        if y > LAST_ROW:
            raise AssetError(
                f"{where}: the Resonance sigil for {lab} would be drawn at "
                f"y={y}; the NES does not display a sprite whose y reaches "
                f"239, so the last usable row is {LAST_ROW}")

    for this in per_form:
        for lab, x, y, cy in this:
            if y == cy:
                raise AssetError(
                    f"{where}: {lab}'s sigil and its selection cursor would "
                    f"share one 8x8 box at y={y}; a marked combatant that is "
                    f"also the current target must show two distinguishable "
                    f"indicators")

    # ---- the per-scanline bound, over every formation -------------------
    # A sprite at OAM y occupies scanlines y+1 .. y+8. A party member is
    # 16x24, which is two sprites wide and therefore TWO per scanline over its
    # own 24 rows; `validate_battle`'s stagger check is what keeps that from
    # becoming four.
    peak, at, worst_form = 0, None, None
    fx_peak, fx_at, fx_form, fx_fam = 0, None, None, None
    for i, this in enumerate(per_form):
        rows = [0] * 262
        for slot, y in enumerate(b["party_y"]):
            for sl in range(y + 1, y + 1 + BT_SPRITE_H):
                rows[sl] += 2
        for _lab, _x, y in [(l, x, yy) for l, x, yy in sig
                            if l.startswith("party")]:
            for sl in range(y + 1, y + 9):
                rows[sl] += 1
        for _lab, _x, y, cy in this:
            for sl in range(y + 1, y + 9):
                rows[sl] += 1
            for sl in range(cy + 1, cy + 9):        # the selection cursor
                rows[sl] += 1
        # ---- BPI-002: THE ACTION EFFECT IS SPRITES TOO ------------------
        # **AND IT LANDS ON THE SIGIL'S OWN ANCHOR**, because the effect
        # player calls the same `bt_mark_pos_any`. So the bound is computed
        # over every (formation, target, family) combination the content can
        # reach, not over a representative one: one effect is on screen at a
        # time, so the worst family at the worst anchor is added to the
        # already-worst mark configuration.
        #
        # This is deliberately PESSIMISTIC. VP13 suppresses the struck
        # combatant's own sigil while its action plays, so "every combatant
        # marked AND an effect drawn on one of them" is a state the runtime
        # cannot actually reach -- which is the right direction for a bound
        # that must hold at build time against content nobody has played yet.
        for _lab, _ax, ay in sig:
            for fam, (_shape, _nf, ncells, cells) in BT_FX_TABLE.items():
                add = [0] * 262
                # **THE BIAS MUST BE APPLIED HERE TOO.** The emitted layout
                # carries it, so a bound computed from the authored offsets
                # alone describes positions the runtime never draws at.
                _bx, by = FX_SIDE[fam]
                for dx, dy0 in cells[:ncells]:
                    dy = dy0 + by
                    for sl in range(ay + dy + 1, ay + dy + 9):
                        if 0 <= sl < 262:
                            add[sl] += 1
                combined = [r + a for r, a in zip(rows, add)]
                hi = max(combined)
                if hi > fx_peak:
                    fx_peak, fx_at = hi, combined.index(hi)
                    fx_form = b["formations"][i]["name"]
                    fx_fam = fam
        hi = max(rows)
        if hi > peak:
            peak, at, worst_form = hi, rows.index(hi), b["formations"][i]["name"]
    if peak > 8:
        raise AssetError(
            f"{where}: with every combatant marked, {worst_form} would place "
            f"{peak} sprites on scanline {at} and the hardware shows EIGHT. "
            f"Marks are sprites; the party already contributes two per "
            f"scanline and each sigil adds one")
    if fx_peak > 8:
        raise AssetError(
            f"{where}: with every combatant marked AND presentation family "
            f"{fx_fam}'s effect drawn, {fx_form} would place {fx_peak} "
            f"sprites on scanline {fx_at} and the hardware shows EIGHT. "
            f"BPI-002's action effect adds one sprite per cell it draws on "
            f"that line, on the sigil's own anchor")
    # **TWO FIGURES, NOT ONE, BECAUSE THEY ARE TWO CLAIMS.** `peak` is 026-B's
    # marks-only bound and `EmulatedResonanceOccupancy` confirms it
    # independently on the real PPU; `fx_peak` is BPI-002's bound with an
    # action effect composed on top of it, which no runtime oracle has
    # confirmed because VP13 makes the state unreachable. Collapsing them into
    # one number would quietly retire the measured confirmation.
    return {"peak": peak, "at": at, "formation": worst_form,
            "fx_peak": fx_peak, "fx_at": fx_at, "fx_formation": fx_form,
            "fx_family": fx_fam}


def fx_shape_frame_names() -> list:
    """The effect sheet's icon names, in the order the tile indices must take.

    ONE DEFINITION, because three places need it: the authoring check below,
    the tile-base resolution in `emit_battle_inc`, and the host test that
    asserts the sheet still carries them. A second copy is the shape this
    project has paid for six times.
    """
    return [f"fx_{shape}_{frame}"
            for shape in FX_SHAPES for frame in range(FX_SHAPE_FRAMES)]


def _validate_fx_icons(icons: dict, path: pathlib.Path) -> None:
    """Refuse an effect sheet whose frames are missing or out of order.

    **THE RUNTIME COMPUTES `shape_base + frame` AND CANNOT CHECK EITHER.** A
    missing frame would shift every later tile index by one and a reordered one
    would animate backwards -- both of which assemble cleanly, render
    plausible artwork, and are invisible to every oracle that reads state. So
    the order is a BUILD error, the same way `BT_TILE_*` names an index rather
    than a tile and a renamed battlefield tile fails the build.
    """
    want = fx_shape_frame_names()
    missing = [n for n in want if n not in icons]
    if missing:
        raise AssetError(
            f"{path}: no effect artwork for {', '.join(missing)}. BPI-002's "
            f"presentation families index {len(FX_SHAPES)} shapes of "
            f"{FX_SHAPE_FRAMES} frames and the runtime computes "
            f"`shape_base + frame`, so every frame must exist")
    order = [n for n in icons if n in set(want)]
    if order != want:
        raise AssetError(
            f"{path}: the effect frames are authored as {order} and the "
            f"runtime needs {want} -- a frame out of order animates backwards "
            f"and renders perfectly plausible artwork while doing it")


def _resonance_icons(b: dict, icons: dict, root: pathlib.Path) -> dict:
    """Validate the authored marks against the ELEMENTS and merge the sigils
    into the icon set, so they take tile indices and CHR through the one path
    the indicators already use -- and so the EXISTING sprite-pattern budget
    check counts them. Merging later would bypass it.

    **EVERY APPLIED ELEMENT NEEDS A SIGIL AND NO OTHER ELEMENT MAY HAVE ONE.**
    A missing sigil is R18 violated silently -- a mark that is set, expires and
    reacts while nothing on the screen ever said so, which is the "invisible or
    stale marks" negative control's subject. A surplus sigil is 16 bytes of CHR
    and a tile index spent on something unreachable.
    """
    reso = b["_reso"]
    elements = b.get("elements", ["none"])
    where = root / "battle" / "resonance.marks"

    for name, (el, _n) in sorted(reso["react"].items()):
        if el not in elements:
            raise AssetError(f"{where}: {name} reacts to {el!r}, which is not "
                             f"one of the authored elements")
        if el == elements[0]:
            raise AssetError(f"{where}: {name} reacts to {elements[0]!r}, "
                             f"which is element 0 and therefore the value "
                             f"that means NO MARK -- nothing can carry it")

    applied = set()
    for a in b.get("abilities", []):
        if a["name"] in reso["apply"]:
            applied.add(a.get("element", "none"))

    missing = sorted(applied - set(reso["marks"]))
    if missing:
        raise AssetError(f"{where}: no mark artwork for {', '.join(missing)}, "
                         f"and an ability applies a mark of that element. A "
                         f"mark nothing draws is R18 violated silently")
    surplus = sorted(set(reso["marks"]) - applied)
    if surplus:
        raise AssetError(f"{where}: mark artwork for {', '.join(surplus)}, "
                         f"which no ability applies -- 16 bytes of CHR and a "
                         f"tile index each, spent on something unreachable")

    merged = dict(icons)
    for el in elements:
        if el in reso["marks"]:
            key = f"mark_{el}"
            if key in merged:
                raise AssetError(f"{where}: {key!r} collides with an icon in "
                                 f"{root / b['icon_sheet']}")
            merged[key] = reso["marks"][el]
    return merged


def validate_battle(b: dict, root: pathlib.Path) -> dict:
    """Every check the runtime cannot make. Raises AssetError on bad content.

    THE ATTRIBUTE-QUADRANT CHECK IS THE ONE THAT EARNS ITS KEEP. §6 and §8
    require background palette usage and attribute-quadrant boundaries be
    qualified; a 2x2-tile quadrant holding two palettes is unrepresentable on
    the hardware, and the failure mode is terrain in the wrong colours rather
    than anything that looks like a bug. So it is a BUILD error naming the
    quadrant.
    """
    where = b["_path"]
    tiles = parse_battle_tiles(root / b["tile_sheet"])

    # ---- FOUR CHARACTER SHEETS, ONE PER PARTY SLOT ----
    # §7 asks for four VISUALLY DISTINGUISHABLE battle characters, and the
    # architect required genuinely different designs rather than four
    # palettes of one silhouette. So each slot has its own sheet, and every
    # sheet must carry THE SAME POSES IN THE SAME ORDER -- the BT_POSE_*
    # constants name a pose index, and a sheet that reordered or renamed one
    # would silently make `BT_POSE_ATTACK` mean something else for that
    # character.
    sheets = b.get("character_sheets")
    if not isinstance(sheets, list) or len(sheets) != PTY_MAX:
        raise AssetError(
            f"{b['_path']}: character_sheets must list {PTY_MAX} sheets, one "
            f"per party slot; found "
            f"{len(sheets) if isinstance(sheets, list) else 0}")
    per_char = []
    reference = None
    for i, rel in enumerate(sheets):
        frames = parse_pose_sheet(root / rel)
        names = list(frames)
        if reference is None:
            reference = names
        elif names != reference:
            raise AssetError(
                f"{root / rel}: the poses are {names}, and character sheet 0 "
                f"has {reference}. Every sheet must carry the same poses in "
                f"the same order, because BT_POSE_* names an INDEX.")
        per_char.append(frames)
    icons = parse_icon_sheet(root / b["icon_sheet"])
    _validate_fx_icons(icons, root / b["icon_sheet"])
    icons = _resonance_icons(b, icons, root)
    b["_tiles"] = tiles
    b["_chars"] = per_char
    b["_frames"] = per_char[0]      # the pose NAMES, shared by every sheet
    b["_icons"] = icons
    # ---- IDENTICAL TILE PATTERNS SHARE ONE CHR INDEX ----
    # **THIS IS WHAT MAKES 020-C §4's SIZE HIERARCHY AFFORDABLE.** Taken
    # naively, a 32x32 grub + a 48x48 + a 64x64 boss + an 80x80 is 216 tiles
    # of enemy against a 128-tile window that already holds 25 tiles of
    # terrain and interface. But a large creature is mostly uniform interior
    # and every enemy's FILLER tile is the same tile, so the distinct patterns
    # are far fewer than the cells.
    #
    # Deduplicating in the COMPILER rather than by hand is deliberate: an
    # artist authoring a 10x10 creature must not have to notice that two of
    # its hundred cells happen to match.
    #
    # `backdrop` MUST END UP AT INDEX 0 -- the composition clears to tile 0 --
    # and it does, because it is the first tile in the sheet.
    # ---- WHO MAY BE TRANSPARENT ----
    # Only enemy artwork: there is nothing behind a terrain or interface tile,
    # so a `.` there would encode as colour 0 and read as a black hole. The
    # enemy names are collected first so this can be checked before anything
    # is encoded.
    enemy_tile_names = {t for e in b.get("enemies", [])
                        for row in (e.get("tiles") or []) for t in row}
    for name, rows in tiles.items():
        clear = any(v == BT_TRANSPARENT for row in rows for v in row)
        if clear and name not in enemy_tile_names:
            raise AssetError(
                f"{root / b['tile_sheet']}: tile {name!r} uses `.` "
                f"(transparent) and is not part of any enemy. Only enemy "
                f"artwork is composited over something; a transparent pixel "
                f"anywhere else would encode as colour 0, which is the opaque "
                f"shared backdrop.")
    b["_opaque_tiles"] = {
        name: rows for name, rows in tiles.items()
        if not any(v == BT_TRANSPARENT for row in rows for v in row)}
    patterns = {name: bytes(encode_tile(rows))
                for name, rows in b["_opaque_tiles"].items()}
    b["_patterns"] = patterns
    if next(iter(tiles)) != "backdrop":
        raise AssetError(
            f"{root / b['tile_sheet']}: the first tile must be `backdrop`; "
            f"the composition clears the battlefield to tile 0")

    # ---- the code legend ----
    codes = b.get("codes")
    if not isinstance(codes, dict) or not codes:
        raise AssetError(f"{where}: 'codes' must be a non-empty object")
    for code, spec in codes.items():
        if len(code) != 1:
            raise AssetError(f"{where}: code {code!r} is not one character")
        if spec["tile"] not in tiles:
            raise AssetError(f"{where}: code {code!r} names tile "
                             f"{spec['tile']!r}, which the sheet does not "
                             f"define")
        if not 0 <= spec["palette"] <= 3:
            raise AssetError(f"{where}: code {code!r} has palette "
                             f"{spec['palette']}, outside 0-3")

    # ---- environments ----
    envs = b.get("environments")
    if not isinstance(envs, list) or len(envs) < 2:
        raise AssetError(f"{where}: §6 requires at least two environments; "
                         f"found {len(envs) if isinstance(envs, list) else 0}")
    outdoor = False
    for env in envs:
        name = env.get("name", "?")
        if len(name) > BT_NAME_MAX:
            raise AssetError(f"{where}: environment name {name!r} is longer "
                             f"than {BT_NAME_MAX}")
        for ch in name:
            if not FONT_FIRST_CHAR <= ord(ch) <= FONT_LAST_CHAR:
                raise AssetError(f"{where}: environment name {name!r} has "
                                 f"{ch!r}, which the production font lacks")
        grid = parse_battlefield(root / env["grid"])
        env["_grid"] = grid
        pal = env.get("palettes")
        if not isinstance(pal, list) or len(pal) != 4 \
                or any(len(p) != 4 for p in pal):
            raise AssetError(f"{where}: environment {name!r} needs four "
                             f"palettes of four colours")
        if name == "MEADOW":
            outdoor = True
        for r, row in enumerate(grid):
            for c, ch in enumerate(row):
                if ch not in codes:
                    raise AssetError(
                        f"{root / env['grid']}: row {r} column {c} uses code "
                        f"{ch!r}, which the legend does not define")
        # **EVERY 2x2 TILE QUADRANT MUST HOLD ONE PALETTE.** That is the
        # actual hardware rule, and it is strictly weaker than the two fixed
        # bands it replaces: a palette boundary may fall on ANY even tile row
        # or column. 020-C §5 needs a high horizon, which the bands forbade.
        for arow, acol, q, tr, tc in bt_quadrants():
            pal, bad = bt_quadrant_palette(env, codes, tr, tc)
            if pal is None:
                detail = "; ".join(
                    f"palette {k} at " + ",".join(f"({c},{r})" for c, r in v)
                    for k, v in sorted(bad.items()))
                # THE WORDING IS DELIBERATE. `gen_world_assets.py` is
                # forbidden from ever saying "more than one palette" or "must
                # share a palette" -- `HostWorldValidationRejects` enforces
                # it -- because the M1-A erratum made exactly that claim about
                # a WORLD MAP attribute byte, where it is FALSE: a byte holds
                # four independent 16x16 quadrants. Here the claim is about
                # one 16x16 quadrant, where it is TRUE. Same hardware, two
                # different-sized regions, and that is 020-C §7's
                # documentation correction. So the guard stays as it is and
                # the message says it another way.
                raise AssetError(
                    f"{root / env['grid']}: the attribute quadrant at tile "
                    f"({tc},{tr}) holds two different palettes -- {detail}. "
                    f"An attribute byte covers a 32x32 pixel region, 4x4 "
                    f"tiles, and selects a palette independently for each of "
                    f"its four 16x16 pixel quadrants -- so all four tiles of "
                    f"one quadrant take the same palette and a boundary must "
                    f"be on an even tile row and column.")
        env["_pal_of"] = {
            (tc, tr): bt_quadrant_palette(env, codes, tr, tc)[0]
            for _a, _b, _q, tr, tc in bt_quadrants()}
    if not outdoor:
        raise AssetError(f"{where}: §6 requires one OUTDOOR environment and "
                         f"none is named MEADOW")

    # ---- enemies ----
    enemies = {}
    for e in b.get("enemies", []):
        name = e.get("name", "?")
        grid = e.get("tiles")
        if not isinstance(grid, list) or not grid:
            raise AssetError(f"{where}: enemy {name!r} has no tiles")
        h = len(grid)
        w = len(grid[0])
        if any(len(r) != w for r in grid):
            raise AssetError(f"{where}: enemy {name!r} is not rectangular")
        if w % 2 or h % 2:
            raise AssetError(
                f"{where}: enemy {name!r} is {w}x{h} TILES and both must be "
                f"even. An attribute quadrant is 2x2 tiles, so an odd-sized "
                f"enemy placed on an even boundary would share a quadrant "
                f"with the battlefield and one of the two would be drawn in "
                f"the wrong palette.")
        for r in grid:
            for t in r:
                if t not in tiles:
                    raise AssetError(f"{where}: enemy {name!r} names tile "
                                     f"{t!r}, which the sheet does not define")
        if not 0 <= e.get("palette", -1) <= 3:
            raise AssetError(f"{where}: enemy {name!r} has no palette 0-3")
        e["_w"], e["_h"] = w, h
        # ---- §4's SIZE HIERARCHY, and the ACTUAL ARTWORK BOUNDS ----
        cls = bt_size_class(w * 8, h * 8)
        if cls is None:
            raise AssetError(
                f"{where}: enemy {name!r} is {w * 8}x{h * 8} pixels, which is "
                f"outside 020-C §4's size hierarchy "
                f"({', '.join(f'{n} {lo}-{hi}' for n, lo, hi in BT_SIZE_CLASSES)}"
                f"). An enemy must fall in exactly one class.")
        e["_class"] = cls
        # **THE MASK REPLACES THE FILLER COLOUR.** 020-D §3. An enemy's
        # see-through pixels are `.` in the sheet, not a colour chosen to
        # match the ground, so `filler` is gone and an enemy that still
        # declares one is a stale resource rather than a silently ignored
        # field.
        if "filler" in e:
            raise AssetError(
                f"{where}: enemy {name!r} declares a `filler` colour. 020-D "
                f"§3 replaced it with an explicit transparency mask -- use "
                f"`.` in the tile sheet for see-through pixels.")
        kinds = collections.Counter(
            bt_cell_kind(tiles[t]) for r in grid for t in r)
        if kinds["clear"] + kinds["partial"] == 0:
            raise AssetError(
                f"{where}: enemy {name!r} has no transparent pixel anywhere, "
                f"so it is still a solid rectangle. 020-D §3 requires an "
                f"explicit mask; mark its surroundings `.` in the sheet.")
        e["_cells"] = dict(kinds)
        e["_ink"] = bt_ink_bounds(grid, tiles)
        # **A DECLARED SIZE WITH SMALL ARTWORK INSIDE IT IS THE item-6 TRAP.**
        # The playtest's "the boss actually feels small" was partly a wrong
        # documented figure and partly this: the silhouette has to USE the
        # canvas it declares. Two thirds of the longer side is the floor, and
        # it is deliberately loose -- it refuses a creature adrift in its box,
        # not a creature with a shape.
        ink = e["_ink"]
        want = (max(w, h) * 8 * 2) // 3
        if max(ink["w"], ink["h"]) < want:
            raise AssetError(
                f"{where}: enemy {name!r} declares {w * 8}x{h * 8} pixels but "
                f"its artwork only inks {ink['w']}x{ink['h']} at "
                f"({ink['x']},{ink['y']}) -- less than {want} on its longer "
                f"side. A declared size whose silhouette does not use it "
                f"reads as a smaller enemy with a margin, which is the defect "
                f"the Executive reported as 'the boss actually feels small'.")
        # ---- M2-F.1 §10: THE COMBAT DEFINITION ----
        # **AN ENEMY WITH ARTWORK AND NO STATISTICS IS A BUILD ERROR, NOT A
        # DEFAULT.** The alternative is a compiler that invents 1 HP and 0
        # attack for an unauthored enemy, which composites and renders
        # perfectly and is wrong in a way only combat would reveal -- and
        # combat does not exist yet, so nothing would reveal it for two
        # milestones. Every field is required and every field is range
        # checked here, so `cb_initialize` can copy a ROM byte into the model
        # without validating it at run time.
        cmb = e.get("combat")
        if not isinstance(cmb, dict):
            raise AssetError(
                f"{where}: enemy {name!r} has no `combat` object. M2-F.1 §10 "
                f"requires every enemy carry its combat definition: "
                f"{', '.join(BT_ENEMY_STATS)} and `ai`.")
        for f in BT_ENEMY_STATS:
            v = cmb.get(f)
            if not isinstance(v, int) or isinstance(v, bool):
                raise AssetError(f"{where}: enemy {name!r} combat field {f!r} "
                                 f"must be an integer")
            lo, hi = BT_ENEMY_STAT_RANGE[f]
            if not lo <= v <= hi:
                raise AssetError(
                    f"{where}: enemy {name!r} has {f} = {v}, outside the "
                    f"supported range {lo}-{hi}. `{f}` is stored as "
                    f"{'two bytes' if f == 'hp' else 'one byte'} in the "
                    f"combatant model, so a value past the range would be "
                    f"TRUNCATED rather than refused at run time.")
        ai = cmb.get("ai")
        if ai not in BT_ENEMY_AI:
            raise AssetError(
                f"{where}: enemy {name!r} has ai = {ai!r}; the supported "
                f"classes are {', '.join(sorted(BT_ENEMY_AI))}. M2-F.1 "
                f"implements NO behaviour for any of them -- the class is "
                f"stored so that a later milestone cannot need a resource "
                f"change -- but an unrecognised name would be stored as a "
                f"number no dispatcher has a branch for.")
        for stale in ("hp_lo", "hp_hi", "exp", "gold", "drop"):
            if stale in cmb:
                raise AssetError(
                    f"{where}: enemy {name!r} declares `combat.{stale}`, "
                    f"which M2-F.1 does not define. Rewards and drops are "
                    f"M2-F.6 and are NOT AUTHORISED; a field the build "
                    f"ignores silently is how a resource and its consumer "
                    f"drift apart.")
        e["_combat"] = cmb
        enemies[name] = e
    if not enemies:
        raise AssetError(f"{where}: no enemies")
    if len(enemies) > BT_ENEMY_DEF_MAX:
        raise AssetError(f"{where}: {len(enemies)} enemies; `cb_id` holds a "
                         f"definition index and CB_EMPTY is $FF, so at most "
                         f"{BT_ENEMY_DEF_MAX} are representable")
    # THE DEFINITION ORDER IS THE AUTHORED ORDER, FIXED ONCE HERE. Determinism
    # (CLAUDE.md §8) requires a generator enumerate in a fixed order, and
    # `cb_id` is an index into these tables -- so the order is part of the
    # ROM's meaning, not a presentation detail.
    b["_enemy_order"] = [e["name"] for e in b["enemies"]]
    b["_enemies"] = enemies

    # ---- formations ----
    forms = b.get("formations")
    if not isinstance(forms, list) or len(forms) < 3:
        raise AssetError(f"{where}: §8 requires three formations -- four "
                         f"small, mixed-size and one large")
    for f in forms:
        fname = f.get("name", "?")
        if len(fname) > BT_NAME_MAX:
            raise AssetError(f"{where}: formation name {fname!r} is longer "
                             f"than {BT_NAME_MAX}")
        # 027-B: the escape restriction is a BOOLEAN and a typo must not
        # read as false. A misspelt key would silently make a designated
        # encounter escapable, which is the quietest kind of content defect.
        esc = f.get("no_escape", False)
        if not isinstance(esc, bool):
            raise AssetError(f"{where}: formation {fname!r} has no_escape "
                             f"{esc!r}; it is true or false")
        members = f.get("members")
        if not isinstance(members, list) or not members:
            raise AssetError(f"{where}: formation {fname!r} has no members")
        if len(members) > 4:
            raise AssetError(f"{where}: formation {fname!r} has "
                             f"{len(members)} members; the approved maximum "
                             f"is four")
        occupied = {}
        for m in members:
            e = enemies.get(m.get("enemy"))
            if e is None:
                raise AssetError(f"{where}: formation {fname!r} names enemy "
                                 f"{m.get('enemy')!r}, which is not defined")
            col, row = m["col"], m["row"]
            if col % 2 or row % 2:
                raise AssetError(
                    f"{where}: formation {fname!r} places {e['name']} at "
                    f"({col},{row}) and both must be EVEN, for the attribute "
                    f"quadrant reason above")
            if col < 0 or col + e["_w"] > BT_COLS:
                raise AssetError(f"{where}: formation {fname!r} places "
                                 f"{e['name']} outside the screen "
                                 f"horizontally")
            if row < 0 or row + e["_h"] > BT_FIELD_ROWS:
                raise AssetError(f"{where}: formation {fname!r} places "
                                 f"{e['name']} outside the battlefield "
                                 f"vertically")
            # **EVERY QUADRANT THE ENEMY COVERS, IN EVERY ENVIRONMENT, MUST
            # ALREADY BE THE ENEMY'S PALETTE.** The formation is composited
            # over the battlefield's TILES and the attribute table stays the
            # ENVIRONMENT's, so an enemy whose palette disagrees anywhere
            # would be drawn in the battlefield's colours -- or would need a
            # patch that also recoloured the field beside it. An enemy is
            # even-sized and even-aligned, so it covers whole quadrants.
            for env in envs:
                for r in range(row, row + e["_h"], 2):
                    for c in range(col, col + e["_w"], 2):
                        got = env["_pal_of"][(c, r)]
                        if got != e["palette"]:
                            raise AssetError(
                                f"{where}: formation {fname!r} places "
                                f"{e['name']} (palette {e['palette']}) over "
                                f"the quadrant at tile ({c},{r}), which is "
                                f"palette {got} in {env['name']}. An enemy "
                                f"must sit entirely inside quadrants of its "
                                f"own palette, in EVERY environment.")
            for r in range(row, row + e["_h"]):
                for c in range(col, col + e["_w"]):
                    if (c, r) in occupied:
                        raise AssetError(
                            f"{where}: formation {fname!r} overlaps at tile "
                            f"({c},{r}): {occupied[(c, r)]} and {e['name']}")
                    occupied[(c, r)] = e["name"]
            m["_enemy"] = e
        # THE FORMATION'S OWN BOUNDS, reported at the review gate. §3 asks for
        # a two-dimensional arrangement, so the span is the evidence that it
        # IS two-dimensional rather than a line.
        cs = [c for c, _ in occupied]
        rs = [r for _, r in occupied]
        f["_span"] = {"x": min(cs), "y": min(rs),
                      "w": max(cs) - min(cs) + 1,
                      "h": max(rs) - min(rs) + 1}
        f["_tiles"] = len(occupied)
    sizes = {len(f["members"]) for f in forms}
    if 4 not in sizes:
        raise AssetError(f"{where}: §8 requires a formation of FOUR enemies")
    if 1 not in sizes:
        raise AssetError(f"{where}: §8 requires a single-enemy (boss) "
                         f"formation")

    # ---- party layout ----
    ys = b.get("party_y")
    if not isinstance(ys, list) or len(ys) != PTY_MAX:
        raise AssetError(f"{where}: party_y needs {PTY_MAX} entries")
    for y in ys:
        if not 0 <= y <= 240 - BT_SPRITE_H:
            raise AssetError(f"{where}: party_y {y} would put a "
                             f"{BT_SPRITE_H}-pixel sprite off screen")
        if y + BT_SPRITE_H > BT_FIELD_ROWS * 8:
            raise AssetError(
                f"{where}: party_y {y} plus {BT_SPRITE_H} exceeds the "
                f"battlefield's {BT_FIELD_ROWS * 8} pixels and would overlap "
                f"the interface")
    # NO TWO PARTY MEMBERS MAY SHARE A SCANLINE. §6 asks for a vertical
    # stagger and BATTLE_SCENE.md §5 relies on it for the sprites-per-scanline
    # budget, so it is checked rather than hoped for.
    for i in range(len(ys)):
        for j in range(i + 1, len(ys)):
            if abs(ys[i] - ys[j]) < BT_SPRITE_H:
                raise AssetError(
                    f"{where}: party members {i} and {j} are {abs(ys[i]-ys[j])}"
                    f" pixels apart, less than the {BT_SPRITE_H}-pixel sprite "
                    f"height, so they would share scanlines. The stagger is "
                    f"what keeps the party at 2 sprites per scanline of the "
                    f"hardware's 8.")
    if len(b.get("sprite_palettes", [])) != PTY_MAX:
        raise AssetError(f"{where}: sprite_palettes needs {PTY_MAX} entries, "
                         f"one per party member -- they are the whole of the "
                         f"visual distinction between the four characters")
    for r in b.get("party_back_row", []):
        if not 0 <= r < PTY_MAX:
            raise AssetError(f"{where}: party_back_row names slot {r}")

    # ---- CHR budget ----
    nframes = sum(len(c) for c in per_char)
    nicons = len(icons)
    spr_bytes = nframes * BT_SPRITE_TILES * TILE_BYTES + nicons * TILE_BYTES
    tiles_used = nframes * BT_SPRITE_TILES + nicons
    # THE WHOLE SPRITE PATTERN TABLE, 4 KiB, REACHED THROUGH R2-R5. One 1 KiB
    # unit held a single shared pose set; four distinct characters need four
    # units, which is exactly what MMC3's four 1 KiB sprite registers map.
    if spr_bytes > BT_CHR_SPR_UNITS * CHR_UNIT_BYTES:
        raise AssetError(
            f"{where}: {nframes} frames and {nicons} icons encode to "
            f"{spr_bytes} bytes, over the "
            f"{BT_CHR_SPR_UNITS * CHR_UNIT_BYTES}-byte sprite pattern table "
            f"at CHR units {BT_CHR_SPR_UNIT}.."
            f"{BT_CHR_SPR_UNIT + BT_CHR_SPR_UNITS - 1}")
    if tiles_used > 256:
        raise AssetError(
            f"{where}: {tiles_used} sprite tiles exceed the 256 a tile index "
            f"can name")
    # ---- BACKGROUND CHR: COMPOSITED SCENES, ONE BANK PER GROUP ----
    # **020-D §3 MADE THE ALLOCATION UNIT A (ENVIRONMENT, FORMATION) PAIR.**
    # An enemy's tiles used to be independent of the battlefield, so a
    # formation needed one tile set. Composited artwork is not: the same
    # creature over grass and over a stone floor are different patterns. So a
    # SCENE is a pair, and there are `len(envs) * len(forms)` of them.
    #
    # THREE KINDS OF CELL, and only one of them costs anything per scene:
    #
    #   clear    every pixel transparent -- NO tile and NO VRAM write. The
    #            battlefield already holds the right tile, and its texture,
    #            scenery and horizon survive untouched. This is what makes
    #            compositing affordable at all.
    #   opaque   no pixel transparent -- the enemy's own pattern, shared by
    #            every environment.
    #   partial  one composite per (enemy cell, battlefield tile) pair.
    #
    # The SHARED tiles -- every tile any battlefield grid names, plus the
    # interface frame -- occupy the SAME indices in every bank, so one
    # environment tile map serves every scene.
    #
    # §7's figure is SIMULTANEOUSLY MAPPED capacity: what matters is one 2 KiB
    # window, not the total. Scenes are packed first-fit and each carries the
    # CHR unit it needs in R0.
    cap = 2 * CHR_UNIT_BYTES // TILE_BYTES
    env_tiles = {codes[ch]["tile"] for env in envs for row in env["_grid"]
                 for ch in row}
    ui_tiles = {n for n in tiles if n.startswith("box_")} | {"backdrop"}
    shared_names = [n for n in tiles if n in env_tiles | ui_tiles]
    shared_index, shared_order = {}, []
    for n in shared_names:
        key = patterns[n]
        for m in shared_order:
            if patterns[m] == key:
                shared_index[n] = shared_index[m]
                break
        else:
            shared_index[n] = len(shared_order)
            shared_order.append(n)
    if shared_index.get("backdrop") != 0:
        raise AssetError(f"{where}: internal: `backdrop` is not tile 0")
    if len(shared_order) > cap:
        raise AssetError(
            f"{where}: the shared terrain and interface alone need "
            f"{len(shared_order)} tiles of {cap}")

    # ---- every scene's composited cells ----
    scenes = []                     # one per (env index, formation index)
    pattern_of = {}                 # key -> 16 encoded bytes
    for ei, env in enumerate(envs):
        grid = env["_grid"]
        for fi, f in enumerate(forms):
            cells, kinds = [], collections.Counter()
            member_cells = []
            for m in f["members"]:
                e = m["_enemy"]
                before = len(cells)
                for r, trow in enumerate(e["tiles"]):
                    for c, tname in enumerate(trow):
                        col, row = m["col"] + c, m["row"] + r
                        kind = bt_cell_kind(tiles[tname])
                        kinds[kind] += 1
                        if kind == "clear":
                            continue        # NO tile, NO write
                        if kind == "opaque":
                            key = ("o", tname)
                            if key not in pattern_of:
                                pattern_of[key] = bytes(
                                    encode_tile(tiles[tname]))
                        else:
                            under = codes[grid[row][col]]["tile"]
                            key = ("c", tname, under)
                            if key not in pattern_of:
                                pattern_of[key] = bytes(encode_tile(
                                    bt_composite(tiles[tname],
                                                 b["_opaque_tiles"][under])))
                        cells.append((col, row, key))
                member_cells.append(len(cells) - before)
            scenes.append({"env": ei, "form": fi, "cells": cells,
                           "kinds": dict(kinds),
                           "member_cells": member_cells,
                           "keys": list(dict.fromkeys(k for _c, _r, k in cells))})

    # ---- pack the scenes into 2 KiB windows ----
    banks = []
    for sc in scenes:
        want = sc["keys"]
        for bank in banks:
            trial, order = dict(bank["index"]), list(bank["order"])
            for k in want:
                if k in trial:
                    continue
                pat = pattern_of[k]
                for m in order:
                    if pattern_of[m] == pat:
                        trial[k] = trial[m]
                        break
                else:
                    trial[k] = len(shared_order) + len(order)
                    order.append(k)
            if len(shared_order) + len(order) <= cap - BT_BANK_RESERVE:
                bank["index"], bank["order"] = trial, order
                sc["bank"] = banks.index(bank)
                break
        else:
            bank = {"index": {}, "order": []}
            for k in want:
                if k in bank["index"]:
                    continue
                pat = pattern_of[k]
                for m in bank["order"]:
                    if pattern_of[m] == pat:
                        bank["index"][k] = bank["index"][m]
                        break
                else:
                    bank["index"][k] = len(shared_order) + len(bank["order"])
                    bank["order"].append(k)
            if len(shared_order) + len(bank["order"]) > cap:
                raise AssetError(
                    f"{where}: the scene {envs[sc['env']]['name']} / "
                    f"{forms[sc['form']]['name']} needs "
                    f"{len(bank['order'])} composited tiles on top of "
                    f"{len(shared_order)} shared, which is "
                    f"{len(shared_order) + len(bank['order'])} of the {cap} a "
                    f"2 KiB background window holds. No single scene can "
                    f"exceed one window -- give the enemy a larger "
                    f"transparent margin, reuse more of its cells, or shrink "
                    f"it.")
            banks.append(bank)
            sc["bank"] = len(banks) - 1
    for sc in scenes:
        bank = banks[sc["bank"]]
        sc["tile_index"] = bank["index"]
        sc["bank_tiles"] = len(shared_order) + len(bank["order"])

    # BANK 0 KEEPS CHR UNIT 14, the accepted placement. Further banks go
    # after the SPRITE region at units 16-19, which they must not overlap --
    # the first attempt put bank 1 at unit 16 and the sprite emitter refused
    # it, correctly and loudly.
    units = [BT_CHR_BG_UNIT] + [BT_CHR_BG_EXTRA_UNIT + 2 * i
                                for i in range(len(banks) - 1)]
    if units and units[-1] + 1 > 255:
        raise AssetError(f"{where}: {len(banks)} background banks run past "
                         f"CHR unit 255")
    b["_banks"] = [{"order": shared_order + [None] * len(bank["order"])}
                   for bank in banks]
    for bi, bank in enumerate(banks):
        for k, idx in bank["index"].items():
            if idx >= len(shared_order):
                b["_banks"][bi]["order"][idx] = k
    b["_pattern_of"] = pattern_of
    b["_scenes"] = scenes
    b["_shared_order"] = shared_order
    b["_shared_index"] = shared_index
    b["_chr_units"] = units
    b["_tile_index"] = shared_index
    b["_enemies"] = enemies
    # LAST, because it needs `m["_enemy"]` resolved for every formation
    # member: the sigil's position is derived from the enemy's own width and
    # height, exactly as the selection cursor's is.
    b["_mark_placement"] = _validate_mark_placement(b, root)
    return b


def emit_battle_inc(b: dict) -> str:
    """The battle scene's compiled resources, as fixed tables in its own bank.

    THE TABLES GO IN THE BATTLE BANK AND THE CONSTANTS DO NOT, and the
    `.pushseg` is why. This file is included at the top of battle.s, before
    its first `.segment`, so without the push the `.byte` data would land in
    whatever segment happened to be current -- which cost M2-C 86 bytes of
    the fixed CODE segment before `world_party.inc` was corrected the same
    way. The constants stay outside the push because ca65 is one-pass for
    immediate operands.
    """
    ti = b["_tile_index"]
    codes = b["codes"]
    envs = b["environments"]
    forms = b["formations"]
    frames = b["_frames"]
    icons = b["_icons"]
    nchars = len(b["_chars"])
    nposes = len(frames)

    def byte_rows(data, per=16):
        out = []
        for i in range(0, len(data), per):
            out.append("        .byte " + ", ".join(str(x) for x in data[i:i + per]))
        return out

    def padded(name):
        """Space padded to a fixed stride AND NUL TERMINATED.

        The terminator is not optional: `wtext_write` takes a NUL-terminated
        string and reads until it finds one. Without it the environment name
        ran on into whatever followed in the bank, the length passed
        WTEXT_MAX, and `wtext_check` refused the write as a caller bug --
        measured as wtext_bad = 2 with the message line blank.
        """
        return name.ljust(BT_NAME_MAX)

    L = [
        "; GENERATED FILE -- do not edit.",
        f"; Produced by tools/gen_world_assets.py from {b['_path']}.",
        ";",
        "; M2-D BATTLE SCENE RESOURCES, assignment 020 §6 and §8.",
        ";",
        "; Every table here was validated at compile time: the attribute",
        "; quadrant of every battlefield tile and every enemy tile, the even",
        "; alignment and even dimensions of every enemy, formation overlap,",
        "; the party stagger against the sprite height, and both CHR budgets.",
        "; validate_battle is where, and each check exists because the runtime",
        "; cannot make it.",
        "",
        f"BT_CHR_BG_UNIT        = {BT_CHR_BG_UNIT}",
        f"BT_CHR_SPR_UNIT       = {BT_CHR_SPR_UNIT}",
        f"BT_CHR_SPR_UNITS      = {BT_CHR_SPR_UNITS}",
        f"BT_CHAR_COUNT         = {nchars}",
        f"BT_ENV_COUNT          = {len(envs)}",
        f"BT_FORM_COUNT         = {len(forms)}",
        f"BT_POSE_COUNT         = {len(frames)}",
        f"BT_NAME_MAX           = {BT_NAME_MAX}",
        f"BT_FIELD_TILES        = {BT_COLS * BT_FIELD_ROWS}",
        "",
        "; ---- M2-F.1 §10: the enemy combat definitions ----",
        "; How many definitions bt_edef_* carries, and the stride of",
        "; bt_form_edef. The roster is padded to CB_ENEMY_MAX, so the stride",
        "; is a constant and not the member count of the longest formation.",
        f"BT_ENEMY_DEF_COUNT    = {len(b['_enemy_order'])}",
        f"BT_FORM_EDEF_STRIDE   = {BT_FORM_MEMBERS_MAX}",
        "",
        "; The AI classes, numbered as bt_edef_ai stores them.",
        "; **NOTHING DISPATCHES ON THESE IN M2-F.1.** Enemy behaviour is",
        "; M2-F.4 and is not authorised; the class is in the ROM so that",
        "; adding behaviour later is a code change, not a resource change.",
    ] + [
        f"BT_AI_{n.upper():<15} = {i}" for i, n in enumerate(BT_ENEMY_AI)
    ] + [
        "",
        "; ---- M2-F.5: the four ability enumerations ----",
        "; **GENERATED FROM THE VALIDATOR'S OWN LISTS, NOT HAND-WRITTEN.** The",
        "; asset compiler turns an authored name into an index with these",
        "; tuples; the runtime compares against the constants. A hand-kept",
        "; copy in world.inc would be a second definition of the same",
        "; ordering -- the shape that produced the palette-oracle, tile_path",
        "; and bench_labels defects -- and reordering the tuple would",
        "; silently repoint every authored ability.",
    ] + [
        f"AK_{n.upper():<18} = {i}" for i, n in enumerate(AB_KINDS)
    ] + [""] + [
        f"CK_{n.upper():<18} = {i}" for i, n in enumerate(AB_COSTS)
    ] + [""] + [
        f"TM_{n.upper():<18} = {i}" for i, n in enumerate(AB_TARGETS)
    ] + [""] + [
        f"SS_{n.upper():<18} = {i}" for i, n in enumerate(AB_STATUSES)
    ] + [
        "",
        f"BT_ABIL_COUNT         = {len(b.get('abilities') or [])}",
        # ---- BPI-002: the presentation families, as CONSTANTS -------------
        # These go in the CONSTANTS include, not the data one: a label in
        # `world_battle_data.inc` is emitted into every object that sees it,
        # which is why only `battle.s` includes that file. `battle_fx.s`
        # needs the bounds and the palette, so they belong here -- and a
        # constant in the wrong file fails with "Symbol is undefined", which
        # says nothing about which file it belongs in.
        f"BT_FX_FAMILIES        = {BT_FX_FAMILIES}",
        f"BT_FX_CELLS_MAX       = {BT_FX_CELLS_MAX}",
        f"BT_FX_SHEET_TILES     = {BT_FX_SHEET_TILES}",
        # Every family by NAME. Only `BT_FX_REACTION` has a runtime consumer,
        # but a constant costs no bytes and a test that spelled "family 2 is
        # single-target magic" in Python would be a second definition of the
        # table -- the shape this project has paid for six times.
        *(f"BT_FX_{n[6:]:<16} = {v}"
          for n, v in sorted(_FX_FAMILY_NAMES.items(), key=lambda kv: kv[1])),
        f"AB_MAX_TARGETS        = {AB_MAX_TARGETS}",
        f"AB_PER_CHARACTER      = {AB_PER_CHARACTER}",
        "; Six label characters and a NUL. The submenu multiplies by it.",
        f"BT_ABIL_NAME_STRIDE   = {AB_NAME_STRIDE}",
        f"AB_EMPTY              = ${AB_EMPTY:02X}",
        "",
        "; **THE TWO BUILT-IN COMMANDS ARE ABILITY IDS FROM THE TOP OF THE",
        "; RANGE, NOT RECORDS.** A behaviour rule names ATTACK or DEFEND,",
        "; which the resolver already implements; giving them records would",
        "; duplicate the physical pipeline, and giving them low ids would",
        "; collide with authored abilities as the set grows. `ai_publish`",
        "; and `ai_rule_ok` both test against these, so the boundary is",
        "; `AB_BUILTIN_DEFEND`: any id at or above it is a command. They are",
        "; CONSTANTS and belong here rather than beside the tables, because",
        "; bank 5 reads them and includes only this file.",
        f"AB_BUILTIN_ATTACK     = {AB_BUILTIN_IDS['ATTACK']}",
        f"AB_BUILTIN_DEFEND     = {AB_BUILTIN_IDS['DEFEND']}",
        "",
        "; The pose a frame name denotes, as an index into bt_pose_tile.",
    ]
    for i, name in enumerate(frames):
        L.append(f"BT_POSE_{name.upper():<13} = {i}")
    L.append("")
    L.append("; Every background tile, by name. The scene composes its panels")
    L.append("; from these, so a renamed or reordered tile is a BUILD error")
    L.append("; rather than a battlefield drawn with the wrong artwork.")
    for name, idx in ti.items():
        L.append(f"BT_TILE_{name.upper():<13} = {idx}")
    L.append("")
    L.append("; Indicator sprite TILE indices, in the sprite pattern table.")
    base = nchars * nposes * BT_SPRITE_TILES
    for i, name in enumerate(icons):
        L.append(f"BT_TILE_{name.upper():<13} = {base + i}")
    L.append("")
    L.append("; F6-UI-001: the ability CATEGORIES, in the order the command")
    L.append("; column presents them. `bt_cmd` is MAGIC 1 and SKILL 2, so the")
    L.append("; category is `bt_cmd - 1` and costs no RAM to remember.")
    for i, c in enumerate(AB_CATEGORIES):
        L.append(f"AB_CAT_{c.upper():<14} = {i}")
    L.append(f"AB_CAT_COUNT          = {len(AB_CATEGORIES)}")
    if True:
        L.append("")
        L.append("; 026-C: how many elements carry mark artwork. Constants "
                 "cost no bytes,")
        L.append("; so this is emitted for the host tests rather than for "
                 "the runtime.")
        L.append(f"BT_MARK_COUNT         = "
                 f"{sum(1 for n in icons if n.startswith('mark_'))}")
    L += ["", "BT_SPLIT_MARKER", "",
          "; ---- THE TABLES GO IN THE BATTLE RESOURCE BANK ----",
          "; Pushed, for the reason world_party_data.inc is: a generated file",
          "; included before a module's first .segment would otherwise drop",
          "; its data into whatever segment is current -- which is CODE.",
          ".pushseg", '.segment "BTRES"', ""]

    # ---- pose tile bases, PER CHARACTER ----
    # Four distinct designs mean four pose sets, laid out consecutively in the
    # sprite pattern table. The table is indexed by `character * BT_POSE_COUNT
    # + pose`, and bt_char_offset turns a character index into that first term
    # without a multiply.
    L.append("; The first of the six native tiles of each (character, pose).")
    L.append("; Indexed by bt_char_offset[character] + pose.")
    L.append("bt_pose_tile:")
    bases = []
    for c in range(nchars):
        for p_ in range(nposes):
            bases.append((c * nposes + p_) * BT_SPRITE_TILES)
    L += byte_rows(bases, 10)
    L.append("bt_char_offset:")
    L += byte_rows([c * nposes for c in range(nchars)])
    L.append("")

    # ---- party layout ----
    back = set(b.get("party_back_row", []))
    xs = [b["party_back_x"] if i in back else b["party_front_x"]
          for i in range(PTY_MAX)]
    L.append("; Party screen positions. A BACK-ROW member sits further from")
    L.append("; the enemies, which is what the row means -- §6 asks for a")
    L.append("; horizontal offset distinguishing the two.")
    L.append("bt_party_x:")
    L += byte_rows(xs)
    L.append("bt_party_y:")
    L += byte_rows(b["party_y"])
    # 023-C.2 D22: exported so bank 5 can read the AUTHORED row through
    # window B. The table itself already existed -- this adds no data.
    L.append(".global bt_party_back")
    L.append("bt_party_back:")
    L += byte_rows([1 if i in back else 0 for i in range(PTY_MAX)])
    L.append("")

    # ---- sprite palettes ----
    flat = []
    for pal in b["sprite_palettes"]:
        flat += [int(c, 16) for c in pal]
    L.append("; Four sprite palettes, one per party member. Entry 0 is never")
    L.append("; drawn -- sprite colour 0 is transparency -- but the PPU reads")
    L.append("; the byte and $3F10 mirrors the backdrop, so it carries the")
    L.append("; backdrop value and the two cannot disagree.")
    L.append("bt_sprite_pal:")
    L += byte_rows(flat)
    L.append(f"BT_ICON_PALETTE       = {b['icon_palette']}")
    L.append("")

    # ---- environments ----
    for i, env in enumerate(envs):
        grid = env["_grid"]
        tilebytes = []
        for r in range(BT_FIELD_ROWS):
            for c in range(BT_COLS):
                tilebytes.append(
                    b["_shared_index"][codes[grid[r][c]]["tile"]])
        L.append(f"; {env['name']}: {BT_COLS}x{BT_FIELD_ROWS} tiles.")
        L.append(f"bt_env_tiles_{i}:")
        L += byte_rows(tilebytes, 16)
        L.append("")
        # THE FULL 64-BYTE ATTRIBUTE TABLE, DERIVED QUADRANT BY QUADRANT FROM
        # THE AUTHORED GRID. One byte per 4x4 tiles, four independently
        # selectable palettes inside it, one per 2x2-tile quadrant --
        # `bt_quadrants` is the single definition the validator used too.
        cells = {}
        for arow, acol, q, tr, tc in bt_quadrants():
            cells.setdefault((arow, acol), 0)
            cells[(arow, acol)] |= (
                bt_quadrant_palette(env, codes, tr, tc)[0] & 3) << (q * 2)
        attr = [cells[(arow, acol)] for arow in range(8) for acol in range(8)]
        L.append(f"bt_env_attr_{i}:")
        L += byte_rows(attr, 8)
        pal = []
        for q in env["palettes"]:
            pal += [int(c, 16) for c in q]
        L.append(f"bt_env_pal_{i}:")
        L += byte_rows(pal)
        L.append(f"bt_env_name_{i}:")
        L.append(f'        .byte "{padded(env["name"])}", 0')
        L.append("")

    L.append("bt_env_tiles_lo:")
    L.append("        .byte " + ", ".join(f"<bt_env_tiles_{i}" for i in range(len(envs))))
    L.append("bt_env_tiles_hi:")
    L.append("        .byte " + ", ".join(f">bt_env_tiles_{i}" for i in range(len(envs))))
    L.append("bt_env_attr_lo:")
    L.append("        .byte " + ", ".join(f"<bt_env_attr_{i}" for i in range(len(envs))))
    L.append("bt_env_attr_hi:")
    L.append("        .byte " + ", ".join(f">bt_env_attr_{i}" for i in range(len(envs))))
    L.append("bt_env_pal_lo:")
    L.append("        .byte " + ", ".join(f"<bt_env_pal_{i}" for i in range(len(envs))))
    L.append("bt_env_pal_hi:")
    L.append("        .byte " + ", ".join(f">bt_env_pal_{i}" for i in range(len(envs))))
    L.append("bt_env_name_lo:")
    L.append("        .byte " + ", ".join(f"<bt_env_name_{i}" for i in range(len(envs))))
    L.append("bt_env_name_hi:")
    L.append("        .byte " + ", ".join(f">bt_env_name_{i}" for i in range(len(envs))))
    L.append("")

    # ---- SCENES: one composited tile list per (environment, formation) ----
    # **020-D §3 MADE THIS TWO-DIMENSIONAL.** An enemy's tiles used to be
    # independent of the battlefield; composited ones are not, so the list is
    # per PAIR and the ROM indexes it with `env * BT_FORM_COUNT + form`.
    #
    # A CLEAR cell is absent from the list entirely -- no tile, no VRAM write,
    # and the battlefield's own texture survives untouched. That is why these
    # lists are shorter than the enemy's cell count.
    maxmem = max(len(f["members"]) for f in forms)
    for sc in b["_scenes"]:
        ei, fi = sc["env"], sc["form"]
        trip = []
        for col, row, key in sc["cells"]:
            trip += [col, row, sc["tile_index"][key]]
        L.append(f"; {envs[ei]['name']} / {forms[fi]['name']}: "
                 f"{len(trip) // 3} composited tiles "
                 f"({sc['kinds'].get('clear', 0)} clear cells cost nothing), "
                 f"CHR unit {b['_chr_units'][sc['bank']]}.")
        L.append(f"bt_scene_tiles_{ei}_{fi}:")
        if len(trip) // 3 > 255:
            raise AssetError(
                f"{b['_path']}: {envs[ei]['name']} / {forms[fi]['name']} "
                f"needs {len(trip) // 3} composited tiles and the count is "
                f"one byte")
        L.append(f"        .byte {len(trip) // 3}   ; tile count")
        L += byte_rows(trip, 15)
        L.append("")

    # The targeting cursor and the formation name are ENVIRONMENT-INDEPENDENT.
    for i, f in enumerate(forms):
        cur = []
        for m in f["members"]:
            e = m["_enemy"]
            # **OFF THE ENEMY'S RIGHT EDGE, VERTICALLY CENTRED.** 020-E §4.3:
            # the cursor must point TOWARD the enemy and must not sit behind
            # or underneath its artwork. Enemies are on the left and the party
            # on the right, so the cursor goes between them and points left --
            # which is the artwork's own direction, so no flip. It used to sit
            # to the LEFT of the enemy, where it pointed away from it.
            cur += [m["col"] * 8 + e["_w"] * 8,
                    m["row"] * 8 + e["_h"] * 4 - 4]
        # ---- 024-E-R2 §B: WHERE ONE ENEMY'S OWN TILES ARE IN THE SCENE LIST.
        # The animation blanks and repaints the acting or struck enemy ALONE,
        # which needs the sub-range of the composited triple list that belongs
        # to it. The list is built member by member, so the range is
        # contiguous: a start offset in BYTES past the count byte, and a cell
        # count.
        #
        # **IT IS ENVIRONMENT-INDEPENDENT, AND THAT IS MEASURED HERE RATHER
        # THAN ASSUMED.** A CLEAR cell is absent from the list, and clearness
        # is decided by `bt_cell_kind` from the ENEMY artwork alone -- the
        # terrain underneath changes a cell from opaque to composited, never
        # to clear. So one table serves every environment, and the assertion
        # below fails loudly if that ever stops being true.
        per = [sc["member_cells"] for sc in b["_scenes"] if sc["form"] == i]
        if any(p != per[0] for p in per):
            raise AssetError(
                f"{b['_path']}: {forms[i]['name']}'s per-enemy cell counts "
                f"differ between environments ({per}); the range table in "
                f"`bt_form_cursor_{i}` assumes they cannot")
        # The offset is SIXTEEN BITS and already counts the list's leading
        # count byte, so the ROM adds it straight to the scene pointer: a
        # formation's triple list reaches 270 bytes (COLOSSUS, 90 cells), so a
        # one-byte offset would not reach the last enemy of a large formation
        # and the extra byte buys a 16-bit multiply and two adds in bank 4.
        rng, at = [], 1
        for n in per[0]:
            rng += [at & 0xFF, at >> 8, n]
            at += n * 3
        wide = max((m["_enemy"]["_w"] for m in f["members"]), default=0)
        if wide > BT_RUN_STAGE_BYTES:
            raise AssetError(
                f"{b['_path']}: {forms[i]['name']} has an enemy {wide} tiles "
                f"wide and 024-E-R2's animation stages one row-run through "
                f"`fade_buf`, which is {BT_RUN_STAGE_BYTES} bytes")
        L.append(f"bt_form_cursor_{i}:")
        L.append(f"        .byte {len(f['members'])}   ; enemy count")
        L += byte_rows(cur, 16)
        L.append("        ; per enemy: triple-list offset (16-bit), cells")
        L += byte_rows(rng, 15)
        L.append(f"bt_form_name_{i}:")
        L.append(f'        .byte "{padded(f["name"])}", 0')
        L.append("")
    L.append(f"BT_FORM_MAX_ENEMIES   = {maxmem}")

    # THE BACKGROUND CHR UNIT EACH SCENE NEEDS IN R0, indexed the same way as
    # the tile lists. §7's "simultaneously mapped background CHR capacity" is
    # exactly this table's reason for existing: what binds is one 2 KiB
    # window, not the total.
    nf = len(forms)
    L.append("bt_scene_chr:")
    L.append("        .byte " + ", ".join(
        str(b["_chr_units"][sc["bank"]])
        for sc in sorted(b["_scenes"], key=lambda x: (x["env"], x["form"]))))
    L.append("bt_scene_tiles_lo:")
    L.append("        .byte " + ", ".join(
        f"<bt_scene_tiles_{e}_{f}" for e in range(len(envs))
        for f in range(nf)))
    L.append("bt_scene_tiles_hi:")
    L.append("        .byte " + ", ".join(
        f">bt_scene_tiles_{e}_{f}" for e in range(len(envs))
        for f in range(nf)))
    L.append("bt_form_cursor_lo:")
    L.append("        .byte " + ", ".join(f"<bt_form_cursor_{i}" for i in range(len(forms))))
    L.append("bt_form_cursor_hi:")
    L.append("        .byte " + ", ".join(f">bt_form_cursor_{i}" for i in range(len(forms))))
    L.append("bt_form_name_lo:")
    L.append("        .byte " + ", ".join(f"<bt_form_name_{i}" for i in range(len(forms))))
    L.append("bt_form_name_hi:")
    L.append("        .byte " + ", ".join(f">bt_form_name_{i}" for i in range(len(forms))))

    # ==================== M2-F.5: ABILITIES, BEHAVIOURS, PROPERTIES =========
    # **ONE TABLE PER FIELD, INDEXED BY ABILITY**, which is the convention the
    # enemy definitions already use and for the same reason:
    # `lda bt_abil_power, y` is ONE instruction, where a 16-byte record stride
    # needs a shift or a pointer and the reader would pay it on every field.
    # The total bytes are identical; the CODE is not.
    abil = b.get("abilities") or []
    if abil:
        L.append("")
        L.append("; ---- M2-F.5 ability definitions, one table per field ----")
        # EXPORTED for the same reason the enemy definitions are: the ability
        # pipeline is `combat_abil.s` in bank 5 and reads these through
        # window B, across a module boundary.
        L.append(".global bt_abil_kind, bt_abil_power, bt_abil_flat")
        L.append(".global bt_abil_acc, bt_abil_elem, bt_abil_ckind")
        L.append(".global bt_abil_camt, bt_abil_cslot, bt_abil_tmode")
        L.append(".global bt_abil_hits, bt_abil_sid, bt_abil_schance")
        L.append(".global bt_abil_sdur, bt_abil_name")
        L.append(".global bt_behav_lo, bt_behav_hi")
        for cname, cvals in (
            ("bt_abil_kind", [AB_KINDS.index(a["kind"]) for a in abil]),
            ("bt_abil_power", [a.get("power", 0) for a in abil]),
            ("bt_abil_flat", [a.get("flat", 0) for a in abil]),
            ("bt_abil_acc", [a.get("accuracy", 100) for a in abil]),
            ("bt_abil_elem", [b["elements"].index(a.get("element", "none"))
                              for a in abil]),
            ("bt_abil_ckind", [AB_COSTS.index(a.get("cost", "free"))
                               for a in abil]),
            ("bt_abil_camt", [a.get("amount", 0) for a in abil]),
            ("bt_abil_cslot", [a.get("slot", 0) for a in abil]),
            ("bt_abil_tmode", [AB_TARGETS.index(a["target"]) for a in abil]),
            ("bt_abil_hits", [a.get("hits", 1) for a in abil]),
            ("bt_abil_sid", [AB_STATUSES.index(a.get("status", "none"))
                             for a in abil]),
            ("bt_abil_schance", [a.get("status_chance", 0) for a in abil]),
            ("bt_abil_sdur", [a.get("status_dur", 0) for a in abil]),
        ):
            L.append(f"{cname}:")
            L += byte_rows(cvals, 16)
        # **THE LABELS ARE NUL-TERMINATED AND FIXED-STRIDE, WHICH IS BOTH OF
        # THE THINGS THE MENU NEEDS.** `bt_menu_emit` walks a string until the
        # terminator, as every other label in bank 4 does, and the submenu
        # reaches entry `i` at `i * 7` -- so there is no pointer table, and a
        # stride that is not a power of two costs the reader one `sbc` rather
        # than a multiply. Padding to six keeps the stride constant; the
        # terminator is the seventh byte.
        # ---- 025-G: THE COST SUFFIX, RENDERED HERE ----
        # **THE RUNTIME COPIES THREE BYTES; IT DOES NOT CONVERT.** F5-UI-001
        # converted at run time and could therefore only ever show one digit:
        # the emitter added the amount to the `'0'` glyph. Rendering here
        # removes the restriction AND shrinks bank 4, because a copy is
        # smaller than a four-way branch with a digit conversion in it -- and
        # it puts the layout rule in the one place that can refuse an amount
        # that does not fit.
        #
        # Already font-encoded, so `bt_menu_cost` stores the bytes straight
        # into `wtext_buf`: tile = WTEXT_TILE_BASE + (ascii - 32), which is
        # `wtext_tile`'s contract and `support.wtext_tile`'s independent
        # expectation.
        # ---- 026-B: THREE TABLES, NOT FOUR, BECAUSE THE TYPE ALREADY EXISTS
        # A mark's type is `bt_abil_elem`, which has been emitted since 025-C,
        # so the milestone adds only whether an ability applies one and at
        # what base, what it reacts to, and the reaction's bonus. Element 0 is
        # `none`, so zero means "no mark" in both of the first two tables
        # without needing a second sentinel.
        if True:
            reso = b["_reso"]
            L.append(".global bt_abil_mbase, bt_abil_react, bt_abil_rbonus")
            L.append(".global bt_mark_tile")
            els = b["elements"]
            for cname, cvals in (
                ("bt_abil_mbase",
                 [reso["apply"].get(a["name"], 0) for a in abil]),
                ("bt_abil_react",
                 [els.index(reso["react"][a["name"]][0])
                  if a["name"] in reso["react"] else 0 for a in abil]),
                ("bt_abil_rbonus",
                 [reso["react"].get(a["name"], ("", 0))[1] for a in abil]),
            ):
                L.append(f"{cname}:")
                L += byte_rows(cvals, 16)
            # **INDEXED BY ELEMENT, SO IT IS AS LONG AS THE ELEMENT LIST AND
            # NOT AS LONG AS THE SIGIL SET.** `reso_mark` stores an element
            # index in `cb_mark`, and bank 4 reads this with that index
            # directly; a packed table would need a second mapping, which is
            # one more place for two facts to disagree. Zero is "no artwork",
            # which the drawing walk treats as nothing to draw.
            icon_names = list(b["_icons"])
            icon_base = len(b["_chars"]) * len(b["_frames"]) * BT_SPRITE_TILES
            # ---- 026-F-R1: ONE BIT TABLE, WHERE THERE WERE THREE WALKS ----
            # `1 << n` was computed by a `dex`/`asl`/`bne` loop in THREE
            # places -- `reso_bit` in bank 5, `hp_path`'s `ebit` in bank 5 and
            # `bt_enemy_bit` in bank 4 -- which is the second-copy shape this
            # project has paid for seven times, in the one form where every
            # copy was correct. Eight bytes of a bank the milestone has 241
            # spare in replaces 25 bytes across two banks that have none, and
            # the collapse is what paid for the reaction announcement.
            #
            # **INDEXED BY THE SLOT, SO THE READER NEEDS NO REGISTER DANCE.**
            # `lda bt_bit, x` leaves Y alone, which is what let
            # `reso_evaluate` drop its second `abil_current` call.
            L.append("bt_bit:")
            L.append("        .byte " + ", ".join(str(1 << i)
                                                  for i in range(8)))
            # The round of application, pre-shifted into `cb_mark_meta`'s
            # bits 3-4. `reso_pack` indexed this instead of shifting.
            L.append("bt_round_bits:")
            L.append("        .byte " + ", ".join(str(i << 3)
                                                  for i in range(4)))
            # **THE REACTION ANNOUNCEMENT'S TEXT LIVES HERE AND NOT IN BANK
            # 5.** `s_hit`, `s_crit` and the rest are `.byte` strings inside
            # `combat_resolve.s`, which is bank 5 -- and bank 5 is at its
            # ratified ceiling. `put_label` takes a pointer and reads through
            # `ptr`, and bank 6 is mapped into window B for the whole battle,
            # so a pointer into $A000+ is an ordinary read. Ten bytes of bank
            # 5 saved for nothing but moving the literal.
            L.append(".global bt_bit, bt_round_bits, bt_msg_reso")
            L.append("bt_msg_reso:")
            L.append('        .byte "RESONANCE", 0')
            L.append("bt_mark_tile:")
            L += byte_rows([
                icon_base + icon_names.index(f"mark_{el}")
                if f"mark_{el}" in icon_names else 0 for el in els], 16)
        # ---- 027-E: the terminal-outcome lines, in BANK 6 ----------------
        # Same reason `bt_msg_reso` is here: bank 5 publishes them through
        # `put_label`, which reads via `ptr`, and window B is mapped for the
        # whole battle -- so the literal costs bank 6 rather than a bank that
        # has nothing left. VICTORY carries the experience figure after it,
        # which is why it is a LABEL and the others are whole lines.
        # ---- 027-B: the per-formation escape restriction -----------------
        # **RESOURCE-DEFINED, which is what the delegation requires**: whether
        # an encounter can be fled is authored content, not a runtime rule. One
        # byte per formation, non-zero meaning the escape is refused -- read by
        # `cb_escape` before any draw is taken, so a forbidden escape costs no
        # RNG call and the accounting stays exact.
        L.append(".global bt_form_noflee")
        L.append("bt_form_noflee:")
        L.append("        .byte " + ", ".join(
            "1" if f.get("no_escape") else "0" for f in b["formations"]))
        L.append(".global bt_msg_victory, bt_msg_defeat")
        L.append(".global bt_msg_escaped, bt_msg_no_escape")
        L.append("bt_msg_victory:")
        L.append('        .byte "VICTORY", 0')
        L.append("bt_msg_defeat:")
        # **NOT "DEFEATED", AND THAT WORD WAS ALREADY TAKEN.** 023-D.1a emits
        # `DEFEATED` on this very line at the reading hold's midpoint when the
        # struck TARGET is dead -- so a party defeat announced with the same
        # word is indistinguishable from an enemy falling, on the same row, in
        # the same hold. The defeat oracle asserted `DEFEATED` was among the
        # lines seen and would have passed on a build whose announcement never
        # appeared at all: a party wipe is reached by enemy attacks, every one
        # of which emits the per-target word on its way. The two claims are
        # different and must read differently.
        L.append('        .byte "PARTY DOWN", 0')
        L.append("bt_msg_escaped:")
        L.append('        .byte "ESCAPED", 0')
        L.append("bt_msg_no_escape:")
        L.append('        .byte "CANNOT ESCAPE", 0')
        # ---- F7-PRES-002: the dissolve's row order ----------------------
        # **INTERLEAVED, NOT SEQUENTIAL.** The stage selects rows by their
        # residue mod 4, and taking the residues in this order breaks a
        # creature up from alternating bands instead of wiping it from one
        # edge. Four bytes, and it is data rather than code because the
        # runtime indexes it with the stage it has already computed.
        # ---- BPI-002 work package B: the presentation families ---------
        # **DERIVED, NOT AUTHORED, AND THAT IS THE POINT.** §4 asks the engine
        # to select animation behaviour from authored metadata rather than
        # from a branch per ability -- and the metadata it needs already
        # exists: an ability's `kind`, its `element` and its `target` say
        # which family it belongs to. So no ability record is edited, no
        # provisional assignment or balance parameter moves, and adding an
        # ability adds a table row rather than a code path. The same
        # reasoning F6-UI-001 used to split MAGIC from SKILL at build time.
        # **THE AUTHORED `kind` IS A STRING AND THE RUNTIME CONSTANTS ARE
        # NOT.** A first draft compared it against the numeric `AK_*` values
        # the resolver uses and every ability fell through to the magic arm,
        # which is the quiet kind of wrong: the tables would have assembled,
        # the build would have succeeded, and every sword swing would have
        # cast a spell. The authored vocabulary is the compiler's to read.
        BY_KIND = {
            "heal": BT_FX_HEAL,
            "revive": BT_FX_REVIVE,
            "cleanse": BT_FX_STATUS,
        }
        fam = []
        for ab in abil:
            k = ab["kind"]
            if k in BY_KIND:
                f = BY_KIND[k]
            elif k == "physical":
                # A multi-hit physical is the SKILL family -- FLURRY's three
                # strikes should not read as one sword swing. `hits` is
                # authored, so this is metadata rather than a special case.
                f = BT_FX_SKILL if ab.get("hits", 1) > 1 else BT_FX_PHYSICAL
            else:
                f = (BT_FX_MAGIC_GROUP
                     if ab["target"] in ("all_foes", "all_allies")
                     else BT_FX_MAGIC)
            fam.append(f)
        L.append(".global bt_abil_family")
        L.append("bt_abil_family:")
        L.append("        .byte " + ", ".join(str(f) for f in fam))
        # **THE SHAPE BASES ARE RESOLVED FROM THE ICON INDICES, NOT RESTATED.**
        # `base + i` is the one place a sprite tile index is computed, and the
        # effect frames are icons like every other indicator, so the family
        # table reads its bases out of the same enumeration. Writing them as
        # literals would be a second copy of the sheet's layout -- and it would
        # be a copy that is right until somebody adds an indicator.
        icon_index = {n: base + i for i, n in enumerate(icons)}
        shape_base = {s: icon_index[f"fx_{s}_0"] for s in FX_SHAPES}
        L.append(".global bt_fx_tile, bt_fx_frames, bt_fx_cells, bt_fx_layout")
        L.append(".global bt_fx_elem_pal, bt_fx_flip")
        # **THE FLIP IS THE CELL INDEX, TABULATED.** cell << 6 is six `asl` in
        # bank 4 and four bytes of bank 6 here, and bank 4 is the bank with a
        # ratified ceiling. The four values are the OAM attribute's flip bits:
        # none, horizontal, vertical, both -- which is what lets one quadrant
        # tile draw a complete radial burst.
        L.append("bt_fx_flip:")
        L.append("        .byte $00, $40, $80, $C0")
        L.append("bt_fx_tile:")
        L.append("        .byte " + ", ".join(
            str(shape_base[BT_FX_TABLE[f][0]]) for f in range(BT_FX_FAMILIES)))
        for name, col in (("bt_fx_frames", 1), ("bt_fx_cells", 2)):
            L.append(name + ":")
            L.append("        .byte " + ", ".join(
                str(BT_FX_TABLE[f][col]) for f in range(BT_FX_FAMILIES)))
        # BPI05: the element's palette, indexed by the authored element. Eight
        # bytes whatever the content authors, and element 0 -- `none` -- is
        # what an ability-less ATTACK resolves to.
        L.append("bt_fx_elem_pal:")
        L.append("        .byte " + ", ".join(
            str(FX_ELEM_PALETTE[e]) for e in b.get("elements", ["none"])))
        # ---- THE LAYOUTS ARE PACKED AND THE OFFSETS ARE TABULATED ----------
        # **FIXED-WIDTH ROWS COST MORE THAN THE OFFSET TABLE THAT REPLACES
        # THEM, AND THEY COST BANK 4 A BYTE TOO.** Four cells of two bytes for
        # ten families is 80, of which the families actually use 27 cells: 26
        # bytes of padding for families that draw one, two or three. Packing
        # them and emitting a ten-byte offset table is 54 + 10 = 64, SIXTEEN
        # fewer -- and the runtime reads `bt_fx_off, y` in three bytes where
        # the shift it replaces was four.
        #
        # That recovery is what kept BPI-002 inside its authorised ceilings
        # rather than reopening the request: the first build measured bank 6
        # at 4,238 against the 4,226 authorised, which is exactly the twelve
        # bytes the element-palette and flip tables added.
        flat, offsets = [], []
        for f in range(BT_FX_FAMILIES):
            offsets.append(len(flat))
            bx, by = FX_SIDE[f]
            for dx, dy in BT_FX_TABLE[f][3]:
                flat += [(dx + bx) & 0xFF, (dy + by) & 0xFF]
        if len(flat) > 255:
            raise AssetError(
                f"the effect cell layouts pack to {len(flat)} bytes and the "
                f"runtime indexes them with an 8-bit X")
        L.append(".global bt_fx_off")
        L.append("bt_fx_off:")
        L.append("        .byte " + ", ".join(str(v) for v in offsets))
        L.append("bt_fx_layout:")
        L.append("        .byte " + ", ".join(str(v) for v in flat))
        L.append(".global bt_death_perm")
        L.append("bt_death_perm:")
        L.append("        .byte 0, 2, 1, 3")
        L.append(".global bt_abil_cost, bt_charge_digits")
        L.append("bt_abil_cost:")
        for a in abil:
            L.append(f'        .byte {cost_suffix(a)}'
                     f'   ; {cost_suffix_text(a)!r}')
        # **AND THE LIVE CHARGE COUNT CANNOT BE RENDERED HERE**, because it
        # is what is LEFT rather than what was authored. Two digits per
        # possible nibble value is 32 bytes against a two-digit converter in
        # bank 4, and the table is a copy at the call site. 0 renders as `0`
        # and not as blank: a spent ability must say so.
        L.append("bt_charge_digits:")
        for n in range(16):
            txt = f"{n:<2d}" if n < 10 else f"{n:2d}"
            L.append(f'        .byte {", ".join(str(_tile(c)) for c in txt)}'
                     f'   ; {txt!r}')
        L.append("bt_abil_name:")
        for a in abil:
            L.append(f'        .byte "{a["name"]:<6s}", 0')
        L.append("")
        L.append("; ---- M2-F.5 enemy behaviour rule lists ----")
        # **INDEXED BY `cb_ai`, SO THE ORDER IS `BT_ENEMY_AI`'s AND NOT A
        # LOCAL ONE.** The runtime does `ldy cb_ai, x` / `lda bt_behav_lo, y`,
        # and `cb_ai` holds the index `BT_AI_*` names -- where PASSIVE is 0 and
        # AGGRESSIVE is 1. An earlier draft listed the classes
        # (aggressive, passive, caster, support) here, which is a perfectly
        # reasonable reading order and silently gave every aggressive enemy the
        # PASSIVE list and vice versa. Nothing would have crashed: GRUBs would
        # simply have stood and guarded. Derive the order from the one tuple
        # that defines it.
        classes = BT_ENEMY_AI
        L.append(f"BT_BEHAV_COUNT        = {len(classes)}")
        L.append(f"BT_RULES_MAX          = 8")
        idx = b.get("_abil_index", {})
        for ci, cls in enumerate(classes):
            rules = b["behaviours"][cls]
            flat = []
            for r in rules:
                an = r["ability"]
                # 254 = the built-in ATTACK, 253 = the built-in DEFEND, so a
                # rule can name a command the resolver already implements
                # without inventing an ability record for it.
                aid = AB_BUILTIN_IDS.get(an, idx.get(an, 0))
                flat += [r["weight"], aid]
            L.append(f"; {cls}: {len(rules)} rules, weight total "
                     f"{sum(r['weight'] for r in rules)}")
            L.append(f"bt_behav_{ci}:")
            L.append(f"        .byte {len(rules)}   ; rule count")
            L += byte_rows(flat, 16)
        # ---- which abilities each character may choose ----
        L.append("; ---- M2-F.5: the per-character ability lists ----")
        L.append("; BT_CHAR_COUNT x AB_PER_CHARACTER, in ROSTER order, padded")
        L.append("; with AB_EMPTY. The submenu walks a constant four slots.")
        L.append("bt_char_abil:")
        L += byte_rows(b["_char_abil"], 16)
        L.append(".global bt_char_abil")
        # ---- F6-UI-001: THE SAME LISTS, SPLIT BY COMMAND AND COMPACTED ----
        # **THE FILTERING IS THE COMPILER'S, NOT THE RUNTIME'S**, which is what
        # "classification is resource-defined" means taken seriously. The
        # runtime indexed `bt_char_abil` directly and showed the same four
        # slots under MAGIC and under SKILL; a filtered WALK in bank 4 was
        # written first and measured 68 bytes against the 25 the direct index
        # cost, in a bank already at its ratified ceiling. Splitting here puts
        # the cost in bank 6 -- which has over two hundred bytes spare -- and
        # leaves the runtime an index again.
        #
        # Layout: `(character * AB_CAT_COUNT + category) * AB_PER_CHARACTER`,
        # AB_EMPTY padded, in AUTHORED order within each category so the rows
        # read as the author wrote them. The companion count table is what the
        # cursor wraps on, because the list is COMPACT and the array's width is
        # therefore not the cursor's range.
        split, counts = [], []
        for ci in range(len(b["_char_abil"]) // AB_PER_CHARACTER):
            base = ci * AB_PER_CHARACTER
            mine = [a for a in b["_char_abil"][base:base + AB_PER_CHARACTER]
                    if a != AB_EMPTY]
            for cat in range(len(AB_CATEGORIES)):
                got = [a for a in mine if ability_category(abil[a]) == cat]
                counts.append(len(got))
                split += got + [AB_EMPTY] * (AB_PER_CHARACTER - len(got))
        L.append("; F6-UI-001: the same lists, split by command and compacted")
        L.append("bt_char_abil_cat:")
        L += byte_rows(split, 16)
        L.append("; and how many rows each (character, category) actually has")
        L.append("bt_char_cat_count:")
        L += byte_rows(counts, 16)
        L.append(".global bt_char_abil_cat, bt_char_cat_count")
        L.append("")

        # ---- 026-G-R1: THE SELECTABLE COMMANDS, PER CHARACTER -------------
        # **DERIVED FROM THE COUNTS ABOVE, WHICH IS WHAT THE DELEGATION ASKS
        # FOR.** A character with no magic must not be offered MAGIC and a
        # character with no skills must not be offered SKILL, and whether it
        # has any is exactly `bt_char_cat_count`. Nothing new is authored.
        #
        # ONE EIGHT-BYTE BLOCK PER CHARACTER, so the index is `char << 3`:
        # three shifts, no multiply, and the two scalars ride in the padding
        # the stride already pays for rather than needing tables of their own.
        #
        #   [0..5]  the selectable command ids, ASCENDING, BT_CMD_NONE padded
        #           -- the row -> command map, already compacted
        #   [6]     how many rows are selectable, which the cursor wraps on
        #   [7]     the mask, bit n set when command n is selectable, which is
        #           the command -> selectable test
        #
        # Both directions are needed and neither is derivable from the other
        # cheaply in 6502: the runtime draws by ROW and navigates by COMMAND.
        #
        # **AND THE NEIGHBOURS ARE TABULATED RATHER THAN SEARCHED.** A probe
        # loop -- step the command id, ask whether it is selectable, repeat --
        # measured nine bytes of BANK 4 per cursor arm plus a twenty-byte
        # predicate, in a bank at its ratified ceiling. Four bytes of bank 6
        # per character replace all of it with one indexed read, which is the
        # same trade F6-UI-001 made and the same reason: bank 6 has room and
        # bank 4 has none.
        cmds, rows, nxt, prv = [], [], [], []
        for ci in range(len(counts) // len(AB_CATEGORIES)):
            mine = counts[ci * len(AB_CATEGORIES):
                          (ci + 1) * len(AB_CATEGORIES)]
            blk_c, blk_r, blk_n, blk_p = command_blocks(mine)
            cmds += blk_c
            rows += blk_r
            nxt += blk_n
            prv += blk_p
        for label, data, what in (
                ("bt_char_cmds", cmds, "row -> command, [6] = how many"),
                ("bt_char_cmd_row", rows, "command -> row, NONE if hidden"),
                ("bt_char_cmd_next", nxt, "command -> the one below it"),
                ("bt_char_cmd_prev", prv, "command -> the one above it")):
            L.append(f"; 026-G-R1: {what}, eight bytes per character")
            L.append(f"{label}:")
            L += byte_rows(data, 8)
        L.append(".global bt_char_cmds, bt_char_cmd_row")
        L.append(".global bt_char_cmd_next, bt_char_cmd_prev")
        L.append("")
        L.append("bt_behav_lo:")
        L.append("        .byte " + ", ".join(f"<bt_behav_{i}"
                                              for i in range(len(classes))))
        L.append("bt_behav_hi:")
        L.append("        .byte " + ", ".join(f">bt_behav_{i}"
                                              for i in range(len(classes))))
        L.append("")

    # ======================= M2-F.1 §10: THE COMBAT DEFINITIONS =============
    # **IN BTRES, WHICH IS BANK 6, WHICH IS WINDOW B.** `cb_initialize` runs
    # from bank 5 in window A and reads these through window B, which
    # `battle_enter` maps to BATTLE_BANK_RES before initialization -- 022-B.2
    # moved the mapping ahead of `battle_init_state` for exactly this reason.
    # Nothing here is executed and nothing here is reachable while
    # exploration owns window B.
    #
    # ONE TABLE PER FIELD, INDEXED BY DEFINITION, rather than a record per
    # enemy. `lda bt_edef_atk, y` is one instruction; a record stride needs a
    # multiply or a pointer, and the initializer would pay it six times per
    # enemy slot.
    edefs = [b["_enemies"][n] for n in b["_enemy_order"]]
    L += ["",
          "; EXPORTED, unlike every table above it: `cb_initialize` lives in",
          "; bank 5 and reads these through window B, so they cross a module",
          "; boundary. `.global` rather than `.export` so the declaration is",
          "; the same shape the rest of the project uses.",
          ".global bt_edef_hp_lo, bt_edef_hp_hi, bt_edef_att, bt_edef_def",
          ".global bt_edef_agi, bt_edef_mag, bt_edef_res, bt_edef_luc",
          ".global bt_edef_ai, bt_edef_xp, bt_form_edef",
          "",
          "; ---- the enemy combat definitions, one table per field ----",
          "; Indexed by the definition id `cb_id` holds for an enemy slot.",
          f"; {len(edefs)} definitions: "
          + ", ".join(e["name"] for e in edefs)]
    L.append("bt_edef_hp_lo:")
    L.append("        .byte " + ", ".join(
        str(e["_combat"]["hp"] & 0xFF) for e in edefs))
    L.append("bt_edef_hp_hi:")
    L.append("        .byte " + ", ".join(
        str(e["_combat"]["hp"] >> 8) for e in edefs))
    for f in ("attack", "defense", "agility", "magic", "resistance", "luck"):
        L.append(f"bt_edef_{f[:3]}:")
        L.append("        .byte " + ", ".join(
            str(e["_combat"][f]) for e in edefs))
    L.append("bt_edef_ai:")
    L.append("        .byte " + ", ".join(
        str(BT_ENEMY_AI.index(e["_combat"]["ai"])) for e in edefs))
    # ---- 027-D: the authored experience reward, one byte per definition ----
    # **RESOURCE-DEFINED, AND PROVISIONAL LIKE EVERY OTHER COMBAT FIGURE.**
    # The runtime sums these for the DEFEATED enemies on victory and publishes
    # the total; M3 owns what happens to it. A byte per definition because four
    # of the largest still fit a 16-bit total, which is what `cb_reward_lo/hi`
    # carries.
    L.append("bt_edef_xp:")
    L.append("        .byte " + ", ".join(
        str(e["_combat"]["experience"]) for e in edefs))

    # ---- the per-formation enemy roster ----
    # **`$FF` IS AN ABSENT SLOT AND IT IS CB_EMPTY, NOT ZERO.** Zero is
    # definition 0, which is a real enemy; the `bt_mark` and `ent_def`
    # lessons both say the same thing and both were learned the hard way.
    # A formation with fewer than four members pads with CB_EMPTY, so
    # `cb_initialize` iterates a CONSTANT four slots and needs no count --
    # which is also why there is no `bt_form_count` table: a count would be
    # a population figure something could take a prefix bound on.
    L += ["",
          "; ---- the per-formation enemy roster, CB_ENEMY_MAX per formation -",
          "; Definition id per enemy slot, $FF = no enemy in that slot.",
          "; FOUR ENTRIES WHATEVER THE MEMBER COUNT: the initializer walks a",
          "; constant four slots, so a short formation is padded rather than",
          "; counted. A count is a population figure and nothing may iterate",
          "; on one."]
    L.append("bt_form_edef:")
    for i, f in enumerate(forms):
        row = [b["_enemy_order"].index(m["_enemy"]["name"])
               for m in f["members"]]
        row += [0xFF] * (BT_FORM_MEMBERS_MAX - len(row))
        L.append("        .byte " + ", ".join(str(v) for v in row)
                 + f"    ; {f['name']}")
    L += ["", ".popseg", ""]
    return "\n".join(L) + "\n"


def build_chr(ts: dict, tiles: dict, chr_bytes: int,
              ss: dict = None, frames: dict = None, order: list = None,
              anim: dict = None, font: dict = None,
              battle: dict = None) -> bytes:
    """The whole 256 KiB CHR image.

    Units 0-3 are the background pattern table and hold the tileset. Unit 4
    holds the player sprite frames, which the MMC3 maps to PPU $1000 through
    R2 -- the sprite pattern table. Everything else is zero.

    M1-E: when `anim` is present, each later animation frame is emitted as its
    own 2 KiB bank at the approved unit pairs -- a byte-for-byte copy of R0's
    window with ONLY the animated tiles replaced. §3 requires every byte
    outside the three animated tiles to be identical across banks, and copying
    is what makes that true by construction rather than by inspection.
    """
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

    # ---- M2-B: the production font at tile FONT_TILE_BASE ----
    # Written INTO the already-padded background window rather than appended,
    # because tile 128 is at a fixed offset and the tileset is shorter than
    # that. A tileset that ever grew past 2,048 bytes would collide, and that
    # is checked rather than assumed.
    if font is not None:
        at = FONT_TILE_BASE * TILE_BYTES
        tileset_bytes = len(ts["tiles"]) * TILE_BYTES
        if tileset_bytes > at:
            raise AssetError(
                f"{ts['_path']}: the tileset uses {tileset_bytes} bytes and "
                f"would overlap the font at tile {FONT_TILE_BASE} (byte "
                f"{at}). Either shrink the tileset or move FONT_TILE_BASE.")
        for code, tile in sorted(font.items()):
            off = at + (code - FONT_FIRST_CHAR) * TILE_BYTES
            data[off:off + TILE_BYTES] = tile

        # ---- 020-E.1 §2: A SECOND FONT SET, DRAWN IN COLOUR 2 ----
        # The active party member's NAME is highlighted. Doing it with the
        # attribute table is impossible cleanly: the four member rows are tile
        # rows 24-27 and a quadrant is TWO tile rows, so quadrant 24-25 covers
        # ROWAN *and* SABLE -- highlighting one would recolour its neighbour,
        # which §2 forbids.
        #
        # So the highlight is a different COLOUR INDEX in the SAME palette,
        # which §2 names as the preferred implementation: an alternate glyph
        # set identical in shape and drawn in colour 2 instead of colour 1.
        # **NO ATTRIBUTE BYTE CHANGES AT ALL** -- only the tile index does.
        #
        # The UI palette is `0F 30 10 00` and the interface frame tiles use
        # only colour indices 0 and 1 (measured), so entry 2 was unused and
        # becomes the highlight colour. Nothing existing changes appearance.
        #
        # A 1-bit glyph has its pixels in plane 0; colour 2 is plane 1, so the
        # alternate tile is the same bitmap with the planes SWAPPED. That is
        # why this needs no second artwork source and cannot drift from the
        # first: it is the same glyph.
        alt = FONT_TILE_ALT_BASE * TILE_BYTES
        if FONT_TILE_ALT_BASE + len(font) > 256:
            raise AssetError(
                f"the highlight font needs tiles {FONT_TILE_ALT_BASE}.."
                f"{FONT_TILE_ALT_BASE + len(font) - 1}, past 255")
        if FONT_TILE_ALT_BASE < FONT_TILE_BASE + len(font):
            raise AssetError(
                f"the highlight font at tile {FONT_TILE_ALT_BASE} overlaps "
                f"the normal font, which ends at tile "
                f"{FONT_TILE_BASE + len(font) - 1}")
        for code, tile in sorted(font.items()):
            off = alt + (code - FONT_FIRST_CHAR) * TILE_BYTES
            # plane 0 -> plane 1: the same shape in colour 2
            data[off:off + 8] = bytes(8)
            data[off + 8:off + TILE_BYTES] = tile[:8]

    #: The 2 KiB R0 window as frame 0 built it, kept for the copies below.
    # UNITS 0-1 ONLY, which is why the font in units 2-3 is identical in every
    # animation bank by construction.
    r0_window = bytes(data[:2 * CHR_UNIT_BYTES])

    if ss is not None:
        unit = ss["chr_unit"]
        start = unit * CHR_UNIT_BYTES
        if start < len(data):
            raise AssetError(
                f"{ss['_path']}: chr_unit {unit} starts at {start}, inside the "
                f"background pattern table")
        data += bytes(start - len(data))
        for name in order:
            data += encode_sprite_frame(frames[name])
        end = start + CHR_UNIT_BYTES
        if len(data) > end:
            raise AssetError(
                f"{ss['_path']}: {len(order)} frames overflow CHR unit {unit}")
        data += bytes(end - len(data))

    if anim is not None:
        for i, (patch, bank) in enumerate(zip(anim["frames"], anim["banks"])):
            if i == 0:
                continue                # frame 0 IS units 0-1, already written
            start = bank * CHR_UNIT_BYTES
            if start < len(data):
                raise AssetError(
                    f"{ts['_path']}: animation bank {bank} starts at {start}, "
                    f"inside data already emitted")
            data += bytes(start - len(data))
            window = bytearray(r0_window)
            for index, pattern in sorted(patch.items()):
                at = index * TILE_BYTES
                window[at:at + TILE_BYTES] = pattern
            data += window

    # ---- M2-D: the battle scene's own CHR ----
    # TWO SEPARATE PLACEMENTS, because they go to different pattern tables.
    # The background pair is what the scene maps into R0; the sprite unit is
    # what it maps into R2. R1 -- the FONT -- is deliberately untouched, which
    # is §4's "preserve the R1 text-font contract": the font stays readable
    # inside a battle without being duplicated into a battle bank.
    if battle is not None:
        # ONE 2 KiB WINDOW PER BACKGROUND BANK, EMITTED IN ADDRESS ORDER.
        # The shared terrain and interface occupy the same indices in every
        # one, so a single environment tile map serves every formation; the
        # rest of each window is that bank's enemy tiles. Bank 0 sits at CHR
        # unit 14, BELOW the sprite region at 16-19, and any further bank
        # above it -- so the sprites are emitted BETWEEN them. Emitting both
        # background banks first ran straight into the sprite emitter's own
        # overlap check, correctly and loudly.
        def emit_bg_bank(bi, acc):
            unit = battle["_chr_units"][bi]
            start = unit * CHR_UNIT_BYTES
            if start < len(acc):
                raise AssetError(
                    f"{battle['_path']}: battle background bank {bi} at CHR "
                    f"unit {unit} starts at {start}, inside data already "
                    f"emitted ({len(acc)} bytes)")
            acc += bytes(start - len(acc))
            # A bank's order is SHARED TILE NAMES followed by COMPOSITE
            # KEYS, and the two are looked up differently: a shared tile is
            # authored artwork, a composite was built at validation time.
            for entry in battle["_banks"][bi]["order"]:
                if isinstance(entry, str):
                    acc += encode_tile(battle["_tiles"][entry])
                else:
                    acc += battle["_pattern_of"][entry]
            end = start + 2 * CHR_UNIT_BYTES
            if len(acc) > end:
                raise AssetError(
                    f"{battle['_path']}: background bank {bi} overflows its "
                    f"2 KiB window at CHR units {unit}-{unit + 1}")
            acc += bytes(end - len(acc))

        emit_bg_bank(0, data)

        start = BT_CHR_SPR_UNIT * CHR_UNIT_BYTES
        if start < len(data):
            raise AssetError(
                f"{battle['_path']}: the battle sprite region at CHR unit "
                f"{BT_CHR_SPR_UNIT} starts at {start}, inside data already "
                f"emitted")
        data += bytes(start - len(data))
        # EVERY CHARACTER'S POSES, IN SLOT ORDER, THEN THE ICONS. The order is
        # the contract bt_pose_tile was emitted against.
        for sheet in battle["_chars"]:
            for name in sheet:
                data += encode_battle_frame(sheet[name])
        for name in battle["_icons"]:
            data += encode_tile(battle["_icons"][name])
        end = start + BT_CHR_SPR_UNITS * CHR_UNIT_BYTES
        if len(data) > end:
            raise AssetError(
                f"{battle['_path']}: the battle sprite tiles overflow CHR "
                f"units {BT_CHR_SPR_UNIT}.."
                f"{BT_CHR_SPR_UNIT + BT_CHR_SPR_UNITS - 1}")
        data += bytes(end - len(data))

        # The background banks ABOVE the sprite region -- 020-C §4's 80x80.
        for bi in range(1, len(battle["_chr_units"])):
            emit_bg_bank(bi, data)

    data += bytes(chr_bytes - len(data))
    return bytes(data)


def verify_animation_banks(chr_data: bytes, anim: dict, ts: dict) -> None:
    """Prove every byte outside the animated tiles is identical across banks.

    Assignment 014 §3 asks for this to be VERIFIED, not assumed. `build_chr`
    copies R0's window and patches it, so it is true by construction -- and a
    check that only re-derives the construction proves nothing. This reads the
    FINISHED CHR IMAGE back and compares, so it would catch a later change to
    the emitter, an overlapping bank, or a patch written at the wrong offset.
    """
    if anim is None:
        return
    window = 2 * CHR_UNIT_BYTES
    base = chr_data[0:window]
    allowed = set()
    for index in anim["indices"]:
        allowed.update(range(index * TILE_BYTES, (index + 1) * TILE_BYTES))
    for i, bank in enumerate(anim["banks"]):
        if i == 0:
            continue
        start = bank * CHR_UNIT_BYTES
        got = chr_data[start:start + window]
        if len(got) != window:
            raise AssetError(f"{ts['_path']}: animation bank {bank} is "
                             f"truncated at {len(got)} bytes")
        differing = {j for j in range(window) if got[j] != base[j]}
        stray = sorted(differing - allowed)
        if stray:
            raise AssetError(
                f"{ts['_path']}: animation bank {bank} differs from frame 0 "
                f"at {len(stray)} byte(s) outside the animated tiles, first "
                f"at offset {stray[0]} (tile index "
                f"{stray[0] // TILE_BYTES}). Only "
                f"{', '.join(anim['animated'])} may differ.")
        if not differing:
            raise AssetError(
                f"{ts['_path']}: animation bank {bank} is identical to frame "
                f"0, so that frame would show no change at all")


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
        # TRANSITIONS ARE VALIDATED ACROSS THE WHOLE MAP SET, after every
        # grid exists, because every interesting check is a cross-map one:
        # whether the destination id exists, whether the destination
        # coordinate is inside THAT map, and whether the metatile there is
        # walkable in THAT map's grid.
        validate_transitions(maps, ts, limits)

        # Sprites (M1-B). Exactly one set, like the tileset: a second would
        # need a runtime selector nothing asks for yet.
        sprite_names = sorted(p.stem
                              for p in (root / "sprites").glob("*.json"))
        if len(sprite_names) != 1:
            raise AssetError(
                f"{root}/sprites: found {len(sprite_names)} sprite sets "
                f"({', '.join(sprite_names) or 'none'}); M1-B compiles exactly "
                f"one")
        ss = load_sprite_set(root, sprite_names[0])
        sprite_frames = parse_sprite_sheet(root / ss["sheet"])
        sprite_order = validate_sprite_set(ss, sprite_frames)

        # NPCs LAST OF THE VALIDATORS. Every grid must exist before a terrain
        # check can run, and the sprite set must be loaded before an authored
        # appearance can be resolved to a frame-set index -- §3 requires
        # symbolic references be resolved at build time, which means the
        # thing they name has to exist by now.
        validate_npcs(maps, ts, limits, sprite_names)

        # AFTER validate_npcs, because NPC records are part of the bank's
        # occupancy and `_npcs` does not exist until then.
        validate_map_bank(maps, limits, cfg["prg_bank_size"])

        # M1-E water animation, optional. Absent -> the static baseline.
        anim = load_water_animation(ts, tiles)

        # M2-B: the production font, from the diagnostic artwork.
        font = load_font()

        # M2-C: the character definitions. AFTER the font, because the
        # validator rejects a name the font has no glyph for.
        roster = load_characters(root)
        chars = validate_characters(roster)

        # M2-D: the battle scene's resources. Also after the font, for the
        # same reason -- an environment or formation name is drawn with it.
        battle = validate_abilities(
            validate_battle(load_battle(root), root), chars)

        chr_data = build_chr(ts, tiles, cfg["chr_rom_bytes"],
                             ss, sprite_frames, sprite_order, anim, font,
                             battle)
        verify_animation_banks(chr_data, anim, ts)
    except AssetError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    write_if_changed(out / "world_chr.bin", chr_data)
    write_if_changed(out / "world_tileset.inc", emit_tileset_inc(ts, ts["tiles"]))
    write_if_changed(out / "world_sprites.inc", emit_sprites_inc(ss, sprite_order))
    write_if_changed(out / "world_maps.inc", emit_maps_inc(maps, limits))
    write_if_changed(out / "world_defs.inc",
                     emit_defs_inc(ts, maps, limits, ss, sprite_order, anim))
    write_if_changed(out / "world_text.inc", emit_text_inc(font))
    # TWO FILES, AND THE SPLIT IS LOAD BEARING. `world_party.inc` holds
    # CONSTANTS ONLY and any module may include it; `world_party_data.inc`
    # holds the tables and is included by party.s ALONE. Including a
    # data-bearing generated file twice would emit a second copy of every
    # table and the link would fail on duplicate labels -- which is exactly
    # what happened when battle.s first needed PTY_CHAR_COUNT.
    _party = emit_party_inc(roster, chars)
    _const, _data = _party.split("BT_SPLIT_MARKER\n", 1)
    _const += ("\n; The tables themselves are in world_party_data.inc, which\n"
               "; ONLY src/world/party.s includes. A module that needs a name\n"
               "; or a definition reads it through these globals.\n"
               ".global chardef_name_z, chardef_start_id, chardef_level\n"
               ".global chardef_hpmax_lo, chardef_hpmax_hi\n"
               ".global chardef_mpmax_lo, chardef_mpmax_hi\n"
               ".global chardef_atk, chardef_def, chardef_agi, chardef_mag\n"
               ".global chardef_res, chardef_lck\n"
               ".global chardef_eq_wep, chardef_eq_arm, chardef_eq_acc\n"
               ".global chardef_sprite\n")
    write_if_changed(out / "world_party.inc", _const)
    write_if_changed(out / "world_party_data.inc", _data)
    # SPLIT, like the party include and for the same reason: battle_entry.s
    # needs the CONSTANTS and must not get a second copy of the tables.
    _battle = emit_battle_inc(battle)
    _bconst, _bdata = _battle.split("BT_SPLIT_MARKER\n", 1)
    write_if_changed(out / "world_battle.inc", _bconst)
    write_if_changed(out / "world_battle_data.inc", _bdata)

    if not a.quiet:
        tile_bytes = len(ts["tiles"]) * TILE_BYTES
        print(f"world resources from {root}")
        print(f"  tileset {ts['_name']}: {len(ts['tiles'])} tiles "
              f"({tile_bytes} bytes of CHR), "
              f"{len(ts['metatiles'])} metatiles "
              f"({len(ts['metatiles']) * 5} bytes of tables)")
        sprite_bytes = len(sprite_order) * SPRITE_TILES * TILE_BYTES
        print(f"  sprites {ss['_name']}: {len(sprite_order)} frames of "
              f"{SPRITE_PIXELS}x{SPRITE_PIXELS} "
              f"({len(sprite_order) * SPRITE_TILES} native tiles, "
              f"{sprite_bytes} bytes of CHR unit {ss['chr_unit']})")
        # ---- THE BATTLE SCENE: 020-C §8 and 020-D §4 and §6 ----
        # Actual dimensions, tile allocations, CHR consumption and the figure
        # that binds -- SIMULTANEOUSLY MAPPED background CHR, one 2 KiB window
        # at a time.
        cap = 2 * CHR_UNIT_BYTES // TILE_BYTES
        nb = len(battle["_banks"])
        shared = len(battle["_shared_order"])
        print(f"  battle {battle['_name']}: {len(battle['_tiles'])} authored "
              f"background tiles, {shared} shared terrain + interface, "
              f"{len(battle['_pattern_of'])} composited patterns, in {nb} "
              f"background CHR bank{'s' if nb > 1 else ''} "
              f"({nb * 2 * CHR_UNIT_BYTES} bytes of CHR)")
        for bi, bank in enumerate(battle["_banks"]):
            unit = battle["_chr_units"][bi]
            used = len(bank["order"])
            here = [f"{battle['environments'][sc['env']]['name']}/"
                    f"{battle['formations'][sc['form']]['name']}"
                    for sc in battle["_scenes"] if sc["bank"] == bi]
            print(f"    bg bank {bi}: CHR units {unit}-{unit + 1}, "
                  f"{used} of {cap} tiles ({100.0 * used / cap:.1f}%), "
                  f"{used * TILE_BYTES} of {2 * CHR_UNIT_BYTES} bytes -- "
                  f"{', '.join(here)}")
        for e in battle["enemies"]:
            cells = e["_w"] * e["_h"]
            k = e["_cells"]
            ink = e["_ink"]
            print(f"    enemy {e['name']}: {e['_w'] * 8}x{e['_h'] * 8} px "
                  f"({e['_w']}x{e['_h']} tiles), palette {e['palette']}, "
                  f"cells {cells} = {k.get('opaque', 0)} opaque + "
                  f"{k.get('partial', 0)} partial + {k.get('clear', 0)} "
                  f"CLEAR, artwork bounds {ink['w']}x{ink['h']} px at "
                  f"({ink['x']},{ink['y']}), {ink['fill']:.0f}% ink, "
                  f"class {e['_class']}")
        for sc in battle["_scenes"]:
            env = battle["environments"][sc["env"]]["name"]
            f = battle["formations"][sc["form"]]
            span = f["_span"]
            print(f"    scene {env}/{f['name']}: {len(f['members'])} "
                  f"enemy(s), bg bank {sc['bank']} (CHR unit "
                  f"{battle['_chr_units'][sc['bank']]}), "
                  f"{len(sc['cells'])} VRAM writes of "
                  f"{sum(sc['kinds'].values())} cells, "
                  f"{len(sc['keys'])} distinct tiles, "
                  f"{sc['bank_tiles']} of {cap} mapped, span "
                  f"{span['w']}x{span['h']} tiles at "
                  f"({span['x']},{span['y']})")
        for f in battle["formations"]:
            for m in f["members"]:
                e = m["_enemy"]
                print(f"      {f['name']:11s} {e['name']:9s} "
                      f"{e['_w'] * 8}x{e['_h'] * 8} at tile "
                      f"({m['col']},{m['row']}) = px "
                      f"({m['col'] * 8},{m['row'] * 8})")
        for env in battle["environments"]:
            rows = {}
            for (c, r), v in env["_pal_of"].items():
                if r < BT_FIELD_ROWS:
                    rows.setdefault(v, []).append(r)
            detail = ", ".join(
                f"palette {v} on tile rows {min(rs)}-{max(rs) + 1}"
                for v, rs in sorted(rows.items()))
            print(f"    environment {env['name']}: {detail}")

        bank = cfg["prg_bank_size"]
        table = len(maps) * MAP_TABLE_ENTRY_BYTES
        total = table
        for m in maps:
            parts = map_encoded_bytes(m)
            total += parts["total"]
            screens = (m["width"] / limits["viewport_metatiles_x"]) * \
                      (m["height"] / limits["viewport_metatiles_y"])
            print(f"  map {m['id']} {m['_name']}: "
                  f"{m['width']}x{m['height']} metatiles, "
                  f"{m['width'] * 16}x{m['height'] * 16} px, "
                  f"{parts['total']} bytes, {screens:.2f} screens")
            print(f"      {encoded_breakdown(parts)}")
        # THE AGGREGATE, which no report gave before M1-F. The per-map
        # figures are each inside an 8,000-byte budget and say nothing about
        # whether the SET fits the 8,192-byte bank.
        print(f"  map bank: {total} of {bank} bytes "
              f"({100.0 * total / bank:.1f}%), "
              f"{bank - total} free -- {len(maps)} maps plus a "
              f"{table}-byte map table")
    return 0


if __name__ == "__main__":
    sys.exit(main())
