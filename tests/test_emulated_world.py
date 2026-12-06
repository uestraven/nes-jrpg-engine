#!/usr/bin/env python3
"""EMULATED tests: the production world engine under this project's own
verification emulator.

These are deliberately NOT the same evidence as the Mesen qualification in
tools/container/harness/qualify_world.lua. That runs the ROM under an
independent, widely used emulator; this runs it under a model written for this
project, which is weaker in what it models but can step one instruction at a
time and count cycles. Two emulators agreeing is worth more than either alone,
and only this one can measure the cost of a change.

What is proved here:

  * the PPU attribute table the engine actually produces holds a separate
    palette for each 16x16 metatile, verified against the compiled map;
  * one metatile of a different palette inside an otherwise uniform block
    renders with its own palette -- the case M1-A could not express at all;
  * the forced-blank scene load still fits comfortably inside the window the
    engine gives it, measured in CPU cycles rather than asserted.

See docs/milestones/M1A_ERRATUM.md for why these tests exist.
"""
import unittest

import support
from support import BUTTON_RIGHT

MAP_PALETTE_DEMO = 3
VIEW_W, VIEW_H = 16, 15


def compiled_map_palettes(session, map_id):
    """Read a compiled map and its tileset out of PRG and return a
    {(col,row): palette} grid, through the same mapped windows the engine uses.
    """
    table = session.addr("world_map_table") + map_id * 2
    header = session.prg(table) | (session.prg(table + 1) << 8)
    width = session.prg(header + 4)
    height = session.prg(header + 5)
    rows_ptr = session.prg(header + 12) | (session.prg(header + 13) << 8)
    flags = session.addr("mt_flags")

    grid = {}
    for row in range(height):
        entry = rows_ptr + row * 2
        row_addr = session.prg(entry) | (session.prg(entry + 1) << 8)
        for col in range(width):
            index = session.prg(row_addr + col)
            grid[(col, row)] = session.prg(flags + index) & 0x03
    return grid, width, height


class EmulatedWorldAttributePalettes(unittest.TestCase):
    """The attribute table in PPU memory, byte by byte and field by field."""

    @classmethod
    def setUpClass(cls):
        support.require_world_build()
        cls.session = support.WorldSession()
        # The selector starts on map 0; the palette test pattern is map 3.
        for _ in range(MAP_PALETTE_DEMO):
            cls.session.press(BUTTON_RIGHT)
        cls.session.frames(4)
        if cls.session.u8("demo_map") != MAP_PALETTE_DEMO:
            raise unittest.SkipTest(
                f"the selector is on map {cls.session.u8('demo_map')}, not the "
                f"palette test pattern")

    def expected_bytes(self):
        """The 64 attribute bytes the compiled map implies, and a per-byte mask
        of which fields are meaningful.

        The viewport is 15 metatile rows and a byte spans two, so the last
        attribute row has no bottom metatiles: those fields cover nametable
        tile rows 30-31, which the PPU never displays.
        """
        grid, _, _ = compiled_map_palettes(self.session, MAP_PALETTE_DEMO)
        vx, vy = self.session.u8("view_mt_x"), self.session.u8("view_mt_y")
        want, mask = [0] * 64, [0] * 64
        for row in range(VIEW_H):
            for col in range(VIEW_W):
                quadrant = ((row & 1) << 1) | (col & 1)
                index = (row // 2) * 8 + (col // 2)
                pal = grid[(vx + col, vy + row)]
                want[index] |= pal << (quadrant * 2)
                mask[index] |= 0x03 << (quadrant * 2)
        return want, mask

    def test_every_attribute_field_matches_its_own_metatile(self):
        """All four fields of all 64 bytes -- 256 palette selections, against
        the compiled resource. M1-A checked only the top-left metatile of each
        block, so three quarters of the attribute table went unverified."""
        want, mask = self.expected_bytes()
        bad = []
        for i in range(64):
            got = self.session.attr_byte(i) & mask[i]
            if got != want[i]:
                bad.append(f"byte {i} at $23{0xC0 + i:02X}: PPU has "
                           f"${got:02X}, the map wants ${want[i]:02X}")
        self.assertEqual(bad, [], "\n".join(bad[:8]))

    def test_the_rendered_table_really_does_mix_palettes(self):
        """Guards the test above: it would also pass on a uniform map, which is
        exactly how M1-A's equivalent passed while the capability was absent."""
        want, mask = self.expected_bytes()
        mixed = 0
        for i in range(64):
            fields = {(want[i] >> (q * 2)) & 0x03
                      for q in range(4) if mask[i] >> (q * 2) & 0x03}
            if len(fields) > 1:
                mixed += 1
        self.assertGreaterEqual(
            mixed, 16,
            f"only {mixed} of 64 attribute bytes mix palettes; this map is "
            f"supposed to be the adversarial case")

    def test_the_canonical_E4_byte_is_in_ppu_memory(self):
        """Pattern rows 2-3 alternate palettes 0,1,2,3 in reading order, which
        is the example the NESdev page gives. Attribute row 1 is bytes 8-15."""
        got = [self.session.attr_byte(i) for i in range(8, 16)]
        self.assertEqual(got, [0xE4] * 8,
                         "every byte of attribute row 1 should read $E4")

    def test_no_attribute_byte_is_one_palette_replicated(self):
        """A renderer that still built the byte from one metatile could only
        ever produce $00, $55, $AA or $FF. Pattern rows 2-3 prove it does not."""
        for i in range(8, 16):
            self.assertNotIn(self.session.attr_byte(i),
                             (0x00, 0x55, 0xAA, 0xFF),
                             f"attribute byte {i} is a replicated palette")


class EmulatedWorldSceneLoadCost(unittest.TestCase):
    """The attribute correction moved work from once per 2x2 block to once per
    metatile -- four times as many merges. That is paid in forced blank, so the
    question is whether the window still fits. Measured, not assumed."""

    # One NTSC frame is 29,780.5 CPU cycles. A scene load has always spanned
    # more than one frame of forced blank; the bound here is deliberately loose
    # because the figure that matters is the one the test prints, and a tight
    # bound would turn an unrelated change into a mysterious failure.
    FRAME_CYCLES = 29781
    MAX_FRAMES = 8

    def test_a_scene_load_fits_the_forced_blank_window(self):
        support.require_world_build()
        session = support.WorldSession()
        session.nes.set_buttons(0, BUTTON_RIGHT)
        cycles, instructions = session.measure_forced_blank()
        session.nes.set_buttons(0, 0)

        frames = cycles / self.FRAME_CYCLES
        print(f"\n    scene load forced blank: {cycles:,} CPU cycles "
              f"({frames:.2f} NTSC frames), {instructions:,} instructions")
        self.assertLess(frames, self.MAX_FRAMES,
                        f"a scene load took {frames:.2f} frames of forced "
                        f"blank, over the {self.MAX_FRAMES}-frame bound")
        self.assertGreater(cycles, 10000,
                           "a scene load that short did not render a scene")

    def test_the_scene_load_leaves_no_missed_frame(self):
        """The forced-blank window is not a missed deadline -- the frame
        scheduler knows rendering is off. If this counter moves, the renderer
        has overrun something it should not have."""
        support.require_world_build()
        session = support.WorldSession()
        self.assertEqual(session.u16("missed_count"), 0)
        for _ in range(3):
            session.press(BUTTON_RIGHT)
        session.frames(30)
        self.assertEqual(session.u16("missed_count"), 0,
                         "scene loads must not miss a frame deadline")
        self.assertEqual(session.u16("demo_errors"), 0,
                         "no engine operation may be rejected")


if __name__ == "__main__":
    unittest.main()
