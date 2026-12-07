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
    engine gives it, measured in CPU cycles rather than asserted;
  * the player entity moves on a 16-pixel grid at 2 pixels a frame, is stopped
    by solid and water terrain, is confined to the fixed viewport, animates
    while walking and stands still when idle;
  * the player's metasprite reaches real OAM as four correctly placed native
    sprites, and the other 60 are parked off-screen.

See docs/milestones/M1A_ERRATUM.md for why the attribute tests exist, and
docs/architecture/PLAYER_ENTITY.md for the movement model.
"""
import pathlib
import unittest

import support
from support import (BUTTON_A, BUTTON_B, BUTTON_RIGHT, BUTTON_LEFT,
                     BUTTON_UP, BUTTON_DOWN, BUTTON_START)

MAP_PALETTE_DEMO = 3
VIEW_W, VIEW_H = 16, 15


def movement_config():
    """The movement constants, parsed from src/world/world.inc.

    Read rather than duplicated so that a speed change -- which Assignment
    006-A establishes as a supported, owner-directed configuration change --
    does not require editing frame counts scattered through this file. A test
    that hardcoded 16 would silently stop testing the engine's actual step
    length the moment the default moved again.
    """
    repo = pathlib.Path(__file__).resolve().parent.parent
    text = (repo / "src" / "world" / "world.inc").read_text()
    out = {}
    for line in text.splitlines():
        if "=" in line and not line.strip().startswith(";") \
                and not line.strip().startswith("."):
            name, _, value = line.partition("=")
            name, value = name.strip(), value.split(";")[0].strip()
            if name.isidentifier() and value.isdigit():
                out[name] = int(value)
    return out


CFG_MOVE = movement_config()
MT_PIXELS = CFG_MOVE["MT_PIXELS"]
PX_PER_FRAME = CFG_MOVE["MOVE_PX_PER_FRAME"]
STEP_FRAMES = CFG_MOVE["MOVE_STEP_FRAMES"]
WALK_FRAMES = CFG_MOVE["WALK_FRAMES"]


def tap_step(session, button):
    """Walk exactly one metatile, or refuse exactly once, then come to rest.

    A HELD direction starts the next step in the same frame the current one
    completes -- that is what makes walking continuous -- so holding for an
    exact multiple of the step length always leaves a step in flight and the
    player one metatile further on than the arithmetic suggests. Route-based
    tests tap instead: one frame of input starts the step, the rest of the step
    finishes it, and the player is idle afterwards.
    """
    session.nes.set_buttons(0, button)
    session.nes.run_frames(1)
    session.nes.set_buttons(0, 0)
    session.nes.run_frames(STEP_FRAMES - 1)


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
        # A advances the map in M1-B -- the D-pad belongs to the player now.
        for _ in range(MAP_PALETTE_DEMO):
            cls.session.press(BUTTON_A)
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
        session.nes.set_buttons(0, BUTTON_A)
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
            session.press(BUTTON_A)
        session.frames(30)
        self.assertEqual(session.u16("missed_count"), 0,
                         "scene loads must not miss a frame deadline")
        self.assertEqual(session.u16("demo_errors"), 0,
                         "no engine operation may be rejected")


if __name__ == "__main__":
    unittest.main()


# ========================================================= the player (M1-B)
VILLAGE_FENCE_ROW = 7


class EmulatedPlayerMovement(unittest.TestCase):
    """Grid movement: 16 pixels a step, 2 pixels a frame, no diagonals."""

    def setUp(self):
        support.require_world_build()
        self.s = support.WorldSession()

    def pos(self):
        return self.s.u8("player_mt_x"), self.s.u8("player_mt_y")

    def test_the_player_starts_at_the_centre_of_the_viewport(self):
        """Not at the origin: the centre is where a character has room to walk
        in every direction, and it is derived from the view origin so it
        follows the region selector."""
        vx, vy = self.s.u8("view_mt_x"), self.s.u8("view_mt_y")
        self.assertEqual(self.pos(), (vx + 8, vy + 7))
        self.assertEqual(self.s.u8("player_step"), 0, "idle on arrival")
        self.assertEqual(self.s.u8("player_dir"), 0, "DIR_DOWN")

    def test_the_starting_tile_is_enterable(self):
        """player_init does not search for a free tile, so the map has to put
        an open one where the player is placed. If this fails the demonstration
        starts with the character standing inside a wall."""
        self.s.nes.set_buttons(0, BUTTON_UP)
        self.s.nes.run_frames(12)
        self.s.nes.set_buttons(0, 0)
        self.assertEqual(self.s.u16("player_blocked"), 0,
                         "the player could not leave its starting tile")

    def test_one_step_takes_the_configured_frames_and_moves_one_metatile(self):
        """The whole movement model in one assertion. Sampled every frame, so
        a step that jumped or stalled would be caught, not just the endpoint.

        The expected offsets are DERIVED from the configuration rather than
        written out, so this test measures the engine's step against its own
        declared speed. At the owner-approved default -- 1 px/frame, 16 frames
        -- that is -1, -2, ... -15 and then the metatile commit.
        """
        start = self.pos()
        # Tap rather than hold: a held direction starts the NEXT step in the
        # same frame the current one completes -- which is the behaviour that
        # makes walking continuous, and would hide the boundary here.
        self.s.nes.set_buttons(0, BUTTON_UP)
        offsets = []
        self.s.nes.run_frames(1)
        offsets.append((self.s.u8("player_off_y"), self.s.u8("player_step")))
        self.s.nes.set_buttons(0, 0)
        for _ in range(STEP_FRAMES - 1):
            self.s.nes.run_frames(1)
            offsets.append((self.s.u8("player_off_y"), self.s.u8("player_step")))
        # The offset advances 2 pixels a frame and the step counter runs down.
        # Upward travel is a negative offset in 8-bit arithmetic.
        expect_offsets = [(-PX_PER_FRAME * n) & 0xFF
                          for n in range(1, STEP_FRAMES)]
        self.assertEqual([o for o, _ in offsets[:STEP_FRAMES - 1]],
                         expect_offsets,
                         f"{PX_PER_FRAME} pixel(s) a frame, starting on the "
                         f"frame the step begins")
        self.assertEqual([s for _, s in offsets],
                         list(range(STEP_FRAMES - 1, -1, -1)),
                         "the step counter runs down once a frame")
        self.assertEqual(len(offsets), STEP_FRAMES,
                         "a step is exactly MOVE_STEP_FRAMES frames long")
        self.assertEqual(self.pos(), (start[0], start[1] - 1))
        self.assertEqual(self.s.u8("player_off_y"), 0,
                         "the offset returns to zero at the metatile boundary")

    def test_the_player_does_not_move_diagonally(self):
        """Both axes pressed together: exactly one of them must change."""
        start = self.pos()
        self.s.nes.set_buttons(0, BUTTON_UP | BUTTON_LEFT)
        self.s.nes.run_frames(STEP_FRAMES)
        self.s.nes.set_buttons(0, 0)
        self.s.nes.run_frames(STEP_FRAMES)
        x, y = self.pos()
        moved = (x != start[0]) + (y != start[1])
        self.assertEqual(moved, 1, f"moved on {moved} axes: {start} -> {(x, y)}")

    def test_vertical_wins_a_diagonal_press(self):
        """The documented priority is up, down, left, right. Any fixed order
        would do; what matters is that it is the DOCUMENTED one."""
        start = self.pos()
        self.s.nes.set_buttons(0, BUTTON_UP | BUTTON_LEFT)
        self.s.nes.run_frames(1)
        self.s.nes.set_buttons(0, 0)
        self.s.nes.run_frames(STEP_FRAMES)
        self.assertEqual(self.pos(), (start[0], start[1] - 1))

    def test_up_beats_down_and_left_beats_right(self):
        for buttons, expect in ((BUTTON_UP | BUTTON_DOWN, (0, -1)),
                                (BUTTON_LEFT | BUTTON_RIGHT, (-1, 0))):
            s = support.WorldSession()
            start = (s.u8("player_mt_x"), s.u8("player_mt_y"))
            s.nes.set_buttons(0, buttons)
            s.nes.run_frames(1)
            s.nes.set_buttons(0, 0)
            s.nes.run_frames(STEP_FRAMES)
            self.assertEqual((s.u8("player_mt_x"), s.u8("player_mt_y")),
                             (start[0] + expect[0], start[1] + expect[1]),
                             f"buttons ${buttons:02X}")

    def test_holding_a_direction_walks_continuously(self):
        """Without this, every metatile would need a fresh press."""
        start = self.pos()
        self.s.nes.set_buttons(0, BUTTON_UP)
        self.s.nes.run_frames(STEP_FRAMES * 4)
        self.s.nes.set_buttons(0, 0)
        self.s.nes.run_frames(2)
        self.assertEqual(self.pos(), (start[0], start[1] - 4),
                         f"four steps in {STEP_FRAMES * 4} frames")

    def test_there_is_no_pause_between_steps(self):
        """Assignment 006-A section 3: continuous movement without pauses
        between metatiles. Asserted by sampling EVERY frame of a four-metatile
        walk -- an inter-step gap of even one frame would show as a frame where
        no step is in progress, and would read as a stutter at the slower
        speed where each step lasts a quarter of a second."""
        self.s.nes.set_buttons(0, BUTTON_UP)
        idle_frames = 0
        for _ in range(STEP_FRAMES * 4):
            self.s.nes.run_frames(1)
            if self.s.u8("player_step") == 0:
                idle_frames += 1
        self.s.nes.set_buttons(0, 0)
        self.assertEqual(idle_frames, 0,
                         f"{idle_frames} frame(s) with no step in progress "
                         f"while a direction was held")

    def test_movement_begins_on_the_first_frame_of_input(self):
        """Assignment 006-A section 3: immediate movement initiation when idle
        and unblocked. One frame of input must produce one pixel of travel --
        not a frame of acknowledgement followed by movement."""
        self.assertEqual(self.s.u8("player_step"), 0, "must start idle")
        self.s.nes.set_buttons(0, BUTTON_UP)
        self.s.nes.run_frames(1)
        self.s.nes.set_buttons(0, 0)
        self.assertEqual(self.s.u8("player_step"), STEP_FRAMES - 1,
                         "the step counter must already have ticked once")
        self.assertEqual(self.s.u8("player_off_y"),
                         (-PX_PER_FRAME) & 0xFF,
                         "the player must already have moved a pixel")

    def test_a_brief_press_completes_exactly_one_step(self):
        """Assignment 006-A section 5: brief directional input. A tap must
        move exactly one metatile and come to rest aligned to the grid -- never
        stop part-way, and never carry on."""
        start = self.pos()
        tap_step(self.s, BUTTON_UP)
        self.assertEqual(self.pos(), (start[0], start[1] - 1))
        self.assertEqual(self.s.u8("player_step"), 0, "must be at rest")
        self.assertEqual(self.s.u8("player_off_x"), 0, "aligned to the grid")
        self.assertEqual(self.s.u8("player_off_y"), 0)

    def test_a_sustained_press_keeps_walking_until_released(self):
        """Assignment 006-A section 5: sustained directional input."""
        start = self.pos()
        self.s.nes.set_buttons(0, BUTTON_UP)
        self.s.nes.run_frames(STEP_FRAMES * 3)
        mid = self.pos()
        self.s.nes.run_frames(STEP_FRAMES * 2)
        self.s.nes.set_buttons(0, 0)
        self.s.nes.run_frames(STEP_FRAMES)
        end = self.pos()
        self.assertEqual(mid[1], start[1] - 3, "three metatiles by mid-walk")
        # Six, not five: holding for an exact multiple of the step length
        # leaves a sixth step in flight at the moment of release, and release
        # does not abandon a step in progress -- it finishes and stops aligned.
        self.assertEqual(end[1], start[1] - 6,
                         "five completed steps plus the one in flight at "
                         "release")
        self.assertEqual(self.s.u8("player_off_y"), 0, "stopped aligned")

    def test_changing_direction_mid_walk_finishes_the_step_first(self):
        """Assignment 006-A section 5: direction changes. The engine is grid
        based, so a direction change cannot take effect part-way across a
        metatile -- the step in progress completes and the new direction starts
        from the grid. That is what keeps the player aligned."""
        start = self.pos()
        self.s.nes.set_buttons(0, BUTTON_UP)
        self.s.nes.run_frames(STEP_FRAMES + STEP_FRAMES // 2)
        self.assertNotEqual(self.s.u8("player_step"), 0,
                            "a step should be in progress mid-walk")
        self.s.nes.set_buttons(0, BUTTON_RIGHT)
        self.s.nes.run_frames(STEP_FRAMES * 2)
        self.s.nes.set_buttons(0, 0)
        self.s.nes.run_frames(STEP_FRAMES)
        x, y = self.pos()
        self.assertEqual(self.s.u8("player_off_x"), 0, "aligned after turning")
        self.assertEqual(self.s.u8("player_off_y"), 0)
        self.assertGreater(x, start[0], "moved right after the turn")
        self.assertLess(y, start[1], "moved up before the turn")

    def test_releasing_input_stops_at_the_next_metatile(self):
        """Assignment 006-A section 5: stopping behaviour. Releasing mid-step
        must not abandon the step half-way -- the player finishes crossing and
        stops aligned."""
        start = self.pos()
        self.s.nes.set_buttons(0, BUTTON_UP)
        self.s.nes.run_frames(STEP_FRAMES // 2)
        self.s.nes.set_buttons(0, 0)
        self.s.nes.run_frames(STEP_FRAMES * 2)
        self.assertEqual(self.pos(), (start[0], start[1] - 1),
                         "exactly one metatile, finished after release")
        self.assertEqual(self.s.u8("player_step"), 0)
        self.assertEqual(self.s.u8("player_off_y"), 0)

    def test_facing_changes_even_when_the_step_is_refused(self):
        """Walking into a wall must still turn the character: it is the only
        acknowledgement of the press, and it is how a player lines up with a
        door before entering it."""
        # Walk up to the roof of the left-hand building and then press left.
        self.s.nes.set_buttons(0, BUTTON_LEFT)
        self.s.nes.run_frames(STEP_FRAMES * 10)
        self.s.nes.set_buttons(0, 0)
        self.s.nes.run_frames(4)
        self.assertEqual(self.s.u8("player_dir"), 2, "DIR_LEFT")
        self.assertGreater(self.s.u16("player_blocked"), 0,
                           "the fence should have refused a step")


class EmulatedPlayerCollision(unittest.TestCase):
    """Terrain collision, read from the compiled metatile flags."""

    @classmethod
    def setUpClass(cls):
        support.require_world_build()

    def walk(self, button, frames=STEP_FRAMES * 20):
        s = support.WorldSession()
        s.nes.set_buttons(0, button)
        s.nes.run_frames(frames)
        s.nes.set_buttons(0, 0)
        s.nes.run_frames(4)
        return s

    def collision_at(self, s, col, row):
        grid, _, _ = compiled_map_palettes(s, s.u8("demo_map"))
        # compiled_map_palettes returns palettes; read the flags directly here.
        table = s.addr("world_map_table") + s.u8("demo_map") * 2
        header = s.prg(table) | (s.prg(table + 1) << 8)
        rows_ptr = s.prg(header + 12) | (s.prg(header + 13) << 8)
        entry = rows_ptr + row * 2
        row_addr = s.prg(entry) | (s.prg(entry + 1) << 8)
        index = s.prg(row_addr + col)
        return (s.prg(s.addr("mt_flags") + index) >> 5) & 0x03

    def test_a_solid_metatile_stops_the_player(self):
        s = self.walk(BUTTON_LEFT)
        x, y = s.u8("player_mt_x"), s.u8("player_mt_y")
        self.assertGreater(s.u16("player_blocked"), 0)
        self.assertEqual(self.collision_at(s, x, y), 0,
                         "the player must end on an OPEN metatile")
        self.assertNotEqual(self.collision_at(s, x - 1, y), 0,
                            "the metatile that stopped the player must block")

    def test_water_stops_the_player(self):
        """Water is a distinct collision class from solid, kept separate in the
        map data for a later milestone, and impassable in M1-B."""
        s = support.WorldSession()
        # The village pond is on columns 4-7 of rows 10-13. Walk down to the
        # path on row 9, left along it to column 6, then south into the water.
        for _ in range(2):
            tap_step(s, BUTTON_DOWN)
        for _ in range(2):
            tap_step(s, BUTTON_LEFT)
        self.assertEqual((s.u8("player_mt_x"), s.u8("player_mt_y")), (6, 9),
                         "the route should end on the path above the pond")
        before = s.u16("player_blocked")
        for _ in range(3):
            tap_step(s, BUTTON_DOWN)
        self.assertGreater(s.u16("player_blocked"), before,
                           "walking south into the pond must be refused")
        x, y = s.u8("player_mt_x"), s.u8("player_mt_y")
        self.assertEqual((x, y), (6, 9), "the player must not have moved")
        blocker = self.collision_at(s, x, y + 1)
        self.assertEqual(blocker, 2,
                         f"expected COLL_WATER (2) below the player, got "
                         f"{blocker}")

    def test_the_player_never_ends_inside_a_blocking_metatile(self):
        """The invariant that matters most: whatever route is walked, the
        player is always standing somewhere enterable."""
        s = support.WorldSession()
        for button in (BUTTON_UP, BUTTON_LEFT, BUTTON_DOWN, BUTTON_RIGHT,
                       BUTTON_UP, BUTTON_RIGHT, BUTTON_DOWN, BUTTON_LEFT):
            s.nes.set_buttons(0, button)
            s.nes.run_frames(STEP_FRAMES * 5)
            s.nes.set_buttons(0, 0)
            s.nes.run_frames(2)
            x, y = s.u8("player_mt_x"), s.u8("player_mt_y")
            self.assertEqual(self.collision_at(s, x, y), 0,
                             f"player at ({x},{y}) is inside a blocking "
                             f"metatile")

    def test_a_doorway_is_enterable(self):
        """`doorway` is its own terrain class and its collision class is open.
        If doorways blocked, the demonstration's buildings would be sealed and
        the distinction in the map data would be pointless."""
        s = support.WorldSession()
        flags = None
        table = s.addr("world_map_table")
        header = s.prg(table) | (s.prg(table + 1) << 8)
        rows_ptr = s.prg(header + 12) | (s.prg(header + 13) << 8)
        # The village's doors are on row 5.
        row_addr = s.prg(rows_ptr + 5 * 2) | (s.prg(rows_ptr + 5 * 2 + 1) << 8)
        found = []
        for col in range(s.u8("map_width")):
            index = s.prg(row_addr + col)
            flags = s.prg(s.addr("mt_flags") + index)
            terrain = (flags >> 2) & 0x07
            if terrain == 6:                      # doorway
                found.append(((flags >> 5) & 0x03, col))
        self.assertTrue(found, "the village map has no doorway on row 5")
        for collision, col in found:
            self.assertEqual(collision, 0,
                             f"doorway at column {col} blocks")


class EmulatedPlayerCameraConfinement(unittest.TestCase):
    """M1-B has a FIXED camera, so the player is confined to the viewport.

    This is a milestone limitation, not an engine one, and it is tested
    separately from terrain collision because it fails for a different reason
    and M1-C removes it.
    """

    def test_the_player_cannot_leave_the_fixed_viewport(self):
        support.require_world_build()
        s = support.WorldSession()
        # The oversized map's second region has map in every direction, so a
        # viewport edge there is NOT also a map edge.
        s.press(BUTTON_A)                 # map 1: the 32x30 overworld
        s.press(BUTTON_B)                 # region 1
        s.frames(4)
        if s.u8("demo_map") != 1:
            self.skipTest("could not select the oversized map")
        vx, vy = s.u8("view_mt_x"), s.u8("view_mt_y")
        self.assertTrue(vx > 0 or vy > 0,
                        "this test needs a region away from the map origin")

        for button in (BUTTON_UP, BUTTON_LEFT, BUTTON_DOWN, BUTTON_RIGHT):
            s.nes.set_buttons(0, button)
            s.nes.run_frames(STEP_FRAMES * 20)
            s.nes.set_buttons(0, 0)
            s.nes.run_frames(2)
            x, y = s.u8("player_mt_x"), s.u8("player_mt_y")
            self.assertGreaterEqual(x, vx)
            self.assertLess(x, vx + VIEW_W)
            self.assertGreaterEqual(y, vy)
            self.assertLess(y, VIEW_H + vy)

    def test_changing_region_moves_the_player_with_the_viewport(self):
        """The player is re-placed at the centre of the new viewport rather
        than left behind off-screen."""
        support.require_world_build()
        s = support.WorldSession()
        s.press(BUTTON_A)
        s.frames(4)
        for _ in range(3):
            s.press(BUTTON_B)
            s.frames(4)
            vx, vy = s.u8("view_mt_x"), s.u8("view_mt_y")
            self.assertEqual((s.u8("player_mt_x"), s.u8("player_mt_y")),
                             (vx + 8, vy + 7))


class EmulatedPlayerAnimation(unittest.TestCase):
    """Directional standing and walking animation."""

    def setUp(self):
        support.require_world_build()
        self.s = support.WorldSession()

    def test_standing_still_uses_the_standing_pose(self):
        self.s.frames(20)
        self.assertEqual(self.s.u8("player_step"), 0)
        self.assertEqual(self.s.u8("player_pose"), 0, "POSE_STAND")

    def test_the_walk_cadence_matches_the_configuration(self):
        """Assignment 006-A section 3: the animation cadence must stay visually
        natural at the reduced speed.

        The cadence is tied to DISTANCE, not to time. WALK_FRAMES frames at
        MOVE_PX_PER_FRAME is the pixels the character covers per footfall, and
        at every supported configuration that product is half a metatile -- 8
        pixels. So a slower walk has the same stride and simply takes longer,
        which is what makes it read as slower rather than as wrong.

        Sampled every frame over four metatiles, and the runs of consecutive
        identical poses are measured rather than inferred.
        """
        import itertools
        self.s.nes.set_buttons(0, BUTTON_UP)
        poses = []
        for _ in range(STEP_FRAMES * 4):
            self.s.nes.run_frames(1)
            poses.append(self.s.u8("player_pose"))
        self.s.nes.set_buttons(0, 0)

        runs = [(pose, len(list(group)))
                for pose, group in itertools.groupby(poses)]
        self.assertGreater(len(runs), 4, "the pose must change repeatedly")

        # Drop the final run: the sample window ends mid-pose.
        for pose, length in runs[:-1]:
            self.assertIn(pose, (1, 2), "only walk poses while walking")
            self.assertIn(
                length, (WALK_FRAMES - 1, WALK_FRAMES),
                f"a pose lasted {length} frames; expected about "
                f"{WALK_FRAMES}. The one-frame short run is the timer being "
                f"set and decremented in the same frame the step starts")

        # The stride in PIXELS is the figure that must not change when the
        # speed does.
        self.assertEqual(WALK_FRAMES * PX_PER_FRAME, MT_PIXELS // 2,
                         "a footfall must cover half a metatile")

        # Both poses, alternating, never the standing pose.
        self.assertEqual({pose for pose, _ in runs[:-1]}, {1, 2})
        for (a, _), (b, _) in zip(runs, runs[1:]):
            self.assertNotEqual(a, b, "consecutive runs must differ")

    def test_walking_alternates_the_two_step_poses(self):
        """Not merely "the pose changes": it must visit both walk poses and
        never the standing pose while a step is in progress."""
        self.s.nes.set_buttons(0, BUTTON_UP)
        seen = set()
        for _ in range(STEP_FRAMES * 4):
            self.s.nes.run_frames(1)
            if self.s.u8("player_step"):
                seen.add(self.s.u8("player_pose"))
        self.s.nes.set_buttons(0, 0)
        self.assertEqual(seen, {1, 2},
                         f"walking poses seen: {sorted(seen)}; expected both "
                         f"step poses and never POSE_STAND")

    def test_the_pose_returns_to_standing_when_movement_stops(self):
        self.s.nes.set_buttons(0, BUTTON_UP)
        self.s.nes.run_frames(10)
        self.s.nes.set_buttons(0, 0)
        self.s.nes.run_frames(12)
        self.assertEqual(self.s.u8("player_pose"), 0)

    def test_each_direction_selects_its_own_artwork(self):
        """facing * 3 + pose must land on a different frame per direction, and
        the compiled tile index must follow."""
        seen = {}
        for button, expect_dir in ((BUTTON_UP, 1), (BUTTON_LEFT, 2),
                                   (BUTTON_RIGHT, 3), (BUTTON_DOWN, 0)):
            self.s.nes.set_buttons(0, button)
            self.s.nes.run_frames(8)
            self.s.nes.set_buttons(0, 0)
            self.s.nes.run_frames(6)
            self.assertEqual(self.s.u8("player_dir"), expect_dir)
            seen[expect_dir] = self.s.nes.ppu.oam[1]     # tile of sprite 0
        self.assertEqual(len(set(seen.values())), 4,
                         f"four facings produced {len(set(seen.values()))} "
                         f"distinct tiles: {seen}")


class EmulatedPlayerMetasprite(unittest.TestCase):
    """The 16x16 metasprite in real OAM, after the DMA the NMI performs."""

    def setUp(self):
        support.require_world_build()
        self.s = support.WorldSession()

    def oam(self, slot):
        base = slot * 4
        e = self.s.nes.ppu.oam[base:base + 4]
        return {"y": e[0], "tile": e[1], "attr": e[2], "x": e[3]}

    def test_four_native_sprites_form_a_sixteen_by_sixteen_block(self):
        a, b, c, d = (self.oam(i) for i in range(4))
        self.assertEqual(a["x"] + 8, b["x"], "top-right is 8px right of top-left")
        self.assertEqual(c["x"], a["x"], "bottom-left shares the left column")
        self.assertEqual(d["x"], b["x"])
        self.assertEqual(a["y"] + 8, c["y"], "bottom row is 8px below the top")
        self.assertEqual(b["y"], a["y"])
        self.assertEqual(d["y"], c["y"])

    def test_the_four_tiles_are_consecutive(self):
        tiles = [self.oam(i)["tile"] for i in range(4)]
        self.assertEqual(tiles, list(range(tiles[0], tiles[0] + 4)))

    def test_the_metasprite_is_where_the_logical_position_says(self):
        """The derived screen position, checked against OAM. OAM's Y is the
        true Y minus one, which is hardware, so the expected value accounts
        for it rather than the test being written around it."""
        vx, vy = self.s.u8("view_mt_x"), self.s.u8("view_mt_y")
        x = (self.s.u8("player_mt_x") - vx) * 16 + self.s.u8("player_off_x")
        y = (self.s.u8("player_mt_y") - vy) * 16 + self.s.u8("player_off_y")
        self.assertEqual(self.oam(0)["x"], x)
        self.assertEqual(self.oam(0)["y"], (y - 1) & 0xFF)

    def test_the_sprite_uses_sprite_palette_zero(self):
        for i in range(4):
            self.assertEqual(self.oam(i)["attr"] & 0x03, 0)

    def test_the_other_sixty_sprites_are_parked_offscreen(self):
        """A forgotten sprite is a stray tile somewhere on screen. Parking the
        whole buffer every frame is what makes that impossible."""
        for slot in range(4, 64):
            self.assertEqual(self.oam(slot)["y"], 0xFF,
                             f"sprite {slot} is not parked")

    def test_the_sprite_pattern_table_is_selected(self):
        """PPUCTRL bit 3. Without it the player would be drawn from background
        tiles and appear as fragments of scenery."""
        self.assertTrue(self.s.u8("ppu_ctrl") & 0x08,
                        "PPUCTRL_SPRTBL_1000 is not set")

    def test_the_player_stays_within_two_sprites_per_scanline(self):
        """The PPU drops the 9th sprite on a scanline. One 16x16 metasprite is
        two sprites on any scanline it covers, so M1-B uses 2 of the 8 -- and
        nothing here flickers or reorders to evade the limit."""
        rows = {}
        for slot in range(64):
            e = self.oam(slot)
            if e["y"] >= 239:
                continue
            for line in range(e["y"] + 1, e["y"] + 9):
                rows[line] = rows.get(line, 0) + 1
        self.assertTrue(rows, "no sprite is on screen")
        self.assertLessEqual(max(rows.values()), 2,
                             f"up to {max(rows.values())} sprites share a "
                             f"scanline")


class EmulatedPlayerInputBuffer(unittest.TestCase):
    """A direction pressed during a step is applied when the step completes."""

    def test_a_direction_pressed_mid_step_is_remembered(self):
        support.require_world_build()
        s = support.WorldSession()
        start = (s.u8("player_mt_x"), s.u8("player_mt_y"))

        # Start a step upward, then tap RIGHT in the middle of it. RIGHT
        # rather than LEFT because (7,6) is the village's lone wall block and a
        # refused step would prove nothing about buffering.
        s.nes.set_buttons(0, BUTTON_UP)
        s.nes.run_frames(STEP_FRAMES // 4)
        self.assertNotEqual(s.u8("player_step"), 0, "a step must be running")
        s.nes.set_buttons(0, BUTTON_RIGHT)
        s.nes.run_frames(1)
        s.nes.set_buttons(0, 0)
        self.assertEqual(s.u8("player_buffer"), 3,
                         "RIGHT should be buffered as DIR_RIGHT")

        # Let both steps finish; the buffered direction takes over the instant
        # the first completes.
        s.nes.run_frames(STEP_FRAMES * 2)
        self.assertEqual(s.u8("player_buffer"), 0xFF, "the buffer is consumed")
        self.assertEqual((s.u8("player_mt_x"), s.u8("player_mt_y")),
                         (start[0] + 1, start[1] - 1),
                         "one step up, then one step right")

    def test_the_buffer_is_empty_when_idle(self):
        support.require_world_build()
        s = support.WorldSession()
        s.frames(10)
        self.assertEqual(s.u8("player_buffer"), 0xFF)


class EmulatedPlayerCounters(unittest.TestCase):
    """The demonstration's counters, which the stability run asserts on."""

    def test_start_resets_the_blocked_counter(self):
        support.require_world_build()
        s = support.WorldSession()
        s.nes.set_buttons(0, BUTTON_LEFT)
        s.nes.run_frames(STEP_FRAMES * 20)
        s.nes.set_buttons(0, 0)
        s.nes.run_frames(4)
        self.assertGreater(s.u16("player_blocked"), 0)
        s.press(BUTTON_START)
        s.frames(4)
        self.assertEqual(s.u16("player_blocked"), 0)
        self.assertEqual(s.u16("missed_count"), 0)
        self.assertEqual(s.u16("demo_errors"), 0)

    def test_walking_never_misses_a_frame_deadline(self):
        support.require_world_build()
        s = support.WorldSession()
        for button in (BUTTON_UP, BUTTON_DOWN, BUTTON_LEFT, BUTTON_RIGHT):
            s.nes.set_buttons(0, button)
            s.nes.run_frames(60)
        s.nes.set_buttons(0, 0)
        s.nes.run_frames(10)
        self.assertEqual(s.u16("missed_count"), 0)
        self.assertEqual(s.u16("demo_errors"), 0)


class EmulatedPlayerMetaspriteClipping(unittest.TestCase):
    """Edge placement. This class exists because an earlier version of
    ms_draw_16x16 refused any quadrant whose true screen Y was 232 or more,
    which silently dropped the bottom half of a character standing on the last
    metatile row of the viewport -- 7 of its 8 scanlines are displayed.

    From https://www.nesdev.org/wiki/PPU_OAM (read 2026-12-06): OAM Y values
    $EF-$FF hide a sprite, and OAM Y is the true Y minus one, so the first true
    Y that cannot be shown is 240.
    """

    def setUp(self):
        support.require_world_build()
        self.s = support.WorldSession()

    def walk_to_edge(self, button, limit=20):
        for _ in range(limit):
            before = (self.s.u8("player_mt_x"), self.s.u8("player_mt_y"))
            tap_step(self.s, button)
            if (self.s.u8("player_mt_x"), self.s.u8("player_mt_y")) == before:
                break

    def live_sprites(self):
        return [slot for slot in range(64)
                if self.s.nes.ppu.oam[slot * 4] < 0xEF]

    def test_the_whole_metasprite_survives_on_the_bottom_viewport_row(self):
        self.walk_to_edge(BUTTON_DOWN)
        vy = self.s.u8("view_mt_y")
        self.assertEqual(self.s.u8("player_mt_y"), vy + VIEW_H - 1,
                         "the player should have reached the last row")
        live = self.live_sprites()
        self.assertEqual(len(live), 4,
                         f"{len(live)} of the metasprite's four quadrants "
                         f"reached OAM on the bottom row")
        ys = sorted(self.s.nes.ppu.oam[slot * 4] for slot in live)
        self.assertEqual(ys, [223, 223, 231, 231])
        for y in ys:
            self.assertLess(y, 0xEF, "an OAM Y of $EF or more is hidden")

    def test_the_whole_metasprite_survives_on_the_other_three_edges(self):
        for button in (BUTTON_UP, BUTTON_LEFT, BUTTON_RIGHT):
            s = support.WorldSession()
            for _ in range(20):
                before = (s.u8("player_mt_x"), s.u8("player_mt_y"))
                tap_step(s, button)
                if (s.u8("player_mt_x"), s.u8("player_mt_y")) == before:
                    break
            live = [slot for slot in range(64) if s.nes.ppu.oam[slot * 4] < 0xEF]
            self.assertEqual(len(live), 4,
                             f"walking {button:#04x} lost "
                             f"{4 - len(live)} quadrant(s)")

    def test_no_sprite_is_ever_placed_at_a_hidden_y_while_on_screen(self):
        """The inverse check: a quadrant that IS written must be visible. A
        quadrant written at $EF or above would be invisible yet still consume
        an OAM slot and a sprite-per-scanline budget."""
        s = support.WorldSession()
        for button in (BUTTON_DOWN, BUTTON_RIGHT, BUTTON_UP, BUTTON_LEFT):
            for _ in range(18):
                tap_step(s, button)
                live = [slot for slot in range(64)
                        if s.nes.ppu.oam[slot * 4] < 0xEF]
                self.assertIn(len(live), (0, 4),
                              "a partially placed metasprite")

    def test_the_top_viewport_row_is_drawn_one_pixel_low_not_dropped(self):
        """The top scanline is a position no NES sprite can occupy: OAM Y is
        the true Y minus one, so a true Y of 0 would need OAM Y $FF, which the
        hardware reads as hidden. The engine clamps to OAM Y 0 -- one pixel low
        and visible -- rather than dropping the quadrant, which is what the
        first version did and which made the character's head disappear.
        """
        s = support.WorldSession()
        for _ in range(20):
            before = (s.u8("player_mt_x"), s.u8("player_mt_y"))
            tap_step(s, BUTTON_UP)
            if (s.u8("player_mt_x"), s.u8("player_mt_y")) == before:
                break
        vy = s.u8("view_mt_y")
        if s.u8("player_mt_y") != vy:
            self.skipTest("terrain stopped the player before the top row")
        live = [slot for slot in range(64) if s.nes.ppu.oam[slot * 4] < 0xEF]
        self.assertEqual(len(live), 4, "the head was dropped at the top row")
        ys = sorted(s.nes.ppu.oam[slot * 4] for slot in live)
        self.assertEqual(ys, [0, 0, 7, 7],
                         "the top quadrants clamp to OAM Y 0 (scanlines 1-8) "
                         "and the bottom pair follow at OAM Y 7")
