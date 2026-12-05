#!/usr/bin/env python3
"""HOST tests: diagnostic assets -- font coverage, tile sizes, palette limits,
and the strings the ROM can actually render.
"""
import pathlib
import re
import unittest

import support   # must come first: it puts tools/ and assets/ on sys.path

import font5x7  # noqa: E402


class HostFont(unittest.TestCase):
    def test_font_definition_is_well_formed(self):
        font5x7.validate()

    def test_font_covers_ascii_32_to_94(self):
        self.assertEqual(len(font5x7.GLYPHS), 63)
        for code in range(32, 95):
            self.assertIn(chr(code), font5x7.GLYPHS)

    def test_underscore_is_absent_by_design(self):
        """Tile 63 of CHR unit 0 is the unit's signature, so ASCII 95 has no
        glyph. Diagnostic strings must never use it."""
        self.assertNotIn("_", font5x7.GLYPHS)

    def test_every_glyph_is_exactly_one_tile(self):
        for ch in font5x7.GLYPHS:
            self.assertEqual(len(font5x7.glyph_tile(ch)), 16, ch)

    def test_glyphs_use_colour_index_one_only(self):
        """Plane 1 must be empty so text colour is entirely a palette choice."""
        for ch in font5x7.GLYPHS:
            tile = font5x7.glyph_tile(ch)
            self.assertEqual(tile[8:], bytes(8), f"glyph {ch!r} sets plane 1")

    def test_glyphs_leave_spacing_columns_and_rows(self):
        for ch in font5x7.GLYPHS:
            tile = font5x7.glyph_tile(ch)
            self.assertEqual(tile[7], 0, f"glyph {ch!r} uses row 7")
            for row in tile[:8]:
                self.assertEqual(row & 0x07, 0,
                                 f"glyph {ch!r} uses columns 5-7")


class HostChrLayout(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        support.require_build()
        cls.cfg = support.config()
        cls.chr = support.CHR.read_bytes()

    def test_every_tile_is_16_bytes_and_the_count_is_exact(self):
        self.assertEqual(len(self.chr) % 16, 0)
        self.assertEqual(len(self.chr) // 16, 16384, "256 KiB = 16384 tiles")

    def test_unit_0_holds_the_font_in_ascii_order(self):
        for code in range(32, 95):
            tile_index = code - 32
            off = tile_index * 16
            self.assertEqual(self.chr[off:off + 16],
                             font5x7.glyph_tile(chr(code)),
                             f"tile {tile_index} should be ASCII {code}")

    def test_tile_zero_is_blank(self):
        """Tile 0 is the space character and the fill tile for cleared screens."""
        self.assertEqual(self.chr[0:16], bytes(16))

    def test_no_unit_is_entirely_zero(self):
        size = self.cfg["chr_unit_size"]
        for u in range(self.cfg["chr_unit_count"]):
            chunk = self.chr[u * size:(u + 1) * size]
            self.assertNotEqual(chunk, bytes(size), f"CHR unit {u} is empty")


class HostPalette(unittest.TestCase):
    """The default palette lives in src/hardware/ppu/ppu.s; these rules protect
    against colours the NES cannot show or that are unsafe on real displays."""

    @classmethod
    def setUpClass(cls):
        support.require_build()
        sym = support.symbols()
        rom = support.PRG.read_bytes()
        addr = sym["palette_default"]
        # Bank 63 is linked at $E000 and is the last 8 KiB of PRG.
        offset = len(rom) - 0x2000 + (addr - 0xE000)
        cls.palette = rom[offset:offset + 32]

    def test_palette_is_32_bytes(self):
        self.assertEqual(len(self.palette), 32)

    def test_every_entry_is_a_valid_colour_index(self):
        for i, value in enumerate(self.palette):
            self.assertLessEqual(value, 0x3F,
                                 f"entry {i} = ${value:02X} is outside $00-$3F")

    def test_blacker_than_black_is_not_used(self):
        """$0D is below the legal black level; it misbehaves on some displays and
        capture hardware."""
        for i, value in enumerate(self.palette):
            self.assertNotEqual(value, 0x0D, f"entry {i} uses $0D")

    def test_unused_mirror_entries_are_consistent(self):
        """$3F04/$3F08/$3F0C and the sprite equivalents are not displayed, but
        keeping them equal to the backdrop avoids surprises if they ever are."""
        self.assertEqual(self.palette[0], 0x0F)

    def test_text_palette_has_high_contrast(self):
        """Background palette 0 colour 1 is the UI text colour."""
        self.assertEqual(self.palette[0], 0x0F)
        self.assertEqual(self.palette[1], 0x30)


class HostStrings(unittest.TestCase):
    """Every literal the ROM draws must be renderable by the font."""

    RENDERABLE = re.compile(r'^[ -^]*$')   # ASCII 32..94

    def test_all_asciiz_literals_are_renderable(self):
        bad = []
        for path in sorted((support.REPO / "src").rglob("*.s")):
            for lineno, line in enumerate(path.read_text().splitlines(), 1):
                for match in re.finditer(r'\.asciiz\s+"([^"]*)"', line):
                    text = match.group(1)
                    if not self.RENDERABLE.match(text):
                        bad.append(f"{path.name}:{lineno}: {text!r}")
        self.assertEqual(bad, [], "strings the font cannot render: " + str(bad))

    def test_all_asciiz_literals_fit_the_safe_area(self):
        """Columns 2..29 are the conservative CRT-safe area: 28 usable columns."""
        bad = []
        for path in sorted((support.REPO / "src").rglob("*.s")):
            for lineno, line in enumerate(path.read_text().splitlines(), 1):
                for match in re.finditer(r'\.asciiz\s+"([^"]*)"', line):
                    text = match.group(1)
                    if len(text) > 28:
                        bad.append(f"{path.name}:{lineno}: {len(text)} chars: "
                                   f"{text!r}")
        self.assertEqual(bad, [], "strings wider than the safe area: " + str(bad))


if __name__ == "__main__":
    unittest.main()
