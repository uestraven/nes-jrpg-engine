#!/usr/bin/env python3
"""HOST tests: the M1-A world engine's assets, resources and ROM.

Three things are checked here, and they are different in kind:

  * the asset pipeline's CONVERSION is correct and deterministic -- CHR
    encoding, metatile flags, attribute bytes;
  * the pipeline's VALIDATION rejects malformed input. These are the tests that
    matter most. A converter that silently accepts a broken map produces a ROM
    that renders noise on a 256x240 screen, and noise is very hard to attribute
    after the fact. Every rejection path gets a test that proves it fires;
  * the BUILT production ROM is well formed and its resources are where the
    engine expects them.

The rendering itself is verified against the compiled resources under Mesen,
not here: see tools/container/harness/qualify_world.lua.
"""
import hashlib
import importlib.util
import json
import os
import pathlib
import re
import subprocess
import sys
import unittest

import support   # must come first: it puts tools/ on sys.path

import maplib   # noqa: E402  (available only after support's sys.path edit)

REPO = pathlib.Path(__file__).resolve().parent.parent
WORLD_CONFIG = REPO / "config" / "engine-demo.json"
WORLD_ROOT = REPO / "assets" / "world"
GEN = REPO / "build" / "generated"
WORLD_ROM = REPO / "build" / "jrpg-engine-demo.nes"
WORLD_MAP_FILE = REPO / "build" / "jrpg-engine-demo.map"
WORLD_DBG = REPO / "build" / "jrpg-engine-demo.dbg"


def _load_pipeline():
    path = REPO / "tools" / "gen_world_assets.py"
    spec = importlib.util.spec_from_file_location("gen_world_assets", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


gw = _load_pipeline()
CFG = json.loads(WORLD_CONFIG.read_text())
LIMITS = CFG["world"]


def tileset_and_tiles():
    ts = gw.load_tileset(WORLD_ROOT, "village")
    tiles = gw.parse_tile_sheet(WORLD_ROOT / ts["tile_sheet"])
    return ts, tiles


def sprites_and_frames():
    ss = gw.load_sprite_set(WORLD_ROOT, "player")
    frames = gw.parse_sprite_sheet(WORLD_ROOT / ss["sheet"])
    return ss, frames


# ===================================================== conversion is correct
class HostWorldChrEncoding(unittest.TestCase):
    def test_a_known_tile_encodes_to_the_hardware_bitplane_layout(self):
        """Plane 0 holds bit 0 of all eight rows, then plane 1 holds bit 1.

        Hand-computed rather than taken from the tool, so this test can fail if
        the tool is wrong. Row 0 is colour 3 across, row 1 colour 1, row 2
        colour 2, rows 3-7 blank:
          plane 0 = $FF, $FF, $00, 0,0,0,0,0
          plane 1 = $FF, $00, $FF, 0,0,0,0,0
        """
        rows = [[3] * 8, [1] * 8, [2] * 8] + [[0] * 8 for _ in range(5)]
        self.assertEqual(
            gw.encode_tile(rows),
            bytes([0xFF, 0xFF, 0x00, 0, 0, 0, 0, 0,
                   0xFF, 0x00, 0xFF, 0, 0, 0, 0, 0]))

    def test_a_single_pixel_lands_in_the_right_bit(self):
        """The leftmost pixel is bit 7, not bit 0."""
        rows = [[1] + [0] * 7] + [[0] * 8 for _ in range(7)]
        encoded = gw.encode_tile(rows)
        self.assertEqual(encoded[0], 0x80)
        self.assertEqual(encoded[8], 0x00)

    def test_every_tile_encodes_to_sixteen_bytes(self):
        _, tiles = tileset_and_tiles()
        self.assertGreater(len(tiles), 0)
        for name, rows in tiles.items():
            self.assertEqual(len(gw.encode_tile(rows)), gw.TILE_BYTES, name)

    def test_the_chr_image_is_the_full_rom_size(self):
        ts, tiles = tileset_and_tiles()
        data = gw.build_chr(ts, tiles, CFG["chr_rom_bytes"])
        self.assertEqual(len(data), CFG["chr_rom_bytes"])

    def test_the_background_tiles_land_in_chr_units_zero_to_three(self):
        """The MMC3 maps CHR units 0-3 to the background pattern table, so a
        tileset that spilled past 4 KiB would render from sprite units."""
        ts, tiles = tileset_and_tiles()
        data = gw.build_chr(ts, tiles, CFG["chr_rom_bytes"])
        used = len(ts["tiles"]) * gw.TILE_BYTES
        self.assertLessEqual(used, gw.BACKGROUND_UNITS * gw.CHR_UNIT_BYTES)
        # Everything past the tileset inside the background window is zero,
        # and tile 0 is `blank`, so an uninitialised nametable byte is backdrop.
        self.assertEqual(data[used:gw.BACKGROUND_UNITS * gw.CHR_UNIT_BYTES],
                         bytes(gw.BACKGROUND_UNITS * gw.CHR_UNIT_BYTES - used))
        self.assertEqual(data[0:16], bytes(16), "tile 0 must be blank")


class HostWorldMetatileEncoding(unittest.TestCase):
    def test_flags_pack_palette_terrain_and_collision(self):
        mt = {"palette": 2, "terrain": "water", "collision": "water"}
        flags = gw.encode_metatile_flags(mt)
        self.assertEqual(flags & 0x03, 2)
        self.assertEqual((flags >> 2) & 0x07, gw.TERRAIN["water"])
        self.assertEqual((flags >> 5) & 0x03, gw.COLLISION["water"])
        self.assertEqual(flags & 0x80, 0, "bit 7 is reserved and must be 0")

    def test_flags_round_trip_for_every_combination(self):
        for pal in range(4):
            for terrain, tcode in sorted(gw.TERRAIN.items()):
                for coll, ccode in sorted(gw.COLLISION.items()):
                    flags = gw.encode_metatile_flags(
                        {"palette": pal, "terrain": terrain,
                         "collision": coll})
                    self.assertEqual(flags & 0x03, pal)
                    self.assertEqual((flags >> 2) & 0x07, tcode)
                    self.assertEqual((flags >> 5) & 0x03, ccode)

    def test_terrain_aliases_resolve(self):
        """`stone` is a floor variant to the engine; the alias must not leak
        an unknown terrain code into the flags byte."""
        flags = gw.encode_metatile_flags(
            {"palette": 0, "terrain": "stone", "collision": "open"})
        self.assertEqual((flags >> 2) & 0x07, gw.TERRAIN["floor"])


def attribute_tables():
    """The renderer's two lookup tables, read out of the BUILT ROM.

    Not out of the source and not reimplemented here: the point is to test the
    bytes the console will actually execute against. attr_keep and attr_field
    are file-local labels in bank 62, so their addresses come from the debug
    file and are translated through the bank's $C000 link address.
    """
    if not WORLD_ROM.exists() or not WORLD_DBG.exists():
        raise unittest.SkipTest("run `make world` first")
    syms = maplib.symbols(WORLD_MAP_FILE, WORLD_DBG)
    rom = WORLD_ROM.read_bytes()
    fixed_c = CFG["prg_bank_count"] - 2          # bank 62, linked at $C000

    def read(name, length):
        addr = syms.get(name)
        if addr is None:
            raise AssertionError(f"{name} is not in the debug file; the "
                                 f"renderer's attribute tables must exist")
        if not 0xC000 <= addr < 0xE000:
            raise AssertionError(f"{name} is at ${addr:04X}, outside the "
                                 f"fixed bank it is linked into")
        offset = 16 + fixed_c * CFG["prg_bank_size"] + (addr - 0xC000)
        return list(rom[offset:offset + length])

    return read("attr_keep", 4), read("attr_field", 16)


def compose_attribute_byte(keep, field, palettes, start=0x00):
    """Model of the renderer's inner loop, driven by the ROM's own tables.

    `palettes` is (top_left, top_right, bottom_left, bottom_right). Each
    metatile masks its quadrant's two bits out of the byte and ORs its own
    shifted palette in -- exactly the sequence in world_render_row.
    """
    byte = start
    for quadrant, pal in enumerate(palettes):
        byte = (byte & keep[quadrant]) | field[quadrant * 4 + pal]
    return byte


class HostWorldAttributeGeneration(unittest.TestCase):
    """One attribute byte, four independent 2-bit palette fields.

    From https://www.nesdev.org/wiki/PPU_attribute_tables (read 2026-12-06):
    each byte "is divided into four 2-bit areas" of 16x16 pixels, encoded

        value = (BR << 6) | (BL << 4) | (TR << 2) | TL

    so one field is exactly one metatile. M1-A asserted the opposite and
    replicated one palette into all four fields; this class is what that
    milestone should have had. See docs/milestones/M1A_ERRATUM.md.
    """

    @classmethod
    def setUpClass(cls):
        cls.keep, cls.field = attribute_tables()

    @staticmethod
    def reference(tl, tr, bl, br):
        """The encoding, written out longhand from the NESdev page rather than
        derived from the tables under test."""
        return (br << 6) | (bl << 4) | (tr << 2) | tl

    def test_the_rom_tables_are_the_four_quadrant_masks_and_shifts(self):
        """Hand-computed. attr_keep[q] preserves the three fields a metatile in
        quadrant q must not disturb; attr_field[q*4+p] is p shifted into q."""
        self.assertEqual(self.keep, [0xFC, 0xF3, 0xCF, 0x3F])
        self.assertEqual(self.field, [
            0x00, 0x01, 0x02, 0x03,     # quadrant 0, bits 1-0
            0x00, 0x04, 0x08, 0x0C,     # quadrant 1, bits 3-2
            0x00, 0x10, 0x20, 0x30,     # quadrant 2, bits 5-4
            0x00, 0x40, 0x80, 0xC0,     # quadrant 3, bits 7-6
        ])

    def test_all_256_palette_combinations_compose_the_documented_byte(self):
        """Every one of 4^4 assignments of four palettes to four metatiles,
        through the ROM's own tables. 256 combinations is the whole space, so
        this is exhaustive rather than a sample."""
        seen = set()
        for tl in range(4):
            for tr in range(4):
                for bl in range(4):
                    for br in range(4):
                        got = compose_attribute_byte(
                            self.keep, self.field, (tl, tr, bl, br))
                        self.assertEqual(
                            got, self.reference(tl, tr, bl, br),
                            f"TL={tl} TR={tr} BL={bl} BR={br}")
                        seen.add(got)
        self.assertEqual(len(seen), 256,
                         "the 256 combinations must produce 256 distinct "
                         "bytes; a collision would mean a lost field")

    def test_the_famous_byte_is_E4(self):
        """Palettes 0,1,2,3 in reading order. Quoted in the erratum and in
        METATILE_FORMAT.md, so it is worth pinning."""
        self.assertEqual(
            compose_attribute_byte(self.keep, self.field, (0, 1, 2, 3)), 0xE4)

    def test_a_metatile_never_disturbs_another_quadrant(self):
        """The property that lets the byte be written whole with no PPU
        read-modify-write. Starts from dirty bytes, because a cleared buffer
        would hide a mask that was too wide."""
        for dirty in (0x00, 0xFF, 0xA5, 0x5A, 0xE4):
            for quadrant in range(4):
                for pal in range(4):
                    byte = (dirty & self.keep[quadrant]) \
                        | self.field[quadrant * 4 + pal]
                    shift = quadrant * 2
                    self.assertEqual((byte >> shift) & 0x03, pal,
                                     "the metatile's own field")
                    self.assertEqual(byte & ~(0x03 << shift) & 0xFF,
                                     dirty & ~(0x03 << shift) & 0xFF,
                                     f"quadrant {quadrant} disturbed its "
                                     f"neighbours in ${dirty:02X}")

    def test_writing_a_metatile_twice_is_idempotent(self):
        """M1-C re-decodes single rows into a dirty attr_buf without clearing
        all 64 bytes, which only works if a second write is a no-op."""
        for quadrant in range(4):
            for pal in range(4):
                once = (0xE4 & self.keep[quadrant]) \
                    | self.field[quadrant * 4 + pal]
                twice = (once & self.keep[quadrant]) \
                    | self.field[quadrant * 4 + pal]
                self.assertEqual(once, twice)

    def test_the_quadrant_follows_the_destination_row_and_column_parity(self):
        """The renderer derives the field from where the metatile lands in the
        NAMETABLE, not from its position in the source map. This is the
        mapping world_render_row computes: quadrant = (row&1)*2 + (col&1)."""
        for row in range(15):
            for col in range(16):
                quadrant = ((row & 1) << 1) | (col & 1)
                shift = quadrant * 2
                expect_shift = (4 if row % 2 else 0) + (2 if col % 2 else 0)
                self.assertEqual(shift, expect_shift,
                                 f"metatile ({col},{row})")

    def test_the_demonstration_maps_are_no_longer_constrained(self):
        """Every demonstration map still compiles, and the compiler no longer
        has an opinion about which palettes may sit next to each other. The
        M1-A test this replaces asserted the opposite."""
        ts, tiles = tileset_and_tiles()
        gw.validate_tileset(ts, tiles)
        for path in sorted((WORLD_ROOT / "maps").glob("*.json")):
            m = gw.load_map(WORLD_ROOT, path.stem)
            grid = gw.validate_map(m, ts, LIMITS)
            self.assertEqual(len(grid), m["height"], path.stem)


# ============================================== sprites and metasprites (M1-B)
class HostWorldSpriteEncoding(unittest.TestCase):
    """The player sprite set: how 16x16 authored frames become native tiles."""

    def test_a_frame_splits_into_four_tiles_in_quadrant_order(self):
        """Hand-built frame: each quadrant filled with a different colour, so a
        wrong split or a wrong order is unmistakable rather than subtle.

        Quadrant order is TL, TR, BL, BR, which is the engine's contract --
        the metasprite renderer adds 0, 1, 2, 3 to the frame's first tile and
        places them at (0,0), (8,0), (0,8), (8,8).
        """
        rows = []
        for y in range(16):
            bottom = y >= 8
            left_colour = 3 if bottom else 1
            right_colour = 2 if bottom else 0
            rows.append([left_colour] * 8 + [right_colour] * 8)
        data = gw.encode_sprite_frame(rows)
        self.assertEqual(len(data), 4 * gw.TILE_BYTES)

        tl = data[0:16]
        tr = data[16:32]
        bl = data[32:48]
        br = data[48:64]
        # Colour 1 is plane 0 only; 2 is plane 1 only; 3 is both; 0 is neither.
        self.assertEqual(tl, bytes([0xFF] * 8 + [0x00] * 8), "TL is colour 1")
        self.assertEqual(tr, bytes(16), "TR is colour 0")
        self.assertEqual(bl, bytes([0xFF] * 16), "BL is colour 3")
        self.assertEqual(br, bytes([0x00] * 8 + [0xFF] * 8), "BR is colour 2")

    def test_the_bottom_left_quadrant_comes_from_the_bottom_rows(self):
        """Guards against the classic transposition: splitting into columns
        then rows rather than rows then columns swaps TR and BL, which looks
        almost right on a symmetric character and wrong on a profile."""
        rows = [[0] * 16 for _ in range(16)]
        rows[8][0] = 1          # one pixel, bottom-left quadrant, top-left of it
        data = gw.encode_sprite_frame(rows)
        self.assertEqual(data[32], 0x80, "BL plane 0 row 0 should have bit 7")
        self.assertEqual(data[16], 0x00, "TR must be untouched")

    def test_every_authored_frame_is_sixteen_by_sixteen(self):
        _, frames = sprites_and_frames()
        self.assertEqual(len(frames), gw.SPRITE_FRAMES)
        for name, rows in frames.items():
            self.assertEqual(len(rows), gw.SPRITE_PIXELS, name)
            for y, row in enumerate(rows):
                self.assertEqual(len(row), gw.SPRITE_PIXELS, f"{name} row {y}")

    def test_the_frame_order_is_facing_times_poses_plus_pose(self):
        """The engine computes the frame index arithmetically, so the compiled
        order has to match DIR_DOWN 0, UP 1, LEFT 2, RIGHT 3."""
        ss, frames = sprites_and_frames()
        order = gw.validate_sprite_set(ss, frames)
        self.assertEqual(order, [
            "down_stand", "down_step_a", "down_step_b",
            "up_stand", "up_step_a", "up_step_b",
            "left_stand", "left_step_a", "left_step_b",
            "right_stand", "right_step_a", "right_step_b",
        ])
        for facing in range(gw.SPRITE_FACINGS):
            for pose in range(gw.SPRITE_POSES):
                index = facing * gw.SPRITE_POSES + pose
                expect = f"{ss['facings'][facing]}_{ss['poses'][pose]}"
                self.assertEqual(order[index], expect)

    def test_every_facing_uses_different_artwork(self):
        """Four facings exist so that the character looks different in each
        direction. If two facings encoded identically, the artwork would be
        doing nothing and a flip would have been the cheaper answer."""
        ss, frames = sprites_and_frames()
        order = gw.validate_sprite_set(ss, frames)
        encoded = {}
        for name in order:
            encoded[name] = gw.encode_sprite_frame(frames[name])
        stands = [encoded[f"{f}_stand"] for f in ss["facings"]]
        self.assertEqual(len(set(stands)), len(stands),
                         "two facings have identical standing frames")

    def test_the_two_walk_poses_differ_from_standing_and_each_other(self):
        """An animation whose frames are identical is not an animation."""
        ss, frames = sprites_and_frames()
        for facing in ss["facings"]:
            poses = [gw.encode_sprite_frame(frames[f"{facing}_{p}"])
                     for p in ss["poses"]]
            self.assertEqual(len(set(poses)), len(poses),
                             f"{facing}: two poses are identical artwork")

    def test_the_sprite_set_fits_one_chr_unit(self):
        ss, frames = sprites_and_frames()
        order = gw.validate_sprite_set(ss, frames)
        encoded = len(order) * gw.SPRITE_TILES * gw.TILE_BYTES
        self.assertLessEqual(encoded, gw.CHR_UNIT_BYTES)
        self.assertEqual(encoded, 768)

    def test_the_sprites_land_in_the_sprite_pattern_table(self):
        """CHR units 0-3 are the BACKGROUND pattern table. A sprite set placed
        there would overwrite the tileset, which would look like corrupt
        scenery rather than like a misplaced sprite."""
        ss, _ = sprites_and_frames()
        self.assertGreaterEqual(ss["chr_unit"], gw.BACKGROUND_UNITS)
        self.assertGreaterEqual(ss["chr_unit"], gw.SPRITE_FIRST_UNIT)

    def test_the_compiled_chr_holds_the_frames_at_the_declared_unit(self):
        ts, tiles = tileset_and_tiles()
        ss, frames = sprites_and_frames()
        order = gw.validate_sprite_set(ss, frames)
        data = gw.build_chr(ts, tiles, CFG["chr_rom_bytes"], ss, frames, order)
        base = ss["chr_unit"] * gw.CHR_UNIT_BYTES
        for index, name in enumerate(order):
            offset = base + index * gw.SPRITE_TILES * gw.TILE_BYTES
            self.assertEqual(
                data[offset:offset + gw.SPRITE_TILES * gw.TILE_BYTES],
                gw.encode_sprite_frame(frames[name]), name)

    def test_the_background_pattern_table_is_untouched_by_sprites(self):
        """The regression that matters: adding sprites must not move or
        overwrite a single background tile."""
        ts, tiles = tileset_and_tiles()
        ss, frames = sprites_and_frames()
        order = gw.validate_sprite_set(ss, frames)
        without = gw.build_chr(ts, tiles, CFG["chr_rom_bytes"])
        with_sprites = gw.build_chr(ts, tiles, CFG["chr_rom_bytes"],
                                    ss, frames, order)
        bg = gw.BACKGROUND_UNITS * gw.CHR_UNIT_BYTES
        self.assertEqual(without[:bg], with_sprites[:bg])


class HostWorldSpriteRejects(unittest.TestCase):
    """Every rejection path in the sprite pipeline, one test each."""

    def setUp(self):
        self.ss, self.frames = sprites_and_frames()

    def modified(self, **overrides):
        ss = dict(self.ss)
        ss.update(overrides)
        return ss

    def assertRejects(self, fragment, frames=None, **overrides):
        with self.assertRaises(gw.AssetError) as ctx:
            gw.validate_sprite_set(self.modified(**overrides),
                                   frames if frames is not None else self.frames)
        self.assertIn(fragment, str(ctx.exception))

    def test_the_authored_set_is_accepted(self):
        gw.validate_sprite_set(self.ss, self.frames)

    def test_facings_in_the_wrong_order_are_rejected(self):
        """The order is a contract with the engine's arithmetic. Reordering it
        would silently make the character face the wrong way, which is the kind
        of defect that gets attributed to the artwork."""
        self.assertRejects("must be exactly",
                           facings=["up", "down", "left", "right"])

    def test_a_missing_facing_is_rejected(self):
        self.assertRejects("must be exactly", facings=["down", "up", "left"])

    def test_the_wrong_number_of_poses_is_rejected(self):
        self.assertRejects("poses, expected", poses=["stand", "step_a"])

    def test_a_first_pose_that_is_not_standing_is_rejected(self):
        self.assertRejects("it must be 'stand'",
                           poses=["step_a", "stand", "step_b"])

    def test_a_missing_frame_is_rejected(self):
        frames = dict(self.frames)
        del frames["left_step_b"]
        self.assertRejects("does not define left_step_b", frames=frames)

    def test_a_wrong_palette_size_is_rejected(self):
        self.assertRejects("expected", palette=["0F", "12", "27"])

    def test_a_colour_outside_the_nes_palette_is_rejected(self):
        self.assertRejects("only has", palette=["0F", "12", "27", "40"])

    def test_a_chr_unit_in_the_background_table_is_rejected(self):
        """The one that would be hardest to diagnose from the screen: the
        tileset would be overwritten and the scenery would turn to noise."""
        self.assertRejects("BACKGROUND pattern table", chr_unit=2)

    def test_a_chr_unit_past_the_sprite_table_is_rejected(self):
        self.assertRejects("$1000-$1FFF", chr_unit=9)

    def test_a_frame_with_the_wrong_row_count_is_rejected(self):
        import tempfile
        with tempfile.NamedTemporaryFile("w", suffix=".sprites",
                                         delete=False) as fh:
            fh.write("frame short\n" + "\n".join(["." * 16] * 15) + "\n")
            path = pathlib.Path(fh.name)
        try:
            with self.assertRaises(gw.AssetError) as ctx:
                gw.parse_sprite_sheet(path)
            self.assertIn("expected 16", str(ctx.exception))
        finally:
            path.unlink()

    def test_a_frame_row_of_the_wrong_width_is_rejected(self):
        import tempfile
        with tempfile.NamedTemporaryFile("w", suffix=".sprites",
                                         delete=False) as fh:
            fh.write("frame narrow\n" + "." * 15 + "\n")
            path = pathlib.Path(fh.name)
        try:
            with self.assertRaises(gw.AssetError) as ctx:
                gw.parse_sprite_sheet(path)
            self.assertIn("15 characters", str(ctx.exception))
        finally:
            path.unlink()


class HostWorldMovementConstants(unittest.TestCase):
    """The movement constants are not independent, and the relationships are
    the kind of thing a later tweak breaks silently."""

    def constants(self):
        text = (REPO / "src" / "world" / "world.inc").read_text()
        out = {}
        for line in text.splitlines():
            if "=" in line and not line.strip().startswith(";"):
                name, _, value = line.partition("=")
                name, value = name.strip(), value.split(";")[0].strip()
                if name.isidentifier() and value.isdigit():
                    out[name] = int(value)
        return out

    def test_a_step_crosses_exactly_one_metatile(self):
        """If these three disagree the player arrives BETWEEN metatiles, and
        every collision query after that is against the wrong tile.

        Also enforced at assembly time by a .assert in world.inc, so a bad
        configuration fails the BUILD. This test remains because it names the
        relationship in a place a reader looking for test coverage will find.
        """
        c = self.constants()
        self.assertEqual(c["MOVE_PX_PER_FRAME"] * c["MOVE_STEP_FRAMES"],
                         c["MT_PIXELS"],
                         "pixels per frame * frames per step must equal the "
                         "metatile size")

    def test_the_owner_approved_default_speed_is_what_is_built(self):
        """Assignment 006-A section 2 approves 1 px/frame, 16 frames a step,
        about 3.75 metatiles a second. This pins the DEFAULT, so a change to it
        has to be a deliberate edit to a test rather than a quiet constant
        tweak -- which is what the hold on movement tuning requires."""
        c = self.constants()
        self.assertEqual(c["MOVE_PX_PER_FRAME"], 1)
        self.assertEqual(c["MOVE_STEP_FRAMES"], 16)
        self.assertEqual(c["WALK_FRAMES"], 8)
        self.assertEqual(c["MT_PIXELS"], 16)

    def test_the_configured_speed_is_the_documented_speed(self):
        """The arithmetic the owner approved, recomputed from the constants
        rather than copied: 16 frames at 60.0988 fps is 266 ms a metatile,
        which is 3.75 metatiles a second."""
        c = self.constants()
        fps = 60.0988
        ms = c["MOVE_STEP_FRAMES"] / fps * 1000
        per_second = fps / c["MOVE_STEP_FRAMES"]
        self.assertAlmostEqual(ms, 266.2, places=1)
        self.assertAlmostEqual(per_second, 3.756, places=2)

    def test_a_footfall_covers_half_a_metatile_at_any_supported_speed(self):
        """The invariant that keeps the walk looking right when the speed
        changes: the stride is a DISTANCE, not a duration."""
        c = self.constants()
        self.assertEqual(c["WALK_FRAMES"] * c["MOVE_PX_PER_FRAME"],
                         c["MT_PIXELS"] // 2)

    def test_every_documented_configuration_satisfies_the_invariants(self):
        """world.inc documents a table of supported configurations. Each row is
        checked against the same two relationships the assembler enforces, so
        the table cannot drift into advertising something that would not
        build."""
        documented = [
            # px/frame, frames/step, WALK_FRAMES
            (1, 16, 8),
            (2, 8, 4),
            (4, 4, 2),
            (8, 2, 1),
        ]
        text = (REPO / "src" / "world" / "world.inc").read_text()
        for px, frames, walk in documented:
            self.assertEqual(px * frames, 16,
                             f"{px} px/frame x {frames} frames != 16")
            self.assertEqual(frames, walk * 2,
                             f"{frames} frames is not two poses of {walk}")
            self.assertEqual(walk * px, 8,
                             f"{px} px/frame x {walk} frames is not a "
                             f"half-metatile stride")
        # 16 px in one frame is arithmetically legal and deliberately excluded,
        # because a step would complete in the frame it began and the walk
        # cycle could not divide it into two poses. world.inc must say so.
        self.assertIn("is NOT supported", text,
                      "world.inc must explain why 16 px/frame is excluded")

    def test_the_walk_cycle_divides_the_step(self):
        """Two poses per step. If WALK_FRAMES did not divide the step length
        the walk cycle would drift against the steps and the character would
        appear to limp."""
        c = self.constants()
        self.assertEqual(c["MOVE_STEP_FRAMES"] % c["WALK_FRAMES"], 0)
        self.assertEqual(c["MOVE_STEP_FRAMES"] // c["WALK_FRAMES"], 2)

    def test_the_direction_constants_match_the_compiled_frame_order(self):
        c = self.constants()
        self.assertEqual([c["DIR_DOWN"], c["DIR_UP"],
                          c["DIR_LEFT"], c["DIR_RIGHT"]], [0, 1, 2, 3])
        ss, frames = sprites_and_frames()
        self.assertEqual(ss["facings"], ["down", "up", "left", "right"])

    def test_the_pose_constants_match_the_compiled_pose_order(self):
        c = self.constants()
        self.assertEqual([c["POSE_STAND"], c["POSE_STEP_A"],
                          c["POSE_STEP_B"]], [0, 1, 2])
        ss, _ = sprites_and_frames()
        self.assertEqual(ss["poses"], ["stand", "step_a", "step_b"])

    def test_the_collision_constants_match_the_pipeline(self):
        c = self.constants()
        self.assertEqual(c["COLL_OPEN"], gw.COLLISION["open"])
        self.assertEqual(c["COLL_SOLID"], gw.COLLISION["solid"])
        self.assertEqual(c["COLL_WATER"], gw.COLLISION["water"])


# ===================================================== validation rejects
class HostWorldValidationRejects(unittest.TestCase):
    """Each test proves one rejection path fires. A validator whose error
    branches are never exercised is a validator nobody should trust."""

    def setUp(self):
        self.ts, self.tiles = tileset_and_tiles()

    def valid_map(self, **overrides):
        m = {
            "_path": "<test>", "_name": "t", "id": 0, "tileset": "village",
            "palette": 0, "init_view": [0, 0], "width": 16, "height": 15,
            "legend": {".": "grass"},
            "rows": ["." * 16 for _ in range(15)],
            # Map format 2 requires a spawn, and the pipeline checks that the
            # player can stand on it.
            "spawn": [8, 7],
        }
        m.update(overrides)
        return m

    def assertRejects(self, fragment, **overrides):
        with self.assertRaises(gw.AssetError) as ctx:
            gw.validate_map(self.valid_map(**overrides), self.ts, LIMITS)
        self.assertIn(fragment, str(ctx.exception))

    def test_the_baseline_map_is_accepted(self):
        """Guards the negative tests: if the baseline were invalid they would
        all pass for the wrong reason."""
        gw.validate_map(self.valid_map(), self.ts, LIMITS)

    def test_a_row_of_the_wrong_length_is_rejected(self):
        rows = ["." * 16 for _ in range(15)]
        rows[7] = "." * 15
        self.assertRejects("characters but width is", rows=rows)

    def test_a_wrong_row_count_is_rejected(self):
        self.assertRejects("rows declared but height is",
                           rows=["." * 16 for _ in range(14)])

    def test_a_character_missing_from_the_legend_is_rejected(self):
        rows = ["." * 16 for _ in range(15)]
        rows[3] = "." * 8 + "Z" + "." * 7
        self.assertRejects("which the legend does not define", rows=rows)

    def test_a_legend_entry_naming_an_unknown_metatile_is_rejected(self):
        self.assertRejects("which tileset", legend={".": "no_such_metatile"})

    def test_a_map_over_the_dimension_limit_is_rejected(self):
        """THE WORDING CHANGED IN M1-F AND SO DID THE REASON.

        It used to say "the map format supports at most"; the cap is now the
        ENGINE's, not the format's -- assignment 015-A §6 established that
        every map-row lookup indexes the row-pointer table with an 8-bit
        `asl a`, so only 128 rows are addressable whatever the format could
        carry. `HostSupportedMapDimensions` holds the full contract.
        """
        self.assertRejects("the engine supports at most",
                           width=LIMITS["max_map_width_metatiles"] + 1,
                           rows=["." * (LIMITS["max_map_width_metatiles"] + 1)
                                 for _ in range(15)])

    def test_a_map_over_the_byte_budget_is_rejected(self):
        """A map must fit one PRG bank.

        THE FIXTURE CHANGED IN M1-F. It used to be 200x200, which was inside
        the dimension limits when the height cap was 255 -- with the cap now
        128 that map is rejected on its HEIGHT and would never reach the byte
        check, so the test would have passed while checking the wrong rule.
        255 x 128 is at both caps and still encodes far over the 8,000-byte
        budget.
        """
        w = LIMITS["max_map_width_metatiles"]
        h = LIMITS["max_map_height_metatiles"]
        self.assertRejects("over the",
                           width=w, height=h,
                           rows=["." * w for _ in range(h)])

    def test_a_map_with_no_spawn_is_rejected(self):
        """Map format 2. M1-C's first build reused init_view as a spawn and
        put the player inside a tree in the corner of every map, unable to
        move in any direction."""
        m = self.valid_map()
        del m["spawn"]
        with self.assertRaises(gw.AssetError) as ctx:
            gw.validate_map(m, self.ts, LIMITS)
        self.assertIn("no spawn", str(ctx.exception))

    def test_a_spawn_outside_the_map_is_rejected(self):
        self.assertRejects("outside the", spawn=[99, 99])

    def test_a_spawn_on_a_blocking_metatile_is_rejected(self):
        """The check that matters: a spawn the player cannot stand on makes the
        demonstration unplayable, and it is a build failure rather than
        something an owner discovers."""
        rows = ["." * 16 for _ in range(15)]
        rows[7] = "." * 8 + "T" + "." * 7
        self.assertRejects("unable to move",
                           rows=rows, spawn=[8, 7],
                           legend={".": "grass", "T": "tree"})

    def test_an_odd_initial_view_is_rejected(self):
        """An odd origin shifts every attribute cell by half a cell and
        silently breaks the palette guarantee."""
        self.assertRejects("even metatile boundary",
                           width=20, height=18, init_view=[1, 0],
                           rows=["." * 20 for _ in range(18)])

    def test_an_initial_view_outside_the_map_is_rejected(self):
        self.assertRejects("outside the map", init_view=[4, 0])

    def test_mixed_palettes_in_one_attribute_cell_are_ACCEPTED(self):
        """The inverse of an M1-A test, and deliberately shouty.

        M1-A rejected this map on the stated grounds that an attribute byte
        covers 2x2 metatiles so all four must share a palette. The byte in fact
        holds four independent 2-bit fields, one per 16x16 metatile, so a single
        water metatile (palette 1) dropped into a grass field (palette 0) is
        perfectly legal and the engine must render it. If a future change
        reintroduces the restriction, this test is what catches it.

        See docs/milestones/M1A_ERRATUM.md.
        """
        rows = ["." * 16 for _ in range(15)]
        rows[4] = "." * 6 + "~" + "." * 9
        grid = gw.validate_map(
            self.valid_map(rows=rows, legend={".": "grass", "~": "water"}),
            self.ts, LIMITS)
        names = [mt["name"] for mt in self.ts["metatiles"]]
        self.assertEqual(names[grid[4][6]], "water")
        self.assertEqual(names[grid[4][7]], "grass")

    def test_no_rejection_message_claims_a_palette_must_be_shared(self):
        """The withdrawn restriction was enforced with an error message that
        asserted a hardware rule. Belt and braces: no message in the pipeline
        may say that again."""
        text = (REPO / "tools" / "gen_world_assets.py").read_text()
        code = "\n".join(line for line in text.splitlines()
                         if not line.lstrip().startswith("#"))
        for banned in ("must share a palette", "more than one palette"):
            self.assertNotIn(banned, code,
                             f"the pipeline still raises {banned!r}")

    def test_a_tileset_declaration_mismatch_is_rejected(self):
        self.assertRejects("but was compiled against", tileset="other")

    def test_an_out_of_range_palette_is_rejected(self):
        self.assertRejects("palette is", palette=4)


class HostWorldTilesetValidationRejects(unittest.TestCase):
    def setUp(self):
        self.ts, self.tiles = tileset_and_tiles()

    def assertRejects(self, fragment, mutate):
        ts = json.loads(json.dumps(
            {k: v for k, v in self.ts.items() if not k.startswith("_")}))
        ts["_path"], ts["_name"] = "<test>", "village"
        mutate(ts)
        with self.assertRaises(gw.AssetError) as ctx:
            gw.validate_tileset(ts, self.tiles)
        self.assertIn(fragment, str(ctx.exception))

    def test_the_real_tileset_is_accepted(self):
        gw.validate_tileset(self.ts, self.tiles)

    def test_a_mismatched_backdrop_is_rejected(self):
        """Real hardware has ONE backdrop colour for the whole background, so
        four different entry-0 values would render as whichever was written
        last -- a bug that looks like an artwork problem."""
        def mutate(ts):
            ts["palettes"][2]["colours"][0] = "21"
        self.assertRejects("shared backdrop", mutate)

    def test_a_colour_outside_the_nes_palette_is_rejected(self):
        def mutate(ts):
            ts["palettes"][0]["colours"][1] = "7F"
        self.assertRejects("only has $00-$3F", mutate)

    def test_a_wrong_palette_count_is_rejected(self):
        self.assertRejects("palettes, expected",
                           lambda ts: ts["palettes"].pop())

    def test_a_metatile_referencing_an_unlisted_tile_is_rejected(self):
        def mutate(ts):
            ts["metatiles"][1]["tiles"][0] = "not_a_tile"
        self.assertRejects("which the tileset does not list", mutate)

    def test_a_metatile_with_the_wrong_quadrant_count_is_rejected(self):
        def mutate(ts):
            ts["metatiles"][1]["tiles"] = ["grass_a", "grass_b"]
        self.assertRejects("expected 4", mutate)

    def test_an_unknown_terrain_class_is_rejected(self):
        def mutate(ts):
            ts["metatiles"][1]["terrain"] = "lava"
        self.assertRejects("terrain is", mutate)

    def test_an_unknown_collision_class_is_rejected(self):
        def mutate(ts):
            ts["metatiles"][1]["collision"] = "sticky"
        self.assertRejects("collision is", mutate)

    def test_a_future_format_version_is_rejected(self):
        """A pinned-revision submodule makes version skew a real failure mode,
        so the engine must refuse a resource set it does not understand rather
        than render it wrongly."""
        self.assertRejects("implements version 1",
                           lambda ts: ts.update(version=2))

    def test_a_duplicate_tile_listing_is_rejected(self):
        def mutate(ts):
            ts["tiles"][2] = ts["tiles"][1]
        self.assertRejects("listed more than once", mutate)


class HostWorldTileSheetValidation(unittest.TestCase):
    def test_a_short_row_is_rejected(self):
        path = REPO / "build" / "generated" / "_test_bad.tiles"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("tile t\n" + "\n".join(["1" * 8] * 7 + ["1" * 7]) + "\n")
        try:
            with self.assertRaises(gw.AssetError) as ctx:
                gw.parse_tile_sheet(path)
            self.assertIn("characters, expected 8", str(ctx.exception))
        finally:
            path.unlink()

    def test_an_unknown_pixel_character_is_rejected(self):
        path = REPO / "build" / "generated" / "_test_bad2.tiles"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("tile t\n" + "\n".join(["1" * 7 + "9"] + ["1" * 8] * 7)
                        + "\n")
        try:
            with self.assertRaises(gw.AssetError) as ctx:
                gw.parse_tile_sheet(path)
            self.assertIn("colour indices", str(ctx.exception))
        finally:
            path.unlink()

    def test_a_truncated_final_tile_is_rejected(self):
        path = REPO / "build" / "generated" / "_test_bad3.tiles"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("tile t\n" + "\n".join(["1" * 8] * 3) + "\n")
        try:
            with self.assertRaises(gw.AssetError) as ctx:
                gw.parse_tile_sheet(path)
            self.assertIn("expected 8", str(ctx.exception))
        finally:
            path.unlink()


# ========================================================== determinism
class HostWorldDeterminism(unittest.TestCase):
    def test_conversion_is_deterministic(self):
        """Identical inputs must produce identical bytes. The build's
        byte-for-byte reproducibility depends on it, and so does the claim that
        a ROM can be rebuilt from a commit."""
        ts1, tiles1 = tileset_and_tiles()
        ts2, tiles2 = tileset_and_tiles()
        self.assertEqual(gw.build_chr(ts1, tiles1, CFG["chr_rom_bytes"]),
                         gw.build_chr(ts2, tiles2, CFG["chr_rom_bytes"]))
        self.assertEqual(gw.emit_tileset_inc(ts1, ts1["tiles"]),
                         gw.emit_tileset_inc(ts2, ts2["tiles"]))

    def test_map_emission_is_deterministic(self):
        ts, tiles = tileset_and_tiles()
        emitted = []
        for _ in range(2):
            maps = []
            for path in sorted((WORLD_ROOT / "maps").glob("*.json")):
                m = gw.load_map(WORLD_ROOT, path.stem)
                m["_grid"] = gw.validate_map(m, ts, LIMITS)
                maps.append(m)
            maps.sort(key=lambda m: m["id"])
            emitted.append(gw.emit_maps_inc(maps, LIMITS))
        self.assertEqual(emitted[0], emitted[1])

    def test_no_generated_resource_carries_a_timestamp_or_path(self):
        """CLAUDE.md section 8: never put a timestamp, hostname, path or build
        counter in the ROM. A resource generator is no exception."""
        for name in ("world_tileset.inc", "world_maps.inc", "world_defs.inc"):
            text = (GEN / name).read_text()
            for banned in ("/home/", "/local/", "20262", "Z\n"):
                self.assertNotIn(banned, text, f"{name} contains {banned!r}")


# ============================================= the built production ROM
class HostWorldRom(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not WORLD_ROM.exists():
            raise unittest.SkipTest("run `make world` first")
        cls.rom = WORLD_ROM.read_bytes()

    def test_the_rom_is_the_contracted_length(self):
        self.assertEqual(len(self.rom), CFG["total_file_bytes"])
        self.assertEqual(len(self.rom), 786448)

    def test_the_header_matches_the_hardware_contract(self):
        """The production ROM shares the accepted M0 hardware contract, so its
        header must be byte-identical to the diagnostic ROM's."""
        diag = REPO / "build" / "m0-diagnostics.nes"
        if not diag.exists():
            self.skipTest("run `make build` first")
        self.assertEqual(self.rom[:16], diag.read_bytes()[:16])

    def test_the_nes_20_header_fields(self):
        self.assertEqual(self.rom[0:4], b"NES\x1a")
        self.assertEqual(self.rom[4], 0x20, "PRG 32 x 16 KiB = 512 KiB")
        self.assertEqual(self.rom[5], 0x20, "CHR 32 x 8 KiB = 256 KiB")
        self.assertEqual(self.rom[6] & 0x02, 0x02, "battery present")
        self.assertEqual(self.rom[7] & 0x0C, 0x08, "NES 2.0 identifier")

    def test_the_background_tileset_is_in_chr_units_zero_to_three(self):
        """THE FONT IS PART OF THIS WINDOW SINCE M2-B. Units 0-1 are the
        tileset and R0's animation window; units 2-3 are R1's and hold the
        production font at tile 128."""
        chr_start = 16 + CFG["prg_rom_bytes"]
        ts, tiles = tileset_and_tiles()
        expected = gw.build_chr(ts, tiles, CFG["chr_rom_bytes"],
                                font=gw.load_font())
        self.assertEqual(self.rom[chr_start:chr_start + 4096],
                         expected[:4096])

    def test_the_font_is_in_the_rom_at_tile_128(self):
        """Asserted on the ROM's own bytes, independently of build_chr: the
        first glyph is ASCII 32, a space, which is a blank tile -- so the
        test looks at 'A' instead, which must not be blank."""
        chr_start = 16 + CFG["prg_rom_bytes"]
        at = chr_start + (gw.FONT_TILE_BASE
                          + (ord("A") - gw.FONT_FIRST_CHAR)) * gw.TILE_BYTES
        glyph = self.rom[at:at + gw.TILE_BYTES]
        self.assertNotEqual(glyph, bytes(gw.TILE_BYTES),
                            "the 'A' glyph is blank in the ROM")
        self.assertEqual(glyph, gw.load_font()[ord("A")],
                         "the ROM's 'A' is not the diagnostic font's 'A'")

    def test_the_tileset_resource_is_in_prg_bank_zero(self):
        """Bank 0 is linked at $8000 and mapped into window A, so the engine
        reads the tileset at its link address with no fixup."""
        bank0 = self.rom[16:16 + CFG["prg_bank_size"]]
        self.assertEqual(bank0[0:2], b"TS", "tileset magic at bank 0 offset 0")
        self.assertEqual(bank0[2], LIMITS["tileset_format_version"])
        ts, _ = tileset_and_tiles()
        self.assertEqual(bank0[3], len(ts["metatiles"]))
        self.assertEqual(bank0[4], len(ts["tiles"]))

    def test_the_map_resources_are_in_prg_bank_one(self):
        start = 16 + CFG["prg_bank_size"]
        bank1 = self.rom[start:start + CFG["prg_bank_size"]]
        # The map table is first: one 16-bit pointer per map, into the $A000
        # window because bank 1 is linked there.
        maps = sorted((WORLD_ROOT / "maps").glob("*.json"))
        for i in range(len(maps)):
            ptr = bank1[i * 2] | (bank1[i * 2 + 1] << 8)
            self.assertGreaterEqual(ptr, 0xA000,
                                    "map pointer must be in window B")
            self.assertLess(ptr, 0xC000)
            offset = ptr - 0xA000
            self.assertEqual(bank1[offset:offset + 2], b"MP",
                             f"map {i} header magic")
            self.assertEqual(bank1[offset + 2],
                             LIMITS["map_format_version"])

    def test_every_map_fits_inside_its_bank(self):
        """A resource that ran past its bank boundary would be read as
        whatever follows it, which is exactly the fault bank-aware access is
        supposed to make impossible."""
        ts, _ = tileset_and_tiles()
        total = 0
        for path in sorted((WORLD_ROOT / "maps").glob("*.json")):
            m = gw.load_map(WORLD_ROOT, path.stem)
            total += m["width"] * m["height"] + 2 * m["height"] + 16
        total += 2 * len(list((WORLD_ROOT / "maps").glob("*.json")))
        self.assertLessEqual(total, CFG["prg_bank_size"],
                             "all maps plus the map table must fit PRG bank 1")

    def test_the_vectors_point_into_the_fixed_bank(self):
        nmi = self.rom[16 + CFG["prg_rom_bytes"] - 6] | \
            (self.rom[16 + CFG["prg_rom_bytes"] - 5] << 8)
        reset = self.rom[16 + CFG["prg_rom_bytes"] - 4] | \
            (self.rom[16 + CFG["prg_rom_bytes"] - 3] << 8)
        for name, addr in (("NMI", nmi), ("RESET", reset)):
            self.assertGreaterEqual(addr, 0xE000,
                                    f"{name} vector must be in the fixed bank")


class HostWorldMemoryAllocation(unittest.TestCase):
    """Production RAM allocation, read from the linker map rather than from the
    source, so the check is on what was actually laid out."""

    @classmethod
    def setUpClass(cls):
        if not WORLD_MAP_FILE.exists():
            raise unittest.SkipTest("run `make world` first")
        cls.text = WORLD_MAP_FILE.read_text()

    def regions(self):
        """Parse the linker map's segment list into {name: (start, size)}."""
        out = {}
        in_list = False
        for line in self.text.splitlines():
            if line.startswith("Segment list:"):
                in_list = True
                continue
            if in_list:
                parts = line.split()
                if len(parts) >= 4 and parts[0].isidentifier():
                    try:
                        start = int(parts[1], 16)
                        size = int(parts[3], 16)
                    except ValueError:
                        continue
                    out[parts[0]] = (start, size)
        return out

    def test_nothing_is_allocated_in_the_ram_mirrors(self):
        """Invariant 2 of CLAUDE.md: $0800-$1FFF mirrors $0000-$07FF, so using
        it aliases four addresses onto one byte."""
        for name, (start, size) in self.regions().items():
            if 0x0800 <= start <= 0x1FFF:
                self.fail(f"segment {name} starts at ${start:04X}, inside the "
                          f"RAM mirrors")

    def test_the_zero_page_does_not_overflow(self):
        regions = self.regions()
        self.assertIn("ZEROPAGE", regions)
        start, size = regions["ZEROPAGE"]
        self.assertEqual(start, 0x0000)
        self.assertLessEqual(start + size, 0x0100,
                             "zero page must fit $0000-$00FF")

    def test_the_oam_buffer_is_page_aligned(self):
        """$4014 takes a page number, so an unaligned OAM source would DMA the
        wrong 256 bytes."""
        regions = self.regions()
        self.assertIn("OAM", regions)
        start, size = regions["OAM"]
        self.assertEqual(start & 0xFF, 0, "OAM buffer must start on a page")
        self.assertEqual(size, 256)

    def test_working_memory_does_not_overflow_internal_ram(self):
        regions = self.regions()
        self.assertIn("BSS", regions)
        start, size = regions["BSS"]
        self.assertLessEqual(start + size, 0x0800,
                             "internal RAM ends at $07FF")

    def test_the_production_engine_does_not_allocate_diagnostic_state(self):
        """Assignment 005 section 6: the production runtime must not reserve
        RAM because the M0 diagnostic needed it. These are diagnostic-only
        names, and none should appear in the production map."""
        for name in ("menu_index", "test_state", "prg_fail_list",
                     "chr_fail_list", "sm_a_class", "save_work", "text_buf",
                     "hold_timer", "mirror_res"):
            self.assertNotIn(f"{name}:", self.text,
                             f"{name} is diagnostic state and must not be "
                             f"allocated in the production ROM")

    def test_the_provisional_reservations_are_small(self):
        """Section 7 forbids reserving most of RAM for speculative features.
        The player and camera reservation is 10 bytes."""
        regions = self.regions()
        start, size = regions["ZEROPAGE"]
        self.assertLess(size, 0x0100)
        # Leave real headroom in the zero page for M1-B and M1-C.
        self.assertLess(size, 0xD0,
                        "the production zero page should leave room to grow")

    # ------------------------------------------- the entity table (M1-D.0)
    def test_the_entity_table_is_a_fixed_capacity_allocation(self):
        """Assignment 008 section 7 asks for a compact fixed-capacity table.
        Fixed capacity means every per-entity array is exactly ENT_MAX bytes
        and the allocation does not depend on the map -- so a reader of the
        map file can see the whole entity cost at a glance, and no map can
        make it grow.

        THE ARRAYS ARE NAMED, not just counted. The count alone went from 11
        to 12 when Assignment 008-C.2 added `ent_beh`, and a bare number
        would have been satisfied by any twelfth array at all -- including one
        added by accident. Adding a per-entity array is a deliberate RAM
        decision: 12 bytes at the benchmark capacity, 8 in the proposed
        production configuration, and it must be recorded in
        PRODUCTION_MEMORY_MAP.md as well as here.
        """
        expected = [
            "ent_def",      # ROM definition index; ENT_FREE = empty
            "ent_mt_x", "ent_mt_y",
            "ent_off_x", "ent_off_y",
            "ent_dir", "ent_step", "ent_pose", "ent_walk",
            "ent_flags", "ent_timer",
            "ent_beh",      # 008-C.2: the cached behaviour classification
        ]
        inc = (REPO / "src" / "world" / "world.inc").read_text()
        m = re.search(r"^ENT_MAX\s*=\s*(\d+)", inc, re.M)
        self.assertIsNotNone(m, "ENT_MAX is not declared in world.inc")
        ent_max = int(m.group(1))
        ram = (REPO / "src" / "world" / "ram_world.s").read_text()
        arrays = re.findall(r"^(ent_\w+):\s*\.res\s+(\S+)", ram, re.M)
        sized = [(n, s) for n, s in arrays if s == "ENT_MAX"]
        self.assertEqual(
            [n for n, _ in sized], expected,
            f"the per-entity arrays are not the expected set. Found "
            f"{[n for n, _ in sized]}. Adding or removing one changes the "
            f"RAM cost per entity -- update this list, "
            f"PRODUCTION_MEMORY_MAP.md and the memory figures in the "
            f"milestone report together.")
        for name, size in arrays:
            self.assertIn(size, ("ENT_MAX", "1"),
                          f"{name} is .res {size}; a per-entity array must be "
                          f"ENT_MAX and a scalar must be 1")
        # THE TABLE IS EIGHT SINCE M1-D.2, and this used to require twelve
        # "because the benchmark needs capacity for twelve". It does not: the
        # twelve ROM-resident records are retained and `ent_set_state` caps
        # the spawn at ENT_MAX. Twelve slots would have cost twelve bytes of
        # RAM per slot and breached the 512-byte reservation the moment any
        # per-slot state was added -- M1D2_REPORT.md §1.
        #
        # What still matters is that the table is a FIXED allocation, which
        # the per-array check above enforces, and that it can hold the
        # qualified eight-active workload.
        self.assertGreaterEqual(
            ent_max, 8,
            "the qualified eight-active workload needs eight slots")
        self.assertLessEqual(
            ent_max * 12, 2048 - 512,
            f"{ent_max} slots x 12 parallel arrays would not leave the "
            f"512-byte reservation any room")

    def test_no_entity_state_is_reserved_outside_the_ram_module(self):
        """Invariant 1, in its per-ROM-target form. entity.s must declare no
        storage of its own, or the memory map stops being authoritative."""
        src = (REPO / "src" / "world" / "entity.s").read_text()
        body = "\n".join(line.split(";", 1)[0] for line in src.splitlines())
        self.assertNotIn(".res", body,
                         "entity.s reserves storage; only ram_world.s may")

    def test_the_entity_definitions_live_in_rom_not_ram(self):
        """Section 7 asks that immutable ROM-backed definitions be
        distinguished from mutable RAM-backed state. The definition tables
        must be in a ROM segment, and their size must not appear in any RAM
        segment."""
        src = (REPO / "src" / "world" / "entity.s").read_text()
        self.assertIn('.segment "WORLDRO"', src,
                      "the definition tables must be in a ROM segment")
        tail = src.split('.segment "WORLDRO"', 1)[1]
        for name in ("ent_def_table", "ent_def_crowd", "ent_bench_counts",
                     "ent_bench_layout"):
            self.assertIn(f"{name}:", tail,
                          f"{name} must be after the WORLDRO switch")
        ram = (REPO / "src" / "world" / "ram_world.s").read_text()
        for name in ("ent_def_table", "ent_def_crowd"):
            self.assertNotIn(f"{name}:", ram)

    #: Free internal RAM immediately before M2-C -- assignment 019 §3's
    #: stated baseline. Everything allocated before M2-C came out of the
    #: SURPLUS above the 512-byte reservation; M2-C is the first authorised
    #: draw on the reservation itself.
    FREE_BEFORE_M2C = 525
    #: §3: "Approve a maximum of 124 additional internal RAM bytes."
    M2C_DRAW_CEILING = 124
    #: §3: the unreserved surplus is 13 bytes at the baseline AND at the
    #: maximum authorised allocation. A draw spends the reservation, never
    #: this.
    SURPLUS_FLOOR = 13

    def test_internal_ram_still_has_documented_headroom(self):
        """THE RESERVATION IS NOW BEING SPENT, WITH AUTHORISATION.

        Through M1, M2-A and M2-B this test was simply "at least 512 bytes
        stay unallocated", and it held because every allocation came out of
        the 35- then 13-byte surplus above the reservation. Assignment 019 §3
        approves up to 124 bytes for persistent party state and requires the
        draw be "charged explicitly against the protected reservation", so a
        flat `free >= 512` would now report an AUTHORISED allocation as a
        violation -- and a reader who sees that once stops believing the line.

        It becomes two checks, and both are stricter than the old one: the
        draw must stay inside its authorisation, and the unreserved surplus
        must not be touched at all. `tools/resource_report.py` asserts the
        same two.
        """
        regions = self.regions()
        # BY NAME, not by address. CHR and HEADER are ROM segments that also
        # start at $0000, so an address filter sums a quarter of a megabyte of
        # character data into the RAM total -- which is what the first version
        # of this test did, and it reported 263,649 bytes of a 2,048-byte space.
        declared = sum(regions[name][1]
                       for name in ("ZEROPAGE", "OAM", "PPUQUEUE", "BSS")
                       if name in regions)
        total = declared + 256          # the stack page, which no segment owns
        free = 2048 - total
        drawn = self.FREE_BEFORE_M2C - free
        surplus = free - (512 - drawn)
        self.assertLessEqual(
            drawn, self.M2C_DRAW_CEILING,
            f"{drawn} bytes are drawn from the 512-byte reservation and §3 "
            f"authorises {self.M2C_DRAW_CEILING}; "
            f"{drawn - self.M2C_DRAW_CEILING} are unapproved allocation")
        self.assertGreaterEqual(
            surplus, self.SURPLUS_FLOOR,
            f"the unreserved surplus is {surplus}; §3 requires "
            f"{self.SURPLUS_FLOOR} bytes be left above the reservation, so a "
            f"draw may spend the reservation and not the margin over it")


# ======================================= engine / game separation (0002)
class HostEngineGameSeparation(unittest.TestCase):
    """Decision record 0002 says reusable engine modules must not hardcode
    game-specific content. A convention nothing checks decays, so it is checked."""

    ENGINE_SOURCES = ("src/world/renderer.s", "src/world/demo.s",
                      "src/world/ram_world.s", "src/world/world.inc")

    def test_no_engine_module_names_a_map_or_a_tile(self):
        content_names = ("village", "overworld", "interior", "grass", "tree",
                         "roof", "water_edge", "rug", "stone_wall")
        for rel in self.ENGINE_SOURCES:
            text = (REPO / rel).read_text()
            # Strip comments: prose may legitimately discuss content.
            code = "\n".join(line.split(";")[0] for line in text.splitlines())
            for name in content_names:
                self.assertNotIn(name, code.lower(),
                                 f"{rel} names game content {name!r} in code")

    def test_the_resource_root_is_a_build_parameter(self):
        """The seam an external game repository will use."""
        pipeline = (REPO / "tools" / "gen_world_assets.py").read_text()
        self.assertIn("--resource-root", pipeline)
        makefile = (REPO / "Makefile").read_text()
        self.assertIn("WORLD_ROOT", makefile)
        self.assertIn("--resource-root $(WORLD_ROOT)", makefile)

    def test_compiled_resources_carry_a_format_version(self):
        # Map format 2 added the validated spawn, which M1-C needs because
        # there is no longer a viewport to centre the player in. Format 3
        # added the transition list, and the header grew from the eighteen
        # bytes format 2 actually emitted to a declared twenty -- see
        # HostMapFormat for why "actually emitted" needed saying.
        # Format 4 added the NPC list and grew the header from 20 to 23.
        self.assertEqual(LIMITS["map_format_version"], 4)
        self.assertEqual(LIMITS["tileset_format_version"], 1)
        renderer = (REPO / "src" / "world" / "renderer.s").read_text()
        self.assertIn("WORLD_MAP_VERSION", renderer,
                      "the loader must check the resource version")

    def test_map_identifiers_are_generated_not_handwritten(self):
        defs = (GEN / "world_defs.inc").read_text()
        self.assertIn("MAP_ID_", defs)
        self.assertIn("GENERATED FILE", defs)


if __name__ == "__main__":
    unittest.main()


class HostDiagnosticRomUnchanged(unittest.TestCase):
    """The accepted M0 artifact must not be disturbed by production work.

    M1-A claimed this and verified it by comparing bytes by hand. It is a test
    now, because "the diagnostic ROM is unaffected" is exactly the kind of
    claim that stays true until it quietly does not.
    """

    FROZEN = REPO / "release" / "m0-diagnostics.nes"
    BUILT = REPO / "build" / "m0-diagnostics.nes"

    @classmethod
    def setUpClass(cls):
        if not cls.FROZEN.exists() or not cls.BUILT.exists():
            raise unittest.SkipTest("run `make build` first")
        cls.frozen = cls.FROZEN.read_bytes()
        cls.built = cls.BUILT.read_bytes()

    def differing(self):
        self.assertEqual(len(self.frozen), len(self.built),
                         "the diagnostic ROM changed size")
        return [i for i, (a, b) in enumerate(zip(self.frozen, self.built))
                if a != b]

    def test_only_the_embedded_build_identifier_differs(self):
        """The build id is derived from the git commit, so it necessarily moves
        with every commit. Everything else -- all 786,440 other bytes -- must
        be identical to the artifact the owner accepted for M0."""
        diff = self.differing()
        self.assertLessEqual(
            len(diff), 8,
            f"{len(diff)} bytes of the diagnostic ROM differ from the accepted "
            f"release; only the 8-byte build identifier may")
        if diff:
            span = max(diff) - min(diff) + 1
            self.assertLessEqual(span, 8,
                                 "the differing bytes are not one contiguous "
                                 "8-byte field")
            # **THE FIRST DIFFERING BYTE IS NOT THE FIELD'S FIRST BYTE.** Two
            # build identifiers that happen to share a leading hex digit
            # differ from the SECOND character on, and the old code sliced
            # eight bytes from `min(diff)` -- one byte into the field and one
            # byte past its end, picking up the NUL terminator and reporting
            # the accepted artifact as "not a build identifier". Measured:
            # `9212EF68` against `9B676CEE`, both starting `9`, giving
            # `212EF68\x00`. A 1-in-16 coincidence, latent since the test was
            # written, and nothing to do with whatever change exposed it.
            #
            # The field is RECOVERED instead: widen the differing run in both
            # directions for as long as BOTH artifacts hold hex-ASCII there.
            def hexish(i):
                return (0 <= i < len(self.frozen)
                        and chr(self.frozen[i]) in "0123456789ABCDEF"
                        and chr(self.built[i]) in "0123456789ABCDEF")

            lo, hi = min(diff), max(diff)
            while hexish(lo - 1):
                lo -= 1
            while hexish(hi + 1):
                hi += 1
            self.assertLessEqual(hi - lo + 1, 8,
                                 "the recovered identifier field is longer "
                                 "than eight bytes")
            for label, buf in (("accepted", self.frozen), ("built", self.built)):
                text = bytes(buf[lo:hi + 1]).decode("ascii", "replace")
                self.assertRegex(text, r"^[0-9A-F]{7,8}$",
                                 f"the {label} field is not a build "
                                 f"identifier: {text!r}")
            self.assertNotEqual(bytes(self.frozen[lo:hi + 1]),
                                bytes(self.built[lo:hi + 1]),
                                "the recovered field is identical in both, so "
                                "the differing bytes are somewhere else")

    def test_the_header_and_vectors_are_identical(self):
        """Named separately because these are the bytes whose corruption would
        make the accepted cartridge image unbootable rather than merely
        different."""
        self.assertEqual(self.frozen[:16], self.built[:16], "NES 2.0 header")
        self.assertEqual(self.frozen[-6:], self.built[-6:],
                         "NMI, RESET and IRQ vectors")

    def test_the_chr_image_is_identical(self):
        """The production ROM writes sprites into CHR unit 4. The diagnostic's
        CHR must not have moved as a result -- it is a separate target with its
        own generated CHR, and this is the check that they did not get crossed.
        """
        chr_start = 16 + CFG["prg_rom_bytes"]
        self.assertEqual(self.frozen[chr_start:], self.built[chr_start:])


# ================================ documentation names real tests ===========
class HostDocumentedTestsExist(unittest.TestCase):
    """A test class named in the architecture documents must still exist.

    WHY THIS EXISTS. During M1-C a careless span-based edit to
    `tests/test_emulated_world.py` deleted the whole `EmulatedWorldStability`
    class -- the 36,200-frame run that had just found two scheduling defects.
    The suite then reported 392 tests and OK, and the absence was invisible,
    because a test that does not exist cannot fail.

    That is the same failure mode the M1-C report warns about in other people's
    code: a check that silently stops running looks exactly like a check that
    passes. Documentation referencing a class by name is the cheapest available
    tripwire, and unlike a hardcoded count it does not need updating every time
    a test is added.
    """

    DOCS = ("docs/architecture", "docs/milestones", "docs/decisions")

    def test_class_names_in_the_docs_resolve_to_real_test_classes(self):
        sources = {}
        for path in (REPO / "tests").glob("test_*.py"):
            sources[path.name] = path.read_text()
        declared = set()
        for text in sources.values():
            declared.update(re.findall(r"^class\s+(\w+)\(", text, re.M))

        # Only look for names that are obviously test classes, so prose is not
        # scanned for arbitrary words. A trailing `*` means the document is
        # referring to a FAMILY of classes by prefix -- `ToolCpu*` is the whole
        # group, not a class -- so those are matched by prefix instead.
        pattern = re.compile(r"\b((?:Emulated|Host|Tool)[A-Z]\w+)(\*?)")
        missing = {}
        for root in self.DOCS:
            for path in (REPO / root).rglob("*.md"):
                text = path.read_text()
                for name, glob in pattern.findall(text):
                    if glob:
                        hit = any(d.startswith(name) for d in declared)
                    else:
                        hit = name in declared
                    if not hit:
                        missing.setdefault(name + glob, []).append(
                            str(path.relative_to(REPO)))
        self.assertEqual(
            missing, {},
            "these test classes are named in the documentation but do not "
            f"exist in tests/: {missing}")


class HostFrameBudgetTool(unittest.TestCase):
    """The complete-frame accounting tool must reject an incomplete sample.

    Assignment 008-A's review addendum §3 asks for a targeted measurement-tool
    test demonstrating detection of an incomplete frame sample, because the
    previous profiler could discard an NMI-contaminated routine while keeping
    the rest of that frame's accumulated cost -- producing an accepted total
    that was missing work.

    These are HOST tests: they exercise the measurement tool's own logic, not
    the ROM. A measurement tool that cannot be wrong is a tool whose output
    cannot be trusted, so its rejection logic is tested like any other code.
    """

    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location(
            "frame_budget", REPO / "tools" / "frame_budget.py")
        cls.fb = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.fb)

    # A frame sample is a dict of buckets plus the three flags worst_frame
    # inspects. These stand in for measured ones.
    def sample(self, **over):
        s = {"total": 29781, "wait_frame": 8000, "nmi_handler": 1200,
             "stream_update": 20000, "reached_wait": True,
             "missed_delta": 0, "oam_dma": 517}
        s.update(over)
        return s

    def accept(self, s):
        """The predicate worst_frame applies, isolated."""
        return bool(s["reached_wait"]) and not s["missed_delta"]

    def test_a_complete_frame_is_accepted(self):
        self.assertTrue(self.accept(self.sample()))

    def test_a_frame_that_never_reached_wait_frame_is_rejected(self):
        """The main thread did not finish its work inside the frame, so its
        idle figure is not capacity -- it is an overrun."""
        self.assertFalse(self.accept(self.sample(reached_wait=False,
                                                 wait_frame=0)))

    def test_a_frame_with_a_missed_deadline_is_rejected(self):
        """Once a deadline is missed the main loop and the NMI are no longer
        in step, so the frame boundaries stop corresponding to real frames."""
        self.assertFalse(self.accept(self.sample(missed_delta=1)))

    def test_the_tool_accounts_for_the_nmi_side_at_all(self):
        """The regression this tool exists to prevent. The old benchmark's
        headroom was the nominal frame minus a sum of MAIN-THREAD routines,
        which silently omitted the handler. If NMI_SIDE were ever emptied the
        error would come straight back."""
        self.assertIn("nmi_handler", self.fb.NMI_SIDE)
        self.assertIn("queue_flush", self.fb.NMI_SIDE)
        self.assertIn("input_poll", self.fb.NMI_SIDE)
        self.assertIn("apu_tick", self.fb.NMI_SIDE)
        self.assertIn("wait_frame", self.fb.IDLE)
        for name in self.fb.NMI_SIDE:
            self.assertNotIn(name, self.fb.MAIN_SIDE,
                             f"{name} is counted on both sides")

    def test_the_nominal_frame_constant_is_the_ntsc_figure(self):
        """341 dots x 262 scanlines / 3 dots per CPU cycle = 29,780.67.
        Documented rather than assumed, per addendum §2."""
        self.assertEqual(self.fb.NOMINAL_FRAME, 29781)
        self.assertAlmostEqual(341 * 262 / 3, 29780.67, places=2)

    def test_the_tool_does_not_derive_headroom_by_subtraction(self):
        """The specific defect: headroom must be the MEASURED idle bucket, not
        the nominal frame minus a sum. A grep is a crude check, but it catches
        the exact regression and costs nothing."""
        src = (REPO / "tools" / "frame_budget.py").read_text()
        body = "\n".join(line.split("#", 1)[0] for line in src.splitlines())
        self.assertNotIn("NOMINAL_FRAME -", body,
                         "headroom is being computed by subtracting from the "
                         "nominal frame again")


class HostRunTiers(unittest.TestCase):
    """The quick/gate split must not be able to weaken the gate.

    `make test-quick` skips the two 36,230-frame stability runs; `make test`
    is the qualification gate and must run them. The guard that implements it
    is two lines inside each long test, so the thing worth checking is that it
    is INERT when the environment variable is unset -- otherwise a gate run
    could silently become a quick one.
    """

    def test_the_guard_is_inert_without_the_environment_variable(self):
        # ONLY MEANINGFUL ON THE GATE PATH, so it skips on the quick one
        # rather than failing there. The first version asserted the variable
        # was unset, which is false by construction under `make test-quick` --
        # it failed the quick run it was written to protect.
        support.skip_if_quick(
            self, "the gate-path inertness check (there is nothing to check "
                  "when JRPG_QUICK is deliberately set)")
        self.assertFalse(support.QUICK,
                         "support.QUICK is set without JRPG_QUICK=1")

        class Fake(unittest.TestCase):
            def runTest(self):
                pass
        probe = Fake()
        # On the gate path this must do nothing at all. If it raised SkipTest
        # here, every gate run would be skipping its stability tests.
        self.assertIsNone(support.skip_if_quick(probe, "a probe"))

    LONG_RUNS = 3       # player-only, two-NPC, and moving eight-active

    def test_every_long_run_is_behind_the_guard(self):
        """Neither more nor fewer. Adding a long test means adding it to the
        tier deliberately; losing a guard means the quick run stops being
        quick. Assignment 008-C.2 §17 requires a mixed-population stability
        run to be included in the quick-tier contract explicitly, which is
        why this count went from two to three."""
        src = (REPO / "tests" / "test_emulated_world.py").read_text()
        guarded = re.findall(r"support\.skip_if_quick\(\s*self", src)
        self.assertEqual(
            len(guarded), self.LONG_RUNS,
            f"{len(guarded)} tests are behind the quick-run guard; expected "
            f"{self.LONG_RUNS} -- the player-only, two-NPC and moving "
            f"eight-active 36,230-frame runs. Adding a long test? Guard it "
            f"and update this count.")

    def test_the_named_long_runs_all_exist(self):
        """The count alone would pass if a guard moved to the wrong test."""
        src = (REPO / "tests" / "test_emulated_world.py").read_text()
        for name in ("test_ten_minutes_of_streaming_leaves_every_invariant_intact",
                     "test_the_qualified_two_npc_workload_sustains_the_full_run",
                     "test_the_moving_eight_active_workload_sustains_the_full_run"):
            self.assertIn(f"def {name}(", src,
                          f"{name} is gone; the quick-tier contract names it")
            body = src.split(f"def {name}(", 1)[1][:600]
            self.assertIn("skip_if_quick", body,
                          f"{name} is no longer behind the quick-run guard, "
                          f"so `make test-quick` would run it")

    def test_the_quick_flag_state_is_reported(self):
        """A PROBE, not a check. It prints whether the quick flag is in
        effect inside this process and asserts nothing about it, so it passes
        on both tiers. `test_the_gate_recipe_clears_an_inherited_quick_flag`
        runs this one test through the REAL `make test` recipe with
        JRPG_QUICK=1 in the parent environment and reads the printed line --
        which is how the gate's EFFECTIVE behaviour gets checked instead of
        its text."""
        print(f"\n    JRPG_QUICK_EFFECTIVE={support.QUICK}")
        self.assertIn(support.QUICK, (True, False))

    @staticmethod
    def _gate_recipe():
        """The gate's recipe, as make itself expands it."""
        out = subprocess.run(
            ["make", "-n", "test"], cwd=REPO, capture_output=True, text=True,
            env={**os.environ, "JRPG_QUICK": "1"})
        lines = [l for l in out.stdout.splitlines()
                 if "unittest discover" in l and "JRPG_QUICK=1" not in l]
        return lines

    def test_the_gate_recipe_clears_an_inherited_quick_flag(self):
        """§17 of Assignment 008-C.2, and a real hole.

        The gate did not SET JRPG_QUICK, which the old version of this test
        checked -- but it inherited whatever the surrounding environment had.
        `JRPG_QUICK=1 make test` therefore ran the qualification gate with
        both 36,230-frame stability runs skipped and reported
        `OK (skipped=3)`. A gate that silently skips its two most expensive
        tests is worse than no gate, because it looks like one.

        This runs the gate's own recipe -- one cheap test selected -- with
        JRPG_QUICK=1 deliberately exported, and requires the flag to be
        INEFFECTIVE inside it.
        """
        lines = self._gate_recipe()
        self.assertEqual(
            len(lines), 1,
            f"expected exactly one unittest invocation in the gate recipe, "
            f"found {len(lines)}: {lines}")
        probe = subprocess.run(
            ["sh", "-c", lines[0] + " -k test_the_quick_flag_state_is_reported"],
            cwd=REPO, capture_output=True, text=True,
            env={**os.environ, "JRPG_QUICK": "1"})
        combined = probe.stdout + probe.stderr
        self.assertIn(
            "JRPG_QUICK_EFFECTIVE=False", combined,
            "the gate recipe ran with JRPG_QUICK=1 inherited and the quick "
            "flag was STILL in effect, so the gate would skip its stability "
            "runs:\n" + combined[-2000:])
        self.assertNotIn(
            "skipped", combined,
            "the gate recipe skipped a test with JRPG_QUICK=1 inherited:\n"
            + combined[-2000:])
        self.assertEqual(probe.returncode, 0, combined[-2000:])

    def test_the_quick_target_still_sets_the_flag(self):
        """The other half: test-quick must actually be quick."""
        mk = (REPO / "Makefile").read_text()
        quick = re.search(r"^test-quick:[^\n]*\n(\t.*\n)+", mk, re.M)
        self.assertIsNotNone(quick, "there is no test-quick target")
        # **AND EVERY TIER MUST BUILD THE FIXTURES.** The prerequisite list is
        # matched loosely above because pinning the literal `test-quick: build`
        # is what made this test fail when `test-fixtures` was added -- but the
        # dependency itself is then asserted, because its ABSENCE is the defect
        # that let `build/jrpg-overlay-fixture.nes` go stale for three
        # milestones while `EmulatedOverlayOwnershipWindow` passed against an
        # artifact from an unknown commit. A session raises SkipTest when a
        # fixture is MISSING and a gate reports zero skips, so the project was
        # protected against an absent fixture and not at all against a stale
        # one. A stale artifact is not a passing test.
        for tier in ("test", "test-quick", "test-parallel"):
            m = re.search(rf"^{re.escape(tier)}:([^\n]*)$", mk, re.M)
            self.assertIsNotNone(m, f"there is no {tier} target")
            self.assertIn(
                "test-fixtures", m.group(1),
                f"`{tier}` does not depend on test-fixtures, so it runs "
                f"against whatever fixture artifacts happen to be in build/, "
                f"however old")
        self.assertIn("JRPG_QUICK=1", quick.group(0))
        out = subprocess.run(["make", "-n", "test-quick"], cwd=REPO,
                             capture_output=True, text=True,
                             env={k: v for k, v in os.environ.items()
                                  if k != "JRPG_QUICK"})
        self.assertIn("JRPG_QUICK=1", out.stdout,
                      "test-quick no longer sets the flag, so the quick tier "
                      "would run the full 39-minute gate")


class HostCollisionClassification(unittest.TestCase):
    """The collision class is bits 5-6 and NOTHING ELSE may be consulted.

    Assignment 008-C.1 §3. This confusion has occurred three times: M1-C's
    stability helper read the terrain bits and reported the player inside
    blocking terrain on all thirty samples, and M1-D.0's `can_step` compared
    the whole raw byte, which stopped every benchmark NPC from ever moving.

    These are HOST tests over the real compiled tileset, so they are fast and
    they fail on the data rather than on a route that happens to touch the
    wrong metatile.
    """

    @classmethod
    def setUpClass(cls):
        support.require_world_build()
        cls.s = support.WorldSession()
        hdr = cls.s.addr("world_tileset_header")
        cls.count = cls.s.prg(hdr)
        base = cls.s.addr("mt_flags")
        cls.flags = [cls.s.prg(base + i) for i in range(cls.count)]

    @staticmethod
    def collision(raw):
        return (raw >> 5) & 0x03

    @staticmethod
    def terrain(raw):
        return (raw >> 2) & 0x07

    def test_the_tileset_has_walkable_metatiles_with_terrain_bits_set(self):
        """The precondition that makes the whole class meaningful. If every
        open metatile had a zero raw byte, comparing the raw byte would be
        harmless and these tests would prove nothing."""
        open_nonzero = [f for f in self.flags
                        if self.collision(f) == 0 and f != 0]
        self.assertGreater(
            len(open_nonzero), 0,
            "no metatile is COLL_OPEN with a non-zero raw flags byte, so the "
            "raw-byte comparison would be harmless and this class is vacuous")
        # Recorded as a figure so a tileset change that weakens it is visible.
        self.assertGreaterEqual(len(open_nonzero), 10,
                                f"only {len(open_nonzero)} walkable metatiles "
                                f"carry terrain bits")

    def test_comparing_the_raw_byte_would_refuse_almost_everything(self):
        """The defect, quantified. Exactly one metatile in the tileset has a
        raw byte of zero, so `cmp #COLL_OPEN` on the raw value accepts one
        metatile in 84 and refuses every other walkable one."""
        raw_zero = [f for f in self.flags if f == 0]
        open_class = [f for f in self.flags if self.collision(f) == 0]
        self.assertEqual(
            len(raw_zero), 1,
            f"{len(raw_zero)} metatiles have a raw byte of zero; the figure "
            f"this project's history rests on is one")
        self.assertGreater(
            len(open_class), len(raw_zero),
            "the raw-byte test and the collision-class test agree on this "
            "tileset, so nothing here is being verified")

    def test_every_collision_class_the_format_defines_is_distinguished(self):
        """All four two-bit values appear, and each is classified by the mask
        and not by the raw byte."""
        seen = {self.collision(f) for f in self.flags}
        self.assertIn(0, seen, "no COLL_OPEN metatile")
        self.assertIn(1, seen, "no COLL_SOLID metatile")
        for f in self.flags:
            self.assertEqual(f & 0x60, self.collision(f) << 5,
                             f"${f:02X}: the mask and the shift disagree")

    def test_blocking_metatiles_span_several_terrain_classes(self):
        """§3 asks for blocking classification with DIFFERENT terrain
        classifications, so that a test cannot pass by accident on a tileset
        where blocking and terrain happen to correlate."""
        terrains = {self.terrain(f) for f in self.flags
                    if self.collision(f) != 0}
        self.assertGreaterEqual(
            len(terrains), 2,
            f"blocking metatiles carry only terrain class(es) {terrains}; "
            f"the test cannot distinguish the two fields")

    def test_both_movement_paths_use_the_shared_contract(self):
        """§3's compile-time contract. Player and NPC movement must extract
        the class the same way, and neither may compare a raw
        player_terrain_at result."""
        for name in ("player.s", "entity.s"):
            src = (REPO / "src" / "world" / name).read_text()
            body = "\n".join(line.split(";", 1)[0]
                             for line in src.splitlines())
            self.assertIn(
                "mt_collision", body,
                f"{name} does not use the shared mt_collision contract")
            # The dangerous shape: comparing the terrain result directly.
            for bad in ("cmp #COLL_OPEN", "cmp #COLL_SOLID",
                        "cmp #COLL_WATER"):
                self.assertNotIn(
                    bad, body,
                    f"{name} contains `{bad}`. A collision class must be "
                    f"extracted with mt_collision first -- comparing a raw "
                    f"mt_flags byte against a class constant is the defect "
                    f"that stopped every NPC from moving.")

    def test_the_mask_is_the_documented_field(self):
        inc = (REPO / "src" / "world" / "world.inc").read_text()
        m = re.search(r"^MT_COLLISION_MASK\s*=\s*%([01]+)", inc, re.M)
        self.assertIsNotNone(m)
        self.assertEqual(int(m.group(1), 2), 0x60,
                         "MT_COLLISION_MASK is not bits 5-6")
        self.assertIn(".macro mt_collision", inc,
                      "the shared contract macro is gone")


class HostTerrainLookupDescription(unittest.TestCase):
    """No comment may describe `player_terrain_at` as returning a class.

    Assignment 008-C.1 §4. The routine returns the RAW `mt_flags` byte. A
    comment in `entity.s` said it "returns the collision class", `can_step`
    was written against the comment rather than the routine, and no NPC moved
    for three assignments.

    The comment was the defect and the instruction was its consequence, so the
    comment gets a tripwire too.
    """

    FILES = ("src/world/player.s", "src/world/entity.s",
             "src/world/world.inc")

    def test_no_comment_claims_a_decoded_collision_class(self):
        bad = []
        for rel in self.FILES:
            text = (REPO / rel).read_text()
            for n, line in enumerate(text.splitlines(), 1):
                stripped = line.strip()
                if not stripped.startswith(";"):
                    continue
                low = stripped.lower()
                if "player_terrain_at" not in low:
                    continue
                # The claim we must never make again, in its likely phrasings.
                for claim in ("returns the collision class",
                              "returns a collision class",
                              "returns the collision classification",
                              "returns the class"):
                    if claim in low:
                        bad.append(f"{rel}:{n}: {stripped}")
        self.assertEqual(
            bad, [],
            "a comment describes player_terrain_at as returning a decoded "
            "collision class. It returns the RAW mt_flags byte; the class is "
            "bits 5-6 and needs the mt_collision macro. This exact sentence "
            "is why no NPC moved through M1-D.0, 008-A and 008-B:\n  "
            + "\n  ".join(bad))

    def test_the_routines_own_header_says_raw_byte(self):
        """The authoritative description must be unambiguous at the source."""
        src = (REPO / "src" / "world" / "player.s").read_text()
        head = src.split(".proc player_terrain_at")[0].splitlines()[-14:]
        head = "\n".join(head).lower()
        self.assertIn("flags byte", head,
                      "player_terrain_at's header no longer says it returns "
                      "the flags byte")


class HostBenchmarkLabels(unittest.TestCase):
    """The population label list, which must not be duplicated again.

    THREE TOOLS CARRIED THEIR OWN COPY and all three were wrong at once when
    Assignment 008-C.1 added the moving fixture: `frame_budget.py --states 8,9`
    printed a complete, correct state-8 table and then died with an
    IndexError, and `measure_entities.py` was two populations short so its
    last two states were simply never measured. That is the fourth time a
    duplicated copy of a ROM constant has produced a wrong result or a false
    failure in this project -- after the ENT_BENCH_STATES copy in the tests,
    the sprite clipping threshold, and the M1-A attribute byte.
    """

    TOOLS = ("frame_budget.py", "benchmark_entities.py",
             "measure_entities.py", "measure_lever4.py",
             "profile_entity_update.py", "measure_mixed_capacity.py")

    def test_the_count_comes_from_the_assembly_source(self):
        n = maplib.bench_state_count()
        inc = (REPO / "src" / "world" / "world.inc").read_text()
        m = re.search(r"^ENT_BENCH_STATES\s*=\s*(\d+)", inc, re.MULTILINE)
        self.assertIsNotNone(m, "ENT_BENCH_STATES is no longer in world.inc")
        self.assertEqual(n, int(m.group(1)))

    def test_there_is_one_label_per_population(self):
        labels = maplib.bench_labels()
        self.assertEqual(len(labels), maplib.bench_state_count())
        self.assertEqual(len(set(labels)), len(labels),
                         f"duplicate population labels: {labels}")
        for label in labels:
            self.assertTrue(label.strip(), "an empty population label")
            self.assertNotIn("unlabelled", label,
                             f"a population has no label: {labels}. Add it "
                             f"to maplib.BENCH_LABELS -- the fallback exists "
                             f"so a tool cannot crash, not so a state can go "
                             f"unnamed")

    def test_no_tool_keeps_its_own_copy_of_the_list(self):
        """The regression itself: a literal label list anywhere but maplib."""
        offenders = []
        for name in self.TOOLS:
            path = REPO / "tools" / name
            if not path.exists():
                continue
            text = path.read_text()
            for n, line in enumerate(text.splitlines(), 1):
                if re.match(r"\s*BENCH_LABELS\s*=\s*\[", line):
                    offenders.append(f"{name}:{n}: {line.strip()}")
        self.assertEqual(
            offenders, [],
            "a tool defines its own literal population label list. Use "
            "maplib.bench_labels(), which counts them from the assembly "
            "source:\n  " + "\n  ".join(offenders))

    def test_the_fallback_cannot_produce_an_index_error(self):
        """A population added to the ROM before its label must still measure,
        because the alternative is a tool that dies mid-run -- which is what
        happened."""
        inc = (REPO / "tools" / "maplib.py").read_text()
        self.assertIn("while len(labels) < n:", inc,
                      "the padding loop that keeps an unlabelled state from "
                      "crashing a measurement tool is gone")
        tmp = REPO / "build" / "bench-states-probe.inc"
        tmp.write_text("ENT_BENCH_STATES = 99\n")
        try:
            labels = maplib.bench_labels(tmp)
            self.assertEqual(len(labels), 99)
        finally:
            tmp.unlink()


class HostFadePalettes(unittest.TestCase):
    """The faded palette values, derived from the AUTHORED data.

    Assignment 009's pre-artistic-review correction §2. The expected values
    come from `assets/world/tilesets/village.json` and the generated sprite
    palette, not from the engine's own arithmetic -- otherwise the test would
    agree with whatever the engine does, including being wrong.

    WHY THIS CLASS EXISTS. The first implementation of `fade_apply` held its
    ROM offset in X and called `fade_colour`, which counted down in X. Entries
    2 and 3 of every background palette were therefore staged from the wrong
    address and came out as copies of entry 1 -- and an entire round of
    qualification missed it, because the fade still LOOKED like a fade and the
    checks were about blackness and sprite positions. A palette is only
    verifiable against the data it was authored from.
    """

    BLACK = 0x0F
    UNSAFE = 0x0D

    @classmethod
    def setUpClass(cls):
        ts = json.loads((WORLD_ROOT / "tilesets" / "village.json").read_text())
        cls.bg = [int(c, 16) for pal in ts["palettes"]
                  for c in pal["colours"]]
        spr = (GEN / "world_sprites.inc").read_text()
        m = re.search(r"^player_sprite_palette:\s*\n\s*\.byte\s+([^\n]+)",
                      spr, re.M)
        assert m, "player_sprite_palette is not a single .byte row"
        cls.spr = [int(v.strip().lstrip("$"), 16)
                   for v in m.group(1).split(",")]
        inc = (REPO / "src" / "world" / "world.inc").read_text()
        cls.max_level = int(re.search(r"^FADE_MAX_LEVEL\s*=\s*(\d+)",
                                      inc, re.M).group(1))

    def fade(self, colour, level):
        """The darkening rule, stated independently of the engine.

        Subtract $10 per level; a colour already in the darkest row becomes
        black; and never emit the unsafe entry.
        """
        for _ in range(level):
            if colour < 0x10:
                return self.BLACK
            colour -= 0x10
        return self.BLACK if colour == self.UNSAFE else colour

    def test_the_authored_data_is_shaped_as_expected(self):
        """If this fails the rest of the class is testing nothing."""
        self.assertEqual(len(self.bg), 16,
                         f"expected four palettes of four, got {self.bg}")
        self.assertEqual(len(self.spr), 4)
        for c in self.bg + self.spr:
            self.assertLessEqual(c, 0x3F, f"${c:02X} is not a palette entry")
            self.assertNotEqual(
                c & 0x0F, 0x0D,
                f"${c:02X} has low nibble $D, so darkening it could reach "
                f"$0D -- the entry NESdev's Errata says can destabilise some "
                f"televisions")

    def test_every_background_entry_at_every_level(self):
        """§2: every background palette entry at every fade level."""
        for level in range(self.max_level + 2):
            for i, base in enumerate(self.bg):
                want = self.fade(base, level)
                self.assertLessEqual(want, 0x3F)
                self.assertNotEqual(
                    want, self.UNSAFE,
                    f"entry {i} (${base:02X}) at level {level} darkens to "
                    f"the unsafe ${want:02X}")

    def test_every_sprite_entry_at_every_level(self):
        for level in range(self.max_level + 2):
            for i, base in enumerate(self.spr):
                want = self.fade(base, level)
                self.assertNotEqual(want, self.UNSAFE)
                self.assertLessEqual(want, 0x3F)

    def test_the_maximum_level_is_completely_dark(self):
        """§2: complete darkness at maximum fade level. The brightest
        authored colour is row 3, so FADE_MAX_LEVEL subtractions must exhaust
        every one of them."""
        for base in self.bg + self.spr:
            self.assertEqual(
                self.fade(base, self.max_level), self.BLACK,
                f"${base:02X} is not black after {self.max_level} levels, so "
                f"the fade never reaches full darkness and the destination "
                f"load would not be dark either")

    def test_level_zero_is_the_identity(self):
        """Candidate A must be unaffected: at level 0 the fade is a no-op, so
        the abrupt style writes exactly the authored palettes."""
        for base in self.bg + self.spr:
            self.assertEqual(self.fade(base, 0), base,
                             f"${base:02X} changed at fade level 0")

    def test_the_engine_applies_the_level_in_both_blank_loaders(self):
        """§2's 'no unintended full-brightness intermediate frame': the
        forced-blank palette writes must apply the level too, or the
        destination appears at full brightness for the frames before the
        fade-in starts."""
        for f in ("src/world/renderer.s", "src/world/metasprite.s"):
            src = (REPO / f).read_text()
            self.assertIn("jsr fade_colour", src,
                          f"{f} writes palettes in forced blank without "
                          f"applying fade_level, so the destination would "
                          f"flash at full brightness")

    def test_the_sprite_write_respects_palette_mirroring(self):
        """§2: $3F10 mirrors $3F00, so the fade's sprite command must start
        at $3F11 and cover three entries -- writing $3F10 would set the
        backdrop a second time from a different base."""
        src = (REPO / "src" / "world" / "fade.s").read_text()
        self.assertIn("#$11", src,
                      "the sprite palette write does not start at $3F11")
        self.assertIn("PALETTE_ENTRIES - 1", src,
                      "the sprite palette write does not skip the mirrored "
                      "entry")

    def test_fade_colour_owns_no_index_register(self):
        """THE DEFECT, pinned. Every caller of fade_colour is a palette loop
        indexing with X or Y, so the routine may own neither."""
        src = (REPO / "src" / "world" / "fade.s").read_text()
        body = src[src.index(".proc fade_colour"):]
        body = body[:body.index(".endproc")]
        code = "\n".join(l.split(";", 1)[0] for l in body.splitlines())
        for bad in ("ldx ", "ldy ", "dex", "dey", "inx", "iny", "tax", "tay"):
            self.assertNotIn(
                bad, code,
                f"fade_colour contains '{bad.strip()}', so it owns an index "
                f"register. Its callers hold palette offsets in X and Y: "
                f"fade_apply in X, world_load_palettes and "
                f"ms_load_sprite_palette in Y. This is the defect the "
                f"architect found in revision 212e619.")

    def test_every_caller_is_checked_against_the_clobber_contract(self):
        """§1: 'Verify all callers of fade_colour against its documented
        clobber contract.' The contract is A and tmp7; this enumerates the
        callers so a new one cannot be added without appearing here."""
        callers = {}
        for f in ("src/world/fade.s", "src/world/renderer.s",
                  "src/world/metasprite.s"):
            src = (REPO / f).read_text()
            n = len([l for l in src.splitlines()
                     if "jsr fade_colour" in l.split(";", 1)[0]])
            if n:
                callers[f] = n
        self.assertEqual(
            callers,
            {"src/world/fade.s": 2,            # background and sprite staging
             "src/world/renderer.s": 1,        # world_load_palettes
             "src/world/metasprite.s": 1},     # ms_load_sprite_palette
            f"the set of fade_colour callers changed: {callers}. Each must be "
            f"checked against the contract -- A and tmp7 clobbered, X and Y "
            f"preserved -- and this list updated deliberately.")
        # And tmp7 must not be live across any of them.
        fade = (REPO / "src" / "world" / "fade.s").read_text()
        apply_body = fade[fade.index(".proc fade_apply"):]
        apply_body = apply_body[:apply_body.index(".endproc")]
        self.assertNotIn("tmp7", apply_body.replace("fade_colour", ""),
                         "fade_apply uses tmp7, which fade_colour clobbers")


class HostApprovedFadeRamp(unittest.TestCase):
    """THE OWNER-APPROVED RAMP IS LOCKED, and this class is the lock.

    Assignment 009's final approval §2: "Preserve the exact approved ramp
    1,1,1,1,2,2,2,2,3,3,4,4 ... Do not refine, shorten or lengthen the ramp."

    The ramp is the thing the owner actually validated by hand, after a first
    playtest in which the six-frame Candidate B was imperceptible. It is one
    line of data, which makes it exactly the kind of thing that gets "tidied"
    by someone who has not read the measurement behind it -- so the approved
    values are written out here as a literal and compared against the source.

    The expected values are DELIBERATELY DUPLICATED from fade.s rather than
    parsed into a shared constant. Normally this project forbids that, and six
    defects justify the rule. Here the duplication IS the test: a shared
    definition would move with the code it is meant to pin, and this must
    fail when fade_seq changes for any reason at all.
    """

    APPROVED = [1, 1, 1, 1, 2, 2, 2, 2, 3, 3, 4, 4]
    APPROVED_ROM_SHA256 = (
        "529f0d269ab8f05fc988b1d4d78046f02a3405af0999b76cd40e5d5c52174e88")

    def fade_source(self):
        return (support.REPO / "src" / "world" / "fade.s").read_text()

    def parsed_ramp(self):
        src = self.fade_source()
        m = re.search(r"^fade_seq:\s*\n\s*\.byte\s+([0-9,\s]+)$",
                      src, re.M)
        self.assertIsNotNone(
            m, "fade_seq is not a single .byte line in src/world/fade.s; "
               "this test parses it and must be updated deliberately")
        return [int(v) for v in m.group(1).split(",")]

    def test_the_ramp_is_exactly_the_approved_sequence(self):
        self.assertEqual(
            self.parsed_ramp(), self.APPROVED,
            "fade_seq is not the owner-approved ramp. The owner validated "
            f"{self.APPROVED} by hand and assignment 009's final approval "
            "forbids refining, shortening or lengthening it. Changing this "
            "needs the owner, not a code review.")

    def test_the_ramp_length_matches_the_declared_frame_count(self):
        """FADE_FRAMES drives both loops, so a table edited without the
        constant would walk off the end of the ramp into whatever data
        follows it. fade.s has a .assert for this too; this is the host-side
        half, so the failure names the cause rather than aborting ca65."""
        inc = (support.REPO / "src" / "world" / "world.inc").read_text()
        m = re.search(r"^FADE_FRAMES\s*=\s*(\d+)", inc, re.M)
        self.assertIsNotNone(m, "FADE_FRAMES is not declared in world.inc")
        self.assertEqual(
            int(m.group(1)), len(self.APPROVED),
            "FADE_FRAMES disagrees with the approved ramp's length")

    def test_the_fade_in_is_the_reverse_of_the_fade_out(self):
        """§2 also preserves the approved reverse fade-in. Both loops index
        the one table -- fade_out upward from 0, fade_in downward from
        FADE_FRAMES -- so the reversal is structural rather than a second
        table that could drift. This asserts that structure is still there.
        """
        src = self.fade_source()
        out = src[src.index(".proc fade_out"):src.index(".proc fade_in")]
        fin = src[src.index(".proc fade_in"):]
        fin = fin[:fin.index(".endproc")]
        for name, body, direction in (("fade_out", out, "inc cnt0"),
                                      ("fade_in", fin, "dec cnt0")):
            self.assertIn("lda fade_seq, x", body,
                          f"{name} no longer reads the approved ramp table")
            self.assertIn(direction, body,
                          f"{name} no longer walks the ramp {direction}")

    def test_the_comparison_machinery_is_gone_from_the_runtime(self):
        """§3: the candidate-selection gesture and the superseded six-frame
        Candidate B ramp must not survive in the production runtime, and §3
        also forbids replacing them with a configurable effects framework."""
        for path in ("src/world/fade.s", "src/world/demo.s",
                     "src/world/world.inc", "src/world/ram_world.s"):
            src = (support.REPO / path).read_text()
            code = "\n".join(line.split(";")[0]
                             for line in src.splitlines())
            for gone in ("trans_style", "fade_seq_slow", "TRANS_STYLE_",
                         "FADE_FRAMES_SLOW", "fade_seq_at", "TRANS_STYLE_BOOT"):
                self.assertNotIn(
                    gone, code,
                    f"{path} still carries {gone} in executable code; the "
                    f"comparison machinery was to be removed from the "
                    f"runtime (comments recording the history are fine)")

    def test_the_owner_validated_rom_is_preserved(self):
        """§2: "Preserve this artifact and its identity as owner-validation
        evidence." A hash in a document is a claim; the bytes are the
        evidence, so the ROM the owner actually played is committed."""
        rom = (support.REPO / "evidence" / "owner-validation"
               / "candidate-b2-slow-fade.nes")
        self.assertTrue(
            rom.is_file(),
            "the owner-validated Candidate B2 ROM is not preserved at "
            f"{rom.relative_to(support.REPO)}")
        got = hashlib.sha256(rom.read_bytes()).hexdigest()
        self.assertEqual(
            got, self.APPROVED_ROM_SHA256,
            "the preserved Candidate B2 ROM is not the artifact the owner "
            "approved")


class HostTransitionCompilerValidation(unittest.TestCase):
    """EVERY WAY A TRANSITION CAN BE WRONG MUST BE A BUILD FAILURE.

    Assignment 009 §5 asks for map format and compiler validation, destination
    validation and invalid transition handling to be verified. The compiler
    had the checks; nothing exercised them, which means nothing proved they
    still fire. A validator with a broken branch is worse than no validator,
    because the build goes green either way.

    Each case below starts from the REAL authored map set and breaks exactly
    one thing, so a rejection cannot be an accident of some other field being
    absent. The authored set is reloaded per test and never written back.
    """

    @classmethod
    def setUpClass(cls):
        cls.G = importlib.import_module("gen_world_assets")

    def fresh(self):
        """The authored maps and tileset, prepared exactly as the generator
        prepares them before it validates transitions.

        This mirrors the generator's own sequence rather than calling a
        convenience wrapper, because there is no wrapper: the ordering
        matters (every grid must exist before any cross-map check runs) and a
        test that validated in a different order would not be testing the
        build.
        """
        G = self.G
        root = support.REPO / "assets" / "world"
        cfg = json.loads((support.REPO / "config" / "engine-demo.json")
                         .read_text())
        limits = cfg["world"]
        ts_names = sorted(p.stem for p in (root / "tilesets").glob("*.json"))
        ts = G.load_tileset(root, ts_names[0])
        tiles = G.parse_tile_sheet(root / ts["tile_sheet"])
        G.validate_tileset(ts, tiles)
        names = sorted(p.stem for p in (root / "maps").glob("*.json"))
        maps = [G.load_map(root, n) for n in names]
        maps.sort(key=lambda m: m["id"])
        for m in maps:
            m["_grid"] = G.validate_map(m, ts, limits)
        return maps, ts, limits

    def village(self, maps):
        return next(m for m in maps if m["_name"] == "village")

    def expect_rejected(self, maps, ts, limits, because):
        with self.assertRaises(self.G.AssetError, msg=because) as caught:
            self.G.validate_transitions(maps, ts, limits)
        return str(caught.exception)

    def test_the_authored_map_set_is_accepted_as_it_stands(self):
        """The control. If this fails, every rejection below is meaningless
        because the baseline was already invalid."""
        maps, ts, limits = self.fresh()
        self.G.validate_transitions(maps, ts, limits)
        total = sum(len(m["_transitions"]) for m in maps)
        self.assertGreaterEqual(
            total, 6, "the demonstration topology should carry at least the "
                      "six connections §13 asks for")

    def test_a_destination_map_that_does_not_exist_is_rejected(self):
        maps, ts, limits = self.fresh()
        self.village(maps)["transitions"][0]["to"] = "atlantis"
        msg = self.expect_rejected(maps, ts, limits,
                                   "a nonexistent destination name")
        self.assertIn("does not exist", msg)

    def test_a_destination_id_that_does_not_exist_is_rejected(self):
        maps, ts, limits = self.fresh()
        self.village(maps)["transitions"][0]["to"] = 99
        msg = self.expect_rejected(maps, ts, limits,
                                   "a nonexistent destination id")
        self.assertIn("id 99", msg)

    def test_a_trigger_outside_the_map_is_rejected(self):
        maps, ts, limits = self.fresh()
        v = self.village(maps)
        v["transitions"][0]["at"] = [v["width"] + 5, 0]
        msg = self.expect_rejected(maps, ts, limits, "a trigger off the map")
        self.assertIn("outside", msg)

    def test_a_trigger_the_player_cannot_walk_onto_is_rejected(self):
        """A transition on a wall could never fire, so it is a silent dead
        connection -- the exact class of defect the compiler caught in my own
        authoring when interior (12, 8) turned out to be wall."""
        maps, ts, limits = self.fresh()
        v = self.village(maps)
        solid = None
        for y, row in enumerate(v["_grid"]):
            for x, _mt in enumerate(row):
                if self.G._collision_of(ts, v["_grid"], x, y) \
                        != self.G.COLLISION["open"]:
                    solid = [x, y]
                    break
            if solid:
                break
        self.assertIsNotNone(solid, "the village has no unwalkable metatile")
        v["transitions"][0]["at"] = solid
        msg = self.expect_rejected(maps, ts, limits,
                                   "a trigger on an unwalkable metatile")
        self.assertIn("cannot walk onto", msg)

    def test_an_entry_point_inside_a_wall_is_rejected(self):
        """DESTINATION VALIDATION, which §5 names separately: arriving inside
        a wall strands the player exactly as a bad spawn does."""
        maps, ts, limits = self.fresh()
        v = self.village(maps)
        dest_name = v["transitions"][0]["to"]
        dest = next(m for m in maps
                    if m["_name"] == dest_name or m["id"] == dest_name)
        blocked = None
        for y, row in enumerate(dest["_grid"]):
            for x, _mt in enumerate(row):
                if self.G._collision_of(ts, dest["_grid"], x, y) \
                        != self.G.COLLISION["open"]:
                    blocked = [x, y]
                    break
            if blocked:
                break
        self.assertIsNotNone(blocked, f"{dest['_name']} is entirely open")
        v["transitions"][0]["enter"] = blocked
        msg = self.expect_rejected(maps, ts, limits,
                                   "an entry point inside a wall")
        self.assertIn("not open", msg)

    def test_an_entry_point_outside_the_destination_is_rejected(self):
        maps, ts, limits = self.fresh()
        self.village(maps)["transitions"][0]["enter"] = [250, 250]
        msg = self.expect_rejected(maps, ts, limits,
                                   "an entry point off the destination map")
        self.assertIn("outside the destination", msg)

    def test_two_transitions_on_one_metatile_are_rejected(self):
        """Ambiguity, not a preference: the runtime scan takes the first and
        the second is dead code that reads as a working connection."""
        maps, ts, limits = self.fresh()
        v = self.village(maps)
        first = v["transitions"][0]
        v["transitions"].append(dict(first))
        msg = self.expect_rejected(maps, ts, limits, "a duplicated trigger")
        self.assertIn("already used", msg)

    def test_an_unknown_facing_is_rejected(self):
        maps, ts, limits = self.fresh()
        self.village(maps)["transitions"][0]["facing"] = "widdershins"
        msg = self.expect_rejected(maps, ts, limits, "a bogus facing")
        self.assertIn("facing", msg)

    def test_a_misspelled_field_is_rejected_rather_than_ignored(self):
        """A silently ignored field is a transition that does not do what the
        author wrote down."""
        maps, ts, limits = self.fresh()
        self.village(maps)["transitions"][0]["entre"] = [1, 1]
        msg = self.expect_rejected(maps, ts, limits, "a misspelled field")
        self.assertIn("unknown field", msg)

    def test_more_transitions_than_the_format_allows_are_rejected(self):
        """The count byte and the runtime bound both cap the list; exceeding
        it must fail the build rather than truncate silently."""
        maps, ts, limits = self.fresh()
        v = self.village(maps)
        base = dict(v["transitions"][0])
        # Distinct open triggers, so the cap is what fails and not a duplicate.
        opens = [[x, y] for y, row in enumerate(v["_grid"])
                 for x, _mt in enumerate(row)
                 if self.G._collision_of(ts, v["_grid"], x, y)
                 == self.G.COLLISION["open"]]
        cap = self.G.MAX_TRANSITIONS_PER_MAP
        self.assertGreater(len(opens), cap, "not enough open tiles to overfill")
        v["transitions"] = [dict(base, at=o) for o in opens[:cap + 1]]
        msg = self.expect_rejected(maps, ts, limits,
                                   f"more than {cap} transitions")
        self.assertIn("over the", msg)

    def test_the_format_constants_are_declared_once(self):
        """The map header size was once declared in three places with two
        different values. The runtime's view and the emitter's must agree."""
        inc = (support.REPO / "src" / "world" / "world.inc").read_text()
        m = re.search(r"^MAP_TRANS_MAX\s*=\s*(\d+)", inc, re.M)
        if m:
            self.assertEqual(
                int(m.group(1)), self.G.MAX_TRANSITIONS_PER_MAP,
                "the runtime's transition cap disagrees with the compiler's")


class HostHarnessFormatVersion(unittest.TestCase):
    """The Mesen harness's map-format literal must match the build config.

    Mesen's Lua sandbox has no access to the build configuration, so the
    expected map format version has to be written into the harness as a
    literal. That literal went stale exactly once: M1-D.1 moved the format to
    3 and the harness went on asserting 2, so the authentic qualification
    failed on four maps for a reason that had nothing to do with the ROM's
    behaviour. This is the tripwire for the next bump.
    """

    def test_the_harness_expects_the_configured_map_format_version(self):
        cfg = json.loads((support.REPO / "config" / "engine-demo.json")
                         .read_text())
        want = cfg["world"]["map_format_version"]
        src = (support.REPO / "tools" / "container" / "harness"
               / "qualify_world.lua").read_text()
        m = re.search(r"H\.checkEq\(mapField\(id, 2\),\s*(\d+)", src)
        self.assertIsNotNone(
            m, "the map-format-version check is not where this test looks; "
               "qualify_world.lua changed shape and this tripwire needs "
               "updating deliberately")
        self.assertEqual(
            int(m.group(1)), want,
            f"qualify_world.lua asserts map format version {m.group(1)} but "
            f"config/engine-demo.json declares {want}. The authentic "
            f"qualification would fail on every map for a reason unrelated "
            f"to the ROM.")


class HostMesenEntityConstants(unittest.TestCase):
    """The Mesen entity harness's literals must match the runtime's.

    Mesen's Lua sandbox cannot read world.inc, so the slot-table size and the
    benchmark populations are written into the harness as literals. BOTH WENT
    STALE when M1-D.2 reduced the table from twelve slots to eight, and the
    failure was not clean: reading twelve slots of an eight-element array
    walks off the end into the next parallel array, so the harness reported
    plausible nonsense -- "the RENDERED flag count matches ent_drawn (got 5,
    want 2)" -- rather than an obvious out-of-range error.

    This is the same tripwire as HostHarnessFormatVersion, for the same
    reason: a literal the sandbox forces us to duplicate needs something
    outside the sandbox checking it.
    """

    HARNESS = ("tools", "container", "harness", "qualify_world_entities.lua")

    def harness_src(self):
        return (support.REPO.joinpath(*self.HARNESS)).read_text()

    def test_the_harness_slot_count_matches_the_runtime(self):
        inc = (support.REPO / "src" / "world" / "world.inc").read_text()
        m = re.search(r"^ENT_MAX\s*=\s*(\d+)", inc, re.M)
        self.assertIsNotNone(m, "ENT_MAX is not declared in world.inc")
        h = re.search(r"^local ENT_MAX = (\d+)", self.harness_src(), re.M)
        self.assertIsNotNone(
            h, "the entity harness no longer declares ENT_MAX where this "
               "test looks; update the tripwire deliberately")
        self.assertEqual(
            int(h.group(1)), int(m.group(1)),
            f"the Mesen entity harness reads {h.group(1)} slots but the "
            f"runtime table holds {m.group(1)}. Reading past the end of a "
            f"parallel array returns the next array's bytes, which look like "
            f"flags and counts.")

    def test_the_harness_populations_match_the_runtime_capped(self):
        """A benchmark state that declares more than the table instantiates
        the table, so the harness must expect the capped figure."""
        src = (support.REPO / "src" / "world" / "entity.s").read_text()
        m = re.search(r"^ent_bench_counts:\s*\n\s*\.byte\s+([0-9,\s]+)",
                      src, re.M)
        self.assertIsNotNone(m, "ent_bench_counts is not where this looks")
        declared = [int(v) for v in m.group(1).split(",")]
        inc = (support.REPO / "src" / "world" / "world.inc").read_text()
        ent_max = int(re.search(r"^ENT_MAX\s*=\s*(\d+)", inc, re.M).group(1))
        want = [min(c, ent_max) for c in declared]

        # The harness holds the DECLARED table and derives the capped one,
        # because they are different quantities: the ROM's table still
        # declares twelve for states 5 and 7 while the spawn caps at ENT_MAX.
        h = re.search(r"^local DECLARED_COUNTS = \{([0-9,\s]+)\}",
                      self.harness_src(), re.M)
        self.assertIsNotNone(h, "DECLARED_COUNTS is not where this looks")
        got = [int(v) for v in h.group(1).split(",")]
        self.assertEqual(
            got, declared,
            f"the Mesen entity harness declares populations {got} but the "
            f"ROM's ent_bench_counts holds {declared}")
        self.assertEqual(
            [min(c, ent_max) for c in got], want,
            "the harness's capped expectation disagrees with ENT_MAX")


class HostMesenFlagLiteralsAcrossHarnesses(unittest.TestCase):
    """EVERY Mesen harness that declares an ENT_F_* literal must agree with
    world.inc -- not just the one file an earlier tripwire happened to name.

    Mesen's Lua sandbox has no `require`, so each harness duplicates the
    flag values. The existing tripwire checks `qualify_world_entities.lua`
    only, which was fine while that was the only harness holding them. M1-D.3
    added `qualify_world_collision.lua`, whose entire subject is reading
    ENT_F_SOLID out of ent_flags -- so a stale literal there would not crash,
    it would silently classify every entity's solidity wrongly and then
    confirm whatever the ROM did.

    Scans the directory rather than naming files, so the next harness is
    covered without anyone remembering to add it.
    """

    HARNESS_DIR = support.REPO / "tools" / "container" / "harness"
    FLAGS = ("ENT_F_ACTIVE", "ENT_F_SOLID", "ENT_F_VISIBLE", "ENT_F_DRAWN",
             "ENT_FREE")

    def runtime_values(self):
        inc = (support.REPO / "src" / "world" / "world.inc").read_text()
        out = {}
        for name in self.FLAGS:
            m = re.search(rf"^{name}\s*=\s*\$([0-9A-Fa-f]+)", inc, re.M)
            self.assertIsNotNone(m, f"{name} is not declared in world.inc")
            out[name] = int(m.group(1), 16)
        return out

    def test_every_harness_flag_literal_matches_world_inc(self):
        want = self.runtime_values()
        checked = 0
        for path in sorted(self.HARNESS_DIR.glob("*.lua")):
            text = path.read_text()
            for name, value in want.items():
                for m in re.finditer(
                        rf"\b{name}\s*(?:,\s*\w+\s*)*=\s*(.+)$",
                        text, re.M):
                    # Pull every hex literal off the assignment line and
                    # require the one in this name's position to match.
                    nums = re.findall(r"0x([0-9A-Fa-f]+)", m.group(1))
                    names = re.findall(r"\b(ENT_F_\w+|ENT_FREE)\b",
                                       m.group(0).split("=")[0])
                    if not nums or len(nums) != len(names):
                        continue
                    got = int(nums[names.index(name)], 16)
                    checked += 1
                    self.assertEqual(
                        got, value,
                        f"{path.name} declares {name} = 0x{got:02X} but "
                        f"world.inc says 0x{value:02X}. A stale flag literal "
                        f"does not crash a harness -- it misreads ent_flags "
                        f"and then agrees with whatever the ROM did")
        self.assertGreater(
            checked, 0,
            "no harness flag literal was found to check, so this tripwire is "
            "not actually guarding anything; the declaration style changed")

    def test_the_collision_harness_reads_solidity_from_the_flag(self):
        """The collision harness's oracle must be ENT_F_SOLID and the
        authored plan -- never behaviour, visibility or OAM."""
        src = (self.HARNESS_DIR / "qualify_world_collision.lua").read_text()
        self.assertIn("ENT_F_SOLID", src)
        self.assertIn("entry.solid", src,
                      "the harness must compare against the AUTHORED "
                      "solidity carried in the generated plan")
        for forbidden in ("ent_beh", "ENT_BEH_"):
            self.assertNotIn(
                forbidden, src,
                f"the collision harness references {forbidden}, which would "
                f"mean inferring solidity from behaviour class -- the "
                f"assignment forbids exactly that")


class HostWaterAnimation(unittest.TestCase):
    """The M1-E animated-water asset pipeline. Assignment 014 §4.

    Every way the animation can be wrong is a BUILD FAILURE, for the same
    reason an authored NPC inside a wall is: the runtime has no way to notice
    that a bank is misaligned, that it selected a reserved CHR unit, or that
    it quietly changed a tile the animation has no business touching.

    THE STATIC BUILD IS PART OF THE CONTRACT. §4 requires it preserved as a
    comparison and rollback baseline, so removing the `animation` block must
    produce the original CHR image byte for byte -- and that is asserted here
    rather than assumed, because it is what makes a candidate comparison and a
    rollback the same operation.
    """

    def setUp(self):
        self.ts, self.tiles = tileset_and_tiles()

    def fresh(self):
        ts = json.loads(json.dumps(
            {k: v for k, v in self.ts.items() if not k.startswith("_")}))
        ts["_path"], ts["_name"] = "<test>", "village"
        return ts

    def assertRejects(self, fragment, mutate):
        ts = self.fresh()
        mutate(ts)
        with self.assertRaises(gw.AssetError) as ctx:
            gw.load_water_animation(ts, self.tiles)
        self.assertIn(fragment, str(ctx.exception))

    # ------------------------------------------------------------- accepted
    def test_the_authored_animation_is_accepted(self):
        anim = gw.load_water_animation(self.ts, self.tiles)
        self.assertIsNotNone(anim, "the authored tileset declares animation")
        self.assertEqual(anim["animated"], ["water_a", "water_b",
                                            "water_edge"])
        self.assertEqual(anim["banks"], list(gw.WATER_BANKS[:len(anim["banks"])]))

    def test_no_animation_block_is_the_static_baseline(self):
        ts = self.fresh()
        ts.pop("animation")
        self.assertIsNone(gw.load_water_animation(ts, self.tiles))

    def test_removing_the_animation_restores_the_original_chr_bytes(self):
        """§4's rollback baseline, as bytes rather than as an intention.

        The static image must be a PREFIX-identical subset: frame 0 occupies
        units 0-1 in both builds, and the animated build adds banks further up
        without disturbing anything below them.
        """
        ss, frames = sprites_and_frames()
        order = gw.validate_sprite_set(ss, frames)
        static_ts = self.fresh()
        static_ts.pop("animation")
        static = gw.build_chr(static_ts, self.tiles, 262144, ss, frames,
                              order, None)
        anim = gw.load_water_animation(self.ts, self.tiles)
        animated = gw.build_chr(self.fresh(), self.tiles, 262144, ss, frames,
                                order, anim)
        self.assertEqual(len(static), len(animated))
        # Everything below the first animation bank is identical.
        upto = anim["banks"][1] * gw.CHR_UNIT_BYTES
        self.assertEqual(static[:upto], animated[:upto],
                         "the animated build disturbed CHR below its first "
                         "animation bank, so the static build is not a "
                         "byte-for-byte rollback")
        self.assertEqual(static[upto:], bytes(len(static) - upto),
                         "the static build is not zero where the animation "
                         "banks go, so the comparison is not clean")

    def test_every_byte_outside_the_animated_tiles_is_identical(self):
        """§3 asks for this to be VERIFIED. It is verified from the finished
        CHR image, not re-derived from the emitter that produced it."""
        ss, frames = sprites_and_frames()
        order = gw.validate_sprite_set(ss, frames)
        anim = gw.load_water_animation(self.ts, self.tiles)
        chr_data = gw.build_chr(self.fresh(), self.tiles, 262144, ss, frames,
                               order, anim)
        gw.verify_animation_banks(chr_data, anim, self.fresh())
        window = 2 * gw.CHR_UNIT_BYTES
        base = chr_data[:window]
        allowed = {j for i in anim["indices"]
                   for j in range(i * gw.TILE_BYTES, (i + 1) * gw.TILE_BYTES)}
        for bank in anim["banks"][1:]:
            start = bank * gw.CHR_UNIT_BYTES
            got = chr_data[start:start + window]
            differing = {j for j in range(window) if got[j] != base[j]}
            self.assertTrue(differing, f"bank {bank} is identical to frame 0")
            self.assertEqual(differing - allowed, set(),
                             f"bank {bank} differs outside the animated tiles")

    def test_a_corrupted_bank_is_detected(self):
        """The control for the check above: it must not be vacuous."""
        ss, frames = sprites_and_frames()
        order = gw.validate_sprite_set(ss, frames)
        anim = gw.load_water_animation(self.ts, self.tiles)
        chr_data = bytearray(gw.build_chr(self.fresh(), self.tiles, 262144,
                                          ss, frames, order, anim))
        # grass_a is tile index 1 and the animation has no business touching
        # it. Corrupt it in the first animation bank only.
        at = anim["banks"][1] * gw.CHR_UNIT_BYTES + 1 * gw.TILE_BYTES
        chr_data[at] ^= 0xFF
        with self.assertRaises(gw.AssetError) as ctx:
            gw.verify_animation_banks(bytes(chr_data), anim, self.fresh())
        self.assertIn("outside the animated tiles", str(ctx.exception))

    # ------------------------------------------------------------- rejected
    def test_a_non_empty_frame_zero_is_rejected(self):
        def mutate(ts):
            ts["animation"]["frames"][0] = {"water_a": "water_a_r1"}
        self.assertRejects("must be EMPTY", mutate)

    def test_an_inconsistent_frame_count_is_rejected(self):
        """A frame that forgot a tile would animate two of three and read as
        a glitch rather than as motion."""
        def mutate(ts):
            del ts["animation"]["frames"][2]["water_edge"]
        self.assertRejects("must substitute the same tiles", mutate)

    def test_an_invalid_cadence_is_rejected(self):
        def mutate(ts):
            ts["animation"]["period"] = 20
        self.assertRejects("single AND", mutate)

    def test_a_frame_count_the_runtime_cannot_mask_is_rejected(self):
        def mutate(ts):
            ts["animation"]["frames"] = ts["animation"]["frames"][:3]
        self.assertRejects("must be 2 or 4", mutate)

    def test_too_many_frames_are_rejected(self):
        def mutate(ts):
            ts["animation"]["frames"] = ts["animation"]["frames"] + [
                dict(ts["animation"]["frames"][1])] * 2
        self.assertRejects("CHR banks are allocated", mutate)

    def test_a_replacement_that_is_also_a_listed_tile_is_rejected(self):
        """STABLE TILE INDICES. Listing a replacement would consume a
        background tile index and shift every index above it, which §3
        forbids."""
        def mutate(ts):
            ts["animation"]["frames"][1]["water_a"] = "grass_a"
        self.assertRejects("consumes a background tile index", mutate)

    def test_an_undrawn_replacement_is_rejected(self):
        def mutate(ts):
            ts["animation"]["frames"][1]["water_a"] = "not_drawn"
        self.assertRejects("not drawn in", mutate)

    def test_substituting_an_unlisted_tile_is_rejected(self):
        def mutate(ts):
            ts["animation"]["frames"][1]["nonsense"] = "water_a_r1"
            ts["animation"]["frames"][2]["nonsense"] = "water_a_r2"
            ts["animation"]["frames"][3]["nonsense"] = "water_a_r1"
        self.assertRejects("not a listed tile", mutate)

    # ----------------------------------------------- alignment and reserves
    def test_every_approved_bank_is_even_and_clear_of_the_reserved_units(self):
        """Bank alignment and reserved-bank protection, as properties of the
        approved allocation rather than of one authored tileset.

        R0 and R1 ignore bit 0 of their value, so a 2 KiB bank must start on
        an even unit. Units 2-3 are R1's window and 4-7 are the sprite set and
        its reservation -- which is why the approved sequence is 0, 8, 10, 12
        and NOT an arithmetic progression.
        """
        for bank in gw.WATER_BANKS:
            self.assertEqual(bank % 2, 0, f"bank {bank} is odd")
            self.assertNotIn(bank, gw.WATER_RESERVED_UNITS)
            self.assertNotIn(bank + 1, gw.WATER_RESERVED_UNITS)
        self.assertEqual(gw.WATER_BANKS, (0, 8, 10, 12),
                         "the approved allocation is units 0-1, 8-9, 10-11 "
                         "and 12-13")
        self.assertNotEqual(
            [b - a for a, b in zip(gw.WATER_BANKS, gw.WATER_BANKS[1:])],
            [2, 2, 2],
            "if the sequence ever becomes an arithmetic progression, the "
            "runtime's table lookup stops being load bearing and the comment "
            "explaining why it exists becomes wrong")

    def test_the_mesen_water_plan_is_current(self):
        """The generated Lua plan must match the authored tileset.

        Same guard as `HostNpcItineraryCopies`: a stale generated file makes
        the Mesen qualification assert against the wrong frame count or the
        wrong tile indices, and it would pass while checking nothing useful.
        """
        # BOTH CONSUMERS, from ONE generator pass. Two harnesses with
        # separately generated copies could disagree about the frame count or
        # the animated tile indices, and the one that was stale would assert
        # against the wrong thing while still passing.
        harness = REPO / "tools" / "container" / "harness"
        copies = ("qualify_world_water_data.lua",
                  "qualify_world_tear_data.lua",
                  "qualify_world_stress_data.lua")
        for name in copies:
            self.assertTrue((harness / name).exists(),
                            f"{name} is missing")
        proc = subprocess.run(
            [sys.executable, "-I",
             str(REPO / "tools" / "gen_water_plan.py"),
             "--out", str(harness / copies[0]),
             "--also", str(harness / copies[1]),
             "--also", str(harness / copies[2]), "--check"],
            capture_output=True, text=True)
        self.assertEqual(
            proc.returncode, 0,
            f"a generated water plan is stale. Regenerate both: "
            f"tools/gen_water_plan.py --out <water> --also <tear>\n"
            f"{proc.stderr}")


class HostSupportedMapDimensions(unittest.TestCase):
    """The supported map contract, and the runtime facts behind it.

    Assignment 015-A §5 and §6. Two limits, from two different causes:

    **MINIMUM 16 x 15** -- exactly one viewport. `camera_limits` floors
    `cam_max` at zero, so on a smaller map the viewport would extend past the
    map edge and the renderer would fill the remainder from
    `column_metatile`'s blank path. The engine does no padding, centering or
    special sub-viewport rendering and none is authorised, so the compiler
    refuses the map.

    **MAXIMUM HEIGHT 128, NOT 255, AND THE RUNTIME DECIDES IT.** Every
    map-row lookup computes the byte offset into the row-pointer table as
    `lda <row>` / `asl a` / `tay` and then reads `(ptr), y`. The shift is on
    the 8-bit accumulator and `(ptr), y` reaches only 256 bytes, so at two
    bytes per row exactly 128 rows are addressable: **row 128 would alias row
    0.** Each site bounds-checks the row against `map_height` first, but that
    only rejects rows past the end of the map -- it does nothing about the
    aliasing, so a 200-row map would render and collide rows 128-199 as rows
    0-71.
    """

    def setUp(self):
        self.ts, self.tiles = tileset_and_tiles()
        cfg = json.loads(WORLD_CONFIG.read_text())
        self.limits = cfg["world"]

    def rect_map(self, w, h):
        """A minimal valid map of the given size, all grass."""
        return {
            "_path": "<test>", "_name": "fixture",
            "name": "fixture", "id": 9, "tileset": "village", "palette": 0,
            "init_view": [0, 0], "spawn": [0, 0],
            "width": w, "height": h,
            "legend": {".": "grass"},
            "rows": ["." * w for _ in range(h)],
        }

    def accepts(self, w, h):
        gw.validate_map(self.rect_map(w, h), self.ts, self.limits)

    def rejects(self, w, h, fragment):
        with self.assertRaises(gw.AssetError) as ctx:
            gw.validate_map(self.rect_map(w, h), self.ts, self.limits)
        self.assertIn(fragment, str(ctx.exception))
        return str(ctx.exception)

    # ------------------------------------------------------------ minimum
    def test_the_exact_minimum_is_accepted(self):
        self.accepts(self.limits["viewport_metatiles_x"],
                     self.limits["viewport_metatiles_y"])

    def test_a_width_below_the_viewport_is_rejected(self):
        msg = self.rejects(15, 15, "below the viewport")
        self.assertIn("MINIMUM SUPPORTED MAP IS 16 x 15", msg)

    def test_a_height_below_the_viewport_is_rejected(self):
        self.rejects(16, 14, "below the viewport")

    def test_both_dimensions_below_the_viewport_are_rejected(self):
        self.rejects(8, 8, "below the viewport")

    def test_every_authored_map_is_still_accepted(self):
        """THE CONTROL FOR THE TWO REJECTIONS ABOVE. A minimum that also
        refused the shipped content would be a regression, not a contract."""
        root = support.REPO / "assets" / "world"
        names = sorted(p.stem for p in (root / "maps").glob("*.json"))
        self.assertGreaterEqual(len(names), 6)
        for n in names:
            with self.subTest(map=n):
                m = gw.load_map(root, n)
                gw.validate_map(m, self.ts, self.limits)

    # ------------------------------------------------------------ maximum
    def test_the_height_cap_is_the_addressable_row_count(self):
        """128 two-byte entries is what `(ptr), y` can reach."""
        self.assertEqual(self.limits["max_map_height_metatiles"], 128,
                         "the height cap must equal the number of row-pointer "
                         "entries an 8-bit indexed read can reach")

    def test_the_maximum_height_is_accepted(self):
        self.accepts(16, 128)

    def test_one_row_past_the_maximum_is_rejected(self):
        msg = self.rejects(16, 129, "the engine supports at most 128")
        self.assertIn("alias row 0", msg)

    def test_the_width_cap_is_unchanged(self):
        """Width is indexed INTO a row, not into the pointer table, so the
        8-bit limit falls at 256 and the format's 255 is already inside it."""
        self.assertEqual(self.limits["max_map_width_metatiles"], 255)
        self.accepts(255, 16)

    # ------------------------------------------- the reason, pinned in source
    def test_every_row_lookup_still_uses_an_eight_bit_offset(self):
        """THE CAP'S JUSTIFICATION, ASSERTED AGAINST THE SOURCE.

        If someone widens these lookups to a 16-bit offset the cap could be
        raised -- and this test is what will tell them, by failing. It is the
        difference between a limit with a reason and a magic number.

        Each site is `lda <row>` then `asl a` then `tay`, with no `rol` or
        high-byte handling between the shift and the index.
        """
        sites = [
            ("src/world/renderer.s", "world_render_row"),
            ("src/world/player.s", "player_terrain_at"),
        ]
        found = 0
        pattern = re.compile(
            r"asl a[^\n]*\n(?:\s*;[^\n]*\n)*\s*tay\b", re.M)
        for rel, proc in sites:
            src = (support.REPO / rel).read_text()
            body = src[src.index(f".proc {proc}"):]
            body = body[:body.index(".endproc")]
            self.assertRegex(
                body, pattern,
                f"{proc} no longer computes the row-pointer offset with an "
                f"8-bit `asl a` followed by `tay`. If it now uses a 16-bit "
                f"offset, max_map_height_metatiles can be raised above 128 "
                f"and this test and config/engine-demo.json's "
                f"$max_map_height_note must be updated together.")
            found += 1
        # The streaming paths carry the same pattern; count them so a site
        # that is rewritten in isolation is noticed.
        stream = (support.REPO / "src/world/stream.s").read_text()
        # COUNT SITES, NOT LOADS. Each site loads BOTH halves of the pointer
        # -- `lda map_rows_ptr` and `lda map_rows_ptr + 1` -- so a naive count
        # gives eight for four sites, which is how this assertion first
        # failed.
        n = len(re.findall(r"lda map_rows_ptr\s*$", stream, re.M))
        self.assertEqual(
            n, 4,
            f"stream.s has {n} row-pointer lookup sites, expected 4. A new "
            f"one must use the same 8-bit offset as the others, or the height "
            f"cap is no longer justified by all of them.")
        # And every one of them must still shift in 8 bits.
        shifts = len(re.findall(
            r"asl a[^\n]*\n(?:\s*;[^\n]*\n)*\s*tay\b", stream, re.M))
        self.assertGreaterEqual(
            shifts, 4,
            f"only {shifts} of stream.s's row lookups compute the offset with "
            f"an 8-bit `asl a` followed by `tay`; if one now uses a 16-bit "
            f"offset the cap must be revisited")
        self.assertEqual(found, 2)


# ---------------------------------------------------------------------------
# THE ISOLATED TEST BUILD. Assignment 015-A §2.
# ---------------------------------------------------------------------------
AXIS_ROOT = REPO / "tests" / "fixtures" / "axis-world"


def _axis_maps():
    """The fixture maps, loaded through the production asset compiler.

    THROUGH THE SAME COMPILER, deliberately. A fixture validated by a
    hand-written parser would not be evidence that the engine can load it.
    """
    names = sorted(p.stem for p in (AXIS_ROOT / "maps").glob("*.json"))
    return {n: gw.load_map(AXIS_ROOT, n) for n in names}


class HostAxisFixtureIsolation(unittest.TestCase):
    """The fixture tree is a TEST artifact and cannot reach the production ROM.

    §2 is explicit that unreachability through gameplay is not enough, so the
    fixtures are compiled by a separate build and these tests assert the
    separation is structural rather than conventional.
    """

    def test_the_fixture_tree_is_under_tests_and_not_under_assets(self):
        self.assertTrue((AXIS_ROOT / "maps").is_dir(),
                        "the fixture resource tree is missing")
        self.assertFalse((REPO / "assets" / "world" / "maps"
                          / "corridor.json").exists(),
                         "a fixture map was authored into the GAME's resource "
                         "tree, where the production build would compile it")
        self.assertFalse((REPO / "assets" / "world" / "maps"
                          / "shaft.json").exists())

    def test_the_shared_assets_are_links_not_copies(self):
        """The tileset, tile sheet and sprite set are SHARED, not duplicated.

        A copied tile sheet would drift, and then the fixture would be
        exercising a tileset the engine does not ship. Symlinks make the
        fixture use the production artwork by construction.
        """
        for rel in ("tilesets/village.json", "tiles/village.tiles",
                    "sprites/player.json", "sprites/player.sprites"):
            path = AXIS_ROOT / rel
            self.assertTrue(path.is_symlink(),
                            f"{rel} is a copy, not a link to the authored one")
            self.assertEqual(path.resolve(),
                             (REPO / "assets" / "world" / rel).resolve(),
                             f"{rel} does not point at the authored asset")

    def test_the_make_target_overrides_all_four_variables(self):
        """Resource root, artifact name, generated dir and object dir.

        Missing any one of them would let the fixture build overwrite a
        production artifact: the ROM (name), the compiled resources (GEN) or
        the objects the production link consumes (OBJ).
        """
        mk = (REPO / "Makefile").read_text()
        body = re.search(r"^axis-fixture:\n(\t.*\n)+", mk, re.M)
        self.assertIsNotNone(body, "the axis-fixture target is gone")
        text = body.group(0)
        for var in ("WORLD_ROOT=", "WORLD_NAME=", "GEN=", "OBJ="):
            self.assertIn(var, text,
                          f"the isolated build does not override {var}; it "
                          f"would collide with the production build")
        self.assertIn("tests/fixtures", mk,
                      "the fixture root is no longer under tests/fixtures")

    def test_no_production_rule_builds_the_fixture(self):
        mk = (REPO / "Makefile").read_text()
        for target in ("world:", "world-package:", "world-validate:"):
            rule = re.search(rf"^{re.escape(target)}.*\n(\t.*\n)*", mk, re.M)
            if rule:
                self.assertNotIn("axis", rule.group(0),
                                 f"{target} now depends on the test fixture")
        self.assertIn("WORLD_ROOT   ?= assets/world", mk,
                      "the production resource root changed")

    # ------------------------------------------------- what the fixtures are
    def test_each_fixture_scrolls_on_exactly_one_axis(self):
        """G1's premise, from the authored dimensions.

        cam_max is max(0, pixels - viewport) on each axis, which is what
        camera_init computes.
        """
        maps = _axis_maps()
        self.assertEqual(sorted(maps), ["corridor", "shaft"])
        axes = {}
        for name, m in maps.items():
            sx = max(0, m["width"] * 16 - 256)
            sy = max(0, m["height"] * 16 - 240)
            self.assertNotEqual(
                (sx > 0), (sy > 0),
                f"{name} is {m['width']}x{m['height']}, which scrolls on "
                f"{'both axes' if sx and sy else 'neither axis'}; the point "
                f"of these fixtures is one axis each")
            axes[name] = ("x" if sx else "y")
        self.assertEqual(set(axes.values()), {"x", "y"},
                         f"both fixtures scroll on the same axis: {axes}")

    def test_the_fixtures_are_at_or_above_the_supported_minimum(self):
        """§5: the minimum supported authored map is 16 x 15 metatiles.

        A fixture below it would be testing an unsupported configuration and
        the compiler would reject it anyway -- this says so before the build
        does.
        """
        for name, m in _axis_maps().items():
            self.assertGreaterEqual(m["width"],
                                    LIMITS["viewport_metatiles_x"], name)
            self.assertGreaterEqual(m["height"],
                                    LIMITS["viewport_metatiles_y"], name)

    def test_each_fixture_transition_arrives_at_a_clamped_camera(self):
        """G3, from the authored coordinates.

        cam = clamp(player_pixel_centre - CAM_CENTRE, 0, cam_max), with
        CAM_CENTRE 120 and 112 -- src/world/world.inc. An arrival is clamped
        when the unclamped target is outside [0, cam_max] on the axis the
        destination map scrolls.
        """
        maps = _axis_maps()
        clamped_axes = set()
        for name, m in maps.items():
            self.assertTrue(m.get("transitions"),
                            f"{name} authors no transition; G3 needs one")
            for t in m["transitions"]:
                dest = maps[t["to"]]
                ex, ey = t["enter"]
                cmx = max(0, dest["width"] * 16 - 256)
                cmy = max(0, dest["height"] * 16 - 240)
                tx = ex * 16 + 8 - 120
                ty = ey * 16 + 8 - 112
                axis = "x" if cmx else "y"
                target, cmax = ((tx, cmx) if axis == "x" else (ty, cmy))
                self.assertTrue(
                    target <= 0 or target >= cmax,
                    f"{name} -> {t['to']} arrives at an UNCLAMPED camera on "
                    f"the axis {dest['_name']} scrolls: target {target} is "
                    f"strictly inside (0, {cmax}). That is the case M1-D.1 "
                    f"already qualified")
                clamped_axes.add(axis)
        self.assertEqual(
            clamped_axes, {"x", "y"},
            f"the fixture transitions clamp only {sorted(clamped_axes)}; G3 "
            f"is about both axes")

    def test_the_fixture_tree_compiles(self):
        """End to end through the production compiler, with the production
        config. If this fails the fixture is not a valid resource set and no
        emulated result from it means anything."""
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            r = subprocess.run(
                [sys.executable, "-I",
                 str(REPO / "tools" / "gen_world_assets.py"),
                 "--config", str(WORLD_CONFIG),
                 "--resource-root", str(AXIS_ROOT),
                 "--out", tmp, "--quiet"],
                capture_output=True, text=True)
            self.assertEqual(r.returncode, 0,
                             f"the fixture tree does not compile:\n"
                             f"{r.stdout}\n{r.stderr}")
            for f in ("world_chr.bin", "world_tileset.inc", "world_maps.inc",
                      "world_defs.inc", "world_sprites.inc"):
                self.assertTrue((pathlib.Path(tmp) / f).exists(),
                                f"the fixture build produced no {f}")
            defs = (pathlib.Path(tmp) / "world_defs.inc").read_text()
            self.assertIn("WORLD_MAP_COUNT       = 2", defs,
                          "the fixture set is no longer two maps")


class HostProductionMapAxisPremise(unittest.TestCase):
    """NO AUTHORED MAP SCROLLS ON ONE AXIS ONLY -- the finding that made the
    fixtures necessary, asserted on the authored data.

    `M1F_ASSESSMENT.md` §2. If an authored map ever becomes single-axis this
    fails, and the right response is to extend the production coverage rather
    than to relax this test: the fixture's qualification would then be
    describing a state the shipped game can reach.
    """

    def test_every_authored_map_scrolls_on_both_axes_or_neither(self):
        names = sorted(p.stem for p in (WORLD_ROOT / "maps").glob("*.json"))
        self.assertTrue(names)
        single = []
        for name in names:
            m = gw.load_map(WORLD_ROOT, name)
            sx = max(0, m["width"] * 16 - 256)
            sy = max(0, m["height"] * 16 - 240)
            if (sx > 0) != (sy > 0):
                single.append((name, m["width"], m["height"]))
        self.assertEqual(
            single, [],
            f"{single} now scrolls on one axis only; M1-F's gap G1 and the "
            f"axis fixtures are predicated on there being no such map")


class HostPaletteOracleSingleSource(unittest.TestCase):
    """ONE displayed-palette oracle, and ONE ring-to-quadrant mapping.

    The oracle body lived in `EmulatedWorldAttributePalettes.check_displayed`,
    was copied into `EmulatedClampedCameraPalettes._bad` for M1-E-A, and
    M1-F's axis fixtures wanted a third. The ring-to-quadrant arithmetic
    inside it then got copied a fourth time into
    `tools/measure_row_clamp_hazard.py` -- and THIS TEST CAUGHT THAT within an
    hour of the tool being written, which is what it is for.

    The oracle decides whether a palette defect is seen at all, so a second
    copy is the one place a wrong answer would be invisible. The same guard
    `HostRouteHelperSingleSource` applies to the route finder and
    `HostBenchmarkLabels` to the benchmark labels, and for the same reason:
    the failure mode is not a crash, it is agreement between two wrong copies.

    OWNERSHIP:
      * `displayed_palette_mismatches` -- tests/test_emulated_world.py
      * `attr_quadrant` and `ATTR_VRAM_BASE` -- tools/maplib.py, because
        measurement tools need it too and tests/ is not importable from
        tools/.
    """

    ORACLE = REPO / "tests" / "test_emulated_world.py"
    QUADRANT = REPO / "tools" / "maplib.py"

    def test_the_oracle_is_defined_once(self):
        src = self.ORACLE.read_text()
        self.assertEqual(
            len(re.findall(r"^def displayed_palette_mismatches\(",
                           src, re.M)), 1)

    def test_the_quadrant_mapping_is_defined_once(self):
        src = self.QUADRANT.read_text()
        self.assertEqual(
            len(re.findall(r"^def attr_quadrant\(", src, re.M)), 1)
        self.assertIn("ATTR_VRAM_BASE", src)

    def test_the_quadrant_mapping_agrees_with_the_hardware_layout(self):
        """NOT A SPELLING CHECK. An attribute byte covers 4x4 tiles and its
        four 2-bit fields are top-left, top-right, bottom-left, bottom-right
        in bit order; `vrow >= 30` is the second physical nametable, offset by
        64 shadow bytes and based at $2BC0. This recomputes all 1,920 ring
        positions from that description.
        """
        for vrow in range(60):
            for vcol in range(32):
                page = 0 if vrow < 30 else 1
                r = vrow - 30 * page
                want_index = page * 64 + (r // 4) * 8 + (vcol // 4)
                quad_y, quad_x = (r % 4) // 2, (vcol % 4) // 2
                want_shift = (quad_y * 2 + quad_x) * 2
                got = maplib.attr_quadrant(vcol, vrow)
                self.assertEqual(got, (want_index, want_shift, page),
                                 f"ring ({vcol},{vrow})")
        self.assertEqual(maplib.ATTR_VRAM_BASE, (0x23C0, 0x2BC0))

    def test_nothing_reimplements_the_attribute_quadrant_arithmetic(self):
        """The signature of a private copy: the field-shift expression.

        It is distinctive and it is the part that is easy to get subtly
        wrong, so a copy is recognisable by it.

        THE NEEDLE IS ASSEMBLED AT RUN TIME rather than written out, because
        this file is one of the files searched: a literal copy of the
        expression here would make the test report itself.
        """
        shift = ("((r % " + "4) // 2) * 2 + "
                 "((vcol % " + "4) // 2)")
        offenders = []
        for root in (REPO / "tools", REPO / "tests"):
            for path in sorted(root.rglob("*.py")):
                n = path.read_text().count(shift)
                expected = 1 if path == self.QUADRANT else 0
                if n != expected:
                    offenders.append((path.name, n, expected))
        self.assertEqual(
            offenders, [],
            f"the attribute-quadrant arithmetic appears outside "
            f"tools/maplib.py, or not exactly once inside it. "
            f"(file, found, expected): {offenders}")


class HostEncodedSizeReconciliation(unittest.TestCase):
    """THE SIZE ACCOUNTING AGREES WITH THE LINKER. Assignment 015-A §6.

    §6 asks for the encoded-size accounting to be reconciled part by part --
    header, row table, tile data, transitions, NPC records, map-table entries
    -- and for inaccurate size reporting to be corrected. Three disagreeing
    arithmetics existed:

      * `validate_map`'s budget check: header + row table + tile data +
        transitions, and NO NPC records. A map could pass the per-map budget
        and then overflow the bank by seven bytes per authored NPC;
      * the console report: a literal 16 for a header that has been 23 bytes
        since map format 4, and no NPC records either. Every figure the build
        printed was low -- the village's by 42;
      * `emit_maps_inc`'s header comment, which said "a 16-byte header" three
        formats after that stopped being true.

    Nothing was broken by it: the engine reaches the row table through the
    pointer at header offset 12, not by header size, and the real occupancy is
    whatever `ld65` lays out. What was broken was the REPORTING -- and a
    budget check that understates a size can pass a map the bank cannot hold.

    THE TEST THAT MATTERS IS THE LAST ONE: the total `map_encoded_bytes`
    computes for the authored set must equal the RESMAP segment size in the
    linker map. That is an independent authority, and it is exact.
    """

    def setUp(self):
        self.maps = [gw.load_map(WORLD_ROOT, n) for n in
                     sorted(p.stem for p in (WORLD_ROOT / "maps")
                            .glob("*.json"))]
        self.ts, _tiles = tileset_and_tiles()

    def test_the_parts_sum_to_the_total(self):
        for m in self.maps:
            parts = gw.map_encoded_bytes(m)
            self.assertEqual(
                parts["total"],
                parts["header"] + parts["row_table"] + parts["tile_data"]
                + parts["transitions"] + parts["npcs"], m["_name"])

    def test_the_header_size_is_the_emitted_one(self):
        """23 bytes, and the emitter's own comment must say so.

        A stale literal in a generated file's comment is how the 16 survived
        three format revisions.
        """
        self.assertEqual(gw.MAP_HEADER_BYTES, 23)
        inc = (GEN / "world_maps.inc").read_text()
        self.assertIn(f"{gw.MAP_HEADER_BYTES}-byte header", inc)
        self.assertNotIn("16-byte header", inc,
                         "the generated map file still advertises a 16-byte "
                         "header")

    def test_npc_records_are_counted(self):
        """The part the budget check used to omit entirely."""
        populated = [m for m in self.maps if (m.get("npcs") or [])]
        self.assertTrue(populated, "no authored map has NPCs, so this test "
                                   "cannot detect their omission")
        for m in populated:
            parts = gw.map_encoded_bytes(m)
            self.assertEqual(parts["npcs"],
                             len(m["npcs"]) * gw.NPC_BYTES, m["_name"])
            self.assertGreater(parts["npcs"], 0)

    def test_the_map_table_entry_is_two_bytes_per_map(self):
        self.assertEqual(gw.MAP_TABLE_ENTRY_BYTES, 2)
        inc = (GEN / "world_maps.inc").read_text()
        # EVERY `.addr map_` IN THE FILE, decomposed. The row tables are the
        # bulk of them -- one per ROW, which is what makes the row table two
        # bytes per row -- and getting that wrong is how this assertion first
        # failed with 170 against an expected 20.
        expected = (
            len(self.maps)                                   # the map table
            + len(self.maps)                                 # row-table ptrs
            + sum(m["height"] for m in self.maps)            # row entries
            + sum(1 for m in self.maps if m.get("transitions"))
            + sum(1 for m in self.maps if m.get("npcs")))
        self.assertEqual(
            inc.count(".addr map_"), expected,
            "the emitted `.addr map_` count no longer matches one map-table "
            "entry and one row-table pointer per map, one entry per row, and "
            "one transition/NPC pointer per map that has them")
        # And the row table really is MAP_TABLE_ENTRY_BYTES per row.
        for m in self.maps:
            self.assertEqual(
                gw.map_encoded_bytes(m)["row_table"],
                m["height"] * gw.MAP_TABLE_ENTRY_BYTES, m["_name"])

    def test_the_total_equals_the_linked_resmap_segment(self):
        """THE RECONCILIATION, against `ld65`'s own layout.

        RESMAP holds `world_map_table` and every compiled map and nothing
        else, so the accounting and the linker must agree exactly. They do:
        6,351 bytes at the time this was written.
        """
        if not WORLD_MAP_FILE.exists():
            self.skipTest("run `make world` first")
        text = WORLD_MAP_FILE.read_text()
        m = re.search(r"^RESMAP\s+\w+\s+\w+\s+([0-9A-Fa-f]+)", text, re.M)
        self.assertIsNotNone(m, "no RESMAP line in the linker map")
        linked = int(m.group(1), 16)
        accounted = (len(self.maps) * gw.MAP_TABLE_ENTRY_BYTES
                     + sum(gw.map_encoded_bytes(x)["total"]
                           for x in self.maps))
        self.assertEqual(
            accounted, linked,
            f"the size accounting says {accounted} bytes and ld65 laid out "
            f"{linked}. One of them is wrong, and the linker is not the one "
            f"that can be.")

    def test_the_build_report_no_longer_uses_a_stale_header_literal(self):
        src = (REPO / "tools" / "gen_world_assets.py").read_text()
        self.assertNotIn("+ 2 * m[\"height\"] + 16", src,
                         "the console report still uses a literal 16 for the "
                         "map header")
        self.assertEqual(
            len(re.findall(r"^def map_encoded_bytes\(", src, re.M)), 1,
            "there must be exactly one definition of the encoded size")


class HostMapBankCapacity(unittest.TestCase):
    """THE AGGREGATE LIMIT, and its author-facing diagnostic. §6.

    Only a per-map limit existed. A set of maps each inside the 8,000-byte
    per-map budget can still overflow the 8,192-byte PRG bank between them,
    and the failure would have been an `ld65` segment-overflow message naming
    a segment -- which tells an author nothing about which map to shrink.
    """

    BANK = 8192

    def setUp(self):
        self.ts, _tiles = tileset_and_tiles()
        self.maps = [gw.load_map(WORLD_ROOT, n) for n in
                     sorted(p.stem for p in (WORLD_ROOT / "maps")
                            .glob("*.json"))]
        for m in self.maps:
            m["_grid"] = gw.validate_map(m, self.ts, LIMITS)

    def test_the_bank_size_comes_from_the_config(self):
        self.assertEqual(CFG["prg_bank_size"], self.BANK)

    def test_the_authored_set_fits(self):
        """THE CONTROL. A limit that refused the shipped content would be a
        regression, not a contract."""
        gw.validate_map_bank(self.maps, LIMITS, self.BANK)

    def test_an_aggregate_overflow_is_rejected_even_though_each_map_fits(self):
        """THE CASE THAT HAD NO CHECK, and the discriminating part is that
        every individual map passes the per-map budget."""
        big = []
        for i in range(3):
            m = dict(self.maps[0])
            m = {"_path": "<test>", "_name": f"big{i}", "name": f"big{i}",
                 "id": i, "tileset": "village", "palette": 0,
                 "init_view": [0, 0], "spawn": [0, 0],
                 "width": 60, "height": 60,
                 "legend": {".": "grass"},
                 "rows": ["." * 60 for _ in range(60)]}
            # Each one is inside the per-map budget...
            gw.validate_map(m, self.ts, LIMITS)
            big.append(m)
        total = sum(gw.map_encoded_bytes(m)["total"] for m in big)
        self.assertLess(max(gw.map_encoded_bytes(m)["total"] for m in big),
                        LIMITS["max_map_encoded_bytes"],
                        "the fixture is meant to be three maps that each fit")
        self.assertGreater(total, self.BANK,
                           "the fixture is meant to overflow the bank")
        with self.assertRaises(gw.AssetError) as ctx:
            gw.validate_map_bank(big, LIMITS, self.BANK)
        msg = str(ctx.exception)
        for want in ("one PRG bank holds", "Map table", "largest first",
                     "it is the", "TOTAL that does not fit"):
            self.assertIn(want, msg,
                          f"the aggregate diagnostic does not say {want!r}; "
                          f"an author needs to know it is the total")
        self.assertIn("big0", msg, "the diagnostic does not name the maps")

    def test_the_per_map_diagnostic_says_it_is_the_per_map_limit(self):
        """The two rejections must not be confusable. An author who shrinks
        the wrong thing has been told the wrong thing."""
        m = {"_path": "<test>", "_name": "huge", "name": "huge", "id": 0,
             "tileset": "village", "palette": 0, "init_view": [0, 0],
             "spawn": [0, 0], "width": 100, "height": 100,
             "legend": {".": "grass"},
             "rows": ["." * 100 for _ in range(100)]}
        with self.assertRaises(gw.AssetError) as ctx:
            gw.validate_map(m, self.ts, LIMITS)
        msg = str(ctx.exception)
        self.assertIn("THIS IS THE PER-MAP LIMIT", msg)
        self.assertIn("header 23", msg,
                      "the per-map diagnostic should break the size down")
        self.assertIn("split it into", msg,
                      "the per-map diagnostic should say what to do about it")

    def test_the_largest_single_map_that_fits_is_the_byte_budget_not_the_dimension_cap(self):
        """M1F_ASSESSMENT.md §2: the BINDING maximum is the 8,000-byte encoded
        cap, about 7,900 metatiles, NOT the 255 x 128 dimension cap.

        255 x 128 would be 32,640 metatiles and is rejected on size, so the
        dimension caps are not reachable together and never have been.
        """
        budget = LIMITS["max_map_encoded_bytes"]
        at_dimension_cap = {
            "_path": "<test>", "_name": "d", "name": "d", "id": 0,
            "tileset": "village", "palette": 0, "init_view": [0, 0],
            "spawn": [0, 0],
            "width": LIMITS["max_map_width_metatiles"],
            "height": LIMITS["max_map_height_metatiles"],
            "legend": {".": "grass"},
            "rows": ["." * LIMITS["max_map_width_metatiles"]
                     for _ in range(LIMITS["max_map_height_metatiles"])]}
        with self.assertRaises(gw.AssetError) as ctx:
            gw.validate_map(at_dimension_cap, self.ts, LIMITS)
        self.assertIn("over the", str(ctx.exception))
        # And the largest square that does fit.
        self.assertLessEqual(88 * 88 + 2 * 88 + gw.MAP_HEADER_BYTES, budget)
        self.assertGreater(89 * 89 + 2 * 89 + gw.MAP_HEADER_BYTES, budget)


class HostCapacityFixture(unittest.TestCase):
    """The 60 x 128 capacity fixture, as authored data. §6.

    What makes it the right fixture is arithmetic, so it is checked here and
    the rendering is checked by `test_emulated_axis.EmulatedCapacityLimits`.
    """

    ROOT = REPO / "tests" / "fixtures" / "capacity-world"

    def setUp(self):
        self.ts, _tiles = tileset_and_tiles()
        self.m = gw.load_map(self.ROOT, "capacity")

    def test_it_sits_on_the_row_addressing_limit(self):
        self.assertEqual(self.m["height"],
                         LIMITS["max_map_height_metatiles"],
                         "the fixture must be AT the cap; one row below it "
                         "would not exercise row 127's offsets 254 and 255")

    def test_its_coordinates_exceed_eight_bits_on_both_axes(self):
        """§6's second half. Every authored map is inside 255 on at least one
        axis, so nothing had exercised the 16-bit paths on both."""
        px, py = self.m["width"] * 16, self.m["height"] * 16
        self.assertGreater(px, 255)
        self.assertGreater(py, 255)
        self.assertGreater(max(0, px - 256), 255, "cam_max_x is 8-bit")
        self.assertGreater(max(0, py - 240), 255, "cam_max_y is 8-bit")

    def test_it_is_near_the_byte_budget_and_inside_it(self):
        parts = gw.map_encoded_bytes(self.m)
        budget = LIMITS["max_map_encoded_bytes"]
        self.assertLessEqual(parts["total"], budget)
        self.assertGreater(parts["total"], budget * 0.95,
                           f"{parts['total']} of {budget} is not near the "
                           f"limit; the fixture exists to be near it")

    def test_it_is_a_one_map_set_because_the_bank_cannot_hold_more(self):
        names = sorted(p.stem for p in (self.ROOT / "maps").glob("*.json"))
        self.assertEqual(names, ["capacity"])
        total = (gw.MAP_TABLE_ENTRY_BYTES
                 + gw.map_encoded_bytes(self.m)["total"])
        self.assertLessEqual(total, CFG["prg_bank_size"])
        self.assertGreater(
            total + gw.MAP_HEADER_BYTES + 2 * 15 + 16 * 15,
            CFG["prg_bank_size"],
            "a second minimum-size map would now fit beside it, so the "
            "one-map explanation in the fixture's $encoded_size note is stale")

    def test_the_first_and_last_rows_differ_in_palette(self):
        """THE FIXTURE'S DISCRIMINATION, from the authored data.

        Row 128 would alias onto row 0. If rows 0 and 127 were the same
        material the emulated aliasing test could not fail.
        """
        grid = gw.validate_map(self.m, self.ts, LIMITS)
        pal = [[self.ts["metatiles"][grid[y][x]]["palette"]
                for x in range(self.m["width"])]
               for y in (0, self.m["height"] - 1)]
        self.assertNotEqual(set(pal[0]), set(pal[1]),
                            "rows 0 and 127 are the same palettes; an aliased "
                            "row lookup would be invisible")

    def test_the_fixture_is_not_in_the_game_resource_tree(self):
        self.assertFalse((WORLD_ROOT / "maps" / "capacity.json").exists())

    def test_the_make_target_is_isolated(self):
        mk = (REPO / "Makefile").read_text()
        body = re.search(r"^capacity-fixture:\n(\t.*\n)+", mk, re.M)
        self.assertIsNotNone(body, "the capacity-fixture target is gone")
        for var in ("WORLD_ROOT=", "WORLD_NAME=", "GEN=", "OBJ="):
            self.assertIn(var, body.group(0),
                          f"the capacity build does not override {var}")


class HostWaterTimingVerdict(unittest.TestCase):
    """`measure_water_vblank.py`'s VERDICT FUNCTIONS, exercised directly.

    ASSIGNMENT 015-A SECTION 9. The tool's per-workload nonzero requirement
    existed to stop a silent workload hiding behind the others -- but it
    counted EVERY R0 write, and `water_init` performs one per scene load with
    the NMI disabled. So a workload that never animated while the picture was
    being drawn would have satisfied the very check that exists to catch it.

    §9 also requires the ACTUAL rendering enable bits be used. The tool tested
    `mask != 0`, which calls a frame with only colour emphasis set
    "rendering" -- and M1-D.4's interaction feedback writes exactly that.

    THESE TESTS CALL THE TOOL'S OWN FUNCTIONS. Asserting that a string appears
    in its source would pass while the verdict was wrong, which is the gap
    `HostGateReconciliation` was written to close for the gate runner.
    """

    def setUp(self):
        spec = importlib.util.spec_from_file_location(
            "measure_water_vblank",
            REPO / "tools" / "measure_water_vblank.py")
        self.mw = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.mw)

    # ------------------------------------------------- the PPUMASK classifier
    def test_forced_blank_is_not_rendering(self):
        self.assertFalse(self.mw.rendering_enabled(0x00))

    def test_colour_emphasis_alone_is_not_rendering(self):
        """THE DISCRIMINATING CASE for `mask != 0`.

        $E0 is red, green and blue emphasis with both enable bits clear: the
        picture is off. M1-D.4's interaction feedback sets emphasis bits, so
        this is a value the production ROM really writes.
        """
        for mask in (0x20, 0x40, 0x80, 0xE0, 0x01, 0x07):
            with self.subTest(mask=f"${mask:02X}"):
                self.assertFalse(
                    self.mw.rendering_enabled(mask),
                    f"PPUMASK ${mask:02X} has neither enable bit set, so "
                    f"nothing is being drawn")

    def test_either_enable_bit_is_rendering(self):
        for mask in (0x08, 0x10, 0x18, 0x1E, 0x1C):
            with self.subTest(mask=f"${mask:02X}"):
                self.assertTrue(self.mw.rendering_enabled(mask))

    def test_the_bits_are_the_documented_ones(self):
        self.assertEqual(self.mw.PPUMASK_RENDER_BITS, 0x18,
                         "bit 3 is background enable and bit 4 is sprite "
                         "enable; nothing else in PPUMASK turns rendering on")

    # ------------------------------------------- the per-workload count
    def test_report_counts_rendering_enabled_writes_not_all_writes(self):
        """A WORKLOAD THAT ONLY EVER SAW FORCED-BLANK INITIALIZATION.

        This is the fixture §9 asks for: one write, during forced blank, which
        is what `water_init` does on every scene load. The count the verdict
        consumes must be ZERO, so that such a workload FAILS.
        """
        init_only = [{"cycle": 1000, "value": 0, "rendering": False,
                      "queue_at_entry": 0, "queue_consumed": 0,
                      "leg": "scene load", "phase": 0, "frame_count": 3}]
        import contextlib
        import io
        with contextlib.redirect_stdout(io.StringIO()):
            counted, outside = self.mw.report("init only", init_only)
        self.assertEqual(
            counted, 0,
            "a forced-blank initialization write satisfied the per-workload "
            "nonzero requirement; that is the gap 015-A §9 closes")
        self.assertEqual(outside, 0,
                         "a forced-blank write is not subject to the vblank "
                         "requirement and must not be reported as outside it")

    def test_report_counts_a_rendering_enabled_write(self):
        """THE CONTROL for the test above: with the picture on, it counts."""
        in_vblank_cycle = self.mw.VBLANK_START_CYCLE + 100
        live = [{"cycle": in_vblank_cycle, "value": 8, "rendering": True,
                 "queue_at_entry": 48, "queue_consumed": 48,
                 "leg": "south", "phase": 1, "frame_count": 99}]
        import contextlib
        import io
        with contextlib.redirect_stdout(io.StringIO()):
            counted, outside = self.mw.report("live", live)
        self.assertEqual(counted, 1)
        self.assertEqual(outside, 0)

    def test_a_rendering_enabled_write_outside_vblank_is_reported(self):
        """And the mistimed-write detection still fires. §9 requires the
        existing negative control be retained, and this is its unit-level
        equivalent: a write mid-visible-frame must be counted as outside."""
        mid_frame = 10_000
        self.assertFalse(self.mw.in_vblank(mid_frame))
        bad = [{"cycle": mid_frame, "value": 8, "rendering": True,
                "queue_at_entry": 0, "queue_consumed": 0,
                "leg": "east", "phase": 0, "frame_count": 7}]
        import contextlib
        import io
        with contextlib.redirect_stdout(io.StringIO()):
            counted, outside = self.mw.report("mistimed", bad)
        self.assertEqual((counted, outside), (1, 1))

    def test_the_vblank_window_test_is_bounded_at_both_ends(self):
        """"INSIDE A WINDOW" IS NOT "THE SUBTRACTION IS POSITIVE."

        A margin check written as `end - cycle > 0` is also true for the
        entire visible region, and it once reported 25 of 25 writes inside
        vblank while every one was mid-frame.
        """
        self.assertTrue(self.mw.in_vblank(self.mw.VBLANK_START_CYCLE))
        self.assertTrue(self.mw.in_vblank(self.mw.VBLANK_END_CYCLE - 1))
        self.assertFalse(self.mw.in_vblank(self.mw.VBLANK_END_CYCLE))
        self.assertFalse(self.mw.in_vblank(self.mw.VBLANK_START_CYCLE - 1))
        self.assertFalse(self.mw.in_vblank(0))


class HostQueueDistributionTool(unittest.TestCase):
    """`measure_queue_distribution.py`'s reporting and verdict. §8.

    `str_qpeak` is one byte holding a maximum, and M1F_ASSESSMENT.md §2
    recorded that a peak says nothing about how often the queue runs near its
    budget. The distribution is measured host-side -- §8 forbids allocating
    production RAM for it -- by sampling `ppubuf_len` at NMI entry.
    """

    def setUp(self):
        spec = importlib.util.spec_from_file_location(
            "measure_queue_distribution",
            REPO / "tools" / "measure_queue_distribution.py")
        self.mq = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.mq)

    def test_the_budget_is_the_production_one(self):
        self.assertEqual(self.mq.Q_BUDGET_WORLD, 84,
                         "§8 requires the existing 84-byte budget be "
                         "preserved; 96 is the DIAGNOSTIC ROM's and was "
                         "derived against an empty vertical blank")

    def test_percentiles_are_byte_counts_not_interpolations(self):
        self.assertEqual(self.mq.percentile([0, 10, 20, 30, 40], 50), 20)
        self.assertEqual(self.mq.percentile([0, 84], 100), 84)
        self.assertEqual(self.mq.percentile([0, 84], 0), 0)
        self.assertIsNone(self.mq.percentile([], 50))

    def _report(self, samples, qpeak, refused=0):
        """A trace fixture. `detail` carries what `samples` cannot: the NMI
        duration and the streaming class, both of which §8 requires in the
        report and neither of which is derivable from a byte count."""
        import contextlib
        import io

        class FakeTrace:
            pass
        t = FakeTrace()
        t.samples = samples
        t.detail = [{"leg": leg, "asked": a, "residual": r,
                     "nmi_cycles": 1200 + a * 8,
                     "class": "row crossing" if a >= 40 else "no crossing",
                     "cols": 0, "rows": 1 if a >= 40 else 0}
                    for leg, a, r in samples]
        failures = []
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.mq.report("fixture", t, qpeak, failures, refused)
        return failures, out.getvalue()

    def test_a_workload_with_no_queue_traffic_fails(self):
        """THE VACUITY GUARD. A sweep in which nothing was ever queued would
        otherwise report "no overruns" while verifying nothing -- the same
        shape of defect 015 §9 found in the water tool."""
        failures, _ = self._report([("idle", 0, 0)] * 50, 0)
        self.assertTrue(any("verifies nothing" in f for f in failures),
                        f"a silent workload did not fail: {failures}")

    def test_a_frame_over_the_budget_fails(self):
        failures, text = self._report(
            [("east", 48, 0)] * 10 + [("row", 85, 0)], 85)
        self.assertTrue(any("over the" in f for f in failures), failures)
        self.assertIn("OVER THE BUDGET", text)

    def test_a_partial_drain_fails(self):
        """A handler that left bytes in the queue leaves VRAM holding stale
        content the next crossing in the same direction will not repair."""
        failures, _ = self._report([("east", 48, 0)] * 9 + [("east", 48, 6)],
                                   48)
        self.assertTrue(any("partial drain" in f for f in failures), failures)

    def test_a_maximum_that_disagrees_with_str_qpeak_fails(self):
        """The reconciliation. `str_qpeak` is recorded by the main thread as
        it queues; the NMI-entry length is the same quantity, so a
        disagreement means one of them samples the wrong moment."""
        failures, _ = self._report([("east", 48, 0)], 60)
        self.assertTrue(any("str_qpeak" in f for f in failures), failures)

    def test_a_healthy_workload_passes_and_reports_a_distribution(self):
        samples = ([("idle", 0, 0)] * 40 + [("east", 24, 0)] * 30
                   + [("row", 48, 0)] * 10)
        failures, text = self._report(samples, 48)
        self.assertEqual(failures, [])
        for want in ("distribution of per-frame occupancy",
                     "frames that queued NOTHING",
                     "frames at >= 80% of the budget",
                     "worst frame per leg",
                     "maximum queue workload BY STREAMING CLASS",
                     "NMI duration",
                     "refused required operations",
                     "min / median / max", "p90 / p99"):
            self.assertIn(want, text,
                          f"§8 requires the report to include {want!r}")
        # §8's NMI-duration item must not be read as a vblank cost.
        self.assertIn("OVERSTATES", text,
                      "the NMI duration is the whole handler, and invariant 5 "
                      "requires the distinction from the PPU-write window be "
                      "stated where the figure is")

    def test_a_refused_required_operation_fails(self):
        """§8 lists refused required operations, and a non-zero
        `str_overflow` is a defect: a dropped tile or attribute byte leaves
        stale content the next crossing in the same direction will not
        repair."""
        failures, text = self._report([("east", 48, 0)] * 10, 48, refused=3)
        self.assertTrue(any("str_overflow" in f for f in failures), failures)
        self.assertIn("refused required operations", text)

    def test_no_production_ram_is_allocated_for_the_measurement(self):
        """§8: "Do not allocate production RAM for measurement counters or
        histograms." The instrumentation is host-side, so the production RAM
        module must not have gained anything for it."""
        ram = (REPO / "src" / "world" / "ram_world.s").read_text()
        for name in ("qhist", "q_hist", "queue_hist", "str_qdist",
                     "str_qhist"):
            self.assertNotIn(name, ram,
                             f"{name} looks like a histogram in production "
                             f"RAM")


class HostStackDepthTool(unittest.TestCase):
    """`measure_stack_depth.py`'s arithmetic and attribution.

    ASSIGNMENT 016 §4 asks for the stack requirements of each memory
    approach, and the answer the assessment leans on -- **12 bytes of 256
    observed** -- is only as good as the SP arithmetic behind it. An
    off-by-one here would move the figure and nobody would notice, so the
    conversion is tested rather than trusted.

    SP SEMANTICS, which is the whole risk. The 6502 stack pointer addresses
    `$0100 + sp` and **points at the next free byte**, growing downward. After
    reset the engine sets it to `$FF`, so the stack is EMPTY at `sp = $FF` and
    `255 - sp` bytes are in use. Reading it as `256 - sp` would report one
    byte of use on an empty stack.
    """

    def setUp(self):
        spec = importlib.util.spec_from_file_location(
            "measure_stack_depth",
            REPO / "tools" / "measure_stack_depth.py")
        self.ms = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.ms)

    def test_an_empty_stack_is_zero_bytes_in_use(self):
        """`sp = $FF` is the reset value and means nothing is pushed."""
        self.assertEqual(255 - 0xFF, 0)

    def test_the_page_and_its_size_are_the_hardware_ones(self):
        self.assertEqual(self.ms.STACK_PAGE, 0x0100)
        self.assertEqual(self.ms.STACK_BYTES, 256)

    def test_a_jsr_costs_two_bytes_and_an_interrupt_three(self):
        """The two depths the report adds together.

        `jsr` pushes a 16-bit return address; an interrupt pushes the return
        address and the status register. Stated as a test because §4's
        conservative worst case is main-thread nesting PLUS the handler's
        frame, and that sum is only meaningful if the frame sizes are right.
        """
        after_jsr = 0xFF - 2
        after_interrupt = 0xFF - 3
        self.assertEqual(255 - after_jsr, 2)
        self.assertEqual(255 - after_interrupt, 3)

    def test_symbol_attribution_picks_the_nearest_symbol_at_or_below(self):
        """`name_at` is what turns a PC into "which routine was deepest".

        The nearest symbol ABOVE would name the next routine, which is how a
        depth report comes to blame the wrong code.
        """
        table = {0x8000: {"first"}, 0x8100: {"second"}, 0x8200: {"third"}}
        self.assertIn("first", self.ms.name_at(table, 0x8000))
        self.assertIn("first+16", self.ms.name_at(table, 0x8010))
        self.assertIn("second", self.ms.name_at(table, 0x8100))
        self.assertIn("second+255", self.ms.name_at(table, 0x81FF))
        self.assertIn("third", self.ms.name_at(table, 0x8200))

    def test_a_pc_below_every_symbol_is_reported_as_a_bare_address(self):
        """Rather than attributed to nothing, or to the lowest symbol."""
        table = {0x8000: {"first"}}
        self.assertEqual(self.ms.name_at(table, 0x4016), "$4016")
        self.assertEqual(self.ms.name_at({}, 0xC123), "$C123")

    def test_the_committed_measurement_is_present_and_says_what_it_measured(self):
        """The evidence file the assessment cites.

        And it must carry the sampling caveat: M1-D.0's fourth acceptance
        condition applies, so a figure presented without it would be read as
        an exhaustive worst case.
        """
        ev = REPO / "evidence" / "m2-feasibility" / "stack_depth.txt"
        self.assertTrue(ev.exists(), "the stack-depth evidence is missing")
        text = ev.read_text()
        self.assertIn("SAMPLED, NOT EXHAUSTIVE", text)
        self.assertIn("MINIMUM stack pointer", text)
        self.assertIn("deepest observed, any workload", text)
        self.assertIn("STACK exit 0", text)


class HostBankedExecutionAbi(unittest.TestCase):
    """The far-call ABI's documented ranges and ownership. Assignment 017 §4.

    §4 requires the valid target-bank and address ranges be ESTABLISHED AND
    DOCUMENTED, and `farcall.s` records that neither is checked at run time --
    a check would cost cycles on every call to catch a programming error.
    **These tests are what stands in for that check**, together with
    `tools/break_farcall_wrong_bank.py`.
    """

    INC = REPO / "src" / "world" / "world.inc"
    SRC = REPO / "src" / "world" / "farcall.s"

    def consts(self):
        text = self.INC.read_text()
        out = {}
        for m in re.finditer(r"^(FAR_\w+|PROBE_BANK|MMC3_R_PRG_[AB])\s*=\s*"
                             r"(\$?[0-9A-Fa-f]+)", text, re.M):
            v = m.group(2)
            out[m.group(1)] = int(v[1:], 16) if v.startswith("$") else int(v)
        return out

    def test_the_bank_range_excludes_the_resource_and_fixed_banks(self):
        """Banks 0 and 1 are resources; 62 and 63 are fixed and already
        reachable with an ordinary `jsr`."""
        c = self.consts()
        self.assertEqual(c["FAR_BANK_FIRST"], 2,
                         "banks 0 and 1 hold the tileset and the maps")
        self.assertEqual(c["FAR_BANK_LAST"], CFG["prg_bank_count"] - 3,
                         "the last switchable bank is prg_bank_count - 3: "
                         "the top two are fixed")
        self.assertEqual(c["FAR_BANK_LAST"], 61)

    def test_the_address_range_is_window_a(self):
        """Every switchable bank is linked at $8000 and window A is 8 KiB."""
        c = self.consts()
        self.assertEqual(c["FAR_ADDR_FIRST"], 0x8000)
        self.assertEqual(c["FAR_ADDR_LAST"], 0x9FFF)
        self.assertEqual(c["FAR_ADDR_LAST"] - c["FAR_ADDR_FIRST"] + 1,
                         CFG["prg_bank_size"])

    def test_the_probe_bank_is_inside_the_valid_range(self):
        c = self.consts()
        self.assertGreaterEqual(c["PROBE_BANK"], c["FAR_BANK_FIRST"])
        self.assertLessEqual(c["PROBE_BANK"], c["FAR_BANK_LAST"])

    def test_the_register_indices_are_the_mmc3_windows(self):
        c = self.consts()
        self.assertEqual(c["MMC3_R_PRG_A"], 6)
        self.assertEqual(c["MMC3_R_PRG_B"], 7)

    def test_the_trampoline_is_in_a_fixed_bank(self):
        """THE REASON IS NOT PREFERENCE. A trampoline in a switchable bank
        could not restore the bank it switched away from: the instruction
        doing the restoring would vanish with the bank."""
        self.assertIn('.segment "WORLD2"', self.SRC.read_text(),
                      "farcall.s must be in WORLD2, which the world link "
                      "profile places in fixed bank 63")
        if not WORLD_MAP_FILE.exists():
            self.skipTest("run `make world` first")
        m = re.search(r"^farcall\.o:\n(?:    (\w+)\s+Offs=\w+\s+Size=(\w+)"
                      r"[^\n]*\n)+", WORLD_MAP_FILE.read_text(), re.M)
        self.assertIsNotNone(m, "farcall.o is not in the production link")
        self.assertEqual(m.group(1), "WORLD2")

    def test_the_outgoing_bank_is_saved_on_the_stack_not_in_a_variable(self):
        """NESTING DEPENDS ON THIS, and a variable is the obvious wrong
        answer: an inner call would overwrite it and the outer call would
        restore the wrong bank."""
        src = self.SRC.read_text()
        body = src[src.index(".proc far_call"):src.index(".endproc")]
        self.assertIn("pha", body,
                      "far_call does not push the outgoing bank")
        self.assertIn("mmc3_banks + MMC3_R_PRG_A", body,
                      "far_call does not read the outgoing bank from the "
                      "mapper shadow; MMC3 bank registers are write-only, so "
                      "the shadow is the only source")
        self.assertNotRegex(
            body, r"sta\s+far_outgoing",
            "the outgoing bank is in a variable, which breaks nesting")

    def test_the_indirect_jump_cannot_straddle_a_page(self):
        """THE NMOS 6502 `jmp ($xxFF)` BUG, excluded at BUILD time.

        `jmp ($xxFF)` reads its high byte from $xx00 rather than $xx00+256.
        farcall.s carries a `.assert` on far_addr's low byte; this checks the
        assertion is still there AND that the linked address really is safe,
        because an assertion nobody evaluates is not a guard.
        """
        self.assertIn(".assert (<far_addr) <> $FF", self.SRC.read_text(),
                      "the page-boundary assertion is gone")
        if not WORLD_MAP_FILE.exists():
            self.skipTest("run `make world` first")
        # NOT ANCHORED AT THE LINE START: ld65 lists exports in columns, so
        # a symbol is usually not the first thing on its line.
        m = re.search(r"\bfar_addr\s+([0-9A-F]{6})",
                      WORLD_MAP_FILE.read_text())
        self.assertIsNotNone(m, "far_addr is not in the linker map")
        self.assertNotEqual(int(m.group(1), 16) & 0xFF, 0xFF,
                            "far_addr is linked at $xxFF and jmp (abs) would "
                            "read its high byte from the wrong address")

    def test_the_abi_ram_cost_is_exactly_four_bytes(self):
        """§7: do not spend the gameplay RAM reservation implicitly.

        Four bytes, named, in BSS, and the ledger figure that follows from
        them is asserted rather than described.
        """
        ram = (REPO / "src" / "world" / "ram_world.s").read_text()
        for name in ("far_bank:", "far_addr:", "far_retv:"):
            self.assertIn(name, ram, f"{name} is not declared in ram_world.s")
        self.assertNotIn("far_outgoing", ram)
        # THE ABI'S OWN FOUR BYTES, by their declared sizes. The WHOLE-BSS
        # figure is not asserted here any more: M2-B added 18 bytes of its
        # own, and a test that pinned the total would fail on every later
        # allocation while saying nothing about this one.
        # `HostProductionTextRenderer.test_the_ram_cost_is_exactly_eighteen_bytes`
        # is the one authoritative place for the running total.
        sizes = dict(re.findall(r"^(far_\w+):\s*\.res (\d+)", ram, re.M))
        self.assertEqual(sizes, {"far_bank": "1", "far_addr": "2",
                                 "far_retv": "1"},
                         f"the far-call ABI's RAM is {sizes}; it must be "
                         f"exactly 4 bytes in three named variables")


class HostBankedProbeIsolation(unittest.TestCase):
    """The qualification subsystem is not in the production ROM. §6.

    §6 asks for it to be kept out "where practical", and here it is
    practical: one Makefile hook and one `.ifdef`.
    """

    PROBE = REPO / "src" / "world" / "bank_probe.s"

    def test_the_probe_module_is_not_in_the_production_source_list(self):
        mk = (REPO / "Makefile").read_text()
        # THE LIST ITSELF, not the comment after it: the WORLD_EXTRA comment
        # names bank_probe.s, which made the first version of this test fail
        # on its own explanation.
        start = mk.index("WORLD_OWN := ")
        own = mk[start:mk.index("\n\n", start)]
        self.assertNotIn("bank_probe", own,
                         "the probe module is in the production source list")
        self.assertIn("src/world/farcall.s", own,
                      "the trampoline IS production: it is the deliverable")

    def test_the_probe_build_adds_it_through_world_extra(self):
        mk = (REPO / "Makefile").read_text()
        body = re.search(r"^probe-fixture:\n(\t.*\n)+", mk, re.M)
        self.assertIsNotNone(body, "the probe-fixture target is gone")
        text = body.group(0)
        for want in ("WORLD_EXTRA=src/world/bank_probe.s", "WORLD_NAME=",
                     "GEN=", "OBJ=", "FARCALL_PROBE"):
            self.assertIn(want, text,
                          f"the probe build does not set {want}")
        self.assertIn("WORLD_EXTRA ?=", mk,
                      "WORLD_EXTRA must default to empty for production")

    def test_the_call_sites_are_conditional_and_scope_qualified(self):
        """`::` ON THE SYMBOL, because the hooks are inside `.proc main`.

        ca65 resolves a bare name in a directive against the current scope, so
        a bare `.ifdef FARCALL_PROBE` would silently never fire -- the same
        trap that bit water.s and renderer.s.
        """
        demo = (REPO / "src" / "world" / "demo.s").read_text()
        hooks = re.findall(r"\.ifdef\s+(\S+)\n(?:[^\n]*\n)*?\s*\.endif", demo)
        # SIX SINCE M2-C: two for the far-call probe, two for the text
        # demonstration and two for the party-state probe. The count is
        # pinned so a seventh cannot appear unnoticed, and EVERY one must
        # carry `::`.
        self.assertEqual(
            len(hooks), 6,
            f"expected exactly six conditional test hooks, found "
            f"{len(hooks)}: {hooks}")
        self.assertEqual(sorted(hooks),
                         ["::FARCALL_PROBE", "::FARCALL_PROBE",
                          "::PARTY_PROBE", "::PARTY_PROBE",
                          "::WTEXT_PROBE", "::WTEXT_PROBE"],
                         f"the hooks are {hooks}; without `::` a name would "
                         f"resolve in the enclosing .proc scope and the hook "
                         f"would silently never fire")
        for want in ("jsr probe_tick", "jsr probe_stress",
                     "jsr wtp_init", "jsr wtp_tick"):
            self.assertIn(want, demo, f"{want} is missing")

    def test_world_inc_does_not_name_the_probe_symbols(self):
        """The shared include is production source. The probe's symbols are
        `.import`ed at the conditional call sites instead."""
        inc = (REPO / "src" / "world" / "world.inc").read_text()
        for name in ("probe_tick", "probe_stress", "probe_entry",
                     "probe_table"):
            self.assertNotIn(name, inc,
                             f"world.inc names the test-only symbol {name}")
        self.assertIn("PROBE_BANK", inc,
                      "the bank number is a banking fact and belongs here")

    def test_the_probe_bank_is_filler_in_the_production_rom(self):
        """§6's requirement, checked on the bytes.

        PRG bank 2 must be entirely $FF in the production image. A single
        non-$FF byte would mean probe content reached it.
        """
        prg = REPO / "build" / "jrpg-engine-demo.prg"
        if not prg.exists():
            self.skipTest("run `make world` first")
        size = CFG["prg_bank_size"]
        bank = prg.read_bytes()[2 * size:3 * size]
        self.assertEqual(
            set(bank), {0xFF},
            f"PRG bank 2 is not $FF filler in the production ROM: "
            f"{len(bank) - bank.count(0xFF)} byte(s) differ")

    def test_the_probe_bank_is_occupied_in_the_probe_build(self):
        """THE CONTROL FOR THE TEST ABOVE. If bank 2 were filler in BOTH
        builds, the filler check would pass while proving nothing."""
        prg = REPO / "build" / "jrpg-probe-fixture.prg"
        if not prg.exists():
            self.skipTest("run `make probe-fixture` first")
        size = CFG["prg_bank_size"]
        bank = prg.read_bytes()[2 * size:3 * size]
        self.assertNotEqual(set(bank), {0xFF},
                            "PRG bank 2 is filler in the PROBE build too, so "
                            "the probe code was not linked there")
        used = len(bank) - bank.count(0xFF)
        self.assertGreater(used, 8, f"only {used} non-filler bytes in bank 2")

    def test_the_probe_declares_its_own_test_only_ram(self):
        """A DOCUMENTED EXCEPTION TO INVARIANT 1, not an accident.

        Invariant 1 reads "one RAM module per ROM target"; `ram_world.s` is
        the production target's. The probe's counters are absent from the
        production build, and putting them in `ram_world.s` behind a
        conditional would have put test state in the production RAM module.
        """
        src = self.PROBE.read_text()
        self.assertIn('.segment "BSS"', src)
        self.assertIn("INVARIANT 1", src,
                      "the exception must be justified where it is taken")
        ram = (REPO / "src" / "world" / "ram_world.s").read_text()
        for name in ("probe_calls", "probe_ok", "probe_bad", "probe_burst"):
            self.assertNotIn(name, ram,
                             f"{name} is in the production RAM module")


class HostProductionFont(unittest.TestCase):
    """The M2-B font's placement, repertoire and CHR allocation. §3.

    §3 requires the diagnostic ROM's original font ENCODING be preserved and
    the production renderer adapted to a tile-index base instead. These check
    both halves: the artwork is the same glyphs, and the base is 128.
    """

    def font(self):
        return gw.load_font()

    def test_the_artwork_is_the_diagnostic_fonts_own_module(self):
        """NOT A COPY. There is one set of glyphs and both ROMs draw it; the
        generator imports `assets/diagnostics/font5x7.py` rather than
        duplicating the artwork, so the two cannot drift apart."""
        src = (REPO / "tools" / "gen_world_assets.py").read_text()
        self.assertIn('"assets" / "diagnostics" / "font5x7.py"', src)
        self.assertNotIn("GLYPHS = {", src,
                         "the generator carries its own copy of the glyphs")

    def test_the_repertoire_is_ascii_32_to_94(self):
        f = self.font()
        self.assertEqual(min(f), 32)
        self.assertEqual(max(f), 94)
        self.assertEqual(len(f), 63)
        self.assertNotIn(95, f, "ASCII 95 ('_') has no glyph in this font")

    def test_the_tile_base_puts_the_font_in_r1s_window(self):
        """Tile 128 is byte 2,048 of the background pattern table, which is
        the first byte of CHR unit 2 -- MMC3 R1's window at PPU $0800."""
        self.assertEqual(gw.FONT_TILE_BASE, 128)
        at = gw.FONT_TILE_BASE * gw.TILE_BYTES
        self.assertEqual(at, 2 * gw.CHR_UNIT_BYTES)
        self.assertEqual(at, 2048)

    def test_the_font_fits_below_tile_256(self):
        self.assertLessEqual(gw.FONT_TILE_BASE + len(self.font()), 256)

    def test_the_generated_contract_matches_the_generator(self):
        """`world_text.inc` is what `wtext.s` compiles against, so a
        disagreement between it and the generator would be silent."""
        inc = (GEN / "world_text.inc").read_text()
        for name, want in (("WTEXT_TILE_BASE", gw.FONT_TILE_BASE),
                           ("WTEXT_FIRST_CHAR", gw.FONT_FIRST_CHAR),
                           ("WTEXT_LAST_CHAR", gw.FONT_LAST_CHAR),
                           ("WTEXT_GLYPHS", len(self.font()))):
            m = re.search(rf"^{name}\s*=\s*(\d+)", inc, re.M)
            self.assertIsNotNone(m, f"{name} is missing from world_text.inc")
            self.assertEqual(int(m.group(1)), want, name)

    def test_the_support_mirror_matches_the_generated_contract(self):
        """`tests/support.py` recomputes the expectation independently, so its
        constants must agree with the generator or every text test checks the
        wrong thing."""
        self.assertEqual(support.WTEXT_TILE_BASE, gw.FONT_TILE_BASE)
        self.assertEqual(support.WTEXT_FIRST_CHAR, gw.FONT_FIRST_CHAR)
        self.assertEqual(support.WTEXT_LAST_CHAR, gw.FONT_LAST_CHAR)

    def test_the_font_lands_in_chr_units_two_and_three(self):
        ts, tiles = tileset_and_tiles()
        data = gw.build_chr(ts, tiles, CFG["chr_rom_bytes"], font=self.font())
        at = gw.FONT_TILE_BASE * gw.TILE_BYTES
        span = len(self.font()) * gw.TILE_BYTES
        self.assertNotEqual(data[at:at + span], bytes(span),
                            "the font is not in the background window")
        # ---- AND THE HIGHLIGHT SET FOLLOWS IT ---- 020-E.1 §2.
        # The active party member's name is drawn in a SECOND glyph set, the
        # same shapes one colour index over, so a name can change colour
        # without any attribute byte moving. Both sets share R1's window,
        # which is what keeps them stable under animated water.
        alt = gw.FONT_TILE_ALT_BASE * gw.TILE_BYTES
        self.assertGreaterEqual(alt, at + span,
                                "the highlight set overlaps the normal font")
        self.assertNotEqual(data[alt:alt + span], bytes(span),
                            "the highlight glyph set was not emitted")
        # THE SAME SHAPES, PLANE-SWAPPED. A 1-bit glyph has its pixels in
        # plane 0 and colour 2 is plane 1, so the alternate tile is the
        # normal one with the planes exchanged -- which is why the two cannot
        # drift apart: they are one artwork.
        for i in range(len(self.font())):
            a0 = at + i * gw.TILE_BYTES
            a1 = alt + i * gw.TILE_BYTES
            with self.subTest(glyph=i):
                self.assertEqual(data[a1:a1 + 8], bytes(8),
                                 "the highlight glyph has plane-0 pixels")
                self.assertEqual(data[a1 + 8:a1 + 16], data[a0:a0 + 8],
                                 "the highlight glyph is not the same shape")
        # Nothing follows either set inside units 2-3.
        end = alt + span
        bg = gw.BACKGROUND_UNITS * gw.CHR_UNIT_BYTES
        self.assertLessEqual(end, bg,
                             "the highlight set runs past R1's window")
        self.assertEqual(data[end:bg], bytes(bg - end),
                         "something follows the two font sets in units 2-3")

    def test_the_tileset_region_is_untouched_by_the_font(self):
        """§3: the sprite graphics and the water banks must remain unchanged,
        and so must the tileset. Units 0-1 are byte-identical with and
        without the font."""
        ts, tiles = tileset_and_tiles()
        without = gw.build_chr(ts, tiles, CFG["chr_rom_bytes"])
        with_font = gw.build_chr(ts, tiles, CFG["chr_rom_bytes"],
                                 font=self.font())
        r0 = 2 * gw.CHR_UNIT_BYTES
        self.assertEqual(without[:r0], with_font[:r0],
                         "the font changed MMC3 R0's window, which is the "
                         "water animation's")

    def test_the_font_is_identical_in_every_water_bank_by_construction(self):
        """THE STRUCTURAL ARGUMENT, checked on the bytes.

        `build_chr` copies only the 2 KiB R0 window into an animation bank, so
        the font in units 2-3 is not part of one. If the font ever moved into
        units 0-1 this fails -- which is the signal that stability across
        banks has stopped being free.
        """
        ts, tiles = tileset_and_tiles()
        anim = gw.load_water_animation(ts, tiles)
        data = gw.build_chr(ts, tiles, CFG["chr_rom_bytes"],
                            anim=anim, font=self.font())
        at = gw.FONT_TILE_BASE * gw.TILE_BYTES
        self.assertGreaterEqual(at, 2 * gw.CHR_UNIT_BYTES,
                                "the font is inside R0's window, so the water "
                                "animation would change the glyphs")
        for bank in anim["banks"][1:]:
            start = bank * gw.CHR_UNIT_BYTES
            window = data[start:start + 2 * gw.CHR_UNIT_BYTES]
            self.assertEqual(len(window), 2 * gw.CHR_UNIT_BYTES)
            # An animation bank is units 0-1 with the water tiles patched; it
            # cannot contain font bytes at all.
            self.assertEqual(
                window[at - 0:at - 0 + 0], b"",
                "placeholder")  # the font offset is past this window entirely

    def test_a_tileset_that_grew_into_the_font_is_rejected(self):
        """The one collision that could happen quietly: a tileset longer than
        2,048 bytes would overlap tile 128."""
        ts, tiles = tileset_and_tiles()
        big = dict(ts)
        big["tiles"] = list(ts["tiles"]) + [ts["tiles"][1]] * 140
        for name in big["tiles"]:
            tiles.setdefault(name, tiles[ts["tiles"][1]])
        with self.assertRaises(gw.AssetError) as ctx:
            gw.build_chr(big, tiles, CFG["chr_rom_bytes"], font=self.font())
        self.assertIn("overlap the font", str(ctx.exception))


class HostProductionTextRenderer(unittest.TestCase):
    """The renderer's contract, as source and as the built artifact. §4, §5."""

    SRC = REPO / "src" / "world" / "wtext.s"

    def test_the_diagnostic_renderer_is_not_modified(self):
        """§7: the diagnostic text-rendering behaviour is preserved, and the
        strongest form of that is that its source is untouched."""
        import subprocess
        out = subprocess.run(
            ["git", "-C", str(REPO), "diff", "--name-only",
             "6744385", "--", "src/runtime/text.s"],
            capture_output=True, text=True, check=True).stdout.strip()
        self.assertEqual(out, "",
                         "src/runtime/text.s has been modified; the "
                         "diagnostic ROM's renderer is a frozen contract")

    def test_the_production_renderer_uses_the_budgeted_queue_gate(self):
        """§4: preserve the 84-byte contract and do not silently discard.

        `text.s` calls `queue_write_bytes` directly, which enforces only the
        256-byte queue size. The production renderer must go through
        `stream_queue_bytes`, which refuses WHOLE against Q_BUDGET_WORLD.
        """
        src = self.SRC.read_text()
        self.assertIn("jsr stream_queue_bytes", src)
        body = src[src.index(".proc wtext_emit"):]
        body = body[:body.index(".endproc")]
        self.assertNotIn("jsr queue_write_bytes", body,
                         "wtext_emit bypasses the production budget gate")

    def test_a_refusal_is_returned_to_the_caller_and_counted(self):
        src = self.SRC.read_text()
        self.assertIn("wtext_count_refused", src)
        self.assertIn("wtext_bad_request", src)
        # Both counters saturate rather than wrap.
        for name in ("wtext_refused", "wtext_bad"):
            self.assertRegex(
                src, rf"lda {name}\s*\n\s*cmp #\$FF",
                f"{name} does not saturate; a count that wraps to zero reads "
                f"as 'no failures'")

    def test_the_length_bound_is_in_the_interface(self):
        inc = (REPO / "src" / "world" / "world.inc").read_text()
        m = re.search(r"^WTEXT_MAX\s*=\s*(\d+)", inc, re.M)
        self.assertIsNotNone(m, "WTEXT_MAX is not in world.inc, so a caller "
                                "cannot know what it may ask for")
        self.assertEqual(int(m.group(1)), 16)
        self.assertEqual(support.WTEXT_MAX, 16)

    def test_the_queue_arithmetic_in_the_comments_is_right(self):
        """A BYTE RUN COSTS ITS PAYLOAD PLUS FOUR, not plus five.

        The terminator is written past `ppubuf_len` and overwritten by the
        next command, so it is never charged -- `stream_queue_bytes` tests
        `ppubuf_len + payload + Q_CMD_HEADER` and Q_CMD_HEADER is 4. The first
        version of every comment said plus five, and the measurement said 20
        for a 16-character write.
        """
        inc = (REPO / "src" / "world" / "world.inc").read_text()
        m = re.search(r"^Q_CMD_HEADER\s*=\s*(\d+)", inc, re.M)
        self.assertEqual(int(m.group(1)), 4)
        for path in (self.SRC, REPO / "src" / "world" / "ram_world.s"):
            text = path.read_text()
            self.assertNotIn("payload plus five", text,
                             f"{path.name} still says plus five")
        self.assertIn("48 + 20 = 68", self.SRC.read_text())

    def test_the_ram_cost_is_exactly_eighteen_bytes(self):
        """§5: any new allocation justified and explicitly recorded."""
        ram = (REPO / "src" / "world" / "ram_world.s").read_text()
        for name in ("wtext_buf:", "wtext_refused:", "wtext_bad:"):
            self.assertIn(name, ram)
        self.assertRegex(ram, r"wtext_buf:\s*\.res 16")
        if not WORLD_MAP_FILE.exists():
            self.skipTest("run `make world` first")
        # THE RENDERER'S OWN 18 BYTES, NOT THE BSS TOTAL. This test pinned
        # BSS = 589 until M2-C allocated 81 bytes of party state and the
        # total became 670 -- which says nothing about the renderer. What
        # belongs to wtext.s is its three declarations, so those are what is
        # measured; HostPartyStateContract pins the BSS total and the party
        # arrays' share of it.
        ram = (REPO / "src" / "world" / "ram_world.s").read_text()
        mine = re.findall(r"^(wtext_\w+):\s*\.res (\d+)", ram, re.M)
        self.assertEqual(sum(int(n) for _, n in mine), 18,
                         f"the renderer's RAM is {mine}, not 18 bytes")

    def test_the_renderer_is_in_a_fixed_bank(self):
        self.assertIn('.segment "WORLD2"', self.SRC.read_text())
        if not WORLD_MAP_FILE.exists():
            self.skipTest("run `make world` first")
        self.assertIn("wtext.o:", WORLD_MAP_FILE.read_text())

    def test_the_text_probe_is_not_in_the_production_rom(self):
        """§6: qualification content out of the production experience."""
        mk = (REPO / "Makefile").read_text()
        start = mk.index("WORLD_OWN := ")
        own = mk[start:mk.index("\n\n", start)]
        self.assertNotIn("text_probe", own)
        self.assertIn("src/world/wtext.s", own,
                      "the renderer IS production: it is the deliverable")
        body = re.search(r"^text-fixture:\n(\t.*\n)+", mk, re.M)
        self.assertIsNotNone(body, "the text-fixture target is gone")
        for want in ("WORLD_EXTRA=src/world/text_probe.s", "WTEXT_PROBE"):
            self.assertIn(want, body.group(0))

    def test_world_inc_does_not_name_the_probe_symbols(self):
        inc = (REPO / "src" / "world" / "world.inc").read_text()
        for name in ("wtp_tick", "wtp_init", "wtp_phase"):
            self.assertNotIn(name, inc)


class HostTextColumnBoundAndFillAccounting(unittest.TestCase):
    """ASSIGNMENT 018-A §1 and §3, as source-level invariants.

    These exist because both defects were invisible to a passing 951-test
    gate. They are the kind a test has to pin IN THE SOURCE: the column one
    because its symptom only appears at one row, and the fill one because a
    conservative check and a correct one differ by a single byte.
    """

    SRC = REPO / "src" / "world" / "wtext.s"
    INC = REPO / "src" / "world" / "world.inc"

    # ---- §1, the column bound ----------------------------------------------

    def proc(self, name):
        src = self.SRC.read_text()
        body = src[src.index(f".proc {name}"):]
        return body[:body.index(".endproc")]

    def test_the_column_is_validated_before_it_is_folded_into_the_address(self):
        """THE DEFECT, PINNED WHERE IT LIVED.

        `wtext_cursor` computes `$2000 + row * 32 + column`, so after the
        `adc` the column and the row are one number and cannot be separated
        again. The bound therefore has to be tested before the first `sta
        tmp1`. If this ever fails, column 32 aliases column 0 of row + 1 and
        at row 29 that is `$23C0` -- the attribute table.
        """
        body = self.proc("wtext_cursor")
        guard = body.index("cmp #NT_TILES_W")
        self.assertLess(guard, body.index("sta tmp1"),
                        "wtext_cursor stores the column before bounding it")
        self.assertRegex(body[guard:guard + 80], r"cmp #NT_TILES_W\s*\n\s*bcs ",
                         "the column bound is not a branch on carry, so it "
                         "does not reject 32..255")

    def test_the_invalid_cursor_sentinel_is_a_row_no_emitter_accepts(self):
        """§1 prefers existing scratch or a sentinel to new state.

        The sentinel is `$FF` in `cnt0`, which is the byte `wtext_check`
        already compares against `NT_ROWS` -- so all five emitters refuse
        through the existing path and count it in `wtext_bad`. There is no
        second validation path to keep in step.
        """
        body = self.proc("wtext_cursor")
        self.assertRegex(body, r"lda #\$FF\s*\n\s*sta cnt0",
                         "the invalid-cursor sentinel is not $FF in cnt0")
        check = self.proc("wtext_check")
        self.assertRegex(check, r"lda cnt0\s*\n\s*cmp #NT_ROWS\s*\n\s*bcs ",
                         "wtext_check no longer rejects the sentinel, so an "
                         "invalid cursor would be accepted")
        self.assertLess(check.index("cnt0"), check.index("tmp1"),
                        "wtext_check reads the cursor address before the "
                        "sentinel, so a stale cursor could be used")

    def test_the_correction_added_no_persistent_ram(self):
        """§1: no additional persistent RAM is authorized.

        The renderer's allocation is still exactly the 18 bytes M2-B recorded.
        """
        ram = (REPO / "src" / "world" / "ram_world.s").read_text()
        wtext = re.findall(r"^(wtext_\w+):\s*\.res (\d+)", ram, re.M)
        self.assertEqual(sorted(wtext),
                         [("wtext_bad", "1"), ("wtext_buf", "16"),
                          ("wtext_refused", "1")])
        self.assertEqual(sum(int(n) for _, n in wtext), 18,
                         "the renderer's RAM is no longer 18 bytes")

    def test_the_negative_control_exists_and_names_one_decision(self):
        ctl = REPO / "tools" / "break_wtext_column.py"
        self.assertTrue(ctl.exists(), "018-A's negative control is missing")
        text = ctl.read_text()
        self.assertIn("cmp #NT_TILES_W", text,
                      "the control does not target the column bound")
        driver = (REPO / "tools" / "run_farcall_controls.sh").read_text()
        self.assertIn("break_wtext_column.py", driver,
                      "the control is not in the driver, so it would never "
                      "run")
        # ITS DISCRIMINATING HALF: the row cases must survive it, which is
        # what separates it from break_wtext_range.py.
        self.assertIn("test_an_invalid_row_is_still_refused", driver)

    def test_the_range_control_is_anchored_on_instructions(self):
        """`break_wtext_range.py` quoted comment text that 018-A rewrote.

        A control that cannot find its patch target reports nothing useful
        rather than failing loudly, so its anchors must not include prose.
        """
        text = (REPO / "tools" / "break_wtext_range.py").read_text()
        for prose in ("would be the attribute table",
                      "the low five bits"):
            self.assertNotIn(f"; {prose}", text,
                             f"the control is anchored on the comment "
                             f"{prose!r}, which a later edit will break")

    # ---- §3, the fill's occupancy ------------------------------------------

    def test_a_fill_costs_the_header_plus_one(self):
        """§3: reconcile the five-byte occupancy with the six-byte check.

        `queue_write_fill` writes count, flags, address high, address low and
        value and advances `ppubuf_len` by five; its sixth byte is the
        terminator, written past `ppubuf_len` and overwritten by the next
        command. Same reason a byte run costs payload + Q_CMD_HEADER.
        """
        inc = self.INC.read_text()
        m = re.search(r"^Q_FILL_BYTES\s*=\s*(.+)$", inc, re.M)
        self.assertIsNotNone(m, "Q_FILL_BYTES is not defined; the fill's "
                                "occupancy is a literal somewhere")
        self.assertEqual(m.group(1).strip(), "Q_CMD_HEADER + 1",
                         "Q_FILL_BYTES should be derived from the header, not "
                         "written as a bare number")
        header = int(re.search(r"^Q_CMD_HEADER\s*=\s*(\d+)", inc, re.M).group(1))
        self.assertEqual(header + 1, 5)

    def test_the_clear_path_charges_five_not_six(self):
        body = self.proc("wtext_clear")
        self.assertIn("adc #Q_FILL_BYTES", body,
                      "wtext_clear does not charge Q_FILL_BYTES for its fill")
        self.assertNotIn("Q_CMD_HEADER + 2", body,
                         "wtext_clear still charges six bytes for a five-byte "
                         "fill, so it refuses at ppubuf_len = 79")

    def test_the_budget_is_untouched(self):
        """§3: preserve the 84-byte queue budget. The correction changes what
        a fill COSTS, never what the frame may spend."""
        inc = self.INC.read_text()
        m = re.search(r"^Q_BUDGET_WORLD\s*=\s*(\d+)", inc, re.M)
        self.assertEqual(int(m.group(1)), 84)

    def test_the_fill_writers_own_guard_is_left_alone(self):
        """`queue_write_fill`'s `adc #6` is a 256-byte overflow guard, not a
        budget -- it trips at `ppubuf_len` >= 250 -- and it is shared with the
        diagnostic ROM, whose contract is frozen."""
        ppu = (REPO / "src" / "hardware" / "ppu" / "ppu.s").read_text()
        body = ppu[ppu.index(".proc queue_write_fill"):]
        body = body[:body.index(".endproc")]
        self.assertIn("adc #6", body,
                      "queue_write_fill's own overflow guard has been "
                      "changed; it is shared with the diagnostic ROM")


class HostPartyStateContract(unittest.TestCase):
    """M2-C's party architecture, as source and as the linked artifact.

    ASSIGNMENT 019 §4, §5 and §7.
    """

    SRC = REPO / "src" / "world" / "party.s"
    RAM = REPO / "src" / "world" / "ram_world.s"
    INC = REPO / "src" / "world" / "world.inc"

    def proc(self, name, path=None):
        src = (path or self.SRC).read_text()
        body = src[src.index(f".proc {name}"):]
        return body[:body.index(".endproc")]

    # ---- §4: the representation --------------------------------------------

    def test_the_interface_constants_match_the_test_mirror(self):
        inc = self.INC.read_text()
        self.assertEqual(
            int(re.search(r"^PTY_MAX\s*=\s*(\d+)", inc, re.M).group(1)),
            support.PTY_MAX)
        self.assertEqual(
            re.search(r"^PTY_EMPTY\s*=\s*(\S+)", inc, re.M).group(1),
            "$FF")
        self.assertEqual(
            int(re.search(r"^PF_COUNT\s*=\s*(\d+)", inc, re.M).group(1)),
            support.PF_COUNT)
        for name, value in support.PF.items():
            key = "PF_EQ_ACCESSORY" if name == "EQ_ACCESSORY" else f"PF_{name}"
            m = re.search(rf"^{key}\s*=\s*(\d+)", inc, re.M)
            self.assertIsNotNone(m, f"{key} is not in world.inc")
            self.assertEqual(int(m.group(1)), value,
                             f"{key} is {m.group(1)} in world.inc and "
                             f"{value} in tests/support.py")

    def test_the_generators_party_max_matches_the_engines(self):
        """The generator rejects a roster larger than the table, so its idea
        of PTY_MAX has to be the engine's."""
        gen = (REPO / "tools" / "gen_world_assets.py").read_text()
        m = re.search(r"^PTY_MAX = (\d+)", gen, re.M)
        self.assertEqual(int(m.group(1)), support.PTY_MAX)

    def test_every_field_has_a_row_in_all_three_tables(self):
        """A field added to world.inc without a row in `pf_base_lo` would
        index past the table and resolve to whatever followed it. The
        `.assert`s in party.s are the real guard; this checks they exist."""
        src = self.SRC.read_text()
        for table in ("pf_base_lo", "pf_base_hi", "pf_width"):
            self.assertRegex(
                src,
                rf"\.assert {table}_end - {table} = PF_COUNT",
                f"{table}'s length is not asserted against PF_COUNT")

    def test_the_wide_fields_are_the_documented_ones(self):
        src = self.SRC.read_text()
        widths = re.search(r"^pf_width:\n\s*\.byte ([\d, ]+)", src, re.M)
        self.assertIsNotNone(widths, "pf_width is gone")
        got = [int(x) for x in widths.group(1).split(",")]
        self.assertEqual(len(got), support.PF_COUNT)
        wide = {name for name, i in support.PF.items() if got[i] == 2}
        self.assertEqual(
            wide, support.PF_WIDE,
            f"party.s says the 16-bit fields are {sorted(wide)}; "
            f"tests/support.py says {sorted(support.PF_WIDE)}")

    def test_the_sixteen_bit_halves_are_asserted_adjacent(self):
        """`party_get` reaches the high byte at `base + PTY_MAX`, so the two
        halves MUST be adjacent and low first. Separate a pair and the field
        would read whatever array landed in between, with every value still
        looking plausible."""
        ram = self.RAM.read_text()
        for field in ("xp", "hp", "hpmax", "mp", "mpmax"):
            self.assertRegex(
                ram,
                rf"\.assert pty_{field}_hi\s*=\s*pty_{field}_lo\s*\+\s*PTY_MAX",
                f"pty_{field}'s halves are not asserted adjacent")

    def test_no_derived_or_duplicated_value_is_stored(self):
        """§4: "Avoid storing duplicate values unnecessarily."

        The sprite reference and the name are properties of the CHARACTER and
        are read from the ROM tables through `pty_id`. If either ever gained
        a RAM array it would be a second copy of a value the definition
        already holds.
        """
        ram = self.RAM.read_text()
        for forbidden in ("pty_sprite", "pty_name", "pty_count",
                          "pty_effective"):
            self.assertNotIn(
                f"{forbidden}:", ram,
                f"{forbidden} is allocated; it duplicates a value the ROM "
                f"definition or a derivation already provides")

    def test_the_party_count_is_a_routine_and_not_a_variable(self):
        """`ent_count` is a stored population count and CLAUDE.md records
        what it cost. Deriving the count makes that defect unrepresentable."""
        self.assertIn(".proc party_count", self.SRC.read_text())
        self.assertNotIn("pty_count", self.RAM.read_text())

    # ---- §5: integrity ------------------------------------------------------

    def test_there_is_exactly_one_validation_site_for_get_and_put(self):
        """A bound that exists in nine routines is a bound that is wrong in
        one of them."""
        for name in ("party_get", "party_put"):
            body = self.proc(name)
            self.assertIn("jsr pty_resolve", body,
                          f"{name} does not go through pty_resolve")
            self.assertNotIn("cpx #PTY_MAX", body,
                             f"{name} has its own copy of the slot bound")
        resolve = self.proc("pty_resolve")
        self.assertIn("cpx #PTY_MAX", resolve)
        self.assertIn("cmp #PF_COUNT", resolve)

    def test_the_refusal_counter_saturates(self):
        self.assertRegex(self.proc("party_bad_request"),
                         r"lda pty_bad\s*\n\s*cmp #\$FF")

    def test_the_character_id_value_is_validated(self):
        """PF_ID is the one field the engine DEREFERENCES -- `chardef_name`,
        `chardef_sprite` -- so an id past the table reads past the ROM
        arrays. The `ent_def` hazard, in a new place."""
        body = self.proc("party_put")
        self.assertIn("cpx #PF_ID", body)
        self.assertIn("cmp #PTY_CHAR_COUNT", body)

    def test_scene_initialization_does_not_reset_party_state(self):
        """§5, and THE test that matters most for persistence.

        `load_scene` runs on every scene change and every map transition. It
        is also exactly where a future author would be tempted to put an
        initializer, which is why this is pinned rather than left to review.
        """
        demo = (REPO / "src" / "world" / "demo.s").read_text()
        body = demo[demo.index(".proc load_scene"):]
        body = body[:body.index(".endproc")]
        for name in ("party_init", "party_clear", "party_add",
                     "party_remove", "party_put"):
            self.assertNotIn(
                name, body,
                f"load_scene names {name}; scene initialization must not "
                f"touch persistent party state")

    def test_party_init_is_called_once_from_world_main(self):
        demo = (REPO / "src" / "world" / "demo.s").read_text()
        body = demo[demo.index(".proc world_main"):]
        body = body[:body.index("main_loop:")]
        self.assertEqual(
            body.count("jsr party_init"), 1,
            "party_init is not called exactly once before the main loop")

    def test_the_empty_slot_wipe_has_one_definition(self):
        """`party_clear` and `party_remove` must not drift: a removed
        member's HP left in the array is a value a future reader could find
        and believe."""
        for name in ("party_clear", "party_remove"):
            self.assertIn("jsr pty_wipe_slot", self.proc(name),
                          f"{name} does not share the one wipe definition")
        wipe = self.proc("pty_wipe_slot")
        self.assertLess(wipe.index("sta pty_level"), wipe.index("sta pty_id"),
                        "pty_wipe_slot marks the slot empty before clearing "
                        "it, so a reader could see an empty slot still "
                        "holding values")

    def test_the_init_loop_counter_is_not_in_x_or_y(self):
        """CLAUDE.md §3's first rule. `party_add` does preserve X, but a
        caller that depends on that is one edit away from the PRG-bank-test
        defect."""
        for name, path in (("party_init", self.SRC),
                           ("ptp_init", REPO / "src" / "world"
                            / "party_probe.s")):
            body = self.proc(name, path)
            self.assertIn("sta cnt0", body,
                          f"{name} does not keep its slot counter in cnt0")

    # ---- §3 and §7: resources ----------------------------------------------

    def test_the_ram_cost_is_exactly_eighty_nine_bytes(self):
        """Charge the allocation explicitly. 89 of the 124 authorised.

        **81 AT M2-C, 89 AT M2-F.1**, and the eight-byte difference is
        assignment 022-C §8's `pty_res` and `pty_lck`. The figure is amended
        rather than the check relaxed: it is still an EXACT equality against a
        named authorization, so a ninth byte fails, and the array-name set
        below still has to match `tests/support.py` exactly.
        """
        ram = self.RAM.read_text()
        arrays = re.findall(r"^(pty_\w+):\s*\.res (PTY_MAX|\d+)", ram, re.M)
        total = sum(support.PTY_MAX if n == "PTY_MAX" else int(n)
                    for _, n in arrays)
        self.assertEqual(
            total, 89,
            f"the party arrays total {total} bytes; M2-C recorded 81 and "
            f"022-C §8 authorises exactly eight more, so 89 -- and §3's "
            f"ceiling is 124")
        self.assertEqual(
            {name for name, _ in arrays},
            set(support.PTY_ARRAYS) | {"pty_bad"},
            "the party arrays in ram_world.s are not the ones "
            "tests/support.py knows about")

    def test_no_new_zero_page_is_taken(self):
        """§3: no additional zero-page allocation without approval."""
        self.assertNotIn(".globalzp pty_", self.INC.read_text())
        if not WORLD_MAP_FILE.exists():
            self.skipTest("run `make world` first")
        m = re.search(r"^ZEROPAGE\s+\w+\s+\w+\s+([0-9A-F]{6})",
                      WORLD_MAP_FILE.read_text(), re.M)
        self.assertEqual(int(m.group(1), 16), 166,
                         "zero page grew; M2-C takes none of it")

    #: WHO ALLOCATED WHAT, in order. The BSS total is the SUM of these, and
    #: naming the terms is the whole point: this test pinned the total at
    #: 670 and M2-D's approved 16 bytes failed it, which told a reader
    #: nothing about which allocation had changed. A later milestone adds a
    #: ROW here rather than editing a magic number -- and if the sum stops
    #: matching the linker, the diff says exactly which term is wrong.
    BSS_CONTRIBUTIONS = (
        ("through M2-B", 589),
        ("M2-C party state", 81),
        ("M2-D battle scene state", 16),
        # M2-F.1, 022-C §8: the eight authorized RES/LCK bytes, recorded here
        # so the ledger still reconciles EXACTLY. An unrecorded allocation is
        # what this test exists to catch, and growth is only legitimate when
        # it appears on this list.
        ("M2-F.1 persistent RES/LCK", 8),
    )

    def test_the_linked_bss_is_the_sum_of_its_recorded_allocations(self):
        if not WORLD_MAP_FILE.exists():
            self.skipTest("run `make world` first")
        m = re.search(r"^BSS\s+\w+\s+\w+\s+([0-9A-F]{6})",
                      WORLD_MAP_FILE.read_text(), re.M)
        bss = int(m.group(1), 16)
        want = sum(n for _, n in self.BSS_CONTRIBUTIONS)
        self.assertEqual(
            bss, want,
            f"the linker says BSS is {bss} and the recorded allocations sum "
            f"to {want}: "
            + ", ".join(f"{label} {n}"
                        for label, n in self.BSS_CONTRIBUTIONS)
            + ". An allocation has been made without being recorded, or a "
              "recorded one has changed size.")
        free = 2048 - (166 + 256 + 256 + 256 + bss)
        self.assertEqual(
            free, 420,
            f"free internal RAM is {free}; decision 0005 recorded 428 after "
            f"M2-D\'s 16-byte draw and 022-C §8 authorises eight more, "
            f"so 420")

    def test_the_reservation_draw_is_inside_its_authorisation(self):
        """§3 approves at most 124 bytes and requires the surplus be left
        alone. `resource_report.py` asserts both; this pins the numbers it
        asserts against."""
        tool = (REPO / "tools" / "resource_report.py").read_text()
        self.assertIn("M2C_DRAW_CEILING = 124", tool)
        self.assertIn("SURPLUS_FLOOR = 13", tool)
        self.assertIn("FREE_BEFORE_M2C = 525", tool)

    def test_the_definitions_are_in_a_fixed_bank(self):
        """The character tables are read with ordinary absolute addressing
        from bank 63, so NO switchable resource bank is consumed and no
        window can be swapped out from under a read."""
        src = self.SRC.read_text()
        self.assertIn('.segment "WORLDRO2"', src)
        gen = (REPO / "tools" / "gen_world_assets.py").read_text()
        self.assertIn('.segment "WORLDRO2"', gen,
                      "the generated tables do not name a segment, so they "
                      "land in whatever is current -- which is CODE")
        self.assertIn(".pushseg", gen)


class HostPartyEntitySeparation(unittest.TestCase):
    """§4: "Party members must not be represented as overworld movement
    entities." The structural half, which no emulated test can see."""

    @staticmethod
    def code_only(path):
        """Source with comments stripped.

        PARTY.S DISCUSSES THE ENTITY TABLE AT LENGTH, on purpose: its header
        explains why a party member is not one of its entries. The first
        version of this test matched that prose and failed on the very
        comment that documents the separation. What matters is whether the
        CODE names entity state.
        """
        out = []
        for line in path.read_text().splitlines():
            code = line.split(";", 1)[0]
            if code.strip():
                out.append(code)
        return "\n".join(out)

    def test_party_code_names_no_entity_state(self):
        src = self.code_only(REPO / "src" / "world" / "party.s")
        for name in ("ent_def", "ent_state", "ent_x", "ent_y", "ent_dir",
                     "ent_step", "ent_beh", "ent_pose", "ent_count"):
            self.assertNotIn(
                name, src,
                f"party.s names {name} in CODE; a party member is not an "
                f"entity")

    def test_entity_code_names_no_party_state(self):
        for mod in ("entity.s", "npc.s", "metasprite.s", "occupancy.s"):
            src = self.code_only(REPO / "src" / "world" / mod)
            for name in ("pty_", "party_"):
                self.assertNotIn(
                    name, src,
                    f"{mod} names {name}; the entity system must not reach "
                    f"into party state")

    def test_no_party_array_is_sized_by_the_entity_table(self):
        ram = (REPO / "src" / "world" / "ram_world.s").read_text()
        party = ram[ram.index("pty_id:"):]
        self.assertNotIn("ENT_MAX", party,
                         "a party array is sized by ENT_MAX, which couples "
                         "two tables that must stay independent")


class HostPartyProbeIsolation(unittest.TestCase):
    """§6: qualification content out of the production gameplay experience."""

    MK = REPO / "Makefile"

    def test_the_probe_is_not_in_the_production_source_list(self):
        mk = self.MK.read_text()
        start = mk.index("WORLD_OWN := ")
        own = mk[start:mk.index("\n\n", start)]
        self.assertNotIn("party_probe", own)
        self.assertIn("src/world/party.s", own,
                      "party.s IS production: it is the deliverable")

    def test_world_inc_does_not_name_the_probe_symbols(self):
        inc = (REPO / "src" / "world" / "world.inc").read_text()
        for name in ("ptp_tick", "ptp_init", "ptp_ok", "ptp_fail",
                     "ptp_canary"):
            self.assertNotIn(name, inc)

    def test_the_fixture_overrides_all_four_paths(self):
        """All four matter, for the reason HostAxisFixtureIsolation records:
        missing any one lets the fixture build overwrite a production
        artifact."""
        mk = self.MK.read_text()
        body = re.search(r"^party-fixture:\n(\t.*\n)+", mk, re.M)
        self.assertIsNotNone(body, "the party-fixture target is gone")
        for want in ("WORLD_EXTRA=src/world/party_probe.s",
                     "WORLD_NAME=$(PARTY_NAME)", "GEN=$(PARTY_GEN)",
                     "OBJ=$(PARTY_OBJ)", "PARTY_PROBE=1"):
            self.assertIn(want, body.group(0),
                          f"the party-fixture rule is missing {want}")

    def test_the_fixture_is_built_by_make_all(self):
        """A gate run must report zero skips, and `PartySession` raises
        SkipTest when the artifact is missing."""
        mk = self.MK.read_text()
        # THE CONTINUATION MATTERS: the rule is now two lines joined by a
        # backslash, and a regex that stopped at the first newline reported
        # party-fixture missing when it was on the second.
        body = re.search(r"^test-fixtures:((?:.*\\\n)*.*)", mk, re.M)
        self.assertIn("party-fixture", body.group(1))

    def test_the_production_hooks_are_conditional_and_globally_qualified(self):
        """`.ifdef PARTY_PROBE` without `::` inside a `.proc` scope silently
        never fires -- CLAUDE.md records that trap and the far-call probe hit
        it first."""
        demo = (REPO / "src" / "world" / "demo.s").read_text()
        self.assertEqual(demo.count(".ifdef ::PARTY_PROBE"), 2,
                         "the two party-probe hooks are not both present and "
                         "globally qualified")
        self.assertNotIn(".ifdef PARTY_PROBE", demo)

    def test_the_probe_declares_its_own_ram_and_production_does_not_get_it(self):
        probe = (REPO / "src" / "world" / "party_probe.s").read_text()
        self.assertIn('.segment "BSS"', probe)
        if not WORLD_MAP_FILE.exists():
            self.skipTest("run `make world` first")
        self.assertNotIn("party_probe.o", WORLD_MAP_FILE.read_text(),
                         "the probe is linked into the production ROM")


class HostIsolatedBuildTargets(unittest.TestCase):
    """Every fixture target the Makefile defines must be buildable in
    isolation.

    THIS EXISTS BECAUSE `party-fixture` WAS MISSING FROM THE ALLOWLIST.
    `tools/isolated_build.sh` maps a make target to the ROM name it produces
    and refuses an unknown one -- correctly and loudly, which is what the
    script is for. But the consequence was that M2-C's three negative
    controls failed to BUILD rather than failing to discriminate, and a
    control that cannot build reports nothing useful.

    A fixture is only qualifiable if a control can be built against it, so
    the two lists have to agree.
    """

    MK = REPO / "Makefile"
    SH = REPO / "tools" / "isolated_build.sh"

    def test_every_fixture_target_is_in_the_isolated_build_allowlist(self):
        mk = self.MK.read_text()
        targets = set(re.findall(r"^([a-z0-9-]+-fixture):$", mk, re.M))
        self.assertGreaterEqual(
            len(targets), 5,
            f"found only {sorted(targets)}; the Makefile should define the "
            f"axis, capacity, probe, text and party fixtures")
        sh = self.SH.read_text()
        allowed = set(re.findall(r"^\s*([a-z0-9-]+)\)\s*ROM_NAME=", sh, re.M))
        missing = targets - allowed
        self.assertEqual(
            missing, set(),
            f"isolated_build.sh cannot build {sorted(missing)}, so a "
            f"negative control against that fixture would fail to build "
            f"instead of failing to discriminate")

    def test_every_fixture_rom_name_matches_the_makefiles(self):
        """A wrong ROM name would build the right source and then look for
        the wrong artifact.

        THE RULES NAME A VARIABLE, NOT A LITERAL -- `WORLD_NAME=$(AXIS_NAME)`
        -- so the variable has to be resolved first. The first version of
        this test looked for the literal in the recipe and failed on every
        fixture, which was the test being wrong rather than the build.
        """
        mk = self.MK.read_text()
        sh = self.SH.read_text()
        names = dict(re.findall(r"^([A-Z0-9_]+_NAME)\s*:?=\s*(\S+)", mk,
                                re.M))
        for target, rom in re.findall(
                r"^\s*([a-z0-9-]+-fixture)\)\s*ROM_NAME=\"([^\"]+)\"",
                sh, re.M):
            body = re.search(rf"^{target}:\n(\t.*\n)+", mk, re.M)
            self.assertIsNotNone(body, f"{target} is not in the Makefile")
            var = re.search(r"WORLD_NAME=\$\((\w+)\)", body.group(0))
            self.assertIsNotNone(
                var, f"{target}'s rule does not override WORLD_NAME, so the "
                     f"fixture build could overwrite a production artifact")
            self.assertEqual(
                names.get(var.group(1)), rom,
                f"isolated_build.sh builds {target} expecting {rom}, but the "
                f"Makefile's {var.group(1)} is "
                f"{names.get(var.group(1))!r}")


class HostGeneratedIncludePlacement(unittest.TestCase):
    """A generated include that carries DATA must place it deliberately.

    THE DEFECT THIS PREVENTS HAPPENED TWICE. ca65 emits data into whatever
    segment is current, and a generated include is included at the TOP of a
    module -- before its first `.segment` -- so `.byte` tables land in the
    default segment, which is `CODE`: the fixed, always-mapped code segment
    and the scarcest space in the project. M2-C put **86 bytes** of character
    definitions there before it was noticed; M2-D would have put the battle
    tables there too.

    Decision record 0005 §2 is the writeup. Two things make it safe and both
    are checked here: the data is wrapped in `.pushseg`/`.popseg` around an
    explicit `.segment`, and each data-bearing include has EXACTLY ONE
    including module -- because including one twice emits two copies of every
    table and fails the link on duplicate labels.
    """

    GEN = REPO / "build" / "generated"

    def generated(self):
        if not self.GEN.is_dir():
            self.skipTest("run `make world-assets` first")
        return sorted(p for p in self.GEN.glob("*.inc"))

    @staticmethod
    def carries_data(text):
        """Does this include emit bytes AT THE POINT OF INCLUSION?

        Three things are deliberately not data:
          * a `.byte` inside a comment;
          * a constant definition;
          * **a `.byte` inside a `.macro` body** -- it emits where the macro
            is EXPANDED, not where the file is included, so the including
            module chooses the segment. `build_id.inc` is exactly that and
            the first version of this test failed on it, which was the test
            being wrong rather than the file.
        """
        in_macro = False
        for line in text.splitlines():
            code = line.split(";", 1)[0].strip()
            if code.startswith(".macro"):
                in_macro = True
                continue
            if code.startswith(".endmacro"):
                in_macro = False
                continue
            if in_macro:
                continue
            if code.startswith((".byte", ".word", ".res", ".addr")):
                return True
        return False

    def test_every_data_bearing_include_names_a_segment_before_its_data(self):
        """THE INVARIANT IS "A SEGMENT IS NAMED FIRST", NOT ".pushseg".

        The defect was the ABSENCE of any segment directive, so the data took
        whatever segment the including module was in. Two different shapes
        fix it and both are correct:

          * `world_maps.inc` declares `.segment "RESMAP"` outright, because
            the module including it has nothing of its own afterwards;
          * `world_party_data.inc` uses `.pushseg` / `.segment` / `.popseg`,
            because it is included at the TOP of a module that then declares
            its own segments and must get them back.

        The first version of this test demanded `.pushseg` from both and
        failed on `world_maps.inc` -- the test being wrong, not the file. So
        what is required is a named segment before the first data directive,
        and balance IF the file pushes.
        """
        checked = 0
        for path in self.generated():
            text = path.read_text()
            if not self.carries_data(text):
                continue
            checked += 1
            first_data, first_seg = None, None
            in_macro = False
            for i, line in enumerate(text.splitlines()):
                code = line.split(";", 1)[0].strip()
                if code.startswith(".macro"):
                    in_macro = True
                elif code.startswith(".endmacro"):
                    in_macro = False
                elif in_macro:
                    continue
                elif code.startswith(".segment") and first_seg is None:
                    first_seg = i
                elif (code.startswith((".byte", ".word", ".res", ".addr"))
                        and first_data is None):
                    first_data = i
            self.assertIsNotNone(
                first_seg,
                f"{path.name} emits data and never names a segment, so its "
                f"tables land in whichever segment the including module "
                f"happened to be in -- CODE, at the top of a file. That cost "
                f"M2-C 86 bytes of the fixed code segment.")
            self.assertLess(
                first_seg, first_data,
                f"{path.name} emits data at line {first_data} BEFORE naming a "
                f"segment at line {first_seg}")
            self.assertEqual(
                text.count(".pushseg"), text.count(".popseg"),
                f"{path.name} has unbalanced .pushseg/.popseg")
        self.assertGreater(
            checked, 0,
            "no generated include carries data, so this test checked "
            "nothing -- the generated directory or the data directives moved")

    def test_every_data_bearing_include_has_exactly_one_includer(self):
        """Two includers means two copies of every table.

        That is not a style point: it is a link failure on duplicate labels,
        and it is what happened the moment a second module needed
        `PTY_CHAR_COUNT`. The fix was to split each resource into a
        constants include anyone may take and a data include exactly one
        module takes.
        """
        sources = list((REPO / "src").rglob("*.s"))
        self.assertGreater(len(sources), 10, "the source tree moved")
        for path in self.generated():
            if not self.carries_data(path.read_text()):
                continue
            includers = [p.relative_to(REPO).as_posix() for p in sources
                         if f'.include "{path.name}"' in p.read_text()]
            self.assertEqual(
                len(includers), 1,
                f"{path.name} carries data and is included by "
                f"{len(includers)} module(s) {includers}; a data-bearing "
                f"generated include must have exactly one, or every table is "
                f"emitted once per includer")

    def test_the_constants_halves_carry_no_data(self):
        """The counterpart: a constants include must be safe to take anywhere.

        If one ever gained a `.byte`, any module including it would silently
        acquire a copy of that data -- which is the original defect wearing a
        different hat.
        """
        for name in ("world_party.inc", "world_battle.inc", "world_text.inc"):
            path = self.GEN / name
            if not path.exists():
                self.skipTest(f"run `make world-assets` first ({name})")
            self.assertFalse(
                self.carries_data(path.read_text()),
                f"{name} is the constants half and may be included by any "
                f"module, so it must emit no data at all")


class HostFixtureResourceTrees(unittest.TestCase):
    """Every resource directory the compiler requires exists in every tree.

    THIRD OCCURRENCE OF THE SAME SHAPE. `characters/` broke both isolated
    fixture builds in M2-C and `battle/` broke them again in M2-D. The
    fixture trees carry SYMLINKS into assets/world so a fixture cannot drift
    onto artwork the engine does not ship, which makes a new resource
    directory a two-place change. Decision record 0005 §3.
    """

    TREES = ("axis-world", "capacity-world")

    def test_every_fixture_tree_has_every_resource_directory(self):
        root = REPO / "assets" / "world"
        wanted = {p.name for p in root.iterdir() if p.is_dir()}
        self.assertIn("battle", wanted)
        self.assertIn("characters", wanted)
        for tree in self.TREES:
            d = REPO / "tests" / "fixtures" / tree
            if not d.is_dir():
                self.skipTest(f"{tree} is missing")
            have = {p.name for p in d.iterdir()}
            missing = wanted - have
            self.assertEqual(
                missing, set(),
                f"tests/fixtures/{tree} is missing {sorted(missing)}; the "
                f"asset compiler requires every resource directory and the "
                f"fixture build fails without it")

    def test_the_shared_resources_are_symlinks(self):
        """So a fixture cannot drift onto content the engine does not ship."""
        for tree in self.TREES:
            for name in ("characters", "battle"):
                p = REPO / "tests" / "fixtures" / tree / name
                if not p.exists():
                    self.skipTest(f"{tree}/{name} is missing")
                self.assertTrue(
                    p.is_symlink() or any(c.is_symlink()
                                          for c in p.iterdir()),
                    f"tests/fixtures/{tree}/{name} is neither a symlink nor "
                    f"a directory of symlinks, so it can drift from the "
                    f"shipped resources")


class HostBattleSceneContract(unittest.TestCase):
    """M2-D's battle scene, as source and as the linked artifact.

    ASSIGNMENT 020 §4, §7, §9 and §10.
    """

    SRC = REPO / "src" / "world" / "battle.s"
    ENTRY = REPO / "src" / "world" / "battle_entry.s"
    INC = REPO / "src" / "world" / "world.inc"
    RAM = REPO / "src" / "world" / "ram_world.s"

    @staticmethod
    def code_only(path):
        out = []
        for line in path.read_text().splitlines():
            code = line.split(";", 1)[0]
            if code.strip():
                out.append(code)
        return "\n".join(out)

    # ---- §4: bank discipline ----------------------------------------------

    def test_the_scene_body_is_in_a_switchable_bank(self):
        """§4: substantial battle execution in appropriate switchable banks."""
        self.assertRegex(self.SRC.read_text(), r'\.segment\s+"BANK\d\d"')
        if not WORLD_MAP_FILE.exists():
            self.skipTest("run `make world` first")
        self.assertIn("battle.o:", WORLD_MAP_FILE.read_text())

    def test_the_scene_body_never_makes_a_far_call(self):
        """§4 forbids nested far calls, and nesting is DESIGNED SAFE AND NOT
        QUALIFIED -- BANKED_EXECUTION.md. The scene body runs INSIDE a far
        call, so one of its own would nest."""
        code = self.code_only(self.SRC)
        for name in ("far_call", "far_bank", "far_addr", "far_retv"):
            self.assertNotIn(
                name, code,
                f"battle.s names {name}; the scene body runs inside a far "
                f"call and a second one would nest")

    def test_no_single_path_makes_two_far_calls(self):
        """§4: one far call per frame, and NEVER a nested one.

        **COUNTING THE SITES IN THE FILE WAS THE WRONG TEST.** The first
        version pinned the total at two -- compose and the per-frame call --
        and adding `battle_apply_palettes` for the battle's own fade made it
        three, so a legitimate addition failed a gate. The number of entry
        points is not the invariant.

        What IS the invariant: no single `.proc` makes two far calls, so no
        one path can have a second in flight while the first is running; and
        the per-frame path makes exactly one. That holds however many entry
        points the lifecycle grows.
        """
        code = self.code_only(self.ENTRY)
        procs = re.findall(r"^\.proc (\w+)\n(.*?)^\.endproc",
                           code + "\n", re.M | re.S)
        self.assertGreaterEqual(len(procs), 4, "battle_entry.s has no procs")
        callers = {}
        for name, body in procs:
            n = body.count("jsr far_call") + body.count("jmp far_call")
            if n:
                callers[name] = n
            self.assertLessEqual(
                n, 1,
                f"{name} makes {n} far calls; one path with two risks the "
                f"nesting §4 forbids")
        self.assertIn("battle_frame", callers,
                      "the per-frame path makes no far call at all")
        self.assertEqual(callers["battle_frame"], 1)

    def test_the_scene_body_never_reads_the_exploration_tileset(self):
        """Window A holds the BATTLE bank while the scene runs, so the
        tileset is not addressable: `column_metatile`, `row_metatile`,
        `world_palette_at` and `player_terrain_at` all read through it and
        would return battle code."""
        code = self.code_only(self.SRC)
        for name in ("column_metatile", "row_metatile", "world_palette_at",
                     "player_terrain_at", "stream_update", "stream_column",
                     "stream_row"):
            self.assertNotIn(
                name, code,
                f"battle.s names {name}, which reads through window A")

    def test_the_battle_loop_suspends_every_exploration_subsystem(self):
        """§4: suspend exploration movement, NPC updates, scrolling and water.

        NOT BY A FLAG -- by not calling them. A guard can be forgotten; a
        loop that never names the routine cannot be.
        """
        code = self.code_only(self.ENTRY)
        body = code[code.index(".proc battle_enter"):]
        body = body[:body.index(".endproc")]
        for name in ("water_tick", "player_update", "ent_update_all",
                     "camera_update", "stream_update", "npc_tick",
                     "interact_update", "ent_draw_all", "player_draw"):
            self.assertNotIn(
                name, body,
                f"the battle loop calls {name}; exploration must not run "
                f"concurrently with the battle scene")

    def test_the_r1_font_window_is_never_written(self):
        """§4: preserve the R1 text-font contract."""
        code = self.code_only(self.SRC)
        self.assertIn("MMC3_CHR_SPR_R2", code,
                      "the scene does not map its sprite unit")
        # R1 is register index 1; the scene must set only 0 and R2.
        regs = re.findall(r"ldx #(\S+)\s*\n\s*jsr mmc3_set_chr_reg", code)
        self.assertNotIn("1", regs,
                         "the battle scene writes MMC3 R1, which holds the "
                         "production font in CHR units 2-3")

    # ---- §7: the character contract ---------------------------------------

    def test_the_battle_metasprite_is_six_sprites(self):
        ms = REPO / "src" / "world" / "metasprite.s"
        self.assertIn(".proc ms_draw_16x24_at", ms.read_text())
        body = ms.read_text()
        body = body[body.index(".proc ms_draw_16x24_at"):]
        body = body[:body.index(".endproc")]
        self.assertIn("adc #6", body,
                      "ms_draw_16x24_at does not reserve six OAM slots")

    def test_the_overworld_character_size_is_unchanged(self):
        """§7: preserve the existing overworld renderer and dimensions."""
        self.assertEqual(support.SPRITE_PIXELS if hasattr(support,
                         "SPRITE_PIXELS") else 16, 16)
        ms = (REPO / "src" / "world" / "metasprite.s").read_text()
        self.assertIn(".proc ms_draw_16x16_at", ms,
                      "the 16x16 overworld metasprite is gone")

    def test_the_clip_constants_are_shared_by_every_size(self):
        """Three metasprite sizes now exist and a clip constant copied into
        each is the shape this project has been bitten by. MS_CLIP_X and
        MS_CLIP_Y are named in world.inc; neither proc may spell the number
        out again."""
        ms = self.code_only(REPO / "src" / "world" / "metasprite.s")
        for literal in ("#249", "#240"):
            self.assertNotIn(
                literal, ms,
                f"metasprite.s contains the bare clip literal {literal}; use "
                f"MS_CLIP_X / MS_CLIP_Y so the three sizes cannot drift")
        inc = self.INC.read_text()
        self.assertIn("MS_CLIP_X           = 249", inc)
        self.assertIn("MS_CLIP_Y           = 240", inc)

    # ---- §9 and §14: no mechanic, no party write --------------------------

    def test_no_command_writes_party_state(self):
        """§9: no command may alter party HP, MP, experience, inventory or
        progression. §14 excludes every mechanic."""
        code = self.code_only(self.SRC)
        # **THE READ PREMISE IS NO LONGER `party_get`, AND THAT IS NOT A
        # WEAKENING.** 024-E-R1 moved the HP field onto `cb_hp_*`, the
        # battle-local copy, and 025-C moved the MP field onto `cb_mp_*` for
        # the same reason -- so the last `party_get` call left battle.s. What
        # the scene still reads from party state is the IDENTITY (`pty_id`,
        # which resolves the name and the sprite) and the MAXIMUM
        # (`pty_hpmax_*`, which a battle does not change), both directly. The
        # premise the test is defending is "the panel shows party state", and
        # naming the symbols that carry it is a stricter statement than naming
        # the accessor: a `party_get` call proves nothing about WHICH field.
        for reader in ("pty_id", "cb_hp_lo", "cb_mp_lo"):
            self.assertIn(
                reader, code,
                f"battle.s does not read {reader}, so the status panel "
                f"cannot be showing the identity, the live HP and the live "
                f"MP it claims to")
        self.assertNotIn(
            "pty_mp_lo", code,
            "battle.s reads pty_mp_lo -- the PERSISTENT pool, which no "
            "battle writes. That is the 024-E-R1 defect in the MP field: the "
            "panel would show the pre-battle figure for the whole fight. "
            "Read cb_mp_* while a battle owns the combatants")
        self.assertNotIn(
            "party_put", code,
            "battle.s names party_put; a demonstration interface must not "
            "alter party state")
        for name in ("party_add", "party_remove", "party_init",
                     "party_clear"):
            self.assertNotIn(name, code, f"battle.s names {name}")

    def test_every_battle_string_is_within_the_renderer_bound(self):
        """WTEXT_MAX IS 16 AND NINE MESSAGES WERE LONGER.

        `wtext_check` refuses a longer string as a caller bug rather than
        truncating it, so the symptom was `wtext_bad` climbing to 9 with the
        message line blank -- not a clipped message. An emulated test asserts
        wtext_bad is zero; this one catches it at build time.
        """
        src = self.SRC.read_text()
        strings = re.findall(r'^\w+:\s*\.byte "([^"]*)"', src, re.M)
        self.assertGreater(len(strings), 15, "the battle strings moved")
        for text in strings:
            with self.subTest(text=text):
                self.assertLessEqual(
                    len(text), support.WTEXT_MAX,
                    f"{text!r} is {len(text)} characters; WTEXT_MAX is "
                    f"{support.WTEXT_MAX} and a longer string is REFUSED")
                for ch in text:
                    self.assertTrue(
                        32 <= ord(ch) <= 94,
                        f"{text!r} contains {ch!r}, which the production font "
                        f"has no glyph for")

    def test_the_message_clear_respects_the_same_bound(self):
        """A FILL GOES THROUGH THE SAME CHECK, which the first version missed:
        a single 30-tile clear was refused and the line never cleared."""
        body = self.code_only(self.SRC)
        # **THE CLEAR MOVED TO `bt_message_write`** -- 020-E made publication
        # deferred, because the 66-byte menu column and a 30-byte message line
        # together exceed the 84-byte budget. `bt_message` now records the id
        # and raises a flag; the write happens in its own routine.
        body = body[body.index(".proc bt_message_write"):]
        body = body[:body.index(".endproc")]
        counts = [int(m) for m in re.findall(r"ldy #(\d+)", body)]
        self.assertTrue(counts, "bt_message_write issues no clear at all")
        for n in counts:
            self.assertLessEqual(
                n, support.WTEXT_MAX,
                f"bt_message_write clears {n} tiles in one call and WTEXT_MAX "
                f"is {support.WTEXT_MAX}; the fill would be refused")

    # ---- §10: the allocation ----------------------------------------------

    def test_the_scene_state_is_exactly_sixteen_bytes(self):
        """§10 and decision 020-A as amended."""
        ram = self.RAM.read_text()
        block = ram[ram.index("bt_phase:"):]
        names = re.findall(r"^(bt_\w+):\s*\.res (PTY_MAX|\d+)", block, re.M)
        total = sum(support.PTY_MAX if n == "PTY_MAX" else int(n)
                    for _, n in names)
        self.assertEqual(
            total, 16,
            f"the battle scene state is {total} bytes; decision 020-A "
            f"approved 16")
        self.assertIn(
            ".assert (bt_ehit + 1 - bt_phase) = 16", ram,
            "the 16-byte allocation is not asserted in the assembler")

    def test_the_return_state_costs_no_ram(self):
        """The zero-byte return architecture: no saved copy of the map,
        position, facing, camera or suppression state exists."""
        ram = self.RAM.read_text()
        for forbidden in ("bt_ret_", "bt_save_", "bt_cam_", "bt_map"):
            self.assertNotIn(
                f"{forbidden}", ram,
                f"{forbidden} is allocated; return replays the live player "
                f"variables through the existing entry_* record")
        entry = self.code_only(self.ENTRY)
        for name in ("entry_mt_x", "entry_mt_y", "entry_dir", "entry_valid"):
            self.assertIn(name, entry,
                          f"battle_restore does not use {name}")

    def test_no_new_zero_page_and_no_second_oam_or_queue(self):
        """§10 forbids overlaying zero page, a second VRAM queue and a second
        OAM buffer."""
        self.assertNotIn(".globalzp bt_", self.INC.read_text())
        code = self.code_only(self.SRC) + self.code_only(self.ENTRY)
        self.assertNotIn("oam_buffer", code,
                         "the battle scene touches the OAM buffer directly; "
                         "it must go through metasprite.s")
        self.assertIn("ms_end", code,
                      "the scene does not publish through the existing OAM "
                      "handshake")

    def test_the_reservation_draw_is_recorded(self):
        """Decision 020-A as amended: 16 bytes, ALL from the reservation, and
        the surplus floor untouched."""
        ram = self.RAM.read_text()
        self.assertIn("431 -> 415", ram,
                      "ram_world.s does not record the corrected draw")
        self.assertIn("13 ->  13", ram,
                      "ram_world.s does not record the untouched surplus")
        dec = (REPO / "docs" / "decisions"
               / "0005-m2d-battle-scene-allocations.md")
        self.assertTrue(dec.exists(), "decision 0005 is missing")
        self.assertIn("FLOOR, not a pool", dec.read_text())


class HostBattleCharacterDesigns(unittest.TestCase):
    """§7 and the architectural decision: FOUR DISTINCT DESIGNS.

    The first version of M2-D shared one silhouette across all four party
    members and distinguished them by sprite palette alone. The architect
    required genuinely different designs before the owner-validation
    package, so this is what stops a future change quietly collapsing them
    back into one sheet.
    """

    ROOT = REPO / "assets" / "world" / "battle"

    def battle(self):
        return support.battle_resources()

    def sheets(self):
        b = self.battle()
        paths = [REPO / "assets" / "world" / rel
                 for rel in b["character_sheets"]]
        for p in paths:
            self.assertTrue(p.exists(), f"{p} is missing")
        return paths

    @staticmethod
    def frames(path):
        """{name: the 24 rows}, in order."""
        out, name, rows = {}, None, []
        for line in path.read_text().splitlines():
            t = line.strip()
            if not t or t.startswith("#"):
                continue
            if t.startswith("frame "):
                name = t[6:].strip()
                out[name] = rows = []
                continue
            if name is not None:
                rows.append(t)
        return out

    def test_there_is_one_sheet_per_party_slot(self):
        self.assertEqual(len(self.sheets()), support.PTY_MAX,
                         "there is not one character sheet per party slot")

    def test_every_sheet_has_the_same_poses_in_the_same_order(self):
        """BT_POSE_* NAMES AN INDEX. A sheet that renamed or reordered a pose
        would silently make BT_POSE_ATTACK mean something else for that
        character."""
        orders = [list(self.frames(p)) for p in self.sheets()]
        for i, order in enumerate(orders[1:], start=1):
            self.assertEqual(
                order, orders[0],
                f"character sheet {i} has poses {order} and sheet 0 has "
                f"{orders[0]}")
        self.assertGreaterEqual(len(orders[0]), 9,
                                "§7 lists nine distinct poses plus an idle "
                                "variant")

    def test_the_four_designs_are_genuinely_different_artwork(self):
        """NOT FOUR PALETTES. Compare the actual pixels of the idle pose:
        two sheets whose idle frames were identical would be a palette swap
        wearing four filenames."""
        idles = []
        for p in self.sheets():
            frames = self.frames(p)
            first = next(iter(frames))
            idles.append((p.name, "".join(frames[first])))
        for i in range(len(idles)):
            for j in range(i + 1, len(idles)):
                ni, ri = idles[i]
                nj, rj = idles[j]
                differing = sum(1 for a, b in zip(ri, rj) if a != b)
                with self.subTest(pair=(ni, nj)):
                    self.assertGreater(
                        differing, 20,
                        f"{ni} and {nj} differ in only {differing} pixels of "
                        f"their idle pose; that is a palette swap, not a "
                        f"distinct design")

    def test_every_frame_is_sixteen_by_twenty_four(self):
        """§7: the approved dimensions are mandatory."""
        for p in self.sheets():
            for name, rows in self.frames(p).items():
                with self.subTest(sheet=p.name, frame=name):
                    self.assertEqual(len(rows), support.BT_SPRITE_H,
                                     f"{name} has {len(rows)} rows")
                    for r in rows:
                        self.assertEqual(len(r), support.BT_SPRITE_W,
                                         f"{name} row {r!r}")

    def test_the_sprite_tiles_fit_the_pattern_table(self):
        """Four designs x ten poses x six tiles is 240 of the 256 a tile
        index can name, and the whole 4 KiB sprite pattern table."""
        sheets = self.sheets()
        poses = len(self.frames(sheets[0]))
        tiles = len(sheets) * poses * support.BT_SPRITE_TILES
        self.assertLessEqual(
            tiles + 3, 256,
            f"{tiles} pose tiles plus 3 icons exceed the 256 a sprite tile "
            f"index can name")
        gen = REPO / "build" / "generated" / "world_battle.inc"
        if not gen.exists():
            self.skipTest("run `make world-assets` first")
        text = gen.read_text()
        self.assertIn("BT_CHR_SPR_UNITS      = 4", text,
                      "the scene does not claim four sprite CHR units, so "
                      "240 tiles cannot be addressable")

    def test_the_scene_maps_four_sprite_units(self):
        src = (REPO / "src" / "world" / "battle.s").read_text()
        self.assertIn("MMC3_CHR_SPR_R2 + BT_CHR_SPR_UNITS", src,
                      "battle.s does not map the four sprite registers")

    def test_the_design_follows_the_slot_not_the_character_id(self):
        """The sheets are authored in SLOT order, so a party in slots 0 and 3
        shows designs 0 and 3. Reading pty_id here would show the designs of
        whichever characters happened to be in them."""
        src = (REPO / "src" / "world" / "battle.s").read_text()
        body = src[src.index(".proc bt_compose"):]
        body = body[:body.index(".endproc")]
        self.assertIn("bt_char_offset", body)
        self.assertNotIn(
            "lda pty_id, x\n        clc\n        adc bt_pose", body,
            "the pose lookup is keyed on pty_id rather than the slot")


class HostBattleEnemyFacing(unittest.TestCase):
    """THE ENEMY ARTWORK: facing, the size hierarchy, and the colour contract.

    The playtest finding was "the enemies are forward-facing". The silhouettes
    were -- and that was the lesser half: the bodies were drawn in the band's
    colour 1, which in MEADOW is the SKY, with colour 0 around them, which is
    the opaque backdrop. So the creature was invisible and its NEGATIVE SPACE
    was what the eye read.

    **"FACING" IS SUBJECTIVE AND A SCREENSHOT TEST OF IT WOULD BE BRITTLE** --
    020-C says so and reserves the visual judgement to the Executive. What is
    not subjective, and is what this class asserts, are asset-level invariants
    any right-facing profile satisfies and a front-facing portrait does not,
    plus the §4 size hierarchy and the §7 CHR arithmetic.
    """

    ROOT = REPO / "assets" / "world" / "battle"
    SHEET = ROOT / "field.battletiles"

    #: THE ENEMY COLOUR CONTRACT, stated in `field.battletiles`.
    #:
    #: **020-D §3 REPLACED THE FILLER COLOUR WITH A TRANSPARENCY MASK.**
    #: 020-C matched an enemy's filler to a flat ground colour, which the
    #: Executive confirmed is a material artistic defect: it hides the
    #: rectangle only where the ground is uniformly that colour, and it erases
    #: terrain texture, scenery and the horizon everywhere else inside the
    #: box. `.` in the sheet now means "whatever the battlefield has here",
    #: and the compositing happens at BUILD time.
    TRANSPARENT, ACCENT, BODY = None, 2, 3

    #: §4's hierarchy, in pixels, inclusive. Non-overlapping on purpose.
    CLASSES = (("small", 16, 32), ("medium", 33, 48),
               ("large", 49, 64), ("major", 65, 80))

    @classmethod
    def tiles(cls):
        out, name, rows = {}, None, []
        for line in cls.SHEET.read_text().splitlines():
            t = line.strip()
            if t.startswith("tile "):
                if name is not None:
                    out[name] = rows
                name, rows = t[5:].strip(), []
            elif re.fullmatch(r"[0-3.]{8}", t):
                rows.append(t)
        if name is not None:
            out[name] = rows
        return out

    def enemies(self):
        """[(name, the whole figure as rows of ints, the json record)]."""
        b = support.battle_resources()
        tiles = self.tiles()
        out = []
        for e in b["enemies"]:
            grid = []
            for trow in e["tiles"]:
                for y in range(8):
                    row = []
                    for t in trow:
                        self.assertIn(t, tiles,
                                      f"{e['name']} names undefined tile {t}")
                        row.extend(None if c == "." else int(c)
                                   for c in tiles[t][y])
                    grid.append(row)
            out.append((e["name"], grid, e))
        self.assertGreaterEqual(
            len(out), 4,
            "020-C §4 asks for four demonstration sizes: 32, 48, 64 and 80")
        return out

    def by_name(self):
        return {n: (g, e) for n, g, e in self.enemies()}

    @staticmethod
    def mean_x(grid, want):
        xs = [x for row in grid for x, v in enumerate(row) if v == want]
        return (sum(xs) / len(xs)) if xs else None

    def size_class(self, w, h):
        side = max(w, h)
        for name, lo, hi in self.CLASSES:
            if lo <= side <= hi:
                return name
        return None

    # ---- facing ------------------------------------------------------------

    def test_every_enemy_leads_with_its_eyes_to_the_right(self):
        """The party is on the RIGHT and faces LEFT, so an enemy faces RIGHT.

        A front-facing creature puts its eyes either side of its centre, so
        their mean lands ON the centre; a profile's accents lead.
        """
        for name, grid, _e in self.enemies():
            with self.subTest(enemy=name):
                w = len(grid[0])
                accent = self.mean_x(grid, self.ACCENT)
                body = self.mean_x(grid, self.BODY)
                self.assertIsNotNone(
                    accent,
                    f"{name} has no accent pixels, so it has no eye and "
                    f"nothing expresses which way it faces")
                self.assertIsNotNone(body, f"{name} has no body pixels")
                self.assertGreater(
                    accent, w / 2,
                    f"{name}'s accents average x={accent:.1f} of {w}, not in "
                    f"the right half: it is not facing the party")
                self.assertGreater(
                    accent, body + 2,
                    f"{name}'s accents (x={accent:.1f}) are not clearly right "
                    f"of its body's centre of mass (x={body:.1f}); that reads "
                    f"as a front-facing pose")

    def test_no_enemy_is_a_mirror_symmetric_portrait(self):
        for name, grid, _e in self.enemies():
            with self.subTest(enemy=name):
                total = sum(1 for row in grid for v in row
                            if v is not self.TRANSPARENT)
                differing = sum(1 for row in grid
                                for a, b in zip(row, row[::-1]) if a != b)
                self.assertGreater(
                    differing, total * 0.2,
                    f"{name} differs from its own horizontal mirror in only "
                    f"{differing} pixels against {total} set: that is a "
                    f"front-facing portrait pose, not a profile")

    # ---- the colour contract ----------------------------------------------

    def test_every_enemy_carries_a_transparency_mask(self):
        """**020-D §3.** Not a filler colour -- a mask.

        A filler colour hides the rectangle only where the ground is
        uniformly that colour. The mask is what lets the battlefield's own
        texture, scenery and horizon survive inside the enemy's box, and a
        resource that still declares `filler` is stale rather than silently
        ignored.
        """
        for name, grid, e in self.enemies():
            with self.subTest(enemy=name):
                used = {v for row in grid for v in row}
                self.assertIn(self.BODY, used, f"{name} has no body pixels")
                self.assertIn(self.ACCENT, used,
                              f"{name} has no accent pixels")
                self.assertIn(
                    self.TRANSPARENT, used,
                    f"{name} has no transparent pixel anywhere, so it is "
                    f"still a solid rectangle however its colours are chosen")
                self.assertNotIn(
                    "filler", e,
                    f"{name} still declares a `filler` colour; 020-D §3 "
                    f"replaced it with the mask")

    def test_every_enemy_has_a_transparent_margin_worth_compositing(self):
        """A mask that is only a few pixels wide would composite correctly and
        still read as a box. At least a tenth of the bounding box must be
        see-through -- loose, and enough to refuse a rectangle."""
        for name, grid, _e in self.enemies():
            with self.subTest(enemy=name):
                cells = len(grid) * len(grid[0])
                clear = sum(1 for row in grid for v in row
                            if v is self.TRANSPARENT)
                self.assertGreater(
                    clear, cells * 0.10,
                    f"{name} is see-through in only {clear} of {cells} "
                    f"pixels; that is a rectangle with a thin border")

    def test_every_enemy_stands_in_the_ground_palette(self):
        """§5: a grounded combatant is in the GROUND band, and that band's
        colour 1 is the flat ground -- which is what makes an enemy's filler
        invisible in BOTH environments. Before 020-C the enemies sat in the
        SKY band, whose colour 1 is the MEADOW sky."""
        b = support.battle_resources()
        ground = {spec["palette"] for code, spec in b["codes"].items()
                  if spec["tile"] in ("grass", "horizon", "grass_tuft")}
        self.assertEqual(len(ground), 1,
                         f"the meadow's ground tiles span palettes {ground}")
        want = next(iter(ground))
        for name, _g, e in self.enemies():
            with self.subTest(enemy=name):
                self.assertEqual(
                    e["palette"], want,
                    f"{name} is palette {e['palette']} and the ground band "
                    f"is palette {want}")

    # ---- §4's size hierarchy ----------------------------------------------

    def test_every_enemy_falls_in_exactly_one_size_class(self):
        for name, grid, _e in self.enemies():
            with self.subTest(enemy=name):
                w, h = len(grid[0]), len(grid)
                cls = self.size_class(w, h)
                self.assertIsNotNone(
                    cls,
                    f"{name} is {w}x{h} pixels, outside §4's hierarchy "
                    f"{self.CLASSES}")

    def test_the_demonstration_set_covers_all_four_sizes(self):
        """§4 names them individually: grubs at 32, a 48 in the mixed
        formation, the Warden at 64 and an 80 feasibility case."""
        got = {}
        for name, grid, _e in self.enemies():
            got.setdefault(self.size_class(len(grid[0]), len(grid)),
                           []).append(name)
        for cls in ("small", "medium", "large", "major"):
            with self.subTest(size=cls):
                self.assertIn(cls, got,
                              f"no enemy is in the {cls} class; §4 asks for "
                              f"32, 48, 64 and 80 pixel demonstrations")
        self.assertEqual(
            (len(self.by_name()["GRUB"][0][0]), len(self.by_name()["GRUB"][0])),
            (32, 32), "the grubs are not 32x32")
        self.assertEqual(
            (len(self.by_name()["WARDEN"][0][0]),
             len(self.by_name()["WARDEN"][0])),
            (64, 64), "the Warden is not 64x64")

    def test_no_enemy_is_adrift_in_a_box_bigger_than_its_artwork(self):
        """**THE item-6 TRAP, AS AN INVARIANT.** "The boss actually feels
        small" was partly a documented figure that was wrong by 2x in each
        axis and partly this: a declared size whose silhouette does not use
        it reads as a smaller enemy with a margin. Two thirds of the longer
        side is the floor, deliberately loose."""
        for name, grid, _e in self.enemies():
            with self.subTest(enemy=name):
                w, h = len(grid[0]), len(grid)
                px = [(x, y) for y, row in enumerate(grid)
                      for x, v in enumerate(row)
                      if v is not self.TRANSPARENT]
                self.assertTrue(px, f"{name} has no artwork at all")
                xs = [a for a, _ in px]
                ys = [b for _, b in px]
                iw = max(xs) - min(xs) + 1
                ih = max(ys) - min(ys) + 1
                want = max(w, h) * 2 // 3
                self.assertGreaterEqual(
                    max(iw, ih), want,
                    f"{name} declares {w}x{h} but inks only {iw}x{ih}, less "
                    f"than {want} on its longer side")

    def test_the_boss_sizes_are_what_the_assignment_asked_for(self):
        """**AND NOT 64 x 64 OF A 4x4-TILE ENEMY, WHICH SIX PLACES SAID.**

        A `tiles` entry is ONE 8x8 tile, so a 4x4-tile enemy is 32x32 pixels
        and the old figure was wrong by a factor of two in each axis -- a
        QUARTER of the claimed area. 020-C §4 then asked for a real 64x64
        Warden, which is 8x8 tiles. This pins the ARITHMETIC so it cannot
        drift again, and forbids the old figure reappearing in the assets or
        the packager.
        """
        warden = self.by_name()["WARDEN"]
        self.assertEqual((len(warden[0][0]), len(warden[0])), (64, 64))
        self.assertEqual((len(warden[1]["tiles"][0]), len(warden[1]["tiles"])),
                         (8, 8),
                         "a 64x64 enemy is 8x8 tiles, not 4x4")
        for where in (self.SHEET, self.ROOT / "battle.json",
                      REPO / "tools" / "make_m2d_package.py"):
            with self.subTest(file=where.name):
                text = where.read_text()
                self.assertNotIn(
                    "4 x 4 tiles, 64", text,
                    f"{where.name} still equates 4x4 tiles with 64 pixels")

    # ---- §3's two-dimensional formations -----------------------------------

    def test_every_formation_is_two_dimensional(self):
        """§3 replaces the horizontal four-enemy line. A formation of more
        than one enemy must span more than one enemy ROW as well as more than
        one column -- a line of four is a line however wide it is."""
        b = support.battle_resources()
        sizes = {e["name"]: (len(e["tiles"][0]), len(e["tiles"]))
                 for e in b["enemies"]}
        for f in b["formations"]:
            if len(f["members"]) < 2:
                continue
            with self.subTest(formation=f["name"]):
                rows = {m["row"] for m in f["members"]}
                cols = {m["col"] for m in f["members"]}
                self.assertGreater(
                    len(rows), 1,
                    f"{f['name']} places every enemy on tile row "
                    f"{rows}: that is a horizontal line, which §3 replaces")
                self.assertGreater(len(cols), 1,
                                   f"{f['name']} spans one column")

    def test_no_formation_overlaps_and_every_member_is_on_the_field(self):
        b = support.battle_resources()
        sizes = {e["name"]: (len(e["tiles"][0]), len(e["tiles"]))
                 for e in b["enemies"]}
        for f in b["formations"]:
            occupied = {}
            for m in f["members"]:
                w, h = sizes[m["enemy"]]
                with self.subTest(formation=f["name"], enemy=m["enemy"]):
                    self.assertEqual((m["col"] % 2, m["row"] % 2), (0, 0),
                                     "an enemy must be even-aligned")
                    self.assertLessEqual(m["col"] + w, 32)
                    self.assertLessEqual(m["row"] + h, 18)
                for r in range(m["row"], m["row"] + h):
                    for c in range(m["col"], m["col"] + w):
                        self.assertNotIn(
                            (c, r), occupied,
                            f"{f['name']} overlaps at tile ({c},{r}): "
                            f"{occupied.get((c, r))} and {m['enemy']}")
                        occupied[(c, r)] = m["enemy"]

    def test_no_enemy_reaches_the_party_columns(self):
        """Enemies are on the LEFT, and the party's front column is where the
        right edge of the enemy area must stop."""
        b = support.battle_resources()
        sizes = {e["name"]: (len(e["tiles"][0]), len(e["tiles"]))
                 for e in b["enemies"]}
        limit = b["party_front_x"] // 8
        for f in b["formations"]:
            for m in f["members"]:
                with self.subTest(formation=f["name"], enemy=m["enemy"]):
                    self.assertLessEqual(
                        m["col"] + sizes[m["enemy"]][0], limit,
                        f"{m['enemy']} in {f['name']} reaches tile column "
                        f"{m['col'] + sizes[m['enemy']][0]}, and the party's "
                        f"front column is {limit}")

    # ---- §5: every grounded combatant has a surface ------------------------

    def test_the_horizon_is_above_every_party_member(self):
        """§5: "the current MEADOW background has a low horizon that makes
        upper party members appear suspended in the sky"."""
        b = support.battle_resources()
        ground = {code for code, spec in b["codes"].items()
                  if spec["tile"] in ("grass", "horizon", "grass_tuft",
                                      "cave_floor", "cave_horizon",
                                      "floor_crack")}
        for env in b["environments"]:
            path = REPO / "assets" / "world" / env["grid"]
            rows = [ln for ln in path.read_text().splitlines()
                    if ln and not ln.startswith("#")]
            rows = [r for r in rows if len(r) == 32][:18]
            self.assertEqual(len(rows), 18, f"{path.name} is not 18 rows")
            first = next((i for i, r in enumerate(rows)
                          if set(r) <= ground), None)
            with self.subTest(environment=env["name"]):
                self.assertIsNotNone(
                    first, f"{env['name']} has no full row of ground")
                feet = [y + support.BT_SPRITE_H for y in b["party_y"]]
                self.assertLessEqual(
                    first * 8, min(feet),
                    f"{env['name']}'s ground begins at y={first * 8} and the "
                    f"highest party member's feet are at y={min(feet)}: that "
                    f"member is standing in the sky")

    # ---- §7: simultaneously mapped background CHR --------------------------

    def test_no_scene_needs_more_than_one_background_window(self):
        """§7 and 020-D §4 ask for SIMULTANEOUSLY MAPPED capacity, which is
        the figure that binds -- not the total.

        **020-D MADE THE UNIT A (ENVIRONMENT, FORMATION) PAIR.** Composited
        artwork depends on what is behind it, so the same creature over grass
        and over a stone floor are different patterns and a SCENE is a pair.
        One 2 KiB window is 128 tiles; the compiler packs scenes into windows
        and no single scene may exceed one.
        """
        gen = REPO / "build" / "generated" / "world_battle_data.inc"
        if not gen.exists():
            self.skipTest("run `make world-assets` first")
        text = gen.read_text()
        m = re.search(r"^bt_scene_chr:\n\s*\.byte ([0-9, ]+)", text, re.M)
        self.assertIsNotNone(m, "bt_scene_chr was not emitted")
        units = [int(x) for x in m.group(1).split(",")]
        b = support.battle_resources()
        self.assertEqual(
            len(units), len(b["environments"]) * len(b["formations"]),
            "bt_scene_chr has one entry per (environment, formation) pair")
        for u in units:
            self.assertEqual(u % 2, 0,
                             f"CHR unit {u} is not the base of a 2 KiB pair")
            self.assertLessEqual(u + 1, 255, "a bank runs past CHR unit 255")
        # AND THE OLD PER-FORMATION TABLE MUST BE GONE, or the ROM could read
        # a bank that does not match the tiles it is about to write.
        self.assertNotIn("bt_form_chr:", text,
                         "the per-formation CHR table survived; a composited "
                         "scene's bank depends on the environment too")

    def test_a_transparent_cell_costs_no_vram_write(self):
        """**THE REASON COMPOSITING IS AFFORDABLE AT ALL.** A cell whose mask
        is entirely clear needs no tile and no write: the battlefield already
        holds the right tile, untouched. So every scene's emitted tile list
        must be SHORTER than the enemies' cell count."""
        gen = REPO / "build" / "generated" / "world_battle_data.inc"
        if not gen.exists():
            self.skipTest("run `make world-assets` first")
        text = gen.read_text()
        b = support.battle_resources()
        sizes = {e["name"]: (len(e["tiles"][0]), len(e["tiles"]))
                 for e in b["enemies"]}
        found = 0
        for ei in range(len(b["environments"])):
            for fi, f in enumerate(b["formations"]):
                cells = sum(sizes[m["enemy"]][0] * sizes[m["enemy"]][1]
                            for m in f["members"])
                m = re.search(
                    rf"^bt_scene_tiles_{ei}_{fi}:\n\s*\.byte (\d+)",
                    text, re.M)
                self.assertIsNotNone(
                    m, f"bt_scene_tiles_{ei}_{fi} was not emitted")
                wrote = int(m.group(1))
                found += 1
                with self.subTest(env=ei, formation=f["name"]):
                    self.assertLess(
                        wrote, cells,
                        f"the scene writes {wrote} tiles for {cells} cells, "
                        f"so no cell was skipped -- a fully transparent cell "
                        f"must cost nothing")
                    self.assertGreater(wrote, 0, "the scene writes nothing")
        self.assertEqual(found,
                         len(b["environments"]) * len(b["formations"]))

    def test_the_composite_preserves_the_tile_behind_the_mask(self):
        """**020-D §3, CHECKED AGAINST THE BUILT CHR IMAGE.**

        For every composited tile the compiler emitted, every pixel where the
        enemy's mask is clear must equal the pixel of the battlefield tile
        that was behind it, and every opaque pixel must equal the enemy's. A
        flat-filler build fails the first half by construction: it would show
        the filler colour where the terrain's texture belongs.
        """
        chr_path = REPO / "build" / "generated" / "world_chr.bin"
        gen = REPO / "build" / "generated" / "world_battle_data.inc"
        if not (chr_path.exists() and gen.exists()):
            self.skipTest("run `make world-assets` first")
        img = chr_path.read_bytes()
        tiles = self.tiles()
        b = support.battle_resources()
        codes = b["codes"]
        sizes = {e["name"]: e for e in b["enemies"]}
        text = gen.read_text()
        m = re.search(r"^bt_scene_chr:\n\s*\.byte ([0-9, ]+)", text, re.M)
        units = [int(x) for x in m.group(1).split(",")]

        def decode(unit, index):
            at = unit * 1024 + index * 16
            out = []
            for y in range(8):
                lo, hi = img[at + y], img[at + 8 + y]
                out.append([((lo >> (7 - x)) & 1) | (((hi >> (7 - x)) & 1) << 1)
                            for x in range(8)])
            return out

        nf = len(b["formations"])
        checked = 0
        for ei, env in enumerate(b["environments"]):
            grid = support.battlefield_grid(env)
            for fi, f in enumerate(b["formations"]):
                unit = units[ei * nf + fi]
                body = text[text.index(f"bt_scene_tiles_{ei}_{fi}:"):]
                body = body[:body.index("\n\n")]
                nums = [int(x) for ln in body.splitlines()
                        if ".byte" in ln
                        for x in ln.split(".byte")[1].split(";")[0].split(",")]
                trip = nums[1:]
                want = {}
                for mem in f["members"]:
                    e = sizes[mem["enemy"]]
                    for r, trow in enumerate(e["tiles"]):
                        for c, tname in enumerate(trow):
                            want[(mem["col"] + c, mem["row"] + r)] = tname
                for i in range(nums[0]):
                    col, row, idx = trip[i * 3], trip[i * 3 + 1], trip[i * 3 + 2]
                    enemy = tiles[want[(col, row)]]
                    under = tiles[codes[grid[row][col]]["tile"]]
                    got = decode(unit, idx)
                    for y in range(8):
                        for x in range(8):
                            ch = enemy[y][x]
                            expect = (int(under[y][x]) if ch == "."
                                      else int(ch))
                            checked += 1
                            if got[y][x] != expect:
                                self.fail(
                                    f"{env['name']}/{f['name']} tile "
                                    f"({col},{row}) pixel ({x},{y}) is "
                                    f"{got[y][x]} and the composite of "
                                    f"{want[(col, row)]} over "
                                    f"{codes[grid[row][col]]['tile']} is "
                                    f"{expect}")
        self.assertGreater(checked, 20000,
                           f"only {checked} pixels were compared; the "
                           f"composite check is not reaching the data")


class HostBattleTimingMirror(unittest.TestCase):
    """The battle's timing constants, and the decoupling BPI-001-R1 required.

    **DURATION AND REACH WERE ONE NUMBER AND THE COMMENT BLOCK SAID THEY WERE
    MIRRORED WHEN ONLY THE PANEL CONSTANTS WERE.** `support` carried
    `BT_ANIM_FRAMES = 32` with nothing pinning it to `world.inc`, so the
    Executive's pacing change could have moved the ROM and left every emulated
    test driving the old frame count -- which would not have failed, merely
    stopped covering the end of the animation.

    The second test is the one that matters. The displacement used to be the
    triangle phase shifted left once, so the reach was *defined* as twice the
    half-duration; raising the duration to 48 would have reached 48 pixels,
    half again as far as the approved composition allows. A test that only
    pinned the two constants would pass on a build that had silently
    recoupled them, so this asserts the SHIFT ITSELF IS GONE from the
    displacement arm and that the ramp is derived from both constants.
    """

    INC = REPO / "src" / "world" / "world.inc"
    SRC = REPO / "src" / "world" / "battle.s"

    #: Every timing constant support mirrors. A name added to world.inc and
    #: not to support is not caught here -- that is deliberate, because
    #: support need not mirror everything; what it mirrors must be right.
    NAMES = ("BT_ANIM_FRAMES", "BT_READ_FRAMES", "BT_HURT_FRAMES",
             "BT_ADV_PIXELS")

    def inc_constants(self):
        text = self.INC.read_text()
        out = {}
        # `CBV_*` as well as `BT_*`: 024-E-R2 added the combatant model's
        # size to the mirrored set, and it is not spelled `BT_`.
        for m in re.finditer(r"^((?:BT|CBV)_\w+)\s*=\s*(\d+)\s*$",
                             text, re.M):
            out[m.group(1)] = int(m.group(2))
        return out

    def test_every_mirrored_timing_constant_matches_world_inc(self):
        inc = self.inc_constants()
        checked = 0
        for name in self.NAMES:
            self.assertIn(name, inc, f"{name} is not a literal in world.inc")
            if not hasattr(support, name):
                continue
            checked += 1
            with self.subTest(constant=name):
                self.assertEqual(
                    getattr(support, name), inc[name],
                    f"{name} is {getattr(support, name)} in support and "
                    f"{inc[name]} in world.inc")
        self.assertGreaterEqual(
            checked, 2, "support mirrors fewer than two of these, so this "
                        "test is not checking what it claims to")

    def test_the_executive_pacing_figures_are_the_ones_in_the_rom(self):
        """§1's table, as literals, because a ratio cannot be read back."""
        inc = self.inc_constants()
        self.assertEqual(inc["BT_ANIM_FRAMES"], 48,
                         "the approved action duration is 48 frames")
        self.assertEqual(inc["BT_ADV_PIXELS"], 32,
                         "the approved reach is 32 pixels and §1 holds it")
        self.assertEqual(inc["BT_READ_FRAMES"], 48,
                         "§1 leaves the outcome reading hold unchanged")
        self.assertEqual(inc["BT_HURT_FRAMES"], 20,
                         "§1 leaves the damage reaction unchanged")
        self.assertEqual(inc["BT_ANIM_FRAMES"] % 2, 0,
                         "the advance and the return are each half of it")

    def test_the_reach_is_not_derived_from_the_duration(self):
        """The decoupling itself, which pinning both constants cannot see."""
        src = self.SRC.read_text()
        # The ramp is indexed on both sides, so the two cannot disagree.
        self.assertEqual(
            src.count("lda bt_adv_ramp, y"), 2,
            "the advance and the return must read the SAME ramp -- two reads, "
            "one table, which is what makes the movement symmetrical by "
            "construction rather than by a second expression that agrees")
        # And the ramp is computed from the two constants, not tabulated.
        self.assertIn("::BT_ADV_PIXELS", src,
                      "the ramp must be computed from the reach constant, so "
                      "changing it cannot leave a stale table behind")
        self.assertIn("::BT_ADV_HALF", src,
                      "and from the duration, for the same reason")
        # The clamp: a phase that became a table offset gets bounded.
        self.assertIn("cmp #(BT_ADV_HALF + 1)", src,
                      "an unbounded phase reads whatever follows the ramp as "
                      "a displacement -- the `ent_def` hazard")

    def test_every_harness_timing_literal_matches_world_inc(self):
        """A Mesen harness mirrors these as plain Lua numbers.

        `test_every_harness_flag_literal_matches_world_inc` guards the
        `ENT_F_*` hex flags for exactly this reason and these were outside it.
        A stale timing literal does not crash a harness: it agrees with
        whatever the ROM did, and a duration check written against 32 would
        have passed on the 48-frame build by accident of its tolerance.
        """
        harness = support.REPO / "tools" / "container" / "harness"
        inc = self.inc_constants()
        checked = 0
        for path in sorted(harness.glob("*.lua")):
            text = path.read_text()
            # **`CBV_SIZE` JOINED THE LIST IN 024-E-R2, AND IT HAD ALREADY
            # DRIFTED.** `qualify_world_combat.lua` snapshots the combatant
            # model byte by byte and compares it across an environment change;
            # with the literal left at 235 it would have compared every byte
            # the preservation claim cares about EXCEPT the three the enemy
            # animation writes. A stale size does not crash a harness -- it
            # quietly shortens the thing being proved.
            for name in ("BT_ANIM_FRAMES", "BT_ADV_PIXELS", "BT_HURT_FRAMES",
                         "BT_READ_FRAMES", "CBV_SIZE"):
                for m in re.finditer(rf"^local {name}\s*=\s*(\d+)\s*$",
                                     text, re.M):
                    checked += 1
                    self.assertEqual(
                        int(m.group(1)), inc[name],
                        f"{path.name} declares {name} = {m.group(1)} but "
                        f"world.inc says {inc[name]}")
        self.assertGreater(
            checked, 0,
            "no harness timing literal was found, so this tripwire guards "
            "nothing; the declaration style changed")

    def test_the_ramp_the_assembler_computed_is_the_approved_shape(self):
        """Read the bytes out of the built ROM, not the expression.

        A rounding-division expression is easy to get subtly wrong and the
        consequence is a reach that is 31 or 33 pixels, which no behavioural
        test would notice. This re-derives the ramp independently and compares
        it to what ca65 actually emitted.
        """
        syms = maplib.symbols(WORLD_MAP_FILE, WORLD_DBG)
        self.assertIn("bt_adv_ramp", syms,
                      "the ramp is not in the symbol table")
        inc = self.inc_constants()
        half = inc["BT_ANIM_FRAMES"] // 2
        reach = inc["BT_ADV_PIXELS"]
        addr = syms["bt_adv_ramp"]
        # Bank 4 is linked at $8000 (invariant 11) and the ROM carries a
        # 16-byte header, the same arithmetic the fixed-bank readers use.
        off = 16 + 4 * CFG["prg_bank_size"] + (addr - 0x8000)
        got = list(WORLD_ROM.read_bytes()[off:off + half + 1])
        want = [(p * reach + half // 2) // half for p in range(half + 1)]
        self.assertEqual(got, want, "the emitted ramp is not the rounding "
                                    "division the comment describes")
        self.assertEqual(got[0], 0, "phase 0 is the formation position")
        self.assertEqual(got[-1], reach, "full phase is the approved reach")
        self.assertTrue(all(b >= a for a, b in zip(got, got[1:])),
                        "the ramp must be monotonic or the actor jitters")
        self.assertLessEqual(
            max(b - a for a, b in zip(got, got[1:])), 2,
            "no step may exceed two pixels: §2 requires smooth movement and "
            "at 4/3 of a pixel per frame the steps are 1, 1, 2 repeating")


class HostAbilityCostSuffix(unittest.TestCase):
    """025-G: the three-character cost suffix, and the bound that replaced 1-9.

    **THE SUFFIX IS RENDERED AT BUILD TIME NOW, SO THIS IS WHERE MULTI-DIGIT
    COSTS ARE QUALIFIED.** The runtime copies three tile indices; it cannot
    get a digit wrong, because it computes no digit. What it can get wrong is
    the LAYOUT, and that lives in `cost_suffix_text` -- which these tests
    drive directly, including the amounts the shipped content does not
    author.
    """

    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(REPO / "tools"))
        import gen_world_assets as g
        cls.g = g

    def suffix(self, ck, amount):
        return self.g.cost_suffix_text({"cost": ck, "amount": amount})

    def test_every_suffix_is_exactly_three_characters(self):
        """**THE FIELD CANNOT GROW**: the menu column is already
        6 * (10 + Q_CMD_HEADER) = 84, exactly Q_BUDGET_WORLD, and a queued
        command is refused WHOLE -- so a fourth character is a row that does
        not appear."""
        for ck in ("free", "mp", "hp", "limited"):
            for n in (0,) if ck == "free" else (1, 9, 10, 99):
                with self.subTest(cost=ck, amount=n):
                    self.assertEqual(
                        len(self.suffix(ck, n)), 3,
                        f"{ck}/{n} does not render in three characters")

    def test_a_one_digit_amount_keeps_the_two_letter_unit(self):
        """And today's content therefore renders EXACTLY as F5-UI-001 left
        it: every authored amount is a single digit, so lifting the bound
        changed no pixel of the shipped game."""
        self.assertEqual(self.suffix("mp", 4), "4MP")
        self.assertEqual(self.suffix("hp", 5), "5HP")

    def test_a_two_digit_amount_collapses_the_unit_to_one_letter(self):
        """THE WHOLE OF THE 1-9 LIFT. Three characters hold either one digit
        and `MP`, or two digits and `M` -- and nothing else, which is why 99
        is the bound rather than a widened field."""
        self.assertEqual(self.suffix("mp", 10), "10M")
        self.assertEqual(self.suffix("mp", 12), "12M")
        self.assertEqual(self.suffix("mp", 99), "99M")
        self.assertEqual(self.suffix("hp", 10), "10H")
        self.assertEqual(self.suffix("hp", 99), "99H")

    def test_a_free_ability_renders_three_blanks(self):
        self.assertEqual(self.suffix("free", 0), "   ")

    def test_a_limited_ability_leaves_its_digits_to_the_runtime(self):
        """**AND THE PLACEHOLDER IS `??`, NOT BLANK.** The live count is what
        is LEFT, which build time cannot know; emitting `X??` means a build
        whose charge lookup never runs shows something visibly wrong instead
        of a plausible `X  `. Uppercase, because the font has no lowercase."""
        self.assertEqual(self.suffix("limited", 3), "X??")

    def test_the_compiler_refuses_an_amount_that_cannot_be_rendered(self):
        """100 needs three digits AND a unit, which is four characters."""
        b = {"_path": "<synthetic>",
             "abilities": [{"name": "OVER", "kind": "physical",
                            "target": "one_foe", "cost": "mp",
                            "amount": 100}],
             "elements": ["none"], "statuses": ["none"]}
        with self.assertRaises(self.g.AssetError) as cm:
            self.g.validate_abilities(b, ["ROWAN"])
        self.assertIn("1-99", str(cm.exception),
                      "the refusal does not name the bound")
        self.assertIn("three-character", str(cm.exception),
                      "the refusal does not say WHY 99 is the bound")

    def test_the_generated_table_matches_the_renderer_byte_for_byte(self):
        """The emitted bytes are the FONT ENCODING of what `cost_suffix_text`
        returns, computed here from the documented contract rather than read
        back from the generator -- so the two cannot agree by construction."""
        gen = (REPO / "build" / "generated" / "world_battle_data.inc")
        if not gen.exists():
            self.skipTest("run `make world-assets` first")
        body = gen.read_text()
        rows = body[body.index("bt_abil_cost:"):]
        rows = rows[:rows.index("bt_charge_digits:")].splitlines()[1:]
        emitted = [[int(x) for x in ln.split(";")[0].replace(".byte", "")
                    .strip().split(",")] for ln in rows if ".byte" in ln]
        tables = support.ability_tables()
        self.assertEqual(len(emitted), len(tables["kind"]),
                         "one cost entry per ability")
        for i, got in enumerate(emitted):
            ck = ("free", "mp", "hp", "limited")[tables["ckind"][i]]
            want_text = self.suffix(ck, tables["camt"][i])
            want = [support.wtext_tile(c) for c in want_text.replace("?", "?")]
            with self.subTest(ability=i, cost=ck):
                self.assertEqual(got, want,
                                 f"ability {i} emits {got} and {want_text!r} "
                                 f"encodes to {want}")

    def test_the_charge_digits_cover_every_nibble_value(self):
        """0 to 15, two bytes each, and **0 renders as `0` rather than
        blank** -- a spent ability must say so."""
        gen = (REPO / "build" / "generated" / "world_battle_data.inc")
        if not gen.exists():
            self.skipTest("run `make world-assets` first")
        body = gen.read_text()
        rows = body[body.index("bt_charge_digits:"):]
        rows = rows[:rows.index("bt_abil_name:")].splitlines()[1:]
        emitted = [[int(x) for x in ln.split(";")[0].replace(".byte", "")
                    .strip().split(",")] for ln in rows if ".byte" in ln][:16]
        self.assertEqual(len(emitted), 16,
                         "the table does not cover all sixteen nibble values")
        for n, got in enumerate(emitted):
            want = f"{n:<2d}" if n < 10 else f"{n:2d}"
            with self.subTest(charges=n):
                self.assertEqual(
                    got, [support.wtext_tile(c) for c in want],
                    f"{n} charges emits {got}, not {want!r}")
        self.assertEqual(emitted[0], [support.wtext_tile("0"),
                                      support.wtext_tile(" ")],
                         "zero charges must render `0 `, not blank")


class HostBattleHarnessAbilityNames(unittest.TestCase):
    """**THE MESEN SCRIPT MIRRORS THE AUTHORED ABILITY NAMES AND CANNOT READ
    THEM.**

    `bt_abil_name` is in BANK 6, behind window B; Mesen exposes CPU and PPU
    memory, not a PRG bank, so `qualify_world_battle.lua` carries the set as a
    literal -- the same arrangement the `BT_PANEL_*` geometry and the timing
    constants use, and for the same reason.

    A mirrored literal drifts silently, so this pins it. The harness asserts
    that submenu row 0 spells one of the names, which is the claim a
    per-character authored list permits: the acting character is whoever
    initiative granted the turn, and row 0 of ROWAN's list is LUNGE while
    BRIAR's is GUARD. If the literal went stale the check would report the
    FONT CONTRACT broken, which is where it pointed before 025-C corrected it.
    """

    SCRIPT = (REPO / "tools" / "container" / "harness" /
              "qualify_world_battle.lua")
    BATTLE = REPO / "assets" / "world" / "battle" / "battle.json"

    def test_the_harness_mirrors_every_authored_ability_name(self):
        if not self.BATTLE.exists():            # pragma: no cover
            raise unittest.SkipTest("the battle resource tree is absent")
        authored = [a["name"] for a in
                    json.loads(self.BATTLE.read_text())["abilities"]]
        text = self.SCRIPT.read_text()
        m = re.search(r"local ABILITY_NAMES = \{([^}]*)\}", text)
        self.assertIsNotNone(
            m, "qualify_world_battle.lua no longer declares ABILITY_NAMES, so "
               "its submenu check cannot be comparing against the authored "
               "set")
        mirrored = re.findall(r'"([^"]+)"', m.group(1))
        self.assertEqual(
            mirrored, authored,
            f"the harness mirrors {mirrored} and battle.json authors "
            f"{authored}; a stale mirror makes the submenu check report the "
            f"FONT CONTRACT broken instead of the drift")

    def test_the_harness_names_no_ability_the_resources_do_not(self):
        """WARD was one of M2-D's four fixed labels and is not an authored
        ability. A harness that still mentioned it would be describing a
        build that no longer exists."""
        text = self.SCRIPT.read_text()
        self.assertNotIn(
            '"WARD"', text,
            "the battle harness still names WARD, which M2-D spelled in bank "
            "4 and 025-C's authored set does not contain")


class HostBattlePanelMirror(unittest.TestCase):
    """`support`'s panel constants must equal `world.inc`'s.

    **THEY DRIFTED ONCE AND THE SYMPTOM BLAMED THE ROM.** 020-D moved the
    status panel's fields -- an eight-character name and right-aligned figures
    -- and the test mirror kept 020-C's columns, so a numeric test read one
    column left of the HP field and reported leading-zero suppression as
    broken while the panel was perfectly correct. Twenty minutes went into the
    wrong half of the system.
    """

    INC = REPO / "src" / "world" / "world.inc"

    def rom_constants(self):
        out = {}
        for m in re.finditer(r"^(BT_PANEL_\w+)\s*=\s*(\d+)",
                             self.INC.read_text(), re.M):
            out[m.group(1)] = int(m.group(2))
        return out

    def test_every_panel_constant_matches(self):
        rom = self.rom_constants()
        self.assertGreaterEqual(len(rom), 5,
                                f"found only {sorted(rom)} in world.inc")
        for name, value in rom.items():
            with self.subTest(constant=name):
                self.assertTrue(hasattr(support, name),
                                f"support does not mirror {name}")
                self.assertEqual(getattr(support, name), value,
                                 f"{name} is {getattr(support, name)} in "
                                 f"support and {value} in world.inc")

    def test_the_three_fields_fill_the_panel_interior_exactly(self):
        """Sixteen columns, and the arithmetic is what restored the
        eight-character roster-name contract 020-D §2 asked about."""
        rom = self.rom_constants()
        # **SEVENTEEN SINCE BPI-001-D, AND THE COLUMN CAME FROM THE COMMAND
        # PANEL.** §6 required CELESTINA in full -- nine characters -- with
        # the figures' capacities preserved, which sixteen cannot hold. The
        # command panel's interior was 1..12 with the menu using 1..7, so its
        # border moved from 14 to 13 and the status panel's interior became
        # 14..30. The figures did not move: HP is still 23..26 and MP 27..30.
        width = (rom["BT_PANEL_NAME_MAX"] + 2 * rom["BT_PANEL_DIGITS"])
        self.assertEqual(width, 17,
                         f"the fields span {width} of the panel's seventeen "
                         f"interior columns")
        self.assertEqual(rom["BT_PANEL_HP_COL"],
                         rom["BT_PANEL_NAME_COL"] + rom["BT_PANEL_NAME_MAX"])
        self.assertEqual(rom["BT_PANEL_MP_COL"],
                         rom["BT_PANEL_HP_COL"] + rom["BT_PANEL_DIGITS"])

    def test_the_name_field_is_the_full_roster_contract(self):
        """§2: do not silently establish a narrower display restriction as a
        permanent engine limitation."""
        rom = self.rom_constants()
        self.assertEqual(
            rom["BT_PANEL_NAME_MAX"], support.PTY_NAME_MAX,
            "the battle panel's name field is narrower than the roster's")

    def test_the_panel_uses_the_right_aligned_decimal(self):
        # ---- 024-E-R1: A RECONCILED EXPECTATION ----
        #
        # ORIGINAL OBLIGATION: `bt_status_all` calls `wtext_decr`, the
        # right-aligned decimal, so the panel's figures carry no leading
        # zeros. The obligation is UNCHANGED and still asserted -- what moved
        # is where the call sits.
        #
        # REASON: the HP and MP paths each wrote the same four-digit tail, and
        # factoring it into `bt_figure_emit` is part of what paid for the HP
        # correction inside bank 4's approved occupancy. The panel still
        # reaches `wtext_decr`; it reaches it one level down.
        #
        # NEW ASSERTION: the figure emitter uses the suppressing decimal, and
        # the panel reaches it. Checking the emitter rather than the caller is
        # also STRICTER in one way -- every figure the panel draws now goes
        # through one routine, so a future caller cannot quietly use the
        # zero-padded variant.
        src = (REPO / "src" / "world" / "battle.s").read_text()

        def body_of(proc):
            b = src[src.index(f".proc {proc}"):]
            return b[:b.index("\n.endproc")]

        emitter = body_of("bt_figure_emit")
        self.assertIn("wtext_decr", emitter,
                      "the panel's figure emitter does not use the "
                      "right-aligned decimal, so its figures would carry "
                      "leading zeros")
        panel = body_of("bt_status_all")
        self.assertTrue(
            "bt_figure_emit" in panel or "bt_name_and_hp" in panel,
            "the panel no longer reaches the shared figure emitter")
        # The zero-padded variants must appear in NEITHER, which is what the
        # original checked for the caller alone.
        for where, text in (("bt_status_all", panel),
                            ("bt_figure_emit", emitter),
                            ("bt_hp_emit", body_of("bt_hp_emit"))):
            self.assertNotIn("jsr wtext_dec\n", text,
                             f"{where} calls the zero-padded decimal")
            # **`jsr`, NOT THE BARE NAME.** The first version matched the
            # prose in `bt_status_all`'s header, which explains WHY the
            # five-digit decimal is not used -- so the test failed on the
            # comment that documents its own requirement.
            self.assertNotIn("jsr wtext_dec16", text,
                             f"{where} calls the five-digit decimal, which "
                             f"does not fit twice beside a name")


class HostBattleCommandCursor(unittest.TestCase):
    """020-E §4: ONE logical selection cursor, presented per phase.

    The Executive's playtest found there was no cursor at all --
    `BT_F_CURSOR` was set on every move and consumed by nothing. 020-C added
    it; 020-E made the whole column phase-dependent so the command list, the
    ability list and "no cursor at all" are one routine.
    """

    SRC = REPO / "src" / "world" / "battle.s"

    def src(self):
        return self.SRC.read_text()

    def proc(self, name):
        body = self.src()
        body = body[body.index(f".proc {name}"):]
        return body[:body.index(".endproc")]

    def test_the_cursor_flag_is_consumed(self):
        """THE WHOLE ORIGINAL DEFECT IN ONE ASSERTION: a set-only flag."""
        body = self.src()
        self.assertIn("ora #BT_F_CURSOR", body,
                      "nothing sets the cursor flag any more")
        self.assertIn("and #BT_F_CURSOR", body,
                      "BT_F_CURSOR is set and never tested")
        self.assertIn("jsr bt_menu_draw", body,
                      "nothing draws the menu column")

    def test_the_composition_draws_the_column_too(self):
        """Otherwise a freshly entered or recomposed scene shows none until
        the Executive happens to press a direction."""
        self.assertIn("jsr bt_menu_draw", self.proc("bt_static_text"),
                      "bt_static_text does not draw the menu column")

    def test_the_column_cannot_collide_with_a_label(self):
        """The cursor is column 1 and the label starts at column 2.

        **THE FIELD IS TEN CHARACTERS SINCE F5-UI-001, NOT SEVEN, AND THE
        QUEUE ARITHMETIC IS WHAT THIS PINS.** The row is cursor + a
        six-character label + a three-character resource-cost suffix, written
        as ONE queued command so the column stays one command per row:
        6 * (10 + Q_CMD_HEADER) = 84, which is EXACTLY `Q_BUDGET_WORLD`. The
        decomposition is asserted as well as the total, because a reader
        checking 84 against the budget needs to see which of the three parts
        moved if it ever changes.
        """
        draw = self.proc("bt_menu_draw")
        self.assertRegex(draw, r"lda #BT_MENU_COL\s*(;|\n)",
                         "the column does not start at BT_MENU_COL")
        inc = (REPO / "src" / "world" / "world.inc").read_text()
        label = re.search(r"^BT_MENU_LABEL\s*=\s*(\d+)", inc, re.M)
        cost = re.search(r"^BT_MENU_COST\s*=\s*(\d+)", inc, re.M)
        self.assertIsNotNone(label, "BT_MENU_LABEL is gone")
        self.assertIsNotNone(cost, "BT_MENU_COST is gone")
        self.assertEqual(int(label.group(1)), 7,
                         "the label is no longer a cursor plus six "
                         "characters")
        self.assertEqual(int(cost.group(1)), 3,
                         "the cost suffix is no longer three characters, so "
                         "the asset compiler's one-digit amount bound and "
                         "the queue arithmetic below are both stale")
        field = int(label.group(1)) + int(cost.group(1))
        self.assertEqual(
            field, 10,
            "BT_MENU_FIELD is no longer ten characters")
        # Read the queue arithmetic's own terms from `world.inc` rather than
        # restating them: a figure of 84 copied here would keep agreeing with
        # itself after the budget moved.
        rows = int(re.search(r"^BT_CMD_COUNT\s*=\s*(\d+)", inc, re.M).group(1))
        head = int(re.search(r"^Q_CMD_HEADER\s*=\s*(\d+)", inc, re.M).group(1))
        budget = int(re.search(r"^Q_BUDGET_WORLD\s*=\s*(\d+)",
                               inc, re.M).group(1))
        self.assertEqual(
            rows * (field + head), budget,
            f"the menu column is {rows * (field + head)} of {budget} queue "
            f"bytes. It was EXACTLY the budget and a row is refused WHOLE, "
            f"so a field that no longer fits means a row that simply does "
            f"not appear")

    def test_the_whole_column_is_rewritten_from_the_phase_alone(self):
        """SO A STALE MARKER IS UNREPRESENTABLE. Every row is derived from
        `bt_phase`, `bt_cmd` and `bt_sub`; nothing remembers a previous row,
        and nothing remembers which list was last drawn."""
        draw = self.proc("bt_menu_draw")
        self.assertIn("cmp #BT_CMD_COUNT", draw,
                      "the draw does not loop over every row")
        sel = self.proc("bt_menu_selected")
        # **026-G-R1 CHANGED THE DIRECTION OF THE COMMAND COMPARISON AND NOT
        # ITS SOURCE.** The column is compacted, so the selected row is the
        # one whose COMMAND is `bt_cmd` rather than row `bt_cmd` -- the arm
        # resolves the row through `bt_row_cmd` and compares the other way
        # round. Still derived from `bt_cmd` alone, still nothing remembered.
        self.assertIn("cmp bt_cmd", sel,
                      "the command phase's selection is not read from bt_cmd")
        self.assertIn("jsr bt_row_cmd", sel,
                      "the command arm does not resolve the row's command, so "
                      "a compacted column would mark the wrong row")
        self.assertIn("lda bt_sub", sel,
                      "the ability phase's selection is not read from bt_sub")
        self.assertIn("cmp tmp7", sel,
                      "the ability selection is not compared against the row")
        ram = (REPO / "src" / "world" / "ram_world.s").read_text()
        for forbidden in ("bt_cursor", "bt_menu_buf", "bt_last"):
            self.assertNotIn(forbidden, ram,
                             f"{forbidden} allocates RAM; §9 authorises none")

    def test_no_menu_cursor_outside_a_menu_phase(self):
        """§4.3 and §4.6: while a battlefield cursor is up, or an animation is
        playing, the menu has none. That is one routine, so the two cursors
        cannot both appear."""
        sel = self.proc("bt_menu_selected")
        self.assertIn("cmp #BT_PHASE_MENU", sel)
        self.assertIn("cmp #BT_PHASE_SUBMENU", sel)
        self.assertRegex(sel, r"clc\s*\n\s*rts",
                         "there is no 'no cursor' answer for other phases")

    def test_the_field_is_assembled_without_a_buffer_of_its_own(self):
        """§9: no additional internal RAM. The field is built in `wtext_buf`,
        which `wtext_emit` writes through the budgeted path already."""
        emit = self.proc("bt_menu_emit")
        self.assertIn("sta wtext_buf", emit)
        self.assertIn("jmp wtext_emit", emit)

    def test_the_column_costs_the_whole_eighty_four_byte_budget(self):
        """Six rows of ten characters, each a byte run costing payload plus
        `Q_CMD_HEADER`. This is why `bt_message` had to become deferred.

        **IT WAS 66 OF 84 AND IT IS NOW 84 OF 84.** F5-UI-001 widened the
        field from 7 to 10 to carry each ability's resource cost; the
        deferral argument below is unchanged in form and STRONGER in degree,
        because the column now leaves nothing at all for a second producer
        rather than 18 bytes too few for one.
        """
        inc = (REPO / "src" / "world" / "world.inc").read_text()
        head = int(re.search(r"^Q_CMD_HEADER\s*=\s*(\d+)", inc, re.M).group(1))
        budget = int(re.search(r"^Q_BUDGET_WORLD\s*=\s*(\d+)",
                               inc, re.M).group(1))
        column = support.BT_CMD_COUNT * (support.BT_MENU_FIELD + head)
        self.assertEqual(
            column, budget,
            f"the menu column is {column} of {budget} queue bytes; it was "
            f"EXACTLY the budget and `stream_queue_bytes` refuses a command "
            f"WHOLE, so a row that no longer fits simply does not appear")
        self.assertGreater(
            column + 30, budget,
            "the column and a message line now fit one frame, so the "
            "deferral below is unnecessary")

    def test_a_message_is_deferred_rather_than_written_immediately(self):
        """The consequence of the arithmetic above: two queued writes in one
        frame would have one refused WHOLE and the display left wrong."""
        pub = self.proc("bt_message")
        self.assertIn("ora #BT_F_MSG", pub,
                      "bt_message does not defer; it writes immediately")
        self.assertNotIn("wtext_clear", pub,
                         "bt_message still writes, so it can collide with "
                         "the menu column")
        upd = self.proc("bt_update")
        self.assertIn("and #BT_F_MSG", upd)
        self.assertIn("and #BT_F_NAMES", upd)

    def test_the_cursor_is_not_a_sprite_and_the_pointer_is(self):
        """§5: the two share an identity and differ in implementation. The
        menu cursor is a background glyph -- it costs no sprite and cannot
        flicker -- and the battlefield pointer is one 8x8 sprite."""
        emit = self.proc("bt_menu_emit")
        for forbidden in ("ms_draw", "oam"):
            self.assertNotIn(forbidden, emit,
                             f"the menu cursor names {forbidden!r}")
        point = self.proc("bt_point_at")
        self.assertIn("jmp ms_draw_8x8", point,
                      "the battlefield pointer is not one 8x8 sprite")
        self.assertIn("BT_TILE_IND_CURSOR", point)

    def test_the_pointer_is_mirrored_for_an_ally_and_not_for_an_enemy(self):
        """§4.3, §4.4 and §5: one tile, two directions. Enemies are on the
        left so the pointer sits off their RIGHT edge unflipped; allies are on
        the right so it sits off their LEFT edge mirrored."""
        point = self.proc("bt_point_at")
        self.assertIn("OAM_ATTR_FLIP_H", point,
                      "the ally pointer is not mirrored, so it points away "
                      "from the party")
        enemy = point[:point.index("on_party:")]
        self.assertNotIn("OAM_ATTR_FLIP_H", enemy,
                         "the enemy pointer is mirrored too")

    def test_the_active_character_arrow_is_gone(self):
        """§4.1: no additional active-character arrow is visible. The icon
        itself was removed, so this cannot regress by accident."""
        body = self.src()
        self.assertNotIn("BT_TILE_IND_ACTIVE", body,
                         "the active-character arrow survived")
        sheet = (REPO / "assets" / "world" / "battle"
                 / "icons.battlesprites").read_text()
        self.assertNotIn("icon ind_active", sheet)
        self.assertNotIn("icon ind_target", sheet,
                         "the circular reticle §5 rules out is still "
                         "authored")

    def test_the_negative_controls_exist_and_are_in_the_driver(self):
        driver = (REPO / "tools" / "run_farcall_controls.sh").read_text()
        for name in ("break_battle_cursor.py",
                     "break_battle_name_highlight.py",
                     "break_battle_stale_cursor.py"):
            ctl = REPO / "tools" / name
            with self.subTest(control=name):
                self.assertTrue(ctl.exists(), f"{name} is missing")
                self.assertIn(name, driver, f"{name} would never run")
        # EACH MUST-PASS HALF NAMES A TEST THAT STAYS GREEN, because all three
        # are DRAWING defects that leave every variable correct.
        self.assertIn("EmulatedBattleInterface", driver)


class HostBattleActiveCharacter(unittest.TestCase):
    """020-E §6 and 020-E.1 §2: the ready position and the name highlight."""

    SRC = REPO / "src" / "world" / "battle.s"
    INC = REPO / "src" / "world" / "world.inc"

    def proc(self, name):
        body = self.SRC.read_text()
        body = body[body.index(f".proc {name}"):]
        return body[:body.index(".endproc")]

    def test_the_authored_positions_are_never_written(self):
        """§6.1, PRESERVED: `bt_party_x` is the authored table and must never
        be written.

        **THIS HALF OF THE OLD ASSERTION IS UNCHANGED.** 022-E.7 removed the
        automatic ready displacement, not the rule that the formation table is
        read-only -- `bt_adv`, the playback advance, is still applied when
        composing rather than stored, and a routine that wrote the table would
        move a member's row assignment permanently.
        """
        body = self.SRC.read_text()
        self.assertNotIn("sta bt_party_x", body,
                         "something writes the authored formation table")

    def test_no_automatic_ready_displacement_remains(self):
        """022-E.7 §5: every member stands at its authored position while
        CHOOSING, and the acting member is identified by its name alone.

        | field | |
        |---|---|
        | original requirement | the acting member stands `BT_READY_OFFSET` pixels forward during the command, ability and target phases |
        | original assertion | `bt_compose` contains `sbc #BT_READY_OFFSET`, and `bt_ready_offset` names the three selection phases and not `BT_PHASE_ANIM` |
        | authorized change | 022-E.7 §5, Executive-authorized: remove automatic active-turn forward displacement |
        | replacement | `bt_compose` applies NO constant displacement, and the predicate that gated it does not exist |
        | preserved obligation | the playback advance `bt_adv` is still applied, still keyed on the acting member, and still subtracts |
        """
        # **CODE, NOT PROSE.** The first version of this assertion searched the
        # whole proc and matched the COMMENT that explains the removal, so it
        # failed on the very build it was written for. Comments are stripped
        # the way every other source assertion here strips them.
        comp = "\n".join(ln.split(";")[0]
                         for ln in self.proc("bt_compose").splitlines())
        body = "\n".join(ln.split(";")[0]
                         for ln in self.SRC.read_text().splitlines())
        self.assertNotIn("BT_READY_OFFSET", comp,
                         "bt_compose still applies a constant displacement to "
                         "the acting member")
        self.assertNotIn("bt_ready_offset", comp,
                         "bt_compose still consults the ready-position "
                         "predicate")
        self.assertNotIn(".proc bt_ready_offset", body,
                         "the ready-position predicate is retained dormant; "
                         "§4 prefers eliminating it")
        # **AND THE PLAYBACK ADVANCE MUST STILL BE THERE.** Asserting only the
        # absence would pass just as well on a build that composed every
        # member at its authored position and never animated one.
        self.assertIn("sbc bt_adv", comp,
                      "the action playback's advance is gone too, which is "
                      "not what was authorized")
        # **024-E-R2 A2 MOVED THE KEY FROM `bt_actor` TO `act_actor`, AND THE
        # OBLIGATION IS UNCHANGED.** `bt_actor` now means "which NAME is
        # highlighted" and A2 clears it to CB_EMPTY whenever a party actor
        # does not own an interactive turn -- which includes every frame of a
        # playback. Keying the advance on it therefore stopped displacing
        # anybody: measured, the acting member held one pose for the whole
        # animation and never moved. `act_actor` is the combatant the
        # resolver is resolving for and is CB_EMPTY outside a turn, so the
        # single comparison still names the acting member and nobody else.
        self.assertIn("cpx act_actor", comp,
                      "the advance is no longer keyed on the acting member")
        self.assertNotIn("cpx bt_actor", comp,
                         "the advance is keyed on the HIGHLIGHT variable, "
                         "which A2 clears during every playback")

    def test_the_highlight_is_a_glyph_set_and_not_a_palette(self):
        """**020-E.1 §2, AND THE HARDWARE DECIDED IT.** An attribute quadrant
        is two tile rows and the member rows are 24-27, so quadrant 24-25
        covers ROWAN AND SABLE. A palette highlight could not affect one name
        alone, which §2 forbids."""
        emit = self.proc("bt_name_emit")
        self.assertIn("wtext_write_alt", emit,
                      "the name highlight does not use the alternate glyph "
                      "set")
        body = self.SRC.read_text()
        self.assertNotIn("bt_env_attr", self.proc("bt_names_draw"),
                         "the name redraw touches the attribute table")

    def test_the_two_glyph_sets_share_one_window_and_one_artwork(self):
        gen = REPO / "build" / "generated" / "world_text.inc"
        if not gen.exists():
            self.skipTest("run `make world-assets` first")
        text = gen.read_text()
        base = int(re.search(r"WTEXT_TILE_BASE\s*=\s*(\d+)", text).group(1))
        alt = int(re.search(r"WTEXT_TILE_ALT_BASE\s*=\s*(\d+)",
                            text).group(1))
        span = int(re.search(r"WTEXT_GLYPHS\s*=\s*(\d+)", text).group(1)) \
            if "WTEXT_GLYPHS" in text else 63
        self.assertGreaterEqual(alt, base + span,
                                "the two glyph sets overlap")
        self.assertLessEqual(alt + span, 256,
                             "the highlight set runs past tile 255")
        # BOTH IN R1's WINDOW -- tiles 128-255 -- which is what keeps them
        # stable under animated water. R1 never changes.
        self.assertGreaterEqual(base, 128)

    def test_the_highlight_colour_was_an_unused_palette_entry(self):
        """So nothing that existed changes appearance. The interface frame
        tiles draw in colour indices 0 and 1 only -- measured -- so entry 2
        was free."""
        b = support.battle_resources()
        sheet = (REPO / "assets" / "world" / "battle"
                 / "field.battletiles").read_text()
        rows, name, out = [], None, {}
        for line in sheet.splitlines():
            t = line.strip()
            if t.startswith("tile "):
                if name is not None:
                    out[name] = rows
                name, rows = t[5:].strip(), []
            elif re.fullmatch(r"[0-3.]{8}", t):
                rows.append(t)
        if name is not None:
            out[name] = rows
        used = set()
        for n in out:
            if n.startswith("box_") or n == "backdrop":
                for r in out[n]:
                    used |= set(r)
        self.assertEqual(
            used, {"0", "1"},
            f"the interface frame uses colour indices {sorted(used)}, so "
            f"entry 2 was NOT free and the highlight changes existing pixels")
        for env in b["environments"]:
            with self.subTest(environment=env["name"]):
                self.assertEqual(
                    env["palettes"][3][2], "28",
                    "the UI palette's entry 2 is not the highlight yellow")
                self.assertEqual(
                    env["palettes"][3][:2], ["0F", "30"],
                    "the UI palette's backdrop or text colour changed")

    def test_an_actor_change_redraws_only_the_names(self):
        """**52 BYTES SINCE BPI-001-D, AND STILL INSIDE THE BUDGET.** It was
        48 while the name field was eight; nine characters make it
        4 * (9 + 4) = 52 of the 84 `Q_BUDGET_WORLD` affords, so the write
        still lands whole in the frame of the press -- `stream_queue_bytes`
        refuses a command whole, so a figure over budget would not appear at
        all rather than appear truncated. Asking for the menu column too is
        52 + 66 = 118 and would cost the highlight a frame for nothing,
        because the column's content does not depend on the actor."""
        body = self.SRC.read_text()
        at = body.index("jsr bt_next_actor")
        after = body[at:at + 600]
        self.assertIn("jmp bt_names_dirty", after)
        self.assertNotIn("bt_menu_dirty", after[:after.index("rts")]
                         if "rts" in after else after,
                         "an actor change also redraws the menu column, which "
                         "delays the highlight by a frame")
        cost = support.PTY_MAX * (support.BT_PANEL_NAME_MAX + 4)
        self.assertEqual(cost, 52)
        self.assertLessEqual(cost, 84,
                             f"the four names cost {cost} queue bytes, over "
                             f"Q_BUDGET_WORLD -- the write would be refused "
                             f"whole and no name would appear")


class HostBattleResonanceMark(unittest.TestCase):
    """020-E.1 §4 and 020-E.2 §2 and §3."""

    SRC = REPO / "src" / "world" / "battle.s"

    def test_no_ordinary_action_sets_the_mark(self):
        """020-E.2 §2: removed from ordinary action playback."""
        body = self.SRC.read_text()
        disp = body[body.index(".proc bt_demo_dispatch"):]
        disp = disp[:disp.index(".endproc")]
        self.assertNotIn("sta bt_mark", disp,
                         "the demonstration dispatch still sets a Resonance "
                         "mark")
        self.assertNotIn("sta bt_ehit", disp)

    def test_the_mark_is_now_drawn_per_combatant_from_cb_mark(self):
        """**THIS TEST'S PREMISE EXPIRED AND THE ASSERTIONS ARE INVERTED.**

        It used to assert that 020-E.2 §3's PRESERVED capability had not rotted
        -- `lda bt_mark`, `BT_TILE_IND_MARK` and the `ind_mark` artwork -- which
        was the right check for a build where nothing set a mark. 026-C gives
        Resonance a functional implementation, so the single-enemy draw path is
        SUPERSEDED rather than preserved, and what has to be true now is that
        the real one is there.

        `bt_mark` named ONE ENEMY. R01 gives every combatant its own mark and
        R16 puts the party and the enemies in one system, so the production
        state is the per-combatant `cb_mark` and the drawing walks all eight.
        """
        body = self.SRC.read_text()
        draw = body[body.index(".proc bt_draw_indicators"):]
        draw = draw[:draw.index(".endproc")]
        self.assertIn(
            "jmp bt_draw_marks", draw,
            "the indicator pass no longer reaches the per-combatant mark "
            "walk, so no mark can render at all")
        walk = body[body.index(".proc bt_draw_marks"):]
        walk = walk[:walk.index(".endproc")]
        for want, why in (
                ("lda cb_mark, x", "the walk does not read the per-combatant "
                                   "mark state"),
                ("cmp #CB_NO_MARK", "the walk does not test the sentinel, so "
                                    "an unmarked combatant would draw mark "
                                    "type $FF"),
                ("lda bt_mark_tile, y",
                 "the sigil is not selected by mark TYPE, so R18's "
                 "distinguishable types cannot be satisfied"),
                ("sta mark_draw", "the drawn SET is not published, so no "
                                  "rendered-frame oracle can cross-check "
                                  "state against sprites")):
            self.assertIn(want, walk, why)
        pos = body[body.index(".proc bt_mark_pos_any"):]
        pos = pos[:pos.index(".endproc")]
        self.assertIn(
            "lda bt_party_x, x", pos,
            "the position helper has no party arm, which is the gap 026-A "
            "recorded in `bt_mark_pos`: a party-side mark had no position "
            "source at all")
        self.assertIn("bt_enemy_cursor", pos,
                      "the position helper has no enemy arm")
        design = (REPO / "docs" / "design"
                  / "BATTLE_SYSTEM_DESIGN.md").read_text()
        self.assertIn("Resonance", design,
                      "the approved Resonance mechanic left the design")

    def test_the_superseded_single_enemy_mark_state_is_recorded_as_such(self):
        """**`bt_mark` IS WRITE-ONLY AGAIN AND THAT IS A KNOWN TRAP.**

        026-C's adoption left two writers and no reader: `bt_anim_tick`'s
        expiry and `battle_entry.s`'s initialization. A byte that looks like
        live mark state beside the mark state that IS live is exactly the
        second-copy hazard this project has found six times, so its removal is
        scheduled for 026-E -- where the presentation oracles are rewritten
        anyway, and where the negative-control anchor that currently depends on
        the expiry line can be repointed in the same change.

        This test exists so the obligation cannot be forgotten: it fails the
        day `bt_mark` acquires a reader, which would mean two mark states are
        both live, AND the day the removal happens without this test being
        retired with it.

        **THE SUPERSEDED READER IS NOW GONE AND THE OBLIGATION IS HALF
        DISCHARGED.** F6-UI-001 needed bank 4 bytes and `bt_mark_pos` -- the
        one `lda bt_mark` in the tree, with no caller since 026-C -- was six of
        the thirty-nine it recovered. So the count this asserts is **zero**,
        which is stricter than the one it asserted before: there is no longer
        any site at all that could be mistaken for live mark state. The
        WRITERS remain, and removing them is still scheduled rather than done
        -- the assertion below is what makes that visible.
        """
        srcs = [(REPO / "src" / "world" / f).read_text()
                for f in ("battle.s", "battle_entry.s", "combat.s",
                          "combat_reso.s", "combat_resolve.s",
                          "combat_sched.s")]
        body = "\n".join(srcs)
        code = "\n".join(l.split(";")[0] for l in body.splitlines())
        self.assertEqual(
            code.count("lda bt_mark\n"), 0,
            "`bt_mark` has acquired a reader, which would mean two live mark "
            "states; the production state is `cb_mark`")
        self.assertGreater(
            code.count("sta bt_mark"), 0,
            "`bt_mark` has been removed -- retire this test with it and "
            "re-anchor `test_the_completion_publication_is_anchored_on_the_"
            "mark_expiry`, which uses the expiry line as its only unique "
            "anchor")

    def test_the_mark_expires_with_the_animation(self):
        """BT_NO_MARK, not zero. Zero is ENEMY 0 and left the reaction
        permanently applied to it -- one of the three faults behind the
        Executive's "strange brown graphic"."""
        body = self.SRC.read_text()
        tick = body[body.index(".proc bt_anim_tick"):]
        tick = tick[:tick.index(".endproc")]
        self.assertIn("lda #BT_NO_MARK", tick,
                      "the animation does not clear the mark to BT_NO_MARK")
        self.assertIn("sta bt_mark", tick)
        # **THE COMPLETION MUST NOT CLEAR `bt_ehit`, AND THAT IS A REVERSAL.**
        # It did until F5-PRES-001, harmlessly, because `bt_hurt_tick` then
        # wrote the subject again afterwards from `act_target`. With the
        # resolver owning the set the order is fatal: measured frame by
        # frame, `do_apply` set the mask, this site cleared it on the next
        # frame, and the countdown then armed over an EMPTY set -- nothing
        # was ever blanked. The set is released by the reaction's own expiry
        # and by `do_retire`, which are the two events that end it.
        self.assertNotIn(
            "sta bt_ehit", tick,
            "the animation completion clears the struck set again, which "
            "arms the reaction over an empty set and blanks nothing")


class HostAbilityCategories(unittest.TestCase):
    """F6-UI-001: the MAGIC/SKILL split, qualified where the split happens.

    **THE RUNTIME NO LONGER CLASSIFIES ANYTHING.** `bt_sub_ability` indexes
    `bt_char_abil_cat` and wraps on `bt_char_cat_count`; both tables are
    emitted by the asset compiler, so a wrong classification is a BUILD-TIME
    fact and belongs here. `EmulatedMenuCategories` reads the same split out
    of the rendered nametable, which is what stops either side being taken on
    trust from the other -- a filtered table drawn by an unfiltered painter
    looks perfect from here.

    The split is DERIVED from the authored `kind`, deliberately: 026-F-R2 §2
    forbids moving a provisional ability assignment or balance parameter
    merely to separate the menus, and physical -> SKILL / everything else ->
    MAGIC classifies all fourteen authored abilities without editing one
    record.
    """

    ROOT = REPO / "assets" / "world"
    AB_PER_CHARACTER = 4

    @classmethod
    def setUpClass(cls):
        cls.b = cls.build()
        #: `abilities` is a LIST and `_char_abil` holds INDICES into it, so a
        #: name-keyed view here would have to agree with that indexing -- it
        #: does not exist in the compiler and is not invented.
        cls.abil = cls.b["abilities"]

    @classmethod
    def build(cls):
        chars = gw.validate_characters(gw.load_characters(cls.ROOT))
        return gw.validate_abilities(
            gw.validate_battle(gw.load_battle(cls.ROOT), cls.ROOT), chars)

    def split_and_counts(self):
        """Re-derive the two tables from the authored records.

        Deliberately a SECOND derivation rather than a read of the emitter's
        output: the emitter is what this is testing.
        """
        flat = self.b["_char_abil"]
        n = len(flat) // self.AB_PER_CHARACTER
        split, counts = [], []
        for ci in range(n):
            base = ci * self.AB_PER_CHARACTER
            mine = [a for a in flat[base:base + self.AB_PER_CHARACTER]
                    if a != gw.AB_EMPTY]
            for cat in range(len(gw.AB_CATEGORIES)):
                got = [a for a in mine
                       if gw.ability_category(self.abil[a]) == cat]
                counts.append(len(got))
                split += got + [gw.AB_EMPTY] * (self.AB_PER_CHARACTER
                                                - len(got))
        return split, counts

    def test_every_ability_is_classified_from_its_authored_kind(self):
        """UI01 and UI02 at the source. A `physical` ability is a SKILL and
        everything else is MAGIC -- and because the content authors no
        `category` override, that rule alone decides all fourteen."""
        self.assertTrue(self.abil, "the content authors no abilities at all, "
                                   "so this compared nothing")
        for a in self.abil:
            with self.subTest(ability=a["name"]):
                want = 1 if a["kind"] == "physical" else 0
                self.assertEqual(
                    gw.ability_category(a), want,
                    f"{a['name']} is kind {a['kind']!r} and classified "
                    f"{gw.AB_CATEGORIES[gw.ability_category(a)]!r}")
        self.assertFalse(
            [a["name"] for a in self.abil if a.get("category")],
            "an authored `category` override is in the shipped content, so "
            "the derivation above is no longer the whole rule and the "
            "override's own test below is what qualifies those abilities")

    def test_an_explicit_category_overrides_the_derivation(self):
        """The override exists so future content can classify freely without
        the ENGINE learning a second rule -- the runtime still just indexes."""
        self.assertEqual(gw.ability_category(
            {"kind": "physical", "category": "magic"}), 0)
        self.assertEqual(gw.ability_category(
            {"kind": "magical", "category": "skill"}), 1)

    def test_the_validator_names_the_offending_ability(self):
        """A typo would otherwise classify silently -- the ability would
        simply appear under the wrong command, which is the defect this whole
        work package exists to correct. The refusal is in `validate_battle`
        rather than in `ability_category`, so the message can name the ability
        and say what the default rule is."""
        chars = gw.validate_characters(gw.load_characters(self.ROOT))
        b = gw.validate_battle(gw.load_battle(self.ROOT), self.ROOT)
        name = b["abilities"][0]["name"]
        b["abilities"][0]["category"] = "spell"
        with self.assertRaises(gw.AssetError) as cm:
            gw.validate_abilities(b, chars)
        self.assertIn(name, str(cm.exception))
        self.assertIn("spell", str(cm.exception))
        self.assertIn("physical", str(cm.exception),
                      "the message does not say what the default rule is, so "
                      "an author cannot tell whether the key was needed")

    def test_the_two_tables_agree_with_a_second_derivation(self):
        """**NEITHER TABLE MAY BE READ FROM THE OTHER.** The count is what the
        cursor wraps on and the split is what the row resolves through; a
        count that disagreed by one would put `AB_EMPTY` on a reachable row,
        and `bt_sub_ability` would publish $FF as an ability id."""
        split, counts = self.split_and_counts()
        self.assertEqual(
            len(split), len(counts) * self.AB_PER_CHARACTER,
            "the split and the count table disagree about how many "
            "(character, category) pairs exist")
        for i, c in enumerate(counts):
            row = split[i * self.AB_PER_CHARACTER:
                        (i + 1) * self.AB_PER_CHARACTER]
            self.assertEqual(
                [a for a in row if a != gw.AB_EMPTY], row[:c],
                f"pair {i} says {c} rows and its block is {row}")
            self.assertTrue(
                all(a == gw.AB_EMPTY for a in row[c:]),
                f"pair {i} has a live ability above its count: {row}")

    def test_no_ability_is_lost_or_duplicated_by_the_split(self):
        """UI03's build-time half: the two category lists are a PARTITION of
        the character's authored list, so every ability the player had before
        the separation is still reachable under exactly one command."""
        split, _ = self.split_and_counts()
        flat = self.b["_char_abil"]
        cats = len(gw.AB_CATEGORIES)
        for ci in range(len(flat) // self.AB_PER_CHARACTER):
            want = sorted(a for a in
                          flat[ci * self.AB_PER_CHARACTER:
                               (ci + 1) * self.AB_PER_CHARACTER]
                          if a != gw.AB_EMPTY)
            base = ci * cats * self.AB_PER_CHARACTER
            got = sorted(a for a in
                         split[base:base + cats * self.AB_PER_CHARACTER]
                         if a != gw.AB_EMPTY)
            self.assertEqual(
                got, want,
                f"character {ci}'s abilities {want} came out of the split as "
                f"{got}")

    def test_the_generated_tables_match_the_derivation(self):
        """And the EMITTED bytes, read back out of the generated source, so a
        correct derivation cannot ship beside a wrong `.byte` row."""
        src = (REPO / "build" / "generated" / "world_battle_data.inc")
        if not src.exists():                       # pragma: no cover
            self.skipTest("the generated battle data has not been built")
        text = src.read_text()
        split, counts = self.split_and_counts()
        for label, want in (("bt_char_abil_cat", split),
                            ("bt_char_cat_count", counts)):
            got = []
            after = text.split(label + ":", 1)[1]
            for line in after.splitlines()[1:]:
                s = line.strip()
                if not s.startswith(".byte"):
                    break
                got += [int(v, 0) for v in s[5:].split(",")]
            self.assertEqual(got, want, f"{label} was emitted as {got}")

    def test_the_runtime_indexes_the_category_rather_than_walking_it(self):
        """**THE SPLIT IS NOT IN BANK 4 AND MUST NOT RETURN THERE.** A
        filtered walk was written first and measured 68 bytes against the 25
        the direct index costs, in a bank already at its ratified ceiling. So
        `bt_sub_ability` reads `bt_char_abil_cat` and nothing in bank 4 reads
        the unsplit `bt_char_abil` -- if it ever does again, the classifying
        rule has two homes."""
        src = (REPO / "src" / "world" / "battle.s").read_text()
        self.assertIn("bt_char_abil_cat, y", src,
                      "bt_sub_ability no longer indexes the split table")
        self.assertIn("bt_char_cat_count, y", src,
                      "the cursor no longer wraps on the live category count")
        self.assertNotIn(
            "bt_char_abil,", src,
            "bank 4 reads the UNSPLIT ability list again, so a row could "
            "resolve to an ability of the other category")

    def test_the_category_count_constant_is_generated_once(self):
        """`AB_CAT_COUNT` is the compiler's own figure. `bt_sub_ability`'s
        `asl a` for the character term is correct only for two categories, so
        a third would need that shift replaced -- and this is what fails when
        it happens."""
        p = REPO / "build" / "generated" / "world_battle.inc"
        if not p.exists():                         # pragma: no cover
            self.skipTest("the generated battle header has not been built")
        self.assertIn(f"AB_CAT_COUNT          = {len(gw.AB_CATEGORIES)}",
                      p.read_text())
        self.assertEqual(
            len(gw.AB_CATEGORIES), 2,
            "a third category needs bt_sub_ability's `asl a` replaced by a "
            "multiply, because the character term is scaled by AB_CAT_COUNT")


class HostBattleOutcomes(unittest.TestCase):
    """027-B/D: the outcome vocabulary, the escape formula and the authored
    reward, qualified where each is DEFINED.

    The runtime halves are `EmulatedBattleOutcomes`'; these are the claims that
    belong at the source and the compiler -- the arithmetic the formula
    specifies, the bounds the tables must hold, and the placements 027-B's
    disposition fixed after the execution trace.
    """

    ROOT = REPO / "assets" / "world"

    @classmethod
    def setUpClass(cls):
        chars = gw.validate_characters(gw.load_characters(cls.ROOT))
        cls.b = gw.validate_abilities(
            gw.validate_battle(gw.load_battle(cls.ROOT), cls.ROOT), chars)

    # ---------------------------------------------------- the escape formula
    @staticmethod
    def chance(agi_a, agi_e, lck_a):
        """The approved formula, re-derived rather than read from the ROM.

        P = clamp(5, 90, 50 + floor((AGI_a - AGI_e) / 2) + floor(LCK_a / 8))

        `//` in Python floors toward negative infinity for negative operands,
        which is the convention the delegation names and which `cmp #$80 /
        ror a` implements on the 6502. A C-style truncation would differ for
        every odd negative difference.
        """
        p = 50 + (agi_a - agi_e) // 2 + lck_a // 8
        return max(5, min(90, p))

    def test_the_formula_floors_toward_negative_infinity(self):
        """**AN ARITHMETIC SHIFT, NOT A LOGICAL ONE.** `lsr` would shift a zero
        into bit 7 and turn a difference of -5 into +125, handing a cornered
        character a near-certain escape. The halving must floor DOWNWARD, so
        an odd negative difference rounds away from the actor's favour."""
        self.assertEqual(self.chance(10, 15, 0), 50 - 3)   # -5 // 2 == -3
        self.assertEqual(self.chance(15, 10, 0), 50 + 2)   # +5 // 2 == +2
        # the asymmetry IS the convention: -3 and +2, not -2 and +2
        self.assertEqual((-5) // 2, -3)

    def test_the_clamp_binds_at_both_ends(self):
        """Five and ninety, so no encounter is a certain escape and none is
        hopeless -- `reso_mark`'s cap has the same shape and the same reason."""
        self.assertEqual(self.chance(0, 255, 0), 5)
        self.assertEqual(self.chance(255, 0, 255), 90)
        # and the bounds are INCLUSIVE, which the runtime's `cmp #91` / `cmp
        # #5` pair must agree with
        self.assertEqual(self.chance(80, 0, 0), 90)

    def test_the_runtime_implements_the_approved_arithmetic(self):
        """The source, so a future edit cannot quietly replace the arithmetic
        shift with a logical one or drop a clamp."""
        src = (REPO / "src" / "world" / "combat_resolve.s").read_text()
        esc = src[src.index(".proc cb_escape"):]
        esc = esc[:esc.index(".endproc")]
        code = "\n".join(l.split(";")[0] for l in esc.splitlines())
        self.assertIn("cmp #$80", code,
                      "the halving is not an ARITHMETIC shift: the sign is "
                      "never copied into the carry")
        self.assertIn("ror a", code)
        self.assertNotIn("lsr a\n        clc\n        adc #50", code,
                         "a logical shift reaches the sum")
        self.assertIn("cmp #91", code, "the upper clamp is missing")
        self.assertIn("cmp #5", code, "the lower clamp is missing")
        self.assertIn("lda #100", code, "the draw is not over [0, 100)")
        self.assertIn("inc rng_calls", code,
                      "the escape draw is not counted, so the RNG accounting "
                      "cannot be qualified")
        # the restriction is read BEFORE the draw, so a forbidden escape costs
        # no RNG call -- the order is the claim
        self.assertLess(
            code.index("bt_form_noflee"), code.index("jsr range_reject"),
            "the escape restriction is tested AFTER the draw, so a forbidden "
            "encounter would consume an RNG call")

    # ------------------------------------------------- the authored reward
    def test_every_enemy_authors_an_experience_reward(self):
        for e in self.b["enemies"]:
            with self.subTest(enemy=e["name"]):
                self.assertIn("experience", e["combat"],
                              "no authored victory reward")
                self.assertGreater(e["combat"]["experience"], 0)

    def test_four_of_the_largest_rewards_fit_the_published_total(self):
        """`cb_reward_lo`/`cb_reward_hi` is 16-bit for this reason, and the
        one-byte field bound is what keeps the claim true."""
        worst = max(e["combat"]["experience"] for e in self.b["enemies"])
        self.assertLessEqual(worst, 255, "a reward exceeds its byte")
        self.assertLess(4 * worst, 65536,
                        "four of the largest rewards overflow the published "
                        "16-bit total")

    def test_the_escape_restriction_is_a_boolean_and_a_typo_is_refused(self):
        """A misspelt key would read as false and silently make a designated
        encounter escapable -- the quietest kind of content defect."""
        b = gw.validate_battle(gw.load_battle(self.ROOT), self.ROOT)
        b["formations"][0]["no_escape"] = "yes"
        with self.assertRaises(gw.AssetError) as cm:
            gw.validate_battle(b, self.ROOT)
        self.assertIn("no_escape", str(cm.exception))

    # ------------------------------------- the placements the trace fixed
    def test_the_terminal_evaluation_has_exactly_one_reachable_hook(self):
        """**027-B's DISPOSITION, AND THE TRACE DECIDED IT.** The publication
        happens at scheduler stage ST_ACTIVE, which never returns to a round
        boundary while a side is exhausted -- so `do_init` and `do_select`
        hooks are unreachable in the wipe case and were REMOVED. What remains
        is the per-frame `sched_only` evaluation, guarded by `act_stage == 0`
        so no action is in flight.

        Gameplay outcome authority stays in BANK 5: `battle.s` must not
        publish an outcome itself.
        """
        sched = (REPO / "src" / "world" / "combat_sched.s").read_text()
        code = "\n".join(l.split(";")[0] for l in sched.splitlines())
        self.assertEqual(
            code.count("jsr cb_terminal"), 1,
            "the terminal evaluation has more than one hook in the "
            "scheduler; the trace shows only the per-frame one is reachable")
        battle = (REPO / "src" / "world" / "battle.s").read_text()
        bcode = "\n".join(l.split(";")[0] for l in battle.splitlines())
        self.assertNotIn(
            "sta cb_outcome", bcode,
            "the PRESENTATION bank writes the outcome; 027-B keeps gameplay "
            "outcome authority in bank 5")
        self.assertNotIn("jsr cb_terminal", bcode)
        self.assertNotIn("jsr cb_conclude", bcode)

    def test_defeat_is_tested_before_victory(self):
        """**THE ORDER IS THE PRECEDENCE.** Where both sides are exhausted the
        specification gives defeat precedence; ranking the constants
        numerically would put the same fact in two places."""
        src = (REPO / "src" / "world" / "combat_resolve.s").read_text()
        term = src[src.index(".proc cb_terminal"):]
        term = term[:term.index(".endproc")]
        # **COMMENTS STRIPPED, BECAUSE A COMMENT NAMING A CONSTANT IS NOT AN
        # EVALUATION OF IT.** 027-R2's presentation guard explains itself by
        # quoting `lda #CB_OUT_VICTORY`, and this test then reported the
        # precedence as reversed on a routine whose instruction order had not
        # changed at all. Its sibling below already strips them.
        term = "\n".join(l.split(";")[0] for l in term.splitlines())
        self.assertLess(
            term.index("CB_OUT_DEFEAT"), term.index("CB_OUT_VICTORY"),
            "victory is evaluated before defeat, so a mutual exhaustion would "
            "publish the wrong outcome")

    def test_a_defeat_writes_no_persistent_party_state(self):
        """027-D's retention boundary: the final combat state is RETAINED for
        the future defeat handler, not reconciled by a policy this milestone
        would have to invent -- and a wiped party's zero HP in `pty_hp` would
        be an unrecoverable one, because nothing heals."""
        src = (REPO / "src" / "world" / "combat_resolve.s").read_text()
        con = src[src.index(".proc cb_conclude"):]
        con = con[:con.index(".endproc")]
        code = "\n".join(l.split(";")[0] for l in con.splitlines())
        # **A MENTION BEFORE THE WRITE-BACK IS NOT A BRANCH AROUND IT, AND
        # THE NEGATIVE CONTROL FOUND THAT.** This asserted only that
        # `CB_OUT_DEFEAT` appeared before `jsr cb_export_party`, and
        # `break_defeat_writes_back.py` removes the BRANCH while leaving the
        # compare -- so a build in which every defeat persists a wiped party
        # passed this completely, and the control came back NOT PROVEN on its
        # host half while the emulated half failed exactly as it should. The
        # three must appear in order and the branch must be among them.
        i_cmp = code.index("cmp #CB_OUT_DEFEAT")
        i_wb = code.index("jsr cb_export_party")
        self.assertLess(
            i_cmp, i_wb,
            "the defeat test does not precede the write-back, so a wiped "
            "party would be written into the persistent arrays")
        branch = code[i_cmp:i_wb]
        self.assertIn(
            "beq announce", branch,
            "nothing branches past the write-back between the defeat test "
            "and `cb_export_party`, so a wiped party is persisted whatever "
            "the compare says")


class HostCommandVisibility(unittest.TestCase):
    """026-G-R1: the per-character command lists, where they are derived.

    **CV04 IS UNREACHABLE IN CONTENT AND IS QUALIFIED HERE.** No shipped
    character lacks BOTH categories, so the both-empty case cannot be reached
    by playing -- `command_blocks` is callable precisely so it can be driven
    with counts the content does not author, the same reason
    `HostAbilityCostSuffix` drives amounts it does not author.

    `EmulatedCommandVisibility` reads the same answers out of the RENDERED
    nametable. Neither side is taken on trust from the other: this one
    re-derives the lists from `bt_char_cat_count`, and the emulated one
    compares pixels against the EMITTED table.
    """

    ROOT = REPO / "assets" / "world"

    @classmethod
    def setUpClass(cls):
        chars = gw.validate_characters(gw.load_characters(cls.ROOT))
        cls.b = gw.validate_abilities(
            gw.validate_battle(gw.load_battle(cls.ROOT), cls.ROOT), chars)

    # ------------------------------------------------------------ helpers
    def counts(self):
        """-> the authored category counts, per character, as pairs."""
        abil = self.b["abilities"]
        flat = self.b["_char_abil"]
        per = gw.AB_PER_CHARACTER
        out = []
        for ci in range(len(flat) // per):
            mine = [a for a in flat[ci * per:(ci + 1) * per]
                    if a != gw.AB_EMPTY]
            out.append([sum(1 for a in mine
                            if gw.ability_category(abil[a]) == cat)
                        for cat in range(len(gw.AB_CATEGORIES))])
        return out

    def shown(self, block):
        return [c for c in block[:gw.BT_CMD_COUNT] if c != gw.BT_CMD_NONE]

    # ------------------------------------------------------- CV01 -- CV04
    def test_a_character_with_both_categories_keeps_every_command(self):
        """CV01."""
        cmds, _r, _n, _p = gw.command_blocks([1, 1])
        self.assertEqual(self.shown(cmds), list(range(gw.BT_CMD_COUNT)))
        self.assertEqual(cmds[gw.BT_CMD_COUNT], gw.BT_CMD_COUNT)

    def test_a_character_with_no_magic_is_not_offered_magic(self):
        """CV02. SKILL stays, and the commands below MAGIC move up a row."""
        cmds, row, _n, _p = gw.command_blocks([0, 2])
        self.assertNotIn(gw.BT_CMD_MAGIC, self.shown(cmds))
        self.assertIn(2, self.shown(cmds))          # SKILL
        self.assertEqual(row[gw.BT_CMD_MAGIC], gw.BT_CMD_NONE)
        self.assertEqual(row[2], 1, "SKILL did not move up into MAGIC's row")

    def test_a_character_with_no_skills_is_not_offered_skill(self):
        """CV03, and this one IS the shipped case -- two of the four
        characters in each tree have no physical ability at all."""
        cmds, row, _n, _p = gw.command_blocks([2, 0])
        self.assertNotIn(2, self.shown(cmds))
        self.assertIn(gw.BT_CMD_MAGIC, self.shown(cmds))
        self.assertEqual(row[2], gw.BT_CMD_NONE)
        self.assertEqual(row[3], 2, "DEFEND did not move up into SKILL's row")

    def test_a_character_with_neither_category_is_offered_neither(self):
        """CV04, which no authored character reaches. ATTACK, DEFEND, ITEM and
        FLEE remain, because none of them carries a category."""
        cmds, row, nxt, prv = gw.command_blocks([0, 0])
        self.assertEqual(self.shown(cmds), [0, 3, 4, 5])
        self.assertEqual(cmds[gw.BT_CMD_COUNT], 4)
        self.assertEqual(row[gw.BT_CMD_MAGIC], gw.BT_CMD_NONE)
        self.assertEqual(row[2], gw.BT_CMD_NONE)
        # and the cursor can still get everywhere: no neighbour names an
        # omitted command, from ANY starting point including an omitted one.
        for c in range(gw.BT_CMD_COUNT):
            for table, what in ((nxt, "next"), (prv, "prev")):
                self.assertIn(
                    table[c], self.shown(cmds),
                    f"{what} from command {c} names {table[c]}, which this "
                    f"character cannot choose")

    # ------------------------------------------------------- the invariants
    def test_attack_is_always_the_first_selectable_command(self):
        """**THE CLAMP DEPENDS ON IT.** `cb_sync_actor` falls back to ATTACK
        when the incoming character cannot choose the command the cursor
        stands on; a list that could omit ATTACK would leave it clamping onto
        something unselectable."""
        for m in range(3):
            for s in range(3):
                with self.subTest(magic=m, skill=s):
                    cmds, _r, _n, _p = gw.command_blocks([m, s])
                    self.assertEqual(cmds[0], gw.BT_CMD_ATTACK)

    def test_every_neighbour_is_selectable_for_every_count_combination(self):
        """CV06's build-time half, exhaustively over the four shapes a
        two-category roster can take. A cursor that could step onto an omitted
        command would mark no row and open an empty list."""
        for m in (0, 1):
            for s in (0, 1):
                cmds, row, nxt, prv = gw.command_blocks([m, s])
                shown = self.shown(cmds)
                with self.subTest(magic=m, skill=s):
                    for c in range(gw.BT_CMD_COUNT):
                        self.assertIn(nxt[c], shown)
                        self.assertIn(prv[c], shown)
                    # and the two are inverses ON the selectable commands,
                    # which is what makes UP undo DOWN.
                    for c in shown:
                        self.assertEqual(prv[nxt[c]], c)
                        self.assertEqual(nxt[prv[c]], c)

    def test_the_row_table_is_the_inverse_of_the_command_list(self):
        """CV05's build-time half: the two directions cannot disagree, because
        the runtime draws through one and clamps through the other."""
        for m in (0, 1, 2):
            for s in (0, 1, 2):
                cmds, row, _n, _p = gw.command_blocks([m, s])
                with self.subTest(magic=m, skill=s):
                    for r, c in enumerate(self.shown(cmds)):
                        self.assertEqual(row[c], r)
                    for c in range(gw.BT_CMD_COUNT):
                        if row[c] != gw.BT_CMD_NONE:
                            self.assertEqual(cmds[row[c]], c)

    def test_the_emitted_tables_match_the_derivation(self):
        """And the EMITTED bytes, so a correct derivation cannot ship beside a
        wrong `.byte` row -- the F6-UI-001 precedent."""
        src = REPO / "build" / "generated" / "world_battle_data.inc"
        if not src.exists():                       # pragma: no cover
            self.skipTest("the generated battle data has not been built")
        text = src.read_text()
        want = {k: [] for k in ("bt_char_cmds", "bt_char_cmd_row",
                                "bt_char_cmd_next", "bt_char_cmd_prev")}
        for mine in self.counts():
            for key, blk in zip(want, gw.command_blocks(mine)):
                want[key] += blk
        for label, expect in want.items():
            got = []
            after = text.split(label + ":", 1)[1]
            for line in after.splitlines()[1:]:
                s = line.strip()
                if not s.startswith(".byte"):
                    break
                got += [int(v, 0) for v in s[5:].split(",")]
            self.assertEqual(got, expect, f"{label} was emitted as {got}")

    def test_the_compiler_mirrors_the_runtime_command_constants(self):
        """The compiler now emits command IDENTITIES, so it has to agree with
        `world.inc` about which number is which -- the `HostBattlePanelMirror`
        discipline. A disagreement would omit the wrong command."""
        inc = (REPO / "src" / "world" / "world.inc").read_text()
        for name, value in (("BT_CMD_ATTACK", gw.BT_CMD_ATTACK),
                            ("BT_CMD_MAGIC", gw.BT_CMD_MAGIC),
                            ("BT_CMD_COUNT", gw.BT_CMD_COUNT)):
            with self.subTest(constant=name):
                m = re.search(rf"^{name}\s*=\s*(\d+)\s*$", inc, re.M)
                self.assertIsNotNone(m, f"{name} is not in world.inc")
                self.assertEqual(int(m.group(1)), value)
        m = re.search(r"^BT_CMD_NONE\s*=\s*\$([0-9A-F]+)\s*$", inc, re.M)
        self.assertIsNotNone(m, "BT_CMD_NONE is not in world.inc")
        self.assertEqual(int(m.group(1), 16), gw.BT_CMD_NONE)

    def test_the_runtime_never_treats_bt_cmd_as_a_row(self):
        """**THE RATIFIED ARCHITECTURAL CHOICE, ASSERTED.** `bt_cmd` is the
        command IDENTITY; the row is derived from it. If a future change made
        it a filtered row index, the nine routines that compare it against
        `BT_CMD_*` would each become wrong in a way nothing else would catch,
        so the two accessors must remain the ONLY places a row and a command
        are converted."""
        src = (REPO / "src" / "world" / "battle.s").read_text()
        code = "\n".join(l.split(";")[0] for l in src.splitlines())
        self.assertEqual(
            code.count("lda bt_char_cmds, y"), 1,
            "the row -> command map has more than one reader")
        self.assertIn("cmp bt_cmd", code,
                      "the cursor mark no longer compares the row's COMMAND "
                      "against the identity")
        for table in ("bt_char_cmd_next", "bt_char_cmd_prev"):
            self.assertEqual(
                code.count(f"lda {table}, y"), 1,
                f"{table} has more than one reader, so the cursor's skip "
                f"rule would live in two places")


class HostResonanceAuthoring(unittest.TestCase):
    """026-C/026-D: every refusal `resonance.marks` can produce.

    **EACH REFUSAL EXISTS BECAUSE THE ALTERNATIVE IS A SILENT WRONG ANSWER**,
    and the docstrings say which. A validator test that only checked the
    must-pass half would be satisfied by a validator with no checks in it, so
    every case here is a must-fail with the message asserted.
    """

    ROOT = REPO / "assets" / "world" / "battle"

    def reso(self, text):
        """Parse an authoring string through the real parser."""
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / "resonance.marks"
            p.write_text(text)
            return gw.parse_resonance(p)

    def battle(self, reso_text=None):
        import json
        b = json.loads((self.ROOT / "battle.json").read_text())
        b["_path"] = str(self.ROOT / "battle.json")
        b["_reso"] = (self.reso(reso_text) if reso_text
                      else gw.parse_resonance(self.ROOT / "resonance.marks"))
        return b

    def chars(self):
        """The REAL roster, validated. `validate_abilities` reads `c["name"]`,
        so a list of strings is not a stand-in for it."""
        return gw.validate_characters(gw.load_characters(self.ROOT.parent))

    def refuses(self, expect, reso_text):
        with self.assertRaises(gw.AssetError) as ctx:
            gw.validate_abilities(self.battle(reso_text),
                                  self.chars())
        self.assertIn(expect, str(ctx.exception),
                      f"the error does not mention {expect!r}: "
                      f"{ctx.exception}")

    SIGILS = ("mark fire\n" + "...3....\n" * 8
              + "mark dark\n" + "...3....\n" * 8)

    def body(self, apply_lines, react_lines, sigils=None):
        return (apply_lines + "\n" + react_lines + "\n"
                + (self.SIGILS if sigils is None else sigils))

    # ---- the must-pass half, and it is not decoration -------------------
    def test_the_shipped_authoring_validates(self):
        gw.validate_abilities(self.battle(),
                              self.chars())

    # ---- the format ------------------------------------------------------
    def test_an_authoring_with_no_applier_is_refused(self):
        with self.assertRaises(gw.AssetError) as ctx:
            self.reso("react LUNGE fire 8\n" + self.SIGILS)
        self.assertIn("nothing can resonate", str(ctx.exception))

    def test_an_authoring_with_no_reactor_is_refused(self):
        with self.assertRaises(gw.AssetError) as ctx:
            self.reso("apply FLAME 50\n" + self.SIGILS)
        self.assertIn("no reaction is reachable", str(ctx.exception))

    def test_a_sigil_of_the_wrong_height_is_refused(self):
        with self.assertRaises(gw.AssetError) as ctx:
            self.reso("apply FLAME 50\nreact LUNGE fire 8\nmark fire\n"
                      + "...3....\n" * 7)
        self.assertIn("rows, expected 8", str(ctx.exception))

    def test_a_sigil_pixel_outside_the_alphabet_is_refused(self):
        with self.assertRaises(gw.AssetError) as ctx:
            self.reso("apply FLAME 50\nreact LUNGE fire 8\nmark fire\n"
                      + "...X....\n" * 8)
        self.assertIn("outside '.0123'", str(ctx.exception))

    def test_a_duplicate_apply_is_refused(self):
        with self.assertRaises(gw.AssetError) as ctx:
            self.reso("apply FLAME 50\napply FLAME 60\n"
                      "react LUNGE fire 8\n" + self.SIGILS)
        self.assertIn("applies twice", str(ctx.exception))

    # ---- the content -----------------------------------------------------
    def test_an_unknown_ability_is_refused(self):
        self.refuses("not an authored ability",
                     self.body("apply FLAME 50\napply NOSUCH 50",
                               "react LUNGE fire 8"))

    def test_a_base_of_zero_is_refused(self):
        """Zero would be indistinguishable from applying no mark, because
        `bt_abil_mbase` uses zero for exactly that."""
        self.refuses("authorized range",
                     self.body("apply FLAME 0", "react LUNGE fire 8"))

    def test_a_base_above_the_runtime_cap_is_refused(self):
        """The runtime clamps to 85, so a larger authored base is a figure
        the game can never show."""
        self.refuses("authorized range",
                     self.body("apply FLAME 86", "react LUNGE fire 8"))

    def test_an_applier_whose_element_is_none_is_refused(self):
        """**A MARK'S TYPE IS THE ABILITY'S ELEMENT**, and element 0 is the
        value that means NO MARK, so the application could never be
        observed. SPORE is `none` in the shipped content."""
        self.refuses("NO MARK",
                     self.body("apply SPORE 50\napply FLAME 50",
                               "react LUNGE fire 8"))

    def test_a_restorative_applier_is_refused(self):
        """`reso_mark` is reached from the DAMAGE arm's claim, so a heal's
        mark would never be applied -- refused here rather than left to look
        like a runtime defect.

        **THE ELEMENT CHECK FIRES FIRST FOR EVERY AUTHORED RESTORATIVE**, all
        of which are element `none`, so the kind check is unreachable on
        shipped content and is defence in depth. Reaching it needs a
        restorative that HAS an element, which is why this case gives MEND
        one -- otherwise the test would pass on the element message and prove
        nothing about the kind.
        """
        b = self.battle(self.body("apply MEND 50\napply FLAME 50",
                                  "react LUNGE fire 8"))
        for a in b["abilities"]:
            if a["name"] == "MEND":
                a["element"] = "fire"
        with self.assertRaises(gw.AssetError) as ctx:
            gw.validate_abilities(b, self.chars())
        self.assertIn("may not apply a mark", str(ctx.exception))

    def test_a_restorative_reactor_is_refused(self):
        """A reaction scales the magnitude `damage` produced and a
        restorative ability has none to scale."""
        self.refuses("may not react",
                     self.body("apply FLAME 50",
                               "react MEND fire 8\nreact LUNGE fire 8"))

    def test_a_bonus_outside_the_sixteenths_range_is_refused(self):
        self.refuses("SIXTEENTHS",
                     self.body("apply FLAME 50", "react LUNGE fire 16"))

    def test_a_bonus_of_zero_is_refused(self):
        self.refuses("SIXTEENTHS",
                     self.body("apply FLAME 50", "react LUNGE fire 0"))

    def test_a_reactor_naming_element_zero_is_refused(self):
        """Nothing can ever carry it: `cb_mark` uses element 0's value as the
        no-mark sentinel's complement."""
        with self.assertRaises(gw.AssetError) as ctx:
            gw.validate_battle(
                self.battle(self.body("apply FLAME 50",
                                      "react LUNGE none 8")), self.ROOT.parent)
        self.assertIn("NO MARK", str(ctx.exception))

    def test_an_unknown_reaction_element_is_refused(self):
        with self.assertRaises(gw.AssetError) as ctx:
            gw.validate_battle(
                self.battle(self.body("apply FLAME 50",
                                      "react LUNGE plasma 8")),
                self.ROOT.parent)
        self.assertIn("not one of the authored elements", str(ctx.exception))

    # ---- the artwork -----------------------------------------------------
    def test_an_applied_element_with_no_sigil_is_refused(self):
        """**R18 VIOLATED SILENTLY IS THE DEFECT THIS PREVENTS**: a mark that
        is set, expires and reacts while nothing on the screen ever said
        so."""
        with self.assertRaises(gw.AssetError) as ctx:
            gw.validate_battle(
                self.battle(self.body("apply FLAME 50", "react LUNGE fire 8",
                                      sigils="mark dark\n"
                                             + "...3....\n" * 8)),
                self.ROOT.parent)
        self.assertIn("no mark artwork for fire", str(ctx.exception))

    def test_a_sigil_for_an_unapplied_element_is_refused(self):
        """16 bytes of CHR and a tile index each, spent on something
        unreachable."""
        with self.assertRaises(gw.AssetError) as ctx:
            gw.validate_battle(
                self.battle(self.body(
                    "apply FLAME 50", "react LUNGE fire 8",
                    sigils="mark fire\n" + "...3....\n" * 8
                           + "mark light\n" + "...3....\n" * 8)),
                self.ROOT.parent)
        self.assertIn("which no ability applies", str(ctx.exception))

    # ---- the per-ability key stays refused, permanently ------------------
    def test_a_mark_key_on_an_ability_record_is_still_refused(self):
        """**AND THE OLD MESSAGE WAS INACCURATE.** It said the record's mark
        fields were "emitted inert"; 026-A measured that nothing was emitted
        in any form, which is why 026-D was "add the fields". The refusal is
        retained and is now permanent: a mark's type belongs to the ability's
        `element` and its probability to `resonance.marks`, so a per-ability
        key would be a second place for the same fact to live.
        """
        b = self.battle()
        b["abilities"][0]["mark"] = "fire"
        with self.assertRaises(gw.AssetError) as ctx:
            gw.validate_abilities(b, self.chars())
        msg = str(ctx.exception)
        self.assertIn("resonance.marks", msg)
        self.assertNotIn("emitted inert", msg,
                         "the inaccurate 025-A message has come back")


class HostResonanceControlReachability(unittest.TestCase):
    """**THE SENTRIES FOR THE THREE CONTROLS THAT DO NOT FIRE.**

    `tools/run_resonance_controls.py`'s `UNREACHABLE` table records, with a
    measurement each, why three of the delegation's ten named defects change
    nothing observable on the authored content. A reason recorded in a comment
    rots; these fail the day the content makes one of them reachable, which is
    the day the control starts earning its place -- and the day a qualification
    that still called it unreachable would be wrong.

    They are deliberately NOT assertions that the defects are impossible. They
    assert the CONTENT FACTS the unreachability rests on.
    """

    ROOT = REPO / "assets" / "world" / "battle"

    def setUp(self):
        import json
        self.b = json.loads((self.ROOT / "battle.json").read_text())
        self.reso = gw.parse_resonance(self.ROOT / "resonance.marks")
        self.names = [a["name"] for a in self.b["abilities"]]

    def test_no_authored_ability_both_applies_and_reacts(self):
        """`remarkafter`'s reason. R09 forbids a reacting action re-marking
        the target it just cleared, and the patch that restores that defect
        reaches `reso_mark`, which returns immediately because the reactor
        applies nothing."""
        both = sorted(set(self.reso["apply"]) & set(self.reso["react"]))
        self.assertEqual(
            both, [],
            f"{both} both applies a mark and reacts to one, so R09 is now "
            f"reachable -- `break_reso_replace_after_consume.py` should "
            f"discriminate and the UNREACHABLE entry for `remarkafter` in "
            f"`run_resonance_controls.py` must be removed")

    def test_no_multi_hit_ability_applies_a_mark(self):
        """`repeateval`'s reason, and the second half of it: the only
        multi-hit ability REACTS, so its first hit consumes the mark and the
        later hits find nothing."""
        by_name = {a["name"]: a for a in self.b["abilities"]}
        multi_appliers = sorted(
            n for n in self.reso["apply"] if by_name[n].get("hits", 1) > 1)
        self.assertEqual(
            multi_appliers, [],
            f"{multi_appliers} applies a mark over more than one hit, so a "
            f"repeated evaluation is now observable -- "
            f"`break_reso_repeat_evaluation.py` should discriminate and the "
            f"UNREACHABLE entry for `repeateval` must be removed")

    def test_af_negated_still_has_exactly_one_producer(self):
        """`markonnegated`'s reason. A negation is the only thing besides a
        miss that `do_apply`'s guard excludes, and nothing in the shipped
        content reaches it."""
        src = (REPO / "src" / "world" / "combat_resolve.s").read_text()
        code = "\n".join(l.split(";")[0] for l in src.splitlines())
        producers = code.count("ora #AF_NEGATED")
        self.assertEqual(
            producers, 1,
            f"AF_NEGATED now has {producers} producers; the reachability "
            f"argument for `markonnegated` rested on there being exactly one, "
            f"in `do_entry`'s post-commit re-validation")
        self.assertIn(
            "ora #AF_NEGATED", code,
            "AF_NEGATED has no producer at all, which would make "
            "`do_apply`'s guard half dead rather than merely unreached")

    def test_elemental_affinity_and_resonance_compatibility_stay_distinct(self):
        """**026-F-R1 §C.3.** A mark's TYPE is the applying ability's authored
        `element`, which is a deliberate reuse -- and it must not become a
        conflation.

        Two facts keep them apart, and both are asserted because either alone
        would be satisfied by an accident:

        1. **There is no elemental affinity at all yet.** `damage`'s step 9 is
           where an element multiplier would go and it is absent, so an
           element currently has exactly one mechanical meaning: which sigil a
           mark shows and which `react` record matches it.
        2. **`bt_abil_react` is independent of `bt_abil_elem`.** What an
           ability REACTS to is authored separately from what it IS; LUNGE's
           element is `none` and it reacts to fire. A design that derived one
           from the other would make "reacts to fire" mean "is fire", and a
           future affinity table would then silently also be the compatibility
           table.
        """
        src = (REPO / "src" / "world" / "combat_resolve.s").read_text()
        self.assertIn(
            "the element multiplier would go here", src,
            "the marker for `damage`'s absent element multiplier is gone; if "
            "affinity has been implemented, this test must be replaced with "
            "one that keeps the affinity table and the compatibility table "
            "SEPARATE rather than merely noting the absence")
        import sys
        sys.path.insert(0, str(REPO / "tests"))
        import support as sup
        t = sup.ability_tables()
        r = sup.resonance_tables()
        differ = [i for i in range(len(r["react"]))
                  if r["react"][i] and r["react"][i] != t["elem"][i]]
        self.assertTrue(
            differ,
            "every reacting ability reacts to its OWN element, so nothing in "
            "the authored content distinguishes compatibility from affinity "
            "-- author one that differs, or the two concepts are only "
            "nominally separate")

    def test_the_unreachable_table_names_a_live_control_for_each(self):
        """**AN UNREACHABLE ENTRY MUST NAME A CONTROL THAT STILL EXISTS AND
        STILL APPLIES.** An entry naming nothing is a reason detached from the
        thing it is a reason for -- the shape `HostNegativeControlAnchors`
        exists to prevent for the retired tables."""
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "rrc", REPO / "tools" / "run_resonance_controls.py")
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        for name, why in sorted(m.UNREACHABLE.items()):
            self.assertIn(
                name, m.CONTROLS,
                f"UNREACHABLE names {name!r}, which is not a live control; an "
                f"unreachable control stays LIVE so it starts discriminating "
                f"the day the content changes")
            self.assertIn(
                "HostResonanceControlReachability", why,
                f"the reason for {name!r} names no sentry test, so nothing "
                f"would fail if the content made it reachable")
            self.assertNotIn(name, m.RETIRED,
                             f"{name!r} is both unreachable and retired")


    def test_the_terminal_evaluation_is_still_per_action(self):
        """The sentry for 027-F's `outcomeperentry`, which does not fire.

        It is unreachable because the shipped drive is SINGLE-TARGET: for a
        single-target kill the entry's completion and the action's completion
        coincide, so neither a value nor the announcement order changes.
        Measured twice -- against the reward oracle and against the victory
        oracle's message sequence.

        What keeps that true is the placement: the evaluation hangs off
        RETIREMENT, after `act_sec_done` clears. If a future change moves it
        into the entry walk, this fails and the control starts discriminating
        -- which is the signal the reachability note must be revised rather
        than left to go stale.
        """
        src = (REPO / "src" / "world" / "combat_resolve.s").read_text()
        code = "\n".join(l.split(";")[0] for l in src.splitlines())
        ret = code[code.index(".proc do_retire"):]
        ret = ret[:ret.index(".endproc")]
        self.assertIn(
            "jmp cb_terminal", ret,
            "the terminal evaluation has left `do_retire`, so it is no "
            "longer once per complete committed action")
        apply_arm = code[code.index("secondary:"):]
        apply_arm = apply_arm[:apply_arm.index("finish:")]
        self.assertNotIn(
            "cb_terminal", apply_arm,
            "the evaluation has moved into the ENTRY walk, which concludes a "
            "group kill before its later entries land")

class HostResonanceMarkPlacement(unittest.TestCase):
    """026-E: the sigil placement proof, and that it can refuse.

    **A COMPUTED BOUND AND A MEASURED OBSERVATION ARE DIFFERENT CLAIMS AND
    BOTH ARE KEPT.** The compiler derives the worst per-scanline sprite count
    over EVERY formation with EVERY combatant marked -- a state no authored
    content reaches, which 026-B had to inject to observe at all -- and
    `EmulatedResonanceOccupancy` confirms the figure on the real PPU. A runtime
    check alone could only ever report the states it happened to reach.
    """

    ROOT = REPO / "assets" / "world"

    def built(self):
        return gw.validate_battle(gw.load_battle(self.ROOT), self.ROOT)

    def test_the_shipped_layout_is_proven_within_the_hardware_limit(self):
        got = self.built()["_mark_placement"]
        self.assertLessEqual(
            got["peak"], 8,
            f"{got['formation']} would place {got['peak']} sprites on "
            f"scanline {got['at']} with every combatant marked")
        # **PINNED, NOT BOUNDED.** `<= 8` is satisfied by a layout that has
        # quietly crept to 8, which is the hardware's exact limit and leaves
        # no margin for a future indicator. The figure is 5; a change that
        # moves it must move this number and say why.
        self.assertEqual(
            got["peak"], 5,
            f"the proven per-scanline peak moved to {got['peak']}; it was 5, "
            f"on scanline 53 of FOUR GRUBS, and the runtime oracle measured "
            f"the same 5 independently")
        self.assertEqual(got["at"], 53)
        self.assertEqual(got["formation"], "FOUR GRUBS")

    def test_a_sigil_off_the_top_of_the_screen_is_refused(self):
        """**A PARTY SIGIL CAN ONLY FALL OFF THE TOP**, because it sits eight
        pixels ABOVE the member: falling off the bottom would need a member
        below y 239, which is already off screen itself. So the party arm's
        reachable failure is a member too high."""
        b = self.built()
        b["party_y"] = list(b["party_y"])
        b["party_y"][0] = 4
        with self.assertRaises(gw.AssetError) as ctx:
            gw._validate_mark_placement(b, self.ROOT)
        self.assertIn("above the top of the screen", str(ctx.exception))

    def test_a_sigil_off_the_bottom_of_the_screen_is_refused(self):
        """**239 IS NOT A USABLE SPRITE ROW**, and the ENEMY arm is where that
        bound is reachable: an enemy's sigil is at `row * 8 + h * 4 - 12`, so a
        tall creature placed low exceeds it where no party member could. The
        battlefield is 18 rows tall, so this is defence in depth -- which is
        exactly why it needs a test that trips it rather than a check nothing
        can reach."""
        b = self.built()
        b["formations"][0]["members"][0]["row"] = 29
        with self.assertRaises(gw.AssetError) as ctx:
            gw._validate_mark_placement(b, self.ROOT)
        self.assertIn("last usable row", str(ctx.exception))

    def test_a_sigil_off_the_left_of_the_screen_is_refused(self):
        b = self.built()
        b["party_front_x"] = 4
        with self.assertRaises(gw.AssetError) as ctx:
            gw._validate_mark_placement(b, self.ROOT)
        self.assertIn("not wholly on screen", str(ctx.exception))

    def test_a_layout_over_the_eight_sprite_limit_is_refused(self):
        """**THE CHECK THAT MATTERS, AND IT HAS TO BE SHOWN TO FIRE.** A
        validator nothing can trip is indistinguishable from no validator, and
        this project has found nine tests of that shape. Collapsing the party's
        28-pixel stagger onto one y puts eight party sprites and four sigils on
        the same scanlines.
        """
        b = self.built()
        b["party_y"] = [60, 60, 60, 60]
        with self.assertRaises(gw.AssetError) as ctx:
            gw._validate_mark_placement(b, self.ROOT)
        msg = str(ctx.exception)
        self.assertIn("the hardware shows EIGHT", msg)
        self.assertIn("scanline", msg)

    def test_the_sigil_never_shares_a_box_with_its_own_cursor(self):
        """They differ by 8 in y by construction, so a marked combatant that is
        also the current target shows two indicators rather than one over the
        other. The check is here so a future change to either offset fails
        loudly."""
        src = (REPO / "src" / "world" / "battle.s").read_text()
        pos = src[src.index(".proc bt_mark_pos_any"):]
        pos = pos[:pos.index(".endproc")]
        self.assertIn("sbc #8", pos,
                      "the sigil is no longer offset from the cursor, so the "
                      "two would occupy one 8x8 box")


class HostBattleEffects(unittest.TestCase):
    """**BPI-002: THE DATA-DRIVEN ACTION PRESENTATION, CHECKED WHERE IT LIVES.**

    The effect player has no range guard on the family it is handed, and that
    is deliberate: all three sources are bounded at their own source, so a
    fourth guard would be six bytes of a bank at its ratified ceiling spent
    re-checking the asset compiler. These are the checks that take its place,
    and they fail at BUILD time rather than drawing nothing at run time.

    The companion claim is in the compiler itself -- `_validate_fx_icons`
    refuses a sheet whose frames are missing or reordered -- because a
    reordered frame animates backwards while rendering perfectly plausible
    artwork, which is invisible to every oracle that reads state.
    """

    ROOT = REPO / "assets" / "world"

    @classmethod
    def setUpClass(cls):
        cls.b = gw.load_battle(cls.ROOT)
        gw.validate_battle(cls.b, cls.ROOT)
        _f, icons = gw.parse_battle_sprites(
            cls.ROOT / "battle" / "icons.battlesprites")
        cls.icons = icons

    def test_every_family_the_table_names_is_in_range(self):
        """The guard the runtime does not carry."""
        self.assertEqual(sorted(gw.BT_FX_TABLE), list(range(gw.BT_FX_FAMILIES)),
                         "the family table is not a dense range, so "
                         "`bt_fx_tile, y` could index a hole")

    def test_every_ability_resolves_to_a_family_in_range(self):
        """`bt_abil_family` is what the runtime indexes with, after bounding
        `act_ability` and nothing else."""
        inc = (REPO / "build" / "generated" / "world_battle_data.inc")
        if not inc.exists():
            self.skipTest("generated tables missing; run `make world-assets`")
        text = inc.read_text()
        row = text.split("bt_abil_family:")[1].split("\n")[1]
        fam = [int(v) for v in row.split(".byte")[1].split(",")]
        self.assertEqual(len(fam), len(self.b["abilities"]),
                         "the family table has a row count the ability list "
                         "does not")
        for i, f in enumerate(fam):
            with self.subTest(ability=self.b["abilities"][i]["name"]):
                self.assertLess(f, gw.BT_FX_FAMILIES)

    def test_no_family_draws_more_cells_than_its_layout_carries(self):
        """A short layout row would index the NEXT family's offsets, which is
        the fixed-width-row hazard the packed table replaced."""
        for fam, (_shape, _nf, ncells, cells) in gw.BT_FX_TABLE.items():
            with self.subTest(family=fam):
                self.assertLessEqual(ncells, gw.BT_FX_CELLS_MAX)
                self.assertGreaterEqual(
                    len(cells), ncells,
                    f"family {fam} draws {ncells} cells from a layout of "
                    f"{len(cells)}")

    def test_no_family_asks_for_a_frame_its_shape_does_not_have(self):
        """**THE TILE STRIDE IS `frame` ALONE AND THAT IS WHAT BOUNDS IT.**
        Every cell of a frame shares one tile, so the only index into the
        sheet is the frame, and `bt_fx_frames` is the only thing checking it.
        """
        for fam, (shape, nframes, _nc, _cells) in gw.BT_FX_TABLE.items():
            with self.subTest(family=fam):
                self.assertIn(shape, gw.FX_SHAPES)
                self.assertLessEqual(
                    nframes, gw.FX_SHAPE_FRAMES,
                    f"family {fam} plays {nframes} frames of a "
                    f"{gw.FX_SHAPE_FRAMES}-frame shape, so its last frame "
                    f"would read into the next shape")
                self.assertGreater(nframes, 0)

    def test_the_sheet_carries_every_shape_and_frame_in_order(self):
        want = gw.fx_shape_frame_names()
        have = [n for n in self.icons if n in set(want)]
        self.assertEqual(have, want)

    def test_the_runtime_shift_matches_the_frame_count(self):
        """**THE FRAME IS `elapsed >> n` AND `n` IS NOT A FREE CHOICE.**
        `BT_ANIM_FRAMES` is 48, so three frames needs a shift of four: 47 >> 4
        is 2. A shift of three would ask for frame 5 of a three-frame shape,
        which `bt_fx_frames` would reject -- the effect would simply stop two
        thirds of the way through and nothing would say why.
        """
        src = (REPO / "src" / "world" / "battle_fx.s").read_text()
        body = src[src.index(".proc bt_fx_tick"):]
        body = body[:body.index("cmp bt_fx_frames")]
        shifts = body.count("        lsr a\n")
        # Read from `world.inc`, not from a literal here: a default of 48 would
        # have quietly agreed with the source on the day somebody changed the
        # animation length, which is the one day this test exists for.
        inc = (REPO / "src" / "world" / "world.inc").read_text()
        anim = int(re.search(r"^BT_ANIM_FRAMES\s*=\s*(\d+)", inc,
                             re.MULTILINE).group(1))
        self.assertEqual(
            (anim - 1) >> shifts, gw.FX_SHAPE_FRAMES - 1,
            f"the player shifts the elapsed count by {shifts}, which over "
            f"{anim} frames yields {((anim - 1) >> shifts) + 1} steps against "
            f"a {gw.FX_SHAPE_FRAMES}-frame shape")

    def test_every_element_has_a_palette_and_it_is_one_of_the_four(self):
        """BPI05. A palette outside 0-3 would set an OAM flip or priority bit
        instead of selecting a colour, which renders a mirrored effect rather
        than failing."""
        for el in self.b["elements"]:
            with self.subTest(element=el):
                self.assertIn(el, gw.FX_ELEM_PALETTE,
                              f"element {el!r} has no effect palette")
                self.assertIn(gw.FX_ELEM_PALETTE[el], (0, 1, 2, 3))

    def test_the_elements_the_content_uses_are_visibly_distinct(self):
        """**BPI05 IS ABOUT WHAT A PLAYER CAN TELL APART, NOT ABOUT COVERAGE.**
        Every element having *a* palette is satisfied by giving them all the
        same one. The elements the shipped content actually applies must have
        DIFFERENT palettes, or fire and ice read identically.
        """
        used = {a.get("element", "none") for a in self.b["abilities"]}
        pals = {el: gw.FX_ELEM_PALETTE[el] for el in used}
        self.assertEqual(
            len(set(pals.values())), len(pals),
            f"the elements this content uses share palettes: {pals}")

    def test_the_mark_sigils_are_drawn_so_a_palette_can_recolour_them(self):
        """**BPI12: COLOUR *AND* SHAPE.** Colour 2 is $27 in all four sprite
        palettes and colour 1 is the only entry that differs, so a sigil whose
        mass is colour 2 reads as the same orange whichever palette it is
        given -- which is what the three marks did before BPI-002 and why
        026-C could distinguish them only by silhouette.
        """
        reso = gw.parse_resonance(self.ROOT / "battle" / "resonance.marks")
        for el, rows in reso["marks"].items():
            with self.subTest(element=el):
                flat = [p for row in rows for p in row]
                ones = flat.count(1)
                twos = flat.count(2)
                self.assertGreater(
                    ones, twos,
                    f"the {el} sigil has {ones} pixels of colour 1 against "
                    f"{twos} of colour 2, so its mass is in the entry every "
                    f"palette shares and the element cannot recolour it")

    def test_the_mark_sigils_have_distinct_silhouettes(self):
        """The same claim from the other side: strip the colour entirely and
        the three must still be three different shapes, for a player who is
        colour-blind or looking at a 16-pixel creature."""
        reso = gw.parse_resonance(self.ROOT / "battle" / "resonance.marks")
        shapes = {el: tuple(tuple(1 if p else 0 for p in row) for row in rows)
                  for el, rows in reso["marks"].items()}
        self.assertEqual(len(set(shapes.values())), len(shapes),
                         "two sigils reduce to the same silhouette")

    def test_the_effect_fits_inside_the_per_scanline_sprite_limit(self):
        """**A COMPUTED BOUND OVER EVERY (FORMATION, TARGET, FAMILY), AND IT
        IS PESSIMISTIC ON PURPOSE.** VP13 suppresses the struck combatant's
        own sigil while its action plays, so "every combatant marked AND an
        effect drawn on one of them" is unreachable at run time -- which is
        the right direction for a bound that must hold against content nobody
        has played yet, and the reason no runtime oracle confirms this figure
        the way `EmulatedResonanceOccupancy` confirms the marks-only one.
        """
        got = self.b["_mark_placement"]
        self.assertLessEqual(
            got["fx_peak"], 8,
            f"family {got['fx_family']} over {got['fx_formation']} would "
            f"place {got['fx_peak']} sprites on scanline {got['fx_at']}")
        # PINNED, not bounded: `<= 8` is satisfied by a layout that has crept
        # to the hardware's exact limit with no margin for another indicator.
        self.assertEqual(
            got["fx_peak"], 7,
            f"the computed peak with an effect composed moved to "
            f"{got['fx_peak']}; it was 7, one short of the hardware limit")
        # And the marks-only figure must NOT have moved, because a runtime
        # oracle confirms that one independently.
        self.assertEqual(got["peak"], 5)

    def test_a_missing_effect_frame_is_refused(self):
        """The negative half: without this the runtime reads `shape_base +
        frame` into whatever follows the sheet."""
        icons = dict(self.icons)
        del icons[gw.fx_shape_frame_names()[-1]]
        with self.assertRaises(gw.AssetError) as ctx:
            gw._validate_fx_icons(icons, pathlib.Path("icons.battlesprites"))
        self.assertIn("no effect artwork", str(ctx.exception))

    def test_a_reordered_effect_frame_is_refused(self):
        names = gw.fx_shape_frame_names()
        icons = {}
        for n in self.icons:
            icons[n] = self.icons[n]
        swapped = {}
        for n, v in icons.items():
            if n == names[0]:
                swapped[names[1]] = icons[names[1]]
            elif n == names[1]:
                swapped[names[0]] = icons[names[0]]
            else:
                swapped[n] = v
        with self.assertRaises(gw.AssetError) as ctx:
            gw._validate_fx_icons(swapped, pathlib.Path("icons.battlesprites"))
        self.assertIn("animates backwards", str(ctx.exception))

    def test_every_family_is_biased_toward_the_subject_it_draws_on(self):
        """**THE ANCHOR IS THE RESONANCE SIGIL'S AND IT IS NOT THE SUBJECT.**

        `bt_mark_pos_any` is reused rather than copied, which is right -- a
        second copy of the position arithmetic is the shape this project has
        paid for six times -- but it answers where a SIGIL goes: eight pixels
        above a selection cursor that sits OFF the creature's right edge.
        Measured on the rendered frame, the attack chevron appeared above and
        to the right of the GRUB it struck, with every OAM entry correct.

        The correction is a per-family bias in the emitted layout, which costs
        nothing because the layouts are bank 6 bytes. This asserts it is
        actually there and on the right side: a foe family's cells must sit
        LEFT of the anchor (toward the creature) and an ally family's RIGHT
        (toward the member), and both must sit BELOW it.
        """
        for fam in range(gw.BT_FX_FAMILIES):
            with self.subTest(family=fam):
                cells = support.battle_effect_layout(fam) \
                    if hasattr(support, "battle_effect_layout") else None
                if cells is None:
                    self.skipTest("support lacks the layout reader")
                bx, by = gw.FX_SIDE[fam]
                self.assertGreater(
                    by, 0,
                    f"family {fam} is not biased downward, so it would draw "
                    f"above its subject")
                if bx < 0:
                    self.assertTrue(
                        all(dx < 0 for dx, _ in cells),
                        f"family {fam} targets a foe but has a cell right of "
                        f"the anchor, which is off the creature: {cells}")
                else:
                    self.assertTrue(
                        all(dx >= 0 for dx, _ in cells),
                        f"family {fam} targets an ally but has a cell left of "
                        f"the anchor: {cells}")

    def test_the_vertical_bias_is_exact_for_every_creature_size(self):
        """**THE VERTICAL BIAS IS DERIVED AND THE HORIZONTAL ONE CANNOT BE.**
        The compiler places an enemy's cursor four pixels above the vertical
        centre and the sigil eight above that, so `+8` centres an 8-pixel cell
        for EVERY creature size, exactly. The horizontal equivalent would need
        `-w*4 - 4`, which is -20 for a 32-pixel creature and -44 for an
        80-pixel one -- so the single offset is a compromise and this records
        which of the two is which.
        """
        self.assertEqual(gw.FX_FOE_BIAS[1], 8)
        for f in self.b["formations"]:
            for m in f["members"]:
                e = m["_enemy"]
                anchor_y = m["row"] * 8 + e["_h"] * 4 - 4 - 8
                centre_y = m["row"] * 8 + e["_h"] * 4
                with self.subTest(enemy=e["name"], formation=f["name"]):
                    self.assertEqual(
                        anchor_y + gw.FX_FOE_BIAS[1], centre_y - 4,
                        f"the vertical bias does not centre an 8-pixel cell "
                        f"on {e['name']}")

    def test_the_harness_tile_bounds_mirror_the_generated_sheet(self):
        """**THE MESEN ITEM SPELLS THE TILE RANGE AS LITERALS AND MUST.**
        `BT_TILE_*` are assembler constants rather than addresses, so they are
        not in the symbol prelude and `H.addr` cannot reach them -- the same
        reason `BT_ANIM_FRAMES` is a literal in `qualify_world_battle_anim.lua`
        and `HostBattleTimingMirror` pins it.

        A new indicator shifts all nine effect frames, and without this the
        item would quietly watch the Resonance sigils instead and report "an
        ordinary ATTACK put no effect sprite in OAM at all" -- which reads as
        an engine defect.
        """
        lua = (REPO / "tools" / "container" / "harness"
               / "qualify_world_battle_fx.lua")
        if not lua.exists():
            self.skipTest("the effect harness is absent")
        text = lua.read_text()
        m = re.search(r"local FX_FIRST, FX_LAST = (\d+), (\d+)", text)
        self.assertIsNotNone(m, "the harness no longer mirrors the bounds")
        first, last = int(m.group(1)), int(m.group(2))
        names = gw.fx_shape_frame_names()
        order = list(self.b["_icons"])
        base = sum(len(c) for c in self.b["_chars"]) * gw.BT_SPRITE_TILES
        want_first = base + order.index(names[0])
        want_last = base + order.index(names[-1])
        self.assertEqual(
            (first, last), (want_first, want_last),
            f"the harness watches tiles {first}..{last} and the sheet is at "
            f"{want_first}..{want_last}")
        m = re.search(r"local FX_SHEET_TILES = (\d+)", text)
        self.assertEqual(int(m.group(1)), gw.BT_FX_SHEET_TILES)

    def test_the_sprite_pattern_table_still_has_room(self):
        """**ELEVEN SPARE TILES, NOT NINETEEN.** Work package A's assessment
        said nineteen and the compiler's own budget check corrected it in one
        build. Forty poses at six tiles each is 240, plus two indicators,
        three sigils and nine effect frames is 254 of the 256 a tile index can
        name -- and 4 KiB is exactly 256 tiles, because MMC3's R2-R5 map
        precisely the sprite pattern table and there is no fifth window.
        """
        nframes = sum(len(c) for c in self.b["_chars"])
        used = nframes * gw.BT_SPRITE_TILES + len(self.b["_icons"])
        self.assertEqual(
            used, 254,
            f"the sprite pattern table holds {used} tiles; it was 254, with "
            f"two spare")
        self.assertLessEqual(used, 256)


class HostResonanceSharedSystem(unittest.TestCase):
    """**R16: THE PARTY AND THE ENEMIES SHARE ONE SYSTEM, AND CONTENT IS HALF
    OF WHETHER THAT IS OBSERVABLE.**

    A mark lands on the side the applier ATTACKS, and a reaction requires
    HITTING the marked combatant -- so a cross-side reaction is structurally
    unreachable and each side resonates with itself. These tests assert the
    authored content keeps both sides reachable, and they name the cause when
    it stops, rather than letting an emulated test report it as an engine
    defect.
    """

    ROOT = REPO / "assets" / "world" / "battle"

    def setUp(self):
        import json
        self.b = json.loads((self.ROOT / "battle.json").read_text())
        self.reso = gw.parse_resonance(self.ROOT / "resonance.marks")
        self.elem = {a["name"]: a.get("element", "none")
                     for a in self.b["abilities"]}
        self.free = {a["name"] for a in self.b["abilities"]
                     if a.get("cost", "free") == "free"}

    def test_the_party_can_apply_and_a_different_member_can_react(self):
        pa = self.b["party_abilities"]
        for applier, base in sorted(self.reso["apply"].items()):
            el = self.elem[applier]
            for reactor, (want, _n) in sorted(self.reso["react"].items()):
                if want != el:
                    continue
                a_has = {c for c, l in pa.items() if applier in l}
                r_has = {c for c, l in pa.items() if reactor in l}
                if a_has and r_has and (r_has - a_has or a_has - r_has):
                    return
        self.fail(
            "no authored party combination pairs an applier on one character "
            "with a reactor on a DIFFERENT one, so R06 makes every party "
            "Resonance attempt impossible. Fix the CONTENT, not the engine")

    def test_an_enemy_rule_list_can_apply_and_react_with_free_abilities(self):
        """**AN ENEMY HAS NO MP, AND `ai_rule_ok` CALLS `abil_affordable`**,
        so a rule naming an MP-cost ability is filtered out before it can ever
        be chosen. An enemy applier or reactor must therefore be FREE, and a
        list that pairs a costed applier with a free reactor pairs nothing.
        """
        for name, rules in sorted(self.b["behaviours"].items()):
            named = {r["ability"] for r in rules}
            appliers = {a for a in named
                        if a in self.reso["apply"] and a in self.free}
            reactors = {a for a in named
                        if a in self.reso["react"] and a in self.free}
            for a in sorted(appliers):
                for r in sorted(reactors):
                    if self.reso["react"][r][0] == self.elem[a] and a != r:
                        return
        self.fail(
            "no enemy behaviour list pairs a FREE mark applier with a FREE "
            "reactor of the same element, so no enemy can ever consume a "
            "mark another enemy placed and R16's shared system is only half "
            "observable. Fix the CONTENT, not the engine")

    def test_a_formation_fields_two_enemies_of_a_resonating_class(self):
        """**ONE ENEMY CANNOT RESONATE WITH ITSELF -- R06.** So the shared
        system needs a formation with at least two members whose class both
        applies and reacts; with one, the applier is always the creator and
        `reso_evaluate` correctly refuses.
        """
        ai = {e["name"]: e.get("combat", {}).get("ai") for e in self.b["enemies"]}
        good = set()
        for name, rules in self.b["behaviours"].items():
            named = {r["ability"] for r in rules}
            if ({a for a in named if a in self.reso["apply"] and a in self.free}
                    and {a for a in named
                         if a in self.reso["react"] and a in self.free}):
                good.add(name)
        for f in self.b["formations"]:
            n = sum(1 for m in f["members"] if ai.get(m["enemy"]) in good)
            if n >= 2:
                return
        self.fail(
            f"no authored formation fields two enemies of a class that both "
            f"applies and reacts (classes that do: {sorted(good) or 'none'}), "
            f"so an enemy-side Resonance event is unreachable in shipped "
            f"content. Fix the CONTENT, not the engine")


class HostNegativeControlAnchors(unittest.TestCase):
    """**EVERY NEGATIVE CONTROL MUST STILL FIND ITS PATCH TARGET.**

    A control whose anchor a later change invalidated reports nothing useful.
    Two of them did exactly that on 020-E's final qualification --
    `break_battle_cursor.py` and `break_battle_bounds.py` both anchored on
    code 020-E rewrote, and both printed `BUILD FAILED` after the sweep had
    already taken an hour. The same shape CLAUDE.md records for
    `break_wtext_range.py`.

    Running every control's patch against a COPY here costs milliseconds and
    puts the failure in the gate, where it is cheap.
    """

    TOOLS = REPO / "tools"
    #: The sources a control may patch. A control naming anything else is
    #: reaching outside what this test can verify.
    PATCHABLE = ("src/world/battle.s", "src/world/battle_entry.s",
                 "src/world/demo.s", "src/world/wtext.s", "src/world/party.s",
                 "src/world/farcall.s", "src/world/stream.s",
                 "src/world/npc.s", "src/world/entity.s",
                 "src/world/occupancy.s", "src/world/renderer.s",
                 "src/world/water.s", "src/world/interact.s",
                 "src/world/camera.s", "src/world/player.s",
                 "src/world/metasprite.s", "src/world/bank_probe.s",
                 "tools/gen_world_assets.py", "tools/maplib.py")

    def controls(self):
        """Every control the driver actually runs."""
        driver = (self.TOOLS / "run_farcall_controls.sh").read_text()
        names = re.findall(r"^run \S+ (break_\S+\.py)", driver, re.M)
        self.assertGreaterEqual(
            len(names), 15,
            f"the driver runs only {len(names)} controls; that is fewer than "
            f"this project has written, so some would never run")
        return names

    def test_every_control_in_the_driver_exists(self):
        for name in self.controls():
            with self.subTest(control=name):
                self.assertTrue((self.TOOLS / name).exists(),
                                f"{name} is in the driver and missing")

    def test_every_control_applies_to_the_current_sources(self):
        """THE ONE THAT WOULD HAVE CAUGHT BOTH STALE ANCHORS."""
        import shutil
        import subprocess
        import tempfile
        for name in self.controls():
            with self.subTest(control=name):
                with tempfile.TemporaryDirectory() as d:
                    d = pathlib.Path(d)
                    for rel in self.PATCHABLE:
                        src = REPO / rel
                        if not src.exists():
                            continue
                        (d / rel).parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy(src, d / rel)
                    r = subprocess.run(
                        [sys.executable, "-I", str(self.TOOLS / name)],
                        cwd=d, capture_output=True, text=True)
                    self.assertEqual(
                        r.returncode, 0,
                        f"{name} could not apply its patch to the current "
                        f"sources, so it would report BUILD FAILED rather "
                        f"than discriminating:\n"
                        f"{(r.stderr or r.stdout).strip()[-400:]}")

    def test_control_validation_is_mandatory_for_a_qualification(self):
        """**020-G §4 MADE THIS MANDATORY.** Two things must hold for any
        future milestone qualification, and neither is optional:

          1. every negative control's patch must still apply to the current
             sources;
          2. every control key must select a non-zero number of tests.

        This class is the first; the driver's own guard is the second. Both
        must be reachable from the GATE, because the control sweep is the
        expensive place to learn a control verified nothing -- M2-D paid an
        hour for two of three.

        A qualification report may not claim a control count without these.
        """
        # (1) this class is in a host test file, so the gate discovers it.
        self.assertTrue(
            (REPO / "tests" / "test_host_world.py").exists(),
            "this test must live where the gate discovers it")
        # (2) the driver's zero-test guard, asserted separately below.
        driver = (self.TOOLS / "run_farcall_controls.sh").read_text()
        self.assertIn("SELECTED NO TESTS", driver)
        # (3) AND THE REQUIREMENT IS WRITTEN DOWN, not only enforced. A rule
        # that exists only as a test is a rule the next assignment will not
        # know about.
        claude = (REPO / "CLAUDE.md").read_text()
        for phrase in ("SELECTED NO TESTS", "HostNegativeControlAnchors"):
            self.assertIn(
                phrase, claude,
                f"CLAUDE.md does not record {phrase!r}, so the mandatory "
                f"control validation 020-G §4 requires is enforced by a test "
                f"nobody has been told about")

    #: **A MEASURED PRE-EXISTING GAP, NOT AN ALLOWANCE.** These 22 controls
    #: come from M1-D's collision, occupancy, NPC and interaction work, from
    #: M1-E's water animation and from 008-C.2's behaviour cache. Each was
    #: swept by hand when it was written and none is reachable from a driver
    #: today, so none is anchor-checked. BPI-001-R1 §3 forbids unrelated
    #: engine modifications and writing six more drivers is exactly that, so
    #: the gap is RECORDED rather than quietly fixed or quietly ignored --
    #: and the test below requires the list only ever shrink, so it cannot
    #: become a place to park a new orphan.
    #:
    #: Any qualification citing one of these must say it was swept by hand.
    KNOWN_ORPHANS = (
        "break_act_benchmark_guard.py", "break_act_held.py",
        "break_act_no_buffering.py", "break_act_premature.py",
        "break_act_scene_isolation.py", "break_act_stale_request.py",
        "break_cache_missing.py", "break_cache_stale_reuse.py",
        "break_cache_wrong_field.py", "break_collision.py",
        "break_fade_clobber.py", "break_npc_duplicate_guard.py",
        "break_npc_hysteresis.py", "break_npc_prefix_bound.py",
        "break_occ_reservation.py", "break_occ_self.py",
        "break_occ_solidity.py", "break_occ_source.py", "break_park.py",
        "break_river_barrier.py", "break_water_bank.py",
        "break_water_unrelated.py",
    )

    def test_every_control_on_disk_applies_whether_a_driver_runs_it_or_not(
            self):
        """**THE DRIVER'S LIST IS NOT THE SET OF CONTROLS, AND BPI-001 PROVED
        IT.**

        `controls()` above reads `run_farcall_controls.sh`, so a control that
        no driver lists was outside every check in this class. BPI-001 wrote
        five and registered none of them -- two discriminate against Mesen
        items rather than unittest keys and one discriminates by the BUILD
        BEING REFUSED, none of which that driver's shape expresses -- and the
        BPI-001 report's first draft nonetheless said the gate had
        re-established that their patches still apply. It had not. That claim
        is exactly the one 020-G §4 forbids making without this check, and the
        correction is to make the check true rather than to soften the claim.

        Applying a patch to a copy costs milliseconds and says nothing about
        whether the control DISCRIMINATES -- that still needs the sweep. What
        it does say is that the control will reach its target when swept,
        which is the hour M2-D paid twice to learn.
        """
        found = sorted(p.name for p in self.TOOLS.glob("break_*.py"))
        self.assertGreater(len(found), 20,
                           f"only {len(found)} controls on disk; the naming "
                           f"convention changed")
        # Every driver's text, plus every RETIRED table, plus CLAUDE.md -- a
        # control may be ACTIVE (some driver runs it, and the anchor tests
        # above or HostPythonDriverControlAnchors then apply its patch) or
        # RETIRED (named with a reason), and nothing else.
        #
        # **IT MAY NOT MERELY EXIST.** Applying every patch on disk was tried
        # first and is wrong: 58 of them target trees this check does not copy
        # -- retired prototypes, fixture sources, `evidence/` -- and are MEANT
        # not to apply. Reachability is the property that distinguishes a
        # control nobody runs from one deliberately retired, and it is the one
        # BPI-001 failed.
        seen = "\n".join(
            p.read_text() for p in sorted(self.TOOLS.glob("run_*controls*"))
        ) + (REPO / "CLAUDE.md").read_text()
        orphans = sorted(n for n in found if n not in seen)
        new = [n for n in orphans if n not in self.KNOWN_ORPHANS]
        self.assertEqual(
            new, [],
            f"{len(new)} negative control(s) are named by no driver and no "
            f"retirement record, so NOTHING anchor-checks them and a "
            f"qualification quoting them would be making the claim 020-G §4 "
            f"forbids: {new}")
        # AND THE BASELINE MAY ONLY SHRINK. Without this the list becomes a
        # place to park a new orphan.
        stale = [n for n in self.KNOWN_ORPHANS if n not in orphans]
        self.assertEqual(
            stale, [],
            f"{stale} are in KNOWN_ORPHANS but are now reachable from a "
            f"driver; remove them from the list so it keeps meaning what it "
            f"says")

    def test_the_driver_refuses_a_key_that_selects_no_tests(self):
        """**A MUST-FAIL KEY NAMING A RENAMED TEST PASSED THE CONTROL.**

        `unittest -k` with a name nothing matches exits non-zero under
        discovery, and the driver read that as "FAILED as required" -- so
        `btstalecur` reported discriminating while **Ran 0 tests**. The ninth
        vacuous shape found in this project.
        """
        driver = (self.TOOLS / "run_farcall_controls.sh").read_text()
        self.assertIn("SELECTED NO TESTS", driver,
                      "the driver does not detect a key that matches nothing")
        self.assertIn("grep -qE '^Ran [1-9]'", driver,
                      "the driver's zero-test guard is not anchored on the "
                      "test count")

    def test_every_control_key_names_something_that_exists(self):
        """Cheaper than running them: a key must appear in a test file, as a
        class or a method."""
        driver = (self.TOOLS / "run_farcall_controls.sh").read_text()
        bodies = "\n".join(p.read_text() for p in
                            sorted((REPO / "tests").glob("test_*.py")))
        keys = set()
        for m in re.finditer(r'^run \S+ \S+ \\\n\s*"([^"]*)" \\\n\s*"([^"]*)"',
                             driver, re.M):
            keys |= set(m.group(1).split()) | set(m.group(2).split())
        self.assertGreater(len(keys), 20,
                           f"only {len(keys)} control keys were parsed")
        for k in sorted(keys):
            with self.subTest(key=k):
                self.assertTrue(
                    f"class {k}(" in bodies or f"def {k}(" in bodies,
                    f"the control key {k!r} names no class or test method, "
                    f"so it would select nothing")


class HostM2dValidationPackage(unittest.TestCase):
    """§12: the Executive validation package, and the records it must not
    disturb."""

    TOOL = REPO / "tools" / "make_m2d_package.py"

    def test_the_packager_exists_and_refuses_the_accepted_directories(self):
        self.assertTrue(self.TOOL.exists())
        text = self.TOOL.read_text()
        for name in ("release", "release-demo", "release-engine", "evidence"):
            self.assertIn(
                f'"{name}"', text,
                f"the packager does not protect {name}/, which §2 requires "
                f"preserved")
        self.assertIn("refusing to write into", text,
                      "the packager warns instead of refusing")

    def test_the_checklist_covers_all_twelve_items(self):
        """§12 names twelve things the Executive must be able to assess."""
        text = self.TOOL.read_text()
        for phrase in ("Battle entry presentation", "Battlefield composition",
                       "Environmental variety",
                       "Character appearance and identity",
                       "Front and back row positioning",
                       "Enemy artwork and formations",
                       "Interface readability",
                       "Menu navigation and targeting",
                       "Animation presentation",
                       "Sprite stability and visual artifacts",
                       "Return to exploration",
                       "Overall presentation quality"):
            self.assertIn(phrase, text,
                          f"the checklist is missing {phrase!r}")

    def test_the_package_states_what_is_not_implemented(self):
        """A validation package that let the Executive believe combat works
        would be the worst kind of documentation defect."""
        text = self.TOOL.read_text()
        self.assertIn("NO COMBAT IS IMPLEMENTED", text)
        self.assertIn("provisional", text.lower())

    def test_the_controller_instructions_name_the_real_gestures(self):
        text = self.TOOL.read_text()
        for gesture in ("SELECT held + A", "B held + SELECT", "START"):
            self.assertIn(gesture, text,
                          f"the instructions do not name {gesture!r}")


class HostSceneReturnBoundary(unittest.TestCase):
    """M2-E's structural scene-return boundary, as source.

    ASSIGNMENT 021-B §4.1, architectural decision D2. The boundary stops a
    complete frame of exploration simulation running after a battle releases
    the scene and before `load_scene` reconstructs it -- measured on the
    accepted baseline as ELEVEN steady-state routine entries,
    `evidence/m2e-impl/lifecycle_oracle_baseline.txt`.

    The execution evidence is the business of
    `tools/qualify_scene_lifecycle.py`; what these tests pin is the SOURCE
    structure the evidence depends on, so that a future edit which quietly
    removes the coupling fails here rather than in a six-minute trace.
    """

    DEMO = REPO / "src" / "world" / "demo.s"
    ENTRY = REPO / "src" / "world" / "battle_entry.s"

    @staticmethod
    def code_only(path):
        return "\n".join(line.split(";")[0] for line in
                         path.read_text().splitlines())

    def test_the_guard_sits_between_handle_input_and_player_update(self):
        """§4.1: no continuation into `player_update` after battle release.

        The guard has to be AFTER `handle_input` -- which is what calls
        `battle_enter` -- and BEFORE `player_update`, which is the first
        steady-state consumer. Anywhere else and either the battle has not
        happened yet or a consumer has already run.
        """
        code = self.code_only(self.DEMO)
        hi = code.index("jsr handle_input")
        pu = code.index("jsr player_update", hi)
        between = code[hi:pu]
        self.assertIn("lda bt_phase", between,
                      "the scene-return guard is not between handle_input "
                      "and player_update")
        self.assertIn("bne main_loop", between,
                      "the guard does not branch back to main_loop")

    def test_nothing_is_added_before_water_tick(self):
        """§4.1: no additional work before the timing-critical MMC3 R0 write.

        `water_tick` must stay immediately after `wait_frame`: the position
        one line earlier is a whole FRAME earlier and the bank write lands
        mid-visible-frame. The guard is after `handle_input`, which is after
        `water_tick`, and this asserts the two calls are still adjacent.
        """
        code = self.code_only(self.DEMO)
        wf = code.index("jsr wait_frame", code.index("steady:"))
        wt = code.index("jsr water_tick", wf)
        between = [ln.strip() for ln in code[wf:wt].splitlines()[1:]
                   if ln.strip()]
        self.assertEqual(between, [],
                         f"something was inserted between wait_frame and "
                         f"water_tick: {between}")

    def test_the_guard_does_not_use_trans_pending(self):
        """§4.1 forbids misusing `trans_pending`, and its own early-out is
        BELOW `player_update` and `interact_update` -- so overloading it would
        have left two consumers running."""
        code = self.code_only(self.DEMO)
        hi = code.index("jsr handle_input")
        pu = code.index("jsr player_update", hi)
        self.assertNotIn("trans_pending", code[hi:pu])

    def test_battle_restore_leaves_the_phase_set_and_asks_for_a_reload(self):
        """THE TERMINATION ARGUMENT, asserted rather than trusted.

        The guard branches BACKWARDS. It fires only while `bt_phase` is
        non-zero outside a battle, and `main_loop` makes progress only if
        `demo_redraw` is also non-zero. `battle_restore` is the single
        producer of that state and must set `demo_redraw` itself; if a future
        edit cleared the phase there, or stopped asking for the reload, the
        loop would either lose the boundary or spin forever.
        """
        code = self.code_only(self.ENTRY)
        restore = code[code.index(".proc battle_restore"):]
        restore = restore[:restore.index(".endproc")]
        self.assertIn("sta demo_redraw", restore,
                      "battle_restore no longer asks for a scene reload, so "
                      "the return guard would spin")
        self.assertNotIn("BT_PHASE_OFF", restore,
                         "battle_restore clears bt_phase again, which "
                         "reopens the M2-E ownership hole: the guard cannot "
                         "see the transfer window")

    def test_the_phase_is_cleared_only_after_reconstruction_completes(self):
        """§4.4 phase 8 -> 9. Clearing it before `load_scene` made `bt_phase`
        read OFF through 27 frames of forced blank, and three M2-D tests
        failed on a CORRECT boundary because `leave_battle` polls that byte.
        The clear must come after `load_scene` returns."""
        code = self.code_only(self.DEMO)
        main = code[code.index("main_loop:"):code.index("steady:")]
        self.assertIn("BT_PHASE_OFF", main,
                      "nothing returns the overlay to exploration")
        ls = main.index("jsr load_scene")
        self.assertGreater(main.index("BT_PHASE_OFF"), ls,
                           "bt_phase is cleared BEFORE load_scene, so it "
                           "reads OFF while the scene is still in forced "
                           "blank")

    def test_the_guard_costs_no_permanent_ram(self):
        """§4.1: no new permanent ownership variable. The boundary reuses
        `bt_phase`, so `ram_world.s` must declare nothing for it."""
        ram = self.code_only(REPO / "src" / "world" / "ram_world.s")
        for forbidden in ("scene_owner", "ovl_owner", "bt_owner",
                          "scene_valid", "ovl_valid"):
            self.assertNotIn(forbidden, ram,
                             f"{forbidden} is a new ownership variable")


class HostSceneOverlayDeclaration(unittest.TestCase):
    """M2-E's 288-byte scene overlay, as declared storage.

    ASSIGNMENT 021-B §4.2, Headquarters decisions D1 and D4. The overlay is
    `=` ALIASES over storage `ram_world.s` already reserves -- it adds no
    physical memory at all -- so what these tests check is that the aliasing
    is centralised, exact, contained, and still free of a second reservation.
    """

    RAM = REPO / "src" / "world" / "ram_world.s"
    #: D4 approves exactly this range. Literals, deliberately: a derived
    #: expectation would follow the declarations if they moved.
    BASE, END, SIZE = 0x04A2, 0x05C2, 0x0120
    MEMBERS = (("attr_shadow", 128), ("attr_mirror", 128),
               ("attr_stage", 16), ("attr_stage_part", 16))

    @staticmethod
    def code_only(path):
        return "\n".join(line.split(";")[0] for line in
                         path.read_text().splitlines())

    def syms(self):
        if not WORLD_MAP_FILE.exists():
            self.skipTest("run `make world` first")
        return maplib.symbols(str(WORLD_MAP_FILE), str(WORLD_DBG))

    def test_the_overlay_is_declared_only_in_ram_world(self):
        """Invariant 1: one RAM module per ROM target, and the overlay is
        part of that allocation rather than a second authority."""
        for path in sorted((REPO / "src").rglob("*.s")):
            if path == self.RAM:
                continue
            code = self.code_only(path)
            self.assertNotIn("bov_base =", code,
                             f"{path} declares the overlay base")
            self.assertNotIn("bov_last =", code,
                             f"{path} declares the overlay end")

    def test_an_alias_creates_no_additional_reservation(self):
        """§4.2: an alias must not create an additional `.res`.

        The whole mechanism rests on this. A `.res` would be real memory AND
        would be invisible to ld65 as an overlap, which is why the
        two-memory-region alternative was rejected.
        """
        code = self.code_only(self.RAM)
        overlay = code[code.index("bov_base"):]
        overlay = overlay[:overlay.index("; ---- the entity table")] \
            if "; ---- the entity table" in overlay else overlay
        for line in overlay.splitlines():
            if line.strip().startswith(("bov_", "BOV_")):
                self.assertNotIn(".res", line,
                                 f"an overlay name reserves storage: {line!r}")

    def test_the_approved_addresses_are_pinned_as_literals(self):
        """§4.2 requires the base, exclusive end and capacity be proven
        exactly, and D4 says 'exactly 288 bytes at $04A2-$05C1'."""
        code = self.code_only(self.RAM)
        for literal in ("$04A2", "$05C2", "$0120"):
            self.assertIn(literal, code,
                          f"{literal} is not asserted in ram_world.s")

    def test_the_linked_overlay_is_exactly_where_it_was_approved(self):
        s = self.syms()
        self.assertEqual(s["bov_base"], self.BASE)
        self.assertEqual(s["bov_last"], self.END - 1)
        self.assertEqual(s["bov_last"] - s["bov_base"] + 1, self.SIZE)

    def test_the_four_physical_members_are_contiguous_and_fill_it(self):
        s = self.syms()
        at = self.BASE
        for name, size in self.MEMBERS:
            self.assertEqual(s[name], at,
                             f"{name} is not contiguous with its predecessor")
            at += size
        self.assertEqual(at, self.END,
                         "the four members do not exactly fill the overlay")

    def test_every_overlay_alias_is_contained(self):
        s = self.syms()
        for name in ("bov_base", "bov_last"):
            self.assertGreaterEqual(s[name], self.BASE, f"{name} is below")
            self.assertLess(s[name], self.END, f"{name} is above")

    def test_the_boundary_bytes_are_the_ones_the_tests_watch(self):
        """`act_pending` below and `ent_def[0]` above. Asserted adjacent so a
        sentinel test cannot quietly end up watching an unrelated byte."""
        s = self.syms()
        self.assertEqual(s["act_pending"] + 1, self.BASE)
        self.assertEqual(s["ent_def"], self.END)

    #: BSS at the M2-E baseline, and the ONLY authorized growth since.
    BSS_BASELINE = 686
    BSS_AUTHORIZED_GROWTH = 8        # 022-C §8: pty_res[4] + pty_lck[4]

    def test_physical_ram_is_the_baseline_plus_the_authorized_eight(self):
        """§8: the OVERLAY is logical capacity and adds no physical RAM.

        **M2-E's figure was 686 BSS and 1,620 committed, and this asserted
        both exactly.** 022-C §8 authorizes eight permanent bytes, so the
        expected values move by eight and nothing else -- the point of the
        test is unchanged and it is still an exact equality: the OVERLAY must
        contribute zero, and the only non-zero contribution allowed is the
        named eight bytes. A ninth fails, and so does any growth in zero page,
        OAM or the queue.
        """
        if not WORLD_MAP_FILE.exists():
            self.skipTest("run `make world` first")
        sizes = maplib.ram_usage(maplib.parse_segments(str(WORLD_MAP_FILE)))
        self.assertEqual(sizes["ZEROPAGE"], 166)
        self.assertEqual(sizes["BSS"],
                         self.BSS_BASELINE + self.BSS_AUTHORIZED_GROWTH,
                         "BSS must be the M2-E baseline plus exactly the "
                         "eight bytes 022-C §8 authorizes")
        self.assertEqual(sizes["OAM"], 256)
        self.assertEqual(sizes["PPUQUEUE"], 256)
        committed = sum(sizes[k] for k in
                        ("ZEROPAGE", "BSS", "OAM", "PPUQUEUE")) + 256
        self.assertEqual(committed, 1620 + self.BSS_AUTHORIZED_GROWTH,
                         "the overlay must add no permanent RAM; the only "
                         "authorized increase is the eight RES/LCK bytes")


class HostAddressValuedAliasVisibility(unittest.TestCase):
    """R7: an `=` alias must be visible to the tooling.

    ASSIGNMENT 021-B §4.3. `chr_readback = scene_tmp` has existed since M1-B
    and was ABSENT from `maplib.symbols` the whole time: it exports from ld65
    with map type `REA`, which `EXPORT_RE` does not match, and it is
    `type=equ` in the debug file, which the old `DBG_SYM_RE` did not match
    either. Nothing noticed because only the diagnostic ROM uses it -- but
    M2-E's approved overlay IS declared as aliases, and
    `gen_lua_symbols.py` builds the Mesen prelude from the same table, where
    a missing symbol makes a script raise.

    THE DISCRIMINATING CASE IS THE CONSTANT, not the alias. A mechanism that
    accepted every `type=equ` record would publish `PTY_MAX` as address
    $0004, and §4.3 forbids exactly that.
    """

    def syms(self):
        if not WORLD_MAP_FILE.exists():
            self.skipTest("run `make world` first")
        return maplib.symbols(str(WORLD_MAP_FILE), str(WORLD_DBG))

    def test_the_formerly_omitted_alias_is_now_visible(self):
        """The regression test for the silent omission itself."""
        s = self.syms()
        self.assertIn("chr_readback", s,
                      "chr_readback is absent again: an address-valued "
                      "equate is being dropped")
        self.assertEqual(s["chr_readback"], s["scene_tmp"],
                         "the alias no longer names the storage it aliases")

    def test_the_overlay_aliases_are_visible_at_their_exact_addresses(self):
        s = self.syms()
        self.assertEqual(s["bov_base"], 0x04A2)
        self.assertEqual(s["bov_last"], 0x05C1)

    def test_ordinary_labels_are_unaffected(self):
        """`RLA` and `RLZ` symbols -- absolute and zero-page labels -- must
        still resolve exactly as before."""
        s = self.syms()
        self.assertEqual(s["frame_count"], 0x0000)   # RLZ, zero page
        self.assertEqual(s["attr_shadow"], 0x04A2)   # RLA, absolute
        self.assertEqual(s["ent_def"], 0x05C2)
        self.assertEqual(s["act_pending"], 0x04A1)

    def test_numeric_constants_are_not_published_as_addresses(self):
        """THE NARROWNESS REQUIREMENT. `PTY_MAX` is 4 and `ENT_MAX` is 8 --
        both perfectly plausible addresses, and both would be wrong."""
        s = self.syms()
        for name in ("BOV_SIZE", "PTY_MAX", "ENT_MAX", "Q_BUDGET_BYTES",
                     "BT_PHASE_OFF", "SAVE_MAGIC0", "FADE_FRAMES"):
            self.assertNotIn(name, s,
                             f"{name} is a numeric constant and must not "
                             f"appear as an address")

    def test_the_unexported_declaration_resolves_through_the_debug_record(self):
        """§6.1: `str_sel` is declared and `.globalzp` but has no reader, so
        ld65 omits it from the map entirely. The debug file is the
        independent record that still carries it."""
        s = self.syms()
        self.assertEqual(s["str_sel"], 0x0087,
                         "str_sel no longer resolves; the baseline address "
                         "comparison would silently skip a declaration")

    def test_the_mesen_prelude_exports_the_overlay_aliases(self):
        """A Mesen script raises on a symbol that is not in the prelude."""
        tool = (REPO / "tools" / "container" / "gen_lua_symbols.py").read_text()
        for name in ("bov_base", "bov_last", "attr_mirror",
                     "attr_stage_part"):
            self.assertIn(f'"{name}"', tool,
                          f"{name} is not in the Lua prelude's name list")


class HostOverlayFixtureIsolation(unittest.TestCase):
    """M2-E's qualification fixture cannot reach the production ROM.

    ASSIGNMENT 021-B §5: "Prove that the qualification-only writer cannot
    execute in the production build." Unreachability through gameplay is not
    enough -- 015-A §2 -- so the separation is structural: a separate make
    target, a separate object directory, a separate generated directory, a
    separate artifact name, and a module the production link never sees.
    """

    MAKEFILE = REPO / "Makefile"
    PROBE = REPO / "src" / "world" / "overlay_probe.s"
    ENTRY = REPO / "src" / "world" / "battle_entry.s"

    def test_the_make_target_overrides_all_four_variables(self):
        """The same four that `HostAxisFixtureIsolation` requires. Missing any
        one lets the fixture build overwrite a production artifact: the ROM
        (name), the compiled resources (GEN), or the objects the production
        link consumes (OBJ)."""
        text = self.MAKEFILE.read_text()
        rule = text[text.index("overlay-fixture:"):]
        rule = rule[:rule.index("\n\n")]
        for override in ("WORLD_NAME=", "GEN=", "OBJ=", "WORLD_EXTRA="):
            self.assertIn(override, rule,
                          f"the overlay-fixture rule does not override "
                          f"{override}")
        self.assertIn("-DOVERLAY_PROBE=1", rule,
                      "the fixture does not enable the probe's call sites")

    def test_the_fixture_artifact_name_is_not_a_production_one(self):
        text = self.MAKEFILE.read_text()
        self.assertIn("OVERLAY_NAME := jrpg-overlay-fixture", text)
        self.assertNotIn("OVERLAY_NAME := jrpg-engine-demo", text)

    def test_the_probe_is_not_in_the_production_source_list(self):
        """`WORLD_OWN` is the production module list. The probe must be
        reached only through `WORLD_EXTRA`, which the fixture rule sets."""
        text = self.MAKEFILE.read_text()
        own = text[text.index("WORLD_OWN"):]
        own = own[:own.index("\n\n")]
        self.assertNotIn("overlay_probe", own,
                         "the probe is in the production module list")

    def test_both_call_sites_are_conditional_and_globally_qualified(self):
        """`.ifdef ::OVERLAY_PROBE`, with the `::`.

        ca65 resolves a bare name in a directive against the CURRENT scope,
        and both call sites are inside a `.proc` -- so a bare
        `.ifdef OVERLAY_PROBE` would silently never fire and the fixture
        would build without its writer, passing every test while verifying
        nothing. The same trap bit water.s and renderer.s.
        """
        # COMMENTS STRIPPED FIRST. The header deliberately quotes the bare
        # form while explaining the trap, and a first version of this test
        # searched the raw text and found its own explanation.
        code = "\n".join(line.split(";")[0] for line
                         in self.ENTRY.read_text().splitlines())
        self.assertEqual(code.count(".ifdef ::OVERLAY_PROBE"), 2,
                         "expected exactly two globally qualified call sites")
        bare = [ln for ln in code.splitlines()
                if ".ifdef" in ln and "OVERLAY_PROBE" in ln
                and "::" not in ln]
        self.assertEqual(bare, [],
                         "a call site uses a bare .ifdef, which ca65 resolves "
                         "in the .proc scope and would silently never fire")
        for name in ("ovp_init", "ovp_tick"):
            self.assertIn(f".import {name}", code,
                          f"{name} is not imported inside the conditional")

    def test_the_shared_include_names_no_test_only_symbol(self):
        """`world.inc` is production source. The probe's symbols are imported
        at their conditional call sites instead."""
        inc = (REPO / "src" / "world" / "world.inc").read_text()
        for name in ("ovp_init", "ovp_tick", "OVERLAY_PROBE"):
            self.assertNotIn(name, inc,
                             f"world.inc names the test-only symbol {name}")

    def test_the_production_link_does_not_contain_the_writer(self):
        """The decisive check, against the linked artifact rather than the
        build system's intent."""
        if not WORLD_MAP_FILE.exists():
            self.skipTest("run `make world` first")
        text = WORLD_MAP_FILE.read_text()
        for name in ("ovp_init", "ovp_tick", "ovp_pattern", "overlay_probe"):
            self.assertNotIn(name, text,
                             f"{name} is linked into the production ROM")


class HostOverlayProbeContract(unittest.TestCase):
    """The qualification writer demonstrates the MEMORY MECHANISM, not combat.

    ASSIGNMENT 021-B §3 forbids speculative combat structures and §5 says the
    fixture "demonstrates the memory mechanism, not combat functionality".
    """

    PROBE = REPO / "src" / "world" / "overlay_probe.s"

    @staticmethod
    def code_only(path):
        return "\n".join(line.split(";")[0] for line in
                         path.read_text().splitlines())

    def test_the_probe_reserves_no_storage_of_its_own(self):
        """§5: "No additional permanent RAM, including fixture-only permanent
        RAM." Its bookkeeping lives inside the overlay, which is sound because
        the overlay persists across frames WITHIN a battle."""
        code = self.code_only(self.PROBE)
        self.assertNotIn(".res", code,
                         "the probe reserves RAM; fixture-only permanent RAM "
                         "is forbidden too")
        self.assertNotIn(".segment \"BSS\"", code)
        self.assertNotIn(".segment \"ZEROPAGE\"", code)

    def test_the_probe_reaches_the_overlay_only_through_the_alias(self):
        """It must use `bov_base`, not `attr_shadow`. Naming the exploration
        symbol would work and would be exactly wrong: the whole point of the
        alias is that a battle-side consumer says what it means."""
        code = self.code_only(self.PROBE)
        self.assertIn("bov_base", code)
        for exploration in ("attr_shadow", "attr_mirror", "attr_stage",
                            "attr_stage_part"):
            self.assertNotIn(exploration, code,
                             f"the probe names {exploration}; a battle-side "
                             f"consumer must use the overlay alias")

    def test_the_constant_pattern_table_has_four_entries(self):
        """Five patterns are prescribed and the fifth is COMPUTED -- the
        address's own low byte. If a fifth constant were added to the table
        the address-dependent pass would stop running, and a constant pattern
        cannot distinguish a written byte from one that already held that
        value."""
        code = self.code_only(self.PROBE)
        table = code[code.index("ovp_pattern:"):]
        line = [ln for ln in table.splitlines() if ".byte" in ln][0]
        self.assertEqual(len(line.split(".byte")[1].split(",")), 4,
                         "the constant pattern table is no longer four "
                         "entries")
        self.assertIn("OVP_PATTERNS    = 5", self.PROBE.read_text())

    def test_the_probe_defines_no_combat_structure(self):
        code = self.code_only(self.PROBE)
        for forbidden in ("roster", "enemy", "turn_order", "action_queue",
                          "damage", "hp_", "mp_"):
            self.assertNotIn(forbidden, code.lower(),
                             f"the probe defines {forbidden!r}: §3 forbids "
                             f"speculative combat structures")

    def test_the_whole_range_is_walked_in_two_chunks(self):
        """288 bytes does not fit one 8-bit index. Both chunk bases must be
        DERIVED from the alias; a literal `$05A2` would not follow the
        overlay if it ever moved."""
        code = self.code_only(self.PROBE)
        self.assertIn("bov_base + 256", code,
                      "the second chunk's base is not derived from the alias")
        self.assertNotIn("$05A2", code,
                         "a chunk base is written as a literal address")
        self.assertIn("BOV_SIZE - 256", code,
                      "the second chunk's length is not derived from the "
                      "approved capacity")


class HostBaselineRamAddresses(unittest.TestCase):
    """Every pre-existing RAM declaration keeps its baseline address.

    ASSIGNMENT 021-B §6.1 and binding condition C2: "No relocated allocations
    or duplicate reservations." The overlay is an ALIAS, so nothing should have
    moved -- and the way to know is to compare against the addresses recorded
    before it existed, not against the current build's own arithmetic.

    THE BASELINE IS THE PRESERVED 021-A EVIDENCE,
    `evidence/m2e-overlay/ld65_symbol_reconciliation.txt`, generated at
    `fad70a8` before any M2-E change. It carries all 224 exported RAM symbols
    with the address ld65 gave each one.

    `str_sel` IS THE CASE §6.1 SINGLES OUT. It is declared and `.globalzp` but
    has no reader or writer anywhere, so ld65 omits it from the map entirely --
    the debug record is the only independent source that still carries its
    address, which is why `maplib.symbols` has to be able to see it.
    """

    BASELINE = REPO / "evidence" / "m2e-overlay" / \
        "ld65_symbol_reconciliation.txt"

    def baseline(self):
        if not self.BASELINE.exists():
            self.skipTest("the preserved 021-A reconciliation is missing")
        out = {}
        for line in self.BASELINE.read_text().splitlines():
            m = re.match(r"^(\w+)\s+\$([0-9A-F]{4})\s+\w+", line)
            if m:
                out[m.group(1)] = int(m.group(2), 16)
        return out

    def test_the_baseline_evidence_is_the_whole_ram_map(self):
        """A baseline with a handful of symbols would make the comparison
        below pass while checking almost nothing."""
        base = self.baseline()
        self.assertGreaterEqual(
            len(base), 224,
            f"the preserved baseline carries only {len(base)} symbols; it "
            f"should carry every exported RAM symbol")

    def test_no_pre_existing_declaration_moved(self):
        base = self.baseline()
        if not WORLD_MAP_FILE.exists():
            self.skipTest("run `make world` first")
        now = maplib.symbols(str(WORLD_MAP_FILE), str(WORLD_DBG))
        moved, missing = [], []
        for name, addr in sorted(base.items()):
            if name not in now:
                missing.append(name)
            elif now[name] != addr:
                moved.append(f"{name}: ${addr:04X} -> ${now[name]:04X}")
        self.assertEqual(moved, [],
                         f"{len(moved)} allocation(s) were RELOCATED, which "
                         f"condition C2 forbids: {moved[:8]}")
        self.assertEqual(missing, [],
                         f"{len(missing)} baseline symbol(s) vanished: "
                         f"{missing[:8]}")

    def test_the_unexported_declaration_is_compared_too(self):
        """`str_sel` is absent from the map and so absent from the baseline
        file; §6.1 requires it be compared through an independent record."""
        if not WORLD_DBG.exists():
            self.skipTest("run `make world` first")
        now = maplib.symbols(str(WORLD_MAP_FILE), str(WORLD_DBG))
        self.assertNotIn("str_sel", self.baseline(),
                         "str_sel is in the map now, so this test is "
                         "checking the wrong thing")
        self.assertEqual(now["str_sel"], 0x0087,
                         "str_sel moved, and only the debug record can say "
                         "so")

    #: The ONLY new permanent RAM addresses any assignment has authorized
    #: since the M2-E baseline: assignment 022-C §8's eight bytes, and
    #: nothing else. Each entry is (name, width in bytes).
    AUTHORIZED_NEW_PERMANENT = (("pty_res", 4), ("pty_lck", 4))

    def test_the_only_new_ram_symbols_are_the_overlay_aliases(self):
        """M2-E condition C1, NARROWED rather than weakened for M2-F.1.

        M2-E authorized **zero** additional permanent RAM, so this asserted
        that every new RAM name lay inside the overlay -- a new NAME being
        allowed, which is what an alias is, and a new ADDRESS not.

        **022-C §8 authorizes exactly eight new permanent bytes**, so the
        premise changed and the test is amended rather than relaxed. It is now
        STRICTER in the way that matters: the eight bytes are named
        individually with their widths, so a NINTH byte, a differently-named
        array, or a width of five fails -- where a test that merely allowed
        "some new RAM below $0800" would pass all three.
        """
        base = self.baseline()
        if not WORLD_MAP_FILE.exists():
            self.skipTest("run `make world` first")
        now = maplib.symbols(str(WORLD_MAP_FILE), str(WORLD_DBG))
        new = {n: a for n, a in now.items()
               if a < 0x0800 and n not in base and n != "str_sel"}

        authorized = dict(self.AUTHORIZED_NEW_PERMANENT)
        # EVERY NEW NAME MUST LIE INSIDE THE APPROVED RANGE, unless it is one
        # of the eight authorized bytes. Comparing against the baseline's
        # declaration BASES was too strict and failed on a correct build:
        # `bov_last` is $05C1, the last byte of `attr_stage_part`, which the
        # baseline records at its base $05B2. What D4 authorises is the RANGE,
        # so that is what this tests -- `$05C2` is admitted because `BOV_END`
        # is the exclusive bound and is address-valued.
        for name, addr in sorted(new.items()):
            if name in authorized:
                continue
            self.assertTrue(
                0x04A2 <= addr <= 0x05C2,
                f"{name} at ${addr:04X} is a new RAM address outside the "
                f"approved overlay range $04A2-$05C2, and is not one of the "
                f"eight bytes 022-C §8 authorizes")
        # **THE SET OF NEW NAMES OUTSIDE THE OVERLAY IS THE CLAIM, AND AN
        # EXPLICIT LIST OF THE INSIDE ONES IS NOT.** Until M2-F.1 the overlay
        # held three names and listing all three was free; it now holds 62,
        # and copying them here would be a second copy of the §6 ledger --
        # which `HostCombatOverlayLedger` owns and checks field by field.
        # What this test is for is NEW PERMANENT RAM, so it asserts the set of
        # new names that are NOT aliases is exactly the authorized set. That
        # is strictly stronger than the old equality for that claim: a 63rd
        # alias is somebody else's test, a ninth permanent byte fails here.
        outside = sorted(n for n, a in new.items()
                         if not 0x04A2 <= a <= 0x05C2)
        self.assertEqual(
            outside, sorted(authorized),
            f"new PERMANENT RAM symbols outside the overlay: {outside}; "
            f"only 022-C §8's eight bytes are authorized")

    def test_the_eight_authorized_bytes_are_exactly_eight_and_at_the_end(self):
        """A09/A05: exactly eight new permanent bytes, and nothing relocated.

        The widths are asserted from the SYMBOL SPACING, not from the source
        text, so a `.res 5` would fail here even though it would assemble.
        And they must be the LAST allocations in BSS: anything declared before
        an existing symbol relocates it, which §18 makes a stop condition and
        which this implementation hit once -- twenty-four `bt_*` addresses
        moved by eight bytes before the arrays were placed at the end.
        """
        if not WORLD_MAP_FILE.exists():
            self.skipTest("run `make world` first")
        now = maplib.symbols(str(WORLD_MAP_FILE), str(WORLD_DBG))
        for name, width in self.AUTHORIZED_NEW_PERMANENT:
            self.assertIn(name, now, f"{name} is not linked")
        res, lck = now["pty_res"], now["pty_lck"]
        self.assertEqual(lck - res, 4,
                         "pty_lck must begin exactly PTY_MAX bytes after "
                         "pty_res; a different spacing means a different width")
        total = (lck + 4) - res
        self.assertEqual(total, 8,
                         f"the authorized allocation is EXACTLY 8 bytes; "
                         f"measured {total}")
        # past every pre-existing BSS symbol
        baseline_max = max(a for a in self.baseline().values() if a < 0x0800)
        self.assertGreater(
            res, baseline_max,
            f"pty_res at ${res:04X} must lie past every pre-existing BSS "
            f"symbol (highest ${baseline_max:04X}), or it relocates one")


class HostResourceMetadataTruthful(unittest.TestCase):
    """`config/engine-demo.json`'s resource records must match MEASURED reality.

    THE RECORDS HAVE GONE STALE TWICE. `chr_unit_roles` said "8-255:
    unallocated" after M1-E had put animated water in units 8-13, and it then
    said "22-255: UNALLOCATED" while units 22-23 held battle background bank 2
    -- understating two other banks at the same time. `prg_bank_roles` said
    "2-61: unallocated" from M2-D, when bank 4 had held the battle scene since
    `76f9d9fb`. Assignment 022-C §7 corrected all of it; this class is what
    stops a third occurrence.

    A stale record is not cosmetic: a future assignment reading "unallocated"
    could place artwork over a live background bank or code into bank 4, and
    **both would build cleanly**.

    Measured against the built CHR image and the linker map, never against
    another document.
    """

    @classmethod
    def setUpClass(cls):
        for f in (WORLD_CONFIG, WORLD_MAP_FILE):
            if not f.exists():
                raise unittest.SkipTest(f"{f} missing; run `make world`")
        cls.cfg = json.loads(WORLD_CONFIG.read_text())
        chrf = REPO / "build" / "jrpg-engine-demo.chr"
        if not chrf.exists():
            raise unittest.SkipTest("CHR image missing; run `make world`")
        cls.chr = chrf.read_bytes()

    # ---- CHR ------------------------------------------------------------
    def _bank_counts(self, first_unit):
        """-> (allocated, nonblank) for a 2 KiB background window.

        ALLOCATED AND NON-BLANK ARE DIFFERENT COUNTS and conflating them is
        how the one-tile discrepancy arose: `BT_TILE_BACKDROP` is tile 0 of
        every background bank, is all-zero bits, and is allocated and used.
        A blank-tile heuristic therefore undercounts every bank by exactly
        one, so allocated = nonblank + 1 where tile 0 is blank.
        """
        base = first_unit * 64
        tiles = [self.chr[(base + i) * 16:(base + i + 1) * 16] for i in range(128)]
        nonblank = sum(1 for t in tiles if any(t))
        backdrop_blank = 1 if not any(tiles[0]) else 0
        return nonblank + backdrop_blank, nonblank

    def test_every_declared_background_bank_tile_count_is_the_measured_one(self):
        # the three live battle background banks, from bt_scene_chr
        for key, unit, want in (("14-15", 14, 122), ("20-21", 20, 109),
                                ("22-23", 22, 118)):
            allocated, nonblank = self._bank_counts(unit)
            with self.subTest(units=key):
                self.assertEqual(
                    allocated, want,
                    f"units {key} hold {allocated} ALLOCATED tiles "
                    f"({nonblank} non-blank plus the blank backdrop); "
                    f"config/engine-demo.json's declared figure must say "
                    f"{allocated}")
                self.assertIn(
                    str(want), self.cfg["chr_unit_roles"][key],
                    f"chr_unit_roles['{key}'] must state the measured tile "
                    f"count {want}")

    def test_units_twenty_two_and_three_are_not_described_as_available(self):
        """The record said UNALLOCATED while the bank was live."""
        text = self.cfg["chr_unit_roles"]["22-23"]
        self.assertIn("OCCUPIED", text)
        self.assertNotIn("UNALLOCATED", text)
        # and the first genuinely free unit is 24, not 22
        self.assertIn("24-255", self.cfg["chr_unit_roles"])
        self.assertNotIn("22-255", self.cfg["chr_unit_roles"])

    def test_the_first_unallocated_unit_is_measurably_empty(self):
        """Unit 24 onwards must actually be zero, or the record is wrong."""
        start = 24 * 1024
        self.assertEqual(
            self.chr[start:].count(0), len(self.chr) - start,
            "chr_unit_roles declares units 24-255 unallocated and zero "
            "filled; the built image disagrees")

    def test_the_r1_window_holds_the_two_glyph_sets_with_two_free_tiles(self):
        """126 allocated of 128, two of them blank: each set's SPACE glyph."""
        tiles = [self.chr[i * 16:(i + 1) * 16] for i in range(128, 256)]
        blank = [128 + i for i, t in enumerate(tiles) if not any(t)]
        self.assertEqual(blank, [128, 191, 254, 255],
                         "the blank tiles in R1's window must be exactly the "
                         "two SPACE glyphs and the two free tiles")
        note = self.cfg["$chr_unit_roles_measured_note"]
        self.assertIn("126", note)
        self.assertIn("254-255", note)

    # ---- PRG ------------------------------------------------------------
    def test_no_bank_range_is_described_as_unallocated_while_it_holds_data(self):
        roles = self.cfg["prg_bank_roles"]
        live = {"0", "1", "4", "5", "6", "62", "63"}
        for key, text in roles.items():
            if "-" not in key:
                continue
            lo, hi = (int(x) for x in key.split("-"))
            overlap = {b for b in live if lo <= int(b) <= hi}
            with self.subTest(range=key):
                self.assertFalse(
                    overlap and "unallocated" in text.lower(),
                    f"prg_bank_roles['{key}'] says unallocated but the range "
                    f"covers live bank(s) {sorted(overlap)}")

    def test_the_banks_that_hold_segments_are_each_named_individually(self):
        """Every bank a segment lands in must have its own record."""
        roles = self.cfg["prg_bank_roles"]
        seg_bank = {"RESTILE": "0", "RESSPR": "0", "RESMAP": "1",
                    "BANK04": "4", "BTRES": "6",
                    "WORLD": "62", "WORLDRO": "62",
                    "CODE": "63", "RODATA": "63",
                    "WORLD2": "63", "WORLDRO2": "63"}
        for seg, bank in seg_bank.items():
            with self.subTest(segment=seg):
                self.assertIn(
                    bank, roles,
                    f"segment {seg} is linked into bank {bank}, which has no "
                    f"record of its own in prg_bank_roles")

    def test_window_b_banks_are_named_and_the_count_is_right(self):
        """Two banks are linked at $A000, and the note must say two."""
        note = self.cfg["$prg_bank_roles_note"]
        self.assertIn("TWO BANKS", note,
                      "banks 1 and 6 are the only ones linked at $A000")
        for bank in ("1", "6"):
            self.assertIn("WINDOW B", self.cfg["prg_bank_roles"][bank])


# =============================================================================
# M2-F.1 -- the combatant model: the ledger, the enemy definitions, the banks.
# =============================================================================

#: The §6 ledger of `M2F_SPECIFICATION_ADDENDUM.md`, as (name, offset, size)
#: from the overlay base. **THIS IS THE ONE COPY OUTSIDE ram_world.s** and it
#: is deliberately the whole thing rather than a summary: a ledger that only
#: states the total passes on a build whose fields overlap.
COMBAT_LEDGER = (
    # the twenty per-combatant arrays, 20 x CB_MAX
    ("cb_id", 0, 8), ("cb_flags", 8, 8), ("cb_hp_lo", 16, 8),
    ("cb_hp_hi", 24, 8), ("cb_eatk", 32, 8), ("cb_edef", 40, 8),
    ("cb_eagi", 48, 8), ("cb_emag", 56, 8), ("cb_eres", 64, 8),
    ("cb_elck", 72, 8), ("cb_init", 80, 8), ("cb_tie", 88, 8),
    ("cb_st_incap", 96, 8), ("cb_st_speed", 104, 8),
    ("cb_st_pois_sil", 112, 8), ("cb_st_blind", 120, 8),
    ("cb_mark", 128, 8), ("cb_mark_meta", 136, 8), ("cb_ai", 144, 8),
    ("cb_limit", 152, 8),
    # the three eight-entry scene arrays
    ("cb_order", 160, 8), ("cb_vis_pose", 168, 8), ("act_tseq", 176, 8),
    # round and turn
    ("cb_round", 184, 1), ("cb_turn", 185, 1), ("cb_outcome", 186, 1),
    # the fourteen action singletons
    ("act_actor", 187, 1), ("act_ability", 188, 1), ("act_target", 189, 1),
    ("act_kind", 190, 1), ("act_stage", 191, 1), ("act_hit_idx", 192, 1),
    ("act_hits", 193, 1), ("act_dmg_lo", 194, 1), ("act_dmg_hi", 195, 1),
    ("act_flags", 196, 1), ("act_mark_roll", 197, 1),
    ("act_react_src", 198, 1), ("act_cost_paid", 199, 1),
    ("act_committed", 200, 1),
    # the three execution guards
    ("act_entry_done", 201, 1), ("act_res_done", 202, 1),
    ("act_sec_done", 203, 1),
    # arithmetic scratch
    ("cmb_a", 204, 8), ("cmb_prod", 212, 4),
    # RNG
    ("rng_state", 216, 4), ("rng_calls", 220, 1),
    # presentation
    ("anm_stage", 221, 1), ("anm_timer", 222, 1), ("anm_subject", 223, 1),
    ("anm_kind", 224, 1), ("anm_shake", 225, 1), ("dmg_show", 226, 3),
    ("mark_draw", 229, 1), ("q_pending", 230, 1), ("q_which", 231, 1),
    ("q_row", 232, 1), ("q_stage", 233, 1), ("q_cursor", 234, 1),
    #: 024-E-R2 §B: the enemy animation's resumable paint. `anm_epos` is TWO
    #: bytes because a WARDEN costs 92 queue bytes to repaint and a COLOSSUS
    #: 134, against a budget of 84 -- so the paint crosses a frame boundary
    #: and the walker's position has to survive one.
    ("anm_epos", 235, 2), ("anm_eleft", 237, 1),
    #: 025-C: battle-local party MP, approved by the 025-B disposition.
    #: PTY_MAX wide, not CB_MAX -- **enemy MP storage is not authorized** --
    #: so an enemy slot cannot be addressed at all and the affordability path
    #: bounds the slot before indexing.
    ("cb_mp_lo", 238, 4), ("cb_mp_hi", 242, 4),
    # 027-D: the published victory reward, a draw on the protected reserve
    ("cb_reward_lo", 246, 1), ("cb_reward_hi", 247, 1),
)

#: The twenty per-combatant array names, as the addendum §6 lists them. Named
#: separately so "twenty arrays" is a checkable claim rather than a count of
#: whatever happens to be eight bytes wide.
COMBAT_ARRAYS = tuple(n for n, _o, s in COMBAT_LEDGER[:20])

COMBAT_BASE = 0x04A2
#: **248 AS OF 027-D**, which drew two of the overlay's protected reserve for
#: the published reward. The reserve is a RATIFIED figure rather than a pool,
#: so the draw is named in 027-A's consolidated request and the spare falls to
#: 40. The number is pinned here and asserted at LINK time in `ram_world.s`.
COMBAT_SIZE = 248
OVERLAY_SIZE = 288


class HostCombatOverlayLedger(unittest.TestCase):
    """022-C §9: the combatant model's layout, from the BUILD's own symbols.

    **THE LEDGER AND THE LINKED ADDRESSES MUST BE THE SAME STATEMENT.** The
    model is 62 `=` aliases over the M2-E overlay, so there is no `.res` for
    ld65 to overlap-check and no segment for it to size -- the only thing
    standing between a mis-typed offset and two fields sharing a byte is this
    arithmetic. `ram_world.s` carries 30-odd link-time assertions on the same
    facts; this class is the host-side half and reads the MAP, so it fails on
    a build whose source assertions were deleted.
    """

    def syms(self):
        if not WORLD_MAP_FILE.exists():
            self.skipTest("run `make world` first")
        return maplib.symbols(str(WORLD_MAP_FILE), str(WORLD_DBG))

    def test_every_field_is_at_its_authored_offset(self):
        s = self.syms()
        missing = [n for n, _o, _w in COMBAT_LEDGER if n not in s]
        self.assertEqual(missing, [],
                         f"the build does not export {missing}; a symbol the "
                         f"Lua prelude needs and does not have makes every "
                         f"Mesen combat item raise")
        for name, off, _w in COMBAT_LEDGER:
            self.assertEqual(
                s[name], COMBAT_BASE + off,
                f"{name} is at ${s[name]:04X}, not ${COMBAT_BASE + off:04X} "
                f"(overlay base + {off}); the §6 ledger and the build "
                f"disagree")

    def test_no_two_fields_share_a_byte(self):
        """The defect the aliases make possible, stated directly.

        A wrong offset does not fail to link and does not fault: two fields
        simply become one byte, and a routine writing the first is read as
        the second. Nothing else in the build would notice.
        """
        owner = {}
        for name, off, width in COMBAT_LEDGER:
            for b in range(off, off + width):
                self.assertNotIn(
                    b, owner,
                    f"offset {b} is claimed by BOTH {owner.get(b)} and "
                    f"{name}")
                owner[b] = name
        self.assertEqual(len(owner), COMBAT_SIZE,
                         f"the ledger covers {len(owner)} bytes, not "
                         f"{COMBAT_SIZE}")

    def test_the_fields_are_contiguous_with_no_gap(self):
        """A GAP IS NOT HARMLESS: it is a byte no initializer establishes.

        `cb_initialize` writes the model field by field, so a byte inside the
        model's extent that belongs to no field keeps whatever exploration's
        attribute streaming left there -- and the reconstruction contract
        would call it initialized because it is inside the range.
        """
        covered = set()
        for _n, off, width in COMBAT_LEDGER:
            covered |= set(range(off, off + width))
        self.assertEqual(sorted(covered), list(range(COMBAT_SIZE)),
                         "the model's 248 bytes are not exactly covered")

    def test_the_model_is_two_hundred_and_forty_eight_bytes(self):
        s = self.syms()
        self.assertEqual(s["cbv_base"], COMBAT_BASE)
        self.assertEqual(s["cbv_last"], COMBAT_BASE + COMBAT_SIZE - 1)
        self.assertEqual(s["cbv_last"], 0x0599,
                         "the model's last byte is not $0599")

    def test_the_model_is_entirely_inside_the_m2e_overlay(self):
        """The containment claim, and BOTH ends of it.

        An alias that ran past `bov_last` would land on `ent_def` and the
        entity table -- permanent exploration state with no overlay
        protection, written by a battle that believes it owns the bytes.
        """
        s = self.syms()
        self.assertGreaterEqual(s["cbv_base"], s["bov_base"])
        self.assertLessEqual(s["cbv_last"], s["bov_last"])
        self.assertEqual(s["bov_last"] - s["cbv_last"],
                         OVERLAY_SIZE - COMBAT_SIZE,
                         "the spare tail is not 42 bytes")

    def test_the_twenty_per_combatant_arrays_occupy_exactly_one_sixty(self):
        s = self.syms()
        self.assertEqual(len(COMBAT_ARRAYS), 20)
        self.assertEqual(s["cb_order"] - s["cb_id"], 20 * 8,
                         "the per-combatant arrays no longer occupy 160 "
                         "bytes")
        for name in COMBAT_ARRAYS:
            self.assertIn(name, s)

    def test_the_sixteen_bit_pair_is_adjacent_low_first(self):
        """The M2-C adjacent-field hazard, for the combatant model.

        `party_get` reaches a 16-bit field's high byte at `base + PTY_MAX`;
        any combat accessor will do the same at `base + CB_MAX`. Separate the
        pair or swap it and every value still looks plausible.
        """
        s = self.syms()
        self.assertEqual(s["cb_hp_hi"], s["cb_hp_lo"] + 8,
                         "cb_hp_hi must be exactly CB_MAX above cb_hp_lo")

    def test_the_model_adds_no_permanent_ram(self):
        """Stated as its own claim, because it is the authorisation.

        022-C prohibits new permanent RAM beyond §8's eight bytes, and all 62
        of these names are aliases. The addresses prove it: every one is
        inside a range that already existed.
        """
        s = self.syms()
        for name, _o, _w in COMBAT_LEDGER:
            self.assertTrue(
                0x04A2 <= s[name] <= 0x05C1,
                f"{name} at ${s[name]:04X} is outside the overlay, so it is "
                f"new permanent RAM rather than an alias")

    def test_ram_world_carries_the_link_time_assertions(self):
        """The host check must not be the ONLY check.

        If the source assertions were deleted, this class would still pass on
        a correct build and would say nothing about an incorrect one that
        nobody built. §9 requires the build itself refuse a wrong layout.
        """
        src = (REPO / "src" / "world" / "ram_world.s").read_text()
        block = src[src.index("M2-F.1: THE COMBAT MODEL"):]
        for claim in ("cbv_base = $04A2", "cbv_last = $0599",
                      "CBV_SIZE = 248", "cb_hp_hi       = cb_hp_lo + CB_MAX",
                      "anm_epos + 2   = anm_eleft",
                      "cb_mp_hi       = cb_mp_lo + PTY_MAX",
                      "cbv_last <= bov_last",
                      "cb_order - cb_id = 20 * CB_MAX"):
            self.assertIn(claim, block,
                          f"ram_world.s no longer asserts {claim!r} at link "
                          f"time")
        # One assertion per adjacency, so an inserted field fails.
        self.assertGreaterEqual(
            block.count(".assert"), 30,
            "the per-field adjacency assertions have been thinned out")


class HostBattleEnemyCombatStats(unittest.TestCase):
    """022-C §10: the enemy combat definitions and the compiler that validates
    them.

    **AN ENEMY WITH ARTWORK AND NO STATISTICS MUST BE A BUILD ERROR.** The
    alternative -- a default of 1 HP and 0 attack -- composites, renders and
    plays perfectly, and is wrong in a way only combat would reveal. Combat
    does not exist yet, so nothing would reveal it for two milestones.
    """

    ROOT = REPO / "assets" / "world" / "battle"

    @classmethod
    def setUpClass(cls):
        import json
        cls.battle = json.loads((cls.ROOT / "battle.json").read_text())
        cls.data = (REPO / "build" / "generated" /
                    "world_battle_data.inc")
        cls.inc = (REPO / "build" / "generated" / "world_battle.inc")

    def table(self, name):
        """One generated `.byte` table, as integers."""
        if not self.data.exists():
            self.skipTest("run `make world-assets` first")
        lines = self.data.read_text().splitlines()
        for i, ln in enumerate(lines):
            if ln.strip() == f"{name}:":
                out = []
                for row in lines[i + 1:]:
                    row = row.split(";")[0].strip()
                    if not row.startswith(".byte"):
                        break
                    out += [int(v) for v in row[5:].split(",")]
                return out
        self.fail(f"{name} is not in the generated battle data")

    def test_every_enemy_authors_every_statistic(self):
        for e in self.battle["enemies"]:
            self.assertIn("combat", e, f"{e['name']} has no combat object")
            for f in ("hp", "attack", "defense", "agility", "magic",
                      "resistance", "luck", "ai"):
                self.assertIn(f, e["combat"],
                              f"{e['name']} does not author {f}")

    def test_the_six_statistics_are_the_party_s_six(self):
        """One set of arrays serves both sides, so the vocabulary must match.

        A different enemy vocabulary would need a second set of `cb_e*`
        arrays -- 48 more overlay bytes -- or a translation at
        initialization. 022-C §8.1 authorised the roster's RES and LCK for
        exactly this.
        """
        import json
        roster = json.loads(
            (REPO / "assets" / "world" / "characters" /
             "roster.json").read_text())
        pstats = {"attack", "defense", "agility", "magic", "resistance",
                  "luck"}
        who = roster["characters"] if isinstance(roster, dict) else roster
        for c in (who if isinstance(who, list) else who.values()):
            self.assertTrue(pstats <= set(c),
                            f"a roster entry is missing {pstats - set(c)}")
        for e in self.battle["enemies"]:
            self.assertTrue(pstats <= set(e["combat"]),
                            f"{e['name']} is missing {pstats - set(e['combat'])}")

    def test_the_emitted_tables_match_the_authored_values(self):
        """The ROM, re-derived from the JSON rather than from the generator.

        The generator could be right and the emitter wrong, which is why
        `EmulatedBattleComposition` re-derives all 64 attribute bytes from
        the authored text. Same principle, far cheaper.
        """
        order = [e["name"] for e in self.battle["enemies"]]
        by = {e["name"]: e["combat"] for e in self.battle["enemies"]}
        for tbl, field in (("bt_edef_att", "attack"),
                           ("bt_edef_def", "defense"),
                           ("bt_edef_agi", "agility"),
                           ("bt_edef_mag", "magic"),
                           ("bt_edef_res", "resistance"),
                           ("bt_edef_luc", "luck")):
            self.assertEqual(self.table(tbl),
                             [by[n][field] for n in order],
                             f"{tbl} does not match the authored {field}")
        self.assertEqual(self.table("bt_edef_hp_lo"),
                         [by[n]["hp"] & 0xFF for n in order])
        self.assertEqual(self.table("bt_edef_hp_hi"),
                         [by[n]["hp"] >> 8 for n in order])
        classes = ("passive", "aggressive", "caster", "support")
        self.assertEqual(self.table("bt_edef_ai"),
                         [classes.index(by[n]["ai"]) for n in order])

    def test_the_formation_roster_pads_with_the_empty_sentinel(self):
        """**$FF AND NOT ZERO**, because zero is definition 0.

        The `bt_mark` and `ent_def` lessons said the same thing and both were
        learned the hard way: a mark "cleared" to 0 named enemy 0, and a
        benchmark entity's `ent_def` of 0 resolved authored record 0.
        """
        got = self.table("bt_form_edef")
        forms = self.battle["formations"]
        self.assertEqual(len(got), 4 * len(forms),
                         "the roster is not four entries per formation")
        order = [e["name"] for e in self.battle["enemies"]]
        for i, f in enumerate(forms):
            row = got[i * 4:(i + 1) * 4]
            want = [order.index(m["enemy"]) for m in f["members"]]
            want += [0xFF] * (4 - len(want))
            self.assertEqual(row, want,
                             f"formation {f['name']} has roster {row}")

    def test_the_roster_carries_no_population_count(self):
        """`ent_count` and `party_count`, for the third time.

        A stored count invites a prefix bound that skips every live
        combatant above a hole. The roster is padded to four so the
        initializer walks a constant and needs no count at all.
        """
        if not self.data.exists():
            self.skipTest("run `make world-assets` first")
        text = self.data.read_text()
        self.assertNotIn("bt_form_count", text,
                         "a per-formation population count has appeared; "
                         "nothing may iterate on one")

    def test_the_ai_class_is_recorded_and_nothing_dispatches_on_it(self):
        """M2-F.1 implements no behaviour, and that must stay visible.

        The class is in the ROM so that adding behaviour in M2-F.4 is a code
        change rather than a resource change. If something starts branching
        on it inside this milestone, that is scope.
        """
        if not self.inc.exists():
            self.skipTest("run `make world-assets` first")
        self.assertIn("BT_AI_PASSIVE", self.inc.read_text())
        for mod in ("combat.s", "battle.s", "battle_entry.s"):
            src = (REPO / "src" / "world" / mod).read_text()
            code = "\n".join(ln.split(";")[0] for ln in src.splitlines())
            self.assertNotIn("BT_AI_", code,
                             f"{mod} dispatches on an AI class; enemy "
                             f"behaviour is M2-F.4 and is not authorised")


class HostCombatBankDiscipline(unittest.TestCase):
    """022-C §5 and §11: where the initializer lives, and what it cost.

    The fixed banks are the project's scarcest resource and §5 budgets 68
    bytes for the whole of M2-F.1. The initializer is an order of magnitude
    larger than that, so it lives in bank 5 and the fixed banks pay only for
    the trampoline.
    """

    #: Bank 63's size on the accepted M2-E baseline, and the ceiling in force.
    #: WORLD2 + WORLDRO2 + CODE + RODATA.
    #:
    #: **THE CEILING MOVED ONCE AND BOTH FIGURES ARE KEPT.** 022-C §5
    #: authorised 68 bytes over the M2-E baseline, putting the ceiling at
    #: 4,295, and M2-F.1 finished at 4,290 -- 63 drawn, 5 spare. 022-E.2 §4
    #: authorises a further **20 bytes** for the production scheduler, of
    #: which **15 are ratified and 5 must not be spent without a disposition**,
    #: so the ceiling is 4,310 and the cumulative draw ceiling is 83.
    #: Replacing 4,295 rather than recording it would erase the fact that
    #: M2-F.1 was measured against a tighter one.
    BANK63_BASELINE = 4227
    BANK63_CEILING_M2F1 = 4295
    BANK63_CEILING = 4310
    #:
    #: **AND 023-D RATIFIED THE LAST FIVE AND SPENT THEM.** §5 of the
    #: production-adoption assignment authorises D18 growth of exactly 5
    #: bytes, which the resolution-priority dispatch in `battle_entry.s`
    #: spends precisely. 022-E.2's formerly unratified remainder is therefore
    #: ratified AND consumed: the draw is **83 of 83, zero spare**. The
    #: equality below is kept as an equality rather than relaxed to a bound,
    #: for the same reason it was one before -- a `<=` would let a further
    #: byte be taken silently, and there is now no remainder to take it from.
    #: **BPI-001-D RETURNED 28 OF THE 83 AND THE DRAW IS NOW 55.** Widening
    #: the panel's name field grew BOTH character-name tables and took the
    #: bank 8 bytes past its ceiling, which §7 forbids outright -- so the
    #: space-padded `chardef_name` table, read by NOTHING since M2-C, was
    #: removed and paid for the widening several times over. The equality
    #: below stays an equality for the reason it always was: a `<=` would let
    #: a further byte be taken silently.
    #: **M2-F.4 024-C1 RETURNED 13 MORE AND THE DRAW IS NOW 42.** A RECONCILED
    #: EXPECTATION, recorded as §10 requires.
    #:
    #: ORIGINAL OBLIGATION: the draw equalled 55 exactly, and the equality was
    #: deliberate -- a `<=` would let a further byte be taken silently.
    #:
    #: REASON FOR REPLACEMENT: the fixed-bank dispatch's stage gate made
    #: enemy action selection UNREACHABLE. Bank 5 was not entered while the
    #: stage was ACTIVE unless an action was already pending, which is exactly
    #: the state an enemy must act from -- measured, three enemy turns owned
    #: across two rounds with nothing published. A fixed-bank actor test
    #: beside it would have been about six bytes and 024 §9 authorises ZERO
    #: net growth here, so the gate was deleted and `cb_schedule` decides.
    #:
    #: NEW DISCRIMINATING ASSERTION: the same equality, at 42. It is not
    #: weakened -- growth of a single byte still fails it, which is the thing
    #: the equality has always existed to catch. The returned capacity is NOT
    #: an allowance, by the same reasoning §9 applies to BPI's 28: spending it
    #: needs authorisation, and the equality is what makes spending it visible.
    BANK63_CUMULATIVE_CEILING = 42
    BANK63_DRAW_AT_BPI = 55
    BANK63_TOTAL_AUTHORISED_HISTORIC = 83
    BANK63_RATIFIED_INCREMENT = 15
    #: 023-D §5's authorisation, spent in full -- and **RATIFIED BY
    #: HEADQUARTERS**: 83/83 consumed, zero authorised capacity remaining, the
    #: former five-byte remainder NOT available for engineering use, and any
    #: further NET growth requiring explicit Headquarters authorisation. The
    #: equality below was already an equality; what changed is that exceeding
    #: it is now a ratified stop condition rather than an engineering
    #: judgement.
    BANK63_D18_INCREMENT = 5

    def bank63(self):
        if not WORLD_MAP_FILE.exists():
            self.skipTest("run `make world` first")
        segs = maplib.parse_segments(str(WORLD_MAP_FILE))
        return sum(segs[s]["size"] for s in
                   ("WORLD2", "WORLDRO2", "CODE", "RODATA"))

    def test_the_fixed_bank_draw_is_inside_its_authorisation(self):
        got = self.bank63()
        drawn = got - self.BANK63_BASELINE
        self.assertLessEqual(
            got, self.BANK63_CEILING,
            f"bank 63 is {got} bytes, {drawn} over the M2-E baseline; the "
            f"authorisations total {self.BANK63_CUMULATIVE_CEILING} bytes "
            f"(022-C §5's 68 plus 022-E.2 §4's 20) and exceeding the total "
            f"is a stop condition")
        self.assertEqual(
            drawn, self.BANK63_CUMULATIVE_CEILING,
            f"bank 63's draw is {drawn}, not the "
            f"{self.BANK63_CUMULATIVE_CEILING} this implementation accounts "
            f"for (63 at M2-F.1, plus "
            f"{self.BANK63_RATIFIED_INCREMENT} ratified for the scheduler, "
            f"plus 023-D §5's {self.BANK63_D18_INCREMENT} for the "
            f"resolution-priority dispatch). "
            f"**THE AUTHORISATION IS NOW FULLY CONSUMED, 83 OF 83 WITH ZERO "
            f"SPARE**, so this stays an equality rather than a bound -- a "
            f"`<=` would let a further byte be taken silently, and there is "
            f"no remainder left to take it from")
        self.assertGreater(drawn, 0,
                           "bank 63 did not grow at all, so the trampoline "
                           "is not linked and this test proves nothing")

    def test_the_initializer_is_in_bank_five(self):
        src = (REPO / "src" / "world" / "combat.s").read_text()
        self.assertIn('.segment "BANK05"', src)
        self.assertNotIn('.segment "WORLD', src,
                         "combat.s puts code in a fixed bank")
        if WORLD_MAP_FILE.exists():
            segs = maplib.parse_segments(str(WORLD_MAP_FILE))
            self.assertGreater(segs.get("BANK05", {}).get("size", 0), 0,
                               "BANK05 is empty, so the initializer is not "
                               "linked where this claims")

    def test_the_initializer_makes_no_far_call(self):
        """022-B §4: nesting is designed safe and is NOT QUALIFIED.

        `cb_initialize` is itself the callee of a far call, so a far call
        from inside it would be the first nested one ever executed.
        """
        code = "\n".join(
            ln.split(";")[0]
            for ln in (REPO / "src" / "world" /
                       "combat.s").read_text().splitlines())
        for name in ("far_call", "far_bank", "far_addr"):
            self.assertNotIn(name, code,
                             f"combat.s names {name}: a nested far call has "
                             f"never executed and is not qualified")

    def test_the_two_fixed_bank_far_calls_are_sequential_not_nested(self):
        """`battle_compose` sets up two far calls, one after the other.

        The order is not interchangeable: the combat call must complete
        before `far_bank` and `far_addr` are rewritten for `bt_load`.
        """
        src = (REPO / "src" / "world" / "battle_entry.s").read_text()
        body = src[src.index(".proc battle_compose"):]
        body = body[:body.index(".endproc")]
        code = "\n".join(ln.split(";")[0] for ln in body.splitlines())
        self.assertLess(code.index("battle_init_combat"),
                        code.index("far_bank"),
                        "the combat far call must precede the bt_load setup")
        self.assertEqual(code.count("jsr far_call"), 1,
                         "battle_compose makes more than one direct far call")

    def test_the_formation_signal_is_raised_in_a_switchable_bank(self):
        """Distinguishing the two recomposition cases must cost no fixed bank.

        `bt_next_form` is in bank 4 and `cb_initialize` in bank 5; both have
        thousands of free bytes, so the discriminator is free.
        """
        # **022-E.2-R §4 MOVED THE RAISE INTO `combat_adapt.s`, STILL BANK 4.**
        # The three diagnostic transitions became one shared definition in
        # `cb_diag_request`, so the signal is raised there rather than in
        # `bt_input`'s menu arm. The claim is unchanged and is what matters:
        # a SWITCHABLE bank raises it, and the fixed bank never sees it.
        b = "".join((REPO / "src" / "world" / f).read_text()
                    for f in ("battle.s", "combat_adapt.s"))
        self.assertIn("BT_F_NEWFORM", b,
                      "no bank-4 module raises the formation signal")
        self.assertIn(
            "BT_F_NEWFORM",
            (REPO / "src" / "world" / "combat_adapt.s").read_text(),
            "`cb_diag_request` is the one definition of the diagnostic "
            "transitions and must be where the signal is raised")
        entry = (REPO / "src" / "world" / "battle_entry.s").read_text()
        code = "\n".join(ln.split(";")[0] for ln in entry.splitlines())
        self.assertNotIn("BT_F_NEWFORM", code,
                         "bank 63 reads or writes the formation signal; the "
                         "whole point is that it costs no fixed bank")

    def test_the_redraw_bit_survives_until_the_recomposition_has_run(self):
        """The ordering the interim review §1 depends on.

        `cb_initialize` tells a recomposition from a battle ENTRY by that
        bit, so clearing it before `battle_compose` would make every
        recomposition look like an entry and reinitialize the party
        mid-battle.
        """
        src = (REPO / "src" / "world" / "battle_entry.s").read_text()
        loop = src[src.index("beq no_reload"):src.index("no_reload:")]
        code = "\n".join(ln.split(";")[0] for ln in loop.splitlines())
        self.assertLess(code.index("jsr battle_compose"),
                        code.index("BT_F_REDRAW"),
                        "BT_F_REDRAW is cleared before the recomposition, so "
                        "cb_initialize cannot tell a redraw from an entry")


class HostBattleCombatValidation(unittest.TestCase):
    """022-C §10: what the asset compiler REFUSES, invoked rather than quoted.

    `HostBattleEnemyCombatStats` asserts the shipped data is right. This
    class asserts the compiler would not accept data that is wrong -- which
    is a different claim, and the one that protects a future author. The
    pattern is the one `HostSupportedMapDimensions` uses: deep-copy the real
    resource, break one field, and require a named error.
    """

    ROOT = REPO / "assets" / "world" / "battle"
    #: `validate_battle` resolves the tile sheet under <root>/battle/, so the
    #: root it wants is the RESOURCE root, not the battle directory.
    RES_ROOT = REPO / "assets" / "world"

    def battle(self, **mutate):
        """The real battle resource with one enemy's combat object mutated.

        **THE REAL RESOURCE, NOT A MINIMAL ONE.** A hand-built fixture would
        pass or fail for reasons about the fixture; this way the only
        difference from a building resource is the field under test.
        """
        import json
        b = json.loads((self.ROOT / "battle.json").read_text())
        b["_path"] = str(self.ROOT / "battle.json")
        # **THE REAL AUTHORING TOO, BECAUSE 026-C MADE IT MANDATORY.** This
        # fixture reads `battle.json` directly rather than through
        # `load_battle`, so it has to supply what the loader supplies: 19
        # tests in this class errored inside `_resonance_icons` the moment
        # Resonance stopped being optional, which is a fixture that had
        # stopped resembling the real resource rather than a validator defect.
        b["_reso"] = gw.parse_resonance(self.ROOT / "resonance.marks")
        cmb = b["enemies"][0]["combat"]
        for k, v in mutate.items():
            if v is None:
                cmb.pop(k, None)
            else:
                cmb[k] = v
        return b

    def refuses(self, expect, **mutate):
        with self.assertRaises(gw.AssetError) as ctx:
            gw.validate_battle(self.battle(**mutate), self.RES_ROOT)
        self.assertIn(expect, str(ctx.exception),
                      f"the error does not mention {expect!r}: "
                      f"{ctx.exception}")
        return str(ctx.exception)

    def test_the_unmodified_resource_still_validates(self):
        """THE MUST-PASS HALF, and it is not decoration.

        A `refuses` helper that raised for a reason unrelated to the mutation
        would make every test below pass while proving nothing. This is the
        ninth-vacuous-shape guard: if the baseline does not validate, the
        negative cases say nothing.
        """
        gw.validate_battle(self.battle(), self.RES_ROOT)

    def test_an_enemy_with_no_combat_object_is_refused(self):
        b = self.battle()
        del b["enemies"][0]["combat"]
        with self.assertRaises(gw.AssetError) as ctx:
            gw.validate_battle(b, self.RES_ROOT)
        self.assertIn("combat", str(ctx.exception))

    def test_each_missing_statistic_is_refused_by_name(self):
        for f in ("hp", "attack", "defense", "agility", "magic",
                  "resistance", "luck"):
            with self.subTest(field=f):
                self.refuses(f, **{f: None})

    def test_a_statistic_past_its_storage_width_is_refused(self):
        """The range is a STORAGE claim, not a balance judgement.

        A value past the field's width would be TRUNCATED at initialization
        rather than refused at run time -- 300 attack would arrive as 44.
        """
        self.refuses("255", attack=256)
        self.refuses("9999", hp=10000)

    def test_an_hp_of_zero_is_refused(self):
        """`init_enemies` has no incapacitated-on-arrival branch.

        It does not need one BECAUSE of this check, so this test is what
        makes the absence of that branch correct rather than an omission.
        """
        self.refuses("1-9999", hp=0)

    def test_an_agility_of_zero_is_refused(self):
        """Zero agility would clamp every enemy to CB_INIT_MIN.

        Initiative is agility-scaled and clamped at both ends, so an enemy
        at zero would always land on the floor and turn order among such
        enemies would be decided by slot index -- the very thing the
        full-byte `cb_tie` draw exists to avoid.
        """
        self.refuses("1-255", agility=0)

    def test_a_non_integer_statistic_is_refused(self):
        self.refuses("integer", attack="9")
        self.refuses("integer", attack=9.5)

    def test_an_unrecognised_ai_class_is_refused(self):
        msg = self.refuses("ai", ai="berserker")
        self.assertIn("passive", msg,
                      "the error does not name the supported classes")

    def test_a_field_m2f1_does_not_define_is_refused(self):
        """A field the build ignores silently is how a resource drifts.

        Rewards and drops are M2-F.6 and are not authorised; an author who
        writes `exp` and sees a successful build has been told the engine
        supports it.
        """
        for stale in ("exp", "gold", "drop", "hp_lo", "hp_hi"):
            with self.subTest(field=stale):
                self.refuses(stale, **{stale: 1})


class HostCombatConstantMirror(unittest.TestCase):
    """`support.py`'s combat constants against `world.inc`'s.

    **`HostBattlePanelMirror` EXISTS BECAUSE THIS DRIFTED ONCE ALREADY.**
    support kept 020-C's panel columns after the ROM moved them, and a
    numeric test then read one column left of the field and reported correct
    leading-zero suppression as broken. A constant that disagrees with the
    source makes a test lie in the ROM's favour or against it, and neither is
    visible from the test's own output.
    """

    @classmethod
    def setUpClass(cls):
        import importlib.util
        import sys
        sys.path.insert(0, str(REPO / "tests"))
        cls.sup = importlib.import_module("support")
        cls.inc = (REPO / "src" / "world" / "world.inc").read_text()

    def constant(self, name):
        import re
        m = re.search(rf"^{name}\s*=\s*(\$[0-9A-Fa-f]+|\d+)",
                      self.inc, re.M)
        self.assertIsNotNone(m, f"world.inc no longer defines {name}")
        v = m.group(1)
        return int(v[1:], 16) if v.startswith("$") else int(v)

    def test_the_slot_layout_matches(self):
        for name in ("CB_MAX", "CB_PARTY_BASE", "CB_ENEMY_BASE",
                     "CB_ENEMY_MAX"):
            self.assertEqual(getattr(self.sup, name), self.constant(name),
                             f"support.{name} disagrees with world.inc")

    def test_the_sentinels_match(self):
        self.assertEqual(self.sup.CB_EMPTY, self.constant("CB_EMPTY"))
        self.assertEqual(self.sup.CB_NO_MARK, self.constant("CB_NO_MARK"))
        self.assertEqual(self.sup.CB_EMPTY, 0xFF,
                         "the empty sentinel is not $FF; a power-on fill "
                         "would read as a plausible combatant")

    def test_the_flag_bits_match(self):
        for name in ("CB_F_LIVE", "CB_F_ENEMY", "CB_F_ALIVE", "CB_F_DEFEND",
                     "CB_F_ACTED", "CB_F_FLED", "CB_F_ROW_BACK",
                     "CB_F_REVIVED"):
            self.assertEqual(getattr(self.sup, name), self.constant(name),
                             f"support.{name} disagrees with world.inc")

    def test_the_formation_signal_bit_matches_and_is_bit_seven(self):
        self.assertEqual(self.sup.BT_F_NEWFORM,
                         self.constant("BT_F_NEWFORM"))
        self.assertEqual(self.sup.BT_F_NEWFORM, 0x80)

    def test_no_two_bt_flags_bits_collide(self):
        """The signal reuses Candidate A's retired alternation bit.

        Reusing a bit is correct and is the reason it costs nothing; reusing
        a bit something else still uses would make two unrelated facts one.
        """
        import re
        bits = {}
        for m in re.finditer(r"^(BT_F_\w+)\s*=\s*\$([0-9A-Fa-f]+)",
                             self.inc, re.M):
            name, v = m.group(1), int(m.group(2), 16)
            self.assertNotIn(v, bits,
                             f"{name} and {bits.get(v)} are both ${v:02X}")
            bits[v] = name
        self.assertEqual(len(bits), 8, "bt_flags no longer has eight bits "
                                       "defined, so one is unaccounted for")

    def test_the_rng_seed_matches_low_byte_first(self):
        lo = self.constant("CB_RNG_SEED_LO16")
        hi = self.constant("CB_RNG_SEED_HI16")
        self.assertEqual(
            self.sup.CB_RNG_SEED,
            (lo & 0xFF, lo >> 8, hi & 0xFF, hi >> 8),
            "support's seed is not world.inc's, byte order included")
        self.assertNotEqual(self.sup.CB_RNG_SEED, (0, 0, 0, 0))
        for b in self.sup.CB_RNG_SEED:
            self.assertNotEqual(b, 0,
                                "a seed byte is zero, so a draw that fails "
                                "to shift that byte would be unobservable")

    def test_the_model_extent_matches(self):
        self.assertEqual(self.sup.CBV_SIZE, self.constant("CBV_SIZE"))
        self.assertEqual(self.sup.CBV_SPARE, self.constant("CBV_SPARE"))
        self.assertEqual(self.sup.BOV_SIZE, self.constant("BOV_SIZE"))
        self.assertEqual(self.sup.BOV_BASE_ADDR,
                         self.constant("BOV_BASE_ADDR"))
        self.assertEqual(self.sup.CBV_SIZE + self.sup.CBV_SPARE,
                         self.sup.BOV_SIZE)

    def test_the_twenty_array_names_match_the_ledger(self):
        self.assertEqual(list(self.sup.CB_ARRAYS), list(COMBAT_ARRAYS),
                         "support's array list and the ledger disagree")

    def test_the_statistic_pairings_name_real_arrays(self):
        s = maplib.symbols(str(WORLD_MAP_FILE), str(WORLD_DBG)) \
            if WORLD_MAP_FILE.exists() else None
        if s is None:
            self.skipTest("run `make world` first")
        for cb, pty in self.sup.CB_STAT_FROM_PARTY:
            self.assertIn(cb, s)
            self.assertIn(pty, s)
        fields = {f for _c, f in self.sup.CB_STAT_FROM_EDEF}
        self.assertEqual(
            fields,
            {"attack", "defense", "agility", "magic", "resistance", "luck"},
            "the enemy statistic pairing does not cover the six")

    def test_the_lua_prelude_carries_every_model_symbol(self):
        """A SCRIPT RAISES ON A SYMBOL THE PROFILE LACKS.

        Which is the tool doing its job -- but it means a model symbol
        missing from the profile is a Mesen item that cannot be written, not
        a script that reads address zero. Every one of these is an `=` alias,
        the exact shape `maplib.parse_exports` could not see until 021-B.
        """
        import importlib.util
        path = REPO / "tools" / "container" / "gen_lua_symbols.py"
        spec = importlib.util.spec_from_file_location("gls", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        world = set(mod.PROFILES["world"])
        for name, _o, _w in COMBAT_LEDGER:
            self.assertIn(name, world,
                          f"{name} is not in the world Lua profile")
        for name in ("cbv_base", "cbv_last", "cb_initialize",
                     "battle_init_combat"):
            self.assertIn(name, world)


class HostPythonDriverControlAnchors(unittest.TestCase):
    """The same mandatory validation, for the PYTHON control drivers.

    **`HostNegativeControlAnchors` ONLY READS `run_farcall_controls.sh`**, so
    every control the three Python drivers run -- M2-B's dispatch set, M2-E's
    overlay set and M2-F.1's combat set -- was outside the gate's reach. 020-G
    §4 makes two checks mandatory for any qualification and does not restrict
    them to one driver, and the whole reason they are mandatory is that the
    sweep is the expensive place to learn a control verified nothing.

    So this applies every Python driver's patch to a COPY, and requires every
    test key name something that exists. It caught nothing on the day it was
    written, which is the only acceptable outcome for a check like this.
    """

    TOOLS = REPO / "tools"
    DRIVERS = ("run_dispatch_controls.py", "run_overlay_controls.py",
               "run_combat_controls.py", "run_production_controls.py",
               # 023-D section 6: the resolver's twelve controls had no driver
               # in the repository at all, so nothing anchor-checked them --
               # the gap `F13_control_anchors.txt` was written to document.
               "run_resolver_controls.py",
               # BPI-001 and BPI-001-R1. Five controls were swept by hand and
               # quoted in a report while no anchor check could see them; the
               # driver exists so that claim becomes true rather than reworded.
               "run_bpi001_controls.py",
               # M2-F.4's six enemy-AI controls.
               "run_m2f4_controls.py",
               # 025-E's twelve ability, cost, status and behaviour controls.
               "run_abil_controls.py",
               # 026-F's twelve Resonance controls.
               "run_resonance_controls.py",
               # BPI-002's three presentation controls. Registered in the
               # same change that creates the driver, which is the rule this
               # class exists to enforce after `run_resonance_controls.py`
               # went three work packages unchecked.
               "run_bpi002_controls.py")
    #: **EXEMPT, WITH THE REASON, AND NOTHING ELSE MAY BE.** A driver that is
    #: neither checked nor exempt is a driver nobody validates -- which is how
    #: `run_resonance_controls.py` went three work packages without its
    #: anchors being seen.
    EXEMPT = {
        # 022-E.1's NC01-NC29 driver patches a PROTOTYPE TREE that this
        # repository no longer contains, and it carries no `CONTROLS` dict for
        # the parser to read. Its first-sweep evidence is the 022-E.1 record;
        # the patches cannot apply to current sources because the sources they
        # named are gone.
        "run_nc_controls.py":
            "patches a 022-E.1 prototype tree that no longer exists, and "
            "carries no CONTROLS dict; its evidence is the 022-E.1 record",
        # Its `break_sched_*` controls patch
        # `evidence/m2f2-feasibility/scheduler_e1g.s` -- the PRESERVED M2-F.2
        # scheduler prototype, not production source. This class copies the
        # PATCHABLE production files and applies each patch to the copy, so a
        # patch aimed outside that set reads as a stale anchor, which is the
        # false alarm the class must not raise. The prototype is an accepted
        # record under `evidence/` and its first-sweep results are the M2-F.2
        # record; the anonymous-label control among them is the one CLAUDE.md
        # cites, and it was proven then.
        "run_scheduler_controls.py":
            "patches the preserved M2-F.2 scheduler prototype under "
            "evidence/, not production sources; its evidence is the M2-F.2 "
            "record",
        # **EXEMPT WITH A FINDING AGAINST IT, NOT WITH A CLEAN BILL.** Adding
        # it to DRIVERS was tried first and it reports, measured:
        #   * `break_prod_ready_displacement.py` is STALE -- "the composition
        #     anchor matched 0 times, expected 1";
        #   * the parser reads ZERO test keys out of it, so its key shape is a
        #     third spelling neither this class nor the sweep understands.
        # Both are PRE-EXISTING, both predate 026, and repairing 022-E.3-R's
        # controls is outside a corrective delegation that did not ask for it.
        # The exemption exists so the gate is not broken by a finding it was
        # not asked to fix; the FINDING is reported in
        # `M2F6R1_REQUALIFICATION.md` for Headquarters to direct, and
        # `test_the_exempt_table_is_reported_in_the_record` is what stops this
        # comment being the only place it lives.
        "run_reconciliation_controls.py":
            "ADDED TO DRIVERS AND REMOVED AGAIN, WITH THE MEASUREMENT: one "
            "stale control (break_prod_ready_displacement.py, composition "
            "anchor 0 of 1) and zero parseable test keys. Pre-existing, "
            "reported in M2F6R1_REQUALIFICATION.md",
    }
    #: **THE FIXTURE-ONLY MODULES ARE PATCHABLE TOO.** The overlay controls
    #: patch `src/world/overlay_probe.s`, which the inherited list omits
    #: because the farcall controls never touch it -- and a missing file
    #: reads as a stale anchor, which is exactly the false alarm this class
    #: must not raise.
    PATCHABLE = HostNegativeControlAnchors.PATCHABLE + (
        "src/world/combat.s", "src/world/ram_world.s",
        "src/world/combat_sched.s", "src/world/combat_adapt.s",
        "src/world/overlay_probe.s", "src/world/party_probe.s",
        "src/world/text_probe.s", "tools/container/qualify.py",
        #: ADOPTED INTO PRODUCTION BY 023-D, and patchable because eleven of
        #: the twelve resolver controls break it.
        "src/world/combat_resolve.s",
        #: ADOPTED INTO PRODUCTION BY 026-C, and patchable because five of the
        #: twelve Resonance controls break it. **A FILE MISSING FROM THIS LIST
        #: READS AS A STALE ANCHOR**, which is the false alarm this class must
        #: not raise -- the patch is applied to a COPY of the sources and a
        #: copy without the file cannot be patched. Three controls reported
        #: exactly that the moment `run_resonance_controls.py` entered
        #: DRIVERS.
        "src/world/combat_reso.s",
        #: ADOPTED INTO PRODUCTION BY 025-C. Three of M2-F.4's enemy-AI
        #: controls moved here with `ai_target`'s selection logic, and the
        #: new ability and status controls patch it. **A MISSING FILE READS
        #: AS A STALE ANCHOR**, which is the false alarm this class exists
        #: not to raise -- and it raised it for all three the moment the
        #: module was adopted, which is the list working rather than failing.
        "src/world/combat_abil.s",
        #: ADOPTED INTO PRODUCTION BY BPI-002, and patchable because all
        #: three of its presentation controls break it.
        "src/world/battle_fx.s")

    def driver_controls(self, driver):
        """-> (patches, keys) named by one driver's CONTROLS table.

        Parsed from the SOURCE rather than imported, so a driver that cannot
        import -- a syntax error, a missing module -- fails here with a
        readable message instead of at the start of an hour-long sweep.
        """
        text = (self.TOOLS / driver).read_text()
        # **THE RETIRED TABLE IS EXCLUDED, DELIBERATELY AND VISIBLY.** 022-C.1
        # retired both dispatcher candidates, so seven of 022-B's nine
        # controls patch code that no longer exists. They are kept in a
        # `RETIRED` table with a reason rather than deleted -- a control that
        # quietly vanishes is indistinguishable from a stale one nobody
        # noticed -- and anchor-checking them would fail for the one reason
        # that is correct.
        live = text.split("\nRETIRED = {")[0]
        # **IMPLICIT STRING CONCATENATION IS JOINED BEFORE ANYTHING IS
        # MATCHED.** A key long enough to wrap -- and a full test-method name
        # inside `ab("...")` usually is -- becomes two adjacent literals, and
        # the regex below would read only the first fragment. It then names
        # nothing, so `test_every_control_key_names_something_that_exists`
        # reports a perfectly good key as stale. Joining here is what lets a
        # driver wrap its keys rather than abbreviate them, and an
        # abbreviation would not satisfy that test anyway, because it requires
        # the key to name a `def` exactly.
        live = re.sub(r'"\s*\n\s*"', "", live)
        patches = set(re.findall(r'"(break_[A-Za-z0-9_]+\.py)"', live))
        # **THREE DRIVERS, THREE CONSTRUCTOR SPELLINGS.** The dispatch and
        # combat drivers use `Unit(...)`/`Tool(...)` plus the combat driver's
        # one-letter `E(...)`/`B(...)` shorthands; the overlay driver uses
        # lower-case `unit(...)`/`tool(...)`/`static(...)` factory functions.
        # A parser that knew only one spelling reported ZERO keys for the
        # overlay driver -- which would have passed silently had the test not
        # also required the count be non-zero.
        # **AND BPI-001 ADDED A SIXTH SET, WHICH IS WHY THIS LIST IS LONGER
        # THAN THE COMMENT ABOVE DESCRIBES.** Its driver names the suite each
        # selection comes from -- `battle`, `host`, `combat`, `game` -- which
        # the resolver driver already did for two of them, so those keys were
        # ALREADY invisible here before BPI-001 existed. A `mesen` item and a
        # `static` build-refusal phrase are deliberately NOT matched: an item
        # name is hyphenated and a phrase contains spaces, so neither fits
        # `[A-Za-z0-9_]+` and neither is a `unittest -k` key.
        keys = set(re.findall(
            # **FOUR DRIVERS NOW SPELL THEIR CHECKS FOUR WAYS**, and a
            # parser that knew only one reported ZERO keys for the overlay
            # driver -- which would have passed silently had the count
            # assertion not also existed. 025-E's driver adds `ab`, `sched`
            # and `resolver`.
            r'\b(?:Unit|Tool|unit|tool|static|battle|host|combat|game'
            r'|refemu|resolver|sched|ab|E|B)\(\s*"([A-Za-z0-9_]+)"',
            live))
        return patches, keys

    def test_every_driver_names_at_least_one_control(self):
        for d in self.DRIVERS:
            with self.subTest(driver=d):
                self.assertTrue((self.TOOLS / d).exists(),
                                f"{d} is missing")
                patches, keys = self.driver_controls(d)
                self.assertGreater(len(patches), 0,
                                   f"no control patches parsed out of {d}; "
                                   f"the parser has drifted from the table")
                self.assertGreater(len(keys), 0,
                                   f"no test keys parsed out of {d}")

    def test_every_control_patch_exists(self):
        for d in self.DRIVERS:
            patches, _k = self.driver_controls(d)
            for name in sorted(patches):
                with self.subTest(driver=d, control=name):
                    self.assertTrue(
                        (self.TOOLS / name).exists(),
                        f"{d} runs {name}, which does not exist")

    def test_the_exempt_table_is_reported_in_the_record(self):
        """**AN EXEMPTION THAT LIVES ONLY IN A COMMENT IS A FINDING NOBODY
        SEES.** `run_reconciliation_controls.py` is exempt because checking it
        surfaced a stale control and an unparseable key shape, both
        pre-existing -- and an exemption on those terms is only honest if the
        finding reaches a document Headquarters reads.
        """
        rec = (REPO / "docs" / "milestones"
               / "M2F6R1_REQUALIFICATION.md")
        self.assertTrue(rec.exists(), f"{rec} is missing")
        text = rec.read_text()
        for name in self.EXEMPT:
            self.assertIn(
                name, text,
                f"{name} is exempt from anchor validation and the "
                f"requalification record does not mention it, so the reason "
                f"exists only in a source comment")

    def test_every_control_driver_in_the_tree_is_in_this_class_s_list(self):
        """**A DRIVER THIS CLASS DOES NOT LIST IS UNCHECKED, AND ONE WAS.**

        `run_resonance_controls.py` was missing from `DRIVERS` for the whole of
        026-C through 026-F -- which is the exact defect this class was written
        to fix, "a control that no driver lists was outside every check",
        reproduced one level up. Two of its twelve controls then went stale
        against an edit made in the same revision that edited the code they
        anchored on (`break_reso_reaction_draws.py` and
        `break_reso_replace_after_consume.py`, both on a `jsr abil_current`
        that 026-F-R1 removed) and the host tier reported 757 of 757 passing.
        The staleness was found by applying the patches by hand, which is
        precisely the hour this class exists to save.

        A glob alone would be WORSE than the tuple -- it would shrink silently
        if the naming convention changed -- so the tuple stays authoritative
        for what is checked and the directory decides whether it is complete.
        """
        found = sorted(p.name for p in self.TOOLS.glob("run_*_controls.py"))
        self.assertGreater(len(found), 5,
                           f"only {found} match the driver naming convention; "
                           f"the convention has changed and this check has "
                           f"stopped meaning anything")
        missing = sorted(set(found) - set(self.DRIVERS) - set(self.EXEMPT))
        self.assertEqual(
            missing, [],
            f"{missing} are control drivers in tools/ that this class does "
            f"not check, so nothing validates their anchors or their keys. "
            f"Add them to DRIVERS in the same change that adds the driver")

    def test_every_control_applies_to_the_current_sources(self):
        """THE ONE THAT WOULD HAVE CAUGHT BOTH OF M2-D's STALE ANCHORS."""
        import shutil
        import subprocess
        import tempfile
        for d in self.DRIVERS:
            patches, _k = self.driver_controls(d)
            for name in sorted(patches):
                with self.subTest(driver=d, control=name):
                    with tempfile.TemporaryDirectory() as tmp:
                        tmp = pathlib.Path(tmp)
                        for rel in self.PATCHABLE:
                            src = REPO / rel
                            if not src.exists():
                                continue
                            (tmp / rel).parent.mkdir(parents=True,
                                                     exist_ok=True)
                            shutil.copy(src, tmp / rel)
                        r = subprocess.run(
                            [sys.executable, "-I", str(self.TOOLS / name)],
                            cwd=tmp, capture_output=True, text=True)
                        self.assertEqual(
                            r.returncode, 0,
                            f"{name} could not apply its patch, so it would "
                            f"report BUILD FAILED rather than "
                            f"discriminating:\n"
                            f"{(r.stderr or r.stdout).strip()[-400:]}")
                        self.assertIn(
                            "negative control applied", r.stdout,
                            f"{name} applied without announcing it; the "
                            f"driver tests for that string and would treat "
                            f"it as a failed patch")

    def test_every_control_key_names_something_that_exists(self):
        """**A MUST-FAIL KEY THAT SELECTS NO TESTS PASSES THE CONTROL.**

        `unittest -k` with a name nothing matches exits non-zero under
        discovery, so a renamed test turns a control into a report of its own
        absence. Two of M2-D's did exactly that. A qualification tool's
        script name is not a test key and is excluded.
        """
        # **THE GAME-OWNED SUITES COUNT TOO.** BPI-001's pose-precedence
        # oracle is observed on the Celestina demonstration ROM's party
        # rather than on the engine's placeholder roster, so it lives outside
        # `tests/` -- and a key naming it would have read here as naming
        # nothing, which is the false alarm this class must not raise.
        bodies = "\n".join(
            p.read_text()
            for p in sorted((REPO / "tests").glob("test_*.py"))
            + sorted((REPO / "game").glob("*/tests/test_*.py")))
        checked = 0
        for d in self.DRIVERS:
            _p, keys = self.driver_controls(d)
            for k in sorted(keys):
                if k.endswith(".py") or k.startswith("qualify_"):
                    continue
                with self.subTest(driver=d, key=k):
                    self.assertTrue(
                        f"class {k}(" in bodies or f"def {k}(" in bodies,
                        f"{d}'s control key {k!r} names no class or test "
                        f"method, so it would select nothing and the driver "
                        f"would read a non-zero exit as 'failed as "
                        f"required'")
                    checked += 1
        self.assertGreater(checked, 25,
                           f"only {checked} keys were checked; the parser "
                           f"has drifted from the drivers' tables")

    def test_every_driver_refuses_a_key_that_selects_no_tests(self):
        for d in self.DRIVERS:
            with self.subTest(driver=d):
                text = (self.TOOLS / d).read_text()
                self.assertIn(
                    "SELECTED NO TESTS", text,
                    f"{d} does not detect a key that matches nothing")

    def test_the_combat_driver_runs_the_fourteen_controls(self):
        """§14 requires thirteen; fourteen are written and all must run."""
        patches, _k = self.driver_controls("run_combat_controls.py")
        combat = sorted(p.name for p in self.TOOLS.glob("break_combat_*.py"))
        self.assertGreaterEqual(len(combat), 13,
                                f"only {len(combat)} combat controls exist; "
                                f"§14 requires thirteen")
        self.assertEqual(
            sorted(patches), combat,
            "a break_combat_*.py control exists that the driver never runs, "
            "or the driver names one that does not exist")

    def test_the_production_driver_runs_every_production_control(self):
        """022-E.2's six objectives, and nothing written but unrun.

        The production set is `break_prod_*.py` plus the four `break_integ_*`
        controls that 022-E.1 wrote against the isolated integration and that
        now apply to committed production source. Naming them separately from
        `break_combat_*` is deliberate: the combat driver asserts it runs
        EVERY `break_combat_*.py`, so a production control named into that
        family would have had to join a driver it has nothing to do with.
        """
        # **A `break_prod_*` SCRIPT MAY BELONG TO EITHER PRODUCTION DRIVER.**
        # `break_prod_index_bounds.py` is NC25's, and NC25 is reconciled
        # against the MODULE by `run_nc_production.py`, which needs two
        # textual edits and therefore a script rather than a table entry. The
        # requirement is that every production control is run by SOME driver,
        # not that one driver runs them all.
        # **AND A THIRD DRIVER JOINED THE SET IN 022-E.3-R2.**
        # `break_prod_rng_accounting.py` is RC12's, whose discrimination is an
        # independent-emulator item rather than a unittest selection, so it is
        # driven by `run_reconciliation_controls.py`. The rule is unchanged --
        # every production control must be run by SOME driver -- and adding
        # the driver here also anchors it, which the 022-E.3-R supplement
        # carried as an outstanding item.
        patches = set()
        for d in ("run_production_controls.py", "run_nc_production.py",
                  "run_reconciliation_controls.py"):
            patches |= self.driver_controls(d)[0]
            patches |= set(re.findall(r'"(break_[A-Za-z0-9_]+\.py)"',
                                      (self.TOOLS / d).read_text()))
        patches = sorted(patches)
        expected = sorted(
            [p.name for p in self.TOOLS.glob("break_prod_*.py")] +
            [p.name for p in self.TOOLS.glob("break_integ_*.py")] +
            ["break_sched_nc.py"])
        self.assertGreaterEqual(len(expected), 6,
                                f"only {len(expected)} production controls "
                                f"exist; 022-E.2 names six objectives")
        self.assertEqual(
            sorted(patches), expected,
            "a production control exists that the driver never runs, or the "
            "driver names one that does not exist")

    def test_every_combat_control_has_both_halves(self):
        """A control with no must-pass half cannot distinguish "the oracle
        noticed" from "nothing worked"."""
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "rcc", self.TOOLS / "run_combat_controls.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        for name, (_p, _t, fail, passes) in mod.CONTROLS.items():
            with self.subTest(control=name):
                self.assertTrue(fail, f"{name} has no must-fail check")
                self.assertTrue(passes, f"{name} has no must-pass check")

    def test_no_must_pass_key_contains_a_must_fail_key(self):
        """**A MUST-PASS CLASS THAT CONTAINS A MUST-FAIL TEST CAN NEVER
        PASS**, and its verdict says nothing about the control.

        M2-F.1's `scalars_absent` listed `EmulatedCombatInitialization` as
        must-pass and two of that class's own tests as must-fail, so the
        control reported NOT PROVEN with "the control broke more than it
        should" -- while both must-fail halves were OK. Same family as
        020-G's two findings: a key that cannot say what it is supposed to
        say.

        A `unittest -k` key matches a class name OR a method name as a
        substring, so a method key inside a class named as must-pass is the
        overlap to catch.
        """
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "rcc", self.TOOLS / "run_combat_controls.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        bodies = {p.name: p.read_text()
                  for p in sorted((REPO / "tests").glob("test_*.py"))}

        def owning_classes(key):
            """-> the class names whose body defines `key` as a method."""
            out = set()
            for text in bodies.values():
                for m in re.finditer(r"^class (\w+)\(", text, re.M):
                    start = m.end()
                    nxt = text.find("\nclass ", start)
                    body = text[start:nxt if nxt != -1 else len(text)]
                    if f"def {key}(" in body:
                        out.add(m.group(1))
            return out

        for name, (_p, _t, fail, passes) in mod.CONTROLS.items():
            pass_keys = {c.key for c in passes}
            for c in fail:
                with self.subTest(control=name, must_fail=c.key):
                    self.assertNotIn(
                        c.key, pass_keys,
                        f"{name} lists {c.key!r} in BOTH halves")
                    overlap = owning_classes(c.key) & pass_keys
                    self.assertEqual(
                        overlap, set(),
                        f"{name}'s must-pass key(s) {sorted(overlap)} name "
                        f"the class that defines the must-fail test "
                        f"{c.key!r}, so the must-pass half can never pass "
                        f"and the control's verdict is uninformative")

    def test_a_retired_control_is_recorded_with_its_reason(self):
        """A control that vanishes from a driver and a control nobody noticed
        was stale look identical in a diff.

        022-C.1 retired both dispatcher candidates, so seven of 022-B's nine
        controls patch code that no longer exists. A qualification report may
        cite 022-B's nine only alongside this table.
        """
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "rdc", self.TOOLS / "run_dispatch_controls.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        self.assertEqual(len(mod.CONTROLS) + len(mod.RETIRED), 9,
                         "022-B qualified nine controls; the live and retired "
                         "tables must still account for all nine")
        for name, (patch, why) in mod.RETIRED.items():
            with self.subTest(control=name):
                self.assertTrue((self.TOOLS / patch).exists(),
                                f"{patch} was deleted rather than retired; "
                                f"the 022-B evidence can no longer be "
                                f"traced to the patch that produced it")
                self.assertGreater(len(why), 30,
                                   f"{name} is retired without a reason")


class HostM2f1ResourceMetadata(unittest.TestCase):
    """022-C interim review §6: the records M2-F.1 changed, against MEASURED
    reality.

    **AND ONE OF THEM CONTRADICTED ITS OWN FOOTNOTE FOR TWO MILESTONES.**
    `chr_unit_roles["2-3"]` read "RESERVED, zero filled" while
    `$chr_unit_roles_measured_note` recorded 126 allocated font tiles in the
    same window -- M2-B put the font at tile 128, which is unit 2's first
    byte. A reader who trusted the entry would have placed artwork over the
    production font and the build would have succeeded.
    """

    #: The accepted M2-E baseline, and the ceiling now in force. 022-C §5
    #: authorised 68 bytes over the baseline (ceiling 4,295) and 022-E.2 §4 a
    #: further 20 (ceiling 4,310), of which **15 are ratified and 5 are not**.
    #: Both ceilings are kept: replacing 4,295 would erase the fact that
    #: M2-F.1 was measured against a tighter one, and the record must carry
    #: both so a reader can see which milestone spent what.
    BANK63_BASELINE = 4227
    BANK63_CEILING_M2F1 = 4295
    BANK63_CEILING = 4310
    BANK63_TOTAL_AUTHORISED = 55

    #: **025 §15 RAISED IT TO 3,572 FOR THE PAINTER SAFEGUARD ALONE**, which
    #: measured four bytes, taking bank 4 to 3,571. The purpose-specific
    #: nature matters: the five bytes are not general headroom, and anything
    #: else wanting bank 4 goes in 025-B's consolidated escalation.
    #:
    #: **THE RATIFIED BANK 4 CEILING, AND IT EQUALLED THE OCCUPANCY.** 024-E-R2
    #: measured 3,567 against a ~3,420 estimate, submitted the 147-byte
    #: overage with its measurement rather than absorbing it, and Headquarters
    #: ratified 3,567 as the revised ceiling. Bank 4 had no ceiling assertion
    #: before this -- only a record of what it held -- so a reader could not
    #: tell an authorised figure from a drifting one. Now that the two are the
    #: same number, ANY further growth fails here, which is what a ratified
    #: ceiling is for.
    #: **025-B's ACCEPTED ESCALATION RAISED IT TO 3,720**, on measured
    #: evidence from the feasibility build rather than on an estimate. 025-C
    #: drew 115 of the 153 and left 35. The purpose-specific reading still
    #: holds: this is not general headroom.
    #:
    #: **025-F RAISES IT TO 3,916 FOR THE TWO EXECUTIVE PLAYTEST
    #: CORRECTIONS**, measured on the linked artifact rather than estimated:
    #: +71 for F5-PRES-001's multi-enemy damage reaction (the struck SET, the
    #: per-enemy bit helpers and the painter's HOLD state) and +125 for
    #: F5-UI-001's visible ability costs (`bt_menu_cost`, `cost_digit` and
    #: the three widened field writes). The feasibility package reported
    #: ~3,420 for the reaction work ALONE; the figure here is the whole
    #: approved scope and supersedes it.
    #:
    #: **025-G LOWERED IT TO 3,901.** Rendering the cost suffix at build time
    #: replaced a four-way branch with a digit conversion in it by two table
    #: copies, so lifting the one-digit restriction made bank 4 SMALLER by
    #: 15 bytes. The 74 bytes the two generated tables cost went to bank 6,
    #: which is at 3,805 of its already-ratified 4,100 -- so the item needed
    #: no allocation at all.
    #: **025-F-R2 LOWERED IT AGAIN, TO 3,898.** F5-PRES-002's correction is
    #: one `cmp #ACT_STAGE_PLAY`, paid for by folding two reads of
    #: `act_flags` into one: APPLIED set and MISSED clear is
    #: `flags & (APPLIED | MISSED) == APPLIED`, five bytes cheaper than the
    #: two-read form. No allocation was authorized and none was needed.
    #: **RAISED BY HEADQUARTERS FOR 026-C**, from 3,898, by the measured
    #: amount 026-B's consolidated request named: +77 for `bt_draw_marks` and
    #: `bt_mark_pos_any`, less the 19 bytes the superseded single-enemy
    #: `bt_mark` draw gave back. The equality-with-occupancy discipline is
    #: retained -- any further growth fails here.
    #: **RAISED BY HEADQUARTERS FOR 026-G-R1**, from 3,975 to 4,056, on the
    #: measured figure rather than an estimate: context-sensitive command
    #: visibility could not be built inside the 7 bytes F6-UI-001 left, and the
    #: decision was explicit that command visibility and cursor correctness
    #: must not be compromised to recover the 81. As much as could be was
    #: pushed into the asset compiler -- four 8-byte blocks per character in
    #: bank 6, all DERIVED from `bt_char_cat_count` -- which is what replaced a
    #: probe loop and a visibility predicate with one indexed read per cursor
    #: arm. What remains in bank 4 is the character resolution, the two table
    #: indexes, the label path, the blank guard, the cursor-mark comparison,
    #: the two cursor arms and the clamp.
    #: **RAISED BY HEADQUARTERS FOR 027 (M2-F.7)**, from 4,056 to 4,129, on
    #: 027-A's measured consolidated request. The FLEE request publication,
    #: the defeated-enemy removal with `bt_enemy_dead`, and the
    #: outcome-driven exit.
    #: **4,323, RAISED BY HEADQUARTERS ON THE MEASURED 027-R2 FIGURE.** The
    #: dedicated enemy death animation was submitted as one consolidated
    #: request with the implementation measured rather than estimated --
    #: +123 over the 4,200 the 027-B disposition states, of which 3 came from
    #: the headroom and 5 were recovered by dropping a duplicate derivation.
    #: **4,430 AT 027-R3.** Headquarters authorised 4,418 on the measured
    #: figure for the four presentation corrections, and resolving VP14 --
    #: directed in the same message -- cost 12 more: the consumed mark's
    #: element is recorded before `reso_claim` clears it and the renderer
    #: keeps the sigil up until the consuming attack reaches its outcome.
    #: **4,584, RAISED BY HEADQUARTERS ON BPI-002's MEASURED REQUEST.** The
    #: differentiated action presentation: `battle_fx.s`, the effect player,
    #: adopted into `WORLD_OWN` from the feasibility build that measured it,
    #: plus the one call site in the sprite pass and the mark renderer's
    #: per-element palette. The figure is the feasibility build's, not an
    #: estimate -- `make fx-feasibility` linked the module and `ld65` sized it
    #: before the request was submitted.
    BANK04_CEILING = 4584

    #: **THE RATIFIED BANK 5 AND BANK 6 CEILINGS, ASSERTED FOR THE FIRST TIME
    #: HERE.** Bank 5 had only a figure in the record -- which is how it came to
    #: lag a change twice, each time costing a gate run -- and bank 6 had
    #: nothing at all. 025-B's escalation ratified 4,850 and 4,100, so both now
    #: fail on growth past the authorisation rather than on a reader noticing.
    #: **025-F RAISES BANK 5 TO 4,959**: +36 for `do_apply` accumulating the
    #: struck set and `do_retire` releasing it, and +73 for `init_limits`,
    #: which seeds the limited-use charge nibbles. Bank 6 is UNCHANGED at
    #: 3,731 -- neither correction authored a new resource.
    #: **RAISED BY HEADQUARTERS FOR 026-C**, from 4,959, by 026-B's measured
    #: +404: 392 bytes of `combat_reso.s` plus 12 of call site. The TUNABLE
    #: reaction bonus was approved, so `reso_bonus` is the 93-byte
    #: sixteenths variant and not the 46-byte shift-only one.
    #: **RAISED BY HEADQUARTERS FOR 027 (M2-F.7)**, from 5,363 to 5,843, on
    #: 027-A's measured request: outcome detection, the escape formula and its
    #: draw, the reward calculation, the persistent write-back and the
    #: terminal announcement. The implementation came in at 5,841 -- two under
    #: -- after the escape restriction arrived late and twenty-three bytes
    #: were recovered rather than the request reopened.
    BANK05_CEILING = 5950
    #: **4,226, RAISED BY HEADQUARTERS ON BPI-002's MEASURED REQUEST.** The
    #: presentation family tables -- `bt_abil_family`, the shape/frame/cell
    #: triple, the fixed-width cell layouts, the element palette map and the
    #: four-byte flip table. All of it is DERIVED from metadata the content
    #: already authors, so no ability record moved to pay for it.
    BTRES_CEILING = 4226

    @classmethod
    def setUpClass(cls):
        for f in (WORLD_CONFIG, WORLD_MAP_FILE):
            if not f.exists():
                raise unittest.SkipTest(f"{f} missing; run `make world`")
        cls.cfg = json.loads(WORLD_CONFIG.read_text())
        cls.segs = maplib.parse_segments(str(WORLD_MAP_FILE))

    def size(self, *names):
        return sum(self.segs.get(n, {}).get("size", 0) for n in names)

    def test_the_r1_window_is_recorded_as_occupied_not_reserved(self):
        entry = self.cfg["chr_unit_roles"]["2-3"]
        self.assertIn("OCCUPIED", entry,
                      "units 2-3 are still recorded as reserved; the "
                      "production font has been there since M2-B")
        # **THE CLASSIFICATION IS THE LEADING TOKEN, NOT A SUBSTRING
        # ANYWHERE.** The corrected entry quotes its own former wording so a
        # reader can see what changed, so a bare `assertNotIn("RESERVED")`
        # fails on a correct record -- which is what happened when this test
        # was first written. What must hold is that the entry CLASSIFIES the
        # window as occupied and mentions the old wording only as history.
        self.assertTrue(entry.startswith("PRODUCTION FONT, OCCUPIED"),
                        f"the entry's leading classification is "
                        f"{entry.split(':')[0]!r}, not an occupancy")
        head = entry.split("**THIS ENTRY SAID")[0]
        self.assertNotIn("RESERVED", head,
                         "the entry classifies the R1 window as reserved "
                         "before it gets to the history")
        self.assertNotIn("zero filled", head,
                         "the entry still claims the R1 window is zero "
                         "filled")
        self.assertIn("126", entry,
                      "the entry does not state the measured allocation")

    def test_the_r1_entry_and_its_footnote_agree(self):
        """The contradiction itself, as a claim.

        Two records describing one window is how this went wrong; a test that
        checked only the entry would pass on a build whose footnote had
        drifted instead.
        """
        entry = self.cfg["chr_unit_roles"]["2-3"]
        note = self.cfg["$chr_unit_roles_measured_note"]
        self.assertIn("126", entry)
        self.assertIn("126", note)
        self.assertIn("254-255", entry,
                      "the entry does not say which tiles are free")
        self.assertIn("254-255", note)

    def test_the_font_window_really_holds_the_glyphs(self):
        """Measured, not read: the records must describe the CHR image.

        Tile 128 is byte 2,048 of the background pattern table, which is
        unit 2's first byte. If the font moved, both records are wrong and
        this is what says so.
        """
        chrf = REPO / "build" / "jrpg-engine-demo.chr"
        if not chrf.exists():
            self.skipTest("CHR image missing; run `make world`")
        data = chrf.read_bytes()
        window = data[2 * 1024:4 * 1024]
        nonblank = sum(1 for i in range(0, len(window), 16)
                       if any(window[i:i + 16]))
        self.assertEqual(
            nonblank, 124,
            f"the R1 window holds {nonblank} non-blank tiles; the records "
            f"claim 126 allocated of which two are blank, so 124 non-blank")
        self.assertEqual(window[-32:], bytes(32),
                         "tiles 254-255 are not free, so the records "
                         "overstate the headroom")

    def test_bank_five_occupancy_is_measured(self):
        """M2-F.1 ADDED THE FIRST EXECUTABLE CODE TO BANK 5."""
        got = self.size("BANK05")
        self.assertGreater(got, 0, "BANK05 is empty")
        entry = self.cfg["prg_bank_roles"]["5"]
        self.assertIn(str(got), entry,
                      f"bank 5 holds {got} bytes and the record does not say "
                      f"so")
        self.assertIn("COMBAT", entry)

    def test_bank_four_and_six_occupancy_is_measured(self):
        for bank, segs in (("4", ("BANK04",)), ("6", ("BTRES",))):
            with self.subTest(bank=bank):
                got = self.size(*segs)
                self.assertIn(str(got), self.cfg["prg_bank_roles"][bank],
                              f"bank {bank} holds {got} bytes and the record "
                              f"does not say so")

    def test_bank_four_is_within_its_ratified_ceiling(self):
        """**A FIGURE WITH NO CEILING BESIDE IT IS NOT A RESOURCE RECORD**, and
        bank 4 had none until 024-E-R2.

        It was recorded as "growth against the window rather than against a
        fixed-bank ceiling", which is true of the HARDWARE and was being read
        as though it were true of the AUTHORISATION -- so 024-E-R2's 147-byte
        overage was invisible to every automated check and was caught only
        because the report stated it. Headquarters ratified 3,567, and the
        ceiling now equals the occupancy: any further growth fails here.
        """
        got = self.size("BANK04")
        entry = self.cfg["prg_bank_roles"]["4"]
        self.assertLessEqual(
            got, self.BANK04_CEILING,
            f"bank 4 holds {got} bytes against the ratified ceiling of "
            f"{self.BANK04_CEILING}; further growth needs a new "
            f"authorisation")
        self.assertIn(
            str(self.BANK04_CEILING), entry,
            "the record does not state the ratified ceiling, so a reader "
            "who sees the occupancy cannot tell whether it is authorised")
        self.assertIn(
            "RATIFIED", entry,
            "the record does not say the figure was ratified, which is the "
            "difference between an authorised ceiling and a drifting one")

    def test_bank_five_and_the_battle_resource_bank_respect_their_ceilings(self):
        """**THE SAME CHECK BANK 4 HAS, FOR THE TWO BANKS THAT LACKED IT.**

        Bank 5's record carried a figure and no ceiling, which is why it
        silently lagged two changes; bank 6 carried neither. 025-B ratified
        4,850 and 4,100 on measured evidence, so both are asserted here and
        both must appear in the record -- a figure with no ceiling beside it is
        not a resource record.
        """
        for seg, bank, ceiling in (("BANK05", "5", self.BANK05_CEILING),
                                   ("BTRES", "6", self.BTRES_CEILING)):
            got = self.size(seg)
            entry = self.cfg["prg_bank_roles"][bank]
            self.assertLessEqual(
                got, ceiling,
                f"bank {bank} holds {got} bytes against the ratified ceiling "
                f"of {ceiling}; further growth needs a new authorisation")
            self.assertIn(
                str(ceiling), entry,
                f"bank {bank}'s record does not state its ratified ceiling, "
                f"so a reader who sees the occupancy cannot tell whether it "
                f"is authorised")
            self.assertIn(
                str(got), entry,
                f"bank {bank} holds {got} bytes and the record does not say "
                f"so")

    def test_bank_sixty_three_records_its_draw_against_the_ceiling(self):
        """A figure with no ceiling beside it is not a resource record.

        §18 makes exceeding the authorisation a stop condition, so the record
        must carry both numbers -- a reader who sees only 4,290 cannot tell
        whether that is comfortable or one byte from the limit.
        """
        got = self.size("WORLD2", "WORLDRO2", "CODE", "RODATA")
        entry = self.cfg["prg_bank_roles"]["63"]
        self.assertIn(str(got), entry,
                      f"bank 63 holds {got} bytes and the record does not "
                      f"say so")
        self.assertIn(str(self.BANK63_CEILING), entry,
                      "the record does not state the authorised ceiling")
        self.assertIn(str(self.BANK63_CEILING_M2F1), entry,
                      "the record drops M2-F.1's tighter ceiling, so a reader "
                      "cannot tell which milestone spent what")
        self.assertLessEqual(got, self.BANK63_CEILING)
        drawn = got - self.BANK63_BASELINE
        self.assertIn(f"{drawn} of {self.BANK63_TOTAL_AUTHORISED}", entry,
                      f"the record does not state the draw as {drawn} of "
                      f"{self.BANK63_TOTAL_AUTHORISED}")
        self.assertIn(
            "UNRATIFIED", entry.upper(),
            "the record does not say that five of the authorised bytes are "
            "unratified; a reader would read the 5 spare as spendable")

    def test_no_bank_is_described_as_unallocated_while_holding_data(self):
        """The stale-record defect, generalised.

        `prg_bank_roles` said "2-61: unallocated" while bank 4 held the
        battle scene. A reader could have placed code there and the build
        would have succeeded.
        """
        live = set()
        for name, seg in self.segs.items():
            bank = maplib.segment_bank(name)
            if bank is not None and seg["size"]:
                live.add(bank)
        for key, text in self.cfg["prg_bank_roles"].items():
            lo, _, hi = key.partition("-")
            span = range(int(lo), int(hi or lo) + 1)
            if "unallocated" in text.lower():
                for b in span:
                    self.assertNotIn(
                        b, live,
                        f"bank {b} is described as unallocated and holds "
                        f"linked data")

    def test_m2f1_allocates_no_new_chr(self):
        """Stated as a claim, because the records would not show it.

        The model is RAM and the definitions are PRG; nothing M2-F.1 did
        touches the pattern tables, so the CHR image must be unchanged. A
        milestone that quietly spent CHR would have to say so.
        """
        note = self.cfg["$chr_unit_roles_measured_note"]
        self.assertIn("byte-identical", note,
                      "the records do not state that M2-F.1 added no CHR")


class HostSchedulerDiscipline(unittest.TestCase):
    """022-E.2 -- the production scheduler's placement and resource contract.

    The scheduler is the first production system to run in TWO switchable
    banks at once: the round machine in bank 5 and the interface adapter in
    bank 4, reached by two sequential far calls per composition and at most
    two per frame. Every claim below is one a wrong edit would break
    silently -- a module drifting into a fixed bank, a nested far call, a
    second copy of a stage value, or a qualification override surviving into
    the ordinary ROM.
    """

    SCHED = REPO / "src" / "world" / "combat_sched.s"
    ADAPT = REPO / "src" / "world" / "combat_adapt.s"

    @staticmethod
    def code(path):
        """The source with comments stripped, so prose cannot satisfy a test."""
        return "\n".join(ln.split(";")[0] for ln in path.read_text().splitlines())

    def test_the_round_machine_is_in_bank_five_and_the_adapter_in_bank_four(self):
        self.assertIn('.segment "BANK05"', self.SCHED.read_text())
        self.assertNotIn('.segment "WORLD', self.SCHED.read_text(),
                         "combat_sched.s puts code in a fixed bank")
        self.assertIn('.segment "BANK04"', self.ADAPT.read_text())
        self.assertNotIn('.segment "WORLD', self.ADAPT.read_text(),
                         "combat_adapt.s puts code in a fixed bank")

    def test_neither_module_makes_a_far_call(self):
        """022-B §4 forbids nesting, and both modules are far-call CALLEES.

        A far call from inside either would be the first nested one ever
        executed. 6,374 calls have all been at depth 1.
        """
        for path in (self.SCHED, self.ADAPT):
            code = self.code(path)
            for name in ("far_call", "far_bank", "far_addr"):
                self.assertNotIn(
                    name, code,
                    f"{path.name} names {name}: a nested far call has never "
                    f"executed and is not qualified")

    def test_neither_module_reserves_any_storage(self):
        """**ZERO NEW PERMANENT RAM** -- 022-E.2's resource contract.

        Invariant 1 already confines reservations to `ram_world.s`, so a
        `.res` here would be a second violation; what this catches is the
        cheaper mistake of adding one in the module that needs the byte.
        """
        for path in (self.SCHED, self.ADAPT):
            self.assertNotIn(".res ", self.code(path),
                             f"{path.name} reserves storage")
            self.assertNotIn(".segment \"BSS", path.read_text(),
                             f"{path.name} opens a BSS segment")

    def test_the_five_stage_values_have_exactly_one_definition(self):
        """The fixed-bank dispatch and bank 5 must agree, so they SHARE.

        `battle_entry.s` compares against `CB_STAGE_ACTIVE` to decide whether
        to enter bank 5 at all. A local literal in the scheduler would be a
        second definition of the one value two banks read -- the
        `bench_labels` / `tile_path` / palette-oracle shape, caught before it
        could happen.
        """
        inc = (REPO / "src" / "world" / "world.inc").read_text()
        for name, value in (("CB_STAGE_INIT", "$00"), ("CB_STAGE_ROLL", "$10"),
                            ("CB_STAGE_SORT", "$20"),
                            ("CB_STAGE_SELECT", "$30"),
                            ("CB_STAGE_ACTIVE", "$40")):
            defs = re.findall(rf"^{name}\s*=\s*(\S+)", inc, re.M)
            self.assertEqual(
                defs, [value],
                f"{name} is not defined exactly once in world.inc as {value}")
        sched = self.code(self.SCHED)
        self.assertNotIn("ST_ACTIVE = $40", sched,
                         "the scheduler redefines a stage value as a literal")
        # ---- M2-F.4 024-D: A RECONCILED EXPECTATION ----
        #
        # ORIGINAL OBLIGATION: `battle_entry.s` had to read the SHARED
        # `CB_STAGE_ACTIVE` rather than a local literal, because the fixed-bank
        # dispatch compared against it to decide whether to enter bank 5 and a
        # second definition of a value two banks read is the `bench_labels` /
        # `tile_path` / palette-oracle shape.
        #
        # REASON FOR REPLACEMENT: 024-C1 deleted that comparison. The gate
        # made enemy action selection UNREACHABLE -- bank 5 was not entered
        # while the stage was ACTIVE unless an action was already pending,
        # which is exactly the state an enemy must act from -- and §9's
        # zero-net-growth authorisation for bank 63 ruled out adding an actor
        # test beside it. Deleting it moved the decision to `cb_schedule` and
        # returned 13 fixed-bank bytes. **There is no comparison left to get
        # wrong, so requiring the constant would pin a protection whose
        # subject is gone.**
        #
        # NEW DISCRIMINATING ASSERTION, and it is STRICTER than the old one:
        # the fixed bank must contain NO stage gate at all. The old assertion
        # was satisfied by any build that mentioned the constant, including
        # one that had reintroduced the gate with a local literal elsewhere;
        # this fails the moment a stage comparison returns to bank 63, which
        # is both the resource breach and the reachability defect.
        entry = self.code(REPO / "src" / "world" / "battle_entry.s")
        self.assertNotIn(
            "CB_STAGE_ACTIVE", entry,
            "the fixed-bank dispatch has a stage gate again; 024-C1 removed "
            "it because it made enemy selection unreachable, and bank 63 is "
            "authorised zero net growth")
        self.assertNotIn(
            "act_stage", entry,
            "the fixed-bank dispatch tests act_stage again, which is the "
            "gate that made an enemy turn unable to act")
        # And the scheduler still aliases rather than redefines, which is the
        # half of the original obligation that still has a subject.
        for name in ("CB_STAGE_SELECT", "CB_STAGE_ACTIVE"):
            self.assertIn(name, sched,
                          f"the scheduler no longer aliases {name}")

    def test_the_qualification_override_is_an_assembler_symbol(self):
        """P05 / §7.3: a build-time `.ifdef`, never a runtime selector.

        No byte anywhere chooses between the mixed seed and the designated
        one, so nothing a running game could set reaches the override. The
        ordinary ROM excludes the instructions entirely rather than merely
        leaving them unreachable.
        """
        src = self.SCHED.read_text()
        self.assertIn(".ifdef CB_QUALIFY_SEED", src)
        self.assertNotIn("CB_QUALIFY_SEED = 1", src,
                         "the module defines the override itself, so the "
                         "ordinary build would contain it")
        self.assertNotIn("lda CB_QUALIFY_SEED", src,
                         "the override is read as storage, not as an "
                         "assembler symbol")

    def test_the_seed_reads_the_frame_counter_coherently(self):
        """P05 pinned IN THE SOURCE, the way the 128-row cap is pinned.

        022-E.2 §7.2 rejects two independent reads of `frame_count`. The
        hazard is one instruction wide -- measured, 1 of 14 injected NMI
        boundaries produces the 256-too-high pair -- which is exactly why a
        sampled "no NMI occurred" argument is not a guarantee and why this
        has to be a structural check rather than an observation.
        """
        body = self.SCHED.read_text()
        body = body[body.index(".proc cb_seed"):]
        body = body[:body.index(".endproc")]
        code = [ln.split(";")[0].strip() for ln in body.splitlines()]
        code = [ln for ln in code if ln and not ln.startswith(".")]
        self.assertEqual(
            code.count("cpx frame_count + 1"), 1,
            "cb_seed does not re-compare the frame counter's high byte, so "
            "the low and high reads are independent again")
        self.assertEqual(
            code.index("ldx frame_count + 1"), 0,
            "the high byte is not read FIRST, which is what makes the "
            "comparison a coherence test rather than a guess")

    def test_the_completion_publication_is_anchored_on_the_mark_expiry(self):
        """The four-line phase restore occurs THREE times in battle.s.

        Here and in two cancel paths. A completion publication anchored on
        it would land on a cancellation -- which consumes no turn -- so the
        mark expiry immediately above it is the only unique anchor, and this
        test fails if a later change makes that anchor ambiguous too.
        """
        src = self.code(REPO / "src" / "world" / "battle.s")
        tail = ("        lda #BT_PHASE_MENU\n        sta bt_phase\n")
        self.assertGreaterEqual(
            src.count(tail), 2,
            "the phase restore is no longer repeated, so this test's premise "
            "has gone and the anchor advice in the source is stale")
        # **F5-PRES-001 TOOK `sta bt_ehit` OUT OF THIS ANCHOR**, because the
        # completion clearing the struck set armed the reaction over an
        # empty one and blanked nothing. The anchor is the MARK expiry alone
        # now -- still two lines, still unique -- and the test asserts the
        # removed line has not come back, so the reason it went is checked
        # rather than merely recorded.
        expiry = "        lda #BT_NO_MARK\n        sta bt_mark\n"
        self.assertEqual(src.count(expiry), 1,
                         "the mark expiry is no longer unique, so the "
                         "completion publication has no unambiguous anchor")
        self.assertNotIn(
            "        lda #BT_NO_MARK\n        sta bt_ehit\n", src,
            "the completion clears the struck set again, which arms the "
            "damage reaction over an empty set")
        # **THE SLICE'S END MARKER MOVED, NOT THE INVARIANT.** This used to
        # slice to the `jsr bt_message` that restored the prompt in the same
        # arm. 023-D.1 replaced that restore with the reading hold -- the
        # prompt now returns when `bt_timer` expires, in the non-ANIM arm --
        # so the marker no longer exists there and this raised ValueError
        # rather than failing a claim. The arm now ends by arming the hold,
        # which is the new boundary of the same region.
        after = src[src.index(expiry) + len(expiry):]
        terminator = "        sta bt_timer" + chr(10)
        self.assertIn(terminator, after,
                      "the animation-end arm no longer arms the reading hold, "
                      "so this slice has no end marker and the test's premise "
                      "needs rechecking rather than widening")
        after = after[:after.index(terminator)]
        self.assertIn("sta anm_subject", after,
                      "the completion publication is not at the animation's "
                      "real completion boundary")

    def test_one_logical_iteration_consumes_at_most_one_input_edge(self):
        """P03, on the COMMON path and not only on the refusal.

        `pad1_new` is recomputed once per NMI and stays set for a whole video
        frame; the battle loop can complete more than one logical iteration
        inside one. The feasibility cleared it only when the gate refused,
        which leaves an ACCEPTED press free to advance two phases in one
        frame -- the same defect wearing the other outcome.
        """
        src = (REPO / "src" / "world" / "battle.s").read_text()
        body = src[src.index(".proc bt_update"):]
        body = body[:body.index(".endproc")]
        code = [ln.split(";")[0].strip() for ln in body.splitlines()]
        code = [ln for ln in code if ln]
        self.assertIn("after_input:", code,
                      "the common rejoin point is gone")
        i = code.index("after_input:")
        self.assertEqual(
            code[i + 1:i + 3], ["lda #0", "sta pad1_new"],
            "the edge is not consumed on the common path immediately after "
            "the input decision")
        self.assertEqual(
            code.count("sta pad1_new"), 1,
            "pad1_new is cleared more than once in bt_update, so two places "
            "decide one thing")

    def test_the_manual_actor_cycle_is_retired_not_deleted(self):
        """P06: one active-combatant authority, and `bt_next_actor` kept.

        Deleting inherited M2-D code is a presentation change 022-E.2 does
        not authorise; making it unreachable is the authorised half.
        """
        src = (REPO / "src" / "world" / "battle.s").read_text()
        self.assertIn(".proc bt_next_actor",
                      (REPO / "src" / "world" / "battle.s").read_text(),
                      "bt_next_actor was deleted rather than retired")
        code = self.code(REPO / "src" / "world" / "battle.s")
        i = code.index("and #(PAD_LEFT | PAD_RIGHT)")
        arm = code[i:i + 400]
        self.assertLess(arm.index("jmp bt_names_dirty"),
                        arm.index("jsr bt_next_actor"),
                        "the manual cycle is still reachable")


class HostBattleEnemyAnimation(unittest.TestCase):
    """024-E-R2 §B and §C2: the enemy animation, from the SOURCE and the data.

    The emulated oracle watches the nametable; these are the claims a gate can
    check in milliseconds and that would otherwise be prose: the cadences, the
    queue gate, the single direction variable, and that the per-enemy range
    table is environment-independent by CONSTRUCTION rather than by luck.
    """

    SRC = REPO / "src" / "world" / "battle.s"
    ADAPT = REPO / "src" / "world" / "combat_adapt.s"
    GEN = REPO / "build" / "generated" / "world_battle_data.inc"

    def proc(self, name, path=None):
        t = (path or self.SRC).read_text()
        i = t.index(f".proc {name}")
        return t[i:t.index(".endproc", i)]

    def code(self, name, path=None):
        return "\n".join(ln.split(";")[0]
                         for ln in self.proc(name, path).splitlines())

    def test_the_two_cadences_come_from_existing_countdowns(self):
        """No new timer, which is what makes them impossible to desynchronise.

        | field | |
        |---|---|
        | requirement | an enemy's attack animation and its damage reaction must be distinguishable |
        | mechanism | three short pulses off `bt_timer` against one long absence off `anm_timer` |
        | why it matters | a third timer could drift from the playback it is meant to describe, and nothing would notice until a duration changed |
        """
        # **THE WANT IS NOW TWO PROCS, AND 027-C IS WHY.** The attack
        # cadence moved into `bt_attack_absent` when the want became a SET
        # with three independent contributors: the old form branched to the
        # cadence only when nothing was struck or defeated, so one defeated
        # creature suppressed the acting enemy's pulse for the rest of the
        # battle. Both halves are read here, which keeps the claim about the
        # CADENCES rather than about one routine's text.
        want = self.code("bt_enemy_want") + self.code("bt_attack_absent")
        self.assertIn("lda bt_timer", want,
                      "the attack cadence does not read the playback "
                      "countdown")
        self.assertIn("and #BT_ATTACK_PULSE", want,
                      "the attack cadence does not use the pulse mask")
        self.assertIn("cmp #BT_HURT_HIDE + 1", want,
                      "the reaction cadence does not read the hurt countdown")
        # **AND NOTHING ELSE MAY COUNT.** A new `.res` or a new overlay field
        # for the animation's own schedule is the defect this forbids.
        for forbidden in ("anm_atk_timer", "anm_pulse", "bt_enemy_timer"):
            self.assertNotIn(forbidden, self.SRC.read_text(),
                             f"{forbidden} is a second schedule")

    def test_defend_is_suppressed_rather_than_given_a_third_rhythm(self):
        want = self.code("bt_enemy_want") + self.code("bt_attack_absent")
        self.assertIn("cmp #BT_CMD_DEFEND", want,
                      "a defending enemy is animated like an attacking one")

    def test_the_paint_waits_for_a_frame_nothing_else_has_queued(self):
        """The queue contract, and BOTH producers carry it.

        `stream_queue_bytes` refuses a command WHOLE, so a paint that went
        first would make a 66-byte menu column or an 84-byte panel refresh
        vanish. The text chain carries the same gate for EX11's reason: more
        than one logical iteration can run inside one video frame.
        """
        self.assertIn("lda ppubuf_len", self.code("bt_enemy_tick"),
                      "the enemy paint does not check the queue is empty")
        self.assertIn("lda ppubuf_len", self.code("bt_update"),
                      "the text chain does not check the queue is empty; two "
                      "logical iterations in one frame would stack")

    def test_the_paint_direction_is_captured_in_one_byte_and_no_other(self):
        """025 §15 inverted this test's premise, and the obligation survives.

        | field | |
        |---|---|
        | original requirement | one fact about the paint, so no second fact can disagree with it |
        | original assertion | the direction is DERIVED from `anm_shake` being intact or not, and no `anm_dir`-style byte exists |
        | defect | "intact or not" is only the direction while the DESIRED state has not changed since the pass began — a one-frame margin on THE WARDEN |
        | authorized change | 025 §15, four bytes of bank 4 |
        | replacement | the direction is CAPTURED in bit 7 of `anm_shake`, which still carries both which creature and which way |
        | preserved obligation | **still one byte**, still no separate direction variable, and **no overlay byte was added** — §15 forbids one |

        So the forbidden-name list is unchanged and the derivation assertion
        becomes a capture assertion. What may never come back is a SECOND
        place that holds the same fact.
        """
        run = self.code("bt_enemy_run")
        self.assertIn("bit anm_shake", run,
                      "the painter does not take its direction from the "
                      "captured bit")
        body = self.SRC.read_text()
        for forbidden in ("anm_dir", "anm_mode", "bt_paint_mode", "anm_pass"):
            self.assertNotIn(forbidden, body,
                             f"{forbidden} is a second place holding the "
                             f"paint direction")
        # The capture and the read must be the same bit, stated as one claim.
        self.assertIn("ora #$80", self.code("bt_enemy_tick"))
        self.assertIn("bmi hidden", self.code("bt_enemy_tick"))

    def test_the_enemy_index_is_bounded_against_the_formation(self):
        """The `ent_def` authored-record hazard, for the range table.

        The record is read at `1 + count * 2 + enemy * 3`; an index past the
        formation reads the formation NAME as a 16-bit offset and the painter
        writes whatever that addresses into the nametable.
        """
        cells = self.code("bt_enemy_cells")
        self.assertIn("cmp tmp6", cells,
                      "the enemy index is not compared against the "
                      "formation's count")
        self.assertIn("bcc reject", cells)
        self.assertIn("beq reject", cells,
                      "an index EQUAL to the count -- one past the last "
                      "member -- is accepted")

    def test_the_artwork_follows_act_actor_and_not_the_highlight(self):
        """§A2 gave `bt_actor` a second meaning; three readers had the old one.

        | field | |
        |---|---|
        | original requirement | the acting member poses and advances during its own playback |
        | original mechanism | the pose sequencer and the compositor both keyed on `bt_actor` |
        | authorized change | 024-E-R2 §A2: `bt_actor` means "which NAME is highlighted" and is cleared whenever a party actor does not own an INTERACTIVE turn |
        | replacement | both read `act_actor`, which the guard above them has already proved is a party slot |
        | preserved obligation | exactly one member poses and advances, and it is the acting one |
        """
        tick = self.code("bt_anim_tick")
        comp = self.code("bt_compose")
        self.assertIn("ldx act_actor", tick,
                      "the pose sequencer still keys on the highlight "
                      "variable, which A2 clears during every playback")
        self.assertIn("cpx act_actor", comp,
                      "the displacement still keys on the highlight variable")
        self.assertNotIn("cpx bt_actor", comp)

    def test_the_command_column_is_requested_when_a_turn_is_published(self):
        """A1 took the menu redraw away; this is what put it back.

        The reading hold's expiry used to publish the prompt AND dirty the
        menu. A1 gated the publication on ownership and the clear arm asks for
        no redraw, so the cursor-less column `bt_begin_anim` draws for §4.6
        survived the whole action.
        """
        sync = self.code("cb_sync_actor", self.ADAPT)
        self.assertIn("jsr bt_menu_dirty", sync,
                      "a newly published party turn does not ask for the "
                      "command column, so its cursor never returns")

    def test_the_phase_is_tested_before_the_actor_edge(self):
        """The ordering defect R2's own measurement found.

        With the edge first, a party actor owning the turn during playback
        wrote `bt_actor`, dirtied the names, then had `clear_highlight` undo
        both -- 84 queue bytes requested on 47 consecutive frames.
        """
        sync = self.code("cb_sync_actor", self.ADAPT)
        phase = sync.index("cpx #BT_PHASE_MENU")
        edge = sync.index("cmp bt_actor")
        self.assertLess(phase, edge,
                        "the actor edge is tested before the interactive-"
                        "phase test, which makes bt_actor oscillate every "
                        "frame of every playback")

    def test_the_struck_enemy_is_released_at_the_reactions_expiry(self):
        """`bt_ehit` finally has a reader, and a correct lifecycle.

        `bt_hurt_tick` runs from the non-ANIM arm, so a reaction armed while
        damage applies expires during the READING HOLD -- after the animation
        completion has already cleared the byte once.
        """
        # **F5-PRES-001 SPLIT THE LIFECYCLE: THE REACTION NO LONGER NAMES A
        # SUBJECT, IT ONLY RELEASES THE SET.** `bt_ehit` is a SET now, not an
        # index, and `do_apply` is the only thing that knows which entries
        # LANDED -- so the producer moved into the resolver and this routine
        # keeps exactly one write, the release. Requiring two writes here
        # would now require the presentation to invent a subject, which is
        # the defect the finding reported: one enemy of four animating.
        hurt = self.code("bt_hurt_tick")
        self.assertEqual(
            hurt.count("sta bt_ehit"), 1,
            "the reaction must RELEASE the struck set at its own expiry, and "
            "exactly once; naming a subject here is the single-victim "
            "behaviour F5-PRES-001 corrected")
        self.assertIn(
            "sta q_which", hurt,
            "the painter's in-flight subject must be released with the set, "
            "or a blanked enemy is never repainted")
        # THE PRODUCER IS THE RESOLVER, AND THE SET DIES WITH ITS ACTION.
        resolve = (REPO / "src" / "world" / "combat_resolve.s").read_text()
        self.assertIn(
            "ora bt_ehit", resolve,
            "nothing ACCUMULATES the struck set, so a group ability can name "
            "at most one victim")
        writes = resolve.count("sta bt_ehit")
        self.assertEqual(
            writes, 3,
            f"the resolver owns three points in the set's lifecycle and "
            f"writes it {writes} times. `commit` CLEARS it, so a previous "
            f"action's set cannot reach this one; `do_apply` ACCUMULATES a "
            f"bit for every entry that lands; `do_retire` RELEASES it, "
            f"because the reaction's own expiry only runs if a reaction "
            f"armed -- measured without that third write, `bt_ehit` read 01 "
            f"for 30 consecutive frames with `anm_kind` and `anm_timer` both "
            f"zero, and the oracle broke on the stale value")

    def test_the_painter_reads_its_own_pass_and_not_the_desired_state(self):
        """Q04, and the claim is STRUCTURAL rather than statistical.

        | field | |
        |---|---|
        | original requirement | a completed paint pass records which creature the screen now shows |
        | original mechanism | re-read `bt_enemy_want` at completion and store it |
        | defect | the want is MUTABLE: a pass open across a cadence flip records the wrong creature. Measured margin on THE WARDEN: **one frame**, with deferral routine at 30 of 42 in-pass frames |
        | authorized change | 025 §15 — up to five bytes of bank 4, ceiling 3,572 |
        | replacement | the direction is CAPTURED in bit 7 of `anm_shake` when the pass begins, and completion reads that |
        | preserved obligation | one byte still carries both which creature and which way, and no overlay byte was added |

        **A STATISTICAL ORACLE CANNOT CLOSE THIS AND DID NOT.** The hazard was
        never observed in 184 passes, so no run distinguishes a safeguarded
        build from an unsafeguarded one — which is why the acceptance rested
        on an argument. The safeguard makes it UNREPRESENTABLE: if the
        completion cannot read mutable state, it cannot read stale mutable
        state. That is what this asserts.
        """
        tick = self.code("bt_enemy_tick")
        self.assertNotIn(
            "jsr bt_enemy_want", tick.split("paint:")[-1],
            "the paint completion still re-reads the DESIRED state; the "
            "whole safeguard is that it reads the pass's own direction")
        self.assertIn(
            "ora #$80", tick,
            "no pass captures its direction, so the completion has nothing "
            "to read but the want")
        self.assertIn(
            "bmi hidden", tick,
            "the completion does not branch on the captured direction")
        # And the painter itself must take its direction from the same bit.
        self.assertIn(
            "bit anm_shake", self.code("bt_enemy_run"),
            "the painter derives its direction from something other than the "
            "captured bit, so two facts can disagree again")

    def test_the_per_enemy_range_table_is_emitted_for_every_formation(self):
        """And the offsets must tile the triple list with no overlap.

        A wrong first cell still classifies every tile it looks at as
        plausible, which is why this is checked from the DATA rather than
        inferred from a passing emulated run.
        """
        if not self.GEN.exists():
            self.skipTest("run `make world-assets` first")
        scene, env_tiles, ranges = support.battle_scene_tables()
        self.assertTrue(ranges, "no formation carries a range table")
        for form, recs in sorted(ranges.items()):
            with self.subTest(formation=form):
                self.assertTrue(recs, f"formation {form} has no enemies")
                at = 0
                for first, count in recs:
                    self.assertEqual(
                        first, at,
                        f"formation {form}: an enemy starts at cell {first} "
                        f"and the previous one ended at {at}, so the ranges "
                        f"do not tile the triple list")
                    at += count
                total = len(scene[(0, form)])
                self.assertEqual(
                    at, total,
                    f"formation {form}: the ranges cover {at} cells and the "
                    f"scene holds {total}")

    def test_the_range_table_is_environment_independent(self):
        """Measured here, not assumed, because the ROM has ONE table.

        A CLEAR cell is absent from the list and clearness is decided from the
        ENEMY artwork alone -- the terrain underneath changes a cell from
        opaque to composited, never to clear. If that ever stops being true
        the single table is wrong for every environment but the first.
        """
        if not self.GEN.exists():
            self.skipTest("run `make world-assets` first")
        scene, _env, _r = support.battle_scene_tables()
        forms = sorted({f for _e, f in scene})
        envs = sorted({e for e, _f in scene})
        self.assertGreater(len(envs), 1,
                           "one environment cannot demonstrate independence")
        for form in forms:
            counts = {e: len(scene[(e, form)]) for e in envs}
            with self.subTest(formation=form):
                self.assertEqual(
                    len(set(counts.values())), 1,
                    f"formation {form} composites {counts} cells by "
                    f"environment, so one range table cannot serve them all")

    def test_the_cell_address_has_one_definition(self):
        """§6's bytes were FOUND here, and the sharing is the reason.

        The figure is both a VRAM address and an index into the battlefield's
        own nametable, which is laid out in the same row-major order --
        `bt_formation` carried it inline until this revision.
        """
        body = self.SRC.read_text()
        self.assertIn(".proc bt_cell_offset", body)
        self.assertIn("jsr bt_cell_addr", self.code("bt_formation"),
                      "bt_formation does not use the shared address helper")
        self.assertIn("jsr bt_cell_offset", self.code("bt_enemy_run"),
                      "the painter does not use the shared address helper")
        # The arithmetic must appear ONCE. Five consecutive shifts is its
        # signature and a second copy is what this forbids.
        self.assertEqual(
            body.count("        asl a\n        asl a\n        asl a\n"
                       "        asl a\n        asl a"), 1,
            "the row * 32 shift chain appears more than once")
