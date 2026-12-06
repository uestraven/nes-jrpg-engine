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
import importlib.util
import json
import pathlib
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
        self.assertRejects("the map format supports at most",
                           width=LIMITS["max_map_width_metatiles"] + 1,
                           rows=["." * (LIMITS["max_map_width_metatiles"] + 1)
                                 for _ in range(15)])

    def test_a_map_over_the_byte_budget_is_rejected(self):
        """A map must fit one PRG bank in M1-A. 200x200 is inside the
        dimension limits but far over the byte budget."""
        self.assertRejects("over the",
                           width=200, height=200,
                           rows=["." * 200 for _ in range(200)])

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
            emitted.append(gw.emit_maps_inc(maps))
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
        chr_start = 16 + CFG["prg_rom_bytes"]
        ts, tiles = tileset_and_tiles()
        expected = gw.build_chr(ts, tiles, CFG["chr_rom_bytes"])
        self.assertEqual(self.rom[chr_start:chr_start + 4096],
                         expected[:4096])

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
        self.assertEqual(LIMITS["map_format_version"], 1)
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
